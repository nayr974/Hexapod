#!/usr/bin/env python3
"""Task 83 Part A.1: the barge census, and the stamps that exist for each.

READ ONLY. Opens the live store read-only by URI. Writes nothing but stdout.

NO TRANSCRIPT, PARTIAL OR CLAUSE TEXT IS EVER READ OUT OF A ROW HERE: every
text-bearing field is reduced to a length before it leaves this file.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import sys

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"

# `runs.session_id` shows 35 non-`reachy` session ids, every one a bench or a
# probe.  The live conversation is `reachy` and `reachy` alone; `reachy-iv` is
# the interview bench.  Excluded BEFORE anything is counted, and reported.
LIVE_SESSION = "reachy"

# THE BARGE PREDICATE.  `floor.DROP_BARGE = "barge"` is the value `why` carries
# on the `speech_dropped` row `floor.barge()` writes, and `floor.barge` is the
# ONE barge path (`gateway_voice/floor.py:324-334`).
Q_BARGE = """
select id, ts, json
  from ledger
 where source = 'gateway'
   and json_extract(json, '$.event')   = 'speech_dropped'
   and json_extract(json, '$.why')     = 'barge'
   and json_extract(json, '$.session_id') = ?
 order by ts
"""

# The control the zero-reader rule asks for: the same predicate with the
# session filter dropped, so a `reachy`-only zero could not hide a bench row.
Q_BARGE_ANY_SESSION = """
select json_extract(json, '$.session_id') s, count(*)
  from ledger
 where source = 'gateway'
   and json_extract(json, '$.event')   = 'speech_dropped'
   and json_extract(json, '$.why')     = 'barge'
 group by 1 order by 2 desc
"""

# Instrument 1 of task 48 Part B.  Written on EVERY cancel; `notified` says
# whether the `audio.cancelled` WIRE FRAME went out.  Two rows land per barge:
# `reason='barge'` from `floor.barge`'s drop of the speaking socket (which is
# the one that notifies) and `reason='barge_in'` from `_barge_in`'s own
# `_cancel_tts`, which finds the socket already stopped.
Q_CANCEL = """
select id, ts, json
  from ledger
 where source = 'gateway'
   and json_extract(json, '$.event') = 'speech_cancelled'
   and json_extract(json, '$.run_id') = ?
   and json_extract(json, '$.reason') in ('barge', 'barge_in')
 order by ts, id
"""

# The onset.  `speech_onset.OnsetWriter` publishes `first_voiced_wall` into
# $XDG_RUNTIME_DIR/hexapod/speech-onset.json at `SileroVad`'s onset; the file
# is not a ledger row, and the ONLY place its contents reach the store is
# perception's `onset` block on a `sev_held` / `sev_aborted` / `gist_call` row
# at the moment perception happened to read it.  118 such rows exist.
Q_ONSET = """
select id, ts, json
  from ledger
 where source = 'perception'
   and json like '%first_voiced_wall%'
 order by ts
"""

# The 0.8.3 speaker report.  `run_id` is the reply's, set from the source.
Q_SPEAKER = """
select id, ts, json
  from ledger
 where json_extract(json, '$.event') = 'body.speaker'
 order by ts
