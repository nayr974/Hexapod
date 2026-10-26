#!/usr/bin/env python
"""286 step 3: ONE validation search, from a BENCH session, through the robot's
own tool path.

Written by gx10-1's subagent for 286 steps 3-4 (marker: 286-steps34), box
`gx10-1`, clock `Etc/UTC`.

WHAT THIS IS, AND WHAT IT CAREFULLY IS NOT

  It is one `chat.send` on the brain's own `/robot` WebSocket, on a BENCH
  `session_id`, which submits a turn with `trigger="web"` and `via="web"` --
  the web-source turn the brief asks for, taking the same turn path, the same
  gates and the same tool loop Ryan's own turns take.

  It is NOT a turn on the robot's live session. `brain/src/brain/body/hub.py`'s
  `clients()` is `self._clients.get(session_id, ())` -- a strict dict lookup
  with an EMPTY-TUPLE default and no fallback to every client -- so every out
  frame of this run (deltas, run_state, body.pose) is delivered only to this
  socket. The Pi is registered on `reachy` and receives nothing from this run.
  (CLAUDE.md: "The robot's live session is Ryan's conversation, not a bench ...
  bench turns use their own sessions.")

  NOTHING IS PLAYED. There is no transport, volume or `roon_play` call in this
  file; the only ask in the text is a search, and the text says not to play.
  Whether the robot called `roon_play` anyway is not assumed -- it is READ back
  out of the `tool_calls` table by the caller and reported either way.

THE SECRET. `BRAIN_TOKEN` is read by the PRODUCTION non-executing parser
(`brain.app.load_env_file`) inside this process, held in a local, put only in
an `Authorization` header, and never printed, logged, written to the record or
placed on a command line. The record is asserted free of it before it is
written. The core's address is never read or printed by this file at all.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import pathlib
import sys
import time
import urllib.parse

MARKER = "286-steps34 subagent, gx10-1"
#: the brain's own default port (`brain/src/brain/app.py` DEFAULT_PORT).
DEFAULT_URL = "ws://127.0.0.1:18792/robot"
#: a BENCH session. Never `reachy`, which is Ryan's conversation.
DEFAULT_SESSION = "bench-286-steps34-gx10-1"
#: The one ask: a search for the artist, and an explicit instruction not to
#: play. IT OPENS WITH A WAKE NAME, and that is not decoration. The addressing
#: gate runs in `enforce` on this box, and the FIRST run of this file carried
#: the same sentence WITHOUT a name:
#:
#:     "Search my music library for the artist Ninajirachi and tell me what
#:      you find. Do not play anything."
#:
#: `brain.turn.gates` answered `addressing:overheard: DROP -- not addressed to
#: the robot; stored as overheard`, no run was created, the ack came back with
#: `run_id: None`, and NO tool call happened at all -- so the turn produced no
#: measurement and this client sat out its ceiling. The openers are the running
#: child's own, read from `/health.gates.addressing_openers` and not from a
#: default: reggie, reachy, richie, ritchie, reachie, rachine, ricci, richia,
#: robot. `Reggie` is the first of them.
TEXT = ("Reggie, search my music library for the artist Ninajirachi and tell "
        "me what you find. Do not play anything.")


def _assert_worktree(expected_root: pathlib.Path) -> str:
    """The instrument is the assertion, not the export (CLAUDE.md)."""
    import brain

    here = pathlib.Path(brain.__file__).resolve()
    if expected_root.resolve() not in here.parents:
        raise SystemExit(
            f"REFUSED: brain.__file__ is {here}, which is not under "
            f"{expected_root.resolve()} -- this would measure another tree")
    return str(here)


def _terminal_wire_states() -> frozenset[str]:
    """The terminal states, IMPORTED from the production state machine.

    The first run of this file carried a set I had typed from memory --
    `{"DONE", "ERROR", "DROPPED", "CANCELLED", "SUPERSEDED"}` -- and not one of
    those five is a state this system has. `brain/src/brain/turn/states.py`
    declares `TERMINAL = {FINAL, SILENT, ABORTED, ERROR}` and `.wire` is the
    lowercase spelling, so the run went `final` and this client sat out its
    ceiling over a turn that had finished. A test double is a second speller
    (CLAUDE.md), and so is a bench client: it takes the set from the owner.
    """
    from brain.turn.states import TERMINAL

    return frozenset(state.wire for state in TERMINAL)


def _token() -> str | None:
    """BRAIN_TOKEN by the production parser. The value is never printed."""
    from brain.app import load_env_file

    env: dict[str, str] = {}
    for name in ("brain.env",):
        path = pathlib.Path.home() / ".config" / "hexapod" / name
        if path.exists():
            env.update(load_env_file(path))
    value = env.get("BRAIN_TOKEN") or os.environ.get("BRAIN_TOKEN")
    return value or None


async def _run(url: str, session: str, text: str, ceiling_s: float) -> dict:
    from websockets.asyncio.client import connect

    token = _token()
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    print(f"auth: Authorization header {'PRESENT' if token else 'ABSENT'} "
          f"(BRAIN_TOKEN {'found' if token else 'not configured'}; value never printed)")

    client_msg_id = f"b286s34-{int(time.time())}"
    target = f"{url}?session={urllib.parse.quote(session)}"
    print(f"session: {session}   (BENCH -- not the robot's live session)")
    print(f"connect: {target}")

    rec: dict = {
        "marker": MARKER, "session": session, "text": text,
        "client_msg_id": client_msg_id, "run_id": None,
        "terminal": None, "terminal_reason": None,
        "deltas": 0, "chars": 0, "assistant_text": "",
        "frames_by_type": {}, "t_submit_utc": None,
        "ack_ms": None, "first_delta_ms": None, "terminal_ms": None,
        "ceiling_s": ceiling_s, "hit_ceiling": False,
    }

    async with connect(target, additional_headers=headers, max_size=None) as ws:
        t0 = time.monotonic()
        rec["t_submit_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        await ws.send(json.dumps({"type": "chat.send", "text": text,
                                  "client_msg_id": client_msg_id,
                                  "speaker": None}))
        print(f"sent chat.send at {rec['t_submit_utc']}: {text!r}")

        while True:
            left = ceiling_s - (time.monotonic() - t0)
            if left <= 0:
                rec["hit_ceiling"] = True
                print(f"CEILING {ceiling_s} s reached with no terminal frame")
                break
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=left)
            except asyncio.TimeoutError:
                rec["hit_ceiling"] = True
                print(f"CEILING {ceiling_s} s reached with no terminal frame")
                break
            except Exception as exc:                       # noqa: BLE001
                # A socket close is a terminal state and is reported, never
                # swallowed into a quiet success.
                rec["terminal"] = rec["terminal"] or "SOCKET_CLOSED"
                rec["terminal_reason"] = f"{type(exc).__name__}"
                print(f"socket ended: {type(exc).__name__}")
                break
            if isinstance(raw, bytes | bytearray):
                continue
            frame = json.loads(raw)
            kind = str(frame.get("type"))
            rec["frames_by_type"][kind] = rec["frames_by_type"].get(kind, 0) + 1
            if kind == "user_message_ack" and frame.get("client_msg_id") == client_msg_id:
                rec["run_id"] = frame.get("run_id")
                rec["ack_ms"] = round((time.monotonic() - t0) * 1000, 1)
                print(f"ack: run_id={rec['run_id']} at {rec['ack_ms']} ms")
            elif kind == "assistant_delta" and frame.get("run_id") == rec["run_id"]:
                piece = frame.get("text") or ""
                rec["deltas"] += 1
                rec["chars"] += len(piece)
                rec["assistant_text"] += piece
                if rec["first_delta_ms"] is None:
                    rec["first_delta_ms"] = round((time.monotonic() - t0) * 1000, 1)
            elif kind == "run_state":
                state = str(frame.get("state") or "")
                print(f"run_state: {state}  (run {frame.get('run_id')})")
                if state in _terminal_wire_states():
                    rec["terminal"] = state
                    rec["terminal_reason"] = frame.get("reason") or frame.get("error")
                    rec["terminal_ms"] = round((time.monotonic() - t0) * 1000, 1)
                    break
    return rec


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", default=DEFAULT_URL)
    ap.add_argument("--session", default=DEFAULT_SESSION)
    ap.add_argument("--text", default=TEXT)
    ap.add_argument("--ceiling-seconds", type=float, default=180.0)
    ap.add_argument("--out", required=True, help="where the record is written")
    ap.add_argument("--worktree", required=True,
                    help="the tree this must import brain from; asserted")
    args = ap.parse_args()

    if "reachy" in args.session:
        raise SystemExit("REFUSED: 'reachy' is the robot's live session, Ryan's "
                         "conversation. A bench turn never goes to it.")

    where = _assert_worktree(pathlib.Path(args.worktree))
    print(f"brain.__file__ asserted inside the worktree: {where}")

    rec = asyncio.run(_run(args.url, args.session, args.text, args.ceiling_seconds))

    token = _token()
    blob = json.dumps(rec, indent=2, sort_keys=True)
    if token and token in blob:
        raise SystemExit("REFUSED: the token appears in the record; not written")
    rec["brain_file"] = where
    blob = json.dumps(rec, indent=2, sort_keys=True)
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(blob)
    print(f"record: {out}  ({len(blob)} bytes)")
    print(f"VERDICT terminal={rec['terminal']} reason={rec['terminal_reason']} "
          f"deltas={rec['deltas']} chars={rec['chars']} "
          f"hit_ceiling={rec['hit_ceiling']}")
    print("ASSISTANT TEXT >>>")
    print(rec["assistant_text"])
    print("<<< ASSISTANT TEXT")
    #: Zero when the run reached a terminal state of its own; non-zero when it
    #: did not, which includes the ceiling. "A run that could not work exits
    #: non-zero with no report" (CLAUDE.md) -- the ceiling is that case.
    return 0 if (rec["terminal"] in _terminal_wire_states()) else 1


if __name__ == "__main__":
    sys.exit(main())
