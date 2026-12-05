"""The six turn-end paths, table-driven, on a fake clock.

Task 09 Part C: "`tests/rules/test_turn_end.py` table-driven over the six
paths with a fake clock and a scripted partial stream." The rules are
`docs/rules/voice-gateway.md` sections 1 and 2 and `REWRITE-PLAN.md` 6.2's
list; every constant asserted here is quoted from that table with its row.

Nothing in this file touches a socket, a model, onnxruntime or the GPU:
`TurnEndpointer` takes a `Clock` and a `VadVote`, and the test supplies
`ManualClock` (the run engine's own, `brain/turn/clock.py`) and `ScriptedVad`,
so a turn walks its timers in microseconds and the assertion is on the exact
finalize reason, the exact number of commits, and the exact final text.
"""

from __future__ import annotations

import pytest
from brain.gateway_voice import turn_end as te
from brain.gateway_voice.turn_end import (
    NoHallucinationFilter,
    NoLearnedEou,
    TurnEndpointer,
    TurnEvidence,
    complete,
)
from brain.gateway_voice.vad import ScriptedVad
from brain.turn import ManualClock

SR = 16000


class Harness:
    """One endpointer, one scripted VAD, one manual clock, and a log."""

    def __init__(self, *, vad: bool = True, **kwargs) -> None:
        self.clock = ManualClock()
        self.vad = ScriptedVad(SR) if vad else None
        self.finals: list[tuple[str, str, bool]] = []
        self.commits = 0
        self.commit_error: BaseException | None = None
        self.endpointer = TurnEndpointer(
            send_commit=self._commit,
            emit_final=self._final,
            clock=self.clock,
            vad=self.vad,
            **kwargs,
        )

    # the two callbacks the session provides in production
    def _commit(self) -> None:
        self.commits += 1
        if self.commit_error is not None:
            raise self.commit_error

    def _final(self, text: str, reason: str, rejected: bool) -> None:
        self.finals.append((text, reason, rejected))

    # driving
    def audio(self, seconds: float, *, event: str | None = None, source: str = "") -> None:
        """Feed `seconds` of silence, with an optional VAD event at its end."""
        if event and self.vad is not None:
            self.vad.emit(event, source=source)
        self.endpointer.feed_audio(b"\x00\x00" * int(SR * seconds))

    def partial(self, text: str) -> None:
        self.endpointer.note_partial(text)

    def answer(self, text: str) -> None:
        """The STT engine's reply to our commit."""
        self.endpointer.note_engine_final(text)

    @property
    def reasons(self) -> list[str]:
        return [reason for _, reason, _ in self.finals]


# --------------------------------------------------------------------------
# the constants, against the rules table
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("VAD_MIN_SILENCE_S", 0.35),  # rules 1, live `.env`; the brief pins it
        ("VAD_MIN_TURN_S", 0.45),  # rules 1, the minimum-turn guard
        ("VAD_THRESHOLD", 0.5),  # rules 3, `config.py:83`
        ("VAD_MIN_SPEECH_S", 0.10),  # rules 3, `config.py:93`
        ("VAD_STRONG_THRESHOLD", 0.70),  # rules 3, `config.py:97`
        ("TURN_MAX_SILENCE_S", 2.0),  # rules 1, paths 3a and 3b
        ("TURN_MAX_SPEECH_S", 12.0),  # rules 1, path 4
        ("TURN_MAX_PARTIAL_STALL_S", 2.0),  # rules 1, path 5
        ("EOU_GRACE_S", 0.35),  # rules 1, path 2
        ("COMMIT_TIMEOUT_S", 3.0),  # rules 2, the commit watchdog
    ],
)
def test_constants_are_the_rules_values(name: str, value: float) -> None:
    assert getattr(te, name) == pytest.approx(value)


def test_no_hallucination_constants_are_declared() -> None:
    """`REWRITE-PLAN.md` 6.2: the filter is off, "its interface present and
    its constants absent". The ten of rules 6 must not appear here."""
    forbidden = [
        "HALL_FILTER_MAX_WORDS",
        "HALL_FILTER_MIN_AVG_RMS",
        "HALL_FILTER_MIN_PEAK_RMS",
        "HALL_FILTER_MAX_MIN_LOGPROB",
        "HALL_FILTER_2WORD_MIN_AVG_RMS",
        "HALL_FILTER_2WORD_MIN_PEAK_RMS",
        "HALL_FILTER_3WORD_MIN_DENSITY",
        "HALL_FILTER_FLOOR_AVG_RMS",
        "HALL_FILTER_OVERFLOW_MIN_DENSITY",
        "HALL_FILTER_OVERFLOW_MAX_AVG_LOGPROB",
    ]
    assert [n for n in forbidden if hasattr(te, n)] == []


