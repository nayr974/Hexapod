#!/usr/bin/env bash
# Task 07 Part B — read-only LAN measurement against the Reachy Mini.
#
# READ-ONLY BY CONSTRUCTION. Every HTTP request below is a GET against a route
# whose handler is documented read-only in endpoints.md. No POST is issued, no
# acting route is named, no SSH login is attempted. Do not add one.
#
# Usage:  bash bench/07/partB/probe.sh [ADDR]
# ADDR defaults to the first non-comment line of bench/07/partB/reachy-address.txt
set -u
cd "$(dirname "$0")/../../.." || exit 1
OUT=bench/07/partB/logs
mkdir -p "$OUT"
ADDR="${1:-$(grep -v '^#' bench/07/partB/reachy-address.txt | head -1 | tr -d '[:space:]')}"
ETH=enP7s7
WIFI=wlP9s9
echo "== probe.sh start $(date -u -Is) addr=$ADDR =="

# ---------------------------------------------------------------- 0. context
{ date -u -Is; echo "--- ip -br addr ---"; ip -br addr;
  echo "--- ip route ---"; ip route;
  echo "--- nmcli device status ---"; nmcli -t device status 2>&1; } > "$OUT/00-context.txt" 2>&1

# ------------------------------------------------------------ 1. mDNS browse
timeout 25 avahi-browse -a -t -r > "$OUT/10-avahi-browse.txt" 2>&1
echo "avahi-browse exit=$?" >> "$OUT/10-avahi-browse.txt"
{ echo "--- avahi-resolve -n reachy-mini.local ---"; timeout 10 avahi-resolve -n reachy-mini.local 2>&1
  echo "--- avahi-resolve -n reachy.local ---";      timeout 10 avahi-resolve -n reachy.local 2>&1
  echo "--- avahi-resolve -a $ADDR ---";             timeout 10 avahi-resolve -a "$ADDR" 2>&1
  echo "--- getent hosts reachy-mini.local ---";     getent hosts reachy-mini.local 2>&1; echo "exit=$?"
  echo "--- getent hosts reachy.local ---";          getent hosts reachy.local 2>&1; echo "exit=$?"
} > "$OUT/11-mdns-resolve.txt" 2>&1

# ------------------------------------------------------- 2. neighbour / ARP
{ echo "--- ip neigh ---"; ip neigh
  echo "--- arp -an ---"; arp -an 2>&1
} > "$OUT/20-neighbours.txt" 2>&1
python3 - "$ADDR" > "$OUT/21-pi-ouis.txt" 2>&1 <<'PY'
import re, subprocess, sys
PI_OUI = {"b8:27:eb":"Raspberry Pi Foundation","dc:a6:32":"Raspberry Pi Trading",
          "e4:5f:01":"Raspberry Pi Trading","d8:3a:dd":"Raspberry Pi Ltd",
          "2c:cf:67":"Raspberry Pi Ltd"}
out = subprocess.run(["ip","neigh"],capture_output=True,text=True).stdout
print("target:", sys.argv[1]); print("--- 10.0.0.0/24 neighbours with a Raspberry Pi OUI ---")
hit=False
for line in out.splitlines():
    m=re.match(r"^(\S+).*?lladdr (\S+)",line)
    if not m: continue
    ip,mac=m.group(1),m.group(2).lower()
    if not ip.startswith("10.0.0."): continue
    o=mac[:8]
    if o in PI_OUI:
        hit=True; print(f"{ip}\t{mac}\t{PI_OUI[o]}\t{'<-- TARGET' if ip==sys.argv[1] else ''}")
if not hit: print("(none)")
print("--- all 10.0.0.0/24 neighbours ---")
for line in out.splitlines():
    if line.startswith("10.0.0."): print(line)
PY

# ----------------------------------------------------------------- 3. pings
for IF in "$ETH" "$WIFI"; do
  state=$(cat "/sys/class/net/$IF/operstate" 2>/dev/null || echo missing)
  echo "interface $IF operstate=$state" > "$OUT/30-ping-$IF.txt"
  if [ "$state" != "up" ]; then
    echo "SKIPPED: $IF is '$state', not up — no ping run." >> "$OUT/30-ping-$IF.txt"
    continue
  fi
  echo "cmd: ping -c 60 -i 1 -I $IF $ADDR" >> "$OUT/30-ping-$IF.txt"
  echo "start $(date -u -Is)" >> "$OUT/30-ping-$IF.txt"
  ping -c 60 -i 1 -I "$IF" "$ADDR" >> "$OUT/30-ping-$IF.txt" 2>&1
  echo "exit=$? end $(date -u -Is)" >> "$OUT/30-ping-$IF.txt"
