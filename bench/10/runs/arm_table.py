#!/usr/bin/env python3
"""bench/10/runs/arm_table.py -- the per-turn table task 10 Part D asks for.

`pi_summary.py` writes `measure.md` (end of speech -> first TTS request, ->
first audio, the Pi's playback).  This adds the three columns the brief's
Part D list needs that neither script carries:

  * decode tokens per second while TTS runs -- `runs.completion_tokens` over
    the decode window `(total_ms - ttft_ms)`, i.e. first delta to last delta,
    which on the driven topology is exactly the stretch the TTS engine is
    synthesising the same reply;
  * `bursts` and `pacing_wait_s` -- the `decode_pacing` ledger row
    (`engine.py:_record_pacing`), absent on a continuous run;
  * a paced-only "decode tok/s excluding the pacing waits", because a paced
    run's `total_ms` contains the time it spent deliberately waiting on the
    speaker and the wall rate would otherwise read as a slowdown that is not
    one.

Read-only: the snapshot is opened `mode=ro`.

    python3 bench/10/runs/arm_table.py <store-snapshot.sqlite> <run_ids.txt> [--json]
"""
from __future__ import annotations

import json
import pathlib
import sqlite3
import sys


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    as_json = "--json" in sys.argv[1:]
    if len(args) < 2:
        print(__doc__)
        return 2
    store, runs_file = pathlib.Path(args[0]), pathlib.Path(args[1])
    run_ids = [r.strip() for r in runs_file.read_text().splitlines() if r.strip()]
    db = sqlite3.connect(f"file:{store}?mode=ro", uri=True)

    pacing: dict[str, dict] = {}
    for (blob,) in db.execute(
        "select json from ledger where source='gateway' "
        "and json_extract(json,'$.event')='decode_pacing' order by id"
    ):
        row = json.loads(blob)
        pacing[row.get("run_id")] = row

    out = []
    for run in run_ids:
        rec: dict = {"run_id": run}
        term = db.execute(
            "select state, ttft_ms, total_ms, prompt_tokens, cached_tokens, completion_tokens, error "
            "from runs where run_id=? and state in ('FINAL','ABORTED','ERROR') order by id desc limit 1",
            (run,),
        ).fetchone()
        if term:
            (rec["state"], rec["ttft_ms"], rec["total_ms"], rec["prompt_tokens"],
             rec["cached_tokens"], rec["completion_tokens"], rec["error"]) = term
        p = pacing.get(run)
        rec["bursts"] = p.get("bursts") if p else None
        rec["pacing_wait_s"] = p.get("wait_s") if p else None
        rec["mode"] = p.get("mode") if p else "continuous (no decode_pacing row)"
        ttft, total, comp = rec.get("ttft_ms"), rec.get("total_ms"), rec.get("completion_tokens")
        if ttft is not None and total is not None and comp:
            decode_s = (total - ttft) / 1000.0
            rec["decode_s"] = round(decode_s, 3)
            rec["tok_per_s_wall"] = round(comp / decode_s, 3) if decode_s > 0 else None
            wait = rec.get("pacing_wait_s")
            if wait:
                net = decode_s - float(wait)
                rec["tok_per_s_excl_wait"] = round(comp / net, 3) if net > 0 else None
        out.append(rec)

    if as_json:
        print(json.dumps(out, indent=2))
        return 0

    head = ["run", "state", "ttft ms", "comp tok", "decode s", "tok/s wall",
            "tok/s ex-wait", "bursts", "wait s"]
    widths = [14, 7, 8, 9, 9, 11, 14, 7, 7]
    print("  ".join(h.rjust(w) for h, w in zip(head, widths)))
    print("  ".join("-" * w for w in widths))
    for rec in out:
        cells = [rec["run_id"], str(rec.get("state") or "-"),
                 str(rec.get("ttft_ms") or "-"), str(rec.get("completion_tokens") or "-"),
                 f"{rec['decode_s']:.3f}" if rec.get("decode_s") is not None else "-",
                 f"{rec['tok_per_s_wall']:.2f}" if rec.get("tok_per_s_wall") is not None else "-",
                 f"{rec['tok_per_s_excl_wait']:.2f}" if rec.get("tok_per_s_excl_wait") is not None else "-",
                 str(rec.get("bursts") if rec.get("bursts") is not None else "-"),
                 f"{float(rec['pacing_wait_s']):.2f}" if rec.get("pacing_wait_s") is not None else "-"]
        print("  ".join(c.rjust(w) for c, w in zip(cells, widths)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
