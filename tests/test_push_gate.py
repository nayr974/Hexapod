"""`tools/push_gate.sh` driven end to end against a LOCAL bare remote.

**WHY THIS EXISTS AND WHY IT IS NOT A SMOKE TEST.** The script replaces two sequences
that lived in a session scratchpad under `/tmp` and did not survive a reboot
(2026-10-08), while `tools/four_gates.sh` did because it had been ruled tracked two
days earlier. Those sequences existed because the push had been assembled WRONGLY BY
HAND TWICE in one day: `union_check <base> <head> && git push` with no rebase between
answers about a union the push would not create, and git's non-fast-forward rejection
was then the only gate. **A gate that lives in /tmp is not a gate, and a gate with no
test is a claim** -- which is exactly what tracking `four_gates.sh` proved, since its
test found two faults the same hour.

**THE REMOTE IS A LOCAL BARE REPO**, so every push, fetch and non-fast-forward
rejection is real and nothing touches the network or GitHub. The fixture carries a
copy of the repo's own `tools/union_check.py` and 50 throwaway files under `tools/`,
because union_check exits 2 below `--min-tracked 50` rather than returning a verdict
from a population too small to trust -- so the fixture has to satisfy the real
denominator guard rather than dodge it.

**EVERY REFUSAL IS DRIVEN, not asserted from reading the source.** `bash -n` checks
the grammar and not the argv (CLAUDE.md: a `docker run` script passed `bash -n`,
carried a header saying it had not been run, and died at docker's argument parsing on
the other box).
"""

from __future__ import annotations

import itertools
import pathlib
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tools" / "push_gate.sh"
NL = chr(10)


#: 353: THE FAKE TIMER GRID. One user timer, `hexapod-nightly-receipt.timer`,
#: planted by writing `elapse` (epoch), `run` (seconds) and `prior` (the
#: service's ActiveState BEFORE the elapse: the last run's `failed`, or
#: `inactive`) under `$LAND_FAKE_TIMERS`. Its state is a pure function of the
#: wall clock, as the real one's is: before `elapse` it has NOT fired and the
#: service reads `prior`; from `elapse` to `elapse + run` the service is
#: `activating` (a oneshot); after that it is `inactive`, and the timer's
#: `LastTriggerUSec` is `elapse` and its next elapse a day later. With no
#: fixture the grid is EMPTY. Every call is logged with its epoch.
FAKE_SYSTEMCTL = r"""#!/usr/bin/env bash
dir=${LAND_FAKE_TIMERS:-}
[ -n "$dir" ] && printf '%s %s\n' "$(date -u +%s)" "$*" >> "$dir/calls.log"
mgr=system; args=()
for a in "$@"; do
  case "$a" in --user) mgr=user ;; --) ;; *) args+=("$a") ;; esac
done
verb=${args[0]:-}
unit=${args[$(( ${#args[@]} - 1 ))]}
now=$(date -u +%s)
stamp() { date -u -d "@$1" +'%a %Y-%m-%d %H:%M:%S UTC'; }
T=hexapod-nightly-receipt.timer
S=hexapod-nightly-receipt.service
have=0
if [ -n "$dir" ] && [ -f "$dir/elapse" ]; then
  have=1; E=$(cat "$dir/elapse"); R=$(cat "$dir/run"); P=$(cat "$dir/prior")
fi
state() {
  if [ "$now" -lt "$E" ]; then echo "$P"
  elif [ "$now" -lt $(( E + R )) ]; then echo activating
  else echo inactive; fi
}
case "$verb" in
  list-units)
    if [ "$have" = 1 ] && [ "$mgr" = user ]; then echo "$T loaded active waiting $T"; fi
    exit 0 ;;
  show)
    [ "$have" = 1 ] || { echo "no fixture for $unit" >&2; exit 1; }
    case "$unit" in
      "$T")
        if [ "$now" -ge "$E" ]; then last=$(stamp "$E"); next=$(stamp $(( E + 86400 )))
        else last=$(stamp $(( E - 86400 ))); next=$(stamp "$E"); fi
        printf 'Id=%s\nLoadState=loaded\nUnit=%s\n' "$T" "$S"
        printf 'FragmentPath=/home/u/.config/systemd/user/%s\nPersistent=yes\n' "$T"
        printf 'NextElapseUSecRealtime=%s\nNextElapseUSecMonotonic=0\n' "$next"
        printf 'LastTriggerUSec=%s\n' "$last" ;;
      "$S")
        if [ "$now" -ge "$E" ]; then ex=$(stamp "$E"); else ex=$(stamp $(( E - 86400 ))); fi
        printf 'ActiveState=%s\nInactiveExitTimestamp=%s\n' "$(state)" "$ex" ;;
      *) exit 1 ;;
    esac ;;
  is-active)
    if [ "$have" = 1 ] && [ "$unit" = "$S" ]; then state; else echo inactive; fi ;;
  *) exit 1 ;;
esac
"""


SELF_CGROUP_NOT_THE_NIGHTLY = (
    "0::/user.slice/user-1000.slice/user@1000.service/app.slice/"
    "push-gate-362-not-the-nightly.service")
SELF_CGROUP_THE_NIGHTLY = (
    "0::/user.slice/user-1000.slice/user@1000.service/app.slice/"
    "hexapod-nightly-receipt.service")


@pytest.fixture(autouse=True)
def _no_arm_can_reach_the_operators_hold_record(tmp_path, monkeypatch):
    """**EVERY ARM IN THIS FILE RUNS WITH AN ISOLATED HOLD RECORD, BY CONSTRUCTION.**

    FOUND BY THE FIRST REAL USE, 2026-10-18T00:0xZ, and it is the 2026-10-15 rule
    against itself: `gate()` and `gate_as()` below pass `PUSH_HOLD_DIR` as an
    argument, which is right, and FIVE arms that predate 209 build their own env
    (`drive_probe`, the four `.venv`/probe shapes) and so inherited NOTHING. The
    gate then fell back to its real default, `~/.local/state/hexapod/`, read the
    hold this operator had just recorded from the other box's announcement, and
    answered 7 where the arm wanted 13 -- five green arms turned red with no edit
    to the tree, by a file outside it. That is exactly the family this suite's own
    comments name: a check whose soundness depends on WHERE it runs and never says
    so. A per-helper argument cannot fix it, because the next helper written will
    forget again; the fixture is autouse so forgetting is unreachable.

    It sets the environment the CHILD inherits, so every `{**os.environ}` copy in
    this file carries it, and `gate()`'s `setdefault` still gives each arm its own
    directory under its own `work.parent`.
    """
    monkeypatch.setenv("PUSH_HOLD_DIR", str(tmp_path / "hold-isolated"))
    #: 348: `--land` asks `span_tests.py` which test files the span reaches,
    #: and the fixture tree carries no copy -- so every arm is pointed at THE
    #: REAL ONE, the seam naming which tool answers, as `$PUSH_RECEIPT_MODE`
    #: does. Its population floor is met by `work`'s filler test files.
    monkeypatch.setenv("PUSH_SPAN_TESTS", str(REPO / "tools" / "span_tests.py"))
    monkeypatch.setenv("PUSH_BOX", "boxA")
    #: 353: `--land` reads THIS BOX'S TIMER GRID before its first gate, and
    #: the real grid holds `hexapod-nightly-receipt.timer`, which fires at
    #: 09:30Z. **No arm in this file may read it, let alone wait on it**, so
    #: every arm gets a FAKE `systemctl` first on PATH (an empty grid unless
    #: the arm plants a timer under `$LAND_FAKE_TIMERS`), the real predicate
    #: and the real waiter by seam (the fixture tree carries neither), and an
    #: empty receipt archive so no arm reads `~/bench-archive`.
    fake = tmp_path / "fake-systemctl"
    fake.mkdir()
    (fake / "systemctl").write_text(FAKE_SYSTEMCTL)
    (fake / "systemctl").chmod(0o755)
    import os as _os
    monkeypatch.setenv("PATH", str(fake) + ":" + _os.environ.get("PATH", ""))
    monkeypatch.delenv("LAND_FAKE_TIMERS", raising=False)
    monkeypatch.setenv("PUSH_ARM_WATCHER", str(REPO / "tools" / "arm_watcher.sh"))
    monkeypatch.setenv("PUSH_WAIT_ON", str(REPO / "tools" / "wait_on.sh"))
    archive = tmp_path / "land-receipt-archive"
    archive.mkdir()
    monkeypatch.setenv("PUSH_LAND_RECEIPT_ARCHIVE", str(archive))
    #: 362: THE WAITER'S SELF-UNIT READ IS A FIXTURE TOO. The fake nightly
    #: keeps its REAL name (`hexapod-nightly-receipt.service`, which is what
    #: the lander matches), so an arm run INSIDE the real nightly unit had the
    #: real waiter read the real `/proc/self/cgroup`, find that very name and
    #: refuse -- the 2026-11-02..05 nightlies were red on exactly that. The
    #: seam names a unit no arm waits on, so every arm here passes identically
    #: inside ANY unit; the 362 guard arm below re-points it at the nightly's.
    seam = tmp_path / "self-cgroup"
    seam.write_text(SELF_CGROUP_NOT_THE_NIGHTLY + NL)
    monkeypatch.setenv("WAIT_ON_SELF_CGROUP", str(seam))


def git(cwd: pathlib.Path, *args: str) -> str:
    out = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    assert out.returncode == 0, f"git {args}: {out.stderr}"
    return out.stdout.strip()


def gate(work: pathlib.Path, *args: str) -> subprocess.CompletedProcess:
    """The script, with its repo root pointed at the fixture by the documented override.

    **BOTH uv GUARDS ARE STRIPPED FROM THE INHERITED ENVIRONMENT (task 162 item 5).**
    An agent runs this suite with `UV_PROJECT_ENVIRONMENT` and `UV_NO_SYNC` exported in
    its own shell -- that is what CLAUDE.md tells it to do -- and `{**os.environ}` then
    hands the gate a guard the gate did not set. Measured here: the `.venv` arms below
    PASSED against the PRE-FIX script for exactly that reason, which would have read as
    "the fault is not reachable" when it was only being masked by the operator's shell.
    So the drive asserts what THIS SCRIPT exports, never what the caller happened to.
    """
    import os

    env = {k: v for k, v in os.environ.items()
           if k not in ("UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC")}
    #: TASK 209: the hold record and the box name are ARGUMENTS here for the same
    #: reason the root is -- a check whose soundness depends on WHERE it runs and
    #: never says so is the five-instance family of 2026-10-17. `PUSH_HOLD_DIR`
    #: keeps every arm's record inside its own `tmp_path` (the real one lives under
    #: `~/.local/state/hexapod/` and this suite must never touch it), and `PUSH_BOX`
    #: is what makes "the OTHER box has taken origin" drivable at all.
    #: SET, not `setdefault`: the autouse fixture above puts an isolated directory
    #: in the environment for every arm, and a `setdefault` would then leave this
    #: helper's per-fixture path unused and `hold_file()` pointing at a record the
    #: gate never wrote. The two isolations have different jobs -- the fixture makes
    #: the operator's record unreachable from ANY helper, this line gives the arms
    #: that go through `gate()` a path they can also read back from Python.
    env["PUSH_HOLD_DIR"] = str(work.parent / "hold")
    env["PUSH_BOX"] = "boxA"
    return subprocess.run(
        ["bash", str(SCRIPT), *args], capture_output=True, text=True,
        cwd=work, env={**env, "PUSH_GATE_REPO": str(work), "PYTHONPATH": ""})


def gate_as(work: pathlib.Path, box: str, *args: str) -> subprocess.CompletedProcess:
    """The gate run as ANOTHER box, sharing this fixture's origin and nothing else.

    Its hold record is its own directory, because a hold record is per box by
    construction: it is what THIS box was told, and two boxes reading one file would
    be the shared-append-only-log fault (CLAUDE.md, the handoff).
    """
    import os

    env = {k: v for k, v in os.environ.items()
           if k not in ("UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC")}
    env["PUSH_HOLD_DIR"] = str(work.parent / f"hold-{box}")
    env["PUSH_BOX"] = box
    return subprocess.run(
        ["bash", str(SCRIPT), *args], capture_output=True, text=True,
        cwd=work, env={**env, "PUSH_GATE_REPO": str(work), "PYTHONPATH": ""})


@pytest.fixture()
def work(tmp_path):
    """A bare 'origin' and a clone wired like the real repo, with a lint target."""
    bare = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)],
                   check=True, capture_output=True)
    w = tmp_path / "work"
    subprocess.run(["git", "clone", "-q", str(bare), str(w)], check=True,
                   capture_output=True)
    git(w, "config", "user.email", "t@example.invalid")
    git(w, "config", "user.name", "t")
    git(w, "config", "commit.gpgsign", "false")

    (w / "tools").mkdir()
    shutil.copy(REPO / "tools" / "union_check.py", w / "tools" / "union_check.py")
    #: 312 (d): the ref namespace's OWNER travels with the tree, exactly as
    #: `union_check.py` does -- the gate asks `$REPO/tools/`, so a fixture
    #: without it would drive a gate that cannot read origin's take refs at
    #: all and would read that silence as "nothing is held", which is the
    #: 2026-10-22 absent-writer fault inside the suite meant to catch it.
    shutil.copy(REPO / "tools" / "push_take.py", w / "tools" / "push_take.py")
    #: THE REAL DENOMINATOR GUARD, satisfied rather than dodged: union_check exits 2
    #: below 50 tracked files under tests/ or tools/.
    for i in range(55):
        (w / "tools" / f"filler_{i:02d}.py").write_text(f"X = {i}" + NL)
    #: 348: and 55 under `tests/`, because `--land` now asks the real
    #: `span_tests.py`, which refuses below 50 tracked test files rather than
    #: report a scan of almost nothing. They name and import nothing.
    (w / "tests").mkdir()
    for i in range(55):
        (w / "tests" / f"test_filler_{i:02d}.py").write_text(
            "def test_f():" + NL + "    assert True" + NL)
    (w / "docs").mkdir()
    (w / "docs" / "note.md").write_text("one" + NL)
    for pkg in ("brain", "mind", "perception", "body", "console", "tests",
                "deploy", "prompts"):
        (w / pkg).mkdir(exist_ok=True)
        (w / pkg / "keep.txt").write_text("k" + NL)
    (w / "Makefile").write_text("lint:" + NL + "\t@true" + NL)
    (w / "pyproject.toml").write_text("[tool.x]" + NL)
    (w / "uv.lock").write_text("lock" + NL)
    git(w, "add", "-A")
    git(w, "commit", "-q", "-m", "base")
    git(w, "push", "-q", "origin", "HEAD:main")
    git(w, "remote", "set-head", "origin", "main")
    return w


def commit_docs(w: pathlib.Path, text: str, name: str = "note.md") -> str:
    (w / "docs" / name).write_text(text + NL)
    git(w, "add", f"docs/{name}")
    git(w, "commit", "-q", "-m", f"docs {name}")
    return git(w, "rev-parse", "HEAD^{tree}")


def commit_code(w: pathlib.Path, text: str) -> str:
    (w / "brain" / "keep.txt").write_text(text + NL)
    git(w, "add", "brain/keep.txt")
    git(w, "commit", "-q", "-m", "code")
    return git(w, "rev-parse", "HEAD^{tree}")


def land_on_origin(w: pathlib.Path, *, code: bool) -> None:
    """Move origin/main underneath us, from a second clone, as the other box would."""
    other = w.parent / f"other{'_code' if code else '_docs'}"
    subprocess.run(["git", "clone", "-q", str(w.parent / "origin.git"), str(other)],
                   check=True, capture_output=True)
    git(other, "config", "user.email", "o@example.invalid")
    git(other, "config", "user.name", "o")
    git(other, "config", "commit.gpgsign", "false")
    target = other / ("brain" / pathlib.Path("keep.txt")) if code else \
        other / "docs" / "other.md"
    target.write_text("from the other box" + NL)
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", "other box")
    git(other, "push", "-q", "origin", "HEAD:main")


# ------------------------------------------------------------------ the shape


def test_NO_BOX_PATH_IS_SPELLED_and_the_root_is_DERIVED():
    """The two boxes do not spell `~/Repos` the same way, and `check_live.py:25`
    hardcoded one of them and had therefore never run on the other. The denominator is
    asserted: an absent `/home/` proves nothing about a script that derives nothing."""
    text = SCRIPT.read_text()
    assert "/home/" not in text, [ln for ln in text.splitlines() if "/home/" in ln]
    assert "BASH_SOURCE" in text, "the root is not derived from the file's own location"
    assert "PUSH_GATE_REPO" in text, "no override for a worktree or a fixture"


def test_THE_GRAMMAR_IS_CHECKED_and_every_mode_is_also_DRIVEN():
    got = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
    assert got.returncode == 0, got.stderr


def test_THE_USAGE_REFUSALS(work):
    assert gate(work).returncode == 2
    assert gate(work, "--push").returncode == 2
    assert gate(work, "--push-docs-union").returncode == 2
    assert "usage" in gate(work, "--push").stdout.lower()


def test_IT_REFUSES_A_ROOT_THAT_IS_NOT_THE_REPO(tmp_path):
    import os

    bare = tmp_path / "empty"
    bare.mkdir()
    got = subprocess.run(["bash", str(SCRIPT), "--prepare"], capture_output=True,
                         text=True, env={**os.environ, "PUSH_GATE_REPO": str(bare)})
    assert got.returncode == 2
    assert "not a git repo" in got.stdout


# ------------------------------------------------------------ the CODE push


def test_A_WRONG_RECEIPTED_TREE_IS_REFUSED(work):
    commit_docs(work, "two")
    got = gate(work, "--push", "0" * 40)
    assert got.returncode == 4, got.stdout
    assert "the tree has moved since the receipt" in got.stdout


def test_A_DIRTY_TREE_IS_REFUSED(work):
    tree = commit_docs(work, "two")
    (work / "docs" / "dirty.md").write_text("uncommitted" + NL)
    got = gate(work, "--push", tree)
    assert got.returncode == 4, got.stdout
    assert "TREE DIRTY" in got.stdout


def test_ORIGIN_MOVING_UNDER_A_RECEIPT_IS_REFUSED(work):
    """The receipt certified a union that is no longer the one the push would create."""
    tree = commit_docs(work, "two")
    land_on_origin(work, code=True)
    got = gate(work, "--push", tree)
    assert got.returncode == 5, got.stdout
    assert "origin/main is not an ancestor" in got.stdout


def test_THE_CODE_PUSH_LANDS_AND_IS_VERIFIED_AT_ORIGIN(work):
    tree = commit_code(work, "mine")
    head = git(work, "rev-parse", "HEAD")
    got = gate(work, "--push", tree)
    assert got.returncode == 0, got.stdout + got.stderr
    assert f"ON ORIGIN {head}" in got.stdout
    #: THE OUTCOME, read from the remote itself rather than from the script's word.
    assert git(work, "ls-remote", "origin", "refs/heads/main").split()[0] == head


# -------------------------------------------------- the DOCS-ONLY UNION route


def test_CODE_IN_THE_INCOMING_SPAN_REFUSES_THE_UNION_ROUTE(work):
    """The one case where a receipt survives a rebase is docs-only incoming. Code
    arriving means the receipt is retaken, not reasoned around."""
    tree = commit_docs(work, "mine")
    land_on_origin(work, code=True)
    got = gate(work, "--push-docs-union", tree)
    assert got.returncode == 5, got.stdout
    assert "not docs-only" in got.stdout


def test_A_MOVED_CODE_SUBTREE_REFUSES_THE_UNION_ROUTE(work):
    """The receipted tree id legitimately moves under a docs-only rebase, so "the tree
    matches" becomes "every code subtree matches" -- compared by TREE HASH, which is
    recursive content, where a path listing would compare names."""
    commit_docs(work, "mine")
    stale = git(work, "rev-parse", "HEAD~1^{tree}")   # before my own docs commit
    commit_code(work, "moved after the receipt")
    land_on_origin(work, code=False)
    got = gate(work, "--push-docs-union", stale)
    assert got.returncode == 6, got.stdout
    assert "DIFFERS brain" in got.stdout
    assert "code subtree(s) moved since the receipt" in got.stdout


def test_A_MOVED_console_SUBTREE_REFUSES_THE_UNION_ROUTE(work):
    """**189 step 0c, and it is a real miss rather than a hypothetical.**

    gx10-1's `--push-docs-union` for task 188 reported eleven subtrees
    byte-identical to the receipted tree and never compared `console/`, which
    is where 188's 115 lines lived. It was found because a subagent's stat
    disagreed with the step line, not by the gate.

    `console/` is LIVE-SERVED, not a static asset: `console/__init__.py:63`
    resolves `DEFAULT_CONSOLE_DIR` to that directory and `:175` mounts it as
    `StaticFiles` in the running brain, so a change there is published by the
    same restart as a change under `brain/` -- the pull-is-the-publish rule,
    with no `.py` in it.

    The arm is `test_A_MOVED_CODE_SUBTREE_REFUSES_THE_UNION_ROUTE` with the
    plant moved into `console/`: before 0c this route exited 0 and pushed.
    """
    commit_docs(work, "mine")
    stale = git(work, "rev-parse", "HEAD~1^{tree}")
    (work / "console" / "index.html").write_text("<p>moved after the receipt</p>" + NL)
    git(work, "add", "console/index.html")
    git(work, "commit", "-q", "-m", "a console change the receipt never saw")
    land_on_origin(work, code=False)
    got = gate(work, "--push-docs-union", stale)
    assert got.returncode == 6, got.stdout
    assert "DIFFERS console" in got.stdout, got.stdout
    assert "code subtree(s) moved since the receipt" in got.stdout


#: Every top-level tracked entry that is NOT certified as code, with the reason
#: it is not. Declared here rather than derived, so adding one is a decision
#: somebody wrote down: the test below requires the union of this set and
#: `CODE_SUBTREES` to COVER the tree, so a new top-level directory reds rather
#: than being quietly uncertified.
NOT_CERTIFIED = {
    #: the docs-only route's own prefixes (`union_check.DOCS_PREFIXES`)
    "bench/": "a results and artefact store; no module imports it",
    "docs/": "the record",
    #: top-level prose, which the docs-only rule names explicitly
    "AGENTS.md": "prose", "CLAUDE.md": "prose", "DESIGN-SUMMARY.md": "prose",
    "README.md": "prose", "REWRITE-PLAN.md": "prose",
    "RRROBOT-ONDEVICE-REVIEW.md": "prose",
    #: placeholders: five files, four of them `.gitkeep`, no unit reads them
    "base/": "a placeholder tree for the ROS2 base; nothing serves it",
    #: git's own metadata. NOT prose and NOT nothing -- `.gitignore` decides
    #: what `git ls-files` returns and so what every lint population IS -- but
    #: it is not a subtree a receipt can compare by tree hash, and the honest
    #: statement is that it is uncovered rather than that it is docs.
    ".gitattributes": "git metadata, UNCOVERED by the receipt",
    ".gitignore": "git metadata, UNCOVERED by the receipt; it defines the "
                  "lint population, which is a named gap and not a dismissal",
}


def test_EVERY_TOP_LEVEL_PATH_IS_CERTIFIED_OR_DECLARED_DOCS():
    """**A list typed once and never compared to what it covers** is the shape
    that let `console/` sit uncertified from the day the directory existed.
    Adding a twelfth entry by hand repairs one instance and leaves the shape.

    So the real repair is this assertion: every top-level tracked entry of the
    REAL repo is either in `CODE_SUBTREES` or in `NOT_CERTIFIED` above, with a
    stated reason. A new top-level directory -- the next `console/` -- fails
    here on the day it lands, in a file its author is not editing, which is
    the only kind of reminder that works.

    Read from `git ls-files` and not from a directory walk, because the gate's
    population is the TRACKED tree (the 2026-09-27 shadow-lint finding: a walk
    linted two untracked build artefacts on one box and not the other).
    """
    import re
    script = (REPO / "tools" / "push_gate.sh").read_text()
    m = re.search(r"^CODE_SUBTREES=\((.*?)\)$", script, re.M)
    assert m, "CODE_SUBTREES is not where this test expects it"
    certified = set(m.group(1).split())
    assert "console" in certified, "189 step 0c"

    listed = subprocess.run(["git", "ls-files"], cwd=REPO, check=True,
                            capture_output=True, text=True).stdout.split()
    top = {p.split("/")[0] + "/" if "/" in p else p for p in listed}
    assert len(top) > 15, f"only {len(top)} top-level entries -- the listing failed"

    uncovered = sorted(
        e for e in top
        if e not in NOT_CERTIFIED and e.rstrip("/") not in certified)
    assert uncovered == [], (
        f"{len(uncovered)} top-level path(s) are neither certified by the push "
        f"gate nor declared docs: {uncovered}. Add each to CODE_SUBTREES in "
        f"tools/push_gate.sh, or to NOT_CERTIFIED here WITH ITS REASON.")

    #: AND THE CONTROL, so the assertion above is known to be able to fail: a
    #: planted top-level name is uncovered by both sets.
    planted = top | {"a_new_top_level_dir/"}
    assert [e for e in sorted(planted)
            if e not in NOT_CERTIFIED and e.rstrip("/") not in certified] == \
        ["a_new_top_level_dir/"]


def test_THE_UNION_ROUTE_LANDS_WHEN_ONLY_DOCS_ARRIVED(work):
    tree = commit_code(work, "mine")
    land_on_origin(work, code=False)
    got = gate(work, "--push-docs-union", tree)
    assert got.returncode == 0, got.stdout + got.stderr
    assert "union lint 0" in got.stdout
    assert "ON ORIGIN" in got.stdout
    for sub in ("brain", "mind", "tools", "Makefile"):
        assert f"same    {sub}" in got.stdout


def test_A_RED_UNION_LINT_REFUSES_THE_UNION_ROUTE(work):
    tree = commit_code(work, "mine")
    land_on_origin(work, code=False)
    (work / "Makefile").write_text("lint:" + NL + "\t@false" + NL)
    git(work, "add", "Makefile")
    git(work, "commit", "-q", "-m", "a red lint")
    tree = git(work, "rev-parse", "HEAD^{tree}")
    got = gate(work, "--push-docs-union", tree)
    #: 7, NOT 14: a red union lint is the caller's own tree failing, and the hold
    #: refusal 209 added is the other box asking for the line. Different remedies,
    #: different codes -- see `test_NO_TWO_REFUSALS_...SHARE_AN_EXIT_CODE`.
    assert got.returncode == 7, got.stdout
    assert "UNION LINT RED" in got.stdout


# ------------------------------------------------------ the pure DOCS push


def test_A_CODE_PATH_REFUSES_THE_NO_RECEIPT_DOCS_PUSH(work):
    commit_code(work, "mine")
    got = gate(work, "--push-docs")
    assert got.returncode == 4, got.stdout
    assert "not docs-only" in got.stdout


def test_THE_DOCS_PUSH_LANDS_WITH_NO_RECEIPT(work):
    commit_docs(work, "mine")
    head = git(work, "rev-parse", "HEAD")
    got = gate(work, "--push-docs")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "outgoing verdict 0" in got.stdout
    assert f"ON ORIGIN {head}" in got.stdout


# ------------------------------------------------------------------ prepare


def test_PREPARE_REPORTS_WHAT_THE_REBASE_BROUGHT_AND_DOES_NOT_PUSH(work):
    commit_docs(work, "mine")
    head_before = git(work, "rev-parse", "HEAD")
    land_on_origin(work, code=True)
    got = gate(work, "--prepare")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "incoming verdict 3" in got.stdout, "a code path arrived and must say so"
    assert "RECEIPT-TREE" in got.stdout and "RECEIPT-HEAD" in got.stdout
    #: IT DID NOT PUSH: origin still lacks my commit (the rebase renamed it, so the
    #: check is that origin's tip is not an ancestor-or-equal of my pre-rebase head).
    remote = git(work, "ls-remote", "origin", "refs/heads/main").split()[0]
    assert remote != git(work, "rev-parse", "HEAD")
    assert remote != head_before


# -------------------------------------------- the ROOT CHECK, IN A WORKTREE


@pytest.fixture()
def worktree(work, tmp_path):
    """A real git WORKTREE off the fixture repo, removed again in teardown.

    In a worktree `.git` is a FILE (a `gitdir:` pointer), which is the state
    the root check was broken for."""
    wt = tmp_path / "wt"
    git(work, "worktree", "add", "-q", "-b", "receipt-tree", str(wt), "HEAD")
    yield wt
    #: no worktree leaks: remove, then prune as the belt.
    subprocess.run(["git", "worktree", "remove", "--force", str(wt)],
                   cwd=work, capture_output=True)
    subprocess.run(["git", "worktree", "prune"], cwd=work, capture_output=True)


def test_THE_ROOT_CHECK_ACCEPTS_A_WORKTREE_which_is_where_every_RECEIPT_is_taken(worktree):
    """`test -d "$REPO/.git"` exited 2 in a worktree, so the gate could not run
    in the ONE kind of tree a union receipt is ever taken in: CLAUDE.md puts an
    agent editing brain/, perception/, body/, mind/ or tests/ in a worktree and
    requires the receipt to certify the tree that will be pushed. Driven to a
    refusal only `do_push` can print, which is past the root check AND past the
    `cd "$REPO"`; no origin is touched."""
    assert (worktree / ".git").is_file(), "the fixture is not a worktree"
    got = gate(worktree)
    assert "not a git repo" not in got.stdout, got.stdout
    assert "usage" in got.stdout.lower(), got.stdout
    got = gate(worktree, "--push", "0" * 40)
    assert got.returncode == 4, got.stdout + got.stderr
    assert "the tree has moved since the receipt" in got.stdout, got.stdout


def test_A_STRAY_FILE_NAMED_DOT_GIT_IS_STILL_NOT_A_REPO(tmp_path):
    """The other side of the same assertion: `test -e` would accept this, and
    the worktree case must not be bought with a check that cannot refuse."""
    import os

    stray = tmp_path / "stray"
    stray.mkdir()
    (stray / ".git").write_text("not a gitdir pointer" + NL)
    got = subprocess.run(["bash", str(SCRIPT), "--prepare"], capture_output=True,
                         text=True, env={**os.environ, "PUSH_GATE_REPO": str(stray)})
    assert got.returncode == 2
    assert "not a git repo" in got.stdout


# ======================================================= TASK 162 ITEM 5: THE UNION LINT
#
# **THE FAULT.** `:156` (`--push-docs-union`) and `:173` (`--push-docs`) ran a bare
# `make lint >/dev/null 2>&1` with NEITHER uv guard, so a docs push taken from a
# worktree on gx10-1 built a ~249 MB venv in that worktree on the engine's NVMe
# (18:28:42Z, 8 s before the push, the engine serving him since 18:23:53Z), printed
# `union lint 0` over the write it had just made, and sent the one line that announces
# it (`Creating virtual environment at: .venv`) to /dev/null. Found four hours later by
# an agent reading the directory's BIRTH TIME, not by the operator and not by anything
# on the push path.
#
# **THE LINT TARGET IN THESE ARMS IS A STAND-IN FOR uv, AND IT IS KEYED ON THE GUARD.**
# `make lint` here creates `.venv` and announces it EXACTLY WHEN
# `UV_PROJECT_ENVIRONMENT` is unset -- which is uv 0.12.9's measured behaviour on this
# box and the pre-fix call's exact condition. So the arms below do not assert that a
# string appears in a script; they drive the state the fault produced. On the pre-fix
# script `test_NO_VENV_IS_LEFT_UNDER_THE_WORKTREE_AFTER_A_DOCS_PUSH` fails with a
# `.venv` in the pushed tree, and the two refusal arms fail by LANDING THE PUSH.
#
# `UV_NO_SYNC=1` is NOT a substitute for the relocation and the stand-in does not
# pretend it is: measured on gx10-1 with uv 0.12.9 (2026-10-14), `UV_NO_SYNC=1` with
# `UV_PROJECT_ENVIRONMENT` pointed at a missing path still printed `Creating virtual
# environment at: .venv` and still created it.

#: The stand-in: it writes a venv only when the gate failed to relocate uv's.
LINT_LIKE_UV = NL.join([
    "lint:",
    '\t@if [ -z "$$UV_PROJECT_ENVIRONMENT" ]; then '
    'echo "Creating virtual environment at: .venv"; mkdir -p .venv; fi',
    '\t@echo "GUARD UV_PROJECT_ENVIRONMENT=[$$UV_PROJECT_ENVIRONMENT]"',
    '\t@echo "GUARD UV_NO_SYNC=[$$UV_NO_SYNC]"',
]) + NL

#: Announces a creation and writes nothing: the string detector alone.
LINT_ANNOUNCES_ONLY = NL.join([
    "lint:",
    '\t@echo "Creating virtual environment at: .venv"',
]) + NL

#: A REWORDED announcement, so the pattern is not pinned to one phrasing.
LINT_REWORDED = NL.join([
    "lint:",
    '\t@echo "Created a new venv in this directory"',
]) + NL

#: Writes the directory and says NOTHING -- the case a string detector cannot see.
LINT_SILENT_VENV = NL.join([
    "lint:",
    "\t@mkdir -p .venv",
    '\t@echo "quiet"',
]) + NL


def lint_target(w: pathlib.Path, body: str) -> None:
    """Install a lint recipe AND LAND IT ON ORIGIN.

    It has to be on origin/main before the push under test, or the Makefile would sit
    in the outgoing span and `union_check` would refuse the docs route at the verdict,
    which is a refusal several lines ABOVE the lint this file is about.
    """
    (w / "Makefile").write_text(body)
    git(w, "add", "Makefile")
    git(w, "commit", "-q", "-m", "a lint recipe that behaves like uv")
    git(w, "push", "-q", "origin", "HEAD:main")


def origin_tip(w: pathlib.Path) -> str:
    return git(w, "ls-remote", "origin", "refs/heads/main").split()[0]


def venvs_under(tree: pathlib.Path) -> list[pathlib.Path]:
    """Every `.venv` anywhere under the tree -- the FILESYSTEM fact, not a string."""
    return [p for p in tree.rglob(".venv")]


def test_THE_LINT_EXPORTS_BOTH_GUARDS_AND_ITS_OUTPUT_IS_KEPT(work):
    """(a) and (b) in one drive: the guards reach `make`, and the only way this arm can
    read them is that the output is no longer going to /dev/null.

    The venv path is DERIVED (`--git-common-dir`, whose parent is the main checkout) and
    the assertion is on the derived value, not on a literal: the two boxes do not spell
    `~/Repos` alike."""
    import os

    lint_target(work, LINT_LIKE_UV)
    commit_docs(work, "mine")
    got = gate(work, "--push-docs")
    assert got.returncode == 0, got.stdout + got.stderr
    live = os.path.realpath(work) + "/.venv"
    assert f"GUARD UV_PROJECT_ENVIRONMENT=[{live}]" in got.stdout, got.stdout
    assert "GUARD UV_NO_SYNC=[1]" in got.stdout, got.stdout
    #: THE DENOMINATOR: the kept output is a COUNT and not only a substring, so an empty
    #: capture that happened to contain nothing cannot read as "kept".
    lines = [ln for ln in got.stdout.splitlines() if ln.startswith("  LINT ")]
    assert len(lines) >= 2, got.stdout
    assert "union lint exit 0  output-lines " in got.stdout, got.stdout
    #: And the guard WORKED: the stand-in announced nothing and wrote nothing.
    assert "Creating virtual environment" not in got.stdout, got.stdout
    assert venvs_under(work) == [], venvs_under(work)


def test_A_VENV_CREATION_LINE_REFUSES_THE_DOCS_PUSH(work):
    """(c): the creation line in the lint's own output is a refusal with its own exit
    code, and THE PUSH DOES NOT HAPPEN. On the pre-fix script this arm fails by landing
    the push with `union lint 0` printed over it."""
    lint_target(work, LINT_ANNOUNCES_ONLY)
    before = origin_tip(work)
    commit_docs(work, "mine")
    got = gate(work, "--push-docs")
    assert got.returncode == 10, got.stdout + got.stderr
    assert "ANNOUNCED A VENV CREATION" in got.stdout, got.stdout
    assert "union lint 0" not in got.stdout, got.stdout
    assert origin_tip(work) == before, "it pushed anyway"


def test_A_REWORDED_CREATION_LINE_IS_STILL_CAUGHT(work):
    """The record says `Creating virtual environment`; uv 0.12.9 on this box prints
    `Creating virtual environment at: .venv`. The pattern is `creat...` plus
    `virtual`/`venv`/`environment` per LINE, so a rewording does not pass silently --
    and because a string can always be reworded once more, the filesystem detector below
    is the one that cannot miss."""
    lint_target(work, LINT_REWORDED)
    commit_docs(work, "mine")
    got = gate(work, "--push-docs")
    assert got.returncode == 10, got.stdout + got.stderr
    assert "Created a new venv in this directory" in got.stdout, got.stdout


def test_THE_UNION_ROUTE_IS_GUARDED_TOO_and_not_only_the_docs_route(work):
    """The fault was recorded at TWO call sites (`:156` and `:173`), and a fix at one of
    them leaves the other exactly as it was."""
    lint_target(work, LINT_ANNOUNCES_ONLY)
    tree = commit_code(work, "mine")
    land_on_origin(work, code=False)
    before = origin_tip(work)
    got = gate(work, "--push-docs-union", tree)
    assert got.returncode == 10, got.stdout + got.stderr
    assert "ANNOUNCED A VENV CREATION" in got.stdout, got.stdout
    assert origin_tip(work) == before, "the union route pushed anyway"


