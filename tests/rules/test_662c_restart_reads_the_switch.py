"""Brief 662c: the decision-220 check is a test of the landing.

A restart that publishes a landing with a default-on switch names it with
`--switch`, and the step line reads it from the RUNNING brain child's environ
-- that one name only -- and prints it. 662 shipped the clip-0 head trim on by
default and the running brain had it off from a September `brain.env` line;
nothing in the restart said so.
"""

from __future__ import annotations

import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
import restart_ordered  # noqa: E402

WRAPPER = 4100
CHILD = 4123
SECRET = "s3cr3t-token-value-never-printed"


def fake_proc(root: pathlib.Path, environ: dict[str, str], *, children=(CHILD,)) -> str:
    task = root / str(WRAPPER) / "task" / str(WRAPPER)
    task.mkdir(parents=True)
    (task / "children").write_text(" ".join(str(c) for c in children) + " ")
    # The wrapper's own environ says ON: a reader of the wrapper would be wrong.
    (root / str(WRAPPER) / "environ").write_bytes(b"BRAIN_CLAUSE_TRIM_HEAD=1\0")
    for kid in children:
        (root / str(kid)).mkdir(parents=True, exist_ok=True)
        blob = b"".join(f"{k}={v}".encode() + b"\0" for k, v in environ.items())
        (root / str(kid) / "environ").write_bytes(blob)
    return str(root)


class _Proc:
    def __init__(self, returncode=0, stdout=""):
        self.returncode = returncode
        self.stdout = stdout


def runner(ran: list[list[str]]):
    def run(argv, check=False, **_kw):
        ran.append(list(argv))
        if argv[:3] == ["systemctl", "--user", "show"]:
            return _Proc(0, f"{WRAPPER}\n")
        return _Proc(0)
    return run


def answered(path, **_kw):
    return True, 1.0, 1, "answered"


def full(*_a, **_k):
    """BRIEF 745 (2): the started perception's stage row reads full."""
    return True, "perception mode: full (test)"


ENV = {
    "BRAIN_TOKEN": SECRET,
    "BRAIN_VOICE_TOKEN": SECRET,
    "PATH": "/usr/bin",
}


def test_an_off_switch_in_the_running_child_fails_the_landing(tmp_path, capsys):
    """RED BEFORE 662c: `--switch` did not exist (argparse exit 2)."""
    root = fake_proc(tmp_path, {**ENV, "BRAIN_CLAUSE_TRIM_HEAD": "0"})
    ran: list[list[str]] = []
    rc = restart_ordered.main(
        ["--socket", "/nonexistent.sock", "--switch", "BRAIN_CLAUSE_TRIM_HEAD"],
        run=runner(ran), wait=answered, stages=full, proc_root=root)
    out = capsys.readouterr().out
    assert rc == restart_ordered.EXIT_SWITCH_NOT_ON == 8
    line = next(x for x in out.splitlines() if "switch BRAIN_CLAUSE_TRIM_HEAD" in x)
    assert f"child pid {CHILD}" in line and f"MainPID {WRAPPER}" in line
    assert "off (0)" in line and "NOT LIVE" in line
    # The robot is still brought all the way up: perception is started.
    assert ran[-1] == ["systemctl", "--user", "start", "perception.service"]
    # The switch is read after the socket answered and before perception.
    assert ["systemctl", "--user", "show", "-p", "MainPID", "--value",
            "brain.service"] in ran


def test_an_unset_switch_is_on_and_the_restart_passes(tmp_path, capsys):
    root = fake_proc(tmp_path, ENV)
    rc = restart_ordered.main(
        ["--socket", "/nonexistent.sock", "--switch", "BRAIN_CLAUSE_TRIM_HEAD"],
        run=runner([]), wait=answered, stages=full, proc_root=root)
    out = capsys.readouterr().out
    assert rc == restart_ordered.EXIT_OK
    assert "switch BRAIN_CLAUSE_TRIM_HEAD" in out and ": on (unset" in out


def test_only_the_named_switch_is_ever_printed(tmp_path, capsys):
    """incidents.md: one name from an environ, never the rest of it."""
    root = fake_proc(tmp_path, {**ENV, "BRAIN_CLAUSE_TRIM_HEAD": SECRET})
    rc = restart_ordered.main(
        ["--socket", "/nonexistent.sock", "--switch", "BRAIN_CLAUSE_TRIM_HEAD"],
        run=runner([]), wait=answered, stages=full, proc_root=root)
    out = capsys.readouterr().out
    assert SECRET not in out
    assert "BRAIN_TOKEN" not in out and "BRAIN_VOICE_TOKEN" not in out
    assert "PATH" not in out
    # A value that is not a switch word is not printed, and is not "on".
    assert "set, value not printed" in out
    assert rc == restart_ordered.EXIT_SWITCH_NOT_ON


def test_the_wrapper_is_never_read_in_place_of_the_child(tmp_path, capsys):
    """No child, or two: UNREAD and exit 8, even though the wrapper says 1."""
    root = fake_proc(tmp_path, {"BRAIN_CLAUSE_TRIM_HEAD": "1"}, children=())
    rc = restart_ordered.main(
        ["--socket", "/nonexistent.sock", "--wait-only",
         "--switch", "BRAIN_CLAUSE_TRIM_HEAD"],
        run=runner([]), wait=answered, stages=full, proc_root=root)
    out = capsys.readouterr().out
    assert rc == restart_ordered.EXIT_SWITCH_NOT_ON
    assert "UNREAD" in out and "never read in its place" in out


def test_wait_only_reads_the_switch_of_the_running_brain(tmp_path, capsys):
    root = fake_proc(tmp_path, {"BRAIN_CLAUSE_TRIM_HEAD": "1"})
    ran: list[list[str]] = []
    rc = restart_ordered.main(
        ["--socket", "/nonexistent.sock", "--wait-only",
         "--switch", "BRAIN_CLAUSE_TRIM_HEAD"],
        run=runner(ran), wait=answered, stages=full, proc_root=root)
    assert rc == restart_ordered.EXIT_OK
    assert "on (1)" in capsys.readouterr().out
    assert all(a[2] == "show" for a in ran)  # nothing restarted


@pytest.mark.parametrize("bad", ["brain_x", "A=B", "X;rm", ""])
def test_a_switch_that_is_not_an_env_name_is_refused(bad, capsys):
    ran: list[list[str]] = []
    rc = restart_ordered.main(["--socket", "/x.sock", "--switch", bad],
                              run=runner(ran), wait=answered, stages=full)
    assert rc == restart_ordered.EXIT_REFUSED_UNIT
    assert ran == []


def test_no_switch_named_reads_nothing(tmp_path):
    ran: list[list[str]] = []
    rc = restart_ordered.main(["--socket", "/nonexistent.sock"],
                              run=runner(ran), wait=answered, stages=full,
                              proc_root=str(tmp_path / "absent"))
    assert rc == restart_ordered.EXIT_OK
    assert not any(a[2] == "show" for a in ran)
