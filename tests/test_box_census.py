"""`tools/box_census.sh`: the matcher, driven, including the `-m pytest` blind spot.

WHY THIS FILE EXISTS. The census lived outside the repo (as
`~/bench-archive/130/box-census.sh`) and was called by hand from each night's
receipt. Unversioned and undiffable, it kept one blind spot for its whole life:
`python -m pytest` was invisible, because in the `-m` form argv[1] is `-m` and
`pytest` is argv[2], so neither the argv[0] nor the argv[1] test could see it.
A FAILED `python3 -m pytest` has the same shape, so a census taken either side
of two such invocations reads clean twice and the receipt between them claims a
quiet box it never had.

THE TEST DRIVES THE MATCHER; IT DOES NOT RE-IMPLEMENT IT. Every case below runs
`tools/box_census.sh --stdin` as a subprocess and asserts on its output. There
is no copy of the awk here: a test that re-implemented the matcher would agree
with itself about the bug (2026-09-26's eleven console readers, green against
fixtures that shared the reader's own invented spelling).

NO TEST HERE SPAWNS A REAL PYTEST, and that is a rule and not an omission. A
live `python -m pytest` is precisely what every other census on this box is
looking for, so a test that started one would void whatever receipt was running
at the time. The input is `ps`-shaped TEXT, captured from this box's real
`ps -eo pid=,ppid=,etimes=,args=` output (the forged-argv probe of 2026-10-03,
which used a C `sleep()` with `exec -a` and ran no pytest either).

The matcher is also exercised against the shapes it must NOT match, because
excluding them is the other half of its job: the live perception unit is
excluded BY SHAPE (it never carries `--replay`), and a whole-line grep for
"pytest" once matched the census's own author. The `-m` fix re-introduced a
weaker form of that same fault and it is kept here as a case of its own --
`ps -eo args=` is a FLAT STRING, so awk's fields are not argv entries and an
unanchored scan reads inside `bash -c '...'`. See
`test_a_shell_whose_argument_contains_a_pytest_command_is_not_matched`.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

CENSUS = Path(__file__).resolve().parents[1] / "tools" / "box_census.sh"


def census(*ps_lines: str) -> list[str]:
    """Run the tracked matcher over `ps`-shaped lines. Returns matched lines.

    Loaded by PATH from `parents[1]/tools/`, the idiom every `tools/` test here
    uses, so a run in a worktree exercises THAT worktree's census and not the
    live tree's (`PYTHONPATH=tools` once made a whole gate test the live tree).
    """
    done = subprocess.run(
        [str(CENSUS), "--stdin"],
        input="\n".join(ps_lines) + ("\n" if ps_lines else ""),
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert done.returncode == 0, f"census exited {done.returncode}: {done.stderr}"
    assert done.stderr == "", f"census wrote to stderr: {done.stderr!r}"
    return [line for line in done.stdout.splitlines() if line.strip()]


def ps_line(*argv: str, pid: int = 99001, ppid: int = 1, etimes: int = 42) -> str:
    """One `ps -eo pid=,ppid=,etimes=,args=` row. The three leading columns are
    the real format's, because the matcher reads argv from $4 and an off-by-one
    in the column count is the whole failure mode it is being tested for."""
    return f"{pid:>7} {ppid:>7} {etimes:>6} " + " ".join(argv)


VENV = "/home/ryan/Repos/Hexapod/.venv/bin"

#: THE FOUR FORMS FROM THE BRIEF plus the `-m` variants, each with the verdict
#: the matcher must reach. The first three passed before the fix; the fourth is
#: the blind spot, and the fifth and sixth are the same bug wearing other hats.
#: Measured against real `ps` with forged argv on gx10-1, 2026-10-03.
MATCHING_FORMS = [
    pytest.param([f"{VENV}/pytest", "tests/x.py"], id="bare-pytest"),
    pytest.param(["python", f"{VENV}/pytest", "tests/x.py"], id="python-pytest-script"),
    pytest.param(["uv", "run", "pytest", "tests/x.py"], id="uv-run-pytest"),
    pytest.param([f"{VENV}/python", "-m", "pytest", "tests/x.py"], id="dash-m-THE-BUG"),
    pytest.param(["python3", "-m", "pytest", "tests/x.py"], id="python3-dash-m"),
    pytest.param(["uv", "run", "python", "-m", "pytest", "tests/x.py"], id="uv-python-dash-m"),
]


@pytest.mark.parametrize("argv", MATCHING_FORMS)
def test_every_pytest_invocation_shape_is_seen(argv):
    assert census(ps_line(*argv)) == [ps_line(*argv)], (
        "a pytest this census cannot see is a receipt that reads clean while a "
        "second suite competes for the box"
    )


def test_the_dash_m_form_was_the_one_that_got_through():
    """The regression, named: the fix is `-m` followed by `pytest`, and the
    three passing forms are kept beside it so a future narrowing of the matcher
    cannot trade one for the other."""
    lines = [ps_line(*argv.values[0], pid=99010 + i)
             for i, argv in enumerate(MATCHING_FORMS)]
    assert census(*lines) == lines
    assert len(lines) == 6


def test_the_glued_dash_m_is_the_same_invocation():
    """`python -mpytest` is what `python -m pytest` is; argv carries one token."""
    line = ps_line("python3", "-mpytest", "tests/x.py")
    assert census(line) == [line]


def test_a_dash_m_at_the_end_of_argv_does_not_read_past_it():
    """`-m` as the last token has no argv[i+1]. The scan must stop, not index
    off the end: awk would silently compare against the empty string, and an
    empty basename is not `pytest`, but the bound is asserted rather than
    trusted."""
    assert census(ps_line("python3", "-m")) == []


# --------------------------------------------------- the shapes it must NOT see


def test_the_live_perception_unit_is_excluded_by_shape():
    """The live unit is NOT named in the matcher; it is excluded because it
    carries no `--replay`. A matcher that excluded it by unit name would go
    stale the first time the unit was renamed, and the exclusion would fail
    OPEN -- the direction that voids nothing and hides everything."""
    live = ps_line("/usr/local/bin/perception-tick", "--once", "--fps", "6")
    assert census(live) == []


def test_a_replay_perception_tick_is_seen():
    replay = ps_line("/usr/local/bin/perception-tick", "--replay", "bench/113/clip.jsonl")
    assert census(replay) == [replay]


def test_a_command_merely_mentioning_pytest_is_not_a_running_pytest():
    """The whole-line grep fault: "pytest" appearing anywhere in a long command
    line matched the census author's own shell."""
    assert census(ps_line("/usr/bin/grep", "-n", "pytest", "tools/box_census.sh")) == []
    assert census(ps_line("/usr/bin/vim", "tests/test_box_census.py")) == []


