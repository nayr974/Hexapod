#!/usr/bin/env bash
# Task 28: arm every gx10-2 instrument for one of gx10-1's replays, in one command.
#
#   bench/28/gx10-2/arm-replay.sh start <label>
#   bench/28/gx10-2/arm-replay.sh stop  <label>
#
# WHAT IT STARTS, and why each earns its place:
#   1. TTS POST timestamps at millisecond resolution (docker logs -f -t).
#      gx10-1 asked for this ABOVE the GPU trace, and it is right to: tonight's
#      root cause was found by anchoring its trace's t0 against these timestamps
#      (four clauses agreeing within 3 ms). The engine writes no timestamps of its
#      own -- docker supplies them. Without it the analysis is one clock arguing
#      with itself.
#   2. per-service bytes via ss (:8004 Tier B, :8013 TTS, :18801 STT) at 1 Hz.
#      True per-service attribution; the RDMA counters cannot see HTTP at all.
#   3. GPU per-process memory + whole-card power at 2 s.
#      For THIS run the prediction is that it shows nothing -- gx10-1 predicts a
#      deterministic ~800 ms dry gap with no GPU anomaly. So it is a NEGATIVE
#      CONTROL, and it is only worth anything because the prediction was made
#      before the run.
#   4. fabric RDMA marks at the boundaries: flat confirms no NCCL is running.
set -uo pipefail
ACT="${1:?usage: arm-replay.sh start|stop <label>}"
LBL="${2:?}"
D="$HOME/repos/Hexapod/bench/28/gx10-2/replay"
mkdir -p "$D"
P="$D/$LBL"

case "$ACT" in
start)
  mkdir -p "$P"
  docker logs -f -t --since 0s qwen3-tts-vc 2>&1 | grep --line-buffered -E 'POST /v1/audio/speech' > "$P/tts-posts.txt" &
  echo $! > "$P/tts.pid"
  "$HOME/repos/Hexapod/bench/28/gx10-2/sampler-speech.sh" "$P/gpu.tsv" >/dev/null 2>&1 &
  echo $! > "$P/gpu.pid"
  ( python3 "$HOME/repos/Hexapod/bench/28/gx10-2/portbytes.py" --header > "$P/ports.tsv"
    while :; do python3 "$HOME/repos/Hexapod/bench/28/gx10-2/portbytes.py" >> "$P/ports.tsv"; sleep 1; done ) &
  echo $! > "$P/ports.pid"
  "$HOME/repos/Hexapod/bench/28/gx10-2/rdma_mark.sh" "$D/rdma-marks.tsv" "$LBL:start" >/dev/null
  sleep 2
  echo "$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ) ARMED $LBL  tts=$(cat $P/tts.pid) gpu=$(cat $P/gpu.pid) ports=$(cat $P/ports.pid)"
  ;;
stop)
  "$HOME/repos/Hexapod/bench/28/gx10-2/rdma_mark.sh" "$D/rdma-marks.tsv" "$LBL:stop" >/dev/null
  for f in tts gpu ports; do
    p=$(cat "$P/$f.pid" 2>/dev/null) && [ -n "$p" ] && kill "$p" 2>/dev/null && echo "  stopped $f $p"
  done
  sleep 1
  echo "$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ) STOPPED $LBL  tts_posts=$(wc -l < "$P/tts-posts.txt" 2>/dev/null || echo 0) gpu_rows=$(wc -l < "$P/gpu.tsv" 2>/dev/null || echo 0) port_rows=$(wc -l < "$P/ports.tsv" 2>/dev/null || echo 0)"
  ;;
*) echo "usage: arm-replay.sh start|stop <label>" >&2; exit 2 ;;
esac
