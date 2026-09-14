"""Two clocks, one of which is a liar for the first hours after every boot.

THE MEASURED FACT (results 37 B.1.5, `05-app-start-and-clock.txt`)

  The Pi has no RTC -- `timedatectl` says `RTC time: n/a`. This boot's
  journal starts at 12:16:14 BST and timesyncd logged a **+5 h 21 m step** at
  17:37:22, five minutes after the daemon had started by its own reckoning.
  So for the first minutes of every boot after a power cut, the Pi's wall
  clock is HOURS in the past, and the brain -- whose clock is right -- would
  believe a frame timestamp taken from it.

  The thing that makes this nastier than it sounds: before the step, the
  wall clock did not LOOK wrong. It said 12:16 on 2026-09-13, a perfectly
  plausible time. No range check on the value can catch that, which is why
  "is it synced" here is a question about `/run/systemd/timesync/synchronized`
  -- a marker timesyncd creates only after a successful sync -- and not a
  question about the number.

WHAT THE SHELL DOES ABOUT IT

  Everything the shell measures is `CLOCK_MONOTONIC` (`time.monotonic`),
  which is unaffected by a step: uptime, frame timestamps, the age of a
  frame, the backoff schedule. A wall-clock timestamp is emitted ONLY
  alongside `wall_clock_synced`, so a reader can tell the difference between
  "03:12:00.004Z" and "03:12:00.004Z, and we do not know what time it is".

  This is items 5 and 13 of the Pi-side list in one design, exactly as task
  37's corrections put it: "`frame_ts` and uptime are `CLOCK_MONOTONIC` with
  a separate wall-clock-synced flag, and the brain trusts the wall stamp only
  when the flag is set."

  The v2 frames still carry `ts` in ISO-8601 (invariant 14) because that is
  the contract, and the contract is the brain's clock's business. What this
  module refuses to do is let an ISO stamp be MISTAKEN for a measurement.
"""

from __future__ import annotations

import datetime as _dt
import os
import threading
from dataclasses import dataclass

#: timesyncd touches this after its first successful synchronisation. It is
#: the only local evidence that the wall clock means anything; the VALUE of
#: the wall clock is not evidence (see the module docstring).
SYNC_MARKER = "/run/systemd/timesync/synchronized"

#: A wall clock below this is not synced no matter what any marker says.
#: 2025-01-01T00:00:00Z; the robot was built after it.
WALL_SANE_FLOOR_S = 1_735_689_600.0

#: An offset that moves by more than this between polls is a step, not drift.
#: The measured case is 19,260 s (+5 h 21 m); NTP slew is milliseconds.
STEP_THRESHOLD_S = 1.0


@dataclass(frozen=True)
class ClockStep:
    """One observed discontinuity between the wall clock and the monotonic one."""

    at_mono_s: float
    delta_s: float
    #: The wall clock before and after, for the journal line.
    from_wall_s: float
    to_wall_s: float


class Clock:
    """`CLOCK_MONOTONIC`, plus an opinion about the wall clock.

    `mono`, `wall` and `marker_path` are injected so a +5 h 21 m step can be
    SIMULATED in a test. That test is the one that matters: it is the only
    place the boot-time behaviour of this robot can be exercised at all
    before the robot is in that state again, and CLAUDE.md's rule is that a
    rule which cannot be exercised is recorded as untested. This one can be.
    """

    def __init__(
        self,
        *,
        mono=None,
        wall=None,
        marker_path: str = SYNC_MARKER,
        step_threshold_s: float = STEP_THRESHOLD_S,
    ) -> None:
        import time as _time

        self._mono = mono or _time.monotonic
        self._wall = wall or _time.time
        self._marker_path = marker_path
        self._step_threshold_s = step_threshold_s
        self._lock = threading.Lock()
        self._started_mono = self._mono()
        self._offset = self._wall() - self._started_mono
        self.steps: list[ClockStep] = []

    # -- the clock that does not lie ---------------------------------------

    def mono(self) -> float:
        return self._mono()

    def uptime_s(self) -> float:
        """Since the PROCESS started (contract 3.10), from the monotonic clock."""
        return max(0.0, self._mono() - self._started_mono)

    # -- the clock that might ----------------------------------------------

    def wall(self) -> float:
        return self._wall()

    def wall_clock_synced(self) -> bool:
        """Marker present AND the value is not absurd. Both, or it is False."""
        if self._wall() < WALL_SANE_FLOOR_S:
            return False
        try:
            return os.path.exists(self._marker_path)
        except OSError:
            return False

    def poll(self) -> ClockStep | None:
        """Look for a step. Call it on every tick; it is two clock reads.

        Returns the step it found, so the caller can log it once with the
        size in it, and appends it to `steps` so a status frame can say how
        many times this process has watched the clock jump under it.
        """
        with self._lock:
            now_mono = self._mono()
            now_wall = self._wall()
            offset = now_wall - now_mono
            delta = offset - self._offset
            if abs(delta) < self._step_threshold_s:
                return None
            step = ClockStep(
                at_mono_s=now_mono,
                delta_s=delta,
                from_wall_s=now_mono + self._offset,
                to_wall_s=now_wall,
            )
            self._offset = offset
            self.steps.append(step)
            return step

    # -- translating one into the other ------------------------------------

    def wall_at(self, mono_s: float) -> float:
        """The wall time a monotonic instant corresponds to, at today's offset.

        Deliberately recomputed from the CURRENT offset rather than stored
        per frame: after a step, the right answer for a frame captured before
        it is the one the new offset gives, because the old one was wrong.
        """
        with self._lock:
            return mono_s + self._offset

    def iso_at(self, mono_s: float) -> str | None:
        """ISO-8601 UTC with milliseconds, or None when we do not know the time.

        None is the point of this function. A caller that wants a string
        whatever happens gets to say so by falling back itself, in the open.
        """
        if not self.wall_clock_synced():
            return None
        return iso_ms_from_epoch(self.wall_at(mono_s))

    def snapshot(self) -> dict[str, object]:
        """What the local surface and the journal say about the clocks."""
        return {
            "uptime_s": round(self.uptime_s(), 3),
            "mono_s": round(self.mono(), 6),
            "wall_clock_synced": self.wall_clock_synced(),
            "wall_s": round(self.wall(), 3),
            "clock_steps": len(self.steps),
            "last_step_s": round(self.steps[-1].delta_s, 3) if self.steps else None,
        }


def iso_ms_from_epoch(epoch_s: float) -> str:
    """The same spelling as `body.frames.iso_ms`, from an epoch float.

    Written here rather than imported from `frames` in the other direction so
    that `frames` stays the pure protocol module Part A made it; the
    conformance test pins the spelling on both sides already.
    """
    moment = _dt.datetime.fromtimestamp(epoch_s, _dt.UTC)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"
