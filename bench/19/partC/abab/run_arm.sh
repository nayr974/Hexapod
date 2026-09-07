#!/usr/bin/env bash
# bench/19/partC/abab/run_arm.sh -- ONE arm of task 19 Part C's ABAB, end to end.
#
#     bash bench/19/partC/abab/run_arm.sh <local|remote> <A1|B1|A2|B2> [options]
#     bash bench/19/partC/abab/run_arm.sh local A1 --dry-run     # print, change nothing
#
# Part C: "The ten harness turns of bench/15/partD/run_turns.sh, UNCHANGED, on
# each arm, twice each in ABAB order so that drift is visible." This script is
# the wrapper around that one run: what is recorded before it, the two samplers
# that run beside it, the Pi journal read that has to happen after the Pi's
# playback has drained, and the post-processing -- all of it task 15's own
# scripts, plus `extras.py` for the three columns task 19 adds.
#
# IT NEVER SWITCHES THE ARM. `make speech-local` / `make speech-remote` is
# Ryan's step and this script does not restart, start or stop a single unit; it
# refuses to run if the env file's URLs do not already name the arm you asked
# for (--no-arm-check to override, which you should not need). Nothing here
# touches gx10-2 or the robot beyond the two read-only things task 15 already
# did: the harness's own WebSocket to the brain, and one `journalctl` over SSH.
#
# ================= WHERE THE OUTPUT GOES, AND THE ONE TRICK ==============
# `bench/15/partD/run_turns.sh` is run UNCHANGED, and it locates its output dir
# itself, on line `OUT="$REPO/bench/15/partD/turns"` -- computed from its own
# `BASH_SOURCE`, with no argument and no environment override. Its only
# parameter is the label. So an unchanged run would (a) write task 15's D.3
# arm's directory a second time and (b) APPEND to task 15's `gpu.csv`, because
# `bench/05/gpu_sample.sh` appends when the file is not empty.
#
# The trick, and it is the whole of it: before the run this script moves
# `bench/15/partD/turns` aside to `bench/15/partD/turns.task19-abab-stash` and
# puts a SYMLINK there pointing at `runs/<label>/`; after the run (and on any
# exit, through a trap) it removes the symlink and moves task 15's directory
# back. `mkdir -p` on a symlink to a directory succeeds, so `run_turns.sh` --
# still unchanged, still believing it writes to `bench/15/partD/turns` -- lands
# every one of its artefacts in this arm's own directory instead.
#
# It refuses to start if the stash path already exists or if `turns` is already
# a symlink: that is the fingerprint of an earlier run that died between the
# swap and the restore, and it wants a person, not a second guess. The restore
# is verified (`turns` is a directory again and still holds task 15's
# `measure.md`) and the verdict is printed.
# =========================================================================
#
# WHAT IT DOES, in order:
#   1  00-preflight.txt: time, HEAD, the three arm URLs out of the env file
#      (the URLs only -- `sed -n 's/^KEY=//p'`, one key at a time, never the
#      file), the four engines' /health, the brain's /health, the units' states
#   2  the swap described above
#   3  the samplers, both stopped by the PID in <out>/*.pid.txt and never by
#      pattern: `bench/05/gpu_sample.sh` at 1 Hz -> gpu-arm.csv, and this
#      directory's `tier_sample.sh` at 1 Hz -> tiers.csv, Tier A on loopback
#      and TIER B AT THE ARM'S OWN ADDRESS (loopback on A, 10.0.0.46 on B),
#      both resolved through `deploy/wait-engine.sh --print-url`
#   4  `bash bench/15/partD/run_turns.sh <label>`, unchanged
#   5  the samplers stopped by PID, the swap restored
#   6  the Pi journal again, `--backfill-wait` seconds later: the Pi writes its
#      `ws-speak summary` line only when PLAYBACK DRAINS, which on a 40 s reply
#      is ~30 s after the reply ended (bench/19/partB/pi_backfill.py found this
#      on 2026-09-07), so the read `run_turns.sh` takes at the end of the run
#      can miss the last turns' rows. The first-pass `measure.md` is kept as
#      `30-measure-first-pass.md` and the difference is printed.
#   7  the post-processing, re-run on the back-filled measure.md: task 15's own
#      `arm_summary.py`, `pacing_rows.py`, `yield_rows.py`, `arm_extras.py`,
#      then this directory's `extras.py` for the three added columns
#   8  the store snapshot (~23 MB) moved to ~/bench-archive/19/partC/ with its
#      sha256 recorded here -- CLAUDE.md, "No file over 5 MB goes under bench/"
#
# HARD RULES THIS SCRIPT KEEPS: no sudo; every Python through `uv run`; every
# background process stopped by the PID it wrote down; no unit started,
# stopped or restarted; no secret read, printed or written.
set -u

