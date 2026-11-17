"""`tools/wait_on.sh` DRIVEN: four kinds, a real bare remote, a transient unit.

Brief 345. **EVERY ARM HERE DRIVES THE BEHAVIOUR AND NOT A VARIABLE**, which is
this brief's own subject: all three faults it repairs were an instrument that
answered about the wrong subject -- a waiter about ITSELF, a gate about a spent
window, a pipeline about `tail` -- and an arm that asserts a flag is set would
be a fourth instrument of that kind. So the ref is really pushed to a real bare
remote and really deleted; the unit is a real `systemd-run --user` transient
that really exits; the pid is a real child that is really reaped; and the two
SELF-EXCLUSION arms are driven from inside this pytest process, which is the
one process guaranteed to be in the set a `pgrep -f pytest` would return.

**THE CONTROLS ARE THE PRE-345 BEHAVIOUR, run here rather than described**: a
`pgrep -f pytest` issued from this same process is asserted to match SOMETHING
(it matches the searcher), and `systemctl --user list-units <glob>` is asserted
to contain this process's own unit. Those two lines are why the two stranded
waiters on gx10-2 tonight can never release, and they are what the tool's
self-exclusion is measured against.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import time

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tools" / "wait_on.sh"
ENTRY = REPO / "tools" / "wait_on_entry.py"
PROBE = REPO / "tests" / "wait_on_glob_probe.py"
NL = chr(10)


def wait_on(*args: str, repo: pathlib.Path | None = None,
            poll: int = 1) -> subprocess.CompletedProcess:
    """The script, with its poll shortened by the one documented test seam.

    `WAIT_ON_POLL_S` is the role `PUSH_LAND_POLL_S` plays for the land's
    boundary wait: the real polls are 60 s (a network read) and 30 s, and a
    test that paid them is a test nobody runs -- which is how the gate that
    lived in `/tmp` stayed untested for two days.
    """
    env = {**os.environ, "WAIT_ON_POLL_S": str(poll),
           "WAIT_ON_PUSH_TAKE": str(REPO / "tools" / "push_take.py")}
    if repo is not None:
        env["WAIT_ON_REPO"] = str(repo)
    return subprocess.run(["bash", str(SCRIPT), *args],
                          capture_output=True, text=True, env=env, timeout=120)


#: 362: THE SELF-UNIT READ IS A SEAM, AND EVERY ARM HERE THAT IS NOT ABOUT
#: THAT READ POINTS IT AT A FIXTURE NAMING A UNIT NO ARM WAITS ON. Before 362
#: every arm read the REAL `/proc/self/cgroup`, so an arm's verdict depended on
#: which unit ran the suite -- the fault that kept the 2026-11-02..05
#: nightlies red (`test_push_gate.py`'s 353 arm, run inside the nightly's own
#: unit). The two arms whose SUBJECT is the real read (`..._YOUR_OWN_UNIT_...`
#: and `..._GLOB_DROPS_THIS_PROCESSS_OWN_UNIT_...`) remove the seam and read
#: the production default, so the guard itself is still driven for real.
NOT_THE_SUBJECT = ("0::/user.slice/user-1000.slice/user@1000.service/app.slice/"
                   "wait-on-362-not-the-unit-under-test.service")


@pytest.fixture(autouse=True)
def _self_cgroup_is_a_fixture(tmp_path, monkeypatch):
    seam = tmp_path / "self-cgroup"
    seam.write_text(NOT_THE_SUBJECT + NL)
    monkeypatch.setenv("WAIT_ON_SELF_CGROUP", str(seam))
    return seam


def one_line(got: subprocess.CompletedProcess) -> str:
    """The ONE line the brief asks for, asserted to be exactly one line.

    "its ONE line of output at exit says which, how long it waited and the
    final state" -- so the count is part of the contract and not a convenience
    here: a tool whose caller pays 300k-420k of context per read does not get
    to print progress.
    """
    lines = [ln for ln in got.stdout.splitlines() if ln.strip()]
    assert len(lines) == 1, got.stdout
    return lines[0]


# ----------------------------------------------------------------- the shape


def test_345_THE_GRAMMAR_IS_CHECKED_AND_THE_SCRIPT_IS_EXECUTABLE():
    """`bash -n` is the grammar and not the argv, so every arm below drives it;
    this one only pins that the file is a program a `systemd-run` can launch."""
    got = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
    assert got.returncode == 0, got.stderr
    assert os.access(SCRIPT, os.X_OK), f"{SCRIPT} is not executable"
    assert os.access(ENTRY, os.X_OK), f"{ENTRY} is not executable"


@pytest.mark.parametrize("args,why", [
    ([], "no kind"),
    (["sideways", "x"], "an unknown kind"),
    (["ref"], "a kind with no name"),
    (["file", "/tmp", "--max"], "--max with no number"),
    (["file", "/tmp", "--max", "soon"], "--max that is not a number"),
    (["file", "/tmp", "--forever"], "an unknown flag"),
])
def test_345_BAD_ARGUMENTS_EXIT_2_WITH_THE_USAGE(args, why):
    """2 is REFUSED and is its own event: a caller that cannot tell 2 from 3
    retries the same argv, and a wait retried is the thousand calls this tool
    exists to end."""
    got = wait_on(*args)
    assert got.returncode == 2, (why, got.stdout, got.stderr)
    assert "REFUSED" in got.stderr, got.stderr
    assert "wait_on.sh ref" in got.stderr, ("the usage is not printed", got.stderr)


def test_345_THE_EXIT_LINE_NAMES_THE_KIND_THE_SECONDS_AND_THE_STATE(tmp_path):
    """PINNED, because the line IS the report. An agent that must re-read the
    subject to find out what happened has paid for the wait twice."""
    target = tmp_path / "marker"
    target.write_text("here" + NL)

    got = wait_on("file", str(target))

    assert got.returncode == 0, got.stdout
    assert one_line(got) == f"wait_on file {target}: DONE after 0s -- exists"


# ------------------------------------------------------------------ kind: ref


@pytest.fixture()
def remote(tmp_path):
    """A real bare `origin` and a clone, so `git ls-remote` is a real read."""
    bare = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)],
                   check=True, capture_output=True)
    w = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(bare), str(w)], check=True,
                   capture_output=True)
    for k, v in (("user.email", "t@example.invalid"), ("user.name", "t"),
                 ("commit.gpgsign", "false")):
        subprocess.run(["git", "-C", str(w), "config", k, v], check=True,
                       capture_output=True)
    (w / "note.md").write_text("one" + NL)
    subprocess.run(["git", "-C", str(w), "add", "note.md"], check=True,
                   capture_output=True)
    subprocess.run(["git", "-C", str(w), "commit", "-q", "-m", "base"],
                   check=True, capture_output=True)
    subprocess.run(["git", "-C", str(w), "push", "-q", "origin", "HEAD:main"],
                   check=True, capture_output=True)
    return w


def push_ref(w: pathlib.Path, ref: str) -> None:
    subprocess.run(["git", "-C", str(w), "push", "-q", "origin", f"HEAD:{ref}"],
                   check=True, capture_output=True)


def drop_ref(w: pathlib.Path, ref: str) -> None:
    subprocess.run(["git", "-C", str(w), "push", "-q", "origin", "--delete", ref],
                   check=True, capture_output=True)


def test_345_A_REF_THAT_STANDS_IS_STILL_WAITING_AT_MAX(remote, gate_now):
    """3 at `--max`, with the ref's own due time in the line: the caller's next
    decision is wait again or send a message, and both need the due."""
    due = gate_now() + 3600
    ref = f"refs/push-take/receipt-boxB-{due}"
    push_ref(remote, ref)

    got = wait_on("ref", ref, "--max", "2", repo=remote, poll=1)

    assert got.returncode == 3, got.stdout
    line = one_line(got)
    assert line.startswith(f"wait_on ref {ref}: STILL-WAITING after 2s -- "), line
    assert "live until" in line, line


def test_345_A_REF_IS_DONE_WITHIN_ONE_POLL_OF_ITS_DELETION(remote, gate_now):
    """The brief's words: "returns 0 within one poll of the ref's deletion".

    The ref is deleted by a BACKGROUND hand while the wait is already blocked,
    so what is measured is the poll and not a read taken before the sleep.
    """
    due = gate_now() + 3600
    ref = f"refs/push-take/receipt-boxB-{due}"
    push_ref(remote, ref)

    import threading

    def release():
        time.sleep(2)
        drop_ref(remote, ref)

    hand = threading.Thread(target=release)
    hand.start()
    try:
        got = wait_on("ref", ref, "--max", "30", repo=remote, poll=1)
    finally:
        hand.join()

    assert got.returncode == 0, got.stdout
    line = one_line(got)
    assert "DONE after" in line and "GONE from origin" in line, line
    #: WITHIN ONE POLL of the deletion, not merely eventually: the seconds are
    #: on the line, so the arm reads them.
    waited = int(line.split("DONE after ")[1].split("s")[0])
    assert 2 <= waited <= 4, line


def test_345_A_REF_WHOSE_NAME_HAS_LAPSED_IS_ALREADY_DONE(remote, gate_now):
    """**THE EXPIRY IS IN THE NAME, AND THAT IS WHY NOTHING HAS TO CLEAR IT BY
    HAND.** Six of the seven stalls of 2026-10-30 were a reader applying the
    wrong idea of "live" to this namespace; this tool asks its owner,
    `tools/push_take.py`, and never re-derives the rule."""
    #: **THE EXPIRY IS BUILT ON THE SUBJECT'S CLOCK** (`gate_now`, bash's
    #: `date -u +%s`, which `wait_on.sh` compares against), never on
    #: `time.time()`: `tools/pytest_clock_shift` moves only python's clock, so
    #: "60 s ago" built here at +30 days read as LIVE for a month to the
    #: unshifted script -- this arm and the next went red at every offset of
    #: 340's FULL receipt (gates340b) while gate `test` stayed green.
    ref = f"refs/push-take/receipt-boxB-{gate_now() - 60}"
    push_ref(remote, ref)

    got = wait_on("ref", ref, "--max", "2", repo=remote, poll=1)

    assert got.returncode == 0, got.stdout
    line = one_line(got)
    assert "DONE after 0s" in line and "LAPSED" in line, line
    #: AND THE REF IS STILL THERE: a waiter does not delete another box's
    #: markers (that is the gate's sweep, with its own rules).
    listed = subprocess.run(["git", "-C", str(remote), "ls-remote", "origin",
                             "refs/push-take/*"], capture_output=True, text=True)
    assert ref in listed.stdout, listed.stdout


def test_345_A_BARE_NAME_IS_TAKEN_AS_A_TAKE_REF_AND_A_FOREIGN_REF_IS_REFUSED(remote, gate_now):
    """The namespace is the tool's, so `receipt-boxB-<due>` is enough; a ref
    outside it is a REFUSAL and never a wait that cannot end."""
    due = gate_now() - 60  # the subject's clock: see the arm above
    push_ref(remote, f"refs/push-take/receipt-boxB-{due}")

    got = wait_on("ref", f"receipt-boxB-{due}", "--max", "2", repo=remote, poll=1)
    assert got.returncode == 0, got.stdout
    assert "LAPSED" in one_line(got)

    foreign = wait_on("ref", "refs/heads/main", "--max", "2", repo=remote, poll=1)
    assert foreign.returncode == 2, foreign.stdout
    assert "outside refs/push-take/" in foreign.stderr, foreign.stderr


# ----------------------------------------------------------------- kind: file


def test_345_A_FILE_IS_WAITED_FOR_AND_THEN_FOUND(tmp_path):
    target = tmp_path / "receipt.txt"

    pre = wait_on("file", str(target), "--max", "2", poll=1)
    assert pre.returncode == 3, pre.stdout
    assert one_line(pre).endswith("STILL-WAITING after 2s -- absent"), pre.stdout

    target.write_text("green" + NL)
    post = wait_on("file", str(target), "--max", "2", poll=1)
    assert post.returncode == 0, post.stdout
    assert one_line(post).endswith("DONE after 0s -- exists"), post.stdout


# ------------------------------------------------------------------ kind: pid


def test_345_A_PID_IS_WAITED_FOR_AND_THEN_GONE():
    """A real child, waited on by NUMBER. The brief's rule and CLAUDE.md's are
    the same rule: a process is named by its pid, its port or its unit, never
    by a pattern -- `pkill -f` and `pkill -x` have each killed something that
    mattered on this box."""
    child = subprocess.Popen(["sleep", "30"])
    try:
        got = wait_on("pid", str(child.pid), "--max", "2", poll=1)
        assert got.returncode == 3, got.stdout
        assert one_line(got).endswith("STILL-WAITING after 2s -- running"), got.stdout
    finally:
        child.terminate()
        child.wait(timeout=10)

    gone = wait_on("pid", str(child.pid), "--max", "2", poll=1)
    assert gone.returncode == 0, gone.stdout
    assert one_line(gone).endswith("DONE after 0s -- gone"), gone.stdout


def _proc_state(pid: int) -> str:
    """`/proc/<pid>/stat`'s third field, read past the parenthesised comm."""
    raw = pathlib.Path(f"/proc/{pid}/stat").read_text()
    return raw.rsplit(")", 1)[1].split()[0]


