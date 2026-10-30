"""ONE CLASS ARM: no test or tool claims a particular WORKTREE by spelling its root.

**WHAT IT IS FOR.** `tests/rules/test_324_the_robot_has_a_few_goals_of_its_own.py`
asserted that `brain.mind_loop.loop` had resolved inside the tree under test --
the right assertion, and the only thing that catches a bare `make test` from a
worktree silently testing the LIVE tree. It expressed it as
`source.startswith("<the worktree 324 was built in>")`, so it could only ever
pass in the tree that wrote it: green there, red on origin, on gx10-2, on the
live tree and in every later worktree. gx10-2 measured 2 failed / 31 passed and
every push from that box plus `hexapod-nightly-receipt` was blocked behind it.
The enforcement and the thing enforced drifted apart, with only one of the two
ever checked. `check_live.py:25` was the same fault, and
`tests/test_push_gate.py:196`'s
`test_NO_BOX_PATH_IS_SPELLED_and_the_root_is_DERIVED` is the file-scoped version
of this arm for `push_gate.sh`.

**THE SUBJECT IS A WORKTREE ROOT AND NOT `/home/ryan`.** A wider pattern was
proposed and is wrong by 49 true-positives-by-intent: measured on this tree, any
`/home/ryan` matches 39 lines under `tests/` and 12 under `tools/`, nearly all of
them a parser's own fixture input (`test_box_census.py`'s `ps` lines), an
assertion about a declared unit file (`test_nightly_receipt.py`'s
`WorkingDirectory=`), a deliberate error message, an ssh-key fixture or an
incident citation. None of those is a claim about which tree is running. A
WORKTREE ROOT is, and it is the one spelling that cannot be true on two boxes at
once.

**THE DENOMINATOR IS IN THE VERDICT.** A pattern that matches nothing because it
stopped matching anything reads exactly like a clean tree, so this arm asserts
the files and lines it scanned and the allowlist entries it matched before it
asserts the absence. A zero here is a reading.
"""

from __future__ import annotations

import pathlib
import re

import pytest

#: **A WHOLE-TREE ARM, AND THEREFORE ALWAYS IN `make precheck`'s SET** (brief
#: 340). This file's population is the TREE and not the span: a change ANYWHERE
#: is its input, so no span `tools/span_tests.py` computes ever reaches it, and
#: before 340 that was not hypothetical -- 338's precheck was GREEN on a tree
#: where this arm was already red, and the receipt found it thirteen minutes
#: later. The mark is the DECLARATION and `span_tests.declares_whole_tree` reads
#: it by AST, so it is here and in no list anywhere else.
pytestmark = pytest.mark.whole_tree

ROOT = pathlib.Path(__file__).resolve().parents[1]

#: The scanned population: every `.py` under `tests/` and every tool, which is
#: where a claim about "the tree under test" is made.
TREES = ("tests", "tools")
SUFFIXES = (".py", ".sh")

#: A WORKTREE ROOT on either box: `~/Repos/hexapod-<task>` (gx10-1's named build
#: worktrees) or `~/b<N>/` (the numbered ones this phase uses). Not `~/Repos/Hexapod`,
#: which is the LIVE tree and a legitimate subject for a unit file assertion.
WORKTREE_ROOT = re.compile(r"/home/ryan/(?:Repos/hexapod-|b[0-9]+/)")

#: **THE ALLOWLIST, EACH ENTRY WITH ITS REASON AND EACH REQUIRED TO MATCH.** A
#: dead entry is as misleading as a missing one -- it makes the arm look narrower
#: than it is -- so every key below must match at least one line or this reds.
#: Measured 2026-10-30 on this tree: five lines, and they are the whole of it.
ALLOWED: dict[tuple[str, str], str] = {
    ("tests/test_clock_shift.py", 'f"/home/ryan/b280/wt/'):
        "EXPECTED pytest OUTPUT, as a fixture. These f-strings reconstruct what "
        "the clock-shift gate printed when it ran in the b280 worktree; the "
        "string is the subject of the assertion, not a claim about where this "
        "suite is running, and rewriting it would change the fixture.",
    ("tools/arm_watcher.sh", "ARM_WATCHER ARGV"):
        "A COMMENT citing one incident's literal argv (b272). Prose about what "
        "was observed, in no executable line.",
}


#: **THIS FILE IS EXCLUDED FROM ITS OWN SCAN, AND THAT IS THE RULE AND NOT A
#: CONVENIENCE.** The allowlist above and the pattern's own liveness checks below
#: both spell worktree roots, so a scanner that read itself would report four
#: hits in the file whose job is to have none -- a pattern that can match the
#: searcher, which this repo has paid for four times (2026-10-25: a census that
#: counted its own shell). The exclusion is asserted to remove EXACTLY ONE file,
#: so it cannot quietly grow into a way of hiding a real hit.
SELF = pathlib.Path(__file__).resolve()


def _files() -> list[pathlib.Path]:
    out: list[pathlib.Path] = []
    excluded = 0
    for tree in TREES:
        base = ROOT / tree
        assert base.is_dir(), f"{base} is not a directory; the scan has no subject"
        for path in sorted(base.rglob("*")):
            if not path.is_file() or path.suffix not in SUFFIXES:
                continue
            if path.resolve() == SELF:
                excluded += 1
                continue
            out.append(path)
    assert excluded == 1, f"the self-exclusion removed {excluded} files, not 1"
    return out


def test_NO_WORKTREE_ROOT_IS_SPELLED_under_tests_or_tools():
    """A test or tool that spells one worktree's root can only pass in that tree.

    MUTATION IT REDS ON: put `startswith("/home/ryan/Repos/hexapod-324")` back at
    either of `tests/rules/test_324_the_robot_has_a_few_goals_of_its_own.py`'s two
    sites -- the exact pre-fix code -- and this names the line. Empty the
    allowlist and it names the five legitimate lines instead, so the arm is not
    quietly scoped to nothing.
    """
    files = _files()
    lines_scanned = 0
    hits: list[str] = []
    matched: set[tuple[str, str]] = set()
    for path in files:
        rel = path.relative_to(ROOT).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            lines_scanned += 1
            if not WORKTREE_ROOT.search(line):
                continue
            allowed = [key for key in ALLOWED
                       if key[0] == rel and key[1] in line]
            if allowed:
                matched.update(allowed)
                continue
            hits.append(f"{rel}:{lineno}: {line.strip()}")

    #: **THE DENOMINATOR FIRST.** A zero below is a reading only if there was
    #: something to read: these three numbers are what say so.
    assert len(files) > 100, f"only {len(files)} files scanned"
    assert lines_scanned > 20_000, f"only {lines_scanned} lines scanned"
    assert WORKTREE_ROOT.search("/home/ryan/Repos/hexapod-324/x"), "pattern is dead"
    assert WORKTREE_ROOT.search("/home/ryan/b280/wt/x"), "pattern is dead"
    assert not WORKTREE_ROOT.search("/home/ryan/Repos/Hexapod/x"), \
        "the LIVE tree is not a worktree root and must not match"

    #: No dead allowlist entry: an entry that matches nothing makes this arm look
    #: narrower than it is.
    unmatched = sorted(set(ALLOWED) - matched)
    assert not unmatched, f"allowlist entries matched nothing: {unmatched}"

    assert not hits, (
        f"{len(hits)} worktree-root literal(s) over {len(files)} files / "
        f"{lines_scanned} lines, {len(matched)} allowlisted:\n" + "\n".join(hits))