# ------------------------------------------------------------------ usage

usage () { sed -n '2,12p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

ARM=""
SLOT=""
DRY=0
ARM_CHECK=1
BACKFILL_WAIT="${BACKFILL_WAIT:-90}"
SAMPLE_S="${SAMPLE_S:-2400}"

while [ $# -gt 0 ]; do
  case "$1" in
    local|remote)   ARM="$1"; shift ;;
    A1|B1|A2|B2)    SLOT="$1"; shift ;;
    --dry-run|-n)   DRY=1; shift ;;
    --no-arm-check) ARM_CHECK=0; shift ;;
    --backfill-wait) BACKFILL_WAIT="${2:?--backfill-wait needs seconds}"; shift 2 ;;
    --sample-s)     SAMPLE_S="${2:?--sample-s needs seconds}"; shift 2 ;;
    -h|--help)      usage; exit 0 ;;
    *) echo "run_arm.sh: unknown argument: $1 (try --help)" >&2; exit 64 ;;
  esac
done

[ -n "$ARM" ]  || { echo "run_arm.sh: say which arm: local or remote" >&2; usage >&2; exit 64; }
[ -n "$SLOT" ] || { echo "run_arm.sh: say which slot: A1, B1, A2 or B2" >&2; usage >&2; exit 64; }

