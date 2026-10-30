"""318: alone, the robot has its own business. `personality.md` 4.4 and 3.1.

**THE DEFECT THIS CLOSES.** Section 14's 4.4 row read NOT BUILT: *nothing
chose an activity*. The parts were all here and unjoined -- `Explore` and the
relay's `set_policy` (the body signature), `inner_life`'s research pass (the
reading), the rest scalar's `request_doze` (the dozing), the Roon transport
(the music, live since 2026-10-17), `mood.discharge_engagement` (the
discharge) and `social/moment.py`'s `OPENNESS_ABSORBED`, whose own comment
said it waits for "a later faculty with a stable reading". This module is
that faculty.

**THE PICKER IS PRESSURE, NEVER A ROTATION** (`social-autonomy-design.md`
3.7, RRRobot's C1 kept: "weight x recency damping x availability, variety by
pressure, not a rotation scheduler"). `choose` is PURE over `Readings` and
`now`: the weights, the damping and the availability predicates are DATA
below, so every arm is driven with no store, no clock and no relay --
`inner_life.choose_trigger`'s shape, for its reason.

**THE FOUR ARE RYAN'S, NOT A MENU WE PICKED** (RYAN-DECISIONS 26, answer 4,
2026-09-30, verbatim): "All four activities. Music under RRRobot's rule: the
office zone, volume 8, 17:00 to 22:00". So the music rule is not this
module's to soften, and `music_refusal` below states every clause of it with
the reading that refused, because a bare False could not say which clause
closed the door.

**NOBODY PLAYS MUSIC AS A TEST** (CLAUDE.md, "THE ROBOT'S SESSION"). No arm
in `tests/` calls a transport. The robot's own first play is the production
event and is read afterwards as an `activity.start` row carrying the zone and
the volume.

**WHAT IS NOT HERE, AND THAT IS THE POINT.** No new gaze writer (the
signature goes through `GazeRelay.set_policy`, which writes the existing
`social.gaze_policy` row through its own `on_change`), no new agenda writer
(a reading pass's residue is the inner life's own effects: a `WONDER` through
`route_effects.note_curiosity`, an `IDEA` through `agenda.add`), no speech
and no proposal row -- an activity is something the robot DOES, and 4.4 says
its residue becomes agenda items, not sentences.

**THE DISCHARGE IS ON DOING, NEVER ON LOOKING** (4.4: "doing something alone
genuinely satisfies restlessness, logging 'nothing to do' does not"). A tick
that chooses nothing writes NO row at all and moves no anchor.
"""

from __future__ import annotations

import asyncio
import dataclasses
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from mind.common import (
    DEFAULT_TZ,
    append_ledger,
    iso,
    local_hour_float,
    read_state,
    write_state,
)

from ..body.gaze_policy import (
    CHECKIN_DWELL_S,
    CHECKIN_S,
    EXPLORE_PERIOD_S,
    FOLLOW_ANY,
    Explore,
    Policy,
    describe,
)
from ..integrations.roon import MUSIC_ZONE_KEY, ZONE_DEFAULT
from ..social import rows as social_rows

log = logging.getLogger(__name__)

#: The four. The ORDER IS THE TIE-BREAK -- `choose` keeps the earlier one on
#: an exact tie -- so the picker is deterministic without an rng, which is
#: what lets a test assert a sequence.
WATCH = "watch"
READ = "read"
DOZE = "doze"
MUSIC = "music"
ACTIVITIES: tuple[str, ...] = (WATCH, READ, DOZE, MUSIC)

#: `state.mind.activity`: what it is doing, since when, under which signature,
#: and the zone and volume while music is playing. Read by `/health.mind` and
#: by the console's mind page (`console/mind_views.py:ROUTE_STATE`).
STATE = "mind.activity"
WRITER = "brain.mind_loop.activities"
#: The `social` source, which is where the gaze policy row, the agenda's
#: collect and the moment's own rows already live. **NOT a new source**: the
#: `ledger.source` column is CHECK-constrained (`store/schema.sql:157`), so a
#: new name is a migration, and an activity is a social-layer act.
LEDGER_SOURCE = social_rows.SOURCE
EVENT_START = "activity.start"
EVENT_STOP = "activity.stop"

#: The four reasons a row carries, and the whole closed set.
REASON_CHOSEN = "chosen"
REASON_CONVERSATION = "conversation opened"
REASON_EXPIRED = "rule expired"
REASON_REST = "rest"
REASONS: tuple[str, ...] = (REASON_CHOSEN, REASON_CONVERSATION,
                            REASON_EXPIRED, REASON_REST)

