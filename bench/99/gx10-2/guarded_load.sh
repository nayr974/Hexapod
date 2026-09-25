#!/bin/sh
# Task 99 G.2: start a load on gx10-2 UNDER THE WATCHDOG, guard first.
#
# Usage:  guarded_load.sh <load-script> [mem-floor-gib] [pressure-ceil]
# e.g.    guarded_load.sh bench/99/gx10-2/standin_27b.sh 16 20
#
# Order matters and is the point: the watchdog goes up FIRST, awaiting the
# load unit's MainPID, and only then is the load started. There is no window
# in which a load is running unguarded.
#
# Both processes are detached into their own systemd --user units (their own
# cgroups), per CLAUDE.md -- not harness background tasks, which do not
# survive the session, and not nohup, which has no cgroup to kill.
#
# THIS DOES NOT OPEN THE OUTAGE. G.1 requires the live Tier B, TTS and STT to
# be stopped for an announced window before a stand-in loads beside them, and
# that window is Ryan's to open. This script refuses to run while they are up.
set -eu

# --known-shape <worst-observed-GiB> permits a load BESIDE the live engines for
# a shape already measured in the 1 Hz record. It is not a way around G.1: it is
# the narrow case planning ruled on 2026-09-24 for the 4B stand-in, and it
# REQUIRES the worst observed MemAvailable to be passed in, so the number is
# stated at the call site rather than assumed. Anything not measured uses the
# outage path.
KNOWN_SHAPE=""
if [ "${1:-}" = "--known-shape" ]; then
  KNOWN_SHAPE=${2:?--known-shape needs the worst observed MemAvailable in GiB}
  shift 2
fi

LOAD_SCRIPT=${1:?usage: guarded_load.sh [--known-shape <worst-observed-GiB>] <load-script> [mem-floor-gib] [pressure-ceil]}
FLOOR=${2:-16}
CEIL=${3:-20}
HERE=$(cd "$(dirname "$0")" && pwd)
LOAD_UNIT=hexapod-99-standin
WD_UNIT=hexapod-99-watchdog
WD_LOG=$HOME/.local/state/hexapod/log/99-watchdog.log
#: TASK 99 G.3/Part G: the load's OWN log, on disk from the first line. The
#: 16:41Z wedge died with its process and wrote nothing, which is the single
#: reason the 42 GiB host phase is still unnamed. The journal would hold it
#: too, but a file that exists before the first line is written cannot be
#: lost to a wedge that takes the journal's flush with it.
LOAD_LOG=${LOAD_LOG:-$HOME/.local/state/hexapod/log/99-standin-$(date -u +%Y%m%dT%H%M%SZ).log}

[ -x "$LOAD_SCRIPT" ] || { echo "no such load script: $LOAD_SCRIPT" >&2; exit 2; }

# G.1 gate: refuse while the live engines are up.
#
# THE UNIT NAMES ARE EXACT AND THEY ARE --user UNITS. The first version of
# this gate queried the SYSTEM bus for guessed names (hexapod-tier-b-vllm,
# hexapod-tts, hexapod-stt). None of them exist: the engines are
# tier-b-vllm.service, tts-qwen3-vc.service and stt-nemo-speech.service on the
# --user bus. Every probe returned "not active", the gate read that as
# all-clear, and on 2026-09-24 17:5xZ it started the 27B load with all three
# engines running. It was stopped within seconds and nothing was harmed, but
# the gate was the only thing standing between a typo and a second wedge.
#
# So the gate now FAILS CLOSED: a name that does not resolve to a real loaded
# unit is a refusal, not a pass. "I could not find it" and "it is not running"
# are different answers and only one of them is safe.
LIVE=""
MISSING=""
# THE UNIT NAMES ARE CURRENT AS OF 2026-09-25 AND THE GATE FAILS CLOSED ON A
# STALE ONE, WHICH IS WHY THIS LIST HAD TO BE FIXED BEFORE IT COULD BE USED.
# `tier-b-vllm.service` was this list's first entry and has read `not-found`
# since task 102 swapped Tier B to `tier-b-qwen36-a3b.service`; the gate
# therefore refused every load with exit 5. That is the gate behaving
# correctly on a wrong list -- and a gate that always refuses gets worked
# around, which is exactly how check-models.sh went unread from task 72 to
# today. `stt-second-pass.service` (task 108) is added because it is a fourth
# engine on this box now.
for u in tier-b-qwen36-a3b.service tts-qwen3-vc.service \
         stt-nemo-speech.service stt-second-pass.service; do
  state=$(systemctl --user show -p LoadState --value "$u" 2>/dev/null || echo "")
  if [ "$state" != "loaded" ]; then
    MISSING="$MISSING $u"
    continue
  fi
  if systemctl --user is-active --quiet "$u" 2>/dev/null; then LIVE="$LIVE $u"; fi