# A is the local arm and B is the remote one; that is what makes the sequence
# ABAB. A mismatch is a typo, and a typo here costs ten turns.
case "$SLOT$ARM" in
  A1local|A2local|B1remote|B2remote) ;;
  *) echo "run_arm.sh: slot $SLOT is the $( [ "${SLOT#A}" != "$SLOT" ] && echo local || echo remote ) arm, not $ARM." >&2
     echo "run_arm.sh: the order is  local A1 -> remote B1 -> local A2 -> remote B2." >&2
     exit 64 ;;
esac

LABEL="$SLOT-$ARM"

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
HERE="$REPO/bench/19/partC/abab"
OUT="$HERE/runs/$LABEL"
UV="${UV:-$HOME/.local/bin/uv}"
ENV_FILE="${BRAIN_ENV_FILE:-$HOME/.config/hexapod/brain.env}"
REMOTE_HOST="${SPEECH_REMOTE_HOST:-10.0.0.46}"
LOCAL_HOST="127.0.0.1"
BRAIN_HEALTH="http://127.0.0.1:${BRAIN_PORT:-18792}/health"
WAIT_ENGINE="$REPO/deploy/wait-engine.sh"
TURNS_LINK="$REPO/bench/15/partD/turns"
TURNS_STASH="$REPO/bench/15/partD/turns.task19-abab-stash"
ARCHIVE="${BENCH_ARCHIVE:-$HOME/bench-archive}/19/partC"
UNITS="brain tier-a-vllm tier-b-vllm tts-qwen3-vc stt-nemo-speech"

if [ "$ARM" = remote ]; then EXPECT_HOST="$REMOTE_HOST"; else EXPECT_HOST="$LOCAL_HOST"; fi

# Every side effect goes through `run`, so --dry-run is one branch and not a
# second code path that can drift from the real one (deploy/speech-arm.sh's
# discipline, kept).
run () {
  if [ "$DRY" -eq 1 ]; then printf 'would: %s\n' "$*"; return 0; fi
  "$@"
}
say  () { printf '%s\n' "$*"; }
step () { printf '\n== %s\n' "$*"; }
now  () { date -u +%Y-%m-%dT%H:%M:%SZ; }

# One key out of the env file, value only. The file is mode 600 and holds
# BRAIN_TOKEN: this never cats it, never greps it for anything but the key
# named, and the keys named here are URLs (deploy/wait-engine.sh's discipline).
env_url () {
  local key="$1"
  [ -r "$ENV_FILE" ] || { printf ''; return 0; }
  sed -n "s|^[[:space:]]*${key}=||p" "$ENV_FILE" | tail -n 1 \
    | sed -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'\$/\1/"
}

say "run_arm.sh: arm=$ARM slot=$SLOT label=$LABEL"
say "run_arm.sh: out=$OUT"
[ "$DRY" -eq 1 ] && say "run_arm.sh: DRY RUN -- nothing below is executed"

# ------------------------------------------------------- 1  the preflight

run mkdir -p "$OUT"
PRE="$OUT/00-preflight.txt"
step "preflight -> $PRE"

preflight () {
  echo "# task 19 Part C ABAB, arm $ARM, slot $SLOT, label $LABEL"
  echo "# host: $(hostname)   started: $(now)   ($(date -Is))"
  echo
  echo '$ git -C REPO rev-parse HEAD'
  git -C "$REPO" rev-parse HEAD 2>/dev/null || echo "(no git answer)"
  git -C "$REPO" rev-parse --short HEAD 2>/dev/null
  echo
  echo '$ git -C REPO status --porcelain   (first 20 lines; the tree the arm ran on)'
  git -C "$REPO" status --porcelain 2>/dev/null | head -20 || true
  echo
  echo "# the arm's URLs, one key at a time out of $ENV_FILE."
  echo "# These four keys hold URLs. No other key is read and the file is never printed."
  for key in BRAIN_TIER_A_URL BRAIN_TIER_B_URL BRAIN_VOICE_TTS_URL BRAIN_VOICE_STT_URL; do
    printf '  %-21s %s\n' "$key" "$(env_url "$key" || true)"
  done
  echo "  (empty = the key is absent and the code's loopback default applies)"
  echo
  echo "# the health URLs the brain's own barriers resolve (deploy/wait-engine.sh --print-url)"
  for e in tier-a tier-b tts stt; do
    printf '  %-7s %s\n' "$e" "$("$WAIT_ENGINE" "$e" --print-url 2>/dev/null || echo '(unresolved)')"
  done
  echo
  echo "# the four engines, one probe each, read-only"
  for e in tier-a tier-b tts stt; do
    u="$("$WAIT_ENGINE" "$e" --print-url 2>/dev/null || true)"
    printf '  %-7s %-40s ' "$e" "${u:-?}"
    if [ -n "$u" ]; then
      curl -s -m 5 -o /dev/null -w 'http %{http_code}  %{time_total}s\n' "$u" || printf 'NO ANSWER\n'
    else
      printf 'NO URL\n'
    fi
  done
  echo
  echo "\$ curl -s $BRAIN_HEALTH"
  curl -s -m 5 "$BRAIN_HEALTH" || echo "(no answer)"
  echo
  echo
  echo "\$ systemctl --user is-active $UNITS"
  # shellcheck disable=SC2086
  systemctl --user is-active $UNITS || true
  echo
  echo "\$ systemctl --user show brain -p NRestarts -p ActiveEnterTimestamp -p SubState"
  systemctl --user show brain -p NRestarts -p ActiveEnterTimestamp -p SubState 2>/dev/null || true
  echo
  echo '$ pgrep -af "mic_feed|gpu_sample|speak_trace|loadgen"   (nothing else may be measuring)'
  pgrep -af "mic_feed|gpu_sample|speak_trace|loadgen" | grep -v shell-snapshots || echo "(none)"
  echo
  echo '$ nvidia-smi --query-compute-apps=pid,used_memory,name --format=csv'
  nvidia-smi --query-compute-apps=pid,used_memory,name --format=csv 2>/dev/null || echo "(no nvidia-smi)"
  echo
  echo '$ free -g'
  free -g
}

if [ "$DRY" -eq 1 ]; then
  say "would: write the preflight (git HEAD, the four URL keys, the four /health, the unit states) to $PRE"
else
  preflight > "$PRE" 2>&1
  # The URL lines and the unit states, on the terminal too: they are what a
  # person checks before spending ten turns.
  sed -n '/# the arm.s URLs/,/loopback default applies/p' "$PRE"
  echo
  grep -A 6 'is-active' "$PRE" | head -8
fi

# The arm check. It reads the same three keys and asserts they name the arm
# asked for. It changes nothing either way; a mismatch means `make speech-local`
# / `make speech-remote` has not been run (or has not finished).
if [ "$ARM_CHECK" -eq 1 ] && [ "$DRY" -eq 0 ]; then
  bad=0
  for key in BRAIN_VOICE_STT_URL BRAIN_VOICE_TTS_URL BRAIN_TIER_B_URL; do
    v="$(env_url "$key")"
    case "$v" in
      *"$EXPECT_HOST"*) ;;
      *) echo "run_arm.sh: $key is '$v', which does not name $EXPECT_HOST" >&2; bad=1 ;;
    esac
  done
  if [ "$bad" -eq 1 ]; then
    echo "run_arm.sh: the env file is not on the $ARM arm." >&2
    echo "run_arm.sh: run 'make speech-$ARM' first (it also restarts the brain), then this." >&2
    echo "run_arm.sh: nothing was started, stopped or measured." >&2
    exit 3
  fi
  say "arm check: the three URLs name $EXPECT_HOST, which is the $ARM arm."
