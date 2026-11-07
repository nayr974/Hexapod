"""One voice at a time: which reply is speaking, and which are waiting.

Task 30 Part C. Ryan's rule, 2026-09-11 16:10Z: **a new reply admitted while
the robot is speaking waits for the current reply to finish (queue); a
barge-in cancels the speaking reply and clears the queue.**

WHAT WENT WRONG WITHOUT IT. Results 28 Part G: two spoken runs on one session
stream into the one TTS engine and both starve. "Last speaker wins"
(`driven.RunObserver.claim`) governs only which socket paces decode -- each
driven socket keeps its own TTS connection and its own clause queue, so both
synthesise at once. Seen live on 3 of 7 harness runs the same evening: **two
sockets synthesised and sent the same reply in full, ~4 s apart.**

WHERE IT LIVES AND WHY HERE. The microphone socket, the speaking socket and
the run engine are three different objects, and on the deployed topology the
first two are different *sockets*: the Pi opens one socket per reply (contract
2.3) while the mic socket runs for the session's life. So the floor is a
process-wide registry keyed by session id, exactly as `turn.heard.HEARD` and
`turn.pacing.PROGRESS` are -- the sockets write it, and no socket takes a new
constructor argument for it. It is deliberately NOT a field on
`driven.RunObserver`: that object is the hub subscription and the run's text,
and the floor outranks it (a socket may hold the floor with no run attached at
all, which is what the stale-holder eviction below is for).

**Everything here is synchronous bookkeeping.** Admitting, releasing and
barging return the sockets the caller must then act on, and the caller awaits.
That keeps the lock off the await path, keeps this module free of any import
from `brain.turn`, and makes the whole of it testable without a loop.

THE ONE PROBE. A holder is asked `holds_floor()` before its claim is believed,
because a socket that died without releasing would otherwise mute the session
for good -- the worst failure this module could have. The probe reads
attributes and returns; it must not block and must not raise (a raise is read
as "gone", the same bargain `heard.HeardRegistry.speaking` makes).
"""

from __future__ import annotations

import dataclasses
import logging
import threading
from typing import Protocol

log = logging.getLogger(__name__)

#: **How many replies may wait behind the one that is speaking.** Two, from the
#: brief: "The queue is per session and bounded (two; the third replaces the
#: second, recorded)." The head of the queue is the reply that will be spoken
#: next and is never displaced; a third arrival takes the *tail* slot, because
#: of two replies neither of which has been heard the newer one is the one that
#: answers what the person just said.
QUEUE_MAX = 2

#: `Admission.grant`: this socket speaks now.
GRANT_FLOOR = "floor"
#: `Admission.grant`: another reply is speaking; this one waits.
GRANT_QUEUED = "queued"

#: `drop_speech` reasons, and the `why` of the `speech_dropped` ledger row
#: (`brain/turn/why.py`). A closed set.
DROP_BARGE = "barge"
DROP_QUEUE_REPLACED = "queue_replaced"
DROP_RUN_TERMINAL = "run_terminal"

#: `drop_speech` roles: was this reply the one being spoken, or one waiting?
ROLE_SPEAKING = "speaking"
ROLE_QUEUED = "queued"


class Speaker(Protocol):
    """What a driven socket offers the floor. `VoiceSession` implements it."""

    socket_id: str

    def holds_floor(self) -> bool:
        """Is this socket still a reply in progress? Never blocks, never raises.

        The brief's test, verbatim: "a socket attached and not yet at its
        terminal". False means the floor may be taken from it.
        """
        ...

    async def take_floor(self) -> None:
        """Start speaking: the reply ahead of this one has sent its last audio."""
        ...

    async def drop_speech(
        self, why_: str, *, role: str, barge_run_id: str | None = None, queue_depth: int = 0
    ) -> None:
        """This reply will not be spoken. `role` is `ROLE_SPEAKING` or `ROLE_QUEUED`.

        `why_` for the module `brain.turn.why`, which the implementation reads
        it from and which would otherwise be shadowed at the one call site that
        needs both.

        `gate` is task 39 Part E's: the `BargeVerdict.as_row()` of the gate
        table that admitted this barge, or None when the barge came from
        somewhere else (the body's own `chat.abort` reaching a run's terminal,
        which is how the deployed Pi delivers one). It travels WITH the barge
        rather than being looked up, because the socket that decided and the
        socket that is silenced are different sockets on the deployed topology
        -- the Pi opens one per reply -- and a registry keyed by session would
        have to guess which barge a late drop belonged to.
        """
        ...


