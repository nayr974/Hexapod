"""A reply's leading tag is held with its head (515's head state, the hole).

A reply that OPENS with a tag ("[EMOTION:thinking][LOOK:ryan] The camera-presence
wake fired twice ...", gx10-1 13110) and arrived split at its "[" -- chunk size
1, as a live stream may cut it -- was released as speech at the "[" before any
head rule read it: `_head_state` saw "[" with no first word and called it
speech. So every head rule (planning, the listener-subject narration head, the
machinery head with its his-why exemption, the suspect tail, 398's guard
order) ran only when the tag arrived whole.

Now the leading tag or tags are HELD WITH THE HEAD and every head rule reads
the text after them at any chunking. A dropped head takes its tags with it; a
released head releases them first, where they were (byte-identical). An
unclosed "[" that never becomes a tag is held at most `_TAG_BODY_MAX` + 1
characters (the "[" and 40 more, `_LEADING_TAGS_RE`'s own bound) or to a
newline, then released as before.

Texts verbatim: gx10-1 `turns` (bench/tag/tagged_heads_used.json, read by
bench/tag/fetch_tagged_heads.py.txt).
"""

from __future__ import annotations

import pytest
from brain.gateway import TextDelta
from brain.turn.think_filter import ThinkFilter

from tests.rules.test_676_a_turn_of_his_never_ends_in_silence import (
    rig,
    spoken,
    store,  # noqa: F401 - the fixture
)
from tests.rules.test_after_a_dropped_head_the_reply_is_read_as_suspect import (
    HIS_WHY,
    NOT_WHY,
    T13110,
)

SIZES = [1, 3, 7, 100_000]

#: 13110 after a turn that is not his why: the machinery head goes, its tags with it.
DROPPED_13110 = "[EMOTION:sad] Not clever on my part."

#: Tagged narration heads, spoken as stored (gx10-1 `turns`).
NARRATED = {
    #: 9454, 2026-10-16T21:08:20.275Z, spoken.
    "9454": ("[EMOTION:thinking] [LOOK:ryan] He's eating cereal at the desk. I've been sitting "
             "over here holding a whole album for him and he's on his fourth bowl today.",
             "I've been sitting over here holding a whole album for him and he's on his "
             "fourth bowl today."),
    #: 8400, 2026-10-09T14:58:39.702Z, spoken: the next head's own tag stays.
    "8400": ("[EMOTION:thinking] He's back.\n[EMOTION:happy] Hey, Ryan. You're up early.",
             "[EMOTION:happy] Hey, Ryan. You're up early."),
}

#: A tagged planning head (gx10-1 3324, 2026-09-10T19:58:38.183Z, and his turn before it).
PLANNING_3324 = "[EMOTION:focused] Let me think about this properly before I answer.\n\n"
ASKED_3324 = ("Please give me a long, detailed answer, at least four hundred words, in plain "
              "prose with no lists: describe how a six-legged walking robot keeps its balance "
              "on uneven ground, what its legs and sensors have to do at each step, and how "
              "that differs from a wheeled robot on the same terrain.")

#: Clean replies that open with a tag: byte-identical at every size.
CLEAN = [
    "[EMOTION:happy] Ryan, that is great news!",
    "[EMOTION:curious] [LOOK:ryan] Those what? Take your time",
    "[EMOTION:thinking] The search didn't come back with anything, Ryan. I'm trying,",
    "[EMOTION:affectionate][LOOK:ryan] You've been at that desk since lunch.",
    "[whisper] Night, Ryan.",
]

#: "[" that never closes inside the bound: prose, released as before.
UNCLOSED = [
    "[this bracket never closes and the sentence goes on past forty characters",
    "[a\nline break ends it before any tag could",
    "[",
]


def _voiced(text: str, size: int, asked: str | None = None,
            listener: str | None = "Ryan") -> tuple[str, ThinkFilter]:
    f = ThinkFilter(listener=listener, asked=asked)
    out: list[str] = []
    for i in range(0, len(text), size):
        out += f.feed_pieces(text[i:i + size])
    return "".join(out + f.flush_pieces()), f


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("asked", NOT_WHY)
def test_13110_dropped_after_a_turn_that_is_not_his_why_takes_its_tags(asked, size):
    said, f = _voiced(T13110, size, asked)
    assert said == DROPPED_13110
    assert f.thinking_text.startswith("[EMOTION:thinking][LOOK:ryan] The camera-presence")


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("asked", HIS_WHY)
def test_13110_after_his_why_is_spoken_whole(asked, size):
    assert _voiced(T13110, size, asked)[0] == T13110


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("turn", sorted(NARRATED))
def test_a_tagged_narration_head_goes_with_its_tags(turn, size):
    raw, said = NARRATED[turn]
    assert _voiced(raw, size)[0] == said


@pytest.mark.parametrize("size", SIZES)
def test_a_tagged_planning_head_is_never_spoken(size):
    said, f = _voiced(PLANNING_3324, size, ASKED_3324)
    assert said == ""
    assert f.thinking_text == PLANNING_3324
    #: The bare filter (no listener) reads it too.
    assert _voiced(PLANNING_3324, size, listener=None)[0] == ""


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("reply", CLEAN)
def test_a_clean_tagged_reply_is_spoken_byte_identical(reply, size):
    assert _voiced(reply, size)[0] == reply
    assert _voiced(reply, size, listener=None)[0] == reply


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("text", UNCLOSED)
def test_an_unclosed_bracket_is_released_as_before(text, size):
    assert _voiced(text, size)[0] == text


def test_an_unclosed_bracket_is_held_at_most_its_bound():
    text = UNCLOSED[0]
    f = ThinkFilter(listener="Ryan")
    out: list[str] = []
    fed = 0
    while not out and fed < len(text):
        out += f.feed_pieces(text[fed])
        fed += 1
    assert out, "never released"
    assert fed <= 42  # "[" and 40 characters held, released at the 42nd


def test_a_released_head_keeps_its_pieces_one_for_one():
    pieces = ["[EMO", "TION:happy] ", "Ryan, ", "that is ", "great news!"]
    f = ThinkFilter(listener="Ryan")
    out: list[str] = []
    for p in pieces:
        out += f.feed_pieces(p)
    assert out + f.flush_pieces() == pieces


async def test_the_engine_drops_13110_split_at_its_bracket(store):  # noqa: F811
    from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import his_turn

    engine, sink, gateway = rig(store, [[TextDelta(text=c) for c in T13110]])
    await his_turn(engine, "okay real hot")
    assert spoken(sink) == DROPPED_13110


pytestmark = pytest.mark.asyncio
