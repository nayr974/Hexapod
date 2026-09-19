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
from datetime import datetime

def _iso(x):
    return datetime.strptime(x, '%Y-%m-%dT%H:%M:%S.%fZ')

N = int(sys.argv[1]) if len(sys.argv) > 1 else 10
LEAD = 1.00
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
STAMP = OUT + 'control8_first_request.txt'
JSONF = OUT + 'p8_control.json'

class ClipCall(threading.Thread):
    """One clip on a raw connection, abortable by socket shutdown at an instant."""
    def __init__(self, b64):
        super().__init__(daemon=True)
        self.b64 = b64; self.rec = {}; self.conn = None
        self.sent = threading.Event()
    def never_aborted(self):
        """Arm (8) is the UNABORTED control: the clip is left to complete.
        No shutdown, no truncating timeout.  Its true call_ms is the point."""
        return True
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
    def in_flight_at_abort(self):
        """THE TRAP THE LOAD ARM'S 1,113.7-4,696.8 ms call_ms RANGE SETS: at a
        1.5 s lead a fast clip has ALREADY FINISHED and there is nothing to
        abort, and such a row measures nothing while quietly pulling the band
        toward clear.  This is the hard flag, from the clip thread's own state
        at the abort instant -- not inferred afterwards from timings."""
        done = self.rec.get('_completed_t')
        ta = self.rec.get('_t_abort')
        if ta is None: return None
        return not (done is not None and done <= ta)
    def run(self):
        body = json.dumps(clip_body(B_MODEL, self.b64)).encode()
        h = {'Content-Type': 'application/json'}
        if B_KEY: h['Authorization'] = 'Bearer ' + B_KEY
        self.conn = http.client.HTTPConnection(BHOST, BPORT, timeout=300.0)
        self.conn.connect()
        self.rec['local_port'] = self.conn.sock.getsockname()[1]
        self.rec['utc_send'] = utc(); t0 = time.monotonic(); self.rec['_t0'] = t0
        self.sent.set()
        n_before = n_after = 0; first = None
        def tally(nbytes):
            """Attribute bytes to before/after the abort. ARM 6 FAULT, FIXED:
            bytes consumed inside a read() that RAISES are carried on
            IncompleteRead.partial and were silently dropped, so every row read
            bytes_before_abort=0 beside IncompleteRead(2085 bytes read)."""
            nonlocal n_before, n_after
            if '_t_abort' in self.rec: n_after += nbytes
            else: n_before += nbytes
        try:
            self.conn.request('POST', '/v1/chat/completions', body=body, headers=h)
            r = self.conn.getresponse()
            self.rec['status'] = r.status
            while True:
                c = r.read(4096)
                if not c: break
                if first is None:
                    # STAMPED ON ARRIVAL.  Arm (7) reconstructed this at the end
                    # and it came back None on all ten clips, which is why that
                    # arm could not certify its own coldness.  Under ~300 ms
                    # means served rather than computed; ~617 ms is arm 1's cold
                    # figure.  THIS ARM CERTIFIES ITS OWN COLDNESS FROM THIS BOX.
                    first = time.monotonic() - t0
                    self.rec['first_byte_utc'] = utc()
                tally(len(c))
            self.rec['_completed_t'] = time.monotonic()
        except http.client.IncompleteRead as e:
            tally(len(e.partial))
            self.rec['raised'] = 'IncompleteRead: %d bytes on the exception' % len(e.partial)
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
        open(STAMP, 'w').write('control8 arm=unaborted_control first_request_utc=%s local_port=%d\n' % (u0, port))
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
            ch = r.read(4096)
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

def recovery_floor_s(chunks, t_abort_rel):
    """The earliest value `recovery_s` COULD return for this row: the rate
    needs two chunks to exist, so chunk #2's arrival is the floor.  ARM 6 FAULT,
    FIXED: every one of its ten rows sat exactly here, and a number at its
    instrument's floor is not a measurement."""
    if len(chunks) < 2: return None
    return round(chunks[1][0] - t_abort_rel, 4)

# CACHE-COLD INPUT.  Ten fresh windows, disjoint from the 0,8,...,72 s set that
# arms 1, 2, 5-load and 6 all reused -- by arm (6) those clips were largely
# served from gx10-2's caches (prefix 36.5-38.9%, MM 8.2-9.1) and never did the
# work, which is what made arm (6) moot.  Byte novelty is verified by mkcold.py
# against the sha256 of every clip sent tonight, with the check exercised
# against a known repeat.  THIS BOX CANNOT VERIFY COLDNESS ITSELF: the hit
# counters are gx10-2's and the boundary forbids scraping them.
COLD_OFFSETS = [6.0 + 8.0*i for i in range(N)]
clips = [clip_at(o)[1] for o in COLD_OFFSETS]
import hashlib
# every clip sent tonight: the 0-72 s set (arms 1, 2, 5-load, 6) AND arm (7)'s
# 2-74 s set.  The refusal is exercised against a known repeat before it is used.
_known = {hashlib.sha256(clip_at(8.0*i)[0].mp4).hexdigest() for i in range(10)}
_known |= {hashlib.sha256(clip_at(2.0 + 8.0*i)[0].mp4).hexdigest() for i in range(10)}
assert hashlib.sha256(clip_at(24.0)[0].mp4).hexdigest() in _known, \
    'the novelty check cannot even see a known repeat'
