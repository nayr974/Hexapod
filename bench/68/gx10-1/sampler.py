#!/usr/bin/env python3
"""Task 68 Part A: a read-only memory sampler beside the serving engine.

One CSV row a minute. It reads and never writes to the engine: no `docker exec`,
no model request, no container change. Everything comes from the host's own
/proc and /sys, from `docker inspect` (read-only) and from the engine's
/metrics endpoint.

The engine's processes are found through the CONTAINER'S OWN CGROUP
(`cgroup.procs`), not by a process-name search: CLAUDE.md forbids `pgrep -f`,
and the cgroup is the authoritative membership list anyway.

`driver` is computed exactly as MiaAI's memwatch.sh:96 does, so the two
instruments agree by construction:
    MemTotal - MemFree - Buffers - Cached - AnonPages - Slab - PageTables - KernelStack
"""
import argparse, csv, json, os, pathlib, subprocess, sys, time, urllib.request

CG = "/sys/fs/cgroup/system.slice/docker-{cid}.scope"
METRICS = "http://127.0.0.1:18300/metrics"
PROC_FIELDS = ("RssAnon", "RssFile", "RssShmem", "VmSwap")
MEMINFO_FIELDS = ("MemTotal", "MemFree", "MemAvailable", "Buffers", "Cached",
                  "AnonPages", "Slab", "SUnreclaim", "PageTables", "KernelStack", "Shmem")
CG_STAT = ("anon", "file", "shmem", "kernel", "sock", "slab", "file_mapped")
METRIC_KEYS = {
    "vllm:num_requests_running": "running",
    "vllm:num_requests_waiting": "waiting",
    "vllm:prefix_cache_queries_total": "pc_queries",
    "vllm:prefix_cache_hits_total": "pc_hits",
    "vllm:kv_cache_usage_perc": "kv_usage",   # this build names it kv_cache_usage_perc, not gpu_cache_usage_perc
}


def meminfo():
    out = {}
    for line in pathlib.Path("/proc/meminfo").read_text().splitlines():
        k, _, rest = line.partition(":")
        if k in MEMINFO_FIELDS:
            out[k] = int(rest.split()[0])          # kB
    return out


def pressure():
    try:
        first = pathlib.Path("/proc/pressure/memory").read_text().splitlines()[0]
        return {p.split("=")[0]: p.split("=")[1]
                for p in first.split()[1:] if "=" in p}
    except Exception:
        return {}


def cgroup_dir(cid):
    return pathlib.Path(CG.format(cid=cid))


def cgroup_mem(cid):
    d, out = cgroup_dir(cid), {}
    try:
        out["cg_current"] = int((d / "memory.current").read_text().strip())
    except Exception:
        out["cg_current"] = ""
    try:
        stat = dict(l.split(maxsplit=1) for l in (d / "memory.stat").read_text().splitlines())
        for k in CG_STAT:
            out["cg_" + k] = int(stat.get(k, "").strip() or 0) if k in stat else ""
    except Exception:
        for k in CG_STAT:
            out["cg_" + k] = ""
    return out


def cgroup_pids(cid):
    try:
        return [int(p) for p in (cgroup_dir(cid) / "cgroup.procs").read_text().split()]
    except Exception:
        return []


def proc_status(pid):
    """RssAnon/RssFile/RssShmem/VmSwap in kB plus a cmdline head. Missing pid -> None."""
    try:
        txt = pathlib.Path(f"/proc/{pid}/status").read_text()
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        return None
    vals = {}
    for line in txt.splitlines():
        k, _, rest = line.partition(":")
        if k in PROC_FIELDS:
            vals[k] = int(rest.split()[0])
    try:
        raw = pathlib.Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
    except Exception:
        raw = ""
    vals["cmd"] = " ".join(raw.split())[:120]
    return vals


def metrics():
    out = {v: "" for v in METRIC_KEYS.values()}
    out["req_success"] = ""
    try:
        body = urllib.request.urlopen(METRICS, timeout=5).read().decode()
    except Exception as e:
        out["metrics_error"] = f"{type(e).__name__}"
        return out
    out["metrics_error"] = ""
    success = 0.0
    for line in body.splitlines():
        if line.startswith("#") or not line:
            continue
        name = line.split("{", 1)[0].split(" ", 1)[0]
        try:
            val = float(line.rsplit(" ", 1)[1])
        except Exception:
            continue
        if name in METRIC_KEYS:
            out[METRIC_KEYS[name]] = val
        elif name == "vllm:request_success_total":
            success += val
    out["req_success"] = success
    return out


def row(cid, pid_filter=None):
    mi, pr = meminfo(), pressure()
    driver_kb = (mi.get("MemTotal", 0) - mi.get("MemFree", 0) - mi.get("Buffers", 0)
                 - mi.get("Cached", 0) - mi.get("AnonPages", 0) - mi.get("Slab", 0)
                 - mi.get("PageTables", 0) - mi.get("KernelStack", 0))
    base = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "mono": round(time.monotonic(), 3)}
    base.update({k: mi.get(k, "") for k in MEMINFO_FIELDS})
    base["driver_kB"] = driver_kb
    base.update({"psi_" + k: v for k, v in pr.items()})
    base.update(cgroup_mem(cid))
    base.update(metrics())
    pids = pid_filter if pid_filter is not None else cgroup_pids(cid)
    base["n_pids"] = len(pids)
    procs = []
    for pid in pids:
        st = proc_status(pid)
        if st is None:
            procs.append({"pid": pid, "missing": True})
        else:
            procs.append({"pid": pid, "missing": False, **st})
    base["procs_json"] = json.dumps(procs, separators=(",", ":"))
    base["missing_pids"] = ",".join(str(p["pid"]) for p in procs if p["missing"])
    return base


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--container", required=True)
    ap.add_argument("--out", required=True, help="directory; samples.csv is written in it")
    ap.add_argument("--period", type=float, default=60.0)
    ap.add_argument("--hours", type=float, default=2.0)
    ap.add_argument("--once", action="store_true", help="A.2: emit one row and exit")
    ap.add_argument("--fake-pid", type=int, help="A.2: sample this pid instead of the cgroup's")
    args = ap.parse_args()

    cid = subprocess.run(["docker", "inspect", "-f", "{{.Id}}", args.container],
                         capture_output=True, text=True, check=True).stdout.strip()
    outdir = pathlib.Path(args.out).expanduser()
    outdir.mkdir(parents=True, exist_ok=True)
    csv_path = outdir / "samples.csv"
    pid_filter = [args.fake_pid] if args.fake_pid else None

    first = row(cid, pid_filter)
    fields = list(first.keys())
    new = not csv_path.exists()
    with csv_path.open("a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(first)
        fh.flush()
        print(f"row 1 {first['utc']} cg_anon={first.get('cg_anon')} n_pids={first['n_pids']} "
              f"missing={first['missing_pids'] or '-'} req={first.get('req_success')}", flush=True)
        if args.once:
            return
        end = time.monotonic() + args.hours * 3600.0
        n = 1
        while time.monotonic() < end:
            time.sleep(max(0.0, args.period - (time.monotonic() % args.period)))
            r = row(cid, pid_filter)
            w.writerow(r)
            fh.flush()
            n += 1
            if n % 10 == 0:
                print(f"row {n} {r['utc']} cg_anon={r.get('cg_anon')} req={r.get('req_success')}", flush=True)
    print(f"done {n} rows -> {csv_path}", flush=True)


if __name__ == "__main__":
    main()
