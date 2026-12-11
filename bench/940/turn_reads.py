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

        #: LIKE FOR LIKE, INTERLEAVED (940 rider): the first cut of this
        #: bench timed the bare LIKE query "before" against the whole of
        #: `all_pages` (its per-row page build too) "after", each in its own
        #: block of n on a busy box. Now each shape is the same work both
        #: sides, the old and new calls alternate, and the plan is printed.
        hi = pages.STATE_PREFIX[:-1] + chr(ord(pages.STATE_PREFIX[-1]) + 1)
        like_w = {"key": {"like": f"{pages.STATE_PREFIX}%"}}
        range_w = {"key": {">=": pages.STATE_PREFIX, "<": hi}}

        def old_all_pages():
            """`all_pages` before 940: the same body over the LIKE read."""
            out = []
            for row in store.query("state", where=like_w, order="key"):
                key, payload = str(row.get("key") or ""), row.get("json")
                if isinstance(payload, dict) and key.startswith(pages.STATE_PREFIX):
                    page = pages.empty_page(key[len(pages.STATE_PREFIX):])
                    page.update(payload)
                    out.append(page)
            return out

        for name, old_fn, new_fn in (
                ("pages.query", lambda: store.query("state", where=like_w, order="key"),
                 lambda: store.query("state", where=range_w, order="key")),
                ("pages.all", old_all_pages, lambda: pages.all_pages(store))):
            t_old, t_new = [], []
            for i in range(2 * n):
                fn, into = (old_fn, t_old) if i % 2 == 0 else (new_fn, t_new)
                t0 = time.perf_counter()
                got = fn()
                into.append((time.perf_counter() - t0) * 1e3)
            print(f"{name:16} before {statistics.median(t_old):8.2f} ms   "
                  f"after {statistics.median(t_new):8.2f} ms ({len(got)} rows)")
        #: WHERE THE TIME GOES: the rows' bytes, the bare SQLite read (no
        #: JSON decode), and the store's read (decode included).
        size = store.read_sql("SELECT count(*), sum(length(json)), max(length(json)) "
                              "FROM state WHERE key >= ? AND key < ?",
                              (pages.STATE_PREFIX, hi))[0]
        raw, _rows = _median_ms(lambda: store.read_sql(
            "SELECT key, json FROM state WHERE key >= ? AND key < ? ORDER BY key",
            (pages.STATE_PREFIX, hi)), n)
        print(f"pages.bytes      {size[0]} rows, {size[1]} bytes, largest {size[2]}; "
              f"bare SQLite read {raw:.2f} ms (no JSON decode)")
        for label, sql, params in (
                ("like", "SELECT * FROM state WHERE key LIKE ? ORDER BY key",
                 (f"{pages.STATE_PREFIX}%",)),
                ("range", "SELECT * FROM state WHERE key >= ? AND key < ? ORDER BY key",
                 (pages.STATE_PREFIX, hi))):
            plan = " | ".join(str(r[3]) for r in store.read_sql(
                "EXPLAIN QUERY PLAN " + sql, params))
            print(f"pages.plan.{label:6} {plan}")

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
