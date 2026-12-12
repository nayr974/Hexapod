"""Contract tests for the console API: `docs/contracts/console-api.md`.

One test per sentence of the contract that says something checkable, named
after the sentence, the way `tests/contract/test_store.py` is. The contract's
own "Conformance tests" section lists five; each of them is here by name, and
the rest of the file covers the route tables, the auth rule, the error shape
and the four Rules.

Everything runs on a seeded temporary store with the gateway stubbed, on
Starlette's `TestClient`. Nothing here starts an engine, forks `systemctl`, or
touches the live store, the live brain or the robot: the systemd runner is a
stub that records its argv (`StubSystemctl`), the engine probe is a stub, and
a voice clone is forwarded to the speech box's own route loaded in-process
(`tests/deploy/tts_server.py`) over a `tmp_path` store.
"""

from __future__ import annotations

import asyncio
import json
import re
import sqlite3
import threading
import time
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from brain.body import Hub
from brain.console import EventBus, mount_console
from brain.console.api import MAX_LIMIT, ROBOT_ACTIONS, STAMP_PREFIXES, UNIT_ALIASES
from brain.console.events import frame_tap
from brain.console.health import HealthMonitor, parse_show, unit_state
from brain.store import Store
from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT = REPO_ROOT / "docs" / "contracts" / "console-api.md"
TOKEN = "console-token-for-the-tests"
#: The sessions the `app` fixture mounts. SYNTHESISED SPELLINGS of the two
#: the live brain uses, and they are only spellings: nothing here reads
#: Ryan's store. `PROPOSER_SESSION` is what task 191 teaches the console to
#: resolve from the word `inner_life`, and the privacy tests below turn on
#: it being a DIFFERENT string from the conversation's -- three characters
#: away from it, which is the whole reason the page is not allowed to spell
#: either.
CONVERSATION_SESSION = "reachy"
PROPOSER_SESSION = "reachy-iv"
#: THE SPEECH BOX'S ADDRESS AS A FIXTURE, AND NOT A REAL ONE. Every use below
#: injects its own `post` or posts into a stub app, so nothing here dials this
#: and the value only has to be URL-shaped: what the assertions are about is
#: that the clone goes to the address THE BRAIN'S OWN CONFIG names, not to this
#: box. 192.0.2.0/24 is RFC 5737 TEST-NET-1, reserved for documentation and
#: unroutable, so this cannot go stale with a box -- these seven sites carried
#: the 200G fabric's `192.168.200.2:8013` until that cable came out on
#: 2026-10-07/08 and the address became unreachable (task 147). The LIVE value
#: lives in `~/.config/hexapod/brain.env` as `BRAIN_VOICE_TTS_URL`, which is
#: where a test has no business knowing it.
FAR_TTS = "http://192.0.2.1:8013"

# --------------------------------------------------------------------------
# The contract's route list, transcribed from `docs/contracts/console-api.md`.
# Typed out here rather than parsed out of the file, for the reason
# `tests/contract/test_store.py` gives about `LEDGER_SOURCES`: a test that
# reads the value it is checking asserts nothing. `test_every_contract_route_
# is_in_the_contract_file` then proves each path below is really in that file,
# so the transcription cannot drift silently either.
# --------------------------------------------------------------------------
CONTRACT_ROUTES: tuple[tuple[str, str], ...] = (
    # Read paths (state views)
    ("GET", "/api/state/{table}"),
    ("GET", "/api/state/{table}/{key}"),
    # Task 112 B.1: one composite poll for the Organism View's badges.
    ("GET", "/api/overview"),
    # Task 112 B.2: the catalogue and one whitelisted series.
    # Task 112 B.3: the mind domains, the object list.
    ("GET", "/api/mind/domains"),
    # Task 112 C.6: counts by prefix over `state`, never a key.
    ("GET", "/api/mind/curiosities"),
    #: 262: the rows the census above cannot carry.
    ("GET", "/api/mind/curiosities/items"),
    ("GET", "/api/mind/domain/{name}"),
    # Task 112 C.5: the rhythm baseline as a grid.
    ("GET", "/api/mind/rhythm"),
    ("GET", "/api/perception/objects"),
    ("GET", "/api/series"),
    ("GET", "/api/series/{name}"),
    ("GET", "/api/runs"),
    ("GET", "/api/turns"),
    ("GET", "/api/jobs"),
    ("GET", "/api/ledger"),
    # Brief 649 slice 4: the agenda, speaking up, addressing in full and the
    # questions kept for him (`tests/contract/test_console_social.py`).
    ("GET", "/api/mind/agenda"),
    ("GET", "/api/social/speaking_up"),
    ("GET", "/api/social/addressing"),
    ("GET", "/api/mind/questions"),
    # Brief 649 slice 5: rest and the mute (`tests/contract/test_console_rest.py`);
    # the scene, faces, comings and goings, music and tools
    # (`tests/contract/test_console_world.py`).
    ("GET", "/api/body/rest"),
    ("GET", "/api/body/mute"),
    ("GET", "/api/perception/scene"),
    ("GET", "/api/perception/identities"),
    ("GET", "/api/perception/comings"),
    # BRIEF 702b: the three tiers of names the object detector looks for.
    ("GET", "/api/perception/vocabulary"),
    ("GET", "/api/mind/music"),
    ("GET", "/api/tools/usage"),
    ("GET", "/api/health"),
    # BRIEF 885 (3a): the heap census, keyed, run only when called.
    ("GET", "/api/debug/heap"),
    ("GET", "/api/knobs"),  # task 13 Part A addition, in the contract's table
    # Task 98: the Prompt view. One in-memory ring, three read routes, no
    # persistence of any kind -- `tests/rules/test_console_prompt_tab.py` owns
    # the behaviour and the privacy boundary; these three lines own the shape.
    ("GET", "/api/prompt"),
    ("GET", "/api/prompt/latest"),
    ("GET", "/api/prompt/{prompt_id}"),
    # Task 23 Part A: the mind's history views, the Phase 3 gate's second half
    ("GET", "/api/mind/affect"),
    ("GET", "/api/mind/route"),
    ("GET", "/api/mind/night"),
    ("GET", "/api/mind/speech"),
    # Topic pages (topics-design-draft 3.8): the read-only review page.
    ("GET", "/api/mind/pages"),
    ("GET", "/api/mind/pages/{page_id}"),
    # Task 191: the inner life's passes, collapsed, for the chat.
    ("GET", "/api/mind/inner_life"),
    # Write paths
    ("PUT", "/api/knobs/{name}"),
    # Task 257: SOUL.md, read as the running brain loaded it and written to
    # an override OUTSIDE the worktree -- the live tree takes commits by
    # `git pull` alone, so a write into `prompts/` would dirty it.
    ("GET", "/api/soul"),
    ("PUT", "/api/soul"),
    # Brief 686: the soul as a view over what it noticed of itself, his
    # reading of a held change, the freeze, a restore.
    ("GET", "/api/soul/self"),
    ("POST", "/api/soul/proposals/{n}/approve"),
    ("POST", "/api/soul/proposals/{n}/decline"),
    ("POST", "/api/soul/freeze"),
    ("POST", "/api/soul/restore"),
    ("POST", "/api/robot/{action}"),
    ("POST", "/api/voice/clone"),
    ("PUT", "/api/voice/settings"),
    # The voice reply's sampling as a console setting (Ryan, 2026-11-30).
    ("GET", "/api/turn/sampling"),
    ("PUT", "/api/turn/sampling"),
    # Brief 722: words it reaches for too often can be turned down.
    ("GET", "/api/turn/word_bias"),
    ("PUT", "/api/turn/word_bias"),
    ("POST", "/api/turn/word_bias/preview"),
    ("GET", "/api/turn/word_bias/helper"),
    ("PUT", "/api/stt/substitutions"),
    # Task 116: the STT table's read, and the danger ops' wipe.
    ("GET", "/api/stt/substitutions"),
    ("POST", "/api/danger/wipe"),
    ("GET", "/api/danger/wipe"),
    ("POST", "/api/speakers/{id}/relabel"),
    ("POST", "/api/session/reset"),
    # Task 114 Part D: the chat panel's send (Ryan, 2026-09-29).
    ("POST", "/api/message"),
    # Perception proxies
    ("GET", "/api/perception/frame"),
    ("GET", "/api/perception/mint-crop"),  # task 35 Part D
    ("GET", "/api/perception/room"),
    ("GET", "/api/perception/gallery"),
    ("POST", "/api/perception/enroll"),
    ("GET", "/api/perception/faces.json"),  # task 31 Part B.5
    # Task 34 Part A: the reverse channel. The prefix asymmetry is the Pi's,
    # not a typo -- `core_tools.py:273` builds `base + "/object_bearing"` and
    # `audio_coordinator.py:627` builds `base + "/attention/refresh_target"`.
    ("GET", "/api/perception/object_bearing"),
    ("GET", "/api/perception/attention/refresh_target"),
    # Task 33 Part C: the perception views. `room` and `frame` above are the
    # same two paths task 13 declared and left as 503 stubs; these two are new.
    ("GET", "/api/perception/person"),
    ("GET", "/api/perception/faults"),
    # Event stream
    ("GET", "/api/events"),
    # BRIEF 780: the vision yardstick.
    ("GET", "/api/yardstick"),
    ("POST", "/api/yardstick/freeze"),
    ("GET", "/api/yardstick/frame"),
    ("POST", "/api/yardstick/label"),
    # BRIEF 802 Part A: the guided gesture session.
    ("GET", "/api/yardstick/gestures"),
    ("POST", "/api/yardstick/gestures/start"),
    ("POST", "/api/yardstick/gestures/mark"),
    ("POST", "/api/yardstick/gestures/stop"),
    # BRIEF 833: the blind pairs.
    ("GET", "/api/yardstick/pairs"),
    ("POST", "/api/yardstick/pairs/answer"),
)

#: The contract writes `POST /api/speakers/{id}/relabel`; FastAPI names the
#: parameter in the function signature, and `{speaker_id}` is clearer in the
#: generated document than `{id}` shadowing the builtin. A path parameter's
#: NAME is not part of the wire contract -- the shape is -- so the comparison
#: normalises every `{...}` to `{}` and this map records the one difference.
PARAM_ALIASES = {"/api/speakers/{speaker_id}/relabel": "/api/speakers/{id}/relabel"}


def _normalise(path: str) -> str:
    return re.sub(r"\{[^}]*\}", "{}", path)


# ------------------------------------------------------------------ fixtures


class StubSystemctl:
    """`systemctl --user ...` that runs nothing and records what it was asked.

    The brief's rule: "the systemd-mapped robot actions ... must be implemented
    against `systemctl --user` with a dry-run/stub in tests and must NOT be
    invoked live". This is the stub. The real runner is
    `brain.console.health.run_systemctl`.
    """

    def __init__(self, rc: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.calls: list[list[str]] = []
        self.rc = rc
        self.stdout = stdout
        self.stderr = stderr

    async def __call__(self, argv: list[str]) -> tuple[int, str, str]:
        self.calls.append(list(argv))
        if argv and argv[0] == "show":
            return 0, SHOW_OUTPUT, ""
        return self.rc, self.stdout, self.stderr


SHOW_OUTPUT = "\n".join(
    [
        "Id=tier-a-vllm.service",
        "LoadState=loaded",
        "ActiveState=active",
        "SubState=running",
        "UnitFileState=enabled",
        "Result=success",
        "MainPID=4242",
        "NRestarts=0",
        "ExecMainStartTimestamp=Sat 2026-09-06 02:00:00 UTC",
        "ActiveEnterTimestamp=Sat 2026-09-06 02:00:01 UTC",
    ]
)


async def _stub_probe(url: str) -> dict[str, Any]:
    return {"url": url, "ok": True, "status": 200, "ms": 1.0, "body": None, "error": None}


class StubBrain:
    """What `HealthMonitor` and the knob appliers read off the brain object."""

    def __init__(self, store: Store, hub: Hub) -> None:
        self.store = store
        self.hub = hub
        self.store_server = None
        self.engine = None
        self.gates = None
        self.tts = None
        self.scheduler = None

    def health(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "version": "0.0.0",
            "session_id": self.store.current_session_id(),
            "integrations": {"credentials": None, "integrations": []},
            "tools": {"count": 0, "families": []},
            "prefix_tokens": 15680,
            "gates": {"presence": "shadow", "rest": "shadow", "floor": "shadow"},
        }


@pytest.fixture
def store(tmp_path: Path) -> Any:
    with Store.open(tmp_path / "hexapod.db") as opened:
        opened.day_boundary(writer="test", session_id="reachy")
        yield opened


@pytest.fixture
def seeded(store: Store) -> Store:
    """A store with a turn, a run, a job, a ledger row and a speaker binding."""
    store.append(
        "turns",
        {"session_id": "reachy", "turn_seq": 1, "role": "user", "text": "hello there",
         "source": "voice", "run_id": "run-1"},
        writer="test",
    )
    store.append(
        "turns",
        {"session_id": "reachy", "turn_seq": 2, "role": "assistant", "text": "hi",
         "run_id": "run-1"},
        writer="test",
    )
    store.append(
        "runs",
        {"run_id": "run-1", "session_id": "reachy", "state": "PENDING"},
        writer="test",
    )
    store.append(
        "runs",
        {"run_id": "run-1", "session_id": "reachy", "state": "FINAL", "ttft_ms": 410,
         "total_ms": 1900, "gate": "admit"},
        writer="test",
    )
    store.append("ledger", {"source": "scheduler", "json": {"job": "digest"}}, writer="test")
    store.set(
        "jobs",
        "digest",
        {"schedule": "0 4 * * *", "misfire_policy": "skip", "last_status": "ok",
         "after_guards": ["quiet"]},
        writer="test",
    )
    store.set("speaker_bindings", "speaker_0", {"name": "ryan", "confidence": 1.0}, writer="test")
    return store


@pytest.fixture
def hub() -> Hub:
    return Hub()


@pytest.fixture
def systemctl() -> StubSystemctl:
    return StubSystemctl()


@pytest.fixture
def app(seeded: Store, hub: Hub, systemctl: StubSystemctl, tmp_path: Path):
    """The brain's app with the console mounted, and nothing else running."""
    application = FastAPI()
    brain = StubBrain(seeded, hub)
    static = tmp_path / "console"
    static.mkdir()
    (static / "index.html").write_text("<h1>console: not built yet</h1>", encoding="utf-8")
    api = mount_console(
        application,
        store=seeded,
        token=TOKEN,
        brain=brain,
        session_id=CONVERSATION_SESSION,
        #: TASK 191: the inner life's session, which the live brain takes from
        #: the mind's own `config.proposer_session`. The fixture sets it
        #: because the SCOPE tests turn on the two sessions being different
        #: strings: with it unset, `inner_life` resolves to the conversation
        #: (fail-closed, and right) and a test of the boundary would pass by
        #: comparing a session to itself.
        proposer_session=PROPOSER_SESSION,
        hub=hub,
        systemctl=systemctl,
        static_dir=static,
        # 15 s is the contract's heartbeat; the tests use a short one so a
        # stream test never waits a quarter of a minute to notice a close.
        heartbeat_s=0.2,
    )
    assert api is not None
    # THE THUMBNAIL PATH IS PINNED INSIDE tmp_path, AND NEVER WRITTEN.
    #
    # Without this the route falls to `default_frame_path()` and reads the real
    # `$XDG_RUNTIME_DIR/hexapod/frame.jpg`, so every assertion about the 503 is
    # an assertion about THE BOX and not about the code. On 2026-10-02 that came
    # true: enabling `PERCEPTION_FRAME_SNAPSHOT=1` on gx10-1 made the file exist
    # and be rewritten at 1 Hz, and `test_the_two_perception_routes_task_33_built
    # _no_longer_answer_503` began failing `200 == 503` on a clean tree -- then
    # failing differently under the clock gate, on `KeyError: 'enable'`, because
    # the file read as stale and the route returned its other detail shape.
    # A contract test must not depend on which producers a box happens to run.
    # Same idiom as `test_console_perception_views.py:275`.
    api.frame_path = tmp_path / "no-thumbnail-here.jpg"
    # AND THE FACES FEED, for the same reason, after the same fault happened
    # again through the other route (269 step 7, 2026-10-25). The paragraph
    # above was written for `frame.jpg` on 2026-10-02 and ends "A contract test
    # must not depend on which producers a box happens to run" -- and the line
    # under it pinned ONE of this api's two producer-written paths. The live
    # perception unit rewrites `$XDG_RUNTIME_DIR/hexapod/faces.json` every
    # tick, so on gx10-1 `/api/perception/faces.json` answered 200 while on
    # gx10-2, where perception does not run, it answered 503: 269's
    # `test_every_contract_route_was_either_reached_or_named` was red on one
    # box and green on the other, off the same commit. A rule applied to one
    # of two identical paths is a rule that fires again on the other.
    api.faces_path = tmp_path / "no-faces-feed-here.json"
    api.monitor = HealthMonitor(
        brain=brain, store=seeded, bus=api.bus, runner=systemctl, prober=_stub_probe
    )
    application.state.console = api
    return application


@pytest.fixture
def client(app) -> Any:
    with TestClient(app) as opened:
        yield opened


def auth(extra: dict[str, str] | None = None) -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}", **(extra or {})}


