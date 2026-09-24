#!/usr/bin/env python3
"""Task 82 B.2/B.3: the STT SERVER's share of end-of-speech latency.

WHAT THIS MEASURES, AND WHAT IT DOES NOT. The final comes back in reply to
`input_audio_buffer.commit` and ONLY in reply to it (stt.py:18-21, :594-599);
`asr.endpointing.enable` is false in the unit and stays false (stt.py:38-42,
task 04 Part E: the 800 ms token-silence rule fires 1.2-5.9 s BEFORE end of
speech and doubles WER); nothing emits an EOU hint, and the brain's own
TurnEndpointer decides and stamps `commit` (session.py:3610-3623).

So end-of-speech to final on a live turn = (the brain's decision to commit) +
(the server's reply). This bench commits immediately after the last audio
frame, so it measures ONLY the second term. It is NOT the transcription's
share of the turn; that is `eos_to_commit_ms` + `eos_to_final_ms` in the
brain's ledger (marks.py:95-108), which lives wherever the brain runs and is
gx10-1's read.

Protocol copied from the brain's client, not invented:
  connect -> session.created
  {"type":"session.update","session":{sample_rate, automatic_punctuation,
     speaker_diarization}}  -> session.updated     (before the first frame)
  raw binary frames, LE PCM16 mono 16 kHz, 20 ms each
  {"type":"input_audio_buffer.commit"} -> ...transcription.completed
Deltas are incremental and sub-word (stt.py:25-27), so the partial text is
ACCUMULATED here exactly as the adapter does, and a partial is counted only
when the accumulation actually grew.

Reported per utterance:
  commit_to_final_ms      the server's share
  partial_lag_ms          each partial's wall time minus the audio it covers
  full_text_to_commit_ms  how long before commit the text was already complete
                          -- the CEILING on what a faster endpointer could buy
  wer                     against the known sentence
"""
import asyncio, json, pathlib, re, subprocess, sys, time

import websockets

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from secrets_read import env_value, yaml_api_key

URL = "ws://192.168.200.2:18801/v1/realtime"
IDX = pathlib.Path("/home/ryan/repos/Hexapod/bench/82/gx10-2")
SR, FRAME_MS = 16000, 20
FRAME_B = SR * 2 * FRAME_MS // 1000          # 640 B
GAP_S = 20.0


def norm(s):
    return [w for w in re.sub(r"[^a-z0-9' ]", " ", s.lower()).split() if w]


def wer(ref, hyp):
    r, h = norm(ref), norm(hyp)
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


def wav_pcm(path):
    b = pathlib.Path(path).read_bytes()
    i = b.find(b"data")
    return b[i + 8:]


def gpu_row():
    try:
        out = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory",
                              "--format=csv,noheader"], capture_output=True, text=True, timeout=10).stdout
        return [l.strip() for l in out.splitlines() if l.strip()]
    except Exception:
        return []


