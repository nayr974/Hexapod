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

if "--header" in sys.argv:
    cols = []
    for n in PORTS.values():
        cols += [f"{n}_tx", f"{n}_rx", f"{n}_socks"]
    print("utc\tepoch\t" + "\t".join(cols))
    raise SystemExit

out = {}
for port, name in PORTS.items():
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
