#!/usr/bin/env bash
# Task 25 B.2: pull the DeepSeek V4 Flash DSpark checkpoint from gx10-2 over the FABRIC.
#
# Ryan's decision, 2026-09-08 ~03:28Z: only gx10-2 fetches from the Hub, so the
# wired uplink is not shared; gx10-1's copy comes from gx10-2 over 192.168.200.0/30.
# This is also the fabric-throughput number task 19 left open, so the timing is
# recorded properly rather than eyeballed.
#
# Server: gx10-2 serves /var/tmp/glm-5.3-flash-nvfp4/ read-only on :8099 with
# `python3 -m http.server`, which SERIALISES concurrent connections. Consequences,
# all of them deliberate here:
#   * the per-file rate is the server's single-thread rate; only the aggregate
#     can benefit from parallelism, and it may not benefit at all;
#   * while one 17-20 GiB shard is being served the other streams sit in the
#     accept queue and look stalled. THAT IS NOT A HANG. Do not abort on it.
#     `ss -tin dst 192.168.200.2:8099` showing exactly one stream moving is the
#     serialisation; record it and let it run.
#   * so JOBS defaults to 4, not 8, and there is NO per-file timeout. A short
#     `curl -m` would kill a queued stream that was about to be served.
#   * no range/resume: a broken stream means refetching that whole file. The
#     per-file sha256 below is what says which one.
#
# Transport: parallel curls under `xargs -P$JOBS`. `aria2c` is NOT installed on
# this box and installing it needs sudo, which a worker does not have, so `-x8`
# was not an option; and with no range support on the server `-s1` per file would
# be all it could do anyway.
#
# Integrity: THREE-WAY, and the sources are compared with each other.
#   1. index.txt        served by gx10-2: `sha256  size  name` per row, its hash
#                       already confirmed there against its own local file
#   2. checkpoint-filelist.txt  `size<TAB>name` for all 32 files, recorded HERE
#                       from the Hub's own API before any download
#   3. sha256sum of what actually lands on this box
# 1 vs 2 is checked BEFORE the transfer -- if they disagree that is gx10-2's copy
# being wrong, and the script stops and says so rather than moving 184 GiB.
# 3 vs 1 is checked here after the transfer; 3 vs the Hub's own published sha256
# is the separate `verify_shards.py` pass, the same checker that did the drafter.
#
# Usage:  ./fetch-from-gx10-2.sh     (only after the orchestrator says go)
set -uo pipefail

SRC="${SRC:-http://192.168.200.2:8099}"
DEST="${DEST:-/var/tmp/deepseek-v4-flash-dspark-ablit}"
BENCH="$(cd "$(dirname "$0")" && pwd)"
HUBLIST="$BENCH/checkpoint-filelist.txt"      # size<TAB>name, from the Hub
LOG="$BENCH/checkpoint-fabric-fetch.log"
IDX="$BENCH/index-from-gx10-2.txt"
IF=enp1s0f0np0
JOBS="${JOBS:-4}"

command -v curl >/dev/null || { echo "no curl" >&2; exit 2; }
[ -f "$HUBLIST" ] || { echo "missing $HUBLIST" >&2; exit 2; }
mkdir -p "$DEST"

# ---- 0. the server, and its index ------------------------------------------
if ! curl -fsS -m 15 -o "$IDX" "$SRC/index.txt"; then
  echo "cannot fetch $SRC/index.txt -- is gx10-2 serving yet?" >&2
  exit 3
fi

{
  echo "===== B.2 checkpoint over the fabric: $SRC -> $DEST ====="
  echo "host          : gx10-1 (node 1)   start $(date -Is)"
  echo "server        : gx10-2 python3 -m http.server on :8099, read-only,"
  echo "                no resume, no integrity check, one stream per file"
  echo "transport     : xargs -P$JOBS + curl $(curl --version | head -1 | awk '{print $2}')"
  echo "                (aria2c not installed; installing it needs sudo)"
  echo "                no per-file timeout: the server serialises, so a queued"
  echo "                stream sitting idle is expected, not a hang"
  echo "index.txt     : $(wc -l < "$IDX") lines, $(awk 'NF && $1!~/^#/' "$IDX" | wc -l) data rows, saved to $IDX"
  echo "                (comment lines start with #; sha256 of '-' means a non-LFS"
  echo "                 file the Hub publishes no hash for -- size is checked instead)"
  echo "hub list      : $(wc -l < "$HUBLIST") rows, $(awk -F'\t' '{s+=$1} END{print s}' "$HUBLIST") B"
  echo "df before     : $(df -B1 "$DEST" | tail -1)"
  echo "rx_bytes($IF) before: $(cat /sys/class/net/$IF/statistics/rx_bytes)"
} > "$LOG"

# ---- 1. cross-check the two sources BEFORE moving 184 GiB -------------------
awk -F'\t' 'NR==FNR{hub[$2]=$1; next}
  { name=$3; for(i=4;i<=NF;i++) name=name" "$i;
    if (!(name in hub)) { print "  ONLY-ON-SERVER " name; bad++ }
    else { if (hub[name]+0 != $2+0) { print "  SIZE DISAGREES " name ": index " $2 " vs hub " hub[name]; bad++ } ; seen[name]=1 } }
  END { for (n in hub) if (!(n in seen)) { print "  ONLY-ON-HUB " n; bad++ }
        print "index.txt vs the Hub list: " (bad+0) " disagreement(s)" }' \
  "$HUBLIST" <(awk 'NF && $1!~/^#/ {print $1"\t"$2"\t"$3}' "$IDX") >> "$LOG"
