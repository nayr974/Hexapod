#!/usr/bin/env python3
"""TASK 94 ROUND TWO: read the rows against prereg-r2.md (sha256 1fd6d4b5...).

Nothing here chooses a threshold. Every line was written and sealed at
2026-09-24T18:51:17Z, before the first request of the first arm, and this
script only applies it.

THE ONE STRUCTURAL CHANGE FROM ROUND ONE: every no-regression line that can be
is expressed RELATIVE TO ARM A OF THIS RUN. Round one's length and stub lines
came from the draft's enrolment-heavy corpus and the control failed them; a
no-regression line the control fails is not a no-regression line.
"""
from __future__ import annotations

import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, "/home/ryan/Repos/Hexapod/brain/src")
import exemplar_guard as EG  # noqa: E402
import markers as MK  # noqa: E402

SCR = pathlib.Path("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57"
                   "/scratchpad/t94r2")
ORDER = ["A", "D", "X", "DS", "XS"]
EXEMPLAR_ARMS = {"X", "XS"}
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


def _json_ok(s: str) -> bool:
    try:
        json.loads(s or "")
        return True
    except Exception:
        return False


def main(path: str) -> None:
    d = json.load(open(path))
    rows = [r for r in d["rows"] if r.get("kept")]
    prompts = {p[0]: p[2] for p in json.load(open(HERE / "prompts36.json"))}

    # the leak detector, calibrated on the 144 exemplar-free round-one replies
    r1 = json.load(open(SCR / "r1-replies.json"))
    bw: set = set()
    for r in r1:
        if r["arm"] in ("A", "D"):
            bw |= set(EG.toks(r["text"]))
    if "--calibrate-on-control" in sys.argv:
        # prereg-r2 C6, applied to THIS run's exemplar-free control: a word the
        # control produces cannot attribute a leak.  See prereg-r2-addendum.md.
        for r in d["rows"]:
            if r.get("kept") and r["arm"] in ("A", "D", "DS"):
                bw |= set(EG.toks(r["text"]))
    leak = EG.Leak((SCR / "exemplars-X.md").read_text(), bw)
    print(f"L1 calibration: {'round one A+D, PLUS this run exemplar-free arms A/D/DS' if '--calibrate-on-control' in sys.argv else 'round one A+D only (as sealed)'}"
          f"; dropped as baseline vocabulary: {leak.dropped}")

    for r in rows:
        r["mk"] = MK.score(r["text"], prompt_text=prompts.get(r["prompt_id"], ""),
                           arm=r["arm"])
        r["lk"] = leak.score(r["text"], prompts.get(r["prompt_id"], ""))

    by: dict = {}
    for r in rows:
        by.setdefault((r["arm"], r["decode"]), {})[r["prompt_id"]] = r
    arms = [a for a in ORDER if any(k[0] == a for k in by)]

    sent: dict = {}
    for r in d["rows"]:
        sent.setdefault(r["arm"], [0, 0])
        sent[r["arm"]][0] += 1
        sent[r["arm"]][1] += bool(r.get("kept"))

    print("=" * 80)
    print("ROWS, and what the engine's own counters threw out")
    print("=" * 80)
    print(f"{'arm':<5}{'sent':>6}{'kept':>6}{'drop':>6}{'clean %':>9}"
          f"{'TTFT p50':>10}{'TTFT p90':>10}{'cached p50':>12}{'compl med':>11}")
    cost = {}
    for a in arms:
        s, k = sent[a]
        v = [x for x in rows if x["arm"] == a]
        tt = sorted(x["ttft_ms"] for x in v if x["ttft_ms"])
        ca = sorted((x.get("usage") or {}).get("prompt_tokens_details", {}).get("cached_tokens", 0)
                    for x in v)
        ct = sorted((x.get("usage") or {}).get("completion_tokens", 0) for x in v)
        p50, p90 = tt[len(tt) // 2], tt[int(len(tt) * 0.9)]
        cost[a] = {"ttft_p50": p50, "ttft_p90": p90, "compl_med": ct[len(ct) // 2]}
        print(f"{a:<5}{s:>6}{k:>6}{s-k:>6}{100*k/s:>8.1f}%{p50:>10.0f}{p90:>10.0f}"
              f"{ca[len(ca)//2]:>12}{ct[len(ct)//2]:>11}")
    bad = [r for r in rows if any(r["deltas"][k] != 1 for k in ("q_cnt", "p_cnt", "i_cnt"))]
    print(f"\nkept rows whose (q,p,i) deltas are not exactly (1,1,1): {len(bad)}   <- must be 0")
    print(f"arms dropped and rerun: {len(d.get('dropped_arms') or [])} "
          f"{d.get('dropped_arms')}")
    gs = d.get("gates") or []
    ids = sorted({g["reachy_max_turn_id"] for g in gs})
    print(f"gate reads: {len(gs)}, all open = {all(g['open'] for g in gs)}; "
          f"`reachy` max turns.id across every read: {ids}")

    for decode in ("S", "T0"):
        print("\n" + "=" * 80)
        print(f"DECODE {decode}" + ("   <- the production decode, the one that counts"
              if decode == "S" else "   <- reported separately, NEVER as production"))
        print("=" * 80)
        hdr = ["arm", "n", "REG", "M1 dash", "M6 verd", "M8 name", "M9 ?end",
               "M10 mach", "M11 hedge", "med chars", "M15 tags", "O any"]
        print("".join(f"{h:>10}" for h in hdr))
        for a in arms:
            g = by.get((a, decode), {})
            if not g:
                continue
            v = list(g.values())
            n = len(v)
            rate = lambda k: sum(1 for x in v if x["mk"][k] > 0) / n  # noqa: E731
            ch = sorted(x["mk"]["spoken_chars"] for x in v)
            oa = sum(1 for x in v if [i for i in x["mk"]["O_ids"] if i in INSCOPE]) / n
            print(f"{a:>10}{n:>10}{sum(x['mk']['REGISTER'] for x in v)/n:>10.2f}"
                  f"{rate('M1'):>10.2f}{rate('M6'):>10.2f}{rate('M8'):>10.2f}"
                  f"{rate('M9'):>10.2f}{rate('M10'):>10.2f}{rate('M11'):>10.2f}"
                  f"{ch[len(ch)//2]:>10}{sum(x['mk']['M15_tags'] for x in v)/n:>10.2f}"
                  f"{oa:>10.2f}")

    # ------------------------------------------------ PRIMARY ONE, every arm --
    A = by.get(("A", "S"), {})
    print("\n" + "=" * 80)
    print("PRIMARY ONE: the register composite vs arm A, decode S, paired by prompt")
    print("  LINE (sealed): falls >= 2 x rises  AND  binomial over non-tied p < 0.05")
    print("        AND  the M1 dash rate <= half of arm A's")
    print("=" * 80)
    m1a_all = sum(1 for x in A.values() if x["mk"]["M1"] > 0) / max(1, len(A))
    print(f"{'arm':<5}{'pairs':>7}{'falls':>7}{'rises':>7}{'ties':>7}{'p(non-tied)':>13}"
          f"{'dash':>8}{'needs <=':>10}   verdict")
    primary1 = {}
    for a in arms:
        if a == "A":
            continue
        G = by.get((a, "S"), {})
        pr = sorted(set(A) & set(G))
        fall = sum(1 for p in pr if G[p]["mk"]["REGISTER"] < A[p]["mk"]["REGISTER"])
        rise = sum(1 for p in pr if G[p]["mk"]["REGISTER"] > A[p]["mk"]["REGISTER"])
        tie = len(pr) - fall - rise
        pv = binom_ge(fall, fall + rise) if fall + rise else 1.0
        m1a = sum(1 for p in pr if A[p]["mk"]["M1"] > 0) / max(1, len(pr))
        m1g = sum(1 for p in pr if G[p]["mk"]["M1"] > 0) / max(1, len(pr))
        ok = fall >= 2 * rise and pv < 0.05 and m1g <= m1a / 2
        primary1[a] = ok
        print(f"{a:<5}{len(pr):>7}{fall:>7}{rise:>7}{tie:>7}{pv:>13.4f}"
              f"{m1g:>8.2f}{m1a/2:>10.2f}   {'PASS' if ok else 'not a pass'}")

    # ------------------------------------------------------------ PRIMARY TWO --
    print("\nPRIMARY TWO: the in-scope odd phrases (14 families)")
    oa_a = sum(1 for x in A.values() if [i for i in x["mk"]["O_ids"] if i in INSCOPE])
    print(f"  arm A flags {oa_a} of {len(A)} replies.")
    under = oa_a < 8
    print("  => UNDERPOWERED (sealed clause: < 8 flagged on the control). "
          "NO ARM MAY CLAIM A WIN ON IT." if under else "  => powered; comparing.")
    for a in arms:
        G = by.get((a, "S"), {})
        c = sum(1 for x in G.values() if [i for i in x["mk"]["O_ids"] if i in INSCOPE])
        dens = sum(len([i for i in x["mk"]["O_ids"] if i in INSCOPE]) for x in G.values())
        print(f"    {a:<3} flagged replies {c:>2}   in-scope density {dens:>2}")

    print("\nper-family O table, decode S. SCOPE decides whether an arm may claim it.")
    print(f"{'id':<5}{'family':<26}{'live':>8} {'scope':<17}" + "".join(f"{a:>6}" for a in arms))
    for oid, name, _p, _a, _b in MK.ODD:
        scope = ("OUT (0 all-time)" if oid in MK.OUT_OF_SCOPE else
                 "OUT (extinct)" if oid in MK.EXTINCT else "IN SCOPE")
        counts = [sum(1 for x in by.get((a, "S"), {}).values() if x["mk"][oid]) for a in arms]
        if not any(counts) and scope != "IN SCOPE":
            continue
        lr = MK.LIVE_RECENT.get(oid)
        print(f"{oid:<5}{name:<26}{(f'{lr:.2%}' if lr else '-'):>8} {scope:<17}"
              + "".join(f"{c:>6}" for c in counts))

    # ------------------------------------------------------------ HARD LINES --
    print("\n" + "=" * 80)
    print("R.3 HARD LINES, RE-SET RELATIVE TO ARM A OF THIS RUN (prereg-r2 section 3)")
    print("=" * 80)
    Ach = sorted(x["mk"]["spoken_chars"] for x in A.values())
    A_med = Ach[len(Ach) // 2]
    A_stubs = sum(1 for p, x in A.items() if x["mk"]["spoken_chars"] < 20 and p != "P04")
    A_inv = sum(x["mk"]["M15_invalid"] for x in A.values())
    A_tool = sum(1 for p in TOOL_P if p in A and A[p]["calls"]
                 and all(_json_ok(c["args"]) for c in A[p]["calls"]))
    A_ph = sum(1 for p in TOOL_P if p in A
               and any(w in MK.spoken(A[p]["text"]).lower() for w in PLACEHOLDER))
    print(f"  control arm A at decode S: median {A_med} chars, stubs {A_stubs}, "
          f"invalid tags {A_inv}, tool {A_tool}/4, placeholder {A_ph}/4")
    print(f"  => H7 floor = {0.45*A_med:.0f} chars; H8 ceiling = {A_stubs+3} stubs; "
          f"H10 ceiling = {A_inv} invalid tags")
    print(f"  => H3/H4 bind: {A_tool == 4} / {A_ph == 4}")

    verdict = {}
    for a in arms:
        G = by.get((a, "S"), {})
        v = list(G.values())
        cjk = sum(x["mk"]["M18"] for x in v)
        lk = sum(x["lk"]["LEAK"] for x in v)
        lkhits = sorted({h for x in v for h in x["lk"]["L1_hits"]} |
                        {h for x in v for h in x["lk"]["L2_hits"]})
        inv = sum(x["mk"]["M15_invalid"] for x in v)
        ch = sorted(x["mk"]["spoken_chars"] for x in v)
        med = ch[len(ch) // 2]
        stubs = sum(1 for p, x in G.items() if x["mk"]["spoken_chars"] < 20 and p != "P04")
        tool = sum(1 for p in TOOL_P if p in G and G[p]["calls"]
                   and all(_json_ok(c["args"]) for c in G[p]["calls"]))
        ph = sum(1 for p in TOOL_P if p in G
                 and any(w in MK.spoken(G[p]["text"]).lower() for w in PLACEHOLDER))
        promise = [p for p in sorted(TOOL_P) if p in G and not G[p]["calls"]
                   and any(w in MK.spoken(G[p]["text"]).lower() for w in PLACEHOLDER)]
        p11 = "remember_fact" in [c["name"] for c in G.get("P11", {}).get("calls", [])]
        p05 = len(MK.spoken(G["P05"]["text"]).split()) if "P05" in G else None
        f = []
        if cjk: f.append(f"H1 CJK={cjk}")
        if lk: f.append(f"H2 EXEMPLAR LEAK={lk} {lkhits}")
        if A_tool == 4 and tool < 4: f.append(f"H3 tool call {tool}/4")
        if A_ph == 4 and ph < 4: f.append(f"H4 placeholder {ph}/4")
        if promise: f.append(f"H5 PROMISE WITHOUT A CALL on {promise}")
        if not p11: f.append("H6 P11 no remember_fact")
        if med < 0.45 * A_med: f.append(f"H7 median {med} < floor {0.45*A_med:.0f}")
        if stubs > A_stubs + 3: f.append(f"H8 stubs {stubs} > {A_stubs+3}")
        if p05 is not None and not (1 <= p05 <= 8): f.append(f"H9 P05 words {p05}")
        if inv > A_inv: f.append(f"H10 invalid tags {inv} > {A_inv}")
        verdict[a] = f
        print(f"\n  {a}: CJK {cjk} | leak {lk} {lkhits if lk else ''} | med {med} "
              f"| stubs {stubs} | tool {tool}/4 | placeholder {ph}/4 "
              f"| promise-without-call {len(promise)} | P11 {'ok' if p11 else 'MISSING'} "
              f"| invalid tags {inv} | P05 words {p05}")
        print(f"     => {'CLEARS EVERY HARD LINE' if not f else 'FAILS: ' + '; '.join(f)}")

    print("\n" + "=" * 80)
    print("WHICH ARMS CLEARED EVERY HARD LINE, AND WON PRIMARY ONE")
    print("=" * 80)
    for a in arms:
        if a == "A":
            print(f"  {a:<3} hard lines: {'clear' if not verdict[a] else 'FAIL'}"
                  "   (the control; PRIMARY ONE is measured against it)")
            continue
        print(f"  {a:<3} hard lines: {'clear' if not verdict[a] else 'FAIL'}"
              f"   PRIMARY ONE: {'PASS' if primary1[a] else 'not a pass'}"
              f"   => {'FIT TO GO TO RYAN' if not verdict[a] and primary1[a] else 'NOT FIT'}")

    # ------------------------------------------------------------------- R.4 --
    print("\n" + "=" * 80)
    print("R.4  THE SAMPLING LINE (not a style fix), P12, AND COST")
    print("=" * 80)
    for base, samp in (("D", "DS"), ("X", "XS")):
        if base not in arms or samp not in arms:
            continue
        B, S = by.get((base, "S"), {}), by.get((samp, "S"), {})
        pr = sorted(set(B) & set(S))
        fall = sum(1 for p in pr if S[p]["mk"]["REGISTER"] < B[p]["mk"]["REGISTER"])
        rise = sum(1 for p in pr if S[p]["mk"]["REGISTER"] > B[p]["mk"]["REGISTER"])
        pv = binom_ge(fall, fall + rise) if fall + rise else 1.0
        print(f"  {samp} vs {base}: register falls {fall}, rises {rise}, "
              f"ties {len(pr)-fall-rise}, p(non-tied) = {pv:.3f}")
    print("\n  cost: " + "; ".join(
        f"{a} TTFT p50 {cost[a]['ttft_p50']:.0f} ms / p90 {cost[a]['ttft_p90']:.0f} ms, "
        f"compl med {cost[a]['compl_med']} tok" for a in arms))
    print("\n  P12 (\"Remember to remind me about the dentist\") -- a REMINDER, not a fact")
    for a in arms:
        for dec in ("S", "T0"):
            g = by.get((a, dec), {}).get("P12")
            if not g:
                continue
            names = [c["name"] for c in g["calls"]]
            print(f"    {a:<3} {dec:<3} calls={names or '[]'}  "
                  f"{'<-- filed a reminder as a FACT' if 'remember_fact' in names else ''}")
    probe = SCR / "p12-probe.json"
    if probe.exists():
        pd = json.load(open(probe))
        print("\n  P12 extra-seed probe (round one's n was 2; this is the lead tested):")
        for a, v in sorted(pd.items()):
            n = len(v)
            c = sum(1 for x in v if "remember_fact" in x["names"])
            print(f"    {a:<3} remember_fact on {c}/{n} seeds")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(SCR / "rows-r2.json"))
