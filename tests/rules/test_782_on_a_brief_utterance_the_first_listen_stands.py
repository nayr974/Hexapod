"""BRIEF 782 (personality.md 2.5): on a brief utterance the first listen stands.

Planning, 2026-12-04, on his live pairs: where the two listens differ in words
on a brief turn, the FIRST listen is the right or nearer one every time it can
be told, and the second is right in none; on the long turns the second is the
better one. So `second_pass.settle` has one more rule, `first_pass_brief`:
when the utterance's voiced span (the gateway VAD's own, kept by the
endpointer as `last_voiced_s`) is at or under `hearing.first_stands_under_s`
(a console setting on the Hearing card, default 1.2 s, 0 ends the rule,
refused as 400 at the API) AND the two listens differ in words
(`readings.bare_words`), the first listen's text stands and the row names the
rule. Equal words leave the second's text (its punctuation is the better); an
empty first listen never stands by it. 779's note then carries the second
listen as the other reading.

Each pair is (first listen, second listen, voiced seconds), from his live
turns as planning gave them. Every arm here was seen RED on origin/main
ff0c1c4c4; the names it needs are read by `getattr`, so on that tree each arm
fails by assertion and not by import (the long turn's by `settle` taking no
span).
"""

from __future__ import annotations

import asyncio
import pathlib
import re
import time
from types import SimpleNamespace
from typing import Any

import brain.row_keys as rk
import pytest
from brain.console import EventBus, knobs, mount_console
from brain.context import blocks
from brain.gateway_voice import second_pass as sp
from brain.gateway_voice.config import VoiceConfig
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.turn_end import TurnEndpointer
from brain.gateway_voice.vad import VadEvent
from brain.store import Store
from brain.turn import ManualClock
from brain.turn.readings import READINGS
from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO = pathlib.Path(__file__).resolve().parents[2]
#: Literals, so an arm fails by assertion and not by a missing name on main.
RULE = "first_pass_brief"
KNOB = "hearing.first_stands_under_s"
TOKEN = "console-token-for-the-782-tests"

#: The five brief pairs: the first listen is the nearer one on each.
BRIEF = [
    ("Hey Robot.", "A robot?", 0.80),
    ("Sleepy", "Slippy.", 0.83),
    ("Oh. Okay.", "Okay.", 0.51),
    ("The fridge.", "The French.", 0.93),
    ("The friends", "Left main short.", 0.96),
]
#: A long turn: the second stands.
LONG = ("Why don't you put on the distillers? Then",
        "Why don't you put on the distillers then?", 2.11)
#: Brief, but the words are equal: the second stands (its punctuation).
EQUAL = ("Robot", "Robot.", 0.70)


def _speech(seconds: float) -> bytes:
    return b"\x01\x00" * int(round(seconds * sp.SAMPLE_RATE))


def _answer(text: str):
    def post(url, pcm, key, timeout, model):
        return text
    return post


def _settle(first: str, second: str, voiced: float | None, **kw: Any) -> tuple[str, str]:
    """`settle` with the voiced span, or the pre-782 call when it takes none
    (main: a TypeError there is the defect, so it is reported as the old
    answer and the arm fails on its assertion)."""
    try:
        return sp.settle(first, second, voiced_s=voiced, **kw)
    except TypeError:
        return sp.settle(first, second)


# --------------------------------------------------------------- the rule


@pytest.mark.parametrize("first, second, voiced", BRIEF, ids=[b[0] for b in BRIEF])
def test_the_five_brief_pairs_give_the_first_listen(first, second, voiced):
    assert _settle(first, second, voiced) == (first, RULE)
    assert getattr(sp, "RULE_FIRST_BRIEF", None) == RULE


@pytest.mark.parametrize("first, second, voiced", BRIEF, ids=[b[0] for b in BRIEF])
def test_through_transcribe_the_row_names_the_rule(first, second, voiced):
    kw = {"voiced_s": voiced} if "voiced_s" in sp.transcribe.__code__.co_varnames else {}
    res = asyncio.run(sp.transcribe(_speech(1.0), first, url="http://x",
                                    post=_answer(second), first_partial_s=0.3, **kw))
    assert res.source == sp.SOURCE_SECOND_PASS
    assert (res.text, res.rule, res.second_text) == (first, RULE, second)


def test_the_long_turn_gives_the_second():
    """Called with the span itself: on main `settle` takes none (TypeError)."""
    first, second, voiced = LONG
    assert sp.settle(first, second, voiced_s=voiced) == (second, sp.RULE_SECOND_LISTEN)
    #: Its words are equal too ("? Then" / " then?"): under any setting the
    #: second's punctuation stands.
    assert sp.settle(first, second, voiced_s=voiced, first_stands_under_s=2.2) == (
        second, sp.RULE_SECOND_LISTEN)
    #: Not vacuous: a brief pair over the setting gives the second.
    assert sp.settle("The fridge.", "The French.", voiced_s=1.5) == (
        "The French.", sp.RULE_SECOND_LISTEN)


