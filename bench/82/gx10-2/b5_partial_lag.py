#!/usr/bin/env python3
"""Task 82 B.5: the partial lag, measured instead of quoted.

gx10-1's Part A found the ~136 ms "partials lag the audio they cover"
(stt.py:43-44) has the same stale provenance as the 15 ms commit->final that
B.2 refuted, and the store holds no per-partial series. So the ceiling argument
rested on an unmeasured number. This measures it.

THE ALIGNMENT IS REAL, NOT A PROXY. The `...transcription.completed` event
carries per-word `start`/`end` in seconds with diarization already on -- probed
on the live service before writing this, no session change needed:

    {"confidence": 1, "end": 0.72, "speaker": 1, "start": 0.64, "word": "Tell"}

Audio is streamed in real time, so those word times share an origin with the
wall clock: t0 is the first frame sent. For each partial, its lag is

    (arrival - t0)  -  end_time_of_the_last_COMPLETE_word_it_contains

Partials are incremental and sub-word (stt.py:25-27), so a partial often ends
mid-word ('...the door' of 'doorway'). Those are matched to the last whole word
they contain; a partial not yet containing one whole word is skipped and
counted, never charged a lag against a word it does not hold.
"""
import asyncio, json, pathlib, re, subprocess, sys, time

import websockets

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from secrets_read import env_value, yaml_api_key

URL = "ws://192.168.200.2:18801/v1/realtime"
IDX = pathlib.Path("/home/ryan/repos/Hexapod/bench/82/gx10-2")
SR, FRAME_B, GAP_S = 16000, 640, 20.0


def toks(s):
    return [w for w in re.sub(r"[^a-z0-9' ]", " ", s.lower()).split() if w]


def complete_words(partial_text, words):
    """How many of `words` this partial fully contains, as a prefix.

    Exact equality per position, so a trailing fragment does not count: with
    words [... 'at', 'the', 'doorway'] a partial ending '...at the door' gives
    2, not 3, because 'door' != 'doorway'. That is the point -- the partial
    does not yet cover that word's audio.
    """
    pt, n = toks(partial_text), 0
    for i, w in enumerate(words):
        wt = toks(str(w.get("word", "")))
        if i < len(pt) and wt and pt[i] == wt[0]:
            n = i + 1
        else:
            break
    return n


async def one(utt):
    pcm = pathlib.Path(utt["file"]).read_bytes()
    pcm = pcm[pcm.find(b"data") + 8:]
    key = env_value("BRAIN_VOICE_STT_KEY") or env_value("STT_API_KEY") or yaml_api_key()
    partials, final = [], {}
    async with websockets.connect(URL, max_size=None, ping_interval=None,
                                  additional_headers={"Authorization": "Bearer " + key} if key else None) as ws:
        await ws.recv()
        await ws.send(json.dumps({"type": "session.update", "session": {
            "sample_rate": SR, "automatic_punctuation": True,
            "speaker_diarization": True}}))
        await ws.recv()
        acc = {"t": ""}
        done = asyncio.Event()

        async def reader():
            try:
                async for raw in ws:
                    if isinstance(raw, (bytes, bytearray)):
                        continue
                    m = json.loads(raw)
                    k = m.get("type", "")
                    if k.endswith("transcription.delta"):
                        before = acc["t"]
                        acc["t"] += str(m.get("delta") or "")
                        if acc["t"] != before:
                            partials.append((time.monotonic(), acc["t"]))
                    elif k.endswith("transcription.completed"):
                        final.update(t=time.monotonic(), text=str(m.get("transcript") or acc["t"]),
                                     words=m.get("words") or [])
                        done.set()
                        return
            except Exception as exc:
                final["error"] = f"{type(exc).__name__}: {exc}"
                done.set()

        rt = asyncio.create_task(reader())
        t0 = time.monotonic()
        for off in range(0, len(pcm), FRAME_B):
            await ws.send(pcm[off:off + FRAME_B])
            nxt = t0 + (off + FRAME_B) / (SR * 2)
            s = nxt - time.monotonic()
            if s > 0:
                await asyncio.sleep(s)
        t_last = time.monotonic()
        await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
        t_commit = time.monotonic()
        try:
            await asyncio.wait_for(done.wait(), 30)
        except asyncio.TimeoutError:
            final["error"] = "no final in 30 s"
        rt.cancel()

    if "error" in final:
        return dict(id=utt["id"], error=final["error"])

    words = final["words"]
    lags, no_word_yet = [], 0
    for t, text in partials:
        n = complete_words(text, words)
        if n == 0:
            no_word_yet += 1
            continue
        lags.append(round(((t - t0) - float(words[n - 1]["end"])) * 1000, 1))

    t_full = next((t for t, p in partials if toks(p) == toks(final["text"])), None)
    return dict(
        id=utt["id"], words_n=len(words), n_partials=len(partials),
        partials_before_first_word=no_word_yet,
        partial_lag_ms=lags,
        commit_to_final_ms=round((final["t"] - t_commit) * 1000, 1),
        last_frame_to_commit_ms=round((t_commit - t_last) * 1000, 1),
        full_text_to_commit_ms=round((t_commit - t_full) * 1000, 1) if t_full else None,
        last_word_end_s=float(words[-1]["end"]) if words else None,
        hyp=final["text"])


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(p * len(v)))] if v else None


async def main():
    rows = json.loads((IDX / "B1-index.json").read_text())
    print("  T=" + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + "  B.5 START (one pass, 12, 20 s apart)")
    out = []
    for i, u in enumerate(rows, 1):
        r = await one(u)
        out.append(r)
        if "error" in r:
            print(f"  {r['id']}  ERROR {r['error']}")
        else:
            L = r["partial_lag_ms"]
            print(f"  {r['id']}  partials {r['n_partials']:3d} (lagged {len(L):3d}, "
                  f"pre-word {r['partials_before_first_word']:2d})  "
                  f"lag p50 {pct(L,0.5)}  max {max(L) if L else None}  "
                  f"c2f {r['commit_to_final_ms']}")
        if i < len(rows):
            await asyncio.sleep(GAP_S)
    (IDX / "B5-rows.json").write_text(json.dumps(out, indent=2) + "\n")
    ok = [r for r in out if "error" not in r]
    allL = [x for r in ok for x in r["partial_lag_ms"]]
    print(f"\n  n={len(ok)}/12 utterances, {len(allL)} lagged partials")
    print(f"    partial_lag_ms      p50 {pct(allL,0.5)}  p90 {pct(allL,0.9)}  max {max(allL)}  min {min(allL)}")
    ft = [r["full_text_to_commit_ms"] for r in ok if r["full_text_to_commit_ms"] is not None]
    print(f"    full_text_to_commit p50 {pct(ft,0.5)}  p90 {pct(ft,0.9)}  max {max(ft) if ft else None}"
          f"   ({len(ft)}/{len(ok)} reached full text before the final)")
    c = [r["commit_to_final_ms"] for r in ok]
    print(f"    commit_to_final_ms  p50 {pct(c,0.5)}  p90 {pct(c,0.9)}  max {max(c)}")
    print(f"  wrote {IDX/'B5-rows.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
