"""BRIEF 648: the curiosity read is bounded and warns once.

`personality.md` section 6 (wanting: the forward-pointing ledgers) and
section 4 (the inner life). Since 09:30:18Z 11-26 `mind.residents` logged
"2029 curiosity rows read unbounded, over 2000 soft ceiling" on every read,
981 times in ten minutes: every reader on the brain's loop pulled the whole
ledger -- archived, abandoned and resolved rows included -- to keep the
forty or so it used.

Three arms, each seen to fail on the pre-fix tree:

1. A ledger of 3000 with 40 live: the live readers (`open_rows`, `armed`,
   `candidates`, `live_arms`, `expired_arms`, `topics.live`, `predict.digest`,
   `decay_curiosities`) choose the SAME set as on the whole population, and no
   read of theirs returns more than the 40 (pre-fix: 3000 each).
2. A hundred reads over the ceiling write ONE warning (pre-fix: a hundred),
   and one more when the count doubles.
3. Nothing is deleted or capped: a resolved curiosity he answered is still
   found by recall (`curiosity.answered`, `told_on`, the inner life's
   `answered_block`), and those readers read the resolved rows, not the
   whole ledger (pre-fix: 3000).

"Before" is the same caller on a store that drops the new predicates
(`WholeLedger`): every reader still applies its own filter in Python, so a
read of the whole population is exactly what the pre-fix tree read. A real
`Store` on tmp_path; never the live one. No date literal: every time is an
offset from the clock read once at seeding.
"""

from __future__ import annotations

import contextlib
import logging
import time
from typing import Any

import pytest
from brain.mind_loop import inner_life
from brain.store import Store

from mind import curiosity, drives, residents, topics

LIVE = 40
TOTAL = 3000
RESOLVED = 1000
MERGED = 20
OLD_ARMS = 100
HIS_QUESTION = "what colour is the kitchen kettle"
HIS_ANSWER = "the kettle is a dull green"


class Counting:
    """The store, counting the rows each curiosity read returns."""

    def __init__(self, store: Any) -> None:
        self._store = store
        self.reads: list[int] = []

    def get(self, table: str, key: str) -> Any:
        return self._store.get(table, key)

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None:
        return self._store.set(table, key, value, writer=writer)

    def append(self, table: str, value: dict, *, writer: str) -> int:
        return self._store.append(table, value, writer=writer)

    def query(self, table: str, where: dict | None = None, order: str | None = None,
              limit: int | None = None) -> list[dict[str, Any]]:
        got = self._store.query(table, where=self._where(table, where), order=order,
                                limit=limit)
        like = ((where or {}).get("key") or {})
        if table == "state" and isinstance(like, dict) and str(
                like.get("like") or "").startswith(residents.CURIOSITY_PREFIX):
            self.reads.append(len(got))
        return got

    def _where(self, table: str, where: dict | None) -> dict | None:
        return where

    def __getattr__(self, name: str) -> Any:
        return getattr(self._store, name)


class WholeLedger(Counting):
    """What the pre-fix tree read: a curiosity read's `key` filter and
    nothing else, so the caller filters the whole population in Python."""

    def _where(self, table: str, where: dict | None) -> dict | None:
        if table == "state" and where and "key" in where:
            return {"key": where["key"]}
        return where


def _row(i: int, now: float, **kw: Any) -> dict[str, Any]:
    base = {"question": f"why does the hall clock tick at hour {i}",
            "salience": 0.4 + (i % 7) / 20.0, "kind": residents.KIND_QUESTION,
            "created_at": now - 3600.0 - i, "first_seen": now - 3600.0 - i,
            "last_touched_ts": now - 60.0, "last_decay_ts": now - 60.0}
    base.update(kw)
    return base


