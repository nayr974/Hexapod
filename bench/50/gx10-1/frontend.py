#!/usr/bin/env python3
"""Task 50 Part A item (3): the FRONT-END cost of each clip transport.

Part D's instrument, narrowed to the one number this task needs:
  send -> ADMISSION  = wall from the POST to the first 25 Hz /metrics sample on
                       which `vllm:num_requests_running` >= 1.
That is the quantity Part D measured at 2.75 s for a video_url clip, and the
quantity a priority-0 voice turn pays while it is running (Part D: +2.40 s).

Arms, identical content in all three (the same 10 frames of the same clip):
  video    -- video_url mp4v, 10 frames @2 fps 1280x720  (sev.build_clip's form)
  frames   -- 10 x image_url JPEG q65 at 1280x720 (native)
  frames_t -- 10 x image_url JPEG q65 at 1280x704 (the processor's OWN
              smart_resize target for a 1280x720 input, factor patch16*merge2)

Engine-direct 127.0.0.1:18300, priority 1, non-blocking of the robot: no
session ids, no gateway, nothing started or stopped.  Sequential; never more
than one request in flight.  A DISTINCT clip per call, so the mm cache cannot
hit.  The load's own first token and prompt_tokens are recorded too, which is
where each transport's token multiplier comes from.
"""
import json, statistics as st, sys, threading, time, urllib.request
from datetime import datetime, timezone

BASE = 'http://127.0.0.1:18300'
MODEL = 'qwen3.8-flash-next'
CLIPS = sys.argv[2] if len(sys.argv) > 2 else '/tmp/clips50'
OUT = '/home/ryan/Repos/Hexapod/bench/50/gx10-1/'

sys.path.insert(0, '/home/ryan/Repos/Hexapod/perception/src')
try:
    from perception.sev import PROMPT
    PROMPT_SRC = 'perception.sev.PROMPT (imported)'
except Exception:
    import re as _re
    _t = open('/home/ryan/Repos/Hexapod/perception/src/perception/sev.py').read()
    _mm = _re.search(r'^PROMPT = \((.*?)^\)', _t, _re.S | _re.M)
    PROMPT = eval('(' + _mm.group(1) + ')')
    PROMPT_SRC = 'perception.sev.PROMPT (parsed)'

def utc(): return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'

