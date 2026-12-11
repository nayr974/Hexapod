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
  recall.about  BRIEF 941: `recall_memory(about=<him>)`'s read (`lookup`,
              his facts, `his_subject_cards`), `cards` alone and the
              findings' page index: before, every page row whole; after,
              the index rows (`pages.standing_index`/`page_index`).
  turns       BRIEF 942 (b1): the warm turn matrix's load and `nearest`:
              before, every `embeddings` row; after, standing turns only;
              and how many of each k are superseded turns.
  vec0        BRIEF 942 (b2): recall's vec0 k-nearest: before, `embeddings`;
              after, the standing side table (`turn_vectors_standing`).
  goals.*     BRIEF 943 (d): each split row (mind.goals, mind.asked,
              mind.taste): its bytes whole against standing, and its
              turn-side read before (the whole row) and after (the standing
              row, `mind.standing.<row>`), alternating.
  warm       the warm memory's per-turn search over its matrix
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


def _recall_about(store, n: int) -> None:
    """BRIEF 941 (the page split): `recall_memory(about=<him>)`'s read as the
    tool awaits it (`mind_pages.lookup`, then `_recall_him`'s `read`: his
    facts and `his_subject_cards`) and the findings' page index, old (every
    page row whole, `all_pages`) against new (the index rows), alternating,
    the same store, no engine call, no ledger row written (mode=ro)."""
    from collections import Counter

    from brain.context import findings
    from brain.tools import memory

    from mind import interests, page_cards, pages

    def old_cards(query: str) -> list[str]:
        """`his_subject_cards` before 941: every page row decoded whole."""
        want = memory._terms(query)
        scored = []
        for page in pages.all_pages(store):
            if (page.get("kind") != interests.KIND_SUBJECT or page.get("forgotten")
                    or page.get("merged_into") or not page_cards.has_card(page)):
                continue
            gist = page_cards.gist_of(page)
            score = len(want & memory._terms(f"{page.get('name')} {gist} {page.get('summary')}"))
            if want and not score:
                continue
            scored.append((score, float(page.get("charge") or 0.0), gist))
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [g for _, _, g in scored[:memory.HIS_SUBJECT_CARDS]]

    def old_page_index() -> int:
        """`findings._page_index` before 941: the finding members, page by page."""
        return sum(1 for p in pages.all_pages(store) for m in pages.members(p)
                   if str(m.get("kind") or "") == pages.K_FINDING)

    query = "what does he drink coffee or tea"

    def about(cards):
        def call():
            pages.lookup(store, "Ryan")
            lines = memory._recall_facts(store, query, "Ryan", None, Counter())
            return lines + cards(query)
        return call

    held = store.read_sql("SELECT count(*), coalesce(sum(length(json)), 0) FROM state "
                          "WHERE key >= ? AND key < ?",
                          (pages.INDEX_PREFIX, pages.INDEX_PREFIX[:-1] + "/"))[0]
    print(f"pages.index      {held[0]} index rows, {held[1]} bytes"
          + ("   (none held: run tools/catch_up_941_page_index.py --apply first)"
             if not held[0] else ""))
    for name, old_fn, new_fn in (
            ("recall.about", about(old_cards), about(lambda q: memory.his_subject_cards(store, q))),
            ("cards", lambda: old_cards(query), lambda: memory.his_subject_cards(store, query)),
            ("findings.pages", old_page_index, lambda: findings._page_index(store))):
        t_old, t_new = [], []
        got_old = got_new = None
        for i in range(2 * n):
            t0 = time.perf_counter()
            if i % 2 == 0:
                got_old = old_fn()
                t_old.append((time.perf_counter() - t0) * 1e3)
            else:
                got_new = new_fn()
                t_new.append((time.perf_counter() - t0) * 1e3)
        print(f"{name:16} before {statistics.median(t_old):8.2f} ms ({_size(got_old)})   "
              f"after {statistics.median(t_new):8.2f} ms ({_size(got_new)})")


def _turn_matrix(store, n: int) -> None:
    """BRIEF 942 (b1): quick recall's warm turn matrix, old (every
    `embeddings` row, `_TURNS_SQL`) against new (standing turns only,
    `_STANDING_TURNS_SQL`): each load once, then `nearest` alternating on a
    fixed unit vector (no embed), and how many superseded turns each returns
    in its k."""
    from brain.context import warm_memory as wm

    dead = {int(r[0]) for r in store.read_sql(wm._DEAD_TURNS_SQL)}
    old, new = wm.TurnMatrix(), wm.TurnMatrix()
    old_sql = wm._STANDING_TURNS_SQL
    t0 = time.perf_counter()
    wm._STANDING_TURNS_SQL = wm._TURNS_SQL
    try:
        old.load(store)
    finally:
        wm._STANDING_TURNS_SQL = old_sql
    old_ms = (time.perf_counter() - t0) * 1e3
    old._dropped.clear()
    t0 = time.perf_counter()
    new.load(store)
    new_ms = (time.perf_counter() - t0) * 1e3
    print(f"turns.load       before {old_ms:8.2f} ms ({old.size} rows)   "
          f"after {new_ms:8.2f} ms ({new.size} rows); superseded turns {len(dead)}")
    unit = [0.0] * wm.DIMENSIONS
    unit[0] = 1.0
    k = 12
    t_old, t_new = [], []
    got_old = got_new = []
    for i in range(2 * n):
        t0 = time.perf_counter()
        if i % 2 == 0:
            got_old = old.nearest(unit, k)
            t_old.append((time.perf_counter() - t0) * 1e3)
        else:
            got_new = new.nearest(unit, k)
            t_new.append((time.perf_counter() - t0) * 1e3)

    def dead_in(got) -> int:
        return sum(1 for h in got if h["source_table"] == "turns" and h["source_id"] in dead)

    print(f"turns.nearest    before {statistics.median(t_old):8.2f} ms "
          f"({dead_in(got_old)} of {k} superseded)   after {statistics.median(t_new):8.2f} ms "
          f"({dead_in(got_new)} of {k} superseded)")


