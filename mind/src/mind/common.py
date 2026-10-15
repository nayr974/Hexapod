"""The one copy of every primitive the affect engines shared as five to
thirteen copies in RRRobot.

`REWRITE-PLAN.md` 6.4, re-derive: "One `Store` base for state and ledgers, one
`atomic`, one `clamp`, one `quiet_hours`, one `slug`. Today there are five to
thirteen copies of each." This module is that one copy, plus the store shims
the engines share.

Time. Every engine takes `now` as **epoch seconds, a float**, because that is
what the rules' state shapes carry (`mood.json.ts`, `soma.json.updated`,
`taste.json.targets[].last`, `inner_voice.json.last_act_at` are all epochs) and
because a table-driven test's fake clock is then a number. The store's own `ts`
and `updated_at` columns stay the contract's UTC ISO 8601 with milliseconds:
`docs/contracts/store.md`, API. The two are not in conflict -- the row's
timestamps are when the row was written, the payload's are what the engine
believes about the world.

Local time. `local_hour` and `quiet_hours` are wall-clock rules ("07..20 only",
"23..8"), so they need a zone. The default is the brain's `DEFAULT_TZ`
(`brain/context/blocks.py:47`, America/Vancouver), repeated here as a string so
`mind` keeps `dependencies = []` and never imports `brain`.
"""

from __future__ import annotations

import datetime as _dt
import logging
import math
import re
from collections.abc import Mapping
from typing import Any, Protocol, runtime_checkable
from zoneinfo import ZoneInfo

log = logging.getLogger("mind")

#: `brain/context/blocks.py:47`. Repeated, not imported: `mind` has no
#: dependencies (mind/pyproject.toml) and the plan's section 4 keeps it a
#: library the brain uses, not a package that uses the brain.
DEFAULT_TZ = "America/Vancouver"

#: Rule 106 (`reachy_common.py:43-60`): the canonical quiet window, and the
#: reason there is exactly one of it -- "some used the wrap-only form (TRUE
#: 24/7 for a same-day window like 1-7 -> silently zeroed the social/restless
#: drives)" (commit `1ebc791` 2026-06-22).
QUIET_START_DEFAULT = 23
QUIET_END_DEFAULT = 8

#: **THE REFLECTIVE-SOURCE FIREWALL, AND THIS MODULE OWNS IT** (task 183).
#: `docs/architecture/personality.md` section 8's first firewall: "Reflective
#: is not lived." A moment admitted by one of these sources is something the
#: robot THOUGHT, not something that happened in the room, so the nightly
#: pass must not treat it as evidence about the world and today's felt valence
#: must not be stamped by it. Rule 19, `reachy_common.py:32-33`, live since
#: 2026-06-30: "a confabulated regret stamps every moment admitted today".
#:
#: **IT LIVED IN TWO MODULES UNTIL NOW, AND THAT IS WHY IT IS HERE.**
#: `mood.py` and `residents.py` each carried a literal, and a source present
#: in one and absent from the other is a moment that is reflective to the
#: nightly pass and LIVED to the valence -- divergent, silent, and visible
#: only as slightly wrong mood weeks later. Task 181 added the inner life's
#: four to one of them by union and the test written to hold the two equal
#: read the computed one as EMPTY on first writing, which would have passed
#: by construction. `mind/common.py` is the owner because it imports STDLIB
#: ONLY (no cycle is constructible) and both consumers already import from
#: it: `mood.py:36`, `residents.py:43`.
#:
#: The pin is `tests/rules/test_reflective_sources_owner.py`: exactly ONE
#: assignment to the name in the tree AND at least two production modules
#: importing it. Both bounds, because an upper bound alone is satisfied by a
#: constant nobody uses.
INNER_LIFE_SOURCES = frozenset(
    {"inner_life", "inner_life_reflect", "inner_life_remember", "inner_life_goal"}
)

