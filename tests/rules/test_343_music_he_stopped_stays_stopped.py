"""BRIEF 343: music he stopped stays stopped. `personality.md` 4.4.

**HIS REPORT, IN HIS OWN WORDS** (Ryan, 2026-10-31, his own session): "music
keeps resuming after hte robot started it, even when I manually stop it". The
defect read in the code: `Readings` carried nothing about the zone, so once
MUSIC was in force every tick answered `kept` whether or not a note was
playing, and the next `chosen` stop let the picker start it again inside his
evening -- against his hand, with the volume set back to 8 on the way.

**THE SUBJECT OF EVERY ARM HERE IS AN INFERENCE FROM AN ABSENCE.** The robot
cannot see him press stop; it can only see that the zone went quiet. So these
arms are about the three ways that inference can be wrong, and each is driven:

  1. A ZONE THAT CANNOT BE READ IS NOT A ZONE THAT IS STOPPED. A transport
     state is a live read over a network and a missed read arrives as an empty
     word. `zone_quiet` answers True, False or **None**, and a None tick
     neither counts toward his hand nor clears what is counted.
  2. THE SETTLE'S SUBJECT IS THE ACTIVITY'S OWN START. Roon reports the zone
     it had before the first note, so a quiet reading inside `MUSIC_SETTLE_S`
     is about the moment before the robot played and is discarded. Every
     instant in the settle arms is computed from `since_ts` ON THE ROW THE
     FIRST TICK WROTE -- not from a literal, and not from the test's clock --
     so `make test-clock` moves the whole file without moving an arm.
  3. THE HOLD ENDS WHEN HIS WINDOW ENDS. `window_end` is derived from
     `MUSIC_TO_H` and is TODAY'S instant in the robot's zone, so a hold taken
     at 23:59 is already lapsed rather than reaching into tomorrow evening.

**NOBODY PLAYS MUSIC HERE** (CLAUDE.md, "THE ROBOT'S SESSION"). No arm reaches
a Roon core: there is none reachable from this box. What the arms drive is the
REAL executor family over the REAL `RoonAdapter` over a scripted core whose
public surface is the installed `RoonApi`'s --

**AND THAT CHAIN IS THE POINT, NOT AN ELABORATION.** A hand-written
`FakeAdapter` one level up is faithful to the level above and blind to the
level below: that is how `RoonAdapter.volume` called the library's RELATIVE
`change_volume_percent` for eight days under a promise of an absolute set,
and 318 found it only by needing it. This brief's whole reading is one `state`
word, and that word travels `api.zones` -> `RoonAdapter.zones` ->
`RoonAdapter.now_playing` -> `roon_now_playing` -> `Readings.zone_state`. A
double written beside `roon_now_playing` would have asserted this file's idea
of that answer; `ScriptedCore` scripts the core and lets every one of those
four layers be the production one, with `AttributeError` for any name the
installed library does not carry (the discipline of
`test_roon_adapter_against_the_library.py`, pointed one level further up).
"""

from __future__ import annotations

import asyncio
import dataclasses
import inspect
from datetime import date, datetime
from datetime import time as _time
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.body.gaze_policy import FOLLOW_ANY, Policy
from brain.integrations import roon
from brain.integrations.base import IntegrationStatus
from brain.mind_loop import activities as act
from brain.store import Store
from brain.tools.registry import ToolContext
from mind.common import read_state, write_state
from roonapi import RoonApi

from mind import drives
from mind import music as music_engine
from tests.rules import relief_bench

TZ_NAME = "America/Vancouver"
TZ = ZoneInfo(TZ_NAME)

#: The day the fixtures' rows are seeded. Every instant below is derived from
#: it AND from his rule's own constants, which is 248's rule: a date literal
#: is a fuse, and `make test-clock` runs this file at +30, +180 and +400 days.
SEEDED_ON = date(2026, 10, 2)


def at_local(hour: float) -> float:
    """An epoch on `SEEDED_ON` at `hour` in the ROBOT'S zone."""
    whole = int(hour)
    minutes = int(round((hour - whole) * 60))
    return datetime.combine(SEEDED_ON, _time(whole, minutes), tzinfo=TZ).timestamp()


def clock_word(ts: float) -> str:
    """The local wall-clock time of an instant, by the standard library.

    Computed here with `datetime` and NOT with the module's own `_clock`, so
    the arm that reads the hold's sentence is checking the module against the
    clock rather than against itself.
    """
    return datetime.fromtimestamp(ts, TZ).strftime("%H:%M")


#: Inside his rule, derived from the rule.
IN_WINDOW = at_local(act.MUSIC_FROM_H + 1.0)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


# -------------------------------------------------------------- the Roon side


REAL_API = {n for n, _ in inspect.getmembers(RoonApi) if not n.startswith("_")}
#: 351: what the scripted core's library holds -- the fixtures' last-played
#: artist and the one 344's deliberation names in its own words.
LIBRARY = frozenset({"Neil Young", "Nick Drake"})


