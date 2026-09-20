#!/usr/bin/env python3
"""Task 54 Part D: does vllm:request_success_total{finished_reason="abort"}
increment when a client disconnects mid-request?

ONE request.  A real 960x540 f8 clip through the PIXEL front end (video_url
base64 mp4 data URI), SEV's own transport shape, priority 1, max_tokens 256,
temperature 0.2, streaming -- i.e. the shape SEV sends 30-40x/hour.
NO video_embeds.  Nothing malformed.

The abort is socket.shutdown(SHUT_RDWR) on a socket this harness owns, the
primitive of bench/50/gx10-1/partC/abortC5.py:174-183.  It is fired only AFTER
the request is admitted AND GENERATING -- specifically on the 3rd content delta
(or first_token+0.30 s, whichever comes first), which is ~2 s after send
completion, well past the ~0.09 s admission window and far past the upload.

SCRAPE -> ABORT -> SCRAPE.  Full /metrics text kept both sides; every counter
diffed, not just the abort series.

QUIET GATE is checked IN THIS PROCESS, immediately before the send.
"""
import base64, hashlib, json, os, socket, sqlite3, sys, threading, time
import http.client, urllib.request
from datetime import datetime, timezone

BASE = 'http://127.0.0.1:18300'
HOST, PORT = '127.0.0.1', 18300
MODEL = 'qwen3.8-flash-next'
OUT = '/home/ryan/Repos/Hexapod/bench/54/gx10-1/D-abort/'
CLIP = '/var/tmp/t53-clips-gx10-1/off054-f8.mp4'
CLIP_SHA = '8ef87ab91f8da5657c0b78c6e0e53d2ad407f546c60cc7d3b8199b10d1e9a7a0'
DB = '/home/ryan/.local/share/hexapod/hexapod.db'

sys.path.insert(0, '/home/ryan/Repos/Hexapod/perception/src')
from perception.sev import PROMPT

def utc():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'

def scrape():
    return urllib.request.urlopen(BASE + '/metrics', timeout=15).read().decode()

def parse(txt):
    d = {}
    for l in txt.split('\n'):
        l = l.strip()
        if not l or l.startswith('#'): continue
        try:
            k, v = l.rsplit(' ', 1); d[k] = float(v)
        except Exception: pass
    return d

def occupancy():
    d = parse(scrape())
    r = w = None
    for k, v in d.items():
        if k.startswith('vllm:num_requests_running'): r = v
        elif k.startswith('vllm:num_requests_waiting{'): w = v
    return r, w

# ---------------- quiet gate, in this process, in this call -------------
def quiet_gate():
    g = {'checked_at': utc()}
    con = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    # CONTROL: the double-decode form must be non-zero, or the gate is blind.
    g['control_model_gateway_rows_total'] = con.execute(
        "select count(*) from ledger where source='model_gateway'"
        " and json_extract(json_extract(json,'$'),'$.method') is not null").fetchone()[0]
    g['control_gateway_turn_marks_total'] = con.execute(
        "select count(*) from ledger where source='gateway'"
        " and json_extract(json,'$.event')='turn_marks'").fetchone()[0]
    # A HUMAN turn: gateway turn_marks anchored on speech_end.
    g['last_speech_end_anchor_ts'] = con.execute(
        "select max(json_extract(json,'$.anchor_ts')) from ledger where source='gateway'"
        " and json_extract(json,'$.event')='turn_marks'"
        " and json_extract(json,'$.anchor')='speech_end'").fetchone()[0]
    g['speech_end_rows_last_5min'] = con.execute(
        "select count(*) from ledger where source='gateway'"
        " and json_extract(json,'$.event')='turn_marks'"
        " and json_extract(json,'$.anchor')='speech_end'"
        " and ts >= strftime('%Y-%m-%dT%H:%M:%SZ','now','-5 minutes')").fetchone()[0]
    g['model_gateway_rows_last_60s'] = con.execute(
        "select count(*) from ledger where source='model_gateway'"
        " and ts >= strftime('%Y-%m-%dT%H:%M:%SZ','now','-60 seconds')").fetchone()[0]
    g['last_model_gateway_ts'] = con.execute(
        "select max(ts) from ledger where source='model_gateway'").fetchone()[0]
    con.close()
    g['engine_running'], g['engine_waiting'] = occupancy()
    g['pass'] = (g['control_model_gateway_rows_total'] > 0
                 and g['control_gateway_turn_marks_total'] > 0
                 and g['speech_end_rows_last_5min'] == 0
                 and g['engine_running'] == 0 and g['engine_waiting'] == 0)
    return g

