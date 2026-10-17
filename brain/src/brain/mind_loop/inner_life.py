"""THE INNER LIFE: one faculty that mulls between turns and writes into the robot.

Ryan, RYAN-DECISIONS 71, verbatim: *"I would like it to be analyzing what it's
seeing, events, looking up information, and coming up with ideas for future
conversation or that influence its own personality."* Four verbs, and this
module is one job that does all four: a turn on the robot's own hidden session
with the full tool list, whose output is EFFECTS the mind applies
deterministically -- a feeling, a note, a memory, a question, an idea for
later, a step.

**IT NEVER SPEAKS AND NEVER MOVES THE BODY.** What it wants to say becomes an
agenda item and the moment (personality.md 3.5) decides when, if ever. That is
not politeness: a faculty that could both decide to speak and decide when
would be the whole social layer in one unreviewed place.

**WHAT MAKES THE FIREWALL MECHANICAL** (personality.md section 8): the model
READS with tools and WRITES only through the grammar. Nothing it can call
writes to the store -- the write happens here, in `apply_effects`, from lines
this module parsed, each checked against the vocabulary that owns it. A
hallucinated `FEEL ecstatic 9.9` is a dropped line and a counter, not a mood.

**WHY IT REPLACES THE RETIRED CHAIN RATHER THAN RESTORING IT** (173): the
appraise -> propose -> deliver chain's purpose was that the robot thought
between turns. 173 retired it as a side effect of the social-moment switch and
nobody saw what was lost until Ryan asked. This is that purpose with one job
instead of three, and it reuses the parts that were good: the hidden session,
the effects grammar and its parser, `apply_self_effects`' discipline of
applying at parse time.

THE PASS HAPPENS BECAUSE OF AN EVENT, NEVER BECAUSE OF THE CLOCK. Four
triggers, each a row this module reads, each named on the pass's row. The job
itself ticks (`POLL_S`) and almost always does nothing: a tick with no trigger
makes no model call, writes no row and costs one state read. **That is a
deviation from brief 181 step 1, which asked for a job armed by four events**,
and the reason is in `choose_trigger`'s docstring.
"""

from __future__ import annotations

import json as _json
import logging
import time
from dataclasses import dataclass, field
from typing import Any

from mind.common import DEFAULT_TZ, append_ledger, read_state, write_state

from . import deliver, route_effects

log = logging.getLogger("brain.mind_loop.inner_life")

JOB = "mind_inner_life"
WRITER = "mind.inner_life"
#: `state.mind.inner_life`: the trigger cursors and nothing else. It is a
#: keyed row, so it answers "what has this faculty already seen" and never
#: "how often has it run" -- that question goes to the ledger, below, because
#: a `state.*` row cannot be re-read once its next writer has been (CLAUDE.md's
#: destructive-source rule).
STATE = "mind.inner_life"
#: The ledger row: `source='route'`, `event='mind.inner_life'`. One per PASS,
#: never per tick.
#:
#: **`source` IS A CHECK CONSTRAINT AND `inner_life` IS NOT IN IT.**
#: `schema.sql:157` closes the column to twenty-six values and the first draft
#: of this module wrote `'mind'`, which fails with `IntegrityError: CHECK
#: constraint failed` on EVERY pass -- caught by the end-to-end test, not by
#: reading, which is CLAUDE.md's rule ("a column's CHECK constraint is read
#: before a writer admits a new value") paid rather than obeyed.
#:
#: A source of its own would be migration 0022, byte for byte 0018's method: a
#: full copy of `ledger` plus an FTS rebuild in one transaction with the brain
#: stopped. gx10-1's ledger is **1.6 million rows** (measured 2026-10-14), so
#: that is minutes of the robot being down for one row type, and it is a
#: schema change on his live store -- the planning session's call, and named
#: in results 181 as the alternative with its cost rather than taken here.
#:
#: `route` is the MIND LOOP's own lane in that vocabulary and this row is the
#: mind deciding to think, so the kind is right. The row is found by one
#: indexed query -- `source='route' AND json_extract(json,'$.event')=
#: 'mind.inner_life'`, which is migration 0016's expression index exactly --
#: and the `writer` column says `mind.inner_life` besides.
LEDGER_SOURCE = "route"
LEDGER_EVENT = "mind.inner_life"
#: **A SECOND EVENT NAME, FOR THE ARMING AND NOT THE PASS** (task 220 step 2a).
#: Its own name rather than a `kind` key on `LEDGER_EVENT`, for 197's reason:
#: `_cap_cleared` filed an episode's end under the quiet trigger's name and
#: every count of that trigger was wrong for 33 rows. An arming is not a pass
#: and a census of passes must not have to subtract these.
#:
#: **ARRIVING, NOT MOVED**: no row before 220's publish carries this name, so a
#: window spanning that restart branches on key PRESENCE and never on 0 -- the
#: `tts_trace` rule this file already applies to `TOOL_LOOP_*`.
ARMED_EVENT = "mind.inner_life.armed"
#: The reason an ended pass is refused when the conversation it would reflect
#: on holds none of his turns (task 220 step 2b). A WORD and not a sentence,
#: so a census groups; `BLOCK_KINDS` went with 202's doors and this is not a
#: door, it is the trigger's own precondition read at the moment it is spent.
DECLINE_NO_TURN_OF_HIS = "no_turn_of_his"
#: What every row, moment and curiosity this faculty writes is tagged with, so
#: becoming can tell its notes from the lived ground (personality.md 7.3) and
#: a census can find them.
SOURCE = "inner_life"
#: The four tags this faculty's moments carry, as `mind.residents` declares
#: them -- imported, never typed here, because that module is where the
#: nightly pass's firewall reads them (`REFLECTIVE_SOURCES`).
MOMENT_SOURCES = (SOURCE, f"{SOURCE}_reflect", f"{SOURCE}_remember", f"{SOURCE}_goal")

TRIGGER_ENDED = "conversation_ended"
TRIGGER_BRIEFING = "briefing"
TRIGGER_QUIET = "quiet_pressure"
#: **THE CAP'S OWN NAME, BECAUSE IT WAS BORROWING THE QUIET TRIGGER'S** (197).
#: `_cap_cleared` filed its row as `Trigger(TRIGGER_QUIET, "the cap cleared")`,
#: so the trigger-by-why cross-tab was 1:1 over all 33 rows --
#: `quiet_pressure` <-> `'the cap cleared'` -- while the REAL quiet why
#: (`restless %.2f and quiet`, below) had ZERO rows. Every count that ever read
#: those 33 as the quiet trigger firing was counting cap bookkeeping, and the
#: trigger that has never fired looked like the busiest one after
#: `conversation_ended`.
#:
#: It is not in `TRIGGERS`: this is not something that can fire, it is the
#: record of an episode ending. A name in the trigger table would be the same
#: confusion one layer up.
#:
#: **ITS WRITER LEFT IN 202 AND THE SPELLING STAYS, which is `TRIGGER_SCENE`'s
#: rule below applied to a second name.** `_cap_cleared` and `PASSES_PER_HOUR`
#: are gone with the doors (RYAN-DECISIONS 83), so nothing writes this any
#: more -- but `ledger` is never pruned (contract rule 2) and his store
#: carries 33 of these rows plus every `capped` row behind them, which the
#: console still renders. A census of past passes needs the spelling, and
#: `brain/console/mind_views.py`'s excluded set keys on it. A constant kept
#: for the rows is not the declared-and-unwired fault; a constant kept for
#: rows that do not exist would be, which is why `TRIGGER_BLOCK_CLEARED` --
#: added four hours earlier in `e50f612a`, never published, and so carried by
#: NO row anywhere -- is not here beside it.
TRIGGER_CAP_CLEARED = "cap_cleared"