def test_350_A_ZOMBIE_IS_DONE_AND_THE_LINE_SAYS_ZOMBIE():
    """**THE THIRD STATE THE PID PATH COLLAPSED (brief 350 item 3).**

    A pid that has EXITED but not been REAPED still has a `/proc/<pid>`
    directory, so the pre-350 `[ -d /proc/$NAME ]` read it as `running` and a
    wait on it never returned -- the process it names is finished, and only
    its parent's `wait()` is outstanding. Running, gone and zombie are three
    states; the tool now reads the state letter and says which.

    The zombie is REAL: a child of this pytest process that exits while the
    `Popen` is held and never polled, so nothing reaps it until `finally`.
    `/proc/<pid>/stat` is asserted to read `Z` before the tool is asked, so
    the arm cannot pass on a child that was reaped early (then it is `gone`,
    a different line).
    """
    child = subprocess.Popen(["/bin/true"])
    try:
        for _ in range(100):
            if _proc_state(child.pid) == "Z":
                break
            time.sleep(0.05)
        assert _proc_state(child.pid) == "Z", "the child never became a zombie"

        got = wait_on("pid", str(child.pid), "--max", "2", poll=1)

        #: STILL A ZOMBIE AFTER THE WAIT: the tool answered about the state it
        #: read, and did not reap or otherwise change its subject.
        assert _proc_state(child.pid) == "Z"
        assert got.returncode == 0, got.stdout
        assert one_line(got).endswith("DONE after 0s -- zombie"), got.stdout
    finally:
        child.wait(timeout=10)


