"""BRIEF 897 (a): WHEN IT CHOOSES SILENCE, IT IS SILENT (personality.md 3.6).

At 2026-12-08 16:25Z the words job answered "I stay silent here -- the note
is about his audio preferences, not what's going on, and the room's
mid-meeting." Not being the STAY_SILENT token it was read as words, withheld
as `third_person`, asked again ("I say it now, to him ..."), and the retry
spoke. Now the answer carries its choice as a field apart from its words: a
head line `SAY:` (then the line), `STAY_SILENT`, `FIRST:` or `INSTEAD: <n>`.
An answer with no choice (`unchosen`) cannot be read as a line to him: it
ends the submit with no retry, and its want is kept as a refusal keeps it;
so is a choice of silence. A retry after a withheld line is asked the same
whole question with silence offered as equally, never "say it another way".
No phrase list for "I stay silent".

Each test was seen RED on 76a9d6c9c unless its docstring says it pins what
is unchanged.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.social import l4
from brain.social import perform as perform_mod
from brain.store import Store
from brain.turn.gates import RemarkHold

from tests.rules import test_316_a_ritual_is_claimed_and_honoured as t316
from tests.rules.test_690_a_remark_it_decided_to_make_is_heard import (
    GOOD,
    SESSION,
    _Engine,
    _HoldEngine,
    l4_rows,
    words,
)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


#: The 16:25Z answer, verbatim.
ANSWER_1625 = ("I stay silent here — the note is about his audio preferences, "
               "not what's going on, and the room's mid-meeting.")
#: A line that chose to speak and narrates its checking: withheld, retried.
NARRATING = "SAY:\nLet me take a look at the Ichiko Aoba track I found."


def test_the_1625_answer_verbatim_is_not_spoken_and_not_retried(store):
    engine = _HoldEngine(store, [("FINAL", ANSWER_1625), ("FINAL", "SAY: " + GOOD)])
    out = words(store, engine)
    assert len(engine.turns) == 1, "the answer with no choice was asked again"
    assert out["outcome"] != "spoken" and not out.get("text"), out
    assert out["unspeakable"] == l4.UNSPEAKABLE_UNCHOSEN, out
    assert out["outcome"] in l4.WANT_KEPT, "its want is not kept as a refusal keeps it"
    row = l4_rows(store)[-1]
    assert row["retried"] is False and row["charged"] is False, row


def test_a_retry_prompt_offers_silence_as_equally(store):
    engine = _HoldEngine(store, [("FINAL", NARRATING), ("FINAL", "STAY_SILENT")])
    out = words(store, engine)
    assert len(engine.turns) == 2, "a withheld line that chose to speak is asked once more"
    first, again = engine.turns[0].system_context, engine.turns[1].system_context
    assert again.startswith(first), "the retry is not the same whole question"
    retry = again[len(first):]
    assert "STAY_SILENT" in retry and "as good an answer" in retry, retry
    assert "I say it now" not in retry, "the retry asks it to say it another way"
    assert out["outcome"] == "silent", out


def test_a_real_line_with_its_choice_set_to_speak_is_spoken_as_now(store):
    """Pins what is unchanged: green before 897 too (`SAY:` was already a
    stripped cue); the frame test below is the red one."""
    engine = _HoldEngine(store, [("FINAL", "SAY:\n" + GOOD)])
    out = words(store, engine)
    assert len(engine.turns) == 1
    assert out["outcome"] == "spoken" and out["text"] == GOOD, out
    hold = RemarkHold(speak=l4.speakable, check=l4.check_run)
    hold.run_id = "r897-unnoted"
    hold.feed("SAY: " + GOOD)
    assert hold.flush() == (GOOD, False)


def test_the_frame_asks_for_the_choice_on_a_line_of_its_own():
    assert "SAY:" in l4.WORDS_FRAME and "line of its own" in l4.WORDS_FRAME
    assert "STAY_SILENT" in l4.WORDS_FRAME and "INSTEAD: <n>" in l4.WORDS_FRAME


def test_first_and_instead_still_parse():
    """Pins what is unchanged (green before 897 too), and a `FIRST:` line is
    a choice, never `unchosen`."""
    assert l4.parse_words("INSTEAD: 2") == ("instead", 2)
    assert l4.parse_words("STAY_SILENT") == ("stay_silent", None)
    l4._note_context("r897-first", {"subject": "the red mug", "note": "the red mug",
                                    "why": "", "cause": "", "who": "id:Ryan"})
    hold = RemarkHold(speak=l4.speakable, check=l4.check_run)
    hold.run_id = "r897-first"
    hold.feed("FIRST: Have you got a moment?")
    assert hold.flush() == ("Have you got a moment?", False)
    from brain.turn.gates import first_cued

    assert first_cued("r897-first")
    assert l4._forget_run("r897-first") == ""


def test_a_choice_of_silence_keeps_its_want(store):
    """A ritual's line answered STAY_SILENT: no day skipped, the item still
    offered, as a refusal leaves it. RED before 897: silence spent it."""
    seeded = t316.seed_beats(store)
    key = t316.roster_key(label="Ryan")
    t316.person_row(store, key, label="Ryan")
    at = t316.in_window(seeded)
    item = t316.ritual_item(store, seeded, now=at)
    result = asyncio.run(perform_mod.perform(
        t316.decision_for(item), store=store,
        engine=_Engine(store, [("FINAL", "STAY_SILENT")]),
        speech_enabled=True, rest_factor=0.0, tts_ok=lambda: True, session_id=SESSION,
        present=[key], now=at))
    assert result["performed"] is False and result["outcome"] == "silent", result
    after = t316.beat(store)
    assert after["skip_recent"] == 0 and after["last_fired"] is None, after
    assert t316.on_agenda(store, item)