#: **`scene_change` IS DISABLED, 2026-10-15, RYAN-DECISIONS 75: "yes disable
#: it".** It is kept as a name because the row history carries it and a census
#: of past passes still needs the spelling; it is NOT in `TRIGGERS` and nothing
#: arms it.
#:
#: THE REASON IS THAT IT WAS READING MINTING AS NOVELTY. Its arming row was
#: `armed[TRIGGER_SCENE] = r.newest_object_id` against a cursor -- a new object
#: ID meant "something new is in the room". Task 151 measured what an object ID
#: actually is on this robot: 78,967 durable `obj:` rows for 30 labels, because
#: the tracker forgets an object after 22.8 s while the median re-detection is
#: 57.59 s, so a fresh key is minted on more than half of re-detections. The
#: trigger fired on the same kettle arriving for the ninth time under its ninth
#: name. On gx10-1's first live hour it was 9 of 13 rows, the dominant trigger,
#: and every one of them was a mint rather than an arrival.
#:
#: THE RETURN PATH IS RYAN'S OWN AND IS NOT "fix the object IDs" (Ryan,
#: 2026-10-15: "the old design relied on a novelty score from SEV events"). When
#: this comes back it is armed by SEV NOVELTY ABOVE A FLOOR and never by
#: `object.enter`, so it does not depend on object identity being stable at all.
#: The specific question that has to be answered first: WHICH SEV field carries
#: novelty today, and what is its distribution on a quiet hour -- because a
#: floor chosen without that is the `effective_salience` fault again, a value
#: compared against a scale nobody measured.
TRIGGER_SCENE = "scene_change"

#: The order is the PRIORITY order when two are due in one tick, and it is
#: deliberate: what just happened in the room outranks what it read, which
#: outranks having nothing to do.
TRIGGERS = (TRIGGER_ENDED, TRIGGER_BRIEFING, TRIGGER_QUIET)

#: How often the tick asks whether a trigger is due. Not a cadence for passes:
#: six passes an hour is the cap and the triggers are what spend it.
POLL_S = 60

#: **THE DOOR THAT WAS HERE IS NOW A DAMPER IN THE GATE** (task 202 step 2,
#: RYAN-DECISIONS 85). `MIN_SINCE_HIS_TURN_S = 120.0` refused a pass outright
#: inside two minutes of his last turn, whatever the robot wanted. Its reason
#: was good -- a turn of his landing inside a pass pays about +1,230 ms of
#: TTFT (results 106) -- and a hard door was the wrong instrument for it: 83
#: says "no hard counters or timers, only triggers and pressure up or down on
#: needs". The replacing term is `moment.W_HIS_TURN` (22.0, fading linearly to
#: nothing by `moment.HIS_TURN_FADE_S` 120.0), applied by `Gate._dampers` to
#: EVERY want rather than by this faculty to its own. `since_his_turn_s` below
#: stays, because it is the reader that damper uses -- the door is gone, the
#: reading is not.

#: **THE FOUR DOORS THAT LEFT (task 202 step 2), each with the term that
#: replaced it.** RYAN-DECISIONS 83: "There should be no hard gate on inner
#: life. ... No hard counters or timers, only triggers and pressure up or down
#: on needs." All four were refusals this faculty took on its own, and the one
#: gate that prices every other want now prices this one:
#:
#:   `QUIET_FLOOR` 0.6       -> THE VALUE. The want IS the stimulation need's
#:                              level, converted by `drives.VALUE_PER_RESTLESS`
#:                              into the gate's units. A floor on the level is
#:                              a step function where the gate wants a slope.
#:   `QUIET_MIN_GAP_S` 1800  -> THE DISCHARGE plus `acted_this_episode`. A
#:                              completed pass moves `last_engaged_at`, so the
#:                              ramp restarts and the want is small again; and
#:                              the gate refuses a second act for the same
#:                              `(subject, rung, episode)`. NOT `W_RECENCY`,
#:                              which the brief named: that weight is in
#:                              `mind.gate.dampers`, whose one caller is
#:                              `mind/route.py:254`, and the social gate does
#:                              not apply it (measured 2026-10-16).
#:   `PASSES_PER_HOUR` 6     -> THE COST (11.0) plus the discharge. A pass is
#:                              expensive and meeting the need makes the next
#:                              one cheaper to refuse; a counter said "six" for
#:                              a reason nobody could state.
#:   `IDEAS_PER_DAY` 8       -> THE COST plus the agenda's own shelf life
#:                              (`IDEA_SHELF_LIFE_S`, six hours). An idea for
#:                              conversation that nobody raised by this evening
#:                              expires; counting them was a second expiry with
#:                              a different clock.
#:
#: `MIN_SINCE_HIS_TURN_S` is the fifth and left in the same task, as
#: `moment.W_HIS_TURN`; its note is beside `since_his_turn_s` below.
#: At most K tool calls in one pass. Four is two searches and two reads, or a
#: look and a memory search and a fetch: enough to ground an answer, short of
#: a research session on an engine that serves his voice. It is the engine's
#: own `max_tool_iterations` (8) halved, and it is a CEILING the prompt states
#: rather than a budget the model is asked to manage.
MAX_TOOL_CALLS = 4

#: An idea's shelf life: six hours. An idea for conversation that has not been
#: raised by this evening is not an idea about today any more.
IDEA_SHELF_LIFE_S = 6 * 3600.0

#: The pass's own deadline. `deliver.WAKE_TIMEOUT_S` is the proposer's and is
#: shorter; a pass with four tool calls in it needs room for them.
PASS_TIMEOUT_S = 120.0

#: **THE TERMINALS THAT COUNT AS A PASS HAVING HAPPENED** (202 step 3). The
#: discharge moves the engagement anchor the restless ramp reads, so it must
#: fire on a pass the robot actually took and on nothing else.
#:
#: `FINAL` is the pass. `SILENT` is a pass that thought and wrote nothing,
#: which still spent the engine time and still met the need -- the row already
#: treats silence as an outcome rather than an absence. `ABORTED` and `ERROR`
#: are not passes: 198's `TierUnavailable` lands in `ERROR`, and results 198
#: measured what the other reading costs -- four receipt windows consumed all
#: six of the faculty's hourly passes on connection refusals while the record
#: said the outages cost nothing. A timeout leaves a NON-terminal state here
#: and so discharges nothing either, which is the same judgement.
DISCHARGING_STATES = ("FINAL", "SILENT")


#: **THE FRAME IS A CONSTANT HERE AND NOT A FILE IN `prompts/`**, which brief
#: 181 step 2 asked for. `prompts/` is the BOOTSTRAP: `load_bootstrap` reads it
#: once at brain boot into the system prompt EVERY turn carries, so a file
#: there would put the inner life's instructions in front of Ryan's turns too.
#: A per-turn frame travels on `system_context`, which is what
#: `deliver.proposer_turn` does with `IV_PROPOSER_FRAME`. Recorded in results
#: 181 as a deviation with this reason.
def _moments() -> str:
    """The agenda's own moment vocabulary, for the frame.

    **THE MODEL CANNOT GUESS A CLOSED SET IT HAS NOT BEEN SHOWN**, and the
    first version of the frame asked for `IDEA <subject> | <moment>` without
    saying which moments exist. Every idea it wrote would have been dropped by
    `apply_effects`' vocabulary check -- a faculty that looked like it was
    working, writing feelings and notes, and silently producing no ideas at
    all, which is the half of decision 71 Ryan named last ("ideas for future
    conversation"). Found by the test that asserted every grammar line lands.

    Read from `mind.agenda.MOMENTS` and never typed, so a sixth moment reaches
    the prompt the day it reaches the enum.
    """
    from mind.agenda import MOMENTS

    return ", ".join(MOMENTS)


