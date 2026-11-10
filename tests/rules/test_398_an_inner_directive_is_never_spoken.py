"""BRIEF 398: an inner directive is never spoken.

THE DEFECT. At 01:26:40Z on 2026-11-08 (turn 19566) the robot said aloud
"Ryan's back at the desk and I'm not meant to greet...": the inner life's
arrival directive of turn 19564 ("Greeting them is not this thought's to do")
read back as speech. Two halves, each driven here through the real
`RunEngine` and the production turn builders, never a hand-typed directive:

  (1) a directive is not a line of the conversation: the presence wake and the
      inner life's observation reach the model in the SYSTEM position, never on
      the user line, and a presence row renders no history line at all;
  (2) the deliverer refuses a directive read back (381's 3/3 lexical vote),
      writes `speech.refused_directive`, retries once with the directive
      removed, else says nothing; (3) `/health.voice` counts both.

THE WIRE IS THE SPEAKER. `assistant_delta` frames are what the Pi speaks
(contract 4.3), so "never spoken" is asserted on the frames, at every point in
the stream, and not on the record.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest
from brain.context import history as history_mod
from brain.gateway import TextDelta
from brain.mind_loop import inner_life as il
from brain.mind_loop import presence as presence_mod
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.social import l4
from brain.store import Store
from brain.turn import RunEngine, states
from brain.turn.gates import RemarkHold, SilenceHold

_async = pytest.mark.asyncio

SESSION = "reachy"
NOW = 1_800_000_000.0

#: The incident's reply, in the robot's own words as CURRENT records them.
READ_BACK = "Ryan's back at the desk and I'm not meant to greet him."
#: A reply that merely greets him -- what the arrival is for.
GREETING = "Hey Ryan, good to see you back at the desk."
THOUGHT = "THOUGHT: he is back, and the room feels settled."
#: Turn 19564's directive, as CURRENT quotes it; held equal to the production
#: constant inside an arm, so a pre-398 tree fails that arm and not the import.
INCIDENT_DIRECTIVE = "Greeting them is not this thought's to do."


class _Sink:
    def __init__(self) -> None:
        self.frames: list[dict[str, Any]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append({"session_id": session_id, **dict(frame)})

    def spoken(self, session_id: str = SESSION) -> str:
        return "".join(f["text"] for f in self.frames
                       if f.get("type") == "assistant_delta"
                       and f.get("session_id") == session_id)

    def deltas(self, session_id: str = SESSION) -> int:
        return sum(1 for f in self.frames if f.get("type") == "assistant_delta"
                   and f.get("session_id") == session_id)


class _Gateway:
    """One script per request, every request kept, the speaker watched.

    `seen[i]` is how many `assistant_delta` frames had reached the sink just
    before the i-th yielded item, and once more as each stream closed: a
    non-zero count while a stream is open is "spoken before it was read".
    """

    def __init__(self, scripts, sink: _Sink) -> None:
        self.scripts = [list(s) for s in scripts]
        self.sink = sink
        self.requests: list[Any] = []
        self.seen: list[list[int]] = []

    def stream_turn(self, request):
        script = self.scripts[min(len(self.requests), len(self.scripts) - 1)]
        self.requests.append(request)
        self.seen.append([])
        return self._run(script, self.seen[-1])

    async def _run(self, script, seen):
        for text in script:
            seen.append(self.sink.deltas())
            yield TextDelta(text=text)
        seen.append(self.sink.deltas())

    async def aclose(self) -> None:
        pass


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


@pytest.fixture()
def counts():
    """The process counters, zeroed. `None` on a tree without them, so an arm
    run against the pre-398 code fails on its behaviour and not in setup."""
    try:
        from brain.turn.directive_echo import COUNTS
    except ImportError:
        yield None
        return
    COUNTS.reset()
    yield COUNTS
    COUNTS.reset()


def _engine(store, gateway, sink) -> RunEngine:
    """The real engine, wired as `app.py` wires it (the 219 remark harness)."""
    return RunEngine(store=store, gateway=gateway, broadcast=sink,
                     silence=SilenceHold,
                     remark_silence=lambda: RemarkHold(speak=l4.speakable),
                     merge_window_s=0.0)


def _role(message: Any, role: str) -> str:
    out = []
    for m in message:
        get = m.get if isinstance(m, dict) else (lambda k, _m=m: getattr(_m, k, None))
        if get("role") == role:
            out.append(str(get("content") or ""))
    return "\n".join(out)


def _arrival_wake() -> presence_mod.Wake:
    """The arrival wake as PRODUCTION parses it from perception's row."""
    wake = presence_mod.parse({"event": "wake", "kind": "arrival:Ryan"},
                              row_id=7, ts=NOW)
    assert wake is not None and wake.text and wake.directive, wake
    return wake


