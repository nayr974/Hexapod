#!/usr/bin/env python3
"""Task 50 Part C item (3): tokens and admission for 5 / 7 / 9 / 10 frames at 960x540.

Part B's instrument verbatim (bench/50/gx10-1/partB/frontendB.py): admission =
wall from the POST to the first 25 Hz /metrics sample with
`vllm:num_requests_running >= 1`.  Engine-direct 127.0.0.1:18300, priority 1,
thinking off, SEV's own PROMPT, one video_url mp4v data URI -- SEV's transport.

THE FRAMES ARE REAL: the golden head-camera sequence
~/bench-archive/31/34-c3-enter-dwell-leave (task 31 C.3, 682 fresh 1920x1080
frames at 8 Hz, recorded 2026-09-13T07:10:53Z), decimated to SAMPLE_HZ=2.0
exactly as ClipBuffer.push_jpeg does and built through the PRODUCTION
`sev.build_clip` at max_edge=960.  Every call uses a DISTINCT window so no
mm-cache hit can flatter any arm.  The four arms are INTERLEAVED round-robin.

KEEP RULE = Part B's: idle before the send (running==0 and waiting==0),
mm_cache_hits delta 0, and exactly one engine TTFT over the whole call.
"""
import base64, json, os, statistics as st, sys, threading, time, urllib.request
from datetime import datetime, timezone

sys.path.insert(0, '/home/ryan/Repos/Hexapod/perception/src')
from perception.sev import build_clip, SAMPLE_HZ, PROMPT

BASE = 'http://127.0.0.1:18300'
MODEL = 'qwen3.8-flash-next'
SEQ = os.path.expanduser('~/bench-archive/31/34-c3-enter-dwell-leave')
OUT = '/home/ryan/Repos/Hexapod/bench/50/gx10-1/partC/'
EDGE = 960
ARMS = [5, 7, 9, 10]
RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 9

def utc(): return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'