async def one(utt):
    pcm = wav_pcm(utt["file"])
    eos_byte = utt["eos_sample"] * 2
    key = env_value("BRAIN_VOICE_STT_KEY") or env_value("STT_API_KEY") or yaml_api_key()
    headers = {"Authorization": "Bearer " + key} if key else None  # never logged

    partials, ev = [], {}
    async with websockets.connect(URL, max_size=None, additional_headers=headers,
                                  ping_interval=None) as ws:
        created = json.loads(await asyncio.wait_for(ws.recv(), 10))
        ev["session_created"] = created.get("type")
        await ws.send(json.dumps({"type": "session.update", "session": {
            "sample_rate": SR, "automatic_punctuation": True,
            "speaker_diarization": True}}))
        while True:
            m = json.loads(await asyncio.wait_for(ws.recv(), 10))
            if m.get("type") in ("session.updated", "error"):
                ev["session_updated"] = m.get("type")
                if m.get("type") == "error":
                    return dict(id=utt["id"], error=str(m.get("error"))[:200])
                break

        acc = {"t": ""}
        done = asyncio.Event()
        final = {}

        async def reader():
            try:
                async for raw in ws:
                    if isinstance(raw, (bytes, bytearray)):
                        continue
                    m = json.loads(raw)
                    k = m.get("type")
                    if k == "conversation.item.input_audio_transcription.delta":
                        before = acc["t"]
                        acc["t"] += str(m.get("delta") or "")
                        if acc["t"] != before:
                            partials.append((time.monotonic(), acc["t"]))
                    elif k == "conversation.item.input_audio_transcription.completed":
                        final["t"] = time.monotonic()
                        final["text"] = str(m.get("transcript") or acc["t"])
                        done.set()
                        return
                    elif k == "error":
                        final["error"] = str(m.get("error"))[:200]
                        done.set()
                        return
            except Exception as exc:
                final["error"] = f"{type(exc).__name__}: {exc}"
                done.set()

        rt = asyncio.create_task(reader())
        t0 = time.monotonic()
        t_eos = None
        for off in range(0, len(pcm), FRAME_B):
            await ws.send(pcm[off:off + FRAME_B])
            if t_eos is None and off + FRAME_B >= eos_byte:
                t_eos = time.monotonic()
            nxt = t0 + (off + FRAME_B) / (SR * 2)
            slp = nxt - time.monotonic()
            if slp > 0:
                await asyncio.sleep(slp)
        t_last = time.monotonic()
        await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
        t_commit = time.monotonic()
        try:
            await asyncio.wait_for(done.wait(), 30)
        except asyncio.TimeoutError:
            final["error"] = "no final within 30 s"
        rt.cancel()

    if "error" in final:
        return dict(id=utt["id"], error=final["error"])

    text = final["text"]
    # the first partial whose accumulation already matched the final text
    t_full = next((t for t, p in partials if norm(p) == norm(text)), None)
    return dict(
        id=utt["id"], words=utt["words"], duration_s=utt["duration_s"],
        eos_s=utt["eos_s"], n_partials=len(partials),
        commit_to_final_ms=round((final["t"] - t_commit) * 1000, 1),
        eos_to_final_ms=round((final["t"] - t_eos) * 1000, 1),
        last_frame_to_commit_ms=round((t_commit - t_last) * 1000, 1),
        # PARTIAL LAG, defined honestly. The server sends no word timestamps on
        # a delta, so "the audio a partial covers" is not directly knowable and
        # a per-partial lag would be invented. What IS measurable is the lag of
        # the LAST word: end-of-speech to the partial that first carries the
        # complete text. That is the partial lag that matters for a turn, since
        # it is the one the endpointer could act on.
        eos_to_full_text_ms=round((t_full - t_eos) * 1000, 1) if t_full else None,
        eos_to_last_partial_ms=round((partials[-1][0] - t_eos) * 1000, 1) if partials else None,
        full_text_to_commit_ms=round((t_commit - t_full) * 1000, 1) if t_full else None,
        wer=round(wer(utt["text"], text), 4),
        # Retained because the first run left four utterances whose partials
        # never reached the final text, and without the partial there was no
        # way to say WHICH words arrived only with `completed`.
        last_partial=(partials[-1][1] if partials else ""),
        ref=utt["text"], hyp=text)


async def main():
    rows = json.loads((IDX / "B1-index.json").read_text())
    print("  T=" + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + "  B.2 START  (one pass, 12 utterances, 20 s apart)")
    print("  gpu before: " + "; ".join(gpu_row()))
    out = []
    for i, u in enumerate(rows, 1):
        r = await one(u)
        r["gpu"] = gpu_row()
        out.append(r)
        if "error" in r:
            print(f"  {r['id']}  ERROR {r['error']}")
        else:
            print(f"  {r['id']}  {r['words']:2d}w  commit->final {r['commit_to_final_ms']:7.1f} ms"
                  f"  eos->final {r['eos_to_final_ms']:7.1f} ms"
                  f"  full_text->commit {str(r['full_text_to_commit_ms']):>8} ms"
                  f"  partials {r['n_partials']:3d}  WER {r['wer']:.3f}")
        if i < len(rows):
            await asyncio.sleep(GAP_S)
    (IDX / "B2-rows.json").write_text(json.dumps(out, indent=2) + "\n")
    ok = [r for r in out if "error" not in r]
    if ok:
        def pct(key, p):
            v = sorted(r[key] for r in ok if r.get(key) is not None)
            return v[min(len(v) - 1, int(p * len(v)))] if v else None
        print(f"\n  n={len(ok)}/12")
        for k in ("commit_to_final_ms", "eos_to_final_ms", "eos_to_full_text_ms",
                  "eos_to_last_partial_ms", "full_text_to_commit_ms"):
            print(f"    {k:24} p50 {pct(k,0.5)}  p90 {pct(k,0.9)}  max {pct(k,0.999)}")
        w = sorted(r["wer"] for r in ok)
        print(f"    {'wer':24} p50 {w[len(w)//2]:.4f}  max {w[-1]:.4f}  "
              f"mean {sum(w)/len(w):.4f}")
    print(f"  wrote {IDX/'B2-rows.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
