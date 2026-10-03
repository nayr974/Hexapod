#!/usr/bin/env python3
"""Does a rebase's incoming set publish code, and does any test READ a path in it?

The push gate's question, from CLAUDE.md's docs-only exception: a commit whose every path
is under `bench/` or `docs/` (or is `CLAUDE.md`, or a top-level `.md`) publishes no code,
and its union requirement is `make lint` plus a check that **no tracked file under `tests/`
or `tools/` reads any of those paths**. A docs page a test reads is a code path -- editing
it can turn a gate red -- so that check is what decides which route a push may take.

    python3 tools/union_check.py <base> <head>

      exit 0  every incoming path is docs-only AND nothing reads them: the narrow route
      exit 3  a code path arrived: the four gates, no exception
      exit 4  docs-only, but a test or tool READS one of them: the four gates
      exit 2  usage, or a POPULATION too small to trust (see `--min-tracked`)

**IT PRINTS ITS DENOMINATOR AND REFUSES AN EMPTY ONE.** A scan of nothing reports "READ
DEPENDENCIES (0)" and exits 0, which is a clean verdict from an empty population -- the
shape that read a missing log file as "0 ERROR, 0 WARNING" three times, and the shape
gx10-1 hit the same evening when a `sed` substitution whose target string did not exist
was verified by counting the string it was meant to remove: zero because it was never
there, read as zero because it had been removed. An absence check cannot tell those apart,
so this one states how many files it looked at and exits 2 below `--min-tracked`
(default 50) rather than returning a verdict it cannot support.

**WHY THIS IS AST-BASED, measured against the three shapes it replaces** (2026-10-03, on the
same incoming set of `CLAUDE.md` + `docs/HANDOFF-PLANNING-SESSION.md`):

  path-and-call on ONE line        1 hit   MISSED tests/test_quiet_gate.py:1588 entirely
  the filename alone              69 files for CLAUDE.md, all but one a citation
  a whitespace-normalised window   5 hits, 4 of them citations in docstrings
  THIS (AST, read calls only)      2 hits, which are the two real reads

The first failed OPEN -- `(REPO_ROOT / "docs" / "HANDOFF-PLANNING-SESSION.md").read_text()`
wraps across two lines, so a matcher that wants the path and the call on one line cannot see
it, and it gave a clean verdict on the CLAUDE.md read it could see. The second and third fail
SAFE but bury the one real read among citations: 71 hits were once printed above a push that
ran in the same command chain. A gate's output has to be small enough to read.

**ITS AUTHORITY IS THE FOUR-SHAPE TEST, NOT ITS DESIGN** (the planning session's wording,
2026-10-03). This is the SECOND implementation of this check written that day and the first
was blind, so what makes the tool trustworthy is the comparison above being driven in
`tests/test_union_check.py` -- each older shape implemented there and asserted to get the
wrong answer on the same inputs. Anyone who changes the hit-matching keeps that passing, or
the tool is a plausible instrument again rather than a measured one.

So for a `.py` file this parses the module and reports a path only where the string is an
argument of a read (`open`, `read_text`, `read_bytes`, `glob`, `iterdir`, `Path`) or part of
the `/` expression feeding one. A docstring or comment mentioning the path is not a node in
such a call and cannot be confused with one; a wrapped call is found because the parser does
not care where the newlines are. A non-Python tracked file has no AST, so those are reported
separately as MENTIONS, to be read by hand rather than counted as dependencies -- one verdict
over two different instruments would be the fault this tool exists to fix.
"""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

#: The prefixes the docs-only exception covers (CLAUDE.md's wording).
DOCS_PREFIXES = ("bench/", "docs/")
DOCS_FILES = ("CLAUDE.md",)

#: Calls whose arguments are a file being READ. `Path` is here because
#: `Path("x").read_text()` and `(ROOT / "x").read_text()` both reach a file through it.
READ_CALLS = frozenset({"open", "read_text", "read_bytes", "glob", "iterdir", "Path",
                        "load", "loads", "read"})


def is_docs_only(path: str) -> bool:
    """Does this path publish no code? Prefixes, `CLAUDE.md`, or a TOP-LEVEL `.md`.

    **A TRAVERSAL IS NEVER DOCS-ONLY.** `docs/../brain/x.py` starts with `docs/` and is a
    code path, and this test is what a classifier does for a living, so it refuses any path
    carrying a `..` segment rather than trusting the prefix. `git diff --name-only` emits
    normalised paths today, so nothing in this repository reaches it -- but a check whose
    correctness depends on its input never being adversarial is a check with a hole in it,
    and this one was found by its own test before it ever ran on a push.
    """
    if ".." in Path(path).parts or path.startswith("/"):
        return False
    return (path.startswith(DOCS_PREFIXES) or path in DOCS_FILES
            or ("/" not in path and path.endswith(".md")))


