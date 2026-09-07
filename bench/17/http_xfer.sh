#!/usr/bin/env bash
# Task 17 A.2: ~10 MB HTTP transfer, gx10-1 -> gx10-2, over the LAN hop.
# The console SPA is one self-contained index.html (50684 B); there is no 10 MB
# asset on the static path, so 10 MB is accumulated by 207 GETs of that same URL
# in a single curl invocation, which reuses the keep-alive connection.
# NOTE: with multiple URLs, curl needs one -o per URL or later bodies go to
# stdout; the arg list below pairs -o /dev/null with every URL.
set -u
URL="http://10.0.0.44:18792/console/"
N=207
args=()
for i in $(seq 1 $N); do args+=(-o /dev/null "$URL"); done
echo "# host: $(hostname)  started: $(date -Is)"
echo "# url: $URL  repeats: $N  (207 x 50684 B = 10491588 B = 10.01 MiB)"
start=$(date +%s.%N)
curl -sS --keepalive-time 60 \
     -w '%{size_download} %{time_total} %{http_code}\n' "${args[@]}" > /tmp/xfer_raw.txt 2>&1
end=$(date +%s.%N)
wall=$(echo "$end - $start" | bc)
awk -v wall="$wall" '{b+=$1; t+=$2; if($3!=200) bad++} END {
  printf "requests:            %d\n", NR;
  printf "non-200 responses:   %d\n", bad+0;
  printf "bytes downloaded:    %d (%.2f MiB)\n", b, b/1048576;
  printf "sum per-request time:%8.3f s\n", t;
  printf "wall clock:          %8.3f s\n", wall;
  printf "throughput (wall):   %8.2f Mbit/s\n", (b*8)/(wall*1000000);
  printf "mean per-request:    %8.2f ms\n", (t/NR)*1000;
}' /tmp/xfer_raw.txt
echo "# finished: $(date -Is)"
