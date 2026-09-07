#!/usr/bin/env python3
"""Task 21 B.8: each B.2 re-run's turn row beside its `tts_trace`/`turn_marks`.

Read-only (`mode=ro`). One block per run: the `turns` row's three marked
columns, the gateway's own `turn_marks` (`pcm_bytes`, `pcm_seconds`, the reason
the reply ended) and `tts_trace` (`clauses`, `bytes`, `audio_seconds`), and the
arithmetic ruling 4 asks for -- `spoken_ms` against `pcm_bytes * 1000 // (rate * 2)`.

    uv run python bench/21/partB/89-rows.py --session t21b8 --since 2026-09-07T20:16:00Z
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sqlite3

STORE = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", default="t21b8")
    ap.add_argument("--since", required=True)
    ap.add_argument("--until", default="2100-01-01T00:00:00Z")
    args = ap.parse_args()
    since, until = args.since.replace("Z", ""), args.until.replace("Z", "")

    con = sqlite3.connect(f"file:{STORE}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    turns = [dict(r) for r in con.execute(
        "select id, ts, role, run_id, speech_outcome, spoken_ms, chunks, text "
        "from turns where session_id=? and ts>=? and ts<? and role='assistant' "
        "order by id", (args.session, since, until))]
    marks: dict[str, dict] = {}
    trace: dict[str, dict] = {}
    for ts, j in con.execute(
            "select ts, json from ledger where source='gateway' and ts>=? and ts<? "
            "order by id", (since, until)):
        d = json.loads(j)
        if d.get("session_id") != args.session:
            continue
        if d.get("event") == "turn_marks" and d.get("driven"):
            marks[str(d.get("run_id"))] = {"ts": ts, **d}
        elif d.get("event") == "tts_trace":
            trace[str(d.get("run_id"))] = {"ts": ts, **d}
    con.close()

    print("# task 21 B.8: the marked rows and their gateway rows")
    print(f"# store {STORE} (mode=ro), session {args.session}, "
          f"{args.since} .. {args.until}")
    print()
    print("| turn | run | speech_outcome | spoken_ms | chunks | turn_marks reason | "
          "pcm_bytes | pcm_seconds | tts_trace clauses | pcm_bytes*1000//(rate*2) |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for t in turns:
        m = marks.get(str(t["run_id"]), {})
        x = trace.get(str(t["run_id"]), {})
        rate = int(m.get("sample_rate") or 24000)
        pcm = m.get("pcm_bytes")
        derived = None if pcm is None else int(pcm) * 1000 // (rate * 2)
        clauses = ((x.get("totals") or {}).get("clauses")) if x else None
        print("| %s | `%s` | **%s** | %s | %s | %s | %s | %s | %s | %s |" % (
            t["id"], t["run_id"], t["speech_outcome"] or "NULL",
            "NULL" if t["spoken_ms"] is None else t["spoken_ms"],
            "NULL" if t["chunks"] is None else t["chunks"],
            m.get("reason", "-"), "-" if pcm is None else pcm,
            m.get("pcm_seconds", "-"), "-" if clauses is None else clauses,
            "-" if derived is None else derived))
    print()
    for t in turns:
        run = str(t["run_id"])
        print(f"===== turn {t['id']}  run {run}  ts {t['ts']} =====")
        print("turns row  : " + json.dumps(
            {k: t[k] for k in ("id", "ts", "run_id", "speech_outcome", "spoken_ms",
                               "chunks")}, sort_keys=True))
        print("text       : " + (t["text"] or "")[:160].replace("\n", " ") + "...")
        m, x = marks.get(run), trace.get(run)
        if m:
            print("turn_marks : " + json.dumps(
                {k: m.get(k) for k in ("ts", "socket_id", "reason", "driven",
                                       "pcm_bytes", "pcm_seconds", "sample_rate")},
                sort_keys=True))
            print("  marks_ms : " + json.dumps(m.get("marks_ms"), sort_keys=True))
        else:
            print("turn_marks : none for this run")
        if x:
            print("tts_trace  : " + json.dumps(
                {"ts": x.get("ts"), "socket_id": x.get("socket_id"),
                 "reason": x.get("reason"), "totals": x.get("totals")},
                sort_keys=True))
        else:
            print("tts_trace  : none for this run")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
