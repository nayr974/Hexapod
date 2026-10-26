#!/usr/bin/env python3
"""Which test files a span's own changes reach: the set `make precheck` runs.

Brief 247 step 1. A FULL receipt costs about eighty minutes on gx10-2 and about
an hour on gx10-1, and the record says what that buys when nobody ran the tests
first: gates246's first receipt spent a whole FULL window to report **40 failures
in two files the span did not name** -- 34 in `tests/test_window_receipt.py` and
6 in `tests/test_nightly_receipt.py` -- because the span changed
`tools/window_receipt.sh` and `tools/nightly_receipt.sh` and their own test files
were not in it. A ten-minute run would have shown all forty. This tool is the
half of `make precheck` that answers "which tests is this span about", so that
run can be targeted instead of skipped.

THE THREE MATCHERS, NAMED SEPARATELY IN THE OUTPUT BECAUSE THEY ARE THREE
DIFFERENT INSTRUMENTS OF THREE DIFFERENT STRENGTHS:

  in-span    a `tests/**/test_*.py` path the span itself changed. The strongest:
             the span edited the file.
  importer   a tracked test file whose AST `import`/`from ... import` names a
             module the span changed. Strong, and exact: an import is a fact
             about what the interpreter will load.
  named      a tracked test file that NAMES a span path in a STRING CONSTANT.
             The weakest, deliberately kept, and the only one that answers for
             the files that cost gates246 its receipt -- see below.

**WHY `named` EXISTS, MEASURED AND NOT ARGUED.** The brief says to use
`tools/union_check.py`'s AST walker, "since the same AST walk answers 'which
tests import the modules this span touched'". It does not, and the measurement
is the first thing this tool's author ran (results 247 section 0):

    union_check.py_read_hits(tests/test_window_receipt.py,  ["tools/window_receipt.sh"])  -> 0 hits
    union_check.py_read_hits(tests/test_nightly_receipt.py, ["tools/nightly_receipt.sh"]) -> 0 hits

Zero on exactly the pair whose absence cost gates246 eighty minutes. Two
independent reasons, and neither is a defect in `union_check.py`:

  1. A SHELL SCRIPT IS NOT A MODULE. `tools/window_receipt.sh` is never
     imported by anything, so no import walk of any kind can find its tests.
  2. `union_check.READ_CALLS` matches a path inside a READ CALL's own
     expression, and `tests/test_window_receipt.py` spells its subject as
     `TOOL = REPO / "tools/window_receipt.sh"` at module level -- a `BinOp`
     under no call at all. `union_check` is right to miss it: its question is
     "does a gate READ this docs file", where a citation is noise. THIS
     question is "might this test be ABOUT this changed file", where a citation
     is the signal and a false positive costs one test file's runtime.

So, per the brief's 2026-10-25 amendment ("247 IMPORTS the walker ... and does
not edit `union_check.py`"), this module IMPORTS `union_check` and uses its
`is_docs_only` -- the docs-only rule has one owner and this is not a second
speller of it -- and carries its own, broader, string-constant matcher as a
SIBLING for the question the read walker does not answer. `receipt_mode.py`'s
`span_paths` is imported for the same reason: the merge-base rule has one owner.

**WHAT IT PROVES BEFORE IT PRINTS A ZERO** (CLAUDE.md, and results 246 part 4's
"the one shape under all five faults"): an absence is only a reading if the
instrument is shown to have seen something.

  * the span is read through `receipt_mode.span_paths`, which RAISES rather than
    returning `[]` when git cannot answer;
  * the tracked test population is printed as a denominator and REFUSED below
    `--min-tracked` (a `git ls-files` that collapsed reads as "nothing imports
    anything");
  * every file that could not be PARSED is named, and the count of `from .`
    relative imports this walk cannot resolve is printed, so "no importer" is
    never quietly "I could not look";
  * an EMPTY SET is three verdicts and not one -- see below.

THE THREE VERDICTS OVER AN EMPTY SET, because "clean", "unreadable" and "not
applicable" are not one answer:

    SET                      k>0. The files are written to --out.
    EMPTY (NOT APPLICABLE)   k==0 and the span publishes no code (every path is
                             docs-only by `union_check.is_docs_only`). There is
                             nothing for a test to be about. exit 0.
    EMPTY OVER A CODE SPAN   k==0 and the span changes code. **A RED** (exit 4),
                             not a pass: either the change has no test anywhere
                             or this tool failed to find it, and both are things
                             a human reads before eighty minutes are committed.
    UNMEASURED               the span or the population could not be read at
                             all. exit 2. Never an empty set.

STATED LIMIT, ONE HOP. A test is selected when IT names or imports a changed
module, not when something it imports does. The brief says exactly this, and the
cost of the closure is unbounded: a change to `brain/row_keys.py` is imported by
most of the tree. The precheck is a FILTER, never the receipt -- the suite inside
the receipt remains the authority, and results 246 part 4 is the record of what
the suite catches that a per-file reading cannot.

USAGE
    tools/span_tests.py [--repo DIR] [--base REF] [--head REF] [--out FILE]
                        [--min-tracked N]
"""
from __future__ import annotations

