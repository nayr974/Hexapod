#!/usr/bin/env python3
"""Task 17 Part C.2: this box's standalone engine numbers, measured from gx10-2
against gx10-2 over the LAN address the engines bind. Nothing here touches
gx10-1. The GPU carries the three engines loaded and otherwise idle.

Run: /home/ryan/venvs/vllm/bin/python bench/17/partC/standalone.py
"""
import asyncio, json, time, sys
import httpx, websockets

BIND = "10.0.0.46"
STT_WS = f"ws://{BIND}:18801/v1/realtime"
TTS = f"http://{BIND}:8013"
TIERB = f"http://{BIND}:8004"

# The fixed sentence. Kept identical to what task 06 used for the TTS row so the
# two boxes' numbers are about the box, not the text.
SENTENCE = ("Hello there. I'm your robot assistant, and I'm glad to be here "
            "with you today.")
SAMPLE_RATE = 24000        # the server's PCM16LE mono rate
BYTES_PER_SAMPLE = 2


async def health():
    out = {}
    async with httpx.AsyncClient(timeout=10) as c:
        for name, url in (("tier-b", f"{TIERB}/health"),
                          ("tts", f"{TTS}/health"),
                          ("stt", f"http://{BIND}:18801/health")):
            t0 = time.perf_counter()
            r = await c.get(url)
            out[name] = (r.status_code, (time.perf_counter() - t0) * 1000)
    return out


async def stt_session():
    """Open one STT session and close it. This is the reachability and handshake
    check the brief asks for; it is NOT a transcription accuracy measurement."""
    t0 = time.perf_counter()
    async with websockets.connect(STT_WS, open_timeout=15) as ws:
        opened = (time.perf_counter() - t0) * 1000
        greeting = None
        try:
            greeting = await asyncio.wait_for(ws.recv(), timeout=3)
        except asyncio.TimeoutError:
            pass
    closed = (time.perf_counter() - t0) * 1000
    return opened, closed, greeting


async def tts_once():
    """One synthesis of SENTENCE through the streaming endpoint. First-chunk
    time is measured from the request going out to the first PCM byte arriving."""
    body = {"model": "tts-1", "input": SENTENCE,
            "voice": "ref_voice", "response_format": "pcm"}
    total = 0
    first_ms = None
    t0 = time.perf_counter()
    async with httpx.AsyncClient(timeout=120) as c:
        async with c.stream("POST", f"{TTS}/v1/audio/speech", json=body) as r:
            r.raise_for_status()
            async for chunk in r.aiter_bytes():
                if not chunk:
                    continue
                if first_ms is None:
                    first_ms = (time.perf_counter() - t0) * 1000
                total += len(chunk)
    wall = time.perf_counter() - t0
    audio_s = total / (SAMPLE_RATE * BYTES_PER_SAMPLE)
    return first_ms, wall, total, audio_s, (wall / audio_s if audio_s else float("nan"))


async def tierb_once():
    body = {"model": "tier-b",
            "messages": [{"role": "user",
                          "content": "In one sentence, what is a hexapod robot?"}],
            "max_tokens": 256, "temperature": 0,
            # Thinking OFF, as task 01 ran it (bench/01/warmup.py) and as the
            # brain's gateway sends it. With thinking on, a short budget is spent
            # entirely on reasoning and content comes back null.
            "chat_template_kwargs": {"enable_thinking": False}}
    t0 = time.perf_counter()
    async with httpx.AsyncClient(timeout=120) as c:
        r = await c.post(f"{TIERB}/v1/chat/completions", json=body)
        r.raise_for_status()
        d = r.json()
    wall = time.perf_counter() - t0
    ch = d["choices"][0]
    msg = ch["message"]
    # Qwen3.5 is a reasoning model and the unit runs --reasoning-parser qwen3, so
    # a short budget can be spent entirely on reasoning_content and leave
    # content null. Report both, and the finish_reason, rather than crashing.
    content = (msg.get("content") or "").strip()
    reasoning = (msg.get("reasoning_content") or "").strip()
    return wall, d["usage"], content, reasoning, ch.get("finish_reason")


async def main():
    print(f"# task 17 Part C.2 standalone numbers, host gx10-2, bind {BIND}")
    print(f"# {time.strftime('%Y-%m-%dT%H:%M:%S%z')}")
    print()
    print("== /health ==")
    for name, (code, ms) in (await health()).items():
        print(f"  {name:7s} {code}  {ms:6.1f} ms")

    print()
    print("== STT: one session opened and closed ==")
    opened, closed, greeting = await stt_session()
    print(f"  websocket open   : {opened:.1f} ms  ({STT_WS})")
    print(f"  open+close total : {closed:.1f} ms")
    print(f"  first server msg : {str(greeting)[:160] if greeting else '(none within 3 s)'}")

    print()
    print("== TTS: one synthesis of the fixed sentence, streaming PCM ==")
    print(f"  text: {SENTENCE!r}")
    first_ms, wall, total, audio_s, rtf = await tts_once()
    print(f"  first chunk      : {first_ms:.1f} ms")
    print(f"  total wall       : {wall:.3f} s")
    print(f"  pcm bytes        : {total}  ({audio_s:.3f} s of audio at {SAMPLE_RATE} Hz mono s16le)")
    print(f"  real-time factor : {rtf:.4f}  (wall / audio; lower is faster than real time)")

    print()
    print("== Tier B: one completion ==")
    wall, usage, text, reasoning, finish = await tierb_once()
    print(f"  wall             : {wall:.3f} s")
    print(f"  finish_reason    : {finish}")
    print(f"  usage            : {json.dumps(usage)}")
    print(f"  reasoning_content: {reasoning[:160] if reasoning else '(none)'}")
    print(f"  content          : {text[:200] if text else '(none)'}")

asyncio.run(main())
