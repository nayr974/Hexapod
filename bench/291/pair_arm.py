#!/usr/bin/env python3
"""291 step 2: the interleaved arm's two sizes, paired clause by clause.

The arm drove the live service twice per clause, once at each `chunk_size`, and
wrote one client row per request IN ORDER. The service wrote its own timing rows
in the same order. This zips the two: the client row says which size the arm
ASKED for, the service row's `steps` says which size the engine USED, and the
pairing is refused unless every one of them agrees -- which is how the per-request
hot reload is proved rather than assumed.

Then, per clause, the two sizes' first-chunk latency and cumulative buffer
minimum sit on one row, so the comparison is within-clause and the corpus
cancels.

Usage: pair_arm.py <logfile> <client-rows.json> <since-iso> [--json OUT]
"""
import json
import statistics as st
import sys

sys.path.insert(0, "/home/ryan/build/wt-269/bench/291")
from chunk_read import rows as service_rows  # noqa: E402


def main():
    log, client_path, since = sys.argv[1], sys.argv[2], sys.argv[3]
    out = None
    if "--json" in sys.argv:
        out = sys.argv[sys.argv.index("--json") + 1]
    svc = [r for r in service_rows(log) if r["at"] >= since]
    cli = json.load(open(client_path))
    if len(svc) != len(cli):
        print(f"REFUSED: {len(svc)} service rows against {len(cli)} client rows "
              f"since {since} -- a foreign request is in the window, or the arm "
              f"and the log disagree; pair nothing")
        return 2
    mismatch = [(c["chunk_size"], s["steps"]) for c, s in zip(cli, svc)
                if c["chunk_size"] != s["steps"] and s["steps"] != 2]
    bad = [(c, s) for c, s in zip(cli, svc) if s["steps"] not in (c["chunk_size"],)]
    if bad:
        print(f"REFUSED: {len(bad)} request(s) whose idx=0 `steps` is not the "
              f"size the arm asked for; the hot reload did not take: "
              f"{mismatch[:4]}")
        return 2
    print(f"PAIRED {len(svc)} requests; every idx=0 `steps` equals the size the "
          f"arm asked for, so the per-request hot reload took on all of them.")
    pairs = {}
    for c, s in zip(cli, svc):
        pairs.setdefault((c["round"], c["i"]), {})[c["chunk_size"]] = {
            "chars": c["chars"], "client_first_byte_ms": c["client_first_byte_ms"],
            "pcm_bytes": c["pcm_bytes"], **{k: s[k] for k in
                                            ("rid", "at", "first_chunk_ms",
                                             "n_chunks", "audio_ms",
                                             "cumulative_min_ms", "slack_min_ms")}}
    rows = []
    for (rnd, i), d in sorted(pairs.items()):
        if 4 in d and 8 in d:
            rows.append({"round": rnd, "i": i, "chars": d[4]["chars"],
                         "a4": d[4], "a8": d[8]})
    print(f"{len(rows)} complete clause pairs")
    for arm, key in ((4, "a4"), (8, "a8")):
        fb = [r[key]["first_chunk_ms"] for r in rows]
        cm = [r[key]["cumulative_min_ms"] for r in rows
              if r[key]["cumulative_min_ms"] is not None]
        und = [r for r in rows if r[key]["cumulative_min_ms"] is not None
               and r[key]["cumulative_min_ms"] < 0]
        n = len(fb)
        print(f"  chunk_size {arm}: n={n} first_chunk_ms p50 {st.median(fb):.1f} "
              f"min {min(fb):.1f} max {max(fb):.1f} "
              f"p95 {sorted(fb)[max(0, round(0.95 * n) - 1)]:.1f}")
        print(f"    cum_min p50 {st.median(cm):.1f} p10 "
              f"{sorted(cm)[max(0, round(0.10 * len(cm)) - 1)]:.1f} "
              f"min {min(cm):.1f}; UNDERRUNS {len(und)}/{len(cm)}")
    both = [(r["a8"]["first_chunk_ms"] - r["a4"]["first_chunk_ms"]) for r in rows]
    print(f"  paired first-chunk saving (8 minus 4): p50 {st.median(both):.1f} ms, "
          f"min {min(both):.1f}, max {max(both):.1f}, "
          f"negative on {sum(1 for x in both if x < 0)}/{len(both)}")
    newu = [r for r in rows
            if r["a4"]["cumulative_min_ms"] is not None
            and r["a4"]["cumulative_min_ms"] < 0
            and not (r["a8"]["cumulative_min_ms"] is not None
                     and r["a8"]["cumulative_min_ms"] < 0)]
    print(f"  NEW UNDERRUNS AT 4 (the same clause did not underrun at 8): "
          f"{len(newu)}/{len(rows)}")
    for r in newu[:12]:
        print(f"    r{r['round']} i{r['i']} chars={r['chars']} "
              f"cum_min 4={r['a4']['cumulative_min_ms']} "
              f"8={r['a8']['cumulative_min_ms']}")
    bytes_equal = sum(1 for r in rows if r["a4"]["pcm_bytes"] == r["a8"]["pcm_bytes"])
    print(f"  identical PCM byte count across the two sizes: "
          f"{bytes_equal}/{len(rows)} clause pairs")
    if out:
        with open(out, "w") as fh:
            json.dump(rows, fh, indent=1)
        print(f"  pairs -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