# ----------------------------------------- the FILESYSTEM detector, in a WORKTREE
#
# A worktree is where every receipt on gx10-1 is taken, and it is the tree the fault
# wrote into. It is also the only fixture where the check can fire at all: in a MAIN
# CHECKOUT `$REPO/.venv` IS the derived live venv and must not be refused.


@pytest.fixture()
def docs_worktree(work, tmp_path):
    """A worktree whose lint recipe is already on origin, so a docs span stays docs-only."""
    yield_wt = tmp_path / "wt-docs"
    git(work, "worktree", "add", "-q", "-b", "docs-tree", str(yield_wt), "HEAD")
    yield yield_wt
    subprocess.run(["git", "worktree", "remove", "--force", str(yield_wt)],
                   cwd=work, capture_output=True)
    subprocess.run(["git", "worktree", "prune"], cwd=work, capture_output=True)


def test_A_SILENT_VENV_IN_THE_WORKTREE_REFUSES_WITH_NO_STRING_AT_ALL(work, tmp_path):
    """**THE DETECTOR THAT CANNOT BE REWORDED.** The lint writes `.venv` and announces
    nothing, so the string check sees a clean run; the refusal comes from the
    filesystem. Exit 11, distinct from 10, so a receipt says WHICH detector fired."""
    lint_target(work, LINT_SILENT_VENV)
    wt = tmp_path / "wt-silent"
    git(work, "worktree", "add", "-q", "-b", "silent-tree", str(wt), "HEAD")
    try:
        (wt / "docs" / "note.md").write_text("mine" + NL)
        git(wt, "add", "docs/note.md")
        git(wt, "commit", "-q", "-m", "docs")
        before = origin_tip(wt)
        got = gate(wt, "--push-docs")
        assert got.returncode == 11, got.stdout + got.stderr
        assert "a .venv EXISTS UNDER THE TREE BEING PUSHED" in got.stdout, got.stdout
        assert "Creating virtual" not in got.stdout, (
            "this arm must refuse with NO creation string present", got.stdout)
        assert origin_tip(wt) == before, "it pushed anyway"
        #: AND IT DID NOT DELETE IT: the gate reports, the operator decides.
        assert (wt / ".venv").is_dir()
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(wt)],
                       cwd=work, capture_output=True)
        subprocess.run(["git", "worktree", "prune"], cwd=work, capture_output=True)


def test_A_MAIN_CHECKOUTS_OWN_LIVE_VENV_IS_NOT_REFUSED(work):
    """The other side of the same assertion, or the check would refuse every push from
    the main checkout, where `.venv` IS the live venv and is meant to be there."""
    lint_target(work, LINT_LIKE_UV)
    (work / ".venv").mkdir()
    commit_docs(work, "mine")
    got = gate(work, "--push-docs")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "union lint 0" in got.stdout, got.stdout


def test_NO_VENV_IS_LEFT_UNDER_THE_WORKTREE_AFTER_A_DOCS_PUSH(work, docs_worktree):
    """**(d) THE ARM, and the one that is RED on the pre-fix script.**

    The lint behaves as uv does: it writes `.venv` into whatever tree it is standing in
    unless `UV_PROJECT_ENVIRONMENT` relocated it. Pre-fix the push LANDS (exit 0, `union
    lint 0`) with a `.venv` in the pushed worktree and not one word about it; post-fix
    the push lands with nothing written. The assertion is the FILESYSTEM after the push,
    which is how the real fault was found -- by a directory's birth time, four hours
    late."""
    lint_target(work, LINT_LIKE_UV)
    wt = docs_worktree
    git(wt, "merge", "-q", "--ff-only", "origin/main")
    (wt / "docs" / "note.md").write_text("from the worktree" + NL)
    git(wt, "add", "docs/note.md")
    git(wt, "commit", "-q", "-m", "docs from a worktree")
    head = git(wt, "rev-parse", "HEAD")
    got = gate(wt, "--push-docs")
    assert got.returncode == 0, got.stdout + got.stderr
    assert f"ON ORIGIN {head}" in got.stdout, got.stdout
    assert venvs_under(wt) == [], (
        "the docs push built a venv in the worktree it pushed from -- the 2026-10-13 "
        f"fault: {venvs_under(wt)}")
    assert "no-venv-in-tree" in got.stdout, got.stdout


def test_THE_GUARDS_ARE_DERIVED_AND_BOTH_ARE_NAMED():
    """Both guards are present by NAME and the path is derived from git rather than
    spelled; `test_NO_BOX_PATH_IS_SPELLED_and_the_root_is_DERIVED` above asserts the
    absence of `/home/` over the whole file, which is this claim's other half."""
    text = SCRIPT.read_text()
    assert "UV_PROJECT_ENVIRONMENT=" in text
    assert "UV_NO_SYNC=1" in text
    assert "--git-common-dir" in text, "the live venv path is not derived from git"
    #: AND NOT DISCARDED: the two call sites must not have grown a `/dev/null` back.
    #: **OVER EXECUTABLE LINES ONLY, WITH ITS OWN DENOMINATOR.** The first version of
    #: this clause grepped the whole file and matched the COMMENT that quotes the old
    #: form verbatim -- a grep wider than its subject, counting a pool and calling it a
    #: population (CLAUDE.md). The denominator is asserted first: if no line invokes
    #: `make lint` at all, this check has no subject and says nothing.
    code = [ln for ln in text.splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")]
    #: **THE SUBJECT IS AN INVOCATION, NOT THE WORDS "make lint".** 312 added
    #: `do_land`, which runs the same gate with the same two guards, and a
    #: refusal line that NAMES the target in its message. Counting lines that
    #: merely contain the string would count the sentence about the gate as a
    #: second gate -- the pool-for-a-population fault this clause's own
    #: comment is about, one landing later.
    #: **AND A GUARD CARRIED BY AN ARRAY IS STILL A GUARD** (the 312 follow-up,
    #: 2026-10-30). `do_land` now builds its guards ONCE, prints that set, and
    #: hands the same set to `env` -- because a hand-typed prefix per gate is
    #: exactly where the third guard went missing, and a printed line that is
    #: not the set it names is how it stayed missing through a landing. So the
    #: subject is "an invocation that carries the guards", by either spelling,
    #: and the DERIVED form is read back out of `make`'s own environment by
    #: `test_312f_THE_GUARDS_LINE_IS_THE_SET_THE_GATES_ACTUALLY_GET`.
    invocations = [ln for ln in code
                   if "make lint" in ln
                   and ("UV_PROJECT_ENVIRONMENT=" in ln or 'env "${guards[@]}"' in ln)]
    assert len(invocations) == 2, (
        "the union route and 312's LIGHT land are the two invocations; a third "
        "is a new gate nobody declared, and zero means this check has no subject",
        invocations)
    for inv in invocations:
        assert ">/dev/null" not in inv, inv
    #: The union route's own prefix, named here because it is the one that is
    #: still spelled inline.
    union = [ln for ln in invocations if "UV_PROJECT_ENVIRONMENT=" in ln]
    assert len(union) == 1, union
    assert "UV_NO_SYNC=1" in union[0], union[0]
    #: And the land's array carries all three names, in the one place it is built.
    built = [ln for ln in code if ln.strip().startswith("guards=(")]
    assert len(built) == 1, built
    for name in ("UV_PROJECT_ENVIRONMENT=", "UV_NO_SYNC=1", "PYTHONPATH="):
        assert name in built[0], (name, built[0])


def test_A_DOCS_ONLY_PUSH_DOES_NOT_RUN_THE_UNION_TEST(tmp_path):
    """**193 step 4 is scoped to a CODE push, and the first version was not.**

    The mode check began life inside `union_lint`, which BOTH routes call, so
    `--push-docs` -- the planning session's every push and this box's results
    pushes -- would have started running an 8.5-minute `make test` over a span
    with no code in it. The brief's wording is "a code push whose span
    classifies LIGHT"; a docs-only push with no receipt is not one.

    Asserted on the SOURCE, by call site, because the two routes differ by one
    argument and a behavioural arm would need a real push to tell them apart.
    """
    text = (REPO / "tools/push_gate.sh").read_text()
    assert "union_lint code" in text, "the union route must declare itself a code push"
    assert "union_lint docs" in text, "the docs route must declare itself docs"
    #: and the guard that makes the argument mean something
    assert 'if [ "$kind" != code ]; then' in text, text[:0] or "no kind guard"


def test_THE_UNION_ASKS_THE_SAME_CLASSIFIER_THE_RECEIPT_ASKS(tmp_path):
    """One owner for the trigger list, asked twice -- never two copies.

    Two spellings of one list is how `pcm_sec` happened, and a push gate with
    its own idea of FULL would disagree with the receipt that preceded it
    exactly when it mattered.
    """
    text = (REPO / "tools/push_gate.sh").read_text()
    assert "tools/receipt_mode.py" in text, text[:0] or "the gate does not ask the tool"
    assert "perception/" not in text.split("union_mode")[1][:400], (
        "the push gate is re-implementing the classifier's triggers")


def test_THE_UNION_TEST_EXPORTS_PYTHONPATH_OVER_THE_TREE_BEING_PUSHED():
    """**The union test ran the merged tree's TESTS against the LIVE tree's
    CODE** (gx10-1, 2026-10-16, measured three ways).

    Without `PYTHONPATH` the imports fall through to the venv's editable
    `.pth` files, which point at the main checkout. It reddened gates191's
    push with 23 failures and 217 collection errors on code that was green in
    its own receipt minutes earlier — and, the half that matters, **it goes
    GREEN while claiming to have tested the merged tree** whenever the new
    tests happen not to touch the new code. 193 step 4's first real LIGHT
    union run reported `union test exit 0`; that was one of those readings.

    `window_receipt.sh` had this right at its `:272-273`. Asserted on the
    source because a behavioural arm would need a real push.
    """
    text = (REPO / "tools/push_gate.sh").read_text()
    block = text.split("union test N/A")[1]
    assert 'PYTHONPATH="$src"' in block, "the union test does not export PYTHONPATH"
    #: FOUR SRC DIRS AND NOT THREE: a brief on 2026-10-02 named three and
    #: `mind` resolved to the live tree.
    for pkg in ("brain", "perception", "mind", "body"):
        assert f"$REPO/{pkg}/src" in block, pkg


def probe_block() -> str:
    """The import-site check's ONE implementation, by name.

    It read `split("union test N/A")[1]` -- the text after the union route's
    own marker -- until the 312 follow-up gave `--land` the same check and the
    two callers reached one function. Reading it by FUNCTION NAME rather than
    by file position is the point: a check that lives in one place is read from
    that place, and a split on a marker would have gone on passing by accident
    of file order.
    """
    src = (REPO / "tools/push_gate.sh").read_text()
    assert src.count("imports_resolve_inside() {") == 1, "no single owner"
    return src.split("imports_resolve_inside() {")[1].split(NL + "}" + NL)[0]


def test_THE_UNION_TEST_ASSERTS_ITS_IMPORTS_RESOLVE_IN_THE_TREE():
    """PYTHONPATH alone can still lose — the worktree rule's second half is
    that a run asserts `<package>.__file__` before its first verdict is
    believed. A path set and never checked is the same gate, one step later."""
    block = probe_block()
    assert "__file__" in block, "the union test does not assert where it imported from"
    assert "did not all resolve inside the tree" in block
    #: AND THE UNION ROUTE STILL REACHES IT, with its own exit code: a check
    #: with one owner and no caller guards nothing (the `box_census.sh` shape).
    after = (REPO / "tools/push_gate.sh").read_text().split("union test N/A")[1]
    assert 'imports_resolve_inside union "$venv" "$src" 13' in after, (
        "the union route no longer asks the check")


def test_A_RED_UNION_TEST_KEEPS_ITS_OUTPUT():
    """It was `tail -5` to stdout and nowhere else, so a red union test's 23
    failures and 217 errors were UNRECOVERABLE: gx10-1 had to reproduce the
    condition by hand to read them. A receipt keeps the whole log; so does
    this."""
    block = (REPO / "tools/push_gate.sh").read_text().split("union test N/A")[1]
    assert ".union-test.log" in block
    assert "full output kept at" in block
    #: and the transient log is not committed: a live writer's file does not
    #: live in the worktree (task 130 s4.3).
    assert ".union-test.log" in (REPO / ".gitignore").read_text()


def test_THE_UNION_IMPORT_CHECK_HAS_A_DENOMINATOR():
    """**A `grep -qv` over the probe's lines passes when FEWER lines are
    printed than there are packages** — two of four, both inside, reads clean.

    gx10-1 found it in my landed version and measured it under the GNU grep a
    receipt actually gets (its own first measurement used ugrep through a
    shell function, which exits differently on mixed input — it caught that
    before reporting, and the near-miss is why the arm below asserts the
    EXAMINED count and not only the inside count).

    A check that cannot say how much it looked at is the fault this repo has
    paid for in seven instruments. Being a small check is not an exemption.
    """
    block = probe_block()
    assert "4 expected" in block, "the import check has no denominator"
    assert 'examined' in block and 'inside' in block
    #: both halves of the refusal: not-all-inside AND not-all-examined
    assert '-ne 4 ]' in block


# ----------------------------- the union import probe, DRIVEN (203 step 2)
#
# **EVERY ARM ABOVE THIS LINE THAT TOUCHES THE IMPORT CHECK READS THE SCRIPT'S
# TEXT, AND THE ONE ARM THAT DRIVES THE UNION ROUTE GOES AROUND THE CHECK
# ENTIRELY.** Measured 2026-10-16 before these arms were written: the `work`
# fixture carries no `tools/receipt_mode.py`, so `union_mode` gets a non-zero
# exit, "an unreadable span takes the expensive side" returns FULL, and
# `test_THE_UNION_ROUTE_LANDS_WHEN_ONLY_DOCS_ARRIVED` prints
#
#     union mode FULL
#     union test SKIPPED: the span classifies FULL, whose receipt ran five gates
#
# and exits 0 having never executed the probe. So the subject of five arms had
# never once run under a test. gx10-1 found the weaker half of this (the arms
# grep, and a mutant making the refusal unreachable passes them all); the
# skipped branch is the half that made it invisible, and it is the
# `box_census.sh` no-caller shape inside the gate's own test file.
#
# These arms drive the REAL script, through the REAL route, with the probe
# replaced by a stub whose output is chosen by the arm. That is the only part
# of the path a test can control: the four shapes are properties of what the
# probe PRINTS, and nothing else about the gate changes between them.

#: **THE MODE IS DECLARED, NEVER INHERITED FROM THE FIXTURE'S TREE** (195's
#: lesson, earned on this box: eleven arms in `test_four_gates.py` inherited
#: the repo's current mode and went red on the first LIGHT landing with no
#: edit to them). The probe only runs on a LIGHT span, so a stub classifier is
#: what makes the branch reachable at all. The classifier's own behaviour is
#: `tests/test_receipt_mode.py`'s subject and is not re-tested here; what is
#: tested here is what the gate does with the probe's output.
MODE_LIGHT_STUB = (
    "#!/usr/bin/env python3" + NL
    + "import sys" + NL
    + 'print("LIGHT: stubbed by the push-gate fixture; the classifier has its own arms")' + NL
    + "sys.exit(0)" + NL
)


def union_probe_repo(w: pathlib.Path, *, test_recipe: str | None = None) -> None:
    """Land what the probe's branch needs, ON ORIGIN.

    On origin for `lint_target`'s reason: a file left only in the outgoing span
    would be refused by `union_check` several lines ABOVE the branch under test,
    and the arm would pass on the wrong refusal.

    Three things: a LIGHT classifier (above); a `test` recipe, since the pass
    shape runs `make test` and then pushes; and a `.gitignore`, because the stub
    venv below holds a FILE and `assert_clean` would see `?? .venv/`. (The
    existing `.venv` arms get away with a bare `mkdir()` -- git does not track an
    empty directory -- which is why none of them needed one.)

    `test_recipe` is what the DISPLAY arms need and nothing else does: the gate
    reads `make test`'s OUTPUT, so the only way to hand it a chosen log is to
    choose what the recipe prints. Default `None` keeps the recipe every arm
    above this line was written against, byte for byte.
    """
    (w / "tools" / "receipt_mode.py").write_text(MODE_LIGHT_STUB)
    (w / "Makefile").write_text("lint:" + NL + "\t@true" + NL
                                + "test:" + NL
                                + (test_recipe if test_recipe is not None
                                   else "\t@true" + NL))
    (w / ".gitignore").write_text(".venv/" + NL + ".union-test.log" + NL)
    git(w, "add", "-A")
    git(w, "commit", "-q", "-m", "the probe branch's prerequisites")
    git(w, "push", "-q", "origin", "HEAD:main")


def probe_python(w: pathlib.Path, body: str) -> pathlib.Path:
    """`.venv/bin/python` as a stub that ignores its `-c` and prints `body`.

    A bash script under that name on purpose: the gate's only use of it is
    `"$venv/bin/python" -c '<probe>'`, and a stub that cannot run the real
    probe is exactly what lets an arm choose the probe's OUTPUT, which is the
    one quantity the four shapes differ in. It also proves behaviourally that
    the gate runs the TREE'S OWN venv python and not some other interpreter:
    these lines could reach the gate's output from nowhere else.
    """
    p = w / ".venv" / "bin" / "python"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body)
    p.chmod(0o755)
    return p


def probe_printing(w: pathlib.Path, lines: list[str], *, rc: int = 0) -> None:
    """The ordinary shape: one `name path` line per package, on stdout."""
    out = NL.join(f'echo "{ln}"' for ln in lines)
    probe_python(w, "#!/usr/bin/env bash" + NL + out + NL + f"exit {rc}" + NL)


def four_inside(w: pathlib.Path) -> list[str]:
    """What a healthy probe prints: four packages, each resolved under the tree."""
    return [f"{pkg} {w}/{pkg}/src/{pkg}/__init__.py"
            for pkg in ("brain", "perception", "mind", "body")]


#: Each drive needs its own commit content and its own second clone: the
#: reverse-apply arm drives THREE times against one fixture, and `commit_code`
#: with a repeated string is "nothing to commit" while `land_on_origin` reuses
#: a directory name. Caught on the first run of that arm, which is the cheap
#: way to find it.
_DRIVE = itertools.count(1)


def drive_probe(w: pathlib.Path, *, script: pathlib.Path | None = None
                ) -> subprocess.CompletedProcess:
    """A code push down the union route, with origin moved by a docs commit.

    `script` lets the reverse-apply arm drive a REVERTED COPY through the same
    helper, so the control and the subject differ in the script and in nothing
    else.
    """
    import os

    n = next(_DRIVE)
    tree = commit_code(w, f"mine {n}")
    other = w.parent / f"other_docs_{n}"
    subprocess.run(["git", "clone", "-q", str(w.parent / "origin.git"), str(other)],
                   check=True, capture_output=True)
    git(other, "config", "user.email", "o@example.invalid")
    git(other, "config", "user.name", "o")
    git(other, "config", "commit.gpgsign", "false")
    (other / "docs" / f"other_{n}.md").write_text(f"from the other box {n}" + NL)
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", f"other box {n}")
    git(other, "push", "-q", "origin", "HEAD:main")
    env = {k: v for k, v in os.environ.items()
           if k not in ("UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC")}
    return subprocess.run(
        ["bash", str(script or SCRIPT), "--push-docs-union", tree],
        capture_output=True, text=True, cwd=w,
        env={**env, "PUSH_GATE_REPO": str(w), "PYTHONPATH": ""})


def test_THE_PROBES_FOUR_INSIDE_LINES_LET_THE_UNION_PUSH_THROUGH(work):
    """SHAPE 1 of 4: four lines, each under the tree. The branch is REACHED
    (`union mode LIGHT`, not the FULL skip every earlier drive took) and the
    denominator reads 4 of 4."""
    union_probe_repo(work)
    probe_printing(work, four_inside(work))
    got = drive_probe(work)
    assert got.returncode == 0, got.stdout + got.stderr
    assert "union mode LIGHT" in got.stdout, (
        "the probe's branch was not even reached", got.stdout)
    assert "union imports: 4 of 4 resolved inside the tree, 4 expected" in got.stdout
    assert "ON ORIGIN" in got.stdout, got.stdout


def test_ONE_PACKAGE_RESOLVING_OUTSIDE_THE_TREE_REFUSES_AT_13(work):
    """SHAPE 2 of 4, the shape the check was built for: three inside, `mind`
    from the live venv's editable `.pth`. This is gates191's 23 failures and
    217 collection errors in one line of probe output."""
    union_probe_repo(work)
    lines = four_inside(work)
    lines[2] = "mind /home/other/repos/Hexapod/mind/src/mind/__init__.py"
    probe_printing(work, lines)
    got = drive_probe(work)
    assert got.returncode == 13, got.stdout + got.stderr
    assert "union imports: 3 of 4 resolved inside the tree, 4 expected" in got.stdout
    assert "did not all resolve inside the tree" in got.stdout
    assert "ON ORIGIN" not in got.stdout, "it pushed anyway"


def test_TWO_OF_FOUR_BOTH_INSIDE_REFUSES_AT_13(work):
    """**SHAPE 3 of 4, AND THE ONE THE DENOMINATOR BOUGHT.** Two lines, both
    resolving inside the tree, nothing outside to object to -- and two packages
    never reported on at all.

    The pre-fix check asked only "does any line fall outside", which is false
    here, so it passed. `grep -qv` over a short answer is the `grep -c` over a
    missing file in a new costume: the check could not say how much it had
    looked at. Driven red against the pre-fix script by the reverse-apply arm
    below, which is the only thing that proves this arm has a subject.
    """
    union_probe_repo(work)
    probe_printing(work, four_inside(work)[:2])
    got = drive_probe(work)
    assert got.returncode == 13, got.stdout + got.stderr
    assert "union imports: 2 of 2 resolved inside the tree, 4 expected" in got.stdout
    assert "2 inside, 2 examined, 4 expected" in got.stdout, got.stdout
    assert "or looked at" in got.stdout, (
        "the refusal does not say which half fired", got.stdout)
    assert "ON ORIGIN" not in got.stdout, "it pushed anyway"


def test_A_TRACEBACK_FROM_THE_PROBE_REFUSES_AT_13(work):
    """SHAPE 4 of 4: the probe raises. `2>&1` on the probe means the traceback
    arrives as the probe's 'output', and a traceback line matches neither
    pattern, so BOTH counts read 0 -- the refusal fires on the denominator
    before it fires on anything else, and the operator sees the traceback in
    `UNION-IMPORTS` rather than a bare exit."""
    union_probe_repo(work)
    probe_python(work, "#!/usr/bin/env bash" + NL
                 + 'echo "Traceback (most recent call last):" >&2' + NL
                 + 'echo "  File \\"<string>\\", line 1, in <module>" >&2' + NL
                 + 'echo "ModuleNotFoundError: No module named \'mind\'" >&2' + NL
                 + "exit 1" + NL)
    got = drive_probe(work)
    assert got.returncode == 13, got.stdout + got.stderr
    assert "union imports: 0 of 0 resolved inside the tree, 4 expected" in got.stdout
    assert "UNION-IMPORTS Traceback (most recent call last):" in got.stdout, (
        "the probe's traceback was not kept", got.stdout)
    assert "ModuleNotFoundError" in got.stdout
    assert "ON ORIGIN" not in got.stdout, "it pushed anyway"


#: The check as it stood at `a1466a48`, before 203 step 1 gave it a
#: denominator. Taken from `git show a1466a48:tools/push_gate.sh` and not
#: retyped from memory: a reverse-apply whose "before" is invented tests a
#: defect nobody had.
#:
#: REINDENTED BY TWO ON 2026-10-30 AND NOT REWRITTEN: the 312 follow-up moved
#: this check out of `union_lint` into the one function both callers ask, so
#: the pre-203 lines sit one level shallower. `exit 13` becomes `exit "$code"`
#: for the same reason -- the caller passes the number now, and the union
#: route passes 13, so the mutant still exits what the arms below read.
PRE_DENOMINATOR = (
    '  if printf \'%s\\n\' "$where" | grep -qv "^[a-z]* $REPO/"; then' + NL
    + '    say "REFUSING: a package did not resolve inside the tree being pushed;"' + NL
    + '    say "  the union test would have run this tree\'s tests against other code."' + NL
    + '    exit "$code"' + NL
    + "  fi" + NL
    + "}" + NL
)


def revert_the_denominator(tmp: pathlib.Path) -> pathlib.Path:
    """A COPY of the gate with 203 step 1 reverse-applied. The real file is
    never written: a harness that mutates in place and restores can un-write
    work landed since its snapshot (CLAUDE.md, the C.3 entity pages), and a
    copy driven through `PUSH_GATE_REPO` costs nothing to prefer."""
    text = SCRIPT.read_text()
    #: THE ANCHORS ARE ASSERTED UNIQUE BEFORE THE MUTANT IS WRITTEN -- a
    #: harness whose anchor matches twice mutates the wrong site and scores a
    #: hole that is another line's silence (task 134).
    #: THE REGION IS THE FUNCTION'S COUNTING HALF, from the first count to the
    #: function's own closing brace. What is reverse-applied is 203 step 1 (the
    #: DENOMINATOR) and never the factoring: a mutant that reverted two changes
    #: at once would not say which one the arm below measures.
    start, end = "  examined=", '    exit "$code"' + NL + "  fi" + NL + "}" + NL
    assert text.count(start) == 1, text.count(start)
    assert text.count(end) == 1, text.count(end)
    head, rest = text.split(start, 1)
    _block, tail = rest.split(end, 1)
    out = tmp / "push_gate_pre203.sh"
    out.write_text(head + PRE_DENOMINATOR + tail)
    return out


def test_THE_TWO_OF_FOUR_SHAPE_IS_DRIVEN_RED_AGAINST_THE_PRE_FIX_SCRIPT(work, tmp_path):
    """**THE REVERSE-APPLY, and the only thing that proves the arm above has a
    subject.** A fix's test reproduces the defect on the pre-fix source; a
    mutant-against-tests audit shows a regression would be caught and never
    that the fault was ever real.

    Three shapes through the SAME helper against the reverted copy, which is
    what makes the result readable as a measurement of the fix and not of the
    fixture:

      one outside   -> 13, caught before 203 as well
      a traceback   -> 13, caught before 203 as well
      two of four   -> **0, PUSHED**, the defect

    So 203 step 1 bought exactly one shape, and the two the old check already
    caught are the control that says the reverted copy still works. A
    reverse-apply that reds everything has proved the copy is broken, not that
    the fix was needed.
    """
    before = SCRIPT.read_bytes()
    pre = revert_the_denominator(tmp_path)

    union_probe_repo(work)

    #: CONTROL A: the shape the old check DID catch.
    lines = four_inside(work)
    lines[2] = "mind /home/other/repos/Hexapod/mind/src/mind/__init__.py"
    probe_printing(work, lines)
    got = drive_probe(work, script=pre)
    assert got.returncode == 13, ("the reverted copy is broken, not lenient",
                                  got.stdout + got.stderr)
    assert "a package did not resolve inside the tree" in got.stdout, got.stdout

    #: CONTROL B: a traceback matches neither pattern, so `grep -qv` fired.
    probe_python(work, "#!/usr/bin/env bash" + NL
                 + 'echo "ModuleNotFoundError: No module named \'mind\'" >&2' + NL
                 + "exit 1" + NL)
    got = drive_probe(work, script=pre)
    assert got.returncode == 13, got.stdout + got.stderr

    #: THE DEFECT: two lines, both inside, nothing for `-qv` to object to.
    probe_printing(work, four_inside(work)[:2])
    got = drive_probe(work, script=pre)
    assert got.returncode == 0, (
        "the pre-fix script refused the short answer, so 203 step 1 fixed "
        "nothing and the arm above has no subject", got.stdout + got.stderr)
    assert "ON ORIGIN" in got.stdout, got.stdout
    assert "REFUSING" not in got.stdout, got.stdout
    assert "4 expected" not in got.stdout, (
        "the reverted copy still carries the denominator", got.stdout)

    #: AND THE REAL FILE IS UNTOUCHED -- bytes against the snapshot, never
    #: `git diff --quiet`, which reads a dirty baseline as a failed restore
    #: and a clean one as a pass (CLAUDE.md, task 164).
    assert SCRIPT.read_bytes() == before, "the harness wrote the tracked script"


def test_THE_GATE_RUNS_THE_PROBE_UNDER_GNU_GREP_NOT_THE_AGENTS_SHELL(work):
    """**203 step 3: the gate is driven from the environment it RUNS in.**

    `grep` in an agent's interactive shell on both boxes is a FUNCTION routing
    to ugrep 7.8.4, whose `-qv` exits differently on mixed input; a
    non-interactive `bash`, which is how the gate is invoked here and by a
    receipt, resolves `/usr/bin/grep`, GNU grep 3.11. gx10-1's first
    measurement of this defect went through the shell function and had to be
    retracted before it was reported.

    So the arm asserts the resolution rather than trusting it: a probe output
    whose counts differ between the two implementations would make every arm
    above a statement about whichever binary happened to be first on PATH.
    """
    out = subprocess.run(["bash", "-c", "command -v grep"],
                         capture_output=True, text=True)
    assert out.stdout.strip() == "/usr/bin/grep", (
        "the gate's grep is not the system one; re-read the arms above", out.stdout)
    ver = subprocess.run(["/usr/bin/grep", "--version"], capture_output=True, text=True)
    assert "GNU grep" in ver.stdout.splitlines()[0], ver.stdout


# -------------------------- THE UNION TEST'S DISPLAY, DRIVEN (2026-10-23)
#
# **THE DEFECT, found by the gx10-2 session 2026-10-23.** `make test` runs TWO
# pytest invocations -- the suite, then the replay gate ALONE -- and the second
# DESELECTS nearly everything. The display was `tail -5`, so it always showed
# the replay pass: gx10-2's push printed `7 skipped, 10131 deselected in 2.20s`
# while `10106 passed in 599.13s` sat about 400 lines up the same log. The two
# lines of one real run are quoted side by side in results 251 section 8 and
# reconciled in its section 9 item 4.
#
# **WHAT WAS WRONG WAS ONLY THE DISPLAY, AND IN A SPECIFIC WAY**: the number
# shown was the one that proved least, and `7 skipped, 10131 deselected in
# 2.20s` is indistinguishable by eye from a union test that ran NOTHING. A
# failure mode and the healthy state rendering identically is this repo's own
# fault family, which is why this is four arms and not a cosmetic edit.
#
# THE VERDICT WAS NEVER THE TAIL'S and is not touched: it is `$rc` and the
# anchored `^FAILED ` count. So every arm below asserts the DISPLAY and the
# VERDICT as two separate claims, and the last arm's whole job is that the
# second did not move.
#
# The log content is chosen by the arm through the `test` recipe, because the
# gate reads `make test`'s output and that is the only part of this path a test
# can control -- the same reasoning as the probe stub above. The summary lines
# are COPIED FROM REAL LOGS (`~/bench-archive/251/gates/test.log:1197,1212`
# and gx10-2's reported push line), never invented, for `PRE_DENOMINATOR`'s
# reason: a fixture whose shape nobody has seen tests a defect nobody had.

BIG_SUMMARY = ("10089 passed, 16 skipped, 17 deselected, 1 xfailed, "
               "253 warnings in 597.10s (0:09:57)")
REPLAY_SUMMARY = "5 passed, 2 skipped, 10116 deselected, 2 warnings in 72.20s (0:01:12)"
GX10_2_TAIL = "7 skipped, 10131 deselected in 2.20s"

#: Enough filler to put the first summary OUT OF REACH of `tail -5`, which is
#: the whole mechanism of the defect. Real tail shape: pytest's warnings block
#: and this repo's tokenizer line.
_FILLER = [
    "=============================== warnings summary ===============================",
    "  StarletteDeprecationWarning: using httpx with starlette.testclient",
    "    from starlette.testclient import TestClient as TestClient",
    "",
    "  DeprecationWarning: the anyio.abc.BlockingPortal alias is deprecated",
    "    _PortalFactoryType = Callable[[], AbstractContextManager]",
    "",
    "-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html",
    "tokenizers: 5 declared, 2 resolved, 3 skipped by name on this box",
]


def log_recipe(lines: list[str], *, rc: int = 0) -> str:
    """A `make test` recipe that prints `lines` and exits `rc`.

    One `echo` per line, single-quoted: make hands a recipe line to the shell
    whole, so a `$` would be expanded by make first and a quote would break the
    command. Asserted rather than trusted, because a fixture that silently
    mangles its own input is the fault the arms are here to catch.
    """
    joined = "".join(lines)
    assert "'" not in joined and "$" not in joined, joined
    body = "".join("\t@echo '" + ln + "'" + NL for ln in lines)
    if rc:
        body += "\t@exit " + str(rc) + NL
    return body


def drive_display(work: pathlib.Path, lines: list[str], *, rc: int = 0
                  ) -> subprocess.CompletedProcess:
    """A healthy LIGHT union push whose `make test` log is exactly `lines`."""
    union_probe_repo(work, test_recipe=log_recipe(lines, rc=rc))
    probe_printing(work, four_inside(work))
    return drive_probe(work)


def union_test_display(stdout: str) -> list[str]:
    """Only the `UNION-TEST` lines, which is what a reader of a push sees.

    The prefix is kept from the old display on purpose: existing readers and
    any grep of push output still work, and this helper is the arms' proof
    that it is still there.
    """
    return [ln for ln in stdout.splitlines() if "UNION-TEST " in ln]


def test_BOTH_PYTEST_SUMMARIES_ARE_SHOWN_WITH_THEIR_LINE_NUMBERS(work):
    """**THE REGRESSION ARM FOR THE ACTUAL BUG.**

    FAILS if the display shows only one of the two invocations' summaries, if
    it shows them without their line numbers, or if it does not print how many
    it matched. Specifically it fails against `tail -5`, which cannot reach
    `BIG_SUMMARY` through nine filler lines -- that is the fixture's only
    reason for the filler, and it is what makes this arm a measurement of the
    fix rather than of the fixture.
    """
    got = drive_display(work, [BIG_SUMMARY, *_FILLER, REPLAY_SUMMARY])

    #: THE VERDICT, asserted first and from the exit code, never from the text.
    assert got.returncode == 0, got.stdout + got.stderr
    assert "union mode LIGHT" in got.stdout, (
        "the display branch was not even reached", got.stdout)

    #: THE DISPLAY, as its own claim.
    shown = union_test_display(got.stdout)
    assert "union test summary lines: 2" in got.stdout, (
        "the display does not carry its own denominator", got.stdout)
    big = [ln for ln in shown if BIG_SUMMARY in ln]
    small = [ln for ln in shown if REPLAY_SUMMARY in ln]
    assert len(big) == 1, ("the big-population summary is not shown -- this is "
                           "the 2026-10-23 defect", shown)
    assert len(small) == 1, ("the replay invocation's summary is not shown", shown)
    #: WITH LINE NUMBERS, so a reader can go to the log and see which
    #: invocation each belongs to. `grep -n` prefixes `<n>:`.
    assert ":" + BIG_SUMMARY in big[0], ("no line number on the summary", big[0])
    assert ":" + REPLAY_SUMMARY in small[0], small[0]
    #: and the two are at DIFFERENT line numbers, which is the whole point:
    #: one invocation ran ~10,000 tests and another deselected them.
    assert big[0].split(":")[0] != small[0].split(":")[0], shown


def test_A_DESELECT_EVERYTHING_LOG_IS_SHOWN_AND_NOT_CALLED_A_PASS(work):
    """A log whose ONLY summary is the deselect-everything line.

    FAILS if that line is dropped from the display, or if the display count
    claims more summaries than the log holds. This is the shape gx10-2 saw and
    could not tell from a union test that ran nothing: the display's job here is
    to say `1`, so that `1` and `2` are different readings to a reader who
    knows `make test` runs two invocations -- and the count is the only thing
    that makes that distinction available at all.
    """
    got = drive_display(work, [*_FILLER, GX10_2_TAIL])

    assert got.returncode == 0, got.stdout + got.stderr
    shown = union_test_display(got.stdout)
    assert "union test summary lines: 1" in got.stdout, got.stdout
    assert any(GX10_2_TAIL in ln for ln in shown), shown
    #: AND IT DOES NOT MANUFACTURE A PASS FIGURE. The only "passed" in the
    #: display must come from the log; this log has none.
    assert not any("passed" in ln for ln in shown), (
        "the display invented a pass count the log does not hold", shown)
    assert "NO SUMMARY LINE FOUND" not in got.stdout, got.stdout


def test_ZERO_MATCHABLE_SUMMARIES_IS_SAID_LOUDLY_WITH_ITS_COUNT(work):
    """**AN EMPTY INSTRUMENT MUST NOT RENDER AS A CLEAN PASS.**

    FAILS if the display prints nothing, or prints only the log's tail with no
    statement that it matched zero, or omits the count. Two of the 62 archived
    `gates/test.log` files are this case (`make ... Terminated`); both had a
    non-zero exit, so the verdict caught them -- which is exactly why the arm
    drives `rc=0` instead: with a green exit the DISPLAY is the only thing that
    can say the log holds no summary, and a silent display would read as a
    clean pass.
    """
    got = drive_display(work, ["....", "collecting ...", "no verdict here"])

    #: THE VERDICT IS UNCHANGED AND GREEN -- the display is loud about its own
    #: emptiness without claiming anything about pass or fail.
    assert got.returncode == 0, got.stdout + got.stderr
    assert "union test 0  anchored-FAILED 0" in got.stdout, got.stdout

    assert "union test summary lines: 0" in got.stdout, (
        "the display did not print its match count", got.stdout)
    shown = union_test_display(got.stdout)
    assert any("NO SUMMARY LINE FOUND" in ln for ln in shown), (
        "a zero-match display rendered silently", shown)
    assert any("0 matched" in ln for ln in shown), shown


