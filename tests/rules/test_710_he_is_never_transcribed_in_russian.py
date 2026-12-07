"""710: he is never transcribed in Russian.

Ryan: "the transcriber sometimes picks up russian, I thought we were using an
english only STT". The first listen is English only; the SECOND listen is
Parakeet TDT 0.6b v3, which is multilingual and picks the language itself.
Fourteen days of the live session (to 2026-11-30T07:38Z) hold eleven stored
texts with letters outside the Latin script, all Cyrillic, and every one was
the second listen's text written over an English first listen -- "Vichy good
to see you." became "Вичи, катесию.".

The request cannot ask for English on this model: NeMo-Speech.cpp applies a
request's `language` only `if (model_->has_prompt())`, and the live GGUF
carries `asr.rnnt.num_prompts = 0`. So the gateway refuses the answer
instead: a second-listen text with a letter outside the Latin script is not
written over the first listen, the first listen's text stands exactly as on a
missed deadline, and the refusal is counted twice -- a `stt_source` value
with a reason on the turn's `turn_marks` row, and a process counter on
`/health.voice`. An accented Latin letter is Latin and is kept.

Nothing here opens a socket, calls a model or reads the live store.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
import unicodedata
from typing import Any

import pytest
from brain.gateway_voice import second_pass as sp
from brain.gateway_voice.config import VoiceConfig
from brain.gateway_voice.session import VoiceSession
from brain.row_keys import (
    MARKS_SECOND_PASS_CHARS,
    MARKS_SECOND_PASS_MODEL,
    MARKS_SECOND_PASS_REASON,
    MARKS_STREAMING_CHARS,
    MARKS_STT_SOURCE,
)

#: THE LIVE PAIRS, VERBATIM: (first listen, second listen), the first from
#: the brain's `voice: turn ended` line and the second from the `turns` row
#: it became. Eleven in fourteen days; the first listen of `Леты` was empty.
LIVE = [
    ("Blah blah blah whatever I change at ten thousand. Okay.", "Нуга."),
    ("", "Леты"),
    ("When you try.", "Не чая."),
    ("Need to.", "Не чуваю."),
    ("Blah blah blah blah blah.", "Ба ба"),
    ("Vast but you don't succe", "Спасибо секс."),
    ("Robot", "Рома."),
    ("Vichy good to see you.", "Вичи, катесию."),
    ("Richie", "Витя."),
    ("Reggie.", "Причи."),
    ("Richie", "Включи."),
]

#: KEPT: Latin script with what English speech brings with it -- accents
#: precomposed and decomposed, digits, punctuation, symbols, a ligature.
KEPT = [
    "Meet me at the café, José.",
    "A naïve résumé for señor Müller, straße.",
    unicodedata.normalize("NFD", "Crème brûlée at 3:30, ok?"),
    "It's 20°C -- $5, 50% off! ☕",
    "Hey Reachy, good to see you.",
]


def _run(coro):
    return asyncio.run(coro)


def _answer(text: str):
    """A `_post` double with production's signature, positionally."""
    def post(url, pcm, key, timeout, model):
        return text
    return post


def _pcm(seconds: float = 1.0) -> bytes:
    return b"\x01\x00" * int(seconds * sp.SAMPLE_RATE)


@pytest.fixture(autouse=True)
def _fresh_counts():
    sp.REFUSALS.reset()
    yield
    sp.REFUSALS.reset()


# =========================================================================
# 1. THE RULE, ON `transcribe`
# =========================================================================


@pytest.mark.parametrize(("first", "second"), LIVE)
def test_a_cyrillic_second_listen_is_refused_and_the_first_stands(first, second):
    res = _run(sp.transcribe(_pcm(), first, url="http://x", peak_prob=0.96,
                             post=_answer(second)))
    assert res.source == sp.SOURCE_NOT_LATIN
    assert res.reason == sp.REASON_NOT_LATIN
    assert res.text == first
    assert res.used_second_pass is False
    #: As on a missed deadline: a turn of his is never dropped by this.
    assert res.committed_nothing is False
    #: The row can say what was refused without carrying it: its length, the
    #: engine it came from and how long it took.
    assert res.second_pass_chars == len(second)
    assert res.streaming_chars == len(first)
    assert res.model == sp.MODEL
    assert res.latency_ms is not None


@pytest.mark.parametrize("text", KEPT)
def test_an_accented_or_mixed_latin_second_listen_is_kept(text):
    res = _run(sp.transcribe(_pcm(), "something else", url="http://x",
                             peak_prob=0.96, post=_answer(text)))
    assert res.source == sp.SOURCE_SECOND_PASS
    assert res.text == text
    assert res.reason is None


