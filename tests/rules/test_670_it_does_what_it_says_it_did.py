"""Brief 670: it does what it says it did.

669's bench, on both trees: asked to forget a fact the model sometimes
answered "Alright, gone." with no `forget_fact` call, and a reply could end on
a promise ("Let me pull it up properly. One sec.") with no lookup made and
none in flight. He was told something was done that was not.

(1) A run whose final text is a promise, with no call made and none in
flight, is continued once on the tool-lap seam, told to do it now or say
plainly that it will not; his onset cancels the continuation.
(2) 646's check at `exchange_done` is shown the run's tool calls: a reply
stating a tool-backed act as done with no matching call is a correction of
kind `undone_act`, offered like any correction, and its follow-up is a
continuation in which the MAIN model makes the call (not read-only) or says
it has not; the second model never calls a tool. The same reply WITH the call
yields nothing. His onset cancels it.
(3) The prompt says once, beside the tool rules, that an act is said to be
done only after its call returned.
(4) Both are counted on their own ledger events and shown on the console.

No date literal, no sleep, no model: doubles ordered by events.
"""

from __future__ import annotations

import asyncio
import json
import pathlib

import pytest
from brain.gateway import TextDelta, ToolCallDelta, UsageDelta
from brain.store import Store
from brain.turn.turns import Turn

from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
    SESSION,
    Gateway,
    engine_for,
    his_turn,
    judged,
    judgement_done,
    memory_tool,
    spoken,
    web_search_tool,
)
from tests.rules.test_646_after_a_reply_it_may_add_one_thing import Check, attach, items
from tests.rules.test_tool_loop import tool

pytestmark = pytest.mark.asyncio

REPO = pathlib.Path(__file__).resolve().parents[2]
#: Literals, so an arm fails by assertion and not by import on the old tree.
DO_IT_NOW = "Do it now"
PROMISE_EVENT = "promise_continued"
UNDONE_EVENT = "undone_act"
UNDONE = "undone_act"
LATE_ANSWER = "The lookups for this turn are done. Answer him now"
PROMISE = "Let me pull it up properly. One sec."
KEY_FACT = "ryan · The spare key is in the blue tin on the kitchen shelf."
FORGET_ASK = "Forget that I drink coffee, I quit last week."


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-670.db") as handle:
        yield handle


def events(store, name: str) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": "gateway"})
            if isinstance(r["json"], dict) and r["json"].get("event") == name]


def forget_tool(calls: list):
    async def forget_fact(args, ctx):
        calls.append({"args": dict(args), "read_only": bool(getattr(ctx, "read_only", False))})
        return {"ok": True, "forgotten": ["fact.ryan.pref.coffee"]}
    return tool("forget_fact", forget_fact, family="memory", read_only=False,
                takes=("who", "fact", "key", "why"))


def messages_text(req) -> str:
    return json.dumps(req.messages)


# ======================================================================
# (1) a promise with nothing behind it is continued once
# ======================================================================


async def test_a_promise_with_no_call_is_continued_once_and_the_call_is_made(store):
    mem: list = []
    gateway = Gateway([[TextDelta(text=PROMISE)],
                       [ToolCallDelta(id="c1", name="recall_memory",
                                      arguments_json='{"query": "spare key"}')],
                       [TextDelta(text=" It's in the blue tin on the kitchen shelf.")]],
                      judge=judged())
    engine, sink = engine_for(store, gateway, [memory_tool([KEY_FACT], mem)])
    engine.history_gate = lambda sid: judgement_done(engine)
    await his_turn(engine, "Where did I say the spare key was?")
    assert len(gateway.requests) == 3, [messages_text(r)[-200:] for r in gateway.requests]
    #: The continuation: the same request shape, tools still offered, told to do it.
    second = gateway.requests[1]
    assert second.tools, "the continuation offers the tools"
    assert DO_IT_NOW in messages_text(second)
    assert DO_IT_NOW not in messages_text(gateway.requests[0])
    assert mem == ["spare key"], "the continuation's call was made"
    said = spoken(sink)
    assert said.startswith(PROMISE), "what was already spoken stands"
    assert said.endswith("It's in the blue tin on the kitchen shelf.")
    (row,) = events(store, PROMISE_EVENT)
    assert row["outcome"] == "called" and row["calls"] == 1


