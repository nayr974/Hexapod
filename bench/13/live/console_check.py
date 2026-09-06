#!/usr/bin/env python3
"""The console API, read live with the bearer token read in this process.

`CONSOLE_TOKEN` comes out of ~/.config/hexapod/brain.env (mode 600) inside this
process, goes into an `Authorization: Bearer` header, and is never printed,
never written to a file and never put in a URL or on a command line -- the same
rule `bench/13/spa/shots.py` follows.

    uv run python bench/13/live/console_check.py \
        | tee bench/13/live/20-console-after-history.txt
"""
from __future__ import annotations

import json
import pathlib
import time
import urllib.request

ENV_FILE = "~/.config/hexapod/brain.env"
BASE = "http://127.0.0.1:18792"


def token() -> str:
    for line in pathlib.Path(ENV_FILE).expanduser().read_text().splitlines():
        line = line.strip()
        if line.startswith("CONSOLE_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("CONSOLE_TOKEN is not in the env file")


def get(path: str, tok: str) -> tuple[int, object]:
    req = urllib.request.Request(BASE + path,
                                 headers={"Authorization": f"Bearer {tok}"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:  # noqa: F821
        return e.code, e.read().decode()[:300]


def main() -> int:
    tok = token()
    print("# bench/13/live/console_check.py")
    print(f"$ date -u -> {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    print(f"# the token is read from {ENV_FILE} in-process; it appears nowhere below")

    # 1. the auth rule, once, with no header
    try:
        with urllib.request.urlopen(BASE + "/api/health", timeout=10) as r:  # noqa: S310
            print(f"\nGET /api/health with no header -> {r.status} (EXPECTED 401)")
    except urllib.error.HTTPError as e:  # noqa: F821
        print(f"\nGET /api/health with no header -> {e.code} (the auth rule holds)")

    status, health = get("/api/health", tok)
    print(f"\nGET /api/health -> {status}")
    if isinstance(health, dict):
        keep = {k: health[k] for k in health if k in
                ("status", "schema_version", "brain", "prefix", "history",
                 "store", "units", "integrations", "console")}
        print(json.dumps(keep, indent=1, sort_keys=True)[:3000])

    for path in ("/api/runs?limit=12",
                 "/api/runs?session=history-probe&limit=4",
                 "/api/runs?session=preempt-probe3&limit=4"):
        status, body = get(path, tok)
        rows = body.get("runs") if isinstance(body, dict) else body
        print(f"\nGET {path} -> {status}, {len(rows) if isinstance(rows, list) else '?'} row(s)")
        if isinstance(rows, list):
            for row in rows:
                print("   ", json.dumps({k: row.get(k) for k in
                                         ("run_id", "session_id", "state", "gate",
                                          "admission_priority", "ttft_ms", "total_ms",
                                          "prompt_tokens", "cached_tokens")},
                                        sort_keys=True))
    status, body = get("/api/ledger?source=gateway&limit=5", tok)
    print(f"\nGET /api/ledger?source=gateway&limit=5 -> {status}")
    rows = body.get("ledger") if isinstance(body, dict) else body
    if isinstance(rows, list):
        for row in rows[:5]:
            print("   ", json.dumps(row, sort_keys=True)[:300])
    return 0


if __name__ == "__main__":
    import urllib.error  # noqa: F401
    raise SystemExit(main())
