#!/usr/bin/env python3
"""Task 11 Part A arms 1 and 2: the container direct, and the gateway's adapter.

Arm 1 ("harness direct") is the task 05/06 harness's own HTTP shape:
`http.client`, a NEW connection per request (`qwen3_tts_fq2.py:_conn`),
`read1(65536)`, `response_format=pcm`, and `instruct` when we send it. Timed
to the first body byte and to the first complete HTTP chunk.

Arm 2 is `brain.gateway_voice.tts.Qwen3TtsEngine` exactly as the gateway uses
it -- one process-wide `httpx.AsyncClient`, `stream()`, `aiter_bytes()` -- with
the connection pool inspected before and after every request so a per-request
connection setup cannot hide, and the first yielded chunk's size recorded so
read buffering cannot either.

Both arms run the same nine clauses twice: once with the `instruct` the driven
path would have sent, once with none.

Usage: uv run python bench/11/partA/arm12.py [--arm 1|2|both] [--reps 1]
"""
from __future__ import annotations

import argparse
import asyncio
import http.client
import json
import pathlib
import statistics
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "brain" / "src"))

URL = "http://127.0.0.1:8013"
HOST, PORT = "127.0.0.1", 8013
RATE = 24000
CLAUSES = json.loads((pathlib.Path(__file__).with_name("clauses.json")).read_text())


def p50(xs):
    return statistics.median(xs) if xs else float("nan")


# ---------------------------------------------------------------- arm 1


def arm1_one(text: str, instruct: str | None) -> dict:
    """One request the way `bench/06/adapters/qwen3_tts_fq2.py` makes it."""
    body = {"model": "qwen3-tts", "input": text, "voice": "ref_voice",
            "response_format": "pcm"}
    if instruct:
        body["instruct"] = instruct
    payload = json.dumps(body).encode()
    t0 = time.monotonic()
    conn = http.client.HTTPConnection(HOST, PORT, timeout=300)
    conn.connect()
    t_conn = time.monotonic()
    conn.request("POST", "/v1/audio/speech", body=payload,
                 headers={"Content-Type": "application/json"})
    resp = conn.getresponse()
    t_head = time.monotonic()
    assert resp.status == 200, (resp.status, resp.read()[:400])
    first = resp.read1(1 << 16)
    t_first = time.monotonic()
    total = len(first)
    while True:
        b = resp.read1(1 << 16)
        if not b:
            break
        total += len(b)
    t_end = time.monotonic()
    conn.close()
    return {
        "text": text, "instruct": bool(instruct), "chars": len(text),
        "connect_ms": (t_conn - t0) * 1e3,
        "headers_ms": (t_head - t0) * 1e3,
        "first_chunk_ms": (t_first - t0) * 1e3,
        "first_chunk_bytes": len(first),
        "first_chunk_audio_ms": len(first) / 2 / RATE * 1e3,
        "total_ms": (t_end - t0) * 1e3,
        "pcm_bytes": total,
        "audio_s": total / 2 / RATE,
    }


# ---------------------------------------------------------------- arm 2


async def arm2(reps: int) -> list[dict]:
    from brain.gateway_voice.tts import Qwen3TtsEngine

    engine = Qwen3TtsEngine(url=URL)
    rows: list[dict] = []
    # The gateway's own lazy open: `_open_tts` -> `health()` builds the client.
    t0 = time.monotonic()
    await engine.health()
    open_ms = (time.monotonic() - t0) * 1e3
    print(f"  lazy open (import httpx + client + GET /health): {open_ms:.1f} ms")
    pool = engine._client._transport._pool
    for rep in range(reps):
        for use_instruct in (True, False):
            for c in CLAUSES:
                before = {id(x) for x in list(pool.connections)}
                t0 = time.monotonic()
                first = None
                t_first = None
                total = 0
                agen = engine.stream(c["text"], c["instruct"] if use_instruct else None)
                async for pcm in agen:
                    if first is None:
                        first = pcm
                        t_first = time.monotonic()
                    total += len(pcm)
                t_end = time.monotonic()
                after = [x for x in list(pool.connections)]
                new = [x for x in after if id(x) not in before]
                rows.append({
                    "rep": rep, "text": c["text"], "instruct": use_instruct,
                    "chars": len(c["text"]),
                    "first_chunk_ms": (t_first - t0) * 1e3,
                    "first_chunk_bytes": len(first),
                    "first_chunk_audio_ms": len(first) / 2 / RATE * 1e3,
                    "total_ms": (t_end - t0) * 1e3,
                    "pcm_bytes": total,
                    "audio_s": total / 2 / RATE,
                    "pool_before": len(before), "pool_after": len(after),
                    "new_connections": len(new),
                })
                print("  %-6s %5.0f ms  first=%6d B (%6.1f ms audio)  new_conn=%d  pool=%d  %r"
                      % ("instr" if use_instruct else "plain",
                         rows[-1]["first_chunk_ms"], rows[-1]["first_chunk_bytes"],
                         rows[-1]["first_chunk_audio_ms"], len(new), len(after),
                         c["text"][:40]))
                await asyncio.sleep(0.25)
    await engine.aclose()
    return rows


