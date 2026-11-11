"""`tools/push_take.py`: the ONE tool that enumerates `refs/push-take/`.

**WHY IT EXISTS**, from the seven stalls of 2026-10-30: the ref set is the only
shared state the two boxes have, and three files -- `push_gate.sh`,
`arm_watcher.sh` and every reader by hand -- each parsed it with their own case
arms, their own glob order and their own idea of what "live" meant. Four of the
seven stalls were a reader applying the wrong one of those ideas.

The three forms are enumerated HERE and nowhere else:

    refs/push-take/<box>-<due>                a PUSH lock   (stall 4: unchanged)
    refs/push-take/receipt-<box>-<due>        a LIVE window
    refs/push-take/receipt-done-<box>-<due>   a SPENT marker, never a hold

and the rule that was wrong is the one this file now owns: liveness is the DUE
TIME, never the prefix.
"""

from __future__ import annotations

import pathlib
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOL = REPO / "tools" / "push_take.py"


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["python3", str(TOOL), *args],
                          capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin", "PYTHONPATH": ""})


def classify(ref: str, now: int) -> list[str]:
    got = run("classify", ref, "--now", str(now))
    assert got.returncode in (0, 1), got.stdout + got.stderr
    return got.stdout.split()


# ------------------------------------------------------------ the three forms


def test_THE_THREE_FORMS_ARE_ENUMERATED_IN_ONE_PLACE():
    """A reader asks for the set rather than grepping three files for case arms."""
    got = run("forms")
    assert got.returncode == 0, got.stderr
    assert {"PUSH", "WINDOW", "DONE"} <= set(got.stdout.split()), got.stdout


@pytest.mark.parametrize("ref,form,box", [
    ("refs/push-take/gx10-1-1700000000", "PUSH", "gx10-1"),
    ("refs/push-take/receipt-gx10-2-1700000000", "WINDOW", "gx10-2"),
    ("refs/push-take/receipt-done-gx10-1-1700000000", "DONE", "gx10-1"),
])
def test_THE_FORM_AND_THE_BOX_ARE_READ_FROM_THE_NAME(ref, form, box):
    """**DONE-FIRST AND THE DUE OFF THE TAIL, because a box name CONTAINS a
    dash.** `gx10-1` comes back as `gx10` from any naive split, and the verdict
    would be filed under a box that does not exist."""
    state, got_form, got_box, due, *_ = classify(ref, 1699999999)
    assert (got_form, got_box, due) == (form, box, "1700000000")


# ------------------------------------------------------- liveness is the DUE


def test_A_SPENT_DONE_REF_IS_NEVER_A_HOLD_NOT_EVEN_BEFORE_ITS_DUE():
    """Stalls 1, 2 and 3. A finished receipt cannot be retaken for nothing
    either -- there is nothing left to take -- so the cost the yield rule is
    about has already been paid. Not a hold at ANY time, which is why this
    asks a minute BEFORE the due and not after it."""
    state, *_ = classify("refs/push-take/receipt-done-gx10-1-1700000000", 1699999940)
    assert state == "SPENT"


def test_A_WINDOW_IS_LIVE_UNTIL_ITS_DUE_PLUS_FIFTEEN_MINUTES():
    ref = "refs/push-take/receipt-gx10-1-1700000000"
    assert classify(ref, 1700000000 - 1)[0] == "LIVE"
    assert classify(ref, 1700000000 + 899)[0] == "LIVE"
    assert classify(ref, 1700000000 + 901)[0] == "DEAD"


def test_A_PUSH_LOCK_GETS_NO_GRACE_AT_ALL():
    """**STALL 4 WORKED AND IS NOT TOUCHED.** The push lock is 900 s long by
    its own name and clears in seconds in practice; a grace on top would hold
    origin for a push that ended a quarter of an hour ago."""
    ref = "refs/push-take/gx10-1-1700000000"
    assert classify(ref, 1699999999)[0] == "LIVE"
    assert classify(ref, 1700000001)[0] == "DEAD"


def test_A_DUE_EQUALS_FORM_IN_THE_NAME_IS_READ_AS_THE_DUE():
    """The amendment's own words: "the due time recorded IN the ref (its blob
    or its name carrying `due=<epoch>`)". The bare trailing number stays
    readable, so every ref written before today still parses."""
    state, form, box, due, *_ = classify(
        "refs/push-take/receipt-gx10-2-due=1700000000", 1699999999)
    assert (form, box, due, state) == ("WINDOW", "gx10-2", "1700000000", "LIVE")


def test_AN_UNREADABLE_TAIL_IS_SAID_AND_IS_NOT_A_ZERO():
    """A name whose tail does not parse was `continue`d by the old shell
    parser: INVISIBLE to the refusal AND to the sweep, which is a hold that
    holds nothing and reads exactly like the absence it replaces."""
    state, form, box, due, *_ = classify(
        "refs/push-take/receipt-gx10-2-gates312a", 1700000000)
    assert state == "UNREADABLE", (state, form, box, due)
    assert due == "none"


