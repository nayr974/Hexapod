#!/usr/bin/env python3
"""Task 68 D.1b: a five-second sampler on the EngineCore process alone.

Read-only. It answers one question the minute-resolution sampler cannot: when a
step in RssAnon lands, what else is true in that same five seconds -- were there
concurrent requests in flight, or was a particular request shape being served?

Per row: RssAnon/RssFile/RssShmem/VmSwap/VmRSS and the thread count from
/proc/<pid>/status.  NOTE: /proc/<pid>/smaps_rollup is attempted and comes back
EMPTY on this box -- the engine runs as root in the container and reading another
user's smaps_rollup needs PTRACE_MODE_READ, which this session does not have and
will not ask for.  The sm_* columns are therefore absent, not zero, and RssAnon
from status is the growth figure.
the engine's running/waiting gauges, cumulative successes, prompt and generation
tokens, and prefix-cache queries/hits. The pid comes from the container's own
cgroup.procs, matched on the EngineCore cmdline -- never a process-name search.
"""
import argparse, csv, json, pathlib, subprocess, time, urllib.request

METRICS = "http://127.0.0.1:18300/metrics"
WANT = {"vllm:num_requests_running": "running", "vllm:num_requests_waiting": "waiting",
        "vllm:prompt_tokens_total": "prompt_tokens", "vllm:generation_tokens_total": "gen_tokens",
        "vllm:prefix_cache_queries_total": "pc_queries", "vllm:prefix_cache_hits_total": "pc_hits",
        "vllm:kv_cache_usage_perc": "kv_usage"}
ROLLUP = ("Rss", "Pss", "Private_Dirty", "Anonymous", "Shared_Dirty", "Swap")


def engine_pid(container):
    cid = subprocess.run(["docker", "inspect", "-f", "{{.Id}}", container],
                         capture_output=True, text=True, check=True).stdout.strip()
    cg = pathlib.Path(f"/sys/fs/cgroup/system.slice/docker-{cid}.scope/cgroup.procs")
    for pid in cg.read_text().split():
        try:
            cmd = pathlib.Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode()
        except OSError:
            continue
        if "EngineCore" in cmd:
            return int(pid), " ".join(cmd.split())[:100]
    raise SystemExit("no EngineCore process in the container's cgroup")


def status(pid):
    out = {}
    for line in pathlib.Path(f"/proc/{pid}/status").read_text().splitlines():
        k, _, rest = line.partition(":")
        if k in ("RssAnon", "RssFile", "RssShmem", "VmSwap", "Threads", "VmRSS"):
            out[k] = int(rest.split()[0])
    return out


def rollup(pid):
    out = {}
    try:
        for line in pathlib.Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
            k, _, rest = line.partition(":")
            if k in ROLLUP:
                out["sm_" + k] = int(rest.split()[0])
    except OSError:
        pass
    return out


def metrics():
    out = {v: "" for v in WANT.values()}
    out["req_success"] = ""
    try:
        body = urllib.request.urlopen(METRICS, timeout=3).read().decode()
    except Exception:
        return out
    s = 0.0
    for line in body.splitlines():
        if line.startswith("#") or not line:
            continue
        name = line.split("{", 1)[0].split(" ", 1)[0]
        try:
            val = float(line.rsplit(" ", 1)[1])
        except Exception:
            continue
        if name in WANT:
            out[WANT[name]] = val
        elif name == "vllm:request_success_total":
            s += val
    out["req_success"] = s
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--container", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--period", type=float, default=5.0)
    ap.add_argument("--minutes", type=float, default=90.0)
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args()
    pid, cmd = engine_pid(a.container)
    d = pathlib.Path(a.out).expanduser(); d.mkdir(parents=True, exist_ok=True)
    print(f"EngineCore pid {pid}: {cmd}", flush=True)
    path = d / "burst.csv"; end = time.monotonic() + a.minutes * 60
    prev = None; n = 0
    with path.open("a", newline="") as fh:
        w = None
        while True:
            row = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "mono": round(time.monotonic(), 2), "pid": pid}
            row.update(status(pid)); row.update(rollup(pid)); row.update(metrics())
            if w is None:
                w = csv.DictWriter(fh, fieldnames=list(row.keys()), extrasaction="ignore")
                if path.stat().st_size == 0:
                    w.writeheader()
            w.writerow(row); fh.flush(); n += 1
            if prev is not None:
                step = (row["RssAnon"] - prev["RssAnon"]) / 1024
                if step > 1.0:
                    print(f"STEP {row['utc']} +{step:.1f} MiB  running={row['running']} "
                          f"waiting={row['waiting']} threads={row['Threads']} "
                          f"d_req={row['req_success']-prev['req_success']:.0f} "
                          f"d_prompt={row['prompt_tokens']-prev['prompt_tokens']:.0f} "
                          f"d_gen={row['gen_tokens']-prev['gen_tokens']:.0f} "
                          f"d_uncached={(row['pc_queries']-prev['pc_queries'])-(row['pc_hits']-prev['pc_hits']):.0f}",
                          flush=True)
            prev = row
            if a.once or time.monotonic() >= end:
                break
            time.sleep(max(0.0, a.period - (time.monotonic() % a.period)))
    print(f"done {n} rows -> {path}", flush=True)


if __name__ == "__main__":
    main()
