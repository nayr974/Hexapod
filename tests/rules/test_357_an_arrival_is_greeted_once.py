"""BRIEF 357: an arrival is greeted once. `personality.md` 3.2, with 3.3.

What he heard as two greetings at 01:15Z on 2026-11-01: he said "here robot",
the addressing row went `closed -> open` by `name` with **`who: "speaker_1"`**
(a diarizer tag, not his name), the robot answered, and the arrival wake
`arrival:Ryan` -- minted a second BEFORE he spoke -- was then admitted as a
greeting into the conversation he had just opened.

**THE RULE IS ABOUT THE CONVERSATION, NOT THE PERSON** (the brief, amended at
launch): a match of the wake's subject against `who` would not have fired
live, because `who` was `speaker_1`. So an arrival wake is consumed unspoken
when a conversation is OPEN or OPENING with anyone, or any voice turn was
admitted within `BRAIN_PRESENCE_GREET_GRACE_S` (30 s). An arrival into a
quiet room is greeted exactly as before.

Every test drives the CALLERS with the EVENTS -- a perception wake row
through `MindLoop.tick_presence`, a voice `Turn` through `GateStack.decide`
-- never `step_arrival` or the predicate alone. The seam is attached after
construction with `getattr`, so on the pre-357 tree these tests run and fail
on their assertions (the greeting is spoken) rather than on a missing name.
Times derive from the wake row this file seeds (`make test-clock`).
"""

from __future__ import annotations

import dataclasses
import inspect
from typing import Any

import pytest
from brain.mind_loop import inner_life as il
from brain.mind_loop import presence
from brain.social import rows as social_rows
from brain.store import Store
from brain.turn import ManualClock, Turn
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack
from mind.common import epoch
from mind.vitals import ROOM_UNKNOWN_AFTER_S

SKIP_REASON = "already in conversation"


#: BRIEF 745: the roster window the stale-row case runs at (its row is 2 x
#: this old, 40 s: stale to the roster, inside room-sense's 60 s bound).
STALE_ROSTER_WINDOW_S = 20.0

@pytest.fixture
def store(tmp_path):
    """A real store, NOT named `hexapod.db`: gx10-2 must never have one."""
    with Store.open(tmp_path / "bench-357.db") as handle:
        yield handle


class StubEngine:
    def __init__(self) -> None:
        self.turns: list = []

    async def submit(self, turn):
        self.turns.append(turn)
        return "r357greeting01", "run_now"


class Room:
    """One arrival, its loop, and the gate stack it shares a brain with.

    The wake row is seeded FIRST and every clock is derived from its
    store-stamped `ts`: the loop's wall clock, the gate's wall clock and the
    gate's monotonic base. The presence cursor is set one row before it, so
    the loop reads exactly this wake and adopts nothing.
    """

    def __init__(self, store, kind: str = "arrival:Ryan", *, room_fresh=True,
                 **knobs: Any) -> None:
        self.store = store
        store.append("ledger", {"source": "perception", "json": {
            "event": "wake", "event_type": "person.enter", "kind": kind,
            "delivered": False}}, writer="perception.room")
        stored = store.query("ledger", where={"source": "perception"},
                             order="id desc", limit=1)[0]
        self.wake_id = int(stored["id"])
        self.at = epoch(stored["ts"])
        presence.save_cursor(store, now=self.at, last=self.wake_id - 1, enabled=True)
        #: `room_now` as perception writes it: him alone, fresh -- or stale
        #: by twice the gate's freshness window, which is the roster's
        #: "cannot tell" word and admits a voice turn WITHOUT opening.
        #: BRIEF 745 (4): a row past room-sense's bound (60 s) is UNKNOWN and
        #: admits only the name, so the stale case can no longer be 2 x the
        #: default 90 s roster window (180 s). It narrows the roster's window
        #: instead (`STALE_ROSTER_WINDOW_S`), keeping the row stale for the
        #: roster ("cannot tell") and inside the bound -- this file's subject
        #: is the grace edge after an admitted CLOSED turn, not staleness.
        if not room_fresh:
            knobs.setdefault("floor_n_present_fresh_s", STALE_ROSTER_WINDOW_S)
        cfg = dataclasses.replace(
            GateConfig(), rest_mode=MODE_OFF,
            floor_mode=MODE_OFF, addressing_mode=MODE_ENFORCE, **knobs)
        room_ts = self.at if room_fresh else self.at - 2 * cfg.floor_n_present_fresh_s
        assert room_fresh or self.at - room_ts < ROOM_UNKNOWN_AFTER_S
        store.set("state", "room_now",
                  {"json": {"ts": room_ts, "people": ["id:Ryan"], "n_present": 1}},
                  writer="perception.room")
        self.clock = ManualClock(self.at)
        self.stack = GateStack(config=cfg, store=store, clock=self.clock,
                               wall_clock=lambda: self.at + self.elapsed)
        self.elapsed = 0.0
        from brain.mind_loop.loop import MindConfig, MindLoop

        self.engine = StubEngine()
        self.loop = MindLoop(
            store=store, gateway=None, engine=self.engine,
            config=MindConfig(enabled=True, presence_wakes=True, intent_enabled=False),
            clock=lambda: self.at + self.elapsed,
            addressing_arrival=self.stack.note_arrival,
        )
        #: 357's seam, bound the way `app._build_mind` binds it.
        self.loop.addressing_in_conversation = getattr(
            self.stack, "arrival_in_conversation", None)

    def advance(self, seconds: float) -> None:
        self.clock.advance(seconds)
        self.elapsed += seconds

    async def speak(self, text: str, *, speaker: str = "speaker_1",
                    trigger: str = "voice"):
        return await self.stack.decide(Turn(text=text, trigger=trigger,
                                            speaker=speaker))

    def delivery(self) -> dict[str, Any]:
        rows = [r["json"] for r in self.store.query("ledger", order="id asc")
                if r["json"].get("event") == "wake_delivered"]
        assert len(rows) == 1, rows
        return rows[0]

    def transitions(self) -> list[dict[str, Any]]:
        return [r["json"] for r in self.store.query("ledger", order="id asc")
                if r["json"].get("event") == social_rows.ADDRESSING_EVENT]

    def skipped(self) -> int:
        return self.loop.health()["presence_wakes"].get(
            "greet_skipped_in_conversation")


