#!/usr/bin/env python3
"""Two turns, NO commit between them: do the ids persist?

Task 34 D.1g. D.1f refuted the gap hypothesis -- the cache resets at 0, 1, 3, 10
and 30 s and whether one or two speakers were established. So gx10-1's live
observation (a lone voice 3.2 s after a two-voice turn still speaker_2) has some
other cause, and the obvious candidate is that the COMMIT is what resets it and
the gateway does not commit between turns.

The engine can finalise on silence instead: `endpointing_ms` is a session field,
"end-of-utterance silence threshold". So this feeds voice A, then SILENCE frames
until a final arrives, then voice B, then silence again -- and never sends
`input_audio_buffer.commit` at all.

    ids persist (B = 2)  -> the commit is the reset, not the turn boundary, and
                            live behaviour differs from D.1d because the gateway
                            ends turns by endpointing rather than by committing
    ids restart (B = 1)  -> something else again
"""
from __future__ import annotations
import argparse, asyncio, json, sys, wave
import websockets

def load(p):
    with wave.open(p) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)
        return w.readframes(w.getnframes())

async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="ws://192.168.200.2:18801/v1/realtime")
    ap.add_argument("--silence-s", type=float, default=3.0)
    ap.add_argument("--endpointing-ms", type=float, default=800)
    a = ap.parse_args()
    A = load("bench/05/ref/ref-librispeech-5105.wav")
    B = load("bench/05/ref/other-7021.wav")
    step = int(16000 * 0.08) * 2
    sil = b"\x00\x00" * int(16000 * 0.08)
    finals = []

    async with websockets.connect(a.url, max_size=None) as ws:
        async def rd():
            async for raw in ws:
                m = json.loads(raw)
                t = m.get("type", "")
                if t.endswith("transcription.completed"):
                    ids = []
                    for w in (m.get("words") or []):
                        if w.get("speaker") not in ids: ids.append(w.get("speaker"))
                    finals.append(ids)
                    print(f"    final {len(finals)}: ids {ids}  "
                          f"{len(m.get('words') or [])} words  "
                          f"{(m.get('transcript') or '')[:46]!r}…")
                elif t == "error":
                    print(f"    ERROR {m.get('error')!r}")
        rt = asyncio.create_task(rd())
        await ws.send(json.dumps({"type": "session.update", "session": {
            "sample_rate": 16000, "automatic_punctuation": True,
            "speaker_diarization": True, "endpointing_ms": a.endpointing_ms}}))
        await asyncio.sleep(0.2)

        for label, pcm in (("voice A (5105)", A), ("voice B (7021)", B)):
            print(f"  -> feeding {label}, then {a.silence_s:.1f} s of silence, NO commit")
            for o in range(0, len(pcm), step):
                await ws.send(pcm[o:o + step])
            for _ in range(int(a.silence_s / 0.08)):
                await ws.send(sil)
            await asyncio.sleep(1.0)
        await asyncio.sleep(2.0)
        rt.cancel()

    print(f"\n# {len(finals)} final(s), NO commit sent at any point")
    for i, ids in enumerate(finals, 1):
        print(f"  final {i}: {ids}")
    if len(finals) >= 2:
        print(f"# verdict: {'IDS PERSIST across the turn boundary' if 2 in (finals[-1] or []) else 'ids restarted'}")
    else:
        print("# fewer than two finals -- endpointing did not split the turns; inconclusive")
    return 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
