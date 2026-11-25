"""BRIEF 546 (planning's ruling): curiosity's `progress`, `resolve` and the
decay commit put their change on the row AS IT IS NOW (`common.cas_row`, one
`set_if` per attempt), as 545 did for `add`, `spike`, `rearm` and `reroute`.

545's finding: these three still read a `curiosity.<slug>` row and wrote it
back whole, so the other process's write in between was lost -- a question he
had just answered went back to `pursuing`, a pursuit step vanished under a
resolve, and the 300 s decay reopened what the night had resolved. Each arm
below runs the other process's writer between this writer's read and its
write (`InterleavedStore`), the interleaving two processes produce. Each was
seen to fail on the tree before this commit.
"""

from __future__ import annotations

import inspect
from typing import Any

import pytest
from brain.store import Store

from mind import curiosity, residents
from tests.rules import pages_harness as H

QUESTION = "what instrument does Sam play"


class InterleavedStore:
    """The store, with `between` run once right after this writer's first
    read of `key` (a `get`, or the `query` that lists the rows)."""

    def __init__(self, store: Any, key: str, between: Any) -> None:
        self._store, self._key, self._between = store, key, between

    def _once(self) -> None:
        between, self._between = self._between, None
        if between is not None:
            between(self._store)

    def get(self, table: str, key: str, *a: Any, **kw: Any) -> Any:
        got = self._store.get(table, key, *a, **kw)
        if (table, key) == ("state", self._key):
            self._once()
        return got

    def query(self, table: str, *a: Any, **kw: Any) -> Any:
        got = self._store.query(table, *a, **kw)
        if table == "state" and any(r.get("key") == self._key for r in got):
            self._once()
        return got

    def __getattr__(self, name: str) -> Any:
        return getattr(self._store, name)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "curiosity-546.db") as handle:
        yield handle


def _open(store: Any) -> tuple[str, float]:
    at = H.wall(store)
    made = curiosity.add(store, QUESTION, now=at)
    assert made["action"] == "added", made
    return made["key"], at


def _row(store: Any, key: str) -> dict[str, Any]:
    return store.get("state", key)["json"]


def test_a_step_noted_while_the_row_was_resolved_leaves_it_resolved(store) -> None:
    key, at = _open(store)

    def answered(other: Any) -> None:
        assert curiosity.resolve(other, key, "the cello", now=at + 1.0)["ok"]

    got = curiosity.progress(InterleavedStore(store, key, answered), key, "searched it",
                             now=at + 2.0)

    row = _row(store, key)
    assert row["status"] == "resolved" and row["answer"] == "the cello"
    assert got["ok"] is False


def test_a_step_logged_while_it_was_resolved_is_kept_and_counts(store) -> None:
    key, at = _open(store)

    def stepped(other: Any) -> None:
        assert curiosity.progress(other, key, "looked it up", now=at + 1.0)["ok"]

    got = curiosity.resolve(InterleavedStore(store, key, stepped), key, "the cello",
                            now=at + 2.0)

    row = _row(store, key)
    assert row["status"] == "resolved"
    assert [e["note"] for e in row["log"]] == ["looked it up"], "the step was lost"
    assert row["resolved_frivolous"] is False and got["frivolous"] is False


def test_the_decay_never_reopens_a_row_resolved_under_it(store) -> None:
    key, at = _open(store)

    def answered(other: Any) -> None:
        assert curiosity.resolve(other, key, "the cello", now=at + 1.0)["ok"]

    curiosity.decay_curiosities(InterleavedStore(store, key, answered), at + 600.0)

    row = _row(store, key)
    assert row["status"] == "resolved" and row["answer"] == "the cello"


def test_an_archive_never_lands_on_a_row_resolved_under_it(store) -> None:
    key, at = _open(store)
    curiosity.resolve(store, key, "the cello", now=at + 1.0)

    residents.drop_curiosity(store, key, at + 2.0, "durable untouched 30 d")

    assert _row(store, key)["status"] == "resolved"
    drops = [r for r in store.query("ledger", order="id desc", limit=50)
             if (r.get("json") or {}).get("event") == "curiosity.drop"]
    assert drops == [], "no drop recorded for a row that was not dropped"


