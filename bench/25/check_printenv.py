#!/usr/bin/env python3
"""Check a printenv dump from inside the rank container against what we intend.

Reads the probe's output on stdin. Exit 0 only if every one of the 14 fabric
variables is exactly right AND NCCL_IB_GID_INDEX is absent.
"""
import sys, re

WANT = {
    "NCCL_SOCKET_IFNAME": "enp1s0f0np0",
    "GLOO_SOCKET_IFNAME": "enp1s0f0np0",
    "TP_SOCKET_IFNAME": "enp1s0f0np0",
    "MN_IF_NAME": "enp1s0f0np0",
    "OMPI_MCA_btl_tcp_if_include": "enp1s0f0np0",
    "NCCL_IB_HCA": "rocep1s0f0,roceP2p1s0f0",
    "NCCL_IB_MERGE_NICS": "1",
    "NCCL_IB_ADDR_RANGE": "192.168.200.0/22",
    "NCCL_IB_ROCE_VERSION_NUM": "2",
    "NCCL_IB_ADDR_FAMILY": "AF_INET",
    "NCCL_P2P_DISABLE": "1",
    "NODE_IP": "192.168.200.2",
    "VLLM_HOST_IP": "192.168.200.2",
    "MASTER_ADDR": "192.168.200.2",
}
FORBIDDEN_SUBSTR = ["enP7s7", "192.168.192.", "192.168.50."]

env = {}
for line in sys.stdin:
    line = line.rstrip("\n")
    m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", line)
    if m:
        env[m.group(1)] = m.group(2)

fails = []
print(f"{'variable':<32} {'want':<26} {'got':<26} ok")
print("-" * 92)
for k, want in WANT.items():
    got = env.get(k, "<ABSENT>")
    ok = got == want
    if not ok:
        fails.append(f"{k}: got {got!r}, want {want!r}")
    print(f"{k:<32} {want:<26} {got:<26} {'ok' if ok else 'FAIL'}")

gid = env.get("NCCL_IB_GID_INDEX", None)
if gid is None:
    print(f"{'NCCL_IB_GID_INDEX':<32} {'<absent>':<26} {'<absent>':<26} ok")
else:
    print(f"{'NCCL_IB_GID_INDEX':<32} {'<absent>':<26} {gid!r:<26} FAIL")
    fails.append(f"NCCL_IB_GID_INDEX present as {gid!r}; the unset did not take")

print()
for k, v in sorted(env.items()):
    for bad in FORBIDDEN_SUBSTR:
        if bad in v:
            fails.append(f"{k}={v} still carries the author's {bad}")
            print(f"  LEFTOVER: {k}={v}")

print()
if fails:
    print(f"FAIL -- {len(fails)} problem(s). Do NOT start the engine:")
    for f in fails:
        print("  " + f)
    sys.exit(1)
print("PASS -- all 14 fabric variables correct, GID index absent, no author values left.")
sys.exit(0)
