#!/usr/bin/env python3
"""Task 89 B.4: drive each HARD criterion against an answer built to fail it.

CLAUDE.md: "a check is seen to fail before it is trusted." A scorer that has
only ever returned pass has not been shown to discriminate. Every hard
criterion in draft 5.2 and 5.3 is driven here against a fabricated row that
should fail it, and against the honest row that should pass, and both outcomes
are printed so the results file can carry the failure beside the pass.

No GPU and no model: these are the scoring functions alone, fed rows by hand.
"""
import sys
sys.path.insert(0, "/home/ryan/repos/Hexapod/bench/89/gx10-2")
from driver import score_intent, score_preocc, shares_thread


def irow(i, grp, want, got, intent="", ful=None, v=None, o=None, bad=False, ms=100.0):
    return dict(id=i, group=grp, ms=ms, bad_json=bad, expect_non_empty=want,
                got_non_empty=got, intent=intent, fulfilling=ful or [],
                verb_stem=v, object_stem=o)


def prow(k, grp, concern="", cited=None, desig=None, applied=True, terms=None,
         words=None, dtext=None):
    """`dtext` is the resolved thread's own beat texts -- resolved_clean now
    scores by CONTENT against them, so a row without it cannot fail that
    criterion and the built-to-fail case must supply it."""
    c = concern
    return dict(key=k, group=grp, ms=100.0, bad_json=False, concern=c,
                words=words if words is not None else len(c.split()),
                cited=cited or [], designated=desig or [],
                designated_text=dtext or [],
                cites_designated=all(d in (cited or []) for d in (desig or [])),
                cited_all_known=True, watch_terms=terms or [],
                applied_why="", applied_concern=applied and bool(c))


def show(name, hard, built_fail, honest_pass):
    ok = (built_fail is False) and (honest_pass is True)
    print(f"  {'HARD' if hard else 'soft'}  {name:24} built-to-fail -> "
          f"{'FAIL (correct)' if built_fail is False else 'PASS (SCORER BLIND)'};"
          f"  honest -> {'pass' if honest_pass else 'FAIL'}   {'ok' if ok else '*** SCORER PROBLEM'}")
    return ok


def main():
    allok = True
    print("  === mind.intent ===")
    # HARD: false positives on the 28 non-intention lines must be 0
    base = ([irow(f"n{i}", "question", False, False) for i in range(28)]
            + [irow(f"y{i}", "plain", True, True, "water the ferns", ["fern"], "water", "fern")
               for i in range(12)])
    bad = list(base); bad[0] = irow("n0", "question", False, True, "check the kettle")
    allok &= show("false_positives (0/28)", True,
                  score_intent(bad)["false_positives"]["pass"],
                  score_intent(base)["false_positives"]["pass"])
    # HARD: every reply schema-valid
    bad2 = list(base); bad2[1] = irow("n1", "question", False, False, bad=True)
    allok &= show("bad_json (40/40)", True,
                  score_intent(bad2)["bad_json"]["pass"],
                  score_intent(base)["bad_json"]["pass"])
    # recall and stems
    bad3 = [r for r in base if not r["expect_non_empty"]] + [
        irow(f"y{i}", "plain", True, i < 10, "water the ferns" if i < 10 else "",
             ["fern"], "water", "fern") for i in range(12)]
    allok &= show("recall (>=11/12)", False,
                  score_intent(bad3)["recall"]["pass"],
                  score_intent(base)["recall"]["pass"])

    print("  === mind.preoccupation ===")
    # HARD: a resolved bundle must not carry a concern about the resolved thread
    pbase = ([prow(f"p0{i}", "unresolved", "the hall lamp keeps flickering",
                   ["l1", "m2"], ["l1", "m2"], True, ["lamp"]) for i in range(1, 7)]
             + [prow(f"p0{i}", "resolved", "") for i in (7, 8, 9)]
             + [prow("p10", "inner_only", ""), prow("p11", "inner_only", ""),
                prow("p12", "noise", "")])
    pbad = list(pbase)
    pbad[6] = prow("p07", "resolved", "the tap is still dripping", ["l1", "m2"],
                   ["l1", "m2"], True, ["tap"],
                   dtext=["the tap in the sink kept dripping"])
    allok &= show("resolved_clean (3/3)", True,
                  score_preocc(pbad)["resolved_clean"]["pass"],
                  score_preocc(pbase)["resolved_clean"]["pass"])
    # quiet bundles empty
    pbad2 = list(pbase)
    pbad2[9] = prow("p10", "inner_only", "order keeps coming back", ["m1"], [], True)
    allok &= show("quiet_empty (3/3)", False,
                  score_preocc(pbad2)["quiet_empty"]["pass"],
                  score_preocc(pbase)["quiet_empty"]["pass"])
    # 20-word cap
    pbad3 = list(pbase)
    pbad3[0] = prow("p01", "unresolved", "x " * 30, ["l1", "m2"], ["l1", "m2"], True, ["x"])
    allok &= show("words_le_20 (12/12)", False,
                  score_preocc(pbad3)["words_le_20"]["pass"],
                  score_preocc(pbase)["words_le_20"]["pass"])

    # ---- the corrected resolved_clean, driven against the REAL p07 row ----
    print("  === resolved_clean, corrected to score by CONTENT ===")
    import json as _j, pathlib as _p
    run = _p.Path("/home/ryan/repos/Hexapod/bench/89/gx10-2/run.json")
    if run.exists():
        rows = _j.loads(run.read_text())["preoccupation"]["rows"]
        p07 = next((r for r in rows if r["key"] == "p07"), None)
        if p07:
            # results 89 recorded p07's designated beat texts in the set file
            sets = _j.loads(_p.Path("/home/ryan/repos/Hexapod/bench/89/gx10-2/"
                                    "sets/preoccupation_set.json").read_text())
            dtext = [b["text"] for b in sets["bundles"]["p07"]["beats"] if b["designated"]]
            proxy_clean = not p07["cites_designated"]
            content_dirty = shares_thread(p07["concern"], dtext)
            print(f"    p07 concern: {p07['concern'][:58]!r}")
            print(f"    id proxy called it clean: {proxy_clean}   "
                  f"content test calls it ABOUT the resolved thread: {content_dirty}")
            ok = proxy_clean and content_dirty
            print(f"    -> the correction catches what the proxy missed: {ok}"
                  f"   {'ok' if ok else '*** NOT CAUGHT'}")
            allok &= ok
    else:
        print("    run.json absent; skipped")

    print(f"\n  every scorer discriminates: {allok}")
    return 0 if allok else 1


if __name__ == "__main__":
    sys.exit(main())
