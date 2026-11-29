"""TASK 141 commit 2, plan G1: how its acts have landed, per person and per kind.

**WHAT THIS IS FOR.** Design 3.10 and Ryan's "warm": the shared prior on `welcome` is
Beta(4, 4) and the robot "learns downward from 'not now'". 141 commit 1 built the draw that
reads a posterior; this builds the posterior it reads.

**TWO POSTERIORS PER PERSON, NEVER POOLED** (design 3.4, HRI 8). The same act answering a
bid and starting one are different evidence about different questions: "does he mind being
answered" and "does he mind being approached". Pooling them would let a person who answers
warmly teach the robot to interrupt him, which is the one inference the design refuses.

**HIERARCHICAL, AND THE THRESHOLD IS WHY.** Everybody starts on the shared prior; a person's
own posterior is used only after `PER_PERSON_ROWS` outcomes about them, and a per-context
cell only after the same count inside the cell. Below that the evidence is thinner than the
prior it would replace, so using it would be learning from noise -- and a stranger therefore
sits on exactly the prior a stranger should (RYAN-DECISIONS 26.3: strangers may start
conversations).

**IT IS A TENANT OF `mind.people`, NOT A SECOND WRITER OF IT.** The posteriors live at
`mind.people.people.<key>.receptivity.<kind>` so that the wipe which takes a person takes
what the robot learned about them -- a record of how somebody receives the robot is as much
theirs as their name. This module therefore reads and writes THROUGH `people`'s own STATE
and WRITER constants rather than spelling either again, and touches no field of a record but
its own: one row, one truth, and the faculty is a tenant.

**NO IDENTITY, NO CELL.** An `anon:` or `tr:` key is a tracker's guess at a person and may
be two people tomorrow, so nothing is kept under one: the shared prior answers for them. A
posterior attached to a key that migrates would be the wrong person's history, which is
worse than no history.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Mapping
from typing import Any

from . import people
from .common import iso, read_state, row_writer, save_guarded, write_state
from .people import STATE as PEOPLE_STATE
from .people import WRITER as PEOPLE_WRITER

log = logging.getLogger("mind.receptivity")

#: **THE TWO POSTERIORS, DEFINED HERE AND IMPORTED BY THE ROW WRITER.** `brain`'s
#: `social/rows.py` carries `POSTERIOR_ANSWERED` for the outcome row; it reads these rather
#: than restating them, because a kind spelled in two packages is the `row_keys` pair this
#: repo keeps honest only by a test (and 141 deleted `RUNG_MAX_BUILT` for being that shape).
#: The posterior belongs to the layer that learns, so the name lives here.
KIND_ANSWERED = "answered"
KIND_INITIATED = "initiated"
KINDS: tuple[str, ...] = (KIND_ANSWERED, KIND_INITIATED)

#: **DELIBERATE DUPLICATES** of `brain.social.rows.OUTCOME_POSITIVE` and its two
#: siblings, held equal by `tests/rules/test_receptivity.py` for `SOCIAL_SOURCE`'s
#: reason: `mind` cannot import `brain`. design 3.4 scores an outcome as one of these
#: three, and `update` moves a posterior on exactly two of them.
POSITIVE = "positive"
NEUTRAL = "neutral"
NEGATIVE = "negative"
VERDICTS: tuple[str, ...] = (POSITIVE, NEUTRAL, NEGATIVE)

#: Ryan's "warm" (RYAN-DECISIONS 26.1): Beta(4, 4), mean 0.5, learning downward from
#: "not now". The same two numbers `moment.PRIOR_ALPHA`/`PRIOR_BETA` carry for the draw --
#: and the draw reads them from the gate, which is the brain's side of the same prior.
PRIOR_ALPHA = 4.0
PRIOR_BETA = 4.0

#: How many outcomes about a person before their own posterior replaces the shared prior,
#: and the same count inside a context cell before the cell replaces the person's. Thirty is
#: the plan's own figure (G1) and the reason is the shape of Beta: at 30 rows the posterior's
#: standard deviation is about half the prior's, so the evidence is worth more than what it
#: displaces. Below it the robot would be learning from noise about somebody it has barely
#: met.
PER_PERSON_ROWS = 30

#: The nightly discount (G1): yesterday's evidence counts for 0.9 of itself, so a person who
#: has changed is not argued with by a month of old rows. Applied to the COUNTS and never to
#: the prior, which is what keeps a long-quiet posterior drifting back toward Beta(4, 4)
#: rather than toward nothing.
NIGHTLY_DISCOUNT = 0.9

#: A key with no identity behind it: a tracker's rung or an anonymous face.
UNIDENTIFIED_PREFIXES = ("anon:", "tr:")


def identified(key: Any) -> bool:
    """Is this a person we may keep a history for?"""
    return (isinstance(key, str) and bool(key)
            and not key.startswith(UNIDENTIFIED_PREFIXES))


def empty() -> dict[str, Any]:
    """A fresh pair of posteriors: counts only, the prior added when they are read."""
    return {kind: {"wins": 0.0, "losses": 0.0, "rows": 0, "cells": {}}
            for kind in KINDS}


#: BRIEF 632: the context cell an outcome of a bid made at a raised engagement
#: level is filed under, ALONE: it never moves the person's own counts, so a
#: warm answer inside a lively exchange does not teach the quiet room that
#: being approached is welcome (the design's refusal stands).
ENGAGED_CELL = "engaged"


def update(counts: dict[str, Any], *, verdict: str, context: str = "",
           cell_only: bool = False) -> dict[str, Any]:
    """One outcome into one posterior's counts. `neutral` CHANGES NOTHING.

    design 3.4 scores an outcome `positive`, `neutral` or `negative`, and only the two
    opinions are evidence: a neutral outcome is the robot acting and the person carrying on,
    which says nothing about whether they minded. Counting it either way would move a
    posterior on the robot's own activity rather than on the person's response -- and
    counting it as a loss would teach the robot to go quiet in front of somebody who simply
    did not react, which is the opposite of what Ryan asked for.
    """
    if verdict not in (POSITIVE, NEGATIVE):
        return counts
    if not cell_only:
        if verdict == POSITIVE:
            counts["wins"] = float(counts.get("wins") or 0.0) + 1.0
        else:
            counts["losses"] = float(counts.get("losses") or 0.0) + 1.0
        counts["rows"] = int(counts.get("rows") or 0) + 1
    if context:
        cell = counts.setdefault("cells", {}).setdefault(
            str(context), {"wins": 0.0, "losses": 0.0, "rows": 0})
        if verdict == POSITIVE:
            cell["wins"] = float(cell.get("wins") or 0.0) + 1.0
        else:
            cell["losses"] = float(cell.get("losses") or 0.0) + 1.0
        cell["rows"] = int(cell.get("rows") or 0) + 1
    return counts


def discount(counts: Mapping[str, Any], *, factor: float = NIGHTLY_DISCOUNT
             ) -> dict[str, Any]:
    """The nightly discount, on the counts and on every cell's counts.

    `rows` is discounted too, so a posterior that has stopped being fed falls back below
    `PER_PERSON_ROWS` and the shared prior answers again -- which is the honest behaviour:
    thirty outcomes from a month ago are not thirty outcomes about today.
    """
    out: dict[str, Any] = {}
    for kind in KINDS:
        got = dict(counts.get(kind) or {})
        cells = {}
        for name, cell in (got.get("cells") or {}).items():
            cells[str(name)] = {
                "wins": round(float(cell.get("wins") or 0.0) * factor, 4),
                "losses": round(float(cell.get("losses") or 0.0) * factor, 4),
                "rows": round(float(cell.get("rows") or 0) * factor, 4),
            }
        out[kind] = {
            "wins": round(float(got.get("wins") or 0.0) * factor, 4),
            "losses": round(float(got.get("losses") or 0.0) * factor, 4),
            "rows": round(float(got.get("rows") or 0) * factor, 4),
            "cells": cells,
        }
    return out


def posterior(store: Any, key: Any, kind: str, *, context: str = "",
              ) -> tuple[float, float]:
    """`(alpha, beta)` for this person and kind -- the SHARED PRIOR unless earned.

    The hierarchy, in the order the plan states it: a context cell with
    `PER_PERSON_ROWS` of its own, else the person's own counts with that many, else the
    shared prior. **The prior is always ADDED, never replaced**, which is what makes this a
    posterior rather than a frequency: a person with two negatives reads 4/6 and not 0/2.
    """
    if kind not in KINDS:
        raise ValueError(f"not a posterior kind: {kind!r}")
    if not identified(key):
        return PRIOR_ALPHA, PRIOR_BETA
    counts = _counts_for(store, key).get(kind) or {}
    cell = (counts.get("cells") or {}).get(str(context)) if context else None
    if cell and float(cell.get("rows") or 0) >= PER_PERSON_ROWS:
        return (PRIOR_ALPHA + float(cell.get("wins") or 0.0),
                PRIOR_BETA + float(cell.get("losses") or 0.0))
    if float(counts.get("rows") or 0) >= PER_PERSON_ROWS:
        return (PRIOR_ALPHA + float(counts.get("wins") or 0.0),
                PRIOR_BETA + float(counts.get("losses") or 0.0))
    return PRIOR_ALPHA, PRIOR_BETA


def mean(store: Any, key: Any, kind: str, *, context: str = "") -> float:
    """The posterior's mean, for a reader that wants a number rather than a draw."""
    alpha, beta = posterior(store, key, kind, context=context)
    return alpha / (alpha + beta)


