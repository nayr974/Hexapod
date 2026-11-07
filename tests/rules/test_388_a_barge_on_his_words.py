"""Brief 388, the brain half: a barge on his words, not only on an onset.

gx10-2's read of 10-28 to 11-07: every ARMED barge fired, 47 of 47. The
failures were his turns that reached a commit WITHOUT arming one --

  (a) no Silero onset while the robot played, the turn cut by partial_stall
      (11-07 02:51:03Z, "Excuse me.");
  (b) his onset before the reply's audio began, so the arm was spent on a
      silent robot;
  (c) the onset already spent on an earlier barge --

after which nothing called `floor.barge` and the first reply played out. So a
turn of his while the robot is audible, or while the floor has a holder, now
barges at its first partial the gates trust or at its commit, whichever comes
first, through the same `floor.barge` and onto the same row, with
`barge_trigger` saying which: `onset`, `partial` or `commit`.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.gateway_voice import gates as G
from brain.gateway_voice.driven import RunObserver
from brain.gateway_voice.floor import FLOOR, GRANT_FLOOR, SPEECH_COUNTS
from brain.gateway_voice.playback import PLAYBACK
from brain.gateway_voice.stt import SttEvent

from tests.rules import test_playback_gates as _pg
from tests.rules.test_playback_gates import _Holder, feed, frame, mic_socket

#: The gate file's fixture, re-exposed under its own name so pytest finds it
#: here: the three process-wide singletons emptied around each case.
clean_registries = _pg.clean_registries


@pytest.fixture()
def counts():
    SPEECH_COUNTS.clear()
    try:
        yield SPEECH_COUNTS
    finally:
        SPEECH_COUNTS.clear()


async def settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


async def partial(session, text: str) -> None:
    session.stt.script = [SttEvent("partial", text)]
    await feed(session)


async def commit(session, final: str) -> None:
    session.stt.final_text = final
    session.endpointer.client_commit()
    await settle()


async def started(session) -> None:
    """The STT socket opens on the first frame; a frame of silence opens it."""
    await feed(session)
    assert session.stt is not None


@pytest.mark.asyncio
@pytest.mark.usefixtures("clean_registries")
async def test_a_committed_turn_with_no_onset_while_audible_cancels_the_first_speaker(counts):
    """CASE (a), the 02:51:03Z turn. No onset; a two-word partial the trust
    gate holds; the commit barges, and the floor is free for the reply to it."""
    rows: list = []
    session = mic_socket(rows)
    first = _Holder()
    FLOOR.admit("reachy", first)
    PLAYBACK.note("reachy", frame(state="position", text_played="Hi there."))
    try:
        await started(session)
        await partial(session, "Excuse me")
        assert "barge_in" not in session.sends.kinds(), (
            "a two-word partial waits for the final (rules 4's trust words)")
        assert session._barge_armed_audio_s is None, "no onset ever armed it"

        await commit(session, "Excuse me.")
        assert session.sends.kinds().count("barge_in") == 1
        assert len(first.dropped) == 1, "the first speaker was cancelled"
        gate = first.dropped[0]["gate"]
        assert gate["barge_trigger"] == "commit"
        assert gate["barge_fired"] is True
        assert gate["barge_gate"] == G.REASON_FIRED_WORDS

        # The next reply is spoken: the floor is empty for it.
        nxt = _Holder()
        assert FLOOR.admit("reachy", nxt).grant == GRANT_FLOOR
        # And his own turn kept its marks for its own row.
        assert "commit" in session.marks or any(
            r.get("event") == "turn_marks" and "commit" in (r.get("marks_ms") or {})
            for r in rows)
    finally:
        FLOOR.forget("reachy")
        await session.aclose()


@pytest.mark.asyncio
@pytest.mark.usefixtures("clean_registries")
async def test_an_onset_before_audio_began_still_barges_at_the_first_partial(counts):
    """CASE (b). The onset arms against a silent robot and its speech ends;
    the reply's audio then starts, and his words barge it."""
    rows: list = []
    session = mic_socket(rows)
    try:
        await started(session)
        session.endpointer.vad.emit("speech_start")
        await feed(session, 5)
        assert session.barge_verdict.reason == G.REASON_NOT_AUDIBLE
        session.endpointer.vad.emit("speech_end")
        await feed(session)
        assert session._barge_armed_audio_s is None, "the arm is spent"

        holder = _Holder()
        FLOOR.admit("reachy", holder)
        PLAYBACK.note("reachy", frame(state="position", text_played="Hi there."))
        await partial(session, "no wait stop that")
        assert session.sends.kinds().count("barge_in") == 1
        assert holder.dropped and holder.dropped[0]["gate"]["barge_trigger"] == "partial"
    finally:
        FLOOR.forget("reachy")
        await session.aclose()


