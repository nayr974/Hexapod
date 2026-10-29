#!/bin/bash
# inforce.sh <label> -- for each runtime module changed in the span: source
# mtime, its __pycache__ .pyc mtime, and the verdict against its OWN unit's
# ExecMainStartTimestamp. Prints which pid each reading is OF.
REPO=/home/ryan/Repos/Hexapod
SPAN_BASE=56f3bfd6
LABEL="$1"
echo "### inforce $LABEL  taken $(date -u +%Y-%m-%dT%H:%M:%SZ)  live HEAD $(cd $REPO && git rev-parse --short=9 HEAD)"
BP=$(systemctl --user show brain -p MainPID --value)
BCHILD=$(pgrep -P "$BP" | head -1)
PP=$(systemctl --user show perception -p MainPID --value)
PCHILD=$(pgrep -P "$PP" | head -1)
BSTART=$(systemctl --user show brain -p ExecMainStartTimestamp --value)
PSTART=$(systemctl --user show perception -p ExecMainStartTimestamp --value)
BSTART_E=$(date -d "$BSTART" +%s); PSTART_E=$(date -d "$PSTART" +%s)
echo "brain  MainPID(uv LAUNCHER)=$BP name=$(awk '/^Name:/{print $2}' /proc/$BP/status 2>/dev/null) fds=$(ls /proc/$BP/fd 2>/dev/null|wc -l) threads=$(awk '/^Threads:/{print $2}' /proc/$BP/status 2>/dev/null)"
echo "brain  REAL CHILD pid=$BCHILD name=$(awk '/^Name:/{print $2}' /proc/$BCHILD/status 2>/dev/null) fds=$(ls /proc/$BCHILD/fd 2>/dev/null|wc -l) threads=$(awk '/^Threads:/{print $2}' /proc/$BCHILD/status 2>/dev/null) ExecMainStart=$BSTART (epoch $BSTART_E)"
echo "percep MainPID(uv LAUNCHER)=$PP  REAL CHILD pid=$PCHILD name=$(awk '/^Name:/{print $2}' /proc/$PCHILD/status 2>/dev/null) ExecMainStart=$PSTART (epoch $PSTART_E)"
cd "$REPO" || exit 1
MODS=$(git diff --name-only "$SPAN_BASE" HEAD | grep -E '^(brain|mind|social|perception|body)/src/.*\.py$')
echo "modules in span $SPAN_BASE..HEAD: $(echo "$MODS" | grep -c .)"
printf "%-46s %-16s %-16s %-7s %s\n" MODULE SRC_MTIME PYC_MTIME READING_OF VERDICT
for f in $MODS; do
  case "$f" in perception/*) U=percep; UE=$PSTART_E; UP=$PCHILD;; *) U=brain; UE=$BSTART_E; UP=$BCHILD;; esac
  pyc=$(ls -1 "$(dirname "$f")/__pycache__/$(basename "$f" .py)".*.pyc 2>/dev/null | head -1)
  s=$(stat -c %Y "$f" 2>/dev/null)
  if [ -z "$pyc" ]; then printf "%-46s %-16s %-16s %-7s %s\n" "$f" "$(date -u -d @$s +'%m-%d %H:%M:%SZ')" ABSENT "$UP" "NO-PYC"; continue; fi
  p=$(stat -c %Y "$pyc")
  if [ "$p" -lt "$s" ]; then v="STALE (pyc OLDER than src by $((s-p))s)"
  elif [ "$p" -ge "$UE" ]; then v="IN-FORCE (pyc newer than src by $((p-s))s, written $((p-UE))s AFTER $U child start)"
  else v="pyc $((UE-p))s OLDER than $U child, but NEWER than src by $((p-s))s -> IN-FORCE"; fi
  printf "%-46s %-16s %-16s %-7s %s\n" "$f" "$(date -u -d @$s +'%m-%d %H:%M:%SZ')" "$(date -u -d @$p +'%m-%d %H:%M:%SZ')" "$UP" "$v"
done
echo "--- .pth census, live venv site-packages ---"
find "$REPO/.venv" -name '*.pth' -path '*site-packages*' -print0 2>/dev/null | xargs -0 sha256sum 2>/dev/null | sort -k2
echo "--- .pth COUNT: $(find "$REPO/.venv" -name '*.pth' -path '*site-packages*' 2>/dev/null | wc -l) (expected 5 on gx10-1) ---"