def test_A_REF_OUTSIDE_THE_NAMESPACE_IS_REFUSED_AND_NOT_GUESSED_AT():
    got = run("classify", "refs/heads/main", "--now", "1700000000")
    assert got.returncode == 2, got.stdout + got.stderr


# ==================== BRIEF 337: THE LANDER'S OWN QUESTION ==================
#
# **A SECOND NAMED QUESTION IN THE ONE PARSER, NOT A SECOND PARSER.** `read`
# and `classify` answer "is this a hold against a PUSH ROUTE" and are
# unchanged, because gx10-1's agents branch on what they produce (exit 14 and
# the sweep). `holders` answers "must a LAND wait", and the two differ on
# exactly one form: a peer `receipt-done-*` INSIDE its due is a HOLD to a land,
# because the publishing push now swaps that ref for its push lock in ONE ref
# update -- so a done ref still at origin means a green whose push HAS NOT
# BEGUN, which is not the object 312's stalls were about.
#
# These arms are driven against a REAL bare remote, so every listing, swap and
# release is a real ref update: a unit test over the verdict function would
# prove the arithmetic and not the reading.


@pytest.fixture()
def remote(tmp_path):
    """A bare remote and a clone, with one commit, as the two boxes share."""
    bare = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-q", "-b", "main", str(bare)],
                   check=True, capture_output=True)
    w = tmp_path / "w"
    subprocess.run(["git", "clone", "-q", str(bare), str(w)], check=True,
                   capture_output=True)
    for k, v in (("user.email", "t@example.invalid"), ("user.name", "t"),
                 ("commit.gpgsign", "false")):
        subprocess.run(["git", "-C", str(w), "config", k, v], check=True,
                       capture_output=True)
    (w / "f").write_text("one\n")
    subprocess.run(["git", "-C", str(w), "add", "-A"], check=True,
                   capture_output=True)
    subprocess.run(["git", "-C", str(w), "commit", "-q", "-m", "base"],
                   check=True, capture_output=True)
    subprocess.run(["git", "-C", str(w), "push", "-q", "origin", "HEAD:main"],
                   check=True, capture_output=True)
    return w


def plant(w: pathlib.Path, ref: str) -> str:
    subprocess.run(["git", "-C", str(w), "push", "-q", "origin", f"HEAD:{ref}"],
                   check=True, capture_output=True)
    return ref


def refs_at(w: pathlib.Path) -> list[str]:
    out = subprocess.run(["git", "-C", str(w), "ls-remote", "origin",
                          "refs/push-take/*"], capture_output=True, text=True)
    return sorted(ln.split()[1] for ln in out.stdout.splitlines() if ln.strip())


def holders(w: pathlib.Path, box: str, now: int) -> dict[str, list[str]]:
    got = subprocess.run(["python3", str(TOOL), "holders", "--box", box,
                          "--repo", str(w), "--now", str(now)],
                         capture_output=True, text=True,
                         env={"PATH": "/usr/bin:/bin", "PYTHONPATH": ""})
    assert got.returncode == 0, got.stdout + got.stderr
    rows = {}
    for line in got.stdout.splitlines():
        fields = line.split()
        rows[fields[-1]] = fields[:-1]
    return rows


NOW = 1700000000