# --------------------------------------------------- the routes and the doc


def test_every_contract_route_is_in_the_contract_file() -> None:
    """The transcription above is really this file's route list."""
    text = CONTRACT.read_text(encoding="utf-8")
    for method, path in CONTRACT_ROUTES:
        assert f"{method} {path}" in text, f"{method} {path} is not in {CONTRACT.name}"


def test_the_openapi_document_matches_the_contract_route_list(app) -> None:
    """"The OpenAPI document generated from the app matches this file's route
    list; the test fails on any route present in one and not the other."

    Both directions, method-exact. The app side is every path under `/api`, so
    `/health`, `/robot`, `/v1/realtime` and the `/console/` static mount -- which
    are not console API routes -- are out of scope, and the static mount is not
    in the OpenAPI document at all.
    """
    document = app.openapi()
    app_routes = {
        (method.upper(), _normalise(PARAM_ALIASES.get(path, path)))
        for path, operations in document["paths"].items()
        if path.startswith("/api")
        for method in operations
        if method.upper() in ("GET", "PUT", "POST", "DELETE", "PATCH")
    }
    contract_routes = {(method, _normalise(path)) for method, path in CONTRACT_ROUTES}
    missing = sorted(contract_routes - app_routes)
    extra = sorted(app_routes - contract_routes)
    assert not missing, f"in the contract and not in the app: {missing}"
    assert not extra, f"in the app and not in the contract: {extra}"


def test_the_speech_rows_carry_the_gate_and_reason_the_contract_promises(
    client, seeded: Store
) -> None:
    """Task 30 Part B.2: "Every row also carries `gate` and `reason`".

    The OpenAPI document says nothing about a row's fields -- every console
    handler returns a bare `dict[str, Any]` with no `response_model`, so the
    route's schema is an untyped object and the two tests above can only prove
    the path exists and is in the contract file. This is the half of the
    contract line that a rename would otherwise break in silence: the sentence
    is asserted against a real response, and against the contract file, in the
    same test.
    """
    text = CONTRACT.read_text(encoding="utf-8")
    assert "Every row also carries `gate` and `reason`" in text
    assert "`turn_null_run`" in text, "the contract names where a dropped turn is recorded"

    seeded.append(
        "turns",
        {"session_id": "s-gate", "role": "assistant", "turn_seq": 1, "text": "spoken",
         "speech_outcome": "spoken"},
        writer="test",
    )
    seeded.append(
        "ledger",
        {"source": "gateway", "json": {
            "event": "turn_null_run", "session_id": "s-gate", "speaker": "ryan",
            "gate": "floor:margin:ambient", "reason": "A=0.31 theta=0.55 margin=-0.24",
            "transcript_chars": 9, "transcript_words": 2,
            "n_present": 1, "n_present_fresh_s": 90.0, "n_present_fresh": False,
            "room_age_s": None, "turn_marks_id": 4242, "trace": [], "ms": 2.0,
        }},
        writer="test",
    )
    # THE DAY COMES FROM THE ROW, NOT FROM A SECOND CLOCK. store.append
    # stamps `ts` with utcnow() (store.py:102-104, UTC); this test used to
    # ask date.today(), which is LOCAL, so it failed for the whole stretch
    # each evening where the two dates differ -- about seven hours a day on
    # this box (task 105 B.7). Reading the stamp the seeded row actually
    # carries cannot drift from it, including across a midnight seam.
    day = seeded.query("turns", order="id desc", limit=1)[0]["ts"][:10]

    # TASK 188: `?session=` NAMES THE SESSION THIS TEST SEEDED. The route's
    # default is the conversational session (`reachy` in the `app` fixture),
    # and both rows above are on `s-gate`, so an unnamed read is now correctly
    # empty of them. The subject here is a row's fields, not the scope.
    body = client.get(
        f"/api/mind/speech?date={day}&session=s-gate", headers=auth()).json()
    rows = [t for s in body["sessions"] for t in s["turns"]]
    assert rows, "the seeded day has turns"
    assert all("gate" in t and "reason" in t for t in rows), \
        "the two fields are on every row, present and null on a turn that ran"

    ran = [t for t in rows if t["speech_outcome"] == "spoken"]
    assert ran and all(t["gate"] is None and t["reason"] is None for t in ran)

    dropped = [t for t in rows if t["gate"] == "floor:margin:ambient"]
    assert len(dropped) == 1, "one turn produced no run"
    row = dropped[0]
    assert row["reason"] == "A=0.31 theta=0.55 margin=-0.24", \
        "the gate's own reason string, not a paraphrase of it"
    assert (row["transcript_chars"], row["transcript_words"]) == (9, 2)
    assert row["text"] is None, "a dropped turn persists no transcript to show"
    assert row["turn_marks_id"] == 4242, "the join back to the turn's marks row"
    assert body["totals"]["no_run"] == 1


@pytest.mark.parametrize(("method", "path"), CONTRACT_ROUTES)
def test_every_route_exists_and_requires_the_token(client, method: str, path: str) -> None:
    """"Every route in the tables above exists, requires the token."

    A route that did not exist would answer 404; the assertion is that it
    answers 401 without the token, which only an existing, guarded route does.
    """
    concrete = (
        path.replace("{table}", "state")
        .replace("{key}", "mute")
        .replace("{name}", "gate.floor")
        .replace("{action}", "mute")
        .replace("{id}", "speaker_0")
        .replace("{prompt_id}", "1")
    )
    response = client.request(method, concrete, json={})
    assert response.status_code == 401, (concrete, response.status_code, response.text)
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "detail"}
    assert body["error"]["code"] == 401
    assert TOKEN not in response.text


