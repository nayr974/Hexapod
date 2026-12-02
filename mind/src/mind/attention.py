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

THE WIRING (brief 458; the draft's ten sites, as landed):

1. THE FIFTH SOURCE: `brain/social/moment.py` `_drain` -> `_attention_candidates`
   -> `candidates(..., costs=RUNG_COST, damper=<the gate's dampers now>)`.
   A thing is looked at (452's `look.glance_for`, through `perform`'s
   `look_at`, 449's own look path); a person's rung is `rung_for(value - damper, costs)`.
2/3. SPENT AND COOLED: `MomentTask._note_attention` after `perform` calls
   `note_act` for a performed act of source `attention` or origin `connect`;
   `settle` (the subconscious job's every run) judges each check with
   `cooling.settle` -- no turn of his inside `cooling.WINDOW_S` halves the
   next additions, a turn clears it. `let_pass`/`answered` are its two halves.
4. THE OPENING: `brain/social/rows.py` `OPENING_NOTICED`; the subconscious
   writes one through `scene.opening_row` when `opens_now`; `_opening_kind`
   returns it; `agenda.OPENING_MOMENTS` and `RAISE_MOMENTS` hold it (and so
   `mind.say`'s schema offers it, test 376).
5. THE WORDS FRAME: the candidate's `meta["subject"]` is the thought, and a
   connect item's decision `subject` is its `event_text` (`moment._want_subject`).
6. QUIET (459): no subconscious pass runs quiet, `_initiate` drains nothing
   quiet, and `bid.initiate` refuses every rung quiet.
7. THE SUBCONSCIOUS: `Subconscious.attend` (notice -> `add` with
   `affect_gain`; connect -> `connect` with `meets` as its second row).
8. HEALTH: `/health.subconscious.attention` is `top`.
9. 449's PURSUIT: a connect touching a curiosity is `pursuit.connected` --
   the same opportunity a word match writes (`via: connect`), so its route
   runs: a look at the thing, or the asked route's one item.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from typing import Any

from . import agenda, cooling, curiosity, goals, intentions, pursuit
from .candidates import QUEUE_TTL_S, Candidate, ref_for
from .common import (
    StoreLike,
    as_float,
    as_int,
    iso,
    read_state,
    truncate,
    write_state,
)
from .gate import mood_gain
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
#: THE RULING (2026-11-12): a connect's value is CAPPED so it never outranks an
#: intention (`agenda.VALUE_BY_ORIGIN["intention"]`, 12), which is a promise.
#: 8 + 0.5 x 10 would be 13. Held under the intention's value by test.
CONNECT_VALUE_CAP = 11.5
WHY_CHARS = 200
#: The source an attention candidate carries, and the origin its cooling
#: checks are logged under.
ATTENTION_SOURCE = "attention"
#: Where this row's settled let-pass checks are logged: the subconscious's own
#: ledger source (`brain.mind_loop.subconscious.LEDGER_SOURCE`, held equal by
#: test), so the agenda's `agenda.cooled` readers under `social` never count an
#: attention target as an agenda topic.
LEDGER_SOURCE = "appraiser"
#: `{agenda ref: {target, at}}`: which attention target a connect's agenda item
#: is about, so the act on that item spends and cools THAT target. Kept for the
#: item's shelf and the unanswered window after it.
CONNECTS_KEY = "connects"
CONNECTS_KEEP_S = 2 * agenda.SHELF_LIFE_S["connect"] + cooling.WINDOW_S

#: What a touched thing is, as `connect` resolved it.
TOUCH_CURIOSITY = "curiosity"
TOUCH_GOAL = "goal"
TOUCH_INTENTION = "intention"
#: BRIEF 458 (4): what it met was HIS WORDS (a turn under HE SAID): nothing to
#: spike, append or arm; the one item is aimed at him.
TOUCH_WORDS = "his words"
#: The `armed.on` an intention armed by a connect carries. Not one of
#: `intentions`' openings on purpose: no ledger opening matched it, a thought
#: did, and a reader of the `armed` row can tell the two apart.
ARMED_ON_CONNECT = "connect"
#: The prefix of a goal's `heard` entry written by a connect: `goals`' own
#: (the ruling moved the append into `goals.noticed`).
NOTICED_PREFIX = goals.NOTICED_PREFIX

REFUSED_OVERHEARD = "overheard only"
REFUSED_UNIDENTIFIED = "unidentified"
REFUSED_NO_TARGET = "no target"
REFUSED_NO_STRENGTH = "no strength"
REFUSED_NO_THOUGHT = "no thought"
REFUSED_NOT_FOUND = "touches nothing open"
REFUSED_NO_ROWS = "two row ids are needed"
#: BRIEF 728b (item 15): a connect whose event is a turn that is not his words
#: (an overheard line) names nothing the line could be about: no ground can
#: quote it (`telling.his_turn`), so it stays a thought and offers no item.
REFUSED_NOT_HIS = "its event is no words of his"


def _ref(value: Any) -> Any:
    """A row id as its caller holds it: a positive ledger id (int, or digits),
    or a ref such as `t412` (a turn) or a want's key. "" for anything else."""
    if isinstance(value, bool):
        return ""
    if isinstance(value, int):
        return value if value > 0 else ""
    text = str(value or "").strip()
    if text.isdigit():
        return int(text) if int(text) > 0 else ""
    return text


def affect_gain(readiness: float) -> float:
    """SECTION 8, "Affect is a gain": the mood's readiness scales a notice, it
    never starts one. `1 + gate.mood_gain(readiness)` -- rule 138's term, the
    one the inner voice's route already computes -- floored at 0, so a low
    mood can damp a thought to nothing and never turn it negative."""
    return max(0.0, 1.0 + mood_gain(as_float(readiness)))


# ----------------------------------------------------------------- the state


def empty_state() -> dict[str, Any]:
    return {"version": STATE_VERSION, "targets": {}, cooling.STATE_KEY: {}}


def load(store: StoreLike) -> dict[str, Any]:
    """The row, or an empty one. Never raises (`read_state` fails open)."""
    state = read_state(store, STATE)
    if not isinstance(state, dict) or not isinstance(state.get("targets"), dict):
        return empty_state()
    if not isinstance(state.get(cooling.STATE_KEY), dict):
        #: BRIEF 579: on the caller's own copy of the one row; what the
        #: social read-ahead served is a shared snapshot.
        state = {**state, cooling.STATE_KEY: {}}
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
    #: A COOLED TARGET KEEPS ITS COOLING whether or not it still holds a level:
    #: a spent target holds none, and its let-pass is exactly what must last.
    cooled = [str(k) for k in (state.get(cooling.STATE_KEY) or {})
              if cooling.factor(state, str(k), now=now) < 1.0]
    cooling.prune(state, sorted({*cooled,
                                 *(t for t in keep
                                   if cooling.factor(state, t, now=now) < 1.0)}))
    connects = state.get(CONNECTS_KEY)
    state[CONNECTS_KEY] = {
        str(ref): dict(row) for ref, row in (connects.items()
                                             if isinstance(connects, Mapping) else ())
        if isinstance(row, Mapping) and float(now) - as_float(row.get("at")) <= CONNECTS_KEEP_S}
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
    if not _spent(state, name, now=now):
        return False
    return save(store, state, now=now)


def _spent(state: dict[str, Any], name: str, *, now: float) -> bool:
    if name not in state["targets"]:
        return False
    state["targets"][name] = {**state["targets"][name], "level": 0.0, "fed": 0.0,
                              "thought": "", "cite": [], "at": round(float(now), 3),
                              "spent_at": round(float(now), 3)}
    return True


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


def target_of(store: StoreLike, *, target: str = "", agenda_id: str = "") -> str:
    """The attention target an act was about: the candidate's own, or for an
    agenda item of origin `connect` the thing its connect touched (`connect`
    records it by the item's ref). "" when the act was about no target."""
    name = str(target or "").strip()
    if name or not agenda_id:
        return name
    row = (load(store).get(CONNECTS_KEY) or {}).get(ref_for(str(agenda_id)))
    return str(row.get("target") or "").strip() if isinstance(row, Mapping) else ""


def note_act(store: StoreLike, *, now: float, target: str = "", agenda_id: str = "",
             origin: str = ATTENTION_SOURCE, session_id: str = "",
             spoken: bool = False) -> str:
    """BRIEF 458 (2) and (5), THE ACT SITE'S ONE CALL: an act performed on an
    attention candidate, or on a connect's agenda item, SPENDS that target to
    zero and arms ONE response check in this row's cooling table
    (`cooling.note_raise`, the agenda's own watcher, window `cooling.WINDOW_S`).
    `settle` judges it: no turn of his inside the window halves the next
    additions (`cooling.cool`), a turn clears it (`cooling.clear`). `spoken`
    is whether the act put words to him (BRIEF 571 (a): only then may his
    overheard turn answer it). Returns the target, or "" when the act was
    about none."""
    name = target_of(store, target=target, agenda_id=agenda_id)
    if not name:
        return ""
    state = load(store)
    _spent(state, name, now=now)
    cooling.note_raise(store, state, key=name, ident=name, origin=str(origin or ""),
                       session_id=str(session_id or ""), now=float(now),
                       spoken=bool(spoken))
    save(store, state, now=now)
    return name


def settle(store: StoreLike, *, now: float,
           ledger_source: str = LEDGER_SOURCE) -> list[dict[str, Any]]:
    """Every let-pass check whose window has closed, judged by `cooling.settle`
    over this row's own table -- one mechanism, no second copy. Returns what
    settled; saves only when something did."""
    state = load(store)
    settled = cooling.settle(store, state, now=now, ledger_source=ledger_source)
    if settled:
        save(store, state, now=now)
    return settled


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
               scene: Mapping[str, Any] | None = None, *,
               costs: Mapping[int, float] | None = None,
               damper: float = 0.0) -> list[Any]:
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

    THE RUNG (brief 458 (2)). A thing is looked at: `lowest_rung` is the look
    (452's look-at-object glance). A PERSON's rung is the gate's ordinary
    arithmetic: `rung_for(value - damper, costs)`, the dearest of words, a
    sound and a look that the value clears with the gate's dampers taken off
    first, so words need the level to clear rung 4's cost under every damper
    then standing. `costs` and `damper` are the gate's, handed in; without
    them a person gets the look too.

    THE WANT (decision 141). The thought rides `meta["subject"]` as well, so
    the gate prices it as a want (`empty_bid.has_want`) and the words frame
    quotes it; a target with no thought is a want-less look.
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
    rung = (rung_for(value - max(0.0, float(damper)), costs)
            if person and costs else RUNG_LOOK)
    thought = str(row.get("thought") or "")
    return [Candidate(
        source=ATTENTION_SOURCE, target=name if person else None, value=value,
        lowest_rung=rung, shelf_life_s=min(HALFLIFE_S, QUEUE_TTL_S),
        why="attention",
        meta={"target": name, "look": "person" if person else "object",
              "why_text": thought, "subject": thought,
              "cite": [c for c in (_ref(c) for c in (row.get("cite") or ())) if c]})]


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


def _not_his_turn(store: StoreLike, ref: Any) -> bool:
    """BRIEF 728b (item 15): `ref` is a turn (`t<id>`) that is not his words,
    read as the frame's grounds read it (`telling.his_turn`). A ledger event
    is not judged here. Never raises (an unread turn is not refused)."""
    if not is_turn_ref(ref):
        return False
    try:
        from . import telling

        rows = store.query("turns", where={"id": int(str(ref)[1:])}, limit=1)
        if not rows:
            return False
        return telling.his_turn(store, str(ref)[1:]) is None
    except Exception:  # noqa: BLE001
        log.warning("attention: the connect's event turn was not read", exc_info=True)
        return False


def is_turn_ref(ref: Any) -> bool:
    """`t<id>`: a turn under HE SAID (457's `meets` vocabulary)."""
    text = str(ref or "")
    return len(text) > 1 and text[0] == "t" and text[1:].isdigit()


def connect_item(thought: str, *, strength: float, event_row: Any, met_row: Any,
                 target: str | None = None, name: str = "",
                 family: str = "") -> agenda.Item:
    """THE ONE agenda item a `connect` offers (brief 458 (4)): the thought as
    the want, at `any`, worth 8 + 0.5 x strength CAPPED at 11.5 (the ruling:
    never above an intention) for 300 s, its `why` citing BOTH rows (the event
    and the turn or want it met), bound to the event as a reaction is
    (`event_id`, `event_text`) so the frame can quote the thought.

    **BRIEF 697c (2): THE ITEM IS NAMED BY THE WANT IT MEETS** (`name`: the
    met want's own words, `subconscious.want_name`), and the connect's
    sentence is kept as its why. 697 B's second sort had connect thoughts as
    names ("he clarifies the voice is Allison's"). With no name (a caller
    before 697c), the thought, as before.

    **BRIEF 716 (b): A CONNECT THAT MET A CURIOSITY IS FILED UNDER IT**
    (`family`, the curiosity's key): its raise names that curiosity
    (`agenda.met_curiosity`), so his reply closes it as it would the
    curiosity's own raise, and its family cools with it. 11-30 22:24Z the
    connect on `...-4756bfac` carried neither, and his "When did you ask
    that?" could close nothing."""
    words = truncate(str(thought or "").strip(), THOUGHT_CHARS)
    named = truncate(str(name or "").strip(), THOUGHT_CHARS) or words
    amount = min(max(as_float(strength), 0.0), STRENGTH_MAX)
    event, met = _ref(event_row), _ref(met_row)
    return agenda.Item(
        subject=named, origin=CONNECT_ORIGIN, target=target,
        best_moment=agenda.MOMENT_ANY,
        value_asked=min(CONNECT_VALUE_CAP,
                        CONNECT_VALUE_BASE + CONNECT_VALUE_PER_STRENGTH * amount),
        shelf_life_s=CONNECT_SHELF_S,
        why=truncate(f"event {event} met {met}: {words}", WHY_CHARS),
        event_id=str(event), event_text=named, family=str(family or ""))


def connect(store: StoreLike, *, thought: str, strength: float, event_row: Any,
            met_row: Any, now: float, touches: str = "", target: str | None = None,
            about: str = "", identified: bool = True,
            overheard: bool = False, name: str = "", unmet: bool = False) -> dict[str, Any]:
    """A `connect`: this event meets something said, asked, wanted or intended.

    `met_row` is 457's `meets` (the ruling): the turn it met (`t<id>`) or the
    want's row. `touches` is the faculty row the want resolved to, when it was
    one: naming an open curiosity hands it to 449's pursuit as an opportunity
    (`pursuit.connected`: the spike, the stamp, the route); naming a goal
    appends the event to its heard list (`goals.noticed`); naming an open
    intention arms it (`intentions.arm_on`). A connect that met HIS WORDS
    needs no row: nothing is spiked, the item is aimed at him (`target`). In
    each case ONE agenda item of origin `connect` is offered (`connect_item`).
    `about` is the attention target the thought was about (the thing), kept by
    the item's ref so the act on it spends and cools that target (`note_act`).

    Returns `{ok, kind, agenda_ref, created, opening, why}`; `opening` is True
    on success (any connect asks the gate at once) and the caller writes it.

    **BRIEF 715 (ii): `unmet`** -- the pass named a want, but its thought is
    under the meaning floor (`subconscious.CONNECT_MEET_FLOOR`): it touches no
    row, its item is named by its own thought, and its `met_row` is the event.

    REFUSED, AND NOTHING IS WRITTEN: an overheard-only pass, an unidentified
    target, no thought, a missing row id, or a `touches` that names nothing
    open (and a connect with no `touches` that did not meet his words), or an
    event that is a turn not of his words (728b: an overheard line). A touch
    its own faculty refuses (a curiosity cooled by its refractory, an intention
    inside its refractory) offers no item either: the connection did not
    land, so there is nothing to bring up.
    """
    out: dict[str, Any] = {"ok": False, "kind": "", "agenda_ref": None,
                           "created": False, "opening": False, "why": ""}
    key = str(touches or "").strip()
    words = str(thought or "").strip()
    event, met = _ref(event_row), _ref(met_row)
    out["why"] = (REFUSED_OVERHEARD if overheard else REFUSED_UNIDENTIFIED if not identified
                  else REFUSED_NO_THOUGHT if not words
                  else REFUSED_NO_ROWS if not event or not met
                  else REFUSED_NOT_FOUND if not key and not is_turn_ref(met) and not unmet
                  else REFUSED_NOT_HIS if _not_his_turn(store, event)
                  else "")
    if out["why"]:
        return out
    kind = _touched(store, key) if key and not unmet else TOUCH_WORDS
    if kind == TOUCH_CURIOSITY:
        #: BRIEF 458 (4): HANDED TO 449's PURSUIT as an opportunity (the spike
        #: is the opportunity's own), so the question's route runs.
        handed = pursuit.connected(store, key, label=str(about or "").strip(),
                                   event_id=event, now=now, strength=strength)
        out["pursuit"] = handed
        landed = bool(handed.get("ok"))
    elif kind == TOUCH_GOAL:
        landed = goals.noticed(store, key, words, event_row=event, now=now) is not None
    elif kind == TOUCH_INTENTION:
        landed = intentions.arm_on(store, key, on=ARMED_ON_CONNECT, ledger_id=event,
                                   now=now)
    elif kind == TOUCH_WORDS:
        landed = True
    else:
        out["why"] = REFUSED_NOT_FOUND
        return out
    out["kind"] = kind
    if not landed:
        out["why"] = f"the touched {kind} refused it"
        return out
    item = connect_item(words, strength=strength, event_row=event, met_row=met,
                        target=target, name="" if unmet else name,
                        family=key if kind == TOUCH_CURIOSITY else "")
    out["agenda_ref"], out["created"] = agenda.offer(store, item, now=now)
    out["ok"] = out["agenda_ref"] is not None
    out["opening"] = out["ok"]
    thing = str(about or "").strip()
    if out["ok"] and thing:
        state = load(store)
        connects = dict(state.get(CONNECTS_KEY) or {})
        connects[str(out["agenda_ref"])] = {"target": thing, "at": round(float(now), 3)}
        state[CONNECTS_KEY] = connects
        save(store, state, now=now)
    return out


__all__ = [
    "ATTENTION_SOURCE",
    "CONNECTS_KEY",
    "CONNECT_VALUE_CAP",
    "LEDGER_SOURCE",
    "TOUCH_WORDS",
    "affect_gain",
    "is_turn_ref",
    "note_act",
    "settle",
    "target_of",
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
