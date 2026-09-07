#!/bin/bash
# bench/15/scripts/pi_wifi_batch.sh -- task 15 Part B/C, the robot side, Wi-Fi.
#
#     ssh pollen@10.0.0.43 'bash -s' < bench/15/scripts/pi_wifi_batch.sh
#
# Runs ON THE ROBOT over wlan0 to 10.0.0.44, so the Wi-Fi arm is measured by the
# same code as the link arm: TCP connect + HTTP round trip x20 against the
# brain's /health and against the GX10 test server, then Part C's three 10 MB
# downloads from each. Writes only stdout (-> partC/03). Nothing is modified.
GX6='fe80::828c:65d4:93c6:ad3a'
PY=$(cat <<'PYEOF'
"""Task 15 Part B: TCP connect and HTTP round trip from the robot, 20 samples each.

Raw sockets throughout so an IPv6 link-local with a zone id is handled the same
way as an IPv4 literal, and the two paths are measured by the same code.
"""
import socket, time, statistics, sys

N = 20

def pct(v, p):
    v = sorted(v)
    if not v:
        return float("nan")
    k = (len(v) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)

def resolve(host, port):
    return socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)[0]

def tcp_connect(host, port):
    fam, typ, proto, _, sa = resolve(host, port)
    out = []
    for _ in range(N):
        s = socket.socket(fam, typ, proto)
        s.settimeout(5)
        t0 = time.perf_counter()
        try:
            s.connect(sa)
            out.append((time.perf_counter() - t0) * 1000)
        except OSError as e:
            out.append(None)
            print(f"    connect error: {e}")
        finally:
            s.close()
        time.sleep(0.05)
    return out

def http_get(host, port, path, hosthdr):
    fam, typ, proto, _, sa = resolve(host, port)
    out, sizes, codes = [], [], []
    for _ in range(N):
        s = socket.socket(fam, typ, proto)
        s.settimeout(10)
        t0 = time.perf_counter()
        try:
            s.connect(sa)
            req = f"GET {path} HTTP/1.1\r\nHost: {hosthdr}\r\nConnection: close\r\nAccept: */*\r\n\r\n"
            s.sendall(req.encode())
            buf = b""
            while True:
                b = s.recv(65536)
                if not b:
                    break
                buf += b
            out.append((time.perf_counter() - t0) * 1000)
            sizes.append(len(buf))
            codes.append(buf.split(b"\r\n", 1)[0].decode(errors="replace"))
        except OSError as e:
            out.append(None)
            print(f"    http error: {e}")
        finally:
            s.close()
        time.sleep(0.05)
    return out, sizes, codes

def report(label, vals):
    ok = [v for v in vals if v is not None]
    if not ok:
        print(f"{label}: 0/{len(vals)} succeeded")
        return
    print(f"{label}: n={len(ok)}/{len(vals)}  "
          f"min={min(ok):.2f}  p50={statistics.median(ok):.2f}  "
          f"p95={pct(ok,0.95):.2f}  max={max(ok):.2f} ms")

if __name__ == "__main__":
    # each argv entry is "label|host|port|path|hostheader"
    for spec in sys.argv[1:]:
        label, host, port, path, hosthdr = spec.split("|")
        print(f"## {label}  target=[{host}]:{port}{path}  "
              f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
        report("  TCP connect ", tcp_connect(host, int(port)))
        t, sizes, codes = http_get(host, int(port), path, hosthdr)
        report("  HTTP GET    ", t)
        if codes:
            print(f"    first status line: {codes[0]!r}   bytes: {sizes[0] if sizes else '-'}")
        print()
PYEOF
)
echo "# Part B Wi-Fi TCP/HTTP + Part C Wi-Fi downloads, from pollen@10.0.0.43 over wlan0"
echo "# start $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo
echo "### Part B: TCP connect + HTTP round trip over Wi-Fi, 20 samples each"
python3 -c "$PY" \
  "wifi -- brain /health on 10.0.0.44:18792|10.0.0.44|18792|/health|10.0.0.44" \
  "wifi -- GX10 temp static server 10.0.0.44:18999|10.0.0.44|18999|/index.html|10.0.0.44"
echo
echo "### Part C: GX10 -> robot, 10 MB pulled over Wi-Fi, 3 runs each source"
F='%{http_code} %{size_download} B  %{time_total} s  %{speed_download} B/s\n'
pull () {
  echo "## $1"
  echo "   url: $2"
  for i in 1 2 3; do
    printf '  run %d  %s  ' "$i" "$(date -u +%H:%M:%S.%3NZ)"
    curl -s -o /dev/null --max-time 120 -w "$F" "$2"
  done
  echo
}
pull "wifi -- the brain's /console/ static mount, 10.0.0.44:18792" \
     "http://10.0.0.44:18792/console/bench15-throughput-10MB.bin"
pull "wifi -- the GX10 temp static server, 10.0.0.44:18999" \
     "http://10.0.0.44:18999/bench15-throughput-10MB.bin"
echo "# end $(date -u +%Y-%m-%dT%H:%M:%SZ)"