done
python3 - "$OUT" "$ETH" "$WIFI" > "$OUT/31-ping-stats.txt" 2>&1 <<'PY'
import re,sys,statistics as st
out=sys.argv[1]
def pct(v,p):
    if not v: return None
    s=sorted(v); k=(len(s)-1)*p/100; f=int(k)
    return s[f] if f+1>=len(s) else s[f]+(s[f+1]-s[f])*(k-f)
for iface in sys.argv[2:]:
    path=f"{out}/30-ping-{iface}.txt"
    try: txt=open(path).read()
    except OSError: print(f"{iface}: no file"); continue
    if "SKIPPED" in txt:
        print(f"{iface}: SKIPPED (interface not up)"); continue
    rtt=[float(m) for m in re.findall(r"time=([\d.]+) ms",txt)]
    loss=re.search(r"([\d.]+)% packet loss",txt)
    print(f"{iface}: replies={len(rtt)} loss={loss.group(1)+'%' if loss else '?'}")
    if rtt:
        print(f"  p50={pct(rtt,50):.3f} ms  p95={pct(rtt,95):.3f} ms  max={max(rtt):.3f} ms "
              f"min={min(rtt):.3f} ms mean={st.fmean(rtt):.3f} ms")
PY

# -------------------------------------------------- 4. TCP connect timing x5
python3 - "$ADDR" > "$OUT/40-tcp-connect.txt" 2>&1 <<'PY'
import socket,statistics as st,sys,time
addr=sys.argv[1]
# Read-only ports only: 8765 debug API, 8000 SDK daemon (GET routes), 7860 gradio,
# 22 sshd (connect only, banner not read, NO login).
for port,what in ((8765,"rrrobot debug API"),(8000,"reachy-mini-daemon"),
                  (7860,"gradio (expected refused)"),(22,"sshd (connect only)")):
    ts=[];err=None
    for _ in range(5):
        s=socket.socket(); s.settimeout(3); t0=time.perf_counter()
        try:
            s.connect((addr,port)); ts.append((time.perf_counter()-t0)*1000)
        except Exception as e: err=f"{type(e).__name__}: {e}"; break
        finally: s.close()
        time.sleep(0.2)
    if ts:
        print(f"{addr}:{port} ({what}) OPEN  n={len(ts)} "
              f"min={min(ts):.2f} median={st.median(ts):.2f} max={max(ts):.2f} ms")
    else:
        print(f"{addr}:{port} ({what}) CLOSED/UNREACHABLE  {err}")
PY

# ------------------------------------------------- 5. read-only HTTP probes
probe() { # probe <label> <url> [accept]
  local label="$1" url="$2"
  local body="$OUT/5x-body-$label"
  local timing
  timing=$(curl -s -m 5 -o "$body.raw" -w '%{time_connect} %{time_total} %{http_code} %{size_download}' "$url" 2>&1)
  local rc=$?
  echo "== $label"
  echo "   url:    $url"
  echo "   result: time_connect time_total http_code size_download = $timing (curl exit $rc)"
  if [ -s "$body.raw" ]; then
    head -c 4096 "$body.raw" > "$body.head4k"
    echo "   body:   $body.head4k ($(stat -c%s "$body.raw") bytes total, first 4 KB saved)"
  else
    echo "   body:   (empty)"
    rm -f "$body.raw"
  fi
}
{
echo "All GETs. Every route below is read-only per bench/07/partB/endpoints.md."
echo "date: $(date -u -Is)"
probe "8765-root"           "http://$ADDR:8765/"
probe "8765-movement-status" "http://$ADDR:8765/movement/status"
probe "8765-emotion-status"  "http://$ADDR:8765/emotion/status"
probe "8765-commanded-pose"  "http://$ADDR:8765/commanded_pose.json"
probe "8765-audio-events"    "http://$ADDR:8765/audio/events?n=5"
probe "8765-camera-frame"    "http://$ADDR:8765/camera/latest.jpg"
probe "8000-app-status"      "http://$ADDR:8000/api/apps/current-app-status"
probe "8000-volume-current"  "http://$ADDR:8000/api/volume/current"
probe "8000-camera-specs"    "http://$ADDR:8000/api/camera/specs"
probe "7860-gradio-root"     "http://$ADDR:7860/"
} > "$OUT/50-http-probes.txt" 2>&1
# the camera frame is binary; keep it whole for the transfer test's reference
[ -f "$OUT/5x-body-8765-camera-frame.raw" ] && mv "$OUT/5x-body-8765-camera-frame.raw" "$OUT/5x-camera-frame.jpg"
rm -f "$OUT/5x-body-8765-camera-frame.head4k"

