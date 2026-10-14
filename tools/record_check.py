#!/usr/bin/env python3
"""TASK 179: the architecture of record is enforced, cheaply, inside `make lint`.

`docs/architecture/personality.md` became the architecture of record on
2026-10-14 (Ryan: "What needs to be enforced is that this document is
maintained and used as a guide / reference for our work"). A document that is
the record only while everyone remembers it is a convention, not a record, so
six invariants are checked by a tool that runs in gate 1 of every receipt and
in every push gate.

**IT HAS TO BE DULL AND FAST.** It runs before `make test` on both boxes, so a
check that is clever, slow, or red on correct input costs more than it buys --
a gate that fails on good input teaches people to stop citing sections, which
is the opposite of the point. Stdlib only, no imports from the tree, and every
check is a function with a planted-red test beside it.

THE POPULATION IS `git ls-files`, NEVER A DISK WALK. On 2026-09-27 the shadow
lint walked `rglob`, linted two untracked build artefacts on gx10-1 alone, and
one commit was green on the box that wrote the tool and red on the other --
invisible from the authoring side. The population and its count are printed
BEFORE the verdict, and a zero population is itself an error: a checker that
scanned nothing passes every check.

SECTION CITATIONS COME IN TWO SHAPES AND BOTH ARE REAL:

    ## 14. The audit: what runs today        <- ATX, the top-level sections
    **3.6 Deliberation (L4) and expression (L5).**   <- a BOLDED RUN-IN

A headings-only matcher would call every `section 4.1` citation dangling and
red a correct brief. Both shapes are parsed and both are driven in the tests.
"""

from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys
import warnings

REPO = pathlib.Path(__file__).resolve().parent.parent
DOC = "docs/architecture/personality.md"

#: Briefs and results BEFORE this number predate the convention and are exempt
#: BY NUMBER, not by date: a file's mtime moves when anyone touches it, and an
#: exemption that drifts with the filesystem is not an exemption.
FIRST_ENFORCED = 176

#: The audit's status vocabulary, closed. A fifth word or a qualifier in the
#: column is red -- `LIVE, shadow` and `LIVE / building` were both in the
#: document when this tool was written, and both were moved into their notes
#: (results 179), which is where a qualifier belongs: the column is for the
#: one word a reader scans, the note is for everything true about it.
STATUSES = ("LIVE", "BUILT-OFF", "NOT BUILT", "READ OWED")

NUMBERED = re.compile(r"/(\d+)-")
ATX = re.compile(r"^#+\s+(\d+)\.\s")
RUNIN = re.compile(r"^\*\*(\d+\.\d+)\s")
CITATION = re.compile(r"\bsections?\s+(\d+(?:\.\d+)?)")
SERVES_NONE = re.compile(r"Serves:?\s*\*{0,2}none\*{0,2}[ ,.:;-]*([^\n]*)", re.I)
AUDIT_DATE = re.compile(r"^Dated\s+(\d{4}-\d{2}-\d{2})", re.M)
KNOB_NAME = re.compile(r"BRAIN_(?:MIND|SOCIAL)_[A-Z0-9_]+")


class NoPopulation(RuntimeError):
    """git could not be asked, so the population is UNKNOWN, not empty.

    An unreadable population and an empty one are the same `[]` otherwise,
    and the empty one passes every check. The tool refuses rather than
    reporting clean over a list it never got.
    """


