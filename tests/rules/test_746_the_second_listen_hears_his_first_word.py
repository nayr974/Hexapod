"""BRIEF 746: the second listen hears his first word, and never drops the head
the first pass heard.

Ryan, 2026-12-02: "I feel like the onset of sentances is being clipped
slighltly, the first word is too often not correct"; "I'm referring to the
STT". The second listen's clip began 0.5 s before the VAD's open; when the VAD
opened late on a soft first word the clip began mid-word or after it, and its
text replaced the first pass's.

(1) the pre-roll is a console setting (`hearing.pre_roll_s`), read
    at each turn's onset; 0.5 is the way back.
(2) where the first partial arrived before the VAD's open less the pre-roll,
    the clip starts at that partial less `FIRST_PARTIAL_MARGIN_S`, bounded by
    the ring.
(3) the head the first pass heard is kept (`settle`), and the row names the
    rule that made the text.

The five examples are planning's, stored on gx10-1: each pair is (first pass,
second listen) with `x`, the first partial's arrival from the clip's start
as gx10-1's `turn_marks` rows give it (anchor_ts + marks_ms.first_partial -
turn_started_utc).
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from types import SimpleNamespace
from typing import Any

import brain.row_keys as rk
import pytest
from brain.console import knobs
from brain.gateway_voice import second_pass as sp
from brain.gateway_voice.config import VoiceConfig
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.stt import SttEvent

BPS = 2 * sp.SAMPLE_RATE

#: (when, first pass, second listen, x seconds, the text the turn carries,
#: the rule). x is the row's, read on gx10-1 for each of planning's examples.
EXAMPLES = [
    ("12-03T00:44:37Z", "Hey robot.", "See Robot.", 1.07,
     "See Robot.", "second_listen"),
    ("12-02T14:44:49Z", "I could put it in your servos.", "put it in your servos.", 0.45,
     "I could put it in your servos.", "head_kept"),
    ("12-02T18:43:15Z",
     "No, I'm not asking you to do that. I'm asking you if inherently it's an "
     "interesting thing",
     "I'm not asking you to do that. I'm asking you if inherently it's an "
     "interesting thing.", 1.31,
     "No, I'm not asking you to do that. I'm asking you if inherently it's an "
     "interesting thing.", "head_kept"),
    ("12-02T23:58:11Z", "It should be able to uh reproduce this the brackets.",
     "The correct.", -1.94,
     "It should be able to uh reproduce this the brackets.", "first_pass_clip_late"),
    ("12-02T20:04:10Z", "Good to know little buddy.", "Get to know little buddies.", 0.94,
     "Get to know little buddies.", "second_listen"),
]

#: The second listen's good corrections, which must still stand.
GOOD = [
    ("12-01T21:33:41Z", "Stop tap cucumber", "Chopped up cucumber", 1.32),
    ("12-02T14:57:02Z", "Every song on stage.", "Never saw him on stage.", 1.33),
]


def _speech(seconds: float) -> bytes:
    return b"\x01\x00" * int(round(seconds * sp.SAMPLE_RATE))


def _run(coro):
    return asyncio.run(coro)


def _answer(text: str):
    def post(url, pcm, key, timeout, model, contexts):
        return text
    return post


# ------------------------------------------------------------- (1) the setting


def test_the_pre_roll_is_a_console_setting_defaulting_to_0_65():
    assert sp.ONSET_PRE_ROLL_S == 0.65  # decision 346 (777): was 1.0
    assert sp.PRE_ROLL_WAY_BACK_S == 0.5
    spec = knobs.CATALOGUE_BY_NAME[sp.PRE_ROLL_KNOB]
    assert spec.type == "float" and spec.value == 0.65
    assert spec.min <= 0.5 <= spec.max and not spec.restart_required
    #: live with no applier: the gateway reads the row itself.
    assert sp.PRE_ROLL_KNOB in knobs.READ_BY_THE_GATEWAY
    assert knobs.public({"key": sp.PRE_ROLL_KNOB, "value": 0.65})["live"] is True
    assert knobs.public({"key": sp.PRE_ROLL_KNOB, "value": 0.65})["default"] == 0.65


class _Store:
    def __init__(self, rows: dict[str, Any] | None = None, *, fail: bool = False):
        self.rows = rows or {}
        self.fail = fail
        self.reads = 0

    def get(self, table, key):
        self.reads += 1
        if self.fail:
            raise RuntimeError("locked")
        return self.rows.get(key)


def test_the_setting_is_read_at_the_onset_and_bounded():
    assert sp.pre_roll_s(None) == 0.65
    assert sp.pre_roll_s(_Store()) == 0.65
    assert sp.pre_roll_s(_Store(fail=True)) == 0.65
    assert sp.pre_roll_s(_Store({sp.PRE_ROLL_KNOB: {"value": 0.5}})) == 0.5
    assert sp.pre_roll_s(_Store({sp.PRE_ROLL_KNOB: {"value": 99}})) == sp.PRE_ROLL_MAX_S
    #: A buffer given the reader asks it at the onset, once per clip.
    store = _Store({sp.PRE_ROLL_KNOB: {"value": 0.5}})
    b = sp.UtteranceBuffer(pre_roll=lambda: sp.pre_roll_s(store))
    b.add(_speech(5.0))
    b.mark_onset()
    b.mark_onset()
    assert store.reads == 1
    assert b.seconds == pytest.approx(0.5) and b.pre_roll_used == 0.5
    #: And without one the default holds: 0.65 s in front of the open (decision 346).
    d = sp.UtteranceBuffer()
    d.add(_speech(5.0))
    d.mark_onset()
    assert d.seconds == pytest.approx(0.65) and d.lead_s == pytest.approx(4.35)


# ------------------------------------------------- (2) the clip reaches back


def test_a_late_onset_now_starts_before_the_first_partial():
    """Example 4's timing: the first partial arrived 2.44 s before the VAD's
    open, so a clip at the open less 0.5 began 1.94 s after it (x -1.94),
    mid-sentence. Now it starts the margin before that partial."""
    b = sp.UtteranceBuffer()
    b.add(_speech(4.0))          # the room, then his first words
    b.note_partial()             # "It should be able to" has arrived
    b.add(_speech(2.44))         # more words; the VAD has not opened
    b.mark_onset()               # it opens late
    b.add(_speech(1.0))
    x = b.first_partial_s()
    assert x == pytest.approx(sp.FIRST_PARTIAL_MARGIN_S)
    assert b.reached_partial is True
    assert b.seconds == pytest.approx(sp.FIRST_PARTIAL_MARGIN_S + 2.44 + 1.0)
    #: Before 746 the clip was the open less 0.5: 1.94 s after the partial.


def test_the_reach_is_bounded_by_the_ring_and_names_a_late_clip():
    b = sp.UtteranceBuffer()
    b.add(_speech(0.3))          # the ring holds only 0.3 s before the partial
    b.note_partial()
    b.add(_speech(3.0))
    b.mark_onset()
    assert b.lead_s == 0.0 and b.first_partial_s() == pytest.approx(0.3)


def test_a_partial_after_the_open_leaves_the_pre_roll_alone():
    """The common case: the partial arrives after the VAD's open, the clip is
    the open less the pre-roll, unchanged by (2)."""
    b = sp.UtteranceBuffer()
    b.add(_speech(5.0))
    b.mark_onset()
    b.add(_speech(0.4))
    b.note_partial()
    b.add(_speech(1.0))
    assert b.reached_partial is False
    assert b.first_partial_s() == pytest.approx(sp.ONSET_PRE_ROLL_S + 0.4)
    #: only the first partial counts, and `take` forgets it.
    b.add(_speech(0.2))
    b.note_partial()
    assert b.first_partial_s() == pytest.approx(sp.ONSET_PRE_ROLL_S + 0.4)
    b.take()
    assert b.first_partial_s() is None and b.pre_roll_used is None


# ------------------------------------------------- (3) the head is not dropped


@pytest.mark.parametrize("when, first, second, x, text, rule", EXAMPLES,
                         ids=[e[0] for e in EXAMPLES])
def test_the_five_examples(when, first, second, x, text, rule):
    res = _run(sp.transcribe(_speech(1.5), first, url="http://x",
                             post=_answer(second), first_partial_s=x))
    assert res.source == sp.SOURCE_SECOND_PASS
    assert (res.text, res.rule) == (text, rule)


def test_the_rules_are_stored_by_these_names():
    assert (sp.RULE_SECOND_LISTEN, sp.RULE_HEAD_KEPT, sp.RULE_SHORT, sp.RULE_CLIP_LATE) == (
        "second_listen", "head_kept", "first_pass_short", "first_pass_clip_late")


def test_see_robot_is_left_to_the_pre_roll():
    """Two different first words: no text rule guesses between them."""
    assert sp.settle("Hey robot.", "See Robot.", first_partial_s=1.07) == (
        "See Robot.", sp.RULE_SECOND_LISTEN)


def test_example_4_stands_whole_on_its_words_too():
    """With the clip no longer late, "The correct." is still 2 words against
    10: fewer than half, so the first pass stands."""
    first = "It should be able to uh reproduce this the brackets."
    assert sp.settle(first, "The correct.", first_partial_s=1.0) == (
        first, sp.RULE_SHORT)


def test_the_live_head_drop_of_12_02t16_12_57z():
    """gx10-1, 12-02T16:12:57Z: the VAD opened 0.628 s before the end of a
    98-character first pass and the second listen's 5 characters replaced
    it. Fewer than half the words: the first pass stands."""
    first = ("Kind of automate it later if we want, so it's probably gonna be a "
             "pretty minimal page. Um. and I'm")
    assert sp.settle(first, "I'm.", first_partial_s=-5.9)[0] == first
    assert sp.settle(first, "I'm.", first_partial_s=None)[1] == sp.RULE_SHORT


@pytest.mark.parametrize("when, first, second, x", GOOD, ids=[g[0] for g in GOOD])
def test_the_second_listen_s_good_corrections_still_stand(when, first, second, x):
    res = _run(sp.transcribe(_speech(2.0), first, url="http://x",
                             post=_answer(second), first_partial_s=x))
    assert (res.text, res.rule) == (second, sp.RULE_SECOND_LISTEN)


def test_a_capitalised_second_listen_takes_the_word_as_he_said_it():
    assert sp.settle("I could put it in your servos.", "Put it in your servos.")[0] == (
        "I could put it in your servos.")


def test_only_the_second_listen_s_own_source_carries_a_rule():
    def late(url, pcm, key, timeout, model, contexts):
        raise OSError("down")
    res = _run(sp.transcribe(_speech(1.0), "Hey robot.", url="http://x", post=late))
    assert res.source == sp.SOURCE_ERROR and res.rule is None


# ------------------------------------------------------- the wiring, end to end


def _session(store: _Store, rows: list) -> VoiceSession:
    async def _json(frame):
        return None

    async def _bytes(data):
        return None

    cfg = VoiceConfig.from_env({"BRAIN_VOICE_SECOND_PASS": "1",
                                "BRAIN_VOICE_SECOND_PASS_DEADLINE_MS": "1000"})
    return VoiceSession(send_json=_json, send_bytes=_bytes, config=cfg,
                        stt_engine=None, tts_engine=None, ledger=rows.append,
                        drive=True, engine=SimpleNamespace(store=store))


@contextlib.contextmanager
def _engine(answer: str):
    real = sp.transcribe

    async def wrapped(pcm, streaming_text, **kw):
        kw["post"] = _answer(answer)
        return await real(pcm, streaming_text, **kw)

    sp.transcribe = wrapped
    try:
        yield
    finally:
        sp.transcribe = real


def test_the_partial_the_setting_and_the_rule_reach_the_row():
    """Example 2 through the production path: the partial event notes the
    clip, the onset reads the console's setting from the engine's store, the
    commit keeps the head and the `turn_marks` row names the rule."""
    rows: list[dict[str, Any]] = []
    store = _Store({sp.PRE_ROLL_KNOB: {"value": 0.8}})
    s = _session(store, rows)
    submitted: list[str] = []

    async def _submit(text, **kw):
        submitted.append(text)

    s.submit_turn = _submit  # type: ignore[assignment]
    buf = s._second_pass_audio
    buf.add(_speech(3.0))
    buf.mark_onset()                    # the production call, no argument
    buf.add(_speech(0.45))
    _run(s._on_stt_event(SttEvent("partial", "I could")))
    buf.add(_speech(1.4))
    s.marks["final"] = time.monotonic()
    with _engine("put it in your servos."):
        _run(s._emit_final("I could put it in your servos.", "pause", False))
    s._finish_turn("final")

    row = [r for r in rows if r.get("event") == "turn_marks"][0]
    assert row[rk.MARKS_STT_SOURCE] == sp.SOURCE_SECOND_PASS
    assert row[rk.MARKS_SECOND_PASS_RULE] == sp.RULE_HEAD_KEPT
    assert row[rk.MARKS_SECOND_PASS_PRE_ROLL_S] == 0.8
    assert row[rk.MARKS_SECOND_PASS_FIRST_PARTIAL_S] == pytest.approx(0.8 + 0.45)
    assert {rk.MARKS_SECOND_PASS_RULE, rk.MARKS_SECOND_PASS_FIRST_PARTIAL_S,
            rk.MARKS_SECOND_PASS_PRE_ROLL_S} <= rk.TURN_MARKS_WRITES
    assert submitted == ["I could put it in your servos."]
