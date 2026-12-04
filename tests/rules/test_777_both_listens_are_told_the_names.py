"""BRIEF 777: both listens are told the names (personality.md 2.5).

Ryan, 2026-12-04: "\"Hey Robot\" just came as \"A Robot\"" -- at 04:47:55Z the
second listen returned "A robot?" where the first had "Hey Robot.".

(1) every second-listen request, and every streaming socket's
    `session.update`, carries `speech_contexts`: the robot's forms ("Robot",
    "Hey Robot", "Hi Robot", "Okay Robot") then the display names
    `render_known_people` shows, in its order and under its bound, at the
    console's `hearing.name_boost`;
(2) an empty people store sends the robot's forms only;
(3) a stranger's handle is never a phrase (decision 402: `is_stranger_key`);
(4) `turn_marks` records the phrase count and the boost;
(5) decision 346, Ryan: "let's set it to 0.65s" -- `hearing.pre_roll_s`'s
    code default is 0.65.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import time
from types import SimpleNamespace
from typing import Any

import brain.row_keys as rk
from brain.console import knobs
from brain.context import blocks
from brain.gateway_voice import second_pass as sp
from brain.gateway_voice.config import VoiceConfig
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.stt import NemoSpeechWsEngine

#: Imported softly so that, on the code before this brief, each test fails on
#: its own assertion rather than the whole module failing to collect.
try:
    from brain.gateway_voice import name_boost as nb
except ImportError:  # pragma: no cover - the pre-777 tree
    nb = SimpleNamespace(NAME_BOOST_DEFAULT=None, NAME_BOOST_KNOB="hearing.name_boost",
                         NAME_BOOST_MAX=None, speech_contexts=lambda store: None,
                         name_boost=lambda store: None, PhraseBook=None)

FORMS = ["Robot", "Hey Robot", "Hi Robot", "Okay Robot"]

#: Two named people (one seen, one faceless with a relation) and one stranger
#: record that a store without the 402 nightly may still hold.
PEOPLE: dict[str, Any] = {
    "ryan": {"display": "Ryan", "last_seen": "2026-12-03", "_seq": 526},
    "allison": {"display": "Allison", "last_seen": None, "_seq": 11,
                "faceless": True, "relation": "my partner"},
    "anon cda8c2": {"display": "anon cda8c2", "last_seen": "2026-12-03", "_seq": 900},
    "alec": {"display": "tr:4f2a19", "last_seen": "2026-12-02", "_seq": 3},
}


class _Store:
    def __init__(self, people: dict[str, Any] | None = None,
                 knob_rows: dict[str, Any] | None = None) -> None:
        self.people = people
        self.knob_rows = knob_rows or {}

    def get(self, table, key):
        if table == "state" and key == "mind.people":
            return None if self.people is None else {"json": {"people": self.people}}
        if table == "knobs":
            return self.knob_rows.get(key)
        return None


def _speech(seconds: float) -> bytes:
    return b"\x01\x00" * int(round(seconds * sp.SAMPLE_RATE))


def _session(rows: list, store: _Store) -> VoiceSession:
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
def _engine(answer: str, sent: list):
    real = sp.transcribe

    async def wrapped(pcm, streaming_text, **kw):
        def post(url, pcm, key, timeout, model, contexts):
            sent.append(contexts)
            return answer
        kw["post"] = post
        return await real(pcm, streaming_text, **kw)

    sp.transcribe = wrapped
    try:
        yield
    finally:
        sp.transcribe = real


def _second_listen(store: _Store) -> tuple[list, dict[str, Any]]:
    """One final through the session; what its request carried, and its row."""
    rows: list[dict[str, Any]] = []
    sent: list = []
    s = _session(rows, store)

    async def _submit(text, **kw):
        return None

    s.submit_turn = _submit  # type: ignore[assignment]
    s._second_pass_audio.add(_speech(2.0))
    s.marks["final"] = time.monotonic()
    with _engine("Hey Robot.", sent):
        asyncio.run(s._emit_final("A robot?", "pause", False))
    s._finish_turn("final")
    return sent, [r for r in rows if r.get("event") == "turn_marks"][0]


def _socket(store: _Store) -> dict[str, Any]:
    eng = NemoSpeechWsEngine(url="ws://192.0.2.1:1/v1/realtime",
                             speech_contexts=lambda: nb.speech_contexts(store))
    return eng.session_update()["session"]


# ------------------------------------------------------------------ (1) both


def test_both_requests_carry_the_robot_s_forms_then_the_known_names():
    store = _Store(PEOPLE)
    names = blocks.known_people_names(PEOPLE)
    #: the prelude's names, in its order: the seen one first, the faceless
    #: one after, no relation text, no handle.
    assert names == ["Ryan", "Allison"]
    assert blocks.render_known_people(PEOPLE).startswith(
        '## People I know\nRyan, Allison ("my partner").')
    want = [{"phrases": FORMS + names, "boost": nb.NAME_BOOST_DEFAULT}]

    sent, row = _second_listen(store)
    assert sent == [want], "the second listen's request carries the phrases"
    sess = _socket(store)
    assert sess["speech_contexts"] == want, "the streaming socket's update carries them"
    json.dumps(sess)  # the update is sent as JSON

    #: (4) the row says how many and at what boost.
    assert row[rk.MARKS_NAME_PHRASES] == len(FORMS) + 2
    assert row[rk.MARKS_NAME_BOOST] == nb.NAME_BOOST_DEFAULT
    assert {rk.MARKS_NAME_PHRASES, rk.MARKS_NAME_BOOST} <= rk.TURN_MARKS_WRITES


def test_the_multipart_body_carries_the_field_and_boost_zero_sends_none():
    import urllib.request

    captured: dict[str, bytes] = {}

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"text": "ok"}'

    def fake(req, timeout=None):
        captured["body"] = req.data
        return _Resp()

    real = urllib.request.urlopen
    urllib.request.urlopen = fake
    try:
        ctx = [{"phrases": ["Robot", "Hey Robot"], "boost": 5.0}]
        sp._post("http://192.0.2.1:1/v1/audio/transcriptions", _speech(0.1), None, 1.0, "m", ctx)
        assert (b'name="speech_contexts"\r\n\r\n' + json.dumps(ctx).encode()) in captured["body"]
        sp._post("http://192.0.2.1:1/v1/audio/transcriptions", _speech(0.1), None, 1.0, "m", [])
        assert b"speech_contexts" not in captured["body"]
    finally:
        urllib.request.urlopen = real

    off = _Store(PEOPLE, {nb.NAME_BOOST_KNOB: {"value": 0}})
    assert nb.speech_contexts(off) == []
    assert "speech_contexts" not in _socket(off)
    sent, row = _second_listen(off)
    assert sent == [[]]
    assert row[rk.MARKS_NAME_PHRASES] == 0 and row[rk.MARKS_NAME_BOOST] == 0.0


# ------------------------------------------------------------------ (2) empty


def test_an_empty_people_store_sends_the_robot_s_forms_only():
    for store in (_Store(None), _Store({})):
        want = [{"phrases": FORMS, "boost": nb.NAME_BOOST_DEFAULT}]
        sent, row = _second_listen(store)
        assert sent == [want]
        assert _socket(store)["speech_contexts"] == want
        assert row[rk.MARKS_NAME_PHRASES] == len(FORMS)


# ------------------------------------------------------------------ (3) handle


def test_a_stranger_s_handle_is_never_a_phrase():
    only_strangers = {k: v for k, v in PEOPLE.items() if k in ("anon cda8c2", "alec")}
    store = _Store(PEOPLE)
    phrases = _socket(store)["speech_contexts"][0]["phrases"]
    for handle in ("anon cda8c2", "tr:4f2a19", "alec"):
        assert handle not in phrases
    assert nb.speech_contexts(_Store(only_strangers))[0]["phrases"] == FORMS


# ------------------------------------------------------------------ the list's owner


def test_the_list_is_re_read_when_mind_people_changes():
    class _Stamped(_Store):
        def __init__(self, people):
            super().__init__(people)
            self.updated_at = "t0"
            self.people_reads = 0

        def get(self, table, key):
            if table == "state":
                self.people_reads += 1
            return super().get(table, key)

        def read_sql(self, sql, params=()):
            return [(self.updated_at,)]

    store = _Stamped(dict(PEOPLE))
    book = nb.PhraseBook()
    first = book.phrases(store)
    assert book.phrases(store) == first and store.people_reads == 1, "unchanged: not re-read"
    store.people = {**PEOPLE, "john": {"display": "John", "last_seen": "2026-12-04", "_seq": 1}}
    store.updated_at = "t1"
    assert book.phrases(store) == tuple(FORMS) + ("John", "Ryan", "Allison")
    assert store.people_reads == 2


def test_the_boost_is_a_live_console_setting_on_the_hearing_card():
    spec = knobs.CATALOGUE_BY_NAME[nb.NAME_BOOST_KNOB]
    assert spec.type == "float" and spec.value == nb.NAME_BOOST_DEFAULT
    assert spec.min == 0.0 and not spec.restart_required
    assert nb.NAME_BOOST_KNOB in knobs.READ_BY_THE_GATEWAY
    assert knobs.public({"key": nb.NAME_BOOST_KNOB, "value": 5.0})["live"] is True
    assert nb.name_boost(_Store(None, {nb.NAME_BOOST_KNOB: {"value": 99}})) == nb.NAME_BOOST_MAX
    from pathlib import Path
    html = (Path(__file__).resolve().parents[2] / "console" / "index.html").read_text()
    assert 'knobs: ["hearing.pre_roll_s", "hearing.name_boost"]' in html


# ------------------------------------------------------------------ (5) 0.65


def test_the_pre_roll_default_is_0_65_on_decision_346():
    assert sp.ONSET_PRE_ROLL_S == 0.65
    assert sp.pre_roll_s(None) == 0.65
    assert knobs.CATALOGUE_BY_NAME[sp.PRE_ROLL_KNOB].value == 0.65
    assert knobs.public({"key": sp.PRE_ROLL_KNOB, "value": 0.65})["default"] == 0.65
