"""Rhythm: what a day here usually looks like, and the null that scores it.

`docs/rules/mind-affect.md` section 6 (rules 149-164). Two halves:

* the **baseline**: day cells folded by EWMA into coarse `wkdy|wknd:hour`
  buckets with class means, shrunk toward the class by a pseudo-count (rules
  149-153). The fine `dow:half-hour` path is dropped, as rule 151's and rule
  154's port notes say.
* the **null**: the fixed-probability forecaster that task 15's `predict`
  scores its Brier against (rule 162). `REWRITE-PLAN.md` 6.4 as corrected:
  "The rhythm null that predict's Brier gate scores against is partly a
  constant in the default branch; the port defines the null explicitly."

Discrepancy 6 is that defect, in full: in the default coarse branch
`_expected_coarse` never returns `heard_per_hr`, so the null's `exchange`
probability is the constant 0.25, and in the fine branch heard is not folded
unless a knob is on, making it 0.05. **The port fixes it by folding `heard` in
the coarse path** (`fold_day` writes `heard_per_hr` into every coarse cell and
class mean) and by writing the fallback down: with no folded value the null
uses `HEARD_PER_HR_NULL = 0.5`, which yields exactly the 0.25 the old code
produced by accident. The number is unchanged; it is now a stated default
rather than a missing field, so a Brier comparison against it means something.

State: `mind.rhythm_baseline` and `mind.rhythm_now`. The occurrence ledger is
`ledger`, `source = "rhythm"` -- one of the three values migration 0007 adds.
"""

from __future__ import annotations

import datetime as _dt
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date as _date
from typing import Any

from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    as_int,
    clamp,
    epoch,
    iso,
    local_date,
    local_dt,
    read_room,
    read_state,
    stamps_add,
    stamps_pressure,
    write_state,
)

WRITER = "mind.rhythm"
BASELINE_STATE = "mind.rhythm_baseline"
NOW_STATE = "mind.rhythm_now"
LEDGER_SOURCE = "rhythm"
STATE_VERSION = 1

#: Rule 149, `rhythm.py:144-193`: "a window with no observation rows is
#: EXCLUDED -- the robot being off is not evidence Ryan was absent (the
#: 2026-06-11 lesson)".
BACKFILL_STEP_S = 600.0
BACKFILL_MAX_S = 7200.0
SAMPLE_BUCKET_S = 1800.0
#: Rule 150, `rhythm.py:53`: "EWMA fold per run (a=0.3) so habits drift
#: gracefully"; "a=0.3 limits single-day damage".
ALPHA = 0.3
#: Rule 153, `rhythm.py:77-78`: "shrink-to-fallback ... pseudo-count k~2";
#: "F2: never the cross-class hour average".
SHRINK_K = 2.0
#: Rule 155, `rhythm.py:57-58`: the confidence floor and the four kinds' edges.
COARSE_MIN_N = 2
FINE_MIN_N = 3
#: **BRIEF 706: A BASELINE UNDER ITS MINIMUM OF FOLDED DAYS RAISES NO DEVIATION.**
#: Rule 151 says `n` counts DAYS, and rule 155's floor is `COARSE_MIN_N` of them;
#: but a class mean's `n` is bumped once per CELL per day (`fold_day`), so one
#: folded weekday with eight hours seen is a weekday mean at `n` 8, "confident",
#: and every hour with no cell of its own falls back to it (rule 153). That is how
#: the false baseline of 2026-10-12 (three days folded, eight cells) raised
#: `presence_unexpected` at 0h, 9h-15h (bench/706/12). The smallest rule the
#: design implies is its own floor, counted in days of the cell's CLASS: until
#: `COARSE_MIN_N` weekdays (or weekend days) are folded, `tick` raises nothing for
#: that class. The cell's own `n` test in `compare` is unchanged.
MIN_CLASS_DAYS = COARSE_MIN_N
PRESENCE_UNEXPECTED_BELOW = 0.15
ABSENCE_UNEXPECTED_ABOVE = 0.85
MUSIC_ABSENT_AT = 0.6
MUSIC_UNUSUAL_BELOW = 0.1
#: Rule 156, `rhythm.py:59`: "Opus review BUG 2: a stale/dark camera means
#: presence is UNKNOWN ... never False".
OBSERVE_FRESH_S = 60.0
MUSIC_RECENT_S = 2700.0
HEARD_WINDOW_S = 1800.0
HEARD_UTTERANCES = 60
#: Rule 157, `rhythm.py:56`: "persistence is about observed reality persisting,
#: not which comparison cell".
DEV_PERSIST_S = 600.0
#: Rule 158: the occurrence ledger's dedupe window.
OCCURRENCE_DEDUPE = 400
#: Rule 159, `rhythm.py:62-66`: minting, off by default (`rhythm_mint`).
#: "M1: coarse cells recur ~weekly-class not once-a-week, so a repeat is
#: reachable" (2026-06-17).
MINT_MIN_DATES = 2
MINT_MIN_SPAN_DAYS = 2
#: **BRIEF 484 (4): NO BUDGET OF 2 A DAY; EACH MINT IS PRESSURE ON THE NEXT**
#: (decisions 83 and 187). A mint leaves `MINT_W` halving every `MINT_HL_S`
#: (`mint_stamps` on the baseline row, which this pass alone writes); a
#: pattern's want is `MINT_WANT_PER_DATE` per distinct date it recurred on,
#: and it is minted only while that clears the pressure. WORKING VALUES: last
#: night's two leave 0.5, so a night of two-date patterns still mints two (the
#: third meets 2.5 against 2.0), and a pattern seen on three dates or more
#: gets through. Nobody takes a mint up, so it has no answered half-life.
MINT_W = 1.0
MINT_HL_S = 12 * 3600.0
MINT_WANT_PER_DATE = 1.0
MINT_STAMPS = "mint_stamps"
MINT_SALIENCE = 0.5
#: Rule 160: the nightly catch-up bound.
CATCHUP_DAYS = 3
#: Rule 161, `rhythm.py:575-592`: "~140 days of 10-min heartbeats". Port note:
#: "re-derive as store retention" -- and store contract rule 2 says the brain
#: never prunes `ledger`, so the number is recorded and the rotation is not
#: implemented. See the results file.
ROTATE_KEEP_LINES = 20000
#: Rule 164, `predict.py:12-13`: the consume gate. `predict_consume` is
#: "AUTHORITATIVE (Ryan 2026-06-13 'no need for a shadow gate')".
SKILL_MIN_N = 100

