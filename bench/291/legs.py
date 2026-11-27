#!/usr/bin/env python3
"""Brief 291 step 1: the per-reply decomposition of Ryan's own turns.

Reads the live store READ-ONLY (`mode=ro`; `Store.open` would take the write
lock the live brain holds). Every ledger query carries `source='gateway'`.

The population is HIS turns: `turns.role='user' AND source IN ('voice','web')`
(CLAUDE.md: a `role='user'` row is not Ryan's turn). Each such turn names a
`run_id`; the reply's legs hang off that id.

CLOCKS. Every stamp here is on the BRAIN's own clock and no cross-box skew is
applied anywhere:
  * `turn_marks.marks_ms[name]` is ms from `anchor_ts` (a brain wall stamp)
    on the brain's monotonic clock -- `gateway_voice/marks.py` builds both in
    one expression from one `(now_wall, now_monotonic)` pair.
  * `tts_trace`'s `clauses[].t_*_ms` and `chunks[].t_*_ms` are ms from
    `t0_ts`, built the same way in `gateway_voice/tts.py:TtsTrace.row`.
  * `first_heard` is the body's first-sound report CONVERTED TO THE BRAIN's
    clock by `session.py:_heard_block` (`self.marks.setdefault(FIRST_HEARD,
    first.at)`), so the Pi's own wall clock never enters the arithmetic.
The one figure that does cross a host boundary is `body.speaker.frame_ts`,
which is the Pi's clock; it is printed, never differenced.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sqlite3
import statistics
import sys

DB = "/home/ryan/.local/share/hexapod/hexapod.db"


def epoch(stamp: str | None) -> float | None:
    if not stamp:
        return None
    s = stamp.replace("Z", "+00:00")
    try:
        return dt.datetime.fromisoformat(s).timestamp()
    except ValueError:
        return None


def iso(e: float | None) -> str:
    if e is None:
        return ""
    return dt.datetime.fromtimestamp(e, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


LEGS = [
    ("L1 first token -> first clause done", "t_first_delta", "t_first_clause"),
    ("L2 first clause -> TTS request", "t_first_clause", "t_tts_request"),
    ("L3 TTS request -> TTS first byte", "t_tts_request", "t_tts_first_byte"),
    ("L4 TTS first byte -> first chunk whole", "t_tts_first_byte", "t_tts_first_chunk"),
    ("L5 first chunk -> first frame on socket", "t_tts_first_chunk", "t_frame_sent"),
    ("L6 first frame -> first audible frame", "t_frame_sent", "t_first_heard"),
    ("TOTAL first token -> first heard", "t_first_delta", "t_first_heard"),
    # BRIEF 662: text to voice. `first_delta` is the engine's first delta (the
    # run's STREAMING row) since 662 and `first_audible` is first_heard plus
    # clip 0's onset offset as sent; rows before 662 carry neither and read
    # ABSENT here, never the attach-stamped number under the new name.
    ("TEXT TO VOICE first token -> first audible", "t_first_delta", "t_first_audible"),
]


def rows(conn, since, until):
    boots = [r[0] for r in conn.execute(
        "SELECT ts FROM ledger WHERE source='gateway'"
        " AND json_extract(json,'$.event')='brain_started' AND ts>=? ORDER BY ts",
        ("2026-10-01T00:00:00Z",))]

    def boot_of(ts):
        prev = ""
        for b in boots:
            if b <= ts:
                prev = b
            else:
                break
        return prev

    turns = conn.execute(
        "SELECT ts, session_id, source, run_id FROM turns"
        " WHERE role='user' AND source IN ('voice','web') AND run_id IS NOT NULL"
        " AND ts>=? AND ts<? ORDER BY ts", (since, until)).fetchall()

    out = []
    for ts, session_id, source, run_id in turns:
        rec = {"turn_ts": ts, "boot": boot_of(ts), "session_id": session_id,
               "source": source, "run_id": run_id}
        # turn_marks: the one carrying this run's marks.
        tm = conn.execute(
            "SELECT json FROM ledger WHERE source='gateway'"
            " AND json_extract(json,'$.event')='turn_marks'"
            " AND json_extract(json,'$.run_id')=? ORDER BY ts", (run_id,)).fetchall()
        anchor = None
        marks = {}
        heard = {}
        for (j,) in tm:
            d = json.loads(j)
            m = d.get("marks_ms") or {}
            if "first_delta" in m or "first_audio" in m:
                anchor, marks, heard = epoch(d.get("anchor_ts")), m, (d.get("heard") or {})
                break
        if anchor is not None:
            for name, key in (("first_delta", "t_first_delta"),
                              ("first_clause", "t_first_clause"),
                              ("first_audio", "t_audio_start_sent"),
                              ("first_heard", "t_first_heard"),
                              ("first_audible", "t_first_audible")):
                v = marks.get(name)
                rec[key] = None if v is None else anchor + v / 1000.0
        rec["heard_source"] = heard.get("source")
        rec["buffered_at_start_ms"] = heard.get("buffered_at_start_ms")
        rec["filler_ahead_ms"] = heard.get("filler_ahead_ms")

        tr = conn.execute(
            "SELECT json FROM ledger WHERE source='gateway'"
            " AND json_extract(json,'$.event')='tts_trace'"
            " AND json_extract(json,'$.run_id')=? ORDER BY ts LIMIT 1", (run_id,)).fetchone()
        if tr:
            d = json.loads(tr[0])
            t0 = epoch(d.get("t0_ts"))
            cl = (d.get("clauses") or [None])[0]
            if t0 is not None and cl:
                for key, field in (("t_tts_request", "t_request_ms"),
                                   ("t_tts_first_byte", "t_engine_first_byte_ms"),
                                   ("t_tts_first_chunk", "t_first_chunk_ms")):
                    v = cl.get(field)
                    rec[key] = None if v is None else t0 + v / 1000.0
                rec["clause_chars"] = cl.get("chars")
                rec["emit_reason"] = cl.get("emit_reason")
            fields = d.get("chunk_fields") or []
            chunks = d.get("chunks") or []
            if t0 is not None and fields and chunks:
                idx = {n: i for i, n in enumerate(fields)}
                first = chunks[0]
                v = first[idx["t_sent_to_pi_ms"]] if "t_sent_to_pi_ms" in idx else None
                rec["t_frame_sent"] = None if v is None else t0 + v / 1000.0
                rec["first_chunk_bytes"] = first[idx["bytes"]] if "bytes" in idx else None
            rec["tts_reason"] = d.get("reason")

        sp = conn.execute(
            "SELECT json FROM ledger WHERE source='gateway'"
            " AND json_extract(json,'$.event')='body.speaker'"
            " AND json_extract(json,'$.run_id')=? ORDER BY ts LIMIT 1", (run_id,)).fetchone()
        if sp:
            d = json.loads(sp[0])
            rec["speaker_frame_ts_pi"] = d.get("frame_ts")
            rec["underruns"] = d.get("underruns")
            rec["behind_ms"] = d.get("behind_ms")
        for label, a, b in LEGS:
            ta, tb = rec.get(a), rec.get(b)
            rec[label] = None if (ta is None or tb is None) else round((tb - ta) * 1000.0, 1)
        ta, tb = rec.get("t_frame_sent"), rec.get("t_audio_start_sent")
        rec["audio.start minus first frame (ms)"] = (
            None if (ta is None or tb is None) else round((tb - ta) * 1000.0, 1))
        out.append(rec)
    return out


def summarise(recs, label):
    print(f"\n## {label}  (n turns = {len(recs)})")
    print(f"{'leg':44s} {'n':>4s} {'median':>9s} {'p95':>9s} {'min':>8s} {'max':>8s}")
    for lab, _a, _b in LEGS:
        vals = sorted(r[lab] for r in recs if r.get(lab) is not None)
        if not vals:
            print(f"{lab:44s} {0:>4d}    ABSENT")
            continue
        med = statistics.median(vals)
        p95 = vals[min(len(vals) - 1, int(round(0.95 * (len(vals) - 1))))]
        print(f"{lab:44s} {len(vals):>4d} {med:9.1f} {p95:9.1f} {vals[0]:8.1f} {vals[-1]:8.1f}")
    extra = "audio.start minus first frame (ms)"
    vals = sorted(r[extra] for r in recs if r.get(extra) is not None)
    if vals:
        print(f"{extra:44s} {len(vals):>4d} {statistics.median(vals):9.1f}"
              f" {vals[min(len(vals)-1,int(round(0.95*(len(vals)-1))))]:9.1f}"
              f" {vals[0]:8.1f} {vals[-1]:8.1f}")
    for key in ("buffered_at_start_ms", "filler_ahead_ms", "clause_chars"):
        vals = sorted(r[key] for r in recs if r.get(key) is not None)
        if vals:
            print(f"{key:44s} {len(vals):>4d} {statistics.median(vals):9.1f}"
                  f" {vals[min(len(vals)-1,int(round(0.95*(len(vals)-1))))]:9.1f}"
                  f" {vals[0]:8.1f} {vals[-1]:8.1f}")
        else:
            print(f"{key:44s} {0:>4d}    ABSENT")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True)
    ap.add_argument("--until", required=True)
    ap.add_argument("--db", default=DB)
    ap.add_argument("--csv")
    a = ap.parse_args()
    conn = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    recs = rows(conn, a.since, a.until)
    print(f"# store {a.db} (mode=ro)   window [{a.since}, {a.until})")
    print(f"# read at {dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}")
    print(f"# his turns with a run_id: {len(recs)}")
    by_boot: dict[str, list] = {}
    for r in recs:
        by_boot.setdefault(r["boot"], []).append(r)
    for boot in sorted(by_boot):
        summarise(by_boot[boot], f"boot {boot}")
    if len(by_boot) > 1:
        summarise(recs, "ALL BOOTS POOLED (printed as a control, not a verdict)")
    if a.csv:
        keys = ["turn_ts", "boot", "session_id", "source", "run_id", "clause_chars",
                "emit_reason", "tts_reason", "heard_source", "buffered_at_start_ms",
                "filler_ahead_ms", "first_chunk_bytes", "underruns", "behind_ms",
                "speaker_frame_ts_pi"]
        stamps = ["t_first_delta", "t_first_clause", "t_tts_request", "t_tts_first_byte",
                  "t_tts_first_chunk", "t_audio_start_sent", "t_frame_sent", "t_first_heard",
                  "t_first_audible"]
        legs = [l for l, _, _ in LEGS] + ["audio.start minus first frame (ms)"]
        with open(a.csv, "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(keys + stamps + legs)
            for r in recs:
                w.writerow([r.get(k) for k in keys]
                           + [iso(r.get(k)) for k in stamps]
                           + [r.get(k) for k in legs])
        print(f"\n# per-reply rows -> {a.csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