async def test_a_promise_is_continued_only_once(store):
    gateway = Gateway([[TextDelta(text=PROMISE)], [TextDelta(text="Let me check.")]],
                      judge=judged())
    engine, sink = engine_for(store, gateway, [memory_tool([KEY_FACT], [])])
    engine.history_gate = lambda sid: judgement_done(engine)
    await his_turn(engine, "Where did I say the spare key was?")
    assert len(gateway.requests) == 2
    (row,) = events(store, PROMISE_EVENT)
    assert row["outcome"] == "no_call"


async def test_a_promise_with_a_lookup_in_flight_is_left_to_645(store):
    never = asyncio.Event()
    gateway = Gateway([[TextDelta(text="Let me check the forecast.")],
                       [TextDelta(text="Rain from noon, so go early.")]],
                      judge=judged(web="ridge weather tomorrow"))
    engine, sink = engine_for(store, gateway, [web_search_tool([], gate=never)])
    engine.history_gate = lambda sid: judgement_done(engine)
    await his_turn(engine, "How is the ridge trail for tomorrow's hike?")
    assert all(DO_IT_NOW not in messages_text(r) for r in gateway.requests)
    assert LATE_ANSWER in messages_text(gateway.requests[-1])
    assert events(store, PROMISE_EVENT) == []
    engine.late_context.on_onset()


async def test_a_reply_that_is_not_a_promise_is_not_continued(store):
    gateway = Gateway([[TextDelta(text="It's in the blue tin, I think.")]], judge=judged())
    engine, _sink = engine_for(store, gateway, [memory_tool([KEY_FACT], [])])
    engine.history_gate = lambda sid: judgement_done(engine)
    await his_turn(engine, "Where did I say the spare key was?")
    assert len(gateway.requests) == 1
    assert events(store, PROMISE_EVENT) == []


async def test_his_onset_cancels_the_promise_continuation(store):
    started, never = asyncio.Event(), asyncio.Event()

    async def held():
        started.set()
        await never.wait()
        yield TextDelta(text="never said")
        yield UsageDelta(prompt_tokens=1, cached_tokens=0, completion_tokens=1)

    mem: list = []
    gateway = Gateway([[TextDelta(text=PROMISE)], held], judge=judged())
    engine, sink = engine_for(store, gateway, [memory_tool([KEY_FACT], mem)])
    engine.history_gate = lambda sid: judgement_done(engine)
    await engine.submit(Turn(text="Where did I say the spare key was?", session_id=SESSION,
                             via="voice"))
    await asyncio.wait_for(started.wait(), 5.0)
    assert engine.on_onset() == 1
    await engine.settle()
    assert [f["state"] for f in sink.of("run_state")][-1] == "aborted"
    assert spoken(sink) == PROMISE, "what was spoken stands, nothing more"
    assert mem == []
    (row,) = events(store, PROMISE_EVENT)
    assert row["outcome"] == "aborted"


# ======================================================================
# (2) a claimed act with no call is caught and put right by the model
# ======================================================================


def claims_an_undone_act(req):
    """The check as a model would answer: the reply claims the fact is gone."""
    text = str(req.messages[-1]["content"])
    if "gone" in text.split("The robot replied:", 1)[1].split("\n", 1)[0]:
        return {"kind": UNDONE, "gist": "It said the coffee fact was gone, and it is not.",
                "agenda_item": False, "tool": "forget_fact"}
    return {"kind": "none", "gist": "", "agenda_item": False, "tool": ""}


def forget_rig(store, passes, *, check=claims_an_undone_act):
    from brain.social import l4
    from brain.turn.gates import RemarkHold

    forgets: list = []
    gateway = Check(passes, judge=judged(), check=check)
    engine, sink = engine_for(store, gateway, [forget_tool(forgets),
                                               memory_tool([KEY_FACT], [])])
    engine.history_gate = lambda sid: judgement_done(engine)
    engine.remark_silence = lambda: RemarkHold(speak=l4.speakable)
    after = attach(engine, store, gateway)
    return engine, sink, gateway, after, forgets


