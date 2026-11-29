#!/usr/bin/env python3
"""BRIEF 661b (F): THE SEAM SET -- every test that reads the product's own source.

`make seams` runs what this prints. A census or a single-seam test holds a
property of the WHOLE tree (every site that can stamp a tag is declared, one
room read, the contract's routes, a stated number is the engine's), so a change
anywhere can take it red while a build's own targeted tests stay green. Before a
build is handed back BUILT its subagent runs `make seams` plus its targeted
tests (`docs/rules/worker-conduct.md` rule 5).

THE SET IS FOUND, NOT LISTED (planning's 661b-2 ruling). No file or test is
named here: a SEARCH AT RUN TIME scans the text of every `tests/**/test_*.py`
and takes

  * WHOLE, every file whose own source READS THE PRODUCT'S SOURCE OR PROMPTS
    (`READS`): `ast.parse` / `ast.walk`, `inspect.getsource*`, a path literal
    under a src tree (brain/src, mind/src, body/src, perception/src) or under
    prompts/ or docs/, a module imported by name (`import_module`), or a
    registry or census imported
    (an uppercase `*_KEYS` / `*_WRITES` / `FIGURES` / `ALLOWED` / `COUNTS` ...
    name in a `from ... import`, or read off `row_keys`);
  * WHOLE, every file whose path says contract, census or seam (`PATHS`);
  * NEVER WHOLE, a test of the gate tooling (`GATE_TOOLING`: a file whose
    docstring's first line names a `tools/` gate script): gate and test tooling
    lands on its own (worker-conduct rule 6), so a robot build cannot take it
    red, and its gate tests are a third of the set's time (316 of 916 s at
    661b-2). Its census-named tests and the push gate's SHAPE tests still run by
    id;
  * BY ID, in the files not taken whole, every test whose name says census,
    every site / writer / caller / reader, is declared, or one seam
    (`CENSUS_NAME`), and the push gate's tests whose name or docstring says
    SHAPE.

The set 661b-2 listed is held as a subset of this one
(`tests/fixtures/seams_661b/listed_at_661b2.txt`, `tests/test_661b_the_seam_set.py`).

A RED LAND ON A TEST THIS SELECTOR MISSED IS FIXED BY WIDENING THE PATTERN
(`READS`, `PATHS` or `CENSUS_NAME` below), never by naming the file: the miss is
a shape of source-reading the scan did not know, and the next test written that
way would be missed too. Add the arm to `test_661b_the_seam_set.py` that a new
file read that way is found.

    python tools/seams.py            # node ids and files, one a line
    python tools/seams.py --count    # and the file count, the selection count
                                     # and the scan's wall time, on stderr
    python tools/seams.py --why      # each file taken whole and the patterns
                                     # that took it, on stdout (nothing to run)
"""

from __future__ import annotations

import ast
import pathlib
import re
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
TESTS = REPO / "tests"

#: a census or registry name: `ROW_WRITES`, `VOTE_CENSUS_KEYS`, `FIGURES` ...
_CENSUS_WORD = (r"(?:[A-Z][A-Z0-9]*_)*"
                r"(?:KEYS|WRITES|READS|WRITERS|SITES|ROUTES|COUNTS|FIGURES|ALLOWED"
                r"|REGISTRY|CENSUS|DECLARED)\b")
_FROM_IMPORT = re.compile(r"^\s*from\s+[\w.]+\s+import\s+(\([^)]*\)|[^\n]*)", re.MULTILINE)
_CENSUS_NAME_RE = re.compile(r"\b" + _CENSUS_WORD)

#: WIDEN HERE when a land goes red on a source-reading test the scan missed.
READS: dict[str, re.Pattern[str]] = {
    "ast": re.compile(r"\bast\.(?:parse|walk)\("),
    "getsource": re.compile(r"\bgetsource(?:file|lines)?\("),
    "src_path": re.compile(
        r"""["'][^"'\n]*\b(?:brain|mind|body|perception)/src\b|["']src["']"""),
    "prompts_docs": re.compile(r"""["'](?:\.\./)*(?:prompts|docs)(?:/|["'])"""),
    "import_module": re.compile(r"\bimport_module\("),
    #: no `vars(m)` / `dir(m)` arm (661b-2 ruling (b)): it took 97 s of files
    #: no census needed; a census enumerating a module names it another way.
    "row_keys_census": re.compile(r"\b(?:row_keys|bk|rk|pk)\." + _CENSUS_WORD),
}
#: a registry imported by name is a pattern over the import's own names
REGISTRY_IMPORT = "registry_import"
#: tests of these are tooling tests (rule 6), never taken whole
GATE_TOOLING = re.compile(
    r"`?tools/(?:push_gate\.sh|four_gates\.sh|gate_room\.sh|nightly_receipt\.sh"
    r"|receipt_mode\.py|span_tests\.py|window_receipt\.sh|quiet_gate\.py|precheck\.sh"
    r"|push_take\.py|union_check\.py|wait_on\.sh|reconcile_collection\.py"
    r"|pytest_clock_shift\.py|pytest_order_shuffle\.py|test_orders\.py|seams\.py)`?")
