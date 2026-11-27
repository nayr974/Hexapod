"""BRIEF 652 (decision 254, amends 243): looking away is not an empty room.

HIS WORDS: "If the robot glances away for a few seconds, it does not reply.
There should be a longer buffer, and maybe a check for a last known person's
direction to see if they're still there before the stop listening behavior is
triggered."

THE PRINCIPLE. The camera sees only where the head points, so nobody in the
picture while the head is turned away from where he was is CANNOT SEE, not
EMPTY -- exactly as a dark camera is (643's own rule). The room is empty only
on evidence, and both halves must hold:

  (a) nobody has been seen for the buffer (`GateConfig.presence_grace_s`,
      `gates.VOICE_PRESENCE_GRACE_S`, two minutes since 652), and
  (b) since he was last seen, a fresh frame with nobody in it was taken with
      his last bearing (the roster's body-frame `yaw_deg`, 639's measured
      pose) inside the camera's cone (`in_cone_deg`).

Until both hold, `word` says `recent-presence-grace` (inside the buffer) or
`cannot-see` (past it, his direction not yet looked at), and the gate admits
his voice as before. With no bearing of anybody ever known there is no
direction to look at, and (a) alone decides -- 643's genuinely empty room.

Pure: no IO, no clock of its own. `GateStack` (turn/gates.py) holds one
`Sighting`, feeds it from the room rows it reads (the turn's own read, and the
once-a-second observation off the loop, `GateStack.observe_room`) with the
head's yaw from the body's telemetry, and sends the look.
"""

from __future__ import annotations

import dataclasses
import datetime as _dt
from collections.abc import Mapping, Sequence
from typing import Any

from ..row_keys import (
    ROSTER_KEY,
    ROSTER_LAST_SEEN,
    ROSTER_YAW_DEG,
    ROSTER_YAW_FRAME,
)

#: The room's words this module adds to 643's (`gates.ROOM_NOBODY`, held
#: equal by test). `cannot-see`: past the buffer, his last direction not yet
#: looked at -- held present, and a look is due.
WORD_GRACE = "recent-presence-grace"
WORD_CANNOT_SEE = "cannot-see"
WORD_NOBODY = "nobody-visible"
#: The roster's frame name for a bearing already through the head's pose.
BODY_FRAME = "body"


def in_cone_deg() -> float:
    """How near the head's yaw his bearing must lie for a frame to have looked
    at it: half the camera's half-angle, the inner half of the picture, where
    a face is not lost to the frame's edge (`gaze_policy.open_aside_bound_deg`'s
    derivation; 24.5 deg at the head camera's 98 deg HFOV). Derived, not typed.
    """
    from ..body.gaze_policy import open_aside_bound_deg

    return float(open_aside_bound_deg())


@dataclasses.dataclass(frozen=True, slots=True)
class Sighting:
    """Where and when somebody was last seen, and whether the camera has
    looked back there since. Every time is on the gates' WALL clock, the one
    the room row's `ts` is stamped on."""

    #: The last frame that showed anyone (the row's `last_present_ts`, or a
    #: present reading's own instant). None: never, in this process.
    seen_at: float | None = None
    #: The roster key and body-frame bearing of the newest sighting with a
    #: bearing, and that sighting's own `last_seen`.
    who: str | None = None
    bearing_deg: float | None = None
    bearing_at: float | None = None
    #: A fresh frame with nobody in it, his bearing inside the cone, taken
    #: after `seen_at`. None until the camera has looked.
    looked_at: float | None = None
    #: The `seen_at` the buffer's own look was sent for: once per absence.
    buffer_look_for: float | None = None
    #: 652d: with nobody EVER seen (no `seen_at`), when the empty room's
    #: evidence starts: the process's own start, moved on by a blind reading
    #: (a frame that was not fresh is no evidence). "I know nothing" is not
    #: "the room is empty": the buffer counts from here. None: unknown, held.
    empty_from: float | None = None


def wall_of(value: Any) -> float | None:
    """Seconds since the epoch from a row's stamp (ISO 8601 UTC or a number)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        seconds = float(value)
        return seconds / 1000.0 if seconds > 1e12 else seconds
    if isinstance(value, str) and value.strip():
        try:
            parsed = _dt.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=_dt.UTC)
        return parsed.timestamp()
    return None


def newest_bearing(roster: Any) -> tuple[str | None, float, float] | None:
    """(key, body-frame yaw, last_seen) of the roster's newest sighting that
    carries a body-frame bearing, or None. A camera-frame bearing is left out:
    without the head's pose at that sighting it is no direction in the room."""
    if not isinstance(roster, Sequence) or isinstance(roster, (str, bytes)):
        return None
    best: tuple[str | None, float, float] | None = None
    for entry in roster:
        if not isinstance(entry, Mapping) or entry.get(ROSTER_YAW_FRAME) != BODY_FRAME:
            continue
        yaw = entry.get(ROSTER_YAW_DEG)
        at = wall_of(entry.get(ROSTER_LAST_SEEN))
        if not isinstance(yaw, (int, float)) or isinstance(yaw, bool) or at is None:
            continue
        key = entry.get(ROSTER_KEY)
        if best is None or at > best[2]:
            best = (key if isinstance(key, str) and key else None, float(yaw), at)
    return best


