#!/usr/bin/env python3
"""Task 50 Part E -- READ ONLY. Sizes the residual: how often does a voice
turn's submit land inside a describe's front-end window?

Every figure carries n, population, span and its query. Row-derived rates are
LOWER BOUNDS: a filtered describe writes no sev_event row.
"""
import json, os, sqlite3, sys
from datetime import datetime, timezone

DB = os.path.expanduser('~/.local/share/hexapod/hexapod.db')
C = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
C.row_factory = sqlite3.Row

SPANS = [('A  detector live', '2026-09-19T05:34:06Z'),
         ('B  960 change',    '2026-09-19T20:07:57Z')]

def t(s):
    if s is None: return None
    s = s.replace('Z', '+00:00')
    return datetime.fromisoformat(s).timestamp()

# ---------------- describes with rows -----------------------------------
Q_SEV = ("select json from ledger where source='perception' "
         "and json_extract(json,'$.event')='sev_event' and ts >= ? order by id")
Q_TURN = ("select id, ts, run_id, speaker, substr(coalesce(text,''),1,40) tx "
          "from turns where source='voice' and role='user' and ts >= ? order by id")
Q_GW = ("select json from ledger where source='model_gateway' and ts >= ? order by id")
Q_TICK = ("select ts, json from ledger where source='perception' "
          "and json_extract(json,'$.event')='tick_summary' and ts >= ? order by id")

FIT = lambda nf: 835.0 + 108.0 * nf          # Part C fit, at 960

def load(cut):
    sev = []
    for (j,) in C.execute(Q_SEV, (cut,)):
        d = json.loads(j)
        st = d.get('started_at')
        if not st: continue
        clip = d.get('clip') or {}
        sev.append({'t0': t(st), 'nf': clip.get('frames'), 'wh': tuple(clip.get('wh') or ()),
                    'call_ms': d.get('call_ms'), 'at': d.get('at')})
    gw = {}
    for (j,) in C.execute(Q_GW, (cut,)):
        d = json.loads(j)
        if isinstance(d, str): d = json.loads(d)   # model_gateway rows are double-encoded
        tg = d.get('tags') or {}
        if tg.get('consumer') != 'turn': continue
        rid = tg.get('run_id')
        end = t(d['ts']); sub = end - (d.get('total_ms') or 0)/1000.0
        gw.setdefault(rid, []).append({'burst': tg.get('burst'), 'submit': sub, 'end': end,
                                       'ttft': d.get('ttft_ms'), 'session': tg.get('session'),
                                       'prompt': d.get('prompt_tokens'), 'ts': d['ts']})
    turns = [dict(r) for r in C.execute(Q_TURN, (cut,))]
    return sev, gw, turns

def described_total(cut):
    """Sum the stage's own `described` across process lifetimes (counters are
    cumulative and reset on restart -- a decrease is a restart)."""
    tot, prev, segs, rows = 0, None, 0, 0
    first_in_span = None
    for ts, j in C.execute(Q_TICK, (cut,)):
        sc = (json.loads(j).get('stage_counters') or {}).get('sev') or {}
        v = sc.get('described')
        if v is None: continue
        rows += 1
        if prev is None or v < prev:
            segs += 1
            if prev is not None: tot += prev
            if first_in_span is None: first_in_span = v   # carried in from before the cut
        prev = v
    if prev is not None: tot += prev
    return tot, segs, rows, first_in_span

for name, cut in SPANS:
    sev, gw, turns = load(cut)
    span_h = (t('2026-09-19T20:40:00Z') - t(cut)) / 3600.0
    print('=' * 72)
    print('SPAN %s  since %s   (%.2f h wall to 20:40Z)' % (name, cut, span_h))
    shapes = {}
    for s in sev: shapes[(s['nf'], s['wh'])] = shapes.get((s['nf'], s['wh']), 0) + 1
    print('  sev_event rows n=%d   shapes(frames,wh): %s' % (len(sev), shapes))

    dt, segs, ntick, _ = described_total(cut)
    print('  stage counter `described` summed over %d process segment(s) from %d tick_summary rows: %d'
          % (segs, ntick, dt))
    mult = dt / len(sev) if sev else float('nan')
    print('  MULTIPLIER described/sev_event rows = %d/%d = %.2f x' % (dt, len(sev), mult))

    # first calls only
    firsts = []
    for r in turns:
        cand = [c for c in (gw.get(r['run_id']) or []) if c['burst'] == '1']
        if not cand: continue
        c0 = sorted(cand, key=lambda x: x['submit'])[0]
        firsts.append((r, c0))
    print('  voice user turns n=%d ; with a burst="1" gateway row n=%d'
          % (len(turns), len(firsts)))

    for label, admit in (('fit 835+108*frames', None), ('flat 1.9 s', 1900.0)):
        wins = []
        for s in sev:
            a = admit if admit is not None else FIT(s['nf'] or 8)
            wins.append((s['t0'], s['t0'] + a/1000.0))
        hit, miss = [], []
        for r, c0 in firsts:
            if any(w0 <= c0['submit'] <= w1 for w0, w1 in wins): hit.append((r, c0))
            else: miss.append((r, c0))
        n = len(firsts)
        print('  -- window = %-20s  collisions %d/%d = %.2f %% (ROW-DERIVED LOWER BOUND)'
              % (label, len(hit), n, 100.0*len(hit)/n if n else 0))
        print('     corrected for filtered describes (x%.2f): ~%.1f %%  [INFERRED]'
              % (mult, 100.0*len(hit)/n*mult if n else 0))
        def q(v, p):
            v = sorted(v)
            if not v: return None
            k = min(len(v)-1, int(round(p*(len(v)-1))))
            return v[k]
        for tag, grp in (('colliding', hit), ('other', miss)):
            tt = [c['ttft'] for _, c in grp if c['ttft'] is not None]
            print('     TTFT %-9s n=%d  p50=%s  p90=%s  max=%s  mean=%s' % (
                tag, len(tt),
                ('%.0f ms' % q(tt,0.5)) if tt else '-',
                ('%.0f ms' % q(tt,0.9)) if tt else '-',
                ('%.0f ms' % max(tt)) if tt else '-',
                ('%.0f ms' % (sum(tt)/len(tt))) if tt else '-'))
        if admit is None:
            for r, c in hit:
                print('       HIT run=%s %s ttft=%s  "%s"' % (r['run_id'], c['ts'], c['ttft'], r['tx']))
