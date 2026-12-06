"""BRIEF 799c (decision 352; personality.md 7.2): the warm memory's boot load
is one read of the vectors as stored, ready before the socket answers.

Live 12-05 the warm memory was "ready in 7063 ms (4901 kept vectors loaded,
0 embedded)" (05:33:54Z) and 6359 ms (05:48:08Z) against a 0.1 s estimate.
Seeded to the live counts it is 765 ms in a quiet process; beside ONE busy
Python thread the same reads took 30.1 s (`memory_vectors`, 4,901 rows) and
263 s (`embeddings`, 22,207 rows), and 34 ms and 303 ms read as one row each:
sqlite3 lets go of the GIL around every row it steps, and a thread that lets
go 37,000 times waits its turn back each time behind the boot's busy threads.
So each boot read is ONE ROW (an aggregate: JSON arrays and one vector blob)
into one array; a kept vector is taken by its row's stamp, its text hashed
only when the row was written after it; the load runs on a worker thread
awaited by the lifespan before the socket answers.

Each arm was seen RED on 73d55e255; the plan arm is 797b's method on gx10-1's
own `sqlite_stat1` (read mode=ro 06:25Z 12-05).
"""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import math
import re

import pytest
from brain.store import Store
from brain.store.read_ahead import _on_loop

from tests.rules.live_state import no_live_state_dir  # noqa: F401

pytestmark = pytest.mark.asyncio

WRITER = "test-799c"
#: gx10-1's sqlite_stat1 for ledger and state, read mode=ro 06:25Z 12-05
#: (`memory_vectors` has no row there).
LIVE_STAT1 = (
    ("ledger", "ledger_source_id", "8700755 334645 1"),
    ("ledger", "ledger_source_event_id", "8700755 334645 27622 1"),
    ("ledger", "ledger_source_ts", "8700755 334645 1"),
    ("state", "state_resolved_at", "5109 1703"),
    ("state", "state_merged_into", "5109 2555"),
    ("state", "state_curiosity_status", "5109 639 1"),
    ("state", "sqlite_autoindex_state_1", "5109 1"),
)


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-799c.db") as handle:
        yield handle


def _vec(text: str) -> list[float]:
    out = [0.0] * 384
    for word in re.findall(r"[a-z]{4,}", text.lower()):
        out[int(hashlib.sha1(word.encode()).hexdigest(), 16) % 384] += 1.0
    norm = math.sqrt(sum(x * x for x in out))
    return [x / norm for x in out] if norm else out


class Embedder:
    def __init__(self) -> None:
        self.items: list[str] = []

    async def embed(self, texts, **kwargs):
        if not kwargs.get("query"):
            self.items.extend(texts)
        return [_vec(t) for t in texts]


def _moment(store, text: str) -> int:
    return store.append("ledger", {"source": "memory", "json": {
        "event": "mark_moment", "moment": text, "at": "2026-11-01T08:00:00Z"}},
        writer=WRITER)


def _fact(store, key: str, text: str) -> None:
    store.set("state", key, {"json": {"fact": text, "who": "ryan", "kind": "life",
                                      "at": "2026-11-01T10:00:00Z"}}, writer=WRITER)


def _turn(store, text: str, seq: int) -> int:
    from brain.context.recall import write_embeddings_for

    tid = store.append("turns", {"session_id": "bench-799c", "turn_seq": seq,
                                 "role": "user", "text": text, "source": "voice"},
                       writer=WRITER)
    write_embeddings_for(store, "turns", tid, text, embed=_vec, writer=WRITER)
    return tid


async def _until(check, seconds: float = 10.0) -> bool:
    for _ in range(int(seconds / 0.01)):
        if check():
            return True
        await asyncio.sleep(0.01)
    return bool(check())


def _stored(store) -> dict[str, dict]:
    return {str(r["key"]): r for r in store.query("memory_vectors")}


async def _keep_to_ready(store, n: int) -> None:
    """A first boot: every item embedded and kept, then stopped. The store's
    stamps are milliseconds: the rows are a few older than their vectors, and
    the vectors a few older than anything written after this returns."""
    from brain.context.warm_memory import WarmMemory

    await asyncio.sleep(0.005)

    warm = WarmMemory(store)
    warm.attach()
    keeper = asyncio.ensure_future(warm.keep(Embedder()))
    try:
        assert await _until(lambda: warm.ready and len(_stored(store)) == n)
    finally:
        keeper.cancel()
        await asyncio.gather(keeper, return_exceptions=True)
    await asyncio.sleep(0.005)


class Reads:
    """Every read the load makes of one table: the call, and how many rows
    the statement handed back (each row is one step, one GIL hand-back)."""

    def __init__(self, store, table: str) -> None:
        self._store = store
        self._table = table
        self.calls: list[tuple[str, int]] = []
        self.on_loop: list[str] = []

    def __getattr__(self, name):
        found = getattr(self._store, name)
        if name not in ("query", "read_sql", "get"):
            return found

        def call(*args, **kwargs):
            if _on_loop():
                self.on_loop.append(f"{name}{args[:1]}")
            got = found(*args, **kwargs)
            first = str(args[0]) if args else ""
            if first == self._table or f'"{self._table}"' in first:
                self.calls.append((name, len(got) if isinstance(got, list) else 1))
            return got

        return call


