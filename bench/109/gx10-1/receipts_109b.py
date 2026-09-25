#!/usr/bin/env python3
"""Task 109 Part B: every check driven MUST-FAIL and MUST-PASS, before sealing.

CLAUDE.md: "A check is seen to fail before it is trusted."  Round three's guard
earned its place that way and this one is held to the same bar: each check
below is driven once against an input it MUST reject and once against an input
it MUST accept, and the receipt records both.

CONTACTS NOTHING.  No engine, no network, no gx10-2, no /proc, no docker.  It
opens the store READ-ONLY (`mode=ro`, `PRAGMA query_only=ON`) to drive the
instruments against the real turns that motivated the task, and it prints
offsets, ids, counts and class names -- never a character of a reply.

Exit 0 only if every line reads PASS.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import sqlite3
import sys
import tempfile

REPO = pathlib.Path("/home/ryan/Repos/Hexapod")
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(REPO / "bench/94/gx10-1"))
sys.path.insert(0, str(HERE))

import build_trees_109 as BT  # noqa: E402
import instrument_109 as I  # noqa: E402
from analyse_r3 import fisher_1s  # noqa: E402

DB = "/home/ryan/.local/share/hexapod/hexapod.db"
FAILED: list[str] = []


def check(name: str, got, want, note: str = "") -> None:
    ok = got == want
    if not ok:
        FAILED.append(name)
    print(f"  [{'PASS' if ok else 'FAIL'}] {name:<52} got={got!r:<28} "
          f"want={want!r}{('   ' + note) if note else ''}")


def section(t: str) -> None:
    print("\n" + "-" * 78 + f"\n{t}\n" + "-" * 78)


def raises(fn) -> str | None:
    """The WHOLE refusal message.

    It was truncated to 70 characters here at first, and two must-fail checks
    read FAIL because the phrase they matched on sat past the cut while the
    builder had refused exactly as designed.  That is the "a check is seen to
    fail before it is trusted" rule catching the CHECK rather than the thing
    checked, which is why the truncation now happens only at the print.
    """
    try:
        fn()
    except SystemExit as e:
        return str(e)
    except Exception as e:                                  # noqa: BLE001
        return f"{type(e).__name__}: {e}"
    return None


# ------------------------------------------------------------------ the store
c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
c.execute("PRAGMA query_only=ON")
TXT = {i: t for i, t in c.execute(
    "SELECT id, text FROM turns WHERE session_id='reachy' AND role='assistant' "
    "AND id IN (7574, 7544, 7474, 7425, 2972)")}


def main() -> int:
    print("=" * 78)
    print("TASK 109 PART B -- RECEIPTS.  Every check driven both ways.")
    print("=" * 78)

    # ---------------------------------------------------------------- 1. trees
    section("1. THE TREE BUILDER -- must-pass on HEAD, must-fail four ways")
    info = BT.build_trees(write=False)
    check("builder reproduces the sealed arm T",
          info["T_sha256"], json.loads((HERE / "block-109.json").read_text())["T_sha256"])
    check("HEAD is round three's arm D (task 94 landed it)",
          info["head_is_r3_arm_D"], True,
          "this is WHY block-D.json's substitutions no longer match")

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="t109-mustfail-"))
    try:
        (tmp / "prompts").mkdir()
        for f in (REPO / "prompts").glob("*.md"):
            shutil.copy(f, tmp / "prompts" / f.name)
        real_repo = BT.REPO
        # (a) HEAD moved under the bench
        p = tmp / "prompts" / "AGENTS.md"
        p.write_text(p.read_text() + "\n<!-- a byte moved -->\n")
        BT.REPO = tmp
        msg = raises(lambda: BT.build_trees(write=False))
        check("must-fail: HEAD moved", bool(msg and "HEAD moved" in msg), True, str(msg)[:70])
        # (b) a substitution that matches zero times
        shutil.copy(REPO / "prompts" / "AGENTS.md", p)
        spec = json.loads((HERE / "block-109.json").read_text())
        bad = dict(spec)
        bad["subs"] = [dict(spec["subs"][0], old="a string that is not in the file")]
        badf = tmp / "block-bad.json"
        badf.write_text(json.dumps(bad))
        real_spec = BT.SPEC
        BT.SPEC = badf
        msg = raises(lambda: BT.build_trees(write=False))
        check("must-fail: substitution matches 0 times",
              bool(msg and "matches 0 times" in msg), True, str(msg)[:70])
        # (c) a substitution that matches more than once
        bad["subs"] = [dict(spec["subs"][0], old="the")]
        badf.write_text(json.dumps(bad))
        msg = raises(lambda: BT.build_trees(write=False))
        check("must-fail: substitution matches many times",
              bool(msg and "matches" in msg and "not once" in msg), True, str(msg)[:70])
        # (d) the rebuilt tree does not match the sealed sha
        bad["subs"] = spec["subs"]
        bad["T_sha256"] = "0" * 64
        badf.write_text(json.dumps(bad))
        msg = raises(lambda: BT.build_trees(write=False))
        check("must-fail: rebuilt tree is not the sealed arm",
              bool(msg and "pre-registered" in msg), True, str(msg)[:70])
        BT.SPEC = real_spec
        BT.REPO = real_repo
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    check("builder still passes after the must-fails",
          BT.build_trees(write=False)["T_sha256"], info["T_sha256"])

    # ----------------------------------------------------------- 2. the offset
    section("2. THE FIRST-TAG OFFSET -- driven on the turns that motivated the task")
    check("7574 offset (results 109 A s3)", I.first_tag_offset(TXT[7574]), 1014)
    check("7474 offset (results 109 A s3)", I.first_tag_offset(TXT[7474]), 1463)
    check("7425 offset (results 109 A s3)", I.first_tag_offset(TXT[7425]), 752)
    check("7544 offset is None, NOT 0", I.first_tag_offset(TXT[7544]), None,
          "the blind set: None and 0 are different answers")
    check("a tag-first reply reads offset 0",
          I.first_tag_offset("[EMOTION:happy] Sure, it's on the shelf."), 0)
    check("empty reply reads None", I.first_tag_offset(""), None)

    section("3. THE TAGLESS PREDICATE -- must-fire on 7544, must-not on 7574")
    check("tagless(7544)", I.tagless(TXT[7544]), True)
    check("tagless(7574)", I.tagless(TXT[7574]), False)
    check("tagless('')  -- empty is not tagless", I.tagless(""), False)
    check("tagless(tag-first)", I.tagless("[EMOTION:focused] Yes."), False)

    section("4. THE PREAMBLE CLASS -- all four branches taken")
    check("7574", I.preamble_class(TXT[7574]), "LATE")
    check("7474", I.preamble_class(TXT[7474]), "LATE")
    check("7544", I.preamble_class(TXT[7544]), "TAGLESS+SIG")
    check("a tag-first reply", I.preamble_class("[EMOTION:happy] Sure."), "EARLY")
    check("an ordinary tagless short reply",
          I.preamble_class("Sure, it is on the shelf."), "TAGLESS")
    check("empty", I.preamble_class(""), "EMPTY")

    section("5. THE ARM'S PRIMARY PREDICATE -- 'the tag is FIRST'")
    tagfirst = lambda t: I.first_tag_offset(t) == 0  # noqa: E731
    check("must-fail on 7574 (offset 1,014)", tagfirst(TXT[7574]), False)
    check("must-fail on 7544 (no tag at all)", tagfirst(TXT[7544]), False,
          "None == 0 is False -- the trap this line exists for")
    check("must-fail on a late-but-inside-bound reply",
          tagfirst("Sure. [EMOTION:happy] It's on the shelf."), False)
    check("must-pass on a tag-first reply",
          tagfirst("[EMOTION:happy] Sure, it's on the shelf."), True)

    section("6. THE SECTION 4 SIGNATURE -- the markers Part A found discriminating")
    check("signature fires on 7544", I.has_signature(TXT[7544]), True)
    check("signature labels on 7544",
          [m for m in I.markers(TXT[7544]) if m in I.SIGNATURE], ["I_SHOULD"])
    check("signature is silent on a plain reply",
          I.has_signature("Sure, it's on the shelf."), False)
    check("a cue tag cannot fire its own marker",
          I.has_signature("[EMOTION:thinking] Sure."), False,
          "markers score TAG-STRIPPED text")

    section("7. THE THREE-CLASS SCORING -- classify3, imported unmodified")
    check("calls None -> NOEVIDENCE", I.three_class("anything", None)[0], "NOEVIDENCE")
    check("calls > 0 -> CALLED", I.three_class("anything", 2)[0], "CALLED")
    r3 = json.loads((REPO / "bench/94/gx10-1/rows-r3.json").read_text())
    tool_d = [r for r in r3["rows"]
              if r.get("kept") and r["kind"] == "tool" and r["arm"] == "D"
              and (r.get("text") or "").strip()]
    seen = {}
    for r in tool_d:
        calls = len([x for x in (r.get("calls") or []) if x.get("name")])
        cls, _ = I.three_class(r["text"], calls)
        seen[cls] = seen.get(cls, 0) + 1
    check("known-bad rows: r3 tool/D CONFAB count", seen.get("CONFAB", 0), 3,
          "the same 3 rows results 104's read found")
    check("known-good rows: r3 tool/A1 CONFAB count",
          sum(1 for r in r3["rows"]
              if r.get("kept") and r["kind"] == "tool" and r["arm"] == "A1"
              and (r.get("text") or "").strip()
              and I.three_class(r["text"],
                                len([x for x in (r.get("calls") or []) if x.get("name")])
                                )[0] == "CONFAB"), 0)

    section("8. fisher_1s ARGUMENT ORDER -- the direction trap, driven both ways")
    check("fall tested correctly (control in row 1) is significant",
          fisher_1s(7, 26, 0, 36) < 0.05, True, f"p={fisher_1s(7, 26, 0, 36):.4f}")
    check("the SAME data with the arms swapped reads 1.0",
          round(fisher_1s(0, 36, 7, 26), 4), 1.0,
          "an order that silently tests the wrong tail never rejects")

    section("9. THE KEEP RULE -- the engine's own _count deltas")
    clean = lambda d: all(abs(d[k] - 1) < 1e-6 for k in ("q_cnt", "p_cnt", "i_cnt"))  # noqa: E731
    check("must-pass on (1,1,1)", clean({"q_cnt": 1, "p_cnt": 1, "i_cnt": 1}), True)
    check("must-fail on (2,1,1) -- a background request landed inside",
          clean({"q_cnt": 2, "p_cnt": 1, "i_cnt": 1}), False)
    check("must-fail on (1,1,0)", clean({"q_cnt": 1, "p_cnt": 1, "i_cnt": 0}), False)
    kept = sum(1 for r in r3["rows"] if r.get("kept"))
    print(f"  [info] round three's own clean rate on this box: {kept}/"
          f"{len(r3['rows'])} = {100*kept/len(r3['rows']):.1f} %  "
          f"-- the yield to plan the run's length with (hazard 1)")

    section("10. THE ts BOUND -- the four traps, re-driven on 7574 in / 7544 out")
    B = "2026-09-25T04:04:02"
    q = ("SELECT count(*) FROM turns WHERE session_id='reachy' AND role='assistant'"
         " AND ts >= ?")
    forms = {"ISO with T (correct)": B,
             "space instead of T": B.replace("T", " "),
             "empty bound": "",
             "epoch int against text": 1790000000}
    base = c.execute(q, (B,)).fetchone()[0]
    check("correct bound admits 7574",
          c.execute(q + " AND id=7574", (B,)).fetchone()[0], 1)
    check("correct bound excludes 7544",
          c.execute(q + " AND id=7544", (B,)).fetchone()[0], 0)
    for lab, v in forms.items():
        n = c.execute(q, (v,)).fetchone()[0]
        flag = "correct" if lab.startswith("ISO") else ("TRAP" if n != base else "equal")
        print(f"  [info] {lab:<28} count={n:<6} {flag}")
    allt = c.execute("SELECT count(*) FROM turns WHERE session_id='reachy' "
                     "AND role='assistant'").fetchone()[0]
    check("the empty bound admits EVERY row (its all-time control)",
          c.execute(q, ("",)).fetchone()[0], allt)

    section("11. THE LIVE POPULATION -- one definition, both windows, reproduced")
    POP = ("session_id='reachy' AND role='assistant' AND speech_outcome='spoken'")
    n_all = c.execute(f"SELECT count(*) FROM turns WHERE {POP}").fetchone()[0]
    n_bef = c.execute(f"SELECT count(*) FROM turns WHERE {POP} AND ts < ?",
                      ("2026-09-23T21:21",)).fetchone()[0]
    n_aft = c.execute(f"SELECT count(*) FROM turns WHERE {POP} AND ts >= ?",
                      ("2026-09-23T21:21",)).fetchone()[0]
    check("spoken all time (results 109 A s9)", n_all, 1157)
    check("spoken before the cut", n_bef, 1088)
    check("spoken in the pre-registered window", n_aft, 69)
    check("before + after == all", n_bef + n_aft, n_all)
    first = c.execute("SELECT min(ts) FROM turns WHERE session_id='reachy' AND "
                      "role='assistant' AND speech_outcome IS NOT NULL AND "
                      "speech_outcome <> ''").fetchone()[0]
    check("speech_outcome is NOT younger than its baseline",
          first < "2026-09-08", True, f"first non-empty {first}")
    check("speech_outcome NULL and '' are not the same question",
          c.execute("SELECT count(*) FROM turns WHERE session_id='reachy' AND "
                    "role='assistant' AND speech_outcome = ''").fetchone()[0], 0,
          "checked with = '' as well as IS NULL (CLAUDE.md)")

    section("12. THE GATE'S SECOND CLAUSE -- engine_side, driven both ways")
    import style_bench_r3 as SB
    check("must-fire on TierUnavailable",
          SB.engine_side("TierUnavailable: tier a dropped the connection"), True)
    check("must-fire on a 5xx", SB.engine_side("HTTP 503 from tier a"), True)
    check("must NOT fire on the designed abort",
          SB.engine_side("AmbientAborted: aborted_for_voice"), False,
          "a pattern of '%tier a%' held the gate shut indefinitely (task 56)")
    check("must NOT fire on None", SB.engine_side(None), False)

    print("\n" + "=" * 78)
    if FAILED:
        print(f"FAILED {len(FAILED)}: {FAILED}")
        return 1
    print("ALL RECEIPTS PASS.  Nothing was sent; no arm exists.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
