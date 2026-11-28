"""**What the LISTENER has heard**, as the body's `playback` frame reports it.

Task 39 Part E. Body protocol v2 contract 3.8; REWRITE-PLAN 5.2 ("Barge-in and
echo accounting in the gateway become real only with body protocol v2 in
Phase 5, which mandates one duplex socket, continuous microphone audio during
playback, and the `playback` frame").

=========================================================================
THE DISTINCTION THIS MODULE EXISTS TO MAKE IMPOSSIBLE TO GET WRONG
=========================================================================

**`audio.end` means the GATEWAY STOPPED SENDING. It does not mean the listener
stopped hearing.** Task 39 Part D found the two are up to **3 s** apart on a
256 ms ALSA dmix buffer plus the body's own queue, and changed the body so its
`audio.end` handler waits for the device to drain before it reports the end
(`body/shell/audio.py:_on_audio_end`, "The gateway has finished SENDING. The
listener has not finished HEARING.").

Every playback-keyed gate in `gates.py` inherits that finding, and the cost of
getting it wrong is not a log line: the echo check would suppress words the
user has not heard yet, and the barge-in gate would treat the robot's own tail
as finished and let the robot barge in on itself. Both are JUDGEMENT errors
that produce no error at all -- they get chased in the thresholds instead,
which is exactly what `body/shell/audio.py`'s `DevicePosition` (856-905)
records happening on the Pi.

SO IT IS MADE IMPOSSIBLE, NOT DOCUMENTED, IN FOUR PLACES:

1. `PlaybackTracker.note` **raises** on any frame whose `type` is not
   `playback`. `{"type": "audio.end"}` cannot enter this module's data path; it
   is not a playback frame and there is no argument by which it becomes one.
2. `PLAYBACK_STATES` is the contract's closed four (`start`, `position`, `end`,
   `cancelled`) and a frame carrying anything else is refused. There is no
   state named for a send.
3. **A POSITION IS ONLY EVER RETURNED FROM A PLAYBACK FRAME.**
   `PlaybackWindow.heard_through_s()` returns `None` unless a real frame from
   the device produced it, so no threshold can be computed from the gateway's
   own send state even by accident -- the number simply is not there to compare.
4. The gateway's own "am I sending" flag reaches `gates.py` under the name
   `gateway_sending`, never `speaking`, and only ever as a BOOLEAN with
   `DRAIN_GUARD_S` applied. See `Audible` below.

`tests/rules/test_playback_gates.py` walks this module and `gates.py` with
`ast` and fails on the IDENTIFIERS `_speaking`, `_utterance_open`, `speaking`
and `audio_end` -- as a name, an attribute or a parameter -- and on any
comparison against the string the gateway's end frame is spelled with. Prose is
not walked, which is deliberate: the reason a rule exists has to be sayable in
the words of the thing it refuses.

=========================================================================
`position_source`, AND THE ONE VALUE NO THRESHOLD MAY BE TUNED AGAINST
=========================================================================

Task 39 Part D gives the body three ways to answer "where is the device", and
publishes which one answered (`body/shell/audio.py:DevicePosition`):

    device   the DAC time (`outputBufferDacTime`). The real answer.
    latency  the stream's own reported latency subtracted from what has been
             handed over. A real device number, not a constant.
    buffer   the DEPLOYED APP'S app-buffer depth, which runs ~256 ms AHEAD of
             the sound -- the fault Part D replaced. `body/shell/audio.py`'s
             own words: "A window that sees `buffer` here should not tune a
             gate threshold."
    unread   nobody has computed a position yet. Part D's pre-flight changed
             the default from `buffer` to this, because "a field whose default
             is the alarming value is a field nobody can read".

So **a rule that reads a position knows which source produced it**, because
`heard_through_s()` returns `None` for anything but `TRUSTED_SOURCES`, and a
rule that gets `None` falls back to the vote that does not need a position and
says so on the row -- `barge_echo: echo_text_only` beside
`barge_position_source: buffer`. A `buffer` number never reaches a comparison.
The source travels on the frame: `position_source` was added to contract 3.8 by
this task for exactly this, and a body that does not send it is read as
`unread` -- not as `device`.
"""

from __future__ import annotations

import dataclasses
import threading
import time
from typing import Any

