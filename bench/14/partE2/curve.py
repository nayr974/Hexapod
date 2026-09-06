#!/usr/bin/env python3
"""Task 14 Part E.2: the per-turn arm's rows -> the tables in the results.

    uv run python bench/14/partE2/curve.py bench/14/partE2/*/03-twelve-turns.json \
        | tee bench/14/partE2/10-curve.txt

Reads the runner's rows and prints, per run: the per-turn table the brief asks
for, the TTFT-against-blocks curve with its marginal cost a block, and the
comparison against task 14 Part E's own arms (which are quoted from
`docs/results/14-mind-slice-1.md` Part E.5 and not re-measured here).
"""
from __future__ import annotations

import json
import pathlib
import sys

#: Part E.5, verbatim. request-1 TTFT p50 / uncached p50 per arm.
PART_E = {
    "baseline, history off": (213, 222, None),
    "spend_down ceiling 2": (1127, 1949, 2),
    "spend_down ceiling 4": (1619, 2732, 4),
    "spend_down ceiling 6": (2202, 3652, 6),
    "spend_down ceiling 8": (2331, 3674, 8),
}


def p50(values: list[float]) -> float:
    v = sorted(values)
    if not v:
        return 0.0
    mid = len(v) // 2
    return v[mid] if len(v) % 2 else (v[mid - 1] + v[mid]) / 2


def main(paths: list[str]) -> int:
    runs = []
    for path in paths:
        rows = json.loads(pathlib.Path(path).read_text())
        runs.append((pathlib.Path(path).parent.name, rows))

    for name, rows in runs:
        print(f"\n## {name}\n")
        print("| n | blocks held | prompt | cached | uncached | request-1 TTFT ms | "
              "total ms | reseeds | summaries |")
        print("|---|---|---|---|---|---|---|---|---|")
        for r in rows:
            held = r["blocks_at_send"] if r["blocks_at_send"] is not None else 0
            print(f"| {r['n']} | {held} | {r['request1_prompt']} | {r['request1_cached']} "
                  f"| {r['request1_uncached']} | {r['request1_ttft_ms']:.0f} | "
                  f"{r.get('total_ms')} | {r['reseeds']} | {r['summaries']} |")

    # -- the curve, over every run's growth phase --------------------------
    print("\n## request-1 TTFT against blocks held (the growth phase of each run)\n")
    by_blocks: dict[int, list[float]] = {}
    unc_by_blocks: dict[int, list[float]] = {}
    for _name, rows in runs:
        for r in rows:
            if r["summaries"]:           # past the ceiling: a different regime
                continue
            held = r["blocks_at_send"] or 0
            if r.get("request1_ttft_ms") is None:
                continue
            by_blocks.setdefault(held, []).append(r["request1_ttft_ms"])
            unc_by_blocks.setdefault(held, []).append(r["request1_uncached"])
    print("| blocks held | n | request-1 TTFT ms (median) | uncached (median) | "
          "ms over 0 blocks | ms per block |")
    print("|---|---|---|---|---|---|")
    zero = p50(by_blocks.get(0, [0]))
    for held in sorted(by_blocks):
        med = p50(by_blocks[held])
        over = med - zero
        per = over / held if held else 0
        print(f"| {held} | {len(by_blocks[held])} | {med:.0f} | "
              f"{p50(unc_by_blocks[held]):.0f} | {over:+.0f} | "
              f"{per:.0f} |" if held else
              f"| {held} | {len(by_blocks[held])} | {med:.0f} | "
              f"{p50(unc_by_blocks[held]):.0f} | - | - |")

    tops = sorted(by_blocks)
    if len(tops) > 2:
        lo, hi = tops[2], tops[-1]
        slope = (p50(by_blocks[hi]) - p50(by_blocks[lo])) / (hi - lo)
        print(f"\nmarginal cost a block over {lo} -> {hi} blocks: {slope:.0f} ms "
              f"(Part E's paired contrasts: 15-50 ms)")

    # -- against Part E ----------------------------------------------------
    print("\n## against task 14 Part E's arms (Part E.5, not re-measured here)\n")
    print("| arm | blocks of region | request-1 TTFT p50 | uncached p50 |")
    print("|---|---|---|---|")
    for arm, (ttft, unc, blocks) in PART_E.items():
        print(f"| {arm} | {blocks if blocks else '-'} | {ttft} ms | {unc} |")
    for name, rows in runs:
        growth = [r for r in rows if not r["summaries"] and r.get("request1_ttft_ms")]
        for held in (4, 8):
            at = [r for r in growth if (r["blocks_at_send"] or 0) == held]
            if at:
                print(f"| per_turn ({name}) at {held} blocks | {held} | "
                      f"{p50([r['request1_ttft_ms'] for r in at]):.0f} ms | "
                      f"{p50([r['request1_uncached'] for r in at]):.0f} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:] or ["bench/14/partE2/per-turn-8/03-twelve-turns.json"]))