assert hashlib.sha256(clip_at(26.0)[0].mp4).hexdigest() in _known, \
    'the novelty check cannot see arm (7) clips'
for _o in COLD_OFFSETS:
    _h = hashlib.sha256(clip_at(_o)[0].mp4).hexdigest()
    if _h in _known:
        raise SystemExit('REFUSED: clip at %.1f s was already sent tonight' % _o)
out_cold = [{'offset_s': o} for o in COLD_OFFSETS]
out = {'arm': 'unaborted_control', 'started': utc(), 'text': TEXT, 'n': N, 'lead_s': LEAD,
       'tts': {'url': TTS_URL, 'model': TTS_MODEL, 'voice': TTS_VOICE,
               'keyed': bool(TTS_KEY), 'sample_rate': SR},
       'tier_b': {'url': B_URL, 'model': B_MODEL},
       'rtf_convention': 'produce_wall_s / audio_seconds; BELOW 1 = faster than real time',
       'source': "this bench client's own records (no gateway, so no tts_trace row)",
       'bands_k2_k9': {'clear': CLEAR_BAND, 'load': LOAD_BAND,
                       'clear_rate_x_realtime': round(CLEAR_RATE, 4)},
       'caveat': 'A CLIENT-SIDE CLOSE IS NOT EVIDENCE THE SERVER STOPPED. Whether '
                 'Tier B abandoned the decode needs gx10-2 byte counters and engine gauge.',
       'clip_offsets_s': COLD_OFFSETS,
       'clip_policy': 'cache-cold: ten byte-novel clips, one per request, never repeated; '
                      'novelty verified by sha256 against every clip sent tonight. '
                      'COLDNESS ITSELF IS NOT VERIFIABLE FROM THIS BOX -- gx10-2 holds the '
                      'hit counters and the boundary forbids scraping them.',
       'lead_rationale': 'lead 1.00 s against ARM 1 (the first-ever, cold send of the '
                         'original ten): call_ms p50 1843.5, min 1496.3; send-to-first-delta '
                         'p50 617 ms. So the abort lands ~54% through a cold call and ~380 ms '
                         'INTO decode, below the fastest cold call observed. The load arm s '
                         'p50 of 2368.9 ms is CACHE-WARMED and was not used.',
       'rows': [], 'stopped': None}
def save(): json.dump(out, open(JSONF, 'w'), indent=1)
def stop(why, where):
    out['stopped'] = {'why': why, 'where': where, 'utc': utc()}; save()
    print('!! STOPPED at %s: %s' % (where, why), flush=True); raise SystemExit(3)

# THREE LEADING CLEAR-AIR ROWS, no clip, LABELLED 'baseline' and EXCLUDED from
# every band.  They exist only to establish the chunk cadence of the 4,096-byte
# read buffer, without which this arm's recovery floor has nothing to difference
# against.  Arm 6's floor was uninterpretable precisely because no clear-air arm
# had ever been recorded with the same buffer.
#
# THEY RUN FIRST, AND THAT IS NOT A PREFERENCE.  A trailing baseline is
# contaminated by exactly the phenomenon under test: if the abort is NOT
# honoured, the server is still decoding the aborted clips while the
# "clear-air" rows run, so the cadence floor comes out wrong -- and wrong in
# the direction that flatters the abort.  AN INSTRUMENT WHOSE CALIBRATION
# DEPENDS ON THE ANSWER CANNOT CALIBRATE THE MEASUREMENT.  Arm (7) therefore
# carries a LEADING baseline where (5) and (6) had none; the symmetry is broken
# deliberately.  The cost is that the main arm starts warm, which is harmless
# because every band in play is a k2-k9 band.
# SIX LEADING ROWS, FIRST TWO DISCARDED.  gx10-2 found a warm-up transient at
# the head of every arm tonight in the SEND-TO-SEND gap series -- gap2 elevated
# +53.8%, +52.2% and +31.7% against each arm's own settled median, with gap1
# unreliable in BOTH directions.  Three leading rows give exactly gap1 and gap2,
# so a three-row baseline would read HIGH and make the clipped trials look
# cheap.  Six leaves three or four settled intervals.  The discarded head rows
# are reported with their values, so the discard is visible, not assumed.
out['baseline_rows'] = []
out['baseline_policy'] = ('six leading rows; rows 0 and 1 DISCARDED as the '
                          'send-to-send warm-up transient; rows 2-5 are the '
                          'settled baseline. Both sets reported.')
