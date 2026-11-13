"""Brief 454: the reach-out budget, and the Self hint it gates.

`prompts/AGENTS.md` lets the robot bring up a goal or a question of its own
ONLY when its Self line shows " — a good moment to share/ask if it fits", and
that suffix had never been rendered: `brain/context/self_block.py` and
`goals.render_goal_line` withheld it because it was gated on a
`proactivity.reach_out` budget NOTHING EVER WROTE. The one licence to bring up
a want was unsatisfiable by construction. This module is the budget's writer
and the hint's one predicate.

THE BUDGET is the state row `proactivity.reach_out`, `{day, used, cap}`:
`cap` raises per robot-day (`CAP` 3), `used` incremented by every raise in
words (`brain/social/perform._words`, BEFORE the words run: `spend` refuses at
the cap and the line is not spoken; a run that says nothing `release`s it;
brief 472) -- and reset by the robot-day (04:00 to 04:00 local,
`daynotes.NOTE_DAY_START_HOUR`, the nightly's service day). An ABSENT row is
a day with nothing spent; a row this module cannot read as `{day, used, cap}`
FAILS CLOSED (`mind-inner-voice.md` s6: "fail CLOSED on a missing/corrupt
budget (anti-nag)") -- absent cannot fail closed here, because the row's only
writer is a raise, and a hint that needs a raise before it can show is the
fault this brief exists for.

THE HINT holds when and only when all five hold (`conditions`): a known
person is present (a fresh `room_now.identity_states` names one `present`),
the mood is bright (`valence` above `valence_baseline` on one `mind.mood`
row, the same reading `goals.agenda_items` gates on), no told-silent damper
is live (`mind.route.told_silent_at`, decayed by `gate`'s own numbers, above
`gate.TOLD_SILENT_FLOOR`), it is not the quiet hours (`common.quiet_hours`,
rule 106), and `used < cap` today.
"""

from __future__ import annotations

import datetime as _dt
import logging
import threading
from collections.abc import Mapping
from typing import Any

from . import gate
from .common import (
    DEFAULT_TZ,
    ROOM_STATE_KEY,
    StoreLike,
    append_ledger,
    epoch,
    half_life_scale,
    iso,
    local_dt,
    quiet_hours,
    read_room,
    read_state,
)
from .daynotes import NOTE_DAY_START_HOUR

log = logging.getLogger("mind.reach_out")

#: THE BARE KEY, as the brief and s6 name it. `common.read_state` would put
#: it under `mind.`, so this module reads and writes it itself (`_read`,
#: `spend`), and the Self block's read set names this same string.
STATE = "proactivity.reach_out"
WRITER = "mind.reach_out"
#: Raises of the robot's own per robot-day (brief 454 (1)).
CAP = 3
#: §6 line 11's tail, spelled ONCE: `goals.render_goal_line` and the Self
#: block both append it through `suffixed`.
SUFFIX = " — a good moment to share/ask if it fits"
#: The rows the hint reads, by their state keys.
MOOD_KEY = "mind.mood"
ROUTE_KEY = "mind.route"
ROOM_KEY = ROOM_STATE_KEY
#: `perception/people.identity_states`' word for a live known track.
PRESENT = "present"
#: The five conditions, in the order `conditions` reports them.
CONDITIONS = ("present", "bright", "not_told_silent", "not_quiet", "budget")


def robot_day(now: float, tz: str = DEFAULT_TZ) -> str:
    """The robot-day `now` falls in, `YYYY-MM-DD`: 04:00 to 04:00 local."""
    return (local_dt(now, tz) - _dt.timedelta(hours=NOTE_DAY_START_HOUR)).date().isoformat()


def _fresh(now: float, tz: str) -> dict[str, Any]:
    return {"day": robot_day(now, tz), "used": 0, "cap": CAP}