#: **THE MUSIC RULE, HIS WORDS** (RYAN-DECISIONS 26 answer 4). The zone is the
#: OFFICE BY NAME and the name comes from the brain's integrations env
#: (`MUSIC_ZONE`, default `Office`) -- `ZONE_DEFAULT` is imported so the zone
#: this module tests against and the zone `roon.py` resolves against are one
#: constant, never two spellings.
MUSIC_ZONE = ZONE_DEFAULT
MUSIC_VOLUME = 8
#: 17:00 to 22:00 IN THE ROBOT'S ZONE, read through `mind.common`'s own
#: `local_hour_float` on `MindConfig.tz` (`America/Vancouver`). A UTC hour
#: here would be the 2026-10-17 fault again: the box is UTC, so a wall-clock
#: window taken off its clock is seven hours wrong and nothing says so.
MUSIC_FROM_H = 17.0
MUSIC_TO_H = 22.0

#: HOW FAR AN ACTIVITY'S PRESSURE DROPS THE INSTANT IT HAS JUST RUN, and how
#: long it takes to come back. This is the whole of "variety by pressure": the
#: robot does not repeat itself while something else wants doing more, and
#: nothing anywhere holds a rotation or a counter (RYAN-DECISIONS 83).
DAMP_FLOOR = 0.25
DAMP_RECOVER_S = 1800.0

#: **THE BODY SIGNATURES** (4.4: "each has a body signature so a watching
#: robot and a reading robot look different"; 3.1's row names them). Four
#: DISTINCT values of the relay's own policy types, because `GazePolicyDriver.
#: set` answers False for a policy already in force -- two signatures that
#: compared equal would be one signature and the second push would write no
#: row.
#:
#:   * watching: `Explore`'s own shape, the room at its own tempo;
#:   * reading: a slow, low, absorbed pattern -- the period four times
#:     `Explore`'s and the check-in stretched to match, so the head rests on
#:     one spot and comes back to a face rarely instead of sweeping;
#:   * dozing: `FOLLOW_ANY`, which is the relay pushing NO synthetic target of
#:     its own. 3.1's rest path owns the head from there ("rest scales and
#:     then silences every idle policy"), and a dozing robot that explored
#:     would be the gaze policy arguing with the rest scalar;
#:   * music: a loose pattern, slower than watching and faster than reading,
#:     with watching's check-in -- the robot is listening, not studying.
READ_PERIOD_S = (64.0, 160.0)
READ_CHECKIN_S = (120.0, 240.0)
MUSIC_PERIOD_S = (24.0, 70.0)
SIGNATURES: Mapping[str, Policy] = {
    WATCH: Explore(period_s=EXPLORE_PERIOD_S, checkin_s=CHECKIN_S,
                   checkin_dwell_s=CHECKIN_DWELL_S),
    READ: Explore(period_s=READ_PERIOD_S, checkin_s=READ_CHECKIN_S,
                  checkin_dwell_s=CHECKIN_DWELL_S),
    DOZE: FOLLOW_ANY,
    MUSIC: Explore(period_s=MUSIC_PERIOD_S, checkin_s=CHECKIN_S,
                   checkin_dwell_s=CHECKIN_DWELL_S),
}

#: The content legs, in order, and the row says WHICH ONE answered.
CONTENT_TASTE = "taste"
CONTENT_LAST_PLAYED = "last_played"


@dataclass(frozen=True)
class Readings:
    """What the picker decides from, taken once per tick.

    Frozen, so `choose` is a pure function of them: every arm below can be
    driven true and false with no store, no clock and no relay.

    **EVERY FIELD HAS A WRITER IN `take_readings`.** A field a reading never
    fills is a guard that can never fire, which is the shape of every blind
    instrument in this repository's record.
    """

    #: `BRAIN_MIND_ACTIVITIES` and `BRAIN_MIND_ACTIVITIES_MUSIC`, both read off
    #: `MindConfig` (whose `from_env` is the ALLOWLIST form) and carried HERE
    #: rather than consulted in `tick`, so the knob-off arm is a fact about
    #: the readings and `choose` is the one place that decides nothing happens.
    enabled: bool = True
    music_enabled: bool = True
    #: `social/scene.py:in_conversation` -- the scene row's own verdict, read
    #: by the writer's reader and never re-derived here.
    conversation_open: bool = False
    #: The rest scalar, through the loop's own `asleep` door, and its depth.
    asleep: bool = False
    rest_depth: float = 0.0
    #: `residents.present_now` -- the roster's OWN freshness word. `present`
    #: fails OPEN on an unreadable row (its own documented bargain), which is
    #: why the music rule tests the COUNTS as well: a fail-open True with
    #: zero people is "cannot tell", not "somebody is there", and his rule
    #: says someone present.
    present: bool = False
    people: int = 0
    unknowns: int = 0
    presence_why: str = ""
    #: The stimulation need's level off `state.mind.drives`, where
    #: `residents.drives_tick` puts it.
    restless: float = 0.0
    #: The robot's own local hour as a fraction, on `MindConfig.tz`.
    local_hour: float = 0.0
    #: `MUSIC_ZONE` from the brain's integrations env, verbatim.
    music_zone: str = MUSIC_ZONE
    #: Is there anything to play? The content chain's answer, or None.
    content: Mapping[str, Any] | None = None
    #: `inner_life.research_budget`: is this a pass nothing is waiting on? It
    #: is the READ activity's availability, because reading IS that pass.
    research_quiet: bool = False
    #: Has the inner life been built in this process (the knob)? Without it
    #: there is no reading pass to run and `read` is unavailable rather than
    #: chosen and silently inert.
    research_wired: bool = False
    #: name -> when it last ran, off the state row this module persists, so
    #: the damping survives a restart.
    last: Mapping[str, float] = field(default_factory=dict)
    #: What is in force right now, or None.
    current: str | None = None