def test_one_letter_outside_the_latin_script_is_enough():
    """A Latin sentence with one Cyrillic word is still not his English."""
    res = _run(sp.transcribe(_pcm(), "Hey Reachy, good to see you.",
                             url="http://x", peak_prob=0.96,
                             post=_answer("Hey Вичи, good to see you.")))
    assert res.source == sp.SOURCE_NOT_LATIN
    assert res.text == "Hey Reachy, good to see you."


def test_the_script_test_judges_letters_only():
    assert sp.non_latin_letters("Вичи, катесию.") == "Вичикатесию"
    assert sp.non_latin_letters("café 3:30 ☕ -- ok") == ""
    assert sp.non_latin_letters("Ελλάδα") == "Ελλάδα"
    assert sp.non_latin_letters("") == ""


def test_the_refusal_names_no_text_in_the_log(caplog):
    caplog.set_level("INFO", logger=sp.__name__)
    _run(sp.transcribe(_pcm(), "Vichy good to see you.", url="http://x",
                       peak_prob=0.96, post=_answer("Вичи, катесию.")))
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert "refused" in logged
    assert "Вичи" not in logged and "Vichy" not in logged


# =========================================================================
# 2. THROUGH THE GATEWAY: the turn proceeds, the row and the counter say why
# =========================================================================


def _session(**kw: Any) -> VoiceSession:
    async def _json(frame):
        return None

    async def _bytes(data):
        return None

    cfg = VoiceConfig.from_env({
        "BRAIN_VOICE_SECOND_PASS": "1",
        "BRAIN_VOICE_SECOND_PASS_DEADLINE_MS": "1000",
    })
    return VoiceSession(send_json=_json, send_bytes=_bytes, config=cfg,
                        stt_engine=None, tts_engine=None, **kw)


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


def _capture(s: VoiceSession, first: str, answer: str) -> None:
    s._second_pass_audio.add(_pcm(1.7))
    for _ in range(50):
        s._second_pass_audio.note_vad(0.96)
    s.marks["final"] = time.monotonic()
    with _engine(answer):
        _run(s._emit_final(first, "pause", False))


def test_a_refused_second_listen_is_counted_and_the_turn_proceeds():
    rows: list[dict[str, Any]] = []
    s = _session(ledger=rows.append, drive=True)
    submitted: list[str] = []

    async def _submit(text, **kw):
        submitted.append(text)

    s.submit_turn = _submit  # type: ignore[assignment]
    _capture(s, "Vichy good to see you.", "Вичи, катесию.")
    #: The turn went on, with the first listen's words.
    assert submitted == ["Vichy good to see you."]
    s._finish_turn("final")

    marks = [r for r in rows if r.get("event") == "turn_marks"]
    assert len(marks) == 1
    row = marks[0]
    assert row[MARKS_STT_SOURCE] == sp.SOURCE_NOT_LATIN
    assert row[MARKS_SECOND_PASS_REASON] == sp.REASON_NOT_LATIN
    assert row[MARKS_STREAMING_CHARS] == 22
    assert row[MARKS_SECOND_PASS_CHARS] == 14
    #: BRIEF 883 (decision 376): the config's default engine is the candidate
    assert row[MARKS_SECOND_PASS_MODEL] == sp.CANDIDATE_MODEL
    #: Both texts on the row since 2026-12-03 (decision 107): the refused
    #: answer is the second listen's own words, the first listen's stood.
    assert row["first_text"] == "Vichy good to see you."
    assert row["second_text"] == "Вичи, катесию."
    assert sp.REFUSALS.snapshot() == {sp.HEALTH_KEY: 1}


def test_a_kept_second_listen_is_not_counted():
    s = _session(drive=True)
    submitted: list[str] = []

    async def _submit(text, **kw):
        submitted.append(text)

    s.submit_turn = _submit  # type: ignore[assignment]
    _capture(s, "meet me at the cafe", "Meet me at the café.")
    assert submitted == ["Meet me at the café."]
    assert sp.REFUSALS.snapshot() == {sp.HEALTH_KEY: 0}


def test_health_voice_carries_the_refusal_count():
    import tests.test_health_social_block as hs

    sp.REFUSALS.note()
    sp.REFUSALS.note()
    assert hs._brain().health()["voice"][sp.HEALTH_KEY] == 2
