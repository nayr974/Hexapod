#!/usr/bin/env bash
# Task 54 Part C: run every mutant and record what went red.
#
# Run from the repository root. It touches no source file: `mutants54.py` is a
# pytest plugin that patches the already-imported module objects, so the tree
# the brain's unit would publish is never mutated.
#
#   bash bench/54/gx10-1/C/run-mutants.sh
#
# Output: bench/54/gx10-1/C/mutants.txt (the failures) and the summary line
# per mutant on stdout.
set -u
cd "$(git rev-parse --show-toplevel)"
HERE=bench/54/gx10-1/C
OUT=$HERE/mutants.txt
A=tests/rules/test_speech_onset.py
B=tests/rules/test_sev_speech_onset.py
: > "$OUT"
{
  echo "task 54 Part C: every assertion seen to fail"
  echo "box: gx10-1   tree: $(git rev-parse --short HEAD)   $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "overlay: opencv-python-headless==5.0.0.93 (perception's, for build_clip)"
  echo
} >> "$OUT"
for M in M1 M2 M3 M4 M5 M6 M7 M8 M9 M10 M11 M12 M13 M14 M15 M16; do
  echo "=== $M" | tee -a "$OUT"
  PYTHONPATH=$HERE timeout 900 uv run --with opencv-python-headless==5.0.0.93 \
      pytest -p mutants54 --mutant="$M" "$A" "$B" --no-header --tb=line \
      > "$HERE/.$M.raw" 2>&1
  rc=$?
  grep -E '^MUTANT ' "$HERE/.$M.raw" >> "$OUT"
  grep -E '^(FAILED|ERROR)' "$HERE/.$M.raw" >> "$OUT"
  grep -E '^/.*\.py:[0-9]+: ' "$HERE/.$M.raw" | head -3 >> "$OUT"
  tail -2 "$HERE/.$M.raw" | grep -E 'passed|failed|error' >> "$OUT"
  echo "rc=$rc" >> "$OUT"
  echo >> "$OUT"
  tail -2 "$HERE/.$M.raw" | grep -E 'passed|failed|error'
  rm -f "$HERE/.$M.raw"
done
# M17 and M18 are ENVIRONMENT mutants: neither can be expressed by patching a
# module, and both are about the guards that keep this suite off the live file.
echo "=== M17  a decoy live state file exists (XDG_RUNTIME_DIR redirected)" | tee -a "$OUT"
DECOY=$(mktemp -d)
mkdir -p "$DECOY/hexapod"
echo '{"version":1,"busy":true}' > "$DECOY/hexapod/speech-onset.json"
XDG_RUNTIME_DIR="$DECOY" timeout 300 uv run pytest "$B" --no-header --tb=line \
    -k test_nothing_here_ever_touched_the_live_state_file > "$HERE/.M17.raw" 2>&1
grep -E '^(FAILED|/.*\.py:[0-9]+: )' "$HERE/.M17.raw" | head -3 >> "$OUT"
tail -2 "$HERE/.M17.raw" | grep -E 'passed|failed' >> "$OUT"
rm -rf "$DECOY" "$HERE/.M17.raw"
echo >> "$OUT"

echo "=== M18  the conftest redirect switched off (the one guard test only)" | tee -a "$OUT"
HEXAPOD_TEST_ONSET_LIVE_PATH=1 timeout 300 uv run pytest "$A" --no-header --tb=line \
    -k test_the_conftest_redirect_is_in_force > "$HERE/.M18.raw" 2>&1
grep -E '^(FAILED|/.*\.py:[0-9]+: )' "$HERE/.M18.raw" | head -3 >> "$OUT"
tail -2 "$HERE/.M18.raw" | grep -E 'passed|failed' >> "$OUT"
rm -f "$HERE/.M18.raw"
echo >> "$OUT"

echo "--- control: no mutant" | tee -a "$OUT"
timeout 900 uv run --with opencv-python-headless==5.0.0.93 pytest "$A" "$B" \
    --no-header > "$HERE/.ctl.raw" 2>&1
tail -3 "$HERE/.ctl.raw" | grep -E 'passed|failed' | tee -a "$OUT"
rm -f "$HERE/.ctl.raw"
