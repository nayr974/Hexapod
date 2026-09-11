#!/usr/bin/env python3
"""Task 31 Part A.1: does the Pi's camera endpoint allow a persistent connection?

`docs/tasks/31-head-perception-slice-1.md` Part A.1 asks for "one persistent
HTTP/1.1 connection if the Pi's server allows it, a new one per frame if not --
and record which". `docs/results/15-head-link-direct.md` E.2 says the Pi's
`BaseHTTPServer` is HTTP/1.0 and closes; this probe verifies that rather than
assuming it, and it is the evidence the results file cites.

Read-only: every request is a GET (or a conditional GET) of
`/camera/latest.jpg`. Nothing is posted, nothing on the robot is changed.

Three things are measured, on one `http.client.HTTPConnection` that asks for
HTTP/1.1 keep-alive:

  1. the response's own HTTP version (`HTTPResponse.version`: 10 or 11),
  2. what `http.client` concludes about the connection
     (`HTTPResponse.will_close`), and
  3. **the local TCP port of the socket each request went out on**, which is
     the only test that settles it. `http.client` RE-OPENS a closed connection
     transparently on the next `request()`, so "the second request was served"
     proves nothing: two different local ports mean two connections.

It also issues conditional GETs with the previous response's ETag until it
catches a 304, so the 304 path Part A.1 relies on is verified at the same time.
(The Pi's encoder advances its sequence about ten times a second, so a
conditional GET issued a few milliseconds later often legitimately gets a fresh
200; the probe retries and records how many tries it took.)

    uv run --no-project python bench/31/gx10-1/http_persistence_probe.py \
        --host 192.168.88.2 --port 8765 --out bench/31/gx10-1/http-persistence.json
"""

from __future__ import annotations

import argparse
import datetime as _dt
import http.client
import json
import pathlib
import time


def utcnow() -> str:
    return _dt.datetime.now(_dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.88.2")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--path", default="/camera/latest.jpg")
    ap.add_argument("--timeout", type=float, default=4.0)
    ap.add_argument("--cond-tries", type=int, default=12,
                    help="conditional GETs to issue while hunting a 304")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    record: dict = {
        "at": utcnow(),
        "endpoint": f"http://{args.host}:{args.port}{args.path}",
        "client": "python http.client (HTTP/1.1 request line, Connection: keep-alive)",
        "requests": [],
    }

    conn = http.client.HTTPConnection(args.host, args.port, timeout=args.timeout)
    # http.client always writes an HTTP/1.1 request line; the header makes the
    # intent explicit, which is what a 1.0 server has to refuse.
    for attempt in (1, 2):
        row: dict = {"attempt": attempt, "at": utcnow()}
        t0 = time.perf_counter()
        try:
            headers = {"Accept": "image/jpeg", "Connection": "keep-alive"}
            conn.request("GET", args.path, headers=headers)
            row["local_port"] = conn.sock.getsockname()[1] if conn.sock else None
            resp = conn.getresponse()
            body = resp.read()
            row.update(
                status=resp.status,
                http_version=f"HTTP/{resp.version // 10}.{resp.version % 10}",
                will_close=bool(resp.will_close),
                connection_header=resp.headers.get("Connection"),
                server=resp.headers.get("Server"),
                etag=resp.headers.get("ETag"),
                content_length=resp.headers.get("Content-Length"),
                body_bytes=len(body),
                ms=round((time.perf_counter() - t0) * 1000, 3),
            )
        except Exception as exc:  # noqa: BLE001 -- a refused reuse IS the result
            row.update(
                error=f"{type(exc).__name__}: {exc}",
                ms=round((time.perf_counter() - t0) * 1000, 3),
            )
        record["requests"].append(row)

    conn.close()

    first = record["requests"][0]
    second = record["requests"][1]
    same_socket = (
        first.get("local_port") is not None
        and first.get("local_port") == second.get("local_port")
    )
    record["verdict"] = {
        "server_http_version": first.get("http_version"),
        "server_banner": first.get("server"),
        "will_close_after_first": first.get("will_close"),
        "second_request_served": second.get("status") is not None,
        "first_local_port": first.get("local_port"),
        "second_local_port": second.get("local_port"),
        "same_socket": same_socket,
        "connection_mode": "persistent" if same_socket else "per-frame",
    }

    # The conditional-GET leg: one fresh 200, then conditional GETs carrying its
    # ETag until one comes back 304. Each on its own connection, which is the
    # mode the verdict above selects.
    cond: dict = {"at": utcnow(), "tries": [], "saw_304": False}
    etag = None
    for attempt in range(args.cond_tries):
        c2 = http.client.HTTPConnection(args.host, args.port, timeout=args.timeout)
        headers = {"Accept": "image/jpeg"}
        if etag:
            headers["If-None-Match"] = etag
        t0 = time.perf_counter()
        try:
            c2.request("GET", args.path, headers=headers)
            r2 = c2.getresponse()
            b2 = r2.read()
            try_row = {
                "attempt": attempt,
                "if_none_match": etag,
                "status": r2.status,
                "etag": r2.headers.get("ETag"),
                "body_bytes": len(b2),
                "ms": round((time.perf_counter() - t0) * 1000, 3),
            }
            if r2.headers.get("ETag"):
                etag = r2.headers["ETag"]
        except Exception as exc:  # noqa: BLE001
            try_row = {"attempt": attempt, "error": f"{type(exc).__name__}: {exc}"}
        finally:
            c2.close()
        cond["tries"].append(try_row)
        if try_row.get("status") == 304:
            cond["saw_304"] = True
            cond["tries_to_first_304"] = attempt
            break
    record["conditional_get"] = cond

    text = json.dumps(record, indent=2)
    print(text)
    if args.out:
        p = pathlib.Path(args.out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
