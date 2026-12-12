"""Brief 949: a taste raised in talk (design 3.3, 3.5's Part C tests).

Planning's restatements (binding): the raised taste is chosen by code alone
(his words' in-process embed against the standing tastes' occasion vectors,
over a floor, one at most); the appraisal's `raised` and `on_raised` may only
refuse it; no strength is read from a reply (947b's fixed s), so the butter
exchange is "one occasion, disliking" and no longer "strong".

No model is called: the miner's classifier and the Tier B appraisal are
scripted, and the embedder is a bag of words (`bow`), so a shared content
word is nearness. No date literal: the taste's times are the turns' own
stamps and the mood's are 627's `_start` on the store's own day.
"""

from __future__ import annotations

import hashlib
import math
from typing import Any

import pytest

from mind import mood, taste, taste_depth, taste_raised

from .test_627_a_fast_mood_over_the_slow_one_with_momentum import _row, _start

SESSION = "reachy"
#: The tests' own floor for the bag-of-words embedder (the production floor
#: is bge-small's, measured by the match bar).
FLOOR = 0.3
TEASE = "Butter time! I'm putting butter in your joints."
FIRST = "I'm going to put butter in your joints."
DISLIKED = "Please don't put butter in my joints. I hate that."
#: Not a thing in the room: the miner writes it under the concept prefix.
KEY = "concept::butter in its joints"


@pytest.fixture()
def store(tmp_path):
    from brain.store import Store

    with Store.open(tmp_path / "bench-949a.db") as handle:
        yield handle


def bow(texts) -> list[list[float]]:
    out = []
    for text in texts:
        v = [0.0] * 64
        for word in "".join(c.lower() if c.isalnum() else " " for c in text).split():
            if len(word) > 3:
                v[int(hashlib.sha1(word.encode()).hexdigest(), 16) % 64] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        out.append([x / n for x in v])
    return out


def classify_butter(text, _candidates):
    if "butter" in text.lower():
        return taste.Verdict(target="butter in its joints", polarity=-1, sincere=True)
    return taste.Verdict(target=None, polarity=0, sincere=True)


def voiced(store, his: str, said: str) -> tuple[int, int]:
    u = store.append("turns", {"session_id": SESSION, "role": "user", "text": his,
                               "source": "voice"}, writer="test")
    a = store.append("turns", {"session_id": SESSION, "role": "assistant", "text": said},
                     writer="test")
    store.set_speech_outcome(a, outcome="spoken", spoken_ms=1500, chunks=2, writer="test")
    return u, a


def depth_on(store) -> None:
    state = taste.empty_state()
    state[taste.DEPTH_ON] = {"by": "test.949"}
    taste.save(store, state)


def mined_butter(store) -> tuple[dict[str, Any], float]:
    """The butter exchange as said, mined at its close (the miner's tick)."""
    depth_on(store)
    u, _a = voiced(store, FIRST, DISLIKED)
    at = float(taste.exchange_time(store, u))
    taste.tick(store, at + 30.0, session_id=SESSION, classify=classify_butter)
    return taste.load(store), at


def held(store, at: float):
    from brain.context.raised_taste import TasteVectors

    vectors = TasteVectors()
    vectors.refresh(store, session_id=SESSION, now=at)
    vectors.embed_with(bow)
    return vectors


class TierB:
    def __init__(self, answers):
        self.answers = list(answers)
        self.requests: list[Any] = []

    async def complete_json(self, req):
        self.requests.append(req)
        return self.answers.pop(0)


def appraiser(store, tier_b, box):
    from brain.mind_loop.exchange_appraisal import ExchangeAppraiser

    return ExchangeAppraiser(store, tier_b, hold=lambda: None, now=lambda: box[0],
                             session_id=SESSION)


def answer(landed, strength=0, cause="", raised=None, on_raised=None):
    got = {"landed": landed, "strength": strength, "cause": cause, "feeling": ""}
    if raised is not None:
        got.update(raised=raised, on_raised=on_raised)
    return got


async def one(app, heard, said, run_id, raised=None):
    assert app.exchange(heard=heard, said=said, who="Ryan", run_id=run_id,
                        session_id=SESSION, final=True, raised=raised)
    await app.task


