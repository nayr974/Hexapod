#!/usr/bin/env python3
"""Task 50 Part H step 3 -- shared instrument.

Everything here is measurement plumbing that R0/R1/R2/R3 share, so that the
arms cannot differ by accident: one socket client, one chunk recorder, one
gate, one keep rule evaluator.

WHY A RAW SOCKET AND NOT urllib.  Two reasons, both of which cost this project
time already:
  1. The LOCAL SOURCE PORT is part of every row.  urllib does not expose it,
     and without it a row cannot be matched against the engine's own access
     log afterwards.
  2. THE CHUNK LIST.  We read with a 4096-byte buffer and record (offset,
     bytes, t_rel) for EVERY recv.  A large fixed read merges many small
     server writes into one and then reports their arrival at the time of the
     LAST one -- which is exactly the fault that manufactured a phantom
     one-second "drift" in this project tonight.  4096 is small enough that a
     chunk boundary is the server's, not ours.

HTTP framing is decoded here rather than trusted: vLLM's StreamingResponse
arrives as Transfer-Encoding: chunked, and a `data:` line CAN be split across
two TCP chunks.  Scanning raw bytes for "data:" would therefore silently drop
or duplicate an event.  Dechunk() reassembles the body exactly; the SSE parse
runs on the reassembled body only.
"""
import hashlib, json, os, socket, sqlite3, time
from datetime import datetime, timezone

DB = '/home/ryan/.local/share/hexapod/hexapod.db'
BUFSIZE = 4096


def utc_ms(t_wall=None):
    d = datetime.fromtimestamp(t_wall, timezone.utc) if t_wall else datetime.now(timezone.utc)
    return d.strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'


# ---------------------------------------------------------------- the gate
def gate_count(minutes=5):
    """Rows in `turns` for session_id='reachy' within the last `minutes`.

    *** THE COMPARISON STRING MATTERS. ***  turns.ts is ISO-8601 with a 'T'
    separator (e.g. 2026-09-19T22:13:17.858Z).  sqlite's datetime('now', ...)
    yields a SPACE separator, and 'T' (0x54) sorts ABOVE ' ' (0x20), so
    `ts >= datetime('now','-5 minutes')` is true for essentially every row
    recorded today -- it does not gate, it matches.  strftime with the literal
    'T' and 'Z' produces a string on the same ruler as the column.
    Proved both ways in partH/gate-proof.txt.
    """
    con = sqlite3.connect('file:%s?mode=ro' % DB, uri=True, timeout=5.0)
    try:
        cur = con.execute(
            "SELECT COUNT(*), strftime('%%Y-%%m-%%dT%%H:%%M:%%SZ','now','-%d minutes') "
            "FROM turns WHERE session_id='reachy' AND ts >= "
            "strftime('%%Y-%%m-%%dT%%H:%%M:%%SZ','now','-%d minutes')" % (minutes, minutes))
        n, cut = cur.fetchone()
        return int(n), cut
    finally:
        con.close()


class GateBlocked(Exception):
    pass


def gate(minutes=5, label=''):
    n, cut = gate_count(minutes)
    rec = {'t': utc_ms(), 'label': label, 'window_min': minutes, 'cutoff': cut, 'turns': n}
    if n != 0:
        raise GateBlocked('gate BLOCKED: %d turn rows for reachy since %s (%s)' % (n, cut, label))
    return rec


# ------------------------------------------------------- page-cache hygiene
def read_and_drop(path):
    """Read a file and tell the kernel to drop it from the page cache.

    This box has ~13.5 GB MemAvailable and the page cache holds an n-gram
    table that matters.  Pulling ~31 MB of payload through it on every arm
    would evict that table a little at a time, and the eviction would show up
    in somebody else's latency, not ours.  Payloads normally live in /dev/shm
    (tmpfs, never page cache); this is the belt for anything read off disk.
    """
    fd = os.open(path, os.O_RDONLY)
    try:
        # bytearray + one join, NOT b += c: repeated concatenation of a 33 MB
        # buffer is O(n^2) and would memcpy ~half a gigabyte per payload.  None
        # of that is measurement, but it is CPU on the box during the window.
        parts = []
        while True:
            c = os.read(fd, 1 << 22)
            if not c:
                break
            parts.append(c)
        b = b''.join(parts)
        del parts
        try:
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        except Exception:
            pass
        return b
    finally:
        os.close(fd)


def meminfo():
    o = {}
    for l in open('/proc/meminfo'):
        k, _, v = l.partition(':')
        if k in ('Buffers', 'Cached', 'MemAvailable', 'MemFree', 'SwapCached', 'Shmem'):
            o[k] = int(v.split()[0])
    o['buff_cache_kB'] = o.get('Buffers', 0) + o.get('Cached', 0)
    o['t'] = utc_ms()
    return o


