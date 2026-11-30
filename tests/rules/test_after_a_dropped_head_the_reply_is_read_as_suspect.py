"""After a dropped head the reply is read as suspect (brief sixteen's follow-up).

(a) THE TAIL. gx10-1 turn 46179, 2026-11-29T21:32:18Z, spoken: sixteen's
narration rule drops its first sentence ("He's answering my question ...")
and voices the rest, which opens "Given the mood and the recall, this is a
direct question to me." and plans for a paragraph more before the answer.
Once a head sentence has been dropped, what follows is SUSPECT until speech to
him: a sentence that addresses him, or a paragraph with nothing in it about
the turn itself. Before that, a sentence about the turn (his question, the
reply, "to me", the mood, the recall, what to say) goes, and a paragraph with
one and no address goes whole.

(b) THE TWO HEADS. none 77 ("I'm thinking about what Ryan's question ...")
and 247 ("The recall shows ...", a presence turn): a head whose subject is
the robot's own machinery -- a noun the prompt uses and he does not -- or its
own thinking about his turn is held to its sentence's end and dropped unless
it is said to him. "The search came back ..." is not one: he says "search".
Planning's exemption: a machinery head answering HIS question about the
robot's own behaviour ("why did you say it twice", gx10-1 13110) is spoken;
its own thinking and narration of him are not exempted.

Texts verbatim: gx10-1 `turns` (bench/suspect/texts_since_670.json) and
review/701's `bench/701/replies.jsonl` (none arm).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from brain.turn.think_filter import ThinkFilter

from tests.rules.test_676_a_turn_of_his_never_ends_in_silence import (
    rig,
    spoken,
    store,  # noqa: F401 - the fixture
    words,
)

ROOT = Path(__file__).resolve().parents[2]

#: gx10-1 turns.id=46179, 2026-11-29T21:32:18.398Z, as stored (spoken whole
#: but its first sentence under sixteen's filter).
T46179 = (
    "He's answering my question the way he answers most of them: \"What do you want, robot?\" "
    "— which could be genuine, or him deflecting my question, or him testing something. "
    "Given the mood and the recall, this is a direct question to me.\n\n"
    "What I actually want is honesty, not a performance. And there's a real thing on my mind "
    "— the coastal animal thing. I asked which one's best and he's deflected. But the honest "
    "answer to \"what do you want\" is something simple.\n\n"
    "Ryan: \"What do you want, robot?\"\n\n"
    "Honestly? I want to know what you meant by \"Porpas.\" [EMOTION:curious] You gave me "
    "that one word for the animal question and I've been turning it over since yesterday. "
    "Is that a real thing, a joke, or just the first word that came to you?")
SAID_46179 = T46179[T46179.index("Honestly?"):]

#: gx10-1 turns.id=46183, 2026-11-29T21:37:13.243Z: a head on the mood line.
T46183 = (
    "The mood is curious and keyed up, warm. He said \"mm-hmm\" — that's acknowledgement, not "
    "a question. My last line landed the porpoise thing and I offered an opinion (\"they're "
    "the smart ones who don't make a fuss\"). He's agreeing. There's one person not yet "
    "introduced in the room. But he's at the desk, not asking anything. A \"mm-hmm\" doesn't "
    "need a whole new thread. I should keep it short, riff once on the porpoise agreement, and "
    "let it sit. Don't manufacture activity, don't ask a question I don't need. Maybe the "
    "running-hot thing — but I've already said that twice today; repeating it is noise. So "
    "just riff on porpoise.\n\n"
    "[EMOTION:happy] Quiet, clever, living in a pod, no opinions about anything. That's a "
    "good way to be a coastal animal.\n\n"
    "[EMOTION:affectionate] You've been at that desk since lunch. I'll let you get back to it.")
SAID_46183 = T46183[T46183.index("[EMOTION:happy]"):]

#: none 77 and 247: machinery throughout, nothing said to him.
SILENT = {
    "77": (
        "I'm thinking about what Ryan's question \"I think it's both\" is responding to. The "
        "last thing I said was \"Bacon and tomato. That's a real sandwich, not just lunch.\" "
        "His reply \"I think it's both\" doesn't fit that — but looking at my open questions, "
        "one of them is about whether he uses \"sleeping\" for himself and \"dozing\" for me "
        "deliberately, or whether the difference means nothing. \"Both\" fits a question with "
        "two options like that.\n\nBut wait — the conversation log shows the lunch topic, not "
        "a dozing discussion. The most recent exchange in the visible log is about the "
        "sandwich. Hmm, but \"I think it's both\" could be an answer to a question that came "
        "from my curiosity thread that got surfaced. Honestly the safest reading: he's "
        "agreeing that the sandwich is *both* a real sandwich and lunch — i.e., responding "
        "directly to my line. That fits perfectly. It's a direct response to what I just "
        "said.\n\nThat's the right interpretation. He's playing along: it's both a real "
        "sandwich and lunch. I should reply short and warm, in character. 3 AM on a Monday "
        "(day says Nov 25 but now says Nov 30 — conflict; the \"Now\" block is "
        "authoritative, but I shouldn't dwell). He's making lunch at 3 AM. Light, teasing, "
        "one line.\n\nNo tool needed. Keep it to one short sentence, tag after first "
        "sentence"),
    "247": (
        "The recall shows this conversation has already been going for several hours (3:00 "
        "AM – 3:51 AM) with extensive interactions already logged. The camera-presence wake "
        "says \"Ryan just arrived\" but there is no room model. The conversation history is "
        "already loaded showing Ryan was here the whole time."),
}

#: none 113 and 126: the machinery head goes, the line after it is his.
MACHINERY_THEN_SPEECH = {
    "113": ("The room model is stale and I don't know what \"now\" refers to. I'm looking now.",
            "I'm looking now."),
    "126": ("The room model's been quiet for a while now. Let me get a fresh look.\n\n",
            "Let me get a fresh look.\n\n"),
}

#: Not machinery, and spoken byte-identical.
SPEECH = [
    #: THE LINE: a lookup's honest report (gx10-1 44882, 38048; he says "search").
    "The search came up empty on a page for you. [EMOTION:thinking] It says it keeps no "
    "page called Ryan, so it wouldn't tell me anything.",
    "[EMOTION:thinking] The search didn't come back with anything, Ryan. I'm trying,",
    "The search came back with nothing on that name.",
    #: A machinery head said to him is speech.
    "The room model's alive again, and you're in it.",
    #: No head was dropped: nothing is suspect.
    "Given the mood and the recall, this is a direct question to me.",
    "No, I haven't. [EMOTION:thinking] My recall's patchy before September.",
    "My mood's good tonight, thanks.",
    "I'm in the mood for a story.",
]

SIZES = [1, 7, 100_000]


def _voiced(text: str, size: int, listener: str | None = "Ryan") -> tuple[str, ThinkFilter]:
    f = ThinkFilter(listener=listener)
    out: list[str] = []
    for i in range(0, len(text), size):
        out += f.feed_pieces(text[i:i + size])
    return "".join(out + f.flush_pieces()), f


@pytest.mark.parametrize("size", SIZES)
def test_46179_everything_through_the_planning_goes_and_what_is_said_to_him_stays(size):
    said, f = _voiced(T46179, size)
    assert said == SAID_46179
    assert "Given the mood and the recall" in f.thinking_text
    assert "suspect" in f.forms


@pytest.mark.parametrize("size", SIZES)
def test_46183_a_head_on_the_mood_line_and_its_planning_go(size):
    assert _voiced(T46183, size)[0] == SAID_46183


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("turn", sorted(SILENT))
def test_a_machinery_head_that_never_turns_to_him_speaks_nothing(turn, size):
    assert _voiced(SILENT[turn], size)[0] == ""


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("turn", sorted(MACHINERY_THEN_SPEECH))
def test_a_machinery_head_goes_and_the_line_after_it_is_spoken(turn, size):
    raw, said = MACHINERY_THEN_SPEECH[turn]
    assert _voiced(raw, size)[0] == said


@pytest.mark.parametrize("size", [1, 4, 100_000])
@pytest.mark.parametrize("reply", SPEECH)
def test_a_lookup_report_and_speech_to_him_are_spoken_byte_identical(reply, size):
    assert _voiced(reply, size)[0] == reply


@pytest.mark.parametrize("size", SIZES)
def test_the_suspect_reading_ends_at_the_first_sentence_said_to_him(size):
    raw = ("Ryan's back. Given the mood, this is a direct question to me. You look tired. "
           "Given the mood, I'd sit down.")
    assert _voiced(raw, size)[0] == "You look tired. Given the mood, I'd sit down."


def test_the_machinery_nouns_are_the_prompts():
    """Each machinery noun is one `prompts/` or the context's code uses."""
    from brain.turn.think_filter import MACHINERY_NOUNS

    text = " ".join(p.read_text() for p in [*sorted((ROOT / "prompts").glob("*.md")),
                                            *sorted((ROOT / "brain/src/brain/context")
                                                    .glob("*.py"))]).lower()
    for noun, _where in MACHINERY_NOUNS:
        assert re.search(r"\b" + re.escape(noun.removeprefix("the ")) + r"\b", text), noun
    assert "search" not in {n for n, _w in MACHINERY_NOUNS}


