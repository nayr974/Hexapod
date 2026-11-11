#!/usr/bin/env bash
# 434 (1): fetch ONLY the original's shards that hold ngram_embedding (raw/ngram-shards.tsv,
# derived from the original's model.safetensors.index.json at the live README's pin) with curl,
# public repo, no token, no HF cache. Engine up. Refuses unless shards + output + 50 GB fit.
set -u
B=/home/ryan/bench-archive/434
D=$B/hf; RAW=$B/raw; LOG=$RAW/download.log
REV=de4b8e4d43b917e7706784d8bb445c9af86a3540
REPO=https://huggingface.co/Qwen/Qwen3.8-Flash-Next/resolve/$REV
OUTPUT_B=102500000000   # arm E output bound: FP8 shards 51.2 GB + packed table 51.2 GB + rewritten body shards
MARGIN_B=50000000000
mkdir -p "$D" "$RAW"
mapfile -t FILES < <(awk -F'\t' 'NR>1 && $1!="TOTAL"{print $1}' "$RAW/ngram-shards.tsv")
TOTAL=$(awk -F'\t' '$1=="TOTAL"{print $2}' "$RAW/ngram-shards.tsv")
HAVE=0; for f in "${FILES[@]}"; do HAVE=$((HAVE + $(stat -c %s "$D/$f" 2>/dev/null || echo 0))); done
AVAIL=$(df -B1 --output=avail / | tail -1 | tr -d ' ')
NEED=$(( TOTAL - HAVE + OUTPUT_B + MARGIN_B ))
echo "$(date -u +%FT%TZ) files=${#FILES[@]} total=$TOTAL have=$HAVE avail=$AVAIL need(shards_left+output+50GB)=$NEED" >> "$LOG"
if [ "$AVAIL" -lt "$NEED" ]; then echo "$(date -u +%FT%TZ) REFUSED: avail $AVAIL < need $NEED" >> "$LOG"; exit 3; fi
T0=$(date +%s)
for f in "${FILES[@]}"; do
  SZ=$(awk -F'\t' -v f="$f" '$1==f{print $2}' "$RAW/ngram-shards.tsv")
  [ "$(stat -c %s "$D/$f" 2>/dev/null || echo 0)" = "$SZ" ] && { echo "$(date -u +%FT%TZ) have $f" >> "$LOG"; continue; }
  t0=$(date +%s)
  curl -sSL --fail --retry 20 --retry-all-errors --retry-delay 5 -C - -o "$D/$f" "$REPO/$f" 2>> "$LOG"
  echo "$(date -u +%FT%TZ) fetched $f rc=$? size=$(stat -c %s "$D/$f") in $(( $(date +%s) - t0 ))s" >> "$LOG"
done
echo "$(date -u +%FT%TZ) download done in $(( $(date +%s) - T0 ))s; avail $(df -B1 --output=avail / | tail -1)" >> "$LOG"
cd "$D" && for f in "${FILES[@]}"; do
  S=$(sha256sum "$f" | cut -d' ' -f1); O=$(awk -F'\t' -v f="$f" '$1==f{print $5}' "$RAW/ngram-shards.tsv")
  echo "$S  $(stat -c %s "$f")  $f  lfs_oid=$O  $([ "$S" = "$O" ] && echo MATCH || echo MISMATCH)"
done > "$RAW/sha256-shards.txt"
echo "$(date -u +%FT%TZ) sha256 done: $(grep -c ' MATCH$' "$RAW/sha256-shards.txt") MATCH, $(grep -c MISMATCH "$RAW/sha256-shards.txt") MISMATCH" >> "$LOG"
