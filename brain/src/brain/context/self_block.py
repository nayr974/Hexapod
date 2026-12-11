"""The ``## Self (live)`` block, composed once per turn from `state` rows.

Task 14 Part B. `docs/rules/mind-inner-voice.md` section 6 is the whole
specification: fourteen numbered line kinds in a fixed order, each with the
condition it is emitted under, the row it is read from, and its caps. Section
6's own header row names the module this file replaces -- RRRobot's
`context/self_block.py:compose`, "in-process, called by `context/builder.py`
on every turn" -- and drops the second, contract-mirrored copy the workspace
hook kept ("the contract-mirrored duplicate disappears", plan 6.4).

**What changed in task 14.** Task 11 shipped the order as a list of thirteen
placeholder `self.*` keys that nothing wrote. Part A gives five of those lines
a real writer, so this module reads the mind's own rows first and falls back to
the placeholder key:

| §6 | line | source |
|---|---|---|
| 1 | the mood line | `mind.mood.mood_line` |
| 2 | `Stance:` | `mind.mood.stance.line` |
| 3 | `Needs:` | `mind.need_lane.bands` / `mind.route.need_bands` |
| 4 | `Body:` | `mind.soma.vitals[*].line` |
| 5 | `Rest:` | `state.rest` (`brain.turn.gates`, its sole writer) |
| 7 | the taste line | `mind.taste.line` |
| 8 | the concept line | `mind.taste.concept_line` |
| 13 | `Holding an intent:` | `mind.route_intents_durable.intents` |
| -- | the integration status lines | `state.integration.*` |

§6 line 12 (the question on your mind) has no source in this slice: it reads
`curiosities.json`, which is task 15, and it shares line 11's reach-out gate.
It is left out rather than faked, and it takes line 11's slot when it arrives.

**TASK 77 PART B: THE `self.*` TIER IS GONE, AND SO ARE THE FIVE LINES THAT
HAD NO OTHER SOURCE.** Task 11 shipped thirteen `self.*` `state` keys as
placeholders and task 14 gave five of them a real writer. The other eight
never got one -- and on gx10-1 they were not empty, they were **bench fixture
rows**: every `state.self.*` row in the live store is written by
`bench.11.partD.fixture`, `updated_at` 2026-09-06T20:44:06Z, unchanged for
seventeen days. The Self block put them in front of the model on every turn as
live facts about itself, and the model spoke them back to Ryan as its own --
"the kitchen light thing again", "a delivery at two", "the Reich record is
still open", "the left front knee servo is running warm". Ryan's rule for this
task: *the model is told nothing about its own state that the brain has not
verified that turn, or within a bounded time before it.* A row nothing has
written since a bench run fails that at both ends, so:

* the fallback read is removed from lines 1, 2, 3, 4, 7, 8 and 13 -- each has
  a real `mind.*` writer and simply renders nothing when that row is absent;
* lines **6 (Overheard), 9 (Lately), 10 (Realign), 11 (the goal line) and 14
  (With you)** are removed entirely, because a `self.*` row was their ONLY
  source. They come back with their writer, not before. What each needs:

  * **6 Overheard** -- the floor gate's ring (`brain/turn/gates.py`, its
    `{ts, speaker, text}` entries) written to a `state` row this block reads.
  * **9 Lately** -- task 15's `episodic.json` lately line.
  * **10 Realign** -- task 15's `reflection.json.realign` note. The <= 10-day
    age gate was already written here and goes with the line.
  * **11 the goal line** -- task 15, plus Part C's reach-out gate. (Back:
    324 wrote the line, and brief 454 wrote `proactivity.reach_out`, so its
    hint suffix renders; see `_goal`.)
  * **14 With you** -- perception's roster half (Phase 4) and task 15's
    ritual clauses.

`brain/context/blocks.py:SELF_LINES` drops the same keys from the read set, so
`LiveBlockSource.self_block` no longer fetches a fixture row at all and
`SELF.md` stops printing one.

**No import edge onto `mind`.** `brain` does not depend on `mind`
(`brain/pyproject.toml`), and this module does not import it: it reads the
decoded `json` of `state` rows as plain mappings, which is what
`LiveBlockSource` hands it. The one number shared with the engines,
`SOMA_FRESH_S` 1,500 s, is already carried in `blocks.py` from
`docs/rules/brain-core.md` section 8 and equals `mind.soma.SOMA_STALE_S`.

**Degradation.** Every line is conditional. A key that is missing, empty, or
whose freshness rule fails contributes nothing -- "an absent line is the rule,
not a placeholder" -- so with no `mind.*` rows in the store at all the block is
exactly what task 11 and task 12 produced from the same placeholder rows, and
with no rows at all it is the empty string. That is tested
(`tests/rules/test_self_block.py`).

The block is sized by `blocks.render_self`, which caps it at
``SELF_BUDGET_TOKENS`` inside the 500-token volatile tail by dropping whole
lines from the end of this order (D13: "budgeted, not carried whole").
"""

from __future__ import annotations

import dataclasses
import datetime as _dt
import logging
from collections.abc import Callable, Mapping, Sequence
from typing import Any
from zoneinfo import ZoneInfo

from mind.vitals import ROOM_UNKNOWN_AFTER_S

from mind import agenda as _agenda
from mind import belief as _belief
from mind import correspond as _correspond
from mind import engagement as _engagement
from mind import goals as _goals
from mind import intentions as _intentions
from mind import reach_out as _reach_out
from mind import route as _route
from mind import subject as _subject

from ..row_keys import MOOD_STATE_KEY
from ..social import last_bid as _last_bid
from .blocks import (
    DEFAULT_TZ,
    INTEGRATION_LINES,
    INTEGRATION_PREFIX,
    ROOM_FRESH_S,
    SOMA_FRESH_S,
    _text,
    as_epoch,
)

_LOG = logging.getLogger(__name__)

