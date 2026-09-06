#!/usr/bin/env python3
"""Print the per-turn chain out of the store's `turn_marks` ledger rows.

Task 10 Part A.2. The gateway writes one `ledger` row per turn, `source =
'gateway'`, `json.event = 'turn_marks'` (`brain/src/brain/gateway_voice/
marks.py`); this reads them back. Parts C.3 and D are measured with it.

    python3 bench/10/turn_chain.py                     # the deployed store
    python3 bench/10/turn_chain.py ~/some/hexapod.db   # any store file
    python3 bench/10/turn_chain.py --since 2026-09-07 --session reachy
    python3 bench/10/turn_chain.py --limit 20 --csv rows.csv

stdlib only, and read-only (the file is opened `mode=ro` so this can run
against the live brain's database while the brain owns it for writing).

What the columns are, and what they are not:

* `eos` is end of speech. It is the VAD's own `speech_end` less the silence it
  had to hear first when VAD was running (`anchor = speech_end`), and the
  endpointer's commit -- end of speech PLUS the ~0.35 s hold -- when it was
  not (`anchor = commit`). A run with mixed anchors is not one population;
  the summary counts them separately and says so.
* `tts_req` is the first clause handed to the TTS engine, which is task 09's
  "first TTS request" column.
* `audio` is the first PCM frame **sent** to the Pi, not played by it. The Pi
  adds its own buffer; its journal has the playback side.
* `pcm_s` is seconds of audio sent at the engine's rate (24 kHz).
"""

from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sqlite3
import sys

DEFAULT_STORE = "~/.local/share/hexapod/hexapod.db"

#: The one query. `json` is the ledger's payload column, so every field is a
#: `json_extract` and no schema change was needed to record any of this.
SQL = """
select ts,
       json_extract(json,'$.anchor_ts')                        as eos_ts,
       json_extract(json,'$.anchor')                           as anchor,
       json_extract(json,'$.session_id')                       as session_id,
       json_extract(json,'$.run_id')                           as run_id,
       json_extract(json,'$.reason')                           as reason,
       json_extract(json,'$.drive')                            as drive,
       json_extract(json,'$.driven')                           as driven,
       json_extract(json,'$.socket_id')                        as socket_id,
       json_extract(json,'$.transcript_chars')                 as chars,
       json_extract(json,'$.chain.eos_to_final_ms')            as to_final,
       json_extract(json,'$.chain.final_to_send_ms')           as to_send,
       json_extract(json,'$.chain.send_to_first_delta_ms')     as to_ttft,
       json_extract(json,'$.chain.eos_to_first_clause_ms')     as to_tts_req,
       json_extract(json,'$.chain.eos_to_first_audio_ms')      as to_audio,
       json_extract(json,'$.chain.audio_ms')                   as audio_ms,
       json_extract(json,'$.pcm_seconds')                      as pcm_s
  from ledger
 where source = 'gateway'
   and json_extract(json,'$.event') = 'turn_marks'
   {filters}
 order by id asc
"""

COLUMNS = (
    ("eos_ts", "end of speech", 24, "s"),
    ("anchor", "anchor", 10, "s"),
    ("run_id", "run", 14, "s"),
    ("role", "role", 7, "s"),
    ("reason", "reason", 10, "s"),
    ("chars", "chars", 6, "d"),
    ("to_final", "eos>final", 10, "ms"),
    ("to_send", "final>send", 11, "ms"),
    ("to_ttft", "send>delta", 11, "ms"),
    ("to_tts_req", "eos>tts req", 12, "ms"),
    ("to_audio", "eos>audio", 10, "ms"),
    ("audio_ms", "audio", 8, "ms"),
    ("pcm_s", "pcm s", 7, "f"),
)

#: The three the brief compares against task 09's 2.07 s and 5.03 s.
SUMMARY = (
    ("eos -> final", "to_final"),
    ("eos -> first TTS request", "to_tts_req"),
    ("eos -> first audio sent", "to_audio"),
    ("first audio -> last audio", "audio_ms"),
)


def percentile(values: list[float], p: float) -> float:
    """Nearest-rank, the same rule `bench/09` reported its percentiles with."""
    if not values:
        return float("nan")
    ordered = sorted(values)
    rank = max(1, min(len(ordered), int(round(p / 100.0 * len(ordered) + 0.5))))
    return ordered[rank - 1]


