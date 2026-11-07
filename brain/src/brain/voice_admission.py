"""Task 57: the onset publisher's effective state precedes turn admission.

Read the process's task-54 writer (the source of speech-onset.json), including
its deadline. No file round trip, new deadline, or dependency on perception.
A missing/broken observation fails open. Admitted voice runs remain protected
past the onset ceiling by the run engine's existing lifecycle/watchdog.
"""
from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Callable
from typing import Any

from .gateway import AmbientAborted, AmbientHeld
from .row_keys import SWALLOWED_SITE_ADMISSION_ENGINE, SWALLOWED_SITE_ADMISSION_ONSET
from .speech_onset import writer

POLL_S = 0.05
#: Task 123: `busy` is polled every `POLL_S`, so a read that keeps raising
#: would write twenty rows a second. One row per site per this interval; the
#: rest are counted in `swallow_suppressed`.
SWALLOW_EVERY_S = 60.0


class VoiceAdmission:
    def __init__(self, brain: Any, *, enabled: bool = True,
                 monotonic: Callable[[], float] = time.monotonic) -> None:
        self.brain = brain
        self.enabled = enabled
        self.warm_held = 0
        self.warm_aborted = 0
        self.read_errors = 0
        self._monotonic = monotonic
        self._swallow_last: dict[str, float] = {}
        #: Rows NOT written because the site wrote one inside `SWALLOW_EVERY_S`.
        self.swallow_suppressed: dict[str, int] = {}

    def _swallowed(self, site: str, exc: BaseException) -> None:
        """Task 123: the brain's swallowed-exception row, one per site a minute.

        Never raises: it is called from inside the handlers below, whose whole
        contract is that the caller never sees a failure (`_record_swallow`
        does not raise either)."""
        now = self._monotonic()
        last = self._swallow_last.get(site)
        if last is not None and now - last < SWALLOW_EVERY_S:
            self.swallow_suppressed[site] = self.swallow_suppressed.get(site, 0) + 1
            return
        self._swallow_last[site] = now
        record = getattr(self.brain, "_record_swallow", None)
        if callable(record):
            record(site, exc)

    def busy(self) -> bool:
        if not self.enabled:
            return False
        try:
            state = writer().snapshot()
            #: BRIEF 387: an onset the classifier ruled OVERHEARD is not a turn
            #: of his: no run is coming, so there is nothing to clear the way
            #: for, and `mind.say`'s "voice turn" refusal (30 in a child that
            #: heard only the room) reads this valve. The robot's own reply
            #: still holds it (`SpeechHold.hold`), and so does any run.
            if (state['enabled'] and state['busy_effective']
                    and not state.get('overheard')):
                return True
        except Exception as exc:  # this observation cannot erase the independent run guard
            self.read_errors += 1
            self._swallowed(SWALLOWED_SITE_ADMISSION_ONSET, exc)
        try:
            engine = self.brain.engine
            return bool(engine is not None and engine.voice_in_flight())
        except Exception as exc:
            self.read_errors += 1
            self._swallowed(SWALLOWED_SITE_ADMISSION_ENGINE, exc)
            return False

    async def run_warm(self, issue: Any) -> None:
        """Bounded to the request's own deadline; cancel and join our child.

        The gateway's existing abort closes the HTTP stream and labels its
        ledger row correctly. Only warm consumers are selected; an onset is
        not an admitted turn and must not drop per-session deferred work.
        """
        if self.busy():
            raise AmbientHeld('speech onset or voice run', tier='a', priority=1,
                              consumer='warm', reason='voice admission')
        task = asyncio.create_task(issue())
        try:
            while not task.done():
                await asyncio.wait({task}, timeout=POLL_S)
                if not task.done() and self.busy():
                    self.warm_aborted += 1
                    abort = getattr(self.brain.gateway, 'abort_ambient', None)
                    if callable(abort):
                        abort(tier='a', reason='speech onset', consumer='warm')
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError, AmbientAborted):
                        await task
                    raise AmbientAborted('warm aborted on speech onset', tier='a',
                                         priority=1, consumer='warm')
            await task
        finally:
            if not task.done():
                task.cancel()
            with contextlib.suppress(asyncio.CancelledError, AmbientAborted):
                await task

    def health(self) -> dict[str, Any]:
        hold = self.brain._speech_hold()
        counts = getattr(hold, 'held_by', {})
        return dict(enabled=self.enabled, busy=self.busy(), warm_held=self.warm_held,
                    warm_aborted=self.warm_aborted, read_errors=self.read_errors,
                    appraiser_held=sum(v for k, v in counts.items()
                                       if k.startswith('mind_appraise')
                                       or k == 'gateway:appraiser'))
