"""The brief: what the appraiser reads, in the order `mind-inner-voice.md`
section 2 emits it, and the brief-key normalisation that gates re-appraisal.

Three rules from section 2.1 shape this module and nothing else does.

* **The reorder ships unconditionally** (`brief:372-378`, `407-422`). The
  emitter builds the sections in their natural order; `_assemble` then lifts
  the HAPPENING block under the last `NOW:`/`OBJECTS:`/`SCENE:` line, sinks
  every standing prefix below one fence, and puts `TIME:` last. The old
  `iv_brief_reorder` gate "was never wired".
* **The fence text is load-bearing.** `prompt_v3:3` refers to it by name, so
  `FENCE` is carried byte for byte.
* **The rearrangement is numeric-free** (`brief:410`): the reorder must never
  add a number, because `brief_key` is "the skip-if-unchanged keystone".
  `tests/rules/test_mind_loop_brief.py` asserts it.

**The brief-key is a normalisation list, not a hash of the brief** (D11). The
seven substitutions of `IV:385-395` are carried verbatim; a job that hashed the
raw text would re-appraise every tick, because the brief carries relative ages
("3m ago"), a wall clock and per-object "(seen)" churn from a panning head.

**Sections whose sources do not exist on this box yet.** Section 2.2 lists 27
sections. Perception is Phase 4 (`REWRITE-PLAN.md` 6.3), so `OBJECTS`,
`SCENE`, the HAPPENING block, `RECALL`, `OVERHEARD`, `PERSON-STATE`,
`DIRECTED-AT-ME` and `CONNECT` have no producer; goals, intentions,
preoccupations and beliefs are task 15's faculties, so `GOAL`, `INTENTION`,
`ON MY MIND` and `RHYTHM I'VE LEARNED` have none either. Every one of them
keeps its slot in `SECTIONS` below with its emitter, and every emitter returns
nothing while its source is absent -- which is the same thing a stale source
does today ("a stale or missing source drops the line", `brief:1`). Nothing
needs to move when the producer lands.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any

from mind.common import (
    DEFAULT_TZ,
    as_float,
    as_int,
    epoch,
    local_dt,
    quiet_hours,
    read_room,
    read_state,
    truncate,
)

from mind import mood as mood_engine
from mind import taste as taste_engine

from ..row_keys import ROOM_CAMERA_OK, ROOM_UNKNOWNS

log = logging.getLogger("brain.mind_loop.brief")

# --------------------------------------------------------------------- 2.1

#: `brief:372-373`, verbatim. The v2/v3 prompt refers to it by name.
FENCE = (
    "— STANDING CONTEXT (standing, not this tick's news — weigh the live read "
    "above against it) —"
)

#: `brief:377-378`, verbatim, in the source's order. A line starting with any
#: of these sinks below the fence.
STANDING_PREFIXES = (
    "ALREADY FELT",
    "HOOKS:",
    "BACKDROP",
    "  WHO:",
    "  LATELY:",
    "GOAL (focus):",
    "KINDS:",
    "ON MY MIND:",
    "RHYTHM I'VE LEARNED:",
    "  · ",
)

#: `brief:415-420`: the HAPPENING block goes after the last of these, "so the
#: appraiser grounds in live perception FIRST".
LIVE_PREFIXES = ("NOW:", "OBJECTS:", "SCENE:")

#: `brief:679`, moved to last by `brief:413,421`.
TIME_PREFIX = "TIME:"

# --------------------------------------------------------------------- 2.2

#: `brief:52-55`: `HEARD_FRESH_S`, env `IV_HEARD_FRESH_S`.
HEARD_FRESH_S = 240.0
#: `brief:533-554`: at most four utterances, 90 characters each.
HEARD_MAX = 4
HEARD_CHARS = 90
#: `brief:465-467`: three facts, 90 characters, deduped on the first forty.
RECALL_MAX = 3
RECALL_CHARS = 90
#: `brief:488-510`: the last three, 60 characters, nothing older than 90 s.
OVERHEARD_MAX = 3
OVERHEARD_CHARS = 60
OVERHEARD_FRESH_S = 90.0
#: `brief:527-531`.
RECENT_MAX = 5
#: `brief:681-693`: two deviations, 110 characters each, source fresh 180 s.
EXPECTED_MAX = 2
EXPECTED_CHARS = 110
RHYTHM_FRESH_S = 180.0
#: `brief:646-665`: three reasons, 50 characters, nudges younger than 1800 s.
ALREADY_FELT_MAX = 3
ALREADY_FELT_CHARS = 50
NUDGE_DECAY_S = 1800.0
#: `brief:667-676` / `IV:1847-1854`: `taste.concept_candidates(k=3)`.
KINDS_MAX = 3
#: `brief:704-730`: the top open question, 90 characters.
HOOKS_CHARS = 90
#: Rule 21: `ON MY MIND:` renders "a live preoccupation" at 120 chars
#: (`brief:393-403`, `brief:635-639`). Task 20 Part B.2.
ON_MY_MIND_CHARS = 120
#: `brief:469-486`: `rest.json` fresh 90 s.
REST_FRESH_S = 90.0
#: `brief:597-600`: the `ME:` restlessness bands.
RESTLESS_HIGH_BORED = 0.5
RESTLESS_HIGH_FRUST = 0.3
RESTLESS_MODERATE_BORED = 0.2
#: `state.room_now` freshness, the presence gate's own window (`IV:103-122`).
ROOM_FRESH_S = 360.0


@dataclass
class BriefInputs:
    """Everything the emitters read, gathered once (`brief:1`, best-effort)."""

    now: float = 0.0
    tz: str = DEFAULT_TZ
    room: dict[str, Any] | None = None
    mood: dict[str, Any] | None = None
    rest: dict[str, Any] | None = None
    taste: dict[str, Any] | None = None
    rhythm: dict[str, Any] | None = None
    need: dict[str, Any] | None = None
    route: dict[str, Any] | None = None
    heard: list[dict[str, Any]] = field(default_factory=list)
    curiosities: list[dict[str, Any]] = field(default_factory=list)
    #: Task 20 Part B.2: `preoccupation.alive()`'s live concerns, top first.
    preoccupations: list[dict[str, Any]] = field(default_factory=list)
    quiet_start: int = 23
    quiet_end: int = 8


def read_inputs(store: Any, now: float, *, tz: str = DEFAULT_TZ) -> BriefInputs:
    """One read of every source. Never raises: `read_state` fails open."""
    from .residents import heard_window, read_curiosities

    return BriefInputs(
        now=now,
        tz=tz,
        room=read_room(store),
        mood=read_state(store, "mind.mood"),
        rest=_bare(store, "rest"),
        taste=read_state(store, "mind.taste"),
        rhythm=read_state(store, "mind.rhythm_now"),
        need=read_state(store, "mind.need_lane"),
        route=read_state(store, "mind.route"),
        heard=heard_window(store, now),
        curiosities=read_curiosities(store),
        preoccupations=_alive_preoccupations(store, now),
    )


def _alive_preoccupations(store: Any, now: float) -> list[dict[str, Any]]:
    """`preoccupation.alive()`, best-effort like every other read here.

    Task 18 Part C.5 built `alive()` and left this call owed, so `ON MY MIND`
    emitted nothing while the concerns existed. The import is local because
    `mind` is a sibling package the brief does not otherwise need, and a brief
    must never fail for the want of one section.
    """
    try:
        from mind.preoccupation import alive
    except Exception:  # noqa: BLE001 - the mind package may not be installed
        return []
    try:
        return list(alive(store, now))
    except Exception:  # noqa: BLE001
        log.warning("brief: preoccupations could not be read", exc_info=True)
        return []


def _bare(store: Any, key: str) -> dict[str, Any] | None:
    """A `state` row written by somebody other than the mind (no prefix).

    TASK 218: `room_now` used to come through here as a fallback behind a
    `read_state` that could never hit. It now comes through
    `mind.common.read_room`, the one seam for perception's row. This is kept for
    `state.rest`, its remaining caller at `:159` -- a bare row with no seam of
    its own.
    """
    try:
        row = store.get("state", key)
    except Exception:  # noqa: BLE001 - every read here is best-effort
        return None
    payload = (row or {}).get("json")
    return payload if isinstance(payload, dict) else None


# ------------------------------------------------------------ the emitters


def present_roster(room: dict[str, Any] | None, now: float) -> tuple[list[str], int]:
    """The `NOW:` roster: names and unknown count, or nothing.

    The presence rule of `IV:103-122` is carried in `residents.present_now`;
    this only renders what a fresh row holds.
    """
    if not room:
        return [], 0
    ts = epoch(room.get("ts"))
    if ts is not None and now - ts > ROOM_FRESH_S:
        return [], 0
    if room.get(ROOM_CAMERA_OK) is False:
        return [], 0
    unknowns = as_int(room.get(ROOM_UNKNOWNS))
    people = as_int(room.get("people"))
    if people <= 0 and unknowns <= 0:
        return [], 0
    # `people` is the count of committed, identified tracks; `names` is the
    # labels for them (`docs/contracts/store.md`, `state.room_now`). The count
    # is authoritative, so an over-long `names` is trimmed and a short one is
    # made up to the count.
    names = [str(n) for n in (room.get("names") or []) if str(n).strip()][:people]
    if len(names) < people:
        names += [f"someone ({i + 1})" for i in range(len(names), people)]
    return names, unknowns


def _now_line(inp: BriefInputs) -> list[str]:
    names, unknowns = present_roster(inp.room, inp.now)
    stamp = local_dt(inp.now, inp.tz).strftime("%H:%M")
    if not names and not unknowns:
        return [f"NOW: no one present — empty room [local_time {stamp}]"]
    parts = list(names)
    if unknowns:
        parts.append(f"{unknowns} unfamiliar" if unknowns > 1 else "someone unfamiliar")
    return [f"NOW: {', '.join(parts)} present [local_time {stamp}]"]


def _resting_line(inp: BriefInputs) -> list[str]:
    """`brief:469-486`: three static wordings, chosen by `resting` and depth."""
    rest = inp.rest
    if not rest:
        return []
    ts = epoch(rest.get("ts"))
    if ts is None or inp.now - ts > REST_FRESH_S:
        return []
    depth = as_float(rest.get("depth"))
    if rest.get("resting"):
        return ["RESTING: I'm dozing — half here, easy to rouse."]
    if depth >= 0.5:
        return ["RESTING: heavy-lidded — the room has been still a while."]
    if depth > 0:
        return ["RESTING: a little drowsy."]
    return []


def _recent_line(inp: BriefInputs) -> list[str]:
    """`brief:527-531`: always emitted; "nothing notable" with no producer."""
    items = [str(i) for i in ((inp.room or {}).get("recent") or [])][:RECENT_MAX]
    if not items:
        return ["RECENT: nothing notable"]
    return ["RECENT: " + "; ".join(items)]


def _heard_block(inp: BriefInputs) -> list[str]:
    """`brief:533-554`: four utterances, 90 chars, plus the open intents."""
    fresh = [u for u in inp.heard if inp.now - as_float(u.get("ts")) <= HEARD_FRESH_S]
    intents = [
        i
        for i in ((inp.route or {}).get("intents") or [])
        if not i.get("fired")
    ]
    if not fresh and not intents:
        return []
    out = ["HEARD (recent things said — STATED, weigh against what you SEE):"]
    for item in fresh[-HEARD_MAX:]:
        who = str(item.get("speaker") or "someone")
        out.append(f"  {who}: \"{truncate(item.get('text'), HEARD_CHARS)}\"")
    for intent in intents[:HEARD_MAX]:
        text = truncate(intent.get("intent") or intent.get("text"), HEARD_CHARS)
        fulfilling = [str(f) for f in (intent.get("fulfilling") or [])][:4]
        line = f"  PENDING-INTENT: {intent.get('speaker') or 'someone'} said they'd {text}"
        if fulfilling:
            line += f" (would fulfil: {', '.join(fulfilling)})"
        out.append(line)
    return out


def _me_line(inp: BriefInputs) -> list[str]:
    """`brief:591-605`: mood, restlessness band, energy, last engaged."""
    state = inp.mood
    if not state:
        return []
    valence = as_float(state.get("valence"))
    arousal = as_float(state.get("arousal"))
    label = str(state.get("label") or "")
    energy = str(state.get("energy") or "")
    bored = as_float(state.get("bored"))
    frustration = as_float(state.get("frustration"))
    if bored > RESTLESS_HIGH_BORED or frustration > RESTLESS_HIGH_FRUST:
        band = "high"
    elif bored > RESTLESS_MODERATE_BORED:
        band = "moderate"
    else:
        band = "low"
    if frustration > RESTLESS_HIGH_FRUST:
        band += ", frustrated"
    line = f"ME: mood={label} (v{valence:+.1f}/a{arousal:+.1f}), restlessness={band}"
    if energy:
        line += f", energy={energy}"
    engaged = epoch(state.get("last_engaged_at"))
    if engaged is not None:
        line += f", last engaged ~{int(max(0.0, inp.now - engaged) // 60)} min ago"
    return [line]


def _wanting_line(inp: BriefInputs) -> list[str]:
    """`IV:1990-2003`: one label per high band, and never in deep focus."""
    need = inp.need or {}
    labels = {
        "connection": "a real exchange — connection",
        "stimulation": "something new — stimulation",
        "growth": "progress on something I'm holding",
    }
    bands = need.get("bands") or {}
    high = [labels[k] for k in ("connection", "stimulation", "growth")
            if bands.get(k) == "high" and k in labels]
    if not high:
        return []
    return ["WANTING: " + "; ".join(high)]


def _expected_block(inp: BriefInputs) -> list[str]:
    """`brief:681-693`: at most two ripe deviations, 110 characters each."""
    row = inp.rhythm
    if not row:
        return []
    ts = epoch(row.get("ts"))
    if ts is None or inp.now - ts > RHYTHM_FRESH_S:
        return []
    ripe = [d for d in (row.get("deviations") or []) if d.get("kind")][:EXPECTED_MAX]
    if not ripe:
        return []
    out = ["EXPECTED-BUT-NOT (rhythm, a baseline not a rule):"]
    for entry in ripe:
        out.append("  " + truncate(entry.get("text") or entry["kind"], EXPECTED_CHARS))
    return out


def _already_felt_block(inp: BriefInputs) -> list[str]:
    """`brief:646-665`: the recent nudge reasons, deduped, as backdrop."""
    state = inp.mood or {}
    seen: set[str] = set()
    reasons: list[str] = []
    for nudge in list(state.get("recent_nudges") or [])[-8:]:
        ts = epoch(nudge.get("ts"))
        if ts is None or inp.now - ts > NUDGE_DECAY_S:
            continue
        reason = truncate(nudge.get("reason") or nudge.get("why"), ALREADY_FELT_CHARS)
        if not reason or reason in seen:
            continue
        seen.add(reason)
        reasons.append(reason)
    if not reasons:
        return []
    return [
        "ALREADY FELT (mood reacted — backdrop, don't re-escalate): "
        + "; ".join(reasons[-ALREADY_FELT_MAX:])
    ]


def _kinds_block(inp: BriefInputs) -> list[str]:
    """`brief:667-676`: `taste.concept_candidates(k=3)`, one `  · ` per line."""
    state = inp.taste
    if not state:
        return []
    labels = taste_engine.concept_candidates(state, KINDS_MAX)
    if not labels:
        return []
    return ["KINDS:", *[f'  · "{label}"' for label in labels]]


def _hooks_line(inp: BriefInputs) -> list[str]:
    """`brief:704-730`: the top open question, with its resolve-via suffix."""
    top = top_curiosity(inp.curiosities)
    if not top:
        return []
    question = truncate(top.get("question"), HOOKS_CHARS)
    suffix = {
        "search": "(I could search the web)",
        "look": "(I could look and see)",
        "ask": "(I could ask Ryan)",
        "watch": "(I could watch over time)",
    }.get(str(top.get("resolve_via") or ""), "")
    line = f"HOOKS: an open question I've been chewing on — {question}"
    out = [f"{line} {suffix}".rstrip()]
    #: **TASK 258: WHAT IT HAS LEARNED COMES BACK WITH THE QUESTION.** The
    #: inner life's research budget writes `DETAIL` rows onto the curiosity,
    #: and a detail nothing reads back is a write-only field: the next pass
    #: would search the same question again and the conversation would never
    #: show that the robot had looked. ONE line, the newest detail, bounded
    #: like the question above -- this brief is read on every turn and the
    #: row holds up to `DETAILS_KEPT` of them.
    details = top.get("details")
    if isinstance(details, list) and details:
        newest = details[-1]
        if isinstance(newest, dict):
            found = truncate(newest.get("text"), HOOKS_CHARS)
            if found:
                out.append(f"  what I've found so far: {found}")
    return out


def _on_my_mind_line(inp: BriefInputs) -> list[str]:
    """[rule 21] "`ON MY MIND:` | a live preoccupation | 120 chars".

    One line, the strongest live concern. It sits below the reorder fence and
    is stripped from the brief key (`IV:385-395`), so a standing concern
    "never re-triggers appraisal" -- which is why this is a line and not a
    block: it is context the appraiser reads, not an event it reacts to.
    """
    for concern in inp.preoccupations:
        text = truncate(concern.get("text") or concern.get("about"), ON_MY_MIND_CHARS)
        if text:
            return [f"ON MY MIND: {text}"]
    return []


def _backdrop_block(inp: BriefInputs) -> list[str]:
    """`brief:732-751`: who is here, standing, and how it has lately been."""
    names, unknowns = present_roster(inp.room, inp.now)
    if not names and not unknowns:
        return []
    out = ["BACKDROP (standing — NOT this tick's news, weigh it under the live read)"]
    who = list(names)
    if unknowns:
        who.append("unfamiliar — no relationship on file")
    out.append("  WHO: " + "; ".join(who))
    return out


def _time_line(inp: BriefInputs) -> list[str]:
    stamp = local_dt(inp.now, inp.tz).strftime("%a %H:%M")
    line = f"TIME: {stamp}"
    if quiet_hours(inp.now, start=inp.quiet_start, end=inp.quiet_end, tz=inp.tz):
        line += f" — QUIET HOURS ({inp.quiet_start}–{inp.quiet_end})"
    return [line]


def _opportunity_line(inp: BriefInputs) -> list[str]:
    """BRIEF 449 (1): `OPPORTUNITY: <what came into view> -- <the question>`,
    one line, for the open curiosity whose live opportunity is newest
    (`mind.pursuit.live_opportunity`: a trigger class matched an edge, a
    person or the activity, and the look has not been taken)."""
    from mind.pursuit import live_opportunity

    best: tuple[float, str] | None = None
    for row in inp.curiosities:
        if str(row.get("status") or "open") not in ("open", "pursuing"):
            continue
        opp = live_opportunity(row, now=inp.now)
        question = str(row.get("question") or "").strip()
        if opp is None or not question:
            continue
        at = float(opp.get("at") or 0.0)
        line = f"OPPORTUNITY: {opp.get('label') or 'it'} -- {question}"
        if best is None or at > best[0]:
            best = (at, truncate(line, OPPORTUNITY_CHARS))
    return [best[1]] if best else []


#: BRIEF 449: the OPPORTUNITY line's bound, `ON MY MIND`'s 120 plus the label.
OPPORTUNITY_CHARS = 160


def _absent(_: BriefInputs) -> list[str]:
    """A section of 2.2 whose producer this box does not have yet."""
    return []


#: Section 2.2's emitted order, all 27, each with its emitter. The eleven that
#: return nothing today are named so the order is the rules' order and not the
#: order of what happens to exist (see the module docstring).
SECTIONS: tuple[tuple[str, Any], ...] = (
    ("NOW", _now_line),
    ("OBJECTS", _absent),  # perception, 6.3
    ("RECALL", _absent),  # people/things facts, task 15
    ("RESTING", _resting_line),
    ("OVERHEARD", _absent),  # the floor's overheard log, 6.2
    ("SCENE", _absent),  # perception, 6.3
    ("HAPPENING", _absent),  # scene-event salience, 6.3
    ("RECENT", _recent_line),
    ("HEARD", _heard_block),
    ("CONNECT", _absent),  # needs an object term from perception
    ("DIRECTED-AT-ME", _absent),  # gesture + gaze, 6.3
    ("OPPORTUNITY", _opportunity_line),  # curiosity triggers, brief 449
    ("INTENTION", _absent),  # intentions, task 15
    ("ME", _me_line),
    ("PERSON-STATE", _absent),  # the VLM read, 6.3
    ("WINDOW", _absent),  # engagement, 6.3
    ("WANTING", _wanting_line),
    ("EXPECTED", _expected_block),
    ("PREDICTION", _absent),  # predict, task 15
    ("GOAL", _absent),  # goals, task 15
    ("ON MY MIND", _on_my_mind_line),  # task 20 Part B.2
    ("RHYTHM I'VE LEARNED", _absent),  # beliefs, task 15
    ("ALREADY FELT", _already_felt_block),
    ("KINDS", _kinds_block),
    ("HOOKS", _hooks_line),
    ("BACKDROP", _backdrop_block),
    ("TIME", _time_line),
)


def top_curiosity(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The highest-salience open question (`curiosity.py:168-204`, rule 11).

    **BRIEF 277 STEP 3: READING DOES NOT WEB-SEARCH A GLANCE.** This is the
    picker that puts a curiosity in front of the inner life's research pass
    (4.2), and an arm born of the head turning toward an object is not a
    question research can answer -- "I haven't seen a bottle in this room
    before." resolves by LOOKING, which is the path that armed it, or it
    expires by its refractory and 6.2's decay. View arms were 81.7% of all
    arming events when this was written (results 277 step 0), so leaving
    them in meant the pass was mostly offered glances.

    They are skipped HERE rather than at the arm, because the arm is still
    worth having: it is what makes the robot dwell on the thing and what the
    night reads. Only the research picker is wrong to take it.
    """
    from mind.residents import VIEW_ORIGIN

    open_rows = [r for r in rows
                 if str(r.get("status") or "open") in ("open", "pursuing")
                 and str(r.get("origin") or "") != VIEW_ORIGIN]
    if not open_rows:
        return None
    return max(open_rows, key=lambda r: as_float(r.get("salience")))


