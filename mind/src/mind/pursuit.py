"""Pursuit: a question the robot holds is RUN, not only held (brief 449).

`personality.md` 6.2: questions "resolve by search, by looking, by observing or
by asking Ryan, with provenance". Before 449 a curiosity carried a route and a
`trigger.classes` that nothing ran or matched (decision 170, map item 1 of
`docs/architecture/initiative-read-2026-11-12.md`). This module is the runner,
called from the mind loop's poll (`brain/mind_loop/loop.py:tick_residents`):

* **OPPORTUNITY.** Each open curiosity's trigger classes are matched, through
  ONE normaliser on both sides (`mind.labels`, ruling (8)), on THREE arms
  (ruling (9)): an object on its EDGE only -- the `object.enter` and
  `view.object` ledger rows logged since the last poll, never mere presence
  (22 of 25 view arms are fixtures that never leave); a person against the
  social scene's `people[].who` with `id:` stripped, and against
  `trigger.person`; an activity against the scene's `activity`. A match writes a
  `curiosity.opportunity` row when its want clears the last one's PRESSURE
  (BRIEF 484 (2, 6, 10): `opportunity_held`; the row's refractory,
  `curiosity.TRIGGER_REFRACTORY_S` or its own when longer, capped at
  `OPPORTUNITY_HL_MAX_S`, is now that pressure's half-life), spikes the row
  (`curiosity.spike`: salience 0.95, two spikes promote an ephemeral row) and
  stamps the opportunity on it.
* **THE ROUTE.** `look`: the row's candidate becomes a look while the
  opportunity is live (`curiosity.candidates` marks it; the social decider
  still decides it), the act does not habituate the row, and one inner-life
  pass follows it (`brain/social/perform.py`). `asked`: one agenda item of
  origin `curiosity` (`agenda_items`), offered at once on an opportunity.
  `search` and `observe`: the spike, which is what puts the question in front
  of the research picker (`brief.top_curiosity`) and the night.

Counts and labels on the rows, never his words: an opportunity row names the
curiosity's key, the label that matched and the route.
"""

from __future__ import annotations

import json as _json
import logging
import re
from collections.abc import Mapping
from typing import Any

from . import agenda, sighting
from .candidates import SHELF_LIFE_S
from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    as_int,
    epoch,
    iso,
    pressure,
    read_state,
    slug,
    write_state,
)

log = logging.getLogger("mind.pursuit")

WRITER = "mind.pursuit"
#: `state.mind.pursuit`: the ledger cursor, as `intentions`' matcher keeps one.
STATE = "pursuit"
CURSOR = "cursor"
SCAN_BATCH = 500
LEDGER_SOURCE = "memory"
OPPORTUNITY_EVENT = "curiosity.opportunity"
#: The curiosity row's own record of its latest opportunity, and how many.
OPPORTUNITY_FIELD = "opportunity"
OPPORTUNITIES_FIELD = "opportunities"
#: BRIEF 449 (2): a look that left the question open is counted on the row.
LOOKS_FIELD = "looks"
#: How long an opportunity stays a look: the held queue's shelf, so the want it
#: raises and the opportunity that raised it end together.
OPPORTUNITY_LIVE_S = SHELF_LIFE_S

#: The ledger rows an opportunity is read from. Spelled here because `mind`
#: imports neither `brain` nor `perception` (`intentions.EV_*`'s reason).
EV_OBJECT_ENTER = "object.enter"
EV_OBJECT_SOURCE = "perception"
EV_NOTE = "note_curiosity"
#: The social scene's row (`brain/social/rows.SCENE_STATE`), spelled here
#: because `mind` imports no `brain`; its age bound is `brief.ROOM_FRESH_S`.
SCENE_STATE_KEY = "social.scene"
SCENE_FRESH_S = 360.0
ROSTER_ID_PREFIX = "id:"
ARM_OBJECT = "object"
ARM_PERSON = "person"
ARM_ACTIVITY = "activity"

#: The routes, `curiosity.RESOLVE_ROUTES`' vocabulary.
ROUTE_SEARCH = "search"
ROUTE_LOOK = "look"
ROUTE_OBSERVE = "observe"
ROUTE_ASKED = "asked"

