"""A 1 Hz GPU witness for a stage-4 arm, with a coverage line it prints at exit.

Why this exists
---------------
The GB10 has one unified memory pool and NO CPU or memory instrument on this
box sees GPU clock throttle or GPU bandwidth. `nvidia-smi
--query-gpu=memory.total,memory.used,memory.free` returns `[N/A], [N/A],
[N/A]` here (measured), so the obvious instrument is blind. Without a GPU
witness, "the box got hot between L1 and L2" stays a live alternative
explanation that the L1/L2 bracket detects but cannot name.

THE FIELD NAME IN THE BRIEF IS INVALID ON THIS BOX
--------------------------------------------------
`clocks.throttle_reasons.active` -- the spelling in brief 194 stage 4 and in
the design doc's C3 -- is rejected: `Field "clocks.throttle_reasons.active" is
not a valid field to query.` (measured 2026-10-16). The valid spellings are
`clocks_throttle_reasons.active` and `clocks_event_reasons.active`, with an
UNDERSCORE after `clocks`.

That mattered more than a typo, because **nvidia-smi fails the WHOLE query if
any one field is invalid**: the four-field query in the brief returns the error
line and NO DATA AT ALL. A sampler built to the brief would have run for the
length of the arm and recorded nothing, at exit 0.

So this sampler validates every field INDIVIDUALLY before it takes a single
sample, and refuses to start if any one of them is unsupported, naming it.
An unsupported field is a stop condition, not a column of nulls.

The rules this script is held to
--------------------------------
  * a CEILING, required, and it exits on it;
  * exits on every terminal state: ceiling, SIGTERM, SIGINT, a repeated
    nvidia-smi failure, an unwritable output path -- each with its own code;
  * NO busy-wait: it sleeps to the next tick;
  * output NEVER goes to /dev/null -- the path is an argument and it is
    read back and its size printed;
  * "empty" is distinguished from "zero": zero samples exits 4 and says
    EMPTY; a sample whose field read `[N/A]` is recorded as null with an
    `na` count, never as 0.

  bench/194/stage4/gpu_sampler.py --out $S4/gpu-L1.jsonl --ceiling-s 900 --label L1

Exit codes: 0 ceiling reached cleanly | 3 signalled (coverage still printed)
            4 EMPTY, no samples | 5 field unsupported | 6 nvidia-smi unusable
            7 output path unwritable
"""

from __future__ import annotations

import argparse
import json
import math
import signal
import subprocess
import sys
import time
from pathlib import Path

GAUGES = [
    "clocks.sm",
    "clocks.gr",
    "clocks_throttle_reasons.active",
    "temperature.gpu",
    "power.draw",
    "utilization.gpu",
]
COUNTERS = [
    "clocks_event_reasons_counters.sw_power_cap",
    "clocks_event_reasons_counters.sw_thermal_slowdown",
    "clocks_event_reasons_counters.hw_thermal_slowdown",
    "clocks_event_reasons_counters.hw_power_brake_slowdown",
    "clocks_event_reasons_counters.sync_boost",
]

_STOP = {"signal": None}


def _handle(signum, _frame):
    _STOP["signal"] = signum


def smi(fields: list[str], timeout: float = 5.0) -> str:
    out = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=" + ",".join(fields), "--format=csv,noheader,nounits"],
        text=True,
        timeout=timeout,
        stderr=subprocess.STDOUT,
    )
    return out.strip().splitlines()[0]


def validate(fields: list[str]) -> tuple[list[str], list[str]]:
    """One field at a time, because one bad field voids the whole query."""
    ok, bad = [], []
    for field in fields:
        try:
            value = smi([field])
            if "not a valid field" in value:
                bad.append(f"{field}: {value}")
            else:
                ok.append(field)
        except subprocess.CalledProcessError as exc:
            bad.append(f"{field}: rc={exc.returncode} {(exc.output or '').strip()[:120]}")
        except Exception as exc:
            bad.append(f"{field}: {type(exc).__name__}: {exc}")
    return ok, bad


