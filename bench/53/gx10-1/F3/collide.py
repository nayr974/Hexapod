#!/usr/bin/env python3
"""Task 53 F.3 (step 3), gx10-1 -- THE COLLISION ARM.

THE QUESTION.  Does shipping tower output (video_embeds) instead of pixels make
Ryan's COLLIDING voice turn measurably better?  Step (2) measured the describe's
own prefill and found the vision tower inside it at ~190 ms.  That is a cost to
the describe.  This arm asks whether a voice turn that arrives WHILE the describe
is prefilling pays that 190 ms too.

THE PRE-REGISTERED PREDICTION, written before the arm ran:
  the WORST-CASE probe delay should be LARGER in the PIXEL arm, by of the order
  of 200 ms.  A worst case landing in the EMBEDS arm is evidence AGAINST the
  mechanism, and the first place to look then is `renderers/base.py:90`'s
  hardcoded single-worker ThreadPoolExecutor -- the embeds arm ships ~14 MB and
  pays a base64 decode plus torch.load in the API-server process.

SHAPE, inherited and not reinvented:
  LOAD  = SEV's production describe (`perception.sev` PROMPT, priority 1,
          enable_thinking False, max_tokens 256, temperature 0.2), the same body
          F.2 step (2) and C.4 used, streamed so its own first-token offset is
          measurable.  Two arms: `video_url` data-URI mp4 (PIXELS) and validated
          dict-form `video_embeds` from gx10-2's tower (EMBEDS).
  PROBE = task 49 Part D's probe verbatim in shape: bench/46/gx10-1/prompt.json's
          17,608-token stable prefix as the system message, a random 8-hex tag
          before a rotating tail so the user region is novel every call, the nine
          real tool specs, PRIORITY 0, thinking off, max_tokens 512,
          thinking_token_budget 21, streaming with usage.
  DELAY = the probe's send -> first content delta.  That is the voice turn's
          first token, and it is what Ryan's one-second bound is on.

WHEN THE PROBE IS FIRED.  A FIXED 0.30 s after the load's send, which is inside
the load's prefill in BOTH arms by F.2's own measured numbers taken on this
engine an hour earlier (pixels: admission 122-190 ms, prefill 1,529-1,561 ms;
embeds: admission 48-65 ms, prefill 1,343-1,372 ms).  A fixed lead is used
deliberately rather than task 49's reactive `num_requests_running >= 1` gate:
that gauge is now known to fire only AFTER prefill ends (the 2026-09-20
correction), so gating on it would put the probe in the load's DECODE, which is
the arm results 49 called "mid-prefill" and now calls mid-decode.  A fixed lead
is also the only way the probe's arrival time is identical in the two arms.

TWO WITNESSES PER TRIAL that the probe really did collide with the prefill:
  (a) probe send_off < the load's own first-token offset;
  (b) probe send_off < the poller's first `num_requests_running >= 1` sample,
      which by C.4 lands 174-190 ms BEFORE the load's first token -- i.e. the
      probe was sent before the load's prefill had ended.
Both are recorded per trial; a trial failing either is reported, not dropped
silently.

THE CONTAMINATED-ROW DETECTORS.  This engine carries ~2 requests a minute of
live background traffic the brain's runs/turns gate cannot see.  Unlike step (2)
there are TWO requests in each window on purpose, so:
  * queue / inference / prefill `_count` deltas must each be EXACTLY 2, and the
    row is not read until all three have reached 2 (the _sum counters only move
    when a request finishes);
  * `time_to_first_token_seconds_count` delta must be exactly 2;
  * `prompt_tokens_cached_total` delta must equal the PROBE's own usage
    cached_tokens exactly -- the load is cold and contributes 0, so any excess
    is somebody else's request.  This is the detector that caught step (2)'s
    bad row (it moved 14,400 while the request's own usage said 0);
  * on a PIXELS row `mm_cache_queries` must be 1 (positive control: a 0 means
    the request carried no video at all) and `hits` 0.  On an EMBEDS row both
    are 0 whether warm or not -- that test is EMPTY there -- so the load's own
    `usage.prompt_tokens_details.cached_tokens == 0` is the only warmth
    detector, and it is checked on every row of both arms.

THE ORDER IS COUNTERBALANCED, F.2's exactly: strict P,E alternation with clips
1,3,5 pixels-first and 2,4,6 embeds-first, so second use never falls entirely to
one arm.  Each clip reaches the PIXEL front end exactly once, which is the one
cold pass these six clips have.

Engine-direct on 127.0.0.1:18300.  Only `video_url` and validated dict-form
`video_embeds` are sent; no malformed payload of any kind (that is step (4)).
Nothing is started, stopped, restarted or edited.
"""
import base64, json, os, random, sqlite3, sys, threading, time, urllib.request
from datetime import datetime, timezone

