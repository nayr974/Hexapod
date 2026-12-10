"""Brief 721: each call is sampled for the work it does (Ryan, through
planning: "I think we should adjust the temperature settings appropriately
for the systems they control").

ONE table by kind of work (`brain/turn/sampling.py`, `TABLE`) that every Tier A
and Tier B caller reads:

* THE CENSUS: every request construction in the tree reads its row
  (`**sampling.request_kwargs(...)`, or the engine's `_sampling_for`), names
  no sampling field of its own, and is in `CALLERS`; no caller keeps a
  `TEMPERATURE` of its own; perception's mirror equals the table;
* loom, THINKING, gives two different thoughts on one input over five seeds
  (a stubbed engine that samples with what the request sends);
* a judging call carries no presence penalty;
* the inner voice follows THINKING, not the reply's setting, when that moves;
* the request bodies (gateway `_body`, and perception's raw POSTs) carry the
  table's fields;
* the console's three groups are settable, bounded (400), a ledger row each,
  live on the next call.
"""

from __future__ import annotations

import ast
import importlib
import json
import math
import random
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from brain.app import Config
from brain.console import EventBus, mount_console
from brain.gateway.gateway import _body
from brain.gateway.types import CompletionRequest, JsonRequest, TierConfig, TurnRequest
from brain.store import Store
from brain.turn import sampling
from brain.turn.engine import RunEngine
from brain.turn.states import INNER_LIFE_TRIGGER, IV_PROPOSAL_TRIGGER
from brain.turn.turns import Run, Turn
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.rules.live_state import no_live_state_dir  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
TOKEN = "console-token-for-the-721-tests"
TIER = TierConfig(base_url="http://127.0.0.1:9000", served_model_name="tier-x")
LIVE_ENV = {"BRAIN_TURN_TEMPERATURE": "0.7", "BRAIN_TURN_TOP_P": "0.95",
            "BRAIN_TURN_TOP_K": "20"}
SAMPLING_FIELDS = ("temperature", "top_p", "top_k", "min_p", "presence_penalty", "seed")
REQUESTS = {"TurnRequest", "CompletionRequest", "JsonRequest"}
#: The calls a construction may splat its sampling from: the table's reader,
#: and the engine's (which reads the table for a THINKING run).
READERS = {"request_kwargs", "_sampling_for"}

#: The brief's numbers, spelled here so a table that moves is a red test.
THINKING = {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "presence_penalty": 1.5}
JUDGING = {"temperature": 0.2, "top_p": 0.8, "top_k": 20}
DESCRIBING = {"temperature": 0.2}


@pytest.fixture(autouse=True)
def _no_console_groups():
    """The group setting is process state: every test starts and ends bare."""
    bare = getattr(sampling, "install_groups", lambda _v: None)
    bare({})
    yield
    bare({})


@pytest.fixture
def store(tmp_path) -> Store:
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


# ------------------------------------------------------------- the table


def test_the_table_holds_the_briefs_values():
    assert sampling.TABLE[sampling.THINKING] == THINKING
    assert sampling.TABLE[sampling.JUDGING] == JUDGING
    assert sampling.TABLE[sampling.DESCRIBING] == DESCRIBING
    assert sampling.TABLE[sampling.ON_CARD] == {}
    assert sampling.TABLE[sampling.PINNED] == {"temperature": 0.0}
    assert sampling.GROUPS == (sampling.THINKING, sampling.JUDGING, sampling.DESCRIBING)
    #: The pinned-greedy list is the floor classifier alone, with its reason.
    pinned = [c for c in sampling.CALLERS if c.work == sampling.PINNED]
    assert [(c.module, c.function) for c in pinned] == [("brain.turn.gates", "_classify")]
    assert all(c.why for c in pinned)
    #: A value that was measured is not moved without a measurement: the
    #: enrolment extractions keep the 0.7 their 56/56 was measured at.
    assert sampling.TABLE[sampling.VALIDATED] == {"temperature": 0.7}
    validated = [c for c in sampling.CALLERS if c.work == sampling.VALIDATED]
    assert [(c.module, c.function) for c in validated] == [
        ("brain.turn.enrolment_wake", "extract"),
        ("brain.turn.enrolment_wake", "extract_assent")]
    assert all("bench/32/route2/01-accuracy.txt" in c.why for c in validated)
    assert sampling.VALIDATED not in sampling.GROUPS


