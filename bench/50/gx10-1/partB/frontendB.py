#!/usr/bin/env python3
"""Task 50 Part B item (1): the front-end cost of the SAME clip at three sizes.

Part A's instrument verbatim (bench/50/gx10-1/frontend.py): send -> ADMISSION
= wall from the POST to the first 25 Hz /metrics sample on which
`vllm:num_requests_running` >= 1.  Part A measured 3,011 ms / 4,664 tokens for
the 1280x720 video_url arm; this adds 960x540 and 640x360 of the SAME frames.

Engine-direct 127.0.0.1:18300, priority 1, no session id, nothing started or
stopped.  STRICTLY sequential: every call waits for run==0 and wait==0 first,
and a row is kept only if it was idle before, saw exactly one engine TTFT, and
took ZERO mm-cache hits.  The three sizes are INTERLEAVED round-robin so engine
drift cannot land on one arm, and every call uses a DISTINCT clip.
"""
import json, os, statistics as st, sys, threading, time, urllib.request
from datetime import datetime, timezone

BASE = 'http://127.0.0.1:18300'
MODEL = 'qwen3.8-flash-next'
CLIPS = os.environ.get('CLIPS', '/tmp/clips50B')
OUT = '/home/ryan/Repos/Hexapod/bench/50/gx10-1/partB/'
ARMS = ['720p', '540p', '360p']

sys.path.insert(0, '/home/ryan/Repos/Hexapod/perception/src')
from perception.sev import PROMPT
PROMPT_SRC = 'perception.sev.PROMPT (imported)'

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
                mm = mget()
                self.samples.append((time.monotonic() - self.t_ref, mm['run'], mm['wait']))
            except Exception: pass
            self.stop.wait(0.01)
    def first_running(self):
        for s in self.samples:
            if s[1] >= 1: return s[0]
        return None
    def max_running(self): return max((s[1] for s in self.samples), default=None)

def wait_idle(limit=60.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < limit:
        mm = mget()
        if mm['run'] == 0 and mm['wait'] == 0: return True, mm
        time.sleep(0.25)
    return False, mget()

def stream(body, t_ref, timeout=300.0):
    d = json.dumps(body).encode()
    r = urllib.request.Request(BASE + '/v1/chat/completions', data=d,
                               headers={'Content-Type': 'application/json'})
    t_send = time.monotonic()
    resp = urllib.request.urlopen(r, timeout=timeout)
    last = None; text = []
    try:
        ttft = None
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
                c = dd.get('content') or ''
                if c:
                    if ttft is None: ttft = off
                    text.append(c)
    finally:
        resp.close()
    return {'ttft_s': ttft, 'usage': last, 'bytes_sent': len(d), 'text': ''.join(text)}

COMMON = {'model': MODEL, 'priority': 1,
          'chat_template_kwargs': {'enable_thinking': False},
          'max_tokens': 256, 'temperature': 0.2, 'stream': True,
          'stream_options': {'include_usage': True, 'continuous_usage_stats': True}}

def body_video(b64, prompt=PROMPT):
    return dict(COMMON, messages=[{'role': 'user', 'content': [
        {'type': 'video_url', 'video_url': {'url': 'data:video/mp4;base64,' + b64}},
        {'type': 'text', 'text': prompt}]}])

def load(c, tag):
    import base64 as b
    return b.b64encode(open('%s/clip%02d.%s.mp4' % (CLIPS, c, tag), 'rb').read()).decode('ascii')

def main():
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    out = {'started': utc(), 'runs': runs, 'clips_dir': CLIPS, 'prompt_src': PROMPT_SRC,
           'instrument': 'send -> first /metrics sample with num_requests_running>=1',
           'rows': []}
    cidx = int(os.environ.get('CLIP_START', '0'))
    for i in range(runs):
        for arm in ARMS:
            ok, m0 = wait_idle()
            mp4 = load(cidx, arm); cidx += 1
            t_ref = time.monotonic()
            pol = Poller(t_ref); pol.start()
            try:
                L = stream(body_video(mp4), t_ref)
            except Exception as e:
                L = {'error': repr(e), 'usage': None, 'ttft_s': None, 'bytes_sent': 0, 'text': ''}
            pol.stop.set(); pol.join(timeout=2)
            m1 = mget()
            adm = pol.first_running(); u = L.get('usage') or {}
            row = {'i': i, 'clip': cidx - 1, 'arm': arm, 't': utc(),
                   'admission_s': adm, 'ttft_s': L.get('ttft_s'),
                   'prompt_tokens': u.get('prompt_tokens'),
                   'completion_tokens': u.get('completion_tokens'),
                   'body_bytes': L.get('bytes_sent'),
                   'mm_h_d': m1.get('mmh', 0) - m0.get('mmh', 0),
                   'engine_ttft_n_d': m1['ttft_n'] - m0['ttft_n'],
                   'idle_before': ok, 'max_running': pol.max_running(),
                   'poll_n': len(pol.samples), 'error': L.get('error'),
                   'text': (L.get('text') or '')[:200]}
            out['rows'].append(row)
            print('  %-5s[%d] clip%02d admit=%s ttft=%s prompt=%s mmhit=%s body=%dkB eng_n=%d maxrun=%s%s'
                  % (arm, i, row['clip'],
                     ('%.3f' % adm) if adm is not None else '-',
                     ('%.3f' % L['ttft_s']) if L.get('ttft_s') else '-',
                     row['prompt_tokens'], row['mm_h_d'], (row['body_bytes'] or 0)//1024,
                     row['engine_ttft_n_d'], row['max_running'],
                     '' if ok else '  NOT-IDLE'), flush=True)
            time.sleep(2.5)
    out['arms'] = {}
    for arm in ARMS:
        keep = [r for r in out['rows'] if r['arm'] == arm and r['admission_s'] is not None
                and r['engine_ttft_n_d'] == 1 and r['mm_h_d'] == 0 and r['idle_before']]
        a = sorted(r['admission_s'] for r in keep)
        p = sorted(r['prompt_tokens'] for r in keep if r['prompt_tokens'])
        out['arms'][arm] = {'kept_n': len(keep), 'ran_n': runs,
            'admission_p50_ms': round(st.median(a) * 1000) if a else None,
            'admission_span_ms': [round(a[0]*1000), round(a[-1]*1000)] if a else None,
            'prompt_tokens_p50': st.median(p) if p else None,
            'prompt_tokens_span': [p[0], p[-1]] if p else None}
        s = out['arms'][arm]
        print('arm %-5s kept n=%d/%d  admission p50=%s ms span=%s  prompt_tokens p50=%s span=%s'
              % (arm, s['kept_n'], runs, s['admission_p50_ms'], s['admission_span_ms'],
                 s['prompt_tokens_p50'], s['prompt_tokens_span']), flush=True)
    out['finished'] = utc()
    json.dump(out, open(OUT + 'frontendB%s.json' % os.environ.get('TAG',''), 'w'), indent=1)
    print('wrote frontendB.json')

main()
