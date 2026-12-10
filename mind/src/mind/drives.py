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
    HIS_SOURCES,
    TURN_ROLE_HIS,
    StoreLike,
    as_float,
    circadian_effective_minutes,
    epoch,
    is_his_words,
    iso,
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


def _interval_minutes(
    at: float, span_s: float, *, tz: str, circadian: bool
) -> float:
    """The minutes one presence interval is worth to the connection need.

    **THE KNOB IS THE WHOLE OF THE DIFFERENCE** (task 212). Off, this is the
    interval in minutes and `social_level` keeps its quiet-hours branch, which
    is today's robot byte for byte. On, the interval is weighted by `1 / mult`
    at each instant -- the same gradient the stimulation need uses -- and the
    quiet-hours branch is not consulted at all.

    The thirty-minute cap stays on the REAL span and is applied by the caller
    before this is reached, because the cap means "a gap in the samples is not
    evidence of anything" and that is a statement about wall time; the damper
    then divides the time that was actually credited.
    """
    if span_s <= 0:
        return 0.0
    if not circadian:
        return span_s / 60.0
    return circadian_effective_minutes(at, at + span_s, tz=tz)


def social_level(
    samples: Sequence[PresenceSample],
    now: float,
    *,
    last_exchange_ts: float = 0.0,
    tz: str = DEFAULT_TZ,
    circadian: bool = False,
) -> float:
    """Rule 100, `drives.py:93-114`: connection debt since the last exchange.

    The walk starts at `max(last_exchange_ts, now - 12h)` and reads samples
    from `start - 660 s` so the state *entering* the window is known. Each
    interval is capped at thirty minutes -- a gap in the samples is not
    evidence of anything -- and weighted by the **previous** sample's state.

    **THE NIGHT, AMENDED 2026-10-17 (TASK 212, RYAN-DECISIONS 86, verbatim "I
    think we should slow them at night").** Until 212 an interval whose
    previous sample fell inside quiet hours (23..8) was counted as ZERO: a
    hard switch, the last one left in the mind after 201 took the same switch
    out of `restless_level`. A need is a quantity and never a switch
    (`docs/architecture/personality.md` 5.2; RYAN-DECISIONS 83, "no hard
    counters or timers, only triggers and pressure up or down on needs"), and
    **you cannot slow something that is already zero** -- zero divided by any
    multiplier is zero -- so the only implementation of 86 for this need is to
    replace the zeroing with the same `1 / mult` weighting the stimulation
    need now uses. That is the owning worker's decision, recorded in
    `docs/results/212-...` with this reason.

    **IT CHANGES THE CONNECTION NEED'S VALUES MATERIALLY AND IS NOT COSMETIC.**
    Today the level is flat at whatever it reached by 23:00 and accrues nothing
    until 08:00; after 212 (knob on) it accrues all night at a quarter rate
    through the 4x plateau. A night alone that used to read 0 debt now reads
    some.

    **THE KNOB IS THE WAY BACK AND IT IS EXACT.** With `circadian` false this
    function is today's arithmetic including the quiet-hours zeroing, line for
    line: brief 212's own words are "off, the curve is 1x and the needs grow as
    today", and 1x weighting would NOT be today (it would count the night in
    full, which is a third behaviour nobody designed). So the branch below is
    on the knob and not on the multiplier.
    """
    start = max(last_exchange_ts, now - SOCIAL_LOOKBACK_S)
    cap_s = SOCIAL_INTERVAL_CAP_MIN * 60.0
    ordered = sorted(samples, key=lambda s: s.ts)
    acc = 0.0
    prev: PresenceSample | None = None
    for sample in ordered:
        if sample.ts < start - SOCIAL_LEAD_S:
            prev = sample
            continue
        if prev is not None:
            at = max(prev.ts, start)
            span = min(max(0.0, min(sample.ts, now) - at), cap_s)
            if span > 0 and (circadian or not quiet_hours(prev.ts, tz=tz)):
                acc += _interval_minutes(
                    at, span, tz=tz, circadian=circadian
                ) * social_rate(prev)
        prev = sample
    if prev is not None and prev.ts < now:
        at = max(prev.ts, start)
        span = min(max(0.0, now - at), cap_s)
        if span > 0 and (circadian or not quiet_hours(prev.ts, tz=tz)):
            acc += _interval_minutes(
                at, span, tz=tz, circadian=circadian
            ) * social_rate(prev)
    return min(1.0, acc / SOCIAL_FULL_MIN)


