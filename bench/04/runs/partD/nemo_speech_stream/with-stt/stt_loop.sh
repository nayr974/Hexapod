#!/usr/bin/env bash
set -u
W="$1"; E="$2"; PY="$3"; MANIFEST="$4"; REPO="$5"
n=0
while [ ! -f "$W/STOP" ]; do
  n=$((n+1))
  if [ "$n" = 1 ]; then d="$W/stt"; else d="$W/stt-$n"; fi
  mkdir -p "$d"
  echo "[$(date -Is)] stt pass $n -> $d" >> "$W/stt_loop.log"
  "$PY" "$REPO/bench/04/stream_feed.py" --engine "$E" \
      --manifest "$MANIFEST" --gap 1.0 --out "$d" \
      > "$d/stream_feed.log" 2>&1
  echo "[$(date -Is)] stt pass $n exited rc=$?" >> "$W/stt_loop.log"
  [ -f "$W/STOP" ] && break
  sleep 1
done
echo "[$(date -Is)] stt loop done after $n pass(es)" >> "$W/stt_loop.log"