# ----------------------------------------------- 6. WebSocket: no Pi target
cat > "$OUT/60-websocket.txt" <<EOF
No WebSocket connect test was run against the Reachy.

Reason, from source: the rrrobot app on the Pi exposes no WebSocket server.
Every WebSocket in robot/ is an OUTBOUND client —
  REACHYD_URL   ws://localhost:18792/robot        robot/src/rrrobot/config.py:102
  CORTEX_WS_URL ws://10.0.0.26:18800/v1/realtime  robot/src/rrrobot/config.py:28
  AMBIENT_WS_URL ws://10.0.0.26:18801/v1/ambient  robot/src/rrrobot/config.py:655
and the only server socket besides HTTP :8765 / :7860 is a Unix socket for the
Coral sidecar (robot/src/rrrobot/coral/sidecar.py:426-428), not reachable over
the network. Port 8765 is a stdlib BaseHTTPRequestHandler with do_GET only
(robot/src/rrrobot/debug_api.py:410) — an Upgrade request there is answered as
a plain GET, so a 101 is not obtainable and forcing one would prove nothing.

The SDK daemon on :8000 may serve a WebSocket for Pollen's control UI, but its
source is not in the RRRobot repo (it is reachy_mini.daemon.app.main, run via
runpy at robot/tools/camera_override/daemon_main.py:1052), so no path could be
named without guessing. Guessing a path is how you find an acting endpoint by
accident. Not done.
EOF

# ------------------------------------------------------ 7. transfer test
python3 - "$ADDR" "$OUT" > "$OUT/70-transfer.txt" 2>&1 <<'PY'
import subprocess,sys,time,statistics as st
addr,out=sys.argv[1],sys.argv[2]
URL=f"http://{addr}:8765/camera/latest.jpg"
TARGET=10*1024*1024
print("Fallback head-link transfer test.")
print("iperf3 is NOT installed on the GX10 (`which iperf3` empty) and the Pi")
print("advertises none, so the only body big enough is the camera frame, fetched")
print("repeatedly. NO If-None-Match is sent, so every fetch is a full body.")
print(f"url: {URL}   target: {TARGET} bytes\n")
total=0;n=0;times=[];sizes=[];t_start=time.perf_counter()
while total<TARGET and n<200:
    t0=time.perf_counter()
    r=subprocess.run(["curl","-s","-m","15","-o","/dev/null",
                      "-w","%{size_download} %{time_total} %{http_code}",URL],
                     capture_output=True,text=True)
    dt=time.perf_counter()-t0
    parts=r.stdout.split()
    if len(parts)!=3 or parts[2]!="200":
        print(f"fetch {n}: FAILED ({r.stdout.strip()!r} exit={r.returncode} {r.stderr.strip()[:120]})")
        break
    size=int(parts[0]);tt=float(parts[1])
    total+=size;n+=1;times.append(tt);sizes.append(size)
    if n<=3 or n%10==0: print(f"fetch {n}: {size} bytes in {tt:.3f} s")
wall=time.perf_counter()-t_start
print(f"\nfetches={n} bytes={total} ({total/1048576:.2f} MiB) wall={wall:.2f} s")
if n:
    print(f"mean frame={st.fmean(sizes):.0f} B  median fetch={st.median(times):.3f} s  "
          f"min={min(times):.3f} s  max={max(times):.3f} s")
    print(f"aggregate throughput = {total*8/wall/1e6:.2f} Mbit/s "
          f"({total/wall/1048576:.2f} MiB/s)")
    print("\nCAVEAT: this is bounded by the CM4's JPEG path, not only the link.")
    print("debug_api.py:141-144 records 0.4-1.1 s per fetch on CM4 + Wi-Fi when the")
    print("software cv2.imencode fallback is serving; the hardware-JPEG path")
    print("(debug_api.py:222-241) is far cheaper. Read the per-fetch times above")
    print("to tell which one was live.")
PY

echo "== probe.sh done $(date -u -Is) =="
ls -la "$OUT"
