"""BRIEF 458: attention reaches the gate -- the mind's half.

The design of record is `docs/architecture/subconscious-design.md` section 7
("Attention, the missing seam", "Asking the gate now") and section 8. Until
this module nothing could add pressure to the gate except the gate refusing
something. Attention is the one seam that can: a `notice` from the subconscious
adds its strength to a TARGET (a person, a label, a want's id), the level
halves every five minutes and tops out at 20, and the strongest target above a
floor is offered to the gate as ONE candidate whose cheapest form is a look.
"Three small thoughts about the same mug add up to a look; one strong thought
can be worth a sentence."

THE ARITHMETIC IS ROUTE'S AND COOLING'S, NEVER A THIRD COPY. The half-life,
the floor and the cap are `route.decay_pressure` and `route.add_pressure`
(rules 126 and 127, the original's pressure numbers); the let-pass halving and
its day-long recovery are `cooling.cool` and `cooling.factor` (decision 119,
brief 310), kept in this row's own `cooling` table because `cooling`'s
functions take any state dict that holds one. Two spellings of a decay is how
two halves drift apart (`candidates.py`'s own header).

ONE WRITER, ONE READER. The row `mind.subconscious.attention` is written only
by the subconscious faculty (457) through `add`, `spend`, `let_pass` and
`answered`, and read by the gate through `candidates` and by `/health` through
`top`.

IT NEVER FIRES FOR A STRANGER OR FOR OVERHEARD SPEECH (decision 175, choice 2:
think only; section 8, "No identity, no fire"). The caller knows both facts and
says them as keyword flags; `add` and `connect` refuse and write nothing.

WHAT IS NOT HERE, AND WHY. This file is the mind's half, drafted on the
planning box while 452, 455, 459 and 457 were in flight in
`brain/src/brain/social/`. Nothing under `brain/` is edited by it.

WIRING, for the machine that finishes 458 (each entry is one site):

1. THE FIFTH SOURCE. `brain/social/moment.py` `_drain` (about :3437-3466)
   gains a fifth entry, `_attention_candidates`, beside its four: it calls
   `attention.candidates(store, now, scene)` and returns the list (zero or one
   `Candidate`, source `attention`). The candidate asks `RUNG_LOOK`; for a
   target not among the scene's people (`meta["look"] == "object"`) the look
   is 452's look-at-object `Glance`, for a person the existing glance. The
   gate performs exactly `lowest_rung` and nothing escalates (`candidates.py`,
   the field's note), so "a sound and then words" needs the rung picked from
   `value` against `moment.RUNG_COST` under the dampers; `rung_for` below is
   offered as the one place for that pick.
2. SPENT ON AN ACT. Where the gate writes `social.act` for a candidate of
   source `attention`, call `attention.spend(store, meta["target"], now=now)`;
   likewise for an agenda candidate of origin `connect` whose touched target
   holds attention.
3. LET-PASS. Where the act's outcome settles (326's outcome, the agenda's
   unanswered window, `cooling.WINDOW_S`), an attention or connect act with no
   turn of his inside the window calls `attention.let_pass(store, target,
   now=now)`; a turn inside it calls `attention.answered(...)`.
4. THE OPENING. `brain/social/rows.py` (:186-196, the closed kinds) gains the
   kind `noticed`, spelled `agenda.MOMENT_NOTICED`, and `scene.opening_row`
   (:446) writes one `social.opening` of that kind when `opens_now(kind,
   strength)` is true: strength from the thought, who or what from `touches`.
   `moment._opening_kind` must return `noticed` for such an opening, and
   `agenda.OPENING_MOMENTS` gains it in the same landing (it is held equal to
   `OPENING_KINDS` by test). `agenda.RAISE_MOMENTS` ALREADY admits it on this
   branch, so tests 375 (`THE_RAISE_MOMENTS_ARE_THE_ONES_THE_RAISER_ASKS_DUE_
   WITH`) and 376 (`THE_SCHEMAS_MOMENTS_ARE_THE_RAISERS_MOMENTS`) are red
   until `_opening_kind` returns it; whether `mind.say`'s schema offers
   `noticed` to the model is the finisher's ruling (376 holds the two sets
   equal today, and `say.SCHEMA` reads `RAISE_MOMENTS`).
5. THE WORDS FRAME (decision 141, never a want-less bid). A raise of source
   `attention` quotes `candidate.meta["why_text"]` (the thought) as the want;
   a raise of an agenda item of origin `connect` quotes the item's
   `event_text` (the thought, stored verbatim) and may name `why` (both row
   ids). `bid.cause_of` already carries `event_id` and `event_text`.
6. QUIET (459). Where 459's `quiet` is read at the gate, an attention or
   connect candidate is refused like any other act: asleep or quiet, nothing
   is offered. `candidates` here does not read it; the gate's own rule does.
7. THE SUBCONSCIOUS (457). A `notice` calls `add(...)` with `gain` the affect
   gain the gate already computes, and `identified=` and `overheard=` from
   the pass; a `connect` calls `connect(...)`; a strength of
   `OPENING_STRENGTH` or more, or any connect, then writes the opening of (4).
8. HEALTH. `/health`'s subconscious block gains `attention.top(store,
   now=now)` (three `{target, level}` rows), and `HEALTH_WRITES` gains its key.
9. 449's PURSUIT. `connect` spikes the touched curiosity; handing it to 449's
   pursuit as an opportunity is not done here (449 was not on this branch).
10. THE AUDIT ROW (personality.md 3.5) moves at the landing, not here.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from typing import Any

from . import agenda, cooling, curiosity, goals, intentions
from .candidates import QUEUE_TTL_S, Candidate
from .common import (
    StoreLike,
    append_ledger,
    as_float,
    as_int,
    iso,
    read_state,
    truncate,
    write_state,
)
from .route import PRESSURE_CAP, PRESSURE_HALFLIFE_S, add_pressure, decay_pressure

log = logging.getLogger(__name__)

WRITER = "mind.subconscious"
#: The state row, keyed by target. `{version, targets: {target: {level, at,
#: thought, fed, cite}}, cooling: {target: cooling's own row}}`.
STATE = "mind.subconscious.attention"
STATE_VERSION = 1

#: The half-life and the cap, NAMED here and never restated: both are route's
#: (`route.py:68-72`), and the arithmetic is route's two functions.
HALFLIFE_S = PRESSURE_HALFLIFE_S
CAP = PRESSURE_CAP

#: THE FLOOR A TARGET MUST REACH TO BE OFFERED. Above one notice of strength 3
#: (3.0) and under three of them inside a minute (about 8.4 after the decay
#: between them), which is the brief's own test: "three notices of strength 3
#: on one label produce a look candidate and one produces none". A starting
#: value, to be moved by reading `social.act`.
CANDIDATE_FLOOR = 6.0

#: The rung an attention candidate asks: a look. Rung 0 is the glance
#: (`curiosity.candidates`: "rung 0 cannot ask anything").
RUNG_LOOK = 0

#: A thought this strong, or any `connect`, asks the gate at once (section 7,
#: "Asking the gate now"); weaker thoughts wait for the next opening.
OPENING_STRENGTH = 7.0
KIND_NOTICE = "notice"
KIND_CONNECT = "connect"

#: The strength scale the subconscious speaks in (section 7: 0-10).
STRENGTH_MAX = 10.0

#: How many cited row ids one target keeps, newest last.
CITE_KEEP = 8
THOUGHT_CHARS = 160

#: THE CONNECT ORIGIN. Its shelf and base value live in `agenda`'s two tables
#: and are read from them here, so the tables are the numbers consulted.
CONNECT_ORIGIN = "connect"
CONNECT_SHELF_S = agenda.SHELF_LIFE_S[CONNECT_ORIGIN]
CONNECT_VALUE_BASE = agenda.VALUE_BY_ORIGIN[CONNECT_ORIGIN]
CONNECT_VALUE_PER_STRENGTH = 0.5
WHY_CHARS = 200

#: What a touched thing is, as `connect` resolved it.
TOUCH_CURIOSITY = "curiosity"
TOUCH_GOAL = "goal"
TOUCH_INTENTION = "intention"
#: The `armed.on` an intention armed by a connect carries. Not one of
#: `intentions`' openings on purpose: no ledger opening matched it, a thought
#: did, and a reader of the `armed` row can tell the two apart.
ARMED_ON_CONNECT = "connect"
#: The prefix of a goal's `heard` entry written by a connect. NOT one of
#: `goals.RAISED_PREFIX` or `goals.HEARD_PREFIX`: the robot noticed it, he did
#: not say it, and `goals._is_spoken` keeps reading it as not spoken.
NOTICED_PREFIX = "noticed: "

REFUSED_OVERHEARD = "overheard only"
REFUSED_UNIDENTIFIED = "unidentified"
REFUSED_NO_TARGET = "no target"
REFUSED_NO_STRENGTH = "no strength"
REFUSED_NO_THOUGHT = "no thought"
REFUSED_NOT_FOUND = "touches nothing open"
REFUSED_NO_ROWS = "two row ids are needed"


# ----------------------------------------------------------------- the state


def empty_state() -> dict[str, Any]:
    return {"version": STATE_VERSION, "targets": {}, cooling.STATE_KEY: {}}


def load(store: StoreLike) -> dict[str, Any]:
    """The row, or an empty one. Never raises (`read_state` fails open)."""
    state = read_state(store, STATE)
    if not isinstance(state, dict) or not isinstance(state.get("targets"), dict):
        return empty_state()
    if not isinstance(state.get(cooling.STATE_KEY), dict):
        state[cooling.STATE_KEY] = {}
    return state


def _decayed(row: Mapping[str, Any], name: str, *, now: float) -> float:
    """One stored number at `now`, through route's own decay (and its floor)."""
    value = as_float(row.get(name))
    if value <= 0.0:
        return 0.0
    at = row.get("at")
    last = as_float(at) if at is not None else None
    return decay_pressure({name: value}, float(now), last).get(name, 0.0)