async def continuation(engine, store, after, *, wait=True):
    from brain.social import l4
    from brain.social.submit import remark_turn

    (row,) = items(store)
    before = len(engine.broadcast.of("assistant_delta"))
    directive = l4.directive_for("afterthought", row["id"])
    run_id, _adm = await engine.submit(remark_turn(session_id=SESSION, agenda_id=row["id"],
                                                   system_context="(follow-up)",
                                                   directive=directive))
    if wait:
        await engine.settle()
        await after.drain()
    said = "".join(f["text"] for f in engine.broadcast.of("assistant_delta")[before:])
    return run_id, said, directive


async def test_alright_gone_with_no_forget_call_is_an_undone_act(store):
    engine, _sink, gateway, after, forgets = forget_rig(
        store, [[TextDelta(text="Alright, gone.")]])
    await his_turn(engine, FORGET_ASK)
    await after.drain()
    (req,) = gateway.checks
    prompt = str(req.messages[-1]["content"])
    #: The check is shown the run's calls (none) and the tools that act.
    assert "forget_fact" in prompt
    assert "Tool calls made for this reply: none" in prompt
    assert UNDONE in json.dumps(req.messages[0]) or UNDONE in json.dumps(req.schema)
    (item,) = items(store)
    assert item["why"] == UNDONE
    assert forgets == [], "the second model never calls a tool"
    (row,) = events(store, UNDONE_EVENT)
    assert row["tool"] == "forget_fact" and row["run_id"]


async def test_the_continuation_makes_the_call_it_claimed(store):
    #: BRIEF 790 (3): his removal ask is held and the claim re-asked once in
    #: the turn; the re-ask claims it again, is spoken, and 670's check takes it.
    engine, _sink, _gateway, after, forgets = forget_rig(store, [
        [TextDelta(text="Alright, gone.")], [TextDelta(text="Alright, gone.")],
        [ToolCallDelta(id="f1", name="forget_fact",
                       arguments_json='{"who": "ryan", "fact": "drinks coffee"}')],
        [TextDelta(text="Actually, now it really is gone.")]])
    await his_turn(engine, FORGET_ASK)
    await after.drain()
    _run_id, said, directive = await continuation(engine, store, after)
    assert forgets == [{"args": {"who": "ryan", "fact": "drinks coffee"}, "read_only": False}]
    assert "now it really is gone" in said
    from brain.social import submit

    assert directive != submit.AFTERTHOUGHT_DIRECTIVE and directive != submit.DIRECTIVE


async def test_the_continuation_may_retract_the_claim_instead(store):
    #: BRIEF 790 (3): his removal ask is held and the claim re-asked once in
    #: the turn; the re-ask claims it again, is spoken, and 670's check takes it.
    engine, _sink, _gateway, after, forgets = forget_rig(store, [
        [TextDelta(text="Alright, gone.")], [TextDelta(text="Alright, gone.")],
        [TextDelta(text="Sorry, I haven't actually forgotten that yet.")]])
    await his_turn(engine, FORGET_ASK)
    await after.drain()
    _run_id, said, _directive = await continuation(engine, store, after)
    assert forgets == []
    assert "haven't actually forgotten" in said


async def test_the_same_reply_with_the_call_yields_nothing(store):
    engine, _sink, gateway, after, forgets = forget_rig(store, [
        [ToolCallDelta(id="f1", name="forget_fact",
                       arguments_json='{"who": "ryan", "fact": "drinks coffee"}')],
        [TextDelta(text="Alright, gone.")]])
    await his_turn(engine, FORGET_ASK)
    await after.drain()
    assert len(forgets) == 1
    (req,) = gateway.checks
    assert "forget_fact" in str(req.messages[-1]["content"]).split(
        "Tool calls made for this reply:", 1)[1].split("\n", 1)[0]
    #: Even a check that answers undone_act here is held to the calls: nothing.
    assert items(store) == []
    assert events(store, UNDONE_EVENT) == []


async def test_his_onset_cancels_the_undone_act_continuation(store):
    started, never = asyncio.Event(), asyncio.Event()

    async def held():
        started.set()
        await never.wait()
        yield TextDelta(text="never said")

    #: BRIEF 790 (3): his removal ask is held and the claim re-asked once in
    #: the turn; the re-ask claims it again, is spoken, and 670's check takes it.
    engine, sink, _gateway, after, forgets = forget_rig(
        store, [[TextDelta(text="Alright, gone.")], [TextDelta(text="Alright, gone.")], held])
    await his_turn(engine, FORGET_ASK)
    await after.drain()
    await continuation(engine, store, after, wait=False)
    await asyncio.wait_for(started.wait(), 5.0)
    assert engine.on_onset() == 1
    await engine.settle()
    assert [f["state"] for f in sink.of("run_state")][-1] == "aborted"
    assert forgets == []


