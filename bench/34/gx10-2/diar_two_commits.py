#!/usr/bin/env python3
"""Two commits, one session: does the diarizer's numbering restart per commit?

Task 34 D.1d. D.1c put both voices inside ONE commit and found ids 1 and 2.
Ryan then saw two real turns -- himself and another person -- both tagged
speaker_1, which D.1c cannot explain. The difference is the commit boundary, so
this sends the two voices as two commits on one session and reads the tags on
each `.completed`.

    speaker 5105's clip -> commit -> final A
    speaker 7021's clip -> commit -> final B        (same socket, same session)

    final B tagged speaker 1  -> numbering restarts per COMMIT; an id is only
                                 meaningful inside one utterance
    final B tagged speaker 2  -> numbering is per SESSION and the fault is elsewhere

It also reports whether the second commit is accepted at all: `api.md:67-68` says
a session "finish[es] with input_audio_buffer.commit", and the vendor's own
playground closes the socket on `input_audio_buffer.committed`, so a session that
refuses further audio is itself the answer.
"""
from __future__ import annotations
import argparse, asyncio, json, sys, wave
import websockets


def load(p):
    with wave.open(p) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)
        return w.readframes(w.getnframes())


def summarise(tag, m):
    if m is None:
        print(f"  {tag}: NO completed event"); return
    if m.get("type") == "error":
        print(f"  {tag}: ERROR {m.get('error')!r}"); return
    ws = m.get("words") or []
    runs = []
    for w in ws:
        s = w.get("speaker")
        if runs and runs[-1][0] == s: runs[-1][1] += 1
        else: runs.append([s, 1])
    ids = []
    for w in ws:
        if w.get("speaker") not in ids: ids.append(w.get("speaker"))
    print(f"  {tag}: {len(ws)} words, runs {[(s,n) for s,n in runs]}, ids in order {ids}")
    print(f"        transcript {(m.get('transcript') or '')[:70]!r}…")


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wav_a"); ap.add_argument("wav_b")
    ap.add_argument("--url", default="ws://192.168.200.2:18801/v1/realtime")
    ap.add_argument("--chunk-ms", type=int, default=80)
    a = ap.parse_args()
    A, Bc = load(a.wav_a), load(a.wav_b)
    step = int(16000 * a.chunk_ms / 1000) * 2
    finals = []
    ev = asyncio.Event()

    async with websockets.connect(a.url, max_size=None) as ws:
        async def reader():
            async for raw in ws:
                m = json.loads(raw)
                t = m.get("type", "")
                if t.endswith("transcription.completed") or t == "error":
                    finals.append(m); ev.set()
        rt = asyncio.create_task(reader())
        await ws.send(json.dumps({"type": "session.update", "session": {
            "sample_rate": 16000, "automatic_punctuation": True,
            "speaker_diarization": True}}))
        await asyncio.sleep(0.2)

        for label, pcm in (("commit 1 (5105)", A), ("commit 2 (7021)", Bc)):
            ev.clear()
            for off in range(0, len(pcm), step):
                await ws.send(pcm[off:off + step])
            await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
            try:
                await asyncio.wait_for(ev.wait(), timeout=60)
                print(f"  -> {label}: completed event received")
            except TimeoutError:
                print(f"  -> {label}: TIMEOUT, no completed event (session may be finished)")
                break
        rt.cancel()

    print(f"\n# {len(finals)} completed event(s) on ONE session")
    for i, m in enumerate(finals, 1):
        summarise(f"final {i}", m)
    return 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
