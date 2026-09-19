#!/usr/bin/env bash
# Serve a directory to gx10-1 over the point-to-point fabric link, and NOTHING else.
#
# BINDS 192.168.200.2 ONLY, never 0.0.0.0. This box also carries 10.0.0.45 and
# 10.0.0.46 on the house LAN and :3389 RDP; a 0.0.0.0 bind would publish the
# payloads to the whole house. 192.168.200.2/30 is a two-address point-to-point
# to gx10-1 at 192.168.200.1 and reaches nothing else.
#
#   serve-payloads.sh <dir> <port>      # foreground; Ctrl-C or kill to stop
set -euo pipefail
D="${1:?usage: serve-payloads.sh <dir> <port>}"
P="${2:?usage: serve-payloads.sh <dir> <port>}"
[ -d "$D" ] || { echo "no such directory: $D" >&2; exit 2; }
ss -ltn "sport = :$P" 2>/dev/null | grep -q ":$P" && { echo "port $P already in use" >&2; exit 3; }
echo "$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ) serving $D on http://192.168.200.2:$P/ (fabric only)"
ls -la "$D" | sed 's/^/  /'
exec python3 -m http.server "$P" --bind 192.168.200.2 --directory "$D"