def record_key(store: Any, roster_key: Any) -> str | None:
    """The person RECORD a roster key belongs to, through `people`'s own resolver.

    **TWO VOCABULARIES, AND THIS IS THE ONE SEAM BETWEEN THEM.** The social layer's
    `who` is a ROSTER KEY (`id:Ryan`, `anon:<pid>`, `tr:<track>`); this package's
    records are keyed by `slug(name)` (`ryan`). `people.record_key_for` reads the
    `entities` table, which is the only mapping; `"id:" + slug` is not it and never
    was, and `key.split(":")[1]` would have put Ryan's posteriors under `Ryan` --
    a record that does not exist, so `write_counts` would have refused every write
    and the only sign would have been `written: 0` beside a happy `folded`.

    ONE RESOLVER FOR THE READER AND THE WRITER, which is why `posterior` and
    `write_counts` both come through here: a reader and a writer that resolve a key
    two ways is the oldest fault in this repo's list.
    """
    if not identified(roster_key):
        return None
    try:
        return people.record_key_for(store, roster_key)
    except Exception:  # noqa: BLE001 - an unresolved key keeps no history
        log.warning("receptivity: the roster key could not be resolved",
                    exc_info=True)
        return None


def _counts_for(store: Any, roster_key: Any) -> dict[str, Any]:
    record_slug = record_key(store, roster_key)
    if record_slug is None:
        return {}
    state = read_state(store, PEOPLE_STATE) or {}
    record = (state.get("people") or {}).get(record_slug) or {}
    return dict(record.get("receptivity") or {})


