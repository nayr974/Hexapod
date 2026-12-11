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

import asyncio
import functools
import json as _json
import logging
import math
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from mind.agenda import IMMEDIATE_CONVERSATION, IMMEDIATE_STRONG, REACTION_SHELF_S
from mind.common import (
    CHECK_PHRASE_LINE,
    DEFAULT_TZ,
    append_ledger,
    as_float,
    iso,
    local_date,
    pressure,
    read_state,
    row_writer,
    spelled,
    write_state,
)
from mind.pursuit import is_question, question_for_him
from mind.seen_activity import EVENT_RETURNING as ACTIVITY_RETURNING
from mind.seen_activity import EVENTS as ACTIVITY_EVENTS
from mind.seen_activity import LEDGER_SOURCE as ACTIVITY_SOURCE
from mind.seen_activity import is_refused as is_refused_activity

from mind import fragment as fragment_mod
from mind import hearing as hearing_mod
from mind import own_word
from mind import residents as residents_mod

from ..context.blocks import HAPPENING_MAX_AGE_S, SEV_STRONG
from ..context.history import spoke_instead
from ..tools.web import HOST_GAPS, PACE_JITTER_S, searched_empty_now
from ..turn.engine import MAX_PASS_TOOL_ITERATIONS, PASS_MAX_TOKENS, TOKEN_BOUND_CUT
from ..turn.states import INNER_LIFE_TRIGGER, ROBOT_TURN_SOURCES
from . import deliver, route_effects

log = logging.getLogger("brain.mind_loop.inner_life")

JOB = "mind_inner_life"
WRITER = "mind.inner_life"
#: `state.mind.inner_life`: the trigger cursors, and -- since BRIEF 330 -- the
#: LAST thought the pass closed with (`last_thought`, `note_thought` below). It
#: is a keyed row, so it answers "what has this faculty already seen" and never
#: "how often has it run" -- that question goes to the ledger, below, because
#: a `state.*` row cannot be re-read once its next writer has been (CLAUDE.md's
#: destructive-source rule). The same rule is why the thought is on the ledger
#: row as well: this field is overwritten by the next pass that has a line.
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
#: BRIEF 429: the `turns.source` the pass's row is written with -- the engine's
#: `_turn_source` reads it from `turn.states.ROBOT_TURN_SOURCES`, so it is
#: taken from there and never typed again here.
INNER_LIFE_ROW_SOURCE = ROBOT_TURN_SOURCES[INNER_LIFE_TRIGGER]

TRIGGER_ENDED = "conversation_ended"
TRIGGER_BRIEFING = "briefing"
TRIGGER_QUIET = "quiet_pressure"
#: **TASK 311: EXPECTATION, THE FOURTH THING THAT CAN ARM A PASS.**
#: `personality.md` 2.4: rhythm's ripened deviations and prediction's fresh
#: surprise "feed the agenda (6) and the inner life (4), never speech
#: directly". This is the inner-life half; `mind/expectation.py` is the
#: agenda's.
#:
#: ONE TRIGGER FOR BOTH SOURCES, not two. A deviation and a surprise are the
#: same event to this faculty -- what the robot expected did not happen -- and
#: two trigger names would be two refractories, two priority slots and two
#: cursor keys for one kind of thinking, with no question either could answer
#: that this one cannot (the pass's row carries which reading was set).
TRIGGER_EXPECTATION = "expectation"
#: **BRIEF 352: AN ARRIVAL, THE EVENT 4.5 NAMES.** Armed by the newest
#: `arrival:*` `wake` row in the ledger -- perception's own re-greet rule
#: (`perception/people.py:_maybe_arrival_wake`) decided it, and this faculty
#: RIDES that decision and never re-arbitrates it: no roster lookup, no
#: second "is this really an arrival" clause. The greeting is
#: `mind_presence`'s (`presence.py`, under its own cursor
#: `state.mind.presence_wakes`); a pass on this trigger thinks and looks, and
#: does not greet, speak, propose, or write a `wake` or `turns` row of its own.
TRIGGER_ARRIVAL = "arrival"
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
#:
#: **BRIEF 380 (decision 148) BRINGS IT BACK, ON THAT RETURN PATH.** The field
#: is `sev_event.novelty` (the NoveltyRing's own score, `perception/sev.py`),
#: and the live read answered the question above: Ryan's emitted events carry
#: novelty 0.59 on average, salience 0.43, about 875 a day. The floor is the
#: detector's own strong band (`SCENE_NOVELTY_FLOOR` below, twice its emit
#: threshold), and the arming is bounded the way the old activity ledger was:
#: once per 45 s and 8 a day, which BRIEF 484 (8) made pressure
#: (`scene_pressure`). `object.enter` arms nothing, still.
TRIGGER_SCENE = "scene_change"

#: **BRIEF 457: THE SUBCONSCIOUS'S `mull`.** A `subconscious.thought` ledger
#: row of kind `mull` (`brain/mind_loop/subconscious.py`) arms this, as a
#: VALUE EDGE on the row's ledger id: one thought, one arming. It is worth the
#: same `drives.VALUE_PER_EVENT` 8.0 to the mull as every other armed event,
#: through `live_armed`, with no second pricing.
TRIGGER_SUBCONSCIOUS = "subconscious"
SUBCONSCIOUS_SEEN_KEY = "subconscious_id"
#: A mull row older than this at its first reading is not armed (a restart
#: must not think about yesterday's noticing).
SUBCONSCIOUS_FRESH_S = 1800.0
SUBCONSCIOUS_LEDGER_SOURCE = "appraiser"
SUBCONSCIOUS_EVENT = "subconscious.thought"
SUBCONSCIOUS_SCAN = 20

#: **BRIEF 380 (2): THE FLOOR, TAKEN FROM THE DETECTOR'S OWN STRONG BAND.** An
#: EMITTED `sev_event` whose `novelty` is at or above this arms the trigger;
#: below it the event is FAINT and arms nothing. `blocks.SEV_STRONG` is twice
#: SEV's `EMIT_THRESHOLD` -- the band RRRobot's HAPPENING drew -- so the room
#: block's "strong" and this floor are one number.
SCENE_NOVELTY_FLOOR = SEV_STRONG
#: RRRobot's `sev_fresh` window (`inner_voice.py:3492-3504`, 45 s): at most one
#: arming per 45 s, and an event older than 45 s is not "just happened" to the
#: trigger (the room block shows it for 180 s regardless).
SCENE_FRESH_S = 45.0
#: **BRIEF 484 (8): NO 45 s GAP AND NO 8 A DAY; WHAT WAS ARMED AND RUN IS
#: PRESSURE** (decisions 83 and 187; were `SCENE_MIN_GAP_S` 45 and
#: `SCENE_CAP_PER_DAY` 8, the old activity ledger's day). The last arming
#: (`SCENE_AT_KEY`) leaves `SCENE_ARM_W` halving every `SCENE_ARM_HL_S` (the
#: old gap), and each scene pass run (`scene_spent`) `SCENE_PASS_W` halving
#: every `SCENE_PASS_HL_S`, kept as `scene_stamps: [{at}]` on the cursor and
#: never reset at the day. An event's want is its novelty over the floor
#: (1.0 at the floor), and it arms while that clears the sum (`scene_pressure`),
#: else its verdict is `held`. WORKING VALUES: an event at the floor waits
#: the old 45 s after an arming, one at twice the floor clears it at any
#: time; a burst of eight passes weighs 2.0, so the day behaves as the cap
#: did and a strong event still gets through. Nobody takes a scene up, so
#: neither part has an answered half-life.
SCENE_ARM_W = 2.0
SCENE_ARM_HL_S = 45.0
SCENE_PASS_W = 0.25
SCENE_PASS_HL_S = 3 * 3600.0
SCENE_STAMPS = "scene_stamps"
#: An arming the gate has not spent within the HAPPENING window is about
#: something that is no longer happening: `arm` lets it go.
SCENE_ARMED_MAX_AGE_S = HAPPENING_MAX_AGE_S
#: The cursor's keys for the scene edge (`seen`), and the verdict a new event
#: got -- one word each, for `/health.mind.inner_life.scene.verdicts`.
SCENE_SEEN_KEY = "sev_ledger_id"
SCENE_VERDICT_KEY = "scene_verdict"
SCENE_AT_KEY = "scene_at"
SCENE_DAY_KEY = "scene_day"
#: **BRIEF 384: THE DAY'S COUNT IS PASSES RUN, NOT ARMINGS.** Until 384 this
#: moved at the arming, and on 2026-11-07 eight armings no pass ever took spent
#: the day's cap, so nothing could be reacted to for the rest of it. It moves
#: now when a scene pass is ADMITTED (`scene_spent`, from `_pass`); an arming
#: let go past its window, replaced by a newer one, or refused by the engine
#: charges nothing and is counted as DROPPED in the tally below.
SCENE_TODAY_KEY = "scene_today"
#: The day's other three counts, one dict on the cursor's `seen`, keyed by its
#: own local day: `armed`, `dropped`, `capped` (`scene_tally`).
SCENE_TALLY_KEY = "scene_tally"
#: **BRIEF 384: THE ONE-TIME RESET.** The eight armings of 2026-11-07 were
#: charged under the old meaning; this landing's first start zeroes the day's
#: spent count ONCE (`reset_scene_spent_once`) and writes one row saying so.
#: IDEMPOTENT BY A MARKER ON THE SAME STATE ROW AS THE COUNT, written in the
#: same write: a second start reads the marker and does nothing, and a write
#: that failed left no marker and no row, so the next start tries again.
SCENE_RESET_KEY = "scene_reset"
SCENE_RESET_BRIEF = 384
SCENE_RESET_EVENT = "mind.inner_life.scene_reset"
#: **BRIEF 384 (1): THE TICK SPENDS A SCENE ARMING ITSELF, BEHIND HIS TURN.**
#: A turn of his inside this long holds the tick's scene pass to a later tick;
#: it is the scene's own 45 s (`SCENE_ARM_HL_S`), so a held arming still has
#: two of the 60 s ticks inside its 180 s window (`SCENE_ARMED_MAX_AGE_S`).
#: BRIEF 486: KEPT (class c): it protects the ENGINE during his turn (a
#: scene pass is a Tier A pass; it is moved to a later tick, not refused, and
#: the arming keeps its 180 s window).
SCENE_HIS_TURN_HOLD_S = SCENE_ARM_HL_S
SCENE_ARMED = "armed"
SCENE_FAINT = "faint"
#: BRIEF 484 (8): `held` (by `scene_pressure`) where `refractory` and
#: `capped` were.
SCENE_HELD = "held"
SCENE_EXPIRED = "expired"
SCENE_VERDICTS = (SCENE_ARMED, SCENE_FAINT, SCENE_HELD, SCENE_EXPIRED)
#: `/health.mind.inner_life.scene`, in order. BRIEF 382 adds today's
#: immediate reactions and what became of them: spoken, dropped because the
#: shelf passed (`dropped_shelf`) or because his speech outlived it
#: (`dropped_speech`) -- the decider's tally (`moment.REACTIONS_STATE`).
#: BRIEF 384 adds today's spent, dropped and capped beside `armed_today`, which
#: is now the armings made today and no longer what the cap reads. BRIEF 387
#: adds the `day` they are of, the robot's local day (`scene_day`).
#: BRIEF 484 (8): `arm_half_life_s` and `pressure` where `min_gap_s` and
#: `cap_per_day` were, `held_today` where `capped_today` was.
SCENE_HEALTH_FIELDS = ("novelty_floor", "arm_half_life_s", "fresh_s", "pressure",
                       "day", "armed_today", "spent_today", "dropped_today", "held_today",
                       "verdicts", "reactions", "binds",
                       "immediate", "spoken", "dropped_shelf", "dropped_speech")

#: **BRIEF 382 (decisions 149, 150): A REACTION SPOKEN AT ONCE.** (a) Its event
#: is above the strong band on BOTH scores: `(novelty, salience)`, the
#: detector's own strong band for each (`SCENE_NOVELTY_FLOOR` is
#: `blocks.SEV_STRONG`, twice SEV's emit threshold), ONE tuple and not typed
#: twice. At or above both, as the floor is "at or above".
IMMEDIATE_BAND: tuple[float, float] = (SCENE_NOVELTY_FLOOR, SEV_STRONG)
#: (b) Its event's REFERENT (the bind's) matches a turn of his or the robot's
#: within this long, whether or not a conversation is open (decision 150: "If
#: I pick up the coffee a few minutes later that would be a good time for it
#: to speak up on its own, even if the conversation is no longer open").
IMMEDIATE_CONVERSATION_S = 3600.0
#: How many of the session's newest turns the one query reads; an hour of
#: conversation is well inside it.
IMMEDIATE_TURNS_SCAN = 200
#: **BRIEF 485 (1): THE MINUTE IS A PRESSURE, NOT A HOLD** (decisions 83 and
#: 187). The last immediate reaction (`agenda.IMMEDIATE_KEY`'s `last_at`)
#: leaves `IMMEDIATE_W` halving every `IMMEDIATE_HL_S` (the old one-a-minute,
#: now the half-life; working values), and the next is immediate when its
#: want clears what is left (`say.immediate_pressure`). The want is how far
#: the event stands over the line that made it immediate: (a) the lesser of
#: novelty and salience over `IMMEDIATE_BAND`'s own, (b) the match's score
#: over `BIND_SCORE_FLOOR` -- 1.0 at the line, so a plain one waits about the
#: old minute and one at twice the line clears at any time. No day's cap
#: (484 (8)); the arming already cleared `scene_pressure`.
IMMEDIATE_W = 2.0
IMMEDIATE_HL_S = 60.0
#: The kinds are the agenda's own (`IMMEDIATE_STRONG`, `IMMEDIATE_CONVERSATION`,
#: imported above).

#: **BRIEF 380 (4): THE BIND.** An event whose referent matches an open
#: intention or a live curiosity -- lexically, `mind.topics.score`, the
#: content-word overlap the ring's Jaccard is the cousin of -- is written as a
#: NOTE on that item under this field, newest kept, and nothing more: no
#: firing, no agenda item, no status change.
BIND_FIELD = "event_notes"
BIND_KEPT = 5
#: **BRIEF 384 (3): THE BIND'S FLOOR, ON `topics.score`'s OWN SCALE.** The
#: score is containment, `shared / min(|a|, |b|)`, and 0 under
#: `topics.MIN_SHARED`. A match is now BOTH: at least `BIND_MIN_SHARED` content
#: words in common (stop words out, the actor's name out -- `event_referent`),
#: counted here and not left to `score`'s internal zero, AND a score at or
#: above `BIND_SCORE_FLOOR`.
#:
#: THE FLOOR IS THE SCORE TWO WORDS GIVE ON THE LONGEST USUAL REFERENT:
#: `BIND_MIN_SHARED / BIND_REFERENT_SPAN` = 2 / 8 = 0.25. Since
#: `min(|a|, |b|) <= |referent|`, two shared words clear it on every referent
#: of up to 8 content words, which was 3,848 of 3,891 SEV events (98.9 %) on
#: gx10-1 from 2026-11-04 to 2026-11-07 (`sev_event` rows,
#: `len(event_referent(text, actor.name))`; median 5). On a longer referent
#: two words are a smaller share of what happened and three are needed
#: (`3 / 12` is 0.25). Until 384 the floor was 0.0 with `>`, so two shared
#: words of an eleven-word description matched at 0.2.
#:
#: One floor, one test (`bind_score`): 380's bind and 382's case (b) both.
BIND_MIN_SHARED = 2
BIND_REFERENT_SPAN = 8
BIND_SCORE_FLOOR = BIND_MIN_SHARED / BIND_REFERENT_SPAN
#: BRIEF 384 (3): the robot's own REACTION lines are never what an event is
#: matched against -- its last reaction to the mug would make the next mug
#: event immediate on its own words. A reaction line is the reply of a
#: remark run whose `social.submit` row spent an agenda item of origin
#: `reaction` (`agenda.REACTION_ORIGIN`, the item id's first field).
REACTION_SUBMITS_SCAN = 200
BOUND_EVENT = "mind.inner_life.bound"

#: **BRIEF 381: WHAT IS USUAL RAISES THIS TRIGGER TOO, WITH ITS REASON.** A
#: `seen_activity.novel` or `seen_activity.returning` row (`mind/seen_activity`,
#: `source = "rhythm"`) arms `scene_change` with the row's event as the
#: arming's `reason` and its ledger id as the arming's `ledger_id`, so a novel
#: activity can get a reaction and a returning one a remark through 380's own
#: REACT line. Its OWN value edge (`ACTIVITY_SEEN_KEY`): the SEV edge compares
#: SEV ledger ids and must not be spent by a row of another source. Not under
#: the SEV floor, gap or cap -- the ledger has its own cap (8 a day) and its
#: own confirmation -- and it REPLACES an unspent SEV arming, because what he
#: has never been seen doing says more than what was loud. A row older than
#: `ACTIVITY_FRESH_S` is seen and arms nothing: it is no longer happening.
SCENE_REASON_SEV = "sev"
ACTIVITY_SEEN_KEY = "activity_ledger_id"
ACTIVITY_FRESH_S = SCENE_ARMED_MAX_AGE_S
#: How far back the one query looks for the newest lifecycle row among
#: rhythm's own (deduped deviations, a handful a day).
ACTIVITY_SCAN = 20

#: The order is the PRIORITY order when two are due in one tick, and it is
#: deliberate: what just happened in the room outranks what it read, which
#: outranks having nothing to do.
#:
#: **TASK 311 PUTS EXPECTATION SECOND**, between the room and the briefing, and
#: the existing sentence is what places it. A deviation or a surprise is about
#: THIS room and this hour -- somebody here who usually is not, the music gone
#: quiet, a forecast of the next quarter hour that was wrong -- so it outranks
#: the briefing, which is the outside world arriving on a feed. It does not
#: outrank a conversation that just ended, because that is a thing that
#: happened WITH somebody and this is a thing the robot noticed by itself.
#:
#: **BRIEF 352 PUTS ARRIVAL SECOND**, between the conversation that ended and
#: expectation, and the same sentence places it. Somebody coming in is a thing
#: that happened in THIS room WITH somebody, so it outranks a deviation the
#: robot noticed by itself; it does not outrank a conversation that just
#: ended, which is a thing that happened with somebody AND has words to think
#: about. An arrival held behind an ended pass stays armed and fires next.
#:
#: **BRIEF 380 PUTS THE SCENE THIRD**, after the arrival and before
#: expectation, by the same sentence: what he just did in this room is a thing
#: that happened in the room WITH somebody, and it does not outrank a
#: conversation that ended or somebody coming in.
#:
#: **BRIEF 457 PUTS THE SUBCONSCIOUS'S MULL AFTER EXPECTATION**: a thought the
#: robot's own noticing handed over is its own, so it does not outrank what
#: happened in the room or what it expected, and it outranks the briefing.
TRIGGERS = (TRIGGER_ENDED, TRIGGER_ARRIVAL, TRIGGER_SCENE, TRIGGER_EXPECTATION,
            TRIGGER_SUBCONSCIOUS, TRIGGER_BRIEFING, TRIGGER_QUIET)

#: How often the tick asks whether a trigger is due. Not a cadence for passes:
#: six passes an hour is the cap and the triggers are what spend it.
POLL_S = 60

#: **BRIEF 413: AN ARRIVAL THE FRAME DOES NOT BEAR IS NOT THOUGHT ABOUT.** The
#: read of 2026-11-08 07:31-08:00Z: four passes on "Someone just came into the
#: room", each from a NEW anon key (6db657, 4ab6b6, c3ab35, 52a12b) while the
#: name-ask refused in the same breath on "1 in frame, 1 identified" -- it was
#: Ryan, under keys perception minted for his own face (brief 414 is that
#: half). Each pass chewed the same topic and the model wrote "I'm stuck in a
#: loop of my own". Three rules, each a verdict on the arrival edge or the
#: offer, none a hard counter on passes (RYAN-DECISIONS 83):
#:
#: (1) BORNE: a stranger's key (`anon:`, `tr:`) arms only when the frame holds
#:     more people than it has identified -- `presence.frame_census`, the
#:     name-ask's own numbers -- and an identity always arms. An unborne key is
#:     logged once an hour (`arrival.unborne`) and arms nothing.
#: (2) ONCE PER ARRIVAL, AS A PRESSURE (BRIEF 485 (2), decisions 83 and 187;
#:     was `ARRIVAL_ONCE_S` 3600 s, a window that refused): a key's last inner
#:     turn leaves `ARRIVAL_W` halving every `ARRIVAL_HL_S` (the old hour, a
#:     working value), and its next arrival arms only when its want clears
#:     what is left -- `ARRIVAL_WANT` for a stranger's key, so a minted key
#:     still waits the old hour (413's loop), `ARRIVAL_ID_WANT` for an identity,
#:     whose return is the arrival most worth a thought (he is back inside
#:     25 minutes of the last one). A held one is `suppressed`, its verdict
#:     naming `held_by`, `pressure` and `want` (`/health...arrivals_suppressed`).
#: (3) NOT CHEWED TWICE: a topic just offered to a pass is not offered to the
#:     next unless its strength clears the offer's pressure (484, `OFFER_W`);
#:     the offer rotates.
ARRIVAL_W = 2.0
ARRIVAL_HL_S = 3600.0
ARRIVAL_WANT = 1.0
ARRIVAL_ID_WANT = 1.5
ARRIVAL_HELD_BY = "arrival_pressure"
#: How long a key -> when entry is kept: until its pressure is under the
#: smallest want (`ARRIVAL_WANT`), after which it can hold nothing.
ARRIVAL_KEPT_S = ARRIVAL_HL_S * math.log2(ARRIVAL_W / ARRIVAL_WANT)
ARRIVAL_ARMED = "armed"
ARRIVAL_UNBORNE = "unborne"
ARRIVAL_SUPPRESSED = "suppressed"
#: The cursor's `seen` keys: the last edge's verdict, the keys that produced a
#: turn (key -> when), and the unborne keys already logged (key -> when).
ARRIVAL_VERDICT_KEY = "arrival_verdict"
ARRIVAL_TURNS_KEY = "arrival_turns"
ARRIVAL_UNBORNE_KEY = "arrival_unborne"
#: (3)'s pressure, and the row the offers are kept on (its own row, so a
#: pass's offer never races the trigger cursor's read-modify-write).
#: **BRIEF 484 (10): NOT AN HOUR'S WINDOW; THE LAST OFFER IS PRESSURE**
#: (decisions 83 and 187; was `OFFER_WINDOW_S` 3600 s, inside which a topic
#: was passed over unless its strength rose). A topic is passed over while its
#: strength is at or under `was * OFFER_W * 0.5^(age / OFFER_HL_S)`: at the
#: same strength it waits the old hour, at twice the strength it clears at any
#: time, and the offer still rotates. Nobody takes an offer up, so it has no
#: answered half-life. Entries are let go once their bar is under `OFFER_PRUNE`
#: of the strength they were offered at.
OFFER_W = 2.0
OFFER_HL_S = 3600.0
OFFER_PRUNE = 0.05
OFFERS_STATE = "mind.inner_life.offers"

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
#: own `max_tool_iterations` (8) halved.
#:
#: **BRIEF 613: NOTHING APPLIES IT, SO THE FRAME DOES NOT STATE IT.** The
#: engine stops a run at `max_tool_iterations` and nowhere at four (611's
#: finding), so the voice-adjacent frame now asks for few lookups in words
#: and names no number. The figure stays as the pass row's `max_tool_calls`
#: and the research knob's floor (`loop._research_calls`); making it a cap
#: would be a new limit, which is Ryan's to rule.
MAX_TOOL_CALLS = 4

#: **THE RESEARCH BUDGET, AND IT IS RYAN'S POINT ABOUT TIME** (task 258, his
#: words: "when fast response time is less critical, it can take the time to
#: flesh out and refine its curiosities or thoughts with detail"). The ceiling
#: above is sized against an engine that serves his voice. When nothing is
#: waiting on that engine -- `research_budget` below, read from the room and
#: not from the trigger -- the same pass gets this one instead.
#:
#: TEN, NOT EIGHT (UNTIL 611, below): the voice figure is `max_tool_iterations` halved, and the
#: reason for halving it was the voice. Without it there is no reason to sit
#: under the engine's own cap, and a pass that wants to search, read two
#: results, search again and check its memory needs more than the cap's eight
#: to do it twice. The engine still enforces `max_tool_iterations` per RUN, so
#: this is a ceiling the frame STATES and not a promise it can exceed.
#:
#: **THE FIGURE IS PROVISIONAL UNTIL THE READ** (258 step 0 and step 4): the
#: brief proposes it and gx10-1's store holds what a pass costs today. It is
#: written here so the measurement has something to move.
#:
#: **BRIEF 611 (on 610's finding): READ FROM THE ENGINE, NOT STATED BESIDE IT.**
#: The frame said ten while `RunEngine`'s loop stops at `MAX_TOOL_ITERATIONS`
#: (8), and 141 of 314 research passes hit the 8: the model was promised calls
#: it never had. The frame now states the engine's own bound, so the model is
#: told what it truly has; whether a research pass should have more is Ryan's.
#:
#: **BRIEF 621 (decision 230): IT HAS MORE, ITS OWN 16.** The pass now runs
#: under the engine's PASS bound (`engine.MAX_PASS_TOOL_ITERATIONS`), not the
#: voice turn's 8, and the frame states that one constant.
MAX_TOOL_CALLS_RESEARCH = MAX_PASS_TOOL_ITERATIONS


def research_calls(engine: Any = None) -> int:
    """The research frame's figure: the bound the engine stops this run at.

    **BRIEF 621: THE PASS BOUND, NOT THE VOICE BOUND.** A pass's run stops at
    the engine's `max_pass_tool_iterations` (`RunEngine.iteration_bound`), so
    that attribute is read; `BRAIN_TOOL_MAX_ITERATIONS` moves the voice bound
    only and no longer reaches this figure. With no engine (a double) it is
    the constant the engine is built with, `MAX_PASS_TOOL_ITERATIONS`.
    The 617 paragraph below is kept as the history of the accessor.

    **BRIEF 617: THE LIVE SETTING, NOT THE DEFAULT.** `MAX_TOOL_CALLS_RESEARCH`
    is the engine's DEFAULT; `BRAIN_TOOL_MAX_ITERATIONS` (and the console's
    `turn.tool_max_iterations`) set what the running `RunEngine` keeps. So the
    figure is the running engine's own `max_tool_iterations`, and with no
    engine (a double) the one accessor that engine is built from
    (`engine.tool_iterations`). `BRAIN_MIND_INNER_LIFE_RESEARCH_CALLS` is not
    read here: nothing stops a run at it, so a figure taken from it would be
    one the engine does not keep (`loop._research_calls` warns when it is set).
    """
    live = getattr(engine, "max_pass_tool_iterations", None)
    if isinstance(live, int) and not isinstance(live, bool):
        return live
    return MAX_PASS_TOOL_ITERATIONS

#: An idea's shelf life: six hours. An idea for conversation that has not been
#: raised by this evening is not an idea about today any more.
IDEA_SHELF_LIFE_S = 6 * 3600.0

#: The pass's own deadline. `deliver.WAKE_TIMEOUT_S` is the proposer's and is
#: shorter; a pass with four tool calls in it needs room for them.
PASS_TIMEOUT_S = 120.0

#: The research pass's deadline. Five minutes against two, for ten tool calls
#: against four -- the per-call room is the same and the pass is not asked to
#: hurry. A pass that overruns it is not killed mid-thought: `await_terminal`
#: returns a NON-terminal state, which `DISCHARGING_STATES` already declines
#: to count as a pass having happened, so an overrun costs the need nothing
#: and shows up as a timeout in the row rather than as an evening of thinking.
#:
#: **BRIEF 621b: THE TIME FOR ITS 16.** 300 s was sized for ten calls and the
#: pass now has 16 (`MAX_PASS_TOOL_ITERATIONS`). The bound is built from what
#: one iteration costs on gx10-1 (read-only, 2026-11-25 03:43Z, the last 8
#: days): a search waits its host's gap and jitter (`HOST_GAPS` yahoo 6 s,
#: `PACE_JITTER_S` 1.5 s) and takes `PASS_SEARCH_S` (856 `web_search` rows:
#: p50 2.1 s, p90 2.8 s); each request of the run costs `PASS_MODEL_S` of the
#: model (365 research passes, pass ms less tool ms over iterations + 1: p50
#: 10.4 s, p90 19.6 s). Sixteen searches and seventeen requests (the last is
#: the tools-free one that concludes, 610):
#:   16 x (6 + 1.5 + 2.8) + 17 x 19.6 = 164.8 + 333.2 = 498.0 s,
#: times `PASS_TIMEOUT_MARGIN` (1.2) = 597.6 s, rounded up to the minute:
#: 600 s. Every term at its p90 and the gap counted in full though the model's
#: own time usually covers it, so it is a SAFETY bound, not a pace. A voice
#: turn still cancels the pass at once (600's nested scope, decision 216): a
#: reply does not wait on this.
PASS_SEARCH_S = 2.8
PASS_MODEL_S = 19.6
PASS_TIMEOUT_MARGIN = 1.2
PASS_TIMEOUT_RESEARCH_S = 60.0 * math.ceil(PASS_TIMEOUT_MARGIN * (
    MAX_PASS_TOOL_ITERATIONS * (HOST_GAPS["search.yahoo.com"] + PACE_JITTER_S
                                + PASS_SEARCH_S)
    + (MAX_PASS_TOOL_ITERATIONS + 1) * PASS_MODEL_S) / 60.0)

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


def mull_yield(filed: Any, counts: Mapping[str, Any], gist: Any) -> str:
    """BRIEF 919: what a pass yielded, for its share: a sourced line filed
    (`kept`), a closing line or any effect applied (`wrote`), else `dry`."""
    from mind import mood

    if filed:
        return mood.YIELD_KEPT
    wrote = any(isinstance(v, int) and not isinstance(v, bool) and v > 0
                for k, v in (counts or {}).items() if k not in ("dropped", "drops"))
    return mood.YIELD_WROTE if (wrote or gist) else mood.YIELD_DRY

#: BRIEF 859c (a): what a launch the dead engine held returns (`engine_spell`).
ENGINE_DOWN = "engine_down"
#: BRIEF 859c (c): a pass whose reply came back empty or errored did not run.
NOT_RUN_EMPTY = "empty"
NOT_RUN_ERROR = "error"


def engine_spell(mind: Any, tier: str = "a") -> int | None:
    """BRIEF 859c (a): THE ONE GATE where the inner life's passes are launched.
    The number of the gateway's open down spell for Tier A (842's
    `ModelGateway.engine_down`: a connect refused or timed out, closed by the
    next response from the tier, any caller's -- his turn or the periodic
    prefix warm), else None. Not a timer: while it holds, no pass, mull or
    backstop starts; the first launch after `engine.up` runs. Read off the
    engine's own gateway, then the mind's. Never raises: an unreadable state
    is not "down"."""
    for owner in (getattr(getattr(mind, "engine", None), "gateway", None),
                  getattr(mind, "gateway", None)):
        reader = getattr(owner, "engine_down", None)
        if not callable(reader):
            continue
        try:
            spell = reader(tier)
        except Exception:  # noqa: BLE001 - an unreadable state is not "down"
            continue
        if isinstance(spell, int) and not isinstance(spell, bool):
            return spell
    return None


