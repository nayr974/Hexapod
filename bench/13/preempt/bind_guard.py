#!/usr/bin/env python3
"""Ruling 2's live check: one `chat.bind` with an empty label changes nothing.

`chat.bind` with an empty `label` must not reach `speaker_bindings` and must
not broadcast a `speaker_relabel` frame. There are two guards, and only the
outer one is reachable from the wire:

  * `brain/src/brain/body/server.py:296-300` -- `dispatch` returns before
    `engine.bind_speaker` when either string is empty (contract 3.4);
  * `brain/src/brain/turn/engine.py:745-752` (task 13 Part C ruling 2) -- the
    engine's own guard, which is the one that stops a standing binding being
    ERASED by an empty vote. It is covered by
    `tests/golden/test_run_state_machine.py:179`; no live path can reach it
    while the wire guard stands in front of it.

Read-only on the store: `speaker_bindings` is read before and after over a
`mode=ro` connection. The frame goes to a probe session, never `reachy`.

    uv run python bench/13/preempt/bind_guard.py \
        | tee bench/13/preempt/01-bind-guard.txt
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


def token(env_file: str) -> str:
    path = pathlib.Path(env_file).expanduser()
    if not path.is_file():
        return ""
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith("BRAIN_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def bindings(store: str) -> list[tuple]:
    db = sqlite3.connect(f"file:{pathlib.Path(store).expanduser()}?mode=ro", uri=True)
    try:
        return db.execute("select * from speaker_bindings order by rowid").fetchall()
    finally:
        db.close()


def ledger_tail(store: str, n: int = 3) -> list[tuple]:
    db = sqlite3.connect(f"file:{pathlib.Path(store).expanduser()}?mode=ro", uri=True)
    try:
        return db.execute(
            "select id, ts, writer, source from ledger order by id desc limit ?",
            (n,)).fetchall()
    finally:
        db.close()


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", default="bind-probe")
    ap.add_argument("--url", default="ws://127.0.0.1:18792/robot")
    ap.add_argument("--env-file", default=ENV_FILE)
    ap.add_argument("--store", default=STORE)
    ap.add_argument("--wait", type=float, default=3.0)
    a = ap.parse_args()

    tok = token(a.env_file)
    url = f"{a.url}?session={a.session}" + (f"&token={tok}" if tok else "")
    print("# bench/13/preempt/bind_guard.py -- ruling 2's live check")
    print(f"$ date -u -> {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    frame = {"type": "chat.bind", "speaker": "speaker_9", "label": "",
             "confidence": 1.0}
    print(f"frame sent: {json.dumps(frame)}")

    before, before_led = bindings(a.store), ledger_tail(a.store)
    print(f"\nspeaker_bindings before: {before}")
    print(f"ledger tail before:      {before_led}")

    got: list[dict] = []
    async with websockets.connect(url, max_size=None) as ws:
        await ws.send(json.dumps(frame))
        end = time.monotonic() + a.wait
        while time.monotonic() < end:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=end - time.monotonic())
            except TimeoutError:
                break
            if isinstance(raw, str):
                got.append(json.loads(raw))

    after, after_led = bindings(a.store), ledger_tail(a.store)
    print(f"\nframes received in {a.wait}s: "
          f"{[f.get('type') for f in got]}")
    print(f"speaker_relabel frames:  "
          f"{sum(1 for f in got if f.get('type') == 'speaker_relabel')}")
    print(f"speaker_bindings after:  {after}")
    print(f"ledger tail after:       {after_led}")
    print(f"\nspeaker_bindings unchanged: {before == after}")
    print(f"ledger unchanged:           {before_led == after_led}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