#: **BRIEF 484 (2, 6, 10): THE OPPORTUNITY REFRACTORY IS PRESSURE** (decisions
#: 83 and 187). The last opportunity on a row leaves `W_OPPORTUNITY`, halving
#: every `half_life_s(row)` (the old refractory: 3600 s, reverie and loom
#: 10800 s, preoccupation 21600 s capped at `OPPORTUNITY_HL_MAX_S` -- hours)
#: and `ANSWERED_HL_FACTOR` times that once its look was taken (`looked_at`).
#: A match is HELD (counted `held`) while its want -- `MATCH_WANT`, times
#: `1 + strength / CONNECT_STRENGTH_UNIT` for the model's connect -- is under
#: it. WORKING VALUES: a word match waits one half-life, as the refractory
#: did; a connect of strength 6 about a third of one; a connect at the
#: strength ceiling (`attention.STRENGTH_MAX`, 10) clears at any time.
W_OPPORTUNITY = 2.0
MATCH_WANT = 1.0
OPPORTUNITY_HL_MAX_S = 3 * 3600.0
ANSWERED_HL_FACTOR = 0.25
CONNECT_STRENGTH_UNIT = 10.0
#: The pressure's name where a hold is counted or returned.
HELD_BY = "opportunity_pressure"

#: BRIEF 449 (5): the agenda origin and its value live in `agenda`
#: (`VALUE_BY_ORIGIN["curiosity"]` 9.0, ritual's); this is its spelling here.
ORIGIN = "curiosity"
#: 440's person: `intentions.MINT_PERSON`, the one the robot asks.
HIM = "ryan"
PERSON_PREFIX = "person:"


# ------------------------------------------------------------ the route


def route_of(key: str, row: Mapping[str, Any]) -> str:
    """The route a row is pursued by.

    The row's `resolve_via` when it names one (the nightly's and the minters'
    free text read by its first word: "ask him or watch" is asked, "watch over
    time" is observe); a glance with none is a look -- it was born of the eyes
    and resolves by looking (277); anything else is a search.
    """
    from . import residents

    said = slug(row.get("resolve_via"))
    first = said.split(" ", 1)[0] if said else ""
    if first in (ROUTE_SEARCH, ROUTE_LOOK, ROUTE_OBSERVE, ROUTE_ASKED):
        return first
    if first.startswith("ask"):
        return ROUTE_ASKED
    if first in ("watch", "observing", "observed"):
        return ROUTE_OBSERVE
    if residents.is_glance(key, row):
        return ROUTE_LOOK
    #: BRIEF 625b (planning's ruling): a question whose subject is HIM, with
    #: no route named, is asked of him -- a lookup cannot answer what he
    #: thinks, does or wants. 11-23/24: 112 such questions were searched and
    #: never put to him. An arm is never a question for him.
    if not residents.is_arm(key, row) and subject_is_him(row):
        return ROUTE_ASKED
    return ROUTE_SEARCH


#: BRIEF 482 (3), moved here by 625b so the mull and the route read ONE
#: spelling (`brain.mind_loop.inner_life` imports these): words that ask
#: something, and a question for him names him.
_QUESTION_OPEN_RE = re.compile(
    r"^\s*(?:what|which|who|whom|whose|why|how|when|where|whether|is|are|was|were|"
    r"do|does|did|can|could|would|will|should|has|have|had)\b", re.I)
_FOR_HIM_RE = re.compile(r"\b(?:he|him|his|he's|he'd|ryan|you|your)\b", re.I)


def is_question(text: object) -> bool:
    """BRIEF 482 (3): do these words ask something? Pure."""
    words = str(text or "").strip()
    return bool(words) and (words.rstrip().endswith("?")
                            or bool(_QUESTION_OPEN_RE.match(words)))


def question_for_him(text: object) -> bool:
    """BRIEF 482 (3): a question, and one that names him. Pure."""
    return is_question(text) and bool(_FOR_HIM_RE.search(str(text or "")))


def subject_is_him(row: Mapping[str, Any]) -> bool:
    """Is this a question about him: its words ask something, and `about`/
    `topic` `person:<name>` names him or, with no person named, its words do
    (`question_for_him`, the mull's rule). A note or an idea asks nothing."""
    text = str(row.get("question") or row.get("text") or "")
    for name in ("about", "topic"):
        value = row.get(name)
        if isinstance(value, str) and value.startswith(PERSON_PREFIX):
            return is_question(text) and slug(value[len(PERSON_PREFIX):]) == HIM
    return question_for_him(text)


