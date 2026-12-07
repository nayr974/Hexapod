"""883: run the candidate's container under tools/benchguard.py. REFUSES unless his last voice turn
is >= 600 s old; at his onset (or a lost watch) or MemAvailable under the 16 GiB floor the
container is stopped by its exact name and the arm exits nonzero (rerun, never resumed).
Every 5 s: MemAvailable and the GPU's per-process memory -> <out>/watch.log.
Usage: python3 -I guard_run.py <container-name> <out-dir> -- <cmd...>"""
import os, subprocess, sys, threading, time, datetime as dt
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "tools"))
import benchguard
name, out = sys.argv[1], sys.argv[2]
cmd = sys.argv[sys.argv.index("--") + 1:]
FLOOR_KB = 16 * 1024 * 1024
def memavail():
    for l in open("/proc/meminfo"):
        if l.startswith("MemAvailable:"):
            return int(l.split()[1])
g = benchguard.start()
os.makedirs(out, exist_ok=True)
why = []
def stop(reason):
    if not why:
        why.append(reason)
        subprocess.run(["docker", "stop", "-t", "5", name], capture_output=True)
p = subprocess.Popen(cmd)
def watch():
    with open(os.path.join(out, "watch.log"), "a") as w:
        while p.poll() is None:
            ma = memavail()
            gpu = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory",
                                  "--format=csv,noheader"], capture_output=True, text=True).stdout
            now = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
            w.write(f"{now} MemAvailable_GiB {ma/2**20:.1f} | " + " ; ".join(
                l.strip() for l in gpu.splitlines()) + "\n"); w.flush()
            if ma < FLOOR_KB:
                stop(f"MemAvailable {ma/2**20:.1f} GiB under the 16 GiB floor")
            if g.wait_stopped(5):
                stop(g.stopped)
threading.Thread(target=watch, daemon=True).start()
rc = p.wait()
g.close()
if why:
    print("STOPPED:", why[0], flush=True); sys.exit(3)
print("arm exit", rc, flush=True)
sys.exit(rc)
