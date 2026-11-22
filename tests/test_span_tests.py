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


def fixture_repo(tmp_path: Path, extra_tests: int = 0, arms: bool = False) -> Path:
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
    if arms:
        #: **THE DECLARED ARM AND ITS NEGATIVE CONTROL** (340), opt-in so every
        #: arm above keeps the population it names in its own assertions.
        #: `test_an_arm.py` DECLARES itself with the mark; `test_mentions.py`
        #: only spells it in a docstring and a string constant, which is the one
        #: way a grep and an AST read disagree -- and the disagreement is the
        #: point, because a grep over this repo's own tools would count
        #: `span_tests.py`'s docstring as two declarations.
        (root / "tests/rules/test_an_arm.py").write_text(
            "import pytest\n\npytestmark = pytest.mark.whole_tree\n\n\n"
            "def test_a():\n    assert True\n")
        (root / "tests/test_mentions.py").write_text(
            '"""This file talks about pytest.mark.whole_tree and declares nothing."""\n'
            'MARK = "pytest.mark.whole_tree"\n\n\n'
            "def test_m():\n    assert MARK\n")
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
    assert ("verdict: SET -- 1 of 3 tracked test file(s) selected for this span"
            in got.stdout), got.stdout


def test_A_CHANGED_TEST_FILE_IS_ITS_OWN_SELECTION(tmp_path):
    """The brief's second case, and the cheapest of the three. It is reported
    under its own matcher name (`in-span`) rather than folded into the others,
    because the three are three different strengths of evidence."""
    root = fixture_repo(tmp_path)
    got = run(root, "--min-tracked", "3", "--paths", "tests/test_unrelated.py")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "select in-span   tests/test_unrelated.py" in got.stdout, got.stdout
    assert ("verdict: SET -- 1 of 3 tracked test file(s) selected for this span"
            in got.stdout), got.stdout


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


# ------------------------------------------- 340: the whole-tree arms, and the
# three states a reader has to be able to tell apart


def test_340_A_WHOLE_TREE_ARM_IS_SELECTED_WHATEVER_THE_DIFF_TOUCHED(tmp_path):
    """**A SPAN THAT TOUCHES ONE MODULE STILL RUNS THE ARMS WHOSE POPULATION IS
    THE TREE**, and they are reported under their own matcher word.

    338's receipt (gx10-1) went RED on `tests/test_no_worktree_root_is_spelled.py`
    thirteen minutes after a GREEN `make precheck`: the guard reads every `.py`
    and `.sh` under `tests/` and `tools/`, so a change anywhere is its input and
    no span ever names it. The arm is `always` and not `named` or `importer`
    because it is not evidence about this span at all -- it is a file that is in
    every span by construction, and a reader who cannot see which word selected
    a file cannot tell the two apart.
    """
    root = fixture_repo(tmp_path, arms=True)
    got = run(root, "--min-tracked", "3", "--paths", "brain/src/brain/thing.py")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "select importer  tests/rules/test_thing.py  imports brain.thing" in got.stdout
    assert "select always    tests/rules/test_an_arm.py  whole-tree arm" in got.stdout
    #: AND IT IS IN THE FILE THE CALLER RUNS, not only in the prose.
    out = tmp_path / "sel.txt"
    got = run(root, "--min-tracked", "3", "--out", str(out),
              "--paths", "brain/src/brain/thing.py")
    assert got.returncode == 0, got.stdout + got.stderr
    assert sorted(out.read_text().split()) == [
        "tests/rules/test_an_arm.py", "tests/rules/test_thing.py"], out.read_text()


def test_340_A_MENTION_OF_THE_MARK_IS_NOT_A_DECLARATION(tmp_path):
    """**THE DECLARATION IS AN `ast.Attribute`, SO A STRING IS NOT ONE**, and the
    negative control is a file that spells `pytest.mark.whole_tree` in a
    docstring and in a string constant and declares nothing.

    This is not a hypothetical distinction in this repo: `tools/span_tests.py`'s
    own docstring spells the mark twice and `tests/rules/test_mind_mood.py`
    discusses markers in prose, so a grep for the name would have counted a
    tool's documentation as two arms and then reported the total with a straight
    face. The brief also warned that a grep over test NAMES finds nothing: none
    of the three real arms names itself one.
    """
    root = fixture_repo(tmp_path, arms=True)
    got = run(root, "--min-tracked", "3", "--paths", "brain/src/brain/thing.py")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "tests/test_mentions.py" not in got.stdout, got.stdout
    assert "1 arm(s) declared in this tree" in got.stdout, got.stdout
    #: and the reader is the one the tool uses, asked directly over both files.
    assert st.declares_whole_tree(
        __import__("ast").parse((root / "tests/rules/test_an_arm.py").read_text()))
    assert not st.declares_whole_tree(
        __import__("ast").parse((root / "tests/test_mentions.py").read_text()))