def test_a_shell_whose_argument_contains_a_pytest_command_is_not_matched():
    """THE AUTHOR'S OWN SHELL, one layer down -- and the case that caught the
    first version of this fix.

    `bash -c '<one long string>'` really is three argv entries, but `ps -eo
    args=` hands awk a FLAT STRING, so awk's field splitting cannot tell a space
    inside an argv token from a separator: if that string contains `python3 -m
    pytest`, awk sees the fields `-m` and `pytest` all the same. An unanchored
    `-m` scan therefore matched this test file's own harness shell on 2026-10-03
    -- the whole-line-grep fault wearing a different hat. The matcher anchors on
    $4 instead, which is argv[0] and the one field reliably a whole argv entry.

    NOTHING IS LOST: a shell that really launches pytest spawns a CHILD whose own
    `ps` line has python at argv[0], and `test_every_pytest_invocation_shape_is_seen`
    is that child."""
    for inner in (
        "cd /home/ryan/Repos/Hexapod && python3 -m pytest tests/x.py",
        "cd /home/ryan/Repos/Hexapod && uv run pytest -m 'not replay' tests/",
        "for d in 30 180 400; do python -m pytest -p pytest_clock_shift; done",
    ):
        line = ps_line("/bin/bash", "-c", inner)
        assert census(line) == [], inner
    # And the real captured line, verbatim in shape: the harness that caught it.
    real = (
        " 523469 2827711      0 /bin/bash -c source /home/ryan/.claude/"
        "shell-snapshots/snap.sh 2>/dev/null || true && eval 'census_gate test "
        "yes 92; echo \" 99001 1 42 python3 -m pytest tests/x.py\"'"
    )
    assert census(real) == [], "the census matched its own author again"


def test_options_before_dash_m_do_not_hide_the_module():
    """`python -X dev -u -m pytest` is a pytest. The scan walks python's option
    list, so flags before `-m` cost nothing."""
    for argv in (["python3.12", "-X", "dev", "-u", "-m", "pytest", "x"],
                 ["python3", "-W", "ignore", "-m", "pytest", "x"],
                 [f"{VENV}/python", "-u", "-m", "pytest", "x"]):
        assert census(ps_line(*argv)) == [ps_line(*argv)], argv


