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
    cas_update,
    epoch,
    local_date,
    pressure,
    read_state,
    row_writer,
    save_guarded,
    slug,
    truncate,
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
#: s4.5, intents: the durable ledger's own numbers. BRIEF 590: the history
#: keeps its last ten closed rows (a HISTORY, what was done or let go); the
#: OPEN rows are cut by no count (it was the last 20: decisions 83 and 187).
#: An open row leaves by its own rule: it is resolved (the reconcile's
#: `done`) or it expires at `DURABLE_MAX_AGE_DAYS`.
DURABLE_MAX_AGE_DAYS = 14
DURABLE_HISTORY_KEEP = 10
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
    """BRIEF 552: a compare-and-set inside a guarded writer (`row_writer`):
    a row moved by another process since the writer read it is raised
    (`RowMoved`) and the writer runs again from its read."""
    return save_guarded(store, STATE, state, writer=WRITER)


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


@row_writer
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


@row_writer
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


@row_writer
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


@row_writer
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
            #: BRIEF 513: a task's opening counts only while it is due.
            if is_task(row) and not isinstance(row.get(DUE_FIELD), Mapping):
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


@row_writer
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


@row_writer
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
    #: BRIEF 513 (2): a task's row is never cut, removed or not.
    open_rows = [dict(r) for r in rows if r.get("status") == "open" or is_task(r)]
    other = [dict(r) for r in rows if r.get("status") != "open" and not is_task(r)]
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
        #: BRIEF 513: a task offers its one item by `task_item` (due, or found
        #: and untold); its clock is never an opening of its own.
        if is_task(row):
            item = task_item(row, now=now)
            if item is not None:
                out.append(item)
            continue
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


@row_writer
def fired(store: StoreLike, ident: str, *, now: float, note: str = "") -> dict[str, Any] | None:
    """s8: "stamps ts, count, note[:200]; `once` → status `fired`"."""
    state = load(store)
    for row in state.get("intentions") or ():
        if row.get("id") != ident:
            continue
        #: BRIEF 513 (4): a task's raise is its DONE, stamped as a firing is;
        #: a found thing's raise is its telling.
        if is_task(row):
            return _fired_task(store, state, row, now=now)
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


@row_writer
def unfired(store: StoreLike, prior: Mapping[str, Any], *, now: float,
            why: str = "refused") -> dict[str, Any] | None:
    """BRIEF 530: put back the row `fired` stamped, when the raise it was
    stamped for never reached speech (the engine refused it BUSY, or the
    social gate shut). A refused raise spends nothing: the refractory, a
    `once` close, a task's done or its finding's told are all undone by
    restoring the row as it was read just before the fire."""
    ident = prior.get("id") if isinstance(prior, Mapping) else None
    if not ident:
        return None
    state = load(store)
    rows = state.get("intentions") or []
    for i, row in enumerate(rows):
        if row.get("id") != ident:
            continue
        rows[i] = dict(prior)
        save(store, state)
        append_ledger(store, LEDGER_SOURCE, {"event": "unfired", "id": ident,
                                             "why": why, "at": now}, writer=WRITER)
        return rows[i]
    return None


def _fired_task(store: StoreLike, state: dict[str, Any], row: dict[str, Any], *,
                now: float) -> dict[str, Any]:
    found = row.get("found")
    if isinstance(found, dict) and not found.get("told"):
        found["told"] = True
        found["told_ts"] = float(now)
        save(store, state)
        append_ledger(store, LEDGER_SOURCE, {"event": "told", "id": row.get("id"),
                                             "at": now}, writer=WRITER)
        return row
    row["last_fired_ts"] = now
    row["fired_count"] = as_int(row.get("fired_count")) + 1
    if isinstance(row.get(DUE_FIELD), Mapping):
        _mark_done(row, now=now, by="raised")
    save(store, state)
    _task_row(store, "done", row, now=now, by=row.get("done_by"), late_s=row.get("late_s"))
    return row


@row_writer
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
        #: BRIEF 513 (4): a task is not aged out: a one-time one stays due.
        if row.get("status") != "open" or is_task(row):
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


# ---------------------------------------------- BRIEF 513: tasks with a time

#: **BRIEF 513 (decision 192): A CLOCK MAKES A TASK DUE AND NEVER MAKES THE
#: ROBOT SPEAK.** Ryan: "the robot shouldn't give a briefing to an empty room at
#: 7am - it should ready a task that is nagging the robot so that if I walk into
#: the office at 9am it's on it's list to do". 445's rule stands (`refusal`
#: still turns a clock `when` away); a task is an intention of this ledger that
#: ALSO carries a `schedule`, and its time only makes it `due`:
#:
#: * the row: `task: True`, `schedule` (`once` on a robot-day at a local time,
#:   or `daily`, `weekdays`, `days` (named weekdays), `weekly`, `every_n_days`
#:   at a local time), `asked_by` (`ryan` or `self`), `due: {since, day}` while
#:   undone, `missed` (the robot-days a newer occurrence replaced), `done_ts`,
#:   `late_s`, `done_by`; `when` stays the opening it waits for, if any.
#: * due: `refresh_tasks`, each residents spin -- one occurrence held at most;
#:   a recurring one's next replaces it and the row says missed.
#: * the want: `task_want`, `TASK_HIS_WANT` (an intention's 12) or
#:   `TASK_OWN_WANT` at the due instant, growing IN PROPORTION to the time
#:   undone, start x (1 + hours undone / 12) (`TASK_GROW_S`; brief 517: no
#:   counter, no cap, and no doubling), less what "not now" left (`EASE_HL_S`).
#: * owed to him (say, tell, ask, play): one agenda item asking for an
#:   attentive episode, done at the first one however late; of its own hand
#:   (search, look): no item -- the reading pass does it when due with nobody
#:   there (`task_reading`, `record_task_finding`) and what it found is ONE item
#:   for him, kept until told (499's shape).
TASK_FIELD = "task"
SCHEDULE_FIELD = "schedule"
#: BRIEF 535 (decision 198): a TIMER is a task of this ledger that also
#: carries `timer: {label, set_ts, in_s, fires}`. Its time does not make it due:
#: it FIRES it aloud (`brain/mind_loop/timers.py`), whoever is or is not there.
#: `firing` is the claim stamped before the submit, cleared by what came of it.
TIMER_FIELD = "timer"
FIRING_FIELD = "firing"
KIND_TASK = "task"
KIND_TIMER = "timer"
KINDS = (KIND_TASK, KIND_TIMER)
#: A relative timer runs at most a week; a longer wait is a time and a date.
TIMER_MAX_MIN = 7 * 24 * 60.0
LABEL_CHARS = 60
#: A firing that reached no words (an error, a preempt before the first
#: clause, a brain that died with it held) is tried again, this many times.
TIMER_TRIES = 3
ASKED_BY_FIELD = "asked_by"
DUE_FIELD = "due"
ASKERS = ("ryan", "self")
REPEATS = ("once", "daily", "weekdays", "days", "weekly", "every_n_days")
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
#: "morning" and the like with no time: the stated default, said back.
PART_OF_DAY: dict[str, str] = {
    "morning": "07:00", "noon": "12:00", "midday": "12:00", "lunch": "12:00",
    "afternoon": "15:00", "evening": "18:00", "tonight": "20:00", "night": "20:00",
}
NUMBER_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
                "nine", "ten", "eleven", "twelve")
#: `daynotes.NOTE_DAY_START_HOUR`, spelled here (`daynotes` imports `becoming`,
#: which imports this) and held equal by a test: days by the robot's day.
ROBOT_DAY_START_HOUR = 4
OWN_HAND_ACTS = ("search", "look")
#: Working values. 12 is an intention he stated (`agenda.VALUE_BY_ORIGIN`);
#: the robot's own is a goal's 6.
TASK_HIS_WANT = 12.0
TASK_OWN_WANT = 6.0
#: BRIEF 517 (planning's ruling on 513's doubling): the want gains one start
#: per `TASK_GROW_S` undone -- 2x at 12 h, 3x at a day, 15x at a week, 29x at
#: two weeks. Doubling would have been 2^28x at two weeks: a hard override by
#: another name. A working value beside the two starts.
TASK_GROW_S = 12 * 3600.0
EASE_HL_S = 3600.0
#: An own-hand task whose reading reached nothing tries again past this.
TRY_W = 2.0
TRY_HL_S = 1800.0
TRY_WANT = 1.0
#: A found thing: his want (`goals.FINDING_HIS_VALUE`) or a goal's.
FOUND_HIS_WANT = 9.0
FOUND_OWN_WANT = 6.0
MISSED_KEEP = 7
TASK_NOTE_PREFIX = "mind.intentions.task:"
FOUND_NOTE_PREFIX = "mind.intentions.found:"
#: The scan bound, in robot-days: a schedule never looks further than this.
HORIZON_DAYS = 400
#: The tool-call rows' source (`brain/tools/registry._record_tool_call`,
#: `row_keys.TOOL_CALL_SOURCE`), spelled here because `mind` imports no
#: `brain`. BRIEF 960: no longer read for the briefing -- a call is not a
#: delivery (`_briefing_given_since` reads the given mark).
TOOL_CALL_SOURCE = "gateway"
BRIEFING_RE = _re.compile(r"\bbriefing\b|\bthe news\b", _re.IGNORECASE)
FOUND_CHARS = 600
_TIME_RE = _re.compile(r"^\s*(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ap>a\.?m\.?|p\.?m\.?)?\s*$",
                       _re.IGNORECASE)


def is_task(row: Mapping[str, Any] | None) -> bool:
    return isinstance(row, Mapping) and bool(row.get(TASK_FIELD)) \
        and isinstance(row.get(SCHEDULE_FIELD), Mapping)


def is_timer(row: Mapping[str, Any] | None) -> bool:
    """BRIEF 535: a task whose time FIRES it aloud (`TIMER_FIELD`)."""
    return is_task(row) and isinstance(row.get(TIMER_FIELD), Mapping)  # type: ignore[union-attr]


def _zone(tz: str) -> Any:
    from zoneinfo import ZoneInfo

    return ZoneInfo(tz or DEFAULT_TZ)


def robot_day(now: float, tz: str = DEFAULT_TZ) -> _date:
    """The robot's day of an instant: 04:00 to 04:00 local."""
    local = _dt.datetime.fromtimestamp(float(now), _zone(tz))
    return (local - _dt.timedelta(hours=ROBOT_DAY_START_HOUR)).date()


def parse_time(text: Any) -> tuple[str, str]:
    """`(HH:MM, default_note)` from his words or the model's, or ValueError.

    "07:00", "7", "7am", "7:30 pm", "seven", "eight", or a part of the day
    ("morning": its stated default). A bare hour 1-6 is afternoon ("at three"
    is 15:00), 7-11 is morning, 12 noon; the reply says which it took."""
    said = " ".join(str(text or "").lower().replace("o'clock", "").split())
    if not said:
        raise ValueError("a task needs a time: say one, or a part of the day like 'morning'")
    if said in PART_OF_DAY:
        value = PART_OF_DAY[said]
        return value, f"no time was given for '{said}', so {clock_words(value)} is the default"
    words = said.split(" ")
    if words[0] in NUMBER_WORDS:
        words[0] = str(NUMBER_WORDS.index(words[0]))
        said = " ".join(words)
    match = _TIME_RE.match(said)
    if not match:
        raise ValueError(f"{text!r} is not a time: say HH:MM, '8am', 'three', or 'morning'")
    hour, minute = int(match.group("h")), int(match.group("m") or 0)
    ampm = (match.group("ap") or "").replace(".", "").lower()
    if hour > 23 or minute > 59 or (ampm and not 1 <= hour <= 12):
        raise ValueError(f"{text!r} is not a time of day")
    if ampm == "pm" and hour != 12:
        hour += 12
    elif ampm == "am" and hour == 12:
        hour = 0
    elif not ampm and match.group("m") is None and 1 <= hour <= 6:
        hour += 12
    return f"{hour:02d}:{minute:02d}", ""


