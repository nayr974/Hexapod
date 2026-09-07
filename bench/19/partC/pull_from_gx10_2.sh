#!/usr/bin/env bash
# bench/19/partC/pull_from_gx10_2.sh -- the reverse-direction transfer task 17
# left open: THIS box (`gx10-1`) pulls a 10 MB file SERVED BY `gx10-2`, three
# times, over the Wi-Fi hop. Task 19's brief: "The reverse-direction transfer
# task 17 left open, this box pulling a 10 MB file served from gx10-2, three
# times, goes here as one line, and closes task 17 A.2."
#
# WHY IT COULD NOT BE MEASURED IN TASK 17 (docs/results/17-...md, A.2, "The
# reverse direction was not measurable, and why"): the only HTTP surface on
# `gx10-1` is the console's static mount, which is GET-only (405 to a POST) and
# stops reading a body at 64 KiB, so no upload throughput could be derived from
# `gx10-2`. Pulling from `gx10-2` instead measures the same direction of the
# hop -- bytes travelling gx10-2 -> gx10-1 -- with a plain GET.
#
# THIS SCRIPT NEVER TOUCHES `gx10-2`. It issues HTTP GETs (and, with --ping, an
# ICMP echo) and nothing else: no ssh, no write, no POST, no configuration. The
# file has to be served BY THAT BOX'S OWN WORKER; if it is not, this script
# prints exactly what to serve and exits 2 without measuring anything.
#
# WHAT IT DOES NOT USE, and why: the three engine ports on `gx10-2` (8013,
# 18801, 8004) could return ten megabytes of synthesised PCM, but that would
# put its GPU in the measurement and make the number a speech-engine number
# rather than a link number. A static file is the whole point.
#
#     bash bench/19/partC/pull_from_gx10_2.sh
#     bash bench/19/partC/pull_from_gx10_2.sh --url http://10.0.0.46:8099/xfer-10mb.bin
#     bash bench/19/partC/pull_from_gx10_2.sh --out bench/19/partC/01-reverse-transfer.txt
#
# Options:
#   --url URL      the file to pull (else $GX10_2_XFER_URL, else the candidates)
#   --host H       gx10-2's address (default 10.0.0.46, or $SPEECH_REMOTE_HOST)
#   --runs N       how many pulls (default 3, which is what the brief asks for)
#   --out FILE     write everything printed here to FILE as well
#   --no-ping      skip the ICMP context line
set -u

HOST="${SPEECH_REMOTE_HOST:-10.0.0.46}"
URL="${GX10_2_XFER_URL:-}"
RUNS=3
OUT=""
PING=1
MIN_BYTES=10485760   # 10 MiB, the size task 17 A.2 used in the other direction

while [ $# -gt 0 ]; do
  case "$1" in
    --url) URL="${2:?--url needs a value}"; shift 2 ;;
    --host) HOST="${2:?--host needs a value}"; shift 2 ;;
    --runs) RUNS="${2:?--runs needs a value}"; shift 2 ;;
    --out) OUT="${2:?--out needs a value}"; shift 2 ;;
    --no-ping) PING=0; shift ;;
    -h|--help) sed -n '2,40p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 64 ;;
  esac
done

# Everything printed goes to stdout and, with --out, to that file too.
if [ -n "$OUT" ]; then
  mkdir -p "$(dirname "$OUT")"
  exec > >(tee "$OUT") 2>&1
fi

# The conventional places to look, in order. The first is the one the message
# below asks `gx10-2`'s worker for, so a box that followed it is found without
# any flag here.
CANDIDATES="
http://$HOST:8099/xfer-10mb.bin
http://$HOST:8099/xfer/xfer-10mb.bin
http://$HOST:8000/xfer-10mb.bin
http://$HOST:8080/xfer-10mb.bin
"

echo "# bench/19/partC/pull_from_gx10_2.sh"
echo "# host: $(hostname)   started: $(date -Is)"
echo "# pulling FROM gx10-2 ($HOST) TO this box; read-only, GET only."
echo

# ---------------------------------------------------------------- find it

probe() {  # $1 = url; echoes the content length, or nothing
  curl -sS -I -m 10 "$1" 2>/dev/null \
    | awk 'BEGIN{IGNORECASE=1} /^content-length:/ {gsub("\r","",$2); print $2; exit}'
}

FOUND=""
LENGTH=0
if [ -n "$URL" ]; then
  LEN="$(probe "$URL")"
  if [ -n "${LEN:-}" ]; then FOUND="$URL"; LENGTH="$LEN"; fi
  echo "probe (given):     $URL  -> ${LEN:-no content-length / no answer}"