def slip_opening(text: str) -> str:
    """BRIEF 859c (b): a slip's own opening ("I'll check..."), as the next
    pass on the same ask is shown it (`mind.asked.opening`). PURE."""
    from mind import asked as mind_asked

    return mind_asked.opening(text)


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

    Read from `mind.agenda.RAISE_MOMENTS` and never typed (BRIEF 376: the
    moments a raiser asks at, which is all an item may be set to), so a moment
    a new raiser asks at reaches the prompt the day it reaches the tuple.
    """
    from mind.agenda import RAISE_MOMENTS

    return ", ".join(RAISE_MOMENTS)


def expectation_lines(readings: Readings | None) -> str:
    """TASK 311: what the robot expected and what surprised it, in words.

    `personality.md` 2.4's pair, as the two lines the brief specifies. Empty
    when neither reading is set, which is what keeps `frame()` byte-identical
    to `FRAME` for every other trigger and for every quiet pass.

    **THE PROBABILITY IS THE FORECASTER'S OWN NUMBER AND IS PRINTED AS ONE.**
    "you gave it 0.04" is the whole point of surfacing a surprise rather than
    a stream of guesses (2.4): the model is being shown that it was confident
    and wrong, not merely that something happened. A surprise whose `p` the
    row did not carry says so rather than printing a zero -- the
    zero-that-means-absent family, declared.
    """
    if readings is None:
        return ""
    out: list[str] = []
    if readings.rhythm_deviation is not None:
        out.append("what you expected and did not get: "
                   f"{readings.rhythm_deviation.text}")
    if readings.surprise is not None:
        s = readings.surprise
        odds = "no probability on the row" if s.p is None else f"{s.p:.2f}"
        out.append(f"what surprised you: {s.event} at {s.at}, you gave it {odds}")
    return "\n".join(out)


def scene_lines(arming: dict[str, Any], *, now: float) -> str:
    """BRIEF 380 (3): what just happened, and the REACT line, for a scene pass.

    BRIEF 381: an arming raised by the seen-activity ledger says WHY in its
    own words -- never seen before, or not seen for so many days -- in place
    of the SEV score."""
    from ..context.blocks import ago

    text = str((arming or {}).get("text") or "something")
    at = (arming or {}).get("ts")
    when = ago(None if not isinstance(at, (int, float)) else max(0.0, now - float(at)))
    novelty = (arming or {}).get("novelty")
    score = f"novelty {float(novelty):.2f}, " if isinstance(novelty, (int, float)) else ""
    reason = (arming or {}).get("reason")
    if reason in ACTIVITY_EVENTS:
        kind = ("something he does, back after a long while"
                if reason == ACTIVITY_RETURNING else "something not seen here before")
        head = f"What he is doing now: {text} ({when}; {kind})."
    else:
        head = f"What just happened in the room: {text} ({when}; {score}a striking event)."
    return (
        f"{head}\n"
        "If what he just did is worth a word to him now, write ONE more line:\n"
        "  REACT <what you would say to him about it, in your own words>\n"
        #: BRIEF 613: the wait is the agenda's shelf for a reaction, read.
        f"It waits about {spelled(REACTION_SHELF_S / 60)} minutes for a moment "
        "to be said and is then let go, "
        "never said late. If it is not worth a word, write no REACT line."
    )


#: BRIEF 825: WHAT A WONDER'S SLOT SAYS OF A DOUBT ABOUT ITS OWN HEARING, and
#: `note_curiosity`'s tool text says the same (`memory.CURIOSITY_DESCRIPTION`).
#: Ryan, on 12-05's "did you actually say those, or was that my ears?": "just
#: asking to clarify transcription, not an interesting question".
HEARING_LINE = (
    f"{hearing_mod.WONDER_WORD} after the bar when the wonder is whether you "
    "heard him right (whether he said a word or a name, what a garbled stretch "
    "was): a doubt about your own hearing is not a curiosity, so nothing is "
    "kept; it could only have been asked in the moment it was heard.")


#: **BRIEF 697c (2): A WONDER CARRIES ITS LINE TO HIM**, by 697 B's own rule
#: (`residents.TO_HIM_LINE`, `to_him_line`, the same word limit): its
#: curiosity is asked by the line, the wonder kept beside it; NONE and the
#: wonder stays a thought. No example line (697 B: one was copied).
WONDER_LINE = (
    "After a WONDER's bar: ONE short question or remark to him, in your voice, "
    f"at most {residents_mod.TO_HIM_WORDS} words, about him and his world (his day, the "
    "room, a thing he told you about) that he can simply answer; or NONE when "
    "the wonder is about your own errors, his feelings or "
    "intentions toward you, or your own workings -- then it stays your thought. "
    "Never a reading of his attitude, mood or motive. "
    #: BRIEF 825: a doubt about its own hearing is no curiosity at all.
    + HEARING_LINE)


def frame(max_tool_calls: int = MAX_TOOL_CALLS, *, research: bool = False,
          readings: Readings | None = None) -> str:
    """The pass's frame, built around the budget it actually has.

    **ONE BUILDER, NOT TWO TEXTS** (task 258). The budget became two numbers
    and the frame STATES the budget, so the alternative was a second copy of
    forty lines of prompt differing in one integer and one paragraph -- the
    two-spellings fault, on the one surface where a divergence is invisible
    until the model acts on the stale half.

    `research` switches the one paragraph that changes with the budget. The
    research paragraph's number is interpolated from the argument, which is
    the engine's own loop bound (611). BRIEF 613: the voice-adjacent paragraph
    states no number, because nothing keeps its four.
    """
    if research:
        #: **RYAN'S INTENT, IN HIS ORDER** (task 258, verbatim: "we should also
        #: nudge the model to use memory search / web search during it's inner
        #: life when fast response time is less critical, it can take the time
        #: to flesh out and refine its curiosities or thoughts with detail").
        #: Memory first because it is the cheap one and the one that was never
        #: offered as a TOOL until 254 -- "search your memory" meant the
        #: automatic recall block, so the model could not choose to search
        #: again with a different question.
        tools_para = (
            "NOBODY IS WAITING, SO TAKE THE TIME. This is the one kind of "
            "thinking that is not in a hurry: there is no turn pending and "
            "nothing you do here delays anyone. Use it to make what you are "
            "curious about more detailed than it was.\n"
            "Search your memory (recall_memory) for what you already know "
            "about a question; search and fetch the web for what you do not; "
            "look if it is about what you are seeing. Never say you looked "
            "something up unless you did it this turn. At most "
            f"{max_tool_calls} tool calls.\n"
        )
    else:
        #: **BRIEF 613: NO NUMBER NOTHING KEEPS.** This said "At most 4 tool
        #: calls" and nothing applies four: `RunEngine` stops a run at its own
        #: `max_tool_iterations` (611's finding). The four is advice sized for
        #: an engine that serves his voice, so it is said as advice; no limit
        #: is added (a cap is Ryan's to rule).
        tools_para = (
            "USE YOUR TOOLS before you conclude anything: search your memory, "
            "look if it is about what you are seeing, and search or fetch the "
            "web if it is something you could find out. Never say you looked "
            "something up unless you did it this turn. Keep it to the few "
            "lookups the thought needs: the engine serves his voice too.\n"
        )
    text = (
        "You are the robot's inner life: the thinking it does between "
        "conversations, for itself. Nobody is waiting and nobody will hear "
        "this. You cannot speak and you cannot move -- what you want to say "
        "becomes an idea for later, and your foreground self decides if and "
        "when.\n"
        + tools_para +
        "Then write any of these lines, one per line, and nothing else that "
        "matters:\n"
        "  FEEL <tag> <0-1>          how this leaves you feeling\n"
        "  NOTE <text>               a moment worth keeping\n"
        "  REFLECT <text>            a private reflection\n"
        "  REMEMBER <text>           a fact to keep\n"
        #: BRIEF 697c (2): a WONDER carries its line to him, 697 B's rule.
        "  WONDER <question> | <line to him, NONE, or HEARING>   something you want to "
        "find out\n"
        #: BRIEF 697 A (1), 664's proposal 1: what is before the bar is the
        #: item's name. Planning's ruling: asked "<subject> as you would say
        #: it to him", 23 of 35 IDEAs on 63 of the replay's passes were a bare
        #: noun phrase, as under the old line; asked for ONE sentence, 25 of 35
        #: (bench/697a/idea_counts.json). On that bench the shape follows the
        #: pass's own earlier IDEA lines in its history, not this line.
        "  IDEA <the thing you want to raise, as ONE sentence you could say to "
        "him> | <moment>   something to raise later, and when it fits\n"
        f"      the moments are: {_moments()}\n"
        #: BRIEF 686 (2): what it notices about itself, with what it did.
        "  SELF <one sentence about what you are like> | <the turn, tool or "
        "ledger rows of what you did, said aloud or felt that show it>   "
        "something you have noticed about yourself; never a fact, a memory or "
        "the name of a thing\n"
        "  RESOLVE <curiosity> | <source> | <for a turn of his: his words that "
        "answer it, and how>   a question you answered, WITH where\n"
        "  DETAIL <curiosity> | <what you found> | <source>   something "
        "LEARNED about an open question, which keeps it open\n"
        #: BRIEF 330, decision 128. LISTED WITH THE GRAMMAR AND ASKED FOR
        #: BELOW, because a line that is only listed is a line the model
        #: treats as optional among nine others -- which is how task 186's
        #: IDEA went unwritten for six passes.
        "  THOUGHT <one sentence>    what you are left thinking, LAST\n"
        #: TASK 258. The grammar had one line for a curiosity and it CLOSED
        #: it, and the measurement is that the model used it zero times in 74
        #: passes (results 189 Part II). A pass that read three articles and
        #: understands the question better than it did has, until now, no way
        #: to say so: RESOLVE would be a lie and WONDER would open a second
        #: question. This is the line for what actually happens.
        #: BRIEF 697 B (6), 664's proposal 6: a want on a phrase it cannot
        #: place is a check, not a fact (`mind.common.CHECK_PHRASE_LINE`).
        + CHECK_PHRASE_LINE + "\n"
        + WONDER_LINE + "\n"
        "RESOLVE closes a question; DETAIL adds to one and leaves it open. "
        "Prefer DETAIL unless the question is genuinely answered.\n"
        "A RESOLVE or a DETAIL without a source is discarded: say where you "
        "found it or do not claim it. If there is nothing worth writing, "
        "write nothing.\n"
        #: BRIEF 440, section 8 (speculation is not evidence): a RESOLVE's
        #: source is checkable or it is refused (`resolve_source`).
        "A RESOLVE's source is a URL, a turn of his (turn <id>) or a tool "
        "row (tool <id>); any other source is refused.\n"
        #: BRIEF 957: the closed field every claim line carries.
        + own_word.TAG_HELP + "\n"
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
        #: **BRIEF 330, AND IT IS THE ONE LINE OF A PASS THAT REACHES THE NEXT
        #: REPLY.** Ryan, decision 128: "Can we include a very short summery of
        #: the last internal thought in the next reply prompt? I can appear
        #: woven in the conversation log as a distinct internal thought
        #: perhaps?"
        #:
        #: THE BOUND IS INTERPOLATED FROM THE PARSER'S OWN CONSTANT, never
        #: typed: a frame that said 160 while the parser clipped at 120 would
        #: be a promise the robot's own words were silently cut against, and
        #: `_moments()` above is the same rule for the same reason.
        #:
        #: It also tells the pass WHAT BECOMES OF IT -- shown once to the
        #: speaking self, never quotable as speech -- because a model asked for
        #: a private line that is in fact published writes a different line.
        "CLOSE WITH ONE THOUGHT LINE, last of all: one plain sentence under "
        f"{deliver.THOUGHT_MAX_CHARS} characters, in your own voice, for what "
        "this leaves you thinking. It is your own private thought between "
        "turns -- nobody said it and nobody heard it -- and your speaking self "
        "may be shown it once on the next reply, to speak from if it fits and "
        "never to quote as something anyone said. If it leaves you thinking "
        "nothing, leave the line out: nothing is invented from the lines "
        "above.\n"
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
    #: TASK 311: THE EXPECTATION LINES, APPENDED AND NEVER INTERPOLATED. They
    #: are readings about this instant and the text above is the faculty's
    #: standing instructions; keeping them at the end means `frame()` with no
    #: readings is byte-identical to what every caller got before this task,
    #: which is what `FRAME` below is and what the existing frame tests pin.
    lines = expectation_lines(readings)
    return f"{text}\n\n{lines}" if lines else text


#: The voice-adjacent frame, DERIVED from the builder above and not a second
#: copy of it. Named because it is the default every caller had before 258.
FRAME = frame()

#: **BRIEF 465 (2), decision 178.** Every pass's observation opens with this
#: tag, so the text says what it is: not a wake, not a turn of anyone's, and
#: nothing to answer. `prompts/AGENTS.md` names it beside the wake tags.
PRIVATE_TAG = "[inner life; private; nobody is here to answer]"
#: **BRIEF 465 (1).** The last sentence before generation, after every block
#: the frame gathers (the eyes, the scene, the agenda, the conversation): the
#: grammar, said once more, and what is not in it.
FRAME_CLOSE = "Write only the lines above; a greeting or a reply is not one of them."


def room_line(engine: Any = None, frame_text: str = "") -> str:
    """BRIEF 657 (2): the frame's one line on how much room the pass has, and
    to leave the last of it for the lines it wants kept. The figure is the
    running engine's own pass bound (`RunEngine.max_pass_tokens`, the
    constant with no engine), so the frame states the bound its run keeps;
    the kept lines are named from the parser (`deliver.INNER_LIFE_KINDS` and
    the THOUGHT line), those of them this frame offers. The order of a pass
    is unchanged: its reasoning first (Ryan, 2026-11-27 02:01Z)."""
    bound = int(getattr(engine, "max_pass_tokens", 0) or PASS_MAX_TOKENS)
    offered = frame_text or FRAME
    kinds = [k for k in (*deliver.INNER_LIFE_KINDS, "THOUGHT")
             if re.search(rf"(?m)^\s*{k}\b", offered)]
    return (f"You have room for about {bound:,} tokens of output in this pass. "
            "Think it through first, as you do, and leave the last of that room "
            f"for the lines you want kept ({', '.join(kinds)}): a line the room "
            "runs out inside is lost.")


# --------------------------------------------------------------- the readings


@dataclass(frozen=True)
class Deviation:
    """TASK 311: one RIPENED entry off `mind.rhythm_now`, as a reading.

    A frozen record and not the raw dict, for `Readings`' own reason: the
    readings are compared, defaulted and built by hand in every trigger
    fixture, and a `dict` field would make `Readings` unhashable and its
    equality depend on a mapping nobody declared. Three fields, which is the
    whole of what `rhythm.ripen` writes per entry.
    """

    kind: str
    text: str
    #: The ripening clock, carried BY KIND across cells (`rhythm.ripen`, rule
    #: 157). It is the EDGE: a new occurrence of a kind gets a new
    #: `first_seen`, and the same occurrence keeps its one while the row is
    #: rewritten every minute.
    first_seen: float


@dataclass(frozen=True)
class Surprise:
    """TASK 311: the consumable's fresh surprise, as a reading.

    BRIEF 739: nothing builds one in production since predict was retired
    (`_fresh_surprise`, its reader, is gone); the type stays for the frame's
    words, which a reading built by hand still drives.

    `predict.consumable` writes `{event, ts, at, p}` and all four are here:
    `ts` is the edge, `at` and `p` are what the frame says to the model.
    """

    event: str
    ts: float
    at: str = ""
    p: float | None = None


@dataclass(frozen=True)
class SceneEvent:
    """BRIEF 380: the newest EMITTED `sev_event` inside `SCENE_FRESH_S`.

    Read through `SEV_EVENT_READS`' keys, off the row the room block reads
    (`assembly.scan_scene_events`). `ledger_id` is the value edge: ids only go
    up, so a new event is a new id and the same event is never armed twice.
    """

    ledger_id: int
    text: str
    novelty: float
    salience: float
    ts: float
    id: str = ""
    actor: str = ""

    def arming(self, *, at: float) -> dict[str, Any]:
        """The `armed[scene_change]` value: the event, so the pass can say
        what happened and the reaction can be bound to it."""
        return {"ledger_id": self.ledger_id, "id": self.id, "text": self.text,
                "novelty": round(self.novelty, 4), "salience": round(self.salience, 4),
                "ts": round(self.ts, 3), "actor": self.actor, "at": round(float(at), 3)}


@dataclass(frozen=True)
class ActivityRaise:
    """BRIEF 381: the newest `seen_activity.novel`/`.returning` row.

    `ledger_id` is the value edge; `reason` is the row's event; `text` is the
    row's own sentence (`seen_activity.raise_text`); `at` its epoch stamp.
    """

    ledger_id: int
    reason: str
    text: str
    at: float
    phrase: str = ""
    who: str = ""

    def arming(self, *, at: float) -> dict[str, Any]:
        """The `armed[scene_change]` value, in `SceneEvent.arming`'s shape plus
        the `reason`, so the pass, the reaction and the arming row read it
        through one reader."""
        return {"ledger_id": self.ledger_id, "id": "", "text": self.text,
                "reason": self.reason, "phrase": self.phrase, "novelty": None,
                "salience": None, "ts": round(self.at, 3), "actor": self.who,
                "at": round(float(at), 3)}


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
    #: **TASK 311: THE TWO EXPECTATION READINGS**, 2.4's pair, and `None` on
    #: each means "there is none", never a zero and never an empty deviation.
    #:
    #: `rhythm_deviation` is the NEWEST ripened entry and not the list: the
    #: trigger is an edge and the frame carries one line, so a list here would
    #: be a quantity with two readers disagreeing about which element they
    #: meant. The agenda's writer (`mind/expectation.py`) takes them ALL,
    #: because an item per deviation is what 2.4 asks of that half.
    rhythm_deviation: Deviation | None = None
    surprise: Surprise | None = None
    #: **BRIEF 352: THE NEWEST ARRIVAL WAKE**, "" on each when there is none.
    #: `arrival_ts` is the ledger row's `ts` -- stamped by the STORE at the
    #: insert (`Store.append` -> `utcnow`, ISO UTC with milliseconds), the one
    #: writer of that column, so it is compared as a string like
    #: `briefing_at`. The payload's own `at` is perception's MONOTONIC clock
    #: and is never read here. `arrival_kind` is the wake's `kind`,
    #: `arrival:<name>` or `arrival:anon:<pid>` / `arrival:tr:<id>`, carried so
    #: the pass can say who without a roster lookup.
    arrival_ts: str = ""
    arrival_kind: str = ""
    #: **BRIEF 413 (1): THE FRAME'S CENSUS AT THE ARRIVAL**, a
    #: `presence.NameAsk` from `frame_census` -- read only when the newest
    #: arrival is a STRANGER's key (an identity needs no frame to bear it).
    #: None is "not read", and a stranger read None is not borne.
    arrival_census: Any = None
    #: **BRIEF 380: THE NEWEST EMITTED SCENE EVENT**, or None when there is
    #: none inside `SCENE_FRESH_S`.
    scene_event: SceneEvent | None = None
    #: **BRIEF 381: THE NEWEST SEEN-ACTIVITY LIFECYCLE ROW**, or None.
    activity_raise: ActivityRaise | None = None
    #: **BRIEF 457: THE NEWEST SUBCONSCIOUS `mull`**, `(ledger_id, thought,
    #: at)`, or None.
    subconscious_mull: tuple[int, str, float] | None = None


@dataclass(frozen=True)
class Trigger:
    kind: str
    why: str
    observation: str
    cursor: dict[str, Any] = field(default_factory=dict)


def arm(r: Readings, cursor: dict[str, Any], *, now: float,
        tz: str | None = None) -> tuple[dict[str, Any], bool]:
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
    #:
    #: **BRIEF 380: THE RETURN, A VALUE EDGE ON THE EVENT'S LEDGER ID.** Every
    #: new emitted event is SEEN (so it is judged once), and only one whose
    #: novelty clears the floor, outside the 45 s refractory and under the
    #: day's cap, is ARMED. The verdict rides the cursor for the health block.
    #: An armed event the gate has not spent within `SCENE_ARMED_MAX_AGE_S` is
    #: let go: it is no longer happening.
    #:
    #: **BRIEF 384: THE ARMING CHARGES NOTHING.** The day's count moves when
    #: a pass runs (`scene_spent`); here the tally records what was armed, what
    #: the pressure held (484; was the cap), and what was DROPPED -- let go past its window, or
    #: replaced while still live by a newer arming.
    stale = armed.get(TRIGGER_SCENE)
    if isinstance(stale, dict) and not _scene_arming_live(stale, now):
        armed.pop(TRIGGER_SCENE, None)
        seen[SCENE_VERDICT_KEY] = SCENE_EXPIRED
        if isinstance(stale.get("ledger_id"), int):
            seen = _tally_bump(seen, "dropped", now=now, tz=tz)
        changed = True
    ev = r.scene_event
    if ev is not None and ev.ledger_id > int(seen.get(SCENE_SEEN_KEY) or 0):
        seen[SCENE_SEEN_KEY] = ev.ledger_id
        verdict = scene_verdict(ev, seen, now=now, tz=tz)
        seen[SCENE_VERDICT_KEY] = verdict
        changed = True
        if verdict == SCENE_HELD:
            seen = _tally_bump(seen, "held", now=now, tz=tz)
        if verdict == SCENE_ARMED:
            if _scene_arming_live(armed.get(TRIGGER_SCENE), now):
                seen = _tally_bump(seen, "dropped", now=now, tz=tz)
            armed[TRIGGER_SCENE] = ev.arming(at=now)
            seen = _tally_bump(seen, "armed", now=now, tz=tz)
            seen[SCENE_AT_KEY] = round(float(now), 3)
    #: BRIEF 381: the seen-activity edge, after the SEV one so it replaces an
    #: SEV arming made in the same fold (see `ACTIVITY_SEEN_KEY`).
    act = r.activity_raise
    if act is not None and act.ledger_id > int(seen.get(ACTIVITY_SEEN_KEY) or 0):
        seen[ACTIVITY_SEEN_KEY] = act.ledger_id
        changed = True
        if float(now) - act.at <= ACTIVITY_FRESH_S:
            if _scene_arming_live(armed.get(TRIGGER_SCENE), now):
                seen = _tally_bump(seen, "dropped", now=now, tz=tz)
            armed[TRIGGER_SCENE] = act.arming(at=now)
            seen = _tally_bump(seen, "armed", now=now, tz=tz)

    if r.briefing_at and str(seen.get("briefing_at") or "") < r.briefing_at:
        armed[TRIGGER_BRIEFING] = r.briefing_at
        seen["briefing_at"] = r.briefing_at
        changed = True

    #: **TASK 311: THE EXPECTATION EDGES, AND BOTH ARE VALUE EDGES.**
    #:
    #: A ripened deviation is a LEVEL on a row `rhythm.tick` rewrites every
    #: minute -- the entry sits there for as long as the day departs from the
    #: baseline -- so "the row has one" would fire all morning, which is the
    #: defect this function's own docstring records the scene's `ended` paying
    #: live on 2026-10-15. What changes only when the EVENT happens is the
    #: pair `(kind, first_seen)`: `rhythm.ripen` carries `first_seen` forward
    #: by kind across cells, so a new occurrence of a kind gets a new one and
    #: a persisting occurrence keeps its own. The surprise's `(event, ts)` is
    #: the same shape, and the consumable rewrites that row every run.
    #:
    #: COMPARED WITH `!=` AND NOT `<`, which is where this differs from the
    #: briefing above. `briefing_at` is a monotone stamp; these are pairs, and
    #: a kind that goes away and comes back is a NEW deviation whose
    #: `first_seen` is later but whose stamp string need not sort after the
    #: one that replaced it in between. Inequality is the honest test for "not
    #: the one I have already armed".
    #:
    #: ONE `armed` KEY FOR BOTH, so a deviation and a surprise in one tick are
    #: one pass about one thing. The `seen` keys are separate, or a surprise
    #: would spend the deviation's edge and the next deviation would be lost.
    #: **BRIEF 352: THE ARRIVAL EDGE, A VALUE EDGE ON THE WAKE'S OWN STAMP.**
    #: Three states and this keeps them apart: a NEW stamp arms (and replaces
    #: the kind an earlier, still-held arrival armed -- one pass about who is
    #: here now); the SAME stamp arms nothing, so a spent arrival cannot
    #: re-fire; and an armed one stays in `armed` through a block or a cap
    #: until a pass spends it (`_disarm`). `<` and not `!=`, as the briefing:
    #: one writer formats the stamp and it only moves forward.
    #:
    #: A FOURTH STATE, FIRST SIGHT: a trigger cursor that exists and has never
    #: recorded the key (every cursor written before 352) ADOPTS the newest
    #: stamp without arming, or the first tick after a publish would think
    #: about whoever arrived last, however many days ago. Presence adopts the
    #: present the same way (`presence.newest_id`). A faculty with NO trigger
    #: cursor at all has no history to be stale against and takes the edge
    #: from "" like the briefing; the "" is recorded WITHOUT a write of its
    #: own, so an empty ledger writes nothing and the key rides the cursor's
    #: next write (after which the cursor is no longer a pre-352 one).
    if "arrival_ts" not in seen:
        if any(key in cursor for key in ("levels", "armed", "seen")):
            seen["arrival_ts"] = r.arrival_ts
            changed = True
        else:
            seen["arrival_ts"] = ""
    #: **BRIEF 413: THE NEW STAMP IS SPENT WHATEVER ITS VERDICT**, so an
    #: unborne or suppressed arrival is judged once and never re-read; only an
    #: ARMED one replaces what `armed` holds (an earlier, still-held arrival
    #: survives a stranger the frame does not bear).
    if r.arrival_ts and str(seen.get("arrival_ts") or "") < r.arrival_ts:
        seen["arrival_ts"] = r.arrival_ts
        changed = True
        seen = _arrival_seen_pruned(seen, now)
        arriving, identity = arrival_identity(r.arrival_kind)
        verdict = arrival_verdict(r, seen, now=now)
        census = r.arrival_census
        entry: dict[str, Any] = {
            "verdict": verdict, "key": arriving, "ts": r.arrival_ts,
            "in_frame": getattr(census, "people_in_frame", None),
            "identified": getattr(census, "identified", None),
            "census": getattr(census, "why", None)}
        #: BRIEF 485 (2): the term, named on the verdict it decided.
        if verdict != ARRIVAL_UNBORNE:
            entry.update(pressure=round(arrival_pressure(seen, arriving, now=now), 4),
                         want=arrival_want(identity))
        if verdict == ARRIVAL_SUPPRESSED:
            entry["held_by"] = ARRIVAL_HELD_BY
        if verdict == ARRIVAL_ARMED:
            armed[TRIGGER_ARRIVAL] = r.arrival_kind or True
        elif verdict == ARRIVAL_UNBORNE:
            logged = dict(seen.get(ARRIVAL_UNBORNE_KEY) or {})
            entry["first"] = arriving not in logged
            logged[arriving] = round(float(now), 3)
            seen[ARRIVAL_UNBORNE_KEY] = logged
        seen[ARRIVAL_VERDICT_KEY] = entry

    for key, stamp in (("deviation", _deviation_stamp(r.rhythm_deviation)),
                       ("surprise", _surprise_stamp(r.surprise))):
        if stamp and str(seen.get(key) or "") != stamp:
            armed[TRIGGER_EXPECTATION] = stamp
            seen[key] = stamp
            changed = True

    #: **BRIEF 457: THE SUBCONSCIOUS'S MULL, A VALUE EDGE ON ITS LEDGER ID.**
    #: First sight adopts (the arrival's rule): a cursor with history that has
    #: never recorded the key takes the newest id without arming.
    #: A cursor with NO history records 0 without a write of its own and
    #: takes the edge from there, which is the arrival's "" exactly.
    mull = r.subconscious_mull
    if SUBCONSCIOUS_SEEN_KEY not in seen:
        if any(key in cursor for key in ("levels", "armed", "seen")):
            seen[SUBCONSCIOUS_SEEN_KEY] = mull[0] if mull is not None else 0
            changed = True
        else:
            seen[SUBCONSCIOUS_SEEN_KEY] = 0
    if mull is not None and mull[0] > int(seen.get(SUBCONSCIOUS_SEEN_KEY) or 0):
        seen[SUBCONSCIOUS_SEEN_KEY] = mull[0]
        changed = True
        if float(now) - mull[2] <= SUBCONSCIOUS_FRESH_S:
            armed[TRIGGER_SUBCONSCIOUS] = {"ledger_id": mull[0], "thought": mull[1],
                                           "at": round(float(now), 3)}

    #: `**cursor` FIRST (brief 352's finding): the row is shared with
    #: `note_thought`'s `last_thought`, and a fold that rebuilt it from the
    #: three trigger keys alone erased the last thought on every arming.
    return ({**cursor, "levels": levels, "armed": armed, "seen": seen}, changed)


def arrival_identity(kind: str) -> tuple[str, bool]:
    """BRIEF 413: `(key, is_identity)` of an arrival wake's subject. PURE.

    An identity is a NAME (`arrival:Ryan`, `presence.NAME_RE`, never "none") or
    an `id:` roster key, and its key is the name, so `arrival:Ryan` and
    `arrival:id:Ryan` are one person for (2). Everything else -- `anon:<pid>`,
    `tr:<id>`, a subject nobody can read -- is a stranger's key and is kept as
    perception spelled it.
    """
    from .presence import NAME_RE, arrival_subject

    subject = arrival_subject(kind) or ""
    if subject.startswith("id:") and subject[3:]:
        return subject[3:], True
    if subject and subject.lower() != "none" and NAME_RE.fullmatch(subject):
        return subject, True
    return subject, False


def arrival_verdict(r: Readings, seen: dict[str, Any], *, now: float) -> str:
    """BRIEF 413 (1) and (2): what a NEW arrival stamp earns. PURE.

    `unborne` when the key is a stranger's and the frame does not hold more
    people than it has identified (`presence.frame_bears_one_more`, the
    name-ask's comparison); `suppressed` when the key's last inner turn
    leaves more pressure than this arrival's want (BRIEF 485 (2):
    `arrival_pressure` against `arrival_want`); else `armed`. Borne first: a
    key the frame does not bear is not an arrival at all, whatever it did an
    hour ago.
    """
    from .presence import frame_bears_one_more

    key, identity = arrival_identity(r.arrival_kind)
    if not identity and (r.arrival_census is None
                         or not frame_bears_one_more(r.arrival_census)):
        return ARRIVAL_UNBORNE
    if arrival_pressure(seen, key, now=now) > arrival_want(identity):
        return ARRIVAL_SUPPRESSED
    return ARRIVAL_ARMED


def arrival_want(identity: bool) -> float:
    """BRIEF 485 (2): an arrival's want: `ARRIVAL_ID_WANT` for an identity,
    else `ARRIVAL_WANT`. PURE."""
    return ARRIVAL_ID_WANT if identity else ARRIVAL_WANT


def arrival_pressure(seen: dict[str, Any], key: str, *, now: float) -> float:
    """BRIEF 485 (2): what `key`'s last inner turn leaves on its next arrival.

    `mind.common.pressure` (`ARRIVAL_W`, `ARRIVAL_HL_S`) on the cursor's
    `ARRIVAL_TURNS_KEY` stamp; continuous, no window. 0.0 with none. PURE."""
    from mind.common import pressure

    last = (seen.get(ARRIVAL_TURNS_KEY) or {}).get(key)
    if not isinstance(last, (int, float)) or isinstance(last, bool):
        return 0.0
    return pressure(float(last), now=float(now), weight=ARRIVAL_W, half_life=ARRIVAL_HL_S)


def _arrival_seen_pruned(seen: dict[str, Any], now: float) -> dict[str, Any]:
    """The two key -> when maps, with entries past `ARRIVAL_KEPT_S` let go (a
    pressure that can hold no want), so the cursor carries an hour of keys and
    not a lifetime of minted ids."""
    out = dict(seen)
    for name in (ARRIVAL_TURNS_KEY, ARRIVAL_UNBORNE_KEY):
        got = seen.get(name)
        if not isinstance(got, dict):
            continue
        out[name] = {k: v for k, v in got.items()
                     if isinstance(v, (int, float)) and not isinstance(v, bool)
                     and float(now) - float(v) < ARRIVAL_KEPT_S}
    return out


def arrival_turned(cursor: dict[str, Any], key: str, *, now: float) -> dict[str, Any]:
    """BRIEF 413 (2): `key` produced an inner turn at `now`. PURE."""
    seen = _arrival_seen_pruned(dict(cursor.get("seen") or {}), now)
    turns = dict(seen.get(ARRIVAL_TURNS_KEY) or {})
    turns[key] = round(float(now), 3)
    seen[ARRIVAL_TURNS_KEY] = turns
    return {**cursor, "seen": seen}


def offer_bar(entry: Any, *, now: float) -> float:
    """BRIEF 484 (10): the strength a topic must clear after this offer. PURE."""
    from mind.common import pressure

    if not isinstance(entry, dict):
        return 0.0
    at, was = entry.get("at"), entry.get("strength")
    if not isinstance(at, (int, float)) or isinstance(at, bool) \
            or not isinstance(was, (int, float)) or isinstance(was, bool):
        return 0.0
    return float(was) * pressure(float(at), now=float(now), weight=OFFER_W,
                                 half_life=OFFER_HL_S)


def offered_recently(offers: Any, key: str, strength: float, *, now: float) -> bool:
    """BRIEF 413 (3): is `key`'s strength still under its last offer's bar?
    PURE. Anything unreadable is "no". BRIEF 484 (10): a bar that decays
    (`offer_bar`), not a window."""
    entry = (offers or {}).get(key) if isinstance(offers, dict) else None
    bar = offer_bar(entry, now=now)
    return bar > 0.0 and float(strength) <= bar


def offer_noted(offers: Any, work: dict[str, Any], *, now: float) -> dict[str, Any]:
    """BRIEF 413 (3): the offers map with `work` offered at `now`. PURE. Entries
    whose bar has decayed under `OFFER_PRUNE` of their strength are let go."""
    out: dict[str, Any] = {}
    for key, entry in (offers.items() if isinstance(offers, dict) else ()):
        was = entry.get("strength") if isinstance(entry, dict) else None
        if isinstance(was, (int, float)) and not isinstance(was, bool) and was > 0 \
                and offer_bar(entry, now=now) >= OFFER_PRUNE * float(was):
            out[key] = entry
    out[str(work.get("key"))] = {"at": round(float(now), 3),
                                 "strength": float(work.get("strength") or 0.0)}
    return out


def scene_day(now: float, tz: str | None = None) -> str:
    """BRIEF 387: THE SCENE'S ONE DAY -- the robot's own local day, as rhythm's.

    `rhythm.tick` keys its day as `local_date(now, tz)` with `tz` the mind's
    configured zone (`MindConfig.tz`, handed in by `MindLoop.tick_rhythm`); the
    scene's cap, `/health`'s counts and the arming row's `today` all read this,
    with the same zone, so no two of them can name different days. A missing
    or empty zone is `DEFAULT_TZ`, as `MindConfig`'s own default.
    """
    return local_date(now, str(tz or "") or DEFAULT_TZ)


def mind_tz(mind: Any) -> str:
    """The zone the mind runs in (`MindConfig.tz`), as rhythm reads it."""
    return str(getattr(getattr(mind, "config", None), "tz", "") or "") or DEFAULT_TZ


def scene_today(seen: dict[str, Any], *, now: float, tz: str | None = None) -> int:
    """Scene PASSES run today (local day), from the cursor's own stamps --
    what the cap reads (BRIEF 384: passes, never armings)."""
    if seen.get(SCENE_DAY_KEY) != scene_day(now, tz):
        return 0
    count = seen.get(SCENE_TODAY_KEY)
    return int(count) if isinstance(count, int) and not isinstance(count, bool) else 0


def scene_spent(seen: dict[str, Any], *, now: float,
                tz: str | None = None) -> dict[str, Any]:
    """BRIEF 384 (2): a scene pass RAN -- the day's count moves (a fact), and
    BRIEF 484 (8): its stamp joins `scene_stamps`, the pressure. PURE."""
    from mind.common import stamps_add

    out = dict(seen)
    out[SCENE_TODAY_KEY] = scene_today(seen, now=now, tz=tz) + 1
    out[SCENE_DAY_KEY] = scene_day(now, tz)
    out[SCENE_STAMPS] = stamps_add(seen.get(SCENE_STAMPS), now, now=now,
                                   weight=SCENE_PASS_W, half_life=SCENE_PASS_HL_S)
    return out


def scene_pressure(seen: Mapping[str, Any], *, now: float) -> float:
    """BRIEF 484 (8): the last arming's and the passes' pressure at `now`. PURE."""
    from mind.common import pressure, stamps_pressure

    last = seen.get(SCENE_AT_KEY)
    arm = (pressure(float(last), now=float(now), weight=SCENE_ARM_W,
                    half_life=SCENE_ARM_HL_S)
           if isinstance(last, (int, float)) and not isinstance(last, bool) else 0.0)
    return arm + stamps_pressure(seen.get(SCENE_STAMPS), now=float(now),
                                 weight=SCENE_PASS_W, half_life=SCENE_PASS_HL_S)


def scene_want(ev: SceneEvent) -> float:
    """BRIEF 484 (8): an event's want, its novelty over the floor."""
    return float(ev.novelty) / SCENE_NOVELTY_FLOOR if SCENE_NOVELTY_FLOOR > 0 else 0.0


_TALLY_COUNTS = ("armed", "dropped", "held")


def scene_tally(seen: dict[str, Any], *, now: float,
                tz: str | None = None) -> dict[str, int]:
    """BRIEF 384 (2): today's armed, dropped and capped, off the cursor. PURE."""
    got = seen.get(SCENE_TALLY_KEY)
    if not isinstance(got, dict) or got.get("day") != scene_day(now, tz):
        return {k: 0 for k in _TALLY_COUNTS}
    return {k: int(got.get(k) or 0) for k in _TALLY_COUNTS}


def _tally_bump(seen: dict[str, Any], what: str, *, now: float,
                tz: str | None = None) -> dict[str, Any]:
    tally: dict[str, Any] = dict(scene_tally(seen, now=now, tz=tz))
    tally[what] += 1
    tally["day"] = scene_day(now, tz)
    return {**seen, SCENE_TALLY_KEY: tally}


def scene_verdict(ev: SceneEvent, seen: dict[str, Any], *, now: float,
                  tz: str | None = None) -> str:
    """BRIEF 380 (2): what a NEW emitted event earns. PURE.

    `faint` under the floor; BRIEF 484 (8): `held` while its want is under
    `scene_pressure` (was `refractory` inside 45 s, `capped` past eight a
    day); else `armed`.
    """
    del tz  # BRIEF 484: no day is read
    if ev.novelty < SCENE_NOVELTY_FLOOR:
        return SCENE_FAINT
    if scene_want(ev) <= scene_pressure(seen, now=now):
        return SCENE_HELD
    return SCENE_ARMED


def _scene_arming_live(value: Any, now: float | None) -> bool:
    """An `armed[scene_change]` that a pass may still think about: an SEV
    arming (a mapping with its ledger id -- never the pre-decision-75 object
    id an old cursor carries) that is still inside its window."""
    if not isinstance(value, dict) or not isinstance(value.get("ledger_id"), int):
        return False
    if now is None:
        return True
    at = value.get("at")
    return isinstance(at, (int, float)) and float(now) - float(at) <= SCENE_ARMED_MAX_AGE_S


def live_armed(armed: Any, *, now: float | None = None) -> list[str]:
    """BRIEF 380: the TRIGGERS armed and still to be thought about, in order.

    ONE READER for the chooser and for the mull's value term
    (`moment._armed_events`), so a stale scene key -- the object id a cursor
    from before decision 75 still carries, or an arming past its window --
    raises no want and fires no pass.
    """
    if not isinstance(armed, dict):
        return []
    out = []
    for kind in TRIGGERS:
        value = armed.get(kind)
        if not value:
            continue
        if kind == TRIGGER_SCENE and not _scene_arming_live(value, now):
            continue
        out.append(kind)
    return out


