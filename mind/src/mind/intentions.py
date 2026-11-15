"""Intentions: the robot's own "when X, do Y", and the reconcile of what
someone else said they would do.

`docs/rules/mind-faculties.md` s8. Two ledgers with one word between them, and
the rules are explicit that they are not the same thing:

* `intentions.json` -- **the robot's own** conditional intentions
  (`intentions.py`). State `mind.intentions`, ledger source `intentions`
  (migration 0008).
* `iv_intents_durable.json` -- **what someone else said they would do**,
  captured by the inner-voice router and reconciled by becoming's
  `integrate_intents` (s4.5). That ledger is already in the store as
  `mind.route_intents_durable` (task 14, `mind/route.py`, rule 147) and its
  rows are `ledger` rows with `source = "intent"`. `reconcile_durable` below is
  becoming's integrator for it, and its OWN row stays the route's, because the
  row it reconciles is the route's.

**TASK 315: THE ONE CROSSING BETWEEN THEM, AND IT IS A PROMOTION.** The two
ledgers stay two, and `promote_durable` writes a row of THIS module's from each
still-open durable entry, under this module's own source. Before it, the write
and the read had never met: the extraction ran nightly and reconciled into
`mind.route_intents_durable`, while `agenda_items`, `fired`, `sweep` and the
console's intentions page all read `mind.intentions`, which had never existed on
this robot (results 263 section 4.5). The durable key is NOT dropped and is not
an unread key -- `brain/context/self_block.py::_intent` renders section 6 line
13 from its oldest open row on every turn -- so it stays the archive it already
is and the promotion leaves it open.

Migration 0007's header drew the same line for `intent` ("the *spoken* intent
... emphatically NOT soma's robot on/off intent"); 0008 draws it once more
between `intent` and `intentions`.

The speaker gate is the interesting rule
----------------------------------------

"the quote rides only if the source turn resolves to `ryan` via
`speaker_bindings` (direct `speaker == ryan` or the latest binding with
`seq_floor ≤ seq`); DB error → not verified" (`intentions.py:233-262,305-306`),
Ryan-approved 2026-07-02: "the fired ask renders HIS words, never the model's
paraphrase", and hardened to fail closed on 2026-07-03. The port keeps both
halves: the store's `speaker_bindings` table is the resolver, and every failure
path -- a missing row, an unreadable table, a name that is not `ryan`, a
binding that cannot say which turns it speaks for -- leaves `speaker_verified`
false and the quote off.

The floor half of that gate was **inert from the port until migration 0013**:
it read a `seq_floor` column `speaker_bindings` did not have, so a binding
written at 03:00 could claim a turn spoken at 02:00. The column exists now and
every writer of a binding sets it.

Extraction bug 1 is fixed here too: D3 lists `intentions.py mint-from-lived`
among the children that used wall-clock now. Both entry points take the target
date and every age is measured from it.
"""

from __future__ import annotations

import datetime as _dt
import json as _json
import logging
import re as _re
from collections.abc import Mapping, Sequence
from datetime import date as _date
from typing import Any

from . import agenda
from . import route as route_engine
from .becoming import (
    FACULTY_TIMEOUT_S,
    call_json,
    record_gap,
    ref_epoch,
    sized_deadline_s,
    stamp_integrated,
)
from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    as_int,
    epoch,
    local_date,
    pressure,
    read_state,
    slug,
    truncate,
    write_state,
)
from .digest import Digest

log = logging.getLogger("mind.intentions")

WRITER = "mind.intentions"
STATE = "mind.intentions"
LEDGER_SOURCE = "intentions"
DURABLE_STATE = route_engine.DURABLE_STATE
DURABLE_MEMBER = route_engine.DURABLE_MEMBER
DURABLE_LEDGER_SOURCE = route_engine.LEDGER_SOURCE

# --------------------------------------------------------------- constants

#: s8, `intentions.py:41,183-198`: "no immortal triggers" (2026-06-16).
MAX_AGE_DAYS = 14
#: s8, `intentions.py:42,61-70`: "a blunt tail-slice could drop an OPEN
#: intention", which is why the cap keeps every open row and slices only the
#: rest. `2 × 24`, verbatim.
KEEP_NON_OPEN = 2 * 24
#: s8, `intentions.py:104-147`.
DEFAULT_REFRACTORY_S = 3600.0
DO_CHARS = 300
ID_CHARS = 48
NOTE_CHARS = 200
QUOTE_CHARS = 200
#: s8, `intentions.py:216-230,265-314`: the mint's whole shape. "(#5) passive,
#: fired only as a NOTE hint" (2026-06-30).
MINT_PER_RUN = 1
MINT_LIVED_WINDOW = 8
MINT_ACTION_CHARS = 110
MINT_REFRACTORY_S = 86400.0
#: **BRIEF 486 (seconds): THE REFRACTORY IS PRESSURE** (decisions 83 and 187).
#: A row inside `trigger.refractory_s` of its last firing was refused whatever
#: it wanted (`DEFAULT_REFRACTORY_S` 3600, `MINT_REFRACTORY_S` 86400). Now the
#: firing leaves `REFRACT_W` halving every half-life -- the row's own
#: refractory, capped at `REFRACT_HL_MAX_S` (12 h) so a day-long one halves in
#: hours (`refractory_pressure`) -- against its want (`intention_want`): 1.0,
#: or `ARMED_WANT` while the opening it waited for is fresh. A plain row waits
#: about one half-life; an armed one clears it sooner. The agenda's own raise
#: pressure (485) still presses the item it was raised as.
REFRACT_W = 2.0
REFRACT_HL_MAX_S = 12 * 3600.0
PLAIN_WANT = 1.0
ARMED_WANT = 1.5
MINT_EXPIRES_DAYS = 14
MINT_PERSON = "ryan"
#: s4.5, intents: the durable ledger's own numbers.
DURABLE_MAX_AGE_DAYS = 14
DURABLE_HISTORY_KEEP = 10
DURABLE_OPEN_KEEP = 20
#: The rules do not record `intentions.py`'s model timeout; becoming's 90 s is
#: used, because the mint runs inside becoming's pass and is priced with it
#: (`becoming.py:51-52`).
MODEL_TIMEOUT_S = 90.0
MODEL_MAX_TOKENS = 300

STATUSES = ("open", "fired", "expired", "cancelled")
FIRE_MODES = ("once", "recurring")
ORIGINS = ("resident", "self")
STAKES = ("task", "relational")

MINT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "intention": {
            "type": ["object", "null"],
            "properties": {
                "turn_id": {"type": "string"},
                "classes": {"type": "array", "items": {"type": "string"}},
                "verbs": {"type": "array", "items": {"type": "string"}},
                "action": {"type": "string"},
            },
            "required": ["turn_id", "classes", "verbs", "action"],
        },
    },
    "required": ["intention"],
}