if grep -q 'disagreement(s)' "$LOG" && ! grep -q '0 disagreement' "$LOG"; then
  echo "index.txt and the Hub list disagree -- see $LOG; stopping before the transfer." >&2
  tail -20 "$LOG" >&2
  exit 4
fi

# ---- 2. the transfer --------------------------------------------------------
(
  sleep 60
  a=$(cat /sys/class/net/$IF/statistics/rx_bytes); t0=$(date +%s)
  sleep 10
  b=$(cat /sys/class/net/$IF/statistics/rx_bytes); t1=$(date +%s)
  echo "$b $a $t1 $t0" | awk -v now="$(date -Is)" -v ifn="$IF" \
    '{d=($1-$2)/($3-$4); printf "mid-transfer 10 s sample @ %s: %.0f B/s = %.1f MB/s = %.2f Gb/s on %s\n", now, d, d/1e6, d*8/1e9, ifn}' >> "$LOG"
) &
SAMPLER=$!

# A one-shot look at the sockets 90 s in, so the serialisation is on the record
# rather than in someone's memory.
( sleep 90; { echo "--- ss -tin dst 192.168.200.2:8099 at $(date -Is) ---";
  ss -tin "dst 192.168.200.2:8099" 2>&1 | head -40; } >> "$LOG" ) &
SSPROBE=$!

T0=$(date +%s.%N)
awk 'NF && $1!~/^#/ {name=$3; for(i=4;i<=NF;i++) name=name" "$i; print name}' "$IDX" | xargs -P "$JOBS" -I{} \
  curl -fsS --retry 3 --retry-delay 2 --create-dirs -o "$DEST/{}" "$SRC/{}" \
  >> "$LOG" 2>&1
RC=$?
T1=$(date +%s.%N)
kill $SAMPLER $SSPROBE 2>/dev/null

RXA=$(cat /sys/class/net/$IF/statistics/rx_bytes)
DU=$(du -sb "$DEST" | cut -f1)
{
  echo "curl-fleet exit=$RC   end $(date -Is)"
  awk -v t0="$T0" -v t1="$T1" -v du="$DU" 'BEGIN{
    d=t1-t0; printf "wall          : %.3f s (%.1f min)\n", d, d/60;
    printf "bytes on disk : %d B = %.2f GiB\n", du, du/1073741824;
    printf "aggregate rate: %.1f MB/s = %.2f Gb/s\n", du/d/1e6, du*8/d/1e9}'
  echo "rx_bytes($IF) after : $RXA"
  echo "df after      : $(df -B1 "$DEST" | tail -1)"
} >> "$LOG"

# ---- 3. size + sha256 against index.txt (source 1) --------------------------
{
  echo "--- per-row check against gx10-2's index.txt ---"
  shaok=0; sizeok=0; bad=0
  while read -r want_sha want_size name; do
    case "$want_sha" in \#*) continue;; esac
    [ -n "${name:-}" ] || continue
    f="$DEST/$name"
    if [ ! -f "$f" ]; then echo "  MISSING $name"; bad=$((bad+1)); continue; fi
    got_size=$(stat -c %s "$f")
    if [ "$got_size" != "$want_size" ]; then echo "  SIZE $name: $got_size != $want_size"; bad=$((bad+1)); continue; fi
    if [ "$want_sha" = "-" ]; then
      echo "  OK   $name  $got_size B  (non-LFS, size only -- the Hub publishes no hash)"
      sizeok=$((sizeok+1)); continue
    fi
    got_sha=$(sha256sum "$f" | cut -d" " -f1)
    if [ "$got_sha" != "$want_sha" ]; then echo "  SHA $name: $got_sha != $want_sha"; bad=$((bad+1)); continue; fi
    echo "  OK   $name  $got_size B  sha256=$got_sha"
    shaok=$((shaok+1))
  done < "$IDX"
  echo "index.txt check: $shaok sha256 ok, $sizeok size-only ok, $bad bad"
} >> "$LOG"

tail -25 "$LOG"
echo
echo "next, in order:"
echo "  1. cp /home/ryan/Repos/GLM-5.3-Flash-NVFP4-DFlash2-2x-DGX-Spark/chat_template_mm.jinja $DEST/"
echo "  2. the second, independent verification -- the Hub's own sha256, same checker as the drafter:"
echo "     /home/ryan/.venvs/hf24/bin/python $BENCH/verify_shards.py \\"
echo "       drowzeys/keys-GLM-5.3-Flash-NVFP4-ablit-l15-45-anchorstock $DEST \\"
echo "       | tee $BENCH/checkpoint-verify.txt"
echo "     (needs the token: run it inside ( set -a; . ~/.config/hexapod/hf.env; set +a; ... ))"
echo "  3. quant_method from the landed config.json, with the uv venv, never system python3:"
echo "     /home/ryan/.venvs/hf24/bin/python -c \"import json;c=json.load(open('$DEST/config.json'));print(c['architectures'],c.get('model_type'),c.get('quantization_config',{}).get('quant_method'))\""
exit $RC
