"""The six turn-end paths, their constants, and the commit watchdog.

`docs/rules/voice-gateway.md` sections 1 and 2 are the whole of this module,
and `REWRITE-PLAN.md` 6.2 names the same six: VAD speech end, EOU hint with
grace cancelled by word growth, 2.0 s max silence, 12 s max speech, 2.0 s
partial stall, client commit. Every path ends in `_finalize(reason)`, which
sends one `commit` to the STT engine per turn and arms the watchdog; the
client sees the same two frames, `final` then `turn_end`, whichever path ran
(contract 6: "There is no field telling the client which path ended the
turn").

The gateway is the endpointer of record (`realtime.py:3`, carried), so
nothing above this module decides a turn.

**Time is injected.** `brain.turn.clock.Clock` is the same protocol the run
engine uses, so `tests/rules/test_turn_end.py` walks all six paths on a
`ManualClock` in microseconds. Audio time is separate from wall time: the VAD
runs on the audio clock (samples fed), the timers on the wall clock, exactly
as the original did.

**Votes, not deciders.** Three things vote and none of them decides:

* `VadVote` (`vad.py`) -- Silero on the up-path. Absent, the endpointer keeps
  every other path (`realtime.py:59-61`, "degrade to engine-EOU-driven turns").
* `EouVote` -- the learned end-of-utterance signal. Task 04 Part E: the only
  learned EOU on this box is `parakeet_realtime_eou_120m-v1` through
  parakeet.cpp, and **there is no NVIDIA GGUF of it** for the runtime this
  gateway uses, so the vote here is `NoLearnedEou`, which returns "no signal"
  and never fires path 2 in production. The path is implemented and tested
  anyway, because the rule is engine-agnostic and the model may arrive.
* `HallucinationFilter` -- present as an interface and **off**, per
  `REWRITE-PLAN.md` 6.2: "the hallucination filter cascade is inert today,
  not untested ... all ten constants were tuned on a different STT engine ...
  so they are re-derived against the task 04 engine, not carried."
  `NoHallucinationFilter` rejects nothing and **this module declares none of
  the ten constants**; re-deriving them is the task that owns them.
"""

from __future__ import annotations

import asyncio
import dataclasses
import logging
from collections.abc import Callable
from typing import Protocol, runtime_checkable

from ..turn.clock import Clock, LoopClock, TimerHandle
from .vad import VadEvent, VadVote
from .vadratio import VAD_TURNS

log = logging.getLogger(__name__)

#: BRIEF 612: the name of the one worker thread every socket's VAD inference
#: runs on (`read_ahead.own_thread`): one thread keeps each frame's calls in
#: order, and a socket awaits its frame before it reads the next.
VAD_THREAD = "vad"

__all__ = [
    "COMMIT_TIMEOUT_S",
    "EOU_GRACE_S",
    "REASONS",
    "REASON_FIRST_PASS_LOST",
    "TURN_MAX_PARTIAL_STALL_S",
    "TURN_MAX_SILENCE_S",
    "TURN_MAX_SPEECH_S",
    "VAD_MIN_SILENCE_S",
    "VAD_MIN_SPEECH_S",
    "VAD_MIN_TURN_S",
    "VAD_STRONG_THRESHOLD",
    "VAD_THRESHOLD",
    "EouVote",
    "HallucinationFilter",
    "NoHallucinationFilter",
    "NoLearnedEou",
    "TurnEndpointer",
    "TurnEvidence",
    "complete",
]

# --------------------------------------------------------------------------
# the constants, each with its rules row
# --------------------------------------------------------------------------