RECONCILE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "done": {"type": "array", "items": {"type": "string"}},
        "due": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["done", "due"],
}


# ------------------------------------------------------------------- rows


def empty_state() -> dict[str, Any]:
    return {"intentions": []}


def load(store: StoreLike) -> dict[str, Any]:
    row = read_state(store, STATE)
    return dict(row) if isinstance(row, Mapping) and row.get("intentions") is not None \
        else empty_state()


def save(store: StoreLike, state: Mapping[str, Any]) -> bool:
    return write_state(store, STATE, state, writer=WRITER)


#: **THE SENTENCE FIELD, BESIDE THE WRITER** (262 amendment). An
#: intention's sentence is what it means to DO; `new_intention` writes it at
#: `:186` as `truncate(do, DO_CHARS)`. The console imports this rather than
#: carrying a second copy of the name.
SENTENCE_FIELD = "do"


def intention_id(do: str) -> str:
    """s8: "id (slug of `do`, ≤48)"."""
    return slug(do)[:ID_CHARS]


def new_intention(do: str, *, date: str, now: float, trigger: Mapping[str, Any] | None = None,
                  fire_mode: str = "once", origin: str = "resident",
                  stakes: str = "task", created_by: str = "mind",
                  quote: str = "", speaker_verified: bool = False,
                  intention_id_override: str | None = None) -> dict[str, Any]:
    """s8, `intentions.py:124-129`: the record, every field, defaulted."""
    trigger = dict(trigger or {})
    trigger.setdefault("kind", "event")
    trigger.setdefault("verbs", [])
    trigger.setdefault("classes", [])
    trigger.setdefault("refractory_s", DEFAULT_REFRACTORY_S)
    return {
        "id": intention_id_override or intention_id(do),
        "do": truncate(do, DO_CHARS),
        "trigger": trigger,
        "fire_mode": fire_mode if fire_mode in FIRE_MODES else "once",
        "origin": origin if origin in ORIGINS else "resident",
        "stakes": stakes if stakes in STAKES else "task",
        "created_by": created_by,
        "status": "open",
        "created_at": date,
        "created_ts": now,
        "last_fired_ts": None,
        "fired_count": 0,
        "quote": truncate(quote, QUOTE_CHARS) if quote else "",
        "speaker_verified": bool(speaker_verified),
    }


def add(store: StoreLike, intention: Mapping[str, Any]) -> dict[str, Any]:
    """s8: "idempotent by id (replace, keep fired_count)"."""
    state = load(store)
    rows = list(state.get("intentions") or ())
    row = dict(intention)
    for index, existing in enumerate(rows):
        if existing.get("id") == row.get("id"):
            row["fired_count"] = as_int(existing.get("fired_count"))
            rows[index] = row
            break
    else:
        rows.append(row)
    state["intentions"] = cap(rows)
    save(store, state)
    append_ledger(store, LEDGER_SOURCE,
                  {"event": "add", "id": row.get("id"), "origin": row.get("origin"),
                   "do": row.get("do"),
                   #: BRIEF 445: the turn or pass that meant it.
                   "source": row.get("source") or row.get("created_by")}, writer=WRITER)
    return row


# ------------------------------------------------- the robot's own (445)

#: BRIEF 445, design 6.3: "triggers must be perceivable ... actions must be
#: doable". The closed set of openings the robot can perceive, each with the
#: phrase the On-my-mind block renders (`blocks._trigger_text` reads
#: `classes`). A clock time is not here on purpose: openings, not clocks.
WHEN_ARRIVES = "he_arrives"
WHEN_LEAVES = "he_leaves"
WHEN_ENDS = "conversation_ends"
WHEN_NEW_OBJECT = "new_object"
WHEN_MUSIC = "music_starts"
WHENS: dict[str, str] = {
    WHEN_ARRIVES: "Ryan arriving",
    WHEN_LEAVES: "Ryan leaving",
    WHEN_ENDS: "the conversation ending",
    WHEN_NEW_OBJECT: "something new in the room",
    WHEN_MUSIC: "music starting",
}
#: The doable acts, as the first word of `do`. `ask`, `say` and `tell` are owed
#: to a person (relational: they wait for him to be attending); the rest take
#: any opening.
DOABLE = ("look", "say", "tell", "ask", "play", "search")
RELATIONAL_ACTS = ("say", "tell", "ask")
#: A `when` that reads as a clock or a calendar, so the refusal can say why.
CLOCK_RE = _re.compile(
    r"\d|\b(am|pm|o'?clock|noon|midnight|tomorrow|tonight|today|morning|afternoon"
    r"|evening|night|hour|hours|minute|minutes|later|monday|tuesday|wednesday"
    r"|thursday|friday|saturday|sunday|week|weekend)\b", _re.IGNORECASE)
#: How long an arming stays offerable on the agenda. Past it the opening has
#: gone and the intention waits for the next one.
ARMED_SHELF_S = 1800.0
#: A scrobble is MUSIC STARTING only once the last scrobble's pressure is
#: under `MUSIC_WANT`; a track change inside a session is not an opening.
#: **BRIEF 484 (12): PRESSURE, NOT A 1800 s GAP** (decisions 83 and 187): the
#: last scrobble leaves `MUSIC_W` halving every `MUSIC_HL_S` (the old gap), so
#: after one track the next start waits the old 30 minutes. Nobody takes a
#: scrobble up, so it has no answered half-life. Working values.
MUSIC_W = 2.0
MUSIC_HL_S = 1800.0
MUSIC_WANT = 1.0
#: Ledger rows the matcher scans per call; the cursor resumes after the last.
ARM_BATCH = 500
#: The ledger rows the five openings are read from (brief 445 (3)). Spelled
#: here because `mind` imports neither `brain` nor `perception`.
EV_ENTER = "person.enter"
EV_LEAVE = "person.leave"
EV_ARMED = "mind.inner_life.armed"
EV_ENDED_TRIGGER = "conversation_ended"
EV_NOVEL = "seen_activity.novel"
EV_SCROBBLE = "scrobble"
CURSOR = "cursor"
MUSIC_SEEN = "music_seen_at"


