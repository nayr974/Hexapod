"""BRIEF 413: an arrival the frame does not bear is not thought about.

`personality.md` 4 (the inner life) and 2.3 (presence). The read of 2026-11-08
07:31-08:00Z (gx10-1's store, read-only): four inner passes on session
`reachy-iv`, turns 19761/19763/19765/19767, each on "Someone just came into the
room" from a NEW anon key -- `arrival:anon:e4dabb` (ledger 5240949),
`arrival:anon:6db657` (5241771), `arrival:anon:4ab6b6` (5242974),
`arrival:anon:c3ab35` / `52a12b` (5245368 / 5245406) -- while the name-ask
refused beside each on "unconfirmed: 1 in frame, 1 identified" (and once "0 in
frame, 1 identified"): the frame held Ryan and nobody else. Turn 19759, the
`arrival:Ryan` pass at 07:28:20Z, was the one real arrival. Every one of the
five was offered `curiosity.preoccupation-po-1a1b75db432` and the model wrote
"I'm stuck in a loop of my own".

Three rules: (1) a stranger's key arms only when the frame holds more people
than it has identified (the name-ask's numbers) or the key is an identity; an
unborne key is logged `arrival.unborne` and arms nothing; (2) a key that
produced an inner turn in the last hour arms nothing again, counted on
`/health.mind.inner_life.arrivals_suppressed`; (3) a topic offered to a pass in
the last hour is not offered to the next unless its strength rose, and the
offer rotates.

EVERY ROW FROM ITS WRITER: arrivals through `PeopleModel._maybe_arrival_wake`
and `LedgerWakeSink` (352's `arrive`), the room row through `RoomStage.payload`
over a real `PeopleModel` and a `GistStage` fold (`test_presence_name_ask`'s
writers), the topic through `residents.arm_curiosity` as `preoccupation.py`
calls it. Times derive from rows this file seeds; no date literal.
"""

from __future__ import annotations

import logging

import pytest
from brain.mind_loop import inner_life as il
from brain.store import Store
from mind.common import epoch, read_state

from mind import residents
from tests.rules.test_342_the_inner_life_has_eyes import Bench
from tests.rules.test_352_an_arrival_arms_a_look import arrive, arrive_later
from tests.rules.test_presence_name_ask import gist_stage, people_model, write_room

HOUR = 3600.0


@pytest.fixture()
def store(tmp_path):
    """A real store, NOT named `hexapod.db`: gx10-2 must never have one."""
    with Store.open(tmp_path / "bench-413.db") as handle:
        yield handle


def ryan_alone(store, at: float) -> dict:
    """The 2026-11-08 frame: one person in frame, Ryan identified within the
    linger, his own face under an anon key -- the census the name-ask refused
    on ("1 in frame, 1 identified")."""
    row = write_room(store, people_model(ryan_in_view=False),
                     gist_stage("people_in_frame: 1", frame_wall=at - 5.0), wall=at)
    assert row["identity_states"] == {"Ryan": "uncertain"}
    return row


def stranger_beside_him(store, at: float) -> dict:
    """Two in frame and one identified: somebody the frame has not named."""
    row = write_room(store, people_model(ryan_in_view=True),
                     gist_stage("people_in_frame: 2", frame_wall=at - 5.0), wall=at)
    assert row["identity_states"] == {"Ryan": "present"}
    return row


def armed(store) -> dict:
    return dict((read_state(store, il.STATE) or {}).get("armed") or {})


def passes(bench: Bench) -> list[dict]:
    return [r for r in bench.rows() if "run_id" in r]


def health(bench: Bench) -> dict:
    return bench.loop.health()["inner_life"]


# ------------------------------------------------------------- (1) borne


@pytest.mark.asyncio
async def test_an_anon_enter_with_1_in_frame_and_1_identified_arms_nothing_and_logs_unborne(
        store, caplog):
    bench = Bench(store)
    await bench.faculty.run()                           # first sight
    row = arrive(store, name=None, pid="6db657")
    bench.now = epoch(row["ts"])
    ryan_alone(store, bench.now)
    with caplog.at_level(logging.INFO, logger=il.log.name):
        got = await bench.faculty.run()

    assert il.TRIGGER_ARRIVAL not in got["armed"]
    assert il.TRIGGER_ARRIVAL not in armed(store)
    unborne = [r.getMessage() for r in caplog.records if "arrival.unborne" in r.getMessage()]
    assert len(unborne) == 1 and "anon:6db657" in unborne[0], unborne
    assert "1 in frame, 1 identified" in unborne[0]
    assert health(bench).get("arrivals_unborne") == 1

    #: and the mull that follows is not an arrival pass
    out = await bench.faculty.mull()
    assert out.get("trigger") != il.TRIGGER_ARRIVAL
    assert [p["trigger"] for p in passes(bench)] != ["arrival"]