def test_THE_DISPLAY_CHANGE_DID_NOT_MOVE_THE_VERDICT(work, tmp_path):
    """**THE PIN: the verdict is `$rc` and the anchored count, not the text.**

    FAILS if a red `make test` stops exiting 12, if it stops printing its
    anchored `FAILED`/`ERROR` lines, or if a green one stops printing
    `union test 0  anchored-FAILED 0`. Driven twice against two fixtures
    because a verdict arm with only one side cannot tell a working gate from
    one that always says the same thing.

    Both halves assert the RETURN CODE and the anchored lines, never the
    `UNION-TEST` display: the displayed text is not the basis of any pass/fail
    claim in this file, which is the rule the old `tail -5` was within and the
    reason the verdict survived the defect.
    """
    #: RED: a summary AND two anchored failure lines, the shape a real red log
    #: has. `make` adds its own `Error 1` line to the log on the non-zero exit.
    red = drive_display(work, [
        "FAILED tests/test_four_gates.py::test_THE_VERDICT_LINE_NAMES_THE_JOB",
        "FAILED tests/test_push_gate.py::test_A_RED_UNION_TEST_KEEPS_ITS_OUTPUT",
        "2 failed, 9771 passed, 16 skipped, 17 deselected, 1 xfailed in 561.23s",
    ], rc=1)
    assert red.returncode == 12, red.stdout + red.stderr
    assert "UNION TEST RED -- the anchored failures:" in red.stdout, red.stdout
    assert "FAILED tests/test_four_gates.py::test_THE_VERDICT_LINE_NAMES_THE_JOB" \
        in red.stdout, red.stdout
    assert "FAILED tests/test_push_gate.py::test_A_RED_UNION_TEST_KEEPS_ITS_OUTPUT" \
        in red.stdout, red.stdout
    assert "and 2 in total" in red.stdout, red.stdout
    assert "ON ORIGIN" not in red.stdout, "a red union test pushed anyway"

    #: GREEN, on its own fixture: a second `work` would need a second fixture,
    #: so the control is a fresh clone under this arm's own tmp_path.
    second = work.parent / "green"
    subprocess.run(["git", "clone", "-q", str(work.parent / "origin.git"),
                    str(second)], check=True, capture_output=True)
    git(second, "config", "user.email", "t@example.invalid")
    git(second, "config", "user.name", "t")
    git(second, "config", "commit.gpgsign", "false")
    green = drive_display(second, [BIG_SUMMARY, *_FILLER, REPLAY_SUMMARY])
    assert green.returncode == 0, green.stdout + green.stderr
    assert "union test 0  anchored-FAILED 0" in green.stdout, green.stdout
    assert "UNION TEST RED" not in green.stdout, green.stdout
    assert "ON ORIGIN" in green.stdout, green.stdout


