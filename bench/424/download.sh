#!/usr/bin/env bash
# 424: fetch the screen's files from the public HF repo with curl (no token, no HF cache).
# Free space is read before each file; a file that would leave < 30 GB spare is refused.
set -u
D=/home/ryan/bench-archive/424/hf
RAW=/home/ryan/bench-archive/424/raw
REPO=https://huggingface.co/unsloth/Qwen3.8-Flash-Next-GGUF/resolve/main
mkdir -p "$D/UD-IQ4_XS" "$D/engram" "$RAW"
LOG=$RAW/download.log
curl -s "https://huggingface.co/api/models/unsloth/Qwen3.8-Flash-Next-GGUF/tree/main?recursive=true" > "$RAW/hf-tree.json"
curl -s "https://huggingface.co/api/models/unsloth/Qwen3.8-Flash-Next-GGUF" > "$RAW/hf-model.json"
size_of() { python3 -c "import json,sys;print(next(f['size'] for f in json.load(open('$RAW/hf-tree.json')) if f['path']==sys.argv[1]))" "$1"; }
oid_of() { python3 -c "import json,sys;f=next(f for f in json.load(open('$RAW/hf-tree.json')) if f['path']==sys.argv[1]);print((f.get('lfs') or {}).get('oid',''))" "$1"; }
for P in UD-IQ4_XS/Qwen3.8-Flash-Next-UD-IQ4_XS-00001-of-00004.gguf \
         UD-IQ4_XS/Qwen3.8-Flash-Next-UD-IQ4_XS-00002-of-00004.gguf \
         UD-IQ4_XS/Qwen3.8-Flash-Next-UD-IQ4_XS-00003-of-00004.gguf \
         engram/set_split.py engram/README.md \
         engram/Qwen3.8-Flash-Next-engram-Q8_0.gguf_file \
         engram/Qwen3.8-Flash-Next-engram-BF16.gguf_file; do
  SZ=$(size_of "$P"); HAVE=$(stat -c %s "$D/$P" 2>/dev/null || echo 0)
  AVAIL=$(df -B1 --output=avail / | tail -1 | tr -d ' ')
  NEED=$(( SZ - HAVE ))
  SPARE=$(( AVAIL - NEED ))
  echo "$(date -u +%FT%TZ) $P size=$SZ have=$HAVE avail=$AVAIL spare_after=$SPARE" >> "$LOG"
  if [ "$SPARE" -lt 30000000000 ]; then echo "$(date -u +%FT%TZ) REFUSED $P: would leave $SPARE B < 30 GB" >> "$LOG"; continue; fi
  if [ "$HAVE" -ne "$SZ" ]; then
    t0=$(date +%s)
    curl -sSL --fail --retry 20 --retry-all-errors --retry-delay 5 -C - -o "$D/$P" "$REPO/$P" 2>> "$LOG"
    echo "$(date -u +%FT%TZ) fetched $P rc=$? in $(( $(date +%s) - t0 ))s" >> "$LOG"
  fi
done
cd "$D" && for P in UD-IQ4_XS/*.gguf engram/*; do
  S=$(sha256sum "$P" | cut -d' ' -f1); O=$(oid_of "$P")
  echo "$S  $(stat -c %s "$P")  $P  lfs_oid=${O:-none}  $([ -z "$O" ] && echo n/a || { [ "$S" = "$O" ] && echo MATCH || echo MISMATCH; })"
done > "$RAW/sha256.txt"
echo "$(date -u +%FT%TZ) done; df: $(df -B1G --output=avail / | tail -1)" >> "$LOG"
