"""BRIEF 811: every miss is said by its stack, and every agenda reader inside
the moment's `serving()` is handed the agenda loaded ahead.

`personality.md` section 9 (the reply path's reads; 805, 809). Two things
809's builder named:

1. `ReadAhead._missed` said a read not taken ahead once per boot per TOP
   frame, so a second path under the same frame was never said (the taste's
   record read sat behind `topics.follow`'s `_raw` all day). It is keyed on
   the whole stack's frames inside our code, and each stack is counted on
   `/health.social.read_ahead` (`missed_stacks`, at most
   `MISSED_STACKS_MAX`; a new stack past it is counted in `missed_past_cap`
   and said once per its top frame).
2. 809 handed the tick's drain and held join the agenda its worker loaded
   (`MomentTask._load_agenda_ahead`); every other `agenda.load` inside
   `serving()` on the loop -- `last_bid`, `own_line`, `thread_note`, the
   immediate record (`say`, `inner_life`), `perform`'s and `decide`'s --
   loaded it again, and an item the mind loop wrote while the prefetch ran
   was first touched there, on the loop. Each is now handed that agenda
   (`agenda.kept_ahead`, through `ReadAhead.keep_ahead`).

THE DOUBLE: 809's (`LoopRaises`), a real `Store` on tmp_path whose every read
on the loop thread raises and is counted. Every instant is `time.time()` read
once per test.
"""

from __future__ import annotations

import asyncio
import logging
import time
import types
from collections.abc import Callable
from typing import Any

import pytest
from brain.mind_loop import inner_life, say
from brain.social import decide, last_bid, own_line, perform, thread_note
from brain.social import moment as moment_mod
from brain.store import Store
from brain.store import read_ahead as ra
from brain.store.read_ahead import ReadAhead
from mind.common import read_state, state_key, write_state

from mind import agenda, rituals
from tests.rules.test_809_the_ticks_record_reads_are_held_or_off_the_loop import (
    LIVE,
    LoopRaises,
    _chain,
    _item,
)

#: An item the mind loop writes while the prefetch runs: its record is no
#: row any hold names, so its first touch reads it by its key.
NEW_KEY = "curiosity.what-the-new-noise-was"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-811.db") as handle:
        yield handle


@pytest.fixture()
def drained():
    """The loop reads an arm provokes, kept out of the suite's autouse check
    (`tests/conftest.py`) so the arm can name them."""
    ra.LOOP_READS.clear()
    yield ra.LOOP_READS
    ra.LOOP_READS.clear()


@pytest.fixture()
def said(monkeypatch):
    """The live door (not strict), with empty said-sets of its own."""
    monkeypatch.setattr(ra, "STRICT", False)
    monkeypatch.setattr(ra, "_SAID_SITES", set())
    if hasattr(ra, "_SAID_STACKS"):
        monkeypatch.setattr(ra, "_SAID_STACKS", set())


# ------------------------------------------- 1. a miss, said by its stack


def _top(ahead: Any, name: str) -> Any:
    """THE ONE TOP FRAME: every miss below is read here."""
    return read_state(ahead, name)


def _by_the_first_path(ahead: Any) -> Any:
    return _top(ahead, "t811.first")


def _by_the_second_path(ahead: Any) -> Any:
    return _top(ahead, "t811.second")


def _lines(caplog: Any) -> list[str]:
    return [r.getMessage() for r in caplog.records
            if "on the loop inside serving(), not taken ahead" in r.getMessage()]


@pytest.mark.asyncio
async def test_two_stacks_under_one_top_frame_log_two_lines_and_count_two(
        store, said, caplog) -> None:
    """RED before 811: the second path's miss shared the first's top frame
    (`read_state`'s `get`) and was never said, and nothing counted either."""
    ahead = ReadAhead(store, name="read-ahead-811-stacks")
    caplog.set_level(logging.WARNING, logger=ra.__name__)
    with ahead.serving():
        #: One line calls each path (a stack is every frame, its line too).
        for path in (_by_the_first_path, _by_the_second_path, _by_the_first_path):
            path(ahead)
    lines = _lines(caplog)
    assert len(lines) == 2, lines
    assert "_by_the_first_path" in lines[0] and "_by_the_second_path" in lines[1], lines
    got = ahead.describe()
    stacks = got["missed_stacks"]
    assert len(stacks) == 2, stacks
    first = next(k for k in stacks if "_by_the_first_path" in k)
    second = next(k for k in stacks if "_by_the_second_path" in k)
    assert stacks[first] == 2 and stacks[second] == 1, stacks
    assert got["missed"] == 3 and got["missed_past_cap"] == 0, got
    #: The key is our code's frames only: no standard library frame in it.
    assert all("asyncio" not in k and "contextlib" not in k for k in stacks), stacks
    assert first.split(" <- ", 1)[0] == second.split(" <- ", 1)[0], "one top frame"


@pytest.mark.asyncio
async def test_a_new_stack_past_the_cap_is_counted_apart_and_said_by_its_site(
        store, said, monkeypatch, caplog) -> None:
    """The count stays bounded: past `MISSED_STACKS_MAX` a new stack holds no
    key of its own; it counts in `missed_past_cap` and is said once per its
    top frame, as before 811."""
    monkeypatch.setattr(ra, "MISSED_STACKS_MAX", 1)
    ahead = ReadAhead(store, name="read-ahead-811-cap")
    caplog.set_level(logging.WARNING, logger=ra.__name__)
    with ahead.serving():
        for path in (_by_the_first_path, _by_the_second_path, _by_the_second_path,
                     _by_the_first_path):
            path(ahead)
    got = ahead.describe()
    assert list(got["missed_stacks"].values()) == [2], got
    assert got["missed_past_cap"] == 2 and got["missed"] == 4, got
    #: The first stack by its stack; the second by its (new) top frame, once.
    assert len(_lines(caplog)) == 2, _lines(caplog)


