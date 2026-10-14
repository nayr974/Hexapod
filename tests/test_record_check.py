"""TASK 179: `tools/record_check.py` is seen to FAIL before it is trusted.

A checker's verdict is worth nothing until its count agrees with what you
already know is there, and a check that has never been shown to fail is a
check that measures nothing -- this repo has filed that seven times in one
night. So every clause gets a planted input it MUST red, the real tree is
asserted green only afterwards, and the population is asserted non-zero so a
checker that scanned nothing cannot pass by vacuity.

The planted trees are built under `tmp_path` with `record_check.REPO`
repointed, so a plant is a real file read through the real code path rather
than a string handed to a parser.
"""

from __future__ import annotations

import pathlib
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
import record_check as rc  # noqa: E402

#: Enough of the document for every clause to have something to read.
DOC = """# The record

## 3. The social mind

**3.6 Deliberation (L4).** Words.

## 13. Conventions

**13.1 The switches.** `BRAIN_MIND_LOOP` gates the loop.

## 14. The audit: what runs today

Dated 2026-10-14. Statuses: LIVE, BUILT-OFF, NOT BUILT, READ OWED.

| section | system | status | note |
|---|---|---|---|
| 3.6 | deliberation | LIVE | |
| 13.1 | the switches | NOT BUILT | |
"""


@pytest.fixture
def planted(tmp_path, monkeypatch):
    """A tiny tracked tree with the document, under the real code path."""
    (tmp_path / "docs/architecture").mkdir(parents=True)
    (tmp_path / "docs/tasks").mkdir(parents=True)
    (tmp_path / "docs/results").mkdir(parents=True)
    (tmp_path / rc.DOC).write_text(DOC)
    monkeypatch.setattr(rc, "REPO", tmp_path)
    return tmp_path


def test_the_document_parses_BOTH_section_shapes():
    """THE PREMISE, and the one a headings-only matcher gets wrong.

    `**3.6 Deliberation (L4).**` is a BOLDED RUN-IN, not an ATX heading. A
    matcher that reads only `## n.` calls every 3.x and 4.x citation dangling
    and reds a CORRECT brief -- and a gate that fails on good input teaches
    people to stop citing sections, which is the opposite of 179's point.
    """
    found = rc.sections_in(DOC)
    assert "3" in found and "13" in found and "14" in found, found
    assert "3.6" in found and "13.1" in found, found


def test_A_PLANTED_BRIEF_WITH_NO_SECTION_IS_RED(planted):
    (planted / "docs/tasks/176-no-section.md").write_text("# A brief\n\nBody.\n")
    bad = rc.check_briefs_name_a_section(DOC, ["docs/tasks/176-no-section.md"])
    assert len(bad) == 1 and "176-no-section.md" in bad[0], bad


def test_A_PLANTED_BRIEF_CITING_A_SECTION_THAT_DOES_NOT_EXIST_IS_RED(planted):
    """The citation resolves, or it is a reference to nothing."""
    (planted / "docs/tasks/176-ghost.md").write_text(
        "# A brief\n\n**Serves `personality.md` section 99**\n")
    bad = rc.check_briefs_name_a_section(DOC, ["docs/tasks/176-ghost.md"])
    assert len(bad) == 1 and "99" in bad[0], bad


def test_A_BRIEF_MAY_SAY_SERVES_NONE_WITH_A_REASON(planted):
    """The 2026-10-14 amendment: the STATEMENT is accepted, never the absence.

    Both arms, because accepting `Serves: none` without requiring the reason
    would make the clause satisfiable by two words and the check pointless.
    """
    (planted / "docs/tasks/176-ok.md").write_text(
        "# A brief\n\nServes: none -- a tooling change that touches no faculty.\n")
    assert rc.check_briefs_name_a_section(DOC, ["docs/tasks/176-ok.md"]) == []

    (planted / "docs/tasks/177-bare.md").write_text("# A brief\n\nServes: none\n")
    bad = rc.check_briefs_name_a_section(DOC, ["docs/tasks/177-bare.md"])
    assert len(bad) == 1 and "no reason" in bad[0], bad


def test_A_PLANTED_RESULTS_FILE_WITHOUT_THE_MENTION_IS_RED(planted):
    (planted / "docs/results/176-quiet.md").write_text("# Results\n\nIt worked.\n")
    bad = rc.check_results_mention_the_document(["docs/results/176-quiet.md"])
    assert len(bad) == 1 and "176-quiet.md" in bad[0], bad

    (planted / "docs/results/177-loud.md").write_text(
        "# Results\n\nNo row in `personality.md` changed: no faculty moved.\n")
    assert rc.check_results_mention_the_document(["docs/results/177-loud.md"]) == []