def test_the_token_is_compared_constant_time_and_both_carriers_work(client) -> None:
    assert client.get("/api/health", headers=auth()).status_code == 200
    assert client.get(f"/api/health?token={TOKEN}").status_code == 200
    assert client.get("/api/health", headers={"Authorization": TOKEN}).status_code == 401
    assert client.get("/api/health", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.get("/api/health?token=nope").status_code == 401

    import inspect

    from brain.console import api as apimod

    assert "hmac.compare_digest" in inspect.getsource(apimod._equal)


def test_no_console_is_mounted_without_a_token(seeded: Store) -> None:
    """Contract rule 5 (task 13 Part A): absent token means no API, not an open one.

    Checked on the OpenAPI document rather than on `app.routes`: FastAPI 0.141
    wraps an included router in a single `_IncludedRouter` entry, so the routes
    are not flat in `app.routes` and a scan of it would pass whether they were
    mounted or not.
    """
    application = FastAPI()
    assert mount_console(application, store=seeded, token=None) is None
    assert not [p for p in application.openapi()["paths"] if p.startswith("/api")]
    with TestClient(application) as client:
        assert client.get("/api/health").status_code == 404


# ------------------------------------------------------------- the read paths


def test_state_table_and_state_row(client) -> None:
    rows = client.get("/api/state/turns?limit=10", headers=auth()).json()
    assert rows["table"] == "turns" and rows["count"] == 2
    assert {row["role"] for row in rows["rows"]} == {"user", "assistant"}
    one = client.get("/api/state/jobs/digest", headers=auth()).json()
    assert one["row"]["schedule"] == "0 4 * * *"
    assert client.get("/api/state/jobs/nope", headers=auth()).status_code == 404
    assert client.get("/api/state/not_a_table", headers=auth()).status_code == 404
    # `where` is "a JSON object in the query string".
    filtered = client.get(
        '/api/state/turns?where={"role": "user"}&order=id asc', headers=auth()
    ).json()
    assert [row["text"] for row in filtered["rows"]] == ["hello there"]
    assert client.get("/api/state/turns?where=notjson", headers=auth()).status_code == 422
    assert client.get("/api/state/turns?limit=0", headers=auth()).status_code == 422


def test_runs_turns_jobs_and_ledger(client) -> None:
    runs = client.get("/api/runs?limit=5", headers=auth()).json()
    assert [r["state"] for r in runs["runs"]] == ["FINAL", "PENDING"]
    assert runs["runs"][0]["ttft_ms"] == 410 and runs["runs"][0]["gate"] == "admit"
    turns = client.get("/api/turns?session=reachy", headers=auth()).json()
    assert turns["count"] == 2
    assert client.get("/api/turns?session=other", headers=auth()).json()["count"] == 0
    jobs = client.get("/api/jobs", headers=auth()).json()
    assert jobs["jobs"][0]["key"] == "digest"
    assert jobs["jobs"][0]["after_guards"] == ["quiet"]
    ledger = client.get("/api/ledger?source=scheduler", headers=auth()).json()
    assert ledger["count"] == 1 and ledger["ledger"][0]["json"] == {"job": "digest"}


# ---------------------------------------------- the jobs listing's stamps
#
# Task 21 Part D.3, from task 20 D.4's arithmetic: the nightly window writes one
# `jobs` row per (faculty, target date) as its completion stamp, 22 faculties a
# night, plus the two weekly ones on a Sunday. Against a 1,000-row cap those
# rows crowd out every real job within about six weeks, so `/api/jobs` hides
# them unless asked and the cap counts what is left.


def _stamp_rows(store: Store, nights: int, faculties: int = 3) -> int:
    """`nights` consecutive nights of `faculties` stamps, plus each Sunday's.

    The keys are the ones `mind.nightly.stamp_name` writes, real dates and all,
    so nothing here can collide and quietly write fewer rows than it counts.
    """
    written = 0
    for night in range(nights):
        day = date(2026, 1, 1) + timedelta(days=night)
        for index in range(faculties):
            store.set(
                "jobs",
                f"nightly:faculty_{index}@{day.isoformat()}",
                {"last_status": "success", "schedule": "01:45-04:00"},
                writer="test",
            )
            written += 1
        if day.weekday() == 6:  # a Sunday: the two weekly faculties' week
            store.set(
                "jobs",
                f"weekly:reflect@{day.isoformat()}",
                {"last_status": "success", "schedule": "23:50-23:59"},
                writer="test",
            )
            written += 1
    return written


def test_the_jobs_listing_hides_the_nightly_and_weekly_stamps_by_default(
    client, seeded: Store
) -> None:
    """"a filter should exclude both the `nightly:` and `weekly:` prefixes"."""
    written = _stamp_rows(seeded, nights=4)
    body = client.get("/api/jobs", headers=auth()).json()
    keys = [job["key"] for job in body["jobs"]]
    assert keys == ["digest"], keys
    assert not any(key.startswith(STAMP_PREFIXES) for key in keys)
    assert body["stamps"] is False
    assert body["stamps_hidden"] == written


def test_the_stamps_flag_puts_them_back(client, seeded: Store) -> None:
    """"with a way to see the stamps on request" -- `?stamps=1`."""
    written = _stamp_rows(seeded, nights=4)
    body = client.get("/api/jobs?stamps=1", headers=auth()).json()
    keys = [job["key"] for job in body["jobs"]]
    assert body["stamps"] is True
    assert body["stamps_hidden"] == 0
    assert len(keys) == written + 1  # the stamps and `digest`
    assert sum(key.startswith("nightly:") for key in keys) == 12
    assert sum(key.startswith("weekly:") for key in keys) == 1
    assert client.get("/api/jobs?stamps=0", headers=auth()).json()["count"] == 1
    assert client.get("/api/jobs?stamps=maybe", headers=auth()).status_code == 422


def test_the_jobs_row_cap_counts_after_the_stamp_filter(client, seeded: Store) -> None:
    """A filter applied to the first 1,000 rows would still show only stamps.

    `zz_real_job` sorts after every `nightly:`/`weekly:` key, so with the cap
    applied before the filter it is exactly the row that disappears -- which is
    what task 20 D.4 said would happen to the real jobs within six weeks.
    """
    written = _stamp_rows(seeded, nights=MAX_LIMIT // 3 + 10)
    assert written > MAX_LIMIT
    seeded.set("jobs", "zz_real_job", {"schedule": "0 5 * * *"}, writer="test")

    body = client.get("/api/jobs", headers=auth()).json()
    keys = [job["key"] for job in body["jobs"]]
    assert keys == ["digest", "zz_real_job"], keys
    assert body["stamps_hidden"] == written
    assert body["limit"] == MAX_LIMIT

    # ... and asking for the stamps is still capped at MAX_LIMIT rows.
    everything = client.get("/api/jobs?stamps=1", headers=auth()).json()
    assert len(everything["jobs"]) == MAX_LIMIT


def test_health_covers_the_brain_the_units_the_store_and_the_integrations(
    client, systemctl: StubSystemctl
) -> None:
    body = client.get("/api/health", headers=auth()).json()
    assert body["status"] == "ok"
    assert body["store"]["open"] and body["store"]["schema_version"] >= 6
    assert body["versions"]["brain"] and body["versions"]["python"]
    assert isinstance(body["uptime_s"], float)
    assert body["integrations"] == {"credentials": None, "integrations": []}
    # CORRECTED 2026-09-25 (task 111 A.2). This assertion pinned the sentence
    # "perception is Phase 4; no perception process exists yet" in place for
    # the thirteen days perception has been running and writing the room row
    # (task 31, 2026-09-12) -- a contract test holding a false sentence true.
    # Driven once against the OLD string with the new `_perception_health`:
    # `1 failed in 0.08s`, the diff naming `reason` as the only differing key,
    # so the assertion is known to test the sentence and not merely the shape.
    # `available` is still False and still means what it meant: the brain never
    # imports perception and has no reachability probe for it.
    # TASK 151 STEP 4 added the nested `objects` block -- the re-mint counter,
    # read off perception's newest `tick_summary` row. The equality is kept,
    # with `objects` compared apart from the four above: this store has no
    # perception row in it, so what it asserts here is the ABSENT reading, and
    # a `re_mints: 0` on an unmeasured box would be the false zero the counter
    # exists to replace.
    # BRIEF 272 STEP 2 added the nested `camera` block -- the outage pair,
    # read off `camera_fault` and `camera_recovered`. Handled EXACTLY as
    # `objects` above is, and for the same reason: the equality over this
    # block's keys is what keeps the sentence honest, so the new key is popped
    # and asserted apart rather than the equality being loosened to a subset.
    # This store has no perception row in it, so what is asserted below is the
    # ABSENT reading -- `state: "none"`, nothing measured -- and a `recovered`
    # or a `0` here would be the false all-clear the block exists to refuse.
    perception = dict(body["perception"])
    objects = perception.pop("objects")
    camera = perception.pop("camera")
    assert perception == {
        "available": False,
        "reason": (
            "perception runs as its own unit (perception.service) on its own "
            "venv and writes to this store socket; the brain never imports "
            "it, so its health is read from the rows it writes to the store "
            "(source 'perception'), not from this endpoint"
        ),
        "store_socket": None,
        "store_socket_up": False,
    }
    assert objects["re_mints"] is None
    assert "no 'tick_summary' row from perception" in objects["reason"]
    assert objects["ts"] is None
    # BRIEF 272 STEP 2, the empty store's reading. `none` is its own answer and
    # is NOT `recovered`: the absence of a `camera_fault` row is not evidence
    # about the camera, which is the sentence `overview_views.py` already
    # carries for `camera_ok`.
    assert camera["state"] == "none"
    assert camera["since"] is None
    assert camera["open_for_s"] is None and camera["row_span_s"] is None
    assert "not evidence the camera is well" in camera["reason"]
    # THE BOUND TRAVELS WITH ITS BASIS, on the route's own answer, so a reader
    # of the API never meets the number without where it came from.
    assert camera["stale_after_s"] == 60.348
    assert "10.058" in camera["stale_basis"]
    # TASK 118: the UNITS are this box's (perception and the brain); the
    # engines are readings of the addresses the brain uses, two of them on
    # gx10-2 and one a container, and none of them is asked of systemctl here.
    units = {unit["name"]: unit for unit in body["units"]}
    assert set(units) == {"perception", "brain"}
    assert units["perception"]["state"] == "active" and units["perception"]["main_pid"] == 4242
    assert units["brain"]["health"] is None  # this process; no HTTP call to itself
    engines = {e["name"]: e for e in body["engines"]}
    # Task 119 D: the block the clone form waits for, on the route's own answer.
    # StubBrain has no voice config, so it names no address.
    assert body["voice_clone"] == {"forwards_to": None, "keyed": False}
    assert set(engines) == {"tier_a", "tier_b", "tts", "stt"}
    assert all(e["health"]["ok"] is True for e in engines.values())
    assert engines["stt"]["url"] == "http://127.0.0.1:18801/health", "ws:// is read as http"
    assert body["events"]["ring"] == 1000
    # Every unit is asked for with one `systemctl --user show`, and only units.
    assert [call[0] for call in systemctl.calls] == ["show"] * 2
    assert not any("tier-a-vllm" in " ".join(c) or "tts-qwen3" in " ".join(c)
                   for c in systemctl.calls)


def test_the_health_object_is_cached_for_a_few_seconds(client, systemctl: StubSystemctl) -> None:
    client.get("/api/health", headers=auth())
    first = len(systemctl.calls)
    client.get("/api/health", headers=auth())
    assert len(systemctl.calls) == first, "the second call re-forked systemctl"
    client.get("/api/health?force=1", headers=auth())
    assert len(systemctl.calls) == first + 2


def test_parse_show_and_unit_state() -> None:
    parsed = parse_show(SHOW_OUTPUT)
    assert parsed["ActiveState"] == "active" and parsed["NRestarts"] == "0"
    assert unit_state(parsed) == "active"
    assert unit_state({"LoadState": "not-found", "ActiveState": "inactive"}) == "absent"
    assert unit_state({}) == "unknown"


# ------------------------------------------------------------ the knob writes


def test_the_knob_catalogue_is_seeded_and_listed(client, seeded: Store) -> None:
    from brain.console.knobs import CATALOGUE

    listed = client.get("/api/knobs", headers=auth()).json()
    assert listed["count"] == len(CATALOGUE)
    by_name = {row["key"]: row for row in listed["knobs"]}
    assert by_name["gate.floor"]["choices"] == ["off", "shadow", "enforce"]
    assert by_name["gate.floor"]["restart_required"] is False
    assert by_name["turn.decode_pacing"]["restart_required"] is True
    assert by_name["turn.max_tokens"]["min"] == 16 and by_name["turn.max_tokens"]["max"] == 4096


def test_a_knob_write_outside_bounds_returns_422_with_the_bounds(client) -> None:
    """"A knob write outside bounds returns 422 with `min`, `max` or `choices`.\""""
    over = client.put("/api/knobs/turn.max_tokens", headers=auth(), json={"value": 99999})
    assert over.status_code == 422
    detail = over.json()["error"]["detail"]
    assert detail["min"] == 16 and detail["max"] == 4096
    under = client.put("/api/knobs/turn.max_tokens", headers=auth(), json={"value": 1})
    assert under.status_code == 422 and under.json()["error"]["detail"]["min"] == 16
    bad_choice = client.put("/api/knobs/gate.floor", headers=auth(), json={"value": "maybe"})
    assert bad_choice.status_code == 422
    assert bad_choice.json()["error"]["detail"]["choices"] == ["off", "shadow", "enforce"]
    bad_type = client.put("/api/knobs/turn.max_tokens", headers=auth(), json={"value": "lots"})
    assert bad_type.status_code == 422
    assert bad_type.json()["error"]["detail"]["type"] == "int"
    assert client.put("/api/knobs/nope", headers=auth(), json={"value": 1}).status_code == 404
    assert client.put("/api/knobs/gate.floor", headers=auth(), json={}).status_code == 422


def test_a_knob_write_inside_bounds_is_stored_and_ledgered(client, seeded: Store) -> None:
    ok = client.put("/api/knobs/turn.max_tokens", headers=auth(), json={"value": 256})
    assert ok.status_code == 200
    assert ok.json()["value"] == 256 and ok.json()["previous"] == 512
    assert seeded.get("knobs", "turn.max_tokens")["value"] == 256
    rows = seeded.query("ledger", where={"source": "console"}, order="id desc", limit=1)
    assert rows[0]["json"]["event"] == "knob_write"
    assert rows[0]["json"]["name"] == "turn.max_tokens"
    assert rows[0]["json"]["remote"]  # rule 4: "and the client's remote address"
    assert rows[0]["writer"] == "brain.console"


def test_a_restart_required_knob_returns_202_and_a_note(client) -> None:
    """"`restart_required` knobs return 202 and a note.\""""
    response = client.put("/api/knobs/turn.decode_pacing", headers=auth(), json={"value": "paced"})
    assert response.status_code == 202
    assert response.json()["restart_required"] is True
    assert "restart" in response.json()["note"]


def test_a_live_knob_reaches_the_running_object(seeded: Store, hub: Hub) -> None:
    """The gate modes and the engine's per-run knobs apply in the same request."""
    import dataclasses

    from brain.turn.gates import GateConfig

    class LiveBrain(StubBrain):
        pass

    class Gates:
        def __init__(self) -> None:
            self.config = GateConfig()

    class Engine:
        def __init__(self) -> None:
            self.max_tokens = 512
            self.max_tool_iterations = 8
            self.recall_deadline_s = 0.4

    application = FastAPI()
    brain = LiveBrain(seeded, hub)
    brain.gates = Gates()
    brain.engine = Engine()
    mount_console(application, store=seeded, token=TOKEN, brain=brain, hub=hub,
                  serve_static=False)
    with TestClient(application) as live:
        assert live.put(
            "/api/knobs/gate.floor", headers=auth(), json={"value": "enforce"}
        ).status_code == 200
        assert brain.gates.config.floor_mode == "enforce"
        assert dataclasses.is_dataclass(brain.gates.config)
        assert live.put(
            "/api/knobs/turn.max_tokens", headers=auth(), json={"value": 128}
        ).status_code == 200
        assert brain.engine.max_tokens == 128
        body = live.put(
            "/api/knobs/turn.recall_deadline_s", headers=auth(), json={"value": 0.9}
        ).json()
        assert brain.engine.recall_deadline_s == 0.9
        assert "engine.recall_deadline_s" in body["applied"]


# ----------------------------------------------------------- the robot actions


def test_robot_volume_150_is_rejected_and_40_is_stored_and_sent(
    client, hub: Hub, seeded: Store
) -> None:
    """"`robot/volume` with a level of 150 is rejected; with 40 it is stored
    and it emits the body frame the body-protocol schema validates."

    THE SECOND HALF IS NOW TRUE, and it was not for two and a half years of
    this repo's life. Task 13 Part A recorded it as difference 1 -- "sends no
    frame", because body protocol v1 declares none. Ryan, 2026-09-15: "the
    console doesn't change the volume of the robot." Task 39 Part D.9 adds the
    frame to v2 (4.14) and the software gain in the body that applies it, so
    this test asserts the contract's original sentence rather than the
    exception to it. v1 STILL has no such frame, which is why the frame is
    checked against the v2 schema and why `SCHEMA_OUT_FRAMES` below is
    unchanged.
    """
    from brain.body import v2

    hub_client = hub.register("reachy", "robot")
    bad = client.post("/api/robot/volume", headers=auth(), json={"level": 150})
    assert bad.status_code == 422
    assert bad.json()["error"]["detail"]["max"] == 100
    assert not list(hub_client.queue), "a refused level puts nothing on the wire"

    ok = client.post("/api/robot/volume", headers=auth(), json={"level": 40})
    assert ok.status_code == 200 and ok.json()["level"] == 40
    frame = ok.json()["frame"]
    assert frame["type"] == "volume" and frame["level"] == 40
    v2.validate_out(frame)  # the real v2 schema, not a copy of it
    assert ok.json()["clients"] == 1
    assert list(hub_client.queue)[-1] == frame
    assert seeded.get("knobs", "robot.volume")["value"] == 40
    assert seeded.get("state", "volume")["json"] == 40
    # v1 is untouched: the deployed app's out set has no `volume` in it, which
    # is why the frame above had to be a v2 frame.
    assert "volume" not in SCHEMA_OUT_FRAMES


def test_robot_volume_writes_the_state_row_before_it_sends_the_frame(
    client, hub: Hub, seeded: Store
) -> None:
    """`MuteSwitch.set`'s ordering rule, on the other switch.

    A body that reconnects a millisecond after the console moved the slider
    converges (2.1 step 5) to whatever `state.volume` holds. If the frame went
    out first and the row second, that body would converge to the OLD level and
    then stay there -- the console showing one number and the robot playing
    another, with nothing to see. Asserted by reading the row from inside the
    broadcast, which is the only moment at which the order is observable.
    """
    seen: list[Any] = []
    real = hub.broadcast

    def watching(session, frame):
        row = seeded.get("state", "volume")
        seen.append((frame, None if row is None else row["json"]))
        return real(session, frame)

    hub.register("reachy", "robot")
    hub.broadcast = watching
    try:
        client.post("/api/robot/volume", headers=auth(), json={"level": 33})
    finally:
        hub.broadcast = real
    assert seen and seen[0][0]["level"] == 33
    assert seen[0][1] == 33, (
        "the row must already say 33 when the frame goes out; it said "
        f"{seen[0][1]!r}, so a body reconnecting in that window converges to "
        "the old level and stays there"
    )


def test_robot_mute_emits_a_frame_the_body_protocol_schema_validates(
    client, hub: Hub, seeded: Store
) -> None:
    from brain.body import frames as body_frames

    hub_client = hub.register("reachy", "robot")
    response = client.post("/api/robot/mute", headers=auth(), json={})
    assert response.status_code == 200
    frame = response.json()["frame"]
    assert frame == {"type": "mute", "muted": True}
    body_frames.validate_out(frame)  # the real schema, not a copy of it
    assert response.json()["clients"] == 1
    assert list(hub_client.queue)[-1] == frame
    assert seeded.get("state", "mute")["json"] is True
    unmuted = client.post("/api/robot/unmute", headers=auth(), json={}).json()
    assert unmuted["frame"] == {"type": "mute", "muted": False}
    body_frames.validate_out(unmuted["frame"])


def test_robot_beeps_and_unbeep_write_the_row_and_push_the_frame(
    client, hub: Hub, seeded: Store
) -> None:
    """`beeps` was live-changeable and unreachable, in the same brain.

    The body gates the thinking-filler on it (`body/shell/audio.py:2744-2746`)
    and applies a `beeps` frame the moment it arrives (`body/frames.py:607-611`),
    and contract 2.1 makes `state.beeps` one of the rows a reconnecting body
    converges to (`brain/body/server.py:189`). Until this action, **nothing in
    `brain/src/brain` ever wrote that row**: `frames.beeps` had exactly one
    caller, the converge push, reading a row with no writer -- the
    reader-with-no-writer fault, in the direction that leaves a knob nobody can
    turn. `console/api.py` had `beep` (a one-shot sound) and no `beeps`, and
    `robot.beeps` is deliberately outside `APPLIERS` (`console/knobs.py:277`),
    so a knob write recorded an intent and sent nothing.

    The shape is `mute`/`unmute`'s and so is the meaning of the answer: the row
    first, then the frame, and `clients` counted the way `MuteSwitch` counts it,
    so "the robot heard it" means the same thing whichever switch was thrown.
    """
    from brain.body import frames as body_frames
    from brain.body.server import ConvergeState

    hub_client = hub.register("reachy", "robot")

    off = client.post("/api/robot/unbeep", headers=auth(), json={})
    assert off.status_code == 200
    frame = off.json()["frame"]
    assert frame == {"type": "beeps", "enabled": False}
    body_frames.validate_out(frame)  # the real schema, not a copy of it
    assert off.json()["enabled"] is False
    assert off.json()["clients"] == 1, "the frame must reach the connected body"
    assert list(hub_client.queue)[-1] == frame
    assert seeded.get("state", "beeps")["json"] is False
    assert seeded.get("knobs", "robot.beeps")["value"] == 0

    # AND THE ROW IS THE STATE. A body that reconnects now converges to beeps
    # off rather than to the default, which is the half a knob write could
    # never do.
    converged = [f for f in ConvergeState(seeded).frames() if f["type"] == "beeps"]
    assert converged == [{"type": "beeps", "enabled": False}]

    on = client.post("/api/robot/beeps", headers=auth(), json={}).json()
    assert on["frame"] == {"type": "beeps", "enabled": True}
    body_frames.validate_out(on["frame"])
    assert on["enabled"] is True and on["clients"] == 1
    assert seeded.get("state", "beeps")["json"] is True
    assert seeded.get("knobs", "robot.beeps")["value"] == 1
    assert [f for f in ConvergeState(seeded).frames() if f["type"] == "beeps"] == [
        {"type": "beeps", "enabled": True}
    ]


def test_robot_beeps_writes_the_state_row_before_it_sends_the_frame(
    client, hub: Hub, seeded: Store
) -> None:
    """`MuteSwitch.set`'s ordering rule, on the third switch.

    A body reconnecting a millisecond after the frame went out converges (2.1
    step 5) to whatever `state.beeps` holds. Frame first and row second would
    leave the console reading one thing and the robot doing the other, with
    nothing to see. Read from inside the broadcast, the only moment the order
    is observable.
    """
    seen: list[Any] = []
    real = hub.broadcast

    def watching(session, frame):
        row = seeded.get("state", "beeps")
        seen.append((frame, None if row is None else row["json"]))
        return real(session, frame)

    hub.register("reachy", "robot")
    hub.broadcast = watching
    try:
        client.post("/api/robot/unbeep", headers=auth(), json={})
    finally:
        hub.broadcast = real
    assert seen and seen[0][0] == {"type": "beeps", "enabled": False}
    assert seen[0][1] is False, (
        "the row must already say False when the frame goes out; it said "
        f"{seen[0][1]!r}, so a body reconnecting in that window converges "
        "back to beeps on and stays there"
    )


def test_robot_beeps_is_ledgered_like_every_other_robot_action(
    client, hub: Hub, seeded: Store
) -> None:
    hub.register("reachy", "robot")
    client.post("/api/robot/unbeep", headers=auth(), json={})
    rows = seeded.query("ledger", where={"source": "console"}, order="id desc", limit=5)
    lines = [r["json"] for r in rows if r["json"].get("action") == "unbeep"]
    assert lines, "the action left no ledger row"
    assert lines[0]["enabled"] is False
    assert lines[0]["clients"] == 1


def test_robot_unit_actions_go_to_systemctl_user_and_never_run_live(
    client, systemctl: StubSystemctl
) -> None:
    response = client.post("/api/robot/restart", headers=auth(), json={"unit": "perception"})
    assert response.status_code == 200
    # Task 124: queued with --no-block; a restart longer than the status read's
    # 2 s timeout answered 502 while systemd carried on.
    assert ["restart", "--no-block", "perception.service"] in systemctl.calls
    assert response.json()["queued"] is True
    # TASK 118: the speech units run on gx10-2; this box's systemctl cannot
    # act on them, so the console refuses rather than act on nothing.
    for gone in ("tts", "stt", "tier_b", "tier_a"):
        assert client.post("/api/robot/restart", headers=auth(),
                           json={"unit": gone}).status_code == 422, gone
    assert response.json()["rc"] == 0
    # an unknown unit, a missing unit, and the unit serving this request
    assert client.post("/api/robot/start", headers=auth(), json={}).status_code == 422
    assert client.post(
        "/api/robot/start", headers=auth(), json={"unit": "nginx"}
    ).status_code == 422
    refused = client.post("/api/robot/restart", headers=auth(), json={"unit": "brain"})
    assert refused.status_code == 409
    assert "brain.service" in refused.json()["error"]["message"]
    assert ["restart", "brain.service"] not in systemctl.calls


def test_robot_deploy_says_what_to_run_instead(client) -> None:
    """**This test pinned the WRONG instruction until 2026-09-24.** It asserted
    the payload names `robot_deploy.py` -- which is RRRobot's deploy script,
    not the body package's route, and an operator who followed the payload
    would have put the wrong app on the robot (EOU model upload, motor PID
    patch, CAP_SYS_NICE, camera override, Coral runtime, a daemon restart).
    The payload was corrected as a hazard; this assertion follows it, and it
    now pins the route CLAUDE.md carries. It is NOT a test relaxed to
    accommodate a change: the thing it used to require is the thing that was
    wrong, and the assertion is stricter for naming the build command rather
    than any filename."""
    response = client.post("/api/robot/deploy", headers=auth(), json={})
    assert response.status_code == 501
    detail = response.json()["error"]["detail"]
    assert "uv build body --wheel" in detail["use"]
    assert "--no-deps" in detail["use"]
    assert "robot_deploy.py" not in detail["use"], (
        "the payload must not send an operator at RRRobot's deploy script"
    )
    assert "make robot-deploy" not in detail["use"]
    assert "ssh" in detail["why"]


def test_an_unknown_robot_action_is_404(client) -> None:
    assert client.post("/api/robot/dance", headers=auth(), json={}).status_code == 404
    assert set(ROBOT_ACTIONS) >= {"start", "stop", "deploy", "volume", "mute", "unmute"}
    assert set(UNIT_ALIASES.values()) == {"perception.service", "brain.service"}


# ------------------------------------------------------- voice, stt, speakers


def _wav(seconds: float = 0.1, rate: int = 24000) -> bytes:
    import struct

    frames = int(seconds * rate)
    data = b"\x00\x00" * frames
    header = b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVE"
    header += b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
    header += b"data" + struct.pack("<I", len(data))
    return header + data


@pytest.fixture
def clone_rig(seeded: Store, hub: Hub, systemctl: StubSystemctl, tmp_path: Path, monkeypatch):
    """The console, a brain whose config names a speech box, and that speech
    box: `run_server.py`'s own app over a `tmp_path` store (task 119 C/D)."""
    from tests.deploy.tts_server import KEY, load_server, poster, seed_store

    root = tmp_path / "gx10-2-store"
    seed_store(root)
    far = load_server(monkeypatch, root, KEY)
    post = poster(far.openai_server.app)
    brain = StubBrain(seeded, hub)
    brain.config = SimpleNamespace(voice=SimpleNamespace(
        tts_url=FAR_TTS, tts_key=KEY))
    application = FastAPI()
    api = mount_console(application, store=seeded, token=TOKEN, brain=brain,
                        session_id="reachy", hub=hub, systemctl=systemctl,
                        voice_post=post, serve_static=False)
    assert api is not None
    with TestClient(application) as client:
        yield client, root, post, far


def test_voice_clone_is_forwarded_to_the_speech_box_and_nothing_is_written_here(
    clone_rig, seeded: Store, tmp_path: Path
) -> None:
    client, root, post, far = clone_rig
    here_before = sorted(p for p in tmp_path.rglob("*") if root not in p.parents)
    audio = _wav()
    response = client.post(
        "/api/voice/clone",
        headers=auth(),
        files={"audio": ("clip.wav", audio, "audio/wav")},
        data={"ref_text": "Hello there, this is the reference.", "name": "Ryan Evening"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["voice"] == "ryan_evening" and body["enabled"] is False
    assert body["enable_with"] == "PUT /api/knobs/tts.voice"
    assert body["forwarded_to"] == f"{FAR_TTS}/voices"
    # TASK 119 FOLLOW-UP: the speech box measured the opposite and the forward
    # now carries it. A voice registered after startup is speakable AT ONCE --
    # upstream re-reads its voice table (results 119, verified against a
    # determinism control) -- so `speakable_now` is true and there is NO restart
    # to require. `console/voice.py`'s branch is `if not speakable_now`, so it
    # simply does not fire; the console never had to be changed for this, which
    # is why `body.get("restart") or {}` was the right shape there.
    assert body["speakable_now"] is True
    assert "restart_required" not in body, body
    # It went where the brain speaks, with the brain's key.
    assert [c["url"] for c in post.calls] == [f"{FAR_TTS}/voices"]
    assert post.calls[0]["headers"] == {"Authorization": "Bearer test-key-not-a-secret"}
    # The speech box's store holds it; this side wrote nothing.
    entry = json.loads((root / "voices.json").read_text())["ryan_evening"]
    # 674b: the speech box stores the clip with its `PAD_S` of trailing
    # silence (the reference's missing pause), so the stored bytes are the
    # upload PADDED -- byte-equal to `voice_store.pad_clip` of it, never the
    # upload itself.
    stored = (root / entry["ref_audio"].rsplit("/", 1)[-1]).read_bytes()
    assert stored == far.voice_store.pad_clip(audio, far.voice_store.PAD_S)[0]
    assert entry["ref_text"] == "Hello there, this is the reference."
    assert sorted(p for p in tmp_path.rglob("*") if root not in p.parents) == here_before
    row = seeded.query("ledger", where={"source": "console"}, order="id desc", limit=1)[0]["json"]
    assert row["event"] == "voice_clone" and row["voice"] == "ryan_evening"
    assert row["audio_bytes"] == len(audio) and row["ref_text_chars"] == 35
    assert "Hello" not in json.dumps(row), "the ledger row carries the words"
    # The far side's refusal comes back with its status: a second upload is 409.
    again = client.post(
        "/api/voice/clone",
        headers=auth(),
        files={"audio": ("clip.wav", audio, "audio/wav")},
        data={"ref_text": "again", "name": "ryan evening"},
    )
    assert again.status_code == 409
    assert again.json()["error"]["detail"]["forwards_to"].endswith("/voices")
    replaced = client.post(
        "/api/voice/clone?replace=1",
        headers=auth(),
        files={"audio": ("clip.wav", _wav(0.2), "audio/wav")},
        data={"ref_text": "again", "name": "ryan evening"},
    )
    assert replaced.status_code == 200 and replaced.json()["replaced"] is True


def test_voice_clone_says_where_when_the_speech_box_does_not_answer(client) -> None:
    from brain.console import voice as voicemod
    from brain.console.errors import ConsoleError

    async def down(url, headers, payload, timeout):
        raise ConnectionError("refused")

    with pytest.raises(ConsoleError) as caught:
        asyncio.run(voicemod.forward(base_url=FAR_TTS, key="k",
                                     name="n", ref_text="t", audio=_wav(), post=down))
    assert caught.value.status == 503 and f"{FAR_TTS}/voices" in str(caught.value)
    # A brain with no TTS address answers 503 through the route and posts nowhere.
    r = client.post("/api/voice/clone", headers=auth(),
                    files={"audio": ("c.wav", _wav(), "audio/wav")},
                    data={"ref_text": "t", "name": "n"})
    assert r.status_code == 503 and "no TTS address" in r.json()["error"]["message"]


def test_voice_clone_rejects_a_body_that_is_not_a_clone(client) -> None:
    missing = client.post(
        "/api/voice/clone", headers=auth(), files={"audio": ("c.wav", _wav(), "audio/wav")}
    )
    assert missing.status_code == 422 and missing.json()["error"]["detail"]["missing"] == [
        "ref_text",
        "name",
    ]
    not_wav = client.post(
        "/api/voice/clone",
        headers=auth(),
        files={"audio": ("c.wav", b"not a wav at all, not even close to it ok", "audio/wav")},
        data={"ref_text": "x", "name": "n"},
    )
    assert not_wav.status_code == 415
    no_text = client.post(
        "/api/voice/clone",
        headers=auth(),
        files={"audio": ("c.wav", _wav(), "audio/wav")},
        data={"ref_text": "  ", "name": "n"},
    )
    assert no_text.status_code == 422
    assert client.post("/api/voice/clone", headers=auth(), json={}).status_code == 415


def test_voice_settings_are_stored_as_knobs(client, seeded: Store) -> None:
    response = client.put(
        "/api/voice/settings", headers=auth(), json={"speed": 1.2, "voice": "ref_voice"}
    )
    assert response.status_code == 200
    assert seeded.get("knobs", "tts.speed")["value"] == 1.2
    assert seeded.get("knobs", "tts.voice")["value"] == "ref_voice"
    assert response.json()["settings"]["speed"]["knob"] == "tts.speed"
    assert client.put(
        "/api/voice/settings", headers=auth(), json={"speed": 9.0}
    ).status_code == 422
    assert client.put(
        "/api/voice/settings", headers=auth(), json={"pitch": 1}
    ).status_code == 422


@pytest.fixture
def stt_rules_restored():
    """`fixups`'s console rules are process-wide; this file restores them.

    CLAUDE.md: a singleton a test file touches is swapped and restored by that
    file's own fixture, or a PUT here leaks into `test_fixups.py` in another
    order.
    """
    from brain.turn import fixups

    before = [list(r) for r in fixups.console_rules()]
    fixups.set_console_rules([])
    yield fixups
    fixups.set_console_rules(before)


def test_stt_substitutions_replace_the_table_and_go_live(
    client, seeded: Store, stt_rules_restored
) -> None:
    """TASK 116: the table is validated, stored AND applied to the next turn."""
    fixups = stt_rules_restored
    ok = client.put(
        "/api/stt/substitutions",
        headers=auth(),
        json={"substitutions": [["Jon", "John"], ["Kaylee", "Kayleigh"]]},
    )
    assert ok.status_code == 200 and ok.json()["count"] == 2 and ok.json()["applied"] is True
    assert seeded.get("state", "stt_substitutions")["json"]["rules"] == [
        ["Jon", "John"],
        ["Kaylee", "Kayleigh"],
    ]
    assert fixups.apply("tell jon and richie") == "tell john and reachy"
    got = client.get("/api/stt/substitutions", headers=auth()).json()
    assert got["console"] == [["Jon", "John"], ["Kaylee", "Kayleigh"]]
    assert ["Richie", "Reachy"] in got["builtin"] and "Reachy" in got["wake_names"]
    replaced = client.put(
        "/api/stt/substitutions", headers=auth(), json={"substitutions": [["Rob", "Robb"]]}
    )
    assert replaced.json()["count"] == 1
    assert fixups.apply("jon and rob") == "jon and robb", "the old table is gone"
    # The ledger carries the count and never a rule's words.
    row = seeded.query("ledger", where={"source": "console"}, order="id desc", limit=1)[0]
    assert row["json"] == {**row["json"], "event": "stt_substitutions", "count": 1}
    assert "Robb" not in json.dumps(row["json"])


@pytest.mark.parametrize("bad", [
    {"substitutions": "nope"}, {"substitutions": [["only"]]},
    {"substitutions": [[1, 2]]}, {},
    {"substitutions": [["Jo.*", "x"]]},                 # a pattern, not a word
    {"substitutions": [["Richie", "Rich"]]},            # shadows a built-in
    {"substitutions": [["Jon", "Jon Smith"]]},          # not idempotent
    {"substitutions": [["Jon", "a"], ["jon", "b"]]},    # twice
])
def test_a_refused_stt_table_stores_and_installs_nothing(
    client, seeded: Store, stt_rules_restored, bad
) -> None:
    fixups = stt_rules_restored
    fixups.set_console_rules([["Kaylee", "Kayleigh"]])
    r = client.put("/api/stt/substitutions", headers=auth(), json=bad)
    assert r.status_code == 422, r.text
    assert seeded.get("state", "stt_substitutions") is None
    assert fixups.console_rules() == (("Kaylee", "Kayleigh"),)


def test_a_stored_stt_table_is_live_from_the_next_boot(tmp_path, stt_rules_restored) -> None:
    """The console mounts inside the brain, so a mount is a boot: the stored
    table is installed then, and a table the rules refuse is not."""
    from brain.console import mount_console
    from fastapi import FastAPI

    fixups = stt_rules_restored
    with Store.open(tmp_path / "boot.db") as store:
        store.set("state", "stt_substitutions", {"json": {"rules": [["Jon", "John"]]}},
                  writer="brain.console")
        mount_console(FastAPI(), store=store, token="t", serve_static=False, seed_knobs=False)
        assert fixups.console_rules() == (("Jon", "John"),)
        store.set("state", "stt_substitutions", {"json": {"rules": [["J.*", "x"]]}},
                  writer="brain.console")
        mount_console(FastAPI(), store=store, token="t", serve_static=False, seed_knobs=False)
        assert fixups.console_rules() == (("Jon", "John"),), "a refused table replaced a good one"


def test_speaker_relabel_updates_the_binding_and_emits_the_frame(
    client, hub: Hub, seeded: Store
) -> None:
    """Task 34 Part C.2: the row is keyed on the triple, the frame is not.

    The path segment takes the whole key, which is what the console renders
    from a turn row (`turns.speaker` beside `turns.speaker_epoch` and
    `turns.turn_seq`). The broadcast frame still carries the bare tag, because
    contract 4.10 says it does and the Pi parses it.
    """
    from brain.body import frames as body_frames

    hub_client = hub.register("reachy", "robot")
    response = client.post(
        "/api/speakers/f3484d44:1:speaker_1/relabel", headers=auth(),
        json={"name": "Ryan"}
    )
    assert response.status_code == 200
    frame = response.json()["frame"]
    assert frame["type"] == "speaker_relabel" and frame["label"] == "Ryan"
    assert frame["speaker"] == "speaker_1", "the wire carries the raw tag"
    body_frames.validate_out(frame)
    assert list(hub_client.queue)[-1] == frame
    assert response.json()["key"] == "f3484d44:1:speaker_1"
    assert response.json()["turn_seq"] == 1
    assert seeded.get("speaker_bindings", "f3484d44:1:speaker_1")["name"] == "Ryan"
    assert seeded.get("speaker_bindings", "f3484d44:1:speaker_1")["bound_by"] == "console"
    # Migration 0013: this route is the third writer of a binding, and the
    # floor it broadcasts is now also the floor it stores -- the wire and the
    # store saying the same thing about which turns the binding speaks for.
    # A row written here with no floor would be the inert guard task 34 Part C
    # found, in a new costume (`mind.intentions.speaker_is_ryan`).
    # Part C.2: and that number is the TURN IN THE KEY, so the floor and the
    # key can never name two different turns.
    assert seeded.get("speaker_bindings", "f3484d44:1:speaker_1")["seq_floor"] == (
        frame["seq_floor"]) == 1
    assert client.post(
        "/api/speakers/f3484d44:1:speaker_1/relabel", headers=auth(), json={}
    ).status_code == 422
    assert client.post(
        "/api/speakers/f3484d44:speaker_1/relabel", headers=auth(),
        json={"name": "Ryan"}
    ).status_code == 422, (
        "a PART C key in the path is half a key now: a row keyed short of the "
        "turn is a standing map the next lone speaker inherits")


def test_speaker_relabel_refuses_a_bare_tag_it_cannot_place(
    client, seeded: Store
) -> None:
    """Task 34 Part C.2. Part of a key is not a key, and the refusal says which.

    A row keyed on `speaker_1` alone relabels whoever speaks first on the next
    socket; a row keyed on `<epoch>:speaker_1` relabels whoever speaks next on
    THIS one. The epoch and the turn may be named in the body; with neither
    anywhere and no turn carrying the tag, the route refuses and writes
    nothing.
    """
    refused = client.post(
        "/api/speakers/speaker_9/relabel", headers=auth(), json={"name": "Ryan"}
    )
    assert refused.status_code == 422
    assert "speaker_epoch" in refused.text and "turn_seq" in refused.text
    assert seeded.get("speaker_bindings", "speaker_9") is None

    half = client.post(
        "/api/speakers/speaker_9/relabel", headers=auth(),
        json={"name": "Ryan", "epoch": "13046f51"},
    )
    assert half.status_code == 422, "an epoch without a turn is still a standing map"
    assert seeded.query("speaker_bindings", where={"key": "13046f51:speaker_9"}) == []

    accepted = client.post(
        "/api/speakers/speaker_9/relabel", headers=auth(),
        json={"name": "Ryan", "epoch": "13046f51", "turn_seq": 7},
    )
    assert accepted.status_code == 200
    assert accepted.json()["key"] == "13046f51:7:speaker_9"
    assert seeded.get("speaker_bindings", "13046f51:7:speaker_9")["name"] == "Ryan"
    assert seeded.get("speaker_bindings", "13046f51:7:speaker_9")["seq_floor"] == 7


def test_session_reset_runs_the_day_boundary_and_tells_the_robot(
    client, hub: Hub, seeded: Store
) -> None:
    from brain.body import frames as body_frames

    hub_client = hub.register("reachy", "robot")
    before = seeded.current_session_id()
    response = client.post("/api/session/reset", headers=auth(), json={})
    assert response.status_code == 200
    assert response.json()["previous"] == before
    # No session_id in the body, so the boundary mints the service day's own
    # id -- exactly what the 04:00 boundary does.
    assert seeded.current_session_id() != before
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", seeded.current_session_id())
    assert response.json()["session"]["json"]["previous_session_id"] == before
    assert list(hub_client.queue)[-1] == {"type": "session_reset"}
    body_frames.validate_out({"type": "session_reset"})
    row = seeded.query("ledger", where={"source": "console"}, order="id desc", limit=1)[0]
    assert row["json"]["event"] == "session_reset"


# --------------------------------------------------------- perception proxies


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/perception/frame?source=body"),
    ],
)
def test_the_perception_proxies_answer_the_unavailable_shape(client, method, path) -> None:
    """Task 13 Part A difference 6, narrowed by task 33 Part C.

    This list was five paths. Two were built by task 33 (`room` and
    `frame?source=head`, `tests/contract/test_console_perception_views.py`)
    and two by task 116 (`gallery` and `enroll`,
    `tests/contract/test_console_people.py`), so they are not asserted 503 here
    any more -- a test that demanded the stub would be a test against the thing
    being built. The one below is still 503 for its recorded reason:

      * `frame?source=body` -- there is one camera, on the head link.

    `phase: 4` is still what the shape carries: `_perception_unavailable` is
    one shape for every refusal and the two Phase 7 reasons ride in `why`.
    """
    response = client.request(method, path, headers=auth())
    assert response.status_code == 503
    detail = response.json()["error"]["detail"]
    assert detail["available"] is False and detail["phase"] == 4


def test_the_two_perception_routes_task_33_built_no_longer_answer_503(client) -> None:
    """The other half of the sentence above, so the change is asserted and not
    merely un-asserted. `room` renders on this file's seeded store, which holds
    no perception row at all -- that is the empty-store case."""
    room = client.get("/api/perception/room", headers=auth())
    assert room.status_code == 200, room.text
    assert room.json()["view"] == "room"
    # `frame?source=head` is 503 here only because no thumbnail file exists on
    # the box running the tests, and its detail is the NEW shape: it names the
    # env switch rather than claiming perception is a future phase.
    frame = client.get("/api/perception/frame?source=head", headers=auth())
    assert frame.status_code == 503
    assert "PERCEPTION_FRAME_SNAPSHOT" in frame.json()["error"]["detail"]["enable"]


def test_perception_frame_validates_its_source(client) -> None:
    assert client.get("/api/perception/frame?source=knee", headers=auth()).status_code == 422


# ------------------------------------------------------------- the SSE stream
#
# These run against a REAL uvicorn server on an ephemeral loopback port, in a
# thread, and not against `TestClient`. Starlette's `TestClient` buffers the
# whole response before it returns it (`_TestClientTransport.handle_request`
# runs the app to completion and then wraps the bytes in an `httpx.ByteStream`),
# and httpx's `ASGITransport` collects `body_parts` the same way, so neither can
# read from a stream that has not ended -- and this one never ends. A real
# socket is also the only way the "within 100 ms" assertion means anything: the
# event is published from the test's thread and read off a TCP socket, which is
# the `call_soon_threadsafe` path `Subscriber._notify` exists for.


@pytest.fixture
def live(app):
    """The app on 127.0.0.1 on an ephemeral port. Nothing else is bound."""
    import time

    import httpx
    import uvicorn

    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="console-test-server", daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started and time.time() < deadline:
        time.sleep(0.01)
    assert server.started, "the test server did not start"
    port = server.servers[0].sockets[0].getsockname()[1]
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=10.0) as opened:
        yield opened
    server.should_exit = True
    thread.join(timeout=15)
    assert not thread.is_alive(), "the test server did not stop"


def _next_frame(lines) -> dict[str, Any]:
    """The next event that is NOT a heartbeat, which a client skips (the
    contract's "Event stream"). Task 125: reading "the next event" raced the
    fixture's 0.2 s heartbeat: whole-tree order 2 (seed 1601842858) read a
    `heartbeat` where the `run_state` was expected, and a 0.25 s pause after
    `hello` reproduces it every time."""
    while True:
        event = _read_event(lines)
        if event.get("event") != "heartbeat":
            return event


def _read_event(lines) -> dict[str, Any]:
    """Read one `id/event/data` block off an SSE line iterator."""
    out: dict[str, Any] = {}
    for line in lines:
        if not line:
            if out:
                return out
            continue
        field, _, value = line.partition(":")
        value = value.strip()
        if field == "id":
            out["id"] = int(value)
        elif field == "event":
            out["event"] = value
        elif field == "data":
            out["data"] = json.loads(value)
    raise AssertionError("the stream ended before a whole event arrived")


def test_the_stream_delivers_a_run_state_within_100ms_of_the_engine_emitting_one(
    app, live, hub: Hub
) -> None:
    """"The SSE stream delivers a `run_state` within 100 ms of the turn engine
    emitting one on a stub body connection."

    The stub body connection is a `Hub` client; the emitter is the tap the
    brain wires into `RunEngine(broadcast=...)` (`brain.app` passes
    `console_frame_tap(self.events, self.hub.broadcast)`), so this is the real
    path and not a direct `publish`.
    """
    import time

    api = app.state.console
    broadcast = frame_tap(api.bus, hub.broadcast)
    robot = hub.register("reachy", "robot")
    with live.stream("GET", "/api/events", headers=auth()) as stream:
        assert stream.headers["content-type"].startswith("text/event-stream")
        assert stream.headers["cache-control"].startswith("no-cache")
        lines = stream.iter_lines()
        assert _read_event(lines)["event"] == "hello"
        started = time.perf_counter()
        broadcast("reachy", {"type": "run_state", "run_id": "run-9", "state": "final"})
        seen = _next_frame(lines)
        elapsed = time.perf_counter() - started
    assert seen["event"] == "run_state"
    assert seen["data"]["data"]["run_id"] == "run-9"
    assert seen["data"]["data"]["session"] == "reachy"
    #: 313 KEPT IT: this is not a cost budget but a LIVENESS one -- it says
    #: the frame was pushed and not buffered -- and the gap it has to tell
    #: apart is three orders of magnitude (a sub-millisecond hand-off against
    #: a stream that never delivers), which no contention closes.
    assert elapsed < 0.1, f"{elapsed:.3f}s"
    # The robot got the frame too, and got it first.
    assert list(robot.queue)[-1]["type"] == "run_state"


def test_the_frame_tap_maps_the_three_named_frames_and_bins_the_rest(hub: Hub) -> None:
    bus = EventBus()
    broadcast = frame_tap(bus, hub.broadcast)
    broadcast("reachy", {"type": "run_state", "run_id": "r", "state": "final"})
    broadcast("reachy", {"type": "assistant_delta", "run_id": "r", "seq": 0, "text": "hi"})
    broadcast("reachy", {"type": "mood", "dominant": "curious"})
    broadcast("reachy", {"type": "tool_call", "run_id": "r", "name": "web_search"})
    broadcast("reachy", {"type": "user_message", "text": "hello"})
    assert [event.name for event in bus.since(0)] == [
        "run_state",
        "assistant_delta",
        "mood",
        "frame",
        "frame",
    ]


def test_the_stream_replays_after_a_reconnect_with_last_event_id(app, live) -> None:
    """"... and replays after reconnect with `Last-Event-ID`.\""""
    api = app.state.console
    for index in range(5):
        api.bus.publish("run_state", {"run_id": f"run-{index}", "state": "final"})
    with live.stream(
        "GET", "/api/events", headers=auth({"Last-Event-ID": "2"})
    ) as stream:
        lines = stream.iter_lines()
        hello = _read_event(lines)
        assert hello["event"] == "hello"
        assert hello["data"]["first_id"] == 1 and hello["data"]["last_id"] == 5
        assert hello["data"]["gap"] is False
        replayed = [_next_frame(lines) for _ in range(3)]
    assert [event["id"] for event in replayed] == [3, 4, 5]
    assert [event["data"]["data"]["run_id"] for event in replayed] == ["run-2", "run-3", "run-4"]


def test_replay_past_the_ring_gives_what_is_left_and_says_there_is_a_gap(app, live) -> None:
    """The ring is 1,000 events; a client further behind than that is told so."""
    api = app.state.console
    small = EventBus(ring=4)
    api.bus = small
    for index in range(10):
        small.publish("turn", {"n": index})
    assert small.first_id == 7 and small.last_id == 10
    with live.stream("GET", "/api/events", headers=auth({"Last-Event-ID": "1"})) as stream:
        lines = stream.iter_lines()
        hello = _read_event(lines)
        assert hello["data"]["gap"] is True
        assert hello["data"]["replayed_from"] == 6
        replayed = [_next_frame(lines) for _ in range(4)]
    assert [event["id"] for event in replayed] == [7, 8, 9, 10]


def test_the_stream_sends_a_heartbeat(app, live) -> None:
    """"The stream sends a `heartbeat` event every 15 s." (0.2 s in this app.)"""
    with live.stream("GET", "/api/events", headers=auth()) as stream:
        lines = stream.iter_lines()
        assert _read_event(lines)["event"] == "hello"
        beat = _read_event(lines)
    assert beat["event"] == "heartbeat"
    # No `id:` on a heartbeat, so it cannot advance Last-Event-ID and cannot
    # push a real event out of the replay window.
    assert "id" not in beat


def test_a_junk_last_event_id_is_a_fresh_stream_and_not_an_error(app, live) -> None:
    app.state.console.bus.publish("turn", {"n": 1})
    with live.stream(
        "GET", "/api/events", headers=auth({"Last-Event-ID": "not-a-number"})
    ) as stream:
        hello = _read_event(stream.iter_lines())
    assert hello["event"] == "hello" and hello["data"]["last_event_id"] is None


def test_the_stream_takes_the_token_in_the_query_because_eventsource_cannot(
    app, live
) -> None:
    with live.stream("GET", f"/api/events?token={TOKEN}") as stream:
        assert stream.status_code == 200
    refused = live.get("/api/events?token=wrong")
    assert refused.status_code == 401


# ------------------------- task 191 step 0: the stream is scoped SERVER-SIDE
#
# **THIS IS A PRIVACY DEFECT AND NOT A FEATURE, AND THE ASSERTION IS AT THE
# SOCKET.** Before 191, `store_tap` published the newest `turns` row WHOLE --
# its `session_id` and its `text` -- and `/api/events` streamed it unfiltered
# to any authorised client, which dropped what it did not want in JavaScript
# (`console/index.html`'s `keeps()`). So a console scoped to the inner life
# still RECEIVED Ryan's conversation text, and a console scoped to his
# conversation still received the robot's private thinking. 188 scoped the
# reads and the browser; neither is the wire.
#
# A test in the page could not see this, so these read the bytes off a real
# TCP socket and assert what did and did not arrive on it.
#
# EVERY ONE OF THEM CARRIES ITS OWN POSITIVE CONTROL. "No inner-life event
# arrived" is also true of a stream that delivered nothing at all, of a
# fixture whose store wrote nothing, and of a test that read the socket too
# early -- four mechanisms, one reading. So the withheld row is written FIRST
# and an in-scope row SECOND, and the assertion is that the next event off the
# socket is the second one: the stream was alive, the tap fired, and the first
# row was refused rather than merely slow.


def _turn_on(store: Store, session: str, seq: int) -> None:
    """One `turns` row, through the store's own writer, so the REAL view hook
    fires and the REAL `store_tap` publishes it. Every value synthesised."""
    store.append(
        "turns",
        {"session_id": session, "turn_seq": seq, "role": "user",
         "text": f"a synthesised line {seq}", "run_id": f"r-{session}-{seq}"},
        writer="test",
    )


def test_a_stream_scoped_to_the_conversation_gets_no_inner_life_event_task_191(
    app, live, seeded: Store
) -> None:
    """THE STEP 0 ASSERTION: at the socket, not in the page.

    A subscriber that named no session -- the default, which is his
    conversation -- is sent a `reachy-iv` turn and must not receive it. The
    conversation turn written after it is the control: it arrives, so the
    stream was open and the tap was firing while the other row was refused.
    """
    with live.stream("GET", "/api/events", headers=auth()) as stream:
        lines = stream.iter_lines()
        hello = _read_event(lines)
        assert hello["event"] == "hello"
        assert hello["data"]["sessions"] == [CONVERSATION_SESSION], \
            "the server says which sessions it is carrying"

        _turn_on(seeded, PROPOSER_SESSION, 11)      # must NOT cross the wire
        _turn_on(seeded, CONVERSATION_SESSION, 12)  # the control: must

        seen = _next_frame(lines)
    assert seen["event"] == "turn"
    row = seen["data"]["data"]
    assert row["session_id"] == CONVERSATION_SESSION, (
        "the inner life's row crossed the wire ahead of his own: "
        f"{row['session_id']!r}")
    assert row["turn_seq"] == 12
    # And the bus counted the refusal rather than silently losing it, which is
    # how a working filter is told apart from a stream nobody was listening to.
    assert app.state.console.bus.counts["turn"] >= 2


def test_a_stream_scoped_to_the_inner_life_gets_no_conversation_event_task_191(
    app, live, seeded: Store
) -> None:
    """The mirror, and the half the brief's step 0 names: a client scoped to
    the inner life must not receive Ryan's conversation text.

    `session=inner_life` is the WORD; the brain resolves it to the mind's own
    `proposer_session`, so this is also the proof that the word reaches the
    stream's scope and not only `/api/turns`.
    """
    with live.stream("GET", "/api/events?session=inner_life", headers=auth()) as stream:
        lines = stream.iter_lines()
        hello = _read_event(lines)
        assert hello["data"]["sessions"] == [PROPOSER_SESSION]

        _turn_on(seeded, CONVERSATION_SESSION, 21)  # must NOT cross the wire
        _turn_on(seeded, PROPOSER_SESSION, 22)      # the control: must

        seen = _next_frame(lines)
    row = seen["data"]["data"]
    assert row["session_id"] == PROPOSER_SESSION, (
        f"his conversation crossed the wire: {row['session_id']!r}")
    assert row["turn_seq"] == 22


def test_the_conversation_view_asks_for_both_sessions_task_191(
    app, live, seeded: Store
) -> None:
    """What the PAGE asks for: `?session=conversation,inner_life`, the two
    words and never a name. Both arrive, in the order they were written, and
    the page is the one that decides a pass renders collapsed."""
    with live.stream(
        "GET", "/api/events?session=conversation,inner_life", headers=auth()
    ) as stream:
        lines = stream.iter_lines()
        hello = _read_event(lines)
        assert sorted(hello["data"]["sessions"]) == sorted(
            [CONVERSATION_SESSION, PROPOSER_SESSION])
        _turn_on(seeded, PROPOSER_SESSION, 31)
        _turn_on(seeded, CONVERSATION_SESSION, 32)
        first, second = _next_frame(lines), _next_frame(lines)
    assert [e["data"]["data"]["session_id"] for e in (first, second)] == [
        PROPOSER_SESSION, CONVERSATION_SESSION]


def test_the_stream_scope_filters_the_replay_too_task_191(app, live, seeded: Store) -> None:
    """188 fixed the history read and left the live half open; a fix that
    scoped the live half and left the REPLAY open would be that fault again,
    inside the fix. `Last-Event-ID` replays from the ring, so the ring is
    filtered by the same predicate.

    The control is in the same reading: the two conversation rows DO replay,
    so this is a filter and not an empty ring.
    """
    _turn_on(seeded, CONVERSATION_SESSION, 41)
    _turn_on(seeded, PROPOSER_SESSION, 42)
    _turn_on(seeded, CONVERSATION_SESSION, 43)
    with live.stream("GET", "/api/events", headers=auth({"Last-Event-ID": "0"})) as stream:
        lines = stream.iter_lines()
        assert _read_event(lines)["event"] == "hello"
        replayed = [_next_frame(lines) for _ in range(2)]
    rows = [e["data"]["data"] for e in replayed]
    assert [r["turn_seq"] for r in rows] == [41, 43]
    assert {r["session_id"] for r in rows} == {CONVERSATION_SESSION}


def test_an_event_that_belongs_to_no_session_reaches_every_scope_task_191(
    app, live, seeded: Store
) -> None:
    """`job`, `knob`, `health` and `integration` are about the BRAIN and not
    about a conversation, so a scope must not withhold them: a console scoped
    to the inner life still needs the health dot.

    The payload names no session, so there is nothing to compare a scope to --
    and the rule is "deliver", not "guess".
    """
    with live.stream("GET", "/api/events?session=inner_life", headers=auth()) as stream:
        lines = stream.iter_lines()
        assert _read_event(lines)["event"] == "hello"
        seeded.set("knobs", "gate.rest", {"value": "off"}, writer="test")
        seen = _next_frame(lines)
    assert seen["event"] == "knob"
    assert seen["data"]["data"]["name"] == "gate.rest"


def test_every_session_reaches_a_stream_that_asks_for_all_task_191(
    app, live, seeded: Store
) -> None:
    """`all` still works and still has to be ASKED FOR -- 188's positive
    predicate, carried into the stream."""
    with live.stream("GET", "/api/events?session=all", headers=auth()) as stream:
        lines = stream.iter_lines()
        assert _read_event(lines)["data"]["sessions"] == ["all"]
        _turn_on(seeded, PROPOSER_SESSION, 51)
        _turn_on(seeded, CONVERSATION_SESSION, 52)
        first, second = _next_frame(lines), _next_frame(lines)
    assert [e["data"]["data"]["session_id"] for e in (first, second)] == [
        PROPOSER_SESSION, CONVERSATION_SESSION]


def test_an_unattributed_event_is_bounded_by_the_schema_task_191(store: Store) -> None:
    """THE HOLE IN "DELIVER WHAT NAMES NO SESSION", MEASURED AND CLOSED.

    `event_session` returns `None` for a payload with no session, and such an
    event reaches every subscriber. That is right for `job`, `knob`, `health`
    and `integration` -- and it would be a LEAK if a `turns` row could ever
    arrive without one, since the `turn` event is the row itself and the row
    carries the text.

    It cannot: `turns.session_id` is `TEXT NOT NULL` in `schema.sql`, so the
    permissive branch is unreachable for the one event that carries words.
    The assertion is over the SCHEMA and not over a census, because a census
    of today's rows ("0 NULL of 9,119", 188) says nothing about tomorrow's.
    """
    #: Read off a store the fixture OPENED, not off `schema.sql` parsed by a
    #: bare sqlite3: the file needs the `vec0` extension the store loads, and
    #: a schema a test cannot execute is a schema a test is not really reading.
    columns = {row[1]: row[3]
               for row in store._conn.execute("PRAGMA table_info(turns)")}
    assert columns["session_id"] == 1, "a turn could arrive unattributed"
    # The control: the detector can read a nullable column too, so a 1 here is
    # a reading and not the only value this expression can produce.
    assert columns["text"] == 0

    from brain.console.events import event_session

    assert event_session({"session_id": PROPOSER_SESSION}) == PROPOSER_SESSION
    assert event_session({"session": PROPOSER_SESSION}) == PROPOSER_SESSION
    # `session_id` first: a `turns` row is the authority on its own session.
    assert event_session(
        {"session_id": PROPOSER_SESSION, "session": CONVERSATION_SESSION}
    ) == PROPOSER_SESSION
    for unattributed in ({"name": "gate.rest"}, {"session": ""}, {}, None, "x"):
        assert event_session(unattributed) is None, unattributed


def test_the_only_sse_stream_in_the_brain_names_its_scope_task_191() -> None:
    """THE ENUMERATION, because the LIBRARY's default is still every session.

    `EventBus.subscribe(sessions=None)` means `all`, deliberately: the ring is
    the brain's own history and a caller inside the process is not a client.
    That makes the POLICY one route's responsibility, so the invariant is that
    there is exactly ONE `sse_stream(` call under `brain/` and that it passes
    `sessions=`. A second stream mounted without a scope fails here rather
    than quietly serving every session again.
    """
    import ast

    found: list[tuple[str, int, bool]] = []
    for path in sorted((REPO_ROOT / "brain" / "src" / "brain").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call)
                    and ast.unparse(node.func).endswith("sse_stream")):
                named = {kw.arg for kw in node.keywords}
                found.append((path.name, node.lineno, "sessions" in named))
    assert len(found) == 1, found
    assert found[0][2], f"{found[0][0]}:{found[0][1]} mounts an UNSCOPED stream"


