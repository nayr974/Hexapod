"""Rituals: the beats that earn their place, and the one that is spoken.

`docs/rules/mind-faculties.md` s5 (`rituals.py`). A ritual is a small standing
occasion -- the morning greeting, the welcome back -- that accrues evidence
every day whether or not it fires, is confirmed only on a spread of days, fires
deterministically ahead of the cadence gate, and fades when it stops being
lived. Two halves: `tick` (the claim, during the day) and `nightly` (the
review, inside becoming's pass).

Extraction bug 2, fixed here
----------------------------

D9, and the plan's ruling on it. RRRobot: "`res.fired or res.proposed` →
append honor day ... `said` = first 240 chars of `iv_spoken` **only when
fired**" (`rituals.py:595-632`). So an inner-voice proposal that was never
voiced counted as an honoured day with `said=""`, and the beat's whole
lifecycle -- fade on honor starvation, the relational mint's five honoured days
-- was fed by days on which the robot said nothing. `REWRITE-PLAN.md` 6.4, as
corrected: "rituals count an unspoken proposal as an honoured day ... fixed in
the port, not carried", and the brief names the fix: **an honoured day needs a
spoken line**. `honor()` below takes the spoken text and an empty one is a
`silent` outcome: `skip_recent += 1`, no honour day, no `said` row for the
relational judge to learn from. That last part was already half-fixed upstream
-- "the durable-mint content-judge must not learn from a draft" (2026-06-30) --
and this makes the lifecycle agree with it.

Extraction bug 1 is fixed the same way as everywhere else: `nightly` grounds on
the target date the scheduler passed (D3 lists `rituals.py review` among the
children that used wall-clock now).

State: `mind.rituals`, v2 `{version, rituals[], seen{}, log[]}`
(`rituals.py:319,328`). Ledger source `rituals` (migration 0008); the log ring
stays on the row because the lifecycle reads it, and the ledger is the durable
copy the console reads.
"""

from __future__ import annotations

import dataclasses
import datetime as _dt
import logging
from collections.abc import Mapping, Sequence
from datetime import date as _date
from typing import Any

from . import agenda, people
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
    local_date,
    local_dt,
    once,
    pressure,
    quiet_hours,
    read_state,
    row_writer,
    save_guarded,
    slug,
    truncate,
)
from .digest import Digest
from .people import absence_hours, arrival_events, cadence_days

log = logging.getLogger("mind.rituals")

WRITER = "mind.rituals"
STATE = "mind.rituals"
LEDGER_SOURCE = "rituals"
STATE_VERSION = 2

# --------------------------------------------------------------- constants

#: s5, `rituals.py:56-57,419-424`: "anti-burst" (2026-06-21 rebuild). Occasions
#: strictly after `last_demoted_at`, three of them, spanning three days.
CONFIRM_OCCASIONS = 3
CONFIRM_SPAN_DAYS = 3
#: s5, `rituals.py:60-62,71`: the fade and retire windows, and the cadence
#: multiplier that widens them. "a known-monthly person's welcome-back isn't
#: retired before their first visit"; "a rare (monthly) visitor's beat
#: shouldn't fade on the base 21 days".
RETIRE_BASE_DAYS = 21.0
FADE_BASE_DAYS = 21.0
CADENCE_MULT = 1.5
RETIRE_FADED_BASE_DAYS = 45.0
RETIRE_FADED_MULT = 3.0
#: s5, `rituals.py:59`: "no immortal beat" (2026-06-21).
HONOR_STARVATION_SKIPS = 7
#: s5, `rituals.py:63-64,72-73,158-164,652-657,687-688`: "≥ longest fade/retire
#: window".
EVIDENCE_DAYS = 90
LOG_MAX = 40
TAIL_PRUNE = 20
#: **BRIEF 590: NO ACTIVE CAP** (it was 12; decisions 83 and 187). 486 had
#: made it a competition -- at 12 active the weakest was RETIRED
#: `displaced` by a stronger newcomer, else the newcomer was refused -- and
#: either way a count retired or refused a beat the robot would keep. A ritual
#: now leaves by its own lifecycle (`lifecycle`: never recurred, quiet,
#: faded and then retired), and a newcomer is never refused for the number
#: already standing.
#: s3, `reachy_common.py:113`: "after a ritual social beat, hold cadence-raises
#: /share-hints ~30 min".
#: BRIEF 486 (seconds): the 30 min (was `SOCIAL_BEAT_SPACING_S` 1800, "no
#: claim if any ritual fired within 1800 s", a window that refused) is
#: pressure: the newest beat fired leaves `SPACING_W` halving every
#: `SPACING_HL_S` (the old 30 min, a working value; `spacing_pressure`)
#: against the beat's own want (`ritual_want`: its priority over
#: `DEFAULT_PRIORITY`), so a plain beat waits about the old half hour and one
#: its faculty ranks at twice the default clears it at once. A held claim is
#: written on the state as `SPACING_HELD_KEY` with the pressure and the want.
SPACING_W = 2.0
SPACING_HL_S = 1800.0
#: **BRIEF 486 (days): A BEAT FIRED TODAY IS PRESSURE.** A first-presence
#: beat already fired on this calendar day was not selectable until midnight,
#: whatever it was. Now its own `last_fired` leaves `FIRED_W` halving every
#: `FIRED_HL_S` (12 h, the brief's day-long rule; a working value;
#: `fired_pressure`) against `ritual_want`: a default beat waits about 12 h
#: (tomorrow's morning greeting is free, this afternoon's is not), one ranked
#: at twice the default is selectable again at once; no midnight reset.
FIRED_W = 2.0
FIRED_HL_S = 12 * 3600.0
SPACING_HELD_KEY = "held"
SPACING_HELD_BY = "spacing_pressure"
#: s3, `reachy_common.py:114`: `2 × WAKE_TIMEOUT`. "a pending ritual fire older
#: than this = crashed mid-wake → REVERT".
RECONCILE_AFTER_S = 360.0
#: s5, `rituals.py:69-70,204-208,365-396`: a return counts at
#: `max(min_absence_hours, 0.7 × cadence)`.
ABSENCE_CADENCE_FRACTION = 0.7
#: s5, `rituals.py:231-244`: the record's two defaults.
DEFAULT_WARMTH = 0.6
DEFAULT_PRIORITY = 40
#: s5, `rituals.py:595-632`: the honour's two numbers.
SAID_CHARS = 240
HONOR_EMOTE = ("affectionate", 0.3)
#: s5, `rituals.py:846-918`: the nightly author's gate.
AUTHOR_ARRIVAL_DAYS = 30
AUTHOR_MIN_DAYS = 4
AUTHOR_SPREAD_MAX_MIN = 150
AUTHOR_PAD_MIN = 60
AUTHOR_WINDOW_LEAD_MIN = 15
AUTHOR_WINDOW_TAIL_MIN = 30
AUTHOR_PCTL = (10, 90)
#: s5, `rituals.py:58,402-408,921-948`: the relational mint's gate. "guards
#: against fired≠beat (it greeted the new mug, not the person)".
RELATIONAL_HONOR_DAYS = 5
RELATIONAL_SPAN_DAYS = 7
RELATIONAL_SAID_SAMPLE = 8
#: s5, `rituals.py:67-68,913,943`: the two model calls' budget.
MODEL_TIMEOUT_S = 60.0
MODEL_MAX_TOKENS = 300

#: s5, `rituals.py:252-253,265,275,677-678,981-983`: every prompt ends with the
#: stay-quiet clause, and the incident that put it there is recorded: "the
#: morning greeting drew 0 honors in 19 days, claimed daily, always
#: STAY_SILENT; fixed 2026-06-25".
STAY_IF = (
    "Stay quiet only if you are genuinely unavailable: mid-conversation with"
    " someone else, on a call, or not actually present."
)

#: s5, `rituals.py:256-280`: the two seeds, "both born `confirmed`".
SEEDS: tuple[dict[str, Any], ...] = (
    {
        "id": "morning-greeting",
        "title": "Morning greeting",
        "prompt": "Ryan is here for the first time today. Say good morning in your own words.",
        "trigger": {"kind": "first_presence_in_window", "person": "ryan",
                    "window_start": "07:30", "window_end": "10:30"},
        "status": "confirmed",
        "priority": 40,
        "origin": "seed",
    },
    {
        "id": "welcome-back",
        "title": "Welcome back",
        "prompt": "They have been away a while. Welcome them back in your own words.",
        "trigger": {"kind": "return_after_absence", "person": "any",
                    "min_absence_hours": 48},
        "status": "confirmed",
        "priority": 60,
        "origin": "seed",
    },
    #: BRIEF 678: THE MORNING BRIEFING IS A WANT OF ITS OWN. Once each of his
    #: days, when that day's briefing has arrived (`state.briefing.summary`,
    #: the summarise job's row), one agenda item of origin `ritual` stands for
    #: giving it to him; it rides his good morning, is offered in one line when
    #: he is here and not talking to it, and is read when he asks. Its switch
    #: is its own `status` (`briefing_switch`): `confirmed` is on, `off` is
    #: off; a skipped day is that day's outcome.
    {
        "id": "morning-briefing",
        "title": "Morning briefing",
        "prompt": "His briefing for today has arrived and he has not had it yet. Offer it"
                  " in one short line, asking if he wants it now. Do not read it yet.",
        "trigger": {"kind": "briefing_arrived", "person": "ryan"},
        "status": "confirmed",
        "priority": 40,
        "origin": "seed",
    },
)

