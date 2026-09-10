#!/usr/bin/env bash
# Task 28 B.2: serve the verified checkpoint to gx10-1 over the fabric.
#
# Ryan's change of plan, 2026-09-08: gx10-2's download runs alone on the wired
# uplink (which it saturates at 975 Mb/s of 1000), and gx10-1 takes its copy
# from here over the 200G fabric instead of competing for the same pipe.
#
# The same shape as task 19's 10 MB object: a plain python3 -m http.server,
# read-only by construction, serving ONE directory, bound to the fabric address
# ONLY -- never 0.0.0.0. The Part D bench container's 0.0.0.0 bind is a ruled
# exception for a container that gets torn down; this is not that, and there is
# no reason for this to be reachable from the LAN.
#
# Stopped by PID, never by pattern (CLAUDE.md: pkill -f has twice killed
# something else on this box).
#
#   bench/28/gx10-2/serve_checkpoint.sh start   -> writes the PID file, prints the URL
#   bench/28/gx10-2/serve_checkpoint.sh stop    -> kills that PID and only that PID
#   bench/28/gx10-2/serve_checkpoint.sh status
set -euo pipefail

DIR=/var/tmp/qwen-hf/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4
ADDR=192.168.200.2
PORT=8099
PIDFILE=/var/tmp/qwen-serve.pid
LOG=/var/tmp/qwen-serve.log

case "${1:-status}" in
  start)
    if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
      echo "already running, pid $(cat "$PIDFILE")"; exit 0
    fi
    test -d "$DIR"
    test -f "$DIR/index.txt" || { echo "refusing: no index.txt -- serve only a VERIFIED tree" >&2; exit 3; }
    cd "$DIR"
    nohup python3 -m http.server "$PORT" --bind "$ADDR" --directory "$DIR" >"$LOG" 2>&1 &
    echo $! > "$PIDFILE"
    sleep 1
    kill -0 "$(cat "$PIDFILE")" 2>/dev/null || { echo "failed to start; see $LOG" >&2; exit 1; }
    echo "serving $DIR on http://$ADDR:$PORT/  pid $(cat "$PIDFILE")"
    ss -ltn | grep ":$PORT" || true
    ;;
  stop)
    [ -f "$PIDFILE" ] || { echo "no pid file"; exit 0; }
    pid=$(cat "$PIDFILE")
    if kill -0 "$pid" 2>/dev/null; then
      kill "$pid"; sleep 1
      kill -0 "$pid" 2>/dev/null && { sleep 2; kill -9 "$pid" 2>/dev/null || true; }
      echo "stopped pid $pid"
    else
      echo "pid $pid not running"
    fi
    rm -f "$PIDFILE"
    ;;
  status)
    if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
      echo "running, pid $(cat "$PIDFILE")"; ss -ltn | grep ":$PORT" || true
    else
      echo "not running"
    fi
    ;;
  *) echo "usage: $0 start|stop|status" >&2; exit 2 ;;
esac
