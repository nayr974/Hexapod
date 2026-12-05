"""BRIEF 364: what it wants to say is deliberated, and goes on the agenda.

`personality.md` 3.4 (deliberation as an agenda writer), with 4.1. Until 364
nothing asked the robot the direct question -- "what, if anything, do I want
to say to this person, and when?" -- so every agenda item was residue of other
work. `mind.say` is the question; `brain.mind_loop.say` is when it is asked
and the one write.

**THE MODEL IS REACHED THROUGH THE REAL CLIENT, AND ONLY THE SOCKET IS
SCRIPTED** (`relief_bench`, 344's): a real `ModelGateway` over an
`httpx.MockTransport`, so the request body, the `response_format` json_schema
and `_parse_json` are production code, and the faculty runs through the REAL
`ReflectiveJobs.run_asked` -> `_pass_once` that relief rides. Nothing here can
reach the live Tier B: the base URLs are `.invalid`.

**WHAT THE FIXTURES LEAVE UNPROVEN**: whether the live model, given
`say.SYSTEM` and this prompt, returns an object matching `say.SCHEMA`, and
whether what it wants to raise is worth raising. Only the first live ask
after gx10-1's restart settles either.

**NO DATE LITERAL.** Every instant is the `ts` the store stamped on a row this
file seeds (`make test-clock`).

**SEEN TO FAIL ON THE PRE-364 TREE** (origin/main `faf1e73d`'s `brain/src`
and `mind/src`): every arm imports the faculty inside the test, so on that tree
each fails on its own (there is no `mind.say`, no `SayTask`, no `mind_say`
job, no `deliberation` origin) rather than the file failing to collect.
"""

from __future__ import annotations

import ast
import dataclasses
import importlib
import pathlib
from typing import Any

import pytest
from brain.store import Store
from mind.common import epoch

from mind import agenda
from mind import residents as mind_residents
from tests.rules import relief_bench

REPO = pathlib.Path(__file__).resolve().parents[2]
TZ = "America/Vancouver"


def say_engine() -> Any:
    return importlib.import_module("mind.say")


def say_mod() -> Any:
    return importlib.import_module("brain.mind_loop.say")


@pytest.fixture()
def store(tmp_path):
    """A real store, NOT named `hexapod.db`: gx10-2 never has a brain store."""
    with Store.open(tmp_path / "bench-364.db") as handle:
        yield handle


def anchor(store: Any) -> float:
    """The instant every arm runs at: the `ts` the store stamped on a turn."""
    store.append("turns", {"session_id": "reachy", "turn_seq": 1, "role": "user",
                           "source": "voice", "text": "see you after lunch"},
                 writer="test.364")
    rows = store.query("turns", order="id desc", limit=1)
    at = epoch(rows[0].get("ts"))
    assert at is not None
    return float(at) + 60.0


def seed_room(store: Any, now: float, *, key: str = "id:Ryan") -> None:
    """`state.room_now` as perception publishes it, with a roster entry."""
    store.set("state", "room_now", {"json": {
        "ts": now, "camera_ok": True, "people": 1, "unknowns": 0,
        "roster": [{"key": key, "pid": "450ed9", "last_seen": now}]}},
        writer="perception.room")


@dataclasses.dataclass
class Config:
    tz: str = TZ
    session_id: str = "reachy"


@dataclasses.dataclass
class FakeMind:
    """What `SayTask` reads off its `MindLoop`: the store, the clock, and the
    loop's doors -- `asleep`, `addressing_in_conversation`, `held`."""

    store: Any
    clock: float
    config: Any = dataclasses.field(default_factory=Config)
    asleep: Any = None
    addressing_in_conversation: Any = None
    held: Any = None

    def now(self) -> float:
        return float(self.clock)


