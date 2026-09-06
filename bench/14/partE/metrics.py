#!/usr/bin/env python3
"""Tier A's prefix-cache counters, as a one-line JSON snapshot.

`vllm:prefix_cache_queries_total` and `vllm:prefix_cache_hits_total` are
counters in *tokens*, so the hit rate over an arm is the ratio of their two
deltas across the arm. Task 14 Part E takes one snapshot before and one after
each arm's ten measured turns.

    uv run python bench/14/partE/metrics.py > bench/14/partE/<arm>/metrics-before.json
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request

URL = "http://127.0.0.1:8000/metrics"
KEYS = ("vllm:prefix_cache_queries_total", "vllm:prefix_cache_hits_total",
        "vllm:num_preemptions_total", "vllm:prompt_tokens_total",
        "vllm:generation_tokens_total")


def main() -> int:
    url = sys.argv[1] if len(sys.argv) > 1 else URL
    out: dict[str, object] = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                              "url": url}
    try:
        with urllib.request.urlopen(url, timeout=10) as response:  # noqa: S310
            body = response.read().decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
        print(json.dumps(out, sort_keys=True))
        return 1
    for line in body.splitlines():
        if line.startswith("#"):
            continue
        name = line.split("{", 1)[0].split(" ", 1)[0]
        if name in KEYS:
            try:
                out[name] = float(line.rsplit(" ", 1)[1])
            except (IndexError, ValueError):
                continue
    print(json.dumps(out, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