def clock_words(hhmm: str) -> str:
    hour, minute = (int(p) for p in str(hhmm).split(":"))
    if hour == 12 and minute == 0:
        return "noon"
    half = "am" if hour < 12 else "pm"
    return f"{(hour % 12) or 12}:{minute:02d} {half}"


def _weekday(text: Any) -> str | None:
    word = slug(text)
    return next((d for d in WEEKDAYS if word and (word == d or word == d[:3])), None)


def occurrence_on(schedule: Mapping[str, Any], day: _date) -> float | None:
    """The epoch this schedule names on robot-day `day`, or None. PURE."""
    repeat = schedule.get("repeat")
    #: BRIEF 535: a relative timer ("in 25 minutes") carries its instant.
    if repeat == "once" and schedule.get("at") is not None:
        at = as_float(schedule.get("at"))
        tz = str(schedule.get("tz") or DEFAULT_TZ)
        return at if robot_day(at, tz) == day else None
    if repeat == "once":
        if str(schedule.get("date")) != day.isoformat():
            return None
    elif repeat == "weekdays":
        if day.weekday() >= 5:
            return None
    elif repeat in ("days", "weekly"):
        if WEEKDAYS[day.weekday()] not in (schedule.get("days") or ()):
            return None
    elif repeat == "every_n_days":
        try:
            anchor = _date.fromisoformat(str(schedule.get("anchor")))
        except ValueError:
            return None
        every = max(1, as_int(schedule.get("every")) or 1)
        if (day - anchor).days < 0 or (day - anchor).days % every:
            return None
    elif repeat != "daily":
        return None
    hour, minute = (int(p) for p in str(schedule.get("time") or "00:00").split(":"))
    on = day + _dt.timedelta(days=1) if hour < ROBOT_DAY_START_HOUR else day
    return _dt.datetime(on.year, on.month, on.day, hour, minute,
                        tzinfo=_zone(str(schedule.get("tz") or DEFAULT_TZ))).timestamp()


def occurrences(schedule: Mapping[str, Any], *, after: float, upto: float) -> list[float]:
    """Every occurrence in `(after, upto]`, oldest first, at most a horizon. PURE."""
    tz = str(schedule.get("tz") or DEFAULT_TZ)
    last = robot_day(upto, tz)
    day = max(robot_day(after, tz) - _dt.timedelta(days=1),
              last - _dt.timedelta(days=HORIZON_DAYS))
    out: list[float] = []
    while day <= last:
        at = occurrence_on(schedule, day)
        if at is not None and after < at <= upto:
            out.append(at)
        day += _dt.timedelta(days=1)
    return out


def next_due(schedule: Mapping[str, Any], *, after: float) -> float | None:
    """The first occurrence after `after`, or None (a `once` already passed). PURE."""
    tz = str(schedule.get("tz") or DEFAULT_TZ)
    day = robot_day(after, tz) - _dt.timedelta(days=1)
    for _ in range(HORIZON_DAYS + 2):
        at = occurrence_on(schedule, day)
        if at is not None and at > after:
            return at
        day += _dt.timedelta(days=1)
    return None


def when_words(at: float | None, tz: str = DEFAULT_TZ) -> str:
    if at is None:
        return ""
    local = _dt.datetime.fromtimestamp(float(at), _zone(tz))
    return f"{local:%A} {local.day} {local:%B} at {clock_words(f'{local:%H:%M}')}"


def schedule_words(schedule: Mapping[str, Any]) -> str:
    """The schedule in plain words, as the reply says it back. PURE."""
    repeat = schedule.get("repeat")
    clock = clock_words(str(schedule.get("time") or "00:00"))
    days = [d.capitalize() for d in (schedule.get("days") or ())]
    if repeat == "once":
        try:
            day = _date.fromisoformat(str(schedule.get("date")))
            return f"once, on {day:%A} {day.day} {day:%B} at {clock}"
        except ValueError:
            return f"once at {clock}"
    if repeat == "weekdays":
        return f"on weekdays at {clock}"
    if repeat == "weekly":
        return f"every {days[0] if days else 'week'} at {clock}"
    if repeat == "days":
        named = " and ".join(days) if len(days) < 3 else ", ".join(days[:-1]) + " and " + days[-1]
        return f"on {named} at {clock}"
    if repeat == "every_n_days":
        return f"every {as_int(schedule.get('every')) or 1} days at {clock}"
    if repeat == REPEAT_BRIEFING:
        return BRIEFING_SCHEDULE_WORDS
    return f"every day at {clock}"


