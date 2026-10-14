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

from mind.common import append_ledger, read_state, write_state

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
#: What every row, moment and curiosity this faculty writes is tagged with, so
#: becoming can tell its notes from the lived ground (personality.md 7.3) and
#: a census can find them.
SOURCE = "inner_life"
#: The four tags this faculty's moments carry, as `mind.residents` declares
#: them -- imported, never typed here, because that module is where the
#: nightly pass's firewall reads them (`REFLECTIVE_SOURCES`).
MOMENT_SOURCES = (SOURCE, f"{SOURCE}_reflect", f"{SOURCE}_remember", f"{SOURCE}_goal")

TRIGGER_ENDED = "conversation_ended"
TRIGGER_SCENE = "scene_change"
TRIGGER_BRIEFING = "briefing"
TRIGGER_QUIET = "quiet_pressure"
#: The order is the PRIORITY order when two are due in one tick, and it is
#: deliberate: what just happened in the room outranks what it read, which
#: outranks having nothing to do.
TRIGGERS = (TRIGGER_ENDED, TRIGGER_SCENE, TRIGGER_BRIEFING, TRIGGER_QUIET)

#: How often the tick asks whether a trigger is due. Not a cadence for passes:
#: six passes an hour is the cap and the triggers are what spend it.
POLL_S = 60

#: **120 s SINCE HIS LAST TURN** (brief 181 step 1). The pass is a model call
#: on the engine his next turn will use, and his turn's TTFT pays about 1,230
#: ms for landing inside another request (results 106). Two minutes is the
#: scene's own `ENDED_QUIET_S` order of magnitude, long enough that a pass is
#: not competing with a conversation that is merely pausing.
MIN_SINCE_HIS_TURN_S = 120.0

#: THE BACKSTOPS, NOT THE CADENCE (brief 181 step 4). Six passes an hour is
#: one per ten minutes at the very worst, which is the rate a busy evening of
#: arrivals and activity changes could otherwise reach; the triggers are
#: expected to spend two or three. Eight agenda items a day because the agenda
#: caps at 24 (`agenda.CAP`) and one faculty filling a third of it in a day is
#: already more than the moment can raise.
PASSES_PER_HOUR = 6
PASS_WINDOW_S = 3600.0
IDEAS_PER_DAY = 8
IDEA_WINDOW_S = 86400.0

#: The quiet trigger's two terms. The stimulation lane's level above a floor,
#: and no pass for half an hour -- so a quiet house produces a pass at most
#: twice an hour and only while the robot is actually restless.
QUIET_FLOOR = 0.6
QUIET_MIN_GAP_S = 1800.0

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
    "not claim it. If there is nothing worth writing, write nothing."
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
    restless: float = 0.0
    last_pass_at: float | None = None
    #: Seconds since HIS last turn, or None when he has never spoken on this
    #: store. **FILLED, and that is not a formality**: a field a reading
    #: never writes is a guard that can never fire, which is the shape of
    #: every blind instrument in this repo's record.
    since_his_turn_s: float | None = None


@dataclass(frozen=True)
class Trigger:
    kind: str
    why: str
    observation: str
    cursor: dict[str, Any] = field(default_factory=dict)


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
    if r.scene_ended and r.scene_ts:
        if str(cursor.get("ended_ts") or "") < r.scene_ts:
            return Trigger(
                TRIGGER_ENDED,
                "the conversation ended",
                "The conversation just ended. Think about what was said.",
                {"ended_ts": r.scene_ts},
            )
    if r.newest_object_id is not None:
        if int(cursor.get("object_id") or 0) < r.newest_object_id:
            return Trigger(
                TRIGGER_SCENE,
                "something new is in the room",
                "Something new is in the room. Look, and think about what you see.",
                {"object_id": r.newest_object_id},
            )
    if r.briefing_at and str(cursor.get("briefing_at") or "") < r.briefing_at:
        return Trigger(
            TRIGGER_BRIEFING,
            "the briefing filled",
            "The briefing has new items. Read them for anything worth thinking about.",
            {"briefing_at": r.briefing_at},
        )
    if r.restless >= QUIET_FLOOR:
        last = r.last_pass_at
        if last is None or (now - last) >= QUIET_MIN_GAP_S:
            return Trigger(
                TRIGGER_QUIET,
                f"restless {r.restless:.2f} and quiet",
                "It is quiet. Pick one of your open questions and find something out.",
                {},
            )
    return None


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
        newest_object_id=_newest_object_id(store),
        briefing_at=str(summary.get("fetched_at") or summary.get("at") or ""),
        restless=_float(levels.get("restless")) or 0.0,
        last_pass_at=last_pass_at(store, now=now),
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


