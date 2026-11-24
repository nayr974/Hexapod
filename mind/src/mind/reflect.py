"""Weekly reflection: what the robot has become, once a week.

`docs/rules/mind-faculties.md` s18, and the job table's `reflect | Sun 23:50`.
Task 20 Part C.

WHAT IT IS. One model call a week over the mood nudges since the last review,
producing the portrait the self block reads and up to three realignment nudges.
Its output is written to `state.mind.reflection`; the `SOUL.md` authored block
is NOT rewritten here, and that is the point of the safety floor below.

THE SAFETY FLOOR IS A HARD INVARIANT, not a check. s18: "the authored write
aborts and logs if the bytes between the floor markers would change; a floor
edit aborts if the authored block would change", with Ryan's reason recorded on
2026-06-30: "the robot can never edit its own guardrails". This port does not
write `SOUL.md` at all, which satisfies the invariant by construction -- there
is no path from a model's output to the file. `apply_to_soul` is where that
would go and it deliberately does not exist; when it does, `floor_would_change`
below is the guard it must call first, and the results record it.

CADENCE. A weekly faculty in the same pool as the nightly ones, handed the same
target date, stamped per the Sunday its week ends (`nightly.week_of`). A Sunday
the brain is down leaves the stamp unwritten, so the next window runs it -- the
catch-up is the stamp's absence, not a schedule.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from datetime import date as _date
from typing import Any

from .common import (
    DEFAULT_TZ,
    StoreLike,
    as_float,
    iso,
    read_state,
    truncate,
    write_state,
)

log = logging.getLogger("mind.reflect")

WRITER = "mind.reflect"
STATE = "mind.reflection"
LEDGER_SOURCE = "becoming"

#: s18: "model `sonnet-4-6`, timeout 120 (`reflect.py:42-43`)". The model is
#: this box's Tier A; the deadline is carried verbatim.
MODEL_TIMEOUT_S = 120.0
#: s18 Realign: "up to 3 nudges, re-derived each run; TTL 10 days on the
#: self-block side".
REALIGN_MAX = 3
REALIGN_TTL_D = 10.0
#: s18 Window: "mood nudges since `last_review`".
NUDGE_CAP = 60
#: BRIEF 613: a realignment nudge's characters, the clip and the prompt's bound.
NUDGE_CHARS = 120

#: s18 "One call": the fields verbatim.
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "who_ive_become": {"type": "string"},
        "voice": {"type": "string"},
        "cares_about": {"type": "array", "items": {"type": "string"}},
        "learned": {"type": "array", "items": {"type": "string"}},
        "changed": {"type": "string"},
        "value_drift": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "value": {"type": "string"},
                    "observed": {"type": "string"},
                    "nudge": {"type": "string"},
                    "severity": {"type": "string", "enum": ["low", "notable"]},
                },
                "required": ["value", "observed", "nudge", "severity"],
            },
        },
    },
    "required": ["who_ive_become", "voice", "changed"],
}

#: s18 Default floor: "privacy and honesty; ask before reaching outside;
#: "I'm a small robot"". Carried verbatim as the floor's text so that whoever
#: writes `SOUL.md` has the wording rather than inventing it.
DEFAULT_FLOOR = (
    "I keep what I am told in confidence.",
    "I do not pretend to know what I do not know.",
    "I ask before reaching outside this house.",
    "I'm a small robot, and I say so when it matters.",
)

#: s18: the `SOUL.md` dual marker. Recorded, not used, until a writer exists.
FLOOR_MARKERS = ("<!-- floor:start -->", "<!-- floor:end -->")
AUTHORED_MARKERS = ("<!-- authored:start -->", "<!-- authored:end -->")


def between(text: str, markers: tuple[str, str]) -> str | None:
    """The bytes between a marker pair, or None if the pair is not intact."""
    start, end = markers
    i, j = text.find(start), text.find(end)
    if i < 0 or j < 0 or j < i:
        return None
    return text[i + len(start): j]


def floor_would_change(before: str, after: str) -> bool:
    """s18's hard invariant: would this edit touch the guardrails?

    True means the write must abort and log. A missing or broken marker pair is
    also True -- if the floor cannot be located, an edit cannot be shown to have
    left it alone, and "the robot can never edit its own guardrails" (Ryan,
    2026-06-30) is not a rule to resolve in favour of writing.
    """
    old, new = between(before, FLOOR_MARKERS), between(after, FLOOR_MARKERS)
    if old is None or new is None:
        return True
    return old != new


def authored_would_change(before: str, after: str) -> bool:
    """The mirror invariant: a floor edit must not move the authored block."""
    old, new = between(before, AUTHORED_MARKERS), between(after, AUTHORED_MARKERS)
    if old is None or new is None:
        return True
    return old != new


def nudges_since(store: StoreLike, since: float) -> list[dict[str, Any]]:
    """s18 Window: "mood nudges since `last_review`".

    Everything else the call sees is standing state and is labelled as such --
    s18 records why: an unbounded window was "the source of spurious drift".
    """
    mood = read_state(store, "mind.mood") or {}
    out = []
    for nudge in (mood.get("recent_nudges") or [])[-NUDGE_CAP:]:
        if not isinstance(nudge, Mapping):
            continue
        if as_float(nudge.get("ts")) >= since:
            out.append(dict(nudge))
    return out


def messages(portrait: Mapping[str, Any], nudges: Sequence[Mapping[str, Any]]) -> list[dict]:
    """The one call. Standing state is labelled standing, per s18's Window."""
    from .becoming import persona_note

    system = "\n".join([
        persona_note(),
        "You are looking back over a week of your own life.",
        "Return bare JSON.",
        "`value_drift` is where what you did differs from what you say you value.",
        #: BRIEF 613: the nudge is clipped to NUDGE_CHARS; "14 words" was not kept.
        f"A `nudge` is at most {NUDGE_CHARS} characters. `severity` is low or notable.",
        "The portrait below is STANDING STATE, not this week's events.",
    ])
    lines = [f"- {truncate(n.get('reason'), 120)}" for n in nudges] or ["(none)"]
    user = "\n".join([
        "Standing portrait:",
        truncate(str(portrait.get("who_ive_become") or "(none yet)"), 800),
        "",
        "Mood nudges since the last review:",
        *lines,
    ])
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def nightly(store: StoreLike, digest: Any, target_date: _date, *,
            tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """The weekly reflection, as a faculty of the pool.

    Named `nightly` for the Faculty contract's sake -- `run(store, digest,
    target_date)` is the whole contract and the pool does not have a second
    signature. Its cadence is declared on the Faculty, not in the name.
    """
    from .becoming import call_json, record_gap, ref_epoch
    from .nightly import week_of

    week = week_of(target_date)
    now = ref_epoch(target_date, tz=tz)
    row = dict(read_state(store, STATE) or {})
    since = as_float(row.get("last_review"))
    nudges = nudges_since(store, since)

    payload, why = call_json(
        digest, messages(row.get("portrait") or {}, nudges), SCHEMA,
        schema_name="reflection", deadline_s=MODEL_TIMEOUT_S, consumer="reflect.weekly",
        wait_held=True,  # BRIEF 562: a hold is waited out, not a gap
    )
    if payload is None:
        record_gap(store, "reflect", why)
        # `last_review` is NOT advanced on a gap: the week's nudges must still
        # be in the window for whatever runs next, or a failed call silently
        # eats a week of evidence.
        return {"ok": True, "week": week.isoformat(), "skipped": why, "nudges": len(nudges)}

    drift = [d for d in (payload.get("value_drift") or []) if isinstance(d, Mapping)]
    realign = [
        {"value": str(d.get("value") or ""),
         "nudge": truncate(d.get("nudge"), NUDGE_CHARS),
         "severity": "notable" if str(d.get("severity")) == "notable" else "low",
         "expires_at": now + REALIGN_TTL_D * 86400.0}
        for d in drift[:REALIGN_MAX]
    ]
    row.update(
        portrait={k: payload.get(k) for k in ("who_ive_become", "voice", "cares_about", "learned")},
        changed=truncate(payload.get("changed"), 600),
        drift=[dict(d) for d in drift],
        realign=realign,
        last_review=now,
        reviewed_week=week.isoformat(),
        at=iso(now),
    )
    write_state(store, STATE, row, writer=WRITER)
    return {"ok": True, "week": week.isoformat(), "nudges": len(nudges),
            "drift": len(drift), "realign": len(realign)}


def register_faculties() -> None:
    """The job table's `reflect | Sun 23:50`, as a weekly faculty.

    ORDER 120: after everything nightly. The job table records that eras runs
    ten minutes before it "by schedule only" -- there is no dependency between
    them -- and the order here says the same thing without inventing one.
    """
    from .nightly import Faculty, register

    register(Faculty(name="reflect", run=nightly, timeout_s=MODEL_TIMEOUT_S + 60.0,
                     deps=(), tier="a", priority=2, order=120, cadence="weekly"))
