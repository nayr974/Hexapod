"""BRIEF 542 (planning's ruling): the `mind.interests` row is written one
read-modify-write at a time.

Landing 2's write-time filing (`pages.file_written`, on a tool's worker
thread) loads the row, may mint an entry, and saves it whole. Every other
writer does the same (`interests.feed`, `interests.nightly`,
`pages.nightly`), so two of them interleaved lose the first one's update.
Every one now holds `interests.LOCK` from its load to its save.

The interleaving is controlled, never timed: writer A is held just after it
reads the row until writer B has finished, or B is seen waiting on the lock
(a spy that signals when its acquire is contended). Before the fix B
finishes inside A's window and A's stale save drops B's update; after it, B
waits, then reads A's row, and both updates are kept.
"""

from __future__ import annotations

import threading
from typing import Any

import pytest
from brain.store import Store

from mind import interests, pages
from tests.rules import pages_harness as H

ROW = "mind.interests"
BOUND_S = 10.0  # a hang guard only: every wait below is released by an event


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "interests-542.db") as handle:
        yield handle


class HeldAfterRead:
    """The store, with one thread's first read of the row held open."""

    def __init__(self, store: Any) -> None:
        self._store = store
        self.held_thread: int | None = None
        self.read = threading.Event()
        self.release = threading.Event()

    def get(self, table: str, key: str, *a: Any, **kw: Any) -> Any:
        got = self._store.get(table, key, *a, **kw)
        if (table, key) == ("state", ROW) and threading.get_ident() == self.held_thread \
                and not self.read.is_set():
            self.read.set()
            assert self.release.wait(BOUND_S), "writer B neither finished nor waited"
        return got

    def __getattr__(self, name: str) -> Any:
        return getattr(self._store, name)


class SpyLock:
    """`interests.LOCK`'s stand-in: says when an acquire has to wait."""

    def __init__(self, contended: threading.Event) -> None:
        self._inner = threading.RLock()
        self._contended = contended

    def __enter__(self) -> SpyLock:
        if not self._inner.acquire(blocking=False):
            self._contended.set()
            self._inner.acquire()
        return self

    def __exit__(self, *exc: Any) -> None:
        self._inner.release()


def _seed(store: Any, at: float) -> float:
    state = interests.load(store)
    interests.touch(state, "barn owls", source=interests.SOURCE_THEME, ref="turn:1", now=at)
    interests.save(store, state, now=at)
    return float(interests.find(interests.load(store), "barn owls")["charge"])


def _file_allison(store: Any, at: float) -> None:
    pages.file_written(store, "fact.allison.relation.x", kind=pages.K_FACT,
                       standing=pages.TOLD, now=at, pid="allison", name="Allison",
                       page_kind=interests.KIND_PERSON, may_mint=True)


def _feed_owls(store: Any, at: float) -> None:
    interests.feed(store, "barn owls", ref="mind.goals.finding:g1#1", now=at)


@pytest.mark.parametrize(("first", "second"), [(_file_allison, _feed_owls),
                                               (_feed_owls, _file_allison)],
                         ids=["filing-then-feed", "feed-then-filing"])
def test_two_interleaved_writers_both_keep_their_update(store, monkeypatch,
                                                        first, second) -> None:
    at = H.wall(store)
    before = _seed(store, at)
    held = HeldAfterRead(store)
    monkeypatch.setattr(interests, "LOCK", SpyLock(held.release), raising=False)

    def run_a() -> None:
        held.held_thread = threading.get_ident()
        first(held, at + 1.0)

    def run_b() -> None:
        try:
            second(store, at + 2.0)
        finally:
            held.release.set()

    a = threading.Thread(target=run_a)
    a.start()
    assert held.read.wait(BOUND_S), "writer A never read the row"
    b = threading.Thread(target=run_b)
    b.start()
    a.join(BOUND_S)
    b.join(BOUND_S)
    assert not a.is_alive() and not b.is_alive()

    state = interests.load(store)
    assert interests.by_id(state, "allison") is not None, "the filing's mint was lost"
    owls = interests.find(state, "barn owls")
    assert float(owls["charge"]) > before, "the feed's charge was lost"


def test_every_writer_of_the_row_holds_the_lock() -> None:
    """The census: `interests.save` is called by these and nothing else in
    production (`grep -rn "interests.save(\\|save(store, state"`), plus
    `pages.withdraw`, which shares the page rows with the filing writers.
    543 adds the card writer's two (`page_cards.write_card`, which may save
    the row, and `page_cards.settle`), each holding the lock only after its
    model call. Each is `interests.one_writer`-wrapped. MUTATION: drop one
    decorator."""
    from mind import page_cards

    for fn in (interests.feed, interests.nightly, pages.nightly, pages.file_written,
               pages.withdraw, page_cards.write_card, page_cards.settle):
        assert getattr(fn, "__wrapped__", None) is not None, fn.__name__
