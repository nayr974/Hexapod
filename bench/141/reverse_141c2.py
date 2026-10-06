"""REVERSE-APPLY 141 commit 2, piece by piece: does each test reproduce the defect?

Not a mutation audit. Each arm puts one file back to the code that was LIVE before
this commit and runs the test that is meant to catch it. A test that stays green on
the pre-change source is a test of nothing.

Harness rules this obeys (CLAUDE.md): the anchor's count is asserted 1 before the
edit; the baseline is run on the UNMUTATED tree first and the run stops if it is red;
every write drops the module's .pyc and pushes the source mtime forward, because
CPython validates bytecode on whole-second mtime and size and most of these edits
keep the length; and the files are restored and diffed against git at the end.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

#: THE REPO IS DERIVED FROM THIS FILE, NEVER TYPED. `check_live.py:25` hardcodes one
#: box's spelling of the path and has therefore never run on the other (CLAUDE.md,
#: 2026-10-03); this file lives at `<repo>/bench/141/`, so it can say where it is.
#: `sys.argv[1]` overrides it, for a worktree.
REPO = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 \
    else Path(__file__).resolve().parents[2]
PY = REPO / ".venv/bin/python"
assert (REPO / "pyproject.toml").is_file(), f"not a repo root: {REPO}"

ARMS = [
    (
        "initiate registers nothing pending (the INITIATED posterior had no writer)",
        "brain/src/brain/social/bid.py",
        '''            self._pending.append((self._clock() + rows.OUTCOME_WINDOW_S, row,
                                  rows.POSTERIOR_INITIATED))
''',
        "",
        "test_THE_INITIATE_PATH_IS_SCORED_AT_ALL",
    ),
    (
        "outcome_row stamps the literal ANSWERED on every row",
        "brain/src/brain/social/bid.py",
        '''            "posterior": posterior, "window_s": float(window_s),''',
        '''            "posterior": rows.POSTERIOR_ANSWERED, "window_s": float(window_s),''',
        "test_AN_ANSWER_AND_AN_INITIATION_NEVER_POOL",
    ),
    (
        "_welcome_params ignores who (commit 1: every person reads the prior)",
        "brain/src/brain/social/moment.py",
        '''        try:
            return receptivity.posterior(
                self._store, who, receptivity.KIND_INITIATED,
                context=f"rung{int(rung)}")
        except Exception:  # noqa: BLE001 - an unreadable posterior is the shared prior
            log.warning("gate: the initiated posterior could not be read",
                        exc_info=True)
            return PRIOR_ALPHA, PRIOR_BETA
''',
        '''        del who, rung
        return PRIOR_ALPHA, PRIOR_BETA
''',
        "test_THE_GATES_WELCOME_DRAW_READS_THIS_PERSONS_INITIATED_POSTERIOR",
    ),
    (
        "the tick never calls score (Bid.score had no production caller)",
        "brain/src/brain/social/moment.py",
        '''        if self._answerer is not None:
            self.scored += len(self._answerer.score(attentive={
                str(p.get("who")): bool(p.get("attentive"))
                for p in (scene.get("people") or [])
                if isinstance(p, dict) and isinstance(p.get("who"), str)}))
''',
        "",
        "test_THE_TICK_SCORES_AT_ALL_and_after_the_acts",
    ),
    (
        "no plainer answer (the ANSWERED posterior reaches no decision)",
        "brain/src/brain/social/bid.py",
        '''        rung = self._plainer(rung, who, policy_kind=policy_kind)
''',
        "",
        "test_a_LOW_ANSWERED_POSTERIOR_MAKES_THE_ANSWER_PLAINER_AND_NEVER_REFUSES_IT",
    ),
    (
        "record_key strips the prefix instead of reading entities (the invented join)",
        "mind/src/mind/receptivity.py",
        '''    try:
        return people.record_key_for(store, roster_key)
''',
        '''    try:
        return str(roster_key).split(":", 1)[1].lower()
''',
        "test_a_roster_key_resolves_through_ENTITIES_and_never_by_stripping_a_PREFIX",
    ),
    (
        "the fold has no cursor (a catch-up night counts a day twice)",
        "mind/src/mind/receptivity.py",
        '''    if highest != cursor:
        write_state(store, CURSOR_STATE, {"cursor": highest, "at": iso(now)},
                    writer=WRITER)
''',
        "",
        "test_the_fold_is_IDEMPOTENT_because_its_cursor_is_a_ROW_ID",
    ),
    (
        "the fold scans the whole social source instead of the event column",
        "mind/src/mind/receptivity.py",
        '''                "source": SOCIAL_SOURCE, "event": OUTCOME_EVENT,''',
        '''                "source": SOCIAL_SOURCE,''',
        "test_THE_FOLD_READS_OUTCOMES_AND_NOT_ACTS_OR_INITIATE_ROWS",
    ),
    (
        "write_counts MINTS a record for a person who has none (the side door)",
        "mind/src/mind/receptivity.py",
        '''    if not isinstance(roster, dict) or record_slug not in roster:
        return False
    record = roster[record_slug]''',
        '''    if not isinstance(roster, dict):
        return False
    record = roster.setdefault(record_slug, {})''',
        "test_THE_WIPE_THAT_TAKES_A_PERSON_TAKES_WHAT_THE_ROBOT_LEARNED",
    ),
    (
        "the fold windows on ts (the clock-domain crossing 139.3 paid for)",
        "mind/src/mind/receptivity.py",
        '''                "id": {">": highest}}, order="id asc", limit=PAGE)''',
        '''                "id": {">": highest},
                "ts": {">=": iso(now - 86400.0)}}, order="id asc", limit=PAGE)''',
        "test_NOTHING_HERE_READS_A_STAMP_AGAINST_A_WINDOW",
    ),
]

TEST = "tests/rules/test_receptivity.py"


def write(path: Path, text: str) -> None:
    with path.open("w") as fh:
        fh.write(text)
    #: Same-length content at the same whole mtime second serves the PREVIOUS
    #: compile (task 112 C.6). Drop the bytecode and move the source forward.
    for cached in (path.parent / "__pycache__").glob(f"{path.stem}.*.pyc"):
        cached.unlink()
    stamp = time.time() + 10.0
    os.utime(path, (stamp, stamp))


def run(node: str) -> tuple[int, str]:
    out = subprocess.run(
        [str(PY), "-m", "pytest", f"{TEST}::{node}", "-q", "--tb=line", "-p",
         "no:randomly"],
        cwd=REPO, capture_output=True, text=True, env={**os.environ, "PYTHONPATH": ""})
    return out.returncode, out.stdout + out.stderr


print("=== BASELINE on the unmutated tree ===")
for _why, _f, _o, _n, node in ARMS:
    code, out = run(node)
    tail = [ln for ln in out.splitlines() if ln.strip()][-1:]
    print(f"  {'PASS' if code == 0 else 'RED '}  {node}  {tail}")
    if code != 0:
        sys.exit("a failing baseline proves nothing and looks like proving everything")

print("\n=== REVERSE-APPLY ARMS ===")
rows = []
for why, rel, old, new, node in ARMS:
    path = REPO / rel
    src = path.read_text()
    count = src.count(old)
    assert count == 1, f"anchor appears {count} times in {rel}: {why}"
    try:
        write(path, src.replace(old, new, 1))
        code, out = run(node)
    finally:
        write(path, src)
    first = next((ln for ln in out.splitlines() if ln.startswith(("FAILED", "E   "))
                  or "assert" in ln), "")
    verdict = "REPRODUCED" if code != 0 else "*** STILL GREEN ***"
    rows.append((verdict, why, node, first.strip()[:140]))
    print(f"  {verdict}  {why}\n      {node}\n      {first.strip()[:140]}")

print("\n=== files restored? (git diff --stat) ===")
print(subprocess.run(["git", "diff", "--stat", "--", "brain/src/brain/social/bid.py",
                      "brain/src/brain/social/moment.py",
                      "mind/src/mind/receptivity.py"],
                     cwd=REPO, capture_output=True, text=True).stdout or "(no change)")
green = [r for r in rows if r[0] != "REPRODUCED"]
print(f"\n{len(rows) - len(green)} of {len(rows)} reproduced; {len(green)} still green")