@pytest.mark.asyncio
@pytest.mark.usefixtures("clean_registries")
async def test_a_floor_holder_alone_is_enough_for_his_words(counts):
    """"... or while the floor has a holder": a reply that has taken the floor
    and not yet made a sound is barged by his committed words."""
    rows: list = []
    session = mic_socket(rows)
    holder = _Holder()
    FLOOR.admit("reachy", holder)
    try:
        await started(session)
        await commit(session, "Hang on.")
        assert session.sends.kinds().count("barge_in") == 1
        assert holder.dropped[0]["gate"]["barge_audible_source"] == "silent"
    finally:
        FLOOR.forget("reachy")
        await session.aclose()


@pytest.mark.asyncio
@pytest.mark.usefixtures("clean_registries")
async def test_a_spent_onset_does_not_stop_the_next_turn_from_barging(counts):
    """CASE (c). His onset barged the first reply; his turn's reply took the
    floor; his NEXT turn has no onset of its own and still barges it -- at its
    commit, because its partial is inside the cooldown."""
    rows: list = []
    session = mic_socket(rows)
    first = _Holder()
    FLOOR.admit("reachy", first)
    PLAYBACK.note("reachy", frame(state="position", text_played="Hi there."))
    try:
        await started(session)
        session.endpointer.vad.emit("speech_start")
        await feed(session, 6)
        assert session.sends.kinds().count("barge_in") == 1, "the onset barge"
        assert first.dropped[0]["gate"]["barge_trigger"] == "onset"
        await commit(session, "Wait, what about tomorrow?")
        assert session.sends.kinds().count("barge_in") == 1, (
            "one turn, one barge: the commit of an already-barged turn is not a second")

        second = _Holder()
        FLOOR.admit("reachy", second)
        await partial(session, "and the day after that")
        assert session.barge_verdict.reason == G.REASON_COOLDOWN
        await commit(session, "And the day after that.")
        assert session.sends.kinds().count("barge_in") == 2
        assert second.dropped[0]["gate"]["barge_trigger"] == "commit"
    finally:
        FLOOR.forget("reachy")
        await session.aclose()


@pytest.mark.asyncio
@pytest.mark.usefixtures("clean_registries")
async def test_a_silent_robot_is_not_barged_by_his_words(counts):
    """The ordinary turn: nothing audible and nobody on the floor."""
    rows: list = []
    session = mic_socket(rows)
    try:
        await started(session)
        await partial(session, "what is the weather like")
        await commit(session, "What is the weather like?")
        assert "barge_in" not in session.sends.kinds()
        assert counts.snapshot()["barges"] == {"onset": 0, "partial": 0, "commit": 0}
    finally:
        await session.aclose()


@pytest.mark.asyncio
@pytest.mark.usefixtures("clean_registries")
async def test_the_robots_own_words_coming_back_never_barge(counts):
    """The echo gate still rules the word legs."""
    rows: list = []
    session = mic_socket(rows)
    holder = _Holder()
    FLOOR.admit("reachy", holder)
    PLAYBACK.note("reachy", frame(state="position",
                                  text_played="Good to see you again."))
    try:
        await started(session)
        import time
        session._tts_text = "Good to see you again. How was the day?"
        session._tts_text_at = time.monotonic()
        await partial(session, "good to see you again")
        await commit(session, "Good to see you again.")
        assert "barge_in" not in session.sends.kinds()
        assert session.barge_verdict.reason == G.REASON_ECHO_POSITION
    finally:
        FLOOR.forget("reachy")
        await session.aclose()


@pytest.mark.asyncio
@pytest.mark.usefixtures("clean_registries")
async def test_the_counts(counts):
    """`/health.voice.barges` by trigger, and replies never spoken."""
    rows: list = []
    session = mic_socket(rows)
    FLOOR.admit("reachy", _Holder())
    PLAYBACK.note("reachy", frame(state="position", text_played="Hi there."))
    try:
        await started(session)
        await commit(session, "Excuse me.")
    finally:
        FLOOR.forget("reachy")
        await session.aclose()
    snap = counts.snapshot()
    assert snap["barges"] == {"onset": 0, "partial": 0, "commit": 1}

    counts.note_refused("r9", "replaced")
    counts.note_never_attached("r8", "reachy", 12)
    snap = counts.snapshot()
    assert snap["never_spoken"]["body_refused"] == 1
    assert snap["never_spoken"]["body_refused_by_why"] == {"replaced": 1}
    assert snap["never_spoken"]["never_attached"] == 1
    assert snap["never_spoken"]["last"]["run_id"] == "r8"


class _Hub:
    def register(self, session_id, kind):
        return object()

    def unregister(self, client) -> None:
        pass


