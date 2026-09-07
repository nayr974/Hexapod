"""Task 20 Part A: what happened to a reply's audio, on the turn that carries it.

The fixture day is task 18's audit shape (`docs/results/18-mind-slice-2.md`
F.8.3): four sessions, 501 replies, 190 of them heard, the same dozen fragments
looping. That day's first digest read it as Ryan repeating himself and confusing
identities. It was the robot being cut off. These tests are the check that a
digest written today could not make the same mistake.
"""

from __future__ import annotations

import datetime as _dt
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from brain.mind_loop.speech_outcome import SpeechOutcomeRecorder, classify
from brain.store import Store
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


def build_day(store, *, all_spoken: bool = False) -> dict[str, int]:
    """501 assistant replies over four sessions.

    150 spoken, 40 cut, 311 cancelled -- so 190 were heard at all, which is what
    task 18 counted as reaching the speaker. With `all_spoken` every one is
    `spoken`, which is the control: a good day must render no marks.
    """
    made = {"spoken": 0, "cut": 0, "cancelled": 0}
    for i in range(501):
        session = f"s{i % 4}"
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

    sections = becoming.gather_corpus(store, day_of(store), tz=TZ)
    today = sections["log"]["today"]

    assert "[not spoken: cancelled before any audio]" in today
    assert "[cut off: only 0.9s of this was heard]" in today
    # A spoken reply carries no annotation at all.
    spoken_line = [ln for ln in today.splitlines() if "[" not in ln]
    assert spoken_line, "the spoken replies should render unmarked"


def test_a_day_where_everything_was_heard_renders_no_marks(store):
    """[A.4] "A second fixture with every reply spoken renders no marks"."""
    build_day(store, all_spoken=True)
    today = becoming.gather_corpus(store, day_of(store), tz=TZ)["log"]["today"]
    assert today
    assert "[not spoken" not in today
    assert "[cut off" not in today


def test_a_turn_that_never_reached_the_gateway_is_unmarked(store):
    """NULL is "no gateway", not "no sound". A web turn must not read as
    a reply nobody heard."""
    store.append("turns", {"session_id": "web", "role": "assistant",
                           "text": "a web reply", "source": "web"}, writer="brain.turn")
    today = becoming.gather_corpus(store, day_of(store), tz=TZ)["log"]["today"]
    assert "a web reply" in today
    assert "[" not in today


# ----------------------------------------------------- the counts and beats


def test_the_daily_digest_counts_spoken_against_attempted(store):
    """[A.3] "replies spoken against replies attempted, per session, is a line
    in `daily_digest`"."""
    build_day(store)
    rows = becoming.nightly_daily_digest(store, None, day_of(store), tz=TZ)
    assert rows["ok"]
    payload = read_state(store, becoming.DAILY_DIGEST_STATE)
    lines = payload["rows"]["speech"]
    assert len(lines) == 4, "one line per session"
    total_spoken = sum(int(ln.split()[1]) for ln in lines)
    total_attempted = sum(int(ln.split()[3]) for ln in lines)
    assert (total_spoken, total_attempted) == (190, 501)
    assert "cancelled before any audio" in lines[0]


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
    turn_id = store.append("turns", {"session_id": "s", "role": "assistant",
                                     "text": "hello", "run_id": "r7"}, writer="brain.turn")
    recorder = SpeechOutcomeRecorder(store, writer="test")
    observer = _Observer("r7", spoken=30, emitted=120)
    recorder.note_audio(observer, True, "audio.start")
    recorder.note_audio(observer, False, "audio.cancelled")
    row = store.query("turns", where={"id": turn_id})[0]
    assert row["speech_outcome"] == "cut"
    assert row["spoken_ms"] is not None and row["spoken_ms"] >= 0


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
    assert "RECORDER.note_audio(self, open_" in driven
    assert "RECORDER.note_run_end(self, self.done)" in driven

    session = (root / "gateway_voice" / "session.py").read_text()
    assert "RECORDER.note_chunk(self._observer)" in session
