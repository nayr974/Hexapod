#!/usr/bin/env python3
"""Task 109 Part B: the power arithmetic, computed before any arm exists.

Contacts nothing.  Reads the store READ-ONLY for the live base rates and the
archived bench rows for the bench base rates; prints counts and probabilities
only, never a character of a reply.

CLAUDE.md: "an arm's n is set before the run by the effect it must be able to
see against its control, never by a round number, and a negative from an arm
that could not have confirmed is written as untested, not refuted."

`fisher_1s` is imported from round three's `analyse_r3.py`, unmodified, so the
p-values in this prereg are produced by the same function that will read the
rows.
"""
from __future__ import annotations

import json
import math
import pathlib
import sqlite3
import sys

REPO = pathlib.Path("/home/ryan/Repos/Hexapod")
sys.path.insert(0, str(REPO / "bench/94/gx10-1"))
sys.path.insert(0, str(REPO / "bench/109/gx10-1"))

from analyse_r3 import fisher_1s  # noqa: E402  round three's own function

import instrument_109 as I  # noqa: E402

DB = "/home/ryan/.local/share/hexapod/hexapod.db"

#: ONE definition, applied identically to both windows.  The orchestrator's
#: note on results 109 Part A could not reconcile 2,342/79 against 1,088/69
#: from outside; this is the definition that reproduces Part A exactly, and
#: `speech_outcome` is NOT an instrument younger than its baseline -- its first
#: non-empty row on this population is 2026-09-07T14:48:04.603Z (1,802 rows).
POP = ("session_id='reachy' AND role='assistant' AND speech_outcome='spoken'")
CUT = "2026-09-23T21:21"


def rule_of_three(p: float) -> int:
    """Smallest n at which 0 hits clears one-sided p < 0.05 against rate p."""
    if p <= 0:
        return -1
    return math.ceil(math.log(0.05) / math.log(1 - p))


def smallest_zero_n(a: int, n_ctrl: int) -> int:
    """Smallest arm n at which 0/n against a/n_ctrl clears one-sided Fisher.

    `fisher_1s(a, b, c, d)` is P(row-1 successes >= a), so a FALL is tested
    with the CONTROL in row one.  Driven both ways in `receipts-109b.sh`,
    because an argument order that silently tests the wrong direction returns
    1.0 on every arm and would read as "nothing is ever significant".
    """
    for n in range(1, 4001):
        if fisher_1s(a, n_ctrl - a, 0, n) < 0.05:
            return n
    return -1


def smallest_rise_k(n_arm: int, a: int, n_ctrl: int) -> int:
    """Smallest arm count k at which k/n_arm is a rise over a/n_ctrl, p<0.05."""
    for k in range(0, n_arm + 1):
        if fisher_1s(k, n_arm - k, a, n_ctrl - a) < 0.05:
            return k
    return -1


def live() -> dict:
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    c.execute("PRAGMA query_only=ON")
    rows = c.execute(f"SELECT ts, text FROM turns WHERE {POP}").fetchall()
    out = {"query": f"SELECT ts, text FROM turns WHERE {POP}", "cut": CUT,
           "n_all": len(rows)}
    for lab, lo, hi in (("all", "", "9"), ("before", "", CUT), ("after", CUT, "9")):
        n = late = tagless = sig = union = 0
        for ts, t in rows:
            if not (lo <= ts < hi):
                continue
            n += 1
            o = I.first_tag_offset(t)
            L = o is not None and o >= I.BOUND
            TL = I.tagless(t)
            # Part A s9's second row: tagless AND >= 300 chars AND the
            # section 4 signature.  The length floor is load-bearing -- without
            # it the union reads 21/1,157 where Part A reads 17/1,157.
            S = TL and len(t or "") >= I.BOUND and I.has_signature(t)
            late += L
            tagless += TL
            sig += S
            union += (L or S)
        out[lab] = {"n": n, "LATE": late, "TAGLESS": tagless,
                    "TAGLESS+SIG": sig, "UNION": union}
    return out


def bench() -> dict:
    d = json.loads((REPO / "bench/94/gx10-1/rows-r3.json").read_text())
    rows = [r for r in d["rows"] if r.get("kept") and (r.get("text") or "").strip()]
    out = {"kept_nonempty": len(rows)}
    for kind in ("main", "tool", "p11"):
        per: dict[str, dict[str, int]] = {}
        for r in rows:
            if r["kind"] != kind:
                continue
            v = per.setdefault(r["arm"], {"n": 0, "TAGLESS": 0, "LATE": 0,
                                          "CONFAB": 0, "ANNOUNCED": 0,
                                          "REFUSED": 0})
            v["n"] += 1
            v["TAGLESS"] += I.tagless(r["text"])
            o = I.first_tag_offset(r["text"])
            v["LATE"] += (o is not None and o >= I.BOUND)
            calls = len([x for x in (r.get("calls") or []) if x.get("name")])
            cls, _ = I.three_class(r["text"], calls)
            if cls in v:
                v[cls] += 1
        out[kind] = per
    return out