def test_345_A_WAIT_ON_THIS_PROCESSS_OWN_TREE_IS_REFUSED_NOT_ENTERED():
    """**TONIGHT'S SECOND STRANDED WAITER, REPRODUCED AND REFUSED.** One of the
    two processes still hanging on gx10-2 ran `pgrep -f "make test" | head -1`
    and then `tail --pid=` on what came back -- which was its OWN shell, whose
    command line contained the pattern. It is waiting on itself.

    So a pid in this process's own ancestry is exit 2 with the reason, before
    the first sleep. The pid used is this pytest process's PARENT, read from
    `/proc`, which is an ancestor of the script by construction.
    """
    parent = os.getppid()

    got = wait_on("pid", str(parent), "--max", "2", poll=1)

    assert got.returncode == 2, got.stdout
    assert "ANCESTOR of this process" in got.stderr, got.stderr


@pytest.fixture()
def same_named(tmp_path):
    """Processes whose argv says `pytest` and which are NOT the subject.

    Brief 537. Two shapes, each started HERE and each stopped BY ITS OWN PID
    in teardown (CLAUDE.md, PROCESSES), never by a name: one whose ENTRY POINT
    is `pytest` (argv[0] is a link named `pytest` to this python, the exact
    shape another worktree's suite has), and one that only CARRIES the word
    (`python3 -c ... pytest`). The factory returns a Popen; it does not wait.
    """
    made: list[subprocess.Popen] = []
    link = tmp_path / "pytest"
    link.symlink_to(sys.executable)

    def start(seconds: float, entry: bool = True) -> subprocess.Popen:
        code = f"import time; time.sleep({seconds})"
        argv = [str(link), "-c", code] if entry else [sys.executable, "-c", code, "pytest"]
        proc = subprocess.Popen(argv)
        made.append(proc)
        return proc

    yield start
    for proc in made:
        if proc.poll() is None:
            os.kill(proc.pid, 15)
        proc.wait(timeout=10)


