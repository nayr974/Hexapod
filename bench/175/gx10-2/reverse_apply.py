"""TASK 175's reverse-apply: the defect reproduced on the pre-fix constants.

Two arms, each reverting ONE thing and running the committed tests against
it, because a fix's test must reproduce the defect on the pre-fix code and
not merely kill a mutant of the fix.

  A. `ITEMS_PER_SOURCE` 5 -> 20: the cap falls in fetch order again and the
     later sources contribute nothing.
  B. the pacing loop -> the pre-175 unpaced loop: a host that says
     `remaining 0.0` is asked again immediately.

POST-CONDITION on the RESULT, not the attempt: the bytes equal the snapshot
AND `git diff` for the path is byte-identical to what it was BEFORE the arm.
`git diff --quiet` would be wrong here -- the tree is dirty with 175's own
work, and asserting cleanliness would report a perfectly restored file as
broken (task 164's lesson, paid again in 174).
"""

from __future__ import annotations

import pathlib
import subprocess

REPO = pathlib.Path("/home/ryan/repos/Hexapod")
SRC = REPO / "brain/src/brain/integrations/briefing.py"
REL = "brain/src/brain/integrations/briefing.py"


def diff_for(rel: str) -> str:
    return subprocess.run(["git", "diff", "--", rel], cwd=REPO,
                          capture_output=True, text=True, check=True).stdout


def pytest(*selectors: str) -> tuple[int, str]:
    #: NO `-q`: `pyproject.toml` already carries one and a second makes `-qq`,
    #: which suppresses the summary count -- the verdict read that cost four
    #: instrument errors on this box earlier today.
    out = subprocess.run(
        ["uv", "run", "pytest", "tests/rules/test_integrations_briefing_music.py",
         "-p", "no:randomly", "--tb=line", *selectors],
        cwd=REPO, capture_output=True, text=True)
    return out.returncode, out.stdout


def arm(label: str, old: str, new: str, selector: str) -> None:
    snapshot = SRC.read_bytes()
    diff_before = diff_for(REL)
    text = snapshot.decode()
    assert text.count(old) == 1, f"{label}: anchor count {text.count(old)}"
    try:
        SRC.write_text(text.replace(old, new, 1))
        for pyc in (SRC.parent / "__pycache__").glob("briefing.*.pyc"):
            pyc.unlink()
        rc, out = pytest("-k", selector)
    finally:
        SRC.write_bytes(snapshot)
        for pyc in (SRC.parent / "__pycache__").glob("briefing.*.pyc"):
            pyc.unlink()
    count = [ln for ln in out.splitlines() if "passed" in ln or "failed" in ln]
    print(f"--- ARM {label}: exit {rc}")
    print("    " + (count[-1] if count else "NO COUNT LINE -- verdict unreadable"))
    for ln in out.splitlines():
        if ln.startswith("E ") or "AssertionError" in ln:
            print("    " + ln.strip()[:150])
    assert SRC.read_bytes() == snapshot, f"{label}: bytes did not come back"
    assert diff_for(REL) == diff_before, f"{label}: the path's diff changed"
    assert rc != 0, f"{label}: THE DEFECT DID NOT REPRODUCE -- the test does not pin it"
    print(f"    restored: bytes equal snapshot, git diff byte-identical "
          f"({len(diff_before)} chars, dirty before the arm: {bool(diff_before.strip())})")


rc0, out0 = pytest()
base = [ln for ln in out0.splitlines() if "passed" in ln or "failed" in ln]
print(f"=== BASELINE, the tree as it stands: exit {rc0}")
print("    " + (base[-1] if base else "NO COUNT LINE"))
assert rc0 == 0, "the baseline is red; an arm against it would prove nothing"

arm("A -- ITEMS_PER_SOURCE 5 -> 20 (the cap decides content again)",
    "ITEMS_PER_SOURCE = 5", "ITEMS_PER_SOURCE = 20",
    "FIVE_PER_SOURCE or capped_per_source")

arm("B -- the pacing removed (a host saying remaining 0.0 is asked again at once)",
    """            due = host_ready_at.get(host)
            if due is not None and due > elapsed():""",
    """            due = None
            if due is not None and due > elapsed():""",
    "PACES_THE_NEXT_REQUEST or UNPACED_HOST or WALL_CAP")

print("\n=== VERDICT: both defects reproduce on the pre-fix code and the fix closes them ===")