#: Rules 1: code default 0.60, live `.env` 0.35, and the brief pins the
#: documented 0.35 ("the deployment runs 0.35 via .env -- a deliberate
#: snappiness choice that accepts the miscut risk", `config.py:84-91`).
#:
#: **THE LIVE VALUE IS NO LONGER 0.35 (2026-09-24).** Ryan raised it to 0.5
#: that day -- "yes .5 sounds good, I was going to bring that up actually" --
#: after a measurement that he was **still speaking when the robot committed
#: on at least 9.8 % of turns: 31 of 316, with 26 of those 31 still voiced at
#: the last frame of the 0.5 s post-commit window, so 9.8 % is a floor and not
#: a rate** (`bench/83/gx10-1/in-flight.md:296-318`; the control, the same
#: predicate on the 0.5 s BEFORE the commit, found 279 of 318 = 87.7 %).
#: `BRAIN_VOICE_MIN_SILENCE_S=0.5` is in the live brain's environ. The
#: constant below is the code default the knob falls back to and is left
#: alone on purpose -- reading it is not reading the deployment.
#:
#: **What the new window actually costs, as ONE measured reading with its
#: stamp and not as a distribution: `eos -> commit` = 511.977 ms, on the
#: `turn_marks` row stamped 2026-09-24T05:57:48.708Z, n = 1.** The VAD's
#: 512-sample window rounds 0.5 s up to 8,192 samples, which is the whole of
#: the 11.977 ms. It is written this way because the change waited for a real
#: turn rather than being asserted from the knob. (Seven further turns by
#: 2026-09-24T07:17:31Z have since read 511.946-511.983 ms, confirming the
#: reading; the single stamped row above is still what it was written from.)
VAD_MIN_SILENCE_S = 0.35
#: Rules 1: the minimum-turn guard. "a soft first word + a brief thinking-pause
#: commits as its own sub-second turn, which the offline rescorer commonly
#: decodes to empty and drops" (`config.py:102-108`).
VAD_MIN_TURN_S = 0.45
#: Rules 3: `config.py:83`, `93`, `97`.
VAD_THRESHOLD = 0.5
VAD_MIN_SPEECH_S = 0.10
VAD_STRONG_THRESHOLD = 0.70
#: Rules 1, paths 3a and 3b: one constant, two mechanisms (discrepancy 4).
TURN_MAX_SILENCE_S = 2.0
#: Rules 1, path 4. `0` = off.
TURN_MAX_SPEECH_S = 12.0
#: Rules 1, path 5. `0` = off. "Longer than VAD_MIN_SILENCE_S so the clean VAD
#: path still wins normal turns" (`config.py:130-131`).
TURN_MAX_PARTIAL_STALL_S = 2.0
#: Rules 1, path 2. `<= 0` = the pre-A2 immediate commit.
EOU_GRACE_S = 0.35
#: Rules 2: the commit watchdog. "if it doesn't (engine stall/dropped frame),
#: cortex finalizes from the latest partial so the turn still closes rather
#: than wedging the session" (`config.py:146-148`).
COMMIT_TIMEOUT_S = 3.0

#: The finalize reasons, one per path plus the two degraded ones. Logged, not
#: sent (contract 6). `max_speech` is spelled out rather than reusing
#: `max_silence`: rules discrepancy 5 records that the original could not tell
#: paths 3b and 4 apart in its own logs, and this is the fix it asks for.
REASONS = (
    "silence",  # 1, emitted as "silence:<gap>" so the log carries the value
    "fallback_timer",  # 1b / 3a
    "engine_eou",  # 2
    "max_silence",  # 3b
    "max_speech",  # 4
    "partial_stall",  # 5
    "client_commit",  # 6
    "engine_send_failed",  # degraded: `realtime.py:254-257`
    "first_pass_lost",  # BRIEF 800: the same, after speech was heard
)

#: BRIEF 800: the commit failed (the streaming socket ended, or the send
#: raised) AFTER SPEECH WAS HEARD on this turn -- the VAD opened, or a partial
#: arrived. The turn is not closed empty: the session holds it for the second
#: listen over the audio it already buffered and settles on that text
#: (`session._emit_final`, `second_pass.RULE_FIRST_LOST`). `engine_send_failed`
#: stays for a commit that failed with nothing heard.
REASON_FIRST_PASS_LOST = "first_pass_lost"


