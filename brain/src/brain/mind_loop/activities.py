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

**343: MUSIC HE STOPPED STAYS STOPPED, AND THE ROBOT NEVER SEES HIS HAND.**
Ryan, 2026-10-31, in his own session: "music keeps resuming after hte robot
started it, even when I manually stop it". The defect was a BLIND INSTRUMENT
of the kind this file's own comments keep naming: `Readings` carried nothing
about the zone, so once MUSIC was in force every tick answered `kept` whether
or not a note was playing, and the next `chosen` stop let the picker start it
again inside his evening. What the robot can observe is only that the zone
WENT QUIET -- never the press of his hand -- so `REASON_HIS_HAND` is an
INFERENCE FROM AN ABSENCE and is built like one:

  * THREE STATES WHERE THERE ARE THREE (`zone_quiet`): playing, not playing,
    and NOT READ. A transport state is a live read over the network and a
    missed read looks exactly like silence, so `""` is absent and never quiet
    -- a Roon hiccup must not read as his hand.
  * TWO CONSECUTIVE READINGS, past `MUSIC_SETTLE_S` after the ACTIVITY'S OWN
    START, because Roon reports the zone before the first note.
  * ONE STOP WRITES A HOLD AND THE ROBOT'S OWN FOUR DO NOT, and the hold is on
    the state ROW, so it survives a restart and lapses at the end of the
    evening it was scoped to (`window_end`) and never by a tick count.

**WHAT IT STILL CANNOT TELL APART, which is the honest edge of the fix.** A
zone that goes quiet because the album ended, because somebody else's phone
stopped it, or because a reachable endpoint dropped its output reads exactly
like his hand. Holding off is the conservative answer to all three: a finished
album is not a request for another. It CAN tell apart an unreadable zone (no
reading, no count) and its own stops (the activity ends, so there is nothing
running to observe).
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
    local_dt,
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

#: The five reasons a row carries, and the whole closed set. Four of them are
#: THE ROBOT'S OWN and the fifth is 343's: `REASON_HIS_HAND` is the only stop
#: that writes a hold, and the distinction is the whole of "his hand outranks
#: its rule" -- a stop the robot decided on cannot refuse the robot later.
REASON_CHOSEN = "chosen"
REASON_CONVERSATION = "conversation opened"
REASON_EXPIRED = "rule expired"
REASON_REST = "rest"
REASON_HIS_HAND = "stopped by hand"
REASONS: tuple[str, ...] = (REASON_CHOSEN, REASON_CONVERSATION,
                            REASON_EXPIRED, REASON_REST, REASON_HIS_HAND)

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