def classes_of(row: Mapping[str, Any]) -> list[str]:
    """The trigger classes: `trigger.classes` (the arm's) and `triggers.classes`
    (`curiosity.add`'s field), non-empty strings only."""
    out: list[str] = []
    for name in ("trigger", "triggers"):
        trig = row.get(name)
        if not isinstance(trig, Mapping):
            continue
        for cls in trig.get("classes") or ():
            if isinstance(cls, str) and slug(cls) and cls not in out:
                out.append(cls)
    return out


def matches(cls: str, label: str, aliases: object = None) -> bool:
    """BRIEF 449 (8): a class names a label when the one normaliser says they
    are one spelling (`bottle cap` and `bottle_cap`, `Water Bottle` and
    `bottle`, `mug` and `cup`). BRIEF 702c: through the room's live alias
    table (`room_now.object_aliases`) when given, the fixed one otherwise."""
    from .labels import same

    return same(cls, label, aliases)


def person_matches(cls: str, who: str) -> bool:
    """A class or `trigger.person` names a scene person: `id:` stripped, case
    and punctuation folded, no alias table (a person called Laptop is no screen)."""
    from .labels import token

    name = who[len(ROSTER_ID_PREFIX):] if who.startswith(ROSTER_ID_PREFIX) else ""
    want = token(cls)
    return bool(want) and bool(name) and want == token(name)


def refractory_s(row: Mapping[str, Any]) -> float:
    """`TRIGGER_REFRACTORY_S`, or the row's own trigger refractory when longer.

    BRIEF 484: no longer a window anything refuses inside; `half_life_s`
    reads it as the opportunity pressure's half-life."""
    from .curiosity import TRIGGER_REFRACTORY_S

    own = 0.0
    for name in ("trigger", "triggers"):
        trig = row.get(name)
        if isinstance(trig, Mapping):
            own = max(own, as_float(trig.get("refractory_s")))
    return max(TRIGGER_REFRACTORY_S, own)


def half_life_s(row: Mapping[str, Any]) -> float:
    """BRIEF 484: the opportunity pressure's half-life on this row, in hours."""
    return min(refractory_s(row), OPPORTUNITY_HL_MAX_S)


def opportunity_pressure(row: Mapping[str, Any], *, now: float) -> float:
    """BRIEF 484: what the row's last opportunity leaves on the next, at `now`."""
    last = row.get(OPPORTUNITY_FIELD)
    if not isinstance(last, Mapping) or not as_float(last.get("at")):
        return 0.0
    half = half_life_s(row)
    looked = last.get("looked_at")
    return pressure(as_float(last.get("at")), now=float(now), weight=W_OPPORTUNITY,
                    half_life=half,
                    answered_at=as_float(looked) if looked is not None else None,
                    answered_half_life=half * ANSWERED_HL_FACTOR)


def opportunity_want(*, strength: float = 0.0) -> float:
    """BRIEF 484: a match's want: `MATCH_WANT`, raised by a connect's strength.

    Not the row's salience: an ephemeral glance's salience halves faster
    (2700 s) than the pressure does, so a salience want would never clear and
    the glance would never be promoted."""
    return MATCH_WANT * (1.0 + max(0.0, float(strength)) / CONNECT_STRENGTH_UNIT)


def opportunity_held(row: Mapping[str, Any], *, now: float,
                     strength: float = 0.0) -> float | None:
    """BRIEF 484: the pressure that holds this match, or None when its want clears it."""
    held = opportunity_pressure(row, now=now)
    if held <= 0.0 or opportunity_want(strength=strength) > held:
        return None
    return held


def live_opportunity(row: Mapping[str, Any] | None, *, now: float) -> dict[str, Any] | None:
    """The row's opportunity while it is a look still to be taken, else None."""
    if not isinstance(row, Mapping):
        return None
    opp = row.get(OPPORTUNITY_FIELD)
    if not isinstance(opp, Mapping) or opp.get("looked_at") is not None:
        return None
    at = as_float(opp.get("at"))
    if not at or not 0.0 <= float(now) - at <= OPPORTUNITY_LIVE_S:
        return None
    return dict(opp)


