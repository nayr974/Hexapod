"""Brief 628: how each exchange landed reaches the mood.

After each exchange (his turn and the robot's reply) ONE Tier B appraisal of
how it landed for the robot -- liked, disliked or nothing, how strongly, the
cause in a few words, at most one emotion tag -- feeds 627's fast layer as a
push with that cause, so the same cause repeated meets the momentum. An
exchange that lands as nothing moves nothing.

The Tier B client is faked; no model is called. No date literal: every instant
is a local time on the day of a row this test's store stamped (627's `_start`).
"""

from __future__ import annotations

from typing import Any

import pytest

from mind import mood

from .test_627_a_fast_mood_over_the_slow_one_with_momentum import (
    GAP_S,
    _row,
    _start,
)

SESSION = "reachy"


@pytest.fixture()
def store(tmp_path):
    from brain.store import Store

    with Store.open(tmp_path / "bench-628a.db") as handle:
        yield handle


class TierB:
    """The Tier B client, faked: one scripted answer per call, every request
    kept."""

    def __init__(self, answers: list[dict[str, Any]]) -> None:
        self.answers = list(answers)
        self.requests: list[Any] = []

    async def complete_json(self, req: Any) -> dict[str, Any]:
        self.requests.append(req)
        return self.answers.pop(0)


def appraiser(store: Any, tier_b: Any, box: list[float]):
    from brain.mind_loop.exchange_appraisal import ExchangeAppraiser

    return ExchangeAppraiser(store, tier_b, hold=lambda: None, now=lambda: box[0],
                             session_id=SESSION)


def answer(landed: str, strength: int = 0, cause: str = "", feeling: str = "") -> dict:
    return {"landed": landed, "strength": strength, "cause": cause, "feeling": feeling}


async def one_exchange(app: Any, heard: str, said: str, run_id: str) -> None:
    assert app.exchange(heard=heard, said=said, who="Ryan", run_id=run_id,
                        session_id=SESSION, final=True)
    await app.task


def exchange_rows(store: Any) -> list[dict[str, Any]]:
    from brain.mind_loop import exchange_appraisal as ea

    return [r["json"] for r in store.query("ledger", where={"source": ea.LEDGER_SOURCE},
                                           order="id")
            if r["json"].get("event") == ea.LEDGER_EVENT]


def user_text(req: Any) -> str:
    return str(req.messages[-1]["content"])


@pytest.mark.asyncio
async def test_a_disliked_exchange_pushes_the_fast_layer_down_with_its_cause(store):
    """MUTATION IT REDS ON: the verdict not pushed (`exchange_row` skipped), or
    pushed as a like; the cause not the person's and the model's words."""
    box = [_start(store) + 60.0]
    before = _row(store)
    assert before["fast_valence"] == 0.0
    tier_b = TierB([answer("disliked", 2, "Teased it.", "angry")])
    app = appraiser(store, tier_b, box)
    await one_exchange(app, "You're just a dumb toaster.", "[EMOTION:sad] That's not kind.",
                       "r1")
    after = _row(store)
    assert after["fast_valence"] == pytest.approx(2 * mood.DISLIKE[0])
    assert after["fast_arousal"] == pytest.approx(2 * mood.DISLIKE[1])
    assert after["valence"] < before["valence"]
    assert set(after["traces"]) == {"ryan:teased it"}
    #: BRIEF 948: two units from no trace, by the saturating shape (-1.57)
    assert after["traces"]["ryan:teased it"]["t"] == pytest.approx(mood.renew_trace(0.0, 2.0, -1.0))
    assert after["episodes"]["angry"]["source"] == mood.EXCHANGE_SOURCE
    #: One Tier B call, from the exchange's text and the robot's own tags.
    (req,) = tier_b.requests
    assert req.tier == "b"
    assert "You're just a dumb toaster." in user_text(req)
    assert "That's not kind." in user_text(req) and "sad" in user_text(req)
    #: Logged with its cause, for the console.
    (row,) = exchange_rows(store)
    assert row["landed"] == "disliked" and row["cause"] == "ryan:teased it"
    assert row["dv"] == pytest.approx(2 * mood.DISLIKE[0]) and row["run_ids"] == ["r1"]


@pytest.mark.asyncio
async def test_the_same_cause_three_times_engages_the_momentum(store):
    """Three dislikes for the same cause, three minutes apart: each is pushed
    harder than the one before (627's trace), and the model is shown the
    standing cause to name it again.

    MUTATION IT REDS ON: the cause keyed by anything that differs between the
    exchanges (the run id), or spelt as the model wrote it (case, a stop)."""
    t0 = _start(store)
    box = [t0 + 60.0]
    tier_b = TierB([answer("disliked", 1, "Cut it off."), answer("disliked", 1, "cut it off"),
                    answer("disliked", 1, "Cut  it off!")])
    app = appraiser(store, tier_b, box)
    for k in range(3):
        box[0] = t0 + 60.0 + k * GAP_S
        await one_exchange(app, f"Stop talking {k}.", "Okay.", f"r{k}")
    dv = [row["dv"] for row in exchange_rows(store)]
    assert len(dv) == 3
    assert dv[0] == pytest.approx(mood.DISLIKE[0])
    assert dv[0] > dv[1] > dv[2], dv
    assert set(_row(store)["traces"]) == {"ryan:cut it off"}
    assert "Standing causes: none" in user_text(tier_b.requests[0])
    assert "Standing causes: cut it off" in user_text(tier_b.requests[2])


@pytest.mark.asyncio
async def test_a_neutral_exchange_writes_no_push(store):
    """The common case: an exchange that landed as nothing moves nothing --
    the mood row is not written -- and the appraisal is still logged.

    MUTATION IT REDS ON: a `nothing` (strength 0) pushed as a zero push."""
    box = [_start(store) + 60.0]
    before = _row(store)
    app = appraiser(store, TierB([answer("nothing")]), box)
    await one_exchange(app, "What time is it?", "It's two o'clock.", "r1")
    assert _row(store) == before
    (row,) = exchange_rows(store)
    assert row["landed"] == "nothing" and "cause" not in row and "dv" not in row


@pytest.mark.asyncio
async def test_a_strength_above_two_is_held_at_two(store):
    """Planning's ruling: strength is 0 to 2. A model that answers 3 is held
    at 2 -- a dislike at 2 is -0.12 fast valence, never more.

    MUTATION IT REDS ON: the clamp at `EXCHANGE_STRENGTH_MAX` 3 (or none)."""
    box = [_start(store) + 60.0]
    app = appraiser(store, TierB([answer("disliked", 3, "teased it")]), box)
    await one_exchange(app, "You're a toaster.", "Hey.", "r1")
    assert _row(store)["fast_valence"] == pytest.approx(-0.12)
    (row,) = exchange_rows(store)
    assert row["strength"] == 2