def build(store: Any, now: float, *replies: Any, refuse: bool = False,
          delay_s: float = 0.0, env: dict[str, str] | None = None,
          budget_s: float | None = None, **doors: Any) -> tuple[Any, list[dict]]:
    mind = FakeMind(store=store, clock=now, **doors)
    transport, sent = relief_bench.engine(*replies, refuse=refuse, delay_s=delay_s)
    relief_bench.wire(mind, transport)
    task = say_mod().SayTask(mind, env=env or {}, budget_s=budget_s)
    return task, sent


def one(want: str = "how his talk with the landlord went", *,
        moment: str = "attentive_episode", hours: float = 4.0,
        sources: list[str] | None = None) -> dict[str, Any]:
    return {"thought": "He mentioned the landlord this morning.", "answer": "one",
            "want": want, "moment": moment, "shelf_hours": hours,
            "sources": ["m1"] if sources is None else sources,
            "why": "I keep wondering how it went."}


def nothing() -> dict[str, Any]:
    return {"thought": "Nothing of mine needs saying.", "answer": "nothing",
            "want": "", "moment": "any", "shelf_hours": 0, "sources": [],
            "why": "a quiet afternoon is fine"}


def say_rows(store: Any) -> list[dict[str, Any]]:
    out = []
    for row in store.query("ledger", where={"source": agenda.LEDGER_SOURCE},
                           order="id asc", limit=500):
        payload = row.get("json")
        if isinstance(payload, dict) and payload.get("event") == "mind.say":
            out.append(payload)
    return out


def events(store: Any) -> list[str]:
    return [str((r.get("json") or {}).get("event"))
            for r in store.query("ledger", order="id asc", limit=1000)]


def items(store: Any) -> list[dict[str, Any]]:
    return list(agenda.load(store).get("items") or ())


def moment(store: Any, now: float, text: str = "Ryan said the landlord is coming") -> str:
    row_id = mind_residents.admit_moment(store, text, now=now, source="inner_voice")
    assert row_id
    return f"ledger:m{row_id}"


# ------------------------------------------------------- the one item


@pytest.mark.asyncio
async def test_A_PRESENT_KNOWN_PERSON_WITH_AN_EMPTY_AGENDA_GETS_ONE_ASK_AND_ONE_ITEM(store):
    now = anchor(store)
    seed_room(store, now)
    source_key = moment(store, now)
    task, sent = build(store, now, one())
    turns_before = len(store.query("turns", limit=1000))
    before = events(store)

    out = await task.tick()

    assert out["outcome"] == "item", out
    assert len(sent) == 1, "one ask, through the real client"
    body = sent[0]
    assert body["response_format"]["json_schema"]["name"] == "say"
    assert body["response_format"]["json_schema"]["schema"] == say_engine().SCHEMA
    prompt = body["messages"][1]["content"]
    assert "Ryan" in prompt and "m1: Ryan said the landlord is coming" in prompt
    got = items(store)
    assert len(got) == 1
    item = got[0]
    assert item["origin"] == "deliberation"
    assert item["target"] == "id:Ryan", "the roster key, never a speaker label"
    assert item["best_moment"] == "attentive_episode"
    assert item["shelf_life_s"] == 4 * 3600.0
    assert item["subject"] == agenda.Item(subject=one()["want"], origin="x").as_row(
        now=now)["subject"], "the WANT, in its own words"
    rows = say_rows(store)
    assert len(rows) == 1 and rows[0]["outcome"] == "item"
    assert rows[0]["sources"] == [{"id": "m1", "kind": "moment", "key": source_key}]
    assert rows[0]["moment"] == "attentive_episode"
    assert rows[0]["agenda_ref"] == agenda.ref_for(item["id"])
    created = [r["json"] for r in store.query("ledger", order="id asc", limit=500)
               if (r.get("json") or {}).get("event") == agenda.EVENT_CREATED]
    assert [c["origin"] for c in created] == ["deliberation"]
    #: IT ONLY WRITES: the agenda row, its lifecycle row and the say row --
    #: no act, no submit, no turn.
    assert sorted(set(events(store)) - set(before)) == ["agenda.created", "mind.say"]
    assert len(store.query("turns", limit=1000)) == turns_before
    health = task.health()
    assert (health["asked"], health["items"], health["nothing"], health["refused"],
            health["duplicate"], health["unreachable"]) == (1, 1, 0, 0, 0, 0)
    assert health["last_ask_age_s"] == 0.0


