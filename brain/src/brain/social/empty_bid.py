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
"""

from __future__ import annotations

import math
import os
from collections.abc import Iterable, Mapping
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
           "ROOM", "cost", "half_life_s", "has_want", "key_for", "knobs", "prune",
           "term"]
