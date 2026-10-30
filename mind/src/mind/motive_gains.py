"""BRIEF 325: what was answered is worth more tomorrow.

**WHAT THIS IS FOR.** `personality.md` 3.8 names "motive gains as the nightly
pass's numeric output, moved only on lived, answered moments", and section 7
prices an agenda item at `VALUE_BY_ORIGIN[origin]`. Those two sentences did not
meet: an item's value was its origin's table entry for ever, so an origin whose
raises Ryan answers and one whose raises he lets drop were priced identically on
day 300 and on day 1. This faculty is the number that moves, and
`agenda.to_candidate` is the one place it is spent.

**THE EVIDENCE IS JOINED BY A FIELD AND NEVER BY A TIMESTAMP.** `social.outcome`
carries the delivered act's `verdict`; the agenda ORIGIN that raised it is on the
same row from 325 on (`brain/social/rows.py`'s `OUTCOME_KEYS`, written by
`bid.outcome_row` from the act row, which `perform.rows_act` built from the
DECISION). So this fold reads one row and needs no second query, no window and no
nearest-neighbour match on `ts` -- which matters because the two clocks either
side of such a join are not the same clock (139.3's `told_silent_at` is wall,
`Gate._clock` is monotonic), and a join by time would be wrong in exactly the
case the robot was busy.

**NEUTRAL CHANGES NOTHING**, which is `receptivity.update`'s own rule and 3.8's
"answered moments": a neutral outcome is the robot raising something and the
person carrying on, which says nothing about whether the want was worth raising.
Counting it as a loss would teach the robot to go quiet in front of somebody who
simply did not react.

**A WINDOW AND NOT A COUNT.** The counts are discounted by `NIGHTLY_DISCOUNT`
every night, so a month of old rows cannot argue with a week of new ones, and an
origin that stops being raised drifts back to gain 1.0 rather than keeping a
verdict from a season ago.

**HELD BELOW `PER_ORIGIN_ROWS`.** Nine outcomes about an origin are thinner than
the prior they would displace, so the gain reads 1.0 and the published row says
`held` -- the same hierarchical rule `receptivity.posterior` applies per person,
for the same reason.

**TWO STATE ROWS, AND THEY ANSWER DIFFERENT QUESTIONS.** `state.mind.motive_gains`
is the PUBLISHED row the reader and `/health` read -- `{origin: {gain, mean, rows,
since, held}}`, the brief's own shape plus `held`, which is on every cell because
a field that appears only sometimes is a parser surprise (`ACT_KEYS`' rule).
`state.mind.motive_gains.counts` is this fold's own working record and its
CURSOR: wins, losses and the highest row id read. The cursor is not a field of
the published row because it is a fact about this reader's progress and not about
any origin -- `receptivity.CURSOR_STATE` is the same split for the same reason.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Mapping
from typing import Any

from .common import iso, read_state, write_state

log = logging.getLogger("mind.motive_gains")

#: The published row: `{origin: {gain, mean, rows, since, held}}`.
STATE = "mind.motive_gains"
#: The fold's own counts and its cursor. See the module docstring for the split.
COUNTS_STATE = "mind.motive_gains.counts"
WRITER = "mind.motive_gains"

#: **DELIBERATE DUPLICATES** of `brain.social.rows.SOURCE` and `rows.OUTCOME`,
#: held equal by `tests/rules/test_motive_gains.py` -- the same arrangement
#: `receptivity.SOCIAL_SOURCE` has and for the same reason: `mind` cannot import
#: `brain` (the dependency runs the other way), so one of the two has to carry
#: the word and a test is what keeps them from drifting.
SOCIAL_SOURCE = "social"
OUTCOME_EVENT = "social.outcome"
#: The outcome row's own verdict vocabulary, the same three
#: `receptivity.VERDICTS` carries and for the same reason. Only the two opinions
#: are evidence.
POSITIVE = "positive"
NEUTRAL = "neutral"
NEGATIVE = "negative"

#: The prior, at MEAN 0.5 -- which is gain 1.0, so an origin with no history is
#: priced at exactly its `VALUE_BY_ORIGIN` entry and this faculty changes nothing
#: until it has evidence.
#:
#: The WEIGHT is 4 and 4, the pair `receptivity.PRIOR_ALPHA` carries, for that
#: pair's reason: evidence thinner than the prior should not displace it. It is
#: spelled HERE and not imported, and the difference is the SUBJECT: receptivity's
#: prior is about a PERSON (Ryan's "warm", RYAN-DECISIONS 26.1) and this one is
#: about an ORIGIN. They are two windows over one kind of row, equal today by
#: design and not required to move together -- so no test holds them equal, and
#: a change to either is a change to one quantity rather than silently to both.
PRIOR_ALPHA = 4.0
PRIOR_BETA = 4.0

#: The nightly discount, on the COUNTS and never on the prior -- which is what
#: makes a long-quiet origin drift back toward gain 1.0 rather than toward
#: nothing. Equal to `receptivity.NIGHTLY_DISCOUNT` and spelled here for
#: `PRIOR_ALPHA`'s reason.
#:
#: **0.9 IS THE HALF-LIFE AND THAT IS THE WHOLE CHOICE.** `0.9 ** 7` is 0.478, so
#: a row is worth less than half of itself a week later and more than half of
#: itself six nights later -- the window is a week of answered moments, stated as
#: a factor because the fold has no clock of its own to age a row against.
NIGHTLY_DISCOUNT = 0.9

#: How many outcomes about ONE ORIGIN before its own posterior is used. Ten:
#: below it the gain reads 1.0 and the published cell says `held`.
PER_ORIGIN_ROWS = 10

#: The gain's bounds and its slope. `clamp(0.6, 1.4, 2 * mean)`: mean 0.5 is gain
#: 1.0, a perfectly answered origin is worth 1.4 of its table value and a
#: perfectly dropped one 0.6 of it. The bounds are what stop a learned number
#: reordering section 7's spread -- `reverie` at 4.0 and gain 1.4 is 5.6, still
#: below `intention` at 12.0 and gain 0.6, which is 7.2.
GAIN_MIN = 0.6
GAIN_MAX = 1.4
GAIN_SLOPE = 2.0

#: One page of the read and the most pages one run will walk, `receptivity.PAGE`'s
#: pair and for its reason: a catch-up night is bounded without a blind `limit`
#: that would silently drop the oldest rows.
PAGE = 500
MAX_PAGES = 40

#: **THE KNOB, AND IT IS ON.** Brief 325: "`BRAIN_MIND_MOTIVE_GAINS=1`, allowlist,
#: default ON; OFF means every gain READS 1.0 while the faculty STILL WRITES".
#:
#: It gates the READER and not `register_faculties`, and the brief's reason is
#: worth keeping where the code is: **a reader that can be turned off is cheaper
#: to trust than a writer that can.** With the knob off the night still folds and
#: still publishes, so the row a census reads is the row the robot would act on
#: the moment the knob came back -- where a withheld WRITER would leave the state
#: empty, the counts un-discounted and the cursor behind, and turning it on would
#: then fold a month of rows at full weight into a window that is supposed to be
#: a week.
ENABLED_ENV = "BRAIN_MIND_MOTIVE_GAINS"
ENABLED_DEFAULT = True
#: The allowlist, never a denylist: a typo must leave the knob where it was and
#: never turn it on. The same four words `MindConfig.from_env`'s `flag` takes.
_TRUE_WORDS = ("1", "true", "yes", "on")


def enabled(env: Mapping[str, str] | None = None) -> bool:
    """`BRAIN_MIND_MOTIVE_GAINS`, allowlist form, default ON."""
    raw = (os.environ if env is None else env).get(ENABLED_ENV)
    if raw is None or raw == "":
        return ENABLED_DEFAULT
    return raw.strip().lower() in _TRUE_WORDS


# ------------------------------------------------------------ the arithmetic


def clamp(low: float, high: float, value: float) -> float:
    """The brief's own `clamp(0.6, 1.4, 2 * mean)`, in its own argument order."""
    return max(float(low), min(float(high), float(value)))


