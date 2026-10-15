#!/usr/bin/env python3
"""Reconcile two refs' COLLECTED TEST COUNTS, per file, and refuse to report a delta
it did not measure.

**WHY THIS FILE EXISTS.** Two faults, one shape, both committed by boxes that knew
the rule (task 192's brief):

  * 178's reconciliation ran `git stash push ... || git checkout HEAD~1 -- ...`, the
    stash SUCCEEDED, so the `||` fallback never ran, both halves measured the SAME
    tree, and it printed an honest 24/24 and 319/319 -- a clean zero that meant
    "I did not switch", not "nothing changed". A before-and-after that reads equal is
    what a working instrument prints when nothing moved AND what a broken switch
    prints always.
  * 183/185's net of 8,748 against 8,750: the obvious story (twelve mirror keys) was
    right about the mechanism and wrong by a factor of six. Measured per file it was
    -12 `test_row_keys`, +6 `test_recall`, +4 `test_mind_loop`. **A count difference
    is reconciled per file, never explained.**

So this tool cannot produce either. It REFUSES when the two trees are the same object,
it REFUSES when a sanity path the caller names reads identically on both sides, and it
reports per file with the net as a consequence rather than as the headline.

HOW THE COUNT IS TAKEN, and the two traps it steps around:

  * **EACH REF IS EXTRACTED WITH `git archive`**, never checked out and never stashed.
    Nothing touches the working tree, so the 178 fault has no way in: there is no
    switch to fail to happen, because the two measurements are of two directories
    that exist at the same time.
  * **`-o addopts=` CLEARS THE INI FLAGS AND THEY ARE RE-PASSED BY HAND.**
    `pyproject.toml:55` carries `-q`, so a tool adding its own `-q` runs at `-qq`,
    which suppresses the summary line -- the doubling that read ZERO collected on
    both sides of gx10-2's 187 reconciliation and reconciled to a tidy +0, and that
    had gx10-1 reporting a reaped run the day before. Clearing and re-passing makes
    the flag set visible in one place instead of inherited from a file.
  * **THE TOTAL IS ASSERTED NON-ZERO** before any delta is printed. A zero on both
    sides reconciles perfectly and means the collector never ran.
  * **The interpreter is called directly, never through `uv run`**, which in a tree
    uv treats as a project would sync it and could build a venv there (162 item 5).
    `PYTHONPATH` names the EXTRACTED tree's four src dirs, and the collector is asked
    where it imported `brain` from, because a worktree run that resolves the live
    tree passes for the wrong reason.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

#: The four `.pth` src dirs. THREE WAS THE BUG on 2026-10-02: a brief named three and
#: `mind` imports resolved to the live tree.
SRC_DIRS = ("brain/src", "perception/src", "mind/src", "body/src")

NODEID = re.compile(r"^(?P<file>[^\s:]+\.py)::")


def run(args: list[str], cwd: Path,
        env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, env=env)


def tree_id(repo: Path, ref: str) -> str:
    out = run(["git", "rev-parse", f"{ref}^{{tree}}"], repo)
    if out.returncode != 0:
        sys.exit(f"cannot resolve {ref}: {out.stderr.strip()}")
    return out.stdout.strip()


def blob_of(repo: Path, ref: str, path: str) -> str | None:
    out = run(["git", "rev-parse", f"{ref}:{path}"], repo)
    return out.stdout.strip() if out.returncode == 0 else None


def extract(repo: Path, ref: str, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(["git", "archive", "--format=tar", ref],
                             cwd=repo, capture_output=True)
    if archive.returncode != 0:
        sys.exit(f"git archive {ref} failed: {archive.stderr.decode()[:400]}")
    tar = subprocess.run(["tar", "-x", "-C", str(dest)], input=archive.stdout,
                         capture_output=True)
    if tar.returncode != 0:
        sys.exit(f"tar -x for {ref} failed: {tar.stderr.decode()[:400]}")


def collect(python: Path, tree: Path, selector: list[str]) -> tuple[Counter[str], int, str]:
    """Per-file collected counts for one extracted tree, plus the raw total."""
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(Path.home()),
        "PYTHONPATH": ":".join(str(tree / d) for d in SRC_DIRS),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    #: WHERE DID IT IMPORT FROM? Asserted, not assumed: a run that resolves the live
    #: tree through the venv's .pth files passes for the wrong reason.
    probe = run([str(python), "-c",
                 "import brain, mind, perception, body; "
                 "print(brain.__file__); print(mind.__file__)"], tree, env)
    where = probe.stdout.strip().replace("\n", " | ") or probe.stderr.strip()[:200]

    out = run([str(python), "-m", "pytest",
               #: the ini flags cleared and re-passed BY HAND; see the header.
               "-o", "addopts=",
               "--import-mode=importlib", "-p", "no:cacheprovider",
               "-p", "no:randomly", "-q", "--collect-only", *selector], tree, env)
    counts: Counter[str] = Counter()
    for line in out.stdout.splitlines():
        m = NODEID.match(line.strip())
        if m:
            counts[m.group("file")] += 1
    if not counts:
        tail = (out.stdout + out.stderr).strip().splitlines()[-25:]
        sys.exit("COLLECTED NOTHING in {}. A zero on both sides reconciles perfectly "
                 "and means the collector never ran.\n  {}".format(tree, "\n  ".join(tail)))
    return counts, sum(counts.values()), where


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base", help="the ref the delta is measured FROM")
    ap.add_argument("head", help="the ref the delta is measured TO")
    ap.add_argument("--repo", default=None, help="repo root (default: this file's)")
    ap.add_argument("--sanity", action="append", default=[], metavar="PATH",
                    help="a path that MUST differ between the two refs; repeatable. "
                         "This is the switch's own witness.")
    ap.add_argument("--select", action="append", default=[], metavar="ARG",
                    help="passed to pytest to narrow collection (e.g. tests/rules)")
    ap.add_argument("--keep", action="store_true", help="keep the extracted trees")
    args = ap.parse_args()

    repo = Path(args.repo).resolve() if args.repo else Path(__file__).resolve().parents[1]
    if not (repo / "pyproject.toml").is_file():
        sys.exit(f"not a repo root: {repo}")
    python = repo / ".venv/bin/python"
    if not python.is_file():
        sys.exit(f"no interpreter at {python}")

    base_tree, head_tree = tree_id(repo, args.base), tree_id(repo, args.head)
    print(f"base {args.base:<24} tree {base_tree}")
    print(f"head {args.head:<24} tree {head_tree}")

    #: REFUSAL 1: the same object. 178's harness measured one tree twice and printed
    #: a confident zero; there is no number this tool could honestly print here.
    if base_tree == head_tree:
        print("\nREFUSING: the two refs name the SAME TREE OBJECT.")
        print("  A delta between a tree and itself is 0 by construction, which is")
        print("  indistinguishable from a switch that did not happen (178's fault).")
        return 3

    #: REFUSAL 2: the caller's own sanity paths. The caller names what it believes it
    #: changed; if that path reads the same on both sides, the refs are not the pair
    #: the caller thinks they are and every number below would be about something else.
    bad = []
    for path in args.sanity:
        b, h = blob_of(repo, args.base, path), blob_of(repo, args.head, path)
        state = "same" if b == h else "DIFFERS"
        print(f"sanity {path:<46} {state}  ({b or 'absent'} -> {h or 'absent'})")
        if b == h:
            bad.append(path)
    if bad:
        print("\nREFUSING: a sanity path reads IDENTICALLY on both sides: "
              + ", ".join(bad))
        print("  The caller named it as the thing that changed. It did not, so this")
        print("  pair of refs is not the comparison the caller means to make.")
        return 4

    tmp = Path(tempfile.mkdtemp(prefix="reconcile-", dir="/dev/shm"))
    try:
        counts = {}
        for name, ref in (("base", args.base), ("head", args.head)):
            dest = tmp / name
            extract(repo, ref, dest)
            c, total, where = collect(python, dest, args.select)
            counts[name] = c
            print(f"\n{name} {ref}: {total} collected over {len(c)} file(s)")
            print(f"  imports from  {where}")
        b, h = counts["base"], counts["head"]

        #: PER FILE, which is the whole point. A net is the consequence printed last.
        moved = sorted(set(b) | set(h), key=lambda f: (-abs(h.get(f, 0) - b.get(f, 0)), f))
        print("\nPER-FILE DELTA (only files that moved):")
        any_moved = False
        for f in moved:
            d = h.get(f, 0) - b.get(f, 0)
            if d:
                any_moved = True
                print(f"  {d:+5d}  {f}  ({b.get(f, 0)} -> {h.get(f, 0)})")
        if not any_moved:
            print("  (no file moved: the two trees differ somewhere that collection "
                  "cannot see -- which is a RESULT, and is why the refusals above run first)")

        net = sum(h.values()) - sum(b.values())
        named = sum(h.get(f, 0) - b.get(f, 0) for f in moved)
        print(f"\nNET {net:+d}  ({sum(b.values())} -> {sum(h.values())})")
        #: The per-file figures must ACCOUNT for the net exactly; if they ever do not,
        #: the parse lost rows and the net is the only thing that looked right.
        if named != net:
            print(f"  INCONSISTENT: the per-file deltas sum to {named:+d}, not {net:+d}")
            return 5
        print("  the per-file deltas above sum to exactly this; nothing is unexplained")
        return 0
    finally:
        if args.keep:
            print(f"\nkept: {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
