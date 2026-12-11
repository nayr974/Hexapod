"""BRIEF 942 (b2, decision 393): recall's vec0 k-nearest (the vector leg
before the warm matrix is loaded) searches the STANDING turns' side table
(`turn_vectors_standing`, migration 0035), so k standing rows come back in
one query and the scan never reads a superseded one. The vector's writer
keeps the side row while the turn stands; the supersede mark deletes it;
`embeddings` and `turns` keep every row for the off-turn readers. The
catch-up (`tools/catch_up_942_turn_vectors.py`) fills the side table for
the turns embedded before: dry run by default, `--apply` refused while the
brain is active, idempotent.

Real store (tmp), a hashed bag-of-words embedder: no engine, no gateway.
"""

from __future__ import annotations

import hashlib
import importlib.util
import math
import re
import time
from pathlib import Path

import pytest
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401

WRITER = "tests.942b2"
SESSION = "bench-942"
QUERY = "did you fix the rear servo bracket on the left leg"
NEAR = QUERY
STANDING = "did you fix the servo bracket on the left leg yet"
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-942b2.db") as handle:
        yield handle


def _vec(text: str) -> list[float]:
    out = [0.0] * 384
    for word in re.findall(r"[a-z]{3,}", text.lower()):
        out[int(hashlib.sha1(word.encode()).hexdigest(), 16) % 384] += 1.0
    norm = math.sqrt(sum(x * x for x in out))
    return [x / norm for x in out] if norm else out


def _turn(store, text: str, seq: int, *, embed: bool = True) -> int:
    from brain.context.recall import write_embeddings_for

    tid = store.append("turns", {"session_id": SESSION, "turn_seq": seq, "role": "user",
                                 "text": text, "source": "voice", "run_id": f"run-{seq}"},
                       writer=WRITER)
    if embed:
        write_embeddings_for(store, "turns", tid, text, embed=_vec, writer=WRITER)
    return tid


def _supersede(store, tid: int, by: int) -> list[int]:
    [row] = store.query("turns", where={"id": tid})
    return store.mark_superseded([row["run_id"]], by=by, session_id=SESSION, writer=WRITER)


def _side_ids(store) -> set[int]:
    return {int(r[0]) for r in store.read_sql("SELECT id FROM turn_vectors_standing")}


def _leg_ids(store, k: int) -> list[int]:
    from brain.context.recall import _vector_leg

    return [h.source_id for h in _vector_leg(store, _vec(QUERY), k, 0.0, None)]


def test_a_superseded_turn_nearer_the_query_is_absent_and_the_standing_one_present(store):
    dead = _turn(store, NEAR, 1)
    live = _turn(store, STANDING, 2)
    assert _supersede(store, dead, live) == [dead]
    got = _leg_ids(store, 1)
    assert got == [live], f"vec0's k=1 returned {got}; the superseded {dead} is nearer"
    assert _side_ids(store) == {live}
    #: The record keeps both.
    assert {int(r["source_id"]) for r in store.query("embeddings")} == {dead, live}


def test_a_vector_written_after_the_mark_never_enters_the_side_table(store):
    from brain.context.recall import write_embeddings_for

    dead = _turn(store, NEAR, 1, embed=False)
    live = _turn(store, STANDING, 2)
    assert _supersede(store, dead, live) == [dead]
    write_embeddings_for(store, "turns", dead, NEAR, embed=_vec, writer=WRITER)
    assert _leg_ids(store, 3) == [live]
    assert _side_ids(store) == {live}


def test_search_rows_and_time_do_not_follow_ten_thousand_dead_turns(store):
    from brain.context.recall import _vector_leg

    live = [_turn(store, f"{STANDING} number {i}", i + 1) for i in range(20)]
    dead = [_turn(store, f"{NEAR} take {i}", 100 + i) for i in range(10_000)]
    for i in range(0, len(dead), 500):
        chunk = dead[i:i + 500]
        store.mark_superseded([f"run-{100 + j}" for j in range(i, i + len(chunk))],
                              by=live[0] + 1_000_000, session_id=SESSION, writer=WRITER)
    got = _leg_ids(store, 12)
    assert len(got) == 12 and set(got) <= set(live), got
    #: Rows the search reads: the standing ones, whatever lies dead.
    assert _side_ids(store) == set(live)

    def best(fn) -> float:
        out = math.inf
        for _ in range(9):
            t0 = time.perf_counter()
            fn()
            out = min(out, time.perf_counter() - t0)
        return out

    side = best(lambda: _vector_leg(store, _vec(QUERY), 12, 0.0, None))
    whole = best(lambda: store.query("embeddings", where={"embedding": _vec(QUERY)}, limit=12))
    assert side * 3 < whole, (side, whole)
    #: The off-turn readers still see the record: every turn, every vector.
    assert len(store.query("embeddings")) == 10_020
    assert len(store.query("turns", where={"superseded_by": {">": 0}})) == 10_000


def _tool():
    spec = importlib.util.spec_from_file_location(
        "catch_up_942_turn_vectors", ROOT / "tools/catch_up_942_turn_vectors.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_catch_up_fills_the_side_table_dry_by_default_refused_live_idempotent(tmp_path):
    path = tmp_path / "hexapod-942b2-catch.db"
    with Store.open(path) as store:
        dead = _turn(store, NEAR, 9)
        live = [_turn(store, f"{STANDING} {i}", i + 1) for i in range(5)]
        assert _supersede(store, dead, live[0]) == [dead]
        #: Written before 0035's writer: the side table empty, then one
        #: stale row of a turn superseded since.
        store._conn.execute("DELETE FROM turn_vectors_standing")
        store._conn.execute(
            "INSERT INTO turn_vectors_standing (id, embedding, source_table, source_id, "
            "text, ts, writer) SELECT source_id, embedding, 'turns', source_id, text, ts, "
            "writer FROM embeddings WHERE source_id = ?", (dead,))
    tool = _tool()
    dry = tool.run(str(path), apply=False)
    assert dry["dry_run"] and dry["to_add"] == 5 and dry["to_remove"] == 1
    assert dry["superseded_vectors"] == 1 and dry["turn_vectors"] == 6
    with pytest.raises(SystemExit, match="refused"):
        tool.run(str(path), apply=True, active=lambda: "active")
    done = tool.run(str(path), apply=True, active=lambda: "inactive")
    assert done["added"] == 5 and done["removed"] == 1
    again = tool.run(str(path), apply=False)
    assert again["to_add"] == 0 and again["to_remove"] == 0 and again["side_rows"] == 5
    with Store.open_read_only(path) as store:
        assert _side_ids(store) == set(live)
        assert _leg_ids(store, 1) and dead not in _leg_ids(store, 6)
