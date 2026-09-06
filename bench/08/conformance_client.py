#!/usr/bin/env python3
"""Body protocol v1 conformance client (task 08 Part E, gx10-1).

A `websockets` client that connects to the brain's `/robot` socket exactly as
the Reachy CM4 app does, validates every frame it receives against
`docs/contracts/body-protocol-v1.schema.json`, and drives twenty text turns
while the task 03 ambient load runs on the tiers.

    docs/tasks/08-brain-slice-1.md          Part E and the acceptance list
    docs/contracts/body-protocol-v1.md      the protocol
    docs/contracts/body-protocol-v1.schema.json
    docs/rules/brain-core.md                queue, coalesce, age cap, watchdog

HOW THE SCHEMA DISCRIMINATES A FRAME
------------------------------------
Two levels, both on the `type` field; there is no `discriminator` keyword and
no `if/then`.

  1. The document root is `oneOf: [#/$defs/inbound, #/$defs/outbound]`. Each
     of those two objects carries `properties.type.enum` listing exactly the
     frame types that travel in that direction, so a frame matches the
     direction whose enum contains its `type` and fails the other. That is
     what makes the root `oneOf` resolve to exactly one branch.
  2. Inside a direction, `oneOf` lists one `$ref` per frame, and each frame
     definition pins `properties.type` to a `const`. The `const` is the
     discriminator that selects the single frame schema.

Consequences this client relies on:

  * `$defs` is keyed by the frame type name itself (`chat.send`,
     `assistant_delta`, ...), so `#/$defs/<type>` is the per-type schema.
  * `additionalProperties` is true everywhere and `required` is `["type"]`
     alone on almost every frame (`chat.bind` also requires `speaker` and
     `label`), because both real parsers read every field with `.get`. So
     schema validity is a weak statement; the strong per-frame statement is
     the non-standard `x-emitter-required` list, which records the fields the
     brain always sets. This client checks both and reports them separately:
     `schema_failures` (the acceptance criterion) and
     `emitter_required_missing`.
  * `inner_voice` and `iv_proposal` have `$defs` entries but are NOT in the
     outbound enum: they are web-only and must never reach `/robot`. A frame
     of either type therefore fails root validation, which is exactly the
     assertion the contract asks for (section 4.13).

WHAT THIS CLIENT ASSERTS   (each one lands in summary.json -> assertions)
------------------------------------------------------------------------
  A1  every received frame validates against the schema (root + per-type)
  A2  no web-only frame type (inner_voice, iv_proposal) on /robot
  A3  the connect-time converge push arrives before any turn frame, in the
      contract's order (mood?, mute, beeps, rest?), with mute and beeps
      always present
  A4  every non-null ack run_id matches ^r[0-9a-f]{12}$
  A5  the ack for a run precedes every assistant_delta and the run_state of
      that run (per-run FIFO ordering)
  A6  exactly one terminal run_state per run_id
  A7  assistant_delta.seq starts at 0 per run and increments by one
  A8  no assistant_delta for a run after that run's terminal (abort is
      authoritative; any late delta is recorded with the run id it carries)
  A9  every terminal state is one of final / silent / aborted / error
  A10 a `silent` terminal implies zero deltas for that run
  A11 the aborted turn's run terminates with state `aborted`
  A12 every ack echoes the client_msg_id we sent
  A13 every acked run_id reached a terminal before the client stopped
  A14 every frame we send is itself schema-valid (inbound side)
  A15 chat.overheard produces no ack, no run and no reply frame  (only when
      --overheard-at is given; skipped otherwise)
  A16 chat.bind is answered with a speaker_relabel  (only when --bind-at is
      given; skipped otherwise)

OUTPUTS  (--out DIR)
--------------------
  frames.jsonl   every frame, both directions, with wall time, seconds since
                 connect, the validation result and the emitter-required check
  turns.jsonl    one record per chat.send: send wall, ack, every delta, TTFT,
                 the terminal, totals, and the notes for the abort and the
                 queued send
  summary.json   config, converge push, TTFT p50/p95, total p50, terminal
                 count per run, ack shapes seen, schema failures, assertions
  summary.txt    the same, rendered

Ctrl-C is graceful: the schedule stops, in-flight runs are given
--drain-timeout seconds to terminate, and everything collected so far is
written.

Usage
-----
    uv run python bench/08/conformance_client.py --port 18800 \\
        --turns 20 --period 30 --abort-at 7 --queued-send-at 13 \\
        --out bench/08/runs/partE/conformance

    # against bench/08/mock_robot_server.py, which is NOT the brain:
    uv run python bench/08/conformance_client.py --port 18899 --turns 3 \\
        --period 6 --abort-at 2 --queued-send-at 3 --out /tmp/mockcheck
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import random
import re
import signal
import sys
import time
import uuid
from datetime import UTC, datetime

RUN_ID_RE = re.compile(r"^r[0-9a-f]{12}$")

# The connect-time converge push, in the order app.py:349-373 queues it.
# mood and rest are conditional; mute and beeps are unconditional.
CONVERGE_ORDER = ("mood", "mute", "beeps", "rest")
CONVERGE_ALWAYS = ("mute", "beeps")
# Never on /robot (contract 4.13, hub.py:85-96).
WEB_ONLY_TYPES = ("inner_voice", "iv_proposal")
TERMINAL_STATES = ("final", "silent", "aborted", "error")

# 20-40 word user texts are built from these fragments with a seeded RNG, so
# the same --seed reproduces the same twenty turns on any box.
OPENERS = [
    "hey reachy", "reachy", "ok reachy", "hi there reachy", "reachy listen",
    "so reachy", "quick one reachy", "reachy quick question",
]
BODIES = [
    "I have been trying to work out why the bench in the hallway keeps drifting"
    " out of alignment every time somebody leans on it",
    "can you tell me what you remember about the conversation we had yesterday"
    " evening when the neighbours were over and the music was loud",
    "there is a box of cables on the desk behind you and I cannot remember"
    " which of them goes to the little display on the shelf",
    "I am thinking about moving the plant off the windowsill because the"
    " afternoon light has been scorching the leaves on one side",
    "explain in plain language how you decide when to answer somebody and when"
    " to stay quiet while other people are talking in the room",
    "the coffee machine has started making a noise it did not make last month"
    " and I would like to work out whether that matters",
    "what would you do differently if you had to introduce yourself to a room"
    " of people who had never met a robot before today",
    "I keep forgetting to water the herbs on the counter and I want a way of"
    " remembering that does not involve another phone notification",
    "describe what you think is happening in the room right now from what you"
    " can hear rather than from anything you can see",
    "there is a draught coming from somewhere near the door and I have been"
    " unable to find it with the back of my hand",
]
TAILS = [
    "what do you think", "any ideas", "how would you approach that",
    "take your time", "just thinking out loud here", "does that make sense",
    "tell me what you would try first", "no rush", "curious what you say",
]


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, UTC).astimezone().isoformat(
        timespec="milliseconds")


def pct(vals, q: float):
    """Linear-interpolated percentile; None for an empty list. Same function
    as bench/03/loadgen.py:1003 so the numbers are comparable."""
    s = sorted(v for v in vals if v is not None)
    if not s:
        return None
    if len(s) == 1:
        return round(float(s[0]), 6)
    k = (len(s) - 1) * q
    f, c = math.floor(k), math.ceil(k)
    if f == c:
        return round(float(s[int(k)]), 6)
    return round(s[f] * (c - k) + s[c] * (k - f), 6)


def make_text(rng: random.Random) -> str:
    """A 20-40 word user utterance. Words are counted, not guessed: fragments
    are added until the count is in range, then trimmed if it overshoots."""
    parts = [rng.choice(OPENERS), rng.choice(BODIES)]
    if rng.random() < 0.7:
        parts.append(rng.choice(TAILS))
    words = " ".join(parts).split()
    while len(words) < 20:
        words += rng.choice(TAILS).split()
    if len(words) > 40:
        words = words[:40]
    return " ".join(words)


# --------------------------------------------------------------------------
# schema
# --------------------------------------------------------------------------

class Schema:
    """The contract schema, compiled once: a root validator (which resolves
    the direction through the two `type` enums) and one validator per frame
    type (which resolves the frame through its `type` const)."""

    def __init__(self, path: str) -> None:
        import jsonschema

        with open(path, encoding="utf-8") as fh:
            self.doc = json.load(fh)
        self.path = os.path.abspath(path)
        self.defs = self.doc["$defs"]
        cls = jsonschema.validators.validator_for(self.doc)
        cls.check_schema(self.doc)
        self.root = cls(self.doc)

        self.inbound_types = tuple(
            self.defs["inbound"]["properties"]["type"]["enum"])
        self.outbound_types = tuple(
            self.defs["outbound"]["properties"]["type"]["enum"])

        # every $defs entry that pins properties.type.const IS a frame; its
        # key is the frame type name, which is how the discriminator works.
        self.per_type = {}
        self.emitter_required = {}
        for name, sub in self.defs.items():
            const = (sub.get("properties", {}).get("type", {}) or {}).get(
                "const")
            if const is None:
                continue
            assert const == name, f"$defs key {name!r} != type const {const!r}"
            frame_schema = {
                "$schema": self.doc["$schema"],
                "$id": self.doc["$id"] + f"#frame-{name}",
                "$defs": self.defs,
                "$ref": f"#/$defs/{name}",
            }
            self.per_type[name] = cls(frame_schema)
            self.emitter_required[name] = tuple(
                sub.get("x-emitter-required") or ())

    @staticmethod
    def _fmt(err) -> str:
        where = err.json_path if hasattr(err, "json_path") else "$"
        return f"{where}: {err.message}"

    def check(self, frame, direction: str) -> dict:
        """-> {valid, errors, frame_type, known_type, emitter_required_missing,
        web_only}. `direction` is 'in' (brain -> us) or 'out' (us -> brain)."""
        out = {
            "frame_type": None,
            "known_type": False,
            "valid": False,
            "errors": [],
            "emitter_required_missing": [],
            "web_only": False,
        }
        if not isinstance(frame, dict):
            out["errors"] = ["$: frame is not a JSON object"]
            return out
        ftype = frame.get("type")
        out["frame_type"] = ftype if isinstance(ftype, str) else repr(ftype)

        # level 1: the document root, which picks the direction by enum. Its
        # own message is the useless "not valid under any of the given
        # schemas", so report the deepest sub-error jsonschema can pick.
        import jsonschema.exceptions

        root_errs = list(self.root.iter_errors(frame))
        errs = []
        if root_errs:
            bm = jsonschema.exceptions.best_match(root_errs)
            errs.append("root " + self._fmt(bm if bm is not None
                                            else root_errs[0]))

        # the direction the frame should be in
        want = self.outbound_types if direction == "in" else self.inbound_types
        if isinstance(ftype, str) and ftype in WEB_ONLY_TYPES:
            out["web_only"] = True
            errs.append(f"$.type: {ftype!r} is web-only and must never appear "
                        f"on /robot (contract 4.13)")
        elif not isinstance(ftype, str) or ftype not in want:
            errs.append(f"$.type: {out['frame_type']} is not in the "
                        f"{'outbound' if direction == 'in' else 'inbound'} "
                        f"enum {list(want)}")

        # level 2: the per-type schema, selected by the type const
        if isinstance(ftype, str) and ftype in self.per_type:
            out["known_type"] = True
            errs += [self._fmt(e)
                     for e in self.per_type[ftype].iter_errors(frame)]
            if direction == "in":
                out["emitter_required_missing"] = [
                    k for k in self.emitter_required[ftype] if k not in frame]

        out["errors"] = errs
        out["valid"] = not errs
        return out


# --------------------------------------------------------------------------
# per-run and per-turn bookkeeping
# --------------------------------------------------------------------------

class RunState:
    def __init__(self, run_id: str, t: float, acked: bool) -> None:
        self.run_id = run_id
        self.first_seen_t = t
        self.acked_t = t if acked else None
        self.acked = acked
        self.user_message = None
        self.deltas: list[dict] = []
        self.late_deltas: list[dict] = []
        self.terminals: list[dict] = []
        self.tool_calls: list[dict] = []
        self.delta_cond = asyncio.Condition()
        self.terminal_ev = asyncio.Event()
        # ordering violations noticed as they happen
        self.delta_before_ack = 0
        self.terminal_before_ack = 0
        self.seq_violations: list[str] = []

    @property
    def terminal(self):
        return self.terminals[0] if self.terminals else None

    async def wait_deltas(self, n: int, timeout: float) -> bool:
        """True once at least n deltas have arrived; False on terminal first
        or on timeout."""
        deadline = time.monotonic() + timeout
        while True:
            async with self.delta_cond:
                if len(self.deltas) >= n:
                    return True
                if self.terminal_ev.is_set():
                    return False
                left = deadline - time.monotonic()
                if left <= 0:
                    return False
                try:
                    await asyncio.wait_for(self.delta_cond.wait(), left)
                except TimeoutError:
                    return False

    async def wait_terminal(self, timeout: float) -> bool:
        try:
            await asyncio.wait_for(self.terminal_ev.wait(), timeout)
            return True
        except TimeoutError:
            return False


class Turn:
    """One chat.send and everything that came back for it."""

    def __init__(self, index: int, role: str, client_msg_id: str, text: str,
                 parent=None) -> None:
        self.index = index
        self.role = role              # normal | abort | queued | queued-second
        self.client_msg_id = client_msg_id
        self.text = text
        self.parent = parent          # turn index this second send rode on
        self.sent_wall = None
        self.sent_t = None
        self.sent_while_active = []   # run ids not yet terminal when we sent
        self.ack = None               # {wall, t, dt, shape, client_msg_id,
                                      #  run_id}
        self.ack_shape = None
        self.run_id = None
        self.ttft_s = None
        self.total_s = None
        self.deltas = []
        self.late_deltas = []
        self.terminal = None
        self.terminal_count = 0
        self.abort_sent = None
        self.notes: list[str] = []

    def to_json(self) -> dict:
        return {
            "turn": self.index,
            "role": self.role,
            "parent_turn": self.parent,
            "client_msg_id": self.client_msg_id,
            "text": self.text,
            "text_words": len(self.text.split()),
            "sent_wall": iso(self.sent_wall) if self.sent_wall else None,
            "sent_t": round(self.sent_t, 6) if self.sent_t is not None else None,
            "sent_while_runs_active": self.sent_while_active,
            "ack": self.ack,
            "ack_shape": self.ack_shape,
            "run_id": self.run_id,
            "ttft_s": self.ttft_s,
            "total_s": self.total_s,
            "n_deltas": len(self.deltas),
            "deltas": self.deltas,
            "late_deltas": self.late_deltas,
            "terminal": self.terminal,
            "terminal_count": self.terminal_count,
            "abort_sent": self.abort_sent,
            "notes": self.notes,
        }


# --------------------------------------------------------------------------
# the client
# --------------------------------------------------------------------------

class ConformanceClient:
    def __init__(self, args, schema: Schema) -> None:
        self.args = args
        self.schema = schema
        self.out = os.path.abspath(args.out) if args.out else None
        self.frames_fp = None
        self.ws = None
        self.stop = asyncio.Event()
        self.t0 = 0.0
        self.started_wall = time.time()
        self.ended_wall = self.started_wall
        self.frames_in = 0
        self.frames_out = 0
        self.schema_failures: list[dict] = []
        self.emitter_missing: list[dict] = []
        self.converge: list[dict] = []       # frames before the first send
        self.converge_closed = False
        self.ambient_after: list[dict] = []  # non-turn frames afterwards
        self.unknown_types: list[dict] = []
        self.non_json: list[dict] = []
        self.runs: dict[str, RunState] = {}
        self.pending_acks: dict[str, asyncio.Future] = {}
        self.turns: list[Turn] = []
        self.first_send_t = None
        # the queued-second finishers, which outlive the turn that spawned
        # them: drain() must wait for these or their acks are never scored
        self.bg_tasks: set = set()
        # the two inbound frames that produce no run: chat.overheard (no ack,
        # no run, no reply frame) and chat.bind (a speaker_relabel broadcast)
        self.overheard_sent: list = []
        self.bind_sent: list = []
        self.relabels: list = []

    # ---- io ------------------------------------------------------------
    def log_frame(self, direction: str, frame, raw: str, res: dict,
                  wall: float) -> None:
        rec = {
            "wall": iso(wall),
            "t": round(wall - self.started_wall, 6) if self.t0 else 0.0,
            "dir": direction,
            "type": res["frame_type"],
            "valid": res["valid"],
            "errors": res["errors"],
            "emitter_required_missing": res["emitter_required_missing"],
            "frame": frame if frame is not None else raw,
        }
        if self.frames_fp:
            self.frames_fp.write(json.dumps(rec, ensure_ascii=False) + "\n")
            self.frames_fp.flush()
        if not res["valid"]:
            self.schema_failures.append(
                {"wall": rec["wall"], "dir": direction,
                 "type": res["frame_type"], "errors": res["errors"],
                 "frame": rec["frame"]})
        if res["emitter_required_missing"]:
            self.emitter_missing.append(
                {"wall": rec["wall"], "type": res["frame_type"],
                 "missing": res["emitter_required_missing"]})

    async def send(self, frame: dict) -> None:
        raw = json.dumps(frame, ensure_ascii=False)
        res = self.schema.check(frame, "out")
        wall = time.time()
        await self.ws.send(raw)
        self.frames_out += 1
        self.log_frame("out", frame, raw, res, wall)

    # ---- receive -------------------------------------------------------
    def _run(self, run_id: str, t: float, acked: bool = False) -> RunState:
        r = self.runs.get(run_id)
        if r is None:
            r = RunState(run_id, t, acked)
            self.runs[run_id] = r
        elif acked and not r.acked:
            r.acked, r.acked_t = True, t
        return r

    async def reader(self) -> None:
        import websockets

        try:
            async for raw in self.ws:
                wall = time.time()
                t = wall - self.started_wall
                try:
                    frame = json.loads(raw)
                except Exception as exc:               # noqa: BLE001
                    self.non_json.append({"wall": iso(wall),
                                          "error": str(exc),
                                          "raw": str(raw)[:400]})
                    self.log_frame("in", None, str(raw),
                                   {"frame_type": None, "known_type": False,
                                    "valid": False,
                                    "errors": [f"$: not JSON: {exc}"],
                                    "emitter_required_missing": [],
                                    "web_only": False}, wall)
                    continue
                res = self.schema.check(frame, "in")
                self.frames_in += 1
                self.log_frame("in", frame, raw, res, wall)
                if not res["known_type"]:
                    self.unknown_types.append(
                        {"wall": iso(wall), "type": res["frame_type"]})
                await self.dispatch(frame, res, wall, t)
        except websockets.exceptions.ConnectionClosed as exc:
            self.notes_closed = f"connection closed: {exc}"
        finally:
            # unblock anything waiting on an ack that will never come
            for fut in self.pending_acks.values():
                if not fut.done():
                    fut.set_result(None)

    async def dispatch(self, frame: dict, res: dict, wall: float,
                       t: float) -> None:
        ftype = frame.get("type")

        if ftype == "user_message_ack":
            cmid = frame.get("client_msg_id")
            rid = frame.get("run_id")
            if isinstance(rid, str):
                self._run(rid, t, acked=True)
            fut = self.pending_acks.pop(cmid, None) if cmid is not None else None
            if fut is None:
                # an ack we never asked for: web turn, or a correlation id we
                # already gave up on. Record it, do not fail on it.
                self.ambient_after.append(
                    {"wall": iso(wall), "t": round(t, 6), "frame": frame,
                     "note": "ack with an unknown client_msg_id"})
            elif not fut.done():
                fut.set_result({"wall": iso(wall), "t": round(t, 6),
                                "client_msg_id": cmid, "run_id": rid,
                                "frame": frame})
            return

        if ftype == "user_message":
            rid = frame.get("run_id")
            if isinstance(rid, str):
                self._run(rid, t).user_message = frame
            return

        if ftype == "assistant_delta":
            rid = frame.get("run_id")
            if not isinstance(rid, str):
                return
            run = self._run(rid, t)
            d = {"seq": frame.get("seq"), "t": round(t, 6),
                 "wall": iso(wall), "chars": len(frame.get("text") or "")}
            async with run.delta_cond:
                if run.terminals:
                    d["after_terminal"] = True
                    run.late_deltas.append(d)
                else:
                    if not run.acked:
                        run.delta_before_ack += 1
                    want = len(run.deltas)
                    if frame.get("seq") != want:
                        run.seq_violations.append(
                            f"delta {len(run.deltas)}: seq="
                            f"{frame.get('seq')!r}, expected {want}")
                    run.deltas.append(d)
                run.delta_cond.notify_all()
            return

        if ftype == "tool_call":
            rid = frame.get("run_id")
            if isinstance(rid, str):
                self._run(rid, t).tool_calls.append(
                    {"t": round(t, 6), "name": frame.get("name")})
            return

        if ftype == "run_state":
            rid = frame.get("run_id")
            if not isinstance(rid, str):
                self.ambient_after.append(
                    {"wall": iso(wall), "t": round(t, 6), "frame": frame,
                     "note": "run_state with a non-string run_id"})
                return
            run = self._run(rid, t)
            if not run.acked:
                run.terminal_before_ack += 1
            run.terminals.append({"wall": iso(wall), "t": round(t, 6),
                                  "state": frame.get("state"),
                                  "reason": frame.get("reason"),
                                  "frame": frame})
            run.terminal_ev.set()
            async with run.delta_cond:
                run.delta_cond.notify_all()
            return

        if ftype == "speaker_relabel":
            self.relabels.append({"t": round(t, 6), "frame": frame})

        # everything else is ambient state (mood / mute / beeps / rest /
        # speaker_relabel / session_reset / wake) or an unknown type
        rec = {"wall": iso(wall), "t": round(t, 6), "frame": frame}
        if not self.converge_closed:
            self.converge.append(rec)
        else:
            self.ambient_after.append(rec)

    # ---- turns ---------------------------------------------------------
    async def send_chat(self, turn: Turn) -> None:
        turn.sent_while_active = [rid for rid, r in self.runs.items()
                                  if not r.terminals]
        fut = asyncio.get_running_loop().create_future()
        self.pending_acks[turn.client_msg_id] = fut
        turn.sent_wall = time.time()
        turn.sent_t = turn.sent_wall - self.started_wall
        await self.send({
            "type": "chat.send",
            "text": turn.text,
            "speaker": self.args.speaker,
            "speaker_epoch": self.args.speaker_epoch,
            "client_msg_id": turn.client_msg_id,
        })
        turn._ack_future = fut

    async def await_ack(self, turn: Turn) -> None:
        fut = turn._ack_future
        try:
            ack = await asyncio.wait_for(asyncio.shield(fut),
                                         self.args.ack_timeout)
        except TimeoutError:
            self.pending_acks.pop(turn.client_msg_id, None)
            turn.ack, turn.ack_shape = None, "no-ack"
            turn.notes.append(
                f"no user_message_ack within {self.args.ack_timeout:g}s "
                f"(contract ambiguity 2: a coalesced send loses its earlier "
                f"correlation id, and an age-capped queued turn is never "
                f"acked at all)")
            return
        if ack is None:
            turn.ack, turn.ack_shape = None, "no-ack-connection-closed"
            turn.notes.append("connection closed before the ack")
            return
        turn.ack = {k: ack[k] for k in ("wall", "t", "client_msg_id", "run_id")}
        turn.ack["dt_s"] = round(ack["t"] - turn.sent_t, 6)
        if ack["client_msg_id"] != turn.client_msg_id:
            turn.notes.append(
                f"ack client_msg_id {ack['client_msg_id']!r} != sent "
                f"{turn.client_msg_id!r}")
        rid = ack["run_id"]
        if rid is None:
            turn.ack_shape = "null-run-ack"
            turn.notes.append("gate-dropped: null run_id, no run, no terminal "
                              "(contract 4.1)")
            return
        turn.run_id = rid
        if not RUN_ID_RE.match(str(rid)):
            turn.notes.append(f"run_id {rid!r} does not match ^r[0-9a-f]{{12}}$")
        turn.ack_shape = "acked-with-run-id"

    async def finish_turn(self, turn: Turn) -> None:
        """Wait for the run's terminal and fold the run's frames into the
        turn record."""
        if turn.run_id is None:
            return
        run = self.runs.get(turn.run_id)
        if run is None:
            turn.notes.append("acked run_id never produced a frame")
            return
        got = await run.wait_terminal(self.args.run_timeout)
        if not got:
            turn.notes.append(
                f"no terminal run_state within {self.args.run_timeout:g}s of "
                f"the send")
        self.fold(turn, run)

    def fold(self, turn: Turn, run: RunState) -> None:
        turn.deltas = run.deltas
        turn.late_deltas = [dict(d, run_id=run.run_id) for d in run.late_deltas]
        turn.terminal_count = len(run.terminals)
        if run.deltas:
            turn.ttft_s = round(run.deltas[0]["t"] - turn.sent_t, 6)
        if run.terminals:
            t0 = run.terminals[0]
            turn.terminal = {k: t0[k] for k in ("wall", "t", "state", "reason")}
            turn.total_s = round(t0["t"] - turn.sent_t, 6)
        if run.seq_violations:
            turn.notes += run.seq_violations
        if run.delta_before_ack:
            turn.notes.append(f"{run.delta_before_ack} delta(s) arrived before "
                              f"the ack for this run")
        if run.terminal_before_ack:
            turn.notes.append("the terminal arrived before the ack for this "
                              "run")

    async def run_turn(self, index: int, role: str, rng_seed: int) -> None:
        rng = random.Random(rng_seed)
        turn = Turn(index, role, uuid.uuid4().hex, make_text(rng))
        self.turns.append(turn)
        await self.send_chat(turn)
        await self.await_ack(turn)
        if turn.run_id is None:
            return
        run = self.runs[turn.run_id]

        if role == "abort":
            n = self.args.abort_after_deltas
            ok = await run.wait_deltas(n, self.args.abort_wait)
            if not ok:
                turn.notes.append(
                    f"abort turn: fewer than {n} deltas within "
                    f"{self.args.abort_wait:g}s; aborting anyway at "
                    f"{len(run.deltas)} delta(s)")
            turn.abort_sent = {
                "wall": iso(time.time()),
                "t": round(time.time() - self.started_wall, 6),
                "after_deltas": len(run.deltas),
                "reason": self.args.abort_reason,
            }
            await self.send({"type": "chat.abort", "run_id": turn.run_id,
                             "reason": self.args.abort_reason})

        elif role == "queued":
            # let the run start streaming, then send a second chat.send into
            # the depth-1 queue (brain-core.md section 1)
            ok = await run.wait_deltas(1, self.args.abort_wait)
            if not ok:
                turn.notes.append(
                    "queued turn: no delta before the second send; the second "
                    "send may not have landed during streaming")
            for j in range(self.args.queued_send_count):
                sub = Turn(index, "queued-second", uuid.uuid4().hex,
                           make_text(random.Random(rng_seed + 9001 + j)),
                           parent=index)
                self.turns.append(sub)
                await self.send_chat(sub)
                bg = asyncio.ensure_future(self.finish_queued(sub, turn))
                self.bg_tasks.add(bg)
                bg.add_done_callback(self.bg_tasks.discard)
                if j + 1 < self.args.queued_send_count:
                    await asyncio.sleep(self.args.queued_send_gap)

        if index in set(self.args.overheard_at or ()):
            await run.wait_deltas(1, self.args.abort_wait)
            n_runs = len(self.runs)
            self.overheard_sent.append(
                {"turn": index, "t": round(time.monotonic() - self.t0, 6),
                 "runs_before": n_runs})
            await self.send({"type": "chat.overheard",
                             "text": "did you feed the cat",
                             "speaker": "speaker_2",
                             "speaker_epoch": self.args.speaker_epoch})
            turn.notes.append("chat.overheard sent mid-run: it must produce "
                              "no ack, no run and no reply frame")

        await self.finish_turn(turn)

        if index in set(self.args.bind_at or ()):
            before = len(self.relabels)
            self.bind_sent.append(
                {"turn": index, "t": round(time.monotonic() - self.t0, 6),
                 "relabels_before": before})
            await self.send({"type": "chat.bind", "speaker": self.args.speaker,
                             "label": "ryan", "confidence": 0.9})
            for _ in range(int(self.args.bind_wait * 20)):
                if len(self.relabels) > before:
                    break
                await asyncio.sleep(0.05)
            turn.notes.append(
                f"chat.bind sent; speaker_relabel "
                f"{'received' if len(self.relabels) > before else 'NOT received'}")

    async def finish_queued(self, sub: Turn, primary: Turn) -> None:
        """The second send of a queued pair. Which ack shape arrives is the
        measurement (brain-core.md section 1, contract ambiguity 2)."""
        await self.await_ack(sub)
        primary_run = self.runs.get(primary.run_id)
        if sub.ack_shape == "acked-with-run-id":
            if primary_run is not None and not primary_run.terminals:
                sub.ack_shape = "acked-while-primary-still-running"
                sub.notes.append(
                    "the second send was acked before the first run's "
                    "terminal: single-flight would be violated")
            else:
                sub.ack_shape = "acked-on-promotion"
                sub.notes.append(
                    "queued, then acked when the first run terminated: the "
                    "'acked on promotion' shape")
        await self.finish_turn(sub)

    # ---- schedule ------------------------------------------------------
    async def _sleep_until(self, due: float) -> bool:
        wait = due - time.monotonic()
        if wait > 0:
            try:
                await asyncio.wait_for(self.stop.wait(), timeout=wait)
                return False
            except TimeoutError:
                pass
        return not self.stop.is_set()

    async def schedule(self) -> None:
        """Fire k is due at t0 + k*period, as the Pi's cadence would be; a
        slow run never shifts the next fire."""
        aborts = set(self.args.abort_at or ())
        queued = set(self.args.queued_send_at or ())
        tasks: set = set()
        for k in range(self.args.turns):
            index = k + 1
            if not await self._sleep_until(self.t0 + k * self.args.period):
                break
            role = ("abort" if index in aborts
                    else "queued" if index in queued else "normal")
            if index in aborts and index in queued:
                role = "abort"          # abort wins; they are separate turns
            t = asyncio.ensure_future(
                self.run_turn(index, role, self.args.seed * 1000 + index))
            tasks.add(t)
            t.add_done_callback(tasks.discard)
            print(f"  turn {index:>3}/{self.args.turns}  role={role:<8} "
                  f"t={time.monotonic() - self.t0:7.1f}s", flush=True)
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def drain(self) -> None:
        """Give in-flight runs a last chance to terminate, and watch for a
        late delta after a terminal. Three things have to settle, not one: a
        run promoted out of the queue may not exist yet when drain starts, an
        ack we are still waiting for may never come (the age-cap and coalesce
        shapes), and the queued-second finisher tasks outlive their turn."""
        deadline = time.monotonic() + self.args.drain_timeout
        while time.monotonic() < deadline:
            busy = ([r for r in self.runs.values() if not r.terminals]
                    or list(self.pending_acks)
                    or [t for t in self.bg_tasks if not t.done()])
            if not busy:
                break
            await asyncio.sleep(0.25)
        # a late delta can only be seen after the terminal, so hold the socket
        # open a little past the last terminal
        await asyncio.sleep(min(self.args.late_delta_window,
                                self.args.drain_timeout))

    # ---- run -----------------------------------------------------------
    async def go(self) -> int:
        import websockets

        url = self.args.url or (
            f"ws://{self.args.host}:{self.args.port}/robot"
            f"?session={self.args.session}")
        headers = {}
        if self.args.token:
            headers["Authorization"] = f"Bearer {self.args.token}"

        if self.out:
            os.makedirs(self.out, exist_ok=True)
            self.frames_fp = open(os.path.join(self.out, "frames.jsonl"),
                                  "w", encoding="utf-8")

        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, self._on_signal)
            except NotImplementedError:
                pass

        print(f"conformance_client: {url}", flush=True)
        print(f"  schema {self.schema.path}", flush=True)
        print(f"  turns={self.args.turns} period={self.args.period:g}s "
              f"abort_at={sorted(self.args.abort_at or [])} "
              f"queued_send_at={sorted(self.args.queued_send_at or [])} "
              f"seed={self.args.seed} out={self.out}", flush=True)

        self.started_wall = time.time()
        try:
            kw = {}
            if headers:
                kw["additional_headers"] = headers
            self.ws = await websockets.connect(
                url, max_size=None, open_timeout=self.args.connect_timeout,
                **kw)
        except Exception as exc:                        # noqa: BLE001
            print(f"conformance_client: connect failed: {exc}",
                  file=sys.stderr)
            self.connect_error = str(exc)
            self.ended_wall = time.time()
            self.finish()
            return 2

        self.t0 = time.monotonic()
        self.started_wall = time.time()
        rd = asyncio.ensure_future(self.reader())
        try:
            # the converge window: everything the brain pushes on connect,
            # before we say anything
            await asyncio.sleep(self.args.converge_window)
            self.converge_closed = True
            self.first_send_t = time.monotonic() - self.t0
            await self.schedule()
            await self.drain()
        finally:
            self.stop.set()
            try:
                await self.ws.close()
            except Exception:                            # noqa: BLE001
                pass
            try:
                await asyncio.wait_for(rd, 5)
            except Exception:                            # noqa: BLE001
                rd.cancel()
            self.ended_wall = time.time()
            if self.frames_fp:
                self.frames_fp.close()

        return self.finish()

    def _on_signal(self) -> None:
        if not self.stop.is_set():
            print("\nconformance_client: stopping; outputs will be written "
                  "with what was collected so far...", flush=True)
            self.stop.set()

    # ---- assertions and summary ----------------------------------------
    def assertions(self) -> list:
        A = []

        def add(aid, name, ok, detail="", skipped=False):
            A.append({"id": aid, "assertion": name,
                      "pass": True if skipped else bool(ok),
                      "skipped": bool(skipped), "detail": detail})

        add("A1", "every received frame validates against the schema",
            not [f for f in self.schema_failures if f["dir"] == "in"],
            f"{len([f for f in self.schema_failures if f['dir'] == 'in'])} "
            f"failure(s) of {self.frames_in} received")
        web = [f for f in self.schema_failures
               if f["type"] in WEB_ONLY_TYPES]
        add("A2", "no web-only frame type on /robot", not web,
            f"{len(web)} web-only frame(s): "
            f"{sorted({f['type'] for f in web})}")

        conv = [c["frame"].get("type") for c in self.converge]
        order_ok = conv == [t for t in CONVERGE_ORDER if t in conv]
        always_ok = all(t in conv for t in CONVERGE_ALWAYS)
        turnish = [c for c in self.converge
                   if c["frame"].get("type") in
                   ("user_message_ack", "user_message", "assistant_delta",
                    "run_state", "tool_call")]
        add("A3", "converge push arrives first, in contract order, with mute "
                  "and beeps", order_ok and always_ok and not turnish,
            f"order={conv} order_ok={order_ok} mute+beeps={always_ok} "
            f"turn frames in the window={len(turnish)}")

        bad_rid = [t.run_id for t in self.turns
                   if t.run_id and not RUN_ID_RE.match(str(t.run_id))]
        add("A4", "every non-null ack run_id matches ^r[0-9a-f]{12}$",
            not bad_rid, f"bad: {bad_rid}")

        pre = [(rid, r.delta_before_ack, r.terminal_before_ack)
               for rid, r in self.runs.items()
               if r.acked and (r.delta_before_ack or r.terminal_before_ack)]
        add("A5", "the ack precedes every delta and the terminal of its run",
            not pre, f"{len(pre)} run(s) out of order: {pre[:5]}")

        many = {rid: len(r.terminals) for rid, r in self.runs.items()
                if len(r.terminals) != 1}
        add("A6", "exactly one terminal run_state per run", not many,
            f"runs with != 1 terminal: {many}" if many
            else f"{len(self.runs)} run(s), one terminal each")

        seqbad = {rid: r.seq_violations for rid, r in self.runs.items()
                  if r.seq_violations}
        add("A7", "assistant_delta.seq starts at 0 and increments by one",
            not seqbad, f"{len(seqbad)} run(s): "
                        f"{dict(list(seqbad.items())[:3])}")

        late = {rid: len(r.late_deltas) for rid, r in self.runs.items()
                if r.late_deltas}
        add("A8", "no assistant_delta after that run's terminal", not late,
            f"late deltas by run id: {late}" if late else "none")

        badstate = {rid: r.terminal["state"] for rid, r in self.runs.items()
                    if r.terminal and r.terminal["state"] not in
                    TERMINAL_STATES}
        add("A9", "every terminal state is final/silent/aborted/error",
            not badstate, f"{badstate}")

        silent_bad = {rid: len(r.deltas) for rid, r in self.runs.items()
                      if r.terminal and r.terminal["state"] == "silent"
                      and r.deltas}
        add("A10", "a silent terminal implies zero deltas", not silent_bad,
            f"{silent_bad}")

        ab = [t for t in self.turns if t.role == "abort"]
        ab_bad = [t.index for t in ab
                  if not t.terminal or t.terminal["state"] != "aborted"]
        add("A11", "the aborted turn terminates with state 'aborted'",
            not ab_bad,
            "not exercised: no --abort-at turn ran" if not ab
            else f"turns not aborted: {ab_bad}",
            skipped=not ab)

        echo_bad = [t.index for t in self.turns
                    if t.ack and t.ack["client_msg_id"] != t.client_msg_id]
        add("A12", "every ack echoes the client_msg_id we sent", not echo_bad,
            f"turns: {echo_bad}")

        noterm = [rid for rid, r in self.runs.items()
                  if r.acked and not r.terminals]
        add("A13", "every acked run reached a terminal", not noterm,
            f"runs without a terminal: {noterm}")

        add("A14", "every frame we sent is schema-valid on the inbound side",
            not [f for f in self.schema_failures if f["dir"] == "out"],
            f"{len([f for f in self.schema_failures if f['dir'] == 'out'])} "
            f"failure(s) of {self.frames_out} sent")

        oh_bad = []
        for oh in self.overheard_sent:
            after = [r for r in self.runs.values()
                     if r.first_seen_t > oh["t"] + 0.0]
            # a run created after the overheard whose ack we never asked for
            if len(self.runs) > oh["runs_before"] and any(
                    not r.acked for r in after):
                oh_bad.append(oh["turn"])
        add("A15", "chat.overheard produces no ack, no run and no reply frame",
            not oh_bad,
            "not exercised: no --overheard-at turn ran"
            if not self.overheard_sent else f"turns: {oh_bad}",
            skipped=not self.overheard_sent)

        bind_bad = [b["turn"] for b in self.bind_sent
                    if len(self.relabels) <= b["relabels_before"]]
        add("A16", "chat.bind is answered with a speaker_relabel",
            not bind_bad,
            "not exercised: no --bind-at turn ran" if not self.bind_sent
            else f"turns without a relabel: {bind_bad}",
            skipped=not self.bind_sent)

        return A

    def summarise(self) -> dict:
        scored = [t for t in self.turns if t.role != "queued-second"]
        ttfts = [t.ttft_s for t in scored if t.ttft_s is not None
                 and t.role != "abort"]
        totals = [t.total_s for t in scored if t.total_s is not None
                  and t.role != "abort"]
        acks = [t.ack["dt_s"] for t in self.turns if t.ack]
        shapes = {}
        for t in self.turns:
            shapes[t.ack_shape or "none"] = shapes.get(t.ack_shape or "none",
                                                       0) + 1
        term_per_run = {rid: len(r.terminals) for rid, r in self.runs.items()}
        states = {}
        for r in self.runs.values():
            if r.terminal:
                s = str(r.terminal["state"])
                states[s] = states.get(s, 0) + 1
        A = self.assertions()
        return {
            "config": {
                "url": self.args.url or
                       f"ws://{self.args.host}:{self.args.port}/robot"
                       f"?session={self.args.session}",
                "session": self.args.session,
                "schema": self.schema.path,
                "turns_requested": self.args.turns,
                "period_s": self.args.period,
                "abort_at": sorted(self.args.abort_at or []),
                "abort_after_deltas": self.args.abort_after_deltas,
                "abort_reason": self.args.abort_reason,
                "queued_send_at": sorted(self.args.queued_send_at or []),
                "queued_send_count": self.args.queued_send_count,
                "overheard_at": sorted(self.args.overheard_at or []),
                "bind_at": sorted(self.args.bind_at or []),
                "seed": self.args.seed,
                "speaker": self.args.speaker,
                "converge_window_s": self.args.converge_window,
                "ack_timeout_s": self.args.ack_timeout,
                "run_timeout_s": self.args.run_timeout,
                "started": iso(self.started_wall),
                "ended": iso(self.ended_wall),
                "elapsed_s": round(self.ended_wall - self.started_wall, 1),
                "python": sys.version.split()[0],
                "host": os.uname().nodename,
                "connect_error": getattr(self, "connect_error", None),
            },
            "converge_push": {
                "window_s": self.args.converge_window,
                "order": [c["frame"].get("type") for c in self.converge],
                "expected_order": list(CONVERGE_ORDER),
                "always_expected": list(CONVERGE_ALWAYS),
                "frames": [c["frame"] for c in self.converge],
                "arrival_t_s": [c["t"] for c in self.converge],
            },
            "headline": {
                "turns_sent": len(self.turns),
                "turns_scored": len(ttfts),
                "ttft_p50_s": pct(ttfts, 0.50),
                "ttft_p95_s": pct(ttfts, 0.95),
                "total_p50_s": pct(totals, 0.50),
                "total_p95_s": pct(totals, 0.95),
                "ack_dt_p50_s": pct(acks, 0.50),
                "runs_seen": len(self.runs),
                "terminals_per_run": term_per_run,
                "runs_with_one_terminal": sum(
                    1 for v in term_per_run.values() if v == 1),
                "runs_with_extra_terminals": sum(
                    1 for v in term_per_run.values() if v > 1),
                "runs_missing_terminal": sum(
                    1 for v in term_per_run.values() if v == 0),
                "terminal_states": states,
                "ack_shapes": shapes,
                "schema_failures": len(self.schema_failures),
                "emitter_required_missing": len(self.emitter_missing),
                "late_deltas": sum(len(r.late_deltas)
                                   for r in self.runs.values()),
                "frames_in": self.frames_in,
                "frames_out": self.frames_out,
                "unknown_frame_types": sorted(
                    {u["type"] for u in self.unknown_types}),
                "non_json_messages": len(self.non_json),
            },
            "assertions": A,
            "assertions_failed": [a["id"] for a in A if not a["pass"]],
            "schema_failure_list": self.schema_failures[:200],
            "emitter_required_missing_list": self.emitter_missing[:200],
            "late_delta_list": [
                {"run_id": rid, "deltas": r.late_deltas}
                for rid, r in self.runs.items() if r.late_deltas],
            "overheard_sent": self.overheard_sent,
            "bind_sent": self.bind_sent,
            "speaker_relabels": self.relabels,
            "ambient_frames_after_converge": self.ambient_after[:200],
            "turns": [t.to_json() for t in self.turns],
        }

    def finish(self) -> int:
        s = self.summarise()
        text = render(s)
        if self.out:
            os.makedirs(self.out, exist_ok=True)
            with open(os.path.join(self.out, "turns.jsonl"), "w",
                      encoding="utf-8") as fh:
                for t in self.turns:
                    fh.write(json.dumps(t.to_json(), ensure_ascii=False) + "\n")
            with open(os.path.join(self.out, "summary.json"), "w",
                      encoding="utf-8") as fh:
                json.dump(s, fh, indent=2, ensure_ascii=False)
                fh.write("\n")
            with open(os.path.join(self.out, "summary.txt"), "w",
                      encoding="utf-8") as fh:
                fh.write(text + "\n")
        print(text, flush=True)
        if self.out:
            print(f"\nwrote {self.out}/frames.jsonl, turns.jsonl, "
                  f"summary.json, summary.txt", flush=True)
        return 0 if not s["assertions_failed"] else 1


def render(s: dict) -> str:
    c, h = s["config"], s["headline"]

    def f(v, unit=" s", nd=3):
        return "-" if v is None else f"{v:.{nd}f}{unit}"

    L = ["", "=== bench/08 conformance client: body protocol v1 ===",
         f"url               {c['url']}",
         f"schema            {c['schema']}",
         f"started / ended   {c['started']} -> {c['ended']} "
         f"({c['elapsed_s']:g} s)",
         f"turns             {h['turns_sent']} sent "
         f"({c['turns_requested']} requested, period {c['period_s']:g} s), "
         f"abort at {c['abort_at']}, queued send at {c['queued_send_at']}",
         "",
         "-- converge push on connect -----------------------------------",
         f"order received    {s['converge_push']['order']}",
         f"contract order    {s['converge_push']['expected_order']} "
         f"(mood and rest conditional; mute and beeps always)"]
    for fr, t in zip(s["converge_push"]["frames"],
                     s["converge_push"]["arrival_t_s"], strict=False):
        L.append(f"  +{t:7.3f}s  {json.dumps(fr, ensure_ascii=False)}")
    L += ["",
          "-- headline ---------------------------------------------------",
          f"TTFT p50 / p95    {f(h['ttft_p50_s'])} / {f(h['ttft_p95_s'])}",
          f"total p50 / p95   {f(h['total_p50_s'])} / {f(h['total_p95_s'])}",
          f"ack dt p50        {f(h['ack_dt_p50_s'])}",
          f"frames            {h['frames_in']} in, {h['frames_out']} out",
          f"runs              {h['runs_seen']} "
          f"({h['runs_with_one_terminal']} with exactly one terminal, "
          f"{h['runs_with_extra_terminals']} with more, "
          f"{h['runs_missing_terminal']} with none)",
          f"terminal states   {h['terminal_states']}",
          f"ack shapes        {h['ack_shapes']}",
          f"late deltas       {h['late_deltas']}",
          f"schema failures   {h['schema_failures']}",
          f"emitter-required  {h['emitter_required_missing']} missing field(s)"
          f" (x-emitter-required, not a schema failure)",
          f"unknown types     {h['unknown_frame_types'] or 'none'}",
          "",
          "-- turns ------------------------------------------------------",
          f"{'#':>3} {'role':<14}{'run_id':<15}{'ack':>8}{'TTFT':>9}"
          f"{'total':>9}{'dlt':>5}{'term':>9} reason / notes"]
    for t in s["turns"]:
        term = (t["terminal"] or {}).get("state") or "-"
        reason = (t["terminal"] or {}).get("reason") or ""
        note = "; ".join(t["notes"])[:70]
        L.append(f"{t['turn']:>3} {t['role']:<14}"
                 f"{(t['run_id'] or '-'):<15}"
                 f"{f((t['ack'] or {}).get('dt_s'), '', 2):>8}"
                 f"{f(t['ttft_s'], '', 3):>9}{f(t['total_s'], '', 3):>9}"
                 f"{t['n_deltas']:>5}{term:>9} "
                 f"{reason}{' | ' + note if note else ''}")
    L += ["",
          "-- assertions -------------------------------------------------"]
    for a in s["assertions"]:
        tag = "SKIP" if a.get("skipped") else ("PASS" if a["pass"] else "FAIL")
        L.append(f"{tag}  {a['id']:<4}{a['assertion']}")
        if a["detail"]:
            L.append(f"          {a['detail']}")
    if s["schema_failure_list"]:
        L += ["", "-- schema failures --------------------------------------"]
        for fl in s["schema_failure_list"][:20]:
            L.append(f"  {fl['wall']} [{fl['dir']}] {fl['type']}: "
                     f"{'; '.join(fl['errors'])[:200]}")
    verdict = ("PASS" if not s["assertions_failed"]
               else "FAIL " + str(s["assertions_failed"]))
    L += ["", f"RESULT: {verdict}", ""]
    return "\n".join(L)


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        description="body protocol v1 conformance client (task 08 Part E)")
    p.add_argument("--url", default=None,
                   help="full ws:// URL; overrides --host/--port/--session")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=18800,
                   help="the brain's /robot port (default: %(default)s)")
    p.add_argument("--session", default="reachy",
                   help="?session= query value (default: %(default)s, the "
                        "contract's default and the only fully supported one)")
    p.add_argument("--token", default=None,
                   help="bearer token, sent as an Authorization header the "
                        "way the Pi does (brain_bridge.py:108-114)")
    p.add_argument("--schema",
                   default=os.path.join(
                       os.path.dirname(os.path.dirname(
                           os.path.dirname(os.path.abspath(__file__)))),
                       "docs", "contracts", "body-protocol-v1.schema.json"),
                   help="path to body-protocol-v1.schema.json")
    p.add_argument("--turns", type=int, default=20)
    p.add_argument("--period", type=float, default=30.0,
                   help="seconds between chat.send fires (default: "
                        "%(default)s, the Pi-shaped cadence task 03 used)")
    p.add_argument("--abort-at", type=int, action="append", default=None,
                   metavar="N",
                   help="1-based turn index that sends chat.abort mid-stream; "
                        "repeatable")
    p.add_argument("--abort-after-deltas", type=int, default=3,
                   help="send the abort once this many deltas have arrived "
                        "(default: %(default)s)")
    p.add_argument("--abort-reason", default="user",
                   help="chat.abort.reason (default: %(default)s, the brain's "
                        "own default)")
    p.add_argument("--queued-send-at", type=int, action="append", default=None,
                   metavar="N",
                   help="1-based turn index that sends a second chat.send "
                        "while the run is streaming; repeatable")
    p.add_argument("--queued-send-count", type=int, default=1,
                   help="how many extra sends to make during that run "
                        "(default: %(default)s). 1 exercises queue-then-"
                        "promote; 2 or more also exercises coalesce, where "
                        "the earlier correlation id is never acked "
                        "(brain-core.md section 1)")
    p.add_argument("--queued-send-gap", type=float, default=0.5,
                   help="seconds between the extra sends (default: "
                        "%(default)s)")
    p.add_argument("--overheard-at", type=int, action="append", default=None,
                   metavar="N",
                   help="1-based turn index that also sends chat.overheard "
                        "mid-run; repeatable. Off by default: Part E does not "
                        "need it, but it is the only way to exercise the "
                        "no-ack, no-run inbound frame (contract 3.3)")
    p.add_argument("--bind-at", type=int, action="append", default=None,
                   metavar="N",
                   help="1-based turn index that also sends chat.bind after "
                        "the terminal and waits for the speaker_relabel "
                        "broadcast; repeatable. Off by default (contract 3.4)")
    p.add_argument("--bind-wait", type=float, default=5.0,
                   help="seconds to wait for the speaker_relabel after a "
                        "chat.bind (default: %(default)s)")
    p.add_argument("--seed", type=int, default=8,
                   help="seeds the per-turn user text (default: %(default)s)")
    p.add_argument("--speaker", default="speaker_0")
    p.add_argument("--speaker-epoch", default="bench08-e1")
    p.add_argument("--converge-window", type=float, default=2.0,
                   help="seconds after connect during which every frame is "
                        "recorded as the converge push (default: %(default)s)")
    p.add_argument("--connect-timeout", type=float, default=10.0)
    p.add_argument("--ack-timeout", type=float, default=30.0,
                   help="the Pi's own ack timeout (brain_bridge.py:161-164)")
    p.add_argument("--run-timeout", type=float, default=180.0,
                   help="seconds to wait for a run's terminal (default: "
                        "%(default)s; the watchdog fires at 120 s)")
    p.add_argument("--abort-wait", type=float, default=60.0,
                   help="seconds to wait for the deltas the abort and the "
                        "queued send ride on (default: %(default)s)")
    p.add_argument("--drain-timeout", type=float, default=180.0,
                   help="seconds after the last fire to wait for terminals")
    p.add_argument("--late-delta-window", type=float, default=3.0,
                   help="seconds to hold the socket open after the last "
                        "terminal, to catch a late delta (default: "
                        "%(default)s)")
    p.add_argument("--out", default=None,
                   help="output directory for frames.jsonl, turns.jsonl, "
                        "summary.json and summary.txt")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        schema = Schema(args.schema)
    except FileNotFoundError:
        print(f"conformance_client: schema not found: {args.schema}",
              file=sys.stderr)
        return 2
    client = ConformanceClient(args, schema)
    try:
        return asyncio.run(client.go())
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