fi

# ------------------------------------------------- 2  the output-dir swap

SWAPPED=0
STOPPED=0

stop_samplers () {
  [ "$STOPPED" -eq 1 ] && return 0
  STOPPED=1
  local f p
  for f in "$OUT/gpu-arm.pid.txt" "$OUT/tiers.pid.txt"; do
    [ -f "$f" ] || continue
    p="$(cat "$f" 2>/dev/null || true)"
    case "$p" in
      ''|*[!0-9]*) continue ;;
    esac
    if kill "$p" 2>/dev/null; then say "stopped pid $p ($(basename "$f"))"; fi
  done
}

restore_turns () {
  [ "$SWAPPED" -eq 1 ] || return 0
  SWAPPED=0
  if [ -L "$TURNS_LINK" ]; then rm -f "$TURNS_LINK"; fi
  if [ -d "$TURNS_STASH" ] && [ ! -e "$TURNS_LINK" ]; then mv "$TURNS_STASH" "$TURNS_LINK"; fi
  if [ -d "$TURNS_LINK" ] && [ ! -L "$TURNS_LINK" ] && [ -f "$TURNS_LINK/measure.md" ]; then
    say "restored: $TURNS_LINK is task 15's directory again (measure.md present)"
  else
    echo "run_arm.sh: WARNING -- $TURNS_LINK is not task 15's directory as it was." >&2
    echo "run_arm.sh: look for $TURNS_STASH and put it back BY HAND before any other run." >&2
  fi
}

cleanup () { stop_samplers; restore_turns; }
trap cleanup EXIT INT TERM

step "point bench/15/partD/turns at $OUT for the length of the run"
if [ -L "$TURNS_LINK" ]; then
  echo "run_arm.sh: $TURNS_LINK is ALREADY a symlink -- an earlier run died between" >&2
  echo "run_arm.sh: the swap and the restore. Put task 15's directory back by hand:" >&2
  echo "run_arm.sh:   rm $TURNS_LINK && mv $TURNS_STASH $TURNS_LINK" >&2
  exit 4
fi
if [ -e "$TURNS_STASH" ]; then
  echo "run_arm.sh: $TURNS_STASH already exists. Refusing to overwrite it." >&2
  exit 4
fi

if [ "$DRY" -eq 1 ]; then
  say "would: mv $TURNS_LINK $TURNS_STASH"
  say "would: ln -s $OUT $TURNS_LINK"
else
  [ -d "$TURNS_LINK" ] && mv "$TURNS_LINK" "$TURNS_STASH"
  ln -s "$OUT" "$TURNS_LINK"
  SWAPPED=1
  say "swapped: $TURNS_LINK -> $OUT   (task 15's own copy is at $TURNS_STASH)"