#: **343: THE WORDS THAT MEAN THE MUSIC IS ON, OR ON ITS WAY.** Roon's zone
#: `state` (`RoonAdapter.now_playing`, off the client's own subscription) is
#: one of `playing`, `loading`, `paused` or `stopped`. `loading` is IN here
#: because a zone fetching the first track of an album he did not touch is the
#: robot's own play arriving, not a hand on a transport.
PLAYING_STATES: frozenset[str] = frozenset({"playing", "loading"})
#: How long after the ACTIVITY'S OWN START a quiet zone means nothing. The core
#: reports the zone it had before the play lands -- `stopped`, for a second or
#: two -- so a reading inside this grace is about the moment before the robot's
#: own first note and is discarded rather than counted.
MUSIC_SETTLE_S = 20.0
#: How many CONSECUTIVE quiet readings past the settle are his hand. Two, so
#: one lagging subscription read cannot stop the music by itself; the tick is
#: 10 s (`mind_loop/loop.py`'s `TICK_S`), so this is 20 s of quiet observed
#: twice and not a 20 s timer.
HAND_TICKS = 2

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

    **EVERY FIELD HAS A WRITER, AND ALL BUT ONE OF THEM IS `take_readings`.**
    A field a reading never fills is a guard that can never fire, which is the
    shape of every blind instrument in this repository's record -- and 343's
    defect was exactly that shape with the field missing altogether.

    The one exception is `zone_state`, whose writer is `Activities.readings`:
    the zone's transport state is an AWAITED call over the network and
    `take_readings` is synchronous, so a `take_readings` parameter for it would
    be a door with nobody on the other side. It is filled in exactly one place
    and `tests/rules/test_343_music_he_stopped_stays_stopped.py` drives the
    tick to assert that the place fills it.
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
    #: **343: THE ZONE'S OWN TRANSPORT STATE, AND `""` IS ABSENT.** The `state`
    #: word off `roon_now_playing`, lowercased and stripped; `""` whenever it
    #: COULD NOT BE READ -- a refused tool call, an unreachable core, a zone
    #: the core's listing does not carry. The empty string is therefore "no
    #: reading" and never "silence", and `zone_quiet` is the one reader that
    #: keeps the two apart. Written by `Activities.readings`; see the class
    #: docstring for why it is the one field `take_readings` does not fill.
    zone_state: str = ""
    #: When the MUSIC ACTIVITY ITSELF started, off `state.mind.activity`'s own
    #: `since_ts`, and 0.0 whenever music is not what is in force. It is the
    #: SUBJECT of `MUSIC_SETTLE_S` -- the grace is measured from the robot's
    #: own start instant and from no other clock, which is why it is a reading
    #: off the row the start wrote and not a literal anywhere.
    music_started_at: float = 0.0
    #: The hold his hand set, **LIVE ONLY**: `take_readings` compares the row's
    #: `music_held_until` against `now` and answers 0.0 for a hold that has
    #: lapsed, so the refusal clause is a test of PRESENCE and never a second
    #: comparison against a clock it does not carry.
    music_held_until: float = 0.0
    #: When he stopped it, for the clause's own sentence. 0.0 with no hold.
    music_hand_at: float = 0.0
    #: The robot's own zone, carried because `local_hour` above is derived from
    #: it and the hold's sentence names two wall-clock times that have to be in
    #: the same zone as his rule.
    tz: str = DEFAULT_TZ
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


def zone_quiet(word: str) -> bool | None:
    """Is the zone not playing? **True, False, or None for NO READING.**

    343, and the trap it is built against: a zone's transport state is a live
    read over a network, a missed read arrives as an empty word, and silence
    is what this module treats as his hand. Two states where there are three
    would hold his music off for the rest of an evening on one Roon hiccup, so
    the third is a value here and not a comment.

      * False -- read, and `PLAYING_STATES` has it: the music is on or coming.
      * True  -- read, and some other word: `paused`, `stopped`, anything the
                 core says next. Not playing, whoever stopped it.
      * None  -- NOT READ. Not evidence either way, and `_hand_ticks` neither
                 counts it nor lets it clear what is already counted.
    """
    said = str(word or "").strip().lower()
    if not said:
        return None
    return said not in PLAYING_STATES


def window_end(now: float, tz: str = DEFAULT_TZ) -> float:
    """The instant TODAY'S music window closes, in the robot's own zone.

    **THE HOLD'S END IS HIS RULE'S END, DERIVED FROM `MUSIC_TO_H` AND NEVER
    TYPED.** Move the rule and the hold moves with it. It is the same day as
    `now` in the ROBOT'S zone (`America/Vancouver`, never the box's UTC), so a
    hold can never reach into tomorrow's window: taken at 23:59 it is an
    instant already past, which `hold_now` reads as lapsed -- there is no state
    in which a hold outlives the evening it was scoped to.
    """
    whole = int(MUSIC_TO_H)
    minutes = int(round((MUSIC_TO_H - whole) * 60))
    return local_dt(now, tz).replace(hour=whole, minute=minutes, second=0,
                                     microsecond=0).timestamp()


def hold_now(row: Mapping[str, Any], now: float) -> tuple[float, float]:
    """`(when he stopped it, when the hold ends)` from the row, LIVE ONLY.

    `(0.0, 0.0)` for a row with no hold, a hold that has lapsed, or a clock
    that could not be read (`now <= 0`, which only `health` can hand in). The
    comparison lives HERE so there is one place that decides a hold is still in
    force, read by the refusal clause, by the carry-forward and by `/health`.
    """
    until = row.get("music_held_until")
    if not isinstance(until, (int, float)) or float(now) <= 0.0:
        return (0.0, 0.0)
    if float(now) >= float(until):
        return (0.0, 0.0)
    hand = row.get("music_hand_at")
    return (float(hand) if isinstance(hand, (int, float)) else 0.0, float(until))