__all__ = [
    "DRAIN_GUARD_S",
    "BUFFERED_AT_START",
    "DEVICE_RATE",
    "FIRST_SOUND_ARRIVAL",
    "FIRST_SOUND_BODY",
    "FIRST_SPEECH_SAMPLE",
    "FRESH_S",
    "PLAYBACK",
    "PLAYBACK_STATES",
    "SOURCE_BUFFER",
    "SOURCE_DEVICE",
    "SOURCE_LATENCY",
    "SOURCE_UNREAD",
    "TRUSTED_SOURCES",
    "Audible",
    "FirstSound",
    "PlaybackRegistry",
    "PlaybackTracker",
    "PlaybackWindow",
]

#: Contract 3.8's closed set, and `body/frames.py:PLAYBACK_STATES`. Held equal
#: to the body's tuple by `tests/contract/test_body_protocol_v2.py`.
PLAYBACK_STATES: tuple[str, ...] = ("start", "position", "end", "cancelled")

#: `position_source` (contract 3.8, added by task 39 Part E). The body's four,
#: spelled here so the brain's reader and the body's writer share one set.
SOURCE_DEVICE = "device"
SOURCE_LATENCY = "latency"
SOURCE_BUFFER = "buffer"
SOURCE_UNREAD = "unread"

#: The two a gate threshold may be computed from. `buffer` is excluded because
#: it is the deployed app's ~256 ms-early estimate and the gate symptoms of
#: trusting it are silent misjudgements (module docstring); `unread` is
#: excluded because it is the absence of an answer, and an absent answer read
#: as zero is the `pcm_sec` fault with the robot's hearing as the cost.
TRUSTED_SOURCES: frozenset[str] = frozenset({SOURCE_DEVICE, SOURCE_LATENCY})

#: A `playback` frame older than this is not evidence about NOW. Contract 3.8
#: makes the frame lossy by declaration (2.6, "lossy by declaration") and the
#: body's own cadence floor is `POSITION_FLOOR_S`; two seconds is several
#: missed frames, at which point "the robot is still speaking" is a guess.
FRESH_S = 2.0

#: **THE 3 SECONDS.** When no `playback` frame has ever arrived on a session --
#: the deployed app, which reports no playback position at all (voice protocol
#: v1's extraction) -- the only audible signal available is the gateway's own
#: "am I still sending". That signal goes FALSE up to this long before the
#: listener stops hearing (task 39 Part D: a 256 ms ALSA buffer plus the
#: body's queue), so under the fallback the session is held audible for this
#: long after the send stops.
#:
#: It is a guard and not a tuning knob: it makes the fallback err towards "the
#: robot may still be talking", which is the direction that protects the two
#: gates' failure modes -- a barge suppressed for 3 s costs one late
#: interruption, a barge ADMITTED on the robot's own tail costs the robot
#: cutting itself off, which is what results 30 Part C is about.
DRAIN_GUARD_S = 3.0


@dataclasses.dataclass(frozen=True, slots=True)
class Audible:
    """"Is the robot audible right now, and how do we know?"

    `source` is `playback` when a `playback` frame said so and `gateway_send`
    when nothing but the gateway's own send state was available. It is on the
    object rather than inferred because the two are not the same claim, and the
    gate rows carry it so a window can tell a real measurement from a
    degradation without reading the code.
    """

    audible: bool
    source: str  # "playback" | "gateway_send" | "silent"

    def __bool__(self) -> bool:
        return self.audible


#: **The shell's first-speech stamp** (contract 3.8, task 44). How much audio
#: of ANY kind the device played between this reply's `audio.start` and its
#: first actual SPEECH sample -- the thinking filler queued ahead of the reply,
#: in other words, which is the complaint's own size. `None` until speech is
#: handed to the device, which is itself a reading: the reply has been received
#: and not yet heard.
#:
#: It is read here because the number Ryan is complaining about --
#: `docs/results/44-speech-latency.md`, "turn end -> first *audible* speech has
#: no stamp anywhere" -- is not measurable from the brain alone: the gateway
#: knows when it SENT the first chunk and nothing more.
FIRST_SPEECH_SAMPLE = "first_speech_sample"

#: What WAS queued when `audio.start` arrived, read before the flush, and the
#: rate both of those are in. **`device_rate`, not `sample_rate`**: the two
#: fields above are on the SPEAKER's axis (16 kHz on this robot) while
#: `samples_played` is on the gateway's (24 kHz), and reading one against the
#: other is silently wrong by 1.5x. The body says so in as many words
#: (`body/src/body/frames.py:playback`), and this is the brain agreeing in
#: writing rather than by coincidence.
BUFFERED_AT_START = "buffered_samples_at_start"
#: BRIEF 662b, body 0.8.31: ms from the first speech sample's DAC time to the
#: mic's first 10 dB rise (`body/shell/audio.py:first_rise`). None = not seen.
FIRST_IN_ROOM_MS = "first_in_room_ms"
DEVICE_RATE = "device_rate"

