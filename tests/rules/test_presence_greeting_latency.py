"""TASK 143 ITEM 2: the arrival greeting's 16.5 seconds, and which half was ours.

THE MEASURED CHAIN, 2026-10-05, from the live store (every row read by name,
never `SELECT json`):

    wake arrival:Ryan          06:16:25.268Z
    wake_delivered             06:16:31.249Z   +5.98 s   <- THIS FILE
    turn_admitted              06:16:31.252Z
    body.sfx (the ack tone)    06:16:31.277Z
    turn_request               06:16:31.448Z
    first token                ttft_ms = 12423.794      +12.42 s  <- NOT ours
    tts_trace                  engine first byte 535.7 ms, end 2083.2 ms
    body.speaker played_s=2.688  06:16:47.788Z

**THE FIRST HALF IS A POLL AND IS FIXED HERE.** `PRESENCE_JOB` ran at `TICK_S`,
10 s, shared with three other jobs; the mean wait on a wake was 5 s and the
worst 10, and none of it was work. It has its own `PRESENCE_S` now.

**THE SECOND HALF WAS NOT THE WIRE PRIORITY, AND THAT IS A REFUTATION.** Brief
143 said the 12.4 s was `deliver.py:669`'s `wire_priority=AMBIENT_PRIORITY`.
That line is the INNER VOICE PROPOSER's (`proposer_turn`), and it is the only
`wire_priority=` on any turn in `brain/src` besides the social submitter's.
`presence.turn_for` names none, so the greeting rides `RunEngine.priority`,
which is 0 -- the interactive lane -- on the one engine `app.py` builds. The
live row agrees:

    SELECT json_extract(json,'$.priority') FROM ledger
     WHERE json_extract(json,'$.event')='turn_request'
       AND ts BETWEEN '2026-10-05T06:16:00' AND '2026-10-05T06:17:30';
    -> 0

and the gateway's own row for that call reads `priority 0, prompt_tokens 22882,
cached_tokens 0, ttft 12423.794`, with the three warms that followed it at the
SAME prompt size reading `cached 20800/22400/24000` and `ttft 1853/2370/348 ms`.
So the 12.4 s was a COLD PREFIX -- a full 22,882-token prefill at about 1,840
tok/s -- not a queue. Raising the wire priority would have changed nothing,
because it is already the highest there is.

So what this file pins on that side is a GUARD, not a fix, and it is named as
one: the greeting stays in the interactive lane AND its admission priority stays
at 30, below `voice`. Both halves of that pair matter, and the brief asked for
the pair: `turn/states.py`'s table carries the reasoning for the 30 ("a wake is
the robot noticing someone, and it never outranks a person speaking"), which is
Ryan's own "voice wins over perception".
"""

from __future__ import annotations

import inspect
import types

from brain.gateway import AMBIENT_PRIORITY
from brain.mind_loop import loop as loop_mod
from brain.mind_loop import presence
from brain.turn import states
from brain.turn.engine import RunEngine

# ------------------------------------------------- the poll: the job's period


def _spec(name: str):
    found = [s for s in loop_mod.JOB_SPECS if s.name == name]
    assert len(found) == 1, f"{name} is not registered exactly once"
    return found[0]


def test_THE_PRESENCE_JOB_HAS_ITS_OWN_PERIOD_and_the_other_three_keep_TICK_S():
    """The 6.0 s of the 06:16 greeting, and the three jobs it must not move.

    `TICK_S` was shared by FOUR jobs, so retuning it to buy a greeting's latency
    would have changed the route resolver, the appraiser and the residents sweep
    -- two of which make a model call per tick. The presence job is the only one
    whose period is a DELIVERY LATENCY on something Ryan is waiting for, so it is
    the only one that moves.
    """
    assert _spec(loop_mod.PRESENCE_JOB).every_s == loop_mod.PRESENCE_S
    assert loop_mod.PRESENCE_S == 1, "the greeting's delivery latency moved"
    assert loop_mod.PRESENCE_S != loop_mod.TICK_S

    #: THE THREE THAT KEEP IT, by name, so a later edit to `TICK_S` cannot quietly
    #: take the presence job with it again.
    for name in (loop_mod.ROUTE_JOB, loop_mod.APPRAISE_JOB, loop_mod.RESIDENTS_JOB):
        assert _spec(name).every_s == loop_mod.TICK_S, name
    assert loop_mod.TICK_S == 10, "TICK_S was retuned; the three jobs above own it"

    #: And `TICK_S` is now read by exactly those three specs. Asserted over the
    #: spec table rather than by grepping the file, because the table is what the
    #: scheduler is given.
    on_tick = {s.name for s in loop_mod.JOB_SPECS if s.every_s == loop_mod.TICK_S}
    assert on_tick == {loop_mod.ROUTE_JOB, loop_mod.APPRAISE_JOB,
                       loop_mod.RESIDENTS_JOB}


def test_THE_PERIOD_IS_THE_WORST_CASE_WAIT_ON_A_WAKE():
    """What the number MEANS, so a later edit says what it costs in behaviour.

    A wake lands at a uniformly random point in the period, so the worst wait is
    the period and the mean is half of it. At 10 s that was 10 s worst and 5 s
    mean, and the 06:16 greeting measured 5.98 s -- inside that band, which is
    what says the gap was the poll and not work.
    """
    period = float(_spec(loop_mod.PRESENCE_JOB).every_s)
    assert period <= 1.0, "a greeting waits longer than a second to be delivered"
    assert period / 2.0 <= 0.5
    #: The measured gap under the OLD period, for the record and as the control:
    #: it sits inside [0, TICK_S] and outside [0, PRESENCE_S], which is the whole
    #: argument for the change.
    measured_s = 5.981
    assert measured_s <= loop_mod.TICK_S
    assert measured_s > period