def assert_consumed_unspoken(room: Room) -> None:
    assert room.engine.turns == [], "the greeting was submitted"
    row = room.delivery()
    assert row["wake_id"] == room.wake_id
    assert row["spoke"] is False
    assert row.get("reason") == SKIP_REASON
    assert row["why"] == SKIP_REASON, "never 'unknown wake kind', never a failure"
    assert room.skipped() == 1
    assert not any(t.get("reason") == social_rows.ADDRESSING_BY_ARRIVAL
                   for t in room.transitions()), "step_arrival was stepped"
    assert presence.cursor(room.store)["last_id"] >= room.wake_id, "not consumed"


# ----------------------------------------------------------- the live shape


@pytest.mark.asyncio
async def test_the_live_shape_speaker_1_open_by_name_and_an_arrival_ryan_wake(store):
    """01:15Z exactly: wake `arrival:Ryan`, then "here robot" opens the
    conversation with `who: "speaker_1"` 1.4 s later, then the wake is judged
    1.7 s after that. Pre-357 the greeting was admitted here."""
    room = Room(store)
    room.advance(1.4)
    await room.speak("here robot")
    assert room.stack.addressing.state == social_rows.ADDRESSING_OPEN
    assert room.stack.addressing.who == "speaker_1", "the live row's who"
    room.advance(1.7)

    await room.loop.tick_presence()

    assert_consumed_unspoken(room)
    assert room.stack.addressing.state == social_rows.ADDRESSING_OPEN
    assert room.stack.addressing.who == "speaker_1"


@pytest.mark.asyncio
async def test_an_arrival_into_a_conversation_with_somebody_else_is_consumed(store):
    """X arrives while a conversation with Y is open: consumed. Greeting a
    newcomer mid-conversation is the social decider's, not the wake's."""
    room = Room(store, "arrival:Ryan")
    await room.speak("hello there", speaker="id:Sam", trigger="web")
    assert room.stack.addressing.state == social_rows.ADDRESSING_OPEN
    assert room.stack.addressing.who == "id:Sam"
    room.advance(45.0)          # past the grace: the OPEN state alone decides

    await room.loop.tick_presence()

    assert_consumed_unspoken(room)


@pytest.mark.asyncio
async def test_an_opening_conversation_also_consumes_the_wake(store):
    """OPENING (the robot's own remark, waiting for a reply) counts too."""
    room = Room(store)
    room.stack.note_robot_spoke(None)
    assert room.stack.addressing.state == social_rows.ADDRESSING_OPENING
    room.advance(45.0)

    await room.loop.tick_presence()

    assert_consumed_unspoken(room)