# ---------------- occupancy poller --------------------------------------
class Poller(threading.Thread):
    def __init__(self, t_ref):
        super().__init__(daemon=True)
        self.t_ref = t_ref; self.samples = []; self.stop = threading.Event()
    def run(self):
        while not self.stop.is_set():
            try:
                r, w = occupancy()
                self.samples.append((round(time.monotonic() - self.t_ref, 3), r, w))
            except Exception: pass
            self.stop.wait(0.10)

# ---------------- the abortable call ------------------------------------
class Call(threading.Thread):
    def __init__(self, body, t_ref):
        super().__init__(daemon=True)
        self.body = json.dumps(body).encode(); self.t_ref = t_ref
        self.conn = None; self.res = {'deltas': 0, 'text': ''}
        self.sent = threading.Event(); self.gen = threading.Event()
        self.ready_to_abort = threading.Event()
        self.aborted_off = None; self.finished_naturally = False
    def run(self):
        try:
            self.conn = http.client.HTTPConnection(HOST, PORT, timeout=300)
            self.conn.connect()
            t0 = time.monotonic()
            self.conn.request('POST', '/v1/chat/completions', body=self.body,
                              headers={'Content-Type': 'application/json',
                                       'Content-Length': str(len(self.body))})
            self.res['send_complete_off'] = time.monotonic() - self.t_ref
            self.res['send_ms'] = (time.monotonic() - t0) * 1000.0
            self.sent.set()
            r = self.conn.getresponse()
            self.res['status'] = r.status
            self.res['headers_off'] = time.monotonic() - self.t_ref
            last = None
            for raw in r:
                line = raw.decode('utf-8', 'replace').strip()
                if not line.startswith('data:'): continue
                p = line[5:].strip()
                if p == '[DONE]':
                    self.finished_naturally = True; break
                o = json.loads(p)
                if o.get('usage'): last = o['usage']
                for ch in o.get('choices') or []:
                    dd = ch.get('delta') or {}
                    c = dd.get('content') or dd.get('reasoning_content')
                    if ch.get('finish_reason'):
                        self.res['finish_reason'] = ch['finish_reason']
                        self.finished_naturally = True
                    if c:
                        self.res['deltas'] += 1
                        self.res['text'] += c
                        if self.res['deltas'] == 1:
                            self.res['first_delta_off'] = time.monotonic() - self.t_ref
                            self.gen.set()
                        if self.res['deltas'] >= 3:
                            self.ready_to_abort.set()
            self.res['usage'] = last
        except Exception as e:
            self.res['error'] = repr(e)
        finally:
            self.sent.set(); self.gen.set(); self.ready_to_abort.set()
    def abort(self):
        self.abort_stamp = utc()
        self.aborted_off = time.monotonic() - self.t_ref
        s = self.conn.sock if self.conn else None
        if s is not None:
            s.shutdown(socket.SHUT_RDWR)

# ---------------- run ----------------------------------------------------
raw = open(CLIP, 'rb').read()
sha = hashlib.sha256(raw).hexdigest()
assert sha == CLIP_SHA, (sha, CLIP_SHA)
b64 = base64.b64encode(raw).decode('ascii')

rec = {'task': '54 Part D: does the abort counter increment on client disconnect?',
       'started': utc(), 'endpoint': BASE, 'model': MODEL,
       'clip': {'path': CLIP, 'sha256': sha, 'bytes': len(raw),
                'offset_s': 54, 'frames': 8, 'wxh': '960x540',
                'ledger_status_tier_A': 'SPENT before this run (53 F.3); no coldness at stake'},
       'abort_primitive': 'socket.shutdown(SHUT_RDWR), bench/50/gx10-1/partC/abortC5.py:174-183',
       'request_shape': 'video_url base64 mp4 data URI + sev.PROMPT, priority 1, '
                        'max_tokens 256, temperature 0.2, stream -- SEV transport shape. '
                        'NO video_embeds.'}