def test_the_enrolment_extractions_send_their_measured_temperature():
    import asyncio

    from brain.turn import enrolment_wake

    class Gw:
        def __init__(self) -> None:
            self.requests: list[Any] = []

        async def complete_json(self, req):
            self.requests.append(req)
            return {}

    gw = Gw()
    asyncio.run(enrolment_wake.extract(gw, "I'm Sam", tier="a", priority=0,
                                       deadline_s=1.0, run_id="r", session_id="s"))
    asyncio.run(enrolment_wake.extract_assent(gw, "yes", name="Sam", tier="a", priority=0,
                                              deadline_s=1.0, run_id="r", session_id="s"))
    assert len(gw.requests) == 2
    for req in gw.requests:
        assert _sampled(_body(TIER, req, stream=False)) == {"temperature": 0.7}


# ------------------------------------------------------------- the census


def _constructions() -> list[tuple[str, str, int, ast.Call]]:
    """`(module, enclosing function, line, call)` for every request built in
    `brain/src`. The function is the innermost one, as `CALLERS` names it."""
    out = []
    for path in sorted((ROOT / "brain" / "src").rglob("*.py")):
        module = ".".join(path.relative_to(ROOT / "brain" / "src").with_suffix("").parts)
        if module.endswith(".__init__"):
            module = module[: -len(".__init__")]
        tree = ast.parse(path.read_text(encoding="utf-8"))
        stack: list[str] = []

        def visit(node: ast.AST, module: str = module, stack: list[str] = stack) -> None:
            is_fn = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            if is_fn:
                stack.append(node.name)
            if isinstance(node, ast.Call):
                f = node.func
                name = f.id if isinstance(f, ast.Name) else getattr(f, "attr", None)
                if name in REQUESTS:
                    out.append((module, stack[-1] if stack else "<module>",
                                node.lineno, node))
            for child in ast.iter_child_nodes(node):
                visit(child)
            if is_fn:
                stack.pop()

        visit(tree)
    return out


def _reader(call: ast.Call) -> str | None:
    for kw in call.keywords:
        if kw.arg is None and isinstance(kw.value, ast.Call):
            f = kw.value.func
            name = f.id if isinstance(f, ast.Name) else getattr(f, "attr", None)
            if name in READERS:
                return name
    return None


def test_the_census_every_request_site_reads_the_table():
    found = _constructions()
    assert len(found) >= 27, "the walk found too few request sites to be the tree"
    own = [f"{m}.{fn}:{line} names {kw.arg}" for m, fn, line, call in found
           for kw in call.keywords if kw.arg in SAMPLING_FIELDS]
    assert own == [], "a call site names its own sampling: " + "; ".join(own)
    unread = [f"{m}.{fn}:{line}" for m, fn, line, call in found if _reader(call) is None]
    assert unread == [], "a call site reads no row of the table: " + "; ".join(unread)
    #: Every site is named in `CALLERS`, with the count of constructions, and
    #: every brain entry of `CALLERS` is a site that exists.
    counts: dict[tuple[str, str], int] = {}
    for m, fn, _line, _call in found:
        counts[(m, fn)] = counts.get((m, fn), 0) + 1
    listed = {(c.module, c.function): c.sites for c in sampling.CALLERS
              if c.module.startswith("brain.")}
    assert counts == listed
    #: The engine's own reader is the engine's alone.
    assert {m for m, _fn, _l, call in found if _reader(call) == "_sampling_for"} == {
        "brain.turn.engine"}


