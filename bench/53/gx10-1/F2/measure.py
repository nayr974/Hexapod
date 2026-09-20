#!/usr/bin/env python3
"""Task 53 F.2 (step 2): how much of Tier A's prefill is the vision encode?

PIXELS AGAINST EMBEDS, n=6 each, alternating, on six clips this engine has
never seen (offsets 6/14/22/30/38/46 of 34-c3-enter-dwell-leave).

WHAT THIS IS ADAPTED FROM, AND WHAT HAD TO CHANGE.  The column definitions,
the metric set and the arm logic are gx10-2's `bench/53/gx10-2/c5_cache_bias.py`,
kept rather than reinvented.  Four changes were forced by this box:

  * `request_prefill_time_seconds` is polled, not read immediately.  C.4
    established on THIS engine that the _sum counters only move when a request
    FINISHES, so a read taken when the response returns yields the PREVIOUS
    request's totals.  c5 reads `after` straight away; on Tier A that is the
    stale-counter fault, so every row here polls until the queue, inference AND
    prefill _count deltas all reach 1 before it subtracts.
  * TTFT is a mandated column and c5 is not streaming.  The request is C.4's and
    F.0 step 1's shape exactly -- SEV's own PROMPT, priority 1, enable_thinking
    False, max_tokens 256, temperature 0.2, stream with usage -- so this arm is
    comparable with every Tier A figure already in results 53.
  * No auth: Tier A is local and takes no bearer token.  No `pixels-repeat` arm:
    that was c5's cache trap and it would spend a clip I was not allocated.
  * The quiet gate, the idle wait and the intruding-turn check are C.4's, because
    the robot's live session runs on this box and a sample taken during a turn is
    a sample of the turn.

THE ORDER IS COUNTERBALANCED.  Six clips must each serve both arms, so half the
rows are a clip's second use.  If second use always fell to embeds, any warmth
it caused would land entirely on one arm.  Instead the first use alternates:
clips 1,3,5 are pixels first, clips 2,4,6 are embeds first, while the request
sequence stays strictly P,E,P,E,...

THE COLD RULE.  A row is kept only if the pixels-side counters say cold AND
prompt_tokens_cached is 0.  On an EMBEDS row `mm_cache_queries` is 0 and
`mm_cache_hits` is 0 whether the engine is warm or not -- the path bypasses the
lookup -- so that test is EMPTY there and `prompt_tokens_cached` is the only
warmth detector.  On a PIXELS row `mm_cache_queries` must be 1: a 0 means the
request carried no video at all, which is the positive control.
A NEGATIVE ADMISSION is a per-request delta that caught someone else's request:
the row is contaminated, not anomalous, and is dropped and reported.
"""
import base64, json, os, sqlite3, sys, time, urllib.request
from datetime import datetime, timezone

BASE  = 'http://127.0.0.1:18300'
MODEL = 'qwen3.8-flash-next'
DB    = os.path.expanduser('~/.local/share/hexapod/hexapod.db')
OUT   = '/home/ryan/Repos/Hexapod/bench/53/gx10-1/F2/F2-raw.json'
sys.path.insert(0, '/home/ryan/Repos/Hexapod/perception/src')
from perception.sev import PROMPT

SUMS = {'q': 'vllm:request_queue_time_seconds',
        'i': 'vllm:request_inference_time_seconds',
        'p': 'vllm:request_prefill_time_seconds'}
CNTS = {'mmh': 'vllm:mm_cache_hits_total', 'mmq': 'vllm:mm_cache_queries_total',
        'ptc': 'vllm:prompt_tokens_cached_total'}
GAUGE = {'run': 'vllm:num_requests_running', 'wait': 'vllm:num_requests_waiting'}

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
            if nm == m + '_sum':  o[k + '_sum'] = float(val); seen[k + '_sum'] = seen.get(k + '_sum', 0) + 1
            if nm == m + '_count': o[k + '_cnt'] = float(val); seen[k + '_cnt'] = seen.get(k + '_cnt', 0) + 1
        for k, m in CNTS.items():
            if nm == m: o[k] = o.get(k, 0.0) + float(val)
        for k, m in GAUGE.items():
            if nm == m: o[k] = float(val)
    return o, seen

