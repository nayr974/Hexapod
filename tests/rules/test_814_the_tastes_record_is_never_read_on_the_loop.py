"""BRIEF 814 (1): the taste's record read never reads the store on the loop.

`personality.md` section 3.4 (the agenda; the reply path's reads). 811's
first hour said one miss stack, twice at 15:23:09Z 12-05:
`residents.py _raw` <- `topics.py record_row` <- `spent.record_reading` <-
`_taste_of`, for a key in neither held set (not merged, not resolved), not a
live row of the held scan, and held by no 798 `get` (a curiosity archived
without `merged_into`: 2,043 such rows on gx10-1 12-05; or a key no row
holds). Inside `serving()` on the loop `record_row` now asks the read-ahead's
`taken_ahead`: a key it does not hold is absent for that tick and its `get`
is taken on the prefetch's worker thread for the next.

THE DOUBLE: 809's `LoopRaises`, a real `Store` on tmp_path whose every read
on the loop thread raises once armed, and which counts every read.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from brain.store import Store
from brain.store import read_ahead as ra
from brain.store.read_ahead import ReadAhead

from mind import topics
from tests.rules.test_809_the_ticks_record_reads_are_held_or_off_the_loop import (
    LIVE,
    SETTLED,
    _ahead,
    _chain,
    _curiosity,
)

#: Archived, carrying no `merged_into`: in neither held set nor the live scan.
DROPPED = "curiosity.what-the-tapping-was"
#: A key no row holds.
NOWHERE = "curiosity.what-nobody-asked"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-814.db") as handle:
        yield handle


@pytest.fixture()
def drained():
    """The loop reads an arm provokes, named by the arm (809's fixture)."""
    ra.LOOP_READS.clear()
    yield ra.LOOP_READS
    ra.LOOP_READS.clear()


async def _prefetch(ahead: ReadAhead) -> None:
    await asyncio.to_thread(ahead.prefetch)


@pytest.mark.asyncio
async def test_a_record_in_neither_held_set_is_not_read_on_the_loop(store, drained) -> None:
    """RED before 814: `record_row` fell to `residents._raw`, a `get` no
    hold took, read on the loop inside `serving()` (`ReadOnTheLoop` under
    test). Now: no store call, absent for this tick."""
    _chain(store)
    _curiosity(store, DROPPED, status="archived", archived_why="stale")
    assert topics.record_row(store, DROPPED)["archived_why"] == "stale"
    double, ahead = await _ahead(store)
    with ahead.serving():
        got = {k: topics.record_row(ahead, k) for k in (DROPPED, NOWHERE)}
    assert not drained, f"read(s) not taken ahead: {drained}"
    assert not double.reads, f"the store was read inside serving(): {double.reads}"
    assert got == {DROPPED: None, NOWHERE: None}
    assert ahead.describe()["deferred"] == 2


@pytest.mark.asyncio
async def test_the_next_tick_is_served_the_record_taken_on_the_worker(store, drained) -> None:
    """The tick after: the deferred `get`s were taken by the prefetch on its
    worker thread, so the record is its row and the loop reads nothing."""
    _chain(store)
    _curiosity(store, DROPPED, status="archived", archived_why="stale")
    double, ahead = await _ahead(store)
    with ahead.serving():
        assert topics.record_row(ahead, DROPPED) is None
    await _prefetch(ahead)
    double.reads.clear()
    with ahead.serving():
        got = {k: topics.record_row(ahead, k) for k in (DROPPED, NOWHERE, LIVE, SETTLED)}
    assert not drained, f"read(s) not taken ahead: {drained}"
    assert not double.reads, f"the store was read inside serving(): {double.reads}"
    want: dict[str, Any] = {k: topics.record_row(store, k)
                            for k in (DROPPED, NOWHERE, LIVE, SETTLED)}
    assert got == want
    assert got[DROPPED]["archived_why"] == "stale" and got[NOWHERE] is None


def test_off_the_loop_it_is_the_one_get_it_was(store) -> None:
    """Off the loop (a worker, or a plain store) the record is read by its key."""
    _curiosity(store, DROPPED, status="archived", archived_why="stale")
    ahead = ReadAhead(store)
    assert topics.record_row(ahead, DROPPED)["archived_why"] == "stale"
    assert topics.record_row(ahead, NOWHERE) is None
