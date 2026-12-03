"""The speech box's server, loaded for a test: `deploy/tts-qwen3-vc/run_server.py`
imported for real, with upstream's `openai_server` (inside the image only)
replaced by a module holding a bare FastAPI app and the attributes
`run_server.py` touches AT IMPORT. Shared by the speech server's own tests and
the brain's clone tests, so the brain is tested against the route it calls
(CLAUDE.md: a reader's fixture is the writer's code).

Every clip is a real RIFF/WAVE file written by the stdlib `wave` module.
"""

from __future__ import annotations

import importlib.util
import io
import json
import sys
import types
import wave
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import StreamingResponse

REPO = Path(__file__).resolve().parents[2]
TTS = REPO / "deploy" / "tts-qwen3-vc"
KEY = "test-key-not-a-secret"
STUB = Path(__file__).resolve().parent / "fixtures" / "faster_qwen3_tts_stub"


def load_voice_store():
    spec = importlib.util.spec_from_file_location("voice_store", TTS / "voice_store.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def clip(seconds: float = 0.5, tone: int = 0) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(bytes([tone & 0xFF, 0]) * int(24000 * seconds))
    return buf.getvalue()


def seed_store(root: Path) -> None:
    """The store as the repo seeds it: `ref_voice` and its clip."""
    (root / "speakers").mkdir(parents=True)
    (root / "voice.wav").write_bytes(clip(0.2, 7))
    (root / "voices.json").write_text(json.dumps({"ref_voice": {
        "ref_audio": "/voices/voice.wav", "ref_text": "the seed words", "language": "English",
        "chunk_size": 8, "seed": 1234, "speaker_embeddings": "/config/speakers/ref_voice.pt",
    }}, indent=2))


def load_server(monkeypatch, root: Path, key: str) -> Any:
    """Import run_server.py fresh, with the key it reads at import."""
    upstream = types.ModuleType("openai_server")
    upstream.app = FastAPI()
    upstream._stream_chunks = None
    # Upstream imports it at module level and `create_speech` looks it up there.
    upstream.StreamingResponse = StreamingResponse

    #: BRIEF 661b: upstream's `/health`, the body the live engine answered
    #: (GET http://192.168.88.3:8013/health, 2026-11-28). The wrapper adds the
    #: disk to it; the route itself is upstream's, as here.
    @upstream.app.get("/health")
    async def _upstream_health():
        return {"status": "ok", "model_loaded": True}

    monkeypatch.setitem(sys.modules, "openai_server", upstream)
    #: BRIEF 747: run_server.py rebinds `faster_qwen3_tts.streaming.fast_generate_streaming`
    #: at import; the image's package is not in the test venv, so a stand-in holding
    #: upstream's suppress-mask lines verbatim is (fixtures/faster_qwen3_tts_stub).
    pkg = types.ModuleType("faster_qwen3_tts")
    pkg.__path__ = []
    sspec = importlib.util.spec_from_file_location(
        "faster_qwen3_tts.streaming", STUB / "streaming.py")
    streaming = importlib.util.module_from_spec(sspec)
    sspec.loader.exec_module(streaming)
    pkg.streaming = streaming
    monkeypatch.setitem(sys.modules, "faster_qwen3_tts", pkg)
    monkeypatch.setitem(sys.modules, "faster_qwen3_tts.streaming", streaming)
    monkeypatch.setitem(sys.modules, "voice_store", load_voice_store())
    monkeypatch.setenv("TTS_API_KEY", key)
    monkeypatch.setenv("TTS_VOICE_ROOT", str(root))
    spec = importlib.util.spec_from_file_location("run_server_under_test", TTS / "run_server.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def poster(app: Any) -> Any:
    """The brain's `voice_post`, answered by the speech server's own route."""
    from fastapi.testclient import TestClient

    client = TestClient(app)
    calls: list[dict[str, Any]] = []

    async def post(url: str, headers: dict[str, str], payload: dict[str, Any],
                   timeout: float) -> tuple[int, Any]:
        calls.append({"url": url, "headers": dict(headers), "keys": sorted(payload)})
        response = client.post("/voices", headers=headers, json=payload)
        return response.status_code, response.json()

    post.calls = calls
    return post