# ------------------------------------------------- NOTHING and the refractory


@pytest.mark.asyncio
async def test_NOTHING_WRITES_NOTHING_AND_STILL_STARTS_THE_REFRACTORY(store):
    now = anchor(store)
    seed_room(store, now)
    task, sent = build(store, now, nothing(), one(sources=[]), env={
        "BRAIN_MIND_SAY_REFRACTORY_S": "120"})
    assert task.refractory_s == 120.0

    out = await task.tick()
    assert out["outcome"] == "nothing"
    assert items(store) == []
    assert [r["outcome"] for r in say_rows(store)] == ["nothing"]
    state = mind_residents.load_reflective(store)
    assert state.get(mind_residents.run_key("say")) == now, "NOTHING is a pass that ran"

    task.mind.clock = now + 60.0
    seed_room(store, now + 60.0)
    out = await task.tick()
    assert out == {"status": "not asked", "why": "refractory", "in_s": 60.0}
    assert len(sent) == 1

    task.mind.clock = now + 121.0
    seed_room(store, now + 121.0)
    out = await task.tick()
    assert out["outcome"] == "item" and len(sent) == 2
    assert task.health()["nothing"] == 1 and task.health()["items"] == 1


def test_THE_REFRACTORY_DEFAULTS_TO_1800_AND_A_BAD_VALUE_IS_THE_DEFAULT():
    mod = say_mod()
    assert mod.refractory_from_env({}) == 1800.0
    assert mod.refractory_from_env({"BRAIN_MIND_SAY_REFRACTORY_S": "0"}) == 1800.0
    assert mod.refractory_from_env({"BRAIN_MIND_SAY_REFRACTORY_S": "soon"}) == 1800.0
    assert mod.refractory_from_env({"BRAIN_MIND_SAY_REFRACTORY_S": "900"}) == 900.0


# ---------------------------------------- unreachable is never NOTHING


@pytest.mark.asyncio
@pytest.mark.parametrize("how", ["refused socket", "out of budget"])
async def test_AN_UNREACHABLE_TIER_IS_NEVER_A_NOTHING(store, how):
    now = anchor(store)
    seed_room(store, now)
    if how == "refused socket":
        task, sent = build(store, now, refuse=True)
    else:
        #: the stub holds its answer far past the budget, and the budget is long
        #: enough to cover the send under a 12-shard load (a 50 ms budget expired
        #: before the request reached the stub twice in 817's lands, 12-05)
        task, sent = build(store, now, nothing(), delay_s=60.0, budget_s=2.0)

    out = await task.tick()

    assert out["outcome"] == "unreachable", out
    assert len(sent) == 1, "it WAS asked"
    health = task.health()
    assert (health["asked"], health["unreachable"], health["nothing"]) == (1, 1, 0)
    assert [r["outcome"] for r in say_rows(store)] == ["unreachable"]
    assert say_rows(store)[0]["why_not"]
    assert items(store) == []
    state = mind_residents.load_reflective(store)
    assert mind_residents.fired_key("say") not in state, "the refractory did not start"
    #: And the next tick is held off by the RETRY floor, not the refractory --
    #: the reading that tells a dead tier from a robot with nothing to say.
    task.mind.clock = now + 30.0
    seed_room(store, now + 30.0)
    assert (await task.tick())["why"] == "retry floor"


# ------------------------------------------------ refusals are counted