def hold_fields(hand_at: float, held_until: float) -> dict[str, float]:
    """The two keys a state row carries a hold in, or NOTHING when it lapsed.

    One spelling, used by the hand stop that SETS a hold and by every start and
    stop that CARRIES ONE FORWARD. `_write` replaces the row whole, so a hold
    that was not copied onto the next `watch` row would be gone ten seconds
    later and his hand would have lasted one tick.
    """
    if not held_until:
        return {}
    return {"music_hand_at": float(hand_at), "music_held_until": float(held_until)}


def hand_clause(hand_at: float, held_until: float, tz: str = DEFAULT_TZ) -> str:
    """The sentence the refusal and `/health` both say, in ONE place."""
    return (f"he stopped it at {_clock(hand_at, tz)}; "
            f"held until {_clock(held_until, tz)}")


def _clock(ts: float, tz: str) -> str:
    """One local wall-clock time, or a plain absence."""
    if not ts:
        return "an unrecorded time"
    return local_dt(float(ts), tz).strftime("%H:%M")


def music_refusal(r: Readings) -> str | None:
    """Which clause of his rule refuses music now, or None when it may play.

    **THE REASON IS RETURNED, NOT A BOOL.** SEVEN clauses can close this door
    and `/health` and the row both have to say which one did; a predicate that
    answered False would make "the zone is wrong" and "it is 3 p.m."
    indistinguishable on the one surface anybody will read.

    **SEVEN, AND THE COUNT IS A FACT ABOUT THE CODE AND NOT ABOUT THIS
    SENTENCE.** This docstring said FIVE while the body already had six: the
    content clause arrived and the sentence did not move, and brief 343
    inherited the miscount and asked for "the sixth". His hand IS the sixth
    clause in the ORDER below -- it is tested before "nothing to play" -- and
    seven is the count. `test_343`'s own arm drives every clause to a distinct
    refusal and asserts the number this line states, so the eighth cannot
    arrive quietly either.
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
    #: **343: HIS HAND, AND IT IS THE SIXTH CLAUSE.** A hold is written by one
    #: stop only (`REASON_HIS_HAND`) and `take_readings` has already compared
    #: it against `now`, so a present `music_held_until` IS a hold still in
    #: force. It is tested before the content clause because "he stopped it at
    #: 21:04" is the reason he is owed, while "nothing to play" is a fact about
    #: the library -- and the picker that overrode him would have passed both.
    if r.music_held_until:
        return hand_clause(r.music_hand_at, r.music_held_until, r.tz)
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
    current = str(row.get("activity")) if row.get("activity") else None
    #: 343: THE SETTLE'S SUBJECT IS THE ACTIVITY'S OWN START INSTANT, read off
    #: the row the start wrote, and 0.0 when music is not what is running --
    #: `since_ts` belongs to whatever is in force, so reading it for any other
    #: activity would time the grace from the wrong event.
    since = row.get("since_ts")
    started = (float(since) if current == MUSIC and isinstance(since, (int, float))
               else 0.0)
    hand_at, held_until = hold_now(row, now)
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
        current=current,
        music_started_at=started,
        music_held_until=held_until,
        music_hand_at=hand_at,
        tz=str(tz or DEFAULT_TZ),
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
        #: 343: HOW MANY CONSECUTIVE TICKS HIS ZONE HAS READ QUIET. In memory
        #: on purpose, and the HOLD is not: a counter on the row would have to
        #: be written every tick (a state row every ten seconds for a robot
        #: listening to an album), and a count carried across a restart would
        #: be two readings about a zone nobody was watching. Losing it costs
        #: two more ticks of quiet after a restart and can never hold his music
        #: off wrongly; the thing that MUST outlive the process is the hold,
        #: and that is on `state.mind.activity`.
        self._quiet = 0
        #: 343: THIS TICK'S ONE `roon_now_playing`, as `(zone, answer)`, taken
        #: by `readings` and spent by `_start_music`. Cleared at the top of
        #: every tick, so it is a memo inside one tick and never a cache
        #: across them -- a stale transport state is the whole fault this
        #: brief is about. One look per tick is also what keeps the start
        #: tick's recorded order "look, set, play" and not "look, look, set".
        self._look: tuple[str, dict[str, Any]] | None = None

    # ------------------------------------------------------------- helpers

    def now(self) -> float:
        return float(self.mind.now())

    def _bump(self, name: str) -> None:
        self.counters[name] = self.counters.get(name, 0) + 1

    @property
    def config(self) -> Any:
        return self.mind.config

    async def readings(self, now: float) -> Readings:
        """Every source for this tick, the zone's transport state included.

        **ASYNC BECAUSE ONE OF THE READINGS IS A CALL OVER THE NETWORK** (343).
        Everything `take_readings` answers is a row, a knob or a clock; the
        zone's transport state is a `roon_now_playing` through the brain's own
        tool registry, which is the only honest way to learn that the music he
        was given has stopped. It is taken HERE rather than in `tick` so there
        is one place a reading comes from, and only when MUSIC is the question.
        """
        cfg = self.config
        rest = getattr(self.mind, "rest_depth", None)
        depth = 0.0
        if rest is not None:
            try:
                depth = float(rest())
            except Exception:  # noqa: BLE001 - a bad read is not a dead tick
                log.warning("activities: the rest depth read raised", exc_info=True)
        r = take_readings(
            self.store, now,
            tz=getattr(cfg, "tz", DEFAULT_TZ),
            enabled=bool(getattr(cfg, "activities", False)),
            music_enabled=bool(getattr(cfg, "activities_music", False)),
            asleep=self._asleep(),
            rest_depth=depth,
            music_zone=str(getattr(self.mind, "music_zone", None) or MUSIC_ZONE),
            research_wired=getattr(self.mind, "inner_life", None) is not None,
        )
        return await self._with_zone_state(r, now)

    async def _with_zone_state(self, r: Readings, now: float) -> Readings:
        """`r` with the zone's state read -- and ONLY when music is the question.

        The brief's two cases, and they are one reading each way: MUSIC IN
        FORCE, because a running activity is the only thing his hand can stop;
        and MUSIC ABOUT TO BE CHOSEN, because `_start_music` needs that same
        `roon_now_playing` for the level it will restore, and the robot asking
        the house the same question twice in one tick is a second answer that
        can disagree with the first.

        `choose` is pure and does not read `zone_state`, so asking it here
        cannot be circular: the state is read for the stop, never for the pick.

        **AND IT IS NOT READ ON A TICK THAT CANNOT USE IT**, which is a latency
        rule and not an economy. A conversation opening and the rest scalar
        sinking both stop what is running BEFORE the hand check is reached, and
        4.4's one timing requirement is that a conversation stops an activity
        within ONE tick -- a Roon round trip (capped at `NOW_TIMEOUT_S`, 30 s)
        in front of that branch would be a reading nobody reads, delaying the
        one stop the robot owes him. The same for a music activity his rule no
        longer allows: that tick stops with `rule expired` whatever the zone
        says.
        """
        if r.conversation_open or r.asleep:
            return r
        if r.current == MUSIC and AVAILABLE[MUSIC](r):
            return dataclasses.replace(
                r, zone_state=await self._zone_state(r.music_zone))
        choice = choose(r, now)
        if choice is None or choice.name != MUSIC:
            return r
        return dataclasses.replace(r, zone_state=await self._zone_state(r.music_zone))

    async def _zone_state(self, zone: str) -> str:
        """One zone's `state` word, and `""` WHEN IT COULD NOT BE READ.

        Every absence is the empty string and never a word: a refused tool
        call, an unreachable core, and a zone the core's listing does not carry
        (`roon_now_playing` answers `playing: None` for that one). A reader that
        turned any of those into `stopped` would read a network fault as his
        hand -- which is the fault family this box spent tonight on.
        """
        looked = await self._call("roon_now_playing", {"zone": zone})
        self._look = (zone, looked)
        if not looked.get("ok") or not isinstance(looked.get("playing"), Mapping):
            self._bump("zone_unread")
            return ""
        playing = looked["playing"]
        return str(playing.get("state") or "").strip().lower()

    def _spend_look(self, zone: str) -> dict[str, Any] | None:
        """This tick's `roon_now_playing` for `zone`, ONCE, or None for none.

        Consumed rather than read, and matched on the zone: a memo that could
        be spent twice, or spent on another zone, is a cache, and this is not
        allowed to be one.
        """
        held, self._look = self._look, None
        if held is None or held[0] != zone:
            return None
        return held[1]

    def _tz(self) -> str:
        return str(getattr(self.config, "tz", DEFAULT_TZ) or DEFAULT_TZ)

    def _hand_ticks(self, r: Readings, now: float) -> int:
        """How many CONSECUTIVE ticks his zone has read quiet past the settle.

        **THE THREE STATES, EACH WITH ITS OWN ANSWER**, and the middle one is
        the reason this is a method and not an `if`:

          * PLAYING (or loading): the count is cleared. One note resets his
            hand, which is what makes the two readings mean "still quiet".
          * NOT READ: the count is neither raised NOR cleared. A missed read is
            not evidence about the zone in either direction -- counting it
            would stop his music on a Roon hiccup, and clearing on it would let
            a flaky core keep the robot playing over his hand for ever. So the
            case stands still, and the two readings it takes may be twenty
            seconds apart with a blind tick between them.
          * QUIET, past `MUSIC_SETTLE_S` after the ACTIVITY'S OWN start: one
            more. Inside the settle it is thrown away and the count is held at
            zero, because the core reports the zone it had before the robot's
            first note.
        """
        quiet = zone_quiet(r.zone_state)
        if quiet is None:
            self._bump("zone_unreadable")
            return self._quiet
        if not quiet:
            self._quiet = 0
            return 0
        if not r.music_started_at or now - r.music_started_at <= MUSIC_SETTLE_S:
            self._quiet = 0
            return 0
        self._quiet += 1
        self._bump("zone_quiet")
        return self._quiet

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
        #: 343: THE LOOK THIS TICK ALREADY TOOK, spent here. `readings` reads
        #: the zone whenever music is about to be chosen and that call carries
        #: the level too, so the robot asks the house once; the fallback is for
        #: any caller that reaches `start` without one.
        looked = self._spend_look(zone)
        if looked is None:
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

    async def _stop_music(self, music: Mapping[str, Any], *,
                          transport: bool = True) -> dict[str, Any]:
        """Stop, then put the volume back where it was. Both, in that order.

        **`transport=False` IS HIS HAND, AND IT SENDS NOTHING** (343). He has
        already stopped the zone; a `roon_transport` stop on top of it would be
        the robot's hand on a transport he is holding -- and if he has started
        something else of his own in the seconds since, that stop would take it
        away from him, which is the complaint this brief exists to answer. The
        LEVEL is still restored, because the 8 the robot set is the robot's to
        put back, and the row says `transport_sent: false` rather than reporting
        a stop that was never sent.
        """
        zone = str(music.get("zone") or MUSIC_ZONE)
        stopped: Mapping[str, Any] = {}
        if transport:
            stopped = await self._call("roon_transport", {"zone": zone,
                                                          "action": "stop"})
            self._bump("music_stopped" if stopped.get("ok")
                       else "music_stop_refused")
        else:
            self._bump("music_left_stopped")
        before = music.get("volume_before")
        restored = False
        why = "the zone carried no volume to restore"
        if isinstance(before, (int, float)):
            answer = await self._call("roon_volume", {"zone": zone,
                                                      "percent": int(before)})
            restored = bool(answer.get("ok"))
            why = None if restored else str(answer.get("reason")
                                            or answer.get("error") or "")
        return {"zone": zone, "stopped": bool(stopped.get("ok")),
                "transport_sent": bool(transport),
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
            #: 343: A LIVE HOLD SURVIVES EVERY OTHER WRITE. `_write` replaces
            #: the row whole, so the hold his hand set has to be copied onto
            #: the `watch` row the picker starts ten seconds later -- without
            #: this line the refusal would last exactly one tick, which is the
            #: defect wearing a hold.
            **hold_fields(r.music_hand_at, r.music_held_until),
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

    async def stop(self, row: Mapping[str, Any], reason: str, now: float, *,
                   zone_state: str = "") -> dict[str, Any]:
        """End what is in force, and put the displaced policy back.

        `zone_state` is 343's and is carried for the ROW, not for the decision:
        a `stopped by hand` stop has to record WHAT IT READ, or the one stop
        that refuses music for the rest of the evening would be unaccountable
        afterwards.
        """
        name = str(row.get("activity") or "")
        by_hand = reason == REASON_HIS_HAND
        music = row.get("music") if isinstance(row.get("music"), Mapping) else None
        stopped_music = None
        if name == MUSIC and music is not None:
            stopped_music = await self._stop_music(music, transport=not by_hand)
        reverted = self._push(self._displaced) if self._displaced is not None else False
        since = row.get("since_ts")
        held = (round(now - float(since), 1)
                if isinstance(since, (int, float)) else None)
        last = dict(row.get("last") or {})
        last[name] = now
        #: 343: ONE STOP SETS A HOLD AND THE ROBOT'S OWN FOUR CARRY FORWARD
        #: WHATEVER IS ALREADY THERE. `window_end` is the end of TODAY'S window
        #: in his own zone, so the hold lapses by its own time -- never by a
        #: tick count, and never into tomorrow evening.
        hold = (hold_fields(now, window_end(now, self._tz())) if by_hand
                else hold_fields(*hold_now(row, now)))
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
            **hold,
            "at": iso(now),
            "updated_at": now,
        })
        self._ledger(EVENT_STOP, {
            "activity": name, "reason": reason, "held_s": held,
            "reverted": reverted,
            "signature": (describe(self._displaced) if self._displaced is not None
                          else None),
            **({"music": stopped_music} if stopped_music is not None else {}),
            #: THE READING AND THE THREE INSTANTS, on the one row that will be
            #: asked "why did it stop playing and why would it not start again".
            **({"zone_state": zone_state,
                "quiet_ticks": self._quiet,
                "started_at": (iso(float(since))
                               if isinstance(since, (int, float)) else None),
                "hand_at": iso(now),
                "held_until": iso(hold["music_held_until"])} if by_hand else {}),
        })
        self._displaced = None
        #: The count is about the activity that just ended, so it ends with it.
        self._quiet = 0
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
        self._look = None
        r = await self.readings(now)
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
        #: **343: HIS HAND, AFTER THE ROBOT'S OWN THREE REASONS AND BEFORE THE
        #: PICKER.** After, because a stop the robot can explain for itself is
        #: the reason it happened -- a conversation opening, the scalar sinking,
        #: his window closing at 22:00 -- and only an otherwise ALLOWED music
        #: activity that has gone quiet is an inference about his hand. Before
        #: the picker, because the picker is exactly what would start it again.
        if running == MUSIC:
            if self._hand_ticks(r, now) >= HAND_TICKS:
                return {"status": "stopped",
                        **await self.stop(row, REASON_HIS_HAND, now,
                                          zone_state=r.zone_state)}
        else:
            self._quiet = 0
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
        try:
            now = self.now()
        except Exception:  # noqa: BLE001 - /health never costs an exception
            log.warning("activities: the clock read raised in health",
                        exc_info=True)
            now = 0.0
        hand_at, until = hold_now(row, now)
        return {
            "enabled": bool(getattr(self.config, "activities", False)),
            "music_enabled": bool(getattr(self.config, "activities_music", False)),
            "activity": row.get("activity"),
            "since": row.get("since"),
            "signature": row.get("signature"),
            "reason": row.get("reason"),
            "music": {"zone": music.get("zone"), "volume": music.get("volume"),
                      "volume_before": music.get("volume_before")} if music else None,
            #: **343: WHY MUSIC WILL NOT START, IN HIS OWN TERMS.** The same
            #: sentence `music_refusal`'s sixth clause returns, off the same
            #: row and through the same `hold_now`, so the surface he or a
            #: session reads cannot disagree with the picker. None means no
            #: hold is in force -- a lapsed one reads as None here too.
            "music_hold": (hand_clause(hand_at, until, self._tz())
                           if until else None),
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
    "HAND_TICKS",
    "LEDGER_SOURCE",
    "MUSIC",
    "MUSIC_FROM_H",
    "MUSIC_SETTLE_S",
    "MUSIC_TO_H",
    "MUSIC_VOLUME",
    "MUSIC_ZONE",
    "PLAYING_STATES",
    "PRESSURES",
    "READ",
    "REASONS",
    "REASON_CHOSEN",
    "REASON_CONVERSATION",
    "REASON_EXPIRED",
    "REASON_HIS_HAND",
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
    "hand_clause",
    "hold_fields",
    "hold_now",
    "music_refusal",
    "take_readings",
    "window_end",
    "zone_from_env",
    "zone_quiet",
]
