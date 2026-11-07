"""Task 39 Part E: the barge-in and echo gates, keyed on `playback`.

`docs/rules/voice-gateway.md` sections 3, 4, 6, 8 and 9 moved to
`brain/gateway_voice/gates.py` as a table with their reasons. This file is the
fixture day of that table -- one case per row, driven through the real
`decide_barge` -- plus the three checks that make the `audio.end` trap
impossible rather than documented.

THE DISTINCTION UNDER TEST. `audio.end` (voice protocol v1 5.5) means the
GATEWAY STOPPED SENDING. Task 39 Part D measured that up to **3 s** before the
listener stops hearing, on a 256 ms ALSA buffer plus the body's queue. A gate
that keys on it suppresses words the user has not heard yet (the echo check) or
treats the robot's own tail as finished (the barge gate) -- judgement errors
with no error, which is what `body/shell/audio.py:874-878` records being chased
in the thresholds for months.
"""

from __future__ import annotations

import ast
import dataclasses
import pathlib

import pytest
from brain.body import v2
from brain.gateway_voice import gates as G
from brain.gateway_voice.gates import (
    BARGE_GATES,
    BARGE_REASONS,
    CARRIED,
    HALLUCINATION_TIERS,
    BargeInput,
    decide_barge,
    echo_check,
)
from brain.gateway_voice.playback import (
    DRAIN_GUARD_S,
    FRESH_S,
    PLAYBACK_STATES,
    SOURCE_BUFFER,
    SOURCE_DEVICE,
    SOURCE_UNREAD,
    PlaybackRegistry,
    PlaybackTracker,
    PlaybackWindow,
)

from brain import speech_onset

REPO = pathlib.Path(__file__).resolve().parents[2]
RULES = REPO / "docs" / "rules" / "voice-gateway.md"


def frame(**kw):
    base = {
        "type": "playback", "ts": "2026-09-15T06:00:00.000Z", "run_id": "r1",
        "state": "position", "samples_played": 24_000, "sample_rate": 24_000,
        "position_source": SOURCE_DEVICE, "clauses_played": 1,
        "text_played": "Hi there.",
    }
    base.update(kw)
    return base


def window(*, now=1.0, at=0.9, **kw) -> PlaybackWindow:
    tracker = PlaybackTracker("reachy")
    tracker.note(frame(**kw), now=at)
    return tracker.window(now=now)


# =========================================================================
# 1. `audio.end` cannot enter the position path -- three ways
# =========================================================================


def test_the_tracker_refuses_a_frame_that_is_not_a_playback_frame():
    """**TRAP 1.** The frame that means "the gateway stopped sending" is not a
    playback frame, and this is where that stops being a matter of care."""
    tracker = PlaybackTracker("reachy")
    with pytest.raises(ValueError, match="playback"):
        tracker.note({"type": "audio.end"})
    with pytest.raises(ValueError, match="playback"):
        tracker.note({"type": "audio.cancelled", "state": "end"})


def test_the_state_vocabulary_is_the_contracts_closed_four():
    """**TRAP 2.** There is no state named for a send, and a frame carrying one
    is refused rather than defaulted."""
    assert PLAYBACK_STATES == ("start", "position", "end", "cancelled")
    from body import frames as body_frames

    assert body_frames.PLAYBACK_STATES == PLAYBACK_STATES
    tracker = PlaybackTracker("reachy")
    with pytest.raises(ValueError, match="state"):
        tracker.note(frame(state="sent"))


def test_a_position_only_ever_comes_from_a_playback_frame():
    """**TRAP 3.** `heard_through_s()` is the only position accessor and it
    returns None for every source a threshold may not be tuned against, so no
    number computed from the gateway's send state can reach a comparison."""
    assert PlaybackWindow().heard_through_s() is None, "never seen: no position"
    assert window(position_source=SOURCE_BUFFER).heard_through_s() is None, (
        "`buffer` is the deployed app's ~256 ms-early depth: no threshold")
    assert window(position_source=SOURCE_UNREAD).heard_through_s() is None
    assert window(at=0.0, now=FRESH_S + 1.0).heard_through_s() is None, "stale"
    assert window().heard_through_s() == pytest.approx(1.0), "device: one second"


FORBIDDEN_NAMES = {"_speaking", "_utterance_open", "audio_end", "speaking"}
GATE_FILES = (
    "brain/src/brain/gateway_voice/gates.py",
    "brain/src/brain/gateway_voice/playback.py",
)


