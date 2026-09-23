#!/usr/bin/env bash
# Task 71: the speech-onset guard, SEEN TO FAIL on input built to fail it.
#
# CLAUDE.md: a check is seen to fail before it is trusted. `onset_leak.py` pins
# XDG_RUNTIME_DIR at an isolated root so that production's own resolvers point
# at a file we may create and delete; NOTHING here touches
# /run/user/1000/hexapod/speech-onset.json, the live robot's state.
#
# Run from the repo root: bash bench/71/gx10-1/onset-seen-to-fail.sh
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="${HEXAPOD_71_ROOT:-/dev/shm/hexapod-71}"
TARGET="$ROOT/hexapod/speech-onset.json"
TEST='tests/rules/test_sev_speech_onset.py::test_nothing_here_ever_published_the_runtime_directory_state_file'

run () {   # $1 = mode
  HEXAPOD_71_MODE="$1" HEXAPOD_71_ROOT="$ROOT" PYTHONPATH="$HERE" \
    uv run pytest -m "not live" -p onset_leak "$TEST"
  echo "EXIT=$?"
}

mkdir -p "$ROOT/hexapod"
rm -f "$TARGET"

echo "=== 1. THE SUITE PUBLISHES the runtime directory's state file"
run publish
echo
echo "=== 2. REMOVE it and run the same command again"
rm -f "$TARGET"
ls -l "$TARGET" 2>&1 || true
run clean
echo
echo "=== 3. the other leg: a redirect pointing INSIDE the runtime directory"
run inside
