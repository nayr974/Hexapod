#!/usr/bin/env python3
"""Summarize the Part B idle CSV produced by sample.sh.

Usage: python3 summarize.py [CSV]
  CSV defaults to idle.csv beside this script.

Python 3.12 stdlib only. Prints min/mean/max for GPU power, GPU temperature,
the hottest acpitz zone per sample, load1 and cpu_busy_pct, plus the sample
count and the first/last timestamps.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

TZ_COLS = [f"tz{i}_mc" for i in range(7)]


def to_float(raw: str | None) -> float | None:
    if raw is None:
        return None
    raw = raw.strip()
    if not raw or raw in ("NA", "N/A", "[N/A]"):
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def stats(values: list[float]) -> tuple[float, float, float]:
    return min(values), sum(values) / len(values), max(values)


def main(argv: list[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else Path(__file__).with_name("idle.csv")
    if not path.exists():
        print(f"error: no such file: {path}", file=sys.stderr)
        return 1

    with path.open(newline="") as fh:
        rows = list(csv.DictReader(fh))

    if not rows:
        print(f"{path}: no data rows")
        return 1

    series: dict[str, list[float]] = {
        "gpu_power_w": [],
        "gpu_temp_c": [],
        "acpitz_max_c": [],
        "load1": [],
        "cpu_busy_pct": [],
    }

    for row in rows:
        for key in ("gpu_power_w", "gpu_temp_c", "load1", "cpu_busy_pct"):
            v = to_float(row.get(key))
            if v is not None:
                series[key].append(v)
        zones = [to_float(row.get(c)) for c in TZ_COLS]
        zones = [z for z in zones if z is not None]
        if zones:
            series["acpitz_max_c"].append(max(zones) / 1000.0)

    units = {
        "gpu_power_w": "W",
        "gpu_temp_c": "C",
        "acpitz_max_c": "C",
        "load1": "",
        "cpu_busy_pct": "%",
    }

    print(f"file:    {path}")
    print(f"samples: {len(rows)}")
    print(f"first:   {rows[0].get('iso_timestamp', '?')}")
    print(f"last:    {rows[-1].get('iso_timestamp', '?')}")
    print()
    print(f"{'metric':<16}{'min':>10}{'mean':>10}{'max':>10}  unit  n")
    for name, values in series.items():
        if not values:
            print(f"{name:<16}{'-':>10}{'-':>10}{'-':>10}  {units[name]:<5} 0")
            continue
        lo, avg, hi = stats(values)
        print(
            f"{name:<16}{lo:>10.2f}{avg:>10.2f}{hi:>10.2f}"
            f"  {units[name]:<5} {len(values)}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
