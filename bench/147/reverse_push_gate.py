"""Drive every refusal in `tools/push_gate.sh` to FAILURE, then restore.

Same harness rules as bench/141 and bench/142: the baseline runs on the unmutated file
first and the run stops if it is red (a failing baseline proves nothing and looks like
proving everything); each anchor's count is asserted 1 before the edit; the file is
restored and diffed identical after.

No `.pyc` handling here -- the subject is a shell script, which is read fresh on every
invocation, so the same-second bytecode trap does not apply.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 \
    else Path(__file__).resolve().parents[2]
assert (REPO / "pyproject.toml").is_file(), f"not a repo root: {REPO}"
PY = REPO / ".venv/bin/python"
assert PY.is_file(), f"no interpreter at {PY}"
SCRIPT = REPO / "tools" / "push_gate.sh"
NL = chr(10)
TEST = "tests/test_push_gate.py"

ARMS = [
    ("the receipted-tree equality check is gone",
     '''  test "$have" = "$want" || {
    say "REFUSING: the tree has moved since the receipt. receipted $want, now $have"; exit 4; }
''', "",
     "test_A_WRONG_RECEIPTED_TREE_IS_REFUSED"),
    ("the CODE push does not check the tree is clean",
     '''  test -n "$want" || { say "usage: $0 --push <receipted-tree-id>"; exit 2; }
  assert_clean
''',
     '''  test -n "$want" || { say "usage: $0 --push <receipted-tree-id>"; exit 2; }
''',
     "test_A_DIRTY_TREE_IS_REFUSED"),
    ("origin moving under the receipt is not checked",
     '''  git merge-base --is-ancestor origin/main HEAD || {
    say "REFUSING: origin/main is not an ancestor of HEAD -- it moved; re-prepare and re-receipt"
    exit 5; }
''', "",
     "test_ORIGIN_MOVING_UNDER_A_RECEIPT_IS_REFUSED"),
    ("the code subtrees are printed but never asserted",
     '  test "$bad" -eq 0 || { say "REFUSING: $bad code subtree(s) moved'
     ' since the receipt"; exit 6; }' + NL, "",
     "test_A_MOVED_CODE_SUBTREE_REFUSES_THE_UNION_ROUTE"),
    ("the incoming verdict is printed but does not gate the union route",
     '  test "$inc" -eq 0 || { say "REFUSING: the incoming span is not'
     ' docs-only; retake the receipt"; exit 5; }' + NL, "",
     "test_CODE_IN_THE_INCOMING_SPAN_REFUSES_THE_UNION_ROUTE"),
    ("the outgoing verdict does not gate the no-receipt docs push",
     '  test "$out" -eq 0 || { say "REFUSING: this push is not docs-only,'
     ' or something reads what it changes"; exit 4; }' + NL, "",
     "test_A_CODE_PATH_REFUSES_THE_NO_RECEIPT_DOCS_PUSH"),
    ("the union lint does not gate",
     '''  make lint >/dev/null 2>&1 || { say "UNION LINT RED"; exit 7; }
  say "union lint 0"
  git merge-base --is-ancestor origin/main HEAD || { say "REFUSING: origin moved again"; exit 5; }
''',
     '''  say "union lint 0"
''',
     "test_A_RED_UNION_LINT_REFUSES_THE_UNION_ROUTE"),
    # THE ONE THAT TESTS THE OUTCOME RULE: the push is a no-op and the script must still
    # refuse, because the verdict is `merge-base --is-ancestor` after a fetch and never
    # the push's own exit (`git push --quiet | tail` once printed "push exit 0" on a
    # push rejected as 3 behind).
    ("the push silently does nothing and the script must still refuse",
     '''  git push --quiet origin HEAD:main || { say "PUSH REJECTED"; exit 8; }
  verify_at_origin
}

do_push_docs_union''',
     '''  true || { say "PUSH REJECTED"; exit 8; }
  verify_at_origin
}

do_push_docs_union''',
     "test_THE_CODE_PUSH_LANDS_AND_IS_VERIFIED_AT_ORIGIN"),
]


def run(node: str) -> tuple[int, str]:
    out = subprocess.run(
        [str(PY), "-m", "pytest", f"{TEST}::{node}", "-q", "--tb=line",
         "-p", "no:randomly"],
        cwd=REPO, capture_output=True, text=True,
        env={"PATH": "/usr/bin:/bin", "HOME": str(Path.home()), "PYTHONPATH": ""})
    return out.returncode, out.stdout + out.stderr


print("=== BASELINE ===")
for _why, _o, _n, node in ARMS:
    code, out = run(node)
    print(f"  {'PASS' if code == 0 else 'RED '}  {node}")
    if code != 0:
        print(out[-1200:])
        sys.exit("a failing baseline proves nothing and looks like proving everything")

print()
print("=== ARMS ===")
orig = SCRIPT.read_text()
green = 0
for why, old, new, node in ARMS:
    n = orig.count(old)
    assert n == 1, f"anchor appears {n} times, not once: {why}"
    try:
        SCRIPT.write_text(orig.replace(old, new, 1))
        code, out = run(node)
    finally:
        SCRIPT.write_text(orig)
    first = next((ln for ln in out.splitlines()
                  if ln.startswith(("FAILED", "E   ")) or "assert" in ln), "")
    verdict = "REPRODUCED" if code != 0 else "*** STILL GREEN ***"
    if code == 0:
        green += 1
    print(f"  {verdict}  {why}")
    print(f"      {first.strip()[:130]}")

assert SCRIPT.read_text() == orig, "the script was not restored"
print()
print("restored identical:", SCRIPT.read_text() == orig)
print(f"{len(ARMS) - green} of {len(ARMS)} reproduced; {green} still green")