# -- the rows this block reads ---------------------------------------------
#: Part A's mapping table (`docs/results/14-mind-slice-1.md`): one `state` row
#: per engine, all under `mind.`. Named here rather than imported so the
#: context package keeps no dependency on the `mind` package.
#:
#: TASK 43 PART B.4: the string itself now comes from `brain/row_keys.py`,
#: which is this repo's one place for a key a reader and a writer share -- the
#: converge push read a `mood` row that has never existed while this one was
#: right all along, and two right strings and one wrong one is exactly the
#: shape that fault takes. The alias keeps this module's own name.
MOOD_KEY = MOOD_STATE_KEY
SOMA_KEY = "mind.soma"
#: BRIEF 943 (d): the tastes' STANDING row (`taste.STANDING_STATE`, held
#: equal by test): the two lines and the targets not retired, never the whole
#: row with its retired targets and their history.
TASTE_KEY = "mind.standing.taste"
DURABLE_INTENT_KEY = _route.DURABLE_STATE
DURABLE_INTENT_MEMBER = _route.DURABLE_MEMBER
REST_KEY = "rest"
#: TASK 324: §6 line 11's row. `mind/goals.py` writes `goal_line` on every save
#: -- the same precomputed-line bargain `mind.mood.mood_line` and
#: `mind.taste.line` strike -- so this block reads ONE string and does not
#: re-derive the focus pick, which would be a second spelling of s12's Focus
#: rule living in `brain`.
#: BRIEF 943 (d): the goals' STANDING row (`goals.STANDING_STATE`, held equal
#: by test), never the whole row with its archive.
GOALS_KEY = "mind.standing.goals"
#: BRIEF 450: the interest engine's row. `mind/interests.py` writes `line` on
#: every save -- `goal_line`'s bargain -- so this block reads one string and
#: never re-derives the top three.
INTERESTS_KEY = "mind.interests"
#: BRIEF 404: the sealed prelude's text, handed in by `LiveBlockSource.
#: self_block` under a key no store row can have (a store key never starts
#: with an underscore). The goal line has ONE owner: when the prelude's
#: `## On my mind` already carries this exact line, the Self line is dropped.
PRELUDE_TEXT_KEY = "_prelude.text"
#: BRIEF 500 (3): the turn this block is rendered for (its user text), put
#: beside the rows by `LiveBlockSource.self_block` when the assembler names
#: it. Absent (a caller that did not say) renders the goal line as before.
TURN_TEXT_KEY = "_turn.text"
#: BRIEF 508: the frame `mind.goals.goal_line` writes before the title.
GOAL_LINE_FRAME = "Working toward:"
#: TASK 170 STEP 2: the summarise job's row, read through
#: `integrations.briefing.summary_state` so the sentence, the tool and the
#: family's registration cannot disagree about "is there a briefing".
BRIEFING_KEY = "briefing.summary"
#: TASK 355: the bid's want, kept by `brain.social.last_bid` (its one writer),
#: and the agenda row whose cooling table says whether 310 has cooled it.
LAST_BID_KEY = _last_bid.STATE_KEY
AGENDA_KEY = _agenda.STATE

#: §6 line 3's source is `inner_voice.json.need_bands`. The lane election that
#: writes it is task 14 Part C's -- section 1.2, "Need lane / bands / routed
#: ... every spin, above the presence gate ... for `proactive-tick` and the
#: self block" -- and Part C gives it a row of its own,
#: `state.mind.need_lane`, whose band field is `bands`
#: (`brain/mind_loop/residents.py:394-408`, one entry per lane, `high` /
#: `moderate` / `low` with the 0.7-on 0.65-off hysteresis). `mind.route`, where
#: Part A's mapping table puts the rest of `inner_voice.json`, is read after it
#: under the rules document's own field name, so the line does not depend on
#: which of the two rows the value ends up in. Until one of them exists the
#: line is simply absent.
NEED_KEYS: tuple[str, ...] = ("mind.need_lane", "mind.route")
#: `bands` is Part C's field name, `need_bands` the rules document's.
NEED_BAND_FIELDS: tuple[str, ...] = ("bands", "need_bands")

#: `mind/vitals.py:41`, which is rule 72's order and §6 line 4's: "order sight,
#: room-sense, mind, memory-pressure, disk"; brief 656 appends `motion`, brief
#: 655 `heat`, `motor-fault` and `head-follow`.
VITALS: tuple[str, ...] = ("sight", "room-sense", "mind", "memory-pressure", "disk",
                         "motion", "heat", "motor-fault", "head-follow")

#: `mind/drives.py:75` (`LANE_OF_DRIVE`): social -> connection, restless ->
#: stimulation, competence -> growth. The order the lanes are named in, so
#: "the first moderate" is a defined line and not a dict-order accident.
LANES: tuple[str, ...] = ("connection", "stimulation", "growth")

# -- per-line caps and windows ---------------------------------------------
#: §6 line 5: "`rest.json` enabled and fresh <= 90 s". The same 90 s is the
#: groggy window after `woke_from_rest_at` (`brain/turn/gates.py:601-602`,
#: "the 90 s groggy window after a wake-from-rest").
REST_FRESH_S = 90.0
GROGGY_S = 90.0
#: §6 line 5's middle band: "heavy-lidded (depth >= 0.5)".
REST_HEAVY_DEPTH = 0.5

#: §6 line 13: `<what[:90]>`.
INTENT_CHARS = 90

#: Rule 106 (`mind-affect.md`), the canonical wrap-aware quiet hours, default
#: 23..08 -- the same window `brain/turn/gates.py:174-175` carries. §6 line 13
#: is gated "not quiet"; the knobs that can move the bounds are Part C's, so
#: the default is used here and the line is withheld inside it.
QUIET_START, QUIET_END = 23, 8

#: §6 line 4's tail, verbatim.
BODY_SUFFIX = " — worth mentioning if it feels honest to."
#: §6 line 13's tail, verbatim.
INTENT_SUFFIX = " — gently follow up if the moment fits."
#: The separator §6 writes between two items on one line (line 3).
JOIN = " · "


@dataclasses.dataclass(frozen=True)
class Ctx:
    """One turn's inputs. `state` is `state key -> decoded json`."""

    state: Mapping[str, Any]
    now: float
    soma_enabled: bool = True
    tz: str = DEFAULT_TZ
    #: BRIEF 465 (1): the inner life's pass, whose tail carries no line
    #: written for the speaking self (`SPEAKING_LINES`, the reach-out hint).
    inner: bool = False

    def row(self, key: str) -> Mapping[str, Any] | None:
        """The row at `key` when it is an object, else None."""
        value = self.state.get(key)
        return value if isinstance(value, Mapping) else None

    def raw(self, key: str) -> Any:
        return self.state.get(key)


@dataclasses.dataclass(frozen=True)
class LineSpec:
    """One line kind: what it is called, which §6 row it is, what it reads."""

    name: str
    section: str
    keys: tuple[str, ...]
    render: Callable[[Ctx], str]


# -- the lines, in §6's order ----------------------------------------------
def _mood(ctx: Ctx) -> str:
    """§6 line 1: the mood line, bare (it carries its own "Mood:" prefix).

    `mind.mood.mood_line` is rule 70's line, written by `mind.mood.tick`
    ("Mood: content, energy moderate — ..."). No freshness rule: §6 gives
    lines 1 and 2 none, and a mood that has not been re-derived for an hour is
    still the mood the robot was last in.
    """
    row = ctx.row(MOOD_KEY)
    line = _text(row.get("mood_line")) if row is not None else ""
    #: BRIEF 633 (1): THE LINE GAINS ONE CLAUSE on the state of the talk, from
    #: 632's level and its direction (`mind.engagement.talk_clause`, the one
    #: reader): he is keeping it short, ordinary (nothing), or lively. For the
    #: speaking self only; it rides the live tail, never the sealed head.
    clause = "" if ctx.inner else _talk_clause(ctx)
    if not clause:
        return line
    if not line:
        #: A sentence, never `Label: text`: a labelled line just above his
        #: `Ryan: ...` read as a transcript, and the reply copied his line.
        return clause[:1].upper() + clause[1:] + "."
    return f"{line.rstrip('.')}; {clause}."


#: BRIEF 633 (1): the row 632's level is kept in (`mind.engagement.STATE`).
ENGAGEMENT_KEY = _engagement.STATE