#: Rule 162, `predict.py:40, 198-219`: the null's floors and its fallbacks.
P_FLOOR, P_CEIL = 0.05, 0.95
MUSIC_P_NULL = 0.2
PRESENCE_P_NULL = 0.5
#: See the module docstring: the value that makes `exchange` 0.25, written
#: down instead of arrived at by an omission (discrepancy 6).
HEARD_PER_HR_NULL = 0.5


# -------------------------------------------------------------------- cells


def cell_key(now: float, *, tz: str = DEFAULT_TZ) -> str:
    """Rule 151's coarse cell: `wkdy|wknd:hour`."""
    when = local_dt(now, tz)
    return f"{'wknd' if when.weekday() >= 5 else 'wkdy'}:{when.hour}"


def cell_class(key: str) -> str:
    return key.split(":", 1)[0]


def day_class(day: str) -> str | None:
    """`wkdy` or `wknd` for an ISO date, as `cell_key` classes its hours."""
    try:
        return "wknd" if _date.fromisoformat(str(day)).weekday() >= 5 else "wkdy"
    except ValueError:
        return None


def class_days(baseline: Mapping[str, Any], cls: str) -> int:
    """BRIEF 706: how many folded days belong to `cls` -- the minimum's count."""
    return sum(1 for day in (baseline.get("days_folded") or ()) if day_class(day) == cls)


@dataclass
class DayCell:
    """One hour of one day, as rule 149 counts it."""

    observations: int = 0
    present: int = 0
    music: bool = False
    heard: int = 0

    @property
    def presence_p(self) -> float | None:
        if self.observations <= 0:
            return None
        return self.present / self.observations


@dataclass
class Sample:
    ts: float
    present: bool | None
    camera_ok: bool | None = None


