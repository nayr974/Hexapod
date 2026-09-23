"""Exact Task66 entry: mock-qualified offline, live only under reviewed supervisor."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path

from package import run


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--offline", action="store_true")
    p.add_argument("--execute-live", action="store_true")
    p.add_argument("--output", required=True)
    p.add_argument("--scratch", required=True)
    args = p.parse_args()
    if args.offline == args.execute_live:
        raise SystemExit("choose exactly one of --offline or --execute-live")
    if args.execute_live and os.environ.get("TASK66_OFFLINE_LIVE"):
        raise SystemExit("refusing mock environment in live mode")
    report = asyncio.run(
        run(offline=args.offline, output=Path(args.output), scratch=Path(args.scratch))
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "tts_posts": report["dispatch_counts"]["tts"],
                "largest_injected_gap_ms": report["synthetic_instrument_controls"]["delayed_chunk"]["largest_gap_ms"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
