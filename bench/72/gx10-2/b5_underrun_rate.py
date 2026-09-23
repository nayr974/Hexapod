#!/usr/bin/env python3
"""Task 72 B.5: how OFTEN does a chunk_size underrun, not merely whether it can.

B.1 showed 1/12 at chunk_size 4 and 1/12 at 6 -- one request each, which says the
failure mode exists and is size-dependent and nothing about its rate. This runs
sixty production-length clauses per size and reports the distribution of the
WORST chunk's slack, signed.

Spacing is kept at B.1's 30 s deliberately. The point of B.5 is to compare a
DISTRIBUTION against B.1's, and changing the spacing would change the thermal and
cache conditions under which decode happens -- a different experiment wearing the
same name.
"""
from __future__ import annotations
import json, pathlib, statistics as st, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from bench_chunk_size import (api_key, speak, set_chunk_size, parse_request,
                              log_len, log_lines, TierBSampler, OUT, VOICES, CLAUSES, utc)

GAP_S = 30.0
PER_SIZE = 60


def main():
    sizes = [int(x) for x in (sys.argv[1] if len(sys.argv) > 1 else "4,8").split(",")]
    clauses = [c for c in CLAUSES.read_text().splitlines() if c.strip()]
    key = api_key()
    original = json.loads(VOICES.read_text())["ref_voice"]["chunk_size"]
    print(f"  sizes {sizes}, {PER_SIZE} requests each, gap {GAP_S}s, start chunk_size {original}")
    print(f"  estimated {len(sizes)*PER_SIZE*(GAP_S+3.5)/60:.0f} min")

    sampler = TierBSampler(OUT / "B5-tierb-1hz.tsv"); sampler.start(); time.sleep(3)
    rows = []
    try:
        for n in sizes:
            sha = set_chunk_size(n)
            print(f"\n  === chunk_size={n}  sha {sha[:16]}...  {utc()}")
            for i in range(PER_SIZE):
                clause = clauses[i % len(clauses)]
                time.sleep(GAP_S)
                before = log_len()
                cli, _ = speak(clause, key)
                new, _ = log_lines(before)
                svc = parse_request(new)
                idle, nsamp = sampler.idle_between(cli["wall_start"], cli["wall_end"])
                rows.append({
                    "chunk_size": n, "i": i + 1, "clause_index": (i % len(clauses)) + 1,
                    "chars": len(clause), "first_byte_ms": cli["first_byte_ms"],
                    "audio_s": cli["audio_s"], "n_chunks": len(svc.get("chunks", [])),
                    "worst_chunk_slack_ms": svc.get("min_slack_ms"),
                    "engine_underrun": svc.get("engine_underrun"),
                    "setup_before_generation_ms": svc.get("setup_before_generation_ms"),
                    "chunk0_decode_ms": svc.get("chunk0_decode_ms"),
                    "tierb_idle": idle, "tierb_samples": nsamp,
                })
                if (i + 1) % 10 == 0 or rows[-1]["engine_underrun"]:
                    r = rows[-1]
                    print(f"    [{n}] {i+1:>2}/{PER_SIZE} worst_slack={r['worst_chunk_slack_ms']} "
                          f"underrun={r['engine_underrun']} idle={r['tierb_idle']}")
    finally:
        sha_end = set_chunk_size(original)
        print(f"\n  voices.json restored to {original}, sha256 {sha_end}")
        sampler.stop.set(); sampler.join(timeout=5); sampler.write()
        (OUT / "B5-raw-rows.json").write_text(json.dumps(rows, indent=2) + "\n")
        summary = {}
        for n in sizes:
            allr = [r for r in rows if r["chunk_size"] == n]
            kept = [r for r in allr if r["tierb_idle"] and r["worst_chunk_slack_ms"] is not None]
            sl = sorted(r["worst_chunk_slack_ms"] for r in kept)
            und = [r for r in kept if r["engine_underrun"]]
            def p(q):
                if not sl: return None
                k = (len(sl) - 1) * q; f = int(k); c = min(f + 1, len(sl) - 1)
                return round(sl[f] + (sl[c] - sl[f]) * (k - f), 1)
            summary[n] = {"requests": len(allr), "kept": len(kept),
                          "excluded_tierb_busy": len(allr) - len(kept),
                          "underruns": len(und),
                          "underrun_fraction": round(len(und) / len(kept), 4) if kept else None,
                          "worst_slack_p50": p(.5), "worst_slack_p90": p(.9),
                          "worst_slack_p10": p(.1), "worst_slack_min": sl[0] if sl else None}
        (OUT / "B5-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        for n, s in summary.items():
            print(f"  chunk_size {n}: {s['underruns']}/{s['kept']} underran "
                  f"({s['underrun_fraction']}), worst slack p50 {s['worst_slack_p50']} "
                  f"p10 {s['worst_slack_p10']} min {s['worst_slack_min']}, "
                  f"{s['excluded_tierb_busy']} excluded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
