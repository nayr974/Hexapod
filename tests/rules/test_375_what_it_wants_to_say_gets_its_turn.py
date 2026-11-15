"""BRIEF 375: what it wants to say gets its turn.

`personality.md` 3.4 (the agenda: deliberation) and 4.1. The evening read of
2026-11-06 04:40Z: `/health.mind.say` asked 0, refused for `item due` 793
times, while the agenda held 9 items of which 7 were superseded (373) and 3
families were held down (368). 364's `SayTask.due_for` asked `agenda.due`
once per OPENING moment -- all five -- while the one raiser
(`moment._agenda_candidates`) asks it with `_opening_kind(scene)`, which is
only ever `attentive_episode` or `any`; and it counted a cooled want, which
the gate bids on at a fraction of its value, and a `topic` item whose topic
is no longer worked. So an item the robot could not raise refused the
question of what it wants to say.

After 375 `mind_say` is refused for an item only when that item could be
raised NOW (`agenda.raisable_now`): `due` at the raiser's moments, never a
cooled item and never an unworked topic. The refusal names the item, and
`/health.mind.say` keeps the items it set aside (`passed_over`, by `due`'s own
reason) apart from the one that refused it (`not_asked["item due"]`,
`due_item`).

**SEEN TO FAIL ON THE PRE-375 TREE** (origin/main `060ce554`): the cooled,
unworked-topic, wrong-moment and mixed arms of the first test fail with
`item due`; the naming, health and moment-set tests fail on the missing
`item` / `passed_over` / `agenda.RAISE_MOMENTS`. The superseded and
held-down arms already passed after 373 and 368, and are kept as the pin.

**NO DATE LITERAL.** Every instant is the `ts` the store stamped on a row
this file seeds (`make test-clock`).
"""

from __future__ import annotations

from typing import Any

import pytest

from mind import agenda, cooling
from tests.rules.test_364_what_it_wants_to_say_is_deliberated import (
    TZ,
    anchor,
    build,
    nothing,
    say_rows,
    seed_room,
)
from tests.rules.test_364_what_it_wants_to_say_is_deliberated import (
    store as store,  # noqa: F401 - the fixture, re-exported for this file
)

ME = "id:Ryan"


def _raw(state: dict[str, Any], now: float) -> None:
    """A reverie item from before 369: superseded on the agenda's first load."""
    agenda.add(state, agenda.Item(subject="curiosity.reverie-abc123", origin="reverie",
                                  best_moment=agenda.MOMENT_ATTENTIVE,
                                  store_key="curiosity.reverie-abc123"),
               now=now - 3600.0)


def _held_today(state: dict[str, Any], now: float) -> None:
    """An intention whose family was just raised (368's step-one hold; 485:
    the family's raise pressure)."""
    agenda.add(state, agenda.Item(subject="the bread he was baking", origin="intention",
                                  target=ME, family="curiosity.bread"),
               now=now - 600.0)
    agenda.spend_family_day(state, "curiosity.bread", now=now - 300.0, tz=TZ)


def _held_cooling(state: dict[str, Any], now: float) -> None:
    """A family on a cooling step after a raise he did not take up."""
    agenda.add(state, agenda.Item(subject="the tide tables", origin="becoming",
                                  family="curiosity.tide"),
               now=now - 600.0)
    agenda.family_cool(state, "curiosity.tide", raised_ts=now - 60.0)


def _cooled(state: dict[str, Any], now: float) -> None:
    """310's cooling: a want raised and not answered, its factor below one."""
    item = agenda.Item(subject="the new kettle", origin="intention", target=ME)
    agenda.add(state, item, now=now - 600.0)
    cooling.cool(state, agenda.key_for(item), now=now - 60.0)


def _unworked_topic(state: dict[str, Any], now: float) -> None:
    """A `topic` item whose topic is not worked now (no live row holds it)."""
    agenda.add(state, agenda.Item(subject="curiosity.topic-feedface", origin="topic",
                                  best_moment=agenda.MOMENT_ATTENTIVE,
                                  store_key="curiosity.topic-feedface",
                                  family="curiosity.topic-feedface"),
               now=now - 600.0)


SEEDS = {"superseded": [_raw], "held today": [_held_today],
         "held cooling": [_held_cooling], "cooled": [_cooled],
         "unworked topic": [_unworked_topic],
         #: BRIEF 376 retired the `arrival only` arm: `Item` refuses a moment
         #: no raiser asks at, and one already in state is set to `any` at load
         #: (`test_376_...`), so no item is set aside for its moment any more.
         "all of them": [_raw, _held_today, _held_cooling, _cooled,
                         _unworked_topic]}