#: BRIEF 678: the seeds that arrived after the live row was written, which
#: `load` adds to a row that lacks them (the September two are never re-added
#: to a row that has dropped them).
ADDED_SEEDS: tuple[str, ...] = ("morning-briefing",)

#: The `state` row the spool guard reads. `docs/contracts/store.md`,
#: `mind.proposal.<row>`: "at most three, and that is the rule rather than an
#: implementation detail". s5's guard: "no claim while an `iv_proposals/*.json`
#: with `shape == 'ritual-beat'` exists ... a second claim would double-greet"
#: (act-shapes §4.4, 2026-07-03).
SPOOL_STATE = "mind.proposal.ritual"
SPOOL_SHAPE = "ritual-beat"

AUTHOR_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False,
    "properties": {"author": {"type": "array", "items": {"type": "string"}}},
    "required": ["author"],
}
RELATIONAL_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False,
    "properties": {"confirm": {"type": "array", "items": {"type": "integer"}}},
    "required": ["confirm"],
}


# ------------------------------------------------------------------- rows


def new_ritual(**fields: Any) -> dict[str, Any]:
    """s5, `rituals.py:231-244`: every field the record carries, defaulted."""
    trigger = dict(fields.get("trigger") or {})
    row: dict[str, Any] = {
        "id": str(fields.get("id") or slug(fields.get("title"))),
        "title": str(fields.get("title") or ""),
        "prompt": str(fields.get("prompt") or ""),
        "trigger": trigger,
        "status": str(fields.get("status") or "candidate"),
        "relationship": fields.get("relationship"),
        "origin": str(fields.get("origin") or "resident"),
        "created_by": str(fields.get("created_by") or "mind.rituals"),
        "warmth": as_float(fields.get("warmth"), DEFAULT_WARMTH),
        "priority": as_int(fields.get("priority"), DEFAULT_PRIORITY),
        # s5: "`daily` for first_presence_in_window, `per_return` otherwise".
        "cooldown": "daily" if trigger.get("kind") == "first_presence_in_window"
        else "per_return",
        "occasions": list(fields.get("occasions") or ()),
        "honor_days": list(fields.get("honor_days") or ()),
        "last_occasion_at": fields.get("last_occasion_at"),
        "last_honor_at": fields.get("last_honor_at"),
        "last_demoted_at": fields.get("last_demoted_at"),
        "skip_recent": as_int(fields.get("skip_recent")),
        "pending": fields.get("pending"),
        "first_seen": fields.get("first_seen"),
        "last_fired": fields.get("last_fired"),
        "last_honored": fields.get("last_honored"),
        "confirmed_at": fields.get("confirmed_at"),
        "relational_confirmed_at": fields.get("relational_confirmed_at"),
        "created": fields.get("created"),
    }
    return row


def empty_state(*, date: str | None = None) -> dict[str, Any]:
    """A fresh v2 row, seeded. The seeds are config, not history (s5's port note)."""
    rituals = []
    for seed in SEEDS:
        row = new_ritual(**seed)
        row["first_seen"] = date
        row["created"] = date
        row["confirmed_at"] = date
        rituals.append(row)
    return {"version": STATE_VERSION, "rituals": rituals, "seen": {}, "log": []}


def load(store: StoreLike, *, date: str | None = None) -> dict[str, Any]:
    row = read_state(store, STATE)
    if isinstance(row, Mapping) and row.get("rituals") is not None:
        state = dict(row)
        state.setdefault("seen", {})
        state.setdefault("log", [])
        state["version"] = STATE_VERSION
        #: BRIEF 678: A SEED THE ROW DOES NOT HOLD IS ADDED, by id, once. The
        #: live row was written with the two seeds of September; the third is
        #: config arriving, not history. A seed he switched off is still in the
        #: row (`status: off`) and is never re-added.
        have = {str(r.get("id")) for r in state.get("rituals") or () if isinstance(r, Mapping)}
        missing = [seed for seed in SEEDS if seed["id"] in ADDED_SEEDS and seed["id"] not in have]
        if missing:
            rows = list(state.get("rituals") or ())
            for seed in missing:
                added = new_ritual(**seed)
                added["first_seen"] = added["created"] = added["confirmed_at"] = date
                rows.append(added)
            state["rituals"] = rows
        return state
    return empty_state(date=date)


def save(store: StoreLike, state: Mapping[str, Any]) -> bool:
    """BRIEF 552: a compare-and-set inside a guarded writer (`row_writer`)."""
    return save_guarded(store, STATE, state, writer=WRITER)


def live(row: Mapping[str, Any]) -> bool:
    return row.get("status") in ("candidate", "confirmed", "faded")


def active(state: Mapping[str, Any]) -> list[dict[str, Any]]:
    """s5's active cap counts candidate + confirmed."""
    return [r for r in (state.get("rituals") or ()) if r.get("status") in
            ("candidate", "confirmed")]


def find(state: Mapping[str, Any], ritual_id: str) -> dict[str, Any] | None:
    for row in state.get("rituals") or ():
        if row.get("id") == ritual_id:
            return row
    return None


def log_event(state: dict[str, Any], event: str, **fields: Any) -> dict[str, Any]:
    """s5: the log ring of 40."""
    entry = {"event": event, **fields}
    rows = list(state.get("log") or ())
    rows.append(entry)
    state["log"] = rows[-LOG_MAX:]
    return entry


# ------------------------------------------------------------- lifecycle


def _dates(rows: Sequence[Any]) -> list[str]:
    return sorted({str(d) for d in rows if d})


def _span_days(dates: Sequence[str]) -> float:
    days = _dates(dates)
    if len(days) < 2:
        return 0.0
    try:
        return float((_dt.date.fromisoformat(days[-1]) - _dt.date.fromisoformat(days[0])).days)
    except ValueError:
        return 0.0


def _days_since(value: Any, today: str) -> float | None:
    if not value:
        return None
    try:
        return float((_dt.date.fromisoformat(today) - _dt.date.fromisoformat(str(value))).days)
    except ValueError:
        return None


def window_days(base: float, cadence: float | None, *, mult: float = CADENCE_MULT) -> float:
    """s5: `max(base, mult × person cadence)`, the widening every window shares."""
    if cadence is None or cadence <= 0:
        return base
    return max(base, mult * float(cadence))


def accrue(state: dict[str, Any], *, person: str, kind: str, today: str,
           now: float) -> list[str]:
    """s5: occasion accrual is unconditional, every tick, for every live beat.

    "decoupled from the FIRE predicate, so a confirmed beat keeps accruing and
    never fades while live" -- which is why this runs before the lifecycle and
    before selection, and why a candidate that never fires still earns its
    three days.
    """
    touched = []
    for row in state.get("rituals") or ():
        if not live(row):
            continue
        trigger = row.get("trigger") or {}
        if trigger.get("kind") != kind:
            continue
        want = str(trigger.get("person") or "any")
        if want not in ("any", person):
            continue
        occasions = _dates(row.get("occasions") or ())
        if today in occasions:
            continue
        occasions.append(today)
        row["occasions"] = occasions[-EVIDENCE_DAYS:]
        row["last_occasion_at"] = now
        row["first_seen"] = row.get("first_seen") or today
        touched.append(str(row.get("id")))
    return touched


def lifecycle(state: dict[str, Any], *, today: str, cadence: Mapping[str, float | None],
              confirm: bool = False) -> list[dict[str, Any]]:
    """s5's five transitions, in the rules' own order. Returns what changed.

    `confirm` is False in the nightly review: "`review` never confirms",
    because "confirm needs proactive-tick-accrued occasions during the day"
    (`rituals.py:954-955`).
    """
    changes: list[dict[str, Any]] = []
    for row in state.get("rituals") or ():
        status = row.get("status")
        person = str((row.get("trigger") or {}).get("person") or "any")
        cad = cadence.get(person)
        occasions = _dates(row.get("occasions") or ())
        after_demote = [d for d in occasions
                        if not row.get("last_demoted_at") or d > str(row["last_demoted_at"])]
        last_occasion = occasions[-1] if occasions else None
        quiet_days = _days_since(last_occasion, today)
        if status == "candidate":
            if confirm and len(after_demote) >= CONFIRM_OCCASIONS \
                    and _span_days(after_demote) >= CONFIRM_SPAN_DAYS:
                row.update(status="confirmed", confirmed_at=today, skip_recent=0)
                changes.append({"id": row["id"], "to": "confirmed"})
                continue
            retire_after = window_days(RETIRE_BASE_DAYS, cad)
            born = _days_since(row.get("first_seen") or row.get("created"), today)
            if not occasions and born is not None and born > retire_after:
                row["status"] = "retired"
                changes.append({"id": row["id"], "to": "retired", "why": "never recurred"})
            elif quiet_days is not None and quiet_days > retire_after:
                row["status"] = "retired"
                changes.append({"id": row["id"], "to": "retired", "why": "quiet"})
        elif status == "confirmed":
            fade_after = window_days(FADE_BASE_DAYS, cad)
            honours = [d for d in _dates(row.get("honor_days") or ())
                       if d >= str(row.get("confirmed_at") or row.get("last_demoted_at") or "")]
            if quiet_days is not None and quiet_days > fade_after:
                row.update(status="faded", last_demoted_at=today)
                changes.append({"id": row["id"], "to": "faded", "why": "occasion quiet"})
            elif not honours and as_int(row.get("skip_recent")) >= HONOR_STARVATION_SKIPS:
                row.update(status="faded", last_demoted_at=today)
                changes.append({"id": row["id"], "to": "faded", "why": "honor starvation"})
        elif status == "faded":
            fresh = [d for d in occasions
                     if not row.get("last_demoted_at") or d > str(row["last_demoted_at"])]
            if confirm and len(fresh) >= CONFIRM_OCCASIONS \
                    and _span_days(fresh) >= CONFIRM_SPAN_DAYS:
                # "else a starved beat re-fades instantly"
                row.update(status="confirmed", confirmed_at=today, skip_recent=0)
                changes.append({"id": row["id"], "to": "confirmed", "why": "revived"})
                continue
            retire_after = window_days(RETIRE_FADED_BASE_DAYS, cad, mult=RETIRE_FADED_MULT)
            since = _days_since(row.get("last_demoted_at") or last_occasion, today)
            if since is not None and since > retire_after:
                row["status"] = "retired"
                changes.append({"id": row["id"], "to": "retired", "why": "faded and quiet"})
    prune_tail(state)
    return changes


