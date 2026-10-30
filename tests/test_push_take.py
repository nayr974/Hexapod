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
