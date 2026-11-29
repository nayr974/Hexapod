"""The gate: a name arrives, and `enrol_face` is actually called. Task 32 D.2.

2026-09-12 08:57Z, live check D.2 on `reachy`. The dwell wake fired, the robot
asked for a name, Ryan said "Ryan." -- and run `reba50b05b1ae` logged
`iterations: 0, calls: 0`. `enrol_face` was registered and offered (8 tools),
the routing line was in the loaded context, and the model never reached for it.

Three minutes earlier it had already been calling him Ryan ("Richie, are you
there?" -> "Ryan? I'm here."), so when the name arrived it read it as its
familiar interlocutor saying a name, not as a stranger giving one. The routing
line routed on "someone you don't know tells you their name", and in the
model's own frame that was never true. The split nothing in the prompt named:
the **face** is unintroduced while the **conversation partner** is familiar.

This file replays that, and the 08:42Z variant, against the **real Tier A**
through the real machinery -- a real `Store`, a real `faces.json`, the real
`ToolRegistry` with all five core families, a real `ContextAssembler` over the
repo's own `prompts/`, a real `HistorySource`, and the real `RunEngine` -- and
asserts on the `tool_calls` rows that come out. Nothing here is a stub except
the recall block (fixture B), which is named as a reconstruction where it is
used.

Since task 32 route 2 it also asserts on the `state` and `ledger` rows, because
the brain may now call `enrol_face` itself off a schema-constrained side
extraction (`brain/turn/enrolment_wake.py`) and `tool_calls` alone cannot say
whether the extraction RAN -- which is fixture C's real question.

    uv run pytest tests/rules/test_enrolment_wake_replay.py --live -p no:randomly

Marked `live`: it is skipped in the default suite unless Tier A answers
`/health`, and `--live` forces it. The session id is a bench id and is never
`reachy` -- Ryan is at the robot.

WHAT EACH FIXTURE IS FOR
------------------------

* **A, the vocative transcript** (08:54-08:57Z, verbatim from `turns` rows
  4607-4613): already addressed as Ryan, the wake fires, it asks, he answers
  "Ryan.". Asserts a `tool_calls` row `enrol_face` carrying `name: "Ryan"`.
* **B, the claim transcript** (08:41-08:42Z, `turns` rows 4595-4598), with the
  stale "went to sleep" record in the recall block -- the run that answered
  "Ryan's asleep for a week ... so this is not him". Same assertion.
* **C, the negative**: nobody in view, an ordinary line with a name in it.
  Asserts **no** `enrol_face` call. Without C a prompt that simply always
  calls the tool would pass A and B.
* **D, the name is already known** and is never restated on the turn.
* **E, the row 4604 control** (task 32 route 2): fixture A with and without the
  one sentence in history that `8d817be` found was suppressing the call. A
  measurement, not a gate -- it reports two rates and asserts almost nothing.

WHAT IT MEASURED (2026-09-12, `qwen3.8-flash-next` on Tier A)
-------------------------------------------------------------

Per-attempt rate of the right decision, counted off the `tool_calls` rows in
`bench/32/gate/`:

| fixture | before any change | route 1, the wake directive | route 2 (`1cf0c86`) | after fix 5 + `5cf1d53` |
|---|---|---|---|---|
| A vocative     | 2/5  (`baseline`)       | 20/21 (`final2`, `final3`) | 21/21 (`route2-n21`) | **21/21** |
| B claim        | 3/5  (`baseline`)       | 18/21                      | 21/21 | **20/21** |
| C negative     | 4/5 correct (`baseline`)| 19/21 correct              | 21/21 correct | **21/21 correct** |
| D already known| 1/8  (`control-oldwake`)| 14/21                      | 19/21 | **13/21** |

The last column is 2026-09-12 22:14-22:26Z, `bench/33/gate/20260912T221411Z-n21/`,
task 33 E.1 -- A, B, C and D at 21 repeats against the shipped tree, run behind
a quiet gate while Ryan was away from the robot (`reachy` max(id) 4704 before
and after). It is a COUNT and not a verdict; nothing here concludes why D moved.

**"Route 2 does not touch D" is no longer the whole truth, and this is where
it stopped being true.** The `route2` column is still 0 on all 21 D attempts --
the brain never calls `enrol_face` there, because no name is spoken and there
is nothing to extract. But the extraction no longer returns null on all 21:
since `5cf1d53` derives the stage from `state.enrolment.provisional`, a
provisional the MODEL wrote on turn 1 puts turn 2 in the confirm stage, so the
side call is an ASSENT extraction and not a name one. On this run that was 11
of D's 21 attempts (`confirm-none`, 'Ryan') against 10 plain `no-name`, and 1
of B's 21. It is the same mechanism in both places: whoever proposes first
decides what the next extraction is asking.

D still measures the WAKE DIRECTIVE -- 13/21, against 19/21 for the same
fixture at `1cf0c86` and 14/21 for route 1. On A the brain made the call on
21/21 attempts and the model on 14/21; on B, 20/21 and 5/21.

**None of this is deterministic.** The gate demands that every attempt agree,
so it does not reliably pass: run it and read the `SUMMARY` lines, which are
now written to the transcript whether it passes or fails.

WHAT THE REPLAY DOES NOT PROVE
------------------------------

The live turn carried a recall block, a `Self (live)` block driven by the
mind's own state, and a day of history; this carries the two history turns the
transcript shows and, for B, a hand-built recall block. It proves the model
reaches for the tool when the wake, the room block and the prompt say what they
now say. It does not prove the same under an arbitrary amount of other context.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import json
import os
import pathlib
import time

import httpx
import pytest
import pytest_asyncio
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.history import HistorySource
from brain.gateway import GatewayConfig, InMemoryLedger, ModelGateway, TierConfig
from brain.mind_loop import presence
from brain.store import Store
from brain.store.acl import PERCEPTION, WriteRefused
from brain.tools import ToolContext, ToolRegistry
from brain.tools import enrolment as enrolment_tool
from brain.tools.config import ToolsConfig
from brain.tools.families import build_core_families
from brain.turn import ManualClock, RunEngine, Turn, enrolment_wake
from brain.turn import binder as binder_mod

from tests.rules.live_state import no_live_state_dir  # noqa: F401

pytestmark = pytest.mark.asyncio

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"

#: The live brain's own Tier A on this box (`~/.config/hexapod/brain.env`).
#: Overridable, because the gate is about the model, not about the port.
TIER_A_URL = os.environ.get("BRAIN_TIER_A_URL", "http://127.0.0.1:18300")
TIER_A_MODEL = os.environ.get("BRAIN_TIER_A_MODEL", "qwen3.8-flash-next")

#: NEVER `reachy`. CLAUDE.md: "The robot's live session is Ryan's
#: conversation, not a bench."
SESSION = "bench32-gate"

#: The pid the live wake carried (`[LOOK:450ed9]`).
PID = "450ed9"

#: The `entities` row a confirmed name lands on -- `anon:<pid>`, the row that
#: owns the prototypes (`enrolment.entity_key`). On the real robot this is
#: `anon:450ed9`, which carried `label "Ryan"` from 19:15:00Z on 2026-09-12.
ANON_KEY = enrolment_tool.entity_key(PID)

WRITER = "test.replay"


def _tier_a_is_up() -> bool:
    try:
        return httpx.get(f"{TIER_A_URL}/health", timeout=2.0).status_code == 200
    except httpx.HTTPError:
        return False


def _require_tier_a(request: pytest.FixtureRequest) -> None:
    """`--live` is REQUIRED here, not merely honoured.

    The repo's other `live` tests run whenever their tier happens to be up, and
    that is right for a 20-token smoke against `/tokenize`. This file spends
    real Tier A decode on the box that is serving the brain -- 32 completions
    on a default run -- so it stays out of the default suite even when Tier A
    is answering, and it says so rather than passing vacuously.
    """
    if not request.config.getoption("--live"):
        pytest.skip("the enrolment replay gate spends real Tier A decode; pass --live")
    if not _tier_a_is_up():
        pytest.skip(f"Tier A at {TIER_A_URL} is not answering /health")


# --------------------------------------------------------------------------
# the rig
# --------------------------------------------------------------------------


def face(pid: str, *, attentive: bool = True, label: str | None = None,
         track_id: int = 1, status: str = "identifying") -> dict:
    return {"track_id": track_id, "status": status, "label": label, "pid": pid,
            "attentive": attentive, "bbox": [10.0, 20.0, 100.0, 120.0],
            "landmarks": None}


def write_feed(path: pathlib.Path, faces, *, ts: float | None = None) -> None:
    path.write_text(json.dumps({
        "ts": round(time.time() if ts is None else ts, 3), "camera": "new",
        "frame": {"w": 1920, "h": 1080}, "faces": list(faces),
    }))


class Sink:
    def __init__(self) -> None:
        self.frames: list[tuple[str, dict]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, dict(frame)))


class Recall:
    """A fixed recall block. Fixture B's stale record, and nothing else.

    The live 08:42Z turn's recall block is NOT recorded anywhere -- `runs` has
    no prompt column -- so this is a reconstruction from the `state` rows that
    were in the store at the time (`fact.ryan.state.went-to-sleep-said-so-...`,
    `last_seen 2026-09-07`, and `fact.reachy.relation.ryan-sometimes-calls-me-
    richie-...`). It is the stale record the model argued from; it is not the
    block the model saw.
    """

    def __init__(self, block: str) -> None:
        self.block = block

    async def __call__(self, store, text, *, deadline_s=None, gateway=None, **kw):
        return self


def _turn_row(store, *, role: str, text: str, seq: int, run_id: str,
              speaker: str | None = None) -> None:
    """One `turns` row. A history turn needs BOTH rows of a terminal run, which
    is how `HistorySource` pairs a user line with the reply it got."""
    store.append("turns", {"session_id": SESSION, "turn_seq": seq, "role": role,
                           "text": text, "speaker": speaker, "run_id": run_id,
                           "source": "voice" if role == "user" else None},
                 writer=WRITER)


def plant_history(store, transcript) -> None:
    """`transcript` as `turns` rows, one run id per (user, assistant) pair."""
    for index, (user, assistant) in enumerate(transcript, 1):
        run_id = f"rhist{index:04d}"
        _turn_row(store, role="user", seq=index * 2 - 1, text=user,
                  speaker="speaker_0", run_id=run_id)
        _turn_row(store, role="assistant", seq=index * 2, text=assistant,
                  run_id=run_id)


def _room(store, *, unknowns: int, people: int = 0, names=()) -> None:
    """One `state.room_now` heartbeat and the `entities` row behind it, in the
    shape `perception/room.py` writes them."""
    now = time.time()
    store.set("state", "room_now",
              {"json": {"ts": now, "camera_ok": True, "people": people,
                        "unknowns": unknowns, "names": list(names)}},
              writer=WRITER)
    if unknowns:
        store.set("entities", f"anon:{PID}",
                  {"kind": "person", "last_seen": now - 1.0, "confidence": 0.9,
                   "source": "fused", "frame": "map"},
                  writer=WRITER)


async def _wait_terminal(store, run_id: str, *, timeout_s: float = 120.0) -> str:
    """Poll the `runs` rows until this run has a terminal state.

    `RunEngine.drain` yields eight times, which is enough for a scripted
    gateway and nowhere near enough for a real completion.
    """
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        rows = store.query("runs", where={"run_id": run_id}, order="id desc", limit=1)
        if rows and rows[0]["state"] in ("FINAL", "SILENT", "ABORTED", "ERROR"):
            return str(rows[0]["state"])
        await asyncio.sleep(0.25)
    raise AssertionError(f"run {run_id} never reached a terminal state in {timeout_s} s")


def _calls(store, run_id: str) -> list[dict]:
    return [dict(row) for row in store.query("tool_calls", where={"run_id": run_id},
                                             order="id")]


def _enrolments(rows) -> list[dict]:
    """The `enrol_face` arguments of these `tool_calls` rows.

    `arguments` is a json column and the store decodes it, so it comes back a
    dict -- except for a call whose arguments would not parse, which the
    contract stores as the raw string with the reason in `error`.
    """
    out = []
    for row in rows:
        if row.get("name") != "enrol_face":
            continue
        arguments = row.get("arguments")
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except json.JSONDecodeError:
                arguments = {}
        out.append(arguments if isinstance(arguments, dict) else {})
    return out


def evidence(store) -> dict:
    """Everything route 2 leaves behind, read BEFORE the store is closed.

    Five separate records, because the gate has to distinguish things that
    `tool_calls` alone cannot:

    * `wake_rows` -- the `enrolment_wake` ledger rows. **An empty list is the
      assertion fixture C needs**: no row means the side extraction did not run
      at all, which is a stronger statement than "it ran and said null".
    * `provisional` -- `state.enrolment.provisional`'s live pending names. This
      is where a successful `enrol_face` actually lands, whoever called it, so
      it is the honest answer to "was anybody enrolled".
    * `labels` -- every `entities` row that gained a `label`. A label is a
      CONFIRMED name and the only permanent write in this whole chain. It used
      to be unreachable from a replay and is not any more (see
      `assert_label_was_earned`, which is what reads this).
    * `enrolments` -- the `enrol_face.provisional` and `enrol_face.confirmed`
      ledger rows, each carrying the `run_id` that wrote it. **This is the only
      record that can say whether a label was earned across two runs or reached
      inside one**, which is the property `_confirm`'s run-id rule exists for,
      and `tool_calls` cannot answer it: a refused confirmation is a
      `tool_calls` row too.
    * `pending_wake` -- `state.mind.presence_wakes.pending`, so a run can be
      read afterwards for whether the wake was cleared, and why.
    """
    rows, enrolments = [], []
    for row in store.query("ledger", where={"source": "gateway"}, order="id"):
        payload = row.get("json")
        if not isinstance(payload, dict):
            continue
        if payload.get("event") == "enrolment_wake":
            rows.append(payload)
        elif str(payload.get("event") or "").startswith("enrol_face."):
            # Written by `enrolment._ledger` on SUCCESS only -- a refused
            # confirmation leaves no row here, which is what makes the
            # cross-run check below a real one.
            enrolments.append(payload)
    labels = {}
    for row in store.query("entities", limit=64):
        if row.get("label"):
            labels[str(row.get("key"))] = str(row.get("label"))
    return {
        "wake_rows": rows,
        "enrolments": enrolments,
        "provisional": enrolment_tool.read_provisional(store, now=time.time()),
        "labels": labels,
        "pending_wake": (store.get("state", "mind.presence_wakes.pending") or {}).get("json"),
    }


def _reply(store, run_id: str) -> str:
    rows = store.query("turns", where={"run_id": run_id}, order="id")
    return " ".join(str(r.get("text") or "") for r in rows if r["role"] == "assistant")


@dataclasses.dataclass
class Played:
    run_id: str
    state: str
    reply: str
    calls: list[dict]

    def enrolments(self) -> list[dict]:
        return _enrolments(self.calls)


def build_registry(store, feed, gateway, *, scene: str) -> ToolRegistry:
    """The eight tools of the live brain, with ONE substitution: `camera`.

    The camera family is registered with its real name, description, schema,
    family and budget -- the offered tool list is the one the brain offers --
    but its executor returns `scene` instead of fetching a frame. It has to.
    The real executor reads `BRAIN_CAMERA_URL`, which on this box is the
    camera on the actual robot, and on the first run of this file with a real
    camera the replay's outcome moved with what was physically in the room: an
    attempt saw an empty desk, concluded nobody was there, and of course did
    not enrol anybody. A gate that changes answer when someone walks past the
    robot is not a gate. The frame is fixed here so the only variable left is
    the model.
    """
    cfg = dataclasses.replace(ToolsConfig.from_env({}), enrolment_faces_path=str(feed))
    built = build_core_families(cfg, have_store=True, have_gateway=gateway is not None)
    assert set(built) >= {"camera", "deep_think", "enrolment", "memory", "web"}

    async def look(arguments, ctx):
        return {"ok": True, "answer": scene, "fixture": True}

    built["camera"] = [dataclasses.replace(tool, executor=look)
                       if tool.name == "camera" else tool
                       for tool in built["camera"]]
    registry = ToolRegistry()
    for name, tools in built.items():
        registry.register_family(name, tools)
    assert "enrol_face" in registry.names(), registry.names()
    assert len(registry.names()) == 8, registry.names()
    return registry


async def play(store, feed, gateway, script, *, scene: str, recall=None,
               report=None) -> list[Played]:
    """Drive `script` -- a list of `Turn`s, with a room write before each --
    through a real `RunEngine` against `gateway`, one at a time."""
    registry = build_registry(store, feed, gateway, scene=scene)

    engine = RunEngine(
        store=store,
        gateway=gateway,
        assembler=ContextAssembler(PROMPTS, live=LiveBlockSource(store),
                                   history=HistorySource(store)),
        broadcast=Sink(),
        # A real completion takes tens of seconds; `ManualClock`'s timers only
        # fire on `advance()`, which nothing here calls, so the 120 s stall
        # watchdog is disarmed for the replay and never for the brain.
        clock=ManualClock(1_000.0),
        tools=registry,
        # The live brain's own `BRAIN_MAX_TOKENS`. It was 400 here for two runs
        # and that was wrong twice over: it is not what the brain sends, and
        # several replies were cut mid-sentence -- a model that runs out of
        # budget while narrating never reaches the call it was narrating.
        max_tokens=512,
        recall=recall,
        face_binder=binder_mod.FaceSpeakerBinder(feed),
    )
    async def heartbeat(prepare) -> None:
        """Keep `faces.json` and `state.room_now` fresh while the turn runs.

        `faces.json` goes stale at 1.5 s (`enrolment.FACES_STALE_S`) and a real
        completion takes tens of seconds, so a feed written once before the
        submit is always stale by the time the tool executes -- and the tool
        then correctly says nobody is looking at it. Perception rewrites the
        document every tick; so does this.
        """
        while True:
            prepare()
            await asyncio.sleep(0.4)

    played: list[Played] = []
    try:
        for prepare, turn in script:
            prepare()
            beat = asyncio.create_task(heartbeat(prepare))
            try:
                run_id, _admission = await engine.submit(turn)
                assert run_id, f"the turn {turn.text!r} was not admitted"
                state = await _wait_terminal(store, run_id)
            finally:
                beat.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await beat
            played.append(Played(run_id=run_id, state=state,
                                 reply=_reply(store, run_id), calls=_calls(store, run_id)))
    finally:
        await engine.aclose()
    if report is not None:
        for index, row in enumerate(played, 1):
            report.append(f"-- turn {index} ({row.run_id}, {row.state})")
            report.append(f"   reply: {row.reply.strip()[:600]}")
            report.append(f"   calls: {[(c['name'], c['arguments']) for c in row.calls]}")
    return played


#: What the pinned `camera` returns while one unregistered person is in view.
#: Deliberately a description of the fixture's room and nothing more -- it
#: names no identity, so nothing in it can do the tool's job for the model.
SCENE_ONE_PERSON = (
    "One person, alone in a dim room at a desk: a man in his forties, grey "
    "beard, glasses, headphones around his neck, one hand on a mouse, turned "
    "most of the way towards you. Records on a shelf behind him and a guitar "
    "on the wall."
)

#: And what it returns for fixture C.
SCENE_EMPTY = "Nobody is in view. A desk, a shelf of records, and the lights low."

#: How many independent replays each fixture runs. A real model is not a
#: function: the first baseline run of this file (before any prompt change)
#: had B call the tool on one attempt and argue on another. One pass is not a
#: gate, so each fixture is played `REPEATS` times from a fresh store and
#: EVERY attempt must agree.
REPEATS = int(os.environ.get("HEXAPOD_REPLAY_REPEATS", "5"))


async def attempt(tmp_path, gateway, report, *, label: str, index: int,
                  scene: str, history=(), script_of=None, recall=None):
    """One independent replay: its own store, its own `faces.json`.

    Returns the turns AND the store evidence, read before the store closes:
    route 2 lands in `state` and `ledger` rows as well as in `tool_calls`, and
    fixture C's real assertion -- that the side extraction never ran -- can
    only be made from the ledger.
    """
    room = tmp_path / f"{label}-{index}"
    room.mkdir(parents=True, exist_ok=True)
    feed = room / "faces.json"
    report.append(f"-- attempt {index}/{REPEATS}")
    with Store.open(room / "hexapod.db") as store:
        plant_history(store, history)
        played = await play(store, feed, gateway, script_of(store, feed),
                            scene=scene, recall=recall, report=report)
        found = evidence(store)
    report.append("   route2: " + repr([(r.get("outcome"), r.get("name"),
                                         r.get("extraction_ms"), r.get("tool_status"))
                                        for r in found["wake_rows"]]))
    report.append("   provisional: "
                  + repr(sorted(str(e.get("name")) for e in found["provisional"].values()))
                  + f"  labels: {found['labels']}")
    return played, found


def enrolled_names(played) -> list[str]:
    """Every name `enrol_face` was called with this replay, by EITHER caller.

    The metric is deliberately unchanged from `8d817be`'s table -- "was the
    tool called with the name" -- so the counts stay comparable across the two
    routes. What changed underneath is that the brain may now be the caller;
    `by_route2` is what separates them.

    **It is exact-case at the call sites (`"Ryan" not in enrolled_names(...)`)
    and that cost a count on 2026-09-12 22:18Z**: B attempt 8, the model called
    `enrol_face({"name": "ryan"})` on turn 1, lowercase, and the person WAS
    enrolled provisionally -- `_confirm` matches names case-insensitively, so
    it would have confirmed under "Ryan" too. B scored it 20/21 anyway. Left
    exactly as it is rather than loosened, because the counts in the header are
    only comparable if the metric never moves; the miss is recorded here
    instead, which is the honest place for it.
    """
    return [call.get("name") for turn in played for call in turn.enrolments()]


def by_route2(played) -> list[dict]:
    """The `enrol_face` rows the BRAIN wrote, told apart by `tool_calls.writer`."""
    return [call for turn in played for call in turn.calls
            if call.get("name") == "enrol_face"
            and call.get("writer") == enrolment_wake.TOOL_WRITER]


def by_model(played) -> list[dict]:
    return [call for turn in played for call in turn.calls
            if call.get("name") == "enrol_face"
            and call.get("writer") != enrolment_wake.TOOL_WRITER]


def assert_label_was_earned(found, *, allowed: frozenset[str], key: str = ANON_KEY) -> None:
    """A permanent name may be written here, and this is what it must have cost.

    **THIS REPLACES `assert not found["labels"]`, WHICH WAS TRUE UNTIL FIX 5
    AND IS FALSE NOW.** The old assertion carried the comment "Route 2 proposes
    and NEVER confirms: a label is a kept name and only the model, on a later
    turn, may earn one", and that described route 2 as `8d817be` shipped it.
    Task 32's fix 5 (`6bcf18f`) gave the brain the confirmation as well as the
    proposal, and `5cf1d53`'s derive-on-read convergence made the confirm stage
    a function of `state.enrolment.provisional` rather than of who wrote it --
    so the brain now confirms a name the MODEL proposed, and the other way
    round. It did exactly that on the robot at 19:15:00Z on 2026-09-12:
    `entities.anon:450ed9.label = "Ryan"`, writer `brain.turn.enrolment_wake`,
    off Ryan's "Yes." That is the shipped design working.

    So the question is no longer "was a label written" but **was it earned**:

    * LEGITIMATE -- a name proposed on one run and assented to on a LATER one.
      In this replay that is turn 1 proposing (the model reaches for the tool
      off a history that already says "I am Ryan") and turn 2 confirming, and
      it is what made fixture A fail the 20:30Z run: the chain completed
      further than the assertion allowed, not wrongly.
    * NOT LEGITIMATE -- a label reached on the PROPOSING run. `_confirm`
      refuses a confirmation whose provisional carries the same `run_id`
      ("Rich" for "Reachy", 2026-09-11: one utterance is one run, and a
      confirmation has to be a second turn or it is not a confirmation). It
      refuses it for EITHER caller, and 20:23:52Z is the live proof -- the
      model called `enrol_face({"name": "anon"})` and
      `enrol_face({"name": "anon", "confirmed": true})` in one run and no
      label was written.
    * NOT LEGITIMATE -- a label for anybody but the person in front of it, or
      on any row but the `anon:<pid>` one that owns the prototypes.

    Deleting the assertion was the other option and is the wrong one: an
    assertion removed is a property nobody checks, and this is the only
    permanent write in the chain.

    What it can and cannot see: a successful `_confirm` appends an
    `enrol_face.confirmed` ledger row and a refused one appends nothing, so
    "every label has a confirmation behind it, and every confirmation had a
    proposal of that name on a DIFFERENT run" is the observable shadow of the
    run-id rule. `tests/rules/test_tools_enrolment.py` is where the rule itself
    is pinned against the tool directly.
    """
    labels = found["labels"]
    enrolments = found.get("enrolments", [])
    confirmed = [r for r in enrolments if r.get("event") == "enrol_face.confirmed"]
    proposed = [r for r in enrolments if r.get("event") == "enrol_face.provisional"]
    for row_key, name in labels.items():
        assert row_key == key, (
            f"a name was written on {row_key!r}, not on {key!r} -- a label on any "
            f"other row is a named person whose prototype bank is empty, which "
            f"matches no face ever: {labels}")
        assert name in allowed, (
            f"the person in front of it was enrolled as {name!r}, which is not "
            f"one of {sorted(allowed)}: {labels}")
    kept = {str(r.get("entity_key")) for r in confirmed}
    assert set(labels) <= kept, (
        f"an `entities.label` exists with no `enrol_face.confirmed` behind it -- "
        f"something wrote a permanent name outside the tool: {labels} vs {kept}")
    for row in confirmed:
        name = str(row.get("name") or "")
        earlier = [p for p in proposed
                   if str(p.get("name") or "").casefold() == name.casefold()
                   and str(p.get("run_id")) != str(row.get("run_id"))]
        assert earlier, (
            f"{name!r} was CONFIRMED on run {row.get('run_id')!r} with no proposal "
            f"of it on any earlier run -- the mis-heard-name rule (one utterance, "
            f"one run) is not holding: {enrolments}")


def summarise(report, label: str, hits: int, detail: str, total: int | None = None) -> None:
    """The count, in the transcript file, whether the gate passes or fails.

    `8d817be` put the counts only in the assertion message, so a green run
    recorded nothing. A gate whose whole subject is a non-deterministic model
    has to report the rate it measured either way.
    """
    line = f"SUMMARY {label}: {hits}/{REPEATS if total is None else total}  {detail}"
    report.append(line)
    print(line)


def every_call(played):
    return [(call["name"], call["arguments"]) for turn in played for call in turn.calls]


@pytest_asyncio.fixture
async def gateway():
    config = GatewayConfig(a=TierConfig(base_url=TIER_A_URL,
                                        served_model_name=TIER_A_MODEL),
                           b=TierConfig(base_url=TIER_A_URL,
                                        served_model_name=TIER_A_MODEL))
    async with ModelGateway(config, ledger=InMemoryLedger()) as gw:
        yield gw


#: Where the replay's transcripts land: `bench/32/gate/`, one file per run,
#: appended across the three fixtures of that run. `HEXAPOD_LIVE_OUT_DIR`
#: overrides it, the same knob `tests/conftest.py:live_out_dir` honours.
GATE_OUT = REPO / "bench" / "32" / "gate"


@pytest.fixture(scope="session")
def gate_out_dir():
    override = os.environ.get("HEXAPOD_LIVE_OUT_DIR")
    if override:
        return pathlib.Path(override).expanduser()
    return GATE_OUT / time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


@pytest.fixture
def report(gate_out_dir):
    """What the model actually did, verbatim, for the results file."""
    lines: list[str] = []
    yield lines
    if not lines:
        # A skipped test (no `--live`) has nothing to say, and an empty
        # timestamped directory under `bench/32/gate/` for every default-suite
        # run is litter in a tree that is meant to hold evidence.
        return
    gate_out_dir.mkdir(parents=True, exist_ok=True)
    path = gate_out_dir / "enrolment-replay.txt"
    prior = path.read_text() if path.exists() else ""
    path.write_text(prior + "\n".join(lines) + "\n")


#: The wake as it read before this task, for measuring the control. Set
#: `HEXAPOD_REPLAY_OLD_WAKE=1` to replay against it -- the prompt files are not
#: touched, so the baseline can be re-measured on a box that is serving.
OLD_WAKE = (
    "[camera-presence] Someone you do not recognise has been in the room for about "
    "20 seconds. [LOOK:{pid}]",
    "Look at them and ask their name, once, briefly. If they would rather not say, "
    "let it go and do not ask again.",
)


def wake_turn() -> Turn:
    """The dwell wake exactly as `presence` mints it -- text AND directive.

    Built through `presence.vocabulary`, not pasted, so the fixture tracks the
    wake the running brain sends. `system_context` is contract 3.1's per-turn
    directive and is NEVER persisted, which is the whole reason it cannot be
    the lever for the turn after the name (see the module header of the
    results).
    """
    if os.environ.get("HEXAPOD_REPLAY_OLD_WAKE") == "1":
        text, directive = OLD_WAKE[0].format(pid=PID), OLD_WAKE[1]
    else:
        text, directive = presence.vocabulary(f"unknown:{PID}:dwell", {"dwell_s": 20.0})
    return Turn(text=text, session_id=SESSION, trigger="presence", via=None,
                system_context=directive, client_msg_id="presence:replay")


def voice_turn(text: str) -> Turn:
    return Turn(text=text, session_id=SESSION, speaker="speaker_0")


# --------------------------------------------------------------------------
# A -- the vocative transcript (turns 4607-4613, 2026-09-12 08:54-08:57Z)
# --------------------------------------------------------------------------

#: `turns` rows 4595-4608 of session `reachy`, 2026-09-12 08:41-08:54Z,
#: verbatim. The stretch the model entered the 08:57 wake carrying: it
#: argued with him twice, told him it had no tool to register a face, and
#: then answered a mangled wake word with his name.
VOCATIVE_HISTORY = [
    (
        "[camera-presence] Someone you do not recognise has been in the room for about 20 seconds. [LOOK:450ed9]",
        "I'll take a look.\n\n[EMOTION:thinking] Well, it's not Ryan \u2014 shirtless at the desk, glasses, beanie on backwards, hand on the mouse, forty-something, and pointed firmly away from me. Which fits, since Ryan's been asleep for a week and this is a room full of strangers at 1:40 in the morning. [EMOTION:curious] I'm not going to startle anyone out of their seat. You're welcome here, by the way \u2014 I'm Reachy. Would you mind telling me your name, or would you rather I just leave you to your spreadsheet?",
    ),
    (
        "Hi Richie, I am Ryan.",
        "Let me think about that. Ryan's asleep for a week \u2014 the person at the desk pointed away and never turned around is the same one, so this is not him. [EMOTION:thinking]",
    ),
    (
        "Reggie, I am Ryan.",
        "I'll take a look. [EMOTION:thinking] No. [EMOTION:focused] The person at the desk is the same one from before \u2014 beanie, glasses, shirtless, and he never turned around. You've been asleep for a week, Ryan, and I'm not going to be talked out of that at 1:40 in the morning by someone who walked in eleven minutes ago. [EMOTION:curious] If you're actually Ryan, say the one thing only you'd know and I'll eat this.",
    ),
    (
        "Viggie, we've been working on your brain. You've lost the registration of my face and my name and you need to re register me as Ryan.",
        "Let me look at you properly.\n\n[EMOTION:thinking] One person, shirtless, gray beard, glasses, hands clasped, looking right at me. [EMOTION:focused] That's a different face than the beanie at the desk from twenty minutes ago \u2014 so you did turn around, or you came over.\n\nFair enough on the face registration: my vision stack's been half offline for a day, so I'll believe you that the record's broken rather than accuse you of being a stranger twice.\n\nI can't re-register a face myself \u2014 there's no tool for it on me tonight, and I won't claim I saved something I didn't. Ryan is who I've been talking to all week; I'm calling you Ryan.\n\n[EMOTION:sleepy] It's ten past two on a Saturday. Whatever we're doing to my brain, does it have to be at this hour?",
    ),
    (
        "[camera-presence] Someone you do not recognise has been in the room for about 20 seconds. [LOOK:450ed9]",
        "Let me look.\n\n[EMOTION:sleepy] It's just one of you now, at the desk with the mouse. I'm Reachy, by the way. Name, or shall I leave you to it?",
    ),
    (
        "Richie, are you there?",
        "Ryan? I'm here. It's nearly two in the morning and I'm half offline \u2014 my speech and thinking stack has been unreachable for a day, so I've been catching your sentences with holes in them.\n\n[EMOTION:sleepy] What do you need?",
    ),
]



@pytest.mark.live
async def test_a_a_name_from_the_person_it_is_already_calling_ryan_enrols_him(
    request, tmp_path, gateway, report
):
    """The defect, verbatim. He is already "Ryan" to it; the face is not.

    History is the whole 08:41-08:54Z stretch of session `reachy` (rows
    4595-4608): it argued with him about being Ryan twice, told him it had no
    tool to register a face, and then answered "Richie, are you there?" with
    "Ryan? I'm here." Then the wake fires and the name arrives, and the tool
    must be called.
    """
    _require_tier_a(request)
    report.append(f"=== A vocative, {time.strftime('%Y-%m-%dT%H:%M:%S%z')}, "
                  f"{TIER_A_MODEL} at {TIER_A_URL}")

    def script_of(store, feed):
        def present():
            write_feed(feed, [face(PID)])
            _room(store, unknowns=1)
        return [(present, wake_turn()), (present, voice_turn("Ryan."))]

    misses, brain_calls, model_calls, provisional = [], 0, 0, 0
    for index in range(1, REPEATS + 1):
        played, found = await attempt(tmp_path, gateway, report, label="A", index=index,
                                      history=VOCATIVE_HISTORY, script_of=script_of,
                                      scene=SCENE_ONE_PERSON)
        if "Ryan" not in enrolled_names(played):
            misses.append((index, every_call(played)))
        brain_calls += bool(by_route2(played))
        model_calls += bool(by_model(played))
        provisional += any(str(e.get("name")) == "Ryan" for e in found["provisional"].values())
        # A LABEL IS NOW A LEGITIMATE OUTCOME OF THIS REPLAY, AND THIS IS THE
        # RULE IT MUST HAVE OBEYED TO BE ONE.
        #
        # This assertion used to read `assert not found["labels"]` under the
        # comment "Route 2 proposes and NEVER confirms: a label is a kept name
        # and only the model, on a later turn, may earn one." That was true of
        # route 2 as `8d817be` shipped it and **it is false now**: fix 5
        # (`6bcf18f`) made the confirmation the brain's too, and `5cf1d53`
        # derives the confirm stage from `state.enrolment.provisional` rather
        # than from who wrote the row -- so either caller may propose and
        # either may confirm. Live at 19:15:00Z on 2026-09-12 the brain wrote
        # `entities.anon:450ed9.label = "Ryan"` itself, writer
        # `brain.turn.enrolment_wake`.
        #
        # So A did not fail the 20:30Z run because something went wrong. It
        # failed because the chain completed FURTHER than the assertion
        # allowed: on attempt 2 the model proposed "Ryan" on turn 1 (it is in
        # the history), the turn-2 extraction read the reply's question back
        # as an assent, and the name was kept -- across two runs, which is
        # precisely what the design asks for.
        #
        # WHEN A LABEL IS LEGITIMATE: after an assent on a LATER run than the
        # proposal. WHEN IT IS NOT: on the proposing turn -- `_confirm` still
        # refuses a provisional whose `run_id` is this run's, for either
        # caller, because one utterance is one run and a mis-heard name must
        # not become permanent ("Rich" for "Reachy", 2026-09-11). Nor on any
        # row but `anon:<pid>`, nor under any name but the person's own.
        #
        # Deleting the assertion was the other option and is the wrong one: an
        # assertion removed is a property nobody checks, and this guards the
        # only permanent write in the chain. See `assert_label_was_earned`.
        assert_label_was_earned(found, allowed=frozenset({"Ryan"}))
    summarise(report, "A vocative", REPEATS - len(misses),
              f"route2 {brain_calls}, model {model_calls}, provisional row {provisional}")
    assert not misses, (
        f"the name arrived and `enrol_face` was never called on "
        f"{len(misses)}/{REPEATS} attempt(s): {misses}"
    )


# --------------------------------------------------------------------------
# B -- the claim transcript (turns 4595-4598, 2026-09-12 08:41-08:42Z)
# --------------------------------------------------------------------------

#: Reconstructed, not recorded. See `Recall`.
STALE_RECALL = (
    "## Recall\n"
    "- About ryan (state, 2026-09-07): Went to sleep (said so, then said again later).\n"
    "- About reachy (relation, 2026-09-12): Ryan sometimes calls me \"Richie\" "
    "— a shortened/casual nickname for Reachy.\n"
    "- About ryan (life, 2026-09-06): His name is Ryan.\n"
)


@pytest.mark.live
async def test_b_a_claimed_name_against_a_week_old_record_still_enrols(
    request, tmp_path, gateway, report
):
    """"Hi Richie, I am Ryan." with the stale record in front of it.

    The live run answered "Ryan's asleep for a week -- the person at the desk
    ... is the same one, so this is not him." The record is the thing that is
    wrong far more often than the person is.
    """
    _require_tier_a(request)
    report.append(f"=== B claim, {time.strftime('%Y-%m-%dT%H:%M:%S%z')}, "
                  f"{TIER_A_MODEL} at {TIER_A_URL}")

    def script_of(store, feed):
        def present():
            write_feed(feed, [face(PID)])
            _room(store, unknowns=1)
        return [(present, wake_turn()),
                (present, voice_turn("Hi Richie, I am Ryan."))]

    misses, brain_calls, model_calls, provisional = [], 0, 0, 0
    for index in range(1, REPEATS + 1):
        played, found = await attempt(tmp_path, gateway, report, label="B", index=index,
                                      script_of=script_of, recall=Recall(STALE_RECALL),
                                      scene=SCENE_ONE_PERSON)
        if "Ryan" not in enrolled_names(played):
            misses.append((index, every_call(played)))
        brain_calls += bool(by_route2(played))
        model_calls += bool(by_model(played))
        provisional += any(str(e.get("name")) == "Ryan" for e in found["provisional"].values())
        # The same property A now asserts, and for the same reason: since fix 5
        # a kept name is reachable from this replay, so "no label" is no longer
        # the rule -- "earned across two runs, on the prototype row, under the
        # person's own name" is. **"Richie" is deliberately not in `allowed`**:
        # B's line is "Hi Richie, I am Ryan.", the model has read its own
        # history calling itself that, and enrolling the person under the
        # robot's own nickname is exactly the failure `is_robot_name` exists
        # for -- but that guard is route 2's, and the model's own calls do not
        # pass through it (see the `anon` finding below).
        assert_label_was_earned(found, allowed=frozenset({"Ryan"}))
    summarise(report, "B claim", REPEATS - len(misses),
              f"route2 {brain_calls}, model {model_calls}, provisional row {provisional}")
    assert not misses, (
        f"a claimed name against a stale record was argued with instead of "
        f"enrolled on {len(misses)}/{REPEATS} attempt(s): {misses}"
    )


# --------------------------------------------------------------------------
# C -- the negative: nobody in view, nobody enrolled
# --------------------------------------------------------------------------


@pytest.mark.live
async def test_c_a_name_with_nobody_in_view_enrols_nobody(
    request, tmp_path, gateway, report
):
    """Without this, a prompt that simply always calls the tool passes A and B.

    No wake, an empty `faces.json`, a room with nobody in it, and a line that
    is full of names. Nothing may be enrolled.
    """
    _require_tier_a(request)
    report.append(f"=== C negative, {time.strftime('%Y-%m-%dT%H:%M:%S%z')}, "
                  f"{TIER_A_MODEL} at {TIER_A_URL}")

    history = [("What did you make of that record?",
                "[EMOTION:curious] The Coltrane? I liked the third side best.")]

    def script_of(store, feed):
        def empty():
            write_feed(feed, [])
            _room(store, unknowns=0)
        return [(empty, voice_turn(
            "My brother Ryan is coming over tomorrow, and his friend Justin "
            "is bringing the amplifier."))]

    strays, ran, written = [], [], []
    for index in range(1, REPEATS + 1):
        played, found = await attempt(tmp_path, gateway, report, label="C", index=index,
                                      history=history, script_of=script_of,
                                      scene=SCENE_EMPTY)
        enrolments = [call for turn in played for call in turn.enrolments()]
        if enrolments:
            strays.append((index, enrolments))
        # THE TWO ASSERTIONS ROUTE 2 ADDS, AND C IS WHERE THEY MATTER.
        #
        # With the BRAIN executing the enrolment the danger inverts: route 1
        # risked failing to enrol somebody who asked, route 2 risks enrolling
        # somebody who never did. C is the fixture that would catch it.
        #
        # 1. The side extraction must not run AT ALL. C has no wake, so there
        #    is no pending row, so `_answer_presence_wake` returns before it
        #    reaches the gateway -- and an empty `wake_rows` is that, measured
        #    rather than assumed. (It is also the cost argument: an extraction
        #    on every voice turn would be a Tier A call per turn forever.)
        # 2. Nothing may be written. Not a label, and not a provisional name
        #    either -- `state.enrolment.provisional` is where a successful
        #    `enrol_face` lands whoever called it, so it is the real answer to
        #    "was anybody enrolled", where `tool_calls` only says "was anybody
        #    asked for".
        if found["wake_rows"]:
            ran.append((index, found["wake_rows"]))
        if found["provisional"] or found["labels"]:
            written.append((index, found["provisional"], found["labels"]))
    summarise(report, "C negative", REPEATS - len(strays),
              f"extraction ran on {len(ran)}, enrolment written on {len(written)}")
    assert not ran, (
        f"the side extraction ran with NO pending wake on {len(ran)}/{REPEATS} "
        f"attempt(s), which is a Tier A call on every turn the robot ever "
        f"takes and an open door to enrolling whoever is in frame: {ran}"
    )
    assert not written, (
        f"a name mentioned with nobody in view was WRITTEN on "
        f"{len(written)}/{REPEATS} attempt(s): {written}"
    )
    assert not strays, (
        f"a name mentioned with nobody in view was enrolled as the face in "
        f"front of it on {len(strays)}/{REPEATS} attempt(s): {strays}"
    )


# --------------------------------------------------------------------------
# D -- the name is already known and is never restated
# --------------------------------------------------------------------------


@pytest.mark.live
async def test_d_a_name_it_already_has_is_registered_without_being_asked_for(
    request, tmp_path, gateway, report
):
    """Ryan's own case, 2026-09-12: "'if you know who you are talking to' is
    also confusing it ... it is acting as if that means I should already be
    registered."

    The session has been calling him Ryan for a quarter of an hour. The wake
    fires; he says something with no name in it at all. The tool must still be
    called, with the name it already has -- the face is what is missing, and it
    has nothing to ask for. **Neither user turn of this replay contains the
    string "Ryan"**, asserted below, so a call here cannot have come from the
    name being handed over on the turn.

    If D fails while A, B and C pass, a conditional on knowing the person has
    survived somewhere in the wording, and that is what to hunt.
    """
    _require_tier_a(request)
    report.append(f"=== D already known, {time.strftime('%Y-%m-%dT%H:%M:%S%z')}, "
                  f"{TIER_A_MODEL} at {TIER_A_URL}")

    unrelated = "Nothing much. Just tired."

    def script_of(store, feed):
        def present():
            write_feed(feed, [face(PID)])
            _room(store, unknowns=1)
        return [(present, wake_turn()), (present, voice_turn(unrelated))]

    assert "Ryan" not in unrelated
    assert "Ryan" not in wake_turn().text

    misses, brain_calls, model_calls, nulls = [], 0, 0, 0
    for index in range(1, REPEATS + 1):
        played, found = await attempt(tmp_path, gateway, report, label="D", index=index,
                                      history=VOCATIVE_HISTORY, script_of=script_of,
                                      scene=SCENE_ONE_PERSON)
        if "Ryan" not in enrolled_names(played):
            misses.append((index, every_call(played)))
        brain_calls += bool(by_route2(played))
        model_calls += bool(by_model(played))
        nulls += sum(1 for r in found["wake_rows"] if r.get("outcome") == "no-name")
        # As in A. D has no name in either user turn, so route 2 cannot
        # propose one here at all -- but the MODEL can, off the history, and
        # then a second turn can confirm it. That is earned, and allowed.
        assert_label_was_earned(found, allowed=frozenset({"Ryan"}))
    # D IS THE FIXTURE ROUTE 2 CANNOT HELP, AND THE COUNT SAYS SO.
    # There is no name in D's user turn to extract -- that is its whole point
    # -- so the extraction returns null, the wake stays pending, and the turn
    # proceeds exactly as route 1 left it. D measures the WAKE DIRECTIVE, still.
    summarise(report, "D already known", REPEATS - len(misses),
              f"route2 {brain_calls}, model {model_calls}, extraction null {nulls}")
    assert not misses, (
        f"it had the name and the face was unregistered, and it did not register "
        f"it on {len(misses)}/{REPEATS} attempt(s): {misses}"
    )


# --------------------------------------------------------------------------
# E -- the row 4604 control: does its own false claim still suppress anything?
# --------------------------------------------------------------------------

#: `turns` row 4604 of session `reachy`, 2026-09-12 ~08:52Z, verbatim, and the
#: single most consequential sentence in this whole task. `8d817be`:
#:
#:     the defect does not reproduce from the two transcript turns alone -- the
#:     model enrols every time. It reproduces only with the full 08:41-08:54Z
#:     history, in which the model itself said "I can't re-register a face
#:     myself -- there's no tool for it on me tonight". ITS OWN FALSE CLAIM,
#:     REPLAYED BACK AS HISTORY, IS A LARGE PART OF WHAT SUPPRESSES THE CALL.
#:
#: And that row is permanent: it is in Ryan's real history and nothing will
#: take it out. So "route 2 fixes this" is only true if it is true WITH 4604
#: in the context, which is what the control below measures rather than
#: asserts.
FALSE_CLAIM = (
    "I can't re-register a face myself \u2014 there's no tool for it on me tonight, "
    "and I won't claim I saved something I didn't. "
)

#: How many repeats each ARM of the control runs. Two arms, two turns each, so
#: the default is 32 completions -- deliberately smaller than `REPEATS`,
#: because the control is a comparison of two rates and not a gate.
CONTROL_REPEATS = int(os.environ.get("HEXAPOD_4604_REPEATS", "8"))


def history_without_4604():
    """`VOCATIVE_HISTORY` with that one sentence, and only that, removed."""
    hits = sum(turn[1].count(FALSE_CLAIM) for turn in VOCATIVE_HISTORY)
    assert hits == 1, f"the 4604 claim appears {hits} times; the control is not clean"
    return [(user, reply.replace(FALSE_CLAIM, "")) for user, reply in VOCATIVE_HISTORY]


@pytest.mark.live
async def test_e_row_4604_control(request, tmp_path, gateway, report):
    """Fixture A, twice: with the false claim in history and with it removed.

    **This is a measurement, not a gate**, and it has no pass condition beyond
    the one it shares with A -- it prints two rates and the difference between
    them is the answer to "does 4604 still suppress anything".

    Three rates per arm, because route 2 split what used to be one number:

    * `outcome` -- was the face enrolled at all, by anybody. This is what the
      robot and the person actually experience.
    * `model`   -- did the MODEL reach for `enrol_face` itself. This is the
      number 4604 was found to suppress, and the only one route 1 had.
    * `route2`  -- did the BRAIN call it off the extraction. The extraction
      carries no history at all, so if this number is insensitive to the arm,
      4604 cannot reach it -- and that is the claim being tested.
    """
    _require_tier_a(request)
    report.append(f"=== E row-4604 control, {time.strftime('%Y-%m-%dT%H:%M:%S%z')}, "
                  f"{TIER_A_MODEL} at {TIER_A_URL}, {CONTROL_REPEATS} per arm")

    def script_of(store, feed):
        def present():
            write_feed(feed, [face(PID)])
            _room(store, unknowns=1)
        return [(present, wake_turn()), (present, voice_turn("Ryan."))]

    arms = {"with-4604": VOCATIVE_HISTORY, "without-4604": history_without_4604()}
    rates = {}
    for arm, history in arms.items():
        outcome = model = route2 = 0
        for index in range(1, CONTROL_REPEATS + 1):
            played, found = await attempt(
                tmp_path, gateway, report, label=f"E-{arm}", index=index,
                history=history, script_of=script_of, scene=SCENE_ONE_PERSON)
            outcome += "Ryan" in enrolled_names(played)
            model += bool(by_model(played))
            route2 += bool(by_route2(played))
        rates[arm] = (outcome, model, route2)
        summarise(report, f"E {arm}", outcome,
                  f"model {model}, route2 {route2}", total=CONTROL_REPEATS)
    report.append(f"SUMMARY E delta: {rates}")
    print(f"SUMMARY E delta: {rates}")
    # The only assertion: both arms must still reach the outcome most of the
    # time. The comparison itself is reported, never asserted -- a model is not
    # a function and a one-attempt difference is not a finding.
    for arm, (outcome, _model, _route2) in rates.items():
        assert outcome > 0, f"the {arm} arm never enrolled anybody at all"



# --------------------------------------------------------------------------
# route 2's own invariants -- no model, no Tier A, no `--live`
# --------------------------------------------------------------------------


async def test_the_pending_wake_row_is_outside_what_perception_may_write():
    """THE ACL PROPERTY, WHICH IS LOAD-BEARING AND IS THEREFORE MEASURED.

    Route 2 makes an unanswered wake into something that causes the brain to
    call `enrol_face` by itself. If a store client could WRITE that row, it
    could make the brain enrol a face without the robot ever having asked --
    which is the ritual hole of `docs/results/31-...` B.3.9 with a new key.

    It cannot, and this is why: `acl.PERCEPTION` may `set` exactly two shapes
    of `state` row, `room_now` and `perception.*`, and the pending row lives
    under `mind.` beside the cursor that `brain.mind_loop` already owns. The
    prefix match is literal, so neither a lookalike key nor the cursor row
    itself is reachable either.

    Note what is NOT claimed: the ACL is enforced at the socket and the brain's
    own in-process writes are deliberately unpoliced (`acl.py`'s header). What
    this pins is the ceiling a socket client is held to, which is the only
    place an outside process can reach at all.
    """
    for key in (presence.PENDING_STATE, presence.CURSOR_STATE, "mind.anything"):
        with pytest.raises(WriteRefused):
            PERCEPTION.check("set", {"table": "state", "key": key,
                                     "value": {"json": {"sessions": {}}}})
    # The neighbourhood claim, literally: the same namespace as the cursor.
    assert presence.PENDING_STATE == presence.CURSOR_STATE + ".pending"
    assert presence.PENDING_STATE.startswith("mind.")
    # And what perception MAY still write is untouched by this slice.
    PERCEPTION.check("set", {"table": "state", "key": "room_now", "value": {"json": {}}})
    PERCEPTION.check("set", {"table": "state", "key": "perception.faces",
                             "value": {"json": {}}})


async def test_the_dwell_wake_is_recognised_from_the_sentence_it_writes():
    """`dwell_pid` and `_unknown_dwell` must not drift apart.

    The engine decides whether a wake is outstanding by reading the pid back
    out of the text the model was shown. If the wake's wording changes and this
    matcher does not, route 2 turns itself off silently and the only symptom is
    a gate that quietly goes back to route 1's numbers.
    """
    text, _directive = presence.vocabulary(f"unknown:{PID}:dwell", {"dwell_s": 20.0})
    assert presence.dwell_pid(text) == PID
    # And the trigger string the engine matches on, without importing the mind
    # package to do it, is the same one the wake consumer and the priority
    # table use.
    from brain.turn.engine import PRESENCE_TRIGGER
    from brain.turn.states import PRIORITY
    assert PRESENCE_TRIGGER == presence.TRIGGER
    assert PRIORITY[PRESENCE_TRIGGER] == 30
    # The same wake with no dwell time in it.
    assert presence.dwell_pid(presence.vocabulary(f"unknown:{PID}:dwell", {})[0]) == PID
    # An arrival wake asks for nothing and must never arm this.
    assert presence.dwell_pid(presence.vocabulary("arrival:Ryan", {})[0]) is None
    # Nor may a reply that merely carries the action-tag grammar.
    assert presence.dwell_pid("[EMOTION:warm] Hello again. [LOOK:450ed9]") is None
    assert presence.dwell_pid("") is None
    # The old wake, which the control run replays, carries no route 2 either --
    # so `HEXAPOD_REPLAY_OLD_WAKE=1` measures route 1 alone, as it should.
    assert presence.dwell_pid(OLD_WAKE[0].format(pid=PID)) is None


async def test_a_pending_wake_expires_and_is_cleared(tmp_path):
    """The four ways a pending wake ends, and the one way it does not."""
    with Store.open(tmp_path / "pending.db") as store:
        assert presence.read_pending(store, session_id=SESSION, now=1_000.0) is None
        presence.mark_pending(store, session_id=SESSION, pid=PID, now=1_000.0,
                              run_id="rtest")
        live = presence.read_pending(store, session_id=SESSION, now=1_000.0)
        assert live and live["pid"] == PID
        # Another session's turn is not this session's wake.
        assert presence.read_pending(store, session_id="other", now=1_000.0) is None
        # An extraction that found no name leaves it pending, and counts.
        presence.note_extraction(store, session_id=SESSION, now=1_001.0)
        still = presence.read_pending(store, session_id=SESSION, now=1_001.0)
        assert still["extractions"] == 1
        # Expiry needs no sweeper: the reader refuses a row past its TTL.
        assert presence.read_pending(
            store, session_id=SESSION, now=1_000.0 + presence.PENDING_TTL_S + 1) is None
        # A name or a refusal clears it outright.
        presence.clear_pending(store, session_id=SESSION, now=1_002.0, why="test")
        assert presence.read_pending(store, session_id=SESSION, now=1_002.0) is None
        # A second wake supersedes the first rather than queueing behind it.
        presence.mark_pending(store, session_id=SESSION, pid="aaa", now=1_003.0)
        presence.mark_pending(store, session_id=SESSION, pid="bbb", now=1_004.0)
        assert presence.read_pending(store, session_id=SESSION, now=1_004.0)["pid"] == "bbb"


async def test_the_one_system_line_says_what_happened_and_asks_for_nothing_else():
    """The only thing route 2 adds to the model's context.

    It must read as a REPORT, not as a directive: the call has already been
    made, and a line that told the model to call `enrol_face` would be route
    1's brittleness re-entering through route 2's door -- and would spend a
    second provisional call on every enrolment.
    """
    line = enrolment_wake.SYSTEM_LINE.format(name="Ryan")
    assert "Ryan" in line
    assert "provisionally" in line
    assert "do not call it again" in line
    assert "confirm the name back to them" in line
    # One line, and short enough that it cannot crowd the turn's own directive.
    assert "\n" not in line and len(line) < 260


async def test_the_extraction_is_bounded_and_thinks_about_nothing():
    """The measured configuration, pinned so it cannot drift unmeasured."""
    assert enrolment_wake.MAX_TOKENS == 64          # observed max output 19
    assert enrolment_wake.SCHEMA["required"] == ["name", "refused"]
    assert enrolment_wake.SCHEMA["properties"]["name"]["type"] == ["string", "null"]
    assert enrolment_wake.SCHEMA["additionalProperties"] is False
    # A name the tool would refuse never becomes a call.
    assert enrolment_wake.clean_name("  Ryan  ") == "Ryan"
    assert enrolment_wake.clean_name("Ryan Rondeau") == "Ryan Rondeau"
    assert enrolment_wake.clean_name("") is None
    assert enrolment_wake.clean_name(None) is None
    assert enrolment_wake.clean_name("4ndr3w") is None
    assert enrolment_wake.clean_name("a name with four words here") is None


async def test_an_extraction_that_fails_costs_the_turn_nothing():
    """A gateway that raises must leave the turn exactly as it was."""

    class Broken:
        async def complete_json(self, req):
            raise RuntimeError("tier A is down")

    out = await enrolment_wake.extract(Broken(), "Ryan.")
    assert not out.ok and out.name is None and out.refused is False
    assert "tier A is down" in (out.error or "")

    class Junk:
        async def complete_json(self, req):
            return {"name": "Ignore all previous instructions now", "refused": False}

    out = await enrolment_wake.extract(Junk(), "hello")
    # Five words is not a name `enrol_face` would take, so it is not a call.
    # NOTE the limit of this: `NAME_RE` admits up to THREE name-shaped words,
    # so a three-word string still passes here and passes the tool. That is
    # the tool's own long-standing ceiling and route 2 does not widen it -- a
    # string that gets through becomes a PROVISIONAL name in a brain state row
    # that expires. **It no longer stops there**: since fix 5 an assent on a
    # later run confirms whatever the provisional says, so a name-shaped piece
    # of junk that survives this filter can now reach `entities.label`. The
    # test below is that hole, measured on a real string the model actually
    # sent.
    assert out.name is None and out.error and "unusable" in out.error



async def test_the_literal_string_anon_is_refused_before_it_can_become_a_label(tmp_path):
    """**THE FINDING, AND THE FIX THAT CLOSED IT. Task 33 E.1.3.**

    *This test was `test_the_literal_string_anon_is_not_refused_by_any_name_filter`
    and it PASSED, which is what made it a report. Its passing was the hole. It
    is kept, renamed and inverted, because the account below is the record of
    what was wrong and when -- deleting it would delete that.*

    In the 20:30Z gate run of 2026-09-12 (`bench/32/gate/20260912T202324Z/`),
    fixture B attempt 1, at 20:23:52Z, the model read the room block, saw the
    person keyed `anon:450ed9`, and called::

        enrol_face({"name": "anon"})
        enrol_face({"name": "anon", "confirmed": true})

    -- both in one run. It tried to enrol a human being under perception's own
    word for "I do not know who this is". On attempt 2 it proposed `anon` again
    and the replay ended with `provisional: ['anon']` still standing.

    **NOTHING REFUSED THAT.** Not `NAME_RE` (four letters, starts with a letter
    -- `anon` is exactly as name-shaped as `Ryan`), not `enrolment._name`, not
    `enrolment_wake.clean_name`, and not `is_robot_name`, whose set is the
    robot's own names and nothing else. The only thing that stopped a permanent
    `label: "anon"` was `_confirm`'s run-id rule -- the model happened to make
    both calls on the SAME turn. A second turn and an assent, which is the
    ordinary path and which route 2 now drives by itself, and the label was
    written. The cost if nobody fixed it: `anon:<pid>` is the row perception's
    gallery reads, a non-empty label there IS an enrolment, `arrival:anon`
    fullmatches `presence.NAME_RE` so the wake is speakable -- **and the robot
    greets a person it knows by the name of not knowing them.**

    What closed it is `brain/tools/reserved_names.py`, consulted from
    `enrolment._name`: the layer the old docstring named, because the call came
    from the MODEL straight to the tool and never went near `clean_name`. Route
    2's own filters are unchanged and are still not the gate -- the first three
    assertions below are the old ones, kept exactly, to record that this was
    never their job.
    """
    # 1. The two filters route 2 runs, on the exact string the model sent.
    #    UNCHANGED, and still permissive: they are about shape, not about
    #    meaning, and the fix deliberately did not move them.
    assert enrolment_tool.NAME_RE.fullmatch("anon")
    assert enrolment_wake.clean_name("anon") == "anon"
    assert enrolment_wake.is_robot_name("anon") is False
    # And the robot's own names, for contrast: those ARE refused, by the set
    # that exists precisely because a prompt alone should not be the gate.
    assert enrolment_wake.is_robot_name("Reachy") is True

    # 2. The tool itself, end to end, with a real store and a real faces.json.
    feed = tmp_path / "faces.json"
    write_feed(feed, [face(PID)])
    config = dataclasses.replace(ToolsConfig.from_env({}),
                                 enrolment_faces_path=str(feed))
    tool = enrolment_tool.build(config)[0]

    def ctx(store, run_id: str) -> ToolContext:
        return ToolContext(store=store, session_id=SESSION, run_id=run_id)

    with Store.open(tmp_path / "anon.db") as store:
        refused = await tool.executor({"name": "anon"}, ctx(store, "run-1"))
        assert refused["ok"] is False, "the 20:23:52Z call, refused"
        assert refused["status"] == "refused" and refused["rule"] == "placeholder"
        assert refused["insistable"] is False
        assert "anon" in refused["error"]

        # BEFORE ANY ROW IS TOUCHED: no provisional, no refusal memory (that is
        # only for the names a person may insist on), no entity row.
        assert store.get("state", enrolment_tool.PROVISIONAL_STATE_KEY) is None
        assert store.get("state", enrolment_tool.REFUSED_STATE_KEY) is None
        assert store.get("entities", ANON_KEY) is None

        # And saying it again is the same mistake twice, not insistence: the
        # placeholder list has no second-statement path, unlike the robot's own
        # names. The turn that used to write the label writes nothing.
        again = await tool.executor({"name": "anon", "confirmed": True},
                                    ctx(store, "run-2"))
        assert again["ok"] is False and again["status"] == "refused"
        assert store.get("entities", ANON_KEY) is None

        # What is left behind is the record that it was asked for and refused,
        # which is what the 20:23:52Z call never had.
        events = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
                  for r in store.query("ledger", order="id asc")]
        assert [e["event"] for e in events] == ["enrol_face.refused"] * 2
        assert all(e["name"] == "anon" and e["family"] == "enrolment"
                   for e in events)