def _seed(store: Any, now: float, *seeds: Any) -> None:
    state = agenda.empty_state()
    for seed in seeds:
        seed(state, now)
    agenda.save(store, state)


@pytest.mark.asyncio
@pytest.mark.parametrize("case", list(SEEDS))
async def test_AN_AGENDA_OF_ONLY_UNRAISABLE_ITEMS_LETS_mind_say_ASK(store, case):
    now = anchor(store)
    seed_room(store, now)
    _seed(store, now, *SEEDS[case])
    task, sent = build(store, now, nothing())

    out = await task.tick()

    assert out.get("outcome") == "nothing", out
    assert len(sent) == 1, "the question reached the model"
    assert [r["outcome"] for r in say_rows(store)] == ["nothing"]
    health = task.health()
    assert health["not_asked"]["item due"] == 0
    assert health["due_item"] is None


@pytest.mark.asyncio
async def test_ONE_TRULY_RAISABLE_ITEM_REFUSES_IT_AND_NAMES_THE_ITEM(store):
    now = anchor(store)
    seed_room(store, now)
    state = agenda.empty_state()
    _raw(state, now)
    _held_today(state, now)
    raisable = agenda.Item(subject="how the landlord visit went", origin="intention",
                           target=ME, best_moment=agenda.MOMENT_ATTENTIVE)
    agenda.add(state, raisable, now=now - 600.0)
    agenda.save(store, state)
    task, sent = build(store, now, nothing())

    out = await task.tick()

    assert out["status"] == "not asked" and out["why"] == "item due", out
    assert out["item"] == raisable.ident(), "the refusal names the item"
    assert out["origin"] == "intention"
    assert out["items"] == 1, "the held-down and superseded items are not counted"
    assert sent == [] and say_rows(store) == []
    health = task.health()
    assert health["not_asked"]["item due"] == 1
    assert health["due_item"]["item"] == raisable.ident()


@pytest.mark.asyncio
async def test_HEALTH_NOT_ASKED_SEPARATES_THE_SET_ASIDE_FROM_THE_DUE(store):
    """Tick one: only unraisable items, so it asks and `passed_over` counts
    each by its reason. Tick two, past the refractory, one raisable item: the
    refusal is `not_asked["item due"]` and nothing else moves."""
    now = anchor(store)
    seed_room(store, now)
    _seed(store, now, *SEEDS["all of them"])
    task, sent = build(store, now, nothing(), env={"BRAIN_MIND_SAY_REFRACTORY_S": "60"})

    assert (await task.tick())["outcome"] == "nothing"
    health = task.health()
    assert health["not_asked"]["item due"] == 0
    assert health["passed_over"] == {"superseded": 1, agenda.DUE_RAISE_PRESSURE: 1,
                                     "family cooling": 1, "cooled": 1,
                                     "unworked topic": 1}, health

    later = now + 120.0
    task.mind.clock = later
    seed_room(store, later)
    state = agenda.load(store)
    raisable = agenda.Item(subject="how the landlord visit went", origin="intention",
                           target=ME)
    agenda.add(state, raisable, now=later - 10.0)
    agenda.save(store, state)

    out = await task.tick()
    assert out["why"] == "item due" and out["item"] == raisable.ident(), out
    health = task.health()
    assert health["not_asked"]["item due"] == 1
    assert health["asked"] == 1 and len(sent) == 1
    assert health["passed_over"]["cooled"] == 2, "set aside again, still not a refusal"


def test_THE_RAISE_MOMENTS_ARE_THE_ONES_THE_RAISER_ASKS_DUE_WITH():
    """`moment._opening_kind` is the one caller's moment; `agenda.RAISE_MOMENTS`
    is what `mind_say` asks with, held equal here."""
    from brain.social.moment import _opening_kind

    seen = {_opening_kind({"people": [{"who": ME, "attentive": True}]}),
            _opening_kind({"people": [{"who": ME, "attentive": False}]}),
            _opening_kind({"people": []}),
            #: BRIEF 455: a tick that carries a `quiet_settled` opening
            _opening_kind({"people": [{"who": ME, "attentive": False}]},
                          {agenda.MOMENT_QUIET_SETTLED}),
            #: BRIEF 458: a tick that carries a `noticed` opening
            _opening_kind({"people": [{"who": ME, "attentive": False}]},
                          {agenda.MOMENT_NOTICED})}
    assert seen == set(agenda.RAISE_MOMENTS)
