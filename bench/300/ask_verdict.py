#!/usr/bin/env python3
"""TASK 300: ask the live decision service the `verdict` question, N times a line.

RUN BY ITS AUTHOR ON gx10-2, 2026-10-29. `DRY_RUN=1` prints the plan and the
resolved address and asks nothing.

**THE SECRET IS NEVER ECHOED, GREPPED OR PUT ON A COMMAND LINE** (CLAUDE.md).
`_env_file` is a NON-EXECUTING parser over `~/.config/hexapod/speech-box.env`;
the value is held in memory, handed to `DecisionClient`, and never printed --
not its value and not its length.

**WHAT THIS IS AND IS NOT.** It is the production entry point
(`brain.mind_loop.taste_verdict.VerdictClassifier`) driven once against the
live service with production's exact shape, and the service's `top_p`
distribution for this question. It is NOT brief 300 step 2's reproducibility
arm: that one is twenty of THE ROBOT'S OWN spoken lines, which this box has no
store to export. Two populations, and results 300 keeps them apart.

    PYTHONPATH=<four src dirs> uv run python bench/300/ask_verdict.py \
        --lines bench/300/shape-lines.json --repeats 3 --out bench/300/<name>.json
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import time

ENV_FILE = pathlib.Path.home() / ".config" / "hexapod" / "speech-box.env"
BOX_ENV = pathlib.Path("deploy/gx10-2/box.env")


def _env_file(path: pathlib.Path) -> dict[str, str]:
    """A NON-EXECUTING reader. `KEY=value`, `#` comments, nothing else."""
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        out[key.strip()] = value.strip().strip('"').strip("'")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lines", required=True)
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--out", required=True)
    ap.add_argument("--port", default="8020")
    args = ap.parse_args()

    from brain.decision import questions as q
    from brain.decision.client import DecisionClient
    from brain.mind_loop.taste_verdict import VerdictClassifier, build_state

    #: The address comes from the box's own file, never typed (147 B.2).
    addr = _env_file(BOX_ENV).get("HEXAPOD_BIND_ADDR", "")
    if not addr:
        print("REFUSING: HEXAPOD_BIND_ADDR is not in deploy/gx10-2/box.env")
        return 2
    url = f"http://{addr}:{args.port}"
    key = _env_file(ENV_FILE).get("LLAMA_API_KEY", "")
    if not key:
        print(f"REFUSING: no LLAMA_API_KEY in {ENV_FILE} (the service fails closed)")
        return 2

    payload = json.loads(pathlib.Path(args.lines).read_text())
    items = payload["items"]
    print(f"plan: {len(items)} line(s) x {args.repeats} = "
          f"{len(items) * args.repeats} call(s) to {url}/v1/systemone, "
          f"question={q.VERDICT.kind}, options={','.join(q.VERDICT.options)}")
    if os.environ.get("DRY_RUN") == "1":
        print("DRY_RUN=1: nothing asked")
        return 0

    #: The budget is lifted well past the live 250 ms ON PURPOSE and the fact
    #: is recorded: this is a bench measuring the SERVICE's answers, and a
    #: timeout here would be a missing sample read as a missing opinion. The
    #: live path keeps its own budget; `latency_ms` below is what says whether
    #: 250 ms is enough for this question's prompt length.
    client = DecisionClient(url, key, budget_s=20.0)
    shim = VerdictClassifier(client)
    rows = []
    for item in items:
        for rep in range(args.repeats):
            state = build_state(item["line"], item.get("candidates") or [])
            t0 = time.perf_counter()
            decision = client.decide(state, q.VERDICT)
            ms = int(round((time.perf_counter() - t0) * 1000))
            rows.append({
                "id": item["id"], "kind": item.get("kind"), "rep": rep,
                "state_chars": len(state), "wall_ms": ms,
                "answered": decision is not None,
                "chosen": None if decision is None else decision.chosen,
                "top_p": None if decision is None else decision.top_p,
                "probs": None if decision is None else dict(decision.probs),
                "latency_ms": None if decision is None else decision.latency_ms,
            })
    out = {
        "box": "gx10-2", "url_port": args.port, "repeats": args.repeats,
        "question": q.VERDICT.kind, "options": list(q.VERDICT.options),
        "minting": sorted(q.VERDICT_MINTING),
        "floor_shipped": float(q.DEFAULT_MIN_P[q.VERDICT.kind]),
        "fallbacks": dict(client.fallbacks), "calls": client.calls,
        "classifier": shim.counters(), "rows": rows,
    }
    pathlib.Path(args.out).write_text(json.dumps(out, indent=1))
    answered = sum(1 for r in rows if r["answered"])
    print(f"done: {answered}/{len(rows)} answered, out={args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
