#!/usr/bin/env python3
"""A mock /robot server, for validating bench/08/conformance_client.py ONLY.

  *** THIS IS NOT THE BRAIN. ***

It emits schema-valid body-protocol-v1 frames on a fixed script with knobs, so
the conformance client can be exercised end to end -- converge push, ack,
deltas, terminal, abort mid-stream, a second send during a run -- before the
real brain exists. It has no store, no gateway, no model, no gates, no
context, no watchdog, and its "queue" is a hand-written imitation of the
depth-1 queue in docs/rules/brain-core.md section 1. Nothing measured against
this server is a measurement of the brain, and no number produced here belongs
in docs/results/. Its only job is to make the client's assertions fire, in
both directions: with the default knobs every assertion must PASS, and with
the deliberately non-conformant knobs (--late-deltas, --extra-terminal-at,
--emit-web-only, --bad-terminal-at) the matching assertion must FAIL.

Framework: FastAPI's WebSocket support on uvicorn, the same pair the brain
will use, so the client is tested against the same Starlette socket semantics.

Usage
-----
    uv run python bench/08/mock_robot_server.py --port 18899
    uv run python bench/08/mock_robot_server.py --port 18899 --late-deltas 2
    uv run python bench/08/mock_robot_server.py --port 18899 \\
        --queue-shape agecap --queue-age-cap 4

Knobs (all of them affect only this mock):
    --deltas N              deltas per run (default 8)
    --delta-interval S      seconds between deltas (default 0.1)
    --ack-delay S           send -> user_message_ack (default 0.05)
    --first-delta-delay S   ack -> first delta, i.e. the mock's TTFT
                            (default 0.30)
    --no-mood / --no-rest   drop those conditional converge frames
    --queue-shape SHAPE     promote | coalesce | agecap  -- what a second
                            chat.send during a run does
    --queue-age-cap S       the age cap used by --queue-shape agecap
    --gate-drop-at N        turn N gets a null-run ack and no terminal
    --silent-at N           turn N terminates `silent` with zero deltas
    --error-at N            turn N terminates `error`
    --late-deltas N         (NON-CONFORMANT) N deltas after the terminal
    --extra-terminal-at N   (NON-CONFORMANT) two terminals for that run
    --emit-web-only         (NON-CONFORMANT) push an inner_voice frame
    --bad-terminal-at N     (NON-CONFORMANT) terminal state "streaming"
"""

from __future__ import annotations

import argparse
import asyncio
import os
import secrets
import sys
import time

# Imported at module scope on purpose: this file uses
# `from __future__ import annotations`, so FastAPI resolves the endpoint's
# `ws: WebSocket` annotation as a string against the MODULE globals. Importing
# WebSocket inside build_app() instead makes it a local, FastAPI fails to
# resolve it, treats ws as a request parameter, and every websocket handshake
# is refused with HTTP 403.
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

ARGS = None
SCHEMA = None            # optional inbound validation, for our own hygiene

QUEUE_COALESCE_MAX_CHARS = 800   # engine.py:42, via brain-core.md section 1


def new_run_id() -> str:
    """'r' + 12 lowercase hex (engine.py:330-331)."""
    return "r" + secrets.token_hex(6)


REPLY_WORDS = (
    "[EMOTION:curious] Right ", "so ", "the short answer ", "is that ",
    "I would start ", "by looking ", "at the thing ", "closest to hand ",
    "and work outwards ", "from there. ", "That usually ", "settles it. ",
    "If it does not, ", "tell me ", "what changed ", "most recently ",
    "and we can ", "narrow it down ", "one step ", "at a time. ",
    "Either way ", "I am listening. ", "Let me know ", "how it goes. ",
)


class Run:
    def __init__(self, run_id: str, client_msg_id, text: str, index: int):
        self.run_id = run_id
        self.client_msg_id = client_msg_id
        self.text = text
        self.index = index
        self.aborted = False
        self.abort_reason = "user"
        self.task = None