@row_writer
def write_counts(store: Any, roster_key: Any, counts: Mapping[str, Any]) -> bool:
    """Put one person's posteriors back, touching NO other field of their record.

    Through `people`'s own STATE and WRITER: this module is a tenant of that row, not a
    second writer of it, so there is one spelling of the key and one writer in the ledger.
    A person who has no record yet gets no posterior -- `people` mints records, and minting
    one here would put a person in the roster by the side door.

    Takes the ROSTER KEY and resolves it like every other entry point here (see
    `record_key`), so no caller has to know there are two vocabularies.
    """
    record_slug = record_key(store, roster_key)
    if record_slug is None:
        return False
    state = read_state(store, PEOPLE_STATE)
    if not state:
        return False
    roster = state.get("people")
    if not isinstance(roster, dict) or record_slug not in roster:
        return False
    record = roster[record_slug]
    if not isinstance(record, dict):
        return False
    record["receptivity"] = {k: dict(v) for k, v in counts.items()}
    #: BRIEF 552: `mind.people` is also the brain's (sightings, notes, a
    #: withdrawn fact): a compare-and-set, re-run from the read if it moved.
    save_guarded(store, PEOPLE_STATE, state, writer=PEOPLE_WRITER)
    return True


def sd(alpha: float, beta: float) -> float:
    """Beta's standard deviation, for the threshold's own reasoning and for a census."""
    total = alpha + beta
    return math.sqrt(alpha * beta / (total * total * (total + 1.0)))


__all__ = [
    "KINDS",
    "NEGATIVE",
    "NEUTRAL",
    "POSITIVE",
    "VERDICTS",
    "SOCIAL_SOURCE",
    "OUTCOME_EVENT",
    "CURSOR_STATE",
    "fold",
    "nightly",
    "register_faculties",
    "KIND_ANSWERED",
    "KIND_INITIATED",
    "NIGHTLY_DISCOUNT",
    "PER_PERSON_ROWS",
    "PRIOR_ALPHA",
    "PRIOR_BETA",
    "discount",
    "empty",
    "identified",
    "mean",
    "posterior",
    "record_key",
    "sd",
    "update",
    "write_counts",
]


