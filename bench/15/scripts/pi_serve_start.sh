#!/bin/bash
# bench/15/scripts/pi_serve_start.sh -- task 15 Part C, the robot's test server.
#
#     ssh pollen@10.0.0.43 'bash -s' < bench/15/scripts/pi_serve_start.sh
#
# Runs ON THE ROBOT. Writes 10 MB of urandom to /tmp/bench15 (tmpfs, so the SD
# card is not the bottleneck) and starts `python3 -m http.server 18999
# --bind ::`, printing the PID it must later be stopped by (never by pattern).
# Both the file and the server are removed in partC/09-cleanup.txt.
set -e
mkdir -p /tmp/bench15
head -c 10485760 /dev/urandom > /tmp/bench15/bench15-throughput-10MB.bin
ls -l /tmp/bench15/bench15-throughput-10MB.bin
sha256sum /tmp/bench15/bench15-throughput-10MB.bin
nohup python3 -m http.server 18999 --bind :: --directory /tmp/bench15 \
    > /tmp/bench15/httpd.log 2>&1 &
echo "PI_HTTPD_PID=$!"
sleep 1
curl -s -o /dev/null -w "self test: http=%{http_code} size=%{size_download} time=%{time_total}\n" \
    http://127.0.0.1:18999/bench15-throughput-10MB.bin
ss -tlnp 2>/dev/null | grep 18999 || true
date -u +%Y-%m-%dT%H:%M:%SZ
