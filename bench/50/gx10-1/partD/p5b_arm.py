#!/usr/bin/env python3
"""Part D arm (5), ONE ARM PER INVOCATION, under the capture-label protocol.

    python p5b_arm.py clear      ten TTS requests, NO Tier B call within 60 s
                                 either side.  This process makes none at all.
    python p5b_arm.py load       ten TTS requests, each with a clip genuinely
                                 IN FLIGHT for the whole request: a SEQUENTIAL
                                 chain (one clip at a time, never concurrent)
                                 runs on Tier B for as long as the request is
                                 outstanding, because one 1.5-2.5 s clip does
                                 not cover a 5-6 s synthesis.

THE ARMS ARE SEPARATED BY THIS RECORD, NOT BY ORDERING.  The service sends
`Connection: close`, so every request gets its own fresh unpooled connection
and its own ephemeral source port: A PORT IDENTIFIES A REQUEST, NOT AN ARM.
Each row carries its arm, its port and its stamps; `<arm>_first_request.txt`
is written at the INSTANT of the arm's first send so it can be relayed while
the arm is still running, never batched at the end.

RTF CONVENTION, STATED AGAIN: rtf = produce_wall_s / audio_seconds.  BELOW 1
IS FASTER THAN REAL TIME.  produce_wall_s = request sent -> last audio byte
(the span `tts_trace.produce_ms` measures); audio_seconds = bytes/(2*24000).
SOURCE: THIS BENCH CLIENT'S OWN RECORDS -- the gateway is not in this path, so
no `tts_trace` row exists for any of these calls.

THE PI NEVER HEARS THIS.  No turn to `reachy`/`reachy-iv`; `/robot` is never
driven; the audio is counted and discarded.  Gated before every request; a
voice turn stops the arm where it stands.
"""
import http.client, json, os, sys, threading, time
sys.path.insert(0, '/home/ryan/Repos/Hexapod/bench/50/gx10-1/partD')
from lib50d import *
from urllib.parse import urlparse

ARM = sys.argv[1]
assert ARM in ('clear', 'load'), ARM
N = int(sys.argv[2]) if len(sys.argv) > 2 else 10

TTS_URL = os.environ['BRAIN_VOICE_TTS_URL']
TTS_KEY = os.environ.get('BRAIN_VOICE_TTS_KEY', '')
TTS_MODEL = os.environ.get('BRAIN_VOICE_TTS_MODEL', 'tts-1')
TTS_VOICE = os.environ.get('BRAIN_VOICE_TTS_VOICE', 'ref_voice')
SR = 24000
TEXT = ("The kettle is on the counter and the window is open, "
        "so the room smells like rain and coffee.")
_u = urlparse(TTS_URL); HOST, PORT = _u.hostname, _u.port or 80
STAMP = OUT + '%s_first_request.txt' % ARM
JSONF = OUT + 'p5b_%s.json' % ARM

first_done = [False]
def say(tag):
    c = http.client.HTTPConnection(HOST, PORT, timeout=300.0)
    c.connect(); port = c.sock.getsockname()[1]
    body = json.dumps({'model': TTS_MODEL, 'input': TEXT, 'voice': TTS_VOICE,
                       'response_format': 'pcm'}).encode()
    h = {'Content-Type': 'application/json', 'Accept': '*/*'}
    if TTS_KEY: h['Authorization'] = 'Bearer ' + TTS_KEY
    u0 = utc(); t = time.monotonic()
    if tag == 'first' and not first_done[0]:
        first_done[0] = True
        open(STAMP, 'w').write('%s arm=%s first_request_utc=%s local_port=%d\n'
                               % (ARM, ARM, u0, port)); os.sync()
    try:
        c.request('POST', '/v1/audio/speech', body=body, headers=h)
        r = c.getresponse()
        if r.status != 200:
            d = r.read()[:200]; c.close()
            return {'arm': ARM, 'err': 'HTTP %d: %s' % (r.status, d.decode('utf-8','replace')),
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
        return {'arm': ARM, 'err': '%s: %s' % (type(e).__name__, e),
                'utc_send': u0, 'utc_end': utc(), 'local_port': port}
    c.close()
    produce = time.monotonic() - t; audio = n / (2.0*SR)
    return {'arm': ARM, 'utc_send': u0, 'utc_end': utc(), 'local_port': port,
            'ttfb_ms': round(ttfb*1000, 1) if ttfb else None,
            'produce_wall_s': round(produce, 4), 'bytes': n,
            'audio_seconds': round(audio, 4),
            'rtf_produce_over_audio': round(produce/audio, 4) if audio else None,
            'err': None}

out = {'arm': ARM, 'started': utc(), 'text': TEXT, 'n': N,
       'tts': {'url': TTS_URL, 'model': TTS_MODEL, 'voice': TTS_VOICE,
               'keyed': bool(TTS_KEY), 'sample_rate': SR, 'format': 'pcm s16le mono'},
       'tier_b': {'url': B_URL, 'model': B_MODEL},
       'rtf_convention': 'produce_wall_s / audio_seconds; BELOW 1 = faster than real time',
       'source': "this bench client's own records (no gateway, so no tts_trace row)",
       'connection_policy': 'fresh unpooled http.client connection per request; '
                            'service sends Connection: close, so a port identifies a REQUEST',
       'rows': [], 'tier_b_windows': [], 'stopped': None}
def save(): json.dump(out, open(JSONF, 'w'), indent=1)
def stop(why, where):
    out['stopped'] = {'why': why, 'where': where, 'utc': utc()}; save()
    print('!! STOPPED at %s: %s' % (where, why), flush=True); raise SystemExit(3)

clips = [clip_at(8.0*i)[1] for i in range(N)] if ARM == 'load' else []

class Chain(threading.Thread):
    """Clips back to back on Tier B, ONE AT A TIME, never concurrent."""
    def __init__(self, k):
        super().__init__(daemon=True); self.k = k
        self.stop_f = threading.Event(); self.wins = []
    def run(self):
        i = 0
        while not self.stop_f.is_set():
            r = stream(B_URL, clip_body(B_MODEL, clips[(self.k+i) % len(clips)]), key=B_KEY)
            self.wins.append({'k': self.k, 'seq': i, 'utc_send': r['utc_send'],
                              'utc_end': r['utc_end'], 'call_ms': round(r['call_ms'], 1),
                              'prompt_tokens': (r.get('usage') or {}).get('prompt_tokens'),
                              'err': r['err']})
            i += 1

print('# arm=%s n=%d  gate verified before every request' % (ARM, N), flush=True)
for k in range(N):
    marks = wait_gate(tag='%s%d' % (ARM, k))
    ch = None
    if ARM == 'load':
        ch = Chain(k); ch.start(); time.sleep(0.30)   # a clip is in flight first
    r = say('first' if k == 0 else 'n'); r['k'] = k
    if ch is not None:
        ch.stop_f.set(); ch.join(180)                 # in-flight clip finishes
        r['clips_in_window'] = len(ch.wins)
        out['tier_b_windows'].extend(ch.wins)
    out['rows'].append(r); save()
    print('%-5s[%2d] %s ttfb=%sms produce=%ss audio=%ss rtf=%s port=%s clips=%s err=%s'
          % (ARM, k, r['utc_send'], r.get('ttfb_ms'), r.get('produce_wall_s'),
             r.get('audio_seconds'), r.get('rtf_produce_over_audio'),
             r.get('local_port'), r.get('clips_in_window'), r.get('err')), flush=True)
    why = turn_started_since(marks)
    if why: stop(why, '%s #%d' % (ARM, k))

out['finished'] = utc(); save()
print('# done', utc(), flush=True)
