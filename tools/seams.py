#!/usr/bin/env python3
"""BRIEF 661b (F): THE SEAM SET -- every census and single-seam test, by node id.

`make seams` runs what this prints. A census or a single-seam test holds a
property of the WHOLE tree (every site that can stamp a tag is declared, one
room read, the contract's routes), so a change anywhere can take it red while a
build's own targeted tests stay green. Before a build is handed back BUILT its
subagent runs `make seams` plus its targeted tests
(`docs/rules/worker-conduct.md` rule 5).

THE SET, resolved when it runs (stdlib only, the tree read by `ast`):

  * NAMED (planning's 661b ruling): the run_id-tag census
    (`tests/rules/test_yield.py::test_every_site_that_can_stamp_a_run_id_tag_is_declared`),
    571's reply/take-up census (`tests/rules/test_571_*`), the one-room-read seam
    (`tests/rules/test_mind_room_seam.py`), the contract tests (`tests/contract/`)
    and the push gate's shape tests (`tests/test_push_gate.py`, a test whose
    name or docstring says SHAPE);
  * FOUND: every test function under `tests/` whose name says census, every
    site / writer / caller / reader, is declared, or one seam
    (`CENSUS_NAME`), and every test file whose name says census or seam.

    python tools/seams.py            # node ids, one a line
    python tools/seams.py --count    # and the counts by kind, on stderr
"""

from __future__ import annotations

import ast
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
TESTS = REPO / "tests"

NAMED_IDS = ("tests/rules/test_yield.py::test_every_site_that_can_stamp_a_run_id_tag_is_declared",)
NAMED_GLOBS = ("tests/rules/test_571_*.py", "tests/rules/test_mind_room_seam.py")
NAMED_DIRS = ("tests/contract",)
PUSH_GATE = "tests/test_push_gate.py"
SHAPE = re.compile(r"SHAPE")
CENSUS_NAME = re.compile(
    r"census|every_site|every_writer|every_caller|every_reader|is_declared|one_seam",
    re.IGNORECASE)
CENSUS_FILE = re.compile(r"census|seam", re.IGNORECASE)
#: the replay set runs ALONE with the engine stopped (pyproject.toml), never here
EXCLUDED_DIRS = ("tests/replay",)


def _rel(path: pathlib.Path) -> str:
    return path.resolve().relative_to(REPO.resolve()).as_posix()


def _tests_in(path: pathlib.Path) -> list[tuple[str, ast.AST]]:
    """(node id suffix, def) for every test function: module level and in a
    `Test*` class."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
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


def select() -> dict[str, list[str]]:
    """The set by kind. A file taken whole is listed as the file; an id inside
    a file already taken whole is dropped."""
    whole: set[str] = set()
    for d in NAMED_DIRS:
        whole |= {_rel(p) for p in (REPO / d).rglob("test_*.py")}
    for g in NAMED_GLOBS:
        whole |= {_rel(p) for p in REPO.glob(g)}
    found_files = {_rel(p) for p in TESTS.rglob("test_*.py")
                   if CENSUS_FILE.search(p.stem)
                   and not _rel(p).startswith(EXCLUDED_DIRS)} - whole
    whole |= found_files
    ids: dict[str, list[str]] = {"named": [], "shape": [], "found": []}
    ids["named"] = [i for i in NAMED_IDS if i.split("::", 1)[0] not in whole]
    for name, node in _tests_in(REPO / PUSH_GATE):
        doc = ast.get_docstring(node) or ""
        if SHAPE.search(name) or SHAPE.search(doc):
            ids["shape"].append(f"{PUSH_GATE}::{name}")
    taken = set(ids["named"]) | set(ids["shape"])
    for path in sorted(TESTS.rglob("test_*.py")):
        rel = _rel(path)
        if rel in whole or rel.startswith(EXCLUDED_DIRS):
            continue
        for name, _node in _tests_in(path):
            node_id = f"{rel}::{name}"
            if CENSUS_NAME.search(name.split("::")[-1]) and node_id not in taken:
                ids["found"].append(node_id)
    return {"files": sorted(whole), **ids}


def main(argv: list[str]) -> int:
    got = select()
    for kind in ("files", "named", "shape", "found"):
        for item in got[kind]:
            print(item)
    if "--count" in argv:
        print("seams: " + ", ".join(f"{len(v)} {k}" for k, v in got.items())
              + f" ({sum(len(v) for v in got.values())} selections)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