def test_the_interface_is_present_and_off() -> None:
    filt = NoHallucinationFilter()
    evidence = TurnEvidence(
        text="anything", reason="silence", partial_growth=0, voiced_s=0.1, partials=1
    )
    assert filt.rejects(evidence) is False
    assert isinstance(filt, te.HallucinationFilter)


def test_learned_eou_is_a_stub_with_no_signal() -> None:
    """Task 04 Part E: there is no NVIDIA GGUF of the learned EOU model."""
    assert NoLearnedEou().poll() is None
    assert "GGUF" in NoLearnedEou.reason


@pytest.mark.parametrize(
    ("voiced_s", "engine_eou", "expected"),
    [
        (1.0, False, (True, 0.6)),
        (0.20, False, (False, 0.6)),  # under the 0.45 s guard, no EOU vote
        (0.20, True, (True, 0.9)),  # "learned <EOU> is authoritative"
    ],
)
def test_l2_endpointer_confidences(voiced_s, engine_eou, expected) -> None:
    assert complete(voiced_s, engine_eou) == expected


# --------------------------------------------------------------------------
# the six paths, one table
# --------------------------------------------------------------------------


def path1_silence(h: Harness) -> None:
    h.audio(0.1, event="speech_start")
    h.partial("turn the lights")
    h.audio(1.0)
    h.audio(0.05, event="speech_end")


def path1b_fallback(h: Harness) -> None:
    """A pause under the 0.45 s guard arms the 2.0 s fallback instead.

    No partial is scripted here on purpose: the partial-stall timer shares the
    2.0 s constant and would be armed first, which is a real race and has its
    own test below.
    """
    h.audio(0.1, event="speech_start")
    h.audio(0.2)
    h.audio(0.05, event="speech_end")
    assert h.reasons == []  # the guard held the turn open
    h.clock.advance(te.TURN_MAX_SILENCE_S)


def path2_engine_eou(h: Harness) -> None:
    h.audio(0.1, event="speech_start")
    h.partial("what time is it")
    h.audio(0.6)
    h.endpointer.note_eou_hint()
    assert h.reasons == []  # held for the grace window
    h.clock.advance(te.EOU_GRACE_S)


def path3b_max_silence(h: Harness) -> None:
    h.audio(0.1, event="speech_start")
    h.partial("hmm")
    h.audio(0.5, event="turn_timeout", source="max_silence")


def path4_max_speech(h: Harness) -> None:
    h.audio(0.1, event="speech_start")
    h.partial("a very long monologue")
    h.audio(0.5, event="turn_timeout", source="max_speech")


def path5_partial_stall(h: Harness) -> None:
    h.audio(0.1, event="speech_start")
    h.partial("play")
    h.partial("play some")
    h.clock.advance(te.TURN_MAX_PARTIAL_STALL_S)


def path6_client_commit(h: Harness) -> None:
    h.audio(0.1, event="speech_start")
    h.partial("stop")
    h.endpointer.client_commit()


SIX_PATHS = [
    ("1 VAD speech end", path1_silence, "silence:0.35"),
    ("1b fallback after an incomplete pause", path1b_fallback, "fallback_timer"),
    ("2 EOU hint with grace", path2_engine_eou, "engine_eou"),
    ("3b 2.0 s max silence", path3b_max_silence, "max_silence"),
    ("4 12 s max speech", path4_max_speech, "max_speech"),
    ("5 2.0 s partial stall", path5_partial_stall, "partial_stall"),
    ("6 client commit", path6_client_commit, "client_commit"),
]


@pytest.mark.parametrize(("name", "script", "reason"), SIX_PATHS, ids=[r[0] for r in SIX_PATHS])
def test_each_path_finalizes_once_with_its_reason(name, script, reason) -> None:
    h = Harness()
    script(h)
    assert h.commits == 1, f"{name}: exactly one commit per turn"
    h.answer("the engine's text")
    assert h.finals == [("the engine's text", reason, False)]
    # Contract 5.2/5.3: exactly one final per turn, and the turn is now closed.
    h.answer("a duplicate the engine sent anyway")
    assert len(h.finals) == 1


@pytest.mark.parametrize(("name", "script", "reason"), SIX_PATHS, ids=[r[0] for r in SIX_PATHS])
def test_turn_seq_advances_once_per_path(name, script, reason) -> None:
    h = Harness()
    assert h.endpointer.turn_seq == 0
    script(h)
    h.answer("text")
    assert h.endpointer.turn_seq == 1
    assert h.endpointer.committing is False


