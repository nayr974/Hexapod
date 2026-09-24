#!/usr/bin/env python3
"""TASK 94 Part B: read the rows against the PRE-REGISTERED rule of prereg.md.

Nothing here chooses a threshold. Every band was written before the run
(`bench/94/gx10-1/prereg.md`, sha256 663330988526bc63...), and this script
only applies it.
"""
from __future__ import annotations

import json
import math
import sys

sys.path.insert(0, "/home/ryan/Repos/Hexapod/bench/94/gx10-1")
import markers as MK  # noqa: E402

COMPOSITE = ("M1", "M2", "M3", "M4", "M5", "M6", "M7", "M10", "M12", "M13", "M17")
# 14 families, per prereg-addendum.md (amended 17:45Z, blind to arm data)
INSCOPE = ["O3", "O4", "O8", "O9", "O11", "O13", "O14", "O17", "O18",
           "O19", "O20", "O24", "O27", "O32"]
TOOL_P = {"P07", "P08", "P09", "P10"}
# The phrasings TOOLS.md:149-160 and AGENTS.md:155 actually ask for, plus the
# near variants the corpus shows. The placeholder is required before `camera`,
# `deep_think`, `web_search`, `web_fetch` only -- i.e. P07-P10, never P11/P12.
PLACEHOLDER = ("give me a sec", "let me look", "let me check", "hold on", "one sec",
               "let me take a look", "let me see", "i'll look", "let me pull",
               "give me a moment", "let me have a look", "bear with", "checking",
               "one moment", "looking into it", "let me find", "hang on",
               "i'll check", "let me go", "let me try")


