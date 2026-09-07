#!/usr/bin/env python3
"""bench/19/partB/cells.py -- the four cells, from the runs `speak_trace.py` took.

Task 19 Part B.2 asks for one table: "Report per cell: first chunk, real-time
factor of production, the arrival deficit at the Pi, and the difference between
the brain-side and Pi-side traces, which is the head link's share and should be
the same in every cell." B.3 asks for one more number on the remote arm: "the
gap between the engine's standalone first chunk on `gx10-2` (556 ms, task 17
Part C) and what the brain sees is the LAN hop's share".

This reads every `runs/<cell>/<n>/run.json` under `--runs-dir` and prints
exactly those, plus the per-run detail behind each cell so no median in the
first table is unaccounted for, plus a list of what is missing. It computes
nothing that is not in the run files and it never dials anything.

    uv run python bench/19/partB/cells.py
    uv run python bench/19/partB/cells.py --out bench/19/partB/cells.md

WHICH WAY ROUND THE REAL-TIME FACTOR IS. The brief's is **audio seconds
produced per wall second**, so 1.0 is real time and below 1.0 is the engine
falling behind the speaker -- the failure task 15 D.3.3 was trying to name.
Task 05, task 06 and task 17 C.2 report the reciprocal (wall per audio, 0.734
standalone on `gx10-2`); both columns are printed so neither reader has to
invert the other's.

THE HEAD LINK'S SHARE, and when it is empty. `brain - Pi` is the gateway's own
production wall for the reply minus the wall the Pi took to play it. It exists
only for a run the **Pi** spoke, i.e. one taken with `speak_trace.py --via
run`; a `--via tts` run is spoken to the driver's own socket on `gx10-1`, so
its Pi columns are empty by construction and say so rather than borrowing a
number from another reply.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import sys

HERE = pathlib.Path(__file__).resolve().parent
CELLS = ("local-idle", "local-busy", "remote-idle", "remote-busy")
GX10_2_STANDALONE_FIRST_CHUNK_MS = 556.2


def load(runs_dir: pathlib.Path) -> dict[str, list[dict]]:
    """`{cell: [run.json, ...]}`, in run order, for every cell that has any."""
    out: dict[str, list[dict]] = {}
    if not runs_dir.exists():
        return out
    for cell_dir in sorted(runs_dir.iterdir()):
        if not cell_dir.is_dir():
            continue
        records = []
        for run_dir in sorted(cell_dir.iterdir(), key=lambda p: _order(p.name)):
            path = run_dir / "run.json"
            if not path.is_file():
                continue
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                print(f"# skipped {path}: {exc}", file=sys.stderr)
                continue
            record["_path"] = str(path)
            records.append(record)
        if records:
            out[cell_dir.name] = records
    return out


def _order(name: str) -> tuple[int, str]:
    return (0, f"{int(name):09d}") if name.isdigit() else (1, name)


def values(records: list[dict], key: str) -> list[float]:
    out = []
    for record in records:
        value = (record.get("summary") or {}).get(key)
        if isinstance(value, int | float):
            out.append(float(value))
    return out


def med(numbers: list[float]) -> float | None:
    return None if not numbers else round(statistics.median(numbers), 3)


def spread(numbers: list[float]) -> str:
    if not numbers:
        return "—"
    if len(numbers) == 1:
        return f"{numbers[0]:.0f}"
    return f"{min(numbers):.0f}–{max(numbers):.0f}"


def num(value, digits: int = 3) -> str:
    if value is None:
        return "—"
    if isinstance(value, int | float):
        return f"{value:.{digits}f}".rstrip("0").rstrip(".") if digits else f"{value:.0f}"
    return str(value)


def table(headers: list[str], rows: list[list[str]]) -> str:
    line = "| " + " | ".join(headers) + " |"
    rule = "|" + "|".join("---" for _ in headers) + "|"
    body = ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join([line, rule, *body])


def cell_row(cell: str, records: list[dict]) -> list[str]:
    first = values(records, "first_chunk_engine_ms")
    rtf = values(records, "produce_audio_s_per_wall_s")
    inverse = values(records, "produce_wall_s_per_audio_s")
    behind = values(records, "pi_behind_pct_of_wall")
    slow = values(records, "pi_slow_pct")
    gap = values(records, "pi_max_gap_ms")
    delta = values(records, "brain_minus_pi_s")
    return [
        f"`{cell}`",
        str(len(records)),
        f"{num(med(first), 0)} ({spread(first)})" if first else "—",
        num(med(rtf)),
        num(med(inverse)),
        num(med(behind), 1),
        num(med(slow), 1),
        num(med(gap), 0),
        num(med(delta)),
    ]


def hop_row(cell: str, records: list[dict]) -> list[str] | None:
    hops = values(records, "lan_hop_ms")
    if not hops:
        return None
    first = values(records, "first_chunk_engine_ms")
    return [
        f"`{cell}`",
        str(len(hops)),
        f"{num(med(first), 0)} ({spread(first)})",
        f"{GX10_2_STANDALONE_FIRST_CHUNK_MS:.1f}",
        f"{num(med(hops), 0)} ({spread(hops)})",
    ]


def run_row(cell: str, record: dict) -> list[str]:
    s = record.get("summary") or {}
    arm = record.get("arm") or {}
    flags = []
    if record.get("via") == "run":
        flags.append("run-borne")
    if not record.get("fixed_text", True):
        flags.append("text not fixed")
    if record.get("trace") is None:
        flags.append("NO TRACE ROW")
    if record.get("arm_matches_cell") is False:
        flags.append(f"arm={arm.get('arm')}")
    if (record.get("driver") or {}).get("error"):
        flags.append(str(record["driver"]["error"]))
    return [
        f"`{cell}`",
        str(record.get("run")),
        record.get("started_ts", "—"),
        num(s.get("first_chunk_engine_ms"), 0),
        num(s.get("audio_seconds"), 2),
        num(s.get("produce_wall_s"), 2),
        num(s.get("produce_audio_s_per_wall_s")),
        num(s.get("chunks"), 0),
        num(s.get("send_lag_ms_p50")),
        num(s.get("send_lag_ms_max")),
        num(s.get("pi_behind_pct_of_wall"), 1),
        ", ".join(flags) or "",
    ]


def render(by_cell: dict[str, list[dict]], runs_dir: pathlib.Path) -> str:
    out: list[str] = []
    out.append("# Task 19 Part B: the four cells")
    out.append("")
    out.append(f"Source: `{runs_dir}` (one directory per cell, one per run).")
    out.append("`RTF` is audio seconds produced per wall second: **above 1.0 is faster")
    out.append("than real time**. The next column is the reciprocal, the sense task 05,")
    out.append("06 and 17 report (`gx10-2` standalone: 0.734).")
    out.append("")
    out.append(
        table(
            [
                "cell",
                "runs",
                "**first chunk** ms (engine→brain), p50 (min–max)",
                "**RTF** audio s / wall s",
                "wall s / audio s",
                "**Pi behind** % of reply wall",
                "Pi slow % of chunks",
                "Pi max_gap ms",
                "**brain − Pi** s",
            ],
            [cell_row(cell, by_cell[cell]) for cell in CELLS if cell in by_cell]
            + [cell_row(cell, by_cell[cell]) for cell in sorted(by_cell) if cell not in CELLS],
        )
    )
    out.append("")

    hops = [row for row in (hop_row(c, by_cell[c]) for c in sorted(by_cell)) if row]
    out.append("## The LAN hop's share (Part B.3)")
    out.append("")
    if hops:
        out.append(
            table(
                [
                    "cell",
                    "runs",
                    "brain-seen first chunk ms",
                    "`gx10-2` standalone ms (task 17 C.2)",
                    "**hop's share** ms",
                ],
                hops,
            )
        )
    else:
        out.append("No run on the remote arm yet, so the hop's share has nothing to subtract.")
    out.append("")

    out.append("## Every run behind those medians")
    out.append("")
    rows = [run_row(cell, record) for cell in sorted(by_cell) for record in by_cell[cell]]
    out.append(
        table(
            [
                "cell",
                "run",
                "started",
                "first chunk ms",
                "audio s",
                "produce s",
                "RTF",
                "chunks",
                "send lag p50 ms",
                "send lag max ms",
                "Pi behind %",
                "notes",
            ],
            rows,
        )
    )
    out.append("")

    out.append("## What is missing")
    out.append("")
    missing = [cell for cell in CELLS if cell not in by_cell]
    if missing:
        out.append(f"- cells with no run at all: {', '.join('`' + c + '`' for c in missing)}")
    for cell, records in sorted(by_cell.items()):
        no_trace = [r["run"] for r in records if r.get("trace") is None]
        if no_trace:
            out.append(
                f"- `{cell}`: runs {no_trace} have no `tts_trace` row "
                "(the brain was not running with `BRAIN_TTS_TRACE=1`)"
            )
        no_pi = [r["run"] for r in records if not r.get("pi_row")]
        if no_pi:
            out.append(
                f"- `{cell}`: runs {no_pi} have no Pi `ws-speak summary` row, so their "
                "arrival deficit and the head link's share are empty. A `--via tts` run "
                "is spoken to the driver's socket on this box and never reaches the Pi; "
                "only `--via run` puts the Pi on the far end."
            )
    if not missing and all(
        r.get("trace") and r.get("pi_row") for rs in by_cell.values() for r in rs
    ):
        out.append("- nothing: every cell has runs, a trace row and a Pi row.")
    out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs-dir", default=str(HERE / "runs"))
    parser.add_argument("--out", help="write the markdown here as well as to stdout")
    args = parser.parse_args(argv)
    runs_dir = pathlib.Path(args.runs_dir).expanduser()
    by_cell = load(runs_dir)
    text = render(by_cell, runs_dir)
    print(text)
    if args.out:
        pathlib.Path(args.out).expanduser().write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