fi

# ------------------------------------------------------- 3  the samplers

step "the samplers, 1 Hz, both stopped by PID"
TIER_A_METRICS="$("$WAIT_ENGINE" tier-a --print-url 2>/dev/null || echo http://127.0.0.1:8000/health)"
TIER_B_METRICS="$("$WAIT_ENGINE" tier-b --print-url 2>/dev/null || echo http://127.0.0.1:8004/health)"
TIER_A_METRICS="${TIER_A_METRICS%/health}/metrics"
TIER_B_METRICS="${TIER_B_METRICS%/health}/metrics"
say "  tier A /metrics: $TIER_A_METRICS"
say "  tier B /metrics: $TIER_B_METRICS   (the arm's own address)"
if [ "$DRY" -eq 1 ]; then
  say "  (both are resolved LIVE from $ENV_FILE, so a dry run before 'make speech-$ARM'"
  say "   prints the arm the box is on now, not the one this slot will measure)"
fi

if [ "$DRY" -eq 1 ]; then
  say "would: bash bench/05/gpu_sample.sh $SAMPLE_S $OUT/gpu-arm.csv &   (pid -> $OUT/gpu-arm.pid.txt)"
  say "would: bash bench/19/partC/abab/tier_sample.sh $SAMPLE_S $OUT/tiers.csv $TIER_A_METRICS $TIER_B_METRICS &   (pid -> $OUT/tiers.pid.txt)"
else
  bash "$REPO/bench/05/gpu_sample.sh" "$SAMPLE_S" "$OUT/gpu-arm.csv" \
       > "$OUT/gpu-arm.stdout.txt" 2>&1 &
  GPU_PID=$!
  echo "$GPU_PID" > "$OUT/gpu-arm.pid.txt"
  bash "$HERE/tier_sample.sh" "$SAMPLE_S" "$OUT/tiers.csv" "$TIER_A_METRICS" "$TIER_B_METRICS" \
       > "$OUT/tiers.stdout.txt" 2>&1 &
  TIERS_PID=$!
  echo "$TIERS_PID" > "$OUT/tiers.pid.txt"
  {
    echo "# task 19 Part C samplers for $LABEL, started $(now); each is stopped by the PID here"
    echo "gpu_sample.sh    pid $GPU_PID   -> gpu-arm.csv"
    echo "tier_sample.sh   pid $TIERS_PID   -> tiers.csv"
    echo "tier A /metrics  $TIER_A_METRICS"
    echo "tier B /metrics  $TIER_B_METRICS"
    echo "(run_turns.sh starts two more of its own, gpu.csv and vllm-metrics.csv,"
    echo " and stops those by their own PIDs in gpu.pid.txt / metrics.pid.txt.)"
  } > "$OUT/01-samplers.txt"
  cat "$OUT/01-samplers.txt"
  sleep 5
fi

# ------------------------------------------- 4  the ten turns, UNCHANGED

step "the ten harness turns: bash bench/15/partD/run_turns.sh $LABEL  (unchanged)"
say "  mic_feed on bench/10/inputs.tsv, --drive-speak 0, session reachy -- run_turns.sh's own line"
T_ARM_START="$(now)"
if [ "$DRY" -eq 1 ]; then
  say "would: bash bench/15/partD/run_turns.sh $LABEL   2>&1 | tee $OUT/10-run_turns.log"
  RC=0
else
  bash "$REPO/bench/15/partD/run_turns.sh" "$LABEL" 2>&1 | tee "$OUT/10-run_turns.log"
  RC="${PIPESTATUS[0]}"
  say "run_turns.sh exit $RC"
fi
T_ARM_END="$(now)"

# ------------------------------------- 5  samplers down, the swap undone

step "stop this script's samplers by PID, and put bench/15/partD/turns back"
if [ "$DRY" -eq 1 ]; then
  say "would: kill \$(cat $OUT/gpu-arm.pid.txt)   and   kill \$(cat $OUT/tiers.pid.txt)"
  say "would: rm $TURNS_LINK && mv $TURNS_STASH $TURNS_LINK"
