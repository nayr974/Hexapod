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

import os
import pathlib
import re
import subprocess

import pytest

NL = chr(10)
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
    stub = tmp_path / "bin"
    stub.mkdir()
    (stub / "make").write_text(NL.join([
        "#!/usr/bin/env bash",
        "echo '1 passed in 0.01s'",
        "exit 0",
    ]) + NL)
    (stub / "make").chmod(0o755)
    out = tmp_path / "receipt-out"
    env = {**os.environ, "PATH": f"{stub}:{os.environ['PATH']}"}
    got = subprocess.run(["bash", str(SCRIPT), str(out)], capture_output=True,
                         text=True, cwd=REPO, env=env)
    assert got.returncode == 0, got.stdout + got.stderr
    receipt = out / "receipt.txt"
    assert receipt.is_file(), f"no receipt written to {out}"
    text = receipt.read_text()

    #: THE FOUR GATES EACH APPEAR ONCE, by name, which is what the loop is for.
    for gate in ("lint", "test", "test-orders", "test-clock"):
        assert text.count(f"GATE {gate} exit ") == 1, (gate, text)
    assert "RECEIPT start " in text and "RECEIPT end " in text
    assert "sum-of-exits 0" in text
    #: THE TREE ID, not only the commit: a message amend churns the hash after the
    #: gates have run, and the tree is what was tested.
    assert "TREE " in text and "HEAD " in text
    #: AND THE NVRM ROWS, each with its own denominator and no duplicated label.
    assert "since-mechanism-check:" in text
    assert "nvrm-prior-hour nvrm=" in text, "the label is duplicated or missing"
    assert "nvrm-prior-hour prior-hour" not in text
    #: Each gate's own whole log is kept, because a summary is for the message and
    #: never the record (CLAUDE.md: a tail -8 once lost a replay's assertion).
    for gate in ("lint", "test", "test-orders", "test-clock"):
        assert (out / f"{gate}.log").is_file(), gate


def _stub_make(tmp_path, *, red_gate=None):
    """`make` on PATH, exiting 2 for one named gate and 0 for the rest.

    The gate name is `$1`, so one stub drives the green receipt and every red
    one, and the caller names which gate fails rather than the stub deciding.
    """
    stub = tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    body = ["#!/usr/bin/env bash", "echo '1 passed in 0.01s'"]
    if red_gate is not None:
        body += [f'if [ "$1" = "{red_gate}" ]; then echo "FAILED x"; exit 2; fi']
    body += ["exit 0"]
    (stub / "make").write_text(NL.join(body) + NL)
    (stub / "make").chmod(0o755)
    return {**os.environ, "PATH": f"{stub}:{os.environ['PATH']}"}


@pytest.mark.parametrize("red_gate", ["lint", "test", "test-orders", "test-clock"])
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
    got = subprocess.run(["bash", str(SCRIPT), str(out)], capture_output=True,
                         text=True, cwd=REPO, env=env)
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
