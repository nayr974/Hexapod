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

__all__ = [
    "ANCHORS",
    "DECLINE_REASONS",
    "MAX_HELD_PER_SESSION",
    "AnchorRegistry",
    "AnchorSink",
]

#: `(run_id, tag, spoken_offset, emit) -> was it taken`. `emit` is called with
#: the anchor in samples, or with `None` if the socket decides it cannot say.
AnchorSink = Callable[[str, str, int, Callable[[int | None], None]], bool]

#: `(run_id | None) -> None`. The socket's side of a run's terminal: release
#: every anchor it holds for that run when the run is not the one it is
#: speaking, undated, at the moment the run ends. `None` means "every run that
#: is not the one being spoken".
AnchorRelease = Callable[[str | None], None]

#: TASK 44, THE DECLINE INSTRUMENT. Every way an offer can fail to be dated,
#: counted separately and shown on `/health`.
#:
#: WHY THIS EXISTS. On 2026-09-18 three live replies read `offered 3, taken 0,
#: unclaimed 3` and that was the whole record: `unclaimed` counted *both* "no
#: socket was listening" and "a socket was listening and said no", which are
#: different faults with different fixes, and telling them apart cost four
#: separate reads of the journal. `no_sink` is this registry's own; the other
#: six are the guards in `session.VoiceSession._offer_anchor`, reported here
#: through `note_decline`, so one page answers "why is nothing anchored".
DECLINE_REASONS = (
    "closed",
    "not_speaks",
    "driven_done",
    "tts_failed",
    "run_mismatch",
    "cap",
    "no_sink",
)

#: How many offers one session may hold while it waits for the socket that
#: will speak their run. Twice the tap's own `MAX_FRAMES_PER_RUN`, the same
#: bound and the same reason as `session.MAX_PENDING_ANCHORS`: past it the
#: offer goes out at once rather than growing a list.
MAX_HELD_PER_SESSION = 32


