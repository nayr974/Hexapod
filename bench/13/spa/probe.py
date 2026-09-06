#!/usr/bin/env python3
"""Console API probe: reads CONSOLE_TOKEN in-process and never prints it.

    uv run python bench/13/spa/probe.py GET /api/health
    uv run python bench/13/spa/probe.py GET /api/knobs --jq count
    uv run python bench/13/spa/probe.py PUT /api/knobs/gate.floor --json '{"value":"shadow"}'
    uv run python bench/13/spa/probe.py TIME /api/health          # curl-style timings

The token is read from ~/.config/hexapod/brain.env (mode 600), sent as an
`Authorization: Bearer` header, and is never echoed, never written to a file
and never put in a URL. `TIME` reports the same numbers `curl -w` would
(connect, TTFB, total) without the token appearing on a command line.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import socket
import ssl  # noqa: F401  (kept so an https base works unchanged)
import sys
import time
import urllib.error
import urllib.request

ENV_FILE = "~/.config/hexapod/brain.env"
KEY = "CONSOLE_TOKEN"


def token(env_file: str = ENV_FILE) -> str:
    path = pathlib.Path(env_file).expanduser()
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith(KEY + "="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit(f"{KEY} is not in {env_file}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("method")
    ap.add_argument("path")
    ap.add_argument("--base", default="http://127.0.0.1:18792")
    ap.add_argument("--json", default=None)
    ap.add_argument("--jq", default=None, help="dotted key to print instead of the body")
    ap.add_argument("--head", action="store_true", help="print the status line only")
    ap.add_argument("--repeat", type=int, default=1)
    a = ap.parse_args()

    url = a.base + a.path
    headers = {"Authorization": "Bearer " + token()}
    data = None
    if a.json is not None:
        data = a.json.encode()
        headers["Content-Type"] = "application/json"

    for _ in range(a.repeat):
        t0 = time.perf_counter()
        host = urllib.request.urlparse(a.base).hostname if hasattr(urllib.request, "urlparse") else None
        connect = None
        if host:
            port = urllib.request.urlparse(a.base).port or 80
            c0 = time.perf_counter()
            with socket.create_connection((host, port), timeout=5):
                connect = time.perf_counter() - c0
        req = urllib.request.Request(url, data=data, method=a.method if a.method != "TIME" else "GET",
                                     headers=headers)
        status, body, err = None, b"", None
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                status = r.status
                ttfb = time.perf_counter() - t0
                body = r.read()
        except urllib.error.HTTPError as e:
            status = e.code
            ttfb = time.perf_counter() - t0
            body = e.read()
            err = e.reason
        total = time.perf_counter() - t0
        line = {"method": a.method, "path": a.path, "status": status,
                "bytes": len(body), "total_s": round(total, 4),
                "ttfb_s": round(ttfb, 4)}
        if connect is not None:
            line["connect_s"] = round(connect, 4)
        if err:
            line["reason"] = str(err)
        print(json.dumps(line))
        if a.method == "TIME" or a.head:
            continue
        try:
            parsed = json.loads(body)
        except ValueError:
            print(body[:2000].decode("utf-8", "replace"))
            continue
        if a.jq:
            node = parsed
            for part in a.jq.split("."):
                node = node[int(part)] if part.isdigit() else node.get(part)
                if node is None:
                    break
            print(json.dumps(node, indent=1)[:8000])
        else:
            print(json.dumps(parsed, indent=1)[:20000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
