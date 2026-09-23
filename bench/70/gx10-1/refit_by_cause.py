#!/usr/bin/env python3
"""Re-fit `audio_ms = a + b * spoken_chars` for clause 0, POPULATION DEFINED BY CAUSE.

READ-ONLY. Opens the store `mode=ro` and issues no statement that writes.

WHY THIS EXISTS BESIDE bench/30/gx10-1/refit_clause_audio.py
------------------------------------------------------------
That script is the refit, and it is correct in its arithmetic. Its filters are
`--since/--until/--session/--max-rows/--min-chars` and **it has no filter on the
trace's `reason`**, so it fits every clause-0 row in the window regardless of
whether the synthesis it measures ever finished.

On 2026-09-23 that produced a badly wrong answer and nearly a wrong publish.
Run over the window since the task 32 tag fix it fitted 1,247 clause-0 rows and
returned p5 = -2,727.7, which converts a 2.0 s floor to **72** spoken characters
against the live 37. The cause was 104 rows carrying exactly 640.0 ms of audio
across 5 to 68 characters. 640 ms is not short speech: it is two chunks
(30,720 bytes at 24 kHz, 16-bit) of a synthesis that was CANCELLED. The text was
handed to TTS in full and the audio stopped when the clause was interrupted.

The clause-0 population splits by `reason`:

    audio_end   853   mean audio 3.77 s at 45 chars   <- complete synthesis
    tts_cancel  135   mean 1.63 s at 49 chars         <- cancelled, partial
    closed      121   mean 3.75 s at 55 chars
    barge        74   mean 2.15 s at 43 chars         <- barged, partial
    final        46 ; barge_in 16 ; error 1 ; aborted 1

The 2026-09-11 fit's population is `audio_end` — complete syntheses — which has
853 clause-0 rows today against that fit's recorded 833. Fitted on that same
definition the refit barely moves the conversion: 2.0 s goes to 34 characters,
not 72, and the residual scatter IMPROVES (sd 655 against 840), which is what
you expect once incomplete syntheses stop being counted as slow ones.

THE LESSON, and it is why this file is kept rather than the answer alone: the
first attempt excluded the 640.0 ms rows by VALUE, three different ways, and the
three agreeing was reported as robustness. They agreed because they removed the
same symptom while leaving the rest of the contaminated population in place.
**Three filters agreeing on the same contaminated population is not robustness.**
The population is defined by cause — by the field that says whether the thing
being measured happened — and the cause was one field away in a row already
printed.

USAGE
    .venv/bin/python3 bench/70/gx10-1/refit_by_cause.py
    .venv/bin/python3 bench/70/gx10-1/refit_by_cause.py --reason audio_end,closed
"""

from __future__ import annotations

import argparse
import math
import pathlib
import sqlite3
import statistics
import sys

# The task 32 tag fix going live; pacing.py records it as the point after which
# clause text and its audio correspond.
DEFAULT_SINCE = "2026-09-11T19:59:58Z"
DEFAULT_STORE = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"

# The live constants, for the side-by-side. pacing.py:304, :379, :394, :401.
LIVE = ("2026-09-11 fit (live)", 697.80, 60.146, -913.9, 833, 840.0)

ROWS_SQL = """
SELECT json_extract(c.value, '$.chars'),
       json_extract(c.value, '$.bytes'),
       json_extract(ledger.json, '$.reason'),
       json_extract(ledger.json, '$.sample_rate')
FROM ledger, json_each(json_extract(ledger.json, '$.clauses')) c
WHERE source = 'gateway'
  AND json_extract(ledger.json, '$.event') = 'tts_trace'
  AND ledger.ts >= ?
  AND json_extract(c.value, '$.index') = 0
  AND json_extract(c.value, '$.bytes') > 0
  AND json_extract(c.value, '$.chars') >= ?
  AND COALESCE(json_extract(c.value, '$.error'), '') = ''
"""


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--store", type=pathlib.Path, default=DEFAULT_STORE)
    p.add_argument("--since", default=DEFAULT_SINCE)
    p.add_argument("--min-chars", type=int, default=1)
    p.add_argument(
        "--reason",
        default="audio_end",
        help="comma-separated trace reasons to KEEP (default: audio_end). "
        "'all' keeps every reason and reproduces the contaminated fit.",
    )
    p.add_argument("--target-chars", type=int, default=24)
    return p.parse_args(argv)


