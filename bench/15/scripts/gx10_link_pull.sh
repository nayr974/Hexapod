#!/bin/bash
# bench/15/scripts/gx10_link_pull.sh -- task 15 Part C, robot -> GX10 over the link.
#
#     bash bench/15/scripts/gx10_link_pull.sh
#
# Runs on the GX10. Pulls the robot's 10 MB test file three times over the head
# link (the robot's IPv6 link-local, zoned to enP7s7) and prints status, bytes,
# wall time and B/s per run. Requires pi_serve_start.sh to have been run on the
# robot first. Writes only stdout.
PI6='fe80::cc0:6cb1:816e:f2e5'
F='%{http_code} %{size_download} B  %{time_total} s  %{speed_download} B/s\n'
echo "### Part C: robot -> GX10, 10 MB pulled over the link by the GX10, 3 runs"
echo "## link -- the robot temp static server, [${PI6}%enP7s7]:18999   (pid 332394 on the Pi)"
for i in 1 2 3; do
  printf '  run %d  %s  ' "$i" "$(date -u +%H:%M:%S.%3NZ)"
  curl -s -o /dev/null --max-time 120 -w "$F" "http://[${PI6}%25enP7s7]:18999/bench15-throughput-10MB.bin"
done
echo
echo "### the rrrobot debug API over the link (expected to fail: it binds 0.0.0.0, IPv4 only,"
echo "### and the link has no IPv4 address)"
printf '  '; curl -s -o /dev/null --max-time 10 -w "$F" "http://[${PI6}%25enP7s7]:8765/camera/latest.jpg" || echo "  curl exit=$?"
