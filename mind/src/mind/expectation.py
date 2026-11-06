"""TASK 311: expectation on the agenda -- the sixth writer, and a read-only one.

`docs/architecture/personality.md` 2.4, verbatim: rhythm's deviations and
prediction's surprise "feed the agenda (6) and the inner life (4), **never
speech directly**". This module is the agenda half; `brain/mind_loop/
inner_life.py`'s `expectation` trigger is the other.

**IT WRITES NOTHING AND THAT IS THE DESIGN, NOT AN OVERSIGHT.** Two state rows
go in (`rhythm.NOW_STATE`, `predict.STATE`) and `agenda.Item`s come out;
`agenda.collect` is what persists, logs and sweeps them. A module that also
wrote a row of its own would be a second record of the same event -- rhythm
already writes a `deviation` ledger row per new occurrence and predict writes
its consumable every run -- and it would be a path out of here that is not the
agenda. `tests/rules/test_expectation_reaches_the_mind.py` asserts the absence
over the SOURCE, by AST, because a test that merely observed no rows on one
fixture would be green against a write on a branch it did not drive.

**WHY THE TWO SOURCES SHARE ONE ORIGIN.** A deviation ("usually here by now")
and a surprise ("music started, and I gave that 0.04") are one thing to the
agenda: the robot's own reading of the day departing from what it expected.
Two origins would be two prices and two shelves for one kind of want, and 2.4
names them as one pair with one destination.

**THE SHELF IS 1800 s AND IT IS DELIBERATELY NOT AN ARM'S TTL.** Task 310 gave
loom and reverie their ARM's life (5 d, 2 d) in `agenda.SHELF_LIFE_S` because
those faculties HAVE arms and a shorter shelf was expiring the item under a
still-live arm, which reset the same-day raised rule (results 309). This
faculty arms nothing. A deviation is a LEVEL that `rhythm.tick` rewrites every
minute for as long as the day departs from the baseline, and a surprise is
fresh for `predict.SURPRISE_FRESH_S` (360 s). So the bound here answers a
different question -- "is this still CURRENT enough to be worth raising" -- and
half an hour is the answer: a deviation nobody could raise in thirty minutes
has been overtaken by the day. It is longer than the surprise's own freshness
and than `agenda.collect`'s ten-minute cadence on purpose, so an item is never
swept between the ticks that could raise it; and while the deviation persists,
`collect`'s keyed upsert re-offers the same ident and the shelf starts again,
which is the same want and not a new one.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from . import agenda, predict, rhythm
from .common import DEFAULT_TZ, StoreLike, as_float, read_state

#: The origin, declared in `agenda.VALUE_BY_ORIGIN` (5.0) and
#: `agenda.SHELF_LIFE_S` (1800 s). Named here so the writer and the tables
#: cannot drift to two spellings, which is what `test_agenda_origins_declared`
#: exists to catch.
ORIGIN = "expectation"

#: WHICH OPENING EACH DEVIATION KIND SUITS. The keys are rhythm's four, and
#: `moment_for` below falls back to `MOMENT_ANY` for a kind this table has not
#: heard of -- a fifth kind is a moment nobody chose, never a crash and never a
#: silently dropped item.
#:
#: * `absence_unexpected` ("usually here by now") -> ANY. There is nobody in
#:   the room to pick an opening for. Naming one would be an item waiting for a
#:   moment that cannot arrive while the thing it is about is true.
#: * `presence_unexpected` ("here, and usually not at this hour") -> ARRIVAL.
#:   The deviation IS somebody being here, and `arrival` is the opening that
#:   exists because they came in.
#: * `music_absent` / `music_unusual` -> ACTIVITY_CHANGE. Music starting where
#:   there usually is none, or stopping where there usually is some, is an
#:   activity change and is named as one. NOT `ambient_gate`, which is the
#:   opening for a room with no conversation in it: remarking on the music to
#:   nobody is talking at the room, which is loom's reason for refusing the
#:   same opening for its realizations.
#:
#: **BRIEF 376: ARRIVAL AND ACTIVITY_CHANGE ARE NOT ASKED AT.** The one raiser
#: asks the agenda at an attentive episode or `any` (`agenda.RAISE_MOMENTS`),
#: so the reasoning above names openings an item could never be raised at, and
#: `Item` now refuses them. Each of the three is `any` until a raiser asks at
#: its opening; the table stays, so that day is one line per kind.
MOMENT_BY_KIND: dict[str, str] = {
    "presence_unexpected": agenda.MOMENT_ANY,
    "absence_unexpected": agenda.MOMENT_ANY,
    "music_absent": agenda.MOMENT_ANY,
    "music_unusual": agenda.MOMENT_ANY,
}

#: A SURPRISE SUITS AN ATTENTIVE EPISODE, for loom's reason in loom's words: it
#: is one connection the robot made between what it expected and what happened,
#: and saying it to a person who is not attending is talking at the room.
SURPRISE_MOMENT = agenda.MOMENT_ATTENTIVE


def moment_for(kind: Any) -> str:
    """The opening a deviation kind suits. `MOMENT_ANY` for an unknown kind."""
    return MOMENT_BY_KIND.get(str(kind or ""), agenda.MOMENT_ANY)


def ripened(store: StoreLike) -> list[dict[str, Any]]:
    """The RIPENED deviations on `mind.rhythm_now`, oldest `first_seen` first.

    The ripening is rhythm's own confidence gate (rule 157, 600 s by kind), so
    this reads the `deviations` list and never `deviations_raw` and never
    compares again -- the same rule `moment._rhythm_candidates` follows, and
    for the ruled reason (2026-10-03): a second comparator here would bypass
    the gate the first one exists to apply.
    """
    row = read_state(store, rhythm.NOW_STATE) or {}
    entries = row.get("deviations")
    if not isinstance(entries, (list, tuple)):
        return []
    out = [dict(e) for e in entries
           if isinstance(e, Mapping) and e.get("kind") and e.get("text")]
    return sorted(out, key=lambda e: as_float(e.get("first_seen"), 0.0))


def fresh_surprise(store: StoreLike, *, now: float) -> dict[str, Any] | None:
    """The consumable's surprise if it is still fresh, else None.

    **THE FRESHNESS IS RE-CHECKED HERE AND THAT IS NOT BELT AND BRACES.**
    `predict.consumable` applies the same `SURPRISE_FRESH_S` bound when it
    WRITES, but what it writes is a state row that stands until the next run:
    a surprise that was fresh at 09:00 is still on the row at 09:30, and a
    reader that trusted the writer's gate would offer the forecaster's
    six-minute event half an hour later. The bound is `predict`'s constant,
    imported and never typed.
    """
    row = (read_state(store, predict.STATE) or {}).get("consumable")
    if not isinstance(row, Mapping):
        return None
    surprise = row.get("surprise")
    if not isinstance(surprise, Mapping) or not surprise.get("event"):
        return None
    ts = as_float(surprise.get("ts"), 0.0)
    if not ts or now - ts > predict.SURPRISE_FRESH_S:
        return None
    return dict(surprise)


def agenda_items(store: StoreLike, *, now: float,
                 tz: str = DEFAULT_TZ) -> list[agenda.Item]:
    """One `Item` per ripened deviation and one per fresh surprise.

    **THE SUBJECT IS THE ENTRY'S OWN WORDS, PREFIXED BY ITS KIND**, which is
    what makes `ident()` de-duplicate per (kind, text): the id is
    `origin:target:slug(subject)[:48]`, so a subject of the kind alone would
    fold two different readings of one kind into one item, and a subject of the
    text alone would fold two kinds that happened to share a wording.

    Words and not a slug, which is the deviation's own prose and the brief's
    instruction. `agenda.py`'s "NO WORDS" rule is about RYAN'S phrasing
    reaching a second place -- an intention's `quote` -- and these sentences
    are the robot's own, generated by `rhythm.compare` from a closed set of
    four and by `predict` from a closed event vocabulary. Nothing a person said
    can reach this subject.

    `tz` is taken and unused: this faculty has no day boundary of its own (the
    shelf is half an hour and the deviation's own day is rhythm's), and the
    parameter is in the signature because `agenda.collect` calls every writer
    with it. Declared here rather than swallowed by a `**kwargs`, so a reader
    can see that it is not consulted.
    """
    del tz
    out: list[agenda.Item] = []
    for entry in ripened(store):
        kind = str(entry.get("kind"))
        text = str(entry.get("text"))
        out.append(agenda.Item(
            subject=f"{kind} {text}",
            origin=ORIGIN,
            #: UNTARGETED. A deviation is about the DAY, not about a person --
            #: `rhythm.compare` works over presence counts and music, and the
            #: row carries no identity at all. An item aimed at somebody the
            #: comparator never named would be an invented target.
            target=None,
            best_moment=moment_for(kind),
            why=ORIGIN,
        ))
    surprise = fresh_surprise(store, now=now)
    if surprise is not None:
        event = str(surprise.get("event"))
        out.append(agenda.Item(
            subject=f"surprise {event}",
            origin=ORIGIN,
            target=None,
            best_moment=SURPRISE_MOMENT,
            why=ORIGIN,
        ))
    return out


__all__ = [
    "MOMENT_BY_KIND",
    "ORIGIN",
    "SURPRISE_MOMENT",
    "agenda_items",
    "fresh_surprise",
    "moment_for",
    "ripened",
]