def test_337_HOLDERS_TELLS_THE_FOUR_STATES_A_LAND_CAN_SEE_APART(remote):
    """**THE FOUR STATES, AND THE ONE THAT CHANGED.**

    A land about to push sees exactly one of: a live `receipt-*` (gates
    running), a `receipt-done-*` inside its due (green, unpushed, its push not
    yet begun), a bare lock (a push in flight, seconds), or nothing. The third
    column of this arm is the amendment: under 312 a done ref was SPENT at
    EVERY instant and held nothing, which was right while a done ref could
    outlive the push it was taken for -- `swap` ends that, so a done ref at
    origin means a push that HAS NOT BEGUN.
    """
    live_window = plant(remote, f"refs/push-take/receipt-boxB-{NOW + 600}")
    grace_window = plant(remote, f"refs/push-take/receipt-boxB-{NOW - 600}")
    dead_window = plant(remote, f"refs/push-take/receipt-boxB-{NOW - 1200}")
    done_inside = plant(remote, f"refs/push-take/receipt-done-boxB-{NOW + 300}")
    done_past = plant(remote, f"refs/push-take/receipt-done-boxB-{NOW - 1}")
    lock = plant(remote, f"refs/push-take/boxB-{NOW + 60}")
    dead_lock = plant(remote, f"refs/push-take/boxB-{NOW - 1}")
    mine_window = plant(remote, f"refs/push-take/receipt-boxA-{NOW + 600}")
    mine_done = plant(remote, f"refs/push-take/receipt-done-boxA-{NOW + 600}")
    unreadable = plant(remote, "refs/push-take/receipt-boxB-gates337")

    rows = holders(remote, "boxA", NOW)

    assert rows[live_window][0] == "HOLD", rows[live_window]
    #: THE WINDOW KEEPS ITS 900 s GRACE, the inter-box rule's own number, and
    #: the `until` field is what a caller adds its margin to.
    assert rows[grace_window][:1] == ["HOLD"] and \
        rows[grace_window][4] == str(NOW - 600 + 900)
    assert rows[dead_window][0] == "DEAD"
    assert rows[done_inside][0] == "HOLD", rows[done_inside]
    #: ABANDONED AND NOT DEAD, because the two are different sentences to a
    #: reader: this one is the state a human says out loud.
    assert rows[done_past][0] == "ABANDONED", rows[done_past]
    assert rows[lock][0] == "HOLD"
    assert rows[dead_lock][0] == "DEAD"
    #: THE BOX'S OWN REFS HOLD NOTHING AGAINST THE BOX, both forms.
    assert rows[mine_window][0] == "MINE" and rows[mine_done][0] == "MINE"
    assert rows[unreadable][0] == "UNREADABLE", rows[unreadable]
    #: AND `read` IS UNTOUCHED: the push routes and gx10-1's agents still get
    #: SPENT for a done ref at every instant.
    old = subprocess.run(["python3", str(TOOL), "read", "--repo", str(remote),
                          "--now", str(NOW)], capture_output=True, text=True,
                         env={"PATH": "/usr/bin:/bin", "PYTHONPATH": ""})
    assert f"SPENT DONE {done_inside}" in old.stdout, old.stdout


def test_337_HOLDERS_PRINTS_NO_SHA_SO_THE_LANDER_CANNOT_RESOLVE_ONE(remote):
    """**THE STRUCTURAL HALF OF "THERE IS NO ANCESTRY TEST".**

    An earlier 337 compared a done ref's target to `origin/main`. That is
    deleted: `--push-docs-union` composes a NEW commit over the peer's docs, so
    neither the sha nor the tree matches what lands (gx10-1's done ref pointed
    at d573a623 / tree d0c1b7da and what landed was 295a868c / tree f0418853),
    and the test reads "unlanded for ever" after every union push. A reader
    that is never handed an object cannot resolve one by accident -- and
    `ls-remote` gives a sha but `--is-ancestor` needs the OBJECT, so a reader
    that wanted one would have to fetch, which would show up as a fetch.
    """
    import re

    plant(remote, f"refs/push-take/receipt-done-boxB-{NOW + 300}")
    got = subprocess.run(["python3", str(TOOL), "holders", "--box", "boxA",
                          "--repo", str(remote), "--now", str(NOW)],
                         capture_output=True, text=True,
                         env={"PATH": "/usr/bin:/bin", "PYTHONPATH": ""})
    assert got.returncode == 0, got.stderr
    assert got.stdout.strip(), "nothing was listed, so the absence proves nothing"
    assert not re.search(r"\b[0-9a-f]{40}\b", got.stdout), got.stdout
    #: AND THE CONTROL: `read`, the other reader, DOES carry the sha -- so the
    #: absence above is this verb's shape and not an empty remote.
    other = subprocess.run(["python3", str(TOOL), "read", "--repo", str(remote),
                            "--now", str(NOW)], capture_output=True, text=True,
                           env={"PATH": "/usr/bin:/bin", "PYTHONPATH": ""})
    assert re.search(r"\b[0-9a-f]{40}\b", other.stdout), other.stdout


def test_337_SWAP_RELEASES_AND_TAKES_IN_ONE_REF_UPDATE(remote):
    """**THE HOLE THIS CLOSES WAS MEASURED**: 2026-10-30 22:01:08Z, an empty
    `refs/push-take/` read while gx10-1's push was 17 seconds into flight,
    because the done ref was deleted and the lock taken as two pushes. Presence
    can only be the whole condition if there is no instant with neither.
    """
    done = plant(remote, f"refs/push-take/receipt-done-boxA-{NOW + 300}")
    sha = subprocess.run(["git", "-C", str(remote), "rev-parse", "HEAD"],
                         capture_output=True, text=True).stdout.strip()

    got = subprocess.run(["python3", str(TOOL), "swap", done, "--form", "push",
                          "--box", "boxA", "--due", str(NOW + 900),
                          "--sha", sha, "--repo", str(remote)],
                         capture_output=True, text=True,
                         env={"PATH": "/usr/bin:/bin", "PYTHONPATH": ""})

    assert got.returncode == 0, got.stdout + got.stderr
    assert got.stdout.strip() == f"refs/push-take/boxA-{NOW + 900}"
    assert refs_at(remote) == [f"refs/push-take/boxA-{NOW + 900}"], refs_at(remote)


