#!/usr/bin/env python3
"""Task 50 Part F -- READ ONLY.  The hold, sized on both sides.

THE PROPOSED DESIGN.  The SEV stage holds EVERY describe -- motion and low-fire
alike -- for N seconds after any voice turn on the `reachy` session.  A describe
whose start falls in some [turn_ts, turn_ts + N] never happens.

Everything below reuses Part E's definitions unchanged so the numbers sit on the
same axis:
  * span      2026-09-19T05:34:06Z (detector live) .. 2026-09-19T20:40:00Z
  * describes with rows : ledger.source='perception', json.event='sev_event',
                          start = json.started_at
  * front-end window    : Part C's fit, 835 + 108*frames ms, and the flat 1.9 s
                          that Part E led with (8 frames -> 1.699 s)
  * first calls         : ledger.source='model_gateway' (rows are DOUBLE-encoded
                          JSON), tags.consumer='turn', tags.burst='1', joined by
                          run_id to turns(source='voice', role='user'),
                          submit = ts - total_ms
  * active hours        : UTC hours holding at least one such voice turn
  * describes ATTEMPTED : the stage's own `described` counter out of
                          tick_summary.stage_counters.sev, summed across process
                          segments (a decrease is a restart)
Nothing is re-derived differently.  The one thing Part E did not need and this
part does is the HOLD ANCHOR -- see ANCHOR below.
"""
import json, os, sqlite3
from datetime import datetime

DB = os.path.expanduser('~/.local/share/hexapod/hexapod.db')
C = sqlite3.connect('file:%s?mode=ro' % DB, uri=True); C.row_factory = sqlite3.Row
def t(s): return datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()
def hb(s): return s[:13]

CUT, END = '2026-09-19T05:34:06Z', '2026-09-19T20:40:00Z'
NS = [30.0, 60.0, 120.0]
FIT = lambda nf: 835.0 + 108.0 * (nf or 8)      # Part C fit at 960, ms
WINDOWS = [('flat 1.9 s (Part E headline)', None), ('fit 835+108*frames', 'fit')]
SLOW_MS = 1000.0                                 # Part E's slow-turn ceiling

# ---------------------------------------------------------------- rows ------
SEV = []
for (j,) in C.execute("select json from ledger where source='perception' and "
                      "json_extract(json,'$.event')='sev_event' order by id"):
    d = json.loads(j)
    st = d.get('started_at')
    if not st: continue
    if not (CUT <= st <= END): continue
    clip = d.get('clip') or {}
    SEV.append({'t0': t(st), 'iso': st, 'nf': clip.get('frames'),
                'wh': tuple(clip.get('wh') or ()), 'fired': (d.get('interval') or {}).get('fired_at')})
SEV.sort(key=lambda s: s['t0'])

GW = {}
for (j,) in C.execute("select json from ledger where source='model_gateway' order by id"):
    d = json.loads(j)
    if isinstance(d, str): d = json.loads(d)       # model_gateway rows double-encoded
    tg = d.get('tags') or {}
    if tg.get('consumer') != 'turn' or tg.get('burst') != '1': continue
    GW.setdefault(tg.get('run_id'), []).append(
        {'submit': t(d['ts']) - (d.get('total_ms') or 0)/1000.0,
         'ttft': d.get('ttft_ms'), 'ts': d['ts'], 'session': tg.get('session')})

TURNS = []
for r in C.execute("select id, ts, session_id, run_id, substr(coalesce(text,''),1,40) tx "
                   "from turns where source='voice' and role='user' and ts >= ? and ts <= ? "
                   "order by id", (CUT, END)):
    g = GW.get(r['run_id'])
    if not g: continue
    g = sorted(g, key=lambda x: x['submit'])
    TURNS.append({'id': r['id'], 'ts': r['ts'], 'tau': t(r['ts']), 'run': r['run_id'],
                  'tx': r['tx'], 'sess': r['session_id'],
                  'submit': g[0]['submit'], 'ttft': g[0]['ttft'], 'gw_ts': g[0]['ts']})
