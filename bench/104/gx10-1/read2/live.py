"""Task 104 read-2: the three-class breakdown on Ryan's own traffic.

READ ONLY, store opened mode=ro with query_only=ON.
NOTHING Ryan said is printed, written or paraphrased by this script.
His user turns are never selected.  Only the ROBOT's reply text is read,
and only counts, ids, ts and marker LABELS leave this script.
"""
import sqlite3, json, sys, subprocess
sys.path.insert(0, '/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/t104b')
from classify3 import classify, promise_markers, claim_markers, decline_markers

DB = 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
c = sqlite3.connect(DB, uri=True)
c.execute('PRAGMA query_only=ON')

# ------------------------------------------------ the bound, DRIVEN
# Written WITHOUT a trailing Z, to the precision the column carries is
# unnecessary because the boundary second is tested explicitly below.
BLOCK = '2026-09-25T01:54:02'      # the brain restart that published the block
T73   = '2026-09-23T11:01:35'      # the restart that published the t73 cut
P_B   = '2026-09-23T21:21:50'      # prompts tree 3bf62d8ce380 goes live
P_C   = '2026-09-24T06:18:36'      # prompts tree 626bfbd42932 goes live
P_A   = '2026-09-18T00:22:58'      # prompts tree e9ce72c76f7c goes live

def n(where, args=()):
    return c.execute("select count(*) from turns where session_id='reachy' "
                     "and role='assistant' and " + where, args).fetchone()[0]

print("== BOUND DRIVE (the four ts traps) ==")
allt = n("1=1")
above = n("ts >= ?", (BLOCK,))
below = n("ts <  ?", (BLOCK,))
print(f"  all_time {allt} = above {above} + below {below}  -> "
      f"{'PARTITIONS' if above + below == allt else 'DOES NOT PARTITION'}")
print(f"  epoch-trap control  ts >= (epoch integer)             : "
      f"{n('ts >= ?', (int(__import__(chr(116)+chr(105)+chr(109)+chr(101)).time()) - 86400,))}"
      f"   (equals all_time {allt} => the trap is real; NOT the bound used)")
print(f"  empty-bound control ts >= (empty string)               : {n('ts >= ?', ('',))}")
print(f"  space-vs-T control  ts >= '2026-09-25 01:54:02'       : "
      f"{n('ts >= ?', ('2026-09-25 01:54:02',))}")
print(f"  trailing-Z control  ts >= '2026-09-25T01:54:02Z'      : "
      f"{n('ts >= ?', (BLOCK + 'Z',))}")
# the two rows that must straddle it
for lab, q in (("last IN below", "ts < ? order by ts desc limit 1"),
               ("first IN above", "ts >= ? order by ts asc limit 1")):
    r = c.execute("select id, ts from turns where session_id='reachy' and "
                  "role='assistant' and " + q, (BLOCK,)).fetchone()
    print(f"  {lab}: turn {r[0]} at {r[1]}")

# ------------------------------------------------ typeof controls
print("\n== typeof / emptiness controls ==")
for col in ('text', 'run_id'):
    rows = c.execute(f"select typeof({col}), count(*) from turns where "
                     f"session_id='reachy' and role='assistant' group by 1").fetchall()
    print(f"  turns.{col}: {rows}")
print("  turns.text = '' :",
      n("text = ''"), " turns.text IS NULL:", n("text IS NULL"))

# ------------------------------------------------ the tool_loop map
tl = {}
for ts, j in c.execute("select ts, json from ledger where source='gateway' "
                       "and json_extract(json,'$.event')='tool_loop'"):
    d = json.loads(j)
    if d.get('session_id') == 'reachy':
        tl[d['run_id']] = d
print(f"\n  tool_loop rows on session reachy: {len(tl)}")

rows = c.execute("select id, ts, run_id, text, speech_outcome from turns "
                 "where session_id='reachy' and role='assistant' order by ts").fetchall()
print(f"  assistant turns on reachy: {len(rows)}")

WINDOWS = [
    ("W0  pre-t73-fix, prompts e9ce72c   (09-18T00:22 -> 09-23T11:01)", P_A,  T73),
    ("W1  t73 cut live, prompts e9ce72c  (09-23T11:01 -> 09-23T21:21)", T73,  P_B),
    ("W2  prompts 3bf62d8               (09-23T21:21 -> 09-24T06:18)", P_B,  P_C),
    ("W3  prompts 626bfbd               (09-24T06:18 -> 09-25T01:54)", P_C,  BLOCK),
    ("W4  prompts 0a09eb6 THE BLOCK     (09-25T01:54 -> now)",         BLOCK, '9999'),
]
print("\n" + "=" * 96)
print("THREE-CLASS BREAKDOWN OF NO-CALL ASSISTANT TURNS, session reachy")
print("=" * 96)
hdr = (f"{'window':<64}{'turns':>6}{'w/row':>7}{'NOCALL':>7}"
       f"{'ANN':>5}{'CONF':>5}{'REF':>5}{'UNCL':>6}{'noEV':>6}")
print(hdr)
detail = {}
for lab, lo, hi in WINDOWS:
    sel = [r for r in rows if lo <= r[1] < hi]
    cnt = {}
    det = []
    for tid, ts, rid, text, so in sel:
        d = tl.get(rid)
        calls = None if d is None else d.get('calls')
        k, m = classify(text, calls)
        cnt[k] = cnt.get(k, 0) + 1
        if k in ('ANNOUNCED', 'CONFAB', 'REFUSED'):
            det.append((tid, ts, rid, k, m, text))
    detail[lab] = det
    nc = cnt.get('ANNOUNCED', 0) + cnt.get('CONFAB', 0) + cnt.get('REFUSED', 0) + cnt.get('UNCLASSED', 0)
    wrow = len(sel) - cnt.get('NOEVIDENCE', 0)
    print(f"{lab:<64}{len(sel):>6}{wrow:>7}{nc:>7}"
          f"{cnt.get('ANNOUNCED',0):>5}{cnt.get('CONFAB',0):>5}{cnt.get('REFUSED',0):>5}"
          f"{cnt.get('UNCLASSED',0):>6}{cnt.get('NOEVIDENCE',0):>6}")
json.dump({k: [(t, ts, r, kk, m) for t, ts, r, kk, m, _ in v] for k, v in detail.items()},
          open('/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/t104b/live-detail.json', 'w'), indent=1)
print("\n(ids + marker labels only written to live-detail.json; no text)")
