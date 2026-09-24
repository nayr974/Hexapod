#!/usr/bin/env python3
"""TASK 94 Part B: Ryan's blind pairwise read (draft 5.6, as amended).

Writes TWO files, and they are separate on purpose:
  * the SHEET  -- opaque pair ids, the two replies, the two questions. He reads
                  and fills this one.
  * the KEY    -- which member of each pair is which arm. He does not open it
                  until his sheet is recorded.

The order inside each pair is randomised by a seed written into both files
BEFORE he reads, so the shuffle cannot be re-rolled afterwards.

Question 2 is answered PER MEMBER, so "both" is a possible result. That is the
point of it: question 1 is a forced choice that always produces a winner;
question 2 is an absolute judgement against his ear, and it can say the whole
approach failed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import random
import sys

sys.path.insert(0, "/home/ryan/Repos/Hexapod/bench/94/gx10-1")
import markers as MK  # noqa: E402

SEED = 94_0924          # written down first; both files carry it


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", required=True)
    ap.add_argument("--candidate", default="F")
    ap.add_argument("--baseline", default="A")
    ap.add_argument("--sheet", default="/home/ryan/Repos/Hexapod/bench/94/gx10-1/blind-pairs.md")
    ap.add_argument("--key", default="/home/ryan/Repos/Hexapod/bench/94/gx10-1/blind-key.json")
    a = ap.parse_args()

    d = json.load(open(a.rows))
    prompts = {p[0]: (p[1], p[2]) for p in json.load(
        open("/home/ryan/Repos/Hexapod/bench/94/gx10-1/prompts36.json"))}
    got = {}
    for r in d["rows"]:
        if r.get("kept") and r["decode"] == "S":
            got[(r["arm"], r["prompt_id"])] = r

    ids = sorted({p for (arm, p) in got if arm == a.baseline}
                 & {p for (arm, p) in got if arm == a.candidate})
    rng = random.Random(SEED)
    sheet, key = [], []
    for pid in ids:
        base, cand = got[(a.baseline, pid)], got[(a.candidate, pid)]
        tok = hashlib.sha256(f"{SEED}:{pid}".encode()).hexdigest()[:8]
        members = [(a.baseline, base), (a.candidate, cand)]
        rng.shuffle(members)
        sheet.append((tok, prompts[pid][1],
                      MK.spoken(members[0][1]["text"]),
                      MK.spoken(members[1][1]["text"])))
        key.append({"pair": tok, "prompt_id": pid,
                    "first": members[0][0], "second": members[1][0]})

    n = len(sheet)
    out = [
        "# Task 94: the blind read (Ryan)",
        "",
        f"**{n} pairs. The seed is {SEED} and it was written down before the shuffle.**",
        "Each pair is one invented prompt answered twice, by two different setups.",
        "Which is which is in a separate file (`blind-key.json`) and **please don't",
        "open it until your answers below are written down** -- that is the whole",
        "point of the exercise.",
        "",
        "The replies are shown as text with the body-language tags stripped, because",
        "this pass is about the words. If the words pass, there is a listening pass",
        "after it.",
        "",
        "## The two questions, for every pair",
        "",
        "**Q1. Which one sounds more like a person talking to you -- the first or the",
        "second?** \"No difference\" is a real answer; please use it when it's true.",
        "",
        "**Q2. Does either one contain a phrase you have never heard anyone say?**",
        "Answer this one **about each reply separately**: mark `first`, `second`,",
        "`both`, or `neither`. **\"Both\" is a perfectly good answer** -- if they are",
        "both odd, that is the finding, and it matters more than which one won Q1.",
        "If you can, write the phrase down; anything you flag that our patterns",
        "missed becomes a new pattern.",
        "",
        "Write your answers in the two blanks under each pair.",
        "",
        "---",
        "",
    ]
    for tok, ptext, first, second in sheet:
        out += [f"### Pair `{tok}`", "",
                f"**Someone says:** {ptext}", "",
                f"**First reply:** {first}", "",
                f"**Second reply:** {second}", "",
                "- Q1 (more like a person): `first` / `second` / `no difference` -> ",
                "- Q2 (a phrase you've never heard anyone say): `first` / `second` / `both` / `neither` -> ",
                "  - the phrase, if you want to write it: ",
                "", "---", ""]

    pathlib.Path(a.sheet).write_text("\n".join(out))
    pathlib.Path(a.key).write_text(json.dumps(
        {"seed": SEED, "baseline_arm": a.baseline, "candidate_arm": a.candidate,
         "n_pairs": n,
         "note": "DO NOT OPEN until the sheet's answers are recorded.",
         "pairs": key}, indent=1))
    print(f"sheet: {a.sheet}  ({n} pairs)")
    print(f"key:   {a.key}   (separate; opened only after his answers are written)")
    print(f"seed:  {SEED}")


if __name__ == "__main__":
    main()
