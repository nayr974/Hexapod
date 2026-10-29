#!/usr/bin/env python3
"""TASK 306 arm A' second route: re-derive the twenty without reusing the
selector, and bound what the SCREEN MISSED.

Route A is bench/300/select_verdict_twenty.py (regex screen, tier split,
stride). Route B here is deliberately different in both halves:

  B1 THE STRIDE, by independent arithmetic rather than by rerunning the loop:
     for want2 from len(T1), the tier-2 indices are enumerated and asserted to
     begin at 0 and end at N2-1 (the property the rule claims: tier 2's first
     and last row are both taken).

  B2 WHAT THE SCREEN MISSED, which a re-run of the same regex cannot tell.
     A WIDER pool is built in SQL with bare `LIKE` over `lower(text)` -- no
     letter boundaries, no adverb slot, no `stand behind` exclusion -- for
     every seed and shape word. That pool is a SUPERSET of screen S by
     construction, so `pool - S` is exactly the set the screen's narrowing
     threw away, and it is PRINTED rather than summarised: a screen is only
     auditable next to what it rejected.
"""
from __future__ import annotations

import json
import pathlib
import re
import sqlite3
import sys

WT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WT / "bench" / "300"))
import select_verdict_twenty as sel  # noqa: E402

doc = json.loads((WT / "bench" / "300" / "store-lines-verdicts.json").read_text())
items = doc["items"]
M = doc["population_rows"]

conn = sqlite3.connect(sel.DB, uri=True)
conn.row_factory = sqlite3.Row
pop = conn.execute(
    "SELECT id, ts, text FROM turns WHERE role='assistant' AND session_id='reachy'"
    " AND speech_outcome='spoken' AND spoken_ms>0 AND id<=? ORDER BY id ASC",
    (sel.FREEZE_MAX_ID,)).fetchall()
assert len(pop) == M, f"route B population {len(pop)} != route A {M}"
print(f"route B population agrees: M = {len(pop)}")

rows = [(r["id"], r["ts"], sel.clean(r["text"])) for r in pop]
t1_ids, t2_ids = [], []
for i, ts, c in rows:
    h = sel.screen_hits(c)
    if not h:
        continue
    (t1_ids if any(x["tier"] == 1 for x in h) else t2_ids).append(i)
print(f"route B tiers: T1 = {len(t1_ids)}, T2 = {len(t2_ids)},"
      f" S = {len(t1_ids) + len(t2_ids)}")

# ---- B1: the stride, by hand ----
n1, N2 = len(t1_ids), len(t2_ids)
want2 = 20 - n1
idx = [(k * (N2 - 1)) // (want2 - 1) for k in range(want2)]
assert idx[0] == 0, f"the rule claims tier 2's FIRST row; got index {idx[0]}"
assert idx[-1] == N2 - 1, f"the rule claims tier 2's LAST row; got {idx[-1]} of {N2-1}"
assert len(set(idx)) == want2, f"the stride collided: {idx}"
print(f"B1 stride indices (k*{N2-1})//{want2-1}: {idx}"
      f"  -- first 0, last {N2-1}, {len(set(idx))} distinct")
expect = sorted(t1_ids + [t2_ids[j] for j in idx])
got = sorted(i["id"] for i in items)
assert expect == got, f"ROUTE B DISAGREES\n B: {expect}\n A: {got}"
print(f"B1 OK: route B re-derives the SAME twenty ids: {got}")

# ---- B2: what the screen rejected ----
WIDE = ["like", "likes", "liked", "love", "loved", "hate", "hated", "favourite",
        "favorite", "prefer", "preference", "preferred", "stand", "rather",
        "better", "worse", "best", "worst", "enjoy", "enjoyed", "dislike",
        "adore", "loathe", "despise"]
where = " OR ".join(f"lower(text) LIKE '%{w}%'" for w in WIDE)
pool = {r["id"] for r in conn.execute(
    "SELECT id FROM turns WHERE role='assistant' AND session_id='reachy'"
    " AND speech_outcome='spoken' AND spoken_ms>0 AND id<=? AND (" + where + ")",
    (sel.FREEZE_MAX_ID,))}
conn.close()
S = set(t1_ids) | set(t2_ids)
assert S <= pool, f"screen S is NOT inside the wide pool: {sorted(S - pool)}"
rejected = sorted(pool - S)
print(f"\nB2 wide LIKE pool over {len(WIDE)} bare words: {len(pool)} of {M}"
      f" ({100.0*len(pool)/M:.1f}%); screen S keeps {len(S)},"
      f" REJECTS {len(rejected)} ({100.0*len(rejected)/M:.1f}% of M)")
print("B2 the screen's narrowing is the gap between those two numbers."
      " A sample of what it rejected, every 40th, with the bare word that"
      " put it in the pool:")
by_id = {i: c for i, _ts, c in rows}
bare = re.compile(r"(?i)\b(" + "|".join(WIDE) + r")")
for j in range(0, len(rejected), 40):
    rid = rejected[j]
    c = by_id[rid]
    m = bare.search(c)
    a = max(0, m.start() - 55) if m else 0
    b = min(len(c), m.end() + 55) if m else 120
    print(f"  {rid} [{m.group(1) if m else '?'}] ...{c[a:b].replace(chr(10),' ')}...")
print("\nROUTE B COMPLETE")