class ScriptedCore:
    """A Roon core with the INSTALLED `RoonApi`'s surface, answering a script.

    `state` is the one word this brief is about and the test moves it the way
    his hand would. `present` False takes the zone OUT of the core's listing,
    which is what an endpoint that dropped off the network looks like from
    here, and `raises` is a core that cannot be reached at all. Both are
    "could not be read" and neither is "stopped".
    """

    def __init__(self, *, state: str = "playing", volume: int | None = 42,
                 present: bool = True, raises: bool = False,
                 library: frozenset[str] = LIBRARY,
                 browse_answers: bool = True,
                 action_answers: bool = True) -> None:
        self.state = state
        self.level = volume
        self.present = present
        self.raises = raises
        #: 351: THE ARTISTS THIS CORE'S LIBRARY HOLDS. A query outside it is
        #: answered with an empty search page, so the REAL adapter refuses it
        #: `no_results` ("his library does not contain it").
        self.library = frozenset(library)
        #: 351: False is a core whose browse never answers -- `roonapi`'s
        #: `_request` returning None when its poll expires -- so the REAL
        #: adapter refuses `timeout` ("the core did not answer").
        self.browse_answers = browse_answers
        #: 351: False is a core that answers the walk and NOT the action, so
        #: the REAL adapter refuses `play_unconfirmed` -- the one refusal that
        #: does not promise nothing played (`roon.PlayUnconfirmedError`).
        self.action_answers = action_answers
        self._query = ""
        self._level: list[dict[str, str]] = []
        self.calls: list[tuple[str, Any]] = []

    def __getattr__(self, name: str) -> Any:
        #: THE WHOLE POINT. `__getattr__` runs only for names not found
        #: normally, so a name the installed class does not carry raises
        #: exactly as the real object would, and a name it DOES carry that
        #: this script has no answer for says so instead of answering a
        #: mock's default.
        if name not in REAL_API:
            raise AttributeError(
                f"{name!r} is not on the installed RoonApi "
                f"(roonapi has {len(REAL_API)} public members)")
        raise AssertionError(
            f"{name!r} exists on RoonApi but this core scripts no answer for "
            f"it; script one rather than letting an arm pass on a default")

    @property
    def zones(self) -> dict[str, Any]:
        if self.raises:
            raise OSError("the core is not reachable")
        if not self.present:
            return {}
        return {"z1": {"display_name": act.MUSIC_ZONE, "state": self.state,
                       "outputs": [{"output_id": "o1"}],
                       "now_playing": {"three_line": {
                           "line1": "Harvest", "line2": "Neil Young"}}}}

    def get_volume_percent(self, output_id: str) -> int | None:
        self.calls.append(("get_volume_percent", output_id))
        return self.level

    def set_volume_percent(self, output_id: str, percent: int) -> bool:
        self.calls.append(("set_volume_percent", (output_id, percent)))
        self.level = int(percent)
        return True

    def playback_control(self, zone_id: str, action: str) -> bool:
        #: **THE SCRIPT OWNS `state`, AND THIS CALL DOES NOT MOVE IT.** What a
        #: real core does to a zone when the robot stops it is
        #: `test_roon_transport.py`'s subject; here the state word is the
        #: SCRIPT -- what the zone reports -- and the arms assert what the
        #: robot SENT, off `calls`. A core that answered its own transport
        #: would make the readings a function of the test's other assertions.
        self.calls.append(("playback_control", (zone_id, action)))
        return True

    def browse_browse(self, opts: Any) -> dict[str, Any] | None:
        #: **351: THE CORE HOLDS A LIBRARY, BECAUSE A REFUSED PLAY NO LONGER
        #: STARTS AN ACTIVITY.** Until 351 this core had none, every play was
        #: refused, and these arms relied on `start` putting MUSIC in force
        #: with `played: false` anyway -- which was the defect 351 removes
        #: (a quiet zone after a play that never began read as his hand). The
        #: subject of the 343 arms is a music that PLAYED and then went quiet,
        #: so the play now succeeds through the REAL `play_music` walk: the
        #: search page, the `Artists` heading, the artist's page (`Play
        #: Artist` and one album, the shape of row 1189), the album's `Play
        #: Album` and its `Play Now` -- an artist plays an album (658), and
        #: since 856 a page with no album is never shuffled unasked.
        self.calls.append(("browse_browse", dict(opts)))
        if not self.browse_answers:
            return None
        key = str(opts.get("item_key") or "")
        if "input" in opts:
            self._query = str(opts["input"])
            #: Outside the library the core answers `No Results` -- the one
            #: heading the record holds for that (`roon.SEARCH_NO_RESULTS_TITLE`,
            #: 3 of 6 post-221 calls).
            self._level = ([{"title": "Artists", "item_key": "cat-artist",
                             "hint": "list"}]
                           if self._query in self.library else
                           [{"title": "No Results", "item_key": "no-results",
                             "hint": ""}])
        elif key == "cat-artist":
            self._level = [{"title": self._query, "item_key": "artist",
                            "hint": "list"}]
        elif key == "artist":
            self._level = [{"title": "Play Artist", "item_key": "play-artist",
                            "hint": "action_list"},
                           {"title": "Harvest", "subtitle": self._query,
                            "item_key": "album", "hint": "list"}]
        elif key == "album":
            self._level = [{"title": "Play Album", "item_key": "play-album",
                            "hint": "action_list"},
                           {"title": "1. Out on the Weekend",
                            "item_key": "track-1", "hint": "action_list"}]
        elif key == "play-album":
            self._level = [{"title": "Play Now", "item_key": "play-now",
                            "hint": "action"},
                           {"title": "Shuffle", "item_key": "shuffle",
                            "hint": "action"}]
        elif key == "play-artist":
            self._level = [{"title": "Shuffle", "item_key": "shuffle",
                            "hint": "action"},
                           {"title": "Start Radio", "item_key": "radio",
                            "hint": "action"}]
        else:
            #: An action: browsing it IS the play, and the core answers it.
            self._level = []
            return {"action": "none"} if self.action_answers else None
        return {"action": "list", "list": {"count": len(self._level)}}

    def browse_load(self, opts: Any) -> dict[str, Any]:
        self.calls.append(("browse_load", dict(opts)))
        return {"items": [dict(i) for i in self._level]}


