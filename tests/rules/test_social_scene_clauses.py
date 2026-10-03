"""TASK 131 B1: the scene's three detectors, every clause driven both ways.

Each is a pure function of readings already taken, so a clause can be made true
and false without a store, a loop or a clock — which is the point: the scene
task takes readings, and deciding is testable on its own.
"""

from __future__ import annotations

import pytest
from brain.social import rows
from brain.social.scene import (
    AmbientGateWindow,
    attentive_opening,
    conversation_ended,
)


def _ended(**kw) -> bool:
    base = {"runs_in_flight": 0, "speaking": False, "onset_busy": False,
            "since_last_turn_end_s": rows.ENDED_QUIET_S + 1.0}
    return conversation_ended(**{**base, **kw})


# --------------------------------------------------------------- ended


def test_ended_is_true_only_when_all_four_clauses_agree():
    assert _ended() is True


@pytest.mark.parametrize("clause,value", [
    ("runs_in_flight", 1),
    ("speaking", True),
    ("onset_busy", True),
    ("since_last_turn_end_s", rows.ENDED_QUIET_S - 0.1),
])
def test_each_ended_clause_driven_FALSE_on_its_own(clause, value):
    """**Every clause alone must be able to say no.** A conjunction whose
    clauses are not each driven false is a conjunction with a clause that does
    nothing, and nothing in the result distinguishes them."""
    assert _ended(**{clause: value}) is False


def test_the_ended_boundary_is_driven_on_both_sides():
    """A window tested only well inside passes at any value."""
    assert _ended(since_last_turn_end_s=rows.ENDED_QUIET_S) is True
    assert _ended(since_last_turn_end_s=rows.ENDED_QUIET_S - 0.001) is False


def test_NO_TURN_KNOWN_is_not_a_long_quiet():
    """**THE ABSENCE OF A READING IS NOT A READING.** A fresh process with no
    `turns` row has no evidence the conversation ended, and `None` must not read
    as "quiet for ever" — which is what a `(x or 0) >= 25` would have done, and
    is the `pcm_seconds` fault in a new place."""
    assert _ended(since_last_turn_end_s=None) is False


def test_the_sequence_the_brief_names_run_ends_then_audio_tail_then_quiet():
    """The brief's own sequence: "run ends, audio tail 12 s, then 25 s". The
    tail is why `speaking` is a separate clause from the turn's end — the run is
    terminal while the robot is still talking."""
    # the run has ended, but the audio tail is still playing
    assert _ended(runs_in_flight=0, speaking=True, since_last_turn_end_s=12.0) is False
    # the tail finished, but 12 s is not yet the window
    assert _ended(speaking=False, since_last_turn_end_s=12.0) is False
    # and now
    assert _ended(speaking=False, since_last_turn_end_s=25.0) is True


# ----------------------------------------------- the attentive hold (130 s1)


@pytest.mark.parametrize("away,held,expected,why", [
    (12.0, 3.0, False, "away long enough, but the look did not HOLD"),
    (12.0, 6.0, True,  "away long enough and held long enough"),
    (8.0,  6.0, False, "held long enough, but it was never away long enough"),
])
def test_the_three_sequences_the_ruling_names(away, held, expected, why):
    """**TASK 130 s1'S RULING, DRIVEN.** The raw `person.attentive_flip` fires
    ~100 times per present hour on a seated Ryan, dwell median 13.9 s and p25
    6.6 s, so without the hold this detector fires on head-pose jitter about as
    often as on a look. The row stays telemetry; the hold is the consumer's.

    **CORRECTED 2026-10-03 (133 A.2, results 130 s5.7): the ~100 is the RE-ADMISSION
    LOOP'S figure, not attention's.** Three samples, gx10-1's: a1a2 101 enters / 211
    flips in 2 h (2.09 per enter), a quiet present hour 6 / 15 (2.50), a second present
    hour 62 / 117 (1.89). Per HOUR spans 15 to 117 and tracks the enter rate (6 to 62 an
    hour); per ENTER spans only 1.89 to 2.50, so per-enter is the quantity that survives
    and an hourly rate is not a design constant. **The reasoning below holds whatever
    the rate is**: the rule is to read the opening ROW and never the raw flip, which is
    true at 117 an hour and at 15.
    """
    assert attentive_opening(away_before_s=away, held_s=held) is expected, why


def test_both_attentive_boundaries_are_driven_on_both_sides():
    assert attentive_opening(away_before_s=rows.ATTENTIVE_AWAY_S,
                             held_s=rows.ATTENTIVE_HELD_S) is True
    assert attentive_opening(away_before_s=rows.ATTENTIVE_AWAY_S - 0.001,
                             held_s=rows.ATTENTIVE_HELD_S) is False
    assert attentive_opening(away_before_s=rows.ATTENTIVE_AWAY_S,
                             held_s=rows.ATTENTIVE_HELD_S - 0.001) is False


def test_a_person_who_has_only_just_appeared_is_an_ARRIVAL_not_this_opening():
    """`away_before_s is None` means there is no "before". That is an arrival,
    a different kind, so this clause declines rather than claiming it — which
    also stops one event producing two openings."""
    assert attentive_opening(away_before_s=None, held_s=60.0) is False


def test_the_hold_would_admit_the_p25_jitter_without_it():
    """Why the constant is 5 s and not smaller, stated as a measurement: s1's
    p25 dwell is 6.6 s, so a threshold under it admits a quarter of all flips.
    At 5 s the p25 flip still passes — the hold is not a filter on dwell alone,
    it is the pairing with a 10 s absence that makes it rare."""
    assert rows.ATTENTIVE_HELD_S < 6.6
    assert attentive_opening(away_before_s=12.0, held_s=6.6) is True
    #: and the absence is what does the work: jitter does not go away for 10 s
    assert attentive_opening(away_before_s=6.6, held_s=6.6) is False


# ------------------------------------------------- the ambient gate's window


def test_the_first_gate_after_quiet_opens_and_the_next_two_are_suppressed():
    w = AmbientGateWindow()
    assert w.admit(0.0) is True
    assert w.admit(60.0) is False
    assert w.admit(120.0) is False
    assert w.describe()["suppressed_since"] == rows.AMBIENT_SUPPRESS_N


def test_a_gate_after_the_window_opens_again_and_the_boundary_is_driven():
    w = AmbientGateWindow()
    assert w.admit(0.0) is True
    assert w.admit(rows.AMBIENT_QUIET_S - 0.001) is False
    assert w.admit(rows.AMBIENT_QUIET_S) is True


def test_the_suppressed_count_resets_so_the_next_window_is_whole():
    """Otherwise the third window would suppress nothing: a counter that only
    ever rises is a guard that stops guarding."""
    w = AmbientGateWindow()
    w.admit(0.0)
    w.admit(10.0)
    w.admit(20.0)
    assert w.describe()["suppressed_since"] == 2
    assert w.admit(rows.AMBIENT_QUIET_S) is True
    assert w.describe()["suppressed_since"] == 0
    assert w.admit(rows.AMBIENT_QUIET_S + 10.0) is False


def test_a_fresh_window_opens_on_its_first_ever_gate():
    """No last-opening stamp must not read as "inside the window" — the absence
    of a reading again."""
    assert AmbientGateWindow().admit(1_000_000.0) is True
