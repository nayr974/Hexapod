#!/usr/bin/env python3
"""TASK 79 -- how often did the `silent` lie stand, and for how long.

TWO PROVENANCES, LABELLED, NEVER BLENDED.

  EXACT         the `speech_outcome_set` stamp rows (task 75 Part B.2). Every
                write to `turns.speech_outcome` is one row, so a reply the
                column called `silent` and then `spoken` is two rows in order.
                They exist only from the restart that carried task 75 B.

  RECONSTRUCTED for the history before that. `store.set_speech_outcome` is a
                bare UPDATE and `turns` has no `updated_at`, so the column
                cannot say when or how often it was written. The terminal is
                taken from `runs` (the state transition) and the audio from
                `tts_trace`, which carries `t0_ts` and per-chunk offsets.

WHAT THE OLD GUARD DID, and therefore what is being counted. `driven.py`'s
terminal branch fired `RECORDER.note_run_end` when `self.audio_open` was False.
`audio_open` is the SESSION's flag, set at the speaking socket's `audio.start`
and cleared at its `audio.end`, so it was False at a run's terminal exactly
when no audio was flowing on that session at that instant. For a driven reply
that is "the reply's own first PCM had not gone out yet" -- and the write it
produced was `'silent'` for a `final` terminal.

READ-ONLY. The live store is opened `mode=ro` and nothing is copied off it.
"""

from __future__ import annotations

import json
import sqlite3
import statistics
import sys
from datetime import UTC, datetime

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
#: Ryan's session. The bench harnesses speak on their own sessions and are
#: counted separately, never pooled (CLAUDE.md, the grouping rule).
LIVE_SESSION = "reachy"


def iso(ts: str) -> datetime:
    return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).astimezone(UTC)


def q(conn, sql, args=()):
    return conn.execute(sql, args).fetchall()


