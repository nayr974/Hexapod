#!/usr/bin/env bash
# socket_sample.sh <outdir> <end ISO8601 UTC>
#
# The per-peer count the ENGINE LOGS cannot give. Window 1 showed
# stt-nemo-speech with "0 lines naming gx10-1" and that was an artefact: uvicorn
# writes the peer address per request, NeMo-Speech.cpp writes none at all. A
# WebSocket session is a socket, though, so `ss` can see it even when nothing
# logs it.
#
# One row per established connection per sample: the engine, the peer address,
# and the state. A session that lasts N seconds appears in N rows; the count
# that matters is DISTINCT peers and distinct (peer, port) sessions, not rows.
#
# Deliberately a SEPARATE process from window_log.sh: that script is already
# running under a 1 Hz loop and bash re-reads a script as it executes, so
# editing it to add this would risk corrupting a live window.
set -u
OUT="$1"; END="$2"
e=$(date -u -d "$END" +%s)
printf 'utc\tport\tengine\tpeer\tstate\n' > "$OUT/sockets.tsv"
while [ "$(date -u +%s)" -lt "$e" ]; do
  t=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  # -H drops the header, -n keeps numbers, -t is TCP. State and the two
  # addresses are columns 1, 4 and 5.
  ss -Htn state established 2>/dev/null | awk -v t="$t" '
    { local=$3; peer=$4
      n=split(local, lp, ":"); port=lp[n]
      if (port=="8004") eng="tier-b"
      else if (port=="8013") eng="tts"
      else if (port=="18801") eng="stt"
      else next
      printf "%s\t%s\t%s\t%s\t%s\n", t, port, eng, peer, "established" }' >> "$OUT/sockets.tsv"
  sleep 1
done

{
  echo "# sockets seen on the three engine ports, window $END"
  echo "# rows are per-sample; a session lasting N seconds appears N times."
  echo
  printf '%-8s %-22s %8s %8s\n' engine peer samples ""
  awk -F'\t' 'NR>1{k=$3"\t"$4; c[k]++} END{for (k in c){split(k,a,"\t"); printf "%-8s %-22s %8d\n", a[1], a[2], c[k]}}' \
      "$OUT/sockets.tsv" | sort
  echo
  echo "# distinct peers per engine"
  awk -F'\t' 'NR>1{split($4,p,":"); k=$3"\t"p[1]; seen[k]=1} END{for (k in seen){split(k,a,"\t"); print "  " a[1] "  " a[2]}}' \
      "$OUT/sockets.tsv" | sort
} > "$OUT/SOCKETS.md"
