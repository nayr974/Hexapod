#!/usr/bin/env bash
# Thirty-second socket precondition check for a cell, from the TTS access log.
#
# Why it exists: on 2026-09-12 a nine-hour-old stand_in_speaker worker was still
# attached to bench19-speak and synthesised every reply a second time.  gx10-1's
# gate counted 3/3 clean throughout, because it watches `reachy` for Ryan's turns
# and never asked how many sockets were speaking on the session it was measuring.
# A cell that begins with two speakers attached should be abandoned in its first
# half-minute, not discarded after ten turns.
#
# Reads the container log directly rather than a follower, so it works whether or
# not a window is armed, and needs no state.
#
#   socketcheck.sh [seconds-back]     default 40
set -uo pipefail
BACK="${1:-40}"
SINCE="$(date -u -d "-${BACK} seconds" +%Y-%m-%dT%H:%M:%SZ)"

# One line per speech POST, reduced to timestamp + client socket.
mapfile -t ROWS < <(docker logs -t --since "$SINCE" qwen3-tts-vc 2>&1 \
  | grep -E 'POST /v1/audio/speech' \
  | sed -E 's/^([0-9T:.-]+Z).*172\.17\.0\.1:([0-9]+).*/\1 \2/')

echo "$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ) socketcheck: last ${BACK}s, ${#ROWS[@]} speech POSTs"
if [ "${#ROWS[@]}" -eq 0 ]; then
  echo "  no synthesis in the window -- cannot tell a quiet rig from a stopped one."
  echo "  CONTROL: the same query over a known-busy window should return rows."
  exit 0
fi

# Distinct sockets, and whether any two were live at once.  Two sockets speaking
# in the same window is the signature; two OVERLAPPING is the proof.
printf '%s\n' "${ROWS[@]}" | awk '
  { n[$2]++; if (!($2 in first)) first[$2]=$1; last[$2]=$1 }
  END {
    for (s in n) printf "  :%-6s n=%-3d %s .. %s\n", s, n[s], first[s], last[s]
    if (length(n) > 1) print "  *** " length(n) " sockets in this window ***"
    else print "  one socket -- clean"
  }' | sort -k2

# Overlap test: sort by first-seen, flag any socket opening before its
# predecessor's last post.  This is what distinguishes sequential runs (fine)
# from concurrent speakers (not fine).
printf '%s\n' "${ROWS[@]}" | awk '
  { if (!($2 in first)) first[$2]=$1; last[$2]=$1 }
  END { for (s in first) print first[s], last[s], s }' | sort | awk '
  NR>1 && $1 < prev_last { print "  OVERLAP: :" prev_s " still posting when :" $3 " opened at " $1; bad++ }
  { prev_last=$2; prev_s=$3 }
  END { if (bad) { print "  >>> REFUSE TO START: " bad " overlapping pair(s). A second speaker is attached."; exit 1 }
        else print "  no overlaps -- no second speaker visible in this window" }'