def save(store: StoreLike, state: dict[str, Any], *, now: float) -> bool:
    """Write the row, FORGETTING what has decayed away: a target under route's
    floor whose cooling has recovered holds nothing (`cooling.prune`'s rule)."""
    keep: dict[str, Any] = {}
    for target, row in (state.get("targets") or {}).items():
        if not isinstance(row, Mapping):
            continue
        if _decayed(row, "level", now=now) > 0.0 \
                or cooling.factor(state, str(target), now=now) < 1.0:
            keep[str(target)] = dict(row)
    state["targets"] = keep
    cooling.prune(state, [t for t in keep if cooling.factor(state, t, now=now) < 1.0])
    state["version"] = STATE_VERSION
    state["updated_at"] = iso(now)
    return write_state(store, STATE, state, writer=WRITER)


# ------------------------------------------------------------- the four verbs


def add(store: StoreLike, target: str, strength: float, *, now: float,
        gain: float = 1.0, thought: str = "", cite: Sequence[Any] = (),
        identified: bool = True, overheard: bool = False) -> dict[str, Any]:
    """A `notice`: add `strength x gain` to this target's attention.

    `gain` is the affect gain the gate already computes (section 8: "Affect is
    a gain ... they never start one"), handed in and never read here. The
    addition counts for half after a let-pass, recovering over cooling's own
    half-life (`cooling.factor`). The level is decayed to `now` first and
    capped by route's `add_pressure`.

    REFUSED, AND NOTHING IS WRITTEN (brief 458 (7), decision 175): a pass
    started only by overheard speech; a target who is unidentified; no target;
    no strength. Returns `{ok, level, added, why}`.
    """
    name = str(target or "").strip()
    refusal = (REFUSED_OVERHEARD if overheard else REFUSED_UNIDENTIFIED if not identified
               else REFUSED_NO_TARGET if not name else "")
    amount = min(max(as_float(strength), 0.0), STRENGTH_MAX) * max(0.0, as_float(gain, 1.0))
    if not refusal and amount <= 0.0:
        refusal = REFUSED_NO_STRENGTH
    if refusal:
        return {"ok": False, "level": 0.0, "added": 0.0, "why": refusal}
    state = load(store)
    row = dict(state["targets"].get(name) or {})
    added = amount * cooling.factor(state, name, now=now)
    total = add_pressure({name: _decayed(row, "level", now=now)}, name, added)[name]
    #: THE THOUGHT THAT FED IT MOST: the largest addition still standing, each
    #: decayed at the level's own rate, so an old strong thought gives way to
    #: a newer one exactly as its share of the level does.
    standing = _decayed(row, "fed", now=now)
    words = truncate(str(thought or "").strip(), THOUGHT_CHARS)
    if words and added >= standing:
        row["thought"], row["fed"] = words, round(added, 4)
    else:
        row["fed"] = round(standing, 4)
    cited = [*(row.get("cite") or ()), *(as_int(c) for c in cite if as_int(c) > 0)]
    row["cite"] = list(dict.fromkeys(cited))[-CITE_KEEP:]
    row["level"], row["at"] = round(total, 4), round(float(now), 3)
    state["targets"][name] = row
    save(store, state, now=now)
    return {"ok": True, "level": total, "added": added, "why": ""}