else
  for candidate in $CANDIDATES; do
    LEN="$(probe "$candidate")"
    echo "probe:             $candidate  -> ${LEN:-no content-length / no answer}"
    if [ -n "${LEN:-}" ] && [ "$LEN" -ge "$MIN_BYTES" ] 2>/dev/null; then
      FOUND="$candidate"; LENGTH="$LEN"; break
    fi
  done
fi
echo

if [ -z "$FOUND" ] || [ "$LENGTH" -lt "$MIN_BYTES" ] 2>/dev/null; then
  cat <<MESSAGE
NOT MEASURED: no 10 MB file is being served from gx10-2 at any address this
script knows, so nothing was pulled and nothing was written.

WHAT gx10-2's WORKER MUST SERVE (this box must not, and did not, do any of it):

    # on gx10-2, in its own scratch directory, NOT in the repo
    mkdir -p ~/xfer && cd ~/xfer
    head -c 10485760 /dev/urandom > xfer-10mb.bin
    sha256sum xfer-10mb.bin        # record this in gx10-2's results
    python3 -m http.server 8099 --bind ${HOST}

  * exactly 10485760 bytes (10 MiB), the size task 17 A.2 used in the other
    direction, so the two numbers are comparable;
  * random bytes, not a compressible file, so no layer can cheat the transfer;
  * served on ${HOST}:8099 -- task 17 A.1 found that this box's engines answer
    on ${HOST} and not on loopback, so the bind address matters;
  * left up for the length of task 19 Part C's window and then stopped. It is
    an unauthenticated static server on the LAN, so it should serve that one
    directory and nothing else, and not be left running.

Then, on gx10-1:

    bash bench/19/partC/pull_from_gx10_2.sh --out bench/19/partC/01-reverse-transfer.txt

Ask the planning session to pass this to gx10-2's worker; a worker on this box
does not configure that one (CLAUDE.md, "Each worker works on its own box").
MESSAGE
  echo
  echo "# finished (not measured): $(date -Is)"
  exit 2
fi

echo "serving:           $FOUND"
echo "content-length:    $LENGTH bytes ($(awk -v b="$LENGTH" 'BEGIN{printf "%.2f", b/1048576}') MiB)"
echo

# --------------------------------------------------------------- context

if [ "$PING" = "1" ]; then
  echo "# ICMP context, this box -> gx10-2 (task 17 A.2 measured the other way:"
  echo "#   p50 6.7 ms, p95 74.7 ms, 5 of 60 over 50 ms)"
  ping -i 0.5 -c 10 -W 2 "$HOST" 2>&1 | tail -n 2
  echo
fi

# ----------------------------------------------------------- the pulls

echo "# $RUNS sequential pulls, each its own connection, body to /dev/null"
printf '| run | bytes | http | time_total s | curl speed MB/s | throughput Mbit/s |\n'
printf '|---|---|---|---|---|---|\n'
TOTAL_BITS=0
TOTAL_TIME=0
FAILED=0
for i in $(seq 1 "$RUNS"); do
  line="$(curl -sS -o /dev/null -m 300 \
          -w '%{size_download} %{http_code} %{time_total} %{speed_download}' "$FOUND" || echo "0 000 0 0")"
  set -- $line
  bytes="$1"; code="$2"; secs="$3"; speed="$4"
  if [ "$code" != "200" ] || [ "$bytes" -lt "$MIN_BYTES" ] 2>/dev/null; then FAILED=$((FAILED+1)); fi
  printf '| %d | %s | %s | %s | %s | %s |\n' "$i" "$bytes" "$code" \
    "$(awk -v s="$secs" 'BEGIN{printf "%.3f", s}')" \
    "$(awk -v s="$speed" 'BEGIN{printf "%.2f", s/1048576}')" \
    "$(awk -v b="$bytes" -v s="$secs" 'BEGIN{if(s>0) printf "%.2f", (b*8)/(s*1000000); else print "-"}')"
  TOTAL_BITS=$(awk -v t="$TOTAL_BITS" -v b="$bytes" 'BEGIN{print t + b*8}')
  TOTAL_TIME=$(awk -v t="$TOTAL_TIME" -v s="$secs" 'BEGIN{print t + s}')
done
echo
awk -v bits="$TOTAL_BITS" -v secs="$TOTAL_TIME" -v n="$RUNS" 'BEGIN{
  printf "mean over %d pulls: %.3f s each, %.2f Mbit/s\n", n, secs/n, (bits)/(secs*1000000);
}'
echo "failed pulls:      $FAILED"
echo
echo "# For the comparison: task 17 A.2, gx10-1 -> gx10-2, 10.01 MiB as 207"
echo "# serialised GETs: 33.42 Mbit/s wall, 11.95 ms per request; the same"
echo "# 10 MiB over 8 parallel streams: 175.95 Mbit/s."
echo "# finished: $(date -Is)"
[ "$FAILED" -eq 0 ] || exit 1