@pytest.mark.asyncio
@pytest.mark.parametrize("reply,reason", [
    ("I would like to talk about the landlord", "not an object"),
    ({**nothing(), "answer": "maybe"}, "bad answer"),
    (one(moment="whenever"), "bad moment"),
    (one(want=""), "one item and no want"),
    (one(sources=["m9"]), "unknown_source"),
])
async def test_AN_INVALID_OBJECT_OR_A_SOURCE_THAT_DOES_NOT_EXIST_IS_REFUSED_AND_COUNTED(
        store, reply, reason):
    now = anchor(store)
    seed_room(store, now)
    moment(store, now)
    task, sent = build(store, now, reply)

    out = await task.tick()

    assert out["outcome"] == "refused" and out["refused"] == reason, out
    assert len(sent) == 1
    assert items(store) == [], "a refused object is NOTHING written"
    assert task.health()["refused"] == 1
    assert task.health()["refused_by"] == {reason: 1}
    assert task.health()["nothing"] == 0, "garbage is not a NOTHING"
    if reason == "unknown_source":
        assert say_rows(store)[0]["unknown_sources"] == ["m9"]


# --------------------------------------------- duplicates, by the agenda's rules


@pytest.mark.asyncio
async def test_A_DUPLICATE_OF_A_RAISED_TODAY_ITEM_IS_DROPPED_AND_COUNTED(store):
    now = anchor(store)
    seed_room(store, now)
    want = one()["want"]
    ident = say_engine().agenda_item({"want": want, "target": "id:Ryan",
                                      "moment": "attentive_episode",
                                      "shelf_s": 3600.0}).ident()
    #: Raised earlier today and since swept: only the day's mark survives,
    #: which is `agenda.sweep`'s own rule (results 309 option 2).
    state = agenda.empty_state()
    agenda.mark_raised(state, ident, now=now - 120.0, tz=TZ)
    agenda.save(store, state)
    task, sent = build(store, now, one(sources=[]))

    out = await task.tick()

    assert out["outcome"] == "duplicate" and out["duplicate_of"] == agenda.DUE_RAISE_PRESSURE, out
    assert items(store) == []
    assert task.health()["duplicate"] == 1 and task.health()["items"] == 0
    assert not [e for e in events(store) if e == agenda.EVENT_CREATED]


@pytest.mark.asyncio
async def test_A_REWORDED_WANT_ALREADY_ON_THE_AGENDA_IS_A_TOPIC_DUPLICATE(store):
    now = anchor(store)
    seed_room(store, now)
    state = agenda.empty_state()
    #: The same topic for him, spent today so it is not DUE (or the faculty
    #: would not be asked at all) -- the agenda's `key_for` is word-order free.
    held = agenda.Item(subject="the landlord talk, how it went with his",
                       origin="relief", target="id:Ryan")
    agenda.add(state, held, now=now - 600.0)
    agenda.mark_raised(state, held.ident(), now=now - 300.0, tz=TZ)
    agenda.save(store, state)
    task, sent = build(store, now, one(sources=[]))

    out = await task.tick()

    assert out["outcome"] == "duplicate" and out["duplicate_of"] == "topic", out
    assert len(items(store)) == 1


# ---------------------------------------------------- when it is NOT asked


def _due_item(store: Any, now: float) -> None:
    state = agenda.empty_state()
    agenda.add(state, agenda.Item(subject="the bread he was baking", origin="intention",
                                  target="id:Ryan"), now=now - 60.0)
    agenda.save(store, state)


def _resting(store: Any, now: float) -> None:
    store.set("state", "rest", {"json": {"w": 0.1, "resting": True, "depth": 1.0,
                                         "ts": now - 5.0, "reason": "night"}},
              writer="test.364")


def _stamped(store: Any, now: float) -> None:
    mind_residents.stamp(store, "say", now - 30.0)


