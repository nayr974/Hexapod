#!/usr/bin/env python3
"""Per-SOCKET detail for Tier B :8004, at ~5 Hz. Reads kernel state only.

WHY THIS EXISTS, and it is the second instrument bug of this class:
portbytes.py derives `socks` from the count of `bytes_sent:` matches. `ss` OMITS
bytes_sent entirely when it is zero -- verified directly 2026-09-19T21:14:05Z on
a live :8004 socket that showed `bytes_received:64968` and no bytes_sent field.
So `tierb_socks` reads 0 during exactly the phase this task cares about, a clip
being uploaded before the engine has answered. A column named socks was not a
socket count.

It also records lastrcv/lastsnd (ms since the last byte in/out on that socket),
which is the discriminator portbytes.py cannot give: an established socket with
a frozen bytes_received and a climbing lastrcv is a transfer that STOPPED, not
one in progress.

Keyed by the client's port so rows join to a driver's per-request windows.
"""
import re, subprocess, time, datetime, sys

FIELDS = ("bytes_received", "bytes_sent", "lastrcv", "lastsnd", "lastack")
print("utc\tepoch\tlocal\tpeer\tstate\t" + "\t".join(FIELDS), flush=True)
while True:
    try:
        r = subprocess.run(["ss", "-tinH", "state", "established",
                            "( sport = :8004 )"],
                           capture_output=True, text=True, timeout=4).stdout
    except Exception:
        r = ""
    now = datetime.datetime.now(datetime.timezone.utc)
    ts = now.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    ep = "%.3f" % now.timestamp()
    lines = r.splitlines()
    n = 0
    for i, ln in enumerate(lines):
        if ln.startswith("\t") or ln.startswith(" "):
            continue                      # info line; handled with its socket line
        # `ss -tinH state established` drops the State column: the socket line is
        # Recv-Q Send-Q Local Peer -- FOUR fields, so peer is parts[3]. Reading
        # parts[4] (the layout WITHOUT the state filter) yielded "?" for every
        # row of the t50-abort arm and cost that arm its per-socket identity.
        parts = ln.split()
        local = parts[2] if len(parts) > 2 else "?"
        peer = parts[3] if len(parts) > 3 else "?"
        info = lines[i + 1] if i + 1 < len(lines) else ""
        vals = []
        for f in FIELDS:
            m = re.search(r"\b%s:(\d+)" % f, info)
            vals.append(m.group(1) if m else "")   # "" = field ABSENT, not zero
        print("\t".join([ts, ep, local, peer, "est"] + vals), flush=True)
        n += 1
    if n == 0:
        print("\t".join([ts, ep, "-", "-", "none"] + [""] * len(FIELDS)), flush=True)
    time.sleep(0.2)
