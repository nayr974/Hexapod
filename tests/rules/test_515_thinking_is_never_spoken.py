"""Brief 515: the robot never says its thinking aloud (decision 193).

Ryan, 2026-11-17 02:14Z: "the robot often exhibits <think> block behavior and
voices its thoughts out loud." Step 0 over his last 200 voice turns found the
untagged form only (two spoken replies, verbatim below); every other form the
brief names is held here too. Each test drives the real `RunEngine` with a
scripted gateway and asserts on what the speaker was handed (the
`assistant_delta` frames the clause cutter reads), the `turns` row and the
history rendered from it.
"""

from __future__ import annotations

import pytest
from brain.context.history import SessionHistory
from brain.gateway import TextDelta, UsageDelta
from brain.store import Store
from brain.turn import ManualClock, SpeechProgress, Turn
from brain.turn.states import INNER_LIFE_TRIGGER
from brain.turn.think_filter import THINKING_EVENT, ThinkFilter

from .test_decode_pacing import BurstGateway, hold
from .test_decode_pacing import make_engine as make_paced_engine
from .test_run_engine import ScriptedGateway, make_engine, settle

pytestmark = pytest.mark.asyncio


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)

#: Step 0's two, as spoken (gx10-1 `turns`, session `reachy`).
CRISIS = ('Ryan says "Crisis over" then "Yeah." — casual, closing the loop on '
          "his earlier hand-on-forehead moment. I should respond briefly and "
          "naturally without re-asking anything or restating what he said. "
          "Short, warm, done.")
QUIET = ("He's just said this out loud, and he's looking at me. A short, warm, "
         "human reply that takes what he said and turns it back a little. "
         "I could ask how his")


def chunks(text: str, size: int = 5) -> list[TextDelta]:
    return [TextDelta(text=text[i:i + size]) for i in range(0, len(text), size)]


def _assistant_text(store) -> str:
    rows = store.query("turns", where={"role": "assistant"}, order="id asc")
    return rows[-1]["text"]


def _thinking_rows(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": "gateway"},
                                           order="id asc")
            if r["json"].get("event") == THINKING_EVENT]


async def _one(store, clock, deltas, *, trigger="voice"):
    engine, sink = make_engine(store, ScriptedGateway(deltas), clock)
    await engine.submit(Turn(text="hello", trigger=trigger))
    await settle(engine)
    return sink


# --------------------------------------------------------------------------
# each form of step 0 (and the rest the brief names) speaks no thinking
# --------------------------------------------------------------------------

FORMS = [
    ("untagged: crisis", chunks(CRISIS), "", "untagged"),
    ("untagged: quiet", chunks(QUIET), "", "untagged"),
    ("tag pair", chunks("<think>He wants a song. Keep it short.</think>Sure, one song."),
     "Sure, one song.", "tag_pair"),
    ("tag pair mid-reply", chunks("Okay then, <think>pick jazz</think>here is jazz."),
     "Okay then, here is jazz.", "tag_pair"),
    ("unclosed", chunks("<think>He is asking about the weather, so"), "", "unclosed"),
    #: BRIEF prefix: a head still HELD when the tag arrives (an obligation
    #: head, under 12 words); one past its decision point is spoken.
    ("close tag alone", [TextDelta(text="I need to plan the answer.</think>"),
                         TextDelta(text="It is sunny.")], "It is sunny.", "close_only"),
    ("thinking prefix", chunks("Thinking: he wants the time. It is noon."), "", "prefix"),
    ("okay so the user", chunks("Okay, so the user wants music. I'll play some."), "",
     "untagged"),
]


@pytest.mark.parametrize("name,deltas,spoken,form", FORMS, ids=[f[0] for f in FORMS])
async def test_each_form_speaks_no_thinking(store, clock, name, deltas, spoken, form):
    sink = await _one(store, clock, deltas)
    assert sink.reply() == spoken
    assert _assistant_text(store) == spoken, "the turns row holds the spoken words only"
    (row,) = _thinking_rows(store)
    assert form in row["forms"]
    assert row["thinking_chars"] > 0 and row["thinking"], "kept for the console"