else
  stop_samplers
  wait "${GPU_PID:-0}" "${TIERS_PID:-0}" 2>/dev/null || true
  restore_turns
fi

# --------------------------------------------- 6  the Pi journal, again

# `run_turns.sh` reads the Pi's journal the moment mic_feed returns. The Pi
# writes its `ws-speak summary` line when PLAYBACK DRAINS, which is later --
# bench/19/partB/pi_backfill.py exists because every Part B run came back with
# no rows for exactly this reason. So: wait, read the same journal again over
# the same read-only masked path, and rebuild measure.md from it. The first
# pass is kept beside it so the difference is visible and not asserted.
step "the Pi journal again after ${BACKFILL_WAIT}s, and measure.md rebuilt from it"
WINDOW_LINE=""
[ -f "$OUT/window.txt" ] && WINDOW_LINE="$(cat "$OUT/window.txt")"
say "  run_turns.sh's window: ${WINDOW_LINE:-(none written)}"
T_START="$(printf '%s' "$WINDOW_LINE" | sed -n 's/^window: \([^ ]*\) .*/\1/p')"
[ -n "$T_START" ] || T_START="$T_ARM_START"

if [ "$DRY" -eq 1 ]; then
  say "would: sleep $BACKFILL_WAIT"
  say "would: cp $OUT/measure.md $OUT/30-measure-first-pass.md"
  say "would: $UV run python bench/10/pi_summary.py --chain $OUT/chain.json --out $OUT/measure.md --label $LABEL --ssh --journal-out $OUT/pi-journal.txt --since <T_START minus 60s> --until <now>"
else
  sleep "$BACKFILL_WAIT"
  [ -f "$OUT/measure.md" ] && cp "$OUT/measure.md" "$OUT/30-measure-first-pass.md"
  SINCE="$($UV run python -c '
import datetime, sys
t = datetime.datetime.fromisoformat(sys.argv[1].replace("Z", "+00:00"))
print((t - datetime.timedelta(seconds=60)).strftime("%Y-%m-%dT%H:%M:%SZ"))' "$T_START" 2>/dev/null || echo "$T_START")"
  UNTIL="$(now)"
  cd "$REPO"
  "$UV" run python bench/10/pi_summary.py \
       --chain "$OUT/chain.json" --out "$OUT/measure.md" --label "$LABEL" \
       --ssh --journal-out "$OUT/pi-journal.txt" \
       --since "$SINCE" --until "$UNTIL" \
       > "$OUT/31-pi_summary-backfill.txt" 2>&1
  say "pi_summary (backfill) exit $?   window $SINCE .. $UNTIL"
  tail -n 5 "$OUT/31-pi_summary-backfill.txt"
  if [ -f "$OUT/30-measure-first-pass.md" ]; then
    a=$(grep -c '^| r' "$OUT/30-measure-first-pass.md" || true)
    b=$(grep -c '^| r' "$OUT/measure.md" || true)
    say "measure.md rows: first pass $a -> back-filled $b"
  fi
fi

# ------------------------------------------------- 7  the post-processing

step "the post-processing, task 15's own scripts, on the back-filled measure.md"
POST_CMDS=(
  "$UV run python bench/12/partE/arm_summary.py $OUT --label $LABEL > $OUT/arm-summary.md"
  "$UV run python bench/12/partE/pacing_rows.py $OUT --label $LABEL > $OUT/pacing-rows.md"
  "$UV run python bench/14/partD/yield_rows.py $OUT --label $LABEL --before $OUT/02-health-before.json --after $OUT/03-health-after.json --window $T_ARM_START $T_ARM_END > $OUT/yield-rows.md"
  "$UV run python bench/14/partD/arm_extras.py $OUT --label $LABEL > $OUT/arm-extras.md"
  "$UV run python bench/19/partC/abab/extras.py $OUT --label $LABEL --json $OUT/extras.json > $OUT/extras.md"
)
if [ "$DRY" -eq 1 ]; then
  for c in "${POST_CMDS[@]}"; do say "would: $c"; done