# ------------------------------------------------------------- HTTP framing
class Dechunk:
    """Transfer-Encoding: chunked -> body bytes.  Identity passthrough too."""
    def __init__(self, chunked):
        self.chunked = chunked
        self.buf = b''
        self.out = bytearray()
        self.mode = 'size'
        self.need = 0
        self.done = False

    def feed(self, b):
        if not self.chunked:
            self.out += b
            return
        self.buf += b
        while True:
            if self.mode == 'size':
                i = self.buf.find(b'\r\n')
                if i < 0:
                    return
                n = int(self.buf[:i].split(b';')[0], 16)
                self.buf = self.buf[i + 2:]
                if n == 0:
                    self.done = True
                    return
                self.need = n
                self.mode = 'data'
            else:
                if len(self.buf) < self.need + 2:
                    return
                self.out += self.buf[:self.need]
                self.buf = self.buf[self.need + 2:]
                self.mode = 'size'


def _is_content(delta):
    return bool(delta.get('content') or delta.get('reasoning_content')
                or delta.get('tool_calls'))


def post(host, port, path, body, t_ref, timeout=600.0, bufsize=BUFSIZE,
         stop_after_first_content=False, extra_headers=None, capture_body=False):
    """POST `body` and record everything a row needs.

    Returns a dict with: local source port, UTC send-begin/send-end/first-byte/
    end stamps, the monotonic offsets of each, the FULL chunk list, the parsed
    SSE usage, and ttft (first delta carrying content).

    send_first_byte_s is measured from the START of the send, because for a
    ~33 MB body the send itself is part of what the design pays; send_end_s is
    recorded separately so the two can be told apart.
    """
    hdrs = {'Host': '%s:%d' % (host, port), 'Content-Type': 'application/json',
            'Content-Length': str(len(body)), 'Accept': '*/*', 'Connection': 'close'}
    if extra_headers:
        hdrs.update(extra_headers)
    head = ('POST %s HTTP/1.1\r\n' % path
            + ''.join('%s: %s\r\n' % kv for kv in hdrs.items()) + '\r\n').encode()

    r = {'path': path, 'req_bytes': len(body),
         'req_sha256': hashlib.sha256(body).hexdigest(),
         'chunks': [], 'ttft_s': None, 'usage': None, 'status': None,
         'error': None, 'sse_events': 0}
    s = socket.create_connection((host, port), timeout=timeout)
    try:
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        r['local_port'] = s.getsockname()[1]
        t_begin = time.monotonic()
        r['send_begin_off'] = t_begin - t_ref
        r['utc_send_begin'] = utc_ms()
        s.sendall(head)
        s.sendall(body)
        t_sent = time.monotonic()
        r['send_end_off'] = t_sent - t_ref
        r['utc_send_end'] = utc_ms()
        r['send_s'] = t_sent - t_begin

        raw = bytearray()
        off = 0
        hdr_end = -1
        dec = None
        scan = 0
        t_first = None
        while True:
            c = s.recv(bufsize)
            t = time.monotonic()
            if not c:
                break
            if t_first is None:
                t_first = t
                r['first_byte_off'] = t - t_ref
                r['utc_first_byte'] = utc_ms()
                r['send_first_byte_s'] = t - t_begin
            r['chunks'].append([off, len(c), round(t - t_begin, 6)])
            off += len(c)
            raw += c
            if hdr_end < 0:
                i = raw.find(b'\r\n\r\n')
                if i < 0:
                    continue
                hdr_end = i + 4
                htxt = bytes(raw[:i]).decode('latin-1')
                lines = htxt.split('\r\n')
                r['status'] = int(lines[0].split()[1])
                hh = {}
                for l in lines[1:]:
                    k, _, v = l.partition(':')
                    hh[k.strip().lower()] = v.strip()
                r['resp_headers'] = hh
                dec = Dechunk('chunked' in hh.get('transfer-encoding', '').lower())
                dec.feed(bytes(raw[hdr_end:]))
            else:
                dec.feed(bytes(c))
            # incremental SSE parse over the reassembled body
            body_out = dec.out
            while True:
                nl = body_out.find(b'\n', scan)
                if nl < 0:
                    break
                line = bytes(body_out[scan:nl]).strip()
                scan = nl + 1
                if not line.startswith(b'data:'):
                    continue
                p = line[5:].strip()
                if p == b'[DONE]':
                    continue
                try:
                    o = json.loads(p)
                except Exception:
                    continue
                r['sse_events'] += 1
                if r.get('resp_id') is None:
                    # /v1/chat/completions calls it `id`; /inference/v1/generate
                    # calls it `request_id` (scale_out/token_in_token_out/
                    # protocol.py:73-85, GenerateStreamResponse.request_id).
                    rid = o.get('id') or o.get('request_id')
                    if rid:
                        r['resp_id'] = rid
                if o.get('usage'):
                    r['usage'] = o['usage']
                for ch in o.get('choices') or []:
                    if _is_content(ch.get('delta') or {}) and r['ttft_s'] is None:
                        r['ttft_s'] = t - t_begin
                        r['ttft_off'] = t - t_ref
                        r['utc_ttft'] = utc_ms()
            if r['ttft_s'] is not None and stop_after_first_content:
                break
            if dec is not None and dec.done:
                break
        r['utc_end'] = utc_ms()
        r['end_off'] = time.monotonic() - t_ref
        r['total_s'] = time.monotonic() - t_begin
        r['resp_bytes'] = off
        r['n_chunks'] = len(r['chunks'])
        if capture_body and dec is not None:
            # bytes, NOT json-serialisable -- the caller must pop it.  Only the
            # render route needs it; rows never carry it.
            r['_body'] = bytes(dec.out)
        # non-streaming reply (JSONResponse): usage lives in the body object
        if r['usage'] is None and dec is not None and dec.out:
            try:
                o = json.loads(bytes(dec.out).decode('utf-8', 'replace'))
                if isinstance(o, dict) and o.get('usage'):
                    r['usage'] = o['usage']
                r['json_keys'] = sorted(o.keys()) if isinstance(o, dict) else None
            except Exception:
                pass
    except Exception as e:
        r['error'] = repr(e)
    finally:
        try:
            s.close()
        except Exception:
            pass
    u = r.get('usage') or {}
    r['prompt_tokens'] = u.get('prompt_tokens')
    r['completion_tokens'] = u.get('completion_tokens')
    return r


