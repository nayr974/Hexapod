"""Task 40 Part B3: VAD events per turn, the number the next drift shows up in.

WHAT THIS FILE HAS TO PROVE

  1. THE FAULT OF 2026-09-15 MOVES IT. The capture gain went to -60 dB,
     Silero's absolute 0.5 could not be crossed, STT kept transcribing, and
     every turn closed by `partial_stall`. Every other instrument on the
     brain's `/health` read healthy. So the test stages exactly that -- turns
     that end with no VAD event at all -- and asserts the ratio goes to 0.0
     while `turns` climbs. Without this the counter is a field nobody has
     seen move.
  2. AND A HEALTHY SESSION DOES NOT. Run beside it, on the same counter,
     because a ratio that read 0.0 for everything would pass test 1 for ever.
     That is the `..._is_seen_to_fail...` half.
  3. NULL IS NOT ZERO. A ratio with no denominator is not a measurement, and
     a fresh brain must not report one.
  4. THE WIRING EXISTS. `turn_end` notes both halves and `/health` carries
     the block, asserted against the real module and the real health payload
     rather than against the shape of the code.

Nothing here touches a socket, a model, onnxruntime or the GPU: the
endpointer takes a `Clock` and a `VadVote` and the test supplies
`ManualClock` and `ScriptedVad`, exactly as `test_turn_end.py` does.
"""

from __future__ import annotations

import pytest
from brain.gateway_voice import turn_end as te
from brain.gateway_voice.turn_end import TurnEndpointer
from brain.gateway_voice.vad import ScriptedVad
from brain.gateway_voice.vadratio import VAD_TURNS, VadTurnRatio
from brain.turn import ManualClock

from tests.rules.live_state import no_live_state_dir  # noqa: F401

SR = 16000


@pytest.fixture(autouse=True)
def _clean_counter():
    """The registry is process-wide, so each test starts from a known zero.

    `clear()` exists for this and the process never calls it -- the same
    contract `IngestRegistry.clear` carries.
    """
    VAD_TURNS.clear()
    yield
    VAD_TURNS.clear()


class Harness:
    """One endpointer, one scripted VAD, one manual clock. `test_turn_end`'s."""

    def __init__(self) -> None:
        self.clock = ManualClock()
        self.vad = ScriptedVad(SR)
        self.finals: list[tuple[str, str]] = []
        self.endpointer = TurnEndpointer(
            send_commit=lambda: None,
            emit_final=lambda text, reason, rejected: self.finals.append(
                (text, reason)
            ),
            clock=self.clock,
            vad=self.vad,
        )

    def audio(self, seconds: float, *, event: str | None = None, source: str = "") -> None:
        if event:
            self.vad.emit(event, source=source)
        self.endpointer.feed_audio(b"\x00\x00" * int(SR * seconds))

    def partial(self, text: str) -> None:
        self.endpointer.note_partial(text)

    def answer(self, text: str) -> None:
        self.endpointer.note_engine_final(text)

    def healthy_turn(self, text: str) -> None:
        """A turn as it runs when the microphone is at 0.00 dB.

        `speech_start` then `speech_end`, the L2 endpointer says complete, and
        the turn ends `silence:0.35`. Two VAD events, one turn.
        """
        self.audio(0.1, event="speech_start")
        self.partial(text)
        self.audio(1.0)
        self.audio(0.05, event="speech_end")
        self.answer(text)

    def deaf_turn(self, text: str) -> None:
        """A turn as it ran between 2026-09-15 22:00Z and 2026-09-16 04:17Z.

        NO VAD EVENT AT ALL -- Silero's absolute 0.5 cannot be crossed 60 dB
        down -- while STT goes on emitting partials from the same bytes. Path
        5, the partial stall, is what closes it. Zero VAD events, one turn.
        """
        self.partial(text)
        self.partial(text + " and")
        self.clock.advance(te.TURN_MAX_PARTIAL_STALL_S)
        self.answer(text + " and")