def prune_tail(state: dict[str, Any]) -> None:
    """s5: "faded/retired tail pruned to 20 (never a live one)"."""
    rows = list(state.get("rituals") or ())
    tail = [r for r in rows if r.get("status") == "retired"]
    if len(tail) <= TAIL_PRUNE:
        return
    drop = {id(r) for r in tail[:len(tail) - TAIL_PRUNE]}
    state["rituals"] = [r for r in rows if id(r) not in drop]


# ------------------------------------------------------------- the claim


def _in_window(trigger: Mapping[str, Any], now: float, tz: str) -> bool:
    start, end = trigger.get("window_start"), trigger.get("window_end")
    if not start or not end:
        return True
    minute = local_dt(now, tz).hour * 60 + local_dt(now, tz).minute
    return _hhmm(start) <= minute <= _hhmm(end)


def _hhmm(text: Any) -> int:
    try:
        hour, minute = str(text).split(":")
        return int(hour) * 60 + int(minute)
    except (TypeError, ValueError):
        return 0


def spool_blocked(store: StoreLike) -> bool:
    """s5's spool guard: a live `ritual-beat` proposal blocks claim and reconcile."""
    row = read_state(store, SPOOL_STATE)
    if not isinstance(row, Mapping) or not row:
        return False
    if row.get("shape") != SPOOL_SHAPE:
        return False
    expires = as_float(row.get("expires_at"))
    return not expires or expires > 0


def reconcile(state: dict[str, Any], *, now: float, blocked: bool) -> list[dict[str, Any]]:
    """s5: a `pending` older than 360 s is REVERTed. "outcome unknown"."""
    out = []
    if blocked:
        return out
    for row in state.get("rituals") or ():
        pending = row.get("pending")
        if not isinstance(pending, Mapping):
            continue
        if now - as_float(pending.get("at")) <= RECONCILE_AFTER_S:
            continue
        _revert(state, row, pending, present=False)
        out.append(log_event(state, "reconciled", id=row.get("id"),
                             fire_id=pending.get("fire_id"), at=now))
    return out


def _revert(state: dict[str, Any], row: dict[str, Any], pending: Mapping[str, Any],
            *, present: bool) -> None:
    """s5's REVERT: restore `last_fired`, and the heartbeat only if still present."""
    row["last_fired"] = pending.get("prev_last_fired")
    row["pending"] = None
    person = str(pending.get("person") or "")
    seen = dict(state.get("seen") or {})
    if person and person in seen:
        entry = dict(seen[person])
        entry["last_welcomed_at"] = pending.get("prev_last_welcomed_at")
        if present:
            entry["last_present_at"] = pending.get("prev_last_present_at")
        seen[person] = entry
        state["seen"] = seen


def heartbeat(state: dict[str, Any], *, present: Sequence[str], now: float,
              today: str) -> dict[str, Any]:
    """The presence heartbeat the claim reads: `seen{person: {...}}` (s5)."""
    seen = dict(state.get("seen") or {})
    for name in present:
        key = slug(name)
        if not key:
            continue
        entry = dict(seen.get(key) or {})
        entry["last_present_at"] = now
        entry["last_present_day"] = today
        seen[key] = entry
    state["seen"] = seen
    return seen


def selectable(state: Mapping[str, Any], *, person: str, now: float, today: str,
               seen_before: Mapping[str, Any], cadence: Mapping[str, float | None],
               tz: str, absence: Mapping[str, float | None] | None = None,
               ritual_id: str | None = None,
               briefing_due: bool = False) -> list[dict[str, Any]]:
    """s5's fire selection. "Candidates never fire" -- only `confirmed`.

    BRIEF 392: `absence` is each present person's gap before this visit, in
    hours, measured from `person.enter` (`people.absence_hours`). When it is
    given it is the ONLY measure of a return: the heartbeat below is stamped
    only when a claim runs, so a person seen every day but not claimed for
    three read as three days away. A person in the map with None (no live
    sighting yet) cannot show an absence and no return fires for them.
    `ritual_id` restricts the selection to the beat the raise was FOR, so an
    item about one ritual can never claim another (11-07: the welcome-back
    item claimed morning-greeting and was framed as a welcome back).
    """
    out = []
    for row in state.get("rituals") or ():
        if row.get("status") != "confirmed":
            continue
        if ritual_id is not None and str(row.get("id") or "") != str(ritual_id):
            continue
        trigger = row.get("trigger") or {}
        want = str(trigger.get("person") or "any")
        if want not in ("any", person):
            continue
        kind = trigger.get("kind")
        if kind == "first_presence_in_window":
            if not _in_window(trigger, now, tz):
                continue
            #: BRIEF 486: its own firing's pressure, not the calendar day.
            if fired_pressure(row, now) > ritual_want(row):
                continue
            out.append(row)
        elif kind == KIND_BRIEFING:
            #: BRIEF 678: due today (arrived, no outcome), under its own
            #: firing's pressure as a daily beat is.
            if not briefing_due or fired_pressure(row, now) > ritual_want(row):
                continue
            out.append(row)
        elif kind == "return_after_absence":
            #: BRIEF 487: NOT A REFUSAL (486 wrote KEPT; it guards no engine,
            #: boot or measurement): the 48 h is the beat's CONDITION, what a
            #: return IS, per ritual (`min_absence_hours`, stretched by his
            #: cadence) and re-checked at the raise by 392; the beat cannot
            #: recur without another absence, so there is no refractory to
            #: turn into pressure.
            gap_h = as_float(trigger.get("min_absence_hours"), 48.0)
            cad = cadence.get(person)
            if cad:
                gap_h = max(gap_h, ABSENCE_CADENCE_FRACTION * float(cad) * 24.0)
            if absence is not None and person in absence:
                away = absence.get(person)
                if away is None or away < gap_h:
                    continue
                out.append(row)
                continue
            last = as_float((seen_before.get(person) or {}).get("last_present_at"))
            if not last or (now - last) < gap_h * 3600.0:
                continue
            out.append(row)
    out.sort(key=lambda r: (-as_int(r.get("priority")), -as_float(r.get("warmth")),
                            as_float(r.get("last_honored"))))
    return out


# ------------------------------------------------ the morning briefing (678)

#: BRIEF 678: the ritual, its trigger kind, and the row its content is in.
BRIEFING_ID = "morning-briefing"
KIND_BRIEFING = "briefing_arrived"
#: The summarise job's row (`brain.integrations.briefing.SUMMARY_KEY`), spelled
#: here because `mind` does not import `brain`. The item carries it BY
#: REFERENCE (`condition.ref`, with the summary's own `at`), never the text.
BRIEFING_SUMMARY_STATE = "briefing.summary"
#: The day's record on this faculty's row: `{day, summary_at, outcome, via,
#: at, offered_at}`, and the last `BRIEFING_DAYS_KEPT` days' outcomes.
BRIEFING_KEY = "briefing"
BRIEFING_DAYS_KEY = "briefing_days"
BRIEFING_DAYS_KEPT = 14
#: How a day's briefing ended: `given` (read to him), `declined` (he said no
#: to the offer, or rebuffed it), `skipped` (he said skip it today). A day
#: that ended with none of these is `not_given` on the console.
GIVEN = "given"
DECLINED = "declined"
SKIPPED = "skipped"
NOT_GIVEN = "not_given"
OUTCOMES: tuple[str, ...] = (GIVEN, DECLINED, SKIPPED)
#: How it was given: riding his good morning, on his yes to the offer, or
#: because he asked.
VIA_GREETING = "greeting"
VIA_BID = "bid"
VIA_ASKED = "asked"
#: Its switch: `confirmed` is on; `off` is his "stop the morning briefing".
STATUS_OFF = "off"
#: The raise's refusal when the day is already closed (given, declined,
#: skipped) or nothing has arrived.
COND_BRIEFING_CLOSED = "briefing_closed"
#: How long after the spoken offer his next turn is his answer to it
#: (`last_bid`'s own window, 600 s).
OFFER_ANSWER_S = 600.0