class Session:
    """One socket. A hand-made single-flight slot plus a depth-1 queue."""

    def __init__(self, ws, session_id: str) -> None:
        self.ws = ws
        self.session_id = session_id
        self.seq = 0            # store sequence, for user_message.seq
        self.turn_index = 0     # 1-based, counts admitted chat.send frames
        self.active: Run | None = None
        self.queued = None      # (client_msg_id, text, enqueued_monotonic)
        self.closed = False

    async def send(self, frame: dict) -> None:
        if self.closed:
            return
        try:
            await self.ws.send_json(frame)
        except Exception:                                # noqa: BLE001
            self.closed = True

    # ---- converge push, app.py:349-373 ---------------------------------
    async def converge(self) -> None:
        if not ARGS.no_mood:
            await self.send({"type": "mood", "dominant": ARGS.mood_dominant,
                             "intensity": 0.62, "valence": 0.31,
                             "arousal": 0.44})
        await self.send({"type": "mute", "muted": False})
        await self.send({"type": "beeps", "enabled": True})
        if not ARGS.no_rest:
            await self.send({"type": "rest", "depth": 0.0, "resting": False,
                             "event": None, "reason": ""})
        if ARGS.emit_web_only:
            # deliberately non-conformant: hub.broadcast_web never puts this
            # on /robot (contract 4.13). Used to prove the client's A2 fires.
            await self.send({"type": "inner_voice", "run_id": new_run_id(),
                             "text": "this must never reach /robot"})

    # ---- admission -----------------------------------------------------
    async def on_send(self, frame: dict) -> None:
        text = frame.get("text") or ""
        cmid = frame.get("client_msg_id")
        if self.active is not None:
            if self.queued is None:
                self.queued = [cmid, text, time.monotonic()]
                print(f"  [mock] queued (depth-1 slot) cmid={cmid}")
            elif ARGS.queue_shape == "coalesce":
                # engine.py:390-407: join with ' / ', cap, keep the INCOMING
                # correlation id -- the earlier one is never acked.
                joined = (self.queued[1] + " / " + text)[
                    :QUEUE_COALESCE_MAX_CHARS]
                print(f"  [mock] coalesced into the queued slot; the earlier "
                      f"client_msg_id {self.queued[0]} is now unackable")
                self.queued = [cmid, joined, self.queued[2]]
            else:
                joined = (self.queued[1] + " / " + text)[
                    :QUEUE_COALESCE_MAX_CHARS]
                self.queued = [cmid, joined, self.queued[2]]
            return
        await self.start(cmid, text)

    async def start(self, cmid, text: str) -> None:
        self.turn_index += 1
        idx = self.turn_index
        if idx in ARGS.gate_drop_at:
            # app.py:397-407: dropped turn, null-run ack, no further frames
            await asyncio.sleep(ARGS.ack_delay)
            await self.send({"type": "user_message_ack",
                             "client_msg_id": cmid, "run_id": None})
            print(f"  [mock] turn {idx}: gate-dropped, null-run ack")
            await self.promote()
            return
        run = Run(new_run_id(), cmid, text, idx)
        self.active = run
        run.task = asyncio.ensure_future(self.drive(run))

    async def promote(self) -> None:
        if self.queued is None:
            return
        cmid, text, at = self.queued
        self.queued = None
        age = time.monotonic() - at
        if ARGS.queue_shape == "agecap" and age >= ARGS.queue_age_cap:
            # engine.py:1521-1531: the age-capped queued turn is minted a run
            # id, gets a terminal, and is NEVER acked (contract ambiguity 2).
            rid = new_run_id()
            print(f"  [mock] queued turn aged out at {age:.1f}s: terminal "
                  f"only, no ack, run_id={rid}")
            await self.send({"type": "run_state", "run_id": rid,
                             "state": "aborted", "reason": "queue-age-cap"})
            return
        await self.start(cmid, text)

    # ---- one run -------------------------------------------------------
    async def drive(self, run: Run) -> None:
        try:
            await asyncio.sleep(ARGS.ack_delay)
            await self.send({"type": "user_message_ack",
                             "client_msg_id": run.client_msg_id,
                             "run_id": run.run_id})
            if run.text:
                self.seq += 1
                await self.send({"type": "user_message", "run_id": run.run_id,
                                 "text": run.text, "speaker": "speaker_0",
                                 "label": "ryan", "seq": self.seq,
                                 "via": "voice", "trigger": "voice",
                                 "client_msg_id": run.client_msg_id})

            state, reason = "final", ""
            if run.index in ARGS.silent_at:
                state, reason = "silent", ""
            elif run.index in ARGS.error_at:
                state = "error"
                reason = "mock: injected provider error"
            else:
                await asyncio.sleep(ARGS.first_delta_delay)
                for seq in range(ARGS.deltas):
                    if run.aborted:
                        break
                    await self.send({"type": "assistant_delta",
                                     "run_id": run.run_id, "seq": seq,
                                     "text": REPLY_WORDS[
                                         seq % len(REPLY_WORDS)]})
                    if seq + 1 < ARGS.deltas:
                        await asyncio.sleep(ARGS.delta_interval)
            if run.aborted:
                state, reason = "aborted", run.abort_reason
            if run.index in ARGS.bad_terminal_at:
                state = "streaming"      # NON-CONFORMANT: not a terminal
            await self.send({"type": "run_state", "run_id": run.run_id,
                             "state": state, "reason": reason})
            if run.index in ARGS.extra_terminal_at:
                # NON-CONFORMANT: a second terminal for the same run
                await self.send({"type": "run_state", "run_id": run.run_id,
                                 "state": "final", "reason": "mock: duplicate"})
            for k in range(ARGS.late_deltas):
                # NON-CONFORMANT: abort is authoritative (contract invariant 5)
                await asyncio.sleep(0.05)
                await self.send({"type": "assistant_delta",
                                 "run_id": run.run_id,
                                 "seq": ARGS.deltas + k,
                                 "text": "late "})
        except asyncio.CancelledError:
            raise
        except Exception as exc:                          # noqa: BLE001
            print(f"  [mock] drive crashed: {exc}", file=sys.stderr)
        finally:
            self.active = None
            await self.promote()

    async def on_abort(self, frame: dict) -> None:
        rid = frame.get("run_id")
        run = self.active
        if run is None:
            return                       # idempotent no-op (engine.py:1367-73)
        if rid is not None and rid != run.run_id:
            return                       # not the active run: silent no-op
        run.aborted = True
        run.abort_reason = frame.get("reason") or "user"
        print(f"  [mock] abort {run.run_id} reason={run.abort_reason!r}")

    async def on_bind(self, frame: dict) -> None:
        spk, lab = frame.get("speaker"), frame.get("label")
        if not spk or not lab:
            return
        await self.send({"type": "speaker_relabel", "speaker": spk,
                         "label": lab, "seq_floor": self.seq})


