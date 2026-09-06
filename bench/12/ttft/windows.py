#!/usr/bin/env python3
"""Did request 2 ever queue behind the aborted request 1?

    uv run python bench/12/ttft/windows.py

`vllm-metrics.csv` is `/metrics` at 1 Hz over the `first_clause_hold` arm
(`bench/11/addendum/metrics_sample.sh`). For every hold -- request 1's abort
to request 2's submit -- this prints every sample inside it, so
"`num_requests_running` returned to 0 before request 2 asked for a slot" is
read rather than assumed. `bench/12/ttft/ANALYSIS.md` section 1(a).
"""

from __future__ import annotations

import datetime as dt
import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import common  # noqa: E402

ARM = "first_clause_hold"
EDGE = dt.timedelta(seconds=0.5)


def main() -> None:
    samples = common.metrics(ARM)
    if not samples:
        print(f"no vllm-metrics.csv for {ARM}")
        return
    running = [s for s in samples if s[1] > 0]
    waiting = [s for s in samples if s[2] > 0]
    print(f"{ARM}: {len(samples)} samples, "
          f"{common.hhmmss(samples[0][0])}-{common.hhmmss(samples[-1][0])}")
    print(f"  max running {max(s[1] for s in samples):.0f}  "
          f"max waiting {max(s[2] for s in samples):.0f}  "
          f"({len(running)} samples running>0, {len(waiting)} waiting>0)")
    print()

    requests: dict[str, list[dict]] = {}
    for row in common.tier_a_requests(ARM):
        requests.setdefault(row["run"], []).append(row)

    idle_in_every_hold = True
    for run, rows in sorted(requests.items(), key=lambda kv: kv[1][0]["start"]):
        if len(rows) < 2:
            continue
        rows.sort(key=lambda r: r["start"])
        abort, second = rows[0]["end"], rows[1]["start"]
        inside = [s for s in samples if abort - EDGE <= s[0] <= second + EDGE]
        idle = any(s[1] == 0 and s[2] == 0 for s in inside)
        idle_in_every_hold &= idle
        print(f"{run}  abort {common.hhmmss(abort)} -> request 2 "
              f"{common.hhmmss(second)}  ({(second - abort).total_seconds():.3f} s)"
              f"   idle sample inside: {'YES' if idle else 'NO'}")
        print("    " + "  ".join(
            f"{s[0].strftime('%H:%M:%S')} {s[1]:.0f}/{s[2]:.0f}" for s in inside
        ))
    print(f"\nevery hold contains a 0/0 sample: {idle_in_every_hold}")


if __name__ == "__main__":
    main()