def level(store: StoreLike, target: str, *, now: float) -> float:
    """This target's attention NOW: the stored level decayed to `now`."""
    row = load(store)["targets"].get(str(target or "").strip())
    return _decayed(row, "level", now=now) if isinstance(row, Mapping) else 0.0


def spend(store: StoreLike, target: str, *, now: float) -> bool:
    """An act on the target spends its attention to zero (brief 458 (2)). The
    cooling table is untouched: whether he answered is `let_pass`/`answered`."""
    state = load(store)
    name = str(target or "").strip()
    if name not in state["targets"]:
        return False
    state["targets"][name] = {**state["targets"][name], "level": 0.0, "fed": 0.0,
                              "thought": "", "cite": [], "at": round(float(now), 3),
                              "spent_at": round(float(now), 3)}
    return save(store, state, now=now)


def let_pass(store: StoreLike, target: str, *, now: float) -> float:
    """An attention or connect act was performed and no turn of his followed
    inside the agenda's unanswered window: the next additions to this target
    count for half (brief 458 (5)). `cooling.cool` is the one mechanism, so
    the floor, the step and the day's recovery are the agenda's. Returns the
    factor now."""
    name = str(target or "").strip()
    if not name:
        return 1.0
    state = load(store)
    cooling.cool(state, name, now=now)
    state["targets"].setdefault(name, {"level": 0.0, "at": round(float(now), 3)})
    save(store, state, now=now)
    return cooling.factor(state, name, now=now)


