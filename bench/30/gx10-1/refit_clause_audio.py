#!/usr/bin/env python3
"""Re-fit `audio_ms = a + b * spoken_chars` from the store's `tts_trace` rows.

READ-ONLY. The store is opened `file:...?mode=ro` and no statement in this
file writes: it is run against the database the live brain is serving from.

WHY IT EXISTS. `brain/turn/pacing.py` converts the opening clause's floor from
SECONDS (`BRAIN_FIRST_CLAUSE_MIN_S`) into CHARACTERS with three constants --
`DEFAULT_FIRST_CLAUSE_AUDIO_MS_FIXED`, `..._PER_CHAR` and
`..._P5_RESIDUAL` -- and those three are a measurement, not a policy: one
day's fit (2026-09-11, 833 clauses) on one model and one TTS engine. This
script is how they are taken again.

TWO POPULATIONS, ON PURPOSE. Clause 0 and the clauses after it are not the
same distribution and must not be fitted together when the number being set is
clause 0's floor: the opening pays a lead-in the others do not
(clause-0 intercept 843.6 ms against 665.6 ms for later clauses, n=158 on the
2026-09-11 data). The script prints both, and the floor reads clause 0's.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import sqlite3
import sys

DEFAULT_STORE = "~/.local/share/hexapod/hexapod.db"
TTS_TRACE_EVENT = "tts_trace"

#: What `brain/turn/pacing.py` is carrying right now, printed beside the new
#: fit so a re-fit is a comparison rather than a number in isolation.
CURRENT = {
    "fixed_ms": 697.80,
    "per_char_ms": 60.146,
    "p5_residual_ms": -913.9,
    "fitted": "2026-09-11, 833 clauses",
}

HELP_EPILOG = """\
WHAT INVALIDATES THE CURRENT COEFFICIENTS
-----------------------------------------
They describe how many milliseconds of audio one SPOKEN character buys from
one particular voice saying one particular model's prose. Re-fit -- and until
you have, do not trust the floor -- when ANY of these changes:

  * THE TTS ENGINE. A different engine, a different build or container image
    of `tts-qwen3-vc`, a different runtime (faster-qwen3-tts vs anything
    else), a changed sample rate, or a chunking change that moves where the
    lead-in silence lands. `b` is the voice's speaking rate and `a` is its
    lead-in plus trailing pause; both are the engine's.
  * THE VOICE OR ITS INSTRUCTION. A new clone in
    `deploy/tts-qwen3-vc/voices.json`, a new seed, or a changed per-request
    `instruct` string ("speak happily, warm and bright"): pace is part of what
    the instruction asks for.
  * THE MODEL. A different Tier A model, or a prompt change that moves the
    reply template, changes the sentence length distribution, or changes how
    often `[EMOTION:...]` tags appear. The fit's x-axis is characters the
    speaker was handed; what the model writes decides that distribution, and
    `a` is estimated from the short clauses in it.

Not invalidating: a change to `BRAIN_FIRST_CLAUSE_MIN_S` itself (that is the
number the fit converts), or to the pacing mode.

THE COMMAND
-----------
  uv run python bench/30/gx10-1/refit_clause_audio.py