PATHS = re.compile(r"^tests/contract/|census|seam", re.IGNORECASE)
CENSUS_NAME = re.compile(
    r"census|every_site|every_writer|every_caller|every_reader|is_declared|one_seam",
    re.IGNORECASE)
SHAPE = re.compile(r"SHAPE")
PUSH_GATE = "tests/test_push_gate.py"
#: the replay set runs ALONE with the engine stopped (pyproject.toml), never here
EXCLUDED_DIRS = ("tests/replay/",)


def _rel(path: pathlib.Path) -> str:
    return path.resolve().relative_to(REPO.resolve()).as_posix()


def reads(text: str) -> list[str]:
    """The READS patterns this source matches (empty: it reads no source)."""
    why = [name for name, pat in READS.items() if pat.search(text)]
    if any(_CENSUS_NAME_RE.search(m.group(1)) for m in _FROM_IMPORT.finditer(text)):
        why.append(REGISTRY_IMPORT)
    return why


def is_gate_tooling(text: str) -> bool:
    """A test of a `tools/` gate script, by its docstring's first line."""
    try:
        doc = ast.get_docstring(ast.parse(text)) or ""
    except SyntaxError:
        return False
    first = doc.strip().splitlines()[0] if doc.strip() else ""
    return bool(GATE_TOOLING.search(first))


def _tests_in(text: str, path: pathlib.Path) -> list[tuple[str, ast.AST]]:
    """(node id suffix, def) for every test function: module level and in a
    `Test*` class."""
    tree = ast.parse(text, filename=str(path))
    out: list[tuple[str, ast.AST]] = []
    for node in tree.body:
        is_def = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        if is_def and node.name.startswith("test"):
            out.append((node.name, node))
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            out += [(f"{node.name}::{f.name}", f) for f in node.body
                    if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and f.name.startswith("test")]
    return out


def scan(root: pathlib.Path | None = None) -> dict[str, list[str]]:
    """file -> why, for every file taken WHOLE under `root` (default `TESTS`)."""
    root = TESTS if root is None else root
    whole: dict[str, list[str]] = {}
    for path in sorted(root.rglob("test_*.py")):
        rel = _rel(path)
        if rel.startswith(EXCLUDED_DIRS):
            continue
        text = path.read_text(encoding="utf-8")
        if is_gate_tooling(text):
            continue
        why = reads(text)
        if PATHS.search(rel):
            why.append("path")
        if why:
            whole[rel] = why
    return whole


def select(root: pathlib.Path | None = None) -> dict[str, list[str]]:
    """The set by kind: `files` taken whole, and `shape` / `found` node ids in
    the files not taken whole."""
    root = TESTS if root is None else root
    whole = scan(root)
    ids: dict[str, list[str]] = {"shape": [], "found": []}
    for path in sorted(root.rglob("test_*.py")):
        rel = _rel(path)
        if rel in whole or rel.startswith(EXCLUDED_DIRS):
            continue
        for name, node in _tests_in(path.read_text(encoding="utf-8"), path):
            node_id = f"{rel}::{name}"
            doc = ast.get_docstring(node) or ""
            if rel == PUSH_GATE and (SHAPE.search(name) or SHAPE.search(doc)):
                ids["shape"].append(node_id)
            elif CENSUS_NAME.search(name.split("::")[-1]):
                ids["found"].append(node_id)
    return {"files": sorted(whole), **ids}


def main(argv: list[str]) -> int:
    t0 = time.monotonic()
    if "--why" in argv:
        for rel, why in scan().items():
            print(f"{rel}\t{','.join(why)}")
        return 0
    got = select()
    for kind in ("files", "shape", "found"):
        for item in got[kind]:
            print(item)
    if "--count" in argv:
        files = set(got["files"]) | {i.split("::", 1)[0] for i in got["shape"] + got["found"]}
        print(f"seams: {len(files)} files ({len(got['files'])} whole, "
              f"{len(got['shape']) + len(got['found'])} ids in the rest), "
              f"found in {time.monotonic() - t0:.2f} s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
