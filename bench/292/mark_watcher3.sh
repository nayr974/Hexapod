#!/bin/bash
# Series B, BOUNDED AT +3 h by the owner's ruling (a publish restart for 293's album
# leg and 295 step 2 follows this hand-back). Marks at the new boot +1 h and +3 h.
# Ceiling: +3 h mark + 300 s. Exits on every terminal state of its subject.
set -u
R=/home/ryan/bench-archive/292/child_read.sh
OUT=/home/ryan/bench-archive/292/marks.log
BOOT_E=1793283079              # 2026-10-29T14:11:19Z, the unit's own ExecMainStartTimestamp
BASE_MONO=417023619058         # the 14:11:19Z child
M1=$((BOOT_E+3600)); M3=$((BOOT_E+10800)); CEIL=$((M3+300))
say(){ echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*" >> "$OUT"; }
say "WATCHER3_START pid=$$ boot=$BOOT_E m1=$M1($(date -u -d @$M1 +%H:%M:%SZ)) m3=$M3($(date -u -d @$M3 +%H:%M:%SZ)) ceiling=$CEIL BOUNDED_AT_PLUS3H_BY_RULING"
for spec in "B_plus1h:$M1" "B_plus3h:$M3"; do
  LBL=${spec%%:*}; DL=${spec##*:}
  while :; do
    NOW=$(date -u +%s)
    if [ "$NOW" -ge "$CEIL" ]; then say "CEILING_HIT now=$NOW"; "$R" CEILING >> "$OUT"; exit 3; fi
    AST=$(systemctl --user show brain -p ActiveState --value)
    if [ "$AST" != "active" ]; then say "TERMINAL unit_state=$AST"; "$R" UNIT_NOT_ACTIVE >> "$OUT"; exit 4; fi
    MONO=$(systemctl --user show brain -p ExecMainStartTimestampMonotonic --value)
    if [ "$MONO" != "$BASE_MONO" ]; then
      say "TERMINAL RESTART_DETECTED mono $BASE_MONO -> $MONO -- series B's subject destroyed; NOT re-dating a third time"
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
say "WATCHER3_DONE series B bounded at +3 h, both marks taken"
exit 0