# ---------------------------------------------------------- the assembly


def assemble(lines: list[str]) -> str:
    """`brief:407-422`: HAPPENING under the live read, standing under a fence,
    `TIME:` last. Ships unconditionally and adds no number (`brief:410`)."""
    happening: list[str] = []
    standing: list[str] = []
    time_lines: list[str] = []
    body: list[str] = []
    for line in lines:
        if line.startswith(TIME_PREFIX):
            time_lines.append(line)
        elif line.startswith(STANDING_PREFIXES):
            standing.append(line)
        else:
            body.append(line)
    insert_at = len(body)
    for index, line in enumerate(body):
        if line.startswith(LIVE_PREFIXES):
            insert_at = index + 1
    out = body[:insert_at] + happening + body[insert_at:]
    if standing:
        out = out + [FENCE] + standing
    return "\n".join(out + time_lines)


def build(store: Any, now: float, *, tz: str = DEFAULT_TZ,
          inputs: BriefInputs | None = None) -> tuple[str, dict[str, Any]]:
    """`build_brief` (`brief:425-432`): the text, and the meta of section 2.3."""
    inp = inputs if inputs is not None else read_inputs(store, now, tz=tz)
    lines: list[str] = []
    for name, emit in SECTIONS:
        try:
            lines.extend(emit(inp))
        except Exception:  # noqa: BLE001 - "every read is best-effort"
            log.warning("brief: section %s failed", name, exc_info=True)
    text = assemble(lines)
    names, unknowns = present_roster(inp.room, inp.now)
    present = bool(names) or unknowns > 0
    top = top_curiosity(inp.curiosities)
    meta = {
        "present": present,
        "people": names,
        "unknowns": unknowns,
        "quiet_hours": quiet_hours(
            inp.now, start=inp.quiet_start, end=inp.quiet_end, tz=inp.tz
        ),
        # 2.3: no gaze producer until perception lands, so nobody addresses
        # the robot from the room's side; the orchestrator ORs in the model's
        # own `addressed` (`IV:2742-2744`), which `route_effects` does.
        "addressed_by": [],
        "curiosity": (
            {
                "id": top.get("id"),
                "question": top.get("question"),
                "resolve_via": top.get("resolve_via"),
                "salience": as_float(top.get("salience")),
                "about": top.get("topic"),
            }
            if top
            else None
        ),
        "flags": {
            "addressed_to_reachy": False,
            "addressed_strong": False,
            # `brief:760,765`: two known people present and nobody addressing.
            "private_moment": len(names) >= 2,
            # `brief:775`: hard-coded false; "the 'live call' hard gate has
            # never fired" and no producer exists (Not found).
            "live_call": False,
        },
        "mood": {
            "readiness": mood_engine.readiness(inp.mood),
            "label": (inp.mood or {}).get("label"),
        },
        "need_levels": dict((inp.need or {}).get("levels") or {}),
        "need_acted_at": dict((inp.need or {}).get("acted_at") or {}),
    }
    return text, meta