def late_words(seconds: float) -> str:
    late = max(0.0, float(seconds))
    if late < 120.0:
        return "on time"
    if late < 3600.0:
        return f"{int(late // 60)} minutes late"
    if late < 86400.0:
        hours = int(late // 3600)
        return "an hour late" if hours == 1 else f"{hours} hours late"
    days = int(late // 86400)
    return "a day late" if days == 1 else f"{days} days late"


def build_schedule(args: Mapping[str, Any], *, now: float, tz: str = DEFAULT_TZ,
                   base: Mapping[str, Any] | None = None) -> tuple[dict[str, Any], str]:
    """`(schedule, default_note)` from the tool's arguments over `base`, or ValueError."""
    old = dict(base or {})
    repeat = str(args.get("repeat") or old.get("repeat") or "once").strip().lower()
    if repeat not in REPEATS:
        raise ValueError(f"`repeat` must be one of {', '.join(REPEATS)}; {repeat!r} is not")
    note = ""
    if args.get("time") not in (None, ""):
        hhmm, note = parse_time(args.get("time"))
    elif old.get("time"):
        hhmm = str(old["time"])
    else:
        hhmm, note = parse_time("morning")
    schedule: dict[str, Any] = {"repeat": repeat, "time": hhmm, "tz": tz}
    today = robot_day(now, tz)
    if repeat == "once":
        said = str(args.get("date") or "").strip().lower()
        if not said and old.get("repeat") == "once" and old.get("date"):
            said = str(old["date"])
        day = None
        if said in ("", "today"):
            day = today
        elif said == "tomorrow":
            day = today + _dt.timedelta(days=1)
        elif _weekday(said):
            ahead = (WEEKDAYS.index(_weekday(said) or "") - today.weekday()) % 7
            day = today + _dt.timedelta(days=ahead)
        else:
            try:
                day = _date.fromisoformat(said)
            except ValueError as exc:
                raise ValueError(f"{said!r} is not a day: say YYYY-MM-DD, today, "
                                 "tomorrow or a weekday") from exc
        schedule["date"] = day.isoformat()
        at = occurrence_on(schedule, day)
        if at is not None and at <= now:
            if said in ("", "today") or _weekday(said):
                day += _dt.timedelta(days=1 if said in ("", "today") else 7)
                schedule["date"] = day.isoformat()
            else:
                raise ValueError(f"{when_words(at, tz)} has already passed")
    elif repeat in ("days", "weekly"):
        given = args.get("days")
        names = [given] if isinstance(given, str) else list(given or old.get("days") or ())
        days = []
        for name in names:
            day_name = _weekday(name)
            if day_name is None:
                raise ValueError(f"{name!r} is not a weekday")
            if day_name not in days:
                days.append(day_name)
        if not days and repeat == "weekly":
            days = [WEEKDAYS[today.weekday()]]
        if not days:
            raise ValueError("`days` names the weekdays, e.g. ['monday', 'thursday']")
        schedule["days"] = days[:1] if repeat == "weekly" else \
            sorted(days, key=WEEKDAYS.index)
    elif repeat == "every_n_days":
        every = as_int(args.get("every") or old.get("every"))
        if every < 1:
            raise ValueError("`every` is the number of days between, 1 or more")
        schedule["every"] = every
        schedule["anchor"] = str(old.get("anchor") or today.isoformat())
    return schedule, note


def _task_refusal(do: Any, when: Any) -> str | None:
    """`refusal`'s act half, and a `when` that is an opening or nothing."""
    key = str(when or "").strip()
    if key and CLOCK_RE.search(key) and key not in WHENS:
        return ("a clock time is refused as `when`: a task's time goes in `time`, and "
                "`when` is an opening, one of " + ", ".join(WHENS))
    text = " ".join(str(do or "").split())
    #: "remind him to ..." is a task's own way of saying `tell`.
    if slug(text).split(" ", 1)[0] == "remind":
        text = "tell" + text[len("remind"):]
    return refusal(text, key or WHEN_ARRIVES)


def task_id(state: Mapping[str, Any], do: str, *, kind: str = KIND_TASK) -> str:
    """`task <slug of do>` (or `timer <label>`), made unique; it survives the
    agenda's slug unchanged."""
    taken = {str(r.get("id")) for r in (state.get("intentions") or ()) if isinstance(r, Mapping)}
    for n in range(1, 100):
        head = kind if n == 1 else f"{kind} {n}"
        ident = slug(f"{head} {do}")[:ID_CHARS].strip()
        if ident not in taken:
            return ident
    return slug(f"{kind} {len(taken)} {do}")[:ID_CHARS].strip()


def owed_to_him(row: Mapping[str, Any]) -> bool:
    verb = slug(row.get("do")).split(" ", 1)[0]
    return verb not in OWN_HAND_ACTS


@row_writer
def schedule_task(store: StoreLike, do: Any, args: Mapping[str, Any], *, now: float,
                  source: str, asked_by: str = "ryan", when: Any = None,
                  tz: str = DEFAULT_TZ) -> tuple[dict[str, Any] | None, str, str | None]:
    """BRIEF 513 (2): a task, validated and written by `add`. `(row, said, None)`
    or `(None, "", why)`; `said` is what was set, in plain words."""
    why = _task_refusal(do, when)
    if why is not None:
        return None, "", why
    try:
        schedule, note = build_schedule(args, now=now, tz=tz)
    except ValueError as exc:
        return None, "", str(exc)
    text = " ".join(str(do).split())
    key = str(when or "").strip()
    trigger: dict[str, Any] = {"kind": "schedule", "classes": [], "verbs": [],
                               "refractory_s": DEFAULT_REFRACTORY_S}
    if key:
        trigger.update({"on": key, "classes": [WHENS[key]]})
        if key in (WHEN_ARRIVES, WHEN_LEAVES):
            trigger["person"] = MINT_PERSON
    row = new_intention(
        text, date=_local_day(now, tz), now=now, trigger=trigger,
        fire_mode="once" if schedule["repeat"] == "once" else "recurring", origin="self",
        stakes="task" if not owed_to_him({"do": text}) else "relational",
        created_by=source, intention_id_override=task_id(load(store), text))
    row.update({TASK_FIELD: True, SCHEDULE_FIELD: schedule,
                ASKED_BY_FIELD: asked_by if asked_by in ASKERS else "ryan",
                "source": source, "last_occurrence_ts": float(now),
                "next_due_ts": next_due(schedule, after=now)})
    if key and load(store).get(CURSOR) is None:
        _start_cursor(store)
    row = add(store, row)
    _task_row(store, "schedule", row, now=now, default=note)
    return row, task_said(row, note=note), None


def task_said(row: Mapping[str, Any], *, note: str = "") -> str:
    tz = str((row.get(SCHEDULE_FIELD) or {}).get("tz") or DEFAULT_TZ)
    said = f"{row.get('do')}: {schedule_words(row.get(SCHEDULE_FIELD) or {})}"
    upcoming = as_float(row.get("next_due_ts"))
    if row.get("status") != "open":
        said += f" ({row.get('status')})"
    elif upcoming:
        said += f"; next on {when_words(upcoming, tz)}"
    return f"{said}. ({note}.)" if note else said + "."


def _task_row(store: StoreLike, event: str, row: Mapping[str, Any], *, now: float,
              **extra: Any) -> None:
    append_ledger(store, LEDGER_SOURCE,
                  {"event": event, "id": row.get("id"), "do": row.get("do"),
                   "schedule": dict(row.get(SCHEDULE_FIELD) or {}),
                   ASKED_BY_FIELD: row.get(ASKED_BY_FIELD), "at": round(float(now), 3),
                   **{k: v for k, v in extra.items() if v not in (None, "")}},
                  writer=WRITER)


def find_task(state: Mapping[str, Any], *, ident: Any = None, what: Any = None,
              done_too: bool = False) -> tuple[dict[str, Any] | None, str | None]:
    """One OPEN task by id, or by his words for it (`what`: the most content
    words shared with its `do`). `(row, None)` or `(None, why)`. `done_too`:
    a one-time task just done counts ("not now" puts it back)."""
    tasks = [r for r in (state.get("intentions") or ())
             if isinstance(r, dict) and is_task(r) and (
                 r.get("status") == "open"
                 or (done_too and r.get("status") == "fired" and r.get("undone_due")))]
    if ident:
        row = next((r for r in tasks if str(r.get("id")) == str(ident)), None)
        if row is not None:
            return row, None
        #: BRIEF 770 (4): A WRONG ID DOES NOT LOSE THE TASK. `what` is
        #: tried next; only when it is absent or names nothing is the id
        #: refused, with the open tasks' ids and acts for the next call.
        listing = "; ".join(f"{r.get('id')!r}: {r.get('do')}" for r in tasks) or "none"
        refused = f"no open task has the id {ident!r}; the open tasks are {listing}"
        if not str(what or "").strip():
            return None, refused
        got, _ = find_task(state, what=what, done_too=done_too)
        return (got, None) if got is not None else (None, refused)
    if is_briefing_words(what):
        #: BRIEF 770 (4): the briefing's words name today's briefing task.
        row = next((r for r in tasks if is_briefing_task(r)), None)
        if row is not None:
            return row, None
    words = {w for w in slug(what).split() if len(w) > 2} - {"the", "and", "task", "remind",
                                                              "timer"}
    if not words:
        if "timer" in slug(what).split():
            #: BRIEF 535: "cancel the timer" names the one open timer.
            timers = [r for r in tasks if is_timer(r)]
            if len(timers) == 1:
                return timers[0], None
        return None, "name the task by its `id`, or by `what` it does"

    def _said(r: Mapping[str, Any]) -> set[str]:
        label = (r.get(TIMER_FIELD) or {}).get("label") if is_timer(r) else ""
        return set(slug(f"{r.get('do')} {label or ''}").split())

    scored = sorted(((len(words & _said(r)), r) for r in tasks),
                    key=lambda pair: pair[0], reverse=True)
    if not scored or scored[0][0] == 0:
        return None, f"no open task matches {what!r}"
    if len(scored) > 1 and scored[1][0] == scored[0][0]:
        names = ", ".join(str(r.get("id")) for s, r in scored if s == scored[0][0])
        return None, f"{what!r} matches more than one task ({names}); give the `id`"
    return scored[0][1], None


@row_writer
def change_task(store: StoreLike, args: Mapping[str, Any], *, now: float,
                tz: str = DEFAULT_TZ) -> tuple[dict[str, Any] | None, str, str | None]:
    """BRIEF 513 (2), (4): change a task's time, recurrence or act, or ease it
    ("not now", `later`: the want eased, and it comes back)."""
    state = load(store)
    row, why = find_task(state, ident=args.get("id"), what=args.get("what"),
                         done_too=bool(args.get("later")))
    if row is None:
        return None, "", why
    note = ""
    changed: list[str] = []
    if args.get("do"):
        why = _task_refusal(args.get("do"), (row.get("trigger") or {}).get("on"))
        if why is not None:
            return None, "", why
        row["do"] = truncate(" ".join(str(args["do"]).split()), DO_CHARS)
        changed.append("do")
    if is_timer(row) and args.get("in_minutes") not in (None, ""):
        #: BRIEF 535: "make it ten minutes" -- a timer's time, from now.
        minutes = args.get("in_minutes")
        if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) \
                or not 0.0 < float(minutes) <= TIMER_MAX_MIN:
            return None, "", (f"`in_minutes` must be more than 0 and at most "
                              f"{int(TIMER_MAX_MIN)} (a week)")
        fire = float(now) + float(minutes) * 60.0
        local = _dt.datetime.fromtimestamp(fire, _zone(tz))
        row[SCHEDULE_FIELD] = {"repeat": "once", "at": round(fire, 3),
                               "date": robot_day(fire, tz).isoformat(),
                               "time": f"{local:%H:%M}", "tz": tz}
        row["fire_mode"] = "once"
        row["next_due_ts"] = fire
        row[TIMER_FIELD] = {**dict(row.get(TIMER_FIELD) or {}), "in_s": float(minutes) * 60.0}
        changed.append("schedule")
    elif any(args.get(k) not in (None, "", []) for k in ("repeat", "time", "date", "days",
                                                         "every")):
        try:
            schedule, note = build_schedule(args, now=now, tz=tz,
                                            base=row.get(SCHEDULE_FIELD) or {})
        except ValueError as exc:
            return None, "", str(exc)
        row[SCHEDULE_FIELD] = schedule
        row["fire_mode"] = "once" if schedule["repeat"] == "once" else "recurring"
        row["last_occurrence_ts"] = float(now)
        row["next_due_ts"] = next_due(schedule, after=now)
        changed.append("schedule")
    if args.get("later"):
        #: Undone after a raise he put off: due again from where it was.
        if not row.get(DUE_FIELD) and row.get("undone_due"):
            row[DUE_FIELD] = dict(row["undone_due"])
            row["status"] = "open"
        if row.get(DUE_FIELD):
            row["eased"] = {"at": float(now), "by": round(task_want(row, now=now, eased=False), 4)}
            changed.append("later")
    if not changed:
        return None, "", "nothing to change: give `do`, a new time or recurrence, or `later`"
    save(store, state)
    _task_row(store, "change", row, now=now, changed=changed, default=note)
    said = timer_said(row, now=now, note=note) if is_timer(row) else task_said(row, note=note)
    if "later" in changed:
        said = f"later, then: {said}"
    return row, said, None


@row_writer
def remove_task(store: StoreLike, args: Mapping[str, Any], *,
                now: float) -> tuple[dict[str, Any] | None, str, str | None]:
    """BRIEF 513 (2): CANCELLED, never deleted; its agenda item leaves with it."""
    state = load(store)
    row, why = find_task(state, ident=args.get("id"), what=args.get("what"))
    if row is None:
        return None, "", why
    row["status"] = "cancelled"
    row["cancelled_ts"] = float(now)
    row.pop(DUE_FIELD, None)
    row.pop("armed", None)
    save(store, state)
    _drop_agenda(store, str(row.get("id")), now=now)
    _task_row(store, "cancelled", row, now=now)
    return row, f"removed: {row.get('do')} ({schedule_words(row.get(SCHEDULE_FIELD) or {})}).", None


def _drop_agenda(store: StoreLike, ident: str, *, now: float) -> None:
    try:
        state = agenda.load(store, now=now)
        gone = [str(r.get("id")) for r in (state.get("items") or ())
                if str(r.get("origin")) == "intention" and str(r.get("subject")) == ident]
        if any([agenda.drop(state, g) for g in gone]):
            agenda.save(store, state)
    except Exception:  # noqa: BLE001 - a stale item is dropped by its own refusal
        log.warning("intentions: a removed task's agenda item could not be dropped",
                    exc_info=True)


def is_recurring_task(row: Mapping[str, Any]) -> bool:
    """A task whose schedule repeats (the briefing's included). PURE."""
    return is_task(row) and (row.get(SCHEDULE_FIELD) or {}).get("repeat") != "once"


def today_status(row: Mapping[str, Any], *, now: float,
                 upcoming: float | None = None) -> Any:
    """BRIEF 958 (3): a RECURRING task's status is TODAY's occurrence (the
    robot-day of `now`), never the series' "open": "given today at 8:30 am"
    (the briefing's `given` mark; "given in part" while the rest is due),
    "skipped today", "stopped today", "done today at ...", "due since ..."
    (today's, from its due time), "missed" (an earlier day's still held
    undone, its time still in `due_since`, or today's listed missed), "due today
    at ..." (later today), else "not due today". The series is its
    `schedule`. A once task, a timer, or a series no longer open keeps its
    own status. PURE."""
    status = row.get("status")
    if status != "open" or not is_recurring_task(row) or is_timer(row):
        return status
    tz = str((row.get(SCHEDULE_FIELD) or {}).get("tz") or DEFAULT_TZ)
    today = robot_day(now, tz)

    def clock(at: float) -> str:
        return clock_words(_local_hhmm(at, row))

    given = given_today(row, now=now)
    if given is not None and as_float(given.get("at")):
        head = "given today" if given.get("whole") else "given in part today"
        return f"{head} at {clock(as_float(given.get('at')))}"
    due = row.get(DUE_FIELD) if isinstance(row.get(DUE_FIELD), Mapping) else None
    done = as_float(row.get("done_ts"))
    if due is None and done and robot_day(done, tz) == today:
        by = row.get("done_by")
        if by == BY_SKIPPED:
            return "skipped today"
        if by == BY_STOPPED:
            return "stopped today"
        return f"done today at {clock(done)}"
    if due is not None:
        if str(due.get("day")) == today.isoformat():
            return f"due since {clock(as_float(due.get('since')))}"
        return "missed"
    if today.isoformat() in [str(d) for d in row.get("missed") or ()]:
        return "missed"
    if upcoming and robot_day(upcoming, tz) == today:
        return f"due today at {clock(upcoming)}"
    return "not due today"


def task_view(row: Mapping[str, Any], *, now: float) -> dict[str, Any]:
    """What a task is, for the tool's list and the console: what, schedule,
    next due, due since, origin. PURE."""
    schedule = row.get(SCHEDULE_FIELD) or {}
    tz = str(schedule.get("tz") or DEFAULT_TZ)
    due = row.get(DUE_FIELD) if isinstance(row.get(DUE_FIELD), Mapping) else None
    upcoming = as_float(row.get("next_due_ts")) or None
    if isinstance(row.get(HELD_FIELD), Mapping):
        upcoming = as_float(row[HELD_FIELD].get("at")) or upcoming  # BRIEF 770 (2)
    return {
        "id": row.get("id"), "what": row.get("do"),
        "status": today_status(row, now=now, upcoming=upcoming),
        "schedule": schedule_words(schedule),
        "next_due": when_words(upcoming, tz) if row.get("status") == "open" else "",
        "due_since": when_words(as_float(due.get("since")), tz) if due else "",
        "late": late_words(now - as_float(due.get("since"))) if due else "",
        "origin": row.get(ASKED_BY_FIELD) or "self",
        "missed": list(row.get("missed") or ()),
        "done_at": when_words(as_float(row.get("done_ts")) or None, tz),
        "want": round(task_want(row, now=now), 2) if due else None,
        **(_timer_view(row, now=now) if is_timer(row) else {"kind": KIND_TASK}),
    }


def list_tasks(store: StoreLike, *, now: float, open_only: bool = True) -> list[dict[str, Any]]:
    return [task_view(r, now=now) for r in (load(store).get("intentions") or ())
            if is_task(r) and (r.get("status") == "open" or not open_only)]


# ------------------------------------------------------------ timers (535)


def remaining_words(seconds: float) -> str:
    """How long is left, as he would say it. PURE."""
    left = max(0.0, float(seconds))
    if left < 60.0:
        return "less than a minute"
    minutes = int(round(left / 60.0))
    if minutes < 60:
        return "a minute" if minutes == 1 else f"{minutes} minutes"
    hours, rest = divmod(minutes, 60)
    head = "an hour" if hours == 1 else f"{hours} hours"
    return head if not rest else f"{head} {rest} minute{'s' if rest != 1 else ''}"


@row_writer
def schedule_timer(store: StoreLike, args: Mapping[str, Any], *, now: float, source: str,
                   asked_by: str = "ryan",
                   tz: str = DEFAULT_TZ) -> tuple[dict[str, Any] | None, str, str | None]:
    """BRIEF 535 (1): a timer, validated and written by `add`. `in_minutes`
    (relative, once) or a `time` (absolute, his timezone, optionally a 513
    recurrence); a `label`; `do`, the act, by default saying the timer is up.
    `(row, said, None)` or `(None, "", why)`."""
    if args.get("when") not in (None, ""):
        return None, "", ("a timer fires at its time, whoever is there; it waits for no "
                          "opening, so `when` is refused for a timer")
    label = " ".join(str(args.get("label") or "").split())
    if len(label) > LABEL_CHARS:
        return None, "", f"`label` is longer than {LABEL_CHARS} characters"
    do = " ".join(str(args.get("do") or "").split())
    if not label:
        label = truncate(do, LABEL_CHARS) if do else "timer"
    if not do:
        do = "say the timer is up" if label == "timer" else f"say the {label} timer is up"
    why = refusal(do, WHEN_ARRIVES)
    if why is not None:
        return None, "", why
    minutes = args.get("in_minutes")
    note = ""
    in_s: float | None = None
    if minutes not in (None, ""):
        if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) \
                or not minutes == minutes:
            return None, "", "`in_minutes` must be a number of minutes"
        if not 0.0 < float(minutes) <= TIMER_MAX_MIN:
            return None, "", (f"`in_minutes` must be more than 0 and at most "
                              f"{int(TIMER_MAX_MIN)} (a week)")
        if args.get("time") not in (None, "") or args.get("date") not in (None, "") \
                or str(args.get("repeat") or "once") != "once":
            return None, "", ("`in_minutes` is a timer that goes off once; give a `time` "
                              "(and `repeat`) for one at a time of day")
        in_s = float(minutes) * 60.0
        fire = float(now) + in_s
        local = _dt.datetime.fromtimestamp(fire, _zone(tz))
        schedule: dict[str, Any] = {"repeat": "once", "at": round(fire, 3),
                                    "date": robot_day(fire, tz).isoformat(),
                                    "time": f"{local:%H:%M}", "tz": tz}
    elif args.get("time") not in (None, ""):
        try:
            schedule, note = build_schedule(args, now=now, tz=tz)
        except ValueError as exc:
            return None, "", str(exc)
        nxt = next_due(schedule, after=now)
        if nxt is None:
            return None, "", "that time has already passed"
        fire = nxt
    else:
        return None, "", ("a timer needs `in_minutes` ('in 25 minutes') or a `time` "
                          "('at 3:30')")
    trigger = {"kind": "schedule", "classes": [], "verbs": [],
               "refractory_s": DEFAULT_REFRACTORY_S}
    row = new_intention(
        do, date=_local_day(now, tz), now=now, trigger=trigger,
        fire_mode="once" if schedule["repeat"] == "once" else "recurring", origin="self",
        stakes="relational", created_by=source,
        intention_id_override=task_id(load(store), label, kind=KIND_TIMER))
    row.update({TASK_FIELD: True, SCHEDULE_FIELD: schedule,
                ASKED_BY_FIELD: asked_by if asked_by in ASKERS else "ryan",
                "source": source, "last_occurrence_ts": float(now), "next_due_ts": fire,
                TIMER_FIELD: {"label": label, "set_ts": float(now), "in_s": in_s,
                              "fires": []}})
    row = add(store, row)
    _task_row(store, "timer_set", row, now=now, fire_ts=round(fire, 3), default=note)
    return row, timer_said(row, now=now, note=note), None


