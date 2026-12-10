"""TASK 318: alone, the robot has its own business. `personality.md` 4.4, 3.1.

**THE DEFECT, which is a picker with no caller.** Section 14's 4.4 row read
NOT BUILT: *nothing chooses an activity*. Verified at the source before this
file was written -- no module under `brain/` or `mind/` held a weight, a
damper or an availability predicate over the four activities, and measured
read-only on gx10-1 2026-10-30: `state` holds no `mind.activity` key (`select
key from state where key like 'mind.activity%'` -> 0 rows) and `ledger` holds
no `activity.start` or `activity.stop` row (`source='social'`,
`$.event like 'activity.%'` -> 0). `OPENNESS_ABSORBED` -- "in its own
activity" -- has been in the vocabulary and unreachable since results 132's
addendum, whose comment says it waits for "a later faculty with a stable
reading".

**NOBODY PLAYS MUSIC HERE** (CLAUDE.md, "THE ROBOT'S SESSION"). No arm in
this file touches a Roon core, a transport or a zone. The music arms drive the
PURE rule (`music_refusal`) and a FAKE tool that records the calls it was
asked to make; the robot's own first play is the production event and is read
afterwards as an `activity.start` row.

**NO DATE LITERAL IS A DEADLINE.** `SEEDED_ON` is the day the fixtures' rows
are created, and every instant below is derived from it AND from the rule's
own constants: the in-window instant is `MUSIC_FROM_H + 1`, the early one is
`MUSIC_FROM_H - 1` and the late one is `MUSIC_TO_H`. So an arm is a fact
about his rule and not about the hour somebody typed -- move the rule and the
arms move with it.

**THE FIXTURES CALL THE WRITERS.** The last-played row comes from
`mind.music.scrobble`, the drives row from `mind.drives.levels` through
`write_state`, the mood anchor from `mind.mood`'s own state, the agenda item
from `inner_life.apply_effects`. Nothing here assigns a boundary.
"""

from __future__ import annotations

import asyncio
import dataclasses
from datetime import date, datetime
from datetime import time as _time
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.body.gaze_policy import FOLLOW_ANY, Explore, Policy
from brain.mind_loop import activities as act
from brain.mind_loop import inner_life
from brain.social import moment as moment_mod
from brain.social import rows as social_rows
from brain.store import Store
from mind.common import read_state, write_state

from mind import agenda, drives, mood
from mind import music as music_engine
from tests.rules import relief_bench

TZ_NAME = "America/Vancouver"
TZ = ZoneInfo(TZ_NAME)

#: The day the fixtures' rows are seeded. Every instant is derived from it.
SEEDED_ON = date(2026, 10, 2)


def at_local(hour: float) -> float:
    """An epoch on `SEEDED_ON` at `hour` in the ROBOT'S zone."""
    whole = int(hour)
    minutes = int(round((hour - whole) * 60))
    return datetime.combine(SEEDED_ON, _time(whole, minutes), tzinfo=TZ).timestamp()


#: The three instants his rule is about, each derived from the rule itself.
IN_WINDOW = at_local(act.MUSIC_FROM_H + 1.0)
BEFORE_WINDOW = at_local(act.MUSIC_FROM_H - 1.0)
AFTER_WINDOW = at_local(act.MUSIC_TO_H)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


# ------------------------------------------------------------- the fixtures


def seed_last_played(store: Any, now: float, *, artist: str, title: str) -> None:
    """One scrobble, through `mind.music.scrobble` -- the production writer."""
    music_engine.scrobble(
        store,
        {"state": music_engine.PLAYING, "title": title, "artist": artist,
         "album": "", "zone": act.MUSIC_ZONE},
        now, tz=TZ_NAME, writer="test.318")


def seed_restless(store: Any, now: float, *, level: float) -> None:
    """`state.mind.drives`, in the shape `residents.drives_tick` writes."""
    write_state(store, "mind.drives",
                {"levels": {d: (level if d == "restless" else 0.0)
                            for d in drives.DRIVES},
                 "updated_at": now},
                writer="test.318")


def seed_mood(store: Any, now: float) -> None:
    """A mood row with its engagement anchor set, through the mood's writer."""
    state = mood.empty_state() if hasattr(mood, "empty_state") else {}
    mood.mark_engaged(state, now)
    state["updated_at"] = now
    write_state(store, mood.STATE, state, writer=mood.WRITER)


