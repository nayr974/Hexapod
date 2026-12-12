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

**344: MUSIC IS REACHED FOR, NOT EXECUTED.** Ryan, 2026-10-31 (RYAN-DECISIONS
132, verbatim): "yes, I want it to be something it reaches for not a rule. I
want it to deliverate on what might relieve it's own restlesness and choose
music, and then pick the music to play". Four changes, and his rule is not one
of them -- the zone, the window, no conversation and 343's hold stay exactly
where they were, as the BOUNDS within which the robot may reach, never as the
push (the presence clause that stood beside them is gone: brief 958,
decision 406, "The robot may play music in an empty room."):

  * THE ACTIVITY IN FORCE IS NEVER DAMPED AGAINST ITSELF (`damping`). `start`
    writes `last[name] = now`, so before 344 the activity that had just begun
    lost the next tick to an undamped rival (music 0.508 against watching 1.0),
    was stopped with a real transport stop, and won back the tick after: the
    flap in the first thirty seconds of every evening that he heard as "keeps
    resuming". An activity is damped only once it has stopped.
  * MUSIC'S TERM IS THE STIMULATION NEED, floor zero (`PRESSURES`), weight as
    reading's -- music is a candidate only when the robot is restless.
  * THE PICKER NEVER STARTS MUSIC BY ITSELF. When `choose` would reach for it,
    the tick asks `mind_relief` (`reflective.ReflectiveJobs.run_relief`, Tier
    B, 600 s refractory, `BRAIN_MIND_RELIEF`) to deliberate on what might
    relieve the restlessness; the answer is music, naming what to play, or
    another activity, or nothing. No answer, a timeout or a refusal starts no
    music and the tick falls through to the best activity that is not music.
  * AND THE PICKER NEVER STOPS MUSIC THE ROBOT DELIBERATED ITS WAY TO. A start
    discharges the very need music's term rides (`_discharge`), so with the
    restless term alone the next drives tick would read the need at zero and
    the picker would stop the music for watching -- the same churn in a new
    costume. Music ends by its bounds (a conversation, rest, his window or the
    room), or by the zone going quiet (his hand, or the album ending); never
    because the robot's restlessness was relieved by the music it is playing.

