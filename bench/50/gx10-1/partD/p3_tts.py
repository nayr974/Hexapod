#!/usr/bin/env python3
"""Part D arm (5): does synthesis stay above real time with a Tier B clip in flight?

ONE FIXED SENTENCE, the same text every time, POST /v1/audio/speech with
`response_format: "pcm"` -- `brain.gateway_voice.tts.HttpTts.body` verbatim --
streamed, audio counted and discarded.  THE PI NEVER HEARS THIS: nothing is
sent to `reachy`/`reachy-iv` and `/robot` is never driven.

CONNECTIONS.  Each arm opens its OWN raw `http.client.HTTPConnection` and that
connection carries only this bench's traffic; there is no pooling anywhere in
this file (stdlib http.client, one explicit object per arm, never shared with
the brain, which is a separate process with its own httpx client).  The local
source port and the first request's wall time are recorded per connection so
gx10-2's 1 Hz record can be keyed to the arm.

RTF CONVENTION, STATED: rtf = produce_wall_s / audio_seconds.  BELOW 1 IS
FASTER THAN REAL TIME.  produce_wall_s is request-sent -> last audio byte (the
same span `tts_trace.produce_ms` measures); audio_seconds = bytes / (2 * 24000),
PCM16LE mono at TTS_SAMPLE_RATE.  SOURCE: this client's own records -- the
gateway is not in this path, so no `tts_trace` row exists for these calls.
"""
import http.client, json, os, sys, threading, time
sys.path.insert(0, '/home/ryan/Repos/Hexapod/bench/50/gx10-1/partD')
from lib50d import *

TTS_URL = os.environ['BRAIN_VOICE_TTS_URL']
TTS_KEY = os.environ.get('BRAIN_VOICE_TTS_KEY', '')
TTS_MODEL = os.environ.get('BRAIN_VOICE_TTS_MODEL', 'tts-1')
TTS_VOICE = os.environ.get('BRAIN_VOICE_TTS_VOICE', 'ref_voice')
SR = 24000
TEXT = ("The kettle is on the counter and the window is open, "
        "so the room smells like rain and coffee.")
N = int(sys.argv[1]) if len(sys.argv) > 1 else 10
LEAD = 0.30

_h, _p, _ = _split_url(TTS_URL) if False else (None, None, None)
from urllib.parse import urlparse
_u = urlparse(TTS_URL)
HOST, PORT = _u.hostname, _u.port or 80

class Arm:
    """One raw connection, opened once, never shared, never pooled."""
    def __init__(self, name):
        self.name = name; self.conn = None; self.opens = []
    def _open(self):
        self.conn = http.client.HTTPConnection(HOST, PORT, timeout=300.0)
        self.conn.connect()
        sp = self.conn.sock.getsockname()
        rec = {'arm': self.name, 'local_port': sp[1], 'local_addr': sp[0],
               'opened_utc': utc(), 'first_request_utc': None}
        self.opens.append(rec); return rec
    def say(self, text):
        # THE SERVICE SENDS `Connection: close`: the keep-alive run
        # (p3_tts_keepalive_FAILED.json) lost every second request to
        # RemoteDisconnected.  So one FRESH connection per request, still this
        # bench's alone, never pooled, never shared with the brain.
        self._open()
        body = json.dumps({'model': TTS_MODEL, 'input': text, 'voice': TTS_VOICE,
                           'response_format': 'pcm'}).encode()
        h = {'Content-Type': 'application/json', 'Accept': '*/*'}
        if TTS_KEY: h['Authorization'] = 'Bearer ' + TTS_KEY
        u0 = utc(); t = time.monotonic()
        if self.opens[-1]['first_request_utc'] is None:
            self.opens[-1]['first_request_utc'] = u0
        try:
            self.conn.request('POST', '/v1/audio/speech', body=body, headers=h)
            r = self.conn.getresponse()
            if r.status != 200:
                d = r.read()[:200]
                self.conn.close(); self.conn = None
                return {'err': 'HTTP %d: %s' % (r.status, d.decode('utf-8','replace')),
                        'utc_send': u0, 'utc_end': utc()}
            n = 0; ttfb = None
            while True:
                c = r.read(65536)
                if not c: break
                if ttfb is None: ttfb = time.monotonic() - t
                n += len(c)
        except Exception as e:
            try: self.conn.close()
            except Exception: pass
            self.conn = None
            return {'err': '%s: %s' % (type(e).__name__, e), 'utc_send': u0, 'utc_end': utc()}
        try: self.conn.close()
        except Exception: pass
        self.conn = None
        produce = time.monotonic() - t
        audio_s = n / (2.0 * SR)
        return {'utc_send': u0, 'utc_end': utc(), 'local_port': self.opens[-1]['local_port'],
                'ttfb_ms': round(ttfb*1000, 1) if ttfb else None,
                'produce_wall_s': round(produce, 4), 'bytes': n,
                'audio_seconds': round(audio_s, 4),
                'rtf_produce_over_audio': round(produce/audio_s, 4) if audio_s else None,
                'err': None}