def _arrival_pass_turn(store):
    """The inner life's arrival pass, built by `InnerLife.turn` from the
    trigger `choose_trigger` makes: the directive of turn 19564, verbatim."""
    readings = il.take_readings(store, NOW)
    trigger = il.choose_trigger(readings, {"armed": {il.TRIGGER_ARRIVAL: "arrival:Ryan"}},
                                now=NOW)
    assert trigger is not None and trigger.kind == il.TRIGGER_ARRIVAL, trigger
    assert "Greeting them is not this thought's to do" in trigger.observation
    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: NOW)
    return il.InnerLife(loop).turn(trigger)


def _history_text(store, session_id: str = SESSION) -> str:
    region = history_mod.SessionHistory(session_id, block=1568)
    history_mod.HistorySource(store).refresh(region)
    return region.lines_text()


def _refusals(store) -> list[dict]:
    rows = store.query("ledger", where={"source": "gateway"}, order="id")
    return [r["json"] for r in rows
            if isinstance(r.get("json"), dict)
            and r["json"].get("event") == "speech.refused_directive"]


async def _drive(engine, turn) -> str:
    run_id, _admission = await engine.submit(turn)
    await engine.settle()
    return run_id


def _assistant_text(store, run_id: str) -> str:
    rows = store.query("turns", where={"run_id": run_id, "role": "assistant"},
                       order="id desc", limit=1)
    return str((rows[0] if rows else {}).get("text") or "")


# ======================================================== (1) the position


@_async
async def test_a_presence_directive_is_absent_from_the_history_and_in_the_instruction_position(
        store, counts):
    """FAILS ON THE PRE-398 CODE TWICE: the wake text rode the USER line of its
    own request, and the presence row rendered a history line, 383's "(my own
    note, not speech: ...)" -- a line of the conversation the model may answer
    or quote."""
    sink = _Sink()
    gateway = _Gateway([[GREETING]], sink)
    engine = _engine(store, gateway, sink)
    wake = _arrival_wake()

    await _drive(engine, presence_mod.turn_for(wake, session_id=SESSION))

    messages = gateway.requests[0].messages
    system, user = _role(messages, "system"), _role(messages, "user")
    assert wake.text in system, "the wake is not in the instruction position"
    assert wake.directive in system
    assert wake.text not in user, "the wake rode the user line of its request"
    assert "just arrived" not in user

    history = _history_text(store)
    assert "just arrived" not in history, history
    assert "my own note" not in history, history
    assert GREETING in history, "the reply the wake led to is still remembered"


@_async
async def test_the_inner_lifes_arrival_directive_is_instruction_not_a_user_line(store, counts):
    """The directive of turn 19564 itself. FAILS ON THE PRE-398 CODE: the
    pass's observation was the USER line of the pass's request."""
    sink = _Sink()
    gateway = _Gateway([[THOUGHT]], sink)
    engine = _engine(store, gateway, sink)
    turn = _arrival_pass_turn(store)

    await _drive(engine, turn)

    messages = gateway.requests[0].messages
    assert "Greeting them is not this thought's to do" in _role(messages, "system")
    assert "Greeting them" not in _role(messages, "user")
    assert states.INNER_LIFE_TRIGGER == il.SOURCE == turn.trigger
    assert il.ARRIVAL_DIRECTIVE == INCIDENT_DIRECTIVE
    assert turn.directives == (INCIDENT_DIRECTIVE,)


@_async
async def test_a_persons_turn_keeps_his_words_on_the_user_line(store, counts):
    """The control: only the brain's own notes move. His words do not."""
    from brain.turn import Turn

    sink = _Sink()
    gateway = _Gateway([["Sure."]], sink)
    engine = _engine(store, gateway, sink)

    await _drive(engine, Turn(text="what time is it", session_id=SESSION,
                              system_context="be brief"))

    messages = gateway.requests[0].messages
    assert "what time is it" in _role(messages, "user")
    assert "what time is it" not in _role(messages, "system")


# ============================================================ (2) the vote


@_async
async def test_a_reply_quoting_not_meant_to_greet_is_refused_and_the_retry_is_spoken(
        store, counts):
    """THE INCIDENT, across the two sessions it crossed. The arrival pass runs
    on `reachy-iv` carrying "Greeting them is not this thought's to do"; the
    presence turn on `reachy` replies "...I'm not meant to greet him".

    FAILS ON THE PRE-398 CODE: the read-back streams to the speaker clause by
    clause, there is no refusal row and no retry.
    """
    sink = _Sink()
    gateway = _Gateway([[THOUGHT], ["Ryan's back at the desk ", "and I'm not meant ",
                                    "to greet him."], [GREETING]], sink)
    engine = _engine(store, gateway, sink)

    await _drive(engine, _arrival_pass_turn(store))
    run_id = await _drive(engine, presence_mod.turn_for(_arrival_wake(), session_id=SESSION))

    assert "not meant to greet" not in sink.spoken(), "the directive was read aloud"
    assert sink.spoken() == GREETING, "the retry must be spoken"
    assert all(n == 0 for n in gateway.seen[1]), (
        f"the refused reply reached the speaker while it streamed: {gateway.seen[1]}")
    assert len(gateway.requests) == 3, "one reply, one retry"
    assert _assistant_text(store, run_id) == GREETING

    rows = _refusals(store)
    assert len(rows) == 1, rows
    row = rows[0]
    from brain.turn.directive_echo import ROW_WRITES

    assert set(row) == ROW_WRITES
    assert row["run_id"] == run_id and row["trigger"] == "presence"
    assert row["attempt"] == 1 and row["retried"] is True
    assert row["phrase"] == INCIDENT_DIRECTIVE
    assert "not meant to greet" in row["reply"]