@dataclass(frozen=True)
class Activity:
    """One choice: what to do, the body signature, and the pressure behind it."""

    name: str
    signature: Policy
    pressure: float
    why: str


# ------------------------------------------------------------- the pressures


@dataclass(frozen=True)
class Pressure:
    """One activity's weight and the reading its want is proportional to.

    `term` is the QUANTITY (a need, never a switch: `personality.md` 5.2),
    `weight` is what one unit of it is worth against the others.
    """

    name: str
    weight: float
    term: Callable[[Readings], float]
    why: str


#: WATCHING IS THE FLOOR AND ITS TERM IS 1.0: the room is always there, which
#: is what makes 4.4's last sentence true -- after a conversation ends the
#: robot returns to an activity rather than staring, because there is always
#: at least one activity with pressure.
#:
#: Reading rides the stimulation need, dozing rides the rest depth, and music
#: is a constant want that its RULE -- not its pressure -- keeps rare.
PRESSURES: tuple[Pressure, ...] = (
    Pressure(WATCH, 1.0, lambda r: 1.0, "the room is there"),
    Pressure(READ, 2.0, lambda r: r.restless, "restless, and nothing is waiting"),
    Pressure(DOZE, 1.5, lambda r: r.rest_depth, "sinking"),
    Pressure(MUSIC, 2.0, lambda r: 1.0, "the evening, and somebody is here"),
)


def music_refusal(r: Readings) -> str | None:
    """Which clause of his rule refuses music now, or None when it may play.

    **THE REASON IS RETURNED, NOT A BOOL.** Five clauses can close this door
    and `/health` and the row both have to say which one did; a predicate that
    answered False would make "the zone is wrong" and "it is 3 p.m."
    indistinguishable on the one surface anybody will read.
    """
    if not r.music_enabled:
        return "the music knob is off"
    if r.conversation_open:
        return "a conversation is open"
    if r.music_zone.strip().lower() != MUSIC_ZONE.strip().lower():
        return f"the zone is {r.music_zone!r} and his rule is {MUSIC_ZONE!r}"
    if not MUSIC_FROM_H <= r.local_hour < MUSIC_TO_H:
        return (f"it is {r.local_hour:.2f} local and his rule is "
                f"{MUSIC_FROM_H:.0f}:00 to {MUSIC_TO_H:.0f}:00")
    #: THE COUNTS, not only the word: see `Readings.present`.
    if not (r.present and (r.people + r.unknowns) > 0):
        return f"nobody present ({r.presence_why or 'no reading'})"
    if not r.content:
        return "nothing to play"
    return None


#: **THE AVAILABILITY PREDICATES, AS DATA.** Availability is the third factor
#: of the C1 formula and it is a HARD gate, not a weight: an unavailable
#: activity is excluded, never scaled to a small number that could still win.
AVAILABLE: Mapping[str, Callable[[Readings], bool]] = {
    #: Asleep, this layer does nothing at all: every activity is the robot
    #: being awake and doing something, and a sleeping robot's head belongs to
    #: the rest scalar (RYAN-DECISIONS 68).
    WATCH: lambda r: not r.asleep,
    READ: lambda r: not r.asleep and r.research_wired and r.research_quiet,
    DOZE: lambda r: not r.asleep,
    MUSIC: lambda r: not r.asleep and music_refusal(r) is None,
}


def damping(name: str, r: Readings, now: float) -> float:
    """The recency damper: `DAMP_FLOOR` just after it ran, 1.0 once recovered.

    Linear over `DAMP_RECOVER_S`, and NEVER zero -- an activity that could be
    damped to nothing would be a rotation with extra steps, which is the one
    shape 3.7 forbids. An activity that has never run is undamped, so a fresh
    store does not have to wait to be interesting.
    """
    last = r.last.get(name)
    if last is None:
        return 1.0
    age = max(0.0, float(now) - float(last))
    return DAMP_FLOOR + (1.0 - DAMP_FLOOR) * min(1.0, age / DAMP_RECOVER_S)