# ------------------------------------------------------------ the inputs


def room_aliases(store: StoreLike) -> dict[str, str] | None:
    """BRIEF 702c: the room's live alias table (`room_now.object_aliases`:
    the fixed entries and the detector list's joins), or None when the room
    or its table cannot be read -- and then the fixed table stands."""
    from .common import read_room
    from .labels import ROOM_OBJECT_ALIASES

    got = (read_room(store) or {}).get(ROOM_OBJECT_ALIASES)
    return dict(got) if isinstance(got, Mapping) else None


def scene_now(store: StoreLike, *, now: float) -> tuple[list[str], str]:
    """`(people's roster keys, activity)` from the social scene row when fresh."""
    try:
        got = store.get("state", SCENE_STATE_KEY)
    except Exception:  # noqa: BLE001 - an unreadable scene is an empty one
        return [], ""
    row = got.get("json") if isinstance(got, Mapping) else None
    if not isinstance(row, Mapping):
        return [], ""
    at = epoch(row.get("ts"))
    if at is None or float(now) - at > SCENE_FRESH_S:
        return [], ""
    people = [str(p.get("who")) for p in row.get("people") or ()
              if isinstance(p, Mapping) and isinstance(p.get("who"), str)]
    activity = row.get("activity")
    return people, (activity if isinstance(activity, str) else "")


def match(row: Mapping[str, Any], *, events: list[tuple[int, str]], people: list[str],
          activity: str, aliases: object = None) -> tuple[str, int | None, str] | None:
    """BRIEF 449 (9): `(arm, event id, what matched)` on the first arm that
    fires, or None. Objects only on an edge; never on presence. BRIEF 702c:
    `aliases` is the room's live table (`room_aliases`)."""
    classes = classes_of(row)
    trig = row.get("trigger") if isinstance(row.get("trigger"), Mapping) else {}
    person = trig.get("person") if isinstance(trig.get("person"), str) else ""
    for ident, label in events:
        if any(matches(c, label, aliases) for c in classes):
            return (ARM_OBJECT, ident, label)
    for who in people:
        if any(person_matches(c, who) for c in (*classes, person) if c):
            return (ARM_PERSON, None, who)
    if activity and any(matches(c, activity, aliases) for c in classes):
        return (ARM_ACTIVITY, None, activity)
    return None


def _start_cursor(store: StoreLike) -> int:
    try:
        rows = store.query("ledger", order="id desc", limit=1)
    except Exception:  # noqa: BLE001 - a missed read starts next poll
        return 0
    return as_int(rows[0].get("id")) if rows else 0


def _label_of(store: StoreLike, entry: Mapping[str, Any]) -> str:
    """The object label a ledger row names, or ""."""
    payload = entry.get("json")
    if isinstance(payload, str):
        try:
            payload = _json.loads(payload)
        except ValueError:
            return ""
    if not isinstance(payload, Mapping):
        return ""
    event = payload.get("event")
    if event == EV_OBJECT_ENTER and entry.get("source") == EV_OBJECT_SOURCE:
        label = payload.get("label")
        return label if isinstance(label, str) else ""
    if event == EV_NOTE and entry.get("source") == LEDGER_SOURCE:
        from .residents import KIND_FIELD, KIND_VIEW_OBJECT, _raw

        if payload.get(KIND_FIELD) != KIND_VIEW_OBJECT:
            return ""
        row = _raw(store, str(payload.get("key") or "")) or {}
        topic = row.get("topic")
        return topic if isinstance(topic, str) else ""
    return ""


def events_since(store: StoreLike, state: dict[str, Any]) -> list[tuple[int, str]]:
    """`(ledger id, label)` for the object rows logged since the cursor; the
    cursor moves over every row scanned. The first poll only starts it."""
    cursor = state.get(CURSOR)
    if cursor is None:
        state[CURSOR] = _start_cursor(store)
        return []
    try:
        scanned = store.query("ledger", where={"id": {">": as_int(cursor)}},
                              order="id asc", limit=SCAN_BATCH)
    except Exception:  # noqa: BLE001 - a missed read is the next poll's
        log.warning("pursuit: the ledger could not be read", exc_info=True)
        return []
    out: list[tuple[int, str]] = []
    for entry in scanned:
        label = _label_of(store, entry)
        if label:
            out.append((as_int(entry.get("id")), label))
    if scanned:
        state[CURSOR] = as_int(scanned[-1].get("id"))
    return out