def test_no_caller_keeps_a_temperature_of_its_own():
    offenders = []
    for root in ("brain/src", "mind/src", "perception/src"):
        for path in sorted((ROOT / root).rglob("*.py")):
            for node in ast.parse(path.read_text(encoding="utf-8")).body:
                targets = (node.targets if isinstance(node, ast.Assign)
                           else [node.target] if isinstance(node, ast.AnnAssign) else [])
                if any(isinstance(t, ast.Name) and t.id == "TEMPERATURE" for t in targets):
                    offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_perceptions_raw_posts_read_the_mirror_and_it_equals_the_table():
    from perception import sampling as mirror

    for work in (mirror.DESCRIBING, mirror.JUDGING):
        assert mirror.TABLE[work] == sampling.TABLE[work]
        assert mirror.GROUP_KNOBS[work] == sampling.GROUP_KNOBS[work]
    assert mirror.FIELDS == tuple(sampling.CONSOLE_KNOBS)
    for module, work in (("perception.sev", "DESCRIBING"), ("perception.gist", "JUDGING")):
        src = Path(importlib.import_module(module).__file__).read_text(encoding="utf-8")
        assert f"_sampling.request_fields(_sampling.{work}, self.store)" in src, module
        assert '"temperature":' not in src, f"{module} names its own temperature"
        listed = [c for c in sampling.CALLERS if c.module == module]
        assert [c.work for c in listed] == [getattr(sampling, work)], module


# ----------------------------------------------- loom thinks, not greedily


class SamplingEngine:
    """A stand-in Tier B that SAMPLES with what the request sends: logits over
    a few thoughts, softmax at `temperature`, `top_k`/`top_p` cuts, one draw
    from `random.Random(seed)`. Temperature 0 or none sent is argmax."""

    THOUGHTS = ("he waits for the kettle", "the kettle is his pause",
                "he boils it twice when he is thinking", "tea is how he stops",
                "the second boil is a habit")
    LOGITS = (2.0, 1.7, 1.5, 1.2, 1.0)

    def __init__(self, seed: int, ids: list[str]) -> None:
        self.rng = random.Random(seed)
        self.ids = ids
        self.requests: list[Any] = []
        self.thoughts: list[str] = []

    def pick(self, req: Any) -> str:
        t = getattr(req, "temperature", None)
        ranked = sorted(zip(self.LOGITS, self.THOUGHTS, strict=True), reverse=True)
        if not t:
            return ranked[0][1]
        k = getattr(req, "top_k", None) or len(ranked)
        ranked = ranked[:k]
        weights = [math.exp(lg / t) for lg, _ in ranked]
        total = sum(weights)
        p = getattr(req, "top_p", None) or 1.0
        kept, mass = [], 0.0
        for w, (_lg, text) in zip(weights, ranked, strict=True):
            kept.append((w, text))
            mass += w / total
            if mass >= p:
                break
        return self.rng.choices([x for _, x in kept], weights=[w for w, _ in kept])[0]

    async def complete_json(self, req):
        from mind import residents

        self.requests.append(req)
        text = self.pick(req)
        self.thoughts.append(text)
        return {"realization": text, residents.TO_HIM_FIELD: f"I noticed {text}.",
                "beat_ids": self.ids, "watch_terms": ["kettle"]}


@pytest.mark.asyncio
async def test_loom_gives_two_different_thoughts_on_one_input_over_five_seeds(tmp_path):
    from tests.rules.test_mind_loop_reflective import FakeScheduler, _beats, build

    thoughts = []
    for seed in range(5):
        with Store.open(tmp_path / f"seed-{seed}.db") as st:
            ids = [f"m{i}" for i in _beats(st)]
            engine = SamplingEngine(seed, ids)
            jobs = build(st, gateway=engine)
            jobs._scheduler = FakeScheduler()
            await jobs.run_loom()
            assert len(engine.requests) == 1
            req = engine.requests[0]
            assert req.tags == {"consumer": "mind.loom"}
            #: BRIEF 924 (rider): a structured pass is THINKING less its
            #: presence penalty, sent as 0 (`JsonRequest`).
            assert {k: getattr(req, k) for k in THINKING} == {**THINKING,
                                                              "presence_penalty": 0.0}
            thoughts.append(engine.thoughts[0])
    assert len(set(thoughts)) >= 2, f"one thought over five seeds: {thoughts}"


# ---------------------------------------------- judging: no presence penalty


