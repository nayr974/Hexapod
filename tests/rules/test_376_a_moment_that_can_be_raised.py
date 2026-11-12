"""BRIEF 376: an item is only ever set to a moment at which it can be raised.

`personality.md` 3.4 (the agenda: deliberation). 375's finding: `mind.say`'s
SCHEMA let the model set an item to any of six moments, while the one raiser
(`brain.social.moment._agenda_candidates`, through `_opening_kind(scene)`)
asks `agenda.due` only at `attentive_episode` or `any`. A want set to
`arrival`, `pause_after_speech`, `ambient_gate` or `activity_change` was kept
and never spoken.

**NO ARRIVAL RAISER EXISTS** (settled read-only before the build). The arrival
greeting (`mind_loop/presence.py`, 357's `arrival_in_conversation`) renders a
wake into a presence turn and never reads the agenda; `rituals.claim` is
called only from `social/perform.py::_claim_ritual`, AFTER the gate chose a
ritual agenda item that `_agenda_candidates` offered -- so a ritual reaches
speech only through the same raiser, at the same two moments. So the smaller
build is the true one: everything that sets a moment offers exactly
`agenda.RAISE_MOMENTS`, and arrival is not offered.

**SEEN TO FAIL ON THE PRE-376 TREE** (origin/main `77764af7`): the schema and
writer tests fail on the six-moment enum and on `Item` accepting `arrival`;
the refusal test fails because `arrival` was a valid `mind_say` moment and the
item was written; the persisted-item test fails because the item is not due at
an attentive episode and no lifecycle row is written; the health test fails on
`passed_over == {"moment": 1}`.

**NO DATE LITERAL.** Every instant is the `ts` the store stamped on a row this
file seeds (`make test-clock`).
"""

from __future__ import annotations

from typing import Any

import pytest

from mind import agenda
from tests.rules.test_364_what_it_wants_to_say_is_deliberated import (
    anchor,
    build,
    items,
    moment,
    nothing,
    one,
    say_engine,
    seed_room,
)
from tests.rules.test_364_what_it_wants_to_say_is_deliberated import (
    store as store,  # noqa: F401 - the fixture, re-exported for this file
)

ME = "id:Ryan"
UNRAISED = [m for m in agenda.OPENING_MOMENTS if m not in agenda.RAISE_MOMENTS]


def _raisers_moments() -> set[str]:
    """What the one raiser asks `agenda.due` with, driven, never read off a
    constant: `_opening_kind` over an attending, a non-attending and an empty
    scene."""
    from brain.social.moment import _opening_kind

    return {_opening_kind({"people": [{"who": ME, "attentive": True}]}),
            _opening_kind({"people": [{"who": ME, "attentive": False}]}),
            _opening_kind({"people": []}),
            #: BRIEF 455: a tick that carries a `quiet_settled` opening
            _opening_kind({"people": [{"who": ME, "attentive": False}]},
                          {agenda.MOMENT_QUIET_SETTLED}),
            #: BRIEF 458: a tick that carries a `noticed` opening
            _opening_kind({"people": [{"who": ME, "attentive": False}]},
                          {agenda.MOMENT_NOTICED})}


def test_THE_SCHEMAS_MOMENTS_ARE_THE_RAISERS_MOMENTS():
    say = say_engine()
    raisers = _raisers_moments()
    assert set(say.SCHEMA["properties"]["moment"]["enum"]) == raisers
    assert set(agenda.RAISE_MOMENTS) == raisers
    assert UNRAISED, "the four openings no raiser asks at"


