#!/usr/bin/env python3
"""Part D arm (6): is a Tier B clip's ABORT honoured, measured from the voice side.

ONE CLIP PER SYNTHESIS REQUEST, started 0.30 s ahead on a RAW connection, and
SHUT DOWN at the instant the synthesis request is sent.  The abort is a real
socket shutdown(SHUT_RDWR) at a stamped instant, not a library cancel.

WHY CHUNK TIMING.  A single TTFB cannot show WHEN the synthesis stopped being
affected, and that interval -- the abort latency -- is the residual cost in the
good case.  So the TTS response is read chunk by chunk with every chunk's byte
count and arrival offset, and the instantaneous audio production rate is
computed over a sliding window.  Clear-air steady state (arm 5, k2-k9, n=8) is
5.92 s of audio in 4.376 s = 1.353x real time; the loaded arm is 0.540x.  The
abort latency is the interval from the shutdown to the first moment the rate
recovers into the clear band.

WHAT THIS BOX CANNOT ANSWER, AND DOES NOT PRETEND TO.  A CLIENT-SIDE CLOSE IS
NOT EVIDENCE THE SERVER STOPPED WORKING.  Whether Tier B abandons the decode or
carries the clip to completion with nobody listening is NOT visible from this
socket.  This script records only what is visible here -- bytes before the
shutdown, any bytes after it, and when the request returned or raised -- and
the rest requires gx10-2's byte counters and engine gauge over these windows.

RTF CONVENTION: produce_wall_s / audio_seconds; BELOW 1 IS FASTER THAN REAL
TIME.  SOURCE: this bench client's own records; no gateway, so no tts_trace row.
THE PI NEVER HEARS THIS; `/robot` is never driven; audio is counted, discarded.
"""
import http.client, json, os, socket, sys, threading, time
sys.path.insert(0, '/home/ryan/Repos/Hexapod/bench/50/gx10-1/partD')
from lib50d import *
from urllib.parse import urlparse

N = int(sys.argv[1]) if len(sys.argv) > 1 else 10
LEAD = 0.30
SR = 24000
TEXT = ("The kettle is on the counter and the window is open, "
        "so the room smells like rain and coffee.")
CLEAR_RATE = 5.92 / 4.376          # 1.3528x real time, arm 5 clear k2-k9
CLEAR_BAND = (0.7380, 0.7429)      # RTF band, arm 5 clear k2-k9
LOAD_BAND  = (1.7727, 1.8827)      # RTF band, arm 5 load  k2-k9
WIN_S = 0.75                       # sliding window for the rate estimate

TTS_URL = os.environ['BRAIN_VOICE_TTS_URL']
TTS_KEY = os.environ.get('BRAIN_VOICE_TTS_KEY', '')
TTS_MODEL = os.environ.get('BRAIN_VOICE_TTS_MODEL', 'tts-1')
TTS_VOICE = os.environ.get('BRAIN_VOICE_TTS_VOICE', 'ref_voice')
_t = urlparse(TTS_URL); THOST, TPORT = _t.hostname, _t.port or 80
_b = urlparse(B_URL);   BHOST, BPORT = _b.hostname, _b.port or 80
STAMP = OUT + 'abort_first_request.txt'
JSONF = OUT + 'p6_abort.json'

class ClipCall(threading.Thread):
    """One clip on a raw connection, abortable by socket shutdown at an instant."""
    def __init__(self, b64):
        super().__init__(daemon=True)
        self.b64 = b64; self.rec = {}; self.conn = None
        self.sent = threading.Event()
    def abort(self):
        """Called from the main thread AT the synthesis send."""
        u = utc(); t = time.monotonic()
        try:
            self.conn.sock.shutdown(socket.SHUT_RDWR)
            ok = True; err = None
        except Exception as e:
            ok = False; err = '%s: %s' % (type(e).__name__, e)
        self.rec['abort_utc'] = u; self.rec['_t_abort'] = t
        self.rec['abort_shutdown_ok'] = ok; self.rec['abort_err'] = err
        return u
    def run(self):
        body = json.dumps(clip_body(B_MODEL, self.b64)).encode()
        h = {'Content-Type': 'application/json'}
        if B_KEY: h['Authorization'] = 'Bearer ' + B_KEY
        self.conn = http.client.HTTPConnection(BHOST, BPORT, timeout=300.0)
        self.conn.connect()
        self.rec['local_port'] = self.conn.sock.getsockname()[1]
        self.rec['utc_send'] = utc(); t0 = time.monotonic()
        self.sent.set()
        n_before = n_after = 0; first = None
        try:
            self.conn.request('POST', '/v1/chat/completions', body=body, headers=h)
            r = self.conn.getresponse()
            self.rec['status'] = r.status
            while True:
                c = r.read(65536)
                if not c: break
                if first is None: first = time.monotonic() - t0
                if '_t_abort' in self.rec: n_after += len(c)
                else: n_before += len(c)
        except Exception as e:
            self.rec['raised'] = '%s: %s' % (type(e).__name__, e)
        self.rec['utc_end'] = utc()
        self.rec['elapsed_ms'] = round((time.monotonic() - t0) * 1000, 1)
        if '_t_abort' in self.rec:
            self.rec['return_after_abort_ms'] = round(
                (time.monotonic() - self.rec['_t_abort']) * 1000, 1)
        self.rec['bytes_before_abort'] = n_before
        self.rec['bytes_AFTER_abort'] = n_after
        self.rec['first_byte_s'] = None if first is None else round(first, 4)
        try: self.conn.close()
        except Exception: pass

