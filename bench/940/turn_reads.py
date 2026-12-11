"""BRIEF 940 (decision 393): the turn-side reads 940 changed, timed on a store
opened READ-ONLY (`Store.open_read_only`: a `mode=ro` URI, no migration, no
write), each the median of `N` calls, the old shape beside the new on the
same file so one run reads both.

    UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1 \
      PYTHONPATH=brain/src:mind/src:body/src:perception/src \
      uv run python bench/940/turn_reads.py [~/.local/share/hexapod/hexapod.db] [N]

Uncollected (`bench/`). No engine call, no socket, no gateway: the warm
search is handed a fixed unit vector, never an embed. No session is read or
written; the bench's id is `bench-940`, never 'reachy'.

THE READERS:
  facts       recall_memory's fact leg (`memory._recall_facts`): before, the
              `fact.` key range and every row (`key_range`); after, the
              standing rows by the status index (`standing_facts_where`).
  pages       `pages.all_pages` (his_subject_cards, findings' page index):
              before, `key LIKE 'mind.page.%'` (a table scan); after, the
              key range.
  warm        the warm memory's per-turn search over its matrix
              (`WarmMemory.search`): the items before (every fact with words,
              every ask) and after (standing only), and the search's median.
"""

from __future__ import annotations

import os
import statistics
import sys
import time
from collections import Counter

BENCH_SESSION = "bench-940"
DEFAULT = os.path.expanduser("~/.local/share/hexapod/hexapod.db")


def _median_ms(fn, n: int) -> tuple[float, object]:
    out = None
    took = []
    for _ in range(n):
        t0 = time.perf_counter()
        out = fn()
        took.append((time.perf_counter() - t0) * 1e3)
    return statistics.median(took), out


def main() -> int:
    from brain.context import warm_memory as wm
    from brain.store import Store
    from brain.tools import memory

    from mind import pages

    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    store = Store.open_read_only(path)
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    print(f"# turn_reads 940 {stamp} {path} mode=ro n={n} session={BENCH_SESSION}")
    try:
        before, rows = _median_ms(lambda: store.query("state", memory.key_range("fact.")), n)
        after, kept = _median_ms(
            lambda: store.query("state", memory.standing_facts_where("fact.")), n)
        print(f"facts.read       before {before:8.2f} ms ({len(rows)} rows)   "
              f"after {after:8.2f} ms ({len(kept)} rows)")
        leg, lines = _median_ms(lambda: memory._recall_facts(
            store, "what does he drink coffee or tea", None, None, Counter()), n)
        print(f"facts.leg        after  {leg:8.2f} ms ({len(lines)} lines)")

        like, old = _median_ms(lambda: store.query(
            "state", where={"key": {"like": f"{pages.STATE_PREFIX}%"}}, order="key"), n)
        rng, new = _median_ms(lambda: pages.all_pages(store), n)
        print(f"pages.all        before {like:8.2f} ms ({len(old)} rows)   "
              f"after {rng:8.2f} ms ({len(new)} pages)")

        warm = wm.WarmMemory(store)
        t0 = time.perf_counter()
        warm.load()
        load_ms = (time.perf_counter() - t0) * 1e3
        facts_all = sum(1 for _k, _s, p in warm._state_rows(wm.FACT_PREFIX)
                        if isinstance(p, dict) and str(p.get("fact") or "").strip())
        kinds = Counter(k[0] for k in warm._items)
        with_vec = sum(1 for it in warm._items.values() if it.vector is not None)
        warm.ready = True
        unit = [0.0] * wm.DIMENSIONS
        unit[0] = 1.0
        search, got = _median_ms(lambda: warm.search("coffee or tea", vector=unit), n)
        print(f"warm.items       facts before {facts_all} after {kinds.get(wm.FACT, 0)}; "
              f"asks {kinds.get(wm.ASKED, 0)}; pages {kinds.get(wm.PAGE, 0)}; "
              f"moments {kinds.get(wm.MOMENT, 0)}; with a kept vector {with_vec}; "
              f"load {load_ms:.0f} ms")
        print(f"warm.search      after  {search:8.2f} ms ({len(got)} lines)")
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