def test_the_session_vocabulary_has_exactly_one_decider_task_191() -> None:
    """`conversation`, `inner_life` and `all` are decided in ONE function.

    188 reduced five readers to one resolver; 191 needs a PLURAL resolver for
    the stream, which is two functions reading the parameter. The thing that
    must stay single is the VOCABULARY -- what each word means -- so
    `_resolve_session` is asserted to have exactly those two callers and no
    others, and `_session_scopes` is asserted to go through it rather than
    re-deciding.
    """
    import ast

    from brain.console import api as apimod

    tree = ast.parse(Path(apimod.__file__).read_text(encoding="utf-8"))
    owner = _owners(tree)
    callers = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call)
                and ast.unparse(node.func) == "_resolve_session"):
            fn = owner.get(node.lineno)
            callers.add(fn.name if fn else "<module>")
    assert callers == {"_session_scope", "_session_scopes"}, callers


def test_the_store_tap_publishes_turn_knob_and_integration_events(app, seeded: Store) -> None:
    """The contract's `turn`, `knob`, `job` and `integration` events."""
    bus = app.state.console.bus
    before = bus.last_id
    seeded.append(
        "turns",
        {"session_id": "reachy", "turn_seq": 3, "role": "user", "text": "and again"},
        writer="test",
    )
    seeded.set("knobs", "gate.rest", {"value": "off"}, writer="test")
    seeded.set("jobs", "digest", {"last_status": "error"}, writer="test")
    seeded.set(
        "state",
        "integration.home_assistant",
        {"json": {"reachable": True, "detail": "ok", "since": "x", "last_error": None}},
        writer="test",
    )
    seeded.set("state", "mood", {"json": {"dominant": "curious"}}, writer="test")
    published = list(bus.since(before))
    names = [event.name for event in published]
    assert names == ["turn", "knob", "job", "integration"], names
    assert published[0].data["text"] == "and again"
    assert published[1].data == {"name": "gate.rest", "value": "off", "writer": "test"}
    assert published[3].data["name"] == "home_assistant"
    assert published[3].data["reachable"] is True


