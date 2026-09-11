#!/usr/bin/env python3
"""Per-SERVICE byte counters for the three engines on gx10-2.

WHY THIS EXISTS: the fabric RDMA counters do NOT see Tier B. They count RoCE
verbs (what NCCL uses); Tier B is plain HTTP over TCP on the same physical port.
Measured: 30 pings over the fabric moved netdev by 43,260 B and the IB counters
by exactly 0. An RDMA-based attribution would have reported "near-zero Tier B
traffic" no matter what Tier B did.

So: ss per socket, filtered by source port. :8004 Tier B, :8013 TTS, :18801 STT
are distinct ports, which makes this TRUE per-service attribution, and it needs
no privilege.

The brain's Tier B client is a long-lived httpx.AsyncClient with keep-alive and
up to 8 pooled connections (gateway.py:422,463,469), so sockets persist across a
cell and these totals are exact. Sampling anyway: if the pool recycles a
connection mid-cell its bytes vanish with the socket, and only a sample taken
while it was open would have caught them.

  python3 bench/28/gx10-2/portbytes.py            # one reading, TSV row
  python3 bench/28/gx10-2/portbytes.py --header
"""
import re, subprocess, sys, time

PORTS = {"8004": "tierb", "8013": "tts", "18801": "stt"}

# TTS CANNOT BE COUNTED THIS WAY AND MUST NOT REPORT 0.
# It is a bridge-network container published with -p 192.168.200.2:8013:8000.
# The listening socket belongs to docker's proxy/DNAT, not to us, so an
# unprivileged `ss` sees the LISTEN but no established sockets -- and therefore
# returned 0 bytes while the engine was demonstrably serving 25 syntheses.
# A silent 0 that means "cannot see" is the exact failure class this week keeps
# producing, so it now reports -1 = UNOBSERVABLE instead.
# Tier B (:8004) and STT (:18801) are bare processes owned by us and count fine.
UNOBSERVABLE = {"8013"}

if "--header" in sys.argv:
    cols = []
    for n in PORTS.values():
        cols += [f"{n}_tx", f"{n}_rx", f"{n}_socks"]
    print("utc\tepoch\t" + "\t".join(cols))
    raise SystemExit

out = {}
for port, name in PORTS.items():
    if port in UNOBSERVABLE:
        out[name] = (-1, -1, -1)      # -1 = cannot observe, NOT zero traffic
        continue
    tx = rx = socks = 0
    try:
        r = subprocess.run(
            ["ss", "-tin", "state", "established", f"( sport = :{port} )"],
            capture_output=True, text=True, timeout=5).stdout
        # ss prints a socket line then an info line; bytes_* live on the info line
        for m in re.finditer(r"bytes_sent:(\d+)", r):
            tx += int(m.group(1))
        for m in re.finditer(r"bytes_received:(\d+)", r):
            rx += int(m.group(1))
        socks = len(re.findall(r"bytes_sent:", r))
    except Exception:
        tx = rx = socks = -1
    out[name] = (tx, rx, socks)

row = [time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + "Z", f"{time.time():.3f}"]
for n in PORTS.values():
    row += [str(v) for v in out[n]]
print("\t".join(row))
