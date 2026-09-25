#!/usr/bin/env python3
"""Task 103 stage 1(b): rc1 against rc2 on the twelve clean utterances.

ONLY THE DELTA BETWEEN ARMS IS REPORTED. This harness streams frames as fast
as the socket accepts them, so its absolute commit-to-final is not latency and
must never be read against results 87's 41 ms (results 103 B.3). Both arms run
through the identical harness, so the DIFFERENCE between them is the arm's and
is the quantity the brief asks for.
"""
import asyncio, json, pathlib, re, statistics, sys, time, wave
import websockets
sys.path.insert(0, "/home/ryan/repos/Hexapod/bench/82/gx10-2")
from secrets_read import env_value, yaml_api_key

URL = "ws://127.0.0.1:18802/v1/realtime"
SR, FRAME_B = 16000, 640
IDX = pathlib.Path("/home/ryan/repos/Hexapod/bench/103/gx10-2")
REPEATS = 3


def toks(s):
    return [w for w in re.sub(r"[^a-z0-9' ]", " ", s.lower()).split() if w]


def wer(ref, hyp):
    r, h = toks(ref), toks(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1])); prev = cur
    return d[len(h)] / len(r)


async def one(path):
    key = env_value("BRAIN_VOICE_STT_KEY") or env_value("STT_API_KEY") or yaml_api_key()
    with wave.open(path, "rb") as w:
        pcm = w.readframes(w.getnframes())
    async with websockets.connect(URL, max_size=None, ping_interval=None,
                                  additional_headers={"Authorization": "Bearer " + key}) as ws:
        await asyncio.wait_for(ws.recv(), 15)
        await ws.send(json.dumps({"type": "session.update", "session": {
            "sample_rate": SR, "automatic_punctuation": True,
            "speaker_diarization": True}}))
        await asyncio.wait_for(ws.recv(), 15)
        for k in range(len(pcm) // FRAME_B):
            await ws.send(pcm[k * FRAME_B:(k + 1) * FRAME_B])
        t0 = time.monotonic()
        await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
        acc = ""
        while True:
            raw = await asyncio.wait_for(ws.recv(), 15)
            if isinstance(raw, (bytes, bytearray)):
                continue
            m = json.loads(raw); t = m.get("type", "")
            if "delta" in t:
                acc += m.get("delta", "") or ""
            if t.endswith("completed") or t.endswith(".done"):
                return (m.get("transcript") or m.get("text") or acc,
                        (time.monotonic() - t0) * 1000.0)


async def main():
    rc = sys.argv[1]
    rows = json.loads(pathlib.Path("bench/82/gx10-2/B1-index.json").read_text())
    out = []
    print(f"  T={time.strftime('%H:%M:%SZ', time.gmtime())}  rc={rc}  n={len(rows)} x{REPEATS}")
    for r in rows:
        ms, txt = [], ""
        for _ in range(REPEATS):
            txt, t = await one(r["file"])
            ms.append(t)
        out.append(dict(id=r["id"], ref=r["text"], hyp=txt,
                        wer=round(wer(r["text"], txt), 4),
                        ms_median=round(statistics.median(ms), 1),
                        ms_all=[round(x, 1) for x in ms]))
        print(f"  {r['id']}  wer {out[-1]['wer']:.3f}  median {out[-1]['ms_median']:7.1f} ms")
    (IDX / f"B3-clean-rc{rc}.json").write_text(json.dumps(out, indent=2) + "\n")
    print(f"\n  mean WER {statistics.mean(r['wer'] for r in out):.4f}   "
          f"median-of-medians {statistics.median(r['ms_median'] for r in out):.1f} ms")

asyncio.run(main())
