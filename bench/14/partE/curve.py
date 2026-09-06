#!/usr/bin/env python3
"""Task 14 Part E: the arms, into one curve.

Reads each arm's `03-ten-turns.json` (the ten harness turns), `01-priming.json`
(what it cost to fill the region to the ceiling) and the two `/metrics`
snapshots, and writes `curve.csv` plus the markdown table the results file
carries.

TWO CLOCKS, and the difference matters. `runs.ttft_ms` is the run's own first
token -- post-gate, but it belongs to whichever request first emitted text, so
a turn that called a tool reports the SECOND request's first token plus the
tool's wall time. `request1_ttft_ms` is the first Tier A request's own first
token, from the `model_gateway` ledger, which is the prefill this measurement
is about. Both are reported; the curve is read on request 1.

    uv run python bench/14/partE/curve.py > bench/14/partE/10-curve.txt
"""
from __future__ import annotations

import csv
import json
import pathlib
import statistics
import sys

HERE = pathlib.Path(__file__).resolve().parent
ARMS = [
    ("baseline (history off)", "partE-baseline", 0),
    ("ceiling 2", "ceiling-2", 2),
    ("ceiling 4", "ceiling-4", 4),
    ("ceiling 6", "ceiling-6", 6),
    ("ceiling 8", "ceiling-8", 8),
    ("baseline repeat (drift)", "partE-baseline2", 0),
]


def pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    index = q * (len(ordered) - 1)
    low = int(index)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (index - low)


def request1(row: dict) -> dict | None:
    calls = row.get("per_request") or []
    return calls[0] if calls else None


def load(arm: str) -> dict:
    out: dict[str, object] = {"arm": arm}
    turns_path = HERE / arm / "03-ten-turns.json"
    out["turns"] = json.loads(turns_path.read_text()) if turns_path.is_file() else []
    prime_path = HERE / arm / "01-priming.json"
    out["priming"] = json.loads(prime_path.read_text()) if prime_path.is_file() else {}
    for key, name in (("metrics_before", "02-metrics-before.json"),
                      ("metrics_after", "04-metrics-after.json")):
        path = HERE / arm / name
        out[key] = json.loads(path.read_text()) if path.is_file() else {}
    return out


def hit_rate(before: dict, after: dict) -> float | None:
    try:
        dq = after["vllm:prefix_cache_queries_total"] - before["vllm:prefix_cache_queries_total"]
        dh = after["vllm:prefix_cache_hits_total"] - before["vllm:prefix_cache_hits_total"]
    except (KeyError, TypeError):
        return None
    return None if dq <= 0 else dh / dq