async def test_a_tag_split_across_two_chunks(store, clock):
    sink = await _one(store, clock, [
        TextDelta(text="Sure. <thi"), TextDelta(text="nk>do not say this</th"),
        TextDelta(text="ink> Here it is.")])
    assert sink.reply() == "Sure.  Here it is."
    assert "think" not in sink.reply() and "say this" not in sink.reply()


async def test_an_unclosed_span_speaks_nothing(store, clock):
    sink = await _one(store, clock, chunks("<think>the whole reply is thought and never"))
    assert sink.of("assistant_delta") == []
    assert sink.terminals()[0]["state"] == "silent"


# --------------------------------------------------------------------------
# a reply with no thinking is byte-identical
# --------------------------------------------------------------------------

CLEAN = [
    ["Hi ", "there"],
    ["one ", "two ", "three"],
    ["I don't have that one, sorry. ", "Want another?"],
    ["Okay, sure thing. ", "Done."],
    ["[EMOTION:happy] Ryan, ", "that is great news!"],
    ["He's a good dog, ", "isn't he?"],
    ["3 < 4 and 5 > 2, ", "so yes."],
]


@pytest.mark.parametrize("parts", CLEAN, ids=["|".join(p)[:24] for p in CLEAN])
async def test_a_reply_with_no_thinking_is_byte_identical(store, clock, parts):
    sink = await _one(store, clock, [TextDelta(text=p) for p in parts])
    assert sink.reply() == "".join(parts)
    assert _assistant_text(store) == "".join(parts)
    assert _thinking_rows(store) == []


async def test_an_ordinary_first_word_leaves_at_once(store, clock):
    """Not held: the frames are the deltas, one for one."""
    sink = await _one(store, clock, [TextDelta(text="Sure "), TextDelta(text="thing.")])
    assert [d["text"] for d in sink.of("assistant_delta")] == ["Sure ", "thing."]


# --------------------------------------------------------------------------
# the history a later turn sees holds the spoken words only
# --------------------------------------------------------------------------


async def test_the_history_holds_the_spoken_words_only(store, clock):
    engine, _ = make_engine(store, ScriptedGateway(chunks(
        "<think>He wants to know if I slept.</think>I slept fine, thanks.")), clock)
    await engine.submit(Turn(text="did you sleep", session_id="s515"))
    await settle(engine)
    rows = store.query("turns", where={"session_id": "s515"}, order="id asc")
    history = SessionHistory("s515", block=32)
    history.append_rows(rows)
    text = history.lines_text()
    assert "I slept fine, thanks." in text
    assert "wants to know" not in text and "think>" not in text


# --------------------------------------------------------------------------
# the live path: first_clause_hold
# --------------------------------------------------------------------------


async def test_the_hold_path_speaks_no_untagged_thinking(store, clock):
    gateway = BurstGateway([(QUIET, 40), ("Quiet is nice. What are you up to?", 40)])
    progress = SpeechProgress()
    engine, sink = make_paced_engine(store, gateway, clock, progress=progress,
                                     pacing=hold(burst_tokens=40, hold_max_s=4.0),
                                     max_tokens=80)
    await engine.submit(Turn(text="Quiet so far.", session_id="reachy"))
    await settle(engine)
    clock.advance(5.0)
    await settle(engine)
    assert "looking at me" not in sink.reply() and "short, warm" not in sink.reply()
    assert "He's just said" not in _assistant_text(store)


# --------------------------------------------------------------------------
# what is NOT changed
# --------------------------------------------------------------------------


async def test_an_inner_life_pass_is_not_filtered(store, clock):
    sink = await _one(store, clock, chunks(QUIET), trigger=INNER_LIFE_TRIGGER)
    assert _assistant_text(store) == QUIET
    assert sink.reply() == QUIET
    assert _thinking_rows(store) == []


async def test_usage_only_is_still_silent(store, clock):
    sink = await _one(store, clock, [UsageDelta(None, None, None)])
    assert sink.of("assistant_delta") == []


async def test_the_filter_alone_on_the_step0_shapes() -> None:
    for text in (CRISIS, QUIET):
        f = ThinkFilter()
        out = "".join(f.feed(c.text) for c in chunks(text, 3)) + f.flush()
        assert out == ""
        assert f.thinking_text == text
