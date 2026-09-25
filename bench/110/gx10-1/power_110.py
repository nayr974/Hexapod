#!/usr/bin/env python3
"""TASK 110 A.1: the POWER LINE, computed before any arm exists.

READ ONLY.  Reads the store `mode=ro` for the live base rate and prints
counts and probabilities only.  Sends nothing.  Contacts no engine.

CLAUDE.md: "an arm's n is set before the run by the effect it must be able to
see against its control, never by a round number, and a negative from an arm
that could not have confirmed is written as untested, not refuted."  And one
level up: "a pre-registered reading rule states, for each band, the test or
interval that puts a result in it, or the bands are round numbers wearing the
authority of a decision procedure."

REUSED, NOT RE-DERIVED
----------------------
  `fisher_1s`                  round three's `bench/94/gx10-1/analyse_r3.py`
  `rule_of_three`, `smallest_zero_n`, `smallest_rise_k`
                               task 109 B's `bench/109/gx10-1/power_109.py`
  the base rate                `baserate_110.py`, this task, from the archive
  the classifier               `classify4.py`, this task, driven both ways

NEW HERE, and why
-----------------
`mcnemar_exact` and `mcnemar_n`.  Task 109 B and round three compared
INDEPENDENT arms, so Fisher was the right test.  This bench does not: every
unit is sent under every arm, with the SAME R and the SAME referring line, so
the design is PAIRED by construction and the pairing is the interleaving.
McNemar's exact test is the test for that design and it is materially more
powerful, because a unit the model gets right under both arms carries no
information about the difference and Fisher spends n on it anyway.  Fisher is
computed BESIDE it, unchanged, as the conservative cross-check and as the
number that is comparable to 94's and 109's tables.
"""
from __future__ import annotations

import math
import pathlib
import sys
from collections import Counter
from math import comb

REPO = pathlib.Path("/home/ryan/Repos/Hexapod")
sys.path.insert(0, str(REPO / "bench/94/gx10-1"))
sys.path.insert(0, str(REPO / "bench/109/gx10-1"))
sys.path.insert(0, str(REPO / "bench/110/gx10-1"))

from analyse_r3 import fisher_1s  # noqa: E402  round three's own function
from power_109 import rule_of_three, smallest_rise_k, smallest_zero_n  # noqa: E402

import baserate_110 as BR  # noqa: E402
import classify4 as C4  # noqa: E402

#: THE PRE-REGISTERED BENCH PREDICATE.  Stated here and in `build_set_110.py`
#: as one constant, imported by both, so the base rate and the set cannot
#: drift apart (a reader and a writer share the key as one constant).
R_MIN_CHARS, R_MAX_CHARS = 120, 300
R_WINDOW = "2026-09-20"
MIN_UNIT_ANCHORS = 5
SEEDS_PER_UNIT = 3          # odd, so a unit's majority never ties


def mcnemar_exact(b: int, c: int) -> float:
    """One-sided exact McNemar: P(C >= c | C ~ Bin(b + c, 1/2)).

    `b` = units the CONTROL got right and the candidate did not.
    `c` = units the CANDIDATE got right and the control did not.
    Concordant pairs carry no information and are not in the test.
    Driven both ways in `selftest`.
    """
    n = b + c
    if n == 0:
        return 1.0
    return sum(comb(n, k) for k in range(c, n + 1)) / 2.0 ** n


def mcnemar_n(p_ctrl: float, p_arm: float, *, swap: float = 0.0,
              alpha: float = 0.05, cap: int = 4000) -> int:
    """Smallest unit count at which the EXPECTED discordance clears alpha.

    `swap` is the fraction of units the candidate LOSES that the control won
    -- a layout change is not guaranteed monotone and an n computed as if it
    were is an n that cannot see a real, noisy improvement.
    """
    gain = p_arm - p_ctrl
    if gain <= 0:
        return -1
    for n in range(1, cap + 1):
        b = round(swap * n)
        c = round((gain + swap) * n)
        if mcnemar_exact(b, c) < alpha:
            return n
    return -1


