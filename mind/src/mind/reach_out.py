"""Brief 454 -> 477: the reach-out row (a count and a pressure), and the Self hint.

`prompts/AGENTS.md` lets the robot bring up a goal or a question of its own
ONLY when its Self line shows " — a good moment to share/ask if it fits", and
that suffix had never been rendered: `brain/context/self_block.py` and
`goals.render_goal_line` withheld it because it was gated on a
`proactivity.reach_out` budget NOTHING EVER WROTE. The one licence to bring up
a want was unsatisfiable by construction. This module is the budget's writer
and the hint's one predicate.

THE ROW is the state row `proactivity.reach_out`, `{day, used, lines}`.
BRIEF 477 (decision 187, decision 83): NOTHING IS LIMITED BY COUNT. `used` is the robot-
day's count of unprompted lines (04:00 to 04:00 local,
`daynotes.NOTE_DAY_START_HOUR`), a FACT for the Self block and /health and
never a refusal. `lines` is what the gate prices: each spoken raise
(`perform._words` -> `spend`, BEFORE the words run; a run that says nothing
`release`s it) appends `{at, ref, caller}`, and `pressure` sums them into the
term `brain.social.moment.Gate.decide` adds to a spoken rung's bar. Each
line's part decays continuously (`SAID_HL_S`) and falls faster once he takes
it up (`answered`, from `last_bid.take_up_run`; `SAID_ANSWERED_HL_S`), so a
welcomed line costs little and an ignored one more; nothing resets at a day
boundary. A line whose part is under `SAID_PRUNE` is dropped on the next
write. An ABSENT row is nothing said; a row this module cannot read FAILS
CLOSED for the hint (`mind-inner-voice.md` s6, anti-nag) and reads as no
pressure for the gate (a reading never costs a decision).

THE HINT holds when and only when all five hold (`conditions`): a known
person is present (a fresh `room_now.identity_states` names one `present`),
the mood is bright (`valence` above `valence_baseline` on one `mind.mood`
row, the same reading `goals.agenda_items` gates on), no told-silent damper
is live (`mind.route.told_silent_at`, decayed by `gate`'s own numbers, above
`gate.TOLD_SILENT_FLOOR`), it is not the quiet hours (`common.quiet_hours`,
rule 106), and what it has said lately weighs under `HINT_PRESSURE` (477:
the gate's own term, decayed; never a count).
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
    epoch,
    half_life_scale,
    local_dt,
    quiet_hours,
    read_room,
    read_state,
)
from .common import (
    pressure as common_pressure,
)
from .daynotes import NOTE_DAY_START_HOUR

log = logging.getLogger("mind.reach_out")

#: THE BARE KEY, as the brief and s6 name it. `common.read_state` would put
#: it under `mind.`, so this module reads and writes it itself (`_read`,
#: `spend`), and the Self block's read set names this same string.
STATE = "proactivity.reach_out"
WRITER = "mind.reach_out"
#: BRIEF 477: THE PRESSURE OF WHAT IT HAS SAID UNPROMPTED, in the gate's units
#: (`brain.social.moment.RUNG_COST`: a remark costs 5 (696), an opening 14). WORKING
#: VALUES: one fresh line adds `W_SAID` to the next spoken rung's bar; an
#: ignored line's part halves every `SAID_HL_S`, and from the moment he takes
#: it up every `SAID_ANSWERED_HL_S`. Three ignored lines a minute apart put
#: about 18 on the bar of a remark (5), so a want under ~23 waits and one
#: above it speaks; the held want banks its own pressure meanwhile (design
#: 3.4), so it is a wait and never a refusal.
W_SAID = 6.0
SAID_HL_S = 1800.0
SAID_ANSWERED_HL_S = 300.0
#: A line whose part is below this is dropped from `lines` on the next write.
SAID_PRUNE = 0.05
#: The hint's fifth condition: it shows while the pressure is under this
#: (two fresh ignored lines' worth). A working value.
HINT_PRESSURE = 2.0 * W_SAID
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
CONDITIONS = ("present", "bright", "not_told_silent", "not_quiet", "unpressed")


def robot_day(now: float, tz: str = DEFAULT_TZ) -> str:
    """The robot-day `now` falls in, `YYYY-MM-DD`: 04:00 to 04:00 local."""
    return (local_dt(now, tz) - _dt.timedelta(hours=NOTE_DAY_START_HOUR)).date().isoformat()


def _fresh(now: float, tz: str) -> dict[str, Any]:
    return {"day": robot_day(now, tz), "used": 0}


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_num(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def budget(row: Any, *, now: float, tz: str = DEFAULT_TZ) -> dict[str, Any] | None:
    """Today's `{day, used}` from a decoded row, or None when it is corrupt.

    Absent (None) is a day with nothing said; a row from an earlier robot-day
    is today's count from 0; a row whose `day` is not a string or whose `used`
    is not an int is None. Any other field a pre-477 row carries is ignored.
    """
    if row is None:
        return _fresh(now, tz)
    if not isinstance(row, Mapping):
        return None
    day, used = row.get("day"), row.get("used")
    if not isinstance(day, str) or not _is_int(used):
        return None
    if day != robot_day(now, tz):
        return _fresh(now, tz)
    return {"day": day, "used": used}


def _lines(row: Any) -> list[dict[str, Any]]:
    """The row's readable `lines`; [] when absent (a pre-477 row) or unreadable."""
    held = row.get("lines") if isinstance(row, Mapping) else None
    if not isinstance(held, list):
        return []
    return [dict(line) for line in held
            if isinstance(line, Mapping) and _is_num(line.get("at"))]


