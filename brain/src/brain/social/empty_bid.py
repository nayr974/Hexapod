"""BRIEF 367 (3b): a want-less act costs more the more of them there have just been.

Ryan, decision 141: "I'd like less bids with nothing to tell me then". The read
behind it: with him present the robot made 17.2 bids an hour and 16.0 of them
had no want, because rung 2's cost (3.0) is cleared by a fresh curiosity's value
(salience 0.5 x 8 = 4.0) with no pressure at all. This is the arithmetic, not a
door: every want-less act DELIVERED adds `BRAIN_SOCIAL_EMPTY_BID_COST` (1.0) to
the cost of the next want-less act aimed the same way, each decaying with
`BRAIN_SOCIAL_EMPTY_BID_COST_HALF_LIFE_S` (1200 s, 20 min). A first glance is as
cheap as before; a run of them is not. An act WITH a want pays nothing here.

**WHO A WANT-LESS ACT IS AIMED AT, AND WHY THE KEY CANNOT BE ESCAPED.** The live
act rows do not always name one person for one person: on 2026-11-01 a rung-2
act read `who: null` with its opening's `who: "anon:450ed9"` (Ryan's own face
re-entering under its anonymous key), and an act of the same kind 50 minutes
earlier read `who: "id:Ryan"`. A counter keyed literally on `who` would let the
null and the anon acts escape it, and the run would never get expensive. And the
anon-to-id link is not dependable at this layer: `MomentTask._apply_migrations`
documents that 52 % of perception's migrations go DOWN the key ladder and that a
`retired_from` row does not say its direction. So the rule does not depend on it:

* THE KEY is the act's `who` when it is a NAMED key (`id:<name>`); else the
  opening's `who` when that is named; else the ROOM. A null, an `anon:`, a
  `tr:` or a diarizer tag is the ROOM.
* THE LOAD a named key pays is its own counter PLUS the room's; the load the
  ROOM pays is EVERY counter. So an act aimed at nobody in particular sees every
  act there has been, and an act aimed at a named person sees every act that
  could have been aimed at him without his name on it. The only acts that do
  not see each other are two different NAMED people's, which is the per-person
  term the brief asks for.

The ledger is process memory on the `Moment` (shared by the gate and the
answerer), pruned as it decays; a restart forgets at most a few minutes' worth.

**BRIEF 374: A WANT-LESS BID NOT TAKEN UP MAKES THE NEXT ONE DEARER.** The
evening read of 2026-11-06: 41 of 44 delivered acts want-less, 9.1 an hour with
him present, almost none taken up. The term above prices a run, and every
`cost` refusal it causes banks PRESSURE on that want (design 3.4, 139.2), so
the drive bought the next bid back about seven minutes later every time -- the
last one (04:07:41Z) at value 2.47 + pressure 1.36 = act_p 3.83 against a floor
of 3.0 + 0.573 = 3.57. So the term gets a second part, THE RUN'S HOLD, and no
second mechanism: each want-less bid DELIVERED is a STEP of a run, and until
the step's SPACING has passed since the last one, the next want-less bid's
empty-bid term carries `RUN_HOLD_COST` -- a price above anything a wordless want
can reach, so the refusal is `cost` and pressure still accrues, and the bid goes
as soon as the spacing is out. The spacing is `RUN_FIRST_SPACING_S` (7.5 min)
doubling per step, AT LEAST twice the gap before it, held at
`RUN_SPACING_CAP_S` (60 min). The run is ONE, the room's: almost every live
want-less act is `who: null`, and what resets it -- his taking a bid up
(`RESET_TAKE_UP`), his addressing the robot (`RESET_ADDRESSED`), a new arrival
(`RESET_ARRIVAL`) -- is read by the gate off the rows that say so. A night's
absence decays it a step per `RUN_STEP_DECAY_S`. A bid with something to say
pays nothing here, as before. Constants, not knobs: the brief asks for no env
switch.
"""

from __future__ import annotations

import math
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

#: The knobs (decision 83: numbers, no doors). Read at CALL time so `/health`
#: reports the running child's values.
COST_ENV = "BRAIN_SOCIAL_EMPTY_BID_COST"
HALF_LIFE_ENV = "BRAIN_SOCIAL_EMPTY_BID_COST_HALF_LIFE_S"
DEFAULT_COST = 1.0
DEFAULT_HALF_LIFE_S = 1200.0