def restless_level(
    last_engaged_at: float | None,
    now: float,
    *,
    tz: str = DEFAULT_TZ,
    circadian: bool = False,
) -> float:
    """Rule 102: the ramp over the time since engagement, slower at night.

    **NO NIGHT CONDITION AND NO SUBTRACTION** (task 201, 2026-10-16). Until
    201 this returned 0.0 inside quiet hours, which DESTROYED the quantity
    instead of opposing it -- the one gate in the mind that did. A need is a
    quantity and never a switch (`docs/architecture/personality.md` 5.2;
    RYAN-DECISIONS 83, "no hard counters or timers, only triggers and pressure
    up or down on needs"). A subtraction could not be the night either -- the
    level is clamped to [0, 1], so a subtraction d moves the mull's crossing to
    0.6875 + d (`VALUE_PER_RESTLESS` 16.0 against a cost of 11.0), a cliff
    whose location is d and a hard door at d >= 0.3125, which is not a
    gradient.

    **THE DAMPER IS ON THE TIME AXIS AND RYAN RULED IT: RYAN-DECISIONS 86,
    2026-10-17 00:52Z, verbatim "I think we should slow them at night" (task
    212).** The sentence that stood here until 212 said the slower night ramp
    "sits with Ryan unruled, so it is not here either", which a later reader
    could cite as evidence the lever had been deliberately left out. It had
    not; it was owed. With `circadian` on, the ramp's input is
    `integral dt / mult(t)` from the anchor to `now` on the robot's local hour
    (`common.circadian_effective_minutes`), over the ONE night curve the rest
    scalar's circadian energy reads (`common.REST_CIRCADIAN_CURVE`, moved
    there by 212 so there is one owner). An hour of 4 a.m. is worth fifteen
    minutes of want.

    **`elapsed / mult(now)` WOULD MAKE THE NEED FALL**, which is the thing the
    paragraph above rules out in another costume. Brief 212 forbade it as a
    cliff and that arithmetic does not reproduce -- the curve rises linearly
    from 21:00, so the pointwise form is continuous (corrected at
    `common.circadian_effective_minutes`, measured 2026-10-17). What it really
    does is SHRINK the need as the evening deepens: anchored at 17:00 it reads
    1.0000 at 21:00 and 0.3333 at 01:00, because the growing divisor is applied
    to the whole elapsed span and re-rates time already lived. The damper
    belongs INSIDE the integral, where an instant can only ever be discounted
    at the rate in force while it was being lived.

    **THE KNOB IS EXACT IN BOTH POSITIONS.** `circadian` false is
    `(now - anchor) / 60`, which is 201's arithmetic unchanged, and the
    multiplier is 1.0 all day anyway so the day arm is the same number either
    way. The default is False so the way back is the code default; the live
    value is `BRAIN_REST_CIRCADIAN`, threaded in as a parameter from the
    brain's caller because `mind` must not read the brain's env.

    **THE NO-ANCHOR CASE KEEPS ITS BRANCH.** No engagement ever recorded is a
    different fact from night, and 0.0 is the honest answer to it: there is no
    interval to ramp over, not a short one. It is checked BEFORE the integral,
    so a missing anchor can never be walked from.

    `tz` was unread here between 201 and 212 and is read again now -- by the
    curve, on local hour, not by a window. `social_level` keeps rule 99's own
    night rule on the knob's off path and `mood.bored_frustration` keeps its
    `BORED_NIGHT_FROM/TO` 21..6 (rule 36, untouched), so rule 102's "mirror
    mood.py's ramp" still refers to the two CONSTANTS and not to the night
    behaviour.
    """
    if last_engaged_at is None:
        return 0.0
    if circadian:
        #: `cap_minutes` is EXACT here, not an approximation: `ramp` is 1.0 for
        #: every input at or above `RESTLESS_FULL_MIN`, so the walk may stop
        #: the moment it has accrued that much. It is what bounds the work for
        #: an anchor days old.
        minutes = circadian_effective_minutes(
            last_engaged_at, now, tz=tz, cap_minutes=RESTLESS_FULL_MIN
        )
    else:
        minutes = (now - last_engaged_at) / 60.0
    return ramp(minutes, RESTLESS_AFTER_MIN, RESTLESS_FULL_MIN)