def _spy_hash(monkeypatch) -> list[str]:
    from brain.context import warm_memory

    hashed: list[str] = []
    real = warm_memory.text_hash

    def counting(words):
        hashed.append(words)
        return real(words)

    monkeypatch.setattr(warm_memory, "text_hash", counting)
    return hashed


def _spy_decode(monkeypatch) -> list[int]:
    from brain.context import warm_memory

    decoded: list[int] = []
    real = warm_memory._from_blob

    def counting(raw):
        decoded.append(1)
        return real(raw)

    monkeypatch.setattr(warm_memory, "_from_blob", counting)
    return decoded


# ======================================================================
# the boot load: one read of the stored vectors, nothing per row
# ======================================================================


async def test_n_stored_vectors_load_in_one_read_with_no_per_row_embed_or_hash(
        store, monkeypatch):
    for i in range(5):
        _fact(store, f"fact.ryan.life.f{i}", f"Ryan keeps fact number {i} about servos")
    for i in range(40):
        _moment(store, f"Ryan tuned hexapod gait number {i}")
    await _keep_to_ready(store, 45)

    from brain.context.warm_memory import WarmMemory

    hashed = _spy_hash(monkeypatch)
    decoded = _spy_decode(monkeypatch)
    spy = Reads(store, "memory_vectors")
    embedder = Embedder()
    warm = WarmMemory(spy)
    keeper = asyncio.ensure_future(warm.keep(embedder))
    try:
        assert await _until(lambda: warm.ready)
    finally:
        keeper.cancel()
        await asyncio.gather(keeper, return_exceptions=True)
    assert warm.counters["kept_loaded"] == 45, warm.health()
    assert warm.health()["vectors"] == 45
    assert spy.calls == [("read_sql", 1)], \
        f"one statement, one row, for {len(_stored(store))} vectors: {spy.calls}"
    assert embedder.items == [], "nothing stored is embedded again"
    assert hashed == [], f"no row's text hashed on the boot: {len(hashed)}"
    assert decoded == [], f"no per-row vector decode: {len(decoded)}"
    assert warm.counters["loads"] == 1, "the keeper does not load again after the boot"


async def test_the_turn_matrix_loads_in_one_read(store, monkeypatch):
    from brain.context.warm_memory import TurnMatrix

    for i in range(30):
        _turn(store, f"turn number {i} about the rear servo bracket", i + 1)
    decoded = _spy_decode(monkeypatch)
    spy = Reads(store, "embeddings")
    turns = TurnMatrix()
    assert await asyncio.to_thread(turns.load, spy) == 30
    assert spy.calls == [("read_sql", 1)], spy.calls
    assert decoded == []
    hits = turns.nearest(_vec("turn number 7 about the rear servo bracket"), 3)
    assert len(hits) == 3 and all(h["source_table"] == "turns" for h in hits)
    assert min(h["distance"] for h in hits) < 1e-5, hits
    #: A turn written after the load joins on the refresh, after the last id.
    _turn(store, "the new battery pack arrived", 31)
    turns.mark()
    assert await asyncio.to_thread(turns.refresh, store) == 1
    assert turns.size == 31 and turns.health()["last_id"] == max(
        int(r["id"]) for r in store.query("embeddings"))


# ======================================================================
# a row changed while the brain was down is still caught
# ======================================================================


async def test_a_row_changed_while_the_brain_was_down_is_caught_and_re_embedded(
        store, monkeypatch):
    key = "fact.ryan.life.bike"
    _fact(store, key, "Ryan rides a green gravel bicycle")
    for i in range(10):
        _moment(store, f"Ryan printed coxa number {i}")
    await _keep_to_ready(store, 11)
    old = _stored(store)[f"fact:{key}"]

    #: Changed while the brain was down.
    _fact(store, key, "Ryan sold the bicycle and walks to the market")
    new_words = "ryan Ryan sold the bicycle and walks to the market"

    from brain.context.warm_memory import MemoryLegs, WarmMemory

    hashed = _spy_hash(monkeypatch)
    embedder = Embedder()
    warm = WarmMemory(store)
    warm.attach()
    keeper = asyncio.ensure_future(warm.keep(embedder))
    try:
        assert await _until(lambda: warm.ready and _stored(store)[f"fact:{key}"][
            "text_hash"] != old["text_hash"])
        stale = await MemoryLegs(warm, embedder, store=store)(
            "bench-799c", "What colour is the green gravel bicycle he rides?")
    finally:
        keeper.cancel()
        await asyncio.gather(keeper, return_exceptions=True)
    assert embedder.items == [new_words], embedder.items
    assert hashed[:1] == [new_words], "the changed row, and only it, is hashed at the load"
    assert hashed.count(new_words) >= 1 and set(hashed) == {new_words}, hashed
    row = _stored(store)[f"fact:{key}"]
    assert row["text_hash"] == hashlib.sha256(new_words.encode()).hexdigest()
    assert len(_stored(store)) == 11
    assert not any("gravel" in x for x in stale), stale


