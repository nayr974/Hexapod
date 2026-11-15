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

The ledger lives on the `Moment` (shared by the gate and the answerer), pruned
as it decays. The RUN below is kept in `state.social.empty_bid_run` (BRIEF 387),
and since BRIEF 389 so is this ledger, beside the run as the row's `recent`:
a restart that forgot it priced the next want-less act as the first.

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


# ------------------------------------------------- 387: the run survives a restart

#: BRIEF 387: the run's own state row. Until 387 the run was process memory, so
#: each of the nine restarts of 2026-11-06 began at step 0 and was followed by a
#: bid burst (3 acts inside 0.2 s at 17:21:01Z). Written on every change (a
#: step, a reset) and read once when the `Moment` is built.
RUN_STATE_KEY = "social.empty_bid_run"
RUN_STATE_EVENT = "social.empty_bid_run"
#: The row's fields: the run itself, wall-clock stamps throughout, so a new
#: process ages it by the same clock it was written in.
RUN_STATE_FIELDS: tuple[str, ...] = ("event", "step", "last_at", "last_gap_s",
                                     "reset_by", "reset_at", "resets", "recent")
#: BRIEF 389: the 367 term's own ledger, `[key, wall]` per delivered want-less
#: act still above `PRUNE_BELOW`, kept on the run's row BESIDE the run. Until
#: 389 it was process memory, so a restart priced the next want-less act as if
#: none had been made: a burst the room would notice. Bounded by the prune and,
#: for a row written by anything else, by this cap on what is taken up.
RECENT_MAX = 64

#: BRIEF 387: no want-less bid is DELIVERED in this long after boot, while the
#: room is re-read (the scene, the roster and the run itself are all being
#: taken up again). A rule refusal (`booting`), so it banks no pressure and
#: epsilon cannot override it.
#: BRIEF 486: KEPT (class c): it protects the BOOT -- the scene, the roster
#: and the run are being re-read, and a want-less act priced off a half-read
#: room is the burst 387 named.
BOOT_HOLD_S = 60.0
BOOT_REFUSAL = "booting"


def boot_hold_left(booted_at: float | None, now: float) -> float:
    """Seconds left of the boot hold at `now`, or 0. PURE.

    BRIEF 389: ONE rule for every door a want-less act goes through -- the
    gate's (387) and the Answerer's rung-0 and rung-1 answers to a look (389) --
    on whichever monotonic clock the caller was handed with its `booted_at`.
    `booted_at` None is a caller with no boot (every test double): no hold.
    """
    if booted_at is None:
        return 0.0
    return max(0.0, BOOT_HOLD_S - (float(now) - float(booted_at)))


def run_row(run: Run, recent: Iterable[tuple[str, float]] = ()) -> dict[str, Any]:
    """`state.social.empty_bid_run`'s payload. PURE.

    BRIEF 389: `recent` is the 367 term's ledger (`term`'s first argument),
    written beside the run so a new process prices as the old one would have.
    """
    return {"event": RUN_STATE_EVENT, "step": int(run.step),
            "last_at": None if run.last_at is None else round(float(run.last_at), 3),
            "last_gap_s": (None if run.last_gap_s is None
                           else round(float(run.last_gap_s), 3)),
            "reset_by": run.reset_by or "",
            "reset_at": None if run.reset_at is None else round(float(run.reset_at), 3),
            "resets": {k: int(run.resets.get(k, 0)) for k in RESETS},
            "recent": [[str(k), round(float(at), 3)] for k, at in recent]}


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(float(value)) else None


def run_from_row(row: Any) -> Run | None:
    """The run a stored row describes, or None when it cannot be read. PURE.

    A step with no `last_at` is not a run (nothing to age it from), so it
    reads as step 0 rather than as a hold that never ends.
    """
    if not isinstance(row, Mapping):
        return None
    step = row.get("step")
    if isinstance(step, bool) or not isinstance(step, int) or step < 0:
        return None
    last_at = _num(row.get("last_at"))
    resets = dict.fromkeys(RESETS, 0)
    got = row.get("resets")
    if isinstance(got, Mapping):
        for k in RESETS:
            v = got.get(k)
            if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
                resets[k] = v
    return Run(step=step if last_at is not None else 0, last_at=last_at,
               last_gap_s=_num(row.get("last_gap_s")),
               reset_by=str(row.get("reset_by") or ""),
               reset_at=_num(row.get("reset_at")), resets=resets)


def recent_from_row(row: Any, *, now: float) -> list[tuple[str, float]]:
    """BRIEF 389: the 367 ledger a stored row carries, pruned at `now`. PURE.

    A row written before 389 has no `recent` and reads as none, which is what
    the process before 389 would have had after a restart. An entry that is not
    `[str, finite number]` is skipped, never a raise; an entry stamped in the
    future is skipped too (a clock that ran ahead would price for ever).
    """
    if not isinstance(row, Mapping):
        return []
    got = row.get("recent")
    if not isinstance(got, list):
        return []
    out: list[tuple[str, float]] = []
    for entry in got[-RECENT_MAX:]:
        if not isinstance(entry, (list, tuple)) or len(entry) != 2:
            continue
        key, at = entry
        stamp = _num(at)
        if not isinstance(key, str) or not key or stamp is None or stamp > now:
            continue
        out.append((key, stamp))
    return prune(out, now=now)


def save_run(store: Any, run: Run, *, writer: str,
             recent: Iterable[tuple[str, float]] = ()) -> bool:
    """Write the run's row (and, BRIEF 389, the 367 ledger beside it).

    Returns whether it landed. Never raises.
    """
    if store is None:
        return False
    try:
        store.set("state", RUN_STATE_KEY, {"json": run_row(run, recent)},
                  writer=writer)
    except Exception:  # noqa: BLE001 - the run's row never costs a bid
        return False
    return True


def load_row(store: Any) -> Any:
    """The stored row's payload, or None. Never raises."""
    if store is None:
        return None
    try:
        got = store.get("state", RUN_STATE_KEY)
    except Exception:  # noqa: BLE001 - an unreadable row is a fresh run
        return None
    return (got or {}).get("json")


def load_run(store: Any) -> Run | None:
    """The run the previous process left, or None. Never raises."""
    return run_from_row(load_row(store))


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


__all__ = ["BOOT_HOLD_S", "BOOT_REFUSAL", "COST_ENV", "RECENT_MAX", "DEFAULT_COST",
           "DEFAULT_HALF_LIFE_S", "HALF_LIFE_ENV",
           "RESETS", "RESET_ADDRESSED", "RESET_ARRIVAL", "RESET_TAKE_UP",
           "ROOM", "RUN_FIRST_SPACING_S", "RUN_HEALTH_FIELDS", "RUN_HOLD_COST",
           "RUN_SPACING_CAP_S", "RUN_STATE_EVENT", "RUN_STATE_FIELDS",
           "RUN_STATE_KEY",
           "RUN_STEP_DECAY_S", "Run", "cost", "half_life_s",
           "boot_hold_left", "has_want", "hold", "key_for", "knobs", "load_row",
           "load_run", "note_run", "prune", "recent_from_row",
           "reset_run", "run_from_row", "run_row", "run_state", "save_run",
           "spacing_s", "term"]
