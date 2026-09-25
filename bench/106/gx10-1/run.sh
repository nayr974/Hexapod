#!/usr/bin/env bash
# Task 106 D: the worktree's test command, with the overlay IN the command.
# cv2 is the detector's overlay dependency; the repo's own instruction is
#   uv run --with opencv-python-headless==5.0.0.93 pytest ...
# and this is that overlay resolved out of the uv cache, named so the run is
# reproducible and so a run without it fails loudly (importorskip) instead of
# reporting zero.
set -euo pipefail
W=/dev/shm/hexapod-106d
CV2=/home/ryan/.cache/uv/archive-v0/LTPmXnU7MpE8wNWE
export PYTHONPATH="$W/perception/src:$W/brain/src:$W/mind/src:$W/body/src:$CV2"
export XDG_RUNTIME_DIR="$W/rt"
mkdir -p "$XDG_RUNTIME_DIR"
cd "$W"
exec /home/ryan/Repos/Hexapod/.venv/bin/python -m pytest "$@"