def posterior_mean(wins: float, losses: float) -> float:
    """Beta's mean with the prior ADDED, never replaced.

    An origin with two negatives and nothing else reads 4/10 and not 0/2: this is
    a posterior and not a frequency, which is the property that makes a thin
    history move the gain a little instead of all the way.
    """
    alpha = PRIOR_ALPHA + max(0.0, float(wins))
    beta = PRIOR_BETA + max(0.0, float(losses))
    return alpha / (alpha + beta)


def gain_from(mean: float) -> float:
    """`clamp(0.6, 1.4, 2 * mean)`. Mean 0.5 is 1.0 -- the prior changes nothing."""
    return clamp(GAIN_MIN, GAIN_MAX, GAIN_SLOPE * float(mean))


def empty_counts(*, since: str = "") -> dict[str, Any]:
    """One origin's fresh counts. Counts only; the prior is added when read."""
    return {"wins": 0.0, "losses": 0.0, "rows": 0.0, "since": since}


def update(counts: dict[str, Any], *, verdict: str) -> dict[str, Any]:
    """One outcome into one origin's counts. **`neutral` CHANGES NOTHING.**

    `receptivity.update`'s rule, restated for this subject: 3.8 moves a gain only
    on "lived, answered moments", and a neutral outcome is not one of them. A
    neutral row therefore does not even increment `rows`, so it cannot carry an
    origin over `PER_ORIGIN_ROWS` and un-hold a gain nothing has answered.
    """
    if verdict == POSITIVE:
        counts["wins"] = float(counts.get("wins") or 0.0) + 1.0
    elif verdict == NEGATIVE:
        counts["losses"] = float(counts.get("losses") or 0.0) + 1.0
    else:
        return counts
    counts["rows"] = float(counts.get("rows") or 0.0) + 1.0
    return counts