def test_340_THE_COUNTS_LINE_TELLS_THE_THREE_STATES_APART(tmp_path):
    """**N OF M IS JUST A DIFFERENT NUMBER TO MISREAD UNLESS THE SPLIT IS THERE.**
    A file is in the set because this span reached it, or because it is an arm
    every span is in, or it is not in the set at all -- three states, and the
    line prints all three with the declared total beside them, because "the
    whole-tree arms" is a set somebody had to define and a reader is owed its
    size.
    """
    root = fixture_repo(tmp_path, arms=True)
    got = run(root, "--min-tracked", "3", "--paths", "brain/src/brain/thing.py")
    assert got.returncode == 0, got.stdout + got.stderr
    line = next(ln for ln in got.stdout.splitlines() if ln.startswith("counts: "))
    assert line == (
        "counts: 2 of 5 tracked test file(s) selected -- 1 reached by this span "
        "(in-span 0, importer 1, named 0), 1 whole-tree arm(s) always included, "
        "3 not in the span; 1 arm(s) declared in this tree "
        "(pytest.mark.whole_tree, read by AST)"), line
    #: AND THE VERDICT CARRIES THE DENOMINATOR AND THE WORD THE RECEIPT NEEDS.
    assert ("verdict: SET -- 2 of 5 tracked test file(s) selected for this span "
            "(1 reached by the span's own changes, 1 whole-tree arm(s) always "
            "included); the receipt runs all 5") in got.stdout, got.stdout


def test_340_THE_COUNTS_FILE_IS_WHERE_A_CALLER_READS_N_AND_M(tmp_path):
    """`tools/precheck.sh` has to print a DENOMINATOR, and a denominator scraped
    out of a tool's prose is one reworded sentence away from being wrong -- which
    is the same rule the `--out` file already serves for the selection itself
    (`precheck.sh`: "THE DENOMINATOR, READ FROM THE FILE THE TOOL WROTE AND NOT
    FROM ITS PROSE"). It is written on every MEASURED path, the two empty
    verdicts included."""
    root = fixture_repo(tmp_path, arms=True)
    cnt = tmp_path / "counts.txt"
    got = run(root, "--min-tracked", "3", "--counts", str(cnt),
              "--paths", "brain/src/brain/thing.py")
    assert got.returncode == 0, got.stdout + got.stderr
    assert dict(ln.split() for ln in cnt.read_text().splitlines()) == {
        "selected": "2", "population": "5", "reached": "1",
        "always": "1", "declared": "1"}, cnt.read_text()
    #: A DOCS-ONLY SPAN IS A MEASURED PATH AND GETS ITS COUNTS TOO: "0" with no
    #: population beside it is the sentence 338's reader was handed.
    got = run(root, "--min-tracked", "3", "--counts", str(cnt),
              "--paths", "docs/CURRENT.md")
    assert got.returncode == 0, got.stdout + got.stderr
    assert dict(ln.split() for ln in cnt.read_text().splitlines())["population"] == "5"


def test_340_AN_ALWAYS_ARM_DOES_NOT_TURN_THE_EXIT_4_RED_INTO_A_PASS(tmp_path):
    """**THE VERDICT IS DECIDED ON WHAT THE SPAN REACHED, THE NUMBER ON WHAT WILL
    RUN**, and this is the one arm that pins the difference.

    Brief 247's whole finding is that an empty set over a code span is a RED and
    not a pass. An arm that is in every span by construction would make that set
    never empty, and 340 would have deleted 247's only finding while adding its
    own. So `reached` decides the word and the exit code; `selected` is
    `reached` plus the arms. And a DOCS-ONLY span adds no arms at all: `make
    lint` is the whole pre-check for one, which is the docs-only push route
    CLAUDE.md already carries.
    """
    root = fixture_repo(tmp_path, arms=True)
    got = run(root, "--min-tracked", "3", "--paths", "deploy/unit.service")
    assert got.returncode == 4, got.stdout + got.stderr
    assert "verdict: EMPTY OVER A CODE SPAN" in got.stdout, got.stdout
    #: the arm is still RUN -- the red is about what reached the span, not about
    #: what the caller would have executed.
    assert "select always    tests/rules/test_an_arm.py" in got.stdout, got.stdout
    assert "1 whole-tree arm(s) always included" in got.stdout, got.stdout
    #: and the docs-only span is untouched by any of it.
    got = run(root, "--min-tracked", "3", "--paths", "docs/CURRENT.md")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "verdict: EMPTY (NOT APPLICABLE)" in got.stdout, got.stdout
    assert "select " not in got.stdout, got.stdout


