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


def test_A_CITATION_IS_A_LIST_AND_EVERY_MEMBER_IS_CHECKED(planted):
    """TASK 180's deferred fix, with the planted red the old pattern PASSED.

    `\\bsections?\\s+(\\d+(?:\\.\\d+)?)` captured one number after the word, so
    "sections 4.1 and 4.2" was read as `4.1` alone -- and a brief citing a
    section that does not exist got through as long as it was the SECOND one.
    Brief 181 is written in exactly that shape, which is how the hole was
    found: by pointing this checker at the next brief rather than at the ones
    it was written for.
    """
    #: THE ARM THE OLD VERSION PASSED. Red now.
    (planted / "docs/tasks/176-second-ghost.md").write_text(
        "# A brief\n\n**Serves `personality.md` sections 3.6 and 99.9**\n")
    bad = rc.check_briefs_name_a_section(DOC, ["docs/tasks/176-second-ghost.md"])
    assert len(bad) == 1 and "99.9" in bad[0], bad

    #: And the good shapes stay green, which is the half that matters more:
    #: a gate red on correct input teaches people to stop citing sections.
    for name, body in [
        ("176-one.md", "Serves `personality.md` section 3.6."),
        ("177-two.md", "Serves `personality.md` sections 3.6 and 13.1."),
        ("178-three.md", "Serves sections 3, 13 and 14 of `personality.md`."),
        ("179-amp.md", "Serves sections 3.6 & 13.1."),
    ]:
        (planted / "docs/tasks" / name).write_text(f"# A brief\n\n{body}\n")
    assert rc.check_briefs_name_a_section(DOC, [
        f"docs/tasks/{n}" for n in
        ("176-one.md", "177-two.md", "178-three.md", "179-amp.md")]) == []


def test_A_SINGULAR_HEAD_DOES_NOT_SWALLOW_THE_NEXT_NUMBER_IN_THE_SENTENCE(planted):
    """The stated limit, pinned so it is a decision and not an accident.

    "section 7 and 86 items" must stay ONE citation: reading `86` as a section
    would red a brief whose prose happens to carry a number, which is the
    failure direction this file refuses everywhere. The cost is that
    "section 3 and 9" under-detects -- recorded, and never a false red.
    """
    assert rc.cited_sections("Serves section 3.6 and 86 items were fetched") == ["3.6"]
    assert rc.cited_sections("Serves section 3 and 9") == ["3"]
    assert rc.cited_sections("Serves sections 3 and 9") == ["3", "9"]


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


def test_739_RETIRED_IS_A_STATUS_WORD():
    """Brief 739: a system retired on Ryan's word keeps its row, under RETIRED,
    with the reason in its note (predict, 2.4)."""
    doc = DOC.replace("| 3.6 | deliberation | LIVE | |",
                      "| 3.6 | deliberation | RETIRED | retired on his word |")
    assert rc.check_audit_status_column(doc) == []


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


def test_A_RESULTS_FILE_THAT_DECLARES_NO_ROW_MOVED_IS_NOT_A_ROW_MOVE(planted):
    """TASK 180 found this by being the next file through the gate; BRIEF 280
    STEP 6 moved the exemption out of the prose and into a DECLARED FIELD.

    Results 180 is tooling: its first paragraph says "No row of
    `personality.md` moved and none should" -- and the trigger matched it on
    the very words it used to say so, then read a timezone bound in a test
    description (`2027-03-01`) as a landing date. Two narrowings, each with
    its red beside it.

    **AND THE FIRST NARROWING'S SUBJECT WAS THE WHOLE FILE, WHICH IS NOT A
    SUBJECT** (280 step 6). The declaration is now a header field, so this arm
    plants the field rather than the sentence; the sentence's new status is the
    arm below.
    """
    (planted / "docs/results/176-none.md").write_text(
        "# Results\n\nno-row-moved: this is tooling and `personality.md` is "
        "untouched.\nThe zone assertion runs to 2027-03-01.\n")
    assert rc.check_audit_date_is_not_stale(DOC, ["docs/results/176-none.md"]) == []

    #: THE CONTROL: the same future date in a file that DOES claim a move is
    #: still red, so the exemption is the declaration and not the date.
    (planted / "docs/results/177-moved.md").write_text(
        "# Results\n\nThe audit row moved on 2027-03-01.\n")
    bad = rc.check_audit_date_is_not_stale(DOC, ["docs/results/177-moved.md"])
    assert len(bad) == 1 and "2027-03-01" in bad[0], bad


