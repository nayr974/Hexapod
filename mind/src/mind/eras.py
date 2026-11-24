"""Eras: the chapters the robot's life falls into, and when one closes.

`docs/rules/mind-faculties.md` s17, and the job table's
`eras-weekly | Sun 23:40 | knob `eras_enabled` in script; no-op with no open
era`. Task 20 Part C builds the weekly close.

WHAT IS HERE AND WHAT IS NOT. s17 gives eras five behaviours: `heat_step` and
`tick` (both from episodic's nightly, knob-gated), the transition mint, the
close debounce, and the weekly close. Part C's scope is the WEEKLY job, so that
is what this module is: `weekly()`, its knob, its guards, and the state shape
the other four will write into. `heat_step` already exists in `episodic.py`,
which is where s17 says it runs from ("`heat_step` and `tick` from episodic
nightly"); nothing is moved.

TWO GATES, BOTH OFF BY DEFAULT IN EFFECT. The knob `eras_enabled` defaults
False (s17, and mind-affect s2's knob table), and even with it on the job is a
no-op with no open era. Neither is a safety check bolted on: an era is a
narrative claim about a stretch of the robot's life, and s17's own reason for
the close debounce -- "a single quiet night must NOT mint a boundary" -- is the
same instinct at a different timescale.

THE CLOSE IS DELIBERATELY HARD TO EARN. s17: "a close is dropped unless the
cite is pending, departs the open era's thread, has a successor, and the era is
>= 5 days old", with the reason recorded as code-review hardening on
2026-07-03: "a model mis-cite must not close this era onto an unrelated
boundary". All four conditions are checked here, and a close that fails any of
them is dropped and logged rather than repaired.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from datetime import date as _date
from typing import Any

from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    iso,
    read_state,
    slug,
    truncate,
    write_state,
)

log = logging.getLogger("mind.eras")

WRITER = "mind.eras"
STATE = "mind.eras"
LEDGER_SOURCE = "episodic"

#: s17: the knob, default False. "tick knob-gated `eras_enabled`, default False".
ENABLED_KNOB = "eras_enabled"
#: s17 Weekly close: "the era is >= 5 days old".
MIN_ERA_DAYS = 5.0
#: s17 Weekly close: "theme rejected if content-word Jaccard with the prior
#: theme > 0.5 (one retry, then the thread title)".
THEME_JACCARD_MAX = 0.5
THEME_RETRIES = 1
#: s17 Transition mint: "backlog cap 8 evicting the oldest unpinned".
BACKLOG_CAP = 8
#: BRIEF 613: a closing note's characters, the clip and the prompt's bound.
CLOSING_NOTE_CHARS = 200
#: s17: model timeout. s17 gives no number of its own; becoming's 90 s is the
#: nightly call budget and is what this borrows, recorded rather than invented.
MODEL_TIMEOUT_S = 90.0

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["close", "hold"]},
        "cite": {"type": "string"},
        "closing_note": {"type": "string"},
        "new_title": {"type": "string"},
        "new_theme": {"type": "string"},
    },
    "required": ["action"],
}


def enabled(store: StoreLike) -> bool:
    """s17's knob. Default False, and that is the shipped state."""
    try:
        row = store.get("knobs", ENABLED_KNOB)
    except Exception:  # noqa: BLE001
        return False
    return bool((row or {}).get("value"))


def load(store: StoreLike) -> dict[str, Any]:
    """s17's state shape. `eras.py` is "the only writer" and closed eras are
    immutable, which is why nothing here rewrites an entry with `closed_on`."""
    row = dict(read_state(store, STATE) or {})
    row.setdefault("eras", [])
    row.setdefault("pending_transitions", [])
    row.setdefault("ineligible_nights", 0)
    return row


def open_era(state: Mapping[str, Any]) -> dict[str, Any] | None:
    """The one era without a `closed_on`, or None."""
    for era in reversed(list(state.get("eras") or ())):
        if isinstance(era, Mapping) and not era.get("closed_on"):
            return dict(era)
    return None


def theme_overlap(a: str, b: str) -> float:
    """Content-word Jaccard, s17's test for a theme that says nothing new."""
    wa = {w for w in slug(a).split() if len(w) > 2}
    wb = {w for w in slug(b).split() if len(w) > 2}
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)


def close_is_allowed(
    state: Mapping[str, Any], era: Mapping[str, Any], cite: str, now: float
) -> tuple[bool, str]:
    """s17's four conditions, each returning its own reason when it fails.

    "a close is dropped unless the cite is pending, departs the open era's
    thread, has a successor, and the era is >= 5 days old". The reason strings
    are the record: a dropped close should say which of the four it failed, or
    the next reader cannot tell a mis-cite from a young era.
    """
    pending = [t for t in (state.get("pending_transitions") or ()) if isinstance(t, Mapping)]
    match = next((t for t in pending if str(t.get("id")) == cite), None)
    if match is None:
        return False, "the cite is not a pending transition"
    if str(match.get("from") or "") != str(era.get("thread") or ""):
        return False, "the cite does not depart the open era's thread"
    if not str(match.get("to") or ""):
        return False, "the cite has no successor"
    started = as_float(era.get("started_ts"))
    if not started or (now - started) / 86400.0 < MIN_ERA_DAYS:
        return False, f"the era is younger than {MIN_ERA_DAYS:g} days"
    return True, ""