FRAME = (
    "You are the robot's inner life: the thinking it does between "
    "conversations, for itself. Nobody is waiting and nobody will hear this. "
    "You cannot speak and you cannot move -- what you want to say becomes an "
    "idea for later, and your foreground self decides if and when.\n"
    "USE YOUR TOOLS before you conclude anything: search your memory, look if "
    "it is about what you are seeing, and search or fetch the web if it is "
    "something you could find out. Never say you looked something up unless "
    "you did it this turn. At most "
    f"{MAX_TOOL_CALLS} tool calls.\n"
    "Then write any of these lines, one per line, and nothing else that "
    "matters:\n"
    "  FEEL <tag> <0-1>          how this leaves you feeling\n"
    "  NOTE <text>               a moment worth keeping\n"
    "  REFLECT <text>            a private reflection\n"
    "  REMEMBER <text>           a fact to keep\n"
    "  WONDER <question>         something you want to find out\n"
    "  IDEA <subject> | <moment> something to raise later, and when it fits\n"
    f"      the moments are: {_moments()}\n"
    "  RESOLVE <curiosity> | <source>   a question you answered, WITH where\n"
    "A RESOLVE without a source is discarded: say where you found it or do "
    "not claim it. If there is nothing worth writing, write nothing.\n"
    #: TASK 186, AND IT IS A WORDING FIX WITH A MEASUREMENT BEHIND IT. The
    #: first six live passes produced feelings, notes and reflections and
    #: ZERO ideas -- the half of Ryan's decision 71 named last ("coming up
    #: with ideas for future conversation"). The frame listed IDEA among
    #: seven options and the trigger's own line said only "think about what
    #: was said", so nothing ever asked for one. This asks, in his words,
    #: without telling it to invent one.
    "Of these, the IDEA line is the one that reaches the person: it is how "
    "something you thought about becomes something you might raise later. "
    "If anything here is worth returning to in conversation, write it as an "
    "IDEA. If nothing is, do not.\n"
    #: TASK 214, AND IT IS THE CONTRADICTION THE PASS ITSELF NOTICED. The frame
    #: says the robot cannot speak or move, and the shared prompt head (decision
    #: 70: the pass carries his prefix) plus the pass's own past replies carry
    #: the SPEAKING persona's tag grammar -- so the model found its instructions
    #: and its history disagreeing and spent the pass on that. `malformed_effects`
    #: already counts stray lines; this says which lines are stray. One line, no
    #: other wording change.
    "The lines above are the whole of your output: the speaking self's tags "
    "([EMOTION:...], [LOOK:...]) belong to a turn somebody hears and never to "
    "a pass."
)


# --------------------------------------------------------------- the readings


@dataclass(frozen=True)
class Readings:
    """What the triggers are decided from, taken once per tick.

    A frozen record of readings, so `choose_trigger` is a pure function of
    them and every trigger can be driven true and false with no store, no loop
    and no clock -- `social/scene.py`'s shape, for its reason.
    """

    scene_ended: bool = False
    #: The scene row's OWN `ts` (an ISO string, `scene.scene_row`'s field),
    #: never `state.updated_at`: a state row's `updated_at` is the last WRITE
    #: and the scene writes every tick, so an edge taken from it fires for
    #: ever. Compared as a string because one writer formats it.
    scene_ts: str = ""
    newest_object_id: int | None = None
    briefing_at: str = ""
    #: The stimulation need's level. No longer a TRIGGER term (202 removed
    #: `QUIET_FLOOR`): it is read here only for the quiet pass's `why`, and
    #: the number that decides anything is the candidate's value in
    #: `MomentTask._mull_candidates`.
    restless: float = 0.0
    #: Seconds since HIS last turn, or None when he has never spoken on this
    #: store. **FILLED, and that is not a formality**: a field a reading
    #: never writes is a guard that can never fire, which is the shape of
    #: every blind instrument in this repo's record.
    since_his_turn_s: float | None = None
    #: **THE FOUR CLAUSES BEHIND `scene_ended`, CARRIED SO THE ARMING ROW CAN
    #: SAY WHICH ONE MOVED** (task 220, the amendment's step 2a). gx10-1's read
    #: of the six passes of 2026-10-17 could not say which clause produced the
    #: FALSE half of each edge, because nothing persisted it and the scene is a
    #: state row rewritten every tick. These are `scene.conversation_block`'s
    #: own numbers and booleans, read unchanged off the row; no text, and
    #: `since_last_turn_end_s` is a duration and not a stamp of his.
    #:
    #: `None` on each is "the scene row did not carry it", which is a different
    #: reading from a zero and is written as such.
    scene_runs_in_flight: int | None = None
    scene_speaking: bool | None = None
    scene_onset_busy: bool | None = None
    scene_since_turn_s: float | None = None


@dataclass(frozen=True)
class Trigger:
    kind: str
    why: str
    observation: str
    cursor: dict[str, Any] = field(default_factory=dict)


def arm(r: Readings, cursor: dict[str, Any], *, now: float) -> tuple[dict[str, Any], bool]:
    """Fold this tick's readings into the cursor. Returns `(cursor, changed)`.

    **THE SCENE'S `ended` IS A LEVEL AND THE FIRST VERSION TREATED ITS STAMP
    AS AN EDGE.** `scene_row` rewrites `ts` every tick, so "the row is newer
    than my cursor AND ended is true" was true on every tick for as long as
    the conversation stayed ended -- and live on 2026-10-15 the inner life
    spent its whole hourly budget, six passes in five minutes, on ONE
    conversation ending. The comment above the cursor correctly warned off
    `updated_at` and then used a field with the same defect.

    So a level is armed on its TRANSITION, false -> true, and the level is
    remembered every tick. Two separate pieces of state and both are needed:

    * `levels` is what the world looks like now, written on every tick, so a
      flag that stays true cannot re-arm;
    * `armed` is what has happened and not yet been thought about, which
      SURVIVES a block or a cap. Recording the level alone would lose an
      event the robot was too busy to think about, which is the opposite
      failure and just as silent.

    The value edges (a new `object.enter` id, a new `fetched_at`) need no
    level: the value itself only changes when the event happens.
    """
    levels = dict(cursor.get("levels") or {})
    armed = dict(cursor.get("armed") or {})
    seen = dict(cursor.get("seen") or {})
    changed = False

    was_ended = bool(levels.get("ended"))
    if r.scene_ended != was_ended:
        levels["ended"] = r.scene_ended
        changed = True
        if r.scene_ended and not was_ended:
            armed[TRIGGER_ENDED] = r.scene_ts or True

    #: THE `scene_change` ARMING ROW, KEPT AS A COMMENT AND NOT DELETED
    #: (RYAN-DECISIONS 75, 2026-10-15). It read:
    #:
    #:     if r.newest_object_id is not None and \
    #:             int(seen.get("object_id") or 0) < r.newest_object_id:
    #:         armed[TRIGGER_SCENE] = r.newest_object_id
    #:         seen["object_id"] = r.newest_object_id
    #:         changed = True
    #:
    #: `newest_object_id` is still READ into `Readings` and still published, so
    #: the quantity stays measurable while the trigger is off; what is gone is
    #: the arming. A return goes through SEV novelty above a floor, never this
    #: cursor -- see the TRIGGER_SCENE block above for the question that must be
    #: answered before a floor is chosen.

    if r.briefing_at and str(seen.get("briefing_at") or "") < r.briefing_at:
        armed[TRIGGER_BRIEFING] = r.briefing_at
        seen["briefing_at"] = r.briefing_at
        changed = True

    return ({"levels": levels, "armed": armed, "seen": seen}, changed)


def choose_trigger(r: Readings, cursor: dict[str, Any], *, now: float) -> Trigger | None:
    """Which trigger is due, or None. PURE.

    **WHY A POLL AND NOT FOUR ARMING CALL SITES** (brief 181 step 1 asked for
    an armed job). Arming from the events would put a `schedule_in` inside the
    scene task, the perception tick, the briefing integration and the drives
    tick -- four modules that know nothing about this faculty, each needing
    its own test, and each a place where a later edit silently stops arming
    it. `Gate.decide` had no production caller for a fortnight for exactly
    that reason. Here the trigger logic is one pure function with one fixture
    per trigger, and the pass still happens because of an event: a tick with
    no trigger makes no model call and writes no row. The cost is 1,440 state
    reads a day, which is what `mind_presence` does every second.

    EVERY TRIGGER IS AN EDGE, against a cursor this faculty keeps. A level
    trigger ("the scene says ended") would fire on every tick for as long as
    the conversation stayed ended, which is all night.
    """
    armed = dict(cursor.get("armed") or {})
    if armed.get(TRIGGER_ENDED):
        return Trigger(
            TRIGGER_ENDED,
            "the conversation ended",
            "The conversation just ended. Think about what was said, and "
            "whether any of it is worth returning to later.",
        )
    #: No `TRIGGER_SCENE` branch: nothing arms it (RYAN-DECISIONS 75). A stale
    #: cursor from before the disabling can still CARRY `armed[scene_change]`
    #: -- the key is not swept, because sweeping it would lose the record of
    #: what the faculty was doing -- and this function must not fire on it,
    #: which is what `test_A_STALE_ARMED_SCENE_KEY_DOES_NOT_FIRE` drives.
    if armed.get(TRIGGER_BRIEFING):
        return Trigger(
            TRIGGER_BRIEFING,
            "the briefing filled",
            "The briefing has new items. Read them for anything worth thinking about.",
        )
    #: **NO QUIET BRANCH ANY MORE** (202 step 2). It tested `restless >=
    #: QUIET_FLOOR` and `now - last_pass_at >= QUIET_MIN_GAP_S`, and both are
    #: gone: the level IS the want's value and the gap IS the discharge. What
    #: is left here answers only "is there an EVENT to think about", and
    #: `InnerLife.mull` falls back to `quiet_trigger` when there is not --
    #: because by the time it runs the gate has already decided the pass is
    #: worth taking, and the only thing left to choose is what it is about.
    return None


