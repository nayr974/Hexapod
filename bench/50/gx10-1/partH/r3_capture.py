#!/usr/bin/env python3
"""Task 50 Part H -- ONE front-end render of bodies/scene-1-f8.json with the
payload RETAINED, so ours and gx10-2's can be compared tensor-first.

R3 discarded its body; this exists only to keep it.  The gate is re-read in
THIS process microseconds before the send, not in a prior call -- Ryan was in
the room minutes ago and a stale clearance is not a clearance.  If it has
closed, nothing is sent and this exits 3.
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib50h as L

REQ = '/dev/shm/t50h/scene-1-f8.request.json'
OUT = '/dev/shm/t50h-ours'
os.makedirs(OUT, exist_ok=True)

mem0 = L.meminfo()
# ---- the gate, immediately before the send, in this process ---------------
try:
    g = L.gate(5, 'r3-capture')
except L.GateBlocked as e:
    print('ABORTED, NOTHING SENT: %s' % e, flush=True)
    sys.exit(3)
ctrl, _ = L.gate_count(180)          # non-zero control: the predicate can see rows
m = L.metrics()
print('GATE  %s' % json.dumps(g), flush=True)
print('CTRL  turns in last 180 min = %d  (non-zero => the zero above is real)' % ctrl, flush=True)
print('ENGINE run=%s wait=%s' % (m.get('run'), m.get('wait')), flush=True)
if m.get('run') != 0 or m.get('wait') != 0:
    ok, m = L.wait_idle(60)
    print('waited for idle: %s run=%s wait=%s' % (ok, m.get('run'), m.get('wait')), flush=True)
    if not ok:
        print('ABORTED, NOTHING SENT: engine not idle', flush=True)
        sys.exit(4)

body = L.read_and_drop(REQ)
print('REQUEST %s  %d B  sha256=%s'
      % (REQ, len(body), __import__('hashlib').sha256(body).hexdigest()), flush=True)

# re-read the gate one last time, then send on the next line
try:
    g2 = L.gate(5, 'r3-capture-final')
except L.GateBlocked as e:
    print('ABORTED, NOTHING SENT: %s' % e, flush=True)
    sys.exit(3)
print('GATE-FINAL %s' % json.dumps(g2), flush=True)
print('*** SENDING AT %s ***' % L.utc_ms(), flush=True)

t0 = time.monotonic()
r = L.post('127.0.0.1', 18300, '/v1/chat/completions/render', body, t0,
           timeout=300.0, capture_body=True)
payload = r.pop('_body', b'')
print('*** RETURNED AT %s  status=%s wall=%.3f s  %d B ***'
      % (L.utc_ms(), r.get('status'), r.get('total_s') or -1, len(payload)), flush=True)
print('send_begin=%s send_end=%s first_byte=%s end=%s'
      % (r.get('utc_send_begin'), r.get('utc_send_end'), r.get('utc_first_byte'),
         r.get('utc_end')), flush=True)
print('send_s=%.4f  send_first_byte_s=%.4f  chunks=%d'
      % (r.get('send_s', 0), r.get('send_first_byte_s', 0) or 0, r.get('n_chunks') or 0), flush=True)

if r.get('status') != 200 or not payload:
    open(os.path.join(OUT, 'render.error'), 'wb').write(payload[:8192])
    print('RENDER FAILED', flush=True)
    sys.exit(5)

dest = os.path.join(OUT, 'scene-1-f8.ours.payload.json')
open(dest, 'wb').write(payload)
print('RETAINED %s (%d B)' % (dest, os.path.getsize(dest)), flush=True)

mem1 = L.meminfo()
meta = {k: v for k, v in r.items() if k != 'chunks'}
json.dump({'gate': g, 'gate_final': g2, 'control_180min': ctrl,
           'request': REQ, 'request_bytes': len(body),
           'http': meta, 'chunks': r.get('chunks'),
           'payload_file': dest, 'payload_bytes': len(payload),
           'meminfo_before': mem0, 'meminfo_after': mem1},
          open('run/r3-capture.json', 'w'), indent=1)
print('wrote run/r3-capture.json', flush=True)
