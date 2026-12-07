"""BRIEF 883: Cohere Transcribe 2.0 behind the second listen's HTTP shape.

DRAFT, BRANCH ONLY. Nothing on the robot calls this until Ryan's yes and the
swap sequence in `docs/results/883-second-pass-swap-prep.md`.

WHY IN-PROCESS AND NOT vLLM. vLLM serves this model only from a separate repo
(`CohereLabs/cohere-transcribe-2.0-vllm`, its own weight layout, its own image
tag `vllm/vllm-openai:cohere-asr-v2`, `--trust-remote-code`). Neither vLLM on
this box registers `CohereAsrV2ForConditionalGeneration` (read 2026-12-07,
network-less: both list only the 03-2026 `CohereAsrForConditionalGeneration`),
and the measured weights are pinned at `cohere-transcribe-2.0` @ 48365bd7. So
the model runs in this process with transformers at the commit 881 measured
(git main 4d3c8dcf, 5.28.0.dev0), behind the routes the gateway already uses:

    GET  /health                    unauthenticated, 200 once loaded AND warmed
    GET  /v1/models                 keyed; data[0].id is the served id (710b)
    POST /v1/audio/transcriptions   keyed; multipart `model`, `file`
                                    (16 kHz mono PCM16 WAV), optional
                                    `language`; answers {"text": ...}

The `model` form field is read and ignored, as NeMo-Speech.cpp ignores it
(bench 710b). `language` defaults to COHERE_LANGUAGE ("en"): the README says
to pass the language on short clips (auto-detect costs +0.90 pp WER under
3 s), and his turns are mostly under 4 s. Any value outside the model's 14 is
a 400, never a silent auto-detect.

THE KEY IS NEVER ON AN ARGV: `STT_API_KEY` from the environment (the unit
forwards it bare from `speech-box.env`). No key, no start. No body, no text
and no key is logged: the access line is peer, method, path, status, ms.

OFFLINE IS ASSERTED, NOT HOPED. The process refuses to start unless
HF_HUB_OFFLINE=1 and TRANSFORMERS_OFFLINE=1 are set, and loads with
`local_files_only=True` from a local directory.

ONE INFERENCE AT A TIME (a lock), on a threading server, so /health answers
while a clip decodes.
"""
from __future__ import annotations

import hmac
import io
import json
import os
import sys
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REQUIRED_OFFLINE = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
LANGUAGES = ("ar", "de", "el", "en", "es", "fr", "it", "ja", "ko", "nl", "pl",
             "pt", "vi", "zh")
SAMPLE_RATE = 16000
MAX_BODY = 8 * 1024 * 1024  # 60 s of PCM16 is 1.92 MB; the gateway's cap


def offline_refusal(env) -> str | None:
    """Why this process must not start, or None. Pure, for the tests."""
    missing = [k for k in REQUIRED_OFFLINE if env.get(k) != "1"]
    if missing:
        return "offline flags not set: " + ", ".join(missing)
    if not env.get("STT_API_KEY"):
        return "STT_API_KEY is empty; refusing to serve an ASR engine with no key"
    return None


def parse_multipart(body: bytes, content_type: str) -> dict[str, bytes]:
    """The form's fields by name. Only what the gateway sends is supported."""
    marker = "boundary="
    if "multipart/form-data" not in content_type or marker not in content_type:
        raise ValueError("not multipart/form-data")
    boundary = content_type.split(marker, 1)[1].split(";", 1)[0].strip().strip('"')
    out: dict[str, bytes] = {}
    for raw in body.split(b"--" + boundary.encode()):
        if not raw or raw.startswith(b"--"):
            continue
        head, sep, value = raw.removeprefix(b"\r\n").partition(b"\r\n\r\n")
        if not sep:
            continue
        name = None
        for line in head.split(b"\r\n"):
            if line.lower().startswith(b"content-disposition:"):
                for piece in line.split(b";"):
                    item = piece.strip()
                    if item.startswith(b"name="):
                        name = item[5:].strip(b'"').decode()
        if name:
            out[name] = value.removesuffix(b"\r\n")
    return out


def wav_to_float(data: bytes):
    import numpy as np
    with wave.open(io.BytesIO(data)) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (SAMPLE_RATE, 1, 2):
            raise ValueError("expected 16 kHz mono PCM16")
        pcm = w.readframes(w.getnframes())
    return np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0


