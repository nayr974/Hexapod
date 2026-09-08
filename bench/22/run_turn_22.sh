#!/usr/bin/env bash
# bench/22/run_turn_22.sh -- ONE harness turn on the `reachy` session, after the
# 2026-09-08 move of the three speech engines onto the 200G fabric (192.168.200.2).
#
#     bash bench/22/run_turn_22.sh <label>
#
# bench/15/partD/run_turns.sh drives TEN turns and computes its own output
# directory (bench/15/partD/turns), which is why task 21 had to stash that
# directory behind a symlink to reuse it. This check wants ONE turn, so the
# driver run_turns.sh calls -- bench/10/mic_feed.py -- is called DIRECTLY with
# run_turns.sh's own arguments and a one-row inputs file (bench/22/inputs-1turn.tsv,
# row 1 of bench/10/inputs.tsv verbatim). Nothing under bench/15 or bench/21 is
# touched, no symlink is moved, and the ten-turn wrapper is not edited.
#
# As in run_turns.sh: --drive-speak 0, so the Pi's driven socket is the only
# speaker and the turn is actually played in the room. No restart, no fixture
# rows, no presence keepalive, no samplers (one turn does not need a GPU trace).
# Nothing is killed by pattern; this script starts no background process.
set -u
LABEL="${1:?usage: run_turn_22.sh <label>}"

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT="$REPO/bench/22/turn/$LABEL"
UV="${UV:-$HOME/.local/bin/uv}"
mkdir -p "$OUT"
cd "$REPO"

now () { date -u +%Y-%m-%dT%H:%M:%SZ; }

echo "=== task 22 Part D one harness turn on the fabric ($LABEL), $(now)"
echo "  out $OUT"

curl -s -m 5 localhost:18792/health > "$OUT/02-health-before.json"

T_START="$(now)"
"$UV" run python bench/10/mic_feed.py \
     --inputs bench/22/inputs-1turn.tsv --count 1 --drive-speak 0 \
     --turn-timeout 420 --driven-grace 240 \
     --out "$OUT" --label "$LABEL" \
     > "$OUT/mic_feed.stdout.txt" 2>&1
echo "mic_feed exit $?"
T_END="$(now)"
tail -n 20 "$OUT/mic_feed.stdout.txt"

curl -s -m 5 localhost:18792/health > "$OUT/03-health-after.json"
echo "window: $T_START .. $T_END" > "$OUT/window.txt"

# the Pi writes its `ws-speak summary` line only when playback DRAINS
# (bench/19/partB/pi_backfill.py, task 19 B.1), so wait before reading.
sleep "${BACKFILL_WAIT:-60}"
"$UV" run python bench/10/pi_summary.py \
     --chain "$OUT/chain.json" --out "$OUT/measure.md" --label "$LABEL" \
     --ssh --journal-out "$OUT/pi-journal.txt" \
     > "$OUT/pi_summary.stdout.txt" 2>&1
echo "pi_summary exit $?"
tail -n 5 "$OUT/pi_summary.stdout.txt"
echo "=== done, $(now) -> $OUT"