#: `FirstSound.source`: whose evidence put the stamp where it is.
FIRST_SOUND_BODY = "body_stamp"
FIRST_SOUND_ARRIVAL = "brain_arrival"


def device_ms(samples: int | None, device_rate: int | None) -> float | None:
    """**Samples on the DEVICE's axis, in milliseconds.** The one definition.

    BRIEF 331. This was `FirstSound._device_ms` and nothing else could call
    it; the method now delegates here and `brain/body/telemetry.py` imports
    this function by name, so `/health.body.playback` and the reply's
    `eos_to_first_heard_ms` marks carry the same arithmetic rather than two
    copies of it. `tests/rules/test_body_keys_reach_health.py` asserts the
    two are the SAME function object, because a second implementation on the
    health surface is precisely how the gateway's 24 kHz gets into a figure
    about a 16 kHz device -- see `DEVICE_RATE` above, where that error is
    recorded as 1.5x and silent.

    **`None`, NEVER ZERO, for both absences.** `samples is None` is a body
    that sent no such field (anything before task 40, 2026-09-18) and a
    `device_rate` of zero or less is a rate nobody reported: in either case
    there is no reading, and `0.0` would be an answer to "how much audio
    played before the first word". Three zeros meaning "not measured" is a
    recorded fault of this repo (`brain/body/v2.py:_number_or_none`).
    """
    if samples is None or not device_rate or device_rate <= 0:
        return None
    return round(samples * 1000.0 / device_rate, 3)


@dataclasses.dataclass(frozen=True, slots=True)
class FirstSound:
    """**When this run's first SPEECH sample was heard**, and who says so.

    `at` is on the BRAIN's monotonic clock, so it can be subtracted from the
    turn's marks -- and it is not the frame's arrival. It is the arrival walked
    BACK by the position the frame itself reports: at that instant the listener
    was `samples_played` samples into this reply's speech, so the first sample
    was heard `samples_played / sample_rate` seconds earlier. That removes the
    frame cadence (`POSITION_POLL_S`) from the reading and leaves only the link
    hop, and it works identically whether or not the body sent a stamp.

    `source` says which frame qualified: `body_stamp` when the body's own
    `first_speech_sample` said speech had begun, `brain_arrival` when nothing
    but a position past zero did. They are not the same claim, so it is a field
    rather than an inference.

    `first_speech_samples` and `buffered_at_start` are on `device_rate`, NOT on
    `sample_rate`. See `DEVICE_RATE`.
    """

    run_id: str | None
    at: float
    source: str
    arrived_at: float = 0.0
    samples_played: int = 0
    sample_rate: int = 0
    first_speech_samples: int | None = None
    buffered_at_start: int = 0
    device_rate: int = 0

    def _device_ms(self, samples: int | None) -> float | None:
        #: BRIEF 331: the arithmetic moved OUT to `device_ms` above so the
        #: `/health.body` surface can call it instead of writing it twice.
        #: This method stays as the two properties' spelling.
        return device_ms(samples, self.device_rate)

    @property
    def filler_ahead_ms(self) -> float | None:
        """**The audio that played before the first word.** The complaint."""
        return self._device_ms(self.first_speech_samples)

    @property
    def buffered_at_start_ms(self) -> float | None:
        return self._device_ms(self.buffered_at_start)


