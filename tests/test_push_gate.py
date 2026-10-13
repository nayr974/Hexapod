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

import pathlib
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tools" / "push_gate.sh"
NL = chr(10)


def git(cwd: pathlib.Path, *args: str) -> str:
    out = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    assert out.returncode == 0, f"git {args}: {out.stderr}"
    return out.stdout.strip()


def gate(work: pathlib.Path, *args: str) -> subprocess.CompletedProcess:
    """The script, with its repo root pointed at the fixture by the documented override."""
    import os

    return subprocess.run(
        ["bash", str(SCRIPT), *args], capture_output=True, text=True,
        cwd=work, env={**os.environ, "PUSH_GATE_REPO": str(work), "PYTHONPATH": ""})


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
    #: THE REAL DENOMINATOR GUARD, satisfied rather than dodged: union_check exits 2
    #: below 50 tracked files under tests/ or tools/.
    for i in range(55):
        (w / "tools" / f"filler_{i:02d}.py").write_text(f"X = {i}" + NL)
    (w / "docs").mkdir()
    (w / "docs" / "note.md").write_text("one" + NL)
    for pkg in ("brain", "mind", "perception", "body", "tests", "deploy", "prompts"):
        (w / pkg).mkdir()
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
