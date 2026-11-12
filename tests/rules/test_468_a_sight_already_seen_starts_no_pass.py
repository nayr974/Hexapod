"""BRIEF 468: a sight already seen starts no pass.

From 466's present hour (from 21:43:16Z 2026-11-12): 49 thoughts in about
thirty minutes, 40 of them `nothing`, "Ryan is looking at me, waiting" eight
times -- 466's bar lowered the strength a thought was given and did not stop
the pass -- and "a stranger sits beside Ryan" at 5 while he sat alone. Here:

1. THE INPUT IS CHECKED BEFORE THE CALL: a change whose description overlaps
   one already put to a pass this visit starts nothing and is counted `seen`;
   the visit ends on his leaving or a new named arrival, never on a clock;
   his speech is never `seen`.
2. THE BAR GATES where the pass is started, and can rise past every kind's
   salience but his speech's.
3. NO PHANTOM: an unnamed face beside a named person is not in the prompt.
4. `/health.subconscious` counts `seen` and `below_bar` for the robot-day.

Every instant is derived from a row this file seeds; no date literal. The
Tier B client is faked; no model is called.
"""

from __future__ import annotations

import asyncio

import pytest
from mind.common import append_ledger

from .test_457_the_subconscious_notices import (
    bench,
    present,
    said,
    sc,
    sev,
    store,  # noqa: F401 - the fixture
    user_text,
)


def look(store_, who: str = "Ryan") -> int:
    return append_ledger(store_, "social", {
        "event": "social.opening", "kind": "attentive_episode", "who": who,
        "strength": 1.0}, writer="test")


def person(store_, event: str, *, identity: str | None = "Ryan",
           key: str = "id:ryan") -> int:
    return append_ledger(store_, "perception", {
        "event": event, "identity": identity, "key": key}, writer="test")


async def settle(fac) -> None:
    await fac.run()
    if fac._task is not None:
        await fac._task


#: Ten changes with no content word in common: none is a sighting of another.
DOINGS = ("types at the keyboard", "reads the screen", "stretches both arms",
          "scratches an eyebrow", "leans on one elbow", "yawns widely",
          "rubs tired eyes", "taps a pencil", "hums quietly", "drums fingers")


# --------------------------------------------- (1) a sight already seen


@pytest.mark.asyncio
async def test_a_second_look_in_one_visit_starts_no_pass_and_after_he_leaves_and_returns_one_does(
        store):  # noqa: F811
    """WHAT REDS THIS (466's hour): "Ryan is looking at me, waiting" eight
    times -- each look came after another change, so the scene key differed,
    and each was put to the model again."""
    mod = sc()
    fac, gw, _box = bench(store, [])
    look(store)
    await settle(fac)
    assert len(gw.calls) == 1
    sev(store, "Ryan types at the keyboard")
    await settle(fac)
    assert len(gw.calls) == 2
    look(store)
    await settle(fac)
    assert len(gw.calls) == 2, "the same look, this visit, was put to the model again"
    assert fac.health()[mod.SEEN] == 1
    #: He leaves and comes back: a new visit, and the look is new again.
    person(store, "person.leave")
    await settle(fac)
    person(store, "person.enter")
    await settle(fac)
    calls = len(gw.calls)
    look(store)
    await settle(fac)
    assert len(gw.calls) == calls + 1, "after he left and returned the look starts a pass"
    assert set(fac.health()) == mod.HEALTH_KEYS


# ------------------------------------------------------- (2) the bar gates


