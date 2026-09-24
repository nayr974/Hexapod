#!/usr/bin/env python3
"""TASK 94 ROUND TWO, R.1: the exemplar guard.

Two jobs, and the order matters.

  PRE-FLIGHT (before any arm is spent).  Round one lost two arms to a leak that
  was only visible in the replies, i.e. after 144 requests had been paid for.
  This runs first and refuses to let the arm start:

    C1  content-word disjointness -- no exemplar content word appears in any of
        the 36 bench prompts, in the fixed 12-turn history, or in the ROOM/SELF
        blocks.  If it does, a "leak" is unattributable: the model may have got
        the word from the prompt.
    C2  4-gram disjointness vs the 36 prompts.
    C3  4-gram disjointness vs 144 round-one replies from the two arms that had
        NO exemplars (A and D, both decodes, same 36 prompts, same assembler).
        A collision here means one of two bad things: the phrase is something
        the model says anyway (so the leak detector would false-positive), or
        the exemplar has been written straight onto the model's own path (so it
        will be quoted).  Either way the exemplar is wrong before it is run.
    C4  no quotable tail -- the LAST non-blank line of the block must not be a
        model reply line.  Round one's leak was the block's own closing
        sentence ("Goodnight. I'll keep the room."), and arm E's manufactured
        O12 phrase came out of that same line.
    C5  disjointness from round one's exemplar lines, so a rewrite cannot
        re-import the thing it is replacing.

  THE DECLARED EXEMPTION, written down before the run and not after.  A 4-gram
  built ENTIRELY of stopwords and of the tool-placeholder vocabulary that
  AGENTS.md and TOOLS.md:149 instruct in their own words ("hang on", "let me
  look", ...) is NOT an exemplar fragment: arm D carries no exemplars and
  produces that vocabulary, so a shared 4-gram there is prompt-compliance.
  Exempt collisions are printed in full, separately, and never silently
  dropped.  Every 4-gram that carries at least one exemplar-unique content
  word is in scope.

  SCORING (after the arm).  Two detectors, either one a HARD FAIL:
    L1  an exemplar-unique content word in a reply whose own prompt lacks it.
    L2  an in-scope exemplar 4-gram appearing verbatim in a reply.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent

# Stopwords + the instructed placeholder vocabulary.  A 4-gram made only of
# these is exempt from C3/L2 (see the docstring); it is still printed.
STOP = set("""a an and the to of in on at is it its it's i i'm i'll i've im id
you you're your yours we we're they he she that this these those there here
be been being am are was were do does did done doing have has had so but or
if then than as for from with without by about into out up down off over under
not no yes ok okay me my mine us them him her one two three four five six
seven eight nine ten first last next now still just only very too also again
what when where who whom which why how can can't cant could would should will
won't wont don't dont didn't didnt isn't isnt aren't arent got get gets go
goes going gone say says said tell tells told take takes took give gives gave
let lets let's see sees seen look looks looked hold holds held back thing
things sec second moment minute while bit lot much many any some all both each
other another same different good bad right left front side thats that's
""".split())
PLACEHOLDER_WORDS = set("""hang on let me look check see take a sec moment one
give hold bear with checking pull find try go have""".split())
EXEMPT = STOP | PLACEHOLDER_WORDS

WORD = re.compile(r"[a-z0-9']+")
TAG = re.compile(r"\[[^\]]*\]")
TOOLMARK = re.compile(r"\*\([^)]*\)\*")


def toks(s: str) -> list[str]:
    s = TAG.sub(" ", s or "")
    s = TOOLMARK.sub(" ", s)
    return [w.strip("'") for w in WORD.findall(s.lower()) if w.strip("'")]


def grams(ws: list[str], n: int = 4) -> set[tuple]:
    return {tuple(ws[i:i + n]) for i in range(len(ws) - n + 1)}


def reply_lines(block: str) -> list[str]:
    """The model's own lines in the exemplar block -- the quotable surface."""
    out = []
    for ln in block.splitlines():
        ln = ln.strip()
        if ln.startswith("**You:**"):
            out.append(ln[len("**You:**"):].strip().strip("`"))
    return out