def test_A_PLANTED_FIFTH_STATUS_WORD_IS_RED():
    """The two real ones were `LIVE, shadow` and `LIVE / building`.

    Both were in the document when this tool was written and both were moved
    into their notes -- so this clause's first catch was the tree itself, and
    the planted input is what proves the clause rather than the repair.
    """
    doc = DOC.replace("| 3.6 | deliberation | LIVE | |",
                      "| 3.6 | deliberation | LIVE, shadow | |")
    bad = rc.check_audit_status_column(doc)
    assert len(bad) == 1 and "LIVE, shadow" in bad[0], bad
    assert rc.check_audit_status_column(DOC) == []


def test_AN_AUDIT_ROW_FILED_UNDER_A_SECTION_THAT_DOES_NOT_EXIST_IS_RED():
    doc = DOC.replace("| 3.6 | deliberation", "| 9.9 | deliberation")
    bad = rc.check_cited_sections_exist(doc)
    assert len(bad) == 1 and "9.9" in bad[0], bad


def test_A_RESULTS_FILE_NEWER_THAN_THE_AUDIT_DATE_IS_RED(planted):
    """LANDING-RELATIVE, NOT CLOCK-RELATIVE, and this is the test that pins it.

    A freshness check against `today` would red every push with the passage of
    time and no change to the tree. This reds only when a results file SAYS a
    row moved and carries a date later than the audit's.
    """
    (planted / "docs/results/176-late.md").write_text(
        "# Results\n\n`personality.md`: the audit row moved on 2026-11-01.\n")
    bad = rc.check_audit_date_is_not_stale(DOC, ["docs/results/176-late.md"])
    assert len(bad) == 1 and "2026-11-01" in bad[0], bad

    #: and a results file that moved NO row is silent whatever date it carries
    (planted / "docs/results/177-early.md").write_text(
        "# Results\n\nSomething happened on 2026-12-25.\n")
    assert rc.check_audit_date_is_not_stale(DOC, ["docs/results/177-early.md"]) == []


def test_A_PLANTED_KNOB_ABSENT_FROM_THE_DOCUMENT_IS_RED(monkeypatch):
    monkeypatch.setattr(rc, "knob_names", lambda: {"BRAIN_MIND_LOOP",
                                                   "BRAIN_SOCIAL_GHOST"})
    bad = rc.check_no_faculty_is_dropped_silently(DOC)
    assert len(bad) == 1 and "BRAIN_SOCIAL_GHOST" in bad[0], bad


def test_THE_KNOB_MATCHER_TAKES_A_NAME_AND_NOT_A_SENTENCE():
    """The inflated denominator, pinned.

    The first matcher was `startswith` plus `isupper()`, which admits
    `"BRAIN_SOCIAL_MOMENT=0"` out of a docstring and reported 35 knobs where
    there are 34. Caught by reading the list rather than trusting the count.
    """
    assert rc.KNOB_NAME.fullmatch("BRAIN_MIND_LOOP")
    assert rc.KNOB_NAME.fullmatch("BRAIN_SOCIAL_MOMENT")
    assert not rc.KNOB_NAME.fullmatch("BRAIN_SOCIAL_MOMENT=0")
    assert not rc.KNOB_NAME.fullmatch("BRAIN_MIND_LOOP is the knob")


def test_AN_UNREADABLE_POPULATION_IS_AN_ERROR_AND_NOT_AN_EMPTY_ONE(planted, capsys):
    """git unavailable must not read as "nothing to check".

    An unreadable population and an empty one are the same `[]`, and the
    empty one passes every clause -- the free-zero family. The planted tree
    is not a git repo, so this is the real path and not a simulated one.
    """
    assert rc.main() == 1
    assert "population is unknown" in capsys.readouterr().err


def test_AN_EMPTY_AUDIT_TABLE_IS_AN_ERROR_AND_NOT_A_PASS(planted, capsys, monkeypatch):
    monkeypatch.setattr(rc, "tracked", lambda prefix: [])
    monkeypatch.setattr(rc, "knob_names", lambda: set())
    """A checker that scanned nothing passes every check and says so cheerfully.

    The structurally-zero denominator, as its own arm: with no rows, every row
    clause is vacuous, so the tool must refuse rather than report clean.
    """
    (planted / rc.DOC).write_text("# The record\n\n## 14. The audit\n\nDated 2026-10-14.\n")
    assert rc.main() == 1
    assert "EMPTY" in capsys.readouterr().err


def test_THE_REAL_TREE_IS_GREEN_AND_ITS_POPULATION_IS_NOT_ZERO():
    """Only now, and with the population asserted non-zero.

    Driven through the ENTRY POINT as a subprocess, because that is what
    `make lint` runs: a check that passes when imported and dies at its own
    argv is the `check_live.py` fault.
    """
    repo = pathlib.Path(__file__).resolve().parents[1]
    out = subprocess.run([sys.executable, "tools/record_check.py"],
                         cwd=repo, capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "record-check: clean" in out.stdout
    doc = (repo / rc.DOC).read_text()
    assert len(rc.audit_rows(doc)) > 0
    assert len(rc.sections_in(doc)) > 0
    assert len(rc.knob_names()) > 0
