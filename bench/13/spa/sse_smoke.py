#!/usr/bin/env python3
"""The console's SSE stream, end to end, against the live brain.

Opens `GET /api/events` with the bearer token (read in-process from
~/.config/hexapod/brain.env and never printed), records the `hello` frame,
then drives ONE text turn on a probe session with
`bench/11/partF/one_turn.py --session console-probe` -- a session the Pi is not
registered on, so the hub broadcasts to that socket and to nobody else and the
robot stays silent -- and records every event the stream delivers, by name,
with its id and the wall time from the turn's start.

    uv run python bench/13/spa/sse_smoke.py --base http://127.0.0.1:18792

Nothing here writes to the store except through the turn the brain itself runs.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import threading
import time
import urllib.request

ENV_FILE = "~/.config/hexapod/brain.env"
KEY = "CONSOLE_TOKEN"
REPO = pathlib.Path(__file__).resolve().parents[3]


def token() -> str:
    for line in pathlib.Path(ENV_FILE).expanduser().read_text().splitlines():
        line = line.strip()
        if line.startswith(KEY + "="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit(f"{KEY} is not in {ENV_FILE}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:18792")
    ap.add_argument("--session", default="console-probe")
    ap.add_argument("--text", default="Say the word ok and nothing else.")
    ap.add_argument("--seconds", type=float, default=180.0)
    ap.add_argument("--no-turn", action="store_true")
    a = ap.parse_args()

    req = urllib.request.Request(a.base + "/api/events",
                                 headers={"Authorization": "Bearer " + token(),
                                          "Accept": "text/event-stream"})
    events: list[dict] = []
    stop = threading.Event()
    t0 = time.time()

    def read() -> None:
        with urllib.request.urlopen(req, timeout=a.seconds + 30) as r:
            print(f"# stream open: HTTP {r.status} {r.headers.get('content-type')}")
            name, data, event_id = None, [], None
            for raw in r:
                if stop.is_set():
                    return
                line = raw.decode("utf-8", "replace").rstrip("\n")
                if line.startswith("id: "):
                    event_id = line[4:]
                elif line.startswith("event: "):
                    name = line[7:]
                elif line.startswith("data: "):
                    data.append(line[6:])
                elif line == "":
                    if name is not None:
                        body = json.loads("\n".join(data)) if data else {}
                        events.append({"t": round(time.time() - t0, 3), "id": event_id,
                                       "event": name, "data": body})
                        print(json.dumps(events[-1])[:400])
                    name, data, event_id = None, [], None

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    time.sleep(1.5)

    turn = None
    if not a.no_turn:
        print(f"# driving one turn on session {a.session!r} (the Pi is not on it: nothing is spoken)")
        turn = subprocess.run(
            [sys.executable, str(REPO / "bench/11/partF/one_turn.py"),
             "--session", a.session, "--text", a.text, "--label", "task13-partB-console-smoke"],
            capture_output=True, text=True, timeout=a.seconds, cwd=REPO)
        print(turn.stdout[-3000:])
        if turn.returncode:
            print("# one_turn.py stderr:", turn.stderr[-1500:])

    deadline = time.time() + 8
    while time.time() < deadline:
        time.sleep(0.5)
    stop.set()

    names: dict[str, int] = {}
    for e in events:
        names[e["event"]] = names.get(e["event"], 0) + 1
    hello = next((e for e in events if e["event"] == "hello"), None)
    ided = [e for e in events if e["id"]]
    summary = {
        "base": a.base,
        "session": a.session,
        "events_total": len(events),
        "by_name": names,
        "hello": hello["data"] if hello else None,
        "first_id": ided[0]["id"] if ided else None,
        "last_id": ided[-1]["id"] if ided else None,
        "first_real_event_after_s": ided[0]["t"] if ided else None,
        "turn_rc": None if turn is None else turn.returncode,
    }
    print("# SUMMARY " + json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
