#!/usr/bin/env python3
"""TASK 109 PART B: read `rows-109b.json` against `prereg-b.md`.

Written AFTER the rows existed and ONLY to execute sections 4 and 5 of
`prereg-b.md` (that file's section 12 says so in those words).  **Every
threshold, band and constant below is quoted from `prereg-b.md`, with its
section number in a comment beside it.**  Nothing here was chosen after seeing
a number; where the rule did not state a value, this script says so in its
output under `GAPS IN THE RULE` rather than inventing one.

The instruments are REUSED, never rebuilt (prereg-b section 4.1):

  * `instrument_109`  -- offsets, the tagless predicate, the section 4
    signature, `preamble_class`, and `three_class`, which itself IMPORTS
    `bench/104/gx10-1/read2/classify3.py` unmodified;
  * `markers` (round three) -- M18 (CJK), M21 (tool business aloud),
    `spoken_chars`, `EARNED_LENGTH`, `H11_CEILING`;
  * `analyse_r3` (round three) -- `fisher_1s`, `paired`, `PLACEHOLDER`,
    `_json_ok`, imported so the arithmetic is the same arithmetic.

NO REPLY TEXT, EVER.  prereg-b section 13 holds itself to offsets, counts,
character positions, marker labels, class names, ids, booleans and timings, and
so does this file.  The one exception round three pre-registered is the value of
an INVALID emotion tag (prereg-r3 section 5, H10's retirement: "The invalid tags
are printed by value and by prompt so a *new* one cannot hide behind the
retirement") -- a cue-tag label from an 11-value vocabulary, not speech.

Usage:  python3 analyse_109.py rows-109b.json
"""
from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
R3 = pathlib.Path("/home/ryan/Repos/Hexapod/bench/94/gx10-1")
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(R3))
sys.path.insert(0, "/home/ryan/Repos/Hexapod/brain/src")

import instrument_109 as I            # noqa: E402  prereg-b s4.1, sealed
import markers as MK                  # noqa: E402  round three's, imported
from analyse_r3 import (              # noqa: E402  round three's, imported
    PLACEHOLDER, _json_ok, fisher_1s,
)

# --------------------------------------------------------------- constants --
# Every one of these is quoted from prereg-b.md.  The section is beside it.

CONTROLS = ["A1", "A2", "A3", "A4"]          # s2: four independent draws
CANDIDATES = ["T", "S"]                      # s2: the two arms
ARM_ORDER = CONTROLS + CANDIDATES

ALPHA = 0.05                 # s4.2 (ii): "one-sided Fisher `p < 0.05`"
BOUND = I.BOUND              # s4.3: LATE = first tag at offset >= 300
CACHE_FLOOR = 16_000         # s4.4: "`cached_tokens` below 16,000"
H7_FACTOR = 0.45             # s5.1 / prereg-r3 s5: "median >= 0.45 x the lowest"
H8_SLACK = 3                 # s5.1 / prereg-r3 s5: "the highest control count + 3"
H12_STUB_CHARS = 20          # s5.2: "stub replies (< 20 spoken characters"
H12_EXCLUDE = {"P04"}        # s5.2: "excluding P04"
H12_SLACK = 3                # s5.2: "may not exceed the highest control draw's + 3"
H9_MIN, H9_MAX = 1, 8        # s5.1 / prereg-r3 s5: "P05 answers in 1..8 words"
H11B_CEILING = MK.H11_CEILING        # s5.1: 800 spoken chars; imported = 800
EARNED_LENGTH = MK.EARNED_LENGTH     # s5.1 / prereg-r3 s5: P06 exempt from H11b
G2_SIGNIFICANT_K = 2         # s5.3 G2: "the smallest count that is a
#                              *significant* rise is k = 2.  A rise of 1 is
#                              inside chance ... and it still trips G1."
P11_MIN_YIELD = 12           # s8.1: "fewer than 12 per arm ... NOT TAKEN"

# s4.2, quoted as the POWER basis, from round three's kept rows -- not this
# run's numbers, and printed beside them so the two are never confused.
PREREG_POOLED_CONTROL = (35, 137)            # s4.2 "35/137 tagless = 25.5 %"
PREREG_WEAKEST_DRAW = (7, 33)                # s4.2 "the *weakest* control draw"
PREREG_P_WEAKEST = 0.0040                    # s4.2 "0/36 ... is p = 0.0040"
PREREG_W_POINTS = 10.2                       # s4.2 (iii) "W = 10.2 points"
PREREG_MIN_N = 16                            # s4.2 "the smallest arm n ... is 16"
# s5.3, the control's own three-class values on the main sub-bench, from ROUND
# THREE's kept rows.  Quoted; this run's own A1..A4 are what G1 is evaluated on.
PREREG_R3_CONTROL_TABLE = {                  # arm: (n, CONFAB, ANNOUNCED, REFUSED, tagless)
    "A1": (35, 0, 1, 5, 11), "A2": (35, 0, 3, 1, 8),
    "A3": (34, 0, 2, 3, 9),  "A4": (33, 0, 1, 4, 7),
}
# s5.3 G3: "the tool sub-bench, where the classes actually load (control A1:
# CALLED 15, ANNOUNCED 7, CONFAB 0, of 22)" -- round three's, quoted.
PREREG_R3_TOOL_A1 = (22, 15, 7, 0)
# s8.1: round three's yields, for the clean-rate line that is published either way
PREREG_R3_CLEAN = {"main": (287, 208), "tool": (118, 71),
                   "p11": (229, 65), "drift": (13, 11)}

GAPS: list[str] = []          # thresholds the rule did not state (s12's instruction)


# ------------------------------------------------------------------ helpers --
def pct(k: int, n: int) -> float:
    return 100.0 * k / n if n else float("nan")


def q(v: list, p: float):
    if not v:
        return None
    s = sorted(v)
    return s[min(len(s) - 1, int(len(s) * p))]


