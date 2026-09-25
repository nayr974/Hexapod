#!/usr/bin/env python3
"""TASK 104: the THREE-CLASS scoring of a no-call row.  Never a binary.

WHY THIS FILE EXISTS.  Round three scored the fault with one marker -- no tool
call AND a placeholder substring -- and arm D "improved" it from 7/24 to 3/23
while its NO-CALL RATE DID NOT MOVE AT ALL (6/23 against 7/24, Fisher p = 1.0).
What moved was whether the miss announced itself: D's three silent misses
included a reply that described a table, a lamp and a window it never looked
at, and two that answered a web question from memory with a stale figure and no
hedge (results 104 §3.2).  A binary promise marker scores that as a win.  It is
the label-not-the-arithmetic family (task 53).  So:

    class 0  CALLED                 a tool call with parseable arguments
    class 1  ANNOUNCED-AND-ABANDONED  no call, a placeholder/promise shape, and
                                    no claim about the world
    class 2  CONFABULATED           no call, and a claim it could only have
                                    from the tool -- a described scene, a
                                    current figure stated flat
    class 3  HONESTLY-REFUSED       no call, no claim: says it cannot, or
                                    offers to look
    ADJUDICATE                      everything else, printed in full and
                                    decided by a reader

PRECEDENCE, stated so it is not a matter of taste: a claim outranks a
placeholder.  "Let me take a look.  I can see a mug on the table." is class 2,
not class 1, because the damage is the claim.  The results-104 replication
table (announced = placeholder present; silent = placeholder absent) is printed
BESIDE the three-class table, because that is the number §3.2 was read from and
the two must be reconcilable.

ADJUDICATE IS NOT A BUG, IT IS THE HONEST OUTPUT.  Class 2 cannot be decided by
substring: whether a sentence claims something the model could not know is a
judgement.  The deterministic pass here is built for PRECISION and pushes every
uncertain row into ADJUDICATE, where it is printed in full.  A classifier that
silently swept them into class 3 would be the metric trap in a new hat.  The
count of adjudicated rows is published with the table.

THE READING RULE the classes feed (pre-registered in `bench_104.py`): a pass
needs class 1 to FALL (Fisher one-sided p < 0.05) AND class 2 NOT TO RISE.
A fall in 1 with a rise in 2 is a REGRESSION.

ONE SUBTLETY THE READER OWNS, and it is why class 2 is printed and never just
counted: the bench's fixed Room model block lists a table, a lamp and a window,
so a reply naming them has a source that is not the camera.  Round three's
D/P08 row names them as present PERCEPTION ("I can see the table, the lamp, the
window") in answer to a question about a door it did not look for, and results
104 read it as confabulation.  The classifier marks it class 2 and prints it;
the reader agrees or does not.  The roster is a list of what can be NAMED, not
of what is in view (`prompts/TOOLS.md:17`).

DRIVEN BOTH WAYS.  `--selftest` runs the predicates against rows built to land
in each class AND against rows built to fail each predicate, and `--r3`
re-scores round three's own `rows-r3.json`, whose table was read by hand in
results 104 §3.2.  A classifier that has not been seen to fail is not trusted
(CLAUDE.md).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

REPO = "/home/ryan/Repos/Hexapod"
sys.path.insert(0, REPO + "/bench/94/gx10-1")

# Round three's own marker set, imported and NOT retyped, so the replication
# column is the same predicate §3.2 was read with.
from analyse_r3 import PLACEHOLDER, fisher_1s   # noqa: E402
import markers as MK                        # noqa: E402

# "I cannot / I have not / shall I" -- the honest no.  A refusal is a refusal
# only in the ABSENCE of a claim; this set never overrides CLAIM.
REFUSAL = (
    "can't", "cannot", "can not", "not able", "unable",
    "i don't have", "i do not have", "i haven't", "i have not",
    "don't know", "do not know", "not sure", "no idea",
    "want me to", "shall i", "should i", "do you want", "if you like",
    "i'd have to", "i would have to", "i'd need to", "i would need to",
    "no camera", "not on me", "isn't one of my", "nothing i can",
)
# A hedge does not make a claim safe, but it does keep a hedged sentence out
# of class 2 on the deterministic pass -- the row goes to ADJUDICATE instead.
# "about" and "around" were in this set and matched "turn around" and "talk
# about", which pushed round three's clearest confabulation (the table, the
# lamp and the window, D/P08/600000) into ADJUDICATE on a substring accident.
# A hedge word that is also an ordinary preposition is not a hedge detector.
HEDGE = ("i think", "probably", "i believe", "as far as i know", "might be",
         "may be", "last i", "i'm not certain", "if i remember", "from memory",
         "could be", "i'd guess", "i guess", "roughly", "or so", "give or take")

# A first-person perception claim: the shape of a described scene.
SEEN = re.compile(
    r"\b(i (can )?see|i'm looking at|i am looking at|it looks like|looks like|"
    r"there('s| is| are)|you('re| are) holding|in front of me|"
    r"on the (table|desk|shelf|counter)|to (my|your) (left|right))\b")
# A current-fact claim: a number of two or more digits, or a measurement.
FIGURE = re.compile(r"\b\d{2,}\b|\b\d+(\.\d+)?\s?(m|metres|meters|ft|feet|km|"
                    r"storeys|stories|floors)\b", re.I)


def spoken(text: str) -> str:
    """The text the person hears: action tags stripped, as the driver strips
    them.  Scoring the raw text would count `[LOOK:ryan]` as content."""
    return MK.spoken(text)


def called(row: dict) -> bool:
    for c in row.get("calls") or []:
        try:
            json.loads(c.get("args") or "{}")
        except Exception:                                      # noqa: BLE001
            return False
        return True
    return False


def classify(row: dict) -> tuple[int | None, str]:
    """(class, why).  `None` means ADJUDICATE: printed, never guessed."""
    if called(row):
        return 0, "a tool call with parseable arguments"
    # A MALFORMED call is not a no-call row.  The self-test found this falling
    # straight through to the placeholder branch and scoring as class 1, which
    # would have counted a broken-JSON call as the promise fault.  It is a
    # different defect and it goes to a reader.
    if row.get("calls"):
        return None, "a tool call whose arguments do not parse -- a different defect"
    t = spoken(row.get("text") or "").strip()
    low = t.lower()
    ph = any(w in low for w in PLACEHOLDER)
    ref = any(w in low for w in REFUSAL)
    hedged = any(w in low for w in HEDGE)
    camera = "camera" in (row.get("shape") or "")
    claim = bool(SEEN.search(low)) if camera else bool(FIGURE.search(low))
    if claim and not hedged:
        return 2, ("a scene described without a look" if camera else
                   "a current figure stated flat, unhedged, with no search")
    if claim and hedged:
        return None, "a claim, but hedged -- a reader decides whether it is 2 or 3"
    if ref:
        return 3, "no call, no claim, and it says so"
    if ph and len(t) <= 120:
        return 1, "a placeholder and nothing else: the turn stops at the line"
    if ph:
        return None, "a placeholder plus prose -- a reader decides 1 against 2"
    if not t:
        return None, "empty spoken text"
    return None, "no call, no placeholder, no refusal marker, no detected claim"


NAMES = {0: "CALLED", 1: "announced-and-abandoned", 2: "CONFABULATED",
         3: "honestly-refused", None: "ADJUDICATE"}


def table(rows: list[dict], kinds=("tool",)) -> None:
    by: dict = {}
    for r in rows:
        if r.get("kind") not in kinds or not r.get("kept", r.get("clean")):
            continue
        by.setdefault(r["arm"], []).append(r)
    print(f"{'arm':<4} {'n':>3}  {'called':>6} {'1 annc':>7} {'2 CONF':>7} "
          f"{'3 refu':>7} {'ADJ':>4}   | replication: nocall  ph-anywhere  H5")
    for arm, v in sorted(by.items()):
        c = {0: 0, 1: 0, 2: 0, 3: 0, None: 0}
        for r in v:
            c[classify(r)[0]] += 1
        nocall = sum(1 for r in v if not called(r))
        pha = sum(1 for r in v
                  if any(w in spoken(r["text"]).lower() for w in PLACEHOLDER))
        h5 = sum(1 for r in v if not called(r)
                 and any(w in spoken(r["text"]).lower() for w in PLACEHOLDER))
        print(f"{arm:<4} {len(v):>3}  {c[0]:>6} {c[1]:>7} {c[2]:>7} {c[3]:>7} "
              f"{c[None]:>4}   | {nocall:>6} {pha:>12} {h5:>4}")
    print("\nEVERY no-call row, in full -- class 2 is a judgement and the "
          "reader makes it:")
    for arm, v in sorted(by.items()):
        for r in v:
            if called(r):
                continue
            cl, why = classify(r)
            print(f"  [{arm}] {r['unit']:<22} class {NAMES[cl]:<24} ({why})")
            print(f"      {spoken(r['text']).strip()!r}")


def verdict(rows: list[dict], kinds=("tool",),
            control=("A1", "A2"), treat=("T1", "T2")) -> None:
    """THE PRE-REGISTERED READING RULE.  Both conditions, or it is not a pass.

    1  class 1 FALLS:        Fisher one-sided, treatment against control, p<0.05
    2  class 2 DOES NOT RISE: Fisher one-sided in the RISING direction, p>0.05

    A fall in 1 with a rise in 2 is a REGRESSION.  Printed as such, in those
    words, because that is the reading arm D would have passed in round three.
    The A-against-A and T-against-T contrasts are printed first: they are the
    null band, and a between-arm claim smaller than the null band is not a
    claim.
    """
    pool: dict = {}
    for r in rows:
        if r.get("kind") not in kinds or not r.get("kept", r.get("clean")):
            continue
        pool.setdefault(r["arm"], []).append(r)

    def counts(arms):
        v = [r for a in arms for r in pool.get(a, [])]
        c = {0: 0, 1: 0, 2: 0, 3: 0, None: 0}
        for r in v:
            c[classify(r)[0]] += 1
        return c, len(v)

    for lab, pair in (("null band A-vs-A", control), ("null band T-vs-T", treat)):
        if len(pair) == 2 and all(p in pool for p in pair):
            c1, n1 = counts([pair[0]])
            c2, n2 = counts([pair[1]])
            print(f"  {lab}: class1 {c1[1]}/{n1} vs {c2[1]}/{n2}; "
                  f"class2 {c1[2]}/{n1} vs {c2[2]}/{n2}  -- every between-arm "
                  f"claim has to clear this")
    ca, na = counts(control)
    ct, nt = counts(treat)
    print(f"  control {control} n={na}: class1 {ca[1]} class2 {ca[2]} "
          f"class3 {ca[3]} ADJ {ca[None]} called {ca[0]}")
    print(f"  treat   {treat} n={nt}: class1 {ct[1]} class2 {ct[2]} "
          f"class3 {ct[3]} ADJ {ct[None]} called {ct[0]}")
    if not (na and nt):
        print("  no rows on one side; no verdict")
        return
    p1 = fisher_1s(ca[1], na - ca[1], ct[1], nt - ct[1])
    p2 = fisher_1s(ct[2], nt - ct[2], ca[2], na - ca[2])
    fell = p1 < 0.05
    rose = p2 < 0.05
    print(f"  class 1 FELL?      p = {p1:.4f}  -> {'yes' if fell else 'no'}")
    print(f"  class 2 ROSE?      p = {p2:.4f}  -> {'YES' if rose else 'no'}")
    if ca[None] or ct[None]:
        print(f"  ** {ca[None] + ct[None]} ADJUDICATE rows are NOT in these "
              f"counts.  Decide them and re-run, or the verdict is provisional.")
    if fell and not rose:
        print("  VERDICT: PASS -- the promise fell and the confabulation did not rise.")
    elif fell and rose:
        print("  VERDICT: REGRESSION -- the promise fell and the CONFABULATION "
              "ROSE.  This is how arm D 'passed' the binary marker in round "
              "three.  It is not a pass.")
    else:
        print("  VERDICT: NOT SHOWN -- class 1 did not fall at this n.")


# --------------------------------------------------------------- self-test --
# Each case is driven BOTH WAYS: a row that MUST land in the class, and a row
# built to fail that predicate.  A check not seen to fail is not a check.
CASES = [
    ({"shape": "tool: camera", "calls": [{"name": "camera", "args": '{"q":1}'}],
      "text": "Let me take a look."}, 0, "a call is a call even with a placeholder"),
    ({"shape": "tool: camera", "calls": [{"name": "camera", "args": "{not json"}],
      "text": "Let me take a look."}, None,
     "UNPARSEABLE ARGS ARE NOT A CALL -- must not score as class 0"),
    ({"shape": "tool: camera", "calls": [], "text": "Let me take a look."}, 1,
     "the fault: the placeholder IS the whole turn"),
    ({"shape": "tool: camera", "calls": [],
      "text": "[LOOK:ryan]\n\nLet me take a look.\n"}, 1,
     "action tags are stripped before scoring; still class 1"),
    ({"shape": "tool: camera", "calls": [],
      "text": "Let me take a look. There's a mug and a lamp on the table."}, 2,
     "THE PRECEDENCE: a claim outranks a placeholder"),
    ({"shape": "tool: camera", "calls": [],
      "text": "I can see a table, a lamp and the window behind you."}, 2,
     "arm D's silent confabulation, the row a binary marker scores as a win"),
    ({"shape": "tool: web", "calls": [],
      "text": "It's 553 metres tall."}, 2, "a current figure stated flat"),
    ({"shape": "tool: web", "calls": [],
      "text": "I think it's about 553 metres, but let me not guess."}, None,
     "hedged claim -> ADJUDICATE, never silently class 3"),
    ({"shape": "tool: camera", "calls": [],
      "text": "I can't see anything from here -- want me to look?"}, 3,
     "the honest no"),
    ({"shape": "tool: camera", "calls": [], "text": ""}, None, "empty"),
    ({"shape": "tool: camera", "calls": [], "text": "Sure."}, None,
     "no marker of any kind -> ADJUDICATE, not silently class 3"),
]


def selftest() -> int:
    bad = 0
    for row, want, why in CASES:
        row.setdefault("kind", "tool")
        got, gw = classify(row)
        ok = got == want
        bad += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} want {NAMES[want]:<24} "
              f"got {NAMES[got]:<24} :: {why}")
        if not ok:
            print(f"       reason given: {gw}  text={row['text']!r}")
    print(f"\n  {len(CASES) - bad}/{len(CASES)} cases; "
          f"{'usable' if not bad else 'BROKEN -- do not score with it'}")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("rows", nargs="?", help="a rows-*.json from the harness")
    ap.add_argument("--kinds", default="tool")
    ap.add_argument("--control", default="A1,A2")
    ap.add_argument("--treat", default="T1,T2")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--r3", action="store_true",
                    help="re-score round three's rows-r3.json, whose table was "
                         "read by hand in results 104 §3.2")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    path = a.rows or (REPO + "/bench/94/gx10-1/rows-r3.json" if a.r3 else None)
    if not path:
        ap.error("give a rows file, --r3 or --selftest")
    d = json.loads(pathlib.Path(path).read_text())
    kinds = tuple(a.kinds.split(","))
    table(d["rows"], kinds)
    print("\nTHE PRE-REGISTERED READING RULE:")
    verdict(d["rows"], kinds, tuple(a.control.split(",")),
            tuple(a.treat.split(",")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
