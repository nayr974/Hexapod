#!/usr/bin/env python3
"""Task 50 Part D shared bench library. gx10-1. Nothing on the robot changes.

TIER B IS REACHED ONLY BY ITS HTTP INFERENCE ENDPOINT, the way gist.py's
TierBClient reaches it. Nothing else about gx10-2 is read.
"""
import base64, json, os, socket, sqlite3, sys, threading, time
import urllib.request, urllib.error
from datetime import datetime, timezone

sys.path.insert(0, '/home/ryan/Repos/Hexapod/perception/src')
from perception.sev import build_clip, SAMPLE_HZ, PROMPT

DB   = os.path.expanduser('~/.local/share/hexapod/hexapod.db')
SEQ  = os.path.expanduser('~/bench-archive/31/34-c3-enter-dwell-leave')
OUT  = '/home/ryan/Repos/Hexapod/bench/50/gx10-1/partD/'
P46  = '/home/ryan/Repos/Hexapod/bench/46/gx10-1/'

A_BASE, A_MODEL = 'http://127.0.0.1:18300', 'qwen3.8-flash-next'
B_URL   = os.environ['BRAIN_TIER_B_URL']
B_MODEL = os.environ.get('BRAIN_TIER_B_MODEL', 'tier-b')
B_KEY   = os.environ.get('BRAIN_TIER_B_KEY', '')

EDGE, NF = 960, 8

def utc():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'

def iso_ago(sec):
    return sqlite3.connect('file:%s?mode=ro' % DB, uri=True).execute(
        "select strftime('%%Y-%%m-%%dT%%H:%%M:%%SZ','now','-%d seconds')" % sec).fetchone()[0]

# ---- the quiet gate ----------------------------------------------------
def gate():
    """(ok, reason, marks). Direct reads, ISO cutoffs (CLAUDE.md's rule)."""
    c = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    cut900, cut60 = iso_ago(900), iso_ago(60)
    live = c.execute("""
        with r as (select run_id, max(id) mid from runs where ts >= ? group by run_id)
        select runs.run_id, runs.state, runs.ts from runs join r on runs.id=r.mid
        where runs.state in ('PENDING','STREAMING')""", (cut900,)).fetchall()
    turns60 = c.execute(
        "select ts, session_id, substr(coalesce(text,''),1,30) from turns "
        "where source='voice' and ts >= ? order by id desc", (cut60,)).fetchall()
    runs60 = c.execute("select ts, run_id, state from runs where ts >= ? "
                       "order by id desc limit 3", (cut60,)).fetchall()
    marks = {'max_turn_id': c.execute("select coalesce(max(id),0) from turns").fetchone()[0],
             'max_run_id':  c.execute("select coalesce(max(id),0) from runs").fetchone()[0],
             'last_voice_turn': (c.execute(
                 "select ts from turns where source='voice' order by id desc limit 1"
             ).fetchone() or [None])[0]}
    c.close()
    if live:   return False, 'run live: %r' % (live[:2],), marks
    if turns60:return False, 'voice turn < 60 s: %r' % (turns60[0],), marks
    if runs60: return False, 'runs row < 60 s: %r' % (runs60[0],), marks
    return True, 'quiet', marks

def turn_started_since(marks):
    """A voice turn or any run row appearing after `marks` -- the abort signal."""
    c = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    t = c.execute("select ts,session_id,substr(coalesce(text,''),1,30) from turns "
                  "where id > ? and source='voice'", (marks['max_turn_id'],)).fetchall()
    r = c.execute("select ts,run_id,state from runs where id > ?",
                  (marks['max_run_id'],)).fetchall()
    c.close()
    if t: return 'voice turn: %r' % (t[0],)
    if r: return 'run row: %r' % (r[0],)
    return None

def wait_gate(limit_s=420.0, tag=''):
    t0 = time.monotonic()
    while time.monotonic() - t0 < limit_s:
        ok, why, marks = gate()
        if ok: return marks
        print('# %s gate closed (%s) -- waiting' % (tag, why), flush=True)
        time.sleep(5.0)
    raise SystemExit('gate never opened in %.0fs (%s)' % (limit_s, tag))

