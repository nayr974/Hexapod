"""Task 20 Part A: what happened to a reply's audio, on the turn that carries it.

The fixture day is task 18's audit shape (`docs/results/18-mind-slice-2.md`
F.8.3): four sessions, 501 replies, 190 of them heard, the same dozen fragments
looping. That day's first digest read it as Ryan repeating himself and confusing
identities. It was the robot being cut off. These tests are the check that a
digest written today could not make the same mistake.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import re
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from brain.gateway import TextDelta
from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig
from brain.gateway_voice.driven import RunObserver
from brain.gateway_voice.session import VoiceSession
from brain.mind_loop.speech_outcome import SpeechOutcomeRecorder, classify
from brain.store import Store
from brain.turn import ManualClock, RunEngine, SpeechProgress, Turn
from mind.common import read_state

from mind import becoming, episodic

TZ = "America/Vancouver"

#: The dozen fragments task 18 saw looping.
FRAGMENTS = [
    "Sorry, could you say that again?",
    "I did not quite catch that.",
    "Let me think about that for a moment.",
    "That is interesting.",
    "I am not sure I follow.",
    "Could you rephrase that?",
    "Give me a second.",
    "Hmm.",
    "I hear you.",
    "Tell me more about that.",
    "Right.",
    "I understand.",
]


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def day_of(store) -> date:
    """The local date the store's own clock is writing into.

    `turns.ts` is written by the store, not the caller ("turns.ts is written by
    the store, not the caller" -- `Store._payload`), so a fixture cannot pin
    rows to 2026-09-06. The shape of the day is what these tests are about, not
    its date: the rows land on today and the corpus is asked for today.
    """
    rows = store.query("turns", order="id desc", limit=1)
    assert rows, "build the day before asking which day it is"
    ts = _dt.datetime.fromisoformat(str(rows[0]["ts"]).replace("Z", "+00:00"))
    return ts.astimezone(ZoneInfo(TZ)).date()


def note_day_of(store) -> date:
    """The ROBOT'S day the store's own clock is writing into (BRIEF 420).

    The note (`becoming.nightly_daily_digest`) selects by
    `daynotes.note_day_bounds`, 04:00 to 04:00 local, and the nightly hands it
    `nightly.target_date_for(window start)`. So a reply written at 00:45 is in
    the PREVIOUS calendar date's note, and asking the digest for `day_of` (the
    calendar date) between 00:00 and 04:00 local asked for a day that had not
    started: the speech row came back `[]` (414's FULL receipt, 07:18-09:10Z
    2026-11-10, in all three of test, test-orders and test-clock). The day is
    derived from the row, by the rule production uses on it.
    """
    from mind import nightly

    rows = store.query("turns", order="id desc", limit=1)
    assert rows, "build the day before asking which day it is"
    ts = _dt.datetime.fromisoformat(str(rows[0]["ts"]).replace("Z", "+00:00"))
    return nightly.target_date_for(ts.astimezone(ZoneInfo(TZ)))


def _store_clock_at(monkeypatch, at: _dt.datetime) -> None:
    """Every `ts` the store writes reads `at` (`brain.store.store.utcnow`)."""
    from brain.store import store as store_mod

    stamp = (at.astimezone(_dt.UTC).isoformat(timespec="milliseconds")
             .replace("+00:00", "Z"))
    monkeypatch.setattr(store_mod, "utcnow", lambda: stamp)


def build_day(store, *, all_spoken: bool = False) -> dict[str, int]:
    """501 assistant replies over four sessions.

    150 spoken, 40 cut, 311 cancelled -- so 190 were heard at all, which is what
    task 18 counted as reaching the speaker. With `all_spoken` every one is
    `spoken`, which is the control: a good day must render no marks.
    """
    made = {"spoken": 0, "cut": 0, "cancelled": 0}
    for i in range(501):
        #: BRIEF 853: the first of the four is the live session, the one the
        #: corpus reads as the day's conversation (the others are read by
        #: what they kept, not as transcripts).
        session = ("reachy", "s1", "s2", "s3")[i % 4]
        if all_spoken:
            outcome = "spoken"
        elif i < 150:
            outcome = "spoken"
        elif i < 190:
            outcome = "cut"
        else:
            outcome = "cancelled"
        made[outcome] += 1
        turn_id = store.append(
            "turns",
            {
                "session_id": session,
                "turn_seq": i,
                "role": "assistant",
                "text": FRAGMENTS[i % len(FRAGMENTS)],
                "source": "voice",
                "run_id": f"run-{i}",
            },
            writer="brain.turn",
        )
        store.set_speech_outcome(
            turn_id,
            outcome=outcome,
            spoken_ms={"spoken": 4200, "cut": 900, "cancelled": None}[outcome],
            writer="test",
        )
    return made


# ------------------------------------------------------------ the classifier


@pytest.mark.parametrize(
    ("why", "started", "spoken", "emitted", "expected"),
    [
        ("audio.end", True, 100, 100, "spoken"),
        ("audio.cancelled", True, 40, 100, "cut"),
        ("audio.cancelled", True, 0, 100, "cancelled"),
        ("observer closed", True, 5, 100, "cut"),
        ("observer closed", True, 0, 100, "cancelled"),
        ("barge-in", True, 12, 100, "cut"),
        ("audio.end", False, 0, 0, "silent"),
    ],
)
def test_classify_covers_the_four_outcomes(why, started, spoken, emitted, expected):
    """[A.1] the four outcomes migration 0009 declares."""
    assert classify(why, audio_started=started, spoken_chars=spoken,
                    emitted_chars=emitted) == expected


def test_cut_needs_something_actually_heard():
    """`cut` is "some of it was heard", not "audio.start fired".

    A reply whose `audio.start` went out and whose first PCM frame did not was
    heard by nobody, and marking it `cut off: 0.0s heard` would put a lie in
    the corpus where `cancelled` belongs.
    """
    assert classify("audio.cancelled", audio_started=True, spoken_chars=0,
                    emitted_chars=500) == "cancelled"


# ----------------------------------------------------------------- the store


def test_the_store_sets_the_outcome_and_keeps_the_writer(store):
    """[A.1] "the one method that sets them"."""
    turn_id = store.append(
        "turns", {"session_id": "s", "role": "assistant", "text": "hi", "run_id": "r"},
        writer="brain.turn",
    )
    assert store.set_speech_outcome(turn_id, outcome="cut", spoken_ms=1200, chunks=3,
                                    writer="gateway")
    row = store.query("turns", where={"id": turn_id})[0]
    assert (row["speech_outcome"], row["spoken_ms"], row["chunks"]) == ("cut", 1200, 3)
    # The turn's author is whoever produced the turn; this call annotates it.
    assert row["writer"] == "brain.turn"


def test_an_unknown_outcome_is_refused_before_it_reaches_the_check(store):
    turn_id = store.append("turns", {"session_id": "s", "role": "assistant", "text": "hi"},
                           writer="brain.turn")
    with pytest.raises(ValueError, match="unknown speech outcome"):
        store.set_speech_outcome(turn_id, outcome="mumbled", writer="gateway")


def test_a_turn_that_was_never_persisted_is_not_an_error(store):
    """A gate can drop a reply before its turn is written. There is no row to
    mark, and that is a normal day, not a failure."""
    assert store.set_speech_outcome(999_999, outcome="spoken", writer="gateway") is False


# ---------------------------------------------------------------- the corpus


def test_the_fixture_day_renders_its_marks(store):
    """[A.4] "a fixture day ... renders a corpus whose marks are visible"."""
    made = build_day(store)
    assert made == {"spoken": 150, "cut": 40, "cancelled": 311}

    #: The ROBOT'S day of the rows (`note_day_of`), not the calendar date:
    #: `gather_corpus` selects by `daynotes.note_day_bounds` (BRIEF 422).
    sections = becoming.gather_corpus(store, note_day_of(store), tz=TZ)
    today = sections["log"]["today"]

    assert "[not spoken: cancelled before any audio]" in today
    assert "[cut off: only 0.9s of this was heard]" in today
    # A spoken reply carries no annotation at all (BRIEF 952: past the row
    # token it is cited by, `[t123]`, which leads every line).
    spoken_line = [ln for ln in today.splitlines() if "[" not in untokened(ln)]
    assert spoken_line, "the spoken replies should render unmarked"


def test_a_day_where_everything_was_heard_renders_no_marks(store):
    """[A.4] "A second fixture with every reply spoken renders no marks"."""
    build_day(store, all_spoken=True)
    today = becoming.gather_corpus(store, note_day_of(store), tz=TZ)["log"]["today"]
    assert today
    assert "[not spoken" not in today
    assert "[cut off" not in today


def test_a_turn_that_never_reached_the_gateway_is_unmarked(store):
    """NULL is "no gateway", not "no sound". A web turn must not read as
    a reply nobody heard."""
    store.append("turns", {"session_id": "reachy", "role": "assistant",
                           "text": "a web reply", "source": "web"}, writer="brain.turn")
    today = becoming.gather_corpus(store, note_day_of(store), tz=TZ)["log"]["today"]
    assert "a web reply" in today
    assert "[" not in untokened(today)


def untokened(text: str) -> str:
    """BRIEF 952: the corpus with each line's leading row token (`[t123] `) off."""
    return re.sub(r"^\[t\d+\] ", "", text, flags=re.MULTILINE)


