"""Brief 886 (decision 190's "be quiet" half): his telling it to be quiet, in any
wording, takes the dismissal's own path.

How "be quiet" is read before 886: a phrase list at the gate
(`mind.route.DISMISSAL_CANDIDATE_RE`, `\\b(be quiet|not now|shut up|hush|quiet
down|leave me alone|stop talking|i'?m busy)\\b`, read by
`addressing.dismissal_candidate_in` in `GateStack._dismissal_confirmed`). A
candidate is put to the decision engine; every answer but `not_dismissal`
closes the conversation (`step_voice`, reason `dismissal`) and withdraws his
bids for `addressing.WITHDRAW_S`. "Be quite now." is no candidate, so nothing
was read. Now a reply tool, `go_quiet(his_words)`, on 882's pattern: his words
must occur in his turn as transcribed, it acts only on a reply to his voice or
web turn, it adds nothing where the list read the run, and it drives the same
close and withdrawal. The `social.dismissal` row names its `route`.

Driven through a real `RunEngine` with the real `GateStack` as its gate, over
a scripted gateway of contract delta types and a SQLite store in `tmp_path`.
"""

from __future__ import annotations

import contextlib
import dataclasses
import importlib
import json
import types
from typing import Any

import pytest
from brain.gateway import TextDelta, ToolCallDelta, UsageDelta
from brain.mind_loop import inner_life as il
from brain.mind_loop import residents, route_effects
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.social import addressing as addr
from brain.social import rows as social_rows
from brain.social import submit as social_submit
from brain.store import Store
from brain.tools import ToolRegistry
from brain.turn import ManualClock, RunEngine, Turn
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack
from mind.common import read_state, write_state

from mind import route as route_engine
from tests.rules.live_state import no_live_state_dir  # noqa: F401

pytestmark = pytest.mark.asyncio

T0 = 1_000.0
WALL = 1_765_000_000.0
TOOL = "go_quiet"
#: "Be quiet" one word off, as a transcript would carry it.
GARBLED = "Be quite now."


def _quiet_tools():
    """The family's module, or None on the pre-886 tree (each arm then fails
    on what the robot did, not at collection)."""
    try:
        return importlib.import_module("brain.tools.quiet")
    except ImportError:
        return None


class ScriptedGateway:
    """Request k streams `script[k]`; the last repeats."""

    def __init__(self, script) -> None:
        self.script = [list(p) for p in script]
        self.requests: list[Any] = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run(self.script[min(len(self.requests) - 1, len(self.script) - 1)])

    async def _run(self, deltas):
        for delta in deltas:
            yield delta
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)

    async def aclose(self) -> None:
        pass


def call(his_words: str) -> ToolCallDelta:
    return ToolCallDelta(id="q1", name=TOOL,
                         arguments_json=json.dumps({"his_words": his_words}))


def okay() -> TextDelta:
    return TextDelta(text="Okay. [EMOTION:neutral]")


@pytest.fixture()
def rig(tmp_path):
    with make_rig(tmp_path / "hexapod.db") as built:
        yield built


@contextlib.contextmanager
def make_rig(path):
    with Store.open(path) as store:
        cfg = dataclasses.replace(GateConfig(), rest_mode=MODE_OFF, floor_mode=MODE_OFF,
                                  addressing_mode=MODE_ENFORCE)
        stack = GateStack(config=cfg, store=store, clock=ManualClock(T0),
                          wall_clock=lambda: WALL)
        #: A conversation he has opened.
        stack.addressing = addr.step_wake(addr.closed(T0), who="id:Ryan", now=T0).state
        withdrawn: list[tuple[str, float]] = []
        stack.bind(withdraw=lambda who, for_s: withdrawn.append((who, for_s)))
        yield types.SimpleNamespace(store=store, stack=stack, withdrawn=withdrawn)


def registry(rig) -> ToolRegistry:
    module = _quiet_tools()
    assert module is not None, "brain.tools.quiet: no go_quiet tool on this tree"
    reg = ToolRegistry()
    reg.register_family(module.FAMILY, module.build(lambda: rig.stack))
    return reg


async def drive(rig, turn: Turn, script, *, gate: bool = True):
    gateway = ScriptedGateway(script)
    engine = RunEngine(store=rig.store, gateway=gateway, broadcast=lambda s, f: None,
                       gate=rig.stack if gate else None, clock=ManualClock(T0),
                       tools=registry(rig))
    run_id, _admission = await engine.submit(turn)
    await engine.settle()
    assert run_id is not None
    return gateway, run_id


def his(text: str, *, via: str = "voice") -> Turn:
    return Turn(text=text, trigger=via, via=via, speaker="id:Ryan")


def ledger(store, event: str) -> list[dict]:
    return [r["json"] for r in store.query("ledger", order="id asc")
            if r["json"].get("event") == event]