def parse(value: str):
    value = value.strip()
    if value in ("[N/A]", "[Not Supported]", "N/A", ""):
        return None, True  # null, and it is NA -- not zero
    if value.startswith("0x"):
        return value, False
    try:
        number = float(value)
        return int(number) if number.is_integer() else number, False
    except ValueError:
        return value, False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True, help="JSONL path; never /dev/null")
    parser.add_argument("--ceiling-s", type=float, required=True, help="REQUIRED ceiling")
    parser.add_argument("--interval-s", type=float, default=1.0)
    parser.add_argument("--label", default="")
    parser.add_argument("--coverage-out", type=Path, default=None)
    args = parser.parse_args()

    if str(args.out) in ("/dev/null", "/dev/zero"):
        print("REFUSED: an instrument's output may not go to /dev/null.")
        return 7

    print(f"### MARKER gpu_sampler label={args.label!r} out={args.out} "
          f"ceiling={args.ceiling_s}s interval={args.interval_s}s", flush=True)

    try:
        version = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=driver_version,name", "--format=csv,noheader"],
            text=True, timeout=10).strip()
    except Exception as exc:
        print(f"nvidia-smi unusable: {type(exc).__name__}: {exc}")
        return 6
    print(f"  gpu: {version}", flush=True)

    fields = GAUGES + COUNTERS
    ok, bad = validate(fields)
    print(f"  field validation: {len(ok)} supported, {len(bad)} unsupported", flush=True)
    for entry in bad:
        print(f"    UNSUPPORTED {entry}", flush=True)
    if bad:
        print("  REFUSING TO SAMPLE: one unsupported field voids nvidia-smi's "
              "whole query, so this would have recorded nothing at exit 0.", flush=True)
        return 5
    print(f"  fields: {','.join(ok)}", flush=True)

    try:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        handle = args.out.open("w")
    except Exception as exc:
        print(f"output path unwritable: {type(exc).__name__}: {exc}")
        return 7

    signal.signal(signal.SIGTERM, _handle)
    signal.signal(signal.SIGINT, _handle)

    header = {"record": "header", "label": args.label, "gpu": version,
              "fields": ok, "interval_s": args.interval_s,
              "ceiling_s": args.ceiling_s, "utc_start": time.time(),
              "monotonic_start": time.monotonic()}
    handle.write(json.dumps(header) + "\n")
    handle.flush()

    start = time.monotonic()
    stamps: list[float] = []
    na_counts = {field: 0 for field in ok}
    present_counts = {field: 0 for field in ok}
    failures: list[str] = []
    first_counters: dict | None = None
    last_counters: dict | None = None
    reason = "ceiling"
    index = 0

    while True:
        if _STOP["signal"] is not None:
            reason = f"signal {_STOP['signal']}"
            break
        now = time.monotonic()
        if now - start >= args.ceiling_s:
            reason = "ceiling"
            break
        try:
            line = smi(ok)
            values = [v.strip() for v in line.split(",")]
            if len(values) != len(ok):
                raise ValueError(f"{len(values)} values for {len(ok)} fields: {line!r}")
            sample = {"record": "sample", "i": index, "t": round(now - start, 4),
                      "utc": time.time()}
            counters = {}
            for field, raw in zip(ok, values):
                parsed, is_na = parse(raw)
                sample[field] = parsed
                if is_na:
                    na_counts[field] += 1
                else:
                    present_counts[field] += 1
                if field.startswith("clocks_event_reasons_counters."):
                    counters[field] = parsed
            if first_counters is None:
                first_counters = counters
            last_counters = counters
            handle.write(json.dumps(sample) + "\n")
            handle.flush()
            stamps.append(now - start)
            index += 1
        except Exception as exc:
            message = f"i={index} t={round(now-start,3)} {type(exc).__name__}: {str(exc)[:160]}"
            failures.append(message)
            handle.write(json.dumps({"record": "failure", "i": index,
                                     "t": round(now - start, 4),
                                     "error": message}) + "\n")
            handle.flush()
            print(f"  SAMPLE FAILURE {message}", flush=True)
            if len(failures) >= 10:
                reason = "10 consecutive-or-total sample failures"
                break
        # sleep to the next tick; never a busy-wait
        target = start + (index + len(failures)) * args.interval_s
        delay = target - time.monotonic()
        if delay > 0:
            time.sleep(min(delay, args.interval_s))

    span = time.monotonic() - start
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    expected = int(math.floor(span / args.interval_s)) if args.interval_s > 0 else 0
    counter_delta = None
    if first_counters and last_counters:
        counter_delta = {
            key: (last_counters[key] - first_counters[key])
            if isinstance(last_counters.get(key), int) and isinstance(first_counters.get(key), int)
            else None
            for key in first_counters
        }

    coverage = {
        "record": "coverage",
        "label": args.label,
        "exit_reason": reason,
        "samples": len(stamps),
        "failures": len(failures),
        "span_s": round(span, 3),
        "interval_s": args.interval_s,
        "expected_samples_at_interval": expected,
        "shortfall": expected - len(stamps),
        "achieved_hz": round(len(stamps) / span, 4) if span > 0 else None,
        "mean_gap_s": round(sum(gaps) / len(gaps), 4) if gaps else None,
        "max_gap_s": round(max(gaps), 4) if gaps else None,
        "min_gap_s": round(min(gaps), 4) if gaps else None,
        "na_counts": na_counts,
        "present_counts": present_counts,
        "counters_first": first_counters,
        "counters_last": last_counters,
        "counters_delta_over_span": counter_delta,
        "empty": len(stamps) == 0,
        "out": str(args.out),
    }
    handle.write(json.dumps(coverage) + "\n")
    handle.close()

    size = args.out.stat().st_size
    lines = sum(1 for _ in args.out.open())
    print()
    if coverage["empty"]:
        print(f"  COVERAGE: EMPTY -- 0 samples over {coverage['span_s']}s. "
              f"This is ABSENT, not zero. exit_reason={reason}", flush=True)
    else:
        print(
            "  COVERAGE: "
            f"{coverage['samples']} samples / {coverage['span_s']}s = "
            f"{coverage['achieved_hz']} Hz; expected {expected} at "
            f"{args.interval_s}s, shortfall {coverage['shortfall']}; "
            f"gaps mean {coverage['mean_gap_s']}{'s' if gaps else ' (ABSENT: <2 samples)'} "
            f"max {coverage['max_gap_s']}{'s' if gaps else ''}; "
            f"failures {coverage['failures']}; "
            f"NA per field {{{', '.join(f'{k.split(chr(46))[-1]}={v}' for k, v in na_counts.items() if v)}}}"
            f"{' (no field read N/A)' if not any(na_counts.values()) else ''}; "
            f"exit_reason={reason}",
            flush=True,
        )
        print(f"  throttle counters delta over the span: {counter_delta}", flush=True)
    print(f"  read-back: {args.out} is {size} bytes, {lines} JSONL lines "
          f"(1 header + {coverage['samples']} samples + {coverage['failures']} failures + 1 coverage)",
          flush=True)

    if args.coverage_out:
        args.coverage_out.write_text(json.dumps(coverage, indent=2) + "\n")
        print(f"  wrote {args.coverage_out} ({args.coverage_out.stat().st_size} bytes)", flush=True)

    if coverage["empty"]:
        return 4
    if reason.startswith("signal"):
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