def test_THE_SUMMARY_PATTERN_HAS_ONE_OWNER_IN_THE_SCRIPT():
    """The count and the listing must read the SAME pattern.

    FAILS if the pattern is spelled twice -- two copies of one predicate is how
    `pcm_sec` happened, and here it would let the printed count disagree with
    the printed lines, which is a denominator that lies. Asserted on the source
    because the behavioural arms above cannot see two patterns that agree.
    """
    text = SCRIPT.read_text()
    assert text.count("local sumpat=") == 1, "the pattern has no single owner"
    code = [ln for ln in text.splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")]
    users = [ln for ln in code if "$sumpat" in ln]
    assert len(users) == 2, ("the count and the listing are not the pattern's "
                             "only two readers", users)
    assert any("grep -cE" in ln for ln in users), users
    assert any("grep -nE" in ln for ln in users), users


# ------------------------------------------- TASK 209: the hold, the announcement
#
# **WHY THE GATE GREW THIS.** The inter-box rule since 2026-10-03 is that a receipt is
# announced per run with its tree and due time and the other box holds pushes until
# "done" or the ceiling. On 2026-10-16 both boxes agreed to the widened form and each
# broke it within minutes of agreeing, gx10-2 first by its own account. The 2026-10-15
# ruling is the reason this is code and not a fifth statement of the rule: a repair
# that removes the chance to forget outranks one.
#
# EVERY ARM BELOW DRIVES THE ENTRY POINT. Not one reads the refusal out of the source:
# `bash -n` checks the grammar and not the argv, and this file's own header says so.


def hold_file(work: pathlib.Path, box: str = "boxA") -> pathlib.Path:
    #: OUTSIDE the worktree, which the gate now REFUSES to do otherwise -- see
    #: `test_THE_RECORD_LIVES_OUTSIDE_THE_WORKTREE_AND_SAYS_WHERE`.
    return work.parent / ("hold" if box == "boxA" else f"hold-{box}") / "push-hold"


# ---------------------------------------------------------------- the record


def test_THE_HOLD_RECORD_IS_WRITTEN_AND_READ_BACK_BY_THE_SAME_TOOL(work, gate_iso):
    """One command when the message arrives, and one when it is done. That hand step
    REPLACES the hand step of remembering; it does not add to it."""
    assert "NO HOLD" in gate(work, "--hold-show").stdout
    assert gate(work, "--hold-show").returncode == 0

    got = gate(work, "--hold-from", f"abc123 FULL {gate_iso(60)}")
    assert got.returncode == 0, got.stdout
    assert "HOLD RECORDED" in got.stdout and "abc123" in got.stdout
    assert hold_file(work).is_file()

    shown = gate(work, "--hold-show")
    assert shown.returncode == 14, shown.stdout
    assert "LIVE" in shown.stdout and "abc123" in shown.stdout

    assert gate(work, "--hold-done").returncode == 0
    assert not hold_file(work).exists()
    assert "NO HOLD" in gate(work, "--hold-show").stdout


def test_THE_RECORD_LIVES_OUTSIDE_THE_WORKTREE_AND_SAYS_WHERE(work, gate_iso):
    """A live writer's file in the tree gets `git add`ed mid-write and then blocks the
    next checkout (task 130 s4.3). The default is under `~/.local/state/hexapod/`; the
    override is what keeps this suite off the real one, and the path is PRINTED so a
    reader of a transcript can tell which record a refusal read."""
    got = gate(work, "--hold-from", f"abc123 LIGHT {gate_iso(60)}")
    assert str(work.parent / "hold" / "push-hold") in got.stdout
    assert git(work, "status", "--porcelain") == "", (
        "the hold record landed inside the worktree")

    #: **AND THE GATE REFUSES A RECORD INSIDE THE REPO, which is not a hypothetical:
    #: the first version of this suite pointed it there, the crossing branch wrote
    #: its log into the worktree, and the docs route's SECOND `assert_clean` refused
    #: the push the gate had just announced.** The tool dirtying the tree it was
    #: about to push is task 130 s4.3 inside the tool that carries the comment about
    #: it, so the rule is enforced here rather than stated.
    import os

    env = {k: v for k, v in os.environ.items()
           if k not in ("UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC")}
    inside = subprocess.run(
        ["bash", str(SCRIPT), "--hold-show"], capture_output=True, text=True,
        cwd=work, env={**env, "PUSH_GATE_REPO": str(work), "PYTHONPATH": "",
                       "PUSH_HOLD_DIR": str(work / "docs" / "hold")})
    assert inside.returncode == 2, inside.stdout
    assert "inside the worktree" in inside.stdout
    assert not (work / "docs" / "hold").exists(), "it created it anyway"


@pytest.mark.parametrize("spec,why", [
    ("abc123 FULL", "three fields"),
    ("abc123 SORTOF 2026-10-17T22:00:00Z", "LIGHT or FULL"),
    ("abc123 FULL not-a-stamp", "does not parse"),
    ("", "wants three fields"),
])
def test_A_MALFORMED_ANNOUNCEMENT_IS_REFUSED_rather_than_recorded(work, spec, why):
    """A record that cannot be read later is worse than no record: it refuses nothing
    and looks like a hold. The mode is checked against the two words the receipt
    actually prints, and the due time must PARSE -- an unparseable stamp would make
    `epoch_of` empty and the comparison below it meaningless."""
    got = gate(work, "--hold-from", spec)
    assert got.returncode == 2, got.stdout
    assert not hold_file(work).exists(), "a malformed announcement was recorded anyway"


def test_AN_EXPIRED_HOLD_REFUSES_NOTHING_and_says_how_long_ago(work, gate_iso):
    """"until done or T plus 15 minutes, whichever first" -- the grace is the rule's
    own number. A hold that never expired would need a hand to clear it, and the hand
    is the thing this tool exists to remove."""
    gate(work, "--hold-from", f"abc123 FULL {gate_iso(-1000)}")
    shown = gate(work, "--hold-show")
    assert shown.returncode == 0, shown.stdout
    assert "EXPIRED" in shown.stdout and "refuses nothing" in shown.stdout


# -------------------------------------------------- 251: what the window OWNS
#
# **THE GAP THESE ARMS CLOSE IS AN INCIDENT AND NOT A TIDINESS.** During gates228b
# (2026-10-22 23:1xZ) gx10-2 told gx10-1 that its 160 calls to the decision service
# were "independent of the receipt": it had checked whether the run touched its
# SPAN and answered that correctly, while the question was whether it touched its
# BOX, where the decision service runs. The hold's vocabulary was tree, mode and
# due -- nothing in it named what else cannot run on the machine, so nothing made
# the span check visibly the wrong check. The mirror was live at the same hour: a
# brain restart on gx10-1 re-dials gx10-2's STT, TTS and decision service.
#
# Every arm below DRIVES THE ENTRY POINT, as the rest of this file does.


def owns_lines(out: str) -> list[str]:
    """Every OWNS line in the gate's output, as the text AFTER the label.

    Anchored on the stripped line's START and never on the substring "owns":
    the rendered absence sentence contains the words `owns nothing` inside it,
    so a substring reader would count the sentence as a second line and a
    pattern wider than its subject counts a pool and calls it a population
    (CLAUDE.md). The label differs by speaker on purpose -- `--hold-show` says
    `owns`, the record and the refusal say `they own`, because one is about
    this box and the others about the box that announced.
    """
    got = []
    for raw in out.splitlines():
        s = raw.strip()
        for label in ("they own ", "owns "):
            if s.startswith(label):
                got.append(s[len(label):].strip())
                break
    return got


SERVES = "gx10-2: the decision service, STT, TTS"


def test_THE_HOLD_CARRIES_WHAT_THE_OTHER_BOX_SERVES_and_not_only_its_span(work, gate_iso):
    """**THE FOURTH FIELD, driven end to end: recorded, shown, and refused with.**

    RED BEFORE THE FIX FOR THE FAULT'S OWN REASON, which is sharper than "the
    field is missing": `read -r tree mode due` gives the LAST variable the rest
    of the line, so the owns list landed inside `$due`, `epoch_of` returned
    empty and the pre-251 gate answered **exit 2, "the due time does not parse
    as a stamp"** -- an announcement carrying what the box serves was not
    ignored, it was REFUSED.
    """
    got = gate(work, "--hold-from", f"abc123 FULL {gate_iso(60)} {SERVES}")
    assert got.returncode == 0, got.stdout
    assert hold_file(work).is_file(), got.stdout
    assert SERVES in got.stdout, got.stdout

    shown = gate(work, "--hold-show")
    assert shown.returncode == 14, shown.stdout
    assert owns_lines(shown.stdout) == [SERVES], shown.stdout

    #: and the three fields it already had are UNHARMED by the fourth: the due
    #: time still parses, which is the whole of the pre-fix red.
    assert "abc123" in shown.stdout and "LIVE" in shown.stdout, shown.stdout


def test_A_HOLD_WITH_NO_OWNS_LIST_IS_VISIBLY_ABSENT_AND_NOT_EMPTY(work, gate_iso):
    """**AN ABSENT LIST IS NOT "OWNS NOTHING", and the two must not print alike.**

    A `getattr` default cannot report ABSENT (CLAUDE.md): an empty field after
    an `owns` label reads as a box that serves nothing, which is a CLAIM, while
    what happened is that nobody said. Only one of those two is safe to act on,
    so the record spells the difference rather than leaving it to the reader.

    This also pins the compatibility half: the three-field form is RECORDED, not
    refused. A protocol that refused the old spelling would turn a missing
    courtesy into a box that cannot record the hold it was just told about.
    """
    got = gate(work, "--hold-from", f"abc123 FULL {gate_iso(60)}")
    assert got.returncode == 0, got.stdout
    assert hold_file(work).is_file(), "the three-field form stopped recording"

    shown = gate(work, "--hold-show")
    lines = owns_lines(shown.stdout)
    assert len(lines) == 1, (lines, shown.stdout)
    rendered = lines[0]
    assert rendered != "", "the owns field printed EMPTY, which reads as 'owns nothing'"
    assert "NOT DECLARED" in rendered, rendered
    #: The sentence must disclaim the other reading IN the line a reader quotes,
    #: because that line travels alone into a message.
    assert 'NOT "owns nothing"' in rendered, rendered


def test_A_PRE_251_RECORD_STILL_READS_AND_ITS_OWNS_IS_ABSENT_NOT_EMPTY(work, gate_now):
    """**The record on disk the day this lands has four fields, not five.**

    `bench/209/reverse_apply.py:195` writes exactly this shape, and so does every
    record written by this tool before today. A reader that took the missing
    fifth field for an empty one would print "owns " and nothing -- the same
    wrong claim as above, arriving by way of the file instead of the argv.
    """
    d = hold_file(work).parent
    d.mkdir(parents=True, exist_ok=True)
    hold_file(work).write_text(
        f"deadbeef FULL {gate_now() + 600} 2026-10-18T00:07:12Z" + NL)
    shown = gate(work, "--hold-show")
    assert shown.returncode == 14, shown.stdout
    assert "deadbeef" in shown.stdout, shown.stdout
    lines = owns_lines(shown.stdout)
    assert lines and "NOT DECLARED" in lines[0], (lines, shown.stdout)


@pytest.mark.parametrize("route,args", [
    ("--push", ["0" * 40]),
    ("--push-docs-union", ["0" * 40]),
    ("--push-docs", []),
])
def test_THE_REFUSAL_NAMES_WHAT_THEY_SERVE_so_a_reader_need_not_find_a_human(
    work, route, args, gate_iso
):
    """**The refusal is the line a reader quotes, so the denominator belongs IN it.**

    `--hold-show` carrying the list and the refusal not carrying it would be the
    answer living one command away from the question: the reader who is about to
    restart the brain meets the REFUSAL, not the show. A verdict sentence carries
    its denominator (CLAUDE.md).
    """
    commit_docs(work, "two")
    gate(work, "--hold-from", f"deadbeef FULL {gate_iso(60)} {SERVES}")
    got = gate(work, route, *args)
    assert got.returncode == 14, got.stdout
    assert SERVES in got.stdout, got.stdout
    #: and the refusal says the list is held by THIS record, so "it is only a
    #: push that is held" is not a reading the text leaves open.
    assert "not only pushes" in got.stdout, got.stdout


def test_THE_REFUSAL_SAYS_NOT_DECLARED_WHEN_THE_ANNOUNCEMENT_DID_NOT_SAY(work, gate_iso):
    """The complement of the arm above, written because a narrowing whose
    complement goes unwritten leaves a hole where the behaviour used to sit."""
    commit_docs(work, "two")
    gate(work, "--hold-from", f"deadbeef FULL {gate_iso(60)}")
    got = gate(work, "--push", "0" * 40)
    assert got.returncode == 14, got.stdout
    lines = owns_lines(got.stdout)
    assert len(lines) == 1 and "NOT DECLARED" in lines[0], (lines, got.stdout)


@pytest.mark.parametrize("box,want", [
    ("gx10-1", "gx10-1: Tier A, the store, the Pi link"),
    ("gx10-2", "gx10-2: the decision service, STT, TTS"),
])
def test_THE_ANNOUNCEMENT_NAMES_WHAT_THIS_BOX_SERVES(work, box, want):
    """**BOTH ROWS ARE DRIVEN.** A table only one row of which has ever executed
    is a table nobody has seen work -- the same reason `$PUSH_BOX` exists at all.

    The announcement is the line the operator copies into the message, and the
    other box pastes it back as `--hold-from`'s fourth field; if the OWNS list
    were only in the RECORD, every hold would carry NOT DECLARED forever and the
    field would be a fix with no producer.
    """
    commit_docs(work, "two")
    got = gate_as(work, box, "--push", "0" * 40)
    assert got.returncode == 4, got.stdout
    assert owns_lines(got.stdout) == [want], got.stdout


def test_A_BOX_THE_TABLE_DOES_NOT_KNOW_ANNOUNCES_NOT_DECLARED(work):
    """A third box, or a renamed one, must not announce the wrong box's services.

    The absent branch is what the rest of this file's `boxA` fixture already
    runs under, so this arm is also the statement of what every OTHER arm's
    announcement line says -- named rather than left implicit.
    """
    commit_docs(work, "two")
    got = gate(work, "--push", "0" * 40)
    lines = owns_lines(got.stdout)
    assert len(lines) == 1 and "NOT DECLARED" in lines[0], (lines, got.stdout)
    assert "gx10-" not in lines[0], (
        "an unknown box announced another box's services", lines[0])


def test_THE_OWNS_RENDERING_HAS_ONE_WRITER_AND_NOT_TWO(work, gate_iso):
    """**A name two components both spell will be spelled two ways** (CLAUDE.md).

    `--hold-show` and the route refusal must render the SAME stored field the
    same way, or a reader comparing a transcript against a record sees two
    absences and asks which one is real. Asserted by equality of the rendered
    text and not by both containing a word.
    """
    commit_docs(work, "two")
    gate(work, "--hold-from", f"deadbeef FULL {gate_iso(60)}")
    shown = owns_lines(gate(work, "--hold-show").stdout)
    refused = owns_lines(gate(work, "--push", "0" * 40).stdout)
    assert len(shown) == 1 and len(refused) == 1, (shown, refused)
    assert shown[0] == refused[0], (shown[0], refused[0])


# ---------------------------------------------- the refusal, on all three routes


@pytest.mark.parametrize("route", ["--push", "--push-docs-union", "--push-docs"])
def test_EVERY_ROUTE_THAT_MOVES_ORIGIN_REFUSES_A_LIVE_HOLD(work, route, gate_iso):
    """**THE REFUSAL IS AN EXIT CODE THE CHAIN TESTS**, which is this repo's oldest
    unlearned lesson in its newest place: a gate printed GATE SHUT and the restart ran
    three seconds later because the chain tested another command's exit, and again on
    2026-10-14 through a `grep` in the pipeline with six of Ryan's turns inside it.

    Driven with a tree argument that would ITSELF be refused (exit 4) by the route's
    own check, so a 7 proves the hold was read FIRST and not that something else
    happened to fail.
    """
    tree = commit_docs(work, "two")
    gate(work, "--hold-from", f"deadbeef FULL {gate_iso(60)}")
    args = [route] if route == "--push-docs" else [route, "0" * 40]
    got = gate(work, *args)
    assert got.returncode == 14, got.stdout
    assert "REFUSING" in got.stdout and "deadbeef" in got.stdout
    assert "--hold-done" in got.stdout, "the refusal does not say how to clear it"
    #: AND NOTHING MOVED. The refusal is before the push, not a report after one.
    assert git(work, "rev-parse", "origin/main") != git(work, "rev-parse", "HEAD")
    assert tree


@pytest.mark.parametrize("route", ["--push", "--push-docs-union", "--push-docs"])
def test_AN_EXPIRED_HOLD_DOES_NOT_REFUSE_ANY_ROUTE(work, route, gate_iso):
    """The discriminating pair for the clause: the same arm with the stamp moved.
    Without it the refusal above could be a gate that refuses everything, which is the
    seen-to-fail rule from the other side."""
    commit_docs(work, "two")
    gate(work, "--hold-from", f"deadbeef FULL {gate_iso(-1000)}")
    args = [route] if route == "--push-docs" else [route, "0" * 40]
    got = gate(work, *args)
    assert got.returncode != 7, got.stdout
    assert "not refusing" in got.stdout


def test_A_CROSSING_IS_ALLOWED_WITH_A_REASON_AND_IS_COUNTED(work, gate_iso):
    """For the case the ruling names: the other box said "done" by voice and the
    record was not cleared. The reason is MANDATORY and is appended to a log, because
    a crossing recorded only in a transcript is a crossing nobody can count -- and
    this repo's rule is that a self-reported crossing is recorded as a crossing."""
    commit_docs(work, "two")
    gate(work, "--hold-from", f"deadbeef FULL {gate_iso(60)}")
    got = gate(work, "--cross-hold", "they said done at 22:04Z", "--push-docs")
    assert got.returncode == 0, got.stdout
    assert "CROSSING A HOLD DELIBERATELY" in got.stdout
    assert "they said done at 22:04Z" in got.stdout
    log = (work.parent / "hold" / "push-hold-crossings.log").read_text()
    assert "they said done at 22:04Z" in log and "--push-docs" in log
    assert git(work, "rev-parse", "origin/main") == git(work, "rev-parse", "HEAD")


def test_A_CROSSING_WITH_NO_REASON_IS_A_USAGE_ERROR(work):
    """An override with no reason is a flag somebody adds to a chain once and never
    removes. The reason is what a later reader has."""
    assert gate(work, "--cross-hold").returncode == 2
    assert gate(work, "--cross-hold", "", "--push-docs").returncode == 2


def test_THE_OVERRIDE_COMPOSES_WITH_EVERY_ROUTE_AND_IS_STRIPPED_FROM_ARGV(work):
    """One spelling for the whole script, so a route cannot acquire its own. The
    stripping is what the arm proves: the tree argument still reaches `--push`."""
    commit_docs(work, "two")
    got = gate(work, "--cross-hold", "a reason", "--push", "0" * 40)
    assert got.returncode == 4, got.stdout
    assert "the tree has moved since the receipt" in got.stdout


# ------------------------------------------------------------ the announcement


@pytest.mark.parametrize("route,args", [
    ("--push", ["0" * 40]),
    ("--push-docs-union", ["0" * 40]),
    ("--push-docs", []),
])
def test_EVERY_ROUTE_PRINTS_THE_ANNOUNCEMENT_BEFORE_IT_PUSHES(work, route, args):
    """The operator's job becomes copying a line. **THE SPAN FIGURE IS READ FROM THE
    ARM'S OWN COMMIT AND NOT RETYPED** -- that is the brief's own requirement and it is
    also the only way this arm can fail for the right reason: a hardcoded 2 would pass
    against a gate that printed any number at all."""
    commit_docs(work, "two", name="a.md")
    commit_docs(work, "three", name="b.md")
    want = len(git(work, "diff", "--name-only", "origin/main..HEAD").splitlines())
    got = gate(work, route, *args)
    line = [ln for ln in got.stdout.splitlines() if ln.startswith("ANNOUNCE ")]
    assert len(line) == 1, got.stdout
    assert f" {want} path(s)" in line[0], (want, line[0])
    assert route in line[0] and "boxA" in line[0]
    assert git(work, "rev-parse", "HEAD^{tree}") in line[0]


def test_THE_ANNOUNCEMENT_COMES_BEFORE_THE_WORK_AND_NOT_AFTER_IT(work):
    """A line printed after a push that failed is a line nobody sends. Asserted by
    ORDER in the output against a route that then refuses."""
    commit_docs(work, "two")
    got = gate(work, "--push", "0" * 40)
    out = got.stdout.splitlines()
    announce = next(i for i, ln in enumerate(out) if ln.startswith("ANNOUNCE "))
    refusal = next(i for i, ln in enumerate(out) if "the tree has moved" in ln)
    assert announce < refusal, got.stdout


# ------------------------------------------------------------------- the take


def take_refs(work: pathlib.Path) -> list[str]:
    out = git(work, "ls-remote", "origin", "refs/push-take/*")
    return [ln.split()[1] for ln in out.splitlines() if ln.strip()]


def test_A_RECEIPTED_PUSH_TAKES_ORIGIN_AND_RELEASES_IT(work):
    """**THE ASYMMETRY IS IN THE GATE'S RULES AND NOT IN ANYONE'S JUDGEMENT.** The
    union route runs a two-to-four-minute lint and THEN asserts origin is still an
    ancestor, so with three writers the quiet one loses and each retry buys another
    lint's exposure (three measured cases on 2026-10-16). A receipted push may take
    origin for its own length; a docs push, which can be retaken for nothing, may not.
    """
    tree = commit_docs(work, "two")
    got = gate(work, "--push-docs-union", tree)
    assert got.returncode == 0, got.stdout
    assert "TAKEN " in got.stdout and "RELEASED " in got.stdout
    #: AND IT IS GONE AFTERWARDS. A lock left behind is the nine-day waiter in a
    #: shorter form.
    assert take_refs(work) == [], take_refs(work)


def test_A_DOCS_PUSH_YIELDS_TO_ANOTHER_BOXS_LIVE_TAKE(work, gate_now):
    """The case the take exists for, driven as two boxes against one origin."""

    ref = f"refs/push-take/boxB-{gate_now() + 600}"
    git(work, "push", "-q", "origin", f"HEAD:{ref}")
    commit_docs(work, "two")

    got = gate(work, "--push-docs")
    assert got.returncode == 14, got.stdout
    assert "has TAKEN origin" in got.stdout and "boxB" in got.stdout
    assert git(work, "rev-parse", "origin/main") != git(work, "rev-parse", "HEAD")


def test_AN_EXPIRED_TAKE_IS_SWEPT_AND_REFUSES_NOTHING(work, gate_now):
    """**THE EXPIRY IS IN THE REF NAME**, so a reader tells a live take from a dead one
    with no object fetch and a session that dies mid-push cannot hold origin for the
    night. The sweep is done by whoever next notices, which is why it needs no daemon.
    """

    ref = f"refs/push-take/boxB-{gate_now() - 60}"
    git(work, "push", "-q", "origin", f"HEAD:{ref}")
    commit_docs(work, "two")

    got = gate(work, "--push-docs")
    assert got.returncode == 0, got.stdout
    assert take_refs(work) == [], "the dead take was not swept"


def test_A_BOX_IS_NOT_BLOCKED_BY_ITS_OWN_TAKE(work, gate_now):
    """A lock that locks out its own holder is a lock that gets crossed by habit."""

    ref = f"refs/push-take/boxA-{gate_now() + 600}"
    git(work, "push", "-q", "origin", f"HEAD:{ref}")
    commit_docs(work, "two")
    got = gate(work, "--push-docs")
    assert got.returncode == 0, got.stdout


def test_THE_TAKE_IS_CROSSABLE_WITH_THE_SAME_ONE_OVERRIDE(work, gate_now):
    """One override for one family of refusal: two flags for "I know, do it anyway" is
    how one of them gets used without reading."""

    ref = f"refs/push-take/boxB-{gate_now() + 600}"
    git(work, "push", "-q", "origin", f"HEAD:{ref}")
    commit_docs(work, "two")
    got = gate(work, "--cross-hold", "boxB's push finished, its ref is stale",
               "--push-docs")
    assert got.returncode == 0, got.stdout
    assert "CROSSING A TAKE DELIBERATELY" in got.stdout


def test_THE_OTHER_BOX_CAN_DRIVE_THE_SAME_GATE_WITH_ITS_OWN_RECORD(work, gate_iso):
    """`PUSH_BOX` and `PUSH_HOLD_DIR` are per box by construction: a hold record is
    what THIS box was told, and two boxes reading one file would be the shared
    append-only log fault. Without this the contended path could not be driven at all,
    and a lock nobody has seen work is a claim."""
    gate(work, "--hold-from", f"aaa FULL {gate_iso(600)}")
    assert gate(work, "--hold-show").returncode == 14
    assert gate_as(work, "boxB", "--hold-show").returncode == 0, (
        "boxB read boxA's hold record")


def test_AN_ARM_THAT_INHERITS_A_HOLD_RECORD_ANSWERS_7_WHERE_IT_WANTED_13(
    work, tmp_path, monkeypatch, gate_now
):
    """**THE CONTAMINATION PATH, DRIVEN, so the autouse isolation above is a fix that
    has been SEEN to be needed rather than a precaution.**

    This is the live incident of 2026-10-18T00:0xZ reproduced on purpose: a helper
    that builds its own environment inherits whatever `PUSH_HOLD_DIR` is set, the
    gate's hold check runs BEFORE the union probe, and a refusal at 7 arrives where
    the arm was asserting 13. Both numbers are correct behaviour of the gate; what
    was wrong was the arm's belief about which question it had asked. The autouse
    fixture makes this reachable only by setting the variable deliberately, as here.
    """

    d = tmp_path / "someone-elses-hold"
    d.mkdir()
    (d / "push-hold").write_text(
        f"e6dc07d8 FULL {gate_now() + 600} 2026-10-18T00:07:12Z" + NL)
    monkeypatch.setenv("PUSH_HOLD_DIR", str(d))

    union_probe_repo(work)
    lines = four_inside(work)
    lines[2] = "mind /home/other/repos/Hexapod/mind/src/mind/__init__.py"
    probe_printing(work, lines)
    got = drive_probe(work)
    assert got.returncode == 14, (
        "the hold check no longer runs before the union probe, so the incident "
        "this arm records could not happen again -- re-read the route order",
        got.stdout + got.stderr)
    assert "union imports:" not in got.stdout, (
        "the probe ran anyway; the refusal is supposed to come first", got.stdout)


def test_NO_TWO_REFUSALS_WITH_DIFFERENT_REMEDIES_SHARE_AN_EXIT_CODE():
    """**THE EXIT CODE TABLE IS DECLARED HERE AND ASSERTED AGAINST THE SCRIPT.**

    209's first cut gave the hold refusal exit 7, which `--push-docs-union` has used
    for UNION LINT RED since the file was written: a chainer branching on 7 would
    have had to tell "the other box holds origin, wait" from "your tree does not
    lint, fix it". Nothing fails on that until the day something branches on it, and
    the author had read the diff rather than the table. So the table is pinned: a
    new code is added HERE first, which is the only place that shows the whole set.
    """
    import re

    declared = {
        2: "usage, not a repo, fetch failed",
        3: "rebase failed",
        4: "tree dirty, or the tree moved off the receipted one",
        5: "origin moved, or the incoming span is not docs-only",
        6: "a code subtree moved since the receipt",
        7: "union lint red",
        8: "push rejected by origin",
        9: "this commit is not on origin",
        10: "the union test gate is red",
        11: "the union test gate printed no verdict",
        12: "a .venv appeared under the worktree",
        13: "a package did not resolve inside the tree",
        14: "a hold or a take the other box owns (task 209)",
        #: 240: the WINDOW take could not be written (origin unreachable).
        #: Its own code because `arm_watcher.sh` branches on it to say the
        #: window holds nothing, out loud, rather than arming in silence --
        #: which is the state three receipts were in on 2026-10-22.
        15: "the window take could not be created",
        #: 283 step 1: `--prepare` could not persist the base it rebased from.
        #: Its own code, and NOT 15, because this test is what found the
        #: collision: the remedies differ (origin unreachable at arming vs a
        #: local ref namespace that refused a write) and a chainer branching on
        #: 15 would have been told the wrong thing. Added here first, as the
        #: docstring instructs, which is how the table stays the whole set.
        16: "the prepared base could not be written (283 step 1)",
        #: 312 / decision 122: `--land` was handed a span the classifier calls
        #: FULL. Its own code and NOT 14: the remedy is "arm a receipt", not
        #: "wait for the other box", and gx10-1's agents branch on 14 meaning
        #: the second. The LIGHT land's own gates reuse 7 (lint red), 10 (test
        #: red), 8 (push rejected) and 12 (a .venv under the worktree),
        #: because the remedies are the same ones those numbers already mean.
        17: "--land was given a FULL span; the receipt stands",
        #: 312 FOLLOW-UP, 2026-10-30: `--land` exported PYTHONPATH over the
        #: worktree's four src dirs and a package still resolved OUTSIDE it,
        #: so `make test` would have tested another tree. **Its own code and
        #: NOT 13**, although 13 is the same sentence about the union route:
        #: the remedies differ, 13 by retaking a receipt and 18 in the shell
        #: the land was run from, and gx10-1's agents branch on these
        #: numbers. Added here first, as the docstring instructs.
        18: "--land's imports did not resolve inside the tree it would push",
        #: 337, 2026-10-30: a CODE `--land` waited on a peer receipt to the
        #: ceiling of that ref's own hold and it was STILL at origin. **Its
        #: own code and NOT 14**, although 14 is the same family: 14 means
        #: "the other box holds origin and nothing was attempted", and this
        #: means "the gates ran, this tree is green, and the wait ran out" --
        #: the remedy is a MESSAGE and a quiet window, not a retry. gx10-1's
        #: agents branch on 14, so widening it would change what they were
        #: told. Added here first, as the docstring instructs.
        19: "--land waited on a peer receipt to its ceiling and it still holds",
        #: 348: the span's own test files red under the clock shift. Its own
        #: code and NOT 10: the remedy is a clock seam in a reached file, read
        #: from the test-clock logs, not whatever `make test` said.
        20: "--land's test-clock-span is red",
        #: 348: the span's test set could not be read -- never an empty set.
        21: "--land could not read which test files the span reaches",
        #: 353: a timer collides with the land's predicted ceiling and the
        #: wait for it cannot be MEASURED (no collider named, a system-
        #: manager collider, an unreadable field, or past the whole bound).
        #: Its own code: the remedy is reading the grid, not the tree.
        22: "--land could not wait out a timer that collides with its ceiling",
        #: 433: origin's take refs could not be read (`push_take` exit 93,
        #: 432 (3)). Its own code and NOT 14 or 19: nothing is known to hold
        #: origin; the remedy is reaching origin and re-running.
        93: "origin's take refs could not be read; no push (433)",
    }
    src = SCRIPT.read_text()
    found = {int(m) for m in re.findall(r"(?:^|;|\s)(?:exit|return) ([0-9]+)\b", src)}
    found.discard(0)
    #: **AND THE CODES HANDED TO THE ONE VERB THAT EXITS WITH ITS CALLER'S
    #: NUMBER** (the 312 follow-up, 2026-10-30). The import-site check became
    #: one implementation with two callers, so its exit code is now an
    #: ARGUMENT and a `grep` for `exit <n>` stopped seeing 13 and 18 at all --
    #: the table losing its subject, not the file losing two refusals, and the
    #: same shape as every instrument in this repo that went quiet when what
    #: it read moved. So the argument sites are read, and the verb is asserted
    #: to exit with the number it was given.
    assert 'exit "$code"' in src, (
        "the delegating verb no longer exits with its caller's number, so the "
        "codes read below are not exit codes")
    passed = re.findall(r'imports_resolve_inside \w+ "\$venv" "\$src" ([0-9]+)', src)
    assert len(passed) == 2, (
        "the import-site check has two callers, each with its own declared "
        "code; this read found another number of them", passed)
    found |= {int(m) for m in passed}
    assert found == set(declared), (
        "the script's exit codes and this table disagree -- add the new code to the "
        "table with its meaning, and check first that no other refusal already uses "
        "it", sorted(found), sorted(declared))

    #: And the two that 209 collided: same number means same remedy, so they differ.
    assert 'exit 7; }' in src and 'UNION LINT RED' in src
    assert src.count("exit 14") >= 2, "the hold and the take both refuse at 14"


def test_THE_FIXTURES_CLOCK_IS_THE_GATES_CLOCK_AND_NOT_PYTHONS(gate_now, gate_iso):
    """**THIS ARM CAN ONLY FAIL UNDER `make test-clock`, WHICH IS THE POINT.**

    At +0 the two clocks agree, so a revert of `gate_iso()` to `datetime.now()` is
    invisible here and red at +30. That is exactly the shape of the fault it
    pins: five arms passed every ordinary run of this suite for a day and were
    red at every offset, because the gate compares with bash's `date -u +%s`
    and the shift moves Python's clock only.

    So the assertion is the RELATION, not a value: `gate_iso(d)` parses back to
    `gate_now() + d`. Under the shift that holds only while `iso` reads the
    gate's clock; the moment it reads Python's, the two are a month apart.
    """
    import datetime as dt

    base = gate_now()
    for delta in (0, 60, -3600):
        parsed = dt.datetime.strptime(gate_iso(delta), "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=dt.UTC)
        #: 2 s of slack for the second boundary between the two `date` calls,
        #: and no more: a wider window would admit the whole 30-day offset.
        assert abs(int(parsed.timestamp()) - (base + delta)) <= 2, (
            delta, parsed, base)


# ------------------------------------------- 233: the announced span is OURS


def announced(out: str) -> int:
    """The path count off the ANNOUNCE line, or -1 if it did not print one."""
    for line in out.splitlines():
        if line.startswith("ANNOUNCE "):
            parts = line.split()
            return int(parts[parts.index("path(s)") - 1])
    return -1


def announced_base(out: str) -> str:
    for line in out.splitlines():
        if line.strip().startswith("base "):
            return line.split()[1]
    return ""


def test_THE_ANNOUNCED_SPAN_EXCLUDES_WHAT_THE_OTHER_BOX_PUSHED(work):
    """TASK 233, THE LIVE DEFECT. Measured by gx10-1 at 2026-10-19T11:30:11Z: its
    docs push announced **12 paths for a true span of 4**, eight of them gx10-2's
    and the planning session's files, because the span was a TREE-TO-TREE diff
    against origin/main's tip rather than against the merge-base.

    Here: this box changes ONE doc, the other box lands a DIFFERENT doc the
    pushing branch never touches, and the announcement must still read 1.
    """
    commit_docs(work, "mine")
    land_on_origin(work, code=False)          # origin gains docs/other.md
    git(work, "fetch", "-q", "origin")

    #: THE DENOMINATOR: the tree-to-tree form, run here so the arm proves the
    #: fixture really does separate the two readings rather than passing because
    #: nothing moved. 2 is the defect's answer, 1 is the truth.
    tip = git(work, "rev-parse", "origin/main")
    stale = git(work, "diff", "--name-only", f"{tip}..HEAD").split()
    mb = git(work, "merge-base", "HEAD", "origin/main")
    true = git(work, "diff", "--name-only", f"{mb}..HEAD").split()
    assert len(stale) > len(true), (
        f"the fixture does not reproduce the defect: {stale} vs {true}")
    assert "docs/other.md" in stale and "docs/other.md" not in true

    got = gate(work, "--push-docs")
    assert got.returncode == 0, got.stdout + got.stderr
    assert announced(got.stdout) == len(true) == 1, got.stdout
    assert announced_base(got.stdout), "the ANNOUNCE line names no base"


def test_A_PATH_THIS_BOX_DID_CHANGE_IS_STILL_COUNTED(work):
    """The other half, so the fix is not 'announce a smaller number'."""
    commit_docs(work, "mine", name="note.md")
    commit_docs(work, "also mine", name="second.md")
    git(work, "fetch", "-q", "origin")
    got = gate(work, "--push-docs")
    assert got.returncode == 0, got.stdout + got.stderr
    assert announced(got.stdout) == 2, got.stdout


def test_THE_ANNOUNCE_LINE_NAMES_A_BASE_A_READER_CAN_RE_DERIVE(work):
    """Step 3. The old line told the reader the figures were 'not a retyped
    span', which is authority asserted in a tool's own output -- true only while
    the figure is right, and for 12-against-4 it was not. The base is printed so
    the claim is checkable instead of asserted."""
    commit_docs(work, "mine")
    git(work, "fetch", "-q", "origin")
    #: TAKEN BEFORE THE GATE RUNS. The route rebases and pushes, so HEAD moves
    #: and `merge-base HEAD origin/main` afterwards is a DIFFERENT commit than
    #: the one announced. The first cut of this arm compared against the
    #: post-push value and failed on correct output -- the stale-reading rule,
    #: inside a test for a stale-base defect.
    mb = git(work, "merge-base", "HEAD", "origin/main")
    got = gate(work, "--push-docs")
    short = announced_base(got.stdout)
    assert short, got.stdout
    assert mb.startswith(short), f"{short} is not the merge-base {mb}"
    assert "merge-base HEAD origin/main" in got.stdout


def test_AN_UNREADABLE_SPAN_IS_NOT_ANNOUNCED_AS_ZERO(work):
    """A span that could not be computed must not read as a small push. The
    convincing-zero rule, in the line the other box acts on."""
    text = SCRIPT.read_text()
    assert "SPAN UNREADABLE" in text
    i = text.index("SPAN UNREADABLE")
    assert "NOT zero" in text[i:i + 400], "the refusal does not say so"


# --------------------------------------------------- brief 240: the WINDOW take
#
# Three receipts ran on 2026-10-22 with no window take ref at all. Both boxes
# read `git ls-remote origin 'refs/push-take/*'`, got zero refs, and read that
# as "no window is open" -- which it could not mean, because nothing wrote one.
# The READER (`assert_no_take`) was built and called from all three push routes
# the whole time; only the writer was missing, so the refusal that would have
# stopped a crossing at 23:39:43Z had nothing to read.


def window_ref(work: pathlib.Path, box: str, expiry: int) -> str:
    ref = f"refs/push-take/receipt-{box}-{expiry}"
    git(work, "push", "-q", "origin", f"HEAD:{ref}")
    return ref


def test_THE_WINDOW_TAKE_IS_NAMED_SO_THE_EXISTING_PARSER_CAN_READ_IT(work, gate_now):
    """**THE NAME IS THE MECHANISM AND A WRONG TAIL MAKES IT INVISIBLE.**

    `takes_live` parses the TRAILING dash-segment as the expiry and
    `continue`s past anything non-numeric. Brief 240 writes the name as
    `receipt-<box>-<id>`; if that id were a slug -- `receipt-gx10-2-gates240`
    -- the ref would be skipped by the refusal AND by the sweep, which is a
    hold that holds nothing and reads exactly like the absence it replaces.
    So the id IS the expiry, and this asserts the writer produces a name the
    reader can see.
    """
    sha = git(work, "rev-parse", "HEAD")
    expiry = gate_now() + 900
    got = gate(work, "--take-window", sha, str(expiry))

    assert got.returncode == 0, got.stdout
    ref = got.stdout.strip().splitlines()[-1]
    assert ref == f"refs/push-take/receipt-boxA-{expiry}"
    assert ref.rsplit("-", 1)[1].isdigit(), "the tail must parse as an epoch"
    assert ref in take_refs(work)

    #: And the reader sees it as LIVE, which is the property the name buys.
    #: 240 (c) put the KIND between the two: `LIVE WINDOW <ref> ...`.
    listed = gate(work, "--takes").stdout
    assert f"LIVE WINDOW {ref}" in listed, listed


def test_ANOTHER_BOXS_OPEN_WINDOW_REFUSES_A_PUSH_AND_NAMES_THE_TREE(work, gate_now):
    """The refusal that did not fire on 2026-10-22, driven.

    Brief 240 step 1 asks for the ref, its TREE and its expiry. The tree was
    being read into `_sha` by `takes_live` and dropped one line before the
    refusal that needed it, so a reader was told what was held but not what
    is in it.
    """
    expiry = gate_now() + 900
    ref = window_ref(work, "boxB", expiry)
    tree = git(work, "rev-parse", "HEAD^{tree}")
    commit_docs(work, "two")

    got = gate(work, "--push-docs")

    assert got.returncode == 14, got.stdout
    assert "RECEIPT WINDOW is open" in got.stdout, got.stdout
    assert ref in got.stdout
    assert tree in got.stdout, "step 1's TREE field"
    assert git(work, "rev-parse", "origin/main") != git(work, "rev-parse", "HEAD")


def test_MY_OWN_WINDOW_REFUSES_MY_PUSH_AND_MY_OWN_PUSH_TAKE_DOES_NOT(work, gate_now):
    """**BRIEF 240 STEP 2, AND THE TWO ARE TOLD APART BY NAME ALONE.**

    The original step 2 ("a push from a box whose own take is open refuses")
    contradicts a deliberate line: `assert_no_take` skips `$BOX-` so a push's
    own in-flight 900 s take cannot refuse the push that created it. Restated
    and driven here: the author's own WINDOW take refuses -- "a receipt's done
    cannot be forgotten by its own author" -- and its own PUSH take still does
    not, with no second branch, because `receipt-boxA-` does not match the
    `boxA-` skip prefix.
    """
    expiry = gate_now() + 900
    own_window = window_ref(work, "boxA", expiry)
    commit_docs(work, "two")

    got = gate(work, "--push-docs")
    assert got.returncode == 14, got.stdout
    assert "YOUR OWN RECEIPT WINDOW" in got.stdout, got.stdout
    assert own_window in got.stdout

    #: THE COMPLEMENT, and it is the arm that proves the skip survived: the
    #: same box's PUSH take, same box, same origin, refuses nothing.
    git(work, "push", "-q", "origin", "--delete", own_window)
    git(work, "push", "-q", "origin", f"HEAD:refs/push-take/boxA-{expiry}")

    got = gate(work, "--push-docs")
    assert got.returncode == 0, got.stdout


# ---- 240 (b): a GREEN receipt's window becomes the push take at its done ---
#
# gates260 released its window at 20:32:46Z and pushed at 20:34:09Z; gx10-1's
# 261 landed at 20:33:39Z inside that gap and the push refused. Docs-only, so
# the union route paid; a CODE commit there voids the receipt.


def done_window_ref(work: pathlib.Path, box: str, expiry: int) -> str:
    ref = f"refs/push-take/receipt-done-{box}-{expiry}"
    git(work, "push", "-q", "origin", f"HEAD:{ref}")
    return ref


def test_240b_RESTAMP_CREATES_THE_NEW_REF_BEFORE_DELETING_THE_OLD(work, gate_now):
    """**ORIGIN IS HELD TWICE IN THE MIDDLE AND NEVER ZERO TIMES**, which is
    the whole mechanism: a delete-then-create would reintroduce the very gap
    this item closes, with a smaller number on it and nobody watching.

    Driven against the real bare remote, so the refs are really there.
    """
    expiry = gate_now() + 3600
    old = window_ref(work, "boxA", expiry)
    done_at = gate_now() + 900

    got = gate(work, "--restamp-window", old, str(done_at))

    assert got.returncode == 0, got.stdout
    #: **240 (c) CHANGED THE EXPIRY THIS LANDS ON.** `done_at` is inside the
    #: ceiling here, so the hold is LEFT at the ceiling and the ref keeps
    #: that number; the arm's subject -- create before delete -- is
    #: unchanged and is what the ref list below still proves.
    assert "WINDOW HELD TO ITS CEILING" in got.stdout
    assert take_refs(work) == [f"refs/push-take/receipt-done-boxA-{expiry}"], \
        "the old ref survived, or the new one was never made"
    #: THE SHA TRAVELS: the new ref holds what the old one held, so the
    #: refusal on the other box still names the tree being protected.
    assert git(work, "rev-parse", "HEAD").strip() in \
        git(work, "ls-remote", "origin", "refs/push-take/*")


def test_240b_A_RESTAMP_OF_A_REF_THAT_IS_NOT_AT_ORIGIN_LEAVES_EVERYTHING(work, gate_now):
    """**EVERY FAILURE LEAVES THE OLD WINDOW STANDING.** An un-re-stamped
    window expires at its ceiling, which holds origin too long -- the safe
    direction. The opposite failure, releasing the old and failing to create
    the new, IS the gap."""
    expiry = gate_now() + 3600
    got = gate(work, "--restamp-window",
               f"refs/push-take/receipt-boxA-{expiry}", str(gate_now() + 900))

    assert got.returncode == 15, got.stdout
    assert "is not at origin" in got.stdout
    assert take_refs(work) == []


def test_240b_MY_OWN_DONE_WINDOW_LETS_MY_RECEIPTED_PUSH_THROUGH_AND_RELEASES_IT(
        work, gate_now):
    """The point of the whole item: after a green done the window is held FOR
    this push, so this push crosses it -- and the crossing is not a skip. The
    ref is released only after `verify_at_origin`, so the hold ends when the
    push it protects has actually landed.
    """
    expiry = gate_now() + 900
    done_window_ref(work, "boxA", expiry)
    #: `commit_code` returns the TREE, which is what `--push` is given.
    tree = commit_code(work, "code under the receipt").strip()
    head = git(work, "rev-parse", "HEAD").strip()

    got = gate(work, "--push", tree)

    assert got.returncode == 0, got.stdout
    #: **312 CHANGED HOW THIS PUSH GETS THROUGH, NOT WHETHER IT DOES.** Before
    #: the amendment the done-ref was a hold held FOR this push and the route
    #: crossed it; now it is SPENT the instant it exists, so the waiter sweeps
    #: it before any route has to decide whether it may be crossed. The arm's
    #: subject -- my own green receipt does not block my own receipted push,
    #: and nothing of it outlives the push -- is unchanged.
    assert "SPENT" in got.stdout, got.stdout
    assert take_refs(work) == [], "the spent marker outlived the push"
    assert head in git(work, "ls-remote", "origin", "refs/heads/main")


def test_240b_MY_OWN_DONE_WINDOW_NO_LONGER_REFUSES_MY_DOCS_PUSH(work, gate_now):
    """**THIS ARM IS THE REVERSE OF THE ONE IT REPLACES, AND THE REVERSAL IS
    THE 2026-10-30 AMENDMENT.**

    It used to read: a docs push of mine is not the receipted push, so my own
    green receipt refuses it -- closing the gates260 gap, where origin moved
    between a receipt's done and its push.

    What that bought was a hold over an object with no cost left in it, and
    what it cost was measured twice in one night in the mirror case: a spent
    done-ref refusing the OTHER box's live push, released by hand after a
    message, in both directions. The gates260 gap is not reopened unguarded:
    `--push` still asserts origin has not moved and refuses at 5 with "origin/
    main is not an ancestor of HEAD", which is the check that was always doing
    the correctness work. What goes is the WAIT.

    **345 NARROWED IT BACK BY ONE WORD: PAST ITS DUE.** The due is now in the
    PAST here, because the gates260 gap this arm's first form was closing is
    exactly what reopened at 02:05:33Z on 2026-10-31 -- a docs push walked
    through 340's green done-ref 32 seconds after its receipt ended and voided
    94 minutes. The reversal above was right about the OBJECT (a finished
    receipt costs nothing to retake) and wrong about the one at origin INSIDE
    its due, which under 337's swap is a green whose push has not begun. So:
    inside its due it is waited on (`test_345_THE_EXEMPTION_IS_NARROWLY_THE_
    PUSHER_OWN_REF_UNDER_THE_SWAP`), and past its due it is swept with no hand
    -- which is what kept those two stalls closed and is what this arm pins.
    """
    expiry = gate_now() - 60
    ref = done_window_ref(work, "boxA", expiry)
    commit_docs(work, "a note I happened to write after my receipt finished")

    got = gate(work, "--push-docs")

    assert got.returncode == 0, got.stdout
    assert "SPENT" in got.stdout, got.stdout
    assert ref not in take_refs(work), "the spent marker was not swept"


@pytest.mark.parametrize("route,code", [
    ("--push-docs", False),
    ("--push", True),
])
def test_240b_THE_OTHER_BOXS_DONE_WINDOW_REFUSES_NO_ROUTE(work, gate_now, route, code):
    """**STALLS 1 AND 2 OF 2026-10-30, ONE IN EACH DIRECTION.** A spent
    `receipt-done-gx10-1-*` refused gx10-2's live push while its holder had
    already said in writing that it was not pushing; the mirror refused
    gx10-1 the same night. Both were released by hand.

    The old arm asserted the refusal as the feature. It is driven on BOTH
    routes now because the refusal was on both and the release has to be too.

    **345: THE DUE IS IN THE PAST, AND THAT IS THE WHOLE OF WHAT CHANGED.**
    Both of those stalls were refusals over a green that was never going to
    push -- its holder had said so in writing -- and a done ref past its own
    due is exactly that green, named by its own name. Inside its due it is a
    green whose push has not begun, and since 345 every publishing route waits
    on it rather than voiding it. The release this arm pins is the one that
    needs no message: the expiry is in the ref and this read parses it.
    """
    expiry = gate_now() - 60
    ref = done_window_ref(work, "boxB", expiry)
    #: THE SPAN FOLLOWS THE ROUTE: `--push-docs` refuses a code path at 4 for
    #: its own reasons, which would hide the thing this arm is about.
    tree = (commit_code if code else commit_docs)(work, "mine")

    got = gate(work, route, *((tree,) if code else ()))

    assert got.returncode == 0, got.stdout
    assert "came back GREEN" not in got.stdout, got.stdout
    assert ref not in take_refs(work), "the other box's spent marker stood"


def test_240b_THE_DONE_FORM_IS_NOT_MISREAD_AS_A_RUNNING_WINDOW(work, gate_now):
    """**THE GLOB ORDER, PINNED.** `receipt-done-boxB-...` also matches
    `receipt-*`, so a case arm testing the running form first would label
    every post-done hold "a measurement still in flight" and tell the
    operator to wait for a ceiling that is not coming.
    """
    expiry = gate_now() + 900
    ref = done_window_ref(work, "boxB", expiry)
    commit_docs(work, "mine")

    out = gate(work, "--takes").stdout

    #: 312: the two forms still have to be told apart, and the consequence of
    #: getting it wrong is now the opposite one -- a done-ref misread as a
    #: running window would be a hold that should not exist, and a running
    #: window misread as done would be swept while its receipt is still going.
    assert f"SPENT DONE {ref}" in out, out
    assert "LIVE WINDOW" not in out, out


def test_240b_A_DONE_WINDOW_IS_RELEASABLE_AND_SWEEPABLE_LIKE_ANY_OTHER(
        work, gate_now):
    """It shares the namespace, so it inherits the reader, the sweep and the
    release -- which is the reason for sharing it."""
    expiry = gate_now() + 900
    ref = done_window_ref(work, "boxA", expiry)
    assert gate(work, "--release-window", ref).returncode == 0
    assert take_refs(work) == []

    #: AND THE SWEEP, through the same not-LIVE branch every take uses. 312:
    #: a done-ref is SPENT at every instant, so the stamp below no longer has
    #: to be in the past for it to be swept -- it is kept in the past anyway,
    #: because the arm is about the sweep and not about the state word.
    dead = done_window_ref(work, "boxB", gate_now() - 10)
    commit_docs(work, "mine")
    assert gate(work, "--push-docs").returncode == 0
    assert dead not in take_refs(work)


def test_RELEASE_WINDOW_REMOVES_IT_AND_REFUSES_A_REF_THAT_IS_NOT_ONE(work, gate_now):
    """The release half, and its guard.

    `--release-window` takes a WINDOW ref and nothing else: pointed at a
    push take it refuses rather than deleting, because the two are different
    locks sharing a namespace and a release that deletes by shape would take
    out a live sibling.
    """
    expiry = gate_now() + 900
    ref = window_ref(work, "boxA", expiry)

    assert gate(work, "--release-window", ref).returncode == 0
    assert take_refs(work) == []

    git(work, "push", "-q", "origin", f"HEAD:refs/push-take/boxA-{expiry}")
    got = gate(work, "--release-window", f"refs/push-take/boxA-{expiry}")
    assert got.returncode == 2, got.stdout
    assert take_refs(work) == [f"refs/push-take/boxA-{expiry}"], \
        "a push take must survive a window release aimed at it"


def test_AN_EXPIRED_WINDOW_IS_SWEPT_LIKE_ANY_OTHER_TAKE(work, gate_now):
    """The window take inherits the sweep because it shares the namespace,
    which is the reason for sharing it: the reader stays one implementation.

    **IT WOULD NOT HAVE REACHED 2026-10-23's ORPHAN**, which was LIVE with
    731 s to run when its process was killed. A sweep clears dead refs; the
    release surviving the kill is what clears a live one, and that is why
    `arm_watcher.sh` releases from `ExecStopPost=` rather than from a trap.
    """
    #: **312 MOVED THE STAMP AND NOT THE SUBJECT.** A window is live until its
    #: due PLUS FIFTEEN MINUTES now -- the inter-box rule's own number, and the
    #: same grace the local record is void past -- so a 60-second-old expiry is
    #: inside the grace and is a hold. The arm's subject is the sweep, so the
    #: stamp goes past the grace; `test_312a_A_WINDOW_INSIDE_ITS_DUE_PLUS_
    #: FIFTEEN_STILL_HOLDS` is the other side of the same line.
    window_ref(work, "boxB", gate_now() - 60 - 900)
    commit_docs(work, "two")

    got = gate(work, "--push-docs")
    assert got.returncode == 0, got.stdout
    assert take_refs(work) == [], "the dead window was not swept"


def test_THE_REFUSAL_RESOLVES_A_TREE_IT_HAS_NEVER_FETCHED(work, tmp_path, gate_now):
    """**THE BRANCH WHOSE PRECONDITION WAS THE COMPLEMENT OF ITS CALLER'S.**

    Step 1's tree field first read `git rev-parse "$sha^{tree}"` against the
    LOCAL object store. `refs/push-take/*` is not in the default fetch
    refspec, so the other box's receipted commit is never here -- while this
    box's own commits always are, and `assert_no_take` SKIPS this box's own
    refs. **The resolving case and the calling case were disjoint by
    construction**, so `(unfetched: <sha>)` was not a rare degradation but
    the normal output of the only caller that prints it. Measured on its
    first live use against gx10-1's gates251b window, 2026-10-23.

    This drives the real situation and not a simulation of it: a SECOND
    clone makes a commit, pushes a window take ref pointing at it, and the
    first clone has no way to have seen that object. Against the pre-fix
    line this arm reads `(unfetched: …)`; with the fetch it reads the tree.
    """
    other = tmp_path / "otherbox"
    subprocess.run(["git", "clone", "-q", str(tmp_path / "origin.git"), str(other)],
                   check=True, capture_output=True)
    git(other, "config", "user.email", "o@example.invalid")
    git(other, "config", "user.name", "o")
    git(other, "config", "commit.gpgsign", "false")
    (other / "docs" / "theirs.md").write_text("theirs" + NL)
    git(other, "add", "-A")
    git(other, "commit", "-qm", "the other box's receipted commit")
    their_sha = git(other, "rev-parse", "HEAD")
    their_tree = git(other, "rev-parse", "HEAD^{tree}")
    ref = f"refs/push-take/receipt-boxB-{gate_now() + 900}"
    git(other, "push", "-q", "origin", f"HEAD:{ref}")

    #: THE CONTROL: this clone genuinely cannot resolve it yet. Without this
    #: the arm would pass on a fixture that happened to share the object,
    #: which is how the defect survived being written.
    assert subprocess.run(["git", "rev-parse", "--quiet", "--verify",
                           f"{their_sha}^{{tree}}"], cwd=work,
                          capture_output=True).returncode != 0, \
        "the fixture already has the object; this arm would prove nothing"

    commit_docs(work, "two")
    got = gate(work, "--push-docs")

    assert got.returncode == 14, got.stdout
    assert their_tree in got.stdout, (
        "the refusal did not resolve the tree it was refusing on", got.stdout)
    assert "unfetched" not in got.stdout, got.stdout

    #: AND IT LEFT NO REF BEHIND. `FETCH_HEAD` and not a named probe, because
    #: a refusal is the one path nobody watches and a named ref would
    #: accumulate there unseen -- the stray-ref fault one level in, on the
    #: local box instead of origin.
    local = git(work, "for-each-ref", "--format=%(refname)", "refs/tmp")
    assert local == "", f"the refusal left refs behind: {local}"


def test_240c_A_GREEN_RECEIPT_INSIDE_ITS_CEILING_KEEPS_THE_CEILING(work, gate_now):
    """**THE BRANCH THAT WAS GIVING HOLD AWAY.** Measured on gates262: the
    arm took the window to 00:33:18Z on a 3600 s ceiling, the receipt was
    green at 23:43:36Z, and the re-stamp moved the expiry DOWN to 23:58:36Z
    -- 2,082 s of hold handed back, under a line reading "WINDOW HELD PAST
    DONE". Every LIGHT receipt does this: ~10 minutes of gates against a
    3600 s ceiling.

    Ruled (B) by the planning session: `max(ceiling, done + grace)`.
    """
    ceiling = gate_now() + 3600
    old = window_ref(work, "boxA", ceiling)
    done_at = gate_now() + 900

    got = gate(work, "--restamp-window", old, str(done_at))

    assert got.returncode == 0, got.stdout
    assert take_refs(work) == [f"refs/push-take/receipt-done-boxA-{ceiling}"], \
        "the hold was shortened to done+grace"
    assert "WINDOW HELD TO ITS CEILING" in got.stdout
    assert "NOT shortened" in got.stdout
    #: the line carries BOTH, so a reader can see which way it moved
    assert "already outlasts done plus" in got.stdout


def test_240c_B_A_RECEIPT_PAST_ITS_CEILING_IS_HELD_TO_DONE_PLUS_GRACE(work, gate_now):
    """The other branch, and the one the old line was always right about: a
    receipt that ran to or past its ceiling has no hold left to keep, so the
    grace is a genuine EXTENSION and says so."""
    ceiling = gate_now() + 60
    old = window_ref(work, "boxA", ceiling)
    done_at = gate_now() + 900

    got = gate(work, "--restamp-window", old, str(done_at))

    assert got.returncode == 0, got.stdout
    assert take_refs(work) == [f"refs/push-take/receipt-done-boxA-{done_at}"]
    assert "WINDOW HELD PAST DONE" in got.stdout
    assert "past the ceiling" in got.stdout


def test_240c_C_TAKES_PRINTS_THE_KIND_OF_EVERY_REF_SHAPE(work, gate_now):
    """gx10-1's request, and their reason: `LIVE` on a receipt that finished
    eleven minutes ago is only readable by someone who knows 240 (b) exists.
    Three shapes, three kinds, each read from the ref's own NAME."""
    expiry = gate_now() + 900
    window = window_ref(work, "boxB", expiry)
    git(work, "push", "-q", "origin",
        f"HEAD:refs/push-take/receipt-done-boxB-{expiry}")
    git(work, "push", "-q", "origin", f"HEAD:refs/push-take/boxB-{expiry}")

    listed = gate(work, "--takes").stdout

    #: **312 SPLIT THE STATE FROM THE FORM AND BOTH ARE STILL PRINTED.** The
    #: form is what the ref IS (gx10-1's ask: "LIVE on a receipt that finished
    #: eleven minutes ago is only readable by someone who knows 240 (b)
    #: exists"); the state is whether it holds anything. A DONE ref is SPENT
    #: at every instant, which is the one line of this listing the amendment
    #: changed, and it is now legible without knowing 240 (b) at all.
    assert f"LIVE WINDOW {window}" in listed, listed
    assert f"SPENT DONE refs/push-take/receipt-done-boxB-{expiry}" in listed, listed
    assert f"LIVE PUSH refs/push-take/boxB-{expiry}" in listed, listed


def test_240c_D_THE_KIND_IS_READ_FROM_THE_NAME_AND_NEVER_FROM_THE_AGE(work, gate_now):
    """The FORM is what the ref IS and not how long it has left; inferring it
    from the remaining seconds would be timing again, which is the thing the
    second infix replaced.

    312: a done-ref's STATE does not move with its age either -- SPENT before
    its due and SPENT after it -- so this drives both sides of the due to pin
    that the amendment did not quietly reintroduce an age test one field
    along.
    """
    for stamp in (gate_now() - 10, gate_now() + 600):
        ref = f"refs/push-take/receipt-done-boxB-{stamp}"
        git(work, "push", "-q", "origin", f"HEAD:{ref}")
        listed = gate(work, "--takes").stdout
        assert f"SPENT DONE {ref}" in listed, listed
        git(work, "push", "-q", "origin", "--delete", ref)


def test_240c_E_AN_UNREADABLE_CEILING_LEAVES_THE_GRACE_STANDING(work, gate_now):
    """`max()` needs the old ref's own tail and a non-numeric one is ABSENT,
    not zero. The grace then stands alone -- the same direction every other
    failure in `restamp_window` takes.

    **THIS ARM PASSES BEFORE AND AFTER THE FIX AND IS KEPT ANYWAY**, said
    here rather than left for a reader to assume it caught something. The
    pre-fix code ignored the old expiry entirely, so "the grace stands
    alone" was its only behaviour; what this pins is that introducing
    `max()` did not turn an unreadable tail into an arithmetic error inside
    the function that holds origin. Four of 240 (c)'s five arms fail pre-fix
    (results 240's 8.8 part); this is the fifth and it is a guard, not a
    reproduction."""
    done_at = gate_now() + 900
    git(work, "push", "-q", "origin", "HEAD:refs/push-take/receipt-boxA-notanepoch")

    got = gate(work, "--restamp-window",
               "refs/push-take/receipt-boxA-notanepoch", str(done_at))

    assert got.returncode == 0, got.stdout
    assert f"refs/push-take/receipt-done-boxA-{done_at}" in take_refs(work)


# ================================================== BRIEF 280: THE HOLD LINE
#
# **A DUE TIME IS AN UPPER BOUND AND NOTHING BESIDE IT NAMED THE RELEASE.**
# gx10-2's gates277 announcement said due 21:35:03Z and the hold stood eleven
# minutes, because a green receipt releases on its own push and the ceiling is
# reached only by an author who took a receipt and never pushed. A peer reading
# `--takes` empty 31 minutes later inferred the hold had never been taken --
# wrong, and wrong in the direction that accuses a peer.
#
# One observation, three causes. Step 1 puts the condition in the line; step 2
# makes the empty listing say which of the three this box SAW.


def pre_280_takes(tmp: pathlib.Path) -> pathlib.Path:
    """A COPY of the gate with step 2's dispatch reverse-applied.

    The real file is never written: a harness that mutates in place and
    restores can un-write work landed since its snapshot (CLAUDE.md). The
    anchor is asserted unique before the mutant is written -- a harness whose
    anchor matches twice mutates the wrong site and scores a hole that is
    another line's silence (task 134).
    """
    text = SCRIPT.read_text()
    anchor = "  --takes)            takes_report ;;"
    assert text.count(anchor) == 1, text.count(anchor)
    out = tmp / "push_gate_pre280.sh"
    out.write_text(text.replace(anchor, "  --takes)            takes_live ;;"))
    return out


def gate_script(work: pathlib.Path, script: pathlib.Path, *args: str,
                hold: pathlib.Path | None = None) -> subprocess.CompletedProcess:
    """`gate()` against a NAMED script and an optional named hold directory.

    The hold directory is a parameter because step 2's journal lives there:
    the "never taken" arm needs a directory no earlier arm has read origin
    from, and the three-cause arms need one that persists ACROSS calls.
    """
    import os

    env = {k: v for k, v in os.environ.items()
           if k not in ("UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC")}
    env["PUSH_HOLD_DIR"] = str(hold if hold is not None else work.parent / "hold")
    env["PUSH_BOX"] = "boxA"
    return subprocess.run(
        ["bash", str(script), *args], capture_output=True, text=True,
        cwd=work, env={**env, "PUSH_GATE_REPO": str(work), "PYTHONPATH": ""})


def drop_ref(work: pathlib.Path, ref: str) -> None:
    git(work, "push", "-q", "origin", "--delete", ref)


# ------------------------------------------- step 1: the line carries the clause


def test_280_THE_HOLD_LINE_CARRIES_ITS_DUE_TIME_AND_ITS_RELEASE_CONDITION(
        work, gate_iso):
    """The clause, in the arming box's own voice, from the gate's own file."""
    due = gate_iso(3600)
    got = gate(work, "--hold-line", f"99d3384e {due}")

    assert got.returncode == 0, got.stdout
    assert f"receipt running on tree 99d3384e, due {due}" in got.stdout, got.stdout
    assert f"released on this box's push, or at {due} if none" in got.stdout, got.stdout
    #: THE AMENDMENT OF 2026-10-25 05:34Z, in the line both boxes read.
    assert ("if both green: the push that unblocks held work goes first, the "
            "other re-receipts on the union") in got.stdout, got.stdout
    #: And it names what this box serves, so the line is already 251's
    #: four-field announcement.
    assert "gx10-1" not in got.stdout, "the box table was read for the wrong box"
    assert "OWNS" in got.stdout


def test_280_A_HOLD_LINE_WITH_AN_UNPARSEABLE_DUE_IS_REFUSED(work):
    """A due time that does not parse is a refusal and not a line that reads
    as if it carried one: `release_clause` would print the junk back."""
    got = gate(work, "--hold-line", "99d3384e not-a-stamp")
    assert got.returncode == 2, got.stdout
    assert "does not parse as a stamp" in got.stdout


def test_280_THE_RELEASE_WORDING_HAS_EXACTLY_ONE_OWNER_IN_THE_TOOLS(work, gate_iso):
    """**THE BRIEF'S OWN REQUIREMENT: the wording lives in ONE place both
    boxes' scripts read, not retyped.**

    Both boxes run these same files, so "both boxes' scripts" is this pair.
    `arm_watcher.sh` prints the announcement at the arm and must reach the
    sentence through `push_gate.sh --hold-line`, because a name two components
    both spell will be spelled two ways (CLAUDE.md) -- and two spellings of a
    release condition is a peer reading one box's wording against the other's.
    """
    gate_text = SCRIPT.read_text()
    watcher = (REPO / "tools" / "arm_watcher.sh").read_text()

    def code_only(text: str) -> str:
        """**THE SUBJECT IS THE CODE, NOT THE PROSE ABOUT IT.** Both files
        document the clause in a comment, as they document everything else
        here, and a grep wider than its subject counts a pool and calls it a
        population (CLAUDE.md). The denominators are printed by the asserts
        below rather than left to a reader of a bare `not in`."""
        return "\n".join(ln for ln in text.splitlines()
                         if not ln.lstrip().startswith(("#:", "#")))

    gate_code = code_only(gate_text)
    watcher_code = code_only(watcher)

    #: ONE printf of the sentence, in `release_clause`, and nowhere else.
    assert gate_code.count("released on %s push, or at %s if none") == 1
    assert "released on this box's push" not in gate_code, (
        "the sentence is spelled a second time as a literal in executable code",
        [ln for ln in gate_code.splitlines() if "released on this box" in ln])
    assert "released on" not in watcher_code, (
        "arm_watcher.sh spells the release condition itself instead of asking "
        "the one owner for it",
        [ln for ln in watcher_code.splitlines() if "released on" in ln])
    assert "--hold-line" in watcher_code, (
        "arm_watcher.sh does not call the verb that owns the wording")
    assert "re-receipts on the union" not in watcher_code


def test_280_THE_RECORD_AND_THE_REFUSAL_CARRY_THE_CONDITION_IN_THE_READERS_VOICE(
        work, gate_iso):
    """**THE SUBJECT IS A PARAMETER AND THE SENTENCE IS NOT.** A reader of the
    RECORD must not be told that their own push releases a hold they did not
    take, so the record and the refusal say "the holding box's" where the
    announcement says "this box's" -- the same split `owns_render` already
    makes between "they own" and "owns"."""
    due = gate_iso(600)
    recorded = gate(work, "--hold-from", f"deadbeef FULL {due}")
    assert recorded.returncode == 0, recorded.stdout
    assert f"released on the holding box's push, or at {due} if none" \
        in recorded.stdout, recorded.stdout

    shown = gate(work, "--hold-show")
    assert shown.returncode == 14, shown.stdout
    assert "released on the holding box's push" in shown.stdout, shown.stdout

    #: THE REFUSAL IS THE LINE A READER QUOTES, so it carries both halves.
    refused = gate(work, "--push-docs")
    assert refused.returncode == 14, refused.stdout
    assert "released on the holding box's push" in refused.stdout, refused.stdout
    assert "re-receipts on the union" in refused.stdout, refused.stdout


# -------------------------------- step 2: an empty `--takes` says which cause


def test_280_TWO_GREEN_RECEIPTS_NO_LONGER_HOLD_EACH_OTHER(work, gate_now):
    """**STALL 3 OF 2026-10-30: GREEN AGAINST GREEN.** Both boxes finished at
    once, each done-ref read to the gate as a live hold, and neither box
    pushed in the order its own ref implied. 280's amendment answered it with
    a printed tiebreak, which is a sentence for two humans at 3 a.m.; 312
    answers it by removing the state -- a finished receipt holds nothing, so
    there is no pair to break.

    **THE SENTENCE IS NOT RETIRED, ONLY THIS CALLER OF IT.** Two RUNNING
    windows finishing together is still a real question about who pushes
    first, and `--hold-line` still carries the answer; what is gone is the
    `--takes` block that counted live done-refs, a count that can only ever
    be zero now.
    """
    expiry = gate_now() + 900
    for b in ("boxB", "boxC"):
        git(work, "push", "-q", "origin",
            f"HEAD:refs/push-take/receipt-done-{b}-{expiry}")

    two = gate(work, "--takes")
    assert "TWO GREEN RECEIPTS" not in two.stdout, two.stdout
    assert two.stdout.count("SPENT DONE") == 2, two.stdout

    #: AND THE SENTENCE STILL HAS ITS OWNER AND ITS LIVE CALLER.
    line = gate(work, "--hold-line", "deadbeef 2099-01-01T00:00:00Z")
    assert "re-receipts on the union" in line.stdout, line.stdout


def test_280_AN_EMPTY_TAKES_TELLS_RELEASED_FROM_EXPIRED_FROM_NEVER_TAKEN(
        work, tmp_path, gate_now):
    """**THE WHOLE OF STEP 2, AND THE PRE-FIX CONTROL IS THE HALF THAT PROVES
    IT HAD A SUBJECT.**

    Three causes drive the same observation -- `git ls-remote` returns nothing
    -- and the pre-fix gate printed ZERO BYTES for all three, which is one
    output for three questions. The three post-fix verdicts are asserted
    DIFFERENT from each other, not merely non-empty: three lines that all said
    "something happened" would be the same defect with more words.

    The journal is this box's own sightings, so each arm gets its own hold
    directory: a shared one would let the arm before it answer this arm's
    question (CLAUDE.md, the shared-scratch-path family).
    """
    pre = pre_280_takes(tmp_path)

    #: ---- CAUSE A: a green receipt's hold, deleted by the push it was held for.
    released_dir = tmp_path / "hold-released"
    expiry = gate_now() + 900
    done_ref = f"refs/push-take/receipt-done-boxB-{expiry}"
    git(work, "push", "-q", "origin", f"HEAD:{done_ref}")
    seen = gate_script(work, SCRIPT, "--takes", hold=released_dir)
    #: 312: the ref is SPENT the moment it exists, and the JOURNAL is what
    #: this arm is about -- the sighting is recorded before any sweep, so the
    #: verdict below still has its evidence. That is the property the split
    #: between `takes_note` and the sweep was always carrying and is now
    #: load-bearing: a spent marker is deleted, and what this box SAW is not.
    assert f"SPENT DONE {done_ref}" in seen.stdout, seen.stdout
    drop_ref(work, done_ref)
    released = gate_script(work, SCRIPT, "--takes", hold=released_dir)

    assert released.returncode == 0, released.stdout
    assert "RELEASED ON ITS OWN PUSH" in released.stdout, released.stdout
    assert done_ref in released.stdout
    #: THE HASH AND THE STAMP the brief asks for, both on the lines.
    assert git(work, "rev-parse", "HEAD") in released.stdout, released.stdout
    assert "EXPIRED AT ITS CEILING" not in released.stdout

    #: ---- CAUSE B: a window that reached its ceiling; its `--end` released it.
    expired_dir = tmp_path / "hold-expired"
    #: 312: a window is live until its due PLUS 900 s, so a ceiling ten
    #: seconds old is still a hold. The subject here is the VERDICT about a
    #: window that ran out of time, so the stamp goes past the grace.
    past = gate_now() - 10 - 900
    window_ref = f"refs/push-take/receipt-boxB-{past}"
    git(work, "push", "-q", "origin", f"HEAD:{window_ref}")
    seen = gate_script(work, SCRIPT, "--takes", hold=expired_dir)
    assert f"DEAD WINDOW {window_ref}" in seen.stdout, seen.stdout
    drop_ref(work, window_ref)
    expired = gate_script(work, SCRIPT, "--takes", hold=expired_dir)

    assert "EXPIRED AT ITS CEILING" in expired.stdout, expired.stdout
    assert "RELEASED ON ITS OWN PUSH" not in expired.stdout

    #: ---- CAUSE C: never taken, from a directory that has read origin once.
    never_dir = tmp_path / "hold-never"
    never = gate_script(work, SCRIPT, "--takes", hold=never_dir)
    assert "NO TAKE REF RECORDED" in never.stdout, never.stdout
    #: **AND IT IS ABSENT, NOT ZERO**: the line is about this box's reads and
    #: carries their count, because a blind control means ABSENT (CLAUDE.md).
    assert "ABSENT, not zero" in never.stdout, never.stdout
    assert "read origin's take refs 1 time(s)" in never.stdout, never.stdout

    #: ---- THE THREE ARE DIFFERENT SENTENCES, which is the brief's wording.
    three = {released.stdout, expired.stdout, never.stdout}
    assert len(three) == 3, "two causes print the same verdict"

    #: ---- THE PRE-FIX CONTROL: one output -- zero bytes -- for all three.
    pre_out = []
    for hold_dir, ref, expires in (
            (tmp_path / "pre-released", "refs/push-take/receipt-done-boxB-", expiry),
            (tmp_path / "pre-expired", "refs/push-take/receipt-boxB-", past),
            (tmp_path / "pre-never", None, None)):
        if ref is not None:
            git(work, "push", "-q", "origin", f"HEAD:{ref}{expires}")
            gate_script(work, pre, "--takes", hold=hold_dir)
            drop_ref(work, f"{ref}{expires}")
        got = gate_script(work, pre, "--takes", hold=hold_dir)
        assert got.returncode == 0, got.stdout
        pre_out.append(got.stdout)
    assert pre_out == ["", "", ""], (
        "the pre-fix gate did not print one output for all three causes, so "
        "this arm is measuring the fixture", pre_out)

    #: AND THE REAL FILE IS UNTOUCHED -- bytes against the file on disk, never
    #: `git diff --quiet`, which reads a dirty baseline as a failed restore.
    assert "takes_report" in SCRIPT.read_text()


def test_280_THE_VERDICT_NEVER_REACHES_THE_PARSER_THAT_DELETES_REFS(work, gate_now):
    """**THE SPLIT IS LOAD-BEARING AND THIS IS WHY.**

    `assert_no_take` consumes `takes_live` through `< <(...)` and its loop
    DELETES any ref whose first field is not `LIVE`. A verdict sentence on
    that stdout would be read as a ref row and handed to `git push --delete`.
    So the verdict belongs to `takes_report`, the `--takes` entry point, and
    the routes must still refuse exactly as they did: driven here, with a
    live window on another box, rather than read out of the source.
    """
    expiry = gate_now() + 900
    ref = f"refs/push-take/receipt-boxB-{expiry}"
    git(work, "push", "-q", "origin", f"HEAD:{ref}")

    got = gate(work, "--push-docs")
    assert got.returncode == 14, got.stdout
    assert "the other box's RECEIPT WINDOW is open" in got.stdout
    #: THE REF IS STILL THERE: nothing in the refusal path deleted a live take.
    assert ref in take_refs(work), "the refusal deleted the ref it refused on"
    #: And the machine listing is unchanged in shape for that parser.
    listed = gate(work, "--takes").stdout
    assert f"LIVE WINDOW {ref}" in listed, listed
    assert listed.splitlines()[0].startswith("LIVE "), listed


def test_280_THE_JOURNAL_LIVES_OUTSIDE_THE_WORKTREE_AND_IS_BOUNDED(work, gate_now):
    """A live writer's file inside the tree is `git add`ed mid-write and then
    blocks the next checkout (task 130 s4.3), and an unbounded journal is a
    file nobody ever reads the end of. Both are properties of the paths, so
    both are asserted against the script rather than described."""
    text = SCRIPT.read_text()
    assert 'TAKES_SEEN_FILE="$HOLD_DIR/push-takes-seen"' in text
    assert "TAKES_SEEN_MAX=200" in text
    assert 'tail -n "$TAKES_SEEN_MAX" "$TAKES_SEEN_FILE"' in text
    #: DRIVEN: the files land in the hold directory the arm named, which the
    #: gate already refuses to place inside the repo.
    gate(work, "--takes")
    hold = work.parent / "hold"
    assert (hold / "push-takes-reads").is_file()
    assert not (work / "push-takes-seen").exists()


def test_280_THE_VERDICT_IS_PER_BOX_AND_A_BOX_NAME_CONTAINS_A_DASH(
        work, tmp_path, gate_now):
    """**TWO BOXES IN ONE JOURNAL, AND THE REAL BOX NAMES.**

    The verdict reads the LAST transition per box, so it has to split a ref
    name into box and expiry -- and `gx10-1` CONTAINS A DASH, so any split on
    `-` files the verdict under a box that does not exist. The expiry comes off
    the tail first (it is the trailing segment, which is 240's whole
    mechanism), then the infix, done-first.

    Driven through the entry point with a planted journal rather than through
    two receipts, because the subject here is the READER: the three arms above
    drive the writer.
    """
    hold = tmp_path / "hold-twobox"
    hold.mkdir()
    now = gate_now()
    gone_window = f"refs/push-take/receipt-gx10-2-{now - 1000}"
    gone_done = f"refs/push-take/receipt-done-gx10-1-{now + 900}"
    (hold / "push-takes-seen").write_text(NL.join([
        f"{now - 3000} SEEN WINDOW {gone_window} {now - 1000} aaaaaaaa",
        f"{now - 900} GONE WINDOW {gone_window} {now - 1000} aaaaaaaa",
        f"{now - 800} SEEN DONE+900 {gone_done} {now + 900} bbbbbbbb",
        f"{now - 700} GONE DONE+900 {gone_done} {now + 900} bbbbbbbb",
    ]) + NL)
    (hold / "push-takes-reads").write_text(f"{now - 3000} {now} 7" + NL)
    (hold / "push-takes-last").write_text("")

    got = gate_script(work, SCRIPT, "--takes", hold=hold)
    assert got.returncode == 0, got.stdout
    out = got.stdout

    #: BOTH BOXES, under their own names, with the dash intact.
    assert "  gx10-2: EXPIRED AT ITS CEILING" in out, out
    assert "  gx10-1: RELEASED ON ITS OWN PUSH" in out, out
    assert "gx10" not in out.replace("gx10-1", "").replace("gx10-2", ""), (
        "a box name was split on its dash", out)
    #: EACH VERDICT CARRIES ITS OWN REF, SHA AND STAMP, not the other's.
    assert f"{gone_window}" in out and "aaaaaaaa" in out, out
    assert f"{gone_done}" in out and "bbbbbbbb" in out, out
    #: AND THE DENOMINATOR: the 7 reads the journal carried PLUS THIS ONE.
    #: `takes_note` runs before the verdict, so the count a reader is given
    #: includes the read they are looking at -- which is the honest figure and
    #: is asserted here rather than left to be rediscovered as an off-by-one.
    assert "8 read(s)" in out, out
    #: THE CAVEAT BELONGS TO ONE BRANCH ONLY and neither of these is it.
    assert "CAVEAT" not in out, out


# ================================================================= 283 STEP 1
# **THE SEQUENCE THIS FILE'S OWN HEADER PRESENTS AS THE WORKFLOW HANDED THE
# UNION ROUTE AN EMPTY SPAN.**
#
# `--prepare` rebases and keeps its pre-rebase HEAD in a shell variable that
# dies with the process. A receipt later, `--push-docs-union` computes
# `merge-base HEAD origin/main` -- and after that rebase HEAD is a DESCENDANT of
# origin/main, so the merge-base IS origin/main and the incoming set is empty by
# construction. gx10-1 read it at 274's landing: `incoming paths (0)`, verdict
# 0, six paths unclassified. Results 251's 2186-2200 part recorded the mechanism
# for the arm where origin had NOT moved, where an empty span is harmless; this
# is the complement that was left unwritten.
#
# Every arm below drives the real sequence against the local bare remote, and
# the DISCRIMINATOR IS THE PRINTED COUNT: the route lands either way, which is
# why the defect survived a landing. A verdict nobody could falsify is what the
# persisted base makes falsifiable.

PREPARE_NS = "refs/worktree/push-gate"


def prepared(w: pathlib.Path, which: str) -> str:
    out = subprocess.run(["git", "rev-parse", "--verify", "--quiet",
                          f"{PREPARE_NS}/{which}"], cwd=w, capture_output=True,
                         text=True)
    return out.stdout.strip()


def test_PREPARE_PERSISTS_THE_BASE_IT_REBASED_FROM(work):
    commit_docs(work, "mine")
    before = git(work, "rev-parse", "HEAD")
    land_on_origin(work, code=False)
    #: READ FROM THE REMOTE AFTER THE LANDING AND BEFORE THE PREPARE: `onto` is the
    #: origin/main the rebase actually used, which is the moved tip. The first version
    #: of this arm read it before `land_on_origin` and failed -- correctly, about the
    #: test's own arithmetic rather than the script's.
    onto = git(work, "ls-remote", "origin", "refs/heads/main").split()[0]
    got = gate(work, "--prepare")
    assert got.returncode == 0, got.stdout + got.stderr
    #: THE FOUR REFS, each asserted against a value computed HERE and not against
    #: the gate's own printout: an instrument quoting itself is not a reading.
    assert prepared(work, "head") == before
    assert prepared(work, "onto") == onto
    assert prepared(work, "result") == git(work, "rev-parse", "HEAD")
    assert prepared(work, "base") == git(work, "merge-base", before, "origin/main")
    assert "PREPARED-BASE written" in got.stdout


def test_THE_UNION_ROUTE_USES_THE_PERSISTED_BASE_AND_SEES_THE_REAL_COUNT(work):
    """**THE DEFECT, END TO END.** Pre-fix this prints `incoming paths (0)`.

    The other box's commit is `docs/other.md`, so the real incoming count is 1 and
    the route still lands -- the pre-fix run landed too, on a verdict about
    nothing. The arm therefore asserts the COUNT and the named path, never the
    exit code, because the exit code is the thing that did not discriminate.
    """
    #: **THE RECEIPT IS TAKEN BEFORE ORIGIN MOVES, which is the real sequence and
    #: the route's whole reason to exist**: a receipt, then a rebase that brings
    #: only docs, then this route rather than a re-receipt. Taking the tree id
    #: after the prepare instead (my first version) is the OTHER shape, and it is
    #: `test_A_RECEIPT_TAKEN_ON_THE_PREPARES_OWN_OUTPUT_...`'s subject.
    commit_docs(work, "mine")
    receipted = git(work, "rev-parse", "HEAD^{tree}")
    land_on_origin(work, code=False)
    prep = gate(work, "--prepare")
    assert prep.returncode == 0, prep.stdout + prep.stderr
    assert receipted != git(work, "rev-parse", "HEAD^{tree}"), (
        "the rebase brought nothing in, so this arm is not about the union route")
    got = gate(work, "--push-docs-union", receipted)
    assert got.returncode == 0, got.stdout + got.stderr
    assert "incoming paths (1)" in got.stdout, got.stdout
    assert "docs/other.md" in got.stdout, got.stdout
    assert "union base: the PERSISTED pre-rebase base" in got.stdout, got.stdout
    #: AND THE BASE IT DID NOT USE IS NAMED BESIDE IT: the two agreeing is the
    #: normal case and the two DIFFERING is the whole defect, so a reader must be
    #: able to see which this run was.
    assert "A DIFFERENT COMMIT" in got.stdout, got.stdout
    assert "ON ORIGIN" in got.stdout
    #: CLEARED ON THE PUSH: a base from before a landing is a stale base.
    assert [w for w in ("base", "head", "onto", "result")
            if prepared(work, w)] == [], "the prepared base survived the push"


def test_A_CODE_PUSH_ALSO_CLEARS_THE_PREPARED_BASE(work):
    commit_docs(work, "mine")
    land_on_origin(work, code=False)
    gate(work, "--prepare")
    assert prepared(work, "base"), "nothing to clear: the fixture is wrong"
    got = gate(work, "--push", git(work, "rev-parse", "HEAD^{tree}"))
    assert got.returncode == 0, got.stdout + got.stderr
    assert "PREPARED-BASE cleared: 4 of 4" in got.stdout, got.stdout


def test_A_PREPARED_BASE_IS_IGNORED_WHEN_THE_TREE_MOVED_SINCE_THE_PREPARE(work):
    """The brief's condition: the ref is read only while HEAD is the rebase's result.

    A commit after the prepare means the stored triple is about a state nobody is
    pushing. The route then computes as it did before 283 and SAYS SO -- the
    absent-ref path and the stale-ref path print the same line, because they are
    the same claim: this run had no usable prepared base.
    """
    commit_docs(work, "mine")
    land_on_origin(work, code=False)
    gate(work, "--prepare")
    commit_docs(work, "later", name="later.md")
    got = gate(work, "--push-docs-union", git(work, "rev-parse", "HEAD^{tree}"))
    assert "union base: computed here" in got.stdout, got.stdout
    assert "PERSISTED pre-rebase base" not in got.stdout


def test_THE_UNION_ROUTE_CHAINS_ON_THE_EMPTY_SPAN_REFUSAL(work):
    """Step 2 at the route, and **A MEASURED LIMIT ON WHAT STEP 2 CAN SEE.**

    **EXIT 5 CANNOT FIRE ON THE PRE-FIX SEQUENCE, and that is a fact about the
    tool's subject rather than a gap in it.** The wrong base the pre-fix route
    computed was `merge-base HEAD origin/main` after a rebase, which IS
    `origin/main`: the two arguments are then the SAME COMMIT, so the tool
    correctly reports "origin did not move" -- true about the pair it was handed
    and false about the world. Results 251's harmless arm (a prepare onto an
    origin that had not moved) hands it the identical pair, so from inside
    `union_check.py` the two are indistinguishable, which is exactly why step 1
    persists the base instead of asking the tool to be cleverer.

    What exit 5 does guard is a base that DIFFERS from origin/main with nothing
    between them -- a stale or mis-derived base. Reachable here by landing an
    EMPTY commit on origin after the prepare: origin moved, the content did not.
    The brief rules that case refused (the tool prints both trees so a reader can
    see it was the benign shape), and the point of the arm is that the ROUTE
    CHAINS ON THE EXIT: the push does not happen.
    """
    commit_docs(work, "mine")
    prep = gate(work, "--prepare")
    assert prep.returncode == 0, prep.stdout + prep.stderr
    before_push = git(work, "ls-remote", "origin", "refs/heads/main").split()[0]
    other = work.parent / "other_empty"
    subprocess.run(["git", "clone", "-q", str(work.parent / "origin.git"), str(other)],
                   check=True, capture_output=True)
    git(other, "config", "user.email", "o@example.invalid")
    git(other, "config", "user.name", "o")
    git(other, "config", "commit.gpgsign", "false")
    git(other, "commit", "-q", "--allow-empty", "-m", "origin moves, content does not")
    git(other, "push", "-q", "origin", "HEAD:main")
    got = gate(work, "--push-docs-union", git(work, "rev-parse", "HEAD^{tree}"))
    assert got.returncode == 5, got.stdout + got.stderr
    assert "incoming verdict 5" in got.stdout, got.stdout
    assert "origin moved and nothing incoming: base is wrong" in got.stdout
    #: THE OUTCOME, not the exit: nothing landed, which is what chaining means.
    assert git(work, "ls-remote", "origin", "refs/heads/main").split()[0] != \
        git(work, "rev-parse", "HEAD"), "the push happened past the refusal"
    assert before_push != git(work, "rev-parse", "HEAD")


def test_THE_PREPARED_BASE_REFS_ARE_PER_WORKTREE_AND_NOT_SHARED(work, worktree):
    """**WHY THE NAMESPACE IS `refs/worktree/` AND NOT THE BRIEF'S `refs/push-gate/`.**

    Ordinary refs are shared by every worktree of a repository, and this box runs
    a worktree per task. Two agents preparing at once would each read the other's
    base: a shared scratch path with a ref instead of a filename, which is the
    fault that put one agent's census under another's query at exit 0. So the
    isolation is MEASURED here rather than trusted: the prepare runs in the
    worktree and the main checkout cannot see what it wrote.
    """
    commit_docs(work, "mine")
    land_on_origin(work, code=False)
    got = gate(worktree, "--prepare")
    assert got.returncode == 0, got.stdout + got.stderr
    assert prepared(worktree, "base"), got.stdout
    assert prepared(work, "base") == "", (
        "the prepared base is visible from the MAIN checkout: the namespace is "
        "shared and two concurrent prepares would overwrite each other")


def test_A_RECEIPT_TAKEN_ON_THE_PREPARES_OWN_OUTPUT_DOES_NOT_USE_THE_STORED_BASE(work):
    """**THE SECOND CONDITION, WHICH THE BRIEF DID NOT STATE AND MY OWN PUSH FOUND.**

    The union route asks "what arrived SINCE THE RECEIPT" -- it is the one case
    where a receipt survives a rebase -- so the stored base is the incoming
    boundary only when the prepare came AFTER the receipt. Prepare first and
    receipt the rebased tree (the order a box is forced into when origin has
    already moved before the receipt is armed) and the stored base makes the
    rebase's own arrivals look incoming. Here they are CODE, so the route would
    have refused a legitimate push with "retake the receipt" -- a FULL window,
    about code the receipt had already covered.

    The discriminator is the argument the route already takes: if the receipted
    TREE is the tree the prepare produced, the receipt is on the prepare's own
    output. Driven with CODE arriving, because that is the refusal it prevents.
    """
    commit_docs(work, "mine")
    land_on_origin(work, code=True)
    prep = gate(work, "--prepare")
    assert prep.returncode == 0, prep.stdout + prep.stderr
    assert "incoming verdict 3" in prep.stdout, "the fixture did not land code"
    #: THE RECEIPT IS TAKEN HERE, on the prepare's output, which is the whole
    #: condition: the tree id handed to the route is this one.
    receipted = git(work, "rev-parse", "HEAD^{tree}")
    got = gate(work, "--push-docs-union", receipted)
    assert got.returncode == 0, got.stdout + got.stderr
    assert "union base: computed here" in got.stdout, got.stdout
    assert "IS the tree the prepare produced" in got.stdout, got.stdout
    assert "incoming paths (0)" in got.stdout, got.stdout
    #: AND THE EMPTY SPAN IS THE TRUE ANSWER HERE, said by the tool rather than
    #: inferred: base and head are the same commit, so nothing arrived SINCE the
    #: receipt. This is the arm results 251 recorded as harmless, now in words.
    assert "origin did not move" in got.stdout, got.stdout
    assert "ON ORIGIN" in got.stdout


# ===========================================================================
# BRIEF 312 (decision 122) AND ITS 2026-10-30 AMENDMENT
# ===========================================================================
#
# **DECISION 122 DROPS THE CEREMONY FOR A LIGHT DIFF**: lint, test, push, and
# nothing else -- no hold record, no `refs/push-take/*` ref, no announcement,
# no `.precheck/<tree-id>`, and neither receipt script called.
#
# **THE AMENDMENT IS SEVEN MEASURED STALLS FROM ONE NIGHT** (2026-10-30, both
# boxes), and the framing is gx10-1's: a push yields to a receipted push
# BECAUSE a live window cannot be retaken for nothing. That reasoning was
# never sound about a FINISHED window -- a finished receipt cannot be retaken
# either, because there is nothing left to take. The gate was applying a rule
# about cost to an object that no longer had that cost. Each arm below names
# the stall it would have prevented.


def recbin(tmp_path: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
    """`git` and `make` on PATH, RECORDING every call, with `git` still real.

    **THE RECORDER DELEGATES AND DOES NOT FAKE.** A `git` that answered from a
    fixture would make the whole route a simulation of itself; this one appends
    the argv and then `exec`s the real binary, so the push below really lands in
    the bare remote and the call list is a reading of what happened rather than
    of what was arranged. `make` is the one that does not delegate: the fixture
    Makefile has no `test` target and the assertion is about WHICH targets the
    route asks for, never about their contents.
    """
    import os as _os

    bindir = tmp_path / "recbin"
    bindir.mkdir()
    log = tmp_path / "calls.log"
    real_git = shutil.which("git")
    assert real_git, "no git on PATH"
    (bindir / "git").write_text(
        "#!/bin/sh" + NL
        + 'printf "git %s' + chr(92) + 'n" "$*" >> ' + str(log) + NL
        + "exec " + real_git + ' "$@"' + NL)
    #: 348: `test-clock` is the one target whose RESULT an arm chooses. With
    #: `CLOCK_STUB_LOG` set it copies that file to each offset's log at the
    #: `CLOCK_LOG=` the route passed and exits `CLOCK_STUB_RC`, so a red span
    #: clock run is drivable without three real suites.
    (bindir / "make").write_text(
        "#!/bin/sh" + NL
        + 'printf "make %s' + chr(92) + 'n" "$*" >> ' + str(log) + NL
        #: 353: WHEN each gate started, by the tool's clock, for the arm
        #: that must prove no gate ran before the nightly's run finished.
        + 'if [ -n "${MAKE_TIMES_LOG:-}" ]; then printf "%s %s' + chr(92)
        + 'n" "$(date -u +%s)" "$1" >> "$MAKE_TIMES_LOG"; fi' + NL
        #: 661: WHERE each gate's temp tree was, and a file written into it, for
        #: the arms that prove the land removes its own tree green and red; and
        #: one target made RED with an anchored id, for the end line's first red.
        + 'if [ -n "${MAKE_TMPDIR_LOG:-}" ]; then printf "%s' + chr(92)
        + 'n" "${TMPDIR:-}" >> "$MAKE_TMPDIR_LOG";'
        + ' : > "${TMPDIR:-/nonexistent}/written-by-$1"; fi' + NL
        #: 818: `make test` as a SCRIPT the arm chooses (a real `test_shards.py`
        #: over a tiny target), so the load rerun is driven, never a canned line.
        + 'if [ "$1" = test ] && [ -n "${MAKE_TEST_SCRIPT:-}" ]; then'
        + ' "$MAKE_TEST_SCRIPT"; exit $?; fi' + NL
        + 'if [ -n "${MAKE_RED:-}" ] && [ "$1" = "$MAKE_RED" ]; then'
        + ' echo "FAILED tests/test_x.py::test_red_one - boom"; exit 2; fi' + NL
        + 'if [ "$1" = test-clock ] && [ -n "${CLOCK_STUB_LOG:-}" ]; then' + NL
        + '  for a in "$@"; do case "$a" in CLOCK_LOG=*) cl=${a#CLOCK_LOG=} ;; esac; done' + NL
        + '  for d in 30 180 400; do cp "$CLOCK_STUB_LOG" "$cl.$d.log"; done' + NL
        + '  exit "${CLOCK_STUB_RC:-1}"' + NL
        + "fi" + NL
        + "exit 0" + NL)
    for name in ("git", "make"):
        (bindir / name).chmod(0o755)
    _os.environ  # noqa: B018  (documentation: PATH is set by the caller, not here)
    return bindir, log


def classifier(tmp_path: pathlib.Path, mode: str) -> pathlib.Path:
    """A stand-in for `tools/receipt_mode.py` -- THE BINARY, NEVER THE VERDICT.

    `$PUSH_RECEIPT_MODE` points at the classifier the way
    `$ARM_WATCHER_PUSH_GATE` points at this gate: it says WHICH tool answers,
    not WHAT it answers. A flag that let a caller assert the mode would be the
    thing `receipt_mode.py`'s own docstring refuses ("a mode a caller passes is
    a mode a caller gets wrong at 2 a.m."), and
    `test_312_THE_MODE_IS_THE_CLASSIFIERS_AND_NEVER_AN_ARGUMENT` pins that the
    real default is the real tool.
    """
    p = tmp_path / f"classify_{mode}.py"
    p.write_text(
        "import sys" + NL
        + f'print("mode: {mode}")' + NL
        + f'print("reason: {mode}: fixture")' + NL
        + f'sys.exit({0 if mode == "LIGHT" else 1})' + NL)
    return p


def land(work: pathlib.Path, tmp_path: pathlib.Path, mode: str,
         *extra: str, **env_extra: str) -> tuple[subprocess.CompletedProcess, str]:
    """`--land` with the recorder on PATH. Returns the run and the call log."""
    env, log = land_env(work, tmp_path, mode, **env_extra)
    got = subprocess.run(["bash", str(SCRIPT), "--land", *extra],
                         capture_output=True, text=True, cwd=work, env=env)
    return got, (log.read_text() if log.exists() else "")


def land_env(work: pathlib.Path, tmp_path: pathlib.Path, mode: str,
             **env_extra: str) -> tuple[dict[str, str], pathlib.Path]:
    """The environment `land` runs `--land` under, and its call log's path."""
    import os

    bindir, log = recbin(tmp_path)
    #: 818: a land under test never inherits the outer land's rerun ask
    #: (`TEST_SHARDS_LOAD_RERUN=3` is set by the gate that runs this suite)
    env = {k: v for k, v in os.environ.items()
           if k not in ("UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC", "TEST_SHARDS_LOAD_RERUN")}
    env["PUSH_HOLD_DIR"] = str(work.parent / "hold")
    env["PUSH_BOX"] = "boxA"
    env["PUSH_GATE_REPO"] = str(work)
    env["PUSH_RECEIPT_MODE"] = str(classifier(tmp_path, mode))
    env["PATH"] = str(bindir) + ":" + env.get("PATH", "")
    env["PYTHONPATH"] = ""
    #: 661b (E): PINNED to an archive that is not there, so an arm's call list
    #: does not depend on whether THIS box holds the replay recordings (gx10-1
    #: does); the arms about that pass their own.
    env["LAND_REPLAY_ARCHIVE"] = str(tmp_path / "no-replay-archive")
    env.update(env_extra)
    return env, log


def make_calls(calls: str) -> list[str]:
    return [ln[len("make "):].strip() for ln in calls.splitlines()
            if ln.startswith("make ")]


def git_calls(calls: str) -> list[str]:
    return [ln[len("git "):].strip() for ln in calls.splitlines()
            if ln.startswith("git ")]


# ------------------------------------------------- the LIGHT route itself


def test_312_A_LIGHT_DIFF_IS_LINT_TEST_PUSH_AND_NOTHING_ELSE(work, tmp_path, gate_iso):
    """**THE CALL LIST IS THE ASSERTION** (the brief names it in the DONE).

    Every piece of ceremony the brief drops is planted LIVE before the run --
    a hold record that is live by its own due time, and no `.precheck` marker
    at all -- so a route that still read either would refuse here. Reading the
    source would prove none of that: `bash -n` checks the grammar and not the
    argv, which is this file's own header.
    """
    #: **THE TREE RESOLVES TO ITSELF, PLANTED BEFORE THE SPAN** (the 312
    #: follow-up): `--land` now asserts its four packages import from inside
    #: the tree it is about to push, and the fixture is not a checkout, so the
    #: probe is stubbed the way the union route's arms stub it. Before the
    #: span, because the assertion below reads the tree id of the span's own
    #: commit and a later commit would move it.
    land_probe(work, four_inside(work))
    #: A LIVE hold record, which the FULL routes refuse at 14.
    gate(work, "--hold-from", f"deadbeef FULL {gate_iso(600)} gx10-1: Tier A")
    assert hold_file(work).is_file(), "the fixture did not plant a hold"
    assert not (work / ".precheck").exists(), "the fixture planted a marker"

    tree = commit_code(work, "a LIGHT change")
    head = git(work, "rev-parse", "HEAD")

    got, calls = land(work, tmp_path, "LIGHT")

    assert got.returncode == 0, got.stdout + got.stderr
    #: ONE: the two gates, in order, and no third target.
    assert make_calls(calls) == ["lint", "test"], calls
    #: TWO: exactly one push, and it is the landing.
    pushes = [c for c in git_calls(calls) if c.startswith("push")]
    assert len(pushes) == 1, pushes
    assert "HEAD:main" in pushes[0], pushes
    #: THREE: **337 CHANGED THIS CLAUSE AND ONLY THIS CLAUSE.** The namespace
    #: is now READ once, at the push boundary, because a CODE land that cannot
    #: see a peer's live receipt voids it (332, 2026-10-30, twelve minutes of
    #: gx10-1's gates). It is still never WRITTEN: this route takes no ref,
    #: releases none and sweeps none, so a reader on the other box sees exactly
    #: what it saw before. The read is `ls-remote` through the namespace's own
    #: owner and nothing is fetched from it -- a reader handed no object cannot
    #: resolve one, which is the structural half of "there is no ancestry test".
    #: THE OWNER IS A SEPARATE PROCESS, so its call reads `-C <repo> ls-remote
    #: ...` and a `startswith` would see none of it -- and "push" is a
    #: SUBSTRING OF `refs/push-take`, so a write is told from a read by the
    #: REFSPEC and never by the word.
    take = [c for c in git_calls(calls) if "refs/push-take" in c]
    assert [c for c in take if "ls-remote" in c], calls
    assert not [c for c in take
                if "--delete" in c or ":refs/push-take" in c], calls
    assert not [c for c in take if "fetch" in c], calls
    #: FOUR: it landed, read from the remote and not from the script's word.
    assert git(work, "ls-remote", "origin", "refs/heads/main").split()[0] == head
    assert take_refs(work) == [], take_refs(work)
    assert tree in got.stdout


def test_312_A_LIGHT_LAND_CALLS_NEITHER_RECEIPT_SCRIPT(work, tmp_path):
    """The brief: it "never calls `tools/window_receipt.sh` or
    `tools/four_gates.sh`". Driven with both of them EXECUTABLE in the fixture
    tree and recording, so a call would leave a line."""
    land_probe(work, four_inside(work))
    marker = tmp_path / "receipt-scripts-called"
    for name in ("window_receipt.sh", "four_gates.sh"):
        p = work / "tools" / name
        p.write_text("#!/bin/sh" + NL + f'echo {name} >> {marker}' + NL)
        p.chmod(0o755)
    git(work, "add", "tools")
    git(work, "commit", "-q", "-m", "the two receipt scripts, recording")

    got, _ = land(work, tmp_path, "LIGHT")

    assert got.returncode == 0, got.stdout + got.stderr
    assert not marker.exists(), marker.read_text()


def test_312_A_FULL_DIFF_IS_NOT_PUSHED_AND_IS_SENT_TO_THE_RECEIPT(work, tmp_path):
    """**FULL IS UNCHANGED, WHICH MEANS `--land` DOES NOT PUSH IT.** It stops
    with its own exit code and prints the arm, because a route that quietly
    took the cheap path on a FULL span would be the 2026-10-15 evening again.
    """
    commit_code(work, "shared infrastructure, say")
    before = git(work, "ls-remote", "origin", "refs/heads/main")

    got, calls = land(work, tmp_path, "FULL")

    assert got.returncode == 17, got.stdout
    assert make_calls(calls) == [], calls
    assert not [c for c in git_calls(calls) if c.startswith("push")], calls
    assert git(work, "ls-remote", "origin", "refs/heads/main") == before
    for named in ("arm_watcher.sh", "window_receipt.sh", "make precheck"):
        assert named in got.stdout, (named, got.stdout)


def test_312_THE_MODE_IS_THE_CLASSIFIERS_AND_NEVER_AN_ARGUMENT():
    """One owner for the question, and no way to answer it on the command line.

    `--land` must not grow a `--light`: the whole of `receipt_mode.py`'s
    docstring is the argument against it. The override names the TOOL, the way
    `$ARM_WATCHER_PUSH_GATE` names this one.
    """
    src = SCRIPT.read_text()
    assert "tools/receipt_mode.py" in src
    assert "PUSH_RECEIPT_MODE" in src
    #: THE SUBJECT IS THE CODE: the comment above `do_land` argues against the
    #: flag by naming it, and a grep that counted that would be reading the
    #: argument as the thing it argues against.
    code = NL.join(ln for ln in src.splitlines()
                   if not ln.lstrip().startswith(("#:", "#")))
    for forbidden in ("--light", "--full", "--mode"):
        assert forbidden not in code, (
            forbidden, [ln for ln in code.splitlines() if forbidden in ln])


# ------------------- (a) a ref's liveness is its DUE TIME, never its prefix


def test_312a_A_LIVE_WINDOW_REF_STILL_HOLDS(work, gate_now):
    """The half that was always right and must not be lost in the repair."""
    ref = window_ref(work, "boxB", gate_now() + 600)
    commit_docs(work, "mine")
    got = gate(work, "--push-docs")
    assert got.returncode == 14, got.stdout
    assert ref in got.stdout
    assert take_refs(work) == [ref], "a live hold must survive the reader"


def test_312a_A_SPENT_DONE_REF_IS_NOT_A_HOLD_AND_THE_WAITER_DELETES_IT(
        work, gate_now):
    """**STALLS 1 AND 2, THE PAIR, 2026-10-30.** A spent
    `receipt-done-gx10-1-*` refused gx10-2's live push while its holder had
    already said IN WRITING that it was not pushing; the mirror refused
    gx10-1 the same night. Both were released by hand after a message.

    A finished receipt cannot be retaken for nothing either -- there is
    nothing left to take -- so it is not a hold, and the reader sweeps it the
    way it sweeps any other ref that holds nothing.

    **345 PUT THE DUE TIME BACK INTO THAT SENTENCE, and the due here is now in
    the PAST.** 312 was right that a finished receipt costs nothing to retake
    and wrong about the gap between a receipt's done and its push: inside that
    gap the receipt is worth the 58 to 95 minutes it took, and at 02:05:33Z on
    2026-10-31 a docs push walked through 340's done-ref 32 seconds into it and
    voided 94 of them. So the sweep this arm pins is the one for a green past
    its own due -- which is the state BOTH of those stalls were actually in,
    since each holder had said in writing it was not pushing.
    """
    ref = done_window_ref(work, "boxB", gate_now() - 60)
    commit_docs(work, "mine")

    got = gate(work, "--push-docs")

    assert got.returncode == 0, got.stdout
    assert ref not in take_refs(work), "the spent ref was not swept"
    assert "SPENT" in got.stdout, got.stdout


def test_312a_GREEN_AGAINST_GREEN_IS_A_BOUNDED_WAIT_AND_A_MESSAGE(work, gate_now):
    """**STALL 3, AND 345 ANSWERS IT THE WAY 337 ALREADY ANSWERED IT FOR THE
    LAND.** Both boxes finish at once and each done-ref read to the pre-312
    gate as a live hold, so neither pushed in the order its own ref implied.

    312 removed the state: a spent ref holds nothing, so there is no pair to
    tiebreak. That cannot stand beside 02:05:33Z -- the ref that holds nothing
    is the ref whose 94 minutes got voided -- so the hold is back, and what
    keeps stall 3 from coming back with it is that the wait is BOUNDED and
    NAMES ITS REMEDY: nine minutes (the ceiling of one blocking command), then
    exit 19 with the ref, its due time and the negotiated tiebreak, "the push
    that unblocks the most held work goes first". A deadlock is a wait with no
    end and no sentence; this has both.

    MY OWN green is still swapped and never waited on, or a receipted push
    would yield to itself for ever -- so the two refs here are told apart, and
    that is the whole of the narrow exemption.
    """
    mine = done_window_ref(work, "boxA", gate_now() + 300)
    theirs = done_window_ref(work, "boxB", gate_now() + 300)
    tree = commit_code(work, "mine")
    before = origin_tip(work)

    got = publish345(work, "--push", tree)

    assert got.returncode == 19, got.stdout
    assert "MINE, and THIS route is the publish it was taken" in got.stdout, got.stdout
    assert theirs in got.stdout, got.stdout
    #: ASSERTED IN THE TWO HALVES THE GATE PRINTS. The sentence wraps across
    #: two `say` lines, so a one-line substring is a pattern nothing emits --
    #: and it fails for a reason that has nothing to do with the tiebreak.
    assert "the tiebreak is a MESSAGE between the boxes" in got.stdout, got.stdout
    assert "held work goes first" in got.stdout, got.stdout
    #: AND NEITHER REF WAS SPENT ON THE REFUSAL: mine is still mine to publish
    #: and theirs is still theirs, so the message has two subjects that exist.
    assert origin_tip(work) == before
    assert sorted(take_refs(work)) == sorted([mine, theirs]), take_refs(work)


def test_312a_A_WINDOW_INSIDE_ITS_DUE_PLUS_FIFTEEN_STILL_HOLDS(work, gate_now):
    """The grace is the inter-box rule's own number -- "until done or T plus
    15 minutes, whichever first" -- and it is now the SAME number on the ref
    and on the local record, so the two carriers of one window cannot
    disagree about when it ends."""
    ref = window_ref(work, "boxB", gate_now() - 60)
    commit_docs(work, "mine")
    got = gate(work, "--push-docs")
    assert got.returncode == 14, got.stdout
    assert ref in got.stdout


def test_312a_A_WINDOW_PAST_ITS_DUE_PLUS_FIFTEEN_IS_NOT_A_HOLD(work, gate_now):
    ref = window_ref(work, "boxB", gate_now() - 1200)
    commit_docs(work, "mine")
    got = gate(work, "--push-docs")
    assert got.returncode == 0, got.stdout
    assert ref not in take_refs(work), "the dead window was not swept"


def test_312a_A_BARE_PUSH_LOCK_IS_LEFT_EXACTLY_AS_IT_WAS(work, gate_now):
    """**STALL 4 IS THE ONE NOT TO "FIX".** A bare
    `refs/push-take/<box>-<expiry>` looked stale twice on 2026-10-30 and was
    legitimately held both times; the discriminator was the PROCESS, not
    origin's head. It worked, so its rule is unchanged: live until its own
    expiry, with NO grace added, and no `SPENT` state exists for it.
    """
    live = f"refs/push-take/boxB-{gate_now() + 600}"
    git(work, "push", "-q", "origin", f"HEAD:{live}")
    commit_docs(work, "mine")
    got = gate(work, "--push-docs")
    assert got.returncode == 14, got.stdout
    assert "has TAKEN origin" in got.stdout, got.stdout

    #: AND NO GRACE: one second past its own expiry it holds nothing. A push
    #: lock that inherited the window's 900 s would hold origin for a push
    #: that finished a quarter of an hour ago.
    git(work, "push", "-q", "origin", "--delete", live)
    git(work, "push", "-q", "origin",
        f"HEAD:refs/push-take/boxB-{gate_now() - 5}")
    assert gate(work, "--push-docs").returncode == 0


# --------------------- (b) the LOCAL record is void when its window is over


def test_312b_A_RECORD_WHOSE_WINDOW_HAS_LANDED_REFUSES_NOTHING(work, gate_iso, gate_now):
    """**STALL 7, AND IT IS THE ONE OUTSIDE THE NAMESPACE.** The local
    `push-hold` record refused this box's own push after the window it
    described had LANDED and its ref was gone from origin -- a fourth copy of
    the same state, per box, by hand, with nothing deriving it from anything.
    A fix touching only `refs/push-take/` leaves it standing.

    So the record now NAMES the window it is about, and a record whose window
    is no longer live at origin refuses nothing and says why.
    """
    ref = f"refs/push-take/receipt-boxB-{gate_now() + 600}"
    gate(work, "--hold-from",
         f"deadbeef FULL {gate_iso(600)} {ref} gx10-1: Tier A, the store")
    #: While the window IS at origin, the record holds -- the half that must
    #: not be lost.
    git(work, "push", "-q", "origin", f"HEAD:{ref}")
    commit_docs(work, "mine")
    assert gate(work, "--push-docs").returncode == 14

    #: Now the window lands and its ref goes, exactly as tonight's did.
    git(work, "push", "-q", "origin", "--delete", ref)

    got = gate(work, "--push-docs")
    assert got.returncode == 0, got.stdout
    assert "window it describes" in got.stdout, got.stdout
    assert not hold_file(work).exists(), "a void record must not be left to re-refuse"


def test_312b_A_RECORD_NAMING_THIS_BOXS_OWN_WINDOW_NEVER_REFUSES_THIS_BOX(
        work, gate_iso, gate_now):
    """"A box's own record cannot refuse its own push." The record exists to
    carry what the OTHER box announced; one naming this box's own window is a
    copy of state this box already owns, and it is not allowed to outrank it.
    """
    ref = f"refs/push-take/receipt-boxA-{gate_now() + 600}"
    git(work, "push", "-q", "origin", f"HEAD:{ref}")
    gate(work, "--hold-from", f"deadbeef FULL {gate_iso(600)} {ref} boxA: itself")
    tree = commit_code(work, "mine")

    got = gate(work, "--push", tree)
    assert "its own window" in got.stdout, got.stdout
    #: The REF still refuses it -- that is `assert_no_take`'s job and 240
    #: step 2's rule ("a receipt's done cannot be forgotten by its own
    #: author"). What must not happen is the RECORD refusing as well, which
    #: is a second refusal over one fact.
    assert "the other box announced a receipt" not in got.stdout, got.stdout


def test_312b_A_PRE_312_RECORD_WITH_NO_WINDOW_FIELD_STILL_READS(work, gate_iso):
    """The field is OPTIONAL and its absence is printed rather than empty, for
    the reason 251's owns list is: a protocol that REFUSED the old form would
    turn a missing courtesy into a box unable to record what it was just told.
    An owns list is free text and could start with anything, so the field is
    recognised by its `refs/push-take/` prefix and never by position alone.
    """
    gate(work, "--hold-from", f"deadbeef FULL {gate_iso(600)} gx10-1: Tier A, the store")
    shown = gate(work, "--hold-show")
    assert shown.returncode == 14, shown.stdout
    assert "gx10-1: Tier A, the store" in shown.stdout, shown.stdout
    assert "NO WINDOW NAMED" in shown.stdout, shown.stdout


# ------------------------- (d) one tool owns the namespace; no shell glob


def test_312d_NO_SHELL_GLOB_READS_THE_REF_NAMESPACE():
    """**THE THING UNDERNEATH ALL SEVEN IS THAT THE REF SET IS THE ONLY SHARED
    STATE THE TWO BOXES HAVE**, and three files were each parsing it by hand
    with their own case arms and their own glob order. One tool enumerates the
    three forms; every other file asks it.
    """
    import re

    owner = REPO / "tools" / "push_take.py"
    assert owner.is_file(), "tools/push_take.py is the declared owner and is absent"
    for path in (SCRIPT, REPO / "tools" / "arm_watcher.sh"):
        src = path.read_text()
        #: **THE SUBJECT IS THE CODE, NOT THE PROSE ABOUT IT** -- both files
        #: quote the old glob in comments explaining why it went, and a grep
        #: wider than its subject counts a pool and calls it a population.
        code = NL.join(ln for ln in src.splitlines()
                       if not ln.lstrip().startswith(("#:", "#")))
        assert not re.search(r"ls-remote[^\n]*push-take", code), (
            path, [ln for ln in code.splitlines() if "ls-remote" in ln])
        assert "push_take.py" in code, f"{path} does not ask the owner"


@pytest.mark.parametrize("red,code", [("lint", 7), ("test", 10)])
def test_312_A_RED_GATE_ON_THE_LIGHT_LAND_DOES_NOT_PUSH(work, tmp_path, red, code):
    """**THE GATE IS THE WHOLE ROUTE, SO A GREEN THAT IS NOT ONE MUST NOT
    LAND.** `--land` drops every ceremony around the push; what it does NOT
    drop is lint and test, and the only thing standing between a red suite and
    origin is that each gate's exit is read on the line after its own call
    rather than through a pipe. This repo has two measured landings where a
    `gate | grep && act` tested the grep.

    The codes are the ones those two remedies already have -- 7 for lint red,
    10 for a red test gate -- because a new number for an old remedy is how
    `--push-docs-union`'s 7 and 209's first hold refusal collided.
    """
    import os

    bindir = tmp_path / "redbin"
    bindir.mkdir()
    (bindir / "make").write_text(
        "#!/bin/sh" + NL
        + f'[ "$1" = {red} ] && exit 3' + NL
        + "exit 0" + NL)
    (bindir / "make").chmod(0o755)

    land_probe(work, four_inside(work))
    commit_code(work, "a LIGHT change over a red suite")
    before = git(work, "ls-remote", "origin", "refs/heads/main")

    env = {k: v for k, v in os.environ.items()
           if k not in ("UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC")}
    env.update({
        "PUSH_HOLD_DIR": str(work.parent / "hold"),
        "PUSH_BOX": "boxA",
        "PUSH_GATE_REPO": str(work),
        "PUSH_RECEIPT_MODE": str(classifier(tmp_path, "LIGHT")),
        "PATH": str(bindir) + ":" + os.environ.get("PATH", ""),
        "PYTHONPATH": "",
    })
    got = subprocess.run(["bash", str(SCRIPT), "--land"],
                         capture_output=True, text=True, cwd=work, env=env)

    assert got.returncode == code, got.stdout
    assert f"make {red} is RED" in got.stdout, got.stdout
    assert git(work, "ls-remote", "origin", "refs/heads/main") == before


# ===========================================================================
# 312 FOLLOW-UP (2026-10-30): THE LAND'S OWN IMPORT SITE, AND THE USAGE
# STRINGS AS A THIRD UNCHECKED COPY
# ===========================================================================
#
# **THREE DEFECTS 312 INTRODUCED OR LEFT, AND THE FIRST IS THE SERIOUS ONE.**
# `do_land` exported `UV_PROJECT_ENVIRONMENT` and `UV_NO_SYNC` and NOT
# `PYTHONPATH`, so a bare `--land` from a worktree ran `make test` against the
# LIVE TREE: measured on 317 the morning of 2026-10-30, 12 collection errors
# on imports that exist only in the worktree. **The loud failure is not the
# danger.** The danger is a span whose imports resolve in BOTH trees, which
# goes green about the wrong tree and pushes -- `union_lint`'s own paragraph,
# one route along, and gates191's 23 failures over again.
#
# `four_gates.sh` states the principle at its import-site check: it ASSERTS
# AND DOES NOT REPAIR, because "the repair belongs in the caller that chose
# the worktree". `--land` IS that caller -- it chose the tree and it invokes
# `make test` itself, with no other caller between -- so it does BOTH: it
# exports the four src dirs and it refuses, before its first gate, unless all
# four packages resolve inside the tree it is about to push.
#
# **AND THE ARMS BELOW DRIVE THE BEHAVIOUR, NOT THE VARIABLE.** "The export is
# present" is a claim about the script; "it refuses to test the wrong tree" is
# a claim about the route, and only the second is the guard. Every arm here
# fails on the pre-fix script: the two refusals land and push, and the guards
# line names two of three.


def land_probe(w: pathlib.Path, lines: list[str]) -> None:
    """The land's import probe, chosen by the arm: `.venv/bin/python` printing `lines`.

    Same mechanism as the union route's arms above (`probe_printing` /
    `four_inside`), and deliberately the same: the two routes must reach ONE
    implementation of this check, so one stub drives both. What the probe
    PRINTS is the only quantity the shapes differ in.

    The `.gitignore` is COMMITTED, and before the span under test: the stub
    holds a FILE, `do_land` opens with `assert_clean`, and an untracked
    `.venv/bin/python` would refuse the route several lines above the check
    this is about -- the wrong refusal, which is `lint_target`'s own lesson.
    """
    (w / ".gitignore").write_text(".venv/" + NL + ".union-test.log" + NL)
    git(w, "add", ".gitignore")
    git(w, "commit", "-q", "-m", "the stub venv is not part of the tree")
    probe_printing(w, lines)


def guards_named(stdout: str) -> dict[str, str]:
    """The `guards` line parsed back into the SET OF VARIABLES IT CLAIMS.

    Defect 3 is why this is a parse and not a substring: a guards line naming
    two of three reads as "the environment is handled", which is a statement
    about the enforcement that is not itself enforced -- and it is how defect 1
    stayed invisible through a landing. The arm compares this set against the
    environment `make` actually received, so the line cannot under-report
    (defect 1's cover) or over-report (a line that claims a guard nothing set).
    """
    for line in stdout.splitlines():
        if not line.startswith("guards"):
            continue
        out: dict[str, str] = {}
        for tok in line.split()[1:]:
            if tok.startswith("("):
                break
            if "=" in tok:
                k, v = tok.split("=", 1)
                out[k] = v
        return out
    return {}


def land_watching_make(work: pathlib.Path, tmp_path: pathlib.Path,
                       mode: str = "LIGHT"
                       ) -> tuple[subprocess.CompletedProcess, pathlib.Path, str]:
    """`--land` with a `make` that WRITES ITS OWN ENVIRONMENT, one file per target.

    `recbin`'s `make` records its argv, which answers "which gates ran" and
    cannot answer "what environment did they get" -- the question defect 1 is
    about. This one answers both.
    """
    import os

    bindir = tmp_path / "envbin"
    bindir.mkdir()
    log = tmp_path / "envcalls.log"
    envdir = tmp_path / "makeenv"
    envdir.mkdir()
    real_git = shutil.which("git")
    assert real_git, "no git on PATH"
    (bindir / "git").write_text(
        "#!/bin/sh" + NL
        + 'printf "git %s' + chr(92) + 'n" "$*" >> ' + str(log) + NL
        + "exec " + real_git + ' "$@"' + NL)
    (bindir / "make").write_text(
        "#!/bin/sh" + NL
        + 'printf "make %s' + chr(92) + 'n" "$*" >> ' + str(log) + NL
        + "env > " + str(envdir) + '/"$1".env' + NL
        + "exit 0" + NL)
    for name in ("git", "make"):
        (bindir / name).chmod(0o755)
    env = {k: v for k, v in os.environ.items()
           if k not in ("UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC")}
    env.update({
        "PUSH_HOLD_DIR": str(work.parent / "hold"),
        "PUSH_BOX": "boxA",
        "PUSH_GATE_REPO": str(work),
        "PUSH_RECEIPT_MODE": str(classifier(tmp_path, mode)),
        "PATH": str(bindir) + ":" + os.environ.get("PATH", ""),
        "PYTHONPATH": "",
    })
    got = subprocess.run(["bash", str(SCRIPT), "--land"], capture_output=True,
                         text=True, cwd=work, env=env)
    return got, envdir, (log.read_text() if log.exists() else "")


def make_env(envdir: pathlib.Path, target: str) -> dict[str, str]:
    f = envdir / f"{target}.env"
    assert f.is_file(), f"`make {target}` never ran, so its environment is unread"
    return dict(ln.split("=", 1) for ln in f.read_text().splitlines() if "=" in ln)


def four_src_dirs(w: pathlib.Path) -> str:
    """The form `tools/nightly_receipt.sh` exports, in its order. FOUR AND NOT
    THREE: a brief on 2026-10-02 named three and `mind` resolved to the live
    tree."""
    return ":".join(f"{w}/{pkg}/src"
                    for pkg in ("brain", "perception", "mind", "body"))


def test_312f_A_LIGHT_LAND_ASSERTS_ITS_FOUR_PACKAGES_RESOLVE_INSIDE_THE_TREE(
        work, tmp_path):
    """THE PASS SHAPE, WITH ITS DENOMINATOR PRINTED -- four lines and the count.

    The count line is the arm's subject and not decoration: `grep -qv` over the
    probe's output passes when FEWER LINES ARE PRINTED THAN THERE ARE PACKAGES,
    which is the shape the arm below this one drives.
    """
    land_probe(work, four_inside(work))
    commit_code(work, "a LIGHT change in a tree that resolves to itself")

    got, calls = land(work, tmp_path, "LIGHT")

    assert got.returncode == 0, got.stdout + got.stderr
    assert "land imports: 4 of 4 resolved inside the tree, 4 expected" in got.stdout, \
        got.stdout
    lines = [ln for ln in got.stdout.splitlines() if "LAND-IMPORTS " in ln]
    assert len(lines) == 4, (lines, got.stdout)
    assert make_calls(calls) == ["lint", "test"], calls


def test_312f_A_LAND_WHOSE_PACKAGE_RESOLVES_ELSEWHERE_REFUSES_BEFORE_ANY_GATE(
        work, tmp_path):
    """**THE DEFECT, DRIVEN: three inside, `mind` from the live venv's editable
    `.pth`.** This is 317's 12 collection errors in one line of probe output,
    and the reading that matters is not the exit code: NOTHING RAN and NOTHING
    LANDED. On the pre-fix script this arm fails by pushing.

    **THE PACKAGE IN THE WRONG TREE IS ONE THAT EXISTS IN BOTH, deliberately**
    (gx10-1's reading at 324, whose receipt asserts `__file__` for four EDITED
    modules beside its new one). A module that exists ONLY in the worktree
    fails LOUDLY in the live tree -- an ImportError nobody can mistake -- and
    an arm built on one would pass for the wrong reason. An EDIT to a module
    both trees carry resolves in either and goes QUIETLY GREEN about the wrong
    source, which is the failure this check exists for; so the probe's bad line
    names `mind/src/mind/__init__.py` under another root, the same path this
    tree carries, and the only thing wrong with it is where it resolved.
    """
    lines = four_inside(work)
    lines[2] = "mind /home/other/repos/Hexapod/mind/src/mind/__init__.py"
    land_probe(work, lines)
    commit_code(work, "a LIGHT change whose test would have run elsewhere")
    before = git(work, "ls-remote", "origin", "refs/heads/main")

    got, calls = land(work, tmp_path, "LIGHT")

    assert got.returncode == 18, got.stdout + got.stderr
    assert "land imports: 3 of 4 resolved inside the tree, 4 expected" in got.stdout, \
        got.stdout
    assert "did not all resolve inside the tree" in got.stdout, got.stdout
    #: NOT A GATE RAN: the refusal is BEFORE the first one, as four_gates'
    #: "REFUSING BEFORE GATE 1" is, because a green from the wrong tree is
    #: worse than no green at all.
    assert make_calls(calls) == [], calls
    assert not [c for c in git_calls(calls) if c.startswith("push")], calls
    assert git(work, "ls-remote", "origin", "refs/heads/main") == before


def test_312f_TWO_OF_FOUR_BOTH_INSIDE_REFUSES_THE_LAND_TOO(work, tmp_path):
    """THE DENOMINATOR'S OWN SHAPE, on the new caller: two lines, both inside,
    nothing outside to object to -- and two packages never reported on at all.
    A check that cannot say how much it looked at is this repo's seven-instrument
    fault, and being a small check is not an exemption."""
    land_probe(work, four_inside(work)[:2])
    commit_code(work, "a LIGHT change over a probe that answered twice")
    before = git(work, "ls-remote", "origin", "refs/heads/main")

    got, calls = land(work, tmp_path, "LIGHT")

    assert got.returncode == 18, got.stdout + got.stderr
    assert "land imports: 2 of 2 resolved inside the tree, 4 expected" in got.stdout, \
        got.stdout
    assert "2 inside, 2 examined, 4 expected" in got.stdout, got.stdout
    assert make_calls(calls) == [], calls
    assert git(work, "ls-remote", "origin", "refs/heads/main") == before


def test_312f_THE_GUARDS_LINE_IS_THE_SET_THE_GATES_ACTUALLY_GET(work, tmp_path):
    """**DEFECT 3, AND IT IS NOT COSMETIC.** `do_land` printed "guards
    UV_PROJECT_ENVIRONMENT=... UV_NO_SYNC=1", which reads as "the environment
    is handled" while the one guard that decides WHICH TREE IS TESTED was
    missing. A statement about enforcement that is not itself enforced is how
    defect 1 survived a landing.

    So the line is compared, name by name and value by value, against the
    environment `make` really received -- which catches under-reporting (the
    defect) and over-reporting (a line claiming a guard nothing set) with one
    reading. A corrected hand-written string would be a fourth unchecked copy.
    """
    land_probe(work, four_inside(work))
    commit_code(work, "a LIGHT change whose guards are read from make")

    got, envdir, calls = land_watching_make(work, tmp_path)

    assert got.returncode == 0, got.stdout + got.stderr
    named = guards_named(got.stdout)
    assert set(named) == {"UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC", "PYTHONPATH"}, (
        "the guards line does not name the set it exports", named, got.stdout)
    assert named["PYTHONPATH"] == four_src_dirs(work), (named, four_src_dirs(work))
    #: BOTH GATES, because a path that reached `lint` and not `test` is the
    #: defect with one gate's worth of cover.
    for target in ("lint", "test"):
        seen = make_env(envdir, target)
        for k, v in named.items():
            assert seen.get(k) == v, (target, k, v, seen.get(k))


def test_312f_THE_IMPORT_SITE_PROBE_HAS_ONE_IMPLEMENTATION_AND_TWO_CALLERS():
    """**TWO IMPLEMENTATIONS OF ONE CHECK IS THE THING THIS FOLLOW-UP IS
    ABOUT.** The union route had the probe; `--land` needed it; the wrong
    repair is a second copy that drifts. One function, two call sites, each
    with its own declared exit code because the two refusals are branched on
    by the other box's agents.
    """
    src = SCRIPT.read_text()
    assert src.count("import brain, perception, mind, body") == 1, (
        "a second import-site probe was written instead of calling the one",
        [i for i, ln in enumerate(src.splitlines(), 1)
         if "import brain, perception, mind, body" in ln])
    code = [ln for ln in src.splitlines() if not ln.lstrip().startswith("#")]
    callers = [ln for ln in code if "imports_resolve_inside" in ln]
    assert len(callers) == 3, (
        "the definition and its two callers -- a fourth line is a third route "
        "nobody declared, and two means a caller lost its check", callers)
    assert any("union" in ln for ln in callers), callers
    assert any("land" in ln for ln in callers), callers


# ------------- defect 2: the usage string, driven through the parser it documents


def usage_specs(verb: str) -> list[str]:
    """EVERY spelling of `verb`'s spec in the script: header, refusal, route list.

    All three are copies of one fact and the arms assert they agree, because
    the defect was exactly one of them being read by two agents: a usage string
    with no test is a third unchecked copy, which was 312's whole argument.
    """
    import re

    found = re.findall(re.escape(verb) + r' \\?"(<tree>[^"\\]*)\\?"',
                       SCRIPT.read_text())
    assert found, f"no usage spec for {verb} in the script at all"
    return found


def usage_fields(spec: str) -> list[str]:
    """The spec's fields, in order, with nothing unaccounted for."""
    import re

    fields = re.findall(r"\[?<[^>]+>(?:\.\.\.)?\]?", spec)
    assert " ".join(fields) == spec, (
        "the spec has text these arms did not recognise as a field", spec, fields)
    return fields


def fill_usage(spec: str, values: dict[str, str]) -> str:
    """The usage's OWN shape, with a real value per field.

    This is the whole point: the call under test is composed the way the two
    agents composed theirs on 2026-10-30 -- from the usage line -- so the
    string cannot drift from what the parser accepts without reddening here.
    """
    out = []
    for field in usage_fields(spec):
        assert field in values, (
            "the usage names a field this arm cannot drive; add it with a value, "
            "which is what pinning the string means", field, spec)
        out.append(values[field])
    return " ".join(out)


OWNS_FIXTURE = "boxB: Tier A, the store"


def test_312f_THE_HOLD_LINE_USAGE_IS_DRIVEN_FROM_ITS_OWN_SHAPE(work, gate_iso, gate_now):
    """**TWO AGENTS COMPOSED A CALL FROM THIS LINE AND WROTE AN UNCHECKABLE
    HOLD RECORD.** The parser sniffs a window ref out of the owns position by
    its `refs/push-take/` prefix; the usage named only `[<owns>...]`, so the
    composed call carried no ref -- the defect 312 existed to remove,
    reintroduced through a help string.
    """
    specs = usage_specs("--hold-line")
    assert len(set(specs)) == 1, ("the spellings of one usage disagree", specs)
    fields = usage_fields(specs[0])
    assert "[<window ref>]" in fields, (
        "the usage omits the window-ref field the parser accepts", specs[0])
    assert fields.index("[<window ref>]") == fields.index("<due ISO>") + 1, fields
    assert fields.index("[<window ref>]") == fields.index("[<owns>...]") - 1, fields

    due = gate_iso(600)
    ref = f"refs/push-take/receipt-boxB-{gate_now() + 600}"
    spec = fill_usage(specs[0], {"<tree>": "deadbeef", "<due ISO>": due,
                                 "[<window ref>]": ref,
                                 "[<owns>...]": OWNS_FIXTURE})

    got = gate(work, "--hold-line", spec)

    assert got.returncode == 0, got.stdout
    #: THE REF SURVIVES INTO THE RECORD COMMAND and the owns list is intact
    #: beside it -- a ref parsed as the first word of the owns list is 251's
    #: fault one field along, and it reads as a hold with an unknown owner.
    assert f'"deadbeef <LIGHT|FULL> {due} {ref} {OWNS_FIXTURE}"' in got.stdout, got.stdout
    assert OWNS_FIXTURE in got.stdout, got.stdout


def test_312f_THE_HOLD_FROM_USAGE_IS_DRIVEN_FROM_ITS_OWN_SHAPE(work, gate_iso, gate_now):
    """The other half of the same defect, and the one that writes the record.

    Driven through `--hold-show`, so the assertion is the RECORD AS A READER
    GETS IT: the window named, and the owns list beside it rather than eaten by
    the ref.
    """
    specs = usage_specs("--hold-from")
    assert len(set(specs)) == 1, ("the spellings of one usage disagree", specs)
    fields = usage_fields(specs[0])
    assert "[<window ref>]" in fields, (
        "the usage omits the window-ref field the parser accepts", specs[0])
    assert fields.index("[<window ref>]") == fields.index("<due ISO>") + 1, fields
    assert fields.index("[<window ref>]") == fields.index("[<owns>...]") - 1, fields

    due = gate_iso(600)
    ref = f"refs/push-take/receipt-boxB-{gate_now() + 600}"
    spec = fill_usage(specs[0], {"<tree>": "deadbeef", "<mode>": "FULL",
                                 "<due ISO>": due, "[<window ref>]": ref,
                                 "[<owns>...]": OWNS_FIXTURE})

    recorded = gate(work, "--hold-from", spec)
    assert recorded.returncode == 0, recorded.stdout
    assert ref in recorded.stdout, recorded.stdout

    shown = gate(work, "--hold-show")
    assert shown.returncode == 14, shown.stdout
    assert f"window  {ref}" in shown.stdout, shown.stdout
    assert "NO WINDOW NAMED" not in shown.stdout, shown.stdout
    assert OWNS_FIXTURE in shown.stdout, shown.stdout
    #: AND THE REF IS NOT IN THE OWNS FIELD: the two fields are read apart, not
    #: merely both present somewhere in the output.
    owns = [ln for ln in shown.stdout.splitlines() if ln.strip().startswith("owns ")]
    assert owns and "refs/push-take" not in owns[0], (owns, shown.stdout)


# ============ BRIEF 337: A CODE LAND YIELDS TO A RECEIPT IT WOULD VOID ======
#
# **THE FACT** (`docs/rules/incidents.md`, 2026-10-30 ~18:50Z): 312's LIGHT
# land takes no `refs/push-take/*` window and announces nothing, so it is
# invisible to the other box's live receipt until it has voided it. 332 landed
# while gx10-1 held a live window; that receipt went green (11,445 passed) and
# was correctly discarded by `--prepare`'s incoming verdict 3. Twelve minutes
# of gates, and nothing either box did was wrong. The asymmetry was the wrong
# way round: a DOCS push, retakable for nothing, yields at exit 14, while a
# CODE land -- the one thing that can void a receipt -- did not.
#
# **EVERY ARM BELOW DRIVES THE ROUTE AND NONE OF THEM READS A VARIABLE.** The
# brief's own caution: a test that asserts the yield by checking a flag proves
# nothing about the land. So each state is planted at a real bare remote, the
# land is driven, and the ASSERTION IS WHETHER ORIGIN MOVED -- which is the
# only reading the other box ever takes of this box.
#
# The seams: `PUSH_LAND_POLL_S` and `PUSH_LAND_MARGIN_S`, so the wait and the
# ceiling are reachable in a test. Without them the ceiling arm costs two
# minutes per run and a test nobody runs is the gate that lived in /tmp.


def commit_code_in(w: pathlib.Path, pkg: str, text: str) -> str:
    """A code commit in a NAMED package, so an arm that also moves origin's
    `brain/keep.txt` does not turn a rebase into a conflict and measure that."""
    (w / pkg / "keep.txt").write_text(text + NL)
    git(w, "add", f"{pkg}/keep.txt")
    git(w, "commit", "-q", "-m", f"code in {pkg}")
    return git(w, "rev-parse", "HEAD^{tree}")


def land337(work: pathlib.Path, tmp_path: pathlib.Path, *,
            make_body: str | None = None, poll: str = "1", margin: str = "1",
            peer: str | None = None,
            **env_extra: str) -> subprocess.CompletedProcess:
    """`--land` with the LIGHT classifier, the two seams, and an optional
    `make` that DOES SOMETHING -- which is how "a peer window appeared and
    cleared mid-gate" and "origin moved under the gates" are driven at all.

    **785: THE INNER LAND DOES ONLY WHAT THESE ARMS ASSERT.** Their subject is
    the boundary (the wait, the push, the ceiling, the refusal's wording), so
    everything before it is made trivial BY THE FIXTURE through the seams the
    script already reads, never by a switch of its own: `make` exits 0 (the
    gates), the import probe is the stub `land_probe` plants, the classifier
    says LIGHT, `$PUSH_ARM_WATCHER` answers an EMPTY timer grid (the 353 arms
    drive the real one), and the room, the temp root and the replay archive
    are the arm's own, so nothing reads or sweeps the box's `/tmp` or
    `~/bench-archive`. Measured on gx10-2 before this: the real timer grid was
    0.54 s of the 0.67 s before the boundary.

    `peer` is the OTHER box's move, run by `sh -c` once, right AFTER this
    land's FIRST boundary read (`peer_after_first_read`). It replaced a fixed
    `sleep 2`: on a loaded box the land reached its boundary after the peer
    had already moved, and a ceiling arm then waited on the RENEWED window's
    25-minute ceiling into the 90 s limit (three receipts, 2026-12-04).
    """
    import os

    bindir = tmp_path / f"bin337_{next(_DRIVE)}"
    bindir.mkdir()
    (bindir / "make").write_text(make_body or ("#!/bin/sh" + NL + "exit 0" + NL))
    (bindir / "make").chmod(0o755)
    (bindir / "empty_timer_grid.sh").write_text("#!/bin/sh" + NL + "exit 0" + NL)
    (bindir / "empty_timer_grid.sh").chmod(0o755)
    roots = bindir / "tmp-roots"
    roots.mkdir()
    env = {k: v for k, v in os.environ.items()
           if k not in ("UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC")}
    env.update({
        "PUSH_HOLD_DIR": str(work.parent / "hold"),
        "PUSH_BOX": "boxA",
        "PUSH_GATE_REPO": str(work),
        "PUSH_RECEIPT_MODE": str(classifier(tmp_path, "LIGHT")),
        "PATH": str(bindir) + ":" + env.get("PATH", ""),
        "PYTHONPATH": "",
        "PUSH_LAND_POLL_S": poll,
        "PUSH_LAND_MARGIN_S": margin,
        "PUSH_ARM_WATCHER": str(bindir / "empty_timer_grid.sh"),
        "GATE_TMP_ROOTS": str(roots),
        "GATE_ROOM_FREE_BYTES": str(10**15),
        "LAND_REPLAY_ARCHIVE": str(tmp_path / "no-replay-archive"),
    })
    if peer is not None:
        env["PUSH_TAKE_TOOL"] = str(peer_after_first_read(work, bindir, peer))
    env.update(env_extra)
    #: **BOUNDED, AND THE BOUND IS A FINDING RATHER THAN HOUSEKEEPING.** The
    #: first run of these arms hung for three minutes in `land_yield` on an arm
    #: whose span was not what the arm believed (see the docs-span arm below),
    #: and a route that waits correctly is indistinguishable from a suite that
    #: has stopped. Every ceiling driven here is seconds away, so anything past
    #: a minute is a defect in the arm or in the wait.
    return subprocess.run(["bash", str(SCRIPT), "--land"], capture_output=True,
                          text=True, cwd=work, env=env, timeout=90)


def peer_after_first_read(work: pathlib.Path, bindir: pathlib.Path,
                          peer: str) -> pathlib.Path:
    """`$PUSH_TAKE_TOOL` (the seam the 433 arms use): the REAL owner answers
    every call, and after the first `holders` answer -- the land's boundary
    read -- `peer` runs once. Its exit is written to `peer.rc` beside it, which
    `peer_rc` reads, so a peer move that failed cannot pass as one made."""
    tool = bindir / "push_take_then_peer.py"
    tool.write_text(NL.join([
        "import os, subprocess, sys",
        f"rc = subprocess.call([sys.executable, {str(work / 'tools' / 'push_take.py')!r},"
        " *sys.argv[1:]])",
        f"mark = {str(bindir / 'peer.rc')!r}",
        "if sys.argv[1:2] == ['holders'] and not os.path.exists(mark):",
        "    sys.stdout.flush()",
        f"    got = subprocess.call(['sh', '-c', {peer!r}],",
        "                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)",
        "    open(mark, 'w').write(str(got))",
        "sys.exit(rc)",
        ""]))
    return tool


def peer_rc(tmp_path: pathlib.Path) -> list[str]:
    """Every peer move's exit in this arm (one per `land337(peer=...)`)."""
    return [p.read_text() for p in sorted(tmp_path.glob("bin337_*/peer.rc"))]


def peer_git(work: pathlib.Path, *args: str) -> str:
    """A `git -C <work>` command line for `peer`, with the real binary."""
    real_git = shutil.which("git")
    assert real_git
    return f"{real_git} -C {work} " + " ".join(args)


def origin_main(work: pathlib.Path) -> str:
    return git(work, "ls-remote", "origin", "refs/heads/main").split()[0]


# ------------------------------------- the four states, each driven SEPARATELY


def test_337_A_CODE_LAND_REFUSES_AT_THE_CEILING_NAMING_THE_REF_AND_ITS_DUE(
        work, tmp_path, gate_now):
    """**THE REFUSAL NAMES THE REF AND ITS DUE TIME, ALWAYS**, because the
    waiting box can only choose between waiting and asking if the text says
    what is holding and until when. Every hand-release between the two boxes on
    2026-10-30 was possible only because the refusal named its subject.

    **AND REACHING A CEILING TOOK A RENEWAL, WHICH IS A FINDING AND NOT A
    FIXTURE TRICK.** The first version of this arm planted one window and
    expected 19: it got a landing, because a hold that simply EXPIRES ends the
    wait by holding nothing -- the permissive direction, and correct. So the
    ceiling is reachable only by a peer that RENEWS (a re-stamped window, or
    one receipt after another), which is precisely the starvation case the
    brief sends to a message. The window below ends six seconds out, the
    peer takes a second one right after this box's first read, and the
    ceiling of the FIRST is what stops this box -- never extended, or a busy
    peer would hold origin for ever.
    """
    land_probe(work, four_inside(work))
    due = gate_now() - 894
    ref = window_ref(work, "boxB", due)
    commit_code(work, "a LIGHT change that would void that receipt")
    before = origin_main(work)
    renewed = f"refs/push-take/receipt-boxB-{gate_now() + 600}"

    got = land337(work, tmp_path,
                  peer=peer_git(work, "push", "-q", "origin", f"HEAD:{renewed}"))

    assert peer_rc(tmp_path) == ["0"], peer_rc(tmp_path)
    assert got.returncode == 19, got.stdout + got.stderr
    #: THE REF IT STARTED ON IS NAMED WITH ITS DUE TIME...
    assert ref in got.stdout, got.stdout
    import datetime as dt
    iso = dt.datetime.fromtimestamp(due, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert iso in got.stdout, (iso, got.stdout)
    #: ...AND SO IS WHAT IS HOLDING AT THE CEILING, which is what the message
    #: to the other box has to be about -- IN THE REFUSAL ITSELF (785: the
    #: poll lines also name it, so a whole-stdout read passed with the
    #: refusal's own `ref` line removed).
    refusal = got.stdout.split("REFUSING (exit 19)", 1)[-1]
    assert f"ref      {renewed}" in refusal, got.stdout
    renewed_iso = dt.datetime.fromtimestamp(
        int(renewed.rsplit("-", 1)[1]), dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert f"due      {renewed_iso}" in refusal, got.stdout
    #: THE OUTCOME, read from the remote and never from the script's word.
    assert origin_main(work) == before, "it pushed anyway"
    #: AND IT TOOK, ARMED AND ANNOUNCED NOTHING: the only refs at origin are
    #: the two the other box planted.
    assert sorted(take_refs(work)) == sorted([ref, renewed]), take_refs(work)


def test_337_A_LIVE_PEER_WINDOW_MAKES_THE_LAND_WAIT_AND_THEN_PUSH(
        work, tmp_path, gate_now):
    """**THE ACTION AT THE BOUNDARY IS WAIT, NOT ABORT** (gx10-1's correction,
    2026-10-30 21:13Z): a peer receipt going live mid-gate does not invalidate
    this tree, only origin MOVING does, and several of that day's windows ended
    spent with no push at all. The gates are already green here, so the wait
    costs wall clock and nothing else.
    """
    land_probe(work, four_inside(work))
    ref = window_ref(work, "boxB", gate_now() + 600)
    commit_code(work, "mine, behind the other box's window")
    head = git(work, "rev-parse", "HEAD")

    got = land337(work, tmp_path,
                  peer=peer_git(work, "push", "-q", "origin", "--delete", ref))

    assert peer_rc(tmp_path) == ["0"], peer_rc(tmp_path)
    assert got.returncode == 0, got.stdout + got.stderr
    assert "WAITING" in got.stdout and "CLEARED" in got.stdout, got.stdout
    assert origin_main(work) == head, got.stdout
    assert take_refs(work) == [], take_refs(work)


def test_337_A_BARE_PUSH_LOCK_IS_WAITED_OUT_AND_THE_LAND_FOLLOWS_IT(
        work, tmp_path, gate_now):
    """A bare lock means a push IN FLIGHT, which clears in seconds -- and it is
    the state that made 312's stall 4 the one not to "fix". It is waited out,
    never swept by this route: the lander writes nothing to the namespace."""
    land_probe(work, four_inside(work))
    lock = f"refs/push-take/boxB-{gate_now() + 600}"
    git(work, "push", "-q", "origin", f"HEAD:{lock}")
    commit_code(work, "mine, behind a push in flight")
    head = git(work, "rev-parse", "HEAD")

    got = land337(work, tmp_path,
                  peer=peer_git(work, "push", "-q", "origin", "--delete", lock))

    assert peer_rc(tmp_path) == ["0"], peer_rc(tmp_path)
    assert got.returncode == 0, got.stdout + got.stderr
    assert lock in got.stdout and "CLEARED" in got.stdout, got.stdout
    assert origin_main(work) == head


def test_337_A_PEER_DONE_REF_INSIDE_ITS_DUE_HOLDS_AND_PAST_IT_IS_ABANDONED(
        work, tmp_path, gate_now):
    """**THE ONE STATE 312 READ THE OTHER WAY, AND WHY IT MOVED.** Under 312 a
    `receipt-done-*` was SPENT at every instant and held nothing -- right while
    a done ref could outlive the push it was taken for. The publishing push now
    swaps that ref for its lock in ONE ref update, so a done ref still at
    origin means a green whose push HAS NOT BEGUN, and the land WAITS on it.

    Past its due it is ABANDONED: permissive, NAMED OUT LOUD, and waited on by
    nobody, because that is the one state a human says to another human.
    Nothing clears it by hand -- the expiry is in the ref's name and the read
    parses it.
    """
    land_probe(work, four_inside(work))
    inside = done_window_ref(work, "boxB", gate_now() + 4)
    commit_code(work, "mine")
    head = git(work, "rev-parse", "HEAD")

    held = land337(work, tmp_path)

    #: IT WAITED, and it waited ON THAT REF: the hold ends at the due time, so
    #: the land goes through after it and not before.
    assert held.returncode == 0, held.stdout
    assert f"WAITING  {inside}" in held.stdout, held.stdout
    assert "still held after" in held.stdout, held.stdout
    assert "CLEARED" in held.stdout and "ABANDONED" in held.stdout, held.stdout
    assert origin_main(work) == head, held.stdout
    #: AND IT WAS NOT DELETED: the lander writes nothing to the namespace, and
    #: the ref expires by its own name.
    assert take_refs(work) == [inside], take_refs(work)

    #: AND A REF ALREADY PAST ITS DUE IS NOT WAITED ON AT ALL.
    git(work, "push", "-q", "origin", "--delete", inside)
    past = done_window_ref(work, "boxB", gate_now() - 1)
    commit_code(work, "mine, a second time")
    head2 = git(work, "rev-parse", "HEAD")

    got = land337(work, tmp_path)

    assert got.returncode == 0, got.stdout
    assert "WAITING" not in got.stdout, got.stdout
    assert f"ABANDONED  {past}" in got.stdout, got.stdout
    assert origin_main(work) == head2
    assert past in take_refs(work), take_refs(work)


def test_337_AN_EXPIRED_PEER_RECEIPT_LANDS_AND_THE_BOXS_OWN_RECEIPT_LANDS(
        work, tmp_path, gate_now):
    """The two permissive cases the brief names beside the docs span: an
    expired ref holds nothing, and the box's own ref holds nothing against the
    box -- a window of mine open during my own land is my own business, which
    is `assert_no_take`'s rule for a push read into this route."""
    land_probe(work, four_inside(work))
    dead = window_ref(work, "boxB", gate_now() - 1200)
    mine = window_ref(work, "boxA", gate_now() + 600)
    mine_done = done_window_ref(work, "boxA", gate_now() + 600)
    commit_code(work, "mine")
    head = git(work, "rev-parse", "HEAD")

    got = land337(work, tmp_path)

    assert got.returncode == 0, got.stdout + got.stderr
    assert origin_main(work) == head
    assert "MINE" in got.stdout and "DEAD" in got.stdout, got.stdout
    #: NOTHING WAS SWEPT: all three refs stand, because this route reads the
    #: namespace and never writes it.
    assert sorted(take_refs(work)) == sorted([dead, mine, mine_done])


def test_337_A_DOCS_SPAN_LANDS_AGAINST_THE_SAME_LIVE_PEER_RECEIPT(
        work, tmp_path, gate_now):
    """Only a CODE span can void a receipt, so only a CODE span yields. A
    docs-only land proceeds exactly as it did before 337 -- and the arm is the
    control for every refusal above: the same ref, the same instant, a
    different span."""
    land_probe(work, four_inside(work))
    #: **THE PROBE'S OWN COMMIT IS LANDED FIRST, AND THAT IS THE FINDING THIS
    #: ARM PAID FOR.** `land_probe` commits a `.gitignore`, which is not under
    #: `docs/`, so the OUTGOING span of a "docs" arm that leaves it unpushed is
    #: CODE -- and the first run of this arm sat in the wait for three minutes
    #: doing exactly what 337 says to do. The span a test believes it has is
    #: not a reading; this makes it one.
    git(work, "push", "-q", "origin", "HEAD:main")
    ref = window_ref(work, "boxB", gate_now() + 600)
    commit_docs(work, "a note, which cannot void anyone's receipt")
    head = git(work, "rev-parse", "HEAD")

    got = land337(work, tmp_path)

    assert got.returncode == 0, got.stdout + got.stderr
    assert "span DOCS" in got.stdout, got.stdout
    assert "YIELD not required" in got.stdout and ref in got.stdout, got.stdout
    assert origin_main(work) == head
    assert take_refs(work) == [ref]


def test_337_A_PEER_WINDOW_THAT_APPEARED_AND_CLEARED_MID_GATE_COSTS_NOTHING(
        work, tmp_path, gate_now):
    """**THE RE-READ IS AT THE BOUNDARY, WHICH IS WHY THIS COSTS NOTHING.** A
    check taken once BEFORE the gates would have refused this land for a window
    that was over before the push -- and a check taken only before them would
    have caught NEITHER of 2026-10-30's two actual failures, because the gates
    run some twelve minutes and origin moved every few minutes that night.

    The window is created and released by the `make` the route itself runs, so
    it is live for exactly the span of the gates.
    """
    land_probe(work, four_inside(work))
    ref = f"refs/push-take/receipt-boxB-{gate_now() + 600}"
    real_git = shutil.which("git")
    body = (
        "#!/bin/sh" + NL
        + f'if [ "$1" = lint ]; then {real_git} -C {work} push -q origin '
        + f'HEAD:{ref}; fi' + NL
        + f'if [ "$1" = test ]; then {real_git} -C {work} push -q origin '
        + f'--delete {ref}; fi' + NL
        + "exit 0" + NL)
    commit_code(work, "mine")
    head = git(work, "rev-parse", "HEAD")

    got = land337(work, tmp_path, make_body=body)

    assert got.returncode == 0, got.stdout + got.stderr
    assert "WAITING" not in got.stdout, got.stdout
    #: **AND THE READ HAPPENED**, which is what makes this arm evidence rather
    #: than a route that ignores the namespace passing by default: the boundary
    #: says it read the set and found nothing holding.
    assert "boundary: re-reading" in got.stdout, got.stdout
    assert "YIELD none" in got.stdout, got.stdout
    assert origin_main(work) == head
    assert take_refs(work) == []


def test_337_ORIGIN_MOVING_WITH_CODE_WHILE_THE_LAND_WAITS_RE_PREPARES(
        work, tmp_path, gate_now):
    """**THE THIRD OUTCOME OF THE WAIT, AND THE BRIEF NAMES IT SEPARATELY**:
    the ref clears, and origin has MOVED while this box waited on it. A peer
    receipt going live mid-gate does not invalidate this tree -- only origin
    moving does -- so the wait's three endings are push (unmoved), re-prepare
    (moved with code), and exit 19 (the ceiling).

    The peer does here exactly what a peer does: it finishes its receipt, drops
    its window and lands its code, in that order, right after this box's
    first boundary read.
    """
    land_probe(work, four_inside(work))
    ref = window_ref(work, "boxB", gate_now() + 600)
    commit_code_in(work, "mind", "mine, which will not land")
    other = work.parent / "waitmover"
    subprocess.run(["git", "clone", "-q", str(work.parent / "origin.git"),
                    str(other)], check=True, capture_output=True)
    for k, v in (("user.email", "o@example.invalid"), ("user.name", "o"),
                 ("commit.gpgsign", "false")):
        git(other, "config", k, v)
    (other / "brain" / "keep.txt").write_text("the peer's code" + NL)
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", "their code, pushed while we waited")
    theirs = git(other, "rev-parse", "HEAD")
    peer = (f"{shutil.which('git')} -C {other} push -q origin HEAD:main && "
            + peer_git(work, "push", "-q", "origin", "--delete", ref))

    got = land337(work, tmp_path, peer=peer)

    assert peer_rc(tmp_path) == ["0"], peer_rc(tmp_path)
    assert got.returncode == 5, got.stdout + got.stderr
    assert "WAITING" in got.stdout and "CLEARED" in got.stdout, got.stdout
    assert "RE-PREPARING" in got.stdout, got.stdout
    assert "incoming verdict 3" in got.stdout, got.stdout
    #: ORIGIN IS THE PEER'S COMMIT AND NOTHING OF THIS BOX'S IS ON IT.
    assert origin_main(work) == theirs, got.stdout


# ----------------------------- the exit-8 churn: rebase and retry INSIDE


def test_337_A_DOCS_ONLY_MOVE_AT_THE_BOUNDARY_IS_REBASED_AND_RETRIED_HERE(
        work, tmp_path):
    """**336 WENT GREEN ON THREE BASES AND LOST THE PUSH EACH TIME** to a docs
    commit that moved origin, two of them the planning session's: five gate
    runs, about 61 minutes of green tests, for one landing. A docs commit
    cannot invalidate a green, so it must not cost one.

    Origin moves while the GATES run here, which is the real shape -- the
    twelve-minute window the churn happened in -- rather than a move arranged
    before the route starts.
    """
    land_probe(work, four_inside(work))
    commit_code_in(work, "mind", "mine")
    head_before = git(work, "rev-parse", "HEAD")
    tree = git(work, "rev-parse", "HEAD^{tree}")
    #: The other box's docs commit, pushed by the `make` the route runs, so it
    #: arrives INSIDE the gates.
    other = work.parent / "mover"
    subprocess.run(["git", "clone", "-q", str(work.parent / "origin.git"),
                    str(other)], check=True, capture_output=True)
    for k, v in (("user.email", "o@example.invalid"), ("user.name", "o"),
                 ("commit.gpgsign", "false")):
        git(other, "config", k, v)
    (other / "docs" / "theirs.md").write_text("the planning session" + NL)
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", "their docs")
    body = ("#!/bin/sh" + NL
            + f'[ "$1" = test ] && {shutil.which("git")} -C {other} push -q '
            + "origin HEAD:main" + NL
            + "exit 0" + NL)

    got = land337(work, tmp_path, make_body=body)

    assert got.returncode == 0, got.stdout + got.stderr
    assert "DOCS-ONLY MOVE (1 of 3)" in got.stdout, got.stdout
    assert "exit 8" not in got.stdout, got.stdout
    #: IT LANDED, and it landed REBASED: the head that is on origin is not the
    #: head the gates ran on, and its TREE still carries this box's code.
    landed = origin_main(work)
    assert landed != head_before
    assert git(work, "rev-parse", "HEAD") == landed
    assert "same    mind" in got.stdout, got.stdout
    assert git(work, "rev-parse", f"{landed}:mind") == git(
        work, "rev-parse", f"{tree}:mind")


def test_337_A_CODE_MOVE_AT_THE_BOUNDARY_RE_PREPARES_AND_DOES_NOT_PUSH(
        work, tmp_path):
    """**A CODE MOVE STILL RE-PREPARES**, and that is the other half of the
    rule rather than an exception to it: a rebase cannot carry a green over
    code that arrived, so the existing `--prepare` verdict is printed and the
    route refuses at 5 -- the code that already means "origin moved, re-prepare
    and re-receipt", with the same remedy.
    """
    land_probe(work, four_inside(work))
    commit_code_in(work, "mind", "mine")
    other = work.parent / "codemover"
    subprocess.run(["git", "clone", "-q", str(work.parent / "origin.git"),
                    str(other)], check=True, capture_output=True)
    for k, v in (("user.email", "o@example.invalid"), ("user.name", "o"),
                 ("commit.gpgsign", "false")):
        git(other, "config", k, v)
    (other / "brain" / "keep.txt").write_text("the other box's code" + NL)
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", "their code")
    body = ("#!/bin/sh" + NL
            + f'[ "$1" = test ] && {shutil.which("git")} -C {other} push -q '
            + "origin HEAD:main" + NL
            + "exit 0" + NL)
    theirs = git(other, "rev-parse", "HEAD")

    got = land337(work, tmp_path, make_body=body)

    assert got.returncode == 5, got.stdout + got.stderr
    assert "RE-PREPARING" in got.stdout, got.stdout
    #: THE EXISTING VERDICT, not a second wording of it.
    assert "incoming verdict 3" in got.stdout, got.stdout
    assert "RECEIPT-TREE" in got.stdout, got.stdout
    #: origin still holds only the other box's commit.
    assert origin_main(work) == theirs


# ------------------------- the atomicity of the publishing push, OBSERVED


def watchbin(tmp_path: pathlib.Path, bare: pathlib.Path
             ) -> tuple[pathlib.Path, pathlib.Path]:
    """`git` that LISTS THE NAMESPACE BEFORE AND AFTER EVERY CALL, then delegates.

    **THIS IS THE ONLY WAY TO ASSERT "AT EVERY INSTANT" WITHOUT FAKING IT.**
    The hole 337 closes is BETWEEN two ref updates, so the observation has to
    be taken between them -- and every instant in which this process is not
    inside a `git` call is an instant in which the namespace cannot change,
    because the route's only writer is `git`. So a reading on both sides of
    every call is a reading at every instant that matters.

    It reads the bare remote's refs DIRECTLY with `for-each-ref --git-dir`, not
    `ls-remote` through the wrapper, because a wrapper that called itself would
    not terminate.
    """
    bindir = tmp_path / f"watch_{next(_DRIVE)}"
    bindir.mkdir()
    log = tmp_path / f"watch_{next(_DRIVE)}.log"
    real_git = shutil.which("git")
    assert real_git
    peek = (f'{real_git} --git-dir={bare} for-each-ref '
            '--format="%(refname)" refs/push-take/ | tr "\\n" " "')
    (bindir / "git").write_text(
        "#!/bin/sh" + NL
        + '{ printf "BEFORE "; ' + peek + '; printf "| git %s' + chr(92)
        + 'n" "$*"; } >> ' + str(log) + NL
        + f"{real_git} " + '"$@"; rc=$?' + NL
        + '{ printf "AFTER  "; ' + peek + '; printf "| git %s' + chr(92)
        + 'n" "$*"; } >> ' + str(log) + NL
        + "exit $rc" + NL)
    (bindir / "git").chmod(0o755)
    (bindir / "make").write_text("#!/bin/sh" + NL + "exit 0" + NL)
    (bindir / "make").chmod(0o755)
    return bindir, log


def observations(log: str) -> list[tuple[set[str], str]]:
    out = []
    for line in log.splitlines():
        refs, _, label = line.partition("| ")
        body = refs.split(None, 1)
        out.append((set(body[1].split()) if len(body) > 1 else set(), label))
    return out


@pytest.mark.parametrize("route,docs_arrived", [
    ("--push", False),
    ("--push-docs-union", True),
])
def test_337_THE_RELEASE_AND_THE_LOCK_ARE_ONE_REF_UPDATE_ON_BOTH_PUBLISHES(
        work, tmp_path, gate_now, route, docs_arrived):
    """**THE ATOMICITY PROOF, AND IT IS WHY PRESENCE SUFFICES.**

    Measured hole, 2026-10-30 22:01:08Z: this box read an EMPTY
    `refs/push-take/` while gx10-1's push was 17 seconds into flight, because
    312 deleted the spent done ref and took the push lock as two pushes. A land
    that reads that instant sees nothing and lands on top of an unlanded green
    -- so the yield rule, which has no ancestry test to fall back on, would be
    unsound for seconds at a time on every publish.

    So the listing is taken on BOTH SIDES OF EVERY `git` CALL the route makes,
    and the invariant is that none of them, up to the release of the lock, sees
    NEITHER a done ref nor a lock. Driven on both publishing routes, because
    the union route publishes a receipt too -- with the ref of the receipt it
    is publishing.
    """
    import os

    done = done_window_ref(work, "boxA", gate_now() + 900)
    tree = commit_code(work, "the receipted tree")
    if docs_arrived:
        land_on_origin(work, code=False)
    bindir, log = watchbin(tmp_path, work.parent / "origin.git")
    env = {k: v for k, v in os.environ.items()
           if k not in ("UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC")}
    env.update({"PUSH_HOLD_DIR": str(work.parent / "hold"), "PUSH_BOX": "boxA",
                "PUSH_GATE_REPO": str(work), "PYTHONPATH": "",
                "PATH": str(bindir) + ":" + env.get("PATH", "")})

    got = subprocess.run(["bash", str(SCRIPT), route, tree],
                         capture_output=True, text=True, cwd=work, env=env)

    assert got.returncode == 0, got.stdout + got.stderr
    obs = observations(log.read_text())
    #: THE DENOMINATOR FIRST: an empty log would make the loop below vacuous,
    #: and a vacuous invariant is the printed-listing fault in a test.
    assert len(obs) > 10, obs
    assert any(done in refs for refs, _ in obs), (
        "the done ref was never observed, so this arm did not watch its subject")
    #: WHERE THE WINDOW ENDS: the release of this push's own lock, which is the
    #: last ref update of the route. Everything before it must hold something.
    rel = [i for i, (_, label) in enumerate(obs)
           if "--delete refs/push-take/boxA-" in label]
    assert rel, [label for _, label in obs]
    for i, (refs, label) in enumerate(obs[:rel[0]]):
        held = [r for r in refs
                if r.startswith("refs/push-take/receipt-done-boxA-")
                or r.startswith("refs/push-take/boxA-")]
        assert held, (
            "an instant with NEITHER a done ref nor a lock -- the 22:01:08Z hole",
            i, label, sorted(refs), log.read_text())
    #: AND NOTHING AFTER: the lock is dropped and the done ref is gone.
    assert take_refs(work) == [], take_refs(work)
    assert "SWAPPED" in got.stdout, got.stdout


# ------------------------------------------ what the brief PINS as absent


def test_337_NO_ANCESTRY_TEST_EXISTS_IN_THE_LANDER(work, tmp_path, gate_now):
    """**PINNED ABSENT, AND BOTH HALVES ARE HERE.**

    An earlier 337 compared the done ref's target to `origin/main`. It is
    deleted: `--push-docs-union` composes a NEW commit over the peer's docs, so
    neither the sha nor the tree matches what lands -- measured, gx10-1's done
    ref pointed at d573a623 / tree d0c1b7da and what landed was 295a868c /
    tree f0418853 -- and an ancestry test reads "unlanded for ever" after every
    union push.

    **THE DRIVEN HALF IS THE ONE THAT DISCRIMINATES**, and it is the brief's
    own caution about taking a reading whose subject was not observable: a
    lander that tested ancestry would SKIP a done ref whose target is already
    an ancestor of `origin/main` -- "it landed, so it holds nothing". So two
    done refs are driven, same due, one pointing at ORIGIN'S OWN TIP and one at
    a commit origin has never seen, and the observation is that both are WAITED
    ON. A test that only checked the exit code would read 0 for both and prove
    nothing, because both lands succeed once the hold ends.
    """
    land_probe(work, four_inside(work))
    commit_code(work, "mine")
    before = origin_main(work)

    #: (1) a done ref pointing at origin's own tip -- "already landed" to any
    #: ancestry test, and a hold here.
    landed_ref = f"refs/push-take/receipt-done-boxB-{gate_now() + 3}"
    git(work, "push", "-q", "origin", f"{before}:{landed_ref}")
    first = land337(work, tmp_path)
    assert first.returncode == 0, first.stdout
    assert f"WAITING  {landed_ref}" in first.stdout, first.stdout
    git(work, "push", "-q", "origin", "--delete", landed_ref)

    #: (2) the same shape, the same due, pointing at a commit origin has never
    #: seen. IDENTICALLY waited on, because presence is the whole condition.
    commit_code(work, "mine, a second time")
    unlanded_ref = done_window_ref(work, "boxB", gate_now() + 3)
    second = land337(work, tmp_path)
    assert second.returncode == 0, second.stdout
    assert f"WAITING  {unlanded_ref}" in second.stdout, second.stdout
    git(work, "push", "-q", "origin", "--delete", unlanded_ref)

    #: THE SOURCE HALF: the lander's reader is handed no object to resolve, so
    #: it could not run an ancestry test even by accident. `holders` prints no
    #: sha and the lander fetches nothing from the namespace.
    src = SCRIPT.read_text()
    code = NL.join(ln for ln in src.splitlines()
                   if not ln.lstrip().startswith(("#:", "#")))
    assert "push_take holders" in code, "the lander no longer asks the owner"
    for ln in code.splitlines():
        if "is-ancestor" in ln:
            assert "origin/main HEAD" in ln or "HEAD origin/main" in ln, ln
    assert not [ln for ln in code.splitlines()
                if "fetch" in ln and "push-take" in ln], (
        "the lander fetches the namespace, which is what an ancestry test needs")


def test_337_THE_USAGE_NAMES_THE_NEW_EXIT_CODE(work):
    """A code a chainer must branch on and cannot read anywhere is a code
    nobody branches on. The table in
    `test_NO_TWO_REFUSALS_WITH_DIFFERENT_REMEDIES_SHARE_AN_EXIT_CODE` is the
    other half, and it is the one that would catch a collision."""
    got = gate(work, "--not-a-route")
    assert got.returncode == 2
    assert "exit 19" in got.stdout, got.stdout
    assert "--land" in got.stdout


# ============ BRIEF 345: 337'S OTHER HALF -- THE THREE PUBLISHING ROUTES =====
#
# **WHAT 312 GOT RIGHT AND WHAT IT LEFT OPEN.** 312 made a `receipt-done-*` ref
# SPENT at every instant, because a finished receipt cannot be retaken for
# nothing and so cannot be the subject of a yield rule about cost. That closed
# four stalls in one night. What it left open is the OTHER cost: a green receipt
# that has not pushed yet is still worth 58 to 95 minutes, and anything that
# moves origin inside that gap voids it -- a DOCS commit as surely as a code
# one, because the receipt certifies a TREE and a rebase onto the new origin
# produces a different one.
#
# Measured, 2026-10-31T02:05:33Z: a docs push walked through 340's green
# done-ref 32 SECONDS after its receipt ended and voided 94 minutes of gates.
# The gate was not blind -- `do_push_docs` called `assert_no_take --push-docs`,
# the ref reached the `SPENT)` arm, and the rule there told the route to pass
# and to DELETE the marker on its way through.
#
# So the SPENT arm learns the one thing `holders` has known since 337: under the
# atomic swap, a done ref still at origin means a green whose push HAS NOT
# BEGUN. Inside its due it is a WAIT; past its due it is abandoned and swept
# exactly as 312 left it. The exemption is narrowly the PUSHER'S OWN done-ref on
# the two routes that have the second half of the swap, and `--push-docs` is not
# one of them -- it moves origin while taking nothing, which is precisely what
# happened at 02:05:33Z.


def take_iso_of(epoch: int) -> str:
    """The instant as the GATE spells it, by the gate's own command.

    `date -u -d "@N" +%FT%TZ` and not `datetime.utcfromtimestamp`: the script
    compares with bash's clock, `tools/pytest_clock_shift` moves python's, and
    an arm that formats the stamp itself goes red at every offset under `make
    test-clock` for a reason that has nothing to do with its subject.
    """
    got = subprocess.run(["date", "-u", "-d", f"@{epoch}", "+%FT%TZ"],
                         capture_output=True, text=True, check=True)
    return got.stdout.strip()


def publish345(work: pathlib.Path, *args: str, poll: str = "1",
               maxwait: str = "2", box: str = "boxA",
               timeout: float | None = 120) -> subprocess.CompletedProcess:
    """A publishing route with the wait's two seams.

    `PUSH_PEER_WAIT_MAX_S` is the bound the route refuses at and
    `PUSH_LAND_POLL_S` is its poll -- the roles `PRECHECK_UV` and
    `PUSH_LAND_MARGIN_S` already play. The real bound is 540 s, and an arm
    that paid it would be the gate that lived in `/tmp`: written, never run.
    """
    import os

    env = {k: v for k, v in os.environ.items()
           if k not in ("UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC")}
    env.update({
        "PUSH_HOLD_DIR": str(work.parent / f"hold-{box}"),
        "PUSH_BOX": box,
        "PUSH_GATE_REPO": str(work),
        "PYTHONPATH": "",
        "PUSH_LAND_POLL_S": poll,
        "PUSH_PEER_WAIT_MAX_S": maxwait,
    })
    return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True,
                          text=True, cwd=work, env=env, timeout=timeout)


@pytest.mark.parametrize("route,code", [
    ("--push-docs", False),
    ("--push", True),
    ("--push-docs-union", False),
])
def test_345_A_PEERS_GREEN_UNPUSHED_RECEIPT_HOLDS_EVERY_PUBLISHING_ROUTE(
        work, gate_now, route, code):
    """**THE 02:05:33Z HOLE, DRIVEN ON ALL THREE ROUTES.**

    The ref is a peer's `receipt-done-*` INSIDE its due: a green whose push has
    not begun. Each route must WAIT and then refuse at the ceiling naming the
    ref -- never walk through, and never delete the marker.
    """
    #: **THE DUE IS COMFORTABLY AHEAD AND THE BOUND IS THE SEAM.** A due
    #: three seconds out raced the fixture: `commit_code` and the gate's
    #: own start-up outran it, the ref read as past-its-due ABANDONED, and
    #: the arm scored a pass-through as a pass. The production case is a
    #: due MINUTES ahead with a bounded wait under it, which is this.
    due = gate_now() + 300
    ref = done_window_ref(work, "boxB", due)
    tree = (commit_code if code else commit_docs)(work, "mine")
    before = origin_tip(work)

    got = publish345(work, route, *((tree,) if route != "--push-docs" else ()))

    assert got.returncode == 19, (route, got.returncode, got.stdout)
    assert "WAITING" in got.stdout, got.stdout
    assert ref in got.stdout, got.stdout
    #: THE REFUSAL NAMES THE REF AND ITS DUE TIME, ALWAYS: every hand-release
    #: between the two boxes on 2026-10-30 was possible only because the text
    #: said what was holding and until when.
    assert take_iso_of(due) in got.stdout, got.stdout
    #: AND NOTHING MOVED: the whole subject is a push that did not happen.
    assert origin_tip(work) == before, "the route pushed through a live green"
    #: AND THE MARKER SURVIVED. The pre-345 route DELETED it on the way
    #: through, so the other box's next read of origin saw an empty namespace
    #: and could not tell that its own green had been voided.
    assert ref in take_refs(work), "the route swept a green it had not waited out"


def test_345_IT_BLOCKS_RATHER_THAN_REFUSING_INSTANTLY(work, gate_now):
    """**A WAIT AND NOT A SECOND REFUSAL**, which is the difference between
    this and exit 14. The hold's own due is an hour out here, so the ceiling is
    unreachable inside the arm and the only observable is that the route is
    STILL RUNNING and origin is STILL where it was -- driven by letting the
    call time out, which is what "it waits" means."""
    ref = done_window_ref(work, "boxB", gate_now() + 3600)
    commit_docs(work, "mine")
    before = origin_tip(work)

    with pytest.raises(subprocess.TimeoutExpired) as caught:
        publish345(work, "--push-docs", maxwait="600", timeout=6)

    assert origin_tip(work) == before, "it pushed while a green was unlanded"
    assert ref in take_refs(work)
    partial = (caught.value.stdout or b"")
    partial = partial.decode() if isinstance(partial, bytes) else partial
    assert "WAITING" in partial, partial


def test_345_PAST_ITS_DUE_THE_GREEN_IS_ABANDONED_AND_THE_PUSH_GOES_THROUGH(
        work, gate_now):
    """**312's FOUR STALLS ARE NOT REOPENED, and this is the arm that says so.**

    A done ref past its due is a green nobody pushed in the time it gave
    itself. It is swept and the push proceeds, with the line printed -- so
    nothing has to be released by hand, which is how all four of those stalls
    actually ended.
    """
    ref = done_window_ref(work, "boxB", gate_now() - 60)
    commit_docs(work, "mine")

    got = publish345(work, "--push-docs")

    assert got.returncode == 0, got.stdout
    assert "a finished receipt holds nothing" in got.stdout, got.stdout
    assert ref not in take_refs(work), "the abandoned marker stood"
    assert git(work, "rev-parse", "HEAD") in git(
        work, "ls-remote", "origin", "refs/heads/main")


def test_345_THE_EXEMPTION_IS_NARROWLY_THE_PUSHER_OWN_REF_UNDER_THE_SWAP(
        work, gate_now):
    """**AND `--push-docs` IS NOT UNDER THE SWAP**, which is the whole of
    02:05:33Z: that route moves origin while taking nothing, so it has no
    second half of a swap and a done ref of its own box is not "the publish it
    was taken for". It waits like any other.

    The two routes that DO take a lock keep the exemption, driven below.
    """
    #: **THE DUE IS COMFORTABLY AHEAD AND THE BOUND IS THE SEAM.** A due
    #: three seconds out raced the fixture: `commit_code` and the gate's
    #: own start-up outran it, the ref read as past-its-due ABANDONED, and
    #: the arm scored a pass-through as a pass. The production case is a
    #: due MINUTES ahead with a bounded wait under it, which is this.
    due = gate_now() + 300
    mine = done_window_ref(work, "boxA", due)
    commit_docs(work, "a note I wrote while my own green waited to push")
    before = origin_tip(work)

    got = publish345(work, "--push-docs")

    assert got.returncode == 19, got.stdout
    assert mine in got.stdout, got.stdout
    assert origin_tip(work) == before
    assert mine in take_refs(work), "my own unpushed green was swept by my docs push"


@pytest.mark.parametrize("route", ["--push", "--push-docs-union"])
def test_345_THE_ROUTE_THAT_PUBLISHES_MY_GREEN_STILL_SWAPS_IT(work, gate_now, route):
    """337's swap, unchanged: for the two routes that take a lock, my own done
    ref IS the publish it was taken for, so it is released in the same ref
    update that takes the lock -- never waited on, or a receipted push would
    yield to itself for ever."""
    done_window_ref(work, "boxA", gate_now() + 900)
    tree = (commit_code if route == "--push" else commit_docs)(work, "mine")

    got = publish345(work, route, tree)

    assert got.returncode == 0, got.stdout
    assert "MINE, and THIS route is the publish it was taken" in got.stdout, got.stdout
    assert take_refs(work) == [], "the swapped marker outlived the push"


def test_345_NOTHING_IS_TAKEN_ANNOUNCED_OR_RECORDED_BY_A_ROUTE_THAT_WAITED_OUT(
        work, gate_now):
    """**THE WAIT IS BEFORE THE TAKE, THE ANNOUNCEMENT AND THE LINT**, because a
    refusal that has already armed something leaves the other box reading a
    marker for a push that is not coming -- which is the shape of the three
    receipts that sat holding nothing on 2026-10-22."""
    #: **THE DUE IS COMFORTABLY AHEAD AND THE BOUND IS THE SEAM.** A due
    #: three seconds out raced the fixture: `commit_code` and the gate's
    #: own start-up outran it, the ref read as past-its-due ABANDONED, and
    #: the arm scored a pass-through as a pass. The production case is a
    #: due MINUTES ahead with a bounded wait under it, which is this.
    due = gate_now() + 300
    ref = done_window_ref(work, "boxB", due)
    tree = commit_code(work, "mine")

    got = publish345(work, "--push", tree)

    assert got.returncode == 19, got.stdout
    assert take_refs(work) == [ref], (
        "a route that waited out a peer's green left a ref of its own at origin",
        take_refs(work))
    assert "HOLD LINE" not in got.stdout, got.stdout
    assert "union lint" not in got.stdout, got.stdout


def test_345_THE_CONDITION_HAS_ONE_CALL_SITE_AND_IT_IS_THE_ONE_THAT_WAS_BLIND():
    """The brief's words: "One condition, not a new call site". The three routes
    already shared `assert_no_take`, and that is where the rule that told them
    to pass through a green lives -- so the fix is one arm of one `case` and
    there is no fourth place to keep in step."""
    src = SCRIPT.read_text()
    for route in ("do_push()", "do_push_docs()", "do_push_docs_union()"):
        body = src.split(route, 1)[1].split(NL + "}" + NL, 1)[0]
        assert "assert_no_take" in body, route
        assert "peer_green_wait" not in body, (
            route, "the condition was spelled into the route instead of into "
            "the one reader all three already shared")
    assert src.count("peer_green_wait()") == 1, (
        "the wait has more than one definition", src.count("peer_green_wait()"))


def test_345_THE_LANDER_DOCUMENTS_THE_DETACHED_FORM_AND_ITS_ONE_WAIT():
    """**THE OTHER HALF OF A TOOL IS KNOWING IT EXISTS.** Decision 117 was
    written on 2026-10-29 and the audit of 2026-10-30 says it did not happen,
    so the wait is documented where the long-running route is -- in this file's
    own header, in the `systemd-run --user ... --collect` form CLAUDE.md
    requires, with the `wait_on.sh` line under it. `make precheck` prints the
    same pair with a real unit name in it, which is the other call site."""
    head = NL.join(SCRIPT.read_text().splitlines()[:120])
    assert "systemd-run --user --unit=" in head, head[:400]
    assert "WorkingDirectory=" in head
    assert "tools/wait_on.sh unit " in head
    assert "--max 590" in head
    #: AND THE TOOL IT NAMES IS REALLY THERE, or the header is a pointer to
    #: nothing -- which is how `check_live.py:25` named a path only one box had.
    assert (REPO / "tools" / "wait_on.sh").exists()


# ===========================================================================
# BRIEF 348: A LIGHT LANDING SURVIVES THE CLOCK
# ===========================================================================
#
# 345 landed LIGHT with arms that read a ref's expiry off the test's SHIFTED
# clock and handed it to an unshifted subprocess; every gate it ran was green,
# and 340's FULL receipt went `test-clock 2` on them 98 minutes later, on a
# span that never touched the file. `--land` now runs the shift over the
# span's own test files before the push. The REAL seam is driven through the
# real recipe in `tests/test_clock_shift.py`; these arms drive the ROUTE.


def commit_file(w: pathlib.Path, rel: str, text: str, msg: str) -> str:
    p = w / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    git(w, "add", rel)
    git(w, "commit", "-q", "-m", msg)
    return git(w, "rev-parse", "--short", "HEAD")


def clock_log(tmp_path: pathlib.Path, *ids: str) -> pathlib.Path:
    p = tmp_path / "clock-red.log"
    p.write_text("".join(f"FAILED {i} - AssertionError: lapsed read live" + NL
                         for i in ids))
    return p


def test_348_A_SPAN_WHOSE_TEST_FILE_REDS_UNDER_THE_SHIFT_IS_REFUSED_BEFORE_THE_PUSH(
        work, tmp_path):
    """The span's one test file reds under the shift: `--land` refuses at 20
    with `test-clock-span 1` on its own line, and NOTHING reaches origin. The
    run set is the span's reach and NOT the whole-tree arms, which are FULL's."""
    land_probe(work, four_inside(work))
    commit_file(work, "tests/test_whole.py",
                "import pytest" + NL + "pytestmark = pytest.mark.whole_tree" + NL
                + "def test_w():" + NL + "    pass" + NL, "a whole-tree arm")
    git(work, "push", "-q", "origin", "HEAD:main")
    before = git(work, "ls-remote", "origin", "refs/heads/main")
    commit_file(work, "tests/test_seam.py",
                "def test_x():" + NL + "    pass" + NL, "the span's own arm")

    got, calls = land(work, tmp_path, "LIGHT",
                      CLOCK_STUB_LOG=str(clock_log(tmp_path,
                                                   "tests/test_seam.py::test_x")),
                      CLOCK_STUB_RC="1")

    out = got.stdout + got.stderr
    assert got.returncode == 20, out
    assert "test-clock-span 1" in got.stdout.splitlines(), out
    made = make_calls(calls)
    assert made[:2] == ["lint", "test"], made
    assert len(made) == 3 and made[2].startswith(
        "test-clock CLOCK_TESTS=tests/test_seam.py CLOCK_LOG="), made
    assert "test_whole.py" not in made[2], made
    #: NOTHING PUSHED, read from the remote.
    assert not [c for c in git_calls(calls) if c.startswith("push")], calls
    assert git(work, "ls-remote", "origin", "refs/heads/main") == before
    #: AND IT IS THIS SPAN'S OWN FILE, SO IT IS NOT CALLED IMPORTED.
    assert "IMPORTED RED" not in out, out


def test_348_A_SPAN_REACHING_NO_TEST_FILE_RUNS_NOTHING_AND_SAYS_SO(work, tmp_path):
    """No test file reached: no `make test-clock` call, and a line that says
    nothing ran -- never a silent skip and never a `test-clock-span 0` that
    would read as a green run."""
    land_probe(work, four_inside(work))
    commit_code(work, "a change no test names")

    got, calls = land(work, tmp_path, "LIGHT")

    assert got.returncode == 0, got.stdout + got.stderr
    assert make_calls(calls) == ["lint", "test"], calls
    assert "test-clock-span none -- no test file is reached by this span" in got.stdout
    assert "test-clock-span 0" not in got.stdout


def test_348_A_RED_ARM_OUTSIDE_THE_SPAN_IS_PRINTED_WITH_ITS_LAST_COMMIT(
        work, tmp_path):
    """**PROVENANCE, NOT GUILT.** 340's author read a red on a file 340 never
    touched, with nothing saying where it came from. Here the span changes a
    tool, a test file landed by an EARLIER brief names it, and that file reds
    under the shift: the line names the file, the commit that last changed it
    and its brief, and says it is not in this span."""
    land_probe(work, four_inside(work))
    commit_file(work, "tools/waiter.sh", "#!/bin/sh" + NL + ":" + NL, "the waiter")
    h = commit_file(work, "tests/test_waiter.py",
                    'TOOL = "tools/waiter.sh"' + NL + "def test_w():" + NL
                    + "    assert TOOL" + NL,
                    "345: a wait is one command")
    git(work, "push", "-q", "origin", "HEAD:main")
    commit_file(work, "tools/waiter.sh", "#!/bin/sh" + NL + "true" + NL,
                "348: the span")

    got, calls = land(work, tmp_path, "LIGHT",
                      CLOCK_STUB_LOG=str(clock_log(
                          tmp_path, "tests/test_waiter.py::test_w")),
                      CLOCK_STUB_RC="1")

    out = got.stdout + got.stderr
    assert got.returncode == 20, out
    want = (f"IMPORTED RED: tests/test_waiter.py last changed by {h} "
            f"(brief 345), not in this span")
    assert want in got.stdout.splitlines(), out


def test_804_A_RED_CLOCK_ARM_NAMES_ITS_FINDING_AND_NOT_A_DECLARED_ARTEFACT(
        work, tmp_path):
    """**THE 06:21Z 798b GATE.** Its arms were red on one real finding (the
    gateway race), yet the land's GATE_END named the perception_views thumbnail
    test -- a declared ARTEFACT of `tools/pytest_clock_shift.py`, failing at
    every offset by design and first in the log -- and IMPORTED RED listed the
    artefacts' files. Both now skip the declared artefacts."""
    land_probe(work, four_inside(work))
    commit_file(work, "tools/waiter.sh", "#!/bin/sh" + NL + ":" + NL, "the waiter")
    commit_file(work, "tests/test_waiter.py",
                'TOOL = "tools/waiter.sh"' + NL + "def test_w():" + NL
                + "    assert TOOL" + NL, "345: a wait is one command")
    git(work, "push", "-q", "origin", "HEAD:main")
    commit_file(work, "tools/waiter.sh", "#!/bin/sh" + NL + "true" + NL, "804: the span")
    artefact = ("tests/contract/test_console_perception_views.py::"
                "test_the_thumbnail_is_served_with_its_size_and_age")
    got, _calls = land(work, tmp_path, "LIGHT",
                       CLOCK_STUB_LOG=str(clock_log(tmp_path, artefact,
                                                    "tests/test_waiter.py::test_w")),
                       CLOCK_STUB_RC="1")
    out = got.stdout + got.stderr
    assert got.returncode == 20, out
    last = got.stdout.strip().splitlines()[-1]
    assert last.startswith("GATE_END gate=land ") and (
        " class=RED first_red=tests/test_waiter.py::test_w ") in last, last
    imported = [ln for ln in got.stdout.splitlines() if ln.startswith("IMPORTED RED:")]
    assert [ln.split()[2] for ln in imported] == ["tests/test_waiter.py"], out


def test_348_THE_USAGE_NAMES_THE_SPAN_CLOCK_RUN_AND_ITS_LIMIT(work):
    """Pinned: the lander's usage says what LIGHT now runs and what it does
    not certify."""
    got = gate(work)
    assert got.returncode == 2
    assert "348: after make test, test-clock-span" in got.stdout, got.stdout
    assert "NOT every seam" in got.stdout, got.stdout
    assert "the whole-tree clock run is FULL's" in got.stdout, got.stdout


# ================== 353: A LAND DOES NOT SIT ON THE NIGHTLY ==================
#
# The 10-25 and 10-30 nightlies were red because a `--land` and
# `hexapod-nightly-receipt.timer` ran full suites on one box at once. These
# arms drive the lander against the FAKE grid above (never the real timer)
# with the REAL predicate (`arm_watcher.sh --timer-grid`) and the REAL waiter
# (`wait_on.sh unit`). The collision arm is the one that pins the brief's
# trap: when the land starts, the nightly has NOT fired and its unit already
# reads `failed`/`inactive`, so a wait on "inactive" would return at once and
# the suite would start under the elapse.


def plant_receipt(archive: pathlib.Path, *, lint: int, test: int, clock: int,
                  name: str = "gates999") -> pathlib.Path:
    """A window receipt with GATE timings, as `window_receipt.sh` writes them.
    The stamps are fixed and in the past: only their DIFFERENCES are read."""
    import datetime as _dt
    t0 = _dt.datetime(2026, 1, 2, 3, 4, 5, tzinfo=_dt.UTC)

    def z(sec: int) -> str:
        return (t0 + _dt.timedelta(seconds=sec)).strftime("%Y-%m-%dT%H:%M:%SZ")

    a, b, c = lint, lint + test, lint + test + clock
    r = archive / name / "gates" / "receipt.txt"
    r.parent.mkdir(parents=True)
    r.write_text(
        "mode: FULL" + NL
        + f"RECEIPT start {z(0)}" + NL
        + f"GATE lint exit 0  {z(0)} -> {z(a)}" + NL
        + f"GATE test exit 0  {z(a)} -> {z(b)}" + NL
        + f"GATE test-overlay exit 0  {z(b)} -> {z(b)}" + NL
        + f"GATE test-clock exit 0  {z(b)} -> {z(c)}" + NL
        + f"RECEIPT end {z(c)} sum-of-exits 0 over 5 gates" + NL)
    return r


def land_archive() -> pathlib.Path:
    """The isolated receipt archive the autouse fixture gave this arm."""
    import os
    return pathlib.Path(os.environ["PUSH_LAND_RECEIPT_ARCHIVE"])


def plant_nightly(tmp_path: pathlib.Path, *, elapse: int, run: int,
                  prior: str) -> pathlib.Path:
    d = tmp_path / "fake-timers"
    d.mkdir()
    (d / "elapse").write_text(str(elapse))
    (d / "run").write_text(str(run))
    (d / "prior").write_text(prior)
    return d


def fake_calls(d: pathlib.Path) -> list[str]:
    log = d / "calls.log"
    return log.read_text().splitlines() if log.exists() else []


@pytest.mark.parametrize("prior", ["failed", "inactive"])
def test_353_A_CEILING_CONTAINING_THE_NIGHTLYS_ELAPSE_WAITS_FOR_ITS_RUN_TO_FINISH(
        work, tmp_path, gate_now, prior):
    """**INACTIVE AND NOT YET FIRED IS NOT DONE.** The nightly elapses 4 s
    after the land starts and its oneshot runs 3 s. When the land starts the
    unit reads `prior` -- exactly what a wait on "inactive" would accept at
    once. No gate may start before `elapse + run`, the wait line names the
    timer and the wait, the real `wait_on.sh` is called on the unit, and the
    land then proceeds and lands.

    FAILS on the pre-353 lander (no grid read: `make lint` runs at once, with
    no wait line) and on the brief's literal design (a wait on "inactive"
    returns at 0 s, before the elapse)."""
    land_probe(work, four_inside(work))
    commit_code(work, "a LIGHT change")
    head = git(work, "rev-parse", "HEAD")
    plant_receipt(land_archive(), lint=1, test=10, clock=10)
    elapse = gate_now() + 4
    d = plant_nightly(tmp_path, elapse=elapse, run=3, prior=prior)
    times = tmp_path / "make-times.log"

    got, calls = land(work, tmp_path, "LIGHT", LAND_FAKE_TIMERS=str(d),
                      MAKE_TIMES_LOG=str(times), WAIT_ON_POLL_S="1",
                      PUSH_LAND_TIMER_POLL_S="1")

    out = got.stdout + got.stderr
    assert got.returncode == 0, out
    assert ("ceiling  21s predicted = lint 1s + test 10s + test-clock 10s"
            in got.stdout), out
    waits = [ln for ln in got.stdout.splitlines() if ln.startswith("WAITING  ")]
    assert waits == [
        "WAITING  hexapod-nightly-receipt.timer elapses inside this land's 21s "
        "ceiling: no gate starts until it has FIRED and "
        "hexapod-nightly-receipt.service has FINISHED -- tools/wait_on.sh unit "
        "hexapod-nightly-receipt.service --max 590, re-armed by this lander"], out
    #: THE WAIT WAS CALLED: the real waiter's one line, and its read.
    assert "wait_on unit hexapod-nightly-receipt.service: DONE after" in got.stdout, out
    assert [c for c in fake_calls(d)
            if "is-active" in c and "hexapod-nightly-receipt.service" in c], fake_calls(d)
    assert "CLEARED  hexapod-nightly-receipt.timer FIRED and " \
           "hexapod-nightly-receipt.service FINISHED (inactive)" in got.stdout, out
    #: THE ASSERTION THE TRAP IS ABOUT: no gate before the run ended.
    started = [int(ln.split()[0]) for ln in times.read_text().splitlines()]
    assert started, "no gate ran"
    assert min(started) >= elapse + 3, (min(started), elapse, out)
    assert make_calls(calls)[:2] == ["lint", "test"], calls
    #: AND IT LANDED, read from the remote.
    assert git(work, "ls-remote", "origin", "refs/heads/main").split()[0] == head


def test_362_A_LAND_RUN_INSIDE_THE_NIGHTLYS_OWN_UNIT_IS_STILL_REFUSED_BY_THE_GUARD(
        work, tmp_path, gate_now, monkeypatch):
    """**THE NIGHTLY'S OWN SITUATION, PINNED AND NOT LEFT TO CHANCE.** The 353
    collision arm, with the waiter's self-cgroup seam pointing at a file that
    DOES name `hexapod-nightly-receipt.service` -- what the real cgroup read
    inside the real nightly unit on 2026-11-02..05. The guard must still
    refuse (the waiter cannot wait on its own unit), so the lander exits 22
    with the refusal and the seam path in its output, runs no gate and pushes
    nothing. FAILS on the pre-362 waiter, which ignores the seam, reads the
    real cgroup, and so waits and lands."""
    land_probe(work, four_inside(work))
    commit_code(work, "a LIGHT change")
    before = git(work, "ls-remote", "origin", "refs/heads/main")
    plant_receipt(land_archive(), lint=1, test=10, clock=10)
    d = plant_nightly(tmp_path, elapse=gate_now() + 4, run=3, prior="failed")
    seam = tmp_path / "self-cgroup-the-nightly"
    seam.write_text(SELF_CGROUP_THE_NIGHTLY + NL)
    monkeypatch.setenv("WAIT_ON_SELF_CGROUP", str(seam))

    got, calls = land(work, tmp_path, "LIGHT", LAND_FAKE_TIMERS=str(d),
                      WAIT_ON_POLL_S="1", PUSH_LAND_TIMER_POLL_S="1")

    out = got.stdout + got.stderr
    assert got.returncode == 22, out
    assert ("wait_on: REFUSED -- unit hexapod-nightly-receipt.service is THIS "
            "process's own unit") in out, out
    assert str(seam) in out, out
    assert "REFUSING (exit 22): tools/wait_on.sh unit " \
           "hexapod-nightly-receipt.service exited 2" in out, out
    assert make_calls(calls) == [], calls
    assert git(work, "ls-remote", "origin", "refs/heads/main") == before


def test_353_A_CEILING_CLEAR_OF_THE_NIGHTLY_READS_THE_GRID_AND_RUNS_NO_WAIT(
        work, tmp_path, gate_now):
    """The same timer an hour out against a 21 s ceiling: the grid IS read
    (the control: a lander that never looked would also run no wait), the
    verdict is CLEAR, nothing waits and no unit state is asked for.
    FAILS on the pre-353 lander, which never reads the grid."""
    land_probe(work, four_inside(work))
    commit_code(work, "a LIGHT change")
    plant_receipt(land_archive(), lint=1, test=10, clock=10)
    d = plant_nightly(tmp_path, elapse=gate_now() + 3600, run=3, prior="failed")

    got, calls = land(work, tmp_path, "LIGHT", LAND_FAKE_TIMERS=str(d))

    out = got.stdout + got.stderr
    assert got.returncode == 0, out
    seen = fake_calls(d)
    assert [c for c in seen if "list-units" in c and "--user" in c], seen
    assert "timers   CLEAR: 0 of 1 in-scope timer(s) elapse inside the 21s" in got.stdout, out
    assert "WAITING  " not in got.stdout, out
    assert not [c for c in seen if "is-active" in c], seen
    assert "wait_on unit" not in got.stdout, out
    assert make_calls(calls) == ["lint", "test"], calls


def test_353_NO_PRIOR_TIMING_IS_A_PRINTED_FALLBACK_AND_NEVER_ZERO(work, tmp_path):
    """An archive with no GATE timings: the ceiling is the stated 5400 s
    FALLBACK, printed, and the land goes on over the (empty) grid.
    FAILS on the pre-353 lander, which prints no ceiling at all."""
    land_probe(work, four_inside(work))
    commit_code(work, "a LIGHT change")

    got, calls = land(work, tmp_path, "LIGHT")

    out = got.stdout + got.stderr
    assert got.returncode == 0, out
    assert "ceiling  5400s FALLBACK -- no receipt under" in got.stdout, out
    assert "timers   CLEAR: 0 of 0 in-scope timer(s) elapse inside the 5400s" in got.stdout, out
    assert make_calls(calls) == ["lint", "test"], calls


def test_353_PUSH_DOCS_NEVER_CONSULTS_THE_GRID_and_land_does(work, tmp_path, gate_now):
    """`--push-docs` runs no suite, so it reads no timer: with a nightly
    planted it makes ZERO `systemctl` calls. The control is `--land` on the
    SAME fake grid, which reads it -- so this arm FAILS on the pre-353 tool,
    where neither route looked and the absence proved nothing."""
    commit_docs(work, "a docs change")
    plant_receipt(land_archive(), lint=1, test=10, clock=10)
    d = plant_nightly(tmp_path, elapse=gate_now() + 3600, run=3, prior="failed")
    import os

    env = {**os.environ, "LAND_FAKE_TIMERS": str(d)}
    got = subprocess.run(
        ["bash", str(SCRIPT), "--push-docs"], capture_output=True, text=True,
        cwd=work, env={**{k: v for k, v in env.items()
                          if k not in ("UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC")},
                       "PUSH_GATE_REPO": str(work), "PUSH_HOLD_DIR": str(work.parent / "hold"),
                       "PYTHONPATH": ""})
    assert got.returncode == 0, got.stdout + got.stderr
    assert fake_calls(d) == [], fake_calls(d)

    land_probe(work, four_inside(work))
    commit_code(work, "a LIGHT change")
    got, _ = land(work, tmp_path, "LIGHT", LAND_FAKE_TIMERS=str(d))
    assert got.returncode == 0, got.stdout + got.stderr
    assert [c for c in fake_calls(d) if "list-units" in c], fake_calls(d)


# ------------------------------------- 433: the listings honour git's exit

#: The one line 432 (3)'s `ls_remote` prints when `git ls-remote` fails.
UNREAD_433 = ("push_take: origin was not read (git ls-remote exit 128): "
              "fatal: unable to access 'origin': Could not resolve host")


def fake_take_433(tmp_path: pathlib.Path, work: pathlib.Path, verb: str,
                  mode: str) -> pathlib.Path:
    """`$PUSH_TAKE_TOOL`: `verb` exits 93 with `UNREAD_433` on stderr (mode
    UNREAD) or prints nothing and exits 0 (mode EMPTY); every other verb is
    the real owner, so the rest of the route runs as it does in the field."""
    fake = tmp_path / f"push_take_{verb}_{mode}.py"
    fake.write_text(NL.join([
        "import runpy, sys",
        f"if sys.argv[1] == {verb!r}:",
        f"    if {mode!r} == 'UNREAD':",
        f"        print({UNREAD_433!r}, file=sys.stderr)",
        "        sys.exit(93)",
        "    sys.exit(0)",
        f"sys.argv[0] = {str(work / 'tools' / 'push_take.py')!r}",
        "runpy.run_path(sys.argv[0], run_name='__main__')",
        ""]))
    return fake


def gate_take_433(work: pathlib.Path, tool: pathlib.Path,
                  *args: str) -> subprocess.CompletedProcess:
    import os

    env = {k: v for k, v in os.environ.items()
           if k not in ("UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC")}
    env.update({"PUSH_HOLD_DIR": str(work.parent / "hold"), "PUSH_BOX": "boxA",
                "PUSH_GATE_REPO": str(work), "PYTHONPATH": "",
                "PUSH_TAKE_TOOL": str(tool)})
    return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True,
                          text=True, cwd=work, env=env)


def journal_433(work: pathlib.Path) -> dict[str, bytes]:
    hold = work.parent / "hold"
    return {p.name: p.read_bytes() for p in sorted(hold.glob("push-takes-*"))}


def test_433_AN_UNREAD_TAKE_LISTING_REFUSES_93_AND_WRITES_NO_JOURNAL(work, tmp_path):
    """432 (3) made `read` exit 93; the gate's `2>/dev/null` and bare `$(...)`
    turned that back into "no takes". `--takes` must now exit 93, print the
    owner's line and the refusal, and leave the sightings journal as it was."""
    seen = gate(work, "--takes")
    assert seen.returncode == 0, seen.stdout + seen.stderr
    before = journal_433(work)
    #: THE DENOMINATOR: a journal that was never written cannot be "unchanged".
    assert before, "the clean read wrote no journal, so the arm below is vacuous"

    got = gate_take_433(work, fake_take_433(tmp_path, work, "read", "UNREAD"), "--takes")

    out = got.stdout + got.stderr
    assert got.returncode == 93, out
    assert UNREAD_433 in out, out
    assert "origin unreadable; no push" in out, out
    assert journal_433(work) == before, "a 93 wrote to the sightings journal"


def test_433_AN_UNREAD_TAKE_LISTING_REFUSES_THE_PUSH_ROUTE(work, tmp_path):
    """The route's reader is `assert_no_take`, through a process substitution
    that drops the exit by construction: driven, so an unread origin cannot
    read as "nobody holds it" and let a docs push through."""
    commit_docs(work, "a docs change")
    before = git(work, "ls-remote", "origin", "refs/heads/main")

    got = gate_take_433(work, fake_take_433(tmp_path, work, "read", "UNREAD"),
                        "--push-docs")

    out = got.stdout + got.stderr
    assert got.returncode == 93, out
    assert UNREAD_433 in out, out
    assert "origin unreadable; no push" in out, out
    assert git(work, "ls-remote", "origin", "refs/heads/main") == before, "it pushed"


def test_433_AN_UNREAD_HOLDERS_LISTING_REFUSES_THE_LAND_93(work, tmp_path):
    """`land_holders` is the lander's whole read: an unread origin must stop
    the land with 93 and the owner's line, never print YIELD none."""
    land_probe(work, four_inside(work))
    commit_code(work, "mine")
    before = origin_main(work)

    got = land337(work, tmp_path, PUSH_TAKE_TOOL=str(
        fake_take_433(tmp_path, work, "holders", "UNREAD")))

    out = got.stdout + got.stderr
    assert got.returncode == 93, out
    assert UNREAD_433 in out, out
    assert "origin unreadable; no push" in out, out
    assert "YIELD none" not in out, out
    assert origin_main(work) == before, "the land pushed past an unread origin"


def test_433_AN_EMPTY_LISTING_AT_EXIT_0_IS_STILL_NO_HOLDS(work, tmp_path):
    """The behaviour that must not change: a read that SUCCEEDED and found
    nothing is no holds, on both readers."""
    takes = gate_take_433(work, fake_take_433(tmp_path, work, "read", "EMPTY"),
                          "--takes")
    assert takes.returncode == 0, takes.stdout + takes.stderr
    assert "origin unreadable" not in takes.stdout + takes.stderr

    land_probe(work, four_inside(work))
    commit_code(work, "mine")
    got = land337(work, tmp_path, PUSH_TAKE_TOOL=str(
        fake_take_433(tmp_path, work, "holders", "EMPTY")))
    out = got.stdout + got.stderr
    assert got.returncode == 0, out
    assert "YIELD none" in out, out
    assert "origin unreadable" not in out, out


# ------------------------------------------ 661: the land's room, temp tree, end
def _df_target(path: pathlib.Path) -> str:
    out = subprocess.run(["df", "--output=target", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return out.splitlines()[-1].strip()


def test_661_A_LAND_WITH_TOO_LITTLE_ROOM_ENDS_REFUSED_IN_ITS_FIRST_SECONDS(work, tmp_path):
    """**2026-11-27: a LIGHT land filled gx10-2's root.** Now its first act is to
    read every filesystem it writes to; under the floor it ends REFUSED at 86,
    naming the filesystem and the figure, with no gate run and nothing made."""
    land_probe(work, four_inside(work))
    commit_code(work, "a LIGHT change")
    roots = tmp_path / "roots"
    roots.mkdir()
    import time as _t
    t0 = _t.monotonic()
    got, calls = land(work, tmp_path, "LIGHT", GATE_ROOM_FREE_BYTES="2000000000",
                      GATE_TMP_ROOTS=str(roots))
    took = _t.monotonic() - t0
    text = got.stdout + got.stderr
    assert got.returncode == 86, text
    assert took < 20, took
    assert f"REFUSED (exit 86): filesystem {_df_target(work)} has 2.0 GB free" in text, text
    assert make_calls(calls) == [], calls
    assert list(roots.iterdir()) == []
    last = got.stdout.strip().splitlines()[-1]
    assert last.startswith("GATE_END gate=land ") and " exit=86 class=REFUSED " in last, last


@pytest.mark.parametrize("red", [None, "test"])
def test_661_THE_LANDS_TEMP_TREE_IS_GONE_AFTER_A_GREEN_AND_A_RED(work, tmp_path, red):
    land_probe(work, four_inside(work))
    commit_code(work, "a LIGHT change")
    roots = tmp_path / "roots"
    roots.mkdir()
    log = tmp_path / "tmpdirs.log"
    extra = {"GATE_ROOM_FREE_BYTES": str(10**15), "GATE_TMP_ROOTS": str(roots),
             "MAKE_TMPDIR_LOG": str(log)}
    if red:
        extra["MAKE_RED"] = red
    got, calls = land(work, tmp_path, "LIGHT", **extra)
    assert got.returncode == (0 if red is None else 10), got.stdout + got.stderr
    seen = set(log.read_text().split())
    assert len(seen) == 1, seen
    tree = pathlib.Path(seen.pop())
    assert tree.parent == roots and tree.name.startswith("hg-ld-"), tree
    assert len(tree.name) <= 13, tree.name  # hg-xx- + a pid of up to 7 digits
    assert not tree.exists(), f"the land left its temp tree {tree}"
    assert list(roots.iterdir()) == []
    last = got.stdout.strip().splitlines()[-1]
    want = ("exit=0 class=GREEN first_red=-" if red is None
            else "exit=10 class=RED first_red=tests/test_x.py::test_red_one")
    assert last.startswith("GATE_END gate=land ") and want in last, last
    gitdir = git(work, "rev-parse", "--absolute-git-dir")
    assert (pathlib.Path(gitdir) / "gate-end.txt").read_text().strip() == last


def test_661_A_LAND_SWEEPS_ITS_OWN_DEAD_TREES_AND_NOTHING_ELSE(work, tmp_path):
    land_probe(work, four_inside(work))
    commit_code(work, "a LIGHT change")
    roots = tmp_path / "roots"
    roots.mkdir()
    p = subprocess.Popen(["true"])
    p.wait()
    stale = roots / f"hg-ld-{p.pid}"
    stale.mkdir()
    import os
    live = roots / f"hg-ld-{os.getpid()}"
    live.mkdir()
    other = roots / f"hg-fg-{p.pid}"
    other.mkdir()
    got, _ = land(work, tmp_path, "LIGHT", GATE_ROOM_FREE_BYTES=str(10**15),
                  GATE_TMP_ROOTS=str(roots))
    assert got.returncode == 0, got.stdout + got.stderr
    assert not stale.exists() and f"stale sweep: removing {stale} " in got.stdout, got.stdout
    assert live.is_dir() and other.is_dir()


# ------------------- 661b-2: a land killed or timed out is never GREEN (2026-11-29)
@pytest.mark.parametrize("how", ["timeout", "sigterm"])
def test_661b_A_LAND_STOPPED_WHILE_IT_WAITS_ON_A_TIMER_IS_WAITED_AND_NON_ZERO(
        work, tmp_path, gate_now, how):
    """**2026-11-29 ~09:14Z, gx10-2: `timeout 60 tools/push_gate.sh --land`** sat
    WAITING on hexapod-nightly-receipt.timer, was Terminated, and printed
    `GATE_END gate=land ... exit=0 class=GREEN` with nothing pushed. A gate
    stopped before its suite ran ends WAITED and non-zero (143 for TERM), the
    temp tree still removed. `timeout` signals the whole group (the incident);
    `sigterm` signals the lander's bash alone, mid-sleep.

    FAILS on the pre-fix hook: the class came from the exit, and a TERM taken
    in the EXIT trap read the last command's 0 as GREEN."""
    import signal
    import time as _t
    land_probe(work, four_inside(work))
    commit_code(work, "a LIGHT change")
    head_before = git(work, "ls-remote", "origin", "refs/heads/main").split()[0]
    plant_receipt(land_archive(), lint=1, test=30, clock=30)
    d = plant_nightly(tmp_path, elapse=gate_now() + 50, run=3, prior="inactive")
    roots = tmp_path / "roots"
    roots.mkdir()
    env, log = land_env(work, tmp_path, "LIGHT", LAND_FAKE_TIMERS=str(d),
                        WAIT_ON_POLL_S="1", PUSH_LAND_TIMER_POLL_S="30",
                        GATE_ROOM_FREE_BYTES=str(10**15), GATE_TMP_ROOTS=str(roots))
    if how == "timeout":
        argv = ["timeout", "--preserve-status", "6", "bash", str(SCRIPT), "--land"]
    else:
        argv = ["bash", str(SCRIPT), "--land"]
    p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, cwd=work, env=env)
    if how == "sigterm":
        deadline = _t.monotonic() + 30
        while _t.monotonic() < deadline and not list(roots.glob("hg-ld-*")):
            _t.sleep(0.1)
        _t.sleep(4)
        p.send_signal(signal.SIGTERM)
    out, err = p.communicate(timeout=60)
    text = out + err
    assert "WAITING  hexapod-nightly-receipt.timer" in out, text
    assert p.returncode == 143, (p.returncode, text)
    last = out.strip().splitlines()[-1]
    assert last.startswith("GATE_END gate=land ") and " exit=143 class=WAITED " in last, last
    assert "class=GREEN" not in text, text
    assert make_calls(log.read_text() if log.exists() else "") == []
    assert list(roots.iterdir()) == [], "the stopped land left its temp tree"
    assert git(work, "ls-remote", "origin", "refs/heads/main").split()[0] == head_before


# --------------------- 661b (E): a land on a box with the recordings omits the replay
def test_661b_A_LAND_ON_A_BOX_WITH_THE_REPLAY_RECORDINGS_PASSES_REPLAY_GATE_0(work, tmp_path):
    """The replay arm needs the engine stopped, so it is FULL's. Where the
    recordings are present it would RUN inside a LIGHT land, beside the live
    engine; `--land` now passes `REPLAY_GATE=0` itself there, and says so."""
    from tests.replay.test_perception_gate import ARCHIVE, SEQUENCES

    land_probe(work, four_inside(work))
    commit_code(work, "a LIGHT change")
    archive = tmp_path / "bench-archive-31"
    for name in SEQUENCES:
        (archive / name).mkdir(parents=True)
    got, calls = land(work, tmp_path, "LIGHT", LAND_REPLAY_ARCHIVE=str(archive))
    assert got.returncode == 0, got.stdout + got.stderr
    assert make_calls(calls) == ["lint", "test REPLAY_GATE=0"], calls
    assert f"replay   recordings at {archive}" in got.stdout, got.stdout
    #: the default is the replay gate's own archive, so the two cannot drift
    src = SCRIPT.read_text(encoding="utf-8")
    assert 'LAND_REPLAY_ARCHIVE:-$HOME/bench-archive/31' in src
    assert ARCHIVE == pathlib.Path("~/bench-archive/31").expanduser()
    for name in SEQUENCES:
        assert name in src.split("land_has_replay_recordings()", 1)[1].split("\n}\n", 1)[0]


def test_661b_A_LAND_WITHOUT_THE_RECORDINGS_RUNS_MAKE_TEST_AS_BEFORE(work, tmp_path):
    land_probe(work, four_inside(work))
    commit_code(work, "a LIGHT change")
    archive = tmp_path / "bench-archive-31"
    archive.mkdir()           # the archive, but neither sequence in it
    got, calls = land(work, tmp_path, "LIGHT", LAND_REPLAY_ARCHIVE=str(archive))
    assert got.returncode == 0, got.stdout + got.stderr
    assert make_calls(calls) == ["lint", "test"], calls
    assert "no replay recordings" in got.stdout, got.stdout


# ------------------------------------------ 818: the land's load rerun, driven
def _load_land(work: pathlib.Path, tmp_path: pathlib.Path, body: str, tag: str,
               **env_extra: str) -> tuple[subprocess.CompletedProcess, pathlib.Path]:
    """A LIGHT land whose `make test` is a REAL `tools/test_shards.py` over a tiny
    target (`tests/test_818_load_rerun.py`'s), the rerun asked for by the gate
    alone: nothing here sets `TEST_SHARDS_LOAD_RERUN`."""
    import shlex
    import sys

    from tests.test_818_load_rerun import ALLOW_ENV, COUNT_ENV, PYTEST, tree

    base = tmp_path / tag
    t = tree(base / "tree", body)
    script = base / "make-test.sh"
    script.write_text(
        "#!/bin/sh" + NL
        + f"exec {shlex.quote(sys.executable)} "
        + shlex.quote(str(REPO / "tools" / "test_shards.py"))
        + f" --pytest {shlex.quote(PYTEST)} --cwd {shlex.quote(str(t))} --shards 1 -- -q" + NL)
    script.chmod(0o755)
    counts = base / "counts"
    env = {"MAKE_TEST_SCRIPT": str(script), COUNT_ENV: str(counts),
           ALLOW_ENV: "818: a nested run inside tests/test_push_gate.py",
           "PYTEST_ADDOPTS": ""}
    env.update(env_extra)
    got, _calls = land(work, tmp_path / tag, "LIGHT", **env)
    return got, counts


def _gate_end(got: subprocess.CompletedProcess) -> str:
    last = got.stdout.strip().splitlines()[-1]
    assert last.startswith("GATE_END gate=land "), last
    return last


def test_818_A_RED_THAT_PASSES_ALONE_IS_GREEN_NAMED_IN_GATE_END_AND_RECORDED(
        work, tmp_path):
    from tests.test_818_load_rerun import FLAKY, FLAKY_ID

    land_probe(work, four_inside(work))
    commit_code(work, "a LIGHT change")
    flakes = tmp_path / "load_flakes.txt"
    got, counts = _load_land(work, tmp_path, FLAKY, "one", LAND_LOAD_FLAKES=str(flakes))
    out = got.stdout + got.stderr
    assert got.returncode == 0, out
    assert (counts / "flaky").read_text() == "4", out
    end = _gate_end(got)
    assert " exit=0 class=GREEN first_red=- " in end, end
    assert " load_flake=test_load.py::test_flaky[out_of_budget] at=" in end, end
    rows = flakes.read_text().splitlines()
    assert len(rows) == 1 and rows[0].split(" ", 1)[1] == FLAKY_ID, rows
    assert f"LOAD FLAKE: {FLAKY_ID} was red under load" in got.stdout, out
    assert "LOAD FLAKE REPEAT" not in got.stdout, out
    #: the same id at the next land: said LOUDLY, the file now holding it twice
    commit_code(work, "another LIGHT change")
    got2, _ = _load_land(work, tmp_path, FLAKY, "two", LAND_LOAD_FLAKES=str(flakes))
    assert got2.returncode == 0, got2.stdout + got2.stderr
    assert (f"LOAD FLAKE REPEAT: {FLAKY_ID} is in {flakes} 2 times now -- seen "
            "before and still not fixed") in got2.stdout.splitlines(), got2.stdout
    assert len(flakes.read_text().splitlines()) == 2


def test_818_ONE_THAT_FAILS_ALONE_ONCE_IS_RED_WITH_FIRST_RED_UNCHANGED(work, tmp_path):
    from tests.test_818_load_rerun import TWICE

    land_probe(work, four_inside(work))
    commit_code(work, "a LIGHT change")
    flakes = tmp_path / "load_flakes.txt"
    before = git(work, "ls-remote", "origin", "refs/heads/main")
    got, counts = _load_land(work, tmp_path, TWICE, "twice", LAND_LOAD_FLAKES=str(flakes))
    out = got.stdout + got.stderr
    assert got.returncode == 10, out
    assert (counts / "twice").read_text() == "3", out
    end = _gate_end(got)
    assert " exit=10 class=RED first_red=test_load.py::test_twice " in end, end
    assert "load_flake=" not in end, end
    assert not flakes.exists()
    assert git(work, "ls-remote", "origin", "refs/heads/main") == before


def test_818_FOUR_RED_IDS_ARE_RED_WITH_NO_RERUN_AT_THE_GATE(work, tmp_path):
    from tests.test_818_load_rerun import FOUR

    land_probe(work, four_inside(work))
    commit_code(work, "a LIGHT change")
    flakes = tmp_path / "load_flakes.txt"
    got, counts = _load_land(work, tmp_path, FOUR, "four", LAND_LOAD_FLAKES=str(flakes))
    out = got.stdout + got.stderr
    assert got.returncode == 10, out
    assert [(counts / f"red_{k}").read_text() for k in range(1, 5)] == ["1"] * 4, out
    assert "test-shards: LOAD RERUN NOT RUN -- 4 red ids" in got.stdout, out
    end = _gate_end(got)
    assert " exit=10 class=RED first_red=test_load.py::test_red_1 " in end, end
    assert "load_flake=" not in end, end
    assert not flakes.exists()


def test_818_THE_FLAKE_FILE_IS_THE_MAIN_CHECKOUTS_AND_IGNORED(work, tmp_path):
    """Unset, the file is `bench/load_flakes.txt` under the MAIN checkout (the
    venv's derivation), and the real repo's `.gitignore` keeps it out of git."""
    from tests.test_818_load_rerun import FLAKY, FLAKY_ID

    land_probe(work, four_inside(work))
    with (work / ".gitignore").open("a") as fh:
        fh.write("/bench/load_flakes.txt" + NL)
    git(work, "add", ".gitignore")
    git(work, "commit", "-q", "-m", "818: the flake file is not part of the tree")
    commit_code(work, "a LIGHT change")
    got, _ = _load_land(work, tmp_path, FLAKY, "derived")
    assert got.returncode == 0, got.stdout + got.stderr
    rows = (work / "bench" / "load_flakes.txt").read_text().splitlines()
    assert [r.split(" ", 1)[1] for r in rows] == [FLAKY_ID], rows
    ignored = subprocess.run(["git", "-C", str(REPO), "check-ignore", "-q",
                              "bench/load_flakes.txt"])
    assert ignored.returncode == 0
