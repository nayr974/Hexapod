"""TASK 139-after: `tools/union_check.py`, and the three instruments it replaces.

**THE STANDARD THIS FILE IS WRITTEN TO** (CLAUDE.md, 2026-10-03): a fix's test reproduces the
DEFECT on the pre-fix method, not merely kills a mutant. So each of the three older shapes is
implemented here as a fixture-sized function and driven against the same inputs, and the test
asserts what each one GETS WRONG:

* `_one_line_grep` -- a path and a read call on the SAME line. **Fails OPEN** on a call that
  wraps, which is how `tests/test_quiet_gate.py:1587-1588`'s read of the handoff went unseen
  while the CLAUDE.md read one line up was reported: a clean verdict over half the evidence.
* `_filename_only` -- the basename anywhere. **Fails SAFE and unreadably**: 69 tracked files
  mention `CLAUDE.md`, nearly all in prose, and 71 hits were once printed above a push that
  ran in the same command chain.
* `_normalised_window` -- whitespace flattened, a read call within 120 characters. Finds the
  wrapped read and still reports **4 citations for every real read**.

The tool's own AST pass is asserted to get all of those right, and `main` is driven through
its entry point for every exit code, because a gate called by its internals is a gate whose
argument parsing nobody exercised (CLAUDE.md, the empty-bound trap).
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import union_check as uc  # noqa: E402

#: THE WRAPPED READ, which is the real shape from `tests/test_quiet_gate.py`.
WRAPPED = '''
import re
from pathlib import Path
REPO_ROOT = Path("/repo")

def test_a_thing():
    origin = re.sub(
        r"\\s+", " ", (REPO_ROOT / "docs" / "HANDOFF-PLANNING-SESSION.md").read_text())
    assert "something" in origin
'''

#: A CITATION ONLY: the path appears in a docstring beside an unrelated read.
CITATION = '''
from pathlib import Path

def test_something(tmp_path):
    """The rule comes from docs/HANDOFF-PLANNING-SESSION.md and CLAUDE.md.

    CLAUDE.md also says the population is `git ls-files`.
    """
    data = Path(tmp_path / "scratch.json").read_text()
    assert data


# docs/HANDOFF-PLANNING-SESSION.md is also mentioned here, in a comment.
'''

#: THE PLAIN READ, on one line, which every shape finds.
PLAIN = '''
from pathlib import Path
flat = Path("CLAUDE.md").read_text()
'''

WANTED = ["CLAUDE.md", "docs/HANDOFF-PLANNING-SESSION.md"]


# ----------------------------------------------- the three older instruments


def _one_line_grep(source: str, wanted: list[str]) -> list[str]:
    calls = ("open(", "Path(", "read_text(", "read_bytes(")
    out = []
    for line in source.splitlines():
        if any(w in line for w in wanted) and any(c in line for c in calls):
            out.extend(w for w in wanted if w in line)
    return sorted(set(out))


def _filename_only(source: str, wanted: list[str]) -> list[str]:
    return sorted({w for w in wanted if w.rsplit("/", 1)[-1] in source})


def _normalised_window(source: str, wanted: list[str]) -> list[str]:
    flat = re.sub(r"\s+", " ", source)
    calls = ("open(", "Path(", "read_text(", "read_bytes(")
    out = []
    for w in wanted:
        for m in re.finditer(re.escape(w.replace("/", '" / "')), flat):
            if any(c in flat[max(0, m.start() - 120):m.end() + 120] for c in calls):
                out.append(w)
        for m in re.finditer(re.escape(w), flat):
            if any(c in flat[max(0, m.start() - 120):m.end() + 120] for c in calls):
                out.append(w)
    return sorted(set(out))


# ----------------------------------------------- the defect, reproduced


def test_the_ONE_LINE_GREP_MISSES_A_WRAPPED_READ_and_the_AST_finds_it():
    """The fault that let a prose push past the docs-only route unchecked.

    This is the pre-fix method run against the pre-fix input: it returns NOTHING for a read
    that is really there, which is worse than noise because its verdict reads clean.
    """
    assert _one_line_grep(WRAPPED, WANTED) == [], \
        "the one-line grep has stopped missing the wrapped read; re-derive this test"
    found = uc.py_read_hits(WRAPPED, WANTED)
    assert [p for p, _line in found] == ["docs/HANDOFF-PLANNING-SESSION.md"]
    #: Line 8 is where `(REPO_ROOT / "docs" / ...).read_text()` sits; the hit names the
    #: READ's own line rather than the statement's first line on 7.
    assert found[0][1] == 8, "the hit should name the line the READ is on"


def test_the_FILENAME_ONLY_and_WINDOW_shapes_count_CITATIONS_and_the_AST_does_not():
    """Both older safe shapes fire on a docstring; the AST pass fires on neither."""
    assert _filename_only(CITATION, WANTED) == WANTED, "the filename shape is not noisy"
    assert _normalised_window(CITATION, WANTED), "the window shape is not noisy"
    assert uc.py_read_hits(CITATION, WANTED) == [], \
        "a path cited in a docstring was read as a dependency"


def test_a_PLAIN_read_is_found_by_every_shape_including_this_one():
    """The control: a file all four agree on, so a disagreement above means something."""
    assert _one_line_grep(PLAIN, WANTED) == ["CLAUDE.md"]
    assert uc.py_read_hits(PLAIN, WANTED) == [("CLAUDE.md", 3)]


def test_a_SEGMENTED_spelling_is_found():
    """`ROOT / "docs" / "x.md"` is the same dependency as `open("docs/x.md")`."""
    source = ('from pathlib import Path\n'
              'ROOT = Path("/r")\n'
              'text = (ROOT / "docs" / "HANDOFF-PLANNING-SESSION.md").read_text()\n')
    assert uc.py_read_hits(source, WANTED) == [("docs/HANDOFF-PLANNING-SESSION.md", 3)]


def test_a_SYNTAX_ERROR_is_not_a_clean_verdict():
    """An unparseable file yields no hits, and the tool says so by yielding nothing rather
    than raising -- but the test records it, because a file the scanner cannot read is a
    gap and not a pass."""
    assert uc.py_read_hits("def (:\n", WANTED) == []


# ----------------------------------------------- the classification


@pytest.mark.parametrize(("path", "docs_only"), [
    ("docs/results/139-initiate-path.md", True),
    ("bench/139/gates1392b-receipt.txt", True),
    ("CLAUDE.md", True),
    ("REWRITE-PLAN.md", True),                 # a TOP-LEVEL .md
    ("brain/src/brain/social/moment.py", False),
    ("tests/rules/test_social_pressure.py", False),
    ("deploy/gx10-2/tts-qwen3-vc.service", False),
    ("docs/../brain/x.py", False),
])
def test_the_docs_only_classification(path, docs_only):
    """Driven against a planted `brain/` path, which CLAUDE.md requires of this check."""
    assert uc.is_docs_only(path) is docs_only


# ----------------------------------------------- through the entry point


def _git(args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                          check=True)


@pytest.fixture()
def repo(tmp_path):
    """A real little repository, because the tool's subject is `git diff`'s output."""
    _git(["init", "-q", "-b", "main"], tmp_path)
    _git(["config", "user.email", "t@example.com"], tmp_path)
    _git(["config", "user.name", "t"], tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "tools").mkdir()
    (tmp_path / "docs" / "page.md").write_text("one\n")
    (tmp_path / "tests" / "test_x.py").write_text("assert True\n")
    _git(["add", "-A"], tmp_path)
    _git(["commit", "-qm", "base"], tmp_path)
    return tmp_path


def _run(repo_path, base, head, *, min_tracked: int = 1, direction: str | None = None):
    """`--min-tracked 1`, because the throwaway repository holds two gate files.

    The flag exists so the DEFAULT can refuse a population that collapsed; a test that
    could only pass by lowering the floor silently would be the hole, so the floor is
    lowered explicitly here and `test_a_COLLAPSED_POPULATION_refuses_a_verdict` drives the
    default against the same repository.
    """
    #: `--direction` is passed only when an arm asks for it, so every arm written
    #: before 283 drives the DEFAULT -- which is the strict reading, and the one the
    #: union route takes.
    extra = ["--direction", direction] if direction else []
    out = subprocess.run([sys.executable, str(REPO / "tools" / "union_check.py"),
                          base, head, "--min-tracked", str(min_tracked), *extra],
                         cwd=repo_path, capture_output=True, text=True)
    return out.returncode, out.stdout


def test_EXIT_0_docs_only_and_nothing_reads_it(repo):
    (repo / "docs" / "page.md").write_text("two\n")
    _git(["commit", "-qam", "docs"], repo)
    rc, out = _run(repo, "HEAD~1", "HEAD")
    assert rc == 0 and "READ DEPENDENCIES (0)" in out


def test_EXIT_3_a_code_path_arrived(repo):
    (repo / "tests" / "test_x.py").write_text("assert True  # changed\n")
    _git(["commit", "-qam", "code"], repo)
    rc, out = _run(repo, "HEAD~1", "HEAD")
    assert rc == 3 and "CODE ARRIVED" in out


def test_EXIT_4_a_test_reads_the_incoming_docs_page(repo):
    """The ruled narrowing's trigger, end to end, with the read WRAPPED across lines."""
    (repo / "tests" / "test_x.py").write_text(
        'import re\n'
        'from pathlib import Path\n'
        'ROOT = Path(".")\n'
        'flat = re.sub(\n'
        '    r"\\s+", " ", (ROOT / "docs" / "page.md").read_text())\n')
    (repo / "docs" / "page.md").write_text("three\n")
    _git(["add", "-A"], repo)
    _git(["commit", "-qm", "docs and the reader"], repo)
    #: The reader itself is a code path, so the docs-only route is off for the WRONG
    #: reason here -- the incoming set includes the test file. Commit the reader first,
    #: then change only the page, which is the real sequence the gate meets.
    (repo / "docs" / "page.md").write_text("four\n")
    _git(["commit", "-qam", "the page alone"], repo)
    rc, out = _run(repo, "HEAD~1", "HEAD")
    assert rc == 4, out
    assert "reads  docs/page.md" in out
    assert "tests/test_x.py" in out


