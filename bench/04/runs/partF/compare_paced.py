#!/usr/bin/env python3
"""Compare a paced run's transcripts with an unpaced run's, id by id.

Part F feeds every engine faster than real time to get WER cheaply. That is
only legitimate if the transcript does not depend on the feeding schedule.
This script is the check: for each engine it takes the 20 ids of the VOiCES
subset, pulls the final transcript for each id out of the paced run's
hyps.tsv and the unpaced full-VOiCES run's hyps.tsv, applies **`wer.py`'s own
normalisation** to both (so casing, punctuation and the `<en-US>` style tag
differences that wer.py already ignores are not counted as disagreements),
and counts the ids where the two differ.

    python3 compare_paced.py --ids voices-subset20.ids \\
        --paced-root voices-paced20 --unpaced-root voices \\
        --engines parakeet_stream nemo_speech_stream nemo --out paced-check.md

A mismatch count of 0 means the unpaced WER for that engine is the WER it
would have had at pace. Anything above 0 is reported, with the differing
pairs printed in full, and that engine has to be re-run paced.
"""
import argparse, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
B4 = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, B4)
import wer as werpy                                    # noqa: E402


def read_hyps(path):
    hyps = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line.strip():
                continue
            uid, tab, text = line.partition("\t")
            uid = uid.strip()
            if uid == "id" and not tab.strip():
                continue
            if uid == "id":
                continue
            hyps[uid] = text
    return hyps


def read_ids(path):
    out = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#"):
                out.append(line.split("\t")[0])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", required=True)
    ap.add_argument("--paced-root", required=True)
    ap.add_argument("--unpaced-root", required=True)
    ap.add_argument("--engines", nargs="+", required=True)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    ids = read_ids(a.ids)
    out = ["# Part F: paced vs unpaced, the 20-file VOiCES subset", "",
           "For each engine: the final transcript of the same 20 utterances "
           "from the **paced** run (`--gap 1.0`, wall-clock chunk pacing, the "
           "Part C regime) and from the **unpaced** full-VOiCES run "
           "(`--no-pace --gap 0`), compared after `bench/04/wer.py`'s "
           "normalisation. 0 mismatches means the unpaced WER is the paced "
           "WER.", "",
           "ids: `%s` (%d)" % (a.ids, len(ids)), "",
           "| engine | ids compared | identical | mismatched | verdict |",
           "|---|---:|---:|---:|---|"]
    detail = []
    bad_engines = []
    result = {}
    for eng in a.engines:
        p = os.path.join(a.paced_root, eng, "hyps.tsv")
        u = os.path.join(a.unpaced_root, eng, "hyps.tsv")
        if not (os.path.exists(p) and os.path.exists(u)):
            out.append("| `%s` | - | - | - | **MISSING** (%s) |"
                       % (eng, "paced" if not os.path.exists(p)
                          else "unpaced"))
            bad_engines.append(eng)
            result[eng] = {"n": 0, "same": 0, "diff": None,
                           "status": "missing"}
            continue
        ph, uh = read_hyps(p), read_hyps(u)
        same = diff = 0
        rows = []
        for uid in ids:
            a_txt, b_txt = ph.get(uid), uh.get(uid)
            if a_txt is None or b_txt is None:
                diff += 1
                rows.append((uid, "(absent)" if a_txt is None else a_txt,
                             "(absent)" if b_txt is None else b_txt))
                continue
            if werpy.normalise(a_txt) == werpy.normalise(b_txt):
                same += 1
            else:
                diff += 1
                rows.append((uid, a_txt, b_txt))
        verdict = ("identical — unpaced WER is valid" if diff == 0
                   else "**DIFFERS — rerun paced**")
        out.append("| `%s` | %d | %d | %d | %s |"
                   % (eng, len(ids), same, diff, verdict))
        result[eng] = {"n": len(ids), "same": same, "diff": diff,
                       "status": "identical" if diff == 0 else "differs"}
        if diff:
            bad_engines.append(eng)
            detail.append("")
            detail.append("## `%s`: %d mismatched" % (eng, diff))
            for uid, ptxt, utxt in rows:
                detail.append("")
                detail.append("- `%s`" % uid)
                detail.append("  - paced:   %s" % ptxt)
                detail.append("  - unpaced: %s" % utxt)
    out.append("")
    if bad_engines:
        out.append("**Engines needing a paced full-VOiCES pass: %s**"
                   % ", ".join("`%s`" % e for e in bad_engines))
    else:
        out.append("**All three streaming engines transcribe the subset "
                   "identically paced and unpaced.**")
    out.extend(detail)
    text = "\n".join(out) + "\n"
    sys.stdout.write(text)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(text)
        js = os.path.splitext(a.out)[0] + ".json"
        with open(js, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=2)
            fh.write("\n")
    return 1 if bad_engines else 0


if __name__ == "__main__":
    sys.exit(main())
