#!/usr/bin/env python3
r"""Per-PROCESS CPU and per-core load on gx10-2, for the preprocessing hypothesis.

HOW TO RUN IT, and the mistake already made once with it: start it the way
arm-replay.sh starts its collectors, with the CHILD writing its own pid file --

    setsid nohup bash -c 'echo $$ > "$2"; exec python3 "$1/cpuload.py"' \
        _ "$PWD/bench/28/gx10-2" "$RUNDIR/cpu.pid" > "$RUNDIR/cpuload.tsv" 2>&1 &

then stop it with `kill -TERM -$(cat "$RUNDIR/cpu.pid")`, killing the GROUP.
`$!` after `setsid` is NOT this process's pid -- it is the pid of the
intermediate shell, which exits immediately -- so a `kill $!` reports success
and leaves the collector running. That is exactly how this file leaked a
2-minute collector on 2026-09-19T21:59Z, and it is the same trap arm-replay.sh
documents at its own start path. Verify with pgrep after stopping, never by
trusting the kill's exit status.

WHY THIS EXISTS: none of the five t50 captures can answer whether clips cost the
voice through the CPU, because gpu.tsv carries GPU and system memory only,
ports.tsv carries byte counters and sockdetail.tsv carries socket state. No
stream recorded CPU, and point-in-time samples cannot be backfilled. gx10-1's
tail-data inversion -- the load arm cost the voice 2.51x with p99 power of
38.4 W, while the cold arms reached 57 W and cost +90 ms and +700 ms -- needs a
measurement none of them took.

WHAT MAKES IT A TEST RATHER THAN A TRACE: task 49 established that multimodal
preprocessing (mp4 decode, tensor building) runs in the vLLM API-SERVER process
on a single-worker executor, while the vision encoder runs in the ENGINE CORE.
Those are two different pids on this box:

    1022487  vllm             <- API server: mp4 decode, tensor build (CPU)
    1022615  VLLM::EngineCore <- vision encode, prefill, decode (GPU)
    765451   python3          <- the Qwen3-TTS container, the alleged victim

So the hypothesis is directly falsifiable: if clips cost the voice through
preprocessing contention, the API-SERVER pid should approach one core (100%)
while clips stream, and EngineCore should not carry it. If neither saturates,
the 2.51x stays unexplained and must be labelled so.

%CPU is per-core: 100.0 means one full core, on a 20-core box.

Note on the TTS: its systemd unit reports only ~19 CPU-seconds over nine days
because the unit runs the docker client and the engine lives in docker's own
cgroup. Read the container's pid from /proc, never the unit's CPUUsageNSec.
"""
import time, datetime, os, sys

WATCH = [("apiserver", 1022487), ("enginecore", 1022615), ("tts", 765451)]
HZ = os.sysconf("SC_CLK_TCK")
NCPU = os.cpu_count()

def proc_jiffies(pid):
    """utime+stime for the process AND its threads, in jiffies. None if gone."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            p = f.read().rsplit(")", 1)[1].split()
        return int(p[11]) + int(p[12])          # utime, stime (post-comm offset)
    except Exception:
        return None

def cpu_jiffies():
    """per-core (busy, total) from /proc/stat."""
    out = {}
    for ln in open("/proc/stat"):
        if ln.startswith("cpu") and ln[3].isdigit():
            f = ln.split()
            v = [int(x) for x in f[1:]]
            idle = v[3] + v[4]                  # idle + iowait
            out[f[0]] = (sum(v) - idle, sum(v))
    return out

cols = ["utc", "epoch"] + [f"{n}_pct" for n, _ in WATCH] + \
       ["cores_busy_50", "cores_busy_90", "cpu_all_pct", "runq", "load1"]
print("\t".join(cols), flush=True)

prev_p = {n: proc_jiffies(p) for n, p in WATCH}
prev_c = cpu_jiffies()
prev_t = time.time()
while True:
    time.sleep(0.5)
    now = time.time(); dt = now - prev_t
    row = [datetime.datetime.now(datetime.timezone.utc)
             .strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z", "%.3f" % now]
    for n, p in WATCH:
        cur = proc_jiffies(p)
        if cur is None or prev_p[n] is None:
            row.append("")                      # "" = process GONE, not 0%
        else:
            row.append("%.1f" % (100.0 * (cur - prev_p[n]) / HZ / dt))
        prev_p[n] = cur
    c = cpu_jiffies()
    pcts = []
    for k in c:
        if k in prev_c:
            db = c[k][0] - prev_c[k][0]; dtot = c[k][1] - prev_c[k][1]
            pcts.append(100.0 * db / dtot if dtot else 0.0)
    prev_c = c
    row += [str(sum(1 for x in pcts if x > 50)),
            str(sum(1 for x in pcts if x > 90)),
            "%.1f" % (sum(pcts) / len(pcts) if pcts else 0.0)]
    try:
        la = open("/proc/loadavg").read().split()
        row += [la[3].split("/")[0], la[0]]
    except Exception:
        row += ["", ""]
    prev_t = now
    print("\t".join(row), flush=True)