def test_a_dash_c_code_string_stops_the_scan():
    """Python's own CLI semantics bound the scan: the first `-m` or `-c` ends the
    option list, and everything after `-c` is a CODE STRING. `python -c '...'`
    whose code mentions `-m pytest` is not a running pytest -- and under awk's
    flat-string splitting it looks exactly like one unless the scan stops."""
    line = ps_line("python3", "-c", "print('run -m pytest later')")
    assert census(line) == []
    # the same text, but genuinely as `-m pytest`, IS matched -- so the stop is
    # a boundary and not a blanket exclusion of lines containing the words.
    good = ps_line("python3", "-m", "pytest", "-c", "print('x')")
    assert census(good) == [good]


def test_a_runner_that_is_not_a_python_is_a_stated_non_match():
    """`coverage run -m pytest` is NOT caught, and that is a choice recorded in
    the script's header rather than a blind spot: the anchors are a python at
    argv[0] and `uv run`. Nothing in this repo invokes pytest this way; this test
    exists so that if something starts to, the red line says where to look."""
    assert census(ps_line("coverage", "run", "-m", "pytest", "x")) == []


def test_a_different_module_after_dash_m_is_not_pytest():
    """Exact equality on the basename, not a prefix: `python -m pytest_clock_shift`
    is the clock plugin's own test loader and not a suite run."""
    assert census(ps_line("python3", "-m", "pytest_clock_shift", "x")) == []
    assert census(ps_line("python3", "-m", "pytest-ignore", "x")) == []


def test_an_unrelated_process_is_not_matched():
    assert census(ps_line("/usr/bin/dockerd", "--host", "unix:///run/docker.sock")) == []
    assert census(ps_line("sshd:", "ryan@pts/3")) == []


# ---------------------------------------------------------------- the contract


