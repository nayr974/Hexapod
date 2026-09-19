#!/usr/bin/env python3
"""Part D arm (5), RE-RUN, SEPARATED IN TIME rather than interleaved.

WHY THIS EXISTS: the first arm (5) alternated clear and loaded requests inside
one two-minute window, so both arms sat inside the same Tier B run on gx10-2
and the headings did not describe the arms.  Here the two arms are separated:

  CLEAR  ten TTS requests with NO Tier B call within 60 s either side --
         enforced by this script's own clock, before AND after.
  LOAD   ten TTS requests with a clip genuinely IN FLIGHT for the whole
         request: a SEQUENTIAL chain (one clip at a time, never concurrent)
         is kept running on Tier B for as long as the TTS request is
         outstanding, because one 1.5-2.5 s clip does not cover a 5-6 s
         synthesis.  Every clip's own window is recorded.

RTF CONVENTION, STATED AGAIN: rtf = produce_wall_s / audio_seconds.  BELOW 1 IS
FASTER THAN REAL TIME.  produce_wall_s = request sent -> last audio byte (the
span `tts_trace.produce_ms` measures); audio_seconds = bytes / (2 * 24000).
SOURCE: THIS BENCH CLIENT'S OWN RECORDS.  The gateway is not in this path, so
no `tts_trace` row exists for any of these calls.

CONNECTIONS: one fresh stdlib http.client connection PER REQUEST (the service
sends `Connection: close`), never pooled, never shared with the brain.  The
first request of each arm is stamped to the millisecond with its source port.

THE PI NEVER HEARS THIS.  No turn to `reachy`/`reachy-iv`, `/robot` never
driven, audio counted and discarded.
"""
import http.client, json, os, sys, threading, time
sys.path.insert(0, '/home/ryan/Repos/Hexapod/bench/50/gx10-1/partD')
from lib50d import *
from urllib.parse import urlparse

TTS_URL = os.environ['BRAIN_VOICE_TTS_URL']
TTS_KEY = os.environ.get('BRAIN_VOICE_TTS_KEY', '')
TTS_MODEL = os.environ.get('BRAIN_VOICE_TTS_MODEL', 'tts-1')
TTS_VOICE = os.environ.get('BRAIN_VOICE_TTS_VOICE', 'ref_voice')
SR = 24000
TEXT = ("The kettle is on the counter and the window is open, "
        "so the room smells like rain and coffee.")
N = int(sys.argv[1]) if len(sys.argv) > 1 else 10
QUIET_S = 60.0
_u = urlparse(TTS_URL); HOST, PORT = _u.hostname, _u.port or 80

conns = []
def say(arm, text):
    """One TTS request on its own fresh connection."""
    c = http.client.HTTPConnection(HOST, PORT, timeout=300.0)
    c.connect(); port = c.sock.getsockname()[1]
    body = json.dumps({'model': TTS_MODEL, 'input': text, 'voice': TTS_VOICE,
                       'response_format': 'pcm'}).encode()
    h = {'Content-Type': 'application/json', 'Accept': '*/*'}
    if TTS_KEY: h['Authorization'] = 'Bearer ' + TTS_KEY
    u0 = utc(); t = time.monotonic()
    conns.append({'arm': arm, 'local_port': port, 'first_request_utc': u0})
    try:
        c.request('POST', '/v1/audio/speech', body=body, headers=h)
        r = c.getresponse()
        if r.status != 200:
            d = r.read()[:200]; c.close()
            return {'arm': arm, 'err': 'HTTP %d: %s' % (r.status, d.decode('utf-8','replace')),
                    'utc_send': u0, 'utc_end': utc(), 'local_port': port}
        n = 0; ttfb = None
        while True:
            ch = r.read(65536)
            if not ch: break
            if ttfb is None: ttfb = time.monotonic() - t
            n += len(ch)
    except Exception as e:
        try: c.close()
        except Exception: pass
        return {'arm': arm, 'err': '%s: %s' % (type(e).__name__, e),
                'utc_send': u0, 'utc_end': utc(), 'local_port': port}
    c.close()
    produce = time.monotonic() - t; audio = n / (2.0*SR)
    return {'arm': arm, 'utc_send': u0, 'utc_end': utc(), 'local_port': port,
            'ttfb_ms': round(ttfb*1000, 1) if ttfb else None,
            'produce_wall_s': round(produce, 4), 'bytes': n,
            'audio_seconds': round(audio, 4),
            'rtf_produce_over_audio': round(produce/audio, 4) if audio else None,
            'err': None}