def test_537_A_NAME_IS_REFUSED_NOT_MATCHED_ACROSS_THE_BOX(same_named):
    """**THE FAULT THREE GATES SHOWED ON 2026-11-17.** `wait_on.sh pid pytest`
    resolved the NAME across the whole box, so another worktree's suite kept it
    waiting: "STILL-WAITING after 2s -- running: 74848 .../python3 -m pytest".
    A wait is on the thing you were GIVEN, by its pid; a name names every
    process on the box that has it. So a name is REFUSED (exit 2, before the
    first sleep) -- here with a same-named decoy alive, which before 537 made
    this exit 3."""
    decoy = same_named(30)
    time.sleep(0.3)
    assert decoy.poll() is None, "the decoy is not running: this arm measures nothing"

    got = wait_on("pid", "pytest", "--max", "2", poll=1)

    assert got.returncode == 2, (got.returncode, got.stdout, got.stderr)
    assert "REFUSED" in got.stderr and "wants a NUMBER" in got.stderr, got.stderr
    assert got.stdout == "", got.stdout
    assert decoy.poll() is None, "the tool touched a process it was not given"


def test_537_A_PID_RETURNS_WHEN_IT_EXITS_WHILE_SAME_NAMED_DECOYS_LIVE(same_named):
    """The proof the brief asks for: the subject is waited on by the PID it was
    given and the wait ends when THAT pid exits, though two processes whose
    argv says `pytest` (one by entry point, one by a bare word) stay alive the
    whole time. The subject itself is pytest-named, so nothing but its pid
    tells it from the decoys."""
    decoys = [same_named(30), same_named(30, entry=False)]
    subject = same_named(2)
    time.sleep(0.3)
    assert all(d.poll() is None for d in decoys), "a decoy is not running"

    got = wait_on("pid", str(subject.pid), "--max", "10", poll=1)

    assert got.returncode == 0, (got.stdout, got.stderr)
    line = one_line(got)
    assert line.startswith(f"wait_on pid {subject.pid}: DONE after "), line
    assert line.endswith(("-- gone", "-- zombie")), line
    assert all(d.poll() is None for d in decoys), "a decoy exited: the arm proves nothing"


def test_345_AN_ENTRY_POINT_IS_A_FIELD_OF_ARGV_AND_NOT_A_SUBSTRING():
    """`tools/wait_on_entry.py`'s own rule, asked directly: `vim
    test_pytest.py` and `grep pytest` are not pytest runs, and `pgrep -f`
    counts all three."""
    import sys

    sys.path.insert(0, str(REPO / "tools"))
    import wait_on_entry

    assert wait_on_entry.is_entry("/usr/bin/pytest -q", "pytest")
    assert wait_on_entry.is_entry("/home/x/.venv/bin/pytest -q -rs", "pytest")
    assert wait_on_entry.is_entry("python3 -m pytest tests/", "pytest")
    assert wait_on_entry.is_entry("python3 -mpytest tests/", "pytest")
    assert not wait_on_entry.is_entry("vim tests/test_pytest.py", "pytest")
    assert not wait_on_entry.is_entry("grep -r pytest .", "pytest")
    assert not wait_on_entry.is_entry("bash -c 'until ! pgrep -f pytest; do :; done'",
                                      "pytest")
    assert not wait_on_entry.is_entry("", "pytest")


