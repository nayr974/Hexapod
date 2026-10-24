"""Task 279 step 3: WER and the house-word arm, scored against the thresholds
written in `THRESHOLDS.md` BEFORE this ran.

**THE SCORER IS IMPORTED FROM RESULTS 103, NOT RE-WRITTEN.** `wer()` and
`toks()` come from `bench/103/gx10-2/b4_run.py`, the file that produced the
0.0679 baseline. A re-implementation would make a disagreement with the
baseline ambiguous between "the model differs" and "my Levenshtein differs",
and the baseline cross-check (threshold C1) is the only thing that tells us
the harness is comparable at all.

**NUMBER NORMALISATION IS ADDED AND IS DECLARED AS AN ADDITION.** `toks`
keeps digits, so `seventeen` against `17` scores as an error under it --
while results 103's published table states it normalised numbers and names
exactly that pair as the reason. So the published figure did not come from
`toks` alone, and this file reconstructs the missing step rather than
pretending it was never there. Whether the reconstruction matches is not
asserted: C1 measures it.

Input is the transcript record written by `b1_latency.py`, so accuracy is
scored on THE SAME REQUESTS whose latency was measured -- not a second set
of calls that might have hit a differently warmed engine.
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "bench" / "103" / "gx10-2"))

def _lift(path, names):
    """The named top-level `def`s from `path`, compiled and nothing else.

    **`import b4_run` WOULD HAVE RUN IT.** That file ends in a bare
    `asyncio.run(main())` with no `__main__` guard, so importing it for two
    pure functions opens websockets to the LIVE streaming engine and, on the
    first attempt here, died in its own argv parsing on this file's
    `--records`. A stubbed `websockets` would not have helped: the module
    body still executes, and the failure mode it was heading for was a
    scorer that dialled the robot's ear as a side effect of scoring.

    So the source is parsed and only the requested `FunctionDef` nodes are
    compiled. Still not a copy -- if `wer()` changes in results 103, this
    picks the change up -- but nothing outside those functions runs.
    """
    import ast
    tree = ast.parse(pathlib.Path(path).read_text(), filename=str(path))
    wanted = [n for n in tree.body
              if isinstance(n, ast.FunctionDef) and n.name in names]
    missing = set(names) - {n.name for n in wanted}
    if missing:
        raise ImportError(f"{path} has no top-level def for {sorted(missing)}")
    #: ONE dict for globals AND locals, which is the whole subtlety here.
    #: `wer()` calls `toks()` by NAME, resolved through its __globals__ at
    #: call time; handing exec a separate locals mapping puts `toks` where
    #: `wer` cannot see it and the lift raises `NameError: name 'toks' is
    #: not defined` from inside results 103's own file.
    ns = {"re": __import__("re")}
    exec(compile(ast.Module(body=wanted, type_ignores=[]), str(path), "exec"),
         ns)
    return [ns[n] for n in names]


wer, toks = _lift(REPO / "bench/103/gx10-2/b4_run.py", ["wer", "toks"])

#: Spelled forms to digits, applied to BOTH sides. Only `seventeen` occurs in
#: this set; the rest are here so a later set does not quietly reintroduce
#: the fault that results 103 caught and corrected by hand.
NUMBERS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
    "ten": "10", "eleven": "11", "twelve": "12", "thirteen": "13",
    "fourteen": "14", "fifteen": "15", "sixteen": "16", "seventeen": "17",
    "eighteen": "18", "nineteen": "19", "twenty": "20", "thirty": "30",
    "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70",
    "eighty": "80", "ninety": "90", "hundred": "100",
}


def norm(s: str) -> str:
    """`toks` plus the number map, re-joined for `wer` to tokenise again.

    Re-joining rather than returning tokens keeps `wer`'s single tokenisation
    path: two call sites tokenising by different routes is how a scorer
    starts disagreeing with itself.
    """
    return " ".join(NUMBERS.get(t, t) for t in toks(s))


def scored_wer(ref: str, hyp: str):
    return wer(norm(ref), norm(hyp))


#: Results 103 B.4's table, verbatim. The reference phrase, and the error the
#: STREAMING recogniser returns for it. Parakeet fixes `coxa` and nothing
#: else, which is the incumbent's score on this arm.
KNOWN_MISRECOGNITIONS = [
    ("Sortformer", "sort former", "n01"),
    ("Nemotron", "nematron", "n02"),
    ("coxa", "cocca", "n04"),
    ("tripod gait", "tripod gate", "n05"),
]


def house_word_arm(by_engine_clip):
    """For each known misrecognition: did the engine return the right phrase?

    FIXED means the normalised transcript contains the reference phrase AND
    does not contain the error form. Both halves are required: a transcript
    carrying both (`sortformer` inside a longer wrong rendering) is not a fix
    and a containment test alone would call it one.
    """
    rows = []
    for phrase, wrong, clip in KNOWN_MISRECOGNITIONS:
        row = {"phrase": phrase, "streaming_error": wrong, "clip": clip}
        for engine, clips in by_engine_clip.items():
            texts = clips.get(clip, [])
            got = [norm(t) for t in texts]
            want = norm(phrase)
            bad = norm(wrong)
            fixed = [want in g and bad not in g for g in got]
            row[engine] = {
                "n": len(got),
                "fixed_all": bool(got) and all(fixed),
                "fixed_any": any(fixed),
                "distinct_transcripts": sorted(set(got)),
            }
        rows.append(row)
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", action="append", required=True,
                    help="a b1_latency.py JSON; pass twice for the R1 arm")
    ap.add_argument("--index", default=str(REPO / "bench/103/gx10-2/B4-index.json"))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    clips = {c["id"]: c for c in json.loads(pathlib.Path(a.index).read_text())}

    runs = []
    for path in a.records:
        recs = [r for r in json.loads(pathlib.Path(path).read_text())
                if r["phase"] == "measure" and r["status"] == 200]
        runs.append((path, recs))

    #: R1: the transcripts, per engine per clip, across every record of every
    #: run. A set of size > 1 is non-determinism and is reported as such.
    by_engine_clip = collections.defaultdict(lambda: collections.defaultdict(list))
    for _, recs in runs:
        for r in recs:
            by_engine_clip[r["engine"]][r["clip"]].append(r["text"])

    determinism = []
    for engine, cl in sorted(by_engine_clip.items()):
        for clip, texts in sorted(cl.items()):
            distinct = sorted(set(norm(t) for t in texts))
            determinism.append({"engine": engine, "clip": clip, "n": len(texts),
                                "distinct": len(distinct), "texts": distinct})
    deterministic = all(d["distinct"] == 1 for d in determinism)

    #: WER is scored on ONE transcript per (engine, clip) -- the first -- and
    #: that is only sound because R1 passed. If it did not, the number below
    #: is reported beside the failure and not instead of it.
    table = {}
    for engine, cl in sorted(by_engine_clip.items()):
        per_clip, by_shape = {}, collections.defaultdict(list)
        for clip, texts in sorted(cl.items()):
            w = scored_wer(clips[clip]["text"], texts[0])
            per_clip[clip] = {"wer": round(w, 4), "shape": clips[clip]["shape"],
                              "reference": clips[clip]["text"],
                              "hypothesis": texts[0]}
            by_shape[clips[clip]["shape"]].append(w)
        shapes = {s: {"n": len(v), "wer": round(sum(v) / len(v), 4)}
                  for s, v in sorted(by_shape.items())}
        allw = [v["wer"] for v in per_clip.values()]
        table[engine] = {"per_clip": per_clip, "by_shape": shapes,
                         "overall": round(sum(allw) / len(allw), 4),
                         "n": len(allw)}

    out = {
        "runs": [{"path": p, "n_records": len(r)} for p, r in runs],
        "determinism_R1": {"deterministic": deterministic, "detail": determinism},
        "wer": table,
        "house_words_K1": house_word_arm(by_engine_clip),
        "baseline_103": {"overall_parakeet": 0.0679, "overall_streaming": 0.0779,
                         "names": 0.113, "homophones": 0.0, "cut": 0.0},
    }
    pathlib.Path(a.out).write_text(json.dumps(out, indent=1) + "\n")

    print(f"R1 determinism: {'PASS' if deterministic else 'FAIL'} "
          f"({sum(1 for d in determinism if d['distinct'] != 1)} of "
          f"{len(determinism)} (engine,clip) pairs vary)")
    print(f"\n{'engine':10s} {'overall':>8s}  " +
          "  ".join(f"{s:>10s}" for s in ("names", "homo", "cut")))
    for engine, t in table.items():
        print(f"{engine:10s} {t['overall']:8.4f}  " + "  ".join(
            f"{t['by_shape'].get(s, {}).get('wer', float('nan')):10.4f}"
            for s in ("names", "homo", "cut")))
    print(f"{'103 base':10s} {0.0679:8.4f}  {0.113:10.4f} {0.0:11.4f} {0.0:11.4f}"
          "   (parakeet, results 103 B.1)")

    print("\nK1 -- the four known misrecognitions:")
    for row in out["house_words_K1"]:
        marks = "  ".join(
            f"{e}={'FIXED' if row[e]['fixed_all'] else 'no'}"
            for e in sorted(by_engine_clip))
        print(f"  {row['phrase']:14s} (streaming: {row['streaming_error']:14s}) {marks}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