def answered(store: StoreLike, target: str, *, now: float) -> None:
    """A turn of his inside the window: the let-pass cooling is gone at once
    (`cooling.clear`, design 3.5's clause)."""
    name = str(target or "").strip()
    state = load(store)
    if name and name in (state.get(cooling.STATE_KEY) or {}):
        cooling.clear(state, name, now=now)
        save(store, state, now=now)


# ------------------------------------------------------ the gate and /health


def top(store: StoreLike, *, now: float, n: int = 3) -> list[dict[str, Any]]:
    """The `n` strongest targets and their levels now, for `/health`."""
    rows = [(str(t), _decayed(r, "level", now=now))
            for t, r in load(store)["targets"].items() if isinstance(r, Mapping)]
    rows = sorted((r for r in rows if r[1] > 0.0), key=lambda r: (-r[1], r[0]))
    return [{"target": t, "level": round(v, 3)} for t, v in rows[:max(0, int(n))]]


def rung_for(value: float, costs: Mapping[int, float],
             rungs: Sequence[int] = (4, 2, RUNG_LOOK)) -> int:
    """The dearest of words, a sound and a look that `value` clears, given the
    gate's own cost table. Offered to the fifth source (WIRING 1); nothing in
    this module calls it, because the costs and the dampers are the gate's."""
    for rung in rungs:
        if rung in costs and float(value) >= float(costs[rung]):
            return int(rung)
    return RUNG_LOOK