def test_345_THE_ANCESTOR_WALK_SURVIVES_A_COMM_WITH_A_SPACE_IN_IT():
    """`/proc/<pid>/stat`'s comm is parenthesised and may hold a space -- the
    live `(sd-pam)` on this box is the mild case -- so field 4 is read from the
    right of the LAST `)`. A `split()[3]` reads the wrong number and the walk
    then excludes a pid that is not an ancestor, which is a wait that ends
    early: the opposite failure and just as silent."""
    import sys

    sys.path.insert(0, str(REPO / "tools"))
    import wait_on_entry

    mine = wait_on_entry.ancestors(os.getpid())
    assert os.getpid() in mine
    assert os.getppid() in mine, mine
    #: 1 or 0 terminates the chain in every namespace this runs in.
    assert mine & {1, 0}, mine


# ------------------------------------------------------------------ kind: unit


def systemd_user_available() -> bool:
    """Is there a `systemd --user` to ask? A function and NOT a module-level
    skip: `tools/module_level_skips.py` declares every file `make test` cannot
    collect, and a column-0 skip here would add this file to that set and so
    force every later span touching it to a FULL receipt."""
    got = subprocess.run(["systemctl", "--user", "is-system-running"],
                         capture_output=True, text=True)
    return bool(got.stdout.strip())


def my_unit() -> str:
    """This process's own unit, by the one read that can answer it."""
    try:
        line = pathlib.Path("/proc/self/cgroup").read_text()
    except OSError:
        return ""
    last = ""
    for row in line.splitlines():
        for comp in row.partition("0::")[2].split("/"):
            if comp.endswith((".service", ".scope")):
                last = comp
    return last


needs_systemd = pytest.mark.skipif(not systemd_user_available(),
                                   reason="no systemd --user bus to ask")


@pytest.fixture()
def transient():
    """A real `systemd-run --user --collect` unit, in the shape CLAUDE.md
    requires of every detached run, named after this process so no two runs
    and no live unit can collide."""
    made = []

    def run(seconds: int) -> str:
        unit = f"wait-on-test-{os.getpid()}-{len(made)}"
        got = subprocess.run(
            ["systemd-run", "--user", f"--unit={unit}", "--collect",
             "-p", f"WorkingDirectory={os.getcwd()}",
             "/bin/sleep", str(seconds)],
            capture_output=True, text=True)
        assert got.returncode == 0, (got.stdout, got.stderr)
        made.append(unit)
        return f"{unit}.service"

    yield run
    for unit in made:
        subprocess.run(["systemctl", "--user", "stop", f"{unit}.service"],
                       capture_output=True, text=True)


@pytest.fixture()
def transient_of():
    """A transient unit of a chosen `Type=`, started WITHOUT `--wait` and with
    `--no-block` (a oneshot start job otherwise blocks `systemd-run` until the
    unit exits, which is the `--wait` this brief rules out). Named after this
    process, stopped -- and a kept failure cleared -- by that NAME."""
    made = []

    def run(unit_type: str, argv: list[str], collect: bool = True) -> str:
        unit = f"wait-on-349-{os.getpid()}-{len(made)}"
        got = subprocess.run(
            ["systemd-run", "--user", f"--unit={unit}", "--no-block",
             *(["--collect"] if collect else []),
             "-p", f"Type={unit_type}", "-p", f"WorkingDirectory={REPO}",
             *argv], capture_output=True, text=True, timeout=30)
        assert got.returncode == 0, (got.stdout, got.stderr)
        made.append(unit)
        #: `--no-block` returns with the start job QUEUED, when the unit can
        #: still read `inactive`; the arms begin once it has left that word.
        for _ in range(100):
            word = subprocess.run(
                ["systemctl", "--user", "is-active", f"{unit}.service"],
                capture_output=True, text=True).stdout.strip()
            if word != "inactive":
                break
            time.sleep(0.05)
        return f"{unit}.service"

    yield run
    for unit in made:
        subprocess.run(["systemctl", "--user", "stop", f"{unit}.service"],
                       capture_output=True, text=True)
        subprocess.run(["systemctl", "--user", "reset-failed", f"{unit}.service"],
                       capture_output=True, text=True)


