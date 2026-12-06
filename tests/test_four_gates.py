"""`tools/four_gates.sh`'s NVRM block, driven POSITIVE, NEGATIVE and EMPTY.

**WHY THIS FILE EXISTS.** The receipt script lived in a session scratchpad, unversioned
and untested, and carried a blind field through three published receipts: every
`journalctl -k --since` in it passed LITERAL QUOTE CHARACTERS, journalctl answered
"Failed to parse timestamp" on stderr, `2>/dev/null` swallowed it, and `grep -c NVRM`
counted zero lines of nothing. Three layers each individually reasonable, composing
into a detector that could only ever read 0. Tracking the tool was ruled by the
planning session on 2026-10-06; this is the test that makes the tracking worth
anything, and CLAUDE.md's rule is the general one: a check is seen to FAIL before it is
trusted, and a receipt's instruments are tracked and tested (`tools/box_census.sh`).

**A SECOND BLIND FIELD WAS FOUND BY WRITING IT.** `journalctl` prints
`-- No entries --` for an empty window, so a bare `wc -l` reads 1 and the denominator
could never read 0 -- which is the exact discrimination the denominator exists to
provide. The first fault made the COUNT always zero; the second made the DENOMINATOR
never zero, so the self-check could not have failed either. `-q -o cat` fixes it and
`test_AN_EMPTY_WINDOW_READS_ZERO_LINES` is the pin.

**THIS FILE'S POPULATION IS A BOX WHOSE KERNEL JOURNAL IS READABLE**, and the arms that
need NVRM lines name that and skip elsewhere rather than passing vacuously: gx10-2 has
73 in this boot, and a box with none would read 0 of 0 and prove nothing. A gate whose
green is scoped to what it can collect is not the same gate on two boxes (CLAUDE.md),
so the skip says so by name.
"""

from __future__ import annotations

import math
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import time

import pytest

NL = chr(10)
REPO = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tools" / "four_gates.sh"
#: A gate's `make`, as the loop spells it: since 821 the test step's environment is
#: `tools/gate_room.sh`'s `gate_test_env` and the call is `env "${GATE_TEST_ENV[@]}"
#: make ...`; a gate with no test environment (`test-overlay`) is a bare `make`.
_GATE_MAKE = r'\s*(env "\$\{GATE_TEST_ENV\[@\]\}" )?make '


@pytest.fixture(autouse=True)
def _the_engine_pin(tmp_path_factory, monkeypatch):
    """399: THE ENGINE'S NAME COMES FROM THE PIN, and no arm may read this box's.

    Every env in this file is built on `os.environ`, so the pin is set there: a
    `BRAIN_ENV_FILE` naming the container the pre-399 arms were written against.
    Without it the script refuses (exit 89) on a box with no brain.env, and on
    gx10-1 every arm would read the LIVE pin. The 399 arms override it.
    """
    pin = tmp_path_factory.mktemp("pin") / "brain.env"
    pin.write_text("BRAIN_TOKEN=decoy\nBRAIN_ENGINE_CONTAINER=qwen38-flash\n")
    monkeypatch.setenv("BRAIN_ENV_FILE", str(pin))


def sh(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True,
                          text=True, cwd=REPO)


def journal(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["journalctl", "-k", "-q", "-o", "cat", *args],
                          capture_output=True, text=True)


def boot_epoch() -> int:
    for line in (pathlib.Path("/proc/stat").read_text().splitlines()):
        if line.startswith("btime "):
            return int(line.split()[1])
    pytest.skip("/proc/stat carries no btime on this box")


@pytest.fixture(scope="module")
def nvrm_total() -> int:
    """How many NVRM lines this boot holds, which is this file's denominator."""
    got = journal()
    if got.returncode != 0:
        pytest.skip("the kernel journal is not readable by this user on this box")
    return sum(1 for line in got.stdout.splitlines() if "NVRM" in line)


# ------------------------------------------------- the fault this file is named for


def test_NO_EXECUTABLE_LINE_PASSES_A_LITERAL_QUOTE_TO_since():
    """**THE REGRESSION PIN ON THE EXACT BUG.** `--since \\"$W\\"` passes the quote
    characters as part of the argument and journalctl refuses to parse it.

    COMMENT LINES ARE EXCLUDED, because the header describes the bug in those very
    characters -- and a substring pin that matched its own prose is the fault 139.1
    made with `pressure=0.0` (the pin matched a docstring citation of the thing it was
    pinning). The DENOMINATOR is asserted first: if no line carries `--since` at all
    the regex is wrong, not the file clean.
    """
    lines = SCRIPT.read_text().splitlines()
    code = [ln for ln in lines if not ln.lstrip().startswith("#")]
    with_since = [ln for ln in code if "--since" in ln]
    assert len(with_since) >= 4, f"only {len(with_since)} executable --since lines found"
    offenders = [ln.strip() for ln in with_since if re.search(r'--since\s+\\"', ln)]
    assert offenders == [], offenders
    #: And the prose DOES carry it, which is what makes the exclusion load-bearing
    #: rather than cosmetic: without it this test fails on the comment explaining it.
    assert any(re.search(r'--since\s+\\"', ln)
               for ln in lines if ln.lstrip().startswith("#"))


def test_NO_BOXS_PATH_IS_HARDCODED_and_the_root_is_DERIVED():
    """**THE ONE-BOX ASSUMPTION, pinned, because this file is now TRACKED and both
    boxes can run it.** `check_live.py:25` hardcodes one box's spelling of the repo
    path and had therefore never run on the other, dying at a FileNotFoundError before
    a fixture was built (CLAUDE.md, 2026-10-03) -- and the two boxes do not spell this
    path the same way.

    The DENOMINATOR is asserted: the script must actually resolve a root, or an absent
    `/home/` proves nothing about a script that hardcodes something else.

    **IT READS THE EXECUTABLE LINES, NOT THE COMMENTS** (narrowed 2026-10-18 by the
    import-site guard). The first version grepped the whole file, so a comment
    QUOTING the live tree's path as the evidence for why a check exists failed the
    test written to forbid hardcoding that path -- CLAUDE.md's own case, where a "no
    hardcoded address" test matched the docstring explaining why there is none. A
    comment is not a path anything runs. The narrowing is bounded two ways: the
    stripped set is asserted non-empty (or this passes by deleting the file) and the
    comment set is asserted non-empty too (or the strip did nothing and the
    narrowing is a fiction).
    """
    text = SCRIPT.read_text()
    lines = text.splitlines()
    code = [ln for ln in lines if not ln.lstrip().startswith("#")]
    comments = [ln for ln in lines if ln.lstrip().startswith("#")]
    assert len(code) > 100 and len(comments) > 100, (len(code), len(comments))
    assert "/home/" not in NL.join(code), [ln for ln in code if "/home/" in ln]
    assert "BASH_SOURCE" in text, "the root is not derived from the file's own location"
    assert "pyproject.toml" in text, "the derived root is not checked"


def test_IT_RUNS_FROM_ANY_CWD_which_is_what_the_derivation_buys(tmp_path):
    """Driven from a directory that is not the repo, because a derivation that is only
    exercised from the repo root is a derivation nobody has tested."""
    got = subprocess.run(["bash", str(SCRIPT), "--nvrm-self-test"],
                         capture_output=True, text=True, cwd=tmp_path)
    assert got.returncode == 0, got.stdout + got.stderr
    assert "OK: the bound is live" in got.stdout


def _plant(root, script_text):
    """Lay the script out at `<root>/tools/` beside the two names it checks for."""
    (root / "tools").mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text("[tool.ruff]\n")
    (root / "Makefile").write_text("lint:\n\t@true\n")
    planted = root / "tools" / "four_gates.sh"
    planted.write_text(script_text)
    return planted


def test_A_DIRECTORY_THAT_MERELY_HOLDS_THE_TWO_NAMES_IS_NOT_A_REPO_ROOT(tmp_path):
    """**THE ROOT CHECK ASKS GIT, because two filenames are not a repository.**

    Found by gx10-1 on 2026-10-13 in its sibling `tools/push_gate.sh`, which tested
    `-d "$REPO/.git"` and so exited 2 in a WORKTREE -- where `.git` is a FILE -- the
    one kind of tree a union receipt is ever taken in. This file has the other half of
    the same defect: it asserts only that `pyproject.toml` and `Makefile` exist, so any
    directory holding those two names passes as a repo root. It runs correctly in a
    worktree and wrongly everywhere else.

    Both halves are the same lesson: a root is a thing git can name, not a thing a
    filename resembles. Driven here from outside any repository at all.
    """
    planted = _plant(tmp_path / "notarepo", SCRIPT.read_text())
    got = subprocess.run(["bash", str(planted), "--nvrm-self-test"],
                         capture_output=True, text=True, cwd=tmp_path)
    assert got.returncode == 2, (
        "a directory with pyproject.toml and Makefile and no git was accepted as a "
        f"repo root: rc={got.returncode}{NL}{got.stdout}{got.stderr}")
    assert "not a git repo" in (got.stdout + got.stderr).lower()


def test_A_SUBDIRECTORY_INSIDE_A_REPO_IS_NOT_THAT_REPOS_ROOT(tmp_path):
    """The other way the check can be fooled, and the reason the test is `git
    rev-parse --show-toplevel` COMPARED AGAINST `$REPO` rather than merely `rev-parse`
    succeeding: inside a real repository every subdirectory answers the question, and
    only one of them is the root.
    """
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True,
                   capture_output=True)
    planted = _plant(tmp_path / "sub", SCRIPT.read_text())
    got = subprocess.run(["bash", str(planted), "--nvrm-self-test"],
                         capture_output=True, text=True, cwd=tmp_path)
    assert got.returncode == 2, (
        "a subdirectory of a repo was accepted as that repo's root: "
        f"rc={got.returncode}{NL}{got.stdout}{got.stderr}")


def test_EVERY_journalctl_CARRIES_q_o_cat_so_THE_TWO_FORMS_CANNOT_DRIFT():
    """**ONE FORM OF THE READING, ASSERTED, because the fault was one form being fixed
    and another left.** `journalctl` prints `-- No entries --` for an empty window, so a
    bare `wc -l` reads 1 and the denominator can never be 0 -- the discrimination the
    denominator exists to provide. `nvrm_window` was fixed with `-q -o cat`; the
    receipt's own `nvrm-this-boot` row was NOT, and kept the bare form for two days
    (found 2026-10-08 when gx10-1 read that row's kernel-line total).

    The DENOMINATOR is asserted first: if no line invokes `journalctl` the regex is
    wrong, not the file clean.
    """
    lines = SCRIPT.read_text().splitlines()
    code = [ln for ln in lines if not ln.lstrip().startswith("#")]
    calls = [ln for ln in code if "journalctl" in ln]
    assert len(calls) >= 4, f"only {len(calls)} executable journalctl lines found"
    bare = [ln.strip() for ln in calls if "-q -o cat" not in ln]
    assert bare == [], bare


def test_THE_BOOT_STAMP_IS_EPOCH_DERIVED_and_not_a_LOCAL_TIME_STRING():
    """`journalctl --list-boots` prints LOCAL time, and feeding that to `date -u -d`
    reads this box's local clock as UTC -- the `uptime -s` fault, which landed four pid
    start times seven hours early earlier the same night. `/proc/stat`'s `btime` is
    already epoch seconds, so no timezone can be misapplied to it."""
    text = SCRIPT.read_text()
    assert "--list-boots" not in text, "a local-time boot string is back"
    assert "boot_epoch" in text and "btime" in text


def test_THE_SCRIPTS_GRAMMAR_IS_CHECKED():
    """`bash -n` checks the grammar and not the argv, which is why every mode below is
    also DRIVEN -- a `docker run` script once passed `bash -n`, carried a header saying
    it had not been run, and died at docker's argument parsing on the other box."""
    got = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
    assert got.returncode == 0, got.stderr


# ----------------------------------------------------------- the three windows


def parse(out: str) -> dict[str, str]:
    """`label nvrm=N kernel-lines=M since=S` -> a dict, by the writer's own spelling."""
    got = dict(part.split("=", 1) for part in out.split() if "=" in part)
    assert {"nvrm", "kernel-lines", "since"} <= set(got), out
    return got


def test_DRIVEN_POSITIVE_a_window_that_must_contain_every_line(nvrm_total):
    """The bound is not truncating: bounded at the boot, the count equals the
    UNBOUNDED boot-scoped count. A detector that has never fired is not a control, so
    this arm is what earns the zeros below."""
    if nvrm_total == 0:
        pytest.skip("this box's boot holds no NVRM lines; the positive arm needs one "
                    "(gx10-2 has 73 in its 2026-09-24 boot; a box with none would "
                    "read 0 of 0 and prove nothing)")
    got = sh("--nvrm-window", f"@{boot_epoch()}", "since-boot")
    assert got.returncode == 0, got.stderr
    row = parse(got.stdout)
    assert int(row["nvrm"]) == nvrm_total
    assert int(row["kernel-lines"]) > 0


# ------------------------------------------- THE NEGATIVE ARM, AND WHERE ITS WINDOW
# COMES FROM (brief 168)
#
# **A GATE TEST'S WINDOW IS CHOSEN FROM THE RECORD'S CONTENT, NEVER ANCHORED TO `now`
# AFTER THE LAST EVENT.** That is the rule this section exists to hold, and it was
# bought with a red.
#
# The negative arm used to derive its window from the last NVRM line's own stamp and
# read forward to the present -- correctly refusing to type a literal date, which is
# the stamp a clock walks past that `make test-clock` exists to find (task 112 C.10).
# But the open end made the window's CONTENT a property of the box's present, and on
# 2026-10-14 gx10-1 went red on it: last NVRM `2026-10-14T04:14:55Z` (which is also the
# LAST kernel line of the whole boot), window open at `04:15:55Z`, and ZERO kernel lines
# for the ~27 minutes to the reading. `kernel-lines > 0` -- the control that tells a
# quiet window from a broken bound -- was unsatisfiable by construction.
#
# IT IS A BOX-ROLE FAULT AND NOT A FLAKE. gx10-1 holds 7 NVRM lines this boot: one
# driver-load banner plus six `nvCheckOkFailedNoLog: Check failed`, five of them inside
# one second at `2026-10-13T23:02:54Z`, inside an engine startup. gx10-2 holds exactly
# one, its boot banner from two days back, so its anchor sits two days in the past with
# the whole boot's lines behind it and the arm passes there BY STRUCTURE. The engine is
# what drags the anchor into the present, so the arm was fragile on the box that runs
# the engine and inert on the box that does not -- a gate whose green is scoped to what
# its box can produce is not the same gate on two boxes (CLAUDE.md).
#
# So the arm splits in two, and NEITHER loosens the control:
#
#   1. A CLOSED window, both bounds derived from the journal's own content: the longest
#      NVRM-free span of this boot that also holds a kernel line. The journal already
#      closed it, so no amount of later silence can empty it.
#   2. The open-ended shape kept as a SECOND arm that SKIPS BY NAME rather than reds,
#      the reason carrying the anchor stamp and the zero. A silent skip would hide the
#      broken bound the arm exists to catch; the reason is what keeps the box fact
#      visible. A skip is not a pass, so its must-not-fire control is driven below.
#
# `kernel-lines > 0` is kept in BOTH arms. Loosening it is the one change that would
# make this file green on a box where the bound is broken, which is the exact fault the
# control was written for: a wrong window and a right one both read nvrm=0.


def kernel_stamps() -> list[tuple[float, bool]]:
    """This boot's kernel lines as `(epoch, is_nvrm)`, in journal order.

    `-o short-unix` is the only form that carries a machine-readable stamp. Lines it
    emits without one (a continuation of a multi-line message) are dropped rather than
    guessed at, which is why this list can be ONE SHORTER than the script's own `-o cat`
    denominator -- measured on gx10-1 2026-10-14: 1,510 here against 1,511 there. The
    two counts are never asserted equal; this parse only CHOOSES the window, and every
    assertion below is made against the script's own reading of it.
    """
    got = subprocess.run(["journalctl", "-k", "-q", "-o", "short-unix"],
                         capture_output=True, text=True)
    if got.returncode != 0:
        pytest.skip("the kernel journal is not readable by this user on this box")
    out: list[tuple[float, bool]] = []
    for line in got.stdout.splitlines():
        head = line.split(" ", 1)[0]
        try:
            stamp = float(head)
        except ValueError:
            continue
        out.append((stamp, "NVRM" in line))
    return out


def longest_quiet_span(stamps: list[tuple[float, bool]]) -> tuple[int, int, int] | None:
    """The longest NVRM-free span holding at least one kernel line, as `(since, until,
    lines)` in whole epoch seconds -- or None if this boot holds no such span.

    **DETERMINISTIC GIVEN THE BOOT'S JOURNAL**, and that is the whole point: no clock is
    read, nothing is rounded to the present, and the same stamps always give the same
    answer. The candidates are the gaps CLOSED BY NVRM LINES -- `[first kernel line,
    nvrm[0])` and each `(nvrm[i], nvrm[i+1])`. The stretch after the LAST NVRM line is
    deliberately NOT a candidate: its end could only come from `now`, which is the
    anchor this function exists to replace, and it belongs to the open-ended arm.

    The bounds are clamped INWARD to whole seconds, because `--until` is inclusive of
    its own second (measured: `--until @1791932574` excludes an NVRM line at
    `1791932574.227`, and `@1791932575` admits it). `floor(a) + 1 > a` and
    `ceil(b) - 1 < b` hold for every real a, b, so the clamped window strictly excludes
    both of its NVRM bookends; a gap whose clamp inverts (two NVRM lines inside one
    second) is dropped rather than queried.

    Ties go to the EARLIEST span, by comparing strictly greater -- a rule, so that two
    equal spans cannot make the choice depend on iteration luck.
    """
    if not stamps:
        return None
    nvrm = [t for t, is_nvrm in stamps if is_nvrm]
    if not nvrm:
        return None
    gaps = [(math.floor(stamps[0][0]), math.ceil(nvrm[0]) - 1)]
    gaps += [(math.floor(a) + 1, math.ceil(b) - 1)
             for a, b in zip(nvrm[:-1], nvrm[1:], strict=True)]
    best: tuple[int, int, int] | None = None
    for since, until in gaps:
        if until < since:
            continue
        inside = [is_nvrm for t, is_nvrm in stamps if since <= t <= until]
        if not inside or any(inside):
            continue
        if best is None or (until - since) > (best[1] - best[0]):
            best = (since, until, len(inside))
    return best


# ---- the span finder, driven against inputs it must refuse (no box state involved)

def test_THE_SPAN_FINDER_RETURNS_NOTHING_WITHOUT_AN_NVRM_LINE():
    """No NVRM line means no closed gap, so there is nothing to choose. The live arm
    reaches this only through its own `nvrm_total == 0` skip, but the function must say
    so rather than invent a bound."""
    assert longest_quiet_span([(100.0, False), (200.0, False)]) is None
    assert longest_quiet_span([]) is None


def test_THE_SPAN_FINDER_TAKES_THE_LONGEST_GAP_AND_EXCLUDES_BOTH_BOOKENDS():
    stamps = [(100.0, False), (101.5, True), (150.0, False), (300.5, True),
              (301.0, False), (305.5, True)]
    got = longest_quiet_span(stamps)
    assert got is not None
    since, until, lines = got
    #: the 101.5 -> 300.5 gap (198 s clamped) beats 100 -> 101.5 (1 s) and
    #: 300.5 -> 305.5 (4 s).
    assert (since, until) == (102, 300), got
    assert lines == 1
    #: and the clamp really excludes the two NVRM lines that close it
    assert not any(is_nvrm for t, is_nvrm in stamps if since <= t <= until)


def test_THE_SPAN_FINDER_CAN_TAKE_THE_LEADING_GAP_BEFORE_THE_FIRST_NVRM_LINE():
    """**THE LEADING GAP'S OWN CLAMP, which no other fixture here reaches.** Added
    because a mutant found it: changing `ceil(nvrm[0]) - 1` to `ceil(nvrm[0])` SURVIVED
    every other test in this section, since in those fixtures the leading gap never
    wins and the `any(inside)` guard swallows the difference. On a boot whose first NVRM
    line sits on a whole second the mutant loses the leading span entirely and quietly
    returns a worse window -- so the discriminating fixture is one where the leading gap
    is BOTH the winner AND bounded by an integer-second NVRM stamp. gx10-1's real boot
    is this shape: its driver-load banner is the first NVRM line, with 1,354 kernel
    lines of boot chatter ahead of it."""
    stamps = [(100.0, False), (150.0, False), (200.0, True), (201.0, False),
              (205.0, True)]
    got = longest_quiet_span(stamps)
    assert got is not None
    #: [100, 199] holds two lines and is 99 s wide; the 200 -> 205 gap clamps to
    #: [201, 204] and holds one. The leading gap wins, and its end must still exclude
    #: the NVRM line at exactly 200.0.
    assert got == (100, 199, 2), got
    assert not any(is_nvrm for t, is_nvrm in stamps if got[0] <= t <= got[1])


def test_THE_SPAN_FINDER_REFUSES_A_GAP_THAT_HOLDS_NO_KERNEL_LINE():
    """**THE `kernel-lines > 0` CONTROL, ENFORCED AT THE CHOICE.** A long gap with
    nothing in it is exactly the window whose zero proves nothing, so it is not
    eligible however long it is -- the shorter populated gap wins instead."""
    stamps = [(100.0, False), (101.5, True), (900.5, True), (901.0, False),
              (905.5, True)]
    got = longest_quiet_span(stamps)
    assert got is not None, "the populated 900.5 -> 905.5 gap should have been taken"
    since, until, lines = got
    assert (since, until, lines) == (901, 905, 1), got


def test_THE_SPAN_FINDER_RETURNS_NOTHING_WHEN_NO_GAP_IS_POPULATED():
    """The no-such-span case the live arm skips BY NAME on."""
    assert longest_quiet_span([(100.0, True), (200.0, True), (300.0, True)]) is None


def test_THE_SPAN_FINDER_DROPS_A_GAP_WHOSE_CLAMP_INVERTS():
    """Two NVRM lines inside one second clamp to `until < since`, which journalctl would
    answer as an empty window -- a convincing zero. gx10-1 holds five such lines in the
    single second `2026-10-13T23:02:54Z`, so this is the real boot's shape and not a
    hypothetical."""
    stamps = [(100.0, False), (500.2, True), (500.4, True), (500.6, True),
              (900.0, False), (999.5, True)]
    got = longest_quiet_span(stamps)
    assert got is not None
    since, until, _ = got
    #: 500.6 -> 999.5 clamps to [501, 999] and wins; the three inside-one-second gaps
    #: clamp to [501, 500] and are dropped rather than read as quiet.
    assert (since, until) == (501, 999), got


def test_THE_SPAN_FINDER_BREAKS_A_TIE_TOWARDS_THE_EARLIER_SPAN():
    """Deterministic means deterministic on equal input too."""
    stamps = [(100.0, True), (105.0, False), (110.0, True), (115.0, False),
              (120.0, True)]
    got = longest_quiet_span(stamps)
    assert got is not None
    assert (got[0], got[1]) == (101, 109), got


# ---- arm 1: the CLOSED window, both bounds from the record

def test_DRIVEN_NEGATIVE_a_closed_quiet_window_chosen_from_the_records_content(
        nvrm_total):
    """Zero NVRM with a NON-ZERO line total over a span the JOURNAL closed: the window
    really was quiet, rather than the bound being broken.

    Neither bound is typed and neither is `now`. Both come from NVRM stamps this boot
    actually holds, so the window cannot be emptied by the box falling silent afterwards
    -- which is precisely what defeated the open-ended shape on gx10-1."""
    if nvrm_total == 0:
        pytest.skip("this box's boot holds no NVRM lines, so it holds no gap BETWEEN "
                    "two of them; the closed arm needs one (gx10-1 has 7 in its "
                    "2026-10-12 boot)")
    span = longest_quiet_span(kernel_stamps())
    if span is None:
        pytest.skip("this boot holds no NVRM-free span that also holds a kernel line: "
                    "every gap closed by two NVRM lines is empty, so the window this "
                    "arm needs does not exist in the record (the stretch after the LAST "
                    "NVRM line is the open-ended arm's and is not a candidate here)")
    since, until, _ = span
    got = sh("--nvrm-window", f"@{since}", f"@{until}", "longest-quiet-span")
    assert got.returncode == 0, got.stderr
    row = parse(got.stdout)
    assert row.get("until") == f"@{until}", (
        "the row must say it was BOUNDED, or an open reading and a closed one are "
        f"indistinguishable in the record: {got.stdout!r}")
    assert int(row["nvrm"]) == 0, (
        "a span between two NVRM lines must hold none; if this fires the clamp or "
        f"journalctl's boundary semantics have changed: {got.stdout!r}")
    assert int(row["kernel-lines"]) > 0, (
        "and the window must hold OTHER lines, or this zero is a broken bound "
        "wearing the same face as a quiet box")


def test_THE_CLOSED_WINDOWS_until_ACTUALLY_BOUNDS(nvrm_total):
    """**THE BOUND DRIVEN BOTH WAYS, which is what earns the zero above.** The same
    `since` with the `until` pushed ONE SECOND PAST the NVRM line that closes the span
    must stop reading zero. Without this, `until=` could be ignored entirely and every
    reading above would still pass."""
    if nvrm_total == 0:
        pytest.skip("this box's boot holds no NVRM lines to bound against")
    stamps = kernel_stamps()
    span = longest_quiet_span(stamps)
    if span is None:
        pytest.skip("this boot holds no closed NVRM-free span holding a kernel line")
    since, until, _ = span
    tight = parse(sh("--nvrm-window", f"@{since}", f"@{until}", "excludes").stdout)
    assert int(tight["nvrm"]) == 0, tight
    wider = parse(sh("--nvrm-window", f"@{since}", f"@{until + 1}", "includes").stdout)
    assert int(wider["nvrm"]) > 0, (
        "one second wider must admit the NVRM line that closes the span; it read "
        f"{wider} -- the end bound is not bounding, or the span's closing line is not "
        "where this test thinks it is")
    assert int(wider["kernel-lines"]) >= int(tight["kernel-lines"]), (tight, wider)


# ---- arm 2: the OPEN-ENDED shape, which now reports a box fact as a SKIP

def test_DRIVEN_NEGATIVE_the_open_ended_arm_skips_on_a_kernel_silent_box(nvrm_total):
    """The after-the-last-NVRM shape, kept because it is the one reading that can catch
    a bound broken at the START. It no longer REDS when the box has logged nothing
    since: that is a fact about the box, not about the tree, and a red there is a test
    the box makes unsatisfiable.

    The skip is BY NAME and carries the anchor stamp and the zero, because a silent skip
    would hide the broken bound this arm exists to catch. Its must-not-fire control is
    the next test."""
    if nvrm_total == 0:
        pytest.skip("no NVRM lines on this box to bound a window after")
    hits = [t for t, is_nvrm in kernel_stamps() if is_nvrm]
    assert hits, "NVRM lines exist under -o cat but not under -o short-unix"
    last = int(hits[-1])
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(last))
    got = sh("--nvrm-window", f"@{last + 60}", "after-the-last")
    assert got.returncode == 0, got.stderr
    row = parse(got.stdout)
    assert "until" not in row, f"this arm is the OPEN-ENDED one: {got.stdout!r}"
    #: THE BOUND IS STILL ASSERTED. A window after the last NVRM line holding one is a
    #: broken START bound, which is a defect of the tree and reds here as it always did.
    assert int(row["nvrm"]) == 0, "a window after the last NVRM line must hold none"
    lines = int(row["kernel-lines"])
    if lines == 0:
        pytest.skip(f"kernel silent since the last NVRM line at {stamp} "
                    f"(0 kernel lines in the window): this box has logged nothing "
                    f"since, so the open-ended window cannot hold the OTHER lines that "
                    f"tell a quiet window from a broken bound. The closed arm above "
                    f"carries the reading; this is a box fact, not a tree fact.")
    assert lines > 0, (
        "and the window must hold OTHER lines, or this zero is a broken bound "
        "wearing the same face as a quiet box")


def test_THE_OPEN_ENDED_ARMS_SKIP_DOES_NOT_FIRE_WHERE_KERNEL_LINES_EXIST(nvrm_total):
    """**A SKIP IS NOT A PASS, so its precondition is driven the other way.** The arm
    above skips on `kernel-lines == 0`; if that predicate were always true the arm would
    be a hole wearing a skip's name. The SAME open-ended reading, taken from the start
    of a span the journal is known to have populated, must read non-zero -- so the skip
    fires for its own reason and not by construction."""
    if nvrm_total == 0:
        pytest.skip("this box's boot holds no NVRM lines to find a populated span in")
    span = longest_quiet_span(kernel_stamps())
    if span is None:
        pytest.skip("this boot holds no closed NVRM-free span holding a kernel line")
    since, _, _ = span
    row = parse(sh("--nvrm-window", f"@{since}", "open-from-a-populated-start").stdout)
    assert "until" not in row, "this control must exercise the OPEN-ENDED form"
    assert int(row["kernel-lines"]) > 0, (
        "the skip predicate reads TRUE over a window the journal populated, so the "
        f"arm above would skip whatever the box did: {row}")


# ---- the label-vs-until rule, pinned in both directions

def test_A_LABEL_IN_THE_until_POSITION_IS_NOT_READ_AS_A_BOUND():
    """**A LABEL SILENTLY READ AS A BOUND WOULD BE A WRONG WINDOW WEARING A RIGHT ONE'S
    FACE.** The two-argument form has meant `<since> <label>` since this mode existed
    and every caller in the script passes one (`since-boot`, `nvrm-prior-hour`,
    `in-window`). The rule is by SHAPE: an `<until>` is `@<digits>` or starts
    `YYYY-MM-DD`. A label matches neither, so it stays a label -- and the row proves it
    by carrying no `until=` field."""
    got = sh("--nvrm-window", f"@{boot_epoch()}", "since-boot")
    assert got.returncode == 0, got.stderr
    row = parse(got.stdout)
    assert "until" not in row, (
        f"a label was swallowed as an end bound: {got.stdout!r}")
    assert got.stdout.split()[0] == "since-boot", got.stdout


def test_A_STAMP_IN_THE_until_POSITION_IS_READ_AS_A_BOUND_AND_SAYS_SO():
    """The other direction of the same rule, and the denominator for the test above: if
    nothing were ever read as an `until`, that test would pass on a mode that has no end
    bound at all."""
    got = sh("--nvrm-window", f"@{boot_epoch()}", f"@{boot_epoch() + 1}")
    assert got.returncode == 0, got.stderr
    row = parse(got.stdout)
    assert row.get("until") == f"@{boot_epoch() + 1}", got.stdout
    assert got.stdout.split()[0] == "window", got.stdout


def test_THREE_ARGUMENTS_REFUSE_A_NON_STAMP_IN_THE_until_POSITION():
    """With three arguments the caller plainly meant a bound, so a non-stamp there is a
    refusal (exit 2) and never a quietly relabelled reading. Driven against the exact
    shape that would be dangerous: a LABEL where the bound belongs."""
    got = sh("--nvrm-window", f"@{boot_epoch()}", "since-boot", "and-a-label")
    assert got.returncode == 2, (
        f"a non-stamp was accepted as an end bound: rc={got.returncode} "
        f"{got.stdout!r}")
    assert "must be @<epoch>" in got.stdout, got.stdout
    assert "nvrm=" not in got.stdout, (
        f"a refusal must print no reading: {got.stdout!r}")


def test_THE_USAGE_TEXT_STATES_THE_LABEL_VS_until_RULE():
    """A rule a caller cannot read is a trap. Both usage strings and the header carry
    the shape rule, so the next reader of this mode is not left to infer it from the
    parse."""
    text = SCRIPT.read_text()
    assert "--nvrm-window <since> [<until>] [label]" in text, "the dispatch usage"
    assert "--nvrm-window <since> [<until>] [<label>]" in text, "the header usage"
    assert "an <until> only if it is `@<digits>`" in text, (
        "the header must SAY how an until is told from a label")


def test_AN_EMPTY_WINDOW_READS_ZERO_LINES():
    """**THE SECOND BLIND FIELD, pinned.** Without `-q -o cat` journalctl prints
    `-- No entries --` for a window with nothing in it, `wc -l` reads 1, and the
    denominator can never be 0 -- so the one line that distinguishes "quiet" from "no
    window at all" could not fire. A window in 2030 is the input that must read 0."""
    got = sh("--nvrm-window", "2030-01-01 00:00:00", "empty")
    assert got.returncode == 0, got.stderr
    row = parse(got.stdout)
    assert int(row["nvrm"]) == 0
    assert int(row["kernel-lines"]) == 0, (
        "an empty window must read 0 lines, not 1; -- No entries -- is not a line")


def test_THE_SELF_TEST_AGREES_WITH_THE_UNBOUNDED_COUNT(nvrm_total):
    """`--nvrm-self-test` is the form the receipt's own first line uses: it refuses
    (non-zero) if the mechanism returns nothing over the whole boot, or if the bound
    disagrees with the unbounded count."""
    got = sh("--nvrm-self-test")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "OK: the bound is live" in got.stdout
    assert f"unbounded={nvrm_total}" in got.stdout
    assert f"bounded-since-boot={nvrm_total}" in got.stdout
    #: The boot stamp it prints is the one `/proc/stat` carries, never `uptime -s` fed
    #: to `date -u -d`, which reads this box's LOCAL time as UTC.
    assert f"boot-epoch {boot_epoch()}" in got.stdout


# ------------------------------------------------------------- the RECEIPT path


def test_THE_RECEIPT_PATH_IS_DRIVEN_with_a_stubbed_make(tmp_path):
    """**THE MODE THE SCRIPT EXISTS FOR, and the only one that was untested.**

    `DIR="$1"` was LOST for one run when the header was rewritten to derive the repo
    root: it had sat above the old hardcoded `cd`, the replacement took the whole
    header, and `mkdir -p "$DIR"` then met an unset variable under `set -u` and exited
    before writing a line. `--collect` had already garbage-collected the unit, so
    `systemctl status` could not find it either and the only symptom was a missing
    file -- the two instruments mutually exclusive, exactly as CLAUDE.md says.

    I had driven `--nvrm-self-test`, both windows and every refusal, and not this: the
    modes that were cheap to test were the only ones tested. A real receipt is ~48
    minutes, so `make` is STUBBED on PATH -- which tests the script's own plumbing
    (argument, directory, per-gate loop, verdict lines, the NVRM rows) and makes no
    claim about the gates themselves.
    """
    #: **THROUGH `_stub_make`, WHICH PINS THE MODE.** This arm used to build its
    #: own `make` stub and so inherited the repo's live classification -- and it
    #: was the one arm the first LIGHT landing's repair missed, because the
    #: repair went into the shared helper this arm did not use.
    #:
    #: It then passed and failed for a reason worth recording: with the working
    #: tree DIRTY the classifier refuses (exit 2) and the receipt takes FULL, so
    #: the arm was green while the fix sat uncommitted and red the moment it was
    #: committed. A test whose verdict turns on whether the tree is dirty is the
    #: same state-dependence one layer further down.
    env = _stub_make(tmp_path)
    out = tmp_path / "receipt-out"
    got, out = _receipt(tmp_path, env=env, name=out.name)
    assert got.returncode == 0, got.stdout + got.stderr
    receipt = out / "receipt.txt"
    assert receipt.is_file(), f"no receipt written to {out}"
    text = receipt.read_text()

    #: THE FOUR GATES EACH APPEAR ONCE, by name, which is what the loop is for.
    for gate in ("lint", "test", "test-clock-span"):
        assert text.count(f"GATE {gate} exit ") == 1, (gate, text)
    assert "RECEIPT start " in text and "RECEIPT end " in text
    assert "sum-of-exits 0" in text
    #: THE TREE ID, not only the commit: a message amend churns the hash after the
    #: gates have run, and the tree is what was tested.
    assert "TREE " in text and "HEAD " in text
    #: 425: AND THE CODE TREE BESIDE IT, by the one function the window phase
    #: matches on -- the tree without docs/ and bench/, read from the tree the
    #: receipt certifies.
    code = subprocess.run([sys.executable, "-B", str(REPO / "tools" / "window_budget.py"),
                           "--code-tree", str(tmp_path / "sandbox")],
                          capture_output=True, text=True, check=True).stdout.split()[1]
    assert re.search(rf"^CODE-TREE {code} \(TREE without docs/ and bench/", text, re.M), text
    #: AND THE NVRM ROWS, each with its own denominator and no duplicated label.
    assert "since-mechanism-check:" in text
    assert "nvrm-prior-hour nvrm=" in text, "the label is duplicated or missing"
    assert "nvrm-prior-hour prior-hour" not in text
    #: Each gate's own whole log is kept, because a summary is for the message and
    #: never the record (CLAUDE.md: a tail -8 once lost a replay's assertion).
    for gate in ("lint", "test", "test-clock-span"):
        assert (out / f"{gate}.log").is_file(), gate


#: **TASK 205: THE ARMS DRIVE A COPY OF THE SCRIPT IN A TMPFS TREE, BESIDE A
#: STUB CENSUS, AND THAT IS THE WHOLE OF WHAT 205 CHANGES.**
#:
#: Until 2026-10-16 every arm below ran the TRACKED `tools/four_gates.sh` with
#: `cwd=REPO`, which stubs `make` and then drives the REAL
#: `tools/box_census.sh` -- deliberately unforgeable (absolute
#: `$REPO/tools/box_census.sh`, no env override; that unforgeability is the
#: hole 161 spent ten days closing and must stay). So the script VOIDED at
#: exit 97 whenever any other pytest existed on the box, and eighteen arms
#: went red for a reason that had nothing to do with the tree.
#:
#: **BOTH NIGHTLIES OF 2026-10-16 CAME BACK RED THAT WAY** (results
#: `nightly-receipts.md`): the nightly runs `make test`, `make test` collects
#: this file, this file drove the real census, and the census saw the
#: nightly's own pytest -- a gate reddening against its own session's work.
#: The glob-parametrize fault in a gate's clothing: there the COVERAGE was a
#: function of disk state, here the VERDICT is a function of process state. A
#: gate that fails on the clock trains the push past it, and a nightly that
#: reds on the box's own activity trains the morning reader to ignore red.
#:
#: The copy keeps the production census unforgeable and makes the arms'
#: reading deterministic: the fake root is a real git repo (the script
#: compares its derived root against `git rev-parse --show-toplevel`, so a
#: bare directory is refused by design), carries the two files the script
#: asserts (`pyproject.toml`, `Makefile`), and holds the script beside the
#: stub at the path `$REPO/tools/box_census.sh` resolves to.
def _precheck_marker(root: pathlib.Path, tree: str | None = None) -> pathlib.Path:
    """Write `<root>/.precheck/<tree-id>` the way `tools/precheck.sh` writes it.

    **EVERY ARM THAT DRIVES THE SCRIPT NEEDS ONE** (247 step 2), for the reason
    `_mode_tool` exists one function along: without it the gate refuses at exit
    98 and 140-odd arms become a test of the refusal. Built here, in the
    sandbox, so these arms never read the REAL repo's `.precheck/` -- the
    coupling results 246 part 4 fault 3 named, where three arms went green at
    23:12Z and red at 23:27Z with nothing changed but the other box pushing.

    `tree=None` means this sandbox's own tree, which is the certified case.
    A tree id passed explicitly is how the MISMATCH arm plants a marker whose
    name says one tree and whose first line says another.
    """
    own = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD^{tree}"],
                         capture_output=True, text=True, check=True).stdout.strip()
    d = root / ".precheck"
    d.mkdir(exist_ok=True)
    marker = d / own
    marker.write_text(f"tree {tree if tree is not None else own}{NL}"
                      f"head deadbeef{NL}stamp 2026-10-26T00:00:00Z{NL}"
                      f"repo {root}{NL}lint 0{NL}tests 0 file(s) selected{NL}")
    return marker


def _sandbox(tmp_path, *, census=None, tracked=()):
    """A copy of `four_gates.sh` in its own git root, beside a stub census.

    `census` maps a `CENSUS_WHEN` phase to the rows the stub prints for it.
    `None` everywhere is an empty box, which is what almost every arm wants.
    The phase keying is what `CENSUS_WHEN` exists for and the script's own
    comment says so: "it exists so a planted stub can answer the mid-gate
    reading differently from the bracket readings".
    """
    root = tmp_path / "sandbox"
    if root.is_dir():
        return root / "tools" / "four_gates.sh", root
    (root / "tools").mkdir(parents=True)
    #: `tracked` is committed BEFORE the initial commit, so a later write to
    #: one of these paths is a MODIFICATION and a new file beside one is an
    #: addition at its own path -- git collapses an untracked tree to its
    #: topmost new directory, so a fixture that wants a specific path in
    #: `git status` has to have committed its parent.
    for rel in tracked:
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("committed by the sandbox" + NL)
    (root / "pyproject.toml").write_text('[project]\nname = "s"\nversion = "0"\n')
    (root / "Makefile").write_text("all:\n\t@true\n")
    shutil.copy2(SCRIPT, root / "tools" / "four_gates.sh")
    #: **THE REAL `module_level_skips.py`, COPIED AND NOT STUBBED.** Only the
    #: CENSUS has to be a stub, because it is the one tool whose answer is a
    #: property of the whole box rather than of the tree under test. Every
    #: other tool the script reaches is deterministic given its input, so the
    #: tracked one is what the arms should drive -- stubbing it would make
    #: these arms agree with a fixture instead of with the tool.
    #: 246 step 1: THE PRE-FLIGHT IMPORTS `receipt_mode.SHARED_INFRA`, so the sandbox
    #: needs that file or the check refuses with "SHARED_INFRA came back EMPTY" -- which
    #: is the right refusal (an empty list would pass over nothing) and the wrong reason
    #: here. The sandbox has no `origin` remote, so the pre-flight then reads NOT
    #: APPLICABLE and proceeds, which is what these arms are about.
    shutil.copy2(REPO / "tools" / "receipt_mode.py", root / "tools" / "receipt_mode.py")
    shutil.copy2(REPO / "tools" / "module_level_skips.py",
                 root / "tools" / "module_level_skips.py")
    #: 399: the engine's name is read from the pin by this sibling of the script.
    shutil.copy2(REPO / "tools" / "engine_pin.py", root / "tools" / "engine_pin.py")
    #: 425: the receipt's CODE-TREE line is computed by this sibling.
    shutil.copy2(REPO / "tools" / "window_budget.py", root / "tools" / "window_budget.py")
    #: 647: a red gate's NETWORK label is read by this sibling.
    shutil.copy2(REPO / "tools" / "network_failure.py", root / "tools" / "network_failure.py")
    #: 661: the room check, the temp tree and the end line are this sourced sibling.
    shutil.copy2(REPO / "tools" / "gate_room.sh", root / "tools" / "gate_room.sh")

    #: THE STUB'S FORMAT IS THE REAL CENSUS'S, and
    #: `test_THE_STUB_CENSUS_PRINTS_THE_REAL_CENSUS_FORMAT` asserts that
    #: against one real invocation rather than leaving it to this comment:
    #: `pid ppid etimes argv...`, one line per match, exit 0 whatever it
    #: found (the count is the reading; an exit code there would be read as a
    #: gate's verdict, which `box_census.sh`'s own header says).
    #: THE DEFAULT IS "the box is empty EXCEPT this receipt's own pytest",
    #: which is what a real census reads during a healthy gate -- so the
    #: mid-gate sampler passes and the ten bracket zeros stay readings rather
    #: than arithmetic. An arm that wants a foreign tree says so.
    #: **KEYED ON `CENSUS_WHEN`, WHICH IS THE PHASE AND NOT THE GATE**:
    #: `four_gates.sh` calls `census before "$g"`, `census after "$g"` and
    #: `census during "$gate"`, and only the first argument reaches the stub
    #: (`CENSUS_WHEN="$when"`, `:354`). My first stub keyed on `test` and the
    #: mid-gate sampler read own-cgroup=0 -- the receipt VOIDed and the arm
    #: looked exactly like the defect 205 exists to remove. Driven against the
    #: real script's own call sites rather than assumed.
    rows = dict(census) if census else {}
    rows.setdefault("during", [OWN_PYTEST])
    #: **THE DOUBLE CARRIES THE REAL TOOL'S CONTRACT, INCLUDING ITS FLAGS** (246 step
    #: 4). `four_gates.sh` now calls the census with `--with-match`, which prepends
    #: `<argv-index>:<token>`. A stub that ignored the flag kept emitting the old row
    #: shape, so `read -r mev pid ppid ...` on the other side took the PID as the
    #: evidence field and shifted every column after it: `/proc/$pid/cgroup` then
    #: missed, every own row counted foreign, and 56 arms failed with a census VOID at
    #: exit 97 -- a test-double fault wearing a tool fault's exit code. The same shape
    #: CLAUDE.md records for the two-positional `Store.append` double.
    body = ["#!/usr/bin/env bash",
            "# STUB (task 205). Format: `pid ppid etimes argv...`, exit 0.",
            "# With --with-match (246) `<argv-index>:<token> ` is prepended, as the",
            "# real box_census.sh does, so the caller's field split still lines up.",
            "# `$PPID` is four_gates.sh itself, which IS in the receipt's own",
            "# cgroup -- that is what makes an OWN row own.",
            '_m=""',
            'for _a in "$@"; do [ "$_a" = --with-match ] && _m="0:/usr/bin/pytest "; done',
            'case "${CENSUS_WHEN:-}" in']
    for phase, lines in rows.items():
        emit = NL.join(
            f'    printf "%s%s {_shq_dq(line)}" "$_m" "$PPID"' if line is OWN_PYTEST
            else '    printf "%s%s" "$_m" ' + _shq(line) for line in lines)
        body.append(f"  {phase})")
        body.append(emit)
        body.append("    ;;")
    body += ["  *) : ;;", "esac", "exit 0"]
    stub = root / "tools" / "box_census.sh"
    stub.write_text(NL.join(body) + NL)
    stub.chmod(0o755)

    #: 247: THE MARKER DIRECTORY IS IGNORED IN THE SANDBOX AS IT IS IN THE REPO,
    #: and that is load-bearing rather than tidy: several arms here assert
    #: `dirty-lines-before 0` on the tree the receipt certifies, and an untracked
    #: `.precheck/` would make the pre-check the thing that dirties the tree --
    #: the same shape as the `tools/__pycache__/` the infra pre-flight created
    #: before it was given `-B` (246 step 1).
    (root / ".gitignore").write_text(".precheck/" + NL)
    subprocess.run(["git", "init", "-q", "."], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-qm", "sandbox"], cwd=root, check=True)
    _precheck_marker(root)
    return root / "tools" / "four_gates.sh", root


#: A SENTINEL, not a string: the row is for the receipt's OWN process and its
#: pid is not known until the script runs, so the stub expands `$PPID` at read
#: time. A literal pid baked in at build time would name a dead process by the
#: time the mid-gate census read it.
OWN_PYTEST = object()


def _shq(text: str) -> str:
    return "'" + text.replace("'", "'\\''") + "'"


def _shq_dq(_marker) -> str:
    """The OWN row's tail, for a DOUBLE-quoted printf that expands `$PPID`."""
    return "1 2 /usr/bin/python /usr/bin/pytest -m" + "\\n"


def _receipt(tmp_path, *args, env=None, census=None, name="out"):
    """Run the sandboxed copy. The one seam every arm below goes through."""
    script, root = _sandbox(tmp_path, census=census)
    out = tmp_path / name
    got = subprocess.run(["bash", str(script), *[str(a) for a in args], str(out)],
                         capture_output=True, text=True, cwd=root,
                         env=env if env is not None else _stub_make(tmp_path))
    return got, out


# ------------------------------------------- 251: the container is DECLARED
#
# **NINE ARMS IN THIS FILE READ THE LIVE `qwen38-flash` UNTIL 2026-10-22.** Every
# one of them declares `--engine-outage tier-a`; `four_gates.sh` maps `tier-a` to
# that literal container name and refuses while it is RUNNING, so the arms'
# verdict was a function of the BOX and of the receipt PHASE and not of the tree:
# 9 failed / 97 passed on gx10-1 with Tier A up
# (`~/bench-archive/251/before-engine-up.log`), the same nine green inside a FULL
# receipt's own outage window, and green on gx10-2 always -- there by the
# UNREADABLE branch, because the container does not exist on that box, so the
# refusal never fired and the arms passed for a reason unrelated to anything they
# assert. Consequence: gx10-1 could not pass a LIGHT receipt while Tier A served
# (gates243: `sum-of-exits 2`, `anchored-FAILED 9`, these nine names).
#
# **THE CONTAINER IS NOW DECLARED EXACTLY THE WAY THE MODE ALREADY IS.** That is
# `_stub_make`'s own argument, one dimension over: 193 made the gate list a
# property of the working tree's diff and it reached these tests, and the repair
# was 160's -- declare what the test is ABOUT, an arm that wants something asks
# for it, every other arm gets the default and keeps the meaning it was written
# with. The engine's state is the same kind of ambient fact as the span's
# classification, so it gets the same seam: `_stub_make` plants a STOPPED
# container by default (a declared outage then PROCEEDS, which is what the nine
# were written for) and `docker=DOCKER_RUNNING` asks for the other one.
#
# One seam and not eleven call sites, deliberately: a twelfth outage arm added
# later inherits the stub instead of landing in the hole. The cost of one seam is
# that a stub which is PRESENT but never REACHED would make all of them pass
# wrongly at once, which is what
# `test_THE_PLANTED_DOCKER_IS_REACHED_AND_NOT_MERELY_ON_PATH` is for.

DOCKER_STOPPED = "stopped"
DOCKER_RUNNING = "running"
#: **THE THIRD STATE, AND THE ONE NEITHER OF THE OTHER TWO CAN PRODUCE**: `docker`
#: RESOLVES on this box and the CONTAINER does not exist. That is gx10-2's permanent
#: state, and until this constant existed the suite could only plant "no docker at
#: all" (`_no_docker_env`) or "a container that answers" -- so the branch gx10-2
#: actually takes every night had no fixture, and the one message covering it was
#: asserted only through the absent-PATH arm, which reaches it for the OTHER reason.
#: Measured against the real binary on gx10-1 (2026-10-23): `docker inspect` on a
#: name that does not exist writes `error: no such object: <name>` to STDERR, writes
#: a bare newline to stdout (so `$(...)` captures the empty string), and exits 1.
DOCKER_NO_CONTAINER = "no-container"

#: PINNED STAMPS, and DIFFERENT from each other on purpose: the refusal's
#: evidence line names `StartedAt` and labels `FinishedAt` as the previous stop,
#: and an arm asserting that cannot fail if the fixture gives both fields the
#: same value. These are gates241b's real pair, which is where the fault showed:
#: the refusal quoted 10:04:45 beside IS RUNNING over a container up since
#: 11:15:02.
PLANTED_STARTED_AT = "2026-10-22T11:15:02.833000000Z"
PLANTED_FINISHED_AT = "2026-10-22T10:04:45.831318538Z"


def _docker_calls(tmp_path) -> pathlib.Path:
    """Where the stub `docker` records that it RAN, one line per invocation.

    **A STUB ON `PATH` IS NOT AN INSTRUMENT UNTIL SOMETHING READS ITS
    EVIDENCE** (gx10-2's point on brief 251, and it generalises): a stub the
    script resolves past -- wrong directory, directory not on `PATH`, `PATH`
    rebuilt downstream, the script calling an absolute path -- passes a
    presence test in full while the LIVE binary answers the question. The
    sentinel carries the argv, so an arm can assert which container was asked
    about and not merely that a file exists.
    """
    return tmp_path / "docker-calls"


def _stub_docker(tmp_path, state: str = DOCKER_STOPPED) -> pathlib.Path:
    """`docker` on PATH answering for a PLANTED container. Returns its DIRECTORY.

    The directory, because `_run_gates` takes a stub dir rather than a file.

    **THE FORMAT IS THE ONE THE SCRIPT ACTUALLY READS**, three fields since
    task 251: `Running StartedAt FinishedAt`. The script branches on the first
    field, so a stopped container must print a leading `false`; it quotes the
    second in the refusal and the third in the `verified stopped` line. A
    two-field stub would leave `$_finished` empty under `set -u`-adjacent
    reading and the stopped line would say `finished `.
    """
    stub = tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    running = "true" if state == DOCKER_RUNNING else "false"
    assert state in (DOCKER_STOPPED, DOCKER_RUNNING, DOCKER_NO_CONTAINER), state
    calls = _docker_calls(tmp_path)
    body = [
        "#!/usr/bin/env bash",
        #: THE RECORD FIRST, so an invocation that then fails is still recorded:
        #: an instrument that logs only its successes reports the attempt and
        #: not the result, which is this repo's most-repeated fault. It matters
        #: most for `DOCKER_NO_CONTAINER`, whose whole subject is a FAILING
        #: call: a stub that recorded after the failure would make the
        #: absent-container state indistinguishable from an absent docker at
        #: the sentinel, which is the very conflation these arms are about.
        f'printf "%s\\n" "$*" >> {calls}',
    ]
    if state == DOCKER_NO_CONTAINER:
        #: THE REAL BINARY'S SHAPE, measured and not imagined (see
        #: `DOCKER_NO_CONTAINER`): a bare newline on stdout, the error on
        #: stderr, exit 1. Both halves matter -- the script discards stderr and
        #: reads the exit code AND the captured text, so a stub that exited 1
        #: while printing a believable state line would exercise a path the
        #: real `docker` cannot produce.
        body += ['printf "error: no such object: ${*: -1}\\n" >&2',
                 "printf '\\n'", "exit 1"]
    else:
        body += [f"printf '%s %s %s\\n' {running} "
                 f"{PLANTED_STARTED_AT} {PLANTED_FINISHED_AT}", "exit 0"]
    (stub / "docker").write_text(NL.join(body) + NL)
    (stub / "docker").chmod(0o755)
    return stub


def _no_docker_env(tmp_path, *, mode="FULL"):
    """An env whose `PATH` holds **no `docker` at all** -- gx10-2's permanent
    state, and today invisible on the PROCEEDING path.

    Built by REPLACING each `PATH` directory that holds a `docker` with a
    directory of symlinks to everything else in it, because on this box
    `docker` lives in `/usr/bin` beside `git`, `python3`, `sed`, `tr` and
    `date`: dropping those directories would take the script's whole toolchain
    with it and the arm would go red for a reason that has nothing to do with
    its subject.

    **THE ABSENCE IS ASSERTED HERE AND NOT ASSUMED**, with the replaced
    directories named in the message -- `shutil.which` resolves the way the
    shell does, so "there is no docker on this PATH" is measured rather than
    believed, and the toolchain is measured too so a broken farm cannot read as
    a finding about the script.
    """
    env = _stub_make(tmp_path, mode=mode, docker=None)
    #: **THE FARM'S NAME IS NOT AN OUT-DIR NAME, and it used to be.** It was
    #: `tmp_path / "nodocker"`, which is exactly the `name=` the one arm that
    #: calls this helper passes to its receipt -- so the symlink farm and the
    #: receipt's output directory were ONE PATH, and `four_gates.sh` wrote its
    #: gate logs in among 2,030 symlinks to `/usr/bin` for as long as both
    #: existed. Nothing read it, so nothing said so; the occupied-output-dir
    #: guard refused it on its first run and that is how it was found. A shared
    #: scratch path is not a private instrument (CLAUDE.md), and the cure is the
    #: same one: a name no caller would pass as an output directory.
    farm = tmp_path / "path-farm-no-docker"
    farm.mkdir(exist_ok=True)
    parts, replaced = [], []
    for part in env["PATH"].split(os.pathsep):
        if not part or not pathlib.Path(part).is_dir():
            parts.append(part)
            continue
        if shutil.which("docker", path=part):
            replaced.append(part)
            for entry in pathlib.Path(part).iterdir():
                #: `dockerd` and friends go too: the subject is a box with no
                #: docker, not a box with a crippled one.
                if entry.name.startswith("docker") or (farm / entry.name).exists():
                    continue
                try:
                    (farm / entry.name).symlink_to(entry)
                except OSError:
                    pass
            parts.append(str(farm))
        else:
            parts.append(part)
    path = os.pathsep.join(dict.fromkeys(parts))
    assert shutil.which("docker", path=path) is None, (
        f"`docker` is still resolvable after replacing {replaced or 'nothing'}: "
        f"this env is not the absent-docker state it claims to be")
    for need in ("bash", "git", "python3", "sed", "grep", "tr", "date", "make"):
        assert shutil.which(need, path=path), (
            f"`{need}` was lost along with docker (replaced {replaced}), so a "
            f"red from this env would be about the PATH and not the script")
    return {**env, "PATH": path}


def _stub_make(tmp_path, *, red_gate=None, mode="FULL", docker=DOCKER_STOPPED):
    """`make` on PATH, exiting 2 for one named gate and 0 for the rest, AND the
    mode pinned.

    The gate name is `$1`, so one stub drives the green receipt and every red
    one, and the caller names which gate fails rather than the stub deciding.

    **THE MODE IS PINNED HERE BECAUSE 193 MADE THE GATE LIST A FUNCTION OF THE
    WORKING TREE'S OWN DIFF, AND THAT REACHED THESE TESTS.** Every arm that
    drives the real script inherited whatever this repo's current span
    classified as: `gates193b` passed with five gates because its span touched
    `four_gates.sh` and was FULL, and the first LIGHT landing (195) turned
    eleven of them red at once, because the script correctly ran two gates
    while the arms still expected five.

    That is the fault 193 exists to prevent, committed inside 193: a test's
    coverage became a property of the filesystem rather than of the
    repository, exactly as `test_align_head_candidate.py`'s glob once made the
    case count a property of which checkpoints were cached. The repair is the
    same one 160 used -- declare what the test is ABOUT. An arm that wants
    LIGHT asks for it; every other arm gets FULL and keeps the meaning it was
    written with.
    """
    stub = tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    #: **AND IT RECORDS ITS ARGV WHEN AN ARM ASKS** (283 step 5). A stub that only
    #: exits 0 can say whether the script RAN `make` and not WHAT IT ASKED FOR, and
    #: step 5's whole subject is one argument on one gate: `REPLAY_GATE=0` under LIGHT.
    #: `$*` and not `$1`, because the variable override is a later word; off by default
    #: so no existing arm's environment changes.
    body = ["#!/usr/bin/env bash",
            'if [ -n "${MAKE_ARGV:-}" ]; then printf \'%s\\n\' "$*" >>"$MAKE_ARGV"; fi',
            #: 661: where the gate's temp tree was, and a file written into it.
            'if [ -n "${MAKE_TMPDIR_LOG:-}" ]; then'
            ' printf \'%s\\n\' "${TMPDIR:-}" >>"$MAKE_TMPDIR_LOG";'
            ' : > "${TMPDIR:-/nonexistent}/written-by-$1"; fi',
            #: 661b-2: one gate that hangs, for the arm that stops the run in it.
            'if [ -n "${MAKE_SLEEP_GATE:-}" ] && [ "$1" = "$MAKE_SLEEP_GATE" ]; then sleep 120; fi',
            "echo '1 passed in 0.01s'"]
    if red_gate is not None:
        body += [f'if [ "$1" = "{red_gate}" ]; then echo "FAILED x"; exit 2; fi']
    body += ["exit 0"]
    (stub / "make").write_text(NL.join(body) + NL)
    (stub / "make").chmod(0o755)
    #: **AND THE CONTAINER, FOR THE SAME REASON AS THE MODE** (251). Every arm
    #: that declares `--engine-outage` builds its env here or in a dict spread
    #: from here, so this is the one place the live `docker` can be taken out of
    #: these arms' reach. `docker=None` plants nothing, for the one arm whose
    #: subject is a PATH with no docker on it.
    if docker is not None:
        _stub_docker(tmp_path, docker)
    #: 399: THE ENGINE'S NAME COMES FROM THE PIN, so every arm gets one: the
    #: container the pre-399 arms were written against. A 399 arm overrides it.
    pin = tmp_path / "brain-pin.env"
    pin.write_text("BRAIN_TOKEN=decoy\nBRAIN_ENGINE_CONTAINER=qwen38-flash\n")
    return {**os.environ, "PATH": f"{stub}:{os.environ['PATH']}",
            "FOUR_GATES_MODE_TOOL": _mode_tool(tmp_path, mode),
            "BRAIN_ENV_FILE": str(pin)}


def _mode_tool(tmp_path, mode="FULL") -> str:
    """A classifier stub, so an arm's gate list does not depend on this repo.

    **EVERY ARM THAT DRIVES THE SCRIPT NEEDS ONE**, not just the ones using
    `_stub_make`. Three arms here build their own `make` stub, and each was
    state-dependent in its own way: one went red the moment the working tree
    went clean (a DIRTY tree makes the classifier refuse, which takes FULL),
    and the planted-repo arm took FULL only because `receipt_mode.py` does not
    exist inside a planted repo -- deterministic by accident, and it passes
    `--engine-outage`, which a LIGHT receipt refuses. Copying the classifier
    into a fixture would have flipped it with nothing saying so.
    """
    stub = tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    tool = stub / f"mode_{mode.lower()}.py"
    tool.write_text(
        "#!/usr/bin/env python3\nimport sys\n"
        f"print('mode: {mode}')\nprint('reason: pinned {mode} by the test')\n"
        f"sys.exit({0 if mode == 'LIGHT' else 1})\n")
    tool.chmod(0o755)
    return str(tool)


@pytest.mark.parametrize("red_gate", ["lint", "test", "test-clock-span"])
def test_A_RED_GATE_EXITS_NON_ZERO_so_NOTHING_CAN_CHAIN_ON_A_RED_RECEIPT(
        tmp_path, red_gate):
    """**THE SCRIPT EXITED 0 ON A RED RECEIPT UNTIL 2026-10-12.**

    The receipt block was the file's last statement, so the status was its final
    `echo`'s: 0, always. `four_gates.sh && push` would have published a red tree,
    and the red receipt of 2026-10-10 logged `sum-of-exits 2` beside a launcher
    reading `EXIT 0` (gx10-1's find).

    It is this file's own subject pointed at itself: every other instrument in the
    script was built so no state of the box could leave it silently zero, and the
    status the script itself reported was downstream of an `echo`. No state of the
    gates could have made it different.

    **PARAMETERISED OVER ALL FOUR GATES** rather than driven once, because the
    status is computed from `$rcs` and `$rcs` is accumulated in a loop: a single
    arm would pass on a script that only noticed the LAST gate, which is exactly
    the shape a naive `rc=$?` after the loop would have. The receipt is asserted
    to carry the real sum beside the one-bit exit, so the line and the status
    cannot drift apart.
    """
    env = _stub_make(tmp_path, red_gate=red_gate)
    out = tmp_path / f"red-{red_gate}"
    got, out = _receipt(tmp_path, env=env, name=out.name)
    assert got.returncode != 0, (
        f"a red {red_gate} gate exited 0 -- `four_gates.sh && push` would publish "
        f"it:{NL}{got.stdout}{got.stderr}")
    text = (out / "receipt.txt").read_text()
    assert f"GATE {red_gate} exit 2" in text, text
    #: THE RECORD KEEPS THE EXACT SUM; the exit is the one-bit answer. Both, so a
    #: reader can tell WHICH gate failed and a chainer cannot proceed.
    assert "sum-of-exits 2" in text, text
    assert "sum-of-exits 0" not in text


def test_THE_EXIT_IS_ONE_AND_NOT_THE_SUM_because_a_sum_CAN_WRAP_TO_ZERO():
    """`exit` truncates to its low 8 bits, so `exit 256` reports SUCCESS.

    Four gates exiting 64 each sum to exactly 256. `make` returns 2 here so the
    arithmetic is not reachable today, but a status that CAN report success on a
    failure is the bug being fixed, with a narrower input range -- so the script
    exits 1 on any non-zero gate and never `exit $rcs`. Asserted on the source,
    because the condition that would prove it at runtime is unreachable by
    construction and a test that cannot fail is the thing this file is about.
    """
    text = SCRIPT.read_text()
    executable = [ln for ln in text.splitlines()
                  if ln.strip() and not ln.strip().startswith("#")]
    assert any(ln.strip() == 'test "$rcs" -eq 0 || exit 1' for ln in executable), (
        "the receipt path no longer exits on a non-zero gate")
    assert not any("exit $rcs" in ln or "exit ${rcs}" in ln for ln in executable), (
        "the status is the SUM, which wraps to 0 at 256")


# --------------------------------------------------- the refusals, and no side effects


def test_THE_USAGE_REFUSALS_ARE_DRIVEN():
    """A mode with no argument refuses rather than reading an empty bound: `ts >= ''`
    admits every row, which is the empty-default fault the quiet gate paid for."""
    assert sh().returncode == 2
    assert sh("--nvrm-window").returncode == 2
    assert "usage" in sh("--nvrm-window").stdout.lower()


def test_THE_READING_MODES_WRITE_NOTHING():
    """A dry run that WRITES is not a dry run (CLAUDE.md, 2026-10-03: `make
    units-install` sat before a guard under a line reading DRY RUN). These modes are
    reads, so the tree is unchanged after them and no output directory appears.
    """
    before = subprocess.run(["git", "status", "--porcelain"], cwd=REPO,
                            capture_output=True, text=True).stdout
    sh("--nvrm-self-test")
    sh("--nvrm-window", f"@{boot_epoch()}", "probe")
    sh()
    after = subprocess.run(["git", "status", "--porcelain"], cwd=REPO,
                           capture_output=True, text=True).stdout
    assert before == after


# ------------------------------------------------- TASK 160 A.2: the fifth step
#
# **WHY THESE ARMS EXIST.** The receipt's `test` gate reports what pytest
# COLLECTED, and a module-level `pytest.importorskip` raises during collection,
# so 34 tests in `tests/rules/test_perception_sev.py` were outside every total
# either box has quoted and the summary line could not have said so. The gate now
# prints the census from the TREE and then runs the overlay that collects them.


def test_THE_TEST_GATE_PRINTS_WHAT_IT_DID_NOT_COLLECT(tmp_path):
    """The census line, with its denominator and its interpreter.

    Asserted against the tool's own reading in the same call rather than
    against a literal 34, because the number is a fact about this box's venv
    and a literal here would rot the day cv2 arrives in it -- the
    `test_console_api.py` 503 fault.
    """
    import sys
    sys.path.insert(0, str(REPO / "tools"))
    import module_level_skips as mls

    #: THE INTERPRETER IS PINNED TO THIS TEST'S OWN, because the count is a fact
    #: about an interpreter: `.venv/bin/python` reads 34 uncollected here and a
    #: bare `python3` reads 51. Inheriting whichever the script resolves would make
    #: this arm agree or disagree depending on the box's layout -- and in a
    #: WORKTREE `$REPO/.venv/bin/python` does not exist at all, which is how this
    #: arm first went red on gx10-1.
    #: **AND THE ROOT IS THE REAL `tests/`, NAMED** (205). The script defaults
    #: `MODULE_SKIP_ROOT` to `$REPO/tests`, and since the arms now drive a COPY
    #: in a sandbox root that has no `tests/` at all, the default would point
    #: the census at nothing and this arm would compare the real tree's 34
    #: against the sandbox's 0 -- a zero from a path that does not exist, which
    #: is the fault this arm's sibling below exists to catch. The subject is
    #: the census over the REAL tree, so the real tree is what it is given.
    env = {**_stub_make(tmp_path), "MODULE_SKIP_PY": sys.executable,
           "MODULE_SKIP_ROOT": str(REPO / "tests")}
    out = tmp_path / "census"
    got, out = _receipt(tmp_path, env=env, name=out.name)
    assert got.returncode == 0, got.stderr
    text = (out / "receipt.txt").read_text()
    rows = mls.census(REPO / "tests")
    uncollected = sum(n for _, _, _, n, ok in rows if not ok)
    assert f"{uncollected} test(s) uncollected" in text, text
    assert "test_*.py scanned" in text, text
    #: The line sits under the `test` gate and BEFORE the overlay's, because its
    #: subject is what that gate missed.
    assert text.index("module-skips") > text.index("GATE test exit")
    assert text.index("module-skips") < text.index("GATE test-overlay exit")


def test_THE_CENSUS_LINE_READS_NONE_ON_A_TREE_WITH_NO_SUCH_FILE(tmp_path):
    """**THE DIRECTION A CENSUS IS NEVER DRIVEN IN.**

    An instrument shown only trees that contain its subject has never had its
    zero read, and a tool pointed at nothing prints the same clean nothing as
    one that found nothing (CLAUDE.md, the eighth blind instrument of
    2026-10-03). `MODULE_SKIP_ROOT` is the handle; the real `tests/` is the
    default, which is the pipeline-default rule.
    """
    empty = tmp_path / "notests"
    empty.mkdir()
    (empty / "test_plain.py").write_text("def test_a():" + NL + "    pass" + NL)
    env = {**_stub_make(tmp_path), "MODULE_SKIP_ROOT": str(empty)}
    out = tmp_path / "none"
    got, out = _receipt(tmp_path, env=env, name=out.name)
    assert got.returncode == 0, got.stderr
    text = (out / "receipt.txt").read_text()
    assert "0 of 0 declared file(s) stop collection here" in text, text
    assert "of 1 test_*.py scanned" in text, text


def test_THE_OVERLAY_IS_A_FIFTH_GATE_AND_ITS_RED_REDS_THE_RECEIPT(tmp_path):
    """A step whose exit does not reach `$rcs` is a step nothing chains on.

    The whole point of the 2026-10-12 exit fix is that a red cannot leave the
    script at 0; a fifth invocation added outside the sum would have reopened
    exactly that hole for the one gate that had never been in a receipt.
    """
    env = _stub_make(tmp_path, red_gate="test-overlay")
    out = tmp_path / "red-overlay"
    got, out = _receipt(tmp_path, env=env, name=out.name)
    assert got.returncode != 0, (
        "a red overlay step exited 0 -- the fifth gate is outside the sum:"
        + NL + got.stdout + got.stderr)
    text = (out / "receipt.txt").read_text()
    assert "GATE test-overlay exit 2" in text, text
    assert "sum-of-exits 2" in text, text
    assert (out / "test-overlay.log").is_file(), "the overlay needs its own log"


def test_THE_OVERLAY_STAYS_OUT_OF_make_test_SO_THE_BARE_MODE_STAYS_BARE():
    """results 106:1576-1590 is the reason, and it is a measured one.

    An overlay applied wider than the tool that needs it hides exactly the
    tests that must not use it: that run put cv2 on both sides of a whole-tree
    diff, so the comparison agreed with itself about the wrong environment and
    two tests were green in a worktree and red in the live tree. So `make test`
    must NOT gain the overlay; the receipt takes both modes instead.
    """
    makefile = (REPO / "Makefile").read_text()
    recipe = makefile.split(NL + "test:", 1)[1].split(NL + NL, 1)[0]
    assert "test-overlay" not in recipe.replace("`make test-overlay`", ""), (
        "`make test` must stay the bare-venv mode (the Makefile's own comment "
        "at :43-50 and results 106:1576-1590)")
    #: And the receipt DOES take it, which is the other half of the same rule.
    assert 'make test-overlay >"$DIR/test-overlay.log"' in SCRIPT.read_text()


# ------------------- TASK 160 addendum: the verdict line names every gate
#
# Ruled by the planning session 2026-10-13 on gx10-1's finding: `sum-of-exits 0`
# became a FIVE-term sum here and stayed a four-term sum there, two quantities
# under one name that a cross-box reader would have read as one series. The line
# now states the term count and each gate's exit by name.


def test_THE_VERDICT_LINE_NAMES_EVERY_GATE_AND_STATES_HOW_MANY(tmp_path):
    """The count is what makes the sum readable across the boxes.

    `over 4 gates` is the term count the other box can compare against its own
    before it compares the sums -- the same discipline as reading a receipt's
    skip set before comparing its totals.
    """
    env = _stub_make(tmp_path)
    out = tmp_path / "named"
    got, out = _receipt(tmp_path, env=env, name=out.name)
    assert got.returncode == 0, got.stderr
    line = [ln for ln in (out / "receipt.txt").read_text().splitlines()
            if ln.startswith("RECEIPT end")]
    assert len(line) == 1, line
    assert "sum-of-exits 0 over 4 gates:" in line[0], line[0]
    for gate in ("lint", "test", "test-overlay", "test-clock-span"):
        assert f" {gate} 0" in line[0], (gate, line[0])


@pytest.mark.parametrize("red_gate", ["lint", "test", "test-clock-span", "test-overlay"])
def test_THE_RED_GATE_IS_NAMED_BY_ITS_OWN_NON_ZERO_IN_THE_VERDICT_LINE(
        tmp_path, red_gate):
    """**A SUM CANNOT SAY WHICH GATE FAILED; this line can.**

    Parameterised over all five because a single arm passes on an
    implementation that records only the last gate's exit against every name --
    the shape a `$rc` read after the loop would have, which is the same fault
    the exit itself had until 2026-10-12.
    """
    env = _stub_make(tmp_path, red_gate=red_gate)
    out = tmp_path / f"named-red-{red_gate}"
    got, out = _receipt(tmp_path, env=env, name=out.name)
    assert got.returncode != 0, got.stdout
    line = [ln for ln in (out / "receipt.txt").read_text().splitlines()
            if ln.startswith("RECEIPT end")][0]
    assert "sum-of-exits 2 over 4 gates:" in line, line
    assert f" {red_gate} 2" in line, (red_gate, line)
    #: And every OTHER gate reads 0 on the same line, so one red cannot smear.
    others = [g for g in ("lint", "test", "test-overlay", "test-clock-span")
              if g != red_gate]
    for gate in others:
        assert f" {gate} 0" in line, (gate, line)


def test_THE_sum_of_exits_TOKEN_IS_UNCHANGED_SO_EXISTING_READERS_STILL_READ_IT():
    """The addendum extends the line; it does not rename the number.

    Both boxes' notes, this file's other arms and anything a hand reads grep
    `sum-of-exits N`. Keeping that token verbatim is why the change costs no
    reader anything -- the opposite of a counter renamed under its consumers.
    """
    text = SCRIPT.read_text()
    assert 'sum-of-exits $rcs over $gate_count gates:$gate_exits' in text, (
        "the verdict line no longer carries the `sum-of-exits $rcs` token first")
# ------------------------------------------------------ THE CENSUS CALL (brief 161)
#
# CLAUDE.md's rule of 2026-10-03 -- a process census of ZERO other pytest trees before
# EVERY gate -- was implemented by NOTHING for ten days. `tools/box_census.sh` was
# tracked and tested that same day and the CALL was never written: over 9,579 tracked
# files there are 33 references to it and exactly ONE executes it
# (`tests/test_box_census.py`, through `--stdin`), the rest being prose, usage text and
# `tools/four_gates.sh`'s own comment citing that rule and implementing none of it
# (grep `box_census.sh`, 2026-10-03, under WHY THIS FILE IS TRACKED -- it has moved
# from `:61` to `:72` already). A tested instrument with no subject -- the
# `Gate.decide`-has-no-production-caller shape inside the thing both boxes gate with.
#
# SO THESE ARMS TEST THE CALL AND NOT THE MATCHER. `tests/test_box_census.py` stays the
# matcher's test and drives it through `--stdin`; what could not be seen from there is
# whether anything ever RUNS it. The census is STUBBED at the path the script derives
# (`$REPO/tools/box_census.sh`), which is why the arms plant a real git repo holding a
# byte-identical copy of the real script rather than overriding a path by environment:
# an env override would be a second way for a receipt to run with no census, which is
# the defect being fixed.
#
# AND NO ARM SPAWNS A REAL PYTEST, for `tests/test_box_census.py`'s reason: a live
# `python -m pytest` is exactly what every census on this box is looking for, so a test
# that started one would void whatever receipt was running. The planted process is
# pid 1, which is real, in a real and definitely different cgroup (`0::/init.scope`),
# so the caller's foreign/own decision is taken on a live `/proc` read.

CENSUS_CLEAN = NL.join(["#!/usr/bin/env bash", "exit 0"]) + NL

#: Clean on the FIRST call and a planted foreign tree on every call after it. The call
#: order is `before <gate1>`, `after <gate1>`, `before <gate2>`, ... so gate1 RUNS, its
#: end-of-gate census RECORDS the tree without voiding (step 2's design: the window's
#: second bracket is a record, the next gate's pre-gate census is what enforces), and
#: the pre-gate census of gate2 voids. It counts CALLS rather than naming a gate so the
#: arm does not care what gate2 is called -- 160 adds a fifth gate to this loop.
CENSUS_DIRTY_AFTER_THE_FIRST_CALL = NL.join([
    "#!/usr/bin/env bash",
    'n=0',
    'test -f "$CENSUS_CALLS" && n=$(cat "$CENSUS_CALLS")',
    'echo $((n + 1)) > "$CENSUS_CALLS"',
    'if [ "$n" -ge 1 ]; then',
    #: Five argv tokens, so the caller's argv[0..2] bound is a thing this arm can see
    #: the OTHER side of: a receipt is a published record and brief 161 bounds it at
    #: three tokens.
    '  echo " 1 0 999999 /usr/bin/pytest tests/x.py -q NOTPRINTED4 NOTPRINTED5"',
    'fi',
    "exit 0",
]) + NL


def _plant_census_repo(tmp_path, census_body):
    """A real git repo holding the REAL script and a STUBBED census at the derived path.

    `git init` and a commit, because the script's root check asks GIT for the toplevel
    and compares it against the derived root -- two filenames are not a repository
    (`test_A_DIRECTORY_THAT_MERELY_HOLDS_THE_TWO_NAMES_IS_NOT_A_REPO_ROOT`). The script
    is copied BYTE-IDENTICAL from `SCRIPT.read_text()`, so these arms drive the real
    logic and not a paraphrase of it.
    """
    root = tmp_path / "censusrepo"
    (root / "tools").mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text("[tool.ruff]\n")
    (root / "Makefile").write_text("lint:\n\t@true\n")
    planted = root / "tools" / "four_gates.sh"
    planted.write_text(SCRIPT.read_text())
    #: 246 step 1: the pre-flight imports `receipt_mode.SHARED_INFRA`, so the planted
    #: tree needs that file or the check refuses with "came back EMPTY" -- the right
    #: refusal for the wrong reason here. With no `origin` remote the pre-flight then
    #: reads NOT APPLICABLE and proceeds, which is what these census arms are about.
    shutil.copy2(REPO / "tools" / "receipt_mode.py", root / "tools" / "receipt_mode.py")
    #: 399: the engine's name is read from the pin by this sibling of the script.
    shutil.copy2(REPO / "tools" / "engine_pin.py", root / "tools" / "engine_pin.py")
    #: 425: the receipt's CODE-TREE line is computed by this sibling.
    shutil.copy2(REPO / "tools" / "window_budget.py", root / "tools" / "window_budget.py")
    #: 647: a red gate's NETWORK label is read by this sibling.
    shutil.copy2(REPO / "tools" / "network_failure.py", root / "tools" / "network_failure.py")
    #: 661: the room check, the temp tree and the end line are this sourced sibling.
    shutil.copy2(REPO / "tools" / "gate_room.sh", root / "tools" / "gate_room.sh")
    census = root / "tools" / "box_census.sh"
    census.write_text(census_body)
    census.chmod(0o755)
    git = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
    #: 247: IGNORED AND TRACKED, BOTH. Ignored so the marker this fixture writes
    #: below is not a new `git status --porcelain` line in a tree whose
    #: dirty-lines these arms read; TRACKED so the `.gitignore` itself is not a
    #: new line either. Adding one and not the other moves the count by one in
    #: the same direction.
    (root / ".gitignore").write_text(".precheck/\n")
    #: By name, never `git add -A` (CLAUDE.md), even in a throwaway repo: the habit is
    #: the rule.
    subprocess.run([*git, "add", "pyproject.toml", "Makefile", ".gitignore"], check=True,
                   capture_output=True)
    subprocess.run([*git, "commit", "-q", "-m", "planted"], check=True,
                   capture_output=True)
    #: 247 step 2: the pre-check gate refuses at exit 98 without a marker for the
    #: tree it is handed, and these arms are about the CENSUS. Written here, in
    #: the planted tree, for the reason `_mode_tool` is pinned per arm: a census
    #: arm's verdict must not be a function of whether somebody ran `make
    #: precheck` in the real repo this hour.
    _precheck_marker(root)
    return planted


def test_A_CLEAN_CENSUS_LETS_THE_RECEIPT_REACH_ITS_VERDICT(tmp_path):
    """Arm 1: the census runs before AND after every gate, reads clean, and the receipt
    runs to `sum-of-exits`.

    The per-gate line carries THREE DENOMINATORS, which is the whole reason this is not
    a bare zero: `matched` (what the tracked matcher found at all), `own-cgroup` (how
    many of those were this receipt's own gates) and `ps-lines` (that the process table
    was read at all). `foreign=0 matched=0 ps-lines=0` would be a broken instrument and
    reads differently from a quiet box -- the discrimination the NVRM block above exists
    to provide, in the census.

    **ITS CENSUS IS NO LONGER EMPTY AT EVERY CALL, AND THAT IS TASK 162 ITEM 2.** This
    arm used to plant `CENSUS_CLEAN`, which answers nothing to anybody, and it passed --
    which is precisely the hole: a receipt whose matcher is totally broken reads exactly
    like this one. The planted census now answers the MID-GATE reading with this
    receipt's own pytest (the harness's pid, which really is alive and really is in the
    same cgroup) and the bracket readings with nothing, so the three bracket denominators
    below are unchanged and the receipt reaches its verdict only because the control
    fired. `CENSUS_CLEAN` is still driven -- by
    `test_THE_MID_GATE_CENSUS_VOIDS_WHEN_OUR_OWN_PYTEST_IS_NEVER_SEEN`, where it now
    exits 97.
    """
    planted = _plant_census_repo(tmp_path, census_own_during(os.getpid()))
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(tmp_path / "calls-green")}
    out = tmp_path / "green"
    got = subprocess.run(["bash", str(planted), str(out)], capture_output=True,
                         text=True, cwd=tmp_path, env=env)
    assert got.returncode == 0, got.stdout + got.stderr
    text = (out / "receipt.txt").read_text()
    for gate in ("lint", "test", "test-clock-span"):
        assert f"census before {gate}: foreign=0 matched=0 own-cgroup=0 ps-lines=" in text, (
            gate, text)
        assert f"census after {gate}: foreign=0 matched=0 own-cgroup=0 ps-lines=" in text, (
            gate, text)
        assert f"GATE {gate} exit 0" in text, (gate, text)
    assert "sum-of-exits 0" in text
    assert "RECEIPT end " in text
    assert "VOID" not in text, text
    #: AND THE RECEIPT REACHED THAT VERDICT THROUGH THE MID-GATE CONTROL, not past it.
    assert re.search(r"^census during test: foreign=0 matched=1 own-cgroup=1 "
                     r"ps-lines=\d+ unreadable=0$", text, re.M), text
    assert "MIDGATE PASS test: own-cgroup=1 on attempt 1" in text, text
    #: And `ps-lines` is a real reading, not a constant: the process table is non-empty
    #: on any box that is running this test.
    rows = [ln for ln in text.splitlines() if ln.startswith("census before")]
    #: FIELD-WISE, not `rsplit`: the reading line gained `unreadable=N` after
    #: `ps-lines=N` (task 162 item 2) and an int() over the tail of the line would have
    #: died on the bucket rather than reading the denominator it was written for.
    assert all(int(ln.split("ps-lines=", 1)[1].split()[0]) > 0 for ln in rows), rows
    #: AND THE NEW BUCKET IS PRINTED AT ZERO, on every reading: "no churn" and "the
    #: bucket is not wired" must not be the same blank.
    assert all("unreadable=" in ln for ln in rows), rows


def test_A_NON_ZERO_CENSUS_IS_A_VOID_EXIT_97_AND_NO_GATE_RUNS_AFTER_IT(tmp_path):
    """Arm 2: a foreign tree before a gate writes the VOID line, exits 97, and runs no
    further gate.

    **97 AND NOT 1, BECAUSE A VOID IS NOT A RED.** It says the measurement is void --
    another session's pytest was on the box -- not that the tree under test failed, and
    a caller that cannot tell them apart would either publish a void receipt or file a
    void as a defect of the code. 0 green, 1 a red gate, 96 the caller's stale-pin
    refusal, 97 a census VOID.

    The arm also pins the END-of-gate census as a RECORD and not a gate: the planted
    tree is visible to `census after lint` and lint's own exit stands. That is step 2's
    design, and the residue it leaves (a tree that appears AND finishes inside one
    gate's run) is seen by neither bracket and is recorded in results 161 rather than
    papered over here.
    """
    counter = tmp_path / "census-calls"
    planted = _plant_census_repo(tmp_path, CENSUS_DIRTY_AFTER_THE_FIRST_CALL)
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(counter)}
    out = tmp_path / "void"
    got = subprocess.run(["bash", str(planted), str(out)], capture_output=True,
                         text=True, cwd=tmp_path, env=env)
    assert got.returncode == 97, (
        f"a census that found another pytest tree exited {got.returncode}, not 97; a "
        f"VOID is not a red and not a green:{NL}{got.stdout}{got.stderr}")
    text = (out / "receipt.txt").read_text()

    #: The first gate ran and its own exit stands.
    assert "GATE lint exit 0" in text, text
    #: Its END-of-gate census SAW the tree and did not void on it.
    assert "census after lint: foreign=1 matched=1 own-cgroup=0 ps-lines=" in text, text
    assert "(recorded, NOT a void" in text, text
    #: The next gate's PRE-gate census voided.
    assert re.search(r"^VOID: census found 1 other pytest trees before \S+$", text,
                     re.M), text
    #: **AND NO GATE RAN AFTER IT.** Exactly one `GATE ` line in the whole receipt.
    assert text.count("GATE ") == 1, text
    assert "RECEIPT end " not in text, "the receipt reached its verdict after a VOID"
    assert "sum-of-exits" not in text

    #: PIDS, CGROUPS AND argv[0..2] -- and no more argv than that. TWO rows, because
    #: the planted tree is reported twice by design: once by `census after lint` as a
    #: record and once inside the VOID block of the next gate's pre-gate census. The
    #: count is asserted rather than `>= 1`, so a row appearing or vanishing is seen.
    procs = [ln for ln in text.splitlines() if "CENSUS-PROC" in ln]
    assert len(procs) == 2, procs
    assert "pid=1 " in procs[0] and "ppid=0 " in procs[0], procs[0]
    assert "cgroup=0::/init.scope " in procs[0], (
        "the cgroup is not read from /proc for the pid the census reported", procs[0])
    assert "argv[0..2]=/usr/bin/pytest tests/x.py -q" in procs[0], procs[0]
    assert "NOTPRINTED" not in text, (
        "argv beyond [0..2] reached the receipt, which is a published record", procs[0])


def test_AN_UNRUNNABLE_CENSUS_VOIDS_rather_than_reading_ZERO(tmp_path):
    """An empty instrument exits 0 (CLAUDE.md). A census that cannot run and a census
    that found nothing are the same `wc -l` to any caller that does not ask, so the
    missing-tool case is a VOID with its own line and not a clean reading."""
    planted = _plant_census_repo(tmp_path, CENSUS_CLEAN)
    (planted.parent / "box_census.sh").chmod(0o444)
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(tmp_path / "calls-unrunnable")}
    out = tmp_path / "unrunnable"
    got = subprocess.run(["bash", str(planted), str(out)], capture_output=True,
                         text=True, cwd=tmp_path, env=env)
    assert got.returncode == 97, got.stdout + got.stderr
    text = (out / "receipt.txt").read_text()
    assert "VOID: the tracked census is not executable at " in text, text
    assert text.count("GATE ") == 0, text


def _executable_numbered(text):
    """(1-based line number, line) for every non-comment, non-blank line."""
    return [(n, ln) for n, ln in enumerate(text.splitlines(), 1)
            if ln.strip() and not ln.lstrip().startswith("#")]


def _owned_gates(assign: str) -> str:
    """776: the FULL list has one owner, `FULL_GATES="..."` near the top of the
    script (the window asks for it with `--full-gate-list`); its assignment
    `GATES="$FULL_GATES"` is read as that literal, so every pin below still pins
    the names and not a variable."""
    if assign != 'GATES="$FULL_GATES"':
        return assign
    owners = [ln.strip() for ln in SCRIPT.read_text().splitlines()
              if re.match(r'FULL_GATES="[^"$]+"$', ln.strip())]
    assert len(owners) == 1, owners
    return owners[0][len("FULL_"):]


def test_THE_CENSUS_CALL_SITS_INSIDE_THE_GATE_LOOP():
    """**ASSERTED ON THE SOURCE, because the two arms above could both pass on a script
    that ran the census ONCE before the loop.** A census before the first gate and
    nothing after it is a point sample, which is what gx10-1's 15:16Z hand census was
    and the reason brief 161 exists. There is no AST for bash, so the assertion is on
    LINE NUMBERS: the call must fall between the `for g in` line and the gate's `make`
    line.

    **AND THE LOOP'S SHAPE IS PINNED, or this assertion could silently stop meaning
    anything** -- an absence check cannot tell "moved out of the loop" from "the loop was
    renamed" (CLAUDE.md, 2026-10-03: a `sed`-derived receipt whose substitutions matched
    nothing printed `stale refs: 0` and read as clean). So the `for g in` line, the
    `make "$g"` line and the closing `done` are each asserted to exist exactly once and
    in that order, and the gate list is pinned at its first two names rather than all of
    them, because 160 adds `test-overlay` to this loop and a pin on the full list would
    red that landing for no reason.
    """
    rows = _executable_numbered(SCRIPT.read_text())

    fors = [(n, ln) for n, ln in rows if re.match(r"\s*for g in ", ln)]
    assert len(fors) == 1, fors
    for_n, for_ln = fors[0]
    #: **THE GATE LIST MOVED OFF THIS LINE IN 193 AND THE PIN MOVED WITH IT.**
    #: The loop now iterates `$GATES`, because the list is the MODE's: LIGHT is
    #: `lint test`, FULL is the five. A pin on a literal list here would have to
    #: be deleted to let the mode exist, which is the worst way to resolve it --
    #: so it is re-pointed at the ASSIGNMENTS, which is where the literals now
    #: live, and the loop keeps a shape pin of its own. The property is
    #: unchanged: the census must sit inside a loop over a gate list that can
    #: still be read in this file.
    assert re.match(r"\s*for g in \$GATES; do\s*$", for_ln), for_ln
    assigns = [ln.strip() for _n, ln in rows if re.match(r'\s*GATES=', ln.strip())]
    #: THREE SINCE 421: the FULL list, the LIGHT narrowing, and the WINDOW
    #: phase's list, which is the replay arms alone and nothing else -- the one
    #: list that must NOT start `lint test`, because those run with the engine
    #: live in the engine-free phase.
    assert len(assigns) == 3, (
        "expected exactly three GATES assignments, the FULL list, the LIGHT "
        f"narrowing and the 421 window list: {assigns}")
    window = [a for a in assigns if a == 'GATES="test-replay"']
    assert len(window) == 1, assigns
    #: EVERY whole-run list starts `lint test` -- pinned at the first two names and
    #: not the whole list, for the reason the docstring gives: 160 added
    #: `test-overlay` to this loop and a pin on the full list would have redded
    #: that landing for no reason.
    for a in assigns:
        if a in window:
            continue
        got = re.search(r'GATES="([^"]+)"', _owned_gates(a))
        assert got, a
        assert got.group(1).split()[:2] == ["lint", "test"], a

    makes = [n for n, ln in rows if re.match(_GATE_MAKE + r'"\$g" ', ln)]
    assert len(makes) == 1, makes
    make_n = makes[0]

    #: **THE GATE LOOP'S `done` IS IDENTIFIED BY INDENTATION, NOT BY BEING THE ONLY
    #: ONE.** This clause used to assert `len(dones) == 1`, which is a claim about
    #: the whole file and not about this loop; it went red the moment a SECOND
    #: `for ... do ... done` was added elsewhere in the same function (the
    #: interpreter resolution for 160's collection census, 2026-10-13) even though
    #: the gate loop was untouched. The pin was right to fire and wrong in what it
    #: named: uniqueness was standing in for identity. The matching `done` of a
    #: `for` is the one at the SAME indentation, which is a structural fact about
    #: the block rather than a count over the file.
    indent = re.match(r"(\s*)for g in ", for_ln).group(1)
    dones = [n for n, ln in rows
             if ln.rstrip() == f"{indent}done" and n > make_n]
    assert len(dones) == 1, (
        "the gate loop's closing `done` is not identifiable at the `for g in` "
        f"line's own indentation ({len(indent)} space(s)) after the gate's `make` "
        f"at {make_n}: {dones}")
    assert for_n < make_n, (for_n, make_n)

    before = [n for n, ln in rows if re.search(r'census before "\$g"', ln)]
    assert len(before) == 1, (
        "the pre-gate census call is missing or duplicated -- the census is "
        f"implemented by nothing again: {before}")
    assert for_n < before[0] < make_n, (
        "the pre-gate census does not sit between the `for g in` line and the gate's "
        f"`make` line: for={for_n} census={before} make={make_n}")
    #: It VOIDS on the spot rather than accumulating into `$rcs`, which is the red path.
    assert re.search(r'census before "\$g"\s*\|\|\s*exit 97',
                     [ln for n, ln in rows if n == before[0]][0]), rows[0]

    after = [n for n, ln in rows if re.search(r'census after "\$g"', ln)]
    assert len(after) == 1, after
    assert make_n < after[0] < dones[0], (
        f"the end-of-gate census is not inside the loop after the gate: "
        f"make={make_n} census={after} done={dones[0]}")

    #: AND THE CALL REACHES THE TRACKED CENSUS BY THE DERIVED ROOT, never a typed path.
    tool = [ln for n, ln in rows if "box_census.sh" in ln]
    assert len(tool) == 1, tool
    assert '"$REPO/tools/box_census.sh"' in tool[0], tool[0]

    #: **EVERY GATE, COUNTED AGAINST THE SCRIPT'S OWN DENOMINATOR -- and this clause
    #: exists because the clauses above all passed on a script that had the hole.**
    #:
    #: 160 added `test-overlay` as a fifth gate INSIDE this loop but after `make "$g"`,
    #: in its own `if` block. A text merge of 160 and 161 is CLEAN and still leaves the
    #: fifth gate with no census immediately before it -- the loop's `census before
    #: "$g"` had fired before `make test`, seven minutes earlier. The pins above could
    #: not see it: they match the literal `"$g"` and assert it appears exactly once,
    #: which a five-gate script with four censuses satisfies perfectly.
    #:
    #: So the denominator is not a literal 5 and not the `for g in` list, which does
    #: not name the fifth gate. It is **the number of times the script increments its
    #: own `gate_count`** -- the same quantity the receipt prints as `over K gates`. A
    #: sixth gate added without a census makes this red by arithmetic, and a literal
    #: here would have to be remembered instead.
    counted = [n for n, ln in rows if re.search(r"gate_count=\$\(\( gate_count \+ 1 \)\)", ln)]
    gate_makes = [n for n, ln in rows
                  #: **WORDS BETWEEN THE TARGET AND THE REDIRECT ARE ALLOWED, because
                  #: 283 step 5 put one there**: the loop passes `REPLAY_GATE=0` under
                  #: LIGHT, a make VARIABLE OVERRIDE, so a pattern demanding ` >"$DIR/`
                  #: immediately after the target stopped matching the one line it
                  #: exists to count -- and this assertion is what caught it, which is
                  #: the pin doing its job. Widened to "target, any words, redirect"
                  #: rather than to the new literal: a pin that must be re-spelled for
                  #: every override is a pin somebody deletes.
                  if re.match(_GATE_MAKE + r'("\$g"|[a-z][a-z-]*)( [^>]\S*)* >"\$DIR/', ln)]
    assert len(gate_makes) == len(counted), (
        "a gate invocation does not increment `gate_count`, or vice versa, so the "
        f"receipt's `over K gates` and the gates run disagree: makes={gate_makes} "
        f"gate_count increments={counted}")
    assert len(gate_makes) >= 2, (
        f"only {len(gate_makes)} gate invocation(s) found -- this pin's own reader is "
        "blind; it must see the loop's `make \"$g\"` AND 160's `make test-overlay`")

    pre = [n for n, ln in rows
           if re.match(r"\s*census before \S+ \|\| exit 97\s*$", ln)]
    post = [n for n, ln in rows if re.match(r"\s*census after \S+\s*$", ln)]
    assert len(pre) == len(gate_makes), (
        f"{len(pre)} pre-gate census call(s) for {len(gate_makes)} gates: every gate "
        "needs one immediately before it, and the fifth gate is the one a clean merge "
        f"leaves out. census={pre} makes={gate_makes}")
    assert len(post) == len(gate_makes), (
        f"{len(post)} end-of-gate census call(s) for {len(gate_makes)} gates: "
        f"census={post} makes={gate_makes}")
    #: `strict=True` is not ceremony: the lengths are asserted equal above, so a
    #: silent truncation here would mean one of those assertions had stopped
    #: holding -- the pairing and the count must fail together or neither.
    for c, m in zip(pre, gate_makes, strict=True):
        assert c < m, (
            f"a pre-gate census at line {c} does not precede its gate at {m}")
    for m, a in zip(gate_makes, post, strict=True):
        assert m < a, (
            f"an end-of-gate census at line {a} does not follow its gate at {m}")


# ============ TASK 162 ITEM 2: THE MID-GATE CENSUS, THE ONLY POSITIVE CONTROL THERE IS
#
# **THE FAULT.** `census foreign=0` at ten boundaries was quoted as part of a receipt's
# green. It is not evidence. Both bracket calls fire strictly BETWEEN gates, so this
# receipt's own pytest is never alive at a census instant: `matched=0` and
# `own-cgroup=0` are STRUCTURALLY forced and `foreign = matched - own` is then forced to
# 0. A clean box and a totally broken matcher print the same ten lines -- and the
# matcher HAS been broken in exactly this invisible way: `tools/box_census.sh:35-44`
# records `python -m pytest` (the marker at argv[2]) as having been missed by every
# census on this box, found by a receipt going wrong and never by the census.
#
# **WHAT THESE ARMS ASSERT, AND THE ONE THING THEY CANNOT.** `own-cgroup >= 1` mid-gate
# is the assertion; `matched`, `foreign` and `unreadable` are readings beside it.
# `matched >= 1` is deliberately NOT asserted: it is satisfiable by another session's
# pytest while ours stays invisible, which is this same fault one level in.
#
# The VOID arm plants a census that answers nothing, and it has to: **in this harness
# the outer pytest driving these tests is ITSELF an own-cgroup candidate** (same cgroup,
# really alive, `python -m pytest` at the matcher's own blind-spot shape), so an arm
# that merely omits a spawn CANNOT read `own-cgroup=0` while the real matcher is
# running. Stated plainly rather than engineered around -- and the matcher's live `ps`
# path gets its own driven arm below, where a real forged-argv process IS load-bearing.

PY_EXE = __import__("sys").executable


def census_own_during(own_pid: int, *, during_extra: tuple[str, ...] = (),
                      once_extra: str = "") -> str:
    """A planted census: this receipt's own pytest at the MID-GATE reading, nothing at
    the brackets.

    `CENSUS_WHEN` is exported by `four_gates.sh`'s census around the tool call. The real
    `tools/box_census.sh` reads argv and `/proc` and NOTHING from its environment (
    asserted in `test_THE_REAL_MATCHER_READS_NOTHING_FROM_ITS_ENVIRONMENT`), so this
    cannot change what the tracked matcher does; it is what lets a stub answer the
    mid-gate reading differently from the bracket ones, which is what makes the churn
    and foreign-confirmation arms deterministic rather than races against the sampler.

    The forged argv is the `-m pytest` form on purpose: argv[2] is where the matcher was
    blind, so even a planted line names the shape that mattered.
    """
    lines = ["#!/usr/bin/env bash", 'if [ "${CENSUS_WHEN:-}" = during ]; then',
             f'  echo " {own_pid} 1 999 /usr/bin/python3 -m pytest tests/x.py"']
    for extra in during_extra:
        lines.append(f'  echo "{extra}"')
    if once_extra:
        #: ONCE, EVER: the first mid-gate reading only, so the second (confirming)
        #: reading does not see it. A call COUNTER would race the sampler.
        lines += ['  if [ ! -f "$CENSUS_ONCE" ]; then',
                  '    : > "$CENSUS_ONCE"',
                  f'    echo "{once_extra}"',
                  "  fi"]
    lines += ["fi", "exit 0"]
    return NL.join(lines) + NL


def _reaped_pid() -> int:
    """A pid that really existed and is really gone -- the UNREADABLE-cgroup population.

    `/bin/true` and not a pytest-shaped process: nothing here needs to be matched by
    anything, and a real `python -m pytest` is what every other census on this box is
    hunting."""
    proc = subprocess.Popen(["/bin/true"])
    assert proc.wait(timeout=10) == 0
    for _ in range(50):
        if not pathlib.Path(f"/proc/{proc.pid}").exists():
            return proc.pid
        time.sleep(0.05)
    raise AssertionError(f"pid {proc.pid} is still present; this arm has no subject")


def _kill_by_pid(pid: int) -> None:
    """BY PID, never by pattern, with a ceiling and a hard kill behind it."""
    import signal

    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    for _ in range(50):
        if not pathlib.Path(f"/proc/{pid}").exists():
            return
        time.sleep(0.1)
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _forged_pytest_dir(tmp_path):
    """A `pytest` package whose `__main__` only sleeps, on PYTHONPATH.

    **WHY FORGED AND NOT A REAL SUITE.** The matcher reads `/proc/<pid>/cmdline`, so
    what it sees is `python -m pytest <n>` either way -- the exact form
    `box_census.sh:35-44` records as the blind spot -- while this one collects nothing,
    writes no cache into the tree and dies on its own after a bounded sleep. The stamp
    file is the denominator: if the real pytest had resolved instead of this module, the
    stamp would be absent and every arm using it fails loudly rather than quietly
    measuring a different process.
    """
    d = tmp_path / "forged"
    (d / "pytest").mkdir(parents=True, exist_ok=True)
    (d / "pytest" / "__init__.py").write_text("")
    (d / "pytest" / "__main__.py").write_text(NL.join([
        "import os, sys, time",
        "open(os.environ['FORGED_STAMP'], 'w').write(str(os.getpid()))",
        "time.sleep(float(sys.argv[1]))",
    ]) + NL)
    return d


def test_THE_LIVE_ps_PATH_MATCHES_A_REAL_python_m_pytest_AND_NOT_ITS_OWN_PIPELINE(
        tmp_path):
    """**THE MATCHER'S LIVE PATH, DRIVEN -- `tests/test_box_census.py` cannot reach it.**

    That file feeds `--stdin`, which exercises the awk and never line `:157`
    (`ps -eo pid=,ppid=,etimes=,args= | _match`). So the two things asserted here have
    never been driven on this box: that a real process of the blind-spot shape
    (`python -m pytest` with the marker at argv[2]) is found through the live `ps`, and
    that the census does NOT match its own pipeline -- the `pgrep`-matches-itself
    negative control, which is the fault the whole-line grep was replaced for.

    The process is forged argv over a sleeping stub module, killed BY PID, with a
    bounded sleep behind the kill so a failed arm cannot leave it on the box.
    """
    forged = _forged_pytest_dir(tmp_path)
    stamp = tmp_path / "stamp"
    proc = subprocess.Popen(
        [PY_EXE, "-m", "pytest", "30"], cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(forged), "FORGED_STAMP": str(stamp)},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            if stamp.exists():
                break
            time.sleep(0.1)
        assert stamp.exists(), "the forged pytest module never ran; this arm has no subject"
        assert stamp.read_text().strip() == str(proc.pid), (stamp.read_text(), proc.pid)
        census = subprocess.run(["bash", str(REPO / "tools" / "box_census.sh")],
                                capture_output=True, text=True)
        assert census.returncode == 0, census.stderr
        rows = [ln for ln in census.stdout.splitlines() if ln.strip()]
        mine = [ln for ln in rows if ln.split()[0] == str(proc.pid)]
        assert len(mine) == 1, (
            "the live `ps` path did not match a real `python -m pytest`, which is the "
            f"form the matcher was once blind to: pid {proc.pid} not in {rows}")
        assert " -m pytest " in mine[0], mine[0]
        #: THE NEGATIVE CONTROL ON THE SAME READING: its own `ps`, its own `awk`, its
        #: own script. A census that counts itself is an instrument with no zero.
        for ln in rows:
            assert "box_census.sh" not in ln, ln
            assert not re.search(r"\bps -eo\b|\bawk\b", ln), ln
    finally:
        _kill_by_pid(proc.pid)
        proc.wait(timeout=10)


def test_THE_MID_GATE_CENSUS_VOIDS_WHEN_OUR_OWN_PYTEST_IS_NEVER_SEEN(tmp_path):
    """**THE ARM THAT IS RED ON THE PRE-FIX SCRIPT, and the whole of item 2.**

    A census that reports no candidate at any instant is a census that cannot see this
    receipt's own pytest -- a blind matcher -- and on the pre-fix script the receipt ran
    to `sum-of-exits 0` and read as green anyway, with ten structurally-forced zeros on
    its face. Now it is a VOID: exit 97, no verdict line, and the reason named.

    97 AND NOT 1: a void says the MEASUREMENT is worthless, not that the tree failed.
    """
    planted = _plant_census_repo(tmp_path, CENSUS_CLEAN)
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(tmp_path / "calls-void"),
           "MIDGATE_SLEEP": "0", "MIDGATE_TRIES": "2"}
    out = tmp_path / "midvoid"
    got = subprocess.run(["bash", str(planted), str(out)], capture_output=True,
                         text=True, cwd=tmp_path, env=env)
    assert got.returncode == 97, (
        f"a receipt whose own pytest was never seen mid-gate exited "
        f"{got.returncode}, not 97{NL}{got.stdout}{got.stderr}")
    text = (out / "receipt.txt").read_text()
    assert "VOID: the mid-gate census NEVER SAW THIS RECEIPT'S OWN PYTEST" in text, text
    assert re.search(r"^census during test: foreign=0 matched=0 own-cgroup=0 "
                     r"ps-lines=\d+ unreadable=0$", text, re.M), text
    assert "MIDGATE PASS" not in text, text
    assert "RECEIPT end " not in text, "the receipt reached its verdict after a VOID"
    assert "sum-of-exits" not in text, text
    #: THE GATES BEFORE IT RAN AND ARE ON THE FACE; nothing after it did.
    assert text.count("GATE ") == 2, text
    assert "GATE lint exit 0" in text and "GATE test exit 0" in text, text
    #: AND THE VOID IS THE SAMPLER'S OWN EXIT, not the presence of a line.
    assert "exit 97 (mid-gate census during test, sampler exit 1" in text, text


#: ---- WHAT THE CENSUS COUNTS AS FOREIGN, MEASURED (brief 350) -------------------------
#: `census()` counts a matched process as OWN when its `/proc/<pid>/cgroup` equals the
#: receipt's own and FOREIGN otherwise, box-wide, on purpose: a receipt is only readable
#: on a box with no other pytest tree. The nightly's red on this arm (2026-10-23, -24,
#: -25 twice, -30 twice) was that rule WORKING: the arm drove the tracked script with
#: the real census, so its verdict was a function of every other session on the box. On
#: 2026-10-30 a worker's `tools/push_gate.sh --land` ran the full suite in its terminal
#: scope (basetemp `pytest-1140`) while the nightly ran `make test` (`pytest-1139`), and
#: BOTH failed this arm at exit 97 -- each census saw the other's pytest. Inside a
#: `Type=oneshot` unit the suite running the arm reads `own-cgroup=1`; the census never
#: counted its own suite as foreign. A census that saw a foreign tree and VOIDed was
#: right; an ARM whose verdict depended on it was the defect.
#:
#: So the receipt-level arms below keep the REAL matcher on the REAL process table and
#: scope what reaches the receipt BY PID: the receipt runs in a session of its own
#: (`start_new_session`), and the stub at the derived census path passes through only
#: rows whose session id is that session -- the receipt, its gates and anything they
#: spawned, orphans included, since a reparented process keeps its session -- plus any
#: pid an arm names in `CENSUS_ALSO` (a process it planted and owns by unit name).
#: Never by pattern. The production census is unchanged and still box-wide.
def _census_scoped_to_this_receipt() -> str:
    real = REPO / "tools" / "box_census.sh"
    return NL.join([
        "#!/usr/bin/env bash",
        "# THE REAL MATCHER, scoped by pid to this receipt's session (brief 350).",
        "sid_of() {",
        '  local s; s=$(cat "/proc/$1/stat" 2>/dev/null) || return 1',
        '  test -n "$s" || return 1',
        '  s="${s##*) }"; set -- $s; echo "$4"',
        "}",
        "mine=$(sid_of $$)",
        "also=\" $(cat \"${CENSUS_ALSO:-/dev/null}\" 2>/dev/null | tr '\\n' ' ') \"",
        "while IFS= read -r line; do",
        '  rest="$line"',
        '  case "${rest%% *}" in [0-9]*:*) rest="${rest#* }" ;; esac',
        '  read -r pid _ <<<"$rest"',
        '  case "$also" in *" $pid "*) echo "$line"; continue ;; esac',
        '  [ -n "$mine" ] && [ "$(sid_of "$pid")" = "$mine" ] && echo "$line"',
        f'done < <(bash "{real}" "$@")',
        "exit 0",
    ]) + NL


def _midgate_receipt(tmp_path, *, also=()):
    """The receipt with a gate that really has a pytest of its own alive mid-gate.

    The stub `make` spawns the forged `python -m pytest` and then BLOCKS until the
    sampler has written its verdict, so the gate and the control really overlap. Returns
    `(got, receipt text, forged pid)`; every assertion on it carries the receipt, because
    the census NAMES what it counted (`CENSUS-PROC pid= ppid= cgroup= argv[0..2]=`) and
    an arm whose failure printed only stdout threw those names away -- which is why five
    nightly reds were read as unexplained.
    """
    planted = _plant_census_repo(tmp_path, _census_scoped_to_this_receipt())
    env = _stub_make(tmp_path)
    forged = _forged_pytest_dir(tmp_path)
    stamp = tmp_path / "stamp"
    pidfile = tmp_path / "forged.pid"
    out = tmp_path / "midpass"
    (tmp_path / "bin" / "make").write_text(NL.join([
        "#!/usr/bin/env bash",
        "echo '1 passed in 0.01s'",
        'if [ "$1" = "test" ]; then',
        f'  PYTHONPATH="{forged}" FORGED_STAMP="{stamp}" "{PY_EXE}" -m pytest 30 &',
        f'  echo $! > "{pidfile}"',
        #: A CEILING, so a gate cannot hang on a control that never fires.
        f'  for _ in $(seq 1 100); do [ -s "{out}/midgate-census.txt" ] && break; '
        "sleep 0.1; done",
        "fi",
        "exit 0",
    ]) + NL)
    if also:
        (tmp_path / "also.pids").write_text(NL.join(str(p) for p in also) + NL)
        env["CENSUS_ALSO"] = str(tmp_path / "also.pids")
    try:
        got = subprocess.run(["bash", str(planted), str(out)], capture_output=True,
                             text=True, cwd=tmp_path, env=env, start_new_session=True)
        text = (out / "receipt.txt").read_text()
    finally:
        if pidfile.exists():
            _kill_by_pid(int(pidfile.read_text().strip()))
    forged_pid = int(stamp.read_text().strip()) if stamp.exists() else None
    if forged_pid is not None:
        assert int(pidfile.read_text().strip()) == forged_pid, (
            "the pid the gate spawned is not the process that ran the forged module")
    return got, text, forged_pid


def test_THE_MID_GATE_CENSUS_PASSES_WITH_A_REAL_PYTEST_ALIVE_DURING_THE_GATE(tmp_path):
    """The receipt-level positive arm: a gate that really has a pytest-shaped process of
    its own alive while the sampler reads, found by the REAL tracked matcher in the real
    process table.

    **AND NOW IT PROVES THE THING IT USED TO DISCLAIM.** Before 350 `own-cgroup >= 1`
    was also satisfied by the outer pytest running this file, in the same cgroup. Scoped
    to the receipt's own session, the outer pytest is out of scope, so `own-cgroup=1`
    is the forged gate pytest and nothing else, and the one OWN row names its pid.
    """
    got, text, forged_pid = _midgate_receipt(tmp_path)
    assert got.returncode == 0, f"exit {got.returncode}{NL}{text}"
    assert forged_pid is not None, "the forged pytest never ran, so no such process existed"
    during = [ln for ln in text.splitlines() if ln.startswith("census during test:")]
    assert len(during) == 1, text
    assert " own-cgroup=1 " in during[0] and " foreign=0 " in during[0], text
    rows = [ln for ln in text.splitlines() if "MIDGATE-OWN" in ln]
    assert len(rows) == 1 and f"pid={forged_pid} " in rows[0], text
    assert "-m pytest" in rows[0], rows[0]
    assert "MIDGATE PASS test: own-cgroup=1" in text, text
    assert "VOID" not in text, text
    assert "sum-of-exits 0" in text, text


def test_350_THE_MID_GATE_ARM_IS_GREEN_WITH_ANOTHER_SESSIONS_PYTEST_ON_THE_BOX(tmp_path):
    """**THE NIGHTLY'S RED, REPRODUCED AND CURED** (brief 350).

    A real `python -m pytest` alive in ANOTHER cgroup -- a transient unit, the shape of
    a worker's push-gate suite beside the nightly on 2026-10-30. On the pre-350 arm the
    receipt VOIDed at 97 with `census before lint: foreign=1`, naming this unit's pid.
    Now the arm's verdict is about its own receipt, and the foreign pid is not in it.
    """
    unit, pid = _a_foreign_pytest(tmp_path)
    try:
        got, text, forged_pid = _midgate_receipt(tmp_path)
    finally:
        _stop_unit(unit)
    assert got.returncode == 0, f"exit {got.returncode}{NL}{text}"
    assert f"pid={pid} " not in text, text
    assert "MIDGATE PASS test: own-cgroup=1" in text, text
    assert "VOID" not in text, text


def test_350_A_FOREIGN_PYTEST_IN_SCOPE_STILL_VOIDS_AND_IS_NAMED(tmp_path):
    """**THE SCOPE DID NOT BLIND THE CENSUS.** The same transient-unit pytest, named to
    the scoped census by pid: it is in a different cgroup, so it is FOREIGN, the
    receipt VOIDs at 97 before the first gate and the void names it -- pid, cgroup
    (the unit) and entry point. Own, foreign and unreadable stay three buckets; only
    which box processes an ARM answers for has changed.
    """
    unit, pid = _a_foreign_pytest(tmp_path)
    try:
        got, text, _ = _midgate_receipt(tmp_path, also=(pid,))
    finally:
        _stop_unit(unit)
    assert got.returncode == 97, f"exit {got.returncode}{NL}{text}"
    assert "VOID: census found 1 other pytest trees before lint" in text, text
    named = [ln for ln in text.splitlines() if f"CENSUS-PROC pid={pid} " in ln]
    assert len(named) == 1, text
    assert f"{unit}.service" in named[0] and "-m pytest" in named[0], named[0]
    assert "GATE " not in text, text


def test_AN_UNREADABLE_CGROUP_MID_GATE_IS_ITS_OWN_BUCKET_AND_DOES_NOT_VOID(tmp_path):
    """**THE FLAKE THAT WOULD HAVE TRAINED US TO RE-RUN RECEIPTS.**

    At `:279` an empty cgroup read falls through to `foreign`, which is right for a
    bracket that only records and wrong for a mid-gate census that VOIDS: a candidate
    that exits between the tool listing it and the `tr` reading its cgroup is not a
    competing tree, and mid-gate -- inside a running pytest -- that churn is the normal
    condition (measured on this box: 2 candidates at one instant, 0 across five runs
    seconds later). The empty read IS the discriminator, so it gets its own bucket,
    printed on every reading, and never voids.

    No age filter is used: `etimes` is AGE, not lifetime, so a floor on it would discard
    a competing tree during its first seconds, which is the overlap that matters most.
    """
    gone = _reaped_pid()
    planted = _plant_census_repo(tmp_path, census_own_during(
        os.getpid(), during_extra=(f" {gone} 1 1 /usr/bin/python3 -m pytest gone.py",)))
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(tmp_path / "calls-churn"),
           "MIDGATE_SLEEP": "0"}
    out = tmp_path / "churn"
    got = subprocess.run(["bash", str(planted), str(out)], capture_output=True,
                         text=True, cwd=tmp_path, env=env)
    text = (out / "receipt.txt").read_text()
    assert got.returncode == 0, (
        f"a pid that had already exited voided the receipt: {got.returncode}{NL}{text}")
    assert re.search(r"^census during test: foreign=1 matched=2 own-cgroup=1 "
                     r"ps-lines=\d+ unreadable=1$", text, re.M), text
    assert "MIDGATE PASS test: own-cgroup=1" in text, text
    assert "VOID" not in text, text
    assert "sum-of-exits 0" in text, text


def test_A_FOREIGN_TREE_ALIVE_DURING_A_GATE_VOIDS_AT_97(tmp_path):
    """The hazard the brackets explicitly cannot see: `:296-302` names its own residue --
    "a tree that appears AND finishes inside a gate's run is seen by neither bracket".
    This is the first instrument that can, so it enforces. The 2026-10-02 crossing was
    exactly this: an agent's short `tests/rules/` runs overlapping a receipt's child.

    The planted foreign candidate is pid 1 -- really alive, really in a different and
    READABLE cgroup (`0::/init.scope`), so the own/foreign decision is taken on a live
    `/proc` read, and it is reported at both readings so the confirmation holds.
    """
    planted = _plant_census_repo(tmp_path, census_own_during(
        os.getpid(), during_extra=(" 1 0 999999 /usr/bin/pytest tests/x.py -q NOTPRINTED",)))
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(tmp_path / "calls-foreign"),
           "MIDGATE_SLEEP": "0", "MIDGATE_CONFIRM_SLEEP": "0"}
    out = tmp_path / "foreign"
    got = subprocess.run(["bash", str(planted), str(out)], capture_output=True,
                         text=True, cwd=tmp_path, env=env)
    text = (out / "receipt.txt").read_text()
    assert got.returncode == 97, (f"exit {got.returncode}{NL}{text}")
    want = ("VOID: a FOREIGN pytest tree was alive DURING test, "
            "confirmed in two readings")
    assert want in text, text
    assert "|0::/init.scope" in text, text
    assert "CENSUS-PROC pid=1 " in text, text
    assert "argv[0..2]=/usr/bin/pytest tests/x.py -q" in text, text
    assert "NOTPRINTED" not in text, "argv beyond [0..2] reached a published record"
    assert "RECEIPT end " not in text, text
    assert "exit 97 (mid-gate census during test, sampler exit 2" in text, text


def test_A_FOREIGN_CANDIDATE_IN_ONE_READING_ONLY_IS_NOT_A_VOID(tmp_path):
    """**THE VOID IS A TWO-READING FACT, matched on pid AND cgroup string.**

    pids are reused -- a receipt runs 48 minutes with pytest forking throughout -- so a
    single sample cannot tell a competing tree from a pid recycled between the tool's
    listing and the cgroup read. Here the foreign candidate is reported at the FIRST
    mid-gate reading only: the receipt records it, says it was not confirmed, and runs
    to its verdict. Residue, stated: a foreign tree alive for under one second is missed.
    """
    planted = _plant_census_repo(tmp_path, census_own_during(
        os.getpid(), once_extra=" 1 0 999999 /usr/bin/pytest tests/x.py -q"))
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(tmp_path / "calls-once"),
           "CENSUS_ONCE": str(tmp_path / "foreign-once"),
           "MIDGATE_SLEEP": "0", "MIDGATE_CONFIRM_SLEEP": "0"}
    out = tmp_path / "once"
    got = subprocess.run(["bash", str(planted), str(out)], capture_output=True,
                         text=True, cwd=tmp_path, env=env)
    text = (out / "receipt.txt").read_text()
    assert got.returncode == 0, (f"exit {got.returncode}{NL}{text}")
    assert "NOT confirmed in the second" in text, text
    assert "VOID" not in text, text
    assert "MIDGATE PASS test: own-cgroup=1" in text, text
    assert "sum-of-exits 0" in text, text


def test_THE_MID_GATE_SAMPLER_BRACKETS_THE_GATE_AND_CANNOT_BE_SWITCHED_OFF():
    """**ASSERTED ON THE SOURCE, because every arm above could pass on a script that
    sampled the wrong gate or let an environment variable turn the control off.**

    The gate list, the `make "$g"` line and the `done` are pinned by
    `test_THE_CENSUS_CALL_SITS_INSIDE_THE_GATE_LOOP`; this pins the sampler against the
    same landmarks and pins the two things an arm cannot see: that the sampled gate is a
    LITERAL (not `${MIDGATE_GATE:-test}`, which would be a documented way to run a
    receipt with no control -- the hole `box_census.sh` sat in for ten days), and that
    the assertion is on `own-cgroup` and never on `matched`.
    """
    rows = _executable_numbered(SCRIPT.read_text())
    for_n = [n for n, ln in rows if re.match(r"\s*for g in ", ln)][0]
    make_n = [n for n, ln in rows if re.match(_GATE_MAKE + r'"\$g" ', ln)][0]
    indent = re.match(r"(\s*)for g in ", [ln for n, ln in rows if n == for_n][0]).group(1)
    done_n = [n for n, ln in rows if ln.rstrip() == f"{indent}done" and n > make_n][0]

    start = [n for n, ln in rows if re.match(r'\s*midgate_start "\$g"\s*$', ln)]
    assert len(start) == 1, ("the mid-gate sampler is missing or duplicated -- the "
                             f"positive control is implemented by nothing: {start}")
    assert for_n < start[0] < make_n, (
        f"the sampler does not start between the loop head and the gate: {start} "
        f"for={for_n} make={make_n}")
    fin = [n for n, ln in rows if re.match(r'\s*midgate_finish "\$g" \|\| exit 97\s*$', ln)]
    assert len(fin) == 1, (
        f"the sampler's verdict is not collected, or does not VOID on the spot: {fin}")
    assert make_n < fin[0] < done_n, (make_n, fin, done_n)

    #: THE SAMPLED GATE IS A LITERAL, and it is one of the gates the loop runs.
    gate_lines = [ln for n, ln in rows if re.match(r"\s*MIDGATE_GATE=", ln)]
    assert len(gate_lines) == 1, gate_lines
    assert re.match(r"MIDGATE_GATE=[a-z][a-z-]*$", gate_lines[0]), (
        "the sampled gate is parameterised by the environment, which is a way to run a "
        f"receipt with the control switched off: {gate_lines[0]}")
    sampled = gate_lines[0].split("=", 1)[1]
    #: **THE SAMPLED GATE MUST BE IN EVERY MODE'S LIST, which is a stronger claim
    #: than the old one and the reason this assertion changed rather than went.**
    #: It used to look for the gate's name on the `for` line; 193 moved the list
    #: into `$GATES`. If a mode's list ever omitted the sampled gate -- a LIGHT
    #: mode of `lint` alone, say -- the sampler would never run, every census in
    #: that receipt would be unverified, and NOTHING would say so: the receipt
    #: would print its bracket zeros and reach a verdict. So each assignment is
    #: checked, not just the one the default mode happens to use.
    assigns = [ln.strip() for _n, ln in rows if re.match(r'\s*GATES=', ln.strip())]
    assert assigns, "no GATES assignment: the gate list cannot be read"
    #: 421: THE WINDOW LIST IS THE ONE EXCEPTION, AND IT SAYS SO IN ITS RECEIPT.
    #: It has no `test` gate by design (the engine-free phase ran it), so the
    #: control is that phase's receipt and the window receipt carries a line
    #: saying the sampler did not run -- never silence.
    assert any("midgate: NOT SAMPLED in the window phase" in ln for _n, ln in rows), (
        "the window phase runs no sampled gate and its receipt no longer says so")
    for a in assigns:
        if a == 'GATES="test-replay"':
            continue
        got = re.search(r'GATES="([^"]+)"', _owned_gates(a))
        assert got, a
        assert sampled in got.group(1).split(), (
            f"MIDGATE_GATE={sampled} is not in {a} -- that mode would run its "
            f"gates with no mid-gate sampler and every census in the receipt "
            f"would be unverified, silently")

    #: THE ASSERTION IS `own-cgroup`, NEVER `matched`: a count over the whole box is
    #: satisfiable by the wrong population.
    asserts = [ln for n, ln in rows if "CENSUS_OWN" in ln and "-ge 1" in ln]
    assert len(asserts) == 1, asserts
    assert not [ln for n, ln in rows if "CENSUS_MATCHED" in ln and "-ge" in ln], (
        "`matched` is being asserted as well, which hides the point: it counts every "
        "pytest-shaped process on the BOX, so another session's tree satisfies it")


def test_THE_REAL_MATCHER_READS_NOTHING_FROM_ITS_ENVIRONMENT():
    """`CENSUS_WHEN` is exported around the tool call so a planted stub can answer the
    mid-gate reading differently from the brackets. That is only safe while the TRACKED
    matcher ignores its environment entirely -- otherwise the test handle would be a
    behaviour switch inside the instrument. Asserted over the source, with its own
    denominator: the file must be non-trivial, or an empty read passes this."""
    text = (REPO / "tools" / "box_census.sh").read_text()
    assert len(text.splitlines()) > 100, "box_census.sh did not read as expected"
    assert "CENSUS_WHEN" not in text
    for env_read in ("$CENSUS", "getenv", "${CENSUS"):
        assert env_read not in text, env_read


# ===========================================================================
# TASK 180: THE RECEIPT CONSULTS THE BRAIN'S JOB GRID BEFORE IT TAKES AN OUTAGE
# ===========================================================================
#
# `tools/job_grid.py` has its own suite (`tests/test_job_grid.py`) driving the
# fires against the record. These arms are about the RECEIPT: that a clash
# stops it before a single gate runs, that a declared outage is what turns a
# clash into a refusal, that a force carries its reason into the header, and
# that every one of those lines lands in `receipt.txt` where a later reader
# can see WHY a receipt ran when it did.


def _plant_grid(root):
    """The real `job_grid.py` and the real `jobs.yaml`, byte-identical, inside
    a planted repo -- so these arms drive the real reader and not a paraphrase.
    """
    (root / "tools" / "job_grid.py").write_text((REPO / "tools" / "job_grid.py").read_text())
    yaml_rel = pathlib.Path("brain/src/brain/scheduler/jobs.yaml")
    (root / yaml_rel).parent.mkdir(parents=True, exist_ok=True)
    (root / yaml_rel).write_text((REPO / yaml_rel).read_text())
    return root


#: 21:30Z on 2026-10-14: the briefing fires at 22:17Z and its summary can be in
#: flight to 22:25Z, inside a 70-minute window. A PINNED INSTANT, because a
#: receipt test that read the wall clock would pass or fail by the hour it ran
#: at -- the `date.today()` trap this repo has paid for twice.
CLASH_AT = "2026-10-14T21:30:00Z"
#: 20:45Z the same day: the same window clears the same fire by 7 minutes.
CLEAR_AT = "2026-10-14T20:45:00Z"


def test_THE_GRID_DOES_NOT_HOLD_AND_THE_GATES_RUN(tmp_path):
    """**RYAN-DECISIONS 77, 2026-10-15: the grid PRINTS and never HOLDS.**

    This arm used to be `test_THE_GRID_REFUSES_AND_NO_GATE_RUNS` and asserted
    exit 95 with no `GATE ` line. Ryan closed the question unprompted ("Why
    are we waiting for clean windows? I've said over and over again times that
    taking down the robot or making it offline is not a concern?"), so the
    clash is a line in the record and the receipt proceeds.

    **THIS TEST'S OWN SAFETY WAS THE BEHAVIOUR IT TESTED**, which is why 189
    cost a crossing. It ran the REAL script against the REAL repo with no
    stubbed `make`, and what stopped it reaching `make test` was the exit 95 it
    asserted. The moment the hold came out, the first run of this file
    launched the whole suite from inside the suite -- the 2026-10-14 crossing
    again, by a route the rule written after it did not cover, because the arm
    was not driving a success path when it was written. It now plants a repo
    and stubs `make`, like every other arm that can reach a gate.
    """
    planted = _plant_census_repo(tmp_path, census_own_during(os.getpid()))
    _plant_grid(planted.parent.parent)
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(tmp_path / "calls-noholD")}
    out = tmp_path / "proceeded"
    got = subprocess.run(
        ["bash", str(planted), "--window-minutes", "70", "--engine-outage", "tier-a",
         "--grid-at", CLASH_AT, str(out)],
        capture_output=True, text=True, cwd=tmp_path, env=env)
    assert got.returncode == 0, got.stdout + got.stderr
    text = (out / "receipt.txt").read_text()
    #: THE CLASH IS STILL READ AND STILL NAMED -- the grid's value was never
    #: the hold, it is the only thing that can say what a window cost.
    assert "briefing_fetch fires at 2026-10-14T22:17:00Z" in text, text
    assert "grid: verdict PROCEEDING" in text, text
    assert "THE WINDOW KILLS: briefing_fetch" in text, text
    assert "recovers at its next fire 2026-10-15T01:17:00Z" in text, text
    #: AND THE GATES RAN, which is the whole of what changed.
    assert "RECEIPT refused " not in text, text
    #: `grid exit 95` IS STILL IN THE HEADER and must be: `job_grid.py` keeps
    #: its 95 because that is the TOOL reporting a clash, and the record wants
    #: it. What 189 removed is the RECEIPT acting on it. Asserting the string
    #: absent would have pinned the wrong half -- it was the first thing this
    #: arm got wrong.
    assert "grid exit 95" in text, text
    #: THE WHOLE GRID READ SURVIVES, including the line that used to be the
    #: hold's justification. Kept from the arm this replaced, because the
    #: ruling removed an action and not a measurement.
    assert "earliest clean start 2026-10-14T22:25:00Z" in text, text
    #: EACH GATE BY NAME, not `text.count("GATE ")`, which read 6 against my
    #: 5 -- a substring count over a header that says "GATE" somewhere else
    #: too. The file's older arm already used this form and I typed a weaker
    #: one beside it.
    for gate in ("lint", "test", "test-overlay", "test-clock-span"):
        assert text.count(f"GATE {gate} exit ") == 1, (gate, text)
    assert "sum-of-exits 0" in text


def test_NO_ARM_IN_THIS_FILE_CAN_REACH_THE_REAL_GATES():
    """**THE STRUCTURAL GUARD, because the crossing above was not caught by a
    rule, it was caught by a 100-second test run.**

    Every `subprocess.run` in this file that hands the receipt script an OUTPUT
    DIRECTORY must pass `env=`, which is how `_stub_make` reaches it. An arm
    that does not is one behaviour change away from launching the real suite,
    and the reading modes (`--nvrm-*`, `-n`, `--help`) take no directory and so
    cannot.

    A denominator is printed, because a guard that finds nothing and a guard
    pointed at nothing print the same empty list.
    """
    src = pathlib.Path(__file__).read_text()
    calls = re.findall(r"subprocess\.run\(\s*\[(.*?)\][^)]*?\)", src, re.S)
    assert len(calls) >= 15, (
        f"only {len(calls)} subprocess.run calls found -- the regex missed some")
    directory_arms, unguarded = 0, []
    for whole in re.finditer(r"subprocess\.run\(\s*\[(?P<argv>.*?)\](?P<rest>.*?)\)\n", src, re.S):
        argv, rest = whole.group("argv"), whole.group("rest")
        if "SCRIPT" not in argv and "planted" not in argv:
            continue
        if "str(out)" not in argv:           # a reading mode: no directory, no gates
            continue
        directory_arms += 1
        if "env=" not in rest:
            unguarded.append(argv.strip().replace("\n", " ")[:90])
    assert directory_arms >= 8, f"only {directory_arms} directory arms seen; the matcher is blind"
    assert unguarded == [], (
        f"{len(unguarded)} of {directory_arms} directory arms pass no env=, "
        f"so they run the REAL make: "
        + "; ".join(unguarded)
    )


def test_THE_WINDOW_IS_THE_CALLERS_CEILING_end_to_end(tmp_path):
    """Brief 180 step 3, through the script: one instant, two ceilings, two
    outcomes. A 20-minute receipt at 21:30Z clears the 22:17Z fire; a
    70-minute one does not."""
    #: THE SHORT ARM RUNS THE GATES, so it runs them in a PLANTED repo with
    #: `make` stubbed. The first draft pointed it at the real script in the
    #: real tree, and a CLEAR verdict there is a real 48-minute receipt: it
    #: launched `uv run pytest -m "not replay"` twice from inside the suite
    #: before it was killed by pid. A test that can start the thing it is
    #: testing is the 2026-10-02 crossing with the actor reversed.
    planted = _plant_census_repo(tmp_path, census_own_during(os.getpid()))
    _plant_grid(planted.parent.parent)
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(tmp_path / "calls-ceiling")}
    short = subprocess.run(
        ["bash", str(planted), "--window-minutes", "20", "--engine-outage", "tier-a",
         "--grid-at", CLASH_AT, str(tmp_path / "short")],
        capture_output=True, text=True, cwd=tmp_path, env=env)
    assert short.returncode == 0, short.stdout + short.stderr
    text = (tmp_path / "short" / "receipt.txt").read_text()
    assert "RECEIPT refused" not in text
    assert "grid: verdict CLEAR" in text, text

    long_ = subprocess.run(
        ["bash", str(planted), "--window-minutes", "70", "--engine-outage", "tier-a",
         "--grid-at", CLASH_AT, str(tmp_path / "long")],
        capture_output=True, text=True, cwd=tmp_path, env=env)
    #: THE CEILING STILL CHANGES THE VERDICT, which is what this arm is for
    #: (brief 180 step 3: one instant, two ceilings, two outcomes). What it no
    #: longer changes is whether the receipt RUNS -- both exit 0 since 189, and
    #: the difference is CLEAR against PROCEEDING-and-naming-the-cost. An arm
    #: that had kept asserting the exit would have been asserting the hold.
    assert long_.returncode == 0, long_.stdout + long_.stderr
    long_text = (tmp_path / "long" / "receipt.txt").read_text()
    assert "grid: verdict PROCEEDING" in long_text, long_text
    assert "THE WINDOW KILLS: briefing_fetch" in long_text, long_text


def test_A_CLASH_WITH_NO_DECLARED_OUTAGE_IS_NOTED_AND_NEVER_REFUSED(tmp_path):
    """gx10-2's receipt stops nothing the grid's jobs need, so the fire it
    names is not its casualty. The read is still printed -- a receipt that
    silently skipped the grid and one that read it and had nothing to refuse
    for must not look the same."""
    planted = _plant_census_repo(tmp_path, census_own_during(os.getpid()))
    _plant_grid(planted.parent.parent)
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(tmp_path / "calls-noted")}
    out = tmp_path / "noted"
    got = subprocess.run(
        ["bash", str(planted), "--window-minutes", "70", "--grid-at", CLASH_AT, str(out)],
        capture_output=True, text=True, cwd=tmp_path, env=env)
    assert got.returncode == 0, got.stdout + got.stderr
    text = (out / "receipt.txt").read_text()
    assert "grid: verdict NOTED" in text, text
    assert "no engine outage declared" in text
    assert "briefing_fetch fires at 2026-10-14T22:17:00Z" in text
    assert "RECEIPT refused" not in text
    assert "sum-of-exits 0" in text


def test_FORCE_WINDOW_IS_ACCEPTED_AND_IGNORED_AND_SAYS_SO(tmp_path):
    """**The flag outlived the thing it forced** (RYAN-DECISIONS 77, 189).

    It overrode the exit-95 hold; the hold is gone. It is accepted so a caller
    mid-window is not broken for no gain, and it PRINTS that it is ignored,
    because silently accepting it would let an operator believe they had
    overridden something -- which is the `_flag` denylist fault in an argument
    parser. gx10-1 passed it on `gates188` at 18:25Z with Ryan's standing word
    as the reason, four hours after 187 made the hold stronger; that is the
    shape that stops being needed."""
    planted = _plant_census_repo(tmp_path, census_own_during(os.getpid()))
    _plant_grid(planted.parent.parent)
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(tmp_path / "calls-forced")}
    out = tmp_path / "forced"
    got = subprocess.run(
        ["bash", str(planted), "--window-minutes", "70", "--engine-outage", "tier-a",
         "--force-window", "announced outage: the engine is down anyway",
         "--grid-at", CLASH_AT, str(out)],
        capture_output=True, text=True, cwd=tmp_path, env=env)
    assert got.returncode == 0, got.stdout + got.stderr
    text = (out / "receipt.txt").read_text()
    note = "--force-window is accepted and IGNORED since RYAN-DECISIONS 77"
    assert note in got.stdout, got.stdout
    assert "grid: verdict PROCEEDING" in text, text
    assert "FORCED by the caller" not in text, text
    assert "sum-of-exits 0" in text


def test_A_CLEAR_WINDOW_SAYS_CLEAR_AND_RUNS(tmp_path):
    planted = _plant_census_repo(tmp_path, census_own_during(os.getpid()))
    _plant_grid(planted.parent.parent)
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(tmp_path / "calls-clear")}
    out = tmp_path / "clear"
    got = subprocess.run(
        ["bash", str(planted), "--window-minutes", "70", "--engine-outage", "tier-a",
         "--grid-at", CLEAR_AT, str(out)],
        capture_output=True, text=True, cwd=tmp_path, env=env)
    assert got.returncode == 0, got.stdout + got.stderr
    text = (out / "receipt.txt").read_text()
    #: TASK 234 CHANGED THIS LINE ON PURPOSE: the declaration is now followed
    #: by what `docker inspect` actually saw, because four FULL receipts printed
    #: a declared outage over a running container. Asserted as two parts rather
    #: than relaxed to a substring, so the verdict and the verification are both
    #: still pinned.
    assert "grid: verdict CLEAR (declared outage: tier-a;" in text, text
    assert "UNREADABLE" in text or "verified stopped" in text, text
    assert "grid: CLEAR" in text
    assert "sum-of-exits 0" in text


def test_A_CALLER_SUPPLIED_STAMP_IS_LABELLED_AS_ONE(tmp_path):
    """The `--nvrm-window <until>` lesson: a reading taken as of a time
    nobody chose is a wrong window wearing a right one's face, so the header
    says the clock was not this box's."""
    #: PLANTED AND STUBBED, for the reason in
    #: `test_THE_GRID_DOES_NOT_HOLD_AND_THE_GATES_RUN`: before 189 this arm was
    #: safe only because the grid refused before gate 1, and it never asserted
    #: the refusal, so it was relying on behaviour it did not even mention.
    planted = _plant_census_repo(tmp_path, census_own_during(os.getpid()))
    _plant_grid(planted.parent.parent)
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(tmp_path / "calls-stamped")}
    out = tmp_path / "stamped"
    subprocess.run(
        ["bash", str(planted), "--window-minutes", "70", "--engine-outage", "tier-a",
         "--grid-at", CLASH_AT, str(out)],
        capture_output=True, text=True, cwd=tmp_path, env=env)
    text = (out / "receipt.txt").read_text()
    assert f"grid: read as of {CLASH_AT} -- A CALLER-SUPPLIED STAMP, NOT THIS BOX'S CLOCK" in text


def test_A_RECEIPT_WITH_NO_CEILING_SAYS_SO_RATHER_THAN_CLAIMING_CLEAR(tmp_path):
    """The old call shape still runs -- and the header records that it made no
    claim. `grid: NOT CONSULTED` and `grid: CLEAR` must never be confusable:
    a blind instrument that reports the quiet answer is this file's subject."""
    planted = _plant_census_repo(tmp_path, census_own_during(os.getpid()))
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(tmp_path / "calls-noceiling")}
    out = tmp_path / "noceiling"
    got = subprocess.run(["bash", str(planted), str(out)], capture_output=True,
                         text=True, cwd=tmp_path, env=env)
    assert got.returncode == 0, got.stdout + got.stderr
    text = (out / "receipt.txt").read_text()
    assert "grid: NOT CONSULTED" in text, text
    assert "grid: CLEAR" not in text
    assert "grid: verdict" not in text


def test_AN_UNREADABLE_GRID_IS_NOT_AN_EMPTY_ONE_in_the_verdict(tmp_path):
    """A planted repo with NO `jobs.yaml`: the reader cannot answer, so the
    receipt does not start. An unreadable grid is a refusal and never a clear,
    in the script as in the helper."""
    planted = _plant_census_repo(tmp_path, census_own_during(os.getpid()))
    (planted.parent / "job_grid.py").write_text((REPO / "tools" / "job_grid.py").read_text())
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(tmp_path / "calls-blind")}
    out = tmp_path / "blind"
    got = subprocess.run(
        ["bash", str(planted), "--window-minutes", "70", "--engine-outage", "tier-a",
         "--grid-at", CLEAR_AT, str(out)],
        capture_output=True, text=True, cwd=tmp_path, env=env)
    assert got.returncode == 0, got.stdout + got.stderr
    text = (out / "receipt.txt").read_text()
    #: 180 made an unreadable grid a REFUSAL, never a clear. 77 removed the
    #: refusal, so the distinction has to survive in the WORDS: an unreadable
    #: grid and a grid with nothing to kill both produce no `KILLED` line, and
    #: collapsing them would print "nothing the grid could name" over a grid
    #: nobody read -- the convincing zero inside the verdict line of the tool
    #: built to stop it.
    assert "unreadable grid" in text, text
    assert "THE GRID COULD NOT BE READ" in text, text
    assert "nothing the grid could name" not in text, text
    #: AND THE GATES RAN. Before 189 this asserted they had NOT: an unreadable
    #: grid refused the receipt outright. Under 77 the receipt proceeds on a
    #: grid it could not read, which is the right trade only because the header
    #: says so in the line above -- the record carries the blindness instead of
    #: the hold carrying it.
    for gate in ("lint", "test", "test-overlay", "test-clock-span"):
        assert text.count(f"GATE {gate} exit ") == 1, (gate, text)


@pytest.mark.parametrize("args,why", [
    (["--engine-outage", "tier-a"], "an outage with no ceiling cannot be checked"),
    (["--window-minutes"], "the flag's own value is missing"),
    (["--window-minutes", "70", "--force-window"], "a force with no reason"),
    (["--window-minutes", "70", "--grid-at"], "a stamp flag with no stamp"),
    (["--windowminutes", "70"], "a typo must not be read as the output directory"),
])
def test_THE_ARGUMENTS_ARE_REFUSED_BEFORE_ANY_DIRECTORY_IS_MADE(tmp_path, args, why):
    out = tmp_path / "never"
    #: STUBBED THOUGH EVERY CASE EXITS 2 AT PARSING -- found by
    #: `test_NO_ARM_IN_THIS_FILE_CAN_REACH_THE_REAL_GATES` on its first run.
    #: These arguments are all malformed today, so the script never reaches a
    #: gate; the guard's point is that nothing in the ARM says so, and one case
    #: becoming valid would make it a real receipt silently.
    got = subprocess.run(["bash", str(SCRIPT), *args, str(out)],
                         capture_output=True, text=True, cwd=tmp_path,
                         env=_stub_make(tmp_path))
    assert got.returncode == 2, (why, got.stdout, got.stderr)
    assert not out.exists(), why


# ===========================================================================
# TASK 187: THE FORCED HEADER NAMES WHAT THE WINDOW IS ABOUT TO KILL
# ===========================================================================

#: 08:50Z on 2026-10-15: five minutes into the nightly's 08:45Z-11:55Z span,
#: so the grid refuses because a call is ALREADY RUNNING rather than because
#: one is coming. `CLASH_AT` above cannot serve: at 21:30Z every span in the
#: grid is over and only a future fire clashes, which is the half that worked
#: before 187. A pinned instant, for the `date.today()` reason the other
#: stamps carry.
IN_FLIGHT_AT = "2026-10-15T08:50:00Z"


def test_THE_VERDICT_LINE_NAMES_THE_IN_FLIGHT_JOB_IT_KILLS(tmp_path):
    """Brief 187 step 3. A forced header that carries only the caller's reason
    tells a later reader that somebody overrode something; what they need is
    WHICH call was in flight when the engine went down, because that is the
    call the force killed.

    The coming fire was already legible in the grid's own REFUSED line. An
    in-flight one did not exist as a line until 187, so it is lifted onto the
    forced line too -- and the lift is a `sed` over a prefix, which is a
    contract between two files, pinned at the writer in
    `tests/test_job_grid.py::test_THE_IN_FLIGHT_LINE_IS_MACHINE_READABLE_for_the_receipts_force_header`
    and at the reader here."""
    planted = _plant_census_repo(tmp_path, census_own_during(os.getpid()))
    _plant_grid(planted.parent.parent)
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(tmp_path / "calls-flight")}
    out = tmp_path / "forced-in-flight"
    got = subprocess.run(
        ["bash", str(planted), "--window-minutes", "70", "--engine-outage", "tier-a",
         "--grid-at", IN_FLIGHT_AT, str(out)],
        capture_output=True, text=True, cwd=tmp_path, env=env)
    assert got.returncode == 0, got.stdout + got.stderr
    text = (out / "receipt.txt").read_text()
    #: 187 GAVE THE IN-FLIGHT FIRE A LINE AND 189 PUT IT ON THE VERDICT, which
    #: is where it was always headed: the question a later reader asks of a
    #: window is not whether somebody overrode a hold, it is WHICH CALL THE
    #: WINDOW KILLED. That answer no longer depends on an operator passing a
    #: flag.
    verdict = [row for row in text.splitlines() if "grid: verdict PROCEEDING" in row]
    assert len(verdict) == 1, text
    killed = "THE WINDOW KILLS: nightly_window in flight from 2026-10-15T08:45:00Z"
    assert killed in verdict[0], verdict[0]
    assert "recovers at its next fire 2026-10-16T08:45:00Z" in verdict[0], verdict[0]
    assert "sum-of-exits 0" in text


def test_A_COMING_FIRE_IS_NAMED_WITHOUT_THE_IN_FLIGHT_WORDING(tmp_path):
    """The control, and the reason the clause is `${IN_FLIGHT:+...}` and not a
    bare interpolation: at `CLASH_AT` the refusal is a COMING fire, nothing is
    running, and the forced line must not end in a dangling `IN FLIGHT AND
    KILLED BY THIS WINDOW:` with nothing after it. A header that prints an
    empty list reads as an empty answer, which is the convincing zero in
    punctuation."""
    planted = _plant_census_repo(tmp_path, census_own_during(os.getpid()))
    _plant_grid(planted.parent.parent)
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(tmp_path / "calls-noflight")}
    out = tmp_path / "forced-no-flight"
    got = subprocess.run(
        ["bash", str(planted), "--window-minutes", "70", "--engine-outage", "tier-a",
         "--grid-at", CLASH_AT, str(out)],
        capture_output=True, text=True, cwd=tmp_path, env=env)
    assert got.returncode == 0, got.stdout + got.stderr
    text = (out / "receipt.txt").read_text()
    #: At `CLASH_AT` nothing is running and a fire is COMING, so the verdict
    #: names it in the present tense and carries no in-flight wording. The two
    #: ask different things of a reader -- a call was cut off, against a call
    #: that will not happen -- and the verdict line is where that is now said.
    verdict = [row for row in text.splitlines() if "grid: verdict PROCEEDING" in row]
    assert len(verdict) == 1, text
    assert "THE WINDOW KILLS: briefing_fetch fires at" in verdict[0], verdict[0]
    assert "in flight from" not in verdict[0], verdict[0]


def test_THE_RECEIPT_PROCEEDS_INSIDE_A_RUNNING_CALL_and_names_what_it_kills(tmp_path):
    """The end-to-end shape of 187 AFTER 189 reversed what it does with what it
    sees. Before 187 this stamp produced a `grid: verdict CLEAR` and 58 minutes
    of outage on top of a model call that had been running for five; 187 taught
    the grid to see the span and made the receipt refuse; ruling 77 removed the
    refusal and kept the sight. So with an outage declared, an in-flight call
    now NAMES ITSELF ON THE VERDICT and every gate runs.

    (This docstring said "stops the receipt at exit 95 and NO gate runs" for
    the hour between the two steps, while the body below asserted the
    opposite -- a comment asserting a property the line does not implement,
    which is a named fault in this repo and is why it is spelled out here
    rather than quietly corrected.)

    `make` is stubbed and asserted NOT CALLED -- a receipt test whose success
    path can start real work is the crossing of 2026-10-14, where a clearing
    window launched the whole suite from inside the suite, twice."""
    planted = _plant_census_repo(tmp_path, census_own_during(os.getpid()))
    _plant_grid(planted.parent.parent)
    calls = tmp_path / "make-calls"
    stub = tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    (stub / "make").write_text(NL.join([
        "#!/usr/bin/env bash",
        f'echo "$@" >> {calls}',
        "echo '1 passed in 0.01s'",
        "exit 0",
    ]) + NL)
    (stub / "make").chmod(0o755)
    #: **THE ONE OUTAGE ARM THAT BUILDS ITS ENV BY HAND**, so the `_stub_make`
    #: seam does not reach it and it read the LIVE container until 251. It plants
    #: its own `make` to record the gate calls, into the same `bin` directory
    #: `_stub_docker` writes to, so the stub lands first on the PATH below.
    _stub_docker(tmp_path, DOCKER_STOPPED)
    env = {**os.environ, "PATH": f"{stub}:{os.environ['PATH']}",
           #: PINNED, though a planted repo holds no `receipt_mode.py` and so
           #: takes FULL anyway: deterministic BY ACCIDENT is not deterministic,
           #: and this arm passes `--engine-outage`, which a LIGHT receipt
           #: refuses outright.
           "FOUR_GATES_MODE_TOOL": _mode_tool(tmp_path),
           "CENSUS_CALLS": str(tmp_path / "calls-refused")}
    out = tmp_path / "refused"
    got = subprocess.run(
        ["bash", str(planted), "--window-minutes", "70", "--engine-outage", "tier-a",
         "--grid-at", IN_FLIGHT_AT, str(out)],
        capture_output=True, text=True, cwd=tmp_path, env=env)
    assert got.returncode == 0, got.stdout + got.stderr
    text = (out / "receipt.txt").read_text()
    #: THE READING IS UNCHANGED AND THE ACTION IS REVERSED (RYAN-DECISIONS 77).
    #: Five minutes into the nightly's three-hour span the grid still sees it,
    #: still names it, and the receipt now runs anyway -- which is what Ryan
    #: ruled, and the only thing that makes the window's cost legible is this
    #: line, so 187 was not wasted by 189: it is what 189 prints.
    assert "grid: IN FLIGHT -- nightly_window fired at 2026-10-15T08:45:00Z" in text, text
    assert "THE WINDOW KILLS: nightly_window in flight from" in text, text
    assert "RECEIPT refused " not in text, text
    #: AND THE GATES RAN: the stub's own record, not the absence of a `GATE`
    #: line, because a script that ran `make` and failed to log it would pass
    #: the weaker check. The assertion is inverted from the arm this replaces,
    #: where the stub must NEVER have been called.
    assert calls.exists(), "no gate ran: the hold is still in the script"
    #: 647: five gates and, first, the uv-cache check (not a gate).
    assert calls.read_text().count("\n") == 5, calls.read_text()  # 776: uv-cache-check + four gates
    assert calls.read_text().startswith("uv-cache-check"), calls.read_text()


# ------------------------------------------- 193: the two modes, chosen by the diff


def _stub_mode(tmp_path, mode: str, rc: int):
    """A stand-in classifier. The receipt asks a TOOL, so the tool is stubbed.

    `FOUR_GATES_MODE_TOOL` exists for exactly this and for nothing else: there
    is deliberately no `--mode` flag, because a mode a caller passes is a mode a
    caller gets wrong at 2 a.m. (RYAN-DECISIONS 76; the night of 2026-10-15,
    whose one red receipt was a span that would have classified LIGHT).
    """
    stub = tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    path = stub / f"mode_{mode.lower()}_{rc}.py"
    path.write_text(
        "#!/usr/bin/env python3\nimport sys\n"
        f"print('mode: {mode}')\nprint('reason: stubbed {mode}')\n"
        f"sys.exit({rc})\n")
    path.chmod(0o755)
    return str(path)


def test_A_LIGHT_SPAN_RUNS_LINT_AND_ONE_TEST_and_says_so_in_its_first_lines(tmp_path):
    """**193 step 1.** LIGHT is `make lint` and one `make test`: no test-orders,
    no test-clock, no test-overlay.

    The mode and its reasons are the header's FIRST lines, so a reader knows
    what the receipt covers before reading what it found -- a green whose scope
    is implicit is the "a gate's green is scoped to what it can collect" fault
    with the scope now varying per span.
    """
    env = {**_stub_make(tmp_path),
           "FOUR_GATES_MODE_TOOL": _stub_mode(tmp_path, "LIGHT", 0)}
    out = tmp_path / "light"
    got, out = _receipt(tmp_path, env=env, name=out.name)
    text = (out / "receipt.txt").read_text()
    lines = text.splitlines()
    assert lines[0] == "mode: LIGHT", lines[:3]
    assert lines[1].startswith("reason: "), lines[:3]
    assert "GATE lint exit 0" in text, text
    assert "GATE test exit 0" in text, text
    for absent in ("GATE test-orders", "GATE test-clock", "GATE test-overlay"):
        assert absent not in text, f"{absent} ran in LIGHT{NL}{text}"
    assert "sum-of-exits 0 over 2 gates" in text, text
    assert got.returncode == 0, got.stdout + got.stderr


def test_A_FULL_SPAN_RUNS_ITS_FOUR(tmp_path):
    """776: a FULL is lint, test (and its nested test-overlay) and the span's
    clock arms; `test-orders` and the whole-tree `test-clock` run nightly."""
    env = {**_stub_make(tmp_path),
           "FOUR_GATES_MODE_TOOL": _stub_mode(tmp_path, "FULL", 1)}
    out = tmp_path / "full"
    _receipt(tmp_path, env=env, name=out.name)
    text = (out / "receipt.txt").read_text()
    assert text.splitlines()[0] == "mode: FULL", text[:200]
    for gate in ("lint", "test", "test-clock-span", "test-overlay"):
        assert f"GATE {gate} exit 0" in text, f"{gate} missing{NL}{text}"
    for gone in ("GATE test-orders ", "GATE test-clock "):
        assert gone not in text, f"{gone.strip()} is the nightly's now (776){NL}{text}"
    assert "sum-of-exits 0 over 4 gates" in text, text


def test_A_CLASSIFIER_THAT_CANNOT_ANSWER_GETS_FULL_never_LIGHT(tmp_path):
    """**The expensive mode is the safe one when the span is unreadable.**

    Exit 2 is "the tree is dirty" or "I could not read the span". A receipt that
    took LIGHT there would be a convincing zero with an hour of gates behind it:
    failing to FULL costs time, failing to LIGHT costs a green that covered less
    than it looked like.
    """
    env = {**_stub_make(tmp_path),
           "FOUR_GATES_MODE_TOOL": _stub_mode(tmp_path, "REFUSED", 2)}
    out = tmp_path / "unreadable"
    _receipt(tmp_path, env=env, name=out.name)
    text = (out / "receipt.txt").read_text()
    assert "the classifier exited 2" in text, text
    assert "takes FULL" in text, text
    assert "sum-of-exits 0 over 4 gates" in text, text


def test_A_LIGHT_RECEIPT_REFUSES_A_DECLARED_ENGINE_OUTAGE(tmp_path):
    """**193 step 2: the engine stops only in FULL.**

    The stop exists for the replay arm's GPU collision, and LIGHT does not run
    the replay arm. An outage declared over a LIGHT span is either a wrapper
    that has not adopted the mode or a misclassified span -- both worth a human
    reading, which is why this refuses rather than warns. Silently accepting it
    would let a wrapper keep stopping Tier A for a two-gate run, which is the 58
    minutes ruling 76 exists to stop paying.
    """
    env = {**_stub_make(tmp_path),
           "FOUR_GATES_MODE_TOOL": _stub_mode(tmp_path, "LIGHT", 0)}
    out = tmp_path / "lightoutage"
    got = subprocess.run(["bash", str(SCRIPT), "--window-minutes", "70",
                          "--engine-outage", "tier-a", str(out)],
                         capture_output=True, text=True, cwd=REPO, env=env)
    assert got.returncode == 2, got.stdout + got.stderr
    assert "REFUSING: --engine-outage tier-a was declared" in got.stdout, got.stdout
    #: and NOTHING ran: a refusal that had already taken a gate would have spent
    #: the thing it refused to spend.
    assert not (out / "receipt.txt").exists() or \
        "GATE " not in (out / "receipt.txt").read_text()


def test_THE_MODE_IS_NOT_AN_ARGUMENT():
    """There is no `--mode` flag, and that is the design.

    Pinned because the obvious "convenience" is to add one, and the first
    operator to pass `--mode LIGHT` on a perception span undoes the whole brief.
    """
    text = SCRIPT.read_text()
    assert "--mode)" not in text, "a --mode flag was added; the mode is the diff's"
    assert "FOUR_GATES_MODE_TOOL" in text, "the classifier is not overridable for tests"


def test_EVERY_ARM_THAT_DRIVES_THE_SCRIPT_PINS_ITS_MODE(tmp_path):
    """**The regression the first LIGHT landing taught, pinned.**

    193 made the gate list a function of the span's diff. Every arm here that
    runs the real script therefore inherited the repo's CURRENT classification
    unless it said otherwise: `gates193b` ran five gates because its own span
    touched `four_gates.sh`, and `gates195` -- the first LIGHT span -- turned
    ELEVEN arms red at once by correctly running two.

    A test whose coverage depends on what the working tree happens to contain
    is the `test_align_head_candidate.py` glob all over again, and this time I
    built it into the mechanism meant to stop that. So `_stub_make` pins the
    mode, and this asserts it still does: without the pin the suite's verdict
    moves with the diff and nothing says so.
    """
    env = _stub_make(tmp_path)
    assert "FOUR_GATES_MODE_TOOL" in env, (
        "_stub_make no longer pins the mode: every arm that drives the script "
        "is now a function of this repo's current diff")
    tool = pathlib.Path(env["FOUR_GATES_MODE_TOOL"])
    assert tool.is_file() and os.access(tool, os.X_OK), tool
    #: and the default is FULL, so an arm written without thinking about the
    #: mode keeps the five-gate meaning it was written with.
    got = subprocess.run([str(tool)], capture_output=True, text=True)
    assert got.stdout.splitlines()[0] == "mode: FULL", got.stdout
    assert got.returncode == 1, got.returncode
    #: the LIGHT override works and is what an arm asks for deliberately
    light = _stub_make(tmp_path, mode="LIGHT")
    got = subprocess.run([light["FOUR_GATES_MODE_TOOL"]],
                         capture_output=True, text=True)
    assert got.stdout.splitlines()[0] == "mode: LIGHT"
    assert got.returncode == 0


# ===========================================================================
# TASK 205: THE VERDICT IS NOT A FUNCTION OF THE BOX'S PROCESSES
# ===========================================================================


#: ---- ARMS THAT DRIVE THE TRACKED SCRIPT AGAINST THE REAL REPO MUST NOT ALSO BE
#: ARMS ABOUT THIS CHECKOUT'S RELATION TO ORIGIN. 246's pre-flight compares the
#: shared-infrastructure files against `origin/main` and refuses on exit 94 when
#: the tree is behind or divergent -- which is true of this worktree for as long
#: as 246 is unlanded, and became true MID-SESSION the moment the other box
#: pushed. Three arms below went red that way with nothing wrong in what they
#: test: the refusal fires before the census, the grid or any gate they drive.
#: They name the override with a reason, which is what it is for; the pre-flight
#: itself is driven by the `--infra-self-test` arms against a sandbox whose
#: origin is real, so nothing here is the only reading of it.
_NOT_AN_INFRA_ARM = ["--allow-stale-infra",
                     "this arm drives the census/grid, not the infra check"]

#: ---- AND THE SAME ARGUMENT ONE GATE ALONG (247). The pre-check gate refuses
#: unless `make precheck` has written `.precheck/<tree-id>` for the tree being
#: certified, and these three arms drive the tracked script against the REAL
#: repo -- so without this they would be arms about whether somebody ran the
#: pre-check in this worktree in the last few minutes, which is a fact about the
#: session and not about the census. A SECOND CONSTANT AND NOT AN ENTRY IN THE
#: FIRST: they are two decisions about two different questions, and a reader who
#: deletes one must not silently lose the other.
_NOT_A_PRECHECK_ARM = ["--no-precheck",
                       "this arm drives the census/grid, not the pre-check gate"]


def _a_foreign_pytest(tmp_path):
    """Start a real pytest in ITS OWN CGROUP and return `(unit, pid)`.

    **A DIFFERENT CGROUP IS THE WHOLE POINT, and my first version got it
    wrong.** `census()` counts a matched process as OWN when its
    `/proc/<pid>/cgroup` equals the script's own, and FOREIGN otherwise -- so
    a `subprocess.Popen` from this test is a child of the pytest running it,
    lands in the same terminal scope as the receipt, and is counted OWN. The
    tracked script ran GREEN against it and the "before" half proved nothing.
    That is the census being right: the nightly's pytest was foreign because
    it ran under `hexapod-nightly-receipt.service`, not merely because it was
    another process.

    So the forged tree is a transient `--user` SERVICE, which is the only
    launcher that puts a job in its own cgroup on this box (`setsid nohup`
    stays in the caller's scope; `systemd-run --scope` does too). It is also
    exactly the shape the nightly has, which is the condition being
    reproduced.

    `python -m pytest` deliberately: argv[2], the form `box_census.sh` was
    once blind to. One trivial sleeping test in its own directory, with
    `RuntimeMaxSec` as a ceiling the manager owns so the unit cannot outlive
    this test even if the test dies.
    """
    bed = tmp_path / "second"
    bed.mkdir(exist_ok=True)
    (bed / "test_sleeper.py").write_text(
        "import time" + NL + "def test_sleep():" + NL + "    time.sleep(40)" + NL)
    unit = f"t205-{os.getpid()}-{int(time.time())}"
    started = subprocess.run(
        ["systemd-run", "--user", f"--unit={unit}", "--collect",
         "--property=RuntimeMaxSec=90", f"--working-directory={bed}",
         sys.executable, "-m", "pytest", str(bed / "test_sleeper.py"),
         "-p", "no:cacheprovider", "-p", "no:randomly"],
        capture_output=True, text=True)
    if started.returncode != 0:
        pytest.skip(f"no user bus for a transient unit: {started.stderr.strip()}")

    #: **VISIBLE TO THE REAL CENSUS, AND IN A DIFFERENT CGROUP, BOTH READ**
    #: before the arm claims anything. A fixed sleep here would make the arm's
    #: precondition a guess about scheduling.
    real = REPO / "tools" / "box_census.sh"
    mine = pathlib.Path("/proc/self/cgroup").read_text()
    for _ in range(150):
        seen = subprocess.run(["bash", str(real)], capture_output=True, text=True)
        for line in seen.stdout.splitlines():
            parts = line.split()
            if not parts:
                continue
            pid = parts[0]
            try:
                cg = pathlib.Path(f"/proc/{pid}/cgroup").read_text()
            except OSError:
                continue
            if unit in cg and cg != mine:
                return unit, int(pid)
        time.sleep(0.1)
    subprocess.run(["systemctl", "--user", "stop", f"{unit}.service"],
                   capture_output=True)
    raise AssertionError(
        "the forged pytest never became visible to the real census in its own "
        "cgroup, so this arm cannot say anything about what the census sees")


def _stop_unit(unit: str) -> None:
    """By UNIT NAME, never by a pattern.

    `pkill -f` on this box has twice killed something else, and a pattern
    containing the word pytest would match the runner of this very test. The
    unit is the name of the thing being stopped.
    """
    subprocess.run(["systemctl", "--user", "stop", f"{unit}.service"],
                   capture_output=True)


def test_A_SECOND_PYTEST_ON_THE_BOX_DOES_NOT_CHANGE_THE_ARMS_VERDICT(tmp_path):
    """**THE PROPERTY 205 IS NAMED FOR, driven before and after.**

    Until 2026-10-16 the arms in this file drove the TRACKED `four_gates.sh`,
    whose census is the real `box_census.sh` -- deliberately unforgeable, with
    no env override. So any other pytest on the box VOIDed the receipt at exit
    97 and eighteen arms went red for a reason that had nothing to do with the
    tree. Both nightlies of 2026-10-16 came back RED exactly that way, because
    `make test` collects this file and the census saw the nightly's own pytest.

    AFTER: the sandboxed copy reads its stub and the receipt is green with a
    second pytest alive.
    BEFORE: the tracked script, same moment, same process on the box, VOIDs --
    which is the reproduction, not a mutant of the fix.

    The forged tree is a transient `--user` unit -- the only launcher that
    gives a job its own cgroup here, and the shape the nightly itself has --
    and it is stopped BY ITS UNIT NAME, never by a pattern: on this box a
    pattern has twice killed something else, and one containing the word
    pytest would match the runner of this very test.
    """
    unit, pid = _a_foreign_pytest(tmp_path)
    try:
        #: AFTER -- the sandbox, which is what every other arm now drives.
        got, out = _receipt(tmp_path, env=_stub_make(tmp_path), name="after")
        text = (out / "receipt.txt").read_text()
        assert "VOID" not in text, (
            "the sandboxed copy still voids on a foreign tree" + NL + text)
        assert "RECEIPT end" in text and got.returncode == 0, text
        assert "sum-of-exits 0 over 4 gates" in text, text

        #: BEFORE -- the tracked script with the real census, same instant.
        #: `make` is still stubbed, so no gate of this repo can run; what is
        #: being driven is the census, not the suite.
        pre = tmp_path / "before"
        was = subprocess.run(["bash", str(SCRIPT), *_NOT_AN_INFRA_ARM,
                              *_NOT_A_PRECHECK_ARM, str(pre)],
                             capture_output=True, text=True, cwd=REPO,
                             env=_stub_make(tmp_path))
        before = (pre / "receipt.txt").read_text()
        assert "VOID: census found" in before, (
            "the pre-205 shape did NOT void with a second pytest alive, so this "
            "arm is not reproducing the defect" + NL + before)
        assert was.returncode == 97, was.returncode
        #: AND THE VOID NAMES THE PROCESS THIS TEST STARTED, so the arm is
        #: about its own subject and not about whatever else the box is doing.
        assert f"pid={pid}" in before, (
            f"the void did not name pid {pid}; it voided on some other tree "
            "and this arm proved nothing" + NL + before)
    finally:
        _stop_unit(unit)


def test_THE_STUB_CENSUS_PRINTS_THE_REAL_CENSUS_FORMAT(tmp_path):
    """The stub stands in for `box_census.sh`, so its SHAPE is asserted.

    A stub whose format drifted from the real tool would make every arm in
    this file agree with a fixture instead of with the thing the receipt runs
    -- which is the hand-written-fixture fault, in the one place it would be
    hardest to notice. The real tool is driven through `--stdin`, which exists
    for exactly this, and the two outputs are compared FIELD BY FIELD.
    """
    real = REPO / "tools" / "box_census.sh"
    line = "4242 1 7 /usr/bin/python /usr/bin/pytest -m"
    got = subprocess.run(["bash", str(real), "--stdin"], input=line + NL,
                         capture_output=True, text=True)
    assert got.returncode == 0, got.stderr
    assert got.stdout.strip() == line, (
        "the real census no longer passes this shape through unchanged; the "
        f"stub's format is derived from it: {got.stdout!r}")

    _script, root = _sandbox(tmp_path, census={"before": [line + NL]})
    stub = root / "tools" / "box_census.sh"
    out = subprocess.run(["bash", str(stub)], capture_output=True, text=True,
                         env={**os.environ, "CENSUS_WHEN": "before"})
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == line, out.stdout
    #: SAME FIELD COUNT AND SAME FIRST THREE FIELDS, which is what
    #: `four_gates.sh:313` reads (`pid ppid etimes a0 a1 a2 rest`).
    assert out.stdout.split()[:3] == got.stdout.split()[:3]
    assert len(out.stdout.split()) == len(got.stdout.split())
    #: AND THE STUB EXITS 0 ON AN EMPTY BOX, like the real one: the COUNT is
    #: the reading and an exit code there would be read as a gate's verdict.
    empty = subprocess.run(["bash", str(stub)], capture_output=True, text=True,
                           env={**os.environ, "CENSUS_WHEN": "nosuchphase"})
    assert empty.returncode == 0 and empty.stdout == "", empty


def test_THE_ARMS_DRIVE_THE_COPY_AND_THE_TRACKED_CENSUS_IS_UNFORGEABLE(tmp_path):
    """Two halves of 205, each asserted rather than described.

    (1) The sandbox's census IS a stub and the tracked one is NOT reachable
    from it, so no arm here can weaken a real receipt.
    (2) The tracked `box_census.sh` still reads NOTHING from its environment
    -- the property 161 earned and the reason the arms need a copy at all. If
    it ever gained an env override, this file's sandbox would be unnecessary
    AND every real receipt would be forgeable; that is worth one assertion.
    """
    import ast

    _script, root = _sandbox(tmp_path)
    stub = (root / "tools" / "box_census.sh").read_text()
    assert "STUB (task 205)" in stub
    assert "ps -eo" not in stub, "the sandbox census reads the real box"

    tracked = (REPO / "tools" / "box_census.sh").read_text()
    assert "ps -eo pid=,ppid=,etimes=,args=" in tracked
    for forgeable in ("CENSUS_ROWS", "BOX_CENSUS_TOOL", "${CENSUS_OVERRIDE"):
        assert forgeable not in tracked, (
            f"`{forgeable}` would make the production census forgeable")
    #: AND THE SCRIPT STILL RESOLVES IT ABSOLUTELY from its own root, which is
    #: what makes the COPY the only way to stand in for it.
    src = (REPO / "tools" / "four_gates.sh").read_text()
    assert 'tool="$REPO/tools/box_census.sh"' in src, (
        "the census path moved; the sandbox's whole mechanism is that a copy "
        "of the script resolves it to the copy's own tools dir")
    assert ast.parse("pass") is not None


# ===========================================================================
# TASK 204: A RECEIPT NEVER DIRTIES THE TREE IT CERTIFIES
# ===========================================================================


def test_THE_LIVE_SET_IS_DESELECTED_BY_NAME_IN_BOTH_MODES(tmp_path):
    """**204 step 1, and the mode is the whole point.**

    Until 2026-10-16 nothing deselected the `live` set: the 11 tests SKIPPED
    THEMSELVES when the tier was down, and a FULL receipt stops Tier A before
    its gates (162), so they had never run inside one. LIGHT stops nothing --
    so under LIGHT the same `make test` RAN them, against the robot's serving
    engine, and wrote their output into the tracked tree.

    A skip is a property of the box at that instant; a DESELECTION is a
    property of the command. Only the second makes LIGHT and FULL certify the
    same set, which is what this asserts: the selector is in the Makefile's
    `test`, `test-orders` and `test-clock` recipes, so every gate in every
    mode carries it.

    **READ OUT OF THE MAKEFILE, not out of a stubbed run's argv**, because
    the gate invokes `make <gate>` and the selector is the recipe's -- a stub
    `make` never sees it, so an arm that asserted on the stub's arguments
    would be asserting about the stub.
    """
    recipes = (REPO / "Makefile").read_text()
    for target in ("\ntest:", "\ntest-orders:", "\ntest-clock:"):
        i = recipes.index(target)
        body = recipes[i:recipes.index("\n\n", i)]
        assert 'not replay and not live' in body, (
            f"{target.strip()} no longer deselects the live set:{NL}{body}")
    #: AND THE SET HAS A DELIBERATE RUNNER, which is what 162 ruled must
    #: exist: "a landing that touches a live test's subject runs the `live`
    #: set by hand with the engine UP in the publish step line".
    assert "\ntest-live:" in recipes
    #: TASK 207 moved `-q` out of `addopts` and into every call site, so this
    #: recipe is now `pytest -q -m live --live`. Pinned on the two tokens that
    #: carry the MEANING -- the marker and the opt-in -- rather than on the
    #: whole string, because the next flag added here should not red an arm
    #: about which SET runs.
    assert "-m live --live" in recipes


def test_THE_RECEIPT_NAMES_THE_LIVE_SET_OUT_OF_SCOPE_BY_COUNT(tmp_path):
    """162: the verdict names the live set out of scope BY COUNT.

    The count and not the fact, because "deselected" with no number reads the
    same whether 11 or 0 were held back -- and a marker that silently stopped
    matching would put the live tests back inside the receipt, against the
    serving engine, with the receipt still saying it had deselected something.
    """
    #: The stub `make` prints a summary line with a deselected count, which is
    #: what the real one's pytest prints and what the gate greps for.
    stub = tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    (stub / "make").write_text(NL.join([
        "#!/usr/bin/env bash",
        'echo "8997 passed, 25 skipped, 13 deselected in 1.00s"',
        "exit 0"]) + NL)
    (stub / "make").chmod(0o755)
    env = {**os.environ, "PATH": f"{stub}:{os.environ['PATH']}",
           "FOUR_GATES_MODE_TOOL": _mode_tool(tmp_path, "LIGHT")}
    got, out = _receipt(tmp_path, env=env, name="livecount")
    text = (out / "receipt.txt").read_text()
    assert "live-set OUT OF SCOPE: 13 deselected" in text, text
    assert "make test-live" in text, text
    #: AND THE LINE SAYS WHICH PART IS WHICH. The total is the live set PLUS
    #: the replay-marked tests, and the first reader of it subtracted the
    #: wrong way within the hour -- about to assert 11 against a line that
    #: prints 13, which would have been a red that was the instrument working.
    assert "PLUS the replay-marked tests, not the live set alone" in text, text
    assert got.returncode == 0, got.stdout + got.stderr


def test_THE_LIVE_COUNT_READS_UNREAD_AND_NOT_ZERO_WHEN_THE_LINE_IS_ABSENT(tmp_path):
    """**The direction a count is never driven in.**

    A `grep` that matches nothing prints the same clean nothing as one
    pointed at the wrong file (CLAUDE.md, the eighth blind instrument of
    2026-10-03). If the selector ever stops matching there is no `N
    deselected` line at all, and that must read as UNREAD -- because the
    consequence is the live tests back inside the receipt, which is the exact
    thing 204 removed.
    """
    stub = tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    (stub / "make").write_text(NL.join([
        "#!/usr/bin/env bash", 'echo "9010 passed in 1.00s"', "exit 0"]) + NL)
    (stub / "make").chmod(0o755)
    env = {**os.environ, "PATH": f"{stub}:{os.environ['PATH']}",
           "FOUR_GATES_MODE_TOOL": _mode_tool(tmp_path, "LIGHT")}
    got, out = _receipt(tmp_path, env=env, name="liveunread")
    text = (out / "receipt.txt").read_text()
    assert "live-set UNREAD" in text, text
    assert "THIS IS NOT A ZERO" in text, text
    assert "OUT OF SCOPE" not in text, text


def test_A_RECEIPT_LEAVES_THE_TREE_IT_CERTIFIES_EXACTLY_AS_IT_FOUND_IT(tmp_path):
    """**204 step 3, driven on the SANDBOX tree and asserted with git.**

    gx10-1's gates191d left `bench/08/live/<stamp>/` behind, the push gate
    refused the byte-identical receipted tree (`TREE DIRTY (1 lines)`), and
    no two receipts could run back to back because `receipt_mode.py` refuses
    a dirty tree at rc 2. The receipt's own `dirty-lines-after` reads it, and
    this asserts the same thing from OUTSIDE the script, through git, so a
    bug in that reading cannot hide the dirt from this arm.
    """
    _script, root = _sandbox(tmp_path)
    before = subprocess.run(["git", "status", "--porcelain"], cwd=root,
                            capture_output=True, text=True).stdout
    got, out = _receipt(tmp_path, env=_stub_make(tmp_path), name="clean")
    after = subprocess.run(["git", "status", "--porcelain"], cwd=root,
                           capture_output=True, text=True).stdout
    assert got.returncode == 0, got.stdout + got.stderr
    #: THE RECEIPT'S OWN READING AND GIT'S, both, because they can disagree.
    text = (out / "receipt.txt").read_text()
    assert "dirty-lines-after 0" in text, text
    assert after == before, (
        f"the receipt changed the tree it certifies:{NL}{before!r}{NL}{after!r}")


def test_THE_LIVE_FIXTURE_WRITES_OUTSIDE_THE_REPOSITORY(tmp_path):
    """**204 step 2: the output leaves the tree.**

    Asserted on the fixture's own value, not on its docstring: the committed
    `bench/08/live/` directories stay as the record of the runs that made
    them, and nothing NEW is written inside the repository.
    """
    #: **BY IMPORTING THE CONFTEST BY PATH, not by name.** `--import-mode=
    #: importlib` means `tests/conftest.py` is not on `sys.path` as a plain
    #: module, so `import conftest` is `ModuleNotFoundError` -- and the value
    #: is what this arm is about, so reading the source instead would be
    #: asserting a string where the subject is a path.
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "conftest_204", REPO / "tests" / "conftest.py")
    conf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conf)

    assert REPO not in conf.LIVE_ROOT.parents, (
        f"the live set writes inside the repository again: {conf.LIVE_ROOT}")
    assert conf.LIVE_ROOT == pathlib.Path("~/bench-archive/08-live").expanduser()
    #: AND `HEXAPOD_LIVE_OUT_DIR` STILL OVERRIDES, which is the handle a
    #: one-off run uses and which 204 did not take away.
    src = (REPO / "tests" / "conftest.py").read_text()
    assert 'os.environ.get("HEXAPOD_LIVE_OUT_DIR")' in src


def test_A_DIRTY_TREE_IS_NAMED_AND_NOT_ONLY_COUNTED(tmp_path):
    """**204 step 3's second arm.** `dirty-lines-before 1` says the tree is
    dirty and not WHICH FILE.

    That is what cost gx10-1 the hand-moving in gates191d: the one line was
    `bench/08/live/<stamp>/`, written by the receipt's own test gate, and
    finding that out meant a `git status` by hand afterwards. The count
    stays — `receipt_mode.py` refuses on it and a reader comparing before
    with after wants the number — and the paths go beside it.

    Driven by planting a file at the path that caused the original, so the
    arm's fixture is the defect's own shape.
    """
    #: **THE DIRECTORY IS TRACKED FIRST, because git collapses an untracked
    #: tree to its topmost new directory.** With nothing committed under
    #: `bench/`, porcelain prints `?? bench/` and the arm would assert a path
    #: the real case never produces: in this repo `bench/08/live/` already
    #: holds committed runs, so a new stamp directory shows at its own path.
    #: The fixture reaches the real shape rather than the convenient one.
    _script, root = _sandbox(tmp_path, tracked=("bench/08/live/.keep",))
    planted = root / "bench" / "08" / "live" / "20261016T120000Z"
    planted.mkdir(parents=True)
    (planted / "gateway-live.txt").write_text("a live test's output" + NL)

    got, out = _receipt(tmp_path, env=_stub_make(tmp_path), name="dirty")
    text = (out / "receipt.txt").read_text()
    assert "dirty-lines-before 1" in text, text
    assert "dirty: ?? bench/08/live/" in text, (
        "the receipt counted the dirt and did not name it" + NL + text)
    #: AND IT IS STILL THERE AFTERWARDS, named again: the receipt reports the
    #: tree it was given and does not tidy it, because a receipt that cleaned
    #: up after itself would hide the writer that made the mess.
    assert "dirty-lines-after 1" in text, text
    assert got.returncode == 0, got.stdout + got.stderr


def test_THE_DIRTY_LIST_IS_BOUNDED_AND_CARRIES_PATHS_AND_NOT_CONTENT(tmp_path):
    """A receipt is a PUBLISHED RECORD, so the list is bounded and is paths.

    Bounded at ten because a tree with three hundred dirty files would
    otherwise put three hundred lines in a record whose count already says
    how many there are. Paths and never content, because the tree can hold
    his words — a results file quoting a turn — and this file is read on both
    boxes.
    """
    #: FOURTEEN TRACKED FILES, MODIFIED -- fourteen porcelain lines. Fourteen
    #: new files in one new directory would be ONE line (`?? junk/`), which
    #: is the same collapse the arm above reaches around, and would make this
    #: bound assert on a tree that cannot occur.
    names = tuple(f"junk/f{i:02d}.txt" for i in range(14))
    _script, root = _sandbox(tmp_path, tracked=names)
    for name in names:
        (root / name).write_text("he said something private" + NL)

    _got, out = _receipt(tmp_path, env=_stub_make(tmp_path), name="many")
    text = (out / "receipt.txt").read_text()
    assert "dirty-lines-before 14" in text, text
    listed = [ln for ln in text.splitlines() if ln.startswith("  dirty: ")]
    #: ELEVEN PER READING, NOT TEN: ten paths plus the "and N more" line,
    #: which also carries the `dirty:` prefix so a reader scanning for that
    #: prefix gets the bound as well as the paths. Two readings of one tree
    #: (before and after), so 22.
    assert len(listed) == 22, listed
    paths = [ln for ln in listed if " more (paths only" not in ln]
    assert len(paths) == 20, paths
    assert text.count("and 4 more (paths only, bounded at ten)") == 2, text
    assert "he said something private" not in text, (
        "the dirty list carried a file's CONTENT into a published record")


def test_THE_DESELECTED_TOTAL_IS_TIED_TO_THE_TWO_SETS_IT_CLAIMS_TO_BE(tmp_path):
    """**gx10-1's gap, 2026-10-16: can the number read right on a tree where
    the marker matched nothing?**

    The arms above assert the line is PRINTED, that the count reaches the
    receipt, and that an absent line is loud. **None of them tied the printed
    number to the set it claims to be about** — so the UNREAD branch was
    carrying the whole weight, and a plausible-looking figure would have
    passed.

    Work it through: if the `live` marker were renamed, `not live` would
    match every test, the `live` term would deselect ZERO, and the line would
    read `2 deselected`. The number DOES move — but only a reader who knows
    13 is expected can see it, and nothing in this tree said so. This arm
    says it, from the collections rather than from a literal:

      * `-m live` must collect a NON-ZERO set. A zero there is the marker no
        longer matching, whatever the recipes say, and it is the one failure
        of 204's that reaches the robot — eleven live tests back inside every
        receipt, POSTing to the serving engine inside its own window.
      * the receipt's printed total must equal `live + replay`, so the number
        is the instrument and not the branch.

    `--collect-only`, so this starts no real work: 180's rule is that a test
    of a thing whose success path starts real work stubs the work, and here
    the collection IS the subject and is bounded.
    """
    def collected(expr: str | None) -> int:
        """How many tests `-m expr` collects; `None` is the whole tree.

        **TWO SUMMARY SHAPES, and the first version only knew one.** With a
        marker pytest prints `N/M tests collected (K deselected)`; with no
        marker at all it prints `N tests collected`, no slash — so `-m ""`
        matched neither and the arm failed on its own reader rather than on
        its subject. The whole-tree case passes no `-m` at all.
        """
        marker = [] if expr is None else ["-m", expr]
        got = subprocess.run(
            [sys.executable, "-m", "pytest", *marker, "--collect-only",
             "-p", "no:cacheprovider", "-p", "no:randomly"],
            cwd=REPO, capture_output=True, text=True)
        m = re.search(r"(\d+)(?:/\d+)? tests collected", got.stdout)
        assert m, f"no collection count for -m {expr!r}:{NL}{got.stdout[-2000:]}"
        return int(m.group(1))

    live = collected("live")
    replay = collected("replay")
    #: NON-ZERO, SHOWN. A census whose subject is absent prints the same clean
    #: nothing as one pointed at the wrong tree.
    assert live > 0, (
        "the `live` marker matches nothing, so `-m \"not replay and not live\"` "
        "deselects nothing by that term and the receipt's count is about the "
        "replay set alone")
    assert replay > 0, "the `replay` marker matches nothing"

    stub = tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    (stub / "make").write_text(NL.join([
        "#!/usr/bin/env bash",
        f'echo "1 passed, {live + replay} deselected in 1.00s"',
        "exit 0"]) + NL)
    (stub / "make").chmod(0o755)
    env = {**os.environ, "PATH": f"{stub}:{os.environ['PATH']}",
           "FOUR_GATES_MODE_TOOL": _mode_tool(tmp_path, "LIGHT")}
    _got, out = _receipt(tmp_path, env=env, name="tied")
    text = (out / "receipt.txt").read_text()
    assert f"live-set OUT OF SCOPE: {live + replay} deselected" in text, text

    #: AND THE SELECTOR REALLY REMOVES THEM BOTH, read from the collection
    #: the recipes actually use rather than from the recipes' text -- the arm
    #: above reads the Makefile, this one reads what the expression does.
    everything = collected(None)
    remaining = collected("not replay and not live")
    assert everything - remaining == live + replay, (
        f"the expression removes {everything - remaining} tests but the two "
        f"markers hold {live} + {replay}; something else is being deselected "
        "or a marker overlaps")


def test_THE_LIVE_SET_COUNT_COMES_FROM_THE_FIRST_PYTEST_NOT_THE_LAST(tmp_path):
    """204c: `make test` runs TWO pytests, and the line meant the first one.

    THE FAULT, AND WHY NO ARM ABOVE COULD SEE IT. `make test` runs the main
    suite under `-m "not replay and not live"` and THEN the replay set alone
    under `-m replay` (the Makefile's "the replay gate, alone: nothing else in
    the suite is live" step). So the gate's log carries two summary lines with
    a deselected count, and the second one deselects everything that is not a
    replay -- 9,016 against the 13 wanted on gates204c. The extractor took
    `tail -1` and printed the replay invocation's figure as the live set's.

    IT SURVIVED gates204b BECAUSE THAT RECEIPT WAS RED. The main suite failed,
    `make` stopped before the replay invocation, the log held exactly one
    summary line, and the number read 13 -- correct, and correct only because
    an earlier gate had failed. An instrument whose right answer depends on
    something else going wrong is the shape a receipt exists to refuse, and
    the author quoted that 13 to the other box as the line's true output.

    Every arm above stubs `make` with ONE summary line, which is why the whole
    file was green over it: the stub was tidier than the thing it stood for,
    the fixture-and-subject gap that this repo keeps paying for. This arm's
    stub prints the REAL two-invocation shape, so it reds on `tail -1` and
    passes on `head -1`.
    """
    #: The two summaries the real `make test` leaves in one gate log, in the
    #: order it leaves them. The second deliberately carries a FIVE-figure
    #: count so a reader of a failure sees which one was picked.
    stub = tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    (stub / "make").write_text(NL.join([
        "#!/usr/bin/env bash",
        'echo "8991 passed, 14 skipped, 13 deselected, 1 xfailed in 536.63s"',
        'echo "--- the replay gate, alone: nothing else in the suite is live ---"',
        'echo "3 skipped, 9016 deselected, 2 warnings in 1.55s"',
        "exit 0"]) + NL)
    (stub / "make").chmod(0o755)
    env = {**os.environ, "PATH": f"{stub}:{os.environ['PATH']}",
           "FOUR_GATES_MODE_TOOL": _mode_tool(tmp_path, "LIGHT")}
    got, out = _receipt(tmp_path, env=env, name="liveorder")
    text = (out / "receipt.txt").read_text()

    assert "live-set OUT OF SCOPE: 13 deselected" in text, text
    assert "live-set OUT OF SCOPE: 9016 deselected" not in text, (
        "the live-set count was taken from the replay-only invocation, which "
        "deselects everything that is not a replay; it is the LAST summary in "
        "the log and never the one this line is about\n" + text)

    #: AND THE OTHER FIGURE IS NAMED, NOT DROPPED. A count silently chosen
    #: from a set of two is how this went wrong, so the line that picks one
    #: says how many there were and what the others said.
    assert "this gate ran 2 pytest invocations" in text, text
    assert "9016 deselected" in text, (
        "the second invocation's figure is not printed anywhere, so a reader "
        "cannot tell this line chose between two numbers\n" + text)


# ------------------------------------------------- the import-site guard (218 §6.1)


def _four_src(root):
    """The four src dirs the guard's precondition counts, planted on a sandbox root."""
    for pkg in ("brain", "perception", "mind", "body"):
        (root / pkg / "src").mkdir(parents=True, exist_ok=True)
    return root


def _isp(tmp_path, lines):
    """An interpreter stub printing `<name> <path>` lines, the shape the guard reads.

    STUBBED AND NOT REAL, because on this box the real interpreter resolves all four
    packages inside the tree every time, so the refusal could never be driven here --
    a guard that cannot fail succeeds loudly while measuring nothing. `IMPORT_SITE_PY`
    is the handle, the same role `MODULE_SKIP_PY` plays for the collection census.
    """
    stub = tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    f = stub / "isp"
    body = ["#!/usr/bin/env bash"] + [f"echo {shlex.quote(ln)}" for ln in lines]
    f.write_text(NL.join(body + ["exit 0"]) + NL)
    f.chmod(0o755)
    return str(f)


def test_THE_IMPORT_SITE_IS_READ_AND_PRINTED_ON_THE_GREEN_PATH_TOO(tmp_path):
    """**THE LINE THAT WOULD HAVE SAVED gx10-1 IS THE ONE IT HAD TO RUN BY HAND
    AFTERWARDS** (its own request, 2026-10-18). A guard that prints only when it
    refuses leaves a reader of a GREEN receipt unable to say which tree was tested,
    which is the whole question the guard exists to answer.
    """
    _script, root = _sandbox(tmp_path)
    _four_src(root)
    inside = [f"{p} {root}/{p}/src/{p}/__init__.py"
              for p in ("brain", "perception", "mind", "body")]
    env = {**_stub_make(tmp_path), "IMPORT_SITE_PY": _isp(tmp_path, inside)}
    got, out = _receipt(tmp_path, env=env, name="isp-green")
    assert got.returncode == 0, got.stdout + got.stderr
    text = (out / "receipt.txt").read_text()
    assert "import-site: 4 of 4 resolved inside" in text, text
    for p in ("brain", "perception", "mind", "body"):
        assert f"IMPORT-SITE {p} {root}/{p}/src" in text, (p, text)
    #: BEFORE GATE 1 AND NOT BESIDE IT: a reading taken after the gates ran would
    #: certify the tree it had already failed to test.
    assert text.index("import-site:") < text.index("GATE lint exit")


def test_ONE_PACKAGE_RESOLVING_OUTSIDE_THE_TREE_REFUSES_BEFORE_GATE_1(tmp_path):
    """**THE SUBJECT SPLIT, DRIVEN.** gx10-1's gates219 attempt 1: `make test` is
    `$(UV) run pytest` with no `PYTHONPATH`, the live venv's editable `.pth` absolute
    paths won, and the worktree's TESTS ran against the LIVE TREE's CODE -- every
    failure an `ImportError` for a name the branch adds. The receipt refuses rather
    than certifying a tree it is not testing.
    """
    _script, root = _sandbox(tmp_path)
    _four_src(root)
    lines = [f"{p} {root}/{p}/src/{p}/__init__.py"
             for p in ("brain", "perception", "body")]
    lines.insert(2, "mind /somewhere/else/Hexapod/mind/src/mind/__init__.py")
    env = {**_stub_make(tmp_path), "IMPORT_SITE_PY": _isp(tmp_path, lines)}
    got, out = _receipt(tmp_path, env=env, name="isp-red")
    assert got.returncode == 95, got.stdout + got.stderr
    text = (out / "receipt.txt").read_text()
    assert "import-site: 3 of 4 resolved inside" in text, text
    assert "REFUSING BEFORE GATE 1" in text, text
    #: AND NO GATE RAN. A refusal that printed and then ran the gates anyway is the
    #: printed-listing fault this whole file exists against.
    assert "GATE lint exit" not in text, text


def test_THE_DENOMINATOR_CATCHES_TWO_OF_FOUR_BOTH_INSIDE(tmp_path):
    """**THE SHAPE THE DENOMINATOR BOUGHT**, carried over from the same check in
    `push_gate.sh`: two lines, both resolving inside the tree, nothing to object to
    -- and two packages never reported on at all. A `grep -qv` over the printed
    lines reads that clean. Four and not three: a brief on 2026-10-02 named three
    src dirs and `mind` resolved to the live tree.
    """
    _script, root = _sandbox(tmp_path)
    _four_src(root)
    lines = [f"{p} {root}/{p}/src/{p}/__init__.py" for p in ("brain", "perception")]
    env = {**_stub_make(tmp_path), "IMPORT_SITE_PY": _isp(tmp_path, lines)}
    got, out = _receipt(tmp_path, env=env, name="isp-two")
    assert got.returncode == 95, got.stdout + got.stderr
    text = (out / "receipt.txt").read_text()
    assert "import-site: 2 of 2 resolved inside" in text, text
    assert "2 inside, 2 examined, 4 expected" in text, text


def test_A_TREE_WITH_NO_PACKAGES_SAYS_NOT_APPLICABLE_AND_RUNS(tmp_path):
    """**THE SKIP STATE IS PINNED, because a silent skip and a pass are the same
    output.** A planted root is not a checkout of this repo, so there is nothing to
    resolve; the receipt says which it is, with its count, and proceeds.

    The first cut tested `brain/src` ALONE and refused nine arms, because the
    sandbox plants `brain/src/brain/` for the grid arms and nothing else -- a
    one-member test for a four-member precondition, inside the guard whose point is
    printing a denominator.
    """
    got, out = _receipt(tmp_path, name="isp-na")
    assert got.returncode == 0, got.stdout + got.stderr
    text = (out / "receipt.txt").read_text()
    assert "import-site NOT APPLICABLE" in text, text
    assert "of 4 src dirs under" in text, text
    assert "GATE lint exit" in text, "the receipt did not proceed"


# ------------------------------------------- 234: the outage is verified


def _run_gates(tmp_path, stubdir, args, *, mode="FULL"):
    """Drive the REAL script with stub `docker` AND `make` first on PATH.

    **`mode` DEFAULTS TO FULL AND IS PINNED, WHICH IS 195's SEAM AND THIS
    HELPER DID NOT HAVE IT.** Task 234 wrote the env here as
    `{**os.environ, "PATH": ...}`, so the three arms below inherited whatever
    THIS repo's current span classified as -- and they passed for three days
    because 234's own span touched `four_gates.sh` and so was FULL, the
    classifier classifying a change to itself. 242's LIGHT span then refused
    `--engine-outage` for being LIGHT, with `returncode == 2` still passing on
    the wrong refusal, and only the `IS RUNNING` string assertion caught that
    the arm had never reached its own branch.

    FULL because it is the mode these arms were WRITTEN under and the only one
    in which `--engine-outage` means anything: `test_A_LIGHT_RECEIPT_REFUSES_A_
    DECLARED_ENGINE_OUTAGE` already owns the LIGHT case, and it pins its own
    mode, which is why it was green through all of this.
    `test_EVERY_ARM_THAT_DRIVES_THE_REAL_SCRIPT_PINS_ITS_MODE` is the arm that
    makes the next helper unable to skip this.

    **`make` IS STUBBED BECAUSE THE FIRST CUT OF THIS HELPER WAS NOT, AND IT
    LAUNCHED THE WHOLE SUITE FROM INSIDE THE SUITE.** The outage check refuses
    before gate 1 only when the container is RUNNING; every other arm here --
    a stopped container, an unreadable docker, no flag at all -- proceeds past
    it by design and ran the real `make test`. Two `four_gates.sh` processes
    with `make test` children were killed by PID, and a third started while the
    first was being killed because the pytest session was still handing out
    arms.

    That is brief 180's own lesson, verbatim: *a test of a script whose success
    path starts real work stubs the work and asserts the stub was CALLED, never
    lets the real path through.* Committed again here by the box that landed
    180, which is the "naming a family does not inoculate" rule with the family
    named in a file three directories away.

    The stub records its argv so an arm can assert the gates were REACHED
    rather than merely that nothing exploded.
    """
    calls = tmp_path / "make-calls"
    (stubdir / "make").write_text(
        f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> {calls}\nexit 0\n")
    (stubdir / "make").chmod(0o755)
    env = {**os.environ, "PATH": f"{stubdir}:{os.environ['PATH']}",
           "FOUR_GATES_MODE_TOOL": _mode_tool(tmp_path, mode)}
    out = subprocess.run(["bash", str(SCRIPT), *_NOT_AN_INFRA_ARM, *_NOT_A_PRECHECK_ARM, *args,
                          str(tmp_path / "out")],
                         capture_output=True, text=True, env=env, cwd=str(REPO))
    out.make_calls = calls.read_text().splitlines() if calls.exists() else []
    #: **THE GRID LINE GOES TO THE RECEIPT FILE, NOT STDOUT.** The script wraps
    #: its body in a `{ ... }` redirected into the output directory; only the
    #: refusals that fire BEFORE that block reach stdout, which is why the
    #: running-container arm reads `out.stdout` and the rest read this. The
    #: first cut asserted against an empty stdout and failed on correct output.
    receipt = tmp_path / "out" / "receipt.txt"
    out.receipt = receipt.read_text() if receipt.exists() else ""
    return out



def test_EVERY_ARM_THAT_DRIVES_THE_REAL_SCRIPT_PINS_ITS_MODE() -> None:
    """THE ASSERTION 195's LESSON ASKED FOR AND 195 DID NOT LEAVE BEHIND.

    193 made the gate list a function of the working tree's own diff, and 195
    found ELEVEN arms here inheriting whatever this repo's current span
    classified as -- a test's coverage become a property of the filesystem.
    The repair was the `FOUR_GATES_MODE_TOOL` seam, and `_mode_tool`'s
    docstring states the rule in bold: *every arm that drives the script needs
    one*. **Nothing enforced it.** Task 234's `_run_gates` helper -- written by
    the box that had just written up 195's reading -- built its env as
    `{**os.environ, "PATH": ...}` with no mode tool, so its three arms
    inherited the live classification.

    They passed for three days, because 234's span touched `four_gates.sh` and
    so classified FULL: **the classifier classifying a change to itself**,
    which generalises past this file -- any arm driving a diff-selected tool is
    deterministic only while the span under test happens to select the branch
    the arm wants, and the landing that introduces such a tool is structurally
    the span most likely to select the expensive branch. The first LIGHT span
    after 234 (242) turned
    `test_A_DECLARED_OUTAGE_REFUSES_WHEN_THE_CONTAINER_IS_RUNNING` red --
    `returncode == 2` still PASSED, on the LIGHT refusal, and only the string
    assertion caught that the arm had never reached its own branch.

    **THE ROUTE IS THE DISCRIMINATOR, NOT A LIST OF ARM NAMES.** The script has
    exactly three routes (its own usage header): `[grid flags] <output-dir>`
    takes a receipt and classifies; `--nvrm-window` and `--nvrm-self-test`
    print a reading and never reach the classifier, and `bash -n` does not
    execute. So a non-classifying site is excluded by what its CALL passes,
    and the exclusions are printed rather than left silent.

    **TWO HOPS, BOTH NAMED, BOTH FOUND BY BEING WRONG WITHOUT THEM.** The
    first version of this arm reported six faults and four were its own:

      * `env=_stub_make(tmp_path)` names the key inside `_stub_make`, not at
        the call, so the ENV is resolved one hop into the helper it calls --
        without that, two correctly pinned arms read as faults.
      * `sh(*args)` splats its argv, so its own definition carries no route;
        its ROUTE is resolved one hop out to its callers, every one of which
        passes `--nvrm-window` or `--nvrm-self-test`. Without that, a helper
        that can never take a receipt read as a fault.

    A guard that reports four false positives beside one real one teaches the
    next reader to weaken it, which is how the pin for a band edge came to be
    falsified by an unrelated loop.
    """
    import ast

    src = pathlib.Path(__file__).read_text()
    tree = ast.parse(src)
    KEY = "FOUR_GATES_MODE_TOOL"
    funcs = {n.name: n for n in ast.walk(tree)
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}

    def names_key(node: ast.AST) -> bool:
        return any(isinstance(n, ast.Constant) and n.value == KEY
                   for n in ast.walk(node))

    def literals(node: ast.AST) -> list[str]:
        return [n.value for n in ast.walk(node)
                if isinstance(n, ast.Constant) and isinstance(n.value, str)]

    def runs_the_script(call: ast.Call) -> bool:
        fn = call.func
        name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
        if name not in {"run", "Popen", "check_output", "check_call"}:
            return False
        return any(isinstance(n, ast.Name) and n.id == "SCRIPT"
                   for n in ast.walk(call))

    def calls_to(name: str) -> list[ast.Call]:
        return [c for c in ast.walk(tree) if isinstance(c, ast.Call)
                and (getattr(c.func, "id", None) == name)]

    def route_tokens(call: ast.Call, fn: ast.FunctionDef) -> list[str]:
        """What route this site takes. HOP 2 for a `*args` passthrough."""
        here = literals(call.args[0]) if call.args else []
        flags = [a for a in here if a.startswith("-")]
        if flags:
            return flags
        #: No flag at the call: either a bare receipt (which classifies) or a
        #: passthrough whose caller decides. A splat says which.
        splat = any(isinstance(n, ast.Starred) for n in ast.walk(call.args[0])) \
            if call.args else False
        if not splat:
            return []
        out: list[str] = []
        for outer in calls_to(fn.name):
            out += [a for a in literals(outer) if a.startswith("-")]
        return out

    def pins(call: ast.Call, fn: ast.FunctionDef) -> bool:
        """HOP 1: the env may be built by a helper this call invokes."""
        if names_key(fn):
            return True
        for kw in call.keywords:
            if kw.arg != "env":
                continue
            if names_key(kw.value):
                return True
            for node in ast.walk(kw.value):
                if isinstance(node, ast.Call):
                    callee = (getattr(node.func, "id", None)
                              or getattr(node.func, "attr", None) or "")
                    target = funcs.get(callee)
                    if target is not None and names_key(target):
                        return True
        return False

    receipts: list[tuple[str, int]] = []
    exempt: list[tuple[str, int, str]] = []
    unpinned: list[tuple[str, int]] = []
    for fn in funcs.values():
        for call in (c for c in ast.walk(fn) if isinstance(c, ast.Call)):
            if not runs_the_script(call):
                continue
            tokens = route_tokens(call, fn)
            if "-n" in tokens or any(t.startswith("--nvrm") for t in tokens):
                exempt.append((fn.name, call.lineno, " ".join(sorted(set(tokens)))))
                continue
            receipts.append((fn.name, call.lineno))
            if not pins(call, fn):
                unpinned.append((fn.name, call.lineno))

    #: THE DENOMINATORS FIRST, BOTH OF THEM, and the first version of this arm
    #: got the number WRONG -- it asserted eight from a grep of `_mode_tool(`
    #: occurrences, which counts a helper's own definition and two env dicts
    #: rather than call sites, and the assertion caught it. The honest figure
    #: is the sites themselves: five pinned by hand plus `_run_gates`. FOUR SINCE
    #: 350: the mid-gate positive arm left the real script for the planted copy, whose
    #: census is the real matcher scoped to the receipt's own session, because on the
    #: real script its verdict was a function of every other pytest on the box.
    assert len(receipts) >= 4, (
        f"the walk found only {len(receipts)} site(s) on the RECEIPT route; it "
        f"is blind, not clean. exempt={exempt}")
    assert exempt, (
        "no site was exempted, so the route predicate matched everything and "
        "is not discriminating")
    assert len(receipts) - len(unpinned) >= 4, (
        f"only {len(receipts) - len(unpinned)} site(s) read as PINNED, so the "
        f"pin detector is the thing that is broken: receipts={receipts}")
    assert not unpinned, (
        f"{len(unpinned)} of {len(receipts)} site(s) that take a receipt do "
        f"not pin {KEY}, so their gate list is a property of this repo's "
        f"current diff rather than of the test: {unpinned}")


def _gates_src() -> str:
    return (REPO / "tools" / "four_gates.sh").read_text()


def test_THE_SCRIPT_STILL_CONTAINS_NO_EXECUTABLE_DOCKER_LINE():
    """234 added a `docker inspect` READ and must not have added a stop.

    The stop is the caller's -- the script's own line 18 says so -- and a
    receipt that began stopping engines would be a behaviour change nobody
    asked for. The denominator is printed because a zero from a grep is the
    thing this file keeps being wrong about: the count of COMMENT mentions is
    non-zero and is what makes the executable count meaningful.
    """
    src = _gates_src()
    executable = [ln for ln in src.splitlines()
                  if "docker" in ln and not ln.lstrip().startswith("#")]
    mentions = [ln for ln in src.splitlines() if "docker" in ln]
    assert mentions, "the denominator is zero: this grep is blind"
    #: Judged on the STATEMENT, not the line: 234's `docker inspect` is split
    #: over a `\\` continuation, so a per-line "must contain docker inspect"
    #: test fails on its own second half. The property that matters is that no
    #: executable docker verb MUTATES anything.
    joined = " ".join(ln.strip().rstrip("\\") for ln in executable)
    for verb in ("docker stop", "docker kill", "docker rm", "docker start",
                 "docker restart", "docker exec", "docker run"):
        assert verb not in joined, (verb, joined)
    assert "docker inspect" in joined, joined


def test_A_DECLARED_OUTAGE_REFUSES_WHEN_THE_CONTAINER_IS_RUNNING(tmp_path):
    """**THE LIVE DEFECT.** Four FULL receipts on 2026-10-19 printed
    `grid: verdict CLEAR (declared outage: tier-a)` while `qwen38-flash` ran
    with `RestartCount 0` throughout, because `--engine-outage` was a bare
    declaration nothing verified.

    Driven with a STUB `docker` on PATH reporting a running container, so the
    arm exercises the real script and not a transcription of it.
    """
    #: THROUGH THE SHARED HELPER since 251, for the format and for the
    #: sentinel: the two-field `'true 0001-01-01T00:00:00Z'` this arm used to
    #: write stopped matching the script's read when it grew a third field.
    stub = _stub_docker(tmp_path, DOCKER_RUNNING)
    out = _run_gates(tmp_path, stub, ["--window-minutes", "5",
                                      "--engine-outage", "tier-a"])
    assert out.returncode == 2, out.stdout
    assert "IS RUNNING" in out.stdout, out.stdout
    assert "window_receipt.sh" in out.stdout, (
        "the refusal must name the caller's wrapper, not blame the flag")
    #: AND IT REFUSED BEFORE THE GATES. A refusal that still ran the suite
    #: would be a warning wearing a refusal's exit code.
    assert out.make_calls == [], out.make_calls


def test_NO_DECLARED_OUTAGE_IS_UNCHANGED(tmp_path):
    """The common path takes ONE READ and does nothing else: no flag, no
    refusal, and nothing touched.

    **323 CHANGED WHAT THIS ARM CAN CLAIM, AND THE CHANGE IS DELIBERATE.** It
    read "no inspect" and asserted the sentinel file did not exist. The receipt
    now reads the engine's presence on EVERY path, declared outage or not,
    because the skip set depends on it and not on the flag: on gx10-2 no outage
    is declared at all after 323 -- there is nothing to declare -- and the
    receipt must still name the live set skipped for want of an engine. Keyed
    on the flag, the read would have been absent in exactly the case it exists
    for.

    So the property is restated rather than dropped, and it is now the stronger
    of the two: `docker` is asked ONE READ-ONLY QUESTION and the recorded argv
    is the whole denominator. `inspect` cannot stop, start or remove anything,
    and this file's subject does not own the engine -- the stop is the caller's.
    An arm asserting "docker was never called" would now be red on the correct
    subject; an arm asserting only "no refusal printed" would be green over a
    script that stopped the container.
    """
    stub = _stub_docker(tmp_path, DOCKER_RUNNING)
    out = _run_gates(tmp_path, stub, [])
    calls = (_docker_calls(tmp_path).read_text().splitlines()
             if _docker_calls(tmp_path).exists() else [])
    assert len(calls) == 1, (
        f"the undeclared path asked `docker` {len(calls)} times; one read is "
        f"the engine-presence question and there is nothing else to ask:\n"
        + NL.join(calls))
    assert calls[0].split()[0] == "inspect", calls
    #: THE VERBS THAT CHANGE THINGS, ABSENT -- the assertion that carries the
    #: weight, since this script has never owned the engine.
    for verb in ("stop", "start", "rm", "kill", "restart", "exec"):
        assert not any(ln.split()[:1] == [verb] for ln in calls), (verb, calls)
    assert "IS RUNNING" not in out.stdout, out.stdout
    #: AND THE READING IT TOOK IS PUBLISHED, so the one call is not a silent
    #: cost: a read nothing reports is a read nobody can check. In the RECEIPT
    #: and not stdout -- the header block is redirected into the output
    #: directory, and only the pre-block refusals reach stdout.
    assert "engine: PRESENT" in out.receipt, out.receipt


# ------------------------------------- 251: the planted container, three states


def _outage_receipt(tmp_path, env, *args, name="outage"):
    """One planted repo, one planted grid, the real script, the gates stubbed.

    The shape the nine arms above use, factored out for the arms below rather
    than for them -- re-pointing nine working arms at a new helper in the same
    commit that changes what they drive would mean a red could be either.

    **PLANTED AND NOT `_run_gates`**, which drives the real script inside THIS
    repo: `test_THE_OUTAGE_CHECK_HAS_THREE_OUTCOMES_AND_ONLY_ONE_REFUSES`
    records why two end-to-end arms for the stopped and unreadable cases were
    withdrawn -- the script refuses beside a foreign pytest by design, and
    inside `test-orders` the suite IS that pytest. A planted repo with a
    planted census answers that reading with this receipt's own pid, which is
    what makes these three arms survive all three shuffled orders.
    """
    planted = _plant_census_repo(tmp_path, census_own_during(os.getpid()))
    _plant_grid(planted.parent.parent)
    out = tmp_path / name
    got = subprocess.run(["bash", str(planted), *args, str(out)],
                         capture_output=True, text=True, cwd=tmp_path, env=env)
    got.receipt = ((out / "receipt.txt").read_text()
                   if (out / "receipt.txt").exists() else "")
    return got, out


def _verdict(text):
    """The ONE verdict line, or the test says how many it found.

    A `in text` assertion over a whole receipt cannot tell a right line from a
    right line beside a wrong one, and `grid: verdict` is printed from four
    mutually exclusive branches: if two ever appear, that is the finding.
    """
    rows = [r for r in text.splitlines() if "grid: verdict" in r]
    assert len(rows) == 1, (len(rows), rows)
    return rows[0]


def test_THE_PLANTED_DOCKER_IS_REACHED_AND_NOT_MERELY_ON_PATH(tmp_path):
    """**A STUB ON `PATH` IS NOT AN INSTRUMENT UNTIL SOMETHING READS ITS
    EVIDENCE** (gx10-2 on brief 251).

    `_stub_make` plants one `docker` that every outage arm in this file now
    inherits. That is the point of a single seam and also its whole risk: a
    stub the script resolves PAST -- wrong directory, `PATH` rebuilt
    downstream, an absolute `/usr/bin/docker` appearing in the script -- would
    leave eleven call sites passing at once while the LIVE container answered,
    which is exactly the state this brief exists to end, restored silently.

    A presence test cannot tell those apart, so the stub records its own
    invocation and this arm reads the record back: the file must exist, the
    call must be an `inspect`, and it must name the container the script maps
    `tier-a` to. The receipt is then asserted to carry what the STUB said and
    not what this box says -- the engine is running on gx10-1 while this test
    runs, so `verified stopped` in the receipt is only reachable through the
    stub.
    """
    env = {**_stub_make(tmp_path), "CENSUS_CALLS": str(tmp_path / "calls-reached")}
    got, _out = _outage_receipt(
        tmp_path, env, "--window-minutes", "70", "--engine-outage", "tier-a",
        "--grid-at", CLEAR_AT, name="reached")
    #: **THE SENTINEL BEFORE THE EXIT STATUS**, deliberately. Driven with the
    #: stub moved one directory sideways, the exit is 2 and `assert
    #: got.returncode == 0` fires first with the live container's refusal pasted
    #: under it -- a red that reads "the script refused" when the finding is
    #: "the test never reached its own stub". The diagnosis is asserted ahead of
    #: the symptom so the message names the cause.
    calls = _docker_calls(tmp_path)
    assert calls.exists(), (
        "the stub `docker` was never invoked, so the script resolved past it: "
        "every outage arm in this file is reading some other binary"
        f"{NL}{got.stdout}{got.stderr}")
    recorded = calls.read_text()
    #: WHAT IT WAS CALLED WITH, not that it was called: a stub invoked for some
    #: other reason would satisfy a bare existence check.
    assert "inspect" in recorded, recorded
    assert "qwen38-flash" in recorded, (
        "the stub ran but was not asked about the container `tier-a` maps to", recorded)
    #: AND THE SCRIPT BELIEVED IT. On gx10-1 the live container is RUNNING while
    #: this arm runs, so this line cannot be produced by the box.
    assert got.returncode == 0, got.stdout + got.stderr
    assert "tier-a verified stopped (qwen38-flash" in got.receipt, got.receipt


def test_EVERY_OUTAGE_SITE_IN_THIS_FILE_PLANTS_ITS_OWN_CONTAINER() -> None:
    """The structural half, in the shape of
    `test_EVERY_ARM_THAT_DRIVES_THE_REAL_SCRIPT_PINS_ITS_MODE` and for the same
    reason: 195 left the mode rule in a docstring and nothing enforced it, and
    the next helper written in this file skipped it.

    A TWELFTH `--engine-outage` arm added later must not be able to reach the
    live `docker`. So every function carrying the flag as an ARGV TOKEN is
    required to plant a container, resolved the way the mode arm resolves its
    env -- one hop through the helper the arm calls.

    **THE TOKEN, NOT THE WORD.** The flag appears nineteen times in this file
    and only thirteen are calls; the rest are prose in docstrings and comments
    and two are assertion messages quoting the script's own refusal. The
    discriminator is an EXACT string constant equal to the flag: prose embeds
    it in a sentence, an argv list does not. The matched sites are printed with
    their line numbers, because a census whose filter is wrong reads clean.
    """
    import ast
    import inspect

    #: **THE SEAM'S OWN DEFAULT, FIRST, because the AST walk below cannot see
    #: it.** Eleven of these sites name no container state at all -- they
    #: inherit `_stub_make`'s default -- so flipping that default to `None`
    #: takes the planted container out of all of them at once while every call
    #: site still reads as planting. Measured: with the default set to `None`
    #: the file goes 9 failed / 102 passed, which is the pre-251 figure
    #: restored, and this arm passed through it. A pin for a value a census
    #: cannot reach.
    sig = inspect.signature(_stub_make)
    assert sig.parameters["docker"].default == DOCKER_STOPPED, (
        f"`_stub_make`'s `docker` default is "
        f"{sig.parameters['docker'].default!r} and not {DOCKER_STOPPED!r}, so "
        f"every outage arm that does not name a state plants nothing and reads "
        f"this box's live container")

    src_text = pathlib.Path(__file__).read_text()
    tree = ast.parse(src_text)
    FLAG = "--engine-outage"
    #: THE HELPERS THAT PLANT ONE, and `_no_docker_env` counts: its subject IS
    #: an absent docker and it proves the absence with `shutil.which` rather
    #: than inheriting whatever the box has.
    PLANTERS = {"_stub_make", "_stub_docker", "_no_docker_env"}
    #: `_run_gates` takes its stub DIRECTORY from its caller, so a call to it
    #: is only a plant if the caller planted; that is the second hop.
    VIA_STUBDIR = {"_run_gates"}

    funcs = [n for n in ast.walk(tree)
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]

    def tokens(node) -> bool:
        return any(isinstance(n, ast.Constant) and n.value == FLAG
                   for n in ast.walk(node))

    def called(node) -> set[str]:
        out = set()
        for c in ast.walk(node):
            if isinstance(c, ast.Call):
                name = (getattr(c.func, "id", None)
                        or getattr(c.func, "attr", None) or "")
                if name:
                    out.add(name)
                #: HOP 1: `docker=None` asks for NO plant, which is a plant
                #: only when `_no_docker_env` is what asked for it.
                if name == "_stub_make":
                    for kw in c.keywords:
                        if kw.arg == "docker" and isinstance(kw.value, ast.Constant) \
                                and kw.value.value is None:
                            out.discard("_stub_make")
                            out.add("_stub_make(docker=None)")
        return out

    #: **AND A SITE IS ONE THAT DRIVES SOMETHING.** The first run of this arm
    #: reported one fault and it was ITSELF: `FLAG = "--engine-outage"` is an
    #: exact constant, so the census matched its own definition -- the
    #: grep-matches-its-own-prose fault, which this file records five times and
    #: which the arm written to catch a blindness committed again. A site has to
    #: RUN the script to be able to read a container, so the drivers are the
    #: population and the rest are EXEMPT AND PRINTED, never silently dropped.
    DRIVERS = {"run", "Popen", "check_output", "check_call",
               "_run_gates", "_outage_receipt", "_receipt"}

    def drives(node) -> bool:
        return bool(called(node) & DRIVERS)

    exempt = [(f.name, f.lineno) for f in funcs if tokens(f) and not drives(f)]
    sites = [(f.name, f.lineno) for f in funcs if tokens(f) and drives(f)]
    assert exempt, (
        "no function was exempted, so the `drives` predicate matched every "
        "function carrying the flag and is not discriminating -- this arm's own "
        f"definition should be in that list. sites={sites}")
    #: THE DENOMINATOR, AND THE POPULATION PRINTED. 13 exact-token occurrences
    #: across 11 functions on 2026-10-22 (nine arms with eleven argv sites, the
    #: LIGHT refusal arm, the no-ceiling parametrize tuple, and the running
    #: refusal arm through `_run_gates`); `>=` because arms get added.
    assert len(sites) >= 10, (
        f"only {len(sites)} function(s) carry `{FLAG}` as a token -- the filter "
        f"is blind, not the file clean: {sites}")
    blind = []
    for f in funcs:
        if not tokens(f) or not drives(f):
            continue
        names = called(f)
        if names & PLANTERS:
            continue
        if names & VIA_STUBDIR:
            #: HOP 2: `_run_gates(tmp_path, stub, ...)` -- the caller must have
            #: built `stub` through a planter.
            if names & PLANTERS:
                continue
            blind.append((f.name, f.lineno, "calls _run_gates but plants nothing"))
            continue
        known = names & ({"_stub_make(docker=None)"} | PLANTERS | VIA_STUBDIR)
        blind.append((f.name, f.lineno, sorted(known) or "no planter"))
    assert blind == [], (
        f"{len(blind)} of {len(sites)} site(s) declaring `{FLAG}` plant no "
        f"container, so they read the box's LIVE `docker` and their verdict is "
        f"a property of the box and the receipt phase: {blind}. Sites: {sites}. "
        f"Exempt (carry the flag, drive nothing): {exempt}")
    #: AND THE SCRIPT'S SIDE OF THE CONTRACT: both PROCEEDING branches carry
    #: the verification and not only the argv token. Asserted on the source
    #: because the third state -- declared, nothing read -- is unreachable
    #: through the loop and so has no behavioural arm.
    gates = _gates_src()
    proceeding = [ln for ln in gates.splitlines()
                  if "grid: verdict PROCEEDING" in ln and not ln.lstrip().startswith("#")]
    assert len(proceeding) == 2, proceeding
    for ln in proceeding:
        assert "${OUTAGE_SEEN:-NOT VERIFIED}" in ln, (
            "a PROCEEDING line prints the declared token with no provenance", ln)


def test_A_PLANTED_STOPPED_CONTAINER_IS_VERIFIED_ON_THE_PROCEEDING_LINE(tmp_path):
    """**STATE 1 of 3, and the affirmative half of 234 that was missing.**

    `OUTAGE_SEEN` was printed at the `NOT CONSULTED` and `CLEAR` lines only. A
    FULL receipt with a declared outage reaches NEITHER -- it takes PROCEEDING
    at grid exit 95 -- so gates241b stopped the engine, verified it stopped,
    and wrote a `receipt.txt` with no `verified stopped` line in it at all,
    printing `outage tier-a` beside THE WINDOW KILLS. A reader takes that for
    the verified fact, which is worse than silence: an absent line invites a
    question and a line naming the right subject with the wrong provenance
    answers it wrongly.
    """
    env = {**_stub_make(tmp_path, docker=DOCKER_STOPPED),
           "CENSUS_CALLS": str(tmp_path / "calls-stopped")}
    got, _out = _outage_receipt(
        tmp_path, env, "--window-minutes", "70", "--engine-outage", "tier-a",
        "--grid-at", CLASH_AT, name="stopped")
    assert got.returncode == 0, got.stdout + got.stderr
    line = _verdict(got.receipt)
    assert "grid: verdict PROCEEDING" in line, line
    #: THE DECLARATION AND THE VERIFICATION, BOTH, IN ONE LINE: the argv token
    #: stays (a reader needs to know what was asked for) and the reading is
    #: beside it, naming the container by the name the script resolved.
    assert "outage tier-a; tier-a verified stopped (qwen38-flash," in line, line
    assert "NOT VERIFIED" not in line, line
    #: AND THE WINDOW'S COST IS STILL ON THE SAME LINE -- the verification was
    #: added beside it, not in place of it.
    assert "THE WINDOW KILLS: briefing_fetch" in line, line
    assert "sum-of-exits 0" in got.receipt, got.receipt


def test_A_BOX_WITH_NO_DOCKER_SAYS_UNREADABLE_ON_THE_PROCEEDING_LINE(tmp_path):
    """**STATE 2 of 3: gx10-2's permanent state, invisible on this path today.**

    That box has no `qwen38-flash`, so its `docker inspect` fails and the
    script takes the UNREADABLE branch -- correctly, since this script does not
    own the engine and must not refuse a receipt because a daemon is absent.
    But on the PROCEEDING path the line said `outage tier-a` and nothing else,
    so an unverifiable outage and a verified one printed the SAME WORDS. An
    unreadable state is not a verified one; that is 234's own sentence, and the
    line it was written for was not printing it.

    Driven with no `docker` ANYWHERE on PATH, which `_no_docker_env` asserts
    with the same resolver the shell uses rather than assuming it.
    """
    env = {**_no_docker_env(tmp_path),
           "CENSUS_CALLS": str(tmp_path / "calls-nodocker")}
    got, _out = _outage_receipt(
        tmp_path, env, "--window-minutes", "70", "--engine-outage", "tier-a",
        "--grid-at", CLASH_AT, name="nodocker")
    assert got.returncode == 0, got.stdout + got.stderr
    line = _verdict(got.receipt)
    assert "grid: verdict PROCEEDING" in line, line
    #: **AND IT NAMES ONLY THE STATE IT MEASURED** (task 252). The message used
    #: to read `UNREADABLE (no docker, or no such container: qwen38-flash)` --
    #: ONE sentence over TWO opposite boxes. gx10-2 measured the difference on
    #: its own box: `command -v docker` RESOLVES there and only the CONTAINER is
    #: absent, so a reader told "no docker" on that box acts on it by installing
    #: something that is already installed. This arm now pins the half it
    #: actually drives, and the container-absent half has its own arm below.
    assert "tier-a UNREADABLE (no docker on this box" in line, line
    assert "qwen38-flash" in line, line
    assert "no such container" not in line, (
        "this box HAS no docker, so the line must not also offer a claim about "
        "a container nothing on it could have read", line)
    #: **THE CLAUSE, NOT THE WHOLE LINE.** The first cut of this assertion read
    #: `"NOT APPLICABLE" not in line` and went red against the correct fix: the
    #: tally's no-exclusion branch legitimately prints `none NOT APPLICABLE`,
    #: which is the denominator saying nothing was excluded. A verdict sentence
    #: wider than its subject (CLAUDE.md) -- in an assertion this time. What has
    #: to be true is that the `tier-a` CLAUSE is not labelled inapplicable:
    #: nothing was measured here, which is a different state from a box that
    #: answered and has no engine.
    assert "tier-a NOT APPLICABLE" not in line, (
        "an absent DOCKER is unreadable, not inapplicable", line)
    assert "none on this box: no engine here" not in line, (
        "this box did not answer, so it cannot report that it has no engine", line)
    #: NOT SILENCE, AND NOT THE DEFAULT EITHER: an unreadable docker IS a
    #: reading, and it must not print as "declared, never looked at".
    assert "NOT VERIFIED" not in line, line
    assert "verified stopped" not in line, line
    #: AND THE UNREADABLE CLAUSE STAYS IN THE DENOMINATOR. Only an INAPPLICABLE
    #: clause comes out of it: here the subject exists as far as this box can
    #: tell and the reading failed, which is an unverified clause and must count
    #: as one. `0 of 1` and `0 of 0` are the two readings this whole change is
    #: about keeping apart.
    assert "outage clauses: 0 of 1 verified" in line, line
    assert "EXCLUDED" not in line, line
    #: AND NO STUB WAS REACHED, which is what makes this arm about an absent
    #: docker rather than about a stub that answered unreadably.
    assert not _docker_calls(tmp_path).exists(), _docker_calls(tmp_path).read_text()
    assert "sum-of-exits 0" in got.receipt, got.receipt


def test_A_PLANTED_RUNNING_CONTAINER_REFUSES_AND_CITES_STARTEDAT(tmp_path):
    """**STATE 3 of 3: the refusal, and the stamp beside it.**

    gates241b's refusal printed `docker inspect: true
    2026-10-22T10:04:45.831318538Z` while the container had STARTED at
    11:15:02.833Z. The format was `{{.State.Running}} {{.State.FinishedAt}}`,
    so with `Running` true the stamp is the PREVIOUS stop: the verdict keyed on
    `Running` and was right, and the evidence printed under it read like a
    stopped container. The named-the-right-subject-with-the-wrong-provenance
    fault, one line below the line this brief fixed for the same reason.

    **NOT FIXED BY RE-POINTING THE FORMAT AT `StartedAt`**, which is what
    task 251's amendment asked for: the single `docker inspect` feeds both
    branches and the stopped branch writes `finished <stamp>`, where
    `FinishedAt` is exactly right and `StartedAt` would be wrong. Both stamps
    are carried and each branch names its own; the fixture gives them DIFFERENT
    values, without which this arm could not fail.
    """
    assert PLANTED_STARTED_AT != PLANTED_FINISHED_AT, (
        "the fixture's two stamps are equal, so this arm cannot tell the "
        "StartedAt citation from the FinishedAt one it was written against")
    env = {**_stub_make(tmp_path, docker=DOCKER_RUNNING),
           "CENSUS_CALLS": str(tmp_path / "calls-running")}
    got, _out = _outage_receipt(
        tmp_path, env, "--window-minutes", "70", "--engine-outage", "tier-a",
        "--grid-at", CLEAR_AT, name="running")
    assert got.returncode == 2, got.stdout + got.stderr
    #: PRE-REDIRECT, so this one reads stdout: the refusal fires before the
    #: `{ ... }` block that writes the receipt file.
    assert "qwen38-flash IS RUNNING" in got.stdout, got.stdout
    assert f"StartedAt={PLANTED_STARTED_AT}" in got.stdout, got.stdout
    #: AND THE PREVIOUS STOP IS LABELLED AS ONE rather than dropped: a reader
    #: comparing this refusal against an operator's note needs both stamps, and
    #: the one that is not evidence has to say so.
    assert f"FinishedAt={PLANTED_FINISHED_AT} is the PREVIOUS stop" in got.stdout, got.stdout
    #: AND NO GATE RAN: a refusal that had already taken a gate would have
    #: spent what it refused to spend.
    assert "GATE " not in got.stdout, got.stdout
    assert "GATE " not in got.receipt, got.receipt


# --------------------------------- 252: the container is ABSENT, not UNREADABLE
#
# **A FULL RECEIPT ON A BOX WITH NO `qwen38-flash` PROCEEDS, AND ITS OUTAGE CLAUSE
# IS NOT APPLICABLE.** FULL on gx10-2 is for the five gates, not for the outage;
# refusing would cost that box every FULL it takes. But a clause whose SUBJECT IS
# ABSENT must not be counted as satisfied and must not be counted in the
# denominator either -- `nvrm over 0 kernel lines` and `a declared outage on a box
# where the container does not resolve` are the same shape (CLAUDE.md), and the
# cure is the same: the denominator goes IN the verdict line, because a reader
# quotes ONE line.
#
# The two states the old message spelled identically are `no docker` and `no such
# container`, and `tools/window_receipt.sh:693-700` already tells them apart with
# `command -v docker` read on its own line. These arms hold the two tools to ONE
# vocabulary: three states, three spellings, the same discriminator.


def _verdict_for_docker_state(tmp_path, state, name):
    """One FULL receipt in its OWN directory, driven to its one verdict line.

    `state` is a `DOCKER_*` constant, or `None` for a `PATH` with no `docker`
    on it at all.

    **A DIRECTORY PER STATE, and that is not tidiness.** `_stub_make`,
    `_stub_docker`, `_no_docker_env`, `_docker_calls` and `_plant_census_repo`
    all build under the `tmp_path` they are handed: three states driven in one
    directory would have the third `docker` stub overwriting the first, the
    shared `docker-calls` sentinel accumulating all three runs, and a
    three-line comparison that is really one stub read three times -- a shared
    scratch path is not a private instrument (CLAUDE.md).
    """
    box = tmp_path / name
    box.mkdir()
    env = _no_docker_env(box) if state is None else _stub_make(box, docker=state)
    env = {**env, "CENSUS_CALLS": str(box / "census-calls")}
    got, _out = _outage_receipt(
        box, env, "--window-minutes", "70", "--engine-outage", "tier-a",
        "--grid-at", CLASH_AT, name="receipt")
    #: THE RECEIPT PROCEEDS IN ALL THREE STATES. Asserted here, once, because
    #: it is the one thing the ruling says must NOT change: only the reading
    #: does.
    assert got.returncode == 0, (name, state, got.stdout + got.stderr)
    return _verdict(got.receipt), got


def test_A_PRESENT_DOCKER_WITH_NO_SUCH_CONTAINER_IS_NOT_APPLICABLE_NOT_UNREADABLE(tmp_path):
    """**THE LIVE DEFECT, and gx10-2's state every night.**

    `four_gates.sh` maps `tier-a` to the literal container `qwen38-flash`,
    which does not exist on gx10-2. `docker inspect` there exits 1 with
    `error: no such object` and the inspect-failure branch wrote
    `UNREADABLE (no docker, or no such container: qwen38-flash)` -- a sentence
    whose first half is FALSE on that box (`command -v docker` resolves) and
    whose second half describes a state that is not unreadable at all: docker
    answered, and the answer was that there is no engine here.

    This arm drives the state the suite could not previously plant: a `docker`
    that RESOLVES and a container that does not exist.
    """
    line, got = _verdict_for_docker_state(tmp_path, DOCKER_NO_CONTAINER, "nocontainer")
    assert "grid: verdict PROCEEDING" in line, line
    assert "tier-a NOT APPLICABLE" in line, line
    #: THE RULING'S OWN WORDS FOR THE HEADER, verbatim, rather than a synonym:
    #: two tools spelling one state two ways is the fault one level up.
    assert "none on this box: no engine here" in line, line
    #: AND NOT THE THREE READINGS IT IS NOT.
    assert "UNREADABLE" not in line, (
        "docker ANSWERED: the state was read, and what it read was an absence",
        line)
    assert "no docker on this box" not in line, (
        "`command -v docker` resolved -- a reader acts on this line by "
        "installing something already installed", line)
    assert "verified stopped" not in line, (
        "nothing was stopped, because there was nothing here to stop", line)
    assert "NOT VERIFIED" not in line, line
    #: **AND THE STUB WAS REACHED**, which is the half that makes this arm
    #: about an absent CONTAINER rather than an absent docker: the no-docker
    #: arm asserts the sentinel does NOT exist, and these two arms are only
    #: telling two states apart if their evidence differs too.
    calls = _docker_calls(tmp_path / "nocontainer")
    assert calls.exists(), (
        "the stub `docker` was never invoked, so this arm is driving an absent "
        f"docker and not an absent container{NL}{got.stdout}{got.stderr}")
    recorded = calls.read_text()
    assert "inspect" in recorded, recorded
    assert "qwen38-flash" in recorded, recorded
    #: AND THE GATES STILL RAN: a FULL receipt on a box with no engine is still
    #: a FULL receipt. This is the behaviour the ruling forbids changing.
    assert "sum-of-exits 0" in got.receipt, got.receipt


def test_THE_NOT_APPLICABLE_CLAUSE_IS_EXCLUDED_FROM_THE_VERDICT_LINES_DENOMINATOR(tmp_path):
    """**THE VACUOUS-CLAUSE RULE, in the line a reader quotes.**

    A clause whose subject is absent must not be counted as satisfied -- and
    counting it as FAILED is the mirror error, since nothing failed. It comes
    out of the denominator, and the line says it did: `0 of 0 verified` with
    the exclusion named is the only reading that cannot be quoted as either
    "the outage was verified" or "the outage could not be verified".

    The three figures this arm holds apart are `1 of 1`, `0 of 1` and `0 of 0`;
    the negatives are asserted because an arm that only checks the right string
    is present cannot tell it from a line that carries two.
    """
    line, _got = _verdict_for_docker_state(tmp_path, DOCKER_NO_CONTAINER, "denom")
    assert "outage clauses: 0 of 0 verified" in line, line
    assert "1 of 1 declared is NOT APPLICABLE" in line, line
    assert "EXCLUDED from that denominator" in line, line
    assert "0 of 1 verified" not in line, (
        "an inapplicable clause is being counted as an unverified one", line)
    assert "1 of 1 verified" not in line, (
        "an inapplicable clause is being counted as a satisfied one", line)


def test_AN_APPLICABLE_CLAUSE_IS_COUNTED_IN_THE_DENOMINATOR_IT_BELONGS_IN(tmp_path):
    """The complement, written because a narrowing whose complement goes
    unwritten leaves a hole where the behaviour used to sit (CLAUDE.md).

    An exclusion rule is only right if it excludes nothing else: a container
    that IS here and IS stopped is a verified clause and must read `1 of 1`.
    This arm is GREEN BEFORE THE FIX for the `verified stopped` half and RED
    for the tally, which did not exist; it is counted as coverage for the
    tally only.
    """
    line, _got = _verdict_for_docker_state(tmp_path, DOCKER_STOPPED, "applicable")
    assert "tier-a verified stopped (qwen38-flash," in line, line
    assert "outage clauses: 1 of 1 verified" in line, line
    assert "none NOT APPLICABLE" in line, line
    assert "EXCLUDED" not in line, line


def test_THE_THREE_DOCKER_STATES_PRINT_VERDICT_LINES_THAT_DIFFER_BY_THEIR_WORDS(tmp_path):
    """**THE WHOLE POINT, asserted as a matrix and not as an inequality.**

    Three `assert a != b` would pass under the UNFIXED script: the no-docker
    and no-container lines are byte-identical there, but either compared
    against the stopped line already differs, so two of the three pairs read
    clean and the arm would look like coverage. The property is that each state
    OWNS a phrase and the other two do not carry it -- a closed matrix over a
    named population, with the holders printed on a red.

    The width of the difference is asserted too, because one owned phrase is
    still one token's worth of distinction: a reader skimming two lines has to
    be able to see that they are about different boxes.
    """
    lines = {
        "no-docker": _verdict_for_docker_state(tmp_path, None, "w1")[0],
        "no-container": _verdict_for_docker_state(
            tmp_path, DOCKER_NO_CONTAINER, "w2")[0],
        "stopped": _verdict_for_docker_state(tmp_path, DOCKER_STOPPED, "w3")[0],
    }
    OWNED = {
        "no-docker": "no docker on this box",
        "no-container": "none on this box: no engine here",
        "stopped": "verified stopped",
    }
    #: THE DENOMINATOR OF THE MATRIX ITSELF, so a typo that makes a phrase
    #: unfindable everywhere cannot read as "each phrase has one holder".
    assert set(OWNED) == set(lines), (sorted(OWNED), sorted(lines))
    for state, phrase in OWNED.items():
        holders = sorted(k for k, v in lines.items() if phrase in v)
        assert holders == [state], (
            f"{phrase!r} is carried by {holders} and should be carried by "
            f"[{state!r}] alone", lines)
    #: AND THE THREE CARRY THREE DIFFERENT TALLIES, which is the denominator
    #: half of the same matrix.
    TALLY = {"no-docker": "0 of 1 verified",
             "no-container": "0 of 0 verified",
             "stopped": "1 of 1 verified"}
    for state, tally in TALLY.items():
        holders = sorted(k for k, v in lines.items() if tally in v)
        assert holders == [state], (tally, holders, lines)
    #: NOT ONE TOKEN WIDE. Measured on the WORDS, so a difference that exists
    #: only inside a stamp or a path does not count as a reader-visible one.
    words = {k: set(re.findall(r"[A-Za-z][A-Za-z-]*", v)) for k, v in lines.items()}
    for a, b in (("no-docker", "no-container"), ("no-docker", "stopped"),
                 ("no-container", "stopped")):
        diff = words[a] ^ words[b]
        assert len(diff) >= 3, (a, b, sorted(diff), lines)


def test_THE_HEADERS_REASON_FOLLOWS_THE_RECORD_AND_NOT_THE_RETRACTED_CLAIM():
    """234 step 2. The header attributed the replay SIGSEGV to the engine being
    resident; results 130's flake tally says residency is NOT the discriminator,
    from a within-receipt constant-engine pass/fail pair. A relaxation of the
    engine stop would have been reasoned from the retracted sentence.

    The retracted wording is DESCRIBED in the header and quoted only in results
    234, so this pin cannot match the paragraph that retracts it -- the
    grep-matches-its-own-docstring fault, which this repo has recorded three
    times and which the first cut of this very arm would have committed again.
    """
    src = _gates_src()
    assert not re.search(r"SIGSEGVs? with the engine resident", src), (
        "the retracted claim is stated in the header")
    assert "residency is not the discriminator" in src
    assert "THE STOP STAYS" in src, "the correction must not read as a relaxation"


def test_THE_HEADER_NAMES_THE_WRAPPER_AS_A_PATH_A_READER_CAN_OPEN():
    """235 step 3, deferred to 234 by agreement and discharged here.

    `window_receipt.sh` was untracked for its whole life -- 419 lines in
    `~/bench-archive` owning both the engine stop and the restore guard written
    after Tier A was down 62 hours -- while CLAUDE.md cited `window_receipt.sh:78`
    as though a reader could open it. 235 tracked it; this names it by the path
    it now has, so every citation in this header resolves.

    gx10-1 deliberately did not make this edit while gx10-2 was in the file,
    which is the hold protocol working at the level of a single word.
    """
    src = _gates_src()
    bare = re.findall(r"(?<![/\w])window_receipt\.sh", src)
    assert not bare, f"{len(bare)} bare basename(s) left: a reader cannot open them"
    assert "tools/window_receipt.sh" in src


# ------------------------------------- 207: the quiet flag lives in one place


def test_ADDOPTS_CARRIES_NO_QUIET_FLAG():
    """**TASK 207.** `-q` in `addopts` made every caller's own `-q` a SECOND
    one, and `-qq` drops the summary count line and the collection list.

    It blinded five instruments across three sessions: gx10-2's before/after
    collection count (both 0, reconciled to a tidy +0), gx10-2's 205 arms,
    gx10-1's `--collect-only -q` reading 0 collected over a file with 33 tests,
    a reported reaped run over two complete byte-identical logs on 2026-10-14,
    and gx10-2's own pre-commit whole-tree run on 2026-10-19 -- exit 0 with no
    count, by the box that was about to land this fix.

    Read from the PARSED config rather than by grepping the file, so a `-q`
    arriving through any other key is caught too.
    """
    import tomllib

    cfg = tomllib.loads((REPO / "pyproject.toml").read_text())
    addopts = cfg["tool"]["pytest"]["ini_options"]["addopts"]
    assert "-q" not in addopts.split(), addopts


def test_EVERY_PYTEST_CALL_IN_THE_MAKEFILE_STATES_ITS_OWN_VERBOSITY():
    """With `addopts` empty of it, a call that wants quiet must say so -- and
    the one that wants `-qq` must say that too.

    `test-clock` is the case worth keeping: it passed `-q` on top of `addopts`,
    so it already ran at `-qq`, and `tools/pytest_clock_shift.py`'s `check()`
    was MEASURED at that verbosity (`Makefile`'s own note: "at verbosity -2
    pytest prints no stats line"). 207 makes that doubling explicit rather than
    accidental; dropping it to `-q` would have changed what that parser sees.
    """
    #: AN INVOCATION, not any line holding both words. The first cut matched
    #: `$(UV) run python tools/pytest_clock_shift.py --check` -- a line that
    #: runs a TOOL whose filename contains "pytest" -- and went red on it. The
    #: loose-filter fault, in the arm written to catch a flag fault.
    src = (REPO / "Makefile").read_text()
    calls = [ln for ln in src.splitlines()
             if re.search(r"(?<!\.)\bpytest\b(?!_)", ln)
             and "run" in ln
             and not ln.lstrip().startswith("#")
             and ".py" not in ln.split("pytest")[0][-12:]]
    calls = [ln for ln in calls if "pytest_clock_shift.py" not in ln]
    assert calls, "the denominator is zero: this filter found no pytest calls"
    for ln in calls:
        #: A continuation line carries its flags on the next physical line;
        #: the invocation is judged on the STATEMENT, which is why `\\` passes.
        assert " -q" in ln or ln.rstrip().endswith("\\"), ln
    #: AND THE SAME FAULT ONE LINE DOWN, which the first cut also committed:
    #: `--tb=line` appears in the COMMENTS ABOUT it and in an `echo`, so
    #: `clock[0]` was a comment. Three loose filters in one arm written to pin
    #: a flag -- the grep-matches-its-own-prose family, which this repo has now
    #: recorded five times in two days.
    clock = [ln for ln in src.splitlines()
             if "--tb=line" in ln
             and not ln.lstrip().startswith("#")
             and "echo" not in ln]
    #: 661b added the edge arm (`test-clock-edge`): two clock invocations,
    #: the offsets' and the 04:00 edge's, and each pins the same flags.
    assert len(clock) == 2, clock
    assert any("$(CLOCK_LOG).edge.log" in ln for ln in clock), clock
    for ln in clock:
        assert " -q -q " in ln, ln


def test_THE_TWO_QUIET_FORMS_DIFFER_ON_THIS_TREE(tmp_path):
    """The denominator beside the verdict: `-q` prints a count and `-qq`
    prints nothing, DRIVEN rather than asserted from the docs, because the
    whole family of faults was people reasoning about what a flag does.
    """
    target = "tests/rules/test_room_sight.py"
    one = subprocess.run([os.environ.get("UV", "uv"), "run", "pytest",
                          "--collect-only", "-q", target],
                         capture_output=True, text=True, cwd=str(REPO))
    two = subprocess.run([os.environ.get("UV", "uv"), "run", "pytest",
                          "--collect-only", "-q", "-q", target],
                         capture_output=True, text=True, cwd=str(REPO))
    assert re.search(r"\d+ tests collected", one.stdout), one.stdout
    assert not re.search(r"\d+ tests collected", two.stdout), two.stdout


def test_THE_OUTAGE_CHECK_HAS_THREE_OUTCOMES_AND_ONLY_ONE_REFUSES():
    """234's proceed paths, asserted on the SOURCE rather than by running the
    script to completion.

    **WHY NOT END TO END.** Two arms used to drive `four_gates.sh` through to
    its grid line for the stopped and unreadable cases. They passed in
    `make test` and went red in all three shuffled orders -- because the script
    REFUSES beside a foreign pytest by design (the 2026-10-02 void rule), and
    inside `test-orders` the suite IS that pytest. Guarding them with a
    "another pytest is running" skip was worse: `make test` is also a pytest,
    so the guard fired everywhere and the arms would have run NOWHERE -- the
    `test_perception_sev.py` shape, 34 tests hidden from every green by a
    module-level skip. (The guard also matched this process's own `uv run
    pytest` wrapper: the self-match fault, which this box committed twice more
    tonight.)

    So the refusal -- the only outcome that matters for safety, and the only
    deterministic one, since it exits before any census -- keeps its
    behavioural arm above. The two proceed paths are pinned here, and their
    live evidence is gates234's own receipt line, which printed
    `(declared outage: none; nothing to verify)`.
    """
    src = _gates_src()
    #: BOUNDED AT BOTH ENDS. The first cut terminated on a string that is not
    #: in this file, so the slice ran to EOF and counted an `exit 2` belonging
    #: to another branch -- the unbounded-window fault, in the arm's own
    #: denominator. The block ends where the receipt body opens.
    start = src.index('OUTAGE_SEEN=""')
    end = src.index("\n{\n", start)
    block = src[start:end]
    assert "exit 2" in block, "the running case must refuse"
    assert "verified stopped" in block, "the stopped case must say so"
    assert "UNREADABLE" in block, "an unreadable docker must say so, not pass silently"
    #: ONE refusal only: a receipt must not be refused because a box has no docker.
    assert block.count("exit 2") == 1, block.count("exit 2")
    #: ------------------------------------------------- 252: THE FOURTH STATE
    #: The three OUTCOMES in this arm's name are still three -- refuse,
    #: proceed-verified, proceed-unverified -- and the last one turned out to
    #: have TWO subjects. The name is kept because two published records cite
    #: it (`:3569` here and results 251), and a rename would move a citation
    #: that is right where it is written. What is added is the split.
    assert "NOT APPLICABLE" in block, (
        "an ABSENT container is not an unreadable one: docker answered")
    assert "command -v docker" in block, (
        "the discriminator between `no docker` and `no such container` is "
        "`command -v docker`, which is what tools/window_receipt.sh uses; a "
        "branch that guesses would be the same conflation one level down")
    #: **AND THE ABSENT-CONTAINER BRANCH STILL `continue`s BEFORE THE REFUSAL.**
    #: `exit 2` is about a declared outage over a RUNNING container and is not
    #: this change's subject; an absent container must reach neither the
    #: `Running` read nor the refusal. Asserted by ORDER in the source, because
    #: the behavioural arms cannot drive a state the script never reaches.
    na = block.index("NOT APPLICABLE")
    case = block.index('case "$_running"')
    assert na < case, (na, case)
    assert "continue" in block[na:case], block[na:case]
    #: AND THE TALLY IS IN THE SAME BLOCK, so the denominator is computed from
    #: the clauses this loop actually classified and not recomputed elsewhere
    #: from the argv token.
    assert "outage clauses:" in block, block[-800:]
    assert "EXCLUDED from that denominator" in block, block[-800:]


# ===========================================================================
# THE OUTPUT DIRECTORY IS REFUSED WHEN IT ALREADY HOLDS ARTEFACTS
#
# `docs/results/251-the-receipt-s-tests-do-not-read-the-live-container.md`
# section 13.9(a): `gates251h` was armed with `OUT=/home/ryan/bench-archive/251`
# where every prior run of that task passed a PER-RUN SUBDIRECTORY, and
# `tools/window_receipt.sh:757` appends `"$OUT/gates"` unconditionally -- so the
# run wrote `/home/ryan/bench-archive/251/gates/` and overwrote `gates251c`'s
# `test.log`, `lint.log`, `midgate-census.txt` and `receipt.txt` IN PLACE. The
# genuine casualty was gates251c's FULL `test.log`: no re-run reproduces it and
# a FULL costs about seventy minutes of Tier A outage.
#
# **THE CONVENTION LIVED IN THE INVOCATION AND IN NOTHING ELSE** -- carried by
# every caller remembering it, which is a fact with no owner. These arms are the
# owner's pins, and they are three STATES and not one check: absent (create),
# existing-and-empty (proceed -- a caller that pre-made the directory destroyed
# nothing), existing-with-entries (REFUSE). Each is driven, because a guard with
# one arm is a guard whose complement went unwritten.
#
# EVERY ARM BELOW USES `tmp_path`. Nothing here may touch
# `~/bench-archive/`, which holds the only copies of past receipts' evidence --
# the very thing this guard exists to protect.
# ===========================================================================

#: The refusal's own code. 93, censused free over `tools/four_gates.sh` and
#: `tools/window_receipt.sh`: 0 green, 1 a red gate, 2 usage/precondition
#: (sixteen sites), 90/91/92 the wrapper's, 95 the grid hold, 96 reserved by
#: name at `window_receipt.sh:762`, 97 a census VOID.
OCCUPIED_RC = 93


def _listing(d: pathlib.Path):
    """An "unchanged directory" assertion is a LISTING comparison (CLAUDE.md),
    and here it carries each entry's bytes too: a guard that truncated a file in
    place without creating one would leave the listing identical."""
    return sorted((p.name, p.stat().st_size, p.read_bytes()) for p in d.iterdir())


def _listed_entries(stdout: str):
    """The names the refusal LISTED, and nothing the refusal merely mentioned.

    The entry lines are the only four-space-indented single tokens in the
    refusal: its prose is indented two, and the bound's "... and N more" line
    carries spaces. Reading them this way is what makes "the refusal names what
    it would have destroyed" an assertion about the listing rather than about
    the paragraph underneath it.
    """
    return sorted(ln[4:] for ln in stdout.splitlines()
                  if re.fullmatch(r" {4}\S+", ln))


def test_AN_OUTPUT_DIR_HOLDING_A_PREVIOUS_RUN_IS_REFUSED_WITH_ITS_COUNT(tmp_path):
    """**THE INCIDENT, DRIVEN.** Two of the four files `gates251h` overwrote,
    sitting in the target, and the run refuses before anything is written.

    The refusal must NAME what it would have destroyed WITH A COUNT: a bare
    "directory not empty" cannot be told from one stray dotfile by the operator
    reading it at 2 a.m., and that operator is the one who deletes a FULL
    `test.log` to get past it. A verdict carries its denominator (CLAUDE.md).
    """
    out = tmp_path / "held"
    out.mkdir()
    (out / "test.log").write_text("gates251c's FULL test.log, 70 minutes" + NL)
    (out / "receipt.txt").write_text("sum-of-exits 0 over 4 gates" + NL)
    before = _listing(out)

    got, _ = _receipt(tmp_path, name=out.name)

    assert got.returncode == OCCUPIED_RC, (got.returncode, got.stdout, got.stderr)
    assert "REFUSING" in got.stdout, got.stdout
    #: THE COUNT, in the refusal's own sentence and not beside it.
    assert "ALREADY HOLDS 2 entries" in got.stdout, got.stdout
    #: AND THE NAMES, so the operator can see it is a real prior run -- READ OFF
    #: THE LISTING LINES AND NOT `in got.stdout`. The first cut of this arm
    #: asserted the two names as substrings, and the mutation that DROPS THE
    #: LISTING left it green: the refusal's own prose names `test.log` and
    #: `receipt.txt` as files it would write, so the assertion was satisfied by a
    #: pool wider than its subject (CLAUDE.md: print what the pattern matched).
    #: Found by the census, not by care.
    assert _listed_entries(got.stdout) == ["receipt.txt", "test.log"], got.stdout
    #: AND WHAT TO DO INSTEAD, which is the whole repair: the convention goes
    #: from the operator's memory into the tool's refusal.
    assert "PER-RUN SUBDIRECTORY" in got.stdout, got.stdout
    #: **NOTHING WAS WRITTEN AND NO GATE RAN.** The listing is unchanged, byte
    #: for byte, and no new name appeared -- not `receipt.txt`, not a
    #: `.midgate-state`, not a gate log.
    assert _listing(out) == before, (_listing(out), before)
    assert "GATE " not in got.stdout, got.stdout
    #: AND THE REFUSAL PRECEDES THE CLASSIFIER, so it costs nothing to reach:
    #: `mode:` is printed by the receipt body, which is below `mkdir -p`.
    assert "mode:" not in got.stdout, got.stdout


def test_AN_ABSENT_OUTPUT_DIR_IS_CREATED_AND_THE_LINE_SAYS_WHICH_STATE(tmp_path):
    """**STATE 1, and the line that distinguishes it from state 2.**

    This is also the arm that reds a guard moved BELOW `mkdir -p`: with the
    directory created first, an absent target reads as an existing empty one and
    the script says "EXISTED and is EMPTY" about a directory it had just made.
    The three states must be told apart in the OUTPUT, not inferred from the
    absence of a refusal.
    """
    got, out = _receipt(tmp_path, name="fresh")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "DID NOT EXIST -- creating it" in got.stdout, got.stdout
    assert "EXISTED" not in got.stdout, got.stdout
    assert out.is_dir() and (out / "receipt.txt").is_file(), sorted(tmp_path.iterdir())


def test_AN_EXISTING_EMPTY_OUTPUT_DIR_IS_NOT_A_HAZARD_AND_PROCEEDS(tmp_path):
    """**STATE 2: the narrowing's other arm.**

    A caller that pre-made the directory -- or a `mkdir -p` of a parent that
    created it on the way -- has destroyed nothing, so an EMPTY directory is not
    the hazard and refusing it would break every such caller for no safety. This
    is the arm a guard that tests `-d` instead of testing CONTENT reds.
    """
    out = tmp_path / "premade"
    out.mkdir()
    got, out = _receipt(tmp_path, name=out.name)
    assert got.returncode == 0, got.stdout + got.stderr
    assert "REFUSING" not in got.stdout, got.stdout
    assert "EXISTED and is EMPTY (0 entries)" in got.stdout, got.stdout
    assert (out / "receipt.txt").is_file(), sorted(out.iterdir())


def test_ONE_DOTFILE_IS_A_PREVIOUS_RUN_AND_IS_COUNTED_AS_ONE(tmp_path):
    """**A DIRECTORY HOLDING EXACTLY ONE DOTFILE.** `.midgate-state` is written
    by `midgate_start` (`:539`) -- this script's own hand -- so a directory
    holding only it IS a previous run of this script and not noise to skip.

    This reds a guard enumerating `"$DIR"/*` alone, which is `ls` without `-A`
    and reads a previous run's directory as empty: the exact shape of a
    denominator that can never be non-zero.
    """
    out = tmp_path / "dotonly"
    out.mkdir()
    (out / ".midgate-state").write_text("ended" + NL)
    before = _listing(out)

    got, _ = _receipt(tmp_path, name=out.name)

    assert got.returncode == OCCUPIED_RC, (got.returncode, got.stdout, got.stderr)
    #: SINGULAR, because a count printed as "1 entries" is a count nobody reads.
    assert "ALREADY HOLDS 1 entry" in got.stdout, got.stdout
    #: OFF THE LISTING, for the reason the arm above gives: the refusal's prose
    #: names `.midgate-state` too, so a substring test here measured the prose.
    assert _listed_entries(got.stdout) == [".midgate-state"], got.stdout
    assert _listing(out) == before, (_listing(out), before)


def test_AN_OUTPUT_PATH_THAT_IS_A_FILE_IS_ITS_OWN_REFUSAL(tmp_path):
    """**A `$DIR` THAT IS A FILE AND NOT A DIRECTORY**, named separately because
    it is a different fix: the path destroys nothing by being named, but
    `mkdir -p` cannot pass it and this script does not run under `set -e`, so
    every gate below would write nowhere and report what it could not read.

    `mkdir` must not have been reached: its own error on stderr is the tell, and
    this is the second arm that reds a guard placed below `mkdir -p`.
    """
    out = tmp_path / "notadir"
    out.write_text("a file where a directory was meant" + NL)
    before = out.read_bytes()

    got, _ = _receipt(tmp_path, name=out.name)

    assert got.returncode == OCCUPIED_RC, (got.returncode, got.stdout, got.stderr)
    assert "EXISTS AND IS NOT A DIRECTORY" in got.stdout, got.stdout
    assert "mkdir" not in got.stderr, got.stderr
    assert out.is_file() and out.read_bytes() == before, out.read_bytes()


def test_THE_REFUSAL_LISTING_IS_BOUNDED_AND_PRINTS_ITS_DENOMINATOR(tmp_path):
    """A target holding more entries than a human reads still prints a refusal a
    human reads: the names are bounded and the bound SAYS what it left out.

    A truncated listing with no denominator is the pool-counted-as-population
    fault (CLAUDE.md: print what the pattern matched, with its denominator), so
    the bound carries both numbers.
    """
    out = tmp_path / "many"
    out.mkdir()
    for i in range(25):
        (out / f"gate{i:02d}.log").write_text(str(i) + NL)
    before = _listing(out)

    got, _ = _receipt(tmp_path, name=out.name)

    assert got.returncode == OCCUPIED_RC, (got.returncode, got.stdout, got.stderr)
    assert "ALREADY HOLDS 25 entries" in got.stdout, got.stdout
    assert "and 5 more (20 of 25 shown)" in got.stdout, got.stdout
    #: THE BOUND IS A BOUND: exactly twenty names, counted, not "about twenty".
    shown = [ln.strip() for ln in got.stdout.splitlines()
             if re.fullmatch(r"\s{4}gate\d\d\.log", ln)]
    assert len(shown) == 20, (len(shown), got.stdout)
    assert _listing(out) == before, (_listing(out), before)


def test_THE_OCCUPIED_REFUSAL_HAS_ITS_OWN_EXIT_CODE_AND_NOT_A_TAKEN_ONE(tmp_path):
    """**A COLLISION HERE MAKES A REFUSAL READ AS SOMETHING ELSE TO EVERY
    CALLER.** `window_receipt.sh:758` reads `four_gates.sh`'s exit by number and
    branches on 97 at `:770` (the citation said `:572`, which was the COMMENT
    enumerating the codes and has since moved to `:762`; re-resolved onto the
    code the sentence is about, 2026-10-25);
    `tools/job_grid.py`'s header records the same reasoning for
    picking 95 over 97 ("two different conditions sharing one code would make a
    grid refusal indistinguishable from a void in exactly the place a reader goes
    looking").

    Driven as a DISCRIMINATION and not as a constant: the usage refusal and the
    occupied refusal are taken in the same arm and their codes compared, so a
    guard that reused `exit 2` reds here however the message reads.
    """
    out = tmp_path / "codes"
    out.mkdir()
    (out / "receipt.txt").write_text("prior" + NL)
    occupied, _ = _receipt(tmp_path, name=out.name)

    script, root = _sandbox(tmp_path)
    usage = subprocess.run(["bash", str(script)], capture_output=True, text=True,
                           cwd=root, env=_stub_make(tmp_path))

    assert usage.returncode == 2, usage.stdout + usage.stderr
    assert occupied.returncode == OCCUPIED_RC, occupied.stdout + occupied.stderr
    assert occupied.returncode != usage.returncode, (
        "the occupied refusal shares the usage code: a caller that retries with "
        "the same argv cannot tell 'you typed it wrong' from 'the target holds "
        "evidence'")
    #: AND NOT ANY OF THE OTHER CODES THIS FAMILY ALREADY SPENDS.
    assert occupied.returncode not in (0, 1, 2, 90, 91, 92, 95, 96, 97), (
        occupied.returncode)
    #: ONE SITE, so the code means one thing in this file.
    src = _gates_src()
    assert len(re.findall(r"(?m)^\s*exit 93\b", src)) == 2, (
        "exit 93 is the occupied/not-a-directory refusal and belongs to those "
        "two branches only: " + str(re.findall(r"(?m)^\s*exit 93\b", src)))


def test_THERE_IS_NO_FORCE_FLAG_ON_THE_OCCUPIED_REFUSAL(tmp_path):
    """**NO `--force` AND NO OVERRIDE FLAG, for the reason there is no `--mode`
    flag: a flag a caller passes is a flag a caller gets wrong at 2 a.m., and a
    wrapper that learns to pass it passes it forever.**

    Driven rather than described: `--force` is rejected by the flag parser as an
    unknown flag, and the refusal still fires when it is spelled as a value the
    parser does accept. The escape is renaming or removing the directory by
    hand, which is a deliberate act with its own trace in the filesystem.
    """
    out = tmp_path / "noforce"
    out.mkdir()
    (out / "test.log").write_text("prior" + NL)

    #: An unknown flag is the parser's `exit 2`, which is the honest answer:
    #: there is nothing to accept.
    forced, _ = _receipt(tmp_path, "--force", name=out.name)
    assert forced.returncode == 2, (forced.returncode, forced.stdout)
    assert "unknown flag: --force" in forced.stdout, forced.stdout

    #: AND NO ACCEPTED FLAG REACHES IT EITHER: the grid flags are orthogonal and
    #: the refusal is still 93 with one of them in the argv.
    still, _ = _receipt(tmp_path, "--window-minutes", "70", name=out.name)
    assert still.returncode == OCCUPIED_RC, (still.returncode, still.stdout)

    #: THE SOURCE CARRIES NO OVERRIDE AT ALL, so a reader looking for one finds
    #: the reason instead of a half-built seam.
    src = _gates_src()
    assert "--force-dir" not in src and "FOUR_GATES_FORCE" not in src, (
        "an override flag was added to the occupied refusal")
    assert "no --force and no override flag" in src, (
        "the refusal must SAY it has no override, or an operator goes looking "
        "for one and renames nothing")


def test_THE_OCCUPIED_GUARD_SITS_ABOVE_mkdir_IN_THE_SOURCE(tmp_path):
    """The structural half of the two behavioural arms above, because WHERE the
    guard sits is the property that makes "nothing is written" true for inputs
    no arm here passes -- a target on a read-only mount, a target whose parent
    does not exist.

    Read as ORDER and not as presence: a guard below `mkdir -p` would satisfy
    every `in src` assertion ever written about it.
    """
    src = _gates_src()
    guard = src.index("ALREADY HOLDS")
    mk = src.index('mkdir -p "$DIR"\n#: ----')
    assert guard < mk, (guard, mk,
                        "the occupied guard is below `mkdir -p`: the refusal "
                        "path now creates the directory it refuses to write in")
    #: AND BELOW THE USAGE CHECK, so an empty argv is still the usage refusal
    #: and not a reading of `-d ""`.
    assert src.index("usage: $0 [grid flags]") < guard


# --------------------------------------------------------------------------
# 246 step 1 and step 3: the shared-infrastructure pre-flight, and the receipt
# naming the tree its own tools came from.
# --------------------------------------------------------------------------

def _receipt_mode_shared_infra():
    """THE LIST, IMPORTED. Never a copy: the tuple grew a sixth entry in 274 and
    246's brief still said five, so a literal here would pin the wrong set and the
    arms below would agree with a stale pre-flight."""
    sys.path.insert(0, str(REPO / "tools"))
    import receipt_mode
    return tuple(receipt_mode.SHARED_INFRA)


SHARED_INFRA_PREFIXES = _receipt_mode_shared_infra()


def _infra_sandbox(tmp_path):
    """A repo with a real `origin/main`, holding one file per SHARED_INFRA prefix.

    THE SCRIPT UNDER TEST IS THE REAL ONE, copied in and driven through its own
    `--infra-self-test` entry point: a gate called around its argument parsing is
    the empty-bound trap (CLAUDE.md), and these arms exist to check the gate, not
    a function lifted out of it.
    """
    origin = tmp_path / "origin.git"
    #: `-b main` ON THE BARE REPO TOO. Without it the bare HEAD points at `master`,
    #: the clone below checks out nothing, and the push fails with "src refspec main
    #: does not match any" -- a setup fault that reads like a tool fault.
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    work = tmp_path / "work"
    (work / "tools").mkdir(parents=True)
    (work / "tests").mkdir()
    for rel in ("tools/four_gates.sh", "tools/receipt_mode.py"):
        shutil.copy2(REPO / rel, work / rel)
    (work / "tools" / "four_gates.sh").chmod(0o755)
    #: ONE REAL FILE PER PREFIX, spelled from the prefix rather than from a list in
    #: this test: a hand-typed set here would go stale the same way the brief's did.
    for pre in SHARED_INFRA_PREFIXES:
        target = work / (pre + ".py" if pre == "tools/pytest_clock_shift" else pre)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_text(f"# {pre}\n")
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    for cmd in (["git", "init", "-q", "-b", "main", "."],
                ["git", "add", "-A"],
                ["git", "commit", "-qm", "base"],
                ["git", "remote", "add", "origin", str(origin)],
                ["git", "push", "-q", "origin", "main"]):
        subprocess.run(cmd, cwd=work, check=True, env=env)
    return work, env


def _infra(work, env, *args):
    return subprocess.run(["bash", str(work / "tools" / "four_gates.sh"),
                           "--infra-self-test", *args],
                          capture_output=True, text=True, cwd=work, env=env)


def _break_origin(work, env):
    """Make `git fetch origin` fail while leaving the already-fetched ref in place.

    Renaming the bare repo is the honest shape: the remote is CONFIGURED and
    UNREACHABLE, which is the state a box with no route (or, measured in gates246,
    no `ssh` on `PATH` for an `ssh://` origin) is in. Deleting the `origin` remote
    instead would drive the NOT APPLICABLE branch, which is a different clause.
    """
    url = subprocess.run(["git", "remote", "get-url", "origin"], cwd=work, env=env,
                         capture_output=True, text=True, check=True).stdout.strip()
    pathlib.Path(url).rename(str(url) + ".gone")


def test_AN_UNREACHABLE_ORIGIN_FALLS_BACK_TO_THE_FETCHED_REF_AND_SAYS_SO(tmp_path):
    """**A FETCH THAT FAILED IS NOT "NOTHING TO COMPARE AGAINST".** The first cut
    refused on exit 94 the moment the fetch failed, which took 34 of
    `tests/test_window_receipt.py`'s arms red inside gates246: they run the real
    wrapper against the real repo under a stub `PATH` with no `ssh`, so every one
    of them hit it. The ref from the last fetch is still a baseline; what a stale
    one weakens is CLEAR, not BEHIND, so the run PROCEEDS and the verdict line
    carries the caveat rather than the receipt being refused over reachability.
    """
    work, env = _infra_sandbox(tmp_path)
    _break_origin(work, env)
    got = _infra(work, env)
    assert got.returncode == 0, got.stdout + got.stderr
    assert "infra FETCH FAILED" in got.stdout, got.stdout
    #: THE CAVEAT TRAVELS WITH THE VERDICT. A FETCH FAILED line twenty lines above
    #: a bare "infra CLEAR" is a line a reader skips; the weakened verdict has to
    #: say on its own line that it is weakened.
    clear = [ln for ln in got.stdout.splitlines() if "infra CLEAR" in ln]
    assert len(clear) == 1, got.stdout
    assert "STALE BASELINE" in clear[0], clear[0]


def test_A_BEHIND_FILE_IS_STILL_CAUGHT_AGAINST_A_STALE_BASELINE(tmp_path):
    """The fallback must not turn the check off. A file behind a commit that really
    was published is behind, and the baseline being older than now does not make it
    less so -- that is exactly why the fetch failure is survivable. Driven with
    origin genuinely ahead of HEAD, fetched while the remote was still reachable,
    and the remote then taken away.
    """
    work, env = _infra_sandbox(tmp_path)
    mk = work / "Makefile"
    mk.write_text(mk.read_text() + "# a change published after this tree\n")
    for cmd in (["git", "add", "-A"], ["git", "commit", "-qm", "published"],
                ["git", "push", "-q", "origin", "main"],
                #: HEAD GOES BACK, origin/main does not: the tree is now BEHIND a
                #: commit it has already fetched, which is the gx10-1 fault (their
                #: live `four_gates.sh` 79 lines back) in miniature.
                ["git", "reset", "-q", "--hard", "HEAD~1"],
                ["git", "fetch", "-q", "origin"]):
        subprocess.run(cmd, cwd=work, check=True, env=env)
    _break_origin(work, env)
    got = _infra(work, env)
    assert got.returncode == 94, got.stdout + got.stderr
    assert "infra FETCH FAILED" in got.stdout, got.stdout
    assert "infra BEHIND Makefile" in got.stdout, got.stdout


def test_NO_FETCHED_REF_AND_NO_FETCH_IS_THE_ONE_STATE_THAT_STILL_REFUSES(tmp_path):
    """The third state, and the reason the fallback is not just a pass. An origin
    that was configured and NEVER successfully fetched leaves no baseline of any
    age, so there is nothing to compare against and nothing to claim -- the
    `UNREADABLE` case the docker three-state reading (252) is named for. Silence
    here would be a receipt asserting its infrastructure is current on the strength
    of never having looked.
    """
    work, env = _infra_sandbox(tmp_path)
    subprocess.run(["git", "update-ref", "-d", "refs/remotes/origin/main"],
                   cwd=work, check=True, env=env)
    _break_origin(work, env)
    got = _infra(work, env)
    assert got.returncode == 94, got.stdout + got.stderr
    assert "holds no origin/main" in got.stdout, got.stdout
    #: NOTHING IS CLAIMED: no per-file verdict may be printed from a run that had
    #: no baseline, or the refusal is decoration over an answer already given.
    assert "infra same" not in got.stdout, got.stdout
    assert "infra CLEAR" not in got.stdout, got.stdout


def test_THE_PREFLIGHT_COUNTS_THE_CLASSIFIERS_OWN_LIST_AND_NOT_A_COPY(tmp_path):
    """The number of prefixes checked IS `len(receipt_mode.SHARED_INFRA)`.

    **THIS IS THE ARM THAT WOULD HAVE CAUGHT THE BRIEF.** 246's own text enumerates
    FIVE paths; the tuple has carried six since 274 added `tools/window_receipt.sh`.
    A pre-flight built from the brief would have had a hole exactly where the newest
    entry is -- a staleness gate that skipped the file most likely to be stale.
    """
    work, env = _infra_sandbox(tmp_path)
    got = _infra(work, env)
    assert got.returncode == 0, got.stdout + got.stderr
    assert f"over {len(SHARED_INFRA_PREFIXES)} prefix(es)" in got.stdout, got.stdout


def test_A_PREFIX_IS_EXPANDED_THROUGH_GIT_LS_FILES_AND_NEVER_STATTED(tmp_path):
    """`tools/pytest_clock_shift` is not a file; it is a prefix for `...py`.

    `receipt_mode.py` says so in its own comment, and a check that stat'ed each
    entry would call the real file missing and SKIP it. Skipping is the silent half
    of this failure, so the arm asserts the expanded name appears.
    """
    work, env = _infra_sandbox(tmp_path)
    got = _infra(work, env)
    assert "tools/pytest_clock_shift.py" in got.stdout, got.stdout
    assert "NO FILE MATCHES PREFIX" not in got.stdout, got.stdout


def test_A_PLANTED_STALE_MAKEFILE_REFUSES_BY_NAME_AT_EXIT_94(tmp_path):
    """The brief's own test: a tree BEHIND origin refuses, naming the path."""
    work, env = _infra_sandbox(tmp_path)
    #: ORIGIN MOVES, THE TREE DOES NOT -- which is the measured fault's shape: a live
    #: checkout held at its last receipted commit while origin went on.
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(tmp_path / "origin.git"), str(other)],
                   check=True, env=env)
    (other / "Makefile").write_text("# moved on\n")
    for cmd in (["git", "add", "-A"], ["git", "commit", "-qm", "origin moves"],
                ["git", "push", "-q", "origin", "main"]):
        subprocess.run(cmd, cwd=other, check=True, env=env)
    got = _infra(work, env)
    assert got.returncode == 94, (got.returncode, got.stdout, got.stderr)
    assert "infra BEHIND Makefile" in got.stdout, got.stdout
    assert "REFUSED (exit 94)" in got.stdout, got.stdout


def test_ALL_EQUAL_PROCEEDS_AND_SAYS_SO(tmp_path):
    work, env = _infra_sandbox(tmp_path)
    got = _infra(work, env)
    assert got.returncode == 0, got.stdout + got.stderr
    assert "infra CLEAR" in got.stdout, got.stdout
    assert "BEHIND" not in got.stdout, got.stdout


def test_THE_OVERRIDE_LOGS_ITS_REASON_AND_A_SILENT_ONE_IS_IMPOSSIBLE(tmp_path):
    """An override with no reason is not an override: the value of the flag is the
    record it leaves. The receipt path requires the argument; here the reason has
    to reach the log or the arm fails."""
    work, env = _infra_sandbox(tmp_path)
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(tmp_path / "origin.git"), str(other)],
                   check=True, env=env)
    (other / "Makefile").write_text("# moved on\n")
    for cmd in (["git", "add", "-A"], ["git", "commit", "-qm", "origin moves"],
                ["git", "push", "-q", "origin", "main"]):
        subprocess.run(cmd, cwd=other, check=True, env=env)
    got = _infra(work, env, "gates282 is mid-flight and this is the union")
    assert got.returncode == 0, (got.returncode, got.stdout, got.stderr)
    assert "infra OVERRIDDEN" in got.stdout, got.stdout
    assert "gates282 is mid-flight and this is the union" in got.stdout, got.stdout


def test_AHEAD_IS_NOT_BEHIND_because_a_span_that_changes_infra_differs_by_definition(tmp_path):
    """**THE ARM FOR THE PREDICATE THE PLANNING SESSION AMENDED.**

    246 itself changes `tools/four_gates.sh`. Under a "any difference refuses" rule
    246's own receipt would need the override, and so would every later span touching
    those six paths -- an override that fires on every legitimate change is one people
    type without reading. So a tree AHEAD of origin proceeds and says which file it
    changes; only BEHIND or divergent refuses.
    """
    work, env = _infra_sandbox(tmp_path)
    (work / "Makefile").write_text("# this span changes the Makefile\n")
    for cmd in (["git", "add", "-A"], ["git", "commit", "-qm", "this span"]):
        subprocess.run(cmd, cwd=work, check=True, env=env)
    got = _infra(work, env)
    assert got.returncode == 0, (got.returncode, got.stdout, got.stderr)
    assert "infra AHEAD  Makefile" in got.stdout, got.stdout
    assert "this span changes it" in got.stdout, got.stdout


def test_THE_PREFLIGHT_IS_CALLED_ON_THE_RECEIPT_PATH_EXACTLY_ONCE():
    """The `box_census.sh` no-caller shape: a gate nothing calls guards nothing.

    Asserts the CALL, not the definition -- `infra_preflight` existing in the file
    proves only that somebody wrote it.
    """
    src = (REPO / "tools" / "four_gates.sh").read_text()
    calls = [ln for ln in src.splitlines()
             if "infra_preflight" in ln and not ln.lstrip().startswith("#")]
    #: the definition, the self-test entry point, and the receipt-path call
    assert len(calls) == 3, calls
    assert any('if ! infra_preflight "$ALLOW_STALE_INFRA"' in ln for ln in calls), calls


def test_THE_RECEIPT_NAMES_THE_TREE_ITS_OWN_TOOLS_CAME_FROM():
    """246 step 3. HEAD and TREE say what was certified, not WHICH COPY of the gates
    certified it; a worktree's `tools/` and the live tree's differed by 79 lines on
    2026-10-22 and both would print the same HEAD."""
    src = (REPO / "tools" / "four_gates.sh").read_text()
    assert 'echo "REPO $REPO (derived from BASH_SOURCE)"' in src


# --------------------------------------------------------------------------
# 246 step 6: the test gate names what it proved, per file in the span.
# --------------------------------------------------------------------------

def test_THE_PER_FILE_READER_ASKS_THE_MAKEFILE_FOR_ITS_OWN_UV():
    """The gate ran `make test`; a per-file run must use the interpreter the suite
    used or it is not reporting on the same thing. `command -v uv || $HOME/.local/
    bin/uv` is the Makefile's rule and copying it into the shell script would be a
    second speller of a one-line fact. Driven, because an `--eval` that silently
    printed nothing would make every per-file line read UNREAD."""
    got = subprocess.run(
        ["make", "--no-print-directory", "-s", "-C", str(REPO),
         "--eval=print-uv:;@echo $(UV)", "print-uv"],
        capture_output=True, text=True)
    assert got.returncode == 0, got.stderr
    uv = got.stdout.strip()
    assert uv and pathlib.Path(uv).is_file(), got.stdout


def test_THE_PER_FILE_LINE_IS_SCOPED_TO_THE_SPAN_AND_NOT_THE_TREE():
    """10,478 tests per changed file would cost an hour to say what one line can."""
    src = SCRIPT.read_text()
    assert "git -C \"$REPO\" diff --name-only origin/main...HEAD -- 'tests/*'" in src


def test_THE_PER_FILE_STEP_ADDS_NO_rs_because_that_half_is_280s():
    """gx10-2 raised the duplicate on 2026-10-25 and the planning session ruled the
    skip-reason flag belongs to 280 step 5, on gx10-1, alone. Two boxes adding the
    same flag to the same gate is the collision this arm pins shut."""
    src = SCRIPT.read_text()
    body = src[src.index("PER FILE IN THE SPAN"):]
    body = body[:body.index("THE FIFTH STEP")]
    #: COMMENT LINES ARE STRIPPED FIRST. The block's own comment SAYS `-rs` is 280's,
    #: so a naive substring search matches the sentence forbidding the flag and the
    #: arm fails on the words that make it true. The assertion is about what the
    #: script RUNS, so it is made against the runnable lines alone.
    code = [ln for ln in body.splitlines() if not ln.lstrip().startswith("#")]
    assert not any("-rs" in ln for ln in code), \
        "246 must not add -rs to the test gate; that half is 280 step 5's, on gx10-1"


def test_A_FILE_THE_SPAN_DELETES_IS_NAMED_AND_NOT_READ_AS_A_FAILURE():
    """A deleted path is still in `git diff --name-only`. Without this branch
    pytest's "file or directory not found" lands in the receipt looking like a
    failing test file."""
    src = SCRIPT.read_text()
    assert "NOT IN THIS TREE (the span deletes or renames it)" in src


def test_AN_UNREADABLE_PER_FILE_READER_SAYS_SO_RATHER_THAN_PRINTING_NOTHING():
    """An instrument that could not run is not a pass. The empty-span message and
    the could-not-resolve-uv message are DIFFERENT sentences, because "no test files
    in the span" and "the reader never ran" are opposite facts that a single line
    would conflate -- the clause-whose-subject-is-absent family."""
    src = SCRIPT.read_text()
    assert "per-file UNREAD: could not resolve UV" in src
    assert "THIS IS NOT A PASS" in src
    assert "NOT ZERO TESTS -- no test FILE in the span" in src


# --------------------------------------------------------------------------
# 246 step 1, the wrapper half.
# --------------------------------------------------------------------------

def test_THE_WRAPPER_READS_THE_SAME_QUESTION_ITSELF():
    """**A STALE `four_gates.sh` CANNOT BE TRUSTED TO REPORT ITS OWN STALENESS**, and
    it is the file most likely to be the stale one -- gx10-1's live copy was 79 lines
    behind origin on 2026-10-22, missing 234's `OUTAGE_SEEN` refusal. A check only the
    suspect runs is not a check, so the wrapper asks independently before it arms a
    guard or stops an engine.
    """
    wrapper = (REPO / "tools" / "window_receipt.sh").read_text()
    assert "_wr_infra_preflight" in wrapper
    assert "if ! _wr_infra_preflight; then exit 94; fi" in wrapper
    #: AND IT IMPORTS THE LIST TOO. A wrapper with its own hand-typed copy would be
    #: the same hole one level up.
    assert "import receipt_mode" in wrapper
    assert "NOTHING HAS BEEN ARMED, STOPPED OR CREATED" in wrapper


def test_BOTH_COPIES_OF_THE_PREFLIGHT_USE_THE_SAME_PREDICATE():
    """Two readers of one question must not disagree about which way is the fault.
    Both resolve `merge-base --is-ancestor origin/main HEAD`; a copy that refused on
    any difference would refuse every span that changes shared infrastructure."""
    for path in ("tools/four_gates.sh", "tools/window_receipt.sh"):
        src = (REPO / path).read_text()
        assert "merge-base --is-ancestor origin/main HEAD" in src, path


# --------------------------------------------------------------------------
# 247: a pre-check runs before any receipt is armed.
#
# **THE RULE EXISTED AND NOTHING ENFORCED IT.** CLAUDE.md has carried "a
# pre-check runs EVERY gate the receipt runs" since gates207, and a receipt
# could still be armed on a tree nobody had linted. gates246's first receipt
# spent about eighty minutes of FULL window to report 40 failures in two files
# its span did not name. These arms are the enforcement, driven rather than
# read: every one of them runs the SANDBOXED script, and the sandbox's own
# marker (`_precheck_marker`) is what keeps the other 140 arms in this file off
# the real repo's `.precheck/`.
# --------------------------------------------------------------------------


def _receipt_text(out: pathlib.Path) -> str:
    """The header block's own output.

    **IT IS NOT ON STDOUT.** `four_gates.sh` closes the header-and-gates block
    with `} > "$DIR/receipt.txt" 2>&1`, so every `infra` and `precheck` line a
    reader quotes lives in that file and the process prints only the three lines
    above the block. An arm asserting on `got.stdout` here passes on a script
    that printed nothing at all, which is the silent half of every blind-zero
    fault in this file -- found by writing these arms against stdout first.
    """
    f = out / "receipt.txt"
    assert f.is_file(), sorted(p.name for p in out.iterdir()) if out.is_dir() else out
    return f.read_text()


def _no_gate_ran(out: pathlib.Path, text: str) -> None:
    """A refusal that costs nothing is a refusal that ran no gate.

    ASSERTED ON THE EFFECT and not on the exit code: a guard arm that checks the
    status and not the state is green under a subject that cannot fail
    (`tests/test_window_receipt.py`'s own rule). `lint.log` is the FIRST thing
    the gate loop writes, so its absence is the discriminator.
    """
    assert not (out / "lint.log").exists(), sorted(p.name for p in out.iterdir())
    assert "GATE " not in text, text


def test_A_RECEIPT_REFUSES_AT_98_WHEN_NO_PRECHECK_CERTIFIES_THIS_TREE(tmp_path):
    """The whole point of 247, driven end to end on the real script.

    **AND THE REFUSAL NAMES ITS DENOMINATOR**: an absent `.precheck/` is "0
    marker(s)" and not a bare "not certified", because a reader who cannot tell
    "the pre-check has never run here" from "it ran and you committed again" is
    the reader who passes the override without reading it.
    """
    script, root = _sandbox(tmp_path)
    shutil.rmtree(root / ".precheck")
    got, out = _receipt(tmp_path)
    assert got.returncode == 98, got.stdout + got.stderr
    text = _receipt_text(out)
    assert "precheck REFUSED (exit 98): NOT CERTIFIED" in text, text
    assert "0 marker(s)" in text, text
    assert ("exit 98 (no pre-check certifies this tree -- lint and the SPAN's "
            "own tests; no gate ran)") in text, text
    #: **AND THE REFUSAL NAMES THE SPAN** (340). This is the one place a reader
    #: meets the word "certifies", and 338's receipt went RED thirteen minutes
    #: after a green pre-check because that word was read as "the suite passes".
    #: A certified tree is one whose lint and whose SPAN'S test files are green,
    #: N of M; the gates below are the only thing that speaks for all M.
    assert "SPAN'S own test files (N of M" in text, text
    assert "A certified tree is not a tree whose tests pass" in text, text
    _no_gate_ran(out, text)


def test_A_MARKER_FOR_ANOTHER_TREE_IS_NOT_A_CERTIFICATION_AND_THE_COUNT_SAYS_SO(tmp_path):
    """**"NO MARKER AT ALL" AND "MARKERS FOR THREE OTHER TREES" ARE DIFFERENT
    STORIES**, and only the second means "you pre-checked, then committed
    again". One sentence over both would be the `UNREADABLE (no docker, or no
    such container)` conflation task 252 split, rebuilt one tool along.
    """
    script, root = _sandbox(tmp_path)
    shutil.rmtree(root / ".precheck")
    (root / ".precheck").mkdir()
    for other in ("a" * 40, "b" * 40, "c" * 40):
        (root / ".precheck" / other).write_text(f"tree {other}{NL}")
    got, out = _receipt(tmp_path)
    assert got.returncode == 98, got.stdout + got.stderr
    text = _receipt_text(out)
    assert "NOT CERTIFIED" in text, text
    assert "holds 3 marker(s) for OTHER trees" in text, text
    _no_gate_ran(out, text)


def test_A_MARKER_WHOSE_OWN_FIRST_LINE_NAMES_ANOTHER_TREE_IS_A_MISMATCH(tmp_path):
    """A NAME IS A CLAIM AND THE FIRST LINE IS THE EVIDENCE. A marker copied
    between trees -- an `rsync` of a worktree, a `cp -a` of a checkout -- keeps
    the source's contents under the destination's filename, and a gate that
    stat'ed the name alone would read it as a certification of work that never
    ran here."""
    script, root = _sandbox(tmp_path)
    shutil.rmtree(root / ".precheck")
    _precheck_marker(root, tree="f" * 40)
    got, out = _receipt(tmp_path)
    assert got.returncode == 98, got.stdout + got.stderr
    text = _receipt_text(out)
    assert "precheck REFUSED (exit 98): MISMATCH" in text, text
    assert "f" * 40 in text, text
    _no_gate_ran(out, text)


def test_AN_UNREADABLE_MARKER_DIRECTORY_IS_NOT_AN_ABSENT_ONE(tmp_path):
    """**THE THIRD STATE, AND IT IS THE ONE THIS REPO KEEPS LOSING.** Every
    fault in gates246's red receipt was a reading taken without establishing
    that its subject was observable (results 246 part 4). A `.precheck/` that
    cannot be listed answers nothing about whether this tree was pre-checked, so
    it gets its own word and its own sentence -- `ls -ld` in the line, so the
    evidence for the reading is in the line a reader quotes.
    """
    if os.geteuid() == 0:
        pytest.skip("root reads a 0o000 directory, so this arm's subject cannot "
                    "exist for it; the branch is driven as the repo's own user")
    script, root = _sandbox(tmp_path)
    d = root / ".precheck"
    d.chmod(0o000)
    try:
        got, out = _receipt(tmp_path)
    finally:
        d.chmod(0o755)
    assert got.returncode == 98, got.stdout + got.stderr
    text = _receipt_text(out)
    assert "precheck REFUSED (exit 98): UNREADABLE" in text, text
    assert "cannot be listed" in text, text
    #: AND IT DOES NOT CLAIM AN ABSENCE. "0 marker(s)" over a directory nobody
    #: could read is the convincing zero this whole file is written against.
    assert "0 marker(s)" not in text, text
    _no_gate_ran(out, text)


def test_THE_OVERRIDE_IS_LOGGED_WITH_THE_STATE_IT_OVERRODE_AND_ITS_REASON(tmp_path):
    """`--no-precheck` on `--allow-stale-infra`'s and `--cross-hold`'s shape: an
    override with no record is a silent override, and the receipt's own header
    is where the record has to be. It prints the STATE as well as the reason --
    overriding a MISMATCH and overriding an absent directory are different acts.
    """
    script, root = _sandbox(tmp_path)
    shutil.rmtree(root / ".precheck")
    got, out = _receipt(tmp_path, "--no-precheck",
                        "gates247a: the pre-check ran on the parent commit")
    assert got.returncode == 0, got.stdout + got.stderr
    text = _receipt_text(out)
    assert "precheck OVERRIDDEN: the state was NOT CERTIFIED" in text, text
    assert "gates247a: the pre-check ran on the parent commit" in text
    #: AND THE RECEIPT THEN RUNS. An override that refused anyway would be a
    #: flag that reads like an escape hatch and is not one.
    assert (out / "lint.log").exists(), sorted(p.name for p in out.iterdir())


def test_AN_EMPTY_REASON_IS_NOT_AN_OVERRIDE_AND_NOT_AN_ABSENT_ONE(tmp_path):
    """**AN INJECTED EMPTY VALUE MUST BE DISTINGUISHABLE FROM AN ABSENT ONE**
    (results 246 part 4, fault 2: `-n "${NIGHTLY_GATES_PROBE-}"` read an empty
    override as no override, and inside a FULL receipt the live read then found
    the receipt). Here the two spellings mean opposite things: no flag is "check
    me", and `--no-precheck ''` is somebody reaching for the override with
    nothing to record. It refuses at usage, before anything is created.
    """
    script, root = _sandbox(tmp_path)
    got, out = _receipt(tmp_path, "--no-precheck", "")
    assert got.returncode == 2, got.stdout + got.stderr
    assert "a silent override is not one" in got.stdout, got.stdout
    assert not out.exists() or not (out / "lint.log").exists()


def test_THE_GATE_IS_KEYED_ON_THE_TREE_AND_NOT_ON_HEAD(tmp_path):
    """**A MESSAGE AMEND CHURNS THE COMMIT HASH AND CHANGES NOTHING THAT WAS
    TESTED** (CLAUDE.md, 2026-10-03, which is why this script prints TREE beside
    HEAD at all). A marker keyed on HEAD would be invalidated by `git commit
    --amend -m`, and the operator would re-run eighty minutes of gates over a
    tree byte-identical to the one already certified.

    Driven: the marker is written, the message is amended, HEAD is asserted to
    have MOVED and the tree asserted NOT to have, and the receipt still runs.
    """
    script, root = _sandbox(tmp_path)
    env0 = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}

    def rev(what):
        return subprocess.run(["git", "-C", str(root), "rev-parse", what],
                              capture_output=True, text=True, check=True,
                              env=env0).stdout.strip()

    head_before, tree_before = rev("HEAD"), rev("HEAD^{tree}")
    subprocess.run(["git", "-C", str(root), "commit", "--amend", "-qm", "amended"],
                   check=True, env=env0)
    assert rev("HEAD") != head_before, "the amend did not move HEAD"
    assert rev("HEAD^{tree}") == tree_before, "the amend changed the tree"
    got, out = _receipt(tmp_path)
    assert got.returncode == 0, got.stdout + got.stderr
    text = _receipt_text(out)
    assert f"precheck CERTIFIED tree {tree_before}" in text, text


def test_THE_SELF_TEST_ENTRY_POINT_DRIVES_THE_GATE_AND_NOT_ITS_INTERNALS(tmp_path):
    """On `--infra-self-test`'s shape (246 step 1): the arms above drive the gate
    through a whole receipt, and this one drives the gate ALONE, in both
    directions, so a refactor that moved the call site would not take the gate's
    own arms with it."""
    script, root = _sandbox(tmp_path)
    ok = subprocess.run(["bash", str(script), "--precheck-self-test"],
                        capture_output=True, text=True, cwd=root)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "precheck CERTIFIED" in ok.stdout, ok.stdout
    shutil.rmtree(root / ".precheck")
    bad = subprocess.run(["bash", str(script), "--precheck-self-test"],
                         capture_output=True, text=True, cwd=root)
    assert bad.returncode == 98, bad.stdout + bad.stderr
    assert "NOT CERTIFIED" in bad.stdout, bad.stdout
    #: AND THE POSITIONAL REASON IS THE OVERRIDE HERE TOO, so the self-test
    #: cannot drift from the flag it stands in for.
    over = subprocess.run(["bash", str(script), "--precheck-self-test", "a reason"],
                          capture_output=True, text=True, cwd=root)
    assert over.returncode == 0, over.stdout + over.stderr
    assert "precheck OVERRIDDEN" in over.stdout and "a reason" in over.stdout


def test_THE_PRECHECK_GATE_IS_CALLED_ON_THE_RECEIPT_PATH_EXACTLY_ONCE():
    """The `box_census.sh` no-caller shape again: the census rule lasted ten days
    as prose because nothing called the tool. Asserts the CALL."""
    src = (REPO / "tools" / "four_gates.sh").read_text()
    calls = [ln for ln in src.splitlines()
             if "precheck_gate" in ln and not ln.lstrip().startswith("#")]
    #: the definition, the self-test dispatch, and the receipt-path call
    assert len(calls) == 3, calls
    assert any('if ! precheck_gate "$NO_PRECHECK"' in ln for ln in calls), calls


def test_THE_WRAPPER_READS_THE_PRECHECK_ITSELF_BEFORE_IT_ARMS_ANYTHING():
    """**A REFUSAL THAT ARRIVES AFTER THE STOP HAS COST THE OUTAGE IT EXISTS TO
    SAVE.** `four_gates.sh` runs its own copy, and by then the wrapper has armed
    the restore timer and taken the engine down -- the same argument that put the
    infra pre-flight in both files (246 step 1), one consequence further on,
    because this one is measured in minutes of the robot being off the air.
    """
    wrapper = (REPO / "tools" / "window_receipt.sh").read_text()
    assert "_wr_precheck_gate" in wrapper
    assert "if ! _wr_precheck_gate; then exit 98; fi" in wrapper
    #: AND IT ASKS ABOUT `$W`, THE TREE UNDER RECEIPT, not about its own.
    body = wrapper[wrapper.index("_wr_precheck_gate() {"):]
    body = body[:body.index(NL + "}")]
    assert 'git -C "$W" rev-parse "HEAD^{tree}"' in body, body[:400]
    assert '$SELF_REPO' not in body, "the wrapper asks about its own tree, not $W's"


def test_BOTH_COPIES_OF_THE_PRECHECK_GATE_KNOW_THE_SAME_FOUR_STATES():
    """Two readers of one question must not disagree about what they are reading.
    A copy with three states would report an unreadable directory as an absence,
    which is the fault family all five of gates246's reds belong to.

    **READ OFF THE ASSIGNMENTS, NOT OFF THE PROSE.** Both files explain the four
    states in comments, so a substring search would match the paragraph
    describing a state the code no longer sets -- the pin matching its own
    docstring, which this file has paid for twice.
    """
    want = {"CERTIFIED", "NOT CERTIFIED", "UNREADABLE", "MISMATCH"}
    for path in ("tools/four_gates.sh", "tools/window_receipt.sh"):
        code = [ln for ln in (REPO / path).read_text().splitlines()
                if not ln.lstrip().startswith("#")]
        assigned = set()
        for line in code:
            m = re.search(r'^\s*state=(?:"([^"]+)"|(\S+))\s*$', line)
            if m:
                assigned.add(m.group(1) or m.group(2))
        assert assigned == want, (path, sorted(assigned))


# ============================================================ 283 STEP 5:
# **A LIGHT RECEIPT RUNS NO REPLAY, AND THE OMISSION IS NAMED BY COUNT.**
#
# `make test` is TWO pytest invocations -- the suite under `-m "not replay and
# not live"`, then the replay set ALONE -- and `four_gates.sh` has refused a
# declared outage under LIGHT since 193 with the words "no replay arm, so no
# reason to stop an engine". That sentence was prose about a command that ran
# the arm: LIGHT stops nothing, so on gx10-1 the replay child competed with the
# live engine for the one GPU. gates294 is the measured cost -- two GPU arms red
# outside a tools-only span, one SIGSEGV 139, 20 of 20 in-window NVRM
# `NV_ERR_NO_MEMORY` lines with Tier A up -- and the NVRM lines are the replay
# arm's own detector, never evidence about the engine.
#
# The arms below are the two halves the amendment asks for: the LIGHT path's
# ARGUMENT, and the FULL path still running the arm. Driven through the stubbed
# `make`, which now records its argv, because "the gate passed the flag" is a
# claim about a command line and nothing else can see one.


def _argv_env(tmp_path, *, mode):
    log = tmp_path / f"make-argv-{mode}"
    return {**_stub_make(tmp_path, mode=mode), "MAKE_ARGV": str(log)}, log


def test_A_LIGHT_RECEIPT_PASSES_REPLAY_GATE_0_TO_THE_test_GATE(tmp_path):
    env, log = _argv_env(tmp_path, mode="LIGHT")
    got, out = _receipt(tmp_path, env=env, name="light-replay")
    assert got.returncode == 0, got.stdout + got.stderr
    lines = log.read_text().splitlines()
    #: THE DENOMINATOR FIRST: a `make` that was never called would make every
    #: assertion below vacuously true, which is the empty-instrument shape.
    #: 647: the uv-cache check is the first `make` call, before any gate.
    assert [ln.split()[0] for ln in lines] == ["uv-cache-check", "lint", "test"], lines
    assert "test REPLAY_GATE=0" in lines, lines
    #: AND THE OVERRIDE IS ON EVERY INVOCATION, not only the one that reads it:
    #: one `make` call site carries both modes, and `make lint REPLAY_GATE=0`
    #: is `make lint`. A second call site per mode is how a gate list and a
    #: gate command drift apart.
    assert "lint REPLAY_GATE=0" in lines, lines
    text = (out / "receipt.txt").read_text()
    #: THE OMISSION, BY COUNT. The stub prints no collection line, so the
    #: receipt must say UNREAD rather than report a clean zero -- an absent
    #: count is not a zero, and that is the branch a stubbed run reaches.
    assert "replay-set UNREAD" in text, text
    assert "replay-set OUT OF SCOPE" not in text


def test_A_FULL_RECEIPT_STILL_RUNS_THE_REPLAY_INVOCATION(tmp_path):
    env, log = _argv_env(tmp_path, mode="FULL")
    got, out = _receipt(tmp_path, env=env, name="full-replay")
    assert got.returncode == 0, got.stdout + got.stderr
    lines = log.read_text().splitlines()
    assert [ln.split()[0] for ln in lines] == \
        ["uv-cache-check", "lint", "test", "test-overlay", "test-clock-span"], lines
    #: NO OVERRIDE ANYWHERE: FULL stops the engine by design, so the replay arm
    #: is the gate it was always meant to be. Asserted over EVERY line, because
    #: the defect this pins would be the flag leaking into the mode that wants
    #: the replays -- the complement of the LIGHT arm and the half a narrowing
    #: usually leaves unwritten.
    assert [ln for ln in lines if "REPLAY_GATE" in ln] == [], lines
    text = (out / "receipt.txt").read_text()
    assert "replay-set IN SCOPE" in text, text


def test_THE_MAKEFILE_IS_WHAT_DROPS_THE_SECOND_INVOCATION_and_only_the_second(tmp_path):
    """`make test REPLAY_GATE=0` against a recording `uv`: the real target, no pytest.

    The arms above assert the receipt's ARGUMENT; this one asserts what the
    argument DOES, in the one file that decides it. `UV` is the Makefile's own
    variable, so a stub passed as `UV=` records every invocation the recipe
    makes without a test being collected, let alone run -- which is also why
    this is cheap enough to be a unit arm rather than a receipt's finding.
    """
    rec = tmp_path / "uv-calls"
    uv = tmp_path / "uv"
    uv.write_text(NL.join([
        "#!/usr/bin/env bash",
        f'printf "%s\\n" "$*" >> {rec}',
        "exit 0",
    ]) + NL)
    uv.chmod(0o755)

    #: **298: THIS ARM'S OWN CALLER SET THE DEFAULT IT WAS MEASURING, SO BOTH
    #: CHANNELS ARE SCRUBBED.** GNU make puts a command-line variable assignment
    #: into the recipe's ENVIRONMENT *and* into MAKEFLAGS, and either one alone
    #: beats the Makefile's `REPLAY_GATE ?= 1`: an environment variable satisfies
    #: `?=`, and a MAKEFLAGS override outranks every assignment in the file. Under
    #: `tools/four_gates.sh`'s LIGHT branch (`make test REPLAY_GATE=0`) pytest
    #: inherits both, so the "default" call below read its CALLER's shape and the
    #: `default[1]` assertion redded every LIGHT receipt on both boxes (gx10-1's
    #: gates294b). Measured here on gx10-1 2026-10-29 under GNU Make 4.3: dropping
    #: REPLAY_GATE alone leaves the override in MAKEFLAGS and the nested recipe
    #: still sees 0, while MFLAGS is never read back from the environment. The
    #: LIGHT arm keeps passing `REPLAY_GATE=0` where the receipt puts it -- on the
    #: command line -- so the two arms still differ by the ARGUMENT and nothing
    #: else, and the Makefile is untouched by this fix.
    DROP = ("REPLAY_GATE", "MAKEFLAGS", "SHARDS")

    def calls(*extra, environ=None):
        rec.write_text("")
        src = os.environ if environ is None else environ
        #: 776: `SHARDS=1`, the one-process run, so the recording `uv` sees the
        #: suite's own invocation (a sharded run first COLLECTS through it, and a
        #: stub that collects nothing is a red collection, not a recipe).
        got = subprocess.run(["make", "-C", str(REPO), "test", f"UV={uv}", "SHARDS=1", *extra],
                             capture_output=True, text=True,
                             env={k: v for k, v in src.items() if k not in DROP})
        assert got.returncode == 0, got.stdout + got.stderr
        return [ln for ln in rec.read_text().splitlines() if "pytest" in ln], got.stdout

    default, out_default = calls()
    assert len(default) == 2, default
    assert '-m "not replay and not live"' in default[0] or \
           "-m not replay and not live" in default[0], default
    assert default[1].endswith("-m replay"), default
    assert "the replay gate, alone" in out_default

    light, out_light = calls("REPLAY_GATE=0")
    assert len(light) == 2, light
    #: THE SUITE IS UNCHANGED -- the fix drops an INVOCATION, it does not narrow
    #: the suite's own selector, and a reader has to be able to tell those apart.
    assert light[0] == default[0], (light, default)
    assert light[1].endswith("-m replay --collect-only"), light
    assert "replay gate OMITTED" in out_light
    assert "the replay gate, alone" not in out_light

    #: **THE SCRUB IS DRIVEN UNDER A CALLER THAT EXPORTED THE OVERRIDE**, not left
    #: to the receipt mode that happens to export one: a FULL receipt passes no
    #: override, so without this arm the fixed branch would go unexercised on
    #: exactly the receipts that are green today, and a bare `make test` by hand
    #: would read identically with the scrub removed. Dropping either name from
    #: `DROP` reds this, whoever the caller is.
    forced, out_forced = calls(environ={**os.environ, "REPLAY_GATE": "0",
                                        "MAKEFLAGS": " --no-print-directory -- REPLAY_GATE=0"})
    assert forced == default, (forced, default)
    assert "the replay gate, alone" in out_forced


# ===================================================================== 323
# **THE GATES THAT NEED THE ENGINE ARE NAMED SKIPPED WHERE THERE IS NO ENGINE.**
#
# The `live` set SENDS REQUESTS to the serving engine (`make test-live` is
# `pytest -q -m live --live`), and this receipt's line about it has always ended
# "`make test-live` runs the live set on purpose with the engine up (162)". On
# gx10-2 that sentence names a command that can never run: `docker inspect
# qwen38-flash` has never resolved there. The set is held back for a SECOND
# reason on that box and the receipt said nothing about it, so a reader of a
# gx10-2 receipt and a reader of a gx10-1 receipt drew the same conclusion from
# two different states.
#
# **THE LINE IS A READING OF THE BOX AND SO IS BOX-DEPENDENT BY DESIGN**, which
# is why both arms below pin the engine's state through `_stub_make`'s own
# `docker=` seam rather than inheriting whichever box runs the suite. That seam
# is 251's, built after nine arms in this file read the live `qwen38-flash`.


def test_323_THE_RECEIPT_NAMES_THE_ENGINE_DEPENDENT_SET_SKIPPED_WITH_ITS_REASON(tmp_path):
    env = _stub_make(tmp_path, mode="FULL", docker=DOCKER_NO_CONTAINER)
    got, out = _receipt(tmp_path, env=env, name="eng-absent")
    assert got.returncode == 0, got.stdout + got.stderr
    text = (out / "receipt.txt").read_text()
    flat = " ".join(text.split())
    #: THE SET, BY NAME, AND THE REASON IN THE SAME LINE.
    assert "live-set SKIPPED: no engine on this box" in flat, text
    #: THE EVIDENCE IS THE READING, not the box's name: `docker inspect` is
    #: what was asked and its answer is what the line carries.
    assert "docker inspect" in flat, text
    assert "qwen38-flash" in flat, text
    #: AND THE HEADER CARRIES THE DECISION, so the skip and the outage agree.
    assert "engine: ABSENT" in flat, text


def test_323_WHERE_THE_ENGINE_IS_PRESENT_THE_LIVE_SET_IS_NOT_CALLED_SKIPPED(tmp_path):
    """**THE COMPLEMENT, WHICH IS gx10-1.** Its live set is deselected by the
    selector and runnable by `make test-live`; calling it skipped for want of an
    engine would be a false reading in the other direction."""
    env = _stub_make(tmp_path, mode="FULL", docker=DOCKER_STOPPED)
    got, out = _receipt(tmp_path, env=env, name="eng-present")
    assert got.returncode == 0, got.stdout + got.stderr
    text = (out / "receipt.txt").read_text()
    flat = " ".join(text.split())
    assert "live-set SKIPPED" not in flat, text
    assert "engine: PRESENT" in flat, text
    #: AND THE REPLAY ARM'S OWN CLAUSE STILL READS AS IT DID: FULL stops the
    #: engine before its gates HERE, and that is true only where there is one.
    assert "replay-set IN SCOPE" in text, text


def test_323_THE_REPLAY_CLAUSE_DOES_NOT_CLAIM_AN_OUTAGE_ON_A_BOX_WITH_NO_ENGINE(tmp_path):
    """`replay-set IN SCOPE: this receipt is FULL, which stops the engine before
    its gates` is FALSE on gx10-2 -- nothing was stopped, because there is
    nothing there to stop. The arm runs either way; the reason it is unopposed
    is different, and the line must say which."""
    env = _stub_make(tmp_path, mode="FULL", docker=DOCKER_NO_CONTAINER)
    _got, out = _receipt(tmp_path, env=env, name="eng-absent-replay")
    flat = " ".join((out / "receipt.txt").read_text().split())
    assert "replay-set IN SCOPE" in flat, flat
    assert "NO ENGINE ON THIS BOX" in flat, (
        "the receipt still claims the engine was stopped before its gates on a "
        "box where no container exists:\n" + flat)


def test_323_WITH_NO_DOCKER_AT_ALL_THE_READING_SAYS_SO_AND_IS_NOT_AN_ABSENT_CONTAINER(tmp_path):
    """**TWO READINGS, NOT ONE**, which is 251's finding one level along: a
    reader told "no such container" on a box with no daemon goes hunting a
    container; a reader told "no docker" on gx10-2 installs something that is
    already installed."""
    env = _no_docker_env(tmp_path, mode="FULL")
    _got, out = _receipt(tmp_path, env=env, name="eng-no-docker")
    flat = " ".join((out / "receipt.txt").read_text().split())
    assert "engine: ABSENT" in flat, flat
    assert "no docker on this box" in flat, flat
    assert "no such container" not in flat.lower(), flat


# ================== 421: A FULL RECEIPT IN TWO PHASES, AROUND THE ENGINE STOP
#
# 414's receipt on gx10-1 (2026-11-09) held lint, test, test-orders and test-clock
# -- about 107 minutes -- inside the engine-down window for the sake of two replay
# invocations of about 80 s each. `--phase engine-free` runs the four with the
# replay invocations omitted (REPLAY_GATE=0) and declares no outage; `--phase
# window` runs `make test-replay` alone. Each arm below is seen to fail on
# origin/main 9f78818b, where `--phase` is an unknown flag (exit 2).


def test_421_THE_ENGINE_FREE_PHASE_OMITS_ONLY_THE_REPLAY_INVOCATIONS(tmp_path):
    env, log = _argv_env(tmp_path, mode="FULL")
    got, out = _receipt(tmp_path, "--phase", "engine-free", env=env, name="ef")
    assert got.returncode == 0, got.stdout + got.stderr
    lines = log.read_text().splitlines()
    assert [ln.split()[0] for ln in lines] == \
        ["uv-cache-check", "lint", "test", "test-overlay", "test-clock-span"], lines
    assert "test REPLAY_GATE=0" in lines, lines
    assert not any(ln.startswith("test-orders") for ln in lines), lines
    text = (out / "receipt.txt").read_text()
    assert "\nphase: engine-free" in text, text
    assert "replay-set IN THE WINDOW PHASE" in text, text
    assert "test-replay" not in [ln.split()[0] for ln in lines], lines


def test_421_THE_WINDOW_PHASE_RUNS_THE_REPLAY_ARMS_ALONE(tmp_path):
    env, log = _argv_env(tmp_path, mode="FULL")
    got, out = _receipt(tmp_path, "--phase", "window", env=env, name="win")
    assert got.returncode == 0, got.stdout + got.stderr
    lines = log.read_text().splitlines()
    #: 647: the replay overlays' cache check, then the one gate.
    assert lines == ["uv-cache-check UV_CACHE_WHEEL=0 UV_CACHE_OVERLAY=0 UV_CACHE_REPLAY=1",
                     "test-replay"], lines
    text = (out / "receipt.txt").read_text()
    assert "\nphase: window" in text, text
    assert re.search(r"^GATE test-replay exit 0 ", text, re.M), text
    assert "midgate: NOT SAMPLED in the window phase" in text, text
    assert re.search(r"^RECEIPT end .* sum-of-exits 0 over 1 gates: test-replay 0$",
                     text, re.M), text


def test_421_NO_PHASE_IS_THE_FIVE_GATES_IN_ONE_RUN_WITH_NO_PHASE_LINE(tmp_path):
    """The pre-421 shape is kept for a direct call (gx10-2's own FULL receipts),
    and its ABSENT phase line is how `window_budget.py` knows to read the replay
    invocations out of its test.log and test-orders.log."""
    env, log = _argv_env(tmp_path, mode="FULL")
    got, out = _receipt(tmp_path, env=env, name="whole")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "\nphase:" not in (out / "receipt.txt").read_text()


def test_421_A_PHASE_UNDER_LIGHT_IS_REFUSED_BEFORE_ANY_GATE(tmp_path):
    env, log = _argv_env(tmp_path, mode="LIGHT")
    got, out = _receipt(tmp_path, "--phase", "window", env=env, name="lp")
    assert got.returncode == 2, got.stdout + got.stderr
    assert "this span classifies LIGHT" in got.stdout
    assert not log.exists(), "a gate ran under a refused phase"


def test_421_THE_ENGINE_FREE_PHASE_REFUSES_A_DECLARED_OUTAGE(tmp_path):
    #: `_stub_make` by name: an `--engine-outage` site plants its own container
    #: (`test_EVERY_OUTAGE_SITE_IN_THIS_FILE_PLANTS_ITS_OWN_CONTAINER`).
    log = tmp_path / "make-argv-efo"
    env = {**_stub_make(tmp_path, mode="FULL"), "MAKE_ARGV": str(log)}
    got, out = _receipt(tmp_path, "--window-minutes", "70", "--engine-outage", "tier-a",
                        "--phase", "engine-free", env=env, name="efo")
    assert got.returncode == 2, got.stdout + got.stderr
    assert "declared on the ENGINE-FREE phase" in got.stdout
    assert not log.exists()


def test_421_AN_UNKNOWN_PHASE_IS_A_USAGE_REFUSAL(tmp_path):
    env, log = _argv_env(tmp_path, mode="FULL")
    got, _ = _receipt(tmp_path, "--phase", "all", env=env, name="bad")
    assert got.returncode == 2 and "usage: --phase engine-free|window" in got.stdout
    assert not log.exists()


def test_421_THE_MAKEFILE_HAS_THE_WINDOW_TARGET_AND_THE_ORDERS_KNOB():
    """`make -n`, so the recipes are the Makefile's own text expanded, not a
    re-spelling: `test-replay` is two `-m replay` invocations and nothing else,
    and `test-orders REPLAY_GATE=0` omits its trailing replay invocation."""
    mk = pathlib.Path(__file__).resolve().parents[1] / "Makefile"
    rep = subprocess.run(["make", "-n", "-f", str(mk), "test-replay", "UV=uv"],
                         capture_output=True, text=True)
    assert rep.returncode == 0, rep.stderr
    assert rep.stdout.count("uv run pytest -q -rs -m replay") == 2, rep.stdout
    assert "not replay" not in rep.stdout
    orders = subprocess.run(["make", "-n", "-f", str(mk), "test-orders", "UV=uv",
                             "PY=python3", "REPLAY_GATE=0"],
                            capture_output=True, text=True)
    assert orders.returncode == 0, orders.stderr
    #: the recipe is one shell `if`; under REPLAY_GATE=0 its condition is false
    assert 'if [ "0" = 1 ]' in orders.stdout, orders.stdout


# ====================================================================== 399
#: THE ENGINE'S NAME COMES FROM THE PIN: `tier-a` maps to the container
#: `BRAIN_ENGINE_CONTAINER` names, never to a literal.


def test_399_TIER_A_IS_THE_PINNED_CONTAINER(tmp_path):
    pin = tmp_path / "gemma.env"
    pin.write_text("BRAIN_TOKEN=decoy\nBRAIN_ENGINE_CONTAINER=gemma4-a4b\n")
    env = {**_stub_make(tmp_path), "BRAIN_ENV_FILE": str(pin),
           "CENSUS_CALLS": str(tmp_path / "c399")}
    got, _out = _outage_receipt(
        tmp_path, env, "--window-minutes", "70", "--engine-outage", "tier-a",
        "--grid-at", CLEAR_AT, name="pin399")
    recorded = _docker_calls(tmp_path).read_text()
    assert "gemma4-a4b" in recorded and "qwen38-flash" not in recorded, recorded
    assert got.returncode == 0, got.stdout + got.stderr
    assert "tier-a verified stopped (gemma4-a4b" in got.receipt, got.receipt


def test_399_NO_PIN_REFUSES_BEFORE_ANY_GATE_RUNS(tmp_path):
    env = {**_stub_make(tmp_path), "BRAIN_ENV_FILE": str(tmp_path / "absent.env"),
           "CENSUS_CALLS": str(tmp_path / "c399")}
    got, out = _outage_receipt(
        tmp_path, env, "--window-minutes", "70", "--engine-outage", "tier-a",
        "--grid-at", CLEAR_AT, name="nopin399")
    assert got.returncode == 89, got.stdout + got.stderr
    assert "BRAIN_ENGINE_CONTAINER" in got.stdout + got.stderr
    assert not _docker_calls(tmp_path).exists(), _docker_calls(tmp_path).read_text()
    assert not list(out.glob("*.log")) if out.exists() else True


# ====================================================================== 647
#: A GATE DOES NOT NEED THE INTERNET. gates638c2 (gx10-1) lost three
#: stages to a dropped uplink: `test-overlay` and the body-wheel test asked
#: pypi.org for an index page and died on "dns error", and `test-clock` called
#: the wheel test a CALENDAR FINDING. The stages now resolve offline from the uv
#: cache; `make uv-cache-check` proves the cache before gate 1 (exit 88 and the
#: fill command when a piece is missing); a red gate whose own log shows a dns
#: failure is labelled NETWORK, and a receipt whose every red is NETWORK exits 87.

OVERLAY_DNS_LOG = (
    "error: Request failed after 3 retries in 8.0s\n"
    "  Caused by: Failed to fetch: `https://pypi.org/simple/opencv-python-headless/`\n"
    "  Caused by: dns error\n"
    "  Caused by: failed to lookup address information: Temporary failure in "
    "name resolution\n")


def _stub_make_647(tmp_path, *, outputs: dict[str, tuple[str, int]], mode="FULL"):
    """`make` answering per target: `outputs[target] = (text, rc)`, every other
    target `1 passed` and 0, every call's argv recorded. Returns (env, argv log).

    The target is the first non-option word, so `make uv-cache-check
    UV_CACHE_OVERLAY=1` is keyed `uv-cache-check`.
    """
    env = _stub_make(tmp_path, mode=mode)
    log = tmp_path / "make-argv-647"
    stub = tmp_path / "bin" / "make"
    body = ["#!/usr/bin/env bash",
            f'printf "%s\\n" "$*" >> {_shq(str(log))}',
            't=""; for a in "$@"; do case "$a" in -*|*=*) ;; *) t=$a; break ;; esac; done',
            'case "$t" in']
    for target, (text, rc) in outputs.items():
        body += [f"  {target}) printf '%s' {_shq(text)}; exit {rc} ;;"]
    body += ["esac", "echo '1 passed in 0.01s'", "exit 0"]
    stub.write_text(NL.join(body) + NL)
    stub.chmod(0o755)
    return env, log


def test_647_A_MISSING_CACHE_PIECE_REFUSES_AT_88_BEFORE_LINT_WITH_THE_FILL_COMMAND(tmp_path):
    env, argv = _stub_make_647(tmp_path, outputs={"uv-cache-check": (
        "uv-cache: MISSING hatchling (the body wheel's build backend) -- "
        "hatchling was not found in the cache\n"
        "uv-cache: OK overlay opencv-python-headless==5.0.0.93 (offline)\n", 2)})
    got, out = _receipt(tmp_path, env=env, name="cache647")
    assert got.returncode == 88, got.stdout + got.stderr
    calls = argv.read_text().splitlines()
    assert calls == ["uv-cache-check UV_CACHE_WHEEL=1 UV_CACHE_OVERLAY=1 UV_CACHE_REPLAY=1"], (
        "the cache check must be the FIRST make call and nothing may follow a "
        f"refusal: {calls}")
    text = (out / "receipt.txt").read_text()
    refused = [ln for ln in text.splitlines() if ln.startswith("REFUSED (exit 88)")]
    assert len(refused) == 1, text
    assert "hatchling" in refused[0] and "make uv-cache-fill" in refused[0], refused
    assert "UV_NO_SYNC=1" in refused[0], refused
    assert "RECEIPT void" in text and "exit 88" in text, text
    assert "GATE " not in text, text
    #: and the one line reaches the caller's log, not only the receipt
    assert refused[0] in got.stdout, got.stdout


def test_647_LIGHT_CHECKS_THE_WHEEL_AND_NOT_THE_OVERLAY_IT_DOES_NOT_RUN(tmp_path):
    env, argv = _stub_make_647(tmp_path, outputs={}, mode="LIGHT")
    got, _out = _receipt(tmp_path, env=env, name="light647")
    assert got.returncode == 0, got.stdout + got.stderr
    calls = argv.read_text().splitlines()
    assert calls[0] == "uv-cache-check UV_CACHE_WHEEL=1 UV_CACHE_OVERLAY=0 UV_CACHE_REPLAY=0", calls


def test_647_A_GATE_THAT_DIED_ON_DNS_IS_NETWORK_AND_THE_RECEIPT_EXITS_87(tmp_path):
    env, _argv = _stub_make_647(tmp_path, outputs={
        "test-overlay": (OVERLAY_DNS_LOG, 2)})
    got, out = _receipt(tmp_path, env=env, name="net647")
    text = (out / "receipt.txt").read_text()
    assert got.returncode == 87, got.stdout + got.stderr + text
    assert "GATE test-overlay exit 2" in text, text
    assert "  NETWORK test-overlay: " in text, text
    assert "NOT a test failure" in text, text
    assert "network: NETWORK in test-overlay -- 1 of 1 red gate(s)" in text, text
    assert "sum-of-exits 2" in text, text


def test_647_A_REAL_RED_BESIDE_A_NETWORK_GATE_IS_RED_AND_BOTH_ARE_NAMED(tmp_path):
    env, _argv = _stub_make_647(tmp_path, outputs={
        "test-overlay": (OVERLAY_DNS_LOG, 2),
        "test": ("FAILED tests/t.py::test_x - assert 1 == 2\n", 2)})
    got, out = _receipt(tmp_path, env=env, name="mixed647")
    text = (out / "receipt.txt").read_text()
    assert got.returncode == 1, got.stdout + got.stderr + text
    assert "  NETWORK test-overlay: " in text, text
    assert "  NETWORK test:" not in text, text
    assert "1 of 2 red gate(s)" in text, text


def test_647_A_RED_GATE_WITHOUT_NETWORK_EVIDENCE_IS_NOT_LABELLED(tmp_path):
    env, _argv = _stub_make_647(tmp_path, outputs={
        "test-overlay": ("FAILED tests/rules/test_perception_sev.py::t - x\n", 2)})
    got, out = _receipt(tmp_path, env=env, name="plain647")
    text = (out / "receipt.txt").read_text()
    assert got.returncode == 1, text
    assert "NETWORK" not in text, text


def test_647_THE_OFFLINE_STAGES_CARRY_THE_FLAG_IN_THE_COMMAND():
    """`make -n` prints each recipe without running it: no uv, no network."""
    def recipe(target: str) -> str:
        got = subprocess.run(["make", "-n", "-C", str(REPO), target, "UV=uv"],
                             capture_output=True, text=True)
        assert got.returncode == 0, got.stderr
        return got.stdout

    overlay = recipe("test-overlay")
    assert "uv run --offline --with opencv-python-headless==" in overlay, overlay
    check = recipe("uv-cache-check")
    assert "uv build --offline --wheel" in check, check
    assert "uv run --offline --with opencv-python-headless==" in check, check
    fill = recipe("uv-cache-fill")
    assert "--offline" not in fill, fill  # the one command that runs online
    assert "uv build --wheel" in fill and "uv run --with opencv-python-headless==" in fill


def test_647_THE_PHASES_ASK_FOR_THE_PIECES_THEIR_GATES_USE(tmp_path):
    """Window: the replay overlays only. Engine-free: the wheel and the cv2
    overlay, no replay (REPLAY_GATE=0). Seen to fail before the fold-in, when
    the window phase asked nothing and the replay overlays had no check."""
    env, argv = _stub_make_647(tmp_path, outputs={})
    got, _out = _receipt(tmp_path, "--phase", "window", env=env, name="w647")
    assert got.returncode == 0, got.stdout + got.stderr
    assert argv.read_text().splitlines()[0] == \
        "uv-cache-check UV_CACHE_WHEEL=0 UV_CACHE_OVERLAY=0 UV_CACHE_REPLAY=1"
    argv.unlink()
    got, _out = _receipt(tmp_path, "--phase", "engine-free", env=env, name="ef647")
    assert got.returncode == 0, got.stdout + got.stderr
    assert argv.read_text().splitlines()[0] == \
        "uv-cache-check UV_CACHE_WHEEL=1 UV_CACHE_OVERLAY=1 UV_CACHE_REPLAY=0"


def test_647_A_REPLAY_PIECE_MISSING_IN_THE_WINDOW_PHASE_REFUSES_88(tmp_path):
    env, argv = _stub_make_647(tmp_path, outputs={"uv-cache-check": (
        "uv-cache: MISSING tensorrt-cu13-bindings==11.3.0.99 (the perception "
        "replay overlays: --with tensorrt==11.3.0.99) -- needs to be downloaded\n", 2)})
    got, out = _receipt(tmp_path, "--phase", "window", env=env, name="wmiss647")
    assert got.returncode == 88, got.stdout + got.stderr
    assert argv.read_text().splitlines() == [
        "uv-cache-check UV_CACHE_WHEEL=0 UV_CACHE_OVERLAY=0 UV_CACHE_REPLAY=1"]
    assert "lacks tensorrt-cu13-bindings==11.3.0.99" in got.stdout, got.stdout


# ------------------------------------------ 661: the room, the temp tree, the end
#
# 2026-11-27 12:19Z gx10-2's root filled during a gate whose pytest tree sat in
# /tmp on that filesystem; the voice failed on the full disk at 15:22Z and the
# gate's exit 1 was read by nobody for nine hours (`docs/rules/incidents.md`).


def _df_target(path: pathlib.Path) -> str:
    out = subprocess.run(["df", "--output=target", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return out.splitlines()[-1].strip()


def _room_env(tmp_path, free_bytes=None, **extra):
    roots = tmp_path / "roots"
    roots.mkdir(exist_ok=True)
    env = {**_stub_make(tmp_path), "GATE_TMP_ROOTS": str(roots),
           "MAKE_TMPDIR_LOG": str(tmp_path / "tmpdirs.log"), **extra}
    if free_bytes is not None:
        env["GATE_ROOM_FREE_BYTES"] = str(free_bytes)
    return env, roots


def test_661_A_GATE_WITH_TOO_LITTLE_ROOM_ENDS_REFUSED_IN_ITS_FIRST_SECONDS(tmp_path):
    """**THE FILESYSTEM AND THE FIGURE NAMED, NOTHING RUN, NOTHING CREATED.**

    The free figure is faked through the gate's one test seam (no disk is filled);
    the filesystem is df's own, so the refusal must name the real mount."""
    env, roots = _room_env(tmp_path, free_bytes=1_000_000_000)
    import time as _t
    t0 = _t.monotonic()
    got, out = _receipt(tmp_path, env=env, name="room")
    took = _t.monotonic() - t0
    text = got.stdout + got.stderr
    assert got.returncode == 86, text
    assert took < 20, f"the refusal took {took:.1f}s -- it is a first-seconds check"
    assert f"REFUSED (exit 86): filesystem {_df_target(tmp_path)} has 1.0 GB free" in text, text
    assert "FAKED" in text, text
    assert not out.exists(), "a refused gate created its output directory"
    assert not (tmp_path / "tmpdirs.log").exists(), "a refused gate ran make"
    assert list(roots.iterdir()) == [], list(roots.iterdir())
    last = got.stdout.strip().splitlines()[-1]
    assert last.startswith("GATE_END gate=four_gates "), last
    assert " exit=86 class=REFUSED " in last, last


def test_661_A_GATE_WITH_ROOM_IS_NOT_REFUSED_AND_SAYS_ITS_ROOM(tmp_path):
    """The other side of the floor: one byte over it proceeds."""
    floor = int(subprocess.run(
        ["bash", "-c", f". {REPO}/tools/gate_room.sh; echo $GATE_ROOM_FLOOR_BYTES"],
        capture_output=True, text=True, check=True).stdout)
    env, _ = _room_env(tmp_path, free_bytes=floor + 1)
    got, out = _receipt(tmp_path, env=env, name="roomy")
    assert got.returncode != 86, got.stdout + got.stderr
    assert "room: room " in got.stdout, got.stdout
    assert out.is_dir()


@pytest.mark.parametrize("red_gate", [None, "test"])
def test_661_THE_TEMP_TREE_IS_THE_GATES_OWN_AND_IS_GONE_AFTER_A_GREEN_AND_A_RED(
        tmp_path, red_gate):
    """**EVERY GATE SAW ONE TMPDIR, NAMED FOR THIS RUN, AND IT IS GONE AT THE END.**

    The stub `make` writes a file into the TMPDIR it was handed, so the tree is
    a real one with content when the gate removes it."""
    env, roots = _room_env(tmp_path, free_bytes=10**15)
    env = {**env, **{k: v for k, v in _stub_make(tmp_path, red_gate=red_gate).items()
                     if k == "PATH"}}
    got, out = _receipt(tmp_path, env=env, name=f"tt-{red_gate}")
    assert got.returncode == (0 if red_gate is None else 1), got.stdout + got.stderr
    seen = set((tmp_path / "tmpdirs.log").read_text().split())
    assert len(seen) == 1, seen
    tree = pathlib.Path(seen.pop())
    assert tree.parent == roots and tree.name.startswith("hg-fg-"), tree
    #: SHORT: a unix socket under the tree is capped at 107 bytes (661 measured
    #: two arms failing `AF_UNIX path too long` under a 39-char TMPDIR).
    assert len(tree.name) <= 13, tree.name  # hg-xx- + a pid of up to 7 digits
    assert not tree.exists(), f"the gate left its temp tree {tree}"
    assert list(roots.iterdir()) == [], list(roots.iterdir())
    assert f"temp tree {tree} removed" in got.stdout, got.stdout
    last = got.stdout.strip().splitlines()[-1]
    want = "class=GREEN first_red=-" if red_gate is None else "class=RED first_red=x"
    assert last.startswith("GATE_END gate=four_gates ") and want in last, last
    assert (out / "gate-end.txt").read_text().strip() == last


def test_661b_A_GATE_TIMED_OUT_MID_SUITE_ENDS_VOID_AND_NON_ZERO(tmp_path):
    """**A KILLED GATE IS NEVER GREEN** (2026-11-29, push_gate's `--land` printed
    `exit=0 class=GREEN` after a TERM). `timeout` stops this gate while its
    `make test` hangs: the end line is VOID at 143, the temp tree still removed.

    FAILS on the pre-fix hook, measured: `exit=0 class=GREEN` in gate-end.txt
    while the process exited 143 -- the land's false GREEN, in this gate too."""
    env, roots = _room_env(tmp_path, free_bytes=10**15, MAKE_SLEEP_GATE="test")
    script, root = _sandbox(tmp_path)
    out = tmp_path / "killed"
    got = subprocess.run(["timeout", "--preserve-status", "10", "bash", str(script), str(out)],
                         capture_output=True, text=True, cwd=root, env=env)
    text = got.stdout + got.stderr
    assert got.returncode == 143, (got.returncode, text)
    #: Stopped inside the receipt block, so the end line lands where that block's
    #: stdout goes (receipt.txt), and in gate-end.txt as on every ending.
    last = (out / "gate-end.txt").read_text().strip()
    assert last.startswith("GATE_END gate=four_gates ") and " exit=143 class=VOID " in last, last
    assert (out / "receipt.txt").read_text().strip().splitlines()[-1] == last
    assert "class=GREEN" not in text + (out / "receipt.txt").read_text(), text
    assert list(roots.iterdir()) == [], list(roots.iterdir())


def test_661_A_REFUSAL_OVER_AN_OCCUPIED_ARCHIVE_WRITES_NO_END_FILE_INTO_IT(tmp_path):
    env, _ = _room_env(tmp_path, free_bytes=10**15)
    occupied = tmp_path / "occ"
    occupied.mkdir()
    (occupied / "test.log").write_text("a previous run's" + NL)
    got, _ = _receipt(tmp_path, env=env, name="occ")
    assert got.returncode == 93, got.stdout
    assert sorted(p.name for p in occupied.iterdir()) == ["test.log"]
    assert "GATE_END gate=four_gates" in got.stdout.strip().splitlines()[-1]


def test_661_THE_TEMP_ROOT_SKIPS_RAM_AND_TAKES_THE_MOST_ROOM():
    """tmpfs is memory, not room: a gate tree there is memory pressure."""
    if not pathlib.Path("/dev/shm").is_dir():
        pytest.skip("no /dev/shm on this box")
    got = subprocess.run(
        ["bash", "-c", f". {REPO}/tools/gate_room.sh; GATE_TMP_ROOTS='/dev/shm /var/tmp' "
                       "gate_tmp_choose; echo CHOSE=$GATE_TMP_ROOT"],
        capture_output=True, text=True)
    fstype = subprocess.run(["df", "--output=fstype", "/dev/shm"], capture_output=True,
                            text=True).stdout.split()[-1]
    if fstype == "tmpfs":
        assert "RAM and not room, skipped" in got.stdout, got.stdout
        assert "CHOSE=/var/tmp" in got.stdout, got.stdout


def _dead_pid() -> int:
    """A pid that is not alive: a child that has exited and been reaped."""
    p = subprocess.Popen(["true"])
    p.wait()
    return p.pid


def test_661_A_GATE_SWEEPS_ITS_OWN_DEAD_TREES_AND_NOTHING_ELSE(tmp_path):
    """**A SIGKILLed run never reaches its EXIT trap**, so its tree would sit in
    /tmp for the next gate to trip on. At its start the gate removes every tree of
    its OWN naming whose pid is dead, listing each by path; a live pid's tree,
    another gate's label and a name that is not `hg-*` all stay."""
    env, roots = _room_env(tmp_path, free_bytes=10**15)
    dead = _dead_pid()
    stale = roots / f"hg-fg-{dead}"
    (stale / "pytest-of-x" / "pytest-0").mkdir(parents=True)
    (stale / "pytest-of-x" / "pytest-0" / "f").write_text("x")
    live = roots / f"hg-fg-{os.getpid()}"
    live.mkdir()
    other = roots / f"hg-ld-{dead}"
    other.mkdir()
    stranger = roots / "pytest-of-ryan"
    stranger.mkdir()
    oddname = roots / f"hg-fg-{dead}x"
    oddname.mkdir()
    got, _ = _receipt(tmp_path, env=env, name="sweep")
    assert got.returncode == 0, got.stdout + got.stderr
    assert not stale.exists(), got.stdout
    assert f"stale sweep: removing {stale} " in got.stdout, got.stdout
    assert f"stale sweep: {live} KEPT" in got.stdout, got.stdout
    assert live.is_dir() and other.is_dir() and stranger.is_dir() and oddname.is_dir()
    assert "stale sweep: 1 stale hg-fg-* tree(s) removed" in got.stdout, got.stdout