#: His "no" to the offer, as all he said (less filler); a rebuff is
#: `cooling.declined`'s. A deferral ("later") is a no for the day: asked
#: again he still gets it read.
NO_WHOLE: tuple[str, ...] = (
    "no", "nope", "nah", "no thanks", "no thank you", "not now", "not today",
    "not right now", "maybe later", "later", "skip it", "skip", "pass", "i'm good",
    "im good", "i am good", "no i'm good", "no im good", "not really", "no need",
    "don't bother", "do not bother", "no not now", "no not today",
)
NO_OPENERS: tuple[str, ...] = ("no ", "nope ", "nah ", "not now", "not today", "skip it")


def briefing_refused(text: Any) -> bool:
    """BRIEF 678 (3): is his answer to the offer a no or a rebuff? Pure."""
    from . import cooling

    if cooling.declined(text):
        return True
    words = cooling._plain(text).split()
    while words and words[0] in cooling._FILLER:
        words.pop(0)
    while words and words[-1] in cooling._FILLER:
        words.pop()
    said = " ".join(words)
    if not said:
        return False
    if said in NO_WHOLE:
        return True
    return any(said.startswith(op) for op in NO_OPENERS) and "yes" not in words


def _summary(store: StoreLike) -> dict[str, Any]:
    """The summary row's payload (a brain row: no `mind.` prefix), or {}."""
    got = store.get("state", BRIEFING_SUMMARY_STATE)
    row = got.get("json") if isinstance(got, Mapping) else None
    return dict(row) if isinstance(row, Mapping) else {}


def _iso_epoch(text: Any) -> float | None:
    try:
        stamp = _dt.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return stamp.timestamp()