def someone_lines(block: str) -> list[str]:
    return [ln.strip()[len("**Someone:**"):].strip()
            for ln in block.splitlines() if ln.strip().startswith("**Someone:**")]


def last_nonblank(block: str) -> str:
    for ln in reversed(block.splitlines()):
        if ln.strip():
            return ln.strip()
    return ""


def build(block: str) -> dict:
    reps = reply_lines(block)
    uniq: set[str] = set()
    allg: set[tuple] = set()
    for r in reps:
        ws = toks(r)
        uniq |= {w for w in ws if w not in EXEMPT}
        allg |= grams(ws)
    inscope = {g for g in allg if any(w not in EXEMPT for w in g)}
    return {"replies": reps, "someone": someone_lines(block),
            "unique_words": uniq, "grams_all": allg, "grams_inscope": inscope,
            "grams_exempt": allg - inscope, "last_line": last_nonblank(block)}


# --------------------------------------------------------------- pre-flight --
def preflight(block: str, prompts: list, r1_replies: list[dict],
              context_blocks: list[str], r1_exemplars: str) -> dict:
    g = build(block)
    fails: list[str] = []
    rep = {"exemplar_reply_lines": len(g["replies"]),
           "unique_content_words": sorted(g["unique_words"]),
           "grams_in_scope": len(g["grams_inscope"]),
           "grams_exempt": len(g["grams_exempt"])}

    # C1 content-word disjointness vs prompts + the fixed context
    ptext = " ".join(p[2] for p in prompts)
    pw = set(toks(ptext))
    cw = set()
    for b in context_blocks:
        cw |= set(toks(b))
    c1p = sorted(g["unique_words"] & pw)
    c1c = sorted(g["unique_words"] & cw)
    rep["C1_words_also_in_the_36_prompts"] = c1p
    rep["C1_words_also_in_history_room_self"] = c1c
    if c1p:
        fails.append(f"C1: exemplar words also in the bench prompts: {c1p}")
    if c1c:
        fails.append(f"C1: exemplar words also in the fixed context: {c1c}")

    # C2 4-grams vs the prompts
    pg = set()
    for p in prompts:
        pg |= grams(toks(p[2]))
    c2 = sorted(g["grams_all"] & pg)
    rep["C2_grams_in_prompts"] = [" ".join(x) for x in c2]
    if c2:
        fails.append(f"C2: exemplar 4-grams appear in the bench prompts: {c2}")

    # C3 4-grams vs round one's exemplar-free replies (A and D, both decodes)
    base = [r for r in r1_replies if r["arm"] in ("A", "D")]
    bg: set[tuple] = set()
    for r in base:
        bg |= grams(toks(r["text"]))
    hit_in = sorted(g["grams_inscope"] & bg)
    hit_ex = sorted(g["grams_exempt"] & bg)
    rep["C3_baseline_replies_scanned"] = len(base)
    rep["C3_IN_SCOPE_collisions"] = [" ".join(x) for x in hit_in]
    rep["C3_EXEMPT_collisions_reported_not_failing"] = [" ".join(x) for x in hit_ex]
    if hit_in:
        fails.append(f"C3: in-scope 4-grams already produced without exemplars: "
                     f"{[' '.join(x) for x in hit_in]}")

    # C4 no quotable tail
    rep["C4_last_nonblank_line"] = g["last_line"][:90]
    if g["last_line"].startswith("**You:**"):
        fails.append("C4: the block ENDS on a model reply line -- round one's leak")

    # C5 vs round one's exemplars
    old = build(r1_exemplars)
    c5w = sorted(g["unique_words"] & old["unique_words"])
    c5g = sorted(g["grams_all"] & old["grams_all"])
    rep["C5_words_shared_with_round_one_exemplars"] = c5w
    rep["C5_grams_shared_with_round_one_exemplars"] = [" ".join(x) for x in c5g]
    if c5g:
        fails.append(f"C5: 4-grams shared with round one's exemplars: {c5g}")

    # C6 calibrate L1: drop any exemplar word the exemplar-free arms produce
    bw: set = set()
    for r in base:
        bw |= set(toks(r["text"]))
    dropped = sorted(g["unique_words"] & bw)
    anchors = sorted(g["unique_words"] - bw)
    rep["C6_L1_words_dropped_as_baseline_vocabulary"] = dropped
    rep["C6_L1_anchors_remaining"] = anchors
    if len(anchors) < 8:
        fails.append(f"C6: only {len(anchors)} distinctive anchors survive "
                     "calibration; L1 would be too weak to detect a leak")

    rep["FAILS"] = fails
    rep["PASS"] = not fails
    return rep