BASE  = 'http://127.0.0.1:18300'
MODEL = 'qwen3.8-flash-next'
DB    = os.path.expanduser('~/.local/share/hexapod/hexapod.db')
WORK  = '/dev/shm/t53f3'
OUT   = '/home/ryan/Repos/Hexapod/bench/53/gx10-1/F3/F3-raw.json'
P46   = '/home/ryan/Repos/Hexapod/bench/46/gx10-1/'
BRAIN_LOG = '/home/ryan/.local/state/hexapod/log/brain.log'
LEAD_S = 0.30
N_BASE = 6

sys.path.insert(0, '/home/ryan/Repos/Hexapod/perception/src')
from perception.sev import PROMPT

SPEC = json.load(open(P46 + 'prompt.json'))
TOOLS = SPEC['tools']
assert len(TOOLS) == 9, len(TOOLS)

SUMS = {'q': 'vllm:request_queue_time_seconds',
        'i': 'vllm:request_inference_time_seconds',
        'p': 'vllm:request_prefill_time_seconds'}
CNTS = {'mmh': 'vllm:mm_cache_hits_total', 'mmq': 'vllm:mm_cache_queries_total',
        'ptc': 'vllm:prompt_tokens_cached_total'}
GAUGE = {'run': 'vllm:num_requests_running', 'wait': 'vllm:num_requests_waiting'}
TTFTN = 'vllm:time_to_first_token_seconds_count'


def utc():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'


def mget():
    """Exact-name matching.  A prefix match on `vllm:mm_cache_hits` also takes
    `_created` (the process start time, emitted second, last assignment wins),
    which read 0.0 on every row of task 50 Parts B-G for a night."""
    t = urllib.request.urlopen(BASE + '/metrics', timeout=10).read().decode()
    o, seen = {}, {}
    for l in t.splitlines():
        if l.startswith('#'):
            continue
        head, _, val = l.rpartition(' ')
        nm = head.split('{', 1)[0]
        for k, m in SUMS.items():
            if nm == m + '_sum':
                o[k + '_sum'] = float(val); seen[k + '_sum'] = seen.get(k + '_sum', 0) + 1
            if nm == m + '_count':
                o[k + '_cnt'] = float(val); seen[k + '_cnt'] = seen.get(k + '_cnt', 0) + 1
        for k, m in CNTS.items():
            if nm == m:
                o[k] = o.get(k, 0.0) + float(val)
        for k, m in GAUGE.items():
            if nm == m:
                o[k] = float(val)
        if nm == TTFTN:
            o['ttft_n'] = float(val); seen['ttft_n'] = seen.get('ttft_n', 0) + 1
    return o, seen


