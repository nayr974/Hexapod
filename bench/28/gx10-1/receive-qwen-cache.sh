#!/usr/bin/env bash
# Task 28 B.2: receive the Qwen base tree from gx10-2 into an HF CACHE LAYOUT.
#
# NOT task 25's flat-tree fetch. The recipe resolves the model only through
# $HF_CACHE/hub/models--<repo>/refs/main -> snapshots/<rev>/, and both serve.sh
# and prepare-hybrid.sh fail "checkpoint not found" without it.
#
# THE ONE THING THAT MATTERS: fetch blobs/ ONLY, never through snapshots/.
# python3 -m http.server FOLLOWS symlinks, so curling snapshots/<rev>/<name>
# returns the right bytes and downloads all 126 GiB a SECOND time. The blobs are
# the whole payload; the snapshot is names pointing at them, rebuilt locally.
#
# And the rebuilt targets MUST stay relative: the recipe mounts the cache at /hf
# inside the container, so an absolute host path resolves on the host and not in
# the container -- a confusing failure instead of a clear one.
set -uo pipefail

SRC="${SRC:-http://192.168.200.2:8099}"
CACHE="${CACHE:-/var/tmp/hf-qwen28}"
REPO_DIR="$CACHE/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4"
JOBS="${JOBS:-4}"          # http.server serialises; 4 as task 25, not 8
IF=enp1s0f0np0
LOG="${LOG:-$HOME/Repos/Hexapod/bench/28/gx10-1/B2-receive.log}"

mkdir -p "$REPO_DIR/blobs" "$REPO_DIR/refs"
cd "$REPO_DIR" || exit 2

{
echo "===== task 28 B.2 receive: $SRC -> $REPO_DIR ====="
echo "start $(date -Is)   jobs $JOBS   iface $IF"
echo "df before: $(df -BG --output=avail / | tail -1 | tr -d ' ')"
echo "rx_bytes before: $(cat /sys/class/net/$IF/statistics/rx_bytes)"
} > "$LOG"

# ---- the two maps, verified against what gx10-2 published --------------------
for f in index.txt links.txt RECEIVE.md; do
  curl -fsS -m 60 -o "$f" "$SRC/$f" || { echo "cannot fetch $f" | tee -a "$LOG"; exit 3; }
done
echo "index.txt sha256 $(sha256sum index.txt | cut -d' ' -f1)" >> "$LOG"
echo "links.txt sha256 $(sha256sum links.txt | cut -d' ' -f1)" >> "$LOG"

REV="$(curl -fsS -m 30 "$SRC/refs/main")" || { echo "cannot fetch refs/main" | tee -a "$LOG"; exit 3; }
printf '%s' "$REV" > refs/main
echo "revision $REV" >> "$LOG"

# ---- the blob list, from links.txt: the payload, each exactly once -----------
awk -F'\t' '$0 !~ /^#/ && NF==2 {print $2}' links.txt | sed 's|^\.\./\.\./blobs/||' | sort -u > /tmp/qwen-blobs.$$
N=$(wc -l < /tmp/qwen-blobs.$$)
echo "blobs to fetch: $N (unique; the snapshot's $(grep -vc '^#' links.txt) names all point into these)" >> "$LOG"

# ---- fetch, whole files, no ranges (http.server ignores Range) ---------------
xargs -a /tmp/qwen-blobs.$$ -P"$JOBS" -I{} sh -c '
  b="{}"
  [ -s "blobs/$b" ] && exit 0
  curl -fsS -o "blobs/$b.part" "'"$SRC"'/blobs/$b" && mv "blobs/$b.part" "blobs/$b"
' 2>>"$LOG"

# ---- rebuild the snapshot names as RELATIVE symlinks ------------------------
mkdir -p "snapshots/$REV"
( cd "snapshots/$REV" || exit 2
  while IFS=$'\t' read -r n t; do
    [ "${n#\#}" = "$n" ] || continue
    [ -n "$n" ] && [ -n "$t" ] || continue
    mkdir -p "$(dirname "$n")"
    ln -sfn "$t" "$n"
  done < ../../links.txt )

{
echo "rx_bytes after : $(cat /sys/class/net/$IF/statistics/rx_bytes)"
echo "df after       : $(df -BG --output=avail / | tail -1 | tr -d ' ')"
echo "blobs on disk  : $(ls blobs | wc -l) of $N"
echo "symlinks made  : $(find "snapshots/$REV" -type l | wc -l)"
echo "end $(date -Is)"
} >> "$LOG"
rm -f /tmp/qwen-blobs.$$
echo "receive done -> $LOG"
