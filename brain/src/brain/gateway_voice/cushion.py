"""Brief 675 (2) and (3): after a dry, playback restarts on a real cushion.

THE FAULT. The gateway hands the socket each piece of a clause the moment the
engine (and the trim) let it out. When the Pi has already run dry -- a short
clause 0 played out before clause 1 arrived, or a trimmed clause 0 whose first
chunk kept 190 ms of speech -- that piece restarts playback on whatever it
holds, and the next chunk is not there when it runs out: 11-28's replies show
mid-word dropouts of 49-302 ms after a 0.7-1.7 s dry (36b759, 1c01c1, 4f54e6,
5c6193, ed2f15, 4160cf) and a 272 ms dry under a 450 ms trim (95a55a).

THE RULE, ONE FOR BOTH. When the Pi is dry (the gateway's own model of its
buffer, `VoiceSession._pace_deadline`, is in the past), a piece is HELD, and
what is held is released together once the audio in hand reaches the next
chunk's arrival at the rate THIS clause's chunks are actually arriving:

    in_hand  = Pi's remaining audio (0 when dry) + held audio
    interval = mean gap between this clause's engine chunks so far
    release  when  in_hand >= (last arrival + interval) - now

At an arrival that is `in_hand >= interval`. Nothing is padded: a clause whose
chunks arrive faster than they play (the usual 1.2-1.5x) releases its first
chunk at once, because one 640 ms chunk already reaches a ~0.46 s arrival.
A trimmed clause 0 holding 190 ms waits for chunk 1 (3). A clause arriving
slower than it plays holds until the cushion covers the next gap (2).

BEFORE A CLAUSE HAS TWO ARRIVALS its own rate is unknown, so the interval is
the most recent rate this process measured (`_LAST_INTERVAL`, the previous
clause's mean gap: the Pi opens one socket per reply, so a per-socket prior
would always be empty at clause 0), and with none at all, the chunk's own
audio -- the real-time rate every untrimmed first chunk was already relying on.

Only a dry Pi holds. A Pi still playing is never held from: withholding a
piece there makes the coming gap earlier and longer, never shorter. A stream
that ends releases what is held (`flush`), so nothing is ever kept.
`BRAIN_VOICE_DRY_CUSHION=0` is the way back (decision 220: on).
"""

from __future__ import annotations

import os
from typing import Any

DRY_CUSHION_ENV = "BRAIN_VOICE_DRY_CUSHION"
_FALSE = ("0", "false", "no", "off")

#: The last clause's measured mean gap between engine chunks, seconds. Process
#: wide, one TTS engine; written at a clause's end and read as a prior.
_LAST_INTERVAL: float | None = None


def dry_cushion_enabled(env: Any = None) -> bool:
    """`BRAIN_VOICE_DRY_CUSHION`. **On** unless told otherwise."""
    value = (env if env is not None else os.environ).get(DRY_CUSHION_ENV, "")
    return str(value).strip().lower() not in _FALSE


def last_interval() -> float | None:
    return _LAST_INTERVAL


def set_last_interval(value: float | None) -> None:
    """Tests only, and `DryCushion.close`."""
    global _LAST_INTERVAL
    _LAST_INTERVAL = value


class DryCushion:
    """One clause's arrivals, and the pieces held while the Pi is dry."""

    __slots__ = ("_arrivals", "_bytes_per_s", "_held", "_held_bytes", "_hold_started",
                 "_last_raw_s", "enabled", "held_s", "holds")

    def __init__(self, *, bytes_per_s: float, enabled: bool = True) -> None:
        self.enabled = bool(enabled) and bytes_per_s > 0
        self._bytes_per_s = float(bytes_per_s)
        self._arrivals: list[float] = []
        self._last_raw_s = 0.0
        self._held: list[bytes] = []
        self._held_bytes = 0
        self._hold_started: float | None = None
        #: How many times this clause started holding, and for how long in
        #: total (wall seconds), for the record.
        self.holds = 0
        self.held_s = 0.0

    # -- the engine side --------------------------------------------------

    def arrived(self, raw_bytes: int, now: float) -> None:
        """An engine chunk arrived (before the trim): its time and size."""
        if raw_bytes <= 0:
            return
        self._arrivals.append(float(now))
        self._last_raw_s = raw_bytes / self._bytes_per_s

    def interval(self) -> float:
        """This clause's mean gap; else the last clause's; else real time."""
        if len(self._arrivals) >= 2:
            return (self._arrivals[-1] - self._arrivals[0]) / (len(self._arrivals) - 1)
        if _LAST_INTERVAL is not None:
            return _LAST_INTERVAL
        return self._last_raw_s

    def need_s(self, now: float) -> float:
        """Seconds of audio that reach the next chunk's expected arrival."""
        if not self._arrivals:
            return 0.0
        return max(0.0, self._arrivals[-1] + self.interval() - now)

    # -- the socket side --------------------------------------------------

    def offer(self, piece: bytes, *, now: float, pi_left_s: float) -> list[bytes]:
        """The pieces to send now, in order: `[]` while holding."""
        if not self.enabled:
            return [piece]
        if not self._held and pi_left_s > 0.0:
            return [piece]
        if not self._held:
            self.holds += 1
            self._hold_started = now
        self._held.append(piece)
        self._held_bytes += len(piece)
        in_hand = max(0.0, pi_left_s) + self._held_bytes / self._bytes_per_s
        if in_hand + 1e-9 >= self.need_s(now):
            return self._release(now)
        return []

    def flush(self, now: float | None = None) -> list[bytes]:
        """The stream ended: whatever is held goes, nothing is kept."""
        return self._release(now)

    def drop(self) -> None:
        """A cancel: what is held was never the Pi's."""
        self._held.clear()
        self._held_bytes = 0

    def close(self) -> None:
        """The clause is over: its measured rate becomes the next prior."""
        if len(self._arrivals) >= 2:
            set_last_interval(self.interval())

    @property
    def holding(self) -> bool:
        return bool(self._held)

    def _release(self, now: float | None) -> list[bytes]:
        out, self._held, self._held_bytes = self._held, [], 0
        if out and now is not None:
            started = self._hold_started if self._hold_started is not None else now
            self.held_s += max(0.0, now - started)
        return out