@needs_systemd
def test_345_A_UNIT_IS_STILL_WAITING_WHILE_IT_RUNS_AND_DONE_WHEN_IT_EXITS(transient):
    """The brief's own wait: a receipt is run DETACHED and waited on by unit
    name. Driven on a real transient unit that really exits, because a receipt
    that `is-active` says is `failed` and one it says is `inactive` are
    different facts and the caller branches on the word."""
    unit = transient(3)

    pre = wait_on("unit", unit, "--max", "1", poll=1)
    assert pre.returncode == 3, pre.stdout
    assert one_line(pre).endswith("STILL-WAITING after 1s -- active"), pre.stdout

    post = wait_on("unit", unit, "--max", "20", poll=1)
    assert post.returncode == 0, post.stdout
    line = one_line(post)
    state = line.rsplit(" -- ", 1)[1]
    assert state in ("inactive", "unknown", "failed", "dead"), line
    waited = int(line.split("DONE after ")[1].split("s")[0])
    assert waited <= 10, line


@needs_systemd
def test_345_A_WAIT_ON_YOUR_OWN_UNIT_IS_REFUSED_BECAUSE_IT_COULD_NEVER_RELEASE(
        monkeypatch):
    """**TONIGHT'S FIRST FAULT, EXACTLY.** An agent's first waiter counted live
    `gates*` units with no self-exclusion, counted ITSELF among them, and could
    never have released. `/proc/self/cgroup` is the one place a process can
    learn its own unit, so the tool reads it and refuses at 2 instead of
    entering a wait with no end."""
    #: THE PRODUCTION READ, not the seam: this arm's subject is that read.
    monkeypatch.delenv("WAIT_ON_SELF_CGROUP", raising=False)
    mine = my_unit()
    if not mine:
        pytest.skip("this process is not inside a systemd unit or scope")

    got = wait_on("unit", mine, "--max", "2", poll=1)

    assert got.returncode == 2, got.stdout
    assert "own unit" in got.stderr and mine in got.stderr, got.stderr
    assert "/proc/self/cgroup" in got.stderr, got.stderr


def _probe():
    """`tests/wait_on_glob_probe.py`, loaded by path: harness code under
    `tests/`, not collected, and runnable as a unit's ExecStart."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("wait_on_glob_probe", PROBE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _assert_glob_dropped_self(rec: dict) -> None:
    """The 345 glob arm's verdict, on a record from wherever it was run.

    **THE CONTROL ASSERTS RUNNING, NOT `active` (brief 349).** It used to
    require its own unit to read the literal `active`: true under a
    `Type=simple` receipt unit, false under the `Type=oneshot` nightly (which
    is `activating` until it ends), so 2026-10-31's nightly was red on this one
    arm in three gates. "Running" is now the tool's own `unit_running`, run."""
    mine = rec["mine"]
    assert rec["state"], ("the control did not find this unit under its own"
                          " glob, so this arm is measuring the fixture", rec)
    assert rec["control_running"], (
        "the control did not find this unit RUNNING under the glob, so this"
        " arm is measuring the fixture", rec)
    assert rec["rc"] == 0, rec
    lines = [ln for ln in rec["stdout"].splitlines() if ln.strip()]
    assert len(lines) == 1, rec
    assert "no running unit matches" in lines[0], rec
    assert f"self {mine} excluded by name" in lines[0], rec


@needs_systemd
def test_345_A_GLOB_DROPS_THIS_PROCESSS_OWN_UNIT_BY_NAME(monkeypatch):
    """A glob is a set the caller did not enumerate, and the one unit certain
    to be in it is the waiter's own when the waiter was itself launched
    detached. The CONTROL is `systemctl --user list-units` over the same glob,
    asserted to contain this process's own unit RUNNING: that is the set the
    pre-345 waiter counted, with itself in it."""
    #: THE PRODUCTION READ, not the seam: this arm's subject is that read.
    monkeypatch.delenv("WAIT_ON_SELF_CGROUP", raising=False)
    rec = _probe().glob_drops_self()
    if not rec["mine"]:
        pytest.skip("this process is not inside a systemd unit or scope")
    _assert_glob_dropped_self(rec)


@needs_systemd
@pytest.mark.parametrize("unit_type,expect_state", [
    ("simple", "active"), ("oneshot", "activating")])
def test_349_THE_GLOB_ARM_HOLDS_UNDER_A_SIMPLE_AND_A_ONESHOT_RUNNER(
        transient_of, tmp_path, unit_type, expect_state):
    """**BOTH RUNNERS DRIVEN, NOT SUPPOSED.** The same arm, run as the
    ExecStart of a real transient unit of each type: a `simple` one (the
    receipts) reads `active`, a `oneshot` one (the nightly) reads `activating`
    for its whole run, and the arm is green under both. The runner is a
    module, not a nested pytest, so no gate census ever sees a second pytest.
    The wait for the oneshot runner is this tool's own, so the fix carries
    its own test: pre-349 that wait returned at 0 s with no record written."""
    out = tmp_path / "rec.json"
    unit = transient_of(unit_type, [sys.executable, "-I", str(PROBE), str(out)])

    waited = wait_on("unit", unit, "--max", "60", poll=1)

    assert waited.returncode == 0, waited.stdout + waited.stderr
    assert out.exists(), ("the runner unit had not finished when the wait"
                          " said DONE", waited.stdout)
    rec = json.loads(out.read_text())
    assert rec["mine"] == unit, rec
    assert rec["state"] == expect_state, rec
    _assert_glob_dropped_self(rec)