for j in range(6):
    marks = wait_gate(tag='baseline%d' % j)
    r = synth(first=False); r['k'] = 100 + j
    r['arm'] = 'baseline_no_clip'
    r['baseline_discarded_head'] = (j < 2)
    if not r.get('err'):
        r['recovery_floor_s'] = recovery_floor_s(r['chunks'], 0.0)
        r['chunk_cadence_s'] = round(
            (r['chunks'][-1][0] - r['chunks'][0][0]) / max(1, len(r['chunks']) - 1), 4)
    out['baseline_rows'].append(r); save()
    print('base [%2d] %s ttfb=%sms produce=%ss rtf=%s chunks=%d cadence=%ss'
          % (j, r['utc_send'], r.get('ttfb_ms'), r.get('produce_wall_s'),
             r.get('rtf_produce_over_audio'), len(r.get('chunks') or []),
             r.get('chunk_cadence_s')), flush=True)
    why = turn_started_since(marks)
    if why: stop(why, 'baseline #%d' % j)

print('# arm=8 UNABORTED CONTROL n=%d lead=%.2fs  gate verified before every request' % (N, LEAD), flush=True)
for k in range(N):
    marks = wait_gate(tag='abort%d' % k)
    cc = ClipCall(clips[k]); cc.start()
    cc.sent.wait(30); time.sleep(LEAD)
    abort_utc = None                       # ARM (8): nothing is aborted
    in_flight = None
    r = synth(first=(k == 0)); r['k'] = k
    cc.join(180)                           # the clip is allowed to finish
    r['clip'] = {kk: vv for kk, vv in cc.rec.items() if not kk.startswith('_')}
    r['abort_utc'] = abort_utc
    r['clip_in_flight_at_abort'] = in_flight
    # COVERAGE IS PARTIAL HERE AND IS QUANTIFIED PER ROW.  A cold clip runs
    # ~1,843 ms, so started 1.0 s early it completes roughly 843 ms into a
    # ~4,450 ms synthesis -- about 19%, against the loaded arm's 99.9-100%.
    # Arm (8) therefore measures a PARTIAL-OVERLAP effect and must not be read
    # against the loaded band as though it were the same experiment.
    _ts, _te = _iso(r['utc_send']), _iso(r['utc_end'])
    _cs, _ce = _iso(cc.rec['utc_send']), _iso(cc.rec['utc_end'])
    _ov = max(0.0, (min(_te, _ce) - max(_ts, _cs)).total_seconds())
    _dur = (_te - _ts).total_seconds()
    r['clip_call_ms'] = cc.rec['elapsed_ms']
    r['clip_first_byte_s'] = cc.rec.get('first_byte_s')
    r['clip_overlap_s'] = round(_ov, 4)
    r['clip_overlap_frac'] = round(_ov / _dur, 4) if _dur else None
    r['clip_finished_before_send'] = bool(_ce <= _ts)   # the old trap, INVERTED:
    # a clip that completed before the synthesis even started has ZERO overlap
    # and that row measures nothing.  Flagged, never silently averaged in.
    if r.get('err'):
        r['recovery_from_abort_s'] = r['recovery_floor_s'] = r['recovery_at_floor'] = None
    else:
        r['recovery_from_abort_s'] = recovery_s(r['chunks'], 0.0)
        r['recovery_floor_s'] = recovery_floor_s(r['chunks'], 0.0)
        r['recovery_at_floor'] = (r['recovery_from_abort_s'] is not None
                                  and r['recovery_floor_s'] is not None
                                  and abs(r['recovery_from_abort_s'] - r['recovery_floor_s']) < 1e-6)
    out['rows'].append(r); save()
    print('ctrl [%2d] %s ttfb=%sms produce=%ss rtf=%s | clip: status=%s call=%sms '
          'firstbyte=%ss overlap=%s finished_before_send=%s raised=%s'
          % (k, r['utc_send'], r.get('ttfb_ms'), r.get('produce_wall_s'),
             r.get('rtf_produce_over_audio'), cc.rec.get('status'),
             r.get('clip_call_ms'), r.get('clip_first_byte_s'),
             r.get('clip_overlap_frac'), r.get('clip_finished_before_send'),
             cc.rec.get('raised')), flush=True)
    why = turn_started_since(marks)
    if why: stop(why, 'abort #%d' % k)

out['finished'] = utc(); save()
print('# done', utc(), flush=True)
