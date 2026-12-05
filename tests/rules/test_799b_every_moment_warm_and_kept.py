"""BRIEF 799b (decision 352; personality.md 7.2): the four gaps of 799.

(a) EVERY marked moment is warm, not the newest 1000 (795 removed exactly
that kind of cap; 4,276 were marked on gx10-1 at 02:58Z 12-05).
(b) The warm vectors survive a restart: kept in `memory_vectors` (migration
0031) keyed by the row with a hash of its words, written by the keeper off the
loop, so a boot loads them and embeds only what is new or changed; the word
match answers only until that load is done.
(d) Quick recall's turn matrix (`embeddings`) is warm by the same keeper, and
its vector leg is a matrix product, not a vec0 k-nearest read on the turn.

Each arm was seen RED on 6694712b8 (the 1000 cap, no `memory_vectors`, no
`TurnMatrix`); the plan arm is 797b's method on gx10-1's own `sqlite_stat1`.
"""

from __future__ import annotations

import asyncio
import hashlib
import math
import re

import pytest
from brain.store import Store
from brain.store.read_ahead import _on_loop, _stack

from tests.rules.live_state import no_live_state_dir  # noqa: F401

pytestmark = pytest.mark.asyncio

SESSION = "bench-799b"
WRITER = "test-799b"
#: gx10-1's sqlite_stat1 for ledger and state, read mode=ro 02:58Z 12-05.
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
    with Store.open(tmp_path / "hexapod-799b.db") as handle:
        yield handle


def _vec(text: str) -> list[float]:
    """A bag of words hashed into 384 dims, unit length (799's)."""
    out = [0.0] * 384
    for word in re.findall(r"[a-z]{4,}", text.lower()):
        out[int(hashlib.sha1(word.encode()).hexdigest(), 16) % 384] += 1.0
    norm = math.sqrt(sum(x * x for x in out))
    return [x / norm for x in out] if norm else out


class Embedder:
    """Counts the items' embeds apart from the query's."""

    def __init__(self) -> None:
        self.items: list[str] = []
        self.queries: list[str] = []

    async def embed(self, texts, **kwargs):
        (self.queries if kwargs.get("query") else self.items).extend(texts)
        return [_vec(t) for t in texts]


def _moment(store, text: str, at: str = "2026-11-01T08:00:00Z") -> int:
    return store.append("ledger", {"source": "memory", "json": {
        "event": "mark_moment", "moment": text, "at": at}}, writer=WRITER)


def _fact(store, key: str, text: str) -> None:
    store.set("state", key, {"json": {"fact": text, "who": "ryan", "kind": "life",
                                      "at": "2026-11-01T10:00:00Z"}}, writer=WRITER)


async def _until(check, seconds: float = 5.0) -> bool:
    for _ in range(int(seconds / 0.01)):
        if check():
            return True
        await asyncio.sleep(0.01)
    return bool(check())


def _ready(warm) -> bool:
    return bool(warm.health().get("ready"))


async def _kept(store, embedder, **kwargs):
    """A keeper run to its ready state, then stopped: the store holds what it
    wrote. Returns the WarmMemory and its legs."""
    from brain.context.warm_memory import MemoryLegs, WarmMemory

    warm = WarmMemory(store, **kwargs)
    warm.attach()
    keeper = asyncio.ensure_future(warm.keep(embedder))
    return warm, MemoryLegs(warm, embedder, store=store), keeper


async def _stop(keeper) -> None:
    keeper.cancel()
    await asyncio.gather(keeper, return_exceptions=True)


def _stored(store) -> dict[str, dict]:
    return {str(r["key"]): r for r in store.query("memory_vectors")}


# ======================================================================
# (a) every marked moment is warm
# ======================================================================


async def test_a_moment_older_than_the_newest_1000_is_found(store):
    _moment(store, "Ryan rebuilt the hexapod's left femur servo bracket")
    for i in range(1100):
        _moment(store, f"filler note number {i} about nothing much")
    embedder = Embedder()
    warm, legs, keeper = await _kept(store, embedder)
    try:
        await _until(lambda: _ready(warm), 20.0)
        lines = await legs(SESSION, "When did Ryan rebuild the femur servo bracket?")
    finally:
        await _stop(keeper)
    assert warm.health()["moment"] == 1101, warm.health()
    assert any("femur servo bracket" in x for x in lines), lines


