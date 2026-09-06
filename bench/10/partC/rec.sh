#!/usr/bin/env bash
# Task 07 Part A recorder: run a command, append the command line, its output and
# its exit status to a transcript file, and echo the same to stdout.
#   rec.sh <transcript-file> <command...>
OUT="$1"; shift
{
  printf '$'; printf ' %q' "$@"; printf '\n'
  echo "--- $(date -Ins) ---"
} | tee -a "$OUT"
"$@" 2>&1 | tee -a "$OUT"
rc=${PIPESTATUS[0]}
echo "[exit $rc]" | tee -a "$OUT"
echo | tee -a "$OUT"
exit $rc