#: The one key for everything that is not a named person.
ROOM = "room"

#: Below this a counter's entry is forgotten: 1/1000 of one act's term.
PRUNE_BELOW = 1e-3


def _env_float(name: str, default: float, env: Mapping[str, str] | None, *,
               minimum: float, strict: bool) -> float:
    source = os.environ if env is None else env
    raw = str(source.get(name) or "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    if not math.isfinite(value):
        return default
    ok = value > minimum if strict else value >= minimum
    return value if ok else default


def cost(env: Mapping[str, str] | None = None) -> float:
    """`BRAIN_SOCIAL_EMPTY_BID_COST`, default 1.0. 0 is allowed and turns the
    term off; a negative or unparsable value is the default."""
    return _env_float(COST_ENV, DEFAULT_COST, env, minimum=0.0, strict=False)


def half_life_s(env: Mapping[str, str] | None = None) -> float:
    """`BRAIN_SOCIAL_EMPTY_BID_COST_HALF_LIFE_S`, default 1200. Must be > 0."""
    return _env_float(HALF_LIFE_ENV, DEFAULT_HALF_LIFE_S, env, minimum=0.0,
                      strict=True)


def knobs() -> dict[str, float]:
    """The two numbers, for `/health.social.bid_economy`."""
    return {"empty_bid_cost": cost(), "empty_bid_half_life_s": half_life_s()}


def _named(who: Any) -> str | None:
    text = who.strip() if isinstance(who, str) else ""
    return text if text.startswith("id:") and len(text) > 3 else None


def key_for(who: Any, opening_who: Any = None) -> str:
    """The rule above: a named act key, else a named opening key, else ROOM."""
    return _named(who) or _named(opening_who) or ROOM


def term(ledger: Iterable[tuple[str, float]], key: str, *, now: float) -> float:
    """The extra cost a want-less act aimed at `key` pays at `now`."""
    per = cost()
    if per <= 0.0:
        return 0.0
    half = half_life_s()
    total = 0.0
    for got, at in ledger:
        if key != ROOM and got not in (key, ROOM):
            continue
        age = max(0.0, float(now) - float(at))
        total += per * 0.5 ** (age / half)
    return total


def prune(ledger: list[tuple[str, float]], *, now: float) -> list[tuple[str, float]]:
    """Drop the entries whose share has decayed below `PRUNE_BELOW`."""
    half = half_life_s()
    return [(k, at) for k, at in ledger
            if 0.5 ** (max(0.0, float(now) - float(at)) / half) >= PRUNE_BELOW]


# ---------------------------------------------------------------- 374: the run

#: The spacing after the run's FIRST unanswered want-less bid: the read's own
#: "about 7 minutes now", made a floor. Each step doubles it.
RUN_FIRST_SPACING_S = 450.0
#: "held at 60": the spacing never exceeds an hour.
RUN_SPACING_CAP_S = 3600.0
#: THE HOLD'S PRICE, added to the empty-bid term while the spacing runs. Above
#: anything a wordless want can reach -- gain 1.25 x (a curiosity's 8.0 + route's
#: pressure cap 20.0) is 35 -- so it refuses as `cost`, and the want's pressure
#: keeps accruing for the moment the spacing is out.
RUN_HOLD_COST = 100.0
#: A night's absence: the run loses a step for each two hours with no want-less
#: bid delivered, so a run of four is gone in eight.
RUN_STEP_DECAY_S = 7200.0

#: What ended a run, in the order the gate tests them.
RESET_TAKE_UP = "take_up"
RESET_ADDRESSED = "addressed"
RESET_ARRIVAL = "arrival"
RESETS: tuple[str, ...] = (RESET_TAKE_UP, RESET_ADDRESSED, RESET_ARRIVAL)

#: `/health.social.moment.empty_bid_run`, in order.
RUN_HEALTH_FIELDS: tuple[str, ...] = ("step", "spacing_s", "hold_left_s", "hold_cost",
                                      "last_at", "last_gap_s", "reset_by", "reset_at",
                                      "resets")


@dataclass
class Run:
    """The room's run of want-less bids delivered and not taken up (374)."""

    step: int = 0
    last_at: float | None = None
    last_gap_s: float | None = None
    reset_by: str = ""
    reset_at: float | None = None
    resets: dict[str, int] = field(default_factory=lambda: dict.fromkeys(RESETS, 0))


def _decayed(run: Run, now: float) -> tuple[int, float | None, float]:
    """`(step, last gap, idle)` as of `now`, a step lost per `RUN_STEP_DECAY_S`."""
    if run.step <= 0 or run.last_at is None:
        return 0, None, 0.0
    idle = max(0.0, float(now) - float(run.last_at))
    lost = int(idle // RUN_STEP_DECAY_S)
    step = max(0, run.step - lost)
    gap = None if run.last_gap_s is None or step == 0 else run.last_gap_s / 2 ** lost
    return step, gap, idle


def spacing_s(step: int, last_gap_s: float | None = None) -> float:
    """The quiet a run at `step` asks for before the next want-less bid: the
    first spacing doubled per step, at least twice the last gap, capped."""
    if step <= 0:
        return 0.0
    want = RUN_FIRST_SPACING_S * 2.0 ** (step - 1)
    if last_gap_s is not None:
        want = max(want, 2.0 * float(last_gap_s))
    return min(RUN_SPACING_CAP_S, want)


def run_state(run: Run, *, now: float) -> dict[str, Any]:
    """The run as of `now`: its step, its spacing and the hold still owed."""
    step, gap, idle = _decayed(run, now)
    spacing = spacing_s(step, gap)
    left = max(0.0, spacing - idle) if step else 0.0
    return {"step": step, "spacing_s": round(spacing, 3), "hold_left_s": round(left, 3),
            "hold_cost": RUN_HOLD_COST,
            "last_at": None if run.last_at is None else round(run.last_at, 3),
            "last_gap_s": None if run.last_gap_s is None else round(run.last_gap_s, 3),
            "reset_by": run.reset_by or None,
            "reset_at": None if run.reset_at is None else round(run.reset_at, 3),
            "resets": dict(run.resets)}


def hold(run: Run, *, now: float) -> float:
    """The run's part of the empty-bid term at `now`: `RUN_HOLD_COST` while the
    spacing is still owed, else 0."""
    return RUN_HOLD_COST if run_state(run, now=now)["hold_left_s"] > 0.0 else 0.0


def note_run(run: Run, *, now: float) -> None:
    """A want-less bid was DELIVERED at `now`: the run takes a step."""
    step, _gap, idle = _decayed(run, now)
    run.last_gap_s = idle if step > 0 else None
    run.step = step + 1
    run.last_at = float(now)


def reset_run(run: Run, cause: str, *, at: float) -> bool:
    """End the run for `cause` (one of `RESETS`). Returns whether one was going."""
    if run.step <= 0:
        return False
    run.step, run.last_gap_s = 0, None
    run.reset_by, run.reset_at = str(cause), float(at)
    run.resets[cause] = run.resets.get(cause, 0) + 1
    return True


def has_want(candidate: Any) -> bool:
    """Whether a candidate is FOR something it would say: an agenda item.

    An agenda candidate carries a subject or a keyed note to say (its `meta`'s
    `agenda_id`, `subject`, or the source itself); a curiosity, rhythm or mull
    candidate is a CAUSE and not a want. Decided on the candidate the gate is
    handed, because the gate decides before the act resolves the words.
    """
    if str(getattr(candidate, "source", "") or "") == "agenda":
        return True
    meta = getattr(candidate, "meta", None) or {}
    return bool(str(meta.get("agenda_id") or "") or str(meta.get("subject") or ""))


__all__ = ["COST_ENV", "DEFAULT_COST", "DEFAULT_HALF_LIFE_S", "HALF_LIFE_ENV",
           "RESETS", "RESET_ADDRESSED", "RESET_ARRIVAL", "RESET_TAKE_UP",
           "ROOM", "RUN_FIRST_SPACING_S", "RUN_HEALTH_FIELDS", "RUN_HOLD_COST",
           "RUN_SPACING_CAP_S", "RUN_STEP_DECAY_S", "Run", "cost", "half_life_s",
           "has_want", "hold", "key_for", "knobs", "note_run", "prune", "reset_run",
           "run_state", "spacing_s", "term"]
