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
#: BRIEF 739 (planning, 2026-12-02): a fifth word, RETIRED, for a system taken
#: out on Ryan's word whose rows stay (predict); its reason goes in the note.
STATUSES = ("LIVE", "BUILT-OFF", "NOT BUILT", "READ OWED", "RETIRED")

NUMBERED = re.compile(r"/(\d+)-")
ATX = re.compile(r"^#+\s+(\d+)\.\s")
RUNIN = re.compile(r"^\*\*(\d+\.\d+)\s")
#: **A CITATION CAN BE A LIST, AND THE FIRST VERSION READ ONLY ITS HEAD.**
#: `\bsections?\s+(\d+(?:\.\d+)?)` captures ONE number after the word, so brief
#: 181's "Serves ... sections 4.1 and 4.2" was read as `4.1` alone and
#: `"Serves section 4.1 and 99.9"` PASSED with a section that does not exist
#: (found 2026-10-14 by pointing 179's own checker at brief 181, recorded as a
#: limit in results 179 section 6 and fixed here, in 180's commit, with a
#: planted red on the arm the old pattern passed).
#:
#: THE RUN IS CONSUMED ONLY WHERE IT IS SAFE, because the dangerous direction
#: is a gate RED ON GOOD INPUT -- that teaches people to stop citing sections,
#: which is the opposite of the point. A plural head (`sections 9, 13 and 14`)
#: takes the whole run; a SINGULAR head takes a further member only if it is
#: dotted (`section 4.1 and 4.2`), so "section 7 and 86 items" stays one
#: citation. The stated limit: a singular head followed by a bare number
#: ("section 7 and 9") reads as one citation and under-detects. It never reds
#: good input, which is the direction this file errs in everywhere.
CITATION_HEAD = re.compile(r"\bsection(s?)\s+(\d+(?:\.\d+)?)")
_SEP = re.compile(r"\s*(?:,|and|&)\s*")
_NUM = re.compile(r"\d+(?:\.\d+)?")
_DOTTED = re.compile(r"\d+\.\d+")


def cited_sections(text: str) -> list[str]:
    """Every section number a `section`/`sections` citation names."""
    out: list[str] = []
    for m in CITATION_HEAD.finditer(text):
        plural = bool(m.group(1))
        out.append(m.group(2))
        pos = m.end()
        while True:
            sep = _SEP.match(text, pos)
            if not sep:
                break
            num = _NUM.match(text, sep.end())
            if not num:
                break
            if not plural and not _DOTTED.fullmatch(num.group(0)):
                break
            out.append(num.group(0))
            pos = num.end()
    return out
SERVES_NONE = re.compile(r"Serves:?\s*\*{0,2}none\*{0,2}[ ,.:;-]*([^\n]*)", re.I)
AUDIT_DATE = re.compile(r"^Dated\s+(\d{4}-\d{2}-\d{2})", re.M)

#: ===================== BRIEF 280 STEP 6: THE EXEMPTION IS A DECLARED FIELD
#:
#: **A SENTENCE ANYWHERE IN THE FILE USED TO EXEMPT THE WHOLE FILE, AND THAT
#: COST A HAND-EDITED AUDIT DATE.** The clause below skips a results file that
#: says it moved no row; it used to decide that by searching the WHOLE BODY for
#: the phrase. Results 274's step 0a part contains exactly such a sentence --
#: true about step 0a and not about the file, whose landing DOES move row 2.1 --
#: so the file was exempt, the audit's `Dated` line was re-dated by hand
#: instead, and QUOTING THE SENTENCE IN A CORRECTION RE-ARMED THE EXEMPTION.
#: A body match is a check whose subject is "somewhere in 1,000 lines", which
#: is not a subject.
#:
#: So the exemption is DECLARED, in the file's HEADER, and read ONCE:
#:
#:     no-row-moved: tooling only; no faculty or output of the robot changed
#:
#: THE HEADER IS EVERYTHING BEFORE THE FIRST `## ` SECTION, which is where these
#: files already put their title, their brief pointer and their `Serves` line. A
#: field inside a section would be a body match with extra steps: a correction
#: appended in section 9 could exempt a file whose step 1 moved a row.
#:
#: **WHAT THIS CHANGES FOR FILES THAT ALREADY SAY IT IN PROSE, measured rather
#: than assumed** (2026-10-26, this box, against `docs/architecture/
#: personality.md`'s `Dated 2026-10-26`): of 101 results files numbered 176+,
#: 24 carry the prose sentence and ZERO of the 24 carry a landing-line date
#: later than the audit's own, so none of them reds on this landing. The
#: exemption only ever mattered where a file's landing date runs ahead of the
#: audit's; when one of those files next acquires such a date, the remedy is the
#: one line above in its header, and the red below names it. That is the right
#: direction: the declaration is made by the file's owner, at the moment it is
#: load-bearing, instead of being inferred from a sentence written for another
#: purpose.
NO_ROW_MOVED_FIELD = re.compile(r"^no-row-moved:[ \t]*(.*)$", re.M)
#: The PROSE form, kept for ONE job: telling a reader of the red that the file
#: says so in words and that words are no longer the declaration. It is never
#: the exemption.
NO_ROW_MOVED_PROSE = re.compile(
    r"no\s+(?:audit\s+)?row\s+(?:of\s+\S+\s+)?(?:moved|changed)", re.I)