def test_THE_PERIOD_BUYS_LATENCY_AND_NOT_WORK():
    """The cost, stated: a tick of this job is two store reads and nothing else.

    It is why a 1 s period is affordable where it would not be on the three jobs
    that keep `TICK_S` -- those make Tier A and Tier B calls. Asserted on the
    handler's source for the one property a reader cannot see from the spec: no
    model call anywhere in the tick, and the two reads are off the event loop.
    """
    body = inspect.getsource(loop_mod.MindLoop.tick_presence)
    for engine_call in ("complete(", "complete_json(", "stream(", "gateway"):
        assert engine_call not in body, f"the presence tick reaches {engine_call}"
    #: Both reads go through `asyncio.to_thread`, so a 1 s cadence cannot stall
    #: the loop even when sqlite is slow.
    assert body.count("asyncio.to_thread") >= 2
    assert "presence.cursor" in body and "presence.read_undelivered" in body
    #: A quiet tick writes NO ledger row, which is what keeps 86,400 ticks a day
    #: from becoming 86,400 rows: the job is registered quiet.
    assert _spec(loop_mod.PRESENCE_JOB).quiet is True


# --------------------------------- the two priorities: the guard, not the fix


def test_THE_ARRIVAL_WAKE_RIDES_THE_INTERACTIVE_WIRE_LANE_not_the_ambient_one():
    """**A GUARD ON BEHAVIOUR THAT IS ALREADY RIGHT, and named as one.**

    Brief 143 attributed the greeting's 12.4 s ttft to this and the attribution
    does not reproduce: `presence.turn_for` names no `wire_priority`, so
    `RunEngine._wire_priority` returns the engine's own default, and the live
    `turn_request` row for the 06:16 greeting carries `priority 0`. There was
    nothing to raise.

    What there IS to protect is the reverse: a later edit giving presence turns
    `wire_priority=AMBIENT_PRIORITY`, as the inner voice's proposer correctly
    does, would put the robot's greeting behind every warm and every `mind.*`
    faculty on an engine running `--scheduling-policy priority`, which serves
    LOWER FIRST. That is the change this test exists to red.

    Driven through the production method with the production turn.
    """
    #: THE WAKE IS PARSED BY THE CONSUMER'S OWN PARSER from the row perception
    #: writes, not hand-built as a `Wake`: `presence.parse` is what supplies the
    #: text and the directive (the brain owns the words, the row owns the kind),
    #: and this is `tests/rules/test_mind_presence_wakes.py`'s own fixture shape
    #: -- the first `arrival:<name>` row ever written in this box's store.
    wake = presence.parse(
        {"event": "wake", "delivered": False, "kind": "arrival:Ryan",
         "identity": "Ryan", "away_s": 3600},
        row_id=1, ts=1_791_000_000.0)
    assert wake is not None and wake.speaks, "the arrival wake no longer speaks"
    turn = presence.turn_for(wake, session_id="reachy")
    assert turn.trigger == presence.TRIGGER
    assert getattr(turn, "wire_priority", None) is None, (
        "the arrival wake names a wire priority; it rode the engine's default")

    #: `_wire_priority` reads only `self.priority` and `run.turn`, so the
    #: production method is driven with the production turn and the engine's own
    #: default rather than re-derived here.
    engine_default = inspect.signature(RunEngine.__init__).parameters["priority"]
    assert engine_default.default == 0, "the engine's default lane moved"
    seen = RunEngine._wire_priority(
        types.SimpleNamespace(priority=engine_default.default),
        types.SimpleNamespace(turn=turn))
    assert seen == 0, "the arrival greeting left the interactive lane"
    assert seen < AMBIENT_PRIORITY, "vLLM serves lower-first; 0 is the top lane"

    #: THE WEAKER HALF, asserted on the source and named as such (this tree
    #: drives no `Brain.start()`): the one engine the app builds passes no
    #: `priority=`, which is what makes the default above the live value.
    from brain.app import Brain

    start = inspect.getsource(Brain.start)
    head = start.index("self.engine = RunEngine(")
    assert "priority=" not in start[head:head + 4000], (
        "app.py now names a wire priority on the engine Ryan's turns ride")


def test_THE_ADMISSION_PRIORITY_STAYS_AT_30_BELOW_VOICE():
    """**LEAVE IT AT 30.** Raising it would break the invariant the table states.

    `turn/states.py`'s `PRIORITY` carries the reasoning in the file: "a wake is
    the robot noticing someone, and it never outranks a person speaking". It is
    also Ryan's own ruling that voice wins over perception, so a greeting that
    pre-empted his turn would be the fix for 6 s of latency paid for with the one
    thing he has asked never to lose.

    The pair is pinned together on purpose: the WIRE priority may be the top lane
    while the ADMISSION priority is below voice, because they are different
    queues -- the engine's and the brain's -- and confusing them is what the
    brief's refuted cause did.
    """
    assert states.PRIORITY["presence"] == 30
    assert states.priority_of(presence.TRIGGER) == 30
    assert states.PRIORITY["presence"] < states.PRIORITY["voice"] == 100
    assert states.PRIORITY["presence"] < states.PRIORITY["web"]
    #: Above the proactive and ritual slots, which is the other half of the
    #: table's sentence: a wake outranks the robot's own initiations.
    assert states.PRIORITY["presence"] > states.PRIORITY["proactive"]
    #: And `BUSY` is what a collision below 100 gets, so a wake that arrives while
    #: he is mid-turn is DROPPED and re-offered on the next spin -- which is why
    #: the period above is the lever and the priority is not.
    assert states.Admission.BUSY.value == "busy"