done
if [ -n "$MISSING" ]; then
  echo "REFUSING: these unit names did not resolve on the --user bus:$MISSING" >&2
  echo "A gate that cannot see the engines cannot certify they are stopped." >&2
  echo "Fix the names before loading anything." >&2
  exit 5
fi
if [ -n "$LIVE" ]; then
  if [ -z "$KNOWN_SHAPE" ]; then
    echo "REFUSING: live engines still active:$LIVE" >&2
    echo "G.1 requires an ANNOUNCED OUTAGE with these stopped before a stand-in" >&2
    echo "loads beside them. That window is Ryan's to open, not this script's." >&2
    echo "A shape already measured in the 1 Hz record may pass --known-shape." >&2
    exit 3
  fi
  # The floor must sit BELOW the worst the shape has actually shown, or the
  # watchdog fires on normal behaviour; and it must sit ABOVE the wedge floor,
  # or it is not a guard. Refuse an incoherent pair rather than run on it.
  if ! awk -v k="$KNOWN_SHAPE" -v f="$FLOOR" 'BEGIN{exit !(k>f)}'; then
    echo "REFUSING: --known-shape $KNOWN_SHAPE GiB is not above the floor $FLOOR GiB." >&2
    echo "The watchdog would fire on this shape's normal behaviour." >&2
    exit 6
  fi
  echo "KNOWN SHAPE: proceeding beside live engines:$LIVE"
  echo "  worst MemAvailable this shape has shown in the 1 Hz record: $KNOWN_SHAPE GiB"
  echo "  watchdog floor for this run: $FLOOR GiB"
  echo "  if this load behaves unlike the record, the watchdog kills it."
fi

systemctl --user reset-failed "$LOAD_UNIT" "$WD_UNIT" 2>/dev/null || true

echo "1/3  watchdog up first, awaiting $LOAD_UNIT (floor ${FLOOR} GiB, ceil ${CEIL})"
systemd-run --user --unit="$WD_UNIT" --collect \
  /usr/bin/python3 "$HERE/watchdog.py" \
    --await-unit --unit "$LOAD_UNIT" --await-seconds 120 \
    --mem-floor-gib "$FLOOR" --pressure-ceil "$CEIL" --log "$WD_LOG"

# Do not start the load until the guard is actually running.
i=0
while [ "$(systemctl --user is-active "$WD_UNIT" 2>/dev/null)" != "active" ]; do
  i=$((i+1)); [ "$i" -gt 40 ] && { echo "watchdog did not come up; nothing started" >&2; exit 4; }
  sleep 0.25
done
echo "     watchdog active. log: $WD_LOG"

echo "2/3  starting the load as $LOAD_UNIT"
echo "     load log: $LOAD_LOG"
: > "$LOAD_LOG"
systemd-run --user --unit="$LOAD_UNIT" --collect \
  --property=StandardOutput="append:$LOAD_LOG" \
  --property=StandardError="append:$LOAD_LOG" \
  "$LOAD_SCRIPT"

echo "3/3  both up. Watch with:"
echo "     tail -f $WD_LOG"
echo "     tail -f $LOAD_LOG"
echo "     systemctl --user status $LOAD_UNIT"
echo "     journalctl --user -u $LOAD_UNIT -f"
echo
echo "     stop both:  systemctl --user stop $LOAD_UNIT $WD_UNIT"