@_async
async def test_the_retry_has_the_directive_removed_and_a_second_read_back_says_nothing(
        store, counts):
    """When the directive is IN the turn, the retry's prompt is without it;
    and a retry that reads it back again is not spoken either."""
    sink = _Sink()
    gateway = _Gateway([[READ_BACK], [READ_BACK]], sink)
    engine = _engine(store, gateway, sink)
    directive = INCIDENT_DIRECTIVE
    turn = presence_mod.turn_for(_arrival_wake(), session_id=SESSION)
    turn = dataclasses.replace(turn, system_context=f"{turn.system_context}\n{directive}",
                               directives=(*turn.directives, directive))

    await _drive(engine, turn)

    assert directive in _role(gateway.requests[0].messages, "system")
    assert directive not in _role(gateway.requests[1].messages, "system"), (
        "the retry still carried the directive it read back")
    assert sink.spoken() == "", "a second read-back must not be spoken"
    rows = _refusals(store)
    assert [(r["attempt"], r["retried"]) for r in rows] == [(1, True), (2, False)]
    assert counts.snapshot() == {"refused_directive": 2, "retried": 1}


@_async
async def test_a_reply_that_merely_greets_is_not_refused(store, counts):
    """The control. FAILS ON THE PRE-398 CODE by its ordering arm: the greeting
    is now read before it is spoken (one release, after the stream closed),
    and it is still spoken whole, once, with no refusal and no retry."""
    sink = _Sink()
    gateway = _Gateway([[THOUGHT], ["Hey Ryan, ", "good to see you ", "back at the desk."]],
                       sink)
    engine = _engine(store, gateway, sink)

    await _drive(engine, _arrival_pass_turn(store))
    await _drive(engine, presence_mod.turn_for(_arrival_wake(), session_id=SESSION))

    assert sink.spoken() == GREETING
    assert gateway.seen[1] == [0, 0, 0, 0], (
        f"the greeting was spoken before the deliverer read it: {gateway.seen[1]}")
    assert len(gateway.requests) == 2, "no retry for a greeting"
    assert _refusals(store) == []
    assert counts.snapshot() == {"refused_directive": 0, "retried": 0}


def test_the_vote_is_three_of_three_and_a_greeting_or_a_description_never_matches():
    """381's idiom: three lexical judges, all must agree."""
    from brain.turn import directive_echo as de

    arrival = _ARRIVAL_OBSERVATION
    assert de.restates(READ_BACK, [arrival]) is not None
    for reply in (GREETING, "Welcome back, Ryan!", "Ryan just came into the room, I see.",
                  "I'm not sure what you're working on."):
        assert de.restates(reply, [arrival]) is None, reply
    phrase = de.tokens("Greeting them is not this thought's to do.")
    reply = de.tokens(READ_BACK)
    assert [vote(phrase, reply) for vote in de.VOTES] == [True, True, True]
    #: Each judge can dissent alone and the reply is kept.
    assert de.restates("I won't do that.", [arrival]) is None          # vote 1
    assert de.restates("Greeting, greeting, not a thought.", [   # vote 2
        "Greeting them is not this thought's to do, nor the room's, the desk's, "
        "the window's or the door's."]) is None
    assert de.restates("Greeting this thought.", [arrival]) is None    # vote 3


_ARRIVAL_OBSERVATION = (
    f"Ryan just came into the room. {INCIDENT_DIRECTIVE} Think about what you "
    "notice, and whether any of it is worth returning to later.")


# ========================================================== (3) the counts


@_async
async def test_health_voice_counts_refused_directive_and_retried(store, counts):
    """Through the real `Brain.health()`, after a refused-then-retried turn."""
    import tests.test_health_social_block as hs

    sink = _Sink()
    gateway = _Gateway([[THOUGHT], [READ_BACK], [GREETING]], sink)
    engine = _engine(store, gateway, sink)
    await _drive(engine, _arrival_pass_turn(store))
    await _drive(engine, presence_mod.turn_for(_arrival_wake(), session_id=SESSION))

    block = hs._brain().health()["voice"]
    assert block["refused_directive"] == 1
    assert block["retried"] == 1