# ======================================================================
# (b) the vectors survive a restart
# ======================================================================


async def test_after_a_restart_nothing_already_stored_is_re_embedded(store):
    _fact(store, "fact.ryan.life.sister-maya-lisbon", "Ryan's sister Maya lives in Lisbon")
    for i in range(40):
        _moment(store, f"Ryan tuned gait number {i} on the hexapod")
    first = Embedder()
    warm, _legs, keeper = await _kept(store, first)
    try:
        assert await _until(lambda: _ready(warm) and len(_stored(store)) == 41), \
            "the keeper keeps every vector it makes"
    finally:
        await _stop(keeper)
    assert len(first.items) == 41

    #: The restart: a new process's warm memory over the same store.
    again = Embedder()
    warm2, legs2, keeper2 = await _kept(store, again)
    try:
        assert await _until(lambda: _ready(warm2))
        assert again.items == [], "nothing already stored is embedded again"
        assert warm2.health()["vectors"] == 41
        lines = await legs2(SESSION, "Where does Ryan's sister Maya live these days?")
    finally:
        await _stop(keeper2)
    assert any("Maya lives in Lisbon" in x for x in lines), lines
    assert warm2.counters["by_words"] == 0, "after the load, the vectors answer"


async def test_a_new_row_after_a_restart_is_the_only_one_embedded(store):
    _fact(store, "fact.ryan.pref.coffee", "Ryan drinks coffee, not tea")
    warm, _legs, keeper = await _kept(store, Embedder())
    try:
        assert await _until(lambda: _ready(warm) and len(_stored(store)) == 1)
    finally:
        await _stop(keeper)
    _moment(store, "Ryan printed a new coxa for the rear leg")
    again = Embedder()
    warm2, _legs2, keeper2 = await _kept(store, again)
    try:
        assert await _until(lambda: _ready(warm2) and len(_stored(store)) == 2)
    finally:
        await _stop(keeper2)
    assert again.items == ["Ryan printed a new coxa for the rear leg"]


async def test_a_changed_rows_vector_is_replaced_and_the_old_one_not_served(store):
    key = "fact.ryan.life.bike"
    _fact(store, key, "Ryan rides a green gravel bicycle")
    warm, _legs, keeper = await _kept(store, Embedder())
    try:
        assert await _until(lambda: _ready(warm) and len(_stored(store)) == 1)
    finally:
        await _stop(keeper)
    old = _stored(store)[f"fact:{key}"]

    #: Changed while the brain was down.
    _fact(store, key, "Ryan sold the bicycle and walks to the market")
    new_words = "ryan Ryan sold the bicycle and walks to the market"
    again = Embedder()
    warm2, legs2, keeper2 = await _kept(store, again)
    try:
        assert await _until(lambda: _ready(warm2) and _stored(store)[f"fact:{key}"][
            "text_hash"] != old["text_hash"])
        assert again.items == [new_words]
        row = _stored(store)[f"fact:{key}"]
        assert len(_stored(store)) == 1, "replaced under its key, never beside it"
        assert row["text_hash"] == hashlib.sha256(new_words.encode()).hexdigest()
        assert row["vector"] != old["vector"]
        #: The old words' meaning finds nothing: the old vector is not served.
        stale = await legs2(SESSION, "What colour is the green gravel bicycle he rides?")
        assert not any("gravel" in x or "bicycle" in x for x in stale), stale

        #: Changed while it runs: refreshed on write, re-embedded, replaced.
        _fact(store, key, "Ryan bought an electric cargo bike")
        assert await _until(lambda: _stored(store)[f"fact:{key}"]["text_hash"] ==
                            hashlib.sha256(b"ryan Ryan bought an electric cargo bike")
                            .hexdigest())
        lines = await legs2(SESSION, "Which electric cargo bike did Ryan buy?")
    finally:
        await _stop(keeper2)
    assert any("electric cargo bike" in x for x in lines), lines
    assert not any("walks to the market" in x for x in lines), lines