@dataclasses.dataclass(frozen=True, slots=True)
class PlaybackWindow:
    """What one session's speaker is doing, as the BODY last reported it.

    Built only by `PlaybackTracker.window`. Frozen and slotted so a gate cannot
    write to it, and so a rule that wants a number it has not been given cannot
    invent one by assignment.
    """

    #: None when no `playback` frame has ever arrived on this session. That is a
    #: legitimate reading (the deployed app sends none) and is NOT zero.
    state: str | None = None
    run_id: str | None = None
    samples_played: int = 0
    sample_rate: int = 0
    clauses_played: int = 0
    text_played: str = ""
    #: Contract 3.8's `position_source`. `unread` when the frame did not carry
    #: one, which is what a body older than this task sends.
    source: str = SOURCE_UNREAD
    #: Seconds since the frame arrived, on the brain's monotonic clock.
    age_s: float | None = None
    #: How many frames this session has ever produced. `0` is the one reading
    #: that means "this session has no playback evidence at all".
    frames: int = 0

    @property
    def seen(self) -> bool:
        """Has the body EVER reported a playback position on this session?"""
        return self.frames > 0

    @property
    def fresh(self) -> bool:
        return self.age_s is not None and self.age_s <= FRESH_S

    @property
    def trusted(self) -> bool:
        """Is the position on this window one a threshold may be computed from?"""
        return self.seen and self.fresh and self.source in TRUSTED_SOURCES

    def heard_through_s(self) -> float | None:
        """**Seconds of this reply the listener has actually heard, or None.**

        The ONLY position accessor. `None` -- never 0.0 -- when there is no
        trusted frame, because a rule that reads 0.0 concludes "the reply has
        not started", which is a different and wrong claim from "I do not
        know". Every caller in `gates.py` branches on the None and records
        `position_untrusted`.

        Returns None for a `buffer` or `unread` source by construction: see the
        module docstring, "the one value no threshold may be tuned against".
        """
        if not self.trusted or self.sample_rate <= 0:
            return None
        return self.samples_played / float(self.sample_rate)

    def audible(self, *, gateway_sending: bool, sending_stopped_s: float | None) -> Audible:
        """**The one answer to "is the robot making sound right now".**

        Preference order, and the reason for each:

        1. A fresh `playback` frame. `start` and `position` are sound in the
           room; `end` and `cancelled` are the DEVICE's own end, which is the
           end that matters and the one `audio.end` is not.
        2. No frame, or a stale one: the gateway's own send state, held for
           `DRAIN_GUARD_S` after it stops. This is the deployed app's path and
           it is marked `gateway_send` on every row it decides.
        3. Neither: silent.

        A stale playback frame does NOT beat the fallback: a body that stopped
        sending frames tells us nothing about now, and silently treating its
        last `position` as current would be the same class of error as reading
        `audio.end` as the end of sound.
        """
        if self.seen and self.fresh and self.state is not None:
            return Audible(self.state in ("start", "position"), "playback")
        if gateway_sending:
            return Audible(True, "gateway_send")
        if sending_stopped_s is not None and sending_stopped_s < DRAIN_GUARD_S:
            # The 3 s. The gateway stopped sending; the listener may not have
            # stopped hearing. See DRAIN_GUARD_S.
            return Audible(True, "gateway_send")
        return Audible(False, "silent")