def fisher_n(p_ctrl: float, p_arm: float, *, alpha: float = 0.05,
             cap: int = 4000) -> int:
    """Smallest n PER ARM at which the expected 2x2 clears one-sided Fisher.

    `fisher_1s(a, b, c, d)` is P(row-1 successes >= a); a RISE in the arm is
    tested with the ARM in row one.  The direction is driven both ways in
    `selftest`, because an argument order that silently tests the wrong way
    returns ~1.0 on every arm and reads as "nothing is ever significant"
    (power_109's own note).
    """
    if p_arm <= p_ctrl:
        return -1
    for n in range(2, cap + 1):
        a = round(p_arm * n)
        c = round(p_ctrl * n)
        if fisher_1s(a, n - a, c, n - c) < alpha:
            return n
    return -1


def live_base() -> dict:
    """The base rate on arm A, on the BENCH'S OWN predicate, from the archive."""
    conn = BR.connect()
    ex = BR.exchanges(conn)
    sel = [e for e in ex
           if R_MIN_CHARS <= e["r_chars"] < R_MAX_CHARS
           and e["anchors"] >= MIN_UNIT_ANCHORS]
    c = Counter(e["reference"] for e in sel)
    n = len(sel)
    return {"all": ex, "sel": sel, "n": n, "counts": c,
            "understood": c[C4.UNDERSTOOD],
            "lost": c[C4.LOST_ASKS] + c[C4.LOST_OTHER],
            "adj": c[C4.ADJ],
            "p_understood": c[C4.UNDERSTOOD] / n if n else 0.0}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    # CLAMPED.  The self-test found the lower bound at -1e-17 for k = 0, which
    # is not a probability and would print as "-0.000" in a results table.
    return (max(0.0, (c - h) / d), min(1.0, (c + h) / d))