# --------------------------------------------------------------------------
# 1 and 2: the fault moves it, and a healthy session does not
# --------------------------------------------------------------------------


def test_the_capture_gain_fault_drives_the_ratio_to_zero() -> None:
    """Seven turns of the 2026-09-15 fault shape and nothing else."""
    h = Harness()
    for index in range(7):
        h.deaf_turn(f"utterance {index}")
    snap = VAD_TURNS.snapshot()
    assert snap["turns"] == 7
    assert snap["events"] == 0
    assert snap["per_turn"] == 0.0
    assert snap["recent_per_turn"] == 0.0
    # The other half of the rule's signature: which path closed them.
    assert snap["reasons"] == {"partial_stall": 7}
    assert h.finals and all(reason == "partial_stall" for _, reason in h.finals)


def test_a_healthy_session_reads_two_and_is_the_seen_to_fail_half() -> None:
    """The SAME counter, the SAME harness, a microphone at 0.00 dB.

    Every assertion in the test above flips here. Without this one, a counter
    that returned 0.0 unconditionally -- or one wired to nothing -- would pass
    the fault test for ever, which is the checker-that-cannot-fail this
    project keeps finding.
    """
    h = Harness()
    for index in range(7):
        h.healthy_turn(f"utterance {index}")
    snap = VAD_TURNS.snapshot()
    assert snap["turns"] == 7
    assert snap["events"] == 14
    assert snap["per_turn"] == 2.0
    assert snap["recent_per_turn"] == 2.0
    assert snap["kinds"] == {"speech_start": 7, "speech_end": 7}
    assert snap["reasons"] == {"silence": 7}


def test_the_drift_is_visible_in_the_recent_window_before_the_lifetime_mean() -> None:
    """THE REASON `recent_per_turn` EXISTS, staged as the night ran.

    The gain changed mid-session and the brain never restarted, so by the time
    Ryan complained the lifetime mean carried hours of healthy turns. Twenty
    healthy turns then ten deaf ones: the lifetime mean is still well above
    one, and the recent window is already halfway to the floor.
    """
    h = Harness()
    for index in range(20):
        h.healthy_turn(f"before {index}")
    for index in range(10):
        h.deaf_turn(f"after {index}")
    snap = VAD_TURNS.snapshot()
    assert snap["turns"] == 30
    assert snap["per_turn"] == pytest.approx(40 / 30, abs=0.001)
    assert snap["per_turn"] > 1.3
    # The window is 20 turns: ten deaf and ten healthy, so 20 events over 20.
    assert snap["recent_turns"] == 20
    assert snap["recent_per_turn"] == 1.0
    # And ten more deaf turns put it on the floor while the lifetime mean is
    # still a number a reader would not blink at.
    for index in range(10):
        h.deaf_turn(f"more {index}")
    snap = VAD_TURNS.snapshot()
    assert snap["recent_per_turn"] == 0.0
    assert snap["per_turn"] == 1.0


# --------------------------------------------------------------------------
# 3: null is not zero
# --------------------------------------------------------------------------


def test_a_fresh_counter_reports_null_and_not_a_ratio_of_zero() -> None:
    snap = VAD_TURNS.snapshot()
    assert snap["turns"] == 0
    assert snap["per_turn"] is None
    assert snap["recent_per_turn"] is None


def test_a_turn_still_open_is_pending_and_in_neither_ratio() -> None:
    """"The VAD is firing and this turn has not closed" must be readable
    apart from "the VAD is not firing"."""
    h = Harness()
    h.audio(0.1, event="speech_start")
    snap = VAD_TURNS.snapshot()
    assert snap["events"] == 1
    assert snap["turns"] == 0
    assert snap["pending"] == 1
    assert snap["per_turn"] is None


