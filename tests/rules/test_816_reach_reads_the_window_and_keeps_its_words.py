"""BRIEF 816 (personality.md 3.4, `reach.context`): the window, not a count.

`reach.TURN_SCAN` (6,000 rows) capped `_his_and_heard`, the read of the live
session's turns for its 30 days that found, followups and feed price against.
Live it was 5,486 rows on 12-05 (gx10-1 mode=ro, the largest session's
30 days) and rising 124 to 201 a day: within days the cap, not the window,
would decide what the robot can reach. Now the read is the window by its
indexed seek (`turns_session_id`), with no row limit.

Its cost was Python making words from every row each time the cache key
moved. The words are now kept per turn id (`reach.TurnWords`), held in the
brain's warm state (`WarmMemory.turn_words`, built on a worker by the keeper
at boot) and handed to reach (`reach.hold_words`): a collect makes words only
for a turn it does not hold (the turns after the held max id), and drops what
fell past the window's edge. The result equals the whole read, turn for turn.

No day is derived here: every turn is seeded relative to the test's own
"now" (the wall clock, so each clock arm moves both together).
"""

from __future__ import annotations

import contextlib
import sqlite3
import time

import pytest
from brain.context.warm_memory import WarmMemory
from brain.store import Store
from mind.common import iso

from mind import interests, reach
from mind import subject as subj

SESSION = "s816"
DAY_S = 86400.0
WINDOW_S = 30 * DAY_S
#: 7,000 of his turns inside the 30 days: more than the old 6,000 cap.
SEED = 7000
NOUNS = ("lamp hallway garden tomato bicycle guitar kettle window shelf river "
         "bridge coffee printer keyboard monitor sweater camera tripod battery "
         "router piano violin recipe pasta bread garage ladder canvas sketch").split()


def _text(i: int) -> str:
    return (f"the {NOUNS[i % len(NOUNS)]} near the {NOUNS[(i * 7 + 3) % len(NOUNS)]} "
            f"number{i}")


def _insert(store, rows) -> list[int]:
    """`turns` rows with a chosen `ts`, through their own connection
    (`Store.append` stamps `ts` itself)."""
    conn = sqlite3.connect(str(store.path))
    ids = []
    try:
        for ts, role, source, text, outcome in rows:
            cur = conn.execute(
                "INSERT INTO turns (ts, writer, session_id, role, source, text, "
                "speech_outcome) VALUES (?,?,?,?,?,?,?)",
                (iso(ts), "test-816", SESSION, role, source, text, outcome))
            ids.append(int(cur.lastrowid))
        conn.commit()
    finally:
        conn.close()
    return ids


def _seed(store, now: float, n: int = SEED) -> list[int]:
    """`n` of his turns spread over the 30 days up to `now`, oldest first; a
    spoken robot line before every tenth."""
    rows = []
    span = WINDOW_S - 3600.0
    for i in range(n):
        at = now - span + span * i / n
        if i % 10 == 0:
            rows.append((at - 1.0, "assistant", None, f"robot said {_text(i + 1)}", "spoken"))
        rows.append((at, "user", "voice", _text(i), None))
    return _insert(store, rows)


def _flat(ctx: reach.Context):
    return ([(t.id, t.at, t.words, t.before, t.text) for t in ctx.his],
            [(at, w) for at, w in ctx.heard])


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setenv(interests.SESSION_ENV, SESSION)
    reach._CACHE.clear()
    held = dict(getattr(reach, "_KEEPS", {}))
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s
    reach._CACHE.clear()
    if hasattr(reach, "_KEEPS"):
        reach._KEEPS.clear()
        reach._KEEPS.update(held)


@pytest.fixture()
def counted(monkeypatch):
    """Every text `subject.words` is asked for, as reach asks (`subj.words`)."""
    seen: list[str] = []
    real = subj.words

    def spy(text):
        seen.append(str(text or ""))
        return real(text)

    monkeypatch.setattr(subj, "words", spy)
    return seen


def _warm(store) -> WarmMemory:
    return WarmMemory(store, turn_words=reach.TurnWords(store))


def test_every_turn_of_the_window_is_in_the_context_past_the_old_cap(store):
    now = time.time()
    _seed(store, now)
    ctx = reach.context(store, now=now, session=SESSION)
    assert len(ctx.his) == SEED, f"the context holds {len(ctx.his)} of {SEED} turns"
    #: Oldest first, the first seeded turn included.
    assert ctx.his[0].text == _text(0) and ctx.his[-1].text == _text(SEED - 1)


def test_the_window_read_is_the_indexed_seek_with_no_limit(store):
    """The read's plan is the session index; nothing in it is a LIMIT."""
    sql = []
    real = store.read_sql

    def spy(q, params=()):
        sql.append((q, tuple(params)))
        return real(q, params)

    store.read_sql = spy
    try:
        reach._his_and_heard(store, now=time.time(), session=SESSION)
    finally:
        del store.read_sql
    (q, params), = [s for s in sql if "FROM turns" in s[0]]
    assert "LIMIT" not in q.upper()
    plan = " ".join(str(r[-1]) for r in store.read_sql("EXPLAIN QUERY PLAN " + q, params))
    assert "turns_session_id" in plan and "TEMP B-TREE" not in plan.upper(), plan


