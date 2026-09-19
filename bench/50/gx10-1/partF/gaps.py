#!/usr/bin/env python3
"""Task 50 Part F -- READ ONLY.  Framing (2): how Ryan's conversation is spaced.

The hold protects a voice turn iff the PREVIOUS voice turn is within N seconds,
because the previous turn's hold is still standing when this one arrives.  So
the fraction of turns with an inter-turn gap <= N is the hold's coverage from
the turn side, and the remainder -- the openers after a silence longer than N --
are the collisions that survive.

Population and span are Part E's, unchanged:
  cut  2026-09-19T05:34:06Z (detector live)   END 2026-09-19T20:40:00Z
  turns: source='voice' AND role='user'       (all 79 are session_id='reachy';
         verified by query, the session filter is a no-op inside this span)
"""
import json, os, sqlite3
from datetime import datetime

DB = os.path.expanduser('~/.local/share/hexapod/hexapod.db')
C = sqlite3.connect('file:%s?mode=ro' % DB, uri=True); C.row_factory = sqlite3.Row
def t(s): return datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()

CUT, END = '2026-09-19T05:34:06Z', '2026-09-19T20:40:00Z'
NS = [30.0, 60.0, 120.0]

Q = ("select id, ts, session_id, run_id, substr(coalesce(text,''),1,44) tx "
     "from turns where source='voice' and role='user' and ts >= ? and ts <= ? order by id")
# The variant anchor set.  NOT "every reachy turn": seven role='user' rows in
# this span have source NULL and are brain-written camera-presence wakes and an
# impulse ("[camera-presence] Ryan just arrived ..."), which nobody spoke, and
# nine assistant rows are `cancelled` plus one `silent`, which the robot did not
# say out loud.  The anchor set is what was actually SPOKEN in the room:
# user voice turns, plus assistant turns whose speech_outcome is spoken or cut.
QA = ("select id, ts, role, speech_outcome, substr(coalesce(text,''),1,44) tx from turns "
      "where session_id='reachy' and ts >= ? and ts <= ? and ("
      "  (role='user' and source='voice')"
      "  or (role='assistant' and speech_outcome in ('spoken','cut'))) order by id")

def qs(v, p):
    v = sorted(v)
    return None if not v else v[min(len(v)-1, int(round(p*(len(v)-1))))]

print('Part F / gaps.py  -- box gx10-1, UTC (date -u).  READ ONLY.')
print('span %s .. %s' % (CUT, END))
print()

rows = [dict(r) for r in C.execute(Q, (CUT, END))]
print('voice user turns n=%d ; sessions present: %s'
      % (len(rows), sorted({r['session_id'] for r in rows})))

gaps = []
for i in range(1, len(rows)):
    gaps.append((t(rows[i]['ts']) - t(rows[i-1]['ts']), rows[i], rows[i-1]))
g = [x[0] for x in gaps]
print('inter-turn gaps n=%d  (the first turn of the span has no predecessor and is'
      ' an opener by definition -- counted as unprotected in the fractions below)' % len(g))
print()
print('  quantiles of the gap to the previous voice user turn (seconds):')
for p in (.05, .10, .25, .50, .75, .90, .95, 1.0):
    print('     p%-4s %10.2f s' % (int(p*100), qs(g, p)))
print('     min   %10.2f s    mean %10.2f s' % (min(g), sum(g)/len(g)))
print()
BINS = [0, 1, 2, 3, 5, 10, 20, 30, 45, 60, 90, 120, 300, 900, 3600, 10**9]
print('  histogram of inter-turn gaps (n=%d):' % len(g))
cum = 0
for a, b in zip(BINS, BINS[1:]):
    k = sum(1 for v in g if a <= v < b)
    cum += k
    if k or a < 200:
        print('     [%6s, %6s) s  %3d  %5.1f %%   cum %3d  %5.1f %%'
              % (a, b if b < 10**8 else 'inf', k, 100.0*k/len(g), cum, 100.0*cum/len(g)))
print()
print('  THE THREE N VALUES, read off the same series.')
print('  "protected" = this turn arrived within N s of the previous voice user turn,')
print('  so the previous turn\'s hold was still standing when it spoke.')
n_all = len(rows)
for N in NS:
    prot = sum(1 for v in g if v <= N)
    print('     N=%3.0f s : protected %2d/%d = %5.1f %%  |  openers (survive) %2d/%d = %5.1f %%'
          % (N, prot, n_all, 100.0*prot/n_all, n_all-prot, n_all, 100.0*(n_all-prot)/n_all))
print('  (denominator is all %d turns; the span\'s first turn is in the opener count)' % n_all)
print()

print('  THE SHAPE IS BIMODAL AND THE REASON IS TASK 47.  The gateway commits a')
print('  partial on a 0.35 s trailing window, so one spoken utterance can write')
print('  several `turns` rows seconds apart.  Read by eye from the rows:')
short = [x for x in gaps if x[0] <= 5.0]
print('  gaps <= 5 s: n=%d.  The first eight, with both texts:' % len(short))
for v, cur, prev in short[:8]:
    print('     %6.2f s  %s "%s"  ->  %s "%s"'
          % (v, prev['ts'][11:23], prev['tx'], cur['ts'][11:23], cur['tx']))
print()
same = sum(1 for v, cur, prev in short if cur['tx'][:16] and cur['tx'][:16] == prev['tx'][:16])
print('  of those %d short gaps, %d have a predecessor whose first 16 characters are'
      ' identical -- i.e. the same utterance re-committed.' % (len(short), same))
print()

print('  UTTERANCE-LEVEL gaps: collapse any run of turns separated by <= 5 s into one')
print('  utterance, then measure gaps between utterances.  This is the conservative')
print('  read -- it removes the re-fires that flatter the hold.')
utt = [rows[0]]
for v, cur, prev in gaps:
    if v > 5.0: utt.append(cur)
ug = [t(utt[i]['ts']) - t(utt[i-1]['ts']) for i in range(1, len(utt))]
print('     utterances n=%d ; gaps n=%d' % (len(utt), len(ug)))
for p in (.25, .50, .75, .90):
    print('     p%-4s %10.2f s' % (int(p*100), qs(ug, p)))
for N in NS:
    prot = sum(1 for v in ug if v <= N)
    print('     N=%3.0f s : utterances protected %2d/%d = %5.1f %%  |  openers %2d = %5.1f %%'
          % (N, prot, len(utt), 100.0*prot/len(utt), len(utt)-prot, 100.0*(len(utt)-prot)/len(utt)))
print()

print('  VARIANT: the hold anchored on everything SPOKEN in the room -- his voice')
print('  turns plus the robot\'s replies that were spoken or cut (52+7 of 78 assistant')
print('  rows; 9 cancelled, 1 silent and 9 null are excluded, and so are 7 brain-written')
print('  role=user camera-presence/impulse rows that nobody said).  Can only raise')
print('  protection.  The assistant anchor is its ROW ts, not the end of its speech,')
print('  so this variant is approximate in the direction of understating protection.')
arows = [dict(r) for r in C.execute(QA, (CUT, END))]
print('     rows n=%d (user %d, assistant %d)'
      % (len(arows), sum(1 for r in arows if r['role'] == 'user'),
         sum(1 for r in arows if r['role'] == 'assistant')))
atimes = [t(r['ts']) for r in arows]
for N in NS:
    prot = 0
    for r in rows:
        ts = t(r['ts'])
        if any(0 < ts - a <= N for a in atimes): prot += 1
    print('     N=%3.0f s : user turns protected %2d/%d = %5.1f %%'
          % (N, prot, n_all, 100.0*prot/n_all))
