#!/usr/bin/env python3
"""Task 46 gx10-1 -- uncached-token sweep.

Fixed, byte-identical system prefix (the 12k aligned bench prefix + a padding
block that puts the divergence point on an 800 boundary, so the prefix is
FULLY cached and the only uncached tokens are the ones I add).  The volatile
region (history + tail) is novel on every single call, from its first token.

uncached is READ, not assumed: vllm:prefix_cache_queries_total and
vllm:prefix_cache_hits_total are snapshotted immediately before and after each
call; uncached = queries_delta - hits_delta.  A row whose queries_delta does
not equal its own prompt_tokens had another request in the window and is
flagged.  Cross-checked once against usage.prompt_tokens_details.cached_tokens
on a full-stream call.

Stream closed at the first delta.  Sequential, never concurrent.  Nothing
started, stopped, restarted.  Nothing sent to any brain session.
"""
import json, random, statistics as st, sys, time, urllib.request
from datetime import datetime, timezone

HERE = '/home/ryan/Repos/Hexapod/bench/46/gx10-1/'
BASE = 'http://127.0.0.1:18300'
MODEL = 'qwen3.8-flash-next'
S = json.load(open(HERE + 'sweep_base.json'))
TOOLS = S['tools']
assert len(TOOLS) == 9

def post(path, body, timeout=120):
    d = json.dumps(body).encode()
    r = urllib.request.Request(BASE + path, data=d, headers={'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(r, timeout=timeout))

def bare(text):
    return int(post('/tokenize', {'model': MODEL, 'prompt': text, 'add_special_tokens': False})['count'])

def pc():
    t = urllib.request.urlopen(BASE + '/metrics', timeout=15).read().decode()
    q = h = run = wait = None
    for l in t.split('\n'):
        if l.startswith('vllm:prefix_cache_queries_total'): q = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:prefix_cache_hits_total'): h = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:num_requests_running'): run = float(l.rsplit(' ', 1)[1])
        elif l.startswith('vllm:num_requests_waiting{'): wait = float(l.rsplit(' ', 1)[1])
    return q, h, run, wait

def body(prefix, user):
    return {"model": MODEL,
            "messages": [{"role": "system", "content": prefix}, {"role": "user", "content": user}],
            "priority": 0, "chat_template_kwargs": {"enable_thinking": False},
            "max_tokens": 512, "thinking_token_budget": 21, "tools": TOOLS, "stream": True,
            "stream_options": {"include_usage": True, "continuous_usage_stats": True}}

def call(prefix, user, full=False):
    d = json.dumps(body(prefix, user)).encode()
    r = urllib.request.Request(BASE + '/v1/chat/completions', data=d,
                               headers={'Content-Type': 'application/json'})
    t0 = time.monotonic()
    resp = urllib.request.urlopen(r, timeout=300)
    hdr = time.monotonic() - t0
    ttft = None; usage = None; last = None
    try:
        for raw in resp:
            off = time.monotonic() - t0
            line = raw.decode('utf-8', 'replace').strip()
            if not line.startswith('data:'): continue
            p = line[5:].strip()
            if p == '[DONE]': break
            o = json.loads(p)
            if o.get('usage'): last = o['usage']
            for ch in o.get('choices') or []:
                dd = ch.get('delta') or {}
                if (dd.get('content') or dd.get('reasoning_content') or dd.get('tool_calls')) and ttft is None:
                    ttft = off; usage = last
                    if not full:
                        return {'ttft_s': ttft, 'headers_s': hdr, 'usage': usage, 'final_usage': None}
    finally:
        resp.close()
    return {'ttft_s': ttft, 'headers_s': hdr, 'usage': usage, 'final_usage': last}

# ---------------------------------------------------------------- filler
WORDS = ("bench vice coil wire tin amber label lathe oil spring shelf window light "
         "grain dust motor belt gauge cable drawer bracket screw washer rag lamp "
         "corner table cloth handle latch hinge pane sill board cup lid tray").split()

LINES = [
    ("Ryan", "Can you see the bench from where you are?"),
    ("Reachy", "I can see the near end of it -- the vice and a coil of wire."),
    ("Ryan", "What colour is the tin next to the wire?"),
    ("Reachy", "It reads as a dull amber under this light, and the label has gone grey."),
    ("Ryan", "Remember the lathe hasn't been oiled since spring."),
    ("Reachy", "Noted -- the lathe is overdue for oil. I'll bring it up if you go near it."),
]

def history(rng, want):
    """A novel transcript region of EXACTLY `want` bare tokens (verified by
    /tokenize on the bare text, not estimated)."""
    tag = "%08x" % rng.getrandbits(32)
    txt = "## Earlier in this conversation\n[%s]\n" % tag
    lines = []
    i = 0
    est = 12
    while est < want - 25:
        who, what = LINES[i % len(LINES)]
        extra = " ".join(rng.choice(WORDS) for _ in range(rng.randint(2, 6)))
        ln = "%s: %s %s\n" % (who, what, extra)
        lines.append(ln)
        est += int(len(ln.split()) * 1.25) + 2
        i += 1
    txt += "".join(lines)
    n = bare(txt)
    guard = 0
    while n != want and guard < 40:
        d = want - n
        if d > 0:
            txt += " " + " ".join(rng.choice(WORDS) for _ in range(d))
        else:
            parts = txt.rstrip().split(" ")
            txt = " ".join(parts[:len(parts) + d]) if len(parts) + d > 1 else txt[:len(txt)//2]
        n = bare(txt); guard += 1
    return txt, n


def main():
    rng = random.Random(4601)
    # ---- 1. pad the fixed prefix onto an 800 boundary -------------------
    pad_tokens = int(sys.argv[1]) if len(sys.argv) > 1 else 292
    pad = "\n\n## Standing notes\n"
    while bare(pad) < pad_tokens:
        pad += " ".join(rng.choice(WORDS) for _ in range(8)) + "\n"
    while bare(pad) > pad_tokens:
        pad = pad[:pad.rstrip().rfind(" ")]
    PREFIX = S['prefix12k'] + pad
    print("fixed prefix: %d bare tokens (pad %d)" % (bare(PREFIX), bare(pad)), flush=True)

    tails = S['tails']
    log = {'started': datetime.now(timezone.utc).isoformat(), 'rows': [],
           'prefix_bare_tokens': bare(PREFIX), 'pad_bare_tokens': bare(pad)}

    # ---- 2. warm the fixed prefix once, discarded ----------------------
    q0, h0, _, _ = pc()
    w = call(PREFIX, "%08x\n" % rng.getrandbits(32) + tails[0])
    q1, h1, _, _ = pc()
    log['warmup'] = {'ttft_s': w['ttft_s'], 'prompt_tokens': w['usage']['prompt_tokens'],
                     'queries_d': q1 - q0, 'hits_d': h1 - h0,
                     'uncached': (q1 - q0) - (h1 - h0)}
    print("warm-up (DISCARDED): ttft=%.3f s prompt=%d hits=%d uncached=%d"
          % (w['ttft_s'], w['usage']['prompt_tokens'], h1 - h0, (q1 - q0) - (h1 - h0)), flush=True)
    time.sleep(1.0)

    # ---- 3. one full-stream call, to cross-read cached_tokens from usage
    q0, h0, _, _ = pc()
    f = call(PREFIX, "%08x\n" % rng.getrandbits(32) + tails[1], full=True)
    q1, h1, _, _ = pc()
    log['crosscheck'] = {'usage_cached': f['final_usage'].get('prompt_tokens_details', {}).get('cached_tokens'),
                         'metrics_hits_d': h1 - h0, 'prompt_tokens': f['final_usage']['prompt_tokens'],
                         'ttft_s': f['ttft_s']}
    print("cross-check: usage.cached=%s  metrics hits_d=%d  (must agree)"
          % (log['crosscheck']['usage_cached'], h1 - h0), flush=True)
    time.sleep(1.0)

    # ---- 4. the sweep --------------------------------------------------
    TARGETS = [30, 400, 800, 1200, 1600]
    ROUNDS = 7
    base_unc = int(log['crosscheck']['prompt_tokens'] - (h1 - h0))   # uncached with an empty history
    print("empty-history uncached floor = %d (this is the achievable '30' point)" % base_unc, flush=True)
    plan = []
    for r in range(ROUNDS):
        order = TARGETS[:]
        rng.shuffle(order)
        for t in order:
            plan.append((r, t))
    for k, (rnd, target) in enumerate(plan):
        want = int(max(0, target - base_unc))
        hist, hn = (history(rng, want) if want > 0 else ("", 0))
        user = "%08x\n" % rng.getrandbits(32) + hist + "\n" + tails[k % len(tails)]
        q0, h0, run0, wait0 = pc()
        c = call(PREFIX, user)
        q1, h1, run1, wait1 = pc()
        pt = c['usage']['prompt_tokens']
        row = {'i': k, 'round': rnd, 'target': target, 'hist_tokens': hn,
               'ttft_s': c['ttft_s'], 'headers_s': c['headers_s'], 'prompt_tokens': pt,
               'queries_d': q1 - q0, 'hits_d': h1 - h0,
               'uncached': int((q1 - q0) - (h1 - h0)),
               'clean': (q1 - q0) == pt, 'running': [run0, run1], 'waiting': [wait0, wait1],
               't': datetime.now(timezone.utc).isoformat()}
        log['rows'].append(row)
        print("  [%2d] target=%-5d uncached=%-5d prompt=%-6d ttft=%.3f %s"
              % (k, target, row['uncached'], pt, c['ttft_s'], "" if row['clean'] else "DIRTY"), flush=True)
        time.sleep(1.0)
    json.dump(log, open(HERE + 'sweep.json', 'w'), indent=1)
    print("wrote sweep.json", flush=True)

main()