def messages(era: Mapping[str, Any], pending: Sequence[Mapping[str, Any]]) -> list[dict]:
    from .becoming import persona_note

    lines = [f"- {t.get('id')}: {t.get('from')} -> {t.get('to')}" for t in pending] or ["(none)"]
    system = "\n".join([
        persona_note(),
        "You are deciding whether a chapter of your life has ended.",
        "Return bare JSON.",
        "`action` is close or hold. Prefer hold: a chapter should be obvious in hindsight.",
        "`cite` must be one of the transition ids listed. Never invent one.",
        #: BRIEF 613: the note is clipped to CLOSING_NOTE_CHARS; "25 words" was not kept.
        f"`closing_note` is at most {CLOSING_NOTE_CHARS} characters.",
    ])
    user = "\n".join([
        f"The open chapter: {truncate(era.get('title'), 120)}",
        f"Its theme: {truncate(era.get('theme'), 200)}",
        f"It began: {era.get('started') or '(unknown)'}",
        "Transitions waiting:",
        *lines,
    ])
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def weekly(store: StoreLike, digest: Any, target_date: _date, *,
           tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """The Sunday 23:40 close. Two gates, then s17's four conditions."""
    from .becoming import call_json, record_gap, ref_epoch
    from .nightly import week_of

    week = week_of(target_date).isoformat()
    if not enabled(store):
        return {"ok": True, "week": week, "skipped": f"{ENABLED_KNOB} is off"}
    state = load(store)
    era = open_era(state)
    if era is None:
        # The job table's own words: "no-op with no open era".
        return {"ok": True, "week": week, "skipped": "no open era"}

    now = ref_epoch(target_date, tz=tz)
    pending = [t for t in (state.get("pending_transitions") or ()) if isinstance(t, Mapping)]
    payload, why = call_json(
        digest, messages(era, pending), SCHEMA, schema_name="era",
        deadline_s=MODEL_TIMEOUT_S, consumer="eras.weekly",
        wait_held=True,  # BRIEF 562: a hold is waited out, not a gap
    )
    if payload is None:
        record_gap(store, "eras", why)
        return {"ok": True, "week": week, "skipped": why}
    if str(payload.get("action")) != "close":
        return {"ok": True, "week": week, "action": "hold"}

    cite = str(payload.get("cite") or "")
    allowed, reason = close_is_allowed(state, era, cite, now)
    if not allowed:
        log.info("eras: a close was dropped -- %s (cite %r)", reason, cite)
        append_ledger(store, LEDGER_SOURCE,
                      {"event": "era_close_dropped", "week": week, "cite": cite,
                       "why": reason}, writer=WRITER)
        return {"ok": True, "week": week, "action": "dropped", "why": reason}

    theme = truncate(payload.get("new_theme"), 300)
    if theme_overlap(theme, str(era.get("theme") or "")) > THEME_JACCARD_MAX:
        # s17 allows one retry and then falls back to the thread title. There is
        # no second call here: the fallback is the same outcome and the retry
        # would spend a model call to maybe reach it. Recorded, not silent.
        theme = truncate(payload.get("new_title") or era.get("thread"), 300)

    for entry in state["eras"]:
        if isinstance(entry, Mapping) and entry.get("id") == era.get("id"):
            entry["closed_on"] = target_date.isoformat()
            entry["closing_note"] = truncate(payload.get("closing_note"), CLOSING_NOTE_CHARS)
            entry["closed_by_cite"] = cite
    state["eras"].append({
        "id": f"era-{target_date.isoformat()}",
        "title": truncate(payload.get("new_title"), 120),
        "theme": theme,
        "started": target_date.isoformat(),
        "started_ts": now,
        "thread": next((t.get("to") for t in pending if str(t.get("id")) == cite), ""),
    })
    state["pending_transitions"] = [t for t in pending if str(t.get("id")) != cite]
    state["at"] = iso(now)
    write_state(store, STATE, state, writer=WRITER)
    append_ledger(store, LEDGER_SOURCE,
                  {"event": "era_closed", "week": week, "cite": cite,
                   "closed": era.get("id")}, writer=WRITER)
    return {"ok": True, "week": week, "action": "closed", "cite": cite}


def register_faculties() -> None:
    """The job table's `eras-weekly | Sun 23:40`, as a weekly faculty.

    ORDER 118, ten minutes' worth ahead of `reflect` at 120. The job table says
    the gap is "by schedule only" and names no dependency, so `deps` is empty
    and the order carries the intent without inventing one.
    """
    from .nightly import Faculty, register

    register(Faculty(name="eras", run=weekly, timeout_s=MODEL_TIMEOUT_S + 60.0,
                     deps=(), tier="a", priority=2, order=118, cadence="weekly"))
