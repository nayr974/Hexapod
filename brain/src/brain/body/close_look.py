"""BRIEF 651: it holds its gaze on a thing until the picture is taken.

Decision 252, Ryan's words: "The robot tries to look at objects, and then use
its camera, but by the time the camera activates the head usually turns back
to the person it's tracking. The seperate tool (or a combined one with a
paramter for an object?) should hold the gaze until the camera picture is
taken". The combined form: `camera(target=...)`, and the old order -- a
`[LOOK:<object>]` and then a bare `camera` in the same reply -- held the same
way. Measured before the build (gx10-1's brain log, 2026-11-19..26): of 141
camera frames taken within 60 s of a `[LOOK:]`, the median came 7.9 s after
the look and 121 came after its 2.5 s hold had ended.

THE ACT, IN ORDER (`brain/tools/camera.py` drives it, this module holds the
parts):

  1. RESOLVE. A target is a name the `[LOOK:<object>]` tag already takes --
     resolved by the tag's own resolver, `look.look_at_for`, so an object in
     the live roster and a person present are one route with the tag's floor,
     age cap and pose compensation -- or one of the five directions of
     `[LOOK:left|right|up|down|front]` (the body's `voices._LOOK_DELTAS`,
     held equal by test). Anything else is REFUSED before anything moves.
  2. TURN AND HOLD. `GazeRelay.hold_look`: one `gaze.hold` to the body, and
     no other gaze frame leaves the relay while it stands (tracking, policy,
     idle -- see the relay's block).
  3. WAIT FOR THE MEASURED HEAD. 639's measured pose (`state.body_pose`'s
     `measured_*`), read until it is still and agrees with the pose the
     limiter sent (`Settle`). A target the limiter will not reach settles
     where the limiter stopped it, and the result says it is as near as the
     head could turn.
  4. FRAME, THEN RELEASE. The release is an event: the frame taken, the
     camera failing, his voice, the call cancelled. Never a timer of its own.
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from .. import row_keys as rk

log = logging.getLogger(__name__)

#: The five directions `[LOOK:<direction>]` names, in contract degrees (yaw
#: left positive, pitch up positive), from the body's own table
#: (`body.motion.voices._LOOK_DELTAS`: 40 deg either side, 20 up, 12 down);
#: the brain may not import the body, so they are spelled here and held equal
#: by `tests/rules/test_651_*`.
DIRECTIONS: dict[str, tuple[float, float]] = {
    "left": (40.0, 0.0),
    "right": (-40.0, 0.0),
    "up": (0.0, 20.0),
    "down": (0.0, -12.0),
    "front": (0.0, 0.0),
}

#: The longest target accepted. A roster name is a word or two; a target this
#: long is a sentence, which is a question and belongs in `question`.
TARGET_MAX_CHARS = 64

#: "The head is there": the measured head within this of where it was sent,
#: and of the target. 629c's clear bound, `body.motion.limiter.
#: FOLLOW_CLEAR_RAD` 0.10 rad (5.7 deg; held equal by test): the angle at
#: which the body itself says sent and measured agree again.
AGREE_DEG = math.degrees(0.10)
#: "Still": two measured readings in a row this close.
STILL_DEG = 0.5
#: Still readings that settle a head which never moved and is not at the
#: target -- the limiter holding it at the edge of what it can reach.
STILL_ROWS = 3
#: How often the pose is read while the head turns: `camera.ONSET_WATCH_S`'s
#: period, so one wait answers both his voice and the head (held equal).
POLL_S = 0.05

#: The kinds an aim can carry. `look` is a bare camera after a tag.
KIND_DIRECTION = "direction"
KIND_LOOK = "look"


@dataclass(frozen=True)
class Aim:
    """Where the closer look is pointed, and what it was asked for as."""

    target: str
    kind: str
    yaw_deg: float
    pitch_deg: float


def refusal(token: Any) -> str:
    """The model-facing refusal of a target that is none of the three forms."""
    return (f"unknown target {token!r}: name an object in your Room model roster "
            f"(as [LOOK:<object>] takes it), a person who is here, or one of "
            f"{', '.join(DIRECTIONS)}. Nothing was turned and no frame was taken.")


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    out = float(value)
    return out if math.isfinite(out) else None


class Settle:
    """The measured head, read row by row until it has settled. Pure.

    A row counts only once and only after the arm (`seq > seq0`). A row whose
    head is still moving resets the count; a row with no measurement is not
    evidence either way (the body could not read its head). Settled is: the
    measured head still across two readings and agreeing with the pose SENT,
    AND either the head moved since the arm, or it is already at the target,
    or it has stood still `STILL_ROWS` readings -- the limiter holding it
    short of a target it cannot reach.
    """

    def __init__(self, aim: Aim, seq0: int | None) -> None:
        self.aim = aim
        self.seq0 = seq0
        self.rows = 0
        self.moved = False
        self.still = 0
        self._seq: int | None = None
        self._last: tuple[float, float] | None = None
        self.head: tuple[float, float] | None = None
        self.sent: tuple[float, float] | None = None
        self.settled = False

    def near(self) -> bool:
        if self.head is None:
            return False
        return (abs(self.head[0] - self.aim.yaw_deg) <= AGREE_DEG
                and abs(self.head[1] - self.aim.pitch_deg) <= AGREE_DEG)

    def feed(self, row: Mapping[str, Any] | None) -> bool:
        """One `state.body_pose` payload. True once settled."""
        if self.settled or not isinstance(row, Mapping):
            return self.settled
        seq = row.get(rk.POSE_SEQ)
        if isinstance(seq, bool) or not isinstance(seq, int):
            return False
        if (self.seq0 is not None and seq <= self.seq0) or seq == self._seq:
            return False
        self._seq = seq
        self.rows += 1
        sy, sp = _num(row.get(rk.POSE_YAW_DEG)), _num(row.get(rk.POSE_PITCH_DEG))
        my = _num(row.get(rk.POSE_MEASURED_YAW_DEG))
        mp = _num(row.get(rk.POSE_MEASURED_PITCH_DEG))
        if row.get(rk.POSE_MOVING):
            self.moved = True
            self.still = 0
            self._last = None
            return False
        if my is None or mp is None or sy is None or sp is None:
            self.still = 0
            self._last = None
            return False
        self.head, self.sent = (my, mp), (sy, sp)
        agree = abs(my - sy) <= AGREE_DEG and abs(mp - sp) <= AGREE_DEG
        steady = (self._last is not None and abs(my - self._last[0]) <= STILL_DEG
                  and abs(mp - self._last[1]) <= STILL_DEG)
        self._last = (my, mp)
        self.still = self.still + 1 if (agree and steady) else 0
        if self.still >= 1 and (self.moved or self.near() or self.still >= STILL_ROWS):
            self.settled = True
        return self.settled

    def pointed(self, *, source: str) -> dict[str, Any]:
        """The result's `pointed`: what the frame was aimed at, and whether
        the head got there -- so the model does not describe the wrong thing
        as the right one."""
        reached = self.settled and self.near()
        out: dict[str, Any] = {
            "target": self.aim.target,
            "kind": self.aim.kind,
            "from": source,
            "reached": reached,
            "settled": self.settled,
            "head_yaw_deg": None if self.head is None else round(self.head[0], 1),
            "target_yaw_deg": round(self.aim.yaw_deg, 1),
        }
        if not reached:
            out["note"] = (
                f"the head could not turn all the way to {self.aim.target}; this "
                f"frame is as near as it got, so it may be off to one side or "
                f"out of the picture" if self.settled else
                f"the head had not settled on {self.aim.target} when the frame "
                f"was taken, so it may show something else")
        return out


@dataclass
class Waited:
    """How a wait for the head ended: settled (or not), or his voice."""

    settle: Settle
    voice: dict[str, Any] | None = None


class CloseLook:
    """The parts of one closer look, bound to the brain's store, relay and tap.

    `relay` and `tap` are READERS (zero-argument callables), late-bound: the
    tools are registered before `brain/app.py` builds the relay. `sleep`,
    `monotonic` and `wall` are the clock seams the tests drive.
    """

    def __init__(
        self,
        store: Any,
        *,
        relay: Callable[[], Any],
        tap: Callable[[], Any] | None = None,
        sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
    ) -> None:
        self.store = store
        self._relay = relay
        self._tap = tap
        self.sleep = sleep
        self.monotonic = monotonic
        self.wall = wall

    def relay(self) -> Any:
        try:
            return self._relay()
        except Exception:  # noqa: BLE001 - a reader never stops a look
            return None

    def tap(self) -> Any:
        if self._tap is None:
            return None
        try:
            return self._tap()
        except Exception:  # noqa: BLE001
            return None

    # -- 1. resolve ----------------------------------------------------------

    def resolve(self, target: Any) -> tuple[Aim | None, str | None]:
        """`(aim, None)`, or `(None, refusal)` -- the boundary's one check."""
        if not isinstance(target, str):
            return None, f"target must be a name, not {type(target).__name__}. " \
                         + refusal(target)
        token = target.strip()
        if not token or len(token) > TARGET_MAX_CHARS:
            return None, refusal(token[:TARGET_MAX_CHARS])
        direction = DIRECTIONS.get(token.lower())
        if direction is not None:
            return Aim(token.lower(), KIND_DIRECTION, *direction), None
        from .look import LOOK_AT_PERSONS, look_at_for

        tap = self.tap()
        frame = look_at_for(
            self.store, token,
            persons=getattr(tap, "persons", LOOK_AT_PERSONS) if tap is not None
            else LOOK_AT_PERSONS,
            face_live=getattr(tap, "face_live", None) if tap is not None else None,
            now=self.wall())
        if frame is None:
            return None, refusal(token)
        return Aim(token, str(frame.get("kind") or "object"),
                   float(frame["yaw_deg"]), float(frame.get("pitch_deg") or 0.0)), None

    def from_tag(self, run_id: str) -> Aim | None:
        """The look this reply's `[LOOK:]` turned to, for a bare camera call."""
        tap = self.tap()
        look_of = getattr(tap, "look_of", None)
        if not callable(look_of):
            return None
        frame = look_of(run_id)
        if not isinstance(frame, Mapping):
            return None
        yaw, pitch = _num(frame.get("yaw_deg")), _num(frame.get("pitch_deg"))
        if yaw is None:
            return None
        return Aim(str(frame.get("label") or ""), KIND_LOOK, yaw, pitch or 0.0)

    # -- 2. hold, 4. release ---------------------------------------------------

    def pose_row(self) -> dict[str, Any] | None:
        try:
            row = self.store.get("state", "body_pose")
        except Exception:  # noqa: BLE001 - a read is never worth a look
            return None
        payload = row.get("json") if isinstance(row, Mapping) else None
        return payload if isinstance(payload, Mapping) else None

    async def arm(self, aim: Aim, *, ttl_ms: int) -> Settle | None:
        """Turn and hold. The settle reader, or None with no relay to hold.

        The pose before the turn is read on a worker thread (no store read
        on the loop, brief 521), so the settle counts only rows after it."""
        relay = self.relay()
        if relay is None:
            return None
        before = await asyncio.to_thread(self.pose_row)
        seq0 = before.get(rk.POSE_SEQ) if before else None
        relay.hold_look(label=aim.target, kind=aim.kind, yaw_deg=aim.yaw_deg,
                        pitch_deg=aim.pitch_deg, ttl_ms=ttl_ms)
        log.info("close look: holding the head on %r (%s) at %.1f / %.1f deg",
                 aim.target, aim.kind, aim.yaw_deg, aim.pitch_deg)
        return Settle(aim, seq0 if isinstance(seq0, int) else None)

    def release(self, ended: str) -> bool:
        relay = self.relay()
        if relay is None:
            return False
        released = bool(relay.release_look(ended=ended))
        if released:
            log.info("close look: released (%s)", ended)
        return released

    # -- 3. the wait -----------------------------------------------------------

    async def wait(self, settle: Settle, *, bound_s: float,
                   voice: Callable[[], dict[str, Any] | None]) -> Waited:
        """Read the head every `POLL_S` until it settles or he speaks.

        `bound_s` is the camera's own fetch budget: a head that never settles
        (a body that cannot read its head) still gets its frame, and the
        result says the head had not settled. It ends the WAIT, not the hold.
        """
        start = self.monotonic()
        while True:
            if settle.feed(await asyncio.to_thread(self.pose_row)):
                return Waited(settle)
            heard = voice()
            if heard is not None:
                return Waited(settle, voice=heard)
            if self.monotonic() - start >= bound_s:
                return Waited(settle)
            await self.sleep(POLL_S)


__all__ = [
    "AGREE_DEG",
    "DIRECTIONS",
    "KIND_DIRECTION",
    "KIND_LOOK",
    "POLL_S",
    "STILL_DEG",
    "STILL_ROWS",
    "TARGET_MAX_CHARS",
    "Aim",
    "CloseLook",
    "Settle",
    "Waited",
    "refusal",
]