def test_equal_words_give_the_second():
    first, second, voiced = EQUAL
    assert _settle(first, second, voiced) == (second, sp.RULE_SECOND_LISTEN)
    #: Not vacuous: one word different and it is the first's.
    assert _settle("Robots", second, voiced) == ("Robots", RULE)


def test_the_setting_at_zero_ends_the_rule():
    for first, second, voiced in [*BRIEF, LONG, EQUAL]:
        got = _settle(first, second, voiced, first_stands_under_s=0.0)
        assert got == sp.settle(first, second), (first, got)
        assert got[1] != RULE
    #: The four whose words share no tail give the second listen's text; "Oh.
    #: Okay." against "Okay." is 746's `head_kept` as before 782.
    for first, second, voiced in BRIEF:
        got = _settle(first, second, voiced, first_stands_under_s=0.0)
        if first != "Oh. Okay.":
            assert got == (second, sp.RULE_SECOND_LISTEN)
    #: And it is on: the default is 1.2 s and the edge is inside.
    assert getattr(sp, "FIRST_STANDS_UNDER_S", None) == 1.2
    assert _settle("Sleepy", "Slippy.", 1.2) == ("Sleepy", RULE)
    assert _settle("Sleepy", "Slippy.", 1.21)[1] != RULE


def test_an_empty_first_listen_or_no_span_never_stands_by_it():
    for first in ("", "  ", "...", None):
        got = _settle(first or "", "Hey robot.", 0.5)
        assert got[1] != RULE, first
    #: No voiced span measured: no rule.
    assert _settle("Sleepy", "Slippy.", None) == ("Slippy.", sp.RULE_SECOND_LISTEN)
    #: The rule is named, for the change to be told.
    assert _settle("Sleepy", "Slippy.", 0.83) == ("Sleepy", RULE)


# --------------------------------------------------------- the voiced span


def test_the_endpointer_keeps_the_vad_s_voiced_span_past_its_reset():
    """The span the gateway's VAD holds at its `speech_end` (`_voiced_s`),
    still readable after `_emit` reset the turn; none with the VAD still open
    at the emit."""
    finals: list[tuple[str, str, bool]] = []
    ep = TurnEndpointer(send_commit=lambda: None,
                        emit_final=lambda t, r, j: finals.append((t, r, j)),
                        clock=ManualClock(1000.0))
    ep.audio_s = 3.0
    ep._on_vad(VadEvent("speech_start", 3.0))
    ep.audio_s = 3.0 + 0.93
    ep._on_vad(VadEvent("speech_end", 3.93, silence_s=0.35))
    ep.client_commit() if hasattr(ep, "client_commit") else None
    if not ep.committing:
        ep._finalize("test")
    ep.note_engine_final("The fridge.")
    assert finals and finals[0][0] == "The fridge."
    assert getattr(ep, "last_voiced_s", None) == pytest.approx(0.93)
    #: The next turn's VAD opens and the emit comes with it still open: none.
    ep.audio_s = 10.0
    ep._on_vad(VadEvent("speech_start", 10.0))
    ep.audio_s = 22.0
    ep._finalize("max_speech")
    ep.note_engine_final("a long one")
    assert len(finals) == 2
    assert getattr(ep, "last_voiced_s", "missing") is None


# ---------------------------------------------- the session, the row, the note


def _session(store: Any, rows: list) -> VoiceSession:
    async def _json(frame):
        return None

    async def _bytes(data):
        return None

    cfg = VoiceConfig.from_env({"BRAIN_VOICE_SECOND_PASS": "1",
                                "BRAIN_VOICE_SECOND_PASS_DEADLINE_MS": "1000"})
    return VoiceSession(send_json=_json, send_bytes=_bytes, config=cfg,
                        stt_engine=None, tts_engine=None, ledger=rows.append,
                        drive=True, engine=SimpleNamespace(store=store))


class _Store:
    def __init__(self, rows: dict[str, Any] | None = None):
        self.rows = rows or {}

    def get(self, table, key):
        return self.rows.get(key)


def _commit(first: str, second: str, voiced: float, store: _Store | None = None
            ) -> tuple[dict[str, Any], str | None, list[str]]:
    """One utterance through the production commit: the endpointer holds its
    voiced span, the second listen answers `second`; the `turn_marks` row, the
    note 779's tail takes, and what was submitted."""
    READINGS.clear()
    rows: list[dict[str, Any]] = []
    s = _session(store or _Store(), rows)
    submitted: list[str] = []

    async def _submit(text, **kw):
        submitted.append(text)

    s.submit_turn = _submit  # type: ignore[assignment]
    s.endpointer.last_voiced_s = voiced
    buf = s._second_pass_audio
    buf.add(_speech(3.0))
    buf.mark_onset()
    buf.add(_speech(voiced))
    s.marks["final"] = time.monotonic()
    real = sp.transcribe

    async def wrapped(pcm, streaming_text, **kw):
        kw["post"] = _answer(second)
        return await real(pcm, streaming_text, **kw)

    sp.transcribe = wrapped
    try:
        asyncio.run(s._emit_final(first, "pause", False))
    finally:
        sp.transcribe = real
    s._finish_turn("final")
    row = [r for r in rows if r.get("event") == "turn_marks"][0]
    stood = submitted[0] if submitted else None
    other = READINGS.take(s.session_id, stood) if stood else None
    return row, other, submitted


