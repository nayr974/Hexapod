#!/usr/bin/env python3
"""Task 103 B.4/B.3: the invented utterance set, in Part A's shapes.

NOT Ryan's voice, and nothing of his leaves the store: these are TTS renders
through the same `ref_voice` speaker path task 82 used (see
bench/82/gx10-2/b1_build_utterances.py's header for why that is admissible).
Part A's flagged transcripts are Ryan's and had not arrived; the brief's
fallback is "the twelve plus new invented utterances in the flagged shapes",
which is this file.

Shapes, chosen so a lever that helps one and not another is VISIBLE:
  names   proper names and house words this robot actually uses
  homo    homophones, which a decoder boost should NOT fix
  cut     a sentence whose last word is the informative one
"""
import hashlib, json, pathlib, sys

import numpy as np

sys.path.insert(0, "/home/ryan/repos/Hexapod/bench/82/gx10-2")
import b1_build_utterances as b82

OUT = pathlib.Path.home() / "bench-archive/103"
IDX = pathlib.Path("/home/ryan/repos/Hexapod/bench/103/gx10-2")

SET = [
    ("n01", "names", "Sortformer tagged two speakers in that turn."),
    ("n02", "names", "Ask Nemotron to transcribe the last utterance again."),
    ("n03", "names", "The Parakeet model runs on the second box."),
    ("n04", "names", "Move the coxa joint before the femur and the tibia."),
    ("n05", "names", "Hexapod, stand up and hold the tripod gait."),
    ("n06", "names", "Send the gist to Tier B and wait for the reply."),
    ("h01", "homo",  "Write the right value to the log."),
    ("h02", "homo",  "They left their charger over there by the door."),
    ("c01", "cut",   "The battery level is currently seventeen."),
    ("c02", "cut",   "Turn around and walk towards the doorway."),
]

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    IDX.mkdir(parents=True, exist_ok=True)
    rows = []
    for uid, shape, text in SET:
        raw = b82.render(text)
        x24 = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        x16 = b82.resample_24k_to_16k(x24)
        eos = b82.end_of_speech_sample(x16, 16000)
        pcm = np.clip(x16 * 32768.0, -32768, 32767).astype("<i2")
        path = OUT / f"{uid}.wav"
        b82.write_wav(path, pcm, 16000)
        rows.append(dict(id=uid, shape=shape, file=str(path), text=text,
                         words=len(text.split()), sr=16000,
                         samples=int(len(pcm)),
                         duration_s=round(len(pcm) / 16000, 3),
                         eos_s=round(eos / 16000, 3),
                         trailing_silence_s=round((len(pcm) - eos) / 16000, 3),
                         sha256=hashlib.sha256(pcm.tobytes()).hexdigest()[:16]))
        print(f"  {uid} {shape:6s} {rows[-1]['duration_s']:5.2f} s  "
              f"eos {rows[-1]['eos_s']:5.2f} s  {text[:48]}")
    (IDX / "B4-index.json").write_text(json.dumps(rows, indent=2) + "\n")
    print(f"\n  {len(rows)} utterances -> {OUT}, index -> B4-index.json")


if __name__ == "__main__":
    main()