def test_280_A_SENTENCE_IN_THE_BODY_NO_LONGER_EXEMPTS_THE_WHOLE_FILE(planted):
    """**280 STEP 6, WITH THE PRE-FIX CONDITION DRIVEN BESIDE THE POST-FIX ONE.**

    Results 274's step 0a part says, truly about step 0a, that no row moved;
    274's landing DOES move row 2.1. The pre-fix clause searched the whole body
    for that phrase, so the file was exempt, the audit's `Dated` line was
    re-dated BY HAND instead, and quoting the sentence in a correction re-armed
    the exemption.

    **THE PRE-FIX CONDITION IS THE REGEX THE MODULE STILL CARRIES**, so no
    mutated copy is needed to show the defect: `NO_ROW_MOVED_PROSE.search(text)`
    WAS the whole of it, and it is asserted truthy here on the planted body
    before the post-fix check is asked for its verdict. The regex survives only
    to tell a reader of the red that words are no longer the declaration.
    """
    path = "docs/results/176-two-tenses.md"
    text = ("# Results 176\n\nBrief: a thing.\nServes `personality.md` section 3.\n"
            "\n## 0a. the sub-step\n\nNo audit row moved for step 0a.\n"
            "\n## 1. the landing\n\nThe audit row moved on 2027-03-01.\n")
    (planted / path).write_text(text)

    #: THE PRE-FIX EXEMPTION, FIRING: one sentence, anywhere, and the file was
    #: skipped whole.
    assert rc.NO_ROW_MOVED_PROSE.search(text) is not None
    #: AND THE HEADER DOES NOT DECLARE IT: the sentence is in a section.
    assert rc.declared_no_row_moved(text) == (False, "")

    #: THE POST-FIX CHECK READS THE FILE AND REDS IT, and the red names BOTH
    #: remedies plus the fact that the prose is not one of them.
    bad = rc.check_audit_date_is_not_stale(DOC, [path])
    assert len(bad) == 1, bad
    assert "2027-03-01" in bad[0], bad
    assert "no-row-moved: <reason>" in bad[0], bad
    assert "says in PROSE" in bad[0], bad

    #: AND THE DECLARATION IN THE HEADER EXEMPTS THE SAME FILE.
    (planted / path).write_text(
        text.replace("Brief: a thing.",
                     "Brief: a thing.\nno-row-moved: tooling only, no faculty moved."))
    assert rc.check_audit_date_is_not_stale(DOC, [path]) == []


def test_280_A_FIELD_INSIDE_A_SECTION_IS_NOT_A_HEADER_DECLARATION(planted):
    """The field is read ONCE, from the header, and a correction appended in
    section 9 must not exempt a file whose step 1 moved a row -- that would be
    a body match with extra steps."""
    body_field = ("# Results 176\n\nServes `personality.md` section 3.\n"
                  "\n## 9. a later correction\n\nno-row-moved: appended here.\n"
                  "\n## 1. the landing\n\nThe audit row moved on 2027-03-01.\n")
    (planted / "docs/results/176-late-field.md").write_text(body_field)
    assert rc.declared_no_row_moved(body_field) == (False, "")
    bad = rc.check_audit_date_is_not_stale(DOC, ["docs/results/176-late-field.md"])
    assert len(bad) == 1, bad


def test_280_A_BARE_NO_ROW_MOVED_FIELD_IS_NOT_A_DECLARATION(planted):
    """The `Serves: none` rule, applied to this field for its reason: a field
    somebody added to get past a gate says nothing a later reader can check.
    The statement is accepted, a bare field is not."""
    bare = ("# Results 176\n\nno-row-moved:\n"
            "\n## 1. the landing\n\nThe audit row moved on 2027-03-01.\n")
    (planted / "docs/results/176-bare.md").write_text(bare)
    assert rc.declared_no_row_moved(bare) == (True, "")
    bad = rc.check_audit_date_is_not_stale(DOC, ["docs/results/176-bare.md"])
    assert len(bad) == 1 and "no reason" in bad[0], bad


def test_A_DATE_IN_PROSE_THAT_IS_NOT_ABOUT_A_LANDING_IS_NOT_A_LANDING_DATE(planted):
    """The second narrowing, and its stated cost.

    A date on a line that names neither a move nor a landing is not read, so
    a results file can carry a tzdata bound, an upstream release or a quoted
    stamp from somebody else's box without reddening the gate. It
    UNDER-detects -- a landing date written on a line of its own is missed --
    and it never reds good input, which is the direction this file errs in.
    """
    (planted / "docs/results/176-prose.md").write_text(
        "# Results\n\nThe audit row is unchanged.\n"
        "tzdata gives UTC-7 through 2027-03-01 on this host.\n")
    assert rc.check_audit_date_is_not_stale(DOC, ["docs/results/176-prose.md"]) == []
    #: and the cost, pinned so it is a decision: this one is MISSED.
    (planted / "docs/results/177-bare-date.md").write_text(
        "# Results\n\nThe audit row changed.\n\n2027-03-01\n")
    assert rc.check_audit_date_is_not_stale(DOC, ["docs/results/177-bare-date.md"]) == []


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


# ------------------------------------------- 528: every audit hash is on origin
#
# The planted repository is a real `git init` under tmp_path with a FAKE
# `refs/remotes/origin/main` written by `update-ref`, so ancestry is asked of
# real git through the real code path and never of the live repo's history.

def _git(repo, *argv):
    return subprocess.run(["git", *argv], cwd=repo, capture_output=True,
                          text=True, check=True).stdout.strip()