def discount(origins: Mapping[str, Any], *, factor: float = NIGHTLY_DISCOUNT
             ) -> dict[str, Any]:
    """The nightly discount, on every origin's wins, losses and `rows`.

    `rows` is discounted TOO, so an origin that has stopped being raised falls
    back below `PER_ORIGIN_ROWS` and reads `held` again -- which is the honest
    behaviour: ten outcomes from a month ago are not ten outcomes about today.
    """
    out: dict[str, Any] = {}
    for origin, got in (origins or {}).items():
        if not isinstance(got, Mapping):
            continue
        out[str(origin)] = {
            "wins": round(float(got.get("wins") or 0.0) * factor, 6),
            "losses": round(float(got.get("losses") or 0.0) * factor, 6),
            "rows": round(float(got.get("rows") or 0.0) * factor, 6),
            "since": str(got.get("since") or ""),
        }
    return out


def publish(origins: Mapping[str, Any]) -> dict[str, Any]:
    """The counts as the PUBLISHED row: `{origin: {gain, mean, rows, since, held}}`.

    `mean` is on a held cell too, and it is the mean the gain WOULD be taken from
    -- so a reader can see an origin two outcomes short of its own posterior and
    what it is about to be worth, rather than a flat 1.0 with no reading behind
    it. `gain` is the number that is spent; `held` says which of the two it is.
    """
    out: dict[str, Any] = {}
    for origin, got in (origins or {}).items():
        if not isinstance(got, Mapping):
            continue
        rows_n = float(got.get("rows") or 0.0)
        mean = posterior_mean(got.get("wins") or 0.0, got.get("losses") or 0.0)
        held = rows_n < PER_ORIGIN_ROWS
        out[str(origin)] = {
            "gain": 1.0 if held else round(gain_from(mean), 4),
            "mean": round(mean, 4),
            "rows": round(rows_n, 4),
            "since": str(got.get("since") or ""),
            "held": held,
        }
    return out


# ---------------------------------------------------------------- the reader


def published(store: Any) -> dict[str, Any]:
    """The published row as it stands, KNOB OR NO KNOB. `/health`'s read.

    Not gated on `enabled()`: the faculty writes either way, and `/health` has to
    be able to say what the night folded beside whether the reader is spending it.
    """
    row = read_state(store, STATE)
    return dict(row) if isinstance(row, dict) else {}


