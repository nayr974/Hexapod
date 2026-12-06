"""BRIEF 799 (decision 352): recall that is in the reply, at once.

On 12-04 the late_context memory legs were in 0 of 45 first requests: they
landed about 1.2 s after his commit behind a 528 ms Tier B judge, while the
request left at a median 246 ms (794 section 6). Now the warm memory legs
(pages, facts, moments; `context.warm_memory`) start on his stable partial and
at his commit with no Tier B call in front of them; whatever is in hand when
the request is built joins it, the request never waits for them, and a result
that misses is kept and counted on the turn's `late_context` row (`memory`).
A turn under 24 characters is searched by the thread it continues.

Each arm was seen RED on 28efa6b9e (no `LateContext.memory_legs`, no
`context.warm_memory`, no `thread_note.subject`).
"""

from __future__ import annotations

import asyncio
import hashlib
import math
import re
import time

import pytest
from brain.gateway import TextDelta, UsageDelta
from brain.social import thread_note
from brain.store import Store
from brain.store.read_ahead import _on_loop, _stack
from brain.turn import late_context as lc

from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
    Gateway,
    engine_for,
    his_turn,
    tail_of,
)

pytestmark = pytest.mark.asyncio

SESSION = "reachy"
WRITER = "test-799"
REMEMBERED = "2026-12-01 · ryan · Ryan's sister Maya is visiting from Lisbon"
SHELF = "shelf-bracket"
GAME = "twilight-imperium"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-799.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _no_note():
    thread_note.reset()
    yield
    thread_note.reset()


def _rows(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": "gateway"})
            if isinstance(r["json"], dict) and r["json"].get("event") == "late_context"]


def _legs(engine):
    return [x for x in engine.late_context.holding.every() if x.origin == "warm"]


async def _legs_landed(engine) -> None:
    for lookup in _legs(engine):
        if lookup.task is not None:
            await asyncio.gather(lookup.task, return_exceptions=True)


# ======================================================================
# 1. a memory result ready before the request is in it
# ======================================================================


async def test_a_memory_result_ready_before_the_request_is_in_it(store):
    asked: list = []

    async def legs(session_id, words):
        asked.append((session_id, words))
        return [REMEMBERED]

    gateway = Gateway([[TextDelta(text="Maya arrives from Lisbon, yes.")]])
    engine, _sink = engine_for(store, gateway, [])
    engine.late_context.memory_legs = legs
    #: The order only: the leg has landed before the first build.
    engine.history_gate = lambda sid: _legs_landed(engine)
    await his_turn(engine, "When is my sister getting here again?")
    assert asked == [(SESSION, "When is my sister getting here again?")]
    assert gateway.json_requests == [] or all(
        r.schema_name != "late_context_partial" for r in gateway.json_requests), \
        "no Tier B call is in front of the legs"
    tail = tail_of(gateway.requests[0])
    assert "Maya is visiting from Lisbon" in tail, tail
    assert lc.TAIL_HEADER in tail
    [row] = _rows(store)
    assert row["memory"] == "in the first request"
    [leg] = _legs(engine)
    assert leg.state == lc.IN_TAIL


async def test_what_the_quick_recall_carried_is_not_said_twice(store):
    from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
        quick_recall,
    )

    async def legs(session_id, words):
        return [REMEMBERED]

    gateway = Gateway([[TextDelta(text="Yes.")]])
    engine, _sink = engine_for(store, gateway, [],
                               recall=quick_recall(["Ryan's sister Maya is visiting "
                                                    "from Lisbon"]))
    engine.late_context.memory_legs = legs
    engine.history_gate = lambda sid: _legs_landed(engine)
    await his_turn(engine, "When is my sister getting here again?")
    tail = tail_of(gateway.requests[0])
    assert lc.TAIL_HEADER not in tail
    [row] = _rows(store)
    assert row["memory"] is None


# ======================================================================
# 2. a slow leg does not delay the request and is counted late
# ======================================================================