# ---- Tier A metrics (local engine only) --------------------------------
def mget():
    t = urllib.request.urlopen(A_BASE + '/metrics', timeout=10).read().decode()
    o = {}
    for l in t.split('\n'):
        if l.startswith('vllm:num_requests_running'): o['run'] = float(l.rsplit(' ',1)[1])
        elif l.startswith('vllm:num_requests_waiting{'): o['wait'] = float(l.rsplit(' ',1)[1])
        elif l.startswith('vllm:time_to_first_token_seconds_count'): o['ttft_n'] = float(l.rsplit(' ',1)[1])
        elif l.startswith('vllm:mm_cache_queries'): o['mmq'] = float(l.rsplit(' ',1)[1])
        elif l.startswith('vllm:mm_cache_hits'): o['mmh'] = float(l.rsplit(' ',1)[1])
    return o

class Poller(threading.Thread):
    def __init__(self, t_ref):
        super().__init__(daemon=True)
        self.t_ref = t_ref; self.samples = []; self.stop = threading.Event()
    def run(self):
        while not self.stop.is_set():
            try:
                m = mget(); self.samples.append((time.monotonic()-self.t_ref, m['run'], m['wait']))
            except Exception: pass
            self.stop.wait(0.01)
    def first_running(self):
        for s in self.samples:
            if s[1] >= 1: return s[0]
        return None

def wait_idle_A(limit=90.0):
    t0 = time.monotonic()
    while time.monotonic()-t0 < limit:
        try:
            m = mget()
            if m['run'] == 0 and m['wait'] == 0: return True, m
        except Exception: pass
        time.sleep(0.25)
    return False, mget()

# ---- the clips ---------------------------------------------------------
_rows = [json.loads(l) for l in open(SEQ + '/manifest.jsonl')]
_fresh = [r for r in _rows if r['kind'] == 'fresh']

def clip_at(start_s, nf=NF, edge=EDGE):
    picked, nxt, period = [], start_s, 1.0/SAMPLE_HZ
    for r in _fresh:
        if r['t'] >= nxt - 1e-9:
            picked.append(r); nxt = r['t'] + period
            if len(picked) == nf: break
    if len(picked) != nf: return None
    frames = [(r['t'], open(os.path.join(SEQ, r['file']), 'rb').read()) for r in picked]
    c = build_clip(frames, fps=SAMPLE_HZ, max_edge=edge)
    return c, base64.b64encode(c.mp4).decode('ascii'), picked[0]['t']

def clip_body(model, b64):
    """sev.TierAClient's body, verbatim, plus streaming for a TTFT read."""
    return {'model': model, 'priority': 1,
            'chat_template_kwargs': {'enable_thinking': False},
            'max_tokens': 256, 'temperature': 0.2, 'stream': True,
            'stream_options': {'include_usage': True, 'continuous_usage_stats': True},
            'messages': [{'role': 'user', 'content': [
                {'type': 'video_url', 'video_url': {'url': 'data:video/mp4;base64,' + b64}},
                {'type': 'text', 'text': PROMPT}]}]}

# ---- one streamed call, to either tier --------------------------------
def stream(base, body, key='', timeout=300.0):
    d = json.dumps(body).encode()
    h = {'Content-Type': 'application/json'}
    if key: h['Authorization'] = 'Bearer ' + key
    r = urllib.request.Request(base.rstrip('/') + '/v1/chat/completions', data=d, headers=h)
    t_utc0 = utc(); t_send = time.monotonic()
    out = {'utc_send': t_utc0, 'ttft_s': None, 'text': '', 'usage': None, 'err': None}
    try:
        resp = urllib.request.urlopen(r, timeout=timeout)
        for raw in resp:
            line = raw.decode('utf-8', 'replace').strip()
            if not line.startswith('data:'): continue
            p = line[5:].strip()
            if p == '[DONE]': break
            try: j = json.loads(p)
            except Exception: continue
            if j.get('usage'): out['usage'] = j['usage']
            for ch in j.get('choices') or []:
                dl = (ch.get('delta') or {}).get('content')
                if dl:
                    if out['ttft_s'] is None: out['ttft_s'] = time.monotonic()-t_send
                    out['text'] += dl
        resp.close()
    except Exception as e:
        out['err'] = '%s: %s' % (type(e).__name__, e)
    out['call_ms'] = (time.monotonic()-t_send)*1000.0
    out['utc_end'] = utc()
    return out
