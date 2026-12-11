"""BRIEF 942 (b1, decision 393): quick recall's warm turn matrix holds the
standing turns only. A turn he talked past (`turns.superseded_by`, 687) is
never in the boot load, leaves the matrix when the merge's mark is written
(`RunEngine._mark_superseded` tells `TurnMatrix.drop`), and a vector
embedded after the mark is never taken in. The `turns` and `embeddings`
rows stay for the off-turn readers.

Real store (tmp), a hashed bag-of-words embedder: no engine, no gateway.
"""

from __future__ import annotations

import asyncio
import hashlib
import math
import re
import time
from types import SimpleNamespace

import pytest
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401

pytestmark = pytest.mark.asyncio

WRITER = "tests.942b1"
SESSION = "bench-942"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-942b1.db") as handle:
        yield handle


def _vec(text: str) -> list[float]:
    out = [0.0] * 384
    for word in re.findall(r"[a-z]{3,}", text.lower()):
        out[int(hashlib.sha1(word.encode()).hexdigest(), 16) % 384] += 1.0
    norm = math.sqrt(sum(x * x for x in out))
    return [x / norm for x in out] if norm else out


def _turn(store, text: str, seq: int, *, run_id: str = "", embed: bool = True) -> int:
    from brain.context.recall import write_embeddings_for

    tid = store.append("turns", {"session_id": SESSION, "turn_seq": seq, "role": "user",
                                 "text": text, "source": "voice",
                                 "run_id": run_id or f"run-{seq}"}, writer=WRITER)
    if embed:
        write_embeddings_for(store, "turns", tid, text, embed=_vec, writer=WRITER)
    return tid


def _supersede(store, tid: int, by: int) -> list[int]:
    [row] = store.query("turns", where={"id": tid})
    return store.mark_superseded([row["run_id"]], by=by, session_id=SESSION, writer=WRITER)


QUERY = "did you fix the rear servo bracket on the left leg"
NEAR = "did you fix the rear servo bracket on the left leg"
STANDING = "did you fix the servo bracket on the left leg yet"


def _seed_pair(store) -> tuple[int, int]:
    """His first fragment (word for word the query) and the joined line that
    replaced it (near the query, less near)."""
    dead = _turn(store, NEAR, 1)
    live = _turn(store, STANDING, 2)
    assert _supersede(store, dead, live) == [dead]
    return dead, live


def _ids(hits) -> list[int]:
    return [int(h["source_id"]) for h in hits]


async def test_the_boot_load_reads_standing_turns_only(store):
    from brain.context.warm_memory import TurnMatrix

    dead, live = _seed_pair(store)
    turns = TurnMatrix()
    await asyncio.to_thread(turns.load, store)
    got = _ids(turns.nearest(_vec(QUERY), 1))
    assert got == [live], f"the superseded turn {dead} is nearer; the matrix returned {got}"
    assert dead not in _ids(turns.nearest(_vec(QUERY), 10))
    assert turns.size == 1


async def test_a_turn_superseded_after_embedding_leaves_the_matrix_when_marked(store):
    from brain.context.warm_memory import TurnMatrix
    from brain.turn.engine import RunEngine

    first = _turn(store, NEAR, 1, run_id="run-a")
    turns = TurnMatrix()
    await asyncio.to_thread(turns.load, store)
    joined = _turn(store, STANDING, 2, run_id="run-b")
    turns.mark()
    await asyncio.to_thread(turns.refresh, store)
    assert _ids(turns.nearest(_vec(QUERY), 1)) == [first]
    #: The merge's mark, as the engine writes it, tells the matrix.
    engine = SimpleNamespace(store=store, writer=WRITER, on_superseded=turns.drop)
    run = SimpleNamespace(run_id="run-b", session_id=SESSION,
                          turn=SimpleNamespace(merged_over=("run-a",)))
    RunEngine._mark_superseded(engine, run, joined)
    got = _ids(turns.nearest(_vec(QUERY), 1))
    assert got == [joined], f"superseded {first} still returned: {got}"
    assert turns.size == 1 and turns.health()["dropped"] == 1


async def test_a_vector_embedded_after_the_mark_is_never_taken_in(store):
    from brain.context.recall import write_embeddings_for
    from brain.context.warm_memory import TurnMatrix

    live = _turn(store, STANDING, 2)
    turns = TurnMatrix()
    await asyncio.to_thread(turns.load, store)
    late = _turn(store, NEAR, 3, embed=False)
    assert turns.drop([late]) == 0
    write_embeddings_for(store, "turns", late, NEAR, embed=_vec, writer=WRITER)
    turns.mark()
    await asyncio.to_thread(turns.refresh, store)
    assert _ids(turns.nearest(_vec(QUERY), 5)) == [live]


async def test_search_rows_and_time_do_not_follow_ten_thousand_dead_turns(store):
    from brain.context.warm_memory import TurnMatrix

    live = [_turn(store, f"{STANDING} number {i}", i + 1) for i in range(20)]
    base = TurnMatrix()
    await asyncio.to_thread(base.load, store)
    dead = [_turn(store, f"{NEAR} take {i}", 100 + i) for i in range(10_000)]
    store._conn.execute(
        f"UPDATE turns SET superseded_by = ? WHERE id IN ({','.join('?' * len(dead))})",
        (live[0], *dead))
    after = TurnMatrix()
    await asyncio.to_thread(after.load, store)
    #: Rows the search multiplies: the standing ones, whatever lies dead.
    assert after.size == base.size == 20
    got = _ids(after.nearest(_vec(QUERY), 5))
    assert got and set(got) <= set(live), got

    def took(matrix) -> float:
        best = math.inf
        for _ in range(30):
            t0 = time.perf_counter()
            matrix.nearest(_vec(QUERY), 5)
            best = min(best, time.perf_counter() - t0)
        return best

    assert took(after) < took(base) * 3 + 0.002
    #: The off-turn readers still see the record: every turn, every vector.
    assert len(store.query("embeddings")) == 10_020
    assert len(store.query("turns", where={"superseded_by": {">": 0}})) == 10_000


async def test_the_app_tells_the_matrix_from_the_engine() -> None:
    import inspect

    from brain import app

    src = inspect.getsource(app)
    assert "self.engine.on_superseded = self.turn_matrix.drop" in src