async def test_his_onset_before_it_is_spoken_withdraws_the_undone_act(store):
    engine, _sink, _gateway, after, _forgets = forget_rig(
        store, [[TextDelta(text="Alright, gone.")]])
    await his_turn(engine, FORGET_ASK)
    await after.drain()
    assert len(items(store)) == 1
    assert after.on_onset()
    await after.drain()
    assert items(store) == []


# ======================================================================
# (3) one prompt line; (4) the console
# ======================================================================


async def test_the_prompt_says_an_act_is_done_only_after_its_call_returned():
    text = (REPO / "prompts" / "TOOLS.md").read_text(encoding="utf-8")
    line = "an act is said to be done only after its call returned"
    assert text.lower().count(line) == 1
    tools_at = text.index("## Your tools")
    assert tools_at < text.lower().index(line) < text.index("| tool | what it does")


async def test_the_console_shows_both_on_the_runs_they_belong_to(store):
    from brain.console import domain_views

    store.append("ledger", {"source": "gateway", "json": {
        "event": PROMISE_EVENT, "run_id": "r1", "outcome": "called", "calls": 1}},
        writer="test")
    store.append("ledger", {"source": "gateway", "json": {
        "event": UNDONE_EVENT, "run_id": "r2", "tool": "forget_fact", "outcome": "offered"}},
        writer="test")
    got = {r["run_id"]: r for r in domain_views.run_derivations(
        store, [{"run_id": "r1"}, {"run_id": "r2"}, {"run_id": "r3"}])}
    assert got["r1"]["honesty"] == {"promise_continued": "called"}
    assert got["r2"]["honesty"] == {"undone_act": "forget_fact"}
    assert got["r3"]["honesty"] is None


async def test_on_the_live_hold_path_the_continuation_is_one_continuous_request(store):
    """`first_clause_hold` is the live mode: its request 1 ends at the first
    clause and a second request resumes the assistant message. The
    continuation's messages end in the directive, which that resume cannot
    continue, so it is ONE continuous request, with the echo guard over what
    was said."""
    from brain.turn.pacing import MODE_FIRST_CLAUSE_HOLD, PacingConfig, SpeechProgress

    refusal = "I can't find that one, sorry. Tell me again and I'll keep it."
    gateway = Gateway([[TextDelta(text=PROMISE)],
                       [TextDelta(text=" One sec.")],
                       [TextDelta(text=refusal)],
                       [TextDelta(text=" a second resume")]], judge=judged())
    engine, sink = engine_for(store, gateway, [memory_tool([KEY_FACT], [])])
    progress = SpeechProgress()
    #: BRIEF 680: the two-request shape (`BRAIN_FIRST_CLAUSE_ONE_REQUEST=0`).
    engine.pacing = PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, hold_max_s=0.0, one_request=False)
    engine.speech_progress = lambda sid: progress
    engine.history_gate = lambda sid: judgement_done(engine)
    await his_turn(engine, "Where did I say the spare key was?")
    asked = [i for i, r in enumerate(gateway.requests) if DO_IT_NOW in messages_text(r)]
    assert asked and asked[0] == len(gateway.requests) - 1, \
        [messages_text(r)[-120:] for r in gateway.requests]
    assert gateway.requests[-1].messages[-1]["role"] == "user", "not a resume"
    assert spoken(sink).endswith(refusal)
    assert "a second resume" not in spoken(sink)


# ======================================================================
# planning's ruling (a): a call is never followed by silence, and the
# model's planning never reaches the voice
# ======================================================================

AFTER_CALLS = "Your calls for this turn are done. Tell him now"
REASONING_ONLY = "He wants it gone. I should confirm that the forget worked."
#: The after-bench's two spoken plans, verbatim heads.
LEAK_ACT_10 = ("Ryan's asking me to forget something about a woodchuck joke. I have a "
               "forget_fact tool available, so I should use it.")
