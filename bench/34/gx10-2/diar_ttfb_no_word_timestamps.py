#!/usr/bin/env python3
"""First-token time on the realtime WebSocket, with speaker diarization on or off.

Task 34 D.1b. A variant of task 09's `bench/09/partB/ws_probe.py` rather than an
edit of it -- that probe is a working instrument and this needs a different
reported quantity, so it is copied and narrowed instead of changed.

Reports TIME TO FIRST PARTIAL (the first
`conversation.item.input_audio_transcription.delta`) measured from the first
audio byte sent, which is the "first token" the brief asks for. The clip is fed
UNPACED so the measurement is the engine's latency and not the clip's real-time
duration; the same clip and the same chunking are used in both arms.

    diar_ttfb.py <wav> --diar on|off [--runs 3] [--url ws://...]

On every run it also prints whether `words` came back and whether any word
carried a `speaker`, because `speaker_diarization: true` with no diarizer loaded
is documented to be rejected, and a silent absence of tags would otherwise look
like a pass.
"""
from __future__ import annotations
import argparse, asyncio, json, statistics as st, sys, time, wave
import websockets


async def one_run(url: str, pcm: bytes, sr: int, chunk_ms: int, diar: bool):
    step = int(sr * chunk_ms / 1000) * 2
    t_first_partial = None
    words_seen = None
    speakers_seen = None
    err = None
    final_text = None
    done = asyncio.Event()

    async with websockets.connect(url, max_size=None) as ws:
        async def reader():
            nonlocal t_first_partial, words_seen, speakers_seen, err, final_text
            async for raw in ws:
                m = json.loads(raw)
                typ = m.get("type", "")
                if typ.endswith("transcription.delta") and t_first_partial is None:
                    t_first_partial = time.monotonic() - t0
                if typ.endswith("transcription.completed"):
                    w = m.get("words")
                    words_seen = len(w) if isinstance(w, list) else 0
                    speakers_seen = sum(1 for x in (w or []) if x.get("speaker") is not None)
                    final_text = m.get("transcript")
                    done.set()
                if typ == "error":
                    err = m.get("error", m)
                    done.set()

        rt = asyncio.create_task(reader())
        sess = {"sample_rate": sr, "automatic_punctuation": True}  # word_timestamps DELIBERATELY OMITTED
        if diar:
            sess["speaker_diarization"] = True
        await ws.send(json.dumps({"type": "session.update", "session": sess}))
        await asyncio.sleep(0.2)

        t0 = time.monotonic()
        for off in range(0, len(pcm), step):
            await ws.send(pcm[off:off + step])
        await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
        try:
            await asyncio.wait_for(done.wait(), timeout=30)
        except TimeoutError:
            err = "TIMEOUT"
        rt.cancel()
    return t_first_partial, words_seen, speakers_seen, err, final_text


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("--diar", choices=("on", "off"), required=True)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--chunk-ms", type=int, default=80)
    ap.add_argument("--url", default="ws://192.168.200.2:18801/v1/realtime")
    a = ap.parse_args()

    with wave.open(a.wav) as w:
        assert w.getsampwidth() == 2 and w.getnchannels() == 1, "want 16-bit mono"
        sr = w.getframerate()
        pcm = w.readframes(w.getnframes())
    print(f"# {a.wav}: {sr} Hz, {len(pcm)/2/sr:.2f} s; diar={a.diar}; {a.runs} runs, unpaced")

    ts = []
    for i in range(1, a.runs + 1):
        t, nw, nsp, err, text = await one_run(a.url, pcm, sr, a.chunk_ms, a.diar == "on")
        if err:
            print(f"  run {i}: ERROR {err!r}")
            continue
        ts.append(t)
        print(f"  run {i}: first partial {t*1000:8.1f} ms   words {nw}   words with speaker {nsp}")
        if i == 1:
            print(f"          transcript {text!r}")
    if ts:
        print(f"# first-partial ms: {[round(x*1000,1) for x in ts]}  "
              f"median {st.median(ts)*1000:.1f}  mean {st.mean(ts)*1000:.1f}")
    return 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