def mood_rows(store):
    from brain.mind_loop import exchange_appraisal as ea

    return [r["json"] for r in store.query("ledger", where={"source": ea.LEDGER_SOURCE},
                                           order="id")
            if r["json"].get("event") == ea.LEDGER_EVENT]


# ------------------------------------------------------------------ the miner


def test_THE_BUTTER_EXCHANGE_AS_SAID_IS_ONE_OCCASION_DISLIKING(store):
    """One occasion, disliking, at 947b's one fixed s (no strength read).

    MUTATION IT REDS ON: a second occasion for the same exchange, or the
    sign of the robot's line lost."""
    state, at = mined_butter(store)
    (key, row), = taste_raised.standing(state, at + 60.0)
    assert taste_raised.occasions_of(state, key) and len(taste_raised.occasions_of(state, key)) == 1
    assert taste.felt(row, at + 60.0) == pytest.approx(
        -taste_depth.A * taste_depth.S, abs=1e-4)


def test_A_TASTES_VECTOR_IS_MADE_FROM_HIS_WORDS_THAT_DREW_IT_NOT_ITS_LABEL_ALONE(store):
    """THE DONE'S ANSWER, held: one vector per occasion, from the label and his
    turn before the reacting line; the label alone only with no turn of his.

    MUTATION IT REDS ON: the vector made from the label alone."""
    state, at = mined_butter(store)
    vectors = held(store, at + 60.0)
    (src,) = vectors.sources
    assert src.made_from == taste_raised.FROM_EXCHANGE
    assert FIRST in src.text and src.text.startswith("butter in its joints")


# ------------------------------------------------- the line, a minute later


def test_A_TEASE_A_MINUTE_LATER_CARRIES_THE_LINE(store):
    """The tease a minute later is matched by code to the held taste and
    the turn's line names it, disliked, how much and how long.

    MUTATION IT REDS ON: no match (the vectors not refreshed from the mined
    row), the like/dislike word inverted."""
    from brain.context.raised_taste import match

    state, at = mined_butter(store)
    vectors = held(store, at + 60.0)
    got = match(vectors, TEASE, bow, floor=FLOOR, now=at + 60.0)
    assert got is not None and got.key == KEY
    assert got.line.startswith("Raised just now: butter in its joints. You dislike it")
    assert "since today" in got.line
    assert match(vectors, "What's the weather like tomorrow?", bow, floor=FLOOR,
                 now=at + 60.0) is None


def test_ONE_TASTE_AT_MOST_AND_ONLY_OVER_THE_FLOOR():
    """MUTATION IT REDS ON: two tastes returned, or one under the floor."""
    assert taste_raised.best([("a", 0.79), ("b", 0.81), ("b", 0.70), ("c", 0.95)],
                             0.80) == ("c", 0.95)
    assert taste_raised.best([("a", 0.79)], 0.80) is None


# ---------------------------------------------------------------- the mood


@pytest.mark.asyncio
async def test_THE_TEASE_MOVES_THE_MOOD_DOWN_AFTER_IT_SCALED_BY_1_PLUS_L(store):
    """The appraisal is handed the raised taste by name with felt; its yes,
    yes lands today's push times 1 + g·L, the cause records the taste id,
    and the trace is banked from the unscaled size.

    MUTATION IT REDS ON: the push unscaled, the trace banked from the scaled
    size, the taste not named to the model."""
    from brain.context.raised_taste import match

    state, at = mined_butter(store)
    raised = match(held(store, at + 60.0), TEASE, bow, floor=FLOOR, now=at + 60.0)
    box = [_start(store) + 60.0]
    tier_b = TierB([answer("disliked", 2, "teased it", "yes", "yes")])
    await one(appraiser(store, tier_b, box), TEASE, "Not the butter again.", "r1",
              raised=raised.as_row())
    after = _row(store)
    s = taste_raised.scale(raised.level)
    assert s > 1.0
    assert after["fast_valence"] == pytest.approx(
        2 * mood.DISLIKE[0] * mood.raised_mult(1.0, s), rel=1e-4)
    assert after["fast_valence"] < 2 * mood.DISLIKE[0]
    assert after["traces"]["ryan:teased it"]["t"] == pytest.approx(
        mood.renew_trace(0.0, 2.0, -1.0), rel=1e-4)
    (row,) = mood_rows(store)
    assert row["raised_taste"] == raised.key and row["raised"] and row["on_raised"]
    text = tier_b.requests[0].messages[-1]["content"]
    assert "Raised taste: butter in its joints (it dislikes it" in text
    assert set(tier_b.requests[0].schema["required"]) >= {"raised", "on_raised"}


