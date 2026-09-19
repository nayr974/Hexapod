#!/usr/bin/env python3
"""Task 49 item (3), gx10-1 -- the prefill-contention cost curve.

PROBE  task 46 arm 1, reused verbatim in shape: the 17,608-token stable bench
       prefix from bench/46/gx10-1/prompt.json + a DIFFERENT tail per call, the
       nine real tool specs, priority 0, thinking off, max_tokens 512,
       thinking_token_budget 21, streaming, send -> first delta, aborted there.
       `continuous_usage_stats` is added (and is identical in every arm) so the
       probe's OWN prompt_tokens / cached_tokens arrive with the first delta --
       a per-request read, immune to the concurrent load, unlike a /metrics
       prefix-cache delta.

LOAD   priority 1, a fixed warm 12k system prefix + a novel history region sized
       so the call carries N uncached tokens, N in {800, 4000, 10000}.  Started
       first; the probe is sent only once /metrics says it is admitted
       (num_requests_running >= 1) and BEFORE its own first token -- i.e. inside
       its prefill.  Both facts recorded per trial, and a trial that fails
       either is reported, not silently kept.

Engine-direct on 127.0.0.1:18300.  No session ids, no gateway, no robot.
Nothing started, stopped, restarted.  Sequential: never more than the load and
the one probe in flight.
"""
import json, random, statistics as st, sys, threading, time, urllib.request
from datetime import datetime, timezone

BASE  = 'http://127.0.0.1:18300'
MODEL = 'qwen3.8-flash-next'
P46   = '/home/ryan/Repos/Hexapod/bench/46/gx10-1/'
OUT   = '/home/ryan/Repos/Hexapod/bench/49/gx10-1/bench/'
BRAIN_LOG = '/home/ryan/.local/state/hexapod/log/brain.log'

SPEC  = json.load(open(P46 + 'prompt.json'))       # probe: prefix, tails, 9 tools
SWEEP = json.load(open(P46 + 'sweep_base.json'))   # load: prefix12k
TOOLS = SPEC['tools']
assert len(TOOLS) == 9

def utc(): return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'