def tracked(prefix: str) -> list[str]:
    """Every tracked file under `prefix`. The population, from git."""
    try:
        out = subprocess.run(["git", "ls-files", prefix], cwd=REPO,
                             capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise NoPopulation(
            f"`git ls-files {prefix}` failed in {REPO} ({type(exc).__name__});"
            f" the population is unknown and every check would pass over it"
        ) from exc
    return [p for p in out.stdout.splitlines() if p.endswith(".md")]


def numbered_from(paths: list[str], floor: int) -> list[str]:
    """Those whose leading number is >= `floor`, by NUMBER and not by date."""
    keep = []
    for p in paths:
        m = NUMBERED.search(p)
        if m and int(m.group(1)) >= floor:
            keep.append(p)
    return sorted(keep)


def read(path: str) -> str:
    return (REPO / path).read_text(encoding="utf-8")


def sections_in(doc: str) -> set[str]:
    """Every section a citation may name, in BOTH of the document's shapes."""
    found: set[str] = set()
    for line in doc.splitlines():
        m = ATX.match(line)
        if m:
            found.add(m.group(1))
            continue
        m = RUNIN.match(line)
        if m:
            found.add(m.group(1))
    return found


def audit_rows(doc: str) -> list[list[str]]:
    """Section 14's table rows, as cell lists. Header and rule lines dropped."""
    lines = doc.splitlines()
    try:
        start = next(i for i, line in enumerate(lines)
                     if line.startswith("## 14."))
    except StopIteration:
        return []
    rows = []
    for line in lines[start:]:
        if not line.startswith("|"):
            continue
        if set(line) <= set("|- :"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and cells[0].lower() != "section":
            rows.append(cells)
    return rows


# ---------------------------------------------------------------- the checks

def check_briefs_name_a_section(doc: str, briefs: list[str]) -> list[str]:
    """Every brief >= 176 says `Serves ... section <n>`, and the section exists."""
    known = sections_in(doc)
    bad = []
    for path in briefs:
        text = read(path)
        #: AMENDED 2026-10-14 (brief 179): a brief may say `Serves: none` with
        #: a reason on the same line, and THE CHECK ACCEPTS THE STATEMENT AND
        #: NEVER THE ABSENCE. A brief that serves no section says so and says
        #: why; one that is simply silent is the thing being caught.
        m = SERVES_NONE.search(text)
        if m:
            if len(m.group(1).strip()) < 8:
                bad.append(f"{path}: says `Serves: none` with no reason on the "
                           f"same line -- the statement is accepted, a bare "
                           f"`none` is not")
            continue
        if "Serves" not in text:
            bad.append(f"{path}: no `Serves` line naming a {DOC} section "
                       f"(add e.g. `**Serves `{DOC}` section 9**`)")
            continue
        cited = CITATION.findall(text)
        if not cited:
            bad.append(f"{path}: says `Serves` but names no `section <n>`")
            continue
        missing = [c for c in cited if c not in known]
        if missing:
            bad.append(f"{path}: cites section(s) {', '.join(missing)}, "
                       f"which {DOC} does not have")
    return bad


def check_results_mention_the_document(results: list[str]) -> list[str]:
    """Every results file >= 176 mentions the document.

    DELIBERATELY WEAK, AND SAID SO: this catches OMISSION, not aptness. A
    results file can satisfy it with a wrong sentence pasted faithfully, the
    same way "a count is reported with its query" is satisfied by a wrong
    query. It is worth having because the failure it catches -- a landing that
    moved a system and never looked at the record -- is the common one.
    """
    return [f"{path}: never mentions `personality.md` (name the audit row it "
            f"moved, or say no row changed and why)"
            for path in results if "personality.md" not in read(path)]


def check_audit_status_column(doc: str) -> list[str]:
    """Exactly one of the four words, per row. No qualifier."""
    bad = []
    for cells in audit_rows(doc):
        if cells[2] not in STATUSES:
            bad.append(f"{DOC}: section {cells[0]} has status {cells[2]!r}; "
                       f"the column holds exactly one of {', '.join(STATUSES)} "
                       f"-- put the qualifier in the note")
    return bad


def check_cited_sections_exist(doc: str) -> list[str]:
    """Every section an AUDIT ROW names exists (briefs are checked above)."""
    known = sections_in(doc)
    bad = []
    for cells in audit_rows(doc):
        ref = cells[0].strip("* ")
        if ref and ref not in known:
            bad.append(f"{DOC}: an audit row is filed under section {ref!r}, "
                       f"which the document does not have")
    return bad


def check_audit_date_is_not_stale(doc: str, results: list[str]) -> list[str]:
    """The audit's date is not older than a landing that says it moved a row.

    LANDING-RELATIVE AND NOT CLOCK-RELATIVE, deliberately. A freshness check
    against `today` inside `make lint` would red every push with the mere
    passage of time and no change to the tree -- the `date.today()` trap, and
    "a gate that fails on the clock trains the push past it".
    """
    m = AUDIT_DATE.search(doc)
    if not m:
        return [f"{DOC}: section 14 has no `Dated YYYY-MM-DD` line"]
    dated = m.group(1)
    bad = []
    for path in results:
        text = read(path)
        if "row moved" not in text and "audit row" not in text:
            continue
        for stamp in sorted(set(re.findall(r"\b(2\d{3}-\d{2}-\d{2})\b", text))):
            if stamp > dated:
                bad.append(f"{path} says an audit row moved and carries the "
                           f"date {stamp}, later than {DOC}'s `Dated {dated}` "
                           f"-- re-date the audit line in the same push")
                break
    return bad


def knob_names() -> set[str]:
    """`BRAIN_MIND_*` / `BRAIN_SOCIAL_*` read anywhere in the tracked tree.

    BY AST OVER STRING CONSTANTS, not a hand list and not a loose grep: a grep
    matches the docstring that explains the rule (158's "no hardcoded address"
    test grepped its own comment), and a hand list goes stale the first time
    somebody adds a knob without updating it -- which is the exact failure
    this check exists to catch.
    """
    found: set[str] = set()
    for path in subprocess.run(["git", "ls-files", "*.py"], cwd=REPO,
                               capture_output=True, text=True,
                               check=True).stdout.splitlines():
        #: `bench/` is records and `tests/` is PLANTED INPUT. This check's own
        #: test file carries `"BRAIN_SOCIAL_GHOST"` as a deliberate red, and
        #: with `tests/` in the population that string became a real knob the
        #: document was required to mention -- the checker reddening the tree
        #: over its own fixture, found the moment the test file was staged and
        #: entered `git ls-files`. The population for "knobs that gate a
        #: faculty" is PRODUCTION SOURCE; a name that appears only in a test
        #: gates nothing, which is also the brief's own wording ("read by
        #: `MindConfig` and the social layer's config").
        if path.startswith(("bench/", "tests/")):
            continue
        try:
            #: A tracked file with a stale escape sequence must not spray
            #: SyntaxWarnings through `make lint`: this tool parses other
            #: people's files and its output has to stay readable.
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                tree = ast.parse((REPO / path).read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                #: A NAME AND NOT A SENTENCE THAT STARTS WITH ONE. The first
                #: version matched `startswith` plus `isupper()`, which admits
                #: `"BRAIN_SOCIAL_MOMENT=0"` from a docstring and reported 35
                #: knobs where there are 34 -- an inflated denominator from an
                #: over-broad matcher, caught by reading the list.
                if KNOB_NAME.fullmatch(node.value):
                    found.add(node.value)
    return found


def check_no_faculty_is_dropped_silently(doc: str) -> list[str]:
    """Every mind/social knob appears somewhere in the document.

    A knob that gates a faculty the vision never mentions is a system nobody
    is maintaining -- which is how `Gate.decide` kept no caller for weeks.
    """
    return [f"{DOC}: never mentions `{knob}`, a knob that gates a faculty "
            f"(say what it is for, or retire it)"
            for knob in sorted(knob_names()) if knob not in doc]


def main() -> int:
    doc_path = REPO / DOC
    if not doc_path.exists():
        print(f"record-check: {DOC} is missing", file=sys.stderr)
        return 1
    doc = read(DOC)

    try:
        briefs = numbered_from(tracked("docs/tasks"), FIRST_ENFORCED)
        results = numbered_from(tracked("docs/results"), FIRST_ENFORCED)
        knobs = knob_names()
    except NoPopulation as exc:
        print(f"record-check: {exc}", file=sys.stderr)
        return 1
    rows = audit_rows(doc)

    #: THE POPULATION BEFORE THE VERDICT, and a zero is an error: a checker
    #: that scanned nothing passes every check and says so cheerfully.
    print(f"record-check: {len(briefs)} brief(s) and {len(results)} results "
          f"file(s) numbered {FIRST_ENFORCED}+, {len(rows)} audit row(s), "
          f"{len(knobs)} mind/social knob(s), "
          f"{len(sections_in(doc))} section(s) in {DOC}")
    if not rows:
        print("record-check: the audit table is EMPTY -- every row check would "
              "pass vacuously", file=sys.stderr)
        return 1

    problems = (
        check_briefs_name_a_section(doc, briefs)
        + check_results_mention_the_document(results)
        + check_audit_status_column(doc)
        + check_cited_sections_exist(doc)
        + check_audit_date_is_not_stale(doc, results)
        + check_no_faculty_is_dropped_silently(doc)
    )
    if problems:
        print(f"record-check: {len(problems)} problem(s)", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        return 1
    print("record-check: clean")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
