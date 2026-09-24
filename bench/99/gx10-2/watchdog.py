#!/usr/bin/env python3
"""Task 99 G.2: the load watchdog for gx10-2.

Kills a stand-in BY PID when MemAvailable falls under a floor or
pressure_some_avg10 rises over a ceiling. Mandatory before any load on this
box, including a 4B stand-in -- nothing here bounds a load by model size.

WHY EACH CHOICE, from the 16:41Z wedge (docs/results/99-tier-b-27b-bench.md):

  Poll 0.25 s.  In phase 3 MemAvailable fell 42.6 -> 0.23 GiB in 18 s, about
  2.4 GiB/s. From a 16 GiB floor that is ~6.6 s of warning. A 1 s sampler
  would spend a sixth of it per sample; 0.25 s spends a twenty-sixth.

  MemAvailable is the PRIMARY signal, pressure is secondary. pressure_some_avg10
  read 0.32 one second before the end and 99.00 at it. It is an average over ten
  seconds and it arrives after the fact. It is watched because the brief says to
  watch it, not because it can be relied on to fire first.

  mlockall() at startup.  The 1 Hz sampler was starved out at exactly the moment
  its data mattered, emitting two rows in 55 minutes, one with an empty GPU
  column because nvidia-smi could not be exec'd. A watchdog that shares the pool
  with what it guards must not be pageable, and must never fork in its loop.
  So: no subprocesses, file handles opened once and re-read with seek(0), every
  buffer allocated before the loop starts.

  SIGKILL, not SIGTERM.  A graceful vLLM shutdown needs memory to run, and at
  the floor there is none. We are not asking.

  The OOM killer is NOT a backstop. Zero kills in the whole boot of 2026-09-24
  while the box was unusable for 54 minutes and no unit failed. This process is
  the only thing that will act.

Usage:
  watchdog.py --pid PID [--unit USER_UNIT] [--mem-floor-gib 16]
              [--pressure-ceil 20] [--interval 0.25] [--log PATH]

--unit is optional and additive: when the stand-in was started with
systemd-run --user, killing the unit reaps the engine's worker children too.
The PID is always killed. No pattern is ever matched against a command line.
"""
import argparse, ctypes, os, signal, sys, time
from datetime import datetime, timezone

MCL_CURRENT, MCL_FUTURE = 1, 2


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class Log:
    def __init__(self, path):
        self.fh = open(path, "a", buffering=1)
        self.path = path

    def __call__(self, msg):
        line = f"{now()}  {msg}"
        self.fh.write(line + "\n")
        os.fsync(self.fh.fileno())
        print(line, flush=True)


