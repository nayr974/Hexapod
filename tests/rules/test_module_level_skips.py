"""TASK 160 A.3: the files allowed to stop COLLECTION, declared and pinned.

**THIS FILE EXISTS BECAUSE 34 TESTS HAD NEVER BEEN IN A TOTAL.**
`tests/rules/test_perception_sev.py:81` is a column-0
`cv2 = pytest.importorskip("cv2", ...)`; a module-level `importorskip` raises
during collection, so its 34 test functions were in no `make test` total either
box has ever quoted, and the file counted as ONE entry in a `-rs` listing
(results 114:211). It had a target the whole time -- `make test-overlay`, since
task 42 Part B -- and that target was in no gate, so nothing recorded when it
last ran or whether it was green (results 160 A.0).

The pin is the DECLARATION, not the count: a new file that stops collection
reds this file until somebody writes down the module it needs AND the command
that runs it. "Needs cv2" without "and here is the target" is the state the 34
sat in for eighteen days.

**WHAT THIS FILE DELIBERATELY DOES NOT ASSERT: that cv2 is missing.** Whether a
declared module imports is a fact about the box's venv, and a contract test
whose verdict depends on the box's runtime state is the `test_console_api.py`
503 fault (CLAUDE.md): it held only while no thumbnail file existed on the test
box and went red the day a producer was enabled. So the assertion is that the
tool's CLASSIFICATION agrees with `find_spec` for each declared file, which is
true on a GX10, on a bare checkout and on Ryan's laptop alike.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import module_level_skips as mls  # noqa: E402

TESTS = REPO / "tests"
TOOL = REPO / "tools" / "module_level_skips.py"


def _tool(*args: str) -> subprocess.CompletedProcess[str]:
    """THROUGH THE ENTRY POINT, with THIS interpreter.

    A gate is driven through its entry point, never by calling its internals
    (CLAUDE.md, the empty-bound trap: a gate called directly bypassed its own
    argument parsing and ran its clause at `''`). `sys.executable` so the
    subprocess answers the importability question the same way this process
    does -- otherwise the two halves of this file would disagree about which
    venv they are talking about, which is the fault the tool's header line
    exists to prevent.
    """
    return subprocess.run([sys.executable, str(TOOL), *args],
                          capture_output=True, text=True, cwd=REPO)


# ------------------------------------------------------------------ the pin


def test_THE_SET_OF_FILES_THAT_STOP_COLLECTION_IS_THE_DECLARED_SET():
    """EQUALITY, not containment, so a new file reds this and an obsolete
    declaration reds it too.

    A `<=` here would let the next column-0 `importorskip` into the tree in
    silence, which is the whole of what happened to the 34. The same choice
    `HEALTH_WRITES` makes against `/health`'s top-level keys.
    """
    found = {rel for rel, _, _, _, _ in mls.census(TESTS)}
    assert found == set(mls.DECLARED), (
        f"undeclared: {sorted(found - set(mls.DECLARED))}; "
        f"declared but no longer present: {sorted(set(mls.DECLARED) - found)}")


def test_EVERY_DECLARATION_NAMES_THE_MODULE_AND_THE_COMMAND_THAT_RUNS_IT():
    """The third column is the one that matters, so it is asserted to exist.

    A declaration that named only the module would record the blindness
    instead of ending it.
    """
    for rel, (module, target) in mls.DECLARED.items():
        assert module, rel
        assert "make " in target, (
            f"{rel}'s declaration must name the command that runs its tests, "
            f"not only the module it needs: {target!r}")
        assert (TESTS / rel).is_file(), f"{rel} is declared and does not exist"


def test_THE_DECLARED_TARGET_IS_A_REAL_MAKE_TARGET():
    """A target that does not exist is the citation fault in a declaration.

    Read from the Makefile's `.PHONY` line, which lists them, rather than by
    grepping for `^<name>:` -- a recipe line inside another target would match.
    """
    phony = ""
    for line in (REPO / "Makefile").read_text().splitlines():
        if line.startswith(".PHONY:"):
            phony = line
            break
    assert phony, "the Makefile has no .PHONY line to read the targets from"
    for rel, (_, target) in mls.DECLARED.items():
        name = target.split("make ", 1)[1].split()[0].rstrip("(,")
        assert f" {name}" in phony, (
            f"{rel} names `make {name}`, which is not in the Makefile's .PHONY")


def test_THE_CLASSIFICATION_AGREES_WITH_find_spec_ON_THIS_BOX():
    """Not "cv2 is missing" -- that is the box's state and would rot.

    What is asserted is the implication, which holds everywhere: a module that
    resolves means the file COLLECTS and its tests are in the total; one that
    does not means they are uncollected. On gx10-2 on 2026-10-13 that reads 34
    uncollected (cv2) and 17 collected (numpy 11, websockets 6), and on a bare
    checkout it would read 51 uncollected -- both correct, which is why the
    tool prints `sys.executable` beside the numbers.
    """
    for rel, _line, module, _n, ok in mls.census(TESTS):
        assert ok is (importlib.util.find_spec(module) is not None), rel


# --------------------------------------------------------- the tool, driven


def test_THE_HEADER_CARRIES_THE_DENOMINATOR_AND_THE_INTERPRETER():
    """A zero with no denominator cannot be told from a tool pointed at nothing.

    CLAUDE.md's checker rule: the count agrees with what you already know is
    there before the verdict is read. And the interpreter, because the
    uncollected count is a fact about a venv.
    """
    got = _tool("--receipt")
    assert got.returncode == 0, got.stderr
    head = got.stdout.splitlines()[0]
    assert "of 296 test_*.py scanned" in head or "test_*.py scanned" in head, head
    assert sys.executable in head, head
    #: The per-file lines and the headline cannot disagree: the sums are
    #: asserted against the census the same call computed.
    rows = mls.census(TESTS)
    assert f"{sum(n for _, _, _, n, ok in rows if not ok)} test(s) uncollected" in head
    assert f"{sum(n for _, _, _, n, ok in rows if ok)} collected" in head


def test_A_TREE_WITH_NO_SUCH_FILE_REPORTS_NONE_AND_EXITS_ZERO(tmp_path):
    """**THE DIRECTION A CHECK LIKE THIS IS NEVER DRIVEN IN.**

    An instrument that has only ever been shown a tree WITH the thing it looks
    for has never had its zero read, and a grep pointed at nothing prints the
    same clean nothing as a grep that found nothing (CLAUDE.md, the eighth
    blind instrument of 2026-10-03). `--root` exists for this arm.
    """
    (tmp_path / "test_plain.py").write_text("def test_a():\n    pass\n")
    got = _tool("--root", str(tmp_path))
    assert got.returncode == 0, got.stderr
    assert "0 of 0 declared file(s) stop collection here" in got.stdout, got.stdout
    assert "of 1 test_*.py scanned" in got.stdout, got.stdout


def test_AN_UNDECLARED_COLLECTION_STOP_IS_NAMED_AND_EXITS_NON_ZERO(tmp_path):
    """The arm that makes the pin a gate rather than a disclosure.

    A surviving mutant recorded in prose is a disclosure and a disclosure
    guards nothing (gx10-1, 2026-10-13); this is the same rule for a rule.
    """
    (tmp_path / "test_new.py").write_text(
        'import pytest\nzz = pytest.importorskip("nosuchmod")\n\n'
        'def test_b():\n    pass\n')
    got = _tool("--root", str(tmp_path))
    assert got.returncode == 1, got.stdout
    assert "UNDECLARED (1): test_new.py" in got.stdout, got.stdout
    assert "1 test(s) UNCOLLECTED" in got.stdout, got.stdout


def test_A_SKIP_WITH_allow_module_level_IS_THE_OTHER_SHAPE(tmp_path):
    """`pytest.skip(..., allow_module_level=True)` stops collection too.

    Zero files in this tree use it, so it is driven on a built one rather than
    left as an untested branch of the matcher -- the enumeration must cover
    the class, not the one member we happen to have.
    """
    (tmp_path / "test_gone.py").write_text(
        'import pytest\npytest.skip("not here", allow_module_level=True)\n\n'
        'def test_c():\n    pass\n')
    got = _tool("--root", str(tmp_path))
    assert got.returncode == 1, got.stdout
    assert "needs -:" in got.stdout, got.stdout


def test_A_pytestmark_SKIPIF_IS_NOT_THIS_SHAPE_AND_IS_NOT_REPORTED(tmp_path):
    """The discriminator, because confusing the two is the easy mistake.

    A module-level `pytestmark` skipif COLLECTS and then skips, so it moves the
    skipped column and the total is unaffected -- nothing is hidden and there
    is nothing to declare. A matcher that reported it would cry wolf on every
    conditional test file in the tree.
    """
    (tmp_path / "test_marked.py").write_text(
        'import pytest\npytestmark = pytest.mark.skipif(True, reason="nope")\n\n'
        'def test_d():\n    pass\n')
    got = _tool("--root", str(tmp_path))
    assert got.returncode == 0, got.stdout
    assert "0 of 0 declared file(s)" in got.stdout, got.stdout


def test_AN_importorskip_INSIDE_A_FUNCTION_IS_NOT_A_COLLECTION_STOP(tmp_path):
    """Why the matcher reads `tree.body` and not every call in the file.

    A call inside a test body skips THAT test, which the skipped column
    already shows. A grep for `importorskip` cannot tell the two apart, and
    that is the second of the two wrong numbers the greps printed.
    """
    (tmp_path / "test_inner.py").write_text(
        'import pytest\n\n\ndef test_e():\n'
        '    pytest.importorskip("nosuchmod")\n')
    got = _tool("--root", str(tmp_path))
    assert got.returncode == 0, got.stdout
    assert "0 of 0 declared file(s)" in got.stdout, got.stdout
