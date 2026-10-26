"""`tools/span_tests.py`: which test files a span's own changes reach.

**WHY THIS TOOL EXISTS, AND THEREFORE WHAT THIS FILE HAS TO PROVE.** gates246's
first receipt spent a FULL window -- about eighty minutes, Tier A down on gx10-1
-- to report 40 failures in two files its span did not name: 34 in
`tests/test_window_receipt.py` and 6 in `tests/test_nightly_receipt.py`. The span
changed `tools/window_receipt.sh` and `tools/nightly_receipt.sh`; their test
files were not in it, so nothing ran them by hand. `make precheck` runs this
tool's answer, so the one arm that matters here is the one that puts those two
files back in the set -- and it is driven against the REAL repo, with the
measurement that the brief's suggested instrument returns zero on them.

Every other arm is built on a FIXTURE REPO under `tmp_path`: a real `git init`,
because the tool's population is `git ls-files` and a stubbed git would be a
test of the stub.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools" / "span_tests.py"

sys.path.insert(0, str(REPO / "tools"))
import span_tests as st  # noqa: E402
import union_check as uc  # noqa: E402

GIT_ENV = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null",
           "GIT_CONFIG_SYSTEM": "/dev/null",
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}


def run(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", str(TOOL), "--repo", str(repo), *args],
                          capture_output=True, text=True, env=GIT_ENV)


def fixture_repo(tmp_path: Path, extra_tests: int = 0) -> Path:
    """A tiny checkout whose shape is the one fault this tool is about.

    `brain/src/brain/thing.py` is a module; `tests/rules/test_thing.py` imports
    it FROM ANOTHER DIRECTORY, which is the case the brief names and the case a
    filename-matching selector cannot see; `tests/test_unrelated.py` imports
    nothing of the sort and is the negative control, because a selector that
    returned everything would pass every positive arm in this file.
    """
    root = tmp_path / "fix"
    (root / "brain/src/brain").mkdir(parents=True)
    (root / "tests/rules").mkdir(parents=True)
    (root / "tools").mkdir()
    (root / "pyproject.toml").write_text('[project]\nname = "f"\nversion = "0"\n')
    (root / "brain/src/brain/__init__.py").write_text("")
    (root / "brain/src/brain/thing.py").write_text("VALUE = 1\n")
    (root / "brain/src/brain/other.py").write_text("VALUE = 2\n")
    (root / "tools/a_tool.sh").write_text("#!/usr/bin/env bash\n:\n")
    (root / "tests/rules/test_thing.py").write_text(
        "from brain.thing import VALUE\n\n\ndef test_v():\n    assert VALUE == 1\n")
    (root / "tests/test_unrelated.py").write_text(
        "import json\n\n\ndef test_j():\n    assert json\n")
    (root / "tests/test_names_the_tool.py").write_text(
        'from pathlib import Path\n\nTOOL = Path("tools/a_tool.sh")\n\n\n'
        "def test_t():\n    assert TOOL\n")
    for i in range(extra_tests):
        (root / f"tests/test_filler_{i}.py").write_text("def test_f():\n    pass\n")
    for cmd in (["git", "init", "-q", "-b", "main", "."],
                ["git", "add", "-A"],
                ["git", "commit", "-qm", "base"]):
        subprocess.run(cmd, cwd=root, check=True, env=GIT_ENV, capture_output=True)
    return root


# ---------------------------------------------------------------- the three cases
# the brief names (step 3), each on the fixture repo.


def test_A_CHANGED_MODULE_SELECTS_ITS_IMPORTER_IN_ANOTHER_DIRECTORY(tmp_path):
    """The brief's first case. `tests/rules/test_thing.py` is two directories
    away from `brain/src/brain/thing.py` and shares no part of its name, so only
    an import walk can connect them -- and `tests/test_unrelated.py` must NOT be
    selected, or the walk is returning the population and calling it a set."""
    root = fixture_repo(tmp_path)
    got = run(root, "--min-tracked", "3", "--paths", "brain/src/brain/thing.py")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "select importer  tests/rules/test_thing.py  imports brain.thing" in got.stdout
    assert "tests/test_unrelated.py" not in got.stdout, got.stdout
    assert "verdict: SET -- 1 test file(s) selected" in got.stdout, got.stdout


def test_A_CHANGED_TEST_FILE_IS_ITS_OWN_SELECTION(tmp_path):
    """The brief's second case, and the cheapest of the three. It is reported
    under its own matcher name (`in-span`) rather than folded into the others,
    because the three are three different strengths of evidence."""
    root = fixture_repo(tmp_path)
    got = run(root, "--min-tracked", "3", "--paths", "tests/test_unrelated.py")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "select in-span   tests/test_unrelated.py" in got.stdout, got.stdout
    assert "verdict: SET -- 1 test file(s) selected" in got.stdout, got.stdout


def test_A_DOCS_SPAN_IS_AN_EMPTY_SET_AND_IS_NOT_A_RED(tmp_path):
    """The brief's third case. **AN INAPPLICABLE QUESTION IS NOT A CLEAN SCAN**,
    and the verdict word says which it is: there is nothing for a test to be
    ABOUT, so an empty set is the right answer and `make precheck` still runs
    `make lint`. The docs-only rule is `union_check.is_docs_only`'s, imported and
    not respelled."""
    root = fixture_repo(tmp_path)
    got = run(root, "--min-tracked", "3", "--paths",
              "docs/CURRENT.md", "CLAUDE.md", "bench/247/x.log")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "verdict: EMPTY (NOT APPLICABLE)" in got.stdout, got.stdout
    assert "3 of 3 path(s) are docs-only" in got.stdout, got.stdout
    assert "select " not in got.stdout, got.stdout


def test_AN_EMPTY_SET_OVER_A_CODE_SPAN_IS_A_RED(tmp_path):
    """Brief 247 step 1, in its own words: "an empty set over a code span is a
    red, not a pass". Either the change has no test or the tool failed to find
    it, and a pre-check that cannot tell those two from "docs only" would hand
    a receipt a green it never earned."""
    root = fixture_repo(tmp_path)
    got = run(root, "--min-tracked", "3", "--paths", "deploy/unit.service")
    assert got.returncode == 4, got.stdout + got.stderr
    assert "verdict: EMPTY OVER A CODE SPAN" in got.stdout, got.stdout
    assert "NOT ONE of the 3 tracked test files" in got.stdout, got.stdout


# ---------------------------------------------------------------- the gates246 case


def test_THE_TWO_FILES_THAT_COST_gates246_ITS_RECEIPT_ARE_IN_THE_SET():
    """**THE ARM THIS WHOLE TOOL IS FOR**, driven against the REAL repo because
    the subject is this repository's own test files and a fixture would be a
    test of the fixture.

    AND IT CARRIES THE MEASUREMENT THAT MADE THE `named` MATCHER NECESSARY.
    The brief said to use `tools/union_check.py`'s walker, "since the same AST
    walk answers 'which tests import the modules this span touched'". It does
    not: a shell script is not a module, and the walker matches a path inside a
    READ CALL's own expression while `tests/test_window_receipt.py` spells its
    subject as `TOOL = REPO / "tools/window_receipt.sh"` -- a `BinOp` under no
    call at all. Both halves are asserted here, so the day somebody replaces the
    `named` matcher with an import walk this file says why that cannot work.
    """
    pair = {"tools/window_receipt.sh": "tests/test_window_receipt.py",
            "tools/nightly_receipt.sh": "tests/test_nightly_receipt.py"}
    #: THE BRIEF'S INSTRUMENT, SEEN TO READ ZERO on exactly this pair.
    for tool, test in pair.items():
        hits = uc.py_read_hits((REPO / test).read_text(), [tool])
        assert hits == [], (test, tool, hits)
        #: and it is not blind in general -- the denominator for that zero.
        assert uc.py_read_hits((REPO / "tests/test_four_gates.py").read_text(),
                               ["tools/four_gates.sh"]), \
            "union_check's walker finds nothing anywhere: the zero above is the tool"
    got = run(REPO, "--paths", *pair)
    assert got.returncode == 0, got.stdout + got.stderr
    for tool, test in pair.items():
        assert f"select named     {test}  names {tool}" in got.stdout, got.stdout


# ---------------------------------------------------------------- the denominators


def test_A_POPULATION_BELOW_THE_FLOOR_REFUSES_RATHER_THAN_SCANNING_ALMOST_NOTHING(
        tmp_path):
    """**A SCAN OF NOTHING REPORTS A CLEAN SCAN**, which is the shape that read a
    missing log as "0 ERROR, 0 WARNING" three times. A `git ls-files` that
    collapsed -- a wrong cwd, a checkout with no tests -- must not come back as
    "no test reaches this span". Same floor and same reasoning as
    `union_check.MIN_TRACKED`, and UNMEASURED is its own verdict word, never an
    empty set."""
    root = fixture_repo(tmp_path)
    got = run(root, "--paths", "brain/src/brain/thing.py")
    assert got.returncode == 2, got.stdout + got.stderr
    assert "verdict: UNMEASURED" in got.stdout, got.stdout
    assert "below --min-tracked" in got.stdout, got.stdout
    #: the floor is a FLOOR and not a wall: above it the same span answers.
    ok = run(fixture_repo(tmp_path / "b", extra_tests=60), "--paths",
             "brain/src/brain/thing.py")
    assert ok.returncode == 0, ok.stdout + ok.stderr


def test_AN_UNREADABLE_SPAN_IS_UNMEASURED_AND_NEVER_AN_EMPTY_SET(tmp_path):
    """`receipt_mode.span_paths` RAISES rather than returning `[]` when git
    cannot answer, and this tool carries that through instead of flattening it.
    An unreadable span and a span with no tests are opposite findings and only
    one of them is safe to proceed on -- which is the fault results 246 part 4
    records as "a failed fetch was read as nothing to compare against"."""
    root = fixture_repo(tmp_path, extra_tests=60)
    got = run(root, "--base", "refs/heads/no-such-branch")
    assert got.returncode == 2, got.stdout + got.stderr
    assert "verdict: UNMEASURED" in got.stdout, got.stdout
    assert "merge base" in got.stdout, got.stdout


def test_A_FILE_THAT_COULD_NOT_BE_PARSED_IS_NAMED_AND_NOT_COUNTED_AS_CLEAN(tmp_path):
    """A test file whose AST will not build was never searched, and a walk that
    swallowed it would answer "nothing imports this" from a population it did
    not read. It is named, and `parsed` is printed beside the population size so
    the two numbers can be compared."""
    root = fixture_repo(tmp_path, extra_tests=60)
    (root / "tests/test_broken.py").write_text("def test_x(:\n")
    subprocess.run(["git", "add", "tests/test_broken.py"], cwd=root, check=True,
                   env=GIT_ENV, capture_output=True)
    subprocess.run(["git", "commit", "-qm", "broken"], cwd=root, check=True,
                   env=GIT_ENV, capture_output=True)
    got = run(root, "--paths", "brain/src/brain/thing.py")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "UNPARSEABLE tests/test_broken.py" in got.stdout, got.stdout
    assert "unparseable 1" in got.stdout, got.stdout
    #: parsed is ONE SHORT of the population, and the arm says so in numbers
    #: rather than trusting the word.
    line = next(ln for ln in got.stdout.splitlines() if ln.startswith("scanned "))
    total = int(line.split()[1])
    parsed = int(line.split("parsed ")[1].split(",")[0])
    assert parsed == total - 1, line


def test_THE_WALK_COUNTS_THE_RELATIVE_IMPORTS_IT_CANNOT_RESOLVE(tmp_path):
    """`from . import x` has no dotted name without knowing the file's package,
    and `tests/` is not one. A walker that dropped them silently would report a
    zero about a population it had partly skipped, so the count is printed. It
    is non-zero in the real tree (14 today), which is what makes the line a
    reading rather than a constant."""
    root = fixture_repo(tmp_path, extra_tests=60)
    (root / "tests/rules/test_relative.py").write_text(
        "from .test_thing import VALUE\n\n\ndef test_r():\n    assert VALUE\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True, env=GIT_ENV,
                   capture_output=True)
    subprocess.run(["git", "commit", "-qm", "rel"], cwd=root, check=True,
                   env=GIT_ENV, capture_output=True)
    got = run(root, "--paths", "brain/src/brain/thing.py")
    assert "unresolved relative imports 1" in got.stdout, got.stdout
    real = run(REPO, "--paths", "brain/src/brain/row_keys.py")
    assert "unresolved relative imports 0" not in real.stdout, real.stdout


# ---------------------------------------------------------------- the unit rules


def test_THE_SOURCE_ROOTS_ARE_THE_CLASSIFIERS_FOUR_AND_NOT_A_COPY():
    """FOUR AND NOT THREE: a brief on 2026-10-02 named three src dirs and `mind`
    resolved to the live tree. The tuple is derived from
    `receipt_mode.PACKAGES`, so a fifth package is covered the day it lands
    rather than the day somebody remembers this file."""
    import receipt_mode  # noqa: PLC0415
    assert st.PKG_SRC == tuple(f"{p}/src/" for p in receipt_mode.PACKAGES)
    assert len(st.PKG_SRC) == 4, st.PKG_SRC


@pytest.mark.parametrize("path,want", [
    ("brain/src/brain/thing.py", ["brain.thing"]),
    ("perception/src/perception/row_keys.py", ["perception.row_keys"]),
    ("mind/src/mind/a/b.py", ["mind.a.b"]),
    ("body/src/body/__init__.py", ["body"]),
    ("brain/src/brain/pkg/__init__.py", ["brain.pkg"]),
    ("tools/union_check.py", ["union_check", "tools.union_check"]),
    ("tools/window_receipt.sh", []),
    ("Makefile", []),
    ("docs/CURRENT.md", []),
])
def test_THE_MODULE_NAME_OF_A_CHANGED_PATH(path, want):
    """`__init__.py` is its PACKAGE and not a module called `__init__`, and a
    `tools/` file is importable by BOTH spellings -- `tests/test_union_check.py`
    does `sys.path.insert(...tools); import union_check`, while `make test-clock`
    puts `tools` on PYTHONPATH. A name is searched in every spelling it has."""
    assert st.modules_for(path) == want


def test_from_a_b_import_c_CONTRIBUTES_BOTH_SPELLINGS():
    """`from brain.integrations import roon` is the one form in which an
    imported SUBMODULE hides inside the `names` list rather than in `module`.
    A walk that read only `node.module` would miss every test that imports a
    changed module that way."""
    names, relative = st.imported_names("from brain.integrations import roon\n")
    assert "brain.integrations" in names and "brain.integrations.roon" in names
    assert relative == 0
    assert st.imports_any(names, {"brain.integrations.roon"}) == \
        ["brain.integrations.roon"]
    #: AND THE PARENT PACKAGE ALONE IS NOT A HIT ON A CHANGED CHILD, or every
    #: test importing `brain` would be selected by every change under it.
    plain, _ = st.imported_names("import brain\n")
    assert st.imports_any(plain, {"brain.integrations.roon"}) == []