async def test_a_slow_leg_does_not_delay_the_request_and_is_counted_late(store):
    go = asyncio.Event()
    holder: dict = {}

    async def legs(session_id, words):
        await go.wait()
        return [REMEMBERED]

    async def reply():
        holder["sent_at"] = time.monotonic()
        yield TextDelta(text="Let me think. ")
        await asyncio.sleep(0.05)
        go.set()
        await _legs_landed(holder["engine"])
        yield TextDelta(text="Soon, I think.")
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)

    gateway = Gateway([reply])
    engine, _sink = engine_for(store, gateway, [])
    holder["engine"] = engine
    engine.late_context.memory_legs = legs
    await his_turn(engine, "When is my sister getting here again?")
    assert len(gateway.requests) == 1
    assert "Maya" not in tail_of(gateway.requests[0]), "it was not in hand"
    [row] = _rows(store)
    late_ms = re.fullmatch(r"late by (\d+) ms", row["memory"] or "")
    assert late_ms, row["memory"]
    assert int(late_ms.group(1)) >= 40
    [leg] = _legs(engine)
    assert leg.state == lc.KEPT, "kept for the next turn, as now"
    assert "Maya" in leg.text


async def test_the_request_build_never_awaits_a_leg(store):
    """A leg that sleeps for good: the request leaves, the reply ends, and the
    row says it is late and still out."""
    started = asyncio.Event()

    async def legs(session_id, words):
        started.set()
        await asyncio.sleep(3600)
        return [REMEMBERED]

    gateway = Gateway([[TextDelta(text="Soon.")]])
    engine, _sink = engine_for(store, gateway, [])
    engine.late_context.memory_legs = legs
    t0 = time.monotonic()
    await asyncio.wait_for(his_turn(engine, "When is my sister getting here again?"), 3.0)
    assert started.is_set()
    assert len(gateway.requests) == 1
    assert time.monotonic() - t0 < 2.0
    [row] = _rows(store)
    assert re.fullmatch(r"late by \d+\+ ms", row["memory"] or ""), row["memory"]
    for leg in _legs(engine):
        leg.task.cancel()
        await asyncio.gather(leg.task, return_exceptions=True)


async def test_the_legs_start_on_the_stable_partial_with_no_tier_b_in_front():
    asked: list = []
    gate = asyncio.Event()

    class NoTierB:
        requests: list = []

        async def complete_json(self, req):
            self.requests.append(req)
            await gate.wait()
            return {"web_query": "", "memory_query": "", "react": {"act": "none",
                                                                   "emotion": ""}}

    async def legs(session_id, words):
        asked.append(words)
        return [REMEMBERED]

    async def execute(name, arguments_json):
        return {"ok": True}

    late = lc.LateContext(NoTierB())
    late.memory_legs = legs
    late.partial(SESSION, "When is my sister getting here,", execute=execute)
    for _ in range(5):
        await asyncio.sleep(0)
    #: The slim pass is still out on Tier B; the leg has already answered.
    assert asked == ["When is my sister getting here,"]
    [leg] = [x for x in late.holding.of_session(SESSION) if x.origin == lc.WARM]
    assert leg.ready and not leg.run_id
    gate.set()
    for _ in range(5):
        await asyncio.sleep(0)


# ======================================================================
# 3. the warm legs: a short turn on a known thread, and two subjects
# ======================================================================


def _vec(text: str) -> list[float]:
    """A bag of words hashed into 384 dims, unit length: two texts that share
    words are near, two that do not are orthogonal (nearly)."""
    out = [0.0] * 384
    for word in re.findall(r"[a-z]{4,}", text.lower()):
        out[int(hashlib.sha1(word.encode()).hexdigest(), 16) % 384] += 1.0
    norm = math.sqrt(sum(x * x for x in out))
    return [x / norm for x in out] if norm else out


class Embedder:
    def __init__(self) -> None:
        self.calls: list = []
        self.on_loop: list = []

    async def embed(self, texts, **kwargs):
        self.calls.append((list(texts), kwargs.get("priority")))
        return [_vec(t) for t in texts]