class Engine:
    def __init__(self, model_dir: str, mode: str) -> None:
        import torch
        from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor
        self.torch = torch
        self.mode = mode
        self.lock = threading.Lock()
        self.proc = AutoProcessor.from_pretrained(model_dir, local_files_only=True)
        self.model = AutoModelForSpeechSeq2Seq.from_pretrained(
            model_dir, local_files_only=True, dtype=torch.bfloat16).to("cuda").eval()

    def transcribe(self, audio, language: str) -> str:
        torch = self.torch
        with self.lock:
            inp = self.proc.apply_transcription_request(
                audio, language=language, transcript_mode=self.mode,
            ).to("cuda", dtype=torch.bfloat16)
            with torch.inference_mode():
                out = self.model.generate(**inp)
            text = self.proc.decode(out, skip_special_tokens=True,
                                    audio_chunk_index=inp["audio_chunk_index"])[0]
            torch.cuda.synchronize()
        return text.strip()

    def peak_mib(self) -> int:
        return int(self.torch.cuda.max_memory_reserved() // 2**20)


def make_handler(engine, key: str, served_id: str, default_language: str):
    key_b = key.encode()

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "hexapod-cohere-asr"

        def log_message(self, *a):  # the access line below is the only log
            pass

        def _send(self, code: int, obj: dict, t0: float) -> None:
            data = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            ms = (time.perf_counter() - t0) * 1000
            print(f"access {self.client_address[0]} {self.command} {self.path} "
                  f"{code} {ms:.1f}ms peak_reserved_MiB {engine.peak_mib()}", flush=True)

        def _keyed(self) -> bool:
            got = self.headers.get("Authorization", "")
            return got.startswith("Bearer ") and hmac.compare_digest(
                got[7:].encode(), key_b)

        def do_GET(self):
            t0 = time.perf_counter()
            if self.path == "/health":
                return self._send(200, {"status": "ok"}, t0)
            if self.path == "/v1/models":
                if not self._keyed():
                    return self._send(401, {"error": "unauthorized"}, t0)
                return self._send(200, {"object": "list", "data": [
                    {"id": served_id, "object": "model", "owned_by": "hexapod"}]}, t0)
            return self._send(404, {"error": "not found"}, t0)

        def do_POST(self):
            t0 = time.perf_counter()
            if self.path != "/v1/audio/transcriptions":
                return self._send(404, {"error": "not found"}, t0)
            if not self._keyed():
                return self._send(401, {"error": "unauthorized"}, t0)
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_BODY:
                return self._send(413 if n > MAX_BODY else 400, {"error": "body size"}, t0)
            try:
                form = parse_multipart(self.rfile.read(n),
                                       self.headers.get("Content-Type", ""))
                language = (form.get("language") or default_language.encode()).decode().strip()
                if language not in LANGUAGES:
                    raise ValueError("unsupported language")
                audio = wav_to_float(form["file"])
            except (ValueError, KeyError, wave.Error, EOFError) as e:
                return self._send(400, {"error": type(e).__name__}, t0)
            try:
                text = engine.transcribe(audio, language)
            except Exception as e:  # noqa: BLE001 - a 500 the gateway fails open on
                return self._send(500, {"error": type(e).__name__}, t0)
            return self._send(200, {"text": text}, t0)

    return H


def main() -> int:
    why = offline_refusal(os.environ)
    if why:
        print("cohere-asr: " + why, file=sys.stderr, flush=True)
        return 1
    model_dir = os.environ["COHERE_MODEL_DIR"]
    host = os.environ["COHERE_HOST"]
    port = int(os.environ.get("COHERE_PORT", "18807"))
    served_id = os.environ.get("COHERE_SERVED_ID", "cohere-transcribe-2.0")
    language = os.environ.get("COHERE_LANGUAGE", "en")
    mode = os.environ.get("COHERE_TRANSCRIPT_MODE", "verbatim")
    if language not in LANGUAGES:
        print("cohere-asr: COHERE_LANGUAGE not one of the model's", file=sys.stderr)
        return 1
    t0 = time.perf_counter()
    engine = Engine(model_dir, mode)
    t_load = time.perf_counter() - t0
    #: WARM BEFORE BIND: /health answers only once the first real clip would
    #: not pay the kernels' first-call cost. Low noise, three lengths.
    import numpy as np
    rng = np.random.default_rng(883)
    for s in (1.0, 3.0, 6.0):
        engine.transcribe((rng.standard_normal(int(s * SAMPLE_RATE)) * 1e-3)
                          .astype(np.float32), language)
    t_warm = time.perf_counter() - t0 - t_load
    srv = ThreadingHTTPServer((host, port), make_handler(
        engine, os.environ["STT_API_KEY"], served_id, language))
    print(f"cohere-asr: ready on {host}:{port} load_s {t_load:.1f} warm_s {t_warm:.1f} "
          f"peak_reserved_MiB {engine.peak_mib()}", flush=True)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