#: The observation a pass starts from when nothing is armed. A CONSTANT because
#: two callers need it: `choose_trigger`'s quiet branch and `InnerLife.mull`,
#: which the social gate reaches when it has afforded a mull and no event is
#: pending. Two spellings of the robot's own prompt would be two faculties.
QUIET_OBSERVATION = (
    "It is quiet. Pick one of your open questions and find something out."
)


def quiet_trigger(restless: float) -> Trigger:
    """The quiet pass's trigger, built in one place (202)."""
    return Trigger(TRIGGER_QUIET, f"restless {restless:.2f} and quiet",
                   QUIET_OBSERVATION, {})


def take_readings(store: Any, now: float, *, scene_key: str = "social.scene") -> Readings:
    """The four sources, read in one call. Never raises."""
    scene = _state(store, scene_key) or {}
    #: **`ended` IS INSIDE `conversation`, NOT AT THE TOP LEVEL**
    #: (`scene.scene_row` puts `conversation_block`'s dict there). The first
    #: version of this reader asked for `scene["ended"]` and would have read
    #: False for ever -- the reader-invents-the-shape fault, caught by
    #: building the fixture with the writer instead of by hand, which is the
    #: whole of task 112's lesson.
    conversation = scene.get("conversation")
    conversation = conversation if isinstance(conversation, dict) else {}
    drives = _state(store, "mind.drives", prefixed=True) or {}
    levels = dict(drives.get("levels") or {})
    summary = _state(store, "briefing.summary") or {}
    return Readings(
        scene_ended=bool(conversation.get("ended")),
        scene_ts=str(scene.get("ts") or ""),
        scene_runs_in_flight=_int_or_none(conversation.get("runs_in_flight")),
        scene_speaking=_bool_or_none(conversation.get("speaking")),
        scene_onset_busy=_bool_or_none(conversation.get("onset_busy")),
        scene_since_turn_s=_float_or_none(conversation.get("since_last_turn_end_s")),
        newest_object_id=_newest_object_id(store),
        briefing_at=str(summary.get("fetched_at") or summary.get("at") or ""),
        restless=_float(levels.get("restless")) or 0.0,
        since_his_turn_s=since_his_turn_s(store, now=now),
    )


def since_his_turn_s(store: Any, *, now: float) -> float | None:
    """Seconds since HIS last turn, or None if he has never spoken.

    **`role='user'` IS NOT HIS TURN**, which is why the sources come from
    `row_keys.HIS_TURN_SOURCES` and are not typed here: the social layer
    writes `role='user'` rows with `source='social'`, and a reader that took
    them for his would let the robot's own remark hold this faculty off for
    two minutes. The quiet gate's clause 5 paid exactly this fault on
    2026-10-13, reading his quiet as 255 s when his last voice turn was 71
    minutes old.

    None on an unreadable store, and None is NOT "he has not spoken": the
    caller treats None as no constraint, which is the permissive direction
    and matches the behaviour of a faculty that had no such guard at all. The
    restrictive reading would let an unreadable `turns` table silence the
    inner life for ever, which is a worse failure than a pass too early.
    """
    from ..row_keys import HIS_TURN_SOURCES, TURN_ROLE_HIS

    marks = ",".join("?" for _ in HIS_TURN_SOURCES)
    try:
        found = store._conn.execute(
            f"SELECT ts FROM turns WHERE role = ? AND source IN ({marks}) "
            "ORDER BY id DESC LIMIT 1",
            (TURN_ROLE_HIS, *HIS_TURN_SOURCES),
        ).fetchone()
    except Exception:  # noqa: BLE001 - a reading never costs a tick
        log.warning("inner_life: his last turn could not be read", exc_info=True)
        return None
    if not found or not found[0]:
        return None
    stamp = _epoch(str(found[0]))
    return None if stamp is None else max(0.0, now - stamp)


def _epoch(ts: str) -> float | None:
    """`turns.ts` (ISO, with or without a trailing Z) to epoch seconds."""
    import datetime as _dt

    try:
        parsed = _dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=_dt.UTC)
    return parsed.timestamp()



def _float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _state(store: Any, key: str, *, prefixed: bool = False) -> dict[str, Any] | None:
    """One state row, by its literal key or through the mind's prefix."""
    try:
        if prefixed:
            return read_state(store, key)
        row = store.get("state", key)
    except Exception:  # noqa: BLE001 - a reading never costs a tick
        return None
    if not row:
        return None
    raw = row.get("json") if isinstance(row, dict) else None
    if isinstance(raw, str):
        try:
            raw = _json.loads(raw)
        except ValueError:
            return None
    return raw if isinstance(raw, dict) else None


def _newest_object_id(store: Any) -> int | None:
    """The newest `object.enter` row's id, or None.

    The ID and not a stamp, because an id is monotone and a stamp is a string
    two writers can format differently; the cursor compares like with like.
    """
    try:
        found = store._conn.execute(
            "SELECT id FROM ledger WHERE source = ? "
            "AND json_extract(json, '$.event') = ? ORDER BY id DESC LIMIT 1",
            ("perception", "object.enter"),
        ).fetchone()
    except Exception:  # noqa: BLE001 - an unreadable ledger is not a trigger
        return None
    if not found:
        return None
    return int(found[0])


# ------------------------------------------------------------- the budgets


def _rows_since_sql(cutoff: float, *, limit: int = 500,
                    needs_run_id: bool = False) -> tuple[str, tuple[Any, ...]]:
    """The statement `_rows_since` runs, built once so a test can PLAN IT.

    Separated from the execution for one reason: a query plan read from a
    shorter hand-written select is a plan nobody gets. The 2026-09-26 index
    finding and the 2026-10-14 `json LIKE` finding were both about the plan
    and not the value, and in both cases a simplified stand-in read
    differently from the application's own SQL.
    """
    clauses = ["source = ?", "json_extract(json, '$.event') = ?",
               "CAST(json_extract(json, '$.at') AS REAL) >= ?"]
    params: list[Any] = [LEDGER_SOURCE, LEDGER_EVENT, float(cutoff)]
    if needs_run_id:
        clauses.append("json_extract(json, '$.run_id') IS NOT NULL")
    params.append(int(limit))
    return (f"SELECT json FROM ledger WHERE {' AND '.join(clauses)} "
            "ORDER BY id DESC LIMIT ?", tuple(params))


