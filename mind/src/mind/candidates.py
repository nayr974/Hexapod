"""TASK 136, plan D1: a candidate the robot could raise, and the pressure behind it.

WHAT A CANDIDATE IS. One thing a faculty would like to do, with everything the
moment's gate needs to decide whether to do it now: who it is about, what it is
worth, the LOWEST rung that would carry it, how long it stays worth doing, and
whether it is an obligation. Nothing else -- in particular **no words**: a
candidate is not a sentence, and at rungs 0 to 3 nothing is ever said.

WHY A WRAPPER AND NOT A DICT. Two faculties produce these (`curiosity` and
`rhythm` today, more later) and one gate consumes them; a dict would let each
side spell the fields its own way, which is the fault this repo has paid for in
eleven invented keys. The dataclass is the contract, and `as_row` is the one
place it becomes a row.

THE PRESSURE IS ROUTE'S, NOT A SECOND IMPLEMENTATION. `route.decay_pressure` and
`route.add_pressure` already carry rule 126/127's 300 s half-life, the 0.05 floor
and the 20.0 cap, and this module imports them rather than restating the numbers:
two spellings of a decay is how the two halves drift apart, and the live loop
already uses route's.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from .route import (
    PRESSURE_CAP,
    PRESSURE_FLOOR,
    PRESSURE_HALFLIFE_S,
    add_pressure,
    decay_pressure,
)

#: The lowest rung a candidate can ask for, and the highest this task builds.
#: Rungs 4 and 5 are SPEECH and are phase E: a candidate may name them, and the
#: gate refuses them while they do not exist, which is a refusal with a reason
#: rather than a silence.
RUNG_MIN = 0
RUNG_MAX_BUILT = 3

#: How long a candidate stays worth doing if nothing acts on it. The plan's own
#: default for the held queue is 900 s; a candidate may ask for less (a greeting
#: is stale in a minute) and never for more, because the queue's TTL is the
#: ceiling and a candidate that outlived the queue would be unreachable anyway.
SHELF_LIFE_S = 900.0

#: The queue's shape, from plan D1: five, oldest dropped, flushed at the next
#: opening with the gates RE-CHECKED -- a held candidate is a thing that was
#: worth doing then, and the gate it passed may not pass now.
QUEUE_CAP = 5
QUEUE_TTL_S = 900.0


@dataclass(frozen=True)
class Candidate:
    """One thing a faculty would like to do. Immutable; the gate decides.

    `value` is the faculty's own worth in the gate's units and is not normalised
    here: normalising in the producer would hide which faculty is loud, and the
    gate's `drive = max(0, value + pressure - dampers)` is where they meet.

    `obligation` BYPASSES THE QUEUE (plan D1). An obligation is something the
    robot said it would do, and holding one behind four curiosities until an
    opening is how a promise quietly becomes a lie.
    """

    source: str
    target: str | None
    value: float
    lowest_rung: int
    shelf_life_s: float = SHELF_LIFE_S
    obligation: bool = False
    #: The faculty's own reason, as a SLUG and never a sentence: it rides the act
    #: row's `why`, and a row under `source='social'` carries no words.
    why: str = ""
    meta: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not RUNG_MIN <= self.lowest_rung:
            raise ValueError(f"lowest_rung below {RUNG_MIN}: {self.lowest_rung}")
        if self.shelf_life_s > QUEUE_TTL_S:
            raise ValueError(
                f"shelf_life_s {self.shelf_life_s} exceeds the queue's TTL "
                f"{QUEUE_TTL_S}: a candidate that outlives the queue is unreachable")

    def expired(self, *, age_s: float) -> bool:
        return age_s >= self.shelf_life_s

    def as_row(self) -> dict[str, Any]:
        """The held queue's entry. Counts, slugs and numbers; never words."""
        return {"source": self.source, "target": self.target,
                "value": round(float(self.value), 4),
                "lowest_rung": int(self.lowest_rung),
                "shelf_life_s": round(float(self.shelf_life_s), 1),
                "obligation": bool(self.obligation), "why": self.why}


def hold(queue: list[dict[str, Any]], candidate: Candidate, *,
         now: float) -> list[dict[str, Any]]:
    """Put a candidate on the held queue. Cap 5, the OLDEST dropped.

    An obligation is not held at all -- the caller flushes it immediately -- so
    this never sees one; `hold` raising on it would be a second place that knows
    the rule, and the assertion lives in the gate's own test instead.
    """
    entry = candidate.as_row() | {"held_at": round(float(now), 3)}
    kept = [e for e in queue if not _entry_expired(e, now=now)]
    kept.append(entry)
    #: THE OLDEST GOES, not the cheapest: a queue that dropped by value would
    #: starve a quiet candidate for ever, and the TTL already removes the stale.
    return kept[-QUEUE_CAP:]


def from_row(entry: Mapping[str, Any]) -> Candidate | None:
    """A held entry back to a `Candidate`, or None if the row cannot make one.

    TASK 139. The held queue stores `as_row()`'s dict, and D1's rule is that a flushed
    candidate has EVERY GATE RE-CHECKED -- which means the gate has to be handed a
    candidate again, not a row. Without this the flush would either re-implement the
    gate's reads against a dict (two spellings of one shape) or skip the re-check,
    which is the half of the rule that matters: a candidate that was worth doing then
    may not pass now.

    None rather than an exception: a row written by an older build is a thing to drop,
    not a reason for an opening to fail.
    """
    try:
        shelf = entry.get("shelf_life_s")
        return Candidate(
            source=str(entry.get("source") or ""),
            target=entry.get("target") if isinstance(entry.get("target"), str) else None,
            value=float(entry.get("value") or 0.0),
            lowest_rung=int(entry.get("lowest_rung") or 0),
            shelf_life_s=float(shelf) if isinstance(shelf, (int, float)) else SHELF_LIFE_S,
            obligation=bool(entry.get("obligation")),
            why=str(entry.get("why") or ""))
    except (TypeError, ValueError):
        return None


def due(queue: list[dict[str, Any]], *, now: float) -> list[dict[str, Any]]:
    """The queue's live entries, oldest first -- the flush order (plan D1)."""
    return [e for e in queue if not _entry_expired(e, now=now)]


def _entry_expired(entry: Mapping[str, Any], *, now: float) -> bool:
    held_at = entry.get("held_at")
    if not isinstance(held_at, (int, float)):
        return True                      # an entry with no stamp cannot be aged
    age = now - float(held_at)
    shelf = entry.get("shelf_life_s")
    bound = float(shelf) if isinstance(shelf, (int, float)) else QUEUE_TTL_S
    return age >= min(bound, QUEUE_TTL_S)


__all__ = [
    "PRESSURE_CAP",
    "PRESSURE_FLOOR",
    "PRESSURE_HALFLIFE_S",
    "QUEUE_CAP",
    "QUEUE_TTL_S",
    "RUNG_MAX_BUILT",
    "RUNG_MIN",
    "SHELF_LIFE_S",
    "Candidate",
    "add_pressure",
    "decay_pressure",
    "due",
    "from_row",
    "hold",
]