@dataclasses.dataclass(frozen=True, slots=True)
class Admission:
    """What `admit` decided, and the two awaits it leaves to its caller.

    `promoted` is the stale-holder recovery and is almost always None: it is
    the socket at the head of the queue when the holder turned out to be gone,
    and the caller must give it the floor before speaking itself.
    """

    grant: str
    holder: Speaker | None = None
    evicted: Speaker | None = None
    promoted: Speaker | None = None
    #: How many replies were waiting *after* this admission settled.
    depth: int = 0

    @property
    def queued(self) -> bool:
        return self.grant == GRANT_QUEUED


@dataclasses.dataclass(frozen=True, slots=True)
class Barge:
    """The floor, emptied. Everything in it is the caller's to end."""

    holder: Speaker | None = None
    waiting: tuple[Speaker, ...] = ()

    @property
    def any(self) -> bool:
        return self.holder is not None or bool(self.waiting)


class SpeechFloor:
    """Session id -> the socket speaking, and the sockets waiting behind it.

    Locked for the reason `SpeechProgress` and `HeardRegistry` are: the writers
    are the voice gateway's socket tasks and the run observer's pump, they are
    on one loop today, and there is no reason for the type to depend on that
    staying true. The liveness probe is called with the lock held and is
    contractually non-blocking (see the module docstring).
    """

    __slots__ = ("_floor", "_lock", "_queues", "queue_max")

    def __init__(self, queue_max: int = QUEUE_MAX) -> None:
        #: Per instance, so a test can prove the bound without monkeypatching
        #: a module constant.
        self.queue_max = max(0, int(queue_max))
        self._floor: dict[str, Speaker] = {}
        self._queues: dict[str, list[Speaker]] = {}
        self._lock = threading.Lock()

    # -- the probe ---------------------------------------------------------

    @staticmethod
    def _live(speaker: Speaker | None) -> bool:
        if speaker is None:
            return False
        try:
            return bool(speaker.holds_floor())
        except Exception:  # noqa: BLE001 - a socket that cannot answer is gone
            log.debug("the floor probe for %r failed", speaker, exc_info=True)
            return False

    def _settle(self, session_id: str) -> Speaker | None:
        """Drop a holder that is gone and promote the queue's head. Under lock.

        Returns the socket the caller must hand the floor to, or None. This is
        the only path by which a dead holder can be replaced, and it runs at
        every admission and every release, so a session cannot be left mute by
        a socket that died without releasing.
        """
        holder = self._floor.get(session_id)
        if self._live(holder):
            return None
        if holder is not None:
            log.info(
                "voice: the floor's holder %s on %s is gone; the queue moves up",
                getattr(holder, "socket_id", "?"),
                session_id,
            )
            self._floor.pop(session_id, None)
        queue = self._queues.get(session_id) or []
        while queue:
            nxt = queue.pop(0)
            if self._live(nxt):
                self._floor[session_id] = nxt
                return nxt
        return None

    # -- admission ---------------------------------------------------------

    def admit(self, session_id: str, speaker: Speaker) -> Admission:
        """**Item 1: may this reply's speech start now?**

        The floor is free -> it starts. Another reply is speaking -> this one
        waits, its text accumulating in the socket that asked, and it starts
        when the current reply's last audio is sent. A third waiter replaces
        the second (`QUEUE_MAX`), and the replaced one is handed back as
        `evicted` for the caller to end and record.

        Re-admitting a socket that already has the floor or a queue slot is a
        no-op that reports what it already has: `attach_driven` is guarded
        against a second `tts` request, and this is the same guarantee one
        level down.
        """
        with self._lock:
            promoted = self._settle(session_id)
            holder = self._floor.get(session_id)
            queue = self._queues.setdefault(session_id, [])
            if holder is speaker:
                return Admission(GRANT_FLOOR, holder=speaker, promoted=promoted,
                                 depth=len(queue))
            if any(s is speaker for s in queue):
                return Admission(GRANT_QUEUED, holder=holder, promoted=promoted,
                                 depth=len(queue))
            if holder is None:
                self._floor[session_id] = speaker
                return Admission(GRANT_FLOOR, holder=speaker, promoted=promoted,
                                 depth=len(queue))
            evicted: Speaker | None = None
            queue.append(speaker)
            if len(queue) > self.queue_max:
                # The third replaces the SECOND, not the first: the head is the
                # reply that speaks next and displacing it would reorder the
                # conversation. `queue[-2]` is the one this arrival displaces.
                evicted = queue.pop(-2)
            return Admission(
                GRANT_QUEUED, holder=holder, evicted=evicted, promoted=promoted,
                depth=len(queue),
            )

    # -- release -----------------------------------------------------------

    def release(self, session_id: str, speaker: Speaker) -> Speaker | None:
        """This socket is done (or gone). Returns the socket to promote, if any.

        A stale release is a no-op, the rule `RunObserver.release` and
        `HeardRegistry.detach_speaker` both keep: a socket that was replaced
        cannot unhook the socket that replaced it.
        """
        with self._lock:
            queue = self._queues.get(session_id)
            if queue:
                self._queues[session_id] = [s for s in queue if s is not speaker]
            if self._floor.get(session_id) is not speaker:
                return self._settle(session_id)
            self._floor.pop(session_id, None)
            waiting = self._queues.get(session_id) or []
            while waiting:
                nxt = waiting.pop(0)
                if self._live(nxt):
                    self._floor[session_id] = nxt
                    return nxt
            return None

    def drop(self, session_id: str, speaker: Speaker) -> None:
        """Take a waiting socket out of the queue without promoting anything."""
        with self._lock:
            queue = self._queues.get(session_id)
            if queue:
                self._queues[session_id] = [s for s in queue if s is not speaker]

    # -- the barge ---------------------------------------------------------

    def barge(self, session_id: str, *, run_id: str | None = None) -> Barge:
        """**Item 2: the floor is cleared for the person who just spoke.**

        Empties the session: the speaking socket and every waiting one come
        back, in that order, and the caller ends each of them. Nothing is
        promoted -- that is the whole point, "the new turn is then the only
        speaker" -- and the turn the Pi submitted behind the barge finds an
        empty floor when its own socket attaches.
        """
        with self._lock:
            holder = self._floor.pop(session_id, None)
            waiting = tuple(self._queues.pop(session_id, ()) or ())
        if holder is not None or waiting:
            log.info(
                "voice: barge on %s (run %s) clears the speaker and %d queued",
                session_id, run_id or "?", len(waiting),
            )
        return Barge(holder=holder, waiting=waiting)

    # -- reads -------------------------------------------------------------

    def holder(self, session_id: str) -> Speaker | None:
        with self._lock:
            holder = self._floor.get(session_id)
            return holder if self._live(holder) else None

    def waiting(self, session_id: str) -> tuple[Speaker, ...]:
        with self._lock:
            return tuple(self._queues.get(session_id) or ())

    def depth(self, session_id: str) -> int:
        with self._lock:
            return len(self._queues.get(session_id) or ())

    # -- lifecycle ---------------------------------------------------------

    def forget(self, session_id: str) -> None:
        """The last voice socket on this session is gone; nothing is speaking."""
        with self._lock:
            self._floor.pop(session_id, None)
            self._queues.pop(session_id, None)

    def clear(self) -> None:
        """Empty the whole registry. Tests, and nothing else."""
        with self._lock:
            self._floor.clear()
            self._queues.clear()