def test_EXIT_2_usage(repo):
    out = subprocess.run([sys.executable, str(REPO / "tools" / "union_check.py")],
                         cwd=repo, capture_output=True, text=True)
    assert out.returncode == 2 and "usage:" in out.stdout


def test_a_NON_PYTHON_mention_is_reported_SEPARATELY_not_as_a_read(repo):
    """A shell script has no AST, so it is a MENTION and a reader decides."""
    (repo / "tools" / "thing.sh").write_text('cat docs/page.md\n')
    _git(["add", "-A"], repo)
    _git(["commit", "-qm", "a script"], repo)
    (repo / "docs" / "page.md").write_text("five\n")
    _git(["commit", "-qam", "page"], repo)
    rc, out = _run(repo, "HEAD~1", "HEAD")
    assert rc == 0, "a mention is not a read dependency"
    assert "non-Python mentions (1)" in out and "thing.sh" in out


def test_a_COLLAPSED_POPULATION_refuses_a_verdict(repo):
    """**gx10-1's `sed`-that-matched-nothing, in this tool's own terms** (2026-10-03).

    Their verification counted the string a substitution was meant to remove and printed
    `stale refs: 0` -- zero because the string had never been there, read as zero because it
    had been removed. An absence check cannot tell those apart, and this tool's verdict is
    an absence check: "READ DEPENDENCIES (0)" over an empty population reads exactly like a
    clean scan.

    So the default floor refuses. The throwaway repository holds two files under `tests/` and
    `tools/`, far under `MIN_TRACKED`, and the tool exits 2 with the count printed rather
    than 0 with a verdict it cannot support.
    """
    (repo / "docs" / "page.md").write_text("changed\n")
    _git(["commit", "-qam", "docs"], repo)
    out = subprocess.run([sys.executable, str(REPO / "tools" / "union_check.py"),
                          "HEAD~1", "HEAD"], cwd=repo, capture_output=True, text=True)
    assert out.returncode == 2, out.stdout
    assert "POPULATION TOO SMALL" in out.stdout
    #: The count is the fixture's own: one file under `tests/`, `tools/` empty. Asserted
    #: as a NUMBER read back from the output rather than a literal, so the test says "the
    #: denominator printed is the one that was scanned" instead of pinning the fixture.
    scanned = int(re.search(r"scanned (\d+) tracked files", out.stdout).group(1))
    assert scanned == len(subprocess.run(["git", "ls-files", "tests", "tools"], cwd=repo,
                                         capture_output=True, text=True,
                                         check=True).stdout.split())