@pytest.mark.parametrize("hour, minute", [(0, 45), (3, 59), (4, 0), (14, 0)])
def test_the_corpus_renders_the_marks_at_any_hour_of_the_robots_day(
        store, monkeypatch, hour, minute):
    """The corpus's own fuse, pinned off the wall clock. `gather_corpus`
    selects by the robot's day (04:00 to 04:00 local, BRIEF 422), and the three
    arms above asked it for the CALENDAR date (`day_of`), so between 00:00 and
    04:00 local they asked for a day that had not started and `today` came
    back empty. The store's clock is frozen at `hour:minute` local TODAY
    (derived from the clock, never a literal); 00:45 and 03:59 are the hours
    the calendar day missed, 04:00 and 14:00 the control."""
    local = ZoneInfo(TZ)
    today = _dt.datetime.now(local).date()
    at = _dt.datetime.combine(today, _dt.time(hour, minute), tzinfo=local)
    _store_clock_at(monkeypatch, at)
    build_day(store)
    corpus = becoming.gather_corpus(store, note_day_of(store), tz=TZ)["log"]["today"]
    assert "[not spoken: cancelled before any audio]" in corpus
    assert "[cut off: only 0.9s of this was heard]" in corpus


# ----------------------------------------------------- the counts and beats


def test_the_daily_digest_counts_spoken_against_attempted(store):
    """[A.3] "replies spoken against replies attempted, per session, is a line
    in `daily_digest`" -- per PERSON since BRIEF 411 (2): the four sessions'
    replies answer no identified speaker, so they are one `someone:` line."""
    build_day(store)
    rows = becoming.nightly_daily_digest(store, None, note_day_of(store), tz=TZ)
    assert rows["ok"]
    payload = read_state(store, becoming.DAILY_DIGEST_STATE)
    lines = payload["rows"]["speech"]
    assert len(lines) == 1 and lines[0].startswith("someone: "), lines
    total_spoken = sum(int(ln.split()[1]) for ln in lines)
    total_attempted = sum(int(ln.split()[3]) for ln in lines)
    assert (total_spoken, total_attempted) == (190, 501)
    assert "cancelled before any audio" in lines[0]


@pytest.mark.parametrize("hour, minute", [(0, 45), (3, 59), (4, 0), (14, 0)])
def test_the_digest_finds_the_replies_at_any_hour_of_the_robots_day(
        store, monkeypatch, hour, minute):
    """The fuse above, pinned off the wall clock: the store's clock is frozen at
    `hour:minute` local TODAY (derived from the clock, never a literal), and the
    note for the robot's day of those rows counts them. 00:45 and 03:59 are the
    hours the calendar day missed; 04:00 and 14:00 are the control. And the
    production rule it rests on: before 04:00 the rows are NOT in the calendar
    date's note, they are the day before's (BRIEF 420, `nightly.target_date_for`).
    """
    local = ZoneInfo(TZ)
    today = _dt.datetime.now(local).date()
    at = _dt.datetime.combine(today, _dt.time(hour, minute), tzinfo=local)
    _store_clock_at(monkeypatch, at)
    build_day(store)
    assert day_of(store) == today

    becoming.nightly_daily_digest(store, None, note_day_of(store), tz=TZ)
    lines = read_state(store, becoming.DAILY_DIGEST_STATE)["rows"]["speech"]
    assert len(lines) == 1 and lines[0].startswith("someone: 190 of 501 "), lines

    if hour < 4:
        assert note_day_of(store) == today - _dt.timedelta(days=1)
        becoming.nightly_daily_digest(store, None, today, tz=TZ)
        calendar = read_state(store, becoming.DAILY_DIGEST_STATE)["rows"]["speech"]
        assert calendar == [], "a reply before 04:00 is the previous day's note"
    else:
        assert note_day_of(store) == today


def test_silent_replies_are_not_counted_as_attempts(store):
    """A tag-only reply never tried to speak; counting it would make a quiet
    day look like a failed one."""
    for outcome in ("spoken", "silent", "silent"):
        turn_id = store.append("turns", {"session_id": "s0", "role": "assistant",
                                         "text": "x", "source": "voice"}, writer="brain.turn")
        store.set_speech_outcome(turn_id, outcome=outcome, writer="test")
    counts = becoming.speech_counts(store.query("turns"))
    assert counts["s0"] == {"attempted": 1, "spoken": 1, "cut": 0, "cancelled": 0}


def test_the_episode_carries_a_beat_when_most_of_it_was_unheard(store):
    """[A.3] episodic's beats read the same field."""
    build_day(store)
    counts = becoming.speech_counts(store.query("turns", limit=4000))
    beat = episodic.speech_beat(counts)
    assert "190 of 501 replies reached the speaker" in beat
    assert "4 sessions" in beat


def test_a_good_day_earns_no_speech_beat(store):
    build_day(store, all_spoken=True)
    counts = becoming.speech_counts(store.query("turns", limit=4000))
    assert episodic.speech_beat(counts) == ""


# ------------------------------------------------------------- the recorder


class _Progress:
    def __init__(self, spoken: int, emitted: int) -> None:
        self.spoken_chars = spoken
        self.emitted_chars = emitted


class _Observer:
    def __init__(self, run_id: str, spoken: int, emitted: int) -> None:
        self.run_id = run_id
        self.progress = _Progress(spoken, emitted)


def test_the_recorder_writes_the_outcome_of_the_run_it_saw(store):
    """`spoken_ms` is passed in, not clocked here (ruling 4, 2026-09-07).

    The recorder used to time `audio.start`..`audio.end` with `time.monotonic`,
    which is the brain's send window and not audio -- live it ran 14-19 s short
    of the reply on three of four rows (task 21 B.1). The caller counts the PCM
    it sent and passes the milliseconds.
    """
    turn_id = store.append("turns", {"session_id": "s", "role": "assistant",
                                     "text": "hello", "run_id": "r7"}, writer="brain.turn")
    recorder = SpeechOutcomeRecorder(store, writer="test")
    observer = _Observer("r7", spoken=30, emitted=120)
    recorder.note_audio(observer, True, "audio.start")
    recorder.note_audio(observer, False, "audio.cancelled", spoken_ms=3_000)
    row = store.query("turns", where={"id": turn_id})[0]
    assert row["speech_outcome"] == "cut"
    assert row["spoken_ms"] == 3_000


def test_the_recorder_never_raises_into_the_gateway(store):
    """A reply is not worth breaking to record what became of it."""
    class Exploding:
        run_id = "r1"
        @property
        def progress(self):
            raise RuntimeError("boom")

    recorder = SpeechOutcomeRecorder(store, writer="test")
    recorder.note_audio(Exploding(), True, "audio.start")
    recorder.note_audio(Exploding(), False, "audio.end")  # must not raise


def test_with_no_store_bound_every_call_is_a_no_op():
    recorder = SpeechOutcomeRecorder(None)
    recorder.note_audio(_Observer("r", 1, 1), True, "audio.start")
    recorder.note_audio(_Observer("r", 1, 1), False, "audio.end")


