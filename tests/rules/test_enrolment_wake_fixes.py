"""The four defects the 2026-09-12 walk-in put in the rows, each pinned.

Ryan stood at the robot. The dwell wake fired, it asked, he said *"Hey Vg, I'm
Ryan."* -- the STT hears the robot's own wake word "Reachy" as "Vg" -- and the
model did the right thing: it said "Ryan. Is that right?" and called
`enrol_face({"name": "Ryan"})`. Everything after that went wrong, and every one
of the failures is in this file:

1. **Route 2 never ran.** `state.mind.presence_wakes.pending` read
   `extractions: 0`. Its precondition was "the face binder tied this SPEAKER to
   the pid the wake is about", and `turns.speaker` is NULL on every voice turn
   the Pi sends, so `speaker_bindings` is empty and the binder ties nothing to
   anybody -- the condition could not be met on the robot at all. The brain
   made none of the calls; the two that happened were the model's own.
2. **The inner voice overwrote the provisional.** Run `rc00989e4e42e`, session
   `reachy-iv`, called `enrol_face({"name": "Vg"})` and replaced the `Ryan` the
   conversation had just written. The proposer turn is `read_only` and was
   offered three tools, `enrol_face` not among them -- but the ENGINE executed
   it anyway, because offering was filtered and execution was not.
3. **`confirmed` could not be sent.** Three consecutive calls died on
   `"confirmed must be true or false"` with `"true"`, `"True"` and `"true"`,
   and the model gave up and re-proposed the name.
4. **The provisional never rendered.** `ROOM.md` said *"One person not yet
   introduced is here."* with a live unexpired row for `anon:450ed9`.

And one thing the rows show that is not a bug in any of the above: after Ryan
said "Yes.", the model replied *"Right then. Ryan."* and **called nothing**, so
an assented name stayed unconfirmed. The confirmation is now the brain's too,
and the last class here is that.

**Nothing in this file touches Tier A**: the gateway is a stub that returns the
payload the test hands it, which is what makes this the file that can be run
while Ryan is using the robot. What it therefore does NOT prove is that the
real model returns those payloads for those utterances -- that is
`test_enrolment_wake_replay.py --live`'s job and it has not been run.
"""

from __future__ import annotations

import json
import pathlib
import time
from typing import Any

import pytest
import pytest_asyncio
from brain.context.assembly import LiveBlockSource
from brain.context.views import render_room_view
from brain.mind_loop import presence
from brain.store import Store
from brain.tools import ToolRegistry, ToolsConfig
from brain.tools import enrolment as enrolment_tool
from brain.turn import RunEngine, Turn, binder as binder_mod, enrolment_wake
from brain.turn.turns import Run, RunState

#: Strict asyncio mode (`pyproject.toml`), and this file has sync tests in it,
#: so the mark goes on the async functions one at a time rather than on the
#: module -- a module-level `pytestmark` here warns on every sync test.
asyncio = pytest.mark.asyncio

#: The pid the live wake carried (`[LOOK:450ed9]`) and the session it was on.
PID = "450ed9"
SESSION = "bench-walkin"

#: The three payloads that were rejected on 2026-09-12, verbatim from the
#: `tool_calls` rows (171, 172, 174).
REJECTED_PAYLOADS = (
    '{"name": "Vg", "confirmed": "true"}',
    '{"name": "Vg", "confirmed": "True"}',
    '{"name": "Vg", "confirmed": "true"}',
)