def _commit(repo, name):
    (repo / name).write_text(name)
    _git(repo, "add", name)
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
         "-m", name)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def hashrepo(tmp_path):
    """main: A -> B (origin/main = B); a branch off it: C, never on origin."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    a = _commit(repo, "a")
    b = _commit(repo, "b")
    _git(repo, "update-ref", "refs/remotes/origin/main", b)
    _git(repo, "checkout", "-q", "-b", "side")
    c = _commit(repo, "c")
    _git(repo, "checkout", "-q", "main")
    return repo, a, b, c


def _audit(*rows):
    body = "\n".join(f"| {s} | {name} | LIVE | {note} |" for s, name, note in rows)
    return ("# The record\n\n## 14. The audit\n\nDated 2026-11-17.\n\n"
            "| section | system | status | note |\n|---|---|---|---|\n"
            f"{body}\n")


def test_528_A_ROW_CITING_A_HASH_NOT_ON_ORIGIN_IS_RED_AND_NAMED(hashrepo):
    repo, a, b, c = hashrepo
    doc = _audit(("3.2", "openness", f"landed `{a[:8]}`"),
                 ("6.3", "intentions", f"landed `{c[:8]}`"))
    bad, checked = rc.check_audit_hashes_landed(doc, repo)
    assert checked == 2
    assert len(bad) == 1, bad
    assert "section 6.3" in bad[0] and "intentions" in bad[0]
    assert c[:8] in bad[0] and "not an ancestor of origin/main" in bad[0]


def test_528_A_SHORT_AND_A_FULL_HASH_BOTH_RESOLVE(hashrepo):
    repo, a, b, c = hashrepo
    doc = _audit(("3.2", "openness", f"landed `{a[:7]}` and {b}"),
                 ("6.3", "intentions", f"branch {c}"))
    bad, checked = rc.check_audit_hashes_landed(doc, repo)
    assert checked == 3
    assert len(bad) == 1 and c in bad[0] and "section 6.3" in bad[0], bad


def test_528_A_HASH_THAT_IS_NO_OBJECT_HERE_IS_RED_NOT_SKIPPED(hashrepo):
    repo, *_ = hashrepo
    doc = _audit(("4.2", "research", "landed `deadbee1`"))
    bad, _ = rc.check_audit_hashes_landed(doc, repo)
    assert len(bad) == 1 and "section 4.2" in bad[0], bad
    assert "not an object in this clone" in bad[0]


def test_528_TREES_BLOBS_SHAS_AND_A_DECLARED_UNLANDED_HASH_ARE_NOT_CITATIONS(hashrepo):
    repo, a, b, c = hashrepo
    tree = _git(repo, "rev-parse", "HEAD^{tree}")
    doc = _audit(("2.1", "room", f"tree `{tree[:8]}`, sha256 `9e5a8e2ea246bc18`, "
                                 f"shas (`ac4e9f90…`), loom-1a1ab277666, pid 1093109"),
                 ("4", "draft", f"the planner's draft (unlanded {c[:8]})"))
    bad, checked = rc.check_audit_hashes_landed(doc, repo)
    assert bad == [] and checked == 0


def test_528_NO_ORIGIN_MAIN_IS_A_LOUD_REFUSAL(hashrepo):
    repo, a, *_ = hashrepo
    _git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    with pytest.raises(rc.HashCheckRefused, match="origin/main"):
        rc.check_audit_hashes_landed(_audit(("3.2", "x", f"`{a[:8]}`")), repo)


def test_528_A_SHALLOW_CLONE_IS_A_LOUD_REFUSAL(hashrepo, tmp_path):
    repo, a, *_ = hashrepo
    shallow = tmp_path / "shallow"
    _git(tmp_path, "clone", "-q", "--depth", "1", f"file://{repo.as_posix()}",
         str(shallow))
    with pytest.raises(rc.HashCheckRefused, match="shallow"):
        rc.check_audit_hashes_landed(_audit(("3.2", "x", f"`{a[:8]}`")), shallow)


def test_528_THE_ENTRY_POINT_FAILS_AND_NAMES_THE_ROW(hashrepo, monkeypatch, capsys):
    repo, a, b, c = hashrepo
    (repo / "docs/architecture").mkdir(parents=True)
    (repo / rc.DOC).write_text(_audit(("14", "the audit", f"landed `{c[:8]}`")),
                               encoding="utf-8")
    monkeypatch.setattr(rc, "REPO", repo)
    monkeypatch.setattr(rc, "knob_names", lambda: set())
    assert rc.main() == 1
    err = capsys.readouterr().err
    assert "section 14" in err and c[:8] in err, err


def test_528_THE_PRESENT_SECTION_14_IS_ALL_ON_ORIGIN():
    repo = pathlib.Path(__file__).resolve().parents[1]
    doc = (repo / rc.DOC).read_text(encoding="utf-8")
    bad, checked = rc.check_audit_hashes_landed(doc, repo)
    assert bad == []
    #: a floor so the check is not vacuous. Decision 249 cut every row to its
    #: current state with at most three hashes (58 distinct on 6aa71ce4), so
    #: the old 80 no longer holds; 40 still fails a listing that found none.
    assert checked >= 40, checked
