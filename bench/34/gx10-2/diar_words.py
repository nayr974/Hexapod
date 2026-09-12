#!/usr/bin/env python3
"""Dump the per-word speaker tags of one realtime final, for D.2's reduce rule.

Task 34 D.1c. The question is not whether diarization runs -- D.1b settled that --
but what a MIXED-SPEAKER final actually looks like word by word, how the ids are
assigned, and whether two speakers separate at all. D.2 has to reduce per-word
tags to one speaker per turn and cannot write that rule against a guess.

    diar_words.py <wav> [--no-diar] [--url ws://...]

Prints every word with its speaker, collapses the sequence into runs, and reports
the id set with first-appearance order, since "0 and 1 in order of first speech"
is a hypothesis and not a documented contract.
"""
from __future__ import annotations
import argparse, asyncio, json, sys, time, wave
import websockets


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("--no-diar", action="store_true")
    ap.add_argument("--chunk-ms", type=int, default=80)
    ap.add_argument("--url", default="ws://192.168.200.2:18801/v1/realtime")
    a = ap.parse_args()

    with wave.open(a.wav) as w:
        sr = w.getframerate(); pcm = w.readframes(w.getnframes())
    step = int(sr * a.chunk_ms / 1000) * 2
    final = None
    done = asyncio.Event()

    async with websockets.connect(a.url, max_size=None) as ws:
        async def reader():
            nonlocal final
            async for raw in ws:
                m = json.loads(raw)
                if m.get("type","").endswith("transcription.completed"):
                    final = m; done.set()
                elif m.get("type") == "error":
                    final = m; done.set()
        rt = asyncio.create_task(reader())
        sess = {"sample_rate": sr, "automatic_punctuation": True}
        if not a.no_diar:
            sess["speaker_diarization"] = True
        await ws.send(json.dumps({"type": "session.update", "session": sess}))
        await asyncio.sleep(0.2)
        for off in range(0, len(pcm), step):
            await ws.send(pcm[off:off+step])
        await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
        try:
            await asyncio.wait_for(done.wait(), timeout=60)
        except TimeoutError:
            print("TIMEOUT"); return 1
        rt.cancel()

    if final.get("type") == "error":
        print(f"  ERROR {final.get('error')!r}"); return 1
    words = final.get("words") or []
    print(f"# {a.wav}  {len(pcm)/2/sr:.2f} s  diar={'off' if a.no_diar else 'on'}")
    print(f"# final keys: {sorted(final.keys())}")
    print(f"# {len(words)} words; word keys: {sorted(words[0].keys()) if words else 'none'}")
    if not words:
        return 0
    # runs of consecutive identical speaker
    runs = []
    for w in words:
        s = w.get("speaker")
        if runs and runs[-1][0] == s: runs[-1][1].append(w)
        else: runs.append((s, [w]))
    print(f"# {len(runs)} speaker run(s):")
    for s, ws_ in runs:
        print(f"    speaker {s!r:>6}  {len(ws_):>3} words  "
              f"{ws_[0].get('start'):>7.2f}-{ws_[-1].get('end'):<7.2f}s  "
              f"{' '.join(x['word'] for x in ws_[:7])}{' …' if len(ws_)>7 else ''}")
    order = []
    for w in words:
        s = w.get("speaker")
        if s not in order: order.append(s)
    print(f"# distinct ids in order of first appearance: {order}")
    return 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
