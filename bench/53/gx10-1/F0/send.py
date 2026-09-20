#!/usr/bin/env python3
"""Task 53 F.0 step 1, part C: ONE dict-form `video_embeds` request to Tier A.

The FIRST video_embeds request this engine has ever received. One request. If it
fails, this stops; it never retries and never sends a second shape.

Everything but the content part is C.4's request, unchanged, so the two arms are
comparable: the same model, priority, chat_template_kwargs, max_tokens,
temperature, stream and stream_options, and SEV's own PROMPT from the same
import. The pixel part is replaced by the dict-form video_embeds part whose
three base64 values passed the eight checks in part B and were written then, not
rebuilt here.
"""
import json, os, sqlite3, sys, time, urllib.request
from datetime import datetime, timezone

BASE  = 'http://127.0.0.1:18300'
MODEL = 'qwen3.8-flash-next'
DB    = os.path.expanduser('~/.local/share/hexapod/hexapod.db')
sys.path.insert(0, '/home/ryan/Repos/Hexapod/perception/src')
from perception.sev import PROMPT

NAMES = {'q_sum': 'vllm:request_queue_time_seconds_sum',
         'q_cnt': 'vllm:request_queue_time_seconds_count',
         'i_sum': 'vllm:request_inference_time_seconds_sum',
         'i_cnt': 'vllm:request_inference_time_seconds_count',
         'run': 'vllm:num_requests_running', 'wait': 'vllm:num_requests_waiting{',
         'mmq': 'vllm:mm_cache_queries_total', 'mmh': 'vllm:mm_cache_hits_total',
         'ttft_n': 'vllm:time_to_first_token_seconds_count'}

def utc():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'

def mget():
    t = urllib.request.urlopen(BASE + '/metrics', timeout=10).read().decode()
    o = {}
    for l in t.split('\n'):
        for k, pref in NAMES.items():
            if l.startswith(pref):
                o[k] = float(l.rsplit(' ', 1)[1]); break
    return o

# ---------------- the quiet gate, with a non-zero control (C.4's, verbatim) ---
def q(sql, args=()):
    c = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    try: return c.execute(sql, args).fetchall()
    finally: c.close()

NEWEST = """with r as (select run_id, max(id) mid from runs where ts >= ? group by run_id)
            select runs.run_id, runs.state, runs.ts from runs join r on runs.id=r.mid
            where runs.state in (%s)"""

def gate_with_control():
    cut900  = q("select strftime('%Y-%m-%dT%H:%M:%SZ','now','-900 seconds')")[0][0]
    cut6h   = q("select strftime('%Y-%m-%dT%H:%M:%SZ','now','-6 hours')")[0][0]
    cut24h  = q("select strftime('%Y-%m-%dT%H:%M:%SZ','now','-24 hours')")[0][0]
    now_iso = q("select strftime('%Y-%m-%dT%H:%M:%SZ','now')")[0][0]
    c1 = q(NEWEST % "'FINAL','SILENT','ABORTED','ERROR'", (cut6h,))     # control A
    c2 = q("select count(*) from runs where state in ('PENDING','STREAMING') and ts >= ?",
           (cut24h,))[0][0]                                             # control B
    c3 = q("select count(*) from runs where ts >= ?", (cut24h,))[0][0]  # control C
    live = q(NEWEST % "'PENDING','STREAMING'", (cut900,))
    recent = q("select ts,run_id,state from runs where ts >= ?", (cut900,))
    marks = {'max_run_id': q("select coalesce(max(id),0) from runs")[0][0],
             'max_turn_id': q("select coalesce(max(id),0) from turns")[0][0],
             'last_run': q("select ts,run_id,state from runs order by id desc limit 1")[0],
             'last_turn': q("select ts from turns order by id desc limit 1")[0][0]}
    ctl = {'now_iso': now_iso, 'cut900_iso': cut900, 'cut6h_iso': cut6h,
           'CONTROL_A_newest_per_run_FINAL_family_6h': [list(r) for r in c1],
           'CONTROL_B_raw_PENDING_STREAMING_rows_24h': c2,
           'CONTROL_C_runs_rows_24h': c3,
           'GATE_live_newest_per_run_PENDING_STREAMING_900s': live,
           'runs_rows_in_last_900s': len(recent), 'marks': marks}
    return (not live and not recent), ctl, marks

def turn_started_since(marks):
    t = q("select ts,session_id from turns where id > ?", (marks['max_turn_id'],))
    r = q("select ts,run_id,state from runs where id > ?", (marks['max_run_id'],))
    if t: return 'turn appeared: %r' % (t[0],)
    if r: return 'runs row appeared: %r' % (r[0],)
    return None

