#!/bin/bash
# bench/15/scripts/pi_link_c_batch.sh -- task 15 Part C, the robot side, head link.
#
#     ssh pollen@10.0.0.43 'bash -s' < bench/15/scripts/pi_link_c_batch.sh
#
# Runs ON THE ROBOT over the head link: Part B's TCP/HTTP retry (fired 8 s after
# the address settled rather than 1 s, to avoid the EADDRNOTAVAIL race) and Part
# C's three 10 MB downloads from the GX10 test server, plus the two expected
# failures (the brain's /console/ and the debug API over the link). Writes only
# stdout (-> partC/06). Nothing on the robot is modified.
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
echo "# Part B TCP/HTTP retry + Part C link downloads, from pollen@10.0.0.43 over eth1"
echo "# start $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "\$ ip -br addr show eth1"; ip -br addr show eth1
echo
echo "### Part B retry: TCP connect + HTTP round trip over the link, 20 samples"
python3 -c "$PY" "link -- GX10 temp static server 18999|${GX6}%eth1|18999|/index.html|gx10-link"
echo
echo "### Part C: GX10 -> robot, 10 MB pulled over the link, 3 runs"
F='%{http_code} %{size_download} B  %{time_total} s  %{speed_download} B/s\n'
echo "## link -- the GX10 temp static server, [${GX6}%eth1]:18999"
for i in 1 2 3; do
  printf '  run %d  %s  ' "$i" "$(date -u +%H:%M:%S.%3NZ)"
  curl -s -o /dev/null --max-time 120 -w "$F" "http://[${GX6}%25eth1]:18999/bench15-throughput-10MB.bin"
done
echo
echo "### the brain's /console/ over the link (expected refused: BRAIN_HOST has no link address)"
printf '  '; curl -s -o /dev/null --max-time 20 -w "$F" "http://[${GX6}%25eth1]:18792/console/bench15-throughput-10MB.bin" 2>&1 || echo "  curl exit=$?"
echo
echo "# end $(date -u +%Y-%m-%dT%H:%M:%SZ)"
ip -br addr show eth1
