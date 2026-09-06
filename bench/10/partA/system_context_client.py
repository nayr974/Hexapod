#!/usr/bin/env python3
"""Task 10 Part A.1 live client: one `chat.send` carrying `system_context`.

The case task 08's stub never saw and task 09 Part D.5 died on: the Pi's
barge-in reconciliation directive rides `chat.send`, and until this task the
brain appended it as a trailing `system` message, which Qwen3's chat template
refuses ("System message must be at the beginning", HTTP 400).

Shaped after `bench/08/logs/partC-smoke-client.py` (stdlib + websockets, the
Pi's own frames). It prints the ack, the deltas, the one terminal frame, and
then reads the dev brain's store for the `runs` row (prompt/cached tokens) and
the `ledger` row Tier A's call wrote, so the prefix cache can be proven from
the same run.

    uv run python bench/10/partA/system_context_client.py \
        --port 8095 --store bench/10/partA/dev.sqlite

The directive text is `AudioCoordinator._render_directive` from
~/Repos/RRRobot/robot/src/rrrobot/audio_coordinator.py:1978-1998, with the
static body-context prompt in front of it exactly as
`_compose_system_context` joins them (a blank line between).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sqlite3
import time
import uuid

import websockets

#: The Pi's own wording. `_render_directive` builds the second paragraph on a
#: barge-in; `_compose_system_context` puts the standing body context first.
SYSTEM_CONTEXT = (
    "[Body: you are a small desk robot with a head that turns and two "
    "antennas. You are standing on the desk, facing the door.]\n\n"
    "[The user spoke again while you were replying, so your reply was cut "
    "off. They heard only: «Testing one.» — the rest was not "
    "heard. Earlier in this exchange they said: «what did we decide "
    "about the kitchen light». Respond to their latest message, using "
    "the earlier ones as context.]"
)


def store_rows(path: str, run_id: str) -> tuple[list[dict], list[dict]]:
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    runs = [dict(r) for r in db.execute(
        "select * from runs where run_id = ? order by id asc", (run_id,))]
    ledger = [dict(r) for r in db.execute(
        "select * from ledger order by id desc limit 4")]
    db.close()
    return runs, ledger


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8095)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--session", default="reachy")
    ap.add_argument("--store", default="bench/10/partA/dev.sqlite")
    ap.add_argument("--text", default="sorry, what did you say about the light?")
    ap.add_argument("--timeout", type=float, default=120.0)
    args = ap.parse_args()

    url = f"ws://{args.host}:{args.port}/robot?session={args.session}"
    msg_id = uuid.uuid4().hex
    print(f"connect  {url}")
    print(f"system_context ({len(SYSTEM_CONTEXT)} chars):")
    for line in SYSTEM_CONTEXT.splitlines():
        print(f"    {line}")
    print()
    async with websockets.connect(url, max_size=None, open_timeout=10) as ws:
        t_connect = time.time()
        while True:
            try:
                frame = json.loads(await asyncio.wait_for(ws.recv(), 1.5))
            except TimeoutError:
                break
            print(f"  +{time.time() - t_connect:6.3f}s  converge  {json.dumps(frame)}")

        t0 = time.time()
        send = {
            "type": "chat.send",
            "text": args.text,
            "speaker": "speaker_0",
            "speaker_epoch": "task10-partA1",
            "client_msg_id": msg_id,
            "system_context": SYSTEM_CONTEXT,
        }
        await ws.send(json.dumps(send))
        print(f"  +{0.0:6.3f}s  ->        chat.send text={args.text!r} "
              f"client_msg_id={msg_id} system_context=<{len(SYSTEM_CONTEXT)} chars>")

        ttft = None
        deltas = 0
        text = ""
        terminal = None
        total = float("nan")
        run_id = ""
        while time.time() - t0 < args.timeout:
            frame = json.loads(await asyncio.wait_for(ws.recv(), args.timeout))
            dt = time.time() - t0
            kind = frame.get("type")
            run_id = frame.get("run_id") or run_id
            if kind == "assistant_delta":
                deltas += 1
                text += frame.get("text") or ""
                if ttft is None:
                    ttft = dt
                    print(f"  +{dt:6.3f}s  <-        {json.dumps(frame)}   [TTFT]")
                continue
            print(f"  +{dt:6.3f}s  <-        {json.dumps(frame)}")
            if kind == "run_state":
                terminal = frame
                total = dt
                break

    print()
    print(f"run_id            {run_id}")
    print(f"deltas            {deltas}")
    print(f"terminal          {json.dumps(terminal)}")
    print(f"TTFT              {ttft:.3f} s" if ttft is not None else "TTFT              n/a")
    print(f"total             {total:.3f} s")
    print(f"reply             {text!r}")
    print()

    runs, ledger = store_rows(args.store, run_id)
    print("runs rows (dev store):")
    for row in runs:
        print("  " + json.dumps({k: row[k] for k in (
            "id", "run_id", "state", "ttft_ms", "total_ms", "prompt_tokens",
            "cached_tokens", "completion_tokens", "error") if k in row}))
    print("ledger rows (newest 4):")
    for row in ledger:
        print("  " + json.dumps(dict(row), default=str)[:400])
    print()
    print("the directive is never persisted (contract 3.1):")
    db = sqlite3.connect(f"file:{args.store}?mode=ro", uri=True)
    hits = db.execute("select count(*) from turns where text like '%spoke again%'").fetchone()[0]
    db.close()
    print(f"  turns rows containing the directive: {hits}")

    ok = terminal is not None and terminal.get("state") == "final" and deltas > 0 and hits == 0
    print()
    print("RESULT            " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