def budget(row: Any, *, now: float, tz: str = DEFAULT_TZ) -> dict[str, Any] | None:
    """Today's `{day, used, cap}` from a decoded row, or None when it is corrupt.

    Absent (None) is a day with nothing spent; a row from an earlier robot-day
    is today's fresh budget (the reset); a row whose fields are not a day, an
    int and an int is None, which every reader treats as SPENT.
    """
    if row is None:
        return _fresh(now, tz)
    if not isinstance(row, Mapping):
        return None
    day, used, cap = row.get("day"), row.get("used"), row.get("cap")
    if not isinstance(day, str) or isinstance(used, bool) or not isinstance(used, int) \
            or isinstance(cap, bool) or not isinstance(cap, int):
        return None
    if day != robot_day(now, tz):
        return _fresh(now, tz)
    return {"day": day, "used": used, "cap": cap}


def _read(store: StoreLike) -> Any:
    """The bare row's decoded `json`, None when absent. Raises on a store fault."""
    row = store.get("state", STATE)
    return None if not row else row.get("json")


def load(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ) -> dict[str, Any] | None:
    """Today's budget off the store; None (spent) when it cannot be read."""
    try:
        held = _read(store)
    except Exception:  # noqa: BLE001 - an unreadable budget fails CLOSED
        log.warning("reach_out: the budget could not be read", exc_info=True)
        return None
    return budget(held, now=now, tz=tz)


#: BRIEF 472: the one lock every spend and release of this process takes, so a
#: read-check-write is one step: two raises in the same moment at `used ==
#: cap - 1` leave `used == cap` and exactly one of them refused.
_LOCK = threading.Lock()
#: BRIEF 472: the refusal's ledger row, on the agenda's own source (`social`,
#: `agenda.LEDGER_SOURCE`, held equal by test: this module imports no agenda).
LEDGER_SOURCE = "social"
EVENT_REFUSED = "reach_out.refused"
#: What `spend` returns in `refused` when the cap is reached.
REFUSED_SPENT = "reach_out_spent"