def test_the_count_is_the_reading_and_the_exit_status_is_not():
    """`wc -l` is the caller's verdict. If this script exited non-zero on a
    match, a receipt's `set -e` or a `&&` chain would read the census's finding
    as the census FAILING, and a census that cannot be distinguished from a
    broken census is the "three zeros meaning not measured" fault."""
    done = subprocess.run(
        [str(CENSUS), "--stdin"],
        input=ps_line("python3", "-m", "pytest", "x") + "\n",
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert done.returncode == 0
    assert len(done.stdout.splitlines()) == 1


def test_an_empty_process_table_reads_zero_lines():
    assert census() == []


def test_a_short_line_is_skipped_rather_than_read_as_argv():
    """Fewer than four fields means there is no argv[0] at all. Reading $4 of a
    three-field line would compare the empty string, which is cheap to get right
    and expensive to discover."""
    assert census("  99001       1     42") == []


def test_an_unknown_argument_is_a_usage_error_and_not_an_empty_census():
    """A typo in the receipt's call must not print nothing and exit 0: that is
    indistinguishable, in the caller's `wc -l`, from a clean box."""
    done = subprocess.run(
        [str(CENSUS), "--everything"], capture_output=True, text=True,
        timeout=30, check=False,
    )
    assert done.returncode == 2
    assert done.stdout == ""
    assert "unknown argument" in done.stderr


def test_the_tracked_census_is_executable_and_is_the_only_copy_of_the_matcher():
    """The duplication this file exists to end: the matcher's awk appears once.

    **THE ANCHOR MOVED IN 246 STEP 4 AND THE INTENT DID NOT.** This arm used to count
    `is_pytest = (b0 ==`, the single combined expression. Recording WHICH token matched
    required splitting that expression into branches, so the old string is now absent
    rather than duplicated -- the arm would have gone green on count 0 if it had been
    written as "not more than one". It is anchored on the things a second copy would
    actually need instead: one matcher function and one `awk` program. Both are
    counted, because a second copy pasted into a new function would keep the awk count
    at one if the function count were not also checked.
    """
    import os
    assert os.access(CENSUS, os.X_OK), "the receipt calls it directly"
    text = CENSUS.read_text()
    assert text.count("_match() {") == 1, "two matcher functions"
    assert len([ln for ln in text.splitlines()
                if ln.lstrip().startswith("awk ")]) == 1, "two copies of the awk"
    # One process table is read, in one place. The string also appears in the
    # header and in `--stdin`'s own help, which is why the PIPELINE is counted
    # and not the flag name.
    assert text.count("ps -eo pid=,ppid=,etimes=,args= | _match") == 1


def test_the_matcher_reads_the_real_ps_format():
    """Driven against output this box's own `ps` produced, so the column layout
    is not a guess. Captured 2026-10-03 from
    `ps -eo pid=,ppid=,etimes=,args=` with forged argv (a C `sleep()` via
    `exec -a`; no pytest ran)."""
    real = [
        " 492963       1      0 /home/ryan/Repos/Hexapod/.venv/bin/python -m pytest tests/x.py",
        " 492966       1      0 /usr/local/bin/perception-tick --once tests/live",
    ]
    assert census(*real) == [real[0]]


# --------------------------------------------------------------------------
# 246 step 4: the match evidence -- the token that matched and its argv index.
# --------------------------------------------------------------------------

_MATCH_ROWS = (
    # (ps line, expected "<argv-index>:<token>")
    ("111 1 50 /usr/bin/pytest -q", "0:/usr/bin/pytest"),
    ("222 1 50 /home/r/.local/bin/uv run pytest -q tests", "2:pytest"),
    ("333 1 50 /usr/bin/python3 -X dev -W error -m pytest -q", "5:-m,pytest"),
    ("444 1 50 /opt/perception-tick --replay 34-c3", "1:--replay"),
)


def _match(*lines, flags=()):
    return subprocess.run(
        [str(CENSUS), "--stdin", *flags],
        input="".join(line + "\n" for line in lines),
        capture_output=True, text=True).stdout


@pytest.mark.parametrize("line,evidence", _MATCH_ROWS)
def test_THE_MATCHED_TOKEN_TRAVELS_WITH_ITS_ARGV_INDEX(line, evidence):
    """**THE `-m` CASE IS THE WHOLE REASON** (246 step 4).

    The receipt's `MIDGATE-OWN` row printed `argv[0..2]` and nothing else, so a
    process the `-m` scan matched at argv[5] was published WITHOUT the token that
    matched it: the evidence for the row was not in the row. The repair is the token
    and its index beside the three -- NOT a wider window, because whole command lines
    in a published receipt are what that truncation exists to prevent.
    """
    got = _match(line, flags=("--with-match",))
    assert got.split()[0] == evidence, got


def test_THE_EVIDENCE_FIELD_NEVER_CONTAINS_A_SPACE():
    """**CAUGHT BY DRIVING IT, NOT BY READING IT.**

    The first version joined `-m` and `pytest` with a SPACE. `four_gates.sh` reads
    these rows with `read -r mev pid ppid etimes ...`, so that space shifted every
    column after it and `pid` became the word "pytest". Any future separator has the
    same constraint, so the arm is on the shape rather than on the comma.
    """
    for line, _ in _MATCH_ROWS:
        row = _match(line, flags=("--with-match",)).rstrip("\n")
        evidence, rest = row.split(" ", 1)
        assert " " not in evidence, row
        #: AND THE COLUMNS AFTER IT STILL LINE UP: pid is a number, not a word.
        assert rest.split()[0].isdigit(), row


def test_WITHOUT_THE_FLAG_THE_ROW_IS_BYTE_IDENTICAL():
    """`box_census.sh`'s row shape has fourteen consumers. The evidence is opt-in so
    the other thirteen keep parsing what they parse today; this arm is what makes
    "opt-in" a fact rather than an intention."""
    for line, _ in _MATCH_ROWS:
        assert _match(line) == line + "\n"


def test_A_NON_MATCHING_ROW_IS_STILL_SILENT_UNDER_THE_FLAG():
    assert _match("555 1 50 /usr/bin/bash -c ls", flags=("--with-match",)) == ""


def test_THE_TWO_FLAGS_COMPOSE_because_the_parser_is_a_loop_now():
    """The old parser read `${1-}` ONCE, so `--stdin --with-match` was unreachable by
    construction: the second flag became "unknown argument". Both orders are driven,
    because a loop that only works in the order its author tried is the same bug."""
    line = _MATCH_ROWS[0][0]
    assert _match(line, flags=("--with-match",)).startswith("0:")
    both = subprocess.run([str(CENSUS), "--with-match", "--stdin"],
                          input=line + "\n", capture_output=True, text=True)
    assert both.returncode == 0, both.stderr
    assert both.stdout.startswith("0:"), both.stdout
