"""Brief 874: an afterthought's "his" after a person it knows is spoken.

873 gave the unprompted line's third-person check the people it knows
(`known_names.read`, off the loop in `l4.precheck_run`). The afterthought's
follow-up is judged by its own drop (`Afterthought.guard` -> `drop_reason` ->
`third_person`), which still knew nobody: a follow-up that OPENS with a person
it knows ("Marco finished his deck ...") read the sentence-initial name as no
name and refused the line as speaking of him in the third person. Now the
offer reads the same `known_names.read` on its worker thread (`_offer`) and the
guard hands those names to the drop.

No model, no sleep: the gateway, the check and the tools are 660's doubles,
ordered by events; the store is a temp-file `Store` holding one person.
"""

from __future__ import annotations

import pytest
from brain.store import Store
from brain.store.read_ahead import on_the_loop
from brain.turn import afterthought as at_mod

from tests.rules.test_646_after_a_reply_it_may_add_one_thing import items
from tests.rules.test_660_the_follow_ups_that_are_not_corrections_get_better import (
    drops,
    exchange,
    follow_up,
    rig,
    verdict,
)

THIRD = "third_person"

HEARD = "Did the game night go well?"
REPLY = "[EMOTION:happy] It did. The new relic deck was the story of the night."
#: Opens with a person it knows (sentence-initial, so the line alone does
#: not show it is a name), then "his": the deck is Marco's.
FOLLOW = "Marco finished his relic deck before the last round, which is why it won."
#: No other name at all, and "he": him, in the third person.
FOLLOW_HIM = "He built the relic deck that won, so he must be pleased with it."
GIST = "Marco finished the relic deck before the last round."
BEARS = "The new relic deck was the story of the night."


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-874.db") as handle:
        handle.set("state", "mind.people",
                   {"json": {"version": 1, "people": {
                       "marco": {"display": "Marco", "aliases": []}}}},
                   writer="mind.people")
        yield handle


def test_the_drop_reads_the_people_it_knows():
    """The pure drop: with Marco known the line is his; without, it is not."""
    assert at_mod.drop_reason(FOLLOW, REPLY, who="Ryan", heard=HEARD) == THIRD
    assert at_mod.drop_reason(FOLLOW, REPLY, who="Ryan", heard=HEARD,
                              known=frozenset({"marco"})) == ""


@pytest.mark.asyncio
async def test_an_afterthought_naming_a_stored_person_then_his_is_spoken(store):
    engine, _gateway, after = rig(store, reply=REPLY, follow_up=FOLLOW,
                                  check=verdict("correction", GIST, bears_on=BEARS))
    await exchange(engine, after, HEARD)
    _run_id, said = await follow_up(engine, store, after)
    assert drops(store) == [], drops(store)
    assert said.strip() == FOLLOW


def test_guard_no_other_name_and_he_is_still_refused_with_people_known():
    assert at_mod.drop_reason(FOLLOW_HIM, REPLY, who="Ryan", heard=HEARD,
                              known=frozenset({"marco"})) == THIRD


@pytest.mark.asyncio
async def test_guard_an_afterthought_of_he_alone_is_still_dropped(store):
    engine, _gateway, after = rig(store, reply=REPLY, follow_up=FOLLOW_HIM,
                                  check=verdict("correction", GIST, bears_on=BEARS))
    await exchange(engine, after, HEARD)
    run_id, said = await follow_up(engine, store, after)
    assert said.strip() == ""
    (drop,) = drops(store)
    assert drop["run_id"] == run_id and drop["reason"] == THIRD
    assert items(store) == [], "never retried"


@pytest.mark.asyncio
async def test_the_people_it_knows_are_read_off_the_loop(store, monkeypatch):
    """798's guard (`read_ahead.on_the_loop`) on `known_names.read`: the
    afterthought's path reads the people it knows (the arm's subject), and
    never on the loop's thread."""
    from brain.social import known_names

    real = known_names.read
    where = {"on": 0, "off": 0}

    def read(store_, *, room, robot_names):
        where["on" if on_the_loop() else "off"] += 1
        return real(store_, room=room, robot_names=robot_names)

    monkeypatch.setattr(known_names, "read", read)
    engine, _gateway, after = rig(store, reply=REPLY, follow_up=FOLLOW,
                                  check=verdict("correction", GIST, bears_on=BEARS))
    await exchange(engine, after, HEARD)
    _run_id, said = await follow_up(engine, store, after)
    assert where["off"] >= 1, "the people it knows were never read: no subject"
    assert where["on"] == 0, where
    assert said.strip() == FOLLOW