def _talk_clause(ctx: Ctx) -> str:
    return _engagement.talk_clause(ctx.row(ENGAGEMENT_KEY), ctx.now)


def _stance(ctx: Ctx) -> str:
    """§6 line 2: `Stance: <line>`, "non-empty".

    Rule 64: the stance line is imperative and comes off the vector's bands
    (`mind.mood.stance.line`).
    """
    row = ctx.row(MOOD_KEY)
    line = ""
    if row is not None:
        stance = row.get("stance")
        if isinstance(stance, Mapping):
            line = _text(stance.get("line"))
    return f"Stance: {line}" if line else ""


def _needs(ctx: Ctx) -> str:
    """§6 line 3: `Needs: <a · b>`, "any band `high` (all of them) else the
    first `moderate`", from `need_bands` {lane: none|moderate|high}."""
    bands: Mapping[str, Any] | None = None
    for key in NEED_KEYS:
        row = ctx.row(key)
        if row is None:
            continue
        bands = next((row[f] for f in NEED_BAND_FIELDS if isinstance(row.get(f), Mapping)), None)
        if bands is not None:
            break
    if bands is None:
        return ""
    lanes = list(LANES) + sorted(k for k in bands if k not in LANES)
    high = [lane for lane in lanes if str(bands.get(lane) or "").lower() == "high"]
    if high:
        return "Needs: " + JOIN.join(high)
    moderate = next(
        (lane for lane in lanes if str(bands.get(lane) or "").lower() == "moderate"), ""
    )
    return f"Needs: {moderate}" if moderate else ""


def _body(ctx: Ctx) -> str:
    """§6 line 4: `Body: <vital lines> — worth mentioning if it feels honest
    to.`, "knob `soma_enabled`, `soma.json` fresh <= 1500 s, >= 1 vital
    `degraded`; order sight, room-sense, mind, memory-pressure, disk".

    Rule 94: a vital's `line` exists iff it is degraded, so walking the five in
    order and keeping the lines that exist *is* the ">= 1 degraded" condition.
    The freshness reason is the 06-23 scar: "never speak a stale `degraded`
    through a dead soma-tick".
    """
    if not ctx.soma_enabled:
        return ""
    row = ctx.row(SOMA_KEY)
    if row is None:
        return ""
    seen = as_epoch(_field(row, "updated", "ts", "updated_at", "last_seen"))
    if seen is None or (ctx.now - seen) > SOMA_FRESH_S:
        return ""
    vitals = row.get("vitals")
    lines: list[str] = []
    if isinstance(vitals, Mapping):
        for name in VITALS:
            vital = vitals.get(name)
            line = _text(vital.get("line")) if isinstance(vital, Mapping) else ""
            if line:
                lines.append(line)
        for name in sorted(k for k in vitals if k not in VITALS):
            vital = vitals.get(name)
            line = _text(vital.get("line")) if isinstance(vital, Mapping) else ""
            if line:
                lines.append(line)
    text = JOIN.join(lines) or _text(row)
    return f"Body: {text}{BODY_SUFFIX}" if text else ""


def _rest(ctx: Ctx) -> str:
    """§6 line 5: "`rest.json` enabled and fresh <= 90 s; groggy wording for
    90 s after `woke_from_rest_at`; then dozing / heavy-lidded (depth >= 0.5)
    / a little drowsy (depth > 0)".

    `state.rest` is the rest gate's own row (`docs/contracts/store.md`, task 11
    Part B): `w`, `resting`, `depth`, `ts`. Rest is "a continuous scalar with
    hysteresis, not an enum" (REWRITE-PLAN 6.1) and the three bands are how §6
    says that in words. An awake robot says nothing about rest -- there is no
    fourth band -- which is also what keeps the line off the tail on the turns
    it would say nothing.

    `enabled` and `woke_from_rest_at` are not on the row today (the gate's
    snapshot carries `w`, `resting`, `depth`, `ts`, `reason`), so both are read
    if present and fail open: a row that exists is a rest gate that ran, and an
    absent wake stamp is simply no groggy window.
    """
    value = ctx.raw(REST_KEY)
    if not isinstance(value, Mapping):
        line = _text(value)
        return f"Rest: {line}" if line else ""
    if value.get("enabled") is False:
        return ""
    seen = as_epoch(_field(value, "ts", "updated_at"))
    if seen is None or (ctx.now - seen) > REST_FRESH_S:
        return ""
    woke = as_epoch(value.get("woke_from_rest_at"))
    if woke is not None and 0.0 <= (ctx.now - woke) <= GROGGY_S:
        return "Rest: just up from a doze, still a little groggy."
    resting = bool(value.get("resting"))
    depth = value.get("depth")
    depth = float(depth) if isinstance(depth, (int, float)) and not isinstance(depth, bool) \
        else (1.0 if resting else 0.0)
    if resting:
        return "Rest: dozing."
    if depth >= REST_HEAVY_DEPTH:
        return "Rest: heavy-lidded."
    if depth > 0.0:
        return "Rest: a little drowsy."
    return ""


def _taste(ctx: Ctx) -> str:
    """§6 line 7: the taste line, bare, "non-empty".

    Rule 120's precomputed line, written by `mind.taste` on every save
    ("Taste: you're drawn to ... · you're cool on ...").
    """
    row = ctx.row(TASTE_KEY)
    return _text(row.get("line")) if row is not None else ""


def _concept(ctx: Ctx) -> str:
    """§6 line 8: the concept line, bare, "non-empty" (rule 120's second
    line: "Kinds of moments you've come to feel — ...")."""
    row = ctx.row(TASTE_KEY)
    return _text(row.get("concept_line")) if row is not None else ""


#: TASK 355: a wordless rung in plain words. A spoken rung names its sentence.
BID_ACTS: dict[int, str] = {
    0: "glanced",
    1: "made a small expression",
    2: "looked over with a little gesture",
    3: "showed a feeling",
}


def _bid_who(who: Any) -> str:
    """The bid's roster key as a person: `id:Ryan` is Ryan; anything else (an
    `anon:` or `tr:` key, a diarizer tag, nobody) is not a name to print."""
    text = _text(who)
    if text.startswith("id:") and text[3:].strip():
        return text[3:].strip()
    return "the person here"