def _rows_since(store: Any, cutoff: float, *, limit: int = 500,
                where: Any = None, needs_run_id: bool = False) -> list[dict[str, Any]]:
    """This faculty's own ledger rows newer than `cutoff`, newest first.

    **AGED BY THE PAYLOAD'S OWN `at`, NOT THE `ledger.ts` COLUMN**, which is
    `l4.used_this_hour`'s lesson and its clock-domain crossing: the column is
    stamped by the STORE when the row lands, and the window is computed from
    the clock this job was given. In production they agree to the millisecond
    and under any injected clock they differ by the whole offset, which is why
    a cap read off the column cannot be tested at all.

    **THE WINDOW AND THE PREDICATE ARE IN THE `WHERE`, AHEAD OF THE LIMIT**
    (task 189 step 2; results 186 section 9a found it). Until 189 the SQL took
    the 500 NEWEST rows of this faculty and the window bound and 186's
    `run_id` predicate were applied in Python afterwards, so the limit cut the
    population before either filter could see it. The consequence is not a
    wrong number at the margin: post-186 the faculty writes a `capped` row on
    every refused tick, so on a day when some per-tick row type returns, 500
    rows can be consumed by rows the predicate would have rejected and the
    budget reads ZERO while it is spent. A cap that reads zero when it is
    spent is a cap that is not there.

    THE DIVISION OF LABOUR, because the SQL is a PRE-FILTER and the Python is
    the AUTHORITY, never the other way round:

      * The WINDOW is exact in SQL. `CAST(... AS REAL)` and not a bare
        comparison, because `json_extract` returns whatever type the payload
        carries and in SQLite ANY TEXT COMPARES GREATER THAN ANY INTEGER -- a
        string `at` would pass a numeric bound and be admitted for ever,
        which is the epoch-against-text trap this repo has paid for twice.
        `CAST` matches `_float` exactly on every shape a writer can produce:
        a number stays itself, a numeric string parses, anything else and
        NULL fall below any plausible cutoff.
      * The PREDICATE is CONSERVATIVE in SQL and exact in Python.
        `IS NOT NULL` excludes only an absent or null `run_id`, which the
        Python `bool()` also excludes; `""` and `0` are left for Python. The
        asymmetry is deliberate and in the safe direction: a SQL predicate
        that is too narrow silently DROPS rows the cap must count, and that
        is the failure this whole step exists to remove.

    Both filters still run in Python below. They are not redundant with the
    SQL, they are its check: if the clauses ever disagree the Python answer
    wins and the only cost is a row read and discarded.
    """
    sql, params = _rows_since_sql(cutoff, limit=limit, needs_run_id=needs_run_id)
    found = store._conn.execute(sql, params).fetchall()
    out: list[dict[str, Any]] = []
    for (raw,) in found:
        payload = raw
        if isinstance(payload, str):
            try:
                payload = _json.loads(payload)
            except ValueError:
                continue
        if not isinstance(payload, dict):
            continue
        at = _float(payload.get("at"))
        if at is None or at < cutoff:
            continue
        if where is not None and not where(payload):
            continue
        out.append(payload)
    return out


#: **`passes_this_hour`, `ideas_today` AND `last_pass_at` LEFT WITH THE DOORS
#: THEY SERVED** (202 step 2). Each existed to feed one counter, and all three
#: were the instrument-that-counts-itself shape in waiting: `passes_this_hour`
#: counted the faculty's OWN capped rows until 186 fixed it, and `last_pass_at`
#: advanced only on rows carrying a `run_id`, which is what made 197's blocked
#: row write once a minute. A budget that counts its own bookkeeping is a
#: budget nobody can read; the gate's cost and the need's discharge do the
#: work now and leave `social.initiate` rows a census can join.


def apply_effects(store: Any, effects: list[dict[str, Any]], *,
                  now: float) -> dict[str, int]:
    """Every parsed line, applied by the MIND. Never by the model.

    The counts are the row's payload and the only record of what a pass did;
    the text goes into the stores that own it (moments, curiosities, the
    agenda) and never into this row.

    **THE VOCABULARIES ARE CHECKED HERE, WHERE THEY LIVE.** `deliver` parses
    the SHAPE of a line; a mood tag is `mind.mood.EMOTION_TAGS` and an agenda
    moment is `mind.agenda.MOMENTS`, so those are imported and asked. A parser
    carrying a copy of either would be two spellings of one list, which is how
    `pcm_sec` happened.
    """
    from mind.agenda import MOMENT_ANY, MOMENTS, Item, add, load, save
    from mind.mood import EMOTION_TAGS

    counts: dict[str, int] = {k: 0 for k in deliver.INNER_LIFE_KINDS}
    counts["dropped"] = 0
    #: TASK 186. **`dropped` AS A BARE NUMBER CANNOT SAY WHY**, and the first
    #: live read wanted exactly that: the sixth pass dropped one line and the
    #: row could only say "1". Each reason is counted by name -- kinds and
    #: counts, never a word of what was written -- so a census can tell a
    #: hallucinated mood tag from an invented moment from a resolution with
    #: no source, which are three different things to fix.
    drops: dict[str, int] = {}

    def drop(reason: str) -> None:
        counts["dropped"] += 1
        drops[reason] = drops.get(reason, 0) + 1
    agenda_state = None
    for effect in effects:
        kind = str(effect.get("kind"))
        text = str(effect.get("text") or "")
        if kind == "FEEL":
            tag = str(effect.get("tag") or "")
            if tag not in EMOTION_TAGS:
                log.info("inner_life: FEEL %r is not an emotion tag", tag)
                drop("feel_unknown_tag")
                continue
            if not route_effects.apply_emotion(
                store, tag, float(effect.get("intensity") or 0.0),
                now=now, nuance=text, source=SOURCE,
            ):
                drop("feel_no_mood_state")
                continue
        elif kind == "NOTE":
            route_effects.mark_moment(store, text[:500], now=now, source=SOURCE)
        elif kind in ("REFLECT", "REMEMBER"):
            route_effects.mark_moment(
                store, text[:1000], now=now, source=f"{SOURCE}_{kind.lower()}",
                significance="normal",
            )
        elif kind == "WONDER":
            if route_effects.note_curiosity(
                store, text[:500], now=now, why=f"{SOURCE}", topic=None
            ) is None:
                drop("wonder_not_written")
                continue
        elif kind == "IDEA":
            #: **AN IDEA WITH AN UNKNOWN MOMENT IS KEPT, NOT DROPPED** (task
            #: 189 step 1, the planning session's ruling, 2026-10-15). The ONLY
            #: refusal left on this line is an idea with no subject.
            #:
            #: WHY IT CHANGED. 186's first live hour wrote three IDEAs and
            #: refused all three, every one for `idea_unknown_moment` -- the
            #: model producing exactly the half of decision 71 Ryan named last
            #: ("coming up with ideas for future conversation") and the parser
            #: throwing it away for the one part of the line it was least able
            #: to get right. An idea's VALUE is its subject; the moment is a
            #: routing hint the agenda can supply itself.
            #:
            #: AND THE FRAME WAS ALREADY NAMING THE SET when those three were
            #: refused -- `_moments()` has been in the frame since 181
            #: (8adced2e, committed 2026-10-15T01:38:42Z, verified at that
            #: blob), four and a half hours before the 06:06-07:00Z hour that
            #: produced them. So "tell the model the vocabulary" was already
            #: done and
            #: did not work, which is the measurement that makes this half of
            #: the repair the load-bearing one rather than a belt beside a
            #: brace. A closed set in a prompt is a request, not a constraint.
            subject = str(effect.get("subject") or "").strip()
            if not subject:
                #: THE ONE REMAINING REFUSAL -- **AND IT IS UNREACHABLE FROM
                #: THE WIRE, RECORDED AS UNTESTED-BY-PRODUCTION RATHER THAN
                #: AS IMPLEMENTED.** `deliver._effect` refuses a subjectless
                #: `IDEA` line at the SHAPE, before it can become an effect at
                #: all (deliver.py: `if not subject.strip(): return None`), so
                #: such a line is counted by `malformed_effects` and never
                #: arrives here. Every production path reaching this branch
                #: today has a subject.
                #:
                #: It stays because the alternative is a CRASH, not a drop:
                #: `Item.__post_init__` raises ValueError on an empty subject
                #: ("an item with no subject cannot be raised or
                #: de-duplicated"), nothing between here and there catches it,
                #: and it would raise out of `apply_effects` through
                #: `asyncio.to_thread` -- losing every other effect in the same
                #: pass AND the row that would have said why. A guard whose
                #: only caller today is a test is worth one line when the
                #: failure it prevents is that shape.
                #:
                #: So the census reads `idea_no_subject` as a DEFECT IN THE
                #: SHAPE PARSER if it is ever non-zero, not as a model that
                #: wrote a bad line.
                log.info("inner_life: an IDEA with no subject")
                drop("idea_no_subject")
                continue
            #: **THE BUDGET IS CHECKED BEFORE THE MOMENT IS DEFAULTED**, and
            #: the order is the whole reason this is three checks and not one
            #: expression. `idea_default_moment` must count KEPT ideas only: if
            #: it were incremented above a budget refusal, the census would
            #: report a moment defaulted for an idea that never reached the
            #: agenda, and the number whose job is to say whether the frame's
            #: vocabulary line works would be inflated by a cap that has
            #: nothing to do with it. Validity (a subject) comes first,
            #: capacity (the budget) second, routing (the moment) last.
            #: **NO `ideas_left` BUDGET** (202 step 2). `IDEAS_PER_DAY = 8`
            #: counted ideas across a day and refused the ninth; the agenda's
            #: own `IDEA_SHELF_LIFE_S` (six hours) already expires an idea
            #: nobody raised, so the budget was a second expiry on a different
            #: clock, and the cost of the pass that produces ideas is priced
            #: by the gate. The drop reason `idea_budget_spent` leaves with it.
            moment = str(effect.get("best_moment") or "")
            if moment not in MOMENTS:
                #: THE DEFAULT IS `MOMENT_ANY`, WHICH IS THE AGENDA'S OWN
                #: DEFAULT and not a sixth name invented here (`Item.
                #: best_moment` is `MOMENT_ANY` at agenda.py:166). The brief
                #: asked for "when he is back and not busy, or its nearest
                #: named equivalent"; `arrival` is the literal reading of that
                #: phrase and it is the WRONG answer, because it would assert a
                #: specific occasion the model never claimed. The model failed
                #: to name a moment, so the honest record is "no particular
                #: moment", which is what `any` means and how `suits()` reads
                #: it (agenda.py:447-456: it takes any opening). The
                #: vocabulary is NOT widened by this: a new moment name is the
                #: architecture's to add.
                log.info("inner_life: IDEA moment %r is not one of %s; keeping it "
                         "under %s", moment, MOMENTS, MOMENT_ANY)
                moment = MOMENT_ANY
                #: COUNTED AS ITS OWN OUTCOME, beside `IDEA` and not inside
                #: `drops`. It is a KEPT idea, so counting it as a drop would
                #: say the opposite of what happened; and leaving it uncounted
                #: would make a model that never names a moment correctly
                #: indistinguishable from one that always does, which is the
                #: census that decides whether the frame's line is worth
                #: keeping at all.
                counts["idea_default_moment"] = counts.get("idea_default_moment", 0) + 1
            if agenda_state is None:
                agenda_state = load(store)
            agenda_state = add(
                agenda_state,
                Item(subject=subject, origin=SOURCE,
                     best_moment=moment, shelf_life_s=IDEA_SHELF_LIFE_S,
                     why="the inner life thought of it"),
                now=now,
            )
        elif kind == "RESOLVE":
            if not _resolve_curiosity(store, effect, now=now):
                drop("resolve_no_such_curiosity")
                continue
        elif kind == "GOAL":
            route_effects.mark_moment(
                store, f"goal {effect.get('id')} done", now=now,
                source=f"{SOURCE}_goal", significance="normal",
            )
        else:
            drop("unknown_kind")
            continue
        counts[kind] = counts.get(kind, 0) + 1
    if agenda_state is not None:
        save(store, agenda_state)
    if drops:
        counts["drops"] = drops  # type: ignore[assignment]
    return counts