def test_337_A_FAILED_SWAP_LEAVES_THE_DONE_REF_STANDING(remote):
    """Every failure holds origin TOO LONG, which is the safe direction; the
    opposite failure -- releasing the old and failing to create the new -- is
    the gap itself. `restamp_window`'s own rule, one state along.

    **AND IT IS THE TRANSACTION THAT IS ASSERTED HERE, not a return code.**
    The take half is driven red (a sha no object store has), and the release
    half, which would have succeeded on its own, is rejected WITH it: the
    remote reports `unpacker error` on BOTH refspecs and the namespace is
    exactly as it was. `0 * 40` was the first spelling of this arm and it
    PASSED FOR THE WRONG REASON -- the zero sha is git's own DELETE, so the
    swap returned 0 and took both refs out.
    """
    done = plant(remote, f"refs/push-take/receipt-done-boxA-{NOW + 300}")

    got = subprocess.run(["python3", str(TOOL), "swap", done, "--form", "push",
                          "--box", "boxA", "--due", str(NOW + 900),
                          "--sha", "1" * 40, "--repo", str(remote)],
                         capture_output=True, text=True,
                         env={"PATH": "/usr/bin:/bin", "PYTHONPATH": ""})

    assert got.returncode == 1, got.stdout + got.stderr
    assert refs_at(remote) == [done], refs_at(remote)


def test_337_SWAP_REFUSES_A_REF_OUTSIDE_THE_NAMESPACE(remote):
    """The same guard `release` has, for the same reason: a release by shape
    would take out a live sibling in a shared namespace."""
    got = subprocess.run(["python3", str(TOOL), "swap", "refs/heads/main",
                          "--form", "push", "--box", "boxA", "--due",
                          str(NOW + 900), "--sha", "HEAD", "--repo", str(remote)],
                         capture_output=True, text=True,
                         env={"PATH": "/usr/bin:/bin", "PYTHONPATH": ""})
    assert got.returncode == 2, got.stdout + got.stderr
    #: THE REASON, AND NOT ONLY THE NUMBER: a verb this tool does not have also
    #: exits 2, so the refusal has to NAME the namespace to be evidence that
    #: the guard refused rather than the argument parser.
    assert "refs/push-take" in got.stderr, got.stderr
    assert refs_at(remote) == [], refs_at(remote)


# ------------------------------------------- 432 (3): an unread remote refuses
#
# Brief 432 (3): `ls_remote` honours git's exit. A non-zero exit is a refusal
# that names the remote and the error's first line, exit 93, NEVER an empty
# listing: an unreachable origin read as "no refs" is a push let through a
# window. Driven with a fake failing `git` first on PATH, and with a remote
# that is a missing local path; neither touches a network or origin.


def fake_git(tmp_path: pathlib.Path) -> dict[str, str]:
    """A `git` that fails the way an unreachable origin does."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    git = bin_dir / "git"
    git.write_text("#!/bin/sh\n"
                   "echo \"fatal: unable to access 'https://unreachable.invalid/': "
                   "Could not resolve host\" >&2\n"
                   "echo 'second line of the error' >&2\n"
                   "exit 128\n")
    git.chmod(0o755)
    return {"PATH": f"{bin_dir}:/usr/bin:/bin", "PYTHONPATH": ""}


@pytest.mark.parametrize("verb", [["read"], ["holders", "--box", "boxA"]])
def test_432_A_FAILING_GIT_IS_A_REFUSAL_WITH_EXIT_93_NOT_AN_EMPTY_LIST(tmp_path, verb):
    got = subprocess.run(["python3", str(TOOL), *verb, "--repo", str(tmp_path),
                          "--remote", "origin", "--now", str(NOW)],
                         capture_output=True, text=True, env=fake_git(tmp_path))
    assert got.returncode == 93, got.stdout + got.stderr
    assert got.stdout == "", "a refusal prints no listing"
    err = got.stderr.strip().splitlines()
    assert len(err) == 1, err
    assert "origin" in err[0] and "Could not resolve host" in err[0], err
    assert "second line" not in got.stderr, "the error's FIRST line only"


def test_432_LS_REMOTE_RAISES_ON_AN_UNREADABLE_REMOTE(remote, tmp_path):
    """The library reader itself: a remote that is a missing local path."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("push_take_432", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    missing = str(tmp_path / "no-such-origin.git")
    with pytest.raises(mod.RemoteUnread) as got:
        mod.ls_remote(remote, missing)
    assert got.value.exit_code == 93
    assert missing in str(got.value) and "\n" not in str(got.value), str(got.value)
    assert mod.ls_remote(remote, "origin") == [], "a READABLE empty namespace is []"