@pytest.mark.asyncio
async def test_THE_BUTTER_IS_FOR_ME_RAISED_YES_ON_RAISED_NO_NO_MOVE(store):
    """"The butter is for me": raised yes, on_raised no: no move, and the
    freshness rises (F only, never L).

    MUTATION IT REDS ON: a push on `raised` alone, F unmoved, L moved."""
    state, at = mined_butter(store)
    key = KEY
    raised = taste_raised.raised_of(state, key, 0.9, at + 60.0)
    day_later = at + 2 * taste_depth.DAY
    before = taste.load(store)["targets"][key][taste.DEPTH]
    box = [_start(store) + 60.0]
    tier_b = TierB([answer("nothing", 0, "", "yes", "no")])
    app = appraiser(store, tier_b, box)
    app.now = lambda: day_later
    v0 = _row(store)["fast_valence"]
    await one(app, "The butter is for me.", "Good. Keep it away from me.", "r2",
              raised=raised.as_row())
    assert _row(store)["fast_valence"] == v0
    after = taste.load(store)["targets"][key][taste.DEPTH]
    assert taste_depth.freshness(after, day_later) > taste_depth.freshness(before, day_later)
    assert taste_depth.level(after, day_later) == pytest.approx(
        taste_depth.level(before, day_later))
    (row,) = mood_rows(store)
    assert row["raised"] is True and row["on_raised"] is False and "scale" not in row


@pytest.mark.asyncio
async def test_THE_APPRAISAL_MAY_ONLY_REFUSE(store):
    """A no to `raised` refuses the taste: no scale, no freshness; an answer
    naming another taste has nowhere to go (the schema has no such field);
    with no raised taste handed, the schema is today's.

    MUTATION IT REDS ON: on_raised honoured without raised; the fields
    asked with nothing handed."""
    from brain.mind_loop import exchange_appraisal as ea

    state, at = mined_butter(store)
    key = KEY
    raised = taste_raised.raised_of(state, key, 0.9, at + 60.0)
    box = [_start(store) + 60.0]
    tier_b = TierB([answer("disliked", 1, "cut it off", "no", "yes")])
    await one(appraiser(store, tier_b, box), "Stop.", "Okay.", "r3", raised=raised.as_row())
    assert _row(store)["fast_valence"] == pytest.approx(mood.DISLIKE[0])
    (row,) = mood_rows(store)
    assert row["raised"] is False and row["on_raised"] is False and "scale" not in row
    assert "raised" not in ea.schema()["properties"]
    assert ea.schema(True)["additionalProperties"] is False


def test_THREE_STRONG_TEASES_FIVE_MINUTES_APART_AT_L_1_STAY_IN_948S_BOUND(store):
    """Each move under one exchange's bound (`EXCHANGE_MOVE_MAX`, 948), so the
    three under three of it, however deep the taste.

    MUTATION IT REDS ON: `mult * scale` unbounded (L 1 doubles a move at
    a standing trace past 0.36)."""
    t0 = _start(store)
    moves = []
    for k in range(3):
        before = _row(store)["fast_valence"]
        assert mood.exchange_row(store, t0 + 60.0 + k * 300.0, landed="disliked", strength=2,
                                 cause="ryan:teased it", scale=taste_raised.scale(1.0))
        moves.append(before - _row(store)["fast_valence"])
    assert all(0.0 < m < mood.EXCHANGE_MOVE_MAX for m in moves), moves
    assert sum(moves) < 3 * mood.EXCHANGE_MOVE_MAX
    assert mood.raised_mult(2.9, 2.0) < mood.MULT_MAX
    assert mood.raised_mult(1.7, 1.0) == 1.7
