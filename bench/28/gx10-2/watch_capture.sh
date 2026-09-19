#!/usr/bin/env bash
# Wake when a capture's collectors stop, and say WHICH kind of stop it was.
#
# Written after a watcher on the t50 window fired "A COLLECTOR DIED" seven
# seconds after a clean teardown on 2026-09-19. It read pid files; a clean stop
# removes them, so "no instrument" and "instrument failed" produced the same
# alarm -- the confusion this box has now recorded in five different tools.
#
#   watch_capture.sh <label> [poll-seconds]
#
# Exits 0 on a deliberate stop (arm-replay.sh writes stopped.utc), 1 on a death.
set -uo pipefail
L="${1:?usage: watch_capture.sh <label> [poll]}"
POLL="${2:-60}"
P="$HOME/repos/Hexapod/bench/28/gx10-2/replay/$L"

alive() {  # every collector still running?
  for f in tts gpu ports; do
    [ -f "$P/$f.pid" ] || return 1
    kill -0 "$(cat "$P/$f.pid")" 2>/dev/null || return 1
  done
  return 0
}

while alive; do sleep "$POLL"; done

NOW="$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)"
if [ -f "$P/stopped.utc" ]; then
  echo "$NOW  $L stopped DELIBERATELY at $(cat "$P/stopped.utc") -- not a fault"
  exit 0
fi
echo "$NOW  $L: collectors gone with NO stop marker -- this is a DEATH"
for f in tts gpu ports; do
  if [ -f "$P/$f.pid" ]; then
    p=$(cat "$P/$f.pid")
    kill -0 "$p" 2>/dev/null && echo "  $f pid $p ALIVE" || echo "  $f pid $p gone"
  else
    echo "  $f pid file absent"
  fi
done
echo "  rows at the time: gpu=$(wc -l < "$P/gpu.tsv" 2>/dev/null || echo 0) ports=$(wc -l < "$P/ports.tsv" 2>/dev/null || echo 0)"
echo "  NOTE gpu.tsv and ports.tsv cannot be backfilled; the TTS log can."
exit 1
