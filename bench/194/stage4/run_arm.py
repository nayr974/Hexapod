"""One stage-4 arm: task 60's frozen 144-row schedule, on a NAMED container.

This is the only entry point that sends generation requests. It wires R1
(`task60.py`) and R2 (`engine_identity.py`) onto task 60's own `run` module
and then runs task 60's `Bench` unchanged.

  PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 \
  .venv/bin/python3 bench/194/stage4/run_arm.py \
      --container qwen38-flash --out /dev/shm/194-stage4/L1 --label stage4-L1

`--container` is REQUIRED and has no default, so the blind form
(`run.py:18`'s hardcoded `qwen38-flash`) is not reachable from here: it is not
that it is forbidden, it is that there is nothing to fall back to.

What this adds to task 60's identity record, and why
----------------------------------------------------
`run.py:59` writes `identity.json` with `harness_hashes` globbed from
`bench/60/gx10-1/*.py` and `source` from `git rev-parse HEAD` in the process
cwd. Neither of those sees stage 4's own files, and `source` is the BENCH
revision while `_body` is imported from the LIVE checkout (an editable
install; see `task60.brain_provenance`). So this script also writes
`stage4.json` -- before the arm, and again after it -- carrying the stage-4
file hashes, both revisions, and the serving-binding evidence at both ends of
the arm. It is written to a SIBLING path first, because `run.py:52` refuses an
`--out` that already exists and an arm that aborts in `Bench.__init__` would
otherwise leave no record at all.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime
import json
import os
import sys
from pathlib import Path

import engine_identity
import task60


def utc() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--container",
        required=True,
        help="REQUIRED, no default: the container under test. It is asserted "
        "Running and asserted to be the process answering --base.",
    )
    parser.add_argument("--out", type=Path, required=True, help="absolute, must not exist")
    parser.add_argument("--label", required=True, help="fresh per arm per boot (README.md:14-16)")
    parser.add_argument("--base", default=task60.BASE_URL)
    parser.add_argument("--tolerance-s", type=float, default=engine_identity.DEFAULT_TOLERANCE_S)
    parser.add_argument("--quality-only", action="store_true")
    parser.add_argument(
        "--preflight-only",
        action="store_true",
        help="run every check and write stage4.json, then stop before the "
        "first generation POST. Sends no /v1/chat/completions.",
    )
    args = parser.parse_args()

    if not args.out.is_absolute():
        parser.error(f"--out must be absolute, got {args.out}")

    print(f"### MARKER stage4 arm label={args.label} container={args.container} out={args.out}")

    suite, run = task60.load()
    if run.BASE != args.base:
        print(f"  STOP: suite.BASE={run.BASE!r} != --base {args.base!r}")
        return 2

    # `run.py:59` shells out to `git rev-parse HEAD` in the process cwd. Make
    # that unambiguous rather than inherited.
    os.chdir(task60.REPO)

    provenance = task60.brain_provenance()
    record = {
        "utc": utc(),
        "label": args.label,
        "container": args.container,
        "base_url": args.base,
        "out": str(args.out),
        "provenance": provenance,
        "stage4_file_sha256": task60.stage4_hashes(),
        "task60_file_sha256": task60.task60_hashes(),
        "repairs": ["R1 suite.GatewayConfig shim", "R2 required --container identity"],
        "r1_control_147_intact": True,
        "serving_binding_before": None,
        "serving_binding_after": None,
        "status": "preflight",
    }
    sidecar = args.out.parent / (args.out.name + "-stage4.json")
    args.out.parent.mkdir(parents=True, exist_ok=True)

    def flush(where: str = "") -> None:
        sidecar.write_text(json.dumps(record, indent=2) + "\n")
        if args.out.is_dir():
            (args.out / "stage4.json").write_text(json.dumps(record, indent=2) + "\n")
        print(f"  wrote {sidecar}{(' and ' + str(args.out / 'stage4.json')) if args.out.is_dir() else ''} {where}")

    print("  provenance:")
    for key in ("brain_module_file", "brain_checkout_head", "bench_worktree_root", "bench_worktree_head"):
        print(f"    {key:<22}{provenance[key]}")

    print("  R2 serving binding, BEFORE the arm:")
    try:
        before = engine_identity.assert_serving(
            args.container, args.base, args.tolerance_s, "qwen3.8-flash-next"
        )
    except Exception as exc:
        record["status"] = f"{type(exc).__name__}: {exc}"
        flush("(binding refused)")
        print(f"  STOP: {exc}")
        return 3
    record["serving_binding_before"] = before
    print(
        f"    bound: pid {before['matching_pids']} of container "
        f"{before['container_id'][:16]} (root={before['matched_root_pid']}), "
        f"delta {before['delta_s_best']}s, models {before.get('served_model_ids')}"
    )
    flush("(pre-arm)")

    if args.preflight_only:
        record["status"] = "preflight-only; no generation POST sent"
        flush("(preflight only)")
        print("  preflight-only: stopping before the first generation POST.")
        return 0

    # R2: the container name is threaded into task 60's own identity path.
    run.identity = engine_identity.make_identity(args.container, args.base, args.tolerance_s)

    bench = None
    status = "not started"
    try:
        bench = run.Bench(args.out, args.label, args.quality_only)
        asyncio.run(bench.run())
        status = "completed"
    except Exception as exc:  # task 60's run.main() semantics, kept
        status = type(exc).__name__ + ": " + str(exc)
    finally:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "status.json").write_text(
            json.dumps(
                {"status": status, "utc": utc(), "posts": bench.posts if bench else 0},
                indent=2,
            )
        )
        record["status"] = status
        record["posts"] = bench.posts if bench else 0
        try:
            record["serving_binding_after"] = engine_identity.assert_serving(
                args.container, args.base, args.tolerance_s, "qwen3.8-flash-next"
            )
            print("  R2 serving binding, AFTER the arm: bound")
        except Exception as exc:
            record["serving_binding_after"] = {
                "FAILED": f"{type(exc).__name__}: {exc}"
            }
            print(f"  R2 serving binding AFTER the arm FAILED: {exc}")
        flush("(post-arm)")

    print(status, flush=True)
    rows = args.out / "rows.json"
    if rows.exists():
        data = json.loads(rows.read_text())
        print(f"  read-back: rows.json {len(data)} rows, status.json status={status!r}")
    else:
        print("  read-back: rows.json ABSENT")
    return 0 if status == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
