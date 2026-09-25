#!/usr/bin/env python3
"""TASK 104 Part B: land the drafted placeholder section into prompts/TOOLS.md.

NOT RUN IN --write BY ITS AUTHOR.  `--check` (the default) is a dry run: it
prints the diff and the token delta and writes nothing.

WHY THE DRAFT IS NOT ALREADY IN `prompts/TOOLS.md`
  A restart is a publish.  The brain unit runs `uv run brain` from this working
  tree and `BRAIN_PROMPTS_ROOT` resolves to `<repo>/prompts`, so a draft left
  in that file goes live at the NEXT restart of the brain, whoever takes it and
  for whatever reason -- including a restart taken for something else entirely,
  which is the case nobody is watching for.  Ryan was mid-conversation when
  this was drafted.  So the draft lives beside this script and lands in one
  deliberate command.
  It has a second cost: `bench_104.py`'s arm A and round three's arm A1 are
  BOTH "prompts/ at HEAD".  A dirty TOOLS.md silently stops the control being
  the live body, which is the fault results 104 §3.1 had to correct after the
  fact.

AFTER --write, IN ORDER
  1. `git status --porcelain prompts/` -- TOOLS.md and nothing else.
  2. `git diff prompts/TOOLS.md` read against `section-new.md`.
  3. The quiet gate's FOUR clauses in ONE call, plus 600 s since Ryan's last
     turn (a brain restart mutes the robot for minutes and re-warms the
     prefix), re-read immediately before the restart.
  4. Restart the brain.  A prompt change is a RE-ALIGN and a RE-WARM.
  5. Read the new process's own alignment line and check the seal did not move:
       grep -h "bootstrap sealed at" ~/.local/state/hexapod/log/brain.log | tail -1
     It read `prefix 13539 -> 16000 ... sealed at 14400` at 01:54:02Z.  The
     draft is +266, so it should read ~13805 -> 16000, sealed at 14400.  If the
     seal moved to 16000, the edit crossed the boundary and every turn now pays
     a whole 1,600-token block: say so in the results and reconsider.
  6. The step line names the pid that holds the store open and the knobs the
     new process is running with.
"""
from __future__ import annotations

import argparse
import difflib
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
TARGET = REPO / "prompts" / "TOOLS.md"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="section-new.md",
                    choices=["section-new.md", "section-new-minimal.md"])
    ap.add_argument("--also-96", action="store_true",
                    help="ALSO fix the SECOND copy of the same generator, at "
                         "TOOLS.md:96 in the Camera section, which says 'say a "
                         "short line first (\"let me take a look\")' and stops "
                         "there exactly as the placeholder rule did. +9 tokens. "
                         "Off by default because it changes what the bench arm "
                         "is measuring; turn it on and say so, or leave it and "
                         "record that half the generator is still in the file.")
    ap.add_argument("--check", action="store_true", help="explicit dry run (the default)")
    ap.add_argument("--write", action="store_true",
                    help="actually replace the section (the default is a dry run)")
    a = ap.parse_args()

    old = (HERE / "section-old.md").read_text()
    new = (HERE / a.variant).read_text()
    cur = TARGET.read_text()
    n = cur.count(old)
    if n != 1:
        print(f"REFUSING: the old section occurs {n} times in {TARGET}, not once.")
        print("Re-extract it (`sed -n '149,165p' prompts/TOOLS.md > section-old.md`)")
        print("and read what moved before landing anything.")
        return 2
    out = cur.replace(old, new, 1)
    if a.also_96:
        o96 = (HERE / "section96-old.md").read_text()
        n96 = (HERE / "section96-new.md").read_text()
        if out.count(o96) != 1:
            print(f"REFUSING: the :96 line occurs {out.count(o96)} times, not once.")
            return 2
        out = out.replace(o96, n96, 1)
    print("".join(difflib.unified_diff(
        cur.splitlines(True), out.splitlines(True),
        fromfile="prompts/TOOLS.md (live)", tofile=f"with {a.variant}", n=2)))
    if not a.write:
        print(f"--check only: {TARGET} is UNCHANGED.  Re-run with --write to land it.")
        print("Then run `token_delta.py` for the seal, and read the header of "
              "this file for the restart sequence.")
        return 0
    st = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain",
                         "prompts/"], capture_output=True, text=True).stdout
    if st.strip():
        print(f"REFUSING: prompts/ is already dirty:\n{st}"
              "Land on a clean prompts/ or the diff is not this edit's.")
        return 3
    TARGET.write_text(out)
    print(f"WROTE {TARGET}.  IT IS NOW LIVE AT THE NEXT BRAIN RESTART, whoever "
          f"takes it.  Do not leave it here unremarked.")
    print(subprocess.run(["git", "-C", str(REPO), "status", "--porcelain",
                          "prompts/"], capture_output=True, text=True).stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