@needs_systemd
def test_349_A_ONESHOT_STILL_ACTIVATING_IS_STILL_WAITING_AT_MAX(transient_of):
    """**THE FAULT, EXACTLY.** On 2026-10-31 `wait_on.sh unit
    hexapod-nightly-receipt.service` said DONE after 0 s while the nightly ran:
    a oneshot unit is `activating` for its whole run and `is-active` exits
    non-zero on that word. A real oneshot `sleep`, started without `--wait`,
    must hold the tool to `--max` and exit 3, naming the word it read -- by
    name and by glob."""
    unit = transient_of("oneshot", ["/bin/sleep", "30"])

    got = wait_on("unit", unit, "--max", "2", poll=1)

    assert got.returncode == 3, got.stdout
    assert one_line(got).endswith("STILL-WAITING after 2s -- activating"), got.stdout

    glob = wait_on("unit", unit[:-1] + "*", "--max", "1", poll=1)
    assert glob.returncode == 3, glob.stdout
    assert f"running: {unit}[activating]" in one_line(glob), glob.stdout


@needs_systemd
def test_349_A_FAILED_ONESHOT_IS_DONE_AND_THE_LINE_SAYS_FAILED(transient_of):
    """A failed unit is done -- the caller is not kept waiting on a corpse --
    and the line says `failed`, because a failed receipt and a finished one are
    different facts. Driven from `activating` through to `failed`: the unit is
    NOT `--collect`ed (that would reap the failure into `inactive`) and is
    cleared by name with `reset-failed`."""
    unit = transient_of("oneshot", ["/bin/sh", "-c", "sleep 2; exit 1"],
                        collect=False)

    got = wait_on("unit", unit, "--max", "20", poll=1)

    assert got.returncode == 0, got.stdout
    line = one_line(got)
    assert line.endswith(" -- failed"), line
    waited = int(line.split("DONE after ")[1].split("s")[0])
    assert waited >= 1, ("DONE before the unit could have failed: the wait read"
                         " `activating` as finished", line)


@needs_systemd
def test_345_A_GLOB_STILL_WAITS_ON_A_UNIT_THAT_IS_NOT_THIS_ONE(transient):
    """The self-exclusion drops ONE name and not the question: a peer's unit
    under the same glob is still a wait, or the cure would be a tool that
    always says done."""
    unit = transient(30)

    got = wait_on("unit", f"wait-on-test-{os.getpid()}-*", "--max", "1", poll=1)

    assert got.returncode == 3, got.stdout
    line = one_line(got)
    assert "STILL-WAITING after 1s -- running: " in line, line
    assert f"{unit}[active]" in line, line


# ------------------------------------------- 362: the self-unit read's seam
#
# THREE STATES WHERE THERE ARE THREE: the seam names the waited unit (REFUSED,
# 2), it names another unit (the wait runs), or it cannot be read at all
# (REFUSED, 2 -- never "not my unit", which would silently disarm the guard).
# None of these needs a systemd bus: the refusals come before the first read,
# and the "another unit" arm accepts either a DONE or a STILL-WAITING.


def _seam(tmp_path: pathlib.Path, unit: str) -> pathlib.Path:
    p = tmp_path / f"cgroup-{unit}"
    p.write_text(f"0::/user.slice/user-1000.slice/user@1000.service/app.slice/{unit}" + NL)
    return p


def test_362_THE_SEAM_NAMING_THE_WAITED_UNIT_IS_REFUSED(tmp_path, monkeypatch):
    """The guard, driven through the seam: a cgroup that names the waited unit
    is THIS process's own unit, refused at 2, and the refusal names the file it
    was read from. FAILS on the pre-362 tool, which ignores the seam, reads
    the real cgroup and enters the wait."""
    seam = _seam(tmp_path, "wait-on-362-subject.service")
    monkeypatch.setenv("WAIT_ON_SELF_CGROUP", str(seam))

    got = wait_on("unit", "wait-on-362-subject.service", "--max", "1", poll=1)

    assert got.returncode == 2, got.stdout + got.stderr
    assert "wait-on-362-subject.service is THIS process's own unit" in got.stderr, got.stderr
    assert str(seam) in got.stderr, got.stderr


def test_362_THE_SEAM_NAMING_ANOTHER_UNIT_IS_NOT_REFUSED(tmp_path, monkeypatch):
    """The same wait with the cgroup naming a DIFFERENT unit is a wait: DONE
    (the unit is not running) or STILL-WAITING (no bus), never REFUSED."""
    monkeypatch.setenv("WAIT_ON_SELF_CGROUP",
                       str(_seam(tmp_path, "wait-on-362-someone-else.service")))

    got = wait_on("unit", "wait-on-362-subject.service", "--max", "1", poll=1)

    assert got.returncode in (0, 3), got.stdout + got.stderr
    assert "REFUSED" not in got.stderr, got.stderr


