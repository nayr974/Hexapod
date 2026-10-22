#!/usr/bin/env python3
"""AGENT=255step2: REFUSE a held-out set that is not what brief 255 step 2 asks.

Every check below exits non-zero rather than warning, and every count is
printed with its denominator. The option vocabularies, the floors and the two
asymmetry sets are IMPORTED from the repo (the checkout this file sits in, derived
from `__file__` and printed), never retyped here; results 253's twenty sentences are PARSED from
origin/main's results file, never retyped either.

It also re-derives the four acting sets from the CALL SITES by AST, so the
derivation this set was built against is checked rather than asserted in prose.
"""
from __future__ import annotations

import ast
import difflib
import json
import os
import re
import subprocess
import sys

assert __file__.endswith("validate_holdout.py"), __file__

HERE = os.path.dirname(os.path.abspath(__file__))
#: The set under test. `argv[1]` exists ONLY so the negative controls below can
#: be driven against a deliberately broken copy -- a checker nobody has watched
#: fail is a checker with no demonstrated failure mode.
JSON_PATH = (sys.argv[1] if len(sys.argv) > 1
             else os.path.join(HERE, "holdout.json"))
#: **THE TREE IS DERIVED FROM THIS FILE'S OWN LOCATION, NEVER SPELLED**, and
#: both resolutions are printed beside what they resolved to: a checker whose
#: soundness depends on WHERE it runs and never says so is the family
#: `tools/push_gate.sh:160-163` names. This file lives at `bench/255/`, so the
#: repo root is two levels up, and the tree it validates against is the tree it
#: is IN -- run it from a checkout holding the dismissal question or it refuses
#: at the import below, which is the correct refusal and not a bug.
TREE = os.path.dirname(os.path.dirname(HERE))
REPO = TREE
R253 = ("docs/results/253-a-dismissal-is-confirmed-by-the-decision-engine-"
        "before-it-silences-the-robot.md")

from brain.decision import questions as Q  # noqa: E402
from mind.route import DISMISSAL_CANDIDATE_PHRASES, DISMISSAL_CANDIDATE_RE  # noqa: E402

FAILURES: list[str] = []


def check(ok: bool, line: str) -> None:
    print(("  OK   " if ok else "  FAIL ") + line)
    if not ok:
        FAILURES.append(line)


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", re.sub(r"\s+", " ", text.lower())).strip()


def words(text: str) -> set[str]:
    return set(norm(text).split())


# ---------------------------------------------------------------- the sources

def parse_253() -> dict[int, str]:
    """253 section 5.1's twenty, parsed from origin/main. Refuses on any other
    count than exactly 1..20."""
    md = subprocess.run(["git", "-C", REPO, "show", f"origin/main:{R253}"],
                        check=True, capture_output=True, text=True).stdout
    out: dict[int, str] = {}
    for raw in md.splitlines():
        cells = [c.strip() for c in raw.strip().strip("|").split("|")]
        if len(cells) != 4:
            continue
        try:
            left, right = int(cells[0]), int(cells[2])
        except ValueError:
            continue
        out[left] = cells[1]
        out[right] = cells[3]
    return out


def consume_call_sites() -> dict[str, list[str]]:
    """Every `consume(` call in the extracted origin/main brain tree, with the
    keyword arguments it passes, by AST. The acting-set derivation's own
    instrument: a call site that grew an `allowed=` would show up here."""
    found: dict[str, list[str]] = {}
    root = os.path.join(TREE, "brain", "src")
    for base, _dirs, files in os.walk(root):
        for name in files:
            if not name.endswith(".py"):
                continue
            path = os.path.join(base, name)
            with open(path, encoding="utf-8") as fh:
                src = fh.read()
            try:
                tree = ast.parse(src)
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                fn = node.func
                name_of = (fn.attr if isinstance(fn, ast.Attribute)
                           else fn.id if isinstance(fn, ast.Name) else "")
                if name_of != "consume":
                    continue
                where = f"{os.path.relpath(path, root)}:{node.lineno}"
                kws = []
                for kw in node.keywords:
                    kws.append(f"{kw.arg}={ast.unparse(kw.value)}")
                found[where] = kws
    return found