def test_a_new_turn_after_the_hold_costs_only_its_own_words(store, counted):
    now = time.time()
    _seed(store, now, n=2000)
    warm = _warm(store)
    warm.build_turn_words(now=now)
    held = warm.turn_words.max_id
    assert held > 0
    first = reach.context(store, now=now, session=SESSION)
    counted.clear()
    (new,) = _insert(store, [(now + 5.0, "user", "voice", "the brand new aquarium filter", None)])
    assert new > held
    later = now + 6.0
    ctx = reach.context(store, now=later, session=SESSION)
    turn_texts = {r[0] for r in store.read_sql("SELECT text FROM turns")}
    made = [t for t in counted if t in turn_texts]
    assert made == ["the brand new aquarium filter"], f"{len(made)} turns' words made"
    assert ctx.his[-1].id == new and len(ctx.his) == len(first.his) + 1
    assert warm.turn_words.max_id == new
    #: Equal to the whole read, turn for turn.
    whole = reach._his_and_heard(store, now=later, session=SESSION)
    assert _flat(ctx) == (_flat(reach.Context(now=later, his=whole[0], heard=whole[1])))


def test_a_turn_past_the_window_edge_is_absent_and_dropped(store):
    now = time.time()
    ids = _seed(store, now, n=300)
    (old,) = _insert(store, [(now - WINDOW_S + 60.0, "user", "voice", "the edge turn", None)])
    warm = _warm(store)
    warm.build_turn_words(now=now)
    assert warm.turn_words.holds(old)
    #: Two minutes on, the edge turn is past the window's edge.
    later = now + 120.0
    ctx = reach.context(store, now=later, session=SESSION)
    assert old not in {t.id for t in ctx.his}
    assert not warm.turn_words.holds(old), "a turn past the edge is still held"
    assert warm.turn_words.holds(ids[-1])
    whole = reach._his_and_heard(store, now=later, session=SESSION)
    assert _flat(ctx) == _flat(reach.Context(now=later, his=whole[0], heard=whole[1]))


def test_a_held_turn_marked_after_the_hold_reads_as_the_whole_read(store):
    """`speech_outcome` and `superseded_by` are set on a row after it is
    written: the keep holds words only, so a mark made after the hold is
    read as the whole read reads it."""
    now = time.time()
    _seed(store, now, n=200)
    (said, his) = _insert(store, [(now - 30.0, "assistant", None, "the lighthouse keeper", None),
                                  (now - 20.0, "user", "voice", "tell me the lighthouse", None)])
    warm = _warm(store)
    warm.build_turn_words(now=now)
    assert warm.turn_words.holds(said) and warm.turn_words.holds(his)
    store.set_speech_outcome(said, outcome="spoken", writer="test-816")
    conn = sqlite3.connect(str(store.path))
    try:
        conn.execute("UPDATE turns SET superseded_by = ? WHERE id = ?", (his + 1, his))
        conn.commit()
    finally:
        conn.close()
    reach._CACHE.clear()
    ctx = reach.context(store, now=now + 1.0, session=SESSION)
    assert his not in {t.id for t in ctx.his}
    assert any("lighthous" in " ".join(w) for _at, w in ctx.heard)
    whole = reach._his_and_heard(store, now=now + 1.0, session=SESSION)
    assert _flat(ctx) == _flat(reach.Context(now=now + 1.0, his=whole[0], heard=whole[1]))


def test_no_keep_held_for_another_store_is_used(store, tmp_path):
    """The keep is handed per store: a second store's context never reads
    the first one's words."""
    now = time.time()
    _seed(store, now, n=50)
    warm = _warm(store)
    warm.build_turn_words(now=now)
    with Store.open(tmp_path / "other.db") as other:
        assert reach.keep_of(other) is None
        assert reach.keep_of(store) is warm.turn_words


def test_the_keeper_builds_the_words_on_a_worker_at_boot(store):
    """The keeper (`WarmMemory.keep`, started with the loop) builds the keep
    once on a worker thread, off the loop, and hands it to reach."""
    import asyncio
    import threading

    _seed(store, time.time(), n=100)
    warm = _warm(store)
    done = threading.Event()
    threads: list[str] = []
    real = warm.build_turn_words

    def build(now=None):
        threads.append(threading.current_thread().name)
        try:
            return real(now)
        finally:
            done.set()

    warm.build_turn_words = build

    async def run() -> None:
        task = asyncio.create_task(warm.keep(None))
        #: The event decides; 60 s only bounds a keeper that never builds.
        await asyncio.to_thread(done.wait, 60.0)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    asyncio.run(run())
    assert done.is_set(), "the keeper never built the words"
    assert threads and threads[0] != threading.main_thread().name
    assert warm.turn_words.built and reach.keep_of(store) is warm.turn_words
    assert len(warm.turn_words) == 110