def refusal(do: Any, when: Any) -> str | None:
    """Why `do`/`when` is not an intention, or None. The boundary, once."""
    text = " ".join(str(do or "").split())
    if not text:
        return "`do` is empty: say the act, starting with " + ", ".join(DOABLE)
    if len(text) > DO_CHARS:
        return f"`do` is longer than {DO_CHARS} characters"
    verb = slug(text).split(" ", 1)[0]
    if verb not in DOABLE:
        return (f"`do` must start with a doable act ({', '.join(DOABLE)}); "
                f"{verb!r} is not one")
    key = str(when or "").strip()
    if key in WHENS:
        return None
    if CLOCK_RE.search(key):
        return ("a clock time is refused: an intention waits for an opening, not a clock; "
                "`when` is one of " + ", ".join(WHENS))
    return f"`when` must be one of {', '.join(WHENS)}; {key!r} is not"


def intention_for(do: str, when: str, *, now: float, source: str,
                  fire_mode: str = "once", tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """The row for a validated `do`/`when`. Call `refusal` first."""
    text = " ".join(str(do).split())
    verb = slug(text).split(" ", 1)[0]
    trigger: dict[str, Any] = {"kind": "event", "on": when, "classes": [WHENS[when]],
                               "verbs": [], "refractory_s": DEFAULT_REFRACTORY_S}
    if when in (WHEN_ARRIVES, WHEN_LEAVES):
        trigger["person"] = MINT_PERSON
    row = new_intention(
        text, date=_local_day(now, tz), now=now, trigger=trigger, fire_mode=fire_mode,
        origin="self", stakes="relational" if verb in RELATIONAL_ACTS else "task",
        created_by=source)
    row["source"] = source
    return row


def intend(store: StoreLike, do: Any, when: Any, *, now: float, source: str,
           tz: str = DEFAULT_TZ) -> tuple[dict[str, Any] | None, str | None]:
    """BRIEF 445: the robot's own "when X, do Y", validated and written by `add`.

    Returns `(row, None)` or `(None, why)`. `source` is the turn or the pass
    that meant it (`turn:<run_id>`, `inner_life:<run_id>`). The matcher's
    cursor starts HERE when it has none, so an event that landed before the
    intention was formed cannot fire it.
    """
    why = refusal(do, when)
    if why is not None:
        return None, why
    row = intention_for(str(do), str(when), now=now, source=source, tz=tz)
    if load(store).get(CURSOR) is None:
        _start_cursor(store)
    return add(store, row), None


def _local_day(now: float, tz: str) -> str:
    return local_date(now, tz)


def _start_cursor(store: StoreLike) -> int:
    try:
        rows = store.query("ledger", order="id desc", limit=1)
    except Exception:  # noqa: BLE001 - no cursor is a fresh start, not a crash
        return 0
    newest = as_int(rows[0].get("id")) if rows else 0
    state = load(store)
    state[CURSOR] = newest
    save(store, state)
    return newest


#: "when he's next free, ask about the mic" -> ("he's next free", "ask about the mic").
WHEN_DO_RE = _re.compile(r"^\s*when(?:ever)?\s+(?P<when>[^,;]+?)\s*[,;]\s*(?:then\s+)?"
                         r"(?P<do>.+?)\s*[.!?]?\s*$", _re.IGNORECASE)
#: The phrase families each opening is heard in, checked in this order.
WHEN_PHRASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (WHEN_MUSIC, ("music", "song", "track", "playing", "plays")),
    (WHEN_NEW_OBJECT, ("something new", "new object", "new thing", "appears", "shows up in")),
    (WHEN_LEAVES, ("leaves", "leave", "goes out", "heads out", "steps out", "is gone")),
    (WHEN_ARRIVES, ("arrives", "comes in", "comes back", "gets back", "is back", "returns",
                    "walks in", "next see", "next here", "sits down")),
    (WHEN_ENDS, ("free", "done", "finished", "finishes", "not busy", "not mid", "wraps up",
                 "conversation ends", "stops talking", "between takes", "break")),
)


def parse_when_do(text: str) -> tuple[str, str] | None:
    """A sentence of the shape "when X, do Y" as `(when, do)`, or None.

    None when it is not that shape, when X names no opening the robot can
    perceive (a clock is not one), or when Y is not a doable act -- and then the
    sentence is what it was before 445: a question, for curiosity.
    """
    match = WHEN_DO_RE.match(str(text or ""))
    if not match:
        return None
    said, do = match.group("when").lower(), match.group("do").strip()
    if CLOCK_RE.search(said):
        return None
    for when, phrases in WHEN_PHRASES:
        if any(p in said for p in phrases):
            return (when, do) if refusal(do, when) is None else None
    return None


def _is_him(payload: Mapping[str, Any]) -> bool:
    key = str(payload.get("key") or "")
    named = key.split(":", 1)[1] if key.startswith("id:") else ""
    return MINT_PERSON in (slug(named), slug(payload.get("identity")))


def opening_of(payload: Mapping[str, Any]) -> str | None:
    """The opening a ledger row is, or None. Music is handled in `arm`."""
    event = payload.get("event")
    if event == EV_ENTER and _is_him(payload):
        return WHEN_ARRIVES
    if event == EV_LEAVE and _is_him(payload):
        return WHEN_LEAVES
    if event == EV_ARMED and payload.get("trigger") == EV_ENDED_TRIGGER:
        return WHEN_ENDS
    if event == EV_NOVEL:
        return WHEN_NEW_OBJECT
    if event == EV_SCROBBLE:
        return WHEN_MUSIC
    return None


def arm(store: StoreLike, *, now: float) -> list[str]:
    """BRIEF 445 (3): match the openings logged since the cursor to open intentions.

    An open row whose `trigger.on` is the opening, not already armed and not
    inside its refractory, is ARMED (`armed: {on, ledger_id, at}`) and one
    `armed` ledger row is written; `agenda_items` then offers it for
    `ARMED_SHELF_S`. The cursor moves over every row scanned. Returns the ids
    armed. Never raises.
    """
    state = load(store)
    cursor = state.get(CURSOR)
    if cursor is None:
        _start_cursor(store)
        return []
    try:
        scanned = store.query("ledger", where={"id": {">": as_int(cursor)}},
                              order="id asc", limit=ARM_BATCH)
    except Exception:  # noqa: BLE001 - a missed read is the next tick's
        log.warning("intentions: the openings could not be read", exc_info=True)
        return []
    if not scanned:
        return []
    rows = [r for r in (state.get("intentions") or ()) if isinstance(r, dict)]
    armed: list[str] = []
    for entry in scanned:
        payload = entry.get("json")
        if isinstance(payload, str):
            try:
                payload = _json.loads(payload)
            except ValueError:
                payload = None
        if not isinstance(payload, Mapping):
            continue
        opening = opening_of(payload)
        if opening == WHEN_MUSIC:
            at = epoch(entry.get("ts")) or now
            last = as_float(state.get(MUSIC_SEEN))
            state[MUSIC_SEEN] = at
            if last and pressure(last, now=at, weight=MUSIC_W,
                                 half_life=MUSIC_HL_S) >= MUSIC_WANT:
                continue
        if opening is None:
            continue
        for row in rows:
            if row.get("status") != "open" or row.get("armed"):
                continue
            if (row.get("trigger") or {}).get("on") != opening or \
                    in_refractory(row, now=now, armed=True):
                continue
            row["armed"] = {"on": opening, "ledger_id": as_int(entry.get("id")), "at": now}
            armed.append(str(row.get("id")))
    state[CURSOR] = as_int(scanned[-1].get("id"))
    save(store, state)
    for ident in armed:
        row = next(r for r in rows if str(r.get("id")) == ident)
        append_ledger(store, LEDGER_SOURCE, {"event": "armed", "id": ident, **row["armed"]},
                      writer=WRITER)
    return armed