def test_EVERY_OTHER_WRITERS_VALIDATION_OFFERS_THE_SAME_MOMENTS():
    """The prompt line `mind_say` shows, the inner life's IDEA vocabulary, and
    `Item` itself, which every faculty's writer constructs."""
    from brain.mind_loop import inner_life

    say = say_engine()
    raisers = _raisers_moments()
    shown = say.prepare(None, 0.0, context={"name": "Ryan", "target": ME}).user
    line = next(p for p in shown.splitlines()
                if p.startswith("The moments a want can wait for"))
    assert set(line.split(":", 1)[1].strip().split(", ")) == raisers
    assert set(inner_life._moments().split(", ")) == raisers
    for name in UNRAISED:
        with pytest.raises(ValueError):
            agenda.Item(subject="the kettle", origin="intention", best_moment=name)
    for name in raisers:
        assert agenda.Item(subject="the kettle", origin="intention",
                           best_moment=name).best_moment == name


@pytest.mark.asyncio
@pytest.mark.parametrize("name", UNRAISED)
async def test_A_mind_say_CALL_NAMING_AN_UNRAISED_MOMENT_IS_REFUSED(store, name):
    now = anchor(store)
    seed_room(store, now)
    moment(store, now)
    task, sent = build(store, now, one(moment=name))

    out = await task.tick()

    assert out["outcome"] == "refused" and out["refused"] == "bad moment", out
    assert len(sent) == 1
    assert items(store) == [], "a refused object writes nothing"
    assert task.health()["refused_by"] == {"bad moment": 1}


def _persist(store: Any, now: float, *, origin: str, best_moment: str,
             target: str | None = ME, subject: str = "the tide tables") -> str:
    """An item as an older build wrote it: the row, saved without a load."""
    item = agenda.Item(subject=subject, origin=origin, target=target)
    row = item.as_row(now=now - 600.0)
    row["best_moment"] = best_moment
    state = agenda.empty_state()
    state["items"] = [row]
    agenda.save(store, state)
    return item.ident()


def _lifecycle(store: Any, event: str) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", order="id asc", limit=500)
            if isinstance(r.get("json"), dict) and r["json"].get("event") == event]


@pytest.mark.parametrize("name", UNRAISED)
def test_A_PERSISTED_ITEM_ON_AN_UNRAISED_MOMENT_BECOMES_DUE_AT_THE_NEXT_ATTENTIVE_EPISODE(
        store, name):
    now = anchor(store)
    ident = _persist(store, now, origin="ritual", best_moment=name)
    assert _lifecycle(store, agenda.EVENT_MOMENT_ANY) == []

    state = agenda.load(store, now=now)

    due = agenda.due(state, now=now, moment=agenda.MOMENT_ATTENTIVE, present=[ME])
    assert [r["id"] for r in due] == [ident]
    [row] = state["items"]
    assert row["best_moment"] == agenda.MOMENT_ANY
    assert row[agenda.ASKED_MOMENT_FIELD] == name, "what it asked for is kept"
    rows = _lifecycle(store, agenda.EVENT_MOMENT_ANY)
    assert len(rows) == 1 and rows[0]["best_moment"] == name, rows
    assert rows[0]["agenda_ref"] and "tide" not in str(rows[0])

    again = agenda.load(store, now=now + 60.0)
    assert len(_lifecycle(store, agenda.EVENT_MOMENT_ANY)) == 1, "once, not every load"
    assert [r["id"] for r in again["items"]] == [ident], "nothing deleted"


@pytest.mark.asyncio
async def test_PASSED_OVER_NO_LONGER_COUNTS_MOMENT_FOR_A_DELIBERATION_ITEM(store):
    """A deliberation item an older build kept at `arrival`: before 376 it sat
    in `passed_over["moment"]`; now it is the item due, and `moment` is never
    a reason."""
    now = anchor(store)
    seed_room(store, now)
    say = say_engine()
    ident = _persist(store, now, origin=say.ORIGIN, best_moment=agenda.MOMENT_ARRIVAL,
                     subject="how the landlord visit went")
    task, sent = build(store, now, nothing())

    out = await task.tick()

    health = task.health()
    assert agenda.DUE_MOMENT not in health["passed_over"], health
    assert out["why"] == "item due" and out["item"] == ident, out
    assert sent == []
