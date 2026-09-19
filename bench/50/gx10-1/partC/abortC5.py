#!/usr/bin/env python3
"""Task 50 Part C item (3): what a voice turn pays beside a 960x540 clip, with
and WITHOUT an abort at voice onset.

THE PROBE IS TASK 49 PART D's, VERBATIM IN SHAPE: the 17,608-token stable bench
prefix from bench/46/gx10-1/prompt.json + a distinct tail per call, the nine
real tool specs, priority 0, thinking off, max_tokens 512, thinking_token_budget
21, streaming, send -> first delta, aborted there.  So Part C's numbers are on
the same ruler as Part D's +2.40 s at 1280x720.

THE LOAD is a REAL clip: the golden head-camera sequence
~/bench-archive/31/34-c3-enter-dwell-leave decimated to SAMPLE_HZ=2.0 and built
through the PRODUCTION `sev.build_clip` at max_edge=960, sent with SEV's own
transport (one video_url mp4v data URI + sev.PROMPT, priority 1).  A DISTINCT
window per trial so the frontend mm cache cannot hit.

THE ABORT IS IN THIS HARNESS AND NOWHERE ELSE.  Nothing on the robot changes:
the bench client opens its own socket for the clip and, in the `abort` arm,
shuts that socket down at the instant the probe is sent -- i.e. at simulated
voice onset, 0.30 s into the clip's lifetime, which Part D established is
inside the API server's multimodal preprocessing and BEFORE the engine has the
request at all.

ARMS (interleaved round-robin so engine drift cannot land on one arm):
  base    probe alone at verified idle           -> the floor
  hold    clip + probe at 0.30 s, clip NOT aborted
  abort   clip + probe at 0.30 s, clip socket shut down at that instant
"""
import base64, json, os, socket, statistics as st, sys, threading, time
import http.client, urllib.request
from datetime import datetime, timezone

sys.path.insert(0, '/home/ryan/Repos/Hexapod/perception/src')
from perception.sev import build_clip, SAMPLE_HZ, PROMPT

BASE = 'http://127.0.0.1:18300'
HOST, PORT = '127.0.0.1', 18300
MODEL = 'qwen3.8-flash-next'
P46 = '/home/ryan/Repos/Hexapod/bench/46/gx10-1/'
SEQ = os.path.expanduser('~/bench-archive/31/34-c3-enter-dwell-leave')
OUT = '/home/ryan/Repos/Hexapod/bench/50/gx10-1/partC/'
EDGE, NF, LEAD = 960, 5, 0.30
SPEC = json.load(open(P46 + 'prompt.json'))
TOOLS = SPEC['tools']
assert len(TOOLS) == 9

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
    def bracket(self, off):
        b = [s for s in self.samples if s[0] <= off]; a = [s for s in self.samples if s[0] > off]
        return (b[-1] if b else None), (a[0] if a else None)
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

def probe_body(tail):
    return {'model': MODEL,
            'messages': [{'role': 'system', 'content': SPEC['prefix']},
                         {'role': 'user', 'content': tail}],
            'priority': 0, 'chat_template_kwargs': {'enable_thinking': False},
            'max_tokens': 512, 'thinking_token_budget': 21, 'tools': TOOLS,
            'stream': True,
            'stream_options': {'include_usage': True, 'continuous_usage_stats': True}}

def clip_body(b64):
    return {'model': MODEL, 'priority': 1,
            'chat_template_kwargs': {'enable_thinking': False},
            'max_tokens': 256, 'temperature': 0.2, 'stream': True,
            'stream_options': {'include_usage': True, 'continuous_usage_stats': True},
            'messages': [{'role': 'user', 'content': [
                {'type': 'video_url', 'video_url': {'url': 'data:video/mp4;base64,' + b64}},
                {'type': 'text', 'text': PROMPT}]}]}

def stream(body, t_ref, timeout=300.0):
    d = json.dumps(body).encode()
    r = urllib.request.Request(BASE + '/v1/chat/completions', data=d,
                               headers={'Content-Type': 'application/json'})
    t_send = time.monotonic()
    resp = urllib.request.urlopen(r, timeout=timeout)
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
                    return {'send_off': t_send - t_ref, 'ttft_s': off, 'usage': last,
                            'first_off': (t_send - t_ref) + off}
    finally:
        resp.close()
    return {'send_off': t_send - t_ref, 'ttft_s': None, 'usage': last, 'first_off': None}