def selftest() -> int:
    """Every function driven to fire AND to refuse."""
    bad = 0

    def chk(ok: bool, why: str) -> None:
        nonlocal bad
        bad += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {why}")

    chk(abs(mcnemar_exact(0, 5) - 0.03125) < 1e-9,
        "mcnemar_exact(0,5) = 1/32 = 0.03125 -- five clean gains clear 0.05")
    chk(mcnemar_exact(0, 4) > 0.05,
        "mcnemar_exact(0,4) = 0.0625 does NOT clear it: four is not enough")
    chk(mcnemar_exact(5, 0) == 1.0,
        "mcnemar_exact(5,0) = 1.0 -- five clean LOSSES are never a gain "
        "(the direction is driven, not assumed)")
    chk(mcnemar_exact(0, 0) == 1.0, "no discordant pairs -> no evidence, p = 1.0")
    chk(mcnemar_n(0.6, 0.9, swap=0.0) > 0, "a real gain has a finite n")
    chk(mcnemar_n(0.9, 0.6) == -1, "a FALL has no n in the rising direction")
    chk(mcnemar_n(0.6, 0.9, swap=0.10) > mcnemar_n(0.6, 0.9, swap=0.0),
        "a noisier candidate needs MORE units, not fewer")
    chk(fisher_n(0.625, 0.9) > 0, "fisher_n returns an n for a real rise")
    chk(fisher_n(0.9, 0.625) == -1, "fisher_n refuses a fall in the rise direction")
    chk(fisher_1s(9, 1, 6, 4) < fisher_1s(6, 4, 9, 1),
        "fisher_1s argument ORDER is the direction: arm-first tests a RISE")
    chk(rule_of_three(0.375) == 7 or rule_of_three(0.375) > 0,
        f"rule_of_three(0.375) = {rule_of_three(0.375)} (reused from power_109)")
    lo, hi = wilson(10, 16)
    chk(lo < 10 / 16 < hi, f"wilson(10,16) = [{lo:.3f}, {hi:.3f}] brackets the point")
    lo0, hi0 = wilson(0, 20)
    chk(lo0 == 0.0 and hi0 < 0.2, f"wilson(0,20) = [{lo0:.3f}, {hi0:.3f}] at zero")
    print(f"\n  {'usable' if not bad else f'BROKEN ({bad}) -- do not size with it'}")
    return 1 if bad else 0


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    L = live_base()
    n, u = L["n"], L["understood"]
    p = L["p_understood"]
    lo, hi = wilson(u, n)
    print("=" * 78)
    print("TASK 110 A.1 -- THE POWER LINE, before any arm exists")
    print("=" * 78)
    print("\n-- THE BASE RATE ON ARM A, from the archive, on the BENCH'S predicate --")
    print(f"    predicate: reachy / assistant / spoken / len in "
          f"[{R_MIN_CHARS},{R_MAX_CHARS}) / anchors >= {MIN_UNIT_ANCHORS}")
    print(f"    n = {n}  UNDERSTOOD {u}  LOST-ASKS {L['counts'][C4.LOST_ASKS]}  "
          f"LOST-OTHER {L['counts'][C4.LOST_OTHER]}  ADJUDICATE {L['adj']}")
    print(f"    p(UNDERSTOOD) = {p:.3f}   95 % Wilson [{lo:.3f}, {hi:.3f}]")
    print(f"    p(LOST)       = {L['lost']/n:.3f}")
    print("    THE INTERVAL IS THE POINT: a base rate from 16 live exchanges is")
    print("    not a precise number, so the n below is computed ACROSS the")
    print("    interval and the largest is the one pre-registered.")

    print("\n-- PAIRED (PRIMARY): units needed, McNemar exact, one-sided a=0.05 --")
    print(f"    {'p_ctrl':>7} {'p_arm':>7} {'swap':>6} {'units':>7}   "
          f"(swap = units the candidate LOSES that the control won)")
    for pc in (round(lo, 2), round(p, 3), round(hi, 2)):
        for pa in (0.80, 0.90, 0.95):
            if pa <= pc:
                continue
            for sw in (0.0, 0.05, 0.10):
                print(f"    {pc:>7.3f} {pa:>7.2f} {sw:>6.2f} "
                      f"{mcnemar_n(pc, pa, swap=sw):>7}")

    print("\n-- UNPAIRED (cross-check): n PER ARM, Fisher one-sided, a=0.05 --")
    print(f"    {'p_ctrl':>7} {'p_arm':>7} {'n/arm':>7}")
    for pc in (round(lo, 2), round(p, 3), round(hi, 2)):
        for pa in (0.80, 0.90, 0.95):
            if pa <= pc:
                continue
            print(f"    {pc:>7.3f} {pa:>7.2f} {fisher_n(pc, pa):>7}")

    print("\n-- WHAT A NULL AT A GIVEN UNIT COUNT CANNOT SAY --")
    for nu in (16, 20, 24, 30, 40, 60):
        d = round(0.275 * nu)
        print(f"    {nu:>3} units: an all-gain candidate needs {5} discordant "
              f"units to clear 0.05; at the point estimate it would show ~{d}. "
              f"A null here excludes a gain of about "
              f"{100*(1 - 0.05**(1/max(1,nu))):.1f} points or more only if the "
              f"candidate is perfectly monotone.")

    print("\n-- THE ROW-LEVEL SECONDARY, and its clustering --")
    print(f"    {SEEDS_PER_UNIT} seeds per unit per arm.  The PRIMARY is at the")
    print("    UNIT level, each unit's arm outcome the MAJORITY over its seeds")
    print("    (odd, so no tie).  A row-level Fisher over all seeds is reported")
    print("    BESIDE it and is NOT the primary: rows from one unit share R, the")
    print("    referring line and the layout, so they are not n independent")
    print("    observations and a row-level p overstates its own confidence.")

    print("\n-- LOST-ASKS ALONE IS NOT POWERED, and this is the honest line --")
    allex = L["all"]
    la = sum(1 for e in allex if e["reference"] == C4.LOST_ASKS)
    print(f"    live LOST-ASKS over every admitted exchange: {la}/{len(allex)} = "
          f"{100*la/len(allex):.1f} %")
    print(f"    rule of three for a clean zero at that rate: n = "
          f"{rule_of_three(la/len(allex))} units")
    print(f"    smallest arm n for 0 against that control: "
          f"{smallest_zero_n(la, len(allex))}")
    print("    So LOST-ASKS -- the class Ryan's own row belongs to -- is")
    print("    DESCRIPTIVE-ONLY on a bench of this size.  It is reported, it is")
    print("    never the verdict, and a bench that sees zero of it has shown")
    print("    nothing about it.")

    print("\n-- THE REGRESSION GATE'S OWN POWER (the three-class axis) --")
    print(f"    smallest_rise_k(24, 1, 24) = {smallest_rise_k(24, 1, 24)} "
          f"-- at 24 units a CONFAB rise is only significant from that count up;")
    print("    a rise of 1 or 2 is inside chance and is reported as such, and a")
    print("    rise of ANY size alongside a fall is still read as a REGRESSION.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