# ------------------------------------------------------------ the tick


def tick(store: StoreLike, *, now: float, offer: bool = True,
         tz: str = DEFAULT_TZ, quiet: bool = False) -> dict[str, Any]:
    """BRIEF 449 (1), the mind loop's call. Never raises.

    Returns counts: `opportunities` written, `held` matches whose want was
    under the last opportunity's pressure (BRIEF 484; was `refractory`),
    `offered` asked-route items put on the agenda at once, `quiet` matches
    held because the robot was quiet.

    BRIEF 449 x 459: QUIET HOLDS THE PURSUIT. From the first heavy blink
    (`RestScalar.quiet`, the mind loop's door) a match writes no opportunity,
    spikes nothing and offers nothing: no look and no question is raised by a
    robot whose eyes are closing. The cursor still moves, so an edge seen while
    quiet is not pursued as a stale one after the wake.
    """
    from . import curiosity

    state = dict(read_state(store, STATE) or {})
    events = events_since(store, state)
    people, activity = scene_now(store, now=now)
    aliases = room_aliases(store) if events or activity else None
    counts = {"opportunities": 0, "held": 0, "offered": 0, "quiet": 0}
    for key, row in curiosity.open_rows(store):
        hit = match(row, events=events, people=people, activity=activity,
                    aliases=aliases)
        if hit is None:
            continue
        if quiet:
            counts["quiet"] += 1
            continue
        if opportunity_held(row, now=now) is not None:
            counts["held"] += 1
            continue
        #: BRIEF 668: a label a close look did not find this row's thing by
        #: is not trusted a second time for the same thing: its edge spikes
        #: nothing (`sighting.distrusts`).
        if hit[0] == ARM_OBJECT and sighting.distrusts(row, f"label:{str(hit[2]).lower()}"):
            counts["distrusted"] = counts.get("distrusted", 0) + 1
            continue
        route = route_of(key, row)
        if not _opportunity(store, key, label=hit[2], event_id=hit[1], route=route,
                            arm=hit[0], now=now):
            continue
        counts["opportunities"] += 1
        if route == ROUTE_ASKED and offer:
            counts["offered"] += _offer_asked(store, key, now=now, tz=tz)
    write_state(store, STATE, state, writer=WRITER)
    return counts


def _opportunity(store: StoreLike, key: str, *, label: str, event_id: int | None,
                 route: str, arm: str, now: float, via: str = "") -> bool:
    """One opportunity: the ledger row, the spike, the stamp on the row.

    BRIEF 458 (4): `via` names a match that was not this module's word match
    (`VIA_CONNECT`, the subconscious model's); absent for 449's own."""
    from . import curiosity
    from .residents import _raw, _write

    payload = {
        "event": OPPORTUNITY_EVENT, "family": LEDGER_SOURCE, "key": key,
        "label": label, "arm": arm, "route": route, "event_id": event_id,
        "at": iso(now)}
    if via:
        payload["via"] = via
    ident = append_ledger(store, LEDGER_SOURCE, payload, writer=WRITER)
    if ident is None:
        return False
    curiosity.spike(store, key, now=now)
    row = _raw(store, key)
    if row is None:
        return False
    row[OPPORTUNITY_FIELD] = {"at": round(float(now), 3), "label": label,
                              "row": int(ident), "route": route, "arm": arm,
                              "event_id": event_id}
    if via:
        row[OPPORTUNITY_FIELD]["via"] = via
    row[OPPORTUNITIES_FIELD] = as_int(row.get(OPPORTUNITIES_FIELD)) + 1
    _write(store, key, row)
    return True


#: BRIEF 458 (4): the subconscious's `connect` -- the model's match, which
#: stands beside this module's word match; either suffices.
VIA_CONNECT = "connect"