def report(name, rows, out):
    def sel(f):
        return [r["first_chunk_ms"] for r in rows if f(r)]
    lines = [f"--- {name} ---"]
    allv = sel(lambda r: True)
    ins = sel(lambda r: r["instruct"])
    pln = sel(lambda r: not r["instruct"])
    for label, xs in (("all", allv), ("instruct", ins), ("no instruct", pln)):
        if xs:
            lines.append("  time to first chunk, %-12s n=%2d  p50=%7.1f ms  min=%7.1f  max=%7.1f"
                         % (label, len(xs), p50(xs), min(xs), max(xs)))
    fb = {r["first_chunk_bytes"] for r in rows}
    lines.append("  first chunk sizes seen: %s" % sorted(fb))
    if "new_connections" in rows[0]:
        lines.append("  new pool connections per request: %s"
                     % sorted({r["new_connections"] for r in rows}))
    if "connect_ms" in rows[0]:
        lines.append("  TCP connect, p50 %.2f ms  max %.2f ms"
                     % (p50([r["connect_ms"] for r in rows]),
                        max(r["connect_ms"] for r in rows)))
        lines.append("  response headers, p50 %.1f ms"
                     % p50([r["headers_ms"] for r in rows]))
    text = "\n".join(lines)
    print(text)
    out.append(text)
    return text


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", default="both")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--load", action="store_true",
                    help="run arm 4's Tier A background decode throughout")
    ap.add_argument("--tag", default="")
    args = ap.parse_args()
    out: list[str] = []
    import contextlib
    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    from arm34 import TierALoad
    ctx = TierALoad() if args.load else contextlib.nullcontext()
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    print(f"start {stamp}")
    ctx.__enter__()
    if args.arm in ("1", "both"):
        rows1 = []
        print("ARM 1: harness direct (http.client, new connection per request)")
        for rep in range(args.reps):
            for use_instruct in (True, False):
                for c in CLAUSES:
                    r = arm1_one(c["text"], c["instruct"] if use_instruct else None)
                    r["rep"] = rep
                    rows1.append(r)
                    print("  %-6s %5.0f ms  first=%6d B (%6.1f ms audio)  conn=%.2f ms  %r"
                          % ("instr" if use_instruct else "plain", r["first_chunk_ms"],
                             r["first_chunk_bytes"], r["first_chunk_audio_ms"],
                             r["connect_ms"], c["text"][:40]))
                    time.sleep(0.25)
        report("ARM 1 harness direct", rows1, out)
        (pathlib.Path(__file__).with_name(f"arm1{args.tag}.json")).write_text(json.dumps(rows1, indent=1))
    if args.arm in ("2", "both"):
        print("ARM 2: the gateway's Qwen3TtsEngine")
        rows2 = asyncio.run(arm2(args.reps))
        report("ARM 2 gateway adapter", rows2, out)
        (pathlib.Path(__file__).with_name(f"arm2{args.tag}.json")).write_text(json.dumps(rows2, indent=1))
    ctx.__exit__(None, None, None)


if __name__ == "__main__":
    main()
