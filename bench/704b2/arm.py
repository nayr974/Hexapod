"""Brief 704b step 2: one arm of the proof, held under tools/benchguard.py.
Uncollected (bench/).

    python3 -I bench/704b2/arm.py <arm> <bench container> <cushion.py> <out dir>

The guard starts here, on the host (it reads gx10-1 over ssh; the client has no
network): it REFUSES while his last voice turn is under 10 minutes old, and at
his onset during the run it stops the client container BY NAME
(`<bench>-client`), and this exits 3 "stopped at his onset": the arm is rerun
whole, its partial output is not a result. Each client step line is relayed
with the seconds since his last voice turn (gx10-1's turn ts, this box's clock).

The client is bench/704b2/replay.py in the CUDA base image on the bench's
network namespace, with the live venv and uv's python mounted read-only (860's
method) and this worktree read-only for the code.
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "tools"))
import benchguard  # noqa: E402

PY = "/home/ryan/.local/share/uv/python"
VENV = "/home/ryan/repos/Hexapod/.venv"
IMAGE = "nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04"


def main():
    arm, bench, cushion, out_dir = sys.argv[1:5]
    client = f"{bench}-client"
    g = benchguard.start()
    last = benchguard._parse_ts(g.last_turn)
    src = ":".join(os.path.join(REPO, p) for p in
                   ("brain/src", "mind/src", "body/src", "perception/src"))
    argv = ["docker", "run", "--rm", "--name", client, "--network", f"container:{bench}",
            "--user", "1000:1000", "-e", "PYTHONNOUSERSITE=1", "-e", f"PYTHONPATH={src}",
            "-v", f"{PY}:{PY}:ro", "-v", f"{VENV}:{VENV}:ro", "-v", f"{REPO}:{REPO}:ro",
            "-v", f"{os.path.dirname(os.path.abspath(cushion))}:/cushion:ro",
            "-v", f"{os.path.abspath(out_dir)}:/out", IMAGE,
            f"{VENV}/bin/python", os.path.join(HERE, "replay.py"), arm,
            f"/cushion/{os.path.basename(cushion)}", os.path.join(HERE, "texts.json"),
            f"/out/{arm}.jsonl"]
    proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def stop_client():
        subprocess.run(["docker", "stop", "-t", "2", client], capture_output=True)

    import threading

    def watch():
        g.wait_stopped(24 * 3600)
        if g.stopped and proc.poll() is None:
            stop_client()

    threading.Thread(target=watch, daemon=True).start()
    for line in proc.stdout:
        print(f"[{time.time() - last:.0f} s since his last turn] {line.rstrip()}", flush=True)
    rc = proc.wait()
    if g.stopped:
        print(f"STOPPED: {g.stopped}", flush=True)
        g.close()
        sys.exit(3)
    g.check()
    g.close()
    sys.exit(rc)


if __name__ == "__main__":
    main()