def timer_said(row: Mapping[str, Any], *, now: float, note: str = "") -> str:
    """What was set, in plain words, naming it a TIMER (it goes off aloud)."""
    timer = row.get(TIMER_FIELD) or {}
    schedule = row.get(SCHEDULE_FIELD) or {}
    tz = str(schedule.get("tz") or DEFAULT_TZ)
    upcoming = as_float(row.get("next_due_ts")) or None
    said = f"a timer, which goes off aloud at its time: {timer.get('label')}"
    if row.get("status") != "open":
        said += f" ({row.get('status')})"
    elif upcoming:
        said += f", in {remaining_words(upcoming - now)} ({when_words(upcoming, tz)})"
        if schedule.get("repeat") != "once":
            said += f", {schedule_words(schedule)}"
    return f"{said}. ({note}.)" if note else said + "."


def _timer_view(row: Mapping[str, Any], *, now: float) -> dict[str, Any]:
    """BRIEF 535 (1), (5): the timer half of `task_view`: label, time left."""
    timer = row.get(TIMER_FIELD) or {}
    upcoming = as_float(row.get("next_due_ts")) or None
    live = row.get("status") == "open" and upcoming is not None
    left = max(0.0, upcoming - float(now)) if live and upcoming is not None else None
    return {"kind": KIND_TIMER, "label": timer.get("label"),
            "remaining_s": round(left, 1) if left is not None else None,
            "remaining": remaining_words(left) if left is not None else "",
            "firing": bool(row.get(FIRING_FIELD)),
            "fires": list(timer.get("fires") or ())}


def timers_due(store: StoreLike, *, now: float) -> list[dict[str, Any]]:
    """The open timers whose time has come and that nothing has claimed."""
    return [dict(r) for r in load(store).get("intentions") or ()
            if is_timer(r) and r.get("status") == "open" and not r.get(FIRING_FIELD)
            and as_float(r.get("next_due_ts")) and as_float(r.get("next_due_ts")) <= now]


def timers_firing(store: StoreLike) -> list[dict[str, Any]]:
    """The timers a submit has claimed and nothing has settled yet."""
    return [dict(r) for r in load(store).get("intentions") or ()
            if is_timer(r) and isinstance(r.get(FIRING_FIELD), Mapping)]


def _timer_row(state: Mapping[str, Any], ident: str) -> dict[str, Any] | None:
    return next((r for r in state.get("intentions") or ()
                 if isinstance(r, dict) and str(r.get("id")) == ident and is_timer(r)), None)


@row_writer
def claim_timer(store: StoreLike, ident: str, *, now: float, run_id: str,
                boot: str) -> dict[str, Any] | None:
    """BRIEF 535 (4): THE CLAIM, STAMPED BEFORE THE SUBMIT, so nothing fires it
    twice: `firing: {due, run_id, claimed, boot, tries}`. None when it is not
    an open, unclaimed timer whose time has come."""
    state = load(store)
    row = _timer_row(state, ident)
    due = as_float((row or {}).get("next_due_ts"))
    if row is None or row.get("status") != "open" or row.get(FIRING_FIELD) \
            or not due or due > now:
        return None
    tries = as_int((row.get(TIMER_FIELD) or {}).get("tries")) + 1
    row[TIMER_FIELD] = {**dict(row.get(TIMER_FIELD) or {}), "tries": tries}
    row[FIRING_FIELD] = {"due": due, "run_id": run_id, "claimed": float(now),
                         "boot": boot, "tries": tries}
    save(store, state)
    _task_row(store, "timer_claim", row, now=now, run_id=run_id, due=due, tries=tries)
    return row


@row_writer
def release_timer(store: StoreLike, ident: str, *, now: float, why: str) -> dict[str, Any] | None:
    """A claim that reached no words is let go, to fire again at the next look;
    after `TIMER_TRIES` it is settled `unspoken` instead (once, and no nag)."""
    state = load(store)
    row = _timer_row(state, ident)
    if row is None or not isinstance(row.get(FIRING_FIELD), Mapping):
        return None
    if as_int(row[FIRING_FIELD].get("tries")) >= TIMER_TRIES:
        return fired_timer(store, ident, now=now, outcome=f"unspoken:{why}")
    firing = row.pop(FIRING_FIELD)
    save(store, state)
    _task_row(store, "timer_released", row, now=now, why=why, run_id=firing.get("run_id"))
    return row


@row_writer
def fired_timer(store: StoreLike, ident: str, *, now: float, outcome: str,
                fired_ts: float | None = None) -> dict[str, Any] | None:
    """BRIEF 535 (2), (4): SETTLED. The row records the time asked, the time
    fired and the difference; a one-time timer is `fired` and ends there (no
    repeat, no nag), a recurring one moves to its next time, past now, so a
    missed run of them fires once and does not stack."""
    state = load(store)
    row = _timer_row(state, ident)
    if row is None or not isinstance(row.get(FIRING_FIELD), Mapping):
        return None
    firing = row.pop(FIRING_FIELD)
    due = as_float(firing.get("due"))
    fired = float(fired_ts if fired_ts is not None else as_float(firing.get("claimed"), now))
    entry = {"asked": due, "fired": round(fired, 3), "late_s": round(fired - due, 1),
             "run_id": firing.get("run_id"), "outcome": outcome}
    timer = dict(row.get(TIMER_FIELD) or {})
    timer["fires"] = [*(timer.get("fires") or ()), entry][-MISSED_KEEP:]
    timer.pop("tries", None)
    row[TIMER_FIELD] = timer
    row["last_fired_ts"] = fired
    row["fired_count"] = as_int(row.get("fired_count")) + 1
    row["last_occurrence_ts"] = max(due, fired)
    schedule = row.get(SCHEDULE_FIELD) or {}
    if row.get("status") != "open":
        row["next_due_ts"] = None  # cancelled while it fired: it stays cancelled
    elif schedule.get("repeat") == "once":
        row["status"] = "fired"
        row["next_due_ts"] = None
    else:
        row["next_due_ts"] = next_due(schedule, after=max(due, fired, float(now)))
    save(store, state)
    _task_row(store, "timer_fired", row, now=now, asked_ts=due, fired_ts=round(fired, 3),
              late_s=entry["late_s"], run_id=firing.get("run_id"), outcome=outcome)
    return row