and then edit the three constants beside
`DEFAULT_FIRST_CLAUSE_AUDIO_MS_FIXED` in `brain/turn/pacing.py`, recording the
date, the clause count and the engine/model the fit was taken on.
"""


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="refit_clause_audio.py",
        description=(
            "Fit audio_ms = a + b * spoken_chars over the store's tts_trace "
            "clauses, for clause 0 and for all clauses. Read-only."
        ),
        epilog=HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--store",
        default=os.environ.get("BRAIN_STORE_PATH", DEFAULT_STORE),
        help=f"path to hexapod.db (default: {DEFAULT_STORE})",
    )
    parser.add_argument(
        "--since",
        default="",
        metavar="ISO",
        help="only ledger rows with ts >= this (e.g. 2026-09-11)",
    )
    parser.add_argument(
        "--until", default="", metavar="ISO", help="only ledger rows with ts < this"
    )
    parser.add_argument(
        "--session", default="", metavar="ID", help="only this session_id"
    )
    parser.add_argument(
        "--max-rows",
        type=int,
        default=0,
        metavar="N",
        help="print at most N clause rows per population (0 = all, the default)",
    )
    parser.add_argument(
        "--min-chars",
        type=int,
        default=1,
        metavar="N",
        help="drop clauses shorter than this many characters (default 1)",
    )
    return parser.parse_args(argv)


def connect_readonly(path: str) -> sqlite3.Connection:
    """`file:...?mode=ro`. Anything that would write raises instead."""
    resolved = pathlib.Path(path).expanduser()
    if not resolved.exists():
        sys.exit(f"no store at {resolved}")
    uri = f"file:{resolved}?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.execute("PRAGMA query_only = ON")
    return con


def clause_rows(con: sqlite3.Connection, args: argparse.Namespace) -> list[dict]:
    """Every clause of every `tts_trace` row, flattened.

    `chars` is what `TtsTrace.clause_start` stamped: the clause as the TTS
    engine was asked for it, which is `parse_tags` output through
    `shape_text` -- the characters the speaker actually got, and the same
    quantity `ClauseCutter._spoken_head_len` floors on.
    """
    sql = ["select id, ts, json from ledger where source = 'gateway'"]
    params: list[object] = []
    sql.append("and json like '%\"event\": \"tts_trace\"%'")
    if args.since:
        sql.append("and ts >= ?")
        params.append(args.since)
    if args.until:
        sql.append("and ts < ?")
        params.append(args.until)
    sql.append("order by id")
    out: list[dict] = []
    for ledger_id, ts, blob in con.execute(" ".join(sql), params):
        try:
            row = json.loads(blob)
            if isinstance(row, str):
                row = json.loads(row)
        except (TypeError, ValueError):
            continue
        if not isinstance(row, dict) or row.get("event") != TTS_TRACE_EVENT:
            continue
        if args.session and row.get("session_id") != args.session:
            continue
        rate = int(row.get("sample_rate") or 24000)
        for clause in row.get("clauses") or []:
            chars = int(clause.get("chars") or 0)
            nbytes = int(clause.get("bytes") or 0)
            if clause.get("error") or chars < args.min_chars or nbytes <= 0:
                continue
            out.append(
                {
                    "ledger_id": ledger_id,
                    "ts": ts,
                    "run_id": row.get("run_id"),
                    "session_id": row.get("session_id"),
                    "index": int(clause.get("index") or 0),
                    "emit_reason": clause.get("emit_reason") or "-",
                    "chars": chars,
                    "audio_ms": nbytes * 1000.0 / (2.0 * rate),
                }
            )
    return out


def fit(rows: list[dict]) -> dict | None:
    """Ordinary least squares on (chars, audio_ms). Pure Python on purpose:
    this script is run on the box, beside a live brain, with no imports the
    brain does not already have."""
    n = len(rows)
    if n < 2:
        return None
    xs = [r["chars"] for r in rows]
    ys = [r["audio_ms"] for r in rows]
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx <= 0:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    b = sxy / sxx
    a = my - b * mx
    residuals = sorted(y - (a + b * x) for x, y in zip(xs, ys, strict=True))
    mean_r = sum(residuals) / n
    sd = math.sqrt(sum((r - mean_r) ** 2 for r in residuals) / (n - 1)) if n > 1 else 0.0
    return {
        "n": n,
        "a": a,
        "b": b,
        "sd": sd,
        "chars_min": min(xs),
        "chars_max": max(xs),
        "residuals": residuals,
    }


def pct(values: list[float], q: float) -> float:
    """The percentile the results files use: nearest-rank on a sorted list."""
    if not values:
        return float("nan")
    k = max(0, min(len(values) - 1, int(round(q / 100.0 * (len(values) - 1)))))
    return values[k]


def print_rows(rows: list[dict], result: dict | None, limit: int) -> None:
    print(
        f"    {'ledger':>7} {'idx':>4} {'chars':>6} {'audio_ms':>9} "
        f"{'pred_ms':>9} {'resid_ms':>9}  {'emit':<13} run"
    )
    shown = rows if limit <= 0 else rows[:limit]
    for r in shown:
        if result is None:
            pred = resid = float("nan")
        else:
            pred = result["a"] + result["b"] * r["chars"]
            resid = r["audio_ms"] - pred
        print(
            f"    {r['ledger_id']:>7} {r['index']:>4} {r['chars']:>6} "
            f"{r['audio_ms']:>9.1f} {pred:>9.1f} {resid:>9.1f}  "
            f"{r['emit_reason']:<13} {r['run_id']}"
        )
    if limit > 0 and len(rows) > limit:
        print(f"    ... {len(rows) - limit} more rows (use --max-rows 0 for all)")


def report(name: str, rows: list[dict], limit: int) -> dict | None:
    print()
    print("=" * 78)
    print(f"{name}  --  n = {len(rows)}")
    print("=" * 78)
    result = fit(rows)
    print_rows(rows, result, limit)
    print()
    if result is None:
        print("    too few rows to fit")
        return None
    res = result["residuals"]
    print(f"    audio_ms = {result['a']:.2f} + {result['b']:.3f} * spoken_chars")
    print(f"    n        = {result['n']}   chars {result['chars_min']}..{result['chars_max']}")
    print(
        "    residual   p5 {:+.1f}  p25 {:+.1f}  p50 {:+.1f}  p75 {:+.1f}  p95 {:+.1f}"
        "  sd {:.1f}".format(
            pct(res, 5), pct(res, 25), pct(res, 50), pct(res, 75), pct(res, 95), result["sd"]
        )
    )
    return result


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    con = connect_readonly(args.store)
    try:
        rows = clause_rows(con, args)
    finally:
        con.close()
    store = pathlib.Path(args.store).expanduser()
    print(f"store    file:{store}?mode=ro  (read-only; PRAGMA query_only)")
    print(f"filters  since={args.since or '-'} until={args.until or '-'} "
          f"session={args.session or '-'} min_chars={args.min_chars}")
    print(f"carried  a = {CURRENT['fixed_ms']}  b = {CURRENT['per_char_ms']}  "
          f"p5 = {CURRENT['p5_residual_ms']}   ({CURRENT['fitted']})")
    if not rows:
        print("\nno tts_trace clauses matched. Is BRAIN_TTS_TRACE=1 on the brain?")
        return 1

    first = [r for r in rows if r["index"] == 0]
    clause0 = report("CLAUSE 0 -- what the opening-clause floor is sized from", first,
                     args.max_rows)
    every = report("ALL CLAUSES -- the population the carried constants were fitted on",
                   rows, args.max_rows)

    print()
    print("=" * 78)
    print("THE THREE CONSTANTS")
    print("=" * 78)
    for label, result in (("clause 0", clause0), ("all clauses", every)):
        if result is None:
            continue
        res = result["residuals"]
        print(
            f"    {label:<12} DEFAULT_FIRST_CLAUSE_AUDIO_MS_FIXED       = {result['a']:.2f}\n"
            f"    {'':<12} DEFAULT_FIRST_CLAUSE_AUDIO_MS_PER_CHAR    = {result['b']:.3f}\n"
            f"    {'':<12} DEFAULT_FIRST_CLAUSE_AUDIO_MS_P5_RESIDUAL = {pct(res, 5):.1f}"
        )
    print()
    print("    `--help` says what invalidates these. Nothing here writes to the store.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