def parser_selftest():
    """A check is seen to fail before it is trusted."""
    o, seen = mget()
    need = ['q_sum','q_cnt','i_sum','i_cnt','p_sum','p_cnt','mmh','mmq','ptc','run','wait']
    missing = [k for k in need if k not in o]
    dup = {k: v for k, v in seen.items() if v != 1}
    # negative control: the _created series must NOT have been picked up
    txt = urllib.request.urlopen(BASE + '/metrics', timeout=10).read().decode()
    created = [l for l in txt.splitlines()
               if l.startswith('vllm:request_prefill_time_seconds_created')]
    bad = bool(created) and any(abs(o['p_sum'] - float(c.rpartition(' ')[2])) < 1e-9
                                for c in created)
    return {'values': o, 'series_matched_once': seen, 'missing': missing,
            'duplicate_series': dup,
            'created_series_present': len(created),
            'p_sum_equals_a_created_value_BAD': bad}, (not missing and not dup and not bad)

# ---------------- the quiet gate, C.4's, verbatim, strftime only ------------
def q(sql, args=()):
    c = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    try: return c.execute(sql, args).fetchall()
    finally: c.close()

NEWEST = """with r as (select run_id, max(id) mid from runs where ts >= ? group by run_id)
            select runs.run_id, runs.state, runs.ts from runs join r on runs.id=r.mid
            where runs.state in (%s)"""

def gate():
    cut900 = q("select strftime('%Y-%m-%dT%H:%M:%SZ','now','-900 seconds')")[0][0]
    cut6h  = q("select strftime('%Y-%m-%dT%H:%M:%SZ','now','-6 hours')")[0][0]
    cut24h = q("select strftime('%Y-%m-%dT%H:%M:%SZ','now','-24 hours')")[0][0]
    now    = q("select strftime('%Y-%m-%dT%H:%M:%SZ','now')")[0][0]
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
    if t: return 'turn appeared: %r' % (t[0],)
    if r: return 'runs row appeared: %r' % (r[0],)
    return None