PAGES = {
    SHELF: ("kitchen shelf bracket", "Kitchen shelf bracket: the loose bracket under "
            "the kitchen shelf"),
    GAME: ("Twilight Imperium", "Twilight Imperium: the board game night, six hours"),
}


def _seed_pages(store) -> None:
    from brain.context.page_vectors import vector_text

    from mind import pages as mind_pages

    for pid, (name, gist) in PAGES.items():
        page = mind_pages.empty_page(pid, name=name)
        page.update({"gist": gist, "card_at": "x"})
        store.set("state", f"mind.page.{pid}", {"json": page}, writer=WRITER)
        store.set("state", f"mind.page_vector.{pid}", {"json": {
            "page": pid, "card_at": "x", "vector": _vec(vector_text(page))}},
            writer=WRITER)


def _note(store, on: str) -> None:
    thread_note.write(store, {"session_id": SESSION, "on": on, "open": [],
                              "at": time.time()})


def _legs_for(store, embedder):
    from brain.context.warm_memory import MemoryLegs, WarmMemory

    warm = WarmMemory(store)
    warm.attach()
    return warm, MemoryLegs(warm, embedder, store=store)


async def test_a_short_turn_on_a_known_thread_recalls_that_threads_page(store):
    _seed_pages(store)
    embedder = Embedder()
    _warm, legs = _legs_for(store, embedder)
    assert await legs(SESSION, "Did you remove it?") == [], \
        "no thread: a short turn has nothing to search by"
    _note(store, "the kitchen shelf bracket")
    lines = await legs(SESSION, "Did you remove it?")
    assert lines and lines[0].startswith("Kitchen shelf bracket"), lines
    assert not any("Twilight" in x for x in lines)
    (query,), _priority = embedder.calls[-1]
    assert query == "the kitchen shelf bracket Did you remove it?"


async def test_two_different_subjects_recall_two_different_pages(store):
    _seed_pages(store)
    _warm, legs = _legs_for(store, Embedder())
    shelf = await legs(SESSION, "What did we decide about the kitchen shelf bracket?")
    game = await legs(SESSION, "How long did that Twilight Imperium board game take?")
    assert shelf[:1] and shelf[0].startswith("Kitchen shelf bracket"), shelf
    assert game[:1] and game[0].startswith("Twilight Imperium"), game


async def test_a_fact_and_a_moment_written_after_the_load_are_found(store):
    warm, legs = _legs_for(store, Embedder())
    await asyncio.to_thread(warm.load)
    store.set("state", "fact.ryan.life.sister-maya-lisbon", {"json": {
        "fact": "Ryan's sister Maya lives in Lisbon", "who": "ryan", "kind": "life",
        "at": "2026-12-01T10:00:00Z"}}, writer=WRITER)
    store.append("ledger", {"source": "memory", "json": {
        "event": "mark_moment", "moment": "Maya called from Lisbon at breakfast",
        "at": "2026-12-02T08:00:00Z"}}, writer=WRITER)
    lines = await legs(SESSION, "Is my sister Maya still living in Lisbon?")
    assert any("Maya lives in Lisbon" in x for x in lines), lines
    assert any("Maya called from Lisbon" in x for x in lines), lines


async def test_the_keeper_embeds_the_facts_at_ambient_priority(store):
    store.set("state", "fact.ryan.pref.coffee-not-tea", {"json": {
        "fact": "Ryan drinks coffee, not tea", "who": "ryan", "kind": "pref",
        "at": "2026-12-01T10:00:00Z"}}, writer=WRITER)
    embedder = Embedder()
    warm, _legs_ = _legs_for(store, embedder)
    keeper = asyncio.ensure_future(warm.keep(embedder))
    try:
        for _ in range(200):
            if warm.health()["vectors"]:
                break
            await asyncio.sleep(0.01)
        assert warm.health()["vectors"] == 1
        assert embedder.calls[0] == (["ryan Ryan drinks coffee, not tea"], 2)
        store.set("state", "fact.ryan.pref.green-tea-evenings", {"json": {
            "fact": "Ryan drinks green tea in the evenings", "who": "ryan",
            "kind": "pref", "at": "2026-12-02T10:00:00Z"}}, writer=WRITER)
        for _ in range(200):
            if warm.health()["vectors"] == 2:
                break
            await asyncio.sleep(0.01)
        assert warm.health()["vectors"] == 2, "refreshed on write, then embedded"
    finally:
        keeper.cancel()
        await asyncio.gather(keeper, return_exceptions=True)