def load(args: argparse.Namespace) -> list[tuple[int, int, str, int]]:
    uri = f"file:{args.store}?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    try:
        con.execute("PRAGMA query_only = ON")
        return list(con.execute(ROWS_SQL, (args.since, args.min_chars)))
    finally:
        con.close()


def fit(rows: list[tuple[int, int, str, int]], label: str):
    """Ordinary least squares on (chars, audio_ms), p5 of the residuals."""
    pts = [(c, b * 1000.0 / (2.0 * sr)) for c, b, _r, sr in rows]
    n = len(pts)
    if n < 2:
        print(f"  {label:40} n={n} -- too few rows to fit")
        return None
    sx = sum(x for x, _ in pts)
    sy = sum(y for _, y in pts)
    sxx = sum(x * x for x, _ in pts)
    sxy = sum(x * y for x, y in pts)
    b = (n * sxy - sx * sy) / (n * sxx - sx * sx)
    a = (sy - b * sx) / n
    res = sorted(y - (a + b * x) for x, y in pts)
    k = (len(res) - 1) * 0.05
    lo = int(k)
    p5 = res[lo] + (res[min(lo + 1, len(res) - 1)] - res[lo]) * (k - lo)
    sd = statistics.pstdev(res)
    return label, a, b, p5, n, sd


def chars_for(a: float, b: float, p5: float, seconds: float) -> int:
    """pacing.py:591 -- the floor, inverted at the fit's p5 lower bound."""
    return max(0, math.ceil((seconds * 1000.0 - (a + p5)) / b))


def seconds_for(a: float, b: float, p5: float, target: int) -> float | None:
    for i in range(0, 600):
        s = i / 100.0
        if chars_for(a, b, p5, s) == target:
            return s
    return None


def report(f, target: int) -> None:
    label, a, b, p5, n, sd = f
    two = chars_for(a, b, p5, 2.0)
    s_t = seconds_for(a, b, p5, target)
    s_txt = f"{s_t:.2f} s" if s_t is not None else "unreachable"
    print(
        f"  {label:40} n={n:5d}  a={a:8.2f}  b={b:7.3f}  "
        f"p5={p5:9.1f}  sd={sd:7.1f}  | 2.0 s -> {two:3d} chars"
        f"  | {target} chars -> {s_txt}"
    )


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    rows = load(args)
    keep = None if args.reason == "all" else set(args.reason.split(","))

    print(f"store    file:{args.store}?mode=ro  (read-only; PRAGMA query_only)")
    print(f"filters  since={args.since}  min_chars={args.min_chars}  reason={args.reason}")
    print()
    print("  clause-0 rows by trace reason (the population the floor is sized from):")
    by: dict[str, list] = {}
    for r in rows:
        by.setdefault(r[2], []).append(r)
    for reason, rs in sorted(by.items(), key=lambda kv: -len(kv[1])):
        mean_audio = sum(b * 1000.0 / (2.0 * sr) for _c, b, _r, sr in rs) / len(rs)
        mean_chars = sum(c for c, *_ in rs) / len(rs)
        mark = " <- KEPT" if keep is None or reason in keep else ""
        print(
            f"    {reason:12} n={len(rs):5d}  mean audio {mean_audio/1000:5.2f} s"
            f"  mean chars {mean_chars:5.1f}{mark}"
        )
    print()

    selected = rows if keep is None else [r for r in rows if r[2] in keep]
    print("  THE FIT")
    f = fit(selected, f"reason={args.reason}")
    if f:
        report(f, args.target_chars)
    contaminated = fit(rows, "all reasons (contaminated -- see docstring)")
    if contaminated:
        report(contaminated, args.target_chars)
    lbl, a, b, p5, n, sd = LIVE
    print(
        f"  {lbl:40} n={n:5d}  a={a:8.2f}  b={b:7.3f}  p5={p5:9.1f}  sd={sd:7.1f}"
        f"  | 2.0 s -> {chars_for(a,b,p5,2.0):3d} chars"
        f"  | {args.target_chars} chars -> "
        f"{seconds_for(a,b,p5,args.target_chars):.2f} s"
    )
    print()
    print("  Nothing here writes to the store.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