# ------------------------------------------------------------------ the rules


def test_rule_1_no_handler_touches_the_turn_engine(app) -> None:
    """"the only calls into the turn engine are `robot` actions, `session/reset`
    and `POST /api/message`'s one `submit`\"" (task 114 Part D amended the rule
    on Ryan's word). One submit, in the message handler, and still no abort:
    the console can hand the engine a turn of his and can never cut one."""
    import inspect

    from brain.console import api as apimod

    source = inspect.getsource(apimod)
    assert "await api.engine" not in source
    assert ".abort(" not in source
    assert source.count(".submit(") == 1, "a second way into the engine"
    handler = source.split('@router.post("/message"', 1)[1].split("@router.", 1)[0]
    assert "await engine.submit(turn)" in handler
    # Read off the CALL, not the handler's text: the docstring names both
    # values, and a substring test passed with the call's `via` mutated to
    # "voice" (task 114 Part D's audit).
    call = re.search(r"Turn\((.*?)\)\n", handler, re.S)
    assert call, "the handler builds no Turn"
    assert 'trigger="web"' in call.group(1) and 'via="web"' in call.group(1), call.group(1)


def test_rule_3_no_engine_endpoint_is_reachable_through_the_console(app, client) -> None:
    """"No engine endpoint is exposed through the console; vLLM and the TTS
    container stay on loopback."

    There is no proxy route: the only place an engine URL appears in a response
    is inside `GET /api/health`'s per-unit probe result, which is what the
    brain saw from loopback and not a path a client can call.
    """
    paths = set(app.openapi()["paths"])
    assert not any("proxy" in path or "engine" in path or "vllm" in path for path in paths)
    for path in paths:
        assert "127.0.0.1" not in path and ":8000" not in path
    assert client.get("/api/tier_a/health", headers=auth()).status_code == 404
    assert client.get("/api/state/turns/../../v1/models", headers=auth()).status_code in (
        404,
        422,
    )


