#!/usr/bin/env bash
# bench/21/partB/run_turns_21.sh -- task 21 B.1's ten harness turns.
#
#     bash bench/21/partB/run_turns_21.sh <label> [backfill_wait_s]
#
# `bench/15/partD/run_turns.sh` is run UNCHANGED. It computes its own output
# directory (`OUT="$REPO/bench/15/partD/turns"`) from its own BASH_SOURCE, with
# no argument and no environment override, so an unchanged run would overwrite
# task 15's D.3 directory and APPEND to task 15's gpu.csv.
#
# THE TRICK IS bench/19/partC/abab/run_arm.sh's, verbatim in shape: move
# `bench/15/partD/turns` aside to `bench/15/partD/turns.task21-stash`, put a
# SYMLINK there pointing at this task's own directory, run, then (through a
# trap, on any exit) remove the symlink and move task 15's directory back.
# `mkdir -p` on a symlink to a directory succeeds, so run_turns.sh -- still
# unchanged, still believing it writes bench/15/partD/turns -- lands every
# artefact here instead. It refuses to start if the stash already exists or if
# `turns` is already a symlink; the restore is verified (a directory again,
# still holding task 15's measure.md) and the verdict printed.
#
# Then the Pi journal is read AGAIN after a wait: the Pi writes its `ws-speak
# summary` line only when playback DRAINS (bench/19/partB/pi_backfill.py, task
# 19 B.1), so the read run_turns.sh takes the moment mic_feed returns can miss
# the last turns. The first pass is kept as 30-measure-first-pass.md.
#
# No sudo, no unit touched, nothing restarted, every background process this
# script starts stopped by the PID it wrote down. run_turns.sh's own samplers
# are started and stopped by run_turns.sh itself, by PID.
set -u
LABEL="${1:?usage: run_turns_21.sh <label> [backfill_wait_s]}"
BACKFILL_WAIT="${2:-90}"

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
UV="${UV:-$HOME/.local/bin/uv}"
OUT="$REPO/bench/21/partB/turns/$LABEL"
TURNS_LINK="$REPO/bench/15/partD/turns"
TURNS_STASH="$REPO/bench/15/partD/turns.task21-stash"
SWAPPED=0
mkdir -p "$OUT"
cd "$REPO"

now () { date -u +%Y-%m-%dT%H:%M:%SZ; }
say () { echo "  $*"; }

restore_turns () {
  [ "$SWAPPED" -eq 1 ] || return 0
  SWAPPED=0
  if [ -L "$TURNS_LINK" ]; then rm -f "$TURNS_LINK"; fi
  if [ -d "$TURNS_STASH" ] && [ ! -e "$TURNS_LINK" ]; then mv "$TURNS_STASH" "$TURNS_LINK"; fi
  if [ -d "$TURNS_LINK" ] && [ ! -L "$TURNS_LINK" ] && [ -f "$TURNS_LINK/measure.md" ]; then
    say "restored: $TURNS_LINK is task 15's directory again (measure.md present)"
  else
    echo "run_turns_21.sh: WARNING -- $TURNS_LINK is not task 15's directory as it was." >&2
    echo "run_turns_21.sh: look for $TURNS_STASH and put it back BY HAND." >&2
  fi
}
trap restore_turns EXIT INT TERM

echo "=== task 21 B.1 ten harness turns ($LABEL), $(now)"
say "repo HEAD $(git -C "$REPO" rev-parse --short HEAD 2>/dev/null || echo '(not a git repo)')"
say "out $OUT"

if [ -L "$TURNS_LINK" ]; then
  echo "run_turns_21.sh: $TURNS_LINK is ALREADY a symlink. Put it back by hand:" >&2
  echo "run_turns_21.sh:   rm $TURNS_LINK && mv $TURNS_STASH $TURNS_LINK" >&2
  exit 4
fi
if [ -e "$TURNS_STASH" ]; then
  echo "run_turns_21.sh: $TURNS_STASH already exists. Refusing to overwrite it." >&2
  exit 4
fi
[ -d "$TURNS_LINK" ] && mv "$TURNS_LINK" "$TURNS_STASH"
ln -s "$OUT" "$TURNS_LINK"
SWAPPED=1
say "swapped: $TURNS_LINK -> $OUT   (task 15's own copy is at $TURNS_STASH)"

T_START="$(now)"
bash "$REPO/bench/15/partD/run_turns.sh" "$LABEL" 2>&1 | tee "$OUT/10-run_turns.log"
RC="${PIPESTATUS[0]}"
say "run_turns.sh exit $RC"
T_END="$(now)"

restore_turns

# ---- the Pi journal again, after playback has drained ---------------------
say "waiting ${BACKFILL_WAIT}s for the Pi's playback to drain, then re-reading"
sleep "$BACKFILL_WAIT"
WINDOW_LINE=""
[ -f "$OUT/window.txt" ] && WINDOW_LINE="$(cat "$OUT/window.txt")"
say "run_turns.sh's window: ${WINDOW_LINE:-(none)}"
W_START="$(printf '%s' "$WINDOW_LINE" | sed -n 's/^window: \([^ ]*\) .*/\1/p')"
[ -n "$W_START" ] || W_START="$T_START"
SINCE="$("$UV" run python -c '
import datetime, sys
t = datetime.datetime.fromisoformat(sys.argv[1].replace("Z", "+00:00"))
print((t - datetime.timedelta(seconds=60)).strftime("%Y-%m-%dT%H:%M:%SZ"))' "$W_START" 2>/dev/null || echo "$W_START")"
UNTIL="$(now)"
[ -f "$OUT/measure.md" ] && cp "$OUT/measure.md" "$OUT/30-measure-first-pass.md"
"$UV" run python bench/10/pi_summary.py \
     --chain "$OUT/chain.json" --out "$OUT/measure.md" --label "$LABEL" \
     --ssh --journal-out "$OUT/pi-journal.txt" --since "$SINCE" --until "$UNTIL" \
     > "$OUT/31-pi_summary-backfill.txt" 2>&1
say "pi_summary (backfill) exit $?   window $SINCE .. $UNTIL"
if [ -f "$OUT/30-measure-first-pass.md" ]; then
  a=$(grep -c '^| r' "$OUT/30-measure-first-pass.md" || true)
  b=$(grep -c '^| r' "$OUT/measure.md" || true)
  say "measure.md rows: first pass $a -> back-filled $b"
fi
echo "window: $T_START .. $T_END" > "$OUT/21-window.txt"
echo "=== task 21 B.1 done, $(now) -> $OUT"
