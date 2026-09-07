#!/usr/bin/env python3
"""Task 21 B.1/B.2: each reply's marked turn row beside the Pi's own line.

For every assistant turn in a window: the columns migration 0009 and 0010 added
(`speech_outcome`, `spoken_ms`, `chunks`, `source_proposal_run`), the clause
count the GATEWAY logged for the same run (`tts_trace`'s `totals.clauses` --
the turn's `chunks` is one per clause, credited beside `SpeechProgress.
note_spoken`), and the Pi's `ws-speak summary` row for the same run id, parsed
by `bench/10/pi_summary.py` from the journal captured masked over SSH.

Read-only: the store is opened `mode=ro`; the journal is a file another script
wrote.

    uv run python bench/21/partB/10-turn_rows.py \
        --since 2026-09-07T14:47:00Z --until 2026-09-07T15:20:00Z \
        --journal bench/21/partB/turns/t21b1/pi-journal.txt
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sqlite3
import sys
from datetime import datetime, timezone

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "bench/10"))
import pi_summary  # noqa: E402

STORE = pathlib.Path.home() / ".local/share/hexapod/hexapod.db"


def iso(t):
    return None if not t else datetime.fromisoformat(str(t).replace("Z", "+00:00"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True)
    ap.add_argument("--until", default="2100-01-01T00:00:00Z")
    ap.add_argument("--session", default="reachy")
    ap.add_argument("--journal", default=None)
    ap.add_argument("--title", default="task 21 B.1")
    args = ap.parse_args()

    since = args.since.replace("Z", "")
    until = args.until.replace("Z", "")
    con = sqlite3.connect(f"file:{STORE}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    turns = [dict(r) for r in con.execute(
        "select id, ts, role, run_id, text, speech_outcome, spoken_ms, chunks, "
        "source_proposal_run from turns where session_id=? and role='assistant' "
        "and ts>=? and ts<? order by id", (args.session, since, until))]
    user = [dict(r) for r in con.execute(
        "select id, ts, run_id, text from turns where session_id=? and role='user' "
        "and ts>=? and ts<? order by id", (args.session, since, until))]
    marks = {}
    trace = {}
    for ts, j in con.execute(
            "select ts, json from ledger where source='gateway' and "
            "json_extract(json,'$.event')='turn_marks' and ts>=? and ts<? order by id",
            (since, until)):
        d = json.loads(j)
        if d.get("driven") and d.get("run_id"):
            marks[d["run_id"]] = d
    for ts, j in con.execute(
            "select ts, json from ledger where source='gateway' and "
            "json_extract(json,'$.event')='tts_trace' and ts>=? and ts<? order by id",
            (since, until)):
        d = json.loads(j)
        trace.setdefault(d.get("run_id"), []).append(d)
    runs = {}
    for r in con.execute(
            "select run_id, state, gate, total_ms from runs where session_id=? and ts>=? "
            "and ts<? order by id", (args.session, since, until)):
        runs.setdefault(r["run_id"], {}).update(
            {k: r[k] for k in ("state", "gate", "total_ms") if r[k] is not None})
    con.close()

    pi = {}
    if args.journal and pathlib.Path(args.journal).exists():
        text = pathlib.Path(args.journal).read_text(encoding="utf-8", errors="replace")
        pi = {r["run_id"]: r for r in pi_summary.parse_journal(text)}

    print(f"# {args.title}: the marked turn rows beside the Pi's `ws-speak summary`")
    print(f"# generated {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    print(f"# store {STORE} (mode=ro), session {args.session}, "
          f"window {args.since} .. {args.until}")
    print(f"# Pi journal: {args.journal or '(none)'} "
          f"({len(pi)} ws-speak summary row(s))")
    print(f"# {len(user)} user turn(s), {len(turns)} assistant turn(s)")
    print()
    print("| # | turn (UTC) | id | run | run state | **speech_outcome** | "
          "**spoken_ms** | **chunks** | gateway clauses | gateway audio s | "
          "gateway pcm s | trace reason | Pi chunks | Pi wall s | Pi underruns | "
          "spoken_ms - pcm (ms) | spoken_ms - Pi wall (ms) | one clause (ms) | "
          "within a clause of the pcm? | reply |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    rows = []
    for i, t in enumerate(turns, 1):
        tr = (trace.get(t["run_id"]) or [{}])[-1]
        tot = tr.get("totals") or {}
        p = pi.get(t["run_id"]) or {}
        clauses = tot.get("clauses")
        audio_s = tot.get("audio_seconds")
        pcm_s = (marks.get(t["run_id"]) or {}).get("pcm_seconds")
        wall = p.get("wall_s")
        delta = (None if (t["spoken_ms"] is None or wall is None)
                 else t["spoken_ms"] - wall * 1000.0)
        one_chunk = (None if not clauses or not audio_s
                     else 1000.0 * audio_s / max(1, int(tot.get("chunks") or 0) or 1))
        # "within one chunk" is judged on the CLAUSE, which is what `chunks`
        # counts: the reply's audio divided by its clause count.
        one_clause = (None if not clauses or not audio_s else 1000.0 * audio_s / clauses)
        dpcm = (None if (t["spoken_ms"] is None or pcm_s is None)
                else t["spoken_ms"] - pcm_s * 1000.0)
        ok = (None if (dpcm is None or one_clause is None)
              else abs(dpcm) <= one_clause)
        txt = (t["text"] or "").replace("|", "/").replace("\n", " ")
        txt = txt if len(txt) <= 46 else txt[:43] + "..."
        rows.append(dict(t, clauses=clauses, audio_s=audio_s, wall=wall,
                         delta=delta, dpcm=dpcm, pcm_s=pcm_s,
                         one_clause=one_clause, ok=ok,
                         pi_chunks=p.get("chunks"),
                         underruns=p.get("underrun_chunks"),
                         reason=tr.get("reason"),
                         state=(runs.get(t["run_id"]) or {}).get("state")))
        f = lambda v, n=1: "-" if v is None else (f"{v:.{n}f}" if isinstance(v, float) else str(v))
        print("| %d | %s | %d | `%s` | %s | **%s** | **%s** | **%s** | %s | %s | %s | "
              "%s | %s | %s | %s | %s | %s | %s | %s | \"%s\" |" % (
                  i, str(t["ts"])[11:23], t["id"], t["run_id"] or "-",
                  f(rows[-1]["state"]), t["speech_outcome"] or "NULL",
                  f(t["spoken_ms"]), f(t["chunks"]), f(clauses), f(audio_s, 2),
                  f(pcm_s, 2),
                  f(tr.get("reason")), f(p.get("chunks")), f(wall, 2),
                  f(p.get("underrun_chunks")), f(dpcm, 0), f(delta, 0),
                  f(one_clause, 0),
                  "-" if ok is None else ("yes" if ok else "**NO**"), txt))

    print()
    outc = {}
    for r in rows:
        outc[r["speech_outcome"]] = outc.get(r["speech_outcome"], 0) + 1
    print("- outcomes: " + ", ".join(f"`{k or 'NULL'}` {v}" for k, v in sorted(
        outc.items(), key=lambda kv: str(kv[0]))))
    eq = [r for r in rows if r["chunks"] is not None and r["clauses"] is not None]
    print("- `chunks` == the gateway's clause count: **%d of %d** joined rows%s" % (
        sum(1 for r in eq if r["chunks"] == r["clauses"]), len(eq),
        "" if all(r["chunks"] == r["clauses"] for r in eq) else
        "  (mismatches: " + ", ".join(
            f"{r['run_id']} {r['chunks']}!={r['clauses']}"
            for r in eq if r["chunks"] != r["clauses"]) + ")"))
    dp = [r for r in rows if r["dpcm"] is not None]
    if dp:
        print("- `spoken_ms` - the reply's own PCM seconds (driven `turn_marks`): "
              "min %+.0f ms, max %+.0f ms over %d row(s)" % (
                  min(r["dpcm"] for r in dp), max(r["dpcm"] for r in dp), len(dp)))
        print("- within one clause of the reply's PCM: **%d of %d**" % (
            sum(1 for r in dp if r["ok"]), len(dp)))
    d = [r for r in rows if r["delta"] is not None]
    if d:
        print("- `spoken_ms` - the Pi's ws-speak wall: min %+.0f ms, max %+.0f ms, "
              "median %+.0f ms over %d joined row(s)" % (
                  min(r["delta"] for r in d), max(r["delta"] for r in d),
                  sorted(r["delta"] for r in d)[len(d)//2], len(d)))
    miss = [r for r in rows if r["wall"] is None]
    if miss:
        print("- no Pi `ws-speak summary` row for: " +
              ", ".join(f"`{r['run_id']}`" for r in miss))
    print()
    print("## raw rows")
    for r in rows:
        print(json.dumps({k: v for k, v in r.items() if k != "text"},
                         sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