def post(path, body, timeout=120):
    d = json.dumps(body).encode()
    r = urllib.request.Request(BASE + path, data=d, headers={'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(r, timeout=timeout))

def bare(text):
    return int(post('/tokenize', {'model': MODEL, 'prompt': text,
                                  'add_special_tokens': False})['count'])

def mget():
    t = urllib.request.urlopen(BASE + '/metrics', timeout=10).read().decode()
    o = {}
    for l in t.split('\n'):
        if l.startswith('vllm:num_requests_running'): o['run'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:num_requests_waiting{'): o['wait'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:time_to_first_token_seconds_count'): o['ttft_n'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:prefix_cache_queries_total'): o['q'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:prefix_cache_hits_total'): o['h'] = float(l.rsplit(' ', 1)[1])
        # the discriminator: WAITING-phase time vs PREFILL-phase time, so a
        # large send->first-token with ~0 queue and small prefill says the time
        # went somewhere the engine never saw it.
        elif l.startswith('vllm:request_queue_time_seconds_sum'): o['qt_s'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:request_queue_time_seconds_count'): o['qt_n'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:request_prefill_time_seconds_sum'): o['pf_s'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:request_prefill_time_seconds_count'): o['pf_n'] = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:request_inference_time_seconds_sum'): o['if_s'] = float(l.rsplit(' ', 1)[1])
    return o

def brain_turns():
    import os
    size = os.path.getsize(BRAIN_LOG)
    with open(BRAIN_LOG, 'rb') as f:
        f.seek(max(0, size - (1 << 20)))
        blob = f.read().decode('utf-8', 'replace')
    return sum(1 for l in blob.split('\n') if 'yield: ambient jobs held (first token' in l)

# ---------------------------------------------------------------- one call
def stream(body, t_ref, timeout=300.0):
    """send -> first delta; aborted there.  Times are offsets from t_ref
    (a shared monotonic origin), so load and probe are on one clock."""
    d = json.dumps(body).encode()
    r = urllib.request.Request(BASE + '/v1/chat/completions', data=d,
                               headers={'Content-Type': 'application/json'})
    t_send = time.monotonic()
    resp = urllib.request.urlopen(r, timeout=timeout)
    hdr = time.monotonic() - t_send
    ttft = None; usage = None; last = None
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
                if (dd.get('content') or dd.get('reasoning_content') or dd.get('tool_calls')) \
                        and ttft is None:
                    ttft = off; usage = last
                    return {'send_off': t_send - t_ref, 'ttft_s': ttft, 'headers_s': hdr,
                            'usage': usage, 'first_off': (t_send - t_ref) + ttft}
    finally:
        resp.close()
    return {'send_off': t_send - t_ref, 'ttft_s': ttft, 'headers_s': hdr,
            'usage': last, 'first_off': None}

def probe_body(tail):
    return {'model': MODEL,
            'messages': [{'role': 'system', 'content': SPEC['prefix']},
                         {'role': 'user', 'content': tail}],
            'priority': 0, 'chat_template_kwargs': {'enable_thinking': False},
            'max_tokens': 512, 'thinking_token_budget': 21, 'tools': TOOLS,
            'stream': True,
            'stream_options': {'include_usage': True, 'continuous_usage_stats': True}}

CLIPS = '/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/clips/'
SEV_PROMPT = None   # filled from perception.sev's own PROMPT constant

def clip_body(mp4_b64):
    """perception/src/perception/sev.py TierAClient.complete's body, verbatim in
    shape (priority 1, thinking off, max_tokens 256, temperature 0.2) with
    sev.clip_messages' single video_url data-URI part + PROMPT.  The one
    deviation: stream=True, so the load's own first-token time is measurable
    and so decode never runs on the shared engine."""
    return {'model': MODEL,
            'messages': [{'role': 'user', 'content': [
                {'type': 'video_url', 'video_url': {'url': 'data:video/mp4;base64,' + mp4_b64}},
                {'type': 'text', 'text': SEV_PROMPT}]}],
            'priority': 1, 'chat_template_kwargs': {'enable_thinking': False},
            'max_tokens': 256, 'temperature': 0.2, 'stream': True,
            'stream_options': {'include_usage': True, 'continuous_usage_stats': True}}

def load_body(user):
    return {'model': MODEL,
            'messages': [{'role': 'system', 'content': SWEEP['prefix12k']},
                         {'role': 'user', 'content': user}],
            'priority': 1, 'chat_template_kwargs': {'enable_thinking': False},
            'max_tokens': 512, 'thinking_token_budget': 21, 'stream': True,
            'stream_options': {'include_usage': True, 'continuous_usage_stats': True}}

# ---------------------------------------------------------------- filler
WORDS = ("bench vice coil wire tin amber label lathe oil spring shelf window light "
         "grain dust motor belt gauge cable drawer bracket screw washer rag lamp "
         "corner table cloth handle latch hinge pane sill board cup lid tray").split()
LINES = [("Ryan", "Can you see the bench from where you are?"),
         ("Reachy", "I can see the near end of it -- the vice and a coil of wire."),
         ("Ryan", "What colour is the tin next to the wire?"),
         ("Reachy", "It reads as a dull amber under this light, and the label has gone grey."),
         ("Ryan", "Remember the lathe hasn't been oiled since spring."),
         ("Reachy", "Noted -- the lathe is overdue for oil.")]

def history(rng, want):
    tag = '%08x' % rng.getrandbits(32)
    txt = '## Earlier in this conversation\n[%s]\n' % tag
    lines, i, est = [], 0, 12
    while est < want - 25:
        who, what = LINES[i % len(LINES)]
        extra = ' '.join(rng.choice(WORDS) for _ in range(rng.randint(2, 6)))
        ln = '%s: %s %s\n' % (who, what, extra)
        lines.append(ln); est += int(len(ln.split()) * 1.25) + 2; i += 1
    txt += ''.join(lines)
    n = bare(txt); guard = 0
    while n != want and guard < 40:
        d = want - n
        if d > 0:
            txt += ' ' + ' '.join(rng.choice(WORDS) for _ in range(d))
        else:
            parts = txt.rstrip().split(' ')
            txt = ' '.join(parts[:len(parts) + d]) if len(parts) + d > 1 else txt[:len(txt) // 2]
        n = bare(txt); guard += 1
    return txt, n

# ---------------------------------------------------------------- arms
class Poller(threading.Thread):
    """`vllm:num_requests_running` at 25 Hz for the life of one trial.  Task 42's
    contention read polled at 4 Hz; a text prefill's window is ~1 s and a clip's
    is a few hundred ms, so this is faster.  It runs in EVERY arm, the no-load
    baseline included, so its own scrape cost is a constant, not a confound."""
    def __init__(self, t_ref):
        super().__init__(daemon=True)
        self.t_ref = t_ref; self.samples = []; self.stop = threading.Event()
        self.trigger = threading.Event()   # set the instant run >= 1 is SEEN
        self.trigger_off = None
    def run(self):
        while not self.stop.is_set():
            try:
                m = mget()
                off = time.monotonic() - self.t_ref
                self.samples.append((off, m['run'], m['wait']))
                if m['run'] >= 1 and not self.trigger.is_set():
                    self.trigger_off = off; self.trigger.set()
            except Exception:
                pass
            self.stop.wait(0.01)
    def bracket(self, off):
        """(last sample at or before `off`, first sample after) -- what the
        engine said it was doing on either side of the probe's send."""
        before = [s for s in self.samples if s[0] <= off]
        after = [s for s in self.samples if s[0] > off]
        return (before[-1] if before else None), (after[0] if after else None)
    def first_running(self):
        for s in self.samples:
            if s[1] >= 1:
                return s[0]
        return None
    def max_running(self):
        return max((s[1] for s in self.samples), default=None)


def probe_shape(rng, tails, say):
    """The probe's OWN prompt shape, read at verified idle from the engine's
    prefix-cache counters (usage.prompt_tokens_details does NOT arrive on the
    aborted stream, only on a completed one).  queries_d == prompt_tokens is
    the proof nothing else was in the window."""
    wait_idle()
    q0 = mget()
    p = stream(probe_body('%08x\n' % rng.getrandbits(32) + tails[0]), time.monotonic())
    q1 = mget()
    pt = (p['usage'] or {}).get('prompt_tokens')
    qd, hd = q1['q'] - q0['q'], q1['h'] - q0['h']
    sh = {'ttft_s': p['ttft_s'], 'prompt_tokens': pt, 'queries_d': qd, 'hits_d': hd,
          'cached': hd, 'uncached': qd - hd, 'clean': (qd == pt)}
    say('# probe shape (idle, one call): prompt=%s cached=%d uncached=%d  '
        'queries_d=%d %s  ttft=%.3f' % (pt, hd, qd - hd, qd,
                                        'CLEAN' if sh['clean'] else 'DIRTY', p['ttft_s']))
    time.sleep(1.5)
    return sh


def wait_idle(limit=25.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < limit:
        m = mget()
        if m['run'] == 0 and m['wait'] == 0:
            return True, m
        time.sleep(0.25)
    return False, mget()

def run_baseline(rng, runs, tails, say):
    rows = []
    for i in range(runs):
        ok, m0 = wait_idle()
        b0 = brain_turns()
        t_ref = time.monotonic()
        pol = Poller(t_ref); pol.start()
        p = stream(probe_body('%08x\n' % rng.getrandbits(32) + tails[i % len(tails)]), t_ref)
        pol.stop.set(); pol.join(timeout=2)
        m1 = mget(); b1 = brain_turns()
        qd, hd = m1['q'] - m0['q'], m1['h'] - m0['h']
        u = p['usage'] or {}
        cached = (u.get('prompt_tokens_details') or {}).get('cached_tokens')
        rows.append({'i': i, 't': utc(), 'ttft_s': p['ttft_s'], 'headers_s': p['headers_s'],
                     'prompt_tokens': u.get('prompt_tokens'), 'cached_tokens': cached,
                     'queries_d': qd, 'hits_d': hd, 'uncached': qd - hd,
                     'cached_pc': hd,
                     'idle_before': ok, 'run_before': m0['run'], 'wait_before': m0['wait'],
                     'engine_ttft_n_delta': m1['ttft_n'] - m0['ttft_n'],
            'queue_time_sum_d': m1['qt_s'] - m0['qt_s'], 'queue_time_n_d': m1['qt_n'] - m0['qt_n'],
            'prefill_time_sum_d': m1['pf_s'] - m0['pf_s'], 'prefill_time_n_d': m1['pf_n'] - m0['pf_n'],
            'inference_time_sum_d': m1['if_s'] - m0['if_s'],
                     'max_running': pol.max_running(), 'poll_n': len(pol.samples),
                     'brain_turns_in_window': b1 - b0})
        say('  base[%2d] ttft=%.3f  prompt=%s cached=%d unc=%d  engine_ttft_n=%d  brain=%d%s'
            % (i, p['ttft_s'], u.get('prompt_tokens'), hd, qd - hd,
               m1['ttft_n'] - m0['ttft_n'], b1 - b0, '' if ok else '  NOT-IDLE'))
        time.sleep(1.5)
    return rows

def calibrate(loads, say, clip=False, n=2):
    """Two load-only calls with the poller running: when does the engine start
    RUNNING this load, and when does it emit its own first token?  The probe's
    send lead is placed a quarter of the way into that window, so it arrives
    while the load is prefilling and not before it is admitted.  These calls
    are calibration and are NOT part of any arm."""
    adm, fir = [], []
    for k in range(n):
        wait_idle()
        t_ref = time.monotonic()
        pol = Poller(t_ref); pol.start()
        try:
            L = stream(clip_body(loads[k]) if clip else load_body(loads[k]), t_ref)
        finally:
            pol.stop.set(); pol.join(timeout=2)
        a, f = pol.first_running(), L.get('first_off')
        say('  calib[%d]: admitted@%s  first_token@%.3f  polls=%d'
            % (k, ('%.3f' % a) if a is not None else '-', f or -1, len(pol.samples)))
        if a is not None and f:
            adm.append(a); fir.append(f)
        time.sleep(2.0)
    if not adm:
        return 0.05, None, None
    a, f = st.median(adm), st.median(fir)
    lead = max(0.0, a + 0.25 * max(0.0, f - a))
    say('  calibration: admit p50=%.3f s, first-token p50=%.3f s -> probe lead %.3f s'
        % (a, f, lead))
    return lead, a, f


def run_loaded(rng, N, runs, tails, loads, say, shape, lead, clip=False, mode='mid'):
    rows = []
    for i in range(runs):
        ok, m0 = wait_idle()
        b0 = brain_turns()
        t_ref = time.monotonic()
        pol = Poller(t_ref); pol.start()
        res = {}
        def go():
            try:
                res['load'] = stream(clip_body(loads[i]) if clip else load_body(loads[i]), t_ref)
            except Exception as e:
                res['load'] = {'error': repr(e)}
        th = threading.Thread(target=go, daemon=True); th.start()

        # REACTIVE gate: the probe is sent the instant the engine's own
        # num_requests_running gauge shows the load admitted and running -- a
        # ~15 ms poll (5 ms scrape + 10 ms wait).  A fixed delay cannot do this:
        # the clip load's admission varies by more than a second, because most
        # of its wall time is frontend video decode, not prefill.
        if mode == 'pre':
            # FRONT-END arm: the probe is sent at a fixed 0.30 s, which for a
            # clip load is inside the API server's multimodal preprocessing --
            # mp4 decode, frame extract, resize, vision processor -- and BEFORE
            # the engine has the request at all.  Verified per trial below:
            # num_requests_running must be 0 at the send, and the send must
            # precede the first sample at which the load became RUNNING.
            while time.monotonic() - t_ref < lead:
                time.sleep(0.002)
            got = pol.trigger.is_set(); gate_off = pol.trigger_off
        else:
            got = pol.trigger.wait(timeout=30.0)
            gate_off = pol.trigger_off
        p = stream(probe_body('%08x\n' % rng.getrandbits(32) + tails[i % len(tails)]), t_ref)
        th.join(timeout=300)
        pol.stop.set(); pol.join(timeout=2)
        L = res.get('load', {})
        m1 = mget(); b1 = brain_turns()
        qd, hd = m1['q'] - m0['q'], m1['h'] - m0['h']
        u = p['usage'] or {}
        lu = (L.get('usage') or {})
        # per-request cached_tokens never arrives on an aborted stream, so the
        # split is DERIVED: the trial's prefix-cache deltas minus the probe's
        # own shape, measured at idle in this same arm.  `pc_consistent` is the
        # check that the two requests are the only ones the counters saw.
        pc_ok = (qd == (u.get('prompt_tokens') or 0) + (lu.get('prompt_tokens') or 0))
        load_unc = qd - hd - shape['uncached']
        # --- was the load MID-PREFILL when the probe was sent? two independent
        #     witnesses, both required:
        #   (a) the engine's own gauge: num_requests_running >= 1 on the sample
        #       immediately before the probe's send (it was admitted and running)
        #   (b) the load's own timing: the probe was sent before the load's
        #       first token, so the load had not finished prefilling
        before, after = pol.bracket(p['send_off'])
        running_at_send = before[1] if before else None
        fr = pol.first_running()
        if mode == 'pre':
            wit_a = (running_at_send == 0)                       # not in the scheduler
            wit_b = (fr is not None and p['send_off'] < fr)      # sent before admission
        else:
            wit_a = running_at_send is not None and running_at_send >= 1
            wit_b = (L.get('first_off') is not None and p['send_off'] < L['first_off'])
        mid = bool(wit_a and wit_b)
        rows.append({
            'i': i, 't': utc(), 'N_target': N,
            'probe_ttft_s': p['ttft_s'], 'probe_headers_s': p['headers_s'],
            'probe_send_off': p['send_off'], 'probe_first_off': p['first_off'],
            'probe_prompt_tokens': u.get('prompt_tokens'),
            'probe_uncached_shape': shape['uncached'], 'probe_cached_shape': shape['cached'],
            'queries_d': qd, 'hits_d': hd, 'trial_uncached_total': qd - hd,
            'pc_consistent': pc_ok,
            'load_ttft_s': L.get('ttft_s'), 'load_send_off': L.get('send_off'),
            'load_first_off': L.get('first_off'),
            'load_prompt_tokens': lu.get('prompt_tokens'),
            'load_uncached': load_unc if pc_ok else None,   # DERIVED, see above
            'gate_off': gate_off, 'gate_fired': got, 'calib_lead_s': lead,
            'sample_before_send': before, 'sample_after_send': after,
            'running_at_send': running_at_send,
            'first_running_off': pol.first_running(), 'max_running': pol.max_running(),
            'poll_n': len(pol.samples),
            'witness_running': wit_a, 'witness_pre_first_token': wit_b,
            'mid_prefill': mid,
            'idle_before': ok, 'run_before': m0['run'],
            'engine_ttft_n_delta': m1['ttft_n'] - m0['ttft_n'],
            'queue_time_sum_d': m1['qt_s'] - m0['qt_s'], 'queue_time_n_d': m1['qt_n'] - m0['qt_n'],
            'prefill_time_sum_d': m1['pf_s'] - m0['pf_s'], 'prefill_time_n_d': m1['pf_n'] - m0['pf_n'],
            'inference_time_sum_d': m1['if_s'] - m0['if_s'],
            'brain_turns_in_window': b1 - b0,
            'load_error': L.get('error')})
        r = rows[-1]
        say('  N=%-6s[%2d] probe=%.3f  load=%s (unc %s)  send@%.3f run_at_send=%s '
            'load_first@%s  mid=%s (a=%s b=%s)  maxrun=%s eng_n=%d brain=%d%s'
            % (N, i, p['ttft_s'] or -1,
               ('%.3f' % L['ttft_s']) if L.get('ttft_s') else 'ERR',
               r['load_uncached'], p['send_off'], running_at_send,
               ('%.3f' % L['first_off']) if L.get('first_off') else '-',
               mid, wit_a, wit_b, r['max_running'],
               r['engine_ttft_n_delta'], r['brain_turns_in_window'],
               ('' if ok else '  NOT-IDLE') + ('' if pc_ok else '  PC-DIRTY')))
        time.sleep(2.0)
    return rows

def main():
    arm = sys.argv[1]
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    salt = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    rng = random.Random(4900 + salt + ({'base': 3, 'clip': 7, 'clippre': 11}[arm] if arm in ('base', 'clip', 'clippre') else int(arm)))
    tails = SPEC['tails']
    log = []
    def say(s):
        print(s, flush=True); log.append(s)

    say('# task 49 item (3) arm=%s runs=%d started %s' % (arm, runs, utc()))

    # warm the PROBE's stable prefix once, discarded -- identical in every arm
    w = stream(probe_body(SPEC['warm_tail']), time.monotonic())
    wu = w['usage'] or {}
    say('# probe-prefix warm-up (DISCARDED): ttft=%.3f prompt=%s cached=%s'
        % (w['ttft_s'], wu.get('prompt_tokens'),
           (wu.get('prompt_tokens_details') or {}).get('cached_tokens')))
    time.sleep(1.0)

    out = {'arm': arm, 'started': utc(), 'runs_requested': runs,
           'probe_warmup': {'ttft_s': w['ttft_s'], 'usage': wu}}

    shape = probe_shape(rng, tails, say)
    out['probe_shape'] = shape

    if arm == 'base':
        out['rows'] = run_baseline(rng, runs, tails, say)
    elif arm in ('clip', 'clippre'):
        import base64, glob
        sys.path.insert(0, '/home/ryan/Repos/Hexapod/perception/src')
        import importlib.util as iu
        sp = iu.spec_from_file_location('sevmod',
              '/home/ryan/Repos/Hexapod/perception/src/perception/sev.py')
        try:
            m = iu.module_from_spec(sp); sp.loader.exec_module(m); pr = m.PROMPT
            src = 'perception.sev.PROMPT (imported)'
        except Exception:
            import re as _re
            txt = open('/home/ryan/Repos/Hexapod/perception/src/perception/sev.py').read()
            pr = eval(_re.search(r'PROMPT = \((.*?)\n\)', txt, _re.S).group(0).split('=',1)[1].strip())
            src = 'perception.sev.PROMPT (parsed)'
        globals()['SEV_PROMPT'] = pr
        say('# SEV prompt from %s, %d chars' % (src, len(pr)))
        files = sorted(glob.glob(CLIPS + '*.mp4'))[:runs + 2]
        assert len(files) >= runs + 2, files
        loads = [base64.b64encode(open(f, 'rb').read()).decode('ascii') for f in files]
        say('# %d DISTINCT clips, 10 frames @2 fps 1280x720, mp4v (sev.build_clip\'s '
            'own container); mp4 bytes %d..%d'
            % (len(files), min(len(open(f,'rb').read()) for f in files),
               max(len(open(f,'rb').read()) for f in files)))
        out['clip_files'] = files[:runs]
        say('# calibrating on 2 load-only clips (not part of the arm)')
        cal = calibrate(loads[runs:runs + 2], say, clip=True)
        out['calibration'] = {'lead_s': cal[0], 'admit_p50_s': cal[1], 'first_p50_s': cal[2]}
        mode = 'pre' if arm == 'clippre' else 'mid'
        lead = 0.30 if mode == 'pre' else cal[0]
        if mode == 'pre':
            say('# FRONT-END arm: probe sent at a fixed %.2f s, vs clip admission p50 %.3f s'
                % (lead, cal[1] or -1))
        out['rows'] = run_loaded(rng, arm, runs, tails, loads, say, shape, lead,
                                 clip=True, mode=mode)
    else:
        N = int(arm)
        # warm the LOAD's fixed 12k prefix once, discarded, so only the novel
        # history region is uncached on the load calls themselves
        lw = stream(load_body('warm %08x\n' % rng.getrandbits(32)), time.monotonic())
        lwu = lw['usage'] or {}
        say('# load-prefix warm-up (DISCARDED): ttft=%.3f prompt=%s cached=%s'
            % (lw['ttft_s'], lwu.get('prompt_tokens'),
               (lwu.get('prompt_tokens_details') or {}).get('cached_tokens')))
        out['load_warmup'] = {'ttft_s': lw['ttft_s'], 'usage': lwu}
        time.sleep(1.0)
        base_unc = 30   # template/divergence floor; history sized to N - floor
        loads, sizes = [], []
        for i in range(runs + 2):
            h, hn = history(rng, max(0, N - base_unc))
            loads.append('%08x\n' % rng.getrandbits(32) + h); sizes.append(hn)
        say('# %d load bodies built, history bare tokens %d..%d' % (runs, min(sizes), max(sizes)))
        cal_loads = loads[runs:]; loads = loads[:runs]; sizes = sizes[:runs]
        out['load_history_tokens'] = sizes
        say('# calibrating the probe lead on 2 load-only calls (not part of the arm)')
        cal = calibrate(cal_loads, say)
        out['calibration'] = {'lead_s': cal[0], 'admit_p50_s': cal[1], 'first_p50_s': cal[2]}
        out['rows'] = run_loaded(rng, N, runs, tails, loads, say, shape, cal[0])

    key = 'ttft_s' if arm == 'base' else 'probe_ttft_s'
    keep = [r for r in out['rows'] if r.get(key) is not None
            and (arm == 'base' or r['mid_prefill'])
            and r['engine_ttft_n_delta'] == (1 if arm == 'base' else 2)
            and r['brain_turns_in_window'] == 0]
    v = sorted(r[key] for r in keep)
    out['kept_n'] = len(v)
    out['p50_s'] = st.median(v) if v else None
    out['min_s'] = v[0] if v else None
    out['max_s'] = v[-1] if v else None
    say('\narm %s: kept n=%d/%d  p50=%s ms  span=[%s, %s] ms'
        % (arm, len(v), len(out['rows']),
           round(out['p50_s'] * 1000) if v else None,
           round(out['min_s'] * 1000) if v else None,
           round(out['max_s'] * 1000) if v else None))
    if arm != 'base':
        lv = sorted(r['load_ttft_s'] for r in keep if r.get('load_ttft_s'))
        lu = sorted(r['load_uncached'] for r in keep if r.get('load_uncached'))
        out['load_p50_s'] = st.median(lv) if lv else None
        out['load_min_s'] = lv[0] if lv else None
        out['load_max_s'] = lv[-1] if lv else None
        out['load_uncached_span'] = [lu[0], lu[-1]] if lu else None
        say('  load own time: n=%d p50=%s ms span=[%s, %s]  uncached span %s'
            % (len(lv), round(out['load_p50_s'] * 1000) if lv else None,
               round(out['load_min_s'] * 1000) if lv else None,
               round(out['load_max_s'] * 1000) if lv else None, out['load_uncached_span']))
    pu = sorted(set(r.get('uncached') for r in out['rows'])) if arm == 'base' else [shape['uncached']]
    pp = sorted(set(r.get('probe_prompt_tokens' if arm != 'base' else 'prompt_tokens') for r in out['rows']))
    say('  probe shape: prompt_tokens %s  uncached %s' % (pp, pu))
    out['probe_prompt_tokens_seen'] = pp
    out['probe_uncached_seen'] = pu
    tagn = arm if not salt else '%s_s%d' % (arm, salt)
    json.dump(out, open(OUT + 'arm_%s.json' % tagn, 'w'), indent=1)
    open(OUT + 'arm_%s.log' % tagn, 'w').write('\n'.join(log) + '\n')
    say('wrote arm_%s.json' % tagn)

main()