def _rows_since(store: Any, cutoff: float, *, limit: int = 500) -> list[dict[str, Any]]:
    """This faculty's own ledger rows newer than `cutoff`, newest first.

    **AGED BY THE PAYLOAD'S OWN `at`, NOT THE `ledger.ts` COLUMN**, which is
    `l4.used_this_hour`'s lesson and its clock-domain crossing: the column is
    stamped by the STORE when the row lands, and the window is computed from
    the clock this job was given. In production they agree to the millisecond
    and under any injected clock they differ by the whole offset, which is why
    a cap read off the column cannot be tested at all.
    """
    found = store._conn.execute(
        "SELECT json FROM ledger WHERE source = ? "
        "AND json_extract(json, '$.event') = ? ORDER BY id DESC LIMIT ?",
        (LEDGER_SOURCE, LEDGER_EVENT, int(limit)),
    ).fetchall()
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
        out.append(payload)
    return out


def passes_this_hour(store: Any, *, now: float) -> int:
    """How many passes this faculty has made in the window, BY QUERY.

    **FAILS CLOSED**: an unreadable ledger returns the cap, which refuses this
    pass and costs one thought. Returning 0 would uncap the faculty for as
    long as the ledger stayed unreadable, which is the direction a budget must
    never fail in (`l4.used_this_hour`, verbatim reasoning).
    """
    try:
        return len(_rows_since(store, now - PASS_WINDOW_S))
    except Exception:  # noqa: BLE001
        log.warning("inner_life: the pass cap could not be read", exc_info=True)
        return PASSES_PER_HOUR


def ideas_today(store: Any, *, now: float) -> int:
    """Agenda items this faculty has raised in 24 h, BY QUERY. Fails closed."""
    try:
        return sum(
            int((row.get("effects") or {}).get("IDEA") or 0)
            for row in _rows_since(store, now - IDEA_WINDOW_S)
        )
    except Exception:  # noqa: BLE001
        log.warning("inner_life: the idea cap could not be read", exc_info=True)
        return IDEAS_PER_DAY


def last_pass_at(store: Any, *, now: float) -> float | None:
    """When this faculty last ran, from its own rows. None if never."""
    try:
        rows = _rows_since(store, now - IDEA_WINDOW_S, limit=1)
    except Exception:  # noqa: BLE001
        return None
    return _float(rows[0].get("at")) if rows else None


# -------------------------------------------------------------- the effects