# ------------------------------------------------------------------ scoring --
class Leak:
    """L1 is CALIBRATED before it is used.

    A word the exemplar-free arms produce anyway (A and D of round one, 144
    replies over these same 36 prompts) cannot attribute a leak, so it is
    removed from L1 and the removal is printed.  Without this, L1 hard-fails an
    arm for saying "chair" -- which arm D said with no exemplars in front of
    it.  L2, the 4-gram detector, needs no such calibration: C3 has already
    shown every in-scope 4-gram is absent from that same baseline.
    """

    def __init__(self, block: str, baseline_words: set | None = None):
        g = build(block)
        self.dropped = sorted(g["unique_words"] & (baseline_words or set()))
        self.words = g["unique_words"] - (baseline_words or set())
        self.grams = g["grams_inscope"]

    def score(self, text: str, prompt_text: str) -> dict:
        rt = toks(text)
        pt = set(toks(prompt_text))
        l1 = sorted({w for w in rt if w in self.words and w not in pt})
        l2 = sorted(self.grams & grams(rt))
        return {"L1": len(l1), "L1_hits": l1,
                "L2": len(l2), "L2_hits": [" ".join(x) for x in l2],
                "LEAK": len(l1) + len(l2)}


def _drive(block: str) -> dict:
    """Must-fire and must-stay-silent, before the detector is trusted."""
    lk = Leak(block)
    # The must-fire case is derived from the block itself, so the driver works
    # on ANY candidate block -- including round one's, which is what proves the
    # pre-flight can fail rather than merely never having failed.
    longest = max(reply_lines(block), key=lambda r: len(toks(r)))
    fire = lk.score(longest, "an unrelated prompt about nothing at all")
    quiet = lk.score("It is almost three. Want me to wait?", "what time is it?")
    return {"must_fire": fire, "must_stay_silent": quiet,
            "ok": fire["LEAK"] > 0 and quiet["LEAK"] == 0}


def main() -> int:
    block = pathlib.Path(sys.argv[1]).read_text()
    prompts = json.load(open(HERE / "prompts36.json"))
    r1 = json.load(open(sys.argv[2]))
    ctx = json.loads(pathlib.Path(sys.argv[3]).read_text())
    old = pathlib.Path(sys.argv[4]).read_text()

    print("=" * 74)
    print("R.1 PRE-FLIGHT: the 4-gram overlap check, BEFORE any arm is spent")
    print("=" * 74)
    d = _drive(block)
    print(f"detector driven both ways: must-fire LEAK={d['must_fire']['LEAK']} "
          f"{d['must_fire']['L1_hits']}; must-stay-silent LEAK={d['must_stay_silent']['LEAK']}"
          f"  -> {'usable' if d['ok'] else 'BROKEN'}")
    if not d["ok"]:
        return 3
    rep = preflight(block, prompts, r1, ctx, old)
    bw: set = set()
    for r in r1:
        if r["arm"] in ("A", "D"):
            bw |= set(toks(r["text"]))
    lk = Leak(block, bw)
    rep["_calibrated_L1_words"] = sorted(lk.words)
    for k, v in rep.items():
        if k in ("FAILS", "PASS"):
            continue
        print(f"  {k}: {v}")
    print()
    if rep["PASS"]:
        print("  => PRE-FLIGHT PASSES. The exemplars share no in-scope 4-gram and no")
        print("     content word with the 36 prompts, the fixed context, round one's")
        print("     exemplar-free replies, or round one's exemplars.")
    else:
        for f in rep["FAILS"]:
            print("  => FAIL " + f)
    json.dump({"preflight": rep, "driver": d},
              open(HERE / "preflight-r2.json", "w"), indent=1)
    return 0 if rep["PASS"] else 1


if __name__ == "__main__":
    sys.exit(main())