@pytest.fixture()
def ledger(tmp_path):
    """3000 curiosity rows: 40 live (open, pursuing, two loom arms of which
    one is past its shelf life, a question of his), the rest archived,
    abandoned or resolved -- 20 archived rows merged into a live one, 100
    archived loom arms, and one resolved by his own answer."""
    now = time.time()
    with Store.open(tmp_path / "curiosity-648.db") as store:
        live: list[str] = []
        for i in range(LIVE):
            key = f"curiosity.q648-live-{i:04d}"
            extra: dict[str, Any] = {"status": "pursuing" if i % 4 == 0 else "open"}
            if i == 0:
                key = "curiosity.loom-648-armed"
                extra.update(kind=residents.KIND_LOOM, expires_at=now + 3600.0)
            if i == 1:
                key = "curiosity.loom-648-expired"
                extra.update(kind=residents.KIND_LOOM, expires_at=now - 60.0)
            store.set("state", key, {"json": _row(i, now, **extra)}, writer="test")
            live.append(key)
        closed = TOTAL - LIVE
        for i in range(closed):
            key = f"curiosity.q648-closed-{i:05d}"
            if i == 0:
                row = _row(i, now, question=HIS_QUESTION, status="resolved",
                           answer=HIS_ANSWER, resolve_via="asked",
                           resolved_source="turn:648", resolved_at=now - 600.0)
            elif i < RESOLVED:
                row = _row(i, now, status="resolved", resolve_via="search",
                           resolved_source="https://example.invalid/648",
                           resolved_at=now - 60.0 * i)
            elif i < RESOLVED + MERGED:
                row = _row(i, now, status="archived",
                           **{topics.MERGED_INTO_FIELD: live[2]})
            elif i < RESOLVED + MERGED + OLD_ARMS:
                #: A faculty's own history: its prefixed read is bounded too.
                key = f"curiosity.loom-648-old-{i:05d}"
                row = _row(i, now, status="archived", kind=residents.KIND_LOOM,
                           expires_at=now - 7200.0)
            elif i == RESOLVED + MERGED + OLD_ARMS:
                #: Resolved once, re-opened, archived: the stamp stays.
                row = _row(i, now, status="archived", resolved_at=now - 30.0)
            elif i % 3 == 0:
                row = _row(i, now, status="abandoned")
            else:
                row = _row(i, now, status="archived")
            store.set("state", key, {"json": row}, writer="test")
        yield store, now


def _live_choices(store: Any, now: float) -> dict[str, Any]:
    return {
        "open_rows": [k for k, _r in curiosity.open_rows(store)],
        "armed": curiosity.armed(store, now, limit=TOTAL),
        "candidates": [(c.why, round(c.value, 9)) for c in curiosity.candidates(store, now)],
        "live_arms": [k for k, _r in residents.live_arms(store, "loom-", now)],
        "expired_arms": [k for k, _r in residents.expired_arms(store, "loom-", now)],
        "topics": [k for k, _r in topics.live(store, now)],
        #: 739: `predict.digest` was a caller here; predict is retired.
    }


def test_a_ledger_of_3000_with_40_live_gives_the_callers_the_same_live_set_and_reads_no_more_than_the_bound(ledger):  # noqa: E501 - the brief's own words
    store, now = ledger
    whole = WholeLedger(store)
    before = _live_choices(whole, now)
    assert max(whole.reads) == TOTAL, "the double reads what the pre-fix tree read"
    bounded = Counting(store)
    after = _live_choices(bounded, now)
    assert after == before, "the mind picks from the same set"
    assert len(after["open_rows"]) == LIVE
    assert after["live_arms"] == ["curiosity.loom-648-armed"]
    assert after["expired_arms"] == ["curiosity.loom-648-expired"]
    assert bounded.reads, "the readers read the store"
    assert max(bounded.reads) <= LIVE, (
        f"a live reader read {max(bounded.reads)} rows of a ledger with {LIVE} live")


def test_the_decay_pass_reads_the_live_rows_and_nothing_else(ledger):
    store, now = ledger
    bounded = Counting(store)
    counts = curiosity.decay_curiosities(bounded, now, could_ask=True)
    assert counts["decayed"] == LIVE
    assert counts["abandoned"] == 1, "the expired loom arm, by its own rule"
    #: Its `_render` reads the resolved rows for the day's count: bounded by them.
    assert max(bounded.reads) <= RESOLVED
    assert sum(1 for n in bounded.reads if n > LIVE) <= 1


@pytest.fixture()
def tripwire():
    """A boot: the ceiling's memory starts empty."""
    reset = getattr(residents, "reset_ceiling_warnings", None)
    if reset is not None:
        reset()
    yield
    if reset is not None:
        reset()


class Rows:
    """A store double of `n` curiosity rows (the production signature)."""

    def __init__(self, n: int) -> None:
        self.n = n

    def get(self, table: str, key: str) -> Any:
        return None

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None:
        raise AssertionError("a read writes nothing")

    def append(self, table: str, value: dict, *, writer: str) -> int:
        raise AssertionError("a read writes nothing")

    def query(self, table: str, where: dict | None = None, order: str | None = None,
              limit: int | None = None) -> list[dict[str, Any]]:
        return [{"key": f"curiosity.r{i:05d}", "json": {"status": "archived"}}
                for i in range(self.n)]


