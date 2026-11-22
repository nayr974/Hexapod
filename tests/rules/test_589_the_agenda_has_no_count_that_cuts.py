"""BRIEF 589: the agenda has no count that cuts.

585 found `agenda.add`'s cap (24) cutting every question in the write that
added it, and made the cap count only the items that can age out; the cap
still stood. 589 removes it (decisions 83 and 187: no hard counters, timers or
caps, pressure only). What keeps the agenda from growing without end is what
already existed: a want decays, and an item leaves by its own rule -- it ages
out (`sweep`, its shelf or its must-by) or it is met (`drop`, its faculty
closed its row: a `once` intention fired, a beat claimed, a finding told).

The readers take the agenda by want: the moment (the one social decider) is
offered every due item, the highest want first (`agenda.due`'s order); the
deliberation's prompt (`mind.say`) shows the `say.AGENDA_SHOWN` highest wants
for the person, a view of the list and not a cut of it.

Every instant is derived from a row this file seeds.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from brain.mind_loop import say as say_task
from brain.social import moment as moment_mod
from brain.store import Store
from mind.common import DEFAULT_TZ

from mind import agenda
from mind import say as say_engine
from tests.rules.test_380_a_scene_event_reaches_the_mind import seeded_now

FORTY = 40
WHO = "id:Ryan"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-589.db") as handle:
        yield handle


def _forty(store, wall: float) -> dict:
    """Forty wants, the OLDEST the most wanted: item 0 is added first and is
    worth the most, item 39 last and worth the least. A count that cut the
    oldest would cut the highest wants first."""
    state = agenda.load(store, now=wall)
    for i in range(FORTY):
        agenda.add(state, agenda.Item(subject=f"want number {i}", origin="intention",
                                      target=WHO, value_asked=20.0 - i * 0.25),
                   now=wall + i)
    assert agenda.save(store, state)
    return agenda.load(store, now=wall + FORTY)


def _task(store, wall: float):
    """The moment task as the app builds it (585's `_task`)."""
    from tests.rules.test_social_initiate import _Answerer

    moment = moment_mod.Moment(store, rest=None, clock=lambda: 1000.0, wall=lambda: wall)
    gate = moment_mod.Gate(store, moment, clock=lambda: 1000.0, wall=lambda: wall,
                           rng=None)
    return moment_mod.MomentTask(store, moment, answerer=_Answerer(), gate=gate,
                                 clock=lambda: 1000.0)


def test_forty_items_added_all_forty_are_on_the_agenda(store):
    """RED on pre-589 code: `add` cut the list to `CAP` (24), oldest first.
    MUTATION: restore the cap loop in `add`."""
    wall = seeded_now(store)
    state = _forty(store, wall)
    assert agenda.count(state) == FORTY
    assert {r["subject"] for r in state["items"]} == {
        f"want number {i}" for i in range(FORTY)}


def test_the_decider_is_offered_the_highest_wants(store):
    """The moment is offered every due item, the highest want first; the
    deliberation's prompt shows the `AGENDA_SHOWN` highest wants for him.
    RED on pre-589 code: the cap had cut the oldest -- here the highest -- so
    the decider was offered 24 and never the best of them, and the prompt
    showed the list's first six in the order they were added, not by want.
    MUTATION: restore the cap loop in `add`; or slice the prompt's agenda in
    list order."""
    wall = seeded_now(store)
    _forty(store, wall)
    now = wall + FORTY + 1.0

    offered = _task(store, now)._agenda_candidates(
        {"people": [{"who": WHO, "attentive": False}]}, now)
    values = [c.value for c in offered]
    assert len(offered) == FORTY
    assert values == sorted(values, reverse=True)
    assert offered[0].meta.get("agenda_id") == f"intention:{WHO}:want number 0"

    #: The deliberation's prompt, built as `SayTask` builds it this tick. The
    #: list is shuffled out of want order first, as `add` keeps it (by
    #: `created_ts`) once an upsert or an older finding sits ahead.
    state = agenda.load(store, now=now)
    state["items"] = list(reversed(state["items"]))
    task = say_task.SayTask(SimpleNamespace(store=store, now=lambda: now))
    context = task.context(WHO, "arrival:Ryan", state, now, DEFAULT_TZ)
    shown = context["agenda"][:say_engine.AGENDA_SHOWN]
    assert shown == [f"want number {i}" for i in range(say_engine.AGENDA_SHOWN)]
    prompt = say_engine.prepare(store, now, context=context).user
    block = prompt.split("Already on your list to bring up with them:\n", 1)[1]
    listed = [line[2:] for line in block.splitlines() if line.startswith("- ")]
    assert listed == shown


def test_an_item_leaves_only_by_its_own_ageing_or_being_met(store):
    """Forty more adds cut nothing. An item leaves when its shelf runs out
    (`sweep`, with its `agenda.expired` row at the collect) or when it is met
    (`drop`, its faculty closed its row) -- and by nothing else. RED on
    pre-589 code: the second forty pushed the first out with no row and with
    no shelf run out. MUTATION: restore the cap loop in `add`."""
    wall = seeded_now(store)
    state = _forty(store, wall)
    #: A short-shelf want among them, and forty more after it.
    agenda.add(state, agenda.Item(subject="a passing thought", origin="expectation"),
               now=wall + FORTY)
    for i in range(FORTY):
        agenda.add(state, agenda.Item(subject=f"later want {i}", origin="intention",
                                      value_asked=1.0), now=wall + FORTY + 1.0 + i)
    assert agenda.count(state) == 2 * FORTY + 1
    assert agenda.save(store, state)

    #: Met: the faculty closed its row and the item is retracted.
    state = agenda.load(store, now=wall + 2 * FORTY + 2.0)
    assert agenda.drop(state, f"intention:{WHO}:want number 3")
    assert agenda.save(store, state)

    #: Aged: past the expectation's shelf, the collect sweeps it with its row.
    passing = agenda.SHELF_LIFE_S["expectation"]
    agenda.collect(store, now=wall + FORTY + passing + 1.0)
    state = agenda.load(store, now=wall + FORTY + passing + 1.0)
    left = {r["subject"] for r in state["items"]}
    assert "a passing thought" not in left
    assert "want number 3" not in left
    assert left == ({f"want number {i}" for i in range(FORTY) if i != 3}
                    | {f"later want {i}" for i in range(FORTY)})
    expired = [r["json"] for r in store.query("ledger", order="id asc")
               if (r.get("json") or {}).get("event") == agenda.EVENT_EXPIRED]
    assert [e.get("origin") for e in expired] == ["expectation"], expired
