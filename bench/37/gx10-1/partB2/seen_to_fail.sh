#!/usr/bin/env bash
# Task 37 Part B.2, the positive half of "a check is seen to fail before it is
# trusted" (CLAUDE.md).
#
# The tests' own negative assertions are the first half: they feed input that
# must be refused and assert the refusal. This is the second half, and it is
# about the ASSERTIONS rather than the inputs -- a suite that has only ever
# run green has demonstrated nothing about itself. Each step below breaks one
# property of the shell in the smallest way a plausible "simplification"
# would, runs the tests, and shows them going red; the file is restored and
# its sha256 checked afterwards.
#
# Run from the repo root:  bash bench/37/gx10-1/partB2/seen_to_fail.sh
set -u
cd "$(dirname "$0")/../../../.." || exit 1
[ -d body/src/body/shell ] || { echo "not at the repo root: $(pwd)"; exit 2; }
PY=.venv/bin/python
PKG=body/src/body/shell
T=tests/body

if pgrep -a pytest >/dev/null; then echo "REFUSING: pytest already running"; exit 2; fi

BACKUP=$(mktemp -d)
for f in link.py journal.py httpapi.py framesource.py clock.py; do cp "$PKG/$f" "$BACKUP/$f"; done
BEFORE=$(cd "$PKG" && sha256sum link.py journal.py httpapi.py framesource.py clock.py)
# An empty BEFORE would make the comparison at the end pass over nothing,
# which is the shape of the vacuous check this whole script exists to avoid.
[ "$(echo "$BEFORE" | wc -l)" = "5" ] || { echo "BEFORE did not hash 5 files"; exit 2; }

restore() { for f in link.py journal.py httpapi.py framesource.py clock.py; do cp "$BACKUP/$f" "$PKG/$f"; done; }
trap restore EXIT

run() {  # run <label> <test selection>
  echo "=== $1 ==="
  # NB: no extra -q. `addopts` in the root pyproject already passes one, and a
  # second (-qq) suppresses the "N failed, M passed" line -- which would leave
  # this transcript showing a failure with no count beside it.
  timeout 300 $PY -m pytest $2 2>&1 | grep -E "^(FAILED|[0-9]+ (failed|passed))" | sed "s/^/    /"
  restore
}

echo "=== 0. GREEN, unmutated ==="
timeout 600 $PY -m pytest $T 2>&1 | grep -E "^[0-9]+ passed" | sed "s/^/    /"

# 1. The backoff resets on a refusal (the once-a-second hammer of
#    bench/10/partB/00-token-carriers.md section 4b).
sed -i 's/refused = identity_refused or frames.is_refusal(close_code, duration)/refused = False/' $PKG/link.py
run "1. LINK: a 4401 resets the backoff" "$T/test_shell_link.py"

# 2. The body speaks before the brain has identified itself (contract 2.0).
sed -i 's/^        if self._hello_ok:$/        if True:/' $PKG/link.py
run "2. LINK: send() no longer waits for hello" "$T/test_shell_link.py"

# 3. The journal writer "simplifies" to KEY=value for everything, which
#    journald drops silently.
sed -i 's/    if b"\\n" in raw:/    if False:/' $PKG/journal.py
run "3. JOURNAL: the multi-line form is dropped" "$T/test_shell_journal.py"

# 4. The frame timestamp header goes missing again (results 31 C.5.2's state).
sed -i 's/^                headers\["X-Frame-Ts-Mono"\] = f"{frame.mono_s:.6f}"$/                pass/' $PKG/httpapi.py
run "4. HTTP: no frame timestamp on latest.jpg" "$T/test_shell_http.py"

# 5. The sequence is taken from the file's mtime -- a WALL clock, and this Pi
#    steps its wall clock by +5 h 21 m after every boot.
sed -i 's/^            self._seq += 1$/            self._seq = int(__import__("os").stat(origin).st_mtime)/' $PKG/framesource.py
run "5. FRAMES: the sequence comes from the wall clock" "$T/test_shell_clock.py"

# 6. "Is the clock synced" becomes a range check on the value, which the
#    measured failure passes (the pre-step clock read 12:16, and was 5 h out).
sed -i 's/^            return os.path.exists(self._marker_path)$/            return True/' $PKG/clock.py
run "6. CLOCK: synced becomes a range check" "$T/test_shell_clock.py"

echo "=== RESTORED ==="
AFTER=$(cd "$PKG" && sha256sum link.py journal.py httpapi.py framesource.py clock.py)
if [ "$BEFORE" = "$AFTER" ]; then echo "sha256 IDENTICAL to pre-mutation"; else echo "MISMATCH"; echo "$BEFORE"; echo "$AFTER"; fi
timeout 600 $PY -m pytest $T 2>&1 | grep -E "^[0-9]+ passed" | sed "s/^/    /"
