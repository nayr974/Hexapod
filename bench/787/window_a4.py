"""787 A4 + 802 G1: the Qwen4 window on gx10-2 (as 783's windows).

  BENCH787_SCRATCH=... python -I bench/787/window_a4.py

Order, each step timestamped on gx10-2's clock into bench/787/raw/window_a4.txt:
  0. the start check (benchguard: his last voice turn >= 600 s old, or the
     30-min bound) BEFORE anything is stopped; MemAvailable read;
  1. the restore timer armed FIRST: systemd-run --on-active=5400 starts the live
     tier-b-qwen36-a3b.service whatever happens to this script;
  2. bench/783/memguard.sh as a unit (stops the bench if MemAvailable < 20 GiB);
  3. the live Tier B stopped with --job-mode=ignore-dependencies (TTS Requires= it);
  4. the bench engine: bench/783/run_bench.sh (127.0.0.1:18404, no key, the
     candidate unit's argv) + MTP 1 + up to 6 images per prompt (G1);
  5. arms A4off, A4low (787) and G1 (802), each under the guard;
  6. the bench stopped, the live unit started, waited active + /health 200,
     the timer and memguard stopped. Any failure jumps to 6.
"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "tools"), str(REPO / "bench/787")]
import benchguard  # noqa: E402

import arms787  # noqa: E402

LOG = REPO / "bench/787/raw/window_a4.txt"
LIVE = "tier-b-qwen36-a3b.service"
SC = "systemctl"


def utc() -> str:
    return benchguard.utc(time.time())


def note(msg: str) -> None:
    line = f"{utc()} {msg}"
    print(line, flush=True)
    with open(LOG, "a") as fh:
        fh.write(line + "\n")


def sh(*argv: str, check: bool = True) -> str:
    r = subprocess.run(list(argv), capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f"{argv[:4]} -> {r.returncode}: {r.stderr[-300:]}")
    return (r.stdout or "").strip()


def mem_gib() -> float:
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable"):
            return int(line.split()[1]) / 1048576
    return 0.0


def ready(url: str, max_s: float) -> bool:
    t0 = time.time()
    while time.time() - t0 < max_s:
        try:
            with urllib.request.urlopen(url, timeout=3) as r:
                if r.status in (200, 401):
                    return True
        except urllib.error.HTTPError as e:
            if e.code == 401:
                return True
        except Exception:  # noqa: BLE001
            pass
        time.sleep(3)
    return False


def main() -> int:
    st = arms787.Starter("window_a4")
    g = st()  # the start check, before any stop
    note(f"start check ok: last voice turn {g.last_turn} ({g.age_s:.0f} s), "
         f"beside_turns={st.beside}; MemAvailable {mem_gib():.1f} GiB")
    g.close()
    sh(SC, "--user", "reset-failed", "bench787-restore.timer", "bench787-restore.service",
       "bench787-memguard.service", "tierb-qwen4-bench.service", check=False)
    sh("systemd-run", "--user", "--on-active=5400", "--unit=bench787-restore",
       "/usr/bin/systemctl", "--user", "start", LIVE)
    note("restore timer armed: bench787-restore, +5400 s, starts " + LIVE)
    sh("systemd-run", "--user", "--unit=bench787-memguard", "--collect",
       "/bin/sh", str(REPO / "bench/783/memguard.sh"), str(REPO / "bench/787/raw/memguard.log"))
    note("memguard started (bench/783/memguard.sh: stops tierb-qwen4-bench < 20 GiB)")
    down = None
    try:
        sh(SC, "--user", "stop", "--job-mode=ignore-dependencies", LIVE)
        down = utc()
        note(f"live Tier B stopped ({LIVE}); MemAvailable {mem_gib():.1f} GiB; "
             f"tts {sh(SC, '--user', 'is-active', 'tts-qwen3-vc.service', check=False)}, "
             f"stt {sh(SC, '--user', 'is-active', 'stt-nemo-speech.service', check=False)}")
        sh("systemd-run", "--user", "--unit=tierb-qwen4-bench", "--collect",
           "--working-directory=/home/ryan", "/bin/sh", str(REPO / "bench/783/run_bench.sh"),
           "--speculative-config", '{"method":"mtp","num_speculative_tokens":1}',
           "--limit-mm-per-prompt", '{"image":6,"video":0}')
        note("bench engine started: run_bench.sh + MTP 1 + image limit 6")
        if not ready("http://127.0.0.1:18404/v1/models", 900):
            raise RuntimeError("bench engine not ready in 900 s")
        note(f"bench engine ready; MemAvailable {mem_gib():.1f} GiB")
        for arm in ("A4off", "A4low"):
            note(f"arm {arm} start")
            arms787.run(arm)
            note(f"arm {arm} end")
        note("arm G1 start")
        arms787.gestures("G1")
        note("arm G1 end")
    except BaseException as e:  # noqa: BLE001 -- restore below either way
        note(f"window error: {type(e).__name__}: {str(e)[:300]}")
    finally:
        sh(SC, "--user", "stop", "tierb-qwen4-bench.service", check=False)
        note("bench engine stopped")
        sh(SC, "--user", "start", LIVE, check=False)
        ok = ready("http://192.168.88.3:8004/v1/models", 900)
        active = sh(SC, "--user", "is-active", LIVE, check=False)
        nr = sh(SC, "--user", "show", LIVE, "-p", "NRestarts", "--value", check=False)
        up = utc()
        note(f"live Tier B back: {active}, /v1/models {'200/401' if ok else 'NOT READY'}, "
             f"NRestarts {nr}; watchdog "
             f"{sh(SC, '--user', 'is-active', 'tier-b-qwen36-a3b-watchdog.service', check=False)}")
        sh(SC, "--user", "stop", "bench787-restore.timer", check=False)
        sh(SC, "--user", "stop", "bench787-memguard.service", check=False)
        note(f"timer and memguard stopped. Tier B window: {down} to {up}")
    return 0


if __name__ == "__main__":
    os.environ.setdefault("BENCH_WATCH", "ssh")
    sys.exit(main())