def timer_note(row: Mapping[str, Any], *, now: float) -> str:
    """The firing turn's directive: what was asked, when, how late, and that
    it is said aloud now whoever is there."""
    timer = row.get(TIMER_FIELD) or {}
    schedule = row.get(SCHEDULE_FIELD) or {}
    tz = str(schedule.get("tz") or DEFAULT_TZ)
    firing = row.get(FIRING_FIELD) if isinstance(row.get(FIRING_FIELD), Mapping) else {}
    due = as_float((firing or {}).get("due"), as_float(row.get("next_due_ts"), now))
    local = _dt.datetime.fromtimestamp(due, _zone(tz))
    late = float(now) - due
    asker = "he set" if row.get(ASKED_BY_FIELD, "ryan") == "ryan" else "you set"
    when = f"for {clock_words(f'{local:%H:%M}')}"
    lateness = (f" It is {late_words(late)}: your brain was not running at its time; say "
                "how late it is." if late >= 120.0 else "")
    label = str(timer.get("label") or "timer")
    act = str(row.get("do") or "")
    what = (f"Say aloud that the {label} timer is up." if act.startswith("say the ")
            and act.endswith(" timer is up") else f"Do what was asked: {act}.")
    return (f"[timer] A timer {asker} has gone off: {label}, {when}.{lateness} {what} "
            "Do it now, aloud, whether or not anyone is in the room and even if you were "
            "told to be quiet: it was asked for. Once, in a short line; it is not repeated.")


def task_want(row: Mapping[str, Any], *, now: float, eased: bool = True) -> float:
    """BRIEF 513 (3), 517: the nag. The want at the due instant, growing
    STEADILY while it stays undone -- start x (1 + undone / `TASK_GROW_S`), no
    counter, no cap, not doubling (517) -- less what "not now" left, halving
    every `EASE_HL_S`. 0.0 when not due. PURE."""
    due = row.get(DUE_FIELD)
    if not isinstance(due, Mapping):
        return 0.0
    base = TASK_HIS_WANT if row.get(ASKED_BY_FIELD, "ryan") == "ryan" else TASK_OWN_WANT
    want = base * (1.0 + max(0.0, float(now) - as_float(due.get("since"))) / TASK_GROW_S)
    ease = row.get("eased")
    if eased and isinstance(ease, Mapping):
        want -= pressure(as_float(ease.get("at")), now=now, weight=as_float(ease.get("by")),
                         half_life=EASE_HL_S)
    return max(0.0, want)


def _briefing_given_since(state: Mapping[str, Any], since: float) -> bool:
    """BRIEF 960: today's briefing was GIVEN to him, whole, after `since`:
    the ONE mark (`GIVEN_FIELD` on the briefing task), written when a reply
    that read it was spoken to him. A tool call alone is not a delivery (an
    inner pass reads it to itself), and until 960 this read the tool-call
    rows by the name `briefing`, which the tool (`briefing_read`) never had."""
    row = briefing_row(state)
    given = (row or {}).get(GIVEN_FIELD)
    return isinstance(given, Mapping) and bool(given.get("whole")) \
        and as_float(given.get("at")) >= float(since)


def _mark_done(row: dict[str, Any], *, now: float, by: str) -> None:
    due = row.pop(DUE_FIELD, None) or {}
    row["undone_due"] = dict(due)
    row["done_ts"] = float(now)
    row["late_s"] = round(max(0.0, float(now) - as_float(due.get("since"))), 1)
    row["done_by"] = by
    row["done_count"] = as_int(row.get("done_count")) + 1
    row.pop("eased", None)
    row.pop("armed", None)
    if row.get("fire_mode") == "once":
        row["status"] = "fired"


def _occur(row: dict[str, Any], latest: float, zone: str, *,
           between: Sequence[float] = ()) -> bool:
    """BRIEF 513 (3): ONE occurrence held. The occurrence at `latest` is due
    now; one still due when it comes, and any passed `between`, are MISSED
    (the row's `missed`, the last `MISSED_KEEP` robot-days): shown, never
    done late. Whether any was missed. 678b's briefing job makes its day's
    occurrence by this same rule (`make_briefing_task`)."""
    schedule = row.get(SCHEDULE_FIELD) or {}
    gone = [robot_day(h, zone).isoformat() for h in between]
    if isinstance(row.get(DUE_FIELD), Mapping):
        gone.insert(0, str(row[DUE_FIELD].get("day")))
    if gone:
        row["missed"] = [*(row.get("missed") or ()), *gone][-MISSED_KEEP:]
    row[DUE_FIELD] = {"since": latest, "day": robot_day(latest, zone).isoformat()}
    row.pop("eased", None)
    row.pop("undone_due", None)
    row.pop("tried_ts", None)
    row["last_occurrence_ts"] = latest
    row["next_due_ts"] = next_due(schedule, after=latest) \
        if schedule.get("repeat") != "once" else None
    return bool(gone)


@row_writer
def refresh_tasks(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ,
                  offer: bool = True) -> dict[str, Any]:
    """BRIEF 513 (3), (4), (5): the residents spin's call. A task whose time has
    come is DUE (one occurrence held; a newer one replaces it and the row says
    missed), a due briefing he has already asked for is done by that ask, and
    every due task's item is offered again at its want now (`agenda.offer`), so
    the nag grows on the agenda too. Returns `{due, missed, done_by_ask,
    offered, own_hand}`. Never speaks."""
    state = load(store)
    made: list[str] = []
    missed: list[str] = []
    asked: list[str] = []
    since_of: dict[str, float] = {}
    rows = [r for r in (state.get("intentions") or ()) if isinstance(r, dict)]
    for row in rows:
        #: BRIEF 535: a timer is never DUE; it fires (`timers_due`).
        if not is_task(row) or row.get("status") != "open" or is_timer(row):
            continue
        held = row.get(HELD_FIELD)
        if isinstance(held, Mapping) and as_float(held.get("at")) <= float(now):
            #: BRIEF 770 (2): today's briefing, moved to a time, is due from it.
            row.pop(HELD_FIELD, None)
            if not isinstance(row.get(DUE_FIELD), Mapping):
                row[DUE_FIELD] = {"since": as_float(held.get("at")),
                                  "day": str(held.get("day"))}
                made.append(str(row.get("id")))
                since_of[str(row.get("id"))] = as_float(held.get("at"))
        schedule = row[SCHEDULE_FIELD]
        zone = str(schedule.get("tz") or tz)
        hits = occurrences(schedule, after=as_float(row.get("last_occurrence_ts"),
                                                    as_float(row.get("created_ts"))), upto=now)
        if hits:
            latest = hits[-1]
            if _occur(row, latest, zone, between=hits[:-1]):
                missed.append(str(row.get("id")))
            made.append(str(row.get("id")))
            since_of[str(row.get("id"))] = latest
        due = row.get(DUE_FIELD)
        #: BRIEF 960: the briefing task itself is closed by its delivery
        #: (`briefing_given`) and nothing else; a task of his about the news
        #: is done by that same mark.
        if isinstance(due, Mapping) and not is_briefing_task(row) \
                and BRIEFING_RE.search(str(row.get("do") or "")) \
                and _briefing_given_since(state, as_float(due.get("since"))):
            _mark_done(row, now=now, by="his_ask")
            asked.append(str(row.get("id")))
    if made or asked:
        save(store, state)
    for ident in made:
        row = next(r for r in rows if str(r.get("id")) == ident)
        _task_row(store, "due", row, now=now, since=since_of[ident],
                  missed=len(row.get("missed") or ()) if ident in missed else None)
    for ident in asked:
        row = next(r for r in rows if str(r.get("id")) == ident)
        _drop_agenda(store, ident, now=now)
        _task_row(store, "done", row, now=now, by="his_ask", late_s=row.get("late_s"))
    offered = 0
    if offer:
        for item in agenda_items(store, now=now, tz=tz):
            if item.store_key.startswith((TASK_NOTE_PREFIX, FOUND_NOTE_PREFIX)):
                ref, _created = agenda.offer(store, item, now=now)
                offered += 1 if ref else 0
    return {"due": made, "missed": missed, "done_by_ask": asked, "offered": offered,
            "own_hand": own_hand_due(store, now=now)}


def own_hand_due(store: StoreLike, *, now: float) -> list[str]:
    """The due tasks of the robot's own hand its reading pass may run now: a
    try that reached nothing leaves `TRY_W` halving every `TRY_HL_S`."""
    out = []
    for row in load(store).get("intentions") or ():
        if not is_task(row) or row.get("status") != "open" or owed_to_him(row) \
                or not isinstance(row.get(DUE_FIELD), Mapping):
            continue
        tried = as_float(row.get("tried_ts")) or None
        if tried and pressure(tried, now=now, weight=TRY_W, half_life=TRY_HL_S) > TRY_WANT:
            continue
        out.append(str(row.get("id")))
    return out


def task_reading(store: StoreLike, ident: str, *, now: float) -> dict[str, Any] | None:
    """What the reading pass is handed for a due own-hand task (`goals.lookup_step`'s
    `why`/`topic`), or None."""
    if ident not in own_hand_due(store, now=now):
        return None
    row = next(r for r in load(store).get("intentions") or () if str(r.get("id")) == ident)
    return {"id": ident, "topic": str(row.get("do") or ""),
            "why": f"task {ident}: a task of yours, due now -- carry it out"}


@row_writer
def record_task_finding(store: StoreLike, ident: str, got: Mapping[str, Any] | None, *,
                        now: float, by: str = "") -> dict[str, Any]:
    """BRIEF 513 (3): an own-hand task's reading. Something sourced: the task is
    DONE and what it found is kept on the row (`found`), told as a finding is.
    Nothing: it stays due, and the try's pressure spaces the next."""
    from . import goals

    found = goals.findings_of(got if isinstance(got, Mapping) else {})
    state = load(store)
    row = next((r for r in state.get("intentions") or ()
                if isinstance(r, dict) and str(r.get("id")) == ident), None)
    if row is None or not isinstance(row.get(DUE_FIELD), Mapping):
        return {"advanced": False, "id": ident, "refused": "no due task answers"}
    if not found:
        row["tried_ts"] = float(now)
        save(store, state)
        _task_row(store, "tried", row, now=now, by=by)
        return {"advanced": False, "id": ident, "refused": "the reading reached nothing"}
    text = truncate("; ".join(f"{f.get('text')} (source: {f.get('source')})" for f in found),
                    FOUND_CHARS)
    row["found"] = {"at": float(now), "text": text, "told": False}
    _mark_done(row, now=now, by=by or "own_hand")
    save(store, state)
    _task_row(store, "done", row, now=now, by=row["done_by"], late_s=row.get("late_s"),
              found=len(found))
    for item in agenda_items(store, now=now):
        if item.store_key == FOUND_NOTE_PREFIX + ident:
            agenda.offer(store, item, now=now)
    return {"advanced": True, "id": ident, "found": len(found)}


def task_item(row: Mapping[str, Any], *, now: float) -> agenda.Item | None:
    """The one agenda item a task offers now, or None. PURE.

    Due and owed to him: an attentive episode, at its want now (`task_want`),
    kept until done. Found and untold: any opening, 499's want. A due task of
    its own hand has no item: the reading pass does it."""
    ident = str(row.get("id") or "")
    found = row.get("found")
    if isinstance(found, Mapping) and not found.get("told"):
        his = row.get(ASKED_BY_FIELD, "ryan") == "ryan"
        return agenda.Item(subject=ident, origin="intention",
                           best_moment=agenda.MOMENT_ANY,
                           value_asked=FOUND_HIS_WANT if his else FOUND_OWN_WANT,
                           why=truncate(f"you carried out a task ({row.get('do')}) and want "
                                        "to tell him what you found", NOTE_CHARS),
                           store_key=FOUND_NOTE_PREFIX + ident,
                           until_told=FOUND_NOTE_PREFIX + ident)
    if row.get("status") != "open" or not isinstance(row.get(DUE_FIELD), Mapping) \
            or not owed_to_him(row):
        return None
    if (row.get("trigger") or {}).get("on") and not armed_live(row, now=now):
        return None
    return agenda.Item(subject=ident, origin="intention",
                       best_moment=agenda.MOMENT_ATTENTIVE,
                       value_asked=max(0.01, round(task_want(row, now=now), 4)),
                       why=truncate(f"a task of yours is due: {task_do(row)}", NOTE_CHARS),
                       store_key=TASK_NOTE_PREFIX + ident,
                       until_told=TASK_NOTE_PREFIX + ident)