def spend(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ,
          caller: str = "", ref: str = "") -> dict[str, Any] | None:
    """One raise of the robot's own ASKS to be spoken: `used += 1`, or refused.

    BRIEF 472: THE SPEND IS THE CHECK. Under `_LOCK` it reads today's budget
    and, at `used >= cap`, writes nothing to the budget, appends one
    `reach_out.refused` ledger row naming `caller` (and the item's `ref`), and
    returns `{"spent": False, "refused": "reach_out_spent", day, used, cap,
    caller}`; the caller then says nothing. Otherwise it returns `{"spent":
    True, day, used, cap}` with `used` already counted. The words path
    (`perform._words`) calls it BEFORE the words run and `release`s it when
    the run says nothing. Never raises: a store fault returns None.

    A corrupt row is replaced by today's budget with this raise spent, so one
    bad write costs at most the rest of one day's hints.
    """
    try:
        with _LOCK:
            row = budget(_read(store), now=now, tz=tz) or _fresh(now, tz)
            if int(row["used"]) >= int(row["cap"]):
                refusal = {"spent": False, "refused": REFUSED_SPENT, **row,
                           "caller": str(caller or "")}
                append_ledger(store, LEDGER_SOURCE, {
                    "event": EVENT_REFUSED, "caller": str(caller or ""),
                    "agenda_ref": str(ref or ""), "day": row["day"],
                    "used": int(row["used"]), "cap": int(row["cap"]),
                    "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER)
                return refusal
            row["used"] = int(row["used"]) + 1
            store.set("state", STATE, {"json": dict(row)}, writer=WRITER)
            return {"spent": True, **row}
    except Exception:  # noqa: BLE001 - the budget never costs the remark
        log.warning("reach_out: the raise could not be spent", exc_info=True)
        return None


def release(store: StoreLike, spent: Any, *, now: float, tz: str = DEFAULT_TZ) -> bool:
    """BRIEF 472: give back a `spend` whose line was NOT spoken. Never raises.

    Only a spend that took (`spent["spent"]`), and only on the robot-day it
    was taken: a raise asked at 03:59 and silent at 04:01 has nothing to give
    back on a fresh day. `used` never goes below 0.
    """
    if not isinstance(spent, Mapping) or spent.get("spent") is not True:
        return False
    try:
        with _LOCK:
            row = budget(_read(store), now=now, tz=tz)
            if row is None or row["day"] != spent.get("day") or int(row["used"]) <= 0:
                return False
            row["used"] = int(row["used"]) - 1
            store.set("state", STATE, {"json": dict(row)}, writer=WRITER)
            return True
    except Exception:  # noqa: BLE001 - the budget never costs the remark
        log.warning("reach_out: the unspoken raise could not be released", exc_info=True)
        return False


def bright(mood: Any) -> bool:
    """Valence above its baseline on ONE `mind.mood` row. Fails CLOSED."""
    if not isinstance(mood, Mapping):
        return False
    valence, baseline = mood.get("valence"), mood.get("valence_baseline")
    if not isinstance(valence, (int, float)) or not isinstance(baseline, (int, float)):
        return False
    return float(valence) > float(baseline)


def told_silent(route: Any, *, now: float) -> bool:
    """Is route's told-silent damper live? The gate's own decay and floor."""
    if not isinstance(route, Mapping):
        return False
    stamp = route.get("told_silent_at")
    if isinstance(stamp, bool) or not isinstance(stamp, (int, float)) or float(stamp) <= 0.0:
        return False
    scaled = gate.W_TOLD_SILENT * half_life_scale(gate.TOLD_SILENT_HL_S,
                                                  max(0.0, now - float(stamp)))
    return scaled >= gate.TOLD_SILENT_FLOOR


def present(room: Any, *, now: float, fresh_s: float) -> bool:
    """Does a FRESH room row's `identity_states` name a known person `present`?"""
    if not isinstance(room, Mapping):
        return False
    stamp = epoch(room.get("ts"))
    if stamp is None or now - stamp > fresh_s:
        return False
    states = room.get("identity_states")
    if not isinstance(states, Mapping):
        return False
    return any(str(name).strip() and value == PRESENT for name, value in states.items())


def conditions(rows: Mapping[str, Any], *, now: float, room_fresh_s: float,
               tz: str = DEFAULT_TZ) -> dict[str, bool]:
    """The five conditions on rows keyed by state key (`CONDITIONS` order)."""
    spent = budget(rows.get(STATE), now=now, tz=tz)
    return {
        "present": present(rows.get(ROOM_KEY), now=now, fresh_s=room_fresh_s),
        "bright": bright(rows.get(MOOD_KEY)),
        "not_told_silent": not told_silent(rows.get(ROUTE_KEY), now=now),
        "not_quiet": not quiet_hours(now, tz=tz),
        "budget": spent is not None and spent["used"] < spent["cap"],
    }


def hint(rows: Mapping[str, Any], *, now: float, room_fresh_s: float,
         tz: str = DEFAULT_TZ) -> bool:
    """When and only when all five conditions hold."""
    return all(conditions(rows, now=now, room_fresh_s=room_fresh_s, tz=tz).values())


def suffixed(line: str, live: bool) -> str:
    """`line` with §6's suffix when the hint is live; a blank line stays blank."""
    return line + SUFFIX if line and live else line


def health(store: StoreLike, *, now: float, room_fresh_s: float,
           tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """`/health.mind.goals.reach_out`: today's budget and the hint, from the store."""
    try:
        own = _read(store)
    except Exception:  # noqa: BLE001 - read as corrupt: the budget fails closed
        own = "unreadable"
    rows = {STATE: own, MOOD_KEY: read_state(store, MOOD_KEY),
            ROUTE_KEY: read_state(store, ROUTE_KEY), ROOM_KEY: read_room(store)}
    held = conditions(rows, now=now, room_fresh_s=room_fresh_s, tz=tz)
    return {"budget": budget(own, now=now, tz=tz), "hint": all(held.values()),
            "conditions": held}


__all__ = ["CAP", "CONDITIONS", "EVENT_REFUSED", "LEDGER_SOURCE", "REFUSED_SPENT", "STATE",
           "SUFFIX", "WRITER", "bright", "budget", "conditions",
           "health", "hint", "load", "present", "release", "robot_day", "spend", "suffixed",
           "told_silent"]