TURNS.sort(key=lambda x: x['tau'])

# ---------------------------------------------- describes attempted ---------
per_hour_desc, tick_iv, prev = {}, [], None
for ts, j in C.execute("select ts, json from ledger where source='perception' and "
                       "json_extract(json,'$.event')='tick_summary' order by id"):
    sc = (json.loads(j).get('stage_counters') or {}).get('sev') or {}
    v = sc.get('described')
    if v is None: continue
    if prev is not None and v >= prev[1] and CUT <= prev[0] and ts <= END:
        # the END cut matters: this DB is LIVE and has grown since Part E ran at
        # 20:40Z.  Without it the active-hour coverage and the `described` total
        # drift away from Part E's and the two parts stop sitting on one axis.
        per_hour_desc[hb(ts)] = per_hour_desc.get(hb(ts), 0) + (v - prev[1])
        tick_iv.append((t(prev[0]), t(ts), v - prev[1], hb(ts)))
    prev = (ts, v)

ACTIVE = sorted({hb(x['ts']) for x in TURNS})
COV = sum(b - a for a, b, _, h in tick_iv if h in ACTIVE)
D_ACT = sum(d for _, _, d, h in tick_iv if h in ACTIVE)
SEV_ACT = [s for s in SEV if hb(s['iso']) in ACTIVE]
MULT = D_ACT / len(SEV_ACT)

print('Part F / hold.py   box gx10-1, UTC (this box\'s own `date -u`).  READ ONLY.')
print('span %s .. %s' % (CUT, END))
print('ACTIVE HOURS %s  (n=%d)' % (ACTIVE, len(ACTIVE)))
print('  coverage %.2f h | describes ATTEMPTED (stage counter) %d (%.1f/h) | sev_event ROWS %d (%.1f/h)'
      % (COV/3600, D_ACT, D_ACT/(COV/3600), len(SEV_ACT), len(SEV_ACT)/(COV/3600)))
print('  first calls n=%d (%.1f/h) ; sessions %s'
      % (len(TURNS), len(TURNS)/(COV/3600), sorted({x['sess'] for x in TURNS})))
print('  FILTERED MULTIPLIER attempted/rows = %d/%d = %.2f x  (Part E\'s, unchanged)'
      % (D_ACT, len(SEV_ACT), MULT))
slow = [x for x in TURNS if (x['ttft'] or 0) > SLOW_MS]
print('  slow turns (first-call ttft > %.0f ms), Part E\'s ceiling population: %d/%d'
      % (SLOW_MS, len(slow), len(TURNS)))