def test_every_curiosity_row_writer_is_a_compare_and_set() -> None:
    """THE CENSUS, extended from 545's: every writer of a `curiosity.<slug>`
    row in `mind.curiosity` and `residents.drop_curiosity` writes it through
    `common.cas_row`; none with the plain `_write`. `residents.arm_curiosity`
    (the arm writer) was the one left, by name, until BRIEF 547 put it on the
    guard too. MUTATION: put `_write_row` back in any of them."""
    for fn in (curiosity.add, curiosity.spike, curiosity.rearm, curiosity.reroute,
               curiosity.progress, curiosity.resolve, curiosity.habituate,
               curiosity.retire, curiosity._decayed, residents.drop_curiosity):
        src = inspect.getsource(fn)
        assert "cas_row(" in src or "change" in src, fn.__name__
        assert "_write_row(" not in src and "_write(store" not in src, fn.__name__
    assert "cas_row(store, key, _decayed(now, could_ask)" in inspect.getsource(
        curiosity.decay_curiosities)
    src = inspect.getsource(curiosity)
    assert "_write_row" not in src, "a curiosity row written around the guard"
    plain = [name for name, fn in inspect.getmembers(residents, inspect.isfunction)
             if fn.__module__ == residents.__name__ and name != "_write"
             and "_write(store" in inspect.getsource(fn)]
    #: BRIEF 547: `arm_curiosity` is on the guard now; none is left.
    assert plain == [], plain


# --------------------------- BRIEF 547's rider: the arm writer on the guard


def _arm(store: Any, at: float, *, ephemeral: bool = True) -> str:
    return residents.arm_curiosity(
        store, now=at, faculty="mind.loom", kind="loom", arm_id="loom-547",
        question="what does the cello sound like up close", watch_terms=["cello"],
        refractory_s=60.0, ephemeral=ephemeral)


def test_a_re_arm_keeps_a_spike_the_other_process_landed_under_it(store) -> None:
    """BRIEF 547 (planning's rider): `arm_curiosity` read the row, built the
    re-arm from that read and wrote it whole, so a spike (and a promotion)
    the other process landed in between was lost. It is a compare-and-set
    now (`common.cas_row`): the re-arm is built from the row as it is."""
    at = H.wall(store)
    key = _arm(store, at)
    assert curiosity.spike(store, key, now=at + 1.0)["promoted"] is False

    def spiked(other: Any) -> None:
        assert curiosity.spike(other, key, now=at + 120.0)["promoted"] is True

    _arm(InterleavedStore(store, key, spiked), at + 130.0)

    row = _row(store, key)
    assert row["spikes"] == 2 and row["promoted_at"], row
    assert row["ephemeral"] is False, "a promoted row stays durable when it is re-armed"
    assert row["times"] == 2


def test_a_re_arm_never_reopens_a_row_resolved_under_it(store) -> None:
    """The re-arm keeps the status it finds; a resolve the other process
    landed between the read and the write is the status it finds."""
    at = H.wall(store)
    key = _arm(store, at, ephemeral=False)

    def answered(other: Any) -> None:
        assert curiosity.resolve(other, key, "warm and close", now=at + 1.0)["ok"]

    _arm(InterleavedStore(store, key, answered), at + 2.0)

    assert _row(store, key)["status"] == "resolved"


def test_the_arm_writer_is_a_compare_and_set_and_none_is_plain() -> None:
    """BRIEF 547: the census closed: no writer in `mind.residents` writes a
    curiosity row with the plain `_write`, `arm_curiosity` included."""
    src = inspect.getsource(residents.arm_curiosity)
    assert "cas_row(" in src and "_write(store" not in src
    plain = [name for name, fn in inspect.getmembers(residents, inspect.isfunction)
             if fn.__module__ == residents.__name__ and name != "_write"
             and "_write(store" in inspect.getsource(fn)]
    assert plain == [], plain