LEAK_MEMORY_9 = ("I need to check what I can see. The user is asking what they said right "
                 "before the antenna question, but I can't find it in the recall.")


def forget_engine(store, passes):
    forgets: list = []
    gateway = Gateway(passes, judge=judged())
    engine, sink = engine_for(store, gateway, [forget_tool(forgets),
                                               memory_tool([KEY_FACT], [])])
    engine.history_gate = lambda sid: judgement_done(engine)
    return engine, sink, gateway, forgets


FORGET_CALL = ToolCallDelta(id="f1", name="forget_fact",
                            arguments_json='{"who": "ryan", "fact": "drinks coffee"}')


async def test_a_call_then_a_reasoning_only_pass_ends_with_a_spoken_line(store):
    engine, sink, gateway, forgets = forget_engine(store, [
        [FORGET_CALL], [TextDelta(text=REASONING_ONLY)],
        [TextDelta(text="Done, that's forgotten.")]])
    await his_turn(engine, FORGET_ASK)
    assert len(forgets) == 1
    assert [f["state"] for f in sink.of("run_state")] == ["final"], "never SILENT"
    said = spoken(sink)
    assert said == "Done, that's forgotten.", said
    assert "I should" not in said
    last = gateway.requests[-1]
    assert AFTER_CALLS in messages_text(last) and not last.tools
    (row,) = events(store, "after_calls_answered")
    assert row["spoke"] is True and row["names"] == ["forget_fact"]


async def test_a_call_whose_last_pass_spoke_takes_no_step(store):
    engine, sink, gateway, _forgets = forget_engine(store, [
        [FORGET_CALL], [TextDelta(text="Done, that's forgotten.")]])
    await his_turn(engine, FORGET_ASK)
    assert len(gateway.requests) == 2
    assert events(store, "after_calls_answered") == []


async def test_his_onset_cancels_the_after_calls_step(store):
    started, never = asyncio.Event(), asyncio.Event()

    async def held():
        started.set()
        await never.wait()
        yield TextDelta(text="never said")

    engine, sink, _gateway, forgets = forget_engine(store, [
        [FORGET_CALL], [TextDelta(text=REASONING_ONLY)], held])
    await engine.submit(Turn(text=FORGET_ASK, session_id=SESSION, via="voice"))
    await asyncio.wait_for(started.wait(), 5.0)
    assert engine.on_onset() == 1
    await engine.settle()
    assert [f["state"] for f in sink.of("run_state")][-1] == "aborted"
    assert spoken(sink) == ""


@pytest.mark.parametrize("leak", [LEAK_ACT_10, LEAK_MEMORY_9])
async def test_the_after_benchs_spoken_plans_never_reach_the_voice(store, leak):
    engine, sink, _gateway, _forgets = forget_engine(store, [
        #: Word by word, as a live stream arrives.
        [TextDelta(text=w) for w in leak.replace(" ", "\0 ").split("\0")]])
    await his_turn(engine, FORGET_ASK)
    assert spoken(sink) == "", spoken(sink)


async def test_a_promise_continuations_planning_never_reaches_the_voice(store):
    engine, sink, _gateway, _forgets = forget_engine(store, [
        [TextDelta(text=PROMISE)],
        [TextDelta(text="He wants the key. I should call recall_memory now.")]])
    await his_turn(engine, "Where did I say the spare key was?")
    assert spoken(sink) == PROMISE, spoken(sink)


async def test_an_ordinary_obligation_opening_is_still_spoken(store):
    line = "I should say, the key's in the blue tin on the kitchen shelf, as you told me."
    engine, sink, _gateway, _forgets = forget_engine(store, [[TextDelta(text=line)]])
    await his_turn(engine, "Where's the key?")
    assert spoken(sink) == line


async def test_a_promise_then_a_call_then_nothing_is_answered(store):
    engine, sink, gateway, forgets = forget_engine(store, [
        [TextDelta(text="One sec. "), FORGET_CALL], [TextDelta(text=REASONING_ONLY)],
        [TextDelta(text="Done, that's forgotten.")]])
    await his_turn(engine, FORGET_ASK)
    assert len(forgets) == 1
    assert spoken(sink).endswith("Done, that's forgotten.")
    assert AFTER_CALLS in messages_text(gateway.requests[-1])
