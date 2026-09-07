#!/usr/bin/env python3
"""Back-fill the Pi's `ws-speak summary` row into runs written by speak_trace.py.

The driver bug (found 2026-09-07, task 19 Part B.1): `speak_trace.py` reads the
Pi's journal as soon as the reply's `audio.end` and the ledger rows have landed,
but the Pi writes its `ws-speak summary` line only when *playback* drains, which
on a 37 s reply is ~30 s later. The window it asked for was right; the moment it
asked was too early, so every `--via run` run came back `rows: []`.

This re-reads the same journal, read-only and masked, through the same
`bench/10/pi_summary.py` call, for a window that covers all the runs, and
patches `pi`/`pi_row`/`summary` in each `run.json` using the same run_id match
the driver uses. It never touches the Pi beyond one `journalctl` over SSH.

Usage: uv run python bench/19/partB/pi_backfill.py --since ISO --until ISO CELL...
"""
from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "10"))

import pi_summary  # noqa: E402
import speak_trace  # noqa: E402


def iso_to_epoch(text: str) -> float:
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cells", nargs="+")
    ap.add_argument("--since", required=True)
    ap.add_argument("--until", required=True)
    ap.add_argument("--ssh", default=speak_trace.DEFAULT_SSH)
    ap.add_argument("--unit", default="reachy-mini-daemon.service")
    ap.add_argument("--runs-dir", default=str(HERE / "runs"))
    args = ap.parse_args()

    text, command = pi_summary.fetch_journal(
        args.ssh, args.unit, iso_to_epoch(args.since), iso_to_epoch(args.until), []
    )
    rows = pi_summary.parse_journal(text)
    print(f"{command}\n{len(rows)} ws-speak summary row(s) in the window")
    by_id = {r["run_id"]: r for r in rows}

    for cell in args.cells:
        for run_dir in sorted(pathlib.Path(args.runs_dir, cell).iterdir()):
            path = run_dir / "run.json"
            if not path.exists():
                continue
            record = json.loads(path.read_text())
            run_id = (record.get("trace") or {}).get("run_id") or (
                (record.get("turn") or {}).get("run_id")
            )
            row = by_id.get(run_id)
            state = "no row" if row is None else "matched"
            if row is not None and record.get("pi_row") is None:
                record["pi"]["rows"] = rows
                record["pi"]["note"] = (
                    "back-filled by pi_backfill.py: the driver read the journal "
                    "before the Pi's playback drained"
                )
                record["pi"]["backfilled"] = True
                record["pi"]["command"] = command
                record["pi_row"] = row
                record["summary"] = speak_trace.summarise(record)
                path.write_text(json.dumps(record, indent=1) + "\n")
                state = "matched, patched"
            print(f"  {cell}/{run_dir.name}  via={record.get('via')}  {run_id}  {state}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
