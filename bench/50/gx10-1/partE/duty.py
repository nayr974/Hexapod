#!/usr/bin/env python3
"""Task 50 Part E -- READ ONLY. The duty-cycle sizing, which does NOT depend on
rows: describes/hour comes from the stage's own `described` counter."""
import json, os, sqlite3
from datetime import datetime, timezone

DB = os.path.expanduser('~/.local/share/hexapod/hexapod.db')
C = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
def t(s): return datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
def hr(s): return s[:13]

END = '2026-09-19T20:40:00Z'
SPANS = [('A detector live','2026-09-19T05:34:06Z'), ('B 960 change','2026-09-19T20:07:57Z')]

# per-hour describes from tick_summary deltas (counter resets handled)
ticks = list(C.execute("select ts, json from ledger where source='perception' "
    "and json_extract(json,'$.event')='tick_summary' order by id"))
per_hour_desc, prev = {}, None
tick_secs = {}
for ts, j in ticks:
    d = json.loads(j)
    v = ((d.get('stage_counters') or {}).get('sev') or {}).get('described')
    if v is None: continue
    if prev is not None and v >= prev[1]:
        per_hour_desc[hr(ts)] = per_hour_desc.get(hr(ts), 0) + (v - prev[1])
        tick_secs[hr(ts)] = tick_secs.get(hr(ts), 0.0) + (t(ts) - t(prev[0]))
    prev = (ts, v)

rows_h = {}
for (ts,) in C.execute("select ts from ledger where source='perception' "
    "and json_extract(json,'$.event')='sev_event'"):
    rows_h[hr(ts)] = rows_h.get(hr(ts), 0) + 1
turns_h = {}
for (ts,) in C.execute("select ts from turns where source='voice' and role='user'"):
    turns_h[hr(ts)] = turns_h.get(hr(ts), 0) + 1

print('hour(UTC)  voice_turns  sev_rows  described  covered_s  desc/h')
tot = {}
for h in sorted(set(list(per_hour_desc)+list(turns_h))):
    if h < '2026-09-19T05': continue
    cs = tick_secs.get(h, 0.0)
    print('%s      %4d     %5d     %6d     %6.0f   %7.1f' % (
        h, turns_h.get(h,0), rows_h.get(h,0), per_hour_desc.get(h,0), cs,
        per_hour_desc.get(h,0)/(cs/3600.0) if cs > 60 else 0))

print()
for name, cut in SPANS:
    hs = [h for h in sorted(per_hour_desc) if h >= hr(cut) and h <= hr(END)]
    act = [h for h in hs if turns_h.get(h,0) > 0]
    for label, sel in (('ALL hours in span', hs), ('ACTIVE hours only (>=1 voice turn)', act)):
        D = sum(per_hour_desc.get(h,0) for h in sel)
        R = sum(rows_h.get(h,0) for h in sel)
        T = sum(turns_h.get(h,0) for h in sel)
        S = sum(tick_secs.get(h,0.0) for h in sel)
        if S < 60: continue
        print('%-14s %-36s hours=%2d covered=%.2f h  described=%d (%.1f/h)  sev_rows=%d (%.1f/h)  voice_turns=%d (%.1f/h)'
              % (name, label, len(sel), S/3600.0, D, D/(S/3600.0), R, R/(S/3600.0), T, T/(S/3600.0)))
        for w, wl in ((1.699,'8f fit 1.699s'), (1.900,'flat 1.9s'), (1.375,'5f fit 1.375s')):
            duty_all = D*w/S
            duty_row = R*w/S
            print('     window %-16s duty(all describes)=%.2f %%  duty(rows only)=%.2f %%  -> turns/h affected(all)=%.2f'
                  % (wl, 100*duty_all, 100*duty_row, duty_all*T/(S/3600.0)))
    print()
