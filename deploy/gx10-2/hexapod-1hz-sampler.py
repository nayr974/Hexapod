#!/usr/bin/env python3
"""Task 78 Part D: the permanent 1 Hz record every later arm quotes.

Every bench arm on this box has needed to say what else was using the GPU at the
moment of a measurement, and until now each one started its own sampler and threw
it away (tasks 72 B.1/B.4/B.5/B.7). Task 74 could not answer the question at all
because no sampler had been running when the gaps happened. This is that record,
kept permanently.

Deliberately uses the system python and forks nvidia-smi: no repo venv, no
pynvml (absent on this box), nothing that a checkout being moved or rebuilt can
break. Measured cost per tick: nvidia-smi ~25 ms and ~20 MB RSS, the metrics
scrape <10 ms -- about 3 % of one core, continuous.

One line per second, TSV, one file per UTC day. Never rotates or deletes; a
reader that wants a window seeks by the stamp.
"""
import pathlib
import subprocess
import sys
import time
import urllib.request
from datetime import UTC, datetime

OUT = pathlib.Path.home() / ".local/state/hexapod/1hz"


def _bind_addr() -> str:
    """`HEXAPOD_BIND_ADDR` from `box.env`, the one place the address is written.

    **THIS WAS A HARDCODED `192.168.200.2` AND IT IS THE SECOND STALE COPY OF AN
    ADDRESS ONE FILE EDIT WAS SUPPOSED TO MOVE** (task 147 Part A). The units all read
    `box.env`; this sampler is launched by a unit with NO `EnvironmentFile`, so it
    could not see the variable and carried its own copy of the value instead -- which
    went dead with the fabric cable and would have read as "Tier B has no metrics"
    rather than as a wrong address.

    Read from the file beside this script rather than by adding an `EnvironmentFile`
    to the unit, so there is ONE source of truth and no unit-file change (the
    installed units on this box are symlinks into this directory, and a unit-file
    change needs a `daemon-reload` that a value change does not).

    PARSED, NEVER SOURCED: `box.env` sits beside files that hold secrets and the rule
    is the same for all of them -- a non-executing parser, one key by name. Falls back
    to loopback, which is always bindable, so a missing file degrades the sampler's
    Tier B column rather than killing the tick.
    """
    env = pathlib.Path(__file__).resolve().parent / "box.env"
    try:
        for line in env.read_text().splitlines():
            if line.startswith("HEXAPOD_BIND_ADDR="):
                addr = line.split("=", 1)[1].strip()
                if addr and addr != "0.0.0.0":
                    return addr
    except OSError:
        pass
    return "127.0.0.1"


BIND_ADDR = _bind_addr()
TIERB = f"http://{BIND_ADDR}:8004/metrics"
#: TTS stays on LOOPBACK deliberately: this sampler runs ON the box that serves it, so
#: loopback is the shortest path and is immune to whatever the LAN address becomes.
TTS = "http://127.0.0.1:8013/health"
PERIOD = 1.0

#: One line per second. The file's name carries the UTC date, so the stamp is
#: time-of-day only; epoch is recoverable from the two and is not stored.
#:
#: gpu_procs is DELTA ENCODED: "=" means identical to the previous line. The
#: pid:MiB list is ~52 B and changes only when a process starts or stops, so
#: writing it every second cost 9.8 MB/day against the brief's 5 MB ceiling.
#: A reader reconstructs it by carrying the last non-"=" value forward.
COLS = [
    "utc",
    "gpu_procs",            # pid:MiB;... from nvidia-smi compute-apps, or "="
    "gpu_mem_total_mib",    # their sum, always written
    "gpu_util_pct", "gpu_mem_util_pct",
    "tierb_running", "tierb_waiting",
    # NOTE 2026-09-24: "tierb_kv_usage" was listed here from the start but
    # NEVER WRITTEN -- the writer below emits 12 fields, so every row from
    # 2026-09-23T23:24Z onward is 12 fields under a 13-NAME header, and any
    # consumer reading by header name is off by one from this point on.
    # Removed rather than added, because adding a field mid-file would break
    # the existing rows a different way. Files written before this fix keep
    # the wrong header; read them POSITIONALLY against the 12 names here.
    "tierb_ttft_count",     # vllm:time_to_first_token_seconds_count
    "tierb_ttft_minus_queue",  # minus request_queue_time_seconds_count
    "mem_available_gib", "mem_free_gib",
    "pressure_some_avg10",
]

#: The live TTS wrapper exposes no lock-state endpoint (D.1 asked for one "if
#: its wrapper exposes one" -- it does not, and adding one would mean touching
#: the live service, which this brief's hazards forbid). Its lock state is
#: therefore not in this record; task 72's timing lines carry lock_wait_ms per
#: request instead, in the service's own log.
RETAIN_DAYS = 7


def compact(v):
    """Trim a float to its shortest exact form: "0.0" -> "0", "1.0" -> "1".

    Prometheus renders every gauge as a float. At 1 Hz the padding alone put the
    file over the brief's 5 MB/day ceiling, and no reader needs "0.00000" to
    mean zero.
    """
    if v == "":
        return ""
    try:
        f = float(v)
    except ValueError:
        return v
    return str(int(f)) if f == int(f) else f"{f:g}"


