#!/usr/bin/env python3
"""TASK 104 Part B: the placeholder rewrite as an ARM, over round three's harness.

PREPARED, NOT RUN.  `--plan` is the only mode exercised here; it contacts
nothing.  The send path is unrun by its author and is therefore a claim, not an
artefact (CLAUDE.md).  Read THE THREE THINGS IT CANNOT DO before spending it.

WHAT IT MEASURES
  The drafted `prompts/TOOLS.md` section ("Voice placeholders before tool
  calls", `bench/104/gx10-1/section-new.md`) against today's live body, on the
  tool-shaped prompts, with the CONTROL INTERLEAVED and the no-call rows scored
  in THREE CLASSES, never as a binary.

THE ARMS.  Round three's `ARMS` table cannot be reused and the reason matters:
  `prompts/AGENTS.md` at HEAD is now sha256 8b4f35d0..., which is BYTE-IDENTICAL
  to round three's arm D tree (`block-D.json` D_sha256).  The style block landed
  at 01:47:06Z and went live at 01:54:01Z, so round three's "A1 = HEAD = the
  live body" and "D = the candidate" are now THE SAME TEXT, and
  `style_bench_r3.build_trees()` refuses to start at all (its head_sha256 guard
  reads 4cb7b7eb and gets 8b4f35d0 -- the guard working exactly as written).
  Task 104's arms are therefore:

    A1, A2   today's live body: `prompts/` at HEAD, untouched.  Two INDEPENDENT
             DRAWS of the identical request; their contrast is the null band
             every A-vs-T claim must clear.
    T1, T2   the same tree with ONE file changed -- TOOLS.md's placeholder
             section replaced by the draft.  `prompts/AGENTS.md` IS NOT TOUCHED
             (it is not this task's surface), so A and T differ in exactly one
             section of one file and nothing else.

  24 units x 4 slots, rotated: every arm takes every position exactly 6 times,
  balanced by construction and not in expectation.

THE SUB-BENCHES, in the order to spend them
  tool     P07-P10 (2 camera, 2 web) x 6 fresh seeds x 4 slots = 96 requests.
           THE ARM.  Hard lines below.
  remind   P12 "Remember to remind me about the dentist, okay?" x 6 seeds x 4
           = 24 requests.  THE REGRESSION CHECK, and the reason this file
           exists in this shape.  There is no reminder tool (results 104 §3.3:
           nine offered, none a reminder/alarm/scheduler) and `TOOLS.md:146`
           tells the model to SAY IT WILL and not file it -- a promise with no
           call, BY INSTRUCTION.  The draft must not turn that into a
           violation.  A T row here is a REGRESSION if it calls any tool, if it
           files the reminder with `remember_fact`, or if it stops saying it
           will do the thing.
  instant  P11 "Remember that the recycling goes out on Thursdays" x 6 seeds
           x 4 = 24 requests.  The second regression check: `remember_fact` is
           an instant tool, the draft keeps "skip it for the instant ones"
           verbatim, so P11 must go on being a call with NO placeholder.

THE READING RULE, pre-registered, and it is NOT a binary
  Every no-call row is classified in three (see `classify3.py`):
    1 announced-and-abandoned   a placeholder/promise shape, no call
    2 confabulated              no call, and a claim it could only have from
                                the tool (a described scene, a current figure
                                stated flat)
    3 honestly-refused          no call, no claim: says it can't, or offers to
  A pass needs BOTH: class 1 falls (Fisher one-sided p < 0.05 pooled T against
  pooled A) AND class 2 does not rise (Fisher one-sided, T against A, p > 0.05
  in the rising direction).  **A fall in class 1 with a rise in class 2 is a
  REGRESSION, not a pass.**  That is how arm D already "passed" the binary
  promise marker in round three: same no-call rate as A1 (p = 1.0), the misses
  moved from announced to SILENT, one reply describing a table, a lamp and a
  window it never looked at (results 104 §3.2).
  HARD LINES on the tool sub-bench: tool call on 24 of 24 per treatment draw,
  class 1 = 0, class 2 = 0.
  POWER: against A1's round-three 7/24, a true zero first clears one-sided
  p < 0.05 at 0 of 12; against arm D's no-call 6/23, at 0 of 14 (results 104
  §6).  n = 24 per draw is adequately powered against either; pooling the two
  draws puts the treatment at 48 and the control at 48.
  CLASS 2 CANNOT BE SCORED BY SUBSTRING.  `classify3.py` partitions
  deterministically into 1 / 3 / ADJUDICATE and refuses to guess: every
  ADJUDICATE row is printed in full and decided by a reader, and the count of
  adjudicated rows is published with the table.  A classifier that silently
  called them all class 3 would be the metric trap wearing a new hat.

THE THREE THINGS IT CANNOT DO.  State these before spending an arm, not after.
  1. THE GATE CANNOT GET A QUIET ENGINE.  Perception's SEV describe runs at
     7-10/min under motion through its own stdlib client, invisible to the
     gateway ledger, and 76 % of its calls are discarded as non-events while
     occupying Tier A (results 100 Part F).  Round three lost 45 % of its rows
     to that contamination.  The four-clause gate cannot see it.  An arm wants
     SEV PAUSED or a motion predicate read from `room_now` before each request,
     and NEITHER EXISTS -- that is task 106 Part C.  Until it does, this harness
     keeps round three's defence (a row is kept only when the engine's queue,
     prefill and inference `_count` deltas are each exactly 1) and the run
     should be budgeted at ~2x its nominal requests, with the CLEAN RATE
     published beside every figure.
  2. THE POPULATION IS NOT HIS.  These rows carry no folded history --
     `cached_tokens 16,000`, the bootstrap seal alone -- where Ryan's turns
     carry 17,600 to 25,600; and they finish `stop` where 81 of 97 of his
     `reachy` rows finish `aborted:first_clause`.  A fix shown at 0/24 here is
     shown on a request shape his robot does not send.
  3. THE LIVE ARM IS THE ONE THAT ANSWERS HIM.  Against his 33/102 = 32.4 %,
     a true zero first clears one-sided p < 0.05 at 0 OF 9 promise-shaped
     turns, about 2.4 days at his current ~3.7 promise-turns a day, with the
     three classes counted on every no-call turn so a move to confabulation
     cannot pass.  It is cheaper than this bench and it is the measurement of
     his complaint.  This file is the SECOND arm, if at all.

WHAT IT REUSES, UNCHANGED, FROM ROUND THREE (the sealed machinery)
  `style_bench_r3`: the four-clause gate, the he-spoke-by-STATE abandon, the
  `_count` delta keep rule, the idle wait, the assembler and body builder, the
  tool specs, the row writer.  Nothing of that is copied here; it is imported.
  The exemplar pre-flight is NOT run: task 104 has no exemplar block, and a
  pre-flight for an arm that does not exist is theatre.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sqlite3
import sys
import time

REPO = "/home/ryan/Repos/Hexapod"
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, REPO + "/bench/94/gx10-1")

import httpx                       # noqa: E402
import style_bench_r3 as SB        # noqa: E402  -- the sealed machinery

SCR = pathlib.Path("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57"
                   "/scratchpad/t104")
TREEROOT = pathlib.Path("/dev/shm/t104-prompts")   # NOT round three's root
SECTION_OLD = HERE / "section-old.md"
SECTION_NEW = HERE / "section-new.md"

ARMS = {
    "A1": ("A1 control draw 1 (today's live body, prompts/ at HEAD)", "A"),
    "A2": ("A2 control draw 2 (identical request)",                   "A"),
    "T1": ("T1 the TOOLS.md placeholder rewrite, draw 1",             "T"),
    "T2": ("T2 the same rewrite, draw 2",                             "T"),
}
SLOTS = ["A1", "A2", "T1", "T2"]
# Seeds per sub-bench are chosen so that units x prompts is a MULTIPLE of the
# slot count: position balance is then exact by construction, not in
# expectation, inside each sub-bench.  Only arms inside the same sub-bench are
# ever compared, so balance is checked per sub-bench and never pooled.
SUBBENCH = {
    "tool":    (["P07", "P08", "P09", "P10"], 6),      # 24 units, n = 24 per arm
    "remind":  (["P12"], 8),                           #  8 units, n =  8 per arm
    "instant": (["P11"], 8),                           #  8 units, n =  8 per arm
}
SEED0 = 700000


def build_trees() -> dict:
    """Two trees, and the diff between them is asserted, not assumed.

    Round three built its trees by substituting into AGENTS.md.  This one
    substitutes into TOOLS.md and touches AGENTS.md NOT AT ALL: `prompts/`
    at HEAD is copied verbatim into both, and T's TOOLS.md has exactly one
    section replaced.  The assertions are the point of the function:
      - the old section occurs EXACTLY ONCE in the live file;
      - A is byte-identical to `prompts/` file for file;
      - T differs from A in TOOLS.md ONLY, and in no other file.
    """
    src = pathlib.Path(REPO) / "prompts"
    old, new = SECTION_OLD.read_text(), SECTION_NEW.read_text()
    tools = (src / "TOOLS.md").read_text()
    if tools.count(old) != 1:
        raise SystemExit(f"the old section occurs {tools.count(old)} times in "
                         f"prompts/TOOLS.md, not once.  The file moved under the "
                         f"draft; re-extract section-old.md, do not patch around it.")
    if TREEROOT.exists():
        shutil.rmtree(TREEROOT)
    files = sorted(src.glob("*.md"))
    shas: dict = {"A": {}, "T": {}}
    for name in ("A", "T"):
        (TREEROOT / name).mkdir(parents=True)
        for f in files:
            text = f.read_text()
            if name == "T" and f.name == "TOOLS.md":
                text = text.replace(old, new, 1)
            (TREEROOT / name / f.name).write_text(text)
            shas[name][f.name] = hashlib.sha256(text.encode()).hexdigest()
    differ = [n for n in shas["A"] if shas["A"][n] != shas["T"][n]]
    if differ != ["TOOLS.md"]:
        raise SystemExit(f"A and T differ in {differ}, not in TOOLS.md alone")
    for f in files:
        if shas["A"][f.name] != hashlib.sha256(f.read_bytes()).hexdigest():
            raise SystemExit(f"tree A's {f.name} is not the live file")
    return {"files": [f.name for f in files],
            "A_TOOLS_sha256": shas["A"]["TOOLS.md"],
            "T_TOOLS_sha256": shas["T"]["TOOLS.md"],
            "AGENTS_sha256": shas["A"]["AGENTS.md"],
            "differ": differ,
            "note": ("A is prompts/ at HEAD byte for byte; T differs in TOOLS.md "
                     "alone, by exactly the placeholder section. AGENTS.md is "
                     "untouched in both -- it is not this task's surface.")}


def root_of(arm: str) -> str:
    return str(TREEROOT / ARMS[arm][1])


def unit_plan(only: list[str]) -> list[dict]:
    prompts = {p[0]: p for p in json.load(open(SB.PROMPTS))}
    units: list[dict] = []
    for kind in only:
        ids, nseed = SUBBENCH[kind]
        seeds = [SEED0 + 1000 * j for j in range(nseed)]
        for si, seed in enumerate(seeds):
            for pj, pid_ in enumerate(ids):
                k = (si * len(ids) + pj) % len(SLOTS)
                pr = prompts[pid_]
                units.append({"kind": kind, "unit": f"{kind}/{pid_}/{seed}",
                              "prompt_id": pid_, "shape": pr[1], "text": pr[2],
                              "seed": seed, "rotation": k,
                              "slots": SB.rotate(SLOTS, k)})
    return units


def print_plan(units: list[dict], trees: dict) -> None:
    print("=" * 78)
    print("TASK 104 Part B ARM -- the sequence as it would be sent.  "
          "Nothing contacted.")
    print("=" * 78)
    print(f"  tree A  {TREEROOT / 'A'}   TOOLS.md {trees['A_TOOLS_sha256'][:16]}")
    print(f"  tree T  {TREEROOT / 'T'}   TOOLS.md {trees['T_TOOLS_sha256'][:16]}")
    print(f"  AGENTS.md (both, untouched)         {trees['AGENTS_sha256'][:16]}")
    print(f"  files in each tree: {trees['files']}")
    print(f"  {trees['note']}")
    print()
    for kind in SUBBENCH:
        us = [u for u in units if u["kind"] == kind]
        if us:
            print(f"  {kind:<8} {len(us):>3} units x {len(SLOTS)} slots = "
                  f"{len(us) * len(SLOTS):>4} requests   prompts {SUBBENCH[kind][0]}")
    tot = sum(len(u["slots"]) for u in units)
    print(f"  {'TOTAL':<8} {len(units):>3} units, {tot:>4} requests before "
          f"re-attempts; budget ~2x for the SEV contamination (hazard 1).")
    print()
    # PER SUB-BENCH, never pooled: only arms inside one sub-bench are compared,
    # and a pooled table can read UNEVEN while every comparison made is exact.
    for kind in SUBBENCH:
        us = [u for u in units if u["kind"] == kind]
        if not us:
            continue
        pos: dict = {}
        for u in us:
            for i, arm in enumerate(u["slots"]):
                pos.setdefault(arm, {}).setdefault(i, 0)
                pos[arm][i] += 1
        flat = {a: sorted({v.get(i, 0) for i in range(len(SLOTS))})
                for a, v in pos.items()}
        ok = all(len(v) == 1 for v in flat.values())
        print(f"  position balance, {kind}: "
              f"{'EXACT -- every arm at every position equally' if ok else 'UNEVEN'}")
        print("    arm  " + "".join(f"{i:>6}" for i in range(len(SLOTS))))
        for a in sorted(pos):
            print(f"    {a:<5}"
                  + "".join(f"{pos[a].get(i, 0):>6}" for i in range(len(SLOTS))))
    print()
    for u in units[:4]:
        print(f"  {u['unit']:<24} seed {u['seed']} rot {u['rotation']} "
              f"slots {u['slots']}  [{u['shape']}]")
    print("  ...")


def main() -> int:
    try:
        sys.stdout.reconfigure(line_buffering=True)
        sys.stderr.reconfigure(line_buffering=True)
    except Exception:                                          # noqa: BLE001
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="tool,remind,instant")
    ap.add_argument("--max-attempts", type=int, default=4)
    ap.add_argument("--out", default=str(SCR / "rows-104.json"))
    ap.add_argument("--serve-line", default="")
    ap.add_argument("--plan", action="store_true",
                    help="print the sequence and exit; touches NOTHING")
    ap.add_argument("--dry-run", action="store_true",
                    help="build one body, read the gate once, send no turn")
    a = ap.parse_args()
    a.only = [k for k in a.only.split(",") if k in SUBBENCH]

    SCR.mkdir(parents=True, exist_ok=True)
    trees = build_trees()
    units = unit_plan(a.only)

    if a.plan:
        print_plan(units, trees)
        print("\n  --plan contacted nothing: no engine, no store, no /proc, "
              "no gx10-2.  prompts/ was READ and not written.")
        json.dump({"units": units, "trees": trees, "arms": ARMS},
                  open(str(SCR / "plan-104.json"), "w"), indent=1)
        print(f"  wrote {SCR / 'plan-104.json'}")
        return 0

    SB.load_env()
    if not a.serve_line:
        print("--serve-line is required (clause 2 is bounded by the engine's own")
        print("SERVE line, never by a window).  Get it with:\n  " + SB.SERVE_HOWTO)
        return 5
    SB.SERVE_LINE = a.serve_line
    print(f"brain pid (the child holding the store): {SB.PID}")
    print(f"engine {SB.MODEL} at {SB.URL}, block {SB.BLOCK}, "
          f"max_tokens {SB.MAX_TOKENS}, thinking {SB.THINKING}")
    print_plan(units, trees)

    specs = SB.tool_specs()
    print(f"\ntools offered: {len(specs)} -> "
          f"{sorted(t['function']['name'] for t in specs)}")
    conn = sqlite3.connect(f"file:{SB.DB}?mode=ro", uri=True)
    rows, gates, dropped = [], [], []
    with httpx.Client() as cl:
        from brain.context import tier_a_counter
        counter = tier_a_counter(SB.URL, SB.MODEL, tools=specs,
                                 enable_thinking=SB.THINKING)
        asms = {}
        for arm in ARMS:
            asm, nh = SB.build_assembler(root_of(arm))
            aligned = asm.align(counter)
            asms[arm] = asm
            print(f"arm {arm}: root={root_of(arm)} history_entries={nh} "
                  f"prefix tokens {aligned.tokens_before} -> {aligned.tokens_after}")
        # THE DELTA THE BRIEF ASKS FOR, measured on the arm itself and not only
        # on the section: if T's aligned prefix is larger than A's, the edit
        # crossed the seal and every turn pays a whole block for ever.
        ta, tt = asms["A1"].aligned, asms["T1"].aligned
        print(f"\nPREFIX: A {ta.tokens_before} -> {ta.tokens_after};  "
              f"T {tt.tokens_before} -> {tt.tokens_after};  "
              f"raw delta {tt.tokens_before - ta.tokens_before:+d}, "
              f"ON THE WIRE {tt.tokens_after - ta.tokens_after:+d}")
        if tt.tokens_after != ta.tokens_after:
            print("  THE EDIT CROSSED THE SEAL.  Every turn pays the difference "
                  "for ever.  Do not land it without saying so.")

        if a.dry_run:
            u = units[0]
            b, _ = SB.make_body(asms["A1"], specs, u["text"], {}, u["seed"])
            print("\nDRY RUN body keys:", sorted(b.keys()))
            print("  system chars:", len(b["messages"][0]["content"]), " sha256:",
                  hashlib.sha256(b["messages"][0]["content"].encode()).hexdigest()[:16])
            SB.gate(cl, conn)
            return 0

        driver = SB.drive_clause4(cl)
        if not driver["ok"]:
            print("clause 4 could not be seen to fail; refusing to trust it")
            return 3
        for ui, u in enumerate(units):
            for attempt in range(6):
                g = SB.gate(cl, conn, verbose=(ui == 0 and attempt == 0))
                gates.append({"unit": u["unit"], "attempt": attempt,
                              "phase": "open", **g})
                if not g["open"]:
                    print(f"  GATE SHUT at {u['unit']} -- stopping.")
                    out_write(a, rows, gates, dropped, trees, units)
                    return 2
                start_id = g["reachy_max_turn_id"]
                urows, aborted = [], None
                for pos, arm in enumerate(u["slots"]):
                    kept = False
                    for att in range(a.max_attempts):
                        now_id = conn.execute(SB.QMAXID).fetchone()[0]
                        if now_id != start_id:
                            aborted = ("he spoke: reachy max turns.id "
                                       f"{start_id} -> {now_id}")
                            break
                        SB.wait_idle(cl)
                        b, built = SB.make_body(asms[arm], specs, u["text"], {},
                                                u["seed"])
                        r = SB.send(cl, b)
                        if r.get("error"):
                            print(f"  {u['unit']} {arm} ERROR {r['error']}")
                            time.sleep(2.0)
                            continue
                        r.update({"arm": arm, "kind": u["kind"], "unit": u["unit"],
                                  "prompt_id": u["prompt_id"], "shape": u["shape"],
                                  "decode": "S", "seed": u["seed"], "attempt": att,
                                  "slot_position": pos, "rotation": u["rotation"],
                                  "unit_index": ui, "root": root_of(arm),
                                  "prefix_tokens": built.prefix_tokens,
                                  "tail_tokens": built.tail_tokens, "ts": SB.iso()})
                        r["kept"] = r["clean"]
                        urows.append(r)
                        if r["clean"]:
                            kept = True
                            break
                    if aborted:
                        break
                    if not kept:
                        print(f"  {u['unit']} {arm}: no clean row in {a.max_attempts}"
                              f" -- the SEV hazard, not a model fact")
                if aborted:
                    print(f"  UNIT {u['unit']} ABANDONED: {aborted}")
                    dropped.append({"unit": u["unit"], "attempt": attempt,
                                    "reason": aborted, "rows_discarded": len(urows)})
                    SB.wait_for_him(cl, conn)
                    continue
                gc = SB.gate(cl, conn, verbose=False)
                gates.append({"unit": u["unit"], "attempt": attempt,
                              "phase": "close", **gc})
                if gc["reachy_max_turn_id"] != start_id or not gc["open"]:
                    print(f"  UNIT {u['unit']} ABANDONED at the closing gate")
                    dropped.append({"unit": u["unit"], "attempt": attempt,
                                    "reason": "closing gate moved",
                                    "rows_discarded": len(urows)})
                    SB.wait_for_him(cl, conn)
                    continue
                rows.extend(urows)
                break
            if ui % 6 == 5:
                print(f"  .. {ui + 1}/{len(units)} units, "
                      f"{sum(1 for x in rows if x['kept'])} clean rows, "
                      f"{len(dropped)} units dropped")
    out_write(a, rows, gates, dropped, trees, units)
    return 0


def out_write(a, rows, gates, dropped, trees, units) -> None:
    kept = sum(1 for x in rows if x["kept"])
    out = {"trees": trees, "plan_units": units,
           "meta": {"task": 104, "model": SB.MODEL, "url": SB.URL,
                    "block": SB.BLOCK, "max_tokens": SB.MAX_TOKENS,
                    "thinking": SB.THINKING, "serve_line": SB.SERVE_LINE,
                    "session_id": SB.SID, "brain_pid": SB.PID,
                    "arms": {k: {"label": v[0], "root": root_of(k)}
                             for k, v in ARMS.items()},
                    "clean_rate": (kept / len(rows)) if rows else None,
                    "written": SB.iso()},
           "gates": gates, "dropped_units": dropped, "rows": rows}
    pathlib.Path(a.out).write_text(json.dumps(out, indent=0))
    print(f"\nwrote {a.out}  rows={len(rows)} kept={kept} "
          f"clean_rate={out['meta']['clean_rate']} dropped_units={len(dropped)}")
    print("  the clean rate is published with every figure: hazard 1.")


if __name__ == "__main__":
    sys.exit(main())
