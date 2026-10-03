"""TASK 139.2b: no module-level constant is assigned twice in the tracked tree.

WHY THIS EXISTS. `brain/social/rows.py` declared `ACT_KEYS` TWICE, 60 lines apart, with
identical contents. Nothing was broken and the two could not diverge visibly -- but the LAST
assignment wins in Python, so the copy carrying the explanatory comment was the dead branch,
and an edit to the documented declaration would have vanished with nothing failing. That is
worse than a pair that disagrees at runtime, which at least shows up somewhere.

It is the same family as `perception/row_keys.py`'s three copies of `"no_event_line"` and
`"model_none"` (gx10-1, 2026-10-03), where a comment claiming "named once so a reader and a
writer spell them alike" was false of the very pair it sat above. A key set or a wire value
with two definitions is the two-spellings fault; this test is the structural half of it, and
`test_row_keys.py` holds the cross-module half.

THE POPULATION, and why it is drawn this way:

* **tracked `.py` files** (`git ls-files`), never a walk of the disk: a gate's population is
  a property of the repository, or it differs between the boxes (CLAUDE.md, the shadow-lint
  incident, where two untracked ROS2 artefacts made one commit green on the box that wrote
  the tool and red on the other).
* **`bench/**` is EXCLUDED.** Those are frozen records of runs rather than code anyone
  maintains, and a structural rule over them would either force an edit to a record or earn
  a permanent exclusion list nobody re-derives. Two such files exist today
  (`bench/110/gx10-1/classify4.py`'s `STOP`, `bench/94/gx10-1/style_bench_r3.py`'s `CARD`)
  and they are named here so the exclusion is a stated fact rather than a silence.
* **`__all__` is excluded BY NAME, with its reason**: `brain/social/scene.py` assigns it
  twice on purpose -- the first carries `# extended below` and the second is a superset --
  which is a documented idiom rather than a shadowed constant.
* **Only `tree.body`**, so a constant defined twice inside a module-level `if` or
  `try/except ImportError` (a FALLBACK definition, which is legitimate) is deliberately not
  seen. Stated rather than silently relied on: a scan that walked into those branches would
  need excluding by shape, and this one answers a narrower question honestly.
"""

from __future__ import annotations

import ast
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

#: Assigned twice on purpose, by name and with the reason (see the docstring).
DELIBERATE = {"__all__"}

#: The two bench scripts the exclusion covers today, recorded so the exclusion is
#: checkable rather than a blanket somebody has to trust.
KNOWN_BENCH_DUPLICATES = {
    "bench/110/gx10-1/classify4.py": "STOP",
    "bench/94/gx10-1/style_bench_r3.py": "CARD",
}


def _tracked_py() -> list[str]:
    out = subprocess.run(["git", "ls-files", "*.py"], cwd=REPO,
                         capture_output=True, text=True, check=True).stdout.split()
    return out


def _module_level_duplicates(path: Path) -> dict[str, list[int]]:
    """Module-level CONSTANT names assigned more than once, with their line numbers."""
    try:
        tree = ast.parse(path.read_text(encoding="utf8", errors="replace"))
    except SyntaxError:
        return {}
    seen: dict[str, list[int]] = {}
    for node in tree.body:
        names: list[str] = []
        if isinstance(node, ast.Assign):
            names = [t.id for t in node.targets if isinstance(t, ast.Name)]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names = [node.target.id]
        for name in names:
            if name.isupper() and name not in DELIBERATE:
                seen.setdefault(name, []).append(node.lineno)
    return {n: lines for n, lines in seen.items() if len(lines) > 1}


def test_no_module_level_constant_is_assigned_twice():
    """The whole tracked tree outside `bench/`, which is 1,300-odd files and seconds."""
    found: dict[str, dict[str, list[int]]] = {}
    checked = 0
    for rel in _tracked_py():
        if rel.startswith("bench/"):
            continue
        checked += 1
        dupes = _module_level_duplicates(REPO / rel)
        if dupes:
            found[rel] = dupes
    #: THE DENOMINATOR IS ASSERTED, because a checker whose population silently went to
    #: zero reports clean for ever (CLAUDE.md: a grep over a file that does not exist
    #: returns 0, reported clean three times).
    #: 558 today, of 1,323 tracked `.py`, the remaining 765 being under `bench/`. The floor
    #: is deliberately well under today's figure: its job is to catch a population that
    #: COLLAPSED (a moved tree, a broken `ls-files`, an exclusion that swallowed everything),
    #: not to pin a count that grows every week.
    assert checked > 400, f"only {checked} files checked; the population is wrong"
    assert not found, f"module-level constants assigned twice: {found}"


def test_the_CHECK_ITSELF_catches_a_planted_duplicate(tmp_path):
    """Seen to fail before it is trusted. A planted file with one name assigned twice."""
    planted = tmp_path / "planted.py"
    planted.write_text("A_KEY = frozenset({'x'})\nB = 1\nA_KEY = frozenset({'y'})\n")
    assert _module_level_duplicates(planted) == {"A_KEY": [1, 3]}

    #: AND A LOWERCASE name is not a constant, so the rule does not fire on it.
    lower = tmp_path / "lower.py"
    lower.write_text("thing = 1\nthing = 2\n")
    assert _module_level_duplicates(lower) == {}


def test_the_deliberate_exclusions_are_STILL_the_shape_they_were_excluded_for():
    """An exclusion with its reason is re-derivable; one nobody re-checks is a silence.

    `scene.py`'s two `__all__` must still be the documented idiom (the first carrying
    `extended below`, the second a superset), and the two bench duplicates must still be
    the names recorded above -- if either changes, the exclusion needs re-deciding rather
    than inheriting.
    """
    scene = (REPO / "brain/src/brain/social/scene.py").read_text()
    assert scene.count("__all__ = ") == 2
    assert "# extended below" in scene
    from brain.social import scene as scene_mod
    first = ["HOOK_NAME", "HOOK_TABLES", "SceneFeed", "register"]
    assert set(first) <= set(scene_mod.__all__), "the second __all__ is not a superset"

    for rel, name in KNOWN_BENCH_DUPLICATES.items():
        path = REPO / rel
        if not path.exists():
            pytest.skip(f"{rel} is gone; the exclusion's example needs re-deriving")
        assert name in _module_level_duplicates(path), (
            f"{rel} no longer duplicates {name}: re-derive whether bench/ still needs "
            "excluding, rather than keeping an exclusion nobody has checked")