#: **BRIEF 481 (2): A HELD WANT IS DRIVE.** What the robot has on its mind,
#: each a term on the mull's value beside the stimulation need and the armed
#: events (`moment._mull_candidates`): a focus goal with no step, a goal whose
#: step's occasion has come (`goals.daily_step_goal`: doable, not taken this
#: robot-day), an interest with an open curiosity under it. The fourth -- a
#: thought the subconscious filed to be turned over -- is already an armed
#: trigger (`TRIGGER_SUBCONSCIOUS`, 457) and adds through `live_armed`.
#: No schedule and no quota: the sum goes through the ordinary gate.
#:
#: **12.0, BECAUSE ONE HELD WANT IS SOMETHING ON ITS MIND**: an idle robot
#: (no damper, availability 1) with one of these clears the mull's 11.0 on its
#: own; his turn's 22.0 or a conversation's 20.0 still hold it.
VALUE_PER_HELD = 12.0
#: A want a mull RAN about is spent, and comes back as a pressure: its term
#: is `VALUE_PER_HELD x min(1, since / HELD_RECOVER_S)` from that run. Not a
#: refusal and not a timer on the mull -- the other wants still count, and
#: drive spent is drive used (481 (1)): only a mull that ran stamps it.
HELD_RECOVER_S = 1800.0
#: The cursor member the spent stamps live under: `{want key: wall s}`.
HELD_SPENT_KEY = "held_spent"
#: **BRIEF 492 (2): A HELD WANT THAT POINTED AT NOTHING CARRIES THAT NO-OP'S
#: PRESSURE.** On gx10-1 2026-11-15 from 18:37:39Z a goal's held step want
#: priced a mull about once a second for five hours (6,896 identical rows,
#: `nothing to work on`): the step faculty found nothing (the id lookup
#: missed), a no-op is not a run, so nothing was spent (481 (1)) and the same
#: want cleared the same price on the next tick. Now a goal step that found
#: nothing to work on stamps the want here, and its term is less
#: `pressure(stamp, weight=VALUE_PER_HELD, half_life=HELD_NOTHING_HL_S)`
#: (484's shape, `weight x 0.5^(age/half-life)`; no timer, decisions 83 and
#: 187): the want is near zero the instant after and clears the mull's 11.0
#: on its own again only after ~3.6 half-lives. `{want key: wall s}`.
HELD_NOTHING_KEY = "held_nothing"
HELD_NOTHING_HL_S = 600.0
HELD_GOAL_STEPLESS = "goal_stepless"
HELD_GOAL_STEP = "goal_step"
HELD_INTEREST = "interest"
#: An interest is unresolved when an open curiosity carries its words.
HELD_INTEREST_OVERLAP = 0.5
#: **BRIEF 495 (1), (3): A GOAL MAY BEGIN BY DAY.** The fourth held want:
#: `goal_new:<goals.day_want>` -- a subject he raised in a turn today
#: (`t:<turn id>`), an interest whose charge has risen (`i:<slug>`), or a
#: closed goal's further question (`f:<goal id>`). A mull it raises proposes
#: ONE goal under the nightly pass's rules (`_held_goal_propose`).
#:
#: IT DRAINS ON EVERY OUTCOME (492's lesson: a held want that never drained
#: re-fired once a second). Two terms: (a) its subject is SPENT on the
#: cursor (`GOAL_NEW_TRIED_KEY`) by any proposal that reached an answer or
#: found nothing to propose from -- minted, refused, a duplicate, empty -- so
#: that turn, that rise of that interest, that closed goal is not held again;
#: (b) any attempt at all (an unreachable tier, the speech hold, no step
#: faculty) stamps `GOAL_NEW_AT_KEY`, and the want is less
#: `pressure(stamp, weight=VALUE_PER_HELD, half_life=GOAL_NEW_HL_S)` (484's
#: shape; no timer): near zero the instant after, back over the mull's 11.0
#: on its own only after ~3.6 half-lives.
HELD_GOAL_NEW = "goal_new"
GOAL_NEW_TRIED_KEY = "goal_new_tried"
GOAL_NEW_AT_KEY = "goal_new_at"
GOAL_NEW_HL_S = 900.0
#: How many spent interests and closed goals the cursor remembers.
GOAL_NEW_TRIED_KEEP = 64
#: BRIEF 762 / 864: the position want's kind (`position_pass.WANT_KIND`,
#: respelled: that module imports this one late), a held want like the rest.
HELD_POSITION = "position"


def position_goes(store: Any, wants: Any, now: float) -> bool:
    """BRIEF 864: a position want raised this mull: does its pass go? Not
    when an ask of his raised it too with a higher want (859c (b)): the
    higher want is the work, so the two ALTERNATE (each pass spends its own:
    the position want here, the ask's at its pass) and neither starves.
    Never raises."""
    wants = [str(w) for w in (wants or ())]
    if not any(w.startswith(f"{HELD_POSITION}:") for w in wants):
        return False
    from mind import asked as mind_asked

    if not any(w.startswith(mind_asked.WANT_PREFIX) for w in wants):
        return True
    try:
        values = dict(held_wants(store, now))
    except Exception:  # noqa: BLE001 - unread wants: the ask, his, goes first
        return False
    mine = max((v for k, v in values.items() if k.startswith(f"{HELD_POSITION}:")),
               default=0.0)
    his = max((v for k, v in values.items() if k.startswith(mind_asked.WANT_PREFIX)
               and k in wants), default=0.0)
    return mine > his


def held_wants(store: Any, now: float, *, session: str | None = None,
               tz: str | None = None) -> list[tuple[str, float]]:
    """BRIEF 481 (2): `[(want key, value)]` of what is held now. Never raises.

    Keys are `goal_stepless:<goal id>`, `goal_step:<goal id>`,
    `interest:<curiosity key>` and (495) `goal_new:<day want>`; a value is
    `VALUE_PER_HELD` recovered from the last mull that ran about that key.
    `session` is the live session (default `interests.live_session`, the
    brain's own env), whose turns of his today a day want reads."""
    from mind import curiosity
    from mind import goals as goals_engine
    from mind import interests as interests_engine

    found: list[str] = []
    cursor = read_state(store, STATE) or {}
    try:
        state = goals_engine.load(store)
        focus = goals_engine.focus_goal(state)
        if focus is not None and goals_engine.needs_step(focus):
            found.append(f"{HELD_GOAL_STEPLESS}:{focus.get('id')}")
        due = goals_engine.daily_step_goal(state, now)
        if due is not None and (not goals_engine.needs_step(due)
                                or goals_engine.needs_renewal(due)):
            #: BRIEF 498 (3): a step a finding spent is renewed as a step.
            found.append(f"{HELD_GOAL_STEP}:{due.get('id')}")
        elif due is not None and goals_engine.hands_step(due):
            #: BRIEF 482 (5): a goal whose step needs hands is held as
            #: stepless whether or not it is the focus, so the next mull
            #: rewrites it (`goals.step_askable`).
            stuck = f"{HELD_GOAL_STEPLESS}:{due.get('id')}"
            if stuck not in found:
                found.append(stuck)
    except Exception:  # noqa: BLE001 - an unreadable row holds nothing
        log.warning("inner_life: the goals could not be read for held wants",
                    exc_info=True)
    try:
        liked = interests_engine.top(interests_engine.load(store), 3)
        if liked:
            rows = curiosity.open_rows(store)
            for entry in liked:
                words = curiosity.keywords(str(entry.get("topic") or ""))
                if not words:
                    continue
                hit = next((k for k, r in rows if curiosity.containment(
                    words, curiosity.keywords(str(r.get("question") or "")))
                    >= HELD_INTEREST_OVERLAP), None)
                if hit:
                    found.append(f"{HELD_INTEREST}:{hit}")
                    break
    except Exception:  # noqa: BLE001
        log.warning("inner_life: the interests could not be read for held wants",
                    exc_info=True)
    tried = cursor.get(GOAL_NEW_TRIED_KEY) if isinstance(
        cursor.get(GOAL_NEW_TRIED_KEY), dict) else {}
    live = interests_engine.live_session() if session is None else str(session)
    day = goals_engine.day_want(store, now, tried=tried, tz=str(tz or "") or DEFAULT_TZ,
                                session=live)
    if day:
        found.append(f"{HELD_GOAL_NEW}:{day}")
    #: BRIEF 762 (O1): one position want at a time (`position_pass`).
    from .position_pass import want_keys as position_wants

    found += position_wants(store, now)
    proposed = cursor.get(GOAL_NEW_AT_KEY)
    spent = cursor.get(HELD_SPENT_KEY) or {}
    nothing = cursor.get(HELD_NOTHING_KEY) or {}
    out: list[tuple[str, float]] = []
    for key in found:
        at = spent.get(key) if isinstance(spent, dict) else None
        if key.startswith(f"{HELD_POSITION}:") and isinstance(spent, dict):
            #: BRIEF 864: ONE POSITION WANT, whatever page it names: the pass
            #: that ran spent the want, not only that page's key.
            stamps = [v for v in (at, spent.get(HELD_POSITION)) if isinstance(v, (int, float))]
            at = max(stamps) if stamps else None
        since = (float(now) - float(at)) if isinstance(at, (int, float)) else None
        frac = 1.0 if since is None else max(0.0, min(1.0, since / HELD_RECOVER_S))
        idle = nothing.get(key) if isinstance(nothing, dict) else None
        #: BRIEF 492 (2): less what its last no-op left on it.
        held = pressure(float(idle) if isinstance(idle, (int, float)) else None,
                        now=float(now), weight=VALUE_PER_HELD,
                        half_life=HELD_NOTHING_HL_S)
        if key.startswith(f"{HELD_GOAL_NEW}:"):
            #: BRIEF 495: less what the last proposal attempt left on it.
            held += pressure(float(proposed) if isinstance(proposed, (int, float))
                             else None, now=float(now), weight=VALUE_PER_HELD,
                             half_life=GOAL_NEW_HL_S)
        out.append((key, round(max(0.0, VALUE_PER_HELD * frac - held), 4)))
    #: BRIEF 859b (1): EACH OPEN ASK OF HIS IS A WANT OF ITS OWN, its value the
    #: wait since it was asked or last passed on (`asked.held_wants`), so a
    #: pass on it happens with nothing else starting a mull.
    from mind import asked as mind_asked

    out += [(k, v) for k, v in mind_asked.held_wants(store, now) if v > 0.0]
    return out


def renewal_due(store: Any, ident: str) -> bool:
    """BRIEF 498 (3): is goal `ident`'s step one its newest finding spent, with
    nothing in its place (`goals.needs_renewal`)? Never raises."""
    from mind import goals as goals_engine

    try:
        goal = goals_engine.find(goals_engine.load(store), ident)
        return goal is not None and goals_engine.needs_renewal(goal)
    except Exception:  # noqa: BLE001 - an unreadable row renews nothing
        log.warning("inner_life: the goal's renewal could not be read", exc_info=True)
        return False


def carried(store: Any, ident: str) -> bool:
    """BRIEF 913: is goal `ident` a project whose last step moved its work
    (`goals.carries_momentum`)? Then the mull's pass-over rule (483) is not
    applied to it. Never raises: an unread goal carries nothing."""
    from mind import goals as goals_engine

    try:
        return goals_engine.carries_momentum(goals_engine.find(goals_engine.load(store), ident))
    except Exception:  # noqa: BLE001 - an unreadable row is passed over as before
        log.warning("inner_life: the goal's momentum could not be read", exc_info=True)
        return False


def his_ask_raised(wants: Any) -> bool:
    """BRIEF 913: did an ask of his raise this mull? It goes before any goal's
    step (design section 9 row 5: his asks still come first), so a project's
    momentum never takes his ask's place. Pure."""
    from mind import asked as mind_asked

    return any(str(w).startswith(mind_asked.WANT_PREFIX) for w in (wants or ()))


def stamp_nothing(store: Any, ident: str, *, now: float) -> None:
    """BRIEF 492 (2): a goal step that found nothing to work on weighs on the
    goal's held want (both its keys, as `spend_held` spends them). Never
    raises."""
    try:
        cursor = dict(read_state(store, STATE) or {})
        nothing = dict(cursor.get(HELD_NOTHING_KEY) or {})
        for kind in (HELD_GOAL_STEPLESS, HELD_GOAL_STEP):
            nothing[f"{kind}:{ident}"] = float(now)
        cursor[HELD_NOTHING_KEY] = nothing
        write_state(store, STATE, cursor, writer=WRITER)
    except Exception:  # noqa: BLE001 - accounting never costs a pass
        log.warning("inner_life: the no-op's pressure was not stamped", exc_info=True)


#: BRIEF 608: the web tools whose failed reads a pass's result names.
WEB_READS = ("web_fetch", "web_search")


def unread_of(store: Any, run_id: object) -> list[str]:
    """BRIEF 608: what the run's web reads could not read, in their own words
    (each failed read's `unread`, `brain.tools.web.UNREAD`), oldest first. A
    read a reply stopped is not one (its pass runs again). Never raises: an
    unreadable table is a run that lost nothing.

    BRIEF 611: an EMPTY search (`brain.tools.web.FOUND_NOTHING`) is named too,
    but only when no web read of the run brought anything back: a run whose
    every search came back empty had nothing to read, and its step is not an
    attempt made with a source; one good read and it was."""
    from ..tools.web import FOUND_NOTHING, UNREAD

    if not run_id:
        return []
    try:
        rows = store.query("tool_calls", where={"run_id": str(run_id)}, order="id asc")
    except Exception:  # noqa: BLE001 - accounting never costs a pass
        log.debug("inner_life: the run's tool calls were not readable", exc_info=True)
        return []
    out: list[tuple[bool, str]] = []
    brought = False
    for row in rows:
        result = row.get("result")
        if row.get("name") not in WEB_READS or not isinstance(result, Mapping):
            continue
        lost = result.get(UNREAD)
        empty = result.get(FOUND_NOTHING)
        if result.get("ok") is False and isinstance(lost, str) and lost.strip():
            out.append((False, lost.strip()))
        elif isinstance(empty, str) and empty.strip():
            out.append((True, empty.strip()))
        elif result.get("ok") is True:
            brought = True
    return [words for was_empty, words in out if not (was_empty and brought)]


def searched_empty_of(store: Any, run_id: object) -> list[str]:
    """BRIEF 621: the queries of the run's `web_search` calls that came back
    EMPTY (611's `FOUND_NOTHING`) or LOST THEIR SOURCE (608's `UNREAD`: every
    route refused, or it timed out), oldest first, each once. Not a search
    that was never made (a resting route, one a reply stopped, one already
    searched for the goal). Never raises."""
    from ..tools.web import FOUND_NOTHING, REPEATED, UNREAD

    if not run_id:
        return []
    try:
        rows = store.query("tool_calls", where={"run_id": str(run_id)}, order="id asc")
    except Exception:  # noqa: BLE001 - accounting never costs a pass
        log.debug("inner_life: the run's tool calls were not readable", exc_info=True)
        return []
    out: list[str] = []
    for row in rows:
        result = row.get("result")
        if row.get("name") != "web_search" or not isinstance(result, Mapping):
            continue
        if result.get("resting") or result.get("aborted") or result.get(REPEATED):
            continue
        query = " ".join(str(result.get("query") or "").split())
        dead = bool(result.get(FOUND_NOTHING)) or (
            result.get("ok") is False and bool(result.get(UNREAD)))
        if dead and query and query not in out:
            out.append(query)
    return out


def web_reads_of(store: Any, run_id: object) -> int | None:
    """BRIEF 920 (b): how many web reads (a search or a fetch) the run made
    that went out: not one a resting route, a reply or the goal's own dead
    searches stopped. None when the run's tool calls cannot be read (then no
    step is judged to have searched nothing). Never raises."""
    from ..tools.web import REPEATED

    if not run_id:
        return None
    try:
        rows = store.query("tool_calls", where={"run_id": str(run_id)}, order="id asc")
    except Exception:  # noqa: BLE001 - accounting never costs a pass
        log.debug("inner_life: the run's tool calls were not readable", exc_info=True)
        return None
    made = 0
    for row in rows or ():
        if row.get("name") not in WEB_READS:
            continue
        result = row.get("result")
        if isinstance(result, Mapping) and (result.get("resting") or result.get("aborted")
                                            or result.get(REPEATED)):
            continue
        made += 1
    return made


def cut_written(engine: Any, run_id: object, text: str) -> str:
    """BRIEF 920 (c): A PASS CUT AT ITS BUDGET KEEPS WHAT IT WROTE. A run that
    reached no terminal inside its deadline has no assistant turn yet; what the
    model wrote so far is the engine's (`RunEngine.written_so_far`), and the
    line it was writing when the deadline fell is taken off, so only whole
    lines are parsed. `text` as it was when the run did end, or when nothing
    can be read. Never raises."""
    if text.strip() or not run_id:
        return text
    try:
        said = str(engine.written_so_far(str(run_id)) or "")
    except Exception:  # noqa: BLE001 - a double, or a run already gone
        return text
    if not said.strip():
        return text
    return said if said.endswith("\n") else deliver.without_cut_line(said)


def kept_when_cut(effects: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """BRIEF 920 (c): of a cut pass's lines, the sourced DETAIL and RESOLVE
    lines it already has. Pure."""
    return [e for e in effects
            if e.get("kind") in ("DETAIL", "RESOLVE") and e.get("source")]


def step_found_nothing(got: Mapping[str, Any]) -> bool:
    """BRIEF 492 (2): did the step faculty find nothing to work on? Pure."""
    from .reflective import NOTHING_TO_DO

    return (not (got.get("advanced") or got.get("step_written"))
            and NOTHING_TO_DO in (got.get("outcome"), got.get("skipped")))


def step_unreachable(outcome: object) -> bool:
    """BRIEF 497: did the step faculty's pass reach nothing (`UNREACHABLE`: a
    dead tier, a lookup that found nothing, or its retry floor)? Pure."""
    from .reflective import UNREACHABLE

    return str(outcome or "") == UNREACHABLE


#: **BRIEF 497 (3): EVERY FINDING FEEDS.** A mull with no goal behind it that
#: left a finding (a sourced DETAIL or RESOLVE that landed) feeds the interest
#: its subject belongs to, or mints a weak one, exactly as 495's
#: `goals.feed_interest` does for a goal's finding (`interests.feed`,
#: `SOURCE_FINDING`): the subject is the topic the mull was given, else the
#: question of the curiosity or topic row the finding names, read against the
#: finding's own words; the evidence is the mull's run.
FINDING_REF_PREFIX = "mind.inner_life.mull:"


def feed_finding(store: Any, got: Mapping[str, Any], *, topic: str = "",
                 now: float) -> dict[str, Any]:
    """BRIEF 497 (3): a goal-less mull's first sourced finding feeds its
    subject's interest. `{}` when there is none. Never raises."""
    from mind import interests as interests_engine

    try:
        found = [f for f in (got.get("found") or ())
                 if isinstance(f, Mapping) and str(f.get("text") or "").strip()
                 and str(f.get("source") or "").strip()]
        if not found:
            return {}
        first = found[0]
        text = " ".join(str(first.get("text") or "").split())
        key = str(first.get("key") or "").strip()
        question = ""
        if key:
            held = store.get("state", key)
            body = (held or {}).get("json") if isinstance(held, Mapping) else None
            if isinstance(body, Mapping):
                question = " ".join(str(body.get("question") or body.get("text")
                                        or "").split())
        subject = " ".join(str(topic or "").split()) or question
        ref = f"{FINDING_REF_PREFIX}{got.get('run_id') or key or round(float(now), 3)}"
        #: `feed` reads the subject against the entries, then the finding's
        #: words, and mints a weak one named by the subject when neither names
        #: an entry.
        return interests_engine.feed(store, subject or text, ref=ref, now=now,
                                     about=text)
    except Exception:  # noqa: BLE001 - feeding never costs the mull
        log.warning("inner_life: the finding did not feed an interest", exc_info=True)
        return {}


def note_proposed(store: Any, want: str, *, now: float, spent: bool) -> None:
    """BRIEF 495: a day proposal was attempted on `want` (its `goals.day_want`
    spelling): the attempt's pressure is stamped, and with `spent` (an answer
    came, or there was nothing to propose from) its subject is spent on the
    cursor so it is not held again. Never raises."""
    from mind import goals as goals_engine

    try:
        cursor = dict(read_state(store, STATE) or {})
        cursor[GOAL_NEW_AT_KEY] = float(now)
        if spent:
            tried = dict(cursor.get(GOAL_NEW_TRIED_KEY) or {})
            what, ref = goals_engine.parse_want(want)
            if what == goals_engine.WANT_TURN and ref.isdigit():
                tried["turn"] = max(int(as_float(tried.get("turn"))), int(ref))
            elif what == goals_engine.WANT_INTEREST:
                kept = dict(tried.get("interest") or {})
                kept[ref] = float(now)
                tried["interest"] = dict(sorted(kept.items(), key=lambda kv: kv[1])
                                         [-GOAL_NEW_TRIED_KEEP:])
            elif what == goals_engine.WANT_FOLLOW:
                tried["follow"] = [*[str(t) for t in (tried.get("follow") or ())
                                     if str(t) != ref], ref][-GOAL_NEW_TRIED_KEEP:]
            cursor[GOAL_NEW_TRIED_KEY] = tried
        write_state(store, STATE, cursor, writer=WRITER)
    except Exception:  # noqa: BLE001 - accounting never costs a pass
        log.warning("inner_life: the proposal was not noted", exc_info=True)


def spend_held(store: Any, keys: Any, *, now: float) -> None:
    """BRIEF 481 (1): a mull that RAN spends the held wants that raised it.
    BRIEF 864: the position want too (it was left out, so it never spent and
    priced a mull every tick: 98 passes 06:06-06:45Z 12-07), spent as ONE
    want (`HELD_POSITION`), since the next page it names is a new key."""
    keys = [str(k) for k in (keys or ()) if str(k).split(":", 1)[0] in
            (HELD_GOAL_STEPLESS, HELD_GOAL_STEP, HELD_INTEREST, HELD_GOAL_NEW,
             HELD_POSITION)]
    if not keys:
        return
    try:
        cursor = dict(read_state(store, STATE) or {})
        spent = dict(cursor.get(HELD_SPENT_KEY) or {})
        for key in keys:
            spent[key] = float(now)
            kind, _sep, ident = key.partition(":")
            if kind in (HELD_GOAL_STEPLESS, HELD_GOAL_STEP):
                #: ONE GOAL, ONE WANT: a mull that wrote a goal its step has
                #: also spent the want to take it, which comes back as the
                #: same pressure rather than on the next tick.
                spent[f"{HELD_GOAL_STEPLESS}:{ident}"] = float(now)
                spent[f"{HELD_GOAL_STEP}:{ident}"] = float(now)
            elif kind == HELD_POSITION:
                spent[HELD_POSITION] = float(now)
        cursor[HELD_SPENT_KEY] = spent
        write_state(store, STATE, cursor, writer=WRITER)
    except Exception:  # noqa: BLE001 - accounting never costs a pass
        log.warning("inner_life: the held wants were not spent", exc_info=True)


#: **BRIEF 481 (4): THE MULL'S OWN ROW**, one per mull the gate afforded:
#: what it was about, which wants raised it, and what it LEFT. `ran` is false
#: when nothing ran (the engine refused, no step was due, the speech hold was
#: shut), and then it spent no drive.
#:
#: **BRIEF 482 (3): `left` SAYS WHAT IT IS.** In 481's first awake hour six
#: rows said `question` and held notes ("He's been losing to a commander he's
#: heard give a hundred speeches..."): any WONDER line made the label, and the
#: detail was the pass's closing THOUGHT whatever it was. Now: a `step` (the
#: goal's step, with its words), a `finding` (a sourced RESOLVE or DETAIL that
#: landed, with what was found), a `question` (a WONDER that landed AND is a
#: question, with its words), a `note` (anything else kept: a NOTE, a
#: reflection, an idea, a closing thought), or `nothing`.
MULL_EVENT = "mind.inner_life.mull"
#: BRIEF 738 (5): A MULL HIS VOICE HELD OR CANCELLED, as its own row. Until
#: 738 a mull deferred by the hold, or one whose call a reply coming aborted,
#: was logged at INFO alone (737: "not recorded"). `outcome` is `held` (it
#: waited out the hold before it started) or `cancelled` (its call was
#: aborted under way; it runs again after the reply); `lost` names what
#: aborted it; `what` is the mull or an inner-life pass's Tier A drive.
HELD_EVENT = "mind.inner_life.held"
HELD_HELD = "held"
HELD_CANCELLED = "cancelled"


def pass_seen_of(trigger: Any) -> int | None:
    """BRIEF 741b (2): the ledger id of the row the camera armed a scene pass
    on (its cursor's `ledger_id`: a scene event or a seen activity), None for
    any other pass. PURE."""
    if getattr(trigger, "kind", None) != TRIGGER_SCENE:
        return None
    ident = (getattr(trigger, "cursor", None) or {}).get("ledger_id")
    return int(ident) if isinstance(ident, int) and not isinstance(ident, bool) else None


def _on_fragment(store: Any, site: str, refs: Any, *, now: float, key: str = "") -> bool:
    """BRIEF 803: does this line rest on a turn of his that was cut off or
    incomplete (`mind.fragment`)? When it does, the refusal's row is written.
    Never raises: a ground that cannot be judged is not refused."""
    try:
        return fragment_mod.refused_on(store, site=site, refs=refs, now=now, key=key,
                                       writer=WRITER) is not None
    except Exception:  # noqa: BLE001
        log.warning("inner_life: the fragment check failed", exc_info=True)
        return False


def _on_hearing(store: Any, site: str, *, text: Any, refs: Any, now: float,
                key: str = "", declared: bool = False) -> str:
    """BRIEF 825: is this line a doubt about what was heard (`hearing_doubt`)?
    The reason
    ("" when it stands); the refusal's `fragment.refused` row is written.
    Never raises: a line that cannot be judged is not refused."""
    try:
        found = hearing_mod.refused_on(store, site=site, text=text, refs=refs,
                                       declared=declared, now=now, key=key, writer=WRITER)
    except Exception:  # noqa: BLE001
        log.warning("inner_life: the hearing check failed", exc_info=True)
        return ""
    return found[0] if found is not None else ""


def _pass_ground(store: Any, run_id: str, kind: str, note: str) -> list[Any]:
    """BRIEF 825: what a pass's WONDER would cite (`memory.pass_cites`, the
    same read `_stamp_cites` makes after the mint), read before it. Never
    raises."""
    if not run_id:
        return []
    try:
        from ..tools.memory import pass_cites

        return list(pass_cites(store, run_id, kind, note=note))
    except Exception:  # noqa: BLE001
        log.warning("inner_life: the pass's grounds were not read", exc_info=True)
        return []


def _stamp_cites(store: Any, key: str, *, run_id: str, kind: str,
                 event: Mapping[str, Any] | None = None) -> bool:
    """BRIEF 738 (5): `cites` on a curiosity the mull minted (737: "Mull-minted
    keys record no grounds"), from its pass (`memory.pass_cites`). A row that
    already cites something is left. Never raises.

    BRIEF 741b (2, 3): read against the row's own note (its question and its
    thought), so what recall returned is cited row by row in its standing and
    a web call is found only on the point; and a scene pass's `event` (the row
    the camera armed it on) is cited as the camera's, so its own line about
    what the camera saw is the camera's."""
    if not run_id:
        return False
    try:
        from mind.common import cas_row

        from ..tools.memory import pass_cites

        payload = (store.get("state", key) or {}).get("json")
        payload = payload if isinstance(payload, Mapping) else {}
        note = " ".join(str(payload.get(f) or "") for f in ("question", "thought"))
        seen = (event or {}).get("ledger_id") if isinstance(event, Mapping) else None
        cites = pass_cites(store, run_id, kind, note=note,
                           seen=seen if isinstance(seen, int) else None)

        def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
            if row is None or row.get("cites"):
                return None
            return {**row, "cites": cites}

        return cas_row(store, key, change, writer=WRITER) is not None
    except Exception:  # noqa: BLE001 - a ground unkept never costs the question
        log.warning("inner_life: the question's grounds were not kept", exc_info=True)
        return False


def held_row(store: Any, *, outcome: str, what: str, at: float,
             lost: Sequence[str] = (), trigger: str = "") -> None:
    """BRIEF 738 (5): one `mind.inner_life.held` row. Never raises."""
    try:
        append_ledger(store, LEDGER_SOURCE, {
            "event": HELD_EVENT, "outcome": str(outcome), "what": str(what),
            "lost": [str(x) for x in lost], "trigger": str(trigger or ""),
            "at": round(float(at), 3), "ts": iso(float(at))}, writer=WRITER)
    except Exception:  # noqa: BLE001 - accounting never costs a pass
        log.warning("inner_life: the held row was not written", exc_info=True)
MULL_LEFT_STEP = "step"
MULL_LEFT_FINDING = "finding"
MULL_LEFT_QUESTION = "question"
MULL_LEFT_NOTE = "note"
MULL_LEFT_NOTHING = "nothing"
#: BRIEF 495: a goal the mull proposed and the rules took (its title and step).
MULL_LEFT_GOAL = "goal"
MULL_LEFTS = (MULL_LEFT_STEP, MULL_LEFT_FINDING, MULL_LEFT_QUESTION, MULL_LEFT_NOTE,
              MULL_LEFT_NOTHING, MULL_LEFT_GOAL)
#: BRIEF 482 (1): `held_by` names what held a mull that did not run ("" when
#: nothing did): `SpeechHold.holder`'s words, never the bare "held".
#: Spelled as `reflective.HELD_BY` is (held equal by test): the reflective
#: module imports this one's neighbours, so the word is not imported back.
HELD_BY = "held_by"
MULL_ROW_KEYS = frozenset({"event", "at", "ts", "about", "wants", "ran", "left",
                           "detail", "run_id", "goal", "held_by",
                           #: BRIEF 764 (4c): what the pass stood on (`mull_cites`).
                           "cites"})
#: The effects whose landing is a finding, and those that are a kept note.
_FINDING_EFFECTS = ("RESOLVE", "DETAIL")
_NOTE_EFFECTS = ("NOTE", "REFLECT", "REMEMBER", "IDEA", "FEEL", "WONDER")
#: BRIEF 482 (3): a question is a WONDER whose words ask: a `?`, or an
#: interrogative opening. "He's been losing..." is neither.
#: BRIEF 625b: the patterns and `is_question`/`question_for_him` live in
#: `mind.pursuit` now (imported above), one spelling for the mull and the route.
#: The asked route's word on a curiosity row (`pursuit.route_of` reads it).
ASK_HIM_VIA = "ask him"

#: **BRIEF 482 (2): A THOUGHT IS NOT WRITTEN TWICE.** Two thoughts were each
#: written twice in the hour ("Three boxes and a sleeve argument later..." at
#: 23:23 and 23:26Z). A mull is shown what its recent mulls left (the frame's
#: block), and a line that says the same as one of them -- containment of its
#: content words at `MULL_REPEAT_OVERLAP`, or the same words outright -- is not
#: written: dropped from the pass by name (`repeat_recent_mull`), and the row
#: leaves nothing.
MULL_RECENT_N = 6
MULL_RECENT_S = 6 * 3600.0
MULL_RECENT_SCAN = 500
MULL_REPEAT_OVERLAP = 0.8
MULL_REPEAT_MIN_WORDS = 4
DROP_REPEAT = "repeat_recent_mull"
#: The effects a repeat is checked on: the ones that keep words.
_REPEAT_EFFECTS = ("NOTE", "REFLECT", "REMEMBER", "WONDER", "IDEA")
MULL_RECENT_HEAD = ("What your recent mulls already left (do not write any of "
                    "these again; if nothing new comes, write nothing):")




def _words_of(text: object) -> set[str]:
    from mind import curiosity

    return curiosity.keywords(str(text or ""))


def repeats(text: object, recent: Any) -> str:
    """BRIEF 482 (2): the recent left `text` says again, or "". Pure."""
    from mind import curiosity

    body = " ".join(str(text or "").split()).casefold()
    if not body:
        return ""
    words = _words_of(body)
    for prior in recent or ():
        said = " ".join(str(prior or "").split()).casefold()
        if not said:
            continue
        if said == body:
            return str(prior)
        theirs = _words_of(said)
        if (min(len(words), len(theirs)) >= MULL_REPEAT_MIN_WORDS
                and curiosity.containment(words, theirs) >= MULL_REPEAT_OVERLAP):
            return str(prior)
    return ""


def recent_mull_lefts(store: Any, now: float) -> list[str]:
    """BRIEF 482 (2): what the last `MULL_RECENT_N` mulls inside
    `MULL_RECENT_S` left (their details, newest first). Never raises."""
    try:
        got = store.query("ledger", where={"source": LEDGER_SOURCE}, order="id desc",
                          limit=MULL_RECENT_SCAN)
    except Exception:  # noqa: BLE001 - an unread past hides nothing from the pass
        log.warning("inner_life: the recent mulls could not be read", exc_info=True)
        return []
    out: list[str] = []
    for row in got or ():
        body = row.get("json") if isinstance(row, Mapping) else None
        if not isinstance(body, Mapping) or body.get("event") != MULL_EVENT:
            continue
        at = body.get("at")
        if isinstance(at, (int, float)) and float(now) - float(at) > MULL_RECENT_S:
            break
        detail = str(body.get("detail") or "").strip()
        if body.get("ran") and body.get("left") != MULL_LEFT_NOTHING and detail \
                and detail not in out:
            out.append(detail)
            if len(out) >= MULL_RECENT_N:
                break
    return out


def last_step_goal(store: Any) -> str:
    """BRIEF 483: the goal the newest mull that RAN stepped, or "".

    With the step faculty's 600 s refractory gone, this is what keeps a goal
    from being stepped again by the very next mull: the mull's own record, not
    a timer. A mull that ran about anything else (a topic, a quiet pass, a
    step on another goal) frees it. Mulls that did not run are passed over.
    Never raises."""
    try:
        got = store.query("ledger", where={"source": LEDGER_SOURCE}, order="id desc",
                          limit=MULL_RECENT_SCAN)
    except Exception:  # noqa: BLE001 - an unread past holds nothing back
        log.warning("inner_life: the last mull could not be read", exc_info=True)
        return ""
    for row in got or ():
        body = row.get("json") if isinstance(row, Mapping) else None
        if not isinstance(body, Mapping) or body.get("event") != MULL_EVENT:
            continue
        if not body.get("ran"):
            continue
        if body.get("left") == MULL_LEFT_STEP:
            return str(body.get("goal") or "")
        return ""
    return ""


#: BRIEF 945 (b): the head of the mulling's own feelings about its
#: circumstances (`mind.circumstance`). They are not tastes: no taste reader
#: takes them, and the turn's blocks do not carry them.
OWN_FEELINGS_HEAD = ("How you have said you feel about your own circumstances "
                     "(your own record, not tastes):")


def own_feelings_block(store: Any) -> str:
    """BRIEF 945 (b): the mulling's own material, its feelings about its own
    circumstances (`circumstance.mull_lines`, the newest few); "" when none.
    Never raises."""
    from mind import circumstance

    lines = [f"- {str(r)[:300]}" for r in circumstance.mull_lines(store)]
    return "\n".join([OWN_FEELINGS_HEAD, *lines]) if lines else ""


def recent_mulls_block(recent: Any) -> str:
    """The frame's block of what recent mulls left; "" when none. Pure."""
    lines = [f"- {str(r)[:300]}" for r in (recent or ()) if str(r or "").strip()]
    return "\n".join([MULL_RECENT_HEAD, *lines]) if lines else ""


def without_repeats(effects: list[dict[str, Any]], gist: str, recent: Any
                    ) -> tuple[list[dict[str, Any]], str, int]:
    """BRIEF 482 (2): `(effects, gist, dropped)` with every line that says
    again what a recent mull left taken out. Pure."""
    if not recent:
        return effects, gist, 0
    kept = [e for e in effects if not (str(e.get("kind")) in _REPEAT_EFFECTS
                                       and repeats(e.get("text"), recent))]
    dropped = len(effects) - len(kept)
    if gist and repeats(gist, recent):
        gist, dropped = "", dropped + 1
    return kept, gist, dropped


def mull_left(got: Mapping[str, Any], recent: Any = ()) -> tuple[bool, str, str]:
    """`(ran, left, detail)` for one mull's result. Pure.

    BRIEF 482: a step row carries its step or leaves nothing (4); a held step
    names its holder (1); the label is what was left (3); a detail that says
    again what a recent mull left is nothing (2)."""
    new = got.get("goal_new") if isinstance(got.get("goal_new"), Mapping) else None
    if new is not None:
        #: BRIEF 495: a day proposal; it ran when its answer came back.
        if new.get("minted"):
            return True, MULL_LEFT_GOAL, (f"{new.get('title')} -- first step: "
                                          f"{new.get('next_step')}")
        return (str(new.get("outcome") or "") == "ran", MULL_LEFT_NOTHING,
                str(new.get("refused") or new.get("why_not") or new.get("outcome") or ""))
    step = got.get("goal_step") if isinstance(got.get("goal_step"), Mapping) else None
    if step is not None:
        wrote = " ".join(str(step.get("step") or step.get("text") or "").split())
        if step.get("step_written") or step.get("advanced"):
            if not wrote:
                return True, MULL_LEFT_NOTHING, ""
            return True, MULL_LEFT_STEP, wrote
        holder = str(step.get(HELD_BY) or "")
        why = (f"held by {holder}" if holder else
               str(step.get("refused") or step.get("why_not") or step.get("outcome") or ""))
        return str(step.get("outcome") or "") == "ran", MULL_LEFT_NOTHING, why
    if not got.get("run_id"):
        holder = str(got.get(HELD_BY) or "")
        return False, MULL_LEFT_NOTHING, (f"held by {holder}" if holder else
                                          str(got.get("admission") or got.get("declined")
                                              or got.get("skipped") or ""))
    if got.get("not_run"):
        #: BRIEF 859c (c): an empty or errored reply: nothing ran, nothing is
        #: spent.
        return False, MULL_LEFT_NOTHING, str(got.get("not_run"))
    effects = got.get("effects") if isinstance(got.get("effects"), Mapping) else {}
    ran = True
    left, detail = MULL_LEFT_NOTHING, ""
    found = [str(f.get("text") or "") for f in (got.get("found") or ())
             if isinstance(f, Mapping) and str(f.get("text") or "").strip()]
    asked = [str(w) for w in (got.get("wondered") or ()) if is_question(w)]
    notes = [str(n) for n in (got.get("noted") or ()) if str(n or "").strip()]
    gist = str(got.get("gist") or "")
    if found and any(int(effects.get(k) or 0) for k in _FINDING_EFFECTS):
        left, detail = MULL_LEFT_FINDING, found[0]
    elif asked and int(effects.get("WONDER") or 0):
        left, detail = MULL_LEFT_QUESTION, asked[0]
    elif gist or notes:
        left, detail = MULL_LEFT_NOTE, gist or notes[0]
    if detail and repeats(detail, recent):
        return ran, MULL_LEFT_NOTHING, ""
    return ran, left, detail


def mull_row(*, at: float, about: str, wants: Any, got: Mapping[str, Any],
             goal: str = "", recent: Any = ()) -> dict[str, Any]:
    """BRIEF 481 (4): the `mind.inner_life.mull` payload. Pure."""
    ran, left, detail = mull_left(got, recent)
    step = got.get("goal_step") if isinstance(got.get("goal_step"), Mapping) else {}
    held_by = "" if ran else str(step.get(HELD_BY) or got.get(HELD_BY) or "")
    return {"event": MULL_EVENT, "at": round(float(at), 3), "ts": iso(at),
            "about": str(about or ""), "wants": [str(w) for w in (wants or ())],
            "ran": bool(ran), "left": left, "detail": str(detail or "")[:300],
            "run_id": got.get("run_id"), "goal": str(goal or ""), "held_by": held_by}


def mull_cites(store: Any, run_id: object, trigger: str, *, now: float,
               session_id: str = "reachy") -> list[dict[str, Any]]:
    """BRIEF 764 (4c): what a mull's row cites -- 738's `pass_cites` for its
    pass (the run, then each tool call it made) and, on a pass about a
    conversation that ended, the turns that pass was shown (`kind: "shown"`,
    `shown_turns`, the conversation block's own span). [] for a mull that ran
    no pass. Never raises."""
    if not run_id:
        return []
    try:
        from ..tools.memory import _pass_calls, pass_cites

        cites = pass_cites(store, str(run_id), str(trigger or ""))
        #: 741b's rule cites a recall call only by its returned rows on the
        #: item's note, and a mull has no note: each call the pass made that
        #: is cited by nothing else keeps its bare cite (764 (4c)).
        held = {int(c["id"]) for c in cites if c.get("table") == "ledger"
                and isinstance(c.get("id"), int)} | {int(c["via"]) for c in cites
                                                      if isinstance(c.get("via"), int)}
        cites += [{"table": "ledger", "id": int(r["id"]), "kind": "tool_call"}
                  for r in _pass_calls(store, str(run_id)) if int(r["id"]) not in held]
        if trigger == TRIGGER_ENDED:
            cites += [{"table": "turns", "id": int(t), "kind": "shown"}
                      for t in shown_turns(store, now=now, session_id=session_id) if t]
        return cites
    except Exception:  # noqa: BLE001 - a ground unkept never costs the row
        log.warning("inner_life: the mull's grounds were not read", exc_info=True)
        return []


def _deviation_stamp(deviation: Deviation | None) -> str:
    """`(kind, first_seen)` as one comparable string, or "" for none."""
    if deviation is None:
        return ""
    return f"{deviation.kind}@{deviation.first_seen:.3f}"


def _surprise_stamp(surprise: Surprise | None) -> str:
    """`(event, ts)` as one comparable string, or "" for none."""
    if surprise is None:
        return ""
    return f"{surprise.event}@{surprise.ts:.3f}"


#: BRIEF 398: the arrival pass's instruction, the words turn 19566 read back
#: aloud ("I'm not meant to greet..."). Named so the pass's turn can carry it
#: as a DIRECTIVE (`Turn.directives`) and the deliverer can refuse a spoken
#: reply that restates it, on any session, for `directive_echo.RECENT_S`.
ARRIVAL_DIRECTIVE = "Greeting them is not this thought's to do."
#: Every fixed instruction sentence a trigger's observation may carry. Only
#: these become directives: the rest of an observation is what the robot
#: noticed (a scene's own words), which a reaction may rightly restate.
OBSERVATION_DIRECTIVES: tuple[str, ...] = (ARRIVAL_DIRECTIVE,)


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
    #: BRIEF 352. Who, from the wake's own subject and never a roster lookup;
    #: the observation is a thought's start and not a greeting, which is
    #: `mind_presence`'s.
    if armed.get(TRIGGER_ARRIVAL):
        kind = armed[TRIGGER_ARRIVAL]
        who = arrival_who(kind if isinstance(kind, str) else "")
        return Trigger(
            TRIGGER_ARRIVAL,
            f"{who} arrived",
            f"{who[:1].upper()}{who[1:]} just came into the room. "
            f"{ARRIVAL_DIRECTIVE} Think about what you notice, "
            "and whether any of it is worth returning to later.",
            #: BRIEF 413 (2): the wake's kind rides the trigger so the pass
            #: that is admitted can record which key produced a turn.
            {"kind": kind if isinstance(kind, str) else ""},
        )
    #: **BRIEF 380: THE SCENE BRANCH RETURNS**, on an SEV arming only. A stale
    #: cursor from before decision 75 can still CARRY `armed[scene_change]` as
    #: an object id -- the key is not swept, because sweeping it would lose the
    #: record of what the faculty was doing -- and this function must not fire
    #: on it, which `test_A_STALE_ARMED_SCENE_KEY_DOES_NOT_FIRE` still drives.
    scene = armed.get(TRIGGER_SCENE)
    if _scene_arming_live(scene, now) and scene.get("reason") in ACTIVITY_EVENTS:
        #: BRIEF 381: the ledger's reason, in its own sentence.
        what = str(scene.get("text") or "he is doing something unusual")
        return Trigger(
            TRIGGER_SCENE,
            ("he is doing something he has not done in a long while"
             if scene.get("reason") == ACTIVITY_RETURNING
             else "he is doing something never seen here before"),
            f"{what}. Think about what you make of it, and whether it is "
            "worth a word to him now.",
            dict(scene),
        )
    if _scene_arming_live(scene, now):
        what = str(scene.get("text") or "something")
        return Trigger(
            TRIGGER_SCENE,
            "something striking happened in the room",
            f"Something just happened in the room: {what}. Think about what "
            "you make of it, and whether it is worth a word to him now.",
            dict(scene),
        )
    #: TASK 311. The OBSERVATION is the turn's text and carries no reading:
    #: what the robot expected and what surprised it reach the model through
    #: the FRAME (`_frame_for`), in the system position, which is where every
    #: other per-pass context goes -- the 214 conversation block's own rule,
    #: and the reason is that the user position is persisted as a turn.
    if armed.get(TRIGGER_EXPECTATION):
        return Trigger(
            TRIGGER_EXPECTATION,
            "the day departed from what it expected",
            "Something did not go the way you expected. Think about what you "
            "expected, what happened instead, and whether it is worth "
            "returning to later.",
        )
    #: BRIEF 457: the subconscious handed a thought over to be mulled.
    mull = armed.get(TRIGGER_SUBCONSCIOUS)
    if mull:
        thought = str((mull or {}).get("thought") or "") if isinstance(mull, dict) else ""
        return Trigger(
            TRIGGER_SUBCONSCIOUS,
            "a thought it noticed and wanted to turn over",
            f"Something you noticed a moment ago and wanted to think about: "
            f"{thought.rstrip('.')}. "
            "Think it through, and whether it is worth returning to later.",
            dict(mull) if isinstance(mull, dict) else {},
        )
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


#: BRIEF 354: the observation a pass starts from when the robot CHOSE what to
#: look into -- a topic it named while restless, or one of its own open
#: questions (`activities` hands either in as `topic`). The same research
#: pass, the same budget, the same read-only tool wall: only the starting
#: observation is the robot's own rather than "pick one of your questions".
TOPIC_OBSERVATION = (
    "You were restless and chose this for yourself: {topic}. "
    "Find something out about it."
)


#: BRIEF 369 (4): the line an armed non-conversation pass carries when a topic
#: is under the raise bar. It names the key, so the DETAIL can name it back.
TOPIC_WORK_LINE = (
    "Something you have been turning over and not yet worked on: {topic}. "
    "If you find anything, write it as a DETAIL on it."
)


def _topic_named(work: dict[str, Any]) -> str:
    """A topic as the pass sees it: its question, then its key in brackets."""
    return f"{str(work.get('question') or '').strip()} ({work.get('key')})"


def topic_trigger(topic: str, why: str = "", card: str = "") -> Trigger:
    """354: the trigger of a pass the robot chose the subject of.

    `TRIGGER_QUIET` and NOT a new kind: this is the quiet pass -- restlessness
    with nothing armed -- whose subject the robot named instead of leaving it
    to the frame. A new kind would be a new pass type in every census of
    triggers; the `why` on its row is what says whose choice it was.
    """
    #: TOPIC PAGES (3.6): mulling on a subject it keeps a page on, the pass
    #: is SHOWN the card (`page_cards.card_for`). Its outputs stay what they
    #: are; nothing here lets the inner voice act or write.
    observation = TOPIC_OBSERVATION.format(topic=topic)
    return Trigger(TRIGGER_QUIET, why or topic,
                   f"{observation}\n{card}" if card else observation, {})


def choose_work(topic: dict[str, Any] | None,
                asked: dict[str, Any] | None) -> dict[str, Any] | None:
    """BRIEF 859 (2): the mull's work: his ask when its weighted standing is at
    least the topic's strength, else the topic. PURE."""
    if asked is None:
        return topic
    if topic is None or float(asked.get("strength") or 0.0) >= float(
            topic.get("strength") or 0.0):
        return asked
    return topic


def asked_trigger(store: Any, work: Mapping[str, Any], *, now: float) -> Trigger:
    """BRIEF 859 (2): the quiet pass on his ask. `TRIGGER_QUIET`, as 354's
    chosen topic is: the same pass and budget (the reading pass's when the
    room is quiet), its observation his ask (`asked.pass_observation`)."""
    from mind import asked as mind_asked

    key = str(work.get("key") or "")
    observation = mind_asked.pass_observation(store, key, now=now) or QUIET_OBSERVATION
    return Trigger(TRIGGER_QUIET, f"his ask {key}", observation, {})


def research_budget(r: Readings) -> bool:
    """Is this a pass nothing is waiting on? Task 258 step 1.

    A pure function of the readings, so both arms drive with no store and no
    clock -- `choose_trigger`'s shape, for its reason.

    **THE ROOM DECIDES, NOT THE TRIGGER KIND.** The obvious reading of "when
    nobody is in conversation" is "not the ENDED trigger", and it is wrong in
    the direction that matters: the pass that follows a conversation is
    exactly the one with something to be curious about, and by the time it
    runs the conversation is over by construction. What makes a budget unsafe
    is a turn the engine is serving or about to serve, which is three fields
    on the scene row and has nothing to do with why the pass was triggered.

    **A `None` READING IS NOT QUIET.** Each `scene_*` field is `None` when the
    scene row did not carry it, which is "cannot tell" and not "zero"; the
    permissive readings elsewhere in this file (`since_his_turn_s`,
    `_his_turn_in_the_conversation`) fail toward TAKING a pass, because the
    cost of their being wrong is one model call. The cost here is different:
    the research budget spends up to ten calls and five minutes of an engine
    that may be about to serve his voice, so it requires positive evidence of
    quiet and falls back to the voice-adjacent budget without it. Fail-closed
    on the expensive option, fail-open on the pass itself.

    `HIS_TURN_FADE_S` is `moment`'s own constant and is IMPORTED rather than
    restated: it already means "his turn is recent enough to matter" there,
    and a second 120 in this file would be the two-spellings fault on a number
    two faculties must agree about.
    """
    from ..social.moment import HIS_TURN_FADE_S

    if r.scene_runs_in_flight is None or r.scene_runs_in_flight > 0:
        return False
    if r.scene_speaking is None or r.scene_speaking:
        return False
    if r.scene_onset_busy is None or r.scene_onset_busy:
        return False
    #: `None` here is "he has never spoken on this store", which IS quiet --
    #: the one `None` in this function that is evidence rather than an absence
    #: of it, and the reason this clause is written the other way round.
    return r.since_his_turn_s is None or r.since_his_turn_s >= HIS_TURN_FADE_S


def take_readings(store: Any, now: float, *, scene_key: str = "social.scene",
                  expectation: bool = True) -> Readings:
    """The sources, read in one call. Never raises.

    **TASK 311: `expectation` IS THE KNOB, AND IT IS SPENT HERE RATHER THAN IN
    THREE PLACES.** `BRAIN_MIND_EXPECTATION` off must stop the trigger arming
    AND stop the frame carrying a line; both hang off the two readings below,
    so leaving them `None` turns the whole half off at one seam. A second
    guard in `choose_trigger` and a third in `_frame_for` would be two more
    things to keep in step with this one, and the off path would be the one
    nobody drives.

    Default True because the knob's default is ON (`MindConfig.expectation`),
    and because a double built in a test that predates the field must get the
    live behaviour rather than a silent off -- `_budget`'s `getattr` idiom,
    stated for the same reason.
    """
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
    arrival_ts, arrival_kind = _newest_arrival(store)
    census = (_arrival_census(store, now)
              if arrival_kind and not arrival_identity(arrival_kind)[1] else None)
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
        rhythm_deviation=_newest_deviation(store) if expectation else None,
        #: BRIEF 739: no surprise reading. Predict is retired, and its
        #: consumable's surprise was the only source of one.
        surprise=None,
        arrival_ts=arrival_ts,
        arrival_kind=arrival_kind,
        arrival_census=census,
        scene_event=newest_scene_event(store, now),
        activity_raise=newest_activity_raise(store),
        subconscious_mull=newest_subconscious_mull(store),
    )