@pytest.mark.asyncio
@pytest.mark.usefixtures("clean_registries")
async def test_a_final_reply_no_socket_ever_took_is_counted_never_spoken(counts):
    """The brain's own sight of the body bug: a run with words reached `final`
    and the next run began with no sink ever handed its text."""
    observer = RunObserver(_Hub(), "reachy")
    await observer.on_frame({"type": "user_message_ack", "run_id": "rA"})
    await observer.on_frame({"type": "assistant_delta", "run_id": "rA",
                             "text": "Sorry. I'll stop."})
    await observer.on_frame({"type": "run_state", "run_id": "rA", "state": "final"})
    await observer.on_frame({"type": "user_message_ack", "run_id": "rB"})
    snap = counts.snapshot()["never_spoken"]
    assert snap["never_attached"] == 1
    assert snap["last"] == {"run_id": "rA", "session_id": "reachy", "chars": 17,
                            "why": "never_attached"}

    # A silent run and an aborted one are not "never spoken".
    await observer.on_frame({"type": "run_state", "run_id": "rB", "state": "final"})
    await observer.on_frame({"type": "user_message_ack", "run_id": "rC"})
    await observer.on_frame({"type": "assistant_delta", "run_id": "rC", "text": "x"})
    await observer.on_frame({"type": "run_state", "run_id": "rC", "state": "aborted"})
    await observer.on_frame({"type": "user_message_ack", "run_id": "rD"})
    assert counts.snapshot()["never_spoken"]["never_attached"] == 1


def test_health_voice_carries_the_counts(counts):
    """Through the real `Brain.health()`."""
    import tests.test_health_social_block as hs

    counts.note_barge("partial")
    block = hs._brain().health()["voice"]["barges"]
    assert block["barges"]["partial"] == 1
    assert set(block["never_spoken"]) >= {"body_refused", "never_attached"}


def test_the_body_s_refusal_lands_as_a_counted_row(counts):
    """`speaker_report` `end_reason: refused` parses, writes its row with its
    why, and is counted; it moves no reply window."""
    from brain.body import v2
    from brain.body.telemetry import BodyTelemetry

    parsed = v2.parse({"type": "speaker_report", "ts": "2026-11-07T09:00:00.000Z",
                       "run_id": "r2", "end_reason": "refused",
                       "refused_why": "replaced", "samples_out": 0,
                       "played_s": 0.0, "device_rate": 16000})
    assert parsed.data["end_reason"] == "refused"
    assert parsed.data["refused_why"] == "replaced"
    rows: list = []
    based: list = []

    class _Store:
        def append(self, table, payload, *, writer: str):
            rows.append(payload["json"])

    tel = BodyTelemetry(_Store())
    tel.set_window_base(lambda run_id: based.append(run_id))
    tel.speaker_report(parsed.data, session_id="reachy")
    assert rows and rows[-1]["end_reason"] == "refused"
    assert rows[-1]["refused_why"] == "replaced"
    assert based == [], "a reply nobody heard has no reply window to move"
    assert counts.snapshot()["never_spoken"]["body_refused_by_why"] == {"replaced": 1}


def test_the_trigger_vocabulary_is_one_declaration_in_two_places():
    """`gates.TRIGGERS` and `floor.BARGE_TRIGGERS` are spelled twice so the
    gate table keeps its one import; this is what makes that a contract."""
    from brain.gateway_voice import floor

    assert G.TRIGGERS == floor.BARGE_TRIGGERS == ("onset", "partial", "commit")


def test_the_onset_leg_reads_no_floor():
    """"The arming by onset stays as it is": a holder on the floor with a
    silent robot does not let an ONSET barge, only his words."""
    from brain.gateway_voice.gates import BargeInput, decide_barge
    from brain.gateway_voice.playback import PlaybackWindow

    base = dict(playback=PlaybackWindow(), heard_text="", speech_run_s=1.0,
                floor_held=True)
    assert decide_barge(BargeInput(**base)).reason == G.REASON_NOT_AUDIBLE
    words = decide_barge(BargeInput(**{**base, "heard_text": "Excuse me.",
                                       "heard_is_final": True,
                                       "trigger": G.TRIGGER_COMMIT}))
    assert words.fire is True and words.reason == G.REASON_FIRED_WORDS
    assert words.as_row()["barge_trigger"] == "commit"


@pytest.mark.asyncio
@pytest.mark.usefixtures("clean_registries")
async def test_a_holder_waiting_for_his_turns_reply_is_not_barged(counts):
    """A driven socket that took the floor BEFORE any run is waiting for the
    reply to the turn being committed; his words are not talking over it."""
    rows: list = []
    session = mic_socket(rows)

    class _Waiting(_Holder):
        def speaking_a_run(self) -> bool:
            return False

    waiting = _Waiting()
    FLOOR.admit("reachy", waiting)
    try:
        await started(session)
        await commit(session, "Can you help?")
        assert "barge_in" not in session.sends.kinds()
        assert waiting.dropped == []
    finally:
        FLOOR.forget("reachy")
        await session.aclose()