# ------------------------------------------------------------------ the fold


#: **A DELIBERATE DUPLICATE** of `brain.social.rows.SOURCE`, held equal by
#: `tests/rules/test_receptivity.py`. `mind` cannot import `brain` -- the dependency
#: runs the other way -- and `brain/row_keys.py` and `perception/row_keys.py` are the
#: same pair held the same way: a test, because a key spelled in two packages is only
#: honest while something asserts it.
SOCIAL_SOURCE = "social"
OUTCOME_EVENT = "social.outcome"

#: The cursor's own state row. NOT a field of a person's record: it is a fact about
#: this reader's progress through the ledger and not about anybody, and putting it in
#: a person's record would make a wipe of that person rewind the fold for everyone.
CURSOR_STATE = "mind.receptivity"
WRITER = "mind.receptivity"

#: One page of the read, and the most pages one run will walk. The pair bounds a
#: catch-up night without a blind `limit` that would silently drop the oldest rows --
#: 139.2b's count cap starving the mechanism it was meant to bound, which evicted the
#: oldest-seen want and in a round robin is always the next one offered.
PAGE = 500
MAX_PAGES = 40


def fold(store: Any, *, now: float) -> dict[str, Any]:
    """Read every unfolded `social.outcome` row into the posteriors. A count row.

    **THE ROWS ARE THE RECORD AND THIS IS A READER OF THEM.** A counter kept in the
    gate's process would be forgotten at a restart and would drift from what a census
    reads; the outcome rows exist, they carry the verdict and the posterior kind the
    act belonged to, and this folds them.

    **BY ROW ID, FROM A CURSOR, WHICH IS WHAT MAKES IT IDEMPOTENT.** `update` ADDS, so
    a fold that re-read a night it had already read would count it twice, and the
    nightly window catches up after a day the brain was down. A `ts` window would also
    put this reader in the ledger writer's clock domain, which is the crossing 139.3
    paid for (`told_silent_at` is wall, `Gate._clock` is monotonic); a row id is in
    nobody's clock. 0 means "not yet read", and the first run therefore folds the
    whole history once -- which is correct, not a catch-up, because no fold has ever
    run before it.

    **IT READS THE `event` COLUMN**, which migration 0016 indexes, rather than scanning
    the whole `social` source and filtering here: the source is dominated by
    `social.moment` ticks, so a capped scan would return a page of ticks and whatever
    outcomes happened to fall in it (`store.py:80-83`'s measured 94 percent).

    `verdict` is `positive`, `neutral` or `negative` and only the two opinions move a
    posterior (see `update`). `posterior` says which of the two the row belongs to --
    the writer puts `answered` on an answer and `initiated` on an initiation, never
    pooled. The CONTEXT cell is the act's rung, the only context today; a cell needs
    `PER_PERSON_ROWS` of its own before it is used, so adding a finer context later
    cannot make the robot act on three rows in a cell.
    """
    state = read_state(store, CURSOR_STATE) or {}
    try:
        cursor = int(state.get("cursor") or 0)
    except (TypeError, ValueError):
        cursor = 0
    folded = 0
    unidentified = 0
    neutral = 0
    unknown_kind = 0
    pages = 0
    highest = cursor
    counts_by_person: dict[str, dict[str, Any]] = {}
    while pages < MAX_PAGES:
        try:
            found = store.query("ledger", where={
                "source": SOCIAL_SOURCE, "event": OUTCOME_EVENT,
                "id": {">": highest}}, order="id asc", limit=PAGE)
        except Exception:  # noqa: BLE001 - a nightly read never kills the night
            log.warning("receptivity: the outcome rows could not be read",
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
            kind = str(payload.get("posterior") or "")
            if kind not in KINDS:
                #: A row from before the posterior was a parameter, or a writer
                #: that has not been taught the kinds. Counted, never guessed:
                #: filing it under either posterior would teach the wrong one.
                unknown_kind += 1
                continue
            who = payload.get("who")
            if not identified(who):
                #: An act about the room, or a face the tracker has not named.
                unidentified += 1
                continue
            verdict = str(payload.get("verdict") or "")
            if verdict == NEUTRAL:
                neutral += 1
                continue
            person = str(who)
            counts = counts_by_person.get(person)
            if counts is None:
                counts = _counts_for(store, person)
                for missing in KINDS:
                    if not isinstance(counts.get(missing), dict):
                        counts[missing] = empty()[missing]
                counts_by_person[person] = counts
            if payload.get("engaged"):
                #: BRIEF 632: its own cell, and nothing else.
                update(counts[kind], verdict=verdict, context=ENGAGED_CELL, cell_only=True)
            else:
                update(counts[kind], verdict=verdict,
                       context=_cell(payload.get("rung")))
            folded += 1
        if len(found) < PAGE:
            break
    written = sum(1 for person, counts in counts_by_person.items()
                  if write_counts(store, person, counts))
    #: THE CURSOR MOVES PAST EVERY ROW READ, including the ones no posterior took:
    #: a row with no identity behind it will not grow one, and leaving the cursor
    #: behind it would make every later night re-read it for ever.
    if highest != cursor:
        write_state(store, CURSOR_STATE, {"cursor": highest, "at": iso(now)},
                    writer=WRITER)
    return {"ok": True, "folded": folded, "people": len(counts_by_person),
            "written": written, "neutral": neutral, "unidentified": unidentified,
            "unknown_kind": unknown_kind, "pages": pages,
            "cursor": highest, "at": iso(now)}


def _cell(rung: Any) -> str:
    """The context cell's name for an act's rung, or "" when the row did not say."""
    try:
        return f"rung{int(rung)}"
    except (TypeError, ValueError):
        return ""


def nightly(store: Any, digest: Any, target_date: Any) -> dict[str, Any]:
    """The nightly pass: discount yesterday's counts, then fold the day's rows.

    **THE ORDER MATTERS AND IS THE OPPOSITE OF THE OBVIOUS ONE.** Discount FIRST, then
    fold: the day's own outcomes should count at full weight, and folding before
    discounting would shrink them on the night they arrived.

    Model-free, deterministic arithmetic over rows, so it calls no gateway and runs
    with no model at all -- which is why it is a Tier A faculty at order 97 beside
    `rhythm_fold`, and why its failure costs a night's learning and nothing else.
    """
    del digest, target_date
    now = time.time()
    discounted = discount_people(store)
    return {"discounted": discounted, **fold(store, now=now)}


@row_writer
def discount_people(store: Any) -> int:
    """The nightly's discount of every person's posteriors, one guarded run
    on `mind.people` (BRIEF 552: re-run from its read if the brain moved the
    row). Returns how many records were discounted."""
    state = read_state(store, PEOPLE_STATE) or {}
    people = state.get("people")
    discounted = 0
    if isinstance(people, dict):
        for record in people.values():
            if not isinstance(record, dict) or not isinstance(
                    record.get("receptivity"), dict):
                continue
            record["receptivity"] = discount(record["receptivity"])
            discounted += 1
        if discounted:
            save_guarded(store, PEOPLE_STATE, state, writer=PEOPLE_WRITER)
    return discounted


def register_faculties() -> None:
    """Register the nightly pass, as the other engines do.

    **THE NAME IS THE CONTRACT AND IT IS PLURAL.** `faculties.assemble` calls
    `register_faculties` by `getattr` and records "no register_faculties()" in
    `skipped()` for a module that spells it any other way -- it does not raise, so a
    singular name here would be a faculty that silently never ran, which is the
    unwired-entry-point shape this phase has now found seven times. The module's
    membership in `faculties.ENGINE_MODULES` is the other half, and neither alone is
    a registration.

    Order 97, just before `rhythm_fold`'s 98: both are deterministic folds over the
    day's rows that depend on nothing the night writes, so they sit together at the
    end where no model faculty is waiting on them.

    NO `deps`, although it writes into `people`'s records. Order 97 already puts it
    after `people` (50), and a hard dependency would make a model faculty's failure
    cost this deterministic fold for the night; the fold is correct in any order
    anyway, because `write_counts` refuses to mint a record and a person minted later
    simply keeps no counts until the next night.
    """
    from .nightly import Faculty, register

    register(Faculty(name="receptivity", run=nightly, timeout_s=60.0,
                     deps=(), tier="a", priority=2, order=97))