class AbortableCall(threading.Thread):
    """The clip, on a socket this harness owns, so it can be cut at will.

    `abort()` is a TCP shutdown+close of that socket -- exactly what a client
    that goes away looks like to the server.  Nothing on the robot is touched.
    """
    def __init__(self, body, t_ref):
        super().__init__(daemon=True)
        self.body = json.dumps(body).encode(); self.t_ref = t_ref
        self.conn = None; self.res = {}; self.aborted_off = None
        self.sent = threading.Event()
    def run(self):
        t_send = time.monotonic()
        self.res['send_off'] = t_send - self.t_ref
        try:
            self.conn = http.client.HTTPConnection(HOST, PORT, timeout=300)
            self.conn.connect()
            self.conn.request('POST', '/v1/chat/completions', body=self.body,
                              headers={'Content-Type': 'application/json',
                                       'Content-Length': str(len(self.body))})
            self.sent.set()
            r = self.conn.getresponse()
            self.res['headers_off'] = time.monotonic() - self.t_ref
            last = None
            for raw in r:
                line = raw.decode('utf-8', 'replace').strip()
                if not line.startswith('data:'): continue
                p = line[5:].strip()
                if p == '[DONE]': break
                o = json.loads(p)
                if o.get('usage'): last = o['usage']
                for ch in o.get('choices') or []:
                    dd = ch.get('delta') or {}
                    if (dd.get('content') or dd.get('reasoning_content')) and 'first_off' not in self.res:
                        self.res['first_off'] = time.monotonic() - self.t_ref
            self.res['usage'] = last
        except Exception as e:
            self.res['error'] = repr(e)
        finally:
            self.sent.set()
            try: self.conn.close()
            except Exception: pass
    def abort(self):
        self.aborted_off = time.monotonic() - self.t_ref
        try:
            s = self.conn.sock if self.conn else None
            if s is not None:
                s.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        try:
            if self.conn: self.conn.close()
        except Exception:
            pass

# ---- clip windows, distinct per trial ----------------------------------
rows_j = [json.loads(l) for l in open(SEQ + '/manifest.jsonl')]
fresh = [r for r in rows_j if r['kind'] == 'fresh']
period = 1.0 / SAMPLE_HZ

def clip_at(start_s):
    picked, nxt = [], start_s
    for r in fresh:
        if r['t'] >= nxt - 1e-9:
            picked.append(r); nxt = r['t'] + period
            if len(picked) == NF: break
    if len(picked) != NF: return None
    frames = [(r['t'], open(os.path.join(SEQ, r['file']), 'rb').read()) for r in picked]
    c = build_clip(frames, fps=SAMPLE_HZ, max_edge=EDGE)
    return c, base64.b64encode(c.mp4).decode('ascii'), picked[0]['t']

RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 14
import random
rng = random.Random(5055)
tails = SPEC['tails']
out = {'started': utc(), 'edge': EDGE, 'frames': NF, 'lead_s': LEAD,
       'sequence': SEQ, 'probe': 'task 49 Part D probe, verbatim shape',
       'runs_requested': RUNS, 'rows': []}

# warm the probe's stable prefix once, discarded
try:
    w = stream(probe_body(SPEC['warm_tail']), time.monotonic())
    print('# probe-prefix warm-up (DISCARDED) ttft=%.3f prompt=%s'
          % (w['ttft_s'] or -1, (w['usage'] or {}).get('prompt_tokens')), flush=True)
except Exception as e:
    print('# warm-up failed %r' % (e,))
time.sleep(1.0)

