#!/usr/bin/env python3
"""Snapshot /health's history block (every session, not just the primary) while
another script drives turns.

`/health.history` reports `BRAIN_SESSION_ID`'s region as the top-level body and
every other session under `others` (`assembly.history_health`), so a probe
session's own numbers are in `others` while the robot's session is primary.
`bench/13/history/measure.py` reads the top-level body only; this poller is how
the probe region's turns/tokens/blocks/reseeds are recovered per turn without
editing that script. Read-only: one GET per tick.

    uv run python bench/13/live/health_poll.py --seconds 900 \
        > bench/13/live/13-health-history-poll.jsonl
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:18792/health")
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--seconds", type=float, default=900.0)
    a = ap.parse_args()
    end = time.monotonic() + a.seconds
    while time.monotonic() < end:
        try:
            with urllib.request.urlopen(a.url, timeout=5) as r:  # noqa: S310
                h = json.load(r)
            row = {"t": time.time(), "history": h.get("history"),
                   "history_reseed": h.get("history_reseed"),
                   "prefix_tokens": h.get("prefix_tokens")}
        except Exception as exc:  # noqa: BLE001
            row = {"t": time.time(), "error": f"{type(exc).__name__}: {exc}"}
        print(json.dumps(row, sort_keys=True), flush=True)
        time.sleep(a.interval)
    return 0


if __name__ == "__main__":
    sys.exit(main())
