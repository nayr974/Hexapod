#!/usr/bin/env bash
# Task 106 D, SECOND runner, added 2026-09-25 07:3xZ after the live tree went
# red on two of my own tests.
#
# THIS IS THE ONE THAT MATCHES `make test`: no cv2 anywhere. My first runner
# (`run.sh`) put opencv on PYTHONPATH out of the uv cache -- correctly, for
# `test_perception_sev.py`, which carries `pytest.importorskip("cv2")` and
# needs `make test-overlay` -- and that overlay MASKED the fault: two of my
# tests reached `score_sequence` -> `motion_and_shift` -> `import cv2` and
# passed in my worktree and nowhere else. The overlay-in-the-command rule
# says name the overlay; it does not say run everything under it.
set -euo pipefail
W=/dev/shm/hexapod-106d
export PYTHONPATH="$W/perception/src:$W/brain/src:$W/mind/src:$W/body/src"
export XDG_RUNTIME_DIR="$W/rt"
mkdir -p "$XDG_RUNTIME_DIR"
cd "$W"
exec /home/ryan/Repos/Hexapod/.venv/bin/python -m pytest "$@"
