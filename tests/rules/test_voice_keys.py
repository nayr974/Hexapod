"""Task 22 Part B: the brain's voice clients carry a key.

gx10-2 is the robot's speech path since task 19, so its STT, TTS and Tier B are
reachable by anything on the home Wi-Fi. These tests pin the two halves that
matter: that a key is SENT in the form each engine accepts, and that an empty
key sends nothing at all — because the local arm and this box before the cutover
both run keyless, and a client that started sending an empty bearer would break
them.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.gateway_voice.config import VoiceConfig
from brain.gateway_voice.stt import NemoSpeechWsEngine
from brain.gateway_voice.tts import Qwen3TtsEngine

KEY = "test-key-not-a-real-one"


# ------------------------------------------------------------------ config


def test_the_voice_config_reads_both_key_names():
    cfg = VoiceConfig.from_env({
        "BRAIN_VOICE_STT_KEY": "stt-secret",
        "BRAIN_VOICE_TTS_KEY": "tts-secret",
    })
    assert cfg.stt_key == "stt-secret"
    assert cfg.tts_key == "tts-secret"


def test_the_keys_default_to_empty():
    """Empty is the shipped state and means "send nothing"."""
    cfg = VoiceConfig.from_env({})
    assert cfg.stt_key == "" and cfg.tts_key == ""


# --------------------------------------------------------------------- STT


def test_stt_sends_the_key_both_ways():
    """[Part A] the engine's own playground uses `?api_key=` on the websocket
    and `Authorization: Bearer` on HTTP; the docs say the header is for `/v1`
    routes and "WebSocket clients may use ?api_key=". Which one the upgrade
    honours is not stated, so the client sends both — guessing wrong would fail
    a cutover on the robot's live speech path."""
    engine = NemoSpeechWsEngine(url="ws://10.0.0.46:18801/v1/realtime", api_key=KEY)
    url, headers = engine.authorized()
    assert url == f"ws://10.0.0.46:18801/v1/realtime?api_key={KEY}"
    assert headers == {"Authorization": f"Bearer {KEY}"}


def test_stt_sends_nothing_without_a_key():
    engine = NemoSpeechWsEngine(url="ws://127.0.0.1:18801/v1/realtime")
    url, headers = engine.authorized()
    assert url == "ws://127.0.0.1:18801/v1/realtime"
    assert headers == {}


def test_stt_appends_to_an_existing_query_string():
    engine = NemoSpeechWsEngine(url="ws://h:1/v1/realtime?foo=1", api_key=KEY)
    url, _ = engine.authorized()
    assert url == f"ws://h:1/v1/realtime?foo=1&api_key={KEY}"


def test_stt_percent_encodes_the_key():
    """A key with a URL-special character must not corrupt the query string.
    `openssl rand -hex 32` produces none, but the client must not depend on the
    generator's alphabet."""
    engine = NemoSpeechWsEngine(url="ws://h:1/v1/realtime", api_key="a b&c=d")
    url, _ = engine.authorized()
    assert url == "ws://h:1/v1/realtime?api_key=a%20b%26c%3Dd"


def test_stt_connects_with_the_key_and_a_stub_that_refuses_without_it():
    """The end the engine actually uses: `open()` must reach a server that
    checks, and fail against one when the key is absent."""
    seen: dict[str, object] = {}

    class FakeWs:
        async def send(self, _payload): return None
        async def close(self): return None
        def __aiter__(self): return self
        async def __anext__(self): raise StopAsyncIteration

    async def fake_connect(url, **kw):
        headers = kw.get("additional_headers") or {}
        seen["url"], seen["headers"] = url, dict(headers)
        bearer = headers.get("Authorization", "")
        if f"api_key={KEY}" not in url and bearer != f"Bearer {KEY}":
            raise RuntimeError("401 missing or invalid bearer token")
        return FakeWs()

    import sys
    import types as _types
    stub = _types.ModuleType("websockets")
    stub.connect = fake_connect
    saved = sys.modules.get("websockets")
    sys.modules["websockets"] = stub
    try:
        engine = NemoSpeechWsEngine(url="ws://h:1/v1/realtime", api_key=KEY)
        asyncio.run(engine.open())
        assert f"api_key={KEY}" in str(seen["url"])
        assert seen["headers"]["Authorization"] == f"Bearer {KEY}"

        keyless = NemoSpeechWsEngine(url="ws://h:1/v1/realtime")
        with pytest.raises(Exception, match="not reachable"):
            asyncio.run(keyless.open())
    finally:
        if saved is not None:
            sys.modules["websockets"] = saved
        else:
            sys.modules.pop("websockets", None)