@pytest.mark.asyncio
@pytest.mark.parametrize("case,why", [
    ("conversation open", "conversation open"),
    ("asleep", "asleep"),
    ("resting", "resting"),
    ("voice turn", "voice turn"),
    ("refractory", "refractory"),
    ("no known person", "no known person"),
    ("a speaker label only", "no known person"),
    ("item due", "item due"),
])
async def test_NO_ASK_WHILE_A_CONVERSATION_IS_OPEN_ASLEEP_RESTING_OR_IN_THE_REFRACTORY(
        store, case, why):
    now = anchor(store)
    doors: dict[str, Any] = {}
    seed_room(store, now)
    if case == "conversation open":
        #: `GateStack.arrival_in_conversation`'s own clause words.
        doors["addressing_in_conversation"] = lambda: "open"
    elif case == "asleep":
        doors["asleep"] = lambda: True
    elif case == "resting":
        _resting(store, now)
    elif case == "voice turn":
        doors["held"] = lambda: True
    elif case == "refractory":
        _stamped(store, now)
    elif case == "no known person":
        seed_room(store, now, key="anon:450ed9")
    elif case == "a speaker label only":
        seed_room(store, now, key="speaker_1")
    elif case == "item due":
        _due_item(store, now)
    task, sent = build(store, now, one(), **doors)

    out = await task.tick()

    assert out["status"] == "not asked" and out["why"] == why, out
    assert sent == [], "nothing reached the model"
    assert say_rows(store) == []
    assert [i for i in items(store) if i["origin"] == "deliberation"] == []
    assert task.health()["not_asked"][why] == 1
    assert task.health()["asked"] == 0


@pytest.mark.asyncio
async def test_A_REST_ROW_GONE_STALE_IS_NOT_RESTING(store):
    """The row is the rest watcher's; a stale one is no reading, not a night."""
    now = anchor(store)
    seed_room(store, now)
    store.set("state", "rest", {"json": {"resting": True, "ts": now - 3600.0}},
              writer="test.364")
    task, sent = build(store, now, nothing())
    assert (await task.tick())["outcome"] == "nothing"


# ---------------------------------------------- the arrival, through the loop


@pytest.mark.asyncio
async def test_AN_ARRIVAL_WAKE_IS_NOTED_AND_NAMES_THE_TRIGGER(store):
    """`arrival:Ryan` through the REAL `MindLoop.tick_presence`, then the ask
    is labelled by the arrival and aimed at his roster key."""
    from brain.mind_loop import presence
    from brain.mind_loop.loop import MindConfig, MindLoop

    store.append("ledger", {"source": "perception", "json": {
        "event": "wake", "event_type": "person.enter", "kind": "arrival:Ryan",
        "delivered": False}}, writer="perception.room")
    wake = store.query("ledger", where={"source": "perception"}, order="id desc",
                       limit=1)[0]
    at = float(epoch(wake["ts"]))
    presence.save_cursor(store, now=at, last=int(wake["id"]) - 1, enabled=True)
    seed_room(store, at)
    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, presence_wakes=False,
                                      intent_enabled=False),
                    clock=lambda: at)
    await loop.tick_presence()
    task = loop.say_task
    assert task.health()["arrivals_noted"] == 1

    transport, sent = relief_bench.engine(nothing())
    relief_bench.wire(loop, transport)
    out = await task.tick()
    assert out["outcome"] == "nothing"
    assert say_rows(store)[0]["trigger"] == "arrival:Ryan"
    assert say_rows(store)[0]["target"] == "id:Ryan"
    assert "they just arrived" in sent[0]["messages"][1]["content"]
    assert loop.health()["say"]["nothing"] == 1


def test_THE_LOOP_REGISTERS_mind_say_AND_HEALTH_CARRIES_ITS_KEYS(store):
    from brain.mind_loop.loop import MindConfig, MindLoop

    loop = MindLoop(store=store, gateway=None, config=MindConfig(enabled=True))
    health = loop.health()["say"]
    assert {"asked", "items", "nothing", "refused", "duplicate", "unreachable",
            "last_ask_age_s", "not_asked", "refractory_s"} <= set(health)
    assert health["last_ask_age_s"] is None, "never asked is absent, not zero"

    class Sched:
        def __init__(self) -> None:
            self.added: list[Any] = []

        def add_job(self, spec: Any, handler: Any, **_: Any) -> None:
            self.added.append(spec)

    sched = Sched()
    assert say_mod().register_jobs(sched, loop) == ["mind_say"]
    spec = sched.added[0]
    assert spec.every_s == 10 and spec.quiet and spec.wall_cap_s > say_engine().TIMEOUT_S


