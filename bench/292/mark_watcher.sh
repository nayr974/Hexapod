#!/bin/bash
# ONE watcher: takes the t0+1h / t0+3h / t0+6h marks on the brain's real child.
# Ceiling: last mark + 300 s. Exits on every terminal state (unit down, child gone,
# restart => marks are re-dated and the watcher stops because the subject is destroyed).
set -u
R=/home/ryan/bench-archive/292/child_read.sh
OUT=/home/ryan/bench-archive/292/marks.log
T0=1793279128
BASE_MONO=378127895965
M1=$((T0+3600)); M2=$((T0+10800)); M3=$((T0+21600)); CEIL=$((M3+300))
say(){ echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*" >> "$OUT"; }
say "WATCHER_START pid=$$ t0=$T0 m1=$M1 m2=$M2 m3=$M3 ceiling=$CEIL base_mono=$BASE_MONO"
for spec in "MARK_plus1h:$M1" "MARK_plus3h:$M2" "MARK_plus6h:$M3"; do
  LBL=${spec%%:*}; DL=${spec##*:}
  while :; do
    NOW=$(date -u +%s)
    if [ "$NOW" -ge "$CEIL" ]; then say "CEILING_HIT now=$NOW"; "$R" CEILING >> "$OUT"; exit 3; fi
    MONO=$(systemctl --user show brain -p ExecMainStartTimestampMonotonic --value)
    AST=$(systemctl --user show brain -p ActiveState --value)
    if [ "$AST" != "active" ]; then say "TERMINAL unit_state=$AST"; "$R" UNIT_NOT_ACTIVE >> "$OUT"; exit 4; fi
    if [ "$MONO" != "$BASE_MONO" ]; then
      say "TERMINAL RESTART_DETECTED old_mono=$BASE_MONO new_mono=$MONO -- step 4's subject destroyed, marks must be re-dated"
      "$R" AFTER_RESTART >> "$OUT"; exit 5
    fi
    if ! pgrep -P "$(systemctl --user show brain -p MainPID --value)" >/dev/null 2>&1; then
      say "TERMINAL NO_CHILD"; "$R" NO_CHILD >> "$OUT"; exit 6
    fi
    [ "$NOW" -ge "$DL" ] && break
    REM=$((DL-NOW)); [ "$REM" -gt 60 ] && REM=60
    sleep "$REM"
  done
  "$R" "$LBL" >> "$OUT"
done
say "WATCHER_DONE all three marks taken"
exit 0