# ------------------- 2. every agenda reader inside serving() reads nothing


def _seed(store: Any, wall: float) -> None:
    _chain(store)
    state = agenda.empty_state()
    state["items"] = [_item("a811-live", LIVE, wall)]
    assert write_state(store, agenda.STATE, state, writer="test")
    #: The last line, naming a topic (`block_reads` reads the agenda then).
    store.set("state", last_bid.STATE_KEY,
              {"json": {"topic_key": "which lamp he means", "state": "said",
                        "ts": "2026-12-05T10:00:00Z", "text": "the lamp"}},
              writer="test")


#: Each named caller, as the tick reaches it, and the non-agenda state rows
#: it also reads (held, as the tick's are).
CALLERS: dict[str, tuple[Callable[[Any, float], Any], tuple[str, ...]]] = {
    "last_bid._topic_key": (lambda s, w: last_bid._topic_key(s, "a811-live"), ()),
    "last_bid.block_reads": (lambda s, w: last_bid.block_reads(s), ("last_bid",)),
    "own_line.source_key": (lambda s, w: own_line.source_key(s, {"agenda_id": "a811-live"}),
                            ()),
    "own_line.names_curiosity": (lambda s, w: own_line.names_curiosity(s, {"run_id": "r811"}),
                                 ()),
    "thread_note.agenda_due_on": (lambda s, w: thread_note.agenda_due_on(s, "lamp", now=w),
                                  ()),
    "say.immediate_pressure": (lambda s, w: say.immediate_pressure(
        s, now=w, weight=1.0, half_life=60.0), ()),
    "inner_life._immediate_health": (lambda s, w: inner_life._immediate_health(s, now=w),
                                     (moment_mod.REACTIONS_STATE,)),
    "perform._raised_counts": (lambda s, w: perform._raised_counts(
        s, {"agenda_id": "a811-live"}, at=w), ()),
    "perform._ritual_of": (lambda s, w: perform._ritual_of(
        s, {"agenda_id": "a811-live", "subject": "the lamp"}), (rituals.STATE,)),
    "perform._drop_item": (lambda s, w: perform._drop_item(s, {"agenda_id": "a811-live"}),
                           ()),
    "decide.WorthDecider._drop": (lambda s, w: decide.WorthDecider._drop(
        types.SimpleNamespace(_store=s), {"agenda_id": "a811-live"}, at=w), ()),
}


async def _ahead_with_a_new_item(store: Any, wall: float,
                                 also: tuple[str, ...]) -> tuple[LoopRaises, ReadAhead]:
    """The read-ahead as the tick has it: its reads held, the agenda loaded
    ahead (`MomentTask._load_agenda_ahead`), then -- the race -- an item the
    mind loop writes before the prefetch takes the reads."""
    double = LoopRaises(store)
    ahead = ReadAhead(double, name="read-ahead-811-callers")

    def build() -> None:
        moment_mod.hold_tick_reads(ahead)
        for name in also:
            key = last_bid.STATE_KEY if name == "last_bid" else state_key(name)
            ahead.hold(f"t811.{name}", "get", "state", key)
        moment_mod.MomentTask._load_agenda_ahead(types.SimpleNamespace(_store=ahead))
        got = read_state(store, agenda.STATE) or {}
        got = {**got, "items": [*(got.get("items") or ()), _item("a811-new", NEW_KEY, wall)]}
        assert write_state(store, agenda.STATE, got, writer="test")
        ahead.prefetch()

    await asyncio.to_thread(build)
    double.armed = True
    return double, ahead


@pytest.mark.asyncio
@pytest.mark.parametrize("name", sorted(CALLERS))
async def test_each_agenda_reader_inside_serving_makes_no_store_call(
        store, drained, name) -> None:
    """RED before 811: each loaded the agenda again inside `serving()` and
    first-touched the item written during the prefetch on the loop (its
    record's `get`, refused by the door: `LOOP_READS`)."""
    wall = time.time()
    _seed(store, wall)
    call, also = CALLERS[name]
    double, ahead = await _ahead_with_a_new_item(store, wall, also)
    with ahead.serving():
        call(ahead, wall)
    assert not double.reads, f"{name}: the store was read inside serving(): {double.reads}"
    assert not drained, f"{name}: read(s) not taken ahead: {drained}"


@pytest.mark.asyncio
async def test_the_agenda_kept_ahead_serves_one_block_and_yields_to_the_ticks_own_write(
        store, drained) -> None:
    """Inside the block: the kept agenda, until the tick writes the agenda
    itself (then its own row, 498, still with no store read). The next block,
    with nothing kept again, loads as before."""
    wall = time.time()
    _seed(store, wall)
    double, ahead = await _ahead_with_a_new_item(store, wall, ())
    with ahead.serving():
        assert [r["id"] for r in agenda.load(ahead)["items"]] == ["a811-live"]
        assert perform._drop_item(ahead, {"agenda_id": "a811-live"})
        assert agenda.load(ahead)["items"] == [], "the tick's own write was not read"
    assert not double.reads, f"the store was read inside serving(): {double.reads}"
    assert not drained, f"read(s) not taken ahead: {drained}"
    with ahead.serving():
        assert agenda.kept_ahead(ahead) is None, "a kept agenda served a second block"