class _Held:
    """One offer waiting for the socket that will speak its run.

    THE REPLY-1 CASE, 2026-09-18. `attach` runs inside the *per-reply* driven
    `tts` request (`session.py`, `attach_driven`), hours after the socket
    itself connected, so the session's very first tag -- and every tag of a run
    whose request has not arrived yet -- was offered to a registry with no sink
    in it at all and went out early. Holding it for the length of one run is
    the difference between a frame that is dated and a frame that is not.
    """

    __slots__ = ("run_id", "tag", "offset", "emit")

    def __init__(
        self, run_id: str, tag: str, offset: int,
        emit: Callable[[int | None], None],
    ) -> None:
        self.run_id = run_id
        self.tag = tag
        self.offset = offset
        self.emit = emit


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
        #: The sink's release hook, kept beside it: a run that ends without
        #: this socket speaking it must give its anchors back at the terminal.
        self._releases: dict[str, AnchorRelease] = {}
        #: TASK 44 THE REGISTRY HALF. session id -> how many voice sockets are
        #: open on it that could become its driven speaker, and the offers
        #: being held for it until one does. `attach` is inside the per-reply
        #: driven request, so without this every run's tags reach an empty
        #: registry and go out early -- which is what reply 1 did on
        #: 2026-09-18 and what `no_sink` now says out loud.
        self._holding: dict[str, int] = {}
        self._held: dict[str, list[_Held]] = {}
        #: Offers made, and how each ended. `unclaimed` is the reading that
        #: says "these expressions went out on the old, immediate path" --
        #: which is not a fault (it is every `?speak=0` socket and every
        #: session with no voice socket at all) but is the difference between
        #: the restoration being live and being wired.
        self.offered = 0
        self.taken = 0
        self.unclaimed = 0
        self.errors = 0
        #: Offers deferred because the run's socket had not asked yet, and
        #: those a run's terminal released undated because it never did. `late`
        #: is the cost of the hold and is bounded by one run's length.
        self.held = 0
        self.late = 0
        #: Why an offer was not dated, one counter per guard. See
        #: `DECLINE_REASONS`.
        self.declines: dict[str, int] = dict.fromkeys(DECLINE_REASONS, 0)

    # ------------------------------------------------- the session's presence

    def open(self, session_id: str) -> None:
        """A voice socket that could become this session's speaker is up.

        Counted rather than flagged: two sockets on one session is the
        ordinary topology while a reply drains (`driven.RunObserver._begin`),
        and the hold ends with the LAST of them, not the first.
        """
        with self._lock:
            self._holding[session_id] = self._holding.get(session_id, 0) + 1

    def close(self, session_id: str) -> None:
        """The last such socket is gone: nothing will date what is held.

        The held offers go out undated HERE rather than being dropped -- the
        module's own rule, "an expression that never arrives is a broken one".
        """
        with self._lock:
            left = self._holding.get(session_id, 0) - 1
            if left > 0:
                self._holding[session_id] = left
                return
            self._holding.pop(session_id, None)
            held = self._held.pop(session_id, [])
        self._emit_now(held, why="the session's last voice socket closed")

    # -------------------------------------------------------------- the sink

    def attach(
        self,
        session_id: str,
        sink: AnchorSink,
        *,
        run_id: str | None = None,
        release: AnchorRelease | None = None,
    ) -> None:
        """Register the sink, and hand it everything held for the run it begins.

        `run_id` is the run this socket is about to speak -- at the driven
        attach, the session's current run. Anything held for that run was
        offered before the request arrived and is exactly what this socket can
        still date; anything held for another run stays held for its own
        socket, or is released at its terminal.
        """
        with self._lock:
            self._sinks[session_id] = sink
            if release is not None:
                self._releases[session_id] = release
            mine, keep = _split(self._held.get(session_id, []), run_id)
            if keep:
                self._held[session_id] = keep
            else:
                self._held.pop(session_id, None)
        stranded = []
        for item in mine:
            try:
                took = bool(sink(item.run_id, item.tag, item.offset, item.emit))
            except Exception:  # noqa: BLE001 - never break an attach
                self.errors += 1
                log.exception("anchors: the sink for session %s raised", session_id)
                took = False
            if took:
                self.taken += 1
            else:
                stranded.append(item)
        if stranded:
            # The socket is there and said no. The frame is still owed.
            self._emit_now(stranded, why="the attaching socket declined them")

    def detach(self, session_id: str, sink: AnchorSink) -> None:
        """Idempotent, and a stale detach is a no-op.

        `HEARD.detach_speaker`'s rule, for `HEARD`'s reason: a socket going
        away must not unhook the socket that replaced it.

        **`==`, not `is`, and that is a fix (2026-09-18).** The sink is a BOUND
        METHOD (`session._offer_anchor`), and Python builds a new bound-method
        object on every attribute access, so `attach(self._offer_anchor)` and
        `detach(self._offer_anchor)` were never the same object and this branch
        could not be taken: every socket that ever attached stayed registered
        for the life of the process, and a closed one went on being offered its
        session's tags. Two bound methods are `==` when they are the same
        function on the same instance, which is the comparison this wants and
        the one `HEARD.detach_speaker` already makes (`turn/heard.py:266`).
        """
        with self._lock:
            current = self._sinks.get(session_id)
            if current is not None and current == sink:
                self._sinks.pop(session_id, None)
                self._releases.pop(session_id, None)

    def note_decline(self, reason: str) -> bool:
        """A sink declined, and said which guard did it. **Always False.**

        Written as a return value -- `return ANCHORS.note_decline("cap")` --
        so a guard cannot be counted without also being answered, which is the
        shape of fault this instrument exists to make visible.
        """
        with self._lock:
            self.declines[reason] = self.declines.get(reason, 0) + 1
        return False

    # ------------------------------------------------------------- the offer

    def offer(
        self,
        session_id: str,
        run_id: str,
        tag: str,
        spoken_offset: int,
        emit: Callable[[int | None], None],
    ) -> bool:
        """Offer one tag's position to whoever is speaking this session.

        True means the frame is owed by somebody -- a socket took it, or this
        registry is holding it for the socket that will. False means nothing
        did, and the caller must emit now -- see the module docstring.

        Never raises: a sink that throws is counted, logged and answered
        False, so a fault inside the voice session costs the expression its
        timing and never its existence.
        """
        with self._lock:
            sink = self._sinks.get(session_id)
            holding = self._holding.get(session_id, 0) > 0
        self.offered += 1
        if sink is None:
            if holding:
                return self._hold(session_id, run_id, tag, spoken_offset, emit)
            self.unclaimed += 1
            self.note_decline("no_sink")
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

    def _hold(
        self,
        session_id: str,
        run_id: str,
        tag: str,
        spoken_offset: int,
        emit: Callable[[int | None], None],
    ) -> bool:
        with self._lock:
            held = self._held.setdefault(session_id, [])
            if len(held) >= MAX_HELD_PER_SESSION:
                held = None  # type: ignore[assignment]
            else:
                held.append(
                    _Held(str(run_id or ""), str(tag), int(spoken_offset), emit)
                )
        if held is None:
            log.info("anchors: session %s already holds %d offers; [EMOTION:%s] "
                     "goes out unanchored", session_id, MAX_HELD_PER_SESSION, tag)
            self.unclaimed += 1
            self.note_decline("cap")
            return False
        self.held += 1
        return True

    def run_terminal(self, session_id: str, run_id: str) -> None:
        """This run is over. **Nothing held for it may outlive it.**

        Two halves, and they are the same rule at two levels: the socket gives
        back the anchors it took for a run it never spoke (a reply whose driven
        request never came, a cancel, a barge), and this registry gives back
        the ones it was holding for a socket that never asked. Both go out
        undated, at the instant it is known -- which is the fall-back the tap
        would have taken at the offer, moved to the moment the answer is real.
        """
        with self._lock:
            release = self._releases.get(session_id)
            mine, keep = _split(self._held.get(session_id, []), run_id)
            if keep:
                self._held[session_id] = keep
            else:
                self._held.pop(session_id, None)
        if release is not None:
            try:
                release(str(run_id))
            except Exception:  # noqa: BLE001 - a terminal never breaks a broadcast
                self.errors += 1
                log.exception("anchors: releasing run %s on session %s raised",
                              run_id, session_id)
        if mine:
            self.late += len(mine)
            self._emit_now(mine, why=f"run {run_id} ended with no socket to date it")

    def _emit_now(self, held: list[_Held], *, why: str) -> None:
        for item in held:
            try:
                item.emit(None)
            except Exception:  # noqa: BLE001 - an expression never breaks a run
                self.errors += 1
                log.exception("anchors: emitting a held [EMOTION:%s] failed",
                              item.tag)
        if held:
            log.info("anchors: %d held emotion frame(s) went out undated -- %s",
                     len(held), why)

    def clear(self) -> None:
        with self._lock:
            self._sinks.clear()
            self._releases.clear()
            self._holding.clear()
            self._held.clear()
        self.offered = self.taken = self.unclaimed = self.errors = 0
        self.held = self.late = 0
        self.declines = dict.fromkeys(DECLINE_REASONS, 0)

    def snapshot(self) -> dict[str, Any]:
        """For `/health`: is the restoration actually carrying traffic?

        `declines` is the reading task 44's live numbers did not have: with
        `offered 3, taken 0, unclaimed 3` and nothing else, "no socket was
        listening" and "the socket said no" were the same number.
        """
        with self._lock:
            sessions = sorted(self._sinks)
            holding = {sid: len(v) for sid, v in self._held.items() if v}
            declines = dict(self.declines)
        return {
            "sessions": sessions,
            "offered": self.offered,
            "taken": self.taken,
            "unclaimed": self.unclaimed,
            "errors": self.errors,
            #: The hold and what it cost: offers deferred for a socket that
            #: had not asked yet, and those a run's terminal had to release
            #: undated because it never did.
            "held": self.held,
            "late": self.late,
            "holding": holding,
            #: One counter per guard. `no_sink` is this registry's; the rest
            #: are the voice socket's, reported through `note_decline`.
            "declines": declines,
        }


def _split(held: list[_Held], run_id: str | None) -> tuple[list[_Held], list[_Held]]:
    """The held offers for `run_id`, and everything else.

    A held offer with no run id at all belongs to whoever asks first: it can
    never be matched to a later run, and holding it for ever is the one
    outcome the module forbids.
    """
    if run_id is None:
        return list(held), []
    mine = [h for h in held if not h.run_id or h.run_id == str(run_id)]
    keep = [h for h in held if h.run_id and h.run_id != str(run_id)]
    return mine, keep


#: One per process. See `AnchorRegistry`.
ANCHORS = AnchorRegistry()