def read(store: Any, *, env: Mapping[str, str] | None = None) -> dict[str, float]:
    """`{origin: gain}` for one tick, or `{}` with the knob off.

    **THE ONE PLACE THE KNOB IS READ**, and `{}` is how OFF is expressed rather
    than a second branch at every call site: `gain_for` answers 1.0 for an origin
    it has no number for, so an empty mapping is already "every gain reads 1.0".
    """
    if not enabled(env):
        return {}
    out: dict[str, float] = {}
    for origin, cell in published(store).items():
        if not isinstance(cell, Mapping):
            continue
        try:
            out[str(origin)] = float(cell["gain"])
        except (KeyError, TypeError, ValueError):
            continue
    return out


def gain_for(gains: Mapping[str, float] | None, origin: Any) -> float:
    """This origin's gain, or 1.0. **CLAMPED HERE AS WELL AS AT THE WRITE.**

    Twice on purpose: the published row is a `state` row, and a hand-edited or
    half-written one must not be able to price an item outside [0.6, 1.4]. The
    reader is the thing that spends the number, so the reader is where the bound
    has to hold.
    """
    if not isinstance(gains, Mapping):
        return 1.0
    try:
        return clamp(GAIN_MIN, GAIN_MAX, float(gains[str(origin)]))
    except (KeyError, TypeError, ValueError):
        return 1.0


# ------------------------------------------------------------------ the fold


def fold(store: Any, *, now: float, nightly_discount: bool = False) -> dict[str, Any]:
    """Read every unfolded `social.outcome` row into the per-origin posteriors.

    **BY ROW ID, FROM A CURSOR, WHICH IS WHAT MAKES IT IDEMPOTENT.** `update`
    ADDS, so a fold that re-read a night it had already read would count it
    twice. A `ts` window would also put this reader in the ledger writer's clock
    domain; a row id is in nobody's clock.

    **IT READS THE `event` COLUMN**, which migration 0016 indexes, rather than
    scanning the `social` source and filtering here: that source is dominated by
    `social.moment` ticks (94 percent, measured) and a capped scan would return a
    page of ticks and whatever outcomes fell in it.

    `nightly_discount` applies the discount to the CARRIED counts before the new
    rows are folded. **THE ORDER MATTERS AND IS THE OPPOSITE OF THE OBVIOUS ONE**
    (`receptivity.nightly`'s note): the day's own outcomes count at full weight,
    and folding before discounting would shrink them on the night they arrived.
    It is a parameter rather than a second function so that one writer owns the
    counts row and the cursor cannot be advanced by a path that did not write it.

    A row is evidence only with a non-empty `origin` AND a non-empty `who`.
    **`who` IS "SOMEBODY WAS THERE" AND NOT "WE KNOW WHO", which is where this
    parts company with `receptivity.identified`.** That faculty keeps no history
    under an `anon:` or `tr:` key because the history would be the wrong person's
    tomorrow; here the subject is the ORIGIN and not the person, so an act
    received by a face the tracker has not named is still a lived, answered
    moment about that origin. An EMPTY `who` is excluded for a different reason:
    it is an act about the room, and nobody received it.
    """
    carried = read_state(store, COUNTS_STATE) or {}
    try:
        cursor = int(carried.get("cursor") or 0)
    except (TypeError, ValueError):
        cursor = 0
    origins_in = carried.get("origins")
    origins: dict[str, Any] = (discount(origins_in) if nightly_discount
                               else {str(k): dict(v)
                                     for k, v in (origins_in or {}).items()
                                     if isinstance(v, Mapping)})
    discounted = len(origins) if nightly_discount else 0
    folded = 0
    neutral = 0
    no_origin = 0
    no_who = 0
    pages = 0
    highest = cursor
    while pages < MAX_PAGES:
        try:
            found = store.query("ledger", where={
                "source": SOCIAL_SOURCE, "event": OUTCOME_EVENT,
                "id": {">": highest}}, order="id asc", limit=PAGE)
        except Exception:  # noqa: BLE001 - a nightly read never kills the night
            log.warning("motive_gains: the outcome rows could not be read",
                        exc_info=True)
            return {"ok": False, "folded": 0, "cursor": cursor,
                    "reason": "the outcome rows could not be read"}
        pages += 1
        if not found:
            break
        for stored in found:
            row_id = stored.get("id")
            if isinstance(row_id, int) and row_id > highest:
                highest = row_id
            payload = stored.get("json")
            if not isinstance(payload, dict):
                continue
            origin = str(payload.get("origin") or "")
            if not origin:
                #: Not an agenda raise -- a glance, an emotion or a composed
                #: act. Counted rather than silent, because this count is the
                #: one number that says whether the join is carrying anything.
                no_origin += 1
                continue
            if not str(payload.get("who") or ""):
                no_who += 1
                continue
            verdict = str(payload.get("verdict") or "")
            if verdict == NEUTRAL:
                neutral += 1
                continue
            if verdict not in (POSITIVE, NEGATIVE):
                continue
            counts = origins.get(origin)
            if not isinstance(counts, dict):
                counts = empty_counts(since=iso(now))
                origins[origin] = counts
            update(counts, verdict=verdict)
            folded += 1
        if len(found) < PAGE:
            break
    #: THE CURSOR MOVES PAST EVERY ROW READ, including the ones no origin took:
    #: a rung-0 outcome will never grow an origin, and leaving the cursor behind
    #: it would make every later night re-read it for ever.
    written = write_state(store, COUNTS_STATE,
                          {"cursor": highest, "at": iso(now), "origins": origins},
                          writer=WRITER)
    publish_ok = write_state(store, STATE, publish(origins), writer=WRITER)
    return {"ok": bool(written and publish_ok), "folded": folded,
            "origins": len(origins), "discounted": discounted,
            "neutral": neutral, "no_origin": no_origin, "no_who": no_who,
            "pages": pages, "cursor": highest, "at": iso(now)}


