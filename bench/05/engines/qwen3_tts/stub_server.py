#!/usr/bin/env python3
"""A test double for vLLM-Omni's /v1/audio/speech, for the qwen3_tts adapter.

NOT part of the engine and NOT a measurement of anything. It exists because
Part C's memory gate can leave `bench/05/adapters/qwen3_tts.py` written but
never exercised: on 2026-09-05 the box had 24.7 GiB free with Fish (:8010) and
CosyVoice (:8011) both mid-boot, so the real server was deferred (BUILD.md
step 2). This stub lets the adapter's HTTP shape, streaming read loop,
sentence ordering, adapter-side pause silence, `wall_s` stamping and `done`
emission be checked on CPU, so that whoever serves from `serve.sh` later
finds an adapter that has at least been run.

It validates the REQUEST and fakes the AUDIO. Every field the adapter sends is
checked against what vllm-omni 0.28.0 requires for a Qwen3-TTS Base-task
cloning request, and a request that would have been rejected by the real
server is rejected here with the same 400 shape:

  * task_type must be exactly "Base" (an absent task_type defaults to
    "CustomVoice" server-side and silently stops cloning -- scoping.md 5.4)
  * ref_audio must be an http/https/data/file URI (serving_speech.py:1332)
  * ref_text must be present and non-empty when ref_audio is set and
    x_vector_only_mode is off (qwen3_tts.py validate())
  * instructions must be <= 500 chars (qwen3_tts/pipeline.py:54)
  * input must be non-empty
  * streaming requires stream_format="audio" AND response_format="pcm" for
    raw bytes; a bare stream=true means SSE in 0.28.0 and is refused here so
    the mistake cannot pass unnoticed

The audio is silence-shaped PCM16 at 24 kHz, emitted on the timing the
shipped deploy/qwen3_tts.yaml describes: a first chunk of
`initial_codec_chunk_frames` (default 1) codec frames on a 12 Hz codec
(~83 ms) and then `codec_chunk_frames` (25) per chunk (~2.08 s), with a
synthetic per-chunk delay. The TTFA and RTF it produces are properties of
this file, not of Qwen3-TTS, and must never be reported as a result.

    /home/ryan/venvs/qwen3-tts/bin/python bench/05/engines/qwen3_tts/stub_server.py --port 8112
"""

import argparse
import json
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

RATE = 24000
CODEC_HZ = 12.0
MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"

ARGS = None
SEEN = []          # every accepted request body, for the assertions below


def _frames_to_bytes(frames):
    return int(RATE * frames / CODEC_HZ) * 2


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):            # quiet
        pass

    # -- helpers ---------------------------------------------------------
    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _bad(self, msg):
        self._json(400, {"error": {"message": msg, "type": "invalid_request_error"}})

    # -- routes ----------------------------------------------------------
    def do_GET(self):
        if self.path.rstrip("/") == "/v1/models":
            return self._json(200, {"object": "list", "data": [
                {"id": MODEL_ID, "object": "model", "owned_by": "vllm-omni"}]})
        if self.path.rstrip("/") == "/health":
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        return self._bad("no route %s" % self.path)

    def do_POST(self):
        if self.path.rstrip("/") != "/v1/audio/speech":
            return self._bad("no route %s" % self.path)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            req = json.loads(self.rfile.read(n).decode())
        except Exception as e:
            return self._bad("bad json: %s" % e)

        err = self._validate(req)
        if err:
            return self._bad(err)
        SEEN.append(req)

        if req.get("stream"):
            return self._stream(req)
        return self._wav(req)

    # -- the parts of vllm-omni's validation the adapter must satisfy ----
    def _validate(self, r):
        if not (r.get("input") or "").strip():
            return "Input text cannot be empty"
        task = r.get("task_type")
        if task != "Base":
            return ("stub: task_type is %r, expected 'Base'. An absent or "
                    "CustomVoice task_type silently returns a built-in speaker "
                    "instead of the clone." % (task,))
        ref = r.get("ref_audio")
        if not isinstance(ref, str):
            return "Base task requires 'ref_audio' or 'speaker_embedding' for voice cloning"
        if (urlparse(ref).scheme or "").lower() not in {"http", "https", "data", "file"}:
            return ("ref_audio must be a URL (http/https), base64 data URL "
                    "(data:...), or file URI (file://...)")
        if not r.get("x_vector_only_mode") and not (r.get("ref_text") or "").strip():
            return ("Base task requires non-empty 'ref_text' (transcript of the "
                    "reference audio) unless 'x_vector_only_mode' is enabled")
        instr = r.get("instructions")
        if instr is not None and len(instr) > 500:
            return "Instructions too long (max 500 characters)"
        if r.get("stream"):
            if r.get("stream_format") != "audio":
                return ("stub: stream=true without stream_format='audio' selects "
                        "SSE speech.audio.* events in vllm-omni 0.28.0, not raw "
                        "PCM. The adapter must set stream_format explicitly.")
            if r.get("response_format") != "pcm":
                return "HTTP streaming requires response_format='pcm' or 'wav'"
        return None

    # -- fake audio -------------------------------------------------------
    def _n_bytes(self, r):
        """Audio length proportional to the text, ~14 chars/s of speech."""
        secs = max(0.4, len((r.get("input") or "")) / 14.0)
        return int(RATE * secs) * 2

    def _wav(self, r):
        import io
        import wave
        pcm = b"\x00\x00" * (self._n_bytes(r) // 2)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(pcm)
        body = buf.getvalue()
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _stream(self, r):
        total = self._n_bytes(r)
        ic = int(r.get("initial_codec_chunk_frames") or ARGS.initial_frames)
        steady = ARGS.chunk_frames
        self.send_response(200)
        self.send_header("Content-Type", "audio/pcm")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        sent, first = 0, True
        while sent < total:
            frames = ic if first else steady
            size = min(_frames_to_bytes(frames), total - sent)
            time.sleep(ARGS.first_delay if first else ARGS.chunk_delay)
            data = b"\x00\x00" * (size // 2)
            self.wfile.write(b"%x\r\n" % len(data) + data + b"\r\n")
            self.wfile.flush()
            sent += size
            first = False
        self.wfile.write(b"0\r\n\r\n")
        self.wfile.flush()


def main():
    global ARGS
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8112)
    p.add_argument("--initial-frames", type=int, default=1,
                   help="shipped qwen3_tts.yaml initial_codec_chunk_frames")
    p.add_argument("--chunk-frames", type=int, default=25,
                   help="shipped qwen3_tts.yaml codec_chunk_frames")
    p.add_argument("--first-delay", type=float, default=0.12,
                   help="synthetic delay before the first chunk, seconds")
    p.add_argument("--chunk-delay", type=float, default=0.25,
                   help="synthetic delay before each later chunk, seconds")
    ARGS = p.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", ARGS.port), Handler)
    print("stub qwen3-tts on http://127.0.0.1:%d  (FAKE AUDIO -- not a measurement)"
          % ARGS.port, file=sys.stderr, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
