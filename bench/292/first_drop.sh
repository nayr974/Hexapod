#!/bin/bash
# first storm drop AT OR AFTER a boot stamp, bounded by seconds-of-day arithmetic (never a string compare).
# Usage: first_drop.sh <logfile> <YYYY-MM-DD> <HH:MM:SS>   (same-day window only)
set -u
F="$1"; DAY="$2"; BOOT="$3"
case "$F" in *.gz) CAT="zcat";; *) CAT="cat";; esac
$CAT "$F" | LC_ALL=C awk -v day="$DAY" -v boot="$BOOT" '
  BEGIN{ split(boot,b,":"); B=b[1]*3600+b[2]*60+b[3] }
  substr($0,1,10)==day {
     split(substr($0,12,12),t,/[:,]/); S=t[1]*3600+t[2]*60+t[3]+t[4]/1000
     if (S < B) next
     if (!probe && /integration roon: reachable/) { probe=S; pl=substr($0,1,23) }
     if (/on_error Connection/) { printf "boot=%s %s  first_drop=%s  probe_at=%s  probe_to_drop_s=%.1f  boot_to_drop_s=%.1f\n", day, boot, substr($0,12,12), (probe?pl:"<none>"), (probe? S-probe : -1), S-B; exit }
  }'
