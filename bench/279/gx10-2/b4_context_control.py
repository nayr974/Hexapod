"""Task 279 step 2c: is Granite's house-word regression caused by LONGER
AUDIO or by MORE SPEECH after the word?

**WHY A CONTROL AT ALL.** Step 3 scored the ten clips in isolation and found
Granite's one clear win over the incumbent on `n01`: `sortformer` exactly
right where the live parakeet returns `Sort Former`. Step 2b then
concatenated clips to measure length scaling and, incidentally, showed that
at two clips and beyond Granite returns `sort form or` -- worse than the
incumbent -- while parakeet IMPROVES with context, reaching `Sortformer`
exactly right at ten clips. The whole accuracy case for the stand-in rests
on a word it only gets right when the clip is alone.

Two explanations fit that observation and they lead to opposite
recommendations:

  (a) LENGTH. The decoder degrades as the audio gets longer, whatever is in
      it. Then the isolated-clip number is an artefact of a 3 s benchmark
      and does not describe a real turn.
  (b) THE SEAM. Six sentences butted together with no pause is not speech,
      and the model is coping badly with an input production never sends.
      Then step 2b's accuracy observation says nothing about real turns and
      must not be carried into the recommendation.

The arms separate them: `n01` alone, `n01` + silence to the same duration as
`n01 + n02`, and `n01 + n02`. If silence alone breaks it, (a). If only real
following speech breaks it, (b) is still open and the honest report is that
this set cannot tell them apart.
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import statistics
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import b1_latency as b1  # noqa: E402

REF = "Sortformer tagged two speakers in that turn."


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    key = b1.secrets_read.yaml_api_key()
    if not key:
        print("no api key; refusing to run", file=sys.stderr)
        return 2
    idx = {c["id"]: c for c in json.loads(
        (b1.REPO / "bench/103/gx10-2/B4-index.json").read_text())}
    n01 = b1.pcm_of(idx["n01"]["file"])
    n02 = b1.pcm_of(idx["n02"]["file"])

    arms = {
        "n01 alone": n01,
        #: Digital silence, not room tone. A cruder stimulus than the real
        #: thing, and named as such: if the model is unbothered by silence
        #: that does NOT prove it would be unbothered by 3 s of noise floor.
        "n01 + silence(= n02 length)": n01 + b"\x00" * len(n02),
        "n01 + n02 (the seam)": n01 + n02,
        #: The seam reversed. If leading speech is as damaging as trailing
        #: speech, position is not what matters and the effect is about
        #: total content.
        "n02 + n01 (n01 second)": n02 + n01,
    }

    recs = []
    for label, pcm in arms.items():
        for rep in range(a.repeats):
            for engine in ("granite", "parakeet"):
                url, model = b1.ENGINES[engine]
                ms, st, text, err = b1.post(url, model, pcm, key, 120.0)
                recs.append(dict(arm=label, engine=engine, rep=rep,
                                 audio_s=round(len(pcm) / 2 / 16000, 2),
                                 latency_ms=round(ms, 2), status=st,
                                 text=text, error=err))
    pathlib.Path(a.out).write_text(json.dumps(recs, indent=1) + "\n")

    by = collections.defaultdict(list)
    for r in recs:
        if r["status"] == 200:
            by[(r["arm"], r["engine"])].append(r)

    print(f"reference first sentence: {REF!r}\n")
    for label in arms:
        print(f"{label}  ({by[(label, 'granite')][0]['audio_s']} s)")
        for engine in ("granite", "parakeet"):
            v = by[(label, engine)]
            texts = sorted({r["text"][:46] for r in v})
            med = statistics.median(r["latency_ms"] for r in v)
            print(f"   {engine:9s} {med:8.1f} ms  n={len(v)}  "
                  f"{'DETERMINISTIC' if len(texts) == 1 else f'{len(texts)} VARIANTS'}")
            for t in texts:
                print(f"      {t!r}")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