def task_note(store: StoreLike, key: str, *, now: float | None = None) -> str:
    """The words a task's item is raised with (`residents.note_for_key`): what
    to do, when it was due and how late it is; or what was found."""
    name = str(key or "")
    ident = name.split(":", 1)[1] if ":" in name else ""
    row = next((r for r in load(store).get("intentions") or ()
                if isinstance(r, Mapping) and str(r.get("id")) == ident), None)
    if row is None:
        return ""
    tz = str((row.get(SCHEDULE_FIELD) or {}).get("tz") or DEFAULT_TZ)
    if name.startswith(FOUND_NOTE_PREFIX):
        found = row.get("found") or {}
        return truncate(f"a task you carried out at {when_words(as_float(found.get('at')), tz)}"
                        f" ({row.get('do')}); what you found: {found.get('text')}", NOTE_CHARS)
    due = row.get(DUE_FIELD)
    if not isinstance(due, Mapping):
        return ""
    since = as_float(due.get("since"))
    at = float(now) if now is not None else _dt.datetime.now(_dt.UTC).timestamp()
    if is_briefing_task(row):
        return truncate(briefing_offer_note(row), NOTE_CHARS)
    asker = "he asked you to" if row.get(ASKED_BY_FIELD, "ryan") == "ryan" else "you meant to"
    return truncate(f"{asker}: {row.get('do')} -- it was due {when_words(since, tz)}, "
                    f"{late_words(at - since)} now; say so if it is late", NOTE_CHARS)


def task_line(row: Mapping[str, Any], *, now: float) -> str:
    """The robot's own mind block, while a task is due. PURE."""
    due = row.get(DUE_FIELD)
    if not is_task(row) or row.get("status") != "open" or not isinstance(due, Mapping):
        return ""
    since = as_float(due.get("since"))
    tz = str((row.get(SCHEDULE_FIELD) or {}).get("tz") or DEFAULT_TZ)
    local = _dt.datetime.fromtimestamp(since, _zone(tz))
    return (f"a task due since {clock_words(f'{local:%H:%M}')} ({late_words(now - since)}), "
            f"still to do: {task_do(row)} (task id: {row.get('id')})")


# ------------------------------------- BRIEF 538: due while he is in the room

#: **BRIEF 538 (decision 200): A TASK OWED TO HIM THAT COMES DUE WHILE HE IS IN
#: THE ROOM IS RAISED THEN.** Ryan: "I might say "remind me at 2:00" but then if
#: I don't say anyting to the robot hours may go by without it reminding me".
#: 513 made a due task wait for an opening, and a man already at his desk makes
#: none; his being present is the opening. The brain's `mind_loop/room_tasks.py`
#: reads who is in the room and the pause; this half is the ledger's: WHICH
#: tasks may be raised that way, and the line they are raised with.


def room_raisable(row: Mapping[str, Any] | None) -> bool:
    """A task the room path may raise: open, DUE, owed to him, not a timer
    (535 fires those), not waiting on an opening of its own (`when`), and not
    put off with "later" (an eased task keeps 513's way back: it returns at an
    opening as its want recovers). PURE."""
    if not is_task(row) or is_timer(row) or row.get("status") != "open":  # type: ignore[union-attr]
        return False
    assert isinstance(row, Mapping)
    if not isinstance(row.get(DUE_FIELD), Mapping) or not owed_to_him(row):
        return False
    if (row.get("trigger") or {}).get("on"):
        return False
    return not isinstance(row.get("eased"), Mapping)


def room_tasks_due(store: StoreLike) -> list[dict[str, Any]]:
    """Every task `room_raisable` passes, oldest due first."""
    rows = [dict(r) for r in load(store).get("intentions") or () if room_raisable(r)]
    return sorted(rows, key=lambda r: as_float((r.get(DUE_FIELD) or {}).get("since")))


def his_task(row: Mapping[str, Any]) -> bool:
    """He asked for it (`asked_by`), as against one the robot set itself."""
    return row.get(ASKED_BY_FIELD, "ryan") == "ryan"


def room_task_note(row: Mapping[str, Any], *, now: float, quiet: bool = False) -> str:
    """The directive the room raise's turn carries: what is due, since when, and
    that the robot speaks up of its own accord now that it has come due with
    him here. `quiet`: he told it to be quiet, and this is his own task."""
    due = row.get(DUE_FIELD) or {}
    since = as_float(due.get("since"), now)
    tz = str((row.get(SCHEDULE_FIELD) or {}).get("tz") or DEFAULT_TZ)
    local = _dt.datetime.fromtimestamp(since, _zone(tz))
    asker = "he asked you to" if his_task(row) else "you meant to"
    late = float(now) - since
    lateness = f" ({late_words(late)})" if late >= 120.0 else ""
    hush = (" He told you to be quiet, but he asked for this, so say it."
            if quiet and his_task(row) else "")
    if is_briefing_task(row):
        return ("[task] " + briefing_offer_note(row)
                + f" He is here: speak up now, of your own accord.{hush}")
    return (f"[task] A task has come due while he is here: {asker} {row.get('do')}, "
            f"due {clock_words(f'{local:%H:%M}')}{lateness}. Speak up now, of your own "
            f"accord; he need not be looking at you.{hush} Once, in a short line. If he "
            "says later or not now, use the task tool's `later`.")


def mark_raised_in_room(store: StoreLike, ident: str, *, now: float,
                        **cite: Any) -> dict[str, Any] | None:
    """513's stamp (`fired`: the raise is the task DONE), stamped BEFORE the
    act, the agenda item dropped with it, and one `raised_in_room` row citing
    the `person.enter` that says he is here (`cite`). None if no row."""
    row = fired(store, ident, now=now)
    if row is None:
        return None
    _drop_agenda(store, ident, now=now)
    _task_row(store, "raised_in_room", row, now=now, **cite)
    return row


def spent_by_firing(row: Mapping[str, Any] | None) -> bool:
    """Does the raise that fired this row take its agenda item with it? A
    closed row, and a task done or told (a recurring one stays open)."""
    if not isinstance(row, Mapping):
        return False
    if row.get("status") != "open":
        return True
    return is_task(row) and not isinstance(row.get(DUE_FIELD), Mapping)


# ------------------------------------ BRIEF 678b: the briefing is his daily task

#: **BRIEF 678b (decision 192, Ryan's ruling on 678): THE BRIEFING JOB MAKES
#: THE DAY'S TASK.** Ryan: "I asked in the original spec for a scheduled task
#: ... Let's have the briefing job schedule it on the first run after the
#: nightly job ... if it's not closed for the day, close it and create a new
#: one for the new day." 678 made the briefing a ritual; it is a task of this
#: ledger instead, in 513's shape, and the ritual is closed.
#:
#: * ONE row (`BRIEFING_TASK_ID`), asked by him, written by the summarise job
#:   (`brain/integrations/briefing.py`, its first summary of a robot-day after
#:   the nightly window): `make_briefing_task`. Its schedule is no clock
#:   (`REPEAT_BRIEFING`: `refresh_tasks` never makes it due); each day's
#:   occurrence is the job's run, due from then, by 513's own rule (`_occur`):
#:   yesterday's, still due when today's is made, goes to `missed` -- shown,
#:   never read late (`briefing_today`) -- and nothing is deleted.
#: * A task like any other, its lifecycle 513's UNCHANGED (Ryan: "The original
#:   behavior was fine, I just want a daily task set up"): listed, its want
#:   grows until done (517), raised at an opening or in the room (538), and
#:   done by 513's own rules -- read to him (`briefing_read`: done at once on
#:   his turn, `briefing_done`, and by 513's ask rule on the spin), raised
#:   (offered, and declined or not), or his "skip it".
#: * His switch is ONE setting on this row (`BRIEFING_SETTING`), which the job
#:   reads: "stop the morning briefing" stores it off (today's open one is
#:   closed, nothing is made after), "every morning" puts it back.
BRIEFING_TASK_ID = "task morning briefing"
BRIEFING_TASK_DO = "give Ryan today's briefing"
REPEAT_BRIEFING = "on_briefing"
BRIEFING_SCHEDULE_WORDS = "each morning, when the briefing job has his briefing"
#: Who made it, and on whose word (513's `source` and `asked_by`).
BRIEFING_JOB = "briefing_summarize"
BRIEFING_ON_HIS_WORD = "decision 192; 678b (2026-11-28): the briefing job schedules it"
BRIEFING_SETTING = "morning_briefing"
#: How a day's briefing was closed (`done_by`): read to him is 513's own
#: `his_ask`; a raise is 513's `raised`.
BY_READ = "his_ask"
BY_SKIPPED = "skipped"
BY_STOPPED = "stopped"
BRIEFING_CLOSERS = (BY_READ, BY_SKIPPED, BY_STOPPED)
#: The words a task ask is about the morning briefing by (`is_briefing_words`).
BRIEFING_WORDS = ("briefing", "morning news")
BRIEFING_OFFER_NOTE = (
    "his briefing for today came in at {at} and he has not had it: offer it in one "
    "short line, asking if he wants it now; do not read it yet. On his yes, call "
    "briefing_read and read it to him.")
#: **BRIEF 960: GIVEN IS WHAT WAS SAID TO HIM.** On 12-11 the robot read the
#: briefing out unasked when he arrived (a presence turn, 15:30Z), the tool's
#: mark ran only on a voice or web turn, and the task stood open: it was
#: offered again at 16:02 ("still sitting here unread") and, asked "Didn't you
#: read it when I woke up?", the robot invented a reason. THE ONE MARK is
#: `GIVEN_FIELD` on this row, written by `briefing_given` when a reply that
#: read the briefing reached him (its speech outcome, `spoken` or `cut`: the
#: path that spoke it, any turn); every offer reads it. A delivery that gave
#: only some of the stories keeps the task due for THE REST, and the offer
#: names the rest: never "unread", never "he has not had it".
GIVEN_FIELD = "given"
#: The rest named in an offer: this many stories, each at most this long.
GIVEN_REST_KEEP = 7
GIVEN_LEAD_CHARS = 90
BRIEFING_REST_NOTE = (
    "you gave him part of today's briefing at {at}, not all of it ({told}); still his "
    "to hear: {rest}. If you offer it, offer only that, in one short line, and never "
    "call it unread or say he has not had it. On his yes, call briefing_read and read "
    "him only those.")
BRIEFING_SAID = {
    "on": "The morning briefing is on: each morning, once it comes in, it's on my list "
          "for you.",
    "off": "The morning briefing is off: I won't line one up until you ask again. Ask "
           "for the news any time.",
    BY_SKIPPED: "No briefing today; it's back tomorrow.",
    #: BRIEF 960 (B): his "you gave it to me", never the daily one off.
    "given": "Today's briefing is marked given; tomorrow's comes as usual.",
    "at": "Today's briefing is moved to {at}: it's on my list for you from then. "
          "Tomorrow's comes as usual.",
}


def is_briefing_task(row: Mapping[str, Any] | None) -> bool:
    """The briefing job's own task (678b). PURE."""
    return is_task(row) and str(row.get("id")) == BRIEFING_TASK_ID  # type: ignore[union-attr]


