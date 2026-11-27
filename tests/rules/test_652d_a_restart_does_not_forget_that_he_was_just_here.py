"""BRIEF 652d: a restart does not forget that he was just here.

THE LIVE CASE (gx10-1, read-only): the brain + perception restart at
02:10:10Z on 11-27 (652's first boot, commit 6d5b7094). His `person.leave`
was 02:09:56Z, his `person.enter` 02:20:04Z, and between them 47 voice lines
on `reachy` were refused `addressing:nobody-visible` (ledger
`source='gateway'`, `kind='gate'`, every one `detail.addressing.room =
nobody-visible`), 12 of them inside two minutes of the leave. Not one look
was sent: no `look back` line in brain.log, no `body.gaze_hold` row from
02:04:30 to 02:20:07Z. Both processes forget at their start:
`perception/room.py` began `_last_present_ts = None` and its roster empty
(people are not rehydrated), and the brain's `Sighting` began empty -- no
stamp, so no grace, and no bearing, so `look_back.look_wanted` was False and
condition (b) was never asked: "I know nothing" was read as "empty".

THE FIX. Perception seeds `last_present_ts` at its start from the store's
`state.room_now` row and its newest person `entities` row (one read, before
the first tick). The brain seeds its sighting from the newest person
`entities` rows (`last_seen`, and the body-frame bearing when that sighting
is inside the buffer), else the newest `person.enter`/`person.leave`. And
with nothing at all to seed from, the buffer counts from the process's own
start, a blind reading restarting it (planning's ruling).

Every clock derives from a row this file seeds; no date literal, no sleep.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from brain.turn import Admission
from brain.turn.gates import VOICE_PRESENCE_GRACE_S

from tests.rules.test_643_with_nobody_in_view_it_answers_only_to_its_name import (
    addressing,
    question_waiting,
    store,  # noqa: F401 -- the fixture
)
from tests.rules.test_652_looking_away_is_not_an_empty_room import (
    AWAY,
    HIM,
    LINE,
    NAMED,
    Head,
    admitted,
)
from tests.rules.test_perception_room import Rig as PerceptionRig

GRACE = "recent-presence-grace"
NOBODY = "nobody-visible"
#: Inside two minutes of the leave, as the 12 were; and ten minutes gone.
UNSEEN_S = 20.0
GONE_S = 600.0


def iso(epoch: float) -> str:
    return (dt.datetime.fromtimestamp(epoch, dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def restarted(store, *, gone_s: float | None, entity: bool = True,  # noqa: F811
              leave: bool = False, room_stamp: bool = False) -> Head:
    """A brain just started: a fresh gate stack, the room fresh, the camera
    working, nobody in the picture, the head away from where he sat, and the
    roster empty (perception restarted too). What the store still holds from
    before is what the test names."""
    rig = Head(store)
    question_waiting(store)
    rig.last_present = None
    rig.him_seen = None
    rig.head = AWAY
    rig.room.pop("roster", None)
    if gone_s is not None:
        seen = rig.wall - gone_s
        if entity:
            store.set("entities", "id:Ryan", {
                "kind": "person", "label": "Ryan", "last_seen": iso(seen),
                "confidence": 0.0, "source": "head", "frame": "head_camera",
                "body_yaw_deg": HIM, "yaw_frame": "body", "head_yaw_deg": HIM},
                writer="perception.room")
        if leave:
            store.append("ledger", {"source": "perception", "json": {
                "event": "person.leave", "at": iso(seen), "key": "id:Ryan",
                "identity": "Ryan"}}, writer="perception.room")
        if room_stamp:
            rig.last_present = seen
    rig.empty()
    seed = getattr(rig.stack, "seed_look_back", None)  # absent before 652d
    if seed is not None:
        seed()
    return rig


def fresh_and_empty(rig: Head, seconds: float, *, step: float = 10.0) -> None:
    """Fresh frames with nobody in them, observed as the store hook does."""
    end = rig.elapsed + seconds
    while rig.elapsed < end:
        rig.advance(step)
        rig.empty()
        rig.stack.observe_room()


# ------------------------------------------------ 1. the 02:10Z case


@pytest.mark.asyncio
async def test_THE_02_10_CASE_restarted_both_with_him_unseen_twenty_seconds_he_is_answered(store):  # noqa: F811
    """Perception and the brain restarted together, him last in the picture
    20 s before. RED on aea86888: perception published `last_present_ts`
    None, the brain read the room empty, the line was refused as the 12 were.
    MUTATION: `RoomStage.seed_last_present` reading nothing."""
    rig = Head(store)
    question_waiting(store)
    rig.last_present = None
    rig.him_seen = None
    seen = rig.wall - UNSEEN_S
    #: the last row the old perception wrote, as the store keeps it
    store.set("state", "room_now", {"json": {
        "ts": iso(seen), "camera_ok": True, "people": 1, "unknowns": 0,
        "n_present": 1, "last_present_ts": iso(seen)}}, writer="perception.room")
    #: the new perception: its first tick, nobody in the picture
    perception = PerceptionRig(store=store)
    perception.wall[0] = rig.wall
    seed = getattr(perception.room, "seed_last_present", None)
    if seed is not None:
        seed()
    perception.tick()
    assert perception.payload["n_present"] == 0
    assert perception.payload["last_present_ts"] == iso(seen)

    assert await rig.say(LINE) is not Admission.DROPPED
    assert addressing(store)["room"] == GRACE


@pytest.mark.asyncio
async def test_a_brain_restart_seeds_him_and_looks_back_at_his_seeded_bearing(store):  # noqa: F811
    """Planning (a): the brain's sighting is seeded from his `entities` row,
    so his voice at 20 s is answered AND the head is sent to the seeded
    bearing -- the look that never fired at 02:10-02:18Z. RED on aea86888
    (refused, no look). MUTATION: `GateStack.seed_look_back` a no-op."""
    rig = restarted(store, gone_s=UNSEEN_S)
    assert await admitted(rig)
    assert addressing(store)["room"] == GRACE
    assert rig.looks == [("id:Ryan", HIM)]


@pytest.mark.asyncio
@pytest.mark.parametrize("gone_s, answered", [(UNSEEN_S, True), (GONE_S, False)])
async def test_with_no_entity_row_the_newest_leave_is_the_stamp(store, gone_s, answered):  # noqa: F811
    """The grace falls back to the newest `person.leave` / `person.enter`
    when no row says when he was seen: 20 s ago he is answered (RED on
    aea86888); ten minutes ago the room is empty at once, not held for the
    start's two minutes. MUTATION: drop the ledger fallback in
    `seed_look_back` (the ten-minute arm is then answered)."""
    rig = restarted(store, gone_s=gone_s, entity=False, leave=True)
    assert await admitted(rig) is answered
    assert addressing(store)["room"] == (GRACE if answered else NOBODY)


# ------------------------------------------------ 2. the twin: gone is gone


@pytest.mark.asyncio
async def test_the_twin_gone_ten_minutes_a_restart_does_not_hold_him_present(store):  # noqa: F811
    """Seeded from rows ten minutes old (his entity row, perception's seeded
    stamp): the room is 643's empty room at once, no look is owed, and only
    the name is answered. A CONTROL: green on aea86888 too (it refused
    everything); it is what keeps the seed honest. MUTATION: seed the bearing
    whatever its age (`look_back.seeded` without the buffer bound) -- then
    `cannot-see` holds him present on a direction nobody will look at."""
    rig = restarted(store, gone_s=GONE_S, room_stamp=True)
    rig.empty()
    assert await rig.say(LINE) is Admission.DROPPED
    assert addressing(store)["room"] == NOBODY
    assert rig.looks == []
    assert await rig.say(NAMED) is not Admission.DROPPED


# --------------------------- 3. I know nothing is not an empty room


@pytest.mark.asyncio
async def test_an_empty_store_answers_at_thirty_seconds_and_needs_the_name_at_three_minutes(store):  # noqa: F811
    """Planning (b): nothing to seed from. At 30 s after the start his voice
    is answered (RED on aea86888: refused at once on `seen_at` None); after
    two minutes of fresh frames with nobody in them it needs the name.
    MUTATIONS: `look_back.word` returning nobody-visible on no sighting (the
    30 s arm); returning the grace for ever (the three-minute arm)."""
    rig = restarted(store, gone_s=None)
    fresh_and_empty(rig, 30.0)
    assert await admitted(rig)
    assert addressing(store)["room"] == GRACE

    fresh_and_empty(rig, 150.0)
    assert await rig.say(LINE) is Admission.DROPPED
    assert addressing(store)["room"] == NOBODY
    assert await rig.say(NAMED) is not Admission.DROPPED


@pytest.mark.asyncio
async def test_a_blind_spell_is_no_evidence_and_starts_the_count_again(store):  # noqa: F811
    """Two minutes of FRESH frames: a dark camera at 100 s means 80 s of
    evidence at three minutes, and he is still answered. MUTATION:
    `look_back.blind` a no-op."""
    rig = restarted(store, gone_s=None)
    fresh_and_empty(rig, 100.0)
    rig.empty(camera_ok=False)
    rig.stack.observe_room()
    fresh_and_empty(rig, 80.0)
    assert await admitted(rig)
    fresh_and_empty(rig, VOICE_PRESENCE_GRACE_S)
    assert await rig.say(LINE) is Admission.DROPPED


# ------------------------------------------------ 4. perception's own seed


def _previous_room(store, at: float, *, last_present: Any) -> None:  # noqa: F811
    store.set("state", "room_now", {"json": {
        "ts": iso(at), "camera_ok": True, "people": 0, "unknowns": 0,
        "n_present": 0, "last_present_ts": last_present}}, writer="perception.room")


def _seeded_wall(store) -> float:  # noqa: F811
    store.append("ledger", {"source": "replay", "json": {"event": "seed",
                                                        "what": "652d"}},
                 writer="bench-652d")
    row = store.query("ledger", where={"source": "replay"}, order="id desc", limit=1)[0]
    return dt.datetime.fromisoformat(row["ts"].replace("Z", "+00:00")).timestamp()


def _started(store, now: float) -> PerceptionRig:  # noqa: F811
    rig = PerceptionRig(store=store)
    rig.wall[0] = now
    seed = getattr(rig.room, "seed_last_present", None)
    if seed is not None:
        seed()
    rig.tick()
    return rig


def test_perception_takes_the_later_of_the_room_row_and_his_entity_row(store):  # noqa: F811
    """The old process's room row says 90 s ago, his entities row 20 s ago:
    the seed is the later. RED on aea86888 (None). MUTATION: read only the
    room row."""
    now = _seeded_wall(store)
    _previous_room(store, now - 5.0, last_present=iso(now - 90.0))
    store.set("entities", "id:Ryan", {"kind": "person", "label": "Ryan",
                                      "last_seen": iso(now - UNSEEN_S)},
              writer="perception.room")
    rig = _started(store, now)
    assert rig.payload["last_present_ts"] == iso(now - UNSEEN_S)


def test_perception_with_nothing_to_seed_from_says_none(store):  # noqa: F811
    """A CONTROL: no row, no stamp -- nothing is invented."""
    now = _seeded_wall(store)
    _previous_room(store, now - 5.0, last_present=None)
    rig = _started(store, now)
    assert rig.payload["last_present_ts"] is None