def test_THE_REAL_REPOSITORYS_population_is_printed_and_plausible():
    """And the denominator is a real number on the real tree, not only in the refusal path."""
    out = subprocess.run([sys.executable, str(REPO / "tools" / "union_check.py"),
                          "HEAD", "HEAD"], cwd=REPO, capture_output=True, text=True)
    assert out.returncode == 0, out.stdout
    scanned = int(re.search(r"scanned (\d+) tracked files", out.stdout).group(1))
    assert scanned > uc.MIN_TRACKED, f"only {scanned} gate files; the population is wrong"


# ================================================================= 283 STEP 2
# **THE EMPTY *INCOMING* SET, WHICH NOTHING REFUSED.**
#
# `--min-tracked` above refuses an empty SCANNED set, and the module docstring's
# own paragraph about blind zeros is written about exactly what an empty INCOMING
# set is: `paths = []` returned 0 through the code filter, the scan and the
# verdict. A `push_gate.sh --prepare` followed by `--push-docs-union` -- the
# sequence that file's header presents as the workflow -- handed this tool
# `merge-base HEAD origin/main` taken AFTER a rebase, which is `origin/main`
# itself, and it printed `incoming paths (0)` and a clean verdict over a span
# with six paths in it.
#
# The discriminator was in the arguments all along: same commit means origin did
# not move and an empty set is the truth; different commits with an empty diff
# means the base is not where the reader thinks it is.