class FakeRelay:
    """`GazeRelay.set_policy`'s contract: True on a change, and never raises."""

    def __init__(self, policy: Policy = FOLLOW_ANY) -> None:
        self.policy = policy
        self.pushed: list[Policy] = []

    def set(self, policy: Policy) -> bool:
        self.pushed.append(policy)
        changed = policy != self.policy
        self.policy = policy
        return changed

    def read(self) -> Policy:
        return self.policy


class FakeTools:
    """The brain's tool seam, recording what the robot asked the house to do."""

    def __init__(self, *, volume: int | None = 42) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.volume = volume

    async def __call__(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((name, dict(args)))
        if name == "roon_now_playing":
            return {"ok": True, "zone": args.get("zone"), "playing": None,
                    "volume": self.volume}
        return {"ok": True, "zone": args.get("zone"), **args}

    def named(self, name: str) -> list[dict[str, Any]]:
        return [a for n, a in self.calls if n == name]


class FakeReading:
    """A reading pass that applies ONE effect through the real writer.

    `mull` is the inner life's own entry point and its residue is its own
    `apply_effects` -- the existing agenda writer -- so this stands in for the
    model and for nothing else.
    """

    IDEA = "the roof over the camera"

    def __init__(self, store: Any, now: float) -> None:
        self.store = store
        self.now = now
        self.calls = 0

    async def mull(self, why: str = "", **kw: Any) -> dict[str, Any]:
        self.calls += 1
        counts = inner_life.apply_effects(
            self.store,
            [{"kind": "IDEA", "subject": self.IDEA,
              "best_moment": agenda.MOMENT_ATTENTIVE}],
            now=self.now)
        return {"why": why, "effects": counts}


@dataclasses.dataclass
class FakeMind:
    """What `Activities` reads off its `MindLoop`, and nothing more."""

    store: Any
    clock: float
    config: Any
    asleep: Any = None
    inner_life: Any = None
    music_zone: str = act.MUSIC_ZONE
    rest_depth: Any = None

    def now(self) -> float:
        return float(self.clock)


@dataclasses.dataclass
class Config:
    tz: str = TZ_NAME
    activities: bool = True
    activities_music: bool = True


def build(store: Any, now: float, *, relay: FakeRelay | None = None,
          tools: FakeTools | None = None, reading: Any = None,
          doze: Any = None, config: Config | None = None,
          depth: float = 0.0, asleep: bool = False,
          relief: dict[str, Any] | None = None) -> act.Activities:
    mind = FakeMind(store=store, clock=now, config=config or Config(),
                    asleep=lambda: asleep, inner_life=reading,
                    rest_depth=lambda: depth)
    #: 344: the robot reaches music only by deliberating, so every build has
    #: the REAL reflective faculty over the real client (the socket scripted
    #: by `relief_bench`); `relief` is the answer the arm scripts.
    relief_bench.wire(mind, relief_bench.engine(relief)[0])
    return act.Activities(
        mind,
        gaze_set=None if relay is None else relay.set,
        gaze_read=None if relay is None else relay.read,
        doze=doze, tool=tools)


def run_tick(task: act.Activities) -> dict[str, Any]:
    """One tick, AND the reading pass it may have started, in one loop.

    `activities._read` starts the pass as a task and deliberately does not
    await it (a 300 s model call inside a one-instance 10 s job could not stop
    an activity within one tick of a conversation opening). An arm that wants
    the pass's residue has to drain the handle before the loop closes --
    `asyncio.run` would otherwise destroy it pending -- so the draining lives
    here, in one place, rather than in each arm.
    """

    async def go() -> dict[str, Any]:
        out = await task.tick()
        if task._reading is not None:
            await task._reading
            task._reading = None
        #: 344: a deliberation asked on this tick finishes inside this loop
        #: and is consumed by the NEXT tick, which is the production order.
        await relief_bench.settle(task)
        return out

    return asyncio.run(go())


def reach_music(task: act.Activities) -> dict[str, Any]:
    """344: the two ticks that put music in force -- the ask, then the act.

    The first tick asks `mind_relief` and changes nothing (`deliberating`);
    the second consumes the scripted answer and starts what it named.
    """
    first = run_tick(task)
    assert first["status"] == "deliberating", first
    return run_tick(task)


def readings(**kw: Any) -> act.Readings:
    """A `Readings` with the fields an arm cares about and no others."""
    return act.Readings(**kw)


def ledger_rows(store: Any, event: str) -> list[dict[str, Any]]:
    """Every row of one event, with `source=` explicit as the rule requires."""
    out = []
    for row in store.query("ledger", where={"source": act.LEDGER_SOURCE},
                           order="id asc", limit=200):
        payload = row.get("json")
        if isinstance(payload, dict) and payload.get("event") == event:
            out.append(payload)
    return out


# ------------------------------------------------- 1. pressure, not rotation


def test_the_picker_does_not_repeat_while_another_wants_doing_more():
    """MUTATION: `damping` returns 1.0 (the damper removed from `choose`).

    Watching has the higher RAW pressure here -- weight 1.0 x term 1.0 against
    reading's 2.0 x 0.4 -- so with no damper the robot watches the room for
    ever, which is the rotation-by-accident 3.7 forbids. With the damper, the
    activity that just ran is at `DAMP_FLOOR` and reading wins. The numbers are
    asserted both ways round so the arm cannot pass by the weights alone.
    """
    now = IN_WINDOW
    #: 344 (0): watching has just STOPPED (`current` None). The damper is
    #: about what has run; an activity still in force is never damped against
    #: itself -- that was the flap 343 measured -- and
    #: `test_344_...::test_THE_ACTIVITY_IN_FORCE_IS_NOT_DAMPED_AGAINST_ITSELF`
    #: is the arm for that half.
    r = readings(restless=0.4, research_quiet=True, research_wired=True,
                 last={act.WATCH: now}, current=None,
                 music_enabled=False)
    raw_watch = 1.0 * 1.0
    raw_read = 2.0 * 0.4
    assert raw_watch > raw_read, "the arm needs watching to win undamped"
    assert act.damping(act.WATCH, r, now) == pytest.approx(act.DAMP_FLOOR)
    assert act.damping(act.READ, r, now) == 1.0
    chosen = act.choose(r, now)
    assert chosen is not None
    assert chosen.name == act.READ
    assert chosen.pressure == pytest.approx(raw_read)


def test_the_damper_recovers_and_the_activity_can_come_back():
    """Not a rotation in the other direction: a damped activity RETURNS."""
    now = IN_WINDOW
    r = readings(restless=0.4, last={act.WATCH: now - act.DAMP_RECOVER_S},
                 music_enabled=False)
    assert act.damping(act.WATCH, r, now) == 1.0
    chosen = act.choose(r, now)
    assert chosen is not None and chosen.name == act.WATCH


# ------------------------------------------------------- 2. the conversation


def test_an_open_conversation_chooses_nothing():
    """MUTATION: drop the `conversation_open` clause from `choose`."""
    r = readings(restless=1.0, research_quiet=True, research_wired=True,
                 conversation_open=True)
    assert act.choose(r, IN_WINDOW) is None
    #: And it is the CONVERSATION doing it, not an empty pressure table.
    assert act.choose(dataclasses.replace(r, conversation_open=False),
                      IN_WINDOW) is not None


def test_an_open_conversation_stops_a_running_activity_within_one_tick(store):
    """MUTATION: drop `tick`'s first branch (the stop on a conversation).

    One tick starts an activity with nobody talking; the next, with the scene
    row saying a conversation is live, stops it -- and the reason on the row is
    his, not a generic one.
    """
    now = IN_WINDOW
    seed_restless(store, now, level=0.0)
    relay = FakeRelay()
    task = build(store, now, relay=relay)
    out = run_tick(task)
    assert out["status"] == "started" and out["activity"] == act.WATCH
    task.mind.clock = now + 10.0
    open_conversation(store, now + 10.0)
    out = run_tick(task)
    assert out["status"] == "stopped"
    assert out["reason"] == act.REASON_CONVERSATION
    row = read_state(store, act.STATE) or {}
    assert row.get("activity") is None
    stops = ledger_rows(store, act.EVENT_STOP)
    assert [s["reason"] for s in stops] == [act.REASON_CONVERSATION]
    assert stops[0]["activity"] == act.WATCH


def quiet_scene(store: Any, now: float) -> None:
    """A scene with NOTHING in flight, which is what the research budget reads.

    `inner_life.research_budget` requires POSITIVE evidence of quiet -- each of
    `runs_in_flight`, `speaking` and `onset_busy` present and zero/False, a
    `None` being "cannot tell" and not zero -- so a store with no scene row
    reads NOT quiet and the reading activity is correctly unavailable. Built
    by `conversation_block`, the writer, for `open_conversation`'s reason.
    """
    from brain.social.scene import conversation_block

    block = conversation_block(runs_in_flight=0, speaking=False,
                               onset_busy=False,
                               since_last_turn_end_s=None, muted=False)
    assert block["state"] not in social_rows.CONVERSATION_ACTIVE_STATES
    store.set("state", social_rows.SCENE_STATE,
              {"json": {"ts": now, "conversation": block, "people": []}},
              writer="test.318")


def open_conversation(store: Any, now: float) -> None:
    """A live conversation, through `scene.conversation_block`'s own writer.

    Built by the WRITER and not by hand: `in_conversation` reads
    `conversation.state` against `CONVERSATION_ACTIVE_STATES`, and a fixture
    that assigned that string would be the reader inventing the shape (task
    112's lesson, which `inner_life.take_readings` carries in its own
    docstring).
    """
    from brain.social.scene import conversation_block

    block = conversation_block(runs_in_flight=1, speaking=False,
                               onset_busy=False, since_last_turn_end_s=1.0,
                               muted=False)
    assert block["state"] in social_rows.CONVERSATION_ACTIVE_STATES
    store.set("state", social_rows.SCENE_STATE,
              {"json": {"ts": now, "conversation": block, "people": []}},
              writer="test.318")


# -------------------------------------------------------------- 3. the music


def test_music_is_unavailable_outside_his_window():
    """MUTATION: drop the `MUSIC_FROM_H <= local_hour < MUSIC_TO_H` clause."""
    base = dict(music_enabled=True, present=True, people=1,
                presence_why="present",
                content={"type": "artist", "query": "x",
                         "from": act.CONTENT_LAST_PLAYED})
    inside = readings(local_hour=act.MUSIC_FROM_H + 1.0, **base)
    assert act.music_refusal(inside) is None
    assert act.AVAILABLE[act.MUSIC](inside) is True
    for hour in (act.MUSIC_FROM_H - 1.0, act.MUSIC_TO_H, act.MUSIC_TO_H + 1.0):
        r = readings(local_hour=hour, **base)
        why = act.music_refusal(r)
        assert why is not None and "his rule is" in why
        assert act.AVAILABLE[act.MUSIC](r) is False


def test_music_is_unavailable_with_nobody_present():
    """MUTATION: drop the presence clause, or test `present` without the counts.

    The second half matters: `residents.present_now` fails OPEN on an
    unreadable room row and returns `present=True` with zero people, which is
    "cannot tell" and not "somebody is there". His rule says someone present.
    """
    base = dict(music_enabled=True, local_hour=act.MUSIC_FROM_H + 1.0,
                content={"type": "artist", "query": "x",
                         "from": act.CONTENT_LAST_PLAYED})
    assert act.music_refusal(readings(present=False, **base)) is not None
    fail_open = readings(present=True, people=0, unknowns=0,
                         presence_why="room row unreadable", **base)
    why = act.music_refusal(fail_open)
    assert why is not None and "nobody present" in why
    assert act.music_refusal(readings(present=True, unknowns=1,
                                      presence_why="present", **base)) is None


def test_music_is_unavailable_in_any_zone_but_the_office():
    """MUTATION: drop the zone clause, or compare against something else."""
    base = dict(music_enabled=True, local_hour=act.MUSIC_FROM_H + 1.0,
                present=True, people=1, presence_why="present",
                content={"type": "artist", "query": "x",
                         "from": act.CONTENT_LAST_PLAYED})
    assert act.music_refusal(readings(music_zone=act.MUSIC_ZONE, **base)) is None
    for zone in ("Bedroom", "Living Room", "HD800", "any", ""):
        why = act.music_refusal(readings(music_zone=zone, **base))
        assert why is not None and act.MUSIC_ZONE in why


def test_the_music_knob_off_refuses_music_and_leaves_the_others():
    """MUTATION: read one knob for both, or gate the picker on the music knob."""
    base = dict(local_hour=act.MUSIC_FROM_H + 1.0, present=True, people=1,
                presence_why="present", restless=0.9,
                content={"type": "artist", "query": "x",
                         "from": act.CONTENT_LAST_PLAYED})
    off = readings(music_enabled=False, **base)
    assert act.music_refusal(off) is not None
    chosen = act.choose(off, IN_WINDOW)
    assert chosen is not None and chosen.name != act.MUSIC


def test_the_volume_goes_down_before_the_play_and_back_when_he_speaks(store):
    """MUTATION: drop `_stop_music`, or restore before the stop, or set the
    volume after the play.

    His rule, in its own order: the level is set BEFORE the first note and put
    back after. The fake tool records the calls; nothing here reaches a core.
    """
    now = IN_WINDOW
    seed_last_played(store, now, artist="Neil Young", title="Harvest")
    seed_restless(store, now, level=0.9)
    seed_room(store, now, people=1)
    tools = FakeTools(volume=42)
    task = build(store, now, relay=FakeRelay(), tools=tools,
                 relief=relief_bench.music("Neil Young"))
    out = reach_music(task)
    assert out["status"] == "started" and out["activity"] == act.MUSIC
    #: The ORDER, off the one recording: look, set, play.
    assert [n for n, _ in tools.calls] == [
        "roon_now_playing", "roon_volume", "roon_play_music"]
    assert tools.named("roon_volume")[0]["percent"] == act.MUSIC_VOLUME
    assert tools.named("roon_volume")[0]["zone"] == act.MUSIC_ZONE
    assert tools.named("roon_play_music")[0]["query"] == "Neil Young"
    start = ledger_rows(store, act.EVENT_START)[-1]
    assert start["music"]["volume"] == act.MUSIC_VOLUME
    assert start["music"]["volume_before"] == 42
    assert start["music"]["content"]["from"] == act.CONTENT_LAST_PLAYED

    task.mind.clock = now + 10.0
    open_conversation(store, now + 10.0)
    out = run_tick(task)
    assert out["status"] == "stopped" and out["reason"] == act.REASON_CONVERSATION
    assert [n for n, _ in tools.calls[3:]] == ["roon_transport", "roon_volume"]
    assert tools.calls[3][1]["action"] == "stop"
    assert tools.calls[4][1]["percent"] == 42
    stop = ledger_rows(store, act.EVENT_STOP)[-1]
    assert stop["music"]["stopped"] is True
    assert stop["music"]["volume_restored"] is True


def test_a_zone_with_no_volume_reading_says_so_and_never_restores_a_zero(store):
    """MUTATION: `int(before or 0)`, which would set his office to silence."""
    now = IN_WINDOW
    seed_last_played(store, now, artist="Neil Young", title="Harvest")
    seed_restless(store, now, level=0.9)
    seed_room(store, now, people=1)
    tools = FakeTools(volume=None)
    task = build(store, now, relay=FakeRelay(), tools=tools,
                 relief=relief_bench.music("Neil Young"))
    reach_music(task)
    task.mind.clock = now + 10.0
    open_conversation(store, now + 10.0)
    run_tick(task)
    stop = ledger_rows(store, act.EVENT_STOP)[-1]
    assert stop["music"]["volume_before"] is None
    assert stop["music"]["volume_restored"] is False
    assert [a for a in tools.named("roon_volume")] == [
        {"zone": act.MUSIC_ZONE, "percent": act.MUSIC_VOLUME}]


def seed_room(store: Any, now: float, *, people: int) -> None:
    """`state.room_now` as perception publishes it, read by `present_now`."""
    store.set("state", "room_now",
              {"json": {"ts": now, "camera_ok": True, "people": people,
                        "unknowns": 0}},
              writer="test.318")


def test_the_content_is_the_last_played_and_never_a_model_call(store):
    """MUTATION: invent a query, or read the title where the artist is."""
    now = IN_WINDOW
    assert act.content_for(store) is None
    seed_last_played(store, now, artist="heavensouls", title="Siilk")
    content = act.content_for(store)
    assert content == {"type": "artist", "query": "heavensouls",
                       "from": act.CONTENT_LAST_PLAYED}


# ---------------------------------------------------------- 4. the signature


def test_the_pushed_policy_is_the_signature_and_reverts_when_it_ends(store):
    """MUTATION: drop the push in `start`, or the revert in `stop`.

    And the four signatures are DISTINCT values, because
    `GazePolicyDriver.set` answers False for a policy already in force: two
    that compared equal would be one signature with no second row.
    """
    assert len({repr(p) for p in act.SIGNATURES.values()}) == len(act.ACTIVITIES)
    now = IN_WINDOW
    seed_restless(store, now, level=0.9)
    quiet_scene(store, now)
    before = Explore(period_s=(3.0, 4.0))
    relay = FakeRelay(before)
    task = build(store, now, relay=relay, reading=FakeReading(store, now))
    out = run_tick(task)
    assert out["activity"] == act.READ
    assert relay.policy == act.SIGNATURES[act.READ]
    row = read_state(store, act.STATE) or {}
    assert row["signature"] == {"policy": "explore"}
    assert row["signature_pushed"] is True

    task.mind.clock = now + 10.0
    open_conversation(store, now + 10.0)
    run_tick(task)
    assert relay.policy == before, "the displaced policy comes back"
    assert ledger_rows(store, act.EVENT_STOP)[-1]["reverted"] is True


def test_the_moment_renders_the_signature_instead_of_pushing_over_it(store):
    """MUTATION: drop `_own_activity` from `Moment.tick` (318's anti-fight).

    Without it the L3 decider's own `Explore` lands on the relay within one of
    its ticks and the body signature is a thing that is true in a test and
    false in the room. With it, the decider RENDERS the signature and the
    openness is `absorbed` -- which is the first writer `OPENNESS_ABSORBED`
    has ever had.
    """
    now = IN_WINDOW
    #: 0.9 and not the mid level: at `restless` 0.5 `explore_period_s` returns
    #: exactly `EXPLORE_PERIOD_S`, which IS the watching signature (4.4 asks
    #: for "Explore's shape for watching"), so a mid-level arm could not tell
    #: the decider's own render from a signature at all. Reading's is the
    #: distinguishable one and this is the pressure that chooses it.
    seed_restless(store, now, level=0.9)
    quiet_scene(store, now)
    relay = FakeRelay()

    class Relay:
        def __init__(self) -> None:
            self.last: Policy | None = None

        def set_policy(self, policy: Policy, *, now: float = 0.0) -> bool:
            changed = policy != self.last
            self.last = policy
            return changed

    live = Relay()
    moment = moment_mod.Moment(store, relay=live, clock=lambda: now,
                               wall=lambda: now)
    moment.tick(present=[])
    assert isinstance(live.last, Explore)
    assert live.last != act.SIGNATURES[act.READ]
    assert moment.openness == social_rows.OPENNESS_AVAILABLE

    task = build(store, now, relay=relay, reading=FakeReading(store, now))
    run_tick(task)
    moment.tick(present=[])
    assert live.last == act.SIGNATURES[act.READ]
    assert moment.openness == social_rows.OPENNESS_ABSORBED


# ------------------------------------------------------------- 5. the residue


def test_a_reading_pass_leaves_an_agenda_item_and_never_a_proposal_row(store):
    """MUTATION: have `read` not call the pass, or write a proposal row.

    The residue is the inner life's OWN effect writer (`apply_effects` ->
    `agenda.add`), so what this pins is that the reading activity runs the
    existing pass and that 318 adds no speech and no proposal of its own.
    """
    now = IN_WINDOW
    seed_restless(store, now, level=0.9)
    quiet_scene(store, now)
    assert agenda.count(agenda.load(store)) == 0
    reading = FakeReading(store, now)
    task = build(store, now, relay=FakeRelay(), reading=reading)
    out = run_tick(task)
    assert out["activity"] == act.READ and out["read"] is True
    assert reading.calls == 1
    #: BRIEF 369: THE RESIDUE IS A TOPIC, NOT AN AGENDA ITEM. The pass's IDEA
    #: lands as a curiosity row with no work on it; nothing is raised raw.
    assert (agenda.load(store).get("items") or []) == []
    topics_of = [r["json"].get("topic") for r in store.query("state", order="key asc")
                 if str(r["key"]).startswith("curiosity.")]
    assert topics_of == [FakeReading.IDEA], topics_of
    #: AND NOT A WORD: no proposal spool row, and nothing queued to say.
    from brain.mind_loop import deliver

    assert deliver.read_spool(store, now) == {}
    assert ledger_rows(store, "mind.proposal") == []


def test_the_tick_does_not_wait_for_the_reading_pass(store):
    """MUTATION: `await faculty.mull(...)` in `_read` instead of a task.

    A research pass is a 300 s model call. Awaited inside a ONE-INSTANCE 10 s
    job, it would hold the slot for five minutes -- and the branch that stops
    an activity "within one tick of a conversation opening", which is 4.4's
    one timing requirement, would simply not run. So the arm is on the TICK
    RETURNING with the pass still in flight, not on a duration.
    """
    now = IN_WINDOW
    seed_restless(store, now, level=0.9)
    quiet_scene(store, now)

    class SlowReading:
        def __init__(self) -> None:
            self.entered = False

        async def mull(self, why: str = "", **kw: Any) -> dict[str, Any]:
            self.entered = True
            await asyncio.sleep(3600)
            return {}

    reading = SlowReading()
    task = build(store, now, relay=FakeRelay(), reading=reading)

    async def go() -> dict[str, Any]:
        out = await task.tick()
        #: THE TICK IS BACK while the pass is not: one loop iteration lets the
        #: task actually enter `mull`, and it is still unfinished afterwards.
        assert task._reading is not None
        await asyncio.sleep(0)
        assert reading.entered is True and not task._reading.done()
        #: And the handle is HELD, which is what keeps the loop from
        #: collecting a task nobody references mid-flight.
        task._reading.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task._reading
        return out

    out = asyncio.run(go())
    assert out["activity"] == act.READ and out["read"] is True
    #: THE ROW IS ALREADY WRITTEN -- the activity started, the pass is its
    #: doing and not its precondition.
    assert (read_state(store, act.STATE) or {})["activity"] == act.READ


def test_the_read_activity_is_unavailable_when_nothing_can_read():
    """MUTATION: choose `read` on a box with no inner life (an inert activity)."""
    r = readings(restless=1.0, research_quiet=True, research_wired=False)
    assert act.AVAILABLE[act.READ](r) is False
    assert act.AVAILABLE[act.READ](dataclasses.replace(
        r, research_wired=True)) is True
    #: And the budget's own verdict is the other half of it.
    assert act.AVAILABLE[act.READ](dataclasses.replace(
        r, research_wired=True, research_quiet=False)) is False


# ----------------------------------------------------------- 6. the discharge


def test_restlessness_falls_on_an_activity_and_not_on_a_none_tick(store):
    """MUTATION: discharge in `tick` instead of in `start`.

    4.4: "doing something alone genuinely satisfies restlessness, logging
    'nothing to do' does not". The anchor is `mood`'s `last_engaged_at`, which
    is what `drives.restless_level` ramps from, so the assertion is on the
    LEVEL and not only on the field.
    """
    now = IN_WINDOW
    anchor = now - 4 * 3600.0
    seed_mood(store, anchor)
    seed_restless(store, now, level=0.0)
    before = read_state(store, mood.STATE) or {}
    was = float(before.get("last_engaged_at") or 0.0)
    assert drives.restless_level(was, now) > 0.0

    #: A NONE TICK FIRST: asleep, so every activity is unavailable.
    task = build(store, now, relay=FakeRelay(), asleep=True)
    out = run_tick(task)
    assert out["status"] == "nothing"
    assert float((read_state(store, mood.STATE) or {}).get(
        "last_engaged_at") or 0.0) == was
    assert read_state(store, act.STATE) is None
    assert ledger_rows(store, act.EVENT_START) == []

    #: NOW ONE THAT DOES SOMETHING.
    task = build(store, now, relay=FakeRelay())
    out = run_tick(task)
    assert out["status"] == "started" and out["discharged"] is True
    after = float((read_state(store, mood.STATE) or {}).get(
        "last_engaged_at") or 0.0)
    #: BRIEF 919 (2): the start eases restlessness by the activity's share for
    #: what it gave (`mood.RELIEF_SHARES[ACT_ACTIVITY]`), never a full
    #: discharge: the anchor moves forward, the level falls, some stays.
    assert was < after < now
    assert 0.0 < drives.restless_level(after, now) < drives.restless_level(was, now)


# --------------------------------------------------------------- 7. the knob


def test_the_knob_off_arm_chooses_nothing_and_writes_no_row(store):
    """MUTATION: register the job unconditionally, or gate it in the handler
    while the module still writes.

    `BRAIN_MIND_ACTIVITIES=0` is the way back, so the off arm has to leave the
    store byte-for-byte pre-318: no `state.mind.activity`, no ledger row, no
    policy pushed.
    """
    now = IN_WINDOW
    seed_restless(store, now, level=0.9)
    relay = FakeRelay()
    task = build(store, now, relay=relay, config=Config(activities=False))
    out = run_tick(task)
    assert out == {"status": "off"}
    assert read_state(store, act.STATE) is None
    assert ledger_rows(store, act.EVENT_START) == []
    assert relay.pushed == []
    assert act.choose(readings(enabled=False, restless=1.0), now) is None


def test_the_job_is_registered_only_behind_its_knob():
    """MUTATION: put the spec in `JOB_SPECS` (where `mind_taste` used to be).

    A registered job whose knob is off is brief 173's shape: a healthy
    `last_status` over work nobody asked for.
    """
    from brain.mind_loop.loop import ACTIVITIES_JOB, MindConfig, MindLoop

    class Scheduler:
        def __init__(self) -> None:
            self.names: list[str] = []

        def add_job(self, spec: Any, handler: Any) -> None:
            assert callable(handler)
            self.names.append(spec.name)

    for armed in (True, False):
        loop = MindLoop(store=None, gateway=None,
                        config=MindConfig(activities=armed,
                                          social_speech=False,
                                          taste_verdicts=False,
                                          social_interpret=False))
        specs = [s.name for s in loop.knob_jobs()]
        assert (ACTIVITIES_JOB in specs) is armed
        assert ACTIVITIES_JOB in loop.handlers()


def test_both_knobs_default_on_by_his_ruling():
    """RYAN-DECISIONS 26 answer 4: "All four activities. Music under RRRobot's
    rule". MUTATION: default either knob off.

    And they are read in the ALLOWLIST form, so a typo cannot arm them: the
    denylist shape (`app._flag`) is what turns a knob on for every value an
    operator could mistype.
    """
    from brain.mind_loop.loop import MindConfig

    assert MindConfig.activities is True
    assert MindConfig.activities_music is True
    assert MindConfig.from_env({}).activities is True
    assert MindConfig.from_env({}).activities_music is True
    for raw in ("0", "no", "off", "false", "banana", " "):
        cfg = MindConfig.from_env({"BRAIN_MIND_ACTIVITIES": raw,
                                   "BRAIN_MIND_ACTIVITIES_MUSIC": raw})
        assert cfg.activities is False, raw
        assert cfg.activities_music is False, raw
    for raw in ("1", "true", "YES", "on"):
        cfg = MindConfig.from_env({"BRAIN_MIND_ACTIVITIES": raw})
        assert cfg.activities is True, raw


# ------------------------------------------------------- 8. the rule expiring


def test_the_window_closing_stops_the_music_with_its_own_reason(store):
    """MUTATION: stop with `chosen`, or never re-test the running activity.

    His rule has an end as well as a beginning, and the row has to say which
    of the four reasons ended it.
    """
    now = IN_WINDOW
    seed_last_played(store, now, artist="Neil Young", title="Harvest")
    seed_restless(store, now, level=0.9)
    seed_room(store, now, people=1)
    tools = FakeTools(volume=30)
    task = build(store, now, relay=FakeRelay(), tools=tools,
                 relief=relief_bench.music("Neil Young"))
    assert reach_music(task)["activity"] == act.MUSIC
    task.mind.clock = AFTER_WINDOW
    seed_room(store, AFTER_WINDOW, people=1)
    out = run_tick(task)
    assert out["status"] == "stopped"
    assert out["reason"] == act.REASON_EXPIRED
    assert tools.named("roon_transport")[0]["action"] == "stop"
    assert tools.named("roon_volume")[-1]["percent"] == 30


def test_a_SWITCH_stops_with_chosen_and_never_with_the_rule_expiring(store):
    """MUTATION: `REASON_EXPIRED` on the switch branch of `tick` -- which is
    what the first live boot actually wrote.

    **FROM THE ROBOT'S OWN FIRST MINUTE.** 2026-10-30T05:50:35.084Z stopped
    `watch` with `rule expired` and 05:50:35.085Z started `doze`: one tick,
    nothing expired, the picker simply preferred something else once the
    damper had hold of watching. `rule expired` is the word for the
    activity's own availability ceasing -- his music window closing, the room
    emptying -- and a census counting those would have read every ordinary
    change of activity as his rule ending.
    """
    now = IN_WINDOW
    #: Watching first (nothing else is available), then the ROOM gives dozing
    #: a bigger want on the next tick while watching is damped.
    seed_restless(store, now, level=0.0)
    task = build(store, now, relay=FakeRelay())
    assert run_tick(task)["activity"] == act.WATCH
    task.mind.clock = now + 10.0
    task.mind.rest_depth = lambda: 0.9
    out = run_tick(task)
    assert out["status"] == "started" and out["activity"] == act.DOZE
    stops = ledger_rows(store, act.EVENT_STOP)
    assert [s["activity"] for s in stops] == [act.WATCH]
    assert stops[0]["reason"] == act.REASON_CHOSEN
    #: AND THE OTHER WORD STILL MEANS WHAT IT SAYS: nothing in this exchange
    #: wrote `rule expired`, which the window-closing arm above does.
    assert act.REASON_EXPIRED not in [s["reason"] for s in stops]


def test_sleep_stops_an_activity_with_the_rest_reason(store):
    """MUTATION: fold rest into `rule expired` (the reasons are a closed set)."""
    now = IN_WINDOW
    seed_restless(store, now, level=0.0)
    task = build(store, now, relay=FakeRelay())
    assert run_tick(task)["status"] == "started"
    task.mind.asleep = lambda: True
    out = run_tick(task)
    assert out["status"] == "stopped" and out["reason"] == act.REASON_REST
    assert act.REASON_REST in act.REASONS


def test_an_activity_in_force_is_kept_and_writes_no_second_row(store):
    """MUTATION: restart the activity every tick (a row every ten seconds)."""
    now = IN_WINDOW
    seed_restless(store, now, level=0.0)
    task = build(store, now, relay=FakeRelay())
    assert run_tick(task)["status"] == "started"
    task.mind.clock = now + 10.0
    assert run_tick(task) == {"status": "kept", "activity": act.WATCH}
    assert len(ledger_rows(store, act.EVENT_START)) == 1
