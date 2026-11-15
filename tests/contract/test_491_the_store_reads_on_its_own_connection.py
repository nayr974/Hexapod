"""BRIEF 491: the store reads on a connection of its own.

After 490 the loop's remaining holds were a `store.set` waiting on the
store's one `RLock` behind a worker thread's scan. Reads now take a read-only
connection (a small pool, one per concurrent reader) against the same WAL
database, and the lock guards the writer alone. Temp-file stores only: an
in-memory database cannot be shared across connections.
"""

from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

import pytest
from brain.store import Store, utcnow

#: Rows seeded for the long scan: a LIKE over every row's json is a full scan.
SCAN_ROWS = 20_000
#: The scan is lengthened, not faked: every connection the store opens gets a
#: progress handler that sleeps for a millisecond every `STEP_OPS` VM steps,
#: on any thread but the test's own -- so a worker thread's scan is long and
#: the loop-side `set` (this thread) runs at its own speed on any connection.
STEP_OPS = 200
#: A scan shorter than this is not long enough to tell a wait from no wait.
SCAN_FLOOR_S = 0.3
#: The worst a `set` may take while the scan runs: far under the scan.
SET_BOUND_S = 0.05


def _slow_off_main(monkeypatch: pytest.MonkeyPatch) -> None:
    real = sqlite3.connect
    main = threading.main_thread()

    def tick() -> int:
        if threading.current_thread() is not main:
            time.sleep(0.001)
        return 0

    def connect(*args: object, **kwargs: object) -> sqlite3.Connection:
        conn = real(*args, **kwargs)  # type: ignore[arg-type]
        conn.set_progress_handler(tick, STEP_OPS)
        return conn

    monkeypatch.setattr(sqlite3, "connect", connect)


def _seed_scan(store: Store) -> None:
    now = utcnow()
    store._conn.executemany(  # noqa: SLF001 - seeding speed, not the API under test
        "INSERT INTO state (key, ts, updated_at, writer, json) VALUES (?, ?, ?, ?, ?)",
        ((f"scan.{i}", now, now, "t", f'{{"n": {i}, "pad": "{"ab" * 50}"}}')
         for i in range(SCAN_ROWS)),
    )


def _scan(store: Store) -> list:
    return store.query("state", where={"json": {"like": "%no such text%"}})


def _in_thread(fn: object) -> float:
    took: list[float] = []

    def run() -> None:
        t0 = time.perf_counter()
        fn()  # type: ignore[operator]
        took.append(time.perf_counter() - t0)

    thread = threading.Thread(target=run)
    thread.start()
    thread.join()
    return took[0]


def test_a_long_scan_in_a_thread_does_not_delay_a_concurrent_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _slow_off_main(monkeypatch)
    with Store.open(tmp_path / "s.db") as store:
        _seed_scan(store)
        alone = _in_thread(lambda: _scan(store))
        assert alone >= SCAN_FLOOR_S, f"the scan took {alone:.3f}s; seed more rows"

        started = threading.Event()
        done = threading.Event()

        def worker() -> None:
            started.set()
            _scan(store)
            done.set()

        thread = threading.Thread(target=worker)
        thread.start()
        started.wait()
        time.sleep(alone / 4)  # well inside the scan
        before = not done.is_set()
        t1 = time.perf_counter()
        store.set("state", "pose", {"json": {"yaw": 1}}, writer="t")
        took = time.perf_counter() - t1
        after = not done.is_set()
        thread.join()
        assert before, "the scan ended before the set began: the test measured nothing"
        assert took < SET_BOUND_S, (
            f"a set took {took * 1000:.0f} ms behind a {alone * 1000:.0f} ms scan "
            "on another thread: the read and the write share one lock")
        assert after, "the set returned only once the scan had ended"
        assert store.get("state", "pose")["json"] == {"yaw": 1}


def test_a_read_right_after_a_committed_write_returns_it(tmp_path: Path) -> None:
    with Store.open(tmp_path / "s.db") as store:
        assert store.get("state", "k") is None  # a reader is open and has read
        assert store.read_connections >= 1, "the read was served by the writer"
        errors: list[str] = []

        def check(i: int) -> None:
            if (store.get("state", "k") or {}).get("json") != i:
                errors.append(f"get missed write {i}")
            seen = store.query("turns", order="id desc", limit=1)
            if not seen or seen[0]["text"] != f"t{i}":
                errors.append(f"query missed append {i}")

        for i in range(40):
            store.set("state", "k", {"json": i}, writer="t")
            store.append("turns", {"session_id": "s", "role": "user", "text": f"t{i}"},
                         writer="t")
            check(i)  # the writing thread
            other = threading.Thread(target=check, args=(i,))
            other.start()
            other.join()
        assert errors == []

        # A view hook fires after the commit and reads it on a read connection.
        hooked: list[object] = []
        store.register_view_hook(
            "t", lambda t, k: hooked.append(store.get("state", k)["json"]), tables=["state"])
        store.set("state", "k", {"json": "after"}, writer="t")
        assert hooked == ["after"]


def test_a_read_connection_cannot_write(tmp_path: Path) -> None:
    with Store.open(tmp_path / "s.db") as store:
        with store.reading() as conn:
            assert conn is not store._conn  # noqa: SLF001
            with pytest.raises(sqlite3.OperationalError, match="readonly|read-only|query_only"):
                conn.execute(
                    "INSERT INTO state (key, ts, updated_at, writer, json) "
                    "VALUES ('x', 'a', 'a', 'w', '1')")
        assert store.get("state", "x") is None


def test_closing_the_store_closes_every_connection(tmp_path: Path) -> None:
    store = Store.open(tmp_path / "s.db")
    held = threading.Barrier(4)
    release = threading.Event()
    conns: list[sqlite3.Connection] = []

    def reader() -> None:
        with store.reading() as conn:
            conns.append(conn)
            held.wait(timeout=10)
            release.wait(timeout=10)

    threads = [threading.Thread(target=reader) for _ in range(3)]
    for t in threads:
        t.start()
    held.wait(timeout=10)  # three read connections are out at once
    assert len({id(c) for c in conns}) == 3
    release.set()
    for t in threads:
        t.join()
    with store.reading() as late:  # one more, checked out while the store closes
        store.close()
    for conn in (*conns, late, store._conn):  # noqa: SLF001
        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")
    assert store.read_connections == 0
    with pytest.raises(sqlite3.ProgrammingError):
        store.get("state", "k")


def test_an_in_memory_store_reads_on_its_writer(tmp_path: Path) -> None:
    """`:memory:` is one database per connection, so its reads stay on the writer."""
    with Store.open(":memory:") as store:
        store.set("state", "k", {"json": 1}, writer="t")
        assert store.get("state", "k")["json"] == 1
        with store.reading() as conn:
            assert conn is store._conn  # noqa: SLF001
        assert store.read_connections == 0