# ======================================================================
# 4. held: no store read on the loop (490, 793, 798)
# ======================================================================


class ReadSpy:
    def __init__(self, store) -> None:
        self._store = store
        self.reads: list[str] = []
        self.on_loop: list[str] = []

    def __getattr__(self, name):
        found = getattr(self._store, name)
        if name not in ("query", "get", "read_sql"):
            return found

        def call(*args, **kwargs):
            self.reads.append(name)
            if _on_loop():
                self.on_loop.append(f"{name}: {_stack()}")
            return found(*args, **kwargs)

        return call


async def test_the_warm_legs_read_nothing_on_the_loop(store):
    _seed_pages(store)
    spy = ReadSpy(store)
    embedder = Embedder()
    warm, legs = _legs_for(spy, embedder)
    keeper = asyncio.ensure_future(warm.keep(embedder))
    try:
        await legs(SESSION, "What did we decide about the kitchen shelf bracket?")
        store.set("state", "fact.ryan.life.x-shelf", {"json": {
            "fact": "the kitchen shelf holds the kettle", "who": "ryan"}}, writer=WRITER)
        #: The restart case: no note known in memory, the row read off the loop.
        await legs(SESSION, "Did you remove it?")
        await asyncio.sleep(0.05)
    finally:
        keeper.cancel()
        await asyncio.gather(keeper, return_exceptions=True)
    assert spy.reads, "the legs read the store"
    assert spy.on_loop == [], spy.on_loop


# ======================================================================
# 5. the new reads' plans, on the live statistics (797b's method)
# ======================================================================

LIVE_STAT1 = (
    ("ledger", "ledger_source_id", "8700755 334645 1"),
    ("ledger", "ledger_source_event_id", "8700755 334645 27622 1"),
    ("ledger", "ledger_source_ts", "8700755 334645 1"),
)


def _seed_stats(store) -> None:
    for i in range(80):
        store.append("ledger", {"source": "memory", "json": {
            "event": "mark_moment" if i % 4 == 0 else "recall_memory",
            "moment": f"moment {i}"}}, writer=WRITER)
        store.set("state", f"fact.ryan.life.f{i}", {"json": {"fact": f"fact {i}"}},
                  writer=WRITER)
    conn = store._conn
    conn.execute("ANALYZE")
    conn.execute("DELETE FROM sqlite_stat1 WHERE tbl = 'ledger'")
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


async def test_the_warm_reads_seek_their_indexes(tmp_path):
    from brain.context.warm_memory import WarmMemory

    with Store.open(tmp_path / "s.db") as store:
        _seed_stats(store)
        warm = WarmMemory(store)
        warm.attach()
        loads = _reads(store, warm.load)
        store.append("ledger", {"source": "memory", "json": {
            "event": "mark_moment", "moment": "new"}}, writer=WRITER)
        refreshes = _reads(store, warm.refresh)
        ledger = [s for s in loads + refreshes if '"ledger"' in s]
        state = [s for s in loads if '"state"' in s]
        #: BRIEF 859: the fourth `state` read is his asks' one row.
        assert len(ledger) == 2 and len(state) == 4, (ledger, state)
        for sql in ledger:
            plan = _plan(store, sql)
            assert "USING INDEX ledger_source_event_id" in plan, plan
            assert "TEMP B-TREE" not in plan and "SCAN" not in plan, plan
        assert "id>?" in _plan(store, ledger[1]), "the refresh seeks after the last id"
        for sql in state:
            plan = _plan(store, sql)
            assert "SEARCH state USING INDEX" in plan and "key>? AND key<?" in plan, plan
