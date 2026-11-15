"""490 (2): a TTS start after a run of barges costs what a cold start costs.

476's hour: a reply's TTS first byte at 3097 ms, 1.3 s after the third barge
`tts_cancel` in 12 s. Bench 490 (2) on gx10-2 found why: the brain's cancel
closes its HTTP response, and `deploy/tts-qwen3-vc/run_server.py`'s producer
thread never heard it -- it kept `_model_lock` until the cancelled clause was
synthesised to the end, so the next request queued behind every barged one.

`run_server.py` is imported for real (`tests/deploy/tts_server.py`). The double
is upstream's engine, modelling the found cause: a generation yields chunk
after chunk until its text is done unless the caller stops pulling, and the
wrapper's lock is the only thing serialising requests. Cancels arrive the four
ways they can: the task cancelled at its await, the generator closed at a
yield, and the client hanging up under an ASGI 2.3 and a 2.4 server.
"""

from __future__ import annotations

import asyncio
import threading
import time

import pytest

from tests.deploy.tts_server import KEY, load_server, seed_store

PREFILL_S = 0.10
CHUNK_S = 0.05
SHORT = "Sure."  # 2 chunks
LONG = "x" * 40  # 40 chunks: 2 s of engine time per barged clause
#: Slack over the cold first byte: one chunk (the stop is seen between chunks)
#: plus the lock slice plus scheduling. A start queued behind three barged
#: 2 s clauses misses it by seconds.
SLACK_S = 0.30


class EngineDouble:
    """`tts_model`: runs a generation to its end unless it is closed."""

    def __init__(self) -> None:
        self.active = 0
        self.max_active = 0
        self._guard = threading.Lock()

    def generate_voice_clone_streaming(self, *, text, **_kw):
        with self._guard:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        try:
            time.sleep(PREFILL_S)
            n = max(2, len(text))
            for i in range(n):
                if i:
                    time.sleep(CHUNK_S)
                yield b"\x01\x00" * 240, 24000, {"chunk_index": i, "is_final": i == n - 1}
        finally:
            with self._guard:
                self.active -= 1


@pytest.fixture
def server(tmp_path, monkeypatch):
    root = tmp_path / "store"
    seed_store(root)
    mod = load_server(monkeypatch, root, KEY)
    up = mod.openai_server
    up._model_lock = threading.Lock()
    up.SAMPLE_RATE = 24000
    up.tts_model = EngineDouble()
    up._seed_rng = lambda _seed: None
    up._voice_seed = lambda _name: 0
    up._split_text_for_generation = lambda text, _n: [text]
    up._max_chars_per_segment = lambda: 1000
    up._merge_instruct = lambda _cfg, instruct: instruct
    up._load_voice_clone_prompt = lambda *_a: None
    up._to_pcm16 = lambda chunk: chunk
    return mod


CFG = {"ref_audio": "/voices/voice.wav", "ref_text": "t", "chunk_size": 8}


async def first_byte_drained(mod, text) -> float:
    t0 = time.perf_counter()
    first = None
    async for _ in mod._stream_chunks_timed(CFG, text, "ref_voice", 1.0):
        if first is None:
            first = time.perf_counter() - t0
    return first


async def barge_task_cancel(mod) -> None:
    got = asyncio.Event()

    async def run():
        async for _ in mod._stream_chunks_timed(CFG, LONG, "ref_voice", 1.0):
            got.set()

    task = asyncio.create_task(run())
    await got.wait()
    await asyncio.sleep(CHUNK_S / 2)  # parked on the queue's await, as a barge finds it
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


async def barge_aclose(mod) -> None:
    gen = mod._stream_chunks_timed(CFG, LONG, "ref_voice", 1.0)
    await gen.__anext__()
    await gen.aclose()


def barge_asgi(spec: str):
    async def barge(mod) -> None:
        hung_up = asyncio.Event()
        sent_body = asyncio.Event()

        async def receive():
            await hung_up.wait()
            return {"type": "http.disconnect"}

        async def send(message):
            if hung_up.is_set():
                raise OSError("client gone")  # what an ASGI 2.4 server does
            if message["type"] == "http.response.body" and message.get("body"):
                sent_body.set()

        async def audio_stream():  # upstream's closure, openai_server.py:519
            async for raw in mod._stream_chunks_timed(CFG, LONG, "ref_voice", 1.0):
                yield raw

        response = mod.openai_server.StreamingResponse(audio_stream(), media_type="audio/pcm")
        scope = {"type": "http", "asgi": {"spec_version": spec}}
        call = asyncio.create_task(response(scope, receive, send))
        await sent_body.wait()
        hung_up.set()
        await asyncio.gather(call, return_exceptions=True)

    return barge


BARGES = {
    "task_cancel": barge_task_cancel,
    "aclose": barge_aclose,
    "asgi_2.3_hangup": barge_asgi("2.3"),
    "asgi_2.4_hangup": barge_asgi("2.4"),
}


@pytest.mark.parametrize("how", sorted(BARGES))
def test_a_start_after_three_barges_gets_its_first_byte_as_fast_as_a_cold_one(server, how):
    async def scenario():
        cold = await first_byte_drained(server, SHORT)
        t_round = time.perf_counter()
        for _ in range(3):
            await BARGES[how](server)
            await asyncio.sleep(0.05)
        assert time.perf_counter() - t_round < 12.0  # three cancels inside 12 s
        try:
            after = await asyncio.wait_for(first_byte_drained(server, SHORT),
                                           timeout=cold + SLACK_S + 1.0)
        except TimeoutError:
            after = float("inf")
        return cold, after

    cold, after = asyncio.run(scenario())
    assert after <= cold + SLACK_S, (
        f"first byte after three barges {after * 1000:.0f} ms vs cold {cold * 1000:.0f} ms: "
        "a cancelled synthesis is still holding the engine")
    # And nothing barged is still generating once the start has come back.
    deadline = time.perf_counter() + 1.0
    while server.openai_server.tts_model.active and time.perf_counter() < deadline:
        time.sleep(0.01)
    assert server.openai_server.tts_model.active == 0
