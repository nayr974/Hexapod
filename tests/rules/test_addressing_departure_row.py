"""260 AMENDMENT (2026-10-24): the departure close row carries its absence.

Results 266 (gx10-1): `absent_for_s` was on **0 of 313** `social.addressing`
transition rows. It lived on `/health` only, and `absent_since` on a state
row that keeps no history, so a departure close could not be read back for
how long the person had actually been gone — which is the one number that
distinguishes a real departure from the detection gap that produced Ryan's
overheard turns in results 259.

Every arm here reaches the departure through the production path:
`step_tick` with `present=False`, the absence clock advancing across ticks,
never by building a `Transition` by hand.
"""

from __future__ import annotations

import pytest
from brain.social import addressing, rows


def _open_state(now: float) -> addressing.Addressing:
    """An OPEN conversation whose reply window has already elapsed."""
    opened = addressing.step_voice(
        addressing.closed(now), text="Reachy, are you there?",
        speaker="Ryan", names=("reachy",), now=now,
    ).state
    assert opened.state == rows.ADDRESSING_OPEN, opened
    #: past the window, so the clock-driven closes are reachable at all
    return addressing.step_speech_ended(
        opened, now=now - addressing.REPLY_WINDOW_S - 1.0).state


def _open_state_inside_window(now: float) -> addressing.Addressing:
    """The same OPEN conversation with its reply window STILL RUNNING.

    271 needs the distinction: with the window elapsed, decision 104 (b)
    closes an OPEN state by `unanswered` on any tick, which would mask what
    the absence-clock arms are testing.
    """
    opened = addressing.step_voice(
        addressing.closed(now), text="Reachy, are you there?",
        speaker="Ryan", names=("reachy",), now=now,
    ).state
    return addressing.step_speech_ended(opened, now=now).state


def test_260c_A_THE_DEPARTURE_ROW_CARRIES_absent_for_s():
    """**THE ARM THAT FAILS ON PRE-FIX CODE**, where the field does not exist
    on the row at all."""
    now = 1_700_000_000.0
    state = _open_state(now)

    #: first absent tick starts the clock and closes nothing
    first = addressing.step_tick(state, now=now, present=False, best_f=None)
    assert first.transition is None
    assert first.state.absent_since == now

    #: A WHOLE HYSTERESIS OF CONTINUOUS ABSENCE IS THE DEPARTURE. 296 split
    #: the departure clock off `REPLY_WINDOW_S` into its own name, so this
    #: advance is comfortably past either and the arm still drives a real
    #: departure; the subject is the ROW's field, not the figure.
    later = now + addressing.REPLY_WINDOW_S + 1.0
    gone = addressing.step_tick(first.state, now=later, present=False,
                                best_f=None)

    assert gone.transition is not None
    assert gone.transition.reason == rows.ADDRESSING_BY_DEPARTURE
    row = gone.transition.as_row()
    assert rows.ADDRESSING_ABSENT_FOR_S in row
    #: `approx`: `now` is 1.7e9 and the window is no longer a round binary
    #: number, so the subtraction carries float error the 30.0 s figure did
    #: not. The quantity, not its last bit, is this arm's subject.
    assert row[rows.ADDRESSING_ABSENT_FOR_S] == pytest.approx(
        addressing.REPLY_WINDOW_S + 1.0)


def test_260c_B_THE_ROW_AGREES_WITH_THE_ACCESSOR_HEALTH_READS():
    """One quantity, one owner. The row takes `Addressing.absent_for(now)` —
    the same method `/health` derives its figure from — rather than a second
    subtraction at the writer, because a second subtraction against a second
    clock is how one quantity becomes two."""
    now = 1_700_000_000.0
    state = _open_state(now)
    first = addressing.step_tick(state, now=now, present=False, best_f=None)
    later = now + 47.5

    gone = addressing.step_tick(first.state, now=later, present=False,
                                best_f=None)

    assert gone.transition is not None
    assert (gone.transition.as_row()[rows.ADDRESSING_ABSENT_FOR_S]
            == first.state.absent_for(later))


