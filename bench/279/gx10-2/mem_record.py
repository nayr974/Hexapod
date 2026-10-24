"""1 Hz memory record for task 279, across the Granite stand-in's load.

**WHY NOT `nvidia-smi --query-gpu=memory.used`.** On this GB10 that query
answers `[N/A]`: the GPU has no separate VRAM counter because the memory is
unified with the host's. Read on 2026-10-24, `--query-gpu=name,memory.total,
memory.used` returns `NVIDIA GB10, [N/A], [N/A]`. So a recorder written
against the usual field would have logged a column of N/A and a reader would
have had nothing. `--query-compute-apps=pid,used_memory` DOES answer on the
same box and same driver, per process, which is also the quantity brief 279
asks for -- the LOADER's need, never the weight size.

**MemAvailable is the second column and not decoration.** The pool is shared:
a loader's GPU need is taken out of the same 121.63 GiB the host allocates
from, so the host-side cost of a load is visible here and nowhere in the
per-process GPU figure.

Writes CSV and never reads it back. One row per second, flushed, so a reader
of a killed run still has every second up to the kill.
"""
import argparse
import json
import pathlib
import subprocess
import sys
import time

FIELDS = "pid,used_memory"


def compute_apps():
    """`{pid: MiB}` for every process holding GPU memory, or `{}` on failure.

    A failure is an empty dict and not an exception: this runs beside a
    measurement and must not be what ends it.
    """
    try:
        out = subprocess.run(
            ["nvidia-smi", f"--query-compute-apps={FIELDS}",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    apps = {}
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            apps[int(parts[0])] = int(parts[1])
    return apps


def meminfo():
    """MemAvailable and MemFree in MiB."""
    vals = {}
    try:
        for line in pathlib.Path("/proc/meminfo").read_text().splitlines():
            k, _, rest = line.partition(":")
            if k in ("MemAvailable", "MemFree"):
                vals[k] = int(rest.split()[0]) // 1024
    except (OSError, ValueError, IndexError):
        pass
    return vals.get("MemAvailable", -1), vals.get("MemFree", -1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seconds", type=int, default=3600)
    ap.add_argument("--watch-pid", type=int, action="append", default=[],
                    help="a PID to column explicitly; others land in `other`")
    a = ap.parse_args()

    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    watched = list(a.watch_pid)
    with out.open("w") as f:
        #: **THE WHOLE PID MAP IS A COLUMN, and that is the point of this
        #: run.** The loader being measured does not exist when the recorder
        #: starts -- the container is restarted UNDER it, so its engine-core
        #: PID is born mid-record. A recorder that only columned PIDs named
        #: on its own command line would have logged the load it was written
        #: to catch as an anonymous rise in `gpu_other_mib`.
        f.write("ts_unix,iso,mem_available_mib,mem_free_mib,gpu_total_mib,"
                + "".join(f"gpu_pid_{p}_mib," for p in watched)
                + "gpu_other_mib,n_apps,apps_json\n")
        f.flush()
        end = time.time() + a.seconds
        while time.time() < end:
            t = time.time()
            apps = compute_apps()
            avail, free = meminfo()
            total = sum(apps.values())
            cols = [str(apps.get(p, 0)) for p in watched]
            other = total - sum(apps.get(p, 0) for p in watched)
            f.write(f"{t:.3f},{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))},"
                    f"{avail},{free},{total},"
                    + "".join(c + "," for c in cols)
                    + f"{other},{len(apps)},"
                    + json.dumps(apps, separators=(";", ":")) + "\n")
            f.flush()
            time.sleep(max(0.0, 1.0 - (time.time() - t)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