def connected(store: StoreLike, key: str, *, label: str, event_id: Any, now: float,
              offer: bool = True, tz: str = DEFAULT_TZ,
              strength: float = 0.0) -> dict[str, Any]:
    """BRIEF 458 (4): a `connect` touched this open curiosity -- AN OPPORTUNITY.

    The same opportunity `tick` writes for a word match (the ledger row, the
    spike, the stamp), marked `via: connect`, so the row's route runs exactly as
    after a word match: a look while it is live (at `label`, the thing the
    thought was about; a roster key is a person arm), the asked route's one
    item at once. While the connect's want (BRIEF 484: `strength` raises it)
    is under the last opportunity's pressure no second opportunity is written
    and the curiosity is only spiked (the connect still lands). Quiet needs no
    check here: no subconscious pass runs quiet (459). Never raises."""
    from . import curiosity

    try:
        row = dict(curiosity.open_rows(store)).get(key)
        if row is None:
            return {"ok": False, "opportunity": False, "why": "not open"}
        held = opportunity_held(row, now=now, strength=strength)
        if held is not None:
            return {"ok": bool(curiosity.spike(store, key, now=now).get("ok")),
                    "opportunity": False, "why": HELD_BY,
                    "pressure": round(held, 4)}
        thing = str(label or "").strip()
        arm = ARM_PERSON if thing.startswith(ROSTER_ID_PREFIX) else ARM_OBJECT
        route = route_of(key, row)
        event = (event_id if isinstance(event_id, int) and not isinstance(event_id, bool)
                 else None)
        ok = _opportunity(store, key, label=thing, event_id=event, route=route, arm=arm,
                          now=now, via=VIA_CONNECT)
        offered = (_offer_asked(store, key, now=now, tz=tz)
                   if ok and route == ROUTE_ASKED and offer else 0)
        return {"ok": ok, "opportunity": ok, "route": route, "offered": offered,
                "why": "" if ok else "not written"}
    except Exception:  # noqa: BLE001 - a missed hand-off is the spike's alone
        log.warning("pursuit: the connect on %s was not handed over", key, exc_info=True)
        return {"ok": False, "opportunity": False, "why": "error"}


def source_of(opportunity: Mapping[str, Any]) -> str:
    """What a look cites: the opportunity's own ledger row, `view:<id>`."""
    return f"view:{as_int(opportunity.get('row'))}"


def look_topic(store: StoreLike, key: str, *, now: float) -> str:
    """The subject of the one inner-life pass a look is followed by (449 (2)):
    the question, the label looked at, and the row to cite."""
    from .residents import _raw

    row = _raw(store, key) or {}
    opp = row.get(OPPORTUNITY_FIELD) if isinstance(row.get(OPPORTUNITY_FIELD), Mapping) else {}
    source = source_of(opp)
    question = str(row.get("question") or "").strip()
    return (f"you just looked at the {opp.get('label') or 'thing'} for your question "
            f"\"{question}\" ({key}). What you saw is {source}: write DETAIL {key} | "
            f"<what you saw> | {source}, or RESOLVE {key} | {source} only if the "
            f"look answered it")


def looked(store: StoreLike, key: str, *, now: float) -> dict[str, Any]:
    """BRIEF 449 (2): the look is spent; an open question keeps it counted."""
    from .curiosity import is_open
    from .residents import _raw, _write

    row = _raw(store, key)
    if row is None:
        return {"ok": False}
    opp = row.get(OPPORTUNITY_FIELD)
    if isinstance(opp, Mapping):
        row[OPPORTUNITY_FIELD] = {**dict(opp), "looked_at": round(float(now), 3)}
    still_open = is_open(row)
    if still_open:
        row[LOOKS_FIELD] = as_int(row.get(LOOKS_FIELD)) + 1
    _write(store, key, row)
    return {"ok": True, "resolved": not still_open, "looks": as_int(row.get(LOOKS_FIELD))}


# ------------------------------------------------------------ the asked route


def about_him_or_the_room(row: Mapping[str, Any]) -> bool:
    """Not a question about somebody else: `person:<name>` names who it is about."""
    for name in ("about", "topic"):
        value = row.get(name)
        if isinstance(value, str) and value.startswith(PERSON_PREFIX):
            return slug(value[len(PERSON_PREFIX):]) == HIM
    return True