def competence_level(timestamps: Iterable[float | None], now: float) -> float:
    """Rule 103: days since the newest growth timestamp, over 1.5 days.

    "a MISSING growth ledger must not fake a mid need": with no timestamp at
    all the level is 0, not 0.5 (spec 03 line 94's recorded fix).

    **NO NIGHT CURVE HERE, DELIBERATELY** (task 212, and the brief says so):
    growth is DAYS-SCALED over 1.5 days, so every one of its ramps contains
    whole nights and whole days in a ratio the curve would barely move -- a
    damper on a quantity whose unit is a day expresses nothing about whether
    the house is asleep, and dividing it would make the growth need a function
    of what time of day it is sampled at.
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
    circadian: bool = False,
) -> dict[str, float]:
    """The three levels, as pure functions of what was passed in.

    `circadian` is `BRAIN_REST_CIRCADIAN`'s live state, threaded in as a
    PARAMETER exactly as `tz` is: `mind` declares `dependencies = []` and must
    never read the brain's environment, so the knob arrives from the brain's
    caller (`residents.drives_tick` <- `MindLoop.tick_drives` <-
    `MindConfig.rest_circadian`) or it does not arrive at all. Default False,
    so the code default is the way back (task 212).
    """
    return {
        "social": social_level(
            samples, now, last_exchange_ts=last_exchange_ts, tz=tz, circadian=circadian
        ),
        "restless": restless_level(last_engaged_at, now, tz=tz, circadian=circadian),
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


#: **BRIEF 705: THE CONNECTION NEED'S INPUT, WHICH NOTHING WROTE.** This
#: reader walked the newest 2000 `perception` rows for a `present` key, and
#: on gx10-1 no row of 2,857,410 since 2026-09-11 carried one (bench/705/05):
#: perception writes the room as a `state` row, never as a sample, so the
#: connection level read 0.0 on every mood-history row (1,348 over 14 days).
#: The writer is `brain.mind_loop.residents.sample_presence`, on the residents'
#: ten-second tick, from the one presence verdict the brain already keeps
#: (`present_now` over `state.room_now`); it writes under `source =
#: "perception"` as `mind_presence`'s delivery rows do. ONE SPELLING, here:
#: the writer imports these, and the read is BY EVENT on the
#: `ledger_source_event_id` index -- the newest 2000 perception rows on that
#: box span fifty minutes of object and SEV rows, so a row-count window would
#: find no sample however many were written.
PRESENCE_SAMPLE_EVENT = "presence_sample"
PRESENCE_SAMPLE_PRESENT = "present"
PRESENCE_SAMPLE_SOURCE = "perception"
#: One row per change of presence and at least one a minute: 12 h + the lead
#: is at most ~730 rows unchanged, so 2000 covers the walk with room for flips.
PRESENCE_READ_LIMIT = 2000


def read_presence_samples(
    store: StoreLike, now: float, *, limit: int = PRESENCE_READ_LIMIT
) -> list[PresenceSample]:
    """`presence_samples.jsonl` re-derived: `ledger` rows, `source = "perception"`,
    `event = PRESENCE_SAMPLE_EVENT` (brief 705).

    An empty list is a valid answer and not an error: with no samples the
    social walk accumulates nothing and the social level is 0 -- which is why
    `presence_sources` puts the count beside the level.
    """
    try:
        rows = store.query("ledger", where={"source": PRESENCE_SAMPLE_SOURCE,
                                            "event": PRESENCE_SAMPLE_EVENT},
                           order="id desc", limit=limit)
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
        if PRESENCE_SAMPLE_PRESENT not in payload:
            continue
        out.append(
            PresenceSample(
                ts=ts,
                present=bool(payload.get(PRESENCE_SAMPLE_PRESENT)),
                deep_focus=payload.get("deep_focus"),
                camera_ok=payload.get("camera_ok"),
            )
        )
    out.sort(key=lambda s: s.ts)
    return out


@dataclass(frozen=True)
class GrowthSources:
    """What the growth need was READ FROM, beside the stamps it was read as.

    **TASK 338. THE NEED HAD NO LEDGER UNTIL THIS EXISTED.** `tick` below
    handed `levels` `growth_timestamps=()` with the comment "curiosities and
    goals are task 15's faculties", so `competence_level` took its
    missing-ledger branch on every tick the robot has ever run and "the most
    starved need colours which candidates win" has never had a growth reading
    to colour with. Both faculties are now built: 6.1's goals stamp
    `last_progressed` on every real step (`mind/goals.py:572, :602`) and a
    resolved curiosity stamps `resolved_at` (`mind/curiosity.py:463`,
    `brain/mind_loop/inner_life.py:1324`).

    **THE TWO COUNTS ARE THE POINT AND NOT DECORATION.** `competence_level`'s
    rule 103 is "a MISSING growth ledger must not fake a mid need", so an empty
    read and a robot that genuinely progressed nothing BOTH read 0.0 at the
    level -- the same collapse 335 had to publish an `enabled` flag for. The
    counts are the denominator that separates them: `{goals: 0, curiosities: 0,
    newest_at: None}` is an EMPTY read (the missing-ledger branch, and the level
    is 0 by rule and not by measurement), and any non-zero count is a reading.
    They count what CONTRIBUTED a stamp, not what exists: a goals row holding
    five goals none of which was ever progressed contributes nothing and says
    so, because the ledger the need reads is the stamps and not the rows.

    `newest_at` is ISO on the row (`as_row`) and epoch seconds here, which is
    `common.epoch`/`common.iso`'s line and the one place this module crosses it.
    """

    timestamps: tuple[float, ...] = ()
    goals: int = 0
    curiosities: int = 0
    newest_at: float | None = None

    def as_row(self) -> dict[str, Any]:
        """The trio `state.mind.drives`, the `mood_history` row and
        `/health.mind.drives` all publish, spelled ONCE here.

        Three readers of one quantity, so the dict is built by its owner --
        three literals would be three spellings of it, which is how two of
        them come to disagree.
        """
        return {
            "goals": self.goals,
            "curiosities": self.curiosities,
            "newest_at": None if self.newest_at is None else iso(self.newest_at),
        }


def read_growth(store: StoreLike, *, legacy: bool = False) -> GrowthSources:
    """The growth ledger: every goal's progress stamp and the newest resolution.

    TASK 338, and ONE READ PER SOURCE per tick: `residents.drives_tick` calls
    this once and hands the result to `tick` below, so the levels, the durable
    row and the history row are all one reading of one instant rather than
    three reads of a moving store.

    **EVERY GOAL ON THE ROW, WITH NO STATUS FILTER**, which is the brief's
    "active, paused and done alike, because progress is progress": a goal that
    was finished was still worked on, and the day it was worked on is the day
    the need is counting from. `done` and `abandoned` goals do not stay in
    `goals[]` -- `goals.archive_closed` moves them to `archived[]` -- so both
    members are read, and `abandoned` is not filtered out either. Numerically
    it cannot matter: a goal is abandoned only after 45 days untouched
    (`goals.ABANDON_AFTER_D`), so its stamp can be the newest only when every
    other stamp is older still, and `COMPETENCE_FULL_DAYS` is 1.5 -- the level
    is already at its ceiling either way. It is left in because filtering it
    would be a status filter arguing against the sentence above.

    **THE CURIOSITY SIDE CONTRIBUTES ITS NEWEST STAMP AND NOTHING ELSE**, which
    is what the brief asked for and is max-equivalent: `competence_level` reads
    `max(stamps)`, so the other 45 resolutions cannot move the level and the
    tuple stays small. The COUNT still carries all of them, because the count's
    job is to say whether the read was empty.

    A LOCAL IMPORT of `mind.goals`, for `mood._focus_goal`'s reason: `mind.goals`
    imports `mind.agenda` which imports `mind.cooling`, and a module-level edge
    from the drives engine onto that chain would make the three levels depend on
    the agenda's imports to tick. `mind.residents` imports only `mind.common`,
    so its import is cheap, but it is taken in the same place for one shape.

    **NEVER RAISES, AND WITH NO `try` OF ITS OWN -- WHICH IS A DELETION AND NOT
    AN OMISSION.** The first cut wrapped each read in `except Exception`, and
    338's mutation sweep could find NO arm that entered either clause: every
    reader below is already total. `goals.load` is documented "The row, with
    every key present. Never raises" and COERCES both members to lists, so a
    row holding `"not a list"`, a bare string, a number or a list of integers
    all come back as empty lists (probed, all six forms); `isinstance(goal,
    Mapping)` drops a non-row entry; `residents.read_curiosities` logs and
    returns `[]` on a failed query and yields only dict payloads; and
    `common.epoch` returns `None` for anything it cannot parse, including a
    nested object. An `except` nothing can enter is a guard that only LOOKS
    like one -- it would make the next reader believe this function had been
    hardened against a failure mode that does not exist -- so it is gone and
    the reason the function cannot raise is written down instead. The stamp
    MUST keep going through `epoch`: `float()` on a nested object is the one
    way to make this function raise, and
    `test_an_unreadable_goals_row_reads_as_an_empty_ledger_and_never_raises`
    is the arm.
    """
    from . import goals as goals_engine
    from .residents import read_stamped_curiosities

    row = goals_engine.load(store)
    goal_stamps: list[float] = []
    for member in (goals_engine.ITEMS_MEMBER, goals_engine.ARCHIVE_MEMBER):
        for goal in row.get(member) or []:
            if not isinstance(goal, Mapping):
                continue
            at = epoch(goal.get("last_progressed"))
            if at is not None:
                goal_stamps.append(at)

    resolutions: list[float] = []
    #: BRIEF 648: the rows that carry the stamp, not the whole ledger.
    for _key, payload in read_stamped_curiosities(store):
        at = epoch(payload.get("resolved_at"))
        if at is not None:
            resolutions.append(at)

    #: BRIEF 919 (2): once an act has eased growth by its share, the goals'
    #: side of the need is the mood row's anchor (`mood.GROWTH_AT_FIELD`),
    #: not the newest `last_progressed` -- a step stamps its goal at `now`,
    #: and reading that stamp sent the need to zero on every step. The count
    #: still says what contributed a stamp. `legacy` is the pre-919 read, the
    #: one `mood.relieve` seeds the anchor from.
    side = goal_stamps
    if not legacy:
        from .mood import GROWTH_AT_FIELD
        from .mood import STATE as MOOD_STATE

        anchor = epoch((read_state(store, MOOD_STATE) or {}).get(GROWTH_AT_FIELD))
        if anchor is not None:
            side = [anchor]
    stamps = (*side, *([max(resolutions)] if resolutions else []))
    return GrowthSources(
        timestamps=stamps,
        goals=len(goal_stamps),
        curiosities=len(resolutions),
        newest_at=max(stamps) if stamps else None,
    )


def presence_sources(samples: Sequence[PresenceSample]) -> dict[str, Any]:
    """BRIEF 705: what the connection need was read from, `GrowthSources`' rule.

    `{"samples": 0, "newest_at": None}` is an EMPTY read and the level is 0 by
    absence, not by measurement; any count is a reading. On the drives row and
    `/health.mind.drives`, spelled once here.
    """
    newest = max((s.ts for s in samples), default=None)
    return {"samples": len(samples), "newest_at": None if newest is None else iso(newest)}


#: His turns are few among the rows: 296 of 1,683 on gx10-1 over 2026-11-28/29
#: (bench/705/06). The read asks for his role and channels at the query and
#: drops a superseded row after it, so a short window is enough.
EXCHANGE_READ_LIMIT = 8


def read_last_exchange_ts(store: StoreLike) -> float:
    """Rule 101 re-derived: the newest row of HIS words (`common.is_his_words`).

    **BRIEF 705: IT WAS THE NEWEST `turns` ROW OF ANY KIND**, so the robot's own
    inner-life turns (233 over two days on gx10-1), overheard speech (555), its
    social bids and its replies each restarted the walk as if he had spoken,
    and the connection need was discharged by the robot talking to itself. An
    exchange is his voice or web line, not a line he talked past.
    """
    try:
        rows = store.query("turns", where={"role": TURN_ROLE_HIS, "source": list(HIS_SOURCES)},
                           order="id desc", limit=EXCHANGE_READ_LIMIT)
    except Exception:  # noqa: BLE001
        return 0.0
    for row in rows:
        if is_his_words(row):
            return epoch(row.get("ts")) or 0.0
    return 0.0


def read_history(store: StoreLike, now: float, *, days: int = CHRONIC_DAYS, limit: int = 5000):
    """The mood history rows `chronic` reads (rule 71 as `ledger` rows)."""
    del now, days
    try:
        #: BRIEF 847: by its event, as the presence samples are read: the
        #: mood's ledger now also carries a `mood.move` row per push, and a
        #: limit counted over every mood row would shrink the window.
        rows = store.query("ledger", where={"source": "mood", "event": "mood_history"},
                           order="id desc", limit=limit)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for row in rows:
        payload = row.get("json")
        if isinstance(payload, dict) and payload.get("event") == "mood_history":
            out.append(payload)
    return out


def tick(
    store: StoreLike,
    now: float,
    *,
    tz: str = DEFAULT_TZ,
    circadian: bool = False,
    growth: GrowthSources | None = None,
    samples: Sequence[PresenceSample] | None = None,
) -> dict[str, float]:
    """Compute the three levels from the store. Writes nothing: rule 97's engine
    owns no state, and the snapshot into `mind.mood` is the mood tick's write.

    **WRITES NOTHING, WHICH IS WHY TASK 212'S ROW FIELD IS NOT HERE.** Brief
    212 named this function as the likely writer of the drives row; it is not a
    writer at all. The durable row is `residents.drives_tick`'s
    `state.mind.drives`, and the multiplier the levels grew under is put on
    that row AND on the append-only `mood_history` ledger row (which already
    carries the levels), because a `state` row keeps no history and a night's
    series cannot be read from one.
    """
    #: **TASK 338: THE GROWTH LEDGER ARRIVES AS A PARAMETER, read ONCE A TICK
    #: by the caller that also publishes its counts.** `residents.drives_tick`
    #: needs `GrowthSources.as_row()` for `state.mind.drives` as well as the
    #: stamps for the levels, and a second `read_growth` there would be two
    #: reads of one quantity at two instants -- the two-spellings fault with a
    #: clock in it. `None` reads the store here, so a caller of this function
    #: alone (a bench arm, a test) gets a real reading rather than silently
    #: falling back to the empty tuple that was this line until 338.
    if growth is None:
        growth = read_growth(store)
    mood_state = read_state(store, "mind.mood") or {}
    last_exchange = read_last_exchange_ts(store)
    out = levels(
        now,
        #: BRIEF 705: the caller's one read, as `growth` is, so the count on
        #: the row (`presence_sources`) is of the samples the level was walked from.
        samples=read_presence_samples(store, now) if samples is None else samples,
        last_exchange_ts=last_exchange,
        last_engaged_at=epoch(mood_state.get("last_engaged_at")),
        growth_timestamps=growth.timestamps,
        tz=tz,
        circadian=circadian,
    )
    #: BRIEF 919 (3): absorbing solo work eases connection by its share while
    #: the ease lasts and never clears it (`mood.CONNECTION_EASE_CAP`); only
    #: his exchange does, by starting the walk again.
    from .mood import connection_eased

    eased = connection_eased(mood_state, now, last_exchange)
    if eased > 0.0:
        out["social"] = round(out["social"] * (1.0 - eased), 6)
    return out