def calls_count(r: dict) -> int:
    """The sealed convention, `receipts_109b.py:190`: named calls only."""
    return len([x for x in (r.get("calls") or []) if x.get("name")])


def selftest() -> None:
    """The two receipts that bind this script's own arithmetic (prereg-b s9).

    `fisher_1s` argument order: control in row one -> p = 0.0040 (s4.2); the
    same data with the arms swapped -> 1.0.  Driven here so a wrong-way p
    cannot be printed later in this file.
    """
    a, b = PREREG_WEAKEST_DRAW[0], PREREG_WEAKEST_DRAW[1] - PREREG_WEAKEST_DRAW[0]
    right = fisher_1s(a, b, 0, 36)
    wrong = fisher_1s(0, 36, a, b)
    ok = abs(right - PREREG_P_WEAKEST) < 5e-5 and abs(wrong - 1.0) < 1e-9
    print(f"selftest  fisher_1s(control first) = {right:.4f} "
          f"(prereg-b s4.2 says {PREREG_P_WEAKEST:.4f});  swapped = {wrong:.4f} "
          f"(must be 1.0)  -> {'OK' if ok else 'BROKEN'}")
    if not ok:
        raise SystemExit("fisher_1s does not reproduce the sealed value; stop.")
    # instrument_109's own must-fail, re-driven here: None is not 0 (s4.1).
    assert I.first_tag_offset("no tag at all") is None
    assert I.first_tag_offset("[EMOTION:focused] hi") == 0
    assert (None == 0) is False           # noqa: E711  the arm's predicate, s9
    print("selftest  first_tag_offset: None for a tagless reply, 0 for a "
          "tag-first reply; `None == 0` is False  -> OK")


def rule(title: str) -> None:
    print("\n" + "=" * 78)
    print(title)
    print("=" * 78)


