"""BRIEF 843c / DECISION 368: several unfitting lines with nothing direct
close a conversation; one never does.

personality.md 3.2. Ryan: "what about a more cautious read, if multiple
replies seemingly don't fit the conversation AND there's no direct
evidence". On top of 843b (his line inside an open conversation is admitted
unless there is evidence against it): each line of his the question floor
reads as off the robot's subject adds to the conversation's DOUBT (a
pressure eased by quiet, not a count); a fitting line or anything direct
(its name or a near-miss of it, his gaze, the unmute, his answer to its
question) clears it; at the console's level (`hearing.doubt_lines`) the
conversation closes and stays closed to all but a direct opener.

Every arm is red on 843b's tree, by assertion where the tree runs it: the
helper passes only the inputs the tree's `step_voice` takes.
"""
from __future__ import annotations

import dataclasses
import inspect

import pytest
from brain.social import addressing as addr
from brain.social import rows as srows
from brain.store import Store
from brain.turn import ManualClock
from brain.turn.gates import GateConfig, GateStack

T0 = 1_000.0
WALL = 1_761_000_000.0
NAMES = ("reachy", "robot")
LEVEL = 3.0

#: 11-30 06:51Z to 06:52Z, the shape of a real run (his lines, the floor's
#: reading of each against the robot's line before it).
OFF = (
    "But I would like to hear another otter story.",
    "And then the octopus comes up in the water underneath them.",
    "Might attract octopuses.",
    "The thermos has been empty since this morning.",
)

_TAKES = set(inspect.signature(addr.step_voice).parameters)


def say(state, text, now, **kw):
    kw.setdefault("speaker", "speaker_1")
    kw.setdefault("roster", "fresh")
    kw.setdefault("doubt_lines", LEVEL)
    kw = {k: v for k, v in kw.items() if k in _TAKES}
    return addr.step_voice(state, text=text, names=NAMES, now=now, **kw)


def doubt_of(state):
    return getattr(state, "doubt", None)


def in_conversation():
    """Named, and the robot's reply ran to its end."""
    state = say(addr.closed(T0), "Reachy, are you awake?", T0).state
    state = addr.step_speech_started(state, now=T0 + 1.0).state
    return addr.step_speech_ended(state, now=T0 + 4.0).state


def test_one_off_subject_line_is_admitted_and_the_next_fitting_line_clears_it():
    """One line off the robot's subject never closes a conversation: it is
    admitted and adds one line of doubt; his next line that fits clears it,
    and the row says what moved it."""
    off = say(in_conversation(), OFF[0], T0 + 6.0, fits=False)
    assert off.admit is True and off.why == srows.ADDRESSING_WHY_OPEN
    assert doubt_of(off.state) == 1.0
    assert getattr(off, "doubt_moved", None) == "unfitting"
    fit = say(off.state, "Yes, the otters.", T0 + 9.0, spoke=True, fits=True)
    assert fit.admit is True
    assert doubt_of(fit.state) == 0.0
    assert getattr(fit, "doubt_moved", None) == "fits"


def test_a_run_of_unfitting_lines_with_nothing_direct_closes_it_at_the_level():
    """Three off-subject lines in a row, no name, gaze or unmute, at a level
    of three: the third closes the conversation `doubt` and is overheard,
    and so is the next line that only followed the robot's line (`spoke`):
    only something direct opens it again."""
    state = in_conversation()
    verdicts = []
    now = T0 + 6.0
    for text in OFF[:3]:
        step = say(state, text, now, fits=False)
        state = step.state
        verdicts.append(step.admit)
        now += 5.0
    assert verdicts == [True, True, False], verdicts
    assert step.why == srows.ADDRESSING_BY_DOUBT and step.overhear is True
    assert step.transition is not None and step.transition.reason == "doubt"
    assert state.state == srows.ADDRESSING_CLOSED
    assert say(state, OFF[3], now, spoke=True).admit is False
    #: His answer to a question it asked is direct, and opens it again.
    again = say(state, OFF[3], now, question=True)
    assert again.admit is True and again.state.state == srows.ADDRESSING_OPEN
    assert doubt_of(again.state) == 0.0


def test_the_same_run_with_his_gaze_on_it_does_not_close():
    """His gaze on the robot is direct evidence: each line clears the doubt."""
    state = in_conversation()
    now = T0 + 6.0
    for text in OFF:
        step = say(state, text, now, fits=False, gaze=True)
        assert step.admit is True, (text, step.why)
        state = step.state
        now += 5.0
    assert doubt_of(state) == 0.0 and state.state == srows.ADDRESSING_OPEN


def test_robot_in_a_line_clears_it():
    """"robot" is one of its names: two unfitting lines, then a line with
    "robot" in it, and the doubt is gone; two more unfitting lines are still
    admitted at a level of three."""
    state = in_conversation()
    state = say(state, OFF[0], T0 + 6.0, fits=False).state
    state = say(state, OFF[1], T0 + 9.0, fits=False).state
    assert doubt_of(state) is not None and doubt_of(state) > 1.5
    named = say(state, "What do you think about that, robot?", T0 + 12.0, fits=False)
    assert named.admit is True and doubt_of(named.state) == 0.0
    assert getattr(named, "doubt_moved", None) == "name"
    state = named.state
    for i, text in enumerate(OFF[2:4]):
        step = say(state, text, T0 + 15.0 + 3 * i, fits=False)
        assert step.admit is True, (text, step.why)
        state = step.state


def test_quiet_eases_the_doubt_as_the_window_runs_out():
    """Two unfitting lines a long pause apart do not count as two in a row:
    the doubt eases over one reply window of quiet."""
    state = say(in_conversation(), OFF[0], T0 + 6.0, fits=False).state
    late = say(state, OFF[1], T0 + 6.0 + 0.9 * addr.REPLY_WINDOW_S, fits=False)
    assert doubt_of(late.state) is not None and doubt_of(late.state) < 1.2
    assert late.admit is True


def test_the_level_is_a_console_setting_read_by_the_gate(tmp_path):
    """`hearing.doubt_lines`: in the catalogue with the code's default,
    read by the gate from its row (live with no applier), refused as 400
    out of bounds, and never below two (one line never closes)."""
    from brain.console import knobs
    from brain.social import doubt

    spec = next(s for s in knobs.CATALOGUE if s.name == "hearing.doubt_lines")
    assert spec.value == doubt.DOUBT_LINES and spec.min == 2
    assert spec.name in knobs.READ_BY_THE_GATE and spec.name in knobs.REFUSED_AS_400
    with Store.open(tmp_path / "bench-843c.db") as store:
        assert doubt.level(store) == float(doubt.DOUBT_LINES)
        store.set("knobs", "hearing.doubt_lines", {"value": 5}, writer="brain.console")
        assert doubt.level(store) == 5.0
        store.set("knobs", "hearing.doubt_lines", {"value": 1}, writer="brain.console")
        assert doubt.level(store) == 2.0


@pytest.mark.asyncio
async def test_wired_the_gate_reads_the_level(tmp_path):
    """The gate reads the setting off the loop for each line it weighs."""
    with Store.open(tmp_path / "bench-843c-gate.db") as store:
        store.set("knobs", "hearing.doubt_lines", {"value": 3}, writer="brain.console")
        stack = GateStack(config=dataclasses.replace(GateConfig()), store=store,
                          clock=ManualClock(T0), wall_clock=lambda: WALL)
        read = getattr(stack, "_doubt_lines", None)
        assert read is not None, "the gate reads no doubt level"
        assert await read() == 3.0