def parser_selftest():
    """A check is seen to fail before it is trusted."""
    o, seen = mget()
    need = ['q_sum', 'q_cnt', 'i_sum', 'i_cnt', 'p_sum', 'p_cnt',
            'mmh', 'mmq', 'ptc', 'run', 'wait', 'ttft_n']
    missing = [k for k in need if k not in o]
    dup = {k: v for k, v in seen.items() if v != 1}
    txt = urllib.request.urlopen(BASE + '/metrics', timeout=10).read().decode()
    created = [l for l in txt.splitlines()
               if l.startswith('vllm:request_prefill_time_seconds_created')]
    bad = bool(created) and any(abs(o['p_sum'] - float(c.rpartition(' ')[2])) < 1e-9
                                for c in created)
    return ({'values': o, 'series_matched_once': seen, 'missing': missing,
             'duplicate_series': dup, 'created_series_present': len(created),
             'p_sum_equals_a_created_value_BAD': bad},
            (not missing and not dup and not bad))


# ---------------- the quiet gate, C.4/F.2's, verbatim, strftime only --------
def q(sql, args=()):
    c = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    try:
        return c.execute(sql, args).fetchall()
    finally:
        c.close()


NEWEST = """with r as (select run_id, max(id) mid from runs where ts >= ? group by run_id)
            select runs.run_id, runs.state, runs.ts from runs join r on runs.id=r.mid
            where runs.state in (%s)"""


def gate():
    cut900 = q("select strftime('%Y-%m-%dT%H:%M:%SZ','now','-900 seconds')")[0][0]
    cut6h = q("select strftime('%Y-%m-%dT%H:%M:%SZ','now','-6 hours')")[0][0]
    cut24h = q("select strftime('%Y-%m-%dT%H:%M:%SZ','now','-24 hours')")[0][0]
    now = q("select strftime('%Y-%m-%dT%H:%M:%SZ','now')")[0][0]
    c1 = q(NEWEST % "'FINAL','SILENT','ABORTED','ERROR'", (cut6h,))
    c2 = q("select count(*) from runs where state in ('PENDING','STREAMING') and ts >= ?", (cut24h,))[0][0]
    c3 = q("select count(*) from runs where ts >= ?", (cut24h,))[0][0]
    live = q(NEWEST % "'PENDING','STREAMING'", (cut900,))
    recent = q("select ts,run_id,state from runs where ts >= ?", (cut900,))
    marks = {'max_run_id': q("select coalesce(max(id),0) from runs")[0][0],
             'max_turn_id': q("select coalesce(max(id),0) from turns")[0][0]}
    ctl = {'now_iso': now, 'cut900_iso': cut900,
           'CONTROL_A_newest_FINAL_family_6h': len(c1),
           'CONTROL_B_raw_PENDING_STREAMING_24h': c2,
           'CONTROL_C_runs_rows_24h': c3,
           'GATE_live_PENDING_STREAMING_900s': live,
           'runs_rows_in_last_900s': len(recent)}
    return (not live and not recent), ctl, marks


def intruded(marks):
    t = q("select ts,session_id from turns where id > ?", (marks['max_turn_id'],))
    r = q("select ts,run_id,state from runs where id > ?", (marks['max_run_id'],))
    if t:
        return 'turn appeared: %r' % (t[0],)
    if r:
        return 'runs row appeared: %r' % (r[0],)
    return None


def brain_turns():
    size = os.path.getsize(BRAIN_LOG)
    with open(BRAIN_LOG, 'rb') as f:
        f.seek(max(0, size - (1 << 20)))
        blob = f.read().decode('utf-8', 'replace')
    return sum(1 for l in blob.split('\n') if 'yield: ambient jobs held (first token' in l)