clips = [clip_at(8.0*i)[1] for i in range(N)]

out = {'started': utc(), 'text': TEXT, 'n_per_arm': N, 'quiet_margin_s': QUIET_S,
       'tts': {'url': TTS_URL, 'model': TTS_MODEL, 'voice': TTS_VOICE,
               'keyed': bool(TTS_KEY), 'sample_rate': SR, 'format': 'pcm s16le mono'},
       'tier_b': {'url': B_URL, 'model': B_MODEL},
       'rtf_convention': 'produce_wall_s / audio_seconds; BELOW 1 = faster than real time',
       'source': "this bench client's own records (no gateway, so no tts_trace row)",
       'design': 'arms SEPARATED IN TIME; clear arm has no Tier B call within 60 s either side',
       'rows': [], 'tier_b_windows': [], 'connections': [], 'stopped': None}
def save():
    out['connections'] = conns
    json.dump(out, open(OUT + 'p5_tts_separated.json', 'w'), indent=1)
def stop(why, where):
    out['stopped'] = {'why': why, 'where': where, 'utc': utc()}; save()
    print('!! STOPPED at %s: %s' % (where, why), flush=True); raise SystemExit(3)

# ---------------- CLEAR ARM ----------------
print('# quiet margin: no Tier B call for %.0f s before the clear arm' % QUIET_S, flush=True)
out['clear_arm_quiet_from'] = utc()
time.sleep(QUIET_S)
wait_gate(tag='clear-warm')
w = say('warmup', TEXT)
out['warmup_discarded'] = w
print('# TTS warm-up (DISCARDED, still a CLEAR-arm request) rtf=%s' % w.get('rtf_produce_over_audio'), flush=True)
for k in range(N):
    marks = wait_gate(tag='clear%d' % k)
    r = say('clear', TEXT); r['k'] = k
    out['rows'].append(r); save()
    print('clear [%2d] ttfb=%sms produce=%ss audio=%ss rtf=%s port=%s err=%s'
          % (k, r.get('ttfb_ms'), r.get('produce_wall_s'), r.get('audio_seconds'),
             r.get('rtf_produce_over_audio'), r.get('local_port'), r.get('err')), flush=True)
    why = turn_started_since(marks)
    if why: stop(why, 'clear #%d' % k)
out['clear_arm_quiet_until'] = utc()
print('# clear arm done; %.0f s more with no Tier B call' % QUIET_S, flush=True)
time.sleep(QUIET_S)

# ---------------- LOAD ARM ----------------
class Chain(threading.Thread):
    """Clips back to back on Tier B, ONE AT A TIME, never concurrent."""
    def __init__(self, k):
        super().__init__(daemon=True); self.k = k; self.stop_f = threading.Event(); self.wins = []
    def run(self):
        i = 0
        while not self.stop_f.is_set():
            r = stream(B_URL, clip_body(B_MODEL, clips[(self.k + i) % len(clips)]), key=B_KEY)
            self.wins.append({'k': self.k, 'seq': i, 'utc_send': r['utc_send'],
                              'utc_end': r['utc_end'], 'call_ms': round(r['call_ms'], 1),
                              'prompt_tokens': (r.get('usage') or {}).get('prompt_tokens'),
                              'err': r['err']})
            i += 1

for k in range(N):
    marks = wait_gate(tag='load%d' % k)
    ch = Chain(k); ch.start()
    time.sleep(0.30)                      # a clip is in flight before the TTS request
    r = say('load', TEXT); r['k'] = k
    ch.stop_f.set(); ch.join(120)         # the clip in flight is allowed to finish
    r['clips_in_window'] = len(ch.wins)
    out['tier_b_windows'].extend(ch.wins)
    out['rows'].append(r); save()
    print('load  [%2d] ttfb=%sms produce=%ss audio=%ss rtf=%s port=%s clips=%d err=%s'
          % (k, r.get('ttfb_ms'), r.get('produce_wall_s'), r.get('audio_seconds'),
             r.get('rtf_produce_over_audio'), r.get('local_port'), len(ch.wins), r.get('err')), flush=True)
    why = turn_started_since(marks)
    if why: stop(why, 'load #%d' % k)

out['finished'] = utc(); save()
print('# done', utc(), flush=True)
