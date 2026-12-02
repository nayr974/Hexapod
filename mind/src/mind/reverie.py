"""Reverie: the second arm-and-fire faculty, on loom's mechanism.

`docs/rules/mind-faculties.md` s10.1 gives loom and reverie one table; s10's
own table gives them different knobs, refractories, phase offsets and arm
caps. `mind/loom.py` holds the mechanism and the reasons; this module is the
row (`inner_voice.py:420-425,485-488,737-741`).

Where it differs from loom, and why the numbers are what they are:

| | loom | reverie |
|---|---|---|
| refractory | 900 s | **1500 s** |
| first-fire offset | 0 | **300 s** |
| live arms | 4 | **3** |
| opportunity refractory | 10800 s | 10800 s |

The offset exists so "equal cadences don't align and stampede the 35B after a
restart" (`inner_voice.py:695-697`, P0.3 2026-06-30); reverie's 300 s is the
second of the five phases, and `mind.residents.due` is where it is enforced.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date
from typing import Any

from . import residents
from .common import DEFAULT_TZ, StoreLike, spelled
from .labels import SEEABLE_WATCH_LINE
from .loom import WATCH_TERMS_MAX, Pass, Spec, apply, prepare
from .loom import agenda_items as _agenda_items
from .loom import tick as _tick

WRITER = "mind.reverie"

#: `inner_voice.py:420-425,485-488,737-741`.
REFRACTORY_S = 1500.0
OFFSET_S = 300.0
#: BRIEF 590: no arm cap (it was 3; `mind.loom`'s note).

#: **TWO DAYS, AND SHORTER THAN LOOM'S FIVE ON PURPOSE** (task 178). Reverie is
#: the drifting half -- "what it reminds you of, what it might become, what you
#: would want to notice next time", this module's own SYSTEM text -- so its arm
#: is a WISH, and a wish nobody acted on in two days has been answered by
#: silence. Loom's is a realisation about a pattern in the lived record and
#: keeps for the 5 days that record spans. 172,800 s is also preoccupation's
#: `ARM_TTL_S`, and that is the precedent being followed rather than a
#: coincidence: preoccupation's arms are wishes too.
#:
#: Measured before the fix (gx10-1, 2026-10-14): 3 of 3 arms held since
#: 2026-10-02, three thoughts per thirty days. Turnover at the cap now: 3 arms
#: per 2 days, about 45 per 30 days.
ARM_TTL_S = 172800.0
#: BRIEF 484: no longer a window that refuses; `mind.pursuit` reads it as the
#: half-life of the last opportunity's pressure.
OPPORTUNITY_REFRACTORY_S = 10800.0
#: Code default False for `iv_reverie_enabled` (2026-06-30); arch.md s3.9's
#: "have since earned arm-and-fire voice paths" is the live value the port
#: takes as its default. `iv_reverie_writeback` is True in code.
ENABLED_DEFAULT = True
WRITEBACK_DEFAULT = True
TIER = "b"
PRIORITY = 1

SYSTEM = (
    "You are the drifting part of a robot's mind. "
    #: BRIEF 697 B (2): the beats by who, and the sentence in its voice.
    + residents.BEATS_ARE + " "
    "Let one of them open outward -- what it reminds you of, what it might "
    "become, what you would want to notice next time. Answer with ONE such "
    "thought in a sentence, the ids of the beats it rests on, and up to "
    f"{spelled(WATCH_TERMS_MAX)} "
    "watch terms taken from those beats. Cite only ids you were given. If "
    "nothing opens, answer with an empty realization. "
    + residents.THOUGHT_LINE + " "
    #: BRIEF 740 (5): in "I", and what it is about, in the same call.
    + residents.REALISE_LINE + " "
    #: 697 B, planning's ruling: the line to him, asked separately.
    + residents.TO_HIM_LINE
    #: BRIEF 449 RULING (11): a watch term the camera can see, when it can.
    + SEEABLE_WATCH_LINE
)

#: Migration 0008 gave reverie its own `ledger.source`; `mind.loom`'s shared
#: write sites take it from `spec.name`, which is this Spec's name.
REVERIE = Spec(
    name="reverie",
    prefix="reverie-",
    refractory_s=REFRACTORY_S,
    offset_s=OFFSET_S,
    opportunity_refractory_s=OPPORTUNITY_REFRACTORY_S,
    arm_ttl_s=ARM_TTL_S,
    system=SYSTEM,
    writer=WRITER,
    enabled_default=ENABLED_DEFAULT,
    writeback_default=WRITEBACK_DEFAULT,
    tier=TIER,
    priority=PRIORITY,
)


def tick(
    store: StoreLike,
    now: float,
    *,
    ask: Callable[[Pass], Mapping[str, Any] | None] | None = None,
) -> dict[str, Any]:
    return _tick(store, now, ask=ask, spec=REVERIE)


def agenda_items(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ) -> list[Any]:
    """TASK 137 E1: loom's implementation with reverie's own Spec and arm prefix.

    The same delegation `tick` above uses, and for the same reason: the mechanism
    is one and the Spec is the difference. Reverie's arms are `reverie-*`, capped
    at 3 rather than 4, which `live_arms` reads off the prefix.
    """
    return _agenda_items(store, now=now, tz=tz, spec=REVERIE)


def nightly(store: StoreLike, digest_ctx: Any, day: date) -> dict[str, Any]:
    from .loom import nightly_for

    return nightly_for(store, day, REVERIE)


def register_faculties() -> None:
    from .nightly import Faculty, register

    #: No rule gives this faculty a wall cap: it ran on an inner-voice daemon
    #: thread with none at all. s10's 1500 s (inner_voice.py:420-425) is its refractory,
    #: the gap between passes, not a kill, and the nightly half is
    #: deterministic -- arm expiry and a count -- so 60 s is this pass's own
    #: number.
    register(
        Faculty(name="reverie", run=nightly, timeout_s=60.0, tier=TIER, priority=PRIORITY)
    )


__all__ = [
    "ENABLED_DEFAULT",
    "OFFSET_S",
    "OPPORTUNITY_REFRACTORY_S",
    "PRIORITY",
    "REFRACTORY_S",
    "REVERIE",
    "SYSTEM",
    "TIER",
    "WRITEBACK_DEFAULT",
    "Pass",
    "apply",
    "nightly",
    "prepare",
    "register_faculties",
    "tick",
]
