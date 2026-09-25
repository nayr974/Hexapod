#!/usr/bin/env python3
"""Must-fail drive for the aligner log-line patch.

WARNING, READ BEFORE RUNNING: this script EDITS `brain/src/brain/context/`
IN PLACE, once per mutant, and `brain/` is on the brain unit's publish
path (`deploy/brain.service`, `Restart=on-failure`, `uv run brain` from
this working tree). A crash-restart inside one of its windows would
publish a mutant. It restores in a `finally` and checks both files'
sha256 back to the original at the end; run it deliberately, read that
line, and never leave it running unattended.

Each mutant breaks ONE thing a new assertion guards, the targeted tests run,
and the file is restored in a `finally` before the next one. The window a
mutant exists in is the length of one pytest run; nothing is restarted, and
the sha256 of both source files is checked back to its original at the end.
"""
from __future__ import annotations

import hashlib
import pathlib
import subprocess
import sys

REPO = pathlib.Path("/home/ryan/Repos/Hexapod")
ALIGN = REPO / "brain/src/brain/context/align.py"
ASSEMBLY = REPO / "brain/src/brain/context/assembly.py"
TESTS = ["tests/test_prefix_warm.py"]
KEEP = ("test_the_alignment_line_carries_the_block_and_the_boundaries_it_passed "
        "or test_a_skipped_boundary_is_loud_and_says_what_to_trim "
        "or test_a_base_already_on_a_boundary_says_its_slack_is_zero "
        "or test_a_caller_that_asked_for_a_floor_is_not_reported_as_a_skipped_boundary "
        "or test_the_context_line_carries_the_block_and_both_seals_skipped_counts")

MUTANTS = [
    ("M1 skipped frozen at 0", ALIGN,
     "        skipped = (count - reachable) // n\n",
     "        skipped = 0\n"),
    ("M2 the floor is not taken into account", ALIGN,
     "        reachable = max(n * math.ceil(c0 / n), floor_tokens)\n",
     "        reachable = n * math.ceil(c0 / n)\n"),
    ("M3 the block leaves the info line", ALIGN,
     '                f"{used + 1} token counts, block {n}, skipped {skipped}, slack {slack}")\n',
     '                f"{used + 1} token counts, skipped {skipped}, slack {slack}")\n'),
    ("M4 the early return goes back to 'no filler added'", ALIGN,
     '            note = (f"already a multiple of {n}; no filler added, block {n}, "\n'
     '                    f"skipped 0, SLACK 0 -- one more token of prompt costs a "\n'
     '                    f"whole {n}-token block")\n',
     '            note = f"already a multiple of {n}; no filler added"\n'),
    ("M5 the trim is the distance to the boundary, not the cut", ALIGN,
     "            trim = c0 + overhead + 1 - reachable\n",
     "            trim = reachable - c0\n"),
    ("M6 the warning is demoted to info", ALIGN,
     '            self.log.warning(\n                "prefix alignment SKIPPED',
     '            self.log.info(\n                "prefix alignment SKIPPED'),
    ("M7 the warning fires on a clean landing too", ALIGN,
     "        if skipped > 0:\n", "        if skipped >= 0:\n"),
    ("M8 slack frozen at 0", ALIGN,
     "        slack = max(0, count - c0 - overhead - 1)\n",
     "        slack = 0\n"),
    ("M9 the context line loses the block and the halves", ASSEMBLY,
     '            "block %d, skipped %d (bootstrap %d + prelude %d), slack %d",\n',
     '            "skipped %d %d %d, slack %d",\n'),
]


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run() -> tuple[int, str]:
    proc = subprocess.run(
        ["uv", "run", "pytest", *TESTS, "-p", "no:randomly", "-k", KEEP, "--tb=line", "-q"],
        cwd=REPO, capture_output=True, text=True, timeout=900)
    return proc.returncode, proc.stdout


def failed_names(out: str) -> list[str]:
    return sorted({ln.split("::")[-1].split()[0]
                   for ln in out.splitlines() if ln.startswith("FAILED")})


def main() -> int:
    before = {p: sha(p) for p in (ALIGN, ASSEMBLY)}
    originals = {p: p.read_text() for p in (ALIGN, ASSEMBLY)}
    code, out = run()
    print(f"BASELINE: exit={code}  {out.strip().splitlines()[-1]}")
    if code != 0:
        print(out)
        return 1
    bad = 0
    for label, path, old, new in MUTANTS:
        text = originals[path]
        if text.count(old) != 1:
            print(f"{label}: REFUSED, the anchor occurs {text.count(old)} times")
            bad += 1
            continue
        try:
            path.write_text(text.replace(old, new, 1))
            code, out = run()
        finally:
            path.write_text(text)
        names = failed_names(out)
        verdict = "RED (good)" if code != 0 else "GREEN -- THE ASSERTION IS BLIND"
        print(f"{label}: exit={code} {verdict}")
        for n in names:
            print(f"    caught by {n}")
        if code == 0:
            bad += 1
    after = {p: sha(p) for p in (ALIGN, ASSEMBLY)}
    print("restored byte-identical:", before == after)
    for p in (ALIGN, ASSEMBLY):
        print(f"  {p.relative_to(REPO)} {before[p]} -> {after[p]}")
    code, out = run()
    print(f"AFTER RESTORE: exit={code}  {out.strip().splitlines()[-1]}")
    return 1 if (bad or code or before != after) else 0


if __name__ == "__main__":
    sys.exit(main())