#: The process-wide floor. `gateway_voice/session.py` admits and releases on it
#: and `gateway_voice/driven.py` barges it; nothing constructs a second one but
#: a test.
FLOOR = SpeechFloor()


#: BRIEF 388. What decided a gateway barge, closed: `onset` is the Silero arm
#: (task 39 Part E, unchanged), `partial` and `commit` are his words on a turn
#: that never armed one. The same words ride the `speech_dropped` row as
#: `barge_trigger` (`gates.BargeVerdict.as_row`).
BARGE_TRIGGER_ONSET = "onset"
BARGE_TRIGGER_PARTIAL = "partial"
BARGE_TRIGGER_COMMIT = "commit"
BARGE_TRIGGERS: tuple[str, ...] = (
    BARGE_TRIGGER_ONSET, BARGE_TRIGGER_PARTIAL, BARGE_TRIGGER_COMMIT,
)


class SpeechCounts:
    """BRIEF 388: `/health.voice.barges`. Barges by trigger, replies never spoken.

    Two witnesses of "never spoken", kept apart because they are different
    instruments and one reply can reach both:

      `body_refused`    the body said so: a `speaker_report` with
                        `end_reason: refused` (body 0.8.17), by `refused_why`.
      `never_attached`  the brain saw it: a run with words reached `final` and
                        the session's next run began with no socket ever
                        handed its text (`driven.RunObserver._begin`). This is
                        the one that reads the fault on a body older than
                        0.8.17, which refuses nothing and asks for nothing.

    Process lifetime, like every other counter on `/health.voice`; never
    raises; locked for `SpeechFloor`'s reason.
    """

    __slots__ = ("_barges", "_echo_refused", "_last", "_lock", "_never_attached",
                 "_refused")

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._barges: dict[str, int] = dict.fromkeys(BARGE_TRIGGERS, 0)
        self._refused: dict[str, int] = {}
        self._never_attached = 0
        self._last: dict | None = None
        #: BRIEF 389: committed one- or two-word turns ruled the robot's own
        #: voice coming back (`gates.REASON_ECHO_SHORT`), which barged nothing.
        self._echo_refused = 0

    def note_echo_refused(self) -> None:
        with self._lock:
            self._echo_refused += 1

    def note_barge(self, trigger: str) -> None:
        with self._lock:
            key = trigger if trigger in self._barges else BARGE_TRIGGER_ONSET
            self._barges[key] += 1

    def note_refused(self, run_id: str | None, why: str | None) -> None:
        key = str(why or "unknown")
        with self._lock:
            self._refused[key] = self._refused.get(key, 0) + 1
            self._last = {"run_id": run_id, "session_id": None, "chars": None,
                          "why": f"body_refused:{key}"}

    def note_never_attached(self, run_id: str | None, session_id: str | None,
                            chars: int) -> None:
        with self._lock:
            self._never_attached += 1
            self._last = {"run_id": run_id, "session_id": session_id,
                          "chars": int(chars), "why": "never_attached"}

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "barges": dict(self._barges),
                "echo_refused": self._echo_refused,
                "never_spoken": {
                    "body_refused": sum(self._refused.values()),
                    "body_refused_by_why": dict(self._refused),
                    "never_attached": self._never_attached,
                    "last": None if self._last is None else dict(self._last),
                },
            }

    def clear(self) -> None:
        """Tests, and nothing else."""
        with self._lock:
            self._barges = dict.fromkeys(BARGE_TRIGGERS, 0)
            self._refused = {}
            self._never_attached = 0
            self._last = None
            self._echo_refused = 0


