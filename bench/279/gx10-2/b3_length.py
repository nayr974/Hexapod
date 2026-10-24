"""Task 279 step 2b: does Granite's latency scale with the TRANSCRIPT, and
what does that cost at Ryan's real turn lengths?

**WHY THIS FILE EXISTS.** The ten results-103 clips are 32 to 51 characters
of transcript. Over that range Granite's latency correlates with OUTPUT
CHARACTERS at r=+0.83 and with AUDIO DURATION at only +0.54, while the live
parakeet is the other way round (+0.30 / +0.86) -- the signature of an
autoregressive decoder against a non-autoregressive one. If that holds, the
250 ms deadline is not a fixed verdict on Granite but a function of how much
the person said, and results 103 stage 1(a) measured how much Ryan says:
p50 32 chars, p95 187, p99 575, max 789.

Fitting a line through 32-51 chars and reading it at 789 is a 15x
extrapolation, and this night has already cost us one claim built on a
mechanism nobody ran. So the audio is lengthened instead and the thing is
MEASURED. Clips are concatenated end to end -- real speech, this box's own
reference set, no synthesis -- to reach transcripts at and beyond Ryan's p99.

**THE CONCATENATION IS NOT A CLEAN UTTERANCE AND IS NOT CLAIMED TO BE.** Six
sentences spoken back to back by one voice is not what a turn sounds like,
and WER is NOT scored here; the reference text would need its own alignment
work to mean anything. This file measures one thing only: how the two
engines' latency moves as the transcript gets longer. Accuracy is step 3's
and is scored on the unmodified clips.

**THE 60 s CAP IS PRODUCTION'S.** `second_pass.MAX_BUFFER_S` is 60.0 and the
gateway drops the OLDEST audio past it, so an utterance longer than that is
not something the second pass ever sees whole. The ladder stops there.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import b1_latency as b1  # noqa: E402

#: Results 103 stage 1(a), Ryan's own turn-length distribution, n=3,104, and
#: the parakeet cost measured there. The char counts are what the ladder is
#: aimed at; the ms are the incumbent's published numbers at those lengths.
RYAN_CHARS = {"p50": (32, 17), "p95": (187, 37), "p99": (575, 97),
              "max": (789, 116)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default=str(b1.REPO / "bench/103/gx10-2/B4-index.json"))
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    key = b1.secrets_read.yaml_api_key()
    if not key:
        print("no api key from the yaml parser; refusing to run", file=sys.stderr)
        return 2
    clips = json.loads(pathlib.Path(a.index).read_text())
    pcm = {c["id"]: b1.pcm_of(c["file"]) for c in clips}
    order = [c["id"] for c in clips]

    #: Rungs by CLIP COUNT, cycling the set. 1, 2, 4, 7, 10, 14 clips is
    #: roughly 43, 86, 172, 300, 430, 600 characters -- straddling Ryan's
    #: p50, p95 and p99 rather than stopping short of them.
    ladder = [1, 2, 4, 7, 10, 14]
    maxs = b1.second_pass.MAX_BUFFER_S

    records = []
    for n_clips in ladder:
        ids = [order[i % len(order)] for i in range(n_clips)]
        audio = b"".join(pcm[i] for i in ids)
        secs = len(audio) / 2 / 16000
        if secs > maxs:
            print(f"  rung {n_clips} clips = {secs:.1f}s exceeds production's "
                  f"MAX_BUFFER_S={maxs}; not sent", file=sys.stderr)
            continue
        for rep in range(a.repeats):
            for name in ("granite", "parakeet"):
                url, model = b1.ENGINES[name]
                ms, st, text, err = b1.post(url, model, audio, key, a.timeout)
                records.append(dict(engine=name, n_clips=n_clips, rep=rep,
                                    audio_s=round(secs, 2),
                                    latency_ms=round(ms, 2), status=st,
                                    chars=len(text), words=len(text.split()),
                                    error=err, text=text))
        done = [r for r in records if r["n_clips"] == n_clips]
        for name in ("granite", "parakeet"):
            v = [r["latency_ms"] for r in done
                 if r["engine"] == name and r["status"] == 200]
            c = [r["chars"] for r in done
                 if r["engine"] == name and r["status"] == 200]
            if v:
                print(f"  {n_clips:2d} clips {secs:5.1f}s  {name:9s} "
                      f"median {statistics.median(v):8.1f} ms  "
                      f"{int(statistics.median(c)):4d} chars", file=sys.stderr)

    pathlib.Path(a.out).write_text(json.dumps(records, indent=1) + "\n")

    print(f"\nwrote {len(records)} records to {a.out}\n")
    print(f"{'engine':10s} {'clips':>5s} {'audio_s':>8s} {'chars':>6s} "
          f"{'median_ms':>10s} {'ms/char':>8s}   vs 250 ms")
    fits = {}
    for name in ("granite", "parakeet"):
        pts = []
        for n_clips in ladder:
            v = [r for r in records if r["engine"] == name
                 and r["n_clips"] == n_clips and r["status"] == 200]
            if not v:
                continue
            med = statistics.median(r["latency_ms"] for r in v)
            ch = int(statistics.median(r["chars"] for r in v))
            pts.append((ch, med, v[0]["audio_s"], n_clips))
            print(f"{name:10s} {n_clips:5d} {v[0]['audio_s']:8.1f} {ch:6d} "
                  f"{med:10.1f} {med / max(ch, 1):8.2f}   "
                  f"{'OVER' if med > 250 else 'under'}")
        #: Least squares on the MEASURED rungs, reported with its range so a
        #: reader can see where it stops being a fit and starts being a
        #: guess.
        if len(pts) >= 2:
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            mx, my = statistics.mean(xs), statistics.mean(ys)
            denom = sum((x - mx) ** 2 for x in xs)
            slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / denom
            fits[name] = (slope, my - slope * mx, min(xs), max(xs))

    print("\nlatency = a + b*chars, fitted on the rungs above:")
    for name, (b, aa, lo, hi) in fits.items():
        print(f"  {name:9s} {aa:8.1f} ms + {b:6.3f} ms/char   "
              f"(fitted over {lo}-{hi} chars)")
    print("\nat Ryan's own turn lengths (results 103 stage 1(a), n=3,104):")
    print(f"  {'':6s} {'chars':>6s} {'granite':>12s} {'parakeet meas.':>15s} "
          f"{'parakeet 103':>14s}")
    for label, (ch, par103) in RYAN_CHARS.items():
        row = f"  {label:6s} {ch:6d}"
        for name in ("granite", "parakeet"):
            if name in fits:
                b, aa, lo, hi = fits[name]
                est = aa + b * ch
                mark = "" if lo <= ch <= hi else "*"
                row += f" {est:11.0f}{mark}"
        row += f" {par103:13d} ms"
        print(row)
    print("  * outside the fitted range -- an extrapolation, not a measurement")
    return 0


if __name__ == "__main__":
    sys.exit(main())
