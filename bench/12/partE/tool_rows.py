#!/usr/bin/env python3
"""bench/12/partE/tool_rows.py -- what the tool loop did, per turn of an arm.

`bench/11/partF/arm_summary.py` prints the latency table and slice 2's recall
and gate columns; `bench/11/addendum/pacing_rows.py` prints the hold's columns.
Neither knows about slice 3. This is the third of those three, and it is the
one task 12 Part E asks for: per run, the `tool_calls` rows (name, an
arguments summary, milliseconds, error) and the `tool_loop` ledger row
(`tools_offered`, `iterations`, `calls`, `ms`, `cap_hit`, `final_no_tools`).

    python3 bench/12/partE/tool_rows.py <arm-dir> [--label ...] [--args-chars 90]

`tool_calls` is a table of its own (`docs/contracts/store.md`), written by
`engine._record_tool_call` after each call; the `tool_loop` row is written once
per turn that was offered tools, by `engine._record_tool_loop`, so a turn that
made no call still has one and "the registry was live and the model used
nothing" is a row rather than an absence.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sqlite3


def summarise(blob: str | None, limit: int) -> str:
    if blob is None:
        return "-"
    try:
        value = json.loads(blob)
    except Exception:  # noqa: BLE001
        value = blob
    if isinstance(value, dict):
        text = ", ".join(f"{k}={json.dumps(v)[:60]}" for k, v in value.items())
    elif isinstance(value, str):
        text = value
    else:
        text = json.dumps(value)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("arm_dir")
    ap.add_argument("--label", default="")
    ap.add_argument("--args-chars", type=int, default=90)
    ap.add_argument("--result-chars", type=int, default=160)
    a = ap.parse_args()
    d = pathlib.Path(a.arm_dir)
    run_ids = [r.strip() for r in (d / "run_ids.txt").read_text().splitlines() if r.strip()]
    db = sqlite3.connect(f"file:{d / 'store-snapshot.sqlite'}?mode=ro", uri=True)

    loops: dict[str, dict] = {}
    for (blob,) in db.execute("select json from ledger where source='gateway' order by id"):
        try:
            rec = json.loads(blob)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(rec, dict) and rec.get("event") == "tool_loop":
            loops[rec.get("run_id")] = rec

    calls: dict[str, list[tuple]] = {}
    for row in db.execute(
        "select run_id, ts, name, arguments, result, ms, error from tool_calls order by id"
    ):
        calls.setdefault(row[0], []).append(row)

    print(f"# tool_rows.py {a.label} -- {d}")
    print(f"{len(run_ids)} run(s); {sum(len(v) for v in calls.values())} tool_calls row(s) "
          f"in the snapshot; {len(loops)} tool_loop ledger row(s)\n")

    print("## the tool_loop row, per turn")
    print("| # | run | tools offered | iterations | calls | loop ms | cap_hit | final_no_tools |")
    print("|---|---|---|---|---|---|---|---|")
    for index, run_id in enumerate(run_ids, start=1):
        row = loops.get(run_id)
        if row is None:
            print(f"| {index} | `{run_id}` | (no tool_loop row) | - | - | - | - | - |")
            continue
        print(f"| {index} | `{run_id}` | {row.get('tools_offered')} | {row.get('iterations')} "
              f"| {row.get('calls')} | {row.get('ms')} | {row.get('cap_hit')} "
              f"| {row.get('final_no_tools')} |")

    print("\n## the tool_calls rows, per turn")
    print("| # | run | call | tool | arguments | ms | error | result |")
    print("|---|---|---|---|---|---|---|---|")
    any_call = False
    for index, run_id in enumerate(run_ids, start=1):
        rows = calls.get(run_id) or []
        if not rows:
            print(f"| {index} | `{run_id}` | - | **none** | - | - | - | - |")
            continue
        for n, (_, ts, name, args, result, ms, error) in enumerate(rows, start=1):
            any_call = True
            print(f"| {index} | `{run_id}` | {n} | `{name}` | {summarise(args, a.args_chars)} "
                  f"| {ms} | {error or '-'} | {summarise(result, a.result_chars)} |")
    if not any_call:
        print("\n(no tool was called on any turn of this arm)")

    print("\n## every tool_calls row in the snapshot, run ids and all")
    for row in db.execute(
        "select id, ts, run_id, name, ms, error from tool_calls order by id"
    ):
        print(f"  {row[0]:>4}  {row[1]}  {row[2]}  {row[3]:<16} {row[4]!s:>7} ms  "
              f"error={row[5] or '-'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