def test_340_THE_ARMS_THIS_TREE_DECLARES_ARE_PINNED_WITH_THEIR_DENOMINATOR():
    """**THE SET IS A DECLARATION, SO IT IS PINNED HERE**, the way
    `tests/rules/test_module_level_skips.py` pins the files allowed to stop
    collection: "the pin is the DECLARATION, not the count". A fourth arm added
    later reds this file until somebody writes down that it is one, which is the
    right cost -- "the whole-tree arms" is a set a human defines and no
    instrument infers.

    **AND THE GLOB HEURISTIC THE BRIEF PROPOSED IS MEASURED HERE RATHER THAN
    ARGUED AWAY.** "Found by what they glob" was built first (gx10-2,
    2026-10-30): an AST walk for a module-level name bound to
    `Path(__file__).resolve().parents[<the depth from the root>]` that is then
    `rglob`/`glob`/`iterdir`/`os.walk`-ed. It selects 18 of this tree's tracked
    test files and reaches **NOT ONE** of the three below. The row-key census
    shells out to `tools/row_keys_lint.py` with `cwd=REPO`; the body-keys rule
    walks a JSON schema and calls the body's own writers, so it globs no
    directory; and the worktree-root guard globs a LOOP VARIABLE
    (`for t in TREES: (ROOT / t).rglob("*")`) rather than the root name, which
    is the whole lesson -- the heuristic's reach is a question about expressions
    and has no end. The probe is re-run here, so the day "find them by what they
    glob" is proposed again this file answers with a number rather than a view.
    """
    import ast
    arms = ("tests/rules/test_body_keys_reach_health.py",
            "tests/rules/test_row_keys.py",
            "tests/test_no_worktree_root_is_spelled.py")
    population = [p for p in st.tracked(REPO, "tests") if st.is_test_file(p)]
    assert len(population) >= st.MIN_TRACKED, len(population)
    declared = [p for p in population
                if st.declares_whole_tree(
                    ast.parse((REPO / p).read_text(encoding="utf8", errors="replace")))]
    assert sorted(declared) == list(arms), (
        f"{len(declared)} of {len(population)} tracked test files declare "
        f"pytest.mark.whole_tree: {sorted(declared)}. 340 declared three; a new "
        f"arm belongs in this list, and a removed mark belongs in a brief")

    #: ---- the heuristic, and its disagreement, as a number.
    def globs_the_root(rel: str) -> bool:
        tree = ast.parse((REPO / rel).read_text(encoding="utf8", errors="replace"))
        depth = rel.count("/")
        roots = set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign):
                continue
            v = node.value
            while isinstance(v, ast.BinOp) and isinstance(v.op, ast.Div):
                v = v.left
            if not (isinstance(v, ast.Subscript)
                    and isinstance(v.value, ast.Attribute)
                    and v.value.attr == "parents"
                    and isinstance(v.slice, ast.Constant)
                    and v.slice.value == depth):
                continue
            roots.update(t.id for t in node.targets if isinstance(t, ast.Name))
        if not roots:
            return False
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr in ("rglob", "glob", "iterdir", "walk")):
                continue
            for operand in [node.func.value, *node.args]:
                base = operand
                while isinstance(base, ast.BinOp) and isinstance(base.op, ast.Div):
                    base = base.left
                if isinstance(base, ast.Name) and base.id in roots:
                    return True
        return False

    globbers = [p for p in population if globs_the_root(p)]
    assert len(globbers) > 1, (
        f"the heuristic matches {len(globbers)} file(s): it is broken, so the "
        f"disagreement below is about this probe and not about the arms")
    overlap = sorted(set(globbers) & set(arms))
    assert overlap == [], (
        f"the glob heuristic matches {len(globbers)} of {len(population)} files "
        f"and {len(overlap)} of the {len(arms)} declared arms ({overlap}). A "
        f"heuristic that now reaches an arm is worth reading -- but it is still "
        f"not the definition, because the set is one a human declares")
    assert len(globbers) >= 10, (
        f"{len(globbers)} file(s) matched: the probe has stopped measuring the "
        f"thing 340 measured (18 on this tree, 2026-10-30), so the zero above "
        f"would be a fact about the probe")


def test_A_TEST_FILE_THE_SPAN_DELETES_IS_NOT_HANDED_TO_PYTEST(tmp_path):
    """581: a revert deleted `tests/rules/test_577_...py`, the span listed it,
    and `make test-clock` stopped at pytest's "file or directory not found"
    with nothing run -- which the gate then read as stale artefacts. A test
    file in the span that is no longer on disk is not a selection."""
    root = fixture_repo(tmp_path)
    (root / "tests/test_unrelated.py").unlink()
    out = tmp_path / "reached"
    got = run(root, "--min-tracked", "2", "--paths", "tests/test_unrelated.py",
              "--reached-out", str(out))
    assert got.returncode in (0, 4), got.stdout + got.stderr
    assert "tests/test_unrelated.py" not in out.read_text(), out.read_text()