# ======================================================================
# off the loop, and done before the socket answers
# ======================================================================


async def test_the_boot_load_reads_nothing_on_the_loop_and_is_ready_at_once(store):
    from brain.app import Brain, Config
    from brain.context.warm_memory import TurnMatrix, WarmMemory

    from tests.conftest import OFFLINE_TIER_A

    _fact(store, "fact.ryan.life.sister", "Ryan's sister Maya lives in Lisbon")
    _moment(store, "Maya called from Lisbon at breakfast")
    _turn(store, "Maya is flying in from Lisbon on Friday", 1)
    await _keep_to_ready(store, 2)

    brain = Brain(Config(tier_a_url=OFFLINE_TIER_A))
    spy = Reads(store, "memory_vectors")
    turns = TurnMatrix()
    brain.warm_memory = WarmMemory(spy, turns=turns)
    assert await brain.warm_memory_boot() is True
    assert brain.warm_memory.ready and turns.ready and turns.size == 1
    assert brain.warm_memory.ready_ms is not None
    assert spy.on_loop == [], spy.on_loop


async def test_the_lifespan_awaits_the_boot_load_before_the_socket_answers() -> None:
    """`_lifespan` is not driven by a unit test, so its order is read: the
    boot load starts before the store's warm and is awaited before the
    keeper starts and before the socket answers (`yield`)."""
    from brain.app import Brain

    source = inspect.getsource(Brain._lifespan)
    started = source.index("self.warm_memory_boot()")
    awaited = source.index("await warm_boot")
    assert started < source.index("await self.warm_store_reads()") < awaited
    assert awaited < source.index("warm.keep(self.gateway)")
    assert awaited < source.index("yield")


# ======================================================================
# the new reads' plans, on the live statistics (797b's method)
# ======================================================================


def _seed_stats(store) -> None:
    for i in range(80):
        store.append("ledger", {"source": "memory", "json": {
            "event": "mark_moment" if i % 4 == 0 else "recall_memory",
            "moment": f"moment {i}"}}, writer=WRITER)
        store.set("state", f"fact.ryan.life.f{i}", {"json": {"fact": f"fact {i}"}},
                  writer=WRITER)
        store.set("memory_vectors", f"fact:fact.ryan.life.f{i}",
                  {"text_hash": "x", "vector": b"\0" * 1536}, writer=WRITER)
    for i in range(5):
        _turn(store, f"turn number {i} about servos", i + 1)
    conn = store._conn
    conn.execute("ANALYZE")
    conn.execute("DELETE FROM sqlite_stat1 WHERE tbl IN ('ledger', 'state')")
    conn.executemany("INSERT INTO sqlite_stat1 (tbl, idx, stat) VALUES (?, ?, ?)",
                     LIVE_STAT1)
    conn.execute("ANALYZE sqlite_schema")
    conn.commit()


def _reads(store, read) -> list[str]:
    seen: list[str] = []
    with store.reading() as reader:
        pass

    def trace(sql: str) -> None:
        if sql.lstrip().upper().startswith("SELECT"):
            seen.append(sql)

    for conn in (store._conn, reader):
        conn.set_trace_callback(trace)
    try:
        read()
    finally:
        for conn in (store._conn, reader):
            conn.set_trace_callback(None)
    return seen


def _plan(store, sql: str) -> str:
    return " | ".join(r[3] for r in store._conn.execute("EXPLAIN QUERY PLAN " + sql))


async def test_every_boot_read_is_one_statement_planned_as_meant(tmp_path):
    from brain.context.warm_memory import TurnMatrix, WarmMemory

    with Store.open(tmp_path / "s.db") as store:
        _seed_stats(store)
        turns = TurnMatrix()
        warm = WarmMemory(store, turns=turns)
        loads = _reads(store, warm.boot)
        by_table = {t: [s for s in loads if f'"{t}"' in s]
                    for t in ("state", "ledger", "memory_vectors", "embeddings")}
        assert {t: len(v) for t, v in by_table.items()} == {
            #: BRIEF 859: the fourth `state` read is his asks' one row.
            "state": 4, "ledger": 1, "memory_vectors": 1, "embeddings": 1}, loads
        for sql in loads:
            assert "_GROUP_ARRAY(" in sql.upper(), f"one row, not one per item: {sql}"
        for sql in by_table["state"]:
            plan = _plan(store, sql)
            assert "SEARCH state USING INDEX" in plan and "key>? AND key<?" in plan, plan
        [ledger] = by_table["ledger"]
        plan = _plan(store, ledger)
        assert "SEARCH ledger USING INDEX ledger_source_event_id" in plan, plan
        assert "TEMP B-TREE" not in plan and "LIMIT" not in ledger.upper(), plan
        [kept] = by_table["memory_vectors"]
        #: Every row is wanted: the whole table, once.
        assert _plan(store, kept) == "SCAN memory_vectors", _plan(store, kept)
        [whole] = by_table["embeddings"]
        plan = _plan(store, whole)
        assert "SCAN embeddings VIRTUAL TABLE" in plan and "MATCH" not in whole.upper(), plan
        assert turns.ready and turns.size == 5