def dismissal_rows(store) -> list[dict]:
    return ledger(store, social_rows.DISMISSAL_EVENT)


def closes(store) -> list[dict]:
    return [r for r in ledger(store, social_rows.ADDRESSING_EVENT)
            if r.get(social_rows.ADDRESSING_REASON) == social_rows.ADDRESSING_BY_DISMISSAL]


def tool_results(gateway) -> list[dict]:
    out = []
    for message in gateway.requests[-1].messages:
        if message.get("role") == "tool":
            out.append(json.loads(message["content"].split("\n")[0]))
    return out


def offered(gateway) -> set[str]:
    return {spec["function"]["name"] for spec in (gateway.requests[0].tools or [])}


def is_open(rig) -> bool:
    return rig.stack.addressing.state != social_rows.ADDRESSING_CLOSED


# =========================================================================
# the brief's five tests
# =========================================================================


async def test_1_a_garbled_be_quiet_with_the_tool_call_goes_quiet(rig):
    assert addr.dismissal_candidate_in(GARBLED) is None, "the phrase path cannot read it"
    gateway, run_id = await drive(rig, his(GARBLED), [[call("Be quite")], [okay()]])
    assert TOOL in offered(gateway)
    [result] = tool_results(gateway)
    assert result.get("ok") is True, result
    #: the dismissal's own close: CLOSED, its transition row, his bids withdrawn
    assert not is_open(rig)
    [close] = closes(rig.store)
    assert close[social_rows.ADDRESSING_RUN_ID] == run_id
    assert close[social_rows.ADDRESSING_WHO] == "id:Ryan"
    assert rig.withdrawn == [("id:Ryan", addr.WITHDRAW_S)]
    [row] = dismissal_rows(rig.store)
    assert row[social_rows.DISMISSAL_ROUTE] == social_rows.DISMISSAL_ROUTE_TOOL
    assert row[social_rows.DISMISSAL_WITHDREW] is True
    assert row[social_rows.DISMISSAL_PHRASE_INDEX] is None
    assert set(row) - {"event", "ts"} == social_rows.DISMISSAL_ROW_KEYS
    #: back to overhearing: the state is the one the phrase leaves (CLOSED),
    #: exactly as the same rig leaves it on "Be quiet." (test 4).


async def test_2_his_words_not_in_his_turn_are_refused_and_nothing_changes(rig):
    gateway, _run_id = await drive(rig, his(GARBLED), [[call("please be quiet")], [okay()]])
    [result] = tool_results(gateway)
    assert result.get("ok") is False and result.get("refused") is True, result
    assert is_open(rig)
    assert closes(rig.store) == [] and dismissal_rows(rig.store) == []
    assert rig.withdrawn == []


def _pass_turn(store) -> Turn:
    """The inner life's own turn for a quiet pass, built by production."""
    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: WALL)
    trigger = il.Trigger(kind="quiet_pressure", why="working a curiosity",
                         observation="Something you have been turning over: the quiet.")
    return il.InnerLife(loop).turn(trigger, research=False)


@pytest.mark.parametrize("kind", ["remark", "undone_act_remark", "presence", "inner_life"])
async def test_3_an_unprompted_run_and_an_inner_life_pass_are_refused(rig, kind):
    if kind == "remark":
        turn = social_submit.remark_turn()
    elif kind == "undone_act_remark":
        turn = social_submit.remark_turn(directive=social_submit.UNDONE_ACT_DIRECTIVE)
    elif kind == "presence":
        turn = Turn(text="Someone arrived.", trigger="presence", via=None)
    else:
        turn = _pass_turn(rig.store)
    gateway, _run_id = await drive(rig, turn, [[call("quiet")], [okay()]], gate=False)
    [result] = tool_results(gateway)
    assert result.get("ok") is not True and result.get("error"), result
    assert is_open(rig)
    assert closes(rig.store) == [] and dismissal_rows(rig.store) == []
    assert rig.withdrawn == []


async def test_4_the_exact_phrase_still_goes_by_the_gate_with_no_model_call(rig):
    gateway, run_id = await drive(rig, his("Be quiet."), [[okay()]])
    assert len(gateway.requests) == 1, "one request: the answer to his turn, no tool round"
    assert not is_open(rig)
    [close] = closes(rig.store)
    assert close[social_rows.ADDRESSING_RUN_ID] == run_id
    assert rig.withdrawn == [("id:Ryan", addr.WITHDRAW_S)]
    [row] = dismissal_rows(rig.store)
    assert row[social_rows.DISMISSAL_ROUTE] == social_rows.DISMISSAL_ROUTE_PHRASE
    assert row[social_rows.DISMISSAL_PHRASE_INDEX] == 0