# --------------------------------------------------------------------------
# the votes
# --------------------------------------------------------------------------


@runtime_checkable
class EouVote(Protocol):
    """A learned end-of-utterance signal, if one exists in this runtime."""

    def poll(self) -> bool | None:
        """True = end of utterance, False = not yet, None = no signal at all."""
        ...


class NoLearnedEou:
    """The stub this build ships. Task 04 Part E: no GGUF, so no signal."""

    reason = "no NVIDIA GGUF of parakeet_realtime_eou_120m-v1 for this runtime"

    def poll(self) -> bool | None:
        return None


@dataclasses.dataclass(frozen=True)
class TurnEvidence:
    """What a hallucination filter would weigh, with no thresholds attached.

    Rules 6's shared gate is `partial_growth` ("Real speech that grew during
    the partial stream bypasses every tier"); `voiced_s` is the min-turn
    guard's own measurement; `reason` is the path that ended the turn. The
    per-word logprob and word timestamps four of its tiers need are not
    produced by this runtime and are deliberately absent rather than faked.
    """

    text: str
    reason: str
    partial_growth: int
    voiced_s: float
    partials: int


@runtime_checkable
class HallucinationFilter(Protocol):
    """The interface `REWRITE-PLAN.md` 6.2 asks to keep present."""

    def rejects(self, evidence: TurnEvidence) -> bool: ...


class NoHallucinationFilter:
    """Off, as decided. Rejects nothing and declares no constants."""

    def rejects(self, evidence: TurnEvidence) -> bool:  # noqa: ARG002
        return False


# --------------------------------------------------------------------------
# the L2 endpointer's own decision
# --------------------------------------------------------------------------


def complete(
    voiced_s: float, engine_eou: bool, min_turn_s: float = VAD_MIN_TURN_S
) -> tuple[bool, float]:
    """`turn_detector.py:46-55`, the `SilenceEndpointer`, verbatim.

    "learned <EOU> is authoritative, even on a short turn"; a turn shorter
    than the guard with no EOU vote is *not* complete and arms the fallback
    timer instead. The confidences are log labels (rules 1) and are returned
    so the log can carry them.
    """
    if engine_eou:
        return True, 0.9
    if voiced_s < min_turn_s:
        return False, 0.6
    return True, 0.6


# --------------------------------------------------------------------------
# the endpointer
# --------------------------------------------------------------------------

FinalSink = Callable[[str, str, bool], None]
CommitSink = Callable[[], None]