gate = quiet_gate()
rec['quiet_gate'] = gate
print(json.dumps(gate, indent=1), flush=True)
if not gate['pass']:
    rec['aborted_before_send'] = 'QUIET GATE FAILED -- nothing sent'
    json.dump(rec, open(OUT + 'D-raw.json', 'w'), indent=1)
    print('GATE FAILED, nothing sent'); sys.exit(1)

before_txt = scrape()
rec['before_scrape_ts'] = utc()
open(OUT + 'metrics-before.txt', 'w').write(before_txt)

body = {'model': MODEL, 'priority': 1,
        'chat_template_kwargs': {'enable_thinking': False},
        'max_tokens': 256, 'temperature': 0.2, 'stream': True,
        'stream_options': {'include_usage': True, 'continuous_usage_stats': True},
        'messages': [{'role': 'user', 'content': [
            {'type': 'video_url', 'video_url': {'url': 'data:video/mp4;base64,' + b64}},
            {'type': 'text', 'text': PROMPT}]}]}

t_ref = time.monotonic()
pol = Poller(t_ref); pol.start()
rec['send_stamp'] = utc()
call = Call(body, t_ref); call.start()
call.sent.wait(120)
rec['send_complete_stamp'] = utc()

# wait for GENERATING: first content delta proves admission + decode.
got = call.gen.wait(180)
rec['generating_stamp'] = utc()
# then the 3rd delta, or first_delta + 0.30 s -- whichever first.
call.ready_to_abort.wait(0.30)

if call.is_alive() and not call.finished_naturally and call.conn is not None:
    call.abort()
    rec['abort_stamp'] = call.abort_stamp
    rec['abort_off_s'] = round(call.aborted_off, 4)
    rec['elapsed_send_complete_to_abort_s'] = round(
        call.aborted_off - call.res.get('send_complete_off', 0.0), 4)
    rec['elapsed_first_delta_to_abort_s'] = round(
        call.aborted_off - call.res.get('first_delta_off', call.aborted_off), 4)
    rec['deltas_before_abort'] = call.res['deltas']
    rec['abort_fired'] = True
else:
    rec['abort_fired'] = False
    rec['VOID'] = ('request finished naturally before the abort could fire -- '
                   'this trial does not test the counter')

call.join(30)
rec['call'] = {k: v for k, v in call.res.items()}
rec['call']['finished_naturally'] = call.finished_naturally

# let the engine settle and the abort propagate
time.sleep(8.0)
pol.stop.set(); pol.join(5)
rec['occupancy_timeline'] = pol.samples

after_txt = scrape()
rec['after_scrape_ts'] = utc()
open(OUT + 'metrics-after.txt', 'w').write(after_txt)

b, a = parse(before_txt), parse(after_txt)
moved = {}
for k in sorted(set(b) | set(a)):
    vb, va = b.get(k), a.get(k)
    if vb != va: moved[k] = {'before': vb, 'after': va,
                             'delta': (None if vb is None or va is None else round(va - vb, 6))}
rec['counters_moved'] = moved
watch = ['stop', 'length', 'abort', 'error', 'repetition']
rec['abort_series'] = {}
for k in b:
    if k.startswith('vllm:request_success_total'):
        rec['abort_series'][k] = {'before': b[k], 'after': a.get(k)}
json.dump(rec, open(OUT + 'D-raw.json', 'w'), indent=1)

print('\n=== request_success_total ===')
for k, v in rec['abort_series'].items():
    print('%-90s %s -> %s' % (k.split('{')[1].split(',')[1], v['before'], v['after']))
print('\nabort fired: %s  off=%s  since_send_complete=%s  deltas=%s'
      % (rec.get('abort_fired'), rec.get('abort_off_s'),
         rec.get('elapsed_send_complete_to_abort_s'), rec.get('deltas_before_abort')))
print('stamp:', rec.get('abort_stamp'))
print('\n=== counters that moved (%d) ===' % len(moved))
for k, v in moved.items():
    print('%-100s %s -> %s  (%s)' % (k[:100], v['before'], v['after'], v['delta']))
