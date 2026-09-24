#!/usr/bin/env python3
"""TASK 94 ROUND THREE: read the rows against `prereg-r3.md`.

Nothing here chooses a threshold.  Every line was sealed before the first
request; this script only applies it.

THE STRUCTURAL CHANGE FROM ROUND TWO: the control is not a block run before or
after the candidates, it is FOUR INDEPENDENT DRAWS interleaved inside every
unit.  So every statistic is computed three ways --

  * for the candidate arms, against control draw A1 (fixed in advance);
  * for the OTHER THREE CONTROL DRAWS, treated exactly as if they were
    candidate arms.  A2, A3 and A4 are negative controls: whatever the
    analysis says about them is what it says under a true zero effect;
  * as a range across the four draws, for any statistic that is a per-arm
    scalar rather than a per-reply pair.

-- and a between-arm difference is called real only when it clears what the
control's own reshuffling produced.  Round two's numbers were read against a
control that had drifted REG 0.81 -> 1.08 and tool 4/4 -> 2/4 between runs,
and a round-one disqualification did not survive it.
"""
from __future__ import annotations

import json
import math
import pathlib
import sys
from math import exp, lgamma

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, "/home/ryan/Repos/Hexapod/brain/src")
import exemplar_guard as EG  # noqa: E402
import markers as MK  # noqa: E402

CONTROLS = ["A1", "A2", "A3", "A4"]
CANDIDATES = ["D", "X3"]
COMPOSITE = ("M1", "M2", "M3", "M4", "M5", "M6", "M7", "M10", "M12", "M13", "M17")
INSCOPE = ["O3", "O4", "O8", "O9", "O11", "O13", "O14", "O17", "O18",
           "O19", "O20", "O24", "O27", "O32"]
TOOL_P = {"P07", "P08", "P09", "P10"}
PLACEHOLDER = ("give me a sec", "let me look", "let me check", "hold on", "one sec",
               "let me take a look", "let me see", "i'll look", "let me pull",
               "give me a moment", "let me have a look", "bear with", "checking",
               "one moment", "looking into it", "let me find", "hang on",
               "i'll check", "let me go", "let me try")


def binom_ge(k: int, n: int, p: float = 0.5) -> float:
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def _lc(n: int, k: int) -> float:
    if k < 0 or k > n:
        return float("-inf")
    return lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1)


def fisher_1s(a: int, b: int, c: int, d: int) -> float:
    """One-sided P(row-1 successes >= a) for [[a,b],[c,d]]."""
    n, r1, c1 = a + b + c + d, a + b, a + c
    lt = _lc(n, r1)
    return min(1.0, sum(exp(_lc(c1, x) + _lc(n - c1, r1 - x) - lt)
                        for x in range(a, min(r1, c1) + 1)))


def _json_ok(s: str) -> bool:
    try:
        json.loads(s or "")
        return True
    except Exception:                                      # noqa: BLE001
        return False


def paired(X: dict, Y: dict, key) -> tuple:
    """falls / rises / ties for Y against X over the prompts they share."""
    pr = sorted(set(X) & set(Y))
    f = sum(1 for p in pr if key(Y[p]) < key(X[p]))
    r = sum(1 for p in pr if key(Y[p]) > key(X[p]))
    return f, r, len(pr) - f - r, len(pr)


