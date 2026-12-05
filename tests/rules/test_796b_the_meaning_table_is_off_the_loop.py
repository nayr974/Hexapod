"""BRIEF 796, the holder it named: `said_meaning.table` ran on the event loop.

The watchdog's first two batch starts on 12-05 (00:14Z to 00:35Z) recorded 13
holds of 1.0 to 1.7 s, every one with the loop in `said_meaning.py`'s cosine
generator: the table, a pure-Python cosine over every robot line and agenda
item, ran inline in the tick each minute. It now runs on a worker thread, and
each vector's norm is taken once rather than once per pair.
"""

from __future__ import annotations

import asyncio
import random
import threading

import pytest
from brain.mind_loop import said_meaning
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def test_the_tick_builds_the_table_off_the_loop(store, monkeypatch):
    """RED before 796: the table ran on the loop's own thread."""
    seen: list[int] = []
    real = said_meaning.table

    def spy(*args, **kwargs):
        seen.append(threading.get_ident())
        return real(*args, **kwargs)

    monkeypatch.setattr(said_meaning, "table", spy)

    async def run() -> tuple[dict, int]:
        out = await said_meaning.tick(store, None, now=1_800_000_000.0)
        return out, threading.get_ident()

    out, loop_thread = asyncio.run(run())
    assert out["error"] is None, out
    assert len(seen) == 1, seen
    assert seen[0] != loop_thread


def test_the_table_is_the_same_table():
    """The norms taken once give the pairs the per-pair cosine gave."""
    rnd = random.Random(796)
    vectors = {f"t{i}": [rnd.uniform(-1, 1) for _ in range(16)] for i in range(40)}
    vectors["zero"] = [0.0] * 16
    lines = [(i, f"t{i}") for i in range(30)] + [(99, "zero"), (98, "missing")]
    items = [(f"ref{i}", f"t{i}") for i in range(25, 40)] + [("refz", "zero")]
    bar = 0.3
    want: dict[str, list[int]] = {}
    for ref, text in items:
        mine = vectors.get(text)
        if not mine:
            continue
        near = [ident for ident, line in lines
                if vectors.get(line) and said_meaning._cosine(mine, vectors[line]) >= bar]
        if near:
            want[ref] = sorted(near)
    assert said_meaning.table(lines, items, vectors, bar=bar) == want
    assert want  # the seed gives pairs over the bar