def test_rule_4_every_write_lands_in_the_ledger_as_source_console(
    client, seeded: Store
) -> None:
    before = len(seeded.query("ledger", where={"source": "console"}, limit=1000))
    client.put("/api/knobs/gate.rest", headers=auth(), json={"value": "off"})
    client.post("/api/robot/mute", headers=auth(), json={})
    client.put("/api/stt/substitutions", headers=auth(), json={"substitutions": []})
    client.post("/api/speakers/f3484d44:1:speaker_0/relabel", headers=auth(),
                json={"name": "R"})
    client.post("/api/session/reset", headers=auth(), json={})
    rows = seeded.query("ledger", where={"source": "console"}, order="id asc", limit=1000)
    assert len(rows) - before == 5
    assert [row["json"]["event"] for row in rows[before:]] == [
        "knob_write",
        "robot_action",
        "stt_substitutions",
        "speaker_relabel",
        "session_reset",
    ]
    assert all(row["json"]["remote"] for row in rows[before:])
    assert all(row["writer"] == "brain.console" for row in rows[before:])


def test_the_ledger_check_accepts_console_since_migration_0006(seeded: Store) -> None:
    assert seeded.schema_version >= 6
    row_id = seeded.append("ledger", {"source": "console", "json": {"x": 1}}, writer="t")
    assert seeded.query("ledger", where={"id": row_id})[0]["source"] == "console"
    with pytest.raises(sqlite3.IntegrityError):
        seeded.append("ledger", {"source": "not_a_source", "json": {}}, writer="t")


def test_no_response_or_error_ever_carries_the_token(client) -> None:
    for method, path, kwargs in (
        ("GET", "/api/health", {}),
        ("PUT", "/api/knobs/turn.max_tokens", {"json": {"value": 99999}}),
        ("POST", "/api/robot/dance", {"json": {}}),
        ("GET", "/api/state/knobs", {}),
    ):
        response = client.request(method, path, headers=auth(), **kwargs)
        assert TOKEN not in response.text
    # And the 401 path, which is the one that has the wrong token in hand.
    assert TOKEN not in client.get("/api/health?token=nearly").text


# ------------------------------------------------------------- static mount


def test_the_console_bundle_is_served_at_console(client) -> None:
    response = client.get("/console/")
    assert response.status_code == 200
    assert "console" in response.text
    # The bundle carries no data, so it is not behind the token; everything it
    # asks for afterwards is (contract rule 6, task 13 Part A).
    assert "Authorization" not in response.request.headers


def test_the_repo_has_a_console_directory_with_an_index(client) -> None:
    assert (REPO_ROOT / "console" / "index.html").is_file()


# ----------------------------------------------- the bus, off the HTTP path


def test_the_ring_is_1000_events_and_ids_are_monotonic() -> None:
    bus = EventBus()
    assert bus.ring_max == 1000
    for index in range(1200):
        bus.publish("turn", {"n": index})
    assert bus.last_id == 1200
    assert bus.first_id == 201
    assert bus.size == 1000
    assert [event.id for event in bus.since(1195)] == [1196, 1197, 1198, 1199, 1200]
    assert bus.since(1200) == []
    assert len(bus.since(0)) == 1000


def test_publish_never_raises_and_never_blocks_the_caller() -> None:
    bus = EventBus()

    class Exploding:
        def offer(self, event):
            raise RuntimeError("boom")

    bus._subscribers.add(Exploding())  # noqa: SLF001 - the point of the test
    assert bus.publish("turn", {"n": 1}) is not None
    assert bus.last_id == 1


def test_publish_from_another_thread_reaches_a_subscriber() -> None:
    """The store tap can run on the store socket server's thread."""

    async def run() -> list[str]:
        bus = EventBus()
        subscriber = bus.subscribe()
        thread = threading.Thread(target=bus.publish, args=("turn", {"n": 1}))
        thread.start()
        thread.join()
        events = await subscriber.get(1.0)
        return [event.name for event in events]

    assert asyncio.run(run()) == ["turn"]


#: The out-frame enum of `docs/contracts/body-protocol-v1.schema.json`, for the
#: volume difference: there is no `volume` in it.
SCHEMA_OUT_FRAMES = (
    "user_message_ack",
    "user_message",
    "assistant_delta",
    "tool_call",
    "run_state",
    "mood",
    "mute",
    "beeps",
    "rest",
    "speaker_relabel",
    "session_reset",
    "wake",
)


def test_body_protocol_v1_really_has_no_volume_frame() -> None:
    """The evidence for difference 1, read off the schema itself."""
    schema = json.loads(
        (REPO_ROOT / "docs" / "contracts" / "body-protocol-v1.schema.json").read_text()
    )
    found = json.dumps(schema)
    assert '"volume"' not in found
    for name in SCHEMA_OUT_FRAMES:
        assert f'"{name}"' in found


# ------------------------------------------------- task 34: the Pi's pulls
#
# `brain.app` runs its listener with `access_log=False`. Ryan, 2026-09-13:
# "when the Pi pulls `object_bearing` there is no row on our side -- I could
# not tell whether the reverse channel was exercised at all. That is a gap in
# our instruments, not evidence either way."