# ------------------------------------------- the three call sites, wired now


def test_a_run_that_ended_with_no_audio_is_silent_not_null(store):
    """[A.1] `silent` is "reached the gateway and made no sound"; NULL is
    "never reached the gateway". A tag-only reply must be the first, and only
    `note_run_end` can say so -- `note_audio` is never called for it."""
    turn_id = store.append("turns", {"session_id": "s", "role": "assistant",
                                     "text": "*waves*", "run_id": "rq"}, writer="brain.turn")
    recorder = SpeechOutcomeRecorder(store, writer="test")
    recorder.note_run_end(_Observer("rq", spoken=0, emitted=0), "final")
    assert store.query("turns", where={"id": turn_id})[0]["speech_outcome"] == "silent"


def test_a_broken_terminal_with_no_audio_is_cancelled_not_silent(store):
    """`driven.py`'s terminal branch covers four cases at once. A reply the
    engine abandoned before any PCM was cut short, not quiet."""
    recorder = SpeechOutcomeRecorder(store, writer="test")
    for state, expected in (("aborted", "cancelled"), ("error", "cancelled"),
                            ("final", "silent"), ("silent", "silent")):
        turn_id = store.append("turns", {"session_id": "s", "role": "assistant",
                                         "text": "x", "run_id": f"r-{state}"},
                               writer="brain.turn")
        recorder.note_run_end(_Observer(f"r-{state}", spoken=0, emitted=0), state)
        got = store.query("turns", where={"id": turn_id})[0]["speech_outcome"]
        assert got == expected, f"terminal {state} -> {got}, expected {expected}"


def test_a_terminal_after_audio_opened_does_not_write_twice(store):
    """`run_state: final` lands seconds before the last PCM frame. The terminal
    call must not claim a run whose audio is still `note_audio`'s."""
    turn_id = store.append("turns", {"session_id": "s", "role": "assistant",
                                     "text": "hello", "run_id": "rr"}, writer="brain.turn")
    recorder = SpeechOutcomeRecorder(store, writer="test")
    observer = _Observer("rr", spoken=90, emitted=90)
    recorder.note_audio(observer, True, "audio.start")
    recorder.note_run_end(observer, "final")           # must be a no-op
    assert store.query("turns", where={"id": turn_id})[0]["speech_outcome"] is None
    recorder.note_audio(observer, False, "audio.end")  # this is the write
    assert store.query("turns", where={"id": turn_id})[0]["speech_outcome"] == "spoken"


def test_chunks_are_counted_per_clause_and_land_on_the_turn(store):
    """[A.1] `chunks`. The gateway counts characters everywhere else, so the
    clause count has to be taken where the clause boundary is visible."""
    turn_id = store.append("turns", {"session_id": "s", "role": "assistant",
                                     "text": "one. two. three.", "run_id": "rc"},
                           writer="brain.turn")
    recorder = SpeechOutcomeRecorder(store, writer="test")
    observer = _Observer("rc", spoken=16, emitted=16)
    recorder.note_audio(observer, True, "audio.start")
    for _ in range(3):
        recorder.note_chunk(observer)
    recorder.note_audio(observer, False, "audio.end")
    row = store.query("turns", where={"id": turn_id})[0]
    assert (row["speech_outcome"], row["chunks"]) == ("spoken", 3)


def test_the_three_call_sites_are_present_in_the_files_that_own_them():
    """The wiring itself, asserted, because a feature that writes nothing is
    not verifiable and the failure mode is silence rather than an error.

    Task 20 Part A recorded these three as owed; the planning session then
    asked for them as additive lines. If one is ever dropped in a merge, the
    column goes quietly empty, so the presence of each is a test.
    """
    root = Path(__file__).resolve().parents[2] / "brain" / "src" / "brain"
    app = (root / "app.py").read_text()
    assert "RECORDER.bind(self.store)" in app, "app.py must bind the store at start-up"

    driven = (root / "gateway_voice" / "driven.py").read_text()
    assert "RECORDER.note_audio(" in driven
    # Ruling 1 (2026-09-07): each call names the run its audio belongs to.
    assert "RECORDER.note_run_end(self, self.done, run_id=str(run_id))" in driven
    # Task 81's, keyed the same way and for the same ruling.
    assert "RECORDER.note_terminal(self, self.done, run_id=str(run_id))" in driven

    session = (root / "gateway_voice" / "session.py").read_text()
    assert "RECORDER.note_chunk(self._observer, run_id=self._speech_run_id())" in session

    # Ruling 3: the persist is the fourth call site, and the one that keeps a
    # mark that arrived before the row from being dropped.
    engine = (root / "turn" / "engine.py").read_text()
    assert "RECORDER.apply_pending(run.run_id, turn_id, store=self.store)" in engine


# --------------------------------------------------------------------------
# the four rulings of 2026-09-07 (task 21 Part B: 8 of 12 live rows wrong)
# --------------------------------------------------------------------------
#
# The live pass spoke twelve replies, every one of them to its `audio.end`, and
# the column was right on four. The planning session's rulings, and the shape
# each test reproduces:
#
# 1. "Key every mark on the run id the audio belongs to, never the observer's
#    current run; a reply still draining after the next ack writes onto its own
#    turn." Live: three replies ended their audio after the next run was acked
#    and those three are exactly the three NULL rows, and their clauses were
#    credited to the next reply (`r04e274e95845`'s 25 for 21 clauses).
# 2. "Session.aclose must not re-mark a reply whose audio already ended."
#    Live: the Pi closes its per-reply socket when the reply drains, `aclose`
#    cancels unconditionally, and five finished replies came back `cut` with
#    NULL `spoken_ms`.
# 3. "A mark that arrives before the turn row exists is held and applied when
#    the row is persisted, never dropped." Live: two barge-ins 3 s and 6 s
#    before their rows, both lost (B.2 rows 2 and 3).
# 4. "spoken_ms is audio, not wall clock: the PCM seconds sent to the Pi before
#    audio.end or the cancel, at the sample rate."


class _Sends:
    """`send_json` / `send_bytes` for a `VoiceSession` built without a socket."""

    def __init__(self) -> None:
        self.frames: list[dict] = []
        self.binary: list[bytes] = []

    async def json(self, frame) -> None:
        self.frames.append(frame)

    async def bytes(self, data: bytes) -> None:
        self.binary.append(data)


def bind_recorder(monkeypatch, store) -> SpeechOutcomeRecorder:
    """A fresh recorder in the two modules that call it, and in the engine.

    `driven.py` and `session.py` bind the name at import; `turn/engine.py`
    imports it inside `_persist_assistant_turn`, so patching the module
    attribute reaches that one.
    """
    recorder = SpeechOutcomeRecorder(store, writer="test")
    monkeypatch.setattr("brain.mind_loop.speech_outcome.RECORDER", recorder)
    monkeypatch.setattr("brain.gateway_voice.driven.RECORDER", recorder)
    monkeypatch.setattr("brain.gateway_voice.session.RECORDER", recorder)
    return recorder


def driven_socket(observer, *, tts=None):
    """A `VoiceSession` on the driven path, with no socket under it.

    The route builds this from a `{"type":"tts","driven":true}` frame; here the
    observer is handed in and `attach_driven` does the rest, so the run binding
    under test is the real one.
    """
    sends = _Sends()
    session = VoiceSession(
        send_json=sends.json,
        send_bytes=sends.bytes,
        config=VoiceConfig(),
        stt_engine=StubSttEngine(),
        tts_engine=tts if tts is not None else StubTtsEngine(),
        observers=None,
        drive=False,
    )
    session._observer = observer
    session.sends = sends  # type: ignore[attr-defined]
    return session


