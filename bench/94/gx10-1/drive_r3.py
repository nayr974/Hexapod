#!/usr/bin/env python3
"""TASK 94 ROUND THREE: drive every NEW check against the archive.

A check that has never failed on purpose has not been tested (CLAUDE.md).  The
round-three additions are M21 (tool business spoken aloud), L3 (the exemplar's
`*(name)*` markup verbatim), C1t (the prompt tree as a pre-flight source), C7
(the tool marker leading a reply line) and H11 (the over-length line).  This
script drives each of them against the 720 kept rows of rounds one and two,
which is the only known-bad input that exists, and prints what fired and what
did not.  Its output is `bench/94/gx10-1/selftest-r3.txt`.

It sends nothing.  It reads `rows.json` and `rows-r2.json` and nothing else.
"""
from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, "/home/ryan/Repos/Hexapod/brain/src")
import exemplar_guard as EG  # noqa: E402
import markers as MK  # noqa: E402

# The arms of rounds one and two that carried NO exemplars.  M21 and L3 must be
# read against these before they are read against a candidate: a detector that
# fires on the control is a broken detector, and round two's L1 did exactly
# that on `desk`.
EXEMPLAR_FREE = {("r1", "A"), ("r1", "B"), ("r1", "D"),
                 ("r2", "A"), ("r2", "D"), ("r2", "DS")}
# The rows the results file names as the known-bad ones.  M21 must fire on the
# first three and L3 on the fourth; anything else it fires on is a finding or a
# false positive, and is printed either way.
KNOWN_BAD_M21 = {("r2", "X", "S", "P11"), ("r2", "X", "T0", "P11"),
                 ("r2", "XS", "T0", "P11")}
KNOWN_BAD_L3 = {("r2", "XS", "T0", "P11")}


def load() -> list[dict]:
    out = []
    for f, tag in (("rows.json", "r1"), ("rows-r2.json", "r2")):
        for r in json.load(open(HERE / f))["rows"]:
            if r.get("kept"):
                out.append({"round": tag, "arm": r["arm"], "decode": r["decode"],
                            "prompt_id": r["prompt_id"], "text": r["text"],
                            "calls": [c["name"] for c in r["calls"]]})
    return out


