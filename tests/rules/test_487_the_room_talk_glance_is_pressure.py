"""BRIEF 487 (3): the three items 485's sweep found and 486's table did not name.

Classed as 486 classed the others ((a) pressure, (b) the weakest goes, (c)
kept for the engine, a boot or a measurement) or as no refusal at all:

  * `AMBIENT_QUIET_S` 300 s (`social/rows.py`) -- (a) PRESSURE. 486 wrote it
    KEPT as "a debounce of the detector", but `social/bid.py` answers an
    `ambient_gate` opening with a glance and says "B1's five-minute
    habituation is ALREADY applied by the scene that wrote the row ... one
    place decides how often the room's talk is worth a look": the window
    refused that look. Now the last opening leaves `AMBIENT_W` halving every
    `AMBIENT_QUIET_S`; an opening is made while its want clears it --
    `AMBIENT_WANT` 1 (the old five minutes, alone), `AMBIENT_ID_WANT` 1.5 for
    a roster key speaking (about two minutes).
  * `PRESENCE_GREET_GRACE_S` 30 s -- not a refusal: it defines a
    conversation going on, so a greeting inside it is not owed.
  * `return_after_absence` 48 h -- not a refusal: it is the beat's condition,
    what a return IS (per ritual, stretched by his cadence); the beat cannot
    recur without another absence.

Every instant is derived from a row this file seeds; every store is a real
`Store` under tmp_path.
"""

from __future__ import annotations

import pytest
from brain.social import rows
from brain.store import Store

from .test_461_the_ambient_opening_hears_the_room import (
    OVERHEARD,
    WHO,
    _ambient,
    _gate_row,
    _task,
    _tick,
)


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-487.db") as handle:
        yield handle


def test_inside_the_old_five_minutes_a_named_speaker_is_looked_at_and_room_talk_held(store):
    """WHAT REDS THIS (pre-487): any gate row inside 300 s of the last opening
    was refused, whoever spoke."""
    clock = [1000.0]
    t0, task = _task(store, clock)
    _tick(store, task, t0, clock, 0.0)
    _gate_row(store, gate=OVERHEARD, speaker=WHO)
    _tick(store, task, t0, clock, 1.0)
    assert len(_ambient(store)) == 1
    first = clock[0]

    #: 100 s on: 2 * 2^(-1/3) = 1.59 is more than an unnamed want of 1
    _gate_row(store, gate=OVERHEARD, speaker=None)
    _tick(store, task, t0, clock, first + 100.0 - clock[0])
    assert len(_ambient(store)) == 1

    #: 130 s on: 2 * 2^(-130/300) = 1.48 -- a roster key's 1.5 clears it
    _gate_row(store, gate=OVERHEARD, speaker=WHO)
    _tick(store, task, t0, clock, first + 130.0 - clock[0])
    got = _ambient(store)
    assert len(got) == 2, got
    assert got[-1]["who"] == WHO
    second = clock[0]

    #: and the look it took is the new stamp: unnamed talk alone waits the
    #: old five minutes from it, and not a second longer
    _gate_row(store, gate=OVERHEARD, speaker=None)
    _tick(store, task, t0, clock, second + rows.AMBIENT_QUIET_S - 1.0 - clock[0])
    assert len(_ambient(store)) == 2
    _gate_row(store, gate=OVERHEARD, speaker=None)
    _tick(store, task, t0, clock, 1.0)
    assert len(_ambient(store)) == 3


def test_the_pressure_is_continuous_and_reads_on_the_window():
    """The window's own reading: `AMBIENT_W` at the opening, half of it one
    half-life on, 0.0 with no opening at all."""
    from brain.social.scene import AmbientGateWindow

    window = AmbientGateWindow()
    assert window.pressure(50.0) == 0.0
    assert window.admit(50.0, want=rows.AMBIENT_WANT)
    assert window.pressure(50.0) == pytest.approx(rows.AMBIENT_W)
    assert window.pressure(50.0 + rows.AMBIENT_QUIET_S) == pytest.approx(rows.AMBIENT_W / 2)
    assert not window.admit(60.0, want=rows.AMBIENT_WANT)
    assert window.describe()["suppressed_since"] == 1
    assert rows.AMBIENT_ID_WANT > rows.AMBIENT_WANT