def candidates(store: StoreLike, now: float,
               scene: Mapping[str, Any] | None = None) -> list[Any]:
    """BRIEF 458 (2), the fifth source: AT MOST ONE `Candidate`, for the
    strongest target at or above `CANDIDATE_FLOOR`.

    `value` is the attention level, in the gate's units as it stands (route's
    cap of 20 is the scale design section 7 prices rungs on). `lowest_rung` is
    a look. `why` is a SLUG, `attention`, as on every producer
    (`candidates.pressure_key`: no words reach the key or the act row's
    `why`); the thought that fed the target most rides `meta["why_text"]`,
    367's field for a cause in the row's own words, which is what the words
    frame quotes as the want.

    `target` is a PERSON only when the attention target is one of the scene's
    people; a label or a want's id is carried in `meta["target"]` with
    `meta["look"] == "object"`, and the candidate's own target is None.
    """
    people: set[str] = set()
    if isinstance(scene, Mapping):
        people = {p["who"] for p in (scene.get("people") or ())
                  if isinstance(p, Mapping) and isinstance(p.get("who"), str)}
    best: tuple[float, str, Mapping[str, Any]] | None = None
    for name, row in load(store)["targets"].items():
        if not isinstance(row, Mapping):
            continue
        value = _decayed(row, "level", now=now)
        if value >= CANDIDATE_FLOOR and (best is None or value > best[0]):
            best = (value, str(name), row)
    if best is None:
        return []
    value, name, row = best
    person = name in people
    return [Candidate(
        source="attention", target=name if person else None, value=value,
        lowest_rung=RUNG_LOOK, shelf_life_s=min(HALFLIFE_S, QUEUE_TTL_S),
        why="attention",
        meta={"target": name, "look": "person" if person else "object",
              "why_text": str(row.get("thought") or ""),
              "cite": [as_int(c) for c in (row.get("cite") or ())]})]


def opens_now(kind: str, strength: float) -> bool:
    """Does this thought write a `noticed` opening at once? Any `connect`, or
    a strength of `OPENING_STRENGTH` or more (section 7); the caller has
    already refused an overheard-only pass."""
    return kind == KIND_CONNECT or as_float(strength) >= OPENING_STRENGTH


# ------------------------------------------------------------------- connect


def _touched(store: StoreLike, touches: str) -> str:
    """What `touches` names: an open curiosity, a goal, an open intention, or ""."""
    if touches in dict(curiosity.open_rows(store)):
        return TOUCH_CURIOSITY
    if goals.find(goals.load(store), touches) is not None:
        return TOUCH_GOAL
    for entry in intentions.load(store).get("intentions") or ():
        if isinstance(entry, Mapping) and str(entry.get("id")) == touches \
                and entry.get("status") == "open":
            return TOUCH_INTENTION
    return ""


def _goal_noticed(store: StoreLike, ident: str, thought: str, *, event_row: int,
                  now: float) -> bool:
    """The event onto the goal's `heard` list (441, 444): `{at, note, turn,
    row}` in the list's own entry shape, `turn` None because no turn of his
    carried it. No progress is written (s12: timing is not progress). The
    same event row is written once."""
    state = goals.load(store)
    goal = goals.find(state, ident)
    if goal is None:
        return False
    if any(isinstance(e, Mapping) and e.get("row") == int(event_row)
           for e in goal.get("heard") or ()):
        return True
    entry = {"at": iso(now), "turn": None, "row": int(event_row),
             "note": truncate(NOTICED_PREFIX + thought, goals.ENTRY_CHARS)}
    goal["heard"] = [*(goal.get("heard") or []), entry][-goals.HEARD_KEEP:]
    return bool(goals.save(store, state, now=now))


def _intention_armed(store: StoreLike, ident: str, *, event_row: int, now: float) -> bool:
    """Arm one open intention on this event, in `intentions.arm`'s own row
    shape (`armed: {on, ledger_id, at}`) with its own `armed` ledger row, so
    `intentions.agenda_items` offers it for `ARMED_SHELF_S` as for an opening."""
    state = intentions.load(store)
    for row in state.get("intentions") or ():
        if not isinstance(row, dict) or str(row.get("id")) != ident:
            continue
        if row.get("status") != "open" or intentions.in_refractory(row, now=now):
            return False
        if not intentions.armed_live(row, now=now):
            row["armed"] = {"on": ARMED_ON_CONNECT, "ledger_id": int(event_row),
                            "at": float(now)}
            intentions.save(store, state)
            append_ledger(store, intentions.LEDGER_SOURCE,
                          {"event": "armed", "id": ident, **row["armed"]},
                          writer=intentions.WRITER)
        return True
    return False


