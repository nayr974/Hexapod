"""Brief 839: the engine container's own network counters (no strace needed:
the container runs `--network none`, so its namespace has `lo` only).

  python3 -I bench/839/netcount.py LABEL

Reads the container's PID by ONE field (`docker inspect --format
'{{.State.Pid}}' bench839-engine`), then that namespace's /proc/PID/net/dev
(interfaces and bytes), /proc/PID/net/snmp (Ip OutRequests / OutNoRoutes,
Tcp ActiveOpens / AttemptFails, Udp OutDatagrams) and /proc/PID/net/snmp6
(Ip6OutRequests / Ip6OutNoRoutes). An attempt to reach any address off the
box fails with no route and counts in OutNoRoutes; a loopback connect counts
in ActiveOpens (the engine's own internal sockets). Appends one JSON line to
bench/839/raw/netcount.jsonl.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import time

RAW = pathlib.Path(__file__).resolve().parent / "raw"


def snmp(pid: int) -> dict:
    lines = pathlib.Path(f"/proc/{pid}/net/snmp").read_text().splitlines()
    out = {}
    for head, vals in zip(lines[::2], lines[1::2]):
        proto, keys = head.split(":", 1)
        out.update({f"{proto}.{k}": int(v) for k, v in zip(keys.split(), vals.split(":", 1)[1].split())})
    for line in pathlib.Path(f"/proc/{pid}/net/snmp6").read_text().splitlines():
        k, v = line.split()
        out[k] = int(v)
    return out


def main() -> int:
    label = sys.argv[1]
    pid = int(subprocess.run(["docker", "inspect", "--format", "{{.State.Pid}}", "bench839-engine"],
                             capture_output=True, text=True, check=True).stdout.strip())
    dev = {}
    for line in pathlib.Path(f"/proc/{pid}/net/dev").read_text().splitlines()[2:]:
        name, rest = line.split(":", 1)
        f = rest.split()
        dev[name.strip()] = {"rx_bytes": int(f[0]), "tx_bytes": int(f[8])}
    s = snmp(pid)
    keep = ("Ip.OutRequests", "Ip.OutNoRoutes", "Tcp.ActiveOpens", "Tcp.AttemptFails",
            "Udp.OutDatagrams", "Ip6OutRequests", "Ip6OutNoRoutes", "Udp6OutDatagrams")
    rec = {"label": label, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "pid": pid,
           "interfaces": dev, **{k: s.get(k) for k in keep}}
    RAW.mkdir(exist_ok=True)
    with open(RAW / "netcount.jsonl", "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    print(json.dumps(rec))
    return 0


if __name__ == "__main__":
    sys.exit(main())