class PlaybackTracker:
    """One session's last `playback` frame, and nothing else.

    Not a history: contract 2.6 makes `playback` lossy by declaration, so the
    only thing a consumer may rely on is the newest frame and its age.
    """

    __slots__ = ("session_id", "_frame", "_at", "_frames", "_last_run_id",
                 "_first_sound", "_first_in_room")

    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self._frame: dict[str, Any] | None = None
        self._at: float | None = None
        self._frames = 0
        self._last_run_id: str | None = None
        #: Task 44. The first frame of the CURRENT run that reported sound.
        #: One per run, replaced when the run changes, because the turn row
        #: that reads it is written once per reply.
        self._first_sound: FirstSound | None = None
        #: BRIEF 662b: the current run's `first_in_room_ms` once a frame of it
        #: carries one -- the body resolves it after the first sample, so it
        #: arrives on a later frame than the first sound does.
        self._first_in_room: float | None = None

    def note(self, frame: dict[str, Any], *, now: float | None = None) -> None:
        """One inbound `playback` frame, as `body/v2.py:parse` returned it.

        **Raises on anything else.** That refusal is rule 1 of the module
        docstring: the frame that means "the gateway stopped sending" is not a
        playback frame, and this is where that stops being a matter of care.
        """
        kind = frame.get("type")
        if kind is not None and kind != "playback":
            raise ValueError(
                f"PlaybackTracker takes `playback` frames; got {kind!r}. "
                "`audio.end` is the gateway's send ending, not the listener's "
                "hearing ending (task 39 Part D: up to 3 s apart)."
            )
        state = frame.get("state")
        if state not in PLAYBACK_STATES:
            raise ValueError(
                f"playback state must be one of {PLAYBACK_STATES}: {state!r}"
            )
        self._frame = dict(frame)
        self._at = time.monotonic() if now is None else float(now)
        self._frames += 1
        run_id = frame.get("run_id")
        # TASK 95 (2): a frame that OMITS the run says nothing about which run
        # it belongs to. Treating that absence as a change did two wrong things
        # at once -- it discarded the running reply's first-sound stamp, and it
        # recorded the next stamp against no run at all, which is what the
        # guard in `first_sound` was then asked to sort out. An omitted run is
        # now carried on the last one actually seen, and only a DIFFERENT run
        # resets the stamp.
        if run_id is None:
            run_id = self._last_run_id
        elif run_id != self._last_run_id:
            # A new reply's position stream. The previous run's first sound
            # belongs to the previous run and is not carried forward.
            self._first_sound = None
            self._first_in_room = None
            self._last_run_id = run_id
        self._note_first_sound(frame, run_id, self._at)
        room = frame.get(FIRST_IN_ROOM_MS)
        if self._first_in_room is None and isinstance(room, (int, float)) \
                and not isinstance(room, bool) and room >= 0:
            self._first_in_room = float(room)

    def first_in_room_ms(self, run_id: str | None) -> float | None:
        """BRIEF 662b: this run's `first_in_room_ms`, or None. Same run rule
        as `first_sound`: a caller that names no run, or another, gets None."""
        if run_id is None or str(run_id) != (self._last_run_id or ""):
            return None
        return self._first_in_room

    def _note_first_sound(
        self, frame: dict[str, Any], run_id: Any, at: float
    ) -> None:
        """**The first evidence that this run's SPEECH was heard.** Task 44.

        Two readings, preferred in this order and never mixed:

        1. the body's own `first_speech_sample` (`FIRST_SPEECH_SAMPLE`), which
           is not null exactly when the device has been handed a speech sample;
        2. failing that, the first frame whose `samples_played` is past zero --
           the same event as seen from here, with no filler reading attached,
           and labelled `brain_arrival` so it is never read as the body's own.

        **Degrading is the point.** A body older than task 44 sends neither
        field and this still writes a row; a consumer that crashed on the
        absent field would make the two halves a lock-step deploy, which
        contract 2.1's additive rule exists to prevent.

        `at` is walked back from the frame's own position, so a frame that
        arrives mid-reply still dates the first sample rather than itself. It
        is clamped to the arrival: a position that would put the start in the
        future is a body bug, and reporting it as a negative span would put
        that bug on someone else's row.
        """
        if self._first_sound is not None:
            return
        rate = int(frame.get("sample_rate") or 0)
        played = int(frame.get("samples_played") or 0)
        first_speech = frame.get(FIRST_SPEECH_SAMPLE)
        speech_seen = first_speech is not None
        if not speech_seen and not (
            played > 0 and frame.get("state") in ("start", "position", "end")
        ):
            return
        began = at - (played / float(rate) if rate > 0 else 0.0)
        self._first_sound = FirstSound(
            run_id=None if run_id is None else str(run_id),
            at=min(at, began),
            source=FIRST_SOUND_BODY if speech_seen else FIRST_SOUND_ARRIVAL,
            arrived_at=at,
            samples_played=played,
            sample_rate=rate,
            first_speech_samples=None if first_speech is None else int(first_speech),
            buffered_at_start=int(frame.get(BUFFERED_AT_START) or 0),
            device_rate=int(frame.get(DEVICE_RATE) or 0),
        )

    def first_sound(self, run_id: str | None = None) -> FirstSound | None:
        """**This run's** first sound, or None. A caller that names no run gets
        None, never the stamp the tracker happens to be holding.

        TASK 44, 2026-09-18 21:43-21:52Z, twelve live rows. The tracker is keyed
        by SESSION and the session has two sockets: the microphone socket, whose
        turn ends with the true `speech_end` and **no run at all**, and the
        driven socket, which carries the reply and its run. The mic socket's row
        was written first, asked with `run_id=None`, and was handed the PREVIOUS
        reply's stamp -- so `eos_to_first_heard_ms` read -11,746 ms on the best
        of those rows and -155,103 ms on the worst: the robot heard on that turn
        a sound it made two and a half minutes earlier. A span of minus
        two minutes is not a degraded measurement, it is a different run's, and
        the row must say nothing rather than that. Absent, never wrong.
        """
        found = self._first_sound
        if found is None or run_id is None:
            return None
        # TASK 95, and the bug the docstring above already describes without
        # catching. The old test was `if found.run_id and ...`, which
        # SHORT-CIRCUITS when the stamp has no run at all: a run-less stamp was
        # handed to every caller, so the mic socket's row -- written first, and
        # carrying the true `speech_end` -- was differenced against whichever
        # reply the tracker happened to hold. gx10-1's 07:04Z read found
        # `eos_to_first_heard_ms` NEGATIVE on 300 of the 303 rows that carry it,
        # p50 -26,723 ms and worst -8.3e6 ms, unchanged in the six days since
        # the field appeared. Task 44's fix covered a MISMATCHED run; this is a
        # MISSING one, and "absent, never wrong" has to mean both.
        if str(run_id) != (found.run_id or ""):
            return None
        return found

    def window(self, *, now: float | None = None) -> PlaybackWindow:
        frame = self._frame
        if frame is None or self._at is None:
            return PlaybackWindow(frames=self._frames)
        at = time.monotonic() if now is None else float(now)
        source = frame.get("position_source")
        return PlaybackWindow(
            state=frame.get("state"),
            run_id=frame.get("run_id"),
            samples_played=int(frame.get("samples_played") or 0),
            sample_rate=int(frame.get("sample_rate") or 0),
            clauses_played=int(frame.get("clauses_played") or 0),
            text_played=str(frame.get("text_played") or ""),
            #: A body that sends no `position_source` is `unread`, never
            #: `device`: an absent answer must not read as the trusted one.
            source=source if source in (
                SOURCE_DEVICE, SOURCE_LATENCY, SOURCE_BUFFER, SOURCE_UNREAD
            ) else SOURCE_UNREAD,
            age_s=max(0.0, at - self._at),
            frames=self._frames,
        )