def wait_idle(limit=120.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < limit:
        m, _ = mget()
        if m.get('run', 1) == 0 and m.get('wait', 1) == 0: return True, m
        time.sleep(0.25)
    m, _ = mget(); return False, m

# ---------------- request bodies -------------------------------------------
clips = json.load(open('/dev/shm/t53f2/clips.json'))
parts = {}
for n in clips:
    raw = open(clips[n]['path'], 'rb').read()
    parts[(n, 'pixels')] = {'type': 'video_url', 'video_url':
        {'url': 'data:video/mp4;base64,' + base64.b64encode(raw).decode()}}
    parts[(n, 'embeds')] = {'type': 'video_embeds',
        'video_embeds': json.load(open(f'/dev/shm/t53f2/parts/{n}.json'))}

def body(part):
    return {'model': MODEL, 'priority': 1,
            'chat_template_kwargs': {'enable_thinking': False},
            'max_tokens': 256, 'temperature': 0.2, 'stream': True,
            'stream_options': {'include_usage': True, 'continuous_usage_stats': True},
            'messages': [{'role': 'user', 'content':
                          [part, {'type': 'text', 'text': PROMPT}]}]}

ORDER = [('pixels','f2-1-f8'), ('embeds','f2-2-f8'),
         ('pixels','f2-3-f8'), ('embeds','f2-4-f8'),
         ('pixels','f2-5-f8'), ('embeds','f2-6-f8'),
         ('pixels','f2-2-f8'), ('embeds','f2-1-f8'),
         ('pixels','f2-4-f8'), ('embeds','f2-3-f8'),
         ('pixels','f2-6-f8'), ('embeds','f2-5-f8')]

out = {'task': '53 F.2 gx10-1: how much of Tier A prefill is the vision encode',
       'started': utc(), 'endpoint': BASE + '/v1/chat/completions', 'model': MODEL,
       'headline': 'request_prefill_time_seconds delta, measured not inferred',
       'definitions': {
         'prefill': 'delta vllm:request_prefill_time_seconds_sum',
         'decode': 'inference delta - prefill delta',
         'inference': 'delta vllm:request_inference_time_seconds_sum',
         'admission': 'client_total - (queue delta + inference delta)',
         'ttft': 'POST -> first content delta of the stream'},
       'order_note': 'strict P,E alternation; clips 1,3,5 pixels-first, 2,4,6 embeds-first',
       'clips': clips, 'tower': json.load(open('/dev/shm/t53f2/A-tower-checks.json')),
       'rows': []}

st, st_ok = parser_selftest()
out['parser_selftest'] = st
print('PARSER SELFTEST', 'OK' if st_ok else 'FAILED', json.dumps(
      {k: v for k, v in st.items() if k != 'values'}), flush=True)
if not st_ok:
    json.dump(out, open(OUT, 'w'), indent=1); sys.exit('parser selftest failed')

ok, ctl, marks = gate()
out['gate_before'] = ctl
print('GATE', json.dumps(ctl), flush=True)
if '--dry-run' in sys.argv:
    # A script published unrun is a claim. This exercises the parser, the gate,
    # the body builder and the order -- everything except the twelve sends --
    # so the one cold pass is not the first time any of it runs.
    print('DRY RUN: gate_open=%s parser_ok=%s' % (ok, st_ok))
    for i, (a, c) in enumerate(ORDER):
        b = json.dumps(body(parts[(c, a)])).encode()
        pt = parts[(c, a)]
        kind = pt.get('type')
        det = (sorted(pt['video_embeds']) if kind == 'video_embeds'
               else pt['video_url']['url'][:30] + '...')
        print('  %2d %-6s %-9s %-13s %10d B  %s' % (i, a, c, kind, len(b), det))
    seen_p = [c for a, c in ORDER if a == 'pixels']
    seen_e = [c for a, c in ORDER if a == 'embeds']
    print('  pixels n=%d distinct=%d  embeds n=%d distinct=%d' %
          (len(seen_p), len(set(seen_p)), len(seen_e), len(set(seen_e))))
    print('  alternating:', ''.join('PE'[a == 'embeds'] for a, _ in ORDER))
    sys.exit(0)
if not ok:
    out['sent'] = False; json.dump(out, open(OUT, 'w'), indent=1)
    sys.exit('GATE CLOSED -- NOTHING SENT')

for idx, (arm, clip) in enumerate(ORDER):
    g_ok, g_ctl, g_marks = gate()
    if not g_ok:
        out['rows'].append({'i': idx, 'arm': arm, 'clip': clip, 'SKIPPED': 'gate closed',
                            'gate': g_ctl}); print(f'{idx} GATE CLOSED, skipping', flush=True)
        continue
    idle, m_idle = wait_idle()
    m0, _ = mget()
    d = json.dumps(body(parts[(clip, arm)])).encode()
    t_send = time.monotonic(); sent_utc = utc()
    r = {'ttft_s': None, 'usage': None, 'text': '', 'err': None, 'status': None}
    try:
        resp = urllib.request.urlopen(urllib.request.Request(
            BASE + '/v1/chat/completions', data=d,
            headers={'Content-Type': 'application/json'}), timeout=300.0)
        r['status'] = resp.status
        for rawl in resp:
            off = time.monotonic() - t_send
            line = rawl.decode('utf-8', 'replace').strip()
            if not line.startswith('data:'): continue
            p = line[5:].strip()
            if p == '[DONE]': break
            o = json.loads(p)
            if o.get('usage'): r['usage'] = o['usage']
            for ch in o.get('choices') or []:
                dd = ch.get('delta') or {}
                if dd.get('content') or dd.get('reasoning_content'):
                    if r['ttft_s'] is None: r['ttft_s'] = off
                    r['text'] += dd.get('content') or ''
        resp.close()
    except urllib.error.HTTPError as e:
        r['status'] = e.code; r['err'] = 'HTTP %s' % e.code
        r['error_body'] = e.read().decode('utf-8', 'replace')[:1500]
    except Exception as e:
        r['err'] = '%s: %s' % (type(e).__name__, e)
    total = time.monotonic() - t_send

    # POLL: the _sum counters only move when the request FINISHES (C.4)
    m1, waited = None, 0.0
    t0 = time.monotonic()
    while time.monotonic() - t0 < 30.0:
        mm, _ = mget()
        if all(mm.get(k, 0) - m0.get(k, 0) >= 1 for k in ('q_cnt', 'i_cnt', 'p_cnt')):
            m1 = mm; waited = time.monotonic() - t0; break
        time.sleep(0.02)
    if m1 is None:
        m1, _ = mget(); waited = time.monotonic() - t0
    dq = m1.get('q_sum', 0) - m0.get('q_sum', 0)
    di = m1.get('i_sum', 0) - m0.get('i_sum', 0)
    dp = m1.get('p_sum', 0) - m0.get('p_sum', 0)
    u = r['usage'] or {}
    det = (u.get('prompt_tokens_details') or {})
    row = {'i': idx, 'arm': arm, 'clip': clip, 'utc_send': sent_utc,
           'clip_sha256': clips[clip]['sha256'], 'req_bytes': len(d),
           'status': r['status'], 'err': r['err'],
           'idle_before': idle, 'running_before': m_idle.get('run'),
           'waiting_before': m_idle.get('wait'),
           'prefill_ms': round(dp * 1000, 3),
           'decode_ms': round((di - dp) * 1000, 3),
           'inference_ms': round(di * 1000, 3),
           'ttft_ms': None if r['ttft_s'] is None else round(r['ttft_s'] * 1000, 3),
           'admission_ms': round((total - (dq + di)) * 1000, 3),
           'queue_ms': round(dq * 1000, 6),
           'client_total_ms': round(total * 1000, 3),
           'mm_cache_hits': int(m1.get('mmh', 0) - m0.get('mmh', 0)),
           'mm_cache_queries': int(m1.get('mmq', 0) - m0.get('mmq', 0)),
           'prompt_tokens_cached_counter': int(m1.get('ptc', 0) - m0.get('ptc', 0)),
           'usage_cached_tokens': det.get('cached_tokens'),
           'multimodal_tokens': det.get('multimodal_tokens'),
           'prompt_tokens': u.get('prompt_tokens'),
           'completion_tokens': u.get('completion_tokens'),
           'count_deltas': {k: m1.get(k, 0) - m0.get(k, 0) for k in ('q_cnt','i_cnt','p_cnt')},
           'settle_wait_ms': round(waited * 1000, 1),
           'intruding_turn': intruded(g_marks),
           'text_head': r['text'][:110]}
    if r.get('error_body'): row['error_body'] = r['error_body']
    out['rows'].append(row)
    print(f"{idx:2d} {arm:6s} {clip} prefill {row['prefill_ms']:8.1f} decode "
          f"{row['decode_ms']:8.1f} infer {row['inference_ms']:8.1f} ttft "
          f"{row['ttft_ms']} adm {row['admission_ms']:7.1f} mm {row['mm_cache_hits']}/"
          f"{row['mm_cache_queries']} cached {row['usage_cached_tokens']} "
          f"mmtok {row['multimodal_tokens']} ct {row['completion_tokens']} "
          f"intr {row['intruding_turn']}", flush=True)
    json.dump(out, open(OUT, 'w'), indent=1)

_, out['gate_after'], _ = gate()
out['finished'] = utc()
json.dump(out, open(OUT, 'w'), indent=1)
print('wrote', OUT, flush=True)
