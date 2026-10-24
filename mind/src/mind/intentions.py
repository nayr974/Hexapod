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
  becoming's integrator for it, and it writes nothing under this module's own
  source, because the row it touches is the route's.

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
                   "do": row.get("do")}, writer=WRITER)
    return row


def cap(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """s8: every open row, plus the most recent non-open up to 48 in total."""
    open_rows = [dict(r) for r in rows if r.get("status") == "open"]
    other = [dict(r) for r in rows if r.get("status") != "open"]
    other.sort(key=lambda r: as_float(r.get("created_ts")))
    budget = max(0, KEEP_NON_OPEN - len(open_rows))
    return open_rows + other[-budget:] if budget else open_rows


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
        return {"ok": True, "date": day, "expired": expired, "done": [], "due": [],
                "open": 0, "why": "nothing open"}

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
    stamp_integrated(store, "intents", now)
    outcome = {"ok": True, "date": day, "expired": expired, "done": done, "due": due,
               "open": len(still_open)}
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
    "durable_rows",
    "empty_state",
    "fired",
    "intention_id",
    "load",
    "lived_plans",
    "mint_messages",
    "new_intention",
    "nightly_mint",
    "reconcile_durable",
    "register_faculties",
    "save",
    "speaker_is_ryan",
    "sweep",
]