else
  cd "$REPO"
  "$UV" run python bench/12/partE/arm_summary.py "$OUT" --label "$LABEL" > "$OUT/arm-summary.md" 2>&1
  "$UV" run python bench/12/partE/pacing_rows.py "$OUT" --label "$LABEL" > "$OUT/pacing-rows.md" 2>&1
  "$UV" run python bench/14/partD/yield_rows.py "$OUT" --label "$LABEL" \
       --before "$OUT/02-health-before.json" --after "$OUT/03-health-after.json" \
       --window "$T_ARM_START" "$T_ARM_END" > "$OUT/yield-rows.md" 2>&1
  "$UV" run python bench/14/partD/arm_extras.py "$OUT" --label "$LABEL" > "$OUT/arm-extras.md" 2>&1
  "$UV" run python bench/19/partC/abab/extras.py "$OUT" --label "$LABEL" \
       --json "$OUT/extras.json" > "$OUT/extras.md" 2>&1
  say "wrote: arm-summary.md pacing-rows.md yield-rows.md arm-extras.md extras.md extras.json"
  echo
  head -40 "$OUT/extras.md"
fi

# --------------------------------------- 8  the snapshot out of bench/

# CLAUDE.md: "No file over 5 MB goes under bench/. SQLite snapshots and other
# large raw artefacts stay on the box under ~/bench-archive/<task>/ with their
# sha256 and path recorded in the results." The snapshot is ~23 MB and the Pi
# journal can pass 5 MB on a long arm; both go, both are recorded, and nothing
# is deleted -- they are MOVED.
step "the large artefacts out of bench/ and into $ARCHIVE"
if [ "$DRY" -eq 1 ]; then
  say "would: mkdir -p $ARCHIVE"
  say "would: mv $OUT/store-snapshot.sqlite $ARCHIVE/$LABEL-store-snapshot.sqlite  (and sha256 it)"
  say "would: mv any file over 5 MB in $OUT the same way (the Pi journal, if it grew)"
else
  mkdir -p "$ARCHIVE"
  {
    echo "# large artefacts moved out of bench/ for $LABEL, $(now)"
    echo "# CLAUDE.md: nothing over 5 MB under bench/; these are MOVED, never deleted."
  } > "$OUT/90-archived.txt"
  for f in "$OUT/store-snapshot.sqlite" "$OUT/pi-journal.txt"; do
    [ -f "$f" ] || continue
    sz=$(stat -c %s "$f")
    base="$(basename "$f")"
    if [ "$base" = "store-snapshot.sqlite" ] || [ "$sz" -gt 5000000 ]; then
      dest="$ARCHIVE/$LABEL-$base"
      mv "$f" "$dest"
      sha="$(sha256sum "$dest" | awk '{print $1}')"
      echo "$sha  $dest  ($sz bytes)" >> "$OUT/90-archived.txt"
      say "  moved $base ($sz bytes) -> $dest"
    else
      echo "kept in bench/: $f ($sz bytes)" >> "$OUT/90-archived.txt"
    fi
  done
  cat "$OUT/90-archived.txt"
fi

# ------------------------------------------------------------ 9  the end

step "after the arm"
if [ "$DRY" -eq 1 ]; then
  say "would: write $OUT/99-after.txt (unit states, brain /health, the restore verdict)"
else
  {
    echo "# after $LABEL, $(now)"
    echo "window: $T_ARM_START .. $T_ARM_END"
    echo
    echo "\$ systemctl --user is-active $UNITS"
    # shellcheck disable=SC2086
    systemctl --user is-active $UNITS || true
    echo
    echo "\$ curl -s $BRAIN_HEALTH"
    curl -s -m 5 "$BRAIN_HEALTH" || echo "(no answer)"
    echo
    echo
    echo "\$ ls -l bench/15/partD/turns   (must be task 15's directory again)"
    ls -ld "$TURNS_LINK"
    ls "$TURNS_LINK" | head -5
  } > "$OUT/99-after.txt" 2>&1
  cat "$OUT/99-after.txt"
fi

say ""
say "run_arm.sh: $LABEL done, $(now) -> $OUT"
say "next: the other three slots, then"
say "  $UV run python bench/19/partC/abab/abab.py --out bench/19/partC/abab/abab.md"