@pytest.mark.parametrize("path", GATE_FILES)
def test_no_gate_file_references_the_gateways_send_state(path):
    """**TRAP 4, ON THE CODE.** Neither file may name the flag `audio.end`
    clears, nor compare against the end frame's own spelling. Prose may say the
    words -- that is where the reason lives -- so this walks the AST and reads
    identifiers and comparisons, not text."""
    tree = ast.parse((REPO / path).read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            assert node.id not in FORBIDDEN_NAMES, f"{path}: reads {node.id}"
        if isinstance(node, ast.Attribute):
            assert node.attr not in FORBIDDEN_NAMES, f"{path}: reads .{node.attr}"
        if isinstance(node, ast.arg):
            assert node.arg not in FORBIDDEN_NAMES, f"{path}: takes {node.arg}"
        if isinstance(node, ast.Compare):
            for operand in [node.left, *node.comparators]:
                for leaf in ast.walk(operand):
                    if isinstance(leaf, ast.Constant) and leaf.value == "audio.end":
                        raise AssertionError(f"{path}: compares against audio.end")


def test_seen_to_fail_the_ast_check_catches_the_deployed_shape():
    """THE PRE-FIX SHAPE, RUN. `session.py`'s trigger was
    `speech_start and self._speaking`, and `_speaking` is cleared where the
    gateway sends `audio.end`. Put that expression in a gate file and the check
    above fires."""
    tree = ast.parse("if event == 'speech_start' and self._speaking: barge()")
    hits = [n.attr for n in ast.walk(tree)
            if isinstance(n, ast.Attribute) and n.attr in FORBIDDEN_NAMES]
    assert hits == ["_speaking"]
    tree2 = ast.parse("if frame['type'] == 'audio.end': playing = False")
    compares = [n for n in ast.walk(tree2) if isinstance(n, ast.Compare)]
    assert any(
        isinstance(leaf, ast.Constant) and leaf.value == "audio.end"
        for c in compares for operand in [c.left, *c.comparators]
        for leaf in ast.walk(operand)
    )


# =========================================================================
# 2. the 3 s, made safe by construction
# =========================================================================


def test_a_playback_frame_outranks_the_send_state_in_both_directions():
    """The body's `end` is the LISTENER's end and it is believed over a gateway
    that is still sending; a `position` frame is believed over a gateway that
    has stopped."""
    ended = window(state="end").audible(gateway_sending=True, sending_stopped_s=None)
    assert ended.audible is False and ended.source == "playback"
    playing = window(state="position").audible(gateway_sending=False,
                                               sending_stopped_s=0.0)
    assert playing.audible is True and playing.source == "playback"


def test_without_a_playback_frame_the_send_end_is_held_for_the_drain():
    """**THE 3 SECONDS.** With no frame the only signal is the gateway's send
    state, which goes False up to `DRAIN_GUARD_S` before the sound stops. The
    fallback errs towards "the robot may still be talking", which is the
    direction that protects both gates."""
    empty = PlaybackWindow()
    assert empty.audible(gateway_sending=True, sending_stopped_s=None).audible
    just_stopped = empty.audible(gateway_sending=False, sending_stopped_s=0.5)
    assert just_stopped.audible is True
    assert just_stopped.source == "gateway_send", "and it says it is degraded"
    drained = empty.audible(gateway_sending=False,
                            sending_stopped_s=DRAIN_GUARD_S + 0.1)
    assert drained.audible is False and drained.source == "silent"


def test_seen_to_fail_keying_on_the_send_end_calls_the_robot_silent_too_early():
    """THE FAULT, RUN. Half a second after the gateway's `audio.end` the
    listener is still hearing the reply. A gate that read the send state raw
    calls the session silent and admits a barge on the robot's own tail; the
    guard calls it audible."""
    empty = PlaybackWindow()
    raw_answer = False  # what `self._speaking` says at +0.5 s
    assert raw_answer is False
    assert empty.audible(gateway_sending=False, sending_stopped_s=0.5).audible is True


def test_a_stale_playback_frame_does_not_beat_the_fallback():
    """A body that stopped sending frames tells us nothing about now, and
    treating its last `position` as current would be the same class of error."""
    stale = window(at=0.0, now=FRESH_S + 1.0, state="position")
    answer = stale.audible(gateway_sending=False,
                           sending_stopped_s=DRAIN_GUARD_S + 1.0)
    assert answer.audible is False and answer.source == "silent"


# =========================================================================
# 3. the echo check: position first, text as the second vote
# =========================================================================


def echo_input(**kw) -> BargeInput:
    base = dict(
        playback=window(text_played="Hi there. Good to see you."),
        heard_text="good to see you",
        tts_text="Hi there. Good to see you. How was your day?",
        tts_text_age_s=1.0,
        gateway_sending=True,
        speech_run_s=1.0,
    )
    base.update(kw)
    return BargeInput(**base)


def test_both_votes_agree_and_the_row_says_so():
    verdict = echo_check(echo_input())
    assert verdict.is_echo is True
    assert verdict.reason == G.REASON_ECHO_POSITION
    assert verdict.text_match is True


def test_the_position_refutes_a_text_match_on_words_not_yet_heard():
    """**THE READING THE DEPLOYED APP COULD NOT MAKE.** The microphone heard
    words that are in the reply, and the device says the listener has not heard
    them yet -- so it is a person saying them, not an echo. The Pi suppressed
    this case; `body/shell/audio.py:874-878` calls it "suppressing words the
    user has not heard yet"."""
    verdict = echo_check(echo_input(
        playback=window(text_played="Hi there.", samples_played=12_000),
        heard_text="how was your day",
    ))
    assert verdict.text_match is True, "the words ARE in the reply"
    assert verdict.is_echo is False
    assert verdict.reason == G.REASON_ECHO_REFUTED


def test_an_untrusted_position_falls_back_to_the_pis_answer_and_names_it():
    """`buffer` and `unread` never reach a comparison. The check degrades to
    the text vote, and the row carries `echo_text_only` so a reader can tell a
    measured suppression from a guessed one."""
    for source in (SOURCE_BUFFER, SOURCE_UNREAD):
        verdict = echo_check(echo_input(
            playback=window(position_source=source), heard_text="how was your day"))
        assert verdict.is_echo is True
        assert verdict.reason == G.REASON_ECHO_TEXT_ONLY
        assert verdict.heard_through_s is None, "no number was compared"


def test_the_pis_two_text_conditions_are_carried_whole():
    """Rules 4: `_ECHO_CHECK_MIN_WORDS = 3` ("a single common word like 'yes'
    appears in too many sentences") and `ECHO_FRESHNESS_S = 5.0`."""
    assert G.ECHO_MIN_WORDS == 3 and G.ECHO_FRESHNESS_S == 5.0
    assert echo_check(echo_input(heard_text="good to")).is_echo is False
    assert echo_check(echo_input(tts_text_age_s=5.1)).is_echo is False
    assert echo_check(echo_input(tts_text_age_s=None)).is_echo is False


def test_the_normalisation_is_the_pis():
    assert G.normalise("Hi THERE, Ryan!") == "hi there ryan"
    assert echo_check(echo_input(heard_text="Good to see you!")).is_echo is True


# =========================================================================
# 4. the fixture day: one case per gate row, through the real decide_barge
# =========================================================================


@dataclasses.dataclass
class Case:
    name: str
    gate: str
    fire: bool
    kw: dict


SPEAKING = dict(gateway_sending=True, sending_stopped_s=None)

CASES = [
    Case("a silent session has nothing to barge", "audible", False,
         dict(gateway_sending=False, sending_stopped_s=DRAIN_GUARD_S + 1.0,
              heard_text="stop talking please", speech_run_s=1.0)),
    Case("the robot's own voice coming back is not a barge", "echo", False,
         dict(playback=window(text_played="Hi there. Good to see you."),
              heard_text="good to see you", speech_run_s=1.0,
              tts_text="Hi there. Good to see you.", tts_text_age_s=1.0,
              **SPEAKING)),
    Case("a one-word partial waits for the final", "trust_words", False,
         dict(heard_text="stop", speech_run_s=1.0, **SPEAKING)),
    Case("300 ms of noise cannot barge", "speech_run", False,
         dict(heard_text="", speech_run_s=0.3, **SPEAKING)),
    Case("a barge 1 s after the last one is machine-gunning", "cooldown", False,
         dict(heard_text="no stop that", speech_run_s=0.5,
              since_last_barge_s=1.0, **SPEAKING)),
    Case("in a crowd an unnamed partial does not take the floor", "name_gate",
         False,
         dict(heard_text="and then we went home", speech_run_s=1.0, faces=3,
              **SPEAKING)),
    Case("a person interrupting during playback barges", "fired", True,
         dict(playback=window(text_played="Hi there."),
              heard_text="no wait stop", speech_run_s=1.0,
              tts_text="Hi there. Good to see you.", tts_text_age_s=1.0,
              **SPEAKING)),
    Case("a long run with no words yet barges once it passes the floor",
         "fired", True,
         dict(playback=window(text_played="Hi there."), heard_text="",
              speech_run_s=0.5, tts_text="Hi there.", tts_text_age_s=1.0,
              heard_is_final=False, **SPEAKING)),
    Case("the name in a crowd stays instant", "fired", True,
         dict(playback=window(text_played="Hi there."),
              heard_text="reachy stop that", wake_name_heard=True, faces=3,
              speech_run_s=1.0, tts_text="Hi there.", tts_text_age_s=1.0,
              **SPEAKING)),
    Case("the cooldown override lets a long run through sooner", "fired", True,
         dict(playback=window(text_played="Hi there."),
              heard_text="no really stop", speech_run_s=1.0,
              since_last_barge_s=1.5, tts_text="Hi there.",
              tts_text_age_s=1.0, **SPEAKING)),
    Case("with no playback frame at all the drain guard still admits a barge",
         "fired", True,
         dict(playback=PlaybackWindow(), heard_text="no wait stop",
              speech_run_s=1.0, gateway_sending=False, sending_stopped_s=0.5,
              tts_text="Hi there.", tts_text_age_s=1.0)),
]


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
def test_the_fixture_day(case):
    """One case per gate, and the fires, through the real table."""
    base = dict(playback=PlaybackWindow())
    base.update(case.kw)
    verdict = decide_barge(BargeInput(**base))
    assert verdict.fire is case.fire, verdict
    if case.fire:
        assert verdict.reason == G.REASON_FIRED
    else:
        deciding = next(g for g in BARGE_GATES if g.name == case.gate)
        assert verdict.reason == deciding.reason, (
            f"{case.name}: expected {case.gate} to decide, got {verdict.reason}")


def test_every_gate_in_the_table_has_a_case_on_the_fixture_day():
    """A row added without a case fails here, which is what makes the table
    drive the test rather than sit beside it."""
    covered = {c.gate for c in CASES}
    assert {g.name for g in BARGE_GATES} <= covered, (
        f"no fixture-day case for {sorted({g.name for g in BARGE_GATES} - covered)}")


def test_every_gate_carries_its_source_and_its_reason():
    for gate in BARGE_GATES:
        assert gate.reason in BARGE_REASONS, gate.name
        assert gate.source.startswith("rules "), gate.name
        assert len(gate.why) > 40, f"{gate.name}: a reason, not a label"


def test_the_row_carries_the_deciding_gate_and_every_suppressing_vote():
    verdict = decide_barge(BargeInput(
        playback=PlaybackWindow(), heard_text="stop", speech_run_s=0.1,
        gateway_sending=False, sending_stopped_s=DRAIN_GUARD_S + 1.0))
    row = verdict.as_row()
    assert row["barge_fired"] is False
    assert row["barge_gate"] == G.REASON_NOT_AUDIBLE
    assert row["barge_audible_source"] == "silent"
    # Every gate votes, not only the deciding one: "the cooldown would also
    # have stopped this" is worth having when a barge is argued about later.
    assert G.REASON_TRUST_WORDS in row["barge_votes"]
    assert G.REASON_SPEECH_RUN in row["barge_votes"]


def test_seen_to_fail_the_gate_order_is_load_bearing():
    """`echo` runs before the four gates about the PERSON, so a reply the robot
    is hearing itself say is never charged to the speaker's cooldown or word
    count. Reordering the table changes the reason on the row, which is the
    thing a later reader would be arguing from."""
    names = [g.name for g in BARGE_GATES]
    assert names.index("audible") < names.index("echo") < names.index("trust_words")
    echoing = decide_barge(echo_input(heard_text="good to see you", faces=3))
    assert echoing.reason == G.REASON_ECHO_POSITION, (
        "the echo decides, not the crowd gate that would also have suppressed")


# =========================================================================
# 5. what is carried and NOT exercised, said here as well as in the module
# =========================================================================


def test_the_carried_values_match_the_rules_document():
    """A value carried but not acted on can drift from its extraction with
    nobody running it. This is what stops that."""
    text = RULES.read_text()
    for row in CARRIED:
        if isinstance(row.value, float) and row.value == int(row.value):
            spellings = (f"{row.value}", f"{int(row.value)}", f"{row.value:.1f}")
        else:
            spellings = (f"{row.value}",)
        if isinstance(row.value, (int, float)):
            assert any(s in text for s in spellings), f"{row.key}={row.value}"


def test_the_unexercised_rules_say_so_and_name_a_file_that_exists():
    """CLAUDE.md: a rule that cannot be exercised yet is recorded as untested.
    And the owner it names is checked for existing -- "a docstring naming a
    caller that does not exist" is on this slice's list of faults."""
    unexercised = [r for r in CARRIED if not r.exercised]
    assert unexercised, "the record is the point; an empty list means it was lost"
    for row in CARRIED:
        if row.owner:
            assert (REPO / row.owner).exists(), f"{row.key} names {row.owner}"


def test_the_hallucination_cascade_is_carried_off_with_its_reason():
    """Rules 6's own last row: the cascade is FULLY INERT under cortex, not
    merely untested, and three of its four tiers need per-word logprob or word
    timestamps that this STT does not emit. Carrying it live would re-introduce
    floors that were "silently dropping real speech"."""
    live = [r for r in HALLUCINATION_TIERS if r.exercised]
    assert {r.key for r in live} == {"PRE_GATE_NON_LEXICAL", "PARTIAL_GROWTH_BYPASS"}
    for row in live:
        assert (REPO / row.owner.split(":")[0]).exists(), row.key
    needs_signal = [r for r in HALLUCINATION_TIERS
                    if "NEEDS" in r.why.upper()]
    assert len(needs_signal) >= 3, "the tiers that cannot run say why"


# =========================================================================
# 6. the registry, and the frame's own new field
# =========================================================================


def test_the_registry_keeps_one_tracker_per_session_and_counts_refusals():
    reg = PlaybackRegistry()
    assert reg.window("reachy").seen is False
    reg.note("reachy", frame())
    assert reg.window("reachy").seen is True
    assert reg.window("other").seen is False
    with pytest.raises(ValueError):
        reg.note("reachy", {"type": "audio.end"})
    assert reg.refused == 1, "a refusal is counted, not only raised past"
    snap = reg.snapshot()
    assert snap["sources"]["reachy"] == SOURCE_DEVICE
    assert snap["trusted"] == ["reachy"]


def test_position_source_travels_on_the_frame_and_absent_reads_as_unread():
    """Contract 3.8, CHANGE-LOG 2026-09-15. A body older than this change says
    nothing about where its position came from, and that silence must not read
    as the trusted source."""
    from body import frames as body_frames

    assert body_frames.POSITION_SOURCES == v2.POSITION_SOURCES
    built = body_frames.playback("position", run_id="r1", samples_played=1,
                                 sample_rate=24_000, position_source="device")
    assert built["position_source"] == "device"
    assert v2.parse(built).data["position_source"] == "device"
    old_body = {k: v for k, v in built.items() if k != "position_source"}
    assert v2.parse(old_body).data["position_source"] == "unread"
    assert window(**{"position_source": None}).source == SOURCE_UNREAD
    with pytest.raises(ValueError, match="position_source"):
        body_frames.playback("position", run_id="r1", samples_played=1,
                             sample_rate=24_000, position_source="dac")


def test_seen_to_fail_absent_read_as_device_would_trust_the_old_estimate():
    """THE FAULT, RUN. Reading a missing `position_source` as `device` gives a
    real number from a body whose position may be the 256 ms-early buffer
    depth, and the gate compares against it."""
    permissive = (frame().get("position_source") or SOURCE_DEVICE)
    assert permissive == SOURCE_DEVICE
    missing = {k: v for k, v in frame().items() if k != "position_source"}
    assert (missing.get("position_source") or SOURCE_DEVICE) == SOURCE_DEVICE, (
        "the permissive read invents a trusted source out of an absent one")
    tracker = PlaybackTracker("reachy")
    tracker.note(missing, now=0.0)
    assert tracker.window(now=0.1).source == SOURCE_UNREAD
    assert tracker.window(now=0.1).heard_through_s() is None


# =========================================================================
# 7. the gateway end to end: the arm, the fire, and the queue it clears
# =========================================================================


import time  # noqa: E402

from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig  # noqa: E402
from brain.gateway_voice.floor import FLOOR  # noqa: E402
from brain.gateway_voice.playback import PLAYBACK  # noqa: E402
from brain.gateway_voice.session import VoiceSession  # noqa: E402
from brain.gateway_voice.vad import ScriptedVad  # noqa: E402

#: 100 ms of 16 kHz mono PCM16, which is what the endpointer's audio clock
#: advances by per call.
PCM_100MS = b"\x00" * 3200


class _Sends:
    def __init__(self) -> None:
        self.frames: list[dict] = []

    async def json(self, frame) -> None:
        self.frames.append(frame)

    async def bytes(self, data: bytes) -> None:  # pragma: no cover
        pass

    def kinds(self) -> list[str]:
        return [str(f.get("type")) for f in self.frames]


@pytest.fixture()
def clean_registries(tmp_path):
    """The THREE process-wide singletons, emptied around each case.

    The first two are module singletons for the reason `heard.HEARD` is -- the
    socket that decides and the socket that is silenced are different objects
    -- so a case that left state behind would be read by the next one.

    THE THIRD IS THE ONSET WRITER, and this fixture was written without it for
    the reason such things are always missed: nothing here mentions it. A
    `VoiceSession` takes the PROCESS's writer when none is injected
    (`gateway_voice/session.py:475`) and `vad.on_onset` is wired to it at
    `:486`, so every `session.endpointer.vad.emit("speech_start")` below marks
    the process busy, and only a run's terminal clears it. Nothing in this file
    reaches a terminal, so the state outlived the file: on 2026-09-25
    `test_the_onset_arms_and_the_run_length_decides` left `busy_effective` true
    and, in two of three shuffled orders, `tests/rules/test_yield.py`'s two
    deferred-warm cases then read it through `VoiceAdmission.busy()` and the
    warm they wait for never left (task 110 B.5's receipt; the leak is older
    than the run that found it). Pointed at this case's own tmp directory, so
    a suite run beside the live robot cannot read or write its state either.
    """
    writer = speech_onset.OnsetWriter(str(tmp_path / "speech-onset.json"))
    writer.start()
    previous = speech_onset.set_writer(writer)
    PLAYBACK.clear()
    FLOOR.clear()
    try:
        yield
    finally:
        PLAYBACK.clear()
        FLOOR.clear()
        speech_onset.set_writer(previous)


def mic_socket(rows: list) -> VoiceSession:
    sends = _Sends()
    session = VoiceSession(
        send_json=sends.json, send_bytes=sends.bytes, config=VoiceConfig(),
        stt_engine=StubSttEngine(), tts_engine=StubTtsEngine(delay_s=0.001),
        ledger=rows.append, vad=ScriptedVad(), drive=False, session_id="reachy",
    )
    session.sends = sends  # type: ignore[attr-defined]
    return session


async def feed(session: VoiceSession, n: int = 1) -> None:
    for _ in range(n):
        await session.on_binary(PCM_100MS)


@pytest.mark.asyncio
async def test_the_onset_arms_and_the_run_length_decides(clean_registries):
    """**THE STRUCTURAL CHANGE, AND WHY IT IS FORCED.** Silero calls
    `speech_start` after 0.10 s (rules 3) and rules 4's floor is 0.4 s of
    continuous speech, so a gate evaluated at the instant of the trigger would
    fail on every barge for ever, with a plausible reason on every row. The
    onset arms; the table is asked again on every frame."""
    rows: list = []
    session = mic_socket(rows)
    PLAYBACK.note("reachy", frame(state="position", text_played="Hi there."))
    try:
        session.endpointer.vad.emit("speech_start")
        await feed(session)
        assert session._barge_armed_audio_s is not None, "armed by the onset"
        assert session.barge_verdict.fire is False
        assert session.barge_verdict.reason == G.REASON_SPEECH_RUN, (
            "0.1 s of speech is inside rules 4's 0.4 s ambient floor")
        assert "barge_in" not in session.sends.kinds()

        await feed(session, 4)   # the run passes 0.4 s
        assert "barge_in" in session.sends.kinds()
        assert session.barge_verdict.fire is True
        assert session.barge_verdict.audible.source == "playback", (
            "the body's own device position said the robot was audible")
        assert session._barge_armed_audio_s is None, "and the arm is spent"
    finally:
        await session.aclose()


@pytest.mark.asyncio
async def test_a_silent_session_never_barges_however_long_the_run(clean_registries):
    """No playback frame, and the gateway sent nothing: there is no reply to
    interrupt, so the onset is speech and not a barge."""
    rows: list = []
    session = mic_socket(rows)
    try:
        session.endpointer.vad.emit("speech_start")
        await feed(session, 20)
        assert "barge_in" not in session.sends.kinds()
        assert session.barge_verdict.reason == G.REASON_NOT_AUDIBLE
    finally:
        await session.aclose()


@pytest.mark.asyncio
async def test_the_robots_own_voice_coming_back_is_never_a_barge(clean_registries):
    """The echo check, through the real socket. The microphone hears the words
    the device says the listener has already heard, and the reply survives."""
    rows: list = []
    session = mic_socket(rows)
    PLAYBACK.note("reachy", frame(state="position",
                                  text_played="Good to see you again."))
    try:
        session._tts_text = "Good to see you again. How was the day?"
        session._tts_text_at = time.monotonic()
        session.endpointer.vad.emit("speech_start")
        await feed(session)
        # The transcript arrives AFTER the onset, as a partial does -- and the
        # onset cleared whatever the previous turn had left behind.
        assert session._heard_text == ""
        session._heard_text = "good to see you again"
        await feed(session, 9)
        assert "barge_in" not in session.sends.kinds()
        assert session.barge_verdict.reason == G.REASON_ECHO_POSITION
    finally:
        await session.aclose()


@pytest.mark.asyncio
async def test_the_gate_rows_task_30_writes_carry_the_new_reasons(clean_registries):
    """A barge clears the queue (results 30 Part C) and every reply it silences
    writes a `speech_dropped` row carrying the gate that decided."""
    rows: list = []
    session = mic_socket(rows)
    PLAYBACK.note("reachy", frame(state="position", text_played="Hi there."))

    class _Speaker:
        socket_id = "spk"

        def __init__(self) -> None:
            self.dropped: list[dict] = []

        def holds_floor(self) -> bool:
            return True

        async def take_floor(self) -> None:  # pragma: no cover
            pass

        async def drop_speech(self, why_, *, role, barge_run_id=None,
                              queue_depth=0, gate=None) -> None:
            self.dropped.append({"why": why_, "role": role, "gate": gate})

    speaking, queued = _Speaker(), _Speaker()
    FLOOR.admit("reachy", speaking)
    FLOOR.admit("reachy", queued)
    try:
        session.endpointer.vad.emit("speech_start")
        await feed(session, 6)
        assert "barge_in" in session.sends.kinds()
        assert speaking.dropped and queued.dropped, "the queue is cleared too"
        for hit in (speaking.dropped[0], queued.dropped[0]):
            gate = hit["gate"]
            assert gate["barge_fired"] is True
            assert gate["barge_gate"] == G.REASON_FIRED
            assert gate["barge_audible_source"] == "playback"
            assert gate["barge_votes"] == []
    finally:
        FLOOR.forget("reachy")
        await session.aclose()


@pytest.mark.asyncio
async def test_the_socket_writes_its_measured_zero_when_it_closes(clean_registries):
    """The `mic_ingest` row, from the real socket: `frames` counted, and the
    row written even though this socket carried no turn."""
    rows: list = []
    session = mic_socket(rows)
    await feed(session, 3)
    await session.aclose()
    ingest_rows = [r for r in rows if r.get("event") == "mic_ingest"]
    assert len(ingest_rows) == 1
    assert ingest_rows[0]["frames"] == 3
    assert ingest_rows[0]["bytes"] == 3 * len(PCM_100MS)
    assert ingest_rows[0]["seconds"] == pytest.approx(0.3)
    assert ingest_rows[0]["reason"] == "closed"


def test_the_crowd_gate_is_inert_in_production_today_and_says_so():
    """CLAUDE.md: a rule that cannot be exercised yet is recorded as untested.

    Nothing in `session.py` fills `faces` or `wake_name_heard` -- the room
    count is perception's `state.room_now` and the wake names are
    `turn/gates.py`'s -- so the crowd gate can only ever vote False on an input
    the gateway builds. **The day somebody fills either field, this test fails
    and names itself**, which is the point of asserting it rather than only
    writing it down.
    """
    import inspect

    from brain.gateway_voice.session import VoiceSession

    src = inspect.getsource(VoiceSession._barge_input)
    assert "faces=" not in src and "wake_name_heard=" not in src, (
        "a field is filled now: the crowd gate is no longer inert, so give it a "
        "live fixture-day case and delete this test")
    built = VoiceSession._barge_input
    assert built is not None
    # and the predicate itself is correct for the day it is fed
    assert G._gate_name(BargeInput(playback=PlaybackWindow(), faces=3,
                                   heard_text="and then we went home")).suppress
    assert not G._gate_name(BargeInput(playback=PlaybackWindow(), faces=3,
                                       heard_text="reachy stop",
                                       wake_name_heard=True)).suppress
    assert not G._gate_name(BargeInput(playback=PlaybackWindow(), faces=1,
                                       heard_text="and then we went home")).suppress


@pytest.mark.asyncio
async def test_the_onset_clears_the_previous_utterances_transcript(clean_registries):
    """A new speech run has no transcript yet, so the echo check must not be
    asked about the last one's. Without this, the words somebody said a minute
    ago would be tested against the reply the robot is speaking now."""
    rows: list = []
    session = mic_socket(rows)
    try:
        session._heard_text = "good to see you again"
        session._heard_final = True
        session.endpointer.vad.emit("speech_start")
        await feed(session)
        assert session._heard_text == ""
        assert session._heard_final is False
    finally:
        await session.aclose()


def test_the_row_carries_the_echo_outcome_even_when_it_did_not_suppress():
    """`echo_refuted_by_position` is a NON-suppressing outcome: the microphone
    heard words that are in the reply and the device says the listener has not
    heard them yet, so a person said them and the barge fires. A row built only
    from the suppressing votes could never carry it -- a vocabulary member that
    can never appear -- and it is the one reading that shows the
    playback-position check earning its keep."""
    verdict = decide_barge(echo_input(
        playback=window(text_played="Hi there.", samples_played=12_000),
        heard_text="how was your day"))
    assert verdict.fire is True
    row = verdict.as_row()
    assert row["barge_echo"] == G.REASON_ECHO_REFUTED
    assert G.REASON_ECHO_REFUTED not in row["barge_votes"], (
        "it did not suppress, so it is not a suppressing vote")
    # ... and the three other echo outcomes reach the field too
    assert decide_barge(echo_input()).as_row()["barge_echo"] == G.REASON_ECHO_POSITION
    quiet = decide_barge(BargeInput(playback=window(), heard_text="no wait stop",
                                    speech_run_s=1.0, gateway_sending=True))
    assert quiet.as_row()["barge_echo"] == G.REASON_ECHO_NO_MATCH


def test_every_reason_in_the_closed_vocabulary_can_actually_appear():
    """The `SUPPRESS_REASONS` argument from `body/gesture.py`, applied here: a
    member that no path can produce is a counter that can only read zero."""
    produced = set()
    for case in CASES:
        base = dict(playback=PlaybackWindow())
        base.update(case.kw)
        v = decide_barge(BargeInput(**base))
        produced.add(v.reason)
        produced.update(v.as_row()["barge_votes"])
        if v.as_row()["barge_echo"]:
            produced.add(v.as_row()["barge_echo"])
    produced.add(decide_barge(echo_input(
        playback=window(text_played="Hi there.", samples_played=12_000),
        heard_text="how was your day")).as_row()["barge_echo"])
    produced.add(decide_barge(echo_input(
        playback=window(position_source=SOURCE_BUFFER),
        heard_text="how was your day")).reason)
    # BRIEF 388: the word legs' fire, on a floor with a holder.
    produced.add(decide_barge(BargeInput(
        playback=PlaybackWindow(), heard_text="Excuse me.", heard_is_final=True,
        trigger=G.TRIGGER_COMMIT, floor_held=True)).reason)
    # BRIEF 389: a two-word final that is the robot's own last words.
    produced.add(decide_barge(BargeInput(
        playback=window(text_played="Okay, then."), heard_text="Okay.",
        heard_is_final=True, trigger=G.TRIGGER_COMMIT, floor_held=True)).reason)
    missing = set(BARGE_REASONS) - produced
    assert missing == set(), (
        f"these reasons are declared and no path produces them: {sorted(missing)}")


@pytest.mark.asyncio
async def test_the_deployed_topology_is_unchanged_by_this_part(clean_registries):
    """**THE SAFETY PROPERTY FOR THE RESTART THAT PUBLISHES THIS.**

    On the deployed robot the Pi opens ONE long-lived microphone socket and a
    SEPARATE socket per TTS reply (contract 2.3), so the microphone socket's
    own `_speaking` is never True -- which means the gateway's old trigger,
    `speech_start and self._speaking`, could never fire there and the barge has
    always been the Pi's. The old app also sends no `playback` frame at all
    (voice protocol v1's extraction: the Pi "reports no playback position").

    So on the deployed body the `audible` gate answers `silent` and the barge
    stays inert -- exactly as it is today. This part changes what the robot
    does only once the shell is sending `playback` frames. Asserted rather than
    reasoned about, because the diff is published by restarting the brain that
    is serving Ryan's robot.
    """
    rows: list = []
    session = mic_socket(rows)          # a microphone socket: speaks nothing
    try:
        assert PLAYBACK.window("reachy").seen is False, "a v1 body sends none"
        session.endpointer.vad.emit("speech_start")
        await feed(session, 30)         # three seconds of speech
        assert "barge_in" not in session.sends.kinds()
        assert session.barge_verdict.reason == G.REASON_NOT_AUDIBLE
        assert session.barge_verdict.audible.source == "silent"
    finally:
        await session.aclose()


def test_the_row_carries_the_bodys_own_position_source():
    """The degradation, readable rather than inferred. `unread` beside
    `echo_text_only` is the Pi's old text-only answer, on a row that says so."""
    trusted = decide_barge(echo_input()).as_row()
    assert trusted["barge_position_source"] == SOURCE_DEVICE
    degraded = decide_barge(echo_input(
        playback=window(position_source=SOURCE_BUFFER),
        heard_text="how was your day")).as_row()
    assert degraded["barge_position_source"] == SOURCE_BUFFER
    assert degraded["barge_echo"] == G.REASON_ECHO_TEXT_ONLY
    none_at_all = decide_barge(BargeInput(
        playback=PlaybackWindow(), heard_text="no wait stop", speech_run_s=1.0,
        gateway_sending=True)).as_row()
    assert none_at_all["barge_position_source"] == SOURCE_UNREAD


# ==========================================================================
# TASK 93 PART C: the barge's two missing stamps
# ==========================================================================
#
# WHAT WAS MISSING AND WHY IT MATTERED. Task 83 Part A asked for the barge's
# stamps in order -- onset, "the brain's barge decision", "the cancel frame
# sent", the Pi's clear, the device silent -- and results 83 section 8.2
# records that the middle two did not exist, so its spans D and E are n = 0
# and the span Ryan actually experiences when he interrupts has never been
# measured end to end.
#
# `speech_dropped.ts` IS NOT THE DECISION, and reading it as one is the trap
# these cases exist to close. That row is written by `floor.barge` ->
# `drop_speech`, which is reached AFTER `await self.send(protocol.barge_in())`
# returns; on one barge of 2026-09-24 the gap was **1,087 ms**, which is most
# of the span. The assertions below are on the STAMPS, never on `ts`.
#
# BRAIN CLOCK ONLY. Both are `store.utcnow()`, the spelling of `ledger.ts`
# itself, so the subtraction against the arrival of the Pi's `cancelled`
# `speaker_report` (`body.speaker`, whose `ts` COLUMN is this box's receive
# time) is two stamps on one clock. The Pi's own `frame_ts` is never one of
# the two.

ISO_Z = __import__("re").compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")

#: The ten keys `build_speech_cancelled_row` wrote before this part. The new
#: three are ADDITIONS, and this tuple is what says so.
CANCELLED_KEYS_BEFORE_93 = (
    "event", "session_id", "run_id", "socket_id", "reason", "driven",
    "was_speaking", "notified", "queue_depth", "unspoken_chars",
)

BARGE_STAMP_KEYS = ("barge_decided_ts", "barge_sent_ts", "barge_decide_to_sent_ms")


def cancelled_row(rows: list) -> dict:
    for row in rows:
        if row.get("event") == "speech_cancelled":
            return row
    raise AssertionError(f"no speech_cancelled row in {[r.get('event') for r in rows]}")


@pytest.mark.asyncio
async def test_a_barge_stamps_its_decision_and_its_cancel_frame(clean_registries):
    """[C.1] **THE SEQUENCE, AND BOTH STAMPS ON IT.** The onset arms, the run
    grows past rules 4's floor, the table fires, the frame goes out -- and the
    row the cancel writes carries when the decision was taken and when the
    frame reached the socket, both on this box's clock and in the spelling
    `ledger.ts` is in, so the join to the Pi's `cancelled` `speaker_report` is
    a subtraction and not a reconstruction.
    """
    rows: list = []
    session = mic_socket(rows)
    PLAYBACK.note("reachy", frame(state="position", text_played="Hi there."))
    try:
        session.endpointer.vad.emit("speech_start")
        await feed(session)
        assert session._barge_decided_ts is None, "armed, not fired: nothing stamped yet"

        await feed(session, 4)          # the run passes 0.4 s and the table fires
        assert "barge_in" in session.sends.kinds()

        row = cancelled_row(rows)
        assert row["reason"] == "barge_in"
        decided, sent = row["barge_decided_ts"], row["barge_sent_ts"]
        assert ISO_Z.match(decided), f"not `ledger.ts`'s spelling: {decided!r}"
        assert ISO_Z.match(sent), f"not `ledger.ts`'s spelling: {sent!r}"
        assert decided <= sent, "the decision cannot follow the frame it sent"
        # MEASURED, not differenced: `telemetry.speaker_report`'s trap 3
        # applied to the one span wholly inside this process.
        gap = row["barge_decide_to_sent_ms"]
        assert isinstance(gap, float) and gap >= 0.0
    finally:
        await session.aclose()


@pytest.mark.asyncio
async def test_an_uninterrupted_reply_carries_no_barge_stamps(clean_registries):
    """[C.1] Absent, not null. A reply nobody interrupted has no decision and
    sent no cancel frame, and a null would claim a gateway decision with no
    time on it -- which is a different and untrue thing. A row from before this
    part and a row from a reply nobody barged read the same way.
    """
    rows: list = []
    session = mic_socket(rows)
    try:
        session.endpointer.vad.emit("speech_start")
        await feed(session, 20)
        assert "barge_in" not in session.sends.kinds(), "no playback, no barge"
        assert session._barge_stamps() == {}
    finally:
        await session.aclose()

    row = cancelled_row(rows)
    for key in BARGE_STAMP_KEYS:
        assert key not in row, f"{key} on a reply nobody interrupted"


def test_the_pis_own_barge_carries_no_stamps_of_this_boxs():
    """[C.1] The deployed Pi delivers a barge as `chat.abort`; the decision was
    taken on the other box and no frame went out from here. The builder default
    is what keeps that row honest, and it is the same default every row written
    before this part was built with.
    """
    from brain.turn import rows as turn_rows
    from brain.turn import why as why_module

    dropped = why_module.build_dropped_speech_row(
        why="barge", role="speaking", run_id="rA", session_id="reachy")
    cancelled = turn_rows.build_speech_cancelled_row(
        session_id="reachy", run_id="rA", socket_id="s1", reason="barge_in",
        driven=True, was_speaking=True, notified=True)
    for row in (dropped, cancelled):
        for key in BARGE_STAMP_KEYS:
            assert key not in row


@pytest.mark.asyncio
async def test_the_barge_path_is_otherwise_the_path_it_always_was(clean_registries):
    """[C.1] The stamps are an addition and nothing else moved. The frames the
    barge sends, in order, and the ten keys the cancel row carried before this
    part -- the whole of it, so a key renamed or dropped fails here.
    """
    rows: list = []
    session = mic_socket(rows)
    PLAYBACK.note("reachy", frame(state="position", text_played="Hi there."))
    try:
        session.endpointer.vad.emit("speech_start")
        await feed(session, 5)
        assert session.sends.kinds().count("barge_in") == 1
        assert session._barge_armed_audio_s is None, "the arm is spent, as before"
        assert session.barge_verdict.fire is True

        row = cancelled_row(rows)
        assert set(row) == set(CANCELLED_KEYS_BEFORE_93) | set(BARGE_STAMP_KEYS)
        assert {k: row[k] for k in CANCELLED_KEYS_BEFORE_93} == {
            "event": "speech_cancelled",
            "session_id": "reachy",
            "run_id": None,
            "socket_id": session.socket_id,
            "reason": "barge_in",
            "driven": False,
            "was_speaking": False,
            "notified": False,
            "queue_depth": 0,
            "unspoken_chars": 0,
        }
    finally:
        await session.aclose()
    # And the stamps do not survive into the next reply: `_finish_turn` takes
    # them with `_tts_text` and the arm, for the reason those are taken.
    assert session._barge_decided_ts is None
    assert session._barge_sent_ts is None


class _Holder:
    """A driven socket holding the floor: the one a barge actually silences.

    On the deployed topology this and the deciding socket are DIFFERENT
    objects -- the microphone socket decides, the Pi's per-reply socket is
    speaking -- and only this one knows the `run_id` a reader joins on.
    """

    socket_id = "driven-1"

    def __init__(self) -> None:
        self.dropped: list[dict] = []

    def holds_floor(self) -> bool:
        return True

    async def take_floor(self) -> None:  # pragma: no cover - never promoted
        pass

    async def drop_speech(self, why_, *, role, barge_run_id=None, queue_depth=0,
                          gate=None) -> None:
        self.dropped.append({"why": why_, "role": role, "run_id": barge_run_id,
                             "gate": gate})


@pytest.mark.asyncio
async def test_the_stamps_reach_the_socket_that_was_speaking(clean_registries):
    """[C.1] **THE JOIN, ON THE TOPOLOGY THAT IS DEPLOYED.** The row a reader
    joins to the Pi's `cancelled` `speaker_report` is the one with the barged
    `run_id` on it, and that row is written by the socket that was SPEAKING --
    which decided nothing and has no stamps of its own. So the stamps ride the
    payload `Speaker.drop_speech`'s own docstring already carries for exactly
    this reason ("the socket that decided and the socket that is silenced are
    different sockets on the deployed topology").

    Without this the stamps land only on the deciding socket's own
    `speech_cancelled` row, whose `run_id` is None, and the span stays
    uncomputable -- which is the state results 83 section 8.2 records.
    """
    rows: list = []
    session = mic_socket(rows)
    holder = _Holder()
    FLOOR.admit("reachy", holder)
    PLAYBACK.note("reachy", frame(state="position", text_played="Hi there."))
    try:
        session.endpointer.vad.emit("speech_start")
        await feed(session, 5)
        assert "barge_in" in session.sends.kinds()
        assert len(holder.dropped) == 1
        gate = holder.dropped[0]["gate"]
        assert gate["barge_fired"] is True, "the gate row still travels, unchanged"
        for key in BARGE_STAMP_KEYS:
            assert key in gate, f"{key} did not reach the socket that was speaking"
        assert ISO_Z.match(gate["barge_decided_ts"])
        assert gate["barge_decided_ts"] <= gate["barge_sent_ts"]
    finally:
        await session.aclose()
