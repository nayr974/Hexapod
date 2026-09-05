#!/usr/bin/env python3
"""Neutral vs emotive level spread for one task-06 listening folder.

The comparison the brief asks for: task 05 measured Fish s2-pro at an 8.1 dB
neutral->emotive spread (its emotion control moved level) and both Qwen3-TTS
rows at ~0.1 dB (theirs did not). Reads bench/06/listen/levels.tsv (written by
bench/06/listen/levels.py) and bench/05/text/manifest.tsv.

    python3 bench/06/listen/spread.py [engine ...]

With `--vs <engine>` it also reports the rank correlation between this
folder's per-tag level deltas and that engine's, read from
`bench/05/listen/levels.tsv` -- i.e. "does this engine move the level in the
same direction Fish did?", which is the question a bare spread number cannot
answer (task 05's fifth engine had an 8.0 dB spread with no emotion control
at all).
"""
import csv
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LEVELS = os.path.join(HERE, "levels.tsv")
LEVELS_05 = os.path.join(HERE, "..", "..", "05", "listen", "levels.tsv")
MANIFEST = os.path.join(HERE, "..", "..", "05", "text", "manifest.tsv")


def tag_deltas(rows, man, eng):
    """{tag: median rms delta vs this engine's neutral median}, or None."""
    er = [r for r in rows if r["engine"] == eng]
    neutral, tagged = [], {}
    for r in er:
        m = man.get(r["id"].lstrip("0") or "0") or man.get(r["id"])
        if not m or r["rms_dbfs"] == "-inf":
            continue
        if m["kind"] == "neutral":
            neutral.append(float(r["rms_dbfs"]))
        else:
            tagged.setdefault(m["tags"], []).append(float(r["rms_dbfs"]))
    if not neutral or not tagged:
        return None
    n = statistics.median(neutral)
    return {t: statistics.median(v) - n for t, v in tagged.items()}


def spearman(a, b):
    """Rank correlation over the keys the two dicts share. stdlib only."""
    keys = sorted(set(a) & set(b))
    if len(keys) < 3:
        return None, keys

    def ranks(d):
        order = sorted(keys, key=lambda k: d[k])
        return {k: i for i, k in enumerate(order)}
    ra, rb = ranks(a), ranks(b)
    n = len(keys)
    dsq = sum((ra[k] - rb[k]) ** 2 for k in keys)
    return 1.0 - 6.0 * dsq / (n * (n * n - 1)), keys


def main(argv):
    man = {r["id"]: r for r in
           csv.DictReader(open(MANIFEST, encoding="utf-8"), delimiter="\t")}
    rows = list(csv.DictReader(open(LEVELS, encoding="utf-8"), delimiter="\t"))
    args = argv[1:]
    vs = None
    if "--vs" in args:
        i = args.index("--vs")
        vs = args[i + 1]
        args = args[:i] + args[i + 2:]
    engines = args or sorted({r["engine"] for r in rows})
    for eng in engines:
        er = [r for r in rows if r["engine"] == eng]
        by = {"neutral": [], "emotive": []}
        tagged = {}
        for r in er:
            m = man.get(r["id"].lstrip("0") or "0") or man.get(r["id"])
            if not m or r["rms_dbfs"] == "-inf":
                continue
            by[m["kind"]].append(float(r["rms_dbfs"]))
            if m["kind"] == "emotive":
                tagged.setdefault(m["tags"], []).append(
                    (r["id"], float(r["rms_dbfs"])))
        if not by["neutral"] or not by["emotive"]:
            print("%s: not enough rows" % eng)
            continue
        n = statistics.median(by["neutral"])
        e = statistics.median(by["emotive"])
        allv = by["neutral"] + by["emotive"]
        print("\n== %s ==" % eng)
        print("neutral  n=%2d  median %7.2f dBFS  min %7.2f  max %7.2f"
              % (len(by["neutral"]), n, min(by["neutral"]), max(by["neutral"])))
        print("emotive  n=%2d  median %7.2f dBFS  min %7.2f  max %7.2f"
              % (len(by["emotive"]), e, min(by["emotive"]), max(by["emotive"])))
        print("neutral -> emotive median shift : %+.2f dB" % (e - n))
        print("full spread across the 40 items : %5.2f dB (min %.2f, max %.2f)"
              % (max(allv) - min(allv), min(allv), max(allv)))
        print("emotive spread only             : %5.2f dB"
              % (max(by["emotive"]) - min(by["emotive"])))
        print("per emotive tag (median dBFS, delta vs neutral median):")
        for tag in sorted(tagged, key=lambda t: statistics.median(
                [v for _i, v in tagged[t]])):
            tv = [v for _i, v in tagged[tag]]
            print("  %-20s n=%d  %7.2f  %+6.2f dB   %s"
                  % (tag, len(tv), statistics.median(tv),
                     statistics.median(tv) - n,
                     ",".join(i for i, _v in tagged[tag])))
        if vs:
            rows05 = list(csv.DictReader(open(LEVELS_05, encoding="utf-8"),
                                         delimiter="\t"))
            ref = tag_deltas(rows05, man, vs)
            mine = tag_deltas(rows, man, eng)
            if ref and mine:
                rho, keys = spearman(mine, ref)
                print("per-tag delta rank correlation vs %s (bench/05): "
                      "rho = %s over %d tags"
                      % (vs, "n/a" if rho is None else "%+.3f" % rho,
                         len(keys)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
