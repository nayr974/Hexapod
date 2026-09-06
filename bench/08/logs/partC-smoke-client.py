#!/usr/bin/env python3
"""Task 08 Part C manual smoke: one chat.send against a running brain.

Not the Part E conformance client (that is bench/08/conformance_client.py and
belongs to another agent). This is the three-line proof the brief asks for:
connect as the Pi does, send one turn, record the ack, the deltas and the one
terminal frame, with the reply coming from the live Tier A.

    uv run python bench/08/logs/partC-smoke-client.py --port 8090
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
import uuid

import websockets


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--session", default="reachy")
    ap.add_argument("--text", default="hello reachy, say hello back in one short sentence")
    ap.add_argument("--timeout", type=float, default=120.0)
    args = ap.parse_args()

    url = f"ws://127.0.0.1:{args.port}/robot?session={args.session}"
    msg_id = uuid.uuid4().hex
    print(f"connect  {url}")
    async with websockets.connect(url, max_size=None, open_timeout=10) as ws:
        t_connect = time.time()
        converge: list[dict] = []
        # The connect-time converge push: read whatever arrives in 1.5 s.
        while True:
            try:
                frame = json.loads(await asyncio.wait_for(ws.recv(), 1.5))
            except TimeoutError:
                break
            converge.append(frame)
            print(f"  +{time.time() - t_connect:6.3f}s  converge  {json.dumps(frame)}")

        t0 = time.time()
        send = {
            "type": "chat.send",
            "text": args.text,
            "speaker": "speaker_0",
            "speaker_epoch": "partC-smoke",
            "client_msg_id": msg_id,
        }
        await ws.send(json.dumps(send))
        print(f"  +{0.0:6.3f}s  ->        {json.dumps(send)}")

        ttft = None
        deltas = 0
        text = ""
        terminals = 0
        while time.time() - t0 < args.timeout:
            frame = json.loads(await asyncio.wait_for(ws.recv(), args.timeout))
            dt = time.time() - t0
            kind = frame.get("type")
            if kind == "assistant_delta":
                deltas += 1
                text += frame.get("text") or ""
                if ttft is None:
                    ttft = dt
                    print(f"  +{dt:6.3f}s  <-        {json.dumps(frame)}   [TTFT]")
                continue
            print(f"  +{dt:6.3f}s  <-        {json.dumps(frame)}")
            if kind == "run_state":
                terminals += 1
                total = dt
                break

    print()
    print(f"converge frames   {[f['type'] for f in converge]}")
    print(f"ack client_msg_id {msg_id}")
    print(f"deltas            {deltas}")
    print(f"terminal frames   {terminals}")
    print(f"TTFT              {ttft:.3f} s" if ttft is not None else "TTFT              n/a")
    print(f"total             {total:.3f} s")
    print(f"reply             {text!r}")
    return 0 if terminals == 1 else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
