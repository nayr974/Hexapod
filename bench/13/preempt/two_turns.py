#!/usr/bin/env python3
"""Task 13, ruling 1's live check: two overlapping turns on a probe session.

WHAT THE RULING ASKED FOR, and what this box can actually send. Ruling 1
(`docs/results/13-console-and-golden-tests.md`, "Part C fixes") says: submit a
proactive / lower-priority turn, then a voice / user-priority turn ~0.3 s
later, and read back that the first run ends ABORTED with reason `preempt` and
the second runs. The priority of a turn is `priority_of(turn.trigger)`
(`brain/src/brain/turn/states.py:81`), and **every live inbound path on this
brain hard-codes `trigger="voice"`**:

  * `brain/src/brain/body/server.py:262-272` -- `chat.send` on `/robot`
    (`trigger="voice", via="voice"`; the wire frame has no trigger field, see
    `docs/contracts/body-protocol-v1.md` 3.1);
  * `brain/src/brain/gateway_voice/session.py:905-915` -- the voice gateway;
  * the console API has no turn-submitting route (`docs/contracts/console-api.md`).

The autonomous triggers that carry priority 15-40 (`inner_voice`, `presence`,
`proactive`, `ritual`) are the mind's, which is Phase 3. So the preempt branch
cannot be reached from outside this process today, and this script records what
the wire CAN do: two overlapping user turns, which is the equal-priority
queue-and-coalesce branch of the same `submit` rewrite, live.

It sends both frames down ONE websocket on a probe session id (never `reachy`,
which is the Pi's), so nothing reaches the robot and nothing is spoken. The
store is opened read-only.

    uv run python bench/13/preempt/two_turns.py \
        | tee bench/13/preempt/00-two-turns.txt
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

FIRST = ("Describe, in about eight sentences and without using any tool, how a "
         "hexapod chooses where to put its feet on broken ground.")
SECOND = "Never mind that -- in one sentence, what colour is the sky at noon?"


def token(env_file: str) -> str:
    """`BRAIN_TOKEN` from the env file. Never printed."""
    path = pathlib.Path(env_file).expanduser()
    if not path.is_file():
        return ""
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith("BRAIN_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


async def run(url: str, gap: float, timeout: float) -> list[dict]:
    frames: list[dict] = []
    t0 = time.monotonic()

    async def reader(ws) -> None:
        while True:
            raw = await ws.recv()
            if isinstance(raw, bytes):
                continue
            frame = json.loads(raw)
            frame["_t"] = round(time.monotonic() - t0, 3)
            if frame.get("type") == "assistant_delta":
                # keep the shape, not the prose
                frame["text"] = (frame.get("text") or "")[:40]
            frames.append(frame)

    async with websockets.connect(url, max_size=None) as ws:
        task = asyncio.create_task(reader(ws))
        await ws.send(json.dumps({"type": "chat.send", "text": FIRST,
                                  "client_msg_id": "preempt-1"}))
        await asyncio.sleep(gap)
        await ws.send(json.dumps({"type": "chat.send", "text": SECOND,
                                  "client_msg_id": "preempt-2"}))
        deadline = time.monotonic() + timeout
        terminals = 0
        while time.monotonic() < deadline:
            await asyncio.sleep(0.2)
            terminals = sum(
                1 for f in frames
                if f.get("type") == "run_state"
                and f.get("state") not in ("pending", "streaming")
            )
            if terminals >= 2:
                break
        await asyncio.sleep(1.0)
        task.cancel()
    return frames


def rows(store: str, session: str, since: float) -> list[tuple]:
    db = sqlite3.connect(f"file:{pathlib.Path(store).expanduser()}?mode=ro", uri=True)
    try:
        return db.execute(
            "select id, ts, run_id, state, admission_priority, gate, ttft_ms, total_ms, error "
            "from runs where session_id=? order by id", (session,)).fetchall()
    finally:
        db.close()


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", default="preempt-probe")
    ap.add_argument("--url", default="ws://127.0.0.1:18792/robot")
    ap.add_argument("--env-file", default=ENV_FILE)
    ap.add_argument("--store", default=STORE)
    ap.add_argument("--gap", type=float, default=0.3)
    ap.add_argument("--timeout", type=float, default=420.0)
    a = ap.parse_args()

    tok = token(a.env_file)
    url = f"{a.url}?session={a.session}" + (f"&token={tok}" if tok else "")
    print("# bench/13/preempt/two_turns.py -- ruling 1's live check")
    print(f"$ date -u -> {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    print(f"connect {a.url}?session={a.session}" + ("&token=<masked>" if tok else ""))
    print(f"turn 1 (t=0.0s): {FIRST}")
    print(f"turn 2 (t={a.gap}s): {SECOND}")
    print()

    start = time.time()
    frames = await run(url, a.gap, a.timeout)
    for f in frames:
        kind = f.get("type")
        if kind != "assistant_delta":
            print(f"  t={f['_t']:>6} {kind:<18} "
                  f"run={f.get('run_id')} state={f.get('state')} "
                  f"reason={f.get('reason')!r}")
    deltas = sum(1 for f in frames if f.get("type") == "assistant_delta")
    print(f"  ({deltas} assistant_delta frame(s), text elided)")
    print()
    print("$ sqlite3 (mode=ro) select id, ts, run_id, state, admission_priority, gate, "
          f"ttft_ms, total_ms, error from runs where session_id='{a.session}' order by id")
    for row in rows(a.store, a.session, start):
        print("   ", row)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