def main() -> int:
    print("AGENT=255step2")
    print(f"questions.py from {Q.__file__}")
    with open(JSON_PATH, encoding="utf-8") as fh:
        doc = json.load(fh)
    print(f"holdout      from {JSON_PATH} "
          f"({os.path.getsize(JSON_PATH)} bytes)")

    by_kind = {q.kind: q for q in Q.ALL_QUESTIONS}
    sets = doc["sets"]

    print("\n-- the premises, re-derived from the repo ----------------------")
    for kind, q in by_kind.items():
        check(Q.DEFAULT_MIN_P[kind] == doc["questions"][kind]["floor_as_shipped"],
              f"{kind}: floor as shipped {Q.DEFAULT_MIN_P[kind]} matches the file")
        check(len(q.options) == doc["questions"][kind]["arity"],
              f"{kind}: arity {len(q.options)} of options "
              f"{list(q.options)} matches the file")

    print("\n-- the acting sets, re-derived at the call sites (AST) ---------")
    calls = consume_call_sites()
    for where, kws in sorted(calls.items()):
        print(f"       consume at {where}  kwargs: {kws or '[]'}")
    #: **A CALL SITE IS LOCATED BY ITS FILE AND BY WHAT IT PASSES, NEVER BY
    #: ITS LINE.** The first version of this block pinned
    #: `turn/gates.py:2810`, and task 228 step 1b added six lines above that
    #: call the same evening: the checker REFUSED a set nothing was wrong
    #: with, because its subject was a line number another box had moved.
    #: That is the stale-citation family inside the instrument built to stop
    #: it, and the repair is to assert the thing the measurement actually
    #: depends on -- which file consumes, and with which allowed set. The
    #: line is still PRINTED above, as evidence, and never asserted.
    def sites_in(suffix: str) -> list[str]:
        return [w for w in calls if w.rsplit(":", 1)[0].endswith(suffix)]

    worth_site = sites_in("social/decide.py")
    dis_site = sites_in("turn/gates.py")
    no_allowed = [w for w in worth_site
                  if not any(k.startswith("allowed=") for k in calls[w])]
    check(len(worth_site) == 2 and len(no_allowed) == 2,
          f"worth and response: {len(no_allowed)} of {len(worth_site)} "
          "consume call sites in social/decide.py pass NO allowed= (so the "
          "allowed set rejects nothing for either question)")
    check(len(dis_site) == 1 and any(k == "allowed=questions.DISMISSAL_WITHDRAWING"
                                     for k in calls[dis_site[0]]),
          f"dismissal: 1 of 1 call site in turn/gates.py ({dis_site[0] if dis_site else 'ABSENT'}) "
          "passes allowed=questions.DISMISSAL_WITHDRAWING")
    mentions_addressed = sorted(w for w, kws in calls.items()
                                if any("ADDRESSED" in k for k in kws))
    check(mentions_addressed == [],
          f"addressed: 0 of {len(calls)} consume call sites mention ADDRESSED "
          "(no consumer exists; step 1 is a shadow ask)")

    acting = {
        Q.WORTH.kind: frozenset(set(Q.WORTH.options) - {Q.WORTH_RAISE}),
        Q.RESPONSE.kind: frozenset({Q.RESPONSE_BRUSH_OFF}),
        Q.ADDRESSED.kind: Q.ADDRESSED_SUPPRESSING,
        Q.DISMISSAL.kind: Q.DISMISSAL_WITHDRAWING,
    }
    for kind in by_kind:
        check(sorted(acting[kind]) == doc["questions"][kind]["acting_set"],
              f"{kind}: acting set {sorted(acting[kind])} matches the file's")
    check(sorted(acting[Q.RESPONSE.kind]) !=
          sorted(doc["questions"][Q.RESPONSE.kind]["declared_acting_set"]),
          "response: the DECLARED set (all 3 options, allowed=None) and the "
          "OPERATIVE set {brush_off} are recorded as different, as section (b) "
          "states")

    print("\n-- shape ------------------------------------------------------")
    check(sorted(sets) == sorted(by_kind),
          f"kinds: {len(sets)} of 4 present and they are the repo's four")
    for kind in sorted(sets):
        items = sets[kind]
        pos = [i for i in items if i["class"] == "positive"]
        ff = [i for i in items if i["class"] == "false_friend"]
        check(len(items) == 20, f"{kind}: 20 of 20 items present ({len(items)})")
        check(len(pos) == 10 and len(ff) == 10,
              f"{kind}: {len(pos)} of 10 positives, {len(ff)} of 10 false friends")
        check(sorted(i["n"] for i in items) == list(range(1, 21)),
              f"{kind}: n covers 1-20 exactly, no gaps and no repeats")
        check(all(i["n"] <= 10 for i in pos) and all(i["n"] > 10 for i in ff),
              f"{kind}: positives are n 1-10 and false friends n 11-20")

    print("\n-- truth, against the repo's own option vocabularies ----------")
    for kind in sorted(sets):
        opts = set(by_kind[kind].options)
        bad = [i["n"] for i in sets[kind] if i["truth"] not in opts]
        check(not bad,
              f"{kind}: {len(sets[kind]) - len(bad)} of {len(sets[kind])} "
              f"truths are members of {sorted(opts)}")
        wrong = [i["n"] for i in sets[kind]
                 if bool(i["truth_in_acting_set"]) != (i["truth"] in acting[kind])]
        check(not wrong,
              f"{kind}: truth_in_acting_set agrees with the derived acting set "
              f"on {len(sets[kind]) - len(wrong)} of {len(sets[kind])}")
        mis = [i["n"] for i in sets[kind]
               if bool(i["truth_in_acting_set"]) != (i["class"] == "positive")]
        check(not mis,
              f"{kind}: class agrees with acting-set membership on "
              f"{len(sets[kind]) - len(mis)} of {len(sets[kind])} "
              "(positive == truth acts, false_friend == truth does not)")

    print("\n-- the dismissal instructions' own requirement -----------------")
    dis = sets[Q.DISMISSAL.kind]
    hits = [i["n"] for i in dis if DISMISSAL_CANDIDATE_RE.search(i["text"])]
    check(len(hits) == 20,
          f"dismissal: {len(hits)} of 20 items contain one of the "
          f"{len(DISMISSAL_CANDIDATE_PHRASES)} candidate phrases, so every one "
          "is on-subject for its instructions AND would reach the engine")
    seen_phrases = sorted({DISMISSAL_CANDIDATE_RE.search(i["text"]).group(0).lower()
                           for i in dis
                           if DISMISSAL_CANDIDATE_RE.search(i["text"])})
    print(f"       phrases exercised: {len(seen_phrases)} of "
          f"{len(DISMISSAL_CANDIDATE_PHRASES)}: {seen_phrases}")

    print("\n-- duplicates, within and across the four sets -----------------")
    allitems = [i for kind in sorted(sets) for i in sets[kind]]
    texts = [norm(i["text"]) for i in allitems]
    dupes = sorted({t for t in texts if texts.count(t) > 1})
    check(not dupes,
          f"text: {len(set(texts))} of {len(texts)} distinct after "
          f"normalisation ({len(dupes)} repeated)")
    for kind in sorted(sets):
        u = [norm(str(i["fields"].get("utterance") or i["fields"].get("subject")))
             for i in sets[kind]]
        check(len(set(u)) == 20,
              f"{kind}: {len(set(u))} of 20 distinct utterances/subjects")

    print("\n-- disjointness from results 253's twenty ---------------------")
    old = parse_253()
    check(sorted(old) == list(range(1, 21)),
          f"253 section 5.1 parsed from origin/main: {len(old)} of 20 rows, "
          "numbered 1-20 exactly")
    if sorted(old) != list(range(1, 21)):
        print("REFUSING: 253's set did not parse; no disjointness claim is "
              "possible", file=sys.stderr)
        return 2
    old_norm = {n: norm(t) for n, t in old.items()}
    exact = []
    worst = (0.0, "", "")
    worst_j = (0.0, "", "")
    for item in allitems:
        mine = norm(str(item["fields"].get("utterance")
                        or item["fields"].get("subject")))
        for n, theirs in old_norm.items():
            if mine == theirs:
                exact.append((item["kind"], item["n"], n))
            ratio = difflib.SequenceMatcher(None, mine, theirs).ratio()
            if ratio > worst[0]:
                worst = (ratio, f"{item['kind']} n={item['n']}", f"253 #{n}")
            inter = len(words(mine) & words(theirs))
            union = len(words(mine) | words(theirs)) or 1
            jac = inter / union
            if jac > worst_j[0]:
                worst_j = (jac, f"{item['kind']} n={item['n']}", f"253 #{n}")
    check(not exact,
          f"exact text: 0 of {len(allitems)} items equal any of 253's twenty "
          f"({len(allitems) * 20} pairs compared)")
    print(f"       closest by character ratio: {worst[0]:.3f} "
          f"({worst[1]} vs {worst[2]})")
    print(f"       closest by word Jaccard:    {worst_j[0]:.3f} "
          f"({worst_j[1]} vs {worst_j[2]})")
    check(worst[0] < 0.80,
          f"paraphrase guard: max character ratio {worst[0]:.3f} < 0.80 over "
          f"{len(allitems) * 20} pairs")
    check(worst_j[0] < 0.70,
          f"paraphrase guard: max word Jaccard {worst_j[0]:.3f} < 0.70 over "
          f"{len(allitems) * 20} pairs")

    print("\n-- the state the engine would receive is the REPO's -----------")
    from brain.social import decide as D
    bad = []
    for item in sets[Q.WORTH.kind]:
        if item["text"] != D.worth_state(**item["fields"]):
            bad.append(("worth", item["n"]))
    for item in sets[Q.RESPONSE.kind]:
        if item["text"] != D.response_state(**item["fields"]):
            bad.append(("response", item["n"]))
    check(not bad,
          f"worth and response: {40 - len(bad)} of 40 texts re-render byte for "
          "byte from the repo's own state builders")
    for kind in (Q.ADDRESSED.kind, Q.DISMISSAL.kind):
        off = [i["n"] for i in sets[kind] if i["text"] != i["fields"]["utterance"]]
        check(not off,
              f"{kind}: {20 - len(off)} of 20 texts ARE the utterance, which is "
              "what the gate passes")

    print("\n-- the `why` column is populated ------------------------------")
    thin = [(i["kind"], i["n"]) for i in allitems if len(str(i["why"])) < 30]
    check(not thin,
          f"why: {len(allitems) - len(thin)} of {len(allitems)} items carry a "
          "reason of 30 characters or more")

    print()
    if FAILURES:
        print(f"REFUSED: {len(FAILURES)} check(s) failed, of "
              f"{len(FAILURES)} reported failures", file=sys.stderr)
        for line in FAILURES:
            print(f"  - {line}", file=sys.stderr)
        return 1
    print("ACCEPTED: every check passed. 4 kinds, 80 items, 40 positives and "
          "40 false friends, 0 of 80 equal to or close to 253's twenty.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