def _off(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


def observe(s: Sighting, *, frame_at: float | None, nobody: bool,
            framed_at: float | None, roster: Any = None,
            head_yaw: float | None = None, present_at: float | None = None) -> Sighting:
    """One fresh, camera-working room reading folded in.

    `frame_at` is the row's `ts`; `nobody` that it counted nobody; `framed_at`
    its `last_present_ts`; `present_at` a present reading's own instant (the
    gate's wall at a turn); `head_yaw` the head's yaw now (None: unknown, and
    then nothing is looked at). A sighting later than the one held resets the
    look: the camera must look again after he was last seen.
    """
    seen = s.seen_at
    for at in (framed_at, present_at, None if nobody else frame_at):
        if at is not None and (seen is None or at > seen):
            seen = at
    who, bearing, bearing_at = s.who, s.bearing_deg, s.bearing_at
    newest = newest_bearing(roster)
    if newest is not None and (bearing_at is None or newest[2] >= bearing_at):
        who, bearing, bearing_at = newest
    looked = s.looked_at if seen == s.seen_at else None
    if (nobody and looked is None and bearing is not None and head_yaw is not None
            and frame_at is not None and (seen is None or frame_at > seen)
            and _off(bearing, float(head_yaw)) <= in_cone_deg()):
        looked = frame_at
    return dataclasses.replace(s, seen_at=seen, who=who, bearing_deg=bearing,
                               bearing_at=bearing_at, looked_at=looked)


def word(s: Sighting, *, wall: float, buffer_s: float) -> str:
    """The room's word for a fresh, camera-working row with nobody counted.

    652d: with no sighting at all, the buffer counts from `empty_from` (the
    process's start, or its last blind reading), never from nothing."""
    if s.seen_at is not None and wall - s.seen_at < buffer_s:
        return WORD_GRACE
    if s.seen_at is None and (s.empty_from is None or wall - s.empty_from < buffer_s):
        return WORD_GRACE
    if s.bearing_deg is None or s.looked_at is not None:
        return WORD_NOBODY
    return WORD_CANNOT_SEE


def blind(s: Sighting, *, at: float) -> Sighting:
    """652d: a reading that saw nothing (no perception, a stale row, a dark
    camera): with nobody ever seen, the empty room's evidence starts again."""
    if s.seen_at is not None:
        return s
    return dataclasses.replace(s, empty_from=at)


def seeded(s: Sighting, *, seen_at: float | None, who: str | None = None,
           bearing_deg: float | None = None, bearing_at: float | None = None,
           wall: float, buffer_s: float) -> Sighting:
    """652d: the sighting a restart would otherwise forget, from the store.

    `seen_at` (the newest person `entities` row's `last_seen`, else the newest
    `person.enter`/`person.leave`) is taken when later than the one held. The
    bearing is taken only when its sighting is inside the buffer at the start:
    an absence older than the buffer had its buffer and its look in the
    process that saw it, and a bearing from then would hold the room present
    on a direction nobody here will look at for him."""
    if seen_at is None or seen_at > wall:
        return s
    out = s
    if out.seen_at is None or seen_at > out.seen_at:
        out = dataclasses.replace(out, seen_at=seen_at, looked_at=None)
    if (bearing_deg is not None and bearing_at is not None and bearing_at <= wall
            and wall - bearing_at < buffer_s
            and (out.bearing_at is None or bearing_at > out.bearing_at)):
        out = dataclasses.replace(out, who=who, bearing_deg=float(bearing_deg),
                                  bearing_at=bearing_at)
    return out


def look_wanted(s: Sighting) -> bool:
    """A direction is known and the camera has not looked back there yet."""
    return s.bearing_deg is not None and s.looked_at is None


def buffer_look_due(s: Sighting, *, wall: float, buffer_s: float) -> bool:
    """652 (2): the buffer has run out with his direction still unlooked-at,
    and this absence's one look has not been sent."""
    return (look_wanted(s) and s.seen_at is not None
            and wall - s.seen_at >= buffer_s and s.buffer_look_for != s.seen_at)


__all__ = ["BODY_FRAME", "WORD_CANNOT_SEE", "WORD_GRACE", "WORD_NOBODY", "Sighting",
           "blind", "buffer_look_due", "in_cone_deg", "look_wanted", "newest_bearing",
           "observe", "seeded", "wall_of", "word"]
