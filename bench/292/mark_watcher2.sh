#!/bin/bash
# ONE watcher across the ruled restart.
# Phase 1: keep taking the 03:23:03Z child's remaining marks (+3h/+6h from t0) while
#          ExecMainStartTimestampMonotonic is unchanged.
# Phase 2: on a change, record the restart, latch the NEW boot, and take a FRESH
#          +1h/+3h/+6h series dated from the NEW child's own start.
# Ceilings: phase-1 marks expire at their own deadlines; the whole run is hard-capped.
set -u
R=/home/ryan/bench-archive/292/child_read.sh
OUT=/home/ryan/bench-archive/292/marks.log
T0=1793279128                 # 13:05:28Z, the old series' t0
OLD_MONO=378127895965         # the 03:23:03Z child
HARD_CAP=$(( $(date -u +%s) + 36000 ))   # 10 h from arming, absolute
say(){ echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*" >> "$OUT"; }
say "WATCHER2_START pid=$$ old_mono=$OLD_MONO hard_cap=$HARD_CAP ($(date -u -d @$HARD_CAP +%Y-%m-%dT%H:%M:%SZ))"

mono(){ systemctl --user show brain -p ExecMainStartTimestampMonotonic --value; }
state(){ systemctl --user show brain -p ActiveState --value; }

PHASE=1
declare -a PENDING=( "OLD_plus3h:$((T0+10800))" "OLD_plus6h:$((T0+21600))" )
while :; do
  NOW=$(date -u +%s)
  if [ "$NOW" -ge "$HARD_CAP" ]; then say "HARD_CAP_HIT"; "$R" HARD_CAP >> "$OUT"; exit 3; fi
  M=$(mono); S=$(state)
  if [ "$S" != "active" ]; then say "unit_state=$S (transient during the ruled restart?)"; sleep 10; continue; fi
  if [ "$PHASE" = 1 ] && [ "$M" != "$OLD_MONO" ]; then
    NEWSTART=$(systemctl --user show brain -p ExecMainStartTimestamp --value)
    NEW_E=$(date -u -d "$NEWSTART" +%s)
    say "RESTART_DETECTED old_mono=$OLD_MONO new_mono=$M new_boot='$NEWSTART' epoch=$NEW_E -- the 03:23:03Z series ENDS here; marks RE-DATED from the new boot"
    "$R" NEW_CHILD_FIRST_READ >> "$OUT"
    NEW_MONO=$M; PHASE=2
    PENDING=( "NEW_plus1h:$((NEW_E+3600))" "NEW_plus3h:$((NEW_E+10800))" "NEW_plus6h:$((NEW_E+21600))" )
    continue
  fi
  if [ "$PHASE" = 2 ] && [ "$M" != "$NEW_MONO" ]; then
    say "TERMINAL SECOND_RESTART new series' subject destroyed too (mono $NEW_MONO -> $M); not re-dating twice"
    "$R" AFTER_SECOND_RESTART >> "$OUT"; exit 5
  fi
  # take any pending mark whose deadline has passed; drop ones already missed in phase 1
  REMAIN=()
  for spec in "${PENDING[@]}"; do
    LBL=${spec%%:*}; DL=${spec##*:}
    if [ "$NOW" -ge "$DL" ]; then "$R" "$LBL" >> "$OUT"; else REMAIN+=( "$spec" ); fi
  done
  PENDING=( ${REMAIN[@]+"${REMAIN[@]}"} )
  if [ "${#PENDING[@]}" -eq 0 ] && [ "$PHASE" = 2 ]; then say "WATCHER2_DONE all new-child marks taken"; exit 0; fi
  sleep 30
done