# -------------------------------------------------------- the brief key

#: `IV:385-395`, in the source's order. The seven substitutions ARE the
#: dedupe (D11): "a scheduler job that hashes the raw brief would re-appraise
#: every tick".
_NORMALISERS: tuple[tuple[re.Pattern[str], str], ...] = (
    # "3m ago", "45 s ago", "2 h ago" -- relative ages churn every tick.
    (re.compile(r"\b\d+\s*(?:s|m|min|h)\s+ago\b"), ""),
    # the wall clock in the NOW line.
    (re.compile(r"\[local_time \d{1,2}:\d{2}\]"), ""),
    # the whole TIME: line.
    (re.compile(r"(?m)^TIME:.*$"), ""),
    # dwell: "present 41s" -> "present".
    (re.compile(r"\bpresent\s+\d+s\b"), "present"),
    # "(seen)" clauses: "object-presence CHURN from the panning head".
    (re.compile(r"[^;]*\(seen\);"), ""),
    # the two standing lines that "must NOT re-trigger appraisal on its own".
    (re.compile(r"(?m)^ON MY MIND:.*$"), ""),
    (re.compile(r"(?m)^RHYTHM I'VE LEARNED:.*$"), ""),
)


def brief_key(text: str) -> str:
    """The normalised brief. Equal to the last appraised key ⇒ no model call.

    `IV:2709-2713`; bypassed by the caller "when a bind, a directed bid or an
    intention match is live".
    """
    out = text or ""
    for pattern, replacement in _NORMALISERS:
        out = pattern.sub(replacement, out)
    return "\n".join(line.strip() for line in out.splitlines() if line.strip())


__all__ = [
    "FENCE",
    "SECTIONS",
    "STANDING_PREFIXES",
    "BriefInputs",
    "assemble",
    "brief_key",
    "build",
    "present_roster",
    "read_inputs",
    "top_curiosity",
]