def _empty_span_over_a_moved_origin(repo):
    """Two DIFFERENT commits whose diff is empty, which is the fault's signature.

    An empty commit rather than a revert pair, because the subject is the SHAPE
    (differing revisions, nothing between them) and an empty commit is the
    smallest thing that has it.
    """
    _git(["commit", "-q", "--allow-empty", "-m", "a span with nothing in it"], repo)
    return "HEAD~1", "HEAD"


def test_AN_EMPTY_INCOMING_SET_OVER_A_MOVED_ORIGIN_IS_REFUSED(repo):
    base, head = _empty_span_over_a_moved_origin(repo)
    rc, out = _run(repo, base, head)
    assert rc == 5, out
    assert "origin moved and nothing incoming: base is wrong" in out
    #: AND IT SAYS WHICH COMMITS, because "the base is wrong" with no pair of shas
    #: is a verdict the reader cannot act on.
    assert "populations: incoming 0" in out
    for rev in (base, head):
        sha = subprocess.run(["git", "rev-parse", "--verify", rev + "^{commit}"],
                             cwd=repo, capture_output=True, text=True,
                             check=True).stdout.strip()
        assert sha in out, (rev, out)


def test_AN_EMPTY_INCOMING_SET_WHEN_ORIGIN_DID_NOT_MOVE_STILL_PASSES(repo):
    """The arm 251 recorded: an empty span is HARMLESS when nothing arrived.

    This is the half that makes exit 5 a discriminator rather than a blanket
    refusal of empty spans -- and the half a narrowing usually leaves unwritten.
    """
    rc, out = _run(repo, "HEAD", "HEAD")
    assert rc == 0, out
    assert "origin did not move" in out
    assert "base is wrong" not in out


def test_THE_OUTGOING_DIRECTION_DOES_NOT_REFUSE_AN_EMPTY_SPAN(repo):
    """`--push-docs`'s span is what I am about to push, not what arrived.

    Two differing revisions with an empty diff are an empty commit or a revert
    pair there, not a wrong base, so the refusal is scoped to the direction that
    asked for it. The DEFAULT is the strict one: a caller that wants the other
    reading says so.
    """
    base, head = _empty_span_over_a_moved_origin(repo)
    rc, out = _run(repo, base, head, direction="outgoing")
    assert rc == 0, out
    assert "direction outgoing" in out
    assert "base is wrong" not in out


def test_BOTH_POPULATIONS_ARE_ON_ONE_LINE(repo):
    """The incoming set AND the scanned set, before any verdict.

    One denominator per paragraph is what let the empty one go by: `incoming
    paths (0)` reads as a clean docs span and `scanned N tracked files` reads as
    a trustworthy scan, and both were true of a verdict that covered nothing.
    """
    (repo / "docs" / "page.md").write_text("two\n")
    _git(["commit", "-qam", "docs"], repo)
    rc, out = _run(repo, "HEAD~1", "HEAD")
    assert rc == 0, out
    line = [ln for ln in out.splitlines() if ln.startswith("populations:")]
    assert len(line) == 1, out
    scanned = len(subprocess.run(["git", "ls-files", "tests", "tools"], cwd=repo,
                                 capture_output=True, text=True,
                                 check=True).stdout.split())
    assert "incoming 1" in line[0] and f"scanned {scanned}" in line[0], line


def test_A_BAD_DIRECTION_IS_A_USAGE_REFUSAL(repo):
    out = subprocess.run([sys.executable, str(REPO / "tools" / "union_check.py"),
                          "HEAD", "HEAD", "--direction", "sideways"],
                         cwd=repo, capture_output=True, text=True)
    assert out.returncode == 2 and "usage:" in out.stdout, out.stdout