def main() -> int:
    rows: list[dict] = []
    per_turn: list[dict] = []
    for label, arm, ceiling in ARMS:
        data = load(arm)
        turns = data["turns"]
        if not turns:
            print(f"# {label}: no turns file, skipped", file=sys.stderr)
            continue
        r1 = [request1(t) for t in turns]
        r1_ttft = [c["ttft_ms"] for c in r1 if c and c.get("ttft_ms") is not None]
        run_ttft = [t["ttft_ms"] for t in turns if t.get("ttft_ms") is not None]
        cached = [c["cached_tokens"] for c in r1 if c and c.get("cached_tokens") is not None]
        prompt = [c["prompt_tokens"] for c in r1 if c and c.get("prompt_tokens") is not None]
        unc = [p - c for p, c in zip(prompt, cached, strict=True)]
        priming = data["priming"] or {}
        reseals = priming.get("reseals") or []
        mine = [e for e in reseals if e.get("session") == arm]
        warms = [e["warm_ms"] for e in mine if e.get("warm_ms")]
        aligns = [e["align_ms"] for e in mine if e.get("align_ms")]
        row = {
            "arm": label, "session": arm, "ceiling": ceiling,
            "n": len(turns),
            "cached_p50": pct([float(x) for x in cached], 0.5),
            "cached_min": min(cached) if cached else None,
            "cached_max": max(cached) if cached else None,
            "prompt_p50": pct([float(x) for x in prompt], 0.5),
            "uncached_p50": pct([float(x) for x in unc], 0.5),
            "r1_ttft_p50": pct(r1_ttft, 0.5), "r1_ttft_p90": pct(r1_ttft, 0.9),
            "r1_ttft_min": min(r1_ttft) if r1_ttft else None,
            "r1_ttft_max": max(r1_ttft) if r1_ttft else None,
            "runs_ttft_p50": pct([float(x) for x in run_ttft], 0.5),
            "runs_ttft_p90": pct([float(x) for x in run_ttft], 0.9),
            "single_request_turns": sum(1 for t in turns if (t.get("requests") or 0) == 1),
            "priming_turns": len(priming.get("turns") or []),
            "priming_wall_s": priming.get("wall_s"),
            "priming_reseals_own": len(mine),
            "priming_rewarm_ms": sum(warms) if warms else 0,
            "priming_align_ms": sum(aligns) if aligns else 0,
            "region_blocks_at_end": (priming.get("history_at_end") or {}).get("blocks"),
            "region_dropped_at_end": (priming.get("history_at_end") or {}).get("dropped"),
            "prefix_cache_hit_rate": hit_rate(data["metrics_before"], data["metrics_after"]),
        }
        rows.append(row)
        for turn, call in zip(turns, r1, strict=True):
            if not call:
                continue
            per_turn.append({
                "arm": label, "ceiling": ceiling, "n": turn["n"],
                "requests": turn.get("requests"),
                "prompt": call.get("prompt_tokens"), "cached": call.get("cached_tokens"),
                "uncached": (None if call.get("prompt_tokens") is None
                             else call["prompt_tokens"] - call["cached_tokens"]),
                "r1_ttft_ms": call.get("ttft_ms"), "runs_ttft_ms": turn.get("ttft_ms"),
                "history_blocks": turn.get("history_blocks"),
            })

    base = next((r for r in rows if r["ceiling"] == 0), None)
    base_p50 = base["r1_ttft_p50"] if base else None
    with (HERE / "curve.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=[*rows[0].keys(), "cost_over_baseline_ms"])
        writer.writeheader()
        for row in rows:
            cost = (None if base_p50 is None or row["r1_ttft_p50"] is None
                    else round(row["r1_ttft_p50"] - base_p50, 1))
            writer.writerow({**row, "cost_over_baseline_ms": cost})
    with (HERE / "per-turn.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(per_turn[0].keys()))
        writer.writeheader()
        writer.writerows(per_turn)

    def fmt(value: float | None, digits: int = 0) -> str:
        return "-" if value is None else f"{value:,.{digits}f}"

    print("| arm | ceiling | cached (p50) | uncached (p50) | prompt (p50) | "
          "request-1 ttft p50 | p90 | runs.ttft p50 | cost over baseline (p50) |")
    print("|---|---|---|---|---|---|---|---|---|")
    for row in rows:
        cost = (None if base_p50 is None or row["r1_ttft_p50"] is None
                else row["r1_ttft_p50"] - base_p50)
        print(f"| {row['arm']} | {row['ceiling'] or '-'} | {fmt(row['cached_p50'])} | "
              f"{fmt(row['uncached_p50'])} | {fmt(row['prompt_p50'])} | "
              f"{fmt(row['r1_ttft_p50'])} ms | {fmt(row['r1_ttft_p90'])} ms | "
              f"{fmt(row['runs_ttft_p50'])} ms | "
              f"{'-' if cost is None else f'+{cost:,.0f} ms'} |")

    print()
    print("| arm | priming turns | priming wall s | own reseals | align ms | re-warm ms | "
          "blocks at end | dropped | single-request turns | prefix-cache hit rate |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for row in rows:
        rate = row["prefix_cache_hit_rate"]
        print(f"| {row['arm']} | {row['priming_turns']} | {row['priming_wall_s']} | "
              f"{row['priming_reseals_own']} | {row['priming_align_ms']} | "
              f"{row['priming_rewarm_ms']} | {row['region_blocks_at_end']} | "
              f"{row['region_dropped_at_end']} | {row['single_request_turns']}/{row['n']} | "
              f"{'-' if rate is None else f'{rate * 100:.1f} %'} |")

    # -- like-for-like: the arms at a comparable uncached load -------------
    points = [p for p in per_turn if p["r1_ttft_ms"] is not None]
    print()
    print("# the same turns grouped by their cached value, which is where the "
          "ceiling shows: within one arm the region's growth point moves and "
          "`cached` steps by a block, so an arm's ten turns can straddle two "
          "regimes and its p50 depends on the mix.")
    print("| arm | cached | n | uncached mean | request-1 ttft median |")
    print("|---|---|---|---|---|")
    seen: dict[tuple[str, int], list[dict]] = {}
    for point in points:
        seen.setdefault((point["arm"], point["cached"]), []).append(point)
    for (arm, cache), group in sorted(seen.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        print(f"| {arm} | {cache:,} | {len(group)} | "
              f"{statistics.mean(p['uncached'] for p in group):,.0f} | "
              f"{statistics.median(p['r1_ttft_ms'] for p in group):,.0f} ms |")

    print()
    # -- the two-term fit, which is what the curve actually says -----------
    print()
    print("#   ttft_ms ~ a + b * uncached_tokens + c * cached_tokens, least squares.")
    print("# Three fits, because one point dominates the first: the turn right "
          "after a drop-oldest reseal re-reads the WHOLE region (uncached 13,829) "
          "and is 8.2 s, which is a real event but not the steady state the "
          "ceiling question is about.")

    def fit(label: str, subset: list[dict]) -> None:
        try:
            import numpy as np

            matrix = np.array([[1.0, p["uncached"], p["cached"]] for p in subset])
            target = np.array([p["r1_ttft_ms"] for p in subset])
            coef, *_ = np.linalg.lstsq(matrix, target, rcond=None)
            pred = matrix @ coef
            ss_res = float(((target - pred) ** 2).sum())
            ss_tot = float(((target - target.mean()) ** 2).sum())
            print(f"  {label} (n={len(subset)}): a = {coef[0]:.1f} ms, "
                  f"b = {coef[1]:.4f} ms/uncached tok, c = {coef[2]:.4f} ms/cached tok, "
                  f"R^2 = {1 - ss_res / ss_tot:.3f}  ->  one block cached "
                  f"{coef[2] * 1568:.0f} ms, one block uncached {coef[1] * 1568:.0f} ms")
        except Exception as exc:  # noqa: BLE001
            print(f"  {label}: no fit ({type(exc).__name__}: {exc})")

    steady = [p for p in points if p["uncached"] < 6000]
    fit("all points", points)
    fit("steady state (the post-drop turn dropped)", steady)
    fit("history-on arms only, steady state",
        [p for p in steady if p["ceiling"]])
    print("# The last two fits are COLLINEAR and their `c` is not to be read as "
          "a cost: inside one arm `cached` and `uncached` move in opposite "
          "directions by exactly one block as the region's growth point "
          "advances, so with the 13.8k-token point removed the regression can "
          "no longer separate the two. The cached coefficient is estimated "
          "below instead, from pairs of arms measured at the SAME uncached "
          "load, where only the cached size differs.")

    print()
    print("# paired contrasts: two groups from different arms whose uncached "
          "loads agree within 400 tokens. `b` = 0.609 ms/uncached token (the "
          "all-points fit) removes the small residual uncached difference.")
    print("| pair | Δcached | Δuncached | Δttft | ms per cached token | "
          "ms per cached block |")
    print("|---|---|---|---|---|---|")
    groups = [
        {"arm": arm, "cached": cache, "unc": statistics.mean(p["unc7ached"] if False
                                                             else p["uncached"] for p in grp),
         "ttft": statistics.median(p["r1_ttft_ms"] for p in grp), "n": len(grp)}
        for (arm, cache), grp in seen.items() if len(grp) >= 3
    ]
    groups.sort(key=lambda g: g["cached"])
    for i, left in enumerate(groups):
        for right in groups[i + 1:]:
            if left["arm"] == right["arm"]:
                continue
            d_unc = right["unc"] - left["unc"]
            if abs(d_unc) > 400:
                continue
            d_cached = right["cached"] - left["cached"]
            if d_cached <= 0:
                continue
            d_ttft = right["ttft"] - left["ttft"]
            adjusted = d_ttft - 0.609 * d_unc
            print(f"| {left['arm']} @{left['cached']:,} -> {right['arm']} "
                  f"@{right['cached']:,} | +{d_cached:,} | {d_unc:+,.0f} | "
                  f"{d_ttft:+,.0f} ms | {adjusted / d_cached:.4f} | "
                  f"{adjusted / d_cached * 1568:.0f} ms |")

    print(f"curve.csv and per-turn.csv written to {HERE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