def lock_memory(log):
    try:
        libc = ctypes.CDLL("libc.so.6", use_errno=True)
        if libc.mlockall(MCL_CURRENT | MCL_FUTURE) == 0:
            log("mlockall OK -- watchdog pages are pinned, it will not be swapped out")
            return True
        log(f"mlockall FAILED errno={ctypes.get_errno()} -- watchdog is pageable, "
            "it may starve with the box; continuing because a pageable guard "
            "still beats none")
    except Exception as e:                                    # noqa: BLE001
        log(f"mlockall unavailable ({e}) -- watchdog is pageable")
    return False


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--pid", type=int, default=0)
    p.add_argument("--await-unit", action="store_true",
                   help="start BEFORE the load: resolve --unit's MainPID by polling "
                        "systemd, then guard it. Thresholds print before the load exists.")
    p.add_argument("--await-seconds", type=float, default=120.0)
    p.add_argument("--unit", default=None, help="optional systemd --user unit to kill too")
    p.add_argument("--mem-floor-gib", type=float, default=16.0)
    p.add_argument("--pressure-ceil", type=float, default=20.0)
    p.add_argument("--interval", type=float, default=0.25)
    p.add_argument("--log", default=os.path.expanduser(
        "~/.local/state/hexapod/log/99-watchdog.log"))
    p.add_argument("--max-seconds", type=float, default=0.0,
                   help="exit after N s without acting (0 = until the PID dies)")
    a = p.parse_args()

    os.makedirs(os.path.dirname(a.log), exist_ok=True)
    log = Log(a.log)

    # Thresholds printed at launch, as the brief requires.
    log("=" * 72)
    target = f"pid={a.pid}" if a.pid else f"unit={a.unit} (awaiting MainPID)"
    log(f"watchdog START  self_pid={os.getpid()}  guarding {target}")
    log(f"  THRESHOLD MemAvailable        < {a.mem_floor_gib:.2f} GiB   -> SIGKILL")
    log(f"  THRESHOLD pressure_some_avg10 > {a.pressure_ceil:.2f}       -> SIGKILL")
    log(f"  poll interval {a.interval:.3f} s   log {a.log}")
    lock_memory(log)

    if a.await_unit:
        if not a.unit:
            log("watchdog ABORT -- --await-unit needs --unit"); return 2
        log(f"awaiting MainPID of {a.unit} (up to {a.await_seconds:.0f} s). "
            "The guard is up; the load may now start.")
        t_wait = time.monotonic()
        while time.monotonic() - t_wait < a.await_seconds:
            try:
                out = os.popen(
                    f"systemctl --user show -p MainPID --value {a.unit} 2>/dev/null"
                ).read().strip()
                if out.isdigit() and int(out) > 0:
                    a.pid = int(out)
                    log(f"resolved {a.unit} MainPID={a.pid} after "
                        f"{time.monotonic()-t_wait:.1f} s -- now guarding it")
                    break
            except Exception as e:                            # noqa: BLE001
                log(f"  MainPID read failed: {e}")
            time.sleep(0.25)
        else:
            log(f"watchdog ABORT -- {a.unit} produced no MainPID in "
                f"{a.await_seconds:.0f} s. Nothing was guarded and nothing was killed.")
            return 2

    if not a.pid:
        log("watchdog ABORT -- no --pid and no --await-unit. Nothing guarded."); return 2

    if not alive(a.pid):
        log(f"watchdog ABORT -- pid {a.pid} is not alive at launch. Nothing guarded.")
        return 2

    # Everything the loop touches is opened and allocated BEFORE the loop.
    f_mem = open("/proc/meminfo", "rb")
    f_psi = open("/proc/pressure/memory", "rb")
    floor_kib = a.mem_floor_gib * 1024 * 1024
    t0 = time.monotonic()
    worst_mem, worst_psi, n = float("inf"), 0.0, 0

    try:
        while True:
            f_mem.seek(0)
            mem_avail_kib = 0.0
            for line in f_mem.read(2048).split(b"\n"):
                if line.startswith(b"MemAvailable:"):
                    mem_avail_kib = float(line.split()[1])
                    break
            f_psi.seek(0)
            psi = float(f_psi.read(256).split(b"\n")[0].split(b"avg10=")[1].split()[0])

            n += 1
            worst_mem = min(worst_mem, mem_avail_kib)
            worst_psi = max(worst_psi, psi)
            gib = mem_avail_kib / 1024 / 1024

            breach = None
            if mem_avail_kib < floor_kib:
                breach = (f"MemAvailable {gib:.2f} GiB < floor {a.mem_floor_gib:.2f} GiB")
            elif psi > a.pressure_ceil:
                breach = (f"pressure_some_avg10 {psi:.2f} > ceil {a.pressure_ceil:.2f}")

            if breach:
                log(f"BREACH after {n} samples / {time.monotonic()-t0:.1f} s: {breach}")
                log(f"  state at breach: MemAvailable {gib:.2f} GiB  "
                    f"pressure_some_avg10 {psi:.2f}")
                # CGROUP FIRST, then the PID. vLLM spawns EngineCore worker
                # children; killing only the main process leaves them holding
                # the memory we are trying to free, which is the whole point.
                # The cgroup reaps them together. Neither step matches a
                # command-line pattern.
                if a.unit:
                    st = os.system(
                        f"systemctl --user kill --signal=KILL {a.unit} >/dev/null 2>&1")
                    rc = os.waitstatus_to_exitcode(st) if st >= 0 else st
                    log(f"  ACTION cgroup kill: systemctl --user kill --signal=KILL "
                        f"{a.unit} -> exit {rc}"
                        + ("" if rc == 0 else "  (unit may already be gone)"))
                log(f"  ACTION SIGKILL pid {a.pid}")
                try:
                    os.kill(a.pid, signal.SIGKILL)
                    log(f"  sent SIGKILL to {a.pid}")
                except ProcessLookupError:
                    log(f"  pid {a.pid} already gone (cgroup kill reached it first)")
                except Exception as e:                        # noqa: BLE001
                    log(f"  SIGKILL FAILED on {a.pid}: {e}")
                deadline = time.monotonic() + 10
                while alive(a.pid) and time.monotonic() < deadline:
                    time.sleep(0.1)
                log(f"  pid {a.pid} alive after kill: {alive(a.pid)}")
                log(f"watchdog DONE (acted). worst MemAvailable "
                    f"{worst_mem/1024/1024:.2f} GiB, worst pressure {worst_psi:.2f}")
                return 0

            if not alive(a.pid):
                log(f"guarded pid {a.pid} exited on its own after {n} samples / "
                    f"{time.monotonic()-t0:.1f} s -- no action taken")
                log(f"watchdog DONE (clean). worst MemAvailable "
                    f"{worst_mem/1024/1024:.2f} GiB, worst pressure {worst_psi:.2f}")
                return 0

            if a.max_seconds and time.monotonic() - t0 > a.max_seconds:
                log(f"watchdog TIMEOUT after {a.max_seconds:.0f} s, no breach, "
                    f"pid {a.pid} still alive -- EXITING, THE LOAD IS NOW UNGUARDED")
                return 3

            time.sleep(a.interval)
    except KeyboardInterrupt:
        log("watchdog INTERRUPTED -- the load is now unguarded")
        return 130
    finally:
        f_mem.close()
        f_psi.close()


if __name__ == "__main__":
    sys.exit(main())
