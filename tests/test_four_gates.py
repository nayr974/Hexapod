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

import pathlib
import re
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tools" / "four_gates.sh"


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
    """
    text = SCRIPT.read_text()
    assert "/home/" not in text, [ln for ln in text.splitlines() if "/home/" in ln]
    assert "BASH_SOURCE" in text, "the root is not derived from the file's own location"
    assert "pyproject.toml" in text, "the derived root is not checked"


def test_IT_RUNS_FROM_ANY_CWD_which_is_what_the_derivation_buys(tmp_path):
    """Driven from a directory that is not the repo, because a derivation that is only
    exercised from the repo root is a derivation nobody has tested."""
    got = subprocess.run(["bash", str(SCRIPT), "--nvrm-self-test"],
                         capture_output=True, text=True, cwd=tmp_path)
    assert got.returncode == 0, got.stdout + got.stderr
    assert "OK: the bound is live" in got.stdout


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


def test_DRIVEN_NEGATIVE_a_live_bound_over_a_quiet_window(nvrm_total):
    """Zero NVRM with a NON-ZERO line total: the window really was quiet, rather than
    the bound being broken. The window's start is DERIVED from the last NVRM line's own
    stamp, never typed -- a literal date here would be the stamp a clock walks past,
    which `make test-clock` exists to find (task 112 C.10)."""
    if nvrm_total == 0:
        pytest.skip("no NVRM lines on this box to bound a window after")
    stamped = subprocess.run(
        ["journalctl", "-k", "-q", "-o", "short-unix"],
        capture_output=True, text=True)
    hits = [ln for ln in stamped.stdout.splitlines() if "NVRM" in ln]
    assert hits, "NVRM lines exist under -o cat but not under -o short-unix"
    last = float(hits[-1].split()[0])
    got = sh("--nvrm-window", f"@{int(last) + 60}", "after-the-last")
    assert got.returncode == 0, got.stderr
    row = parse(got.stdout)
    assert int(row["nvrm"]) == 0, "a window after the last NVRM line must hold none"
    assert int(row["kernel-lines"]) > 0, (
        "and the window must hold OTHER lines, or this zero is a broken bound "
        "wearing the same face as a quiet box")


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