async def test_4b_on_the_phrase_turn_the_tool_adds_nothing(rig):
    gateway, _run_id = await drive(rig, his("Be quiet."), [[call("Be quiet")], [okay()]])
    [result] = tool_results(gateway)
    assert result.get("ok") is False and result.get("status") == "phrase", result
    assert len(closes(rig.store)) == 1
    [row] = dismissal_rows(rig.store)
    assert row[social_rows.DISMISSAL_ROUTE] == social_rows.DISMISSAL_ROUTE_PHRASE
    assert rig.withdrawn == [("id:Ryan", addr.WITHDRAW_S)], "withdrawn once"


async def test_5_its_quiet_in_here_with_no_call_changes_nothing(rig):
    line = "It's quiet in here."
    gateway, _run_id = await drive(rig, his(line),
                                   [[TextDelta(text="It is. [EMOTION:calm]")]])
    assert TOOL in offered(gateway), "offered on his turn; the model did not call it"
    assert is_open(rig)
    assert closes(rig.store) == [] and dismissal_rows(rig.store) == []
    assert rig.withdrawn == []


# =========================================================================
# the web turn
# =========================================================================


async def test_a_web_turn_of_his_is_offered_it(rig):
    gateway, _run_id = await drive(rig, his(GARBLED, via="web"),
                                   [[call("Be quite")], [okay()]], gate=False)
    [result] = tool_results(gateway)
    assert result.get("ok") is True, result
    assert not is_open(rig)
    assert rig.withdrawn == [("id:Ryan", addr.WITHDRAW_S)]


# =========================================================================
# planning's ruling on 886: the two routes leave the SAME state
# =========================================================================

#: "Be quiet." one word off, at the same length, so `chars` can agree.
GARBLED_SAME_LENGTH = "Be quite."


def _seed_heard(store, text: str) -> None:
    """What the mind loop holds of his turn: the heard window's one item."""
    write_state(store, residents.UTTERANCE_STATE,
                {"items": [{"text": text, "ts": WALL, "speaker": "id:Ryan"}]},
                writer=residents.WRITER)


def _left(rig, turn: Turn, run_id: str) -> dict[str, Any]:
    """Every field the phrase path writes, the route field excepted, with the
    run's own id read as `<run>` (two engines mint two ids)."""

    def norm(value):
        if isinstance(value, dict):
            return {k: norm(v) for k, v in value.items()
                    if k != social_rows.DISMISSAL_ROUTE}
        if isinstance(value, list):
            return [norm(v) for v in value]
        return "<run>" if value == run_id else value

    #: the mind loop's tick, at the gate's wall clock
    route_effects.capture_told_silent(rig.store, WALL)
    rows = [r["json"] for r in rig.store.query("ledger", order="id asc")
            if r["source"] == social_rows.SOURCE or r["source"] == "mood"]
    for row in rows:
        if row.get("event") == social_rows.DISMISSAL_EVENT:
            #: the record of the phrase READ, which the tool route did not do:
            #: which phrase, and the engine's asking (no asker on this rig).
            for key in (social_rows.DISMISSAL_PHRASE_INDEX, social_rows.DISMISSAL_FALLBACK,
                        social_rows.DISMISSAL_BRANCH):
                row.pop(key, None)
    return norm({
        "addressing": dataclasses.asdict(rig.stack.addressing),
        "silence_ruled": turn.silence_ruled,
        "withdrawn": list(rig.withdrawn),
        "told_silent_at": (read_state(rig.store, route_engine.STATE) or {}).get("told_silent_at"),
        "rows": rows,
    })


async def test_6_the_phrase_and_go_quiet_leave_the_same_state(tmp_path):
    with make_rig(tmp_path / "phrase.db") as phrase_rig:
        _seed_heard(phrase_rig.store, "Be quiet.")
        turn = his("Be quiet.")
        _gw, run_id = await drive(phrase_rig, turn, [[okay()]])
        by_phrase = _left(phrase_rig, turn, run_id)
    with make_rig(tmp_path / "tool.db") as tool_rig:
        _seed_heard(tool_rig.store, GARBLED_SAME_LENGTH)
        turn = his(GARBLED_SAME_LENGTH)
        _gw, run_id = await drive(tool_rig, turn, [[call("Be quite")], [okay()]])
        by_tool = _left(tool_rig, turn, run_id)
    assert by_phrase["silence_ruled"] == "be_quiet"
    assert by_phrase["told_silent_at"] == WALL
    assert by_phrase["withdrawn"] and by_phrase["rows"]
    assert len(by_tool["rows"]) == len(by_phrase["rows"])
    for tool_row, phrase_row in zip(by_tool["rows"], by_phrase["rows"], strict=True):
        assert tool_row == phrase_row, {
            k: (tool_row.get(k), phrase_row.get(k)) for k in set(tool_row) | set(phrase_row)
            if tool_row.get(k) != phrase_row.get(k)}
    assert by_tool == by_phrase