# --------------------------------------------------------------------------
# the guards each path carries
# --------------------------------------------------------------------------


def test_min_turn_guard_holds_a_sub_second_turn() -> None:
    """Rules 1: under `VAD_MIN_TURN_S` with no EOU vote the pause is not a turn."""
    h = Harness()
    h.audio(0.1, event="speech_start")
    h.audio(0.30)
    h.audio(0.05, event="speech_end")
    assert h.commits == 0
    # ... and a new onset cancels the fallback, so the turn keeps growing.
    h.audio(0.05, event="speech_start")
    h.clock.advance(te.TURN_MAX_SILENCE_S + 1.0)
    assert h.commits == 0


def test_the_stall_and_the_fallback_share_one_deadline() -> None:
    """Rules 1: `TURN_MAX_SILENCE_S` and `TURN_MAX_PARTIAL_STALL_S` are both
    2.0 s, so a short pause with a partial behind it has two timers due at
    once. The earlier-armed one wins, which is the stall, because the partial
    arrived before the pause. Asserted rather than hidden: the reason string
    is the only thing that tells the two paths apart in a log.
    """
    h = Harness()
    h.audio(0.1, event="speech_start")
    h.partial("off")  # arms the stall
    h.audio(0.2)
    h.audio(0.05, event="speech_end")  # under the guard: arms the fallback
    h.clock.advance(te.TURN_MAX_SILENCE_S)
    assert h.commits == 1
    h.answer("off")
    assert h.reasons == ["partial_stall"]


def test_a_long_enough_turn_commits_on_the_first_pause() -> None:
    h = Harness()
    h.audio(0.1, event="speech_start")
    h.audio(te.VAD_MIN_TURN_S + 0.1)
    h.audio(0.01, event="speech_end")
    assert h.commits == 1


def test_word_growth_cancels_the_eou_grace() -> None:
    """Rules 1: "a new word means the user kept talking, so the continuation
    joins THIS turn". VAD events never touch the grace."""
    h = Harness()
    h.audio(0.1, event="speech_start")
    h.partial("what time")
    h.audio(0.6)
    h.endpointer.note_eou_hint()
    h.partial("what time is it in")  # growth
    h.clock.advance(te.EOU_GRACE_S * 2)
    assert h.commits == 0


def test_a_partial_that_does_not_grow_does_not_cancel_the_grace() -> None:
    h = Harness()
    h.audio(0.1, event="speech_start")
    h.partial("what time is it")
    h.audio(0.6)
    h.endpointer.note_eou_hint()
    h.partial("what time is it")  # same word count: not growth
    h.clock.advance(te.EOU_GRACE_S)
    assert h.commits == 1


def test_zero_grace_commits_immediately() -> None:
    """Rules 1: `EOU_GRACE_S <= 0` is the pre-A2 immediate commit."""
    h = Harness(eou_grace_s=0.0)
    h.audio(0.1, event="speech_start")
    h.audio(0.6)
    h.endpointer.note_eou_hint()
    assert h.commits == 1


def test_engine_eou_without_vad_finalizes_directly() -> None:
    """Rules 1, degraded path: Silero absent, `eou_hint` drives the turn."""
    h = Harness(vad=False)
    h.partial("hello")
    h.endpointer.note_eou_hint()
    h.clock.advance(te.EOU_GRACE_S)
    h.answer("hello")
    assert h.reasons == ["engine_eou"]


def test_partial_stall_is_rearmed_by_every_growing_partial() -> None:
    h = Harness()
    h.audio(0.1, event="speech_start")
    for i in range(4):
        h.partial(" ".join(["word"] * (i + 1)))
        h.clock.advance(te.TURN_MAX_PARTIAL_STALL_S - 0.5)
    assert h.commits == 0
    h.clock.advance(te.TURN_MAX_PARTIAL_STALL_S)
    assert h.commits == 1


def test_partial_stall_never_commits_an_empty_turn() -> None:
    """Rules 1: "never commit an empty turn from pure noise"."""
    h = Harness()
    h.audio(0.1, event="speech_start")
    h.partial("   ")
    h.clock.advance(te.TURN_MAX_PARTIAL_STALL_S * 2)
    assert h.commits == 0


def test_turn_timeout_bypasses_the_min_turn_guard() -> None:
    """Rules 2: `max_silence` finalizes with `seq=None`, guarded only by the
    `committing` latch, so a sub-guard turn still ends."""
    h = Harness()
    h.audio(0.1, event="speech_start")
    h.partial("hm")
    h.audio(0.05, event="turn_timeout", source="max_silence")
    assert h.commits == 1


# --------------------------------------------------------------------------
# the commit watchdog and the degraded paths (rules 2)
# --------------------------------------------------------------------------


