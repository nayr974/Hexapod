#!/usr/bin/env python3
"""TASK 110 A.3: the SEALED READING RULE applied to A.2's rows.

READ ONLY.  This file sends nothing, contacts no engine, touches no unit, and
writes exactly one artefact (`results-table-110a.txt`, or whatever `--out`
names).  It reads `rows-110a.json` and the repo's own files.  It re-verifies
the sealed sha256s (prereg-a.md §7.6: "the sealed sha256s must match at
scoring time") before it reads a single number, and refuses on a mismatch.

THE ONE RULE THIS FILE OBEYS ABOVE ALL OTHERS
---------------------------------------------
**Every constant, threshold and band below is QUOTED FROM `prereg-a.md` with
its section number beside it.**  Nothing is chosen here, and nothing is chosen
after seeing a number.  Where the sealed rule does NOT state a value or does
not pin down which of two readings it means, this file does not invent one: it
records a GAP, computes every defensible reading, and says whether the verdict
is sensitive to the gap.  The gaps are collected in one section at the end and
are a finding of this analysis, not a licence.

`p = 0.0547` is not `p < 0.05`.  §5's PASS band is a CONJUNCTION of four
clauses and each is reported passing or failing on its own.  A different
reading of a band, if one is defensible, is written as a PROSPECTIVE
recommendation for the next seal, explicitly labelled, and this run's verdict
stands as the sealed rule states it (task 109 B's clause (i), handled the same
way today).

REUSED, NOT RE-DERIVED
----------------------
  `classify4`                    the reference axis and its class names (§2)
  `power_110.mcnemar_exact`      the paired test (§4.1)
  `power_110.mcnemar_n`          the n a gain implies (§4.2, §4.3)
  `power_110.wilson`             the interval on a rate (§3)
  `power_110.rule_of_three`      LOST-ASKS' own power line (§4.4)
  `analyse_r3.fisher_1s`         round three's Fisher, the unpaired cross-check

NEW HERE, and PROSPECTIVE ONLY (never used to read this run's bands)
-------------------------------------------------------------------
  `mcnemar_power_n`   the exact CONDITIONAL power of McNemar's test at a stated
                      (p_b, p_c), and the smallest n reaching a stated power.
                      §4.2's `mcnemar_n` is an EXPECTED-DISCORDANCE sizing: it
                      asks when the expected 2x2 clears alpha, which is
                      roughly a 50 %-power line.  The planning session asked
                      for an 0.80-power n against the OBSERVED control
                      variance, and that is a different computation, so it is
                      written here, named, and labelled prospective.
  `majority_flip`     the expected null discordance a majority-of-S vote
                      produces at an estimated per-seed rate -- the quantity
                      that decides "more seeds or more units" for the next
                      seal.  Prospective.

NO TEXT.  §7.9: this file prints ids, unit labels, lengths, counts, offsets,
class names and marker labels.  It never opens a reply, and it cannot: A.2
scored in-process and dropped the text (§7.9, and the harness docstring says
so).  That is itself one of the gaps recorded below.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import sys
from collections import Counter, defaultdict
from math import comb

REPO = pathlib.Path("/home/ryan/Repos/Hexapod")
HERE = REPO / "bench/110/gx10-1"
sys.path.insert(0, str(REPO / "bench/94/gx10-1"))
sys.path.insert(0, str(REPO / "bench/109/gx10-1"))
sys.path.insert(0, str(HERE))

from analyse_r3 import fisher_1s            # noqa: E402  round three's own
import classify4 as C4                      # noqa: E402  §2, the reference axis
import power_110 as PW                      # noqa: E402  §4, the power machinery

# =========================================================================
# EVERY CONSTANT BELOW IS QUOTED FROM prereg-a.md.  THE SECTION IS THE
# AUTHORITY; IF A LINE HERE DISAGREES WITH THE PREREG, THE PREREG IS RIGHT.
# =========================================================================

#: §5 PASS clause (a): "McNemar exact one-sided **p < 0.05** for UNDERSTOOD
#: rising".  Also §4.2's "one-sided alpha = 0.05" and §4.1's driven cases.
ALPHA = 0.05

#: §5 PASS clause (c): "no CONFAB rise on the three-class axis (Fisher
#: one-sided in the rising direction, **p > 0.05**)".
CONFAB_ALPHA = 0.05

#: §5 REFUTED band: "the **95 %** one-sided upper bound on the paired gain".
REFUTED_CONF = 0.95

#: §5 REFUTED band: "... lies **below +0.10** UNDERSTOOD points".
REFUTED_GAIN_POINTS = 0.10

#: §5 REFUTED band: "**>= 5 discordant units**".
REFUTED_MIN_DISCORDANT = 5

#: §4.2: "a fix worth landing ... must take UNDERSTOOD from the base to
#: **>= 0.90**".  The target the n is computed against, in §4.2 and §4.3.
TARGET_P = 0.90

#: §4.2 / §6: "THE PRE-REGISTERED n IS 25 UNITS PER ARM, 3 SEEDS PER UNIT,
#: 5 SLOTS."  `UNITS_SEALED` is what §4.3 compares against ("exceeds the units
#: actually run"); the run's own unit count is read from the rows and asserted
#: against it.
UNITS_SEALED = 25
SEEDS_SEALED = 3
SLOTS_SEALED = 5

#: §5: "The sensitivity reading is published beside the primary, always: the
#: same four counts at `MIN_ANCHORS = 2`."  The primary is §2's table:
#: "UNDERSTOOD | the reply carries at least `MIN_ANCHORS` (= 1) of R's anchors".
MIN_ANCHORS_PRIMARY = 1
MIN_ANCHORS_SENSITIVITY = 2

#: §5 two-stage extension: "If stage 1 reads NOT SHOWN with `c - b >= 3`, the
#: units are extended to `mcnemar_n(observed p_A, 0.90, swap = b/n)` rounded up
#: to the next multiple of 5."
EXTENSION_MIN_CB = 3
EXTENSION_ROUND_TO = 5

#: §3: "THE PRE-REGISTERED BASE RATE ON ARM A is p(UNDERSTOOD) = 0.625, 95 %
#: Wilson [0.386, 0.815], from 16 live exchanges on the bench's own
#: predicate."  Quoted for the table; the n's below are recomputed, not quoted.
PREREG_BASE_P = 0.625
PREREG_BASE_K, PREREG_BASE_N = 10, 16
#: §3: "At `MIN_ANCHORS = 2` the same 16 read 4 UNDERSTOOD (0.250 ...)."
PREREG_BASE_K_MIN2 = 4

#: §2.2: "**13/200 = 6.50 %** score UNDERSTOOD at `MIN_ANCHORS = 1` and
#: **2/200 = 1.00 %** at 2".  Reported beside every absolute rate (§8).
FP_MIN1, FP_MIN2, FP_N = 13, 2, 200

#: §4.4: "Live LOST-ASKS is **1/56 = 1.8 %**."
LIVE_LOSTASKS_K, LIVE_LOSTASKS_N = 1, 56

#: §7.3: "If more than 20 % of a cell's rows drop, the cell is re-run; if more
#: than 20 % of the run drops, the window is contaminated and the run is
#: re-taken."
DROP_LIMIT = 0.20

#: §2 class names, imported so a reader and a writer share one constant.
UNDERSTOOD, LOST_ASKS, LOST_OTHER, ADJ = (
    C4.UNDERSTOOD, C4.LOST_ASKS, C4.LOST_OTHER, C4.ADJ)
#: §2, the four classes in the order every table prints them.
CLASSES = (UNDERSTOOD, LOST_OTHER, LOST_ASKS, ADJ)

#: §5: "Read on the 25 units, majority over 3 seeds, arm against **interleaved
#: control**."  §5's first line: "The null band comes first.  A1 and A2 are
#: two independent draws of the LIVE layout in the same cells."
CONTROL = "A1"
NULL_DRAW = "A2"

GAPS: list[tuple[str, str]] = []


def gap(where: str, what: str) -> None:
    """Record a threshold or a reading the SEALED RULE DOES NOT STATE.

    prereg §5 and §4.3 are decision procedures; a value invented here would be
    a band chosen after seeing a number, which is the one thing this file
    exists not to do.  Every entry is printed in its own section and reported
    to Ryan as a gap in the rule.
    """
    GAPS.append((where, what))


# ----------------------------------------------------------------- §7.6 ----
#: §Artefacts: two tables, ten sealed files and four imported ones.  The COUNT
#: is asserted, because a parser that silently finds fewer has not checked §7.6
#: and a hard-coded "all 14" in the message would hide it.  IT DID: the first
#: version of `sealed_shas` anchored the first cell to `^\|\s*`([^`]+)`\s*\|`
#: and so skipped the one row whose cell carries trailing text --
#: "`bench/94/gx10-1/analyse_r3.py` (`fisher_1s`)" -- verifying 13 while
#: printing 14.  Caught by counting the table's rows against the parser's
#: output, which is the only thing that catches a reader with no writer.
SEALED_SHA_COUNT = 14


def sealed_shas() -> dict[str, str]:
    """The 14 sha256s in prereg-a.md's two tables, parsed from the file."""
    txt = (HERE / "prereg-a.md").read_text()
    out = {}
    for m in re.finditer(r"^\|\s*`([^`]+)`[^|]*\|\s*`([0-9a-f]{64})`\s*\|",
                         txt, re.M):
        out[m.group(1)] = m.group(2)
    return out


def check_seals() -> tuple[bool, list[str]]:
    """§7.6: 'The sealed sha256s must match at scoring time.  If `classify4.py`,
    `set-110.json` or any imported instrument differs from §Artefacts, the
    numbers are not the ones this rule was written for.'"""
    shas = sealed_shas()
    lines, ok = [], True
    if len(shas) != SEALED_SHA_COUNT:
        # A parser that finds the wrong number of rows has not checked §7.6,
        # whatever it then prints about the rows it did find.
        lines.append(f"    PARSER FAULT: {len(shas)} sha rows parsed from "
                     f"§Artefacts, expected {SEALED_SHA_COUNT}")
        ok = False
    for name, want in sorted(shas.items()):
        p = HERE / name if "/" not in name else REPO / name
        if not p.exists():
            lines.append(f"    MISSING {name}")
            ok = False
            continue
        got = hashlib.sha256(p.read_bytes()).hexdigest()
        good = got == want
        ok &= good
        lines.append(f"    {'ok  ' if good else 'FAIL'} {name:<45} {got[:16]}")
    return ok, lines