# ---------------------------------------------------- the import boundary


#: What the deliberation faculties may never import: anything that speaks,
#: moves, opens a gate or submits a turn. Prefixes over FIRST-PARTY module
#: names, read off the AST (relative imports resolved), so an alias or a
#: `from .. import x` cannot slip past.
FORBIDDEN = ("brain.turn", "brain.social", "brain.body", "brain.tools",
             "brain.integrations", "brain.gateway_voice", "brain.decision",
             "brain.app", "brain.engine_boot", "brain.voice_admission",
             "brain.mind_loop.activities", "brain.mind_loop.deliver",
             "brain.mind_loop.presence", "brain.mind_loop.route_effects",
             "brain.mind_loop.inner_life", "brain.mind_loop.loop",
             "brain.mind_loop.speech_outcome", "brain.mind_loop.appraise")
#: `mind/` is pure: these two may import only the agenda and the commons.
PURE_ALLOWED = {"mind.agenda", "mind.common", "mind"}


def _imported(rel: str, root: pathlib.Path = REPO) -> set[str]:
    path = root / rel
    parts = rel.split("/src/", 1)[1].removesuffix(".py").split("/")
    package = parts[:-1]
    out: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package[:len(package) - (node.level - 1)]
                mod = ".".join(base + ([node.module] if node.module else []))
            else:
                mod = str(node.module)
            out.add(mod)
            out.update(f"{mod}.{a.name}" for a in node.names)
    return out


def _first_party(names: set[str]) -> set[str]:
    return {n for n in names if n.split(".")[0] in ("brain", "mind")}


def test_THE_FACULTY_IMPORTS_NOTHING_THAT_CAN_SPEAK_OR_MOVE():
    brain_side = _first_party(_imported("brain/src/brain/mind_loop/say.py"))
    hits = sorted(n for n in brain_side if n.startswith(FORBIDDEN))
    assert hits == [], f"`brain.mind_loop.say` imports {hits}"
    #: THE POPULATION, so a walk that read nothing cannot pass: the agenda and
    #: the engine it writes through are both imported.
    assert {"mind.agenda", "mind.say"} <= brain_side, sorted(brain_side)
    for rel in ("mind/src/mind/say.py", "mind/src/mind/relief.py"):
        pure = {n for n in _first_party(_imported(rel))
                if not n.startswith(("mind.agenda.", "mind.common."))}
        assert pure <= PURE_ALLOWED, f"{rel} imports {sorted(pure - PURE_ALLOWED)}"


def test_THE_BOUNDARY_WALK_CAN_FAIL(tmp_path):
    """A check is seen to fail before it is trusted: a planted import reds."""
    planted = REPO / "brain/src/brain/mind_loop/say.py"
    text = planted.read_text(encoding="utf-8") + "\nfrom ..turn import engine as _e\n"
    fake = tmp_path / "brain/src/brain/mind_loop/say.py"
    fake.parent.mkdir(parents=True)
    fake.write_text(text, encoding="utf-8")
    names = _first_party(_imported("brain/src/brain/mind_loop/say.py", tmp_path))
    assert "brain.turn.engine" in names and any(n.startswith(FORBIDDEN) for n in names)


# ------------------------------------------------- the origin, declared


def test_THE_ORIGIN_IS_DECLARED_WITH_ITS_SHELF_CEILING_AND_ITS_VALUE():
    engine = say_engine()
    assert engine.ORIGIN == "deliberation"
    assert agenda.SHELF_LIFE_S["deliberation"] == engine.SHELF_MAX_H * 3600.0
    assert agenda.VALUE_BY_ORIGIN["deliberation"] == agenda.VALUE_BY_ORIGIN["relief"]
