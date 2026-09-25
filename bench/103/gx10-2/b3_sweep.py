#!/usr/bin/env python3
"""Task 103 stage 1(b): does the name split, and at what pause?

THE MIN-SILENCE ARM IS A SIMULATION AND IS LABELLED ONE.
`BRAIN_VOICE_MIN_SILENCE_S` is the BRAIN's endpointer, not a setting on the STT
server, so there is nothing to set on the stand-in. This reproduces the rule
client-side: stream 20 ms frames, and when a run of silence reaches the
threshold, send `input_audio_buffer.commit` and start a new utterance with what
follows. gx10-1's evidence that the real endpointer works this way is that the
commit fires at 511.96-511.98 ms on every sampled turn -- on SILENCE, not
content.

`right context` IS the unit's, and is set by restarting the stand-in.

Output per arm: how many utterances the audio was cut into, and their texts, so
"where the setting splits the name" is read off the transcripts rather than
inferred.
"""
import asyncio, json, pathlib, sys, time, wave

import numpy as np
import websockets

sys.path.insert(0, "/home/ryan/repos/Hexapod/bench/82/gx10-2")
from secrets_read import env_value, yaml_api_key

URL = "ws://127.0.0.1:18802/v1/realtime"
SR, FRAME_B = 16000, 640
IDX = pathlib.Path("/home/ryan/repos/Hexapod/bench/103/gx10-2")
SILENCE_DB = -45.0


def silent_frames(pcm):
    """Per 20 ms frame: True when it is below the silence floor."""
    x = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
    n = FRAME_B // 2
    out = []
    for i in range(0, len(x) - n + 1, n):
        rms = float(np.sqrt(np.mean(x[i:i + n] ** 2)) + 1e-12)
        out.append(20.0 * np.log10(rms) <= SILENCE_DB)
    return out


async def run_arm(path, min_silence_s):
    key = env_value("BRAIN_VOICE_STT_KEY") or env_value("STT_API_KEY") or yaml_api_key()
    with wave.open(path, "rb") as w:
        pcm = w.readframes(w.getnframes())
    quiet = silent_frames(pcm)
    need = max(1, int(round(min_silence_s / 0.020)))
    texts, run = [], 0

    async def collect(ws):
        acc = ""
        try:
            while True:
                raw = await asyncio.wait_for(ws.recv(), 12)
                if isinstance(raw, (bytes, bytearray)):
                    continue
                m = json.loads(raw); t = m.get("type", "")
                if "delta" in t:
                    acc += m.get("delta", "") or ""
                if t.endswith("completed") or t.endswith(".done"):
                    return m.get("transcript") or m.get("text") or acc
        except asyncio.TimeoutError:
            return acc

    async with websockets.connect(URL, max_size=None, ping_interval=None,
                                  additional_headers={"Authorization": "Bearer " + key}) as ws:
        await asyncio.wait_for(ws.recv(), 15)
        await ws.send(json.dumps({"type": "session.update", "session": {
            "sample_rate": SR, "automatic_punctuation": True,
            "speaker_diarization": True}}))
        m = json.loads(await asyncio.wait_for(ws.recv(), 15))
        if m.get("type") == "error":
            return {"error": str(m.get("error"))[:120]}
        sent_any = False
        commits = []
        for k in range(0, len(pcm) // FRAME_B):
            await ws.send(pcm[k * FRAME_B:(k + 1) * FRAME_B])
            sent_any = True
            run = run + 1 if (k < len(quiet) and quiet[k]) else 0
            if run >= need:
                commits.append(round(k * 0.020, 3))
                await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
                texts.append(await collect(ws))
                run, sent_any = 0, False
        if sent_any:
            await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
            texts.append(await collect(ws))
    # EMPTIES ARE KEPT. Filtering them hid the event this whole sweep is
    # about: a commit fires inside the pause, the first piece carries the
    # name and the tail transcribes to nothing -- which reads as "no split"
    # if only non-empty utterances are counted, when in fact the audio was
    # cut and a piece was LOST. Ryan's own case is the variant where the tail
    # does transcribe ("Wad?" + "Oh").
    return {"utterances": texts, "commits_s": commits,
            "nonempty": [t for t in texts if (t or "").strip()]}


async def main():
    rc = sys.argv[1] if len(sys.argv) > 1 else "1"
    data = json.loads((IDX / "B3-split-index.json").read_text())
    clips = data["clips"]
    out = []
    print(f"  T={time.strftime('%H:%M:%SZ', time.gmtime())}  right_context={rc}")
    print(f"  {'clip':26s} {'minsil':>6s} {'commits(s)':>16s}  utterances")
    for ms in (0.5, 0.7, 0.9):
        for c in clips:
            r = await run_arm(c["file"], ms)
            if "error" in r:
                print(f"  {c['id']:26s} {ms:6.1f}  ERROR {r['error']}")
                continue
            u = r["utterances"]
            ne = r["nonempty"]
            cut = len(r["commits_s"]) > 0            # the audio was cut at all
            split = len(ne) > 1                      # two pieces both spoke
            lost = cut and len(ne) < len(u)          # a piece transcribed empty
            out.append(dict(clip=c["id"], cut_style=c["cut_style"],
                            pause_s=c["pause_s"], min_silence_s=ms,
                            right_context=rc, n_utterances=len(u),
                            utterances=u, commits_s=r["commits_s"],
                            cut=cut, split=split, lost_piece=lost))
            mark = ("  <-- SPLIT" if split else
                    ("  <-- CUT, tail lost" if lost else
                     ("  <-- cut" if cut else "")))
            print(f"  {c['id']:26s} {ms:6.1f} {str(r['commits_s']):>16s}  {u}{mark}")
    (IDX / f"B3-sweep-rc{rc}.json").write_text(json.dumps(out, indent=2) + "\n")
    print(f"\n  cut by the commit rule : {sum(r['cut'] for r in out)}/{len(out)}")
    print(f"  both pieces spoke      : {sum(r['split'] for r in out)}/{len(out)}")
    print(f"  cut with a piece LOST  : {sum(r['lost_piece'] for r in out)}/{len(out)}")

asyncio.run(main())
