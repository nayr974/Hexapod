#!/usr/bin/env bash
# 298: run the one arm in the worktree, both ways, short output.
# usage: one_arm.sh <worktree> <set|unset>
set -u
WT="$1"; MODE="$2"
export UV_PROJECT_ENVIRONMENT=/home/ryan/Repos/Hexapod/.venv
export UV_NO_SYNC=1
export PYTHONPATH="$WT/brain/src:$WT/perception/src:$WT/mind/src:$WT/body/src"
T='tests/test_four_gates.py::test_THE_MAKEFILE_IS_WHAT_DROPS_THE_SECOND_INVOCATION_and_only_the_second'
cd "$WT" || exit 9
if [ "$MODE" = set ]; then
  export REPLAY_GATE=0
  export MAKEFLAGS=" --no-print-directory -- REPLAY_GATE=0"
  echo "## ARM: REPLAY_GATE=0 and MAKEFLAGS carrying the override (the receipt's LIGHT shape)"
else
  unset REPLAY_GATE MAKEFLAGS MFLAGS MAKELEVEL
  echo "## ARM: the name unset (a bare hand run)"
fi
echo "## tree $(git -C "$WT" rev-parse HEAD) | env REPLAY_GATE=${REPLAY_GATE:-<unset>} MAKEFLAGS=[${MAKEFLAGS:-<unset>}]"
uv run python -c "import brain,sys;print('IMPORT-SITE brain',brain.__file__)"
uv run pytest -q -p no:randomly -m "not live" "$T" 2>&1 | tail -25
echo "## pytest exit ${PIPESTATUS[0]}"