def _resolve_curiosity(store: Any, effect: dict[str, Any], *, now: float) -> bool:
    """Close one curiosity, WITH its source. No source, no resolution.

    The row is the memory tool's own `curiosity.<slug>` key, so this reads and
    writes it with no `mind.` prefix -- `route_effects.note_curiosity`'s rule,
    and for its reason: the tool and the faculty must name one row.
    """
    from ..tools.memory import curiosity_key

    source = str(effect.get("source") or "").strip()
    if not source:
        return False
    raw_key = str(effect.get("key") or "").strip()
    key = raw_key if raw_key.startswith("curiosity.") else curiosity_key(raw_key)
    row = _state(store, key)
    if not row:
        #: A RESOLUTION OF A QUESTION NOBODY ASKED IS NOT A RESOLUTION. The
        #: model can name a key it never saw, exactly as it can name a tool it
        #: was never offered (177's wall, one module over).
        log.info("inner_life: RESOLVE names %s, which is not an open curiosity", key)
        return False
    payload = dict(row)
    payload["status"] = "resolved"
    payload["resolved_source"] = source[:500]
    payload["resolved_at"] = now
    try:
        store.set("state", key, {"json": payload}, writer=WRITER)
    except Exception:  # noqa: BLE001 - a refused write is not a lost pass
        log.warning("inner_life: curiosity %s could not be resolved", key, exc_info=True)
        return False
    append_ledger(
        store, LEDGER_SOURCE,
        {"event": "inner_life.resolved", "key": key, "source": source[:500]},
        writer=WRITER,
    )
    return True


# ----------------------------------------------------------------- the pass