def build_app():
    app = FastAPI(title="mock /robot (NOT THE BRAIN)")

    @app.websocket("/robot")
    async def robot(ws: WebSocket):                       # noqa: ANN202
        await ws.accept()
        sid = ws.query_params.get("session", "reachy")
        sess = Session(ws, sid)
        print(f"[mock] connect session={sid!r} from "
              f"{ws.client.host if ws.client else '?'}")
        await sess.converge()
        try:
            while True:
                frame = await ws.receive_json()
                if SCHEMA is not None:
                    res = SCHEMA.check(frame, "out")   # 'out' == inbound side
                    if not res["valid"]:
                        print(f"  [mock] INBOUND frame failed the schema: "
                              f"{res['errors']}", file=sys.stderr)
                t = frame.get("type")
                if t == "chat.send":
                    await sess.on_send(frame)
                elif t == "chat.abort":
                    await sess.on_abort(frame)
                elif t == "chat.overheard":
                    pass                 # stored on the brain; no reply frame
                elif t == "chat.bind":
                    await sess.on_bind(frame)
                # unknown types fall through with no effect (invariant 12)
        except WebSocketDisconnect:
            pass
        except Exception as exc:                          # noqa: BLE001
            print(f"[mock] receive loop ended: {exc}")
        finally:
            sess.closed = True
            if sess.active and sess.active.task:
                sess.active.task.cancel()
            print(f"[mock] disconnect session={sid!r}")

    return app


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        description="mock /robot server -- NOT THE BRAIN; only for "
                    "validating bench/08/conformance_client.py")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=18899)
    p.add_argument("--deltas", type=int, default=8)
    p.add_argument("--delta-interval", type=float, default=0.1)
    p.add_argument("--ack-delay", type=float, default=0.05)
    p.add_argument("--first-delta-delay", type=float, default=0.30)
    p.add_argument("--no-mood", action="store_true")
    p.add_argument("--no-rest", action="store_true")
    p.add_argument("--mood-dominant", default="curious")
    p.add_argument("--queue-shape", choices=("promote", "coalesce", "agecap"),
                   default="promote")
    p.add_argument("--queue-age-cap", type=float, default=30.0)
    p.add_argument("--gate-drop-at", type=int, action="append", default=[])
    p.add_argument("--silent-at", type=int, action="append", default=[])
    p.add_argument("--error-at", type=int, action="append", default=[])
    p.add_argument("--late-deltas", type=int, default=0,
                   help="NON-CONFORMANT: deltas emitted after the terminal")
    p.add_argument("--extra-terminal-at", type=int, action="append",
                   default=[], help="NON-CONFORMANT: two terminals for a run")
    p.add_argument("--emit-web-only", action="store_true",
                   help="NON-CONFORMANT: push an inner_voice frame")
    p.add_argument("--bad-terminal-at", type=int, action="append", default=[],
                   help="NON-CONFORMANT: terminal state 'streaming'")
    p.add_argument("--schema", default=None,
                   help="validate inbound frames too (path to "
                        "body-protocol-v1.schema.json)")
    return p.parse_args(argv)


def main(argv=None) -> int:
    global ARGS, SCHEMA
    ARGS = parse_args(argv)
    if ARGS.schema:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from conformance_client import Schema
        SCHEMA = Schema(ARGS.schema)
    import uvicorn
    print("=" * 70)
    print("  mock_robot_server.py -- THIS IS NOT THE BRAIN.")
    print("  A scripted, schema-valid /robot server whose only purpose is to")
    print("  validate bench/08/conformance_client.py. No number from it is a")
    print("  measurement; nothing from it belongs in docs/results/.")
    print("=" * 70)
    print(f"  ws://{ARGS.host}:{ARGS.port}/robot?session=reachy   "
          f"deltas={ARGS.deltas} every {ARGS.delta_interval:g}s, "
          f"queue-shape={ARGS.queue_shape}")
    uvicorn.run(build_app(), host=ARGS.host, port=ARGS.port,
                log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