def mget():
    t = urllib.request.urlopen(BASE + '/metrics', timeout=10).read().decode()
    o = {}
    for l in t.split('\n'):
        if l.startswith('vllm:num_requests_running'): o['run'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:num_requests_waiting{'): o['wait'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:time_to_first_token_seconds_count'): o['ttft_n'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:mm_cache_queries'): o['mmq'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:mm_cache_hits'): o['mmh'] = float(l.rsplit(' ', 1)[1])
    return o

class Poller(threading.Thread):
    def __init__(self, t_ref):
        super().__init__(daemon=True)
        self.t_ref = t_ref; self.samples = []; self.stop = threading.Event()
    def run(self):
        while not self.stop.is_set():
            try:
                m = mget(); self.samples.append((time.monotonic() - self.t_ref, m['run'], m['wait']))
            except Exception: pass
            self.stop.wait(0.01)
    def first_running(self):
        for s in self.samples:
            if s[1] >= 1: return s[0]
        return None
    def max_running(self): return max((s[1] for s in self.samples), default=None)

def wait_idle(limit=90.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < limit:
        try:
            m = mget()
            if m['run'] == 0 and m['wait'] == 0: return True, m
        except Exception: pass
        time.sleep(0.25)
    return False, mget()

def send(mp4_b64, t_ref, timeout=300.0):
    body = {'model': MODEL, 'priority': 1,
            'chat_template_kwargs': {'enable_thinking': False},
            'max_tokens': 256, 'temperature': 0.2, 'stream': True,
            'stream_options': {'include_usage': True, 'continuous_usage_stats': True},
            'messages': [{'role': 'user', 'content': [
                {'type': 'video_url', 'video_url': {'url': 'data:video/mp4;base64,' + mp4_b64}},
                {'type': 'text', 'text': PROMPT}]}]}
    d = json.dumps(body).encode()
    r = urllib.request.Request(BASE + '/v1/chat/completions', data=d,
                               headers={'Content-Type': 'application/json'})
    t_send = time.monotonic()
    resp = urllib.request.urlopen(r, timeout=timeout)
    last = None; ttft = None
    try:
        for raw in resp:
            off = time.monotonic() - t_send
            line = raw.decode('utf-8', 'replace').strip()
            if not line.startswith('data:'): continue
            p = line[5:].strip()
            if p == '[DONE]': break
            o = json.loads(p)
            if o.get('usage'): last = o['usage']
            for ch in o.get('choices') or []:
                dd = ch.get('delta') or {}
                if (dd.get('content') or dd.get('reasoning_content')) and ttft is None:
                    ttft = off
                    return {'send_off': t_send - t_ref, 'ttft_s': ttft, 'usage': last}
    finally:
        resp.close()
    return {'send_off': t_send - t_ref, 'ttft_s': ttft, 'usage': last}

# ---- windows: distinct, one per (arm, trial) ---------------------------
rows_j = [json.loads(l) for l in open(SEQ + '/manifest.jsonl')]
fresh = [r for r in rows_j if r['kind'] == 'fresh']
period = 1.0 / SAMPLE_HZ

def window(start_s, nf):
    picked, nxt = [], start_s
    for r in fresh:
        if r['t'] >= nxt - 1e-9:
            picked.append(r); nxt = r['t'] + period
            if len(picked) == nf: break
    return picked if len(picked) == nf else None

out = {'started': utc(), 'sequence': SEQ, 'edge': EDGE, 'sample_hz': SAMPLE_HZ,
       'arms': ARMS, 'runs_requested': RUNS, 'rows': []}
starts = {}
for ai, nf in enumerate(ARMS):
    starts[nf] = [1.0 + 30.0 * ai / len(ARMS) + 1.3 * k for k in range(RUNS)]

for k in range(RUNS):
    for nf in ARMS:
        w = window(starts[nf][k], nf)
        if w is None:
            print('  skip nf=%d k=%d (no window)' % (nf, k)); continue
        frames = [(r['t'], open(os.path.join(SEQ, r['file']), 'rb').read()) for r in w]
        c = build_clip(frames, fps=SAMPLE_HZ, max_edge=EDGE)
        b64 = base64.b64encode(c.mp4).decode('ascii')
        ok, m0 = wait_idle()
        t_ref = time.monotonic()
        pol = Poller(t_ref); pol.start()
        err = None
        try:
            res = send(b64, t_ref)
        except Exception as e:
            res = {'send_off': None, 'ttft_s': None, 'usage': None}; err = repr(e)
        pol.stop.set(); pol.join(timeout=2)
        m1 = mget()
        adm = pol.first_running()
        u = res.get('usage') or {}
        row = {'k': k, 'nf': nf, 't': utc(), 'start_s': starts[nf][k],
               'wh': [c.width, c.height], 'mp4_bytes': len(c.mp4 or b''),
               'mux_ms': round(c.mux_ms, 1), 'span_s': round(w[-1]['t'] - w[0]['t'], 3),
               'admission_ms': (adm * 1000.0 if adm is not None else None),
               'ttft_s': res.get('ttft_s'),
               'prompt_tokens': u.get('prompt_tokens'),
               'idle_before': ok, 'run_before': m0['run'], 'wait_before': m0['wait'],
               'mm_hits_d': m1['mmh'] - m0['mmh'], 'mm_q_d': m1['mmq'] - m0['mmq'],
               'engine_ttft_n_d': m1['ttft_n'] - m0['ttft_n'],
               'max_running': pol.max_running(), 'poll_n': len(pol.samples),
               'error': err}
        row['kept'] = bool(ok and row['mm_hits_d'] == 0 and row['engine_ttft_n_d'] == 1
                           and adm is not None and err is None)
        out['rows'].append(row)
        print('  nf=%-3d k=%d %dx%d %6dB adm=%s tok=%s mmh=%s engn=%s idle=%s KEEP=%s'
              % (nf, k, c.width, c.height, len(c.mp4 or b''),
                 ('%.0f' % row['admission_ms']) if adm is not None else '-',
                 u.get('prompt_tokens'), row['mm_hits_d'], row['engine_ttft_n_d'],
                 ok, row['kept']), flush=True)
        time.sleep(1.5)

out['finished'] = utc()
for nf in ARMS:
    kept = [r for r in out['rows'] if r['nf'] == nf and r['kept']]
    a = sorted(r['admission_ms'] for r in kept)
    toks = sorted({r['prompt_tokens'] for r in out['rows'] if r['nf'] == nf and r['prompt_tokens']})
    out['summary_%d' % nf] = {'kept_n': len(kept), 'of': sum(1 for r in out['rows'] if r['nf'] == nf),
                              'adm_p50': (st.median(a) if a else None),
                              'adm_min': (a[0] if a else None), 'adm_max': (a[-1] if a else None),
                              'tokens_seen': toks}
    print('ARM %2d frames: kept %d/%d  adm p50=%s span %s-%s  tokens=%s'
          % (nf, len(kept), sum(1 for r in out['rows'] if r['nf'] == nf),
             ('%.0f' % st.median(a)) if a else '-',
             ('%.0f' % a[0]) if a else '-', ('%.0f' % a[-1]) if a else '-', toks))
json.dump(out, open(OUT + 'framesC.json', 'w'), indent=1)
print('wrote framesC.json')