def arm_on(store: StoreLike, ident: str, *, on: str, ledger_id: object,
           now: float) -> bool:
    """BRIEF 458 (4): arm ONE open intention on an event a `connect` named, in
    `arm`'s own row shape (`armed: {on, ledger_id, at}`) with its own `armed`
    ledger row, so `agenda_items` offers it for `ARMED_SHELF_S` exactly as for
    a logged opening. `on` names what armed it (a connect is not one of the
    openings, and a reader of the row can tell the two apart).

    False for an id that is not open or is inside its refractory; True when it
    is armed now or already was."""
    state = load(store)
    for row in state.get("intentions") or ():
        if not isinstance(row, dict) or str(row.get("id")) != str(ident):
            continue
        if row.get("status") != "open" or in_refractory(row, now=now, armed=True):
            return False
        if not armed_live(row, now=now):
            row["armed"] = {"on": str(on), "ledger_id": ledger_id,
                            "at": float(now)}
            save(store, state)
            append_ledger(store, LEDGER_SOURCE,
                          {"event": "armed", "id": str(ident), **row["armed"]},
                          writer=WRITER)
        return True
    return False


def match_openings(store: StoreLike, *, now: float, offer: bool = True,
                   tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """BRIEF 445 (3), the mind loop's call: arm, then put each armed row on the
    agenda AT ONCE (`agenda.offer`) rather than at the next ten-minute collect,
    so an arrival is an opening while he is still arriving. `offer` is False on
    a box whose agenda nobody raises (the speech knob off)."""
    armed = arm(store, now=now)
    offered = 0
    if armed and offer:
        for item in agenda_items(store, now=now, tz=tz):
            if item.subject in armed:
                ref, _created = agenda.offer(store, item, now=now)
                offered += 1 if ref else 0
    return {"armed": len(armed), "offered": offered}


def armed_live(row: Mapping[str, Any], *, now: float) -> bool:
    armed = row.get("armed")
    return isinstance(armed, Mapping) and now - as_float(armed.get("at")) <= ARMED_SHELF_S


def closed_with(store: StoreLike, ident: str, *, turn: int | None,
                run_id: str = "") -> dict[str, Any] | None:
    """BRIEF 445: the fired intention names the turn that carried it."""
    state = load(store)
    for row in state.get("intentions") or ():
        if row.get("id") != ident:
            continue
        row["closed_turn"] = turn
        row["closed_run"] = run_id
        save(store, state)
        append_ledger(store, LEDGER_SOURCE, {"event": "closed", "id": ident, "turn": turn,
                                             "run_id": run_id, "status": row.get("status")},
                      writer=WRITER)
        return row
    return None


def cap(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """s8: every open row, plus the most recent non-open up to 48 in total."""
    open_rows = [dict(r) for r in rows if r.get("status") == "open"]
    other = [dict(r) for r in rows if r.get("status") != "open"]
    other.sort(key=lambda r: as_float(r.get("created_ts")))
    budget = max(0, KEEP_NON_OPEN - len(open_rows))
    return open_rows + other[-budget:] if budget else open_rows


def refractory_half_life(row: Mapping[str, Any]) -> float:
    """BRIEF 486: the row's refractory as a half-life, capped at
    `REFRACT_HL_MAX_S`; zero or less is the faculty's default (as 315)."""
    refractory = as_float((row.get("trigger") or {}).get("refractory_s"))
    if refractory <= 0:
        refractory = DEFAULT_REFRACTORY_S
    return min(refractory, REFRACT_HL_MAX_S)


def refractory_pressure(row: Mapping[str, Any], *, now: float) -> float:
    """BRIEF 486: what the row's last firing leaves on offering it again. PURE."""
    last = as_float(row.get("last_fired_ts"))
    if not last:
        return 0.0
    return pressure(last, now=now, weight=REFRACT_W, half_life=refractory_half_life(row))


def intention_want(row: Mapping[str, Any], *, now: float, armed: bool | None = None) -> float:
    """BRIEF 486: the row's want against its refractory pressure: `ARMED_WANT`
    while the opening it waited for is fresh (or `armed` says it is being
    armed now), else `PLAIN_WANT`. PURE."""
    live = armed_live(row, now=now) if armed is None else armed
    return ARMED_WANT if live else PLAIN_WANT


def in_refractory(row: Mapping[str, Any], *, now: float, armed: bool | None = None) -> bool:
    """Is this row inside the refractory its last firing stamped?

    **TASK 315: THE FIELD WAS WRITTEN AND NOTHING READ IT.** `fired` has
    stamped `last_fired_ts` since the port and `new_intention` has defaulted
    `trigger.refractory_s` to 3600 s, and a census of this tree found NO reader
    of either -- so design 6.3's "the refractory stamped before the act so
    nothing fires twice" was a write with no consumer, which is the same shape
    as the defect this task exists to close one layer up. This is the reader,
    and `agenda_items` below is its one caller: an intention inside its
    refractory is not offered, so a `recurring` one cannot be raised twice in
    an hour.

    A row that has never fired is never in refractory. A refractory of zero or
    less -- which `new_intention` cannot produce but a model-minted trigger
    could -- falls back to the faculty's own default rather than meaning "no
    refractory at all", because a trigger that asked for none is a trigger that
    did not answer.

    BRIEF 486: "inside" is now the firing's pressure over the row's want
    (`refractory_pressure` against `intention_want`), not a window.
    """
    return refractory_pressure(row, now=now) > intention_want(row, now=now, armed=armed)


def agenda_items(store: StoreLike, *, now: float,
                 tz: str = DEFAULT_TZ) -> list[agenda.Item]:
    """TASK 137 E1: the OPEN intentions, as agenda items.

    **THE SUBJECT IS THE ID, NEVER `do` AND NEVER `quote`.** `do` is a sentence and
    `quote` is RYAN'S OWN WORDS (`:195`, up to 200 chars of them). The id is
    already `slug(do)[:48]` (`intention_id`), so the item is joinable back to this
    row without a second copy of his phrasing existing anywhere -- and the agenda's
    ledger rows carry the id, which is why this matters beyond tidiness.

    **A RELATIONAL INTENTION ASKS FOR ATTENTION; A TASK ONE TAKES ANY OPENING.**
    `stakes` is this faculty's own distinction ("task" or "relational", `:57-60`),
    and something owed to a person belongs in a moment where that person is
    actually attending rather than at an ambient gate.

    **TASK 315: AN OPEN ROW INSIDE ITS REFRACTORY IS NOT OFFERED.** `in_refractory`
    above is the reader `last_fired_ts` and `trigger.refractory_s` never had; a
    `recurring` intention therefore comes off the agenda for its refractory and
    comes back when it lapses, which is design 6.3's "nothing fires twice" with
    a consumer rather than only a stamp.

    No `must_by` is set, because this faculty has no deadline field: `MAX_AGE_DAYS`
    is a sweep horizon, not a promise to the person, and reading it as one would
    turn every open intention into an obligation worth 30. When a faculty gains a
    real must-by, it passes it here and the item becomes an obligation by that one
    field.
    """
    state = load(store)
    out: list[agenda.Item] = []
    for row in state.get("intentions") or ():
        if row.get("status") != "open":
            continue
        #: TASK 315: a row inside its refractory is open and NOT available, and
        #: this is the one place that distinction is acted on.
        if in_refractory(row, now=now):
            continue
        #: BRIEF 445: a row that waits for an opening (`trigger.on`) is offered
        #: only while an opening it matched is fresh (`arm`); a row with no
        #: opening (a promoted or minted one) takes any, as before.
        if (row.get("trigger") or {}).get("on") and not armed_live(row, now=now):
            continue
        ident = str(row.get("id") or "")
        if not ident:
            continue
        relational = row.get("stakes") == "relational"
        out.append(agenda.Item(
            subject=ident,
            origin="intention",
            target=None,
            best_moment=agenda.MOMENT_ATTENTIVE if relational else agenda.MOMENT_ANY,
            why="intention",
            #: BRIEF 445: an armed row is on the agenda while its opening lasts.
            shelf_life_s=ARMED_SHELF_S if row.get("armed") else None,
        ))
    return out


def fired(store: StoreLike, ident: str, *, now: float, note: str = "") -> dict[str, Any] | None:
    """s8: "stamps ts, count, note[:200]; `once` → status `fired`"."""
    state = load(store)
    for row in state.get("intentions") or ():
        if row.get("id") != ident:
            continue
        row["last_fired_ts"] = now
        row["fired_count"] = as_int(row.get("fired_count")) + 1
        row["note"] = truncate(note, NOTE_CHARS)
        #: BRIEF 445: the opening is spent by the firing.
        row.pop("armed", None)
        if row.get("fire_mode") == "once":
            row["status"] = "fired"
        save(store, state)
        append_ledger(store, LEDGER_SOURCE,
                      {"event": "fired", "id": ident, "count": row["fired_count"],
                       "note": row["note"], "at": now}, writer=WRITER)
        return row
    return None


def sweep(store: StoreLike, target_date: _date, *, tz: str = DEFAULT_TZ) -> list[str]:
    """s8: an open intention older than 14 days, or past `expires_ts`, expires.

    Measured from the **target date**, not from wall-clock now: a window that
    ran late must expire what was old on the night it is summarising.
    """
    day = target_date.isoformat()
    horizon = ref_epoch(target_date, tz=tz)
    state = load(store)
    expired: list[str] = []
    for row in state.get("intentions") or ():
        if row.get("status") != "open":
            continue
        age_days = _age_days(row.get("created_at"), day, row.get("created_ts"), horizon)
        expires = as_float((row.get("trigger") or {}).get("expires_ts"))
        if age_days > MAX_AGE_DAYS or (expires and horizon > expires):
            row["status"] = "expired"
            expired.append(str(row.get("id")))
    if expired:
        state["intentions"] = cap(list(state.get("intentions") or ()))
        save(store, state)
        append_ledger(store, LEDGER_SOURCE,
                      {"event": "sweep", "date": day, "expired": expired}, writer=WRITER)
    return expired


def _age_days(created_at: Any, day: str, created_ts: Any, horizon: float) -> float:
    try:
        return float((_dt.date.fromisoformat(day)
                      - _dt.date.fromisoformat(str(created_at))).days)
    except (TypeError, ValueError):
        stamp = as_float(created_ts)
        return (horizon - stamp) / 86400.0 if stamp else 0.0


# ------------------------------------------------------------ speaker gate


#: `brain/turn/binder.py`'s `SPEAKER_KEY_SEP` and `binding_key`, duplicated
#: rather than imported because the mind package declares **no dependencies**
#: (`mind/pyproject.toml`) and has never imported the brain. Pinned equal to
#: the brain's by a test, the same way `tools/enrolment.NAME_RE` is pinned
#: equal to `mind_loop/presence`'s.
SPEAKER_KEY_SEP = ":"

#: `<speaker_epoch>:<turn_seq>:<speaker_N>`, pinned equal to the brain's.
SPEAKER_KEY_RE = _re.compile(r"^(?P<epoch>[^:]+):(?P<seq>[0-9]+):(?P<tag>[^:]+)$")


def _turn_seq(raw: Any) -> int | None:
    """`turns.turn_seq` as the key spells it, or None. The brain's twin."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        value = raw
    elif isinstance(raw, float):
        if not raw.is_integer():
            return None
        value = int(raw)
    elif isinstance(raw, str):
        text = raw.strip()
        if not text.isdigit():
            return None
        value = int(text)
    else:
        return None
    return value if value >= 0 else None


def binding_key(speaker: Any, speaker_epoch: Any, turn_seq: Any) -> str | None:
    """`speaker_bindings.key`: `"<speaker_epoch>:<turn_seq>:<speaker_N>"`, or None.

    The diarizer's ids **cannot be relied on across an utterance boundary** --
    the evidence points both ways and neither reading is established -- so the
    key names the turn and assumes neither. See `brain/turn/binder.py` for the
    whole argument. None means "there is no key here", and this gate then
    answers False, which is the fail-closed it already promises.
    """
    tag = str(speaker or "").strip()
    if not tag:
        return None
    if SPEAKER_KEY_SEP in tag:
        return tag if SPEAKER_KEY_RE.match(tag) else None
    epoch = str(speaker_epoch or "").strip()
    if not epoch or SPEAKER_KEY_SEP in epoch:
        return None
    seq = _turn_seq(turn_seq)
    if seq is None:
        return None
    return f"{epoch}{SPEAKER_KEY_SEP}{seq}{SPEAKER_KEY_SEP}{tag}"


def speaker_is_ryan(store: StoreLike, turn: Mapping[str, Any]) -> bool:
    """s8's E5c gate, fail-closed. "the fired ask renders HIS words".

    Direct: the turn's own `speaker` resolves to `ryan`. Indirect: the
    `speaker_bindings` row for that speaker tag names `ryan` and its binding is
    not newer than the turn (`seq_floor ≤ seq`, so a binding written after the
    turn does not retroactively claim it). Any error is False.

    **The floor half of that sentence did nothing until migration 0013.** The
    row had no `seq_floor` column, so the field was always `None` and every
    binding claimed every turn -- including turns spoken before the person had
    been identified at all. 0013 adds the column, every writer of a binding
    sets it (`RunEngine.bind_speaker`, the face binder's unnamed branch, the
    console's relabel route), and a row that still has none does not verify.

    **Task 34 Part C.2: the indirect half reads the triple.** The turn row
    carries `speaker_epoch` and `turn_seq` beside `speaker`, and the three
    together are the binding's key. **The bare-tag fallback is gone**: it was
    the one read left in this tree that could reach an inheritable key, and an
    inheritable key is how a stranger's sentence gets quoted back to Ryan as
    his own. The two rows on this robot that had such keys have had their
    names cleared (migration 0014), so removing the fallback changes no answer
    it could give today and closes the shape for good.

    With the turn in the key the floor test below is a tautology on every row
    a live writer produces -- `seq_floor` IS the turn in the key -- and it is
    kept rather than dropped, because it is the rule as `mind-faculties.md` s8
    writes it, it still refuses a row that arrives with no floor at all, and a
    fixture or a future writer that disagrees with itself should not be
    believed.
    """
    speaker = str(turn.get("speaker") or "").strip()
    if not speaker:
        return False
    if slug(speaker) == MINT_PERSON:
        return True
    key = binding_key(speaker, turn.get("speaker_epoch"), turn.get("turn_seq"))
    if key is None:
        return False
    try:
        row = store.get("speaker_bindings", key)
    except Exception:  # noqa: BLE001 - "DB error → not verified"
        return False
    if not row:
        return False
    if slug(row.get("name")) != MINT_PERSON:
        return False
    floor = row.get("seq_floor")
    if floor is None:
        # Fail closed, which is what the rule says in its own words: "the
        # latest binding with `seq_floor <= seq`" is not satisfied by a row
        # that has no floor -- it cannot be compared, so it has not been met.
        # The permissive reading here until migration 0013 was the port's
        # compromise with a column that did not exist; every writer of a
        # binding sets it now and 0013 backfilled the rows that predate it, so
        # a row without one is a fixture or a bug, and neither should put a
        # stranger's sentence in front of Ryan as his own.
        return False
    return as_int(floor) <= as_int(turn.get("turn_seq"))


# ------------------------------------------------------------- the mint


def lived_plans(store: StoreLike, target_date: _date, *,
                limit: int = MINT_LIVED_WINDOW) -> list[dict[str, Any]]:
    """s15's lived ledger, read as `state.mind.lived` when something writes it.

    There is no lived-capture engine in task 18 (s15 is unported: `lived` is
    first in becoming's RUN_ORDER and has no owner in this slice), so this
    returns []. It is a function rather than a `None` so the mint's own rules
    -- newest eight, un-minted, live plans only -- are testable against a
    fixture today and against the engine when it lands.
    """
    del target_date
    row = read_state(store, "mind.lived")
    if not isinstance(row, Mapping):
        return []
    plans = [dict(p) for p in (row.get("rows") or ())
             if isinstance(p, Mapping) and p.get("type") == "plan"
             and not p.get("fulfilled") and not p.get("minted")]
    plans.sort(key=lambda p: as_float(p.get("ts")))
    return plans[-limit:]


def mint_messages(plans: Sequence[Mapping[str, Any]], digest: Digest) -> list[dict[str, str]]:
    """s8's mint prompt: at most one intention, and it must cite a listed plan."""
    body = [
        f"Today: {digest.day_summary}",
        "",
        "Things Ryan said he would do:",
        *(f"- [{p.get('turn_id')}] {p.get('statement')}" for p in plans),
        "",
        "If exactly one of these is worth quietly keeping in mind, answer with"
        f" it: the turn_id it came from, the cue classes and verbs to watch for,"
        f" and an action of at most {MINT_ACTION_CHARS} characters. Otherwise"
        " answer with null.",
    ]
    return [{"role": "system", "content":
             "You keep at most one of someone else's stated plans in mind, as a"
             " quiet reminder to yourself, never as a task you took on."},
            {"role": "user", "content": "\n".join(body)}]


def accept_mint(payload: Mapping[str, Any] | None,
                plans: Sequence[Mapping[str, Any]]) -> dict[str, Any] | None:
    """s8: "dropped unless it cites a listed plan and has terms"."""
    if not isinstance(payload, Mapping):
        return None
    row = payload.get("intention")
    if not isinstance(row, Mapping):
        return None
    turn_id = str(row.get("turn_id") or "")
    cited = next((p for p in plans if str(p.get("turn_id")) == turn_id), None)
    if cited is None:
        return None
    terms = [t for t in (*(row.get("classes") or ()), *(row.get("verbs") or ())) if slug(t)]
    action = truncate(str(row.get("action") or "").strip(), MINT_ACTION_CHARS)
    if not terms or not action:
        return None
    return {"turn_id": turn_id, "plan": cited, "action": action,
            "classes": [str(c) for c in (row.get("classes") or ()) if slug(c)],
            "verbs": [str(v) for v in (row.get("verbs") or ()) if slug(v)]}


def nightly_mint(store: StoreLike, digest: Any, target_date: _date, *,
                 tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """s4.5's `self_intentions`: `intentions.py mint-from-lived`, target-dated.

    The sweep runs first and always -- it is deterministic and its whole reason
    is that nothing here becomes immortal -- and the mint runs only when there
    are lived plans to mint from.
    """
    day = target_date.isoformat()
    now = ref_epoch(target_date, tz=tz)
    d = Digest.of(store, digest, target_date)
    expired = sweep(store, target_date, tz=tz)
    plans = lived_plans(store, target_date)
    if not plans:
        gap = "no lived-capture engine in this slice (rules s15): nothing to mint from"
        record_gap(store, "self_intentions", gap)
        stamp_integrated(store, "self_intentions", now)
        return {"ok": True, "expired": expired, "minted": None, "gap": gap, "date": day}

    mint = mint_messages(plans, d)
    payload, why = call_json(
        digest, mint, MINT_SCHEMA, schema_name="intention",
        deadline_s=sized_deadline_s(mint, MODEL_MAX_TOKENS, floor=MODEL_TIMEOUT_S),
        max_tokens=MODEL_MAX_TOKENS,
        consumer="intentions.mint",
    )
    if payload is None:
        record_gap(store, "self_intentions", why)
        return {"ok": False, "error": why, "expired": expired, "date": day}
    accepted = accept_mint(payload, plans)
    if accepted is None:
        stamp_integrated(store, "self_intentions", now)
        return {"ok": True, "expired": expired, "minted": None,
                "why": "the answer cited no listed plan, or carried no terms", "date": day}

    plan = accepted["plan"]
    verified = speaker_is_ryan(store, plan.get("turn") or plan)
    row = new_intention(
        accepted["action"], date=day, now=now,
        trigger={"kind": "event", "verbs": accepted["verbs"], "classes": accepted["classes"],
                 "refractory_s": MINT_REFRACTORY_S, "person": MINT_PERSON,
                 "expires_ts": now + MINT_EXPIRES_DAYS * 86400.0},
        fire_mode="once", origin="self", stakes="relational",
        created_by=f"lived:{accepted['turn_id']}",
        quote=str(plan.get("quote") or "") if verified else "",
        speaker_verified=verified,
        intention_id_override=f"self-lived-{accepted['turn_id']}",
    )
    add(store, row)
    stamp_integrated(store, "self_intentions", now)
    outcome = {"ok": True, "expired": expired, "minted": row["id"],
               "speaker_verified": verified, "date": day}
    append_ledger(store, LEDGER_SOURCE, {"event": "mint", **outcome}, writer=WRITER)
    return outcome


# ----------------------------------------------------- the durable ledger


def durable_rows(store: StoreLike) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    row = read_state(store, DURABLE_STATE)
    state = dict(row) if isinstance(row, Mapping) else {}
    rows = [dict(r) for r in (state.get(DURABLE_MEMBER) or ()) if isinstance(r, Mapping)]
    for index, entry in enumerate(rows):
        entry.setdefault("id", f"{slug(entry.get('intent') or entry.get('text'))[:ID_CHARS]}"
                               or f"durable-{index}")
        entry.setdefault("status", "open")
    return state, rows


#: TASK 315: `created_by` on a promoted row, so the mind's own ledger says
#: which durable entry it came from and a reader can join the two ledgers
#: without parsing the sentence.
PROMOTED_FROM = "durable"


def promote_durable(store: StoreLike, rows: Sequence[Mapping[str, Any]], *,
                    day: str, now: float) -> list[str]:
    """TASK 315: each still-open durable intent, as one of this faculty's rows.

    **THE WRITE AND THE READ THAT NEVER MET.** The extraction runs
    (`mind_loop/residents.extract_intents`, `BRAIN_MIND_INTENT` on by default)
    and `reconcile_durable` below reconciles what it wrote, but both of them
    only ever touched `mind.route_intents_durable` -- while `agenda_items`,
    `fired`, `sweep` and the console's intentions page all read
    `mind.intentions`, which **had never existed** on this robot (absent from
    `state` all-time, 0 ledger rows under source `intentions`; results 263
    section 4.5, re-measured 2026-10-30). `add` had one production caller,
    `nightly_mint`, and it is unreachable: `lived_plans` reads `mind.lived`,
    which nothing writes, so the mint returns before it. This function is the
    crossing, and `add` now has a caller that runs.

    **THE DURABLE KEY IS NOT DROPPED, AND IT IS NOT AN UNREAD KEY EITHER.**
    `brain/context/self_block.py::_intent` renders section 6 line 13 ("Holding
    an intent") from its oldest OPEN row on every turn, and `route.add_durable`
    is its live writer; what results 263 found was that no console DOMAIN route
    reads it. It stays exactly as it is -- the record of **what somebody else
    said they would do**, which migrations 0007 and 0008 both insist is not the
    same ledger as the robot's own -- and a promotion READS it and leaves it
    open. So it is the archive it already is, and the robot's own intention is a
    separate row with its own lifecycle.

    **ACCEPTED MEANS STILL OPEN.** The caller hands this the rows the reconcile
    left open: a `resolved` one was decided done tonight and must not arrive on
    the agenda as something still to do, and an `expired` one is five weeks old.

    **THE ROW IS DATED THE DAY IT WAS SAID.** `created_at` is the durable
    entry's own `date`, not the night that promoted it, because `sweep` measures
    `MAX_AGE_DAYS` from `created_at`: dating it tonight would give a commitment
    made thirteen days ago a fresh fourteen, and "no immortal triggers" is s8's
    own rule for this field.

    The id is `intention_id(do)` -- deliberately NOT an override. `agenda.as_row`
    stores `slug(subject)`, so only an already-slugged id survives the trip to
    the raise site, which is where `fired` has to find this row again by it.
    """
    promoted: list[str] = []
    for entry in rows:
        if entry.get("status") != "open":
            continue
        do = str(entry.get("intent") or entry.get("text") or "").strip()
        if not do:
            continue
        said_on = str(entry.get("date") or "").strip() or day
        stamp = as_float(entry.get("ts")) or now
        row = new_intention(
            do, date=said_on, now=stamp,
            #: No `person` and no `expires_ts`. The trigger's `person` has no
            #: reader in this tree and `agenda_items` targets nobody, so design
            #: 6.3's "an unknown actor triggers nothing aimed at a person" holds
            #: without a field to keep in step; `MAX_AGE_DAYS` from `created_at`
            #: is already this faculty's horizon and a second one beside it is a
            #: second number to hold equal.
            trigger={"kind": "event", "verbs": [], "classes": [],
                     "refractory_s": DEFAULT_REFRACTORY_S},
            #: `once`, because a stated commitment is done once; `resident`,
            #: because somebody else stated it; `relational`, because it is owed
            #: to a person and `agenda_items` reads that as asking for a moment
            #: where they are actually attending.
            fire_mode="once", origin="resident", stakes="relational",
            created_by=f"{PROMOTED_FROM}:{entry.get('id')}",
        )
        promoted.append(str(add(store, row).get("id")))
    return promoted


def reconcile_durable(store: StoreLike, digest: Any, target_date: _date, *,
                      tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """s4.5's `intents`: becoming's reconcile of the durable intent ledger.

    The rule verbatim: "open items older than 14 days → `expired`
    deterministically; if none open, keep the last 10 non-open and return; else
    one call `{done:[ids], due:[ids]}` from summary+events; done → `resolved` +
    `resolved_on`, due → `due: true`; write last 10 history + last 20 open".

    RRRobot wrote this file with no lock, and recorded why: "the IV daemon
    appends without a lock; at 03:15 a race is vanishingly unlikely". The port
    does not need the excuse -- the store is one writer -- but the row is still
    the route's, so this reads and writes `mind.route_intents_durable` and its
    ledger rows carry `source = "intent"`, not this module's own source.
    """
    day = target_date.isoformat()
    now = ref_epoch(target_date, tz=tz)
    d = Digest.of(store, digest, target_date)
    state, rows = durable_rows(store)

    expired: list[str] = []
    for row in rows:
        if row.get("status") != "open":
            continue
        stamp = as_float(row.get("ts"))
        age = (now - stamp) / 86400.0 if stamp else _age_days(row.get("date"), day, None, now)
        if age > DURABLE_MAX_AGE_DAYS:
            row["status"] = "expired"
            row["resolved_on"] = day
            expired.append(str(row.get("id")))

    open_rows = [r for r in rows if r.get("status") == "open"]
    done: list[str] = []
    due: list[str] = []
    if not open_rows:
        kept = [r for r in rows if r.get("status") != "open"][-DURABLE_HISTORY_KEEP:]
        state[DURABLE_MEMBER] = kept
        write_state(store, DURABLE_STATE, state, writer=WRITER)
        stamp_integrated(store, "intents", now)
        #: TASK 315: `promoted` is on EVERY outcome, including this one. A key
        #: that appears only on some nights is a parser surprise, and an empty
        #: list here is a reading ("nothing was open to promote") rather than
        #: the absence of one.
        return {"ok": True, "date": day, "expired": expired, "done": [], "due": [],
                "open": 0, "promoted": [], "why": "nothing open"}

    reconcile = [
        {"role": "system", "content":
         "These are things someone said they would do. From today's record"
         " alone, say which are done and which are due now. Nothing else."},
        {"role": "user", "content": "\n".join([
            f"Day: {d.day_summary}",
            "Events: " + "; ".join(d.events[:12]),
            "",
            *(f"- [{r.get('id')}] {r.get('speaker')}: {r.get('intent') or r.get('text')}"
              f" ({r.get('when_hint')})" for r in open_rows),
        ])},
    ]
    payload, why = call_json(
        digest,
        reconcile,
        RECONCILE_SCHEMA, schema_name="intents",
        deadline_s=sized_deadline_s(reconcile, MODEL_MAX_TOKENS, floor=MODEL_TIMEOUT_S),
        max_tokens=MODEL_MAX_TOKENS,
        consumer="intents.reconcile",
    )
    if payload is None:
        record_gap(store, "intents", why)
    else:
        done = [str(i) for i in (payload.get("done") or ())]
        due = [str(i) for i in (payload.get("due") or ())]
        for row in open_rows:
            ident = str(row.get("id"))
            if ident in done:
                row["status"] = "resolved"
                row["resolved_on"] = day
            elif ident in due:
                row["due"] = True

    history = [r for r in rows if r.get("status") != "open"][-DURABLE_HISTORY_KEEP:]
    still_open = [r for r in rows if r.get("status") == "open"][-DURABLE_OPEN_KEEP:]
    state[DURABLE_MEMBER] = history + still_open
    write_state(store, DURABLE_STATE, state, writer=WRITER)
    #: **TASK 315: THE CROSSING, AFTER THE DURABLE WRITE AND ONLY THE OPEN
    #: ROWS.** After, so the archive is settled before anything is derived from
    #: it; only the open ones, because `resolved` was decided done tonight. A
    #: failed model call leaves every row open and still promotes: the
    #: extraction accepted them, and a reconcile that could not run is no reason
    #: for a commitment to miss the agenda.
    promoted = promote_durable(store, still_open, day=day, now=now)
    stamp_integrated(store, "intents", now)
    outcome = {"ok": True, "date": day, "expired": expired, "done": done, "due": due,
               "open": len(still_open), "promoted": promoted}
    append_ledger(store, DURABLE_LEDGER_SOURCE, {"event": "reconcile", **outcome},
                  writer=WRITER)
    return outcome


# --------------------------------------------------------------- registry


def register_faculties() -> None:
    """Both of s4.4's intent slots: `intents` (54) and `self_intentions` (60)."""
    from .nightly import Faculty, register

    #: Rule s4.4, becoming.py:307-322: both intent slots ran as children of the
    #: nightly pass (`integrate_intents`, `intentions.py mint-from-lived`), so
    #: both take the 900 s per-child wall cap. s8 records no call deadline of
    #: its own; the mint borrows becoming's 90 s as MODEL_TIMEOUT_S.
    register(Faculty(name="intentions", run=reconcile_durable, timeout_s=FACULTY_TIMEOUT_S,
                     deps=("becoming",), tier="a", priority=2, order=54))
    register(Faculty(name="self_intentions", run=nightly_mint, timeout_s=FACULTY_TIMEOUT_S,
                     deps=("becoming", "episodic"), tier="a", priority=2, order=60))


__all__ = [
    "arm_on",
    "ARMED_SHELF_S",
    "DOABLE",
    "WHENS",
    "arm",
    "closed_with",
    "intend",
    "intention_for",
    "match_openings",
    "opening_of",
    "parse_when_do",
    "refusal",
    "SPEAKER_KEY_RE",
    "SPEAKER_KEY_SEP",
    "binding_key",
    "DEFAULT_REFRACTORY_S",
    "DURABLE_HISTORY_KEEP",
    "DURABLE_MAX_AGE_DAYS",
    "DURABLE_OPEN_KEEP",
    "DURABLE_MEMBER",
    "DURABLE_STATE",
    "KEEP_NON_OPEN",
    "MAX_AGE_DAYS",
    "MINT_EXPIRES_DAYS",
    "MINT_LIVED_WINDOW",
    "MINT_REFRACTORY_S",
    "STATE",
    "accept_mint",
    "add",
    "cap",
    "PROMOTED_FROM",
    "durable_rows",
    "empty_state",
    "fired",
    "in_refractory",
    "intention_want",
    "refractory_half_life",
    "refractory_pressure",
    "ARMED_WANT",
    "PLAIN_WANT",
    "REFRACT_HL_MAX_S",
    "REFRACT_W",
    "intention_id",
    "load",
    "lived_plans",
    "mint_messages",
    "new_intention",
    "nightly_mint",
    "promote_durable",
    "reconcile_durable",
    "register_faculties",
    "save",
    "speaker_is_ryan",
    "sweep",
]
