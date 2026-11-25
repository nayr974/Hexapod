"""Brief 629 (1): every spoken reply's emotion span starts from the FELT mood.

What was true: a mood baseline for speech existed (`EmotionSpan.baseline`,
`emotion_tags.py`) and was never used -- every `EmotionSpan()` in the voice
session was built with no mood, so the same sentence sounded the same in a
bright mood and a sour one. Now each reply's span starts from 627's felt mood
(its tag and strength, `mind.mood.voice_mood`); the model's own `[EMOTION:x]`
still overrides it per phrase; and nothing on the reply's path waits: the
mood is read from memory (decision 216), kept current by a view hook on the
mood row's writes, so the span is built with the store CLOSED.

DOUBLES ONLY: a real `Store` under tmp_path, no engine, no TTS, no audio.
"""

from __future__ import annotations

import inspect
import pathlib
import time
from typing import Any

import pytest
from brain.context.emotion_tags import SPAN_SENTENCES, instruct_for
from brain.gateway_voice import session as session_mod
from brain.gateway_voice.config import VoiceConfig
from brain.gateway_voice.session import VoiceSession
from brain.store import Store
from mind.common import write_state

from mind import mood


@pytest.fixture(autouse=True)
def _clear_the_holder():
    yield
    try:
        from brain.context import felt_mood
    except ImportError:
        return
    felt_mood.FELT.clear()


def _write(store: Any, valence: float, arousal: float = 0.6) -> None:
    now = time.time()
    state = mood.fresh_state(now, alone=False)
    state["valence"] = state["slow_valence"] = valence
    state["arousal"] = state["slow_arousal"] = arousal
    mood.derive(state, now)
    state["updated_at"] = now
    write_state(store, mood.STATE, state, writer=mood.WRITER)


def _session() -> VoiceSession:
    async def _json(frame):
        return None

    async def _bytes(data):
        return None

    return VoiceSession(send_json=_json, send_bytes=_bytes, config=VoiceConfig(),
                        stt_engine=None, tts_engine=None, ledger=[].append)


def _span_after_store_closed(tmp_path: pathlib.Path, valence: float):
    from brain.context import felt_mood

    felt_mood.FELT.clear()
    with Store.open(tmp_path / "bench-629.db") as store:
        felt_mood.attach(store)
        _write(store, valence)
    # the store is closed: a span built now reads memory or nothing
    s = _session()
    first = s._span
    s._begin_reply()
    return first, s._span


def test_a_sour_mood_colours_every_reply(tmp_path) -> None:
    first, span = _span_after_store_closed(tmp_path, -0.35)
    tag, strength = mood.voice_mood({"valence": -0.35, "arousal": 0.6})
    assert tag == "angry" and strength >= 0.35
    want = instruct_for(tag, "subtle")
    assert want
    assert first.instruct() == want, "the socket's first span has no mood"
    assert span.instruct() == want, "a driven reply's span has no mood"


def test_a_bright_mood_sounds_bright(tmp_path) -> None:
    _, span = _span_after_store_closed(tmp_path, 0.85)
    tag, _ = mood.voice_mood({"valence": 0.85, "arousal": 0.6})
    assert tag in ("happy", "excited")
    assert span.instruct() == instruct_for(tag, "subtle")


def test_a_neutral_mood_leaves_the_voice_its_own(tmp_path) -> None:
    _, span = _span_after_store_closed(tmp_path, mood.BASE_V)
    assert span.instruct() is None


def test_the_models_own_tag_still_overrides_per_phrase(tmp_path) -> None:
    _, span = _span_after_store_closed(tmp_path, -0.35)
    span.arm("happy")
    assert span.instruct() == instruct_for("happy", "dramatic")
    span.advance(" ".join(["That is lovely."] * SPAN_SENTENCES) + " ")
    assert span.instruct() == instruct_for("angry", "subtle")


def test_no_reply_span_is_built_without_the_mood() -> None:
    src = inspect.getsource(session_mod)
    assert "EmotionSpan()" not in src
    assert src.count("felt_mood.reply_span()") == 3
