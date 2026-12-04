"""The second listen: both texts on the `turn_marks` row, and a 400 ms deadline.

Planning, on Ryan's word (decision 107: rows may carry his words):

(a) every final's `turn_marks` row carries `first_text` (the first, streaming
    listen's final text) and `second_text` (the second listen's returned text,
    `None` when there was none) -- including when a rule (`head_kept`,
    `first_pass_short`) keeps the first listen's words, so the row shows what
    the second listen actually said.
(b) `second_pass.DEADLINE_MS` is 400, up from 250: a second listen that
    answers at 300 ms stands as the second listen, not a timeout.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from types import SimpleNamespace
from typing import Any

import brain.row_keys as rk
from brain.gateway_voice import second_pass as sp
from brain.gateway_voice.config import VoiceConfig
from brain.gateway_voice.session import VoiceSession


def _speech(seconds: float) -> bytes:
    return b"\x01\x00" * int(round(seconds * sp.SAMPLE_RATE))


def _run(coro):
    return asyncio.run(coro)


# ------------------------------------------------------- (b) the 400 ms deadline


def test_a_second_listen_answering_at_300_ms_stands_as_the_second_listen():
    def at_300(url, pcm, key, timeout, model, contexts):
        time.sleep(0.300)
        return "Chopped up cucumber"

    res = _run(sp.transcribe(_speech(1.0), "Stop tap cucumber",
                             url="http://192.0.2.1/x", post=at_300))
    assert res.source == sp.SOURCE_SECOND_PASS, res.source
    assert sp.DEADLINE_MS == 400.0
    assert res.text == "Chopped up cucumber"
    #: And the config's default carries the module's.
    assert VoiceConfig.from_env({}).second_pass_deadline_ms == 400.0


# ------------------------------------------------------- (a) both texts


def test_the_result_keeps_the_second_listen_s_words_when_a_rule_keeps_the_first():
    def answer(text):
        def post(url, pcm, key, timeout, model, contexts):
            return text
        return post

    head = _run(sp.transcribe(_speech(2.0), "I could put it in your servos.",
                              url="http://x", post=answer("put it in your servos."),
                              first_partial_s=0.45))
    assert head.rule == sp.RULE_HEAD_KEPT
    assert head.text == "I could put it in your servos."
    assert head.second_text == "put it in your servos."

    short = _run(sp.transcribe(_speech(2.0), "one two three four five six",
                               url="http://x", post=answer("six")))
    assert short.rule == sp.RULE_SHORT
    assert short.text == "one two three four five six"
    assert short.second_text == "six"

    #: An empty return keeps the first listen; the second's text was "".
    empty = _run(sp.transcribe(_speech(2.0), "Hey robot.", url="http://x",
                               post=answer("")))
    assert empty.source == sp.SOURCE_ERROR and empty.text == "Hey robot."
    assert empty.second_text == ""

    #: No return at all: there was no second text.
    def down(url, pcm, key, timeout, model, contexts):
        raise OSError("down")
    err = _run(sp.transcribe(_speech(2.0), "Hey robot.", url="http://x", post=down))
    assert err.second_text is None


class _Store:
    def get(self, table, key):
        return None


def _session(rows: list) -> VoiceSession:
    async def _json(frame):
        return None

    async def _bytes(data):
        return None

    cfg = VoiceConfig.from_env({"BRAIN_VOICE_SECOND_PASS": "1",
                                "BRAIN_VOICE_SECOND_PASS_DEADLINE_MS": "1000"})
    return VoiceSession(send_json=_json, send_bytes=_bytes, config=cfg,
                        stt_engine=None, tts_engine=None, ledger=rows.append,
                        drive=True, engine=SimpleNamespace(store=_Store()))


@contextlib.contextmanager
def _engine(answer: str):
    real = sp.transcribe

    async def wrapped(pcm, streaming_text, **kw):
        def post(url, pcm, key, timeout, model, contexts):
            return answer
        kw["post"] = post
        return await real(pcm, streaming_text, **kw)

    sp.transcribe = wrapped
    try:
        yield
    finally:
        sp.transcribe = real


def _final_row(first: str, second: str) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    s = _session(rows)

    async def _submit(text, **kw):
        return None

    s.submit_turn = _submit  # type: ignore[assignment]
    s._second_pass_audio.add(_speech(2.0))
    s.marks["final"] = time.monotonic()
    with _engine(second):
        _run(s._emit_final(first, "pause", False))
    s._finish_turn("final")
    return [r for r in rows if r.get("event") == "turn_marks"][0]


def test_a_final_row_carries_both_texts_when_head_kept_keeps_the_first():
    row = _final_row("I could put it in your servos.", "put it in your servos.")
    assert row[rk.MARKS_SECOND_PASS_RULE] == sp.RULE_HEAD_KEPT
    assert row[rk.MARKS_FIRST_TEXT] == "I could put it in your servos."
    assert row[rk.MARKS_SECOND_TEXT] == "put it in your servos."
    assert {rk.MARKS_FIRST_TEXT, rk.MARKS_SECOND_TEXT} <= rk.TURN_MARKS_WRITES


def test_a_final_row_carries_both_texts_when_the_second_listen_stands():
    row = _final_row("Stop tap cucumber", "Chopped up cucumber")
    assert row[rk.MARKS_SECOND_PASS_RULE] == sp.RULE_SECOND_LISTEN
    assert row[rk.MARKS_FIRST_TEXT] == "Stop tap cucumber"
    assert row[rk.MARKS_SECOND_TEXT] == "Chopped up cucumber"