"""


def iso(ts: str) -> dt.datetime:
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))


def wall(epoch: float) -> dt.datetime:
    return dt.datetime.fromtimestamp(epoch, dt.timezone.utc)


def main() -> int:
    con = sqlite3.connect(DB, uri=True)

    print("# Task 83 A.1 -- the barge census (gx10-1, UTC)\n")

    print("## base rates, with the predicate")
    print("query BARGE_ANY_SESSION:", " ".join(Q_BARGE_ANY_SESSION.split()))
    rows = con.execute(Q_BARGE_ANY_SESSION).fetchall()
    for s, n in rows:
        print(f"  session_id={s!r:24} n={n}")
    print()

    barges = con.execute(Q_BARGE, (LIVE_SESSION,)).fetchall()
    print(f"n barges in session {LIVE_SESSION!r}: {len(barges)}")
    print(f"window: {barges[0][1]} .. {barges[-1][1]}")
    print()

    onsets = []
    for _id, ts, js in con.execute(Q_ONSET):
        j = json.loads(js)
        o = j.get("onset") or {}
        if not o.get("first_voiced_wall"):
            continue
        onsets.append({
            "read_id": _id, "read_ts": ts,
            "seq": o.get("seq"), "session_id": o.get("session_id"),
            "first_voiced": float(o["first_voiced_wall"]),
            "open_wall": float(o.get("open_wall") or 0.0),
            "busy": o.get("busy"), "reason": o.get("reason"),
            "run_id": o.get("run_id"),
        })
    print(f"onset publications visible in the store (perception `onset` block): "
          f"{len(onsets)}, {onsets[0]['read_ts']} .. {onsets[-1]['read_ts']}")
    print()

    speaker = {}
    for _id, ts, js in con.execute(Q_SPEAKER):
        j = json.loads(js)
        speaker.setdefault(j.get("run_id"), []).append((ts, j))
    print(f"`body.speaker` (0.8.3 speaker_report) rows: "
          f"{sum(len(v) for v in speaker.values())} over {len(speaker)} run_ids")
    print()

    print("## per-barge table  (ids only; no transcript, no clause, no partial)")
    hdr = ("drop_id", "decision_ts (UTC, gx10-1)", "run_id",
           "gate", "audible_src", "pos_src", "echo",
           "spk_audio_ms", "spk_elapsed_ms", "clause_i",
           "cancel_ids/notified", "onset_ts (UTC)", "onset->dec ms",
           "speaker_report?")
    print("| " + " | ".join(hdr) + " |")
    print("|" + "---|" * len(hdr))

    table = []
    for drop_id, ts, js in barges:
        j = json.loads(js)
        run_id = j.get("run_id")
        dec = iso(ts)

        cancels = con.execute(Q_CANCEL, (run_id,)).fetchall()
        cdesc = ";".join(
            f"{cid}:{json.loads(cjs).get('reason')}="
            f"{'N' if json.loads(cjs).get('notified') else '-'}"
            for cid, cts, cjs in cancels
        ) or "(none)"

        # The onset that armed THIS barge: the latest publication whose
        # `first_voiced_wall` is BEFORE the decision, read from the file at a
        # moment AFTER it (so it was still the live onset), same session.
        # A one-sided nearest-before match would take an onset that had already
        # been superseded, so the read time is checked too.
        cand = [o for o in onsets
                if o["session_id"] == j.get("session_id")
                and wall(o["first_voiced"]) <= dec
                and iso(o["read_ts"]) >= dec]
        onset = max(cand, key=lambda o: o["first_voiced"]) if cand else None
        if onset is not None:
            o_ts = wall(onset["first_voiced"])
            o_ms = round((dec - o_ts).total_seconds() * 1000.0, 1)
            o_s = o_ts.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        else:
            o_ts, o_ms, o_s = None, None, "(no publication in the store)"

        table.append({
            "drop_id": drop_id, "decision_ts": ts, "run_id": run_id,
            "gate": j.get("barge_gate"), "fired": j.get("barge_fired"),
            "audible": j.get("barge_audible_source"),
            "pos": j.get("barge_position_source"),
            "echo": j.get("barge_echo"), "votes": j.get("barge_votes"),
            "speaking_audio_ms": j.get("speaking_audio_ms"),
            "speaking_elapsed_ms": j.get("speaking_elapsed_ms"),
            "clause_index": j.get("speaking_clause_index"),
            "queue_depth": j.get("queue_depth"),
            "unspoken_chars": j.get("unspoken_chars"),
            "cancels": cdesc,
            "onset_ts": o_s, "onset_to_decision_ms": o_ms,
            "speaker_report": bool(speaker.get(run_id)),
        })
        print("| " + " | ".join(str(x) for x in (
            drop_id, ts, run_id, j.get("barge_gate"),
            j.get("barge_audible_source"), j.get("barge_position_source"),
            j.get("barge_echo"),
            j.get("speaking_audio_ms"), j.get("speaking_elapsed_ms"),
            j.get("speaking_clause_index"), cdesc, o_s, o_ms,
            "yes" if speaker.get(run_id) else "NO",
        )) + " |")

    print()
    gated = [r for r in table if r["gate"]]
    print(f"rows carrying a `barge_gate` (task 48's gateway gate table): "
          f"{len(gated)} of {len(table)}")
    print(f"rows with an onset publication in the store: "
          f"{sum(1 for r in table if r['onset_to_decision_ms'] is not None)}")
    print(f"rows with a 0.8.3 `speaker_report`: "
          f"{sum(1 for r in table if r['speaker_report'])}")
    json.dump(table, open(sys.argv[1], "w") if len(sys.argv) > 1 else sys.stdout,
              indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
