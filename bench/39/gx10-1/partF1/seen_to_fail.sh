#!/usr/bin/env bash
# Task 39 Part F.1 -- the store socket's line limit, seen to fail.
#
# CLAUDE.md: "A check is seen to fail before it is trusted. A checker that
# reads a key the writer does not use passes for ever." So the new assertions
# are run once against input that must fail them -- here, against the pre-fix
# `brain/store/server.py` taken from git at the commit this work started on --
# and the failure is recorded beside the pass.
#
# Nothing in the working tree is modified: the pre-fix module is checked out
# into a scratch copy of the `brain` package and put first on PYTHONPATH.
# No robot contact, no systemd unit touched, no live store opened.
set -u
REPO=/home/ryan/Repos/Hexapod
BASE=${1:?usage: seen_to_fail.sh <git-ref-of-the-prefix-server>}
SCRATCH=$(mktemp -d)
trap 'rm -rf "$SCRATCH"' EXIT

cd "$REPO"
echo "# repo:      $REPO"
echo "# HEAD:      $(git rev-parse --short HEAD)"
echo "# pre-fix server from: $BASE:brain/src/brain/store/server.py"
echo "# python:    $(uv run python -V 2>&1)"
echo "# date -u:   $(date -u +%Y-%m-%dT%H:%M:%SZ)   (this box's own clock)"
echo

cp -r brain/src/brain "$SCRATCH/brain"
git show "$BASE:brain/src/brain/store/server.py" > "$SCRATCH/brain/store/server.py"
echo "# the one file swapped, diff against the fix (bytes: $(wc -c < "$SCRATCH/brain/store/server.py") old vs $(wc -c < brain/src/brain/store/server.py) new):"
diff <(git show "$BASE:brain/src/brain/store/server.py") brain/src/brain/store/server.py > /dev/null \
  && echo "#   IDENTICAL -- the fix is not in the tree, this run proves nothing" \
  || echo "#   differs, as it must"
echo

echo "=================================================================="
echo "RUN 1: the new tests against the PRE-FIX server -- MUST FAIL"
echo "  PYTHONPATH=\$SCRATCH uv run pytest tests/rules/test_store_line_limit.py -p no:randomly -q"
echo "=================================================================="
PYTHONPATH="$SCRATCH" uv run pytest tests/rules/test_store_line_limit.py -p no:randomly -q 2>&1
echo "RUN 1 exit: $?"
echo

echo "=================================================================="
echo "RUN 2: the same tests against the FIXED server -- MUST PASS"
echo "  uv run pytest tests/rules/test_store_line_limit.py -p no:randomly -q"
echo "=================================================================="
uv run pytest tests/rules/test_store_line_limit.py -p no:randomly -q 2>&1
echo "RUN 2 exit: $?"