def wait_idle(limit=120.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < limit:
        m = mget()
        if m.get('run', 1) == 0 and m.get('wait', 1) == 0: return True, m
        time.sleep(0.25)
    return False, mget()

# ---------------- the one request ----------------
part_value = json.load(open('/dev/shm/t53f0/part_value.json'))
body = {'model': MODEL, 'priority': 1,
        'chat_template_kwargs': {'enable_thinking': False},
        'max_tokens': 256, 'temperature': 0.2, 'stream': True,
        'stream_options': {'include_usage': True, 'continuous_usage_stats': True},
        'messages': [{'role': 'user', 'content': [
            {'type': 'video_embeds', 'video_embeds': part_value},
            {'type': 'text', 'text': PROMPT}]}]}

out = {'step': '53 F.0 step 1: the first video_embeds request to Tier A',
       'endpoint': BASE + '/v1/chat/completions', 'model': MODEL,
       'transport': 'video_embeds dict form (video_embeds/video_grid_thw/timestamps), b64 torch.save',
       'request_shape_from': 'bench/53/gx10-1/C4 measure.py send(), unchanged but for the content part',
       'prompt_sha256_head': None}

import hashlib
out['prompt_sha256_head'] = hashlib.sha256(PROMPT.encode()).hexdigest()[:16]

ok, ctl, marks = gate_with_control()
out['gate_before'] = ctl
print('GATE', json.dumps({k: v for k, v in ctl.items() if k != 'marks'}, indent=1), flush=True)
if not ok:
    print('GATE CLOSED -- NOT SENDING'); out['sent'] = False
    json.dump(out, open('/dev/shm/t53f0/F0-raw.json', 'w'), indent=1); sys.exit(2)

idle_ok, m_idle = wait_idle()
out['idle_before'] = idle_ok
out['metrics_before'] = m_idle
if not idle_ok:
    print('ENGINE NOT IDLE -- NOT SENDING'); out['sent'] = False
    json.dump(out, open('/dev/shm/t53f0/F0-raw.json', 'w'), indent=1); sys.exit(2)

m0 = mget()
d = json.dumps(body).encode()
out['request_bytes'] = len(d)
out['sent'] = True
out['utc_send'] = utc()
print('SENDING %d B at %s' % (len(d), out['utc_send']), flush=True)

req = urllib.request.Request(BASE + '/v1/chat/completions', data=d,
                             headers={'Content-Type': 'application/json'})
r = {'ttft_s': None, 'usage': None, 'text': '', 'err': None, 'status': None,
     'error_body': None}
t_send = time.monotonic()
try:
    resp = urllib.request.urlopen(req, timeout=300.0)
    r['status'] = resp.status
    for raw in resp:
        off = time.monotonic() - t_send
        line = raw.decode('utf-8', 'replace').strip()
        if not line.startswith('data:'): continue
        p = line[5:].strip()
        if p == '[DONE]': break
        o = json.loads(p)
        if o.get('usage'): r['usage'] = o['usage']
        for ch in o.get('choices') or []:
            dd = ch.get('delta') or {}
            if (dd.get('content') or dd.get('reasoning_content')):
                if r['ttft_s'] is None: r['ttft_s'] = off
                r['text'] += dd.get('content') or ''
    resp.close()
except urllib.error.HTTPError as e:
    r['status'] = e.code
    r['error_body'] = e.read().decode('utf-8', 'replace')[:2000]
    r['err'] = 'HTTPError %s' % e.code
except Exception as e:
    r['err'] = '%s: %s' % (type(e).__name__, e)
r['client_total_s'] = time.monotonic() - t_send
out['response'] = r
print('STATUS %s  wall %.3f s  err=%s' % (r['status'], r['client_total_s'], r['err']), flush=True)
if r['error_body']: print('BODY', r['error_body'][:1200], flush=True)
print('TEXT %r' % r['text'], flush=True)
print('USAGE', json.dumps(r['usage']), flush=True)

m1, waited = None, 0.0
t0 = time.monotonic()
while time.monotonic() - t0 < 30.0:
    try: mm = mget()
    except Exception as e:
        out['metrics_after_error'] = str(e); break
    if mm.get('q_cnt', 0) - m0.get('q_cnt', 0) >= 1 and mm.get('i_cnt', 0) - m0.get('i_cnt', 0) >= 1:
        m1 = mm; waited = time.monotonic() - t0; break
    time.sleep(0.02)
if m1 is None:
    try: m1 = mget()
    except Exception: m1 = {}
    waited = time.monotonic() - t0
out['metrics_m0'] = m0
out['metrics_m1'] = m1
out['settle_wait_s'] = round(waited, 3)
if m1:
    dq, di = m1.get('q_sum', 0) - m0.get('q_sum', 0), m1.get('i_sum', 0) - m0.get('i_sum', 0)
    out['deltas'] = {
        'queue_count': m1.get('q_cnt', 0) - m0.get('q_cnt', 0),
        'inference_count': m1.get('i_cnt', 0) - m0.get('i_cnt', 0),
        'queue_ms': round(dq * 1000, 6), 'inference_ms': round(di * 1000, 3),
        'mm_cache_queries': m1.get('mmq', 0) - m0.get('mmq', 0),
        'mm_cache_hits': m1.get('mmh', 0) - m0.get('mmh', 0),
        'ttft_count': m1.get('ttft_n', 0) - m0.get('ttft_n', 0),
        'admission_ms_same_definition_as_C4':
            round((r['client_total_s'] - (dq + di)) * 1000, 3),
    }
    print('DELTAS', json.dumps(out['deltas']), flush=True)

out['intruding_turn'] = turn_started_since(marks)
_, ctl2, _ = gate_with_control()
out['gate_after'] = ctl2
out['client_total_ms'] = round(r['client_total_s'] * 1000, 3)
out['ttft_ms'] = None if r['ttft_s'] is None else round(r['ttft_s'] * 1000, 3)
out['finished'] = utc()
json.dump(out, open('/dev/shm/t53f0/F0-raw.json', 'w'), indent=1)
print('wrote /dev/shm/t53f0/F0-raw.json', flush=True)