class TurnEndpointer:
    """One turn at a time, on one socket. Not thread-safe; asyncio-owned.

    Wiring: `feed_audio` on every up-path frame, `note_partial` on every STT
    partial, `note_eou_hint` on an engine EOU, `client_commit` on the client's
    `commit` frame, `note_engine_final` on the engine's answer to our commit.

    `send_commit` asks the STT engine for its final (it may raise, which is
    the degraded path). `emit_final(text, reason, rejected)` is called exactly
    once per turn.
    """

    def __init__(
        self,
        *,
        send_commit: CommitSink,
        emit_final: FinalSink,
        clock: Clock | None = None,
        vad: VadVote | None = None,
        eou: EouVote | None = None,
        hallucination_filter: HallucinationFilter | None = None,
        sample_rate: int = 16000,
        min_silence_s: float = VAD_MIN_SILENCE_S,
        min_turn_s: float = VAD_MIN_TURN_S,
        max_silence_s: float = TURN_MAX_SILENCE_S,
        max_speech_s: float = TURN_MAX_SPEECH_S,
        partial_stall_s: float = TURN_MAX_PARTIAL_STALL_S,
        eou_grace_s: float = EOU_GRACE_S,
        commit_timeout_s: float = COMMIT_TIMEOUT_S,
    ) -> None:
        self.send_commit = send_commit
        self.emit_final = emit_final
        self.clock: Clock = clock or LoopClock()
        self.vad = vad
        self.eou: EouVote = eou or NoLearnedEou()
        self.filter: HallucinationFilter = hallucination_filter or NoHallucinationFilter()
        self.sample_rate = sample_rate
        self.min_silence_s = min_silence_s
        self.min_turn_s = min_turn_s
        self.max_silence_s = max_silence_s
        self.max_speech_s = max_speech_s
        self.partial_stall_s = partial_stall_s
        self.eou_grace_s = eou_grace_s
        self.commit_timeout_s = commit_timeout_s

        #: Rules 2: "starts 0, += 1 in `_reset_turn` after every `_emit_final`";
        #: never sent on the wire (contract 3).
        self.turn_seq = 0
        #: Rules 1: the latch that makes `_finalize` a no-op while one is in
        #: flight, and the reason a duplicate engine `final` is ignored.
        self.committing = False
        self.latest_text = ""
        self.finalize_reason = ""
        #: Audio clock, in seconds of PCM fed. The min-turn guard measures on
        #: it, and `turn_buf` is reset on `speech_start` so pre-onset silence
        #: is dropped (`realtime.py:484-488`, review 2026-06-30 finding #1).
        self.audio_s = 0.0
        self._speech_start_at: float | None = None
        self._voiced_s = 0.0
        #: BRIEF 782: the voiced span the VAD held for the turn just emitted
        #: (`_voiced_s` at its last `speech_end`), kept past `_reset_turn` so
        #: the commit's second pass can weigh it; `None` when no `speech_end`
        #: measured one. Set in `_emit`, before `emit_final`.
        self.last_voiced_s: float | None = None
        #: BRIEF 803: did the commit watchdog close the last turn from the
        #: streaming pass's latest partial (rules 2)? Kept past `_reset_turn`
        #: so the turn's `turn_marks` row can say so (`from_partial`, which
        #: contract ambiguity 4 had no field for). Set in `_emit`.
        self.last_from_partial = False
        self._from_partial = False
        #: BRIEF 782: the VAD's own open/closed, by its last event.
        self._vad_open = False
        self._high_water = 0
        self._first_words: int | None = None
        self._partials = 0
        self._engine_eou = False
        self._grace_armed = False
        self._fallback: TimerHandle | None = None
        self._stall: TimerHandle | None = None
        self._grace: TimerHandle | None = None
        self._watchdog: TimerHandle | None = None
        self.closed = False

    # ------------------------------------------------------------ inputs

    @property
    def turn_in_progress(self) -> bool:
        """Is an utterance open on this endpointer right now?

        Task 30 Part A asks it, and asks it of the endpointer rather than of
        the VAD because the VAD can be `None` (a missing model degrades it
        off, `vad.py`'s header) and the answer still has to be right. The
        three signs a turn is open, in the order they can appear:

        * `_speech_start_at` -- the VAD called speech onset and has not
          called its end;
        * `latest_text` -- a `partial` has arrived for this turn, which is
          the only sign a build with no VAD gets;
        * `committing` -- rules 1's latch: a `commit` is in flight and its
          one `final` has not come back.

        `_reset_turn` clears all three after every emit, so between
        utterances this is False, which is exactly the window task 30 wants:
        the STT socket may be replaced there and nothing is lost, because
        nothing is buffered on it and no `final` is owed.
        """
        return bool(
            self.committing or self.latest_text or self._speech_start_at is not None
        )

    def feed_audio(self, pcm16: bytes) -> list[VadEvent]:
        """One up-path frame: advance the audio clock, run the VAD vote."""
        if self.closed or not pcm16:
            return []
        self.audio_s += len(pcm16) / (2.0 * self.sample_rate)
        if self.vad is None:
            return []
        return self._vote(self.vad.feed(pcm16))

    async def feed_audio_awaited(self, pcm16: bytes) -> list[VadEvent]:
        """BRIEF 612: `feed_audio` with the VAD's MODEL CALL awaited off the loop.

        The inference runs on the VAD's one worker thread
        (`read_ahead.own_thread`, the brain's executor for a path whose calls
        must stay in order) while the loop forwards a reply's audio; the
        decisions, the timers and the taps stay here, on the loop. A VAD with
        no model half (`ScriptedVad`, any test double) is fed as before."""
        if self.closed or not pcm16:
            return []
        self.audio_s += len(pcm16) / (2.0 * self.sample_rate)
        vad = self.vad
        if vad is None:
            return []
        score = getattr(vad, "score", None)
        decide = getattr(vad, "decide", None)
        if not (callable(score) and callable(decide)):
            return self._vote(vad.feed(pcm16))
        from ..store.read_ahead import own_thread

        scored = await asyncio.get_running_loop().run_in_executor(
            own_thread(VAD_THREAD), score, pcm16)
        if self.closed:
            return []
        return self._vote(decide(scored))

    def _vote(self, events: list[VadEvent]) -> list[VadEvent]:
        for event in events:
            self._on_vad(event)
        return events

    def note_partial(self, text: str) -> None:
        """Contract 5.1 / rules 1: cumulative text, and the word-growth gate.

        "a new word means the user kept talking, so the continuation joins
        THIS turn" (`realtime.py:164-166`): growth cancels a pending EOU grace
        and re-arms the partial-stall timer. VAD events never touch the grace.
        """
        if self.closed:
            return
        self.latest_text = text
        self._partials += 1
        words = len(text.split())
        if self._first_words is None:
            self._first_words = words
        if words > self._high_water:
            self._high_water = words
            self._cancel_grace()
            self._arm_stall()

    def note_eou_hint(self) -> None:
        """Path 2. `EOU_GRACE_S <= 0` is the pre-A2 immediate commit."""
        if self.closed or self.committing:
            return
        self._engine_eou = True
        if self.eou_grace_s <= 0:
            self._commit_on_eou()
            return
        if self._grace_armed:
            return  # armed once per pause (`realtime.py:196-233`)
        self._grace_armed = True
        seq = self.turn_seq
        self._grace = self.clock.call_later(self.eou_grace_s, lambda: self._on_grace(seq))

    def client_commit(self) -> None:
        """Path 6. The protocol's escape hatch; the Pi never sends it."""
        self._finalize("client_commit")

    def note_engine_final(self, text: str) -> None:
        """The STT engine answered our commit.

        Rules 1: honoured only while `committing`, "so one turn never yields
        two {turn_end}s"; an unsolicited final is dropped with no message
        (`realtime.py:553-559`).
        """
        if self.closed or not self.committing:
            return
        self._emit(text, self.finalize_reason)

    def commit_failed(self, exc: BaseException | None = None) -> None:
        """`realtime.py:254-257`: engine gone -- still close the turn.

        BRIEF 800: when speech was heard on this turn the reason is
        `first_pass_lost`, and the session holds the turn for the second
        listen on the buffered audio instead of closing it from a partial
        that may be empty (03:41:09Z 12-05: 0.80 s voiced, partial '', the
        second listen had 18 chars 41 ms later)."""
        if self.closed or not self.committing:
            return
        if self.heard_speech:
            log.warning(
                "voice: STT commit failed (%s) after speech was heard (%d chars of "
                "partial); holding the turn for the second listen", exc,
                len(self.latest_text))
            self._emit(self.latest_text, REASON_FIRST_PASS_LOST)
            return
        log.warning("voice: STT commit failed (%s); closing the turn from the partial", exc)
        self._emit(self.latest_text, "engine_send_failed")

    @property
    def heard_speech(self) -> bool:
        """BRIEF 800: did this turn hear speech -- the VAD opened on it, or a
        partial with words arrived?"""
        return bool(self._speech_start_at is not None or self.latest_text.strip())

    def close(self) -> None:
        """Cancel every timer. Contract 3.5: a turn in progress at disconnect
        never produces a `final`; nothing is flushed."""
        self.closed = True
        self._cancel_all()

    # ------------------------------------------------------------ VAD paths

    def _on_vad(self, event: VadEvent) -> None:
        # FIRST STATEMENT, and for `ingest.on_binary`'s reason exactly: a
        # counter one guard lower is a counter that reads zero both when the
        # VAD is silent and when the endpointer decided not to act on it, and
        # telling those two apart is the whole job (`vadratio.py`).
        VAD_TURNS.note_event(event.kind)
        if event.kind == "speech_start":
            # Rules 1: reset `turn_buf` so the guard measures the voiced span.
            self._speech_start_at = self.audio_s
            self._vad_open = True
            self._cancel_fallback()
        elif event.kind == "speech_end":
            self._vad_open = False
            self._voiced_s = self._voiced_span()
            # The audio clock at the last *speech* frame is the only
            # unambiguous "end of speech" the gateway has, and Part C's smoke
            # measures against it, so it is logged rather than inferred.
            log.info(
                "voice: VAD speech_end at audio %.3f s (end of speech %.3f s, "
                "%.2f s voiced)",
                event.at_s,
                event.at_s - event.silence_s,
                self._voiced_s,
            )
            self._on_pause(engine_eou=self._engine_eou)
        elif event.kind == "turn_timeout":
            # Paths 3b and 4. Both bypass the endpointer, guarded only by the
            # `committing` latch (rules 2, "Which paths do not" check `seq`).
            self._finalize(event.source or "max_silence")

    def _voiced_span(self) -> float:
        if self._speech_start_at is None:
            return 0.0
        return max(0.0, self.audio_s - self._speech_start_at)

    def _on_pause(self, *, engine_eou: bool) -> None:
        """Path 1: the L2 endpointer is asked at every candidate pause."""
        if self.committing:
            return
        done, confidence = complete(self._voiced_span(), engine_eou, self.min_turn_s)
        if done:
            # Rules 1: the original logs the gap in the reason string
            # (`"silence:0.60"`), so the value that ended the turn is legible.
            reason = "engine_eou" if engine_eou else f"silence:{self.min_silence_s:.2f}"
            self._finalize(reason)
            return
        log.debug(
            "voice: pause at %.2f s voiced is incomplete (confidence %.1f); "
            "arming the %.1f s fallback",
            self._voiced_span(),
            confidence,
            self.max_silence_s,
        )
        self._arm_fallback()

    # ------------------------------------------------------------- timers

    def _arm_fallback(self) -> None:
        """Path 1b / 3a: the wall-clock fallback after an incomplete pause."""
        self._cancel_fallback()
        if self.max_silence_s <= 0:
            return
        seq = self.turn_seq
        self._fallback = self.clock.call_later(
            self.max_silence_s, lambda: self._finalize("fallback_timer", seq=seq)
        )

    def _arm_stall(self) -> None:
        """Path 5: re-armed on every word-growth partial."""
        self._cancel_stall()
        if self.partial_stall_s <= 0:
            return
        seq = self.turn_seq
        self._stall = self.clock.call_later(self.partial_stall_s, lambda: self._on_stall(seq))

    def _on_stall(self, seq: int) -> None:
        if seq != self.turn_seq or self.committing or self.closed:
            return
        if not self.latest_text.strip():
            # Rules 1: "never commit an empty turn from pure noise".
            return
        self._finalize("partial_stall", seq=seq)

    def _on_grace(self, seq: int) -> None:
        if seq != self.turn_seq or self.committing or self.closed:
            return
        self._commit_on_eou()

    def _commit_on_eou(self) -> None:
        """`realtime.py:196-233`: with no VAD, finalize directly; with VAD, ask
        the endpointer with `engine_eou=True`, which always says complete."""
        if self.vad is None:
            self._finalize("engine_eou")
        else:
            self._on_pause(engine_eou=True)

    # ---------------------------------------------------------- finalize

    def _finalize(self, reason: str, *, seq: int | None = None) -> None:
        """Every path ends here. A no-op while a finalize is in flight."""
        if self.closed or self.committing:
            return
        if seq is not None and seq != self.turn_seq:
            return  # rules 2: a stale timer from a turn that already ended
        self.committing = True
        self.finalize_reason = reason
        self._cancel_fallback()
        self._cancel_stall()
        self._cancel_grace()
        try:
            self.send_commit()
        except Exception as exc:  # noqa: BLE001 - the degraded path is a rule
            self.commit_failed(exc)
            return
        watch_seq = self.turn_seq
        self._watchdog = self.clock.call_later(
            self.commit_timeout_s, lambda: self._on_watchdog(watch_seq)
        )

    def _on_watchdog(self, seq: int) -> None:
        """Rules 2: on expiry with `committing` still set, close from the
        latest partial. Contract ambiguity 4: no field marks such a final."""
        if seq != self.turn_seq or not self.committing or self.closed:
            return
        log.warning(
            "voice: no engine final within %.1f s; closing turn %d from the partial",
            self.commit_timeout_s,
            seq,
        )
        #: BRIEF 803: this turn's words are the partial's, and its row says so.
        self._from_partial = True
        self._emit(self.latest_text, self.finalize_reason)

    def _emit(self, text: str, reason: str) -> None:
        # THE DENOMINATOR, counted here and not in `_finalize`, because
        # `_finalize` can be followed by the commit watchdog and a turn that
        # is finalized twice would be one turn and two denominators. `_emit`
        # runs exactly once per turn, whichever of the eight paths ran, and is
        # the same place `_reset_turn` is called from.
        VAD_TURNS.note_turn(reason)
        evidence = TurnEvidence(
            text=text,
            reason=reason,
            partial_growth=self._high_water - (self._first_words or 0),
            voiced_s=self._voiced_span(),
            partials=self._partials,
        )
        #: A VAD still open at the emit (a timeout, the max-speech cap) means
        #: the last `speech_end`'s span is not this utterance's: none.
        self.last_voiced_s = (self._voiced_s if self._voiced_s > 0.0
                              and not self._vad_open else None)
        self.last_from_partial, self._from_partial = self._from_partial, False
        rejected = False
        try:
            rejected = bool(self.filter.rejects(evidence))
        except Exception:  # noqa: BLE001 - a filter must never break the turn
            log.exception("voice: hallucination filter raised; treating the turn as accepted")
        self._reset_turn()
        self.emit_final(text, reason, rejected)

    def _reset_turn(self) -> None:
        """Rules 2: `turn_seq += 1` after every emit, so every in-flight timer
        for the old turn is now stale. The VAD's own state is left alone."""
        self._cancel_all()
        self.turn_seq += 1
        self.committing = False
        self.latest_text = ""
        self.finalize_reason = ""
        self._high_water = 0
        self._first_words = None
        self._partials = 0
        self._engine_eou = False
        self._grace_armed = False
        self._speech_start_at = None
        self._voiced_s = 0.0

    # -------------------------------------------------------- timer plumbing

    def _cancel_fallback(self) -> None:
        if self._fallback is not None:
            self._fallback.cancel()
            self._fallback = None

    def _cancel_stall(self) -> None:
        if self._stall is not None:
            self._stall.cancel()
            self._stall = None

    def _cancel_grace(self) -> None:
        if self._grace is not None:
            self._grace.cancel()
            self._grace = None
        self._grace_armed = False

    def _cancel_watchdog(self) -> None:
        if self._watchdog is not None:
            self._watchdog.cancel()
            self._watchdog = None

    def _cancel_all(self) -> None:
        self._cancel_fallback()
        self._cancel_stall()
        self._cancel_grace()
        self._cancel_watchdog()