def choose(readings: Readings, now: float) -> Activity | None:
    """The C1 picker: weight x term x recency damping, availability as a gate.

    PURE. None means "nothing to do", and a None tick writes no row and
    discharges nothing.

    An open conversation is None before anything else is weighed: the robot's
    own business is what it does when nobody is talking to it, and the caller
    reads this same None as "stop what is running".
    """
    if not readings.enabled or readings.conversation_open:
        return None
    best: Activity | None = None
    for spec in PRESSURES:
        if not AVAILABLE[spec.name](readings):
            continue
        term = max(0.0, float(spec.term(readings)))
        value = spec.weight * term * damping(spec.name, readings, now)
        if value <= 0.0:
            continue
        if best is None or value > best.pressure:
            best = Activity(name=spec.name, signature=SIGNATURES[spec.name],
                            pressure=value, why=spec.why)
    return best


# -------------------------------------------------------------- the readings


def content_for(store: Any) -> dict[str, Any] | None:
    """What to play, and NEVER a model call (4.4's own words, and the brief's).

    Two legs, in order, and the answer says which one gave it:

      1. **THE ROBOT'S TASTES, BY A JOIN AND NOT BY THE SUBJECT'S OWN WORD.**
         A `mind.taste` target is a subject with a charge and nothing on the
         row says whether that subject is an artist or a mood; handing a
         disposition to `roon_play_music` as an artist would search his
         library for a phrase. So a taste counts here only when its label
         matches an artist the scrobbler has actually seen playing -- the one
         join that makes a taste row certainly about music. Measured
         read-only on gx10-1, 2026-10-30: 45 targets, every one
         `class: situation`, none matching the four scrobbled artists, so
         this leg answers nothing TODAY and is a built leg rather than a
         promise.
      2. **THE LAST PLAYED**, off `state.mind.music` -- the row
         `briefing_music`'s scrobbler writes (`mind/music.py:scrobble`), which
         is the only thing on this box that names music the robot has heard.
         Album first, then artist, then the track: an album or an artist is an
         evening, one track is forty seconds.

    None means there is nothing to play, which `music_refusal` turns into a
    refusal rather than into silence.
    """
    from mind import music as music_engine

    row = music_engine.state_row(store)
    last = row.get("last") if isinstance(row.get("last"), Mapping) else {}
    artists = {str(e.get("artist") or "").strip().lower()
               for e in (row.get("recent") or ()) if isinstance(e, Mapping)}
    artists |= {str(last.get("artist") or "").strip().lower()}
    artists.discard("")
    taste = _taste_match(store, artists)
    if taste is not None:
        return {"type": "artist", "query": taste, "from": CONTENT_TASTE}
    for kind, key in (("album", "album"), ("artist", "artist"), ("track", "title")):
        value = str(last.get(key) or "").strip()
        if value:
            return {"type": kind, "query": value, "from": CONTENT_LAST_PLAYED}
    return None


def _taste_match(store: Any, artists: set[str]) -> str | None:
    """A positive gated taste whose label IS an artist the robot has heard."""
    from mind import taste as taste_engine

    state = read_state(store, taste_engine.STATE) or {}
    best: tuple[float, str] | None = None
    for key, row in (state.get("targets") or {}).items():
        if not isinstance(row, Mapping):
            continue
        label = str(row.get("label") or str(key).removeprefix(
            taste_engine.CONCEPT_PREFIX)).strip()
        if label.lower() not in artists:
            continue
        charge = taste_engine.gated(row)
        if charge > 0 and (best is None or charge > best[0]):
            best = (charge, label)
    return None if best is None else best[1]


def take_readings(
    store: Any,
    now: float,
    *,
    tz: str = DEFAULT_TZ,
    enabled: bool = True,
    music_enabled: bool = True,
    asleep: bool = False,
    rest_depth: float = 0.0,
    music_zone: str = MUSIC_ZONE,
    research_wired: bool = False,
) -> Readings:
    """Every source, read in one call. Never raises.

    The knobs, the rest state and the zone arrive from the caller because they
    are not in the store: the knobs are `MindConfig`'s (read from the running
    child's env), the rest state is the gate stack's one scalar, and the zone
    is the integrations env's. Everything else is a row.
    """
    from ..social.scene import in_conversation
    from . import inner_life, residents

    row = read_state(store, STATE) or {}
    last = {str(k): float(v) for k, v in (row.get("last") or {}).items()
            if isinstance(v, (int, float))}
    presence = residents.present_now(store, now)
    drives = read_state(store, residents.DRIVES_STATE) or {}
    levels = drives.get("levels") if isinstance(drives.get("levels"), Mapping) else {}
    try:
        open_now = bool(in_conversation(store))
    except Exception:  # noqa: BLE001 - a reading never costs the tick
        log.warning("activities: the conversation state could not be read",
                    exc_info=True)
        open_now = False
    inner = inner_life.take_readings(store, now)
    return Readings(
        enabled=enabled,
        music_enabled=music_enabled,
        conversation_open=open_now,
        asleep=asleep,
        rest_depth=float(rest_depth),
        present=presence.present,
        people=int(presence.people),
        unknowns=int(presence.unknowns),
        presence_why=presence.why,
        restless=float(levels.get("restless") or 0.0),
        local_hour=local_hour_float(now, tz),
        music_zone=str(music_zone or MUSIC_ZONE),
        content=content_for(store),
        research_quiet=inner_life.research_budget(inner),
        research_wired=bool(research_wired),
        last=last,
        current=(str(row.get("activity")) if row.get("activity") else None),
    )