#: The RETIRED proposer path's four, ruled in 2026-10-15 (planning, on gx10-1's
#: find under audit row 8). `loop.apply_self_effects:1564-1578` writes a NOTE as
#: `inner_voice` (or `reflection` on a share-thought carrier, which the seven
#: above already hold), a REFLECT as `reflect`, a REMEMBER as `remember` and a
#: GOAL as `goal` -- four source names this firewall did not hold, so those
#: moments were not flagged reflective and entered the LIVED GROUND, the
#: substrate a faculty cites as a real thing that happened
#: (`preoccupation.py:447`'s non-reflective-beat guard reads it).
#:
#: **THEY DO NOT REACH `day_felt`, and the first telling of this said they
#: did.** One set governs TWO disjoint vocabularies: MOMENT sources, which
#: decide `residents.Moment.reflective`, and NUDGE sources, which decide
#: whether `mood.nudge` stamps the day's felt valence (`mood.py:653-688`,
#: written at `:687` and nowhere else). No path turns a moment into a nudge --
#: all three `mark_moment`/`admit_moment` implementations write a ledger row
#: and return -- and no live `nudge` caller passes any of these four
#: (`music`, `object`, `tick`, `replay` are the four that exist). The harm was
#: real and belonged to the other vocabulary; checked at the writer by both
#: boxes before this landed (results 183 section 6).
#:
#: **BOUNDED TODAY**: the only production caller of `apply_self_effects` is in
#: `mind_propose`, which `superseded_jobs` orphans whenever
#: `BRAIN_SOCIAL_MOMENT=1`. So no new mis-tagged moment can be written while
#: that knob is on; the names are here so that re-arming the proposer cannot
#: quietly reintroduce the gap, which is the opposite order from the one this
#: project usually discovers things in.
PROPOSER_SOURCES = frozenset({"inner_voice", "reflect", "remember", "goal"})

REFLECTIVE_SOURCES = frozenset(
    {"loom", "reverie", "replay", "preoccupation", "belief", "contradiction", "reflection"}
) | INNER_LIFE_SOURCES | PROPOSER_SOURCES


# --------------------------------------------------------------- arithmetic


def clamp(value: float, lo: float, hi: float) -> float:
    """The one clamp."""
    return lo if value < lo else hi if value > hi else value


def ramp(value: float, lo: float, hi: float) -> float:
    """Rule 104 / rule 36: 0 at or below `lo`, 1 at or above `hi`, linear between.

    `drives.py:85-90` and `mood.py:123-125` are the same function; the port
    shares it, as rule 102's port note requires ("share the constants with
    mood").
    """
    if hi <= lo:
        return 0.0 if value < hi else 1.0
    if value <= lo:
        return 0.0
    if value >= hi:
        return 1.0
    return (value - lo) / (hi - lo)


def decay(cur: float, target: float, half_life: float, dt: float) -> float:
    """The shared decay primitive (`reachy_common.py:357-362`, doc preamble).

    `decay(cur, target, hl, dt) = target + (cur - target) * 0.5^(dt/hl)`.
    A non-positive half-life or a non-positive `dt` returns `cur` unchanged:
    the caller has no elapsed time to decay over.
    """
    if half_life <= 0 or dt <= 0:
        return cur
    return target + (cur - target) * math.pow(0.5, dt / half_life)


def half_life_scale(half_life: float, dt: float) -> float:
    """`0.5^(dt/hl)`, the multiplier form (taste rule 110, route rule 126)."""
    if half_life <= 0 or dt <= 0:
        return 1.0
    return math.pow(0.5, dt / half_life)


# ------------------------------------------------------------------ strings

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def slug(text: object) -> str:
    """Rule 111 / rule 53: lowercase, non-alphanumerics to spaces, trimmed.

    `taste.py:80-81` and `reachy_common.py:414-416` are the same three lines.
    """
    return _NON_ALNUM.sub(" ", str(text or "").lower()).strip()


def truncate(text: object, limit: int) -> str:
    """The `[:n]` the rules write out (nuance 80, gloss 120, intent 60...)."""
    return str(text or "")[:limit]


# --------------------------------------------------------------- local time


def local_dt(now: float, tz: str = DEFAULT_TZ) -> _dt.datetime:
    """`now` (epoch seconds) as an aware local datetime."""
    return _dt.datetime.fromtimestamp(now, ZoneInfo(tz))


def local_hour(now: float, tz: str = DEFAULT_TZ) -> int:
    """The local hour the wall-clock rules are written against."""
    return local_dt(now, tz).hour


def local_date(now: float, tz: str = DEFAULT_TZ) -> str:
    """`YYYY-MM-DD` local, the key `day_felt` and the rhythm ledger use."""
    return local_dt(now, tz).strftime("%Y-%m-%d")


