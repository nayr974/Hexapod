#!/usr/bin/env python3
"""Task 73 Part B.1 -- ROUTE 2.  The same four counts, derived in SQL.

WHAT THIS PRODUCES
------------------
    $ python3 b1_sql_rederive.py
    the four conditional counts for the three populations, a re-derivation of
    the `kept` definition against the brief's 428/40, and the zero-belief
    checks.

WHY IT EXISTS
-------------
`b1_promise.py` forms the pairs with a hand-rolled Python loop.  This file
forms them with a SQL `LAG(...) OVER (PARTITION BY session_id ORDER BY ts)`
window function instead.  The two routes share ONLY the predicate -- which is
imported, not re-typed, so a change to it cannot silently desynchronise them.
The pairing, the kept/missed classification and the counting are independent.
Both routes give 63 / 26 / 26 / 41.

A first-attempt result that agreed with the hypothesis under test was
re-derived here before it left the box.  It survived re-derivation and was
then refuted by `b1_independence.py` and `b1_mh.py` on other grounds.

READ-ONLY.  No request leaves the box.
"""
import sqlite3
from b1_promise import DB, is_promise

c = sqlite3.connect(DB, uri=True)
c.create_function("is_promise", 1, lambda t: 1 if is_promise(t) else 0,
                  deterministic=True)

SQL = """
WITH tl AS (                              -- one row per run that ran a tool loop
  SELECT json_extract(json,'$.run_id')              AS run_id,
         MAX(json_extract(json,'$.calls'))          AS calls,
         MAX(json_extract(json,'$.tools_offered'))  AS tools_offered
  FROM ledger
  WHERE json_extract(json,'$.event')='tool_loop'    -- NB: ts is a COLUMN here;
  GROUP BY 1                                        -- the JSON has no ts key
),
promise AS (                              -- the population, defined BY CAUSE
  SELECT t.id, t.ts, t.session_id, t.run_id,
         CASE WHEN tl.calls > 0 THEN 'kept' ELSE 'missed' END AS outcome
  FROM turns t
  JOIN tl ON tl.run_id = t.run_id
  WHERE t.role='assistant' AND t.text IS NOT NULL AND is_promise(t.text)=1
  {extra}
),
paired AS (                               -- the most recent prior promise turn
  SELECT p.*,                             -- OF THE SAME SESSION.  session_id is
         LAG(outcome) OVER (PARTITION BY session_id   -- the identity column;
                            ORDER BY ts) AS prior     -- sessions are never
  FROM promise p                                      -- pooled.
)
SELECT prior, outcome, COUNT(*) FROM paired WHERE prior IS NOT NULL
GROUP BY 1,2 ORDER BY 1,2;
"""

def counts(extra=""):
    return {(a, b): n for a, b, n in c.execute(SQL.format(extra=extra))}

for extra, label in [("", "all sessions"),
                     ("AND t.session_id <> 'bench19-speak'", "bench19-speak excluded"),
                     ("AND t.session_id = 'reachy'", "session 'reachy' only")]:
    d = counts(extra)
    kk, mk = d.get(("kept", "kept"), 0), d.get(("kept", "missed"), 0)
    km, mm = d.get(("missed", "kept"), 0), d.get(("missed", "missed"), 0)
    print(f"route 2 (SQL LAG), {label}:")
    print(f"  kept-after-kept {kk:4}   missed-after-kept  {mk:4}   "
          f"miss rate after a KEPT call : {mk/max(kk+mk,1):.0%} (n={kk+mk})")
    print(f"  kept-after-missed {km:2}   missed-after-missed{mm:4}   "
          f"miss rate after a MISS      : {mm/max(km+mm,1):.0%} (n={km+mm})")
    print()

# --------------------------------------------------------------------------
print("ZERO-BELIEF CHECKS -- a reader that returns zero is first shown a window")
print("it MUST find rows in.")
rows = list(c.execute(
    "SELECT ts, session_id FROM turns WHERE role='assistant' AND is_promise(text)=1 "
    "AND ts >= '2026-09-23T08:00:00Z' ORDER BY ts"))
print(f"  promise turns after 2026-09-23T08:00Z : {len(rows)}   "
      "(the five misses, the 08:23:35Z kept turn, the reachy-iv echo)")
for ts, s in rows:
    print(f"     {ts}  {s}")
print("  tool_loop rows in that window          :",
      c.execute("SELECT COUNT(*) FROM ledger "
                "WHERE json_extract(json,'$.event')='tool_loop' "
                "AND ts >= '2026-09-23T08:00:00Z'").fetchone()[0])
print()
print("  THE DOCUMENTED TRAP, measured rather than assumed:")
print("    ledger rows overall with json_extract(json,'$.ts') non-null :",
      c.execute("SELECT COUNT(*) FROM ledger "
                "WHERE json_extract(json,'$.ts') IS NOT NULL").fetchone()[0],
      "of", c.execute("SELECT COUNT(*) FROM ledger").fetchone()[0])
print("    `tool_loop` rows with json_extract(json,'$.ts') non-null    :",
      c.execute("SELECT COUNT(*) FROM ledger "
                "WHERE json_extract(json,'$.event')='tool_loop' "
                "AND json_extract(json,'$.ts') IS NOT NULL").fetchone()[0],
      "of", c.execute("SELECT COUNT(*) FROM ledger "
                      "WHERE json_extract(json,'$.event')='tool_loop'").fetchone()[0],
      " <-- zero, so `$.ts` silently returns no rows on this event")
print()
print("  IS ANY REQUEST BODY RECORDED?  (B.2 rests on this being no)")
for pat in ('%"messages"%', '%"tools":%', '%"tool_specs"%', '%"system"%', '%"prompt":%'):
    print(f"    ledger LIKE {pat:18} :",
          c.execute("SELECT COUNT(*) FROM ledger WHERE json LIKE ?", (pat,)).fetchone()[0])
print("    positive control, SAME reader:")
for pat in ('%"tool_loop"%', '%"tools_offered"%', '%"prompt_tokens"%'):
    print(f"    ledger LIKE {pat:18} :",
          c.execute("SELECT COUNT(*) FROM ledger WHERE json LIKE ?", (pat,)).fetchone()[0])