def zone_from_env(env: Mapping[str, str] | None) -> str:
    """`MUSIC_ZONE` from the brain's integrations env, else his office.

    One spelling of the knob's name (`roon.MUSIC_ZONE_KEY`) and one default
    (`roon.ZONE_DEFAULT`), both imported: this module never types either.
    """
    value = (env or {}).get(MUSIC_ZONE_KEY)
    return str(value).strip() if value and str(value).strip() else MUSIC_ZONE


# ----------------------------------------------------------------- the tick


class Activities:
    """The tick: choose, push the signature, do the thing, write the rows.

    Every effect is behind a SEAM the caller supplies, and a seam that is None
    leaves that half inert rather than raising -- the shape `MindLoop.asleep`
    and `arrival_wake` already have, and for their reason: this module must
    not learn to reach the gate stack, the relay or the tool registry.
    """

    def __init__(
        self,
        mind: Any,
        *,
        #: `GazeRelay.set_policy` -- the ONE brain-side writer of the gaze
        #: slot, which writes the `social.gaze_policy` row through its own
        #: `on_change`. Never a second writer here.
        gaze_set: Any = None,
        #: `() -> Policy | None`: what is in force, read at the moment an
        #: activity starts so the policy it displaced can be put back when the
        #: activity ends.
        gaze_read: Any = None,
        #: `() -> bool`: 3.1's own rest path (`RestScalar.request_doze` and
        #: the intent's consume), wired by `app.py`.
        doze: Any = None,
        #: `async (name, args) -> Mapping`: one call into the brain's own tool
        #: registry, so the music goes through `roon_volume`,
        #: `roon_play_music` and `roon_transport` exactly as the robot's own
        #: turn would -- same zone resolution, same volume cap, same
        #: `tool_call` row.
        tool: Any = None,
    ) -> None:
        self.mind = mind
        self.store = mind.store
        self.gaze_set = gaze_set
        self.gaze_read = gaze_read
        self.doze = doze
        self.tool = tool
        self.counters: dict[str, int] = {}
        #: The policy this module displaced, held in memory only: a `Policy` is
        #: a dataclass and the row carries `describe()` of it, which is the
        #: ledger's vocabulary and not a constructor.
        self._displaced: Policy | None = None
        #: The reading pass in flight, or None. HELD so the event loop cannot
        #: collect a task nobody references (see `_read`).
        self._reading: Any = None

    # ------------------------------------------------------------- helpers

    def now(self) -> float:
        return float(self.mind.now())

    def _bump(self, name: str) -> None:
        self.counters[name] = self.counters.get(name, 0) + 1

    @property
    def config(self) -> Any:
        return self.mind.config

    def readings(self, now: float) -> Readings:
        cfg = self.config
        rest = getattr(self.mind, "rest_depth", None)
        depth = 0.0
        if rest is not None:
            try:
                depth = float(rest())
            except Exception:  # noqa: BLE001 - a bad read is not a dead tick
                log.warning("activities: the rest depth read raised", exc_info=True)
        return take_readings(
            self.store, now,
            tz=getattr(cfg, "tz", DEFAULT_TZ),
            enabled=bool(getattr(cfg, "activities", False)),
            music_enabled=bool(getattr(cfg, "activities_music", False)),
            asleep=self._asleep(),
            rest_depth=depth,
            music_zone=str(getattr(self.mind, "music_zone", None) or MUSIC_ZONE),
            research_wired=getattr(self.mind, "inner_life", None) is not None,
        )

    def _asleep(self) -> bool:
        """The rest gate's own predicate, through `MindLoop.asleep`.

        The loop's declared door (`loop.py`'s `asleep` parameter, which
        `app.py` binds to `self.gates.rest.asleep`), read through the loop so
        there is one spelling of "is the robot asleep" in this package.
        """
        door = getattr(self.mind, "asleep", None)
        if door is None:
            return False
        try:
            return bool(door())
        except Exception:  # noqa: BLE001 - a bad read is not a dead tick
            log.warning("activities: the asleep read raised", exc_info=True)
            return False

    def state(self) -> dict[str, Any]:
        return read_state(self.store, STATE) or {}

    # --------------------------------------------------------------- rows

    def _write(self, row: Mapping[str, Any]) -> None:
        write_state(self.store, STATE, dict(row), writer=WRITER)

    def _ledger(self, event: str, payload: Mapping[str, Any]) -> None:
        append_ledger(self.store, LEDGER_SOURCE, {"event": event, **payload},
                      writer=WRITER)

    # -------------------------------------------------------------- the head

    def _push(self, policy: Policy | None) -> bool:
        """Offer one policy to the relay. False when there is no relay."""
        if self.gaze_set is None or policy is None:
            return False
        try:
            return bool(self.gaze_set(policy))
        except Exception:  # noqa: BLE001 - the head never costs the tick
            log.warning("activities: set_policy raised", exc_info=True)
            return False

    def _in_force(self) -> Policy | None:
        if self.gaze_read is None:
            return None
        try:
            return self.gaze_read()
        except Exception:  # noqa: BLE001
            log.warning("activities: the policy read raised", exc_info=True)
            return None

    # ------------------------------------------------------------ the music

    async def _call(self, name: str, args: Mapping[str, Any]) -> dict[str, Any]:
        if self.tool is None:
            return {"ok": False, "reason": "no tool registry"}
        try:
            answer = await self.tool(name, dict(args))
        except Exception as exc:  # noqa: BLE001 - a refusal, never the tick
            log.warning("activities: %s raised", name, exc_info=True)
            return {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}
        return dict(answer) if isinstance(answer, Mapping) else {"ok": False,
                                                                 "reason": "no answer"}

    async def _start_music(self, r: Readings) -> dict[str, Any]:
        """Read the volume, SET it, then play. His order, not ours.

        The volume goes down BEFORE the first note, because a play at whatever
        the room was left at is the one mistake this rule exists to prevent.
        `volume_before` is what the restore on stop aims at; `roon_now_playing`
        carries it, and None means the core's zone has no volume control --
        recorded as absent, never as a zero.
        """
        zone = r.music_zone
        looked = await self._call("roon_now_playing", {"zone": zone})
        before = looked.get("volume") if looked.get("ok") else None
        before = int(before) if isinstance(before, (int, float)) else None
        set_ok = await self._call("roon_volume", {"zone": zone,
                                                  "percent": MUSIC_VOLUME})
        content = dict(r.content or {})
        played = await self._call("roon_play_music", {
            "zone": zone, "query": content.get("query", ""),
            "type": content.get("type", "artist")})
        self._bump("played" if played.get("ok") else "play_refused")
        return {"zone": zone, "volume": MUSIC_VOLUME,
                "volume_before": before,
                "volume_set": bool(set_ok.get("ok")),
                "content": content,
                "played": bool(played.get("ok")),
                "why": None if played.get("ok") else str(
                    played.get("reason") or played.get("error") or "")}

    async def _stop_music(self, music: Mapping[str, Any]) -> dict[str, Any]:
        """Stop, then put the volume back where it was. Both, in that order."""
        zone = str(music.get("zone") or MUSIC_ZONE)
        stopped = await self._call("roon_transport", {"zone": zone,
                                                      "action": "stop"})
        before = music.get("volume_before")
        restored = False
        why = "the zone carried no volume to restore"
        if isinstance(before, (int, float)):
            answer = await self._call("roon_volume", {"zone": zone,
                                                      "percent": int(before)})
            restored = bool(answer.get("ok"))
            why = None if restored else str(answer.get("reason")
                                            or answer.get("error") or "")
        self._bump("music_stopped" if stopped.get("ok") else "music_stop_refused")
        return {"zone": zone, "stopped": bool(stopped.get("ok")),
                "volume_restored": restored, "volume_before": before,
                "why": why}

    # ------------------------------------------------------- start and stop

    async def start(self, choice: Activity, r: Readings, now: float) -> dict[str, Any]:
        """Put an activity in force: the head, the doing, the rows, the discharge."""
        self._displaced = self._in_force()
        pushed = self._push(choice.signature)
        music: dict[str, Any] | None = None
        doing: dict[str, Any] = {}
        if choice.name == MUSIC:
            music = await self._start_music(r)
        elif choice.name == READ:
            doing = await self._read()
        elif choice.name == DOZE:
            doing = {"dozed": self._doze()}
        #: THE DISCHARGE IS HERE AND ONLY HERE: an activity began, so the want
        #: that bought it is smaller the instant it lands (4.4). A None tick
        #: never reaches this line.
        discharged = self._discharge(now)
        last = dict(r.last)
        last[choice.name] = now
        self._write({
            "activity": choice.name,
            "since": iso(now),
            "since_ts": now,
            "signature": describe(choice.signature),
            "signature_pushed": pushed,
            "music": music,
            "reason": REASON_CHOSEN,
            "pressure": round(choice.pressure, 4),
            "why": choice.why,
            "last": last,
            "at": iso(now),
            "updated_at": now,
        })
        self._ledger(EVENT_START, {
            "activity": choice.name, "reason": REASON_CHOSEN,
            "pressure": round(choice.pressure, 4), "why": choice.why,
            "signature": describe(choice.signature),
            "signature_pushed": pushed,
            "discharged": discharged,
            **({"music": music} if music is not None else {}),
            **({"doing": doing} if doing else {}),
        })
        self._bump(f"start:{choice.name}")
        log.info("activities: %s (pressure %.3f, %s)", choice.name,
                 choice.pressure, choice.why)
        return {"activity": choice.name, "reason": REASON_CHOSEN,
                "pressure": round(choice.pressure, 4), "music": music,
                "discharged": discharged, **doing}

    async def stop(self, row: Mapping[str, Any], reason: str,
                   now: float) -> dict[str, Any]:
        """End what is in force, and put the displaced policy back."""
        name = str(row.get("activity") or "")
        music = row.get("music") if isinstance(row.get("music"), Mapping) else None
        stopped_music = None
        if name == MUSIC and music is not None:
            stopped_music = await self._stop_music(music)
        reverted = self._push(self._displaced) if self._displaced is not None else False
        since = row.get("since_ts")
        held = (round(now - float(since), 1)
                if isinstance(since, (int, float)) else None)
        last = dict(row.get("last") or {})
        last[name] = now
        self._write({
            "activity": None,
            "since": iso(now),
            "since_ts": now,
            "signature": (describe(self._displaced) if self._displaced is not None
                          else None),
            "music": None,
            "reason": reason,
            "was": name,
            "last": {str(k): float(v) for k, v in last.items()
                     if isinstance(v, (int, float))},
            "at": iso(now),
            "updated_at": now,
        })
        self._ledger(EVENT_STOP, {
            "activity": name, "reason": reason, "held_s": held,
            "reverted": reverted,
            "signature": (describe(self._displaced) if self._displaced is not None
                          else None),
            **({"music": stopped_music} if stopped_music is not None else {}),
        })
        self._displaced = None
        self._bump(f"stop:{reason}")
        log.info("activities: %s stopped (%s)", name or "nothing", reason)
        return {"stopped": name, "reason": reason, "held_s": held,
                "reverted": reverted, "music": stopped_music}

    # ------------------------------------------------------------ the doing

    def _discharge(self, now: float) -> bool:
        """`mood.discharge_engagement`: the EXISTING writer, never a second one.

        It moves `last_engaged_at`, which is the anchor `drives.restless_level`
        ramps from. False means the mood has no state row to move, which is a
        fact about the box and is on the row either way.
        """
        try:
            from mind.mood import discharge_engagement

            return bool(discharge_engagement(self.store, now))
        except Exception:  # noqa: BLE001 - the discharge never costs a tick
            log.warning("activities: the need could not be discharged",
                        exc_info=True)
            return False

    def _doze(self) -> bool:
        if self.doze is None:
            return False
        try:
            return bool(self.doze())
        except Exception:  # noqa: BLE001
            log.warning("activities: the doze raised", exc_info=True)
            return False

    async def _read(self) -> dict[str, Any]:
        """Start the inner life's EXISTING research pass. **NOT AWAITED HERE.**

        `InnerLife.mull` is the entry the social gate already uses; it picks
        the trigger, spends the research budget when `research_budget` says
        nothing is waiting, and applies its own effects -- so the reading's
        residue becomes a curiosity (`route_effects.note_curiosity`) or an
        agenda item (`agenda.add`) through the writers that own them. This
        module adds no residue writer and never a word.

        **WHY IT IS A TASK AND NOT AN AWAIT, and this is the one place the
        shape of the whole tick is forced.** A research pass is a model call
        with `PASS_TIMEOUT_RESEARCH_S` (300 s) behind it. Awaiting it here
        would cost two things the brief states as requirements:

          * the scheduler cancels a handler at `wall_cap_s` and the pass's own
            row goes with it (`inner_life.register_jobs` says exactly this
            about its own cap), so the cap would have to exceed 300 s;
          * and this job is ONE-INSTANCE at a 10 s cadence, so a tick holding
            its slot for five minutes could not stop an activity "within one
            tick of a conversation opening" -- the one timing requirement 4.4
            has. The conversation branch would simply not run.

        So the pass runs beside the tick, exactly as the music plays beside
        it. The handle is KEPT (an unreferenced task can be garbage-collected
        mid-flight) and its exception is read by the callback rather than
        vanishing into the loop's handler.

        **IT IS NOT CANCELLED WHEN THE ACTIVITY STOPS.** Thinking is not
        audible: the pass is already held behind the speech valve
        (`SpeechHold`) and bounded by its own timeout, and cancelling it at a
        conversation would throw away the row that says what it read. Music,
        which IS audible, is stopped.
        """
        faculty = getattr(self.mind, "inner_life", None)
        if faculty is None:
            return {"read": False, "why": "the inner life is not wired"}
        try:
            self._reading = asyncio.ensure_future(faculty.mull(why="its own reading"))
        except Exception as exc:  # noqa: BLE001 - a pass never costs the tick
            log.warning("activities: the reading pass could not be started",
                        exc_info=True)
            return {"read": False, "why": f"{type(exc).__name__}: {exc}"}
        self._reading.add_done_callback(self._reading_done)
        return {"read": True, "awaited": False}

    def _reading_done(self, task: Any) -> None:
        """Read the pass's outcome so a failure is a line and not a silence."""
        if task.cancelled():
            log.info("activities: the reading pass was cancelled")
            return
        exc = task.exception()
        if exc is not None:
            log.warning("activities: the reading pass raised (%s: %s)",
                        type(exc).__name__, exc)

    # --------------------------------------------------------------- the job

    async def tick(self) -> dict[str, Any]:
        """One fire. Never raises out of the handler.

        The order is the rule's: a conversation first (it stops what is
        running within this one tick), then sleep, then whether what is in
        force is still allowed, and only then the picker.
        """
        now = self.now()
        r = self.readings(now)
        row = self.state()
        running = str(row.get("activity") or "") or None
        if not r.enabled:
            #: THE KNOB-OFF ARM WRITES NOTHING AT ALL -- not a state row and
            #: not a ledger row -- so a box with the knob off is byte-for-byte
            #: the pre-318 box and the way back is one env line.
            self._bump("off")
            return {"status": "off"}
        if running and r.conversation_open:
            return {"status": "stopped", **await self.stop(row, REASON_CONVERSATION, now)}
        if running and r.asleep:
            return {"status": "stopped", **await self.stop(row, REASON_REST, now)}
        if running and not AVAILABLE.get(running, lambda _r: False)(r):
            #: The rule that allowed it no longer does: the music window
            #: closed, the room emptied, a research budget went away.
            return {"status": "stopped", **await self.stop(row, REASON_EXPIRED, now)}
        choice = choose(r, now)
        if choice is None:
            self._bump("nothing")
            return {"status": "nothing", "why": music_refusal(r) if r.music_enabled
                    else None}
        if running == choice.name:
            self._bump("kept")
            return {"status": "kept", "activity": running}
        if running:
            #: **THE STOP'S REASON IS `chosen`, NOT `rule expired`, AND THE
            #: LIVE ROWS OF THE FIRST BOOT ARE WHY.** 05:50:35.084Z stopped
            #: `watch` with `rule expired` and 05:50:35.085Z started `doze`
            #: -- one tick, nothing expired: the picker simply preferred
            #: something else after the damper. `rule expired` means the
            #: activity's own availability stopped holding (the music window
            #: closed, the room emptied, the research budget went away), and
            #: a census counting those would have read every ordinary change
            #: of activity as his music rule ending. The reason a stop
            #: carries is the reason it HAPPENED.
            await self.stop(row, REASON_CHOSEN, now)
            row = self.state()
            r = dataclasses.replace(
                r, current=None,
                last={str(k): float(v) for k, v in (row.get("last") or {}).items()
                      if isinstance(v, (int, float))})
        return {"status": "started", **await self.start(choice, r, now)}

    # ------------------------------------------------------------- /health

    def health(self) -> dict[str, Any]:
        """`/health.mind.activities`. The knobs, the row, and why not music.

        The knobs are the CONFIG's, which `MindConfig.from_env` read from this
        process's own environment -- so what this prints is what the running
        child is doing, never a default from a brief.
        """
        row = self.state()
        music = row.get("music") if isinstance(row.get("music"), Mapping) else {}
        return {
            "enabled": bool(getattr(self.config, "activities", False)),
            "music_enabled": bool(getattr(self.config, "activities_music", False)),
            "activity": row.get("activity"),
            "since": row.get("since"),
            "signature": row.get("signature"),
            "reason": row.get("reason"),
            "music": {"zone": music.get("zone"), "volume": music.get("volume"),
                      "volume_before": music.get("volume_before")} if music else None,
            "counters": dict(self.counters),
        }


__all__ = [
    "ACTIVITIES",
    "AVAILABLE",
    "DAMP_FLOOR",
    "DAMP_RECOVER_S",
    "DOZE",
    "EVENT_START",
    "EVENT_STOP",
    "LEDGER_SOURCE",
    "MUSIC",
    "MUSIC_FROM_H",
    "MUSIC_TO_H",
    "MUSIC_VOLUME",
    "MUSIC_ZONE",
    "PRESSURES",
    "READ",
    "REASONS",
    "REASON_CHOSEN",
    "REASON_CONVERSATION",
    "REASON_EXPIRED",
    "REASON_REST",
    "SIGNATURES",
    "STATE",
    "WATCH",
    "WRITER",
    "Activities",
    "Activity",
    "Pressure",
    "Readings",
    "choose",
    "content_for",
    "damping",
    "music_refusal",
    "take_readings",
    "zone_from_env",
]