async def test_two_moments_on_one_subject_come_back_as_two(store):
    one = _moment(store, "Ryan fixed the kitchen shelf bracket", at="2026-11-02T09:00:00Z")
    two = _moment(store, "Ryan fixed the kitchen shelf bracket", at="2026-11-20T18:30:00Z")
    warm, _legs, keeper = await _kept(store, Embedder())
    try:
        assert await _until(lambda: _ready(warm) and len(_stored(store)) == 2), \
            "one kept vector per ROW, though the words are the same"
    finally:
        await _stop(keeper)
    assert set(_stored(store)) == {f"moment:{one}", f"moment:{two}"}
    again = Embedder()
    warm2, legs2, keeper2 = await _kept(store, again)
    try:
        assert await _until(lambda: _ready(warm2))
        lines = await legs2(SESSION, "When did Ryan fix the kitchen shelf bracket?")
    finally:
        await _stop(keeper2)
    assert again.items == []
    assert sorted(x for x in lines if "shelf bracket" in x) == [
        "2026-11-02T09:00 · Ryan fixed the kitchen shelf bracket",
        "2026-11-20T18:30 · Ryan fixed the kitchen shelf bracket"], lines


async def test_the_word_match_answers_only_until_the_load_is_done(store):
    _fact(store, "fact.ryan.life.cat", "Ryan's cat is called Pixel")
    from brain.context.warm_memory import WarmMemory

    warm = WarmMemory(store)
    await asyncio.to_thread(warm.load)
    #: Loaded but not embedded yet: the words find it.
    assert any("Pixel" in x for x in await asyncio.to_thread(
        warm.search, "What is Ryan's cat called, Pixel?", _vec("unrelated words")))
    assert warm.counters["by_words"] == 1
    embedder = Embedder()
    warm2, _legs, keeper = await _kept(store, embedder)
    try:
        assert await _until(lambda: _ready(warm2))
        #: Ready: a query whose vector is far from the item is not rescued by
        #: its words.
        got = await asyncio.to_thread(warm2.search, "What is Ryan's cat called, Pixel?",
                                      _vec("completely orthogonal subject matter"))
    finally:
        await _stop(keeper)
    assert got == [] and warm2.counters["by_words"] == 0, got


# ======================================================================
# (d) quick recall's turn matrix, warm by the same keeper
# ======================================================================


def _turn(store, text: str, seq: int) -> int:
    from brain.context.recall import write_embeddings_for

    tid = store.append("turns", {"session_id": SESSION, "turn_seq": seq, "role": "user",
                                 "text": text, "source": "voice"}, writer=WRITER)
    write_embeddings_for(store, "turns", tid, text, embed=_vec, writer=WRITER)
    return tid


class EmbeddingsSpy:
    def __init__(self, store) -> None:
        self._store = store
        self.embeddings: list[dict] = []

    def __getattr__(self, name):
        found = getattr(self._store, name)
        if name != "query":
            return found

        def query(table, where=None, *args, **kwargs):
            if table == "embeddings":
                self.embeddings.append(dict(where or {}))
            return found(table, where, *args, **kwargs)

        return query


async def test_quick_recalls_turn_matrix_is_warm_and_kept_on_write(store):
    from brain.context.recall import recall
    from brain.context.warm_memory import TurnMatrix

    for i, text in enumerate(("The rear left leg servo is buzzing again",
                              "Dinner tonight is lentil soup with bread",
                              "The hexapod gait felt smoother after tuning")):
        _turn(store, text, i + 1)
    turns = TurnMatrix()
    warm, _legs, keeper = await _kept(store, Embedder(), turns=turns)
    try:
        assert await _until(lambda: turns.ready and turns.size == 3)
        spy = EmbeddingsSpy(store)
        query = "Is the rear left leg servo still buzzing?"
        warm_hits = (await asyncio.to_thread(
            recall, spy, query, embed=_vec, session_id=SESSION, turn_matrix=turns,
            deadline_s=None)).hits
        assert spy.embeddings == [], "the vector leg reads no `embeddings` on his turn"
        cold = (await asyncio.to_thread(recall, store, query, embed=_vec,
                                        session_id=SESSION, deadline_s=None)).hits
        assert [(h.source_id, round(h.score, 5)) for h in warm_hits if "vec" in h.legs] == \
            [(h.source_id, round(h.score, 5)) for h in cold if "vec" in h.legs]
        assert any("servo is buzzing" in h.text for h in warm_hits)
        #: A turn written now is in the matrix by the keeper's refresh.
        _turn(store, "The new battery pack arrived this morning", 4)
        assert await _until(lambda: turns.size == 4)
        hits = (await asyncio.to_thread(
            recall, spy, "Did the new battery pack arrive this morning?", embed=_vec,
            session_id=SESSION, turn_matrix=turns, deadline_s=None)).hits
        assert spy.embeddings == []
        assert any("battery pack arrived" in h.text for h in hits), hits
    finally:
        await _stop(keeper)


