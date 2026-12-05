"""The nightly leg that retires the strangers it never learned. BRIEF 826.

personality.md section 5 (the people it knows), from Ryan's "shouldn't these
unnamed records expire?". Nothing in running code retired an anonymous person
row that never resolved to a named person: on gx10-1 12-05, 1,351 of 1,375
person rows were live, 1,283 `anon:` and 90 `tr:`, 905 of them from
September's first weeks.

THE RULE. A person row is RETIRED tonight, never deleted, when all of these
hold:

  * its key is a stranger's handle, `anon:` (a pid) or `tr:` (a track): an
    `id:` row is a person somebody named and is never touched, whatever its
    age;
  * it has no `label`, no `merged_into` and no `retired_reason`: a labelled
    row is named, a merged row is already the survivor's, a retired row is
    already retired (so the leg is idempotent);
  * its last sighting is more than `people.unnamed_expire_days` NOTE days
    before the leg's day (`mind.daynotes`, 04:00 to 04:00 local): its
    `last_seen`, else its `ts`, and never older than its face bank's own
    `face_prototypes.last_seen` (the person's, refreshed hourly while they are
    in frame), so a stranger the tracker still holds is never retired.

The retirement is `retired_reason = "expired_unnamed_<day>"` (the shape of
task 35's `phantom_bank_2026-09-13`), written by compare-and-set against the
row as read, so a sighting that lands between the read and the write keeps
the row live. One `people` ledger row per night carries the count.

WHAT RETIRED MEANS is migration 0015's: "a row with either column set is
retired; a row with neither is live". Every reader that lists, counts or
matches people skips it (tests/rules/test_826_*). Perception cannot clear it:
`retired_reason` is not in `acl.PERCEPTION`'s columns and `Store.set` writes
only the columns it is given.

A RETIRED FACE SEEN AGAIN IS A NEW STRANGER. The anonymous ledger drops a pid
unseen for `perception.persons.TTL_DAYS` (14) and its loader does not restore
one (`persons_store.load`'s `last_seen >= cutoff`), so a face back after more
than the setting's floor (`EXPIRE_DAYS_MIN`, 15, held above 14 by a test)
mints a fresh pid (`secrets.token_hex(3)`) and a fresh `anon:` row, as any
stranger does.

THE SETTING is a console knob read live, at each night's run: the knob row's
`value`, clamped to its bounds; the default when there is no row or it does
not read.
"""

from __future__ import annotations

import datetime as _dt
import logging
import math
from collections.abc import Mapping
from typing import Any

from .common import DEFAULT_TZ, StoreLike, append_ledger, epoch, iso
from .daynotes import note_day_bounds

log = logging.getLogger("mind.people_expiry")

#: The faculty's name, which is the leg's name (`mind.nightly` stamps it).
LEG = "people_expiry"
WRITER = "mind.people_expiry"
#: `mind.people.LEDGER_SOURCE`, the people package's ledger source.
LEDGER_SOURCE = "people"
LEDGER_EVENT = "people.expired_unnamed"

#: The console setting, in days. Read by the mind from the store at each
#: night's run, so a write is live with no applier.
EXPIRE_DAYS_KNOB = "people.unnamed_expire_days"
EXPIRE_DAYS = 30
#: Above the anonymous ledger's 14-day drop (`perception.persons.TTL_DAYS`),
#: so a row retires only once its pid can no longer be matched: a face back
#: after that is a new pid and a new row, never the retired one.
EXPIRE_DAYS_MIN = 15
EXPIRE_DAYS_MAX = 365
EXPIRE_DAYS_DESCRIPTION = (
    "Days after its last sighting that a person row nobody named (an anon: or "
    "tr: key, no label, not merged) is retired by the nightly, never deleted: "
    "out of the gallery, the roster and every count. A face seen again after "
    "that is a new stranger. 30 as first set. Read at the next night.")

#: The stranger handles the leg may retire: perception's pid and track rungs
#: (`perception/people.py:_RUNGS`). Every other key is never touched.
STRANGER_PREFIXES = ("anon:", "tr:")
REASON_PREFIX = "expired_unnamed"


def expire_days(store: StoreLike | None) -> int:
    """The setting, live: the knob row's value inside its bounds, else 30."""
    if store is None:
        return EXPIRE_DAYS
    try:
        row = store.get("knobs", EXPIRE_DAYS_KNOB)
        value = row.get("value") if isinstance(row, Mapping) else None
        if value is None or isinstance(value, bool):
            return EXPIRE_DAYS
        number = float(value)
        if not math.isfinite(number):
            return EXPIRE_DAYS
        return int(min(EXPIRE_DAYS_MAX, max(EXPIRE_DAYS_MIN, round(number))))
    except Exception:  # noqa: BLE001 - a failed read retires by the default
        log.warning("people_expiry: the setting could not be read", exc_info=True)
        return EXPIRE_DAYS


def cutoff_for(day: _dt.date, days: int, tz: str = DEFAULT_TZ) -> float:
    """The epoch a last sighting must be before to retire on `day`'s night:
    the start of the note day `days` before it. A row seen on note day D is
    retired on the leg of day D + days + 1 and not before."""
    return note_day_bounds(day - _dt.timedelta(days=int(days)), tz)[0]