def day_cells(
    samples: Sequence[Sample],
    *,
    music_at: Sequence[float] = (),
    heard_at: Sequence[float] = (),
    tz: str = DEFAULT_TZ,
) -> dict[str, DayCell]:
    """Rule 149: presence, music and heard per coarse cell, with the backfill.

    A sample counts only if `camera_ok` is not False. Transitions backfill in
    ten-minute steps up to two hours, and only where no sample bucket exists --
    a re-derived cell may not overwrite an observed one.
    """
    cells: dict[str, DayCell] = {}
    buckets: set[tuple[str, int]] = set()
    # "a sample counts only if `camera_ok` is not False" -- and a sample that
    # does not count is not a transition either: what a dark camera reported is
    # not an observation of presence in the first place.
    ordered = [s for s in sorted(samples, key=lambda s: s.ts) if s.camera_ok is not False]
    for sample in ordered:
        key = cell_key(sample.ts, tz=tz)
        cell = cells.setdefault(key, DayCell())
        cell.observations += 1
        if sample.present:
            cell.present += 1
        buckets.add((key, int(sample.ts // SAMPLE_BUCKET_S)))

    for index in range(1, len(ordered)):
        prev, cur = ordered[index - 1], ordered[index]
        if prev.present == cur.present:
            continue
        step = BACKFILL_STEP_S
        while step <= BACKFILL_MAX_S and cur.ts + step <= ordered[-1].ts + BACKFILL_MAX_S:
            at = cur.ts + step
            key = cell_key(at, tz=tz)
            bucket = (key, int(at // SAMPLE_BUCKET_S))
            if bucket not in buckets:
                cell = cells.setdefault(key, DayCell())
                cell.observations += 1
                if cur.present:
                    cell.present += 1
                buckets.add(bucket)
            step += BACKFILL_STEP_S

    for at in music_at:
        cells.setdefault(cell_key(at, tz=tz), DayCell()).music = True
    for at in heard_at:
        cells.setdefault(cell_key(at, tz=tz), DayCell()).heard += 1
    return cells


# --------------------------------------------------------------------- fold


def empty_baseline() -> dict[str, Any]:
    return {
        "v": STATE_VERSION,
        "updated": None,
        "days_folded": [],
        "cells_coarse": {},
        "class_means": {},
    }


def fold_day(
    baseline: dict[str, Any], date: str, cells: Mapping[str, DayCell], *, now: float | None = None
) -> dict[str, Any]:
    """Rule 150: the EWMA fold, `a = 1` on the first day, per bucket per day.

    Rule 151: "so n counts DAYS, not sub-cells" -- one value per bucket per
    day, folded once. Rule 152: `days_folded` is complete and never trimmed
    ("Opus review BUG 1: trimming ... re-folded them forever").
    """
    if date in (baseline.get("days_folded") or []):
        return baseline
    coarse = dict(baseline.get("cells_coarse") or {})
    classes = dict(baseline.get("class_means") or {})

    for key, cell in cells.items():
        row = dict(coarse.get(key) or {})
        presence_p = cell.presence_p
        if presence_p is not None:
            n = as_int(row.get("n"))
            alpha = 1.0 if n == 0 else ALPHA
            row["presence_p"] = (1 - alpha) * as_float(row.get("presence_p")) + alpha * presence_p
            row["n"] = n + 1
        if cell.music or cell.observations > 0:
            music_n = as_int(row.get("music_n"))
            alpha = 1.0 if music_n == 0 else ALPHA
            row["music_p"] = (1 - alpha) * as_float(row.get("music_p")) + alpha * (
                1.0 if cell.music else 0.0
            )
            row["music_n"] = music_n + 1
        # Discrepancy 6's fix: heard is folded in the coarse path, so the null
        # has a real `heard_per_hr` instead of a missing field.
        heard_n = as_int(row.get("heard_n"))
        alpha = 1.0 if heard_n == 0 else ALPHA
        row["heard_per_hr"] = (1 - alpha) * as_float(row.get("heard_per_hr")) + alpha * float(
            cell.heard
        )
        row["heard_n"] = heard_n + 1
        coarse[key] = row

        cls = cell_class(key)
        crow = dict(classes.get(cls) or {})
        if presence_p is not None:
            n = as_int(crow.get("n"))
            alpha = 1.0 if n == 0 else ALPHA
            crow["presence_p"] = (1 - alpha) * as_float(crow.get("presence_p")) + alpha * presence_p
            crow["n"] = n + 1
        music_n = as_int(crow.get("music_n"))
        alpha = 1.0 if music_n == 0 else ALPHA
        crow["music_p"] = (1 - alpha) * as_float(crow.get("music_p")) + alpha * (
            1.0 if cell.music else 0.0
        )
        crow["music_n"] = music_n + 1
        heard_n = as_int(crow.get("heard_n"))
        alpha = 1.0 if heard_n == 0 else ALPHA
        crow["heard_per_hr"] = (1 - alpha) * as_float(crow.get("heard_per_hr")) + alpha * float(
            cell.heard
        )
        crow["heard_n"] = heard_n + 1
        classes[cls] = crow

    baseline["cells_coarse"] = coarse
    baseline["class_means"] = classes
    baseline["days_folded"] = sorted({*(baseline.get("days_folded") or []), date})
    baseline["updated"] = now
    baseline["v"] = STATE_VERSION
    return baseline


# --------------------------------------------------------------- expectation


def expected_for(
    baseline: Mapping[str, Any], key: str, *, k: float = SHRINK_K
) -> dict[str, Any] | None:
    """Rule 153: `p_hat = (n*p_cell + k*p_class) / (n + k)`, shrunk to the class.

    Cell absent falls back to the class mean; class absent falls back to the
    cell; both absent is `None`, and never the cross-class hour average (F2).
    """
    cell = (baseline.get("cells_coarse") or {}).get(key)
    cls = cell_class(key)
    class_row = (baseline.get("class_means") or {}).get(cls)
    if cell is None and class_row is None:
        return None
    if cell is None:
        return {
            "presence_p": as_float(class_row.get("presence_p")),
            "music_p": as_float(class_row.get("music_p")),
            "heard_per_hr": as_float(class_row.get("heard_per_hr")),
            "n": as_int(class_row.get("n")),
            "music_n": as_int(class_row.get("music_n")),
            "class": cls,
            "source": "class-hour",
        }
    n = as_int(cell.get("n"))
    music_n = as_int(cell.get("music_n"))
    if class_row is None:
        return {
            "presence_p": as_float(cell.get("presence_p")),
            "music_p": as_float(cell.get("music_p")),
            "heard_per_hr": as_float(cell.get("heard_per_hr")),
            "n": n,
            "music_n": music_n,
            "class": cls,
            "source": "class-hour",
        }

    def shrink(field_name: str, count: int) -> float:
        return (
            count * as_float(cell.get(field_name)) + k * as_float(class_row.get(field_name))
        ) / (count + k)

    return {
        "presence_p": shrink("presence_p", n),
        "music_p": shrink("music_p", music_n),
        "heard_per_hr": shrink("heard_per_hr", as_int(cell.get("heard_n"))),
        "n": n,
        "music_n": music_n,
        "class": cls,
        "source": "class-hour",
    }


# ------------------------------------------------------------------ observe


@dataclass(frozen=True)
class Observed:
    """Rule 156: `present` is tri-state, and a dark camera is None, never False."""

    present: bool | None
    music_recent: bool
    heard_30m: int


def identities_in(room: Mapping[str, Any] | None) -> int:
    """`identities_present` for `observe`, from perception's room row.

    ONE COPY, which is rule 163's port note ("re-derive to one `observe`")
    applied to `observe`'s own argument. `predict._observed` held the only copy
    of this expression and `tick`'s default `RhythmInputs` held none, so the
    live comparator -- `brain/mind_loop/loop.py:577-581` calls `tick` with no
    `inputs` -- passed `identities_present=0` forever.

    TASK 218: that mattered the moment the room started arriving. While the room
    read `None`, `observe` returned `present=None` and `compare` short-circuited
    on it, so the zero was invisible. With the row present and the count still
    zero, `present` would be False in an occupied room, and `compare` would emit
    `absence_unexpected` ("usually here by now") with somebody standing there.
    The seam and this derivation have to land together or the seam is a
    regression.

    The expression is `predict`'s, unchanged: `people` is perception's COUNT of
    named tracks and `names` is the labels for them, so a named person counts
    twice. Only `> 0` is ever asked of the result, so the double count changes
    nothing, and it is left as it was rather than silently re-derived here.
    """
    if not isinstance(room, Mapping):
        return 0
    return as_int(room.get("people")) + len(list(room.get("names") or []))


def observe(
    room: Mapping[str, Any] | None,
    now: float,
    *,
    identities_present: int = 0,
    uncertain: bool = False,
    last_music_at: float | None = None,
    utterance_ts: Sequence[float] = (),
) -> Observed:
    """Rule 156, with rule 163 collapsed into it.

    Rule 163 records that `predict` read presence differently from `rhythm` --
    False rather than None when the camera was live and nobody was there, and
    False again when the camera was not live. Its port note is "re-derive to
    one `observe`", so there is one, and it is rhythm's: unknown when the
    camera is not live or an identity is uncertain.
    """
    from .common import epoch as _epoch

    present: bool | None = None
    if isinstance(room, Mapping):
        observed_ts = _epoch(room.get("ts"))
        live = (
            room.get("camera_ok") is True
            and observed_ts is not None
            and now - observed_ts <= OBSERVE_FRESH_S
        )
        if live and not uncertain:
            present = identities_present > 0
    music_recent = last_music_at is not None and now - last_music_at <= MUSIC_RECENT_S
    heard = sum(1 for ts in list(utterance_ts)[-HEARD_UTTERANCES:] if now - ts <= HEARD_WINDOW_S)
    return Observed(present=present, music_recent=music_recent, heard_30m=heard)


# ------------------------------------------------------------------ compare


@dataclass(frozen=True)
class Deviation:
    kind: str
    text: str


def candidates(expected: Mapping[str, Any] | None, observed: Observed, now: float,
               scene: Mapping[str, Any] | None = None) -> list[Any]:
    """TASK 136 D1: a deviation from the day's shape, as a `Candidate`.

    RHYTHM EXPRESSES RATHER THAN ASKS, so its candidates ask for rung 3 (an
    emotion by valence) and not rung 2: "the room is quieter than this hour
    usually is" is a feeling about the day, and a composed act with a tick would
    announce it as news.

    `compare` IS THE ONE PLACE THAT DECIDES WHETHER A DEVIATION EXISTS, including
    its confidence tests and rule 155's "an unknown present is not a deviation,
    it is an absence of evidence". This wraps its answers and adds nothing: a
    second opinion about what counts as a deviation is how the two drift.

    The candidate's `why` is the deviation's `kind`, a slug; since brief 367
    `Deviation.text` rides beside it as the cause's words (decision 107).
    """
    return [candidate_for(deviation.kind, text=deviation.text)
            for deviation in compare(expected, observed)]


#: **RHYTHM'S VALUE IN THE GATE'S UNITS** (design section 7; ruled 2026-10-03). TASK
#: 139.1: this was a flat 1.0 against rung 3's cost floor of 5.0, so a rhythm deviation
#: could never act -- the same scale fault as curiosity's, found by task 139's junction.
#:
#: 6.0, and the three things that number is chosen against:
#:   * it clears rung 3's floor of 5.0 at gain 0 (`act_p` 6.0) and at a lone present
#:     person's 0.25 (`act_p` 7.5), so a ripened deviation can be expressed;
#:   * it asks for rung 3 (`candidate_for`), so a rhythm deviation alone never buys
#:     speech -- which is right, because "the room is quieter than this hour usually
#:     is" is a feeling about the day and not news. It was also UNDER rung 4's 8.0 at
#:     that gain; since 696 a remark costs 5.0, which 7.5 clears, so the rung asked
#:     for is now the only thing that holds it;
#:   * it is FLAT, because rhythm has no magnitude: `compare` throws away the
#:     quantities it decided on and `Deviation` carries only `(kind, text)`. **The
#:     confidence gate is the 600 s RIPENING** (rule 157), so a deviation that reaches a
#:     candidate has already persisted; a second gate on a magnitude nobody has
#:     specified would be inventing one.
#:
#: If the arming shows rhythm NEVER or ALWAYS acting, the thing to build is a per-kind
#: strength from what `compare` already reads -- the distance of `presence_p` below
#: `PRESENCE_UNEXPECTED_BELOW`, of `presence_p` above `ABSENCE_UNEXPECTED_ABOVE`, of
#: `music_p` above `MUSIC_ABSENT_AT` -- scaled into the same 0-8. It is named in the
#: design as that conditional, and deliberately not built here.
RHYTHM_VALUE = 6.0


def candidate_for(kind: Any, *, text: Any = "") -> Any:
    """ONE builder for a rhythm candidate, whatever found the deviation.

    TASK 139: the initiate path reads the RIPENED deviations off `mind.rhythm_now`
    rather than comparing again (ruled 2026-10-03), so two callers now make rhythm's
    candidates -- `candidates` above from `compare`'s own answers, and
    `candidates_from_row` below from the row this module already writes. They share
    this, because a second place that decided what a rhythm candidate is worth is how
    the two drift.
    """
    from .candidates import Candidate

    #: BRIEF 367 (1): the deviation's own prose rides as the CAUSE's text, so
    #: the next turn can be told what the robot felt in the room. It is the
    #: inner voice's text, carried as written (decision 107 lifted the words
    #: rule for rows); "" when the caller had none, and nothing is invented.
    why_text = str(text or "").strip()
    return Candidate(source="rhythm", target=None, value=RHYTHM_VALUE, lowest_rung=3,
                     why=str(kind), meta={"why_text": why_text})


def candidates_from_row(row: Mapping[str, Any] | None) -> list[Any]:
    """The RIPENED deviations on a `mind.rhythm_now` row, as candidates.

    TASK 139, and the reason it reads the row rather than calling `compare` again:
    `tick` already compares once a minute and then RIPENS the result (rule 157,
    `first_seen` by kind, 600 s), which is rhythm's own confidence gate. Comparing
    again in another module would be a second comparator AND would bypass the
    ripening -- acting on a deviation this faculty has not yet decided is real.

    The candidate's `why` is the `kind`, a slug, exactly as `candidates` does;
    since brief 367 the entry's `text` rides beside it as the cause's words.
    """
    entries = (row or {}).get("deviations")
    if not isinstance(entries, (list, tuple)):
        return []
    return [candidate_for(entry.get("kind"), text=entry.get("text") or "")
            for entry in entries
            if isinstance(entry, Mapping) and entry.get("kind")]


def compare(
    expected: Mapping[str, Any] | None, observed: Observed, *, min_n: int = COARSE_MIN_N
) -> list[Deviation]:
    """Rule 155: the four kinds, each behind its own confidence test.

    `present is None` yields nothing at all: an unknown present is not a
    deviation, it is an absence of evidence.
    """
    if expected is None or observed.present is None:
        return []
    out: list[Deviation] = []
    presence_conf = as_int(expected.get("n")) >= min_n and expected.get("presence_p") is not None
    music_conf = as_int(expected.get("music_n")) >= min_n
    ep = as_float(expected.get("presence_p"))
    em = as_float(expected.get("music_p"))
    if presence_conf:
        if observed.present and ep < PRESENCE_UNEXPECTED_BELOW:
            out.append(Deviation("presence_unexpected", "here, and usually not at this hour"))
        if not observed.present and ep > ABSENCE_UNEXPECTED_ABOVE:
            out.append(Deviation("absence_unexpected", "usually here by now"))
    if music_conf and observed.present:
        if not observed.music_recent and em >= MUSIC_ABSENT_AT:
            out.append(Deviation("music_absent", "quiet, where there's usually music"))
        if observed.music_recent and em <= MUSIC_UNUSUAL_BELOW:
            out.append(Deviation("music_unusual", "music, which is unusual now"))
    return out


def ripen(
    raw: Sequence[Mapping[str, Any]], deviations: Sequence[Deviation], now: float
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Rule 157: `first_seen` is carried **by kind**, across cells, and ripens at 600 s."""
    seen = {str(entry.get("kind")): as_float(entry.get("first_seen"), now) for entry in raw}
    out: list[dict[str, Any]] = []
    ripe: list[dict[str, Any]] = []
    for dev in deviations:
        first = seen.get(dev.kind, now)
        entry = {"kind": dev.kind, "text": dev.text, "first_seen": first}
        out.append(entry)
        if now - first >= DEV_PERSIST_S:
            ripe.append(entry)
    return out, ripe


def occurrence_is_new(rows: Sequence[Mapping[str, Any]], kind: str, cell: str, date: str) -> bool:
    """Rule 158: one row per (kind, cell, date), deduped against the last 400."""
    for row in list(rows)[-OCCURRENCE_DEDUPE:]:
        if row.get("kind") == kind and row.get("cell") == cell and row.get("date") == date:
            return False
    return True


def _dates(rows: Sequence[Mapping[str, Any]], kind: str, cell: str) -> list[str]:
    """The distinct dates one (kind, cell) occurred on, in order."""
    return sorted(
        {str(r.get("date")) for r in rows if r.get("kind") == kind and r.get("cell") == cell}
    )


def mintable(rows: Sequence[Mapping[str, Any]], kind: str, cell: str) -> bool:
    """Rule 159: two distinct dates spanning at least two days, for one (kind, cell)."""
    dates = _dates(rows, kind, cell)
    if len(dates) < MINT_MIN_DATES:
        return False
    from datetime import date as _date

    try:
        span = (_date.fromisoformat(dates[-1]) - _date.fromisoformat(dates[0])).days
    except ValueError:
        return False
    return span >= MINT_MIN_SPAN_DAYS - 1


# --------------------------------------------------------------------- null


def null_probabilities(
    expected: Mapping[str, Any] | None, observed: Observed, *, music_on: bool | None = None
) -> dict[str, float]:
    """Rule 162, and the port's explicit definition of it.

    Every probability is clamped to `[P_FLOOR, P_CEIL]`. The three inputs fall
    back to stated constants when the baseline has no cell: `music_p` 0.2,
    `presence_p` 0.5, `heard_per_hr` 0.5. That last one is the fix for
    discrepancy 6 -- with it, `exchange = min(0.9, hh/2)` is 0.25 by *decision*
    rather than because the coarse expectation forgot to return the field.
    """
    exp = expected or {}
    mp = (
        as_float(exp.get("music_p"), MUSIC_P_NULL)
        if exp.get("music_p") is not None
        else MUSIC_P_NULL
    )
    pp = (
        as_float(exp.get("presence_p"), PRESENCE_P_NULL)
        if exp.get("presence_p") is not None
        else PRESENCE_P_NULL
    )
    hh = (
        as_float(exp.get("heard_per_hr"), HEARD_PER_HR_NULL)
        if exp.get("heard_per_hr") is not None
        else HEARD_PER_HR_NULL
    )
    playing = observed.music_recent if music_on is None else music_on
    present = bool(observed.present)
    out = {
        "music_start": 0.05 if playing else mp,
        "leaves_room": max(0.05, 1.0 - pp) * (1.0 if present else 0.1),
        "arrives": 0.05 if present else pp,
        "exchange": min(0.9, hh / 2.0),
        "desk_activity": 0.85 if present else 0.05,
        "quiet": 0.1 if present else 0.4,
        "drinks": 0.35 if present else 0.05,  # "E5a"
    }
    return {k: clamp(v, P_FLOOR, P_CEIL) for k, v in out.items()}


def consumes(n_scored: int, llm_brier: float, null_brier: float, *, knob: bool = False) -> bool:
    """Rule 164: the knob is authoritative and the skill test is the floor."""
    return bool(knob) and n_scored >= SKILL_MIN_N and llm_brier < null_brier


# --------------------------------------------------------------------- tick


@dataclass
class RhythmInputs:
    room: Mapping[str, Any] | None = None
    identities_present: int = 0
    uncertain: bool = False
    last_music_at: float | None = None
    utterance_ts: Sequence[float] = field(default_factory=tuple)


def tick(
    store: StoreLike, now: float, *, inputs: RhythmInputs | None = None, tz: str = DEFAULT_TZ
) -> dict[str, Any]:
    """The comparator (`update_now`), at most once a minute in the loop.

    `inner_voice.py:2502-2505` throttles it to 60 s; the throttle belongs to
    the loop (Part C) and not here, so this is safe to call from a job.
    """
    if inputs is None:
        #: TASK 218: the room comes from `common.read_room` (perception's bare
        #: key; `read_state` asked for `state.mind.room_now`, a row nothing
        #: writes) AND the identity count comes with it -- see `identities_in`.
        room = read_room(store)
        inputs = RhythmInputs(room=room, identities_present=identities_in(room))
    baseline = read_state(store, BASELINE_STATE) or empty_baseline()
    previous = read_state(store, NOW_STATE) or {}
    key = cell_key(now, tz=tz)
    expected = expected_for(baseline, key)
    observed = observe(
        inputs.room,
        now,
        identities_present=inputs.identities_present,
        uncertain=inputs.uncertain,
        last_music_at=inputs.last_music_at,
        utterance_ts=inputs.utterance_ts,
    )
    #: BRIEF 706: under `MIN_CLASS_DAYS` folded days of this cell's class the
    #: baseline has not learned the class, and raises nothing.
    days = class_days(baseline, cell_class(key))
    found = compare(expected, observed) if days >= MIN_CLASS_DAYS else []
    raw, ripe = ripen(previous.get("deviations_raw") or [], found, now)
    row = {
        "ts": now,
        "cell": key,
        "expected": expected,
        "observed": {
            "present": observed.present,
            "music_recent": observed.music_recent,
            "heard_30m": observed.heard_30m,
        },
        "deviations_raw": raw,
        "deviations": ripe,
        "confidence": (expected or {}).get("source") or "none",
        "class_days": days,
        "v": STATE_VERSION,
    }
    write_state(store, NOW_STATE, row, writer=WRITER)

    date = local_date(now, tz)
    history = read_occurrences(store)
    for entry in ripe:
        if occurrence_is_new(history, entry["kind"], key, date):
            append_ledger(
                store,
                LEDGER_SOURCE,
                {"event": "deviation", "ts": now, "date": date, "kind": entry["kind"], "cell": key},
                writer=WRITER,
            )
            history.append({"kind": entry["kind"], "cell": key, "date": date})
    return row


def read_occurrences(store: StoreLike, limit: int = OCCURRENCE_DEDUPE) -> list[dict[str, Any]]:
    """Rule 158's dedupe window, as `ledger` rows."""
    try:
        rows = store.query("ledger", where={"source": LEDGER_SOURCE}, order="id desc", limit=limit)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for row in reversed(rows):
        payload = row.get("json")
        if isinstance(payload, dict) and payload.get("event") == "deviation":
            out.append(payload)
    return out


#: Rule 159's question text per kind. The four kinds are `compare`'s
#: (`presence_unexpected`, `absence_unexpected`, `music_absent`,
#: `music_unusual`); the wordings are new in task 20 Part B.1, because the port
#: carried the kinds and the thresholds but not the prose. Each is a question
#: the robot could actually pursue, which is what a curiosity is for.
MINT_QUESTIONS = {
    "presence_unexpected": "Someone is here at a time nobody usually is. What changed?",
    "absence_unexpected": "Nobody is here at a time someone usually is. Where is everyone?",
    "music_absent": "It is quiet at a time there is usually music. Why the change?",
    "music_unusual": "There is music at a time there usually is not. What is the occasion?",
}

#: Rule 159's knob, off by default: "knob off by default (`rhythm_mint`)".
MINT_KNOB = "rhythm_mint"

#: s11 Triggers: "open-vocab ... `refractory_s` (default 3600)". A minted arm
#: carries the default; nothing here narrows it.
MINT_TRIGGER_REFRACTORY_S = 3600.0


#: BRIEF 705: a day of presence samples is ~1440 rows (one a minute, plus
#: flips), and the read starts at the day's own first instant, so the target
#: day is the head of the result even with the catch-up days after it.
DAY_SAMPLES_LIMIT = 6000


def _presence_samples(store: StoreLike, target_date: _date, tz: str) -> list[Sample]:
    """The day's presence evidence, as `day_cells` wants it.

    **BRIEF 705: THE PRESENCE SAMPLES, AND ONLY THEM.** This read the newest
    4000 `perception` rows and took every one dated on the target day as an
    observation, `present` or not. On gx10-1 those 4000 rows are about ninety
    minutes of today, so no past day had any (nothing folded after
    2026-10-12), and the three days that did fold (2026-09-11, 10-09, 10-10)
    were folded from rows with no `present` at all -- each one an observation
    of nobody, so every cell learned presence 0.0. It now reads what
    `drives.read_presence_samples` reads (`PRESENCE_SAMPLE_EVENT`, written by
    the brain's residents tick), from the day's first instant, by the event
    index; a row that is not a sample is no evidence. A day with none is
    still a no-op: a day with no evidence must not move a baseline.
    """
    from zoneinfo import ZoneInfo

    from .drives import PRESENCE_SAMPLE_EVENT, PRESENCE_SAMPLE_PRESENT, PRESENCE_SAMPLE_SOURCE

    start = _dt.datetime.combine(target_date, _dt.time(0), ZoneInfo(tz))
    try:
        rows = store.query("ledger", where={"source": PRESENCE_SAMPLE_SOURCE,
                                            "event": PRESENCE_SAMPLE_EVENT,
                                            "ts": {">=": iso(start.timestamp())}},
                           order="id", limit=DAY_SAMPLES_LIMIT)
    except Exception:  # noqa: BLE001
        return []
    out: list[Sample] = []
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping):
            continue
        when = epoch(payload.get("ts") or row.get("ts"))
        if when is None or local_date(when, tz) != target_date.isoformat():
            continue
        present = payload.get(PRESENCE_SAMPLE_PRESENT)
        if not isinstance(present, bool):
            continue
        out.append(Sample(ts=when, present=present, camera_ok=payload.get("camera_ok")))
    out.sort(key=lambda s: s.ts)
    return out


def _day_bounds(day: _date, tz: str) -> tuple[float, float]:
    """The local day's first instant and the next day's, as epochs."""
    from zoneinfo import ZoneInfo

    zone = ZoneInfo(tz)
    start = _dt.datetime.combine(day, _dt.time(0), zone)
    end = _dt.datetime.combine(day + _dt.timedelta(days=1), _dt.time(0), zone)
    return start.timestamp(), end.timestamp()


def perception_published(store: StoreLike, day: _date, tz: str) -> bool:
    """BRIEF 706 (3): did perception write ANY ledger row on the local `day`?

    The first `perception` row at or after the day's first instant, by the
    `(source, ts)` index, and whether it falls before the next day's. Any row:
    a tick heartbeat, a person row, an object row -- each is perception up and
    publishing. A store that cannot answer is read as "no" (no failure is
    claimed on a read that did not happen)."""
    start, end = _day_bounds(day, tz)
    try:
        rows = store.query("ledger", where={"source": "perception",
                                            "ts": {">=": iso(start)}},
                           order="ts", limit=1)
    except Exception:  # noqa: BLE001
        return False
    if not rows:
        return False
    at = epoch(rows[0].get("ts"))
    return at is not None and at < end


def knowledge(baseline: Mapping[str, Any] | None, *, tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """BRIEF 706 (5): what the baseline knows, for the staleness marks.

    `newest_end` is the epoch at which the newest folded day ENDED, so the
    rhythm's age is how far behind his days its knowledge is (not when the
    row was last written: a night with nothing new to fold writes nothing).
    `samples` is how many presence samples that newest day was folded from,
    None for a day folded before 706 recorded it. All None with
    `days_folded` 0 for an empty or absent baseline."""
    days = sorted(str(d) for d in ((baseline or {}).get("days_folded") or ()))
    if not days:
        return {"days_folded": 0, "newest_day": None, "newest_end": None, "samples": None}
    newest = days[-1]
    try:
        end = _day_bounds(_date.fromisoformat(newest), tz)[1]
    except ValueError:
        end = None
    counts = (baseline or {}).get("samples_by_day") or {}
    got = counts.get(newest) if isinstance(counts, Mapping) else None
    return {"days_folded": len(days), "newest_day": newest, "newest_end": end,
            "samples": as_int(got) if got is not None else None}


def unfolded_days(baseline: Mapping[str, Any], target_date: _date) -> list[str]:
    """Rule 160: "fold every unfolded past day, catch-up capped at the last 3".

    Past days only -- the target date itself is folded by the run that owns it,
    and folding today from a partial day would write a cell that the evening
    could not correct (rule 152: `days_folded` is never trimmed, so a wrong
    fold is permanent).
    """
    folded = set(baseline.get("days_folded") or ())
    days = []
    for back in range(1, CATCHUP_DAYS + 1):
        day = (target_date - _dt.timedelta(days=back)).isoformat()
        if day not in folded:
            days.append(day)
    return sorted(days)


def _mint_enabled(store: StoreLike) -> bool:
    try:
        row = store.get("knobs", MINT_KNOB)
    except Exception:  # noqa: BLE001
        return False
    if not row:
        return False
    # A `knobs` row carries its value in a top-level `value` column, not in
    # `json` -- that is the keyed-table shape the store contract gives knobs.
    return bool(row.get("value"))


def nightly(store: StoreLike, digest: Any, target_date: _date, *,
            tz: str = DEFAULT_TZ, now: float | None = None) -> dict[str, Any]:
    """Rule 160's fold and rule 159's mint, as one nightly pass.

    Model-free. The fold is deterministic arithmetic over the day's samples and
    the mint is a threshold over the occurrence ledger, so nothing here calls a
    gateway and the pass is safe to run with no model at all.

    Order matters: fold first, then mint. A mint reads occurrences, not the
    baseline, so the order is not load-bearing for correctness -- but a fold
    that fails must not stop the mint, and doing the arithmetic first keeps the
    baseline current for whatever reads it next.
    """
    del digest  # deterministic: the digest is not read
    day = target_date.isoformat()
    stamp = time.time() if now is None else float(now)
    baseline = read_state(store, BASELINE_STATE) or empty_baseline()
    folded: list[str] = []
    #: BRIEF 706 (3): WHAT IT FOLDED, AND A FOLD OF NOTHING IS NOT A SUCCESS.
    #: From 2026-10-13 to 11-28 this pass folded nothing and every night's
    #: stamp read `success` (bench/705/09). It now says how many samples each
    #: folded day had, and a past day with NO sample while perception was
    #: publishing -- perception rows that day, so the robot was up and looking
    #: -- fails the step (`ok: False`, which `nightly.failed_outcome` stamps
    #: `error`). A day with no perception row at all is still a no-op: the robot
    #: being off is not evidence (rule 149), and not a fault of this pass.
    samples_by_day: dict[str, int] = {}
    empty_publishing: list[str] = []
    for older in unfolded_days(baseline, target_date):
        try:
            older_date = _date.fromisoformat(older)
        except ValueError:  # pragma: no cover - a malformed stamp
            continue
        samples = _presence_samples(store, older_date, tz)
        if not samples:
            if perception_published(store, older_date, tz):
                empty_publishing.append(older)
            continue
        cells = day_cells(samples, tz=tz)
        if not cells:
            continue
        baseline = fold_day(baseline, older, cells, now=stamp)
        baseline["samples_by_day"] = {**(baseline.get("samples_by_day") or {}),
                                      older: len(samples)}
        samples_by_day[older] = len(samples)
        folded.append(older)
    if folded:
        write_state(store, BASELINE_STATE, baseline, writer=WRITER)

    minted: list[str] = []
    held: list[dict[str, Any]] = []
    if _mint_enabled(store):
        from .curiosity import add as add_curiosity

        now = time.time() if now is None else float(now)
        stamps = list(baseline.get(MINT_STAMPS) or [])
        history = read_occurrences(store)
        pairs = sorted({(str(r.get("kind")), str(r.get("cell"))) for r in history})
        for kind, cell in pairs:
            if kind not in MINT_QUESTIONS or not mintable(history, kind, cell):
                continue
            #: BRIEF 484 (4): the pattern's want against what was minted lately.
            want = MINT_WANT_PER_DATE * len(_dates(history, kind, cell))
            bar = stamps_pressure(stamps, now=now, weight=MINT_W, half_life=MINT_HL_S)
            if want <= bar:
                held.append({"kind": kind, "cell": cell, "want": round(want, 4),
                             "held_by": "mint_pressure", "pressure": round(bar, 4)})
                continue
            arm = f"rhythm-{kind}-{cell}"
            out = add_curiosity(
                store, MINT_QUESTIONS[kind],
                about=arm, resolve_via="watch over time",
                salience=MINT_SALIENCE, origin="rhythm",
                triggers={"refractory_s": MINT_TRIGGER_REFRACTORY_S},
            )
            # "mints ... once": an add that reinforced an existing question has
            # not minted, and must not spend the budget.
            if out.get("action") == "added":
                minted.append(arm)
                stamps = stamps_add(stamps, now, now=now, weight=MINT_W,
                                    half_life=MINT_HL_S)
        if minted:
            baseline = dict(read_state(store, BASELINE_STATE) or baseline)
            baseline[MINT_STAMPS] = stamps
            write_state(store, BASELINE_STATE, baseline, writer=WRITER)

    return {"ok": not empty_publishing, "date": day, "folded": folded,
            "samples": samples_by_day, "no_samples_while_publishing": empty_publishing,
            **({"error": "no presence sample on " + ", ".join(empty_publishing)
                + " while perception was publishing"} if empty_publishing else {}),
            "minted": minted, "held": held, "mint_enabled": _mint_enabled(store)}


def register_faculties() -> None:
    """Rule 160's 04:45 fold, as a faculty in the pool.

    ORDER 98: last. The fold reads the day's perception evidence and the mint
    reads the occurrence ledger, so it depends on nothing the night writes, and
    running it after the model faculties keeps it out of their way. It is
    deterministic, so a failure costs a baseline update and nothing else.
    """
    from .nightly import Faculty, register

    register(Faculty(name="rhythm_fold", run=nightly, timeout_s=60.0,
                     deps=(), tier="a", priority=2, order=98))