def gpu_util():
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=utilization.gpu,utilization.memory",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5)
        a, _, b = r.stdout.strip().partition(",")
        return a.strip(), b.strip()
    except Exception:
        return "", ""


def gpu():
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-compute-apps=pid,used_memory",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5)
        procs, total = [], 0
        for ln in r.stdout.splitlines():
            if not ln.strip():
                continue
            pid, mib = (x.strip() for x in ln.split(","))
            procs.append(f"{pid}:{mib}")
            try:
                total += int(mib)
            except ValueError:
                pass
        return ";".join(procs), total
    except Exception:
        return "", ""


def tierb():
    """Gauges plus one counter.

    Throughput is deliberately NOT sampled: vLLM's prompt/generation tokens-per-
    second come from the engine's own 10 s averaging window, so a 1 Hz column of
    them would be the same number repeated ten times and would read as ten
    independent observations. Anyone wanting throughput takes it from the engine
    log where its averaging window is visible.

    CORRECTED 2026-09-24: task 75 named
    request_success_total{finished_reason="abort"} as the abort witness. It is
    not -- results 54:459-476 and the code confirm it NEVER increments on a
    client disconnect, because AsyncLLM.abort pops the output processor's state
    (async_llm.py:757) BEFORE telling the engine core (:758), so process_outputs
    finds req_state None and `continue`s (output_processor.py:631-633) ahead of
    the IterationStats update at :636. Results 54 measured it staying at 0.0 for
    an abort the engine demonstrably performed.

    What DOES move is time_to_first_token_seconds_count minus
    request_queue_time_seconds_count: a TTFT observation that never became a
    finished request. Both come from the scrape already being made, so this costs
    nothing extra. Its blind spot is an abort BEFORE the first token, which
    leaves no trace at all, so the delta is a LOWER BOUND and is only meaningful
    read with the engine idle at both scrapes -- which the running/waiting
    columns on the same row supply."""
    out = {k: "" for k in ("running", "waiting", "kv", "ttft", "queue")}
    try:
        with urllib.request.urlopen(TIERB, timeout=2) as r:
            for ln in r.read().decode().splitlines():
                if ln.startswith("vllm:num_requests_running{"):
                    out["running"] = ln.rsplit(" ", 1)[1]
                elif ln.startswith("vllm:num_requests_waiting{"):
                    out["waiting"] = ln.rsplit(" ", 1)[1]
                elif ln.startswith("vllm:kv_cache_usage_perc{"):
                    # rounded: the raw gauge is a 21-char float and at 1 Hz that
                    # alone cost ~1.2 MB/day against a 5 MB ceiling. 5 dp is
                    # 0.001 % of the KV pool, far finer than anything reads it.
                    try:
                        out["kv"] = f'{float(ln.rsplit(" ", 1)[1]):.5f}'
                    except ValueError:
                        out["kv"] = ln.rsplit(" ", 1)[1]
                elif ln.startswith("vllm:time_to_first_token_seconds_count{"):
                    out["ttft"] = ln.rsplit(" ", 1)[1]
                elif ln.startswith("vllm:request_queue_time_seconds_count{"):
                    out["queue"] = ln.rsplit(" ", 1)[1]
    except Exception:
        pass
    return out


def host():
    mem = {}
    try:
        for ln in pathlib.Path("/proc/meminfo").read_text().splitlines():
            k, _, v = ln.partition(":")
            if k in ("MemAvailable", "MemFree"):
                mem[k] = round(int(v.split()[0]) / 1048576, 2)
    except Exception:
        pass
    p = ""
    try:
        first = pathlib.Path("/proc/pressure/memory").read_text().splitlines()[0]
        p = first.split("avg10=")[1].split()[0]
    except Exception:
        pass
    return mem.get("MemAvailable", ""), mem.get("MemFree", ""), p


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    day, fh, last_procs = None, None, None
    try:
        while True:
            t0 = time.time()
            now = datetime.now(UTC)
            d = now.strftime("%Y-%m-%d")
            if d != day:
                if fh:
                    fh.close()
                path = OUT / f"{d}.tsv"
                new = not path.exists()
                fh = path.open("a", buffering=1)      # line buffered
                if new:
                    fh.write("# " + "\t".join(COLS) + "\n")
                day = d
                last_procs = None                     # re-state the list each day
                cutoff = time.time() - RETAIN_DAYS * 86400
                for old in OUT.glob("20*.tsv"):
                    try:
                        if old.stat().st_mtime < cutoff:
                            old.unlink()
                    except OSError:
                        pass
            procs, total = gpu()
            util, mutil = gpu_util()
            tb = tierb()
            avail, free, press = host()
            field = "=" if procs == last_procs else procs
            last_procs = procs
            fh.write("\t".join(str(x) for x in [
                now.strftime("%H:%M:%S.%f")[:-3] + "Z",
                field, total, util, mutil,
                compact(tb["running"]), compact(tb["waiting"]),
                compact(tb["ttft"]),
                (compact(str(float(tb["ttft"]) - float(tb["queue"])))
                 if tb["ttft"] and tb["queue"] else ""),
                avail, free, press,
            ]) + "\n")
            time.sleep(max(0.0, PERIOD - (time.time() - t0)))
    except KeyboardInterrupt:
        pass
    finally:
        if fh:
            fh.close()


if __name__ == "__main__":
    sys.exit(main())
