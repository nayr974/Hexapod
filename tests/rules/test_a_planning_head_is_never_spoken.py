"""A planning head is never spoken (515, 670; the 2026-11-29 21:15Z leak).

Ryan, 2026-11-29: "the robot has started responding as a thinking block
again". Run `r049efd8a0dd0` (gx10-1 `turns` 46165, 21:15:06Z) spoke all five
clauses, 25.9 s of audio, of the reply below. Its path: the pause's ADOPTED
speculation (672/683, `_spec.Replay`), one request (680), no tool lap. The
filter saw every delta and let the head go: it was decided at its first comma
("Ryan's just testing whether I'm listening,", six words), whose verb
"testing" is no speech verb, and the plan ("so I'll keep it short") came
after the decision. A head whose subject is the listener is now held as an
obligation head is (12 words, 160 chars or the stream's end) and the listener
narrated plus the robot planning its own reply is thinking.
"""

from __future__ import annotations

import pytest
from brain.gateway import TextDelta
from brain.turn.pacing import MODE_FIRST_CLAUSE_HOLD, PacingConfig, SpeechProgress
from brain.turn.states import PRESENCE_TRIGGER, SOCIAL_TRIGGER
from brain.turn.think_filter import ThinkFilter, is_reasoning_head

from tests.rules.test_672_the_reply_starts_while_it_waits import (
    WORDS,
    Gateway,
    deltas_of,
    engine_for,
    his,
    sent,
    store,  # noqa: F401 - the fixture
)

#: Verbatim, gx10-1 `turns` 46165.
LEAK = ("Ryan's just testing whether I'm listening, so I'll keep it short and playful. "
        "There's a little moment where he looked my way and I made a sound, which fits "
        "the vibe. I'll riff on the \"when you want a robot\" line, keep it to one "
        "sentence, and stay warm without asking a question since he's just bantering. "
        "Maybe I'll nudge about what he's working on at the desk since that's a natural "
        "opening.[EMOTION:happy] Then you say \"good robot\" and I do the rest.")


#: The same shape, spoken the same day (gx10-1 `turns`, 06:53:35Z run
#: rcf0dbccc5f17 and 20:58:34Z run rc823f8aec7d0).
ARRIVAL = ("Ryan's been here the whole time, this isn't an arrival \u2014 I'll just keep "
           "the thread going.\n\n[EMOTION:affectionate] [LOOK:ryan] You've got something "
           "silver in your hand. New to the desk at midnight.")
FRAME = ("Ryan's been in and out of frame all afternoon, I've said it twice already and "
         "he's not asked anything. He said \"mm-hmm\", which is not a question, and a third "
         "arrival greeting is just noise.\n\n[EMOTION:affectionate] Mm-hmm back at you.")


def _chunks(text: str, size: int) -> list[str]:
    return [text[i:i + size] for i in range(0, len(text), size)]


def _filtered(pieces: list[str]) -> str:
    f = ThinkFilter()
    return "".join("".join(f.feed_pieces(p)) for p in pieces) + "".join(f.flush_pieces())


@pytest.mark.parametrize("text", [LEAK, ARRIVAL, FRAME], ids=["testing", "arrival", "frame"])
@pytest.mark.parametrize("size", [1, 3, 4, 7, 24, 1000])
def test_the_leak_is_held_in_any_chunking(text, size):
    assert _filtered(_chunks(text, size)) == ""


def test_the_head_reads_as_planning():
    assert is_reasoning_head("Ryan's just testing whether I'm listening, so I'll keep it short")
    assert is_reasoning_head("He's teasing me, so I'll play along and keep it light.")


@pytest.mark.parametrize("reply", [
    "Ryan, that is great news!",
    "Ryan. I think the answer is in the garden, near the shed.",
    "Ryan \u2014 there's a thing I've been meaning to ask you.",
    "She's probably right. [EMOTION:thinking] My right antenna's been running hot.",
    "He's a good dog, isn't he?",
    "He's right there on the couch, I can see him.",
    "Ryan's mug is on the desk, by the lamp.",
    "He's out until six, so I'll keep the lights on for him.",
])
def test_a_reply_about_someone_is_spoken_byte_identical(reply):
    for size in (1, 4, len(reply)):
        assert _filtered(_chunks(reply, size)) == reply


@pytest.mark.asyncio
async def test_the_adopted_speculation_in_one_request_speaks_none_of_it(store):  # noqa: F811
    """The run's exact path: live `first_clause_hold`, the pause's request
    adopted and replayed from its buffer, the reply in one request."""
    gateway = Gateway([[TextDelta(text=p) for p in _chunks(LEAK, 4)]])
    progress = SpeechProgress()
    engine, sink = engine_for(
        store, gateway, pacing=PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, hold_max_s=0.0),
        speech_progress=lambda sid: progress)
    assert await engine.speculate(his(WORDS))
    await sent(engine)
    await engine.submit(his(WORDS))
    await engine.settle()
    assert len(gateway.requests) == 1
    assert engine.speculation_stats.adopted == 1
    assert deltas_of(sink) == ""
    (row,) = [r for r in store.query("turns", where={"role": "assistant"})]
    assert row["text"] == ""


@pytest.mark.parametrize("reply", [
    "He's tired, so I'll play something soft for him.",
    "Ryan is cooking, so I'll turn the music down.",
])
def test_a_spoken_plan_for_the_room_is_not_reply_planning(reply):
    assert _filtered(_chunks(reply, 4)) == reply


@pytest.mark.asyncio
@pytest.mark.parametrize("trigger", [PRESENCE_TRIGGER, SOCIAL_TRIGGER])
async def test_an_unprompted_line_is_filtered_too(tmp_path, trigger):
    """The unasked line (06:53:35Z, a `presence` wake; rung 4's remarks are
    `SOCIAL_TRIGGER` turns, `social/submit.py`): both are spoken triggers, so
    the engine runs the filter on them, and this head is held."""
    from brain.store import Store
    from brain.turn import ManualClock, Turn

    from tests.rules.test_run_engine import ScriptedGateway, make_engine, settle

    with Store.open(tmp_path / "hexapod.db") as db:
        engine, sink = make_engine(
            db, ScriptedGateway([TextDelta(text=p) for p in _chunks(ARRIVAL, 4)]),
            ManualClock(1_000.0))
        await engine.submit(Turn(text="[camera-presence] Ryan just arrived.", trigger=trigger))
        await settle(engine)
        assert sink.reply() == ""


def test_a_directive_read_back_is_left_to_398s_guard():
    """398's guard sits after this filter and refuses a read-back of the
    inner directive, then RETRIES; held here as thinking it would never see
    it, and the presence turn would end silent instead of greeting him."""
    read_back = "Ryan's back at the desk and I'm not meant to greet him."
    assert _filtered(_chunks(read_back, 4)) == read_back


def test_a_held_head_that_is_not_reasoning_is_released_whole_and_in_order():
    """Held to its 12th word or the stream's end, then the SAME pieces, in
    order, its first expression tag where it was."""
    pieces = ["He's ", "a good ", "dog, ", "[EMOTION:happy] ", "isn't ", "he?"]
    f = ThinkFilter()
    out = []
    for p in pieces:
        out += f.feed_pieces(p)
    assert out == [], "held until it can be classified"
    out += f.flush_pieces()
    assert out == pieces