def _said(caplog: Any) -> int:
    return sum(1 for r in caplog.records if "read unbounded" in r.getMessage())


def test_a_hundred_reads_over_the_ceiling_write_one_warning(tripwire, caplog):
    over = Rows(residents.CURIOSITY_SOFT_MAX + 1)
    with caplog.at_level(logging.WARNING, logger="mind.residents"):
        for _ in range(100):
            assert len(residents.read_curiosities(over)) == over.n
    assert _said(caplog) == 1, f"{_said(caplog)} warnings for a hundred reads"
    #: Once more each time the count doubles, and never per read.
    doubled = Rows(2 * over.n)
    with caplog.at_level(logging.WARNING, logger="mind.residents"):
        for _ in range(100):
            residents.read_curiosities(doubled)
        for _ in range(100):
            residents.read_curiosities(over)
    assert _said(caplog) == 2
    under = Rows(residents.CURIOSITY_SOFT_MAX - 1)
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="mind.residents"):
        residents.read_curiosities(under)
    assert _said(caplog) == 0


def test_a_resolved_curiosity_is_still_found_by_recall(ledger):
    store, now = ledger
    whole = WholeLedger(store)
    bounded = Counting(store)
    key = "curiosity.q648-closed-00000"
    #: Nothing deleted, retracted or capped: the row is there, as it was.
    assert store.get("state", key)["json"]["answer"] == HIS_ANSWER
    assert curiosity.answered(bounded, HIS_QUESTION) == key
    assert [k for k, _r in curiosity.told_on(bounded, HIS_QUESTION)] == [key]
    assert HIS_ANSWER in inner_life.answered_block(bounded)
    #: The render's day count and the topics' merged count are unchanged.
    assert curiosity.render(bounded, now) == curiosity.render(whole, now)
    assert topics.render(bounded, now)["merged"] == topics.render(whole, now)["merged"] \
        == MERGED
    #: The growth need counts every resolution stamp, a re-closed row's too.
    assert drives.read_growth(bounded) == drives.read_growth(whole)
    assert bounded.reads
    #: The resolved rows, and the one archived row that carries a stamp.
    assert max(bounded.reads) <= RESOLVED + 1, (
        f"a resolved reader read {max(bounded.reads)} rows; {RESOLVED} are resolved")


@pytest.mark.parametrize("reader,index", [
    ("read_live_curiosities", "state_curiosity_status"),
    ("read_resolved_curiosities", "state_curiosity_status"),
    ("read_merged_curiosities", "state_merged_into"),
    ("read_stamped_curiosities", "state_resolved_at"),
])
def test_each_narrowed_read_is_a_search_of_migration_0028s_index(tmp_path, monkeypatch,
                                                                 reader, index):
    """The SQL each reader really sends (traced on the store's read
    connection), planned: a SEARCH of 0028's index, never a walk of the
    whole ledger. Planned as the store runs, with no `sqlite_stat1` (nothing
    in the tree runs `ANALYZE`, and gx10-1's store has none)."""
    sent: list[tuple[str, tuple[Any, ...]]] = []

    class Recording:
        """The read connection, recording each statement WITH its bound
        parameters: a bound value plans differently from a literal one."""

        def __init__(self, conn: Any) -> None:
            self._conn = conn

        def execute(self, sql: str, params: Any = ()) -> Any:
            sent.append((sql, tuple(params)))
            return self._conn.execute(sql, params)

        def __getattr__(self, name: str) -> Any:
            return getattr(self._conn, name)

    with Store.open(tmp_path / "plan-648.db") as store:
        real = store.reading

        @contextlib.contextmanager
        def recording():
            with real() as conn:
                yield Recording(conn)

        monkeypatch.setattr(store, "reading", recording)
        getattr(residents, reader)(store)
        monkeypatch.undo()
        ((sql, params),) = [s for s in sent if s[0].lstrip().upper().startswith("SELECT")]
        with store.reading() as conn:
            plan = " | ".join(r[-1] for r in conn.execute("EXPLAIN QUERY PLAN " + sql, params))
    assert plan.startswith(f"SEARCH state USING INDEX {index}"), (plan, sql)
