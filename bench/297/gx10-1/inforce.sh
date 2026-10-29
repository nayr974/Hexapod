#!/bin/bash
# inforce.sh <label> -- prints, for each runtime module changed in the span,
# source mtime, its __pycache__ .pyc mtime, and the verdict against the child.
REPO=/home/ryan/Repos/Hexapod
SPAN_BASE=b326367e6
LABEL="$1"
echo "### inforce $LABEL  taken $(date -u +%Y-%m-%dT%H:%M:%SZ)"
BP=$(systemctl --user show brain -p MainPID --value)
BCHILD=$(pgrep -P "$BP" | head -1)
PP=$(systemctl --user show perception -p MainPID --value)
PCHILD=$(pgrep -P "$PP" | head -1)
BSTART=$(systemctl --user show brain -p ExecMainStartTimestamp --value)
PSTART=$(systemctl --user show perception -p ExecMainStartTimestamp --value)
BSTART_E=$(date -d "$BSTART" +%s)
PSTART_E=$(date -d "$PSTART" +%s)
echo "brain   MainPID(uv)=$BP child=$BCHILD comm=$(cat /proc/$BCHILD/comm 2>/dev/null) ExecMainStart=$BSTART (epoch $BSTART_E)"
echo "percep  MainPID(uv)=$PP child=$PCHILD comm=$(cat /proc/$PCHILD/comm 2>/dev/null) ExecMainStart=$PSTART (epoch $PSTART_E)"
echo "readings below are OF the brain child $BCHILD unless the path is perception/"
printf "%-52s %-20s %-20s %s\n" MODULE SRC_MTIME PYC_MTIME VERDICT
cd "$REPO" || exit 1
for f in $(git diff --name-only "$SPAN_BASE" HEAD | grep -E '^(brain|mind|social|perception)/src/.*\.py$'); do
  pyc=$(ls -1 "$(dirname "$f")/__pycache__/$(basename "$f" .py)".*.pyc 2>/dev/null | head -1)
  s=$(stat -c %Y "$f" 2>/dev/null)
  if [ -z "$pyc" ]; then printf "%-52s %-20s %-20s %s\n" "$f" "$(date -u -d @$s +%H:%M:%SZ)" "ABSENT" "NO-PYC"; continue; fi
  p=$(stat -c %Y "$pyc")
  if [ "$p" -lt "$s" ]; then v="STALE (pyc OLDER than src by $((s-p))s)"
  elif [ "$p" -ge "$BSTART_E" ]; then v="IN-FORCE (pyc >= src, written at/after child start)"
  else v="IN-FORCE (pyc older than child by $((BSTART_E-p))s but NEWER than src by $((p-s))s)"; fi
  printf "%-52s %-20s %-20s %s\n" "$f" "$(date -u -d @$s +'%m-%d %H:%M:%SZ')" "$(date -u -d @$p +'%m-%d %H:%M:%SZ')" "$v"
done
echo "--- .pth census in the live venv ---"
find "$REPO/.venv" -name '*.pth' -path '*site-packages*' -print0 2>/dev/null | xargs -0 sha256sum 2>/dev/null | sort -k2
echo "--- .pth count: $(find "$REPO/.venv" -name '*.pth' -path '*site-packages*' 2>/dev/null | wc -l) ---"