def test_a_judging_call_carries_no_presence_penalty(store, tmp_path):
    from brain.mind_loop import taste_verdict
    from brain.social import l4

    _console(store, _engine(), tmp_path).put(
        "/api/turn/sampling", headers=_auth(),
        json={"thinking": {"presence_penalty": 1.2}, "presence_penalty": 1.0})
    for req in (l4.interpret_request("he laughed"),
                taste_verdict._request("a state", "a", 5.0)):
        body = _body(TIER, req, stream=False)
        assert "presence_penalty" not in body
        assert {k: body[k] for k in JUDGING} == JUDGING
    gate = _body(TIER, JsonRequest(tier="b", priority=1, deadline_s=1.0, messages=[],
                                   schema={"type": "object"},
                                   **sampling.request_kwargs(sampling.PINNED)), stream=False)
    assert gate["temperature"] == 0.0 and "presence_penalty" not in gate


# ----------------------------------------------- the inner voice's split


def _engine(store: Any = None, env: dict[str, str] | None = None) -> RunEngine:
    cfg = Config.from_env(LIVE_ENV if env is None else env)
    return RunEngine(store=store, gateway=object(), assembler=None,
                     thinking=False, sampling=cfg.turn_sampling)


def _console(store: Store, engine: Any, tmp_path) -> TestClient:
    app = FastAPI()
    static = tmp_path / "console"
    static.mkdir(parents=True, exist_ok=True)
    (static / "index.html").write_text("<h1>not built here</h1>", encoding="utf-8")
    api = mount_console(app, store=store, bus=EventBus(), token=TOKEN, session_id="reachy",
                        static_dir=static, brain=SimpleNamespace(engine=engine))
    assert api is not None
    return TestClient(app)


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


_SEQ = iter(range(1, 10_000))


def _wire(engine: RunEngine, **turn: Any) -> dict[str, Any]:
    n = next(_SEQ)
    t = Turn(text="Is the kettle on?", session_id="s-721", **turn)
    run = Run(run_id=f"r-721-{n}", session_id="s-721", turn=t, generation=0, started_at=0.0)
    run.tool_specs = None
    return _body(TIER, engine._request_for(run), stream=True)


def _sampled(body: dict[str, Any]) -> dict[str, Any]:
    return {k: body[k] for k in SAMPLING_FIELDS if k in body}


INNER = [{"trigger": INNER_LIFE_TRIGGER}, {"trigger": IV_PROPOSAL_TRIGGER, "read_only": True},
         {"pass_kind": "quiet_pressure"}]


@pytest.mark.parametrize("turn", INNER)
def test_the_inner_voice_follows_thinking_when_the_replys_setting_changes(
        store, tmp_path, turn):
    engine = _engine()
    client = _console(store, engine, tmp_path)
    assert _sampled(_wire(engine, **turn)) == THINKING
    assert client.put("/api/turn/sampling", headers=_auth(),
                      json={"temperature": 0.3, "presence_penalty": 0.4}).status_code == 200
    #: The reply moved; the inner voice did not.
    assert _sampled(_wire(engine)) == {"temperature": 0.3, "top_p": 0.95, "top_k": 20,
                                       "presence_penalty": 0.4}
    assert _sampled(_wire(engine, **turn)) == THINKING
    #: THINKING moved; the inner voice follows on its next pass, the reply does not.
    assert client.put("/api/turn/sampling", headers=_auth(),
                      json={"thinking": {"temperature": 0.9, "top_k": 40}}).status_code == 200
    assert _sampled(_wire(engine, **turn)) == {**THINKING, "temperature": 0.9, "top_k": 40}
    assert _sampled(_wire(engine))["temperature"] == 0.3


def test_the_env_default_does_not_reach_the_inner_voice():
    engine = _engine(env={"BRAIN_TURN_TEMPERATURE": "1.1", "BRAIN_TURN_SEED": "7"})
    assert _sampled(_wire(engine, trigger=INNER_LIFE_TRIGGER)) == THINKING
    assert _sampled(_wire(engine)) == {"temperature": 1.1, "seed": 7}


# ------------------------------------------------ the request bodies