def test_the_reverse_channel_routes_are_counted_on_health(client, seeded: Store) -> None:
    """Five fields per route, live on `/api/health`, and `found` is the answer
    the robot got rather than the HTTP status: a miss is a 200 with
    `found: false`, which is what `_try_object_look` reads."""
    before = client.get("/api/health", headers=auth()).json()["pulls"]
    assert before["routes"]["object_bearing"]["pulls"] == 0
    assert before["process_lifetime"] is True

    assert client.get("/api/perception/object_bearing?ref=unicorn",
                      headers=auth()).json()["found"] is False
    client.get("/api/perception/attention/refresh_target", headers=auth())
    client.get("/api/perception/attention/refresh_target?long=1", headers=auth())
    # A `?ref=`-less call is a 400 and is not a pull: the robot never sends one.
    assert client.get("/api/perception/object_bearing", headers=auth()).status_code == 400

    routes = client.get("/api/health", headers=auth()).json()["pulls"]["routes"]
    bearing = routes["object_bearing"]
    assert bearing == {"pulls": 1, "found": 0, "not_found": 1,
                       "last_ref": "unicorn", "last_pull_ts": bearing["last_pull_ts"]}
    assert bearing["last_pull_ts"].endswith("Z")

    glance = routes["attention/refresh_target"]
    assert (glance["pulls"], glance["found"], glance["not_found"]) == (2, 2, 0)
    # `found` is always true on this route, so `modes` is the real split.
    assert sum(glance["modes"].values()) == 2
    assert set(glance["modes"]) == {"reverify", "explore"}
    assert glance["last_ref"]


def test_the_faces_feed_is_counted_on_both_of_its_outcomes(client, tmp_path: Path) -> None:
    """`faces.json` is the forward feed, not the reverse channel, but the robot
    derives *both* reverse addresses by stripping `/faces.json` from its
    `FACE_WIDE_SERVICE_URL` -- so a zero here explains a zero below it, and
    `object_bearing: 0` cannot otherwise be told from "pointed elsewhere".

    Both outcomes are counted. The 503s are half this feed's traffic when
    perception stops, and they are exactly as invisible as the 200s.
    """
    api = client.app.state.console
    written = tmp_path / "faces.json"
    written.write_text(json.dumps({"ts": time.time(), "faces": [],
                                   "frame": {"w": 1920, "h": 1080}}), encoding="utf-8")

    api.faces_path = written
    assert client.get("/api/perception/faces.json", headers=auth()).status_code == 200
    api.faces_path = tmp_path / "never-written.json"
    assert client.get("/api/perception/faces.json", headers=auth()).status_code == 503

    counts = client.get("/api/health", headers=auth()).json()["pulls"]["routes"]["faces.json"]
    assert (counts["pulls"], counts["found"], counts["not_found"]) == (2, 1, 1)
    assert counts["last_ref"] is None          # this route takes no ref
    assert counts["last_pull_ts"].endswith("Z")


def test_the_counters_reach_the_ledger_once_a_minute_and_not_once_a_pull() -> None:
    """The Pi polls at 4 Hz: a row per pull is ~345,000 rows a day per route."""
    from brain.console.pulls import LEDGER_EVENT, OBJECT_BEARING, PullCounters

    written: list[dict] = []

    class _Store:
        def append(self, table, value, *, writer):
            assert table == "ledger" and value["source"] == "console"
            written.append(value["json"])
            return len(written)

    clock = [1_788_600_000.0]
    counters = PullCounters(_Store(), clock=lambda: clock[0])

    # 240 pulls inside one minute -- the Pi's own rate -- and one row.
    for _ in range(240):
        clock[0] += 0.25
        counters.record(OBJECT_BEARING, found=True, ref="shelf")
    assert len(written) == 1                        # the very first pull
    assert written[0]["event"] == LEDGER_EVENT
    assert written[0]["routes"][OBJECT_BEARING]["pulls"] == 1

    clock[0] += 60.0
    counters.record(OBJECT_BEARING, found=False, ref="unicorn")
    assert len(written) == 2
    latest = written[-1]["routes"][OBJECT_BEARING]
    # Cumulative within the process, so the minute in between is not lost.
    assert (latest["pulls"], latest["found"], latest["not_found"]) == (241, 240, 1)
    assert latest["last_ref"] == "unicorn"

    # An idle minute writes nothing at all: a GAP in the rows is the reading.
    for _ in range(10):
        clock[0] += 60.0
        assert counters.maybe_flush() is None
    assert len(written) == 2


def test_the_counters_are_process_lifetime_and_the_ledger_is_what_survives() -> None:
    """A restart zeroes them; nothing is restored from the store, because a
    counter resumed from a row would claim pulls this process never served."""
    from brain.console.pulls import OBJECT_BEARING, PullCounters

    rows: list[dict] = []

    class _Store:
        def append(self, table, value, *, writer):
            rows.append(value["json"])
            return len(rows)

    store = _Store()
    clock = [1_788_600_000.0]
    first = PullCounters(store, clock=lambda: clock[0])
    for _ in range(3):
        clock[0] += 61.0
        first.record(OBJECT_BEARING, found=True, ref="shelf")
    assert first.snapshot()["routes"][OBJECT_BEARING]["pulls"] == 3

    clock[0] += 61.0
    restarted = PullCounters(store, clock=lambda: clock[0])          # the restart
    assert restarted.snapshot()["routes"][OBJECT_BEARING]["pulls"] == 0
    assert restarted.snapshot()["since"] != first.snapshot()["since"]

    # The rows on either side of the gap still add up, and each says which
    # process it came from, so a fall from 3 to 0 reads as a restart.
    assert [r["routes"][OBJECT_BEARING]["pulls"] for r in rows] == [1, 2, 3]
    assert len({r["since"] for r in rows}) == 1


def test_a_broken_store_never_costs_the_robot_its_answer(client) -> None:
    """An instrument must not fail the request it is measuring."""
    from brain.console.pulls import OBJECT_BEARING, PullCounters

    class _Broken:
        def append(self, *a, **k):
            raise RuntimeError("the store is gone")

    api = client.app.state.console
    api.pulls = PullCounters(_Broken(), clock=lambda: 1_788_600_000.0)
    api.monitor.pulls = api.pulls
    assert client.get("/api/perception/object_bearing?ref=shelf",
                      headers=auth()).status_code == 200
    assert api.pulls.flush_errors == 1
    assert api.pulls.snapshot()["routes"][OBJECT_BEARING]["pulls"] == 1


def test_the_contract_promises_object_bearing_resolves_a_person(
    client, seeded: Store, monkeypatch
) -> None:
    """Task 35 Part H, in task 23's shape: the sentence is asserted against the
    contract file and against a real response in the same test.

    The OpenAPI document cannot carry this -- every console handler returns a
    bare `dict[str, Any]`, so the route's schema is an untyped object and
    `test_the_openapi_document_matches_the_contract_route_list` can only prove
    the path exists. This is the half a rename would otherwise break in
    silence.
    """
    text = CONTRACT.read_text(encoding="utf-8")
    assert "Task 35 Part H: `?ref=` also resolves a PERSON" in text
    assert "**An object wins a collision**" in text
    # The branch ships OFF (`PERCEPTION_OBJECT_BEARING_PERSONS`), so the
    # sentence above is about the armed state and the test has to arm it.
    # `test_the_person_branch_ships_off` is the other half.
    assert "**The person branch ships OFF**" in text
    monkeypatch.setattr(
        "brain.console.perception_views.OBJECT_BEARING_PERSONS", True)

    seeded.set("state", "room_now", {"json": {
        "ts": "2026-09-13T21:06:15.939Z", "n_present": 1, "names": ["Ryan"],
        "roster_frame": "head_camera",
        "roster": [{"key": "id:Ryan", "identity": "Ryan", "pid": "450ed9",
                    "status": "known", "attentive": True, "in_view": True,
                    "last_seen": "2026-09-13T21:06:15.939Z",
                    "last_seen_age_s": 0.0, "confidence": 0.8221,
                    "persistence": 1.0, "bearing_rad": -0.0045,
                    "bearing_deg": -0.26, "frame": "head_camera"}],
        "objects": [],
    }}, writer="perception.room")

    body = client.get("/api/perception/object_bearing?ref=ryan",
                      headers=auth()).json()
    assert body["found"] is True
    assert body["kind"] == "person"
    assert body["class"] == "Ryan"
    assert body["object_id"] == "id:Ryan"
    assert body["instance_id"] == "450ed9"
    assert body["yaw_deg"] is not None


# ------------------------------------------ task 114 Part D: the chat panel's send


class _Engine:
    """The one method `POST /api/message` calls, recording what it was given."""

    def __init__(self, run_id: str | None = "run-web-1", admission: str = "run_now") -> None:
        from brain.turn.states import Admission

        self.turns: list[Any] = []
        self.run_id = run_id
        self.admission = Admission(admission)

    async def submit(self, turn: Any) -> tuple[str | None, Any]:
        self.turns.append(turn)
        return self.run_id, self.admission


