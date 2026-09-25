#!/usr/bin/env python3
"""Task 103 B.4: WER with and without speech_contexts, per shape.

Streams each utterance to the STAND-IN on 127.0.0.1:18802 as 20 ms LE PCM16
frames, commits, waits for the final. The live STT on :18801 is never touched.
The key is read by bench/82's secrets_read, never placed on an argv.
"""
import asyncio, json, pathlib, re, statistics, sys, time, wave

import websockets
sys.path.insert(0, "/home/ryan/repos/Hexapod/bench/82/gx10-2")
from secrets_read import env_value, yaml_api_key

URL = "ws://127.0.0.1:18802/v1/realtime"
SR, FRAME_B = 16000, 640
IDX = pathlib.Path("/home/ryan/repos/Hexapod/bench/103/gx10-2")

# The boost list. House words and proper names only -- deliberately NOT the
# homophone pairs, so that a shape this lever cannot reach stays unreached and
# the result is readable.
PHRASES = ["Sortformer", "Nemotron", "Parakeet", "coxa", "femur", "tibia",
           "Hexapod", "tripod gait", "Tier B", "gist"]


def toks(s):
    return [w for w in re.sub(r"[^a-z0-9' ]", " ", s.lower()).split() if w]


def wer(ref, hyp):
    r, h = toks(ref), toks(hyp)
    if not r:
        return None
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev = cur
    return d[len(h)] / len(r)


async def one(row, contexts, boost):
    key = env_value("BRAIN_VOICE_STT_KEY") or env_value("STT_API_KEY") or yaml_api_key()
    sess = {"sample_rate": SR, "automatic_punctuation": True,
            "speaker_diarization": True}
    if contexts:
        sess["speech_contexts"] = [{"phrases": contexts, "boost": boost}]
    with wave.open(row["file"], "rb") as w:
        pcm = w.readframes(w.getnframes())
    async with websockets.connect(URL, max_size=None, ping_interval=None,
                                  additional_headers={"Authorization": "Bearer " + key}) as ws:
        await asyncio.wait_for(ws.recv(), 15)
        await ws.send(json.dumps({"type": "session.update", "session": sess}))
        m = json.loads(await asyncio.wait_for(ws.recv(), 15))
        if m.get("type") == "error":
            return {"error": str(m.get("error"))[:140]}
        acc, final, t_commit = "", None, None
        for i in range(0, len(pcm), FRAME_B):
            await ws.send(pcm[i:i + FRAME_B])
        t_commit = time.monotonic()
        await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
        try:
            while True:
                raw = await asyncio.wait_for(ws.recv(), 15)
                if isinstance(raw, (bytes, bytearray)):
                    continue
                mm = json.loads(raw); t = mm.get("type", "")
                if "delta" in t:
                    acc += mm.get("delta", "") or ""
                if t.endswith("completed") or t.endswith(".done"):
                    final = mm.get("transcript") or mm.get("text") or acc
                    break
        except asyncio.TimeoutError:
            final = acc
        return {"text": final or "", "commit_to_final_ms":
                round((time.monotonic() - t_commit) * 1000, 1)}


async def main():
    rows = json.loads((IDX / "B4-index.json").read_text())
    boost = float(sys.argv[1]) if len(sys.argv) > 1 else 5.0
    out = []
    print(f"  T={time.strftime('%H:%M:%SZ', time.gmtime())}  boost={boost}  "
          f"phrases={len(PHRASES)}")
    print(f"  {'id':5s} {'shape':6s} {'WER off':>8s} {'WER on':>8s}  transcript (biased arm)")
    for row in rows:
        off = await one(row, None, 0)
        on = await one(row, PHRASES, boost)
        if "error" in off or "error" in on:
            print(f"  {row['id']:5s} ERROR {off.get('error') or on.get('error')}")
            continue
        w_off, w_on = wer(row["text"], off["text"]), wer(row["text"], on["text"])
        out.append(dict(id=row["id"], shape=row["shape"], ref=row["text"],
                        off=off["text"], on=on["text"],
                        wer_off=round(w_off, 4), wer_on=round(w_on, 4),
                        ms_off=off["commit_to_final_ms"],
                        ms_on=on["commit_to_final_ms"]))
        flag = "  <-- CHANGED" if off["text"] != on["text"] else ""
        print(f"  {row['id']:5s} {row['shape']:6s} {w_off:8.3f} {w_on:8.3f}  "
              f"{on['text'][:58]!r}{flag}")
    (IDX / f"B4-rows-boost{boost:g}.json").write_text(json.dumps(out, indent=2) + "\n")
    for shape in ("names", "homo", "cut"):
        g = [r for r in out if r["shape"] == shape]
        if g:
            print(f"\n  {shape:6s} n={len(g)}  mean WER off "
                  f"{statistics.mean(r['wer_off'] for r in g):.3f}  "
                  f"on {statistics.mean(r['wer_on'] for r in g):.3f}  "
                  f"changed {sum(r['off'] != r['on'] for r in g)}/{len(g)}")
    print(f"\n  commit->final ms: off {statistics.mean(r['ms_off'] for r in out):.1f}  "
          f"on {statistics.mean(r['ms_on'] for r in out):.1f}")

asyncio.run(main())
