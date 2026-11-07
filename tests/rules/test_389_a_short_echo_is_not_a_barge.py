"""BRIEF 389 (3): a short echo of its own voice is not a barge.

388's named risk: the echo gate's text vote needs `ECHO_MIN_WORDS` (3), so a
one- or two-word echo of the robot's own voice that commits as a turn is
judged by no echo rule at all, and 388's commit leg then barges -- the robot
cuts itself off on its own "Okay".

Built: a one- or two-word FINAL whose words are, in order and whole, in what
the robot itself spoke in the last few seconds -- the tail of the body's
`text_played` when the position is known, else the text the gateway handed the
TTS in the last 5 s -- is `short_echo`: it barges nothing, writes one
`barge_short_echo` row with the matched words, and counts on
`/health.voice.barges.echo_refused`. "Stop" in the same moment is not in its
own words and barges as 388 built.

The session arms drive the real `VoiceSession` (mic socket, stub STT/TTS) and
the real `floor` and `playback` registries, through 388's helpers.
"""

from __future__ import annotations

import time

import pytest
from brain.gateway_voice import gates as G
from brain.gateway_voice.floor import FLOOR, SPEECH_COUNTS
from brain.gateway_voice.gates import BargeInput, decide_barge
from brain.gateway_voice.playback import PLAYBACK, SOURCE_UNREAD, PlaybackWindow

from tests.rules import test_playback_gates as _pg
from tests.rules.test_388_a_barge_on_his_words import commit, started
from tests.rules.test_playback_gates import _Holder, frame, mic_socket, window

clean_registries = _pg.clean_registries


@pytest.fixture()
def counts():
    SPEECH_COUNTS.clear()
    try:
        yield SPEECH_COUNTS
    finally:
        SPEECH_COUNTS.clear()


def _short_rows(rows: list) -> list[dict]:
    return [r for r in rows if r.get("event") == G.SHORT_ECHO_EVENT]


# ------------------------------------------------------------- the rule, pure


def _commit_input(heard: str, **kw) -> BargeInput:
    base = dict(playback=window(text_played="Okay, then."), heard_text=heard,
                heard_is_final=True, trigger=G.TRIGGER_COMMIT, floor_held=True)
    base.update(kw)
    return BargeInput(**base)


def test_okay_while_its_last_words_were_okay_then_is_echo():
    """WHAT REDS THIS (pre-389): one word is below `ECHO_MIN_WORDS`, the echo
    gate votes `no_text_match`, and the commit leg fires."""
    v = decide_barge(_commit_input("Okay."))
    assert v.fire is False and v.reason == G.REASON_ECHO_SHORT
    echo = G.echo_check(_commit_input("Okay."))
    assert echo.matched == "okay" and echo.matched_from == G.SHORT_ECHO_FROM_POSITION
    two = decide_barge(_commit_input("okay then"))
    assert two.reason == G.REASON_ECHO_SHORT


def test_stop_in_the_same_moment_barges():
    assert G.short_echo(_commit_input("Stop.")) is None, "not its own words"
    v = decide_barge(_commit_input("Stop."))
    assert v.fire is True and v.reason == G.REASON_FIRED_WORDS
    assert v.as_row()["barge_echo"] == G.REASON_ECHO_NO_MATCH
    #: Words out of order, or only part of a word, are not its words.
    assert decide_barge(_commit_input("then okay")).fire is True
    assert decide_barge(_commit_input("Ok.")).fire is True


def test_without_a_position_the_last_5_s_of_text_decide():
    blind = PlaybackWindow(frames=1, state="position", age_s=0.1, source=SOURCE_UNREAD)
    v = decide_barge(_commit_input("Okay.", playback=blind,
                                   tts_recent_text="Okay, then. Let me look."))
    assert v.reason == G.REASON_ECHO_SHORT
    assert G.short_echo(_commit_input("Okay.", playback=blind,
                                      tts_recent_text="Okay, then.")).matched_from \
        == G.SHORT_ECHO_FROM_RECENT
    #: Text older than the window is not "a moment ago".
    stale = decide_barge(_commit_input("Okay.", playback=blind, gateway_sending=True,
                                       tts_text="Okay, then.", tts_text_age_s=6.0))
    assert stale.fire is True


