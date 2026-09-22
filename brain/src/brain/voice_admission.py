"""Task 57: the onset publisher's effective state precedes turn admission.

Read the process's task-54 writer (the source of speech-onset.json), including
its deadline. No file round trip, new deadline, or dependency on perception.
A missing/broken observation fails open. Admitted voice runs remain protected
past the onset ceiling by the run engine's existing lifecycle/watchdog.
"""
from __future__ import annotations

import asyncio
import contextlib
from typing import Any

from .gateway import AmbientAborted, AmbientHeld
from .speech_onset import writer

POLL_S = 0.05


class VoiceAdmission:
    def __init__(self, brain: Any, *, enabled: bool = True) -> None:
        self.brain = brain
        self.enabled = enabled
        self.warm_held = 0
        self.warm_aborted = 0
        self.read_errors = 0

    def busy(self) -> bool:
        if not self.enabled:
            return False
        try:
            state = writer().snapshot()
            if state['enabled'] and state['busy_effective']:
                return True
        except Exception:  # this observation cannot erase the independent run guard
            self.read_errors += 1
        try:
            engine = self.brain.engine
            return bool(engine is not None and engine.voice_in_flight())
        except Exception:
            self.read_errors += 1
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
