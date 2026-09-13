#!/usr/bin/env python3
"""Does the diarizer's speaker cache survive a gap between commits?

Task 34 D.1f. gx10-1's live rows show a lone-voice commit 3.2 s after a two-voice
commit still tagged speaker_2 -- the cache survived. D.1d found a lone-voice
commit immediately after a ONE-voice commit renumbered to 1 -- it did not. The
planning session's hypothesis is that the inter-commit GAP is the variable.

The two observations differ in a second way as well: how many speakers were
established when the second commit landed. Testing the gap alone would leave that
alternative untested, so this is a grid.

    arm A (mirrors gx10-1)  commit1 = A+B (ids 1,2) -> gap -> commit2 = B alone
                            B stays 2  -> cache survived
                            B becomes 1-> cache reset
    arm B (mirrors D.1d)    commit1 = A alone (id 1) -> gap -> commit2 = B alone
                            B becomes 2-> cache survived
                            B is 1     -> cache reset

Arm A is the discriminating read: "B stays 2" cannot be produced by a reset,
because a reset would make the only voice present speaker 1.

    diar_gap_grid.py --gaps 0 1 3 10 30
"""
from __future__ import annotations
import argparse, asyncio, json, sys, time, wave
import websockets

CLIPS = {
    "A":  "bench/05/ref/ref-librispeech-5105.wav",          # speaker 5105
    "B":  "bench/05/ref/other-7021.wav",                    # speaker 7021
    "AB": "bench/34/gx10-2/clips/two-speakers-5105-then-7021.wav",
}

def load(p):
    with wave.open(p) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)
        return w.readframes(w.getnframes())

async def run(url, first_pcm, second_pcm, gap):
    step = int(16000 * 0.08) * 2
    finals = []
    ev = asyncio.Event()
    async with websockets.connect(url, max_size=None) as ws:
        async def rd():
            async for raw in ws:
                m = json.loads(raw)
                if m.get("type","").endswith("transcription.completed") or m.get("type")=="error":
                    finals.append(m); ev.set()
        rt = asyncio.create_task(rd())
        await ws.send(json.dumps({"type":"session.update","session":{
            "sample_rate":16000,"automatic_punctuation":True,"speaker_diarization":True}}))
        await asyncio.sleep(0.2)
        for pcm in (first_pcm, second_pcm):
            ev.clear()
            for o in range(0, len(pcm), step):
                await ws.send(pcm[o:o+step])
            await ws.send(json.dumps({"type":"input_audio_buffer.commit"}))
            try:
                await asyncio.wait_for(ev.wait(), timeout=60)
            except TimeoutError:
                finals.append({"type":"error","error":"TIMEOUT"}); break
            if pcm is first_pcm and gap:
                await asyncio.sleep(gap)          # silence: nothing sent at all
        rt.cancel()
    out = []
    for m in finals:
        if m.get("type") == "error":
            out.append(None); continue
        ids = []
        for w in (m.get("words") or []):
            if w.get("speaker") not in ids: ids.append(w.get("speaker"))
        out.append(ids)
    return out

async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gaps", type=float, nargs="+", default=[0,1,3,10,30])
    ap.add_argument("--url", default="ws://192.168.200.2:18801/v1/realtime")
    a = ap.parse_args()
    P = {k: load(v) for k, v in CLIPS.items()}
    print(f"# arm A: commit1 = A+B (expects ids [1,2]) -> gap -> commit2 = B alone")
    print(f"# arm B: commit1 = A alone (expects [1])    -> gap -> commit2 = B alone")
    print(f"# {'gap s':>6} | {'arm A commit1':>14} {'commit2':>9} {'verdict':>10} | {'arm B commit1':>14} {'commit2':>9} {'verdict':>10}")
    for g in a.gaps:
        ra = await run(a.url, P["AB"], P["B"], g)
        rb = await run(a.url, P["A"],  P["B"], g)
        def vA(ids): return "?" if not ids else ("SURVIVED" if ids == [2] else "reset" if ids == [1] else f"odd {ids}")
        def vB(ids): return "?" if not ids else ("SURVIVED" if ids == [2] else "reset" if ids == [1] else f"odd {ids}")
        print(f"  {g:>6.0f} | {str(ra[0] if len(ra)>0 else '-'):>14} {str(ra[1] if len(ra)>1 else '-'):>9} "
              f"{vA(ra[1] if len(ra)>1 else None):>10} | {str(rb[0] if len(rb)>0 else '-'):>14} "
              f"{str(rb[1] if len(rb)>1 else '-'):>9} {vB(rb[1] if len(rb)>1 else None):>10}")
    return 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
