#!/usr/bin/env python3
"""One text turn on the brain's `/robot` socket, and the tokens it cost.

Task 11 Part F step 2: the "0 uncached prefix" claim the block-size alignment
section left unverified needs a real turn's `usage`, not the prefix warm's.

It connects to `/robot` on a session id that is **not** the robot's
(`--session`, default `partf-probe`), so the hub broadcasts the reply to this
socket and to nobody else: the Pi is registered on session `reachy` and never
sees the frames, so nothing is spoken and the robot is not touched. It sends
one `chat.send`, waits for the terminal frame, then reads the run's `runs` row
out of the store read-only and prints prompt / cached / completion tokens.

    uv run python bench/11/partF/one_turn.py --text "..." [--session partf-probe]

The `/robot` token is read from `~/.config/hexapod/brain.env` the way
`bench/10/mic_feed.py` reads it (`BRAIN_TOKEN`), and is never printed.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import sqlite3
import time

import websockets

ENV_FILE = "~/.config/hexapod/brain.env"
STORE = "~/.local/share/hexapod/hexapod.db"
TERMINALS = {"run_state"}


def token(env_file: str) -> str:
    path = pathlib.Path(env_file).expanduser()
    if not path.is_file():
        return ""
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith("BRAIN_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", default="What did I say about the kitchen light?")
    ap.add_argument("--session", default="partf-probe")
    ap.add_argument("--url", default="ws://127.0.0.1:18792/robot")
    ap.add_argument("--env-file", default=ENV_FILE)
    ap.add_argument("--store", default=STORE)
    ap.add_argument("--timeout", type=float, default=240.0)
    ap.add_argument("--label", default="")
    a = ap.parse_args()

    tok = token(a.env_file)
    url = f"{a.url}?session={a.session}" + (f"&token={tok}" if tok else "")
    shown = f"{a.url}?session={a.session}" + ("&token=<masked>" if tok else "")
    print(f"# one_turn.py {a.label}")
    print(f"$ date -u -> {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    print(f"connect {shown}")
    print(f"text: {a.text!r}")

    run_id = None
    t0 = time.monotonic()
    text_out: list[str] = []
    async with websockets.connect(url, max_size=None) as ws:
        await ws.send(json.dumps({"type": "chat.send", "text": a.text,
                                  "client_msg_id": f"partf-{int(time.time())}"}))
        deadline = time.monotonic() + a.timeout
        while time.monotonic() < deadline:
            raw = await asyncio.wait_for(ws.recv(), timeout=deadline - time.monotonic())
            if isinstance(raw, bytes):
                continue
            frame = json.loads(raw)
            kind = frame.get("type")
            if kind == "user_message_ack":
                run_id = frame.get("run_id")
                print(f"  {time.monotonic()-t0:6.3f}s  user_message_ack run={run_id}")
            elif kind == "assistant_delta":
                text_out.append(frame.get("text") or "")
            elif kind in TERMINALS:
                if frame.get("state") in ("pending", "streaming"):
                    continue
                print(f"  {time.monotonic()-t0:6.3f}s  {kind} "
                      f"state={frame.get('state')} reason={frame.get('reason')!r}")
                run_id = run_id or frame.get("run_id")
                break
    reply = "".join(text_out)
    print(f"reply ({len(reply)} chars): {reply[:300]!r}")

    db = sqlite3.connect(f"file:{pathlib.Path(a.store).expanduser()}?mode=ro", uri=True)
    row = db.execute(
        "select state, prompt_tokens, cached_tokens, completion_tokens, ttft_ms, total_ms, gate "
        "from runs where run_id=? and state in ('FINAL','SILENT','ABORTED','ERROR') "
        "order by id desc limit 1", (run_id,)).fetchone()
    if not row:
        print(f"no terminal runs row for {run_id}")
        return 1
    state, prompt, cached, comp, ttft, total, gate = row
    uncached = None if prompt is None or cached is None else prompt - cached
    print(f"runs row: state={state} prompt_tokens={prompt} cached_tokens={cached} "
          f"uncached={uncached} completion={comp} ttft_ms={ttft} total_ms={total}")
    print(f"runs.gate: {gate!r}")
    for (blob,) in db.execute(
        "select json from ledger where source='gateway' and json_extract(json,'$.run_id')=? "
        "order by id", (run_id,)):
        rec = json.loads(blob)
        print(f"ledger {rec.get('event')}: {json.dumps(rec, sort_keys=True)[:600]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