#: A line that is about a landing or a row move, which is where a date that
#: bounds this clause lives.
LANDING_LINE = re.compile(r"\b(?:moved?|moves|landed|landing|Dated|audit)\b", re.I)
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


#: 280 step 6: the header, which is everything before the first `## ` section.
#: A file with no sections is all header, which is correct for a stub.
def header_of(text: str) -> str:
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("## "):
            return "\n".join(lines[:i])
    return text


def declared_no_row_moved(text: str) -> tuple[bool, str]:
    """`(declared, reason)` from the HEADER's field, read once.

    A bare `no-row-moved:` with no reason is NOT a declaration -- the same rule
    `Serves: none` already carries ("the statement is accepted, a bare `none`
    is not"), for the same reason: a field somebody added to get past a gate
    says nothing a later reader can check.
    """
    m = NO_ROW_MOVED_FIELD.search(header_of(text))
    if not m:
        return False, ""
    return True, m.group(1).strip()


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
    return [cells for _, cells, _ in audit_row_lines(doc)]


#: ===================== BRIEF 528: EVERY AUDIT HASH IS ON ORIGIN
#:
#: 521's row cited d3662c1d3, a branch commit that never reached origin, and
#: brief 527 cited a test for it that did not exist. "Landed" is
#: `git merge-base --is-ancestor <hash> origin/main` (CLAUDE.md, EVIDENCE), so
#: every commit hash a section 14 ROW cites must be an ancestor of the LOCAL
#: `refs/remotes/origin/main`. No network call: the check is as fresh as the
#: last fetch, and a hash landed after it reds (loudly, fixed by fetching).
#:
#: WHAT IS A CITED HASH: a standalone run of 7-40 lowercase hex in a row.
#:   * with a letter a-f: always a candidate; if git has no such object it is
#:     RED ("not an object in this clone"), never skipped -- in a full clone
#:     that means it was never pushed or was rewritten.
#:   * digits only: a candidate only when git resolves it to a commit, because
#:     the rows are full of PIDs and row ids (the stated limit: an all-digit
#:     hash that is missing here is not seen).
#:   * NOT a citation: an object git types as tree or blob; a run preceded by
#:     `tree`, `blob`, `sha256` or `sha(s)`; a run followed by `…` (a truncated
#:     content sha); a run glued to `-`/`_` (`loom-1a1ab277666`); and a run
#:     preceded by the word `unlanded`, which is how a row cites a commit it
#:     says is NOT on main (a draft branch, a superseded done ref).
#:
#: REFUSED, LOUDLY, never passed: no `refs/remotes/origin/main` (fetch, or add
#: the remote), a shallow clone (ancestry across the boundary is unprovable;
#: `git fetch --unshallow`), or git itself failing. One `cat-file --batch-check`
#: resolves every token and one `rev-list` lists origin/main's ancestry, so the
#: whole section costs two git processes (it runs on Windows before a push).
ORIGIN_MAIN = "refs/remotes/origin/main"
HASH_RUN = re.compile(r"(?<![0-9A-Za-z_\-])[0-9a-f]{7,40}(?![0-9A-Za-z_\-])")
NOT_A_COMMIT_BEFORE = re.compile(r"(?:\btree|\bblob|\bsha256|\bshas?)[\s`]*$")
UNLANDED_BEFORE = re.compile(r"\bunlanded[\s`]*$")