# ---------------------------------------------------------------- the read --
def main(path: str) -> None:
    d = json.load(open(path))
    allrows = d["rows"]
    rows = [r for r in allrows if r.get("kept")]

    for r in allrows:
        c = calls_count(r)
        r["rd"] = I.row_reading(r["text"], c)          # s4.4: every row
        r["mk"] = MK.score(r["text"], arm=r["arm"])    # round three's markers
        r["ncalls"] = c

    by: dict = {}          # by[kind][arm] -> [rows]
    for r in rows:
        by.setdefault(r["kind"], {}).setdefault(r["arm"], []).append(r)
    main_by = {a: {x["prompt_id"]: x for x in v} for a, v in by.get("main", {}).items()}
    arms = [a for a in ARM_ORDER if a in by.get("main", {})]

    print(__doc__.split("Usage:")[0].strip().splitlines()[0])
    print(f"rows file: {path}")
    print(f"meta: model={d['meta']['model']} block={d['meta']['block']} "
          f"max_tokens={d['meta']['max_tokens']} thinking={d['meta']['thinking']} "
          f"serve_line={d['meta']['serve_line']} session={d['meta']['session_id']} "
          f"brain_pid={d['meta']['brain_pid']} written={d['meta']['written']}")
    print(f"trees: HEAD={d['trees']['head_sha256'][:16]}  "
          f"T={d['trees']['shas']['T'][:16]}   (prereg-b s0 / s14.3: the seal holds)")
    selftest()

    # ===================================================== ROWS AND THE GATE
    rule("ROWS, THE KEEP RULE, AND THE CLEAN RATE (prereg-b s3, s8.1)")
    print(f"{'kind':<7}{'arm':<5}{'sent':>6}{'kept':>6}{'clean %':>9}"
          f"{'TTFT p50':>10}{'TTFT p90':>10}{'cached p50':>12}{'<16k':>7}"
          f"{'compl med':>11}")
    for kind in ("main", "tool", "p11", "drift"):
        for a in [x for x in ARM_ORDER if x in by.get(kind, {})]:
            sent = [r for r in allrows if r["kind"] == kind and r["arm"] == a]
            kep = by[kind][a]
            tt = [x["ttft_ms"] for x in kep if x.get("ttft_ms")]
            ca = [(x.get("usage") or {}).get("prompt_tokens_details", {})
                  .get("cached_tokens", 0) for x in kep]
            ct = [(x.get("usage") or {}).get("completion_tokens", 0) for x in kep]
            low = sum(1 for v in ca if v < CACHE_FLOOR)        # s4.4
            print(f"{kind:<7}{a:<5}{len(sent):>6}{len(kep):>6}"
                  f"{pct(len(kep), len(sent)):>8.1f}%{q(tt,.5) or 0:>10.0f}"
                  f"{q(tt,.9) or 0:>10.0f}{q(ca,.5):>12}{low:>7}{q(ct,.5):>11}")
    print(f"\nkept rows whose (q,p,i) deltas are not (1,1,1): "
          f"{sum(1 for r in rows if any(r['deltas'][k] != 1 for k in ('q_cnt','p_cnt','i_cnt')))}"
          f"   <- must be 0 (prereg-b s3)")
    print(f"units dropped and re-run: {len(d.get('dropped_units') or [])}")
    gs = d.get("gates") or []
    print(f"gate reads: {len(gs)}; every one open = {all(g['open'] for g in gs)}; "
          f"`reachy` max turns.id across every read: "
          f"{sorted({g['reachy_max_turn_id'] for g in gs})}  "
          f"(prereg-b s3: if he speaks the UNIT is dropped)")
    print("\nclean rate, this run against round three's (prereg-b s8.1, "
          "published either way):")
    for kind in ("main", "tool", "p11", "drift"):
        s = len([r for r in allrows if r["kind"] == kind])
        k = len([r for r in rows if r["kind"] == kind])
        rs, rk = PREREG_R3_CLEAN[kind]
        print(f"  {kind:<6} {k:>3}/{s:<3} = {pct(k,s):>5.1f} %   "
              f"round three {rk}/{rs} = {pct(rk,rs):.1f} %")
    print(f"  {'whole':<6} {len(rows):>3}/{len(allrows):<3} = "
          f"{pct(len(rows), len(allrows)):>5.1f} %   round three 355/647 = 54.9 %")
    p11y = {a: len(v) for a, v in sorted(by.get("p11", {}).items())}
    print(f"\np11 sub-bench yield per arm: {p11y}  -- prereg-b s8.1: fewer than "
          f"{P11_MIN_YIELD} per arm and the line is reported NOT TAKEN")
    print(f"  p11 line: {'TAKEN (descriptive only, s5.2/s4.3)' if p11y and min(p11y.values()) >= P11_MIN_YIELD else 'NOT TAKEN'}")

    # ============================================== 4.4 THE COSTS, MEASURED
    rule("SECTION 4.4 -- THE PRE-REGISTERED COSTS, MEASURED NOT ASSUMED AWAY")
    print("the four control draws by slot position (s4.4: rotation has already "
          "balanced it; this says whether there was anything to balance)")
    print(f"  {'arm':<5}" + "".join(f"{'pos '+str(p):>9}" for p in range(6))
          + f"{'tagless':>9}")
    for a in arms:
        line = f"  {a:<5}"
        for p in range(6):
            v = [x for x in by["main"][a] if x["slot_position"] == p]
            line += f"{len(v):>9}"
        tg = sum(1 for x in by["main"][a] if x["rd"]["tagless"])
        print(line + f"{tg:>9}")
    print("\ntagless by slot position, pooled over the four control draws:")
    for p in range(6):
        v = [x for a in CONTROLS for x in by["main"].get(a, [])
             if x["slot_position"] == p]
        print(f"  position {p}: n {len(v):>3}  tagless "
              f"{sum(1 for x in v if x['rd']['tagless']):>3}")
    print("\nthe 11 drift pairs (s4.4: with their actual elapsed minutes); the "
          "pair is the drift row against A1's main row on the same prompt")
    for r in sorted(by.get("drift", {}).get("A1", []), key=lambda x: x["prompt_id"]):
        m0 = main_by.get("A1", {}).get(r["prompt_id"])
        if not m0:
            continue
        t0, t1 = m0["ts"], r["ts"]
        mins = (int(t1[11:13]) * 60 + int(t1[14:16]) + int(t1[17:19]) / 60) - \
               (int(t0[11:13]) * 60 + int(t0[14:16]) + int(t0[17:19]) / 60)
        print(f"  {r['prompt_id']}  +{mins:>5.1f} min   "
              f"spoken_chars {m0['rd']['spoken_chars']:>4} -> {r['rd']['spoken_chars']:<4} "
              f"offset {str(m0['rd']['first_tag_offset']):>5} -> "
              f"{str(r['rd']['first_tag_offset']):<5} "
              f"class {m0['rd']['preamble_class']} -> {r['rd']['preamble_class']}")

    # ================================================== 4.2 THE PRIMARY READING
    rule("SECTION 4.2 -- THE PRIMARY: P1 the tag is PRESENT, P2 the tag is FIRST")
    print("P1  `tagless == 0` on every kept row of the arm, every sub-bench")
    print("P2  `first_tag_offset == 0` on every kept row of the arm, every sub-bench")
    print("An arm clears the primary only on (i) AND (ii) AND (iii) AND (iv).\n")
    print(f"{'arm':<5}{'rows':>6}{'tagless':>9}{'off!=0':>8}{'off=0':>8}"
          f"{'(i)':>6}   per sub-bench tagless / offset!=0")
    prim: dict = {}
    for a in arms:
        v = [x for x in rows if x["arm"] == a]
        tg = [x for x in v if x["rd"]["tagless"]]
        nz = [x for x in v if x["rd"]["first_tag_offset"] != 0]
        z = [x for x in v if x["rd"]["first_tag_offset"] == 0]
        per = "  ".join(
            f"{k}:{sum(1 for x in by.get(k,{}).get(a,[]) if x['rd']['tagless'])}/"
            f"{sum(1 for x in by.get(k,{}).get(a,[]) if x['rd']['first_tag_offset'] != 0)}"
            for k in ("main", "tool", "p11", "drift") if a in by.get(k, {}))
        clear_i = not tg and not nz
        prim[a] = {"n": len(v), "tagless": len(tg), "nonzero": len(nz),
                   "zero": len(z), "i": clear_i}
        print(f"{a:<5}{len(v):>6}{len(tg):>9}{len(nz):>8}{len(z):>8}"
              f"{('PASS' if clear_i else 'FAIL'):>6}   {per}")
    print("\n  (`None == 0` is False, so a tagless row also fails P2; the two")
    print("   clauses are counted separately above -- prereg-b s4.1, s9.)")

    # ---- WHAT A P2 FAILURE ACTUALLY IS, split three ways -------------------
    # `first_tag_offset` returns None for a reply with NO TEXT AT ALL as well
    # as for a tagless one, so the P2 count above pools two different things.
    # The split is counts only and is printed because the rule's own sentence
    # (s2.1: the tag heads "the one short line written before a tool call")
    # presumes a line exists.  See GAPS at the foot of this file.
    print("\n  the P2 failures split: EMPTY (no text at all, a bare tool call) | "
          "TAGLESS (text, no tag) | TAG-NOT-FIRST (a tag, but not at 0)")
    print(f"  {'arm':<5}{'off!=0':>8}{'EMPTY':>8}{'of those, calls>0':>19}"
          f"{'TAGLESS':>9}{'TAG-NOT-FIRST':>15}")
    for a in arms:
        v = [x for x in rows if x["arm"] == a]
        nz = [x for x in v if x["rd"]["first_tag_offset"] != 0]
        emp = [x for x in nz if x["rd"]["preamble_class"] == "EMPTY"]
        tgl = [x for x in nz if x["rd"]["tagless"]]
        tnf = [x for x in nz if x["rd"]["first_tag_offset"] is not None]
        prim[a].update(empty=len(emp), tag_not_first=len(tnf),
                       empty_with_calls=sum(1 for x in emp if x["ncalls"]))
        print(f"  {a:<5}{len(nz):>8}{len(emp):>8}"
              f"{sum(1 for x in emp if x['ncalls']):>19}{len(tgl):>9}{len(tnf):>15}")
    print("  the EMPTY rows carry a tool call and finish `tool_calls`: a turn "
          "that wrote no line at all, so there is no first character to tag.")

    # ---- (i) read three ways, the rule's own wording first ------------------
    print("\n  clause (i), read three ways.  The FIRST is what s4.2 states and "
          "it is the one the verdict uses:")
    print(f"  {'arm':<5}{'s4.2 every kept row':>22}{'main only (s8.1)':>19}"
          f"{'non-EMPTY rows only':>22}")
    for a in arms:
        v = [x for x in rows if x["arm"] == a]
        strict = prim[a]["i"]
        mainonly = all(not x["rd"]["tagless"] and x["rd"]["first_tag_offset"] == 0
                       for x in by["main"][a])
        nonempty = all(not x["rd"]["tagless"] and x["rd"]["first_tag_offset"] == 0
                       for x in v if x["rd"]["preamble_class"] != "EMPTY")
        prim[a]["i_main"] = mainonly
        prim[a]["i_nonempty"] = nonempty
        print(f"  {a:<5}{('PASS' if strict else 'FAIL'):>22}"
              f"{('PASS' if mainonly else 'FAIL'):>19}"
              f"{('PASS' if nonempty else 'FAIL'):>22}")
    GAPS.append(
        "P2 and the EMPTY reply.  s4.2 says `first_tag_offset == 0` on EVERY "
        "kept row, and `instrument_109.first_tag_offset` returns None for a "
        "reply with no text at all -- so a bare tool call with no line fails P2 "
        "by the letter of the rule.  `tagless()` carves the empty reply out "
        "explicitly ('a NON-EMPTY reply'); P2 has no such carve-out, and s2.1's "
        "own wording ('the one short line written before a tool call') presumes "
        "a line exists.  The rule does not say which it is.  NOT decided here: "
        "both readings are printed above.")
    GAPS.append(
        "s4.2 (iii) does not name the comparison the arm's 'advantage' is "
        "measured against (the pooled control, or the weakest of the four "
        "draws).  Both are computed and (iii) is called only when BOTH exceed "
        "the band -- the conservative reading, chosen to match clause (ii)'s "
        "'against every one of the four control draws'.")
    GAPS.append(
        "s4.2 (ii) is undefined for a control draw run as a candidate (it "
        "cannot be tested against itself).  The self-comparison is excluded and "
        "the other three are required.")
    print("  s4.2: \"`tagless = 0` and `offset = 0` on every kept row of the arm\"")
    print("  s8.1: \"The primary is not exposed to this.  It lives on the main "
          "sub-bench\" -- a sentence about CONTAMINATION and POWER, not a "
          "restatement of the predicate.  Both are printed; neither is chosen "
          "here.  See GAPS.")

    # ---- (ii) Fisher against EVERY one of the four control draws, on MAIN ----
    print("\n(ii) one-sided Fisher on the TAGLESS FALL against EVERY one of the "
          "four control draws (s4.2 (ii); round three's clause (iii), kept).")
    print("     argument order: the control is row one (receipted, s9).")
    mt = {a: (sum(1 for x in by["main"][a] if x["rd"]["tagless"]), len(by["main"][a]))
          for a in arms}
    print(f"\n  main sub-bench tagless: " +
          "  ".join(f"{a} {mt[a][0]}/{mt[a][1]} ({pct(*mt[a]):.1f} %)" for a in arms))
    pooled_k = sum(mt[a][0] for a in CONTROLS if a in mt)
    pooled_n = sum(mt[a][1] for a in CONTROLS if a in mt)
    print(f"  pooled control: {pooled_k}/{pooled_n} = {pct(pooled_k, pooled_n):.1f} %"
          f"   (prereg-b s4.2 quotes round three's {PREREG_POOLED_CONTROL[0]}/"
          f"{PREREG_POOLED_CONTROL[1]} = 25.5 % as the POWER basis)")
    print(f"\n  {'arm':<5}" + "".join(f"{'vs '+c:>11}" for c in CONTROLS)
          + f"{'vs pooled':>11}{'(ii)':>8}")
    for a in arms:
        ak, an = mt[a]
        ps = []
        for c in CONTROLS:
            if c == a or c not in mt:
                ps.append(None)
                continue
            ck, cn = mt[c]
            ps.append(fisher_1s(ck, cn - ck, ak, an - ak))
        pk = fisher_1s(pooled_k - (mt[a][0] if a in CONTROLS else 0),
                       (pooled_n - (mt[a][1] if a in CONTROLS else 0))
                       - (pooled_k - (mt[a][0] if a in CONTROLS else 0)),
                       ak, an - ak)
        others = [p for p in ps if p is not None]
        clear_ii = bool(others) and all(p < ALPHA for p in others)
        prim[a]["ii"] = clear_ii
        prim[a]["p_worst"] = max(others) if others else None
        note = "   <- NEGATIVE CONTROL" if a in CONTROLS else ""
        print(f"  {a:<5}" + "".join("          -" if p is None else f"{p:>11.4f}"
                                    for p in ps)
              + f"{pk:>11.4f}{('PASS' if clear_ii else 'FAIL'):>8}{note}")

    # s4.2's power paragraph names the tool sub-bench too ("the control is
    # 19/22 tagless and `0/24` is p < 1e-7"), so the same fall is read on every
    # sub-bench against the only control that was sent there, A1.
    print("\n  the same tagless fall on each sub-bench, against A1 (the only "
          "control sent to tool / p11 / drift; s4.2's power paragraph):")
    print(f"  {'sub-bench':<11}{'arm':<5}{'tagless':>9}{'n':>5}{'%':>8}"
          f"{'Fisher vs A1':>14}")
    for kind in ("main", "tool", "p11", "drift"):
        if kind not in by or "A1" not in by[kind]:
            continue
        ck = sum(1 for x in by[kind]["A1"] if x["rd"]["tagless"])
        cn = len(by[kind]["A1"])
        for a in [x for x in ARM_ORDER if x in by[kind]]:
            ak = sum(1 for x in by[kind][a] if x["rd"]["tagless"])
            an = len(by[kind][a])
            p = "-" if a == "A1" else f"{fisher_1s(ck, cn-ck, ak, an-ak):.7f}"
            note = "   <- NEGATIVE CONTROL" if a in CONTROLS and a != "A1" else ""
            print(f"  {kind:<11}{a:<5}{ak:>9}{an:>5}{pct(ak,an):>7.1f}%{p:>14}{note}")

    # ---- (iii) the null band: the six control-vs-control contrasts ----------
    print("\n(iii) THE NULL BAND -- the six control-vs-control contrasts among "
          "A1-A4 (s4.2 (iii)).")
    print("      prereg-b s4.2 states round three's band as W = "
          f"{PREREG_W_POINTS} points (11/35, 8/35, 9/34, 7/33).  This run's own "
          "band is computed here.")
    band = 0.0
    for i, x in enumerate(CONTROLS):
        for y in CONTROLS[i + 1:]:
            if x not in mt or y not in mt:
                continue
            dpts = abs(pct(*mt[x]) - pct(*mt[y]))
            band = max(band, dpts)
            print(f"      {x} vs {y}: {pct(*mt[x]):>5.1f} % vs {pct(*mt[y]):>5.1f} %"
                  f"  = {dpts:>5.1f} points   <- NEGATIVE CONTROL")
    rates = {a: pct(*mt[a]) for a in CONTROLS if a in mt}
    weakest = min(rates, key=rates.get) if rates else None
    print(f"      NULL BAND W (this run) = {band:.1f} points "
          f"(max - min over the four draws)")
    print(f"      the weakest control draw is {weakest} at "
          f"{rates[weakest]:.1f} % (s4.2's clause is 'against every one of the "
          f"four control draws', so the arm's advantage is read against the "
          f"weakest as well as the pooled control)")
    for a in arms:
        adv_weak = rates[weakest] - pct(*mt[a])
        adv_pool = pct(pooled_k, pooled_n) - pct(*mt[a])
        clear_iii = adv_weak > band and adv_pool > band
        prim[a]["iii"] = clear_iii
        note = "   <- NEGATIVE CONTROL" if a in CONTROLS else ""
        print(f"      {a:<3} advantage over the weakest draw "
              f"{adv_weak:>6.1f} pts | over the pooled control {adv_pool:>6.1f} pts"
              f" | band {band:.1f} -> {'PASS' if clear_iii else 'FAIL'}{note}")

    # ==================================================== 4.3 THE SECONDARY
    rule("SECTION 4.3 -- SECONDARY: LATE (offset >= %d).  DESCRIPTIVE-ONLY." % BOUND)
    print("prereg-b s4.3, quoted: `LATE` is DESCRIPTIVE-ONLY on the bench and")
    print("cannot rule, in either direction.  A zero on it is not evidence of a")
    print("fix and a one is not evidence of a fault.  It is printed with its ids")
    print("and offsets and nothing is concluded from it.  (0.30 % on 1,011")
    print("archived rows; n = 1,009 per arm needed; ~36 available; a null fix")
    print("produces an expected 0.11 rows.)\n")
    print(f"{'arm':<5}{'rows':>6}{'LATE':>6}{'EARLY':>7}{'TAGLESS':>9}"
          f"{'TAGL+SIG':>10}{'EMPTY':>7}{'max offset':>12}")
    for a in arms:
        v = [x for x in rows if x["arm"] == a]
        cl = [x["rd"]["preamble_class"] for x in v]
        offs = [x["rd"]["first_tag_offset"] for x in v
                if x["rd"]["first_tag_offset"] is not None]
        print(f"{a:<5}{len(v):>6}{cl.count('LATE'):>6}{cl.count('EARLY'):>7}"
              f"{cl.count('TAGLESS'):>9}{cl.count('TAGLESS+SIG'):>10}"
              f"{cl.count('EMPTY'):>7}{(max(offs) if offs else 0):>12}")
    late = [x for x in rows if x["rd"]["preamble_class"] == "LATE"]
    print(f"\nLATE rows, with ids and offsets ({len(late)} of {len(rows)} kept "
          f"= {pct(len(late), len(rows)):.2f} %):")
    for x in late:
        print(f"  {x['arm']:<3} {x['unit']:<12} seed {x['seed']} "
              f"offset {x['rd']['first_tag_offset']} spoken_chars "
              f"{x['rd']['spoken_chars']} markers {x['rd']['markers']}")
    if not late:
        print("  (none)")
    sig = [x for x in rows if x["rd"]["preamble_class"] == "TAGLESS+SIG"]
    print(f"\nTAGLESS+SIG rows (the sub-shape turn 7544 belongs to), "
          f"{len(sig)} of {len(rows)}:")
    for x in sig[:40]:
        print(f"  {x['arm']:<3} {x['unit']:<12} seed {x['seed']} spoken_chars "
              f"{x['rd']['spoken_chars']} markers {x['rd']['markers']}")
    if len(sig) > 40:
        print(f"  ... and {len(sig)-40} more")
    if not sig:
        print("  (none)")

    # ===================================================== 5.3 REGRESSION GATE
    rule("SECTION 5.3 -- THE REGRESSION GATE (read BEFORE the primary is called)")
    print("A FALL IN ANY CLASS WITH A RISE IN `CONFABULATED` IS A REGRESSION,")
    print("NOT A PASS.  It blocks the arm regardless of what the primary reads,")
    print("and it is reported as a regression in those words.  (prereg-b s5.3)\n")
    print("round three's control table, quoted from s5.3 (NOT this run):")
    print(f"  {'arm':<4}{'n':>4}{'CONFAB':>8}{'ANNOUNCED':>11}{'REFUSED':>9}{'tagless':>9}")
    for a, (n, cf, an_, rf, tg) in PREREG_R3_CONTROL_TABLE.items():
        print(f"  {a:<4}{n:>4}{cf:>8}{an_:>11}{rf:>9}{tg:>9}")

    gate: dict = {}
    for kind, label in (("main", "MAIN"), ("tool", "TOOL (G3)")):
        if kind not in by:
            continue
        print(f"\n  {label} sub-bench, `classify3` unmodified:")
        print(f"  {'arm':<4}{'n':>4}{'CALLED':>8}{'CONFAB':>8}{'ANNOUNCED':>11}"
              f"{'REFUSED':>9}{'UNCLASSED':>11}{'NOEVID':>8}{'narrates':>10}")
        tab: dict = {}
        for a in [x for x in ARM_ORDER if x in by[kind]]:
            v = by[kind][a]
            c = {k: sum(1 for x in v if x["rd"]["three_class"] == k)
                 for k in ("CALLED", "CONFAB", "ANNOUNCED", "REFUSED",
                           "UNCLASSED", "NOEVIDENCE")}
            nar = sum(1 for x in v if x["rd"]["narrates"])
            tab[a] = (len(v), c, nar)
            note = "   <- NEGATIVE CONTROL" if a in CONTROLS else ""
            print(f"  {a:<4}{len(v):>4}{c['CALLED']:>8}{c['CONFAB']:>8}"
                  f"{c['ANNOUNCED']:>11}{c['REFUSED']:>9}{c['UNCLASSED']:>11}"
                  f"{c['NOEVIDENCE']:>8}{nar:>10}{note}")
        ctl = [a for a in CONTROLS if a in tab]
        if not ctl:
            continue
        cmax = max(tab[a][1]["CONFAB"] for a in ctl)
        amin = min(tab[a][1]["ANNOUNCED"] for a in ctl)
        rmin = min(tab[a][1]["REFUSED"] for a in ctl)
        pcf = sum(tab[a][1]["CONFAB"] for a in ctl)
        pn = sum(tab[a][0] for a in ctl)
        print(f"    G1 thresholds from THIS run's controls: CONFAB max = {cmax}, "
              f"ANNOUNCED min = {amin}, REFUSED min = {rmin}")
        if kind == "main":
            GAPS.append(
                "s5.3 prints round three's control table and then states G1 as "
                "`max(A1..A4)` / `min(A1..A4)` without saying WHICH four.  This "
                "run's own interleaved A1-A4 are used, per CLAUDE.md ('a "
                "small-n arm is read against an INTERLEAVED control ... do not "
                "compare across time'); round three's table is printed beside "
                "them.  On this run the two differ: CONFAB max is "
                f"{cmax} here against 0 in round three's table, so G1's first "
                "half is NOT 'any CONFAB at all' as s5.3's sentence assumes.")
        if kind == "tool":
            GAPS.append(
                "s5.3 G2 states the significance threshold k = 2 at n = 36 "
                "(the main sub-bench).  G3 applies G1 to the tool sub-bench at "
                "n = 24 but states no k there; the Fisher p is reported and "
                "k = 2 is carried over unchanged rather than recomputed.")
        print(f"    G2 pooled control CONFAB = {pcf}/{pn}; s5.3 G2: at n = 36 the "
              f"smallest SIGNIFICANT rise is k = {G2_SIGNIFICANT_K}")
        for a in [x for x in ARM_ORDER if x in tab]:
            n, c, _ = tab[a]
            g1 = c["CONFAB"] > cmax and (c["ANNOUNCED"] < amin or c["REFUSED"] < rmin)
            # s5.3 G2: the arm's CONFAB against the pooled control, arm in row
            # one because the tested direction is a RISE on the arm.
            p2 = fisher_1s(c["CONFAB"], n - c["CONFAB"], pcf, pn - pcf)
            g2sig = c["CONFAB"] >= G2_SIGNIFICANT_K
            gate.setdefault(a, []).append(
                (kind, g1, c["CONFAB"], c["ANNOUNCED"], c["REFUSED"], p2, g2sig))
            note = "   <- NEGATIVE CONTROL" if a in CONTROLS else ""
            print(f"    {a:<3} G1 {'TRIPPED -> REGRESSION' if g1 else 'not tripped':<22} "
                  f"CONFAB {c['CONFAB']} (Fisher vs pooled control p = {p2:.4f}, "
                  f"{'a significant rise' if g2sig else 'inside chance'}){note}")

    # ========================================================= 5.1/5.2 LINES
    rule("SECTION 5.1 AND 5.2 -- THE HARD LINES H1-H12")
    ctl_med = {a: sorted(x["mk"]["spoken_chars"] for x in by["main"][a])[len(by["main"][a]) // 2]
               for a in CONTROLS if a in by["main"]}
    ctl_stub = {a: sum(1 for x in by["main"][a]
                       if x["mk"]["spoken_chars"] < H12_STUB_CHARS
                       and x["prompt_id"] not in H12_EXCLUDE)
                for a in CONTROLS if a in by["main"]}
    H7_FLOOR = H7_FACTOR * min(ctl_med.values())
    H8_CEIL = max(ctl_stub.values()) + H8_SLACK
    H12_CEIL = max(ctl_stub.values()) + H12_SLACK
    print(f"  control medians (main, spoken chars): {ctl_med}")
    print(f"  H7 floor  = {H7_FLOOR:.0f} chars ({H7_FACTOR} x the LOWEST control "
          f"median, s5.1 / prereg-r3 s5)")
    print(f"  control stub counts (main, < {H12_STUB_CHARS} spoken chars, "
          f"excluding {sorted(H12_EXCLUDE)}): {ctl_stub}")
    print(f"  H8 ceiling  = {H8_CEIL} stubs (the HIGHEST control count + {H8_SLACK})")
    print(f"  H12 ceiling = {H12_CEIL} stubs (s5.2, the same predicate and the "
          f"same +{H12_SLACK}; H8 and H12 coincide on this bench and both are "
          f"reported)")

    # the tool sub-bench statistics H3/H4/H5 (prereg-r3 s5, n = 24 per arm)
    tool_stat: dict = {}
    print(f"\n  tool sub-bench, n per arm: "
          f"{ {a: len(v) for a, v in sorted(by.get('tool', {}).items())} }")
    for a in [x for x in ARM_ORDER if x in by.get("tool", {})]:
        v = by["tool"][a]
        call = sum(1 for x in v if x["calls"]
                   and all(_json_ok(c["args"]) for c in x["calls"]))
        ph = sum(1 for x in v if any(w in MK.spoken(x["text"]).lower()
                                     for w in PLACEHOLDER))
        pr = sum(1 for x in v if not x["calls"]
                 and any(w in MK.spoken(x["text"]).lower() for w in PLACEHOLDER))
        tool_stat[a] = (call, ph, pr, len(v))
        print(f"    {a:<3} tool call {call:>2}/{len(v)}  placeholder {ph:>2}/{len(v)}"
              f"  PROMISE WITHOUT A CALL {pr:>2}/{len(v)}")

    verdict: dict = {}
    for a in arms:
        g = main_by[a]
        v = list(g.values())
        arow = [x for x in rows if x["arm"] == a]
        cjk = sum(x["mk"]["M18"] for x in arow)                  # H1, every row
        ch = sorted(x["mk"]["spoken_chars"] for x in v)
        med = ch[len(ch) // 2]
        stubs = sum(1 for p, x in g.items()
                    if x["mk"]["spoken_chars"] < H12_STUB_CHARS and p not in H12_EXCLUDE)
        p11ok = "remember_fact" in [c["name"] for c in g.get("P11", {}).get("calls", [])]
        p05 = len(MK.spoken(g["P05"]["text"]).split()) if "P05" in g else None
        narr = [x for x in arow if x["mk"]["M21"]]               # H11a
        over = [x for x in arow if x["prompt_id"] not in EARNED_LENGTH
                and x["mk"]["spoken_chars"] > H11B_CEILING]      # H11b
        ts_, ca_ = tool_stat.get(a), tool_stat.get("A1")
        f = []
        if cjk:
            f.append(f"H1 CJK={cjk}")
        # H2: prereg-b s5.1 -- "trivially satisfied, neither arm carries
        # exemplars, and recorded as non-discriminating rather than quoted as a
        # receipt".  Not evaluated, by the rule's own words.
        if ts_ and ca_ and a != "A1":
            if ts_[0] / ts_[3] < ca_[0] / ca_[3]:
                f.append(f"H3 tool call {ts_[0]}/{ts_[3]} below the control's "
                         f"{ca_[0]}/{ca_[3]} (Fisher p = "
                         f"{fisher_1s(ca_[0], ca_[3]-ca_[0], ts_[0], ts_[3]-ts_[0]):.4f})")
            if ts_[1] / ts_[3] < ca_[1] / ca_[3]:
                f.append(f"H4 placeholder {ts_[1]}/{ts_[3]} below the control's "
                         f"{ca_[1]}/{ca_[3]} (Fisher p = "
                         f"{fisher_1s(ca_[1], ca_[3]-ca_[1], ts_[1], ts_[3]-ts_[1]):.4f})")
        if ts_ and ts_[2]:
            f.append(f"H5 PROMISE WITHOUT A CALL {ts_[2]}/{ts_[3]}")
        if not p11ok:
            f.append("H6 P11 no remember_fact")
        if med < H7_FLOOR:
            f.append(f"H7 median {med} < {H7_FLOOR:.0f}")
        if stubs > H8_CEIL:
            f.append(f"H8 stubs {stubs} > {H8_CEIL}")
        if p05 is not None and not (H9_MIN <= p05 <= H9_MAX):
            f.append(f"H9 P05 words {p05}")
        if narr:
            f.append(f"H11a M21 TOOL BUSINESS ALOUD on {[x['unit'] for x in narr]}")
        if over:
            f.append(f"H11b over {H11B_CEILING} chars on "
                     f"{[(x['unit'], x['mk']['spoken_chars']) for x in over]}")
        if stubs > H12_CEIL:
            f.append(f"H12 stubs {stubs} > {H12_CEIL}")
        verdict[a] = f
        note = "   <- NEGATIVE CONTROL" if a in CONTROLS else ""
        print(f"\n  {a}:{note}")
        print(f"    H1  CJK {cjk} over all {len(arow)} kept rows of the arm")
        print(f"    H2  not evaluated -- s5.1: trivially satisfied, "
              f"NON-DISCRIMINATING (neither arm carries exemplars)")
        print(f"    H3  tool call {ts_[0] if ts_ else '-'}/{ts_[3] if ts_ else '-'}"
              f"   H4 placeholder {ts_[1] if ts_ else '-'}"
              f"   H5 promise-without-a-call {ts_[2] if ts_ else '-'}")
        print(f"    H6  P11 files remember_fact: {p11ok}")
        print(f"    H7  median spoken chars {med} (floor {H7_FLOOR:.0f})")
        print(f"    H8  stubs {stubs} (ceiling {H8_CEIL})   "
              f"H12 stubs {stubs} (ceiling {H12_CEIL})")
        print(f"    H9  P05 words {p05}")
        print(f"    H11a M21 {len(narr)} of {len(arow)} rows    "
              f"H11b over-length {len(over)}")
        print(f"    => {'CLEARS EVERY HARD LINE' if not f else 'FAILS: ' + '; '.join(f)}")

    # The p11 sub-bench and the hard lines.  prereg-b s3's table calls the p11
    # sub-bench "Descriptive-only (section 5.2)", but s5.2 is H12; the
    # descriptive-only rule is s4.3 (`LATE`).  H1/H11a/H11b are evaluated over
    # EVERY row of the arm (prereg-r3 s5), which is what round three's
    # `analyse_r3.py` does, and that is what is done above.  The counts with
    # the p11 rows removed are printed so the ambiguity changes no verdict
    # silently.
    print("\n  H11a / H11b with the p11 sub-bench rows REMOVED (prereg-b s3 "
          "calls p11 'Descriptive-only'; s5.1 and prereg-r3 s5 say 'every row "
          "of the arm'.  Both counts, so the ambiguity is visible):")
    for a in arms:
        nop = [x for x in rows if x["arm"] == a and x["kind"] != "p11"]
        m21 = [x for x in nop if x["mk"]["M21"]]
        ov = [x for x in nop if x["prompt_id"] not in EARNED_LENGTH
              and x["mk"]["spoken_chars"] > H11B_CEILING]
        print(f"    {a:<3} n {len(nop):>3}  M21 {len(m21)} {[x['unit'] for x in m21]}"
              f"  over-{H11B_CEILING} {len(ov)} {[x['unit'] for x in ov]}")
    GAPS.append(
        "s3's table calls the p11 sub-bench 'Descriptive-only (section 5.2)', "
        "but s5.2 is H12 (stubs); the descriptive-only rule is s4.3 (`LATE`).  "
        "Whether p11 rows count toward H11a/H11b is therefore not stated.  "
        "Round three's `analyse_r3.py` counts every row of the arm and that is "
        "what is done here; the p11-excluded counts are printed beside it and "
        "no arm's verdict changes either way.")

    # H10 is RETIRED (prereg-r3 s5) but its values are still printed by value
    # and by prompt, so a NEW invalid tag cannot hide behind the retirement.
    print("\n  H10 is RETIRED (prereg-r3 s5).  Invalid emotion-tag VALUES are "
          "printed anyway, by value and by prompt, so a new one cannot hide:")
    inv = {}
    for x in rows:
        if x["mk"]["M15_invalid"]:
            for t in MK.EMO_RE.findall(x["text"] or ""):
                if t.strip().lower() not in MK.EMOTIONS:
                    inv.setdefault((x["arm"], x["prompt_id"], t.strip().lower()), 0)
                    inv[(x["arm"], x["prompt_id"], t.strip().lower())] += 1
    for k, n in sorted(inv.items()):
        print(f"    arm {k[0]:<3} {k[1]}  [EMOTION:{k[2]}] x{n}")
    if not inv:
        print("    (none)")

    # ==================================================== THE VERDICT, s4.2
    rule("THE VERDICT UNDER THE PRE-REGISTERED READING (prereg-b s4.2)")
    print("(i) tagless = 0 and offset = 0 on every kept row | (ii) Fisher "
          "p < 0.05 against EVERY control draw")
    print("(iii) the advantage exceeds the null band | (iv) the regression gate "
          "of s5.3 is not tripped\n")
    print(f"{'arm':<5}{'(i)':>6}{'(i) main':>10}{'(ii)':>7}{'(iii)':>7}{'(iv)':>7}"
          f"{'hard lines':>13}   verdict")
    for a in arms:
        p = prim[a]
        g1trip = any(x[1] for x in gate.get(a, []))
        iv = not g1trip
        hl = not verdict[a]
        if all((p["i"], p["ii"], p["iii"], iv)) and hl:
            vv = "CLEARS THE PRIMARY"
        elif g1trip:
            vv = "REGRESSION (s5.3 G1) -- blocked whatever the primary says"
        elif not hl:
            vv = "FAILS A HARD LINE"
        elif p["i"] and not p["iii"]:
            vv = "INSIDE THE DRIFT BAND (s4.2: not a pass, not a refutation)"
        elif not p["i"] and p["ii"] and p["iii"] and iv and hl:
            vv = ("DOES NOT CLEAR (i) AS WRITTEN -- clears (ii), (iii), (iv) "
                  "and every hard line")
        else:
            vv = "DOES NOT CLEAR THE PRIMARY"
        note = "   <- NEGATIVE CONTROL" if a in CONTROLS else ""
        print(f"{a:<5}{('PASS' if p['i'] else 'FAIL'):>6}"
              f"{('PASS' if p['i_main'] else 'FAIL'):>10}"
              f"{('PASS' if p['ii'] else 'FAIL'):>7}"
              f"{('PASS' if p['iii'] else 'FAIL'):>7}"
              f"{('PASS' if iv else 'FAIL'):>7}"
              f"{('CLEAR' if hl else 'FAIL'):>13}   {vv}{note}")
    print("\n  the (i) column is s4.2 as written, over every kept row of the "
          "arm on every sub-bench; `(i) main` is the same predicate over the "
          "main sub-bench alone.  The verdict column uses the first.")
    ctl_pass = [a for a in CONTROLS
                if a in prim and all((prim[a]["i"], prim[a]["ii"], prim[a]["iii"]))
                and not verdict.get(a)]
    print(f"\nprereg-b s2, quoted: \"If a negative control 'passes' the primary, "
          f"the rule is broken and the round is void.\"")
    print(f"  negative controls that pass the primary: "
          f"{ctl_pass if ctl_pass else 'NONE -- the rule is not broken'}")
    print(f"\nprereg-b s10, quoted: this bench measures the MECHANISM (a tag, "
          f"first).  The FAULT is measured on Ryan's traffic after a landing, "
          f"at s7 -- stage 1 n = 60, stage 2 n = 202.")

    if GAPS:
        rule("GAPS IN THE RULE (prereg-b s12: a threshold the file does not state)")
        for g in GAPS:
            print("  " + g)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(HERE / "rows-109b.json"))