def nightly(store: Any, digest: Any, target_date: Any) -> dict[str, Any]:
    """The nightly pass: discount the carried counts, then fold the new rows.

    Model-free, deterministic arithmetic over rows: it calls no gateway and runs
    with no model at all, which is why it is a Tier A faculty beside
    `receptivity` and `rhythm_fold` and why its failure costs a night's learning
    and nothing else.
    """
    del digest, target_date
    return fold(store, now=time.time(), nightly_discount=True)


def register_faculties() -> None:
    """The gains fold, at its own ORDER slot after `receptivity`.

    **THE NAME IS THE CONTRACT AND IT IS PLURAL.** `faculties.assemble` calls
    `register_faculties` by `getattr` and records "no register_faculties()" in
    `skipped()` for a module that spells it any other way -- it does not raise,
    so a singular name here would be a faculty that silently never ran.

    `deps=("receptivity",)` IS FOR ORDER AND NOTHING ELSE: this fold reads no row
    receptivity writes. The two walk the same `social.outcome` rows from their
    own cursors -- one into a person's posteriors, one into an origin's -- and
    running the pair adjacently is what keeps a reader of the job table from
    having to look in two places to see whether the night's outcome rows were
    read. The ORDER is taken from `faculties.ORDER`, never respelled here.

    **THE KNOB IS NOT READ HERE.** 325: off, the faculty still writes and the
    READER reads 1.0 (see `ENABLED_ENV`).
    """
    from .faculties import ORDER
    from .nightly import Faculty, register

    register(Faculty(name="motive_gains", run=nightly, timeout_s=60.0,
                     deps=("receptivity",), tier="a", priority=2,
                     order=ORDER["motive_gains"]))


__all__ = [
    "COUNTS_STATE",
    "ENABLED_DEFAULT",
    "ENABLED_ENV",
    "GAIN_MAX",
    "GAIN_MIN",
    "GAIN_SLOPE",
    "MAX_PAGES",
    "NEGATIVE",
    "NEUTRAL",
    "NIGHTLY_DISCOUNT",
    "OUTCOME_EVENT",
    "PAGE",
    "PER_ORIGIN_ROWS",
    "POSITIVE",
    "PRIOR_ALPHA",
    "PRIOR_BETA",
    "SOCIAL_SOURCE",
    "STATE",
    "WRITER",
    "clamp",
    "discount",
    "empty_counts",
    "enabled",
    "fold",
    "gain_for",
    "gain_from",
    "nightly",
    "posterior_mean",
    "publish",
    "published",
    "read",
    "register_faculties",
    "update",
]