def line_pressure(line: Mapping[str, Any], *, now: float) -> float:
    """One line's part of the pressure at `now`. BRIEF 477.

    `W_SAID * 0.5 ** (age / SAID_HL_S)` while it is ignored; from its
    `answered_at` on, what was left then halves every `SAID_ANSWERED_HL_S`.
    Continuous in `now`, and the same at the instant of the answer.
    """
    answered = line.get("answered_at")
    return common_pressure(float(line["at"]), now=now, weight=W_SAID, half_life=SAID_HL_S,
                           answered_at=float(answered) if _is_num(answered) else None,
                           answered_half_life=SAID_ANSWERED_HL_S)


def pressure(row: Any, *, now: float) -> float:
    """BRIEF 477: the pressure of what it has said unprompted, at `now`.

    The sum of `line_pressure` over the row's lines; 0.0 for an absent row.
    This is the term `Gate.decide` adds to a spoken rung's bar.
    """
    return sum(line_pressure(line, now=now) for line in _lines(row))


def pressure_of(store: StoreLike, *, now: float) -> float:
    """`pressure` off the store; 0.0 when the row cannot be read. Never raises."""
    try:
        return pressure(_read(store), now=now)
    except Exception:  # noqa: BLE001 - a reading never costs a decision
        log.warning("reach_out: the pressure could not be read", exc_info=True)
        return 0.0


def _read(store: StoreLike) -> Any:
    """The bare row's decoded `json`, None when absent. Raises on a store fault."""
    row = store.get("state", STATE)
    return None if not row else row.get("json")


def load(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ) -> dict[str, Any] | None:
    """Today's `{day, used}` off the store; None when it cannot be read."""
    try:
        held = _read(store)
    except Exception:  # noqa: BLE001 - an unreadable row reads as corrupt
        log.warning("reach_out: the row could not be read", exc_info=True)
        return None
    return budget(held, now=now, tz=tz)


#: The one lock every spend, release and answer of this process takes, so
#: each read-modify-write of the row is one step and two lines spoken in the
#: same moment are both counted (brief 472; 477 keeps it for that alone).
_LOCK = threading.Lock()


def _write(store: StoreLike, counted: Mapping[str, Any], lines: list[dict[str, Any]],
           *, now: float) -> dict[str, Any]:
    kept = [line for line in lines if line_pressure(line, now=now) >= SAID_PRUNE]
    row = {"day": counted["day"], "used": int(counted["used"]), "lines": kept}
    store.set("state", STATE, {"json": row}, writer=WRITER)
    return row


def spend(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ,
          caller: str = "", ref: str = "") -> dict[str, Any] | None:
    """One unprompted line is about to be spoken: count it and add its pressure.

    BRIEF 477: NEVER A REFUSAL. Under `_LOCK` it reads the row, counts the
    line into today's `used` and appends `{at, ref, caller}` to `lines`, and
    returns `{"spent": True, day, used, at, ref}`. The words path
    (`perform._words`) calls it BEFORE the words run and `release`s it when
    the run says nothing. A corrupt row is replaced by today's count with this
    line in it. Never raises: a store fault returns None.
    """
    try:
        with _LOCK:
            held = _read(store)
            counted = budget(held, now=now, tz=tz) or _fresh(now, tz)
            counted["used"] = int(counted["used"]) + 1
            line = {"at": round(float(now), 3), "ref": str(ref or ""),
                    "caller": str(caller or "")}
            _write(store, counted, [*_lines(held), line], now=now)
            return {"spent": True, "day": counted["day"], "used": counted["used"],
                    "at": line["at"], "ref": line["ref"]}
    except Exception:  # noqa: BLE001 - the row never costs the remark
        log.warning("reach_out: the line could not be counted", exc_info=True)
        return None


