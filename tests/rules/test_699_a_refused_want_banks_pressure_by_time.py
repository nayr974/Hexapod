"""699: a refused want banks pressure by time, however often it is asked.

WHAT 695 FOUND. A want refused on cost banks `0.02 x min(gap, 60 s)` per refusal
(`candidates.press`), and `Moment.press` dropped any result under `PRESSURE_FLOOR`
(0.05) -- AND moved the want's stamp anyway, so the elapsed time was used up and never
credited. From zero, offerings under ~2.5 s apart therefore banked nothing at all, for
ever: the more often a want was put to the gate, the less it banked.

THE FIX (planning's minimal ruling): the floor prunes on DECAY only, and a press whose
result is dropped does not move the stamp, so the next press integrates from the last
CREDITED instant. The rate, the 60 s gap cap, the 300 s half-life and what banks (a
`cost` refusal only) are unchanged.

THE NUMBERS ARE TYPED IN, not computed from the module's constants (task 130 s2.3).
"""

from __future__ import annotations

import pytest
from brain.social import moment as moment_mod
from brain.store import Store

KEY = "agenda:-:w"

#: One press sixty seconds after the first offering, from zero: 0.02/s x 60 s, and no
#: decay because nothing was held while it accrued.
ONE_PRESS_AFTER_60_S = 1.2

#: THE STATED TOLERANCE. Sixty presses a second apart decay WHILE they accrue (300 s
#: half-life), which one press after sixty seconds does not, so the every-second want
#: holds ~1.122 -- about 6.5 % under 1.2. That difference is the half-life working, not
#: lost time; 10 % admits it and refuses the pre-fix 0.0 (and any lost second or two
#: beyond the first credited one).
TOLERANCE = 0.10


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def build(store, now):
    return moment_mod.Moment(store, clock=lambda: now[0],
                             wall=lambda: 1_760_000_000.0 + now[0])


def test_PRESSED_EVERY_SECOND_for_sixty_seconds_holds_what_ONE_press_after_sixty_holds(store):
    """The brief's first test. Pre-fix this holds 0.0: every 1 s increment (0.02) is
    under the floor, dropped, and the stamp moved past it."""
    now = [1000.0]
    often = build(store, now)
    often.press(KEY, now=now[0])  # the first offering plants the stamp
    for _ in range(60):
        now[0] += 1.0
        often.press(KEY, now=now[0])
    held = often.pressure_of(KEY, now=now[0])

    once_now = [1000.0]
    once = build(store, once_now)
    once.press(KEY, now=once_now[0])
    once_now[0] += 60.0
    once.press(KEY, now=once_now[0])
    assert once.pressure_of(KEY, now=once_now[0]) == pytest.approx(ONE_PRESS_AFTER_60_S)

    assert held == pytest.approx(ONE_PRESS_AFTER_60_S, rel=TOLERANCE), \
        f"a want asked every second banked {held}, not ~{ONE_PRESS_AFTER_60_S}"
    #: And never MORE: no gap is credited twice.
    assert held <= ONE_PRESS_AFTER_60_S


def test_a_DROPPED_press_keeps_the_last_CREDITED_stamp(store):
    """The mechanism, stated directly: a sub-floor press leaves the stamp where it was,
    and the third second's press credits all three seconds (0.06 >= 0.05)."""
    now = [1000.0]
    m = build(store, now)
    m.press(KEY, now=now[0])
    now[0] += 1.0
    m.press(KEY, now=now[0])
    assert m.pressure_of(KEY, now=now[0]) == 0.0, "0.02 is under the floor: not held"
    assert m._pressure_at[KEY] == 1000.0, "a dropped press moved the stamp"
    now[0] += 1.0
    m.press(KEY, now=now[0])
    assert m.pressure_of(KEY, now=now[0]) == 0.0
    now[0] += 1.0
    assert m.press(KEY, now=now[0]) == pytest.approx(0.06)
    assert m._pressure_at[KEY] == 1003.0


def test_a_pressure_DECAYED_under_the_floor_is_still_pruned(store):
    """PRESSURE_FLOOR keeps its meaning: a held pressure that has faded under 0.05 is
    forgotten. 0.06 held at t=1003 is 0.0522 a minute later and 0.0476 at 100 s."""
    now = [1000.0]
    m = build(store, now)
    m.press(KEY, now=now[0])
    now[0] += 3.0
    assert m.press(KEY, now=now[0]) == pytest.approx(0.06)
    assert m.pressure_of(KEY, now=now[0] + 60.0) == pytest.approx(0.052233, abs=1e-5)
    assert m.pressure_of(KEY, now=now[0] + 100.0) == 0.0
    #: And the next press starts from nothing held: the capped gap only, no residue.
    now[0] += 100.0
    assert m.press(KEY, now=now[0]) == pytest.approx(1.2)


def test_presses_THIRTY_SECONDS_apart_are_unchanged(store):
    """Every 30 s increment (0.6) clears the floor, so the fix changes nothing here:
    0.6, then 0.6 x 2^(-30/300) + 0.6, and so on."""
    now = [1000.0]
    m = build(store, now)
    m.press(KEY, now=now[0])
    got = []
    for _ in range(3):
        now[0] += 30.0
        got.append(m.press(KEY, now=now[0]))
    assert got == pytest.approx([0.6, 1.15982, 1.68215], abs=1e-5)
