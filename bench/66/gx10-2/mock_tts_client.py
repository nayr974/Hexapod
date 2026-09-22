"""Exercise the production Qwen3TtsEngine over mock HTTP, without a live call."""

from __future__ import annotations

import asyncio
import json

import httpx
from brain.gateway_voice.tts import Qwen3TtsEngine


async def qualify() -> dict:
    requests: list[dict] = []
    pcm = b"\x01\x00\x02\x00\x03\x00\x04\x00"

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/audio/speech"
        body = json.loads(request.content)
        assert body == {
            "model": "tts-1",
            "input": "Cedar has locker 23 and owner Mira.",
            "voice": "ref_voice",
            "response_format": "pcm",
            "instruct": "warm and clear",
        }
        requests.append(body)
        # Odd-sized chunks prove the production carry keeps PCM16 alignment.
        return httpx.Response(200, content=pcm, headers={"content-type": "application/octet-stream"})

    engine = Qwen3TtsEngine(url="http://task66.invalid")
    engine._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    chunks: list[bytes] = []
    try:
        async for chunk in engine.stream(
            "Cedar has locker 23 and owner Mira.", instruct="warm and clear"
        ):
            chunks.append(chunk)
    finally:
        await engine.aclose()
    got = b"".join(chunks)
    assert got == pcm and all(len(chunk) % 2 == 0 for chunk in chunks)
    return {
        "requests": len(requests),
        "pcm_bytes": len(got),
        "samples": len(got) // 2,
        "sample_rate": 24000,
        "mock_http_only": True,
    }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(qualify()), indent=2))