class PlaybackRegistry:
    """session id -> `PlaybackTracker`. Process-wide, like `FLOOR` and `HEARD`.

    The `playback` frame arrives on the **`/robot` socket** and the gate that
    reads it lives on the **voice socket**; contract body-protocol-v2 1198-1200
    says so in as many words ("The `playback` frame (3.8) is on this socket, not
    that one"). There is no object the two sockets already share, so this is a
    registry keyed by session id -- the same shape and the same argument as
    `floor.SpeechFloor`.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._trackers: dict[str, PlaybackTracker] = {}
        #: Frames refused by `note`. A non-zero count means something tried to
        #: feed this registry a frame that is not a playback frame, which is
        #: the trap the module exists to close, so it is counted rather than
        #: only raised past.
        self.refused = 0

    def note(self, session_id: str, frame: dict[str, Any], *, now: float | None = None) -> None:
        with self._lock:
            tracker = self._trackers.get(session_id)
            if tracker is None:
                tracker = self._trackers[session_id] = PlaybackTracker(session_id)
        try:
            tracker.note(frame, now=now)
        except ValueError:
            with self._lock:
                self.refused += 1
            raise

    def window(self, session_id: str, *, now: float | None = None) -> PlaybackWindow:
        with self._lock:
            tracker = self._trackers.get(session_id)
        return PlaybackWindow() if tracker is None else tracker.window(now=now)

    def first_sound(
        self, session_id: str, run_id: str | None = None
    ) -> FirstSound | None:
        """Task 44. This session's current run's first sound, or None."""
        with self._lock:
            tracker = self._trackers.get(session_id)
        return None if tracker is None else tracker.first_sound(run_id)

    def first_in_room_ms(self, session_id: str, run_id: str | None) -> float | None:
        """BRIEF 662b. This session's run's `first_in_room_ms`, or None."""
        with self._lock:
            tracker = self._trackers.get(session_id)
        return None if tracker is None else tracker.first_in_room_ms(run_id)

    def forget(self, session_id: str) -> None:
        with self._lock:
            self._trackers.pop(session_id, None)

    def clear(self) -> None:
        with self._lock:
            self._trackers.clear()
            self.refused = 0

    def snapshot(self, *, now: float | None = None) -> dict[str, Any]:
        """For `/health`: which sessions report a position, and from where.

        `sources` is the reading that answers "are the two playback-keyed gates
        being fed the device's own number" without opening the body's local
        status page. A session sitting on `buffer` or `unread` is a session
        whose position votes are abstaining, and that must be visible.
        """
        with self._lock:
            names = sorted(self._trackers)
        rows = {name: self.window(name, now=now) for name in names}
        return {
            "sessions": len(rows),
            "refused": self.refused,
            "sources": {name: w.source for name, w in rows.items()},
            "frames": {name: w.frames for name, w in rows.items()},
            "trusted": sorted(name for name, w in rows.items() if w.trusted),
        }


#: One per process. See `PlaybackRegistry`.
PLAYBACK = PlaybackRegistry()