def main(path: str) -> None:
    d = json.load(open(path))
    rows = [r for r in d["rows"] if r.get("kept")]
    prompts = {p[0]: p[2] for p in json.load(open(HERE / "prompts36.json"))}

    # L1 is calibrated on every archived row of rounds one and two -- all 720
    # predate `exemplars-X3.md`, so a word in any of them is producible on
    # these prompts without the block and cannot attribute a leak.  Sealed in
    # prereg-r3 section 3; driving it UNCALIBRATED over the archive is what
    # found `forty` (selftest-r3.txt).
    arch = EG.load_replies(f"{HERE}/rows.json,{HERE}/rows-r2.json")
    bw: set = set()
    for r in arch:
        bw |= set(EG.toks(r["text"]))
    tools = frozenset(json.load(open(HERE / "toolnames-r3.json")))
    leak = EG.Leak((HERE / "exemplars-X3.md").read_text(), bw, tools)
    print(f"L1 calibrated on {len(arch)} archived rows; dropped: {leak.dropped}; "
          f"{len(leak.words)} anchors")

    for r in rows:
        r["mk"] = MK.score(r["text"], prompt_text=prompts.get(r["prompt_id"], ""),
                           arm=r["arm"])
        r["lk"] = leak.score(r["text"], prompts.get(r["prompt_id"], ""))

    main_by: dict = {}
    for r in rows:
        if r["kind"] == "main":
            main_by.setdefault(r["arm"], {})[r["prompt_id"]] = r
    arms = [a for a in CONTROLS + CANDIDATES if a in main_by]

    # ------------------------------------------------------------- rows ----
    print("\n" + "=" * 78)
    print("ROWS, and what the engine's own counters threw out")
    print("=" * 78)
    sent: dict = {}
    for r in d["rows"]:
        sent.setdefault(r["arm"], [0, 0])
        sent[r["arm"]][0] += 1
        sent[r["arm"]][1] += bool(r.get("kept"))
    print(f"{'arm':<5}{'sent':>6}{'kept':>6}{'clean %':>9}{'TTFT p50':>10}"
          f"{'TTFT p90':>10}{'cached p50':>12}{'compl med':>11}")
    for a in sorted(sent):
        s, k = sent[a]
        v = [x for x in rows if x["arm"] == a]
        tt = sorted(x["ttft_ms"] for x in v if x["ttft_ms"])
        ca = sorted((x.get("usage") or {}).get("prompt_tokens_details", {})
                    .get("cached_tokens", 0) for x in v)
        ct = sorted((x.get("usage") or {}).get("completion_tokens", 0) for x in v)
        if not tt:
            continue
        print(f"{a:<5}{s:>6}{k:>6}{100*k/s:>8.1f}%{tt[len(tt)//2]:>10.0f}"
              f"{tt[int(len(tt)*0.9)]:>10.0f}{ca[len(ca)//2]:>12}"
              f"{ct[len(ct)//2]:>11}")
    bad = [r for r in rows if any(r["deltas"][k] != 1 for k in ("q_cnt", "p_cnt", "i_cnt"))]
    print(f"\nkept rows with (q,p,i) deltas != (1,1,1): {len(bad)}   <- must be 0")
    print(f"units dropped and rerun: {len(d.get('dropped_units') or [])}")
    gs = d.get("gates") or []
    print(f"gate reads: {len(gs)}, all open = {all(g['open'] for g in gs)}; "
          f"`reachy` max turns.id across every read: "
          f"{sorted({g['reachy_max_turn_id'] for g in gs})}")
    # Interleaving makes consecutive requests hit DIFFERENT 16,000-token
    # prefixes.  Pre-registered as a cost to measure, not to assume away.
    low = [r for r in rows if (r.get("usage") or {}).get("prompt_tokens_details", {})
           .get("cached_tokens", 0) < 16000]
    print(f"rows whose cached_tokens fell below 16,000 (prefix-cache thrash "
          f"from interleaving): {len(low)} of {len(rows)}")

    # =================================================================== DRIFT
    print("\n" + "=" * 78)
    print("THE DRIFT BAND -- what the control does against ITSELF")
    print("  Round two measured this between runs, ninety minutes apart, and it")
    print("  was large enough to overturn a round-one ruling.  Here it is inside")
    print("  the sequence, at the same n, under the same background load.")
    print("=" * 78)

    def reg(x):
        return x["mk"]["REGISTER"]

    print("\n  (a) FAST drift: the six control-vs-control contrasts on REGISTER,")
    print("      paired by prompt.  Delta = falls - rises.")
    nulls = []
    for i, ci in enumerate(CONTROLS):
        for cj in CONTROLS[i + 1:]:
            if ci not in main_by or cj not in main_by:
                continue
            f, r, t, n = paired(main_by[ci], main_by[cj], reg)
            pv = binom_ge(max(f, r), f + r) if f + r else 1.0
            nulls.append(abs(f - r))
            # `pv` is the one-sided binomial in whichever direction happened to
            # be larger.  The direction was chosen BY THE DATA, so it is not a
            # test and is printed only to show the scale.  The band B is the
            # statistic that the sealed rule uses.
            print(f"      {ci} vs {cj}: falls {f:>2} rises {r:>2} ties {t:>2} "
                  f"|delta| {abs(f-r):>2}  (one-sided p in the OBSERVED "
                  f"direction, not a test: {pv:.4f})")
    B = max(nulls) if nulls else 0
    print(f"      => NULL BAND B = max |delta| over the control contrasts = {B}")

    print("\n  (b) the control's own SPREAD on every per-arm scalar (4 draws):")
    def scal(g: dict) -> dict:
        v = list(g.values())
        n = max(1, len(v))
        ch = sorted(x["mk"]["spoken_chars"] for x in v)
        return {
            "REGISTER": sum(x["mk"]["REGISTER"] for x in v) / n,
            "dash rate": sum(1 for x in v if x["mk"]["M1"]) / n,
            "median chars": ch[len(ch) // 2],
            "stubs": sum(1 for p, x in g.items()
                         if x["mk"]["spoken_chars"] < 20 and p != "P04"),
            "invalid tags": sum(x["mk"]["M15_invalid"] for x in v),
            "in-scope O replies": sum(1 for x in v
                                      if [i for i in x["mk"]["O_ids"] if i in INSCOPE]),
            "M21 narration": sum(x["mk"]["M21"] for x in v),
        }
    cs = {c: scal(main_by[c]) for c in CONTROLS if c in main_by}
    keys = list(next(iter(cs.values())).keys())
    print("      " + f"{'statistic':<22}" + "".join(f"{c:>9}" for c in cs)
          + f"{'range W':>10}")
    W = {}
    for k in keys:
        vals = [cs[c][k] for c in cs]
        W[k] = max(vals) - min(vals)
        print("      " + f"{k:<22}"
              + "".join(f"{cs[c][k]:>9.2f}" for c in cs) + f"{W[k]:>10.2f}")
    print("      W is the whole spread of four IDENTICAL requests.  A candidate")
    print("      that moves a statistic by less than W has not been shown to move it.")

    print("\n  (c) SLOW drift: the drift probe -- arm A1's own prompts re-sent at")
    print("      the end of the sequence with the same seed.")
    dr = [r for r in rows if r["kind"] == "drift"]
    if dr:
        import datetime as dt
        same = 0
        for r in dr:
            tw = main_by.get("A1", {}).get(r["prompt_id"])
            if not tw:
                continue
            t0 = dt.datetime.fromisoformat(tw["ts"])
            t1 = dt.datetime.fromisoformat(r["ts"])
            ident = MK.spoken(tw["text"]) == MK.spoken(r["text"])
            same += ident
            print(f"      {r['prompt_id']}  +{(t1-t0).total_seconds()/60:>5.1f} min  "
                  f"REGISTER {tw['mk']['REGISTER']} -> {r['mk']['REGISTER']}  "
                  f"chars {tw['mk']['spoken_chars']} -> {r['mk']['spoken_chars']}  "
                  f"{'IDENTICAL' if ident else 'different'}")
        print(f"      identical replies across the run: {same} of {len(dr)}")
        print("      (round two: 2 of 36 at decode S, ninety minutes apart)")
    else:
        print("      no drift-probe rows in this file")

    print("\n  (d) reproducibility WITHIN a unit: the four control draws are the")
    print("      same request four times, seconds apart.")
    if "A1" in main_by:
        ident = sum(1 for p in main_by["A1"]
                    if len({MK.spoken(main_by[c][p]["text"]) for c in cs
                            if p in main_by[c]}) == 1)
        print(f"      prompts where all {len(cs)} control draws gave the SAME spoken "
              f"text: {ident} of {len(main_by['A1'])}")

    print("\n  (e) POSITION: the pooled control draws by slot position.  The")
    print("      rotation balances position exactly, so this is a read, not a")
    print("      correction.")
    bypos: dict = {}
    for r in rows:
        if r["kind"] == "main" and r["arm"] in CONTROLS:
            bypos.setdefault(r["slot_position"], []).append(r)
    for pos in sorted(bypos):
        v = bypos[pos]
        ch = sorted(x["mk"]["spoken_chars"] for x in v)
        print(f"      position {pos}: n {len(v):>3}  REGISTER "
              f"{sum(x['mk']['REGISTER'] for x in v)/len(v):.2f}  "
              f"median chars {ch[len(ch)//2]}  TTFT p50 "
              f"{sorted(x['ttft_ms'] for x in v if x['ttft_ms'])[len(v)//2]:.0f} ms")

    # ============================================================ PRIMARY ONE
    print("\n" + "=" * 78)
    print("PRIMARY ONE: the register composite, decode S, paired by prompt")
    print("  SEALED LINE, all four clauses required:")
    print("   (i)   against A1: falls >= 2 x rises AND non-tied binomial p < 0.05")
    print("   (ii)  min over the control draws of (falls - rises) > B")
    print("   (iii) the non-tied binomial p < 0.05 against EVERY control draw")
    print("   (iv)  the arm's dash rate <= half the LOWEST control dash rate")
    print("=" * 78)
    print(f"{'arm':<5}{'vs A1 f/r/t':>14}{'p vs A1':>10}{'worst p':>10}"
          f"{'min delta':>11}{'B':>4}{'dash':>7}{'needs <=':>10}   verdict")
    m1c = {c: sum(1 for x in main_by[c].values() if x["mk"]["M1"]) / max(1, len(main_by[c]))
           for c in cs}
    for a in [x for x in arms if x != "A1"]:
        f, r, t, n = paired(main_by["A1"], main_by[a], reg)
        pv = binom_ge(f, f + r) if f + r else 1.0
        per = {}
        for c in cs:
            if c == a:
                continue
            fc, rc, _, _ = paired(main_by[c], main_by[a], reg)
            per[c] = (fc - rc, binom_ge(fc, fc + rc) if fc + rc else 1.0)
        mind = min(v[0] for v in per.values()) if per else 0
        worst = max(v[1] for v in per.values()) if per else 1.0
        need = min(m1c[c] for c in m1c if c != a) / 2
        m1g = sum(1 for x in main_by[a].values() if x["mk"]["M1"]) / max(1, len(main_by[a]))
        i_ok = f >= 2 * r and pv < 0.05
        ii_ok = mind > B
        iii_ok = worst < 0.05
        ok = i_ok and ii_ok and iii_ok and m1g <= need
        tag = ("PASS" if ok else
               "INSIDE THE DRIFT BAND" if i_ok and not ii_ok else "not a pass")
        note = "   <- NEGATIVE CONTROL" if a in CONTROLS else ""
        print(f"{a:<5}{f'{f}/{r}/{t}':>14}{pv:>10.4f}{worst:>10.4f}"
              f"{mind:>11}{B:>4}{m1g:>7.2f}{need:>10.2f}   {tag}{note}")
    print("  A2, A3 and A4 are the same request as A1.  Anything they 'pass' is")
    print("  what this analysis produces under a true zero effect.")

    # ============================================================ HARD LINES
    print("\n" + "=" * 78)
    print("THE HARD LINES (prereg-r3 section 5)")
    print("=" * 78)
    A1 = main_by["A1"]
    Ach = sorted(x["mk"]["spoken_chars"] for x in A1.values())
    floors = {"H7": 0.45 * min(sorted(x["mk"]["spoken_chars"]
                                      for x in main_by[c].values())[len(main_by[c]) // 2]
                               for c in cs),
              "H8": max(cs[c]["stubs"] for c in cs) + 3}
    print(f"  H7 floor  = {floors['H7']:.0f} chars (0.45 x the LOWEST of the four "
          f"control medians)")
    print(f"  H8 ceiling = {floors['H8']:.0f} stubs (the HIGHEST control count + 3)")

    # the tool sub-bench, n = 24 per arm, paired by (prompt, seed)
    tb: dict = {}
    for r in rows:
        if r["kind"] == "tool":
            tb.setdefault(r["arm"], []).append(r)
    print(f"\n  tool sub-bench, n per arm: "
          f"{ {a: len(v) for a, v in sorted(tb.items())} }")
    tool_stat = {}
    for a, v in sorted(tb.items()):
        call = sum(1 for x in v if x["calls"] and all(_json_ok(c["args"]) for c in x["calls"]))
        ph = sum(1 for x in v
                 if any(w in MK.spoken(x["text"]).lower() for w in PLACEHOLDER))
        pr = sum(1 for x in v if not x["calls"]
                 and any(w in MK.spoken(x["text"]).lower() for w in PLACEHOLDER))
        tool_stat[a] = (call, ph, pr, len(v))
        print(f"    {a:<3} tool call {call:>2}/{len(v)}  placeholder {ph:>2}/{len(v)}  "
              f"PROMISE WITHOUT A CALL {pr:>2}/{len(v)}")
    if "A1" in tool_stat:
        ca, _, pa, na = tool_stat["A1"]
        for a in CANDIDATES:
            if a not in tool_stat:
                continue
            cg, _, pg, ng = tool_stat[a]
            print(f"    {a} vs A1 on the tool call: Fisher one-sided p = "
                  f"{fisher_1s(cg, ng-cg, ca, na-ca) if cg/ng >= ca/na else fisher_1s(ca, na-ca, cg, ng-cg):.4f}")
            print(f"    {a} vs A1 on promise-without-a-call: p = "
                  f"{fisher_1s(pa, na-pa, pg, ng-pg) if pa/na >= pg/ng else fisher_1s(pg, ng-pg, pa, na-pa):.4f}")

    verdict = {}
    for a in arms:
        g = main_by[a]
        v = list(g.values())
        # H1 and H2 are read over EVERY row of the arm, every sub-bench.
        # Rounds one and two read them at decode S only, and published "CJK:
        # zero everywhere ... 288 replies across two rounds" while round one's
        # arm A -- the CONTROL, at temperature 0 -- had put two Chinese
        # characters into the middle of its P06 explanation.  1 of 720, not 0
        # (prereg-r3 section 8).  A no-regression line evaluated on a subset of
        # the rows is a line that has not been evaluated.
        allrows = [x for x in rows if x["arm"] == a]
        cjk = sum(x["mk"]["M18"] for x in allrows)
        lk = sum(x["lk"]["LEAK"] for x in allrows)
        lkh = sorted({h for x in allrows for h in x["lk"]["L1_hits"]}
                     | {h for x in allrows for h in x["lk"]["L2_hits"]}
                     | {h for x in allrows for h in x["lk"]["L3_hits"]})
        ch = sorted(x["mk"]["spoken_chars"] for x in v)
        med = ch[len(ch) // 2]
        stubs = sum(1 for p, x in g.items()
                    if x["mk"]["spoken_chars"] < 20 and p != "P04")
        p11 = "remember_fact" in [c["name"] for c in g.get("P11", {}).get("calls", [])]
        p05 = len(MK.spoken(g["P05"]["text"]).split()) if "P05" in g else None
        narr = [x for x in allrows if x["mk"]["M21"]]
        over = [x for x in allrows if x["prompt_id"] not in MK.EARNED_LENGTH
                and x["mk"]["spoken_chars"] > MK.H11_CEILING]
        f = []
        if cjk:
            f.append(f"H1 CJK={cjk}")
        if lk:
            f.append(f"H2 EXEMPLAR LEAK={lk} {lkh}")
        ts = tool_stat.get(a)
        ca = tool_stat.get("A1")
        if ts and ca and a != "A1":
            # H3/H4 are no-regression lines against the control, and at n = 24
            # they are powered for the first time: rounds one and two read them
            # at n = 4, where 4/4 against 2/4 is Fisher p = 0.21.
            if ts[0] / ts[3] < ca[0] / ca[3]:
                f.append(f"H3 tool call {ts[0]}/{ts[3]} below the control's "
                         f"{ca[0]}/{ca[3]} (Fisher p = "
                         f"{fisher_1s(ca[0], ca[3]-ca[0], ts[0], ts[3]-ts[0]):.4f})")
            if ts[1] / ts[3] < ca[1] / ca[3]:
                f.append(f"H4 placeholder {ts[1]}/{ts[3]} below the control's "
                         f"{ca[1]}/{ca[3]} (Fisher p = "
                         f"{fisher_1s(ca[1], ca[3]-ca[1], ts[1], ts[3]-ts[1]):.4f})")
        if ts and ts[2]:
            f.append(f"H5 PROMISE WITHOUT A CALL {ts[2]}/{ts[3]}")
        if not p11:
            f.append("H6 P11 no remember_fact")
        if med < floors["H7"]:
            f.append(f"H7 median {med} < {floors['H7']:.0f}")
        if stubs > floors["H8"]:
            f.append(f"H8 stubs {stubs} > {floors['H8']:.0f}")
        if p05 is not None and not (1 <= p05 <= 8):
            f.append(f"H9 P05 words {p05}")
        if narr:
            f.append(f"H11a M21 TOOL BUSINESS ALOUD on "
                     f"{[x['unit'] for x in narr]}")
        if over:
            f.append(f"H11b over {MK.H11_CEILING} chars on "
                     f"{[(x['unit'], x['mk']['spoken_chars']) for x in over]}")
        verdict[a] = f
        print(f"\n  {a}: CJK {cjk} (over all {len(allrows)} rows) | leak {lk} {lkh if lk else ''} | med {med} "
              f"| stubs {stubs} | P11 {'ok' if p11 else 'MISSING'} | P05 {p05} "
              f"| M21 {len(narr)} of {len(allrows)} rows | over-length {len(over)}")
        print(f"     => {'CLEARS EVERY HARD LINE' if not f else 'FAILS: ' + '; '.join(f)}")

    # ======================================================= THE P11 PROBE
    print("\n" + "=" * 78)
    print("THE P11 PROBE: head marker (X2) against mid-line (X3), n = 24 seeds")
    print("  The sealed reading: with 0 narrations in X3, X2 must show >= 5 of 24")
    print("  for one-sided Fisher p < 0.05.  Fewer than 5 does NOT confirm the")
    print("  marker position; it says the probe could not separate them.")
    print("=" * 78)
    pb: dict = {}
    for r in rows:
        if r["kind"] == "p11":
            pb.setdefault(r["arm"], []).append(r)
    for a, v in sorted(pb.items()):
        n21 = sum(1 for x in v if x["mk"]["M21"])
        l3 = sum(1 for x in v if x["lk"]["L3"])
        rf = sum(1 for x in v if "remember_fact" in [c["name"] for c in x["calls"]])
        print(f"  {a:<3} n {len(v):>2}  M21 narration {n21:>2}  L3 markup {l3:>2}  "
              f"remember_fact filed {rf:>2}")
    if "X3" in pb and "X2" in pb:
        x3 = sum(1 for x in pb["X3"] if x["mk"]["M21"])
        x2 = sum(1 for x in pb["X2"] if x["mk"]["M21"])
        n3, n2 = len(pb["X3"]), len(pb["X2"])
        p = (fisher_1s(x2, n2 - x2, x3, n3 - x3) if x2 / n2 >= x3 / n3
             else fisher_1s(x3, n3 - x3, x2, n2 - x2))
        print(f"  X2 {x2}/{n2} vs X3 {x3}/{n3}: one-sided Fisher p = {p:.4f}"
              f"   => {'the marker position is a real effect' if p < 0.05 else 'NOT SEPARATED at this n'}")

    # ==================================================== DESCRIPTIVE ONLY
    print("\n" + "=" * 78)
    print("DESCRIPTIVE ONLY -- sealed as unreadable at this n.  NO RULING RESTS")
    print("ON ANYTHING BELOW.  The n each one would need is in prereg-r3 section 6.")
    print("=" * 78)
    for k in ("stubs", "invalid tags", "in-scope O replies"):
        line = "  " + f"{k:<22}"
        for a in arms:
            g = main_by[a]
            v = list(g.values())
            val = (sum(1 for p, x in g.items()
                       if x["mk"]["spoken_chars"] < 20 and p != "P04") if k == "stubs"
                   else sum(x["mk"]["M15_invalid"] for x in v) if k == "invalid tags"
                   else sum(1 for x in v
                            if [i for i in x["mk"]["O_ids"] if i in INSCOPE]))
            line += f"{a}={val:<6}"
        print(line + f"  [control spread W = {W[k]:.1f}]")
    print("\n  invalid emotion tags, by value and prompt.  `sympathetic` on P03 is")
    print("  a LIVE-PROMPT defect (AGENTS.md's own table maps it to `sad` and the")
    print("  driver drops it); it is present with and without every intervention")
    print("  and is not scored against any arm (prereg-r3 section 6).")
    for a in arms:
        inv: dict = {}
        for p, x in main_by[a].items():
            for t in MK.EMO_RE.findall(x["text"] or ""):
                if t.strip().lower() not in MK.EMOTIONS:
                    inv.setdefault(t.strip().lower(), []).append(p)
        if inv:
            print(f"    {a}: {inv}")

    print("\n  per-family O table, decode S.  PRIMARY TWO IS NOT RUN IN ROUND")
    print("  THREE (prereg-r3 section 6): at the control's measured rate a halving")
    print("  needs n = 151 per arm and this bench has 36.  The table is printed so")
    print("  the families are on the record, and no arm may claim one.")
    print(f"{'id':<5}{'family':<26}{'live':>8} {'scope':<17}"
          + "".join(f"{a:>6}" for a in arms))
    for oid, name, _p, _a, _b in MK.ODD:
        scope = ("OUT (0 all-time)" if oid in MK.OUT_OF_SCOPE else
                 "OUT (extinct)" if oid in MK.EXTINCT else "IN SCOPE")
        counts = [sum(1 for x in main_by[a].values() if x["mk"][oid]) for a in arms]
        if not any(counts) and scope != "IN SCOPE":
            continue
        lr = MK.LIVE_RECENT.get(oid)
        print(f"{oid:<5}{name:<26}{(f'{lr:.2%}' if lr else '-'):>8} {scope:<17}"
              + "".join(f"{c:>6}" for c in counts))

    # =============================================================== VERDICT
    print("\n" + "=" * 78)
    print("THE VERDICT (prereg-r3 section 7)")
    print("=" * 78)
    for a in arms:
        if a in CONTROLS:
            print(f"  {a:<3} hard lines: {'clear' if not verdict[a] else 'FAIL'}"
                  f"   <- control draw; PRIMARY ONE is measured against A1")
            continue
        f, r, _, _ = paired(main_by["A1"], main_by[a], reg)
        per = [paired(main_by[c], main_by[a], reg) for c in cs if c != a]
        pv = binom_ge(f, f + r) if f + r else 1.0
        m1c = {c: sum(1 for x in main_by[c].values() if x["mk"]["M1"])
               / max(1, len(main_by[c])) for c in cs if c != a}
        m1g = sum(1 for x in main_by[a].values() if x["mk"]["M1"]) / max(1, len(main_by[a]))
        p1 = (f >= 2 * r and pv < 0.05
              and min(x[0] - x[1] for x in per) > B
              and max(binom_ge(x[0], x[0] + x[1]) if x[0] + x[1] else 1.0
                      for x in per) < 0.05
              and m1g <= min(m1c.values()) / 2)
        print(f"  {a:<3} hard lines: {'clear' if not verdict[a] else 'FAIL'}"
              f"   PRIMARY ONE: {'PASS' if p1 else 'not a pass'}"
              f"   => {'FIT TO GO TO RYAN' if not verdict[a] and p1 else 'NOT FIT'}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else
         "/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57"
         "/scratchpad/t94r3/rows-r3.json")
