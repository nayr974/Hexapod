"""BRIEF 948: replay the mood.exchange rows through the old and the new trace
multiplier. Read-only: reads one jsonl file, writes nothing, imports nothing
of the live tree's state.

    uv run python bench/948/replay.py <exchange_7d.jsonl>

For each pushed row: the old multiplier is the row's `mult` when it has one,
else |dv| / |asked dv| (asked = 0.06 x strength; a lower bound when the room
held it). The new one is `mood.trace_mult(old - 1)`: the same traces' weight
through the new shape. It is an UPPER bound on the new multiplier -- under the
new code the traces themselves saturate at `TRACE_MAX`, so their weight is
smaller still. The new move is the old applied move held to asked x new
multiplier (the room the old move found is kept as a cap). A move "changes"
when |old dv - new dv| > 0.05.
"""
from __future__ import annotations

import json
import statistics
import sys

from mind import mood


def pct(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def main(path: str) -> int:
    rows = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    pushed = [r for r in rows if r.get("pushed") is True]
    old_m, new_m, changed, biggest = [], [], 0, (0.0, "")
    for r in pushed:
        asked = mood.exchange_push(str(r.get("landed")), int(r.get("strength") or 0))
        if asked is None:
            continue
        dv = float(r.get("dv") or 0.0)
        old = float(r["mult"]) if r.get("mult") is not None else abs(dv) / abs(asked[0])
        new = mood.trace_mult(max(0.0, old - 1.0))
        new_dv = (1.0 if dv >= 0 else -1.0) * min(abs(dv), abs(asked[0]) * new)
        old_m.append(old)
        new_m.append(new)
        delta = abs(dv - new_dv)
        if delta > 0.05:
            changed += 1
        if delta > biggest[0]:
            biggest = (delta, f"{r.get('_ts')} {r.get('cause')} {dv:+.4f} -> {new_dv:+.4f}")
    print(f"rows {len(rows)}  pushed {len(pushed)}  replayed {len(old_m)}")
    for name, ms in (("old", old_m), ("new", new_m)):
        print(f"{name} multiplier  median {statistics.median(ms):.3f}  "
              f"p90 {pct(ms, 0.9):.3f}  max {max(ms):.3f}")
    print(f"moves changed by more than 0.05: {changed} of {len(old_m)}")
    print(f"largest change: {biggest[0]:.4f}  ({biggest[1]})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
