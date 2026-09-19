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
  # NO PIPELINE. `cmd | grep &` sets $! to GREP, not to cmd, so killing $! leaves
  # `docker logs -f` running forever -- it leaked one per arm on the first dry run.
  # Write the raw log and filter at analysis time instead; the file is small.
  # setsid + </dev/null so nothing holds the caller's stdin/stdout open: a
  # backgrounded job that inherits them makes the parent shell look hung.
  # $! AFTER setsid IS THE WRONG PID. setsid forks, and the CHILD becomes the
  # process-group leader with pgid == its own pid; $! is the short-lived setsid
  # parent, which exits immediately. So the recorded pid names a process that is
  # already gone, `kill -TERM -$pid` targets a group that never existed, and the
  # real follower survives. It cost an 8-hour leaked `docker logs -f` on
  # 2026-09-11 -- reported stopped at 07:15Z, still running at 15:20Z -- after
  # this same class of bug had already been fixed once in this file.
  # The fix: the started process records its OWN pid from inside, then execs.
  # That pid is the group leader, so -$pid is a real group.
  setsid nohup bash -c 'echo $$ > "$1"; exec docker logs -f -t --since 0s qwen3-tts-vc' \
      _ "$P/tts.pid" </dev/null > "$P/tts-raw.txt" 2>&1 &
  setsid nohup bash -c 'echo $$ > "$2"; exec "$1" "$3"' \
      _ "$HOME/repos/Hexapod/bench/28/gx10-2/sampler-speech.sh" "$P/gpu.pid" "$P/gpu.tsv" </dev/null >/dev/null 2>&1 &
  setsid nohup bash -c 'echo $$ > "$3"; python3 "$1/portbytes.py" --header > "$2/ports.tsv"; while :; do python3 "$1/portbytes.py" >> "$2/ports.tsv"; sleep 1; done' \
      _ "$HOME/repos/Hexapod/bench/28/gx10-2" "$P" "$P/ports.pid" </dev/null >/dev/null 2>&1 &
  sleep 1   # let each write its pidfile before we read them back
  "$HOME/repos/Hexapod/bench/28/gx10-2/rdma_mark.sh" "$D/rdma-marks.tsv" "$LBL:start" >/dev/null
  sleep 2
  date -u +%Y-%m-%dT%H:%M:%S.%3NZ > "$P/armed.utc"
  echo "$(cat "$P/armed.utc") ARMED $LBL  tts=$(cat $P/tts.pid) gpu=$(cat $P/gpu.pid) ports=$(cat $P/ports.pid)"
  ;;
stop)
  "$HOME/repos/Hexapod/bench/28/gx10-2/rdma_mark.sh" "$D/rdma-marks.tsv" "$LBL:stop" >/dev/null
  # setsid made each one a process-group leader, so kill the GROUP (-PID) and the
  # children go with it. Killing the leader alone leaves a `sleep` or a child
  # python behind.
  for f in tts gpu ports; do
    p=$(cat "$P/$f.pid" 2>/dev/null) || continue
    [ -n "$p" ] || continue
    kill -TERM -"$p" 2>/dev/null || kill -TERM "$p" 2>/dev/null
    echo "  stopped $f group $p"
  done
  sleep 1
  grep -E 'POST /v1/audio/speech' "$P/tts-raw.txt" > "$P/tts-posts.txt" 2>/dev/null || true

  # BACKFILL, and report the difference rather than hide it.
  # The live follower starts at `--since 0s`, so anything synthesised between the
  # window's true start and the moment this script armed is NOT in tts-raw.txt.
  # In task 28 Part E.2 that cost three completions at the head of a cell, and the
  # empty capture was indistinguishable from a quiet gap until the container log was
  # queried separately -- a 0-byte harvest read as "nothing happened". The container
  # keeps its own history, so ask it for the whole window and merge. A NON-ZERO
  # `backfilled_extra` means the live capture alone was incomplete: that is a
  # finding to report, not a warning to silence.
  A="$(cat "$P/armed.utc" 2>/dev/null)"
  if [ -n "$A" ]; then
    SINCE="$(date -u -d "$A - 30 seconds" +%Y-%m-%dT%H:%M:%SZ 2>/dev/null)"
    if [ -n "$SINCE" ]; then
      docker logs -t --since "$SINCE" qwen3-tts-vc 2>&1 \
        | grep -E 'POST /v1/audio/speech' > "$P/tts-posts-backfilled.txt" || true
      cat "$P/tts-posts.txt" "$P/tts-posts-backfilled.txt" 2>/dev/null \
        | awk '{print $1}' | sort -u > "$P/tts-posts-merged.txt"
    fi
  fi
  LIVE=$(wc -l < "$P/tts-posts.txt" 2>/dev/null || echo 0)
  MERGED=$(wc -l < "$P/tts-posts-merged.txt" 2>/dev/null || echo "$LIVE")
  # A DELIBERATE STOP LEAVES A MARKER, so a watcher can tell it from a death.
  # Without this, "the pid is gone" and "the pid file is gone" both read as DEAD:
  # on 2026-09-19 a watcher on this window fired "A COLLECTOR DIED" seven seconds
  # after a clean teardown, which is the same no-instrument/no-signal confusion
  # this tool already warns about for a quiet rig.
  date -u +%Y-%m-%dT%H:%M:%S.%3NZ > "$P/stopped.utc"
  echo "$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ) STOPPED $LBL  tts_posts_live=$LIVE tts_posts_merged=$MERGED backfilled_extra=$((MERGED-LIVE)) gpu_rows=$(wc -l < "$P/gpu.tsv" 2>/dev/null || echo 0) port_rows=$(wc -l < "$P/ports.tsv" 2>/dev/null || echo 0)"
  echo "  NOTE: gpu.tsv and ports.tsv are point-in-time reads and CANNOT be backfilled."
  ;;
*) echo "usage: arm-replay.sh start|stop <label>" >&2; exit 2 ;;
esac