def _just_now(ctx: Ctx) -> str:
    """TASK 355: `Just now: I <act> toward <who> <N> s ago, with a note of my
    own for him: “<want>”` (728: first person; it was "you ... because you have
    been meaning to say").

    Ryan's report is the reason: he answered a glance with "what do you want?"
    and the turn had nothing but the glance. One source (`state.social.last_bid`,
    written only for a DELIVERED act with a non-empty want), a freshness rule
    (`BRAIN_SELF_LAST_BID_S`, default 600 s, read at call time), and three
    states: no line (no row, empty want, stale, or a topic 310 has cooled); the
    line (a want not yet taken up); and nothing once taken up -- the first turn
    of his inside the window renders it and its terminal stamps `taken_up`
    (`last_bid.take_up_run`), so the second exchange does not repeat it.
    """
    row = ctx.row(LAST_BID_KEY)
    if row is None or row.get("delivered") is not True or row.get("taken_up"):
        return ""
    want = _text(row.get("want"))
    at = as_epoch(row.get("at"))
    if at is None:
        return ""
    age = ctx.now - at
    if age < 0.0 or age > _last_bid.window_s():
        return ""
    #: BRIEF 367 (2): a row with no `state` is a 355 row, which kept only wants.
    state = _text(row.get("state")) or _last_bid.STATE_WANT
    #: BRIEF 556: A WORDLESS ACT OF ITS OWN IS THE TAIL SLOT'S, never this
    #: line's (`last_bid.line`, `assembly.BID_CAUSE_SLOT`): here it was 93 of
    #: the block's 130 tokens and told the model it had nothing to say. An
    #: answer to his look and a spoken rung keep this line.
    if row.get("rung") in _last_bid.SLOT_RUNGS and state in _last_bid.SLOT_STATES:
        return ""
    if state != _last_bid.STATE_WANT:
        return _just_now_wantless(row, state=state, age=age)
    if not want:
        return ""
    topic = _text(row.get("topic_key"))
    agenda = ctx.row(AGENDA_KEY)
    if topic and agenda is not None:
        from mind import cooling

        if cooling.factor(agenda, topic, now=ctx.now) < 1.0:
            return ""
    who = _bid_who(row.get("who"))
    said = _text(row.get("said"))
    rung = row.get("rung")
    if said:
        act = f"said “{said}” to {who}"
    else:
        act = f"{BID_ACTS.get(rung, 'made a bid')} toward {who}"
    #: BRIEF 728 (planning's ruling 2): FIRST PERSON, HIM IN THE THIRD. It read
    #: "Just now: you <act> ... because you have been meaning to say", which put
    #: the old frame back into every later prompt (the "Alec" line, 12-01).
    return f"Just now: I {act} {int(age)} s ago, with a note of my own for him: “{want}”"


#: BRIEF 367 (2): A CAUSE BY ITS PRODUCER, in plain words. `{why}` is the
#: producer's own text, recorded on the act; the producer's kind picks the
#: frame. A kind this table does not hold is named as itself, never guessed at.
CAUSE_PHRASES: dict[str, str] = {
    "curiosity": "“{why}” caught your attention",
    "rhythm": "the room felt out of its usual rhythm: {why}",
    "mull": "you wanted something to think about ({why})",
}

#: The fact the model may repeat. A fact, not a script: it is told it MAY.
NOTHING_TO_TELL = ("you had nothing in mind to tell {who}, and if asked you may "
                   "say exactly that")


def _just_now_wantless(row: Mapping[str, Any], *, state: str, age: float) -> str:
    """BRIEF 367 (2): the line for a delivered act with no want, from what the
    act row REALLY recorded -- its cause's kind and its own words -- and
    nothing else. Three shapes: a cause, no cause, and an answer to his look."""
    who = _bid_who(row.get("who"))
    act = BID_ACTS.get(row.get("rung"), "made a bid")
    cause = row.get("cause") if isinstance(row.get("cause"), Mapping) else {}
    why = _text(cause.get("why"))
    kind = _text(cause.get("kind"))
    secs = int(age)
    if state == _last_bid.STATE_ANSWER:
        return (f"Just now: you {act} back at {who} {secs} s ago because they "
                f"looked at you; you were answering their look and "
                + NOTHING_TO_TELL.format(who=who))
    if state == _last_bid.STATE_CAUSE and why:
        phrase = CAUSE_PHRASES.get(kind, kind.replace("_", " ") + ": {why}"
                                   if kind else "{why}")
        return (f"Just now: you {act} toward {who} {secs} s ago because "
                f"{phrase.format(why=why)}; " + NOTHING_TO_TELL.format(who=who))
    return (f"Just now: you {act} toward {who} {secs} s ago with nothing in "
            f"particular in mind; " + NOTHING_TO_TELL.format(who=who))


#: BRIEF 370 (3b): the longest finished piece carried WHOLE beneath its line.
MADE_INLINE_ENV = "BRAIN_MIND_MADE_INLINE_CHARS"
MADE_INLINE_DEFAULT = 600
#: A longer piece is carried as its opening lines and the id.
MADE_OPENING_LINES = 3
MADE_OPENING_CHARS = 240
#: The line's own prefix, which `blocks.render_self` reads to size the block.
FINISHED_PREFIX = "Today you finished:"


def made_inline_chars() -> int:
    """`BRAIN_MIND_MADE_INLINE_CHARS`, read at call time; a bad value is 600."""
    import os

    try:
        value = int(os.environ.get(MADE_INLINE_ENV) or MADE_INLINE_DEFAULT)
    except ValueError:
        return MADE_INLINE_DEFAULT
    return value if value > 0 else MADE_INLINE_DEFAULT


