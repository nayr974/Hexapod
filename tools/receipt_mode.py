#!/usr/bin/env python3
"""Which receipt a span needs: LIGHT or FULL, decided by the DIFF and never by hand.

Task 193, RYAN-DECISIONS 76 ("sure let's adopt 76"). Every landing has run five
gates -- about 58 minutes at 8,800 tests -- and on gx10-1 a receipt stops Tier A
for the replay arm's GPU collision. Most spans do not need either.

    FULL   the five gates, and the caller may stop the engine
    LIGHT  `make lint` and one `make test`, no engine stop, no outage declared

**THE MODE IS A FUNCTION OF THE SPAN'S PATHS, COMPUTED, PRINTED WITH ITS
REASONS, AND NOT AN ARGUMENT.** A mode a caller passes is a mode a caller gets
wrong at 2 a.m., and the whole evening of 2026-10-15 is the argument: the one
red receipt of the night was a span that would have been LIGHT, and finding its
1-in-1000 timestamp collision cost a 58-minute engine outage and a killed
briefing summary.

WHAT FORCES FULL, and why each one:

  1. **A path under `perception/`.** The engine stop exists for the replay
     arm, and the replays are perception's.

  2. **A replay-marked test, FOUND BY COLLECTION.** `-m replay` asked of
     pytest, never a filename pattern: the marker is the contract and a file
     can carry it without saying so in its name. This is the SIGSEGV family
     (`Failed to retain CUDA primary context`), which is why it wants the
     engine down.

  3. **Shared test infrastructure**, where a change reaches tests the span
     does not name: `tests/conftest.py`, `tools/pytest_clock_shift*`,
     `pyproject.toml` (its pytest section sets `addopts` and `testpaths`),
     the `Makefile` (it IS the gate targets), and `tools/four_gates.sh`
     itself -- a receipt script cannot certify a change to itself under its
     own reduced mode.

  4. **A file `make test` CANNOT COLLECT** (gx10-2's addition to the brief's
     three, recorded in results 193). `tests/rules/test_perception_sev.py` is
     a column-0 `pytest.importorskip("cv2")`: its 34 tests are invisible to
     `make test` and run ONLY in `make test-overlay`, which LIGHT does not
     run. That file is not under `perception/`, is not replay-marked and is
     not shared infrastructure, so the brief's three triggers all pass it --
     and a LIGHT green over a change to it would cover none of its 34 tests
     while looking exactly like a green that did. The set is not retyped
     here: `tools/module_level_skips.py` already declares every such file and
     the target that supplies it, and this asks that tool.

Anything else is LIGHT. A docs-only span is LIGHT too, but the push gate's
docs-only route is a separate decision and is unchanged by this.

USAGE
    tools/receipt_mode.py [--base REF] [--head REF] [--repo DIR] [--verbose]
    tools/receipt_mode.py --paths path [path ...]      classify a literal list

It prints `mode: FULL` or `mode: LIGHT` as its FIRST line and one `reason:`
line per trigger, so a receipt header can take its first lines verbatim. Exit
0 on LIGHT, 1 on FULL (a status a shell can branch on without parsing), 2 on
usage. The exit codes are NOT a verdict about the tree: they are the mode.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

PERCEPTION = "perception/"

#: Spelled as prefixes and matched as such, so a new file inside one is covered
#: the day it lands rather than the day somebody remembers to add it.
SHARED_INFRA = (
    "tests/conftest.py",
    "tools/pytest_clock_shift",
    "pyproject.toml",
    "Makefile",
    "tools/four_gates.sh",
)


def run(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True)


def span_paths(repo: Path, base: str, head: str) -> list[str]:
    """The span's paths, as the push gate computes them.

    `merge-base` and not `HEAD`, because an incoming check's base is the merge
    base: the same session read its own unpushed work as "CODE ARRIVED" three
    times before that was written down.
    """
    mb = run(["git", "merge-base", head, base], repo)
    if mb.returncode != 0:
        sys.exit(f"cannot find a merge base for {head} and {base}: {mb.stderr.strip()}")
    out = run(["git", "diff", "--name-only", f"{mb.stdout.strip()}..{head}"], repo)
    if out.returncode != 0:
        sys.exit(f"git diff failed: {out.stderr.strip()}")
    return [p for p in out.stdout.splitlines() if p.strip()]


def replay_files(repo: Path) -> set[str]:
    """Files holding a `-m replay` test, ASKED OF PYTEST.

    By collection and never by filename: the marker is the contract. `-o
    addopts=` clears the ini flags and they are re-passed by hand, because
    `pyproject.toml` carries `-q` and a second one makes `-qq`, which
    suppresses the very output this parses -- the doubling that read ZERO
    collected on both sides of a reconciliation and reported a tidy +0.
    """
    py = repo / ".venv/bin/python"
    if not py.is_file():
        return set()
    out = run([str(py), "-m", "pytest", "-o", "addopts=",
               "--import-mode=importlib", "-p", "no:cacheprovider",
               "-p", "no:randomly", "-q", "--collect-only", "-m", "replay"], repo)
    files = set()
    for line in out.stdout.splitlines():
        line = line.strip()
        if "::" in line and line.endswith(")") is False:
            files.add(line.split("::", 1)[0])
    return {f for f in files if f.endswith(".py")}


def overlay_files(repo: Path) -> set[str]:
    """Declared module-level-skip files whose tests `make test` cannot collect.

    Asked of `tools/module_level_skips.py` rather than retyped: it already
    declares each file, the module it needs and THE TARGET THAT SUPPLIES IT.
    Only the ones a target other than `make test` supplies matter here -- the
    other two import fine in both boxes' live venvs and their guards are for a
    bare checkout.
    """
    sys.path.insert(0, str(repo / "tools"))
    try:
        import module_level_skips as mls  # noqa: PLC0415
    except Exception:  # noqa: BLE001
        return set()
    #: THE SHAPE IS READ FROM THE MODULE, NOT ASSUMED: `DECLARED` maps a
    #: TESTS-RELATIVE path (`rules/test_perception_sev.py`) to a
    #: `(module, target)` tuple. The first version of this function assumed a
    #: dict-of-dicts and would have returned an empty set in silence -- a
    #: trigger that can never fire, which is the fault this whole file exists
    #: to prevent one level up.
    out = set()
    for name, entry in getattr(mls, "DECLARED", {}).items():
        target = entry[1] if isinstance(entry, (tuple, list)) and len(entry) > 1 else str(entry)
        if "test-overlay" in str(target):
            out.add(name if name.startswith("tests/") else f"tests/{name}")
    return out


def classify(paths: list[str], *, replay: set[str], overlay: set[str]
             ) -> tuple[str, list[str]]:
    """(mode, reasons). Every trigger that fires is named, not just the first.

    All of them, because a reader who fixes the one reason printed and re-runs
    should not discover a second: the receipt header carries the whole set.
    """
    reasons: list[str] = []
    for p in paths:
        if p.startswith(PERCEPTION):
            reasons.append(f"FULL: {p} is under {PERCEPTION} (the replay arm's subject)")
    for p in paths:
        if p in replay:
            reasons.append(f"FULL: {p} holds a `-m replay` test (found by collection)")
    for p in paths:
        for infra in SHARED_INFRA:
            if p == infra or p.startswith(infra):
                reasons.append(
                    f"FULL: {p} is shared test infrastructure ({infra}), which "
                    f"reaches tests this span does not name")
                break
    for p in paths:
        if p in overlay:
            reasons.append(
                f"FULL: {p} is collected only by `make test-overlay` (a column-0 "
                f"importorskip), which LIGHT does not run -- a LIGHT green here "
                f"would cover none of its tests and look like one that did")
    if reasons:
        return "FULL", reasons
    return "LIGHT", [
        "LIGHT: no perception path, no replay-marked test, no shared test "
        "infrastructure, and nothing collected only by test-overlay"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=None)
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--paths", nargs="*", default=None,
                    help="classify this literal list instead of a git span")
    ap.add_argument("--allow-dirty", action="store_true",
                    help="classify anyway with a dirty tree (a dry run; the "
                         "uncommitted work is NOT in the span)")
    ap.add_argument("--verbose", action="store_true",
                    help="also print the span's paths")
    args = ap.parse_args(argv)

    repo = Path(args.repo).resolve() if args.repo else Path(__file__).resolve().parents[1]
    if not (repo / "pyproject.toml").is_file():
        print(f"not a repo root: {repo}", file=sys.stderr)
        return 2

    if args.paths is None:
        #: **A DIRTY TREE UNDER-REPORTS THE SPAN, AND SILENTLY.** The span is
        #: computed from COMMITS, so uncommitted work is invisible to it: an
        #: edit to `perception/` sitting in the working tree classifies LIGHT
        #: and the receipt that follows runs two gates over a change that
        #: needed five. A receipt asserts `dirty-lines-before 0` anyway, so
        #: refusing here costs a correct caller nothing and catches the one
        #: who asks before committing. `--allow-dirty` is for a dry run and
        #: says so in the output rather than passing quietly.
        dirty = run(["git", "status", "--porcelain"], repo).stdout.strip()
        if dirty and not args.allow_dirty:
            n = len(dirty.splitlines())
            print("mode: REFUSED")
            print(f"reason: the tree is DIRTY ({n} line(s)), so the span computed "
                  f"from commits does not include the uncommitted work and the "
                  f"mode below it would be a guess. Commit first, or pass "
                  f"--allow-dirty for a dry run.")
            return 2
        if dirty:
            print(f"warning: DIRTY TREE ({len(dirty.splitlines())} lines) not in "
                  f"this span -- dry run only")

    paths = args.paths if args.paths is not None else span_paths(repo, args.base, args.head)
    mode, reasons = classify(paths, replay=replay_files(repo), overlay=overlay_files(repo))
    print(f"mode: {mode}")
    for r in reasons:
        print(f"reason: {r}")
    print(f"span: {len(paths)} path(s) "
          f"({args.base}..{args.head})" if args.paths is None else
          f"span: {len(paths)} path(s) (given on the command line)")
    if args.verbose:
        for p in paths:
            print(f"  path: {p}")
    return 1 if mode == "FULL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
