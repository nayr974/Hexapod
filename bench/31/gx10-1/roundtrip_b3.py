"""Task 31 Part B.3: read `state.room_now` back THE WAY THE BRAIN READS IT.

The brief: "Prove the round trip: write, then read it back the way the brain
reads it." So this does not re-implement a reader -- it imports the brain's and
the mind's own, in the workspace venv where the live brain's code lives, and
prints what each of them DECIDES about the row perception wrote:

    brain.turn.gates.presence_decision   -> does the robot answer a voice turn
    brain.turn.gates.n_present_from      -> the floor gate's occupancy
    brain.turn.gates.gaze_on_robot       -> the floor gate's 4 s gaze window
    brain.context.blocks.render_room     -> the block the model is shown
    brain.mind_loop.residents.present_now-> the mind loop's presence gate
    mind.vitals.read_room_sense/read_sight-> soma's heartbeat and sight bands

    uv run python bench/31/gx10-1/roundtrip_b3.py --wait 60

`--wait` polls the row until its `ts` moves, so it can be started beside a live
tick and will read a row that tick wrote rather than whatever was there before.
Reads only: `get` and `query`, never `set`.
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
import time


class Client:
    def __init__(self, path: str) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(5.0)
        self.sock.connect(path)
        self.file = self.sock.makefile("rwb")
        self.n = 0

    def call(self, method: str, args: dict):
        self.n += 1
        self.file.write(json.dumps({"id": self.n, "method": method, "args": args}).encode()
                        + b"\n")
        self.file.flush()
        reply = json.loads(self.file.readline())
        if not reply.get("ok"):
            raise SystemExit(f"store said no: {reply.get('error')}")
        return reply.get("result")

    def close(self) -> None:
        self.file.close()
        self.sock.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--socket", default="/run/user/1000/hexapod/store.sock")
    ap.add_argument("--wait", type=float, default=0.0,
                    help="seconds to wait for the row's ts to move")
    args = ap.parse_args()

    from brain.context import blocks
    from brain.mind_loop import residents
    from brain.turn import gates
    from mind import vitals

    client = Client(args.socket)
    row = client.call("get", {"table": "state", "key": "room_now"}) or {}
    first = (row.get("json") or {}).get("ts")
    deadline = time.time() + args.wait
    while args.wait and time.time() < deadline:
        row = client.call("get", {"table": "state", "key": "room_now"}) or {}
        if (row.get("json") or {}).get("ts") not in (None, first):
            break
        time.sleep(0.5)

    payload = row.get("json") or {}
    entities = client.call("query", {"table": "entities", "where": None,
                                     "order": "last_seen desc", "limit": 5})
    client.close()

    now = time.time()
    age = None
    ts = gates._epoch(payload.get("ts"))
    if ts is not None:
        age = now - ts

    print("row.writer      :", row.get("writer"))
    print("row.updated_at  :", row.get("updated_at"))
    print("row.json.ts     :", payload.get("ts"), f"(age {age:.2f}s)" if age else "")
    print("payload         :", json.dumps(payload, indent=2, default=str))
    print()
    print("== read back the way the brain reads it ==")
    print("gates.presence_decision  :", gates.presence_decision(payload, now, fresh_s=60.0))
    print("gates.n_present_from     :", gates.n_present_from(
        payload, now, fresh_s=gates.FLOOR_N_PRESENT_FRESH_S))
    print("gates.gaze_on_robot      :", gates.gaze_on_robot(payload, None, now))

    class _Store:
        def get(self, table, key):
            return row if (table, key) == ("state", "room_now") else None

    print("residents.present_now    :", residents.present_now(_Store(), now))
    print("vitals.read_room_sense   :", vitals.read_room_sense(payload, now, now))
    print("vitals.read_sight        :", vitals.read_sight(
        payload, now, effective_on=True, anchor_ts=None, dark_since=None))
    print()
    print("== entities (last_seen desc, 5) ==")
    for e in entities:
        print(" ", json.dumps(e, default=str))
    print()
    print("== blocks.render_room, which is what the model is shown ==")
    print(blocks.render_room(payload, entities, now=now))
    return 0


if __name__ == "__main__":
    sys.exit(main())