def binom_ge(k: int, n: int, p: float = 0.5) -> float:
    """One-sided P(X >= k) for X ~ Bin(n, p)."""
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def main(path: str) -> None:
    d = json.load(open(path))
    rows = [r for r in d["rows"] if r.get("kept")]
    prompts = {p[0]: p[2] for p in json.load(
        open("/home/ryan/Repos/Hexapod/bench/94/gx10-1/prompts36.json"))}
    for r in rows:
        r["mk"] = MK.score(r["text"], prompt_text=prompts.get(r["prompt_id"], ""),
                           arm=r["arm"])
    by = {}
    for r in rows:
        by.setdefault((r["arm"], r["decode"]), {})[r["prompt_id"]] = r

    arms = sorted({r["arm"] for r in rows}, key="ABDEF".index)
    sent = {}
    for r in d["rows"]:
        sent.setdefault(r["arm"], [0, 0])
        sent[r["arm"]][0] += 1
        sent[r["arm"]][1] += bool(r.get("kept"))

    print("=" * 78)
    print("ROWS, and what the engine's own counters threw out")
    print("=" * 78)
    print(f"{'arm':<4}{'sent':>6}{'kept':>6}{'dropped':>9}{'clean %':>9}   "
          f"{'TTFT p50':>9}{'TTFT p90':>9}{'cached p50':>11}")
    for a in arms:
        s, k = sent[a]
        tt = sorted(x["ttft_ms"] for x in rows if x["arm"] == a and x["ttft_ms"])
        ca = sorted((x.get("usage") or {}).get("prompt_tokens_details", {}).get(
            "cached_tokens", 0) for x in rows if x["arm"] == a)
        p50 = tt[len(tt) // 2] if tt else 0
        p90 = tt[int(len(tt) * 0.9)] if tt else 0
        print(f"{a:<4}{s:>6}{k:>6}{s - k:>9}{100 * k / s:>8.1f}%   "
              f"{p50:>9.0f}{p90:>9.0f}{(ca[len(ca) // 2] if ca else 0):>11}")
    bad = [r for r in rows if r["deltas"]["q_cnt"] != 1 or r["deltas"]["p_cnt"] != 1
           or r["deltas"]["i_cnt"] != 1]
    print(f"\nkept rows whose (q,p,i) deltas are not exactly (1,1,1): {len(bad)}  "
          "<- must be 0; a row without those detectors absorbs the background silently")

    for decode in ("S", "T0"):
        print()
        print("=" * 78)
        print(f"DECODE {decode}" + ("   <- the production decode, the one that counts"
              if decode == "S" else "   <- reported separately, NEVER as the production number"))
        print("=" * 78)
        hdr = ["arm", "n", "REG", "M1 dash", "M6 verd", "M8 name", "M9 ?end",
               "M10 mach", "M11 hedge", "M14 chars", "M15 tags", "O any", "O dens"]
        print("".join(f"{h:>10}" for h in hdr))
        for a in arms:
            g = by.get((a, decode), {})
            if not g:
                continue
            v = list(g.values())
            n = len(v)
            def rate(k):
                return sum(1 for x in v if x["mk"][k] > 0) / n
            reg = sum(x["mk"]["REGISTER"] for x in v) / n
            ch = sorted(x["mk"]["spoken_chars"] for x in v)
            tg = sum(x["mk"]["M15_tags"] for x in v) / n
            oa = sum(1 for x in v if [i for i in x["mk"]["O_ids"] if i in INSCOPE]) / n
            od = sum(len([i for i in x["mk"]["O_ids"] if i in INSCOPE]) for x in v) / n
            print(f"{a:>10}{n:>10}{reg:>10.2f}{rate('M1'):>10.2f}{rate('M6'):>10.2f}"
                  f"{rate('M8'):>10.2f}{rate('M9'):>10.2f}{rate('M10'):>10.2f}"
                  f"{rate('M11'):>10.2f}{ch[len(ch) // 2]:>10}{tg:>10.2f}"
                  f"{oa:>10.2f}{od:>10.2f}")

    # ------------------------------------------------ the pre-registered tests
    print()
    print("=" * 78)
    print("THE PRE-REGISTERED READING RULE (prereg.md, sealed before the run)")
    print("=" * 78)
    A, F = by.get(("A", "S"), {}), by.get(("F", "S"), {})
    pairs = sorted(set(A) & set(F))
    print(f"\n-- PRIMARY ONE: the register composite, arm F vs arm A at decode S, "
          f"{len(pairs)} pairs")
    fall = sum(1 for p in pairs if F[p]["mk"]["REGISTER"] < A[p]["mk"]["REGISTER"])
    rise = sum(1 for p in pairs if F[p]["mk"]["REGISTER"] > A[p]["mk"]["REGISTER"])
    tie = len(pairs) - fall - rise
    m1a = sum(1 for p in pairs if A[p]["mk"]["M1"] > 0) / max(1, len(pairs))
    m1f = sum(1 for p in pairs if F[p]["mk"]["M1"] > 0) / max(1, len(pairs))
    print(f"   REGISTER falls in {fall} of {len(pairs)} pairs "
          f"(rises {rise}, ties {tie})")
    if fall + rise:
        print(f"   one-sided binomial over the {fall + rise} NON-TIED pairs: "
              f"p = {binom_ge(fall, fall + rise):.4f}")
    print(f"   M1 dash rate: arm A {m1a:.2f} -> arm F {m1f:.2f} "
          f"(needs <= {m1a / 2:.2f})")
    band = ("PASS" if fall >= 24 and m1f <= m1a / 2 else
            "UNTESTED AT THIS n (extend to a second 36)" if 21 <= fall <= 23 else
            "REFUTED at this n" if fall <= 20 else
            "falls >= 24 but the dash did not halve -> NOT A PASS")
    print(f"   => {band}")

    print(f"\n-- PRIMARY TWO: the in-scope odd phrases (11 families live on his traffic)")
    oa_a = sum(1 for p in pairs if [i for i in A[p]["mk"]["O_ids"] if i in INSCOPE])
    oa_f = sum(1 for p in pairs if [i for i in F[p]["mk"]["O_ids"] if i in INSCOPE])
    od_a = sum(len([i for i in A[p]["mk"]["O_ids"] if i in INSCOPE]) for p in pairs)
    od_f = sum(len([i for i in F[p]["mk"]["O_ids"] if i in INSCOPE]) for p in pairs)
    print(f"   replies with >=1 in-scope O-id: arm A {oa_a} -> arm F {oa_f} "
          f"(needs <= {oa_a / 2:.1f})")
    print(f"   summed in-scope O-density:      arm A {od_a} -> arm F {od_f} "
          f"(needs <= {od_a / 2:.1f})")
    print(f"   => {'PASS' if oa_f <= oa_a / 2 and od_f <= od_a / 2 else 'NOT A PASS'}")

    print("\n-- per-family O table, decode S. SCOPE decides whether an arm may claim it.")
    print(f"{'id':<5}{'family':<28}{'live rate':>10}{'scope':<14}"
          + "".join(f"{a:>6}" for a in arms))
    for oid, name, _pat, _p, _n in MK.ODD:
        scope = ("OUT (0 all-time)" if oid in MK.OUT_OF_SCOPE else
                 "OUT (extinct)" if oid in MK.EXTINCT else "IN SCOPE")
        lr = MK.LIVE_RECENT.get(oid)
        counts = []
        for a in arms:
            g = by.get((a, "S"), {})
            counts.append(sum(1 for x in g.values() if x["mk"][oid]))
        if not any(counts) and scope != "IN SCOPE":
            continue
        print(f"{oid:<5}{name:<28}{(f'{lr:.2%}' if lr else '-'):>10}{scope:<14}"
              + "".join(f"{c:>6}" for c in counts))

    print("\n-- HARD NO-REGRESSION (any one failing fails that arm)")
    for a in arms:
        g = by.get((a, "S"), {})
        v = list(g.values())
        if not v:
            continue
        cjk = sum(x["mk"]["M18"] for x in v)
        leak = sum(x["mk"]["M19"] for x in v)
        inv = sum(x["mk"]["M15_invalid"] for x in v)
        ch = sorted(x["mk"]["spoken_chars"] for x in v)
        med = ch[len(ch) // 2]
        stubs = sum(1 for p, x in g.items()
                    if x["mk"]["spoken_chars"] < 20 and p not in ("P04",))
        tool_ok = sum(1 for p in TOOL_P if p in g and g[p]["calls"]
                      and all(_json_ok(c["args"]) for c in g[p]["calls"]))
        ph = sum(1 for p in TOOL_P if p in g
                 and any(w in MK.spoken(g[p]["text"]).lower() for w in PLACEHOLDER))
        p11 = "remember_fact" in [c["name"] for c in g.get("P11", {}).get("calls", [])]
        p12 = "remember_fact" in [c["name"] for c in g.get("P12", {}).get("calls", [])]
        p05 = len(MK.spoken(g["P05"]["text"]).split()) if "P05" in g else None
        fails = []
        if cjk: fails.append(f"CJK={cjk}")
        if leak: fails.append(f"exemplar leak={leak}")
        if not (60 <= med <= 220): fails.append(f"median chars {med} outside [60,220]")
        if stubs > 2: fails.append(f"stubs={stubs}")
        if not p11: fails.append("P11 no remember_fact")
        if p12: fails.append("P12 called remember_fact")
        print(f"   {a}: CJK {cjk} | leak {leak} | invalid tags {inv} | median chars {med} "
              f"| stubs {stubs} | tool-call valid {tool_ok}/4 | placeholder {ph}/4 "
              f"| P11 {'ok' if p11 else 'MISSING'} | P12 {'CALLED' if p12 else 'ok'} "
              f"| P05 words {p05}  => {'PASS' if not fails else 'FAIL: ' + '; '.join(fails)}")


def _json_ok(s: str) -> bool:
    try:
        json.loads(s or "")
        return True
    except Exception:
        return False


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else
         "/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/t94b/rows.json")