def quiet_hours(
    now: float,
    *,
    start: int = QUIET_START_DEFAULT,
    end: int = QUIET_END_DEFAULT,
    tz: str = DEFAULT_TZ,
) -> bool:
    """Rule 106, the canonical `is_quiet`, both window forms.

    Same-day window (`start < end`): quiet iff `start <= h < end`.
    Wrapping window (`start > end`): quiet iff `h >= start or h < end`.
    `start == end`: never quiet.
    """
    hour = local_hour(now, tz)
    if start == end:
        return False
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end


# ------------------------------------------------------------------- store


@runtime_checkable
class StoreLike(Protocol):
    """The four typed methods of `docs/contracts/store.md`, and nothing else.

    A Protocol rather than an import so `mind` does not depend on `brain`:
    the brain hands its `Store` in, a test hands a fake in, and the socket
    client of the same four calls would work unchanged.
    """

    def get(self, table: str, key: str) -> dict[str, Any] | None: ...

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None: ...

    def append(self, table: str, value: dict, *, writer: str) -> int: ...

    def query(
        self,
        table: str,
        where: dict | None = None,
        order: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]: ...


#: `state` keys are dotted names (`docs/contracts/store.md`, Tables). Every row
#: the mind owns lives under `mind.`, so the console and a human reading the
#: table can tell the personality's state from the brain's at a glance.
STATE_PREFIX = "mind."


def state_key(name: str) -> str:
    return name if name.startswith(STATE_PREFIX) else STATE_PREFIX + name


def read_state(store: StoreLike, name: str) -> dict[str, Any] | None:
    """One `state` row's payload, or None. Never raises.

    Failing open is the rule the whole mind is written to: an engine that
    cannot read its own state starts fresh, and an engine that cannot read
    somebody else's proceeds without it. `brain/turn/gates` states the same
    principle for the gates ("going mute on a camera or daemon hiccup is a
    worse failure than answering an empty room").
    """
    try:
        row = store.get("state", state_key(name))
    except Exception:  # noqa: BLE001 - a read must never kill a tick
        log.warning("mind: state %s could not be read", name, exc_info=True)
        return None
    if not row:
        return None
    payload = row.get("json")
    return payload if isinstance(payload, dict) else None


def write_state(store: StoreLike, name: str, payload: Mapping[str, Any], *, writer: str) -> bool:
    """Write one `state` row. Returns whether it landed. Never raises."""
    try:
        store.set("state", state_key(name), {"json": dict(payload)}, writer=writer)
    except Exception:  # noqa: BLE001
        log.warning("mind: state %s could not be written", name, exc_info=True)
        return False
    return True


def append_ledger(
    store: StoreLike, source: str, payload: Mapping[str, Any], *, writer: str
) -> int | None:
    """One `ledger` row. Returns its id, or None if it did not land.

    `source` is CHECK-constrained in the schema, so a typo is an
    `IntegrityError` at the insert (`docs/contracts/store.md`, ledger.source).
    Migration 0007 is what makes `taste`, `rhythm` and `intent` insertable.
    """
    try:
        return store.append("ledger", {"source": source, "json": dict(payload)}, writer=writer)
    except Exception:  # noqa: BLE001
        log.warning("mind: ledger row (%s) could not be written", source, exc_info=True)
        return None


def iso(now: float) -> str:
    """UTC ISO 8601 with milliseconds, the contract's timestamp format."""
    return (
        _dt.datetime.fromtimestamp(now, _dt.UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def epoch(value: object) -> float | None:
    """An ISO 8601 string or a number as epoch seconds; None if neither.

    The store writes ISO, the rules read epochs, and every reader in this
    package crosses that line exactly here.
    """
    if isinstance(value, int | float) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str) and value:
        text = value.strip().replace("Z", "+00:00")
        try:
            parsed = _dt.datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=_dt.UTC)
        return parsed.timestamp()
    return None


def as_float(value: object, default: float = 0.0) -> float:
    try:
        if isinstance(value, bool):
            return default
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def as_int(value: object, default: int = 0) -> int:
    try:
        if isinstance(value, bool):
            return default
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


class NotYet(NotImplementedError):
    """The nightly half of an engine, which task 15 builds.

    Task 14's brief, Part A: "`nightly(store, digest)` left as a stub for task
    15". It is a distinct type so a scheduler wiring it early fails loudly and
    a test can assert the refusal.
    """


def nightly_stub(engine: str, what: str) -> NotYet:
    return NotYet(f"{engine}.nightly is task 15: {what}")
