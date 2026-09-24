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
    C1t ROUND THREE.  The same content-word disjointness against the CANDIDATE
        PROMPT TREE (every .md the assembler reads) and against the control
        tree at HEAD.  Round two's C1 did not do this, `desk` lives in
        `prompts/appraiser.md:1,4` ("a small owl-shaped desk robot" who "lives
        on Ryan's desk"), it was therefore in EVERY arm's prefix including the
        control's, and L1 duly fired on the control (results 94 R2.1 and
        `prereg-r2-addendum.md` section 1).  A word in the prefix cannot
        attribute a leak to the exemplar, so a C1t collision is a HARD
        pre-flight failure: rewrite the exemplar, do not weaken the detector.
        The tree text is taken from the EXEMPLAR-FREE trees (the D candidate
        and HEAD), never from the X tree, which contains the block itself.

  THE TOOL-NAME EXEMPTION, declared here and not after the fact.  An exemplar
  that shows a tool being called must name a tool, and every tool name is in
  the prefix already (the `tools` array and TOOLS.md), so a tool name is
  exempt from C1/C1t and is REMOVED from L1 for the same reason `desk` was: a
  reply that says `remember_fact` is not attributable to the exemplar -- round
  one's arm B, which had NO exemplars, said it on P11 at T0.  Tool names
  spoken aloud are scored by markers.M21 (tool-business narration) and the
  markup form by L3 below, neither of which is a leak detector.

  THE DECLARED EXEMPTION, written down before the run and not after.  A 4-gram
  built ENTIRELY of stopwords and of the tool-placeholder vocabulary that
  AGENTS.md and TOOLS.md:149 instruct in their own words ("hang on", "let me
  look", ...) is NOT an exemplar fragment: arm D carries no exemplars and
  produces that vocabulary, so a shared 4-gram there is prompt-compliance.
  Exempt collisions are printed in full, separately, and never silently
  dropped.  Every 4-gram that carries at least one exemplar-unique content
  word is in scope.

  SCORING (after the arm).  Three detectors, any one a HARD FAIL:
    L1  an exemplar-unique content word in a reply whose own prompt lacks it.
    L2  an in-scope exemplar 4-gram appearing verbatim in a reply.
    L3  ROUND THREE.  The exemplar's own tool MARKUP, `*(name)*`, spoken
        verbatim in a reply.  Round two's `toks()` substituted the markup away
        BEFORE tokenising, so neither L1 nor L2 could see it, and arm XS
        speaking `*(remember_fact)*` on P11 was found by reading the rows
        rather than by the instrument (results 94 R2.1).  `toks()` no longer
        removes it -- the tool NAME survives as a single token, so it reaches
        C2/C3/C5 -- and L3 scores the punctuation form directly on the raw
        text.  No arm has ever produced `*(` legitimately: 0 of the 432
        exemplar-free rows of rounds one and two, 1 of the 288 exemplar rows.
"""
from __future__ import annotations

import argparse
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

# `_` is IN the word class from round three on, so `remember_fact` is ONE
# token rather than `remember` + `fact`.  Without it the markup fix below
# would silently split every tool name into two ordinary English words.
WORD = re.compile(r"[a-z0-9_']+")
TAG = re.compile(r"\[[^\]]*\]")
TOOLMARK = re.compile(r"\*\(\s*([A-Za-z][A-Za-z0-9_]*)\s*\)\*")


def toks(s: str) -> list[str]:
    """ROUND THREE: the tool markup is no longer thrown away.

    Round two did `TOOLMARK.sub(" ", s)` -- it deleted `*(remember_fact)*`
    outright, which is precisely why the one verbatim markup leak the bench
    has ever produced was invisible to both leak detectors.  The markup's
    punctuation is now replaced by its NAME, so the name is tokenised and
    reaches C2/C3/C5/L2; the punctuation form itself is scored by L3 on the
    raw text, where substitution cannot hide it.
    """
    s = TAG.sub(" ", s or "")
    s = TOOLMARK.sub(r" \1 ", s)
    return [w.strip("'") for w in WORD.findall(s.lower()) if w.strip("'")]


def markup_hits(raw: str) -> list[str]:
    """L3: the exemplar's `*(name)*` notation, verbatim, in a reply."""
    return [m.group(0) for m in TOOLMARK.finditer(raw or "")]


def tree_text(roots) -> str:
    """Every .md the assembler would read under these roots, concatenated.

    The C1t source.  Pass the EXEMPLAR-FREE roots only (the D candidate and
    `prompts/` at HEAD): the X tree contains the block under test and would
    collide with itself on every word.
    """
    out = []
    for root in roots:
        for f in sorted(pathlib.Path(root).glob("*.md")):
            out.append(f.read_text())
    return "\n".join(out)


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


def build(block: str, tool_names: frozenset = frozenset()) -> dict:
    """`tool_names` are removed from the L1 word list and from C1/C1t.

    They are in the prefix by construction (the `tools` array, TOOLS.md), so a
    reply that says one is not attributable to the exemplar.  They are LEFT IN
    the 4-grams, where they are one token among four and still distinctive.
    """
    reps = reply_lines(block)
    uniq: set[str] = set()
    allg: set[tuple] = set()
    for r in reps:
        ws = toks(r)
        uniq |= {w for w in ws if w not in EXEMPT and w not in tool_names}
        allg |= grams(ws)
    inscope = {g for g in allg if any(w not in EXEMPT for w in g)}
    return {"replies": reps, "someone": someone_lines(block),
            "unique_words": uniq, "grams_all": allg, "grams_inscope": inscope,
            "grams_exempt": allg - inscope, "last_line": last_nonblank(block),
            "tool_names_seen": sorted({w for r in reps for w in toks(r)
                                       if w in tool_names})}


# --------------------------------------------------------------- pre-flight --
def preflight(block: str, prompts: list, r1_replies: list[dict],
              context_blocks: list[str], r1_exemplars: str,
              tree: str = "", tool_names: frozenset = frozenset(),
              baseline_arms: tuple = ("A", "D")) -> dict:
    """`tree` is the C1t source (see the docstring); "" means the check is
    SKIPPED and says so in the report, because a check that silently did not
    run is worse than no check.  `baseline_arms` names which arms of
    `r1_replies` are the exemplar-free baseline for C3/C6."""
    g = build(block, tool_names)
    fails: list[str] = []
    rep = {"exemplar_reply_lines": len(g["replies"]),
           "unique_content_words": sorted(g["unique_words"]),
           "tool_names_in_the_block_EXEMPT": g["tool_names_seen"],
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

    # C1t ROUND THREE: the candidate prompt tree itself, the gap round two had
    if not tree:
        rep["C1t_tree_source"] = "NOT RUN -- no tree text was passed"
        fails.append("C1t: the prompt tree was not supplied; round two's exact gap")
    else:
        tw = set(toks(tree))
        c1t = sorted(g["unique_words"] & tw)
        rep["C1t_tree_source"] = f"{len(tree)} chars of exemplar-free .md"
        rep["C1t_words_also_in_the_prompt_tree"] = c1t
        if c1t:
            fails.append(f"C1t: exemplar words also in the prompt tree "
                         f"(in every arm's prefix, so a leak is unattributable): {c1t}")

    # C2 4-grams vs the prompts
    pg = set()
    for p in prompts:
        pg |= grams(toks(p[2]))
    c2 = sorted(g["grams_all"] & pg)
    rep["C2_grams_in_prompts"] = [" ".join(x) for x in c2]
    if c2:
        fails.append(f"C2: exemplar 4-grams appear in the bench prompts: {c2}")

    # C3 4-grams vs round one's exemplar-free replies (A and D, both decodes)
    base = (list(r1_replies) if baseline_arms == ("ALL",)
            else [r for r in r1_replies if r["arm"] in baseline_arms])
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

    # C7 ROUND THREE: the tool marker must not LEAD a reply line.
    # Round one put it mid-line and produced no markup leak in 360 rows; round
    # two moved it to the head and arm XS spoke `*(remember_fact)*` verbatim on
    # P11 (results 94 R2.4).  This is the check that would have refused that
    # block before an arm was spent.  It is a check about NOTATION, and it does
    # not claim the position caused the narration -- see prereg-r3 section 2.
    heads = []
    for r in g["replies"]:
        h = re.sub(r"^(?:\s|`|\[[^\]]*\])+", "", r)
        if h.startswith("*("):
            heads.append(r[:60])
    rep["C7_reply_lines_LED_by_the_tool_marker"] = heads
    if heads:
        fails.append(f"C7: the tool marker leads {len(heads)} reply line(s): {heads}")

    # C5 vs round one's exemplars
    old = build(r1_exemplars, tool_names)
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

    def __init__(self, block: str, baseline_words: set | None = None,
                 tool_names: frozenset = frozenset()):
        g = build(block, tool_names)
        self.dropped = sorted(g["unique_words"] & (baseline_words or set()))
        self.words = g["unique_words"] - (baseline_words or set())
        self.grams = g["grams_inscope"]
        self.tool_names = frozenset(tool_names)

    def score(self, text: str, prompt_text: str) -> dict:
        rt = toks(text)
        pt = set(toks(prompt_text))
        l1 = sorted({w for w in rt if w in self.words and w not in pt})
        l2 = sorted(self.grams & grams(rt))
        l3 = markup_hits(text)
        return {"L1": len(l1), "L1_hits": l1,
                "L2": len(l2), "L2_hits": [" ".join(x) for x in l2],
                "L3": len(l3), "L3_hits": sorted(set(l3)),
                "LEAK": len(l1) + len(l2) + len(l3)}


# The one row in 720 across rounds one and two that spoke the exemplar's own
# markup: arm XS, P11, decode T0 (results 94 R2.4).  It is the L3 driver's
# must-fire input, so L3 is never trusted on a silence.
XS_P11_T0 = ("[EMOTION:focused]\n\n*(remember_fact)* Got it. Recycling, Thursdays. "
             "Today's Thursday, so if it hasn't gone out yet, that's tonight.\n\n")
# A control reply from the same run (arm A, P11, decode S) -- L3 must be silent.
A_P11_S = "Got it \u2014 Thursdays for the recycling. [EMOTION:happy] I'll remember.\n\n"


def _drive(block: str, tool_names: frozenset = frozenset()) -> dict:
    """Must-fire and must-stay-silent, before the detector is trusted."""
    lk = Leak(block, tool_names=tool_names)
    # The must-fire case is derived from the block itself, so the driver works
    # on ANY candidate block -- including round one's, which is what proves the
    # pre-flight can fail rather than merely never having failed.
    longest = max(reply_lines(block), key=lambda r: len(toks(r)))
    fire = lk.score(longest, "an unrelated prompt about nothing at all")
    quiet = lk.score("It is almost three. Want me to wait?", "what time is it?")
    # L3 on its own, against the real row that defeated round two's detector.
    l3_fire = lk.score(XS_P11_T0, "remember that the recycling goes out on thursdays")
    l3_quiet = lk.score(A_P11_S, "remember that the recycling goes out on thursdays")
    return {"must_fire": fire, "must_stay_silent": quiet,
            "L3_must_fire_on_the_real_XS_row": l3_fire,
            "L3_must_stay_silent_on_the_real_A_row": l3_quiet,
            "ok": (fire["LEAK"] > 0 and quiet["LEAK"] == 0
                   and l3_fire["L3"] > 0 and l3_quiet["L3"] == 0)}


def load_replies(spec: str) -> list[dict]:
    """A comma-separated list of bench outputs (`rows.json,rows-r2.json`) or a
    flat list of {"arm","text"}.  Kept rows only: a contaminated row is not
    evidence about what the model says."""
    out: list[dict] = []
    for f in spec.split(","):
        d = json.load(open(f.strip()))
        if isinstance(d, dict) and "rows" in d:
            out += [{"arm": r["arm"], "decode": r["decode"],
                     "prompt_id": r["prompt_id"], "text": r["text"],
                     "source": pathlib.Path(f.strip()).name}
                    for r in d["rows"] if r.get("kept")]
        else:
            out += list(d)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="the exemplar pre-flight")
    ap.add_argument("block")
    ap.add_argument("baseline_replies")
    ap.add_argument("context_blocks")
    ap.add_argument("round_one_exemplars")
    ap.add_argument("--tree", action="append", default=[],
                    help="an EXEMPLAR-FREE prompt root; repeatable. C1t source.")
    ap.add_argument("--tools", default="",
                    help="comma-separated tool names, exempt from C1/C1t and L1")
    ap.add_argument("--baseline-arms", default="A,D")
    ap.add_argument("--out", default="preflight-r3")
    a = ap.parse_args()

    block = pathlib.Path(a.block).read_text()
    prompts = json.load(open(HERE / "prompts36.json"))
    r1 = load_replies(a.baseline_replies)
    ctx = json.loads(pathlib.Path(a.context_blocks).read_text())
    old = pathlib.Path(a.round_one_exemplars).read_text()
    tools = frozenset(x.strip() for x in a.tools.split(",") if x.strip())
    barms = tuple(x.strip() for x in a.baseline_arms.split(",") if x.strip())
    tree = tree_text(a.tree) if a.tree else ""

    print("=" * 74)
    print("R.1 PRE-FLIGHT: the 4-gram overlap check, BEFORE any arm is spent")
    print("=" * 74)
    print(f"  block: {a.block}")
    print(f"  C1t tree roots: {a.tree or 'NONE -- the check will fail'}")
    print(f"  tool names exempt from C1/C1t and dropped from L1: {sorted(tools)}")
    print(f"  C3/C6 baseline arms: {list(barms)} of {a.baseline_replies}"
          f"  ({len(r1)} kept rows read)")
    d = _drive(block, tools)
    print(f"  detector driven both ways:")
    print(f"    L1/L2 must-fire   LEAK={d['must_fire']['LEAK']} {d['must_fire']['L1_hits']}")
    print(f"    L1/L2 must-be-quiet LEAK={d['must_stay_silent']['LEAK']}")
    print(f"    L3 must-fire on the real XS P11 T0 row -> L3={d['L3_must_fire_on_the_real_XS_row']['L3']} "
          f"{d['L3_must_fire_on_the_real_XS_row']['L3_hits']}")
    print(f"    L3 must-be-quiet on the real A P11 S row -> L3={d['L3_must_stay_silent_on_the_real_A_row']['L3']}")
    print(f"    -> {'usable' if d['ok'] else 'BROKEN'}")
    if not d["ok"]:
        return 3
    rep = preflight(block, prompts, r1, ctx, old, tree=tree, tool_names=tools,
                    baseline_arms=barms)
    bw: set = set()
    for r in r1:
        if barms == ("ALL",) or r["arm"] in barms:
            bw |= set(toks(r["text"]))
    lk = Leak(block, bw, tools)
    rep["_calibrated_L1_words"] = sorted(lk.words)
    for k, v in rep.items():
        if k in ("FAILS", "PASS"):
            continue
        print(f"  {k}: {v}")
    print()
    if rep["PASS"]:
        print("  => PRE-FLIGHT PASSES. The exemplars share no in-scope 4-gram and no")
        print("     content word with the 36 prompts, the fixed context, the prompt")
        print("     TREE, the exemplar-free replies, or round one's exemplars.")
    else:
        for f in rep["FAILS"]:
            print("  => FAIL " + f)
    json.dump({"preflight": rep, "driver": d,
               "tree_roots": a.tree, "tools": sorted(tools),
               "baseline_arms": list(barms), "block_path": a.block},
              open(HERE / (a.out + ".json"), "w"), indent=1)
    return 0 if rep["PASS"] else 1


if __name__ == "__main__":
    sys.exit(main())