class InnerLife:
    """The faculty, over one `MindLoop`'s store, engine and valve."""

    def __init__(self, mind: Any) -> None:
        self.mind = mind
        self.store = mind.store
        self.now = mind.now

    async def run(self) -> dict[str, Any]:
        """One tick: ARM, and nothing else. **TASK 202 step 2.**

        **THE PASS DOES NOT HAPPEN HERE ANY MORE.** Until 202 this function
        was the faculty's whole decision: it chose a trigger, asked five hard
        gates (`QUIET_FLOOR`, `QUIET_MIN_GAP_S`, `PASSES_PER_HOUR`,
        `IDEAS_PER_DAY`, `MIN_SINCE_HIS_TURN_S`) and took a pass if they all
        agreed. RYAN-DECISIONS 83: "There should be no hard gate on inner
        life. ... No hard counters or timers, only triggers and pressure up
        or down on needs."

        So the want is OFFERED and the one gate that prices every other want
        prices it: `MomentTask._mull_candidates` reads the stimulation need
        and the events this tick armed, `Gate.decide` affords it or does not,
        and `social/perform.py` sends a decided mull to `InnerLife.mull`.
        A tick that fired here as well would be a second decider with no
        economics, and the one with no economics always wins.

        What survives is the ARMING, and it has to survive: every trigger is
        an EDGE against this cursor, so a level that goes true while the
        robot is busy must be REMEMBERED or it is lost the moment the scene
        flag goes false again. That is why this still runs every `POLL_S`
        and why it still writes the cursor.

        It makes no model call and asks no door. The four doors and the block
        episode left with it (`_blocked`, `BLOCK_KINDS`, `passes_this_hour`,
        `ideas_today`, `_cap_cleared`): resting, speaking and a run in flight
        are the gate's refusals now, and "it was wanted and held, by which
        term" is read off the `social.initiate` occasion rows, which are
        bounded by scene changes rather than by a 60 s poll.

        **IT WRITES ONE ROW NOW, AND ONLY AT THE EDGE** (task 220 step 2a).
        This docstring said "writes no ledger row" and that was a cost: the
        six ended passes of 2026-10-17 could be bounded to the second and
        still nobody could say which clause had produced the FALSE half of
        each edge. `ended_arming_row` carries the four clause values at the
        arming instant. A tick that arms nothing still writes nothing, so the
        1,440-ticks-a-day cost is unchanged.
        """
        now = self.now()
        store = self.store
        readings = take_readings(store, now)
        cursor = read_state(store, STATE) or {}
        before = cursor
        cursor, changed = arm(readings, cursor, now=now)
        if changed:
            write_state(store, STATE, cursor, writer=WRITER)
        #: AFTER the cursor is persisted: the row is a record of an arming that
        #: happened, and an arming that failed to persist did not happen.
        noted = _note_arming(store, readings, before, cursor, now=now)
        return {"armed": sorted(k for k, v in (cursor.get("armed") or {}).items() if v),
                "changed": changed, "armed_row": noted}

    async def _pass(self, trigger: Trigger, *, now: float) -> dict[str, Any]:
        import asyncio

        turn = self.turn(trigger)
        started = time.monotonic()
        run_id, admission = await self.mind.engine.submit(turn)
        if run_id is None:
            value = getattr(admission, "value", str(admission))
            log.info("inner_life: %s", value)
            #: **A REFUSED ENGINE CALL DISCHARGES NOTHING** (202 step 3), and the
            #: row says so rather than leaving a reader to infer it from the
            #: absence of a `discharged` key. 198's `TierUnavailable` is this
            #: branch: the robot wanted to think and could not, so the need it
            #: wanted to meet is exactly where it was and the want bids again.
            #: Discharging here would make an engine outage look, to the ramp,
            #: like an evening of thinking.
            self._row(trigger, now=now, admission=str(value), discharged=False)
            return {"trigger": trigger.kind, "admission": str(value),
                    "discharged": False}
        outcome = await deliver.await_terminal(
            self.store, run_id, timeout_s=PASS_TIMEOUT_S
        )
        _reasoning, effects, _proposal, _tag = deliver.parse_output(
            outcome.text, effect_re=deliver.INNER_LIFE_RE
        )
        #: TASK 186: lines that NAMED a kind and did not parse. They never
        #: reach `apply_effects`, so without this the row cannot tell "the
        #: model wrote no IDEA" from "it wrote one the parser refused".
        malformed = deliver.malformed_effects(
            outcome.text, effect_re=deliver.INNER_LIFE_RE
        )
        counts = await asyncio.to_thread(
            apply_effects, self.store, effects, now=now
        )
        ms = int((time.monotonic() - started) * 1000)
        #: **THE DISCHARGE** (202 step 3). On the loop thread and not inside the
        #: `to_thread` above, because this is a read-modify-write of the mood's
        #: own state row and the mood tick runs on the same loop; a write from a
        #: worker thread would race the one writer that owns those fifteen
        #: fields.
        discharged = (str(outcome.state) in DISCHARGING_STATES
                      and self._discharge(now))
        self._row(trigger, now=now, run_id=run_id, state=outcome.state,
                  counts=counts, ms=ms, malformed=malformed,
                  discharged=discharged)
        return {"trigger": trigger.kind, "run_id": run_id, "state": outcome.state,
                "effects": counts, "ms": ms, "discharged": discharged}

    def _discharge(self, now: float) -> bool:
        """The stimulation need, met. Never costs a pass.

        `mood.discharge_engagement` moves `last_engaged_at`, which is the anchor
        `restless_level` ramps from -- so the want that bought this pass is
        smaller the instant it lands, and no counter anywhere says how many
        passes an hour may happen (RYAN-DECISIONS 83). `False` means the mood
        has no state row to move, which is a fact about the box and not a
        failure of the pass; it is on the row either way.
        """
        try:
            from mind.mood import discharge_engagement

            return bool(discharge_engagement(self.store, now))
        except Exception:  # noqa: BLE001 - the discharge never costs a pass
            log.warning("inner_life: the need could not be discharged", exc_info=True)
            return False

    async def mull(self, why: str = "", *, now: float | None = None) -> dict[str, Any]:
        """**THE SOCIAL GATE'S ENTRY POINT (202).** One pass, because it was
        AFFORDED -- not because a trigger fired behind five doors.

        `run()` is still the tick that ARMS; this is what spends. The division
        is the whole of RYAN-DECISIONS 83: an event raises a want, the one gate
        that prices every other want prices this one too, and `perform` sends
        the decision here. Nothing about the pass itself changes -- same turn,
        same session, same read-only tool wall, same row.

        **IT DOES NOT ASK `_blocked`.** Those were this faculty's own doors and
        the gate already owns every one of them: resting is the gate's
        `depth > 0` refusal, a run in flight and the robot speaking are its
        `speaking` refusal and `W_CONVERSING`, and his turn's recency is the
        damper 85 ruled. A second opinion here would be a second decider --
        the fault `perform`'s own docstring refuses for speech.

        The ENGINE check stays, because it is not a door: with no engine there
        is nothing to submit to, and the honest answer is a named refusal
        rather than an exception inside `perform`'s `except`.

        The trigger is the OBSERVATION the pass starts from. An armed event
        gives it one ("the conversation just ended"); with nothing armed the
        pass is the quiet one, which is what the value term that replaced
        `QUIET_FLOOR` has already decided is worth doing.
        """
        at = self.now() if now is None else float(now)
        store = self.store
        #: **ARMED BEFORE THE ENGINE IS ASKED ABOUT**, which is `run()`'s order
        #: and for `run()`'s reason: a level that goes true while the robot
        #: cannot act must still be REMEMBERED, or the edge is lost the moment
        #: the scene flag goes false again. An engine outage must not cost the
        #: faculty the events that happened during it.
        readings = take_readings(store, at)
        cursor = read_state(store, STATE) or {}
        before = cursor
        cursor, changed = arm(readings, cursor, now=at)
        if changed:
            write_state(store, STATE, cursor, writer=WRITER)
        _note_arming(store, readings, before, cursor, now=at)
        if getattr(self.mind, "engine", None) is None:
            return {"skipped": "no engine", "discharged": False}
        trigger = choose_trigger(readings, cursor, now=at)
        if trigger is None:
            trigger = quiet_trigger(readings.restless)
        else:
            #: ONLY AN ARMED EVENT IS DISARMED. The quiet trigger arms nothing,
            #: so `_disarm` on it would write the cursor back unchanged once a
            #: pass -- a state write per pass that says nothing.
            cursor = _disarm(store, cursor, trigger)
        if trigger.kind == TRIGGER_ENDED and not self._his_turn_in_the_conversation(at):
            #: **A CONVERSATION WITH NONE OF HIS TURNS IS NOT ONE** (task 220
            #: step 2b). The arming is SPENT above, deliberately: leaving it
            #: armed would offer the same empty exchange at every tick for ever,
            #: and the event it stands for has been looked at and found to be
            #: nothing. The pass is not taken and the need is not discharged --
            #: no model call was made, so there is nothing to discharge it with.
            #:
            #: This is the last brake and not the first: step 1's two filters
            #: stop the edge being armed at all. It is here because the block's
            #: span is the conversation's own shape and can hold the robot's
            #: rows alone for reasons the scene cannot see.
            self._row(trigger, now=at, declined=DECLINE_NO_TURN_OF_HIS,
                      discharged=False)
            log.info("inner_life: ended pass declined, %s", DECLINE_NO_TURN_OF_HIS)
            return {"trigger": trigger.kind, "declined": DECLINE_NO_TURN_OF_HIS,
                    "discharged": False}
        return await self._pass(trigger, now=at)

    def _his_turn_in_the_conversation(self, now: float) -> bool:
        """Does the exchange a pass would be handed hold a turn OF HIS?

        Over the SAME SPAN the 214 block renders (`deliver.conversation_rows`,
        the same anchor and the same gap), never a second walk: two readers of
        one bound is the two-spellings fault on the thing this task is about.

        **TRUE ON AN UNREADABLE STORE**, which is the permissive direction and
        matches `since_his_turn_s`'s own choice one screen up: a brake that
        fails SHUT would silence the faculty for ever on a store hiccup, and
        a pass too many costs one model call. A span with NO rows at all is
        also not a refusal here -- `conversation_lines` already renders nothing
        for it, so the pass gets `FRAME` alone and is the quiet pass in all but
        name; the refusal is for a span that HAS turns and none of them his,
        which is the case gx10-1 measured (2 turns each, 0 of 12 his).
        """
        try:
            span = deliver.conversation_rows(
                self.store, now=now, anchor=self._ended_at(now))
        except Exception:  # noqa: BLE001 - a brake never costs a pass by raising
            log.warning("inner_life: the conversation span could not be read",
                        exc_info=True)
            return True
        if not span:
            return True
        return any(deliver.is_his_turn(row) for _at, row in span)

    def turn(self, trigger: Trigger) -> Any:
        """The pass's turn: the robot's own session, the full tool list.

        `read_only=True` is what 177 turned into a WALL at execution: the pass
        is offered every tool (decision 70, so its prompt head is his and the
        prefix is shared) and `ToolRegistry.execute` refuses any tool that
        changes the world. That is the whole of why this faculty can be given
        `web_search` and `camera` without being able to speak or move.
        """
        from ..gateway import AMBIENT_PRIORITY
        from ..turn.turns import Turn

        return Turn(
            text=trigger.observation,
            session_id=getattr(self.mind.config, "proposer_session", deliver.PROPOSER_SESSION),
            trigger=SOURCE,
            via=None,
            #: TASK 214: THE ENDED-TRIGGER PASS IS HANDED THE CONVERSATION IT IS
            #: ASKED ABOUT. The directive says "the conversation just ended, think
            #: about what was said" and the pass could not see what was said: the
            #: history region is per session (`assembly.py:885-887`) and this runs
            #: on `reachy-iv`, so its history is its OWN previous passes talking to
            #: system prompts -- which is exactly what the model concluded (Ryan,
            #: 2026-10-17 01:27Z).
            #:
            #: IN THE SYSTEM POSITION, so the hidden session's rows carry no words
            #: of his: `_persist_user_turn` writes `run.turn.text`, the USER
            #: position, and the one site that could persist a system context is
            #: `turn/rows.py:678`'s `directive`, gated on `system_context_ours`
            #: which is False and set nowhere in any package (verified at the
            #: writer, task 214 step 2's STOP condition; the pin is shared with
            #: 213 and names both reasons).
            #:
            #: ONLY THIS TRIGGER. A quiet or briefing pass is not about what was
            #: said and gets `FRAME` alone.
            system_context=self._frame_for(trigger),
            read_only=True,
            wire_priority=AMBIENT_PRIORITY,
        )

    def _frame_for(self, trigger: Trigger) -> str:
        """`FRAME`, plus the conversation when the trigger is about one."""
        if trigger.kind != TRIGGER_ENDED:
            return FRAME
        try:
            from zoneinfo import ZoneInfo

            tz = ZoneInfo(str(getattr(self.mind.config, "tz", "") or DEFAULT_TZ))
            now = self.now()
            block = deliver.conversation_block(
                self.store, now=now, tz=tz, ended_at=self._ended_at(now))
        except Exception:  # noqa: BLE001 - a missing block never costs the pass
            log.warning("inner life: the conversation block was not built",
                        exc_info=True)
            return FRAME
        return f"{FRAME}\n\n{block}" if block else FRAME

    def _ended_at(self, now: float) -> float | None:
        """When the conversation ended, from the scene row. None if unreadable.

        **DERIVED, BECAUSE THE SCENE CARRIES NO STAMP FOR IT.**
        `scene.conversation` has seven keys and `ended` is a BOOLEAN; there is
        no start or end instant anywhere on the row, and it is a state row
        rewritten every tick so no history exists either (task 214's finding
        against its own brief, which named "its start and `ended` stamps"). The
        end instant is the scene's own `ts` less `since_last_turn_end_s`, both
        of which do exist and are live. The START is recovered from the turns'
        own gaps, in `deliver.conversation_lines`.
        """
        scene = _state(self.store, "social.scene") or {}
        conversation = scene.get("conversation")
        if not isinstance(conversation, dict):
            return None
        since = conversation.get("since_last_turn_end_s")
        if not isinstance(since, (int, float)):
            return None
        at = deliver._turn_epoch({"ts": scene.get("ts")})
        return (at if at is not None else float(now)) - float(since)

    def _row(self, trigger: Trigger, *, now: float, **extra: Any) -> None:
        """One ledger row per pass: kinds and counts, never a word of text."""
        payload: dict[str, Any] = {
            "event": LEDGER_EVENT,
            "at": now,
            "trigger": trigger.kind,
            "why": trigger.why,
            "effects": {},
        }
        counts = extra.pop("counts", None)
        if counts is not None:
            payload["effects"] = {k: v for k, v in counts.items() if v}
        payload.update(extra)
        try:
            append_ledger(self.store, LEDGER_SOURCE, payload, writer=WRITER)
        except Exception:  # noqa: BLE001 - accounting never costs a pass
            log.warning("inner_life: the pass row was not written", exc_info=True)