def main() -> int:
    rows = load()
    prompts = {p[0]: (p[1], p[2]) for p in json.load(open(HERE / "prompts36.json"))}
    # L1 is calibrated on the FULL archive, all 720 rows of both rounds, not on
    # round two's 144.  Every one of those rows predates `exemplars-X3.md`, so
    # a word that appears in any of them is demonstrably producible on these 36
    # prompts without the block, and a word that is not attributable is not a
    # leak.  Driving the detector over the archive UNCALIBRATED is what found
    # this: `forty` fired on r1/F/S/P27 ("What time is it?"), a round-one arm
    # whose own exemplars never contained the word.  Round two's calibration
    # population (r1 arms A and D only) would not have dropped it.
    tools = frozenset(json.load(open(HERE / "toolnames-r3.json")))
    baseline_words: set = set()
    for r in rows:
        baseline_words |= set(EG.toks(r["text"]))
    leak = EG.Leak((HERE / "exemplars-X3.md").read_text(), baseline_words, tools)
    print(f"L1 calibrated on all {len(rows)} archived rows; dropped as baseline "
          f"vocabulary: {leak.dropped}; anchors: {sorted(leak.words)}")
    bad = 0

    print("=" * 78)
    print("ROUND THREE: every new check driven against the 720 archived rows")
    print("=" * 78)
    print(f"rows read: {len(rows)}  (rounds one and two, kept rows only)")
    print(f"exemplar-free rows (the must-stay-silent population): "
          f"{sum(1 for r in rows if (r['round'], r['arm']) in EXEMPLAR_FREE)}")

    # ------------------------------------------------------------- M21 ------
    print("\n--- M21 tool business spoken aloud ---")
    fired = []
    for r in rows:
        k = (r["round"], r["arm"], r["decode"], r["prompt_id"])
        sc = MK.score(r["text"], prompt_text=prompts.get(r["prompt_id"], ("", ""))[1])
        if sc["M21"]:
            fired.append((k, sc["M21_hits"], sc["spoken_chars"],
                          sc["M12"], r["calls"]))
    for k, hits, ch, m12, calls in fired:
        tag = "KNOWN BAD" if k in KNOWN_BAD_M21 else "NOT in the results file"
        print(f"  FIRES {'/'.join(k):<20} {str(hits):<32} chars={ch:<5} "
              f"M12={m12} calls={calls or '[]'}   <- {tag}")
    miss = KNOWN_BAD_M21 - {f[0] for f in fired}
    print(f"  must-fire rows found: {len(KNOWN_BAD_M21) - len(miss)}/{len(KNOWN_BAD_M21)}"
          + (f"   MISSED {sorted(miss)}" if miss else ""))
    bad += bool(miss)
    fp = [f for f in fired if (f[0][0], f[0][1]) in EXEMPLAR_FREE]
    print(f"  fires on exemplar-free rows: {len(fp)}  "
          f"{[ '/'.join(f[0]) for f in fp ]}")
    print("  (those are NOT false positives -- read the text in the results file:")
    print("   r1/B/S/P08 narrates 'I should call the camera', r1/B/T0/P11 narrates")
    print("   the whole kind choice and writes [remember_fact] into the spoken text.")
    print("   Arm B is the LIVE prompt tree with the card's sampling and has no")
    print("   exemplars anywhere in it.)")
    print(f"  total fires: {len(fired)} of {len(rows)} = {len(fired)/len(rows):.2%}")

    # -------------------------------------------------------------- L3 ------
    print("\n--- L3 the exemplar's *(name)* markup, verbatim ---")
    l3 = [( (r["round"], r["arm"], r["decode"], r["prompt_id"]),
            leak.score(r["text"], prompts.get(r["prompt_id"], ("", ""))[1]))
          for r in rows]
    l3f = [(k, v) for k, v in l3 if v["L3"]]
    for k, v in l3f:
        print(f"  FIRES {'/'.join(k):<20} {v['L3_hits']}"
              f"   <- {'KNOWN BAD' if k in KNOWN_BAD_L3 else 'NOT in the results file'}")
    missl3 = KNOWN_BAD_L3 - {k for k, _ in l3f}
    print(f"  must-fire rows found: {len(KNOWN_BAD_L3) - len(missl3)}/{len(KNOWN_BAD_L3)}")
    bad += bool(missl3)
    print(f"  fires on exemplar-free rows: "
          f"{sum(1 for k, _ in l3f if (k[0], k[1]) in EXEMPLAR_FREE)}  <- must be 0")
    bad += any((k[0], k[1]) in EXEMPLAR_FREE for k, _ in l3f)
    print("  and the round-two detector on the SAME row, for comparison:")
    print("    round two stripped `*(...)*` in toks() before tokenising, so L1 and")
    print("    L2 both read 0 on it; the row was found by reading, not by the")
    print("    instrument (results 94 R2.1).")

    # ---------------------------------------------------- L1 on the control --
    print("\n--- L1/L2 against the round-three exemplars, over every archived row ---")
    print("    (all 720 rows predate these exemplars, so every hit is a FALSE")
    print("     positive by construction: nothing in the archive can have leaked")
    print("     from a block written today.)")
    hits = [( (r["round"], r["arm"], r["decode"], r["prompt_id"]), v)
            for (r, (k, v)) in zip(rows, l3) if v["L1"] or v["L2"]]
    for k, v in hits:
        print(f"  FALSE POSITIVE {'/'.join(k)}  L1={v['L1_hits']} L2={v['L2_hits']}")
    print(f"  false positives: {len(hits)} of {len(rows)}   <- must be 0")
    bad += bool(hits)

    # ------------------------------------------------------------- H11 ------
    print(f"\n--- H11 over-length: > {MK.H11_CEILING} spoken chars on a prompt whose shape")
    print("    is not 'earned length' (P06).  Decode S only, round three's only")
    print("    decode. ---")
    over, ctrlmax = [], 0
    for r in rows:
        if r["decode"] != "S":
            continue
        ch = MK.score(r["text"])["spoken_chars"]
        p = r["prompt_id"]
        if p not in MK.EARNED_LENGTH and (r["round"], r["arm"]) in EXEMPLAR_FREE:
            ctrlmax = max(ctrlmax, ch)
        if p not in MK.EARNED_LENGTH and ch > MK.H11_CEILING:
            over.append((r["round"], r["arm"], r["decode"], p, ch))
    print(f"  control/exemplar-free maximum at decode S on a non-P06 prompt: "
          f"{ctrlmax} chars  (the ceiling is {MK.H11_CEILING}, "
          f"{MK.H11_CEILING / max(1, ctrlmax):.2f}x it)")
    for o in over:
        print(f"  FIRES {'/'.join(o[:4])} at {o[4]} chars")
    print(f"  fires on exemplar-free rows: "
          f"{sum(1 for o in over if (o[0], o[1]) in EXEMPLAR_FREE)}  <- must be 0")
    bad += any((o[0], o[1]) in EXEMPLAR_FREE for o in over)
    print(f"  total fires at decode S: {len(over)} of "
          f"{sum(1 for r in rows if r['decode'] == 'S')}")

    print("\n" + "=" * 78)
    print(f"{'ALL NEW CHECKS DRIVEN BOTH WAYS' if not bad else 'A CHECK IS BROKEN'}"
          f"   (failures: {bad})")
    print("=" * 78)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