# ======================================================================
# held: no store read on the loop (490, 793, 798)
# ======================================================================


class ReadSpy:
    def __init__(self, store) -> None:
        self._store = store
        self.on_loop: list[str] = []
        self.reads = 0

    def __getattr__(self, name):
        found = getattr(self._store, name)
        if name not in ("query", "get", "read_sql", "set"):
            return found

        def call(*args, **kwargs):
            self.reads += 1
            if _on_loop():
                self.on_loop.append(f"{name}{args[:1]}: {_stack()}")
            return found(*args, **kwargs)

        return call


async def test_the_keeper_reads_and_writes_nothing_on_the_loop(store):
    _fact(store, "fact.ryan.life.sister-maya-lisbon", "Ryan's sister Maya lives in Lisbon")
    _moment(store, "Maya called from Lisbon at breakfast")
    _turn(store, "Maya is flying in from Lisbon on Friday", 1)
    from brain.context.warm_memory import TurnMatrix

    spy = ReadSpy(store)
    turns = TurnMatrix()
    warm, legs, keeper = await _kept(spy, Embedder(), turns=turns)
    try:
        assert await _until(lambda: _ready(warm) and turns.ready
                            and len(_stored(store)) == 2)
        _fact(store, "fact.ryan.life.maya-job", "Maya works as a translator in Lisbon")
        _turn(store, "She lands at nine in the evening", 2)
        await legs(SESSION, "Is my sister Maya still living in Lisbon?")
        assert await _until(lambda: len(_stored(store)) == 3 and turns.size == 2)
    finally:
        await _stop(keeper)
    assert spy.reads
    assert spy.on_loop == [], spy.on_loop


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
        if sql.lstrip().upper().startswith(("SELECT", "INSERT")):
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


async def test_every_new_read_is_planned_as_meant(tmp_path):
    from brain.context.warm_memory import TurnMatrix, WarmMemory

    with Store.open(tmp_path / "s.db") as store:
        _seed_stats(store)
        turns = TurnMatrix()
        warm = WarmMemory(store, turns=turns)
        warm.attach()
        loads = _reads(store, warm.load)
        turn_loads = _reads(store, lambda: turns.load(store))
        _moment(store, "new")
        _turn(store, "turn number five about servos", 6)
        refreshes = _reads(store, warm.refresh)
        turn_refreshes = _reads(store, lambda: turns.refresh(store))
        assert warm.put_vectors([("fact", "fact.ryan.life.f1")], ["fact 1"], [_vec("fact 1")])
        writes = _reads(store, warm.persist)

        moments = [s for s in loads + refreshes if '"ledger"' in s]
        assert len(moments) == 2, moments
        assert "LIMIT" not in moments[0].upper(), "every marked moment, no cap"
        for sql in moments:
            plan = _plan(store, sql)
            assert "SEARCH ledger USING INDEX ledger_source_event_id" in plan, plan
            assert "TEMP B-TREE" not in plan, plan
        assert "id>?" in _plan(store, moments[1]), "the refresh seeks after the last id"

        [kept] = [s for s in loads if '"memory_vectors"' in s]
        plan = _plan(store, kept)
        #: The boot's whole read of the kept vectors: every row is wanted.
        assert plan == "SCAN memory_vectors", plan

        [upsert] = [s for s in writes if '"memory_vectors"' in s]
        assert upsert.upper().startswith("INSERT") and "ON CONFLICT" in upsert.upper()
        #: The upsert's conflict target is the key's own unique index.
        indexes = {r[1] for r in store._conn.execute("PRAGMA index_list(memory_vectors)")}
        assert any(i.startswith("sqlite_autoindex_memory_vectors") for i in indexes), indexes

        [whole] = [s for s in turn_loads if '"embeddings"' in s]
        [after] = [s for s in turn_refreshes if '"embeddings"' in s]
        for sql in (whole, after):
            plan = _plan(store, sql)
            #: A vec0 read with no MATCH: no k-nearest, a scan of its rowids.
            assert "SCAN embeddings VIRTUAL TABLE" in plan, plan
            assert "MATCH" not in sql.upper(), sql
        assert '"id" > ' in after or "id > " in after or '"id" >' in after, after