import argparse
import ast
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import receipt_mode  # noqa: E402  (the merge-base rule has one owner)
import union_check  # noqa: E402  (the docs-only rule has one owner)

#: The four editable packages' source roots, taken from `receipt_mode.PACKAGES`
#: rather than retyped: four and not three is a fact this repo has paid for
#: twice (CLAUDE.md, 2026-10-02).
PKG_SRC = tuple(f"{p}/src/" for p in receipt_mode.PACKAGES)

#: `tools/` is importable by bare module name: `tests/test_union_check.py` does
#: `sys.path.insert(...tools); import union_check as uc`, and `make test-clock`
#: puts `tools` on PYTHONPATH outright. Both spellings are generated, because a
#: name is searched in every spelling it has (CLAUDE.md).
TOOLS_DIR = "tools/"

#: Below this many tracked files under `tests/`, the scan is not trusted.
#: 397 exist today (`git ls-files tests | wc -l`, gx10-2, 2026-10-26), so 50 is a
#: floor against a COLLAPSE -- a wrong cwd, a broken `ls-files`, a checkout with
#: no tests -- and not a figure anybody has to maintain. The same floor and the
#: same reasoning as `union_check.MIN_TRACKED`.
MIN_TRACKED = 50


class Unmeasured(Exception):
    """A question that could not be asked. NEVER an empty answer."""


def modules_for(path: str) -> list[str]:
    """The dotted names a changed `.py` path is IMPORTED as. `[]` for anything else.

    An `[]` here is not "this path has no tests": it is "this path is not a
    module", which is what the `named` matcher is for. The caller keeps the two
    apart and prints both counts.
    """
    if not path.endswith(".py"):
        return []
    rel = None
    for pre in PKG_SRC:
        if path.startswith(pre):
            rel = path[len(pre):]
            break
    if rel is not None:
        dotted = rel[:-3].replace("/", ".")
        if dotted.endswith(".__init__"):
            dotted = dotted[: -len(".__init__")]
        return [dotted] if dotted else []
    if path.startswith(TOOLS_DIR):
        dotted = path[len(TOOLS_DIR):-3].replace("/", ".")
        return [dotted, f"tools.{dotted}"] if dotted else []
    return []


def imported_names(source: str) -> tuple[set[str], int]:
    """`(every dotted name this module imports, how many relative imports were skipped)`.

    THE SKIPPED COUNT IS RETURNED AND NOT SWALLOWED. `from . import x` cannot be
    resolved without knowing the file's package, `tests/` is not one, and a
    walker that silently dropped them would answer "nothing imports this" from a
    population it never read. The count is printed; it is 0 in this tree today
    and a non-zero one is a reason to extend this function rather than to trust
    its zero.

    `from a.b import c` contributes BOTH `a.b` and `a.b.c`, because that is the
    one spelling in which an imported submodule hides inside the `names` list.
    """
    tree = ast.parse(source)
    names: set[str] = set()
    relative = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                relative += 1
                continue
            if not node.module:
                continue
            names.add(node.module)
            for alias in node.names:
                names.add(f"{node.module}.{alias.name}")
    return names, relative