clips = [clip_at(8.0*i)[1] for i in range(N)]
arms = {'clear': Arm('clear'), 'tierb': Arm('tierb')}
out = {'started': utc(), 'text': TEXT, 'n_per_arm': N, 'lead_s': LEAD,
       'tts': {'url': TTS_URL, 'model': TTS_MODEL, 'voice': TTS_VOICE,
               'keyed': bool(TTS_KEY), 'sample_rate': SR, 'format': 'pcm s16le mono'},
       'rtf_convention': 'produce_wall_s / audio_seconds; BELOW 1 = faster than real time',
       'source': "this bench client's own records (no gateway, so no tts_trace row)",
       'rows': [], 'connections': [], 'tier_b_windows': [], 'stopped': None}

def save():
    out['connections'] = arms['clear'].opens + arms['tierb'].opens
    json.dump(out, open(OUT + 'p3_tts.json', 'w'), indent=1)
def stop(why, where):
    out['stopped'] = {'why': why, 'where': where, 'utc': utc()}; save()
    print('!! STOPPED at %s: %s' % (where, why), flush=True); raise SystemExit(3)

wait_gate(tag='tts-warm')
_w = Arm('warmup').say(TEXT)
out['warmup_discarded'] = _w
print('# TTS warm-up (DISCARDED) ttfb=%s produce=%s rtf=%s'
      % (_w.get('ttfb_ms'), _w.get('produce_wall_s'), _w.get('rtf_produce_over_audio')), flush=True)

for k in range(N):
    for arm in ('clear', 'tierb'):
        marks = wait_gate(tag='tts-%s%d' % (arm, k))
        bres = {}
        if arm == 'tierb':
            box = {}
            def go(b64=clips[k]): box['r'] = stream(B_URL, clip_body(B_MODEL, b64), key=B_KEY)
            th = threading.Thread(target=go, daemon=True); th.start()
            time.sleep(LEAD)
            res = arms[arm].say(TEXT)
            th.join(180)
            r = box.get('r') or {}
            bres = {'utc_send': r.get('utc_send'), 'utc_end': r.get('utc_end'),
                    'call_ms': None if r.get('call_ms') is None else round(r['call_ms'],1),
                    'prompt_tokens': (r.get('usage') or {}).get('prompt_tokens'),
                    'err': r.get('err')}
            out['tier_b_windows'].append(dict(bres, k=k, arm='tts-tierb'))
        else:
            res = arms[arm].say(TEXT)
        row = dict(res, k=k, arm=arm, tier_b=bres)
        out['rows'].append(row); save()
        print('%-6s[%2d] ttfb=%sms produce=%ss audio=%ss rtf=%s port=%s tierB=%s err=%s'
              % (arm, k, res.get('ttfb_ms'), res.get('produce_wall_s'),
                 res.get('audio_seconds'), res.get('rtf_produce_over_audio'),
                 res.get('local_port'), bres.get('call_ms'), res.get('err')), flush=True)
        why = turn_started_since(marks)
        if why: stop(why, 'tts %s #%d' % (arm, k))

out['finished'] = utc(); save()
print('# done', utc(), flush=True)