def test_with_a_position_only_the_last_seconds_heard_count():
    """Ten seconds heard of a long reply: its opening word is not its last."""
    long_reply = "Okay so " + " ".join(["word"] * 38) + " and that is it."
    heard_long = window(text_played=long_reply, samples_played=240_000)
    v = decide_barge(_commit_input("Okay so", playback=heard_long))
    assert v.fire is True, "said ten seconds ago is not the last few seconds"
    assert decide_barge(_commit_input("is it", playback=heard_long)).reason \
        == G.REASON_ECHO_SHORT


def test_a_partial_and_three_words_are_unchanged():
    #: A one-word partial is held by the trust words, as before: the short
    #: echo tests a final only.
    partial = _commit_input("Okay", heard_is_final=False, trigger=G.TRIGGER_PARTIAL)
    assert G.short_echo(partial) is None
    assert decide_barge(partial).reason == G.REASON_TRUST_WORDS
    #: Three words are the text vote's, as before.
    assert G.short_echo(_commit_input("okay then sure")) is None
    assert decide_barge(_commit_input("okay then sure")).fire is True
    assert G.SHORT_ECHO_MAX_WORDS == G.ECHO_MIN_WORDS - 1 == 2


# ------------------------------------------------------- through the real socket


@pytest.mark.asyncio
@pytest.mark.usefixtures("clean_registries")
async def test_a_committed_short_echo_barges_nothing_and_writes_its_row(counts):
    rows: list = []
    session = mic_socket(rows)
    first = _Holder()
    FLOOR.admit("reachy", first)
    PLAYBACK.note("reachy", frame(state="position", text_played="Okay, then."))
    try:
        await started(session)
        await commit(session, "Okay.")
        assert "barge_in" not in session.sends.kinds()
        assert first.dropped == [], "the robot was not cut off by its own voice"
        assert session.barge_verdict.reason == G.REASON_ECHO_SHORT
    finally:
        FLOOR.forget("reachy")
        await session.aclose()
    got = _short_rows(rows)
    assert len(got) == 1, rows
    assert got[0]["matched"] == "okay"
    assert got[0]["matched_from"] == G.SHORT_ECHO_FROM_POSITION
    assert got[0]["trigger"] == G.TRIGGER_COMMIT and got[0]["words"] == 1
    snap = counts.snapshot()
    assert snap["echo_refused"] == 1
    assert snap["barges"] == {"onset": 0, "partial": 0, "commit": 0}


@pytest.mark.asyncio
@pytest.mark.usefixtures("clean_registries")
async def test_stop_through_the_real_socket_barges(counts):
    rows: list = []
    session = mic_socket(rows)
    first = _Holder()
    FLOOR.admit("reachy", first)
    PLAYBACK.note("reachy", frame(state="position", text_played="Okay, then."))
    try:
        await started(session)
        await commit(session, "Stop.")
        assert session.sends.kinds().count("barge_in") == 1
        assert len(first.dropped) == 1
    finally:
        FLOOR.forget("reachy")
        await session.aclose()
    assert _short_rows(rows) == []
    snap = counts.snapshot()
    assert snap["echo_refused"] == 0
    assert snap["barges"] == {"onset": 0, "partial": 0, "commit": 1}


@pytest.mark.asyncio
@pytest.mark.usefixtures("clean_registries")
async def test_the_socket_s_own_clauses_are_the_window_without_a_position(counts):
    """No playback frame at all: the gateway's own last 5 s of text decide."""
    rows: list = []
    session = mic_socket(rows)
    FLOOR.admit("reachy", _Holder())
    try:
        await started(session)
        now = time.monotonic()
        session._tts_text = "Long ago. Okay, then."
        session._tts_text_at = now
        session._tts_clauses = [(now - 9.0, "Long ago."), (now, "Okay, then.")]
        session._speaking = True
        assert session.recent_spoken_text(now) == "Okay, then."
        await commit(session, "Okay.")
        assert "barge_in" not in session.sends.kinds()
        await commit(session, "Long ago.")
        assert session.sends.kinds().count("barge_in") == 1, (
            "nine seconds ago is outside the window")
    finally:
        FLOOR.forget("reachy")
        await session.aclose()
    got = _short_rows(rows)
    assert len(got) == 1 and got[0]["matched_from"] == G.SHORT_ECHO_FROM_RECENT


def test_health_voice_barges_carries_echo_refused(counts):
    """Through the real `Brain.health()`."""
    import tests.test_health_social_block as hs

    counts.note_echo_refused()
    block = hs._brain().health()["voice"]["barges"]
    assert block["echo_refused"] == 1
