#!/usr/bin/env python3
"""bench/11/addendum/pacing_rows.py -- the addendum's new `decode_pacing` fields, per turn.

`bench/11/partF/arm_summary.py` prints the fields the mode had in Part F
(`requests`, `first_clause_chars`, `hold_s`, `hold_release`,
`continuation_prompt_tokens`). Item 1 of the addendum adds three more, and
changes what one of the old ones means:

  * `abort_used`      -- did the engine close the stream at the first clause,
                         or did request 1 run to `request1_max_tokens`?
  * `request1_max_tokens` -- the ceiling request 1 was issued with (40 with the
                         abort, 16 with `BRAIN_FIRST_CLAUSE_ABORT=0`).
  * `first_clause_tokens` -- what request 1 actually decoded. An ESTIMATE
                         (`len(text)//3`) when `abort_used` is true, because an
                         aborted stream never delivers the usage block.
  * `prompt_tokens_per_burst` -- opens with `0` for an aborted request 1, so
                         `runs.prompt_tokens` / `cached_tokens` price request 2
                         alone on those turns.

It also prints the `model_gateway` ledger rows per run so the deliberate
`error: "GeneratorExit"` row for an aborted request 1 can be counted and told
apart from a real error.

    python3 bench/11/addendum/pacing_rows.py <arm-dir> [--label ...]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sqlite3


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("arm_dir")
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    d = pathlib.Path(a.arm_dir)
    run_ids = [r.strip() for r in (d / "run_ids.txt").read_text().splitlines() if r.strip()]
    db = sqlite3.connect(f"file:{d / 'store-snapshot.sqlite'}?mode=ro", uri=True)

    pacing: dict[str, dict] = {}
    gw_errors: dict[str, list[str]] = {}
    for (blob,) in db.execute("select json from ledger where source='gateway' order by id"):
        try:
            rec = json.loads(blob)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(rec, str):
            try:
                rec = json.loads(rec)
            except Exception:  # noqa: BLE001
                continue
        if not isinstance(rec, dict):
            continue
        rid = rec.get("run_id")
        if not rid:
            continue
        if rec.get("event") == "decode_pacing":
            pacing[rid] = rec
        elif rec.get("event") == "model_gateway" and rec.get("error"):
            gw_errors.setdefault(rid, []).append(str(rec.get("error")))

    print(f"# {a.label or d.name}: the addendum's `decode_pacing` fields, per turn")
    print()
    h = ("| # | run | mode | requests | abort_used | request1_max_tokens | "
         "first_clause_chars | first_clause_tokens | hold_s | hold_release | "
         "prompt_tokens_per_burst | continuation_prompt_tokens | gateway errors |")
    print(h)
    print("|" + "---|" * (h.count("|") - 1))
    for n, run in enumerate(run_ids, 1):
        p = pacing.get(run) or {}
        errs = gw_errors.get(run) or []
        errs_s = ", ".join(f"`{e}`" for e in errs) or "-"
        print(f"| {n} | `{run}` | {p.get('mode', '-')} | {p.get('requests', '-')} | "
              f"{p.get('abort_used', '-')} | {p.get('request1_max_tokens', '-')} | "
              f"{p.get('first_clause_chars', '-')} | {p.get('first_clause_tokens', '-')} | "
              f"{p.get('hold_s', '-')} | {p.get('hold_release') or '-'} | "
              f"{p.get('prompt_tokens_per_burst', '-')} | "
              f"{p.get('continuation_prompt_tokens', '-')} | {errs_s} |")

    print()
    rows = [pacing[r] for r in run_ids if r in pacing]
    aborts = [r for r in rows if r.get("abort_used")]
    holds = [r.get("hold_s") for r in rows if r.get("hold_s") is not None]
    print(f"- `decode_pacing` rows: {len(rows)} of {len(run_ids)} turns; "
          f"modes {sorted({r.get('mode') for r in rows})}")
    print(f"- `abort_used` true on {len(aborts)} of {len(rows)}; "
          f"`request1_max_tokens` {sorted({r.get('request1_max_tokens') for r in rows})}")
    if holds:
        s = sorted(holds)
        print(f"- `hold_s`: min {s[0]:.3f}, p50 {s[len(s)//2]:.3f}, max {s[-1]:.3f}; "
              f"releases {sorted({r.get('hold_release') for r in rows if r.get('hold_release')})}")
    ge = sum(1 for v in gw_errors.values() for e in v if e == "GeneratorExit")
    other = sorted({e for v in gw_errors.values() for e in v if e != "GeneratorExit"})
    print(f"- `model_gateway` rows with an error, over these runs: "
          f"{ge} x `GeneratorExit` (the abort, by design), other: {other or 'none'}")
    print()
    print("All turns' `decode_pacing` rows, verbatim:")
    for n, run in enumerate(run_ids, 1):
        if run in pacing:
            print(f"  {n} {run}: {json.dumps(pacing[run], sort_keys=True)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
