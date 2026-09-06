#!/usr/bin/env python3
"""Task 10 Part C.1: read the SERVED chunk_size off the wire.

The server has no endpoint that reports a voice's chunk_size (/v1/models,
/v1/audio/voices and /v1/audio/models all return names only; /openapi.json
returns the request schema). So the served value is measured the way task 06
measured socket granularity, but at the HTTP framing layer rather than at
read1(): a raw socket, POST /v1/audio/speech with response_format=pcm and
speed=1.0, and the *chunked transfer-encoding* frame sizes parsed out.

Why that is exact: with fmt=pcm and speed==1.0 the patched server's
_stream_chunks() puts each `generate_voice_clone_streaming` chunk on a queue
and yields it whole (no ffmpeg re-chunking), and uvicorn/h11 writes one HTTP
chunk per yielded body piece. So HTTP chunk N bytes == TTS chunk N bytes.

    bytes / 2 (PCM16 mono) / 24000 Hz = seconds
    chunk_size frames x 80 ms (12.5 Hz codec) = the configured value

Trailing frames of an utterance can be short (the last partial chunk), so the
FIRST chunk is the one that reports the setting.

stdlib only, no venv, no writes anywhere but stdout.
"""
import json, socket, sys, time

HOST, PORT = "127.0.0.1", 8013
RATE = 24000            # Hz, PCM16 mono, from the server's own /health boot line
FRAME_MS = 80.0         # 12.5 Hz codec -> 1 frame = 80 ms

text = sys.argv[1] if len(sys.argv) > 1 else (
    "The quick brown fox jumps over the lazy dog while the robot listens.")
voice = sys.argv[2] if len(sys.argv) > 2 else "ref_voice"

body = json.dumps({"model": "qwen3-tts", "input": text, "voice": voice,
                   "response_format": "pcm", "speed": 1.0}).encode()
req = (b"POST /v1/audio/speech HTTP/1.1\r\nHost: %s:%d\r\n"
       b"Content-Type: application/json\r\nContent-Length: %d\r\n"
       b"Connection: close\r\n\r\n" % (HOST.encode(), PORT, len(body))) + body

s = socket.create_connection((HOST, PORT), timeout=120)
t0 = time.monotonic()
s.sendall(req)

buf = b""
while b"\r\n\r\n" not in buf:
    d = s.recv(65536)
    if not d:
        sys.exit("connection closed before headers")
    buf += d
head, buf = buf.split(b"\r\n\r\n", 1)
print("--- response head ---")
print(head.decode("latin-1").strip())
print("--- request ---")
print(body.decode())
print()

if b"transfer-encoding: chunked" not in head.lower():
    sys.exit("NOT chunked; this probe cannot see frame boundaries. Head above.")

def need(n):
    global buf
    while len(buf) < n:
        d = s.recv(65536)
        if not d:
            raise EOFError("closed mid-body")
        buf += d

def line():
    global buf
    while b"\r\n" not in buf:
        d = s.recv(65536)
        if not d:
            raise EOFError("closed mid-chunk-header")
        buf += d
    ln, buf = buf.split(b"\r\n", 1)
    return ln

rows, total = [], 0
while True:
    ln = line()
    n = int(ln.split(b";")[0], 16)
    if n == 0:
        break
    need(n + 2)
    t = time.monotonic() - t0
    body_bytes, buf = buf[:n], buf[n + 2:]
    total += n
    rows.append((len(rows) + 1, n, t))
    if len(rows) >= 6:          # first six frames settle it; stop reading early
        break
s.close()

print("%-4s %10s %10s %10s   %s" % ("#", "bytes", "ms audio", "t_recv s", "frames"))
for i, n, t in rows:
    ms = n / 2.0 / RATE * 1000.0
    print("%-4d %10d %10.1f %10.3f   %.2f" % (i, n, ms, t, ms / FRAME_MS))

first_ms = rows[0][1] / 2.0 / RATE * 1000.0
print()
print("FIRST CHUNK: %d bytes = %.1f ms of 24 kHz PCM16 = %.2f codec frames"
      % (rows[0][1], first_ms, first_ms / FRAME_MS))
print("SERVED chunk_size = %d" % round(first_ms / FRAME_MS))
print("time to first chunk: %.3f s" % rows[0][2])