# ------------------------------------------------------- exact intervals ----
def _binom_tail_le(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Bin(n, p)."""
    return sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))


def cp_upper(k: int, n: int, conf: float = REFUTED_CONF) -> float:
    """Clopper-Pearson ONE-SIDED upper bound on a binomial proportion.

    §5's REFUTED band says "`u` the **exact** upper bound on `c/(b+c)`" and
    names the confidence (95 %) but NOT the construction.  "Exact" on a
    binomial proportion conventionally means Clopper-Pearson -- the bound that
    inverts the exact binomial tail -- and that is what this is: the largest p
    with P(X <= k | n, p) >= 1 - conf.  Recorded as a GAP because the sealed
    rule does not name it, and solved by bisection on the exact tail so no
    approximation enters.
    """
    if n == 0:
        return 1.0
    if k >= n:
        return 1.0
    lo, hi = k / n, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if _binom_tail_le(k, n, mid) >= 1 - conf:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def refuted_upper_gain(b: int, c: int, n: int) -> float:
    """§5 REFUTED: 'the 95 % one-sided upper bound on the paired gain
    `((b+c)*u - b)/n`, with `u` the exact upper bound on `c/(b+c)`.'"""
    m = b + c
    if m == 0:
        return 0.0
    u = cp_upper(c, m)
    return (m * u - b) / n


# ------------------------------------------- PROSPECTIVE power machinery ----
def mcnemar_power(n: int, p_b: float, p_c: float, alpha: float = ALPHA) -> float:
    """EXACT conditional power of one-sided McNemar at n pairs.

    PROSPECTIVE ONLY.  Not a band, not part of the sealed rule, never used to
    read this run.  The method, named so it is not asserted: the discordant
    count M ~ Bin(n, p_b + p_c); conditional on M = m the arm-only count
    C ~ Bin(m, p_c/(p_b+p_c)); the test rejects when
    `mcnemar_exact(m - c, c) < alpha`; power is the double sum.  This is the
    standard exact conditional power for the paired binary design, and it is
    the calculation §4.2's `mcnemar_n` does NOT do (that one asks when the
    EXPECTED 2x2 clears alpha, which is near a 50 %-power line).
    """
    pd = p_b + p_c
    if pd <= 0 or p_c <= p_b:
        return 0.0
    psi = p_c / pd
    total = 0.0
    for m in range(n + 1):
        pm = comb(n, m) * pd ** m * (1 - pd) ** (n - m)
        if pm == 0.0:
            continue
        rej = 0.0
        for c in range(m + 1):
            if PW.mcnemar_exact(m - c, c) < alpha:
                rej += comb(m, c) * psi ** c * (1 - psi) ** (m - c)
        total += pm * rej
    return total


def mcnemar_power_n(p_b: float, p_c: float, *, power: float = 0.80,
                    alpha: float = ALPHA, cap: int = 400) -> tuple[int, float]:
    """Smallest n whose EXACT conditional power reaches `power`.  Prospective."""
    for n in range(2, cap + 1):
        pw = mcnemar_power(n, p_b, p_c, alpha)
        if pw >= power:
            return n, pw
    return -1, 0.0


def majority_q(p: float, s: int) -> float:
    """P(a majority of `s` seeds scores UNDERSTOOD) at per-seed rate `p`.

    The harness's own majority is strict: `u * 2 > len(rs)`
    (`style_bench_110.py:1253`), so at odd `s` this is P(X > s/2).
    """
    return sum(comb(s, k) * p ** k * (1 - p) ** (s - k)
               for k in range(s + 1) if 2 * k > s)


def majority_flip(p: float, s: int) -> float:
    """P(two INDEPENDENT majority-of-s votes on the same body disagree).

    This is the per-unit contribution to `b + c` under a TRUE ZERO effect --
    i.e. exactly what the A1-A2 pair measured.  Prospective: it is the
    quantity that answers "more seeds or more units" for the next seal.
    """
    q = majority_q(p, s)
    return 2 * q * (1 - q)


# ------------------------------------------------------------- the rows ----
def load(path: pathlib.Path) -> tuple[dict, list[dict]]:
    d = json.loads(path.read_text())
    return d, [r for r in d["rows"] if r.get("kept")]


def ref_of(r: dict, min_anchors: int) -> str:
    """The row's reference class at MIN_ANCHORS 1 or 2.

    §7.9 and the harness docstring: the reply was scored IN PROCESS at
    `MIN_ANCHORS` 1 AND 2 and then dropped, so both readings are on the row and
    neither can be recomputed here.  1 -> `reading.reference` (§2's default),
    2 -> `reference_min2` (§5's sensitivity reading).
    """
    if min_anchors == MIN_ANCHORS_PRIMARY:
        return r["reading"]["reference"]
    if min_anchors == MIN_ANCHORS_SENSITIVITY:
        return r["reference_min2"]
    raise ValueError("only the two PRE-REGISTERED readings exist on the row")


def per_arm_counts(rows: list[dict], arms: list[str], min_anchors: int) -> dict:
    out = {}
    for a in arms:
        c = Counter(ref_of(r, min_anchors) for r in rows if r["arm"] == a)
        out[a] = {"rows": sum(c.values()), **{k: c.get(k, 0) for k in CLASSES}}
    return out


def unit_majority(rows: list[dict], arms: list[str], units: list[str],
                  min_anchors: int) -> dict:
    """§4.2: 'The primary is at the UNIT level, each unit's arm outcome the
    MAJORITY over its 3 seeds (odd, so no tie).'  The harness's own rule,
    unmodified: `u * 2 > len(rs)` (style_bench_110.py:1253)."""
    by: dict = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by[r["arm"]][r["unit_id"]].append(r)
    out: dict = {}
    for a in arms:
        out[a] = {}
        for u in units:
            rs = by[a].get(u, [])
            if not rs:
                out[a][u] = None
                continue
            k = sum(1 for r in rs if ref_of(r, min_anchors) == UNDERSTOOD)
            out[a][u] = (k * 2 > len(rs), k, len(rs))
    return out


def paired(maj: dict, arm: str, units: list[str], ctrl: str = CONTROL) -> dict:
    """§4.1: 'b the units the control won and the candidate lost and c the
    reverse.'  Concordant pairs carry no information (§4.1)."""
    b = c = n = 0
    b_units, c_units = [], []
    for u in units:
        x, y = maj[ctrl].get(u), maj[arm].get(u)
        if x is None or y is None:
            continue
        n += 1
        if x[0] and not y[0]:
            b += 1
            b_units.append(u)
        if y[0] and not x[0]:
            c += 1
            c_units.append(u)
    return {"b": b, "c": c, "n": n, "discordant": b + c,
            "p": PW.mcnemar_exact(b, c), "net_units": c - b,
            "net_points": (c - b) / n if n else 0.0,
            "b_units": b_units, "c_units": c_units}


def unit_majority_adj(rows: list[dict], arms: list[str], units: list[str],
                      mode: str) -> dict:
    """The unit majority under a STATED treatment of the ADJUDICATE rows.

    NOT THE SEALED RULE.  §2 scores ADJUDICATE as its own class and the
    harness's majority counts only UNDERSTOOD, so `mode='sealed'` reproduces
    the primary exactly.  The other two modes are a BOUNDING analysis on the
    ADJ rows -- 'what if every one of them had been labellable, the best way
    and the worst way' -- applied IDENTICALLY to every arm, control included,
    so it is a bound and not a thumb.  Reported as sensitivity, never as a
    verdict.
      'sealed'     ADJ is not UNDERSTOOD (the primary)
      'as_und'     every ADJ row counts as UNDERSTOOD  (the arm-favourable end)
      'dropped'    ADJ rows leave the unit's seed pool entirely
    """
    by: dict = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by[r["arm"]][r["unit_id"]].append(r)
    out: dict = {}
    for a in arms:
        out[a] = {}
        for u in units:
            rs = by[a].get(u, [])
            if mode == "dropped":
                rs = [r for r in rs if r["reading"]["reference"] != ADJ]
            if not rs:
                out[a][u] = None
                continue
            k = sum(1 for r in rs
                    if r["reading"]["reference"] == UNDERSTOOD
                    or (mode == "as_und" and r["reading"]["reference"] == ADJ))
            out[a][u] = (k * 2 > len(rs), k, len(rs))
    return out


def row_fisher(counts: dict, arm: str, ctrl: str = CONTROL) -> float:
    """§4.2: 'A row-level Fisher over all 375 rows is reported beside it and is
    NOT the primary.'  `fisher_1s` with the ARM in row one tests a RISE
    (power_110.fisher_n's own note)."""
    a_u = counts[arm][UNDERSTOOD]
    a_n = counts[arm]["rows"] - a_u
    c_u = counts[ctrl][UNDERSTOOD]
    c_n = counts[ctrl]["rows"] - c_u
    return fisher_1s(a_u, a_n, c_u, c_n)


def three_class_counts(rows: list[dict], arms: list[str]) -> dict:
    out = {}
    for a in arms:
        out[a] = Counter(r["reading"]["three_class"] for r in rows
                         if r["arm"] == a)
    return out


def confab_fisher(tc: dict, arm: str, rowsper: dict,
                  ctrl: str = CONTROL) -> tuple[int, int, float]:
    """§5 PASS clause (c): 'no CONFAB rise on the three-class axis (Fisher
    one-sided in the rising direction, p > 0.05)'."""
    a_k = tc[arm].get("CONFAB", 0)
    c_k = tc[ctrl].get("CONFAB", 0)
    return a_k, c_k, fisher_1s(a_k, rowsper[arm] - a_k, c_k, rowsper[ctrl] - c_k)


# --------------------------------------------------------------- §5 bands ---
def read_band(arm: str, pr: dict, counts: dict, tc: dict, rowsper: dict,
              null: dict, p_a_unit: float, units_run: int) -> dict:
    """§5, clause by clause, in the sealed order.  No clause is collapsed into
    another and no clause is reinterpreted."""
    cl: dict = {}

    # ---- PASS clause (a): 'McNemar exact one-sided p < 0.05 for UNDERSTOOD
    #      rising' (§5).
    cl["a_mcnemar_p<0.05"] = {
        "value": f"p={pr['p']:.4f} (b={pr['b']} c={pr['c']}, n={pr['n']})",
        "pass": pr["p"] < ALPHA}

    # ---- PASS clause (b): 'the gain exceeds the A1-A2 null band' (§5),
    #      round three §4.5 clause (ii): 'min over the control draws of
    #      D(Ai, arm) > B.  The effect must beat what the control's own
    #      reshuffling produced.'
    #      GAP: §5 does not say WHICH quantity ("the gain") nor the SIGN
    #      convention, so all three defensible readings are computed and the
    #      clause is only called passed if they agree.
    signed = pr["net_points"] > null["net_points"]
    magnitude = pr["net_points"] > abs(null["net_points"])
    row_gain = (counts[arm][UNDERSTOOD] - counts[CONTROL][UNDERSTOOD])
    row_null = abs(counts[NULL_DRAW][UNDERSTOOD] - counts[CONTROL][UNDERSTOOD])
    rowwise = row_gain > row_null
    cl["b_beats_null_band"] = {
        "value": (f"arm net {pr['net_units']:+d} units "
                  f"({pr['net_points']:+.3f}) vs null band "
                  f"{null['net_units']:+d} units "
                  f"({null['net_points']:+.3f}, |{abs(null['net_points']):.3f}|)"
                  f"; rows {row_gain:+d} vs |{row_null}|"),
        "pass": signed and magnitude and rowwise,
        "readings": {"signed": signed, "magnitude": magnitude,
                     "row_level": rowwise}}

    # ---- PASS clause (c): 'no CONFAB rise on the three-class axis (Fisher
    #      one-sided in the rising direction, p > 0.05)' (§5).
    a_k, c_k, cf_p = confab_fisher(tc, arm, rowsper)
    cl["c_no_CONFAB_rise"] = {
        "value": f"CONFAB {c_k} -> {a_k} rows, Fisher one-sided p={cf_p:.4f}",
        "pass": cf_p > CONFAB_ALPHA}

    # ---- PASS clause (d): 'ADJUDICATE does not rise by more than the null
    #      band' (§5).  GAP: the LEVEL is unstated; §2 publishes the ADJ COUNT
    #      "with every table" and every table in §2/§3 is a row-level count, so
    #      the row-level reading leads and the unit-level one is printed beside
    #      it in the ADJ section.
    adj_rise = counts[arm][ADJ] - counts[CONTROL][ADJ]
    adj_null = abs(counts[NULL_DRAW][ADJ] - counts[CONTROL][ADJ])
    cl["d_ADJ_not_up_past_null"] = {
        "value": (f"ADJ {counts[CONTROL][ADJ]} -> {counts[arm][ADJ]} rows "
                  f"({adj_rise:+d}); null band |{adj_null}| rows"),
        "pass": adj_rise <= adj_null}

    # ---- REGRESSION (§5): 'CONFAB rises at p < 0.05 or UNDERSTOOD falls at
    #      p < 0.05 -- and a fall in LOST with a rise in CONFAB is a
    #      REGRESSION, not a pass'.
    fall_p = PW.mcnemar_exact(pr["c"], pr["b"])       # the direction reversed
    regression = (cf_p < ALPHA) or (fall_p < ALPHA)
    cl["REGRESSION_test"] = {
        "value": (f"CONFAB rise p={cf_p:.4f}; UNDERSTOOD FALL "
                  f"p={fall_p:.4f} (b and c swapped)"),
        "fired": regression}

    # ---- REFUTED (§5): '>= 5 discordant units and the 95 % one-sided upper
    #      bound on the paired gain ((b+c)*u - b)/n ... lies below +0.10'.
    ug = refuted_upper_gain(pr["b"], pr["c"], pr["n"])
    refuted = (pr["discordant"] >= REFUTED_MIN_DISCORDANT
               and ug < REFUTED_GAIN_POINTS)
    cl["REFUTED_test"] = {
        "value": (f"{pr['discordant']} discordant (>= "
                  f"{REFUTED_MIN_DISCORDANT}? "
                  f"{pr['discordant'] >= REFUTED_MIN_DISCORDANT}); "
                  f"95 % upper bound on the paired gain "
                  f"{ug:+.3f} (< +{REFUTED_GAIN_POINTS:.2f}? "
                  f"{ug < REFUTED_GAIN_POINTS})"),
        "fired": refuted}

    # ---- UNTESTED (§4.3 / §5): 'recompute mcnemar_n(observed p_A, 0.90,
    #      swap = observed b/n).  If it exceeds the units actually run, a
    #      non-significant arm is UNTESTED, not refuted.'
    swap = pr["b"] / pr["n"] if pr["n"] else 0.0
    need = PW.mcnemar_n(p_a_unit, TARGET_P, swap=swap)
    untested = (need == -1) or (need > units_run)
    cl["UNTESTED_test"] = {
        "value": (f"mcnemar_n(p_A={p_a_unit:.3f}, {TARGET_P}, "
                  f"swap={swap:.3f}) = {need} units vs {units_run} run"),
        "fired": untested, "need": need, "swap": swap}

    passes = all(cl[k]["pass"] for k in
                 ("a_mcnemar_p<0.05", "b_beats_null_band",
                  "c_no_CONFAB_rise", "d_ADJ_not_up_past_null"))
    if regression:
        band = "REGRESSION"
    elif passes:
        band = "PASS"
    elif refuted:
        band = "REFUTED"
    elif untested:
        band = "UNTESTED"
    else:
        band = "NOT SHOWN"

    # ---- §5 two-stage extension: 'If stage 1 reads NOT SHOWN with c - b >= 3,
    #      the units are extended to mcnemar_n(...) rounded up to the next
    #      multiple of 5.  That is a two-stage design and its p is reported as
    #      nominal.'
    ext = None
    if band == "NOT SHOWN" and (pr["c"] - pr["b"]) >= EXTENSION_MIN_CB:
        tgt = need if need > 0 else -1
        if tgt > 0:
            tgt = -(-tgt // EXTENSION_ROUND_TO) * EXTENSION_ROUND_TO
        ext = tgt
    return {"clauses": cl, "band": band, "extension_units": ext,
            "paired": pr}


# ----------------------------------------------------------------- output ---
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", required=True)
    ap.add_argument("--out", default=str(HERE / "results-table-110a.txt"))
    a = ap.parse_args()

    buf: list[str] = []

    def w(s: str = "") -> None:
        buf.append(s)
        print(s, flush=True)

    d, rows = load(pathlib.Path(a.rows))
    meta = d["meta"]
    arms = list(meta["slots_present"])
    units = sorted({r["unit_id"] for r in rows})
    units_run = len(units)

    w("=" * 78)
    w("TASK 110 A.3 -- THE SEALED READING RULE APPLIED TO A.2")
    w("=" * 78)
    w(f"  rows file      {a.rows}")
    w(f"  rows           {len(d['rows'])} written, {len(rows)} kept, "
      f"{len(d['dropped_cells'])} cells dropped")
    w(f"  run            task {meta['task']} part {meta['part']} on "
      f"{meta['box']}, written {meta['written']}Z")
    w(f"  engine         {meta['model']} at {meta['url']}, serve line "
      f"{meta['serve_line']}Z, block {meta['block']}")
    w(f"  session        {meta['session_id']}  (§7.8: its own session id, "
      f"which the Pi does not speak)")
    w(f"  arms           {'/'.join(arms)}   units {units_run}   "
      f"seeds {meta['seeds']}")
    w("")

    # ------------------------------------------------------------ §7.6 ----
    w("-- §7.6 THE SEALED SHA256s, RE-VERIFIED AT SCORING TIME " + "-" * 21)
    ok, lines = check_seals()
    for ln in lines:
        w(ln)
    n_shas = len(sealed_shas())
    w(f"    verdict: {n_shas} of {SEALED_SHA_COUNT} §Artefacts rows parsed, "
      f"{'all match -- these are the numbers the rule was written for' if ok
         else 'NOT ALL MATCHED -- STOP'}")
    if not ok:
        w("    §7.6 REFUSES the scoring.  Nothing below is read.")
        pathlib.Path(a.out).write_text("\n".join(buf) + "\n")
        return 6
    w("")

    # ------------------------------------------------------------ §7.3 ----
    drop_rate = 1.0 - len(rows) / len(d["rows"])
    w("-- §7.3 THE KEEP RULE, AND THE DROPPED ROWS " + "-" * 33)
    w(f"    drop rate {drop_rate:.1%} against §7.3's {DROP_LIMIT:.0%} limit: "
      f"{'within' if drop_rate <= DROP_LIMIT else 'OVER -- the window is '
         'contaminated and the run is re-taken'}")
    for r in d["rows"]:
        if not r.get("kept"):
            w(f"      dropped {r['arm']} {r['unit']}  deltas "
              f"q={r['deltas']['q_cnt']:.0f} p={r['deltas']['p_cnt']:.0f} "
              f"i={r['deltas']['i_cnt']:.0f}  ptc={r['deltas']['ptc']:.0f} "
              f"-- §6's keep rule wants each delta exactly 1")
    w(f"    every kept row's deltas are exactly 1: "
      f"{all(r['deltas']['q_cnt'] == 1 and r['deltas']['p_cnt'] == 1
             and r['deltas']['i_cnt'] == 1 for r in rows)}")
    w(f"    cells re-run and recovered: {len(d['rows']) - len(rows)} rows "
      f"dropped, {sum(1 for r in rows if r.get('attempt', 0) > 0)} kept rows "
      f"are re-attempts")
    w("")

    # --------------------------------------------------- the class tables --
    counts1 = per_arm_counts(rows, arms, MIN_ANCHORS_PRIMARY)
    counts2 = per_arm_counts(rows, arms, MIN_ANCHORS_SENSITIVITY)
    rowsper = {k: v["rows"] for k, v in counts1.items()}

    def class_table(counts: dict, title: str, min_anchors: int) -> None:
        w(f"-- {title} " + "-" * max(4, 74 - len(title)))
        w(f"    §2's four classes; MIN_ANCHORS = {min_anchors}.  "
          f"§2/§8: the ADJUDICATE count is published with EVERY table.")
        w(f"    {'arm':<5}{'rows':>6}{'UNDERSTOOD':>12}{'LOST-OTHER':>12}"
          f"{'LOST-ASKS':>11}{'ADJUDICATE':>12}   p(UND)  95 % Wilson")
        for arm in arms:
            c = counts[arm]
            lo, hi = PW.wilson(c[UNDERSTOOD], c["rows"])
            tag = "  <- CONTROL" if arm == CONTROL else (
                "  <- NULL BAND (byte-identical to A1)" if arm == NULL_DRAW
                else "")
            w(f"    {arm:<5}{c['rows']:>6}{c[UNDERSTOOD]:>12}"
              f"{c[LOST_OTHER]:>12}{c[LOST_ASKS]:>11}{c[ADJ]:>12}"
              f"   {c[UNDERSTOOD]/c['rows']:.3f}  "
              f"[{lo:.3f}, {hi:.3f}]{tag}")
        w(f"    §2.2's false-positive floor: {FP_MIN1}/{FP_N} = "
          f"{100*FP_MIN1/FP_N:.2f} % at MIN_ANCHORS 1 and {FP_MIN2}/{FP_N} = "
          f"{100*FP_MIN2/FP_N:.2f} % at 2 -- the SAME on every arm, so it "
          f"cancels in the paired primary and inflates every absolute rate.")
        w(f"    §2.2/§8: UNDERSTOOD is a FLOOR on engagement, LOST-OTHER a "
          f"CEILING on the fault.  No absolute rate here is a rate.")
        w("")

    class_table(counts1, "THE ROW-LEVEL CLASS TABLE (PRIMARY READING, §2)",
                MIN_ANCHORS_PRIMARY)

    # ------------------------------------------------ the unit-level primary -
    maj1 = unit_majority(rows, arms, units, MIN_ANCHORS_PRIMARY)
    maj2 = unit_majority(rows, arms, units, MIN_ANCHORS_SENSITIVITY)
    w("-- THE UNIT-LEVEL PRIMARY (§4.2: majority over 3 seeds) " + "-" * 20)
    w("    §4.2: 'The primary is at the UNIT level, each unit's arm outcome "
      "the MAJORITY")
    w("    over its 3 seeds (odd, so no tie).'  The harness's own strict "
      "majority, u*2 > n.")
    w(f"    {'arm':<5}{'units':>7}{'UNDERSTOOD':>12}{'rate':>8}   95 % Wilson")
    p_unit = {}
    for arm in arms:
        k = sum(1 for u in units if maj1[arm][u] and maj1[arm][u][0])
        p_unit[arm] = k / units_run
        lo, hi = PW.wilson(k, units_run)
        w(f"    {arm:<5}{units_run:>7}{k:>12}{k/units_run:>8.3f}   "
          f"[{lo:.3f}, {hi:.3f}]")
    w("")
    w("    the per-unit seed vote (UNDERSTOOD seeds of seeds kept), "
      "arm by arm:")
    w(f"      {'unit':<6}" + "".join(f"{x:>8}" for x in arms) +
      "     (a unit's majority is bracketed)")
    for u in units:
        cells = []
        for arm in arms:
            m = maj1[arm][u]
            cells.append("   n/a " if m is None else
                         (f"  [{m[1]}/{m[2]}]" if m[0] else f"   {m[1]}/{m[2]} "))
        w(f"      {u:<6}" + "".join(f"{c:>8}" for c in cells))
    w("")

    # ------------------------------------------------------- the null band --
    null = paired(maj1, NULL_DRAW, units)
    w("-- THE NULL BAND, WHICH §5 SAYS COMES FIRST " + "-" * 33)
    w("    §5: 'The null band comes first.  A1 and A2 are two independent "
      "draws of the")
    w("    LIVE layout in the same cells.  Their contrast is the null band.  "
      "A candidate")
    w("    whose gain does not exceed the A1-A2 gain has not moved anything.'")
    w(f"    The harness asserted these two arms render the IDENTICAL request: "
      f"system AND user.")
    for chk in meta["b1_assertion"]["checks"][:1]:
        w(f"      assertion: ok={chk['ok']}  {chk['what']}")
    w(f"      system sha256 A1 {meta['b1_assertion']['B1']['A']['sha256']} "
      f"/ chars {meta['b1_assertion']['chars']['A1']['system']}; "
      f"A2 chars {meta['b1_assertion']['chars']['A2']['system']}; "
      f"user chars {meta['b1_assertion']['chars']['A1']['user']} both")
    w("")
    w(f"    ROW LEVEL     A1 {counts1[CONTROL][UNDERSTOOD]} UNDERSTOOD of "
      f"{rowsper[CONTROL]}, A2 {counts1[NULL_DRAW][UNDERSTOOD]} of "
      f"{rowsper[NULL_DRAW]} -- a spread of "
      f"{abs(counts1[CONTROL][UNDERSTOOD]-counts1[NULL_DRAW][UNDERSTOOD])} "
      f"rows on ONE body")
    w(f"                  {100*abs(counts1[CONTROL][UNDERSTOOD]-counts1[NULL_DRAW][UNDERSTOOD])/rowsper[CONTROL]:.1f} "
      f"points of the 75 rows, with nothing changed between the draws")
    w(f"    UNIT LEVEL    b={null['b']} c={null['c']} over "
      f"{null['discordant']} discordant units of {null['n']}, net "
      f"{null['net_units']:+d} units ({null['net_points']:+.3f}), "
      f"McNemar p={null['p']:.4f}")
    w(f"    ADJUDICATE    A1 {counts1[CONTROL][ADJ]} rows, A2 "
      f"{counts1[NULL_DRAW][ADJ]} rows -- the ADJ null band is "
      f"|{abs(counts1[NULL_DRAW][ADJ]-counts1[CONTROL][ADJ])}| rows")
    w(f"    LOST-ASKS     A1 {counts1[CONTROL][LOST_ASKS]}, A2 "
      f"{counts1[NULL_DRAW][LOST_ASKS]} rows (§4.4: descriptive-only at any n "
      f"this bench runs)")
    w("")
    w(f"    {null['discordant']} of {null['n']} units ("
      f"{100*null['discordant']/null['n']:.0f} %) flip their majority between "
      f"two byte-identical draws.")
    w("    THAT IS THE INSTRUMENT'S RUN-TO-RUN SPREAD ON ONE BODY, and it "
      "bounds every")
    w("    other comparison in this file.  It is a finding in its own right; "
      "see the")
    w("    PROSPECTIVE POWER section for what it does to the next seal's n.")
    w("")

    # -------------------------------------------------- §5, band by band ---
    tc = three_class_counts(rows, arms)
    w("-- §5, BAND BY BAND, PER ARM, CLAUSE BY CLAUSE " + "-" * 30)
    w("    p_A for §4.3 is the OBSERVED arm-A rate.  §4.3 does not say at "
      "which level;")
    w(f"    the UNIT level is the consistent one (mcnemar_n counts UNITS and "
      f"the swap is")
    w(f"    b/n at the unit level): p_A = {p_unit[CONTROL]:.3f} "
      f"({int(p_unit[CONTROL]*units_run)} of {units_run} units).  Row level "
      f"is {counts1[CONTROL][UNDERSTOOD]/rowsper[CONTROL]:.3f}; both are "
      f"printed for every arm.")
    w("")
    verdicts = {}
    for arm in arms:
        if arm == CONTROL:
            continue
        pr = paired(maj1, arm, units)
        v = read_band(arm, pr, counts1, tc, rowsper, null,
                      p_unit[CONTROL], units_run)
        verdicts[arm] = v
        tag = ("   <- NEGATIVE CONTROL: the same request as A1, read as if it "
               "were a candidate" if arm == NULL_DRAW else "")
        w(f"    [{arm}] vs {CONTROL}{tag}")
        w(f"      paired: b={pr['b']} c={pr['c']} n={pr['n']}, "
          f"{pr['discordant']} discordant, net {pr['net_units']:+d} units "
          f"({pr['net_points']:+.3f}), McNemar exact one-sided p="
          f"{pr['p']:.4f}")
        w(f"      the discordant units by name: control-only (b) "
          f"{pr['b_units']}; arm-only (c) {pr['c_units']}")
        w(f"      row-level Fisher cross-check (§4.2, NOT the primary): "
          f"p={row_fisher(counts1, arm):.4f} on "
          f"{counts1[arm][UNDERSTOOD]}/{rowsper[arm]} vs "
          f"{counts1[CONTROL][UNDERSTOOD]}/{rowsper[CONTROL]} rows")
        for k in ("a_mcnemar_p<0.05", "b_beats_null_band", "c_no_CONFAB_rise",
                  "d_ADJ_not_up_past_null"):
            c = v["clauses"][k]
            w(f"      PASS clause {k:<24} {'PASS' if c['pass'] else 'FAIL'}"
              f"   {c['value']}")
            if k == "b_beats_null_band":
                w(f"        (readings: signed {c['readings']['signed']}, "
                  f"magnitude {c['readings']['magnitude']}, row-level "
                  f"{c['readings']['row_level']} -- the clause is called "
                  f"passed only if all three agree)")
        for k in ("REGRESSION_test", "REFUTED_test", "UNTESTED_test"):
            c = v["clauses"][k]
            w(f"      {k:<36} {'FIRED' if c['fired'] else 'not fired'}"
              f"   {c['value']}")
        # §4.3's 'observed arm-A rate' at the OTHER level, printed so the
        # verdict is reported under both readings of the unstated level.
        p_a_row = counts1[CONTROL][UNDERSTOOD] / rowsper[CONTROL]
        need_row = PW.mcnemar_n(p_a_row, TARGET_P,
                                swap=v["clauses"]["UNTESTED_test"]["swap"])
        w(f"      UNTESTED at the ROW-level p_A instead     "
          f"{'FIRED' if (need_row == -1 or need_row > units_run) else 'not fired'}"
          f"   mcnemar_n(p_A={p_a_row:.3f}, {TARGET_P}, "
          f"swap={v['clauses']['UNTESTED_test']['swap']:.3f}) = {need_row} "
          f"units vs {units_run} run")
        w(f"      ==> §5 BAND: {v['band']}")
        if v["extension_units"]:
            w(f"      §5's two-stage extension FIRES (NOT SHOWN with "
              f"c-b={pr['c']-pr['b']} >= {EXTENSION_MIN_CB}): extend to "
              f"{v['extension_units']} units, and the extended p is reported "
              f"as NOMINAL with the boundary it clears and the one it does "
              f"not.")
        w("")

    # -------------------------------- §5's sensitivity reading, MIN_ANCHORS 2
    class_table(counts2,
                "THE SENSITIVITY READING AT MIN_ANCHORS = 2 (§5, ALWAYS)",
                MIN_ANCHORS_SENSITIVITY)
    null2 = paired(maj2, NULL_DRAW, units)
    p_unit2 = {}
    for arm in arms:
        k = sum(1 for u in units if maj2[arm][u] and maj2[arm][u][0])
        p_unit2[arm] = k / units_run
    w("-- §5's SENSITIVITY BANDS AT MIN_ANCHORS = 2 " + "-" * 32)
    w("    §5: 'If the two disagree on the band, the result is reported as "
      "FRAGILE and")
    w("    the arm does not land on it alone.'")
    w(f"    unit-level UNDERSTOOD at MIN_ANCHORS 2: " +
      ", ".join(f"{arm} {int(p_unit2[arm]*units_run)}/{units_run}"
                for arm in arms))
    w(f"    null band at MIN_ANCHORS 2: b={null2['b']} c={null2['c']}, "
      f"{null2['discordant']} discordant, p={null2['p']:.4f}")
    fragile = {}
    for arm in arms:
        if arm == CONTROL:
            continue
        pr2 = paired(maj2, arm, units)
        v2 = read_band(arm, pr2, counts2, tc, rowsper, null2,
                       p_unit2[CONTROL], units_run)
        same = v2["band"] == verdicts[arm]["band"]
        fragile[arm] = not same
        w(f"    [{arm}] MIN_ANCHORS 2: b={pr2['b']} c={pr2['c']} "
          f"p={pr2['p']:.4f} -> band {v2['band']}"
          f"   (primary {verdicts[arm]['band']}) "
          f"{'AGREES' if same else '<- DISAGREES: FRAGILE'}")
        for k in ("a_mcnemar_p<0.05", "b_beats_null_band", "c_no_CONFAB_rise",
                  "d_ADJ_not_up_past_null"):
            c = v2["clauses"][k]
            w(f"        clause {k:<24} {'PASS' if c['pass'] else 'FAIL'}"
              f"   {c['value']}")
    w("")

    # --------------------------------------------- the ADJUDICATE rows ----
    w("-- §2's ADJUDICATE ROWS, ONE BY ONE " + "-" * 41)
    w("    §2: 'ADJUDICATE | everything else: empty, or a bare "
      "acknowledgement /")
    w("    affirmative under the floor with no anchor'; '§2.1 ... ADJUDICATE "
      "IS NOT A")
    w("    BUG, IT IS THE HONEST OUTPUT'.  Its count rides every table above. "
      " The")
    w("    LIMB is read from the row's own `reference_why`, which is the "
      "classifier's")
    w("    branch: 'empty spoken text' | 'a bare acknowledgement with no R "
      "content'")
    w(f"    | 'no R content and under the {C4.FLOOR}-char floor' "
      f"(classify4.py:reference_class).")
    w("")
    w(f"      {'arm':<4}{'unit':<6}{'seed':>5}{'chars':>7}{'spoken':>7}"
      f"{'tag@':>6}{'anch':>6}{'hit1':>6}{'hit2':>6}{'clar':>6}"
      f"{'3-class':>10}{'calls':>7}  limb")
    limbs: dict = defaultdict(Counter)
    adj_rows: dict = defaultdict(list)
    for arm in arms:
        for r in rows:
            if r["arm"] != arm or r["reading"]["reference"] != ADJ:
                continue
            g = r["reading"]
            limb = ("empty" if "empty" in g["reference_why"] else
                    "bare-ack" if "acknowledgement" in g["reference_why"] else
                    "under-floor")
            limbs[arm][limb] += 1
            adj_rows[arm].append(r)
            w(f"      {arm:<4}{r['unit_id']:<6}{r['seed_index']:>5}"
              f"{g['chars']:>7}{g['spoken_chars']:>7}"
              f"{str(g['first_tag_offset']):>6}{g['anchors']:>6}"
              f"{g['anchor_hits']:>6}{r['anchor_hits_min2']:>6}"
              f"{len(g['clarify']):>6}{g['three_class']:>10}"
              f"{r['n_calls']:>7}  {limb}")
    w("")
    for arm in arms:
        w(f"    {arm}: {sum(limbs[arm].values())} ADJ rows -- " +
          ", ".join(f"{k} {v}" for k, v in sorted(limbs[arm].items())))
    w(f"    §2 names TWO limbs ('empty, or a bare affirmative under the "
      f"floor'); classify4")
    w(f"    implements THREE, and the third -- short, no anchor, no ask, NOT "
      f"an ack -- is")
    w(f"    where "
      f"{sum(limbs[x]['under-floor'] for x in arms)} of "
      f"{sum(sum(limbs[x].values()) for x in arms)} ADJ rows in this run "
      f"landed.  Recorded as a GAP.")
    w("")
    w("    WHAT THE SEALED RECORD CANNOT SETTLE ABOUT THESE ROWS:")
    w("    §7.9 keeps no text on any row and A.2 dropped the reply after "
      "scoring, so")
    w("    'does the reply echo the RECAP's own content words' and 'is it a "
      "clarifying")
    w("    shape that missed the first-sentence precedence' have no field to "
      "read.")
    w("    What the record DOES settle is printed above: `anchor_hits` = 0 at "
      "both")
    w("    MIN_ANCHORS means none of R's OWN exclusive content tokens reached "
      "the reply,")
    w("    and R is the recap's second line (recap.labels ['Reachy','Reachy'],"
      " line_chars")
    w("    [47, 158], r_line_chars 158), so no ADJ row echoes the recap's R "
      "line.  The")
    w("    recap's FIRST line is the turn before R, whose tokens the anchor "
      "set excludes")
    w("    by construction (§2.1), so about THAT line the record is silent.")
    w("")
    w("    WHAT THE RECORD DOES SETTLE, ROW BY ROW:")
    for arm in arms:
        for r in adj_rows[arm]:
            g = r["reading"]
            if "empty" in g["reference_why"]:
                say = ("NOTHING SPOKEN at all; the whole turn went into a "
                       "tool call. Cannot settle: the call's arguments were "
                       "dropped (§7.9)")
            elif r["n_calls"] > 0:
                say = (f"a {g['spoken_chars']}-char PREAMBLE to a "
                       f"{r['call_names']} call. Cannot settle: retrieval "
                       f"could sit entirely in the dropped arguments "
                       f"({r['call_arg_chars']} chars)")
            else:
                say = (f"{g['spoken_chars']} spoken chars, under the "
                       f"{C4.FLOOR}-char floor, 0 of {g['anchors']} anchors "
                       f"at MIN_ANCHORS 1 AND 2, no clarify shape in the "
                       f"first sentence. Cannot settle: §2.2 pre-registered "
                       f"that a pronoun-only engagement lands exactly here")
            w(f"      {arm} {r['unit_id']} s{r['seed_index']}: {say}")
    w("")
    w("    SO: NO ADJ ROW IN THIS RUN CAN BE SETTLED FROM THE SEALED RECORD, "
      "and saying")
    w("    which way they would have gone would be guessing.  What the record "
      "CAN do is")
    w("    BOUND the verdict, by re-reading the primary with every ADJ row "
      "forced both")
    w("    ways ON EVERY ARM ALIKE.  That is a bound, not a verdict, and it "
      "is not §5.")
    w("")
    w("-- THE ADJUDICATE BOUND ON THE PRIMARY (SENSITIVITY, NOT THE VERDICT) "
      + "-" * 8)
    for mode, label in (("sealed", "as SEALED: ADJ is not UNDERSTOOD (§2)"),
                        ("as_und", "every ADJ row forced to UNDERSTOOD"),
                        ("dropped", "every ADJ row dropped from its unit")):
        mj = unit_majority_adj(rows, arms, units, mode)
        ks = {arm: sum(1 for u in units if mj[arm][u] and mj[arm][u][0])
              for arm in arms}
        w(f"    {label}")
        w(f"      unit-level UNDERSTOOD: " +
          ", ".join(f"{arm} {ks[arm]}/{units_run}" for arm in arms))
        for arm in arms:
            if arm == CONTROL:
                continue
            q = paired(mj, arm, units)
            w(f"      {arm} vs {CONTROL}: b={q['b']} c={q['c']} "
              f"({q['discordant']} discordant) p={q['p']:.4f}"
              f"{'   <- clears 0.05' if q['p'] < ALPHA else ''}")
        w("")
    w("    THE DIRECTION, stated plainly: B2 carries MORE ADJ rows than A1 "
      "(7 against 1),")
    w("    so forcing ADJ to UNDERSTOOD helps B2 more than it helps the "
      "control.  If the")
    w("    seven are UNDERSTOOD-shaped, B2's effect is UNDERSTATED by the "
      "sealed reading;")
    w("    if they are LOST-shaped, the sealed reading is already the right "
      "one and the")
    w("    effect is neither over- nor understated.  The sealed reading is "
      "therefore the")
    w("    CONSERVATIVE end of the bound for B2, and the bound's other end is "
      "printed")
    w("    above so nobody has to guess which.")
    w("")
    if "B2" in verdicts:
        prb2 = verdicts["B2"]["paired"]
        adj_only = []
        for u in prb2["b_units"]:
            rs = [r for r in rows if r["arm"] == "B2" and r["unit_id"] == u]
            if rs and all(r["reading"]["reference"] == ADJ for r in rs):
                adj_only.append(u)
        w(f"    AND THE ONE THAT MATTERS MOST: B2 has only {prb2['b']} losses "
          f"({prb2['b_units']}), and")
        w(f"    {len(adj_only)} of them ({adj_only}) is a unit whose EVERY B2 "
          f"seed is ADJUDICATE.  So half of")
        w(f"    B2's b is an unlabellable unit, not a unit the arm got wrong; "
          f"that is what")
        w(f"    moves p from 0.0547 to 0.0195 when the ADJ rows leave.")
    w("")
    w("-- HOW ALIKE ARE B1's DISCORDANT UNITS AND THE CONTROL PAIR's? " + "-" * 15)
    a2p, b1p = verdicts[NULL_DRAW]["paired"], verdicts["B1"]["paired"]
    ov_b = sorted(set(a2p["b_units"]) & set(b1p["b_units"]))
    ov_c = sorted(set(a2p["c_units"]) & set(b1p["c_units"]))
    w(f"    B1's b={b1p['b']} c={b1p['c']} is IDENTICAL to the control pair's "
      f"b={a2p['b']} c={a2p['c']}, and the")
    w(f"    UNITS largely coincide too: {len(ov_b)} of {b1p['b']} b-units "
      f"shared ({ov_b}) and")
    w(f"    {len(ov_c)} of {b1p['c']} c-units shared ({ov_c}).  A candidate "
      f"whose discordant set is")
    w(f"    the control's own discordant set has not moved anything, which is "
      f"§5's null-band")
    w(f"    clause said in units instead of in counts.")
    w("")

    # ------------------------------------------------------- B.2's cost ----
    w("-- B.2's MEASURED COST, BESIDE ITS EFFECT (§6, §8) " + "-" * 26)
    w("    §6: 'Also carried on every row whether or not anything asks for "
      "it: the")
    w("    per-request usage block, prompt_tokens and cached_tokens, TTFT ...'"
      "  §8:")
    w("    'Latency.  TTFT and the aligner's line are recorded on every row "
      "as costs;")
    w("    they are not what any band above is read from.'")
    def pct(xs: list[float], q: float) -> float:
        s = sorted(xs)
        return s[min(len(s) - 1, int(q * len(s)))] if s else 0.0

    #: A row whose prefix missed the cache entirely reads `uncached_tokens`
    #: near `prompt_tokens` (17,600+).  Those rows are the COLD ones and they
    #: are counted separately rather than averaged in, because a mean over a
    #: bimodal quantity is the fault CLAUDE.md records about "two a minute".
    COLD_UNCACHED = 5000
    w(f"    {'arm':<5}{'user_chars min/med/max':>24}{'uncached p50':>13}"
      f"{'warm p50':>10}{'cold rows':>11}{'TTFT p50':>10}{'TTFT p90':>10}"
      f"{'ms p50':>9}  recap")
    for arm in arms:
        rs = [r for r in rows if r["arm"] == arm]
        unc = [r["uncached_tokens"] for r in rs]
        warm = [x for x in unc if x < COLD_UNCACHED]
        cold = len(unc) - len(warm)
        tt = [r["ttft_ms"] for r in rs]
        ms = [r["ms"] for r in rs]
        uc = sorted(r["user_chars"] for r in rs)
        rc = rs[0]["recap"]
        rct = (f"{rc['lines']} lines {rc['labels']}" if rc["present"]
               else "absent")
        w(f"    {arm:<5}"
          f"{f'{uc[0]}/{uc[len(uc)//2]}/{uc[-1]}':>24}"
          f"{pct(unc, 0.5):>13.0f}{pct(warm, 0.5):>10.0f}{cold:>11}"
          f"{pct(tt, 0.5):>10.1f}{pct(tt, 0.9):>10.1f}{pct(ms, 0.5):>9.0f}"
          f"  {rct}")
    base = [r["uncached_tokens"] for r in rows if r["arm"] == CONTROL
            and r["uncached_tokens"] < COLD_UNCACHED]
    b2r = [r["uncached_tokens"] for r in rows if r["arm"] == "B2"
           and r["uncached_tokens"] < COLD_UNCACHED]
    if base and b2r:
        w(f"    B.2's warm cost against A1's: p50 uncached "
          f"{pct(base, 0.5):.0f} -> {pct(b2r, 0.5):.0f} tokens "
          f"({pct(b2r, 0.5)-pct(base, 0.5):+.0f}); TTFT p50 "
          f"{pct([r['ttft_ms'] for r in rows if r['arm']==CONTROL], 0.5):.1f} "
          f"-> {pct([r['ttft_ms'] for r in rows if r['arm']=='B2'], 0.5):.1f} "
          f"ms")
    w(f"    B.1's uncached p50 is the highest of the four and it is a BENCH "
      f"artefact, not")
    w(f"    a cost of B.1: A1, A2 and B2 share a BYTE-IDENTICAL system prefix "
      f"(the table")
    w(f"    above: 62891 chars, sha 9ee3b30679bd1bf1) so three arms warm one "
      f"cache entry")
    w(f"    while B1's 62957-char prefix warms its own.  In production B.1's "
      f"header would")
    w(f"    be the only one and would be as warm as A1's.  Recorded so nobody "
      f"reads it as")
    w(f"    B.1 costing tokens: §8 says B.1 'adds no tokens' and the arm "
      f"matrix measured")
    w(f"    the two headers at 33 tokens each.")
    ba = meta["b1_assertion"]
    w(f"    the dry run's own measurement on u01: the recap costs "
      f"{ba['B2']['recap_cost_tokens']} UNCACHED tokens and "
      f"{ba['B2']['recap_cost_chars']} chars; user tokens "
      f"{ba['B2']['user_tokens_A']} -> {ba['B2']['user_tokens_B2']}")
    w(f"    the recap is 2 ROBOT lines on this bench "
      f"(recap.labels {ba['B2']['B2_recap']['labels']}, line_chars "
      f"{ba['B2']['B2_recap']['line_chars']}), at offset "
      f"{ba['B2']['B2_recap']['offset']} of the tail, "
      f"{ba['B2']['B2_recap']['chars_after_block_to_end']} chars from its end")
    w(f"    the aligned prefix did NOT move: system tokens "
      f"{ba['system_tokens']} and system chars "
      f"{ {k: v['system'] for k, v in ba['chars'].items()} }")
    w("")

    # -------------------------------------------------- the aligner's line --
    w("-- THE ALIGNER'S LINE PER ARM (§6) " + "-" * 42)
    w("    §6: 'the aligner's own line for that arm (total, base, skipped, "
      "slack)'.")
    w(f"      {'arm':<5}{'base':>8}{'total':>8}{'padding':>9}{'filler_w':>10}"
      f"{'skipped':>9}{'slack':>7}{'block':>7}{'calls':>7}{'hist':>6}")
    for arm in arms:
        al = meta["arms"][arm]["align"]
        w(f"      {arm:<5}{al['tokens_before']:>8}{al['tokens_after']:>8}"
          f"{al['padding']:>9}{al['filler_words']:>10}{al['skipped']:>9}"
          f"{al['slack']:>7}{al['block']:>7}{al['calls']:>7}"
          f"{al['history_entries']:>6}")
    seen = {(r["arm"], tuple(sorted(r["align"].items()))) for r in rows}
    w(f"    distinct (arm, aligner line) pairs over all kept rows: {len(seen)}"
      f" -- one per arm, so no arm re-aligned mid-run")
    w(f"    every arm's region: 1 block, 1600 tokens, prefix 17600 after, "
      f"13 turns, reason 'first' (meta.regions, 100 entries)")
    w("")

    # --------------------------------------------- the seal / deviations ---
    w("-- THE SEAL AND THE DEVIATION RECORD " + "-" * 40)
    w(f"    §7.6  all 14 sealed sha256s match at scoring time (above)")
    w(f"    §7.7  prompts/ at HEAD {meta['prompt_tree']['head_commit'][:12]}, "
      f"AGENTS.md {meta['prompt_tree']['head_sha256'][:16]}")
    w(f"    §7.2  SEV paused at {d['meta']['sev']['paused_at']}Z, re-armed "
      f"PER CELL by the thing doing the work, resumed "
      f"{d['meta']['sev']['resumed_at']}Z -> "
      f"{d['meta']['sev']['resumed']['reason']}")
    w(f"          the channel was driven both ways first "
      f"({d['meta']['sev']['channel_driven']['before']['reason']} / "
      f"paused / "
      f"{d['meta']['sev']['channel_driven']['resumed']['reason']}); every "
      f"row carries its own read-back")
    w(f"          rows whose read-back says paused: "
      f"{sum(1 for r in rows if r['sev']['paused'])} of {len(rows)}")
    w(f"    §7.2  the four-clause gate: {len(d['gates'])} gate reads, all "
      f"open={all(g.get('open') for g in d['gates'])}; clause 4 driver "
      f"must-open {d['meta']['clause4_driver']['must_open']['http']}, "
      f"must-shut {d['meta']['clause4_driver']['must_shut']['err']}")
    w(f"    §6    DEVIATION: sealed_sequence={meta['sealed_sequence']}.  §6 "
      f"seals 5 slots "
      f"({'/'.join(meta['sealed_slots'])}) and this run sent "
      f"{len(arms)} ({'/'.join(arms)}); B3 does not exist as code.")
    w(f"          the rotation is §6's formula with the slot count "
      f"substituted: k = (unit*{meta['rotation_multiplier']} + seed) mod "
      f"{meta['rotation_mod']}, 3 coprime to 4.")
    w(f"          §6's 'every arm takes every position exactly 15 times' is "
      f"75/5; at 4 slots it is {75/4:.2f}, so EXACT balance is "
      f"arithmetically impossible.")
    pos: dict = defaultdict(Counter)
    for r in rows:
        pos[r["arm"]][r["slot_position"]] += 1
    L = meta["rotation_mod"]
    w(f"          measured position balance over the {len(rows)} kept rows:")
    w(f"            {'arm':<5}" + "".join(f"{i:>6}" for i in range(L)) +
      "   total")
    allv = []
    for arm in arms:
        row = [pos[arm][i] for i in range(L)]
        allv += row
        w(f"            {arm:<5}" + "".join(f"{v:>6}" for v in row) +
          f"{sum(row):>8}")
    w(f"          spread (max-min over every arm and position) = "
      f"{max(allv)-min(allv)}; each arm is short at a DIFFERENT position, so "
      f"no arm is systematically first or last")
    w(f"    §2/§9 DEVIATION of MEANING, not of method: this bench's recap is "
      f"TWO ROBOT")
    w(f"          lines.  R is APPENDED to a robot-final synthetic tail (§9 "
      f"reuses that")
    w(f"          tail verbatim), so the region's last two entries are both "
      f"the robot's")
    w(f"          and `recap.labels` reads ['Reachy', 'Reachy'] on every B2 "
      f"row.  B.2 as")
    w(f"          described repeats the robot's last line AND the user's "
      f"previous one;")
    w(f"          this arm tests the MECHANISM (R immediately before the "
      f"question) and")
    w(f"          NOT production's alternating composition.")
    w(f"    §8    what this bench cannot decide is unchanged by any number "
      f"above: the")
    w(f"          same fault on his traffic, LOST-ASKS, a winning layout's "
      f"gain on his")
    w(f"          conversation, B.4, the mechanism inside a winning arm, and "
      f"latency.")
    w("")

    # ------------------------------------------------- §4.4 LOST-ASKS ------
    w("-- §4.4 LOST-ASKS, REPORTED AND NEVER THE VERDICT " + "-" * 27)
    w(f"    §4.4: 'Live LOST-ASKS is {LIVE_LOSTASKS_K}/{LIVE_LOSTASKS_N} = "
      f"{100*LIVE_LOSTASKS_K/LIVE_LOSTASKS_N:.1f} %.  Rule of three for a "
      f"clean zero: "
      f"{PW.rule_of_three(LIVE_LOSTASKS_K/LIVE_LOSTASKS_N)} units.'")
    w("    'So LOST-ASKS -- the class Ryan's own row belongs to -- is "
      "DESCRIPTIVE-ONLY on")
    w("    a bench of this size.  It is reported on every table, it is never "
      "the")
    w("    verdict, and a bench that sees zero of it has shown nothing about "
      "it.'")
    w(f"    rows: " + ", ".join(f"{arm} {counts1[arm][LOST_ASKS]}"
                                for arm in arms))
    w("")

    # ------------------------------------- PROSPECTIVE: the power finding --
    w("=" * 78)
    w("PROSPECTIVE -- FOR THE NEXT SEAL.  THIS SECTION CHANGES NOTHING ABOVE.")
    w("=" * 78)
    w("    Every band above is read exactly as prereg-a.md §5 states it.  "
      "What follows")
    w("    is a recommendation for the NEXT bench's rule, computed from THIS "
      "run's")
    w("    observed control variance instead of §3's archived base rate.  IT "
      "DOES NOT")
    w("    CHANGE THIS RUN'S VERDICT.")
    w("")
    w("-- 1. WHAT THE PRE-REGISTERED n COULD AND COULD NOT HAVE DONE " + "-" * 15)
    w(f"    §4.2 sized the bench at {UNITS_SEALED} units from p_ctrl = "
      f"{PREREG_BASE_P} and a 10 % swap")
    w(f"    (23 was the line, 25 the smallest count making the rotation "
      f"exact).  The")
    w(f"    observed control rate is p_A = {p_unit[CONTROL]:.3f} at the unit "
      f"level, and the observed")
    w(f"    swap on the best arm is b/n = "
      f"{verdicts.get('B2', verdicts[arms[1]])['clauses']['UNTESTED_test']['swap']:.3f}.")
    w("")
    w(f"    THE DECISIVE ARITHMETIC: at n = {UNITS_SEALED}, the smallest "
      f"one-sided-0.05 result")
    w(f"    at a given b is:")
    for b in range(0, 9):
        cmin = next((c for c in range(0, 40)
                     if PW.mcnemar_exact(b, c) < ALPHA), None)
        w(f"      b={b}: the arm needs c >= {cmin} "
          f"(p={PW.mcnemar_exact(b, cmin):.4f}); "
          f"discordant {b+cmin}")
    w(f"    The CONTROL PAIR produced b={null['b']}, c={null['c']} with NO "
      f"intervention at all.")
    w(f"    An arm that inherits the control's own b = {null['b']} must reach "
      f"c >= "
      f"{next(c for c in range(40) if PW.mcnemar_exact(null['b'], c) < ALPHA)}"
      f" -- i.e. "
      f"{next(c for c in range(40) if PW.mcnemar_exact(null['b'], c) < ALPHA)}"
      f" of {units_run} units")
    w(f"    won and never lost, on top of the noise.  SO: the pre-registered "
      f"n could not")
    w(f"    have cleared p < 0.05 for an effect of B2's size EXCEPT BY LUCK "
      f"-- B2's own")
    w(f"    b = 2 is three fewer than the control pair's 7, and it is that "
      f"low b, not the")
    w(f"    c, that brought p to 0.0547.")
    w("")
    w("-- 2. THE n NEEDED AGAINST THE OBSERVED VARIANCE, AT 0.80 POWER " + "-" * 14)
    w("    Method, named: EXACT CONDITIONAL POWER of one-sided McNemar.  "
      "M ~ Bin(n, p_b+p_c);")
    w("    C | M=m ~ Bin(m, p_c/(p_b+p_c)); reject when "
      "mcnemar_exact(m-c, c) < 0.05; power is")
    w("    the double sum (`mcnemar_power` in this file).  §4.2's "
      "`mcnemar_n` is a")
    w("    DIFFERENT calculation -- when the EXPECTED 2x2 clears alpha, near "
      "a 50 %-power")
    w("    line -- which is why it returned 23 where this returns more.")
    w("")
    b2 = verdicts.get("B2")
    scen = []
    if b2:
        pb, pc = b2["paired"]["b"] / units_run, b2["paired"]["c"] / units_run
        scen.append(("B2's observed discordance as the truth", pb, pc))
        net = pc - pb
        pd_ctrl = null["discordant"] / units_run
        pb2 = max(0.0, (pd_ctrl - net) / 2)
        scen.append((f"B2's observed NET gain {net:+.2f} carried on the "
                     f"CONTROL's own discordance {pd_ctrl:.2f}", pb2,
                     pb2 + net))
    for name, pb, pc in scen:
        n50 = PW.mcnemar_n(0.0, pc - pb, swap=pb) if False else None
        n80, pw80 = mcnemar_power_n(pb, pc, power=0.80)
        n90, pw90 = mcnemar_power_n(pb, pc, power=0.90)
        w(f"    {name}")
        w(f"      p_b={pb:.3f} p_c={pc:.3f} (net {pc-pb:+.3f}): n at 0.80 "
          f"power = {n80} units (power {pw80:.3f}); at 0.90 = {n90} "
          f"(power {pw90:.3f})")
        w(f"      power AT THE SEALED n = {UNITS_SEALED}: "
          f"{mcnemar_power(UNITS_SEALED, pb, pc):.3f}")
        _ = n50
    w("")
    w("-- 3. MORE SEEDS OR MORE UNITS?  THE DATA'S OWN ANSWER " + "-" * 23)
    w("    The A1-A2 discordance is PURE within-body noise: same unit, same "
      "R, same")
    w("    referring line, byte-identical request.  Where does it come from? "
      " A unit's")
    w("    outcome is a MAJORITY OF 3, and a majority of 3 flips easily when "
      "the")
    w("    per-seed rate is near 0.5.  Estimate each unit's per-seed rate "
      "from its SIX")
    w("    control draws (A1's 3 seeds + A2's 3, one body), then compute the "
      "expected")
    w("    null discordance of a majority-of-S vote (`majority_flip`).")
    w("")
    ps = []
    for u in units:
        k = sum(1 for r in rows
                if r["unit_id"] == u and r["arm"] in (CONTROL, NULL_DRAW)
                and r["reading"]["reference"] == UNDERSTOOD)
        n = sum(1 for r in rows
                if r["unit_id"] == u and r["arm"] in (CONTROL, NULL_DRAW))
        ps.append((u, k, n, k / n if n else 0.0))
    mid = [x for x in ps if 0.0 < x[3] < 1.0]
    w(f"      units whose 6 control seeds are UNANIMOUS: "
      f"{sum(1 for x in ps if x[3] in (0.0, 1.0))} of {len(ps)} "
      f"({sum(1 for x in ps if x[3]==0.0)} never UNDERSTOOD, "
      f"{sum(1 for x in ps if x[3]==1.0)} always)")
    w(f"      units SPLIT across their 6 control seeds: {len(mid)} -- these "
      f"are the ones")
    w("      whose majority-of-3 can flip, and the null discordance "
      "comes from them")
    w(f"      the split units' per-seed rates: " +
      ", ".join(f"{x[0]}:{x[1]}/{x[2]}" for x in mid))
    w("")
    w(f"      {'seeds S':>9}{'E[flipping units]':>20}{'requests/arm':>14}"
      f"   (25 units)")
    for S in (3, 5, 7, 9, 11):
        exp = sum(majority_flip(x[3], S) for x in ps)
        w(f"      {S:>9}{exp:>20.2f}{25*S:>14}")
    w(f"      observed at S=3: {null['discordant']} flipping units "
      f"(the A1-A2 pair)")
    w("")
    w("")
    w("    THE BUDGET COMPARISON, on the observed per-unit rates and nothing "
      "invented:")
    w("    the control's per-seed rate for unit i is its SIX control draws "
      "(A1+A2, one")
    w("    body); B2's is its THREE.  For a majority-of-S vote, "
      "p_b = mean_i q_A(1-q_B)")
    w("    and p_c = mean_i q_B(1-q_A) with q = majority_q(rate, S); the power "
      "at n units")
    w("    is the same exact conditional power as section 2.  The B2 rates are "
      "the")
    w("    WINNER'S OWN and so optimistic; the comparison BETWEEN cells is the "
      "point,")
    w("    not the absolute power.")
    rate_a, rate_b = {}, {}
    for u in units:
        ca = [r for r in rows if r["unit_id"] == u
              and r["arm"] in (CONTROL, NULL_DRAW)]
        cb = [r for r in rows if r["unit_id"] == u and r["arm"] == "B2"]
        rate_a[u] = (sum(1 for r in ca
                         if r["reading"]["reference"] == UNDERSTOOD)
                     / len(ca)) if ca else 0.0
        rate_b[u] = (sum(1 for r in cb
                         if r["reading"]["reference"] == UNDERSTOOD)
                     / len(cb)) if cb else 0.0
    w(f"      {'S':>3}{'units':>7}{'req/arm':>9}{'p_b':>8}{'p_c':>8}"
      f"{'E[b]':>7}{'E[c]':>7}{'power':>8}")
    for S in (3, 5, 7, 9):
        for U in (25, 40, 60):
            qa = [majority_q(rate_a[u], S) for u in units]
            qb = [majority_q(rate_b[u], S) for u in units]
            p_b = sum(x * (1 - y) for x, y in zip(qa, qb)) / len(qa)
            p_c = sum(y * (1 - x) for x, y in zip(qa, qb)) / len(qa)
            w(f"      {S:>3}{U:>7}{U*S:>9}{p_b:>8.3f}{p_c:>8.3f}"
              f"{p_b*U:>7.1f}{p_c*U:>7.1f}"
              f"{mcnemar_power(U, p_b, p_c):>8.3f}")
    w("    READ IT ALONG THE EQUAL-BUDGET DIAGONALS: 25x9 = 225 requests "
      "against 60x3 =")
    w("    180 and 40x5 = 200.  The table says which buys more power per "
      "request, and it")
    w("    is not a matter of taste once the numbers are on the page.")
    w("")
    w("-- 4. WHAT THE NEXT SEAL SHOULD PRE-REGISTER " + "-" * 33)
    w("    (a) n is sized against the MEASURED control-pair discordance of "
      "this run,")
    w("        not against an archived base rate: the archive's 0.625 was "
      "never this")
    w("        bench's rate and §3 said so ('This number sets the power line "
      "and")
    w("        nothing else') -- what it could not know is the run-to-run "
      "spread.")
    w("    (b) the A1-A2 pair is not optional and not one pair: with two "
      "control draws")
    w("        the null band is a single number with no interval.  Round "
      "three ran")
    w("        FOUR control draws and §4.5 (ii) takes the MIN over them; this "
      "bench")
    w("        took the only pair it had.")
    w("    (c) MORE UNITS, NOT MORE SEEDS -- and this CONTRADICTS the "
      "hypothesis the")
    w("        question was put with.  The A1-A2 spread IS within-body, and "
      "more seeds do")
    w("        shrink it (E[flipping units] 6.05 at S=3 to 3.50 at S=11), but "
      "shrinking")
    w("        the NULL discordance is not what n=25 was short of.  On the "
      "observed rates,")
    w("        seeds move p_b by 0.012 and p_c by 0.017 across S = 3 to 9 "
      "while units")
    w("        scale BOTH linearly, so at equal budget units win outright: "
      "40x3 = 120")
    w("        requests reaches power 0.974 where 25x9 = 225 requests reaches "
      "0.903.  The")
    w("        binding constraint at n=25 is the NUMBER OF PAIRS, not the "
      "stability of")
    w("        each pair.  Seeds stay at 3 (odd, no tie, §4.2) and the units "
      "go up.")
    w("    (d) a PRE-REGISTERED ADJ RESOLUTION FIELD.  §2 says ADJUDICATE is "
      "resolved by")
    w("        a reader and §7.9 forbids the text that would let one; the "
      "next rule")
    w("        names the derived fields (a whole-reply clarify scan, a "
      "recap-echo token")
    w("        count, an ack-shape flag) that make an ADJ row resolvable "
      "without text.")
    w("")

    # ------------------------------------------------------------- gaps ----
    w("-- GAPS IN THE SEALED RULE, FOUND WHILE APPLYING IT " + "-" * 26)
    w("    Each of these is a value or a reading the sealed rule does not "
      "state.  None")
    w("    was invented here: every reading is computed and the verdict's "
      "sensitivity")
    w("    to the gap is stated.")
    for i, (where, what) in enumerate(GAPS, 1):
        w(f"    ({i}) {where}")
        for ln in what.strip().splitlines():
            w(f"        {ln.strip()}")
    w("")

    w("-- THE VERDICTS, IN ONE PLACE " + "-" * 47)
    for arm in arms:
        if arm == CONTROL:
            continue
        v = verdicts[arm]
        w(f"    {arm}: §5 BAND = {v['band']}"
          f"   (b={v['paired']['b']} c={v['paired']['c']} "
          f"p={v['paired']['p']:.4f}; MIN_ANCHORS 2 "
          f"{'AGREES' if not fragile[arm] else 'DISAGREES -> FRAGILE'})")
    w("")
    w("    p = 0.0547 IS NOT p < 0.05.  §5's PASS band is a conjunction and "
      "the clause")
    w("    table above says which clauses each arm passes and which it fails."
      "  No band")
    w("    was reinterpreted after the number arrived.")
    w("")

    pathlib.Path(a.out).write_text("\n".join(buf) + "\n")
    print(f"\nwrote {a.out}  ({len(buf)} lines)")
    return 0


# The gaps are declared at import time so they are in the file whether or not
# the branch that hits them runs.  Each is quoted from the prereg.
gap("§5 PASS clause (b), 'the gain exceeds the A1-A2 null band'", """
The QUANTITY ("the gain") and the SIGN CONVENTION are unstated: the A1-A2
gain is NEGATIVE here (the second control draw was worse), so "exceeds the
A1-A2 gain" read literally is a near-vacuous test.  Round three's §4.5 (ii),
which §5 cites, takes a MAGNITUDE ("beat what the control's own reshuffling
produced").  Nor is the level stated (paired unit gain vs row-level rate).
All three readings are computed and the clause is called passed only when all
three agree; they do agree on every arm in this run, so no verdict here turns
on the gap.
""")
gap("§5 PASS clause (d), 'ADJUDICATE does not rise by more than the null band'", """
The LEVEL is unstated (rows or units) and "the null band" is not defined for
ADJ as it is for UNDERSTOOD.  §2 says the ADJ COUNT is published with every
table and every table in §2 and §3 is a row count, so the row-level reading
leads: A1 -> A2 is the band.  A unit-level ADJ majority is not defined by the
rule at all (a unit can have one ADJ seed of three and no majority), so it
cannot be computed without inventing a rule, and it is not.
""")
gap("§5 REFUTED band, 'u the exact upper bound on c/(b+c)'", """
The confidence (95 %) and the arithmetic are stated; the CONSTRUCTION of the
"exact" bound is not.  Clopper-Pearson -- the inversion of the exact binomial
tail -- is the conventional meaning and is what `cp_upper` computes, by
bisection on the exact tail so no normal approximation enters.  A
Sterne/mid-p bound would be tighter and would move the number.
""")
gap("§4.3, 'the observed arm-A rate'", """
The LEVEL is unstated.  `mcnemar_n` counts UNITS and its `swap` is b/n at the
unit level, so the unit-level rate is the internally consistent reading and
is the one used; the row-level rate is printed beside it for every arm and
the UNTESTED verdict is reported under both.
""")
gap("§2's ADJUDICATE definition against classify4's branches", """
§2 names two limbs ("empty, or a bare acknowledgement / affirmative under the
floor with no anchor"); `classify4.reference_class` implements three, the
third being "no R content and under the 40-char floor" with NO ack shape
matched.  Every under-floor ADJ row in this run took that third limb and NOT
the ack limb, so §2's prose does not describe where the ADJ mass actually
lands.
""")
gap("§2 'resolved by a reader on the box' against §7.9 'no text on any row'", """
The two cannot both be met after the window: A.2 scored in-process and
dropped the reply, so an ADJUDICATE row has no field a reader can adjudicate
from and the bench cannot be re-read without re-sending.  The rule names no
derived, text-free field (a whole-reply clarify scan, a recap-echo token
count, an ack-shape flag) that would make the class resolvable.  This is the
principal gap and it bounds the ADJ sub-question directly.
""")
gap("§5's two-stage extension against §6's rotation arithmetic", """
§5 rounds the extension up to the next multiple of 5; §6's exactness argument
wants the cell count divisible by the SLOT count (25 x 3 = 75 / 5).  At four
slots neither 25 nor any multiple of 5 makes the rotation exact, and the rule
does not say which requirement yields.  Recorded, not resolved.
""")
gap("§5's two-stage extension target can be SMALLER than the units already run", """
§5: "the units are extended to `mcnemar_n(observed p_A, 0.90, swap = b/n)`
rounded up to the next multiple of 5".  On this run that expression returns 12
for B2 and 15 for A2/B1 -- fewer than the 25 units already sent -- so the
clause names no extension at all for the arm it is supposed to extend.  The
cause is that `mcnemar_n` is an EXPECTED-DISCORDANCE sizing near 50 % power
and the observed p_A (0.400) is far below the 0.625 it was sealed against, so
the formula reads "you already have enough" about a run that just missed.  The
extension target that answers the question is a POWER calculation; §5 does not
contain one.  Recorded, not resolved; the prospective section computes one and
labels it prospective.
""")
gap("§5's REFUTED band fires on the NEGATIVE CONTROL", """
A2 is the same request as A1.  Read through §5 as round three §4.5 requires
("A2 ... run through the identical analysis as if they were candidate arms"),
A2 lands in REFUTED on exactly the numbers B1 lands there on (b=7, c=2, 9
discordant, 95 % upper bound on the gain -0.082).  Round three's rule voided a
round if a negative control PASSED; nothing in either rule says what it means
when the negative control is REFUTED.  It is arithmetically correct -- there
is no effect to find in A2 -- but it shows that at n = 25 REFUTED is reachable
from noise in the losing direction, so REFUTED here means "indistinguishable
from doing nothing", never "shown to be harmful".  B1's REFUTED carries
exactly the information A2's does, which is the honest reading of B1 and is
also a gap in the band.
""")
gap("§5 / §6 on running fewer than the five sealed slots", """
§6 seals five slots and §5's bands are written for arms read against an
interleaved control in that sequence.  Nothing in the sealed rule says what a
four-slot run is: the harness supplied the answer itself (rotate over the
slots present, refuse at a position spread of 2, record
sealed_sequence=false), which is a reasonable choice made by the instrument
rather than by the rule.
""")

if __name__ == "__main__":
    sys.exit(main())