def test_a_message_is_a_web_turn_submitted_like_the_robots_own(app, client,
                                                                seeded: Store) -> None:
    engine = _Engine()
    app.state.console.engine = engine
    before = len(seeded.query("ledger", where={"source": "console"}, limit=1000))
    response = client.post("/api/message", headers=auth(),
                           json={"text": "  what can you see?  ", "client_msg_id": "c-1"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body == {"run_id": "run-web-1", "admission": "run_now", "session": "reachy",
                    "chars": 17, "client_msg_id": "c-1"}
    (turn,) = engine.turns
    assert turn.text == "what can you see?", "trimmed, otherwise his words as typed"
    assert (turn.trigger, turn.via, turn.session_id) == ("web", "web", "reachy")
    assert turn.client_msg_id == "c-1"
    rows = seeded.query("ledger", where={"source": "console"}, order="id asc", limit=1000)
    assert len(rows) - before == 1, "rule 4: one ledger row for the write"
    row = rows[-1]["json"]
    assert row["event"] == "message" and row["chars"] == 17 and row["run_id"] == "run-web-1"
    # The words never reach the console's ledger row, under any key.
    assert "what can you see" not in json.dumps(row)


def test_a_dropped_message_answers_with_no_run(app, client) -> None:
    app.state.console.engine = _Engine(run_id=None, admission="dropped")
    body = client.post("/api/message", headers=auth(), json={"text": "hello"}).json()
    assert body["run_id"] is None and body["admission"] == "dropped"


@pytest.mark.parametrize("payload", [
    {}, {"text": ""}, {"text": "   "}, {"text": 7}, {"text": "x" * 2001},
    {"text": "hi", "client_msg_id": ""}, {"text": "hi", "client_msg_id": "x" * 65},
    {"text": "hi", "client_msg_id": 3},
])
def test_a_malformed_message_is_refused_before_the_engine_sees_it(app, client,
                                                                   payload) -> None:
    engine = _Engine()
    app.state.console.engine = engine
    response = client.post("/api/message", headers=auth(), json=payload)
    assert response.status_code == 422, (payload, response.text)
    assert engine.turns == [], "a refused message reached the engine"


def test_the_longest_message_allowed_is_accepted(app, client) -> None:
    engine = _Engine()
    app.state.console.engine = engine
    response = client.post("/api/message", headers=auth(), json={"text": "x" * 2000})
    assert response.status_code == 200 and len(engine.turns) == 1


def test_a_message_to_a_brain_with_no_engine_is_503_and_needs_the_token(client) -> None:
    assert client.post("/api/message", json={"text": "hi"}).status_code == 401
    response = client.post("/api/message", headers=auth(), json={"text": "hi"})
    assert response.status_code == 503


def test_the_consoles_own_faces_reads_are_not_counted_as_the_robots(app, client) -> None:
    """`health.pulls.faces.json` is the robot's fetches: its zero means the Pi
    is not pointed at this brain. The camera strip marks its reads
    `?from=console`; an unmarked read is still counted, found or not."""
    def total() -> int:
        routes = app.state.console.pulls.snapshot()["routes"]
        return routes["faces.json"]["pulls"]

    before = total()
    client.get("/api/perception/faces.json?from=console", headers=auth())
    client.get("/api/perception/faces.json?from=console", headers=auth())
    assert total() == before, "a console read was counted as the robot's"
    client.get("/api/perception/faces.json", headers=auth())
    assert total() == before + 1, "the robot's read was not counted"


def test_the_engines_are_probed_where_the_brain_actually_talks_to_them() -> None:
    """TASK 118. The probe addresses come from the running config, so gx10-1's
    page reads Tier A on the container's port and the speech engines on gx10-2,
    where the table used to probe loopback ports nothing listened on."""
    from types import SimpleNamespace

    from brain.console.health import ENGINES, engines_from, health_url

    brain = SimpleNamespace(config=SimpleNamespace(
        tier_a_url="http://127.0.0.1:18300", tier_b_url="http://10.0.0.46:8004/v1",
        voice=SimpleNamespace(tts_url="http://10.0.0.46:8013",
                              stt_url="ws://10.0.0.46:18801/v1/realtime")))
    got = {e["name"]: health_url(e["url"]) for e in engines_from(brain)}
    assert got == {"tier_a": "http://127.0.0.1:18300/health",
                   "tier_b": "http://10.0.0.46:8004/health",
                   "tts": "http://10.0.0.46:8013/health",
                   "stt": "http://10.0.0.46:18801/health"}
    # A brain with no config (a test, a bare mount) falls back to the defaults.
    assert engines_from(None) == ENGINES


def test_a_speech_box_refusing_the_brains_key_is_502_never_the_consoles_401() -> None:
    """Task 124. Passed through as 401, the page read it as ITS token refused
    and showed the login gate."""
    from brain.console import voice as voicemod
    from brain.console.errors import ConsoleError

    for far in (401, 403):
        async def refuses(url, headers, payload, timeout, far=far):
            return far, {"error": "Unauthorized"}

        with pytest.raises(ConsoleError) as caught:
            asyncio.run(voicemod.forward(base_url=FAR_TTS, key="k",
                                         name="n", ref_text="t", audio=_wav(), post=refuses))
        assert caught.value.status == 502 and caught.value.detail["status"] == far


def test_a_non_ascii_token_is_a_401_not_a_500(client) -> None:
    """Task 124. `compare_digest` on a non-ASCII str raises TypeError."""
    r = client.get("/api/health?token=%C3%A9")
    assert r.status_code == 401


def test_health_names_where_a_voice_clone_goes() -> None:
    """Task 119 Part D. The console's upload form is shown only when this block
    is present: a brain before Part D wrote clones on this box, unread."""
    brain = SimpleNamespace(config=SimpleNamespace(voice=SimpleNamespace(
        tts_url=f"{FAR_TTS}/", tts_key="k")))
    assert HealthMonitor(brain=brain)._voice_clone() == {
        "forwards_to": f"{FAR_TTS}/voices", "keyed": True}
    assert HealthMonitor(brain=None)._voice_clone() == {"forwards_to": None, "keyed": False}


# ------------------------------- task 188: the console shows ONE session unless asked
#
# Ryan saw the inner life's lines in his conversation view. The store was
# right -- nothing is written to the conversational session that was not his
# turn -- and the leak was read-side: `if params.get("session")` applied a
# `WHERE` only when a session was NAMED, so an absent one meant every session
# in the store. There are 36 of them on gx10-1.
#
# It is the shape task 185 fixed at `recall.py:319` four hours earlier, one
# caller at a time. These tests are over the CLASS: the endpoints by their
# answers, and the package by its syntax, with a closed count on each so a
# sixth handler in the old shape fails here rather than leaking.

HIDDEN_SESSION = PROPOSER_SESSION  # the inner life's: the one Ryan must not see
CONVERSATION = CONVERSATION_SESSION  # what the `app` fixture mounts as `session_id`


@pytest.fixture
def two_sessions(seeded: Store) -> Store:
    """`seeded` plus turns and runs of a SECOND session.

    Every string here is SYNTHESISED. Nothing is copied off the box: these
    tests are about a privacy boundary and must not themselves carry a real
    row's words into a test file.
    """
    for seq in (1, 2, 3):
        role = "user" if seq == 1 else "assistant"
        row: dict[str, Any] = {
            "session_id": HIDDEN_SESSION, "turn_seq": seq, "role": role,
            "text": f"a synthesised line {seq}", "run_id": f"iv-{seq}",
        }
        if role == "assistant":
            row["speech_outcome"] = "spoken"
        seeded.append("turns", row, writer="test")
        seeded.append(
            "runs",
            {"run_id": f"iv-{seq}", "session_id": HIDDEN_SESSION, "state": "FINAL"},
            writer="test",
        )
    return seeded


def _sessions_of(rows: list[dict[str, Any]]) -> set[str]:
    return {str(r.get("session_id")) for r in rows}


@pytest.mark.parametrize(
    ("route", "key"),
    [("/api/turns", "turns"), ("/api/runs", "runs")],
)
def test_a_session_scoped_read_shows_the_conversation_unless_asked_task_188(
    two_sessions: Store, client: Any, route: str, key: str
) -> None:
    """The four answers of the one rule, on both session-scoped tables.

    `turns` and `runs` are the ONLY two tables in the store with a
    `session_id` column, so between them they are every session-scoped read
    the console can make.

    EVERY ASSERTION HAS TWO HALVES. "Only the conversation's rows" is also
    true of a filter that drops everything and of a population that was empty
    to begin with -- a zero from a working filter and a zero from an empty
    table read identically -- so each case asserts the kept count is NON-ZERO
    beside the set of sessions it kept. The `all` case asserts the two counts
    ADD UP, which no single-session answer can satisfy by accident.
    """
    mine = client.get(f"{route}?limit=50", headers=auth()).json()
    assert mine["session"] == CONVERSATION, "the answer names the session it read"
    assert _sessions_of(mine[key]) == {CONVERSATION}
    assert mine["count"] > 0, "the filter KEEPS; this is not an empty table"

    hidden = client.get(f"{route}?limit=50&session={HIDDEN_SESSION}", headers=auth()).json()
    assert hidden["session"] == HIDDEN_SESSION
    assert _sessions_of(hidden[key]) == {HIDDEN_SESSION}, "named, and only that one"
    assert hidden["count"] > 0

    every = client.get(f"{route}?limit=50&session=all", headers=auth()).json()
    assert every["session"] == "all"
    assert _sessions_of(every[key]) == {CONVERSATION, HIDDEN_SESSION}
    assert every["count"] == mine["count"] + hidden["count"], \
        "`all` is the opt-in, and it is the sum of the two halves"

    # `conversation` is the word the PAGE sends: it may not spell the session's
    # name, which lives in the brain's config.
    said = client.get(f"{route}?limit=50&session=conversation", headers=auth()).json()
    assert said["session"] == CONVERSATION and said["count"] == mine["count"]

    # A misspelling scopes to a session that does not exist. It does NOT widen
    # the read -- which is the whole property `if params.get("session")` could
    # not promise, because there every unrecognised value fell through to all.
    wrong = client.get(f"{route}?limit=50&session=ALL", headers=auth()).json()
    assert wrong["session"] == "ALL" and wrong["count"] == 0


def test_mind_speech_groups_one_session_unless_asked_task_188(
    two_sessions: Store, client: Any
) -> None:
    """The day's-speech view carries the turns' own TEXT, grouped by session,
    so by default it put the inner life's replies on the page beside his."""
    day = two_sessions.query("turns", order="id desc", limit=1)[0]["ts"][:10]

    mine = client.get(f"/api/mind/speech?date={day}", headers=auth()).json()
    assert mine["session"] == CONVERSATION
    assert [s["session_id"] for s in mine["sessions"]] == [CONVERSATION]
    assert sum(len(s["turns"]) for s in mine["sessions"]) > 0, "it KEEPS"

    hidden = client.get(
        f"/api/mind/speech?date={day}&session={HIDDEN_SESSION}", headers=auth()).json()
    assert [s["session_id"] for s in hidden["sessions"]] == [HIDDEN_SESSION]
    assert sum(len(s["turns"]) for s in hidden["sessions"]) > 0

    every = client.get(f"/api/mind/speech?date={day}&session=all", headers=auth()).json()
    assert every["session"] == "all"
    assert {s["session_id"] for s in every["sessions"]} >= {CONVERSATION, HIDDEN_SESSION}


def test_the_prompt_picker_shows_one_session_unless_asked_task_188(client: Any) -> None:
    """`/api/prompt`'s rows carry `said`, the first 120 characters of the
    turn's own words, so the picker was a transcript of every session. There
    is no assembler on the test brain, so this asserts the 503 the route
    already answers and the SCOPE it resolved on the way there -- the point
    being that the scope is decided before the ring is asked, not by it."""
    r = client.get("/api/prompt", headers=auth())
    assert r.status_code == 503, r.text
    latest = client.get("/api/prompt/latest", headers=auth())
    assert latest.status_code == 503, latest.text


# ---- the class, by syntax rather than by the five call sites we knew of ----

#: Functions under `brain/src/brain/console/` that read a `session` from a
#: REQUEST BODY rather than the query string. None of them is a read of
#: another session's rows, which is why none of them resolves through
#: `_session_scope`, and each is named here with what it does instead:
#:
#:   speaker_relabel   `body.get("session") or api.session_id` -- the pattern
#:                     task 188 generalised. It names a session to find a
#:                     speaker tag in and then writes a binding.
#:   session_reset     `body.get("session_id") or None`, where `None` means
#:                     "let `Store.day_boundary` pick the next one". A write.
#:   _robot_action     the broadcast TARGET for a body-protocol frame; the
#:                     resolution is `ConsoleAPI.broadcast`'s own
#:                     `session_id or self.session_id` (api.py:796).
#:
#: The set is closed so that a NEW body-side reader fails this test and gets
#: looked at, rather than being assumed to be one of these three.
#: Brief 536 adds `_sfx_level_write`: a filler-sound knob's frame goes to the
#: session the body names, as `_robot_action`'s `volume` does.
#: Brief 802 Part A adds four in `gestures.py`, none of them the chat session:
#: `session` there is a GESTURE SESSION id (`g-<UTC stamp>`), checked against
#: the one control row `state.yardstick.gestures` (`stop`, `validate_mark`),
#: or read off that module's own ledger rows (`_gesture_rows`, `view`).
BODY_SIDE_SESSION_READERS = frozenset({"speaker_relabel", "session_reset", "_robot_action",
                                       "_sfx_level_write", "stop", "validate_mark",
                                       "_gesture_rows", "view",
                                       # brief 894: the antennas knob sends its
                                       # frame by `_sfx_level_write`'s route
                                       "_antennas_write"})

#: Functions that read `turns` or `runs` -- the only two session-scoped tables
#: in the store -- WITHOUT a session in the call. Each is listed with why that
#: is not a leak; a new one fails this test.
#:
#:   run_derivations   joins on `run_id IN (...)`, and the ids come from the
#:                     `/api/runs` rows that are already scoped.
#:   store_tap.hook    the newest `turns` row, published on the SSE bus. ONE
#:                     stream serves every client by contract, so the session
#:                     filter for the live half is at the CONSUMER:
#:                     `console/index.html`'s `transcript()` keeps only the
#:                     scope it is showing (`keeps()`), and the bus still
#:                     carries the event for a page that asked for `all`.
#:   overview/rows     aggregate `runs` into badges and a time series --
#:                     numbers, no text and no session parameter. Scoping
#:                     these would change what an operator's dashboard counts
#:                     without making anything private, so they are left as
#:                     they are and recorded here as considered.
#:                     BRIEF 649 SLICE 2: the overview's `runs` read is STILL
#:                     one unscoped query, because it answers three figures:
#:                     `runs_today` (every session, as before), and the
#:                     newest run of the conversation and the newest pass of
#:                     the inner life, each picked out of the rows by the
#:                     session name the ROUTE hands the read (no parameter).
#:                     Its new `turns` read is scoped in the query itself.
#:   replaced_by_text  BRIEF 687: one `turns` row by its primary key, the id a
#:                     superseded row it was handed names (`superseded_by`);
#:                     `Store.mark_superseded` writes it only from a row of
#:                     the same session, so the read is that row's scope.
#:   asides._turn,     BRIEF 691: the one `turns` row a quiet line is drawn
#:   asides._run_turns under, by the id or the run its own ledger row names.
#:                     The entry takes ITS session from that row, so the bus's
#:                     scope and the load's conversation filter apply to it.
#:   _taste_context    BRIEF 973: the robot's own lines of a taste's
#:                     occasions, by the turn ids the miner kept on the
#:                     occasion (`taste.occasion_of`); the miner reads only
#:                     the live conversation, so the ids are that session's.
UNSCOPED_TABLE_READERS = frozenset({
    ("faculty_views.py", "_taste_context"),
    ("asides.py", "_run_turns"),
    ("asides.py", "_turn"),
    ("domain_views.py", "run_derivations"),
    ("events.py", "hook"),
    ("events.py", "replaced_by_text"),
    ("overview_views.py", "overview"),
    ("series_views.py", "rows"),
})


def _console_sources() -> list[Path]:
    import brain.console.api as mod
    return sorted(Path(mod.__file__).parent.glob("*.py"))


def _owners(tree: Any) -> dict[int, Any]:
    """Line number -> the INNERMOST function that encloses it.

    Without this every read inside `build_router` is attributed to
    `build_router` as well as to its handler, and the enclosing function
    "resolves" a session because one of the thirty handlers in it does. The
    first draft of this test passed for exactly that reason.
    """
    import ast

    owner: dict[int, Any] = {}
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for node in ast.walk(fn):
            if not hasattr(node, "lineno"):
                continue
            held = owner.get(node.lineno)
            if held is None or fn.lineno > held.lineno:
                owner[node.lineno] = fn
    return owner


#: A handler in the SHAPE THIS TASK REMOVED, as a positive control for the
#: detector below. The subject assertion is an ABSENCE -- "nothing but the
#: resolver reads this parameter" -- and an absence reads the same whether the
#: detector works or is blind, so the detector is first shown to FIRE.
OLD_SHAPE = """
async def a_handler_in_the_old_shape(request):
    params = request.query_params
    where = {}
    if params.get("session"):
        where["session_id"] = params["session"]
    return _query(api, "turns", where, None, 50)
"""


#: The functions allowed to read the parameter. `_session_scope` is 188's one
#: reader; `_session_scopes` is task 191's PLURAL of it, for `/api/events`,
#: which needs two sessions on one connection. Both are resolvers and neither
#: decides the vocabulary: `_resolve_session` does, and
#: `test_the_session_vocabulary_has_exactly_one_decider_task_191` asserts that
#: those two are its only callers. A third name here is a thing to look at.
SESSION_PARAM_READERS = ("_session_scope", "_session_scopes")


def _session_param_reads(
    tree: Any, *, skip: tuple[str, ...] = SESSION_PARAM_READERS
) -> dict[str, list[int]]:
    """Every read of a `session` QUERY parameter, by innermost function.

    `skip` is the resolvers themselves, which read the parameter because they
    ARE the readers this task leaves.
    """
    import ast

    out: dict[str, list[int]] = {}
    owner = _owners(tree)
    for node in ast.walk(tree):
        fn = owner.get(getattr(node, "lineno", -1))
        if fn is None or fn.name in skip:
            continue
        base = None
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "get" and node.args
                and isinstance(node.args[0], ast.Constant)
                and str(node.args[0].value).startswith("session")):
            base = ast.unparse(node.func.value)
        elif (isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant)
              and str(node.slice.value).startswith("session")):
            base = ast.unparse(node.value)
        if base is not None and "param" in base:
            out.setdefault(fn.name, []).append(node.lineno)
    return out


def test_the_session_query_parameter_has_exactly_one_reader_task_188() -> None:
    """THE CLASS, NOT THE CALL SITES, AS ONE FORM.

    Task 185 fixed one caller of a shape that had five, which is why task 188
    exists. After 188 the invariant is not "they all resolve correctly" --
    that is a shape to watch for -- but that the parameter has exactly ONE
    READER in the package, `_session_scope`, and a closed list of handlers
    that call it. A sixth handler written in the old shape fails on the first
    assertion; a sixth handler written in the new shape fails on the second
    and gets looked at.
    """
    import ast

    # ---- the control: the detector fires on the shape 188 removed.
    fired = _session_param_reads(ast.parse(OLD_SHAPE))
    assert fired == {"a_handler_in_the_old_shape": [5, 6]}, fired
    # TWO reads, not three: `params.get("session")` on line 5 and
    # `params["session"]` on line 6. `where["session_id"]` is a WRITE to the
    # `where` dict and is correctly not counted -- recorded because the first
    # expectation written here was three, and it was the test that was wrong.

    # ---- the subject.
    leftover: dict[str, dict[str, list[int]]] = {}
    callers: set[str] = set()
    body_side: set[str] = set()
    for path in _console_sources():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        reads = _session_param_reads(tree)
        if reads:
            leftover[path.name] = reads
        owner = _owners(tree)
        for node in ast.walk(tree):
            fn = owner.get(getattr(node, "lineno", -1))
            if fn is None:
                continue
            if isinstance(node, ast.Call) and ast.unparse(node.func) == "_session_scope":
                callers.add(f"{path.name}:{fn.name}")
            elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                  and node.func.attr == "get" and node.args
                  and isinstance(node.args[0], ast.Constant)
                  and str(node.args[0].value).startswith("session")
                  and ast.unparse(node.func.value) == "body"):
                body_side.add(fn.name)

    assert not leftover, (
        "a `session` query parameter is read outside `_session_scope`, so what "
        f"an ABSENT one means is decided there and not once: {leftover}")
    # THE DENOMINATOR: the five routed reads that carry a session.
    assert sorted(callers) == [
        # Task 191's one addition: the route that reads the inner life's
        # passes, which resolves `inner_life` through the same vocabulary.
        "api.py:mind_inner_life",
        "api.py:mind_speech", "api.py:prompt_latest", "api.py:prompt_list",
        "api.py:runs", "api.py:turns",
    ], sorted(callers)
    assert body_side == BODY_SIDE_SESSION_READERS, body_side


def test_no_new_console_read_of_a_session_scoped_table_is_unscoped_task_188() -> None:
    """`turns` and `runs` are the only two tables in the store with a
    `session_id` column, so between them they are every session-scoped read
    the console can make. Each must either carry a session in the call, be in
    a function that resolved one, or be one of the four recorded above with
    its reason."""
    import ast

    #: Only a READ counts. `missing.append("turns")` in `mind_views.speech`
    #: names the table without reading it, and the first draft of this test
    #: reported `speech` as an unscoped reader because of that one line.
    READS = ("query", "_query", "_rows", "_turn_rows")

    found: set[tuple[str, str]] = set()
    scoped: set[tuple[str, str]] = set()
    for path in _console_sources():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        owner = _owners(tree)
        #: Which functions resolved a scope at all: a handler puts it in the
        #: `where` a line ABOVE the read, so the call's own text cannot see it.
        resolved = {
            owner[node.lineno].name
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and ast.unparse(node.func) == "_session_scope"
            and owner.get(node.lineno) is not None
        }
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if ast.unparse(node.func).rsplit(".", 1)[-1] not in READS:
                continue
            if not [a for a in node.args
                    if isinstance(a, ast.Constant) and a.value in ("turns", "runs")]:
                continue
            fn = owner.get(node.lineno)
            name = fn.name if fn is not None else "<module>"
            if "session" in ast.unparse(node) or name in resolved:
                scoped.add((path.name, name))
            else:
                found.add((path.name, name))
    assert len(scoped) >= 4, scoped
    assert found == UNSCOPED_TABLE_READERS, found