class HashCheckRefused(RuntimeError):
    """The ancestry of the cited hashes cannot be asked here; never a pass."""


def _git(repo: pathlib.Path, argv: list[str], stdin: bytes | None = None) -> str:
    try:
        out = subprocess.run(["git", *argv], cwd=repo, input=stdin,
                             capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        err = getattr(exc, "stderr", b"") or b""
        raise HashCheckRefused(
            f"`git {' '.join(argv)}` failed in {repo} ({type(exc).__name__}: "
            f"{err.decode('utf-8', 'replace').strip()}); no audit hash was "
            f"checked") from exc
    return out.stdout.decode("utf-8", "replace")


def audit_row_lines(doc: str) -> list[tuple[int, list[str], str]]:
    """`(line number, cells, raw line)` for each section 14 table row."""
    lines = doc.splitlines()
    try:
        start = next(i for i, line in enumerate(lines)
                     if line.startswith("## 14."))
    except StopIteration:
        return []
    rows = []
    for i in range(start, len(lines)):
        line = lines[i]
        if not line.startswith("|") or set(line) <= set("|- :"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and cells[0].lower() != "section":
            rows.append((i + 1, cells, line))
    return rows


def cited_hashes(doc: str) -> list[tuple[str, str]]:
    """`(row label, token)` for every candidate citation, in document order."""
    out = []
    for lineno, cells, line in audit_row_lines(doc):
        label = (f"{DOC}:{lineno}: section {cells[0].strip('* ')} row "
                 f"{cells[1][:60]!r}")
        for m in HASH_RUN.finditer(line):
            before = line[max(0, m.start() - 16):m.start()]
            if line[m.end():m.end() + 1] == "…":
                continue
            if NOT_A_COMMIT_BEFORE.search(before) or UNLANDED_BEFORE.search(before):
                continue
            out.append((label, m.group(0)))
    return out


def check_audit_hashes_landed(doc: str, repo: pathlib.Path | None = None
                              ) -> tuple[list[str], int]:
    """`(problems, distinct commits checked)`; raises `HashCheckRefused`."""
    repo = REPO if repo is None else repo
    if _git(repo, ["rev-parse", "--is-shallow-repository"]).strip() == "true":
        raise HashCheckRefused(
            f"{repo} is a SHALLOW clone: ancestry across its boundary is "
            f"unprovable, so no audit hash was checked (`git fetch --unshallow`)")
    try:
        _git(repo, ["rev-parse", "--verify", "--quiet", ORIGIN_MAIN + "^{commit}"])
    except HashCheckRefused as exc:
        raise HashCheckRefused(
            f"`origin/main` ({ORIGIN_MAIN}) is not a ref in {repo}: fetch origin "
            f"(or add the remote); no audit hash was checked") from exc
    cites = cited_hashes(doc)
    tokens = sorted({tok for _, tok in cites})
    resolved: dict[str, tuple[str, str]] = {}
    if tokens:
        out = _git(repo, ["cat-file", "--batch-check=%(objectname) %(objecttype)"],
                   stdin="".join(t + "\n" for t in tokens).encode("ascii"))
        answers = out.splitlines()
        if len(answers) != len(tokens):
            raise HashCheckRefused(
                f"`git cat-file --batch-check` answered {len(answers)} line(s) "
                f"for {len(tokens)} token(s); no audit hash was checked")
        for tok, ans in zip(tokens, answers, strict=True):
            parts = ans.split()
            if len(parts) == 2 and parts[1] in ("missing", "ambiguous"):
                resolved[tok] = ("", parts[1])
            else:
                resolved[tok] = (parts[0], parts[1])
    landed = set(_git(repo, ["rev-list", ORIGIN_MAIN]).split())
    bad: list[str] = []
    checked: set[str] = set()
    for label, tok in cites:
        full, kind = resolved[tok]
        digits_only = not re.search(r"[a-f]", tok)
        if kind == "missing":
            if not digits_only:
                bad.append(f"{label}: cites `{tok}`, which is not an object in "
                           f"this clone (never pushed, rewritten, or not "
                           f"fetched); a row cites only hashes on origin/main, "
                           f"or marks one `unlanded`")
            continue
        if kind == "ambiguous":
            bad.append(f"{label}: cites `{tok}`, which is AMBIGUOUS here; "
                       f"cite more of the hash")
            continue
        if kind != "commit":
            continue
        checked.add(full)
        if full not in landed:
            bad.append(f"{label}: cites `{tok}`, which is not an ancestor of "
                       f"origin/main (a branch commit is not a landing; cite "
                       f"the hash on origin, or mark it `unlanded`)")
    return bad, len(checked)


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
        cited = cited_sections(text)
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
    """Exactly one of the status words, per row. No qualifier."""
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
        #: **A FILE THAT SAYS NO ROW MOVED IS NOT A FILE THAT MOVED A ROW**, and
        #: the first version red-flagged exactly that: results 180 is tooling
        #: whose own first paragraph says "No row of personality.md moved and
        #: none should", and the trigger above matched it on the words it used
        #: to say so. The other clause already requires a results file to
        #: ADDRESS the document; this one is about a landing that moved a row
        #: and left the audit's date behind (found 2026-10-14 by pointing this
        #: tool at the next results file, the second hole found that way).
        #: **280 STEP 6: THE DECLARATION, READ ONCE, FROM THE HEADER.** The body
        #: match this replaces exempted results 274 on a sentence about its own
        #: step 0a; see `NO_ROW_MOVED_FIELD` for the mechanism and the census.
        declared, reason = declared_no_row_moved(text)
        if declared and len(reason) >= 8:
            continue
        if declared:
            bad.append(f"{path}: carries a bare `no-row-moved:` with no reason "
                       f"(got {reason!r}); the statement is accepted, a bare "
                       f"field is not -- say what landed and why no row moved")
            continue
        #: AND THE DATES COME FROM LINES ABOUT A LANDING, not from every date
        #: in the prose. Results 180 carries `2027-03-01` as the upper bound of
        #: a timezone assertion in a test, which is not a claim that anything
        #: landed in 2027; scanning the whole file read it as one. The narrowing
        #: UNDER-detects (a landing date on a line that names neither the move
        #: nor the landing is missed) and never reds good input, which is this
        #: file's direction everywhere.
        stamps = {
            stamp
            for line in text.splitlines()
            if LANDING_LINE.search(line)
            for stamp in re.findall(r"\b(2\d{3}-\d{2}-\d{2})\b", line)
        }
        for stamp in sorted(stamps):
            if stamp > dated:
                #: THE RED NAMES BOTH REMEDIES, because there are two and only
                #: the file's owner knows which: the audit's date is behind a
                #: landing that moved a row, OR no row moved and the header
                #: must say so. A red that names one remedy for two causes is
                #: how the hand-edited `Dated` line happened (280 step 6).
                extra = ""
                if NO_ROW_MOVED_PROSE.search(text):
                    extra = (" (it says in PROSE that no row moved, which is "
                             "no longer the exemption: declare "
                             "`no-row-moved: <reason>` in the header)")
                bad.append(f"{path} says an audit row moved and carries the "
                           f"date {stamp}, later than {DOC}'s `Dated {dated}` "
                           f"-- re-date the audit line in the same push, or "
                           f"declare `no-row-moved: <reason>` in this file's "
                           f"header if nothing moved{extra}")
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
    #: 528: refused (no origin/main, shallow, git failing) is an ERROR, loud.
    try:
        hash_problems, hashes = check_audit_hashes_landed(doc)
    except HashCheckRefused as exc:
        print(f"record-check: REFUSED: {exc}", file=sys.stderr)
        return 1

    #: THE POPULATION BEFORE THE VERDICT, and a zero is an error: a checker
    #: that scanned nothing passes every check and says so cheerfully.
    print(f"record-check: {len(briefs)} brief(s) and {len(results)} results "
          f"file(s) numbered {FIRST_ENFORCED}+, {len(rows)} audit row(s), "
          f"{len(knobs)} mind/social knob(s), {hashes} distinct audit commit(s) "
          f"checked against origin/main, "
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
        + hash_problems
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