def test_the_tail_carries_the_other_reading_in_both_directions():
    """A brief turn: the first listen's text is his turn's, the row names
    `first_pass_brief`, and the other reading 779's tail carries is the
    SECOND listen's. Over the setting (the same words at 1.5 s voiced) the
    second listen stands and the tail carries the FIRST; the distillers
    turn's words are equal, so it carries none."""
    row, other, submitted = _commit("The fridge.", "The French.", 0.93)
    assert submitted == ["The fridge."]
    assert row[rk.MARKS_SECOND_PASS_RULE] == RULE
    assert (row[rk.MARKS_FIRST_TEXT], row[rk.MARKS_SECOND_TEXT]) == (
        "The fridge.", "The French.")
    assert other == "The French."
    assert blocks.render_other_reading(other) == 'My other listen heard: "The French."'

    row, other, submitted = _commit("The fridge.", "The French.", 1.5)
    assert submitted == ["The French."]
    assert row[rk.MARKS_SECOND_PASS_RULE] == sp.RULE_SECOND_LISTEN
    assert other == "The fridge."
    first, second, voiced = LONG
    row, other, submitted = _commit(first, second, voiced)
    assert submitted == [second] and other is None


def test_the_console_setting_is_read_at_the_commit():
    """The setting at 0 from the engine's store: the second listen stands on
    the same brief turn, and the tail carries the first."""
    row, other, submitted = _commit("The fridge.", "The French.", 0.93,
                                    _Store({KNOB: {"value": 0}}))
    assert submitted == ["The French."]
    assert row[rk.MARKS_SECOND_PASS_RULE] == sp.RULE_SECOND_LISTEN
    assert other == "The fridge."
    #: Read and bounded; the default with no store, no row or a bad one.
    read = getattr(sp, "first_stands_under_s", None)
    assert callable(read)
    assert read(None) == 1.2 and read(_Store()) == 1.2
    assert read(_Store({KNOB: {"value": 0.6}})) == 0.6
    assert read(_Store({KNOB: {"value": "x"}})) == 1.2


# ---------------------------------------------------------- the knob's home


def test_the_setting_is_a_live_knob_on_the_hearing_card():
    spec = knobs.CATALOGUE_BY_NAME.get(KNOB)
    assert spec is not None, "no hearing.first_stands_under_s knob"
    assert spec.type == "float" and spec.value == 1.2 and not spec.restart_required
    assert spec.min == 0.0 and spec.max >= 2.11
    assert KNOB in knobs.READ_BY_THE_GATEWAY
    shown = knobs.public({"key": KNOB, "value": 1.2})
    assert shown["live"] is True and shown["default"] == 1.2
    html = (REPO / "console" / "index.html").read_text("utf-8")
    card = html.split('["Hearing", Object.assign(', 1)[1].split("gload:", 1)[0]
    names = re.findall(r'"([a-z_]+\.[a-z_]+)"', card.split("knobs:", 1)[1])
    assert KNOB in names and "hearing.pre_roll_s" in names


@pytest.fixture
def client(tmp_path) -> TestClient:
    with Store.open(tmp_path / "hexapod.db") as store:
        app = FastAPI()
        static = tmp_path / "console"
        static.mkdir(parents=True, exist_ok=True)
        (static / "index.html").write_text("<h1>not built here</h1>", encoding="utf-8")
        api = mount_console(app, store=store, bus=EventBus(), token=TOKEN,
                            session_id="reachy", static_dir=static,
                            brain=SimpleNamespace())
        assert api is not None
        yield TestClient(app)


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


@pytest.mark.parametrize("bad", [-0.1, 99, "soon", True, None, [1.0]])
def test_a_bad_value_is_refused_400_and_nothing_is_stored(client, bad):
    r = client.put(f"/api/knobs/{KNOB}", headers=_auth(), json={"value": bad})
    assert r.status_code == 400, (r.status_code, r.text)
    listed = {k["key"]: k for k in client.get("/api/knobs", headers=_auth()).json()["knobs"]}
    assert listed[KNOB]["value"] == 1.2


def test_a_good_value_and_zero_are_stored_and_live(client):
    for value in (0.9, 0.0, 1.2):
        r = client.put(f"/api/knobs/{KNOB}", headers=_auth(), json={"value": value})
        assert r.status_code == 200, r.text
        listed = {k["key"]: k for k in
                  client.get("/api/knobs", headers=_auth()).json()["knobs"]}
        assert listed[KNOB]["value"] == value and listed[KNOB]["live"] is True