@pytest.mark.parametrize("cls", [CompletionRequest, JsonRequest, TurnRequest])
@pytest.mark.parametrize("work", ["thinking", "judging", "describing"])
def test_the_request_bodies_carry_the_tables_fields(cls, work):
    extra = {"schema": {"type": "object"}} if cls is JsonRequest else {}
    req = cls(tier="b", priority=1, deadline_s=1.0, messages=[{"role": "user", "content": "x"}],
              **extra, **sampling.request_kwargs(work))
    want = dict(sampling.TABLE[work])
    if cls is JsonRequest and want.get("presence_penalty"):
        #: BRIEF 924 (rider): a structured call sends presence 0.
        want["presence_penalty"] = 0.0
    assert _sampled(_body(TIER, req, stream=False)) == want


def test_on_card_sends_nothing():
    req = TurnRequest(tier="a", priority=0, deadline_s=1.0, thinking=True, messages=[],
                      **sampling.request_kwargs(sampling.ON_CARD))
    assert _sampled(_body(TIER, req, stream=True)) == {}


class _FakeStore:
    def __init__(self, rows: dict[str, Any]) -> None:
        self.rows = rows

    def get(self, table: str, key: str) -> Any:
        assert table == "knobs"
        return self.rows.get(key)


def _posted(monkeypatch, client: Any) -> dict[str, Any]:
    """Run a perception client's `complete` against a fake socket; its body."""
    import http.client

    sent: dict[str, Any] = {}

    class Conn:
        def __init__(self, *a, **k) -> None:
            self.sock = None

        def request(self, method, path, body=None, headers=None):
            sent.update(json.loads(body))

        def getresponse(self):
            payload = json.dumps({"choices": [{"message": {"content": "one person, at a desk"},
                                               "finish_reason": "stop"}],
                                  "usage": {}}).encode()
            return SimpleNamespace(status=200, read=lambda: payload)

        def close(self) -> None:
            pass

    monkeypatch.setattr(http.client, "HTTPConnection", Conn)
    try:
        client.complete([{"role": "user", "content": "x"}])
    except Exception:  # noqa: BLE001 - the parse after the POST is not this test's
        pass
    return sent


def test_perceptions_raw_bodies_carry_the_table_and_the_console_rows(monkeypatch):
    from perception.gist import TierBClient
    from perception.sev import TierAClient

    sev = TierAClient(url="http://127.0.0.1:9", model="m")
    gist = TierBClient(url="http://127.0.0.1:9", model="m")
    assert _sampled(_posted(monkeypatch, sev)) == DESCRIBING
    assert _sampled(_posted(monkeypatch, gist)) == JUDGING
    sev.store = _FakeStore({"sampling.describing.temperature": {"value": 0.5}})
    gist.store = _FakeStore({"sampling.judging.top_k": {"value": 10},
                             "sampling.judging.temperature": {"value": None}})
    assert _sampled(_posted(monkeypatch, sev)) == {"temperature": 0.5}
    assert _sampled(_posted(monkeypatch, gist)) == {**JUDGING, "top_k": 10}


# ------------------------------------------------- the console's groups


def _ledger(store: Store) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", order="id asc")
            if (r.get("json") or {}).get("event") == "turn_sampling"]


