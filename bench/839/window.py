"""Brief 839: one Tier B window, step by step (783's and 787's route).

  python -I bench/839/window.py open RESTORE_S      start check, timer FIRST, memguard, live stopped
  python -I bench/839/window.py engine f8|n4 MTP UTIL [IMAGES]
                                                    (re)start the bench engine, time its load
  python -I bench/839/window.py stop-engine         counters read, engine stopped (by its unit)
  python -I bench/839/window.py close               engine + proxy stopped, live started and
                                                    waited, timer and memguard stopped

Every step is a separate call so the parent gets one line at each stop and
restore. Each step writes timestamped lines (gx10-2's clock) to
bench/839/raw/window.txt.

`open`: the start check (benchguard, bounded at 30 min: past it the window
opens anyway and says so) BEFORE anything is stopped; MemAvailable read; the
restore timer `bench839-restore` armed FIRST (`systemd-run --on-active=RESTORE_S`
starts the live unit whatever happens to this script); `memguard.sh` as a unit;
the live unit stopped with `--job-mode=ignore-dependencies` (TTS has Requires= on
it). Nothing here stops TTS or STT.

`engine`: the proxy unit (127.0.0.1:18404 -> the socket) started if absent, any
previous engine unit stopped by its unit, then `engine.sh` under
`bench839-engine` with MTP (`--speculative-config`) when MTP > 0. The load is
timed from the unit's start to the first `/v1/models` answer through the proxy.
At ready: MemAvailable, the container cgroup's memory (`docker stats`), the GPU
process table, the network counters and the start lines (filtered from the
unit's journal) are written under bench/839/raw/.
"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common839 as C  # noqa: E402

LIVE = "tier-b-qwen36-a3b.service"
SC = "systemctl"
SOCKDIR = C.SCR / "sock"
REPO = C.REPO
D = C.D

START_KEYS = ("Starting vLLM", "Loading weights took", "Model loading took", "weights",
              "KV cache", "Maximum concurrency", "init engine", "Attention", "attention backend",
              "MoE", "moe", "Fp8", "FP8", "fp8", "speculative", "Speculative", "PLE", "engram",
              "Engram", "disk_offload", "CUDA graph", "Graph capturing", "torch.compile",
              "ERROR", "Error", "Traceback", "WARNING", "Available", "memory", "Memory",
              "version", "non-default args")


def ready(url: str, max_s: float, sock: bool = False) -> float | None:
    t0 = time.time()
    while time.time() - t0 < max_s:
        try:
            with urllib.request.urlopen(url, timeout=3) as r:
                if r.status in (200, 401):
                    return time.time()
        except urllib.error.HTTPError as e:
            if e.code == 401:
                return time.time()
        except Exception:  # noqa: BLE001
            pass
        if sock and C.sh(SC, "--user", "is-active", "bench839-engine.service", check=False) \
                not in ("active", "activating"):
            return None
        time.sleep(2)
    return None


def unit_active(u: str) -> str:
    return C.sh(SC, "--user", "is-active", u, check=False)


def op_open(restore_s: int) -> int:
    g, beside = C.start_guard("window-open")
    C.note(f"start check ok: last voice turn {g.last_turn} ({g.age_s:.0f} s), beside_turns={beside}; "
           f"MemAvailable {C.mem_avail_kib() / 1048576:.1f} GiB")
    g.close()
    C.sh(SC, "--user", "reset-failed", "bench839-restore.timer", "bench839-restore.service",
         "bench839-memguard.service", "bench839-engine.service", "bench839-proxy.service", check=False)
    C.sh("systemd-run", "--user", f"--on-active={restore_s}", "--unit=bench839-restore",
         "/usr/bin/systemctl", "--user", "start", LIVE)
    C.note(f"restore timer armed: bench839-restore, +{restore_s} s, starts {LIVE}")
    C.sh("systemd-run", "--user", "--unit=bench839-memguard", "--collect",
         "--working-directory=/home/ryan",
         "/bin/sh", str(D / "memguard.sh"), str(C.RAW / "memguard.log"))
    C.note("memguard started (bench/839/memguard.sh: stops bench839-engine < 20 GiB)")
    C.sh(SC, "--user", "stop", "--job-mode=ignore-dependencies", LIVE)
    down = subprocess.run(["date", "-u", "+%FT%T.%3NZ"], capture_output=True, text=True).stdout.strip()
    C.note(f"LIVE TIER B STOPPED at {down} ({LIVE} {unit_active(LIVE)}); MemAvailable "
           f"{C.mem_avail_kib() / 1048576:.1f} GiB; tts {unit_active('tts-qwen3-vc.service')}, "
           f"stt {unit_active('stt-nemo-speech.service')}")
    return 0


def mem_snapshot(label: str) -> dict:
    rec = {"label": label, "at": C.utc(), "mem_available_kib": C.mem_avail_kib()}
    rec["docker_stats"] = C.sh("docker", "stats", "--no-stream", "--format",
                               "{{.MemUsage}} {{.CPUPerc}}", "bench839-engine", check=False)
    rec["gpu_apps"] = C.sh("nvidia-smi", "--query-compute-apps=pid,process_name,used_memory",
                           "--format=csv,noheader", check=False).splitlines()
    rec["units"] = {u: unit_active(u) for u in ("tts-qwen3-vc.service", "stt-nemo-speech.service",
                                                LIVE)}
    with open(C.RAW / "mem.jsonl", "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec


def op_engine(arm: str, mtp: int, util: str, images: int) -> int:
    SOCKDIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(SOCKDIR, 0o700)
    if unit_active("bench839-engine.service") in ("active", "activating"):
        op_stop_engine()
    sockpath = SOCKDIR / "vllm.sock"
    if sockpath.exists():
        sockpath.unlink()  # the previous engine's socket, this task's own file
    if unit_active("bench839-proxy.service") != "active":
        C.sh("systemd-run", "--user", "--unit=bench839-proxy", "--collect",
             "--working-directory=/home/ryan", "/usr/bin/python3", "-I", str(D / "uds_proxy.py"),
             str(C.BENCH_PORT), str(sockpath))
        C.note("proxy started: bench839-proxy, 127.0.0.1:18404 -> " + str(sockpath))
    extra = []
    if mtp > 0:
        extra += ["--speculative-config", json.dumps({"method": "mtp", "num_speculative_tokens": mtp})]
    if images != 1:
        extra += ["--limit-mm-per-prompt", json.dumps({"image": images, "video": 0})]
    mem0 = C.mem_avail_kib()
    C.sh(SC, "--user", "reset-failed", "bench839-engine.service", check=False)
    since = time.strftime("%Y-%m-%d %H:%M:%S")
    t0 = time.time()
    C.sh("systemd-run", "--user", "--unit=bench839-engine", "--collect",
         "--working-directory=/home/ryan", "/bin/sh", str(D / "engine.sh"), arm, str(SOCKDIR), util, *extra)
    C.note(f"engine start: {arm} MTP {mtp} util {util} images {images}; MemAvailable {mem0 / 1048576:.1f} GiB")
    t1 = ready(C.BENCH_BASE + "/v1/models", 1500, sock=True)
    tag = f"{arm}-mtp{mtp}"
    log = C.sh("journalctl", "--user", "-u", "bench839-engine", "--since", since, "--no-pager",
               "-o", "cat", check=False).splitlines()
    (C.RAW / f"startlines-{tag}.log").write_text(
        "\n".join(x[:400] for x in log if any(k in x for k in START_KEYS))[-200_000:] + "\n")
    if t1 is None:
        C.note(f"engine {tag} NOT READY after {time.time() - t0:.0f} s; unit "
               f"{unit_active('bench839-engine.service')}; start lines in startlines-{tag}.log")
        return 3
    m = mem_snapshot(f"ready {tag}")
    subprocess.run([sys.executable, "-I", str(D / "netcount.py"), f"ready {tag}"])
    C.note(f"engine {tag} READY: load {t1 - t0:.1f} s (unit start to /v1/models); MemAvailable "
           f"{m['mem_available_kib'] / 1048576:.1f} GiB (delta {(mem0 - m['mem_available_kib']) / 1048576:.1f}); "
           f"cgroup {m['docker_stats']}")
    return 0


def op_stop_engine() -> int:
    if unit_active("bench839-engine.service") in ("active", "activating"):
        subprocess.run([sys.executable, "-I", str(D / "netcount.py"), "before stop"])
        mem_snapshot("before stop")
    C.sh(SC, "--user", "stop", "bench839-engine.service", check=False)
    C.note("engine stopped (unit bench839-engine; container --rm)")
    return 0


def op_close() -> int:
    try:
        op_stop_engine()
    finally:
        C.sh(SC, "--user", "stop", "bench839-proxy.service", check=False)
        C.sh(SC, "--user", "start", LIVE, check=False)
        ok = ready(C.LIVE_BASE + "/v1/models", 900)
        up = subprocess.run(["date", "-u", "+%FT%T.%3NZ"], capture_output=True, text=True).stdout.strip()
        nr = C.sh(SC, "--user", "show", LIVE, "-p", "NRestarts", "--value", check=False)
        C.note(f"LIVE TIER B RESTORED at {up}: {unit_active(LIVE)}, /v1/models "
               f"{'200/401' if ok else 'NOT READY'}, NRestarts {nr}; watchdog "
               f"{unit_active('tier-b-qwen36-a3b-watchdog.service')}")
        C.sh(SC, "--user", "stop", "bench839-restore.timer", check=False)
        C.sh(SC, "--user", "stop", "bench839-memguard.service", check=False)
        C.note("restore timer and memguard stopped")
    return 0


if __name__ == "__main__":
    op = sys.argv[1]
    if op == "open":
        sys.exit(op_open(int(sys.argv[2])))
    if op == "engine":
        sys.exit(op_engine(sys.argv[2], int(sys.argv[3]), sys.argv[4],
                           int(sys.argv[5]) if len(sys.argv) > 5 else 1))
    if op == "stop-engine":
        sys.exit(op_stop_engine())
    if op == "close":
        sys.exit(op_close())
    raise SystemExit("usage: window.py open RESTORE_S | engine ARM MTP UTIL [IMAGES] | stop-engine | close")
