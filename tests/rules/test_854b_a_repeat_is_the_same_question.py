"""BRIEF 854b (personality.md 3.4; 697c, 854): a repeat is the same QUESTION.

A page's gap is minted "About <topic>: <question>" (`page_cards.question_for`,
also "To ask him about <topic>: ..."), and the head alone lifts two different
questions on one topic past `LINE_REPEAT_BAR` (855's dry run: "About
Mussolini's Racial Laws: Which specific clauses ...?" against "...: What was
the legal status of these laws after 1944?", 0.877 whole, 0.583 without the
head). Now two lines are repeats only when the whole lines AND the lines
without their head (`curiosity.question_of`) are both at or over the bar; the
second vector is held beside the first (`<key>#question`, same keeper, same
store). No new threshold.

The real embedder (bge-small, in process) makes every vector here: the claim
is about what that model scores. The live lines are gx10-1's, read mode=ro
17:20Z 12-06. Seen RED on c826e6b95: the decree pair (judged a repeat at
0.877, the head's lift) and the second vector (not held). The woodchuck and
unprefixed arms failed there only because `question_of` did not exist; the
voice arm passed on main by design: these say what must stay.
"""

from __future__ import annotations

import pytest
from brain.mind_loop import line_repeat
from brain.store import Store
from mind.common import epoch

from mind import curiosity

pytestmark = pytest.mark.asyncio

WRITER = "test-854b"
DECREE = "About Mussolini's Racial Laws: Which specific clauses or contents does " \
         "Regio Decreto 1728 include?"
STATUS = "About Mussolini's Racial Laws: What was the legal status of these laws after 1944?"
WOODCHUCK = ("About woodchuck: Did Ryan ask the question three times, as seen in October "
             "and November, or a different number?")
WOODCHUCK_AGAIN = ("About Tongue Twisters: Did Ryan ask the woodchuck question three times, "
                   "as seen in October, or a different number, as seen in November?")
VOICE = "Does my voice sound any different to you now?"
VOICE_AGAIN = "Does my voice sound normal to you right now?"
SPIRE = "Which Spire boss beat you last?"
SPIRE_AGAIN = "Which Spire boss actually killed you last?"
LAMP = "Is the desk lamp new?"

_BGE: list = []


def _bge():
    from brain.gateway.embed import BgeSmallEmbedder

    if not _BGE:
        emb = BgeSmallEmbedder()
        if not emb.available():
            pytest.skip("no bge-small snapshot on this box")
        _BGE.append(emb)
    return _BGE[0]


class Gateway:
    def __init__(self) -> None:
        self.texts: list[str] = []

    async def embed(self, texts, **_kw):
        texts = [str(t) for t in texts]
        self.texts.extend(texts)
        return [list(v) for v in _bge().encode(texts)]


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-854b.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _no_held_left():
    yield
    getattr(line_repeat, "_HELD", {}).clear()


async def _open(store, line: str) -> tuple[str, float]:
    key = "curiosity.bench-854b-open"
    store.set("state", key, {"json": {"question": line, "status": "open",
                                      "origin": "page", "kind": "question"}}, writer=WRITER)
    held = line_repeat.AgendaLines(store)
    line_repeat.hold(held)
    await held.keep(Gateway())
    return key, float(epoch(store.get("state", key)["updated_at"]))


async def _judge(store, line: str, now: float, origin: str = "preoccupation"):
    """Through the minting path: the faculty's own line rule, the held lines."""
    vectors = await line_repeat.line_vectors(store, Gateway(), [line], origin=origin)
    assert vectors is not None
    return curiosity.repeat_of(store, line, vectors, now=now)


def _plain(*lines: str) -> dict[str, list[float]]:
    """The rule on a plain mapping (`repeat_of`'s pair-by-pair path): each
    line's vector and, with a head, its question's."""
    texts = list(dict.fromkeys([*lines, *(curiosity.question_of(t) for t in lines)]))
    return dict(zip(texts, ([float(x) for x in v] for v in _bge().encode(texts)), strict=True))


async def test_two_questions_on_one_topic_are_not_a_repeat(store):
    """RED on c826e6b95: judged a repeat at 0.877 (the head's lift)."""
    _key, now = await _open(store, DECREE)
    assert await _judge(store, STATUS, now) is None


async def test_the_woodchuck_twice_under_two_heads_is_still_a_repeat(store):
    """Two page lines (over a faculty's word limit, so judged by the rule
    itself, as 855's grouping does): 0.961 whole, 0.926 as questions."""
    key, now = await _open(store, WOODCHUCK)
    got = curiosity.repeat_of(store, WOODCHUCK_AGAIN, _plain(WOODCHUCK, WOODCHUCK_AGAIN),
                              now=now)
    assert got is not None and got[0] == key and got[1] >= curiosity.LINE_REPEAT_BAR


async def test_my_voice_any_different_and_normal_is_still_a_repeat(store):
    key, now = await _open(store, VOICE)
    got = await _judge(store, VOICE_AGAIN, now)
    assert got is not None and got[0] == key


async def test_an_unprefixed_pair_is_judged_as_before(store):
    """No head: the line is its own question, one vector, one product."""
    key, now = await _open(store, SPIRE)
    assert curiosity.question_of(SPIRE) == SPIRE
    gateway = Gateway()
    vectors = await line_repeat.line_vectors(store, gateway, [SPIRE_AGAIN])
    assert gateway.texts == [SPIRE_AGAIN]  # one text, no second vector
    got = curiosity.repeat_of(store, SPIRE_AGAIN, vectors, now=now)
    assert got is not None and got[0] == key
    assert await _judge(store, LAMP, now) is None


async def test_the_second_vector_is_held_beside_the_first(store):
    """`<key>#question` in `memory_vectors`, by the same keeper; a call on
    a prefixed line embeds the line and its question."""
    key, _now = await _open(store, DECREE)
    assert store.get("memory_vectors", line_repeat.vector_key(key)) is not None
    assert store.get("memory_vectors", line_repeat.vector_key(key + "#question")) is not None
    gateway = Gateway()
    await line_repeat.line_vectors(store, gateway, [STATUS])
    assert gateway.texts == [STATUS, curiosity.question_of(STATUS)]
