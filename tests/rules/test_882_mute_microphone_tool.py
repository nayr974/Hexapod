"""Brief 882 (decision 190): his asking it to mute, in any wording, mutes it.

The trace, 12-07 20:03:00Z: his voice turn 56022 "Mute to yourself or a
button." was one word off 501's phrase list, so it was not a request, and the
reply (56023), told nothing about muting, said it has no mute. Now a reply
tool, `mute_microphone`, takes the words of his it acts on (`his_words`, which
must occur in his turn's text as transcribed, else the call is refused) and
drives 501's own path: one short acknowledgement, then
`MuteSwitch.mute_by_voice` when the acknowledgement's audio has drained
(`GateStack.note_speaker_drained`). It is offered on a reply to a voice or web
turn of his only; an unprompted run, an afterthought, an overheard line and an
inner-life pass are not offered it (the list stays the prompt's head, decision
70, so "not offered" is the execution wall's refusal and, on a read-only turn,
the tail's line naming it). 501's phrase path stays ahead of the model, and on
a turn where it fired the tool is not offered. The `body.mute_by_voice` row
names the route that set it: `phrase` or `tool`.

Driven through a real `RunEngine` with the real `GateStack` as its gate, over a
scripted gateway of contract delta types and a SQLite store in `tmp_path`.
Nobody mutes or unmutes the live mic as a test.
"""

from __future__ import annotations

import dataclasses
import functools
import importlib
import json
import types
from typing import Any

import pytest
from brain.app import Brain
from brain.body.mute import MuteSwitch
from brain.gateway import TextDelta, ToolCallDelta, UsageDelta
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.social import addressing as addr
from brain.social import submit as social_submit
from brain.store import Store
from brain.tools import ToolRegistry
from brain.turn import ManualClock, RunEngine, Turn
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack

from brain import row_keys
from tests.rules.live_state import no_live_state_dir  # noqa: F401

pytestmark = pytest.mark.asyncio

T0 = 1_000.0
WALL = 1_765_000_000.0
TOOL = "mute_microphone"
#: The trace's line, 12-07 20:03:00Z (turn 56022), as transcribed.
HIS_LINE = "Mute to yourself or a button."
EVENT = row_keys.BODY_MUTE_BY_VOICE_EVENT


def _mute_tools():
    """The family's module, or None on the pre-882 tree (each arm then fails
    on what the robot did, not at collection)."""
    try:
        return importlib.import_module("brain.tools.mute")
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
    return ToolCallDelta(id="m1", name=TOOL,
                         arguments_json=json.dumps({"his_words": his_words}))


def ack() -> TextDelta:
    return TextDelta(text="Muting my microphone. [EMOTION:focused]")


@pytest.fixture()
def rig(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        switch = MuteSwitch(store, broadcast=lambda frame, session=None: 1,
                            writer="brain.body")
        cfg = dataclasses.replace(GateConfig(), rest_mode=MODE_OFF, floor_mode=MODE_OFF,
                                  addressing_mode=MODE_ENFORCE)
        stack = GateStack(config=cfg, store=store, clock=ManualClock(T0),
                          wall_clock=lambda: WALL)
        #: A conversation he has opened, as every 501 test starts.
        stack.addressing = addr.step_wake(addr.closed(T0), who="id:Ryan", now=T0).state
        stack.bind(mute_by_voice=functools.partial(
            Brain._voice_mute, types.SimpleNamespace(mute=switch)))
        stack.bind(mute_taken_back=functools.partial(
            Brain._voice_mute_taken_back, types.SimpleNamespace(mute=switch)))
        yield types.SimpleNamespace(store=store, switch=switch, stack=stack)


def registry(rig) -> ToolRegistry:
    module = _mute_tools()
    assert module is not None, "brain.tools.mute: no mute_microphone tool on this tree"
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


def mute_rows(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", order="id asc")
            if r["json"].get("event") == EVENT]


def tool_results(gateway) -> list[dict]:
    """The `tool` messages the model was handed back, parsed."""
    out = []
    for message in gateway.requests[-1].messages:
        if message.get("role") == "tool":
            out.append(json.loads(message["content"].split("\n")[0]))
    return out


def offered(gateway) -> set[str]:
    return {spec["function"]["name"] for spec in (gateway.requests[0].tools or [])}


# =========================================================================
# the brief's six tests
# =========================================================================


async def test_1_his_line_off_the_list_and_the_tool_call_mute_after_the_ack_drains(rig):
    assert addr.mute_request_in(HIS_LINE) is None, "the phrase path cannot read it"
    gateway, run_id = await drive(rig, his(HIS_LINE),
                                  [[call("Mute to yourself")], [ack()]])
    assert TOOL in offered(gateway)
    [result] = tool_results(gateway)
    assert result.get("ok") is True, result
    assert rig.switch.read() is False, "never before the acknowledgement has played"
    assert mute_rows(rig.store) == []

    rig.stack.note_speaker_drained(run_id)
    assert rig.switch.read() is True
    [row] = mute_rows(rig.store)
    assert row["cause"]["run_id"] == run_id
    assert row["cause"]["his_words"] == "Mute to yourself"
    assert row["cause"]["ack"] == "heard" and row["cause"]["ack_end"] == "drained"
    rig.stack.note_speaker_drained(run_id)
    assert len(mute_rows(rig.store)) == 1, "acted on once"


async def test_2_his_words_not_in_his_turn_are_refused_and_nothing_mutes(rig):
    gateway, run_id = await drive(rig, his(HIS_LINE),
                                  [[call("please mute yourself now")], [ack()]])
    [result] = tool_results(gateway)
    assert result.get("ok") is False and result.get("refused") is True, result
    rig.stack.note_speaker_drained(run_id)
    assert rig.switch.read() is False
    assert mute_rows(rig.store) == []


def _pass_turn(store) -> Turn:
    """The inner life's own turn for a quiet pass, built by production."""
    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: WALL)
    trigger = il.Trigger(kind="quiet_pressure", why="working a curiosity",
                         observation="Something you have been turning over: the mute.")
    return il.InnerLife(loop).turn(trigger, research=False)