print('  turn ts vs its own submit: median %.3f s before submit (min %.3f, max %.3f)'
      % (sorted(x['submit']-x['tau'] for x in TURNS)[len(TURNS)//2],
         min(x['submit']-x['tau'] for x in TURNS), max(x['submit']-x['tau'] for x in TURNS)))
print()

# ------------------------------------------------------- interval algebra ---
def union(iv):
    iv = sorted(iv); out = []
    for a, b in iv:
        if out and a <= out[-1][1]: out[-1] = (out[-1][0], max(out[-1][1], b))
        else: out.append((a, b))
    return out

def minus(seg, U):
    """seg (a,b) minus a sorted disjoint union U -> list of leftover segments."""
    a, b = seg; out = []
    for u0, u1 in U:
        if u1 <= a: continue
        if u0 >= b: break
        if u0 > a: out.append((a, min(u0, b)))
        a = max(a, u1)
        if a >= b: return out
    if a < b: out.append((a, b))
    return out

def covered(seg, U):
    a, b = seg; tot = 0.0
    for u0, u1 in U:
        lo, hi = max(a, u0), min(b, u1)
        if hi > lo: tot += hi - lo
    return tot

ANCH = [x['tau'] for x in TURNS]
print('ANCHOR: the hold fires on a voice turn\'s OWN `turns` row ts.  That row is')
print('written when the utterance has already ended, so a turn is never protected by')
print('its own hold -- only by the previous one.  This is the same signal Part C')
print('measured as 2.6 s behind first voiced frame, so the hold inherits that lag and')
print('nothing here claims otherwise.  Anchor set = the %d voice user turns above.' % len(ANCH))
print()

for wlabel, wkind in WINDOWS:
    print('=' * 78)
    print('WINDOW = %s' % wlabel)
    wins = [(s['t0'], s['t0'] + (FIT(s['nf'])/1000.0 if wkind == 'fit' else 1.9)) for s in SEV]
    Wmax = max(b - a for a, b in wins)

    # --- baseline, Part E reproduced -------------------------------------
    base_hit = [x for x in TURNS if any(a <= x['submit'] <= b for a, b in wins)]
    print('  BASELINE (no hold), Part E reproduced: %d/%d = %.2f %% row-derived'
          % (len(base_hit), len(TURNS), 100.0*len(base_hit)/len(TURNS)))
    print('    ceiling from slow turns: %d/%d = %.1f %%' % (len(slow), len(TURNS), 100.0*len(slow)/len(TURNS)))

    for N in NS:
        U = union([(a, a + N) for a in ANCH])
        # (1a) row-derived survivors: a rowed describe that the hold would NOT
        #      have suppressed, whose front end still covers a first call.
        surv = [w for w, s in zip(wins, SEV) if not any(u0 <= s['t0'] <= u1 for u0, u1 in U)]
        hit = [x for x in TURNS if any(a <= x['submit'] <= b for a, b in surv)]
        # (1b) the opportunity window: can ANY describe, rowed or not, still
        #      collide with this turn?  Empty -> zero by construction.
        opp, opp_len = [], {}
        for x in TURNS:
            seg = (x['submit'] - Wmax, x['submit'])
            left = minus(seg, U)
            L = sum(b - a for a, b in left)
            opp_len[x['id']] = L
            if L > 0: opp.append(x)
        ceil_turns = [x for x in slow if opp_len[x['id']] > 0]
        print('  -- N = %3.0f s' % N)
        print('     describes suppressed among the ROWED ones: %d/%d ; survivors %d'
              % (len(SEV)-len(surv), len(SEV), len(surv)))
        print('     (1) FLOOR  row-derived collisions   %2d/%d = %5.2f %%   (was %.2f %%)'
              % (len(hit), len(TURNS), 100.0*len(hit)/len(TURNS), 100.0*len(base_hit)/len(TURNS)))
        print('     (1) CEILING slow turns that can still collide  %2d/%d = %5.2f %%   (was %.1f %%)'
              % (len(ceil_turns), len(TURNS), 100.0*len(ceil_turns)/len(TURNS), 100.0*len(slow)/len(TURNS)))
        print('     turns with NO opportunity window at all (zero by construction): %d/%d = %.1f %%'
              % (len(TURNS)-len(opp), len(TURNS), 100.0*(len(TURNS)-len(opp))/len(TURNS)))
        print('     turns that keep one: %d ; residual window median %.2f s of %.2f s'
              % (len(opp), sorted(opp_len[x['id']] for x in opp)[len(opp)//2] if opp else 0.0, Wmax))
        if wkind is None:
            for x in base_hit:
                gap = None
                pri = [a for a in ANCH if a < x['tau']]
                if pri: gap = x['tau'] - max(pri)
                keeps = any(a <= x['submit'] <= b for a, b in surv)
                print('       was-HIT %s ttft=%7.1f gap_to_prev=%s -> %s  "%s"'
                      % (x['ts'][11:23], x['ttft'] or -1,
                         ('%8.2f s' % gap) if gap is not None else '   none ',
                         'STILL COLLIDES' if keeps else 'suppressed', x['tx']))
    print()

# --------------------------------------------------------------- the cost ---
print('=' * 78)
print('(3) THE COST -- describes the hold would have SUPPRESSED, in active hours.')
print('    Two independent bases, reported separately and NOT averaged:')
print('      A. rowed describes inside the hold, x the filtered multiplier %.2f' % MULT)
print('         -> converts LEDGER ROWS (survivors of the salience filter) into')
print('            describes ATTEMPTED.  Assumes rowed and filtered describes are')
print('            distributed the same way around his speech.  They need not be.')
print('      B. the `described` counter itself, apportioned over each tick_summary')
print('         interval by the fraction of that interval the hold covers.')
print('         -> describes ATTEMPTED directly, no multiplier, but uniform inside')
print('            each ~60 s interval, which is the same order as N.')
print()
for N in NS:
    U = union([(a, a + N) for a in ANCH])
    # coverage inside active hours, measured against the tick intervals so the
    # denominator is the time the stage was actually observed running
    cov_hold = sum(covered((a, b), U) for a, b, _, h in tick_iv if h in ACTIVE)
    rowed_in = [s for s in SEV_ACT if any(u0 <= s['t0'] <= u1 for u0, u1 in U)]
    A = len(rowed_in) * MULT
    B = sum(d * (covered((a, b), U) / (b - a)) for a, b, d, h in tick_iv if h in ACTIVE and b > a)
    print('  N = %3.0f s   hold covers %.0f s of the %.0f s observed in active hours = %.1f %%'
          % (N, cov_hold, COV, 100.0*cov_hold/COV))
    print('     A  rowed describes inside the hold %d/%d rows = %.1f %% of rows'
          % (len(rowed_in), len(SEV_ACT), 100.0*len(rowed_in)/len(SEV_ACT)))
    print('        -> ATTEMPTED suppressed  %.0f  = %.1f /h  = %.1f %% of the %d attempted'
          % (A, A/(COV/3600), 100.0*A/D_ACT, D_ACT))
    print('     B  counter-apportioned      %.0f  = %.1f /h  = %.1f %% of the %d attempted'
          % (B, B/(COV/3600), 100.0*B/D_ACT, D_ACT))
print()
# -------------------------------------------------- the two framings meet ---
print('=' * 78)
print('(2)-vs-(1): WHERE THE TWO FRAMINGS DISAGREE, and why.')
print('  Framing (2) counts turns the hold PROTECTS and assumes every turn is')
print('  equally likely to collide.  Framing (1) uses the joint distribution the')
print('  rows actually carry.  Split the rowed collisions by protection status:')
wins19 = [(s_['t0'], s_['t0'] + 1.9) for s_ in SEV]
base_hit = [x for x in TURNS if any(a <= x['submit'] <= b for a, b in wins19)]
for N in NS:
    U = union([(a, a + N) for a in ANCH])
    prot, openr = [], []
    for x in TURNS:
        seg = (x['submit'] - 1.9, x['submit'])
        (prot if sum(b-a for a, b in minus(seg, U)) <= 0 else openr).append(x)
    ph = [x for x in prot if x in base_hit]; oh = [x for x in openr if x in base_hit]
    print('  N=%3.0f s  protected n=%2d, of which collided (no hold) %d = %5.1f %%'
          % (N, len(prot), len(ph), 100.0*len(ph)/len(prot) if prot else 0))
    print('           openers   n=%2d, of which collided (no hold) %d = %5.1f %%'
          % (len(openr), len(oh), 100.0*len(oh)/len(openr) if openr else 0))
    print('           -> a turn the hold does NOT protect was %s more likely to have'
          % (('%.1f x' % ((len(oh)/len(openr))/(len(ph)/len(prot)))) if ph and prot and openr else 'infinitely'))
    print('              collided than one it does.  n on the numerator is %d and %d.'
          % (len(oh), len(ph)))
    print('           naive (2)-style prediction of the new floor: %.2f %% x (1 - %.3f) = %.2f %%'
          % (100.0*len(base_hit)/len(TURNS), len(prot)/len(TURNS),
             100.0*len(base_hit)/len(TURNS)*(1-len(prot)/len(TURNS))))
    surv = [w for w, s_ in zip(wins19, SEV) if not any(u0 <= s_['t0'] <= u1 for u0, u1 in U)]
    act = [x for x in TURNS if any(a <= x['submit'] <= b for a, b in surv)]
    print('           what the rows give:                          %.2f %%' % (100.0*len(act)/len(TURNS)))
print()

# ------------------------------------------------ by-eye verification -------
print('=' * 78)
print('BY-EYE CHECK.  Every rowed describe the hold suppresses at N=30 s, printed')
print('with the anchor turn that suppresses it, so the claim can be read against')
print('rows rather than trusted from a count.')
U30 = union([(a, a + 30.0) for a in ANCH])
for s_ in SEV:
    hits = [x for x in TURNS if x['tau'] <= s_['t0'] <= x['tau'] + 30.0]
    if not hits: continue
    a = max(hits, key=lambda x: x['tau'])
    print('   describe started_at=%s  fired_at=%s' % (s_['iso'], s_['fired']))
    print('     anchored by turn id=%d ts=%s  (describe is %.2f s after it)  "%s"'
          % (a['id'], a['ts'], s_['t0'] - a['tau'], a['tx']))
print()

print('  For scale: the EXISTING speech yield (`skipped_speech`, sev.py:1793-1798)')
sk = {}
prev = None
for ts, j in C.execute("select ts, json from ledger where source='perception' and "
                       "json_extract(json,'$.event')='tick_summary' order by id"):
    sc = (json.loads(j).get('stage_counters') or {}).get('sev') or {}
    v = sc.get('skipped_speech')
    if v is None: continue
    if prev is not None and v >= prev[1]:
        sk[hb(ts)] = sk.get(hb(ts), 0) + (v - prev[1])
    prev = (ts, v)
S_ACT = sum(sk.get(h, 0) for h in ACTIVE)
print('  dropped %d clips in the same active hours (%.1f /h), against %d attempted.'
      % (S_ACT, S_ACT/(COV/3600), D_ACT))
print('  That gate is `gist.SpeechProbe.busy()` (gist.py:293-330): it refuses while a')
print('  `runs` row is QUEUED/STREAMING inside a 900 s lookback, and while ANY assistant')
print('  turn younger than UNSPOKEN_GRACE_S=120 s (gist.py:180) still has a NULL')
print('  speech_outcome.  It is a WHILE-BUSY gate, not a FOR-N-SECONDS hold -- it')
print('  clears the moment speech_outcome is written -- but it already blanks part of')
print('  the time the proposal would blank.  So every cost figure above is the')
print('  MARGINAL cost on top of that gate, which is the number the design decision')
print('  needs, and it is also why rowed describes are DEPLETED inside the hold window')
print('  relative to its share of the clock.')

# ------------------------------------------------------------- summary -----
print()
print('=' * 78)
print('SUMMARY TABLE -- benefit and cost side by side, flat 1.9 s window.')
print('  The range is Part E\'s and the reason is Part E\'s, restated:')
print('    FLOOR   = row-derived.  A describe that the salience filter dropped writes')
print('              no sev_event row, so a collision with one is invisible here.')
print('    CEILING = first calls that were slow at all.  A collision costs the same')
print('              engine work whether the clip was filtered or not, so it cannot')
print('              hide inside a fast turn.  Under the hold the ceiling carries a')
print('              second condition: a slow turn whose opportunity window the hold')
print('              has emptied cannot have collided with ANY describe, rowed or not.')
print()
print('  %-10s %-16s %-16s %-14s %-14s' % ('N', 'collisions', 'turns/h affected',
                                           'suppressed/h', 'of all describes'))
tph = len(TURNS)/(COV/3600)
wins19 = [(s_['t0'], s_['t0'] + 1.9) for s_ in SEV]
base_hit = [x for x in TURNS if any(a <= x['submit'] <= b for a, b in wins19)]
print('  %-10s %-16s %-16s %-14s %-14s'
      % ('none', '%d-%d/79 = %.1f-%.1f %%' % (len(base_hit), len(slow),
         100.0*len(base_hit)/79, 100.0*len(slow)/79),
         '%.2f - %.2f' % (len(base_hit)/79*tph, len(slow)/79*tph), '0', '0 %'))
for N in NS:
    U = union([(a, a + N) for a in ANCH])
    surv = [w for w, s_ in zip(wins19, SEV) if not any(u0 <= s_['t0'] <= u1 for u0, u1 in U)]
    hit = [x for x in TURNS if any(a <= x['submit'] <= b for a, b in surv)]
    opp = [x for x in TURNS if sum(b-a for a, b in minus((x['submit']-1.9, x['submit']), U)) > 0]
    ce = [x for x in slow if x in opp]
    rowed_in = [s_ for s_ in SEV_ACT if any(u0 <= s_['t0'] <= u1 for u0, u1 in U)]
    A = len(rowed_in) * MULT
    B = sum(d * (covered((a, b), U) / (b - a)) for a, b, d, h in tick_iv if h in ACTIVE and b > a)
    print('  %-10s %-16s %-16s %-14s %-14s'
          % ('%.0f s' % N,
             '%d-%d/79 = %.1f-%.1f %%' % (len(hit), len(ce), 100.0*len(hit)/79, 100.0*len(ce)/79),
             '%.2f - %.2f' % (len(hit)/79*tph, len(ce)/79*tph),
             '%.0f - %.0f' % (min(A, B)/(COV/3600), max(A, B)/(COV/3600)),
             '%.1f - %.1f %%' % (100.0*min(A, B)/D_ACT, 100.0*max(A, B)/D_ACT)))
print()
print('  n behind every cell: 79 first calls, 7 rowed collisions, 20 slow turns,')
print('  232 sev_event rows, 1378 describes attempted, 4.64 h of active time.')

# ------------------------------------------------- variant: spoken anchors --
print()
print('=' * 78)
print('VARIANT: anchor the hold on everything SPOKEN in the room -- his voice turns')
print('plus the robot\'s replies that were spoken or cut.  This is the strongest form')
print('of the design and it can only raise protection.  (Excluded: 9 cancelled, 1')
print('silent and 9 null-outcome assistant rows, and 7 brain-written role=user')
print('camera-presence/impulse rows that nobody said out loud.)  The anchor is the')
print('assistant ROW ts, not the end of its audio, so this understates protection.')
AN2 = list(ANCH)
n_as = 0
for r in C.execute("select ts from turns where session_id='reachy' and role='assistant' "
                   "and speech_outcome in ('spoken','cut') and ts >= ? and ts <= ? order by id",
                   (CUT, END)):
    AN2.append(t(r['ts'])); n_as += 1
AN2.sort()
print('  anchors n=%d (%d voice user turns + %d spoken/cut assistant turns)' % (len(AN2), len(ANCH), n_as))
for N in NS:
    U = union([(a, a + N) for a in AN2])
    surv = [w for w, s_ in zip(wins19, SEV) if not any(u0 <= s_['t0'] <= u1 for u0, u1 in U)]
    hit = [x for x in TURNS if any(a <= x['submit'] <= b for a, b in surv)]
    opp = [x for x in TURNS if sum(b-a for a, b in minus((x['submit']-1.9, x['submit']), U)) > 0]
    ce = [x for x in slow if x in opp]
    rowed_in = [s_ for s_ in SEV_ACT if any(u0 <= s_['t0'] <= u1 for u0, u1 in U)]
    A = len(rowed_in)*MULT
    B = sum(d*(covered((a, b), U)/(b-a)) for a, b, d, h in tick_iv if h in ACTIVE and b > a)
    cov_hold = sum(covered((a, b), U) for a, b, _, h in tick_iv if h in ACTIVE)
    print('  N=%3.0f s  collisions %d-%d/79 = %.1f-%.1f %% | zero-by-construction %d/79'
          ' | hold covers %.1f %% of active time | suppressed %.0f-%.0f /h = %.1f-%.1f %% of describes'
          % (N, len(hit), len(ce), 100.0*len(hit)/79, 100.0*len(ce)/79, 79-len(opp),
             100.0*cov_hold/COV, min(A, B)/(COV/3600), max(A, B)/(COV/3600),
             100.0*min(A, B)/D_ACT, 100.0*max(A, B)/D_ACT))
