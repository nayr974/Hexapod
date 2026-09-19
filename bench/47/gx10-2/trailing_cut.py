#!/usr/bin/env python3
"""Does committing immediately after the last sample lose trailing words?

Task 47, gx10-2. Ryan reports the transcriber cutting the last half-second or
second of his speech. The engine's only finalisation trigger is
`input_audio_buffer.commit` (measured in task 34 D.1g: zero finals arrived from
endpointing alone), so the question is whether the audio already sent is fully
transcribed when the commit lands, or whether the tail needs trailing silence to
be flushed through the encoder.

Same clip, same session settings, three tail treatments:

    tight   commit immediately after the last audio sample
    pad250  250 ms of digital silence appended, then commit
    pad1000 1000 ms appended, then commit

If `tight` returns fewer words than the padded arms, the engine needs trailing
audio and a client that commits on the last sample loses the tail.
"""
from __future__ import annotations
import argparse, asyncio, json, sys, wave
import websockets

async def one(url, pcm, pad_ms):
    sr, step = 16000, int(16000 * 0.08) * 2
    sil = b"\x00\x00" * int(16000 * pad_ms / 1000)
    final = None; done = asyncio.Event()
    async with websockets.connect(url, max_size=None) as ws:
        async def rd():
            nonlocal final
            async for raw in ws:
                m = json.loads(raw)
                if m.get("type","").endswith("transcription.completed") or m.get("type")=="error":
                    final = m; done.set()
        rt = asyncio.create_task(rd())
        await ws.send(json.dumps({"type":"session.update","session":{
            "sample_rate":sr,"automatic_punctuation":True}}))
        await asyncio.sleep(0.2)
        body = pcm + sil
        for o in range(0, len(body), step):
            await ws.send(body[o:o+step])
        await ws.send(json.dumps({"type":"input_audio_buffer.commit"}))
        try: await asyncio.wait_for(done.wait(), timeout=60)
        except TimeoutError: return None
        rt.cancel()
    return final

async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wav"); ap.add_argument("--url", required=True)
    ap.add_argument("--runs", type=int, default=2)
    a = ap.parse_args()
    with wave.open(a.wav) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000,1,2)
        pcm = w.readframes(w.getnframes())
    print(f"# {a.wav}: {len(pcm)/2/16000:.2f} s, {a.runs} run(s) per arm")
    for label, pad in (("tight   (commit on last sample)",0),
                       ("pad250  (250 ms silence first)",250),
                       ("pad1000 (1000 ms silence first)",1000)):
        for r in range(a.runs):
            m = await one(a.url, pcm, pad)
            if m is None or m.get("type")=="error":
                print(f"  {label} run {r+1}: no final"); continue
            t = (m.get("transcript") or "")
            print(f"  {label} run {r+1}: {len(t.split()):>3} words, audio_processed "
                  f"{m.get('audio_processed')}, ends …{t[-58:]!r}")
    return 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