def test_260c_C_A_CLOSE_THAT_JUDGED_NO_ABSENCE_CARRIES_None():
    """**None, not 0.0.** A dismissal judged no absence; 0.0 there would read
    as "they were present", which is a measurement nobody took. This is the
    layer's "absent is not zero" in its row form."""
    now = 1_700_000_000.0
    state = _open_state(now)

    shut = addressing.step_voice(state, text="be quiet", speaker="Ryan",
                                 names=("reachy",), now=now,
                                 dismissal_confirmed=True)

    assert shut.transition is not None
    row = shut.transition.as_row()
    assert rows.ADDRESSING_ABSENT_FOR_S in row, "the key is always present"
    assert row[rows.ADDRESSING_ABSENT_FOR_S] is None


def test_260c_D_THE_KEY_IS_DECLARED_IN_THE_EQUALITY_SET():
    """`ADDRESSING_ROW_KEYS` is an EQUALITY set, so a writer that starts
    writing a field the set does not name fails the contract test rather
    than publishing an undeclared key. The field and the declaration land
    together or the contract reds."""
    assert rows.ADDRESSING_ABSENT_FOR_S in rows.ADDRESSING_ROW_KEYS
    now = 1_700_000_000.0
    state = _open_state(now)
    first = addressing.step_tick(state, now=now, present=False, best_f=None)
    gone = addressing.step_tick(first.state,
                                now=now + addressing.REPLY_WINDOW_S + 1.0,
                                present=False, best_f=None)
    assert set(gone.transition.as_row()) == set(rows.ADDRESSING_ROW_KEYS)


def test_260c_E_A_GAP_THAT_CLEARS_LEAVES_NO_ROW_AND_NO_FIGURE():
    """The detection-gap case the amendment exists for: one absent tick then
    a present one closes nothing, so there is no row to carry a figure and
    the clock is cleared rather than carried.

    **271 MOVED THIS TEST'S FIXTURE AND NOT ITS SUBJECT.** `_open_state`
    elapses the reply window so that the clock-driven closes are reachable
    at all, and since decision 104 (b) an elapsed window on an OPEN state
    is itself a close (`unanswered`) -- so the present tick below started
    closing for a reason that has nothing to do with the absence clock, and
    this arm would have been asserting 104 (b) by accident. The window is
    left RUNNING here, which is the only state in which "a gap that clears
    leaves no row" is still a statement about gaps.
    """
    now = 1_700_000_000.0
    state = _open_state_inside_window(now)
    first = addressing.step_tick(state, now=now, present=False, best_f=None)
    back = addressing.step_tick(first.state, now=now + 13.5, present=True,
                                best_f=0.9)

    assert back.transition is None
    assert back.state.absent_since is None, "a present tick clears the clock"


def test_260c_F_resolved_at_IS_ONE_TYPE_AT_BOTH_WRITERS():
    """262's 7.2 part, from gx10-1's live read: `mind.inner_life` wrote
    `resolved_at` as a raw float on ONE row while `mind/curiosity.py:450`
    writes `iso(now)` on forty. The console survived it — unknown keys are
    dumped by name AND TYPE, which is how it was found — but a consumer
    doing date arithmetic breaks on the odd one.

    The string form wins because forty rows and the other writer already
    use it, not because it is better. **The one live float row is LISTED in
    results and NOT repaired**: a migration for a single development-era
    row costs more than it buys.
    """
    import ast
    import inspect
    from pathlib import Path

    from brain.mind_loop import inner_life

    from mind import curiosity

    def _assigned(module, field):
        tree = ast.parse(Path(inspect.getsourcefile(module)).read_text())
        out = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign):
                continue
            for target in node.targets:
                if (isinstance(target, ast.Subscript)
                        and isinstance(target.slice, ast.Constant)
                        and target.slice.value == field):
                    out.append(node.value)
        return out

    #: BRIEF 449: the inner life no longer writes the row itself -- every
    #: RESOLVE goes through `curiosity.resolve`, so ONE writer is left, and the
    #: inner life is held to writing none.
    assert not _assigned(inner_life, "resolved_at")
    for module in (curiosity,):
        values = _assigned(module, "resolved_at")
        assert values, f"{module.__name__} no longer writes resolved_at"
        for value in values:
            assert isinstance(value, ast.Call), ast.dump(value)
            assert getattr(value.func, "id", None) == "iso", (
                f"{module.__name__} writes resolved_at as something other "
                f"than iso(...): {ast.dump(value)}")