def imports_any(names: set[str], modules: set[str]) -> list[str]:
    """Which of `modules` this importer names. A module, or a submodule of it."""
    hit = []
    for mod in sorted(modules):
        if mod in names or any(n.startswith(mod + ".") for n in names):
            hit.append(mod)
    return hit


def string_constants(tree: ast.AST) -> list[str]:
    """Every string constant in the module, at any depth.

    BROADER THAN `union_check.py_read_hits` ON PURPOSE, and the docstring above
    says why with the measurement: a test's subject is usually a module-level
    `TOOL = REPO / "tools/window_receipt.sh"`, which is a `BinOp` under no call,
    and the read walker cannot see it. Here a citation is a signal.
    """
    return [n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def names_any(consts: list[str], paths: set[str]) -> list[str]:
    """Which of `paths` this file names in a string constant, by path or basename.

    The basename is matched as well as the whole path because a test spells its
    subject both ways (`tools/window_receipt.sh` at :40, `window_receipt.sh:78`
    in a docstring), and because a path spelled across a `/` join
    (`REPO / "tools" / "x.sh"`) has only its segments to offer.
    """
    hit = []
    for path in sorted(paths):
        base = path.rsplit("/", 1)[-1]
        if any(path in c or base in c for c in consts):
            hit.append(path)
    return hit


def tracked(repo: Path, *globs: str) -> list[str]:
    out = subprocess.run(["git", "-C", str(repo), "ls-files", *globs],
                         capture_output=True, text=True)
    if out.returncode != 0:
        raise Unmeasured(f"git ls-files {' '.join(globs)} exited "
                         f"{out.returncode}: {out.stderr.strip()[:160]}")
    return [p for p in out.stdout.splitlines() if p.strip()]


def is_test_file(path: str) -> bool:
    """`tests/**/test_*.py`, which is what pytest collects here (`testpaths`)."""
    return (path.startswith("tests/") and path.endswith(".py")
            and path.rsplit("/", 1)[-1].startswith("test_"))


def select(repo: Path, paths: list[str], *, min_tracked: int = MIN_TRACKED
           ) -> dict:
    """The report, as data. Every count this prints is a count it took."""
    code_paths = [p for p in paths if not union_check.is_docs_only(p)]
    docs_paths = [p for p in paths if union_check.is_docs_only(p)]

    in_span = sorted(p for p in paths if is_test_file(p))

    modules: dict[str, list[str]] = {}
    non_modules: list[str] = []
    for p in code_paths:
        if is_test_file(p):
            continue
        mods = modules_for(p)
        if mods:
            for m in mods:
                modules.setdefault(m, []).append(p)
        else:
            non_modules.append(p)

    population = [p for p in tracked(repo, "tests") if is_test_file(p)]
    if len(population) < min_tracked:
        raise Unmeasured(
            f"the tracked test population is {len(population)} file(s), below "
            f"--min-tracked {min_tracked}: a scan of almost nothing cannot "
            f"support 'no test reaches this span'")

    importer: dict[str, list[str]] = {}
    named: dict[str, list[str]] = {}
    unparsed: list[str] = []
    unreadable: list[str] = []
    relative_total = 0
    parsed = 0
    wanted_modules = set(modules)
    wanted_paths = set(non_modules)
    for rel in population:
        if rel in in_span:
            continue
        try:
            source = (repo / rel).read_text(encoding="utf8", errors="replace")
        except OSError as exc:
            unreadable.append(f"{rel} ({exc.__class__.__name__})")
            continue
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            unparsed.append(f"{rel} (line {exc.lineno})")
            continue
        parsed += 1
        names, relative = imported_names(source)
        relative_total += relative
        if wanted_modules:
            hit = imports_any(names, wanted_modules)
            if hit:
                importer[rel] = hit
                continue
        if wanted_paths:
            hit = names_any(string_constants(tree), wanted_paths)
            if hit:
                named[rel] = hit
    return {
        "paths": paths,
        "code_paths": code_paths,
        "docs_paths": docs_paths,
        "in_span": in_span,
        "modules": modules,
        "non_modules": non_modules,
        "population": population,
        "parsed": parsed,
        "unparsed": unparsed,
        "unreadable": unreadable,
        "relative": relative_total,
        "importer": importer,
        "named": named,
    }


def verdict(report: dict) -> tuple[str, int, str]:
    """`(word, exit code, sentence)`. THREE ANSWERS OVER AN EMPTY SET."""
    selected = (len(report["in_span"]) + len(report["importer"])
                + len(report["named"]))
    if selected:
        return ("SET", 0,
                f"{selected} test file(s) selected for this span")
    if not report["code_paths"]:
        return ("EMPTY (NOT APPLICABLE)", 0,
                f"the span publishes no code ({len(report['docs_paths'])} of "
                f"{len(report['paths'])} path(s) are docs-only by "
                f"union_check.is_docs_only), so there is nothing for a test to "
                f"be about. This is not a clean scan -- it is an inapplicable "
                f"question, and `make precheck` still runs `make lint`.")
    return ("EMPTY OVER A CODE SPAN", 4,
            f"{len(report['code_paths'])} code path(s) changed and NOT ONE of "
            f"the {len(report['population'])} tracked test files imports or "
            f"names any of them. That is a RED and not a pass: either this "
            f"change has no test, or this tool failed to find it, and both are "
            f"worth a human reading before a receipt is armed.")


def render(report: dict, word: str, sentence: str) -> list[str]:
    out = [
        f"span: {len(report['paths'])} path(s); "
        f"{len(report['code_paths'])} code, {len(report['docs_paths'])} docs-only",
        f"changed modules: {len(report['modules'])}"
        + (" -- " + ", ".join(sorted(report["modules"])) if report["modules"] else ""),
        f"changed paths that are NOT modules: {len(report['non_modules'])}"
        + (" -- " + ", ".join(report["non_modules"]) if report["non_modules"] else "")
        + " (a shell script, a Makefile, a data file: no import walk of any kind"
          " can reach these, which is why the `named` matcher exists)",
        f"scanned {len(report['population'])} tracked test file(s) under tests/"
        f" -- parsed {report['parsed']}, in-span {len(report['in_span'])},"
        f" unparseable {len(report['unparsed'])}, unreadable {len(report['unreadable'])},"
        f" unresolved relative imports {report['relative']}",
    ]
    for rel in report["unparsed"]:
        out.append(f"  UNPARSEABLE {rel} -- not scanned, and not counted as clean")
    for rel in report["unreadable"]:
        out.append(f"  UNREADABLE  {rel} -- not scanned, and not counted as clean")
    for rel in report["in_span"]:
        out.append(f"  select in-span   {rel}")
    for rel, hit in sorted(report["importer"].items()):
        out.append(f"  select importer  {rel}  imports {', '.join(hit)}")
    for rel, hit in sorted(report["named"].items()):
        out.append(f"  select named     {rel}  names {', '.join(hit)}")
    out.append(f"verdict: {word} -- {sentence}")
    return out


def selected_files(report: dict) -> list[str]:
    return sorted(set(report["in_span"]) | set(report["importer"])
                  | set(report["named"]))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=None)
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--paths", nargs="*", default=None,
                    help="classify this literal list instead of a git span")
    ap.add_argument("--out", default=None,
                    help="write the selected files here, one per line")
    ap.add_argument("--min-tracked", type=int, default=MIN_TRACKED)
    args = ap.parse_args(argv)

    repo = Path(args.repo).resolve() if args.repo else Path(__file__).resolve().parents[1]
    if not (repo / "pyproject.toml").is_file():
        print(f"not a repo root: {repo}", file=sys.stderr)
        return 2

    try:
        paths = (args.paths if args.paths is not None
                 else receipt_mode.span_paths(repo, args.base, args.head))
        report = select(repo, paths, min_tracked=args.min_tracked)
    except (Unmeasured, receipt_mode.Unmeasured) as exc:
        #: NOT AN EMPTY SET. An unreadable span and a span with no tests are
        #: opposite findings, and only one of them is safe to proceed on.
        print("verdict: UNMEASURED -- " + str(exc))
        return 2

    word, rc, sentence = verdict(report)
    for line in render(report, word, sentence):
        print(line)
    if args.out:
        Path(args.out).write_text("".join(f"{p}\n" for p in selected_files(report)))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