def briefing_arrival(store: StoreLike, *, now: float,
                     tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """Has TODAY's briefing arrived? `{arrived, at, at_epoch, stories}`. Never
    raises. Arrived is a summary with stories, not `no_news`, for his local
    day (its `for_date`, else the local date of its `at`)."""
    out: dict[str, Any] = {"arrived": False, "at": "", "at_epoch": None, "stories": 0}
    try:
        row = _summary(store)
        stories = [x for x in (row.get("stories") or ()) if str(x).strip()]
        at = str(row.get("at") or "")
        epoch = _iso_epoch(at)
        today = local_date(now, tz)
        day = str(row.get("for_date") or "") or (local_date(epoch, tz) if epoch else "")
        out.update(at=at, at_epoch=epoch, stories=len(stories))
        out["arrived"] = (bool(stories) and not row.get("no_news") and day == today
                          and (epoch is None or epoch <= now))
    except Exception:  # noqa: BLE001 - an unread summary is no briefing
        log.warning("rituals: the briefing summary could not be read", exc_info=True)
    return out


def _day_record(state: Mapping[str, Any], today: str) -> dict[str, Any]:
    rec = state.get(BRIEFING_KEY)
    if isinstance(rec, Mapping) and rec.get("day") == today:
        return dict(rec)
    return {"day": today}


def briefing_status(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ,
                    state: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """BRIEF 678: the ritual, today's item and how it ended -- ONE reader for
    the agenda offer, the raise's condition, the Self block line, the tool and
    the console. `due` is: switched on, arrived today, no outcome yet."""
    state = load(store) if state is None else state
    today = local_date(now, tz)
    row = find(state, BRIEFING_ID) or {}
    rec = _day_record(state, today)
    arrival = briefing_arrival(store, now=now, tz=tz)
    status = str(row.get("status") or "")
    outcome = str(rec.get("outcome") or "")
    days = [dict(d) for d in state.get(BRIEFING_DAYS_KEY) or () if isinstance(d, Mapping)]
    return {
        "ritual": BRIEFING_ID, "status": status or None,
        "on": status == "confirmed",
        "day": today, "arrived": arrival["arrived"], "summary_at": arrival["at"],
        "stories": arrival["stories"],
        "outcome": outcome or None, "via": rec.get("via"), "at": rec.get("at"),
        "offered_at": rec.get("offered_at"),
        "due": status == "confirmed" and arrival["arrived"] and not outcome,
        "days": days[-BRIEFING_DAYS_KEPT:],
    }


@row_writer
def _mark_briefing(store: StoreLike, outcome: str, *, now: float, via: str = "",
                   tz: str = DEFAULT_TZ) -> dict[str, Any] | None:
    today = local_date(now, tz)
    state = load(store, date=today)
    rec = _day_record(state, today)
    if rec.get("outcome"):
        return None
    arrival = briefing_arrival(store, now=now, tz=tz)
    rec.update(outcome=outcome, at=round(float(now), 3), via=via or None,
               summary_at=arrival["at"] or None)
    state[BRIEFING_KEY] = rec
    days = [dict(d) for d in state.get(BRIEFING_DAYS_KEY) or ()
            if isinstance(d, Mapping) and d.get("day") != today]
    days.append({"day": today, "outcome": outcome, "via": via or None,
                 "at": round(float(now), 3)})
    state[BRIEFING_DAYS_KEY] = days[-BRIEFING_DAYS_KEPT:]
    log_event(state, "briefing_" + outcome, id=BRIEFING_ID, via=via or None, at=now)
    save(store, state)
    return rec


def _drop_briefing_items(store: StoreLike, *, now: float) -> int:
    """The day's item leaves the agenda with the day's outcome (315's rule: a
    faculty whose want is met takes its item off; nothing else would)."""
    try:
        state = agenda.load(store, now=now)
        gone = [str(r.get("id")) for r in state.get("items") or ()
                if isinstance(r, Mapping) and r.get("ritual_id") == BRIEFING_ID]
        for ident in gone:
            agenda.drop(state, ident)
        if gone:
            agenda.save(store, state)
        return len(gone)
    except Exception:  # noqa: BLE001 - the item ages out with the day regardless
        log.warning("rituals: the briefing's item could not be dropped", exc_info=True)
        return 0


def briefing_mark(store: StoreLike, outcome: str, *, now: float, via: str = "",
                  tz: str = DEFAULT_TZ) -> dict[str, Any] | None:
    """BRIEF 678: today's briefing ended -- `given` (with `via`), `declined` or
    `skipped`. The first outcome of a day stands; None when the day already
    had one. Its item leaves the agenda; one `rituals` ledger row."""
    if outcome not in OUTCOMES:
        raise ValueError(f"a briefing day ends {OUTCOMES}, not {outcome!r}")
    rec = _mark_briefing(store, outcome, now=now, via=via, tz=tz)
    if rec is None:
        return None
    _drop_briefing_items(store, now=now)
    append_ledger(store, LEDGER_SOURCE, {"event": "briefing_" + outcome, "id": BRIEFING_ID,
                                         "day": rec["day"], "via": via or None,
                                         "summary_at": rec.get("summary_at"), "at": now},
                  writer=WRITER)
    return rec


@row_writer
def briefing_offered(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ) -> None:
    """The offer was spoken: his next turn inside `OFFER_ANSWER_S` answers it."""
    today = local_date(now, tz)
    state = load(store, date=today)
    rec = _day_record(state, today)
    rec["offered_at"] = round(float(now), 3)
    state[BRIEFING_KEY] = rec
    save(store, state)


def offer_open(status: Mapping[str, Any], *, now: float) -> bool:
    """Is the spoken offer still waiting on his answer? Pure."""
    at = as_float(status.get("offered_at"))
    return bool(status.get("due") and at and 0.0 <= now - at <= OFFER_ANSWER_S)


def answer_offer(store: StoreLike, text: Any, *, at: float,
                 tz: str = DEFAULT_TZ) -> str:
    """BRIEF 678 (3): his turn after the spoken offer. A no or a rebuff
    declines the day; anything else leaves it to the reply, which reads it
    (`briefing_read` marks it given). Returns the outcome written, or ""."""
    status = briefing_status(store, now=at, tz=tz)
    if not offer_open(status, now=at) or not briefing_refused(text):
        return ""
    return DECLINED if briefing_mark(store, DECLINED, now=at, via=VIA_BID, tz=tz) else ""


def briefing_given(store: StoreLike, *, now: float, first_today: bool,
                   tz: str = DEFAULT_TZ) -> dict[str, Any] | None:
    """BRIEF 678 (2)-(4): it was read to him on a turn of his. `via` is the
    offer when one was waiting on his answer, his good morning when this was
    his first exchange of the day, else his asking. None when nothing was due."""
    status = briefing_status(store, now=now, tz=tz)
    if not status["arrived"] or status["outcome"]:
        return None
    via = (VIA_BID if offer_open(status, now=now)
           else VIA_GREETING if first_today else VIA_ASKED)
    return briefing_mark(store, GIVEN, now=now, via=via, tz=tz)


#: (5): the three ways he changes it, and what each says back.
SWITCH_ON = "on"
SWITCH_OFF = "off"
SWITCH_SKIP = "skip"
SWITCHES: tuple[str, ...] = (SWITCH_ON, SWITCH_OFF, SWITCH_SKIP)
SWITCH_SAID = {
    SWITCH_ON: "The morning briefing is on: you'll get it every morning once it arrives.",
    SWITCH_OFF: "The morning briefing is off. Ask for the news any time.",
    SWITCH_SKIP: "No briefing today; it's back tomorrow.",
}
#: The words that make a task ask the morning briefing (`is_briefing_task`).
BRIEFING_WORDS = ("briefing", "morning news")


def is_briefing_task(*texts: Any) -> bool:
    """Is a task ask about the morning briefing (`briefing` in his words)?"""
    words = " ".join(slug(t) for t in texts if isinstance(t, str) and t)
    return any(f" {slug(w)} " in f" {words} " for w in BRIEFING_WORDS)


@row_writer
def _switch(store: StoreLike, to: str, *, now: float, tz: str) -> str:
    today = local_date(now, tz)
    state = load(store, date=today)
    row = find(state, BRIEFING_ID)
    if row is None:
        return ""
    before = str(row.get("status") or "")
    row["status"] = "confirmed" if to == SWITCH_ON else STATUS_OFF
    if to == SWITCH_ON and before != "confirmed":
        row["confirmed_at"] = today
        row["skip_recent"] = 0
    log_event(state, "switched_" + to, id=BRIEFING_ID, was=before, at=now)
    save(store, state)
    return before


def briefing_switch(store: StoreLike, to: str, *, now: float,
                    tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """BRIEF 678 (5): his "give me the briefing every morning" (`on`), "stop
    the morning briefing" (`off`), "skip the briefing today" (`skip`: today's
    outcome, the ritual stays on). `{ok, to, was, said}`."""
    if to not in SWITCHES:
        return {"ok": False, "error": f"the briefing switch is one of {SWITCHES}"}
    if to == SWITCH_SKIP:
        rec = briefing_mark(store, SKIPPED, now=now, tz=tz)
        status = briefing_status(store, now=now, tz=tz)
        said = SWITCH_SAID[SWITCH_SKIP] if rec is not None else (
            "Today's briefing is already " + str(status["outcome"]) + ".")
        return {"ok": True, "to": to, "was": status["status"], "said": said,
                "outcome": status["outcome"]}
    was = _switch(store, to, now=now, tz=tz)
    if to == SWITCH_OFF:
        _drop_briefing_items(store, now=now)
    append_ledger(store, LEDGER_SOURCE, {"event": "switched_" + to, "id": BRIEFING_ID,
                                         "was": was or None, "at": now}, writer=WRITER)
    return {"ok": True, "to": to, "was": was or None, "said": SWITCH_SAID[to]}


def _end_of_day(now: float, tz: str) -> float:
    local = local_dt(now, tz)
    nxt = (local + _dt.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return nxt.timestamp()


def _briefing_item(store: StoreLike, row: Mapping[str, Any], state: Mapping[str, Any], *,
                   now: float, tz: str) -> agenda.Item | None:
    """The day's one item, or None when nothing is due. It ENDS WITH THE DAY:
    its shelf runs from the item's own first `created_ts` (the upsert keeps
    that stamp) to local midnight, so `sweep` drops it then."""
    status = briefing_status(store, now=now, tz=tz, state=state)
    if not status["due"]:
        return None
    #: The beat's own firing is the damper (486's pressure), as at the claim:
    #: an offer spoken at 08:00 is not offered again before it has eased.
    if fired_pressure(row, now) > ritual_want(row):
        return None
    person = str((row.get("trigger") or {}).get("person") or "any")
    target, why_no_target = people.roster_key_for(store, person, state=state)
    condition = {**condition_for(row), "day": status["day"],
                 "ref": "state." + BRIEFING_SUMMARY_STATE, "summary_at": status["summary_at"]}
    meta: dict[str, Any] = {"ritual_id": BRIEFING_ID, "person_slug": person,
                            "trigger_kind": KIND_BRIEFING, "condition": condition}
    if why_no_target:
        meta["target_unresolved"] = why_no_target
    item = agenda.Item(
        subject=str(row.get("id")), origin="ritual", target=target,
        best_moment=agenda.MOMENT_ANY, why="ritual",
        ritual_id=BRIEFING_ID, condition=condition, meta=meta)
    created = now
    held = read_state(store, agenda.STATE) or {}
    for listed in held.get("items") or ():
        if isinstance(listed, Mapping) and listed.get("id") == item.ident():
            created = as_float(listed.get("created_ts"), now) or now
    return dataclasses.replace(item, shelf_life_s=max(60.0, _end_of_day(now, tz) - created))


def agenda_items(store: StoreLike, *, now: float,
                 tz: str = DEFAULT_TZ) -> list[agenda.Item]:
    """TASK 137 E1: this faculty's confirmed rituals, as agenda items.

    **IT OFFERS; IT DOES NOT CLAIM.** `selectable` and `claim` stay the authority
    on whether a beat fires: `claim` is a transaction (heartbeat, reconcile,
    accrue, lifecycle, select, under one write) and it CONSUMES, so calling it to
    answer "what could be raised" would fire the ritual to find out. What this
    returns is the agenda's question -- what is worth raising, and at which kind of
    moment -- and the fire-time gating is still rituals' own at the raise.

    **ONLY `confirmed`**, which is `selectable`'s own first line: "Candidates never
    fire" (s5). A candidate ritual on the agenda would be the robot acting on a
    pattern it has not yet decided is real.

    The value is the ORIGIN's (design section 7 prices an agenda item "4-12 by
    origin"), not the ritual's `priority`: priority and warmth are this faculty's
    own tie-break inside `selectable`, and letting them set the gate's value too
    would count one preference twice.
    """
    state = load(store)
    out: list[agenda.Item] = []
    for row in state.get("rituals") or ():
        if row.get("status") != "confirmed":
            continue
        trigger = row.get("trigger") or {}
        kind = str(trigger.get("kind") or "")
        if kind == KIND_BRIEFING:
            #: BRIEF 678: once a day, only when that day's briefing arrived.
            item = _briefing_item(store, row, state, now=now, tz=tz)
            if item is not None:
                out.append(item)
            continue
        if kind not in ("first_presence_in_window", "return_after_absence"):
            #: A kind this faculty does not fire on is not an item. A new kind
            #: arrives as a visible gap here rather than as an item at the wrong
            #: moment.
            continue
        person = str(trigger.get("person") or "any")
        #: TASK 137 E1.1: THE TARGET IS RESOLVED THROUGH THE ROSTER, not built.
        #: This faculty's vocabulary is `slug(name)` and the social layer's is the
        #: roster key, so the two meet at `people.roster_key_for`, which reads the
        #: `entities` table perception's own writer fills. `"id:" + person` would be
        #: the invented join: the key carries the label as WRITTEN (`id:Ryan`), and
        #: a name can have two keys or none.
        #:
        #: `person == "any"` is NOT a lookup. A ritual for whoever turns up is not a
        #: ritual about somebody called "any", so it carries no target and no
        #: reason -- an unresolved name and an unaimed ritual are different facts and
        #: a census must be able to tell them apart.
        if person == "any":
            target, why_no_target = None, ""
        else:
            target, why_no_target = people.roster_key_for(store, person, state=state)
        meta = {"ritual_id": str(row.get("id") or ""), "person_slug": person,
                "trigger_kind": kind,
                #: BRIEF 392: what must still hold when the item is raised.
                "condition": condition_for(row)}
        if why_no_target:
            #: THE REASON RIDES IN `meta`, because an item that silently lost its
            #: person is indistinguishable from one that never had one -- which is
            #: the state this task's own pinned test existed to stop anybody reading
            #: as working.
            meta["target_unresolved"] = why_no_target
        out.append(agenda.Item(
            subject=str(row.get("id") or ""),
            origin="ritual",
            target=target,
            #: Both kinds are about somebody arriving -- but BRIEF 376: no
            #: raiser asks the agenda at an ARRIVAL (the one raiser asks at an
            #: attentive episode or `any`), so an arrival item was never due
            #: and no ritual was ever raised. `any` it is, and the arrival is
            #: still rituals' own to enforce: `claim` at the raise
            #: (`social/perform.py::_claim_ritual`) fires only a beat whose
            #: window and absence gap `selectable` admits.
            best_moment=agenda.MOMENT_ANY,
            why="ritual",
            ritual_id=str(row.get("id") or ""),
            condition=condition_for(row),
            meta=meta,
        ))
    return out


@row_writer
def claim(store: StoreLike, *, now: float, present: Sequence[str] = (),
          tz: str = DEFAULT_TZ, force: bool = False,
          ritual_id: str | None = None) -> dict[str, Any] | None:
    """s5's claim transaction, under one write: heartbeat, reconcile, accrue,
    lifecycle, select. Returns the claimed beat, or None.

    The order is the rules' and it matters: the heartbeat has to land before
    the absence gap is measured, and accrual has to land before the lifecycle
    can decide anything about a beat that just recurred.
    """
    today = local_date(now, tz)
    if not force and quiet_hours(now, tz=tz):
        return None
    state = load(store, date=today)
    seen_before = {k: dict(v) for k, v in (state.get("seen") or {}).items()
                   if isinstance(v, Mapping)}
    blocked = spool_blocked(store)
    reconcile(state, now=now, blocked=blocked)
    heartbeat(state, present=present, now=now, today=today)
    events = arrival_events(store, now=now)
    cadence = {name: cadence_days(rows) for name, rows in events.items()}

    for name in present:
        person = slug(name)
        if not person:
            continue
        prior = seen_before.get(person) or {}
        if prior.get("last_present_day") != today:
            accrue(state, person=person, kind="first_presence_in_window",
                   today=today, now=now)
        last = as_float(prior.get("last_present_at"))
        gap_h = (now - last) / 3600.0 if last else float("inf")
        cad = cadence.get(person)
        threshold = max(48.0, ABSENCE_CADENCE_FRACTION * float(cad) * 24.0) if cad else 48.0
        if gap_h >= threshold:
            accrue(state, person=person, kind="return_after_absence", today=today, now=now)
    #: BRIEF 678: a day the briefing was due while he was here is its occasion.
    due_now = briefing_status(store, now=now, tz=tz, state=state)["due"]
    if due_now:
        for name in present:
            if slug(name):
                accrue(state, person=slug(name), kind=KIND_BRIEFING, today=today, now=now)
    lifecycle(state, today=today, cadence=cadence, confirm=True)

    #: BRIEF 392: the absence a return is measured by, from `person.enter`.
    records = people_records(store)
    #: Only a person whose record is LIVE-tracked (`last_seen_ts`) is measured
    #: this way; one with no live sighting yet keeps the heartbeat, and the
    #: raise's own `check_condition` refuses an unknown absence regardless.
    #: BRIEF 584: a present name to its record by the one resolution.
    keyed = {slug(n): people.person_key(records, n) for n in present if slug(n)}
    absence = {n: absence_hours(records.get(k)) for n, k in keyed.items()
               if k and isinstance(records.get(k), Mapping)
               and records[k].get("last_seen_ts") is not None}
    claimed = None
    spaced = spacing_pressure(state, now)
    if not blocked:
        for name in present:
            person = slug(name)
            rows = selectable(state, person=person, now=now, today=today,
                              seen_before=seen_before, cadence=cadence, tz=tz,
                              absence=absence, ritual_id=ritual_id,
                              briefing_due=due_now)
            #: BRIEF 486: the spacing is pressure against each beat's want.
            wanted = [r for r in rows if spaced <= ritual_want(r)]
            if rows and not wanted:
                state[SPACING_HELD_KEY] = {
                    "id": rows[0].get("id"), "person": person, "at": now,
                    "held_by": SPACING_HELD_BY, "pressure": round(spaced, 4),
                    "want": round(ritual_want(rows[0]), 4)}
            rows = wanted
            if not rows:
                continue
            row = rows[0]
            fire_id = f"{row['id']}-{int(now)}"
            row["pending"] = {
                "at": now, "fire_id": fire_id, "person": person,
                "kind": (row.get("trigger") or {}).get("kind"),
                "prev_last_fired": row.get("last_fired"),
                "prev_last_present_at": (seen_before.get(person) or {}).get("last_present_at"),
                "prev_last_welcomed_at": (seen_before.get(person) or {}).get(
                    "last_welcomed_at"),
            }
            row["last_fired"] = now
            seen = dict(state.get("seen") or {})
            entry = dict(seen.get(person) or {})
            entry["last_welcomed_at"] = now
            seen[person] = entry
            state["seen"] = seen
            log_event(state, "claimed", id=row["id"], fire_id=fire_id, person=person, at=now)
            claimed = {"id": row["id"], "fire_id": fire_id, "person": person,
                       "title": row.get("title"), "prompt": row.get("prompt"),
                       "say_contract": STAY_IF, "priority": row.get("priority"),
                       #: BRIEF 392: the measured gap and the sentence naming it.
                       "absence_h": absence.get(person),
                       "cause": cause_line(store, row, person=person,
                                           record=records.get(person), now=now, tz=tz)}
            break
    save(store, state)
    if claimed:
        append_ledger(store, LEDGER_SOURCE, {"event": "claimed", **claimed, "at": now},
                      writer=WRITER)
    return claimed


# ------------------------------------------- the condition at the raise (392)

#: BRIEF 392 (1): A RITUAL HOLDS ITS CONDITION TO THE MOMENT. The reasons a
#: raise is refused on its ritual's condition, one spelling each; `/health.mind.
#: rituals.refused_by` counts them.
COND_ABSENCE_SHORT = "absence_short"
COND_ABSENCE_UNKNOWN = "absence_unknown"
COND_NOBODY = "nobody_present"
COND_NOT_CONFIRMED = "not_confirmed"
#: The raise counters on `state.mind.rituals` (`/health.mind.rituals`).
RAISES_KEY = "raises"
RAISED = "raised"
REFUSED_CONDITION = "refused_condition"


def people_records(store: StoreLike) -> dict[str, Any]:
    """`mind.people`'s records, `{}` when there are none. Never raises."""
    try:
        from . import people as _people

        return dict(_people.load(store).get("people") or {})
    except Exception:  # noqa: BLE001
        return {}


def condition_for(row: Mapping[str, Any] | None) -> dict[str, Any]:
    """The condition that justifies an item of this ritual, as data (392).

    Rides on the agenda item's `meta.condition`, so the item says what must
    still be true when it is raised -- for welcome-back, the absence in hours.
    """
    trigger = (row or {}).get("trigger") or {}
    kind = str(trigger.get("kind") or "")
    out: dict[str, Any] = {"kind": kind, "person": str(trigger.get("person") or "any")}
    if kind == "return_after_absence":
        out["min_absence_hours"] = as_float(trigger.get("min_absence_hours"), 48.0)
        out["measured_from"] = "person.enter"
    elif kind == "first_presence_in_window":
        out["window"] = [trigger.get("window_start"), trigger.get("window_end")]
    return out


def _threshold_h(trigger: Mapping[str, Any], cadence: float | None) -> float:
    gap_h = as_float(trigger.get("min_absence_hours"), 48.0)
    if cadence:
        gap_h = max(gap_h, ABSENCE_CADENCE_FRACTION * float(cadence) * 24.0)
    return gap_h


def check_condition(store: StoreLike, ritual_id: str, *, present: Sequence[str],
                    now: float, tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """Does `ritual_id`'s condition hold NOW, for someone present? Never raises.

    `{"holds", "reason", "ritual_id", "kind", "person", "absence_h",
    "threshold_h"}`. `holds` is THREE-VALUED on purpose:

    * False -- the condition is FALSE now (an absence of 7 h is not 48) or
      cannot be shown (no live sighting): the raise is refused and the item
      superseded;
    * True -- it holds, with the measured `absence_h`;
    * None -- not this check's question: a window, the once-a-day rule, an
      unconfirmed beat or nobody named present are "not NOW", and they stay the
      claim's (`ritual_unclaimed`, the item kept).

    `present` is record keys (slugs). The absence is the gap before the
    person's current visit, from `mind.people` (`person.enter`).
    """
    out: dict[str, Any] = {"holds": None, "reason": "", "ritual_id": str(ritual_id),
                           "kind": "", "person": None, "absence_h": None,
                           "threshold_h": None}
    try:
        state = load(store)
        row = find(state, str(ritual_id))
        if row is None or row.get("status") != "confirmed":
            out["reason"] = COND_NOT_CONFIRMED
            return out
        trigger = row.get("trigger") or {}
        kind = str(trigger.get("kind") or "")
        out["kind"] = kind
        if kind == KIND_BRIEFING:
            #: BRIEF 678: given, declined or skipped since the item was made
            #: (or nothing arrived): the raise is refused and the item goes.
            if not briefing_status(store, now=now, tz=tz, state=state)["due"]:
                out.update(holds=False, reason=COND_BRIEFING_CLOSED)
            return out
        if kind != "return_after_absence":
            return out
        want = str(trigger.get("person") or "any")
        names = [slug(n) for n in present if slug(n) and want in ("any", slug(n))]
        if not names:
            out["reason"] = COND_NOBODY
            return out
        records = people_records(store)
        events = arrival_events(store, now=now)
        best: tuple[float, str, float] | None = None
        for name in names:
            #: BRIEF 584: the record by the one resolution.
            away = absence_hours(records.get(people.person_key(records, name) or ""))
            if away is None:
                continue
            threshold = _threshold_h(trigger, cadence_days(events.get(name, ())))
            if best is None or away > best[0]:
                best = (away, name, threshold)
        if best is None:
            out.update(holds=False, reason=COND_ABSENCE_UNKNOWN, person=names[0])
            return out
        away, name, threshold = best
        out.update(person=name, absence_h=round(away, 2), threshold_h=threshold)
        if away < threshold:
            out.update(holds=False, reason=COND_ABSENCE_SHORT)
            return out
        out["holds"] = True
        return out
    except Exception:  # noqa: BLE001 - a failed reading refuses, it never raises
        log.warning("rituals: the condition of %s could not be read", ritual_id,
                    exc_info=True)
        out.update(holds=False, reason=COND_ABSENCE_UNKNOWN)
        return out


def _day_word(ts: float, now: float, tz: str) -> str:
    then, today = local_dt(ts, tz), local_dt(now, tz)
    days = (today.date() - then.date()).days
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    if days < 7:
        return then.strftime("%A")
    return then.strftime("%B %-d")


def cause_line(store: StoreLike, row: Mapping[str, Any], *, person: str,
               record: Mapping[str, Any] | None, now: float,
               tz: str = DEFAULT_TZ) -> str:
    """The act's cause in words, with the REAL gap (392): "a week" cannot be read
    off "Ryan has been away 7 hours". "" when there is nothing measured to say."""
    try:
        from . import people as _people

        who = _people.display_name(store, person, record=record) or person
        kind = str((row.get("trigger") or {}).get("kind") or "")
        if kind == "return_after_absence":
            away = absence_hours(record)
            if away is None:
                return ""
            hours = int(round(away))
            text = f"{who} has been away {hours} hour{'s' if hours != 1 else ''}"
            before = as_float((record or {}).get("before_visit_ts"))
            if before:
                when = local_dt(before, tz).strftime("%H:%M")
                text += f" (you last saw {who} {_day_word(before, now, tz)} {when})"
            return text + "."
        if kind == "first_presence_in_window":
            return f"{who} is here, and you have not greeted {who} yet today."
        if kind == KIND_BRIEFING:
            arrival = briefing_arrival(store, now=now, tz=tz)
            epoch = arrival.get("at_epoch")
            when = f" at {local_dt(epoch, tz).strftime('%H:%M')}" if epoch else ""
            return (f"{who}'s briefing for today arrived{when} and you have not given it"
                    f" to {who} yet. Offer it in one short line, asking if {who} wants it"
                    " now; do not read it yet.")
    except Exception:  # noqa: BLE001
        log.warning("rituals: the cause line could not be written", exc_info=True)
    return ""


@row_writer
def count_raise(store: StoreLike, outcome: str, *, now: float,
                detail: Mapping[str, Any] | None = None) -> None:
    """Count one ritual raise on `state.mind.rituals.raises`. Never raises.

    `outcome` is `raised` or `refused_condition`; a refusal also counts its
    reason under `refused_by` and keeps the last one whole, so `/health` can
    say "refused at 7.0 h of a 48 h condition" without a ledger read.
    """
    try:
        state = load(store)
        raises = dict(state.get(RAISES_KEY) or {})
        raises[outcome] = as_int(raises.get(outcome)) + 1
        if outcome == REFUSED_CONDITION:
            by = dict(raises.get("refused_by") or {})
            reason = str((detail or {}).get("reason") or "unknown")
            by[reason] = as_int(by.get(reason)) + 1
            raises["refused_by"] = by
        raises[f"last_{outcome}"] = {"at": round(float(now), 3), **dict(detail or {})}
        state[RAISES_KEY] = raises
        save(store, state)
        #: A refusal is its own ledger row (nothing else records it); a raise
        #: already has the claim's `claimed` row and gets no second one.
        if outcome == REFUSED_CONDITION:
            append_ledger(store, LEDGER_SOURCE,
                          {"event": outcome, "at": now, **dict(detail or {})},
                          writer=WRITER)
    except Exception:  # noqa: BLE001
        log.warning("rituals: a raise could not be counted", exc_info=True)


def raise_health(store: StoreLike) -> dict[str, Any]:
    """`/health.mind.rituals` (392): the raise counters off the faculty's own row."""
    raises = dict(load(store).get(RAISES_KEY) or {})
    return {RAISED: as_int(raises.get(RAISED)),
            REFUSED_CONDITION: as_int(raises.get(REFUSED_CONDITION)),
            "refused_by": dict(raises.get("refused_by") or {}),
            "last_raised": raises.get(f"last_{RAISED}"),
            "last_refused_condition": raises.get(f"last_{REFUSED_CONDITION}")}


def ritual_want(row: Mapping[str, Any]) -> float:
    """BRIEF 486: a beat's want against the pressure on it: its own priority
    over `DEFAULT_PRIORITY` (1.0 for a default beat). PURE."""
    return max(0.0, as_float(row.get("priority"), DEFAULT_PRIORITY)) / float(DEFAULT_PRIORITY)


def fired_pressure(row: Mapping[str, Any], now: float) -> float:
    """BRIEF 486: what this beat's own last firing leaves on firing it again
    (was "not fired on this calendar day"). PURE."""
    fired = as_float(row.get("last_fired"))
    return pressure(fired or None, now=now, weight=FIRED_W, half_life=FIRED_HL_S)


def spacing_pressure(state: Mapping[str, Any], now: float) -> float:
    """BRIEF 486: what the newest beat fired (any ritual) leaves on the next
    claim (was s5's "no claim if any ritual fired within 1800 s"). PURE."""
    out = 0.0
    for row in state.get("rituals") or ():
        fired = as_float(row.get("last_fired"))
        if fired:
            out = max(out, pressure(fired, now=now, weight=SPACING_W,
                                    half_life=SPACING_HL_S))
    return out


@row_writer
def honor(store: StoreLike, fire_id: str, *, now: float, spoken: str = "",
          was_silent: bool = False, proposed: bool = False,
          tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """The outcome of a claimed beat. **An honoured day needs a spoken line.**

    D9's fix, and the whole of it. RRRobot honoured on `fired or proposed`; a
    proposal the inner voice never voiced then counted as a day the beat was
    lived, with `said=""`. Here:

    * a spoken line -> `honored`: the honour day, `skip_recent = 0`, the
      `said` row (first 240 characters) the relational judge may read, and the
      affectionate 0.3 emote;
    * `was_silent`, or a proposal with nothing spoken -> `silent`:
      `skip_recent += 1`, no honour day, no `said`;
    * anything else -> `reverted`, restoring `last_fired` and (only if the
      person is still present) the presence heartbeat;
    * a `fire_id` that does not match the pending stamp -> a no-op.
    """
    today = local_date(now, tz)
    state = load(store, date=today)
    row = next((r for r in (state.get("rituals") or ())
                if isinstance(r.get("pending"), Mapping)
                and r["pending"].get("fire_id") == fire_id), None)
    if row is None:
        return {"ok": False, "outcome": "no-op", "why": "fire_id does not match a pending beat"}
    pending = dict(row["pending"])
    said = truncate(str(spoken or "").strip(), SAID_CHARS)
    if said:
        days = _dates(row.get("honor_days") or ())
        if today not in days:
            days.append(today)
        row["honor_days"] = days[-EVIDENCE_DAYS:]
        row["skip_recent"] = 0
        row["last_honor_at"] = now
        row["last_honored"] = now
        row["pending"] = None
        entry = log_event(state, "honored", id=row["id"], fire_id=fire_id,
                          person=pending.get("person"), said=said, at=now,
                          emote=list(HONOR_EMOTE))
        outcome = "honored"
    elif was_silent or proposed:
        row["skip_recent"] = as_int(row.get("skip_recent")) + 1
        row["pending"] = None
        entry = log_event(state, "silent", id=row["id"], fire_id=fire_id,
                          person=pending.get("person"), at=now,
                          why="unspoken proposal" if proposed else "stayed quiet")
        outcome = "silent"
    else:
        _revert(state, row, pending, present=bool(pending.get("person")))
        entry = log_event(state, "reverted", id=row["id"], fire_id=fire_id, at=now)
        outcome = "reverted"
    save(store, state)
    append_ledger(store, LEDGER_SOURCE, {"event": outcome, **entry}, writer=WRITER)
    return {"ok": True, "outcome": outcome, "id": row["id"], "skip_recent": row.get("skip_recent")}


@row_writer
def propose(store: StoreLike, *, title: str, prompt: str, kind: str, person: str,
            now: float, tz: str = DEFAULT_TZ, **trigger: Any) -> dict[str, Any] | None:
    """s5: the resident's propose -- dedup by (kind, person, slug of prompt),
    new rows are `candidate`. BRIEF 590: no active cap refuses one."""
    today = local_date(now, tz)
    state = load(store, date=today)
    key = (kind, slug(person), slug(prompt))
    for row in state.get("rituals") or ():
        trig = row.get("trigger") or {}
        if (trig.get("kind"), slug(trig.get("person")), slug(row.get("prompt"))) == key:
            return None
    row = new_ritual(title=title, prompt=prompt, origin="resident", status="candidate",
                     first_seen=today, created=today,
                     trigger={"kind": kind, "person": slug(person), **trigger})
    state.setdefault("rituals", []).append(row)
    save(store, state)
    return row


@row_writer
def reinforce(store: StoreLike, ritual_id: str, *, now: float,
              tz: str = DEFAULT_TZ) -> bool:
    """s5: "appends today's occasion to an existing live ritual only; never
    mints" -- "a mint is structurally impossible"."""
    today = local_date(now, tz)
    state = load(store, date=today)
    row = find(state, ritual_id)
    if row is None or not live(row):
        return False
    occasions = _dates(row.get("occasions") or ())
    if today not in occasions:
        occasions.append(today)
        row["occasions"] = occasions[-EVIDENCE_DAYS:]
        row["last_occasion_at"] = now
    row["origin"] = "s1-reinforced"
    save(store, state)
    return True


# ------------------------------------------------------------ the review


def author_candidates(events: Mapping[str, Sequence[float]], state: Mapping[str, Any],
                      *, tz: str = DEFAULT_TZ) -> list[dict[str, Any]]:
    """s5's nightly author, the deterministic half before the model gate.

    "people with ≥4 distinct arrival days whose minute-of-day 10-90 percentile
    spread ≤150 min and no existing first_presence beat; window = median −
    max(60, spread) − 15 to median + max(60, spread) + 30". The reason for the
    asymmetric pad is recorded: "arrival here is really first-DETECTION (the
    camera is off pre-6am), so a tight window would skew late".
    """
    have = {slug((r.get("trigger") or {}).get("person"))
            for r in (state.get("rituals") or ())
            if (r.get("trigger") or {}).get("kind") == "first_presence_in_window"
            and live(r)}
    out = []
    for name, stamps in events.items():
        if slug(name) in have:
            continue
        by_day: dict[str, int] = {}
        for at in stamps:
            local = local_dt(at, tz)
            by_day.setdefault(local.strftime("%Y-%m-%d"), local.hour * 60 + local.minute)
        minutes = sorted(by_day.values())
        if len(minutes) < AUTHOR_MIN_DAYS:
            continue
        low = _percentile(minutes, AUTHOR_PCTL[0])
        high = _percentile(minutes, AUTHOR_PCTL[1])
        spread = high - low
        if spread > AUTHOR_SPREAD_MAX_MIN:
            continue
        median = _percentile(minutes, 50)
        pad = max(AUTHOR_PAD_MIN, spread)
        out.append({
            "person": slug(name),
            "days": len(minutes),
            "spread_min": spread,
            "window_start": _minutes_to_hhmm(median - pad - AUTHOR_WINDOW_LEAD_MIN),
            "window_end": _minutes_to_hhmm(median + pad + AUTHOR_WINDOW_TAIL_MIN),
        })
    out.sort(key=lambda c: c["person"])
    return out


def _percentile(values: Sequence[int], pct: int) -> int:
    if not values:
        return 0
    rows = sorted(values)
    index = min(len(rows) - 1, max(0, round((pct / 100.0) * (len(rows) - 1))))
    return rows[index]


def _minutes_to_hhmm(minute: int) -> str:
    minute = max(0, min(24 * 60 - 1, int(minute)))
    return f"{minute // 60:02d}:{minute % 60:02d}"


def relational_candidates(state: Mapping[str, Any], *, today: str) -> list[dict[str, Any]]:
    """s5's relational mint gate: five honoured days over seven, with `said` rows.

    "eligible when ≥5 distinct honor days spanning ≥7 days, not yet minted, has
    a relationship, and has honored log rows with `said`". The last clause is
    where D9 bites hardest, and why the fix matters beyond the ledger: with
    unspoken proposals counted, a beat could reach five "honoured" days with no
    said line at all and the judge would be asked to confirm silence.
    """
    del today
    out = []
    for row in state.get("rituals") or ():
        if row.get("relational_confirmed_at") or not row.get("relationship"):
            continue
        days = _dates(row.get("honor_days") or ())
        if len(days) < RELATIONAL_HONOR_DAYS or _span_days(days) < RELATIONAL_SPAN_DAYS:
            continue
        said = [str(e.get("said") or "") for e in (state.get("log") or ())
                if e.get("event") == "honored" and e.get("id") == row.get("id")
                and e.get("said")]
        if not said:
            continue
        out.append({"id": row["id"], "said": said[-RELATIONAL_SAID_SAMPLE:]})
    return out


@row_writer
def _review_pass(store: StoreLike, digest: Any, *, day: str, now: float,
                 tz: str) -> tuple[dict[str, Any], list[str], list[str], list[str]]:
    """BRIEF 552: the review's read, rules, model calls and save, ONE guarded
    run. The brain claims, counts and honours rituals on this row all day, so
    when it moved under the review the review runs again on the row as it now
    is -- with each model answer (and a failed call's gap row) recorded the
    first time (`common.once`), never asked again."""
    state = load(store, date=day)
    events = arrival_events(store, now=now, days=AUTHOR_ARRIVAL_DAYS)
    cadence = {name: cadence_days(rows) for name, rows in events.items()}

    changes = lifecycle(state, today=day, cadence=cadence, confirm=False)

    authored: list[str] = []
    candidates = author_candidates(events, state, tz=tz)
    if candidates:
        author = [
            {"role": "system", "content":
             "You decide which arrivals are a real beat worth greeting. Answer"
             " with the names to author, and nothing else. " + STAY_IF},
            {"role": "user", "content": "\n".join(
                f"- {c['person']}: {c['days']} arrival days, window"
                f" {c['window_start']}-{c['window_end']}, spread {c['spread_min']} min"
                for c in candidates)},
        ]
        payload, why = once(("rituals.author",), lambda: call_json(
            digest,
            author,
            AUTHOR_SCHEMA, schema_name="author",
            deadline_s=sized_deadline_s(author, MODEL_MAX_TOKENS, floor=MODEL_TIMEOUT_S),
            max_tokens=MODEL_MAX_TOKENS,
            consumer="rituals.author",
            wait_held=True,  # BRIEF 562: a hold is waited out, not a gap
        ))
        if payload is None:
            once(("rituals.author", "gap"),
                 lambda: record_gap(store, "rituals.author", why))
        else:
            wanted = {slug(n) for n in (payload.get("author") or ())}
            for candidate in candidates:
                if candidate["person"] not in wanted:
                    continue
                row = new_ritual(
                    id=f"arrival-{candidate['person']}",
                    title=f"Arrival: {candidate['person']}",
                    prompt=f"{candidate['person']} has just arrived. Greet them in your"
                           " own words.",
                    trigger={"kind": "first_presence_in_window",
                             "person": candidate["person"],
                             "window_start": candidate["window_start"],
                             "window_end": candidate["window_end"]},
                    status="candidate", origin="nightly", first_seen=day, created=day,
                )
                state.setdefault("rituals", []).append(row)
                authored.append(row["id"])

    minted: list[str] = []
    for candidate in relational_candidates(state, today=day):
        relational = [
            {"role": "system", "content":
             "These are lines you actually said on this beat. Confirm by index"
             " only the ones that greeted the person, not an object or the room."},
            {"role": "user", "content": "\n".join(
                f"{i}: {line}" for i, line in enumerate(candidate["said"]))},
        ]
        site = ("rituals.relational", candidate["id"])
        payload, why = once(site, lambda msgs=relational: call_json(
            digest,
            msgs,
            RELATIONAL_SCHEMA, schema_name="relational",
            deadline_s=sized_deadline_s(msgs, MODEL_MAX_TOKENS, floor=MODEL_TIMEOUT_S),
            max_tokens=MODEL_MAX_TOKENS,
            consumer="rituals.relational",
            #: BRIEF 561: one call a candidate; a held call waits for the
            #: hold to lift rather than losing that candidate's night.
            wait_held=True,
        ))
        if payload is None:
            once(("rituals.relational", candidate["id"], "gap"),
                 lambda w=why: record_gap(store, "rituals.relational", w))
            continue
        if payload.get("confirm"):
            row = find(state, candidate["id"])
            if row is not None:
                row["relational_confirmed_at"] = day
                minted.append(candidate["id"])

    save(store, state)
    return state, changes, authored, minted


def nightly(store: StoreLike, digest: Any, target_date: _date, *,
            tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """s5's `review`, run inside becoming's pass, grounded on the target date.

    Order, as the rules give it: lifecycle without confirmation (review never
    confirms), the nightly author's gate, the relational mint's judge, then the
    faded retire and the render. The digest's `people` are printed only -- s4.3
    says so of rituals -- so a name in the digest can never mint a beat.
    """
    day = target_date.isoformat()
    now = ref_epoch(target_date, tz=tz)
    d = Digest.of(store, digest, target_date)
    state, changes, authored, minted = _review_pass(store, digest, day=day, now=now, tz=tz)
    stamp_integrated(store, "rituals", now)
    outcome = {
        "ok": True, "date": day, "changes": changes, "authored": authored,
        "minted": minted, "people_in_digest": d.names,
        "active": len(active(state)),
    }
    append_ledger(store, LEDGER_SOURCE, {"event": "review", **outcome}, writer=WRITER)
    return outcome


def register_faculties() -> None:
    from .nightly import Faculty, register

    #: Rule s4.4, becoming.py:307-322: the 900 s per-child wall cap. s5's 60 s
    #: (rituals.py:67-68) is the author-gate call deadline, MODEL_TIMEOUT_S here.
    register(Faculty(name="rituals", run=nightly, timeout_s=FACULTY_TIMEOUT_S,
                     deps=("becoming", "people"), tier="a", priority=2, order=52))


__all__ = [
    "CONFIRM_OCCASIONS",
    "CONFIRM_SPAN_DAYS",
    "EVIDENCE_DAYS",
    "HONOR_STARVATION_SKIPS",
    "LOG_MAX",
    "RECONCILE_AFTER_S",
    "SEEDS",
    "FIRED_HL_S",
    "FIRED_W",
    "fired_pressure",
    "SPACING_HELD_BY",
    "SPACING_HELD_KEY",
    "SPACING_HL_S",
    "SPACING_W",
    "ritual_want",
    "spacing_pressure",
    "STATE",
    "STAY_IF",
    "accrue",
    "active",
    "author_candidates",
    "claim",
    "empty_state",
    "find",
    "heartbeat",
    "honor",
    "lifecycle",
    "load",
    "new_ritual",
    "nightly",
    "propose",
    "reconcile",
    "register_faculties",
    "reinforce",
    "relational_candidates",
    "save",
    "selectable",
    "spool_blocked",
    "window_days",
]
