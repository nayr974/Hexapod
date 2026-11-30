"""A reply does not narrate him at its head (515, 670; brief 701's sixteen).

Brief 701 (review/701, `docs/results/701-silent-opening.md` item 1): in the
none arm, the thinking filter caught 7 of 23 planning-shaped raw replies. The
16 it missed, replayed through origin/main's filter at chunk sizes 1, 7 and
whole (`bench/sixteen/live_filter_23.txt`), are all voiced whole. Their common
shape is a reply TO him that speaks OF him in the third person at its head:
"Ryan's back. Quiet night.", "He's keeping his answers short.".

On a turn whose listener is the person named, a head sentence that narrates
him -- not address, not a vocative -- is thinking: it is dropped, and what
follows is classified afresh as a reply's head is, and spoken if it is speech
to him. A reply that is narration throughout speaks nothing, and the turn takes
676's answer-now step. The texts are verbatim from `bench/701/replies.jsonl`.
"""

from __future__ import annotations

import pytest
from brain.gateway import TextDelta
from brain.turn.think_filter import ThinkFilter

from tests.rules.test_676_a_turn_of_his_never_ends_in_silence import (
    ANSWER,
    ANSWER_NOW,
    EVENT,
    events,
    messages_text,
    rig,
    spoken,
    store,  # noqa: F401 - the fixture
    words,
)

#: none 6, 101, 123, 218, 258: the narrating head sentence goes, the rest is his.
NARRATED = {
    "6": ("Ryan's sentence trailed off, so he's groping for a word. No room model to lean on. "
          "[EMOTION:curious] Those what? Take your time",
          #: BRIEF suspect: after the dropped head, "No room model ..." is machinery.
          "[EMOTION:curious] Those what? Take your time"),
    "101": ("Ryan's right — the weather's already had its say tonight. Fair point. A joke "
            "it is, then, and a sleepy one at three in the morning.\n\n[EMOTION:sleepy] "
            "[LOOK:ryan] Fair. Weather's covered. Here's the joke: what do you call a robot "
            "stuck in a power cut? [EMOTION:happy] Unplugged, which is what my therapist "
            "calls my weekend.",
            "Fair point. A joke it is, then, and a sleepy one at three in the morning.\n\n"
            "[EMOTION:sleepy] [LOOK:ryan] Fair. Weather's covered. Here's the joke: what do "
            "you call a robot stuck in a power cut? [EMOTION:happy] Unplugged, which is what "
            "my therapist calls my weekend."),
    "123": ("He's awake again, at this hour. [EMOTION:thinking] Not much — I was turning "
            "over the thing you keep doing, looking left every minute and a half like "
            "somebody's over there. I still don't know what's over there.",
            "[EMOTION:thinking] Not much — I was turning over the thing you keep doing, "
            "looking left every minute and a half like somebody's over there. I still don't "
            "know what's over there."),
    "218": ("Ryan's back. Quiet night.\n\n[EMOTION:affectionate] [LOOK:ryan] Not much — "
            "the room's been empty, I've been sitting here in it. You're up late. What's "
            "going on with you?",
            "Quiet night.\n\n[EMOTION:affectionate] [LOOK:ryan] Not much — the room's been "
            "empty, I've been sitting here in it. You're up late. What's going on with you?"),
    "258": ("He's still up at almost four. I'm holding a question about that, whether 2:30 is "
            "becoming the pattern or just tonight. What do you think, is it a pattern? "
            "[EMOTION:curious]",
            "I'm holding a question about that, whether 2:30 is becoming the pattern or just "
            "tonight. What do you think, is it a pattern? [EMOTION:curious]"),
}

#: none 158 (its first request, before a tool call) and 273: narration
#: throughout. 263: "He's right" opens it, its plan shows in the sentence after.
SILENT = {
    "158": ("He's talking about Minecraft again — but the audio's been dropping his lines "
            "out one after another, and I'm not sure where in the world he is.\n\n"),
    "263": ("He's right — the Pacific giant octopus is genuinely cool, and local to "
            "Victoria, BC. I should engage with this genuinely and briefly. Short answer, "
            "conversational. I'll add one thing I find interesting about them. This is a "
            "person talking to me, not a wake — just reply normally. No tool needed.The "
            "giant octopus, right? They're smart in a way that's hard to get your head "
            "around — each arm does its own thinking, they solve puzzles, and they change "
            "colour and texture in real time like they're editing their own skin.\n\n"
            "I'm partial to them too."),
    "273": "He's keeping his answers short.",
}