# ------------------------------------------------------------------ metrics
def metrics(host='127.0.0.1', port=18300):
    s = socket.create_connection((host, port), timeout=10)
    try:
        s.sendall(('GET /metrics HTTP/1.1\r\nHost: %s:%d\r\nConnection: close\r\n\r\n'
                   % (host, port)).encode())
        b = b''
        while True:
            c = s.recv(65536)
            if not c:
                break
            b += c
    finally:
        s.close()
    t = b.decode('utf-8', 'replace')
    return parse_metrics(t)


# *** READ THIS BEFORE COPYING THE OLD PARSER. ***
# The written-up correction is ONE note, and it is the only one:
#   docs/results/50-clip-path.md, Part H step 3,
#   "The `mm_cache` counter was never read — one note for Parts B, C, D and G".
# Parts B/C/D/G are corrected by reference to it.  Do not copy it here or
# anywhere else; a note that drifts between copies is worse than no note.
# Parts B/C/D/G matched these with l.startswith('vllm:mm_cache_hits'), which is
# a PREFIX of BOTH `vllm:mm_cache_hits_total{...}` AND
# `vllm:mm_cache_hits_created{...}`.  `_created` is emitted AFTER `_total` and
# is the PROCESS START TIME -- a constant.  So the last assignment wins and
# `mmh` was the constant 1.7897173866679e9 in every sample, its delta was
# identically 0.0, and the "mm_cache_hits delta == 0" clause of those parts'
# keep rule ACCEPTED EVERY ROW WITHOUT EVER LOOKING AT THE CACHE.  It did not
# reject anything, ever.  Here the names are matched EXACTLY, up to the '{'.
_WANT = {
    'vllm:num_requests_running': 'run',
    'vllm:num_requests_waiting': 'wait',
    'vllm:time_to_first_token_seconds_count': 'ttft_n',
    'vllm:mm_cache_queries_total': 'mmq',
    'vllm:mm_cache_hits_total': 'mmh',
    'vllm:prefix_cache_queries_total': 'pfq',
    'vllm:prefix_cache_hits_total': 'pfh',
}


def parse_metrics(text):
    o = {}
    for l in text.split('\n'):
        if not l.startswith('vllm:'):
            continue
        i = l.find('{')
        if i < 0:
            continue
        k = _WANT.get(l[:i])
        if k is not None:
            o[k] = float(l.rsplit(' ', 1)[1])
    return o


def wait_idle(limit=120.0):
    t0 = time.monotonic()
    last = None
    while time.monotonic() - t0 < limit:
        try:
            last = metrics()
            if last.get('run') == 0 and last.get('wait') == 0:
                return True, last
        except Exception:
            pass
        time.sleep(0.25)
    return False, (last or {})


# --------------------------------------------------------------- blob hashes
def blob_sha256(payload):
    """sha256 over the rendered multimodal BLOB of a GenerateRequest payload.

    Definition, so the number means one thing: for each modality in sorted
    order, the modality name, NUL, then each features.kwargs_data[modality][i]
    base64 string (or the literal b'\\0' for a None / cache-hit entry) in index
    order, each followed by 0x1e.  A payload with kwargs_data == null hashes
    the literal NO_KWARGS_DATA -- a metadata-only render is NOT silently equal
    to another metadata-only render's tensors.
    """
    h = hashlib.sha256()
    f = (payload or {}).get('features') or {}
    kd = f.get('kwargs_data')
    if kd is None:
        h.update(b'NO_KWARGS_DATA')
        return h.hexdigest()
    for mod in sorted(kd):
        h.update(mod.encode() + b'\0')
        for item in kd[mod]:
            h.update(b'\0' if item is None else item.encode())
            h.update(b'\x1e')
    return h.hexdigest()


def tokens_sha256(payload):
    ids = (payload or {}).get('token_ids') or []
    return hashlib.sha256((','.join(str(i) for i in ids)).encode()).hexdigest()