def connect_item(thought: str, *, strength: float, event_row: int, met_row: int,
                 target: str | None = None) -> agenda.Item:
    """THE ONE agenda item a `connect` offers (brief 458 (4)): the thought as
    the want, at `any`, worth 8 + 0.5 x strength for 300 s, its `why` citing
    BOTH rows (the event and the turn or want it met), bound to the event as a
    reaction is (`event_id`, `event_text`) so the frame can quote the thought."""
    words = truncate(str(thought or "").strip(), THOUGHT_CHARS)
    amount = min(max(as_float(strength), 0.0), STRENGTH_MAX)
    return agenda.Item(
        subject=words, origin=CONNECT_ORIGIN, target=target,
        best_moment=agenda.MOMENT_ANY,
        value_asked=CONNECT_VALUE_BASE + CONNECT_VALUE_PER_STRENGTH * amount,
        shelf_life_s=CONNECT_SHELF_S,
        why=truncate(f"event {int(event_row)} met {int(met_row)}: {words}", WHY_CHARS),
        event_id=str(int(event_row)), event_text=words)


def connect(store: StoreLike, *, touches: str, thought: str, strength: float,
            event_row: int, met_row: int, now: float, target: str | None = None,
            identified: bool = True, overheard: bool = False) -> dict[str, Any]:
    """A `connect`: this event meets something said, asked, wanted or intended.

    `touches` naming an open curiosity SPIKES it (`curiosity.spike`); naming a
    goal appends the event to its heard list; naming an open intention arms
    it. In each case ONE agenda item of origin `connect` is offered
    (`connect_item`), aimed at `target` -- him, when the touched thing is his
    words; the caller knows and says. Returns `{ok, kind, agenda_ref, created,
    opening, why}`; `opening` is True on success (any connect asks the gate at
    once) and the caller writes the opening.

    REFUSED, AND NOTHING IS WRITTEN: an overheard-only pass, an unidentified
    target, no thought, a missing row id, or a `touches` that names nothing
    open. A touch its own faculty refuses (a curiosity cooled by its
    refractory, an intention inside its refractory) offers no item either:
    the connection did not land, so there is nothing to bring up.
    """
    out: dict[str, Any] = {"ok": False, "kind": "", "agenda_ref": None,
                           "created": False, "opening": False, "why": ""}
    key = str(touches or "").strip()
    words = str(thought or "").strip()
    out["why"] = (REFUSED_OVERHEARD if overheard else REFUSED_UNIDENTIFIED if not identified
                  else REFUSED_NO_THOUGHT if not words
                  else REFUSED_NO_ROWS if as_int(event_row) <= 0 or as_int(met_row) <= 0
                  else REFUSED_NOT_FOUND if not key else "")
    if out["why"]:
        return out
    kind = _touched(store, key)
    if kind == TOUCH_CURIOSITY:
        landed = bool(curiosity.spike(store, key, now=now).get("ok"))
    elif kind == TOUCH_GOAL:
        landed = _goal_noticed(store, key, words, event_row=as_int(event_row), now=now)
    elif kind == TOUCH_INTENTION:
        landed = _intention_armed(store, key, event_row=as_int(event_row), now=now)
    else:
        out["why"] = REFUSED_NOT_FOUND
        return out
    out["kind"] = kind
    if not landed:
        out["why"] = f"the touched {kind} refused it"
        return out
    item = connect_item(words, strength=strength, event_row=as_int(event_row),
                        met_row=as_int(met_row), target=target)
    out["agenda_ref"], out["created"] = agenda.offer(store, item, now=now)
    out["ok"] = out["agenda_ref"] is not None
    out["opening"] = out["ok"]
    return out


__all__ = [
    "ARMED_ON_CONNECT",
    "CANDIDATE_FLOOR",
    "CAP",
    "CONNECT_ORIGIN",
    "CONNECT_SHELF_S",
    "CONNECT_VALUE_BASE",
    "CONNECT_VALUE_PER_STRENGTH",
    "HALFLIFE_S",
    "KIND_CONNECT",
    "KIND_NOTICE",
    "NOTICED_PREFIX",
    "OPENING_STRENGTH",
    "RUNG_LOOK",
    "STATE",
    "WRITER",
    "add",
    "answered",
    "candidates",
    "connect",
    "connect_item",
    "empty_state",
    "let_pass",
    "level",
    "load",
    "opens_now",
    "rung_for",
    "save",
    "spend",
    "top",
]