def newest_subconscious_mull(store: Any) -> tuple[int, str, float] | None:
    """BRIEF 457: the newest `subconscious.thought` of kind `mull`, or None.

    ONE query on the `(source, event, id)` index. Never raises.
    """
    try:
        rows = store.query("ledger", where={"source": SUBCONSCIOUS_LEDGER_SOURCE,
                                            "event": SUBCONSCIOUS_EVENT},
                           order="id desc", limit=SUBCONSCIOUS_SCAN)
    except Exception:  # noqa: BLE001 - an unreadable ledger is not a trigger
        log.warning("inner_life: the subconscious rows could not be read", exc_info=True)
        return None
    for row in rows or ():
        body = row.get("json") if isinstance(row, dict) else None
        if not isinstance(body, dict) or body.get("kind") != "mull":
            continue
        thought = str(body.get("thought") or "").strip()
        at = body.get("at")
        if thought and isinstance(at, (int, float)) and isinstance(row.get("id"), int):
            return int(row["id"]), thought, float(at)
    return None


def newest_activity_raise(store: Any) -> ActivityRaise | None:
    """BRIEF 381: the newest seen-activity lifecycle row, or None. Never raises.

    ONE query over `source = "rhythm"` newest first; the first row whose event
    is one of `seen_activity.EVENTS` is the reading.
    """
    try:
        rows = store.query("ledger", where={"source": ACTIVITY_SOURCE},
                           order="id desc", limit=ACTIVITY_SCAN)
    except Exception:  # noqa: BLE001 - an unreadable ledger is not a trigger
        log.warning("inner_life: the seen-activity rows could not be read", exc_info=True)
        return None
    for row in rows or ():
        body = row.get("json") if isinstance(row, dict) else None
        if isinstance(body, str):
            try:
                body = _json.loads(body)
            except ValueError:
                continue
        if not isinstance(body, dict) or body.get("event") not in ACTIVITY_EVENTS:
            continue
        #: BRIEF 396: a row written from a null observation (before the
        #: ledger refused them) is no activity and arms nothing. BRIEF 397:
        #: nor is one written from camera narration.
        if is_refused_activity(body.get("text")):
            continue
        at = body.get("at")
        if not isinstance(at, (int, float)) or not isinstance(row.get("id"), int):
            continue
        return ActivityRaise(ledger_id=int(row["id"]), reason=str(body["event"]),
                             text=str(body.get("reason") or body.get("text") or ""),
                             at=float(at), phrase=str(body.get("phrase") or ""),
                             who=str(body.get("who") or ""))
    return None


def newest_scene_event(store: Any, now: float, *,
                       fresh_s: float = SCENE_FRESH_S) -> SceneEvent | None:
    """BRIEF 380: the newest EMITTED `sev_event` inside `fresh_s`, or None.

    The room block's own reader (`assembly.scan_scene_events`) and its own
    filter (`blocks.happening`, which keeps emitted rows with a readable stamp
    and ranks by salience) -- then the NEWEST by ledger id, because an edge is
    about what happened last, not what was loudest. Never raises.
    """
    from ..context.assembly import scan_scene_events
    from ..context.blocks import happening

    try:
        rows = scan_scene_events(store)
    except Exception:  # noqa: BLE001 - an unreadable ledger is not a trigger
        log.warning("inner_life: the scene events could not be read", exc_info=True)
        return None
    fresh = [e for e in happening(rows, now=now, max_age_s=fresh_s, top_n=len(rows))
             if e.get("ledger_id") is not None]
    if not fresh:
        return None
    best = max(fresh, key=lambda e: e["ledger_id"])
    actor = ""
    for row in rows:
        if row.get("id") == best["ledger_id"]:
            body = row.get("json") if isinstance(row.get("json"), dict) else {}
            who = body.get("actor") if isinstance(body.get("actor"), dict) else {}
            actor = str(who.get("name") or "")
            break
    return SceneEvent(ledger_id=int(best["ledger_id"]), text=str(best["text"]),
                      novelty=float(best["novelty"] or 0.0),
                      salience=float(best["salience"]), ts=float(best["ts"]),
                      id=str(best.get("id") or ""), actor=actor)


def _newest_arrival(store: Any) -> tuple[str, str]:
    """`(ts, kind)` of the newest `arrival:*` wake row, or `("", "")`. ONE query.

    The row is perception's (`LedgerWakeSink`, `source = "perception"`,
    `event = "wake"`), found through the `ledger_source_event_id` index and
    filtered to the arrival kinds by `presence.arrival_subject`'s own prefix.
    Newest by ID, which only goes up; the `ts` returned is the one the edge
    compares.
    """
    from mind.common import read_via

    try:
        #: BRIEF 557: through the read-ahead (taken off the loop in the
        #: moment's tick), scoped to perception's rows.
        found = read_via(store, _arrival_wake, tables=("ledger",),
                         sources=(ARRIVAL_WAKE_SOURCE,))
    except Exception:  # noqa: BLE001 - an unreadable ledger is not a trigger
        log.warning("inner_life: the arrival wake could not be read", exc_info=True)
        return "", ""
    return (str(found[0]), str(found[1])) if found else ("", "")


#: BRIEF 557: the arrival wake's writer (`LedgerWakeSink`).
ARRIVAL_WAKE_SOURCE = "perception"


def _arrival_wake(store: Any) -> tuple[str, str] | None:
    """`_newest_arrival`'s one query, as plain strings (`read_via`'s rule)."""
    found = next(iter(store.read_sql(
        "SELECT ts, json_extract(json, '$.kind') FROM ledger WHERE source = ? "
        "AND json_extract(json, '$.event') = ? "
        "AND json_extract(json, '$.kind') LIKE 'arrival:%' "
        "ORDER BY id DESC LIMIT 1",
        (ARRIVAL_WAKE_SOURCE, "wake"),
    )), None)
    if not found or not found[0] or not found[1]:
        return None
    return str(found[0]), str(found[1])


def _arrival_census(store: Any, now: float) -> Any:
    """BRIEF 413 (1): `presence.frame_census` over `state.room_now`, through the
    gates' one reader (`turn/gates.read_room`). None when it cannot be read,
    which bears nothing. Never raises."""
    from ..turn.gates import read_room
    from .presence import frame_census

    try:
        return frame_census(read_room(store), now_wall=float(now))
    except Exception:  # noqa: BLE001 - an unreadable room bears no stranger
        log.warning("inner_life: the frame census could not be read", exc_info=True)
        return None


def arrival_who(kind: str) -> str:
    """Who an arrival wake is about, IN THE WAKE'S OWN WORDS: the name when
    `arrival:<name>` carries one, "someone" for every other subject.

    The name test is `presence.vocabulary`'s, imported (`NAME_RE`, and its
    "none" refusal), so a subject the greeting would not speak is a subject
    this faculty does not name either -- and a roster key (`anon:7`,
    `tr:df0a8a`) never reaches the model's text.
    """
    from .presence import NAME_RE, arrival_subject

    subject = arrival_subject(kind)
    if not subject or subject.lower() == "none" or not NAME_RE.fullmatch(subject):
        return "someone"
    return subject


def _newest_deviation(store: Any) -> Deviation | None:
    """The newest RIPENED deviation on `mind.rhythm_now`, or None.

    **THE KEY IS `rhythm.NOW_STATE` AND THE LIST IS `deviations`, BOTH TAKEN
    BY SYMBOL.** Task 218's finding on this very row is what makes that a rule
    rather than a style: rhythm itself had been BLIND since it was written
    because a reader asked the mind's prefixed `read_state` for a row nothing
    writes, and `ledger source='rhythm'` held zero rows all time. A key typed
    here would be the same fault in the consumer.

    `deviations` and never `deviations_raw`: the ripening (600 s by kind, rule
    157) is rhythm's own confidence gate, and an unripe entry is a reading the
    comparator has not stood behind yet.
    """
    from mind.rhythm import NOW_STATE

    row = _state(store, NOW_STATE, prefixed=True) or {}
    entries = row.get("deviations")
    if not isinstance(entries, (list, tuple)):
        return None
    best: Deviation | None = None
    for entry in entries:
        if not isinstance(entry, dict) or not entry.get("kind") or not entry.get("text"):
            continue
        first = _float(entry.get("first_seen"))
        if first is None:
            continue
        if best is None or first > best.first_seen:
            best = Deviation(kind=str(entry["kind"]), text=str(entry["text"]),
                             first_seen=first)
    return best