**354: RESTLESSNESS HAS MORE THAN ONE RELIEF.** Ryan, 2026-10-31 (decision
135, verbatim): "Music should be one option to resolve its restlessness - what
other options are it prompted with? In my mind, it could research a random
topic, go further in depth on a curiosity, reflect on memories, play music,
start a conversation, or perform any other random enrichment activity like
writing a poem or doing something else." Until 354 the deliberation was asked
only when `choose` picked MUSIC, whose availability's first clause is the
music knob -- so with music off the robot never deliberated at all (gx10-2's
18:30Z read: `relief {asked: 0}` over 36 min, by construction). Now:

  * THE ASK IS ABOUT RESTLESSNESS, NOT MUSIC (`restless_reach`): the same
    arithmetic, with the restless term's availability being "awake and able
    to deliberate" instead of his rule, so with music available the reach is
    exactly 344's and with music closed the robot still thinks about it.
  * THE CHOICES ARE HIS SET (`mind.relief.CHOICES`), each with a DOER that
    already existed, named on the row (`RELIEF_DOERS`): research and curiosity
    are the reading activity with the robot's own subject (`InnerLife.mull`,
    `topic=`), remember is replay or reverie on demand inside its own
    refractory (`ReflectiveJobs.faculty_due`), converse is ONE agenda item of
    origin `relief` and make is ONE `mind.made` row plus the same bid --
    neither speaks, neither writes a `turns` row (decision 83).
  * FOUR STATES, EACH ITS OWN WORD ON THE ROW AND THE COUNTERS: not asked
    (`relief_declined`, no row), asked and no usable answer (`refused`),
    asked and chose X (`relief_choices.by_choice[X].chose`), and chose X
    whose doer DECLINED (`...declined`, the row's `declined` reason) -- which
    falls through to the arithmetic exactly as a refusal does.
"""

from __future__ import annotations

import asyncio
import dataclasses
import logging
import time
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

from mind import relief as relief_engine

from ..body.gaze_policy import (
    CHECKIN_DWELL_S,
    CHECKIN_S,
    EXPLORE_PERIOD_S,
    FOLLOW_ANY,
    Explore,
    Follow,
    Policy,
    describe,
)
from ..integrations.roon import (
    LEVEL_FOUND_STATE,
    MUSIC_ZONE_KEY,
    REASON_PLAY_UNCONFIRMED,
    ZONE_DEFAULT,
)
from ..social import rows as social_rows


def _on_a_loop() -> bool:
    """BRIEF 908: is this thread running an event loop?"""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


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
#: 344: one row per deliberation that was ASKED, whatever it came to.
#: BRIEF 919 (2): what starting each activity yields, for its share
#: (`mood.RELIEF_SHARES[mood.ACT_ACTIVITY]`): music sounding, a reading begun
#: (its pass carries its own yield), a doze.
START_YIELD: Mapping[str, str] = {MUSIC: "played", READ: "started", DOZE: "dozed"}
EVENT_RELIEF = "mind.relief"
#: **351: A MUSIC START WHOSE PLAY WAS REFUSED IS ITS OWN EVENT, NEVER A
#: START.** A census counting `activity.start` rows would otherwise count a
#: play the library or the core refused as music the robot began -- the
#: third state (asked, chose, could not) read as the first.
EVENT_PLAY_REFUSED = "activity.play_refused"
#: 344: how old an answer may be and still be acted on. Three ticks: one to
#: ask, the budget to think (`relief.TIMEOUT_S`, 20 s), one to act -- an
#: answer older than that is about a room the picker no longer sees.
RELIEF_STALE_S = 60.0
#: 354: the ONE row a `make` writes, under this module's source.
EVENT_MADE = relief_engine.EVENT_MADE
#: BRIEF 370: make, research, go deeper and reflect: a goal minted with its
#: plan, or one step of the open one (decision 143).
ENRICH_DOER = ("goals.create_enrichment, or one step of the open goal "
               "(ReflectiveJobs.run_goal_step)")
#: **354: THE DOER BEHIND EACH CHOICE, named on every `mind.relief` row.**
#: Every one existed before 354 except `make`'s row, which is one small new
#: writer (`mind.relief.made_row`) beside the existing agenda writer.
RELIEF_DOERS: Mapping[str, str] = {
    relief_engine.MUSIC: "roon_play_music (344's start)",
    relief_engine.READ: "InnerLife.mull (the reading activity)",
    relief_engine.WATCH: "the watching signature",
    relief_engine.DOZE: "RestScalar.request_doze",
    relief_engine.NOTHING: "none (the arithmetic decides)",
    #: BRIEF 370: the four that are goals share one doer.
    **{c: ENRICH_DOER for c in relief_engine.GOAL_CHOICES},
    relief_engine.CONVERSE: "agenda.add, origin relief (a bid; no speech)",
    #: BRIEF 928 (a): the reading activity, exploring from its own ground.
    relief_engine.EXPLORE: "InnerLife.mull, exploring (mind.explore.pick / take)",
}
#: 354: the faculties `remember` may run, in the order it tries them.
REMEMBER_FACULTIES: tuple[str, ...] = ("replay", "reverie")

#: The six reasons a row carries, and the whole closed set. Four of them are
#: THE ROBOT'S OWN, the fifth is 343's: `REASON_HIS_HAND` is the only stop
#: that writes a hold, and the distinction is the whole of "his hand outranks
#: its rule" -- a stop the robot decided on cannot refuse the robot later.
#: The sixth is 351's and is not a stop at all: `REASON_PLAY_REFUSED` is the
#: state row of a music start whose play the library or the core refused,
#: with NOTHING in force and no hold.
REASON_CHOSEN = "chosen"
REASON_CONVERSATION = "conversation opened"
REASON_EXPIRED = "rule expired"
REASON_REST = "rest"
REASON_HIS_HAND = "stopped by hand"
REASON_PLAY_REFUSED = "play refused"
REASONS: tuple[str, ...] = (REASON_CHOSEN, REASON_CONVERSATION,
                            REASON_EXPIRED, REASON_REST, REASON_HIS_HAND,
                            REASON_PLAY_REFUSED)

#: **THE MUSIC RULE, HIS WORDS** (RYAN-DECISIONS 26 answer 4). The zone is the
#: OFFICE BY NAME and the name comes from the brain's integrations env
#: (`MUSIC_ZONE`, default `Office`) -- `ZONE_DEFAULT` is imported so the zone
#: this module tests against and the zone `roon.py` resolves against are one
#: constant, never two spellings.
MUSIC_ZONE = ZONE_DEFAULT
#: BRIEF 929 (Ryan's amendment via planning): its own play starts at 8, and a
#: zone already at or below 8 is left alone. The CEILING on every call of its
#: own is the Roon tool's (`roon.OWN_VOLUME_CAP`, 10), held at that boundary.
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
    #: by the writer's reader and never re-derived here -- OR (brief 378) the
    #: addressing gate's conversation flag, so the pauses between his turns
    #: read as the conversation they are.
    conversation_open: bool = False
    #: The rest scalar, through the loop's own `asleep` door, and its depth.
    asleep: bool = False
    rest_depth: float = 0.0
    #: `residents.present_now` -- the roster's OWN freshness word. `present`
    #: fails OPEN on an unreadable row (its own documented bargain): a
    #: fail-open True with zero people is "cannot tell", not "somebody is
    #: there". BRIEF 958 (decision 406): no music clause reads it any more;
    #: the row and `/health` still carry who is there.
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
    #: **344: CAN THE ROBOT DELIBERATE ABOUT MUSIC AT ALL?** True when the
    #: loop carries the reflective faculties with a gateway and
    #: `BRAIN_MIND_RELIEF` on. Music's availability requires it: the picker
    #: never starts music by itself, so a robot that cannot deliberate cannot
    #: reach for music. Written by `Activities.readings` (through
    #: `take_readings`' parameter); the default here is the pure picker's, for
    #: the arms that drive `choose` with no loop at all.
    relief_wired: bool = True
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
#: Reading rides the stimulation need and dozing rides the rest depth. **AND
#: SO DOES MUSIC, SINCE 344** (RYAN-DECISIONS 132): it was `lambda r: 1.0` at
#: 2.0, a constant want that only its rule kept rare, and in his window with
#: him present it won by default -- nine starts in seventy-five minutes on
#: 2026-10-31 with no want behind one of them. Now it is the stimulation need
#: with a floor of zero and reading's weight: at restlessness 0 music has no
#: pressure at all, every clause of his rule notwithstanding. Choosing it is
#: still not starting it -- see `Activities._relief`.
PRESSURES: tuple[Pressure, ...] = (
    Pressure(WATCH, 1.0, lambda r: 1.0, "the room is there"),
    Pressure(READ, 2.0, lambda r: r.restless, "restless, and nothing is waiting"),
    Pressure(DOZE, 1.5, lambda r: r.rest_depth, "sinking"),
    Pressure(MUSIC, 2.0, lambda r: max(0.0, r.restless),
             "restless, and music might relieve it"),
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

    **THE REASON IS RETURNED, NOT A BOOL.** SIX clauses can close this door
    and `/health` and the row both have to say which one did; a predicate that
    answered False would make "the zone is wrong" and "it is 3 p.m."
    indistinguishable on the one surface anybody will read.

    **SIX, AND THE COUNT IS A FACT ABOUT THE CODE AND NOT ABOUT THIS
    SENTENCE.** This docstring said FIVE while the body already had six: the
    content clause arrived and the sentence did not move, and brief 343
    inherited the miscount and asked for "the sixth". The count was seven
    until brief 958 removed the presence clause (decision 406: "The robot may
    play music in an empty room."); his hand is now the fifth clause in the
    ORDER below -- still tested before "nothing to play" -- and six is the
    count. `test_343`'s own arm drives every clause to a distinct refusal and
    asserts the number this line states, so the seventh cannot arrive
    quietly either.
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
    #: **BRIEF 958, DECISION 406: NO PRESENCE CLAUSE.** Ryan: "The robot may
    #: play music in an empty room." The clause that stood here refused its
    #: own music with nobody present; the volume rules are unchanged (its own
    #: play `MUSIC_VOLUME`, its own initiative `roon.OWN_VOLUME_CAP`).
    #: **343: HIS HAND, AND IT IS THE FIFTH CLAUSE.** A hold is written by one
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
    #: 344: and only when the robot can DELIBERATE about it. The relief
    #: knob is not a clause of his rule (`music_refusal` is his, unchanged);
    #: it is whether the robot can reach at all.
    MUSIC: lambda r: not r.asleep and r.relief_wired and music_refusal(r) is None,
}


def music_unavailable_why(r: Readings) -> str | None:
    """Why music is not on offer: the reach first, then his rule's clause."""
    if r.music_enabled and not r.relief_wired:
        return "the relief deliberation is off"
    return music_refusal(r)


#: BRIEF 929: THE CLAUSE'S NAME, read off the sentence its own clause returns
#: (the sentence's opening words, in `music_refusal`'s order), so the rule
#: keeps its six clauses in one place and the row's `clause` is stable
#: from tick to tick while the hour's sentence moves by the minute.
CLAUSE_NAMES: tuple[tuple[str, str], ...] = (
    ("the music knob is off", "the knob"),
    ("a conversation is open", "conversation open"),
    ("the zone is ", "the zone"),
    ("it is ", "the hour"),
    ("he stopped it at ", "his hand"),
    ("nothing to play", "nothing to play"),
    ("the relief deliberation is off", "the reach"),
)


def music_closed(r: Readings) -> dict[str, str] | None:
    """BRIEF 929: which clause held music out of this tick's choice, or None
    when music is on offer: `{"clause": name, "why": sentence}`."""
    if AVAILABLE[MUSIC](r):
        return None
    if r.asleep:
        return {"clause": "asleep", "why": "the robot is asleep"}
    why = music_unavailable_why(r) or "music is not on offer"
    name = next((n for p, n in CLAUSE_NAMES if why.startswith(p)), "other")
    return {"clause": name, "why": why}


def damping(name: str, r: Readings, now: float) -> float:
    """The recency damper: `DAMP_FLOOR` just after it ran, 1.0 once recovered.

    Linear over `DAMP_RECOVER_S`, and NEVER zero -- an activity that could be
    damped to nothing would be a rotation with extra steps, which is the one
    shape 3.7 forbids. An activity that has never run is undamped, so a fresh
    store does not have to wait to be interesting.
    """
    #: **344 (0): THE ACTIVITY IN FORCE IS NEVER DAMPED AGAINST ITSELF.**
    #: `start` writes `last[name] = now`, so without this line the activity
    #: that just began reads `DAMP_FLOOR` on the very next tick and loses it to
    #: any undamped rival -- music at 0.508 against watching at 1.0 -- and is
    #: stopped, with a real transport stop, ten seconds after it started. That
    #: was the "keeps resuming" he reported. Damping is about what has RUN, so
    #: it begins when the activity stops.
    if r.current is not None and name == r.current:
        return 1.0
    last = r.last.get(name)
    if last is None:
        return 1.0
    age = max(0.0, float(now) - float(last))
    return DAMP_FLOOR + (1.0 - DAMP_FLOOR) * min(1.0, age / DAMP_RECOVER_S)


def choose(readings: Readings, now: float, *,
           exclude: frozenset[str] = frozenset()) -> Activity | None:
    """The C1 picker: weight x term x recency damping, availability as a gate.

    PURE. None means "nothing to do", and a None tick writes no row and
    discharges nothing.

    An open conversation is None before anything else is weighed: the robot's
    own business is what it does when nobody is talking to it, and the caller
    reads this same None as "stop what is running".

    `exclude` is 344's fall-through: when a deliberation declines, fails or
    chooses against music, the tick asks for the best activity that is NOT
    music, which is this same arithmetic with one name taken out.
    """
    if not readings.enabled or readings.conversation_open:
        return None
    return _pick(readings, now, exclude, AVAILABLE)


def _pick(readings: Readings, now: float, exclude: frozenset[str],
          available: Mapping[str, Callable[[Readings], bool]]) -> Activity | None:
    """`choose`'s arithmetic over a given availability table. PURE."""
    best: Activity | None = None
    for spec in PRESSURES:
        if spec.name in exclude:
            continue
        if not available[spec.name](readings):
            continue
        term = max(0.0, float(spec.term(readings)))
        value = spec.weight * term * damping(spec.name, readings, now)
        if value <= 0.0:
            continue
        if best is None or value > best.pressure:
            best = Activity(name=spec.name, signature=SIGNATURES[spec.name],
                            pressure=value, why=spec.why)
    return best


#: **354: THE REACH.** `AVAILABLE` with ONE entry changed: the restless term
#: (music's in `PRESSURES`, since 344) is available whenever the robot is awake
#: and CAN deliberate -- never gated on his rule or the music knob, which are
#: about his speakers and not about whether the robot thinks.
REACH: Mapping[str, Callable[[Readings], bool]] = {
    **AVAILABLE,
    MUSIC: lambda r: not r.asleep and r.relief_wired,
}


def restless_reach(readings: Readings, now: float) -> bool:
    """354: would restlessness make the picker reach past watching? PURE.

    `choose`'s own arithmetic -- the same `PRESSURES` reading, floor zero,
    the same damper and tie-break -- with `REACH` in place of `AVAILABLE`.
    While music is available the two tables agree, so this is True exactly
    when 344's `choose` picked MUSIC; while music is closed it is still True
    whenever the restless term would win, and the robot is asked what might
    relieve it. Reading stays the arithmetic's own choice: on a tie with the
    restless term it wins, as it always did, and nothing is asked.
    """
    if not readings.enabled or readings.conversation_open:
        return False
    best = _pick(readings, now, frozenset(), REACH)
    return best is not None and best.name == MUSIC


#: BRIEF 484 (9): how much the restless level adds to relief's want against
#: its own pressure (`residents.due`): a fully restless robot is asked again
#: about 40% of a half-life sooner, never at once (the Tier B cadence).
RELIEF_WANT_PER_RESTLESS = 0.5


def relief_want(r: Readings) -> float:
    """BRIEF 484 (9): `1 + RELIEF_WANT_PER_RESTLESS * restless`, restless in [0, 1]."""
    level = getattr(r, "restless", 0.0)
    level = float(level) if isinstance(level, (int, float)) else 0.0
    return 1.0 + RELIEF_WANT_PER_RESTLESS * max(0.0, min(1.0, level))


def pressure_of(name: str, r: Readings, now: float) -> float:
    """One activity's value by `choose`'s own arithmetic, availability aside."""
    for spec in PRESSURES:
        if spec.name == name:
            return (spec.weight * max(0.0, float(spec.term(r)))
                    * damping(name, r, now))
    return 0.0


# -------------------------------------------------------------- the readings


def content_for(store: Any) -> dict[str, Any] | None:
    """Is there anything to play? The FIRST of `music_candidates`, or None.

    **344: THIS IS NO LONGER THE CHOICE OF WHAT TO PLAY.** Until 344 this
    docstring said the choice was "NEVER a model call", and it was the whole
    choice. Decision 132 overruled that for this one choice: the ONE model call
    is the deliberation (`mind.relief`, asked by `Activities._relief`), which
    names what to play -- one of these candidates or one the robot names in
    its own words. What stays here, and stays a join and never a model call,
    is the availability clause's answer ("nothing to play" when there is no
    candidate at all) and the candidates the deliberation is shown.
    """
    found = music_candidates(store)
    return found[0] if found else None


def music_candidates(store: Any) -> list[dict[str, Any]]:
    """What the robot could put on, by a join, in the order it trusts them.

    Two legs, in order, and each candidate says which one gave it:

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

    The artists the scrobbler has seen lately follow, so the deliberation is
    shown more than one evening's worth. An empty list means there is nothing
    to play, which `music_refusal` turns into a refusal rather than silence.
    """
    from mind import music as music_engine

    row = music_engine.state_row(store)
    last = row.get("last") if isinstance(row.get("last"), Mapping) else {}
    recent = [str(e.get("artist") or "").strip()
              for e in (row.get("recent") or ()) if isinstance(e, Mapping)]
    artists = {a.lower() for a in recent}
    artists |= {str(last.get("artist") or "").strip().lower()}
    artists.discard("")
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, value: str, source: str) -> None:
        key = (kind, value.strip().lower())
        if value.strip() and key not in seen:
            seen.add(key)
            out.append({"type": kind, "query": value.strip(), "from": source})

    taste = _taste_match(store, artists)
    if taste is not None:
        add("artist", taste, CONTENT_TASTE)
    for kind, key in (("album", "album"), ("artist", "artist"), ("track", "title")):
        add(kind, str(last.get(key) or ""), CONTENT_LAST_PLAYED)
    for artist in reversed(recent):
        add("artist", artist, CONTENT_LAST_PLAYED)
    return out