start_cursor = 1.0
for k in range(RUNS):
    for arm in ('base', 'hold', 'abort'):
        tail = '%08x\n' % rng.getrandbits(32) + tails[k % len(tails)]
        ok, m0 = wait_idle()
        t_ref = time.monotonic()
        pol = Poller(t_ref); pol.start()
        cl = None; ab = None; cw = None
        if arm != 'base':
            got = clip_at(start_cursor); start_cursor += 1.1
            if start_cursor > 118.0: start_cursor = 1.0
            if got is None:
                pol.stop.set(); continue
            cobj, b64, t0 = got
            cw = {'wh': [cobj.width, cobj.height], 'mp4_bytes': len(cobj.mp4),
                  'start_s': t0}
            ab = AbortableCall(clip_body(b64), t_ref); ab.start()
            ab.sent.wait(timeout=30.0)
        while time.monotonic() - t_ref < LEAD:
            time.sleep(0.002)
        if arm == 'abort' and ab is not None:
            ab.abort()
        try:
            p = stream(probe_body(tail), t_ref)
            perr = None
        except Exception as e:
            p = {'send_off': None, 'ttft_s': None, 'usage': None}; perr = repr(e)
        if ab is not None:
            ab.join(timeout=300)
        pol.stop.set(); pol.join(timeout=2)
        m1 = mget()
        before, after = pol.bracket(p['send_off']) if p.get('send_off') is not None else (None, None)
        fr = pol.first_running()
        u = p.get('usage') or {}
        row = {'k': k, 'arm': arm, 't': utc(), 'probe_ttft_s': p.get('ttft_s'),
               'probe_send_off': p.get('send_off'), 'probe_prompt_tokens': u.get('prompt_tokens'),
               'probe_error': perr, 'clip': cw,
               'clip_res': (dict(ab.res) if ab else None),
               'clip_aborted_off': (ab.aborted_off if ab else None),
               'clip_prompt_tokens': ((ab.res.get('usage') or {}).get('prompt_tokens') if ab else None),
               'first_running_off': fr, 'running_at_send': (before[1] if before else None),
               'sample_before_send': before, 'sample_after_send': after,
               'max_running': pol.max_running(), 'poll_n': len(pol.samples),
               'idle_before': ok, 'run_before': m0['run'], 'wait_before': m0['wait'],
               'mm_hits_d': m1['mmh'] - m0['mmh'], 'mm_q_d': m1['mmq'] - m0['mmq'],
               'engine_ttft_n_d': m1['ttft_n'] - m0['ttft_n']}
        if arm == 'base':
            row['kept'] = bool(ok and perr is None and p.get('ttft_s') is not None
                               and row['engine_ttft_n_d'] == 1)
        else:
            # Part D's two witnesses for the FRONT-END arm: the probe was sent
            # while the load was NOT yet in the scheduler, and before the load
            # became RUNNING (or the load never ran at all, which is what a
            # successful abort looks like).
            wit_a = (row['running_at_send'] == 0)
            wit_b = (fr is None) or (p.get('send_off') is not None and p['send_off'] < fr)
            row['witness_running_zero'] = wit_a
            row['witness_pre_admission'] = wit_b
            row['clip_ran'] = (fr is not None)
            row['kept'] = bool(ok and perr is None and p.get('ttft_s') is not None
                               and wit_a and wit_b and row['mm_hits_d'] == 0)
        out['rows'].append(row)
        print('  %-5s[%2d] probe=%7s send@%.3f run@send=%s clip_first_run=%s clip_tok=%s '
              'abort@%s mmh=%s engn=%s idle=%s KEEP=%s'
              % (arm, k, ('%.3f' % p['ttft_s']) if p.get('ttft_s') else 'ERR',
                 p.get('send_off') or -1, row['running_at_send'],
                 ('%.3f' % fr) if fr is not None else '-', row['clip_prompt_tokens'],
                 ('%.3f' % ab.aborted_off) if (ab and ab.aborted_off) else '-',
                 row['mm_hits_d'], row['engine_ttft_n_d'], ok, row['kept']), flush=True)
        time.sleep(2.0)

out['finished'] = utc()
for arm in ('base', 'hold', 'abort'):
    kept = sorted(r['probe_ttft_s'] for r in out['rows'] if r['arm'] == arm and r['kept'])
    allr = sorted(r['probe_ttft_s'] for r in out['rows'] if r['arm'] == arm and r['probe_ttft_s'])
    out['summary_' + arm] = {'kept_n': len(kept), 'of': sum(1 for r in out['rows'] if r['arm'] == arm),
                             'p50': (st.median(kept) if kept else None),
                             'min': (kept[0] if kept else None), 'max': (kept[-1] if kept else None),
                             'all_n': len(allr), 'all_max': (allr[-1] if allr else None),
                             'all_p50': (st.median(allr) if allr else None)}
    print('ARM %-5s kept %d/%d  p50=%s min=%s MAX=%s | all n=%d p50=%s MAX=%s'
          % (arm, len(kept), sum(1 for r in out['rows'] if r['arm'] == arm),
             ('%.3f' % st.median(kept)) if kept else '-',
             ('%.3f' % kept[0]) if kept else '-', ('%.3f' % kept[-1]) if kept else '-',
             len(allr), ('%.3f' % st.median(allr)) if allr else '-',
             ('%.3f' % allr[-1]) if allr else '-'))
json.dump(out, open(OUT + 'abortC5.json', 'w'), indent=1)
print('wrote abortC.json')
