#!/usr/bin/env bash
# Task 21 Part D.1: what one `systemctl --user stop stt-nemo-speech` costs, and
# how it ends. One cycle per run: start the unit, wait for /health, time the
# stop, read Result/ExecMainCode/ExecMainStatus back off systemd.
#
# WHY THIS IS A SCRIPT AND NOT A MEASUREMENT IN THE RESULTS ALREADY: the
# session that wrote the unit change (task 21 Part D) does not own unit actions
# on this box -- another session owned the brain and the units while it worked.
# So the change is written and the measurement is handed over, with the exact
# commands, rather than guessed at.
#
# HOW TO GET THE BEFORE AND THE AFTER
#   1. BEFORE: run this ONCE WITHOUT running `make units-install` first. The
#      installed copy in ~/.config/systemd/user is still the committed text as
#      of task 19 -- no ExecStop, TimeoutStopSec=60 -- and step 0 below prints
#      what the installed unit actually says, so the record cannot be wrong
#      about which text was measured.
#   2. `make units-install`  (installs the task 21 text: ExecStop=-/bin/kill
#      -INT $MAINPID, TimeoutStopSec=10, and daemon-reload).
#   3. AFTER: run this again.
# Nothing here edits, copies or installs a unit file: the only way the text
# under measurement changes is `make units-install`, run by hand between the
# two passes.
#
# THE SECOND VARIABLE, and the reason the 60 s stop is believed to need one:
# `--hold-client` opens a realtime WebSocket to the engine and holds it open
# ACROSS the stop. Task 09's stops -- no client, engine seconds old -- returned
# in under a second; task 19 B.2's stop -- the voice gateway's socket open,
# engine up 1 d 4 h -- timed out at 60 s and was SIGKILLed. Run each pass both
# ways to settle which of the two it is:
#     ./measure_stt_stop.sh before            ./measure_stt_stop.sh before --hold-client
#     make units-install
#     ./measure_stt_stop.sh after             ./measure_stt_stop.sh after  --hold-client
#
# WHAT IT NEEDS, and what it refuses:
#   * the TTS engine healthy on 127.0.0.1:8013. The unit's third ExecStartPre
#     is a 600 s barrier on it, so on the REMOTE speech arm (make speech-remote)
#     this start would hang for ten minutes and then refuse. Checked up front.
#   * the STT unit not already running. Checked up front.
#   * --yes, because it starts and stops a unit.
# It never uses sudo, never kills by pattern, and leaves the unit stopped and
# its failed state reset -- the state it found it in.
#
# Output: bench/21/partD/<label>[-client]-stop.txt, and the same on stdout.
set -u -o pipefail

UNIT=stt-nemo-speech
HEALTH=http://127.0.0.1:18801/health
TTS_HEALTH=http://127.0.0.1:8013/health
START_TIMEOUT=${START_TIMEOUT:-240}
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

label=""; hold=0; yes=0
for arg in "$@"; do
  case "$arg" in
    --hold-client) hold=1 ;;
    --yes|-y) yes=1 ;;
    -h|--help) sed -n '2,45p' "$0"; exit 0 ;;
    -*) echo "unknown flag: $arg" >&2; exit 2 ;;
    *) label="$arg" ;;
  esac
done
[ -n "$label" ] || { echo "usage: $0 <before|after> [--hold-client] --yes" >&2; exit 2; }
out="$HERE/${label}$([ "$hold" = 1 ] && echo -client)-stop.txt"

say() { printf '%s\n' "$*" | tee -a "$out"; }
run() { printf '\n$ %s\n' "$*" | tee -a "$out"; "$@" 2>&1 | tee -a "$out"; }

: > "$out"
say "# stt stop measurement -- label=$label hold_client=$hold"
say "# host $(hostname), $(date -u +%Y-%m-%dT%H:%M:%SZ), systemd $(systemctl --version | head -1)"

# ---- step 0: which unit text is about to be measured -----------------------
say ""
say "## the installed unit text (this is what the stop will obey)"
run systemctl --user show "$UNIT" \
    -p FragmentPath -p ExecStop -p TimeoutStopUSec -p KillSignal -p KillMode \
    -p Restart -p SuccessExitStatus -p ActiveState -p SubState -p Result

stop_usec=$(systemctl --user show "$UNIT" -p TimeoutStopUSec --value)
has_execstop=$(systemctl --user show "$UNIT" -p ExecStop --value)
case "$label:$stop_usec" in
  before:10s|before:10000000) say "!! WARNING: the installed unit ALREADY says TimeoutStopSec=10 --"
                              say "!! this is the AFTER text. Did units-install already run?" ;;
  after:1min|after:60s)       say "!! WARNING: the installed unit still says TimeoutStopSec=60 --"
                              say "!! this is the BEFORE text. Run \`make units-install\` first." ;;