first_done = [False]
def synth(first):
    c = http.client.HTTPConnection(THOST, TPORT, timeout=300.0)
    c.connect(); port = c.sock.getsockname()[1]
    body = json.dumps({'model': TTS_MODEL, 'input': TEXT, 'voice': TTS_VOICE,
                       'response_format': 'pcm'}).encode()
    h = {'Content-Type': 'application/json', 'Accept': '*/*'}
    if TTS_KEY: h['Authorization'] = 'Bearer ' + TTS_KEY
    u0 = utc(); t = time.monotonic()
    if first and not first_done[0]:
        first_done[0] = True
        open(STAMP, 'w').write('abort arm=abort first_request_utc=%s local_port=%d\n' % (u0, port))
        os.sync()
    chunks = []
    try:
        c.request('POST', '/v1/audio/speech', body=body, headers=h)
        r = c.getresponse()
        if r.status != 200:
            d = r.read()[:200]; c.close()
            return {'err': 'HTTP %d: %s' % (r.status, d.decode('utf-8','replace')),
                    'utc_send': u0, 'utc_end': utc(), 'local_port': port}
        n = 0; ttfb = None
        while True:
            ch = r.read(65536)
            if not ch: break
            off = time.monotonic() - t
            if ttfb is None: ttfb = off
            n += len(ch); chunks.append([round(off, 4), len(ch)])
    except Exception as e:
        try: c.close()
        except Exception: pass
        return {'err': '%s: %s' % (type(e).__name__, e), 'utc_send': u0,
                'utc_end': utc(), 'local_port': port}
    c.close()
    produce = time.monotonic() - t; audio = n / (2.0*SR)
    return {'utc_send': u0, 'utc_end': utc(), 'local_port': port,
            'ttfb_ms': round(ttfb*1000, 1) if ttfb else None,
            'produce_wall_s': round(produce, 4), 'bytes': n,
            'audio_seconds': round(audio, 4),
            'rtf_produce_over_audio': round(produce/audio, 4) if audio else None,
            'chunks': chunks, 'err': None}

def recovery_s(chunks, t_abort_rel):
    """First offset at which the sliding-window audio rate reaches the clear band.

    `t_abort_rel` is the abort's offset in the synthesis request's own clock
    (0.0: the abort IS the send).  Returns seconds from the abort, or None if
    the rate never recovers inside this request.
    """
    if not chunks: return None
    for i, (off, _) in enumerate(chunks):
        lo = off - WIN_S
        b = sum(c[1] for c in chunks[:i+1] if c[0] > lo)
        span = off - max(lo, chunks[0][0])
        if span <= 0: continue
        rate = (b / (2.0*SR)) / span
        if rate >= 0.9 * CLEAR_RATE:
            return round(off - t_abort_rel, 4)
    return None

clips = [clip_at(8.0*i)[1] for i in range(N)]
out = {'arm': 'abort', 'started': utc(), 'text': TEXT, 'n': N, 'lead_s': LEAD,
       'tts': {'url': TTS_URL, 'model': TTS_MODEL, 'voice': TTS_VOICE,
               'keyed': bool(TTS_KEY), 'sample_rate': SR},
       'tier_b': {'url': B_URL, 'model': B_MODEL},
       'rtf_convention': 'produce_wall_s / audio_seconds; BELOW 1 = faster than real time',
       'source': "this bench client's own records (no gateway, so no tts_trace row)",
       'bands_k2_k9': {'clear': CLEAR_BAND, 'load': LOAD_BAND,
                       'clear_rate_x_realtime': round(CLEAR_RATE, 4)},
       'caveat': 'A CLIENT-SIDE CLOSE IS NOT EVIDENCE THE SERVER STOPPED. Whether '
                 'Tier B abandoned the decode needs gx10-2 byte counters and engine gauge.',
       'rows': [], 'stopped': None}
def save(): json.dump(out, open(JSONF, 'w'), indent=1)
def stop(why, where):
    out['stopped'] = {'why': why, 'where': where, 'utc': utc()}; save()
    print('!! STOPPED at %s: %s' % (where, why), flush=True); raise SystemExit(3)

print('# arm=abort n=%d lead=%.2fs  gate verified before every request' % (N, LEAD), flush=True)
for k in range(N):
    marks = wait_gate(tag='abort%d' % k)
    cc = ClipCall(clips[k]); cc.start()
    cc.sent.wait(30); time.sleep(LEAD)
    abort_utc = cc.abort()                 # the shutdown, stamped
    r = synth(first=(k == 0)); r['k'] = k  # sent at that same instant
    cc.join(120)
    r['clip'] = {kk: vv for kk, vv in cc.rec.items() if not kk.startswith('_')}
    r['abort_utc'] = abort_utc
    r['recovery_from_abort_s'] = None if r.get('err') else recovery_s(r['chunks'], 0.0)
    out['rows'].append(r); save()
    print('abort[%2d] %s ttfb=%sms produce=%ss rtf=%s | clip: status=%s before=%sB AFTER=%sB '
          'ret_after_abort=%sms raised=%s | recovery=%ss'
          % (k, r['utc_send'], r.get('ttfb_ms'), r.get('produce_wall_s'),
             r.get('rtf_produce_over_audio'), cc.rec.get('status'),
             cc.rec.get('bytes_before_abort'), cc.rec.get('bytes_AFTER_abort'),
             cc.rec.get('return_after_abort_ms'), cc.rec.get('raised'),
             r.get('recovery_from_abort_s')), flush=True)
    why = turn_started_since(marks)
    if why: stop(why, 'abort #%d' % k)

out['finished'] = utc(); save()
print('# done', utc(), flush=True)
