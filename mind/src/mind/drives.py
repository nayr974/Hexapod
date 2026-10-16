"""Drives: three levels, no state of its own.

`docs/rules/mind-affect.md` section 3 (rules 97-106). The section's first line
is the design: "Owns no state. Pure reads of ..." -- so this module has
`tick(store, now)` only in the sense that it computes and returns; the levels
are snapshotted into `mind.mood`'s row "for display only" (`mood.py:853-861`)
and handed to the route as raw levels ("The route receives the raw levels, not
the discounted ones", `inner_voice.py:2793`).

Rule 97's docstring is the shape and its history: "There is NO 'rest' drive
(removed 2026-06-14, Ryan: 'restless drives action; I don't want a rest drive
that suppresses it')"; "`restless` was named `stimulation` until 2026-06-14".

Discrepancy 3 is honoured rather than papered over: `restless_level` reads
`last_engaged_at`, which is **mood state, not a ledger**, so "drives as pure
functions of the ledgers" is not quite true and the port must either give
`last_engaged_at` a mood-independent writer or accept that this one drive is a
function of mood. Here it is a *parameter*: `levels()` takes `last_engaged_at`
and `tick()` reads it from `state.mind.mood`, so the dependency is visible in
the signature instead of hidden in a file read.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .common import (
    DEFAULT_TZ,
    StoreLike,
    as_float,
    epoch,
    quiet_hours,
    ramp,
    read_state,
)

WRITER = "mind.drives"

#: Rule 97, `drives.py:150-154`: the three, none suppressing.
DRIVES = ("social", "restless", "competence")

#: Rule 98, `drives.py:35`: commit `a81f083` 2026-06-12, "Ryan: 15-min/4-h
#: cycles too slow"; spec 03 line 88: "was 240".
SOCIAL_FULL_MIN = 120.0
#: Rule 99, `drives.py:36-37`: "busy != neglecting ... ~4h absorbed silence ->
#: ~0.5" (commit `f0d578d` 2026-06-23, "Connection respects deep-focus").
SOCIAL_ABSENT_RATE = 0.5
SOCIAL_DEEPFOCUS_RATE = 0.25
SOCIAL_PRESENT_RATE = 1.0
#: Rule 100, `drives.py:93-114`: the walk's window, its lead-in and its cap.
SOCIAL_LOOKBACK_S = 12 * 3600.0
SOCIAL_LEAD_S = 660.0
SOCIAL_INTERVAL_CAP_MIN = 30.0
#: Rule 102, `drives.py:40-41`: "mirror mood.py's ramp" -- the same two numbers
#: as `mood.BORED_AFTER_MIN` / `mood.BORED_FULL_MIN`, shared as rule 102's port
#: note requires.
RESTLESS_AFTER_MIN = 75.0
RESTLESS_FULL_MIN = 210.0
#: **THE STIMULATION NEED IN THE SOCIAL GATE'S UNITS (task 202).**
#:
#: `restless_level` is 0 to 1 and design section 7's table -- which is what the
#: gate's `value` is denominated in -- prices an obligation at 30, a full
#: curiosity at 8 and a rhythm deviation at 6. Handing the gate a raw 0-to-1
#: level is the 139.1 fault exactly: curiosity passed `effective_salience`
#: straight through and NO curiosity could ever clear rung 2's cost of 3.0,
#: because the quantity was eight times too small for the table it was spent
#: in. A `mull` is priced at 11.0 (`moment.RUNG_COST`), so an unconverted need
#: could reach at most 1.0 against it and the whole faculty would be inert
#: behind a gate that looked as if it were deciding.
#:
#: **WHAT 16 MEANS, which is the point of choosing it.** At an idle, untargeted
#: want the gate's comparison reduces to `value + pressure > 11.0` (gain 0 with
#: no target, availability penalty 1, welcome 0.5 at the prior's mean -- driven,
#: not reasoned, in results 202). So:
#:
#:   * a FULLY starved need (restless 1.0) is worth 16.0 and clears rung 6 on
#:     its own, which is the brief's "a starved need at 15:00 clears the gate";
#:   * a HALF-starved one (0.5 -> 8.0) does NOT, and must accumulate pressure
#:     before it can -- which is RYAN-DECISIONS 83's "pressure up or down on
#:     needs" doing the work a counter used to do;
#:   * the crossing is at restless 0.6875, i.e. 167.8 minutes of quiet on the
#:     75-to-210-minute ramp above, with no pressure at all.
#:
#: **IT IS A STARTING VALUE AND MOVES AS A REVIEWED CHANGE**, like
#: `VALUE_PER_SALIENCE` and like the 11.0 cost it is read against -- never
#: trimmed by a tally, which would be a budget wearing a price's name.
VALUE_PER_RESTLESS = 16.0
#: **WHAT ONE PENDING EVENT ADDS TO THE SAME WANT** (task 202 step 1, "the
#: pressure each event adds: a conversation ending, a briefing arriving").
#:
#: Before 202 a conversation ending FIRED a pass outright, subject to five
#: doors. Under RYAN-DECISIONS 83 it raises a want instead, and it keeps
#: raising it for as long as it stays unthought-about: the inner life's cursor
#: holds an event ARMED until a pass considers it, so the term accumulates by
#: construction rather than by a counter.
#:
#: 8.0 is a full curiosity's worth, which is the comparison that sets it: an
#: event the robot has not thought about yet is worth about as much as its
#: loudest open question. What that means against rung 6's cost of 11.0:
#:
#:   * an ending alone, with the need fully discharged, is 8.0 and is HELD --
#:     it accrues pressure and clears about two and a half minutes later, by
#:     which time `moment.W_HIS_TURN`'s fade has also run out;
#:   * an ending plus a half-starved need (8.0 + 8.0) clears at once;
#:   * two pending events clear at once with no need at all.
#:
#: **IT IS A VALUE TERM AND NOT A CALL TO `Moment.press`**, which the brief
#: named. `press` integrates a TIME GAP at a fixed rate and takes no amount
#: (`candidates.press`, `moment.py:1018`), so an event bump through it would
#: mean inventing a synthetic gap -- a second spelling of the accumulation
#: that module exists to own. The gap-integral still runs underneath this on
#: every `cost` refusal; the two are different quantities and both are on the
#: decision row (`value` and `pressure`).
VALUE_PER_EVENT = 8.0
#: Rule 103, `drives.py:39`: "3->1.5 (Ryan: 3d under-eager)" (2026-06-23), and
#: "a MISSING growth ledger must not fake a mid need".
COMPETENCE_FULL_DAYS = 1.5
COMPETENCE_PURSUITS = 5
#: Rule 105, `drives.py:157-179`: "a daemon that's off overnight doesn't
#: over/under-count".
CHRONIC_DAYS = 7
CHRONIC_WEIGHT_CAP_S = 3600.0
CHRONIC_LAST_WEIGHT_S = 900.0

#: Section 3 tail (`inner_voice.py:1644, 1694-1700, 1731-1792`): the lane
#: election the orchestrator runs on top of these levels. Task 14 Part C owns
#: the election itself (it writes `need_lane`, `need_bands`, `need_routed`);
#: the constants live here because the levels do.
LANE_OF_DRIVE = {"social": "connection", "restless": "stimulation", "competence": "growth"}
LANE_ELECT_FLOOR = 0.30
LANE_HOLD_UNTIL = 0.25
LANE_STEAL_MARGIN = 0.15
LANE_DWELL_S = 300.0
DRIVE_ACT_COOLDOWN_S = 1800.0
BAND_HIGH_ON, BAND_HIGH_OFF = 0.7, 0.65


@dataclass(frozen=True)
class PresenceSample:
    """One row of what `presence_samples.jsonl` held (rule 100's reader).

    Re-derived as a `ledger` row with `source = "perception"`; the three fields
    are the ones `drives.py:99-113` reads. `deep_focus` missing "reads as full
    rate" -- rule 100, and the reason is that an old row cannot be assumed to
    have been absorbed silence.
    """

    ts: float
    present: bool | None
    deep_focus: bool | None = None
    camera_ok: bool | None = None


def social_rate(sample: PresenceSample) -> float:
    """Rule 99: the per-minute weight of the interval *after* this sample."""
    if not sample.present:
        return SOCIAL_ABSENT_RATE
    if sample.deep_focus:
        return SOCIAL_DEEPFOCUS_RATE
    return SOCIAL_PRESENT_RATE


def social_level(
    samples: Sequence[PresenceSample],
    now: float,
    *,
    last_exchange_ts: float = 0.0,
    tz: str = DEFAULT_TZ,
) -> float:
    """Rule 100, `drives.py:93-114`: connection debt since the last exchange.

    The walk starts at `max(last_exchange_ts, now - 12h)` and reads samples
    from `start - 660 s` so the state *entering* the window is known. Each
    interval is capped at thirty minutes -- a gap in the samples is not
    evidence of anything -- weighted by the **previous** sample's state, and
    counted only when that previous sample was outside quiet hours.
    """
    start = max(last_exchange_ts, now - SOCIAL_LOOKBACK_S)
    ordered = sorted(samples, key=lambda s: s.ts)
    acc = 0.0
    prev: PresenceSample | None = None
    for sample in ordered:
        if sample.ts < start - SOCIAL_LEAD_S:
            prev = sample
            continue
        if prev is not None:
            span = max(0.0, min(sample.ts, now) - max(prev.ts, start))
            minutes = min(span / 60.0, SOCIAL_INTERVAL_CAP_MIN)
            if minutes > 0 and not quiet_hours(prev.ts, tz=tz):
                acc += minutes * social_rate(prev)
        prev = sample
    if prev is not None and prev.ts < now:
        span = max(0.0, now - max(prev.ts, start))
        minutes = min(span / 60.0, SOCIAL_INTERVAL_CAP_MIN)
        if minutes > 0 and not quiet_hours(prev.ts, tz=tz):
            acc += minutes * social_rate(prev)
    return min(1.0, acc / SOCIAL_FULL_MIN)


def restless_level(last_engaged_at: float | None, now: float, *, tz: str = DEFAULT_TZ) -> float:
    """Rule 102, amended 2026-10-16 (task 201): the ramp, whatever the hour.

    **NO NIGHT CONDITION, AND NO DAMPER IN ITS PLACE.** Until 201 this returned
    0.0 inside quiet hours, which DESTROYED the quantity instead of opposing
    it -- the one gate in the mind that did. A need is a quantity and never a
    switch (`docs/architecture/personality.md` 5.2; RYAN-DECISIONS 83, "no hard
    counters or timers, only triggers and pressure up or down on needs"), so
    the night is held where a refusal belongs: in the gate, by `resting`, taken
    before the arithmetic. A subtraction here could not be that hold -- the
    level is clamped to [0, 1], so a subtraction d moves the mull's crossing to
    0.6875 + d (`VALUE_PER_RESTLESS` 16.0 against a cost of 11.0), a cliff
    whose location is d and a hard door at d >= 0.3125, which is not a
    gradient. The slower night ramp -- the same damper on the time axis -- is
    RYAN-DECISIONS 86 and sits with Ryan unruled, so it is not here either.

    **THE NO-ANCHOR CASE KEEPS ITS BRANCH.** No engagement ever recorded is a
    different fact from night, and 0.0 is the honest answer to it: there is no
    interval to ramp over, not a short one.

    `tz` stays in the signature and is now unread here: `levels()` passes one
    `tz` to all three drives and `social_level` still reads quiet hours (rule
    99's own night rule, untouched). So does `mood.bored_frustration`, over its
    own `BORED_NIGHT_FROM/TO` 21..6 (rule 36, untouched) -- which means rule
    102's "mirror mood.py's ramp" now refers to the two CONSTANTS and not to
    the night behaviour. The two were never the same window (23..8 against
    21..6); after 201 they are not the same mechanism either.
    """
    if last_engaged_at is None:
        return 0.0
    return ramp((now - last_engaged_at) / 60.0, RESTLESS_AFTER_MIN, RESTLESS_FULL_MIN)


def competence_level(timestamps: Iterable[float | None], now: float) -> float:
    """Rule 103: days since the newest growth timestamp, over 1.5 days.

    "a MISSING growth ledger must not fake a mid need": with no timestamp at
    all the level is 0, not 0.5 (spec 03 line 94's recorded fix).
    """
    stamps = [t for t in timestamps if t is not None]
    if not stamps:
        return 0.0
    days = max(0.0, (now - max(stamps)) / 86400.0)
    return min(1.0, days / COMPETENCE_FULL_DAYS)


def levels(
    now: float,
    *,
    samples: Sequence[PresenceSample] = (),
    last_exchange_ts: float = 0.0,
    last_engaged_at: float | None = None,
    growth_timestamps: Iterable[float | None] = (),
    tz: str = DEFAULT_TZ,
) -> dict[str, float]:
    """The three levels, as pure functions of what was passed in."""
    return {
        "social": social_level(samples, now, last_exchange_ts=last_exchange_ts, tz=tz),
        "restless": restless_level(last_engaged_at, now, tz=tz),
        "competence": competence_level(growth_timestamps, now),
    }


def chronic(
    rows: Sequence[Mapping[str, Any]], now: float, *, days: int = CHRONIC_DAYS
) -> dict[str, float]:
    """Rule 105: the time-weighted mean of each level over the history rows.

    Weight is the interval to the next row capped at an hour, and the last row
    is worth fifteen minutes: "a daemon that's off overnight doesn't
    over/under-count". The rows are `ledger` rows with `source = "mood"` and
    `event = "mood_history"` (rule 71 re-derived).
    """
    window = now - days * 86400.0
    points: list[tuple[float, Mapping[str, Any]]] = []
    for row in rows:
        ts = epoch(row.get("ts"))
        if ts is None or ts < window:
            continue
        points.append((ts, row.get("drives") or {}))
    points.sort(key=lambda p: p[0])
    if not points:
        return dict.fromkeys(DRIVES, 0.0)
    totals = dict.fromkeys(DRIVES, 0.0)
    weight_total = 0.0
    for index, (ts, drives) in enumerate(points):
        if index + 1 < len(points):
            weight = min(points[index + 1][0] - ts, CHRONIC_WEIGHT_CAP_S)
        else:
            weight = CHRONIC_LAST_WEIGHT_S
        weight = max(0.0, weight)
        weight_total += weight
        for name in DRIVES:
            totals[name] += weight * as_float(drives.get(name))
    if weight_total <= 0:
        return dict.fromkeys(DRIVES, 0.0)
    return {name: totals[name] / weight_total for name in DRIVES}


# ------------------------------------------------------------------ readers


def read_presence_samples(
    store: StoreLike, now: float, *, limit: int = 2000
) -> list[PresenceSample]:
    """`presence_samples.jsonl` re-derived: `ledger` rows, `source = "perception"`.

    Absent until Phase 4, which is why an empty list is a valid answer and not
    an error: with no samples the social walk accumulates nothing and the
    social level is 0.
    """
    try:
        rows = store.query("ledger", where={"source": "perception"}, order="id desc", limit=limit)
    except Exception:  # noqa: BLE001
        return []
    out: list[PresenceSample] = []
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, dict):
            continue
        ts = epoch(payload.get("ts")) or epoch(row.get("ts"))
        if ts is None or ts > now:
            continue
        if "present" not in payload:
            continue
        out.append(
            PresenceSample(
                ts=ts,
                present=bool(payload.get("present")),
                deep_focus=payload.get("deep_focus"),
                camera_ok=payload.get("camera_ok"),
            )
        )
    out.sort(key=lambda s: s.ts)
    return out


def read_last_exchange_ts(store: StoreLike) -> float:
    """Rule 101 re-derived: the newest `turns` row, in place of the JSONL tail."""
    try:
        rows = store.query("turns", order="id desc", limit=1)
    except Exception:  # noqa: BLE001
        return 0.0
    if not rows:
        return 0.0
    return epoch(rows[0].get("ts")) or 0.0


def read_history(store: StoreLike, now: float, *, days: int = CHRONIC_DAYS, limit: int = 5000):
    """The mood history rows `chronic` reads (rule 71 as `ledger` rows)."""
    del now, days
    try:
        rows = store.query("ledger", where={"source": "mood"}, order="id desc", limit=limit)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for row in rows:
        payload = row.get("json")
        if isinstance(payload, dict) and payload.get("event") == "mood_history":
            out.append(payload)
    return out


def tick(store: StoreLike, now: float, *, tz: str = DEFAULT_TZ) -> dict[str, float]:
    """Compute the three levels from the store. Writes nothing: rule 97's engine
    owns no state, and the snapshot into `mind.mood` is the mood tick's write.
    """
    mood_state = read_state(store, "mind.mood") or {}
    return levels(
        now,
        samples=read_presence_samples(store, now),
        last_exchange_ts=read_last_exchange_ts(store),
        last_engaged_at=epoch(mood_state.get("last_engaged_at")),
        growth_timestamps=(),  # curiosities and goals are task 15's faculties
        tz=tz,
    )