def asked_rows(store: StoreLike, *, now: float) -> list[tuple[str, dict[str, Any]]]:
    """Open, asked-route questions (never an arm: 440's asked path closes only a
    question) about him or the room, loudest first."""
    from . import curiosity, residents
    from .recount import own_error

    #: **BRIEF 716 (c): ITS OWN ERROR IS NOT A QUESTION FOR HIM.** This route
    #: (origin `curiosity`, `agenda_items` below) raised "Something I said to
    #: you on Friday about my head -- did you actually say it, or did I invent
    #: it?" at 12-01 01:09Z, with its finding "What I invented was the day":
    #: 697 B keeps its own errors as thoughts, and this writer was outside its
    #: rule. A question about its own error (`recount.own_error`) is not asked.
    #: BRIEF 733 (A): NOR A RIDDLE. "Was that C a person, or the key on your
    #: keyboard?" (12-02 15:11Z) rested on nothing of his and no source, and
    #: its findings were its own verdicts that nothing settles it
    #: (`telling.unplaced`); he had no idea what it was talking about.
    #: BRIEF 758 (his words, 12-02, reversing 741 (4)): one resting on
    #: overheard speech alone IS asked, priced as a thought and worded as
    #: overheard (`brain.social.l4.OVERHEARD_FRAME`, `overheard_said`).
    from .telling import unplaced
    from .topics import answered_twin, twin_index

    #: BRIEF 808: in a collect, the collect's one read (`agenda.collect_cache`).
    out = [(k, r) for k, r in curiosity.open_rows(store, cache=agenda.collect_cache())
           if route_of(k, r) == ROUTE_ASKED and not residents.is_arm(k, r)
           and about_him_or_the_room(r) and not own_error(r.get("question"))
           and not unplaced(store, r, now=now)]
    #: BRIEF 764 (2): nor a question he has answered, asked again.
    #: BRIEF 810: against the collect's one index of the answered pool, each
    #: question's words once a collect (`topics.twin_index`).
    if out:
        index = twin_index(store, cache=agenda.collect_cache())
        out = [(k, r) for k, r in out if not answered_twin(store, r, index=index)]
    out.sort(key=lambda kr: -curiosity.effective_salience(kr[1], now))
    return out


def agenda_items(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ) -> list[agenda.Item]:
    """BRIEF 449 (5): ONE item of origin `curiosity`, value 9, for the loudest
    asked-route question; none while this origin's last raise for him presses
    harder than the question wants (BRIEF 485 (3): `agenda.person_pressure`
    against `1 + effective_salience`, was once a day: a question at full
    salience clears an hour-old raise, a quiet one waits the half-life or more).

    The curiosity is the item's `store_key` (so 440's asked path closes it with
    `resolve(via="asked", source="turn:N")`) and its `family` (so 368's hold
    keeps it down after a raise he did not take up)."""
    from . import people

    rows = asked_rows(store, now=now)
    if not rows:
        return []
    target, _why = people.roster_key_for(store, HIM)
    state = agenda.load(store, now=now)
    key, row = rows[0]
    from . import curiosity

    want = 1.0 + curiosity.effective_salience(row, now)
    if agenda.person_pressure(state, origin=ORIGIN, target=target, now=now) > want:
        return []
    return [agenda.Item(subject=key, origin=ORIGIN, target=target,
                        best_moment=agenda.MOMENT_ANY, why=ORIGIN, store_key=key,
                        family=key)]


def _offer_asked(store: StoreLike, key: str, *, now: float, tz: str) -> int:
    for item in agenda_items(store, now=now, tz=tz):
        if item.store_key == key:
            ref, _created = agenda.offer(store, item, now=now)
            return 1 if ref else 0
    return 0


__all__ = [
    "ANSWERED_HL_FACTOR",
    "CONNECT_STRENGTH_UNIT",
    "HELD_BY",
    "MATCH_WANT",
    "OPPORTUNITY_HL_MAX_S",
    "W_OPPORTUNITY",
    "VIA_CONNECT",
    "half_life_s",
    "opportunity_held",
    "opportunity_pressure",
    "opportunity_want",
    "connected",
    "OPPORTUNITY_EVENT",
    "OPPORTUNITY_FIELD",
    "ORIGIN",
    "agenda_items",
    "classes_of",
    "live_opportunity",
    "look_topic",
    "looked",
    "matches",
    "route_of",
    "source_of",
    "tick",
]