#: The process's one set of counts.
SPEECH_COUNTS = SpeechCounts()


async def barge(session_id: str, *, run_id: str | None = None,
                floor: SpeechFloor | None = None, gate: dict | None = None) -> Barge:
    """Clear the floor and end everything that was on it. The one barge path.

    Called from `driven.RunObserver.on_frame` when the body's abort reaches a
    run's terminal -- that abort *is* the Pi's barge-in, as it delivers it
    today, and the gateway adds no judgement of its own about whether the
    speech was addressed to the robot (`docs/rules/voice-gateway.md` 4; the
    addressed-or-overheard question is deferred until perception exists).

    TASK 39 PART E ADDED A SECOND CALLER: the gateway's own barge, now that the
    decision lives in `gates.py`. Before this part the gateway's barge cancelled
    only the deciding socket's TTS and left the queue alone, so a barge would
    have silenced the speaking reply and let the next queued one start talking
    over the person who interrupted -- which is the opposite of results 30
    Part C's ruling ("a barge-in cancels the speaking reply and clears the
    queue", Ryan, 2026-09-11 16:10Z). `gate` is that caller's evidence.

    The speaking reply goes through the socket's existing cancel path and the
    waiting ones are dropped, each with its own `speech_outcome` and its own
    `speech_dropped` ledger row. One socket's failure never stops the next:
    the robot talking over the person is exactly what this is here to end.
    """
    hit = (floor or FLOOR).barge(session_id, run_id=run_id)
    depth = len(hit.waiting)
    if hit.holder is not None:
        try:
            await hit.holder.drop_speech(
                DROP_BARGE, role=ROLE_SPEAKING, barge_run_id=run_id,
                queue_depth=depth, gate=gate,
            )
        except Exception:  # noqa: BLE001 - the queue is still cleared
            log.exception("voice: cancelling the speaking reply for a barge failed")
    for speaker in hit.waiting:
        try:
            await speaker.drop_speech(
                DROP_BARGE, role=ROLE_QUEUED, barge_run_id=run_id,
                queue_depth=depth, gate=gate,
            )
        except Exception:  # noqa: BLE001
            log.exception("voice: dropping a queued reply for a barge failed")
    return hit


__all__ = [
    "BARGE_TRIGGERS",
    "BARGE_TRIGGER_COMMIT",
    "BARGE_TRIGGER_ONSET",
    "BARGE_TRIGGER_PARTIAL",
    "DROP_BARGE",
    "DROP_QUEUE_REPLACED",
    "DROP_RUN_TERMINAL",
    "FLOOR",
    "GRANT_FLOOR",
    "GRANT_QUEUED",
    "QUEUE_MAX",
    "ROLE_QUEUED",
    "ROLE_SPEAKING",
    "SPEECH_COUNTS",
    "Admission",
    "Barge",
    "Speaker",
    "SpeechCounts",
    "SpeechFloor",
    "barge",
]