@pytest.mark.asyncio
async def test_a_kind_at_a_raised_bar_starts_no_pass_for_an_event_under_it(
        store):  # noqa: F811
    """WHAT REDS THIS: an event admitted while a pass was in flight started
    the next pass after that pass ended `nothing` and raised the bar; and the
    bar stopped at 0.6, under a look's 0.7, so a kind that yields `nothing`
    every time never stopped starting passes."""
    mod = sc()
    gate = asyncio.Event()
    gate.set()
    fac, gw, _box = bench(store, [], gate=gate)
    base = fac.bar(mod.EV_SEV)
    for doing in DOINGS[:4]:
        sev(store, f"Ryan {doing}", salience=0.7)
        await settle(fac)
    assert len(gw.calls) == 4
    four = fac.bar(mod.EV_SEV)
    assert four == pytest.approx(base + 4 * mod.HABIT_STEP)
    #: The fifth pass is in flight; a change just over the bar as it stands
    #: arrives and waits.
    gate.clear()
    sev(store, f"Ryan {DOINGS[4]}", salience=0.7)
    await fac.run()
    await asyncio.sleep(0.01)
    sev(store, "a parcel slides off the shelf", salience=four + 0.05)
    await fac.run()
    assert len(fac.waiting) == 1
    gate.set()
    await fac._task
    #: The fifth `nothing` raised the bar past it: no pass for it.
    assert fac.bar(mod.EV_SEV) == pytest.approx(base + 5 * mod.HABIT_STEP)
    assert len(gw.calls) == 5, "an event under the raised bar started a pass"
    assert fac.waiting == []
    assert fac.health()[mod.BELOW_BAR] == 1
    #: Five more `nothing`: the bar climbs past every salience a camera row
    #: is likely to carry.
    for doing in DOINGS[5:]:
        sev(store, f"Ryan {doing}", salience=1.0)
        await settle(fac)
    assert len(gw.calls) == 10
    assert fac.bar(mod.EV_SEV) > 0.9
    sev(store, "a window bangs open in the wind", salience=0.9)
    await settle(fac)
    assert len(gw.calls) == 10, "a strong-enough change under the raised bar started a pass"
    assert fac.health()[mod.BELOW_BAR] == 2
    assert fac.health()["bar"][mod.EV_SEV] == pytest.approx(fac.bar(mod.EV_SEV))


@pytest.mark.asyncio
async def test_his_speech_always_starts_a_pass(store):  # noqa: F811
    """His words are never `seen` and never barred by habit: the same
    question, asked eight times and answered `nothing` each time, starts
    eight passes and leaves his bar at the rest bar (466 raised it)."""
    mod = sc()
    fac, gw, _box = bench(store, [])
    base = fac.bar(mod.EV_HIS_TURN)
    for _ in range(8):
        said(store, "are you there")
        await settle(fac)
    assert len(gw.calls) == 8
    assert fac.bar(mod.EV_HIS_TURN) == base, "his speech was barred by habit"
    assert fac.health()[mod.SEEN] == 0 and fac.health()[mod.BELOW_BAR] == 0


# ----------------------------------------------------------- (3) no phantom


ROOM_WITH_ANON = ("Ryan and one person not yet introduced are here.\n"
                  "- Ryan (person), seen 1 s ago\n"
                  "- anon:5e25b8 (person), seen 2 s ago")


@pytest.mark.asyncio
async def test_an_unnamed_pid_beside_a_named_person_is_absent_from_the_rendered_prompt(
        store):  # noqa: F811
    """WHAT REDS THIS (466's hour): "a stranger sits beside Ryan" at 5 while
    he sat alone -- his own face minted an anon id, and HERE said so."""
    mod = sc()
    fac, gw, box = bench(store, [])
    fac._room_text = lambda _now: ROOM_WITH_ANON
    present(store, box[0], names=("Ryan",), unknowns=1)
    person(store, "person.enter", identity=None, key="anon:5e25b8")
    sev(store, "Ryan leans back in the chair")
    await settle(fac)
    assert len(gw.calls) == 1
    text = user_text(gw.calls[0])
    for word in ("stranger", "anon:", "unfamiliar", "not yet introduced"):
        assert word not in text, f"{word!r} told to the model beside Ryan"
    assert "Ryan is here." in text and "- Ryan (person)" in text
    #: Nobody named: an unnamed arrival is told as before.
    fac2, gw2, box2 = bench(store, [])
    fac2._room_text = lambda _now: "One person not yet introduced is here."
    present(store, box2[0], names=(), unknowns=1)
    person(store, "person.enter", identity=None, key="anon:77aa01")
    await settle(fac2)
    assert len(gw2.calls) == 1
    text = user_text(gw2.calls[0])
    assert "someone unfamiliar came in" in text and "a stranger" in text
    assert mod.without_phantoms(ROOM_WITH_ANON, []) == ROOM_WITH_ANON
