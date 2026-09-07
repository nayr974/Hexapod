#!/usr/bin/env python3
"""Task 21 B.1: WHICH turn each reply's audio outcome landed on.

`SpeechOutcomeRecorder` keys everything -- `_started`, `_chunks`, and the row it
writes -- on `getattr(observer, "run_id")`. `driven.RunObserver.run_id` is the
observer's CURRENT run, set in `_begin` when the next turn is acked; it is not
the run whose audio is ending. `driven.py:328-337` documents the overlap it
comes from in its own words: "reply *n*'s socket is still draining its audio
when run *n+1* is acked."

This lays the two clocks side by side, read-only: when each reply's audio ended
(the driven `turn_marks` row's own `_ts`, written by `_finish_turn` at
`audio.end`) against when the NEXT run was first seen in `runs`.

    uv run python bench/21/partB/11-attribution.py --since 2026-09-07T14:47:00Z
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sqlite3
from datetime import datetime

STORE = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"


def t(s):
    return None if not s else datetime.fromisoformat(str(s).replace("Z", "+00:00"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True)
    ap.add_argument("--until", default="2100-01-01T00:00:00Z")
    ap.add_argument("--session", default="reachy")
    args = ap.parse_args()
    since, until = args.since.replace("Z", ""), args.until.replace("Z", "")

    con = sqlite3.connect(f"file:{STORE}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    turns = [dict(r) for r in con.execute(
        "select id, ts, role, run_id, speech_outcome, spoken_ms, chunks from turns "
        "where session_id=? and ts>=? and ts<? order by id",
        (args.session, since, until))]
    ack = {}
    for r in con.execute(
            "select run_id, min(ts) first_ts from runs where session_id=? and ts>=? "
            "and ts<? group by run_id", (args.session, since, until)):
        ack[r["run_id"]] = r["first_ts"]
    audio_end, clauses = {}, {}
    for ts, j in con.execute(
            "select ts, json from ledger where source='gateway' and ts>=? and ts<? "
            "order by id", (since, until)):
        d = json.loads(j)
        if d.get("event") == "turn_marks" and d.get("driven") and d.get("run_id"):
            audio_end[d["run_id"]] = ts
        elif d.get("event") == "tts_trace" and d.get("run_id"):
            clauses[d["run_id"]] = (d.get("totals") or {}).get("clauses")
    con.close()

    assistants = [x for x in turns if x["role"] == "assistant"]
    order = [x["run_id"] for x in assistants]
    print("# task 21 B.1: which turn each reply's outcome landed on")
    print(f"# store {STORE} (mode=ro), session {args.session}, "
          f"{args.since} .. {args.until}")
    print()
    print("| # | run | assistant turn | its outcome | its spoken_ms | its chunks | "
          "gateway clauses | audio.end (driven turn_marks) | next run acked | "
          "audio.end AFTER the next ack? |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    late = 0
    for i, a in enumerate(assistants, 1):
        run = a["run_id"]
        nxt = order[i] if i < len(order) else None
        ae, na = t(audio_end.get(run)), t(ack.get(nxt))
        after = None if (ae is None or na is None) else ae > na
        late += 1 if after else 0
        print("| %d | `%s` | %d | %s | %s | %s | %s | %s | %s | %s |" % (
            i, run, a["id"], a["speech_outcome"] or "NULL",
            a["spoken_ms"] if a["spoken_ms"] is not None else "NULL",
            a["chunks"] if a["chunks"] is not None else "NULL",
            clauses.get(run, "-"),
            str(audio_end.get(run))[11:23] if run in audio_end else "-",
            str(ack.get(nxt))[11:23] if nxt in ack else "-",
            "-" if after is None else ("**YES**" if after else "no")))
    print()
    print("- replies whose audio ended AFTER the next run was acked: **%d of %d**"
          % (late, len(assistants)))
    print("- assistant turns with a NULL `speech_outcome`: **%d**" % sum(
        1 for a in assistants if a["speech_outcome"] is None))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
