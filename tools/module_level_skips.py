#!/usr/bin/env python3
"""The module-level skip census: the tests a green `make test` DID NOT COLLECT.

**WHY THIS EXISTS.** `tests/rules/test_perception_sev.py:81` is a column-0
`cv2 = pytest.importorskip("cv2", ...)`. A module-level `importorskip` raises
during COLLECTION, so pytest never discovers the file's test functions: the file
counts as ONE entry in a `-rs` listing (results 114:211 lists it as
"`test_perception_sev.py` 1") and its 34 test functions are in NO box's
`make test` total. Every total either box has quoted -- 8,121, 8,139, 8,153,
8,181, 8,195, 8,269 -- was blind to all 34, including the receipts running while
this was being found (CLAUDE.md, 2026-10-13).

A module-level `pytestmark` skipif is NOT this shape: it collects and then skips,
so it moves the skipped column and not the total. The two forms that stop
collection are a module-level `pytest.importorskip` and
`pytest.skip(..., allow_module_level=True)`, and this tool finds both.

**IT WALKS THE AST, NOT A GREP, AND IT PRINTS ITS DENOMINATOR.** Two greps were
tried the night this was found and each printed a clean wrong number: a bare
`importorskip` pattern also matches calls inside a function body (which skip one
test, not a module), and a hard-coded variable name misses
`np = pytest.importorskip("numpy")`. The AST asks the question the runtime asks
-- is this call a statement at module level -- and the scanned-file count is
printed before the verdict so a pointed-at-nothing run cannot read as a clean
one (CLAUDE.md: a checker's verdict is worth nothing until its count agrees with
what you already know is there).

**THE DECLARED TABLE IS THE POINT.** The census alone would be one more number
nobody reads. `DECLARED` names every file allowed to stop collection, the module
it needs, and THE TARGET THAT SUPPLIES IT, so a new such file reds
`tests/rules/test_module_level_skips.py` until somebody writes down how its
tests are ever to run. That is the half the 34 went eighteen days without.

Usage, and both forms are driven by `tests/rules/test_module_level_skips.py`:

    tools/module_level_skips.py                 the census over tests/
    tools/module_level_skips.py --receipt       the receipt's lines, indented
    tools/module_level_skips.py --root DIR      any tree (the test's tmp_path)

`--root` exists because a check that cannot be pointed at a tree WITHOUT such a
file can only ever be driven in its positive direction, and a check never seen
to report "none" is a check whose zero nobody has read (the pipeline-default
rule: the real path is the DEFAULT, never the only possibility).
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import pathlib
import sys

#: Every file allowed to stop collection, with the module it needs and the
#: command that supplies it. **The third column is the one that matters**: a
#: file whose tests nothing can run is a file whose tests nobody runs, and
#: "needs cv2" without "and here is the target" is how 34 tests sat outside
#: every total for eighteen days with their skip reason naming the overlay.
#:
#: `tests/` relative, so the declaration reads the way the receipt's log does.
DECLARED: dict[str, tuple[str, str]] = {
    "rules/test_perception_sev.py": (
        "cv2",
        #: **THE CITATION IS THE LINE A READER OPENS, SO IT IS RE-RESOLVED HERE**
        #: (274 step 6). This string printed `deploy/perception.service:193` as
        #: the authority for "the workspace venv deliberately carries no cv2";
        #: `:193` is mid-paragraph about `PERCEPTION_ALLOW_APP_RESTART` and says
        #: nothing about cv2 at all. The CLAIM is true and it lives in two
        #: places: the overlay paragraph (`:106-117`, "perception's
        #: pyproject.toml declares NO runtime dependencies on purpose ... `--with`
        #: layers an ephemeral environment on top", with
        #: `opencv-python-headless 5.0.0.93` named in its table) and the
        #: `ExecStart` that does it (`:233`). A wrong citation PRINTED TO A
        #: READER is the same fault family as `arm_watcher.sh:215`.
        "make test-overlay (the fifth step inside the receipt's test gate since "
        "2026-10-13; the workspace venv deliberately carries no cv2 -- "
        "perception's pyproject.toml declares no runtime dependencies and the "
        "two decoders are an overlay, deploy/perception.service:106-117, laid "
        "on by the unit's own ExecStart at :233)",
    ),
    "rules/test_perception_frame_snapshot.py": (
        "numpy",
        "make test (numpy 2.5.2 imports in the live venv on both boxes, "
        "measured 2026-10-13; the guard is for a bare checkout)",
    ),
    "body/test_shell_wsclient.py": (
        "websockets.sync.server",
        "make test (it imports in the live venv on both boxes, measured "
        "2026-10-13; the guard is for a bare checkout)",
    ),
}


def _module_level_skip(node: ast.stmt) -> str | None:
    """The module it needs, if this TOP-LEVEL statement stops collection.

    Both shapes carry the module as the first positional argument of
    `importorskip`; `pytest.skip(allow_module_level=True)` names no module and
    answers `-`, which is still a collection stop and still wants declaring.
    """
    call = node.value if isinstance(node, (ast.Assign, ast.Expr)) else None
    if not isinstance(call, ast.Call):
        return None
    func = call.func
    name = func.attr if isinstance(func, ast.Attribute) else (
        func.id if isinstance(func, ast.Name) else "")
    if name == "importorskip":
        first = call.args[0] if call.args else None
        return first.value if isinstance(first, ast.Constant) else "?"
    if name == "skip" and any(kw.arg == "allow_module_level" for kw in call.keywords):
        return "-"
    return None


def _test_functions(text: str) -> int:
    """A STATIC count, because the collected count is exactly what is missing.

    `def test_` at any indentation: a method on a test class counts too. This is
    the number pytest would have discovered had the import succeeded, and it is
    printed as "uncollected" and never folded into the skipped column, which
    does not contain them.
    """
    return sum(1 for line in text.splitlines() if line.lstrip().startswith("def test_"))


def importable(module: str) -> bool:
    """Does this module resolve IN THE INTERPRETER RUNNING THIS TOOL?

    **THIS IS THE HALF MY FIRST VERSION GOT WRONG, and it got it wrong in the
    direction this whole brief is about.** It reported all three declared files
    as "51 test(s) uncollected", when `numpy` and `websockets.sync.server`
    import in the live venv, so their `importorskip` returns the module,
    collection proceeds and their 17 tests ARE in every total. Only `cv2` is
    missing, so only its 34 are uncollected. A census that reports a POTENTIAL
    as an ACTUAL is one more confident wrong number -- the thing it was written
    to stop -- and the 51 was wrong by exactly the two files whose declaration
    says they are fine.

    So the answer depends on WHICH interpreter: run this tool with the venv's
    python (as `tools/four_gates.sh` does, through `uv run`) and it reports the
    gate's own truth; run it with a bare `python3` and it reports that
    interpreter's. The header line names the interpreter for that reason.

    `find_spec` rather than `import`: it answers without executing the module,
    and for a dotted name it imports only the parent packages.
    """
    if module in ("-", "?", "<unparseable>"):
        #: A collection stop with no module named: unconditional, so it can
        #: never be "importable" and its tests are always uncollected.
        return False
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def census(root: pathlib.Path) -> list[tuple[str, int, str, int, bool]]:
    """`(relative path, line, module, test count, importable)`, sorted.

    Returns the scanned denominator through `scanned()` rather than printing
    here, so a caller can compare it against what it already knows is there.
    """
    found = []
    for path in sorted(root.rglob("test_*.py")):
        try:
            tree = ast.parse(path.read_text())
        except (SyntaxError, UnicodeDecodeError):
            #: A file that will not parse cannot be collected either, so it is
            #: reported rather than skipped: silence here would be the same
            #: blindness this tool exists to end.
            found.append((str(path.relative_to(root)), 0, "<unparseable>", 0, False))
            continue
        for node in tree.body:
            module = _module_level_skip(node)
            if module is not None:
                found.append((str(path.relative_to(root)), node.lineno, module,
                              _test_functions(path.read_text()),
                              importable(module)))
    return found


def scanned(root: pathlib.Path) -> int:
    return sum(1 for _ in root.rglob("test_*.py"))


def main(argv: list[str] | None = None) -> int:
    here = pathlib.Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(here / "tests"),
                        help="the tree to scan (default: this repo's tests/)")
    parser.add_argument("--receipt", action="store_true",
                        help="the receipt's own lines, nothing else")
    args = parser.parse_args(argv)
    root = pathlib.Path(args.root)
    if not root.is_dir():
        print(f"module-level-skips: not a directory: {root}", file=sys.stderr)
        return 2

    found = census(root)
    stopping = [row for row in found if not row[4]]
    uncollected = sum(n for _, _, _, n, ok in found if not ok)
    collected = sum(n for _, _, _, n, ok in found if ok)
    #: THE DENOMINATOR FIRST, on the receipt path too. A zero here means either
    #: a clean tree or a tool pointed at nothing, and only the scanned count
    #: tells them apart. **AND THE INTERPRETER IS NAMED**, because whether a
    #: declared file stops collection is a fact about the venv the gate runs
    #: in, not about the tree (CLAUDE.md: a knob's state is read from the
    #: running process, and this is the same question for a module).
    print(f"module-skips {len(stopping)} of {len(found)} declared file(s) stop "
          f"collection here: {uncollected} test(s) uncollected, {collected} "
          f"collected, of {scanned(root)} test_*.py scanned "
          f"[{sys.executable}]")
    for rel, line, module, n, ok in found:
        target = DECLARED.get(rel, (None, "UNDECLARED: no target names how these run"))[1]
        if ok:
            print(f"  {rel}:{line} needs {module}: IMPORTS here, so its {n} "
                  f"test(s) are IN this total -- {target}")
        else:
            print(f"  {rel}:{line} needs {module}: {n} test(s) UNCOLLECTED by "
                  f"make test -- {target}")
    if not args.receipt and found:
        undeclared = [rel for rel, _, _, _, _ in found if rel not in DECLARED]
        if undeclared:
            print(f"UNDECLARED ({len(undeclared)}): " + ", ".join(undeclared))
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