def release(store: StoreLike, spent: Any, *, now: float, tz: str = DEFAULT_TZ) -> bool:
    """Give back a `spend` whose line was NOT spoken. Never raises.

    Its line leaves `lines` (it added no pressure: nothing was said), and
    `used` goes down by one on the robot-day it was taken, never below 0.
    """
    if not isinstance(spent, Mapping) or spent.get("spent") is not True:
        return False
    try:
        with _LOCK:
            held = _read(store)
            counted = budget(held, now=now, tz=tz)
            if counted is None:
                return False
            lines = _lines(held)
            mine = [i for i, line in enumerate(lines)
                    if line.get("at") == spent.get("at") and line.get("ref") == spent.get("ref")]
            if mine:
                del lines[mine[-1]]
            back = counted["day"] == spent.get("day") and int(counted["used"]) > 0
            if back:
                counted["used"] = int(counted["used"]) - 1
            if not (mine or back):
                return False
            _write(store, counted, lines, now=now)
            return True
    except Exception:  # noqa: BLE001 - the row never costs the remark
        log.warning("reach_out: the unspoken line could not be released", exc_info=True)
        return False


def answered(store: StoreLike, *, ref: str, at: float, tz: str = DEFAULT_TZ) -> bool:
    """BRIEF 477: he took up the line `ref` at `at`: its pressure falls faster.

    Stamps `answered_at` on the newest unanswered line with that `ref` spoken
    at or before `at` (`last_bid.take_up_run`, the one reading of a take-up).
    Returns whether a line was stamped. Never raises.
    """
    if not ref:
        return False
    try:
        with _LOCK:
            held = _read(store)
            lines = _lines(held)
            mine = [i for i, line in enumerate(lines)
                    if line.get("ref") == ref and float(line["at"]) <= float(at)
                    and not _is_num(line.get("answered_at"))]
            if not mine:
                return False
            lines[mine[-1]]["answered_at"] = round(float(at), 3)
            counted = budget(held, now=at, tz=tz) or _fresh(at, tz)
            _write(store, counted, lines, now=at)
            return True
    except Exception:  # noqa: BLE001 - the stamp never costs the turn
        log.warning("reach_out: the answer could not be stamped", exc_info=True)
        return False


def unanswered(store: StoreLike, *, ref: str, at: float, tz: str = DEFAULT_TZ,
               now: float | None = None) -> bool:
    """BRIEF 738 (4): a take-up withdrawn (his premise-denial, judged after
    the take-up was stamped): the line `ref` stamped answered at `at` is
    unstamped, so its pressure decays as an ignored line's again. Returns
    whether a line was unstamped. Never raises. BRIEF 763 (9): `now` is the
    clock the row is counted and written at (default `at`); a repair passes
    it, so a stamp from an earlier day never resets today's count."""
    if not ref:
        return False
    try:
        with _LOCK:
            held = _read(store)
            lines = _lines(held)
            mine = [i for i, line in enumerate(lines) if line.get("ref") == ref
                    and _is_num(line.get("answered_at"))
                    and abs(float(line["answered_at"]) - float(at)) < 0.01]
            if not mine:
                return False
            lines[mine[-1]].pop("answered_at", None)
            clock = float(at if now is None else now)
            counted = budget(held, now=clock, tz=tz) or _fresh(clock, tz)
            _write(store, counted, lines, now=clock)
            return True
    except Exception:  # noqa: BLE001 - the stamp never costs the turn
        log.warning("reach_out: the answer could not be unstamped", exc_info=True)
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
    own = rows.get(STATE)
    readable = own is None or (isinstance(own, Mapping)
                               and budget(own, now=now, tz=tz) is not None)
    return {
        "present": present(rows.get(ROOM_KEY), now=now, fresh_s=room_fresh_s),
        "bright": bright(rows.get(MOOD_KEY)),
        "not_told_silent": not told_silent(rows.get(ROUTE_KEY), now=now),
        "not_quiet": not quiet_hours(now, tz=tz),
        "unpressed": readable and pressure(own, now=now) < HINT_PRESSURE,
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
    """`/health.mind.goals.reach_out`: today's count, the pressure and the hint."""
    try:
        own = _read(store)
    except Exception:  # noqa: BLE001 - read as corrupt: the hint fails closed
        own = "unreadable"
    rows = {STATE: own, MOOD_KEY: read_state(store, MOOD_KEY),
            ROUTE_KEY: read_state(store, ROUTE_KEY), ROOM_KEY: read_room(store)}
    held = conditions(rows, now=now, room_fresh_s=room_fresh_s, tz=tz)
    return {"budget": budget(own, now=now, tz=tz),
            "pressure": round(pressure(own, now=now), 4) if own != "unreadable" else None,
            "hint": all(held.values()), "conditions": held}


__all__ = ["CONDITIONS", "HINT_PRESSURE", "SAID_ANSWERED_HL_S", "SAID_HL_S", "SAID_PRUNE",
           "STATE", "SUFFIX", "WRITER", "W_SAID", "answered", "bright", "budget",
           "conditions", "health", "hint", "line_pressure", "load", "present", "pressure",
           "pressure_of", "release", "robot_day", "spend", "suffixed", "told_silent"]