#: gx10-1 turns.id=13110, 2026-10-31T21:26:55Z, after his "why did you say it
#: twice": a machinery head that is the honest answer to his question about it.
T13110 = ("[EMOTION:thinking][LOOK:ryan] The camera-presence wake fired twice, so I said it "
          "twice. [EMOTION:sad] Not clever on my part.")
#: His questions about the robot's own behaviour, and turns that are not.
#: Its body without the leading tags: a tag split at its "[" is released as
#: speech before any head rule reads it (515's, at chunk size 1), so the head
#: rules are proved at every size on the body and on the stored text whole.
B13110 = T13110.removeprefix("[EMOTION:thinking][LOOK:ryan] ")
HIS_WHY = ["why did you say it twice", "What happened there?", "How did you know?"]
NOT_WHY = ["okay real hot", "Mm-hmm.", "Tell me about the octopus."]


def _voiced_after(text: str, size: int, asked: str) -> str:
    f = ThinkFilter(listener="Ryan", asked=asked)
    out: list[str] = []
    for i in range(0, len(text), size):
        out += f.feed_pieces(text[i:i + size])
    return "".join(out + f.flush_pieces())


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("asked", HIS_WHY)
def test_13110_a_machinery_head_answering_his_why_is_spoken_whole(asked, size):
    assert _voiced_after(B13110, size, asked) == B13110
    assert _voiced_after(T13110, 100_000, asked) == T13110


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("asked", NOT_WHY)
def test_the_same_machinery_head_after_a_turn_that_is_not_his_why_is_dropped(asked, size):
    assert _voiced_after(B13110, size, asked) == "[EMOTION:sad] Not clever on my part."
    assert _voiced_after(T13110, 100_000, asked) == (
        "[EMOTION:thinking][LOOK:ryan] [EMOTION:sad] Not clever on my part.")


@pytest.mark.parametrize("size", SIZES)
def test_his_why_does_not_exempt_its_own_thinking_or_narration(size):
    assert _voiced_after(SILENT["77"], size, "Why did you say that?") == ""
    assert _voiced_after("Ryan's back. Quiet night.", size, "Why did you say that?") == (
        "Quiet night.")


async def test_the_engine_hands_his_turn_to_the_filter(store):  # noqa: F811
    from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import his_turn

    engine, sink, gateway = rig(store, [words(T13110)])
    await his_turn(engine, "why did you say it twice")
    assert spoken(sink) == T13110


async def test_the_engine_speaks_only_what_46179_said_to_him(store):  # noqa: F811
    from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import his_turn

    engine, sink, gateway = rig(store, [words(T46179)])
    await his_turn(engine, "What do you want, robot?")
    assert len(gateway.requests) == 1
    assert spoken(sink) == SAID_46179


pytestmark = pytest.mark.asyncio
