#!/usr/bin/env python3
"""Task 103 stage 1(b): the constructed cut-off stimulus.

Ryan's second Part A sample: "Did you find Waldo?" heard as "Did you find Wad?
Oh" -- a proper name split across an end-of-utterance boundary. gx10-1 found
the commit fires at 511.96-511.98 ms on every turn, so BRAIN_VOICE_MIN_SILENCE_S
= 0.5 endpoints on SILENCE, not content: half a second of pause inside a name
draws a boundary through it.

This builds that stimulus deliberately, so the lever can be measured against
ground truth instead of waiting for him to say another name with a pause in it.

NOT Ryan's voice: the same TTS ref_voice path task 82 used.

THE SPLICE POINT IS AN ASSUMPTION AND IS REPORTED AS ONE. The pause has to go
inside the name, and TTS will not put one there. The final voiced region is
located by energy, and the cut is taken at its interior energy MINIMUM -- the
likeliest syllable boundary. The chosen sample, the region's bounds and the
energy trace are all written to the index so a reader can reject the choice.
A midpoint cut is computed alongside it for comparison.
"""
import hashlib, json, pathlib, sys

import numpy as np

sys.path.insert(0, "/home/ryan/repos/Hexapod/bench/82/gx10-2")
import b1_build_utterances as b82

OUT = pathlib.Path.home() / "bench-archive/103"
IDX = pathlib.Path("/home/ryan/repos/Hexapod/bench/103/gx10-2")
SR = 16000
SENTENCE = "Did you find Waldo?"
PAUSES_S = (0.3, 0.4, 0.5, 0.6, 0.7, 0.8)


def frames_db(x, n):
    out = []
    for i in range(0, len(x) - n + 1, n):
        rms = float(np.sqrt(np.mean(x[i:i + n] ** 2)) + 1e-12)
        out.append((i, 20.0 * np.log10(rms)))
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    raw = b82.render(SENTENCE)
    x24 = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    x = b82.resample_24k_to_16k(x24)

    # LEAD TRIM, AND THE CONFOUND IT REMOVES. The render carries 690 ms of
    # leading silence. The commit rule counts silence, so at min-silence 0.5
    # a commit fired BEFORE speech began (an empty utterance, filtered) while
    # at 0.7 and 0.9 none did -- the arms then differed by an event that has
    # nothing to do with the pause inside the name, and the 0.7 arms lost
    # their first word. Trimmed to a fixed 100 ms so the only silence long
    # enough to endpoint is the one this script puts there on purpose.
    lead = next((i for i, d in frames_db(x, int(SR * 0.010)) if d > -45.0), 0)
    x = x[max(0, lead - int(SR * 0.100)):]

    n = int(SR * 0.010)
    tr = frames_db(x, n)

    # THE FINAL WORD IS THE LAST CONTIGUOUS VOICED RUN, and the first version
    # of this got it wrong in a way worth recording: a backward walk with a
    # 120 ms gap tolerance MERGED the last two runs across a 70 ms inter-word
    # gap, so the "interior energy minimum" it found was that gap at -58 dB --
    # a cut BETWEEN words, which is not the shape being reproduced. Runs are
    # taken explicitly instead, and the cut is searched strictly inside the
    # last one.
    runs, cur = [], None
    for s_i, db in tr:
        if db > -45.0:
            cur = [s_i, s_i] if cur is None else [cur[0], s_i]
        elif cur:
            runs.append((cur[0], cur[1] + n)); cur = None
    if cur:
        runs.append((cur[0], cur[1] + n))
    if not runs:
        raise SystemExit("no voiced runs")
    region = runs[-1]

    # Strictly interior: 60 ms clear of each edge, so the cut cannot land on
    # the word's own onset or release.
    pad = int(SR * 0.060)
    inner = [(i, d) for i, d in tr if region[0] + pad < i < region[1] - pad]
    if not inner:
        raise SystemExit("final word too short to split")
    cut_energy = min(inner, key=lambda p: p[1])
    cut_mid = (region[0] + region[1]) // 2

    rows = []
    for pause in PAUSES_S:
        for label, cut in (("energy", cut_energy[0]), ("mid", cut_mid)):
            gap = np.zeros(int(SR * pause), dtype=np.float32)
            y = np.concatenate([x[:cut], gap, x[cut:]])
            pcm = np.clip(y * 32768.0, -32768, 32767).astype("<i2")
            uid = f"split-{label}-{int(pause*1000):03d}ms"
            path = OUT / f"{uid}.wav"
            b82.write_wav(path, pcm, SR)
            rows.append(dict(id=uid, kind="cutoff", cut_style=label,
                             pause_s=pause, cut_sample=int(cut),
                             text=SENTENCE, file=str(path), sr=SR,
                             duration_s=round(len(pcm) / SR, 3),
                             sha256=hashlib.sha256(pcm.tobytes()).hexdigest()[:16]))
    meta = dict(
        sentence=SENTENCE,
        final_word_region_samples=[int(region[0]), int(region[1])],
        final_word_region_s=[round(region[0] / SR, 3), round(region[1] / SR, 3)],
        voiced_runs_s=[[round(a / SR, 3), round(b / SR, 3)] for a, b in runs],
        cut_energy_sample=int(cut_energy[0]), cut_energy_db=round(cut_energy[1], 2),
        cut_mid_sample=int(cut_mid),
        note=("the cut is an ASSUMPTION about where the syllable boundary is; "
              "both the energy-minimum and the midpoint cut are built so the "
              "result can be checked against the choice"),
        energy_trace_db=[[int(i), round(d, 2)] for i, d in tr],
    )
    (IDX / "B3-split-index.json").write_text(json.dumps(
        {"meta": meta, "clips": rows}, indent=2) + "\n")
    print(f"  final word region {meta['final_word_region_s']} s")
    print(f"  energy-min cut at sample {cut_energy[0]} "
          f"({cut_energy[0]/SR:.3f} s, {cut_energy[1]:.1f} dB)")
    print(f"  midpoint cut at   sample {cut_mid} ({cut_mid/SR:.3f} s)")
    print(f"  {len(rows)} clips -> {OUT}")


if __name__ == "__main__":
    main()