def is_briefing_words(*texts: Any) -> bool:
    """Is a task ask about the morning briefing (`briefing` in his words)? PURE."""
    words = " ".join(slug(t) for t in texts if isinstance(t, str) and t)
    return any(f" {slug(w)} " in f" {words} " for w in BRIEFING_WORDS)


def briefing_row(state: Mapping[str, Any]) -> dict[str, Any] | None:
    return next((r for r in state.get("intentions") or ()
                 if isinstance(r, dict) and is_briefing_task(r)), None)


def briefing_setting(state: Mapping[str, Any]) -> dict[str, Any]:
    """The one setting the job reads: `{on, at, by}`; on when never set. PURE."""
    got = state.get(BRIEFING_SETTING)
    out = dict(got) if isinstance(got, Mapping) else {}
    out["on"] = out.get("on") is not False
    return out


def briefing_today(row: Mapping[str, Any], *, now: float) -> bool:
    """Is its due occurrence TODAY's (the robot-day of `now`)? PURE."""
    due = row.get(DUE_FIELD)
    if not isinstance(due, Mapping):
        return False
    tz = str((row.get(SCHEDULE_FIELD) or {}).get("tz") or DEFAULT_TZ)
    return str(due.get("day")) == robot_day(now, tz).isoformat()


def given_today(row: Mapping[str, Any] | None, *, now: float) -> dict[str, Any] | None:
    """BRIEF 960: the ONE mark, when it is TODAY's (the robot-day of `now`):
    `{at, whole, told, rest, ...}`, else None. PURE."""
    given = (row or {}).get(GIVEN_FIELD)
    if not isinstance(given, Mapping):
        return None
    tz = str(((row or {}).get(SCHEDULE_FIELD) or {}).get("tz") or DEFAULT_TZ)
    if str(given.get("day")) != robot_day(now, tz).isoformat():
        return None
    return dict(given)


def briefing_due(state: Mapping[str, Any], *, now: float) -> dict[str, Any]:
    """ONE reader for the Self block: `{due, since, given}` -- switched on,
    and TODAY's occurrence made and not done; BRIEF 960: `given` is today's
    delivery mark (`given_today`) whether or not it is still due (a part
    given leaves it due for the rest). PURE."""
    row = briefing_row(state)
    out: dict[str, Any] = {"due": False, "since": None, "given": None}
    if row is None:
        return out
    out["given"] = given_today(row, now=now)
    if row.get("status") != "open" or not briefing_setting(state)["on"]:
        return out
    if not briefing_today(row, now=now):
        return out
    out.update(due=True, since=as_float((row.get(DUE_FIELD) or {}).get("since")))
    return out


def _local_hhmm(epoch_s: float, row: Mapping[str, Any]) -> str:
    tz = str((row.get(SCHEDULE_FIELD) or {}).get("tz") or DEFAULT_TZ)
    return f"{_dt.datetime.fromtimestamp(float(epoch_s), _zone(tz)):%H:%M}"


def story_lead(story: Any) -> str:
    """A story's first sentence, short: how the rest is named. PURE."""
    text = " ".join(str(story or "").split())
    head = _re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]
    return truncate(head, GIVEN_LEAD_CHARS)


def briefing_offer_note(row: Mapping[str, Any]) -> str:
    """BRIEF 960: THE OFFER'S WORDS, every place that offers the briefing
    (the agenda raise, the room raise): the whole of it when none was given
    today, only the rest after a part. PURE."""
    due = row.get(DUE_FIELD) or {}
    given = row.get(GIVEN_FIELD)
    if isinstance(given, Mapping) and not given.get("whole") \
            and str(given.get("day")) == str(due.get("day")) and given.get("rest"):
        return briefing_rest_note(given, row)
    return BRIEFING_OFFER_NOTE.format(
        at=clock_words(_local_hhmm(as_float(due.get("since")), row)))


def briefing_rest_note(given: Mapping[str, Any], row: Mapping[str, Any]) -> str:
    """BRIEF 960 (4): what was given, when, and what remains. PURE."""
    told = int(as_int(given.get("told_n")))
    of = int(as_int(given.get("of_n")))
    told_words = (f"{told} of its {of} stories" if told else
                  f"what you said read from it, but none of its {of} stories")
    rest = "; ".join(str(r) for r in given.get("rest") or ())
    return BRIEFING_REST_NOTE.format(at=clock_words(_local_hhmm(as_float(given.get("at")),
                                                                row)),
                                     told=told_words, rest=rest)


def task_do(row: Mapping[str, Any]) -> str:
    """A task's act as an offer names it; BRIEF 960: today's briefing after
    a part was given is THE REST of it. PURE."""
    if is_briefing_task(row):
        given = row.get(GIVEN_FIELD)
        due = row.get(DUE_FIELD) or {}
        if isinstance(given, Mapping) and not given.get("whole") \
                and str(given.get("day")) == str(due.get("day")) and given.get("rest"):
            return ("give Ryan the rest of today's briefing (part given at "
                    f"{clock_words(_local_hhmm(as_float(given.get('at')), row))}): "
                    + "; ".join(str(r) for r in given.get("rest") or ()))
    return str(row.get("do") or "")


def _briefing_new(*, now: float, tz: str) -> dict[str, Any]:
    trigger = {"kind": "schedule", "classes": [], "verbs": [],
               "refractory_s": DEFAULT_REFRACTORY_S}
    row = new_intention(BRIEFING_TASK_DO, date=_local_day(now, tz), now=now, trigger=trigger,
                        fire_mode="recurring", origin="self", stakes="relational",
                        created_by=BRIEFING_JOB, intention_id_override=BRIEFING_TASK_ID)
    row.update({TASK_FIELD: True,
                SCHEDULE_FIELD: {"repeat": REPEAT_BRIEFING, "tz": tz},
                ASKED_BY_FIELD: "ryan", "source": BRIEFING_JOB,
                "on_his_word": BRIEFING_ON_HIS_WORD,
                "last_occurrence_ts": float(now), "next_due_ts": None})
    return row


@row_writer
def make_briefing_task(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ,
                       summary_at: str = "") -> dict[str, Any]:
    """BRIEF 678b (1), (3): the job's run makes TODAY's occurrence, due from
    `now`, once per robot-day: yesterday's, if still due, is missed by 513's
    rule (`_occur`). Nothing when he stopped it (`BRIEFING_SETTING`). Returns
    `{made, id, day, missed, why}`."""
    state = load(store)
    day = robot_day(now, tz).isoformat()
    out: dict[str, Any] = {"made": False, "id": BRIEFING_TASK_ID, "day": day, "missed": [],
                           "why": ""}
    if not briefing_setting(state)["on"]:
        out["why"] = "stopped: he said stop the morning briefing"
        return out
    rows = list(state.get("intentions") or ())
    row = briefing_row(state)
    created = row is None
    if row is None:
        row = _briefing_new(now=now, tz=tz)
        rows.append(row)
    elif str(row.get("made_day") or "") == day:
        out["why"] = "today's is already made"
        return out
    held = row.get(DUE_FIELD)
    row["status"] = "open"
    if _occur(row, float(now), tz) and isinstance(held, Mapping):
        out["missed"] = [str(held.get("day"))]
    row["made_day"] = day
    row["summary_at"] = summary_at or None
    #: BRIEF 770 (2): a time set for TODAY before the job ran holds today's
    #: until then; any other day's hold is gone (tomorrow's is made as ever).
    hold = row.pop(HELD_FIELD, None)
    if isinstance(hold, Mapping) and str(hold.get("day")) == day \
            and as_float(hold.get("at")) > float(now):
        row.pop(DUE_FIELD, None)
        row[HELD_FIELD] = dict(hold)
    state["intentions"] = cap(rows)
    save(store, state)
    if created:
        append_ledger(store, LEDGER_SOURCE, {"event": "add", "id": BRIEFING_TASK_ID,
                                             "origin": row.get("origin"), "do": row.get("do"),
                                             "source": BRIEFING_JOB}, writer=WRITER)
    for gone in out["missed"]:
        _task_row(store, "missed", row, now=now, day=gone)
    if isinstance(row.get(HELD_FIELD), Mapping):
        _task_row(store, "held", row, now=now, day=day, until=row[HELD_FIELD]["at"],
                  summary_at=summary_at or None, source=BRIEFING_JOB)
    else:
        _task_row(store, "due", row, now=now, since=float(now), day=day,
                  summary_at=summary_at or None, source=BRIEFING_JOB)
    out["made"] = True
    return out


@row_writer
def _close_briefing(store: StoreLike, by: str, *, now: float) -> dict[str, Any] | None:
    state = load(store)
    row = briefing_row(state)
    hold = (row or {}).get(HELD_FIELD)
    if row is not None and isinstance(hold, Mapping) \
            and not isinstance(row.get(DUE_FIELD), Mapping):
        #: BRIEF 770 (2): today's, moved to a time, is skipped or stopped too.
        row.pop(HELD_FIELD)
        row[DUE_FIELD] = {"since": min(float(now), as_float(hold.get("at"))),
                          "day": str(hold.get("day"))}
    if row is None or not isinstance(row.get(DUE_FIELD), Mapping):
        return None
    _mark_done(row, now=now, by=by)
    save(store, state)
    return row


def briefing_done(store: StoreLike, *, now: float, by: str = BY_READ) -> dict[str, Any] | None:
    """BRIEF 678b (2): the held occurrence is DONE by 513's `_mark_done` --
    read to him on his turn, his "skip it", or stopped; its agenda item
    leaves. None when nothing was due."""
    if by not in BRIEFING_CLOSERS:
        raise ValueError(f"the briefing is closed by one of {BRIEFING_CLOSERS}, not {by!r}")
    row = _close_briefing(store, by, now=now)
    if row is None:
        return None
    _drop_agenda(store, BRIEFING_TASK_ID, now=now)
    _task_row(store, "done", row, now=now, by=by, late_s=row.get("late_s"))
    return row


@row_writer
def _give_briefing(store: StoreLike, *, now: float, stories: Sequence[str],
                   told: Sequence[int], cite: Mapping[str, Any]
                   ) -> tuple[dict[str, Any] | None, bool]:
    state = load(store)
    row = briefing_row(state)
    if row is None:
        return None, False
    hold = row.get(HELD_FIELD)
    tz = str((row.get(SCHEDULE_FIELD) or {}).get("tz") or DEFAULT_TZ)
    day = robot_day(now, tz).isoformat()
    if isinstance(hold, Mapping) and not isinstance(row.get(DUE_FIELD), Mapping) \
            and str(hold.get("day")) == day:
        #: BRIEF 770 (2)'s hold, as `_close_briefing`: given before its time.
        row.pop(HELD_FIELD)
        row[DUE_FIELD] = {"since": min(float(now), as_float(hold.get("at"))), "day": day}
    due = row.get(DUE_FIELD)
    if row.get("status") != "open" or not isinstance(due, Mapping) \
            or str(due.get("day")) != day:
        return None, False
    n = len(stories)
    before = row.get(GIVEN_FIELD)
    #: Two parts the same day add up: what is still his is what NO delivery
    #: of today's summary has told him.
    had = set(as_int(i) for i in (before or {}).get("told") or ()) \
        if isinstance(before, Mapping) and str(before.get("day")) == day \
        and int(as_int(before.get("of_n"))) == n else set()
    told_all = sorted({int(i) for i in told if 0 <= int(i) < n} | had)
    rest = [story_lead(stories[i]) for i in range(n) if i not in told_all]
    whole = not rest
    row[GIVEN_FIELD] = {"at": round(float(now), 3), "day": day, "whole": whole,
                        "told": told_all, "told_n": len(told_all), "of_n": n,
                        "rest": rest[:GIVEN_REST_KEEP],
                        **{k: v for k, v in cite.items() if v not in (None, "")}}
    if whole:
        _mark_done(row, now=now, by=BY_READ)
    save(store, state)
    return row, whole