def test_the_silence_reason_is_folded_so_the_gap_does_not_grow_a_key() -> None:
    """`silence:0.35` and `silence:0.60` are one path, and the value is
    already in the log line."""
    counter = VadTurnRatio()
    counter.note_turn("silence:0.35")
    counter.note_turn("silence:0.60")
    counter.note_turn("partial_stall")
    assert counter.snapshot()["reasons"] == {"silence": 2, "partial_stall": 1}


def test_the_recent_window_is_bounded_at_its_documented_size() -> None:
    counter = VadTurnRatio()
    for _ in range(200):
        counter.note_turn("silence:0.35")
    assert counter.snapshot()["recent_turns"] == 20


# --------------------------------------------------------------------------
# 4: the wiring
# --------------------------------------------------------------------------


def test_a_turn_finalized_twice_counts_once() -> None:
    """The denominator is `_emit`, not `_finalize`.

    The commit watchdog can fire after a `_finalize` that got no engine final,
    and a turn counted at both would be one turn with two denominators --
    which is a ratio that drifts downward on a healthy session and would have
    been read as this very fault.
    """
    h = Harness()
    h.audio(0.1, event="speech_start")
    h.partial("stop")
    h.audio(1.0)
    h.audio(0.05, event="speech_end")  # `_finalize` -- no engine final yet
    assert VAD_TURNS.snapshot()["turns"] == 0, "the commit is in flight"
    h.clock.advance(te.COMMIT_TIMEOUT_S)  # the watchdog closes it from the partial
    assert VAD_TURNS.snapshot()["turns"] == 1
    assert VAD_TURNS.snapshot()["per_turn"] == 2.0


def test_every_finalize_reason_the_module_declares_can_reach_the_counter() -> None:
    """A reader and a writer share the key as one constant, never two strings.

    `turn_end.REASONS` is the writer's list; folding `silence:<gap>` to
    `silence` is the one transformation, and it is the one the module
    documents.
    """
    counter = VadTurnRatio()
    for reason in te.REASONS:
        counter.note_turn(reason)
    assert set(counter.snapshot()["reasons"]) == set(te.REASONS)


def test_the_health_payload_carries_the_block_under_voice() -> None:
    """Against the real `/health` assembly, not against the shape of the code.

    `null` when the gateway is not mounted, for `mic_ingest`'s reason: with no
    gateway there are no sockets and no turns, so a zero would be a claim
    nobody made.
    """
    from brain.app import Brain, Config

    # No gateway mounted: NOT MEASURED, and the field says so by being
    # null-valued rather than by reading 0.
    off = Brain(Config(prompts_root="prompts")).health()
    assert off["voice"]["vad_per_turn"] is None

    mounted = Brain(
        Config.from_env({"BRAIN_VOICE_ENABLED": "1", "BRAIN_PROMPTS_ROOT": "prompts"})
    )
    block = mounted.health()["voice"]["vad_per_turn"]
    assert block is not None
    assert block["turns"] == 0 and block["per_turn"] is None
    # And it is the SAME counter the endpointer writes to, not a second one.
    Harness().healthy_turn("hello")
    block = mounted.health()["voice"]["vad_per_turn"]
    assert block["turns"] == 1 and block["per_turn"] == 2.0


def test_the_endpointer_notes_the_event_before_any_guard() -> None:
    """`_on_vad`'s FIRST statement, walked with `ast`.

    `ingest.on_binary`'s rule exactly: a counter one guard lower is a counter
    that reads zero both when the VAD is silent and when the endpointer
    decided not to act on it, and telling those two apart is the whole job.
    """
    import ast
    import inspect

    tree = ast.parse(inspect.getsource(TurnEndpointer._on_vad).lstrip())
    body = tree.body[0].body
    first = body[0]
    assert isinstance(first, ast.Expr)
    assert isinstance(first.value, ast.Call)
    assert ast.unparse(first.value.func) == "VAD_TURNS.note_event"