async def drain(session, timeout_s: float = 40.0) -> None:
    """Wait for the TTS queue, as a socket's own worker does.

    **THE BUDGET IS 40 s BECAUSE THE PIPELINE IS SERIAL, AND IT ALWAYS WAS
    LIVE.** It was 10 s until task 84, and 10 s was enough only because
    `driven_socket` builds a bare `VoiceConfig()`, whose `clause_lookahead`
    defaulted to 1 -- so every test in this file ran task 71's producer and
    sender, which overlap clause N+1's synthesis with clause N's sending and
    halve the wall clock against an instant sink. That overlap is precisely
    the offline illusion results 71 Part C found and results 78 Part C
    explained (one graph set per process; a second synthesis cannot overlap
    the first), and `BRAIN_CLAUSE_LOOKAHEAD` had been 0 in service since
    2026-09-23 08:18:56Z, so this file's timings had never described the live
    robot. Task 84 removed the branch and the tests here now drive the
    pipeline that was actually running.

    The number: `StubTtsEngine(delay_s=0.05)` sleeps 0.05 s per 20 ms frame,
    so it produces at 2.5x slower than realtime and a reply of N characters
    costs N x 0.15 s to synthesise -- about 13 s for the three-clause replies
    below. 40 s is three times that, because a timeout is a wedge detector
    and not a stopwatch. (Task 83 Part B's send-ahead pacer never engages
    here: it waits only when the audio already sent has more than 2.0 s left
    to play, and an engine slower than realtime never gets that far ahead.)
    """
    for _ in range(int(timeout_s * 1000)):
        if not session._speech_pending():
            return
        await asyncio.sleep(0.001)
    raise AssertionError("the TTS queue never drained")