def briefing_given(store: StoreLike, *, now: float, stories: Sequence[str],
                   told: Sequence[int], **cite: Any) -> dict[str, Any] | None:
    """BRIEF 960: A REPLY THAT READ TODAY'S BRIEFING REACHED HIM (the brain's
    speech outcome, any turn that spoke it), at `now`, its last spoken token.
    `told`: the indices of `stories` it gave. All of them given (this
    delivery and today's earlier ones together) is the task DONE by 513's
    `_mark_done`; a part leaves it due, the offer naming only THE REST. Either
    way the ONE mark (`GIVEN_FIELD`) says when, and every offer reads it.
    None when nothing of today's was due."""
    row, whole = _give_briefing(store, now=now, stories=list(stories), told=list(told),
                                cite=cite)
    if row is None:
        return None
    given = dict(row[GIVEN_FIELD])
    if whole:
        _drop_agenda(store, BRIEFING_TASK_ID, now=now)
        _task_row(store, "done", row, now=now, by=BY_READ, late_s=row.get("late_s"),
                  given=given)
    else:
        _task_row(store, "given_part", row, now=now, given=given)
    return row


@row_writer
def _store_setting(store: StoreLike, on: bool, *, now: float, said: str) -> bool:
    state = load(store)
    was = briefing_setting(state)["on"]
    state[BRIEFING_SETTING] = {"on": bool(on), "at": round(float(now), 3), "by": "ryan",
                               "said": truncate(said, QUOTE_CHARS) if said else None}
    save(store, state)
    return was


def set_briefing(store: StoreLike, on: bool, *, now: float, said: str = "") -> dict[str, Any]:
    """BRIEF 678b (5): his "stop the morning briefing" (off: today's open one
    is closed, and the job makes none until he says otherwise) and "every
    morning" (on). ONE setting, on this row. `{ok, on, was, said, closed}`."""
    was = _store_setting(store, on, now=now, said=said)
    closed = None if on else briefing_done(store, now=now, by=BY_STOPPED)
    append_ledger(store, LEDGER_SOURCE, {"event": "briefing_" + ("on" if on else "off"),
                                         "id": BRIEFING_TASK_ID, "was": was,
                                         "closed": bool(closed), "at": round(float(now), 3)},
                  writer=WRITER)
    return {"ok": True, "on": bool(on), "was": was, "closed": bool(closed),
            "said": BRIEFING_SAID["on" if on else "off"]}


def briefing_setting_view(store: StoreLike, *, now: float) -> dict[str, Any]:
    """BRIEF 678b (5): the setting, shown beside the console's task list. PURE read."""
    state = load(store)
    setting = briefing_setting(state)
    row = briefing_row(state)
    due = briefing_due(state, now=now)
    return {"on": setting["on"], "at": setting.get("at"), "said": setting.get("said"),
            "task": BRIEFING_TASK_ID if row else None, "due_today": due["due"]}


#: **BRIEF 770 (2): TODAY'S BRIEFING TAKES A TIME.** Ryan: "it should be able
#: to" move the briefing ("I did give the robot my word, but I think it should
#: be free to move it"). `change` naming the briefing with a `time` holds
#: TODAY's occurrence (`HELD_FIELD`) not due before that local time today:
#: made already, its due is lifted and its agenda item leaves; not made yet,
#: the job makes it held (`make_briefing_task`). `refresh_tasks` makes it due
#: at the time, since then. The standing setting and tomorrow's are untouched.
HELD_FIELD = "held"


@row_writer
def _hold_briefing(store: StoreLike, at: float, *, now: float,
                   tz: str) -> tuple[dict[str, Any] | None, str | None]:
    state = load(store)
    row = briefing_row(state)
    day = robot_day(now, tz).isoformat()
    if not briefing_setting(state)["on"]:
        return None, "the morning briefing is stopped: put it back (`schedule`) first"
    if row is not None and str(row.get("made_day") or "") == day \
            and not isinstance(row.get(DUE_FIELD), Mapping) \
            and not isinstance(row.get(HELD_FIELD), Mapping):
        return None, "today's briefing is already done: there is nothing to move"
    if row is None:
        row = _briefing_new(now=now, tz=tz)
        row["status"] = "open"
        state["intentions"] = cap([*(state.get("intentions") or ()), row])
    due = row.get(DUE_FIELD)
    if isinstance(due, Mapping) and str(due.get("day")) == day:
        row.pop(DUE_FIELD)
        row.pop("eased", None)
    row[HELD_FIELD] = {"day": day, "at": round(float(at), 3)}
    save(store, state)
    return row, None


def briefing_at(store: StoreLike, when: Any, *, now: float,
                tz: str = DEFAULT_TZ) -> tuple[dict[str, Any] | None, str, str | None]:
    """BRIEF 770 (2): today's briefing not due before `when` (his words for a
    local time) today. `(row, said, None)` or `(None, "", why)`."""
    try:
        hhmm, _note = parse_time(when)
    except ValueError as exc:
        return None, "", str(exc)
    today = robot_day(now, tz)
    at = occurrence_on({"repeat": "daily", "time": hhmm, "tz": tz}, today)
    if at is None or at <= float(now):
        return None, "", (f"{clock_words(hhmm)} has already passed today: today's briefing "
                          "stays as it is")
    row, why = _hold_briefing(store, at, now=now, tz=tz)
    if row is None:
        return None, "", why
    _drop_agenda(store, BRIEFING_TASK_ID, now=now)
    _task_row(store, "change", row, now=now, changed=["time today"], until=round(at, 3))
    return row, BRIEFING_SAID["at"].format(at=clock_words(hhmm)), None


#: **BRIEF 770 (3): A REFUSAL IS NOT RETRIED.** A task call 677's rule refused
#: is written here (`refused`, its action and target), so the same call again
#: within `REFUSED_WINDOW_S` of the session is answered with when it was
#: refused and to ask him. Words only: no counter, no block.
REFUSED_EVENT = "refused"
REFUSED_WINDOW_S = 600.0
REFUSED_SCAN = 50


#: BRIEF 770 (5): the refusal is readable afterwards -- its text's first
#: `REFUSED_TEXT_CHARS` and the call's argument values (decision 107).
REFUSED_TEXT_CHARS = 200


def note_refused(store: StoreLike, *, session_id: str, action: str, target: str,
                 now: float, error: str = "",
                 arguments: Mapping[str, Any] | None = None) -> None:
    append_ledger(store, LEDGER_SOURCE,
                  {"event": REFUSED_EVENT, "id": target, "action": action,
                   "session_id": session_id, "at": round(float(now), 3),
                   "error": str(error or "")[:REFUSED_TEXT_CHARS],
                   "arguments": dict(arguments or {})}, writer=WRITER)


def refused_before(store: StoreLike, *, session_id: str, action: str, target: str,
                   now: float) -> float | None:
    """When the same call (action, target) was refused in this session in the
    last `REFUSED_WINDOW_S`, the latest such instant; else None."""
    try:
        rows = store.query("ledger", where={"source": LEDGER_SOURCE}, order="id desc",
                           limit=REFUSED_SCAN)
    except Exception:  # noqa: BLE001 - unread is not refused
        return None
    for entry in rows:
        payload = entry.get("json")
        if isinstance(payload, str):
            try:
                payload = _json.loads(payload)
            except ValueError:
                continue
        if not isinstance(payload, Mapping) or payload.get("event") != REFUSED_EVENT:
            continue
        at = as_float(payload.get("at"))
        if float(now) - at > REFUSED_WINDOW_S or at > float(now):
            continue
        if (payload.get("session_id"), payload.get("action"), payload.get("id")) \
                == (session_id, action, target):
            return at
    return None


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
             #: BRIEF 613: "You keep at most one" read as a standing limit, and
             #: a minted reminder lives MINT_EXPIRES_DAYS while one may be
             #: minted a day; the one-a-call is the reply's own shape.
             "You keep someone else's stated plans in mind only as a"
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
        wait_held=True,  # BRIEF 562: a hold is waited out, never a deferral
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


def _durable_entries(state: Mapping[str, Any]) -> list[dict[str, Any]]:
    """`durable_rows`' entries, from a payload already read. Pure; mutates
    nothing it was handed except to give each entry its id and status."""
    rows = [r for r in (state.get(DURABLE_MEMBER) or ()) if isinstance(r, dict)]
    for index, entry in enumerate(rows):
        entry.setdefault("id", f"{slug(entry.get('intent') or entry.get('text'))[:ID_CHARS]}"
                               or f"durable-{index}")
        entry.setdefault("status", "open")
    return rows


def _expire_durable(rows: Sequence[dict[str, Any]], *, day: str, now: float) -> list[str]:
    """s4.5: open items older than 14 days are `expired`. Mutates `rows`."""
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
    return expired


def _reconcile_onto(store: StoreLike, *, day: str, now: float, done: Sequence[str],
                    due: Sequence[str]) -> dict[str, Any] | None:
    """BRIEF 552: the reconcile as one op on the durable row as it is now:
    expire, mark the answer's done and due, keep the last 10 history and
    every open row (BRIEF 590: no count cuts an open one). A pure function
    of the row and the answer, so it is applied again to a row that moved,
    and the model is never asked twice."""
    def op(state: dict[str, Any]) -> None:
        rows = _durable_entries(state)
        _expire_durable(rows, day=day, now=now)
        for row in rows:
            if row.get("status") != "open":
                continue
            ident = str(row.get("id"))
            if ident in done:
                row["status"] = "resolved"
                row["resolved_on"] = day
            elif ident in due:
                row["due"] = True
        history = [r for r in rows if r.get("status") != "open"][-DURABLE_HISTORY_KEEP:]
        still_open = [r for r in rows if r.get("status") == "open"]
        state[DURABLE_MEMBER] = history + still_open

    return cas_update(store, DURABLE_STATE, [op], writer=WRITER)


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
    _state, rows = durable_rows(store)
    expired = _expire_durable(rows, day=day, now=now)

    open_rows = [r for r in rows if r.get("status") == "open"]
    done: list[str] = []
    due: list[str] = []
    if not open_rows:
        #: BRIEF 552: the brain's extraction appends to this row between
        #: spins; the trim is put on the row as it is now, never over it.
        _reconcile_onto(store, day=day, now=now, done=(), due=())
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
        wait_held=True,  # BRIEF 562: a hold is waited out, not a gap
    )
    if payload is None:
        record_gap(store, "intents", why)
    else:
        done = [str(i) for i in (payload.get("done") or ())]
        due = [str(i) for i in (payload.get("due") or ())]

    #: BRIEF 552: THE MODEL'S ANSWER IS NEVER RE-ASKED. The row was read
    #: before the call and the brain's extraction may have appended to it
    #: since, so the reconcile (expiry, the answer's done and due, the trim)
    #: is put on the row as it is now (`common.cas_update`).
    written = _reconcile_onto(store, day=day, now=now, done=done, due=due)
    still_open = [r for r in _durable_entries(written) if r.get("status") == "open"] \
        if written is not None else [r for r in rows if r.get("status") == "open"]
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
    "unfired",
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