esac
[ "$label" = after ] && [ -z "$has_execstop" ] && \
  say "!! WARNING: the installed unit has no ExecStop; the after text should have one."

# ---- preconditions ---------------------------------------------------------
state=$(systemctl --user is-active "$UNIT" || true)
if [ "$state" = active ]; then
  say "REFUSING: $UNIT is already active. This script owns the whole start/stop cycle."
  exit 1
fi
if ! curl -sf -m 2 "$TTS_HEALTH" >/dev/null; then
  say "REFUSING: nothing healthy on $TTS_HEALTH."
  say "  The unit's third ExecStartPre waits 600 s for the local TTS engine, so a"
  say "  start on the remote speech arm would hang and then refuse. Either run this"
  say "  on the local arm (\`make speech-local\`) or start tts-qwen3-vc first."
  exit 1
fi
if [ "$yes" != 1 ]; then
  say "This would: start $UNIT, wait for /health, stop it, and read the result back."
  say "Re-run with --yes."
  exit 2
fi

# ---- step 1: start, and wait for /health -----------------------------------
say ""
say "## start"
t0=${EPOCHREALTIME/,/.}
systemctl --user start "$UNIT" 2>&1 | tee -a "$out"
ready=""
for _ in $(seq 1 "$START_TIMEOUT"); do
  if curl -sf -m 2 "$HEALTH" >/dev/null; then ready=yes; break; fi
  sleep 1
done
t1=${EPOCHREALTIME/,/.}
say "start -> /health 200: $(awk -v a="$t0" -v b="$t1" 'BEGIN{printf "%.1f", b-a}') s (ready=${ready:-NO})"
[ -n "$ready" ] || { say "REFUSING to time a stop of an engine that never became healthy."; \
                     run systemctl --user status "$UNIT" --no-pager -l; exit 1; }
mainpid=$(systemctl --user show "$UNIT" -p MainPID --value)
say "MainPID=$mainpid"

# ---- step 1b: optionally hold a realtime socket open across the stop -------
# A raw WebSocket handshake on fd 3, kept open by this shell. No dependency,
# no venv, no audio: the point is only that a client connection exists, which
# is the condition task 19's 60 s stop had and task 09's sub-second stops did
# not. The engine answers `session.created` on connect.
if [ "$hold" = 1 ]; then
  say ""
  say "## holding a client socket open"
  if exec 3<>/dev/tcp/127.0.0.1/18801; then
    printf 'GET /v1/realtime HTTP/1.1\r\nHost: 127.0.0.1:18801\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: AAAAAAAAAAAAAAAAAAAAAA==\r\nSec-WebSocket-Version: 13\r\n\r\n' >&3
    IFS= read -r -t 5 line <&3 || line="(no reply)"
    say "handshake: ${line%$'\r'}"
    case "$line" in *101*) say "socket is open and stays open across the stop" ;;
                    *) say "!! the engine did not upgrade the socket; the hold may be worthless" ;; esac
  else
    say "!! could not connect to 127.0.0.1:18801; measuring without a client"
    hold=0
  fi
fi

# ---- step 2: the measurement ----------------------------------------------
say ""
say "## stop"
s0=${EPOCHREALTIME/,/.}
systemctl --user stop "$UNIT" 2>&1 | tee -a "$out"
s1=${EPOCHREALTIME/,/.}
stop_s=$(awk -v a="$s0" -v b="$s1" 'BEGIN{printf "%.2f", b-a}')
say "STOP TOOK ${stop_s} s   (label=$label, hold_client=$hold)"
[ "$hold" = 1 ] && exec 3<&- 2>/dev/null

# ---- step 3: how it ended --------------------------------------------------
say ""
say "## how it ended"
run systemctl --user show "$UNIT" \
    -p ActiveState -p SubState -p Result -p ExecMainCode -p ExecMainStatus \
    -p ExecMainPID -p NRestarts -p ActiveEnterTimestamp -p InactiveEnterTimestamp
run journalctl --user -u "$UNIT" --since "-3 min" --no-pager -o short-iso
run bash -c "ss -ltn | grep 18801 || echo 'port 18801 free'"
run bash -c "grep -E 'MemFree|Cached:' /proc/meminfo"

# ---- step 4: leave it as it was found -------------------------------------
if [ "$(systemctl --user is-failed "$UNIT" || true)" = failed ]; then
  say ""
  say "## the unit is failed (a stop that ends in systemd's SIGKILL is Result=timeout);"
  say "## resetting that state so the box is left as it was found"
  run systemctl --user reset-failed "$UNIT"
fi
say ""
say "one line for the results table:"
say "| $label | $([ "$hold" = 1 ] && echo 'client held' || echo 'no client') | ${stop_s} s | $(systemctl --user show "$UNIT" -p Result --value) | $(systemctl --user show "$UNIT" -p ExecMainCode --value) / $(systemctl --user show "$UNIT" -p ExecMainStatus --value) |"
say ""
say "written to $out"