def wait_idle(limit=120.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < limit:
        m, _ = mget()
        if m.get('run', 1) == 0 and m.get('wait', 1) == 0:
            return True, m
        time.sleep(0.25)
    m, _ = mget()
    return False, m


# ---------------- one streamed call ----------------------------------------
def stream(body, t_ref, timeout=300.0):
    """Read to completion.  Times are offsets from t_ref, a shared monotonic
    origin, so the load and the probe are on one clock.  The stream is NOT
    aborted at the first token: an aborted request's contribution to the _sum
    and _count counters is not something this arm's detectors can assume, and
    the detectors are what keep the background traffic out."""
    d = json.dumps(body).encode()
    r = urllib.request.Request(BASE + '/v1/chat/completions', data=d,
                               headers={'Content-Type': 'application/json'})
    t_send = time.monotonic()
    out = {'send_off': t_send - t_ref, 'req_bytes': len(d), 'ttft_s': None,
           'usage': None, 'text': '', 'err': None, 'status': None,
           'first_off': None, 'done_off': None}
    try:
        resp = urllib.request.urlopen(r, timeout=timeout)
        out['status'] = resp.status
        out['headers_s'] = time.monotonic() - t_send
        last = None
        for raw in resp:
            off = time.monotonic() - t_send
            line = raw.decode('utf-8', 'replace').strip()
            if not line.startswith('data:'):
                continue
            p = line[5:].strip()
            if p == '[DONE]':
                break
            o = json.loads(p)
            if o.get('usage'):
                last = o['usage']
            for ch in o.get('choices') or []:
                dd = ch.get('delta') or {}
                if dd.get('content') or dd.get('reasoning_content') or dd.get('tool_calls'):
                    if out['ttft_s'] is None:
                        out['ttft_s'] = off
                        out['first_off'] = out['send_off'] + off
                    out['text'] += dd.get('content') or ''
        out['usage'] = last
        resp.close()
    except urllib.error.HTTPError as e:
        out['status'] = e.code
        out['err'] = 'HTTP %s' % e.code
        out['error_body'] = e.read().decode('utf-8', 'replace')[:1500]
    except Exception as e:
        out['err'] = '%s: %s' % (type(e).__name__, e)
    out['done_off'] = (t_send - t_ref) + (time.monotonic() - t_send)
    return out


# ---------------- bodies ----------------------------------------------------
clips = json.load(open(WORK + '/clips.json'))
tower = json.load(open(WORK + '/A-tower-checks.json'))
parts = {}
for n in clips:
    raw = open(clips[n]['path'], 'rb').read()
    parts[(n, 'pixels')] = {'type': 'video_url', 'video_url':
                            {'url': 'data:video/mp4;base64,' + base64.b64encode(raw).decode()}}
    parts[(n, 'embeds')] = {'type': 'video_embeds',
                            'video_embeds': json.load(open(WORK + '/parts/%s.json' % n))}


def load_body(part):
    """SEV's production describe, the body F.2 and C.4 used."""
    return {'model': MODEL, 'priority': 1,
            'chat_template_kwargs': {'enable_thinking': False},
            'max_tokens': 256, 'temperature': 0.2, 'stream': True,
            'stream_options': {'include_usage': True, 'continuous_usage_stats': True},
            'messages': [{'role': 'user', 'content': [part, {'type': 'text', 'text': PROMPT}]}]}


def probe_body(tail):
    """Task 49 Part D's probe, verbatim in shape.  PRIORITY 0."""
    return {'model': MODEL,
            'messages': [{'role': 'system', 'content': SPEC['prefix']},
                         {'role': 'user', 'content': tail}],
            'priority': 0, 'chat_template_kwargs': {'enable_thinking': False},
            'max_tokens': 512, 'thinking_token_budget': 21, 'tools': TOOLS,
            'stream': True,
            'stream_options': {'include_usage': True, 'continuous_usage_stats': True}}


class Poller(threading.Thread):
    """`num_requests_running` / `waiting` at ~15 ms for the life of one trial.
    It runs identically in BOTH arms and in the baseline, so its own scrape cost
    on the API server's asyncio loop is a constant, not a confound."""
    def __init__(self, t_ref):
        super().__init__(daemon=True)
        self.t_ref = t_ref
        self.samples = []
        self.stop = threading.Event()
        self.first_run_off = None

    def run(self):
        while not self.stop.is_set():
            try:
                m, _ = mget()
                off = time.monotonic() - self.t_ref
                self.samples.append((round(off, 4), m.get('run'), m.get('wait')))
                if m.get('run', 0) >= 1 and self.first_run_off is None:
                    self.first_run_off = off
            except Exception:
                pass
            self.stop.wait(0.01)

    def bracket(self, off):
        before = [s for s in self.samples if s[0] <= off]
        after = [s for s in self.samples if s[0] > off]
        return (before[-1] if before else None), (after[0] if after else None)

    def max_running(self):
        return max((s[1] for s in self.samples if s[1] is not None), default=None)


ORDER = [('pixels', 'f3-1-off054'), ('embeds', 'f3-2-off062'),
         ('pixels', 'f3-3-off070'), ('embeds', 'f3-4-off078'),
         ('pixels', 'f3-5-off086'), ('embeds', 'f3-6-off094'),
         ('pixels', 'f3-2-off062'), ('embeds', 'f3-1-off054'),
         ('pixels', 'f3-4-off078'), ('embeds', 'f3-3-off070'),
         ('pixels', 'f3-6-off094'), ('embeds', 'f3-5-off086')]

rng = random.Random(5303)

out = {'task': "53 F.3 step (3) gx10-1: the collision arm -- does shipping tower "
                "output make a COLLIDING voice turn better?",
       'prediction_registered_before_the_run':
           'WORST-CASE probe delay LARGER in the PIXEL arm, gap of order 200 ms. '
           'A worst case in the embeds arm is evidence AGAINST the mechanism.',
       'started': utc(), 'endpoint': BASE + '/v1/chat/completions', 'model': MODEL,
       'lead_s': LEAD_S,
       'definitions': {
           'probe_delay_ms': 'probe POST -> first content/tool delta of its stream '
                             '(the voice turn first token; Ryan bound is on this)',
           'load_ttft_ms': 'describe POST -> its own first delta',
           'ptc_excess': 'prompt_tokens_cached counter delta MINUS the probe own '
                         'usage cached_tokens; must be 0 (the load is cold)'},
       'clips': clips, 'tower': tower, 'order': ORDER,
       'baseline': [], 'rows': []}

st, st_ok = parser_selftest()
out['parser_selftest'] = st
print('PARSER SELFTEST', 'OK' if st_ok else 'FAILED',
      json.dumps({k: v for k, v in st.items() if k != 'values'}), flush=True)
if not st_ok:
    json.dump(out, open(OUT, 'w'), indent=1)
    sys.exit('parser selftest failed')

ok, ctl, marks = gate()
out['gate_before'] = ctl
print('GATE', json.dumps(ctl), flush=True)

if '--dry-run' in sys.argv:
    print('DRY RUN: gate_open=%s parser_ok=%s  lead=%.3f s' % (ok, st_ok, LEAD_S))
    pb = json.dumps(probe_body('%08x\n' % rng.getrandbits(32) + SPEC['tails'][0])).encode()
    print('  probe body %d B  priority %d  tools %d  max_tokens %d'
          % (len(pb), probe_body('x')['priority'], len(TOOLS), 512))
    for i, (a, c) in enumerate(ORDER):
        b = json.dumps(load_body(parts[(c, a)])).encode()
        pt = parts[(c, a)]
        det = (sorted(pt['video_embeds']) if pt['type'] == 'video_embeds'
               else pt['video_url']['url'][:30] + '...')
        print('  %2d %-6s %-12s %-13s %10d B  %s' % (i, a, c, pt['type'], len(b), det))
    sp = [c for a, c in ORDER if a == 'pixels']
    se = [c for a, c in ORDER if a == 'embeds']
    print('  pixels n=%d distinct=%d   embeds n=%d distinct=%d' %
          (len(sp), len(set(sp)), len(se), len(set(se))))
    print('  alternating:', ''.join('PE'[a == 'embeds'] for a, _ in ORDER))
    print('  baseline probes (no clip, no load): n=%d' % N_BASE)
    sys.exit(0)

if not ok:
    out['sent'] = False
    json.dump(out, open(OUT, 'w'), indent=1)
    sys.exit('GATE CLOSED -- NOTHING SENT')

# --- warm the probe's stable prefix once, DISCARDED.  Identical for both arms.
w = stream(probe_body(SPEC['warm_tail']), time.monotonic())
wu = w['usage'] or {}
out['probe_prefix_warmup_DISCARDED'] = {
    'ttft_ms': None if w['ttft_s'] is None else round(w['ttft_s'] * 1000, 1),
    'prompt_tokens': wu.get('prompt_tokens'),
    'cached_tokens': (wu.get('prompt_tokens_details') or {}).get('cached_tokens'),
    'err': w['err']}
print('# probe-prefix warm-up (DISCARDED):',
      json.dumps(out['probe_prefix_warmup_DISCARDED']), flush=True)
time.sleep(1.5)

TAILS = SPEC['tails']
tail_i = 0


def next_tail():
    global tail_i
    t = '%08x\n' % rng.getrandbits(32) + TAILS[tail_i % len(TAILS)]
    tail_i += 1
    return t


# ---------------- clear-air baseline (no clip spent) ------------------------
print('=== BASELINE: the probe alone, clear air, n=%d ===' % N_BASE, flush=True)
for i in range(N_BASE):
    g_ok, g_ctl, g_marks = gate()
    idle, m_idle = wait_idle()
    b0 = brain_turns()
    m0, _ = mget()
    t_ref = time.monotonic()
    pol = Poller(t_ref); pol.start()
    p = stream(probe_body(next_tail()), t_ref)
    pol.stop.set(); pol.join(timeout=2)
    m1, waited = None, 0.0
    t0 = time.monotonic()
    while time.monotonic() - t0 < 30.0:
        mm, _ = mget()
        if all(mm.get(k, 0) - m0.get(k, 0) >= 1 for k in ('q_cnt', 'i_cnt', 'p_cnt')):
            m1 = mm; waited = time.monotonic() - t0; break
        time.sleep(0.02)
    if m1 is None:
        m1, _ = mget(); waited = time.monotonic() - t0
    u = p['usage'] or {}
    det = u.get('prompt_tokens_details') or {}
    row = {'i': i, 'utc': utc(), 'gate_open': g_ok,
           'probe_delay_ms': None if p['ttft_s'] is None else round(p['ttft_s'] * 1000, 1),
           'prompt_tokens': u.get('prompt_tokens'),
           'cached_tokens': det.get('cached_tokens'),
           'uncached': (None if u.get('prompt_tokens') is None
                        else u['prompt_tokens'] - (det.get('cached_tokens') or 0)),
           'completion_tokens': u.get('completion_tokens'),
           'prefill_ms': round((m1.get('p_sum', 0) - m0.get('p_sum', 0)) * 1000, 3),
           'queue_ms': round((m1.get('q_sum', 0) - m0.get('q_sum', 0)) * 1000, 3),
           'inference_ms': round((m1.get('i_sum', 0) - m0.get('i_sum', 0)) * 1000, 3),
           'count_deltas': {k: m1.get(k, 0) - m0.get(k, 0)
                            for k in ('q_cnt', 'i_cnt', 'p_cnt')},
           'ttft_n_delta': m1.get('ttft_n', 0) - m0.get('ttft_n', 0),
           'ptc_counter_delta': int(m1.get('ptc', 0) - m0.get('ptc', 0)),
           'mm_cache_queries': int(m1.get('mmq', 0) - m0.get('mmq', 0)),
           'mm_cache_hits': int(m1.get('mmh', 0) - m0.get('mmh', 0)),
           'idle_before': idle, 'max_running': pol.max_running(),
           'poll_n': len(pol.samples), 'settle_wait_ms': round(waited * 1000, 1),
           'brain_yield_delta': brain_turns() - b0,
           'intruding_turn': intruded(g_marks), 'err': p['err'], 'status': p['status']}
    out['baseline'].append(row)
    print('  base[%d] delay=%s prompt=%s cached=%s unc=%s cnt=%s ttft_n=%s ptc=%d intr=%s'
          % (i, row['probe_delay_ms'], row['prompt_tokens'], row['cached_tokens'],
             row['uncached'], tuple(row['count_deltas'].values()), row['ttft_n_delta'],
             row['ptc_counter_delta'], row['intruding_turn']), flush=True)
    json.dump(out, open(OUT, 'w'), indent=1)
    time.sleep(1.5)

# ---------------- the collision trials --------------------------------------
print('=== COLLISION: describe + probe at lead %.2f s, n=6 per arm ===' % LEAD_S, flush=True)
for idx, (arm, clip) in enumerate(ORDER):
    g_ok, g_ctl, g_marks = gate()
    if not g_ok:
        out['rows'].append({'i': idx, 'arm': arm, 'clip': clip,
                            'SKIPPED': 'gate closed', 'gate': g_ctl})
        print('%2d GATE CLOSED, skipping' % idx, flush=True)
        json.dump(out, open(OUT, 'w'), indent=1)
        continue
    idle, m_idle = wait_idle()
    b0 = brain_turns()
    m0, _ = mget()
    t_ref = time.monotonic()
    pol = Poller(t_ref); pol.start()
    res = {}

    def go(_arm=arm, _clip=clip):
        res['load'] = stream(load_body(parts[(_clip, _arm)]), t_ref)

    th = threading.Thread(target=go, daemon=True)
    th.start()
    while time.monotonic() - t_ref < LEAD_S:
        time.sleep(0.002)
    p = stream(probe_body(next_tail()), t_ref)
    th.join(timeout=300)
    pol.stop.set(); pol.join(timeout=2)
    L = res.get('load', {'err': 'load thread produced nothing'})

    m1, waited = None, 0.0
    t0 = time.monotonic()
    while time.monotonic() - t0 < 60.0:
        mm, _ = mget()
        if all(mm.get(k, 0) - m0.get(k, 0) >= 2 for k in ('q_cnt', 'i_cnt', 'p_cnt')):
            m1 = mm; waited = time.monotonic() - t0; break
        time.sleep(0.02)
    if m1 is None:
        m1, _ = mget(); waited = time.monotonic() - t0

    pu = p['usage'] or {}
    pdet = pu.get('prompt_tokens_details') or {}
    lu = L.get('usage') or {}
    ldet = lu.get('prompt_tokens_details') or {}
    before, after = pol.bracket(p['send_off'])
    fr = pol.first_run_off
    wit_a = (L.get('first_off') is not None and p['send_off'] < L['first_off'])
    wit_b = (fr is not None and p['send_off'] < fr)
    ptc_d = int(m1.get('ptc', 0) - m0.get('ptc', 0))
    row = {
        'i': idx, 'arm': arm, 'clip': clip, 'clip_sha256': clips[clip]['sha256'],
        'embeds_sha256': tower[clip]['embeds_sha256'],
        'tower_source_sha256': tower[clip]['source_sha256'],
        'utc': utc(),
        # --- the headline -------------------------------------------------
        'probe_delay_ms': None if p['ttft_s'] is None else round(p['ttft_s'] * 1000, 1),
        'probe_send_off_s': round(p['send_off'], 4),
        'probe_first_off_s': None if p['first_off'] is None else round(p['first_off'], 4),
        'probe_req_bytes': p['req_bytes'],
        'probe_prompt_tokens': pu.get('prompt_tokens'),
        'probe_cached_tokens': pdet.get('cached_tokens'),
        'probe_uncached': (None if pu.get('prompt_tokens') is None
                           else pu['prompt_tokens'] - (pdet.get('cached_tokens') or 0)),
        'probe_completion_tokens': pu.get('completion_tokens'),
        'probe_status': p['status'], 'probe_err': p['err'],
        # --- the load ------------------------------------------------------
        'load_req_bytes': L.get('req_bytes'),
        'load_ttft_ms': None if L.get('ttft_s') is None else round(L['ttft_s'] * 1000, 1),
        'load_send_off_s': None if L.get('send_off') is None else round(L['send_off'], 4),
        'load_first_off_s': None if L.get('first_off') is None else round(L['first_off'], 4),
        'load_done_off_s': None if L.get('done_off') is None else round(L['done_off'], 4),
        'load_prompt_tokens': lu.get('prompt_tokens'),
        'load_cached_tokens': ldet.get('cached_tokens'),
        'load_multimodal_tokens': ldet.get('multimodal_tokens'),
        'load_completion_tokens': lu.get('completion_tokens'),
        'load_status': L.get('status'), 'load_err': L.get('err'),
        'load_text_head': (L.get('text') or '')[:110],
        # --- witnesses -----------------------------------------------------
        'witness_a_probe_before_load_first_token': wit_a,
        'witness_b_probe_before_running_ge_1': wit_b,
        'collided_in_prefill': bool(wit_a and wit_b),
        'first_running_off_s': None if fr is None else round(fr, 4),
        'sample_before_probe_send': before, 'sample_after_probe_send': after,
        'max_running': pol.max_running(), 'poll_n': len(pol.samples),
        # --- contaminated-row detectors -------------------------------------
        'count_deltas': {k: m1.get(k, 0) - m0.get(k, 0) for k in ('q_cnt', 'i_cnt', 'p_cnt')},
        'ttft_n_delta': m1.get('ttft_n', 0) - m0.get('ttft_n', 0),
        'ptc_counter_delta': ptc_d,
        'ptc_excess': (None if pdet.get('cached_tokens') is None
                       else ptc_d - pdet['cached_tokens']),
        'mm_cache_queries': int(m1.get('mmq', 0) - m0.get('mmq', 0)),
        'mm_cache_hits': int(m1.get('mmh', 0) - m0.get('mmh', 0)),
        'pair_queue_ms': round((m1.get('q_sum', 0) - m0.get('q_sum', 0)) * 1000, 3),
        'pair_prefill_ms': round((m1.get('p_sum', 0) - m0.get('p_sum', 0)) * 1000, 3),
        'pair_inference_ms': round((m1.get('i_sum', 0) - m0.get('i_sum', 0)) * 1000, 3),
        'idle_before': idle, 'running_before': m_idle.get('run'),
        'waiting_before': m_idle.get('wait'),
        'settle_wait_ms': round(waited * 1000, 1),
        'brain_yield_delta': brain_turns() - b0,
        'intruding_turn': intruded(g_marks)}
    if L.get('error_body'):
        row['load_error_body'] = L['error_body']
    if p.get('error_body'):
        row['probe_error_body'] = p['error_body']
    out['rows'].append(row)
    print('%2d %-6s %-12s probe=%s  load_ttft=%s load_first@%s run>=1@%s send@%.3f '
          'wit(a=%s b=%s) mm %d/%d ptc_exc=%s cnt=%s ttft_n=%s cachedL=%s intr=%s'
          % (idx, arm, clip, row['probe_delay_ms'], row['load_ttft_ms'],
             row['load_first_off_s'], row['first_running_off_s'], p['send_off'],
             wit_a, wit_b, row['mm_cache_hits'], row['mm_cache_queries'],
             row['ptc_excess'], tuple(row['count_deltas'].values()),
             row['ttft_n_delta'], row['load_cached_tokens'], row['intruding_turn']),
          flush=True)
    json.dump(out, open(OUT, 'w'), indent=1)
    time.sleep(2.0)

_, out['gate_after'], _ = gate()
out['finished'] = utc()
json.dump(out, open(OUT, 'w'), indent=1)
print('wrote', OUT, flush=True)