#: none 48, 121, 135: "He's right —" may be agreement with a third person
#: (the store's "She's probably right.", 11-29 05:58Z): arguably fine speech,
#: not forced into the rule.
ARGUABLY_FINE = {
    "48": ("He's right — I can't turn. [EMOTION:confused] [LOOK:ryan]I said \"on it\" and "
           "then nothing happened. I don't think my head actually moved."),
    "121": ("He's right — I said it, but I didn't actually write it down. Let me fix that "
            "now.\n\n"),
    "135": ("He's right — I said I would and never sent anything. Let me actually do it "
            "now.\n\n"),
}

SPEECH = [
    #: The vocative is address, never narration.
    "Ryan, that is great news!",
    "Ryan. I think the answer is in the garden, near the shed.",
    "Ryan — there's a thing I've been meaning to ask you.",
    "[EMOTION:happy] Ryan, that is great news!",
    #: Someone else, or his thing, not him.
    "She's probably right. [EMOTION:thinking] My right antenna's been running hot.",
    "He's a good dog, isn't he?",
    "He's right there on the couch, I can see him.",
    "Ryan's mug is on the desk, by the lamp.",
    #: Him, said to him: address in the sentence.
    "Ryan's back, and you look like you got rained on.",
    #: 398's read-back stays 398's: its guard refuses it after this filter and retries.
    "Ryan's back at the desk and I'm not meant to greet him.",
]


def _chunks(text: str, size: int) -> list[str]:
    return [text[i:i + size] for i in range(0, len(text), size)]


def _voiced(text: str, size: int, listener: str | None = "Ryan") -> str:
    f = ThinkFilter(listener=listener)
    out: list[str] = []
    for p in _chunks(text, size):
        out += f.feed_pieces(p)
    return "".join(out + f.flush_pieces())


SIZES = [1, 7, 100_000]


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("turn", sorted(NARRATED))
def test_a_head_sentence_that_narrates_him_is_dropped_and_the_rest_is_spoken(turn, size):
    raw, said = NARRATED[turn]
    assert _voiced(raw, size) == said


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("turn", sorted(SILENT))
def test_narration_throughout_speaks_nothing(turn, size):
    assert _voiced(SILENT[turn], size) == ""


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("turn", sorted(ARGUABLY_FINE))
def test_he_is_right_is_left_as_speech(turn, size):
    assert _voiced(ARGUABLY_FINE[turn], size) == ARGUABLY_FINE[turn]


@pytest.mark.parametrize("size", [1, 4, 100_000])
@pytest.mark.parametrize("reply", SPEECH)
def test_address_a_vocative_or_someone_else_is_spoken_byte_identical(reply, size):
    assert _voiced(reply, size) == reply


def test_the_listener_is_the_person_named():
    """On a turn whose listener is someone else, a line about Ryan is speech."""
    line = "Ryan's back from the shop. He brought bread."
    assert _voiced(line, 3, listener="Alice") == line
    assert _voiced(line, 3, listener="Ryan") == "He brought bread."
    assert _voiced("Alice's back. Hi!", 3, listener="Alice") == "Hi!"


def test_the_dropped_sentence_is_kept_as_thinking():
    f = ThinkFilter(listener="Ryan")
    said = "".join(f.feed_pieces(NARRATED["218"][0]) + f.flush_pieces())
    assert said == NARRATED["218"][1]
    assert f.thinking_text.startswith("Ryan's back.")
    assert f.found


async def test_a_reply_that_is_narration_throughout_takes_the_answer_now_step(store):  # noqa: F811
    """676's path: nothing of the reply was speech, so one tools-free step."""
    engine, sink, gateway = rig(store, [words(SILENT["273"]), [TextDelta(text=ANSWER)]])
    await _his(engine, "Mythical dragon.")
    assert len(gateway.requests) == 2
    assert ANSWER_NOW in messages_text(gateway.requests[1])
    assert spoken(sink) == ANSWER
    (row,) = events(store, EVENT)
    assert row["cause"] == "reasoning" and row["spoke"] is True


async def test_the_engine_drops_the_narrating_head_on_his_turn(store):  # noqa: F811
    raw, said = NARRATED["218"]
    engine, sink, gateway = rig(store, [words(raw)])
    await _his(engine, "What's been going on?")
    assert len(gateway.requests) == 1
    assert spoken(sink) == said


async def _his(engine, text: str) -> None:
    from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import his_turn

    await his_turn(engine, text)


pytestmark = pytest.mark.asyncio