# --------------------------------------------------------------------- TTS


def test_tts_sends_the_bearer_header():
    engine = Qwen3TtsEngine(url="http://10.0.0.46:8013", api_key=KEY)
    assert engine.auth_headers() == {"Authorization": f"Bearer {KEY}"}


def test_tts_sends_no_header_without_a_key():
    """The local arm and this box before the cutover are keyless. A client that
    sent `Bearer ` with an empty key would be refused by an engine that has a
    key configured AND look authenticated to one that does not."""
    assert Qwen3TtsEngine(url="http://127.0.0.1:8013").auth_headers() == {}


def test_tts_puts_the_key_on_the_client_so_every_route_carries_it():
    engine = Qwen3TtsEngine(url="http://10.0.0.46:8013", api_key=KEY)
    client = engine._http()
    try:
        assert client.headers.get("authorization") == f"Bearer {KEY}"
    finally:
        asyncio.run(client.aclose())


def test_a_keyless_tts_client_carries_no_authorization_header():
    engine = Qwen3TtsEngine(url="http://127.0.0.1:8013")
    client = engine._http()
    try:
        assert "authorization" not in {k.lower() for k in client.headers}
    finally:
        asyncio.run(client.aclose())


# ----------------------------------------------- the wrapper's own check


def test_the_tts_wrapper_leaves_health_open_and_guards_the_rest():
    """[Part A.3] the check added to `deploy/tts-qwen3-vc/run_server.py`.

    The file cannot be imported here — it does `sys.path.append('/app/examples')`
    and imports the upstream package, which only exists inside the container —
    so this asserts the source, which is what a reviewer would read.
    """
    from pathlib import Path

    src = (Path(__file__).resolve().parents[2]
           / "deploy" / "tts-qwen3-vc" / "run_server.py").read_text()
    assert "_API_KEY = os.environ.get('TTS_API_KEY', '').strip()" in src
    assert "_OPEN_PATHS = ('/health',)" in src
    # inert without a key, so it is safe to land on a live speech path
    assert "if not _API_KEY:\n        return await call_next(request)" in src
    # constant-time comparison, the same as vLLM's middleware
    assert "secrets.compare_digest" in src
    assert "status_code=401" in src


# ------------------------------------------------------------- Tier B's key


def test_the_app_config_reads_the_tier_b_key():
    """[task 22] `BRAIN_TIER_B_KEY`.

    Task 22 Part B found that Tier B's key had nowhere to go: `TierConfig`
    carried an `api_key` and the gateway sent it, but nothing populated it —
    `GatewayConfig.from_mapping` is called only from a contract test, and
    `app.Config` had no key field. The cutover's first step would have restarted
    Tier B with a key and left the brain unable to send one.
    """
    from brain.app import Config

    assert Config.from_env({"BRAIN_TIER_B_KEY": "tier-b-secret"}).tier_b_key == "tier-b-secret"


def test_the_tier_b_key_defaults_to_empty():
    """Empty is the shipped state: `gateway.py` sends no Authorization header
    at all when the key is empty, so a local, unkeyed Tier B is unchanged."""
    from brain.app import Config

    assert Config.from_env({}).tier_b_key == ""


def test_the_gateway_sends_the_tier_b_key_as_a_bearer_and_nothing_when_empty():
    """The other end of the wire: what `TierConfig.api_key` actually produces."""
    from brain.gateway.gateway import _headers
    from brain.gateway.types import TierConfig

    keyed = _headers(TierConfig(base_url="http://x", served_model_name="tier-b",
                                    api_key="tier-b-secret"))
    assert keyed.get("Authorization") == "Bearer tier-b-secret"

    bare = _headers(TierConfig(base_url="http://x", served_model_name="tier-b"))
    assert "Authorization" not in bare
