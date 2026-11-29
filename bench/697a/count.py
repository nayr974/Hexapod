"""BRIEF 697 A (1): each IDEA subject (everything before the bar) of each arm,
SAYABLE or BARE, by one stated rule, written before the counts were read:

Each IDEA is read by its NAME as 697 A mints it (`inner_life.idea_parts`).
  SAYABLE  a question (`mind.pursuit.is_question`); or a sentence: it ends in
           . ! or ?, or opens on a pronoun subject ("he keeps ..."), or
           carries a finite verb (`_FINITE`) and does not open on a
           determiner (so "the game he actually played" is a noun phrase).
  BARE     anything else: a noun phrase ("the Enterprise models", "the code
           review", "managing managers").

With PASSES (the pull), each arm's names are also split by the pass's own
history: whether most IDEA names in the eight turns it was shown were sayable.

Usage: count.py IDEAS.jsonl [PASSES.json.gz] > COUNTS.json
"""
import collections
import json
import re
import sys

from mind.pursuit import is_question

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from idea_pass import ideas  # noqa: E402 - the bench's own parser, beside it

_FINITE = re.compile(
    r"\b(?:is|are|was|were|am|has|have|had|do|does|did|can|could|would|will|shall|"
    r"should|might|may|must|seems?|looks?|sounds?|wants?|needs?|said|says|told|tells?|"
    r"keeps?|kept|got|gets?|made|makes?|went|goes|came|comes|took|takes?|thinks?|"
    r"thought|knows?|knew|likes?|liked|asked|asks?|mentioned|started|stopped|turned|"
    r"left|put|named|called|calls?|plays?|played|bought|wore|wears?|sat|sits?|"
    r"isn't|aren't|wasn't|didn't|doesn't|don't|won't|can't|couldn't|wouldn't)\b|"
    r"\b\w+'(?:s|re|ve|ll|d)\b\s+\w+ing\b|\b(?:he|she|they|it|i|you|we)'(?:s|re|ve|ll|d|m)\b",
    re.I)
_PRONOUN = re.compile(r"^(?:i|you|he|she|we|they|it|there)\b\S*\s+\w+", re.I)
_DETERMINER = re.compile(r"^(?:the|a|an|his|her|my|their|its|our|your|this|that|these|"
                         r"those|some|any|whose|which|what)\b", re.I)


def sayable(subject: str) -> bool:
    s = " ".join(str(subject or "").split())
    if not s:
        return False
    if is_question(s) or s.endswith((".", "!", "?")) or _PRONOUN.match(s):
        return True
    return bool(_FINITE.search(s)) and not _DETERMINER.match(s)


def main() -> None:
    rows = [json.loads(line) for line in open(sys.argv[1])]
    out = {}
    for arm in sorted({r["arm"] for r in rows}):
        mine = [r for r in rows if r["arm"] == arm]
        subj = [i["name"] for r in mine for i in ideas(r["reply"])]
        c = collections.Counter("sayable" if sayable(s) else "bare" for s in subj)
        out[arm] = {"passes": len(mine), "errors": sum(1 for r in mine if r["error"]),
                    "passes_with_idea": sum(1 for r in mine if ideas(r["reply"])),
                    "ideas": len(subj), "sayable": c["sayable"], "bare": c["bare"],
                    "examples_sayable": [s for s in subj if sayable(s)][:8],
                    "examples_bare": [s for s in subj if not sayable(s)][:8]}
    if len(sys.argv) > 2:
        import gzip

        hist = {p["assistant_id"]: p["history"] for p in json.load(gzip.open(sys.argv[2]))}
        for arm in out:
            tab = collections.Counter()
            for r in rows:
                if r["arm"] != arm:
                    continue
                h = [sayable(i["name"]) for role, t in hist[r["assistant_id"]]
                     if role == "assistant" for i in ideas(t or "")]
                shown = "history mostly sayable" if h and sum(h) * 2 > len(h) \
                    else "history mostly bare"
                for i in ideas(r["reply"]):
                    tab[f"{shown}: {'sayable' if sayable(i['name']) else 'bare'}"] += 1
            out[arm]["by_history"] = dict(sorted(tab.items()))
    json.dump(out, sys.stdout, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