def load(path: pathlib.Path, args: argparse.Namespace) -> list[dict]:
    filters, params = "", []
    if args.session:
        filters += " and json_extract(json,'$.session_id') = ?"
        params.append(args.session)
    if args.since:
        filters += " and ts >= ?"
        params.append(args.since)
    if args.run:
        filters += " and json_extract(json,'$.run_id') = ?"
        params.append(args.run)
    if args.runs:
        # Parts C.3 and D: the run ids of one `mic_feed.py` pass, so the table
        # is exactly those ten turns and nothing the box did around them.
        wanted = [
            line.strip()
            for line in pathlib.Path(args.runs).expanduser().read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")
        ]
        if not wanted:
            print(f"{args.runs}: no run ids", file=sys.stderr)
            return []
        filters += " and json_extract(json,'$.run_id') in (%s)" % ",".join("?" * len(wanted))
        params.extend(wanted)
    if args.role != "any":
        filters += " and coalesce(json_extract(json,'$.driven'), 0) = ?"
        params.append(1 if args.role == "driven" else 0)
    if args.spoken_only:
        filters += " and json_extract(json,'$.chain.eos_to_first_audio_ms') is not null"
    if args.turns_only:
        filters += " and json_extract(json,'$.run_id') is not null"
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(row) for row in conn.execute(SQL.format(filters=filters), params)]
    finally:
        conn.close()
    for row in rows:
        # Contract v1.1 put two rows on one turn: the socket that carried the
        # microphone and the socket that spoke. `role` says which is which.
        row["role"] = (
            "driven" if row.get("driven") else ("drive" if row.get("drive") else "mic")
        )
    if args.limit:
        rows = rows[-args.limit :]
    return rows


def cell(row: dict, key: str, kind: str) -> str:
    value = row.get(key)
    if value is None:
        return "-"
    if kind == "ms":
        return f"{value / 1000.0:.3f}"
    if kind == "f":
        return f"{value:.2f}"
    if kind == "d":
        return str(int(value))
    return str(value)


def render(rows: list[dict]) -> None:
    header = "  ".join(f"{title:>{width}}" for _, title, width, _ in COLUMNS)
    print(header)
    print("  ".join("-" * width for _, _, width, _ in COLUMNS))
    for row in rows:
        print("  ".join(f"{cell(row, k, kind):>{w}}" for k, _, w, kind in COLUMNS))
    print()
    print(f"{len(rows)} turn(s). Times in seconds; '-' is a mark the turn never reached.")
    anchors = sorted({row["anchor"] for row in rows if row["anchor"]})
    if anchors:
        print(f"anchor(s): {', '.join(anchors)}", end="")
        print(
            "  (commit is end of speech PLUS the VAD hold, ~0.35 s in service)"
            if "commit" in anchors
            else ""
        )
    print()
    print(f"{'span':<28}{'n':>4}{'p50':>10}{'p95':>10}{'min':>10}{'max':>10}")
    for label, key in SUMMARY:
        values = [float(row[key]) for row in rows if row.get(key) is not None]
        if not values:
            print(f"{label:<28}{0:>4}{'-':>10}{'-':>10}{'-':>10}{'-':>10}")
            continue
        print(
            f"{label:<28}{len(values):>4}"
            f"{percentile(values, 50) / 1000.0:>10.3f}"
            f"{percentile(values, 95) / 1000.0:>10.3f}"
            f"{min(values) / 1000.0:>10.3f}"
            f"{max(values) / 1000.0:>10.3f}"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("store", nargs="?", default=DEFAULT_STORE, help=f"default {DEFAULT_STORE}")
    parser.add_argument("--session", help="only this session_id")
    parser.add_argument("--run", help="only this run_id")
    parser.add_argument("--runs", metavar="FILE",
                        help="only the run ids listed in this file, one per line "
                             "(bench/10/mic_feed.py writes run_ids.txt)")
    parser.add_argument("--role", choices=("any", "drive", "driven"), default="any",
                        help="'driven' keeps only the Pi's per-reply speech rows; "
                             "'drive' keeps everything else (default: any)")
    parser.add_argument("--since", help="only rows with ts >= this ISO prefix")
    parser.add_argument("--limit", type=int, default=0, help="the newest N rows")
    parser.add_argument(
        "--spoken-only",
        action="store_true",
        help="only turns that reached first audio",
    )
    parser.add_argument(
        "--turns-only",
        action="store_true",
        help="only rows with a run id (drops the Pi's per-reply TTS-socket rows)",
    )
    parser.add_argument("--json", action="store_true", help="dump the rows as JSON instead")
    parser.add_argument("--csv", help="also write the rows to this CSV file")
    args = parser.parse_args(argv)

    path = pathlib.Path(args.store).expanduser()
    if not path.exists():
        print(f"no store at {path}", file=sys.stderr)
        return 2
    rows = load(path, args)
    if args.csv and rows:
        with open(args.csv, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    if args.json:
        print(json.dumps(rows, indent=2))
        return 0
    if not rows:
        print("no turn_marks rows matched", file=sys.stderr)
        return 1
    render(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
