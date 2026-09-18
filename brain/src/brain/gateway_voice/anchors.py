"""**Where a `[EMOTION:x]` tag stood, handed to the socket that has the clock.**

Task 44. `docs/rules/body-audio.md` section 22, and the one hop it needs.

THE RULE BEING RESTORED, IN ONE LINE. The old app made `[EMOTION:x]` a
positioned mark and fired it when *playback* reached that position
(`RRRobot/robot/src/rrrobot/audio_subprocess.py:669-713`); the v2 frame tap
fires on the *text*, which arrives seconds earlier. Ryan, 2026-09-18: *"it's
critical that the emotions play at the exact point in the audio where the tags
appear, no matter what other pipeline mechanics are causing dynamic latency."*

WHY A REGISTRY AND NOT A CALL. The tap (`brain/body/emotion.py`) wraps the run
engine's `broadcast` and knows the tag and its character offset. The sample
counter that turns an offset into an anchor -- `VoiceSession._pcm_bytes` -- is
on the **voice socket**, which is a different object with a different lifetime,
reached from `brain/app.py` through neither. There is no object the two already
share, so this is a registry keyed by session id: the same shape and the same
argument as `gateway_voice/playback.PLAYBACK` and `gateway_voice/heard.HEARD`,
both of which exist because a body-side writer and a voice-side reader had no
other way to meet.

THE HANDOFF IS AN OFFER, NEVER A COMMAND. `offer` returns False when nothing is
listening -- no voice socket, a `?speak=0` measurement socket, a socket that is
not the driven speaker -- and the tap then emits the frame at once with
`anchor_samples` absent, which is the behaviour of every build before this one.
**The tap must never be made to depend on a socket being there**: an expression
that arrives early is a worse robot, an expression that never arrives is a
broken one.

ORDERING, AND WHY THE ANCHOR IS ALWAYS IN PLACE BEFORE THE CLAUSE IS CUT. The
tap runs INSIDE `broadcast`, synchronously, as the engine publishes the delta.
The speaking socket receives the same delta asynchronously, off a hub queue
(`driven.RunObserver._run` -> `client.get()` -> `on_frame`). So the tag's offer
lands before the text it belongs to reaches the cutter, always, and a clause
never goes out with an anchor still in flight behind it.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

log = logging.getLogger(__name__)

__all__ = ["ANCHORS", "AnchorRegistry", "AnchorSink"]

#: `(run_id, tag, spoken_offset, emit) -> was it taken`. `emit` is called with
#: the anchor in samples, or with `None` if the socket decides it cannot say.
AnchorSink = Callable[[str, str, int, Callable[[int | None], None]], bool]


class AnchorRegistry:
    """session id -> the socket that can date a tag against its own audio.

    Process-wide, like `PLAYBACK` and `HEARD`. The newest registration wins,
    which is right for the same reason it is right there: the Pi opens one
    socket per reply (contract 2.3), so the last socket to take a reply is the
    one whose sample counter the reply's audio is being counted on.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sinks: dict[str, AnchorSink] = {}
        #: Offers made, and how each ended. `unclaimed` is the reading that
        #: says "these expressions went out on the old, immediate path" --
        #: which is not a fault (it is every `?speak=0` socket and every
        #: session with no voice socket at all) but is the difference between
        #: the restoration being live and being wired.
        self.offered = 0
        self.taken = 0
        self.unclaimed = 0
        self.errors = 0

    def attach(self, session_id: str, sink: AnchorSink) -> None:
        with self._lock:
            self._sinks[session_id] = sink

    def detach(self, session_id: str, sink: AnchorSink) -> None:
        """Idempotent, and a stale detach is a no-op.

        `HEARD.detach_speaker`'s rule, for `HEARD`'s reason: a socket going
        away must not unhook the socket that replaced it.
        """
        with self._lock:
            if self._sinks.get(session_id) is sink:
                self._sinks.pop(session_id, None)

    def offer(
        self,
        session_id: str,
        run_id: str,
        tag: str,
        spoken_offset: int,
        emit: Callable[[int | None], None],
    ) -> bool:
        """Offer one tag's position to whoever is speaking this session.

        True means a socket took it and owes the frame. False means nothing
        did, and the caller must emit now -- see the module docstring.

        Never raises: a sink that throws is counted, logged and answered
        False, so a fault inside the voice session costs the expression its
        timing and never its existence.
        """
        with self._lock:
            sink = self._sinks.get(session_id)
        self.offered += 1
        if sink is None:
            self.unclaimed += 1
            return False
        try:
            took = bool(sink(run_id, tag, int(spoken_offset), emit))
        except Exception:  # noqa: BLE001 - never break the broadcast
            self.errors += 1
            log.exception("anchors: the sink for session %s raised", session_id)
            return False
        if not took:
            self.unclaimed += 1
        else:
            self.taken += 1
        return took

    def clear(self) -> None:
        with self._lock:
            self._sinks.clear()
        self.offered = self.taken = self.unclaimed = self.errors = 0

    def snapshot(self) -> dict[str, Any]:
        """For `/health`: is the restoration actually carrying traffic?"""
        with self._lock:
            sessions = sorted(self._sinks)
        return {
            "sessions": sessions,
            "offered": self.offered,
            "taken": self.taken,
            "unclaimed": self.unclaimed,
            "errors": self.errors,
        }


#: One per process. See `AnchorRegistry`.
ANCHORS = AnchorRegistry()