def _taste_match(store: Any, artists: set[str]) -> str | None:
    """A positive gated taste whose label IS an artist the robot has heard.
    BRIEF 943 (d): read by the tastes' standing row, never the whole one."""
    from mind import taste as taste_engine

    state = taste_engine.load_standing(store)
    best: tuple[float, str] | None = None
    #: BRIEF 947b: `pull` (today's gated charge before the apply), every
    #: row of the one keyspace, a joined one left out.
    for key, row in taste_engine.reader_rows(state, "all"):
        label = str(row.get("label") or str(key).removeprefix(
            taste_engine.CONCEPT_PREFIX)).strip()
        if label.lower() not in artists:
            continue
        charge = taste_engine.pull(row)
        if charge > 0 and (best is None or charge > best[0]):
            best = (charge, label)
    return None if best is None else best[1]


def _relief_tastes(store: Any) -> str:
    """Relief's `What you like`: the taste line over the tastes' standing row
    (BRIEF 943 (d)), never the whole row."""
    from mind import taste as taste_engine

    #: BRIEF 947b: ranked by `pull` after the apply (`liked_line`).
    return taste_engine.liked_line(taste_engine.load_standing(store))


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
    relief_wired: bool = True,
    conversation_flag: bool = False,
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
    #: 351: AND ONLY FOR A MUSIC THAT PLAYED. `start` no longer puts a refused
    #: play in force, so this is the belt for a row written before 351 (or a
    #: `play_unconfirmed` start, `played: None`): 343's hand-reading times its
    #: settle from this instant, and a quiet zone after a play that never
    #: began is not his hand.
    since = row.get("since_ts")
    music_row = row.get("music") if isinstance(row.get("music"), Mapping) else {}
    started = (float(since) if current == MUSIC and isinstance(since, (int, float))
               and music_row.get("played") is True else 0.0)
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
    #: BRIEF 378: OR THE CONVERSATION FLAG. `in_conversation` is the scene's
    #: MOMENTARY state -- speaking, a run in flight, mic onset -- and is false in
    #: every pause between his turns, so an activity (and its explore
    #: signature) started in those pauses while the addressing gate was OPEN.
    #: The flag is `GateStack.conversation_open`, true for OPEN and OPENING.
    open_now = open_now or bool(conversation_flag)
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
        relief_wired=bool(relief_wired),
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
        #: BRIEF 929: the clause that held music out on the last tick.
        self._music_closed: dict[str, str] | None = None
        self.counters: dict[str, int] = {}
        #: The policy this module displaced, held in memory only: a `Policy` is
        #: a dataclass and the row carries `describe()` of it, which is the
        #: ledger's vocabulary and not a constructor.
        self._displaced: Policy | None = None
        #: The reading pass in flight, or None. HELD so the event loop cannot
        #: collect a task nobody references (see `_read`).
        self._reading: Any = None
        #: BRIEF 928 (a): the exploring plan the last relief prompt offered.
        self._explore_plan: dict[str, Any] | None = None
        #: BRIEF 928 (c): the reader of its own sources (`feed.read_article`,
        #: the guarded deferrable web read); a test's stand-in replaces it.
        self.source_read: Callable[[str], Any] | None = None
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
        #: 344: THE DELIBERATION IN FLIGHT, or None. A task beside the tick,
        #: as the reading pass is (`_read`): a Tier B call inside this
        #: one-instance ten-second job would hold up the one stop 4.4 times --
        #: a conversation opening -- for as long as the model took. HELD so the
        #: loop cannot collect it; consumed by the first tick that finds it
        #: done.
        self._relief_task: Any = None
        self._relief_asked_at = 0.0
        self._relief_t0 = 0.0
        self._relief_trigger = ""
        #: `/health.mind.activities.relief`, in memory as every counter here.
        self.relief: dict[str, Any] = {"asked": 0, "chose_music": 0,
                                       "chose_other": 0, "refused": 0,
                                       "play_refused": 0,
                                       "last_at": None, "last_why": None}
        #: **354: A COUNTER PER CHOICE**, beside `relief` and not inside it:
        #: 344's arm pins `relief`'s seven keys exactly. `chose` is an answer
        #: naming it, `acted` its doer entered, `declined` its doer refusing
        #: (a refractory, a spent budget, a curiosity no longer armed, a
        #: moment that passed). `not_offered` is an answer naming something
        #: the tick did not offer -- refused, counted, never followed.
        self.relief_choices: dict[str, Any] = {
            "by_choice": {c: {"chose": 0, "acted": 0, "declined": 0}
                          for c in relief_engine.CHOICES},
            "not_offered": 0,
        }
        #: BRIEF 370: one step of the open goal in flight, HELD the same way.
        self._stepping: Any = None
        #: BRIEF 908: the goal the landing's worker chose to step; its task is
        #: started on the loop (`_start_owed_step`), never on the worker.
        self._step_owed: str | None = None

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
        #: BRIEF 490 (3): the readings' rows on a worker thread; the knob,
        #: clock and in-process readings above and in the arguments are taken
        #: on the loop first, as they were.
        r = await asyncio.to_thread(
            take_readings,
            self.store, now,
            tz=getattr(cfg, "tz", DEFAULT_TZ),
            enabled=bool(getattr(cfg, "activities", False)),
            music_enabled=bool(getattr(cfg, "activities_music", False)),
            asleep=self._asleep(),
            rest_depth=depth,
            music_zone=str(getattr(self.mind, "music_zone", None) or MUSIC_ZONE),
            research_wired=getattr(self.mind, "inner_life", None) is not None,
            relief_wired=self._relief_wired(),
            conversation_flag=self._flag_open(),
        )
        return await self._with_zone_state(r, now)

    def _reflective(self) -> Any:
        """The loop's `ReflectiveJobs`, which owns `mind_relief`, or None."""
        return getattr(self.mind, "reflective", None)

    def _relief_wired(self) -> bool:
        """Can the robot deliberate? The faculties, a gateway, and the knob."""
        jobs = self._reflective()
        if jobs is None or getattr(jobs, "gateway", None) is None:
            return False
        return bool(getattr(getattr(jobs, "config", None), "relief", False))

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
        #: 344: "MUSIC ABOUT TO BE CHOSEN" IS A DELIBERATION THAT LANDED ON
        #: MUSIC, and no longer the picker preferring it -- a tick on which
        #: the picker reaches for music only ASKS, and asking the house what
        #: it is playing on that tick would be a reading nobody spends.
        if not self._music_landed() or not AVAILABLE[MUSIC](r):
            return r
        return dataclasses.replace(r, zone_state=await self._zone_state(r.music_zone))

    def _music_landed(self) -> bool:
        """Has a deliberation finished, answering music? Read, never consumed."""
        task = self._relief_task
        if task is None or not task.done() or task.cancelled():
            return False
        if task.exception() is not None:
            return False
        got = task.result()
        return bool(isinstance(got, Mapping) and got.get("decided")
                    and got.get("choice") == MUSIC)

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
        #: BRIEF 929: every row the tick writes carries the clause that held
        #: music out on it (None when music was on offer).
        write_state(self.store, STATE,
                    {**dict(row), "music_closed": self._music_closed},
                    writer=WRITER)

    def _note_closed(self, r: Readings, row: Mapping[str, Any]) -> None:
        """BRIEF 929: this tick's clause, on `/health` and on the EXISTING
        row -- rewritten only when the clause changes, so a tick that writes
        nothing else does not rewrite the row every ten seconds."""
        self._music_closed = music_closed(r)
        if not row:
            return
        had = row.get("music_closed")
        had = had.get("clause") if isinstance(had, Mapping) else None
        now = self._music_closed["clause"] if self._music_closed else None
        if had != now or "music_closed" not in row:
            self._write(row)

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

    def _flag_open(self) -> bool:
        """BRIEF 378: the addressing gate's conversation flag, True only on a True."""
        read = getattr(self.mind, "conversation_open", None)
        if not callable(read):
            return False
        try:
            return read() is True
        except Exception:  # noqa: BLE001 - a reading never costs the tick
            log.warning("activities: the conversation flag read raised",
                        exc_info=True)
            return False

    def _revert_to(self) -> Policy | None:
        """What an ending activity puts back. BRIEF 378.

        The displaced policy -- EXCEPT inside an open conversation, where it is
        `Follow` of the person conversed with (the relay's hold `who`), or
        `Follow(None)` when the relay cannot name him. Never the displaced
        policy then: live, one stop inside his conversation put back a
        `Follow` of an anon that had been in force before it started.
        """
        if self._displaced is None:
            return None
        if not self._flag_open():
            return self._displaced
        who = None
        read = getattr(self.mind, "gaze_conversant", None)
        if callable(read):
            try:
                who = read()
            except Exception:  # noqa: BLE001
                log.warning("activities: the conversant read raised", exc_info=True)
        return Follow(who) if isinstance(who, str) and who else FOLLOW_ANY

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

    async def _start_music(self, r: Readings,
                           content: Mapping[str, Any] | None = None) -> dict[str, Any]:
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
        #: BRIEF 929: 8, OR HIS LOWER LEVEL LEFT WHERE IT IS. A zone already
        #: at or under 8 is not touched -- setting 8 there would RAISE a room
        #: he keeps quiet -- and an unread level is set to 8.
        level = MUSIC_VOLUME
        set_ok: Mapping[str, Any] = {}
        if before is not None and before <= MUSIC_VOLUME:
            level = before
        else:
            set_ok = await self._call("roon_volume", {"zone": zone,
                                                      "percent": MUSIC_VOLUME})
            #: 929: THE RECORD THE ROON BOUNDARY'S ONE RESTORE IS CHECKED
            #: AGAINST (`roon.LEVEL_FOUND_STATE`), written when the level is
            #: changed and never by the caller of the restore.
            #: BRIEF 917b: awaited on a worker (490 (3)'s route), so the
            #: record is made before the start goes on and off the loop.
            if set_ok.get("ok") and before is not None:
                await asyncio.to_thread(
                    write_state, self.store, LEVEL_FOUND_STATE,
                    {"zone": zone, "found": before,
                     "set": MUSIC_VOLUME, "at": self.now()},
                    writer=WRITER)
        #: 344: WHAT THE DELIBERATION NAMED, and the join's first candidate
        #: only for a caller that reaches `start` without one.
        content = dict(content if content is not None else (r.content or {}))
        played = await self._call("roon_play_music", {
            "zone": zone, "query": content.get("query", ""),
            "type": content.get("type", "artist")})
        self._bump("played" if played.get("ok") else "play_refused")
        #: 351: `play_unconfirmed` is the one refusal that does not promise
        #: nothing happened (`roon.PlayUnconfirmedError`): an action WAS fired
        #: and the core did not answer it. It is neither played nor refused,
        #: so `played` is None -- the music stays in force (a play that may be
        #: sounding must still be stoppable by a conversation), and 343's
        #: hand-reading never starts on it (`take_readings`).
        ok = bool(played.get("ok"))
        unconfirmed = (not ok and played.get("reason") == REASON_PLAY_UNCONFIRMED)
        return {"zone": zone, "volume": level,
                "volume_before": before,
                "volume_set": bool(set_ok.get("ok")),
                "content": content,
                "played": None if unconfirmed else ok,
                "why": None if ok else str(
                    played.get("reason") or played.get("error") or ""),
                **({} if ok else {"error": str(played.get("error") or "")})}

    async def _restore_level(self, music: Mapping[str, Any],
                             zone: Any) -> tuple[bool, str | None]:
        """Put back the level the robot's start changed, when it may.

        **BRIEF 929, PLANNING'S RULING.** Giving the zone back exactly the
        level it found, once, after its own music has stopped, is returning
        his setting. The Roon boundary allows it above 10 only against the
        record the start wrote (`roon.LEVEL_FOUND_STATE`), never above it and
        never while the zone plays. A start that left his lower level alone
        has nothing to put back, and a restore there could undo his hand.
        """
        before = music.get("volume_before")
        if not isinstance(before, (int, float)):
            return False, "the zone carried no volume to restore"
        if not music.get("volume_set", True):
            return False, "the robot left his level where it was"
        answer = await self._call("roon_volume", {"zone": zone,
                                                  "percent": int(before)})
        restored = bool(answer.get("ok"))
        return restored, (None if restored else str(
            answer.get("reason") or answer.get("error") or ""))

    async def _stop_music(self, music: Mapping[str, Any], *,
                          transport: bool = True) -> dict[str, Any]:
        """Stop, then put the volume back where it was. Both, in that order.

        **`transport=False` IS HIS HAND, AND IT SENDS NOTHING** (343). He has
        already stopped the zone; a `roon_transport` stop on top of it would be
        the robot's hand on a transport he is holding -- and if he has started
        something else of his own in the seconds since, that stop would take it
        away from him, which is the complaint this brief exists to answer. The
        LEVEL goes through `_restore_level` (929: his level back, once, at the Roon boundary), and
        the row says `transport_sent: false` rather than reporting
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
        restored, why = await self._restore_level(music, zone)
        return {"zone": zone, "stopped": bool(stopped.get("ok")),
                "transport_sent": bool(transport),
                "volume_restored": restored, "volume_before": before,
                "why": why}

    # ------------------------------------------------------- start and stop

    async def start(self, choice: Activity, r: Readings, now: float, *,
                    content: Mapping[str, Any] | None = None,
                    relief: Mapping[str, Any] | None = None,
                    reading: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Put an activity in force: the head, the doing, the rows, the discharge.

        `content` and `relief` are 344's: what the deliberation named to play,
        and the deliberation itself, carried onto the start row so the row
        that says music began also says why the robot reached for it.
        """
        self._displaced = self._in_force()
        pushed = self._push(choice.signature)
        music: dict[str, Any] | None = None
        doing: dict[str, Any] = {}
        if choice.name == MUSIC:
            music = await self._start_music(r, content)
            if music["played"] is False:
                return await self._play_refused(choice, r, now, music, relief)
        elif choice.name == READ:
            #: 354: `reading` is the subject a deliberation chose (research or
            #: one armed curiosity); without it this is 318's own reading.
            doing = await self._read(**(reading or {}))
        elif choice.name == DOZE:
            doing = {"dozed": self._doze()}
        #: THE DISCHARGE IS HERE AND ONLY HERE: an activity began, so the want
        #: that bought it is smaller the instant it lands (4.4). A None tick
        #: never reaches this line.
        #: BRIEF 919 (2): by the activity's share for what it gave, never a
        #: full discharge (`mood.RELIEF_SHARES[ACT_ACTIVITY]`).
        discharged = self._discharge(now, START_YIELD.get(choice.name, "dry"))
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
            **({"relief": dict(relief)} if relief else {}),
        })
        self._bump(f"start:{choice.name}")
        log.info("activities: %s (pressure %.3f, %s)", choice.name,
                 choice.pressure, choice.why)
        return {"activity": choice.name, "reason": REASON_CHOSEN,
                "pressure": round(choice.pressure, 4), "music": music,
                "discharged": discharged, **doing}

    async def _play_refused(self, choice: Activity, r: Readings, now: float,
                            music: Mapping[str, Any],
                            relief: Mapping[str, Any] | None) -> dict[str, Any]:
        """351: the library or the core refused the play. NOTHING IS IN FORCE.

        **THREE STATES, AND THIS IS THE MIDDLE ONE.** A start that PLAYED is
        `start`'s; NO start (a decline, the refractory, an unreachable model)
        never reaches here; this is a pick the robot made that could not
        sound. Before 351 it wrote MUSIC in force with `played: false`, the
        zone was quiet on the next two ticks, and 343 read that quiet as HIS
        HAND and held music off for the evening on a play that never began.
        So: no activity, no hold written (a live one is carried, as every
        write carries it), no discharge (nothing was done), no `last[music]`
        (the damper is about something that ran), the displaced policy put
        back, and the level through `_restore_level` whether or not a note
        followed it (929: his level back, once, at the Roon boundary).

        The relief refractory `_pass_once` stamped on the run still holds, so
        the next tick's `_relief` declines without asking and the tick falls
        through to the best activity that is NOT music.
        """
        self._displaced = self._revert_to()
        reverted = self._push(self._displaced) if self._displaced is not None else False
        signature = (describe(self._displaced) if self._displaced is not None
                     else None)
        self._displaced = None
        before = music.get("volume_before")
        restored, _why = await self._restore_level(music, music.get("zone"))
        refusal = {
            "pick": dict(music.get("content") or {}),
            "reason": music.get("why"),
            "error": music.get("error"),
            "zone": music.get("zone"),
            "volume_before": before,
            "volume_restored": restored,
            "at": iso(now),
        }
        self._write({
            "activity": None,
            "since": iso(now),
            "since_ts": now,
            "signature": signature,
            "music": None,
            "reason": REASON_PLAY_REFUSED,
            "play_refused": refusal,
            "last": dict(r.last),
            **hold_fields(r.music_hand_at, r.music_held_until),
            "at": iso(now),
            "updated_at": now,
        })
        self._ledger(EVENT_PLAY_REFUSED, {
            "activity": None, "chose": choice.name,
            "reason": REASON_PLAY_REFUSED,
            "pressure": round(choice.pressure, 4), "why": choice.why,
            "refusal": refusal,
            "reverted": reverted,
            "discharged": False,
            **({"relief": dict(relief)} if relief else {}),
        })
        self.relief["play_refused"] += 1
        self._bump(f"refused:{choice.name}")
        log.info("activities: %s refused (%s); nothing in force", choice.name,
                 refusal["reason"])
        return {"refused": True, "activity": None, "chose": choice.name,
                "reason": REASON_PLAY_REFUSED, "pick": refusal["pick"],
                "why": refusal["reason"], "discharged": False}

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
        self._displaced = self._revert_to()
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

    def _discharge(self, now: float, yielded: str = "dry") -> bool:
        """BRIEF 919: `mood.relieve`, the one writer of the needs' easing.

        It moves `last_engaged_at` by the activity's share, the anchor
        `drives.restless_level` ramps from. False means the mood has no state
        row to move, which is a fact about the box and is on the row either way.
        """
        try:
            from mind import mood

            return mood.relieve(self.store, now, mood.ACT_ACTIVITY, yielded) is not None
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

    async def _explore(self, faculty: Any, topic: str, why: str,
                       plan: Mapping[str, Any]) -> dict[str, Any]:
        """BRIEF 928 (a), (c): one exploring pass. A listed source of its own
        near the ground is opened first (fetched as web text, by
        `source_read` or the feed's guarded read) and handed to the pass,
        which shows it fenced as data; the pass is the mull on `topic`, which
        his voice turn aborts and reruns after (598), and which keeps what it
        found (`explore.take`)."""
        opened: list[dict[str, Any]] = []
        source = plan.get("open") if isinstance(plan.get("open"), Mapping) else None
        if source and str(source.get("url") or ""):
            url = str(source["url"])
            try:
                if self.source_read is not None:
                    page = await self.source_read(url)
                else:
                    from .feed import read_article

                    page = await read_article(getattr(self.mind, "gateway", None), url)
            except Exception as exc:  # noqa: BLE001 - an unread source is a fact
                page = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            page = page if isinstance(page, Mapping) else {}
            opened.append({"ok": bool(page.get("ok")), "url": url,
                           "source": str(source.get("host") or url),
                           "text": str(page.get("text") or "")})
        return await faculty.mull(why=why or topic, topic=topic,
                                  exploring={"plan": dict(plan), "opened": opened})

    async def _read(self, topic: str = "", why: str = "",
                    explore: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Start the inner life's EXISTING research pass. **NOT AWAITED HERE.**

        `InnerLife.mull` is the entry the social gate already uses; it picks
        the trigger, spends the research budget when `research_budget` says
        nothing is waiting, and applies its own effects -- so the reading's
        residue becomes a curiosity (`route_effects.note_curiosity`) or an
        agenda item (`agenda.add`) through the writers that own them. This
        module adds no residue writer and never a word.

        **WHY IT IS A TASK AND NOT AN AWAIT, and this is the one place the
        shape of the whole tick is forced.** A research pass is a model call
        with `PASS_TIMEOUT_RESEARCH_S` (600 s since 621b) behind it. Awaiting it here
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
            self._reading = asyncio.ensure_future(
                self._explore(faculty, topic, why, explore) if topic and explore
                else faculty.mull(why=why or topic, topic=topic) if topic
                else faculty.mull(why="its own reading"))
        except Exception as exc:  # noqa: BLE001 - a pass never costs the tick
            log.warning("activities: the reading pass could not be started",
                        exc_info=True)
            return {"read": False, "why": f"{type(exc).__name__}: {exc}"}
        self._reading.add_done_callback(self._reading_done)
        return {"read": True, "awaited": False, **({"topic": topic} if topic else {}),
                **({"exploring": {"via": explore.get("via"),
                                  "ground": dict(explore.get("ground") or {})}}
                   if topic and explore else {})}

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
        row = await asyncio.to_thread(self.state)  # BRIEF 490 (3)
        running = str(row.get("activity") or "") or None
        if r.enabled:
            await asyncio.to_thread(self._note_closed, r, row)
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
            return {"status": "nothing", "why": music_unavailable_why(r)
                    if r.music_enabled else None}
        #: **354: THE ASK IS ABOUT RESTLESSNESS** (`restless_reach`), whatever
        #: the music knob and his rule say. Never while music the robot reached
        #: for is playing: that is 344's "the picker never stops it", unchanged.
        reach = running != MUSIC and restless_reach(r, now)
        if running == choice.name and not reach:
            self._bump("kept")
            return {"status": "kept", "activity": running}
        if running == MUSIC:
            #: **344: THE PICKER NEVER STOPS MUSIC THE ROBOT REACHED FOR.**
            #: Starting it discharged the restlessness its term rides, so the
            #: next drives tick reads that need near zero and the picker
            #: prefers watching -- and a `chosen` stop here would send a real
            #: transport stop a minute into the album: 343's flap again, one
            #: drives tick later instead of one tick. Music in force ends by
            #: the stops above (a conversation, rest, his rule's bounds, the
            #: zone going quiet) and by nothing else.
            self._bump("kept")
            return {"status": "kept", "activity": running, "listening": True,
                    "preferred": choice.name}
        content: Mapping[str, Any] | None = None
        relief: dict[str, Any] | None = None
        reading: Mapping[str, Any] | None = None
        if reach:
            #: **344: THE PICKER NEVER STARTS MUSIC BY ITSELF.** It asks -- and
            #: since 354 it asks about the restlessness, not about music.
            step = await self._relief(r, now)
            relief = step.get("relief")
            if step["act"] == "wait":
                return step["status"]
            if step["act"] == "start":
                choice, content = step["choice"], step.get("content")
                reading = step.get("reading")
            else:
                choice = choose(r, now, exclude=frozenset({MUSIC}))
                if choice is None:
                    self._bump("nothing")
                    return {"status": "nothing", "relief": relief}
            if running == choice.name:
                #: 354: a chosen subject is still pursued when reading is
                #: already what is in force -- the pass is the doing.
                doing = await self._read(**reading) if reading else {}
                self._bump("kept")
                return {"status": "kept", "activity": running, "relief": relief,
                        **doing}
        elif choice.name == MUSIC:
            #: Unreachable by construction (the reach agrees with `choose`
            #: whenever music is available); kept as the belt for 344's rule.
            fallback = choose(r, now, exclude=frozenset({MUSIC}))
            if fallback is None:
                self._bump("nothing")
                return {"status": "nothing"}
            choice = fallback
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
            row = await asyncio.to_thread(self.state)  # BRIEF 490 (3)
            r = dataclasses.replace(
                r, current=None,
                last={str(k): float(v) for k, v in (row.get("last") or {}).items()
                      if isinstance(v, (int, float))})
        out = await self.start(choice, r, now, content=content, relief=relief,
                               reading=reading)
        #: 351: a refused play is `refused`, never `started` and never `nothing`.
        status = "refused" if out.pop("refused", False) else "started"
        return {"status": status, **out, **({"relief": relief} if relief else {})}

    # ---------------------------------------------------------- 344: relief

    async def _relief(self, r: Readings, now: float) -> dict[str, Any]:
        """The picker reached for music. Ask, wait, or act on the answer.

        Returns `{"act": "wait" | "start" | "fall", ...}`:

          * `wait` -- a deliberation is in flight (just asked, or still
            thinking). The tick changes NOTHING: no start, no stop. Watching
            for ten seconds and then stopping it for music would be a flap of
            the robot's own making.
          * `start` -- the deliberation landed on an activity that is still
            available: music with what it named, or one of the others.
          * `fall` -- DECLINED (the knob, the refractory, the retry floor
            after an unreachable tier) or a deliberation with no usable
            answer, or one that chose nothing, or one whose choice the bounds
            no longer allow. The caller picks the best activity that is not
            music. `relief` says which, and the four never collapse: a
            decline asked nothing, a refusal asked and got nothing usable, an
            unreachable tier is `model unreachable` and never a choice, and a
            choice is a choice.
        """
        task = self._relief_task
        if task is not None:
            if not task.done():
                self._bump("relief_waiting")
                return {"act": "wait", "status": {
                    "status": "deliberating", "asked_at": iso(self._relief_asked_at)}}
            self._relief_task = None
            #: BRIEF 908 (618's split): the landing's reads and writes (the
            #: goals, `topics.match` -> `read_curiosities`, the converse bid's
            #: `agenda.offer` -> `agenda.load`) on a worker; the goal step's
            #: task started here, on the loop, from what it chose.
            landed = await asyncio.to_thread(self._relief_landed, task, r, now)
            self._start_owed_step()
            return landed
        jobs = self._reflective()
        if jobs is None:
            return {"act": "fall", "relief": {"declined": "no reflective faculties"}}
        #: BRIEF 484 (9): the restless level is the deliberation's want against
        #: relief's own pressure (`RELIEF_WANT_PER_RESTLESS`).
        want = relief_want(r)
        due, why, left = jobs.relief_due(now, want=want)
        if not due:
            self._bump("relief_declined")
            return {"act": "fall", "relief": {"declined": why, "in_s": round(left, 1)}}
        context = self._relief_context(r, now)
        self._relief_asked_at = now
        self._relief_t0 = time.monotonic()
        self._relief_trigger = str(context.get("trigger") or "")
        self._relief_task = asyncio.ensure_future(jobs.run_relief(context, want=want))
        self.relief["asked"] += 1
        self._bump("relief_asked")
        log.info("activities: asked mind_relief (%s)", self._relief_trigger)
        return {"act": "wait", "status": {"status": "deliberating", "asked": True,
                                          "asked_at": iso(now)}}

    def _relief_landed(self, task: Any, r: Readings, now: float) -> dict[str, Any]:
        """Read one finished deliberation, write its row, and say what to do."""
        from .inner_life import note_thought
        from .reflective import RAISED, RAN

        latency = round(time.monotonic() - self._relief_t0, 3)
        if task.cancelled():
            got: Mapping[str, Any] = {"outcome": "cancelled"}
        elif task.exception() is not None:
            exc = task.exception()
            got = {"outcome": RAISED, "error": f"{type(exc).__name__}: {exc}"}
        else:
            result = task.result()
            got = result if isinstance(result, Mapping) else {"outcome": RAISED}
        outcome = str(got.get("outcome") or RAISED)
        decided = outcome == RAN and bool(got.get("decided"))
        chosen = str(got.get("choice") or "") if decided else ""
        why = str(got.get("why") or "")
        if decided and chosen == MUSIC:
            self.relief["chose_music"] += 1
        elif decided:
            self.relief["chose_other"] += 1
        else:
            self.relief["refused"] += 1
        #: Never "decided against music": a tier that did not answer says so.
        reason = why if decided else str(got.get("refused") or got.get("why_not")
                                         or outcome)
        self.relief["last_at"] = iso(now)
        self.relief["last_why"] = reason
        thought = str(got.get("thought") or "").strip()
        noted = None
        if thought:
            try:
                noted = note_thought(self.store, thought, trigger="relief", now=now)
            except Exception:  # noqa: BLE001 - a thought never costs the tick
                log.warning("activities: the relief thought was not noted",
                            exc_info=True)
        act: dict[str, Any] = {"act": "fall"}
        acted = "fell through"
        #: 354: THE FOURTH STATE. The answer chose something and its doer
        #: refused it: never "done", and the tick falls through as a refusal.
        declined: str | None = None
        asked_s = now - self._relief_asked_at
        if decided and asked_s > RELIEF_STALE_S:
            #: The answer is about a moment that has passed (a conversation
            #: came and went, the robot slept): acting on it now would be the
            #: picker executing a stale decision -- a rule again, by delay.
            acted = f"the moment passed ({asked_s:.0f} s since it was asked)"
            declined = acted
        elif decided and chosen == MUSIC:
            if AVAILABLE[MUSIC](r):
                act = {"act": "start", "content": dict(got.get("content") or {}),
                       "choice": Activity(MUSIC, SIGNATURES[MUSIC],
                                          pressure_of(MUSIC, r, now), why)}
                acted = "started music"
            else:
                acted = f"music closed while it deliberated: {music_unavailable_why(r)}"
                declined = acted
        elif decided and chosen in relief_engine.GOAL_CHOICES:
            acted, declined = self._enrich(chosen, got, now)
        elif decided and chosen == relief_engine.CONVERSE:
            acted, declined = self._converse(got, now)
        elif decided and chosen == relief_engine.EXPLORE:
            #: BRIEF 928 (a): one reading pass outward from its own ground,
            #: on the plan `explore.pick` made when it was asked.
            plan = self._explore_plan
            if plan and AVAILABLE[READ](r):
                act = {"act": "start", "choice": Activity(
                    READ, SIGNATURES[READ], pressure_of(READ, r, now), why),
                    "reading": {"topic": str(plan.get("topic") or ""),
                                "why": str(plan.get("why") or ""), "explore": plan}}
                acted = f"started exploring: {plan.get('topic')}"
            else:
                acted = ("nothing of its own to explore from" if not plan
                         else "reading is not available")
                declined = acted
        elif decided and chosen in SIGNATURES and AVAILABLE[chosen](r):
            act = {"act": "start", "choice": Activity(
                chosen, SIGNATURES[chosen], pressure_of(chosen, r, now), why)}
            acted = f"started {chosen}"
            interest = str(got.get("interest") or "").strip()
            if chosen == READ and interest:
                #: BRIEF 450 (4): READ READS ABOUT ITS SUBJECT. The top
                #: interest `relief.apply` named goes to the reading pass as
                #: its topic (`_read` -> `InnerLife.mull(topic=)`), so the
                #: pass works it rather than 318's own unnamed reading.
                act["reading"] = {"topic": interest,
                                  "why": f"an interest of its own: {interest}"}
                acted = f"started {chosen} about {interest}"
        elif decided and chosen in SIGNATURES:
            acted = f"{chosen} is not available"
            declined = acted
        if decided and chosen in self.relief_choices["by_choice"]:
            tally = self.relief_choices["by_choice"][chosen]
            tally["chose"] += 1
            tally["declined" if declined else "acted"] += 1
        if got.get("not_offered"):
            self.relief_choices["not_offered"] += 1
        if got.get("plan_refused") is not None:
            #: BRIEF 370: a plan of the wrong size, refused by `relief.apply`
            #: and counted on the goals row.
            try:
                from mind import goals as goals_engine

                goals_engine.count_plan_refused(
                    self.store, steps=int(got["plan_refused"]),
                    choice=str(got.get("answered") or ""), now=now,
                    why=str(got.get("plan_refused_why") or ""))
            except Exception:  # noqa: BLE001 - a count never costs the tick
                log.warning("activities: the refused plan was not counted",
                            exc_info=True)
        note = {"outcome": outcome, "choice": chosen or None,
                "content": got.get("content") if decided else None,
                "why": reason, "acted": acted, "latency_s": latency,
                #: 354: the subject, the doer, whether it declined, and what
                #: the tick offered -- the enum this answer was held to.
                "topic": got.get("topic") if decided else None,
                "doer": RELIEF_DOERS.get(chosen) if decided else None,
                "declined": declined,
                "offered": list(got.get("offered") or []) or None,
                **({"not_offered": got.get("answered")} if got.get("not_offered")
                   else {})}
        self._ledger(EVENT_RELIEF, {
            "trigger": self._relief_trigger,
            "asked_at": iso(self._relief_asked_at),
            **note,
            "thought": thought or None,
            "thought_noted": noted is not None,
            **({"error": got["error"]} if got.get("error") else {}),
        })
        self._bump(f"relief:{outcome}")
        log.info("activities: mind_relief %s -> %s (%s)", outcome, chosen or "-", acted)
        if _on_a_loop():
            #: Called on the loop itself: the step starts now, as before 908.
            self._start_owed_step()
        return {**act, "relief": note}

    def _start_owed_step(self) -> None:
        """BRIEF 908: start, on the loop, the goal step `_step` chose (it may
        have run on the landing's worker, which has no loop to start it on)."""
        goal_id, self._step_owed = self._step_owed, None
        jobs = self._reflective()
        if goal_id is None or jobs is None:
            return
        self._stepping = asyncio.ensure_future(jobs.run_goal_step(goal_id, by="relief"))
        self._stepping.add_done_callback(self._reading_done)

    def _relief_context(self, r: Readings, now: float) -> dict[str, Any]:
        """What the robot deliberates over: this tick's readings, and its rows."""
        from mind import explore as explore_engine
        from mind import interests as interests_engine
        from mind import mood as mood_engine
        from mind import music as music_engine

        from . import residents

        def safe(read: Callable[[], Any], default: Any = None) -> Any:
            try:
                return read()
            except Exception:  # noqa: BLE001 - a missing fact is an absent line
                log.warning("activities: a relief context read failed",
                            exc_info=True)
                return default

        mood = safe(lambda: read_state(self.store, mood_engine.STATE) or {}, {})
        drives = safe(lambda: read_state(self.store, residents.DRIVES_STATE) or {}, {})
        levels = drives.get("levels") if isinstance(drives.get("levels"), Mapping) else {}
        row = safe(lambda: music_engine.state_row(self.store), {})
        last = row.get("last") if isinstance(row.get("last"), Mapping) else {}
        artists: list[str] = []
        for e in reversed(row.get("recent") or []):
            name = str(e.get("artist") or "").strip() if isinstance(e, Mapping) else ""
            if name and name not in artists:
                artists.append(name)
        played = " by ".join(p for p in (
            str(last.get("album") or last.get("title") or "").strip(),
            str(last.get("artist") or "").strip()) if p)
        #: **354: THE OPTIONS ARE WHAT IS AVAILABLE THIS TICK**, music among
        #: them only when his rule and the knob allow it -- and otherwise the
        #: one line that says why not, in the clause's own words.
        music_ok = AVAILABLE[MUSIC](r)
        reading_ok = AVAILABLE[READ](r)
        curiosities = safe(lambda: self._armed_curiosities(now), []) if reading_ok else []
        options = ([MUSIC] if music_ok else []) + [
            n for n in (READ, WATCH, DOZE) if AVAILABLE[n](r)] + [relief_engine.NOTHING]
        if reading_ok:
            options.append(relief_engine.RESEARCH)
        if curiosities:
            options.append(relief_engine.CURIOSITY)
        if safe(lambda: self._remember_due(now), None):
            options.append(relief_engine.REMEMBER)
        options += [relief_engine.CONVERSE, relief_engine.MAKE]
        #: BRIEF 928 (a): exploring, offered while reading is, from a ground
        #: of its own (`explore.pick`, by pressure); the plan is kept for the
        #: landing so it acts on what the prompt named.
        self._explore_plan = (safe(lambda: explore_engine.pick(self.store, now), None)
                              if reading_ok else None)
        if self._explore_plan:
            options.append(relief_engine.EXPLORE)
        closed = None if music_ok else (music_refusal(r) or music_unavailable_why(r)
                                        or "music is not on offer")
        return {
            "trigger": (f"restless {r.restless:.2f}, and music is within his rule"
                        if music_ok else
                        f"restless {r.restless:.2f}; music closed: {closed}"),
            "hour": local_dt(now, r.tz).strftime("%H:%M"),
            "restless": f"{r.restless:.2f}",
            "mood": str(mood.get("label") or ""),
            "drives": ", ".join(f"{k} {float(v):.2f}" for k, v in sorted(levels.items())
                                if isinstance(v, (int, float)) and k != "restless"),
            "who": (f"{r.people} known, {r.unknowns} unknown"
                    + (f" ({r.presence_why})" if r.presence_why else "")),
            "tastes": str(safe(lambda: _relief_tastes(self.store), "") or ""),
            "artists": artists[:6],
            "last_played": played,
            "candidates": (safe(lambda: music_candidates(self.store), [])
                           if music_ok else []),
            "options": options,
            "music_closed": closed,
            "curiosities": curiosities,
            "last_made": safe(lambda: self._last_made(), ""),
            #: BRIEF 370: the open goal, named as unfinished work.
            "open_goal": safe(lambda: self._open_goal(now), None),
            "last_remembered": safe(lambda: self._last_remembered(r.tz), ""),
            #: BRIEF 450 (4): READ's subject, the highest-charge interest with
            #: evidence, read only while reading is available.
            "interest": (safe(lambda: interests_engine.top_interest(self.store), "")
                         if reading_ok else ""),
            "explore": (f"{self._explore_plan['why']} ({self._explore_plan['topic']})"
                        if self._explore_plan else ""),
        }

    # ------------------------------------------------- 354: the new doers

    def _armed_curiosities(self, now: float) -> list[dict[str, str]]:
        """The ARMED curiosities a prompt may offer: open, unexpired, by salience.

        "Armed" is the curiosity engine's own reading: `curiosity.open_rows`
        (status `open` or `pursuing`) less any whose `expires_at` has passed
        (`residents.live_arms`' clause), highest effective salience first.
        """
        from mind import topics

        #: BRIEF 369 (4): THE TOPICS UNDER THE RAISE BAR, highest salience
        #: first -- the live curiosities (`curiosity.armed`'s population, less
        #: glances, merged duplicates and topics already worked enough to
        #: raise), so going deeper is work on what has not yet been refined.
        return topics.under_bar(self.store, now, limit=relief_engine.CURIOSITY_OFFER)

    @staticmethod
    def _unexpired(row: Mapping[str, Any], now: float) -> bool:
        from mind.common import epoch

        expires = epoch(row.get("expires_at"))
        return expires is None or now < expires

    def _curiosity_armed(self, key: str, now: float) -> bool:
        """Is the curiosity the answer named STILL armed, read at the landing?"""
        from mind import curiosity as curiosity_engine

        try:
            got = self.store.get("state", key)
        except Exception:  # noqa: BLE001 - unreadable is not armed
            return False
        row = (got or {}).get("json")
        return (isinstance(row, Mapping) and curiosity_engine.is_open(row)
                and self._unexpired(row, now))

    def _remember_due(self, now: float) -> bool:
        jobs = self._reflective()
        return jobs is not None and any(
            jobs.faculty_due(f, now)[0] for f in REMEMBER_FACULTIES)

    def _last_made(self) -> str:
        rows = self.store.query("ledger", where={"source": LEDGER_SOURCE,
                                                 "event": EVENT_MADE},
                                order="id desc", limit=1)
        payload = rows[0].get("json") if rows else None
        return str(payload.get("text") or "") if isinstance(payload, Mapping) else ""

    def _last_remembered(self, tz: str) -> str:
        from mind import residents as mind_residents

        state = mind_residents.load_reflective(self.store)
        fired = [float(v) for v in (state.get(mind_residents.fired_key(f))
                                    for f in REMEMBER_FACULTIES)
                 if isinstance(v, (int, float))]
        return local_dt(max(fired), tz).strftime("%H:%M") if fired else ""

    def _open_goal(self, now: float) -> dict[str, Any] | None:
        """BRIEF 370: the open enrichment goal as the prompt names it, after
        any that went stale is set aside."""
        from mind import goals as goals_engine

        goals_engine.set_aside_stale(self.store, now)
        return goals_engine.summary(goals_engine.open_enrichment(
            goals_engine.load(self.store)))

    def _enrich(self, chosen: str, got: Mapping[str, Any],
                now: float) -> tuple[str, str | None]:
        """BRIEF 370: make, research, go deeper, reflect -- A GOAL.

        With no enrichment goal open, ONE is minted with the plan the answer
        named, and nothing is made yet: no `mind.made`, no offer. With one
        open, ONE step of it is started beside the tick through the step
        faculty (`ReflectiveJobs.run_goal_step`, Tier B, its own refractory),
        and no goal is created. Either way the need is NOT discharged here: a
        step eases it by its share and completion most (`goals.record_step`).
        """
        from mind import goals as goals_engine
        from mind import topics

        goals_engine.set_aside_stale(self.store, now)
        goal = goals_engine.open_enrichment(goals_engine.load(self.store))
        if goal is not None:
            return self._step(goal, now)
        if got.get("continues"):
            why_not = f"{chosen} declined: the goal it went back to is no longer open"
            return why_not, why_not
        topic_key = ""
        if chosen == relief_engine.CURIOSITY:
            named = got.get("curiosity") if isinstance(got.get("curiosity"), Mapping) else {}
            topic_key = str(named.get("key") or "")
            if not self._curiosity_armed(topic_key, now):
                why_not = f"curiosity declined: {topic_key or 'it'} is no longer armed"
                return why_not, why_not
        elif chosen == relief_engine.RESEARCH:
            found = topics.match(self.store, [str(got.get("title") or "")], now=now)
            topic_key = found[0] if found else ""
        title = str(got.get("title") or got.get("topic") or "")
        if chosen == relief_engine.CURIOSITY:
            named = got.get("curiosity") if isinstance(got.get("curiosity"), Mapping) else {}
            title = str(named.get("question") or title)
        if chosen in goals_engine.PROJECT_CHOICES:
            return self._project(chosen, got, title, now, topic_key=topic_key)
        try:
            made = goals_engine.create_enrichment(
                self.store, choice=chosen, title=title, why=str(got.get("why") or ""),
                plan=list(got.get("plan") or ()), now=now, topic_key=topic_key,
                thought=str(got.get("thought") or ""),
                #: BRIEF 372: the steps the model marked as reading.
                reads=list(got.get("reads") or ()))
        except Exception as exc:  # noqa: BLE001 - a goal never costs the tick
            log.warning("activities: the goal was not written", exc_info=True)
            made, err = None, f"{type(exc).__name__}: {exc}"
        else:
            err = "the goal could not be written"
        if made is None:
            return f"{chosen} declined: {err}", f"{chosen} declined: {err}"
        return (f"set out to {chosen}: {made['title']} "
                f"(a goal of {len(made['plan'])} steps)"), None

    def _project(self, chosen: str, got: Mapping[str, Any], title: str,
                 now: float, *, topic_key: str = "") -> tuple[str, str | None]:
        """BRIEF 916 (b): make, research or go deeper MINTS A PROJECT, so
        restlessness leads to work with stages: ONE offer of its own
        (`goals.take_project`, origin self): minted with its page, or an
        ordinary goal of its own on the subject taken up; 386's friction
        decides when its plan call runs. Reflect stays 370's goal."""
        from mind import goals as goals_engine

        plan = [str(p) for p in (got.get("plan") or ()) if str(p).strip()]
        #: The first step, the read mark off it (`relief.split_reads`).
        first = (relief_engine.split_reads(plan, chosen)[0] or [""])[0] if plan else ""
        #: Research names its topic; go deeper's title is the question itself.
        subject = str(got.get("topic") or "") if chosen == relief_engine.RESEARCH else ""
        try:
            offer = goals_engine.take_project(
                self.store, [{"title": title, "subject": subject or title,
                              "motivation": str(got.get("why") or ""),
                              "next_step": first,
                              "topic_key": topic_key}],
                {}, now=now, by=f"enrichment:{chosen}")
        except Exception as exc:  # noqa: BLE001 - a project never costs the tick
            log.warning("activities: the project was not offered", exc_info=True)
            offer = {"status": goals_engine.OFFER_REFUSED,
                     "why": f"{type(exc).__name__}: {exc}"}
        status = str(offer.get("status") or "")
        if status not in (goals_engine.OFFER_MINTED, goals_engine.OFFER_PROMOTED):
            why_not = f"{chosen} declined: {offer.get('why') or 'no project was written'}"
            return why_not, why_not
        starts = "its plan next" if offer.get("plan") else "held by the friction"
        took = "took up" if status == goals_engine.OFFER_PROMOTED else "set out to"
        return f"{took} {chosen}: {title} (a project; {starts})", None

    def _step(self, goal: Mapping[str, Any], now: float) -> tuple[str, str | None]:
        """ONE step of the open goal, beside the tick, inside its refractory."""
        from mind import goals as goals_engine

        jobs = self._reflective()
        if jobs is None:
            why_not = "the goal's step declined: no reflective faculties"
            return why_not, why_not
        if self._step_owed is not None or (
                self._stepping is not None and not self._stepping.done()):
            why_not = "the goal's step declined: a step is already in flight"
            return why_not, why_not
        due, why_not, left = jobs.goal_step_due(now)
        if not due:
            why = f"the goal's step declined: {why_not}" + (
                f" ({left:.0f} s)" if left else "")
            return why, why
        #: BRIEF 908: owed, and started on the loop (`_start_owed_step`).
        self._step_owed = str(goal.get("id") or "")
        done = len(goal.get("steps") or ())
        reads = done in {int(i) for i in (goal.get(goals_engine.READS_FIELD) or ())}
        return (f"working on {goal.get('title')} (step {done + 1} of "
                f"{len(goal.get('plan') or ())}; {goals_engine.STEP_NAME}"
                + ("; reading" if reads else "") + ")"), None

    def _bid(self, subject: str, why: str, now: float) -> str | None:
        """ONE agenda item of origin `relief`, through the agenda's own writer.

        Returns the item's `agenda_ref`, or None when nothing was written. The
        lifecycle row is `agenda.log_lifecycle`'s, written only for a NEW item
        (an upsert of the same bid is not a creation).
        """
        from mind import agenda as agenda_engine

        #: 364: through the agenda's one out-of-`collect` writer, which
        #: `mind.say`'s want goes through as well.
        ref, _created = agenda_engine.offer(
            self.store, relief_engine.agenda_item(subject, why=why), now=now)
        return ref

    def _converse(self, got: Mapping[str, Any], now: float) -> tuple[str, str | None]:
        """`converse`: A BID ONLY. One agenda item; no speech, no `turns` row.

        The inner voice never speaks and never acts by itself (decision 83,
        the inner-voice ruling of 2026-10-14): what it wants to talk about is
        offered to the one social decider, which raises it or does not.
        """
        topic = str(got.get("topic") or "").strip()
        try:
            ref = self._bid(topic, topic, now)
        except Exception as exc:  # noqa: BLE001 - a bid never costs the tick
            log.warning("activities: the relief bid was not written", exc_info=True)
            ref, err = None, f"{type(exc).__name__}: {exc}"
        else:
            err = "the agenda could not be written"
        if ref is None:
            return f"converse declined: {err}", f"converse declined: {err}"
        return f"offered a bid to the agenda ({ref})", None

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
            #: BRIEF 929: which clause left music out of the last tick's
            #: choice, the same dict the row carries; None when on offer.
            "music_closed": self._music_closed,
            #: 344: the deliberation's six numbers. `refused` counts every
            #: deliberation with no usable answer -- no answer, a timeout, a
            #: tier that did not answer, an answer naming nothing -- and is
            #: never folded into `chose_other`, which is a choice.
            #: 351: `play_refused` counts a deliberation that CHOSE music whose
            #: play the library or the core refused -- apart from `refused`,
            #: which is "no usable answer", so a refused play never reads as
            #: an unreachable model. It is inside `chose_music`, not beside it.
            "relief": dict(self.relief),
            #: 354: one counter per choice, beside `relief` (whose seven keys
            #: 344 pins): chose, acted, declined -- and `not_offered`.
            "relief_choices": {
                "by_choice": {c: dict(v) for c, v in
                              self.relief_choices["by_choice"].items()},
                "not_offered": self.relief_choices["not_offered"],
            },
            "counters": dict(self.counters),
        }


__all__ = [
    "ACTIVITIES",
    "AVAILABLE",
    "DAMP_FLOOR",
    "DAMP_RECOVER_S",
    "DOZE",
    "EVENT_START",
    "EVENT_MADE",
    "EVENT_PLAY_REFUSED",
    "EVENT_RELIEF",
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
    "REASON_PLAY_REFUSED",
    "REASON_REST",
    "REACH",
    "RELIEF_DOERS",
    "REMEMBER_FACULTIES",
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
    "music_candidates",
    "music_refusal",
    "music_unavailable_why",
    "music_closed",
    "CLAUSE_NAMES",
    "pressure_of",
    "restless_reach",
    "take_readings",
    "window_end",
    "zone_from_env",
    "zone_quiet",
]