def _call_name(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return ""


def _strings_under(node: ast.AST) -> list[str]:
    return [n.value for n in ast.walk(node)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def py_read_hits(source: str, wanted: list[str]) -> list[tuple[str, int]]:
    """`(path, lineno)` for each `wanted` path read by a call in `source`.

    The whole call expression is searched, arguments and receiver chain alike, because the
    path may be the argument (`open(p)`) or the receiver (`(ROOT / "docs" / "x.md")
    .read_text()`). The segments are joined with `/` before matching, which is what makes a
    path spelt as `ROOT / "docs" / "x.md"` findable.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    hits: list[tuple[str, int]] = []
    seen: set[tuple[str, int]] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or _call_name(node) not in READ_CALLS:
            continue
        parts = _strings_under(node)
        if not parts:
            continue
        joined = "/".join(parts)
        for path in wanted:
            tail = path.rsplit("/", 1)[-1]
            if path in joined or any(s in (path, tail) for s in parts):
                #: ONE HIT PER (path, line). `Path("x").read_text()` is two nested calls
                #: and both match, so without this a plain read reports itself twice and a
                #: reader counting the output would double every dependency.
                hit = (path, getattr(node, "lineno", 0))
                if hit not in seen:
                    seen.add(hit)
                    hits.append(hit)
    return hits


def incoming_paths(base: str, head: str, *, repo: Path | None = None) -> list[str]:
    out = subprocess.run(["git", "diff", "--name-only", base, head],
                         cwd=repo, capture_output=True, text=True, check=True)
    return out.stdout.split()


def tracked_gate_files(*, repo: Path | None = None) -> list[str]:
    out = subprocess.run(["git", "ls-files", "tests", "tools"],
                         cwd=repo, capture_output=True, text=True, check=True)
    return out.stdout.split()


def scan(paths: list[str], files: list[str], *, repo: Path | None = None
         ) -> tuple[list[tuple[str, int, str]], list[tuple[str, str]]]:
    """`(reads, mentions)`: AST reads from `.py` files, mentions from everything else."""
    root = repo or Path.cwd()
    reads: list[tuple[str, int, str]] = []
    mentions: list[tuple[str, str]] = []
    for rel in files:
        try:
            text = (root / rel).read_text(encoding="utf8", errors="replace")
        except OSError:
            continue
        if rel.endswith(".py"):
            for path, line in py_read_hits(text, paths):
                reads.append((rel, line, path))
        else:
            flat = re.sub(r"\s+", " ", text)
            for path in paths:
                if path in flat or path.rsplit("/", 1)[-1] in flat:
                    mentions.append((rel, path))
    return sorted(set(reads)), sorted(set(mentions))


#: Below this many tracked files under `tests/` and `tools/`, the scan is not trusted. 558
#: non-bench `.py` exist today and about 300 are under those two trees, so 50 is a floor
#: against a COLLAPSE (a wrong cwd, a broken `ls-files`, a checkout with no tests) and not a
#: figure anybody has to maintain.
MIN_TRACKED = 50


def main(argv: list[str]) -> int:
    args = list(argv[1:])
    min_tracked = MIN_TRACKED
    if "--min-tracked" in args:
        i = args.index("--min-tracked")
        try:
            min_tracked = int(args[i + 1])
        except (IndexError, ValueError):
            print("usage: union_check.py <base> <head> [--min-tracked N]")
            return 2
        del args[i:i + 2]
    if len(args) != 2:
        print("usage: union_check.py <base> <head> [--min-tracked N]")
        return 2
    base, head = args
    paths = incoming_paths(base, head)
    print(f"incoming paths ({len(paths)}):")
    for path in paths:
        print("   ", path)
    code = [p for p in paths if not is_docs_only(p)]
    if code:
        print(f"CODE ARRIVED, the docs-only route is off ({len(code)}):")
        for path in code:
            print("   ", path)
        return 3
    gate_files = tracked_gate_files()
    #: THE DENOMINATOR, PRINTED BEFORE THE VERDICT, because a reader cannot tell a zero
    #: from a blind zero without it.
    print(f"scanned {len(gate_files)} tracked files under tests/ and tools/")
    if len(gate_files) < min_tracked:
        print(f"POPULATION TOO SMALL ({len(gate_files)} < {min_tracked}): refusing a "
              "verdict rather than reporting a clean scan of almost nothing")
        return 2
    reads, mentions = scan(paths, gate_files)
    print(f"READ DEPENDENCIES ({len(reads)}) -- a path inside a read call's own expression:")
    for rel, line, path in reads:
        print(f"    {rel}:{line}  reads  {path}")
    if mentions:
        print(f"non-Python mentions ({len(mentions)}), the weaker instrument, read by hand:")
        for rel, path in mentions:
            print(f"    {rel}  mentions  {path}")
    return 4 if reads else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