def _ago(seconds: float) -> str:
    minutes = int(max(0.0, seconds) // 60)
    if minutes < 1:
        return "just now"
    if minutes < 60:
        return f"{minutes} min ago"
    hours, rest = divmod(minutes, 60)
    return f"{hours} h {rest} min ago" if rest else f"{hours} h ago"


def _finished(ctx: Ctx) -> str:
    """BRIEF 370 (3b): `Today you finished: <what it set out to do>, <how long
    ago>`, with the finished thing beneath it, IN THE BRAIN'S VOICE.

    It stands while the SATISFACTION does (`mind.mood`'s `satisfaction`, at
    its own decay, above `mind.mood.EPISODE_FLOOR`) and not by a clock, so the
    accomplishment leaves the turn's context when the feeling has gone; the
    piece stays in `mind.made` and memory. A piece of at most
    `BRAIN_MIND_MADE_INLINE_CHARS` is carried whole, so asked to share it the
    robot HAS it; a longer one is its opening lines and the id the memory
    tool fetches it by (`recall_memory`, kind `made`).
    """
    from mind import mood as _mood

    row = ctx.row(MOOD_KEY)
    held = row.get(_mood.SATISFACTION_FIELD) if row is not None else None
    if not isinstance(held, Mapping):
        return ""
    if _mood.satisfaction_now(held, ctx.now) < _mood.EPISODE_FLOOR:
        return ""
    what = _text(held.get("what"))
    if not what:
        return ""
    at = as_epoch(held.get("finished_at"))
    line = f"{FINISHED_PREFIX} {what}" + (f", {_ago(ctx.now - at)}" if at else "")
    #: BRIEF 372: a research goal's line says WHERE it learned it -- the
    #: source's name or URL as `mind.goals.self_sources` bounded it, never
    #: the page it read; the text beneath is its own conclusion.
    sources = [_text(s) for s in (held.get("sources") or ()) if _text(s)]
    if sources:
        line += (", from your own reading -- you learned it from "
                 + ", ".join(sources))
    text = str(held.get("text") or "").strip()
    if not text:
        return line + "."
    pieces = [p.strip() for p in text.splitlines() if p.strip()]
    if len(text) <= made_inline_chars():
        return (line + ". This is what you made, exactly as you wrote it; if you "
                "share it, share these words and never make up others: “"
                + " / ".join(pieces) + "”")
    opening = " / ".join(pieces[:MADE_OPENING_LINES])
    if len(opening) > MADE_OPENING_CHARS:
        opening = opening[:MADE_OPENING_CHARS].rsplit(" ", 1)[0] + " …"
    ident = _text(held.get("goal_id"))
    return (line + f". It opens: “{opening}” -- the whole of it is in your "
            f"memory: recall_memory with kind made and query {ident}; read it "
            "there before you share it, and never make up the rest.")


#: BRIEF 449 (4): `mind.curiosity`'s render row, which counts the last day's
#: resolutions pursued apart from those the night closed.
CURIOSITY_KEY = "mind.curiosity"
SETTLED_PREFIX = "Questions settled in the last day:"


def _settled(ctx: Ctx) -> str:
    """BRIEF 449 (4): `Questions settled in the last day: N I pursued (looked,
    searched or asked), M closed by the nightly review.` Absent when both are 0."""
    row = ctx.row(CURIOSITY_KEY)
    if row is None:
        return ""
    pursued = row.get("resolved_pursued")
    nightly = row.get("resolved_nightly")
    pursued = pursued if isinstance(pursued, int) and not isinstance(pursued, bool) else 0
    nightly = nightly if isinstance(nightly, int) and not isinstance(nightly, bool) else 0
    if pursued <= 0 and nightly <= 0:
        return ""
    return (f"{SETTLED_PREFIX} {pursued} I pursued (looked, searched or asked), "
            f"{nightly} closed by the nightly review.")


def _goal(ctx: Ctx) -> str:
    """§6 line 11, the goal line: `Working toward: <title> (next: <step>)`.

    **TASK 324 GIVES THIS LINE ITS WRITER.** Task 77 Part B removed it because a
    `self.*` bench fixture row was its only source, and said what it would take
    to come back: "task 15, plus Part C's reach-out gate. Nothing has ever
    written `proactivity.reach_out`, which this module's own `_goal` docstring
    already said." Half of that has arrived and half has not, so:

    * the LINE is `mind.goals.goal_line`, written by `mind/goals.py`'s one save
      path from the focus goal (s12's Focus rule, "explicit id, else the most
      recently progressed active goal"). It is a real writer, it is rewritten by
      every pass and by every live progress, and it carries no fixture;
    * §6's SUFFIX (" — a good moment to share/ask if it fits") was withheld
      until BRIEF 454, because it was gated on a reach-out budget nothing wrote,
      and `prompts/AGENTS.md`'s one licence to raise a want was this suffix.
      `mind.reach_out` is the budget's writer now, and the suffix renders when
      and only when `reach_out.hint` holds on this turn's rows: a known person
      present on a fresh room row, a bright mood, no live told-silent damper,
      not the quiet hours, and what it said lately weighing under
      `reach_out.HINT_PRESSURE` (477: the gate's decayed term, never a count).
      While it holds, the line is rendered even when the sealed prelude
      carries it (404's one owner yields to the hint: the hint has to sit on
      a Self line to be read at all).

    NO FRESHNESS WINDOW, which is §6's own reading for this line (it gives one
    only to lines 4, 5, 6 and 10). A goal is a standing thing: the row is
    rewritten nightly and on every progress, and "what I am working toward" does
    not go stale in a day the way a degraded vital or a doze does. The 77 Part B
    rule it has to satisfy is that the brain verified it -- and this row's writer
    is the faculty, every night, not a bench run seventeen days ago.

    §6 line 12 (the question on your mind) still has no writer and still shares
    this line's gate; when it arrives it takes a slot beside this one.
    """
    row = ctx.row(GOALS_KEY)
    #: BRIEF 480 (2): the placeholder step a pre-480 row stored is never shown.
    line = _goals.bare_line(_text(row.get("goal_line"))) if row is not None else ""
    #: BRIEF 404: ONE OWNER. The prelude's `## On my mind` renders the focus
    #: goal with its next step; when the SEALED prelude carries this same line
    #: the turn would show it twice, so the Self block drops its copy. A goal
    #: that moved since the seal is not in the prelude, and this line carries
    #: it until the next re-seal does.
    if not line:
        return ""
    #: **BRIEF 500 (3): THE GOAL'S TEXT REACHES A REPLY ONLY WHEN THE TURN IS
    #: ON ITS SUBJECT.** Step 0: with the focus goal's sleeve question on this
    #: line (and, until 500, in the sealed `## On my mind`), replies to a
    #: curiosity about his forehead and to a musing about boredom both turned
    #: to his sleeves. A turn whose words share none with the goal's title and
    #: subject (`mind.subject.turn_on`; BRIEF 508: the one matcher's turn
    #: mode, with the lexicon of the two rows this block already holds) is
    #: rendered without it; an inner-life
    #: pass (the robot's own work on its goals) and a caller that named no
    #: turn keep it.
    turn = ctx.raw(TURN_TEXT_KEY)
    if isinstance(turn, str) and not ctx.inner and row is not None:
        focus = _goals.focus_goal(row) or {}
        #: BRIEF 508: without a focus goal the line's own frame ("Working
        #: toward:") is no part of its subject.
        names = ([str(focus.get("title") or ""), str(focus.get("subject") or "")]
                 if focus else [line.removeprefix(GOAL_LINE_FRAME)])
        lex = _subject.lexicon_from(row, ctx.row(INTERESTS_KEY))
        if not _subject.turn_on(turn, *names, lexicon=lex):
            return ""
    #: BRIEF 465 (1): the hint invites a word to him; a pass speaks to nobody.
    hint = (False if ctx.inner else
            _reach_out.hint(ctx.state, now=ctx.now, room_fresh_s=ROOM_FRESH_S, tz=ctx.tz))
    #: BRIEF 451 (6): the step taken today on the focus goal, if any, rendered
    #: from the row at read time (the stored line is bare). Like the hint, it
    #: is news the sealed prelude cannot carry, so the line renders with it.
    today = _goals.step_today_clause(row, now=ctx.now, tz=ctx.tz)
    carried = ctx.raw(PRELUDE_TEXT_KEY)
    if not hint and not today and isinstance(carried, str) \
            and " ".join(carried.split()).find(line) >= 0:
        return ""
    return _reach_out.suffixed(line + today, hint)


def _intent(ctx: Ctx) -> str:
    """§6 line 13: `Holding an intent: <who> said they'd <what[:90]> (<when>)
    — gently follow up if the moment fits.`, "not quiet; oldest `open` + `due`
    durable intent", one.

    The row is `mind.route_intents_durable` (rule 147; no count cuts it since
    590): `{intents:
    [{ts, date, speaker, text, intent, when_hint, status}]}`. "Due" is not
    evaluated here -- `when_hint` is a phrase, not a timestamp, and deciding
    that a deferred commitment has come due is the route's job, not the
    block's -- so the oldest `open` intent is the one carried.
    """
    if _quiet(ctx.now, ctx.tz):
        return ""
    row = ctx.row(DURABLE_INTENT_KEY)
    intents = row.get(DURABLE_INTENT_MEMBER) if row is not None else None
    if isinstance(intents, Sequence) and not isinstance(intents, str):
        rows = [
            item for item in intents
            if isinstance(item, Mapping) and str(item.get("status") or "open") == "open"
        ]
        rows.sort(key=lambda item: as_epoch(item.get("ts")) or 0.0)
        if rows:
            item = rows[0]
            who = _text(item.get("speaker")) or "someone"
            what = _text(item.get("intent")) or _text(item.get("text"))
            if what:
                when = _text(item.get("when_hint"))
                when = f" ({when})" if when else ""
                return (f"Holding an intent: {who} said they'd "
                        f"{what[:INTENT_CHARS]}{when}{INTENT_SUFFIX}")
    return ""


#: BRIEF 678 -> 678b: the intentions row, whose briefing task this block reads.
INTENTIONS_KEY = _intentions.STATE
#: BRIEF 678: the line's prefix; `blocks.render_self` carries it whole.
BRIEFING_DUE_PREFIX = "Morning briefing:"
BRIEFING_DUE_LINE = (
    BRIEFING_DUE_PREFIX + " today's came in{at} and he has not had it yet: it is on your "
    "list for him. If this is his good morning to you, answer it and go straight on into "
    "the briefing: call briefing_read and read it to him. If he asks for it, or whether "
    "you have anything for him, it is this: read it.")
#: BRIEF 960 (3): after it was spoken to him, the reply's context says so and
#: when, so "didn't you read it?" is answered from the record.
BRIEFING_GIVEN_LINE = (
    BRIEFING_DUE_PREFIX + " you gave him today's briefing at {at}, read out to him: it "
    "is given. Do not offer it again; if he asks, say when you gave it.")


def _hhmm(epoch_s: Any, tz: str) -> str:
    try:
        return _dt.datetime.fromtimestamp(float(epoch_s), ZoneInfo(tz)).strftime("%H:%M")
    except Exception:  # noqa: BLE001 - a bad zone is not a lost line
        return "?"


def _briefing_due(ctx: Ctx) -> str:
    """BRIEF 678 (2)-(4), 678b: today's briefing task is due and he has not
    had it: it rides his good morning, it is what he means by "anything for
    me". High in the order and
    carried whole (`render_self`), because on 11-25 he asked and was told
    there was nothing while the summary sat fresh in the store. ONE reader:
    `intentions.briefing_due`, off the row in hand."""
    row = ctx.row(INTENTIONS_KEY)
    if row is None:
        return ""
    day = _intentions.briefing_due(row, now=ctx.now)
    #: BRIEF 960 (2)-(4): the ONE mark. Given whole today: the reply says
    #: when, and offers nothing; a part given: only the rest is offered.
    given = day.get("given")
    task = _intentions.briefing_row(row) or {}
    if isinstance(given, Mapping) and given.get("at"):
        if given.get("whole") and not day["due"]:
            return BRIEFING_GIVEN_LINE.format(at=_hhmm(given["at"], ctx.tz))
        if day["due"] and given.get("rest"):
            note = _intentions.briefing_rest_note(given, task)
            return f"{BRIEFING_DUE_PREFIX} {note[:1].upper()}{note[1:]}"
    if not day["due"]:
        return ""
    at = ""
    if day.get("since"):
        try:
            at = " at " + _dt.datetime.fromtimestamp(
                float(day["since"]), ZoneInfo(ctx.tz)).strftime("%H:%M")
        except Exception:  # noqa: BLE001 - a bad zone is not a lost line
            at = ""
    return BRIEFING_DUE_LINE.format(at=at)


def _briefing(ctx: Ctx) -> str:
    """TASK 170 STEP 2: one sentence, and it is a STATE the model can read.

    Three states, none of them an apology (the brief's own word):

    * **no row at all** -- nothing here. Today's "no sources configured"
      sentence is the INTEGRATION's line, written by the probe and rendered
      by `integration_lines` below, and printing a second one would say the
      same absence twice.
    * **fresh** -- "The news briefing was fetched at HH:MM: N stories, ask me
      for them." The tool exists on this turn, so the sentence tells the model
      that asking is possible, which is what stops it improvising (the
      2026-06-21 failure: the resident hunted cache files by hand because the
      absence read as an error).
    * **stale or `no_news`** -- "No news today: <reason>." A fact, and the
      reason is the job's own word (`no cache`, `no items`, `stale`, `held`),
      never an error string with a traceback in it.

    The freshness test is NOT repeated here: `summary_state` owns it, and a
    fourth reader of the same row is the fault brief 171 is about.
    """
    row = ctx.raw(BRIEFING_KEY)
    if not isinstance(row, Mapping):
        return ""
    #: BRIEF 678: the due line above says it; the same news twice is budget.
    if not ctx.inner and _briefing_due(ctx):
        return ""
    from ..integrations.briefing import summary_state

    #: `summary_state` reads the store; here the row is already in hand, so it
    #: is handed a one-row stand-in rather than the store the block does not
    #: have. The parse, the freshness window and the `no_news` rule are the
    #: ones the tool uses, which is the whole point of going through it.
    class _OneRow:
        @staticmethod
        def get(_table: str, _key: str) -> Mapping[str, Any]:
            return {"json": row}

    when = _dt.datetime.fromtimestamp(ctx.now, _dt.UTC)
    state = summary_state(_OneRow, now=when)
    if not state["present"]:
        return ""
    if state["fresh"]:
        local = ""
        stamp = as_epoch(state["at"])
        if stamp is not None:
            try:
                local = _dt.datetime.fromtimestamp(stamp, ZoneInfo(ctx.tz)).strftime("%H:%M")
            except Exception:  # noqa: BLE001 - a bad zone is not a lost line
                local = ""
        at = f" at {local}" if local else ""
        n = len(state["stories"])
        return (f"Briefing: the news briefing was fetched{at}: "
                f"{n} {'story' if n == 1 else 'stories'}, ask me for them.")
    reason = state["reason"] or ("stale" if state["present"] else "")
    return f"Briefing: no news today: {reason}." if reason else "Briefing: no news today."


#: BRIEF 392 (2): THE RECORD THE ROBOT CITES. `mind.people.<name>` is stamped
#: from `person.enter`/`person.leave` as they happen (`mind.people.note_seen`),
#: and this line renders it for each known person in the room, so "when did
#: you last see me" is READ and not invented (11-07: "last Saturday ... my
#: daily notes", with nothing in the context naming a date). For a person in
#: the room the useful sighting is the one BEFORE this visit. A person with no
#: live sighting gets no line: a nightly date is not a time and is not claimed.
PEOPLE_KEY = "mind.people"
ROOM_KEY = "room_now"
LAST_SEEN_PEOPLE = 3


def _day_word(ts: float, now: float, tz: str) -> str:
    zone = ZoneInfo(tz)
    then = _dt.datetime.fromtimestamp(ts, zone)
    days = (_dt.datetime.fromtimestamp(now, zone).date() - then.date()).days
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    if days < 7:
        return then.strftime("%A")
    return then.strftime("%B ") + str(then.day)


def _present_names(ctx: Ctx) -> list[str]:
    """Named people on a FRESH room row's roster, as written (`Ryan`)."""
    room = ctx.row(ROOM_KEY)
    stamp = as_epoch((room or {}).get("ts"))
    #: BRIEF 745: room-sense's bound, not 360 s -- past it the row is unknown.
    if room is None or not stamp or ctx.now - stamp > ROOM_UNKNOWN_AFTER_S:
        return []
    names: list[str] = []
    for entry in room.get("roster") or ():
        if not isinstance(entry, Mapping):
            continue
        name = _text(entry.get("identity"))
        if name and name not in names:
            names.append(name)
    return names


def _last_seen(ctx: Ctx) -> str:
    people = (ctx.row(PEOPLE_KEY) or {}).get("people")
    if not isinstance(people, Mapping):
        return ""
    from mind.people import resolve_key

    parts: list[str] = []
    for name in _present_names(ctx)[:LAST_SEEN_PEOPLE]:
        #: BRIEF 584: the room's name to its record by the one resolution.
        record = people.get(resolve_key(people, name) or "")
        if not isinstance(record, Mapping):
            continue
        before = as_epoch(record.get("before_visit_ts"))
        since = as_epoch(record.get("visit_since_ts"))
        if not before or not since:
            continue
        zone = ZoneInfo(ctx.tz)
        at = _dt.datetime.fromtimestamp(before, zone).strftime("%H:%M")
        back = _dt.datetime.fromtimestamp(since, zone).strftime("%H:%M")
        hours = max(0, int(round((since - before) / 3600.0)))
        parts.append(f"you last saw {name} {_day_word(before, ctx.now, ctx.tz)} {at}, "
                     f"before this visit (back {back}, {hours} "
                     f"hour{'s' if hours != 1 else ''} away)")
    if not parts:
        return ""
    text = "; ".join(parts)
    return "Seen: " + text[0].upper() + text[1:] + "."


def _interests(ctx: Ctx) -> str:
    """BRIEF 450 (5): `Interests: a, b, c`, the top three by charge.

    The line is `mind.interests.line`, rendered by the engine's one save path
    (`interests.render_line`). No row, or no active interest, renders nothing:
    "none when empty". No freshness window, for the goal line's reason: an
    interest is a standing thing and the row is rewritten every night.
    """
    row = ctx.row(INTERESTS_KEY)
    return _text(row.get("line")) if row is not None else ""


#: BRIEF 713 (3): the belief faculty's row.
BELIEF_KEY = _belief.STATE


def _room_now(ctx: Ctx) -> str | None:
    """Someone here, the room empty, or None when the room row is not fresh."""
    room = ctx.row(ROOM_KEY)
    stamp = as_epoch((room or {}).get("ts"))
    if room is None or not stamp or ctx.now - stamp > ROOM_UNKNOWN_AFTER_S \
            or room.get("camera_ok") is False:
        return None
    try:
        people = float(room.get("people") or 0) + float(room.get("n_present") or 0)
    except (TypeError, ValueError):
        return None
    return _belief.HERE if people > 0 else _belief.EMPTY


def _belief_line(ctx: Ctx) -> str:
    """BRIEF 713 (3): one belief whose situation is present now, in the
    robot's words, marked as what it thinks and never stated as fact
    (`mind.belief.self_line`, the one owner of the wording)."""
    return _belief.self_line(ctx.row(BELIEF_KEY), now=ctx.now, room=_room_now(ctx),
                             tz=ctx.tz)


#: BRIEF 456 (4): the night's note, `mind.correspond`'s one state row.
CORRESPOND_KEY = _correspond.STORE_KEY


def _overnight(ctx: Ctx) -> str:
    """BRIEF 456 (4): `Overnight: <n> things; the note is on my agenda.`

    Rendered on HIS FIRST VISIT after the note was written -- he is on a fresh
    room row, his current visit began after the note's `until`, and the
    sighting before that visit did not -- and only while the note's item is
    still on the agenda, inside its shelf and not raised since the note was
    made. Raised or expired, the line is gone. Every input is a row
    `LiveBlockSource` already read: the note, the agenda and the people record.
    """
    note = ctx.row(CORRESPOND_KEY)
    agenda = ctx.row(AGENDA_KEY)
    if note is None or agenda is None:
        return ""
    try:
        things = int(note.get("things") or 0)
    except (TypeError, ValueError):
        return ""
    ident = _text(note.get("item"))
    until = as_epoch(note.get("until"))
    if things <= 0 or not ident or not until:
        return ""
    row = next((r for r in agenda.get("items") or ()
                if isinstance(r, Mapping) and r.get("id") == ident), None)
    if row is None:
        return ""
    created = as_epoch(row.get("created_ts"))
    try:
        shelf = float(row.get("shelf_life_s") or 0.0)
    except (TypeError, ValueError):
        return ""
    if not created or ctx.now - created >= shelf:
        return ""
    #: Raised: the agenda's own same-day mark, a local date, on or after the
    #: local date of the note. ISO dates compare as strings.
    raised = (agenda.get("raised") or {}).get(ident)
    made = _dt.datetime.fromtimestamp(until, ZoneInfo(ctx.tz)).date().isoformat()
    if isinstance(raised, str) and raised >= made:
        return ""
    people = (ctx.row(PEOPLE_KEY) or {}).get("people")
    if not isinstance(people, Mapping):
        return ""
    from mind.common import slug

    if _correspond.PERSON not in {slug(name) for name in _present_names(ctx)}:
        return ""
    record = people.get(_correspond.PERSON)
    if not isinstance(record, Mapping):
        return ""
    since = as_epoch(record.get("visit_since_ts"))
    before = as_epoch(record.get("before_visit_ts"))
    if not since or since <= until or (before and before > until):
        return ""
    return (f"Overnight: {things} thing{'s' if things != 1 else ''}; "
            "the note is on my agenda.")


#: The order is §6's, top to bottom, and it is a priority order: the budget in
#: `blocks.render_self` drops whole lines from the end
#: (`docs/rules/brain-core.md` section 8's port note, D13).
LINES: tuple[LineSpec, ...] = (
    LineSpec("mood", "§6 line 1", (MOOD_KEY, ENGAGEMENT_KEY), _mood),
    LineSpec("stance", "§6 line 2", (MOOD_KEY,), _stance),
    #: TASK 355: right after the mood and stance, because the order is a
    #: PRIORITY order (`_cap_lines` drops from the end) and this is the one line
    #: about what the robot did seconds ago -- the line his "what do you want?"
    #: is about. It lives at most `BRAIN_SELF_LAST_BID_S` and renders once
    #: taken up, so it costs the budget only while it is the point.
    LineSpec("just_now", "task 355", (LAST_BID_KEY, AGENDA_KEY), _just_now),
    #: BRIEF 678: what he is owed this morning, right after what it just did
    #: (the offer's answer reads both), and carried whole by `render_self`.
    LineSpec("briefing_due", "brief 678", (INTENTIONS_KEY,), _briefing_due),
    #: BRIEF 370 (3b): what it finished, high in the PRIORITY order so the
    #: piece is the last thing the budget would drop; `render_self` widens
    #: the block's budget by the line's own size while it stands.
    LineSpec("finished", "brief 370", (MOOD_KEY,), _finished),
    LineSpec("needs", "§6 line 3", NEED_KEYS, _needs),
    LineSpec("body", "§6 line 4", (SOMA_KEY,), _body),
    LineSpec("rest", "§6 line 5", (REST_KEY,), _rest),
    LineSpec("taste", "§6 line 7", (TASTE_KEY,), _taste),
    LineSpec("concept", "§6 line 8", (TASTE_KEY,), _concept),
    #: TASK 324: §6's own position for the goal line, between the concept line
    #: and `Holding an intent:`. The order is a PRIORITY order (`_cap_lines`
    #: drops from the end), so putting it here rather than appending it says
    #: that what the robot is working toward outranks a commitment it is
    #: tracking for someone else -- which is §6's ordering, not a new one.
    LineSpec("goal", "§6 line 11", (GOALS_KEY, MOOD_KEY, "mind.route", ROOM_KEY,
                                    _reach_out.STATE), _goal),
    #: BRIEF 450: right after the goal line -- what the robot is drawn to
    #: beside what it is working toward, and above a commitment it is
    #: tracking for someone else (`_cap_lines` drops from the end).
    LineSpec("interests", "brief 450", (INTERESTS_KEY,), _interests),
    LineSpec("settled", "brief 449", (CURIOSITY_KEY,), _settled),
    #: BRIEF 713 (3): what it thinks of the situation it is in, below what
    #: it works toward and is drawn to (`_cap_lines` drops from the end).
    LineSpec("belief", "brief 713", (BELIEF_KEY, ROOM_KEY), _belief_line),
    LineSpec("intent", "§6 line 13", (DURABLE_INTENT_KEY,), _intent),
    #: BRIEF 392: above the briefing, so the budget drops the news first.
    LineSpec("last_seen", "brief 392", (PEOPLE_KEY, ROOM_KEY), _last_seen),
    #: BRIEF 456 (4): beside the Seen line, whose visit it is read from, and
    #: above the briefing, so the budget drops the news first.
    LineSpec("overnight", "brief 456", (CORRESPOND_KEY, AGENDA_KEY, PEOPLE_KEY,
                                        ROOM_KEY), _overnight),
    LineSpec("briefing", "task 170 step 2", (BRIEFING_KEY,), _briefing),
)


#: BRIEF 465 (1), decision 178: the lines written for the SPEAKING self -- what
#: it just said to him, when it last saw him, the night's news for his visit.
#: An inner-life pass renders none of them: each invites a greeting or a reply,
#: and the pass at 15:54:40Z wrote "Hey Ryan." The goal line stays, its hint
#: does not (`_goal`).
SPEAKING_LINES = frozenset({"just_now", "last_seen", "overnight", "briefing_due"})


def compose(state: Mapping[str, Any], *, now: float, soma_enabled: bool = True,
            tz: str = DEFAULT_TZ, inner: bool = False) -> list[str]:
    """The Self block's lines, in §6's order, before the budget.

    One pass over the rows `LiveBlockSource` already read for this turn, so
    the block is composed once per turn and reads nothing itself. A line whose
    renderer raises contributes nothing and the rest of the block still
    renders: a bad row in one engine's state must not cost the turn its self.
    """
    ctx = Ctx(state=state, now=now, soma_enabled=soma_enabled, tz=tz, inner=inner)
    lines: list[str] = []
    for spec in LINES:
        if inner and spec.name in SPEAKING_LINES:
            continue
        try:
            text = spec.render(ctx)
        except Exception:  # noqa: BLE001 - one bad row is not a lost turn
            _LOG.debug("self block: %s could not be rendered", spec.name, exc_info=True)
            continue
        if text and text.strip():
            lines.append(" ".join(text.split()))
    lines += integration_lines(state)
    return lines


def one_line(name: str, state: Mapping[str, Any], *, now: float,
             tz: str = DEFAULT_TZ) -> str:
    """BRIEF 865: ONE of the Self block's lines by its spec name, rendered by
    the same renderer `compose` uses (an inner pass's), or "". For a caller
    that carries one line of how the robot is (the position calls' rest
    line), never a second spelling of it. Never raises."""
    spec = next((s for s in LINES if s.name == name), None)
    if spec is None:
        return ""
    try:
        text = spec.render(Ctx(state=state, now=now, tz=tz, inner=True))
    except Exception:  # noqa: BLE001 - one bad row is no line
        return ""
    return " ".join(str(text or "").split())


def integration_lines(state: Mapping[str, Any]) -> list[str]:
    """Task 12 Part D: one line per **unreachable** integration, appended
    after §6's order.

    `docs/rules/brain-core.md` section 8 fixes the order above and this is a
    new kind of line, so it takes the lowest priority and the budget drops it
    first. The wording is not here: each row carries the sentence the
    integration that owns it wrote ("Music control is unavailable ..."), which
    is what turns `REWRITE-PLAN.md:497-498` into text -- "The model sees 'music
    control unavailable' as a FACT, not an error." A reachable integration says
    nothing, and one that has never been probed (`reachable` absent) says
    nothing either: the brain does not claim the music is down before it has
    looked.

    The three `INTEGRATION_LINES` names come first, in that order, then every
    other `integration.*` key the caller handed in, sorted -- so a source with
    more rows than `SELF_LINES` names still gets its line.
    """
    named = [key for key, _ in INTEGRATION_LINES]
    keys = named + sorted(
        key for key in state
        if key.startswith(INTEGRATION_PREFIX) and key not in set(named)
    )
    lines: list[str] = []
    for key in keys:
        value = state.get(key)
        if not isinstance(value, Mapping) or value.get("reachable") is not False:
            continue
        line = _text(value.get("line")) or f"{_text(value.get('name')) or key} is unavailable"
        if line:
            lines.append(line)
    return lines


# -- helpers ----------------------------------------------------------------
def _field(value: Any, *names: str) -> Any:
    if isinstance(value, Mapping):
        for name in names:
            if value.get(name) is not None:
                return value[name]
    return None


def _quiet(now: float, tz: str = DEFAULT_TZ) -> bool:
    """Rule 106's canonical wrap-aware quiet hours, defaults 23..08.

    The reason the wrap form is written out rather than the short one:
    commit `1ebc791` (2026-06-22), "some used the wrap-only form (TRUE 24/7
    for a same-day window like 1-7 -> silently zeroed the social/restless
    drives)".
    """
    try:
        hour = _dt.datetime.fromtimestamp(now, ZoneInfo(tz)).hour
    except Exception:  # noqa: BLE001 - a bad tz name must not cost the line
        hour = _dt.datetime.fromtimestamp(now).hour
    if QUIET_START == QUIET_END:
        return False
    if QUIET_START < QUIET_END:
        return QUIET_START <= hour < QUIET_END
    return hour >= QUIET_START or hour < QUIET_END