def reason_for(day: _dt.date) -> str:
    return f"{REASON_PREFIX}_{day.isoformat()}"


def prefix_of(key: str) -> str | None:
    for prefix in STRANGER_PREFIXES:
        if key.startswith(prefix):
            return prefix
    return None


def _text(value: Any) -> str:
    return str(value or "").strip()


def _banked_since(store: StoreLike, cutoff: float) -> set[str]:
    """The person keys whose face bank was seen at or after `cutoff`: a range
    read of `face_prototypes_last_seen` (migration 0011). A failed read
    raises: the leg retires nothing it could not check."""
    rows = store.query("face_prototypes", where={"last_seen": {">=": iso(cutoff)}})
    return {str(r.get("person_key")) for r in rows if r.get("person_key")}


def plan(store: StoreLike, day: _dt.date, *, days: int | None = None,
         tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """What the leg would do tonight, and does not do: the rows it would
    retire and the count that stays, by prefix. Reads only."""
    days = expire_days(store) if days is None else int(days)
    cutoff = cutoff_for(day, days, tz)
    banked = _banked_since(store, cutoff)
    retire: list[dict[str, Any]] = []
    stay = {prefix: 0 for prefix in STRANGER_PREFIXES}
    untouched = {"named": 0, "merged": 0, "retired": 0, "other": 0}
    for row in store.query("entities", where={"kind": "person"}):
        key = _text(row.get("key"))
        prefix = prefix_of(key)
        if prefix is None:
            untouched["other"] += 1
            continue
        if _text(row.get("merged_into")):
            untouched["merged"] += 1
            continue
        if _text(row.get("retired_reason")):
            untouched["retired"] += 1
            continue
        if _text(row.get("label")):
            untouched["named"] += 1
            continue
        last = epoch(row.get("last_seen"))
        if last is None:
            last = epoch(row.get("ts"))
        if last is None or last >= cutoff or key in banked:
            stay[prefix] += 1
            continue
        retire.append(dict(row))
    by_prefix = {prefix: sum(1 for r in retire if str(r["key"]).startswith(prefix))
                 for prefix in STRANGER_PREFIXES}
    return {"day": day.isoformat(), "expire_days": days, "cutoff": iso(cutoff),
            "retire": retire, "would_retire": by_prefix, "stay": stay,
            "untouched": untouched}


def _retire(store: StoreLike, row: Mapping[str, Any], reason: str) -> bool:
    """One row, compare-and-set against what was read: a sighting, a name or a
    merge written since keeps it as it is."""
    key = str(row["key"])
    value = {"kind": "person", "retired_reason": reason}
    set_if = getattr(store, "set_if", None)
    if callable(set_if):
        expect = {"last_seen": row.get("last_seen"), "label": row.get("label"),
                  "merged_into": row.get("merged_into"),
                  "retired_reason": row.get("retired_reason")}
        return bool(set_if("entities", key, value, expect=expect, writer=WRITER))
    store.set("entities", key, value, writer=WRITER)
    return True


def _logged_for(store: StoreLike, day: _dt.date) -> bool:
    """Has a ledger row for this night already been written?"""
    try:
        rows = store.query("ledger", where={"source": LEDGER_SOURCE, "event": LEDGER_EVENT},
                           order="id desc", limit=1)
    except Exception:  # noqa: BLE001 - unread is not written
        return False
    for row in rows or ():
        body = row.get("json")
        if isinstance(body, Mapping) and body.get("day") == day.isoformat():
            return True
    return False


def nightly(store: StoreLike, digest: Any, day: _dt.date) -> dict[str, Any]:
    """The leg: retire tonight's expired strangers, one ledger row for the night."""
    del digest
    found = plan(store, day)
    reason = reason_for(day)
    retired = {prefix: 0 for prefix in STRANGER_PREFIXES}
    moved = 0
    for row in found["retire"]:
        if _retire(store, row, reason):
            retired[prefix_of(str(row["key"])) or ""] += 1
        else:
            moved += 1
    count = sum(retired.values())
    out = {"ok": True, "day": found["day"], "expire_days": found["expire_days"],
           "cutoff": found["cutoff"], "retired": count, "by_prefix": retired,
           "stay": found["stay"], "untouched": found["untouched"], "moved": moved,
           "reason": reason}
    if count or not _logged_for(store, day):
        append_ledger(store, LEDGER_SOURCE, {"event": LEDGER_EVENT, **out}, writer=WRITER)
    return out


def register_faculties() -> None:
    from .nightly import Faculty, register

    #: Deterministic, no model call: one read of the person rows, one of the
    #: banks seen inside the window, a write per row retired, one ledger row.
    register(Faculty(name=LEG, run=nightly, timeout_s=60.0))


__all__ = ["EXPIRE_DAYS", "EXPIRE_DAYS_DESCRIPTION", "EXPIRE_DAYS_KNOB", "EXPIRE_DAYS_MAX",
           "EXPIRE_DAYS_MIN", "LEDGER_EVENT", "LEG", "REASON_PREFIX", "STRANGER_PREFIXES",
           "cutoff_for", "expire_days", "nightly", "plan", "reason_for",
           "register_faculties"]