def mget():
    t = urllib.request.urlopen(BASE + '/metrics', timeout=10).read().decode()
    o = {}
    for l in t.split('\n'):
        if l.startswith('vllm:num_requests_running'): o['run'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:num_requests_waiting{'): o['wait'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:time_to_first_token_seconds_count'): o['ttft_n'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:prefix_cache_queries_total'): o['q'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:prefix_cache_hits_total'): o['h'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:mm_cache_queries'): o['mmq'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:mm_cache_hits'): o['mmh'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:request_prefill_time_seconds_sum'): o['pf_s'] = float(l.rsplit(' ', 1)[1])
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

def wait_idle(limit=30.0):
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
    hdr = time.monotonic() - t_send
    last = None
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
                if (dd.get('content') or dd.get('reasoning_content') or dd.get('tool_calls')):
                    return {'send_off': t_send - t_ref, 'ttft_s': off, 'headers_s': hdr,
                            'usage': last, 'bytes_sent': len(d)}
    finally:
        resp.close()
    return {'send_off': t_send - t_ref, 'ttft_s': None, 'headers_s': hdr,
            'usage': last, 'bytes_sent': len(d)}

COMMON = {'model': MODEL, 'priority': 1,
          'chat_template_kwargs': {'enable_thinking': False},
          'max_tokens': 256, 'temperature': 0.2, 'stream': True,
          'stream_options': {'include_usage': True, 'continuous_usage_stats': True}}

def body_video(b64):
    return dict(COMMON, messages=[{'role': 'user', 'content': [
        {'type': 'video_url', 'video_url': {'url': 'data:video/mp4;base64,' + b64}},
        {'type': 'text', 'text': PROMPT}]}])

def body_frames(jpegs):
    parts = [{'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + j}}
             for j in jpegs]
    parts.append({'type': 'text', 'text': PROMPT})
    return dict(COMMON, messages=[{'role': 'user', 'content': parts}])

def load(c):
    import base64 as b
    mp4 = b.b64encode(open('%s/clip%02d.mp4' % (CLIPS, c), 'rb').read()).decode('ascii')
    fj = json.load(open('%s/clip%02d.frames.json' % (CLIPS, c)))
    return mp4, fj

def main():
    arms = sys.argv[1].split(',')
    runs = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    out = {'started': utc(), 'arms': {}, 'runs': runs, 'clips_dir': CLIPS,
           'tag': __import__('os').environ.get('TAG', '')}
    import os
    cidx = int(os.environ.get('CLIP_START', '0'))
    for arm in arms:
        rows = []
        for i in range(runs):
            ok, m0 = wait_idle()
            mp4, fj = load(cidx); cidx += 1
            b = {'video': lambda: body_video(mp4),
                 'frames': lambda: body_frames(fj['native']),
                 'frames_t': lambda: body_frames(fj['target'])}[arm]()
            t_ref = time.monotonic()
            pol = Poller(t_ref); pol.start()
            try:
                L = stream(b, t_ref)
            except Exception as e:
                L = {'error': repr(e)}
            pol.stop.set(); pol.join(timeout=2)
            m1 = mget()
            adm = pol.first_running()
            u = L.get('usage') or {}
            row = {'i': i, 'clip': cidx - 1, 't': utc(), 'arm': arm,
                   'admission_s': adm, 'ttft_s': L.get('ttft_s'),
                   'headers_s': L.get('headers_s'),
                   'engine_s': (L['ttft_s'] - adm) if (adm is not None and L.get('ttft_s')) else None,
                   'prompt_tokens': u.get('prompt_tokens'),
                   'cached_tokens': (u.get('prompt_tokens_details') or {}).get('cached_tokens'),
                   'body_bytes': L.get('bytes_sent'),
                   'pc_queries_d': m1['q'] - m0['q'], 'pc_hits_d': m1['h'] - m0['h'],
                   'mm_q_d': m1.get('mmq', 0) - m0.get('mmq', 0),
                   'mm_h_d': m1.get('mmh', 0) - m0.get('mmh', 0),
                   'engine_ttft_n_d': m1['ttft_n'] - m0['ttft_n'],
                   'prefill_sum_d': m1['pf_s'] - m0['pf_s'],
                   'idle_before': ok, 'max_running': pol.max_running(),
                   'poll_n': len(pol.samples), 'error': L.get('error')}
            rows.append(row)
            print('  %-9s[%d] clip%02d admit=%s ttft=%s engine=%s prompt=%s mm_hits=%s '
                  'body=%dkB eng_n=%d maxrun=%s%s'
                  % (arm, i, row['clip'],
                     ('%.3f' % adm) if adm is not None else '-',
                     ('%.3f' % row['ttft_s']) if row['ttft_s'] else '-',
                     ('%.3f' % row['engine_s']) if row['engine_s'] else '-',
                     row['prompt_tokens'], row['mm_h_d'], (row['body_bytes'] or 0)//1024,
                     row['engine_ttft_n_d'], row['max_running'],
                     '' if ok else '  NOT-IDLE'), flush=True)
            time.sleep(2.5)
        keep = [r for r in rows if r['admission_s'] is not None
                and r['engine_ttft_n_d'] == 1 and r['mm_h_d'] == 0 and r['idle_before']]
        a = sorted(r['admission_s'] for r in keep)
        t = sorted(r['ttft_s'] for r in keep if r['ttft_s'])
        p = sorted(r['prompt_tokens'] for r in keep if r['prompt_tokens'])
        out['arms'][arm] = {'rows': rows, 'kept_n': len(keep),
            'admission_p50_s': st.median(a) if a else None,
            'admission_span_s': [a[0], a[-1]] if a else None,
            'ttft_p50_s': st.median(t) if t else None,
            'prompt_tokens_p50': st.median(p) if p else None,
            'prompt_tokens_span': [p[0], p[-1]] if p else None}
        s = out['arms'][arm]
        print('arm %-9s kept n=%d/%d  admission p50=%s ms span=%s  ttft p50=%s ms  '
              'prompt_tokens p50=%s span=%s\n'
              % (arm, len(keep), len(rows),
                 round(s['admission_p50_s']*1000) if a else None,
                 [round(x*1000) for x in s['admission_span_s']] if a else None,
                 round(s['ttft_p50_s']*1000) if t else None,
                 s['prompt_tokens_p50'], s['prompt_tokens_span']), flush=True)
    json.dump(out, open(OUT + 'frontend_%s%s.json' % ('-'.join(arms), out['tag']), 'w'), indent=1)
    print('wrote frontend_%s%s.json' % ('-'.join(arms), out['tag']))

main()