def test_commit_watchdog_closes_the_turn_from_the_latest_partial() -> None:
    h = Harness()
    h.audio(0.1, event="speech_start")
    h.partial("turn the lights off")
    h.audio(1.0)
    h.audio(0.01, event="speech_end")
    assert h.commits == 1 and h.finals == []
    h.clock.advance(te.COMMIT_TIMEOUT_S)
    assert h.finals == [("turn the lights off", "silence:0.35", False)]


def test_an_engine_final_inside_the_window_disarms_the_watchdog() -> None:
    h = Harness()
    h.audio(0.1, event="speech_start")
    h.partial("partial text")
    h.audio(1.0)
    h.audio(0.01, event="speech_end")
    h.answer("the rescored text")
    h.clock.advance(te.COMMIT_TIMEOUT_S * 2)
    assert h.finals == [("the rescored text", "silence:0.35", False)]


def test_a_failing_commit_still_closes_the_turn() -> None:
    """Rules 1: "engine gone: still close the turn" (`realtime.py:254-257`)."""
    h = Harness()
    h.commit_error = RuntimeError("engine socket is gone")
    h.audio(0.1, event="speech_start")
    h.partial("close me anyway")
    h.audio(1.0)
    h.audio(0.01, event="speech_end")
    #: BRIEF 800: speech was heard, so the reason is `first_pass_lost` and the
    #: session holds the turn for the second listen; one final, as before.
    assert h.finals == [("close me anyway", te.REASON_FIRST_PASS_LOST, False)]


def test_a_failing_commit_with_nothing_heard_is_engine_send_failed() -> None:
    h = Harness()
    h.commit_error = RuntimeError("engine socket is gone")
    h.endpointer.client_commit()
    assert h.finals == [("", "engine_send_failed", False)]


def test_a_second_path_cannot_finalize_while_one_is_in_flight() -> None:
    """Rules 1: `_finalize` is a no-op if a finalize is already in flight."""
    h = Harness()
    h.audio(0.1, event="speech_start")
    h.partial("one turn only")
    h.audio(1.0)
    h.audio(0.01, event="speech_end")
    h.endpointer.client_commit()
    h.audio(0.01, event="turn_timeout", source="max_silence")
    assert h.commits == 1
    h.answer("one turn only")
    assert len(h.finals) == 1


def test_stale_timers_from_a_finished_turn_do_nothing() -> None:
    """Rules 2: the fallback, stall, grace and watchdog all check `turn_seq`."""
    h = Harness()
    h.audio(0.1, event="speech_start")
    h.partial("first")
    h.audio(0.2)
    h.audio(0.01, event="speech_end")  # incomplete: arms the 2.0 s fallback
    h.endpointer.client_commit()  # a different path ends the turn first
    h.answer("first")
    h.clock.advance(te.TURN_MAX_SILENCE_S * 2)
    assert h.reasons == ["client_commit"]


def test_close_cancels_every_timer_and_emits_nothing() -> None:
    """Contract 3.5: a turn in progress at disconnect never produces a final."""
    h = Harness()
    h.audio(0.1, event="speech_start")
    h.partial("mid turn")
    h.endpointer.close()
    h.clock.advance(60.0)
    assert h.finals == [] and h.commits == 0


# --------------------------------------------------------------------------
# a scripted partial stream across two turns
# --------------------------------------------------------------------------


def test_two_turns_on_one_session_keep_their_own_state() -> None:
    h = Harness()
    h.audio(0.1, event="speech_start")
    h.partial("first turn")
    h.audio(1.0)
    h.audio(0.01, event="speech_end")
    h.answer("first turn.")

    h.audio(0.1, event="speech_start")
    h.partial("second turn please")
    h.audio(1.0)
    h.audio(0.01, event="speech_end")
    h.answer("second turn please.")

    assert h.finals == [
        ("first turn.", "silence:0.35", False),
        ("second turn please.", "silence:0.35", False),
    ]
    assert h.endpointer.turn_seq == 2
    assert h.endpointer.latest_text == ""


def test_the_filter_verdict_reaches_the_session() -> None:
    """The interface is off by default; a filter that rejects marks the final."""

    class RejectEverything:
        def rejects(self, evidence: TurnEvidence) -> bool:
            assert evidence.reason == "client_commit"
            assert evidence.partial_growth == 2  # "one" -> "one two three"
            return True

    h = Harness(hallucination_filter=RejectEverything())
    h.audio(0.1, event="speech_start")
    h.partial("one")
    h.partial("one two three")
    h.endpointer.client_commit()
    h.answer("one two three")
    assert h.finals == [("one two three", "client_commit", True)]