def apply_effects(store: Any, effects: list[dict[str, Any]], *, now: float,
                  ideas_left: int) -> dict[str, int]:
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
    from mind.agenda import MOMENTS, Item, add, load, save
    from mind.mood import EMOTION_TAGS

    counts: dict[str, int] = {k: 0 for k in deliver.INNER_LIFE_KINDS}
    counts["dropped"] = 0
    agenda_state = None
    for effect in effects:
        kind = str(effect.get("kind"))
        text = str(effect.get("text") or "")
        if kind == "FEEL":
            tag = str(effect.get("tag") or "")
            if tag not in EMOTION_TAGS:
                log.info("inner_life: FEEL %r is not an emotion tag", tag)
                counts["dropped"] += 1
                continue
            if not route_effects.apply_emotion(
                store, tag, float(effect.get("intensity") or 0.0),
                now=now, nuance=text, source=SOURCE,
            ):
                counts["dropped"] += 1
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
                counts["dropped"] += 1
                continue
        elif kind == "IDEA":
            moment = str(effect.get("best_moment") or "")
            if moment not in MOMENTS:
                log.info("inner_life: IDEA moment %r is not one of %s", moment, MOMENTS)
                counts["dropped"] += 1
                continue
            if counts["IDEA"] >= ideas_left:
                log.info("inner_life: the day's idea budget is spent")
                counts["dropped"] += 1
                continue
            if agenda_state is None:
                agenda_state = load(store)
            agenda_state = add(
                agenda_state,
                Item(subject=str(effect.get("subject") or ""), origin=SOURCE,
                     best_moment=moment, shelf_life_s=IDEA_SHELF_LIFE_S,
                     why="the inner life thought of it"),
                now=now,
            )
        elif kind == "RESOLVE":
            if not _resolve_curiosity(store, effect, now=now):
                counts["dropped"] += 1
                continue
        elif kind == "GOAL":
            route_effects.mark_moment(
                store, f"goal {effect.get('id')} done", now=now,
                source=f"{SOURCE}_goal", significance="normal",
            )
        else:
            counts["dropped"] += 1
            continue
        counts[kind] = counts.get(kind, 0) + 1
    if agenda_state is not None:
        save(store, agenda_state)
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

    # -- the guards -------------------------------------------------------

    def _blocked(self, readings: Readings) -> str:
        """Why this tick may not take a pass, or ''. Brief 181 step 1."""
        if getattr(self.mind, "engine", None) is None:
            return "no engine"
        if self.mind._asleep():
            return "resting"
        hold = getattr(self.mind, "_hold", None)
        if hold is not None and getattr(hold, "admission", None) and hold.admission():
            return "a run is in flight"
        #: THE YIELD RULE (`BRAIN_MIND_YIELD`, 6.1: "ambient consumers yield
        #: while the robot is speaking"). Two different holds and both are
        #: asked: `admission` is a run ALIVE on his session, `held()` is the
        #: robot SPEAKING. A faculty that asked only one would think through
        #: the end of its own sentence.
        if getattr(self.mind, "held", None) and self.mind.held():
            hold.note_held(JOB)
            return "held"
        since = readings.since_his_turn_s
        if since is not None and since < MIN_SINCE_HIS_TURN_S:
            return f"{since:.0f}s since his last turn"
        return ""

    async def run(self) -> dict[str, Any]:
        """One tick. Almost always: no trigger, no row, no model call."""
        now = self.now()
        store = self.store
        readings = take_readings(store, now)
        cursor = read_state(store, STATE) or {}
        trigger = choose_trigger(readings, dict(cursor.get("seen") or {}), now=now)
        if trigger is None:
            return {"skipped": "no trigger"}
        blocked = self._blocked(readings)
        if blocked:
            #: THE CURSOR IS NOT ADVANCED on a block: the event has not been
            #: thought about, so the next tick finds it again. A cursor moved
            #: here would make every busy minute silently eat a trigger.
            return {"skipped": blocked, "trigger": trigger.kind}
        used = passes_this_hour(store, now=now)
        if used >= PASSES_PER_HOUR:
            self._row(trigger, now=now, capped="passes", used=used)
            _advance(store, cursor, trigger)
            return {"skipped": "capped", "trigger": trigger.kind, "used": used}
        ideas_left = max(0, IDEAS_PER_DAY - ideas_today(store, now=now))
        _advance(store, cursor, trigger)
        return await self._pass(trigger, now=now, ideas_left=ideas_left)

    async def _pass(self, trigger: Trigger, *, now: float, ideas_left: int) -> dict[str, Any]:
        import asyncio

        turn = self.turn(trigger)
        started = time.monotonic()
        run_id, admission = await self.mind.engine.submit(turn)
        if run_id is None:
            value = getattr(admission, "value", str(admission))
            log.info("inner_life: %s", value)
            self._row(trigger, now=now, admission=str(value))
            return {"trigger": trigger.kind, "admission": str(value)}
        outcome = await deliver.await_terminal(
            self.store, run_id, timeout_s=PASS_TIMEOUT_S
        )
        _reasoning, effects, _proposal, _tag = deliver.parse_output(
            outcome.text, effect_re=deliver.INNER_LIFE_RE
        )
        counts = await asyncio.to_thread(
            apply_effects, self.store, effects, now=now, ideas_left=ideas_left
        )
        ms = int((time.monotonic() - started) * 1000)
        self._row(trigger, now=now, run_id=run_id, state=outcome.state,
                  counts=counts, ms=ms)
        return {"trigger": trigger.kind, "run_id": run_id, "state": outcome.state,
                "effects": counts, "ms": ms}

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
            system_context=FRAME,
            read_only=True,
            wire_priority=AMBIENT_PRIORITY,
        )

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


def _advance(store: Any, cursor: dict[str, Any], trigger: Trigger) -> None:
    """Move the cursor past the event this pass is about."""
    seen = dict(cursor.get("seen") or {})
    seen.update(trigger.cursor)
    write_state(store, STATE, {"seen": seen}, writer=WRITER)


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
    "FRAME",
    "IDEAS_PER_DAY",
    "JOB",
    "MAX_TOOL_CALLS",
    "MIN_SINCE_HIS_TURN_S",
    "PASSES_PER_HOUR",
    "QUIET_FLOOR",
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
    "ideas_today",
    "passes_this_hour",
    "register_jobs",
    "take_readings",
]
