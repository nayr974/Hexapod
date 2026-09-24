#!/usr/bin/env python3
"""Task 87: run one arm against the stand-in STT and report the five measures.

  missing-last-word count      how many utterances' partials never reached the
                               final text -- results 82 B.2/B.5 found 4 of 12,
                               replicated, and this asks whether that is the
                               model or the live settings
  full_text_to_commit_ms       the ceiling on what a faster endpointer could buy
  commit_to_final_ms           the server's share
  WER                          against the known sentence
  ground-truth partial lag     on the constructed clip ONLY, each partial's
                               arrival against the KNOWN word end -- the only
                               honest lag on this box, since results 82's B.5
                               retraction showed the ASR's own word times run
                               +90 to +300 ms late on ends

Protocol copied from the brain's client, not invented (stt.py:13-21): connect,
session.update before the first frame, raw 20 ms LE PCM16 mono 16 kHz frames,
input_audio_buffer.commit, deltas accumulated because they are sub-word.
"""
import argparse, asyncio, json, pathlib, re, sys, time

import websockets

sys.path.insert(0, "/home/ryan/repos/Hexapod/bench/82/gx10-2")
from secrets_read import env_value, yaml_api_key

B82 = pathlib.Path("/home/ryan/repos/Hexapod/bench/82/gx10-2")
IDX = pathlib.Path("/home/ryan/repos/Hexapod/bench/87/gx10-2")
SR, FRAME_B = 16000, 640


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


def pcm_of(path):
    b = pathlib.Path(path).read_bytes()
    return b[b.find(b"data") + 8:]


async def one(url, path, ref_text, gt_words=None):
    pcm = pcm_of(path)
    key = env_value("BRAIN_VOICE_STT_KEY") or env_value("STT_API_KEY") or yaml_api_key()
    partials, final = [], {}
    async with websockets.connect(
            url, max_size=None, ping_interval=None,
            additional_headers={"Authorization": "Bearer " + key} if key else None) as ws:
        # Every recv is bounded. The first run of this arm blocked forever on
        # session.updated against a server with no diarizer; a hang that looks
        # like a slow arm is worse than an error.
        await asyncio.wait_for(ws.recv(), 15)
        await ws.send(json.dumps({"type": "session.update", "session": {
            "sample_rate": SR, "automatic_punctuation": True,
            "speaker_diarization": True}}))
        m = json.loads(await asyncio.wait_for(ws.recv(), 15))
        if m.get("type") == "error":
            return {"error": f"session.update refused: {str(m.get('error'))[:160]}"}
        acc, done = {"t": ""}, asyncio.Event()

        async def reader():
            try:
                async for raw in ws:
                    if isinstance(raw, (bytes, bytearray)):
                        continue
                    m = json.loads(raw); k = m.get("type", "")
                    if k.endswith("transcription.delta"):
                        b4 = acc["t"]; acc["t"] += str(m.get("delta") or "")
                        if acc["t"] != b4:
                            partials.append((time.monotonic(), acc["t"]))
                    elif k.endswith("transcription.completed"):
                        final.update(t=time.monotonic(),
                                     text=str(m.get("transcript") or acc["t"]))
                        done.set(); return
            except Exception as e:
                final["error"] = f"{type(e).__name__}: {e}"; done.set()

        rt = asyncio.create_task(reader())
        t0 = time.monotonic()
        for off in range(0, len(pcm), FRAME_B):
            await ws.send(pcm[off:off + FRAME_B])
            nxt = t0 + (off + FRAME_B) / (SR * 2)
            s = nxt - time.monotonic()
            if s > 0:
                await asyncio.sleep(s)
        await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
        t_commit = time.monotonic()
        try:
            await asyncio.wait_for(done.wait(), 40)
        except asyncio.TimeoutError:
            final["error"] = "no final in 40 s"
        rt.cancel()

    if "error" in final:
        return {"error": final["error"]}
    text = final["text"]
    t_full = next((t for t, p in partials if toks(p) == toks(text)), None)
    row = {"n_partials": len(partials),
           "reached_full_text": t_full is not None,
           "commit_to_final_ms": round((final["t"] - t_commit) * 1000, 1),
           "full_text_to_commit_ms": round((t_commit - t_full) * 1000, 1) if t_full else None,
           "wer": round(wer(ref_text, text), 4), "hyp": text,
           "last_partial": partials[-1][1] if partials else ""}
    if gt_words:
        # THE ONLY HONEST LAG: known word ends, not the ASR's own.
        lags = []
        for t, p in partials:
            n = 0
            pt = toks(p)
            for i, w in enumerate(gt_words):
                wt = toks(w["word"])
                if i < len(pt) and wt and pt[i] == wt[0]:
                    n = i + 1
                else:
                    break
            if n:
                lags.append(round(((t - t0) - gt_words[n - 1]["end_s"]) * 1000, 1))
        row["gt_partial_lag_ms"] = lags
    return row


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="ws://127.0.0.1:18802/v1/realtime")
    ap.add_argument("--arm", required=True, help="label, e.g. rc1-control")
    ap.add_argument("--gap", type=float, default=8.0)
    a = ap.parse_args()
    utts = json.loads((B82 / "B1-index.json").read_text())
    gt = json.loads((IDX / "gt-index.json").read_text())
    print(f"  T={time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}  arm={a.arm}  {a.url}")
    rows = []
    for i, u in enumerate(utts, 1):
        r = await one(a.url, u["file"], u["text"])
        r.update(id=u["id"], words=u["words"])
        rows.append(r)
        if "error" in r:
            print(f"  {u['id']}  ERROR {r['error']}")
        else:
            print(f"  {u['id']}  full_text={str(r['reached_full_text']):5}  "
                  f"c2f {r['commit_to_final_ms']:6.1f}  "
                  f"ft2c {str(r['full_text_to_commit_ms']):>7}  WER {r['wer']:.3f}")
        await asyncio.sleep(a.gap)
    g = await one(a.url, gt["file"], gt["text"], gt_words=gt["words"])
    g["id"] = "ground-truth"
    rows.append(g)
    print(f"  ground-truth: lags vs KNOWN word ends = {g.get('gt_partial_lag_ms')}")
    ok = [r for r in rows if "error" not in r and r["id"] != "ground-truth"]
    missing = [r for r in ok if not r["reached_full_text"]]
    print(f"\n  arm {a.arm}: missing-last-word {len(missing)}/{len(ok)}"
          f"  ({', '.join(r['id'] for r in missing) or 'none'})")
    (IDX / f"arm-{a.arm}.json").write_text(json.dumps(
        {"arm": a.arm, "url": a.url, "rows": rows}, indent=2) + "\n")
    print(f"  wrote {IDX/f'arm-{a.arm}.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
