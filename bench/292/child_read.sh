#!/bin/bash
# One reading of the brain's REAL child (pgrep -P the uv launcher). Prints the pid it is OF.
# Usage: child_read.sh <label>
LABEL="${1:-read}"
NOW_E=$(date -u +%s); NOW_S=$(date -u +%Y-%m-%dT%H:%M:%SZ)
MP=$(systemctl --user show brain -p MainPID --value)
START=$(systemctl --user show brain -p ExecMainStartTimestamp --value)
START_E=$(systemctl --user show brain -p ExecMainStartTimestampMonotonic --value)
if [ -z "$MP" ] || [ "$MP" = "0" ]; then
  echo "$LABEL ts=$NOW_S VERDICT=UNIT_DOWN mainpid=$MP"; exit 10
fi
MPNAME=$(awk '/^Name:/{print $2}' /proc/$MP/status 2>/dev/null)
KIDS=$(pgrep -P "$MP" | tr '\n' ',' | sed 's/,$//')
CH=$(pgrep -P "$MP" | head -1)
if [ -z "$CH" ]; then
  echo "$LABEL ts=$NOW_S VERDICT=NO_CHILD launcher=$MP/$MPNAME"; exit 11
fi
CNAME=$(awk '/^Name:/{print $2}' /proc/$CH/status 2>/dev/null)
THR=$(awk '/^Threads:/{print $2}' /proc/$CH/status 2>/dev/null)
RSS=$(awk '/^VmRSS:/{print $2}' /proc/$CH/status 2>/dev/null)
FDS=$(ls /proc/$CH/fd 2>/dev/null | wc -l)
AGE=$(ps -o etimes= -p "$CH" 2>/dev/null | tr -d ' ')
# live socket count to the Roon core (established, by the child), without printing addresses
SOCKS=$(ls -l /proc/$CH/fd 2>/dev/null | grep -c 'socket:')
echo "$LABEL ts=$NOW_S epoch=$NOW_E launcher_pid=$MP/$MPNAME launcher_thr=$(awk '/^Threads:/{print $2}' /proc/$MP/status) OF_pid=$CH/$CNAME kids_of_launcher=[$KIDS] child_age_s=$AGE threads=$THR rss_kb=$RSS fds=$FDS sockfds=$SOCKS unit_started=$START unit_mono=$START_E"