@pytest.mark.asyncio
async def test_the_same_unborne_key_is_logged_once(store, caplog):
    bench = Bench(store)
    await bench.faculty.run()
    first = arrive(store, name=None, pid="4ab6b6")
    bench.now = epoch(first["ts"])
    ryan_alone(store, bench.now)
    with caplog.at_level(logging.INFO, logger=il.log.name):
        await bench.faculty.run()
        again = arrive_later(store, first, name=None, pid="4ab6b6")
        bench.now = epoch(again["ts"]) + 60.0
        ryan_alone(store, bench.now)
        await bench.faculty.run()
    lines = [r for r in caplog.records if "arrival.unborne" in r.getMessage()]
    assert len(lines) == 1
    assert health(bench)["arrivals_unborne"] == 2, "counted each time, logged once"


@pytest.mark.asyncio
async def test_an_anon_enter_with_no_room_reading_is_not_borne(store):
    bench = Bench(store)
    await bench.faculty.run()
    row = arrive(store, name=None, pid="c3ab35")
    bench.now = epoch(row["ts"])
    await bench.faculty.run()                           # no room_now row at all
    assert il.TRIGGER_ARRIVAL not in armed(store)


@pytest.mark.asyncio
async def test_an_identity_enter_arms_whatever_the_frame_says(store):
    bench = Bench(store)
    await bench.faculty.run()
    row = arrive(store, name="Ryan")
    bench.now = epoch(row["ts"])
    ryan_alone(store, bench.now)
    await bench.faculty.run()
    assert armed(store).get(il.TRIGGER_ARRIVAL) == "arrival:Ryan"


@pytest.mark.asyncio
async def test_an_anon_enter_the_frame_bears_arms(store):
    bench = Bench(store)
    await bench.faculty.run()
    row = arrive(store, name=None, pid="7")
    bench.now = epoch(row["ts"])
    stranger_beside_him(store, bench.now)
    await bench.faculty.run()
    assert armed(store).get(il.TRIGGER_ARRIVAL) == "arrival:anon:7"


@pytest.mark.asyncio
async def test_an_unborne_stranger_does_not_replace_a_held_arrival(store):
    bench = Bench(store)
    await bench.faculty.run()
    ryan = arrive(store, name="Ryan")
    bench.now = epoch(ryan["ts"])
    await bench.faculty.run()
    anon = arrive_later(store, ryan, name=None, pid="52a12b")
    bench.now = epoch(anon["ts"])
    ryan_alone(store, bench.now)
    await bench.faculty.run()
    assert armed(store).get(il.TRIGGER_ARRIVAL) == "arrival:Ryan"


def test_the_name_ask_and_the_arrival_read_one_census():
    """The arrival's numbers ARE the name-ask's: one reader."""
    from brain.mind_loop import presence

    assert presence.name_ask_allowed.__code__.co_names.count("frame_census") == 1
    assert "frame_census" in il._arrival_census.__code__.co_names


# ----------------------------------------------------- (2) once per arrival


@pytest.mark.asyncio
async def test_the_same_anon_key_twice_in_an_hour_arms_once(store):
    bench = Bench(store)
    await bench.faculty.run()
    first = arrive(store, name=None, pid="7")
    t = epoch(first["ts"])
    bench.now = t
    stranger_beside_him(store, t)
    got = await bench.faculty.mull()
    assert got["trigger"] == il.TRIGGER_ARRIVAL

    second = arrive_later(store, first, name=None, pid="7")
    bench.now = t + 600.0
    stranger_beside_him(store, bench.now)
    await bench.faculty.run()
    assert il.TRIGGER_ARRIVAL not in armed(store)
    assert second["ts"] > first["ts"]
    assert health(bench)["arrivals_suppressed"] == 1
    out = await bench.faculty.mull()
    assert out.get("trigger") != il.TRIGGER_ARRIVAL
    assert [p["trigger"] for p in passes(bench)].count("arrival") == 1

    #: past the hour the same key is an arrival again
    third = arrive_later(store, second, name=None, pid="7")
    bench.now = t + HOUR + 60.0
    stranger_beside_him(store, bench.now)
    await bench.faculty.run()
    assert armed(store).get(il.TRIGGER_ARRIVAL) == "arrival:anon:7"
    assert third["ts"] > second["ts"]


@pytest.mark.asyncio
async def test_ryan_twice_in_an_hour_is_one_arrival_thought(store):
    bench = Bench(store)
    await bench.faculty.run()
    first = arrive(store, name="Ryan")
    t = epoch(first["ts"])
    bench.now = t
    assert (await bench.faculty.mull())["trigger"] == il.TRIGGER_ARRIVAL
    arrive_later(store, first, name="Ryan")
    bench.now = t + 900.0
    await bench.faculty.run()
    assert il.TRIGGER_ARRIVAL not in armed(store)