class RealTools:
    """The brain's tool seam, over the REAL Roon executors. See the header.

    `Activities.tool` is `async (name, args) -> Mapping`, which in production
    is `Brain._activity_tool` through the registry. Here it is the same family
    `build_transport` registers, so a zone state this file reads has been
    through every layer the robot's own tick goes through.
    """

    def __init__(self, core: ScriptedCore | None = None, *,
                 store: Any = None) -> None:
        self.core = core or ScriptedCore()
        #: 929: the store production's `_activity_tool` hands the registry on
        #: its `ToolContext`, which the Roon boundary's one restore reads.
        self.store = store
        self.adapter = roon.RoonAdapter("core.local", 9330, "t", api=self.core)
        self.tools = {t.name: t for t in roon.build_transport(
            IntegrationStatus(name="roon"), "core.local:9330", self.adapter)}
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def __call__(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((name, dict(args)))
        tool = self.tools[name]
        ctx = (ToolContext(store=self.store, tool_name=name)
               if self.store is not None else None)
        return await tool.executor(dict(args), ctx)

    def named(self, name: str) -> list[dict[str, Any]]:
        return [a for n, a in self.calls if n == name]

    def order(self) -> list[str]:
        return [n for n, _ in self.calls]


def test_THE_CORE_REFUSES_A_NAME_THE_INSTALLED_LIBRARY_DOES_NOT_HAVE():
    """The instrument is driven before anything is built on it.

    A double that answered every name could not refute anything, which is the
    2026-09-27 rule and the reason this file scripts the core and not the
    adapter.
    """
    core = ScriptedCore()
    with pytest.raises(AttributeError):
        core.search_media  # noqa: B018 - the attribute access IS the subject
    assert "zones" in REAL_API and "set_volume_percent" in REAL_API


def test_THE_STATE_WORD_TRAVELS_THE_PRODUCTION_LAYERS():
    """`api.zones` -> adapter -> `roon_now_playing`, with nothing of ours faked.

    MUTATION: a double written beside `roon_now_playing` -- it would answer
    whatever this file believes the key is called, which is how `search_input`
    searched for the empty string for eight days.
    """
    tools = RealTools(ScriptedCore(state="paused", volume=31))
    answer = asyncio.run(tools("roon_now_playing", {"zone": act.MUSIC_ZONE}))
    assert answer["ok"] is True
    assert answer["playing"]["state"] == "paused"
    assert answer["volume"] == 31
    #: And the ABSENCES, which are what the quiet reader must not mistake.
    gone = RealTools(ScriptedCore(present=False))
    assert asyncio.run(gone("roon_now_playing", {"zone": act.MUSIC_ZONE}))["ok"] is False
    dead = RealTools(ScriptedCore(raises=True))
    assert asyncio.run(dead("roon_now_playing", {"zone": act.MUSIC_ZONE}))["ok"] is False


# ------------------------------------------------------------- the fixtures


def seed_last_played(store: Any, now: float, *, artist: str = "Neil Young",
                     title: str = "Harvest") -> None:
    """One scrobble, through `mind.music.scrobble` -- the production writer."""
    music_engine.scrobble(
        store,
        {"state": music_engine.PLAYING, "title": title, "artist": artist,
         "album": "", "zone": act.MUSIC_ZONE},
        now, tz=TZ_NAME, writer="test.343")


def seed_restless(store: Any, now: float, *, level: float = 0.0) -> None:
    """`state.mind.drives`, in the shape `residents.drives_tick` writes."""
    write_state(store, "mind.drives",
                {"levels": {d: (level if d == "restless" else 0.0)
                            for d in drives.DRIVES},
                 "updated_at": now},
                writer="test.343")


def seed_room(store: Any, now: float, *, people: int = 1) -> None:
    """`state.room_now` as perception publishes it, read by `present_now`."""
    store.set("state", "room_now",
              {"json": {"ts": now, "camera_ok": True, "people": people,
                        "unknowns": 0}},
              writer="test.343")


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


def build(store: Any, now: float, *, tools: RealTools | None = None,
          asleep: bool = False) -> act.Activities:
    mind = FakeMind(store=store, clock=now, config=Config(),
                    asleep=lambda: asleep, rest_depth=lambda: 0.0)
    #: 344: music is reached for, never executed -- so the robot here can
    #: deliberate (the REAL reflective faculty over the real client, the
    #: socket scripted by `relief_bench`) and its answer is music.
    relief_bench.wire(mind, relief_bench.engine(relief_bench.music())[0])
    relay = FakeRelay()
    if tools is not None:
        tools.store = store
    return act.Activities(mind, gaze_set=relay.set, gaze_read=relay.read,
                          tool=tools)


def run_tick(task: act.Activities) -> dict[str, Any]:
    async def go() -> dict[str, Any]:
        out = await task.tick()
        #: 344: a deliberation asked on this tick finishes inside this loop
        #: and is consumed by the NEXT tick, which is the production order.
        await relief_bench.settle(task)
        return out

    return asyncio.run(go())


def ledger_rows(store: Any, event: str) -> list[dict[str, Any]]:
    """Every row of one event, with `source=` explicit as the rule requires."""
    out = []
    for row in store.query("ledger", where={"source": act.LEDGER_SOURCE},
                           order="id asc", limit=200):
        payload = row.get("json")
        if isinstance(payload, dict) and payload.get("event") == event:
            out.append(payload)
    return out


def start_music(store: Any, core: ScriptedCore | None = None
                ) -> tuple[act.Activities, RealTools, float]:
    """One tick that puts MUSIC in force, and the START INSTANT OFF THE ROW.

    The returned instant is `since_ts` as the robot's own `start` wrote it --
    the subject of `MUSIC_SETTLE_S` -- so every later instant in an arm is
    derived from a row this fixture seeded and never from a literal.
    """
    now = IN_WINDOW
    seed_last_played(store, now)
    #: 344: restless, because music's term is the stimulation need and at
    #: zero it has no pressure at all -- and two ticks, the ask and the act.
    seed_restless(store, now, level=RESTLESS)
    seed_room(store, now)
    tools = RealTools(core)
    task = build(store, now, tools=tools)
    assert run_tick(task)["status"] == "deliberating"
    out = run_tick(task)
    assert out["status"] == "started", out
    assert out["activity"] == act.MUSIC, out
    row = read_state(store, act.STATE) or {}
    return task, tools, float(row["since_ts"])


#: The mind loop's own cadence (`mind_loop/loop.py`'s `TICK_S`), which is what
#: "two ticks" is counted in.
TICK_S = 10.0
#: 344: the stimulation need the fixtures seed, high enough that music's
#: pressure (2.0 x restless) outranks watching's 1.0 and the robot reaches.
RESTLESS = 0.9


def settle_music(store: Any, core: ScriptedCore | None = None
                 ) -> tuple[act.Activities, RealTools, float]:
    """Tick until MUSIC is in force AND KEPT, the way the live picker gets there.

    **THE FIRST TICK DOES NOT LEAVE MUSIC RUNNING, AND THAT IS THE PICKER AND
    NOT THIS FIXTURE.** `start` writes `last[MUSIC] = now`, so the activity
    that just began is damped to `DAMP_FLOOR` against itself while watching is
    undamped: the next tick prefers watching (1.0 against music's 0.508) and
    stops the music with `chosen`. One tick later watching is damped too and
    music's weight of 2.0 takes it back (0.517 against 0.254), and from there
    it is kept for as long as his rule holds. That pair is the live record 318's
    audit note quotes -- `watch` stopped `rule expired` at 05:50:35.084Z and
    `doze` started 05:50:35.085Z -- read here on the one activity it matters
    for.

    So THE ACTIVITY WHOSE START THE SETTLE IS MEASURED FROM IS THE SECOND ONE,
    and this fixture returns its `since_ts` off the row.

    **344 ENDED THAT FLAP, AND THIS FIXTURE NOW SHOWS IT.** The activity in
    force is no longer damped against itself (`activities.damping`), so the
    music the deliberation started is `kept` from the very next tick and the
    loop below settles without a stop in between; the paragraph above is the
    pre-344 record of why the loop exists. An arm that took the
    first tick's instant would be timing a grace from an activity that no
    longer exists, and the two readings it waited for would be about a
    different one.
    """
    now = IN_WINDOW
    seed_last_played(store, now)
    seed_restless(store, now, level=RESTLESS)
    seed_room(store, now)
    tools = RealTools(core)
    task = build(store, now, tools=tools)
    assert run_tick(task)["status"] == "deliberating"
    assert run_tick(task)["activity"] == act.MUSIC
    kept = 0
    for step in range(1, 9):
        out = tick_at(task, store, now + step * TICK_S)
        kept = (kept + 1 if out.get("status") == "kept"
                and out.get("activity") == act.MUSIC else 0)
        if kept >= 2:
            break
    assert kept >= 2, "music never settled into being kept by the picker"
    row = read_state(store, act.STATE) or {}
    assert row["activity"] == act.MUSIC
    return task, tools, float(row["since_ts"])


def past_settle(task: act.Activities, started: float) -> float:
    """The first instant a quiet reading can COUNT, derived and never typed.

    Past `MUSIC_SETTLE_S` after the ROW'S own start, and after the last tick
    this task has already seen.
    """
    return max(task.now() + TICK_S, started + act.MUSIC_SETTLE_S + 1.0)


def hand_stops(store: Any) -> list[dict[str, Any]]:
    return [s for s in ledger_rows(store, act.EVENT_STOP)
            if s.get("reason") == act.REASON_HIS_HAND]


def tick_at(task: act.Activities, store: Any, when: float) -> dict[str, Any]:
    """One more tick at `when`, with the room still read as occupied.

    The room row is re-seeded because `residents.present_now` has its own
    freshness and his rule needs somebody present -- an arm whose music
    stopped because the roster went stale would be about the wrong clause.
    """
    task.mind.clock = when
    seed_room(store, when)
    return run_tick(task)


# ------------------------------------------------- 1. the two quiet readings


def test_a_zone_quiet_on_two_ticks_past_the_settle_is_his_hand(store):
    """**THE DEFECT HE REPORTED, AND THE WHOLE STOP.**

    MUTATION (and it is the pre-343 code): no `zone_state` reading at all, so
    the tick answers `kept` for ever and the next `chosen` stop hands the
    picker his evening back.

    The stop is his hand's: the reason it CARRIES is the reason it HAPPENED
    (the 318 note), the level the robot set is put back, NO TRANSPORT IS SENT
    -- he is already holding it -- and the hold is on the row with what was
    read and when.
    """
    task, tools, started = settle_music(store)

    #: **THE TRANSPORTS SENT BEFORE HIS HAND.** Under 343 this was not zero:
    #: the picker's own `chosen` stop of music's first start sent one -- the
    #: flap 343 measured, `start` damping the activity in force against
    #: itself. **344 ENDED IT, SO IT IS ZERO NOW**, and the line that asserted
    #: `>= 1` was asserting the churn he reported; it is the one assertion in
    #: this file 344 changed (brief 344 build step 0). This arm is still about
    #: the stop that must send NONE, counted from here.
    sent_before = len(tools.named("roon_transport"))
    assert sent_before == 0, "the picker stopped its own music before his hand"

    #: His hand, between two ticks.
    tools.core.state = "paused"
    quiet_at = past_settle(task, started)
    first = tick_at(task, store, quiet_at)
    assert first == {"status": "kept", "activity": act.MUSIC}, (
        "ONE quiet reading is not his hand")

    second = tick_at(task, store, quiet_at + TICK_S)
    assert second["status"] == "stopped"
    assert second["reason"] == act.REASON_HIS_HAND
    assert act.REASON_HIS_HAND in act.REASONS

    #: **NO TRANSPORT, AND THE LEVEL BACK.** A stop on top of his own would be
    #: the robot taking away whatever he started in the seconds since.
    assert len(tools.named("roon_transport")) == sent_before, (
        "his hand's stop sent a transport of its own")
    assert second["music"]["transport_sent"] is False
    assert second["music"]["volume_restored"] is True
    assert second["music"]["volume_before"] == 42
    assert tools.named("roon_volume")[-1] == {"zone": act.MUSIC_ZONE, "percent": 42}
    assert tools.core.level == 42

    #: **THE HOLD, ON THE ROW**, ending when his window ends.
    row = read_state(store, act.STATE) or {}
    assert row["music_held_until"] == act.window_end(task.now(), TZ_NAME)
    assert row["music_hand_at"] == task.now()

    #: **AND THE STOP ROW SAYS WHAT IT READ**, which is the only account of a
    #: refusal that will last the rest of the evening.
    stop = ledger_rows(store, act.EVENT_STOP)[-1]
    assert stop["reason"] == act.REASON_HIS_HAND
    assert stop["zone_state"] == "paused"
    assert stop["quiet_ticks"] == act.HAND_TICKS
    assert stop["hand_at"] and stop["held_until"] and stop["started_at"]
    assert stop["music"]["transport_sent"] is False


def test_one_quiet_reading_between_two_notes_stops_nothing(store):
    """MUTATION: stop on the FIRST quiet reading (no debounce at all).

    A lagging zone subscription answers `paused` once while the next track
    loads. One reading is not his hand, and a note CLEARS the case rather than
    leaving it half made.
    """
    task, tools, started = settle_music(store)
    quiet_at = past_settle(task, started)
    for step, state in ((0.0, "paused"), (1.0, "playing"), (2.0, "paused")):
        tools.core.state = state
        out = tick_at(task, store, quiet_at + step * TICK_S)
        assert out == {"status": "kept", "activity": act.MUSIC}, (step, state)
    assert hand_stops(store) == []
    assert task._quiet == 1, "one reading stands, and the note before it cleared"


def test_a_quiet_zone_inside_the_settle_counts_nothing(store):
    """MUTATION: measure the settle from the TICK, or drop it, or use `>=`.

    Roon reports the zone it had before the first note, so `stopped` in the
    first seconds is about the moment before the robot played, and counting it
    would make every start of his music its own hand-stop twenty seconds
    later.

    **THE SUBJECT IS READ, NOT TYPED.** The `Readings` here come from
    `take_readings` over the row the production start wrote, so
    `music_started_at` IS that row's `since_ts`, and every instant below is
    that instant plus the rule's own constant. `make test-clock` moves the
    seeded day and no arm moves with it.
    """
    task, _tools, started = start_music(store)
    reading = act.take_readings(store, task.now(), tz=TZ_NAME)
    assert reading.music_started_at == started, "the settle's subject is the row"
    quiet = dataclasses.replace(reading, zone_state="stopped")
    for when in (started + 1.0, started + act.MUSIC_SETTLE_S - 1.0,
                 started + act.MUSIC_SETTLE_S):
        assert task._hand_ticks(quiet, when) == 0, when
    #: A HAIR PAST IT the same silence counts, so the arm is about the grace
    #: and not about a reading that could never count at all.
    assert task._hand_ticks(quiet, started + act.MUSIC_SETTLE_S + 0.001) == 1
    assert task._hand_ticks(quiet, started + act.MUSIC_SETTLE_S + TICK_S) == (
        act.HAND_TICKS)


# ------------------------------------------- 2. three states where there are three


def test_a_zone_that_cannot_be_read_is_not_a_zone_that_is_stopped(store):
    """**MUTATION: `zone_quiet` as a bool** -- `state != "playing"`, which is
    the shape this whole box spent 2026-10-30 on: a reading taken without
    establishing that its subject was observable.

    The endpoint leaves the core's listing (a zone off the network) and the
    core stops answering at all. Neither is silence, the count never moves,
    and his music keeps playing -- which is the right answer, because nobody
    touched it.
    """
    task, tools, started = settle_music(store)
    quiet_at = past_settle(task, started)
    tools.core.present = False
    for step in range(3):
        out = tick_at(task, store, quiet_at + step * TICK_S)
        assert out == {"status": "kept", "activity": act.MUSIC}, step
        assert task._quiet == 0, step
    tools.core.raises = True
    out = tick_at(task, store, quiet_at + 3 * TICK_S)
    assert out == {"status": "kept", "activity": act.MUSIC}
    assert task._quiet == 0
    assert task.counters.get("zone_unreadable", 0) >= 4
    assert hand_stops(store) == []


def test_the_three_states_and_a_missed_read_neither_counts_nor_clears(store):
    """The reader itself, and then the counter over a blind tick.

    **A MISSED READ STANDS STILL, AND BOTH OTHER CHOICES ARE WRONG.** Counting
    it would stop his music on one Roon hiccup; CLEARING on it would let a
    flaky core keep the robot playing over his hand for ever. So the case is
    neither made nor unmade, and the two readings that make it may have a
    blind tick between them.
    """
    assert act.zone_quiet("playing") is False
    assert act.zone_quiet("loading") is False, (
        "a zone fetching the robot's own first track is not a stopped zone")
    assert act.zone_quiet("paused") is True
    assert act.zone_quiet("stopped") is True
    assert act.zone_quiet("PAUSED") is True, "the core's casing is not a state"
    for absent in ("", "   ", None):
        assert act.zone_quiet(absent) is None, absent

    task = build(store, IN_WINDOW)
    started = IN_WINDOW

    def seen(word: str) -> act.Readings:
        return act.Readings(zone_state=word, music_started_at=started)

    past = started + act.MUSIC_SETTLE_S + 1.0
    assert task._hand_ticks(seen("paused"), past) == 1
    assert task._hand_ticks(seen(""), past + 10.0) == 1, "held, not cleared"
    assert task._hand_ticks(seen("paused"), past + 20.0) == act.HAND_TICKS
    assert task._hand_ticks(seen("playing"), past + 30.0) == 0, "a note clears it"
    assert task._hand_ticks(seen(""), past + 40.0) == 0, "and nothing revives it"


# ------------------------------------------------------- 3. the refusal clause


def passing_readings(**kw: Any) -> act.Readings:
    """A `Readings` on which every OTHER clause of his rule passes."""
    base: dict[str, Any] = dict(
        music_enabled=True, conversation_open=False,
        music_zone=act.MUSIC_ZONE, local_hour=act.MUSIC_FROM_H + 1.0,
        present=True, people=1, presence_why="present",
        content={"type": "artist", "query": "Neil Young",
                 "from": act.CONTENT_LAST_PLAYED},
        tz=TZ_NAME)
    base.update(kw)
    return act.Readings(**base)


def test_the_hold_refuses_music_though_every_other_clause_passes():
    """MUTATION: no sixth clause, which is the pre-343 rule.

    The picker is left able to choose music; what refuses it is HIS RULE
    gaining a clause, which is why this arm asserts `choose` does not name
    music rather than asserting what it names instead. Brief 344 replaces
    music's constant pressure with a deliberated reach and this arm holds
    either way: a reach still has to pass the bounds.
    """
    assert act.music_refusal(passing_readings()) is None, (
        "the arm needs every other clause to pass")
    hand = at_local(act.MUSIC_FROM_H + 1.0)
    until = act.window_end(hand, TZ_NAME)
    r = passing_readings(music_hand_at=hand, music_held_until=until,
                         restless=0.9, research_quiet=True, research_wired=True)
    why = act.music_refusal(r)
    assert why is not None
    assert why == (f"he stopped it at {clock_word(hand)}; "
                   f"held until {clock_word(until)}")
    assert clock_word(until).startswith(f"{int(act.MUSIC_TO_H):02d}:"), (
        "the hold ends at his rule's own hour")
    assert act.AVAILABLE[act.MUSIC](r) is False
    chosen = act.choose(r, hand + 60.0)
    assert chosen is not None, "the robot still has its own business"
    assert chosen.name != act.MUSIC


def test_SIX_CLAUSES_AND_HIS_HAND_IS_TESTED_BEFORE_THE_LIBRARY():
    """The count is a fact about the body, not about the sentence above it.

    MUTATION: the pre-343 docstring, which said FIVE while the body had six --
    the content clause arrived and the sentence did not move, and brief 343
    inherited the miscount. Every clause is driven to a DISTINCT refusal here,
    so a seventh cannot arrive quietly either. BRIEF 958 (decision 406): the
    presence clause is gone, seven to six; an empty room refuses nothing.
    """
    hand = at_local(act.MUSIC_FROM_H + 1.0)
    until = act.window_end(hand, TZ_NAME)
    whys = [
        act.music_refusal(passing_readings(music_enabled=False)),
        act.music_refusal(passing_readings(conversation_open=True)),
        act.music_refusal(passing_readings(music_zone="Bedroom")),
        act.music_refusal(passing_readings(local_hour=act.MUSIC_FROM_H - 1.0)),
        act.music_refusal(passing_readings(music_hand_at=hand,
                                           music_held_until=until)),
        act.music_refusal(passing_readings(content=None)),
    ]
    assert all(w for w in whys), whys
    assert len(set(whys)) == 6, "two clauses answer the same sentence"
    assert act.music_refusal(passing_readings(present=False, people=0)) is None
    doc = act.music_refusal.__doc__ or ""
    assert "SIX clauses" in doc, (
        "the docstring's count and the body's disagree, which is how the "
        "pre-343 miscount survived")
    #: **THE ORDER: HIS HAND BEFORE THE LIBRARY.** With nothing to play AND a
    #: hold in force, the reason he is owed is his own.
    both = passing_readings(music_hand_at=hand, music_held_until=until,
                            content=None)
    assert act.music_refusal(both) == whys[4]


# --------------------------------------------------------------- 4. the window


def test_the_hold_ends_when_HIS_window_ends_and_never_tomorrow():
    """MUTATION: `now + 3600`, or tomorrow's window, or a literal 22:00.

    The hold is scoped to one evening and `window_end` is derived from
    `MUSIC_TO_H`, so moving his rule moves the hold with it. The 23:59 arm is
    the one that matters: today's close is ALREADY PAST then, so a hold taken
    at that moment is lapsed on arrival rather than silently holding his music
    off through tomorrow evening.
    """
    inside = at_local(act.MUSIC_FROM_H + 1.0)
    end = act.window_end(inside, TZ_NAME)
    local = datetime.fromtimestamp(end, TZ)
    assert local.hour == int(act.MUSIC_TO_H) and local.minute == 0
    assert local.date() == SEEDED_ON, "today's window, in the robot's own zone"
    assert end > inside
    assert act.hold_now({"music_held_until": end, "music_hand_at": inside},
                        inside) == (inside, end)
    #: The instant it lapses is the window's own close, not a tick later.
    assert act.hold_now({"music_held_until": end}, end) == (0.0, 0.0)

    late = at_local(23.0 + 59.0 / 60.0)
    assert act.window_end(late, TZ_NAME) < late
    assert act.hold_now({"music_held_until": act.window_end(late, TZ_NAME),
                         "music_hand_at": late}, late) == (0.0, 0.0)

    yesterday = inside - 86400.0
    assert act.hold_now({"music_held_until": act.window_end(yesterday, TZ_NAME),
                         "music_hand_at": yesterday}, inside) == (0.0, 0.0)


def test_a_hold_from_yesterday_is_lapsed_in_the_readings(store):
    """MUTATION: read the row's hold without comparing it to `now`.

    The lapse is a reading, so it happens in the one place the row is read and
    not in the clause -- `music_held_until` on a `Readings` means IN FORCE.
    """
    seed_last_played(store, IN_WINDOW)
    seed_room(store, IN_WINDOW)
    yesterday = IN_WINDOW - 86400.0
    write_state(store, act.STATE,
                {"activity": None,
                 "music_hand_at": yesterday,
                 "music_held_until": act.window_end(yesterday, TZ_NAME),
                 "updated_at": yesterday},
                writer="test.343")
    r = act.take_readings(store, IN_WINDOW, tz=TZ_NAME)
    assert r.music_held_until == 0.0 and r.music_hand_at == 0.0
    assert act.music_refusal(r) is None, (
        "his hand last evening does not refuse this one")


# ----------------------------------------------------- 5. whose stop it was


def test_the_robots_OWN_four_stops_set_no_hold(store):
    """MUTATION: write the hold in `stop` for every reason.

    A hold the robot set for itself would be a rule refusing its own author:
    `chosen` is the picker preferring something else one tick later, and a
    hold there would take music out of the evening on the robot's own whim.
    The transport IS sent for all four, which is the other half of the
    distinction -- the robot's stop has to actually stop the zone.
    """
    task, tools, started = start_music(store)
    row = dict(read_state(store, act.STATE) or {})
    assert row["activity"] == act.MUSIC
    for reason in (act.REASON_CHOSEN, act.REASON_CONVERSATION,
                   act.REASON_EXPIRED, act.REASON_REST):
        tools.core.state = "playing"
        asyncio.run(task.stop(row, reason, started + 60.0))
        written = read_state(store, act.STATE) or {}
        assert "music_held_until" not in written, reason
        assert written["reason"] == reason
    sent = tools.named("roon_transport")
    assert len(sent) == 4 and {a["action"] for a in sent} == {"stop"}
    stops = ledger_rows(store, act.EVENT_STOP)
    assert [s["reason"] for s in stops] == [
        act.REASON_CHOSEN, act.REASON_CONVERSATION, act.REASON_EXPIRED,
        act.REASON_REST]
    assert not any("held_until" in s for s in stops)


def test_the_hold_outlives_the_process_and_every_row_written_after_it(store):
    """**MUTATION: do not carry the hold forward** -- and this is the one that
    would have shipped looking fixed.

    `_write` replaces the state row WHOLE. The picker starts `watch` ten
    seconds after his hand, and a hold that was not copied onto that row would
    be gone with it: his music back inside one tick, with a refusal clause in
    the code to prove it had been thought about. The restart half is the same
    row read by a NEW `Activities` -- the hold lives on the row and the quiet
    count does not, which is why a restart costs two more readings and never
    his evening.
    """
    task, tools, started = settle_music(store)
    tools.core.state = "stopped"
    quiet_at = past_settle(task, started)
    tick_at(task, store, quiet_at)
    out = tick_at(task, store, quiet_at + TICK_S)
    assert out["reason"] == act.REASON_HIS_HAND
    hand_at = task.now()
    until = act.window_end(hand_at, TZ_NAME)

    #: A FRESH PROCESS: a new instance over the same store, nothing in memory.
    later = hand_at + 60.0
    fresh = build(store, later, tools=RealTools(ScriptedCore()))
    assert fresh._quiet == 0
    out = tick_at(fresh, store, later)
    assert out["status"] == "started"
    assert out["activity"] != act.MUSIC, "his hand outlives the process"
    row = read_state(store, act.STATE) or {}
    assert row["activity"] == out["activity"]
    assert row["music_held_until"] == until, (
        "the hold was dropped by the next row written over it")
    assert row["music_hand_at"] == hand_at

    #: And the readings off that row still refuse, by the same clause.
    r = act.take_readings(store, later + 10.0, tz=TZ_NAME)
    assert act.music_refusal(r) == act.hand_clause(hand_at, until, TZ_NAME)

    #: Past the window it lapses by its OWN time and no tick cleared it.
    after = act.take_readings(store, until + 1.0, tz=TZ_NAME)
    assert after.music_held_until == 0.0
    assert read_state(store, act.STATE)["music_held_until"] == until


# ------------------------------------------------------------- 6. the surfaces


def test_the_health_block_says_why_music_will_not_start(store):
    """MUTATION: keep the hold off `/health`.

    The one surface he or a session reads has to carry the reason, and the
    SAME sentence the clause returns -- two spellings of a refusal is how a
    surface comes to disagree with the picker.
    """
    task, tools, started = settle_music(store)
    assert task.health()["music_hold"] is None
    tools.core.state = "paused"
    quiet_at = past_settle(task, started)
    tick_at(task, store, quiet_at)
    out = tick_at(task, store, quiet_at + TICK_S)
    assert out["reason"] == act.REASON_HIS_HAND
    block = task.health()
    assert block["music_hold"] == act.hand_clause(
        task.now(), act.window_end(task.now(), TZ_NAME), TZ_NAME)
    assert "he stopped it at" in block["music_hold"]
    assert block["reason"] == act.REASON_HIS_HAND
    assert block["activity"] is None


def test_a_tick_that_cannot_USE_the_reading_does_not_stop_to_ask_the_house(store):
    """**MUTATION: read the zone at the top of every tick.**

    4.4's one timing requirement is that a conversation stops an activity
    within ONE tick, and `roon_now_playing` is capped at `NOW_TIMEOUT_S` (30 s)
    inside a one-instance 10 s job. A conversation opening, the rest scalar
    sinking, and a music activity whose window has closed all stop what is
    running BEFORE the hand check is reached -- so a reading nobody can read
    must not stand in front of the stop he is owed. This is why the reading is
    conditional and not simply first.
    """
    task, tools, started = settle_music(store)
    reading = act.take_readings(store, task.now(), tz=TZ_NAME)
    assert reading.current == act.MUSIC

    for blind in (dataclasses.replace(reading, conversation_open=True),
                  dataclasses.replace(reading, asleep=True),
                  dataclasses.replace(reading, local_hour=act.MUSIC_TO_H)):
        before = len(tools.named("roon_now_playing"))
        got = asyncio.run(task._with_zone_state(blind, task.now()))
        assert got.zone_state == ""
        assert len(tools.named("roon_now_playing")) == before

    #: AND AN ORDINARY TICK DOES ASK, so the arm is about the branches and not
    #: about a reading that never happens.
    got = asyncio.run(task._with_zone_state(reading, task.now()))
    assert got.zone_state == "playing"

    #: End to end on the rest path: the stop lands in the tick it is owed.
    asked = len(tools.named("roon_now_playing"))
    task.mind.asleep = lambda: True
    out = tick_at(task, store, task.now() + TICK_S)
    assert out["status"] == "stopped" and out["reason"] == act.REASON_REST
    assert len(tools.named("roon_now_playing")) == asked


def test_the_tick_is_what_fills_the_zone_state(store):
    """The one `Readings` field `take_readings` does not write, and its writer.

    A field nothing fills is a guard that can never fire -- the shape of the
    pre-343 defect itself -- so the writer is asserted here rather than
    assumed, and the settle's subject is asserted to BE the row's own
    `since_ts` rather than any clock the test holds.
    """
    task, tools, started = start_music(store)
    assert tools.order() == ["roon_now_playing", "roon_volume", "roon_play_music"], (
        "ONE look per tick: the reading `readings` takes for the state is the "
        "one `_start_music` spends for the level it will restore")
    row = read_state(store, act.STATE) or {}
    assert act.take_readings(store, task.now(), tz=TZ_NAME).zone_state == "", (
        "the store holds no transport state; it is a live read")
    r = asyncio.run(task.readings(task.now()))
    assert r.zone_state == "playing"
    assert r.music_started_at == float(row["since_ts"]) == started
    assert r.tz == TZ_NAME

    #: AND IT IS NOT READ WHEN MUSIC IS NOT THE QUESTION. The activity ends
    #: through the production writer and the music knob goes off, so neither
    #: branch of `_with_zone_state` holds and the house is not asked at all.
    asyncio.run(task.stop(row, act.REASON_REST, task.now()))
    quiet = build(store, task.now(), tools=RealTools())
    quiet.mind.config = Config(activities_music=False)
    r = asyncio.run(quiet.readings(task.now()))
    assert r.current is None and r.zone_state == ""
    assert quiet.tool.calls == []
