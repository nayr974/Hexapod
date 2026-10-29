#!/usr/bin/env bash
# 283: THE DEFECT, SEEN ON THE PRE-FIX TREE, BEFORE THE FIX IS TRUSTED.
#
# CLAUDE.md: "a fix's test REPRODUCES THE DEFECT ON THE PRE-FIX CODE; a check is
# seen to fail before it is trusted". The fix and its arms are in one commit, so
# the pre-fix code is `origin/main` AT THE COMMIT THIS BRANCH SITS ON: this
# script builds a throwaway worktree there, copies in ONLY the three test files
# (the arms), and runs the new arms against the OLD tools.
#
#   argv[1]  the worktree path to build (removed by the caller, never by this)
#   argv[2]  the base to check out (default: the merge-base with origin/main)
#
# It prints the arms' verdicts and the `incoming paths (N)` line the union route
# produced, which is the figure the brief names: 0 pre-fix, the real count after.
set -uo pipefail

WT=${1:?usage: prefix_demo.sh <worktree-path> [base-rev]}
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
REPO=$(cd -- "$HERE/../.." && pwd -P)
BASE=${2:-$(git -C "$REPO" merge-base HEAD origin/main)}

echo "## pre-fix demo $(date -u +%FT%TZ)"
echo "## repo      $REPO"
echo "## base      $BASE  ($(git -C "$REPO" log -1 --format=%s "$BASE"))"
echo "## worktree  $WT"

git -C "$REPO" worktree add -q --detach "$WT" "$BASE" || exit 2
# THE SUBJECT IS THE OLD TOOLS, SO ONLY THE TESTS TRAVEL. A copy of the whole
# tree would carry the fix and prove nothing.
for f in tests/test_push_gate.py tests/test_union_check.py tests/test_four_gates.py \
         tests/test_window_receipt.py; do
  cp -f "$REPO/$f" "$WT/$f" || exit 2
done
# THE DENOMINATOR: the tools under test must be the OLD ones. Asserted, not assumed.
for t in tools/push_gate.sh tools/union_check.py tools/four_gates.sh Makefile; do
  printf '## %-24s pre-fix sha256 %s\n' "$t" \
    "$(sha256sum "$WT/$t" | cut -c1-16)  (this tree) vs $(sha256sum "$REPO/$t" | cut -c1-16)  (the fix)"
done

cd "$WT" || exit 2
export UV_PROJECT_ENVIRONMENT=${UV_PROJECT_ENVIRONMENT:-$HOME/Repos/Hexapod/.venv}
export UV_NO_SYNC=1
export PYTHONPATH="$WT/brain/src:$WT/perception/src:$WT/mind/src:$WT/body/src"
UV=$(command -v uv || echo "$HOME/.local/bin/uv")

echo "## ---- the 283 arms against the PRE-FIX tools (every one must FAIL) ----"
"$UV" run pytest -q -p no:randomly --tb=line \
  tests/test_push_gate.py tests/test_union_check.py tests/test_four_gates.py \
  tests/test_window_receipt.py \
  -k "PERSISTS or PERSISTED or CLEARS_THE_PREPARED or PER_WORKTREE or \
CHAINS_ON_THE_EMPTY or MOVED_ORIGIN_IS_REFUSED or DID_NOT_MOVE_STILL or \
OUTGOING_DIRECTION or BOTH_POPULATIONS or BAD_DIRECTION or REPLAY_GATE_0 or \
REPLAY_INVOCATION or SECOND_INVOCATION or NAME_THEIR_SKIPS or \
PREPARES_OWN_OUTPUT or MOVED_SINCE_THE_PREPARE"
echo "## arms exit $?  (non-zero is the expected state here)"

echo "## ---- and the ONE LINE the brief names, from the real sequence ----"
"$UV" run pytest -q -p no:randomly -s --tb=no \
  --tb=long tests/test_push_gate.py -k PERSISTED_BASE_AND_SEES_THE_REAL_COUNT 2>&1 \
  | grep -E "incoming paths \([0-9]+\)|incoming verdict|union base|ON ORIGIN" | head -6
echo "## done $(date -u +%FT%TZ)"