def audio_ms(session, rate: int = 24000) -> int:
    """The PCM the session sent, as milliseconds at 24 kHz 16-bit mono."""
    return int(session._pcm_bytes * 1000 // (rate * 2))


@pytest.mark.asyncio
async def test_a_reply_draining_past_the_next_ack_marks_its_own_turn(store, monkeypatch):
    """[ruling 1] The three NULL rows of B.1, and their stolen clause counts.

    Reply A is still in the socket's queue when run B is acked on the observer.
    Every clause of A, and A's outcome, belong to A's turn; B's row is not
    touched by a reply it did not speak.
    """
    bind_recorder(monkeypatch, store)
    turn_a = store.append("turns", {"session_id": "reachy", "role": "assistant",
                                    "text": "a", "run_id": "rA"}, writer="brain.turn")
    turn_b = store.append("turns", {"session_id": "reachy", "role": "assistant",
                                    "text": "b", "run_id": "rB"}, writer="brain.turn")

    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    session = driven_socket(observer, tts=StubTtsEngine(delay_s=0.01))
    await observer.on_frame({"type": "user_message_ack", "run_id": "rA"})
    await session.attach_driven()
    await observer.on_frame({
        "type": "assistant_delta", "run_id": "rA",
        "text": "The light moves across the sill. It only ever goes one way. "
                "I notice it once it has gone.",
    })
    assert session._turn_run_id == "rA", "the socket took its run from the first text"

    # The next turn is acked while reply A is still going out: the shape of
    # `driven.py:_begin`'s own comment, and of the three NULL rows.
    await observer.on_frame({"type": "user_message_ack", "run_id": "rB"})
    assert observer.run_id == "rB"
    assert session._current is not None or not session._queue.empty(), (
        "reply A must still be draining, or this test is not the live shape"
    )

    await drain(session)
    sent_ms = audio_ms(session)
    session._run_done = True
    await session._maybe_finish_turn("audio_end")

    row_a = store.query("turns", where={"id": turn_a})[0]
    row_b = store.query("turns", where={"id": turn_b})[0]
    assert row_a["speech_outcome"] == "spoken"
    assert row_a["chunks"] == 3, "all three clauses are A's, whatever the ack did"
    assert row_a["spoken_ms"] == sent_ms and sent_ms > 0
    assert (row_b["speech_outcome"], row_b["chunks"], row_b["spoken_ms"]) == (None, None, None)


@pytest.mark.asyncio
async def test_a_draining_socket_marks_its_reply_after_another_claims_the_speaker(
    store, monkeypatch
):
    """[B.7] The two NULL rows of B.6, and the live shape the test above missed.

    The test above uses ONE socket, so the draining reply never stops being the
    session's speaker. Live the Pi opens one socket per reply
    (`session.py:attach_driven` -> `observer.claim`, "last speaker wins"), so
    reply A's socket is no longer the speaker by the time its own `audio.end`
    fires -- and `Session._note_audio`'s speaker gate returned before the
    recorder was ever told, which is why turns 2940 and 2956 of B.6 were NULL
    beside a `tts_trace` row that said `reason: audio_end`.

    A's mark is keyed on A's run, so who the session speaks through now has no
    say in whether it is written. What the gate still protects -- the session's
    single-valued 6.1 hold and `audio_open` -- stays with socket B.
    """
    bind_recorder(monkeypatch, store)
    turn_a = store.append("turns", {"session_id": "reachy", "role": "assistant",
                                    "text": "a", "run_id": "rA"}, writer="brain.turn")
    turn_b = store.append("turns", {"session_id": "reachy", "role": "assistant",
                                    "text": "b", "run_id": "rB"}, writer="brain.turn")

    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    socket_a = driven_socket(observer, tts=StubTtsEngine(delay_s=0.01))
    await observer.on_frame({"type": "user_message_ack", "run_id": "rA"})
    await socket_a.attach_driven()
    assert observer.speaker is socket_a
    await observer.on_frame({
        "type": "assistant_delta", "run_id": "rA",
        "text": "The light moves across the sill. It only ever goes one way. "
                "I notice it once it has gone.",
    })
    assert socket_a._turn_run_id == "rA"
    # A's audio is OPEN before anything else claims the speaker: `audio_open`
    # is the session's single-valued flag and the assertions below are about A
    # not clearing it, so it has to be A that set it. (Before task 30 Part C
    # this was implicit -- B's attach both claimed the speaker and started B's
    # own audio, so the flag was set either way.)
    for _ in range(10000):
        if socket_a._utterance_open:
            break
        await asyncio.sleep(0.001)
    assert socket_a._utterance_open, "reply A never started its audio"

    # Run B is acked and the Pi opens B's socket, both while A is still going
    # out. This is the second socket the B.5 test did not have.
    await observer.on_frame({"type": "user_message_ack", "run_id": "rB"})
    assert socket_a._current is not None or not socket_a._queue.empty(), (
        "reply A must still be draining, or this test is not the live shape"
    )
    socket_b = driven_socket(observer, tts=StubTtsEngine(delay_s=0.01))
    await socket_b.attach_driven()
    # **Task 30 Part C changed what the attach itself does**: B is QUEUED while
    # A is speaking and claims neither the speaker nor a TTS connection, which
    # is the whole of `tests/rules/test_one_voice_at_a_time.py`. The property
    # this test is about -- a draining socket marks its own reply after
    # something else became the speaker -- is unchanged and still reachable:
    # the mixed topology (a `drive=1&speak=1` socket speaking, a driven socket
    # attaching) hands the speaker over exactly like this, and the floor does
    # not govern `drive=1` sockets. So the handover is made here directly,
    # which is what `attach_driven` used to do implicitly.
    assert socket_b._queued is True, "Part C: B waits for A's last audio"
    observer.claim(socket_b)
    assert observer.speaker is socket_b
    await observer.on_frame({
        "type": "assistant_delta", "run_id": "rB",
        "text": "The kettle is loud enough to hear from the hall. It stops on its own.",
    })

    await drain(socket_a)
    sent_ms = audio_ms(socket_a)
    socket_a._run_done = True
    await socket_a._maybe_finish_turn("audio_end")

    row_a = store.query("turns", where={"id": turn_a})[0]
    row_b = store.query("turns", where={"id": turn_b})[0]
    assert row_a["speech_outcome"] == "spoken", (
        "A's audio.end reaches the recorder even though B holds the speaker"
    )
    # `note_chunk` was never speaker-gated; B.6 counted these three and then
    # threw them away with the write that never happened.
    assert row_a["chunks"] == 3
    assert row_a["spoken_ms"] == sent_ms and sent_ms > 0
    assert (row_b["speech_outcome"], row_b["chunks"], row_b["spoken_ms"]) == (None, None, None)
    # What the gate is still for: A's end did not close the session's 6.1 hold
    # or clear `audio_open`, both of which B's audio still owns.
    assert observer.audio_open is True and observer.speaking is True

    # And B, when its own audio ends, marks its own turn with its own numbers.
    # A's `audio.end` gave it the floor (Part C), so this is where it speaks.
    assert socket_b._queued is False, "A's last audio is when B starts"
    for _ in range(10000):
        if socket_b._utterance_open:
            break
        await asyncio.sleep(0.001)
    assert socket_b._utterance_open, "reply B never started its audio"
    await drain(socket_b)
    sent_ms_b = audio_ms(socket_b)  # `_finish_turn` zeroes the byte count
    socket_b._run_done = True
    await socket_b._maybe_finish_turn("audio_end")
    row_b = store.query("turns", where={"id": turn_b})[0]
    assert row_b["speech_outcome"] == "spoken"
    assert row_b["spoken_ms"] == sent_ms_b > 0
    assert observer.audio_open is False, "B's end is the one that closes the flag"
    await socket_a.aclose()
    await socket_b.aclose()


@pytest.mark.asyncio
async def test_closing_the_socket_after_audio_end_does_not_re_mark_the_reply(store, monkeypatch):
    """[ruling 2] The five `cut` rows of B.1, with NULL `spoken_ms` and `chunks`.

    The Pi opens one socket per reply and closes it when the reply drains;
    `aclose` calls `_cancel_tts(notify=False)` with reason `tts_cancel` on a
    reply that already ended cleanly. A mark is written once per run.
    """
    bind_recorder(monkeypatch, store)
    turn_id = store.append("turns", {"session_id": "reachy", "role": "assistant",
                                     "text": "a", "run_id": "rC"}, writer="brain.turn")
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    session = driven_socket(observer)
    await observer.on_frame({"type": "user_message_ack", "run_id": "rC"})
    await session.attach_driven()
    await observer.on_frame({"type": "assistant_delta", "run_id": "rC",
                             "text": "It is quiet this morning."})
    await drain(session)
    sent_ms = audio_ms(session)
    session._run_done = True
    await session._maybe_finish_turn("audio_end")
    before = store.query("turns", where={"id": turn_id})[0]
    assert (before["speech_outcome"], before["spoken_ms"]) == ("spoken", sent_ms)

    await session.aclose()

    after = store.query("turns", where={"id": turn_id})[0]
    assert after["speech_outcome"] == "spoken", "a socket close is not a second outcome"
    assert (after["spoken_ms"], after["chunks"]) == (before["spoken_ms"], before["chunks"])


def test_a_later_cancel_on_a_finished_run_is_a_no_op(store):
    """[ruling 2] The same rule at the recorder, where it is enforced.

    `aclose` is not the only caller that can arrive late; the rule is "one mark
    per run", not "one special case for one method".
    """
    turn_id = store.append("turns", {"session_id": "s", "role": "assistant",
                                     "text": "x", "run_id": "rD"}, writer="brain.turn")
    recorder = SpeechOutcomeRecorder(store, writer="test")
    observer = _Observer("rD", spoken=200, emitted=200)
    recorder.note_audio(observer, True, "audio.start")
    recorder.note_audio(observer, False, "audio.end", spoken_ms=8_400)
    recorder.note_audio(observer, False, "tts_cancel", spoken_ms=0)
    recorder.note_run_end(observer, "final")
    row = store.query("turns", where={"id": turn_id})[0]
    assert (row["speech_outcome"], row["spoken_ms"]) == ("spoken", 8_400)


def test_more_audio_on_the_same_run_writes_the_reply_again(store):
    """The other side of ruling 2: v1 (undriven) sends one `audio.start` /
    `audio.end` pair per CLAUSE, and clause two is still that reply's audio.
    Only a close with no new audio is the no-op."""
    turn_id = store.append("turns", {"session_id": "s", "role": "assistant",
                                     "text": "x", "run_id": "rE"}, writer="brain.turn")
    recorder = SpeechOutcomeRecorder(store, writer="test")
    observer = _Observer("rE", spoken=10, emitted=10)
    recorder.note_audio(observer, True, "audio.start")
    recorder.note_chunk(observer)
    recorder.note_audio(observer, False, "audio.end", spoken_ms=1_000)
    recorder.note_audio(observer, True, "audio.start")
    recorder.note_chunk(observer)
    recorder.note_audio(observer, False, "audio.end", spoken_ms=2_500)
    row = store.query("turns", where={"id": turn_id})[0]
    assert (row["speech_outcome"], row["spoken_ms"], row["chunks"]) == ("spoken", 2_500, 2)


def test_a_mark_that_arrives_before_the_row_is_held_not_dropped(store):
    """[ruling 3] at the recorder: the write is held, and applied by the row."""
    recorder = SpeechOutcomeRecorder(store, writer="test")
    observer = _Observer("rF", spoken=40, emitted=300)
    recorder.note_audio(observer, True, "audio.start")
    recorder.note_audio(observer, False, "barge_in", spoken_ms=3_000)
    assert store.query("turns", where={"run_id": "rF"}) == []

    turn_id = store.append("turns", {"session_id": "s", "role": "assistant",
                                     "text": "half a reply", "run_id": "rF"},
                           writer="brain.turn")
    assert recorder.apply_pending("rF", turn_id) is True
    row = store.query("turns", where={"id": turn_id})[0]
    assert (row["speech_outcome"], row["spoken_ms"]) == ("cut", 3_000)
    # Applied once: a second persist for the same run finds nothing held.
    assert recorder.apply_pending("rF", turn_id) is False


def test_a_run_with_no_held_mark_costs_the_persist_nothing(store):
    """The ordinary turn: no audio, nothing held, and no write."""
    recorder = SpeechOutcomeRecorder(store, writer="test")
    turn_id = store.append("turns", {"session_id": "s", "role": "assistant",
                                     "text": "a web reply", "run_id": "rG"},
                           writer="brain.turn")
    assert recorder.apply_pending("rG", turn_id) is False
    assert store.query("turns", where={"id": turn_id})[0]["speech_outcome"] is None


class _HeldGateway:
    """A gateway that streams one reply and holds the run open until released.

    The race of B.2: the interrupt reaches the gateway while the run is still
    streaming, and `_persist_assistant_turn` has not written the row yet.
    """

    def __init__(self) -> None:
        self.release = asyncio.Event()
        self.streaming = asyncio.Event()

    def stream_turn(self, req):
        return self._run()

    async def _run(self):
        yield TextDelta(text="Here is the answer you asked for.")
        self.streaming.set()
        await self.release.wait()


@pytest.mark.asyncio
async def test_an_early_cancel_is_applied_when_the_engine_persists_the_row(store, monkeypatch):
    """[ruling 3] end to end: the barge-in lands first, the row lands second.

    Live (B.2 rows 2 and 3) both of these came back NULL, and rows 4 and 5 --
    the same interrupts with the attach deferred until after the terminal --
    landed, which is what proved it was the race and not the classifier.
    """
    recorder = bind_recorder(monkeypatch, store)
    gateway = _HeldGateway()
    engine = RunEngine(store=store, gateway=gateway, broadcast=lambda *a: None,
                       clock=ManualClock(1_000.0))
    run_id, _ = await engine.submit(Turn(text="hello", session_id="reachy"))
    await asyncio.wait_for(gateway.streaming.wait(), timeout=5.0)
    assert store.query("turns", where={"run_id": run_id, "role": "assistant"}) == [], (
        "the reply's row is written when the run terminates, not before"
    )

    # The barge-in, while the run is still streaming.
    observer = _Observer(run_id, spoken=12, emitted=33)
    recorder.note_audio(observer, True, "audio.start")
    recorder.note_audio(observer, False, "barge_in", spoken_ms=3_000)

    gateway.release.set()
    await engine.drain()

    row = store.query("turns", where={"run_id": run_id, "role": "assistant"})[0]
    assert (row["speech_outcome"], row["spoken_ms"]) == ("cut", 3_000)


@pytest.mark.asyncio
async def test_spoken_ms_is_the_pcm_the_socket_sent_not_the_wall_clock(store, monkeypatch):
    """[ruling 4] "the PCM seconds sent to the Pi before audio.end or the
    cancel, at the sample rate, which is what the Pi could have played".

    Asserted against the bytes: 24 kHz, 16-bit, mono, so two bytes a sample.
    The `turn_marks` row's own `pcm_bytes` is the same count, so the two records
    cannot disagree -- and neither of them is the Pi's playback, which protocol
    v1 does not carry back.
    """
    bind_recorder(monkeypatch, store)
    rows = []
    turn_id = store.append("turns", {"session_id": "reachy", "role": "assistant",
                                     "text": "a", "run_id": "rH"}, writer="brain.turn")
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    session = driven_socket(observer)
    session.ledger = rows.append
    await observer.on_frame({"type": "user_message_ack", "run_id": "rH"})
    await session.attach_driven()
    await observer.on_frame({"type": "assistant_delta", "run_id": "rH",
                             "text": "The light moves across the sill."})
    await drain(session)

    sent_bytes = sum(len(frame) for frame in session.sends.binary)
    assert sent_bytes == session._pcm_bytes > 0
    session._run_done = True
    await session._maybe_finish_turn("audio_end")

    row = store.query("turns", where={"id": turn_id})[0]
    assert row["spoken_ms"] == sent_bytes * 1000 // (24_000 * 2)
    marks = [r for r in rows if r.get("event") == "turn_marks"]
    assert marks and marks[0]["pcm_bytes"] == sent_bytes


@pytest.mark.asyncio
async def test_a_cancelled_reply_carries_the_audio_it_managed_to_send(store, monkeypatch):
    """[ruling 4] The cancel half: `cut` keeps the PCM that went out, and
    `spoken_ms` is that audio -- live it was NULL on all five `cut` rows,
    because the socket-close write of ruling 2 had popped everything."""
    bind_recorder(monkeypatch, store)
    turn_id = store.append("turns", {"session_id": "reachy", "role": "assistant",
                                     "text": "a", "run_id": "rI"}, writer="brain.turn")
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    session = driven_socket(observer, tts=StubTtsEngine(delay_s=0.01))
    await observer.on_frame({"type": "user_message_ack", "run_id": "rI"})
    await session.attach_driven()
    await observer.on_frame({
        "type": "assistant_delta", "run_id": "rI",
        "text": "The light moves across the sill. It only ever goes one way. "
                "I notice it once it has gone.",
    })
    for _ in range(10_000):  # the Pi's barge-in, once a clause has been heard
        if observer.progress.spoken_chars > 0 and not session._queue.empty():
            break
        await asyncio.sleep(0.001)
    assert observer.progress.spoken_chars > 0, "some of the reply was heard"
    sent_bytes = session._pcm_bytes
    assert sent_bytes > 0
    await session.on_json({"type": "tts_cancel"})

    row = store.query("turns", where={"id": turn_id})[0]
    assert row["speech_outcome"] == "cut"
    assert row["spoken_ms"] == sent_bytes * 1000 // (24_000 * 2)
    await session.aclose()
    assert store.query("turns", where={"id": turn_id})[0]["speech_outcome"] == "cut"


# ======================================================================
# TASK 75 PART B.2 -- every write to the column leaves a row
# ======================================================================


def _stamps(store):
    from brain.mind_loop.speech_outcome import LEDGER_EVENT
    return [r["json"] for r in store.query("ledger", where={"source": "gateway"},
                                           order="id asc")
            if r["json"].get("event") == LEDGER_EVENT]


def test_every_write_to_speech_outcome_leaves_a_stamp(store):
    """`set_speech_outcome` is a bare UPDATE and `turns` has no `updated_at`,
    so the column records its LAST value and nothing else. Task 75 Part A
    could not decide from the store whether the gist probe's third leg had
    failed or the outcome had legitimately already been set."""
    turn_id = store.append("turns", {"session_id": "s", "role": "assistant",
                                     "text": "hello", "run_id": "rs"}, writer="brain.turn")
    recorder = SpeechOutcomeRecorder(store, writer="test")
    observer = _Observer("rs", spoken=90, emitted=90)
    recorder.note_audio(observer, True, "audio.start")
    recorder.note_audio(observer, False, "audio.end", spoken_ms=4_200)
    rows = _stamps(store)
    assert len(rows) == 1
    assert rows[0]["turn_id"] == turn_id
    assert rows[0]["run_id"] == "rs"
    assert rows[0]["outcome"] == "spoken"
    assert rows[0]["spoken_ms"] == 4_200
    assert rows[0]["why"] == "audio.end"
    assert "text" not in rows[0], "a row carries the length, never the words"


def test_the_two_writes_of_one_reply_are_two_rows(store):
    """**THE FAULT THE STAMP MAKES VISIBLE, AS A FIXTURE.**

    On the live driven path the reply's first PCM chunk arrives 0.41 to 0.59 s
    AFTER the run's terminal (task 75 Part B, all eight of Part A's calls). So
    `driven.RunObserver.on_frame`'s terminal branch runs with `audio_open`
    False, `note_run_end` writes `silent` on a reply that has not made a
    sound, `audio.start` clears the recorder's `marked` flag, and `audio.end`
    overwrites the column with `spoken` seconds later.

    Until this row existed the first write left NO TRACE AT ALL: the column
    showed `spoken` and nothing said it had ever been anything else, which is
    why the gist's third leg could not be exonerated or convicted from the
    store. Both writes are rows now, and the order is the record.
    """
    turn_id = store.append("turns", {"session_id": "s", "role": "assistant",
                                     "text": "a lamp and a desk", "run_id": "r8"},
                           writer="brain.turn")
    recorder = SpeechOutcomeRecorder(store, writer="test")
    observer = _Observer("r8", spoken=0, emitted=120)

    # The run terminates BEFORE any audio: this is the live order.
    recorder.note_run_end(observer, "final")
    assert store.query("turns", where={"id": turn_id})[0]["speech_outcome"] == "silent"

    # ... and the audio starts half a second later and runs for seconds.
    recorder.note_audio(observer, True, "audio.start")
    observer.progress.spoken_chars = 120
    recorder.note_audio(observer, False, "audio.end", spoken_ms=7_800)
    assert store.query("turns", where={"id": turn_id})[0]["speech_outcome"] == "spoken"

    rows = _stamps(store)
    assert [r["outcome"] for r in rows] == ["silent", "spoken"], (
        "the column was written twice and the ledger says so")
    assert rows[0]["terminal"] == "final", "the first write was the terminal's"
    assert rows[0]["spoken_ms"] is None
    assert rows[1]["spoken_ms"] == 7_800


# ======================================================================
# TASK 79 -- a reply is not recorded `silent` while its audio is in flight
# ======================================================================
#
# `driven.py`'s terminal guard was `if not self.audio_open:`, and `audio_open`
# cannot tell "no audio" from "audio NOT YET". On the live driven path the
# reply's first PCM arrives 0.41 to 0.59 s AFTER the run's terminal (task 75
# Part B, all eight of Part A's calls), so the guard fired on a reply about to
# speak for seconds, `_write`'s terminal arm took the non-broken branch, and
# the column read `'silent'` until `audio.end` overwrote it 0.7 to 9.7 s later
# -- permanently if `audio.end` never came. The predicate is now
# `VoiceSession._speech_pending()`, read from the sockets themselves, and a
# terminal with speech still pending writes NOTHING: NULL already means
# "reached the gateway, outcome not yet known".


@pytest.mark.asyncio
async def test_a_reply_still_being_spoken_is_not_recorded_silent(store, monkeypatch):
    """**THE SEQUENCE.** FINAL lands, the audio is still in the pipeline, and
    the column must not say the reply made no sound; when the audio ends it
    says `spoken`.

    The terminal is delivered while the first clause's synthesis is in flight
    -- the live order, and the preconditions are asserted rather than assumed,
    because a test that sends the terminal after the PCM has gone out would
    pass on the old guard too.
    """
    bind_recorder(monkeypatch, store)
    turn_id = store.append("turns", {"session_id": "reachy", "role": "assistant",
                                     "text": "a", "run_id": "r79"}, writer="brain.turn")
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    session = driven_socket(observer, tts=StubTtsEngine(delay_s=0.05))
    await observer.on_frame({"type": "user_message_ack", "run_id": "r79"})
    await session.attach_driven()
    await observer.on_frame({
        "type": "assistant_delta", "run_id": "r79",
        "text": "The light moves across the sill. It only ever goes one way. "
                "I notice it once it has gone.",
    })

    # The live shape: the run terminates BEFORE one frame of PCM is out.
    assert not observer.audio_open, "no audio has opened yet, or this is not the fault"
    assert session._speech_pending(), "the reply's speech must still be pending"
    await observer.on_frame({"type": "run_state", "run_id": "r79", "state": "final"})

    outcome = store.query("turns", where={"id": turn_id})[0]["speech_outcome"]
    assert outcome is None, (
        f"a reply whose audio is in flight was recorded {outcome!r}; "
        "NULL is 'outcome not yet known' and this one is not known yet"
    )

    await drain(session)
    for _ in range(10_000):
        if store.query("turns", where={"id": turn_id})[0]["speech_outcome"]:
            break
        await asyncio.sleep(0.001)
    assert store.query("turns", where={"id": turn_id})[0]["speech_outcome"] == "spoken"
    # And the column was written ONCE: the `silent` write is gone, not hidden.
    assert [r["outcome"] for r in _stamps(store)] == ["spoken"]


@pytest.mark.asyncio
async def test_a_terminal_with_no_speaker_attached_is_still_silent(store, monkeypatch):
    """**UNCHANGED CASE.** A reply nothing will ever speak is `silent`, not
    NULL -- the measurement harness's `?speak=0` socket when the Pi is not
    there, and a tag-only reply. No sink is attached to the observer, so the
    predicate is not unreadable: nothing is pending because nothing could be.
    """
    bind_recorder(monkeypatch, store)
    turn_id = store.append("turns", {"session_id": "reachy", "role": "assistant",
                                     "text": "*waves*", "run_id": "r79b"},
                           writer="brain.turn")
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    # A `?speak=0` socket never becomes a sink: only `attach_driven` attaches
    # one, and that socket sends no driven `tts` request.
    assert observer._sinks == []
    await observer.on_frame({"type": "user_message_ack", "run_id": "r79b"})
    await observer.on_frame({"type": "assistant_delta", "run_id": "r79b",
                             "text": "*waves*"})
    await observer.on_frame({"type": "run_state", "run_id": "r79b", "state": "final"})
    assert store.query("turns", where={"id": turn_id})[0]["speech_outcome"] == "silent"


@pytest.mark.asyncio
@pytest.mark.parametrize("state", ["aborted", "error"])
async def test_a_broken_terminal_is_still_cancelled(store, monkeypatch, state):
    """**UNCHANGED CASE.** A reply the engine abandoned is `cancelled`, both
    with a socket speaking it and with none attached at all. With a socket, the
    write is `_cancel_tts`'s `note_cancelled`; with none, it is the terminal's.
    """
    bind_recorder(monkeypatch, store)
    lone = store.append("turns", {"session_id": "reachy", "role": "assistant",
                                  "text": "a", "run_id": f"r79c-{state}"},
                        writer="brain.turn")
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    await observer.on_frame({"type": "user_message_ack", "run_id": f"r79c-{state}"})
    await observer.on_frame({"type": "run_state", "run_id": f"r79c-{state}",
                             "state": state})
    assert store.query("turns", where={"id": lone})[0]["speech_outcome"] == "cancelled"

    spoken = store.append("turns", {"session_id": "reachy", "role": "assistant",
                                    "text": "a", "run_id": f"r79d-{state}"},
                          writer="brain.turn")
    session = driven_socket(observer, tts=StubTtsEngine(delay_s=0.05))
    await observer.on_frame({"type": "user_message_ack", "run_id": f"r79d-{state}"})
    await session.attach_driven()
    await observer.on_frame({"type": "assistant_delta", "run_id": f"r79d-{state}",
                             "text": "The light moves across the sill. It only "
                                     "ever goes one way."})
    assert session._speech_pending(), "the reply must be in flight when it breaks"
    await observer.on_frame({"type": "run_state", "run_id": f"r79d-{state}",
                             "state": state})
    assert store.query("turns", where={"id": spoken})[0]["speech_outcome"] == "cancelled"


@pytest.mark.asyncio
@pytest.mark.parametrize("how", ["raises", "missing"])
async def test_an_unreadable_pending_read_writes_nothing(store, monkeypatch, how):
    """**FAIL TO NULL, NEVER TO SILENT.** A sink that cannot answer "is this
    reply's speech still pending" leaves the column NULL.

    This is the OPPOSITE default from task 75's `speaking_verdict`, which reads
    a missing row as NOT busy. There a missing row costs one gist call; here it
    costs the truth about a reply, and the column keeps `'silent'` for ever if
    `audio.end` never arrives.
    """
    bind_recorder(monkeypatch, store)
    turn_id = store.append("turns", {"session_id": "reachy", "role": "assistant",
                                     "text": "a", "run_id": f"r79e-{how}"},
                           writer="brain.turn")

    class _Unreadable:
        """A sink that is attached and cannot be asked."""

        def __init__(self) -> None:
            self.ended: list[str] = []

        async def on_run_text(self, text: str) -> None:
            return None

        async def on_run_end(self, state: str) -> None:
            self.ended.append(state)

        if how == "raises":
            def _speech_pending(self) -> bool:
                raise RuntimeError("the writer is gone")

    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    sink = _Unreadable()
    await observer.on_frame({"type": "user_message_ack", "run_id": f"r79e-{how}"})
    await observer.attach(sink)
    assert observer._sinks == [sink]
    await observer.on_frame({"type": "assistant_delta", "run_id": f"r79e-{how}",
                             "text": "The light moves across the sill."})
    await observer.on_frame({"type": "run_state", "run_id": f"r79e-{how}",
                             "state": "final"})

    assert sink.ended == ["final"], "the sink still got its terminal"
    outcome = store.query("turns", where={"id": turn_id})[0]["speech_outcome"]
    assert outcome is None, (
        f"an unreadable predicate wrote {outcome!r}; it must write nothing")
    assert _stamps(store) == []


@pytest.mark.asyncio
async def test_a_short_reply_cut_only_at_the_terminal_is_not_recorded_silent(
    store, monkeypatch
):
    """**WHY THE WRITE IS BELOW THE SINK LOOP**, as a fixture.

    A reply too short for the cutter's first-cut floor has NOT ONE character in
    the queue when the terminal arrives: `session._on_terminal` is what flushes
    the cutter, and that runs inside `sink.on_run_end`. Asked before the sinks,
    `_speech_pending` answers "nothing pending" on exactly the replies that are
    about to speak -- the old guard's fault with a new predicate -- so the
    write is taken after them.

    The precondition is asserted: if the cutter ever emits this text early the
    test is no longer about the case it was written for.
    """
    bind_recorder(monkeypatch, store)
    turn_id = store.append("turns", {"session_id": "reachy", "role": "assistant",
                                     "text": "Yes.", "run_id": "r79f"},
                           writer="brain.turn")
    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    session = driven_socket(observer, tts=StubTtsEngine(delay_s=0.05))
    # The live first-cut floor, which the offline default does not carry: on
    # the robot `BRAIN_FIRST_CLAUSE_MIN_S=2.0` converts to 37 characters at
    # `pacing.py:545` and is `max()`-ed in at `session.py:1236`, so a reply
    # shorter than that is held whole until the cutter is flushed (CLAUDE.md,
    # task 74 R.3).
    session.config.tts_first_cut_min_chars = 37
    await observer.on_frame({"type": "user_message_ack", "run_id": "r79f"})
    await session.attach_driven()
    await observer.on_frame({"type": "assistant_delta", "run_id": "r79f",
                             "text": "Yes."})
    assert not session._speech_pending(), (
        "the cutter must still be holding this reply, or this test is not "
        "about the flush at the terminal"
    )
    assert not observer.audio_open

    await observer.on_frame({"type": "run_state", "run_id": "r79f", "state": "final"})
    outcome = store.query("turns", where={"id": turn_id})[0]["speech_outcome"]
    assert outcome is None, (
        f"a reply flushed by its own terminal was recorded {outcome!r} before "
        "it had made a sound")

    await drain(session)
    for _ in range(10_000):
        if store.query("turns", where={"id": turn_id})[0]["speech_outcome"]:
            break
        await asyncio.sleep(0.001)
    assert store.query("turns", where={"id": turn_id})[0]["speech_outcome"] == "spoken"
    assert [r["outcome"] for r in _stamps(store)] == ["spoken"]


# ======================================================================
# TASK 81 -- a broken terminal is classified by whether any of it was heard
# ======================================================================
#
# `classify`'s `ended_early` test was `CANCEL_MARKERS` alone -- `("cancel",
# "abort", "barge", "closed", "interrupt")` -- and **none of them is "error"**.
# The live write for a reply whose run ends badly while a socket is speaking
# it is `session.py:_on_terminal` -> `_cancel_tts(notify=True, reason=state)`
# -> `_note_audio(False, reason)` -> `observer.note_audio(False, "error")`,
# which lands in `classify` with `why="error"`. Nothing matched, so it came
# out `'spoken'` -- on a reply that made no sound at all.
#
# `"aborted"` escaped only by accident: `"abort"` is a substring of it. The
# defect was `"error"` alone, and the fix is not a sixth marker -- `why` is
# free text from six call sites (`audio.end`, `audio.start`, `tts_cancel`,
# `barge_in`, the floor's `DROP_*` reasons, "observer closed") and a substring
# match on "error" fires on any of them that merely contains the word. The run's
# TERMINAL is passed to `classify` as the fact it is, keyed on the run it
# belongs to (ruling 1), and `BROKEN_TERMINALS` stays the one place the
# vocabulary is spelled.
#
# WHY THIS IS NOT COVERED BY `test_a_broken_terminal_is_still_cancelled`
# above: that test's reply has NOT opened its audio, so `driven.py:403` calls
# `note_run_end` before the sinks and ruling 2 makes the socket's own write a
# no-op. With `audio_open` True neither `driven.py:403` nor `:445` fires at
# all -- both are inside `if not self.audio_open` -- and the socket's write is
# the ONLY one. That is the unmasked, live-reachable half.
#
# (Those two numbers read `:391` and `:433` until 2026-09-24: they were the
# PRE-FIX lines, written against the file this very commit replaced, since
# task 81 added 16 lines above them. A citation into the file you are editing
# is stale the moment you save, and nothing checks it.)


async def _audio_then_terminal(store, monkeypatch, *, run_id, state, spoken,
                               emitted=120, why=None):
    """`audio.start` is out, then the run reaches `state`. The live shape.

    The `note_audio` calls are spelled the way `session.py` spells them:
    `_begin_audio` sends `audio.start`, and the terminal path is
    `_on_terminal(state)` -> `_cancel_tts(reason=state)` -> `_note_audio(False,
    reason)` for a broken terminal, or `_end_audio` -> `_note_audio(False,
    "audio.end")` for a reply that finished.
    """
    bind_recorder(monkeypatch, store)
    turn_id = store.append("turns", {"session_id": "reachy", "role": "assistant",
                                     "text": "a", "run_id": run_id},
                           writer="brain.turn")
    observer = RunObserver(hub=None, session_id="reachy")
    await observer.on_frame({"type": "user_message_ack", "run_id": run_id})
    # After the ack, which is where `_begin` resets the session's buffer: these
    # are the counters the speaking socket will have credited by the terminal.
    observer.progress = _Progress(spoken, emitted)
    await observer.on_frame({"type": "assistant_delta", "run_id": run_id,
                             "text": "The light moves across the sill."})
    observer.note_audio(True, "audio.start", run_id=run_id)
    assert observer.audio_open, "this test is about the arm `audio_open` guards out"
    await observer.on_frame({"type": "run_state", "run_id": run_id, "state": state})
    assert store.query("turns", where={"id": turn_id})[0]["speech_outcome"] is None, (
        "nothing in the terminal branch may write here -- the socket's own "
        "write is the one under test")
    observer.note_audio(False, why if why is not None else state, run_id=run_id)
    return store.query("turns", where={"id": turn_id})[0]["speech_outcome"]


@pytest.mark.asyncio
async def test_an_error_ended_reply_that_made_no_sound_is_cancelled(store, monkeypatch):
    """**THE FAULT.** `error` is not in `CANCEL_MARKERS`, so a reply the engine
    abandoned before one PCM frame went out was recorded `'spoken'`."""
    outcome = await _audio_then_terminal(store, monkeypatch, run_id="r81a",
                                         state="error", spoken=0)
    assert outcome == "cancelled"


@pytest.mark.asyncio
async def test_an_error_ended_reply_partly_heard_is_cut(store, monkeypatch):
    """The other half of the same ruling: `cut` is "some of it WAS heard"."""
    outcome = await _audio_then_terminal(store, monkeypatch, run_id="r81b",
                                         state="error", spoken=40)
    assert outcome == "cut"


@pytest.mark.asyncio
@pytest.mark.parametrize("state", ["aborted", "error"])
@pytest.mark.parametrize(("spoken", "expected"), [(0, "cancelled"), (40, "cut")])
async def test_both_broken_terminals_are_read_the_same_way(store, monkeypatch, state,
                                                           spoken, expected):
    """`BROKEN_TERMINALS` is `("aborted", "error")` and its members are one
    case. `aborted` already worked, by the accident that `"abort"` is a
    substring of it; that accident is not the rule, and this asserts the rule.
    """
    outcome = await _audio_then_terminal(store, monkeypatch,
                                         run_id=f"r81c-{state}-{spoken}",
                                         state=state, spoken=spoken)
    assert outcome == expected


@pytest.mark.asyncio
async def test_a_reply_that_ended_normally_and_was_heard_is_still_spoken(store, monkeypatch):
    """**THE REGRESSION GUARD.** It must pass on both sides of the fix."""
    outcome = await _audio_then_terminal(store, monkeypatch, run_id="r81d",
                                         state="final", spoken=120, why="audio.end")
    assert outcome == "spoken"


def test_a_reply_that_never_had_audio_at_all_is_still_silent():
    """**THE REGRESSION GUARD, the other outcome.** A reply that finished and
    never needed audio is `silent` -- `BROKEN_TERMINALS`' own docstring."""
    assert classify("audio.end", audio_started=False, spoken_chars=0,
                    emitted_chars=0, terminal="final") == "silent"
    assert classify("audio.end", audio_started=False, spoken_chars=0,
                    emitted_chars=0) == "silent"


def test_the_fact_travels_as_the_terminal_and_not_as_a_word_in_the_reason():
    """**THE SUBSTRING TRAP, asserted.**

    `CANCEL_MARKERS` is matched as a SUBSTRING against a free-text `why`, so
    appending `"error"` to it would fire on any reason string that merely
    contains the word -- and `why` is written by six call sites. Run this
    against that alternative implementation and the first two assertions fail;
    that is why the terminal is passed as a fact instead.
    """
    assert classify("the tts engine reported no error; audio.end",
                    audio_started=True, spoken_chars=120, emitted_chars=120,
                    terminal="final") == "spoken"
    assert classify("error", audio_started=True, spoken_chars=120,
                    emitted_chars=120) == "spoken", (
        "with no terminal known, the word in the reason decides nothing")
    assert classify("audio.end", audio_started=True, spoken_chars=0,
                    emitted_chars=120, terminal="error") == "cancelled"


def test_the_broken_terminal_predicate_is_the_one_the_gateway_reads():
    """One constant, one predicate, three readers (CLAUDE.md's `pcm_sec`
    rule). `driven.py` decides whether to write above the sink loop with it,
    `_write` decides `cancelled` against `silent` with it, and `classify` now
    decides `ended_early` with it."""
    from brain.gateway_voice import driven as driven_mod
    from brain.mind_loop.speech_outcome import BROKEN_TERMINALS, is_broken_terminal

    assert driven_mod.is_broken_terminal is is_broken_terminal
    assert not hasattr(driven_mod, "BROKEN_TERMINALS"), (
        "the tuple is not spelled a second time in the gateway; the predicate is")
    assert [is_broken_terminal(s) for s in BROKEN_TERMINALS] == [True, True]
    assert not is_broken_terminal("final")
    assert not is_broken_terminal("")
    assert not is_broken_terminal(None)