@pytest.mark.parametrize("kind", ["remark", "undone_act_remark", "presence", "inner_life"])
async def test_3_an_unprompted_run_and_an_inner_life_pass_are_not_offered_it(rig, kind):
    """The list is the prompt's head (decision 70), so the wall is execution:
    the call on such a run is refused and nothing mutes; a read-only run's
    tail names it among what it cannot do."""
    if kind == "remark":
        turn = social_submit.remark_turn()
    elif kind == "undone_act_remark":
        turn = social_submit.remark_turn(directive=social_submit.UNDONE_ACT_DIRECTIVE)
    elif kind == "presence":
        turn = Turn(text="Someone arrived.", trigger="presence", via=None)
    else:
        turn = _pass_turn(rig.store)
    gateway, run_id = await drive(rig, turn, [[call("mute")], [ack()]], gate=False)
    [result] = tool_results(gateway)
    assert result.get("ok") is not True and result.get("error"), result
    rig.stack.note_speaker_drained(run_id)
    assert rig.switch.read() is False
    assert mute_rows(rig.store) == []
    if turn.read_only:
        told = " ".join(str(m.get("content") or "") for m in gateway.requests[0].messages)
        assert TOOL in told, "the read-only line names it"


async def test_4_mute_yourself_still_goes_by_the_phrase_path_with_no_model_call(rig):
    gateway, run_id = await drive(rig, his("Mute yourself."), [[ack()]])
    assert len(gateway.requests) == 1, "one request: the acknowledgement"
    rig.stack.note_speaker_drained(run_id)
    assert rig.switch.read() is True
    [row] = mute_rows(rig.store)
    assert row["cause"]["route"] == "phrase"
    assert row["cause"]["phrase_index"] == 0


async def test_4b_on_the_phrase_turn_the_tool_is_not_offered(rig):
    gateway, run_id = await drive(rig, his("Mute yourself."),
                                  [[call("Mute yourself")], [ack()]])
    [result] = tool_results(gateway)
    assert result.get("ok") is False, result
    rig.stack.note_speaker_drained(run_id)
    [row] = mute_rows(rig.store)
    assert row["cause"]["route"] == "phrase", "the phrase path set it, once"


async def test_5_muting_someone_else_and_no_call_mutes_nothing(rig):
    line = "I should mute myself on the call"
    gateway, run_id = await drive(rig, his(line), [[TextDelta(text="Good idea. [EMOTION:happy]")]])
    assert TOOL in offered(gateway), "offered on his turn; the model did not call it"
    rig.stack.note_speaker_drained(run_id)
    assert rig.switch.read() is False
    assert mute_rows(rig.store) == []


@pytest.mark.parametrize(("line", "script", "route"), [
    ("Mute yourself.", [[ack()]], "phrase"),
    (HIS_LINE, [[call("Mute to yourself")], [ack()]], "tool"),
], ids=["phrase", "tool"])
async def test_6_the_mute_row_names_its_route(rig, line, script, route):
    _gateway, run_id = await drive(rig, his(line), script)
    rig.stack.note_speaker_drained(run_id)
    [row] = mute_rows(rig.store)
    assert row["cause"]["route"] == route


# =========================================================================
# the web turn, and 511's take-back on the tool route
# =========================================================================


async def test_a_web_turn_of_his_is_offered_it(rig):
    gateway, run_id = await drive(rig, his(HIS_LINE, via="web"),
                                  [[call("Mute to yourself")], [ack()]], gate=False)
    [result] = tool_results(gateway)
    assert result.get("ok") is True, result
    rig.stack.note_speaker_drained(run_id)
    assert rig.switch.read() is True


async def test_511_his_words_over_the_ack_take_the_tool_mute_back(rig):
    gateway, run_id = await drive(rig, his(HIS_LINE),
                                  [[call("Mute to yourself")], [ack()]])
    assert tool_results(gateway)[0].get("ok") is True
    #: his barge cuts the acknowledgement, then his words take it back
    assert rig.stack.note_speaker_cut(run_id) is True
    await rig.stack.decide(Turn(text="no wait, don't", trigger="voice", via="voice",
                                speaker="id:Ryan", run_id="r882next0001"))
    rig.stack.note_speaker_drained(run_id)
    assert rig.switch.read() is False
    assert mute_rows(rig.store) == []
    taken = [r["json"] for r in rig.store.query("ledger", order="id asc")
             if r["json"].get("event") == row_keys.BODY_MUTE_TAKEN_BACK_EVENT]
    assert len(taken) == 1 and taken[0]["cause"]["route"] == "tool"