def _int_or_none(value: Any) -> int | None:
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else None


def _bool_or_none(value: Any) -> bool | None:
    return bool(value) if isinstance(value, bool) else None


def _float_or_none(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def ended_arming_row(r: Readings, *, now: float) -> dict[str, Any]:
    """The row written when `ended` goes FALSE TO TRUE. PURE.

    **TASK 220 step 2a, and it exists because the question was asked and could
    not be answered.** gx10-1's read of the six passes of 2026-10-17 bounded
    every one of them to the second and still could not say which clause
    produced the FALSE half of each edge, or how long the arming waited for a
    pass: `social.scene` is a state row rewritten every tick, so the values the
    conjunction was built from are gone the moment they change. One row at the
    EDGE -- not per tick, which would be 1,440 a day saying nothing -- makes the
    next such question one query.

    KINDS, COUNTS AND BOOLEANS. `since_last_turn_end_s` is a DURATION, not a
    stamp and not a word of anybody's; `scene_ts` is the scene's own field.
    Nothing here can carry his text, which is why the clause values and not the
    turn are on the row.
    """
    return {
        "event": ARMED_EVENT,
        "at": now,
        "trigger": TRIGGER_ENDED,
        "scene_ts": r.scene_ts,
        #: The four, each present even when the scene row did not carry it, so
        #: a reader cannot mistake "not published" for a zero -- the
        #: `gaze_policy.py:307-322` fault, refused here.
        "runs_in_flight": r.scene_runs_in_flight,
        "speaking": r.scene_speaking,
        "onset_busy": r.scene_onset_busy,
        "since_last_turn_end_s": r.scene_since_turn_s,
        "since_his_turn_s": r.since_his_turn_s,
    }


def _note_arming(store: Any, r: Readings, before: dict[str, Any],
                 after: dict[str, Any], *, now: float) -> bool:
    """Write the arming row when THIS fold armed the ended trigger. Never raises.

    The edge is read from the cursor either side rather than from `changed`,
    which is true for any change at all; and from the ARMED key rather than
    from the level, because a level that was already true and is re-read is not
    an edge and must not write a row.
    """
    was = bool((before.get("armed") or {}).get(TRIGGER_ENDED))
    now_armed = bool((after.get("armed") or {}).get(TRIGGER_ENDED))
    if was or not now_armed:
        return False
    try:
        append_ledger(store, LEDGER_SOURCE, ended_arming_row(r, now=now), writer=WRITER)
    except Exception:  # noqa: BLE001 - accounting never costs the arming
        log.warning("inner_life: the arming row was not written", exc_info=True)
    return True


def _disarm(store: Any, cursor: dict[str, Any], trigger: Trigger) -> dict[str, Any]:
    """Clear the armed event this pass thought about, and persist.

    **ONLY ON A PASS.** A block leaves it armed, because the event has not
    been thought about; a CAP leaves it armed too, so the thought happens
    when the window clears rather than being spent by an hour that was
    already full.
    """
    armed = dict(cursor.get("armed") or {})
    armed.pop(trigger.kind, None)
    out = {**cursor, "armed": armed}
    write_state(store, STATE, out, writer=WRITER)
    return out


# ------------------------------------------------------------ registration


def register_jobs(scheduler: Any, mind: Any) -> list[str]:
    """Register the faculty's one job, or nothing when the knob is off."""
    from ..scheduler.jobs import JobSpec

    if not getattr(mind.config, "inner_life", False):
        return []
    faculty = InnerLife(mind)
    mind.inner_life = faculty
    spec = JobSpec(
        name=JOB, every_s=POLL_S, handler=JOB, misfire="skip",
        #: The pass's own deadline plus the submit and the writes. A cap below
        #: the deadline would cancel the handler mid-pass and lose the WHOLE
        #: row (`scheduler.py:389` cancels at `wall_cap_s`).
        wall_cap_s=PASS_TIMEOUT_S + 30,
        #: QUIET: it ticks every minute and almost always does nothing, and
        #: `ledger` is never pruned (contract rule 2).
        quiet=True,
    )
    scheduler.add_job(spec, faculty.run)
    log.info("inner_life: registered, polling every %ds", POLL_S)
    return [JOB]


__all__ = [
    "DISCHARGING_STATES",
    "FRAME",
    "QUIET_OBSERVATION",
    "JOB",
    "MAX_TOOL_CALLS",
    "MOMENT_SOURCES",
    "SOURCE",
    "STATE",
    "TRIGGERS",
    "InnerLife",
    "Readings",
    "Trigger",
    "apply_effects",
    "since_his_turn_s",
    "choose_trigger",
    "quiet_trigger",
    "register_jobs",
    "take_readings",
]