@pytest.mark.asyncio
async def test_a_refused_engine_call_is_not_a_turn_and_spends_no_hour(store):
    bench = Bench(store)
    await bench.faculty.run()
    first = arrive(store, name="Ryan")
    t = epoch(first["ts"])
    bench.now = t

    async def refused(turn):
        return None, "busy"

    real = bench.loop.engine.submit
    bench.loop.engine.submit = refused
    await bench.faculty.mull()
    bench.loop.engine.submit = real
    arrive_later(store, first, name="Ryan")
    bench.now = t + 300.0
    await bench.faculty.run()
    assert armed(store).get(il.TRIGGER_ARRIVAL) == "arrival:Ryan"


# ------------------------------------------------ (3) not chewed twice


def doze_topic(store, at: float, *, arm_id: str = "preoccupation-po-1a1b75db432",
               question: str = ("Repeated cycles of dozing and waking suggest an "
                                "unresolved need for rest or a system loop."),
               salience: float = 0.5) -> str:
    """The 11-08 topic, armed the way `preoccupation.py` arms it."""
    from mind import preoccupation

    key = residents.arm_curiosity(
        store, now=at, faculty="preoccupation", kind=residents.KIND_PREOCCUPATION,
        arm_id=arm_id, question=question, watch_terms=["dozing"],
        refractory_s=preoccupation.OPPORTUNITY_REFRACTORY_S,
        expires_in_s=preoccupation.ARM_TTL_S, about=preoccupation.ARM_ABOUT)
    from tests.rules.test_369_a_topic_is_worked_on_before_it_is_brought_up import (
        row_of,
        seed,
    )

    seed(store, key, {**row_of(store, key), "salience": salience, "last_decay_ts": at})
    return key


def offered(bench: Bench, index: int, key: str) -> bool:
    return key in bench.frame(index)


@pytest.mark.asyncio
async def test_a_preoccupation_offered_at_T_is_not_offered_at_T_plus_10_and_is_at_T_plus_61(
        store):
    bench = Bench(store)
    t = bench.now
    key = doze_topic(store, t)
    await bench.faculty.mull("act")
    assert offered(bench, -1, key)

    bench.now = t + 600.0
    await bench.faculty.mull("act")
    assert not offered(bench, -1, key), "chewed twice inside the hour"

    bench.now = t + 61 * 60.0
    await bench.faculty.mull("act")
    assert offered(bench, -1, key)
    assert health(bench).get("offers_held") == 1


@pytest.mark.asyncio
async def test_the_offer_rotates_through_the_live_set(store):
    bench = Bench(store)
    t = bench.now
    doze = doze_topic(store, t, salience=0.8)
    other = doze_topic(store, t, arm_id="preoccupation-po-2b2c", salience=0.4,
                       question="Whether the hall light flickers only at dusk.")
    await bench.faculty.mull("act")
    assert offered(bench, -1, doze) and not offered(bench, -1, other)
    bench.now = t + 600.0
    await bench.faculty.mull("act")
    assert offered(bench, -1, other) and not offered(bench, -1, doze)


@pytest.mark.asyncio
async def test_a_preoccupation_whose_strength_rose_is_offered_again(store):
    bench = Bench(store)
    t = bench.now
    key = doze_topic(store, t, salience=0.5)
    await bench.faculty.mull("act")
    doze_topic(store, t + 300.0, salience=0.7)          # reinforced
    #: BRIEF 484 (10): the rise must clear the offer's decaying bar, so a
    #: 40% rise is offered again inside the hour, though not at once.
    bench.now = t + 600.0
    await bench.faculty.mull("act")
    assert not offered(bench, -1, key)
    bench.now = t + 0.6 * 3600.0
    await bench.faculty.mull("act")
    assert offered(bench, -1, key)


# ------------------------------------------ the morning, replayed on the bench


@pytest.mark.asyncio
async def test_the_four_turn_morning_replayed_is_one_turn(store):
    """07:28 `arrival:Ryan`, then four anon keys for his own face while the
    frame said 1 in frame and 1 identified, each followed by the gate's mull,
    and the doze topic live throughout. Before: five arrival passes, each
    offered the doze topic. After: ONE arrival pass, and the doze topic is
    offered to it and to no pass after it inside the hour."""
    bench = Bench(store)
    await bench.faculty.run()
    t0 = bench.now
    key = doze_topic(store, t0)
    prior = arrive(store, name="Ryan")
    bench.now = t0 + 1.0
    await bench.faculty.mull()
    offsets = (197.0, 539.0, 707.0, 1940.0)            # 07:31:37, 07:37:19, 07:40:07, 08:00:40
    for pid, offset in zip(("e4dabb", "6db657", "4ab6b6", "c3ab35"), offsets, strict=True):
        prior = arrive_later(store, prior, name=None, pid=pid)
        bench.now = t0 + offset
        ryan_alone(store, bench.now)
        await bench.faculty.mull()

    rows = passes(bench)
    assert [r["trigger"] for r in rows].count("arrival") == 1, [r["trigger"] for r in rows]
    assert offered(bench, 0, key)
    assert not any(offered(bench, i, key) for i in range(1, len(bench.pass_gateway.requests)))
    assert health(bench)["arrivals_unborne"] == 4