def _vec0_leg(store, n: int) -> None:
    """BRIEF 942 (b2): recall's vec0 k-nearest (the leg before the warm
    matrix loads), old (`embeddings`, every turn's vector) against new
    (`recall._standing_nearest`: `turn_vectors_standing`, migration 0035),
    alternating, on a fixed unit vector (no embed), and how many of each k
    are superseded turns."""
    from brain.context import recall
    from brain.context import warm_memory as wm

    dead = {int(r[0]) for r in store.read_sql(wm._DEAD_TURNS_SQL)}
    try:
        side = store.read_sql(f"SELECT count(*) FROM {recall.STANDING_VECTORS}")[0][0]
    except Exception:  # noqa: BLE001 - a store before 0035
        side = None
    print(f"vec0.side        {side} rows"
          + ("   (absent or empty: run tools/catch_up_942_turn_vectors.py --apply; "
             "the new leg reads embeddings until then)" if not side else ""))
    unit = [0.0] * wm.DIMENSIONS
    unit[0] = 1.0
    k = 12
    t_old, t_new = [], []
    got_old = got_new = []
    for i in range(2 * n):
        t0 = time.perf_counter()
        if i % 2 == 0:
            got_old = store.query("embeddings", where={"embedding": unit}, limit=k)
            t_old.append((time.perf_counter() - t0) * 1e3)
        else:
            got_new = recall._standing_nearest(store, unit, k)
            t_new.append((time.perf_counter() - t0) * 1e3)

    def dead_in(got) -> int:
        return sum(1 for h in got if int(h["source_id"]) in dead)

    print(f"vec0.nearest     before {statistics.median(t_old):8.2f} ms "
          f"({dead_in(got_old)} of {k} superseded)   after {statistics.median(t_new):8.2f} ms "
          f"({dead_in(got_new)} of {k} superseded)")


def _ledger_leg(store, n: int) -> None:
    """BRIEF 942 (b3): recall's ledger leg (`recall._ledger_fts_leg`) as it
    reads now, the index rows a withdrawn fact still holds (what
    `tools/catch_up_942_withdrawn_facts.py` removes; 0 after it), and how many
    of the leg's k are a withdrawn fact's or a withdrawal row. The old shape
    is the same leg before the catch-up: run once before, once after."""
    from brain.context import recall

    held = store.read_sql(
        "SELECT count(*) FROM ledger_recall_fts f JOIN ledger l ON l.id = f.rowid "
        "WHERE f.ledger_recall_fts MATCH 'fact' AND json_extract(l.json, '$.event') IN "
        "('fact.retracted', 'fact.superseded')")[0][0]
    query = "what does he drink coffee or tea"
    took, got = _median_ms(lambda: recall._ledger_fts_leg(store, query, 12), n)
    ids = [h.source_id for h in got]
    rows = {int(r["id"]): r.get("json") or {} for r in store.query("ledger", where={"id": ids})} \
        if ids else {}
    withdrawn = sum(1 for j in rows.values() if isinstance(j, dict) and j.get("event") in
                    recall.FACT_WITHDRAWAL_EVENTS)
    print(f"ledger.leg       {took:8.2f} ms ({len(got)} hits, {withdrawn} withdrawal rows); "
          f"withdrawal rows still indexed {held}")


def _standing_reads(store):
    """BRIEF 943 (d): each split row's turn-side read, `(name, whole key,
    standing key, old read, new read)`: old the whole row as the turn read
    it before 943 (d), new the standing row."""
    from mind import asked, goals, taste

    return [
        ("goals", goals.STATE, goals.STANDING_STATE,
         lambda: goals.load(store), lambda: goals.load_standing(store)),
        ("asked", asked.STATE, asked.STANDING_STATE,
         lambda: asked.load(store), lambda: asked.load_standing(store)),
        ("taste", taste.STATE, taste.STANDING_STATE,
         lambda: taste.load(store), lambda: taste.load_standing(store)),
    ]


def _standing_rows(store, n: int) -> None:
    """BRIEF 943 (d) (the rows split as 941 split the pages): each row's
    bytes, standing against whole, and its turn-side read old (the whole row)
    against new (the standing row), alternating, the same store (mode=ro),
    no engine call."""
    import json

    from mind.common import read_state

    def size(row) -> int:
        return len(json.dumps(row, ensure_ascii=False)) if row is not None else 0

    for name, whole_key, standing_key, old_fn, new_fn in _standing_reads(store):
        whole, standing = read_state(store, whole_key), read_state(store, standing_key)
        print(f"{name}.bytes{'':<6} whole {size(whole)} standing {size(standing)}"
              + ("   (none held: run tools/catch_up_943d_standing.py --apply first)"
                 if standing is None else ""))
        t_old, t_new = [], []
        for i in range(2 * n):
            fn, into = (old_fn, t_old) if i % 2 == 0 else (new_fn, t_new)
            t0 = time.perf_counter()
            fn()
            into.append((time.perf_counter() - t0) * 1e3)
        print(f"{name + '.read':16} before {statistics.median(t_old):8.2f} ms   "
              f"after {statistics.median(t_new):8.2f} ms")


def _size(got) -> int:
    return got if isinstance(got, int) else len(got or ())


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

        _recall_about(store, n)
        _turn_matrix(store, n)
        _vec0_leg(store, n)
        _ledger_leg(store, n)
        _standing_rows(store, n)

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
