"""BRIEF 947b: HOW MUCH A TASTE IS, AND HOW FRESH, FROM ITS OCCASIONS ALONE.

docs/research/taste-depth-design-2026-12-11.md 3.2 Part B, with PLANNING'S
RESTATEMENT (binding, 12-12): THE OCCASION'S STRENGTH IS NOT JUDGED. The
miner's call answers only whether there is an occasion and its sign (mixed or
none is no occasion); the three-level read of the design is dropped, and every
occasion enters with ONE fixed value `s` (`S`, a console setting beside a, κ,
b, H and τ). So `K`, `R` and `L` move only on what is read from rows: that an
occasion happened, its sign against the stored sign, the days Δ since the last
one (from the turns' own times), and the count. A taste is strong because it
came up again, on different days; one misread occasion moves it one step and
fades.

A taste holds a sign and two parts, `L = K + R` in [0, 1]:

  R  recent: what recent occasions put there; fades with half-life H, at
     every read and before every update.
  K  kept:   what coming back to it on another day confirmed; never fades.

At an occasion of the stored sign, Δ days after the previous one:

    fade:     R ← R·2^(−Δ/H)
    spacing:  g = 1 − 2^(−Δ/τ)                      (g = 0 at the first)
    confirm:  m = κ·g·R;  K ← K + m;  R ← R − m      (κ(s) = κ at the fixed s)
    move:     d = a·(s − (K + R))
              d ≥ 0: K ← K + g·d;  R ← R + (1 − g)·d
              d < 0: |d| from R, then from K

At a contrary occasion: fade R; take b·s from R, then K; past zero the sign
turns and the remainder is the new sign's R.

`F` freshness: F ← max(F, s) at an occasion (the same fixed s); F ← F + 0.3·
(1 − F) when the appraisal confirms the thing was raised without a reaction
(Part C, `raised`); fades with H at read.

Readers take one of two numbers, never the stored parts:

    felt = sign · L                       how it feels about the thing in front of it
    pull = sign · L · (w + (1 − w)·F)     how much it draws attention unprompted

The stored parts are as of their own times (`t` for R, `tf` for F); a read
fades them to `now`. `h` and `w` ride on the depth so a pure reader of one row
(`taste.gated`) needs no settings read. Pure; no store.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from .common import as_float
from .prices import Setting

DAY = 86400.0

#: PLANNING'S RESTATEMENT: the one strength every occasion enters with.
S = 0.6
#: Design 3.2: H (days), τ (days), a, κ, b, w; Part C's raised step.
H_D = 21.0
TAU_D = 7.0
A = 0.3
KAPPA = 0.5
B = 0.3
W = 0.25
F_RAISED = 0.3
#: The nightly pass retires by row a taste whose L has stayed under this for
#: `RETIRE_DAYS` (nothing deleted).
RETIRE_L = 0.01
RETIRE_DAYS = 60.0

#: The console settings (`brain.console.knobs` seeds them; the miner and the
#: nightly read them from `knobs` at each write, `read`). A change applies
#: from the next occasion; the stored parts are a running sum, and a full
#: replay is the migration tool's.
KNOB_S = "taste.depth.s"
KNOB_H = "taste.depth.h_days"
KNOB_TAU = "taste.depth.tau_days"
KNOB_A = "taste.depth.a"
KNOB_KAPPA = "taste.depth.kappa"
KNOB_B = "taste.depth.b"
KNOB_W = "taste.depth.w"
SETTINGS: tuple[Setting, ...] = (
    Setting(KNOB_S, S, 0.05, 1.0,
            "The one strength every taste occasion enters with (not judged; "
            "planning 12-12). Read at the next occasion."),
    Setting(KNOB_H, H_D, 1.0, 365.0,
            "Days for a taste's recent part (R) and its freshness (F) to halve. "
            "Read at the next occasion and the nightly re-render."),
    Setting(KNOB_TAU, TAU_D, 0.1, 90.0,
            "Days of spacing at which a return keeps half of what it confirms "
            "(g = 1 - 2^(-days/tau)). Read at the next occasion."),
    Setting(KNOB_A, A, 0.01, 1.0,
            "How far one occasion moves a taste toward s (d = a(s - L)). Read at "
            "the next occasion."),
    Setting(KNOB_KAPPA, KAPPA, 0.0, 1.0,
            "Of what is recent, the share a spaced return keeps for good. Read at "
            "the next occasion."),
    Setting(KNOB_B, B, 0.01, 1.0,
            "A contrary occasion takes b x s, from R then K, and past zero turns "
            "the sign. Read at the next occasion."),
    Setting(KNOB_W, W, 0.0, 1.0,
            "The share of its feeling an old, unfresh taste still draws attention "
            "with (pull = felt x (w + (1-w) F)). Read at the nightly re-render."),
)
BY_NAME: dict[str, Setting] = {x.name: x for x in SETTINGS}
DEFAULTS: dict[str, float] = {x.name: x.default for x in SETTINGS}


def read(store: Any) -> dict[str, float]:
    """Every depth setting now: the `knobs` row's value inside its bounds, its
    default with no row or an unreadable one. Never raises."""
    out = dict(DEFAULTS)
    for name, spec in BY_NAME.items():
        try:
            row = store.get("knobs", name)
        except Exception:  # noqa: BLE001 - an unread knob is its default
            continue
        if isinstance(row, Mapping) and row.get("value") is not None:
            out[name] = min(spec.high, max(spec.low, as_float(row.get("value"), spec.default)))
    return out


def _cfg(cfg: Mapping[str, float] | None) -> dict[str, float]:
    return {**DEFAULTS, **(cfg or {})}


def _half(days: float, half_life_days: float) -> float:
    if days <= 0.0:
        return 1.0
    return 2.0 ** (-days / max(1e-9, half_life_days))


def blank() -> dict[str, Any]:
    """A taste with no occasion yet."""
    return {"sign": 0, "K": 0.0, "R": 0.0, "F": 0.0, "t": None, "tf": None, "n": 0,
            "h": H_D, "w": W}


def _take(k: float, r: float, amount: float) -> tuple[float, float, float]:
    """`amount` from R, then from K; returns (K, R, what was left over)."""
    from_r = min(r, amount)
    r -= from_r
    amount -= from_r
    from_k = min(k, amount)
    return k - from_k, r, amount - from_k


def occur(depth: Mapping[str, Any] | None, sign: int, at: float,
          cfg: Mapping[str, float] | None = None) -> dict[str, Any]:
    """One occasion of `sign` (±1) at `at` (epoch s, the exchange's own time).
    Returns the new depth. An occasion older than the last is taken at the
    last's time (Δ = 0): the migration replays in order. Pure."""
    c = _cfg(cfg)
    s, h, tau = c[KNOB_S], c[KNOB_H], c[KNOB_TAU]
    a, kappa, b = c[KNOB_A], c[KNOB_KAPPA], c[KNOB_B]
    d = {**blank(), **dict(depth or {})}
    sign = 1 if sign > 0 else -1
    k, r = as_float(d.get("K")), as_float(d.get("R"))
    last = d.get("t")
    at = float(at) if last is None else max(float(at), float(last))
    gap = 0.0 if last is None else (at - float(last)) / DAY
    r *= _half(gap, h)
    held = int(d.get("sign") or 0)
    first = last is None
    if held == 0:
        held = sign
    if sign == held:
        g = 0.0 if first else 1.0 - 2.0 ** (-gap / max(1e-9, tau))
        m = min(1.0, kappa * s / S if S else kappa) * g * r
        k, r = k + m, r - m
        move = a * (s - (k + r))
        if move >= 0.0:
            k, r = k + g * move, r + (1.0 - g) * move
        else:
            k, r, _left = _take(k, r, -move)
    else:
        k, r, left = _take(k, r, b * s)
        if left > 0.0:
            held, k, r = sign, 0.0, left
    tf = d.get("tf")
    f = as_float(d.get("F")) * _half(0.0 if tf is None else (at - float(tf)) / DAY, h)
    total = k + r
    if total > 1.0:  # never reached at s <= 1; held for a setting edited past it
        k, r = k / total, r / total
    return {**d, "sign": held, "K": k, "R": r, "F": max(f, s), "t": at, "tf": at,
            "n": int(d.get("n") or 0) + 1, "h": h, "w": c[KNOB_W]}


def raised(depth: Mapping[str, Any], at: float,
           cfg: Mapping[str, float] | None = None) -> dict[str, Any]:
    """Part C: the appraisal confirmed the thing was raised in talk without a
    reaction: F only, never L. Pure."""
    c = _cfg(cfg)
    d = dict(depth)
    tf = d.get("tf")
    f = as_float(d.get("F")) * _half(0.0 if tf is None else (at - float(tf)) / DAY,
                                     c[KNOB_H])
    return {**d, "F": f + F_RAISED * (1.0 - f), "tf": at}


def parts(depth: Mapping[str, Any] | None, now: float) -> tuple[float, float, float]:
    """(K, R, F) faded to `now`. Pure."""
    if not isinstance(depth, Mapping) or depth.get("t") is None:
        return 0.0, 0.0, 0.0
    h = as_float(depth.get("h"), H_D)
    r = as_float(depth.get("R")) * _half((now - float(depth["t"])) / DAY, h)
    tf = depth.get("tf")
    f = 0.0 if tf is None else as_float(depth.get("F")) * _half((now - float(tf)) / DAY, h)
    return as_float(depth.get("K")), r, f


def level(depth: Mapping[str, Any] | None, now: float) -> float:
    """L = K + R at `now`. Pure."""
    k, r, _f = parts(depth, now)
    return min(1.0, max(0.0, k + r))


def freshness(depth: Mapping[str, Any] | None, now: float) -> float:
    return parts(depth, now)[2]


def felt(depth: Mapping[str, Any] | None, now: float) -> float:
    """sign · L: how it feels about the thing when it is in front of it."""
    if not isinstance(depth, Mapping):
        return 0.0
    sign = int(depth.get("sign") or 0)
    return sign * level(depth, now)


def pull(depth: Mapping[str, Any] | None, now: float) -> float:
    """sign · L · (w + (1 − w)·F): how much it draws attention unprompted."""
    if not isinstance(depth, Mapping):
        return 0.0
    w = as_float(depth.get("w"), W)
    return felt(depth, now) * (w + (1.0 - w) * freshness(depth, now))


def replay(occasions: Iterable[tuple[float, int]],
           cfg: Mapping[str, float] | None = None) -> dict[str, Any]:
    """The depth of `(at, sign)` occasions, taken in time order. Pure."""
    depth = blank()
    if cfg:
        depth.update(h=_cfg(cfg)[KNOB_H], w=_cfg(cfg)[KNOB_W])
    for at, sign in sorted(occasions, key=lambda o: (float(o[0]), -int(o[1]))):
        depth = occur(depth, int(sign), float(at), cfg)
    return depth


def restamp(depth: Mapping[str, Any], cfg: Mapping[str, float] | None) -> dict[str, Any]:
    """The read settings (H, w) put on a depth by the nightly re-render."""
    c = _cfg(cfg)
    return {**dict(depth), "h": c[KNOB_H], "w": c[KNOB_W]}


__all__ = ["A", "B", "BY_NAME", "DAY", "DEFAULTS", "F_RAISED", "H_D", "KAPPA", "RETIRE_DAYS",
           "RETIRE_L", "S", "SETTINGS", "TAU_D", "W", "blank", "felt", "freshness", "level",
           "occur", "parts", "pull", "raised", "read", "replay", "restamp"]