def test_the_three_groups_are_shown_settable_and_live_on_the_next_call(store, tmp_path):
    from brain.social import l4

    client = _console(store, _engine(), tmp_path)
    view = client.get("/api/turn/sampling", headers=_auth()).json()
    assert list(view["groups"]) == ["thinking", "judging", "describing"]
    assert view["groups"]["thinking"]["in_use"] == THINKING
    assert view["groups"]["judging"]["fields"]["presence_penalty"]["source"] == "unset"
    assert view["groups"]["describing"]["fields"]["temperature"] == {
        **view["groups"]["describing"]["fields"]["temperature"],
        "in_use": 0.2, "source": "table", "default": 0.2, "console": None,
        "knob": "sampling.describing.temperature"}
    assert "loom" in view["groups"]["thinking"]["applies_to"]
    assert {c["name"] for c in view["callers"]} == {c.name for c in sampling.CALLERS}
    assert {o["work"] for o in view["others"]} == {"pinned", "on_card", "validated"}
    assert {o["name"] for o in view["others"] if o["work"] == "validated"} == {
        "enrolment extraction", "enrolment assent"}
    assert all(o["sampling"] == {"temperature": 0.7} for o in view["others"]
               if o["work"] == "validated")

    r = client.put("/api/turn/sampling", headers=_auth(),
                   json={"judging": {"temperature": 0.35}, "describing": {"top_p": 0.9}})
    assert r.status_code == 200, r.text
    #: The next call, no restart, no store read: a real JUDGING site.
    assert _body(TIER, l4.interpret_request("x"), stream=False)["temperature"] == 0.35
    assert sampling.request_kwargs(sampling.DESCRIBING) == {"temperature": 0.2, "top_p": 0.9}
    r = client.put("/api/turn/sampling", headers=_auth(), json={"judging": {"temperature": None}})
    assert r.status_code == 200, r.text
    assert _body(TIER, l4.interpret_request("x"), stream=False)["temperature"] == 0.2
    #: The stored rows outlive a restart: a new mount installs them.
    sampling.install_groups({})
    _console(store, _engine(), tmp_path)
    assert sampling.request_kwargs(sampling.DESCRIBING) == {"temperature": 0.2, "top_p": 0.9}


def test_each_group_change_is_one_ledger_row_with_old_and_new(store, tmp_path):
    client = _console(store, _engine(), tmp_path)
    client.put("/api/turn/sampling", headers=_auth(), json={"thinking": {"temperature": 0.5}})
    client.put("/api/turn/sampling", headers=_auth(), json={"thinking": {"temperature": 0.6}})
    client.put("/api/turn/sampling", headers=_auth(), json={"thinking": {"temperature": None}})
    rows = _ledger(store)
    assert [r["changes"] for r in rows] == [
        {"thinking.temperature": {"old": None, "new": 0.5}},
        {"thinking.temperature": {"old": 0.5, "new": 0.6}},
        {"thinking.temperature": {"old": 0.6, "new": None}},
    ]
    assert rows[1]["groups_in_use"]["thinking"] == {**THINKING, "temperature": 0.6}
    assert rows[2]["groups_in_use"]["thinking"] == THINKING


@pytest.mark.parametrize("body", [
    {"thinking": {"temperature": 0.09}}, {"judging": {"temperature": 1.51}},
    {"describing": {"top_p": 0}}, {"thinking": {"top_k": 0}},
    {"judging": {"presence_penalty": 2.01}}, {"thinking": {"min_p": 0.1}},
    {"thinking": 0.5}, {"thinking": {}}, {"speaking": {"temperature": 0.5}},
    {"pinned": {"temperature": 0.5}}, {"judging": {"temperature": "cold"}},
    {"thinking": {"temperature": 0.5}, "judging": {"top_k": 1.5}},
])
def test_a_group_value_outside_its_bounds_is_a_400_and_changes_nothing(store, tmp_path, body):
    client = _console(store, _engine(), tmp_path)
    r = client.put("/api/turn/sampling", headers=_auth(), json=body)
    assert r.status_code == 400, r.text
    assert all(store.get("knobs", n) is None
               for g in sampling.GROUP_KNOBS.values() for n in g.values())
    assert sampling.installed_groups() == {}
    assert _ledger(store) == []


def test_the_knob_route_hands_group_rows_to_the_same_validation(store, tmp_path):
    client = _console(store, _engine(), tmp_path)
    name = sampling.GROUP_KNOBS["describing"]["temperature"]
    client.put("/api/turn/sampling", headers=_auth(), json={"describing": {"temperature": 0.3}})
    assert client.put(f"/api/knobs/{name}", headers=_auth(),
                      json={"value": 1.6}).status_code == 400
    r = client.put(f"/api/knobs/{name}", headers=_auth(), json={"value": 0.4})
    assert r.status_code == 200, r.text
    assert r.json()["previous"] == 0.3 and r.json()["value"] == 0.4
    assert sampling.request_kwargs(sampling.DESCRIBING) == {"temperature": 0.4}
    listed = {k["key"]: k for k in client.get("/api/knobs", headers=_auth()).json()["knobs"]}
    assert listed[name]["live"] is True
