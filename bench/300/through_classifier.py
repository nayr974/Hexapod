#!/usr/bin/env python3
"""TASK 300 ARM A: the twenty through the PRODUCTION CALLABLE, once.

`ask_verdict.py` constructs a `VerdictClassifier` and then calls
`client.decide` directly, so its output's `classifier` block is all zeros and
is NOT a measurement -- the state builder and the question are production's,
but `VerdictClassifier.__call__` (the callable `taste.tick` takes as
`classify`), `questions.consume`'s floor and `verdict_of`'s mapping to the
`Verdict` type are not driven by it. This drives the callable itself over the
twenty, once each, and records what the miner would have received
(CLAUDE.md: "the production entry point runs once against the target's
shape"; "a caller is driven with its default config" -- `min_p` is left to
`DEFAULT_MIN_P`, i.e. the shipped 0.0).

Read-only on the live service. Nothing is spoken, played or unmuted; the
store is not touched (the input is gx10-1's exported file); the key is read
by `ask_verdict._env_file` and never printed.

    PYTHONPATH=<four src dirs> uv run python bench/300/through_classifier.py \
        --lines bench/300/store-lines.json --out bench/300/classifier-run.json
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import pathlib
import sys


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lines", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--port", default="8020")
    args = ap.parse_args()

    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    from ask_verdict import BOX_ENV, ENV_FILE, _env_file

    from brain.decision.client import DecisionClient
    from brain.mind_loop.taste_verdict import (
        VerdictClassifier, VerdictUnavailable, build_state, resolve_target,
    )

    addr = _env_file(BOX_ENV).get("HEXAPOD_BIND_ADDR", "")
    key = _env_file(ENV_FILE).get("LLAMA_API_KEY", "")
    if not addr or not key:
        print("REFUSING: address or key absent")
        return 2
    url = f"http://{addr}:{args.port}"

    payload = json.loads(pathlib.Path(args.lines).read_text())
    items = payload["items"]
    #: The bench budget, as in `ask_verdict.py` and for the same reason: a
    #: timeout would be a missing sample read as a missing opinion. The live
    #: budget's adequacy is `latency_ms` in the two runs beside it.
    client = DecisionClient(url, key, budget_s=20.0)
    classify = VerdictClassifier(client)

    rows = []
    for item in items:
        line, cands = item["line"], item.get("candidates") or []
        try:
            verdict = classify(line, cands)
            row = dataclasses.asdict(verdict) if dataclasses.is_dataclass(
                verdict) else dict(vars(verdict))
            row["unavailable"] = False
        except VerdictUnavailable:
            row = {"unavailable": True}
        row.update({
            "id": item["id"],
            "state_chars": len(build_state(line, cands)),
            #: Reported beside the answer, never as a clause: it runs AFTER
            #: the question and the clauses are denominated in answers.
            "resolve_target_standalone": resolve_target(line, cands),
        })
        rows.append(row)

    minted = [r for r in rows if r.get("target") and r.get("polarity")]
    out = {
        "box": "gx10-2", "url_port": args.port,
        "entry_point": "brain.mind_loop.taste_verdict.VerdictClassifier.__call__",
        "lines_file": args.lines,
        "counters": classify.counters(),
        "client_fallbacks": dict(client.fallbacks), "client_calls": client.calls,
        "minted": len(minted), "rows": rows,
    }
    pathlib.Path(args.out).write_text(json.dumps(out, indent=1))
    print(f"counters: {classify.counters()}")
    print(f"resolve_target hits (standalone): "
          f"{sum(1 for r in rows if r['resolve_target_standalone'])}/{len(rows)}"
          f" -> {[(r['id'], r['resolve_target_standalone']) for r in rows if r['resolve_target_standalone']]}")
    print(f"would MINT (target and non-zero polarity): {len(minted)}/{len(rows)}")
    print(f"out={args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