def iso(t: float) -> str:
    import datetime as dt

    return dt.datetime.fromtimestamp(t, dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def face(pid: str, *, attentive: bool = True, label: str | None = None) -> dict:
    return {"track_id": "t" + pid, "status": "unknown_stable", "label": label,
            "pid": pid, "attentive": attentive, "bbox": [1, 2, 3, 4],
            "landmarks": []}


def write_feed(path: pathlib.Path, faces: list, *, ts: float | None = None) -> None:
    path.write_text(json.dumps({"ts": time.time() if ts is None else ts,
                                "camera": "new", "frame": {"w": 1920, "h": 1080},
                                "faces": faces}))


class StubGateway:
    """Returns the queued `complete_json` payloads, in order, and records the
    requests. `complete_stream` is never reached: these tests drive the route 2
    method directly, not the whole turn."""

    def __init__(self, payloads: list[Any] | None = None) -> None:
        self.payloads = list(payloads or [])
        self.requests: list[Any] = []

    async def complete_json(self, request: Any) -> Any:
        self.requests.append(request)
        if not self.payloads:
            raise AssertionError("the stub gateway was asked for an unqueued payload")
        payload = self.payloads.pop(0)
        if isinstance(payload, Exception):
            raise payload
        return payload


@pytest_asyncio.fixture
async def bench(tmp_path):
    """A real store, a real `faces.json`, a real registry, a real engine."""
    store = Store.open(tmp_path / "t.sqlite")
    feed = tmp_path / "faces.json"
    write_feed(feed, [face(PID)])
    config = ToolsConfig(enrolment_faces_path=str(feed))
    registry = ToolRegistry()
    registry.register_family("enrolment", enrolment_tool.build(config))
    gateway = StubGateway()
    engine = RunEngine(
        store=store,
        gateway=gateway,
        tools=registry,
        face_binder=binder_mod.FaceSpeakerBinder(feed),
    )
    try:
        yield engine, store, feed, gateway, registry
    finally:
        store.close()


def make_run(*, text: str, session_id: str = SESSION, speaker: str | None = None,
             run_id: str = "r-one", via: str | None = "voice") -> Run:
    turn = Turn(text=text, session_id=session_id, speaker=speaker, via=via)
    return Run(run_id=run_id, session_id=session_id, turn=turn, generation=0,
               started_at=time.time(), state=RunState.PENDING)


def provisional_of(store) -> dict:
    return enrolment_tool.read_provisional(store, now=time.time())


def label_of(store) -> Any:
    """`entities.anon:<pid>.label`, or None when the row does not exist at all
    -- which is the ordinary state, because only a CONFIRMED name creates it."""
    row = store.get("entities", "anon:" + PID)
    return None if row is None else row.get("label")


def ledger_outcomes(store) -> list[str]:
    rows = store.query("ledger", order="id desc", limit=50)
    out = []
    for row in rows:
        payload = row.get("json")
        if isinstance(payload, dict) and payload.get("event") == "enrolment_wake":
            out.append(str(payload.get("outcome")))
    return out


# ======================================================================
# FIX 1: the precondition
# ======================================================================


@asyncio
async def test_extraction_runs_with_no_speaker_at_all(bench):
    """THE DEFECT ITSELF. A voice turn whose `speaker` is NULL -- which is every
    voice turn this robot receives -- with one pending wake and one person in
    view now runs the extraction and enrols."""
    engine, store, _feed, gateway, _registry = bench
    presence.mark_pending(store, session_id=SESSION, pid=PID, now=time.time(),
                          run_id="r-wake")
    gateway.payloads = [{"name": "Ryan", "refused": False}]

    run = make_run(text="Hey Vg, I'm Ryan.", speaker=None)
    await engine._answer_presence_wake(run, None)

    assert gateway.requests, "the extraction did not run"
    assert provisional_of(store)[PID]["name"] == "Ryan"
    assert ledger_outcomes(store) == ["enrolled"]
    assert "registered this face as `Ryan`" in (run.turn.system_context or "")


@asyncio
async def test_no_pending_wake_means_no_extraction(bench):
    """The negative guard, half one, absolute: nothing pending, nothing runs --
    however many people are in view and whatever they say."""
    engine, store, _feed, gateway, _registry = bench
    gateway.payloads = [{"name": "Ryan", "refused": False}]

    await engine._answer_presence_wake(make_run(text="I'm Ryan."), None)

    assert gateway.requests == []
    assert provisional_of(store) == {}


@asyncio
async def test_two_people_in_view_means_no_extraction(bench):
    """The negative guard, half two, absolute. With no direction of arrival
    there is no fact saying which of them spoke (`brain/turn/binder.py`)."""
    engine, store, feed, gateway, _registry = bench
    write_feed(feed, [face(PID), face("other9")])
    presence.mark_pending(store, session_id=SESSION, pid=PID, now=time.time())
    gateway.payloads = [{"name": "Ryan", "refused": False}]

    await engine._answer_presence_wake(make_run(text="I'm Ryan."), None)

    assert gateway.requests == []
    assert provisional_of(store) == {}


@asyncio
async def test_nobody_in_view_means_no_extraction(bench):
    engine, store, feed, gateway, _registry = bench
    write_feed(feed, [face(PID, attentive=False)])
    presence.mark_pending(store, session_id=SESSION, pid=PID, now=time.time())
    gateway.payloads = [{"name": "Ryan", "refused": False}]

    await engine._answer_presence_wake(make_run(text="I'm Ryan."), None)

    assert gateway.requests == []


@asyncio
async def test_a_binding_that_names_another_face_vetoes(bench):
    """Condition 4: when a speaker binding DOES exist it must match."""
    engine, store, _feed, gateway, _registry = bench
    store.set("speaker_bindings", "speaker_0",
              {"face_id": "someone_else", "confidence": 0.9, "bound_by": "face"},
              writer="test")
    presence.mark_pending(store, session_id=SESSION, pid=PID, now=time.time())
    gateway.payloads = [{"name": "Ryan", "refused": False}]

    await engine._answer_presence_wake(make_run(text="I'm Ryan.", speaker="speaker_0"),
                                       None)

    assert gateway.requests == []


@asyncio
async def test_a_binding_that_matches_does_not_veto(bench):
    engine, store, _feed, gateway, _registry = bench
    store.set("speaker_bindings", "speaker_0",
              {"face_id": PID, "confidence": 0.9, "bound_by": "face"}, writer="test")
    presence.mark_pending(store, session_id=SESSION, pid=PID, now=time.time())
    gateway.payloads = [{"name": "Ryan", "refused": False}]

    await engine._answer_presence_wake(make_run(text="I'm Ryan.", speaker="speaker_0"),
                                       None)

    assert provisional_of(store)[PID]["name"] == "Ryan"


@asyncio
async def test_a_non_voice_turn_never_extracts(bench):
    engine, store, _feed, gateway, _registry = bench
    presence.mark_pending(store, session_id=SESSION, pid=PID, now=time.time())
    gateway.payloads = [{"name": "Ryan", "refused": False}]

    await engine._answer_presence_wake(make_run(text="I'm Ryan.", via=None), None)

    assert gateway.requests == []


# ======================================================================
# FIX 2: a run may only execute what its own request offered
# ======================================================================


def read_only_registry() -> ToolRegistry:
    from brain.tools.registry import Tool

    async def look(arguments, ctx):
        return {"ok": True}

    async def act(arguments, ctx):
        raise AssertionError("a tool that was not offered must never execute")

    registry = ToolRegistry()
    registry.register_family("camera", [
        Tool(name="camera_look", description="look", parameters={},
             executor=look, family="camera", read_only=True)])
    registry.register_family("enrolment", [
        Tool(name="enrol_face", description="enrol", parameters={},
             executor=act, family="enrolment", read_only=False)])
    return registry


def test_the_read_only_surface_excludes_enrol_face():
    """The inner voice's tool set, as the registry renders it. `enrol_face` is
    not read-only and so is not on it -- this was already true on 2026-09-12
    and the `tool_loop` row's `tools_offered: 3` is the evidence."""
    names = {s["function"]["name"]
             for s in read_only_registry().specs(read_only=True) or []}
    assert "enrol_face" not in names
    assert "camera_look" in names


@asyncio
async def test_the_proposer_turn_is_rendered_the_read_only_surface(bench):
    """`Turn.read_only` -> `_tool_specs` -> the narrow list. The inner-voice
    proposer is the one turn that sets it (`mind_loop/deliver.py`)."""
    engine, _store, _feed, _gateway, _registry = bench
    engine.tools = read_only_registry()
    proposer = make_run(text="a thought", session_id="reachy-iv")
    proposer.turn.read_only = True
    proposer.turn.via = None

    offered = engine._tool_specs(proposer)

    assert {s["function"]["name"] for s in offered} == {"camera_look"}


@asyncio
async def test_a_tool_the_turn_was_not_offered_is_refused_not_executed(bench):
    """**THE HARDENING.** Removing `enrol_face` from the offered list was never
    enough: on 2026-09-12 the proposer was offered three tools, called
    `enrol_face` anyway and the engine RAN it. A run may now only execute what
    its own request carried, so the exclusion is a wall and not a hint."""
    engine, store, _feed, _gateway, _registry = bench
    engine.tools = read_only_registry()
    proposer = make_run(text="a thought", session_id="reachy-iv", run_id="rc00989e4e42e")
    proposer.turn.read_only = True
    proposer.tool_specs = engine._tool_specs(proposer)

    class Call:
        name = "enrol_face"
        arguments_json = '{"name": "Vg"}'

    result = await engine._execute_tool(None, proposer, Call())

    # The executor above raises if it is ever reached; getting here is half the
    # assertion. The other half is that the model is told, in words.
    assert result.error
    assert "not available on this turn" in str(result.result)
    events = [r.get("json", {}).get("event") for r in store.query("ledger", limit=20)]
    assert "tool_not_offered" in events


@asyncio
async def test_a_tool_the_turn_WAS_offered_still_executes(bench):
    """The gate must not be a general ban. The conversation's own turn offers
    `enrol_face` and calls it."""
    engine, _store, _feed, _gateway, _registry = bench
    engine.tools = read_only_registry()
    run = make_run(text="I'm Ryan.")
    run.tool_specs = engine._tool_specs(run)   # read_only False -> all of them

    class Call:
        name = "camera_look"
        arguments_json = "{}"

    result = await engine._execute_tool(None, run, Call())
    assert result.error is None


# ======================================================================
# FIX 2, hardened: a provisional belongs to the session that heard it
# ======================================================================


async def run_tool(registry, store, *, arguments: str, session_id: str,
                   run_id: str) -> Any:
    from brain.tools import ToolContext

    return await registry.execute(
        "enrol_face", arguments,
        ToolContext(store=store, gateway=None, session_id=session_id, run_id=run_id))


@asyncio
async def test_another_session_cannot_overwrite_a_live_provisional(bench):
    """THE CLOBBER, 2026-09-12: `reachy` wrote `Ryan`, then `reachy-iv` wrote
    `Vg` over it. Even if the inner voice regains a tool, this is now refused."""
    _engine, store, _feed, _gateway, registry = bench

    first = await run_tool(registry, store, arguments='{"name": "Ryan"}',
                           session_id="reachy", run_id="r864ca1ed295b")
    assert first.result["ok"]

    second = await run_tool(registry, store, arguments='{"name": "Vg"}',
                            session_id="reachy-iv", run_id="rc00989e4e42e")

    assert second.result["ok"] is False
    assert second.result["held_by"] == "reachy"
    assert provisional_of(store)[PID]["name"] == "Ryan"
    assert provisional_of(store)[PID]["session_id"] == "reachy"


@asyncio
async def test_the_same_session_may_correct_the_name(bench):
    """The other direction, and it must stay open: a person correcting the
    robot ("no, with a Y") is the whole reason the row is provisional."""
    _engine, store, _feed, _gateway, registry = bench

    await run_tool(registry, store, arguments='{"name": "Rian"}',
                   session_id="reachy", run_id="r1")
    second = await run_tool(registry, store, arguments='{"name": "Ryan"}',
                            session_id="reachy", run_id="r2")

    assert second.result["ok"]
    assert provisional_of(store)[PID]["name"] == "Ryan"


@asyncio
async def test_another_sessions_provisional_is_not_erased(bench):
    """The old code dropped every other session's entry on each propose. A
    second person, a second pid, a second session: both rows survive."""
    _engine, store, feed, _gateway, registry = bench
    await run_tool(registry, store, arguments='{"name": "Ryan"}',
                   session_id="reachy", run_id="r1")
    write_feed(feed, [face("bbbbbb")])
    await run_tool(registry, store, arguments='{"name": "Sam"}',
                   session_id="console", run_id="r2")

    pending = provisional_of(store)
    assert pending[PID]["name"] == "Ryan"
    assert pending["bbbbbb"]["name"] == "Sam"


# ======================================================================
# FIX 3a: `confirmed` accepts what the model actually sends
# ======================================================================


@pytest.mark.parametrize("arguments", REJECTED_PAYLOADS)
@asyncio
async def test_the_three_rejected_payloads_are_no_longer_schema_errors(bench, arguments):
    """The exact three `tool_calls.arguments` of rows 171, 172 and 174. None of
    them may come back with the schema error that killed them on the night."""
    _engine, store, _feed, _gateway, registry = bench
    # A provisional to confirm, from an EARLIER run -- which is the tool's own
    # rule and is not being relaxed here.
    await run_tool(registry, store, arguments='{"name": "Vg"}',
                   session_id="reachy", run_id="r-earlier")

    result = await run_tool(registry, store, arguments=arguments,
                            session_id="reachy", run_id="r-later")

    assert result.result["ok"] is True, result.result
    assert result.result["status"] == "enrolled"
    assert label_of(store) == "Vg"


def test_confirmed_still_refuses_a_value_that_is_not_a_boolean():
    """Leniency in one direction only: "maybe" is an error, not a quiet False."""
    with pytest.raises(enrolment_tool.SchemaError) as caught:
        enrolment_tool._flag({"confirmed": "maybe"}, "confirmed")
    assert "true or false" in str(caught.value)


@pytest.mark.parametrize("value,expected", [
    (True, True), (False, False), ("true", True), ("True", True),
    ("false", False), ("False", False), ("yes", True), ("no", False),
    (1, True), (0, False), (None, False),
])
def test_the_accepted_spellings(value, expected):
    assert enrolment_tool._flag({"confirmed": value}, "confirmed") is expected


# ======================================================================
# FIX 3b: the robot's own name is never the speaker's name
# ======================================================================


def test_the_schema_instruction_names_the_robot_and_its_mishearings():
    for word in ("Reachy", "Richie", "Reggie", "Vg", "Vee gee"):
        assert word in enrolment_wake.SYSTEM, word
    assert "NEVER the speaker's name" in enrolment_wake.SYSTEM


@pytest.mark.parametrize("heard", ["Reachy", "richie", "Reggie", "Vg", "vg",
                                   "Vee gee", "Vee-Gee", "veegee"])
def test_the_robot_name_guard(heard):
    assert enrolment_wake.is_robot_name(heard)


@pytest.mark.parametrize("heard", ["Ryan", "Reg", "Richard", "Vega", "Vigo"])
def test_the_guard_does_not_eat_real_names(heard):
    assert not enrolment_wake.is_robot_name(heard)


@asyncio
async def test_a_model_that_returns_the_robots_name_enrols_nobody(bench):
    """`SYSTEM` tells the model the rule; this is what makes it so. The wake
    stays pending, because the question is still unanswered."""
    engine, store, _feed, gateway, _registry = bench
    presence.mark_pending(store, session_id=SESSION, pid=PID, now=time.time())
    gateway.payloads = [{"name": "Vg", "refused": False}]

    await engine._answer_presence_wake(make_run(text="Hey Vg."), None)

    assert provisional_of(store) == {}
    assert ledger_outcomes(store) == ["robot-name"]
    assert presence.read_pending(store, session_id=SESSION, now=time.time())


@asyncio
async def test_ryans_sentence_extracts_ryan(bench):
    """"Hey Vg, I'm Ryan" -- the sentence itself, end to end through the route,
    with the model's answer stubbed to the one the schema instruction asks for."""
    engine, store, _feed, gateway, _registry = bench
    presence.mark_pending(store, session_id=SESSION, pid=PID, now=time.time())
    gateway.payloads = [{"name": "Ryan", "refused": False}]

    await engine._answer_presence_wake(make_run(text="Hey Vg, I'm Ryan."), None)

    assert provisional_of(store)[PID]["name"] == "Ryan"


# ======================================================================
# FIX 5: the confirmation is the brain's too
# ======================================================================


async def enrol_then(engine, store, gateway, *, answer: dict,
                     text: str = "Yes.") -> Run:
    """The proposal turn, then the answering turn, both through the route."""
    presence.mark_pending(store, session_id=SESSION, pid=PID, now=time.time())
    gateway.payloads = [{"name": "Ryan", "refused": False}]
    await engine._answer_presence_wake(make_run(text="I'm Ryan.", run_id="r-one"), None)

    gateway.payloads = [answer]
    second = make_run(text=text, run_id="r-two")
    await engine._answer_presence_wake(second, None)
    return second


@asyncio
async def test_the_wake_moves_to_the_confirm_stage_not_to_cleared(bench):
    engine, store, _feed, gateway, _registry = bench
    presence.mark_pending(store, session_id=SESSION, pid=PID, now=time.time())
    gateway.payloads = [{"name": "Ryan", "refused": False}]

    await engine._answer_presence_wake(make_run(text="I'm Ryan."), None)

    row = presence.read_pending(store, session_id=SESSION, now=time.time())
    assert row["stage"] == presence.STAGE_CONFIRM
    assert row["name"] == "Ryan"


@asyncio
async def test_yes_confirms_the_name_without_the_model(bench):
    """THE SECOND HALF OF THE NIGHT. "Yes." -> the model said "Right then.
    Ryan." and called nothing. Now the brain calls it."""
    engine, store, _feed, gateway, _registry = bench

    second = await enrol_then(engine, store, gateway,
                              answer={"agreed": True, "denied": False})

    assert label_of(store) == "Ryan"
    assert store.get("entities", "anon:" + PID)["enrolled_by"] == "conversation"
    assert provisional_of(store) == {}
    assert presence.read_pending(store, session_id=SESSION, now=time.time()) is None
    assert "confirmed that their name is `Ryan`" in (second.turn.system_context or "")
    assert ledger_outcomes(store)[0] == "confirmed"


@asyncio
async def test_no_clears_the_provisional_and_writes_no_label(bench):
    engine, store, _feed, gateway, _registry = bench

    await enrol_then(engine, store, gateway, text="No, it's Brian.",
                     answer={"agreed": False, "denied": True})

    assert label_of(store) is None
    assert provisional_of(store) == {}
    assert presence.read_pending(store, session_id=SESSION, now=time.time()) is None


@asyncio
async def test_neither_leaves_the_provisional_exactly_alone(bench):
    """The common case: they said something else. Nothing is written, nothing
    is cleared, and the next thing they say is still an answer."""
    engine, store, _feed, gateway, _registry = bench

    await enrol_then(engine, store, gateway, text="What time is it?",
                     answer={"agreed": False, "denied": False})

    assert label_of(store) is None
    assert provisional_of(store)[PID]["name"] == "Ryan"
    row = presence.read_pending(store, session_id=SESSION, now=time.time())
    assert row["stage"] == presence.STAGE_CONFIRM


@asyncio
async def test_both_true_is_read_as_neither(bench):
    engine, store, _feed, gateway, _registry = bench

    await enrol_then(engine, store, gateway, answer={"agreed": True, "denied": True})

    assert label_of(store) is None
    assert provisional_of(store)[PID]["name"] == "Ryan"


@asyncio
async def test_the_confirmation_guard_is_the_same_one(bench):
    """Two people in view: no confirmation call either. The guard is on the
    route, not on one stage of it."""
    engine, store, feed, gateway, _registry = bench
    presence.mark_pending(store, session_id=SESSION, pid=PID, now=time.time())
    gateway.payloads = [{"name": "Ryan", "refused": False}]
    await engine._answer_presence_wake(make_run(text="I'm Ryan.", run_id="r-one"), None)

    write_feed(feed, [face(PID), face("other9")])
    gateway.payloads = []          # a call here would raise
    await engine._answer_presence_wake(make_run(text="Yes.", run_id="r-two"), None)

    assert label_of(store) is None


@asyncio
async def test_the_confirmation_call_carries_the_flag_as_a_real_boolean(bench):
    """What the brain sends is `true`, not `"true"` -- the leniency in `_flag`
    is for the model, and nothing in the brain relies on it."""
    engine, store, _feed, gateway, _registry = bench

    await enrol_then(engine, store, gateway, answer={"agreed": True, "denied": False})

    rows = store.query("tool_calls", order="id desc", limit=5)
    confirming = [r for r in rows
                  if isinstance(r.get("arguments"), (str, dict))
                  and "confirmed" in json.dumps(r.get("arguments"))]
    assert confirming, rows
    arguments = confirming[0]["arguments"]
    if isinstance(arguments, str):
        arguments = json.loads(arguments)
    assert arguments["confirmed"] is True


@asyncio
async def test_the_confirmation_is_thinking_off_and_carries_no_tools(bench):
    """The measured shape of the route 2 call, on the new call too."""
    engine, store, _feed, gateway, _registry = bench

    await enrol_then(engine, store, gateway, answer={"agreed": True, "denied": False})

    request = gateway.requests[-1]
    assert request.thinking is False
    assert getattr(request, "tools", None) in (None, (), [])
    assert request.max_tokens == enrolment_wake.MAX_TOKENS
    assert request.schema == enrolment_wake.CONFIRM_SCHEMA
    assert len(request.messages) == 2


# ======================================================================
# FIX 4: the provisional renders
# ======================================================================


def room_store(tmp_path, *, name: str | None, session_id: str = "reachy"):
    store = Store.open(tmp_path / "room.sqlite")
    now = time.time()
    store.set("state", "room_now",
              {"json": {"ts": now - 2, "camera_ok": True, "people": 0,
                        "unknowns": 1, "names": []}}, writer="test")
    store.set("entities", "anon:" + PID,
              {"kind": "person", "face_person_id": PID, "last_seen": iso(now - 2),
               "confidence": 1.0, "source": "head", "frame": "head_camera"},
              writer="test")
    if name:
        store.set("state", "enrolment.provisional",
                  {"json": {"version": 1, "at": iso(now),
                            "pending": {PID: {"name": name, "pid": PID,
                                              "entity_key": "anon:" + PID,
                                              "session_id": session_id,
                                              "run_id": "r1", "at": iso(now),
                                              "expires_at": now + 600}}}},
                  writer="test")
    return store, now


def test_the_prompt_block_renders_the_provisional(tmp_path):
    """This was ALREADY true and the walk-in's report is wrong about it: the
    block the model is shown has rendered the guess since Part C.2 landed. It
    is asserted here because the report said otherwise and the next person to
    read it should find the answer, not the question."""
    store, now = room_store(tmp_path, name="Ryan")
    try:
        assert "Probably Ryan is here." in LiveBlockSource(store).room(now)
    finally:
        store.close()


def test_the_room_view_now_renders_what_the_prompt_sees(tmp_path):
    """THE ACTUAL DEFECT. `ROOM.md`'s `As the prompt sees it` fence called
    `render_room` with no `provisional`, so the file said "One person not yet
    introduced is here." while the model was being shown "Probably Vg is
    here." -- which is exactly what was read off the robot on 2026-09-12."""
    store, now = room_store(tmp_path, name="Vg", session_id="reachy-iv")
    try:
        entities = store.query("entities", order="last_seen desc", limit=12)
        from brain.context.assembly import provisional_names

        payload = store.get("state", "enrolment.provisional")["json"]
        text = render_room_view(store.get("state", "room_now")["json"], entities,
                                now=now, provisional=provisional_names(payload, now))
        assert "Probably Vg is here." in text
        assert "One person not yet introduced is here." not in text
    finally:
        store.close()


def test_the_room_view_without_a_provisional_is_unchanged(tmp_path):
    store, now = room_store(tmp_path, name=None)
    try:
        entities = store.query("entities", order="last_seen desc", limit=12)
        text = render_room_view(store.get("state", "room_now")["json"], entities,
                                now=now)
        assert "One person not yet introduced is here." in text
    finally:
        store.close()


def test_an_expired_provisional_renders_as_nobody(tmp_path):
    store, now = room_store(tmp_path, name="Ryan")
    try:
        entities = store.query("entities", order="last_seen desc", limit=12)
        from brain.context.assembly import provisional_names

        payload = store.get("state", "enrolment.provisional")["json"]
        later = now + 1000.0
        assert provisional_names(payload, later) == {}
    finally:
        store.close()