def main() -> int:
    conn = sqlite3.connect(DB, uri=True)
    conn.row_factory = sqlite3.Row
    out = {}

    # ---------------------------------------------------------------- EXACT
    # The stamp rows. `ledger.ts` is the COLUMN, not a key in the json, and
    # these rows are not double-encoded (only `model_gateway`'s are).
    stamps = q(conn, """
        SELECT ts,
               json_extract(json,'$.turn_id')  AS turn_id,
               json_extract(json,'$.run_id')   AS run_id,
               json_extract(json,'$.outcome')  AS outcome,
               json_extract(json,'$.why')      AS why,
               json_extract(json,'$.terminal') AS terminal
          FROM ledger
         WHERE source='gateway'
           AND json_extract(json,'$.event')='speech_outcome_set'
         ORDER BY id
    """)
    by_turn: dict[int, list[sqlite3.Row]] = {}
    for row in stamps:
        by_turn.setdefault(int(row["turn_id"]), []).append(row)
    exact_lies = []
    for turn_id, rows in by_turn.items():
        for first, second in zip(rows, rows[1:], strict=False):
            if first["outcome"] == "silent" and first["terminal"]:
                exact_lies.append({
                    "turn_id": turn_id,
                    "run_id": first["run_id"],
                    "held_s": round((iso(second["ts"]) - iso(first["ts"])).total_seconds(), 3),
                    "then": second["outcome"],
                })
    out["exact"] = {
        "stamp_rows": len(stamps),
        "window": [stamps[0]["ts"], stamps[-1]["ts"]] if stamps else None,
        "replies_stamped": len(by_turn),
        "terminal_writes": sum(1 for r in stamps if r["terminal"]),
        "lies": exact_lies,
    }

    # -------------------------------------------------------- RECONSTRUCTED
    # Every driven reply that has a TTS trace: the terminal from `runs`, the
    # first PCM and the last sent frame from the trace's own clock.
    terminals: dict[str, tuple[str, str]] = {}
    for row in q(conn, """
        SELECT run_id, state, min(ts) AS ts FROM runs
         WHERE state IN ('FINAL','ABORTED','ERROR','SILENT')
         GROUP BY run_id
    """):
        terminals[row["run_id"]] = (row["ts"], row["state"])

    outcomes = {r["run_id"]: (r["speech_outcome"], r["id"], r["session_id"])
                for r in q(conn, """
        SELECT run_id, id, session_id, speech_outcome FROM turns
         WHERE role='assistant' AND run_id IS NOT NULL
    """)}

    traces = q(conn, """
        SELECT ts, json FROM ledger
         WHERE source='gateway' AND json LIKE '%"tts_trace"%'
         ORDER BY id
    """)
    rows = []
    for tr in traces:
        d = json.loads(tr["json"])
        if d.get("event") != "tts_trace" or not d.get("driven"):
            continue
        run_id = d.get("run_id")
        totals = d.get("totals") or {}
        first_ms = totals.get("t_first_chunk_ms")
        last_ms = totals.get("t_last_sent_ms")
        t0 = d.get("t0_ts")
        if not run_id or not t0 or run_id not in terminals:
            continue
        terminal_ts, terminal_state = terminals[run_id]
        t0d = iso(t0)
        terminal = iso(terminal_ts)
        first_pcm = None if first_ms is None else t0d.timestamp() + first_ms / 1000.0
        last_sent = None if last_ms is None else t0d.timestamp() + last_ms / 1000.0
        outcome, turn_id, turn_session = outcomes.get(run_id, (None, None, None))
        rows.append({
            "run_id": run_id,
            "session_id": d.get("session_id") or turn_session,
            "reason": d.get("reason"),
            "terminal_state": terminal_state,
            "terminal_ts": terminal_ts,
            "turn_id": turn_id,
            "outcome": outcome,
            # > 0: the terminal landed BEFORE the reply's first PCM, so
            # `audio_open` was False and the old guard wrote `'silent'`.
            "terminal_to_first_pcm_s": (None if first_pcm is None
                                        else round(first_pcm - terminal.timestamp(), 3)),
            "terminal_to_audio_end_s": (None if last_sent is None
                                        else round(last_sent - terminal.timestamp(), 3)),
            "chunks": (totals or {}).get("chunks"),
        })

    # **THE QUALIFIER GOES IN THE DATA, not in the prose.** `audio_open` is the
    # SESSION's flag, single-valued: reply *n* is still draining when run *n+1*
    # terminates (`driven.py:_begin`), and then *n+1*'s terminal found it True
    # and wrote NOTHING at all. So a terminal that falls inside ANOTHER
    # reply's audio on the same session is not a lie -- it is the NULL the old
    # code left. `audible` is that interval per session, from the traces
    # themselves.
    spans: dict[str, list[tuple[float, float, str]]] = {}
    for r in rows:
        if r["terminal_to_first_pcm_s"] is None or r["terminal_to_audio_end_s"] is None:
            continue
        base = iso(r["terminal_ts"]).timestamp()
        spans.setdefault(str(r["session_id"]), []).append((
            base + r["terminal_to_first_pcm_s"],
            base + r["terminal_to_audio_end_s"],
            r["run_id"],
        ))
    for r in rows:
        at = iso(r["terminal_ts"]).timestamp()
        r["audio_open_at_terminal_from_another_reply"] = any(
            start <= at <= end and run != r["run_id"]
            for start, end, run in spans.get(str(r["session_id"]), ())
        )

    live = [r for r in rows if r["session_id"] == LIVE_SESSION]
    bench = [r for r in rows if r["session_id"] != LIVE_SESSION]

    def summarise(population, label):
        # The lie stood on a reply whose terminal preceded its first PCM (or
        # which produced no PCM at all but was later spoken -- impossible, so
        # a reply with no chunks is not a lie, it is a `silent` that is true).
        lied = [r for r in population
                if r["terminal_to_first_pcm_s"] is not None
                and r["terminal_to_first_pcm_s"] > 0
                and not r["audio_open_at_terminal_from_another_reply"]]
        masked = [r for r in population
                  if r["terminal_to_first_pcm_s"] is not None
                  and r["terminal_to_first_pcm_s"] > 0
                  and r["audio_open_at_terminal_from_another_reply"]]
        held = [r["terminal_to_audio_end_s"] for r in lied
                if r["terminal_to_audio_end_s"] is not None]
        # A reply whose audio never ended (barge, cancel) never had the
        # `silent` overwritten by `audio.end`: the column kept it.
        permanent = [r for r in lied if r["reason"] != "audio_end"]
        return {
            "label": label,
            "driven_replies_with_a_trace_and_a_terminal": len(population),
            "terminal_before_first_pcm": len(lied),
            "share": (round(len(lied) / len(population), 4) if population else None),
            "first_pcm_after_terminal_s": {
                "min": min((r["terminal_to_first_pcm_s"] for r in lied), default=None),
                "p50": round(statistics.median(
                    [r["terminal_to_first_pcm_s"] for r in lied]), 3) if lied else None,
                "max": max((r["terminal_to_first_pcm_s"] for r in lied), default=None),
            },
            "silent_held_s": {
                "min": min(held, default=None),
                "p50": round(statistics.median(held), 3) if held else None,
                "p95": round(sorted(held)[int(0.95 * (len(held) - 1))], 3) if held else None,
                "max": max(held, default=None),
                "total_s": round(sum(held), 1) if held else 0.0,
            },
            # Its audio ended with a cancel and not an `audio.end`. The
            # column was still corrected -- `audio.start` had cleared the
            # recorder's `marked` flag, so the cancel's own write landed --
            # but by `cut`/`cancelled`, not by `spoken`.
            "ended_by_cancel_not_audio_end": {
                "n": len(permanent),
                "outcomes": sorted({str(r["outcome"]) for r in permanent}),
            },
            # A terminal that found the session already audible: the old guard
            # wrote nothing at all, so these are NULLs and not lies.
            "terminal_inside_another_replys_audio": len(masked),
            "outcomes_of_the_lied_about": {
                o: sum(1 for r in lied if str(r["outcome"]) == o)
                for o in sorted({str(r["outcome"]) for r in lied})
            },
            "window": ([min(r["terminal_ts"] for r in population),
                        max(r["terminal_ts"] for r in population)] if population else None),
        }

    out["reconstructed"] = {
        "live": summarise(live, f"session_id = {LIVE_SESSION!r} (Ryan's)"),
        "bench": summarise(bench, "every other session (bench harnesses)"),
    }

    # ------------------------------------------------- the zero's own control
    # A reader that returns zero is shown a window it MUST find rows in
    # (CLAUDE.md). These are the counts the joins above are drawn from; a zero
    # anywhere in them means the reader is broken, not that nothing happened.
    out["control"] = {
        "tts_trace_rows_total": q(conn, "SELECT count(*) c FROM ledger WHERE "
                                        "json LIKE '%\"tts_trace\"%'")[0]["c"],
        "tts_trace_driven_with_terminal": len(rows),
        "runs_terminal_rows": len(terminals),
        "assistant_turns_with_a_run": len(outcomes),
        "assistant_turns_spoken": sum(1 for v in outcomes.values() if v[0] == "spoken"),
        "assistant_turns_silent": sum(1 for v in outcomes.values() if v[0] == "silent"),
        "first_and_last_trace": [traces[0]["ts"], traces[-1]["ts"]] if traces else None,
    }

    # ------------------------------------ the EXACT zero, checked not believed
    # The exact provenance reports NO terminal write in its window. A zero is
    # not believed until the reader is shown a window it must find rows in: the
    # same six replies are put through the reconstruction, which says whether a
    # terminal write was owed on any of them at all.
    stamped_runs = {str(r["run_id"]) for r in stamps}
    out["exact"]["cross_check"] = {
        "note": "the six stamped replies, as the reconstruction sees them",
        "rows": [{"run_id": r["run_id"],
                  "terminal_to_first_pcm_s": r["terminal_to_first_pcm_s"],
                  "audio_open_at_terminal_from_another_reply":
                      r["audio_open_at_terminal_from_another_reply"],
                  "reason": r["reason"]}
                 for r in rows if r["run_id"] in stamped_runs],
    }
    json.dump(out, sys.stdout, indent=1)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
