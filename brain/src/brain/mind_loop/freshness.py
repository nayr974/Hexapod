"""BRIEF 705: a row older than its writer's period is STALE, and says so.

`state.mind.appraisal` was last written 2026-10-10T06:57:55Z and was read for
seven weeks as the appraiser's word now (698's build took it for "the appraiser
has been unreachable"). A `state` row answers "what is it now" only while its
writer still runs; past the writer's own period it answers nothing, and the
reader is the one place that can say so. This is that saying, ONCE: each
consumer of the appraisal or the need puts `staleness(...)` beside the value
(`/health.mind`, the console's Feel page via `/api/overview`).

The periods are the writers' cadences, by their own constants:
`mind_appraise` and `mind_residents` (the need lane's writer) run every
`loop.TICK_S`, `mind_drives` every `loop.DRIVES_S`. They are spelled in
`loop.py`; this module imports nothing from it (loop imports this), so the
values are bound here from the same literals and held equal by the 705 test.
"""

from __future__ import annotations

from typing import Any

from mind.common import as_float, epoch

#: `loop.TICK_S`: `mind_appraise`, the writer of `state.mind.appraisal`.
APPRAISAL_PERIOD_S = 10
#: `loop.TICK_S`: `mind_residents` -> `residents.need_lane`, `state.mind.need_lane`.
NEED_LANE_PERIOD_S = 10
#: `loop.DRIVES_S`: `mind_drives` -> `residents.drives_tick`, `state.mind.drives`.
DRIVES_PERIOD_S = 600
#: BRIEF 706: the rhythm, aged by the END OF ITS NEWEST FOLDED DAY
#: (`mind.rhythm.knowledge`), not by its row's write. `rhythm_fold` runs in the
#: nightly window (`nightly.WINDOW_START`-`WINDOW_END`, 01:45-04:45 local) and
#: folds PAST days only (rule 160), so the window after day T folds T-1 at the
#: latest: the newest day it knows ends two days before the window closes. Two
#: days plus `WINDOW_END`, bound from the same literal and held equal by the 706
#: test; past it the fold missed a night.
RHYTHM_PERIOD_S = 2 * 86400 + 4 * 3600 + 45 * 60


def staleness(ts: Any, *, now: float, period_s: float) -> dict[str, Any]:
    """`{"age_s", "period_s", "stale"}` for a row stamped `ts` (epoch or ISO).

    `stale` is True once the row is older than its writer's period, False
    inside it, and None with `age_s` None when there is no stamp at all -- an
    ABSENT row is not a fresh one and not a stale one, and the caller says why.
    """
    at = epoch(ts)
    if at is None:
        return {"age_s": None, "period_s": float(period_s), "stale": None}
    age = as_float(now) - at
    return {"age_s": round(age, 1), "period_s": float(period_s),
            "stale": bool(age > float(period_s))}


def rhythm_marks(baseline: Any, *, now: float) -> dict[str, Any]:
    """BRIEF 706: the rhythm's age and sample count, ONCE for both surfaces.

    `staleness` over the newest folded day's end, plus `days_folded`, `samples`
    (the newest day's) and `newest_day`. An empty baseline has no age: `stale`
    and `age_s` None, `days_folded` 0, and the caller says why."""
    from mind import rhythm

    known = rhythm.knowledge(baseline if isinstance(baseline, dict) else None)
    return {**staleness(known["newest_end"], now=now, period_s=RHYTHM_PERIOD_S),
            "days_folded": known["days_folded"], "samples": known["samples"],
            "newest_day": known["newest_day"]}


__all__ = ["APPRAISAL_PERIOD_S", "DRIVES_PERIOD_S", "NEED_LANE_PERIOD_S", "RHYTHM_PERIOD_S",
           "rhythm_marks", "staleness"]