# ------------------------------------------------------- the grace, closed state


async def _closed_room_with_a_voice_turn(store, gap: float) -> Room:
    """A voice turn ADMITTED with the state left CLOSED (the roster cannot
    tell, so the gate admits without opening), then the wake `gap` s on."""
    room = Room(store, room_fresh=False)
    out = await room.speak("is anyone listening")
    assert out.admit is True
    assert room.stack.addressing.state == social_rows.ADDRESSING_CLOSED
    room.advance(gap)
    await room.loop.tick_presence()
    return room


@pytest.mark.asyncio
async def test_a_voice_turn_admitted_10s_before_with_the_state_closed_consumes(store):
    room = await _closed_room_with_a_voice_turn(store, 10.0)
    assert_consumed_unspoken(room)


@pytest.mark.asyncio
async def test_the_grace_edge_30s_skips(store):
    room = await _closed_room_with_a_voice_turn(store, 30.0)
    assert_consumed_unspoken(room)


@pytest.mark.asyncio
async def test_the_grace_edge_31s_greets(store):
    room = await _closed_room_with_a_voice_turn(store, 31.0)
    assert len(room.engine.turns) == 1, "the greeting is owed again"
    row = room.delivery()
    assert row["spoke"] is True and row["why"] == "submitted"
    assert room.stack.addressing.state == social_rows.ADDRESSING_OPENING
    assert room.skipped() == 0


@pytest.mark.asyncio
async def test_the_grace_is_the_knob(store):
    """`BRAIN_PRESENCE_GREET_GRACE_S` narrows it: 5 s, and 10 s greets."""
    room = Room(store, room_fresh=False, presence_greet_grace_s=5.0)
    await room.speak("is anyone listening")
    room.advance(10.0)
    await room.loop.tick_presence()
    assert len(room.engine.turns) == 1


def test_the_knob_defaults_to_30_and_is_read_from_the_environment():
    assert GateConfig().presence_greet_grace_s == 30.0
    env = {"BRAIN_PRESENCE_GREET_GRACE_S": "12.5"}
    assert GateConfig.from_env(env).presence_greet_grace_s == 12.5
    assert GateConfig.from_env({}).presence_greet_grace_s == 30.0


# ------------------------------------------------------------ the quiet room


@pytest.mark.asyncio
async def test_an_arrival_into_a_quiet_room_is_greeted_as_today(store):
    """The seam is bound and answers "no conversation": nothing changes."""
    room = Room(store)
    room.advance(1.0)

    await room.loop.tick_presence()

    assert len(room.engine.turns) == 1
    row = room.delivery()
    assert row["spoke"] is True and row["why"] == "submitted"
    assert "reason" not in row
    assert room.stack.addressing.state == social_rows.ADDRESSING_OPENING
    assert room.stack.addressing.who == "Ryan"
    assert room.skipped() == 0


# ----------------------------------------------- 352's arm, on a skipped row


@pytest.mark.asyncio
async def test_the_inner_lifes_arrival_trigger_still_arms_on_a_skipped_wake(store):
    """352's own arm (`take_readings` -> `arm` -> `choose_trigger`), driven
    on a wake 357 consumed unspoken: the robot still knows he arrived."""
    room = Room(store)
    room.advance(1.4)
    await room.speak("here robot")
    room.advance(1.7)
    await room.loop.tick_presence()
    assert_consumed_unspoken(room)

    now = room.at + room.elapsed
    readings = il.take_readings(store, now)
    assert readings.arrival_kind == "arrival:Ryan"
    cursor, changed = il.arm(readings, {}, now=now)
    assert changed is True
    assert cursor["armed"][il.TRIGGER_ARRIVAL] == "arrival:Ryan"
    trigger = il.choose_trigger(readings, cursor, now=now)
    assert trigger is not None and trigger.kind == il.TRIGGER_ARRIVAL


# ----------------------------------------------------------------- the wiring


def test_the_production_loop_is_built_with_the_seam():
    """`MindLoop` defaults the seam to None, and a loop built without it is
    the pre-357 robot with every other line of 357 in the tree."""
    from brain import app as app_mod

    source = inspect.getsource(app_mod)
    assert "addressing_in_conversation=self._addressing_in_conversation" in source
    assert callable(getattr(app_mod.Brain, "_addressing_in_conversation", None))