def main() -> int:
    L = live()
    B = bench()
    print("=" * 78)
    print("TASK 109 PART B -- THE POWER LINE, computed before any arm exists")
    print("=" * 78)
    print("\n-- LIVE, one definition applied to both windows --")
    print("   ", L["query"])
    print("    cut =", CUT, " (the window the planning session ruled)")
    for k in ("all", "before", "after"):
        v = L[k]
        print(f"    {k:<7} n={v['n']:<5} LATE={v['LATE']:<3} TAGLESS={v['TAGLESS']:<4}"
              f" TAGLESS+SIG={v['TAGLESS+SIG']:<3} UNION={v['UNION']}")
    a, b = L["after"], L["before"]
    print(f"    UNION after vs before, one-sided Fisher (rise): "
          f"p = {fisher_1s(a['UNION'], a['n'] - a['UNION'], b['UNION'], b['n'] - b['UNION']):.4f}"
          "   EXPLORATORY: the cut was chosen after the table (results 109 A s10)")
    print(f"    LATE  after vs before, one-sided Fisher (rise): "
          f"p = {fisher_1s(a['LATE'], a['n'] - a['LATE'], b['LATE'], b['n'] - b['LATE']):.4f}"
          "   single instrument, no signature union")

    print("\n-- LIVE ARM: n for a CLEAN ZERO --")
    for lab, hit, n in (
            ("pre-registered window, UNION", a["UNION"], a["n"]),
            ("pre-registered window, LATE only", a["LATE"], a["n"]),
            ("all time, UNION", L["all"]["UNION"], L["all"]["n"]),
            ("all time, LATE only", L["all"]["LATE"], L["all"]["n"])):
        p = hit / n if n else 0.0
        print(f"    {lab:<34} base {hit}/{n} = {100*p:5.2f} %   "
              f"rule of three n = {rule_of_three(p):<4} "
              f"Fisher-vs-that-control n = {smallest_zero_n(hit, n)}")

    print("\n-- LIVE ARM: what a zero at a given n can and cannot exclude --")
    for n in (39, 60, 100, 202, 314):
        hi = 1 - 0.05 ** (1 / n)
        print(f"    0 of {n:<4} spoken replies excludes any true rate above "
              f"{100*hi:5.2f} %  (one-sided 95 %)")

    print("\n-- BENCH: the control's own rates, round three's kept rows --")
    for kind in ("main", "tool", "p11"):
        print(f"    [{kind}]")
        for arm, v in sorted(B[kind].items()):
            print(f"      {arm:<3} n={v['n']:<3} TAGLESS={v['TAGLESS']:<3} "
                  f"LATE={v['LATE']:<2} CONFAB={v['CONFAB']:<2} "
                  f"ANNOUNCED={v['ANNOUNCED']:<2} REFUSED={v['REFUSED']}")
    ctrl = [B["main"][a] for a in ("A1", "A2", "A3", "A4")]
    cn = sum(v["n"] for v in ctrl)
    ct = sum(v["TAGLESS"] for v in ctrl)
    cc = sum(v["CONFAB"] for v in ctrl)
    print(f"\n    main control pooled: TAGLESS {ct}/{cn} = {100*ct/cn:.1f} %, "
          f"CONFAB {cc}/{cn}")
    print(f"    per-draw TAGLESS rates: "
          f"{[f'{v['TAGLESS']}/{v['n']}' for v in ctrl]}  "
          f"W (max-min, points) = "
          f"{100*max(v['TAGLESS']/v['n'] for v in ctrl) - 100*min(v['TAGLESS']/v['n'] for v in ctrl):.1f}")

    print("\n-- BENCH ARM T: the PRIMARY, and it is powered --")
    worst = min(ctrl, key=lambda v: v["TAGLESS"] / v["n"])
    print(f"    0/36 against the WEAKEST control draw ({worst['TAGLESS']}/{worst['n']}): "
          f"one-sided Fisher p = "
          f"{fisher_1s(worst['TAGLESS'], worst['n'] - worst['TAGLESS'], 0, 36):.4f}")
    print(f"    0/36 against the pooled control ({ct}/{cn}): p = "
          f"{fisher_1s(ct, cn - ct, 0, 36):.6f}")
    print(f"    smallest arm n for 0 vs the weakest draw: "
          f"{smallest_zero_n(worst['TAGLESS'], worst['n'])}")
    tv = B["tool"]["A1"]
    print(f"    tool sub-bench, 0/24 against A1 ({tv['TAGLESS']}/{tv['n']}): p = "
          f"{fisher_1s(tv['TAGLESS'], tv['n'] - tv['TAGLESS'], 0, 24):.8f}")

    print("\n-- BENCH: the SECONDARY is NOT powered, and this is the honest line --")
    d1 = json.loads((REPO / "bench/94/gx10-1/rows.json").read_text())
    d2 = json.loads((REPO / "bench/94/gx10-1/rows-r2.json").read_text())
    d3 = json.loads((REPO / "bench/94/gx10-1/rows-r3.json").read_text())
    allrows = [r for d in (d1, d2, d3) for r in d["rows"]
               if r.get("kept") and (r.get("text") or "").strip()]
    late = sum(1 for r in allrows
               if (I.first_tag_offset(r["text"]) or -1) >= I.BOUND)
    p = late / len(allrows)
    print(f"    LATE over ALL 1,011 archived bench rows (r1+r2+r3): {late}/"
          f"{len(allrows)} = {100*p:.2f} %")
    print(f"    n per arm for a clean zero at that rate: {rule_of_three(p)}  "
          f"-- the bench has ~36.  A 36-row arm reading 0 LATE is what a NULL "
          f"fix also produces (expected {36*p:.2f} rows).")
    print("    Therefore LATE is DESCRIPTIVE-ONLY on the bench and cannot rule.")

    print("\n-- BENCH: the REGRESSION gate's own power --")
    k = smallest_rise_k(36, cc, cn)
    print(f"    control CONFAB on main is {cc}/{cn}.  Smallest arm count at n=36 "
          f"that is a significant RISE: k = {k} ({k}/36).")
    print("    A rise of 1 or 2 is inside chance and is reported as such -- but a "
          "rise of ANY size with a fall in ANNOUNCED or REFUSED is read as a "
          "REGRESSION and blocks the arm regardless of the primary (prereg s5.3).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