def since_his_turn_s(store: Any, *, now: float,
                     session: str | None = None) -> float | None:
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

    BRIEF 695b: `session`, when given, counts his turns in that session only
    (the social gate's dampers pass the live one, `interests.live_session()`,
    so a bench or `reachy-iv` turn is not his turn); None reads every session,
    the call every other reader makes.
    """
    from mind.common import read_via

    try:
        #: BRIEF 557: through the read-ahead, so the social moment's tick
        #: (`Gate._his_turn_damper`, 201 ms on the loop 2026-11-18) is served
        #: it from a read taken on a worker thread.
        if session is None:
            found = read_via(store, his_turn_ts, tables=("turns",))
        else:
            found = read_via(store, his_turn_ts, session, tables=("turns",))
    except Exception:  # noqa: BLE001 - a reading never costs a tick
        log.warning("inner_life: his last turn could not be read", exc_info=True)
        return None
    if not found:
        return None
    stamp = _epoch(found)
    return None if stamp is None else max(0.0, now - stamp)


def his_turn_ts(store: Any, session: str | None = None) -> str | None:
    """BRIEF 557: `since_his_turn_s`'s one query: the stamp of his newest
    turn, or None. A module-level reader (`read_via`'s rule), held by the
    social moment (`moment.hold_tick_reads`), with and (695b) without
    `session`, the one session his turn is counted in."""
    from ..row_keys import HIS_TURN_SOURCES, TURN_ROLE_HIS

    marks = ",".join("?" for _ in HIS_TURN_SOURCES)
    where, params = "", ()
    if session is not None:
        where, params = " AND session_id = ?", (str(session),)
    found = next(iter(store.read_sql(
        f"SELECT ts FROM turns WHERE role = ? AND source IN ({marks}){where} "
        "ORDER BY id DESC LIMIT 1",
        (TURN_ROLE_HIS, *HIS_TURN_SOURCES, *params),
    )), None)
    return str(found[0]) if found and found[0] else None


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
        found = next(iter(store.read_sql(
            "SELECT id FROM ledger WHERE source = ? "
            "AND json_extract(json, '$.event') = ? ORDER BY id DESC LIMIT 1",
            ("perception", "object.enter"),
        )), None)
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
    found = store.read_sql(sql, params)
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


#: BRIEF 443 (3): a WONDER that re-armed an open row rather than minting one,
#: counted beside `WONDER` (which counts every one written either way).
WONDER_REARMED_COUNT = "wonder_rearmed"
#: BRIEF 697c (2): a WONDER with no line to him, kept as the thought it is.
WONDER_THOUGHT_COUNT = "wonder_thought"
#: BRIEF 697c (1): a WONDER whose line repeats an open item's, which it
#: reinforced (`curiosity.repeat_of`).
WONDER_REPEAT_COUNT = "wonder_repeat"


def _wonder_intended(store: Any, text: str, *, now: float, run_id: str) -> bool:
    """BRIEF 445 (4): a WONDER shaped "when X, do Y" goes to `intentions`."""
    from mind import intentions as intentions_engine

    parsed = intentions_engine.parse_when_do(text)
    if parsed is None:
        return False
    when, do = parsed
    row, _why = intentions_engine.intend(
        store, do, when, now=now, source=f"{SOURCE}:{run_id}" if run_id else SOURCE)
    return row is not None


def shown_turns(store: Any, *, now: float, session_id: str = "reachy") -> list[int]:
    """BRIEF 715 (a): the turn ids of the exchange an ended pass is shown
    (`deliver.conversation_rows`, the block's own span). Never raises."""
    try:
        return [int(row.get("id") or 0) for _at, row in deliver.conversation_rows(
            store, now=now, session_id=session_id)]
    except Exception:  # noqa: BLE001 - nothing shown grounds nothing
        log.warning("inner_life: the shown turns were not read", exc_info=True)
        return []


def _asked_key(key: object) -> bool:
    """BRIEF 859: does a line's key name one of his asks (`mind.asked`)?"""
    from mind.asked import is_key

    return is_key(str(key or "").strip())


def apply_effects(store: Any, effects: list[dict[str, Any]], *,
                  now: float, event: dict[str, Any] | None = None,
                  session_id: str = "reachy", run_id: str = "",
                  lines: Mapping[str, Sequence[float]] | None = None,
                  trigger: str = "", talk_end: float | None = None) -> dict[str, int]:
    """Every parsed line, applied by the MIND. Never by the model.

    The counts are the row's payload and the only record of what a pass did;
    the text goes into the stores that own it (moments, curiosities, the
    agenda) and never into this row.

    **THE VOCABULARIES ARE CHECKED HERE, WHERE THEY LIVE.** `deliver` parses
    the SHAPE of a line; a mood tag is `mind.mood.EMOTION_TAGS` and an agenda
    moment is `mind.agenda.RAISE_MOMENTS`, so those are imported and asked. A parser
    carrying a copy of either would be two spellings of one list, which is how
    `pcm_sec` happened.
    """
    #: BRIEF 376: an IDEA's moment is checked against the moments a raiser
    #: asks at; one the model names that no raiser asks at defaults to `any`.
    from mind.agenda import MOMENT_ANY, RAISE_MOMENTS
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
    #: BRIEF 443: the rows this pass's WONDERs landed on, and how many re-armed.
    wondered: set[str] = set()
    counts[WONDER_REARMED_COUNT] = 0
    #: BRIEF 449 (3): the RESOLVEs this pass refused for want of a source.
    refused_resolves = 0
    #: BRIEF 730 (1): WHICH PASS WROTE A RESOLVE OR A DETAIL, on its ledger
    #: row, so `mind.found` can offer what the pass after a talk looked up at
    #: once and link it to that talk. Present only when the caller says.
    stamp: dict[str, Any] = {}
    if trigger:
        stamp = {"pass": str(trigger), "run_id": str(run_id or "")}
        if trigger == TRIGGER_ENDED:
            stamp["session"] = str(session_id or "")
            if talk_end is not None:
                stamp["talk_end"] = round(float(talk_end), 3)

    def drop(reason: str) -> None:
        counts["dropped"] += 1
        drops[reason] = drops.get(reason, 0) + 1
    #: BRIEF 380 (3): ONE reaction per pass, and only on a scene pass.
    reacted = False
    for effect in effects:
        kind = str(effect.get("kind"))
        text = str(effect.get("text") or "")
        #: BRIEF 957: EVERY CLAIM SAYS WHAT IT RESTS ON, AND CODE DECIDES. A
        #: NOTE, REFLECT, REMEMBER or WONDER line ends with its closed field
        #: (`[rests: happened <row>]`, `he_said <his turn>`, `i_said`,
        #: `guess`); `own_word.gate_tag` stores it, keeps it marked as a guess,
        #: or refuses it (no field, its own words alone, a ref that does not
        #: resolve or is of the wrong kind). A SELF line's field goes to
        #: `selfhood.offer`, which judges it. A DETAIL (a finding) carries its
        #: own required source, its rests-on: one that cites a turn must cite a
        #: turn of HIS (`resolve_source`); its own reply is refused.
        verdict: dict[str, Any] | None = None
        if kind in OWN_WORD_KINDS:
            verdict = own_word.gate_tag(store, site=f"inner_life.{kind.lower()}", text=text,
                                        tag=effect.get("rests"), now=now, writer=WRITER)
            if verdict["outcome"] == own_word.REFUSED:
                drop(f"{kind.lower()}_{verdict['why']}")
                continue
            if kind != "WONDER":
                #: A WONDER's question is not marked (it may be asked him);
                #: its thought is, where it is kept (`note_curiosity_outcome`).
                text = own_word.stored_text(text, verdict)
        elif kind == "DETAIL" and _TURN_SOURCE.match(str(effect.get("source") or "")) \
                and resolve_source(store, effect.get("source")) is None:
            own_word.refuse(store, site="inner_life.detail", text=text, now=now, writer=WRITER,
                            verdict={"why": own_word.WHY_UNRESOLVED,
                                     "ref": str(effect.get("source") or "")[:80]})
            drop(f"detail_{own_word.WHY_UNRESOLVED}")
            continue
        rested = own_word.row_fields(verdict) if verdict else None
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
            route_effects.mark_moment(store, text[:500], now=now, source=SOURCE, rests=rested)
        elif kind in ("REFLECT", "REMEMBER"):
            route_effects.mark_moment(
                store, text[:1000], now=now, source=f"{SOURCE}_{kind.lower()}",
                significance="normal", rests=rested,
            )
        elif kind == "SELF":
            #: BRIEF 686 (2): offered to the self-ledger; the soul is edited
            #: only at night, by the soul faculty, and never by this pass.
            from mind import selfhood

            raw = str(effect.get("refs") or "")
            #: BRIEF 957: the line's field, judged by `selfhood.offer`.
            tag = effect.get("rests") or {}
            offered = selfhood.offer(store, text, origin=selfhood.ORIGIN_INNER, now=now,
                                     refs=selfhood.parse_refs(raw), raw=raw,
                                     rests_on=tag.get("on"), rests_ref=tag.get("ref", ""))
            if offered.get("outcome") == "refused":
                drop("self_refused")
                continue
        elif kind == "WONDER" and _wonder_intended(store, text, now=now, run_id=run_id):
            #: BRIEF 445 (4): "when X, do Y" is a plan, not a question; it is
            #: counted as the WONDER it was and written to intentions.
            pass
        elif kind == "WONDER":
            #: **BRIEF 697c (2): A WONDER IS NAMED TO HIM.** Its curiosity --
            #: so every agenda item it becomes -- is asked by its line to him
            #: (697 B's `to_him_line`), the wonder kept beside it as the
            #: thought; NONE, no line or a line refused mints nothing and the
            #: wonder is kept as its own reflection. 697 B's sort had
            #: inner-life wonders as names, said of him in the third person.
            from mind import curiosity as mind_curiosity
            from mind import recount as mind_recount
            from mind import residents as mind_residents

            wonder = text
            #: BRIEF 825: A DOUBT ABOUT ITS OWN HEARING IS NOT A CURIOSITY. The
            #: line's slot says so (`HEARING`), or the code finds it (a quoted
            #: stretch of a ground turn asked about as heard): nothing is kept,
            #: not even the thought.
            declared = str(effect.get("to_him") or "").strip(" .").upper() \
                == hearing_mod.WONDER_WORD
            heard_why = _on_hearing(
                store, fragment_mod.SITE_WONDER, text=[wonder, str(effect.get("to_him") or "")],
                refs=[wonder, str(effect.get("to_him") or ""),
                      _pass_ground(store, str(run_id or ""), str(trigger or ""),
                                   f"{wonder} {effect.get('to_him') or ''}")],
                now=now, declared=declared)
            if heard_why:
                drop(f"wonder_{heard_why}")
                continue
            #: BRIEF 740 (2): an inner-life line in its own first person.
            text, _not_said = mind_residents.to_him_line(effect.get("to_him"),
                                                         origin="inner_life")
            #: BRIEF 715 (a): a line that recounts an exchange carries the
            #: live turns it rests on, from what the pass was shown (the
            #: exchange it is shown, `shown_turns`); with none it stays a
            #: thought and mints no line and no item.
            rests: list[int] = []
            if text:
                text, rests, _why = mind_recount.gate_line(
                    store, text, shown=shown_turns(store, now=now, session_id=session_id))
                if _why:
                    drop("wonder_ungrounded_recount")
            #: BRIEF 803: a line resting on a turn of his that was cut off (or
            #: naming one) mints nothing; the wonder is kept as its thought.
            if text and _on_fragment(store, fragment_mod.SITE_WONDER, [rests, wonder, text],
                                     now=now):
                drop("wonder_on_fragment")
                text = ""
            if not text:
                #: A bare `WONDER NONE` (697c's bench, one of 24 passes) wonders
                #: nothing, so nothing is kept.
                if wonder.strip(" .").upper() != mind_residents.TO_HIM_NONE:
                    route_effects.mark_moment(store,
                                              own_word.stored_text(wonder, verdict or {})[:1000],
                                              now=now, source=f"{SOURCE}_reflect",
                                              significance="normal", rests=rested)
                counts[WONDER_THOUGHT_COUNT] = counts.get(WONDER_THOUGHT_COUNT, 0) + 1
                counts[kind] = counts.get(kind, 0) + 1
                continue
            #: BRIEF 697c (1): a line near in meaning to an open item's line
            #: reinforces it and mints nothing.
            repeat = mind_curiosity.repeat_of(store, text, lines, now=now)
            if repeat is not None and repeat[0] not in wondered and mind_curiosity.rearm(
                    store, repeat[0], now=now, origin=SOURCE, writer=WRITER,
                    score=repeat[1]):
                wondered.add(repeat[0])
                counts[WONDER_REPEAT_COUNT] = counts.get(WONDER_REPEAT_COUNT, 0) + 1
                counts[kind] = counts.get(kind, 0) + 1
                continue
            #: BRIEF 443 (3): THE VERB SAYS WHICH HAPPENED -- minted, re-armed
            #: or refused -- and a WONDER landing on a row this pass already
            #: wrote or re-armed is not tried again.
            target, _how = route_effects.curiosity_target(store, text[:500], now=now)
            if target in wondered:
                drop("wonder_same_pass")
                continue
            outcome, landed = route_effects.note_curiosity_outcome(
                store, text[:500], now=now, why=f"{SOURCE}", topic=None,
                thought=wonder[:1000], rests_on=(verdict or {}).get("rests_on"),
                rests_ref=(verdict or {}).get("ref", ""))
            if landed is None:
                #: BRIEF 638 (4): one he already answered is its own drop.
                drop("wonder_answered" if outcome == route_effects.WONDER_ANSWERED
                     else "wonder_not_written")
                continue
            wondered.add(landed)
            mind_recount.stamp_rests_on(store, landed, rests)
            if outcome == route_effects.WONDER_MINTED:
                #: BRIEF 738 (5): the mull's question cites its grounds.
                _stamp_cites(store, landed, run_id=str(run_id or ""),
                             kind=str(trigger or ""), event=event)
            if outcome == route_effects.WONDER_REARMED:
                counts[WONDER_REARMED_COUNT] += 1
            elif event:
                #: BRIEF 668: a question minted on a SCENE pass about a thing
                #: of the room stands on the scene line alone.
                _stamp_scene_ground(store, landed, text, event)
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
            if moment not in RAISE_MOMENTS:
                #: BRIEF 697 A (1): a moment the line led its routing with
                #: ("quiet_settled — ask if ...") is named, and is the
                #: topic item's moment (`idea_parts`), so it is not defaulted.
                moment = idea_parts(subject, str(effect.get("text") or subject))[1] \
                    or moment
            if moment not in RAISE_MOMENTS:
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
                         "under %s", moment, RAISE_MOMENTS, MOMENT_ANY)
                moment = MOMENT_ANY
                #: COUNTED AS ITS OWN OUTCOME, beside `IDEA` and not inside
                #: `drops`. It is a KEPT idea, so counting it as a drop would
                #: say the opposite of what happened; and leaving it uncounted
                #: would make a model that never names a moment correctly
                #: indistinguishable from one that always does, which is the
                #: census that decides whether the frame's line is worth
                #: keeping at all.
                counts["idea_default_moment"] = counts.get("idea_default_moment", 0) + 1
            #: **BRIEF 369 (3): NOTHING IS RAISED RAW.** An IDEA no longer
            #: writes an agenda Item from the pass that thought it (decision
            #: 142: the robot "is not pushed towards the refined topics"). It
            #: JOINS the live topic it is about -- its subject alone, or its
            #: whole line, whichever matches better -- as a piece of work or a
            #: re-derivation; or, matching none, it becomes a NEW topic row
            #: with no work on it. The topic reaches the agenda only once it
            #: has been worked on (`mind.topics.agenda_items`).
            #: BRIEF 803: an idea naming a turn of his that was cut off is no
            #: topic's work and no new topic.
            if _on_fragment(store, fragment_mod.SITE_IDEA,
                            [subject, str(effect.get("text") or "")], now=now):
                drop("idea_on_fragment")
                continue
            #: BRIEF 825: an idea that is a doubt about what was heard is
            #: nothing to raise.
            heard_why = _on_hearing(store, fragment_mod.SITE_IDEA,
                                    text=[subject, str(effect.get("text") or "")],
                                    refs=[subject, str(effect.get("text") or "")], now=now)
            if heard_why:
                drop(f"idea_{heard_why}")
                continue
            if not _idea_topic(store, effect, subject, now=now, counts=counts,
                               event=event, run_id=str(run_id or ""),
                               trigger=str(trigger or "")):
                drop("idea_not_written")
                continue
        elif kind in ("RESOLVE", "DETAIL") and _asked_key(effect.get("key")):
            #: BRIEF 859 (2): A LINE ON HIS ASK is kept on it: a DETAIL as a
            #: note with its source, a RESOLVE as what it came to (a thought
            #: of its own, so its text stands where a source would).
            from mind import asked as mind_asked

            if not mind_asked.on_line(store, str(effect.get("key") or ""), kind=kind,
                                      text=str(effect.get("text") or ""),
                                      source=str(effect.get("source") or ""),
                                      run_id=str(run_id or ""), now=now):
                drop("asked_no_such_item")
                continue
        elif kind == "RESOLVE":
            if resolve_source(store, effect.get("source")) is None:
                #: BRIEF 440: NEVER WRITTEN, AND SAID SO.
                log.info("inner_life: RESOLVE of %s refused: source %r is neither "
                         "a turn, a tool row nor a URL",
                         str(effect.get("key") or "")[:120],
                         str(effect.get("source") or "")[:120])
                drop("resolve_source_refused")
                #: BRIEF 449 (3): and COUNTED, the 443 way (one row per pass).
                refused_resolves += 1
                continue
            if not _resolve_curiosity(store, effect, now=now, stamp=stamp):
                drop("resolve_no_such_curiosity")
                continue
        elif kind == "DETAIL":
            #: BRIEF 803: A DETAIL WHOSE SOURCE IS A TURN OF HIS THAT WAS CUT
            #: OFF IS NOT KEPT. 11-21's "the ask itself ("How about") came
            #: through truncated" (source `turn 37641`) became a topic's work
            #: and was raised 13 days later; a fragment is clarified in its
            #: exchange or never.
            if _on_fragment(store, fragment_mod.SITE_DETAIL, effect.get("source"), now=now,
                            key=str(effect.get("key") or "")):
                drop("detail_on_fragment")
                continue
            #: BRIEF 825: A DETAIL THAT IS A DOUBT ABOUT WHAT WAS HEARD IS NOT
            #: KEPT. 11-20's "the garbled
            #: names came through the input channel" (source `turns 36869,
            #: 36872-36875`, all overheard) became a topic's work and was
            #: raised on 12-05 as "did you actually say those?".
            heard_why = _on_hearing(store, fragment_mod.SITE_DETAIL,
                                    text=str(effect.get("text") or ""),
                                    refs=effect.get("source"), now=now,
                                    key=str(effect.get("key") or ""))
            if heard_why:
                drop(f"detail_{heard_why}")
                continue
            if not _detail_curiosity(store, effect, now=now, stamp=stamp):
                drop("detail_no_such_curiosity")
                continue
        elif kind == "REACT":
            #: **BRIEF 380 (3): THE REACTION.** A scene pass that has something
            #: to say about what he just did writes ONE agenda item of origin
            #: `reaction`, through `mind_say`'s writer, bound to the event the
            #: pass was armed by. Anywhere else the line has no event to be
            #: about and is dropped by name; a second one in a pass likewise.
            if not event:
                drop("react_no_event")
                continue
            if reacted:
                drop("react_extra")
                continue
            from .say import ITEM as SAY_ITEM
            from .say import offer_reaction

            #: BRIEF 382: above a threshold it is spoken at once -- the
            #: judgment here, the bound in the writer, the speaking the
            #: decider's (an obligation, never a second speaker).
            said = offer_reaction(store, text, event=event, now=now,
                                  immediate=reaction_immediacy(
                                      store, event, now=now, session_id=session_id))
            if said.get("outcome") != SAY_ITEM:
                drop(f"react_{said.get('outcome') or 'refused'}")
                continue
            reacted = True
        elif kind == "GOAL":
            route_effects.mark_moment(
                store, f"goal {effect.get('id')} done", now=now,
                source=f"{SOURCE}_goal", significance="normal",
            )
        else:
            drop("unknown_kind")
            continue
        counts[kind] = counts.get(kind, 0) + 1
    if refused_resolves:
        from mind import residents as mind_residents

        mind_residents.record_refused(store, now=now, faculty=SOURCE, reason=WHY_NO_SOURCE,
                                      beats=(), writer=WRITER, count=refused_resolves)
    if drops:
        counts["drops"] = drops  # type: ignore[assignment]
    return counts


def _stamp_scene_ground(store: Any, key: str, text: str,
                        event: Mapping[str, Any] | None) -> bool:
    """BRIEF 668: the record a scene pass minted stands on the scene line
    `event` alone when its words name a thing perception has in the room; its
    ground is stamped (`mind.sighting.stamp_record`) so the agenda gates it
    until a close look. Never raises."""
    if not event or not key:
        return False
    try:
        from mind import sighting

        thing = sighting.named_label(text, sighting.room_labels(store))
        if not thing:
            return False
        line = f"sev:{event.get('ledger_id') or event.get('id') or ''}"
        return sighting.stamp_record(store, key, thing=thing, line=line)
    except Exception:  # noqa: BLE001 - a stamp never costs the pass
        log.warning("inner_life: the scene ground of %s was not stamped", key,
                    exc_info=True)
        return False


#: BRIEF 715 (3): an IDEA refused as a question (not a line to him, or a
#: recount) and kept as a reflection, counted on the pass row.
IDEA_THOUGHT_COUNT = "idea_thought"


def _idea_topic(store: Any, effect: dict[str, Any], subject: str, *, now: float,
                counts: dict[str, Any], event: Mapping[str, Any] | None = None,
                run_id: str = "", trigger: str = "") -> bool:
    """BRIEF 369: an IDEA joins its topic or arms one. Counts which, by state."""
    from mind import topics

    line = str(effect.get("text") or subject).strip()
    #: BRIEF 368 (amendment 19:00Z): THE ROUTING TEXT AFTER THE PIPE IS NOT
    #: CONTENT. The join and the re-derivation test read the THOUGHT -- the
    #: subject -- so the same thought with another moment or target is a
    #: re-derivation, not a piece of work. A subject too thin to be a thought
    #: on its own (under `topics.MIN_SHARED` content words: "music", "ryan",
    #: "arrival", the live shape that put the content after the pipe) is read
    #: with its whole line, as 369 read every line.
    thought = idea_thought(subject, line)
    joined = topics.join(store, [thought], now=now, writer=SOURCE,
                         content=thought)
    if joined is not None:
        name = f"idea_{joined['work']}"
        counts[name] = counts.get(name, 0) + 1
        return True
    #: **BRIEF 697 A (1): THE NEW TOPIC IS NAMED BY ITS SUBJECT ALONE.** Its
    #: question was `line[:500]`, the whole line, so 28 of 664's 31 IDEA names
    #: carried ` | <moment>` and "next time ..." text into what reaches him.
    #: The routing is kept, as the topic item's moment and why
    #: (`topics.stamp_idea`), not in its name. The join above is unchanged.
    name, moment, why = idea_parts(subject, line)
    #: **BRIEF 715 (3): AN IDEA THAT BECOMES A CURIOSITY PASSES THE LINE-TO-HIM
    #: GATE** (697 B's `residents.to_him_line`, as loom, reverie, preoccupation
    #: and the WONDER do), **AND A RECOUNT IS NEVER A CURIOSITY'S QUESTION**
    #: (`mind.recount`). 11-30 20:09Z: "IDEA I asked you that one straight and
    #: you gave me the name of the thing instead of an answer, ..." became a
    #: question, and at 22:24Z a remark on it voiced a question never asked.
    #: Refused, the idea is kept as the reflection it is; nothing is minted.
    from mind import recount as mind_recount
    from mind import residents as mind_residents

    said, _not_said = mind_residents.to_him_line(name)
    if not said or mind_recount.is_recount(name):
        route_effects.mark_moment(store, line[:1000], now=now, source=f"{SOURCE}_reflect",
                                  significance="normal")
        counts[IDEA_THOUGHT_COUNT] = counts.get(IDEA_THOUGHT_COUNT, 0) + 1
        return True
    #: BRIEF 957: an IDEA is its own thinking, carrying no field; the
    #: question it mints rests on its guess and is kept marked as one.
    outcome, key = route_effects.note_curiosity_outcome(
        store, name[:500], now=now, why=f"{SOURCE} idea", topic=subject[:200],
        rests_on=own_word.GUESS)
    if key is None:
        return False
    counts["idea_new_topic"] = counts.get("idea_new_topic", 0) + 1
    if outcome == route_effects.WONDER_MINTED:
        topics.stamp_idea(store, key, moment=moment, why=why)
        #: BRIEF 741b (3): the idea cites its pass, and a scene pass's seen
        #: row: "You grabbed the boom again ..." (7967261) was the camera's.
        _stamp_cites(store, key, run_id=run_id, kind=trigger, event=event)
    _stamp_scene_ground(store, key, line, event)
    return True


#: BRIEF 697 A (1): what joins a moment named after the pipe to the rest of
#: the line ("quiet_settled — ask if ...", "noticed: next time ...").
_ROUTING_JOINT = " \t-\u2013\u2014:;,."


#: BRIEF 697 A (1): words after the bar that say WHEN or HOW to raise it,
#: not what it is ("next time he's at the desk ...", "ask whether ...").
_ROUTING_CUE_RE = re.compile(
    r"^(?:next time|the next time|when|whenever|if|once|after|before|later|"
    r"tonight|tomorrow|this (?:morning|afternoon|evening)|ask|say|mention|offer|"
    r"float|raise|bring)\b", re.I)


def idea_parts(subject: str, line: str) -> tuple[str, str, str]:
    """BRIEF 697 A (1): an IDEA line as `(name, moment, why)`. Pure.

    The NAME is everything before the bar; the line after it is routing: a
    leading moment of `RAISE_MOMENTS` is the moment, the rest the why. Two
    live shapes put CONTENT after the bar (664's and 369's rows): a moment in
    the subject's slot ("noticed | the desk's lack of edges ...") names the
    item by what follows it, and a subject too thin to be a thought alone
    (under `topics.MIN_SHARED` content words, the join's own test) followed
    by words that are not routing (`_ROUTING_CUE_RE`: "next time ...", "ask
    ...") is named by both ("music: Atlas Sound's Octoberland"). No moment
    named is "".
    """
    from mind.agenda import RAISE_MOMENTS

    from mind import topics

    subject = " ".join(str(subject or "").split())
    text = " ".join(str(line or "").split())
    head, sep, after = text.partition(" | ")
    if not sep:
        head, sep, after = text.partition("|")
    after = after.strip() if sep else ""

    def leading_moment(words: str) -> tuple[str, str]:
        first = words.split(" ", 1)[0].strip(_ROUTING_JOINT).lower()
        if first in RAISE_MOMENTS:
            return first, words[len(words.split(" ", 1)[0]):].strip(_ROUTING_JOINT)
        return "", words

    if subject.lower().strip(_ROUTING_JOINT) in RAISE_MOMENTS and after:
        moment, rest = leading_moment(after)
        return rest or after, moment or subject.lower().strip(_ROUTING_JOINT), ""
    moment, why = leading_moment(after)
    if why and len(topics.words(subject)) < topics.MIN_SHARED \
            and not _ROUTING_CUE_RE.match(why):
        return f"{subject}: {why}", moment, ""
    return subject or head.strip(), moment, why


def idea_thought(subject: str, line: str) -> str:
    """368: an IDEA's thought, without its routing text. See `_idea_topic`."""
    from mind import topics

    subject = str(subject or "").strip()
    if len(topics.words(subject)) >= topics.MIN_SHARED:
        return subject
    return str(line or subject).strip()


#: BRIEF 440: how many open questions the ended pass is shown, newest first.
QUESTIONS_SHOWN = 12
QUESTIONS_HEAD = "## Open questions about him"


def open_questions_block(store: Any, *, limit: int = QUESTIONS_SHOWN) -> str:
    """BRIEF 440 (2): the open questions, by key, for the ended pass. "" if none.

    A QUESTION, not an arm: the robot's own loom, reverie and preoccupation
    musings and its glances are not things he can answer (`residents.is_arm`).
    Newest first by birth, so a question from yesterday's desk is above one
    from last week.
    """
    from mind import curiosity as curiosity_engine
    from mind import residents

    rows = [(k, r) for k, r in curiosity_engine.open_rows(store)
            if not residents.is_arm(k, r) and str(r.get("question") or "").strip()]
    if not rows:
        return ""
    from mind.common import epoch

    def born(row: dict[str, Any]) -> float:
        return epoch(row.get("first_seen")) or epoch(row.get("created_at")) or 0.0

    rows.sort(key=lambda kr: -born(kr[1]))
    lines = [f"- {k}: {str(r.get('question') or '').strip()[:200]}" for k, r in rows[:limit]]
    return "\n".join([
        QUESTIONS_HEAD,
        "If he answered one of these in the conversation below, close it: "
        "RESOLVE <key> | turn <id> | <his words that answer it, and how>, with "
        "the id of his turn that answered it.",
        *lines,
    ])


ANSWERED_HEAD = "## Already answered by him"


def answered_block(store: Any, *, limit: int = QUESTIONS_SHOWN) -> str:
    """BRIEF 638 (4): THE PASS IS SHOWN WHAT HE HAS ALREADY ANSWERED, newest
    first, with his words, so it does not wonder the same thing again. ""
    when he has answered nothing (the frame is as it was, byte for byte).
    The mint is refused as well (`curiosity.answered`); this is the pass
    knowing why."""
    from mind.common import epoch

    from mind import curiosity as curiosity_engine
    from mind import residents

    #: BRIEF 638c: a realization his words settled is the robot's own
    #: conclusion, not a question he answered; it is not listed.
    #: BRIEF 648: `answered_by_him` is a resolved row: the resolved rows.
    rows = [(k, r) for k, r in residents.read_resolved_curiosities(store)
            if curiosity_engine.answered_by_him(r) and str(r.get("question") or "").strip()
            and not curiosity_engine.is_realization(k, r)]
    if not rows:
        return ""
    rows.sort(key=lambda kr: -(epoch(kr[1].get("resolved_at")) or 0.0))
    lines = [f"- {str(r.get('question') or '').strip()[:200]} -- he said: "
             f"\"{str(r.get('answer') or '').strip()[:200]}\"" for _k, r in rows[:limit]]
    return "\n".join([
        ANSWERED_HEAD,
        "Do not wonder these again. A new question on one of them must ask "
        "something his answer does not cover.",
        *lines,
    ])


#: BRIEF 440: the three things a RESOLVE may cite (section 8: speculation is
#: not evidence). A turn and a tool row are checked against the store; a URL
#: is taken as written, as it always was.
SOURCE_TURN = "turn"
SOURCE_TOOL = "tool"
SOURCE_URL = "url"
#: BRIEF 449 (2): what the robot SAW -- a `curiosity.opportunity` row, which a
#: look's pass cites as `view:<id>` (`mind.pursuit.source_of`).
SOURCE_VIEW = "view"
_VIEW_SOURCE = re.compile(r"^\s*\[?view[\s:#]*(\d+)\]?", re.IGNORECASE)
_TURN_SOURCE = re.compile(r"^\s*\[?turn[\s:#]*(\d+)\]?", re.IGNORECASE)
_TOOL_SOURCE = re.compile(r"^\s*\[?(?:tool_calls?|tool)[\s:#]*(\d+)\]?", re.IGNORECASE)
_URL_SOURCE = re.compile(r"https?://\S+", re.IGNORECASE)


def resolve_source(store: Any, source: Any) -> dict[str, Any] | None:
    """What a RESOLVE's source cites, or None when it cites nothing checkable.

    `turn <id>`: a `turns` row OF HIS (`deliver.is_his_turn`), and its words
    come back as `text`; `tool <id>`: a `tool_calls` row that exists; else a
    URL anywhere in the source. A bare sentence is None, and so is a turn or
    tool id the store does not hold -- a citation of nothing.
    """
    if not isinstance(source, str):
        return None
    source = source.strip()
    if not source:
        return None
    for kind, pattern, table in ((SOURCE_TURN, _TURN_SOURCE, "turns"),
                                 (SOURCE_TOOL, _TOOL_SOURCE, "tool_calls")):
        found = pattern.match(source)
        if found is None:
            continue
        ident = int(found.group(1))
        try:
            rows = store.query(table, where={"id": ident}, limit=1)
        except Exception:  # noqa: BLE001 - an unreadable citation is no citation
            log.warning("inner_life: the cited %s %s could not be read", table, ident,
                        exc_info=True)
            return None
        if not rows:
            return None
        if kind == SOURCE_TURN:
            if not deliver.is_his_turn(rows[0]):
                return None
            from mind import turn_marks

            if turn_marks.resolves_nothing(store, rows[0]):
                #: BRIEF 879 (b): a turn marked overheard or not his cites nothing.
                return None
            return {"kind": kind, "id": ident, "source": f"turn:{ident}",
                    "text": str(rows[0].get("text") or "")}
        return {"kind": kind, "id": ident, "source": source}
    found = _VIEW_SOURCE.match(source)
    if found is not None:
        return _view_source(store, int(found.group(1)))
    if _URL_SOURCE.search(source):
        return {"kind": SOURCE_URL, "source": source}
    return None


def _view_source(store: Any, ident: int) -> dict[str, Any] | None:
    """BRIEF 449: `view:<id>` names a `curiosity.opportunity` row, or nothing."""
    from mind.pursuit import OPPORTUNITY_EVENT

    try:
        rows = store.query("ledger", where={"id": ident}, limit=1)
    except Exception:  # noqa: BLE001 - an unreadable citation is no citation
        return None
    payload = rows[0].get("json") if rows else None
    if not isinstance(payload, dict) or payload.get("event") != OPPORTUNITY_EVENT:
        return None
    return {"kind": SOURCE_VIEW, "id": ident, "source": f"view:{ident}",
            "key": str(payload.get("key") or "")}


#: BRIEF 449 (3): the reason on the pass's `curiosity.refused` row (443's row).
WHY_NO_SOURCE = "a RESOLVE with no checkable source"


def _resolve_curiosity(store: Any, effect: dict[str, Any], *, now: float,
                       stamp: Mapping[str, Any] | None = None) -> bool:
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
    cited = resolve_source(store, source)
    if cited is None:
        log.info("inner_life: RESOLVE of %s refused: source %r is neither a turn, "
                 "a tool row nor a URL", key, source[:120])
        return False
    if cited["kind"] == SOURCE_TURN:
        #: BRIEF 879 (b): A TURN CLOSES A QUESTION ONLY WITH THE STATEMENT
        #: QUOTING HIS WORDS THAT ANSWER THAT QUESTION, held to the answer
        #: judgement's floor (`curiosity_answers.answers_it`).
        from .curiosity_answers import answers_it

        statement = str(effect.get("statement") or "").strip()
        why = answers_it(row.get("question") or row.get("text"), statement,
                         cited["text"]) if statement else "no statement"
        if why:
            log.info("inner_life: RESOLVE of %s refused: %s", key, why)
            return False
        #: BRIEF 440 (2): HE ANSWERED IT IN WORDS. The agenda's asked route
        #: and this one write the same fields through the one resolver: his
        #: words as the answer, `resolve_via: asked`, the turn as provenance,
        #: not frivolous.
        from mind import curiosity as curiosity_engine

        out = curiosity_engine.resolve(store, key, cited["text"], now=now,
                                       via="asked", source=cited["source"])
        if not out.get("ok"):
            return False
        append_ledger(
            store, LEDGER_SOURCE,
            {"event": "inner_life.resolved", "key": key, "source": cited["source"],
             **dict(stamp or {})},
            writer=WRITER,
        )
        return True
    #: BRIEF 449 (2, 3): THE ONE RESOLVER, WITH ITS ROUTE. What the robot saw
    #: closes it via `look`; a URL or a tool row (a search's result) via
    #: `search`. It wrote its own closure before 449 (no `resolve_via`), and
    #: `resolved_at` is the resolver's `iso(now)` (260's one type).
    from mind import curiosity as curiosity_engine

    if cited["kind"] == SOURCE_VIEW and cited.get("key") not in ("", key):
        log.info("inner_life: RESOLVE of %s refused: %s is a look at %s", key,
                 cited["source"], cited.get("key"))
        return False
    via = "look" if cited["kind"] == SOURCE_VIEW else "search"
    out = curiosity_engine.resolve(store, key, "", now=now, via=via,
                                   source=str(cited["source"])[:500])
    if not out.get("ok"):
        return False
    append_ledger(
        store, LEDGER_SOURCE,
        {"event": "inner_life.resolved", "key": key, "source": str(cited["source"])[:500],
         "via": via, **dict(stamp or {})},
        writer=WRITER,
    )
    return True


def _detail_curiosity(store: Any, effect: dict[str, Any], *, now: float,
                      stamp: Mapping[str, Any] | None = None) -> bool:
    """Add one sourced detail to an open curiosity. TASK 258 step 2.

    `_resolve_curiosity`'s sibling and deliberately its shape -- same key
    resolution, same read-modify-write of the row, same ledger row -- with
    one difference that is the whole point: **it does not touch `status`.**
    The curiosity stays open and keeps accumulating.

    **IT REFUSES A RESOLVED CURIOSITY.** A detail on a closed question is
    either the model having lost track of what it already answered or a
    resolution being quietly undone, and neither is something to write
    silently. It comes back as the same `detail_no_such_curiosity` drop the
    missing-row case does, because to the pass's row they are one finding:
    the model named a curiosity it could not add to.
    """
    from mind import curiosity as curiosity_engine
    from mind import topics

    from ..tools.memory import DETAILS_KEPT

    text = str(effect.get("text") or "").strip()
    source = str(effect.get("source") or "").strip()
    if not text or not source:
        return False
    key, row = _detail_target(store, str(effect.get("key") or "").strip(), now=now)
    if not row:
        log.info("inner_life: DETAIL names %s, which is not an open curiosity", key)
        return False
    if not curiosity_engine.is_open(row):
        log.info("inner_life: DETAIL names %s, which is %s and not open",
                 key, row.get("status"))
        return False
    #: BRIEF 369 (1): A DETAIL IS A PIECE OF WORK ON ITS TOPIC -- counted, and
    #: lifting the topic's salience, unless it re-derives what the topic held.
    #: Judged BEFORE the detail is on the row (it would otherwise be compared
    #: with itself), and the row re-read after, so the work survives the write.
    topics.note_work(store, key, text, kind=topics.KIND_DETAIL, now=now,
                     writer=SOURCE)
    payload = dict(_state(store, key) or row)
    #: NEWEST KEPT, and the slice is on the END so the bound drops the
    #: OLDEST. `DETAILS_KEPT` lives in `tools/memory.py` with the row's other
    #: grammar, because the bound is a fact about the row and not about this
    #: faculty -- a second writer must not be able to choose a different one.
    details = list(payload.get("details") or [])
    details.append({"text": text[:1000], "source": source[:500], "ts": now})
    payload["details"] = details[-DETAILS_KEPT:]
    try:
        store.set("state", key, {"json": payload}, writer=WRITER)
    except Exception:  # noqa: BLE001 - a refused write is not a lost pass
        log.warning("inner_life: curiosity %s could not take a detail", key,
                    exc_info=True)
        return False
    #: BRIEF 566: THE DETAIL IS A FINDING, kept where `recall_memory` searches
    #: it (`curiosity.finding`, the words and the question, at the detail's
    #: own stamp). The row below stays what it was: the pass's accounting.
    from ..context import findings

    findings.record_curiosity_finding(
        store, key, question=str(payload.get("question") or ""), text=text[:1000],
        source=source[:500], at=float(now), writer=WRITER)
    append_ledger(
        store, LEDGER_SOURCE,
        #: THE LENGTH OF THE TEXT, NEVER THE TEXT (CLAUDE.md, task 72). The
        #: detail is the model's words about a question that may be his, and
        #: the row it already lives on is the one place it belongs. The
        #: SOURCE travels whole: it is a URL or a tool name, which is the
        #: thing a reader of this ledger needs and the thing an audit of
        #: "did it really look it up" is about.
        {"event": "inner_life.detailed", "key": key, "source": source[:500],
         "chars": len(text), "kept": len(payload["details"]), **dict(stamp or {})},
        writer=WRITER,
    )
    return True


def _finding_mark(store: Any, effects: Sequence[Mapping[str, Any]]) -> int | None:
    """BRIEF 566: the newest finding row's id before a pass with a DETAIL in
    it applies its lines, or None (no DETAIL, or no index to search)."""
    from ..context import findings

    if not any(str(e.get("kind") or "") == "DETAIL" for e in effects):
        return None
    try:
        return findings.newest_curiosity_finding(store) if findings.available(store) else None
    except Exception:  # noqa: BLE001 - a vector is the backfill's then
        return None


async def _embed_findings(store: Any, gateway: Any, mark: int) -> None:
    """BRIEF 566: the findings this pass's DETAILs wrote, embedded at their
    write (off the turn: this is the inner life's pass). Never raises."""
    from ..context import findings

    try:
        ids = await asyncio.to_thread(findings.curiosity_findings_after, store, mark)
        await findings.embed_rows(store, gateway, ids)
        #: BRIEF 712 (1): and each one's nearness to what its question held.
        from . import yield_near

        await asyncio.to_thread(yield_near.refine_rows, store, ids)
    except Exception:  # noqa: BLE001 - the nightly backfill embeds what this missed
        log.warning("inner_life: the new findings were not embedded", exc_info=True)


_QUOTED_KEY = re.compile(r"curiosity\.[a-z0-9][a-z0-9.\-]*")


def _filed_under(store: Any, effects: Sequence[Mapping[str, Any]], *,
                 now: float) -> dict[int, dict[str, str]]:
    """BRIEF 654 (2): for each sourced DETAIL or RESOLVE (by its index in
    `effects`), the live curiosity its own tag names (`_detail_target`, the
    lookup `apply_effects` files it by) and that row's question; "" for a tag
    naming nothing live. Never raises."""
    out: dict[int, dict[str, str]] = {}
    for i, e in enumerate(effects):
        if e.get("kind") not in ("DETAIL", "RESOLVE") or not e.get("source"):
            continue
        key, row = "", None
        try:
            named = str(e.get("key") or "").strip()
            if named:
                key, row = _detail_target(store, named, now=now)
        except Exception:  # noqa: BLE001 - an unread tag files nowhere
            log.debug("inner_life: the tag %r was not resolved", e.get("key"), exc_info=True)
            key, row = "", None
        from mind.curiosity import is_open

        live = bool(key) and isinstance(row, Mapping) and is_open(row)
        out[i] = {"filed": key if live else "",
                  "filed_question": str((row or {}).get("question") or "") if live else ""}
    return out


def _detail_target(store: Any, named: str, *, now: float
                   ) -> tuple[str, dict[str, Any] | None]:
    """BRIEF 369 (1): the curiosity a DETAIL line names, as the model names it.

    **THE DEFECT, reproduced from the live rows (`detail_no_such_curiosity`,
    15 drops in 13 passes, 2026-10-29..11-05).** The frame shows the model its
    questions as WORDS, never as keys, so it writes `DETAIL <the question as
    it remembers it, or a topic label> | ...` -- "Is the Atlas Sound lead
    worth playing to Ryan?", "Atlas Sound / Octoberland". The lookup slugged
    that text into `curiosity.<slug>` and required a row at EXACTLY that key,
    so every paraphrase missed: 0 of the 16 named keys existed on the live
    store. A second, smaller miss sat behind it: a row in status `pursuing`
    (open, by `curiosity.OPEN_STATUSES`) was refused as "not open".

    The resolution is the exact key first (either grammar: the memory tool's
    hashed slug and the mind's truncated one), then the live topic the words
    match at `BRAIN_TOPIC_SIMILARITY`, and always through a merge pointer.
    """
    from mind.residents import curiosity_key as mind_key

    from mind import topics

    from ..tools.memory import curiosity_key

    #: A key quoted INSIDE the line ("... (curiosity.loom-1a18...)"), which is
    #: how the topic pass names the topic it hands the model, is taken first.
    quoted = _QUOTED_KEY.search(named)
    if quoted and not named.startswith("curiosity."):
        named_key = quoted.group(0).rstrip(".-")
        if _state(store, topics.follow(store, named_key)):
            named = named_key
    keys = [named] if named.startswith("curiosity.") else [
        curiosity_key(named), mind_key(named)]
    for named_as in keys:
        key = topics.follow(store, named_as)
        row = _state(store, key)
        if row:
            return key, row
    found = topics.match(store, [named], now=now)
    if found is None:
        return keys[0], None
    return found[0], _state(store, found[0])


# ------------------------------------------------- the eyes (brief 342, 4.5)

#: **BRIEF 342: THE INNER LIFE HAS EYES** (`personality.md` 4.5, Ryan's
#: decision 131: "approve the camera frame. Non-speech hearing mark as out of
#: scope."). Until this the pass saw the room only as counts and labels; now a
#: pass may carry ONE description of the current frame, gated by events and a
#: cap, and habituated.
#:
#: **THE ROUTE IS FIXED, AND IT IS THE CAMERA TOOL'S OWN.** The frame goes to
#: Tier B as an image part through `tools/camera.py`'s executor -- the same
#: fetch (4 s, fail-soft), the same 640 px downscale, the same describe call,
#: `detail=False` -- and comes back as TEXT. Never Tier A, never video
#: features, never the embeds route, and never a second describe written
#: here: `camera_describe` builds the tool with `camera.build` and calls its
#: executor, so a change to how the robot looks is a change to one function.
#: The tier is PINNED to `"b"` on the copy of the config this builds, because
#: `BRAIN_CAMERA_TIER` is the conversation's knob (task 88 moved it to Tier A
#: for his turns) and Ryan's rule for this faculty is Tier B regardless.
#:
#: **THE DESCRIPTION IS NEVER STORED** (the gist's never-stored rule,
#: `social/l4.py:389`). It reaches the model in the pass's system context and
#: nowhere else -- no `turns` row, no ledger text, no state text. What IS
#: kept is the GIST KEY (`eyes_gist`), a slug of the description's first
#: clause, so the next look can tell "the same room" from "a changed one".
EYES_STATE = "mind.inner_life.eyes"
EYES_TIER = "b"
EYES_HEADER = "What you see now:"
#: The triggers that want to look more (`EYES_EVENT_WANT`; before 484, that
#: looked whatever the gap). `TRIGGER_SCENE` is 342's event;
#: nothing armed it from RYAN-DECISIONS 75 until BRIEF 380 returned it on SEV
#: novelty, and it was named here so the look follows with no second edit --
#: a scene pass looks, under the same cap and habituation. `TRIGGER_ARRIVAL`
#: (brief 352) arms too: somebody came in, so the pass looks whatever the gap,
#: under the same cap and the same habituation.
EYES_EVENT_TRIGGERS = (TRIGGER_SCENE, TRIGGER_ARRIVAL)
#: **BRIEF 484 (7): NO 1800 s GAP AND NO 12 A DAY; EACH LOOK IS PRESSURE ON
#: THE NEXT** (decisions 83 and 187). A look leaves `EYES_W`, halving every
#: `EYES_HL_S` (`BRAIN_MIND_EYES_MIN_GAP_S`, the old gap's knob, is now this
#: half-life), and from the look on at `EYES_NEW_HL_FACTOR` of it when the
#: look saw something NEW (its use was taken up; a habituated or blind look
#: is the ignored one). The looks are kept as `looks: [{at, answered_at?}]` on
#: the eyes row and summed. A pass looks while its want clears the sum:
#: `EYES_EVENT_WANT` for a scene or an arrival, `EYES_WANT` otherwise.
#: WORKING VALUES: a quiet pass after one look waits one half-life (the old
#: gap), a steady day of quiet passes looks about every 48 min, an event
#: about every 22 min; a fresh event clears a single look at any time.
EYES_HL_S = 1800.0
EYES_W = 2.0
EYES_WANT = 1.0
EYES_EVENT_WANT = 3.0
EYES_NEW_HL_FACTOR = 0.5
EYES_LOOKS = "looks"
#: Why a pass did NOT look. Three reasons and none of them is "blind": a pass
#: that did not ask the camera cannot have found it dark.
EYES_SKIP_OFF = "off"            # BRAIN_MIND_EYES=0: nothing is called at all
EYES_SKIP_UNWIRED = "unwired"    # the loop was built with no camera config
EYES_SKIP_PRESSURE = "pressure"  # BRIEF 484: its want did not clear the looks'


def camera_describe(tools_config: Any, gateway: Any, *,
                    transport: Any = None) -> Any:
    """The camera tool's OWN executor, as a no-argument coroutine function.

    One implementation: `camera.build` is the production constructor and its
    executor is the production describe -- fetch, downscale, `describe_messages`,
    `CompletionRequest`, the onset abort and the fail-soft result. The only
    thing changed is `camera_tier`, pinned to Tier B on a copy of the config
    (the conversation's own knob is untouched). `transport` is `camera.build`'s
    own test seam for the frame fetch; production passes nothing.
    """
    import dataclasses
    import types

    from ..tools import camera

    config = dataclasses.replace(tools_config, camera_tier=EYES_TIER)
    (tool,) = camera.build(config, transport=transport)
    ctx = types.SimpleNamespace(gateway=gateway)

    async def describe() -> dict[str, Any]:
        return await tool.executor({"detail": False}, ctx)

    return describe


#: A clause ends at the first comma, semicolon, colon, sentence mark or dash.
#: Deliberately NOT the speaker's `turn.pacing.cut_at_first_clause`, whose
#: eight-word floor exists for TTS pacing and would let "a man sits at a desk,
#: holding a mug" and "..., with the mug set down" key differently.
_CLAUSE_END = re.compile(r"[,;:.!?\u2014\u2013]|\s-{1,2}\s")


def eyes_gist(description: str) -> str:
    """The description's first clause, slugged. The habituation key.

    The brief names `social/l4.py`'s `scene_brief` as the precedent; that
    function builds counts and slugs no text, so the clause rule is
    `_CLAUSE_END` above. The slug is the memory tools' (`tools.memory.slug`),
    imported rather than respelled. A description with no clause mark is its
    own first clause.
    """
    from ..tools.memory import slug

    text = (description or "").strip()
    head = _CLAUSE_END.split(text, maxsplit=1)[0].strip()
    return slug(head or text)


def _local(at: float, tz_name: str) -> Any:
    import datetime as _dt
    from zoneinfo import ZoneInfo

    return _dt.datetime.fromtimestamp(float(at), ZoneInfo(tz_name))


def eyes_looks_today(state: dict[str, Any], *, now: float, tz_name: str) -> int:
    """`looks_today` if `last_look_at` is in NOW's local day, else 0.

    The day is DERIVED from the last look's own stamp in the configured zone
    (Vancouver), so no day field is kept and no midnight job resets anything:
    the first look of a new day simply finds the count belongs to yesterday.
    """
    from mind.common import epoch

    last = epoch(state.get("last_look_at"))
    if last is None:
        return 0
    if _local(last, tz_name).date() != _local(now, tz_name).date():
        return 0
    count = state.get("looks_today")
    return int(count) if isinstance(count, int) and not isinstance(count, bool) else 0


def eyes_pressure(state: Mapping[str, Any], *, now: float,
                  half_life: float = EYES_HL_S) -> float:
    """BRIEF 484 (7): the looks' pressure at `now`. A row from before 484
    (`last_look_at` only) is one look then."""
    from mind.common import epoch, stamps_pressure

    looks = state.get(EYES_LOOKS)
    if not isinstance(looks, list):
        last = epoch(state.get("last_look_at"))
        looks = [] if last is None else [{"at": last}]
    return stamps_pressure(looks, now=now, weight=EYES_W, half_life=half_life,
                           answered_half_life=half_life * EYES_NEW_HL_FACTOR)


def _eyes_entry(*, looked: bool, habituated: bool = False, blind: bool = False,
                gist: str | None = None, skipped: str | None = None,
                pressure: float | None = None) -> dict[str, Any]:
    """The pass row's `eyes`. Four keys always, plus `skipped` when it did not
    look -- so a census separates did-not-look (and why), habituated, blind
    and new without reading anything else."""
    row: dict[str, Any] = {"looked": looked, "habituated": habituated,
                           "blind": blind, "gist": gist}
    if skipped is not None:
        row["skipped"] = skipped
    if pressure is not None:
        #: BRIEF 484 (7): the looks' pressure that held it.
        row["pressure"] = round(float(pressure), 4)
    return row


def eyes_health(mind: Any) -> dict[str, Any]:
    """`/health.mind.inner_life.eyes`: the knob, the three state fields and
    the process counters. Read off the RUNNING child, never a default."""
    cfg = getattr(mind, "config", None)
    state: dict[str, Any] = {}
    try:
        state = read_state(mind.store, EYES_STATE) or {}
    except Exception:  # noqa: BLE001 - health never raises
        state = {}
    faculty = getattr(mind, "inner_life", None)
    counts = dict(getattr(faculty, "eyes_counts", None) or {})
    return {
        "enabled": bool(getattr(cfg, "eyes", True)),
        #: BRIEF 484 (7): the half-life and the pressure now, where the gap
        #: and the cap were.
        "half_life_s": float(getattr(cfg, "eyes_min_gap_s", EYES_HL_S)),
        "pressure": round(eyes_pressure(state, now=time.time(), half_life=float(
            getattr(cfg, "eyes_min_gap_s", EYES_HL_S))), 4),
        "looks_today": state.get("looks_today", 0),
        "last_look_at": state.get("last_look_at"),
        "last_gist": state.get("last_gist"),
        "looks": int(counts.get("looks", 0)),
        "habituated": int(counts.get("habituated", 0)),
        "blind": int(counts.get("blind", 0)),
        "held": int(counts.get("held", 0)),
    }


def scene_health(mind: Any) -> dict[str, Any]:
    """`/health.mind.inner_life.scene` (BRIEF 380): the floor, the gap, the
    cap, today's armings off the cursor, and the running child's counters."""
    faculty = getattr(mind, "inner_life", None)
    counts = dict(getattr(faculty, "scene_counts", None) or {})
    try:
        seen = dict((read_state(mind.store, STATE) or {}).get("seen") or {})
    except Exception:  # noqa: BLE001 - health never raises
        seen = {}
    now = float(mind.now()) if callable(getattr(mind, "now", None)) else time.time()
    #: BRIEF 387: the mind's own zone, the one the fold and the row use.
    tz = mind_tz(mind)
    tally = scene_tally(seen, now=now, tz=tz)
    return {"novelty_floor": SCENE_NOVELTY_FLOOR, "arm_half_life_s": SCENE_ARM_HL_S,
            "fresh_s": SCENE_FRESH_S,
            "pressure": round(scene_pressure(seen, now=now), 4),
            #: BRIEF 387: the day the four counts are of (`scene_day`).
            "day": scene_day(now, tz),
            #: BRIEF 384: four separate counts (484: facts; nothing caps them).
            "armed_today": tally["armed"],
            "spent_today": scene_today(seen, now=now, tz=tz),
            "dropped_today": tally["dropped"],
            "held_today": tally["held"],
            "verdicts": {v: int((counts.get("verdicts") or {}).get(v, 0))
                         for v in SCENE_VERDICTS},
            "reactions": int(counts.get("reactions", 0) or 0),
            "binds": int(counts.get("binds", 0) or 0),
            **_immediate_health(mind.store, now=now)}


def _immediate_health(store: Any, *, now: float) -> dict[str, int]:
    """BRIEF 382: today's immediate reactions (the agenda's record) and what
    the decider made of them (`moment.REACTIONS_STATE`). Never raises."""
    from mind import agenda

    from ..social.moment import REACTIONS_STATE, reaction_tally

    try:
        made, _last = agenda.immediate_today(agenda.load(store, now=now), now=now)
        tally = reaction_tally(read_state(store, REACTIONS_STATE) or {}, now=now)
    except Exception:  # noqa: BLE001 - health never raises
        log.warning("inner_life: the immediate reactions could not be read", exc_info=True)
        made, tally = 0, {}
    return {"immediate": int(made),
            **{k: int(tally.get(k, 0) or 0)
               for k in ("spoken", "dropped_shelf", "dropped_speech")}}


def arrival_health(mind: Any) -> dict[str, Any]:
    """BRIEF 413: `/health.mind.inner_life`'s repeat counters, off the RUNNING
    child: arrivals suppressed (2) and unborne (1), topics held back (3), the
    two windows, and the last arrival verdict off the cursor."""
    faculty = getattr(mind, "inner_life", None)
    counts = dict(getattr(faculty, "arrival_counts", None) or {})
    try:
        seen = dict((read_state(mind.store, STATE) or {}).get("seen") or {})
    except Exception:  # noqa: BLE001 - health never raises
        seen = {}
    last = seen.get(ARRIVAL_VERDICT_KEY)
    return {"arrivals_suppressed": int(counts.get(ARRIVAL_SUPPRESSED, 0) or 0),
            "arrivals_unborne": int(counts.get(ARRIVAL_UNBORNE, 0) or 0),
            "offers_held": int(getattr(faculty, "offers_held", 0) or 0),
            "arrival_half_life_s": ARRIVAL_HL_S, "offer_half_life_s": OFFER_HL_S,
            "last_arrival": ({k: last.get(k) for k in
                              ("verdict", "key", "ts", "in_frame", "identified")}
                             if isinstance(last, dict) else None)}


#: BRIEF 465 (4): the cursor's day count of passes that spoke instead.
SPOKE_INSTEAD_KEY = "spoke_instead"


def spoke_instead_today(seen: dict[str, Any], *, now: float,
                        tz: str | None = None) -> int:
    """BRIEF 465 (4): today's count off the cursor, 0 on another day. PURE."""
    got = seen.get(SPOKE_INSTEAD_KEY)
    if not isinstance(got, dict) or got.get("day") != scene_day(now, tz):
        return 0
    return int(got.get("n") or 0)


def spoke_instead_bumped(seen: dict[str, Any], *, now: float,
                         tz: str | None = None) -> dict[str, Any]:
    """BRIEF 465 (4): the cursor with today's count one higher. PURE."""
    return {**seen, SPOKE_INSTEAD_KEY: {
        "day": scene_day(now, tz),
        "n": spoke_instead_today(seen, now=now, tz=tz) + 1}}


def spoke_instead_health(mind: Any) -> dict[str, int]:
    """BRIEF 465 (4): `/health.mind.inner_life.spoke_instead`, the robot-day's
    passes that wrote no grammar line. Never raises."""
    try:
        seen = dict((read_state(mind.store, STATE) or {}).get("seen") or {})
        n = spoke_instead_today(seen, now=mind.now(), tz=mind_tz(mind))
    except Exception:  # noqa: BLE001 - health never raises
        n = 0
    return {SPOKE_INSTEAD_KEY: n}


def rows_sourced_health(mind: Any) -> dict[str, int]:
    """BRIEF 429: `/health.mind.inner_life.rows_sourced` -- the pass's
    `role='user'` rows written with `source='inner_life'` since boot, off the
    running engine's counter (`RunEngine.rows_sourced`). 0 with no engine."""
    try:
        counts = dict(getattr(getattr(mind, "engine", None), "rows_sourced", None) or {})
    except Exception:  # noqa: BLE001 - health never raises
        counts = {}
    return {"rows_sourced": int(counts.get(INNER_LIFE_ROW_SOURCE, 0) or 0)}


def trigger_health(mind: Any) -> dict[str, int]:
    """`/health.mind.inner_life.triggers`: passes taken by trigger, this
    process. Every fireable trigger is a key (brief 352 added `arrival`)."""
    faculty = getattr(mind, "inner_life", None)
    counts = dict(getattr(faculty, "trigger_counts", None) or {})
    return {kind: int(counts.get(kind, 0)) for kind in TRIGGERS}


# ----------------------------------------------------------------- the pass

#: BRIEF 490 (3): `InnerLife._scene_due`'s "not read yet", apart from None.
_UNREAD: Any = object()


def _scene_candidate(mind: Any, readings: Readings, cursor: dict[str, Any], *,
                     now: float) -> Trigger | None:
    """BRIEF 490 (3), `InnerLife._scene_due`'s first half: the scene trigger
    `choose_trigger` names, with an engine to take it."""
    if getattr(mind, "engine", None) is None:
        return None
    trigger = choose_trigger(readings, cursor, now=now)
    if trigger is None or trigger.kind != TRIGGER_SCENE:
        return None
    return trigger


def _scene_door(mind: Any, trigger: Trigger, since: float | None) -> Trigger | None:
    """Its second half: the trigger, unless his turn (`since` seconds ago) or
    sleep holds it."""
    if since is not None and since < SCENE_HIS_TURN_HOLD_S:
        return None
    door = getattr(mind, "asleep", None)
    try:
        if door is not None and bool(door()):
            return None
    except Exception:  # noqa: BLE001 - a bad read is not a dead tick
        log.warning("inner_life: the asleep read raised", exc_info=True)
    return trigger


class InnerLife:
    """The faculty, over one `MindLoop`'s store, engine and valve."""

    def __init__(self, mind: Any) -> None:
        self.mind = mind
        self.store = mind.store
        self.now = mind.now
        #: BRIEF 342: process counters for `/health.mind.inner_life.eyes`.
        #: `looks` is every describe call made (blind ones included);
        #: `habituated` and `blind` are subsets of it, so a NEW look is
        #: `looks - habituated - blind`. `held` (BRIEF 484; was `refused`, the
        #: cap) is an event pass the looks' pressure held, which made no call
        #: and is therefore NOT in `looks` and NOT blind.
        self.eyes_counts: dict[str, int] = {
            "looks": 0, "habituated": 0, "blind": 0, "held": 0}
        #: BRIEF 352: passes taken, by trigger, for
        #: `/health.mind.inner_life.triggers`. Keyed by `TRIGGERS` so every
        #: fireable trigger reads 0 rather than absent.
        self.trigger_counts: dict[str, int] = {kind: 0 for kind in TRIGGERS}
        #: BRIEF 380: the scene trigger's process counters -- each new emitted
        #: event's verdict, the reactions written and the binds made.
        self.scene_counts: dict[str, Any] = {
            "verdicts": {v: 0 for v in SCENE_VERDICTS}, "reactions": 0, "binds": 0}
        #: BRIEF 413: arrivals judged and NOT armed, this process --
        #: `suppressed` (2, a key that produced a turn inside the hour) and
        #: `unborne` (1, a stranger's key the frame does not bear) -- for
        #: `/health.mind.inner_life`.
        self.arrival_counts: dict[str, int] = {ARRIVAL_SUPPRESSED: 0, ARRIVAL_UNBORNE: 0}
        #: BRIEF 413 (3): topics passed over because they were offered inside
        #: the hour, this process.
        self.offers_held = 0

    async def run(self) -> dict[str, Any]:
        """One tick: ARM, and -- BRIEF 384 -- take a live scene arming. **TASK 202 step 2.**

        BRIEF 384 amends the paragraphs below for ONE trigger: a scene arming
        is about something that is happening now, the gate's mull never
        afforded one (see the comment at the take), so this tick spends it.
        Every other trigger is still the gate's alone.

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
        #: BRIEF 490 (1): the readings' scans (`_newest_arrival`,
        #: `since_his_turn_s`, `_newest_object_id`) and the cursor, off the loop.
        readings = await asyncio.to_thread(
            take_readings, store, now, expectation=self._expectation())
        cursor = await asyncio.to_thread(read_state, store, STATE) or {}
        before = cursor
        tz = mind_tz(self.mind)
        cursor, changed = arm(readings, cursor, now=now, tz=tz)
        if changed:
            write_state(store, STATE, cursor, writer=WRITER)
        #: AFTER the cursor is persisted: the row is a record of an arming that
        #: happened, and an arming that failed to persist did not happen.
        noted = _note_arming(store, readings, before, cursor, now=now, tz=tz)
        await self._scene_tick(readings, before, cursor, now=now)
        await self._notice_tick(readings, before, cursor, now=now)
        #: BRIEF 707 (2): every new want with no record is tasted by meaning
        #: the minute it is made (never at the gate).
        from . import want_taste

        await want_taste.taste_new(store, getattr(self.mind, "gateway", None), now=now)
        #: BRIEF 716 (a): each spoken line's subject by meaning, against every
        #: open item's own line, the same minute (never at the gate).
        from . import said_meaning

        await said_meaning.tick(store, getattr(self.mind, "gateway", None), now=now)
        #: BRIEF 711 (b): the one Tier B question (does it join what it holds),
        #: once per curiosity, when it first stands on the agenda; one a tick.
        from . import ask_worth

        await ask_worth.score_new(store, getattr(self.mind, "gateway", None), now=now)
        self._arrival_tick(before, cursor)
        out: dict[str, Any] = {"changed": changed, "armed_row": noted}
        #: **BRIEF 384 (1): AN ARMING IS SPENT, BY THIS TICK.** The read of
        #: 2026-11-07 03:45-04:06Z: eight armings, and the only spender was
        #: the social gate's mull, which is asked only at an OPENING (five in
        #: the span, four with a live arming) and priced one armed event at
        #: `drives.VALUE_PER_EVENT` 8.0 against the mull's 11.0 with the need
        #: at zero (he had just arrived; the arrival pass discharged it) -- so
        #: none was ever afforded and each was let go at 180 s. A scene event
        #: is "just happened"; it is thought about now or not at all, so the
        #: tick takes it: behind a conversation that ended and an arrival
        #: (`choose_trigger`'s order, which leaves those to the gate), behind
        #: his turn (`SCENE_HIS_TURN_HOLD_S`) and sleep, ahead of expectation,
        #: the briefing and the quiet pass.
        #: BRIEF 490 (3): `_scene_due`'s one read (`since_his_turn_s`, a
        #: `turns` scan) off the loop, and only when a scene trigger is due.
        since = (await asyncio.to_thread(since_his_turn_s, self.store, now=now)
                 if _scene_candidate(self.mind, readings, cursor, now=now) is not None
                 else None)
        trigger = self._scene_due(readings, cursor, now=now, since=since)
        if trigger is not None and engine_spell(self.mind) is not None:
            #: BRIEF 859c (a): the arming stays armed; nothing starts against a
            #: dead engine.
            out["held"] = ENGINE_DOWN
            trigger = None
        if trigger is not None:
            cursor = _disarm(store, cursor, trigger)
            #: THE PLAIN BUDGET: the job's wall cap is `PASS_TIMEOUT_S + 30`,
            #: and a research pass's 300 s would be cancelled mid-pass.
            out["scene_pass"] = await self._pass(trigger, now=now, research=False,
                                                 readings=readings)
        out["armed"] = sorted(k for k, v in (cursor.get("armed") or {}).items() if v)
        return out

    def _scene_due(self, readings: Readings, cursor: dict[str, Any], *,
                   now: float, since: Any = _UNREAD) -> Trigger | None:
        """BRIEF 384 (1): the scene trigger, when this tick is to take it.

        BRIEF 490 (3): `since` is `since_his_turn_s`, which `run` reads on a
        worker thread when `_scene_candidate` names a trigger (it is pure, so
        asking it twice answers once); without it, read here."""
        trigger = _scene_candidate(self.mind, readings, cursor, now=now)
        if trigger is None:
            return None
        if since is _UNREAD:
            since = since_his_turn_s(self.store, now=now)
        return _scene_door(self.mind, trigger, since)

    def _arrival_tick(self, before: dict[str, Any], after: dict[str, Any]) -> None:
        """BRIEF 413: an arrival stamp was judged THIS fold -- count a verdict
        that armed nothing and log it. `arrival.unborne` is logged once per key
        an hour (the cursor's own record says whether this is the first).
        Never raises."""
        was = (before.get("seen") or {}).get("arrival_ts")
        seen = after.get("seen") or {}
        entry = seen.get(ARRIVAL_VERDICT_KEY)
        if not isinstance(entry, dict) or seen.get("arrival_ts") == was \
                or entry.get("ts") != seen.get("arrival_ts"):
            return
        verdict = entry.get("verdict")
        if verdict == ARRIVAL_UNBORNE:
            self.arrival_counts[ARRIVAL_UNBORNE] += 1
            if entry.get("first"):
                log.info("inner_life: arrival.unborne %s (%s); arms nothing",
                         entry.get("key"), entry.get("census") or "no census")
        elif verdict == ARRIVAL_SUPPRESSED:
            self.arrival_counts[ARRIVAL_SUPPRESSED] += 1
            log.info("inner_life: arrival.suppressed %s (pressure %.2f over want "
                     "%.2f); arms nothing", entry.get("key"),
                     float(entry.get("pressure") or 0.0), float(entry.get("want") or 0.0))

    async def _scene_tick(self, readings: Readings, before: dict[str, Any],
                          after: dict[str, Any], *, now: float) -> None:
        """BRIEF 380: a NEW emitted event was judged this fold -- count its
        verdict and bind it (4). Never raises; nothing here costs the tick.

        BRIEF 618: the bind is awaited on a worker thread. It reads every live
        curiosity (`topics.live` -> `read_curiosities`, 1,672 rows and 1.6 MB
        of JSON live on 2026-11-24) and held the loop for it up to 257 ms; the
        counters move here, on the loop, after it."""
        was = (before.get("seen") or {}).get(SCENE_SEEN_KEY)
        seen = after.get("seen") or {}
        if readings.scene_event is None or seen.get(SCENE_SEEN_KEY) == was:
            return
        verdict = str(seen.get(SCENE_VERDICT_KEY) or "")
        verdicts = self.scene_counts["verdicts"]
        verdicts[verdict] = verdicts.get(verdict, 0) + 1
        try:
            bound = await asyncio.to_thread(bind_event, self.store, readings.scene_event,
                                            now=now)
            self.scene_counts["binds"] += len(bound)
        except Exception:  # noqa: BLE001 - a bind never costs the tick
            log.warning("inner_life: the scene event could not be bound", exc_info=True)

    async def _notice_tick(self, readings: Readings, before: dict[str, Any],
                           after: dict[str, Any], *, now: float) -> dict[str, Any] | None:
        """BRIEF 592: the NEW emitted event `_scene_tick` judged is also a
        notice. Its novelty, by meaning, against what the robot has seen and
        said is a want to speak on the agenda (`notice`); the gate alone
        decides whether it is said. Embedded through the gateway and every
        store read and write off the loop (`notice.judge`). Never raises."""
        was = (before.get("seen") or {}).get(SCENE_SEEN_KEY)
        if readings.scene_event is None or \
                (after.get("seen") or {}).get(SCENE_SEEN_KEY) == was:
            return None
        from . import notice

        return await notice.judge(
            self.store, getattr(self.mind, "gateway", None),
            readings.scene_event.arming(at=now), now=now,
            session_id=str(getattr(getattr(self.mind, "config", None),
                                   "session_id", "reachy") or "reachy"))

    async def _pass(self, trigger: Trigger, *, now: float,
                    research: bool = False,
                    readings: Readings | None = None,
                    offer: dict[str, Any] | None = None,
                    goal: str = "") -> dict[str, Any]:
        import asyncio

        max_calls, timeout_s = self._budget(research)
        self.trigger_counts[trigger.kind] = self.trigger_counts.get(trigger.kind, 0) + 1
        #: BRIEF 342: THE LOOK, taken BEFORE the turn is built because its
        #: text goes into the turn's frame. `_glance` never raises; a pass
        #: outside the gate gets `None` and its frame says nothing of the
        #: camera.
        eyes_block, eyes = await self._glance(trigger, now=now)
        #: TASK 311: the tick's own readings travel to the frame. Taken once
        #: per tick and threaded, never re-read here: a second read would be
        #: a frame describing a deviation that arrived after the trigger fired
        #: -- the two-spellings fault on the one surface the model acts on.
        #: BRIEF 906 (a): the frame's blocks read the store (the raised block
        #: loads the agenda, `agenda.raised_block`): built on a worker thread.
        turn = await asyncio.to_thread(functools.partial(
            self.turn, trigger, research=research, max_tool_calls=max_calls,
            readings=readings, eyes=eyes_block))
        started = time.monotonic()
        from ..gateway import deferrable

        #: BRIEF 600 (decision 216): THE PASS'S OWN TIER A DRIVE is deferrable
        #: work, in a scope of its own (`nested`, so a mull that submitted it
        #: is not run again for it). The drive's task is spawned inside the
        #: scope and carries it, so its requests (priority 1, `wire_priority`)
        #: are tracked on it and a reply that becomes certain aborts the one
        #: in flight (`abort_deferrable`) or the next before it is sent
        #: (`ModelGateway._register_ambient`). An aborted pass is not a pass:
        #: nothing it said is applied, nothing is discharged, no row; it waits
        #: out the reply on the one hold and is submitted again. Measured on
        #: gx10-1 since 11-09: 34 passes in flight at a reply's start, 29 at
        #: his voice turns (aborted in 27-48 ms by the voice admission) and 5
        #: at a greeting or a bid, which ran on 5.4 s to 106.8 s.
        first = True
        while True:
            with deferrable.deferrable("inner_life pass", nested=True) as scope:
                run_id, admission = await self.mind.engine.submit(turn)
                if first and trigger.kind == TRIGGER_SCENE:
                    #: BRIEF 384 (2): the day's count moves HERE, when the pass
                    #: is admitted; a refused call took the arming and ran
                    #: nothing, so it is a drop. Both spenders (the tick and the
                    #: mull) pass this line. BRIEF 600: once, for the first
                    #: admission; a pass run again after a reply is the same one.
                    _scene_account(self.store, spent=run_id is not None, now=now,
                                   tz=mind_tz(self.mind))
                if first and run_id is not None:
                    #: BRIEF 413 (2) and (3): an ADMITTED pass is a turn
                    #: produced -- the arrival's key and the topic offered are
                    #: recorded here and nowhere earlier, so a refused call
                    #: spends neither.
                    self._note_admitted(trigger, offer, now=now)
                outcome = (None if run_id is None else await deliver.await_terminal(
                    self.store, run_id, timeout_s=timeout_s))
            if not scope.lost:
                break
            first = False
            #: A new run for the pass submitted again: the held one's id stays
            #: its own ABORTED terminal (`RunEngine.submit` keeps a turn's id).
            turn.run_id = None
            log.info("inner_life: a %s pass lost its Tier A drive (%s) to a reply coming; "
                     "nothing is applied and it runs again after the reply",
                     trigger.kind, ", ".join(scope.lost))
            #: BRIEF 763 (1): off the loop -- his turn is starting.
            await asyncio.to_thread(held_row, self.store, outcome=HELD_CANCELLED,
                                    what="pass", at=self.now(), lost=scope.lost,
                                    trigger=trigger.kind)
            await self._wait_to_start()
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
            self._row(trigger, now=now, admission=str(value), discharged=False,
                      eyes=eyes)
            return {"trigger": trigger.kind, "admission": str(value),
                    "discharged": False}
        #: BRIEF 654 (1): THE LINE THE OUTPUT ENDED INSIDE MINTS NOTHING. An
        #: output its token bound stopped loses its last line before anything
        #: is parsed, so a half WONDER, NOTE or DETAIL (or a half THOUGHT) is
        #: never applied; counted on the row. BRIEF 657: the stop is the run
        #: row's own reason now: a pass at its bound was given a closing step
        #: (`RunEngine._close_pass`, which takes the first cut line off the
        #: record), and only a closing step cut in turn (`TOKEN_BOUND_CUT`)
        #: ends inside a line. The token count is no longer the test: a pass
        #: has its own bound and a closed one ends inside it.
        text = str(outcome.text or "")
        #: BRIEF 920 (c): a pass its deadline cut writes the lines it has.
        cut_at_budget = str(outcome.state) not in deliver.TERMINALS
        if cut_at_budget:
            text = cut_written(self.mind.engine, run_id, text)
        #: BRIEF 859c (c): A PASS WHOSE REPLY CAME BACK EMPTY OR ERRORED DID NOT
        #: RUN. The engine wrote no turn pair for it (`RunEngine._finalize`);
        #: here it discharges nothing and is no pass on what it worked. 12-06
        #: 22:54:52Z-22:56:27Z: 32 such passes, each counted a pass on t55029.
        not_run = (NOT_RUN_ERROR if str(outcome.state) == "ERROR"
                   else NOT_RUN_EMPTY if not text.strip() else "")
        cut = ""
        if getattr(outcome, "reason", "") == TOKEN_BOUND_CUT:
            cut = deliver.cut_line(text)
            text = deliver.without_cut_line(text)
            log.info("inner_life: a %s pass ended on its token bound inside %r; that "
                     "line mints nothing", trigger.kind, cut[:80])
        _reasoning, effects, _proposal, _tag = deliver.parse_output(
            text, effect_re=deliver.INNER_LIFE_RE
        )
        #: **BRIEF 465 (3): A SLIP IS NOT A LESSON.** A pass that wrote no
        #: grammar line answered instead of thinking. Its rows stay in the
        #: store; it applies nothing, it is marked on its row and counted for
        #: the day, and the history renderer leaves it out of every later
        #: pass's prompt by the same rule (`history.spoke_instead`). No retry.
        slipped = spoke_instead(outcome.text)
        if slipped:
            effects = []
            self._count_spoke_instead(now)
        elif cut_at_budget:
            #: BRIEF 920 (c): only its sourced lines; the rest was unfinished.
            effects = kept_when_cut(effects)
        #: BRIEF 482 (2): A MULL DOES NOT WRITE A THOUGHT TWICE. A line that
        #: says again what a recent mull left is not applied, nor its THOUGHT
        #: noted; counted on the row's drops by name.
        gist = "" if slipped else deliver.parse_thought(text)
        if gist:
            #: BRIEF 957: the gist is kept only on what its field holds.
            gist = await asyncio.to_thread(kept_gist, self.store, gist, now=now)
        repeated = 0
        if getattr(self, "_mulling", False):
            effects, gist, repeated = without_repeats(
                list(effects), gist, getattr(self, "_mull_recent", ()))
        #: TASK 186: lines that NAMED a kind and did not parse. They never
        #: reach `apply_effects`, so without this the row cannot tell "the
        #: model wrote no IDEA" from "it wrote one the parser refused".
        malformed = deliver.malformed_effects(
            text, effect_re=deliver.INNER_LIFE_RE
        )
        #: BRIEF 566: the mark before the lines are applied, so the findings
        #: a DETAIL writes are embedded after (`_embed_findings`).
        mark = await asyncio.to_thread(_finding_mark, self.store, effects)
        #: BRIEF 697c (1): the WONDER lines to him and every open item's line,
        #: embedded now, at minting, so a repeat reinforces.
        from . import line_repeat

        lines = await line_repeat.line_vectors(
            self.store, getattr(self.mind, "gateway", None),
            [e.get("to_him") for e in effects if e.get("kind") == "WONDER"],
            now=now, origin="inner_life")
        #: BRIEF 730 (1): the talk's end, read off the loop (a state read).
        talk_end = (await asyncio.to_thread(self._ended_at, now)
                    if trigger.kind == TRIGGER_ENDED else None)
        counts = await asyncio.to_thread(
            apply_effects, self.store, effects, now=now, lines=lines,
            event=(dict(trigger.cursor) if trigger.kind == TRIGGER_SCENE else None),
            run_id=str(run_id),
            #: BRIEF 730 (1): the pass's trigger and, after a talk, its end.
            trigger=trigger.kind,
            talk_end=talk_end,
            session_id=str(getattr(getattr(self.mind, "config", None), "session_id",
                                   "reachy") or "reachy"),
        )
        if mark is not None and counts.get("DETAIL"):
            await _embed_findings(self.store, getattr(self.mind, "gateway", None), mark)
        self.scene_counts["reactions"] += int(counts.get("REACT", 0) or 0)
        if repeated:
            counts["dropped"] = int(counts.get("dropped") or 0) + repeated
            counts[DROP_REPEAT] = repeated
        if cut and (deliver.INNER_LIFE_RE.match(cut) or deliver.THOUGHT_RE.match(cut)):
            counts["dropped"] = int(counts.get("dropped") or 0) + 1
            drops = dict(counts.get("drops") or {})  # type: ignore[arg-type]
            drops[deliver.CUT_DROP] = drops.get(deliver.CUT_DROP, 0) + 1
            counts["drops"] = drops  # type: ignore[assignment]
        #: BRIEF 654 (2): where each sourced line's OWN TAG files it -- the
        #: live curiosity it names, or "" when it names nothing live -- so a
        #: goal's reading files on the goal only the lines tagged to it
        #: (`goals.findings_of`).
        filed = await asyncio.to_thread(_filed_under, self.store, effects, now=now)
        #: **BRIEF 330: THE CLOSING LINE.** Taken from the SAME output the
        #: effects came from and never from them: `parse_thought` reads the
        #: model's own last sentence, so a pass that wrote no line has no gist
        #: and nothing stands in for one. (BRIEF 482: parsed above, beside the
        #: effects, so a repeat is dropped from both.)
        #: The state row BEFORE the ledger row, which is `run()`'s order and
        #: its reason: the row is a record of a thought that was kept, and a
        #: thought that failed to persist was not kept.
        if gist:
            note_thought(self.store, gist, trigger=trigger.kind, now=now)
        ms = int((time.monotonic() - started) * 1000)
        #: **THE DISCHARGE** (202 step 3). On the loop thread and not inside the
        #: `to_thread` above, because this is a read-modify-write of the mood's
        #: own state row and the mood tick runs on the same loop; a write from a
        #: worker thread would race the one writer that owns those fifteen
        #: fields.
        #: BRIEF 919 (2): the pass eases the needs by its share for what it
        #: yielded -- a sourced finding filed, a line or an effect written, or
        #: nothing -- never a full reset (`mood.RELIEF_SHARES`).
        discharged = (str(outcome.state) in DISCHARGING_STATES and not not_run
                      and self._discharge(now, mull_yield(filed, counts, gist)))
        #: **THE BUDGET IS ON THE ROW** (258 step 4 reads it). Without it the
        #: week's read cannot tell a pass that had ten calls from one that had
        #: four, so "tool calls per pass went up" would be unattributable to
        #: the thing that changed. The CEILING, not the usage: what the pass
        #: was allowed is the fact this file decided.
        self._row(trigger, now=now, run_id=run_id, state=outcome.state,
                  counts=counts, ms=ms, malformed=malformed,
                  discharged=discharged, research=research,
                  max_tool_calls=max_calls, timeout_s=timeout_s,
                  #: BRIEF 465 (3): True on a pass that spoke instead.
                  spoke_instead=slipped,
                  #: PASSED ALWAYS, KEPT ONLY WHEN THERE IS ONE. `_row` drops
                  #: an empty gist, so the ROW is absent the key rather than
                  #: carrying `""` -- "it wrote no line" and "it wrote an
                  #: empty one" are different findings about the model. The
                  #: keyword is here unconditionally because
                  #: `tests/contract/test_console_mind_views.py` censuses this
                  #: call's KEYWORD SET by AST to know every row shape that
                  #: can reach his chat, and a `**{...}` spread is a shape
                  #: that census cannot read (it found this change's first
                  #: version by failing on exactly that).
                  gist=gist,
                  #: BRIEF 342: what the eyes did on this pass, never the
                  #: description itself.
                  eyes=eyes)
        return {"trigger": trigger.kind, "run_id": run_id, "state": outcome.state,
                #: BRIEF 859b: the return only; the row carries it already.
                "spoke_instead": slipped,
                #: BRIEF 920 (a): the goal this pass was run for ("" for none),
                #: so its sourced lines are that goal's (`goals.findings_of`);
                #: (c) and whether its deadline cut it. The return only.
                "goal": str(goal or ""), "cut": cut_at_budget,
                #: BRIEF 920 (b): its web reads made (`goals.searched_nothing`).
                "web_reads": await asyncio.to_thread(web_reads_of, self.store, run_id),
                #: BRIEF 859c: the return only. `not_run` (`empty`, `error`)
                #: is a pass that did not run; `opening` is a slip's own first
                #: line, shown to the next pass on the same ask.
                "not_run": not_run,
                "opening": slip_opening(text) if slipped else "",
                "effects": counts, "ms": ms, "discharged": discharged,
                "research": research, "max_tool_calls": max_calls,
                "gist": gist, "eyes": eyes,
                #: BRIEF 697 A (5): its short name for what it found (a
                #: goal step's `FOUND` line), validated where it is kept.
                "found_name": "" if slipped else deliver.parse_found_name(text),
                #: BRIEF 372: what this pass READ -- its sourced DETAIL and
                #: RESOLVE lines as parsed, whether or not a curiosity took
                #: them -- for a goal's reading step (`goals.record_reading`).
                #: The return only; the row's keyword set is unchanged.
                "found": [{"kind": e.get("kind"), "key": e.get("key"),
                           "text": e.get("text") or "", "source": e.get("source"),
                           **filed.get(i, {"filed": "", "filed_question": ""})}
                          for i, e in enumerate(effects)
                          if e.get("kind") in ("DETAIL", "RESOLVE")
                          and e.get("source")],
                #: BRIEF 482 (3): the words of its WONDERs and kept notes, so
                #: the mull row says what it left. The return only.
                "wondered": [str(e.get("text") or "") for e in effects
                             if e.get("kind") == "WONDER"],
                "noted": [str(e.get("text") or e.get("subject") or "") for e in effects
                          if e.get("kind") in ("NOTE", "REFLECT", "REMEMBER", "IDEA")],
                #: BRIEF 608: the pages (and searches) this pass could not read,
                #: so a reading step that found nothing can tell a lost source
                #: from an attempt made (`goals.lost_sources`). The return only.
                "unread": await asyncio.to_thread(unread_of, self.store, run_id),
                #: BRIEF 621: the searches this pass made that came back empty
                #: or lost their source, so its goal does not make them again
                #: (`goals.SEARCHED_EMPTY_FIELD`). The return only.
                "searched_empty": await asyncio.to_thread(searched_empty_of,
                                                          self.store, run_id)}

    def _count_spoke_instead(self, now: float) -> None:
        """BRIEF 465 (4): the robot-day's count of passes that spoke instead,
        on the cursor (`seen.spoke_instead`), so a restart keeps the day.
        Read-modify-write on the loop thread. Never raises."""
        try:
            cursor = read_state(self.store, STATE) or {}
            seen = dict(cursor.get("seen") or {})
            seen = spoke_instead_bumped(seen, now=now, tz=mind_tz(self.mind))
            write_state(self.store, STATE, {**cursor, "seen": seen}, writer=WRITER)
        except Exception:  # noqa: BLE001 - accounting never costs the pass
            log.warning("inner_life: the spoke_instead count was not written",
                        exc_info=True)

    def _note_admitted(self, trigger: Trigger, offer: dict[str, Any] | None, *,
                       now: float) -> None:
        """BRIEF 413: record an admitted pass's arrival key and offered topic.
        Never raises: accounting never costs a pass."""
        try:
            if trigger.kind == TRIGGER_ARRIVAL:
                key, _identity = arrival_identity(str(trigger.cursor.get("kind") or ""))
                if key:
                    cursor = read_state(self.store, STATE) or {}
                    write_state(self.store, STATE, arrival_turned(cursor, key, now=now),
                                writer=WRITER)
            if offer and offer.get("key"):
                row = read_state(self.store, OFFERS_STATE) or {}
                write_state(self.store, OFFERS_STATE,
                            {"offers": offer_noted(row.get("offers"), offer, now=now)},
                            writer=WRITER)
        except Exception:  # noqa: BLE001 - accounting never costs a pass
            log.warning("inner_life: the admitted pass was not recorded", exc_info=True)

    def _offers(self) -> dict[str, Any]:
        """BRIEF 413 (3): the topics offered inside the window. Never raises."""
        try:
            got = (read_state(self.store, OFFERS_STATE) or {}).get("offers")
        except Exception:  # noqa: BLE001 - an unreadable record holds nothing back
            log.warning("inner_life: the offers could not be read", exc_info=True)
            return {}
        return got if isinstance(got, dict) else {}

    def _describe(self) -> Any:
        """The camera tool's describe, or None when this loop has no camera.

        `camera_config` is the brain's own `ToolsConfig` (`app._build_mind`
        passes it); `camera_transport` is `camera.build`'s test seam and is
        None in production.
        """
        cfg = getattr(self.mind, "camera_config", None)
        if cfg is None:
            return None
        return camera_describe(cfg, getattr(self.mind, "gateway", None),
                               transport=getattr(self.mind, "camera_transport", None))

    async def _glance(self, trigger: Trigger, *,
                      now: float) -> tuple[str | None, dict[str, Any]]:
        """BRIEF 342: `(block, row)` -- the frame's eyes block or None, and the
        pass row's `eyes`. Never raises.

        FOUR OUTCOMES THAT MUST NOT COLLAPSE: did not look (`skipped`: off,
        unwired, gate, cap), looked and BLIND, looked and HABITUATED, looked
        and saw something NEW. Only a look that was taken moves the state; a
        refused look moves the `refused` counter and nothing else.
        """
        cfg = getattr(self.mind, "config", None)
        if not bool(getattr(cfg, "eyes", True)):
            return None, _eyes_entry(looked=False, skipped=EYES_SKIP_OFF)
        describe = self._describe()
        if describe is None:
            return None, _eyes_entry(looked=False, skipped=EYES_SKIP_UNWIRED)
        from mind.common import epoch, stamps_add

        tz_name = str(getattr(cfg, "tz", "") or DEFAULT_TZ)
        half = float(getattr(cfg, "eyes_min_gap_s", EYES_HL_S))
        try:
            state = read_state(self.store, EYES_STATE) or {}
        except Exception:  # noqa: BLE001 - an unreadable row is no row
            log.warning("inner_life: the eyes state could not be read", exc_info=True)
            state = {}
        last_at = epoch(state.get("last_look_at"))
        #: BRIEF 484 (7): the want against the looks' pressure, never a gap or a cap.
        event = trigger.kind in EYES_EVENT_TRIGGERS
        held = eyes_pressure(state, now=now, half_life=half)
        if (EYES_EVENT_WANT if event else EYES_WANT) <= held:
            if event:
                self.eyes_counts["held"] += 1
                log.info("inner_life: look held by the looks' pressure %.2f", held)
            return None, _eyes_entry(looked=False, skipped=EYES_SKIP_PRESSURE,
                                     pressure=held)
        today = eyes_looks_today(state, now=now, tz_name=tz_name)
        try:
            #: BRIEF 599 (decision 216): the scene pass's look is deferrable
            #: work. Inside the mull its loss is the mull's (598); the tick's
            #: own pass is its own owner: it does not start while a reply is
            #: coming, and aborted in flight it looks again after the reply,
            #: the state moved once, by the look that answered.
            from ..gateway import deferrable
            from ..scheduler.hold import ask_deferrable

            if deferrable.current() is not None:
                result = await describe()
            else:
                result = await ask_deferrable(getattr(self.mind, "_hold", None),
                                              "mind.eyes", describe)
        except Exception as exc:  # noqa: BLE001 - fail-soft, as the tool's own
            log.warning("inner_life: the look raised", exc_info=True)
            result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        self.eyes_counts["looks"] += 1
        last_gist = state.get("last_gist")
        looks = state.get(EYES_LOOKS)
        if not isinstance(looks, list):
            looks = [] if last_at is None else [{"at": last_at}]
        new_state = {"looks_today": today + 1, "last_look_at": iso(now),
                     "last_gist": last_gist,
                     EYES_LOOKS: stamps_add(looks, now, now=now, weight=EYES_W,
                                            half_life=half)}
        description = str((result or {}).get("description") or "").strip()
        if not (isinstance(result, dict) and result.get("ok") and description):
            self.eyes_counts["blind"] += 1
            error = str((result or {}).get("error") or "no description")
            block = (f"{EYES_HEADER}\nNothing: you tried to look and the camera "
                     f"gave you no picture ({error}).")
            row = _eyes_entry(looked=True, blind=True)
        else:
            gist = eyes_gist(description)
            if last_gist and gist == last_gist:
                self.eyes_counts["habituated"] += 1
                when = ("before" if last_at is None
                        else _local(last_at, tz_name).strftime("%H:%M"))
                block = f"{EYES_HEADER}\nThe room looks as it did at {when}."
                row = _eyes_entry(looked=True, habituated=True, gist=gist)
            else:
                new_state["last_gist"] = gist
                #: BRIEF 484 (7): a look that saw something new was of use:
                #: its pressure falls at the faster half-life.
                new_state[EYES_LOOKS][-1]["answered_at"] = float(now)
                block = f"{EYES_HEADER}\n{description}"
                row = _eyes_entry(looked=True, gist=gist)
        try:
            write_state(self.store, EYES_STATE, new_state, writer=WRITER)
        except Exception:  # noqa: BLE001 - accounting never costs a pass
            log.warning("inner_life: the eyes state was not written", exc_info=True)
        return block, row

    def _discharge(self, now: float, yielded: str = "") -> bool:
        """The needs, eased by the pass's share. Never costs a pass.

        BRIEF 919: `mood.relieve` moves `last_engaged_at` (and growth's and
        connection's anchors) by the pass's share for what it yielded, so the
        want that bought this pass is smaller the instant it lands and a dry
        pass leaves most of it standing; no counter anywhere says how many
        passes an hour may happen (RYAN-DECISIONS 83). `False` means the mood
        has no state row to move, which is a fact about the box and not a
        failure of the pass; it is on the row either way.
        """
        try:
            from mind import mood

            #: BRIEF 928 (d): an exploring pass eases by exploring's share.
            act = mood.ACT_EXPLORE if getattr(self, "_exploring", None) else mood.ACT_MULL
            return mood.relieve(self.store, now, act,
                                yielded or mood.YIELD_DRY) is not None
        except Exception:  # noqa: BLE001 - the discharge never costs a pass
            log.warning("inner_life: the need could not be discharged", exc_info=True)
            return False

    async def mull(self, why: str = "", *, now: float | None = None,
                   topic: str = "", wants: Any = (), goal: str = "",
                   exploring: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """BRIEF 481: `_mull`, and the mull's own row (4) and its spending (1).

        BRIEF 928 (a): with `exploring` (`{plan, opened}`, `explore.pick`'s
        plan and its opened source) the mull is an EXPLORING pass on `topic`:
        its card carries `explore.frame`, it eases by `ACT_EXPLORE`'s share,
        and once it has run (a reply coming aborts and reruns it, as every
        mull) `explore.take` keeps what it found in place of `feed_finding`.
        """
        if exploring and getattr(self, "_exploring", None) is not exploring:
            return await self._explore_mull(why, now=now, topic=topic, wants=wants,
                                            goal=goal, exploring=exploring)
        #: BRIEF 481: `_mull`, and the mull's own row (4) and its spending (1).
        #: `wants` are the keys of what raised the want (`moment._mull_candidates`'
        #: meta). A goal want is worked FIRST: the step faculty on that goal. The
        #: row is written by the OUTERMOST call only (a goal's reading step calls
        #: back in here, and that is one mull). A held want is spent only when
        #: the mull ran.
        outer = not getattr(self, "_mulling", False)
        if not outer:
            got, _goal = await self._mull_attempt(why, now=now, topic=topic, wants=wants,
                                                  outer=False, goal=goal)
            return got
        spell = engine_spell(self.mind)
        if spell is not None:
            #: BRIEF 859c (a): NOTHING OF THE INNER LIFE RUNS AGAINST A DEAD
            #: ENGINE. No pass, no row, no want spent: the want that raised it
            #: is where it was, and the first mull after `engine.up` runs.
            return {"admission": ENGINE_DOWN, "spell": spell, "discharged": False,
                    "run_id": None}
        from ..gateway import deferrable

        while True:
            waited_from = self.now()
            if await self._wait_to_start():
                #: The mull starts now, after the reply: its instant is this one.
                now = None
                #: BRIEF 738 (5): the hold held it: a row, not a log line.
                #: BRIEF 763 (1): off the loop -- his turn may be starting.
                await asyncio.to_thread(held_row, self.store, outcome=HELD_HELD,
                                        what="mull", at=waited_from,
                                        trigger=str(why or ""))
            #: BRIEF 598 (decision 215): the mull is deferrable work. A reply
            #: that becomes certain aborts its Tier B call in flight; the mull
            #: is then due again, nothing is spent or written, and it runs
            #: again after the reply by the same wait.
            with deferrable.deferrable("mull") as scope:
                got, goal = await self._mull_attempt(why, now=now, topic=topic,
                                                      wants=wants, outer=True,
                                                      goal=goal)
            if not scope.lost:
                break
            log.info("inner_life: a mull lost its Tier B call(s) (%s) to a reply coming; "
                     "it is due again and runs after the reply", ", ".join(scope.lost))
            #: BRIEF 763 (1): off the loop -- his turn is starting.
            await asyncio.to_thread(held_row, self.store, outcome=HELD_CANCELLED,
                                    what="mull", at=self.now(), lost=scope.lost,
                                    trigger=str(why or ""))
            now = None
        at = self._mull_at
        wants = [str(w) for w in (wants or ())]
        if outer:
            recent, self._mull_recent = getattr(self, "_mull_recent", []), []
            step = got.get("goal_step")
            if not goal and isinstance(step, Mapping):
                goal = str(step.get("goal") or "")
            about = (f"goal {goal}" if goal else str(got.get("trigger") or "")
                     or str(topic or "") or "the stimulation need")
            row = mull_row(at=at, about=about, wants=wants, got=got, goal=goal,
                           recent=recent)
            #: BRIEF 764 (4c): the row cites what the pass stood on.
            row["cites"] = await asyncio.to_thread(
                mull_cites, self.store, got.get("run_id"), str(got.get("trigger") or ""),
                now=at, session_id=str(getattr(getattr(self.mind, "config", None),
                                               "session_id", "reachy") or "reachy"))
            try:
                append_ledger(self.store, LEDGER_SOURCE, row, writer=WRITER)
            except Exception:  # noqa: BLE001 - accounting never costs a pass
                log.warning("inner_life: the mull row was not written", exc_info=True)
            if row["left"] == MULL_LEFT_QUESTION and question_for_him(row["detail"]):
                offer_question(self.store, row["detail"], now=at)
            if row["left"] == MULL_LEFT_FINDING and not goal \
                    and not getattr(self, "_exploring", None):
                #: BRIEF 497 (3): a finding with no goal behind it feeds too.
                #: BRIEF 798 (5): on a worker thread (`interests.feed` is a
                #: one-writer under `interests.LOCK`, never on the loop): its
                #: merge's pair scan held the loop 1.0 to 3.4 s.
                await asyncio.to_thread(feed_finding, self.store, got,
                                        topic=str(topic or ""), now=at)
            if row["ran"]:
                spend_held(self.store, wants, now=at)
        return got

    async def _explore_mull(self, why: str, *, now: float | None, topic: str, wants: Any,
                            goal: str, exploring: Mapping[str, Any]) -> dict[str, Any]:
        """BRIEF 928: the mull as an exploring pass (`mull` itself, run with
        `_exploring` set), then what it took."""
        self._exploring = exploring
        try:
            got = await self.mull(why, now=now, topic=topic, wants=wants, goal=goal,
                                  exploring=exploring)
        finally:
            self._exploring = None
        if got.get("run_id") and not got.get("not_run"):
            from mind import explore

            took = await asyncio.to_thread(
                explore.take, self.store, exploring.get("plan") or {}, got,
                now=self.now(), tz=mind_tz(self.mind),
                opened=list(exploring.get("opened") or ()))
            got = {**got, "explored": took}
        return got

    async def _mull_attempt(self, why: str, *, now: float | None, topic: str,
                            wants: Any, outer: bool,
                            goal: str = "") -> tuple[dict[str, Any], str]:
        """One try of `mull`'s work: `(got, goal)`. BRIEF 598: the outer mull
        runs it again when a reply coming aborted its Tier B call."""
        at = self.now() if now is None else float(now)
        if outer:
            self._mull_at = at
            #: BRIEF 482 (2): what the recent mulls left, read ONCE: the frame
            #: shows it and the pass drops a line that says it again.
            #: BRIEF 917 (1): both read on a worker; on the loop they held it
            #: 235-1,286 ms (12-09 04:12:35Z, 05:12:40Z, 05:52:48Z).
            self._mull_recent = await asyncio.to_thread(recent_mull_lefts, self.store, at)
            #: BRIEF 483: the goal the last mull that ran stepped; not this one.
            self._mull_last_step = await asyncio.to_thread(last_step_goal, self.store)
        self._mulling = True
        try:
            wants = [str(w) for w in (wants or ())]
            if outer:
                #: BRIEF 859b (1): the wants that raised this mull, so an ask
                #: of his that raised it is the work (`_mull`).
                self._mull_wants = wants
            got: dict[str, Any] | None = None
            #: BRIEF 920 (a): the goal a reading pass is run for.
            run_for, goal = str(goal or ""), ""
            if outer and not str(topic or "").strip():
                got, goal = await self._held_goal_step(at, wants)
                if got is None:
                    #: BRIEF 495: a day want proposes a goal.
                    got, goal = await self._held_goal_propose(at, wants)
                if got is None and await asyncio.to_thread(position_goes, self.store,
                                                           wants, at):
                    #: BRIEF 762 (O1): a position want forms or tests a view.
                    from .position_pass import held_position

                    got, goal = await held_position(self, at, wants)
            if got is None:
                #: BRIEF 920 (a): the goal named only when there is one.
                got = await self._mull(why, now=at, topic=topic,
                                       **({"goal": run_for} if run_for else {}))
        finally:
            if outer:
                self._mulling = False
                self._mull_last_step = ""
                self._mull_wants = []
        return got, goal

    async def _wait_to_start(self) -> bool:
        """BRIEF 596: a mull due while a reply is spoken, or while a voice turn
        of his is in flight, starts after it. Everything it may do first is a
        Tier B call on the TTS's box (the goal step, the day proposal, the
        eyes), so it waits on the one hold (`SpeechHold`, by `until_released`)
        before any of them, with no bound of its own. The want that raised it
        is not touched by the wait: it is spent only by the mull that runs.
        True when it waited."""
        from ..scheduler.hold import wait_to_start

        return await wait_to_start(getattr(self.mind, "_hold", None))

    async def _held_goal_step(self, now: float, wants: list[str]
                              ) -> tuple[dict[str, Any] | None, str]:
        """BRIEF 481 (2): a goal want raised this mull, so its step is worked:
        the step faculty on THAT goal (a stepless one is asked for its first
        step). `(None, "")` when no goal want is held or the faculty is not
        due, and the mull is the ordinary pass. Never raises."""
        ident = ""
        for key in wants:
            kind, _sep, rest = key.partition(":")
            if kind in (HELD_GOAL_STEPLESS, HELD_GOAL_STEP) and rest:
                ident = rest
                break
        jobs = getattr(self.mind, "reflective", None)
        if not ident or jobs is None or not hasattr(jobs, "run_goal_daily_step"):
            return None, ""
        if his_ask_raised(wants):
            #: BRIEF 913: an ask of his raised this mull too; it is the work.
            return None, ""
        if ident == getattr(self, "_mull_last_step", "") and not renewal_due(self.store, ident) \
                and not await asyncio.to_thread(carried, self.store, ident):
            #: BRIEF 483: stepped by the last mull that ran; the next want.
            #: BRIEF 498 (3): except a step that mull's finding spent, whose
            #: next is given at the following mull. BRIEF 913: and a project
            #: whose last step moved its work, which keeps its momentum.
            return None, ""
        try:
            due, why_not, _left = jobs.goal_step_due(now)
            if not due:
                if step_unreachable(why_not):
                    #: BRIEF 497: a held step behind its retry floor (after an
                    #: unreachable tier or an empty lookup) carries the
                    #: no-op's pressure too, so the want does not price a
                    #: mull every second until the floor lifts.
                    stamp_nothing(self.store, ident, now=now)
                return None, ""
            got = await jobs.run_goal_daily_step(ident, by="mull")
        except Exception:  # noqa: BLE001 - a missed step is the old pass
            log.warning("inner_life: the held goal's step raised", exc_info=True)
            return None, ""
        if step_unreachable(got.get("outcome")):
            #: BRIEF 497: a step that reached nothing (an unreachable tier, a
            #: lookup that found nothing) is not spent by the mull's row, so
            #: it weighs on the want as a no-op does (492 (2); 495's attempt
            #: stamp). The speech hold is not one: it leaves the drive (481).
            stamp_nothing(self.store, ident, now=now)
        if step_found_nothing(got):
            #: BRIEF 492 (2): the want pointed at nothing. It carries that
            #: no-op's pressure, and the mull is the ordinary pass, which
            #: thinks about what else raised it (the armed events) instead of
            #: returning the same nothing on every tick.
            stamp_nothing(self.store, ident, now=now)
            return None, ""
        return {"trigger": "goal", "goal_step": dict(got),
                "advanced": bool(got.get("advanced") or got.get("step_written")),
                "discharged": False, "run_id": None}, ident

    async def _held_goal_propose(self, now: float, wants: list[str]
                                 ) -> tuple[dict[str, Any] | None, str]:
        """BRIEF 495 (1), (3): a day want raised this mull, so ONE goal is
        proposed from it (`ReflectiveJobs.run_goal_propose`, the nightly
        pass's rules). `(None, "")` when no day want is held, and the mull is
        the ordinary pass; also when the proposal did not run (no faculty, an
        unreachable tier, the hold), which still stamps its pressure. Never
        raises. Nothing here speaks: a goal is a row."""
        want = next((k.partition(":")[2] for k in wants
                     if k.partition(":")[0] == HELD_GOAL_NEW and k.partition(":")[2]), "")
        if not want:
            return None, ""
        jobs = getattr(self.mind, "reflective", None)
        if jobs is None or not hasattr(jobs, "run_goal_propose"):
            note_proposed(self.store, want, now=now, spent=True)
            return None, ""
        from .reflective import HELD as HELD_OUTCOME
        from .reflective import RAISED, RAN, UNREACHABLE

        config = getattr(self.mind, "config", None)
        try:
            got = await jobs.run_goal_propose(
                want, by="mull", session=str(getattr(config, "session_id", "") or ""),
                tz=mind_tz(self.mind))
        except Exception:  # noqa: BLE001 - a missed proposal is the old pass
            log.warning("inner_life: the day proposal raised", exc_info=True)
            got = {"outcome": UNREACHABLE}
        outcome = str(got.get("outcome") or "")
        note_proposed(self.store, want, now=now,
                      spent=outcome not in (UNREACHABLE, HELD_OUTCOME, RAISED))
        if outcome != RAN:
            return None, ""
        return {"trigger": "goal_new", "goal_new": dict(got),
                "advanced": bool(got.get("minted")), "discharged": False,
                "run_id": None}, str(got.get("minted") or "")

    async def _mull(self, why: str = "", *, now: float | None = None,
                    topic: str = "", goal: str = "") -> dict[str, Any]:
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

        **354: `topic` IS THE ROBOT'S OWN CHOICE OF SUBJECT** (`activities`,
        after a deliberation answered `research` or `curiosity`). The pass is
        the same pass under the same `research_budget`; its observation is
        `TOPIC_OBSERVATION` and its row's `why` is the `why` handed in. An
        armed event is NOT spent by it: it stays armed for the next pass.
        """
        at = self.now() if now is None else float(now)
        store = self.store
        #: **ARMED BEFORE THE ENGINE IS ASKED ABOUT**, which is `run()`'s order
        #: and for `run()`'s reason: a level that goes true while the robot
        #: cannot act must still be REMEMBERED, or the edge is lost the moment
        #: the scene flag goes false again. An engine outage must not cost the
        #: faculty the events that happened during it.
        readings = take_readings(store, at, expectation=self._expectation())
        cursor = read_state(store, STATE) or {}
        before = cursor
        tz = mind_tz(self.mind)
        cursor, changed = arm(readings, cursor, now=at, tz=tz)
        if changed:
            write_state(store, STATE, cursor, writer=WRITER)
        _note_arming(store, readings, before, cursor, now=at, tz=tz)
        await self._scene_tick(readings, before, cursor, now=at)
        await self._notice_tick(readings, before, cursor, now=at)
        self._arrival_tick(before, cursor)
        if getattr(self.mind, "engine", None) is None:
            return {"skipped": "no engine", "discharged": False}
        if str(topic or "").strip():
            #: The card is a store read: off the loop, as the readings were.
            from mind import page_cards

            card = await asyncio.to_thread(page_cards.card_for, store, str(topic).strip())
            exploring = getattr(self, "_exploring", None)
            if exploring:
                #: BRIEF 928 (a): what it explores from, the FOUND mark, and
                #: its own source's text fenced as data.
                from mind import explore

                lines = explore.frame(exploring.get("plan") or {},
                                      [r for r in exploring.get("opened") or ()
                                       if r.get("ok")])
                card = f"{lines}\n{card}" if card else lines
            #: BRIEF 920 (c): A GOAL STEP'S READING PASS HAS ITS READING BUDGET
            #: (4.2: sixteen lookups and ten minutes), whatever the room: 6 of
            #: 46 were cut at the plain 120 s. It still yields to his voice
            #: (the pass's deferrable scope, 600).
            return await self._pass(topic_trigger(str(topic).strip(), why, card), now=at,
                                    research=bool(goal) or research_budget(readings),
                                    readings=readings, goal=str(goal or ""))
        trigger = choose_trigger(readings, cursor, now=at)
        #: **BRIEF 369 (4): THE ROBOT IS PUSHED TO REFINE.** With no fresh
        #: material from a conversation, the pass works the live topic with
        #: the highest salience among those under the raise bar: as the
        #: whole pass when nothing is armed (the quiet pass, given a subject),
        #: and as a second line on an armed non-conversation event (an
        #: arrival, a briefing, a deviation), which keeps the event its own.
        #: A conversation's end is fresh material and is left alone.
        work = (None if trigger is not None and trigger.kind == TRIGGER_ENDED
                else self._topic_to_work(at))
        #: **BRIEF 859 (2): HIS ASK STANDS AHEAD OF ITS OWN WONDERING.** An open
        #: ask of his is weighed against the topic by its weighted standing
        #: (`asked.ASKED_WEIGHT`): a weight, not a quota -- the offer pressure
        #: still passes it over for a while after each pass.
        if trigger is None or trigger.kind != TRIGGER_ENDED:
            work = choose_work(work, self._asked_wanted() or self._asked_to_work(at))
        armed_value: Any = None
        if trigger is None:
            #: **BRIEF 370: THE IDLE TICK ALSO WORKS THE OPEN GOAL.** Nothing
            #: is fresh, so this tick does ONE of two kinds of idle work: a
            #: step of the open enrichment goal (Tier B, the step faculty) or
            #: 369's topic pass. THE PRECEDENCE, pinned: when both are there
            #: they ALTERNATE (`goals.IDLE_MEMBER` says which went last), so
            #: neither starves the other; a goal step that is not due (483: the
            #: retry floor, or the last mull that ran stepped it) gives the
            #: tick to the topic; and
            #: with no topic under the bar the goal takes every due tick.
            stepped = await self._idle_goal_step(at, work)
            if stepped is not None:
                return stepped
            trigger = (asked_trigger(self.store, work, now=at) if work and work.get("asked")
                       else topic_trigger(_topic_named(work), f"working {work['key']}")
                       if work else quiet_trigger(readings.restless))
            offer = work
        else:
            #: ONLY AN ARMED EVENT IS DISARMED. The quiet trigger arms nothing,
            #: so `_disarm` on it would write the cursor back unchanged once a
            #: pass -- a state write per pass that says nothing.
            armed_value = (cursor.get("armed") or {}).get(trigger.kind)
            cursor = _disarm(store, cursor, trigger)
            offer = work
            if work:
                from mind import asked as mind_asked

                line = (mind_asked.work_line(str(work["key"]), str(work.get("question") or ""))
                        if work.get("asked") else TOPIC_WORK_LINE.format(
                            topic=_topic_named(work)))
                trigger = Trigger(trigger.kind, trigger.why,
                                  trigger.observation + "\n" + line, trigger.cursor)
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
        got = await self._pass(trigger, now=at,
                               research=research_budget(readings),
                               readings=readings, offer=offer)
        if trigger.kind == TRIGGER_ENDED:
            #: BRIEF O2: HIS ARGUMENTS ARE TAGGED ONCE A TALK, here, after the
            #: talk ends: one call per position the talk touched, over the
            #: same span this pass was shown (`position_pass.tag_talk`).
            from .position_pass import tag_talk

            await tag_talk(self, at)
        if got.get("not_run"):
            #: BRIEF 859c (c): an empty or errored reply is no pass on what it
            #: worked: nothing is counted or spent on it.
            pass
        elif offer and offer.get("asked") and got.get("run_id") is not None:
            #: BRIEF 859 (2): the pass on his ask is counted on it, and when the
            #: pass was wholly his ask, what it kept is the item's.
            from mind import asked as mind_asked

            whole = armed_value is None
            #: BRIEF 859d (b): the item's kept notes and this pass's lines,
            #: embedded in one call, so a repeat displaces nothing.
            from . import line_repeat

            #: BRIEF 859e: a `REFLECT STANDING:` line among them is the ask's
            #: restated standing text when its prompt asked for one
            #: (`asked.standing_owed`); `note_pass` takes it, never as a note.
            noted_lines = list(got.get("noted") or ()) if whole else []
            gist_line = str(got.get("gist") or "") if whole else ""
            lines = await asyncio.to_thread(mind_asked.note_lines, store, str(offer["key"]),
                                            noted=noted_lines, gist=gist_line)
            vectors = (await line_repeat.text_vectors(getattr(self.mind, "gateway", None), lines)
                       if lines and not got.get("spoke_instead") else None)
            await asyncio.to_thread(
                mind_asked.note_pass, store, str(offer["key"]), vectors=vectors,
                run_id=str(got.get("run_id") or ""),
                noted=list(got.get("noted") or ()) if whole else (),
                gist=str(got.get("gist") or "") if whole else "", now=at,
                #: BRIEF 859b: a pass that spoke instead (12-06 21:16Z: "I'll
                #: pull what my record already holds ...", then nothing) is a
                #: slip. BRIEF 859c (b): it spends the ask's pressure all the
                #: same, and its opening is shown to the next pass.
                slipped=bool(got.get("spoke_instead")),
                opening=str(got.get("opening") or ""))
        elif offer and offer.get("key") and got.get("run_id") is not None:
            #: BRIEF 712 (1): A PASS THAT WORKED A TOPIC AND WROTE NOTHING ON IT
            #: is a pass that found nothing new (its DETAILs are noted by
            #: `topics.note_work` under the same pass id, `round(at, 3)`).
            from mind import recent_yield

            await asyncio.to_thread(recent_yield.note_empty, store, str(offer["key"]),
                                    pass_id=str(round(float(at), 3)), now=at)
        if (got.get("run_id") is None or got.get("not_run")) and armed_value is not None:
            #: **BRIEF 481 (1): DRIVE SPENT IS DRIVE USED.** The event was
            #: disarmed for this pass and the engine refused it, so nothing
            #: thought about it: it is armed again, and the want it added to
            #: the mull's drive is where it was.
            _rearm(store, trigger.kind, armed_value)
        return got

    async def _idle_goal_step(self, now: float,
                              work: dict[str, str] | None) -> dict[str, Any] | None:
        """BRIEF 370: one step of the open goal on an idle tick, or None (the
        tick is the topic's or the quiet pass's). Never raises into the pass."""
        from mind import goals as goals_engine

        jobs = getattr(self.mind, "reflective", None)
        if jobs is None or not hasattr(jobs, "run_goal_step"):
            return None
        try:
            goals_engine.set_aside_stale(self.store, now)
            state = goals_engine.load(self.store)
            goal = goals_engine.open_enrichment(state)
            if goal is None:
                #: BRIEF 451 (4): with no enrichment goal open, the idle tick
                #: is the day's one step on a goal of the nightly pass, if one
                #: is due (doable, not stepped this robot-day).
                return await self._daily_goal_step(jobs, state, now)
            if work and state.get(goals_engine.IDLE_MEMBER) == goals_engine.IDLE_GOAL:
                goals_engine.note_idle(self.store, goals_engine.IDLE_TOPIC, now=now)
                return None
            due, _why, _left = jobs.goal_step_due(now)
            if str(goal.get("id") or "") == getattr(self, "_mull_last_step", ""):
                #: BRIEF 483: the last mull that ran stepped this goal, and
                #: there is no refractory to stop a second step; the mull's
                #: record does, and the tick goes to the topic or quiet pass.
                due = False
            if not due:
                if work:
                    goals_engine.note_idle(self.store, goals_engine.IDLE_TOPIC, now=now)
                return None
            #: BRIEF 372: a step that reads runs THIS faculty's own pass.
            got = await jobs.run_goal_step(str(goal.get("id") or ""), by="mull",
                                           read=self.mull)
            goals_engine.note_idle(self.store, goals_engine.IDLE_GOAL, now=now)
        except Exception:  # noqa: BLE001 - a missed step is the old pass
            log.warning("inner_life: the goal step raised", exc_info=True)
            return None
        return {"trigger": "goal", "goal_step": dict(got),
                "advanced": bool(got.get("advanced")),
                "discharged": False, "run_id": None}

    async def _daily_goal_step(self, jobs: Any, state: Mapping[str, Any],
                               now: float) -> dict[str, Any] | None:
        """BRIEF 451 (4): one step a robot-day on an active goal, or None (the
        tick is the topic's or the quiet pass's). Called inside
        `_idle_goal_step`'s guard, so a raise here is the old pass."""
        from mind import goals as goals_engine

        if not hasattr(jobs, "run_goal_daily_step"):
            return None
        if his_ask_raised(getattr(self, "_mull_wants", ())):
            #: BRIEF 913: an ask of his raised this mull; it is the work, not
            #: a goal's step (`_held_goal_step` yields to it the same way).
            return None
        goal = goals_engine.daily_step_goal(state, now)
        if goal is None or (str(goal.get("id") or "") == getattr(
                self, "_mull_last_step", "") and not goals_engine.carries_momentum(goal)):
            #: BRIEF 913: the pass-over is not applied to a project whose
            #: last step moved its work.
            return None
        due, _why, _left = jobs.goal_step_due(now)
        if not due:
            return None
        got = await jobs.run_goal_daily_step(str(goal.get("id") or ""), by="mull")
        if step_found_nothing(got):
            #: BRIEF 492 (2): as `_held_goal_step`: the tick is the topic's or
            #: the quiet pass's, and the want carries the no-op's pressure.
            stamp_nothing(self.store, str(goal.get("id") or ""), now=now)
            return None
        return {"trigger": "goal", "goal_step": dict(got),
                "advanced": bool(got.get("advanced")),
                "discharged": False, "run_id": None}

    def _asked_wanted(self) -> dict[str, Any] | None:
        """BRIEF 859b (1): the open ask whose own want raised this mull, as the
        work, past the offer pressure (its want was the pressure)."""
        from mind import asked as mind_asked

        #: BRIEF 859c (b): THE ASK WHOSE WANT IS HIGHEST, not the first named.
        #: 12-06 22:50Z-22:56Z: t55084's want (about 13, past the floor of 11
        #: on its own) raised every mull, the first-named t55029 was worked
        #: and spent each time, and the want that raised the next mull was
        #: never spent -- three passes in three minutes, then 32 in 95 s.
        named = [str(k)[len(mind_asked.WANT_PREFIX):]
                 for k in getattr(self, "_mull_wants", ()) or ()
                 if str(k).startswith(mind_asked.WANT_PREFIX)]
        if not named:
            return None
        try:
            values = dict(mind_asked.held_wants(self.store, self.now()))
        except Exception:  # noqa: BLE001 - unread wants are named order
            values = {}
        named.sort(key=lambda i: -float(values.get(mind_asked.WANT_PREFIX + i, 0.0)))
        for ident in named:
            got = mind_asked.work_for(self.store, mind_asked.KEY_PREFIX + ident)
            if got is not None:
                return got
        return None

    def _asked_to_work(self, now: float) -> dict[str, Any] | None:
        """BRIEF 859 (2): `mind.asked.next_to_work`, passed over by the same
        offer pressure as a topic. Never raises into the pass."""
        from mind import asked as mind_asked

        offers = self._offers()
        try:
            return mind_asked.next_to_work(
                self.store, now,
                skip=lambda key, strength: offered_recently(offers, key, strength, now=now))
        except Exception:  # noqa: BLE001 - a missed pick is the old pass
            log.warning("inner_life: his asks could not be read", exc_info=True)
            return None

    def _topic_to_work(self, now: float) -> dict[str, str] | None:
        """369: `mind.topics.next_to_work`, never raising into the pass.

        BRIEF 413 (3): a topic just offered to a pass is passed over unless
        its strength clears that offer's bar (484: `offer_bar`), so the offer
        ROTATES through the live set; with every one of them under its bar
        there is no topic line at all. Counted on `offers_held`.
        """
        from mind import recent_yield, topics

        offers = self._offers()
        #: BRIEF 712 (4): EVERY PASS ON A TOPIC is an offer to the bar, not
        #: only the pass it was offered to: a DETAIL from a conversation's
        #: pass, a join, a goal step. The later of the two entries counts.
        worked = recent_yield.passes_as_offers(recent_yield.read(self.store))
        for key, entry in worked.items():
            mine = offers.get(key)
            if not isinstance(mine, dict) or float(mine.get("at") or 0.0) < entry["at"]:
                offers = {**offers, key: entry}
        held: list[str] = []

        def skip(key: str, strength: float) -> bool:
            if offered_recently(offers, key, strength, now=now):
                held.append(key)
                return True
            return False

        try:
            got = topics.next_to_work(self.store, now, skip=skip)
        except Exception:  # noqa: BLE001 - a missed pick is the old pass
            log.warning("inner_life: no topic to work could be read", exc_info=True)
            return None
        if held:
            self.offers_held += len(held)
            log.info("inner_life: %d topic(s) held by the offer pressure (%s)",
                     len(held), ", ".join(held))
        return got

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

    def _expectation(self) -> bool:
        """TASK 311: `BRAIN_MIND_EXPECTATION`, as the config resolved it.

        `getattr` with the live default behind it, which is this file's
        existing idiom for `mind.config` (`_budget`, `proposer_session`): the
        faculty is constructed with doubles in tests and a double that
        predates this field must get the knob's real default rather than a
        silent off. The knob is READ HERE OR IT IS NOT READ AT ALL -- a field
        declared on `MindConfig` and never consulted is the shape CLAUDE.md
        names twice, and brief 255's whole finding was a number with no
        reader.
        """
        return bool(getattr(getattr(self.mind, "config", None),
                            "expectation", True))

    def _budget(self, research: bool) -> tuple[int, float]:
        """`(tool calls, seconds)` for this pass, config first. Task 258.

        **THE KNOBS ARE READ HERE OR THEY ARE NOT READ AT ALL.** A field
        declared on `MindConfig` and never consulted is the shape CLAUDE.md
        names twice -- "a knob declared and read is not consulted: its
        liveness is the constructor it gates" -- and brief 255's whole
        finding was a number with no reader. This is that reader, and the
        pass's own row prints what it resolved.

        `getattr` with the module constant behind it, which is this file's
        existing idiom for `mind.config` (`proposer_session`, one screen
        down): the faculty is constructed with doubles in tests and a double
        that predates these two fields must still get the real default rather
        than a zero.
        """
        if not research:
            return MAX_TOOL_CALLS, PASS_TIMEOUT_S
        cfg = getattr(self.mind, "config", None)
        #: BRIEF 617: the bound the engine keeps, as it is set now.
        calls = research_calls(getattr(self.mind, "engine", None))
        seconds = float(getattr(cfg, "inner_life_research_timeout_s", 0.0)
                        or PASS_TIMEOUT_RESEARCH_S)
        return calls, seconds

    def turn(self, trigger: Trigger, *, research: bool = False,
             max_tool_calls: int | None = None,
             readings: Readings | None = None,
             eyes: str | None = None) -> Any:
        """The pass's turn: the robot's own session, the full tool list.

        `read_only=True` is what 177 turned into a WALL at execution: the pass
        is offered every tool (decision 70, so its prompt head is his and the
        prefix is shared) and `ToolRegistry.execute` refuses any tool that
        changes the world. That is the whole of why this faculty can be given
        `web_search` and `camera` without being able to speak or move.
        """
        from ..gateway import INNER_LIFE_WIRE_PRIORITY
        from ..turn.turns import Turn

        return Turn(
            #: BRIEF 465 (2): the observation says it is private.
            text=f"{PRIVATE_TAG} {trigger.observation}",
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
            #: BRIEF 465 (1): the frame ends on the grammar sentence, after
            #: every block `_frame_for` appends.
            #: BRIEF 657 (2): the room line, after every block and before the
            #: close, so the frame above it is byte for byte what it was.
            system_context=self._with_room(self._frame_for(
                trigger, research=research, max_tool_calls=max_tool_calls,
                readings=readings, eyes=eyes)) + "\n\n" + FRAME_CLOSE,
            read_only=True,
            #: BRIEF 665: behind the warm of his prefix (`WARM_PRIORITY`, 1)
            #: at the engine, which serves lower first: the inner life yields
            #: to that warm as it yields to his voice. Still ambient (>= 1),
            #: so his voice still aborts it.
            wire_priority=INNER_LIFE_WIRE_PRIORITY,
            directives=tuple(d for d in OBSERVATION_DIRECTIVES
                             if d in (trigger.observation or "")),
            #: BRIEF 610: a private pass, by kind. Its tools-free turns say no
            #: lookup is possible and to conclude (`engine.PASS_NO_LOOKUP`), a
            #: call that still arrives leaves no line in the observation, and
            #: the dropped call's one warning names this kind. The tool list
            #: and the head are unchanged (decision 70).
            pass_kind=trigger.kind,
            #: BRIEF 741b (2): a scene pass's seen row, for what it keeps.
            pass_seen=pass_seen_of(trigger),
            #: BRIEF 621: a goal step's dead searches, from the step's scope
            #: (`reflective._reading_once`); () on every other pass.
            searched_empty=searched_empty_now(),
        )

    def _with_room(self, text: str) -> str:
        """657: the frame and its room line (`room_line`)."""
        return f"{text}\n\n{room_line(getattr(self.mind, 'engine', None), text)}"

    def _frame_for(self, trigger: Trigger, *, research: bool = False,
                   max_tool_calls: int | None = None,
                   readings: Readings | None = None,
                   eyes: str | None = None) -> str:
        """The frame for this budget, plus the conversation when the trigger
        is about one, plus the expectation lines when it is about those.

        **THE BUDGET REACHES THE MODEL THROUGH THE FRAME AND NOWHERE ELSE**,
        so it is built here from the same boolean that chose the timeout
        rather than read from a constant: a frame that stated four while
        `_pass` waited five minutes for ten calls would be a knob the model
        could not see, which is the inert-floor shape of brief 255.
        """
        if max_tool_calls is None:
            max_tool_calls = self._budget(research)[0]
        #: TASK 311: **ONLY THE EXPECTATION PASS IS HANDED THE LINES**, which
        #: is the sentence one block down applied to the second trigger that
        #: has per-pass context. A quiet or briefing pass is not about what
        #: the robot expected and gets `FRAME` alone; the readings are passed
        #: in from the tick that took them rather than read again here, so the
        #: frame cannot describe a deviation the trigger did not fire on.
        text = frame(max_tool_calls, research=research,
                     readings=readings if trigger.kind == TRIGGER_EXPECTATION
                     else None)
        #: BRIEF 342: the eyes block, when this pass looked. Appended, so a
        #: pass that did not look has the pre-342 frame byte for byte.
        if eyes:
            text = f"{text}\n\n{eyes}"
        #: BRIEF 380 (3): A SCENE PASS IS TOLD WHAT HAPPENED, AND OFFERED THE
        #: ONE LINE THAT CAN REACH HIM ABOUT IT. Appended only on this trigger,
        #: so every other pass keeps its frame byte for byte.
        if trigger.kind == TRIGGER_SCENE:
            text = f"{text}\n\n{scene_lines(trigger.cursor, now=self.now())}"
        #: BRIEF 368 (amendment 17:03Z): the subjects already raised with him
        #: in 14 days, marked taken up or not, so the pass does not re-derive
        #: them. Appended only when there is one: an empty agenda leaves the
        #: frame byte for byte.
        raised = self._raised_block()
        if raised:
            text = f"{text}\n\n{raised}"
        #: BRIEF 638 (4): what he has already answered, with his words.
        #: Appended only when there is one.
        answered = self._answered_block()
        if answered:
            text = f"{text}\n\n{answered}"
        #: BRIEF 482 (2): a mull is shown what its recent mulls left. Only on
        #: a mull with one: every other pass keeps its frame byte for byte.
        recent = (recent_mulls_block(getattr(self, "_mull_recent", ()))
                  if getattr(self, "_mulling", False) else "")
        if recent:
            text = f"{text}\n\n{recent}"
        #: BRIEF 945 (b): a mull is handed its own feelings about its own
        #: circumstances, its own material. Only on a mull with one: every
        #: other pass keeps its frame byte for byte.
        feelings = own_feelings_block(self.store) if getattr(self, "_mulling", False) else ""
        if feelings:
            text = f"{text}\n\n{feelings}"
        if trigger.kind != TRIGGER_ENDED:
            return text
        try:
            from zoneinfo import ZoneInfo

            tz = ZoneInfo(str(getattr(self.mind.config, "tz", "") or DEFAULT_TZ))
            now = self.now()
            #: BRIEF 440 (2): THE OPEN QUESTIONS, WITH THEIR KEYS, and his
            #: turns carry their ids so a RESOLVE can cite the one that
            #: answered. Only when there is a question: otherwise the block is
            #: as it was, byte for byte.
            questions = open_questions_block(self.store)
            block = deliver.conversation_block(
                self.store, now=now, tz=tz, ended_at=self._ended_at(now),
                turn_ids=bool(questions), heard=True)
        except Exception:  # noqa: BLE001 - a missing block never costs the pass
            log.warning("inner life: the conversation block was not built",
                        exc_info=True)
            return text
        if not block:
            return text
        if questions:
            text = f"{text}\n\n{questions}"
        return f"{text}\n\n{block}"

    def _answered_block(self) -> str:
        """638: `answered_block`, never raising into the frame."""
        try:
            return answered_block(self.store)
        except Exception:  # noqa: BLE001 - a missing block never costs the pass
            log.warning("inner life: the answered block was not built", exc_info=True)
            return ""

    def _raised_block(self) -> str:
        """368: `mind.agenda.raised_block`, never raising into the frame."""
        try:
            from mind import agenda

            return agenda.raised_block(self.store, now=self.now())
        except Exception:  # noqa: BLE001 - a missing block never costs the pass
            log.warning("inner life: the raised block was not built", exc_info=True)
            return ""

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

    def _row(self, trigger: Trigger, *, now: float, gist: str = "",
             **extra: Any) -> None:
        """One ledger row per pass: kinds and counts, and ONE line of text.

        **BRIEF 330 CHANGED THE SECOND HALF OF THAT SENTENCE**, which read
        "never a word of text". The pass's closing THOUGHT line is on the row
        as `gist` when there was one, because the row is where "what did the
        robot think, and when" is answerable after the fact: `state.*` cannot
        be re-read once its next writer has been (CLAUDE.md's
        destructive-source rule), so the state row holds only the LAST thought
        and the ledger holds the sequence. The effects still carry no text at
        all -- the words of a NOTE or an IDEA live in the rows those effects
        wrote, and `effects` here stays counts.
        """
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
        #: BRIEF 330: an EXPLICIT parameter rather than one more `**extra`
        #: key, so the empty case is dropped here, once, where the rule can be
        #: read -- and so the caller can name the keyword unconditionally for
        #: the AST census of row shapes.
        if gist:
            payload["gist"] = gist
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
                 after: dict[str, Any], *, now: float, tz: str | None = None) -> bool:
    """Write the arming row when THIS fold armed the ended trigger. Never raises.

    The edge is read from the cursor either side rather than from `changed`,
    which is true for any change at all; and from the ARMED key rather than
    from the level, because a level that was already true and is re-read is not
    an edge and must not write a row.
    """
    scene = _note_scene_arming(store, before, after, now=now, tz=tz)
    was = bool((before.get("armed") or {}).get(TRIGGER_ENDED))
    now_armed = bool((after.get("armed") or {}).get(TRIGGER_ENDED))
    if was or not now_armed:
        return scene
    try:
        append_ledger(store, LEDGER_SOURCE, ended_arming_row(r, now=now), writer=WRITER)
    except Exception:  # noqa: BLE001 - accounting never costs the arming
        log.warning("inner_life: the arming row was not written", exc_info=True)
    return True


def scene_arming(arming: dict[str, Any], *, now: float, today: int) -> dict[str, Any]:
    """BRIEF 380: the row written when a scene event ARMS the trigger. PURE.

    `ended_arming_row`'s sibling under the same event name: the event's ledger
    id and SEV id, its two scores, the floor it cleared and the day's count
    against the cap -- the numbers a census of "why did it fire" needs.
    """
    return {"event": ARMED_EVENT, "at": now, "trigger": TRIGGER_SCENE,
            "ledger_id": arming.get("ledger_id"), "sev_id": arming.get("id"),
            "novelty": arming.get("novelty"), "salience": arming.get("salience"),
            "floor": SCENE_NOVELTY_FLOOR, "today": today,
            #: BRIEF 381: which source armed it -- `sev`, or the seen-activity
            #: event that raised it.
            "reason": arming.get("reason") or SCENE_REASON_SEV}


def _note_scene_arming(store: Any, before: dict[str, Any], after: dict[str, Any], *,
                       now: float, tz: str | None = None) -> bool:
    """The scene arming row, when THIS fold armed a new event. Never raises."""
    new = (after.get("armed") or {}).get(TRIGGER_SCENE)
    old = (before.get("armed") or {}).get(TRIGGER_SCENE)
    if not _scene_arming_live(new, None):
        return False
    if isinstance(old, dict) and old.get("ledger_id") == new.get("ledger_id"):
        return False
    seen = dict(after.get("seen") or {})
    today = scene_today(seen, now=now, tz=tz)
    row = scene_arming(new, now=now, today=today)
    #: BRIEF 384: `today` is the day's PASSES (what the cap reads); the
    #: armings made today ride beside it. BRIEF 387: on the same day as
    #: `/health` and the cap (`scene_day`), which the row now names.
    row["armed_today"] = scene_tally(seen, now=now, tz=tz)["armed"]
    row["day"] = scene_day(now, tz)
    try:
        append_ledger(store, LEDGER_SOURCE, row, writer=WRITER)
    except Exception:  # noqa: BLE001 - accounting never costs the arming
        log.warning("inner_life: the scene arming row was not written", exc_info=True)
    return True


def bind_event(store: Any, ev: SceneEvent, *, now: float) -> list[tuple[str, str]]:
    """BRIEF 380 (4): note a scene event on every open intention and live
    curiosity its REFERENT matches, and nothing more. Returns `(kind, key)`.

    THE REFERENT is the event's content words less its actor's name (an event
    about Ryan shares "ryan" with every intention about him, which is not a
    referent). THE MATCH is `mind.topics.score` -- lexical, at
    `topics.MIN_SHARED` shared content words, as the ring is lexical. One note
    per event per item (its ledger id), the newest `BIND_KEPT` kept; one
    `mind.inner_life.bound` row per note. No firing, no agenda item, no
    status change.
    """
    from mind import topics

    referent = event_referent(ev.text, ev.actor)
    if len(referent) < BIND_MIN_SHARED:
        return []
    note = {"text": ev.text[:240], "ledger_id": ev.ledger_id, "sev_id": ev.id,
            "at": iso(now)}

    def noted(row: dict[str, Any]) -> bool:
        notes = list(row.get(BIND_FIELD) or [])
        if any(isinstance(n, dict) and n.get("ledger_id") == ev.ledger_id for n in notes):
            return False
        notes.append(dict(note))
        row[BIND_FIELD] = notes[-BIND_KEPT:]
        return True

    bound = _bind_intentions(store, referent, noted)
    for key, row in topics.live(store, now):
        question = str(row.get("question") or row.get("text") or "")
        if bind_score(referent, question) <= 0.0:
            continue
        try:
            took = _note_curiosity(store, key, row, noted)
        except Exception:  # noqa: BLE001 - one refused note never costs the rest
            log.warning("inner_life: curiosity %s could not take a bind", key,
                        exc_info=True)
            continue
        if took:
            bound.append(("curiosity", key))
    for kind, key in bound:
        append_ledger(store, LEDGER_SOURCE,
                      {"event": BOUND_EVENT, "at": now, "kind": kind, "key": key,
                       "ledger_id": ev.ledger_id, "sev_id": ev.id}, writer=WRITER)
    return bound


def _note_curiosity(store: Any, key: str, row: dict[str, Any],
                    noted: Callable[[dict[str, Any]], bool]) -> bool:
    """BRIEF 618: one curiosity's bind note, as a compare-and-set
    (`Store.set_if`) re-run from its read until it lands or the row already
    carries the note. `bind_event` runs on a worker thread now, so a write
    to the same row from the loop between this read and this write is
    re-read and kept, never overwritten."""
    while True:
        got = store.get("state", key)  # a fault raises to the caller's warning
        current = got.get("json") if isinstance(got, Mapping) else None
        payload = dict(current if isinstance(current, dict) and current else row)
        if not noted(payload):
            return False
        expect = None if got is None else {"json": current}
        if store.set_if("state", key, {"json": payload}, expect=expect, writer=WRITER):
            return True


@row_writer
def _bind_intentions(store: Any, referent: set[str],
                     noted: Callable[[dict[str, Any]], bool]) -> list[tuple[str, str]]:
    """`bind_event`'s note on the open intentions, one guarded run (BRIEF 552:
    `mind.intentions` is also the nightly's; re-run from its read when it
    moved). Runs on `bind_event`'s worker thread (BRIEF 618): one read and one
    compare-and-set, as bounded as the `set` it replaced."""
    from mind import intentions as intentions_engine

    bound: list[tuple[str, str]] = []
    state = intentions_engine.load(store)
    for row in state.get("intentions") or ():
        if not isinstance(row, dict) or row.get("status") != "open":
            continue
        trig = row.get("trigger") if isinstance(row.get("trigger"), dict) else {}
        said = " ".join([str(row.get(intentions_engine.SENTENCE_FIELD) or ""),
                         *[str(x) for x in trig.get("verbs") or ()],
                         *[str(x) for x in trig.get("classes") or ()]])
        if bind_score(referent, said) <= 0.0 or not noted(row):
            continue
        bound.append(("intention", str(row.get("id") or "")))
    if bound:
        intentions_engine.save(store, state)
    return bound


def event_referent(text: Any, actor: Any = "") -> set[str]:
    """The bind's REFERENT: an event's content words less its actor's name."""
    from mind import topics

    return topics.words(text) - topics.words(actor)


def bind_score(referent: set[str], said: Any) -> float:
    """BRIEF 384 (3): THE one match test -- `topics.score` when the two share
    at least `BIND_MIN_SHARED` content words AND it reaches `BIND_SCORE_FLOOR`,
    else 0.0. 380's bind and 382's case (b) both ask this. PURE."""
    from mind import topics

    theirs = topics.words(said)
    if len(referent & theirs) < BIND_MIN_SHARED:
        return 0.0
    score = topics.score(referent, theirs)
    return score if score >= BIND_SCORE_FLOOR else 0.0


def reaction_runs(store: Any) -> set[str]:
    """BRIEF 384 (3): the run ids of the robot's spoken REACTIONS -- remark
    runs whose `social.submit` row spent a `reaction` agenda item. The newest
    `REACTION_SUBMITS_SCAN` submits, on the `(source, event, id)` index.
    Never raises; an unreadable ledger excludes nothing."""
    from mind.agenda import REACTION_ORIGIN

    from ..social import rows as social_rows

    try:
        found = store.read_sql(
            "SELECT json_extract(json, '$.run_id'), json_extract(json, '$.agenda_id') "
            "FROM ledger WHERE source = ? AND json_extract(json, '$.event') = ? "
            "ORDER BY id DESC LIMIT ?",
            (social_rows.SOURCE, social_rows.SUBMIT, REACTION_SUBMITS_SCAN),
        )
    except Exception:  # noqa: BLE001 - a reading never costs the pass
        log.warning("inner_life: the reaction submits could not be read", exc_info=True)
        return set()
    return {str(run) for run, ident in found
            if run and str(ident or "").split(":", 1)[0] == REACTION_ORIGIN}


def conversation_match(store: Any, text: str, *, actor: str = "", now: float,
                       session_id: str = "reachy") -> dict[str, Any] | None:
    """BRIEF 382 (b): the turn of the last hour the event is ABOUT, or None.

    His turns (`HIS_TURN_SOURCES`, never the social layer's `role='user'`
    impulses) and the robot's (`assistant`) on the robot's own session, the
    newest `IMMEDIATE_TURNS_SCAN`, those inside `IMMEDIATE_CONVERSATION_S`
    -- whether or not the conversation flag is open. THE MATCH IS THE BIND'S:
    the event's referent against the turn's text by `bind_score` (BRIEF 384:
    two content words and `BIND_SCORE_FLOOR`), the robot's own reaction lines
    excluded (`reaction_runs`). The best score wins, the newest on a tie.
    Never raises.
    """
    from mind import topics

    from ..row_keys import HIS_TURN_SOURCES, TURN_ROLE_HIS

    referent = event_referent(text, actor)
    if len(referent) < BIND_MIN_SHARED:
        return None
    try:
        found = store.query("turns", where={"session_id": session_id},
                            order="id desc", limit=IMMEDIATE_TURNS_SCAN)
    except Exception:  # noqa: BLE001 - a reading never costs the pass
        log.warning("inner_life: the hour's turns could not be read", exc_info=True)
        return None
    #: BRIEF 384 (3): read once, and only when the robot has spoken in the scan.
    own = (reaction_runs(store)
           if any(r.get("role") == "assistant" for r in found) else set())
    best: dict[str, Any] | None = None
    for row in found:
        at = _epoch(str(row.get("ts") or ""))
        if at is None or now - at > IMMEDIATE_CONVERSATION_S:
            continue
        role = row.get("role")
        if role == TURN_ROLE_HIS and row.get("source") in HIS_TURN_SOURCES:
            who = "his"
        elif role == "assistant":
            if str(row.get("run_id") or "") in own:
                continue
            who = "the robot's"
        else:
            continue
        said = str(row.get("text") or "")
        score = bind_score(referent, said)
        if score <= 0.0 or (best is not None and score <= best["score"]):
            continue
        shared = sorted(referent & topics.words(said))
        best = {"score": round(score, 4), "turn_id": row.get("id"), "who": who,
                "age_s": round(max(0.0, now - at), 1), "words": shared}
    if best is None:
        return None
    minutes = int(best["age_s"] // 60)
    best["named"] = (f"{', '.join(best['words'])} ({best['who']} turn "
                     f"{'just now' if minutes < 1 else f'{minutes} min ago'})")
    return best


def reaction_immediacy(store: Any, event: Mapping[str, Any], *, now: float,
                       session_id: str = "reachy") -> dict[str, Any] | None:
    """BRIEF 382: is a reaction to this event to be spoken AT ONCE, and why.

    `{"by": IMMEDIATE_STRONG, "match": "", ...bound}` when the event is at or above
    `IMMEDIATE_BAND` on both scores; else `{"by": IMMEDIATE_CONVERSATION,
    "match": <named>}` when it matches a turn of the last hour
    (`conversation_match`); else None, and the reaction stays as 380 built it.
    The pressure's terms (BRIEF 485 (1): `weight`, `half_life_s`, and the
    event's `want`) ride on the judgment and are applied by the writer,
    `offer_reaction`.
    """
    #: the terms travel with the judgment: the writer imports nothing of ours
    bound = {"weight": IMMEDIATE_W, "half_life_s": IMMEDIATE_HL_S}
    novelty, salience = event.get("novelty"), event.get("salience")
    floor_n, floor_s = IMMEDIATE_BAND
    if isinstance(novelty, (int, float)) and isinstance(salience, (int, float)) \
            and float(novelty) >= floor_n and float(salience) >= floor_s:
        want = min(float(novelty) / floor_n, float(salience) / floor_s)
        return {"by": IMMEDIATE_STRONG, "match": "", "want": round(want, 4), **bound}
    match = conversation_match(store, str(event.get("text") or ""),
                               actor=str(event.get("actor") or ""), now=now,
                               session_id=session_id)
    if match is not None:
        want = max(1.0, float(match["score"]) / BIND_SCORE_FLOOR)
        return {"by": IMMEDIATE_CONVERSATION, "match": match["named"],
                "want": round(want, 4), **bound}
    return None


def offer_question(store: Any, text: str, *, now: float) -> str:
    """BRIEF 482 (3): a mull's real question for him goes to the agenda the
    one way a question does -- its curiosity row on the asked route
    (`resolve_via` "ask him"), which `pursuit.agenda_items` offers, once a
    day. Returns the key marked, or "". Never raises."""
    try:
        target, _how = route_effects.curiosity_target(store, text[:500], now=now)
        got = store.get("state", target) if target else None
        body = dict((got or {}).get("json") or {}) if isinstance(got, Mapping) else {}
        if not body or str(body.get("status") or "") != "open":
            return ""
        if str(body.get("resolve_via") or "") != ASK_HIM_VIA:
            body["resolve_via"] = ASK_HIM_VIA
            store.set("state", target, {"json": body}, writer=WRITER)
        return str(target)
    except Exception:  # noqa: BLE001 - an offer never costs the mull
        log.warning("inner_life: the question was not offered", exc_info=True)
        return ""


def _rearm(store: Any, kind: str, value: Any) -> None:
    """BRIEF 481 (1): put back an arming a refused pass took. Never raises."""
    try:
        cursor = dict(read_state(store, STATE) or {})
        armed = dict(cursor.get("armed") or {})
        if not armed.get(kind):
            armed[kind] = value
            cursor["armed"] = armed
            write_state(store, STATE, cursor, writer=WRITER)
    except Exception:  # noqa: BLE001 - accounting never costs a pass
        log.warning("inner_life: the arming could not be put back", exc_info=True)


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


#: **BRIEF 330: the key the pass's closing line lands under**, on the faculty's
#: own cursor row. One name, spelled here and read by
#: `brain/context/assembly.py` through `row_keys.MIND_LAST_THOUGHT` -- the
#: brain's context package never imports the mind (`blocks.py`'s own rule), so
#: the two sides share a declared constant rather than two string literals.
LAST_THOUGHT = "last_thought"

#: BRIEF 957: the lines that store a claim (a moment, a question's premise),
#: each carrying its closed field (`deliver.RESTS_KINDS`) and judged by
#: `own_word.gate_tag` before it is applied. SELF is `selfhood.offer`'s.
OWN_WORD_KINDS = frozenset(deliver.RESTS_KINDS - {"SELF"})


def kept_gist(store: Any, line: str, *, now: float) -> str:
    """BRIEF 957: the pass's closing THOUGHT as kept: its words when its field
    (`[rests: ...]`, `deliver.parse_thought` keeps it) holds, MARKED when it
    is a guess, "" when it is refused (no field, its own words alone, a ref
    that does not resolve). 12-11's "The shelf made it into last night's
    diary ..." rested on its own reply alone and was kept as the thought.
    Refused by `own_word.gate_tag` (its row says `inner_life.gist`)."""
    words, tag = own_word.split_tag(line)
    if not words.strip():
        return ""
    verdict = own_word.gate_tag(store, site="inner_life.gist", text=words, tag=tag, now=now,
                                writer=WRITER)
    if verdict["outcome"] == own_word.REFUSED:
        return ""
    return own_word.stored_text(words, verdict)


def note_thought(store: Any, gist: str, *, trigger: str, now: float) -> dict[str, Any] | None:
    """The pass's one closing line, onto `state.mind.inner_life.last_thought`.

    **BRIEF 330, decision 128.** Returns what was written, or None when there
    was nothing to write or the write did not land.

    IT WRITES ONE `state` ROW AND NOTHING ELSE -- in particular **no `turns`
    row**. A thought is not a turn: a `turns` row would put it in the history
    region, in conversational recall and in the robot's own transcript as
    something that was said, which is the one thing decision 128 asks it not to
    be. The prompt carries it as a TAIL BLOCK instead, below the cached
    boundary, where it is paid for once and vanishes on its own.

    **READ-MODIFY-WRITE, not a replacement**: this row is the faculty's trigger
    cursor (`armed`, `levels`), and a writer that put a bare `last_thought`
    payload here would blind every trigger -- the `run()` tick would re-arm
    every standing level on its next pass and the ended-conversation edge would
    fire again on an exchange already thought about.

    **A PASS WITH NO LINE WRITES NOTHING AND CLEARS NOTHING.** The previous
    thought stays where it was: it is already older than the last reply, so the
    prompt side shows it exactly never, and a clearing writer would be a second
    writer of one field for no reading anybody takes.
    """
    text = (gist or "").strip()
    if not text:
        return None
    payload: dict[str, Any] = {
        "text": text[: deliver.THOUGHT_MAX_CHARS],
        #: ISO-8601 UTC with milliseconds, the store contract's stamp, so the
        #: row reads like every other and the brain's own `as_epoch` (which
        #: takes either form) does the comparison.
        "at": iso(now),
        "trigger": trigger,
    }
    cursor = read_state(store, STATE) or {}
    cursor[LAST_THOUGHT] = payload
    if not write_state(store, STATE, cursor, writer=WRITER):
        return None
    return payload


def _scene_account(store: Any, *, spent: bool, now: float,
                   tz: str | None = None) -> None:
    """BRIEF 384 (2): a scene pass was admitted (`spent`) or refused (a drop),
    onto the cursor. Read-modify-write on the loop thread. Never raises."""
    try:
        cursor = read_state(store, STATE) or {}
        seen = dict(cursor.get("seen") or {})
        seen = (scene_spent(seen, now=now, tz=tz) if spent
                else _tally_bump(seen, "dropped", now=now, tz=tz))
        write_state(store, STATE, {**cursor, "seen": seen}, writer=WRITER)
    except Exception:  # noqa: BLE001 - accounting never costs the pass
        log.warning("inner_life: the scene count was not written", exc_info=True)


def reset_scene_spent_once(store: Any, *, now: float) -> dict[str, Any] | None:
    """BRIEF 384: zero the day's spent count ONCE, with one row. Never raises.

    The marker (`SCENE_RESET_KEY`) is written in the SAME state write as the
    zero, so a second start finds it and does nothing; a store with no cursor
    has nothing to reset and writes nothing. Returns the row, or None.
    """
    try:
        cursor = read_state(store, STATE)
        if not cursor:
            return None
        seen = dict(cursor.get("seen") or {})
        if seen.get(SCENE_RESET_KEY) == SCENE_RESET_BRIEF:
            return None
        was = seen.get(SCENE_TODAY_KEY)
        day = seen.get(SCENE_DAY_KEY)
        seen[SCENE_TODAY_KEY] = 0
        seen[SCENE_RESET_KEY] = SCENE_RESET_BRIEF
        if not write_state(store, STATE, {**cursor, "seen": seen}, writer=WRITER):
            return None
        row = {"event": SCENE_RESET_EVENT, "at": now, "brief": SCENE_RESET_BRIEF,
               "was": was, "day": day, "now": 0,
               "why": "the day's count was charged by armings; it counts passes now"}
        append_ledger(store, LEDGER_SOURCE, row, writer=WRITER)
    except Exception:  # noqa: BLE001 - a reset never costs the start
        log.warning("inner_life: the one-time scene reset failed", exc_info=True)
        return None
    log.info("inner_life: scene count reset once (brief 384), was %s on %s", was, day)
    return row


# ------------------------------------------------------------ registration


def register_jobs(scheduler: Any, mind: Any) -> list[str]:
    """Register the faculty's one job, or nothing when the knob is off."""
    from ..scheduler.jobs import JobSpec

    if not getattr(mind.config, "inner_life", False):
        return []
    faculty = InnerLife(mind)
    mind.inner_life = faculty
    #: BRIEF 384: once, at this landing's first start (see `SCENE_RESET_KEY`).
    reset_scene_spent_once(mind.store, now=float(mind.now()))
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
    "LAST_THOUGHT",
    "note_thought",
    "QUIET_OBSERVATION",
    "TOPIC_OBSERVATION",
    "JOB",
    "MAX_TOOL_CALLS",
    "MAX_TOOL_CALLS_RESEARCH",
    "research_calls",
    "PASS_TIMEOUT_RESEARCH_S",
    "research_budget",
    "topic_trigger",
    "frame",
    "MOMENT_SOURCES",
    "SOURCE",
    "STATE",
    "TRIGGERS",
    "TRIGGER_EXPECTATION",
    "TRIGGER_SUBCONSCIOUS",
    "TRIGGER_ARRIVAL",
    "arrival_who",
    "trigger_health",
    "rows_sourced_health",
    "spoke_instead_health",
    "scene_health",
    "arrival_health",
    "arrival_identity",
    "arrival_pressure",
    "arrival_verdict",
    "arrival_want",
    "offered_recently",
    "SceneEvent",
    "bind_event",
    "live_armed",
    "newest_scene_event",
    "scene_verdict",
    "BIND_FIELD",
    "BOUND_EVENT",
    "SCENE_ARM_HL_S",
    "SCENE_ARM_W",
    "BIND_SCORE_FLOOR",
    "BIND_MIN_SHARED",
    "BIND_REFERENT_SPAN",
    "bind_score",
    "reaction_runs",
    "reset_scene_spent_once",
    "scene_spent",
    "scene_tally",
    "scene_day",
    "mind_tz",
    "IMMEDIATE_BAND",
    "IMMEDIATE_CONVERSATION",
    "IMMEDIATE_CONVERSATION_S",
    "IMMEDIATE_HL_S",
    "IMMEDIATE_W",
    "IMMEDIATE_STRONG",
    "conversation_match",
    "event_referent",
    "reaction_immediacy",
    "SCENE_PASS_HL_S",
    "SCENE_PASS_W",
    "SCENE_STAMPS",
    "SCENE_NOVELTY_FLOOR",
    "TRIGGER_SCENE",
    "ActivityRaise",
    "newest_activity_raise",
    "EYES_STATE",
    "camera_describe",
    "eyes_gist",
    "eyes_health",
    "eyes_looks_today",
    "Deviation",
    "InnerLife",
    "Readings",
    "Surprise",
    "Trigger",
    "expectation_lines",
    "apply_effects",
    "since_his_turn_s",
    "choose_trigger",
    "quiet_trigger",
    "register_jobs",
    "take_readings",
]
