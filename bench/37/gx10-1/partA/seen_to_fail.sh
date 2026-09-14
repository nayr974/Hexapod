#!/usr/bin/env bash
# Task 37 Part A: the v2 contract test's assertions, seen to fail.
#
# CLAUDE.md: "A check is seen to fail before it is trusted... A new assertion
# is run once against input that must fail it, and the failure is in the
# results beside the pass." The file's own `test_seen_to_fail_*` block is the
# negative half of each rule (bad input must be refused). This script is the
# other half: it breaks the PRODUCER, the CONSUMER and the SCHEMA in turn and
# shows the positive assertions going red, which a test suite that only ever
# ran green cannot demonstrate about itself.
#
#   bash bench/37/gx10-1/partA/seen_to_fail.sh
#
# It mutates three files in place and restores them from a backup taken at the
# top, then verifies the restore by sha256. It touches no unit, no store, no
# Pi and no network; none of the three files is imported by any running
# process (`brain/body/__init__.py` does not list `v2`, and nothing runs the
# `body` package). It refuses to run if another pytest is live.
set -uo pipefail
cd "$(dirname "$0")/../../../.." || exit 1

if pgrep -a pytest; then echo "another pytest is running; refusing"; exit 1; fi

BAK=$(mktemp -d)
FILES=(brain/src/brain/body/v2.py body/src/body/frames.py
        docs/contracts/body-protocol-v2.schema.json)
for f in "${FILES[@]}"; do cp "$f" "$BAK/$(basename "$f")"; done
sha256sum "${FILES[@]}" > "$BAK/before.sha256"
restore() { for f in "${FILES[@]}"; do cp "$BAK/$(basename "$f")" "$f"; done; }
trap restore EXIT

run() { uv run --no-sync pytest tests/contract/test_body_protocol_v2.py 2>&1 \
        | grep -E '^(FAILED|E  )|[0-9]+ (passed|failed)' | head -12; }

echo "=== 0. GREEN, unmutated ==="
uv run --no-sync pytest tests/contract/test_body_protocol_v2.py 2>&1 | grep -E '[0-9]+ (passed|failed)'

echo; echo "=== 1. CONSUMER: rest suppresses the local tracker (contract 4.8 / 4.10.3) ==="
python3 - <<'PY'
import pathlib
p = pathlib.Path("body/src/body/frames.py"); s = p.read_text()
s = s.replace('        state.rest = (\n', '        state.local_tracker_suppressed = bool(frame.get("resting"))  # MUTANT\n        state.rest = (\n')
p.write_text(s)
PY
run; restore

echo; echo "=== 2. SCHEMA: a dropped frame let back onto the robot socket (section 8) ==="
python3 - <<'PY'
import pathlib, json
p = pathlib.Path("docs/contracts/body-protocol-v2.schema.json"); d = json.loads(p.read_text())
d["$defs"]["outbound"]["properties"]["type"]["enum"].append("wake")   # MUTANT
d["$defs"]["outbound"]["oneOf"].append({"$ref": "#/$defs/wake"})
d["$defs"]["wake"]["x-robot-socket"] = True
p.write_text(json.dumps(d, indent=2))
PY
run; restore

echo; echo "=== 3. CONSUMER: a hold that can outlive its TTL (invariant 17) ==="
python3 - <<'PY'
import pathlib
p = pathlib.Path("body/src/body/frames.py"); s = p.read_text()
p.write_text(s.replace("    return _ms_between(hold.since, now) >= hold.ttl_ms",
                       "    return False  # MUTANT: the hold never ends"))
PY
run; restore

echo; echo "=== 4. CONSUMER: the brain promotes any abort reason to a cause (3.2) ==="
python3 - <<'PY'
import pathlib
p = pathlib.Path("brain/src/brain/body/v2.py"); s = p.read_text()
p.write_text(s.replace("    if key in ABORT_REASONS:\n        return key\n    return None",
                       "    return key  # MUTANT: anything is a cause"))
PY
run; restore

echo; echo "=== 5. SCHEMA: gaze accepts target and hold together (invariant 16) ==="
python3 - <<'PY'
import pathlib, json
p = pathlib.Path("docs/contracts/body-protocol-v2.schema.json"); d = json.loads(p.read_text())
del d["$defs"]["gaze"]["oneOf"]   # MUTANT: drop the exclusivity
p.write_text(json.dumps(d, indent=2))
PY
run; restore

echo; echo "=== RESTORED, verified by sha256 ==="
sha256sum "${FILES[@]}"
if diff <(sha256sum "${FILES[@]}") "$BAK/before.sha256" >/dev/null; then
  echo "IDENTICAL to pre-mutation"
else
  echo "RESTORE FAILED -- backups are in $BAK"; trap - EXIT; exit 2
fi
uv run --no-sync pytest tests/contract/test_body_protocol_v2.py 2>&1 | grep -E '[0-9]+ (passed|failed)'
