#!/usr/bin/env python3
"""Lines per minute that `mind_replay` and `mind_belief` write to brain.log.

Task 18 Part F.7, finding F4. The two knob-off reflective jobs re-armed at
`max(remaining, 1.0)` -- 1 s -- on every fire, because the stamp a refused
pass never writes is what `remaining` is computed from. This script is the
before/after measurement: it counts the scheduler's own `job <name> ...`
lines per job over a span of the log and divides by the span's minutes.

    uv run python bench/18/partF7/10-log-rate.py            # since the last restart
    uv run python bench/18/partF7/10-log-rate.py --since 2026-09-07T05:05:35

Read-only: it opens the log and nothing else.
"""

from __future__ import annotations

import argparse
import datetime as dt
import pathlib
import re
import sys

LOG = pathlib.Path("/home/ryan/.local/state/hexapod/log/brain.log")
#: `brain.app: store: ...` is the first line of every brain start.
RESTART = re.compile(r"brain\.app: store: /")
STAMP = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),(\d{3})")
JOB = re.compile(r"brain\.scheduler: job ([a-z_]+) ")
WATCH = ("mind_replay", "mind_belief")


def stamp(line: str) -> dt.datetime | None:
    m = STAMP.match(line)
    if not m:
        return None
    return dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").replace(
        microsecond=int(m.group(2)) * 1000, tzinfo=dt.UTC)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", default=str(LOG))
    ap.add_argument("--since", default=None,
                    help="ISO instant (UTC); default is the last brain restart")
    args = ap.parse_args()
    path = pathlib.Path(args.log)
    lines = path.read_text(errors="replace").splitlines()

    start_at = None
    if args.since:
        start_at = dt.datetime.fromisoformat(args.since).replace(tzinfo=dt.UTC)
        first = next((i for i, ln in enumerate(lines)
                      if (s := stamp(ln)) and s >= start_at), 0)
    else:
        first = max((i for i, ln in enumerate(lines) if RESTART.search(ln)), default=0)
        start_at = stamp(lines[first])
    end_at = next((s for ln in reversed(lines) if (s := stamp(ln))), start_at)
    span_min = max((end_at - start_at).total_seconds() / 60.0, 1e-9)

    counts: dict[str, int] = {}
    total = 0
    bytes_of: dict[str, int] = {}
    for ln in lines[first:]:
        total += 1
        m = JOB.search(ln)
        if m:
            counts[m.group(1)] = counts.get(m.group(1), 0) + 1
            bytes_of[m.group(1)] = bytes_of.get(m.group(1), 0) + len(ln) + 1

    print(f"log       {path}")
    print(f"span      {start_at.isoformat()} -> {end_at.isoformat()} "
          f"= {span_min:.1f} min")
    print(f"lines     {total} in the span")
    watched = sum(counts.get(n, 0) for n in WATCH)
    watched_b = sum(bytes_of.get(n, 0) for n in WATCH)
    for name in WATCH:
        n = counts.get(name, 0)
        print(f"  {name:<20} {n:>7} lines  {n / span_min:8.2f} lines/min  "
              f"{bytes_of.get(name, 0):>9} bytes")
    print(f"  {'both':<20} {watched:>7} lines  {watched / span_min:8.2f} lines/min  "
          f"{watched_b:>9} bytes  ({100.0 * watched / max(total, 1):.1f} % of the span)")
    other = sorted(((v, k) for k, v in counts.items() if k not in WATCH), reverse=True)
    print("other jobs, for scale:")
    for n, name in other[:8]:
        print(f"  {name:<20} {n:>7} lines  {n / span_min:8.2f} lines/min")
    return 0


if __name__ == "__main__":
    sys.exit(main())