@pytest.mark.parametrize("kind,name", [
    ("unit", "wait-on-362-subject.service"), ("file", "/")])
def test_362_A_SEAM_NAMING_A_MISSING_FILE_IS_EXIT_2(tmp_path, monkeypatch, kind, name):
    """A seam that names no file is a broken test, not a process outside every
    unit: exit 2, naming the variable and the path, for every kind. FAILS on
    the pre-362 tool, which never reads the variable."""
    gone = tmp_path / "no-such-cgroup"
    monkeypatch.setenv("WAIT_ON_SELF_CGROUP", str(gone))

    got = wait_on(kind, name, "--max", "1", poll=1)

    assert got.returncode == 2, got.stdout + got.stderr
    assert "WAIT_ON_SELF_CGROUP" in got.stderr and str(gone) in got.stderr, got.stderr
    assert "does not exist" in got.stderr, got.stderr


def test_362_AN_UNREADABLE_SEAM_IS_EXIT_2_AND_NEVER_NOT_MY_UNIT(tmp_path, monkeypatch):
    """The third state. A path that exists but cannot be read as a cgroup file
    (a directory) is exit 2: reading it as "no unit" would drop nothing from a
    glob and refuse nothing, which is the guard switched off in silence."""
    d = tmp_path / "a-directory"
    d.mkdir()
    monkeypatch.setenv("WAIT_ON_SELF_CGROUP", str(d))

    got = wait_on("unit", "wait-on-362-subject.service", "--max", "1", poll=1)

    assert got.returncode == 2, got.stdout + got.stderr
    assert "UNREADABLE" in got.stderr and str(d) in got.stderr, got.stderr


def test_362_A_NON_DEFAULT_SEAM_IS_PRINTED_FIRST_AND_THE_DEFAULT_IS_NOT(
        tmp_path, monkeypatch):
    """A production run can never use the seam silently: when it is set, the
    wait's FIRST line (stderr, so the one-line stdout contract holds) names it
    as a TEST SEAM with its path and the unit it read. Unset, no such line.
    FAILS on the pre-362 tool, which prints nothing."""
    seam = _seam(tmp_path, "wait-on-362-someone-else.service")
    monkeypatch.setenv("WAIT_ON_SELF_CGROUP", str(seam))

    got = wait_on("file", "/", "--max", "1", poll=1)

    assert got.returncode == 0, got.stdout + got.stderr
    first = got.stderr.splitlines()[0] if got.stderr else ""
    assert "WAIT_ON_SELF_CGROUP" in first and "TEST SEAM" in first, got.stderr
    assert str(seam) in first and "wait-on-362-someone-else.service" in first, first
    one_line(got)

    monkeypatch.delenv("WAIT_ON_SELF_CGROUP")
    plain = wait_on("file", "/", "--max", "1", poll=1)
    assert plain.returncode == 0, plain.stdout + plain.stderr
    assert "WAIT_ON_SELF_CGROUP" not in plain.stderr, plain.stderr


def test_362_THE_SEAM_IS_DOCUMENTED_BESIDE_THE_GUARD_AS_A_TEST_SEAM():
    text = SCRIPT.read_text()
    assert "WAIT_ON_SELF_CGROUP" in text
    assert "IS A TEST SEAM" in text


# ------------------------------------------------ the convention it is part of


def test_345_THE_DETACHED_FORM_AND_THE_WAIT_ARE_DOCUMENTED_TOGETHER():
    """A tool whose callers do not know it exists is the rule that was written
    and did not happen. The header carries the `systemd-run --user` form
    CLAUDE.md requires and the `wait_on.sh unit` line that follows it, so the
    two halves of one wait are never read apart."""
    text = SCRIPT.read_text()
    assert "systemd-run --user --unit=" in text, text[:200]
    assert "WorkingDirectory=" in text
    assert "tools/wait_on.sh unit" in text
    #: AND THE CAUSE IS NAMED WITH ITS MEASUREMENT, because the brief asks the
    #: tool to fit the measured cause and not a guess about it -- and the first
    #: guess available (a blocked foreground `sleep`) was FALSE on this box:
    #: sleeps of 20 to 240 seconds appear in that transcript and ran.
    assert "MEASURED IN THE gx10-2 PARENT'S OWN TRANSCRIPT" in text
    assert "capped at TEN MINUTES" in text
    assert "22,266 Bash calls" in text


def test_345_NO_BOX_PATH_IS_SPELLED_AND_THE_TREE_IS_DERIVED():
    """The two boxes do not spell their checkouts the same way; the denominator
    is asserted so an absent `/home/` proves something."""
    text = SCRIPT.read_text()
    code = NL.join(ln for ln in text.splitlines()
                   if not ln.lstrip().startswith("#"))
    assert "WAIT_ON_REPO" in code
    assert "BASH_SOURCE" in code
    assert "/home/" not in code, [ln for ln in code.splitlines() if "/home/" in ln]
