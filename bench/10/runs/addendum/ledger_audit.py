#!/usr/bin/env python3
"""bench/10/runs/addendum/ledger_audit.py -- the ledger audit for one addendum arm.

The first run wrote this audit by hand per arm; three arms is enough to make it
a script, so all three are audited by exactly the same queries in the same
order.  It answers the brief's "ledger audit (only these runs + the Pi's
traffic; no ambient load)":

  * every `ledger` row past the arm's baseline id, with its event;
  * the `model_gateway` rows' `tags.consumer` histogram (anything that is not
    `turn` is ambient traffic the arm did not cause);
  * the paced-engagement check from `bench/10/README.md`, verbatim;
  * the `turn_marks` rows, with role and PCM seconds;
  * every run in the window, marked `harness` or `*** NOT ONE OF THE TEN ***`;
  * the terminal `runs` row per fed run, and any run left with no terminal;
  * for a paced arm, the per-burst prefill and (for `paced_first_clause`) the
    burst-1 / first-audio ordering check.

Read-only: the snapshot is opened `mode=ro`.

    python3 bench/10/runs/addendum/ledger_audit.py <snapshot.sqlite> <run_ids.txt> \
        --ledger-baseline N --runs-baseline N [--label ...]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sqlite3


def loads(blob: str) -> dict:
    """`ledger.json` is a TEXT column and some writers store the object
    already-serialised, so the stored value decodes to a str the first time
    (`model_gateway` rows) and to a dict the first time (`gateway` rows)."""
    row = json.loads(blob)
    if isinstance(row, str):
        row = json.loads(row)
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("store")
    ap.add_argument("run_ids")
    ap.add_argument("--ledger-baseline", type=int, default=0)
    ap.add_argument("--runs-baseline", type=int, default=0)
    ap.add_argument("--since", default="", help="ISO stamp: the arm's window start, for `turns`")
    ap.add_argument("--label", default="")
    a = ap.parse_args()

    run_ids = [r.strip() for r in pathlib.Path(a.run_ids).read_text().splitlines() if r.strip()]
    db = sqlite3.connect(f"file:{a.store}?mode=ro", uri=True)

    print(f"# {a.label}: the ledger over the run window, from the snapshot")
    print(f"# {a.store}, ledger id > {a.ledger_baseline}, runs id > {a.runs_baseline} "
          "(the baselines in box-before.txt)")
    print()
    print("$ select id, ts, source, json_extract(json,'$.event') from ledger where id > "
          f"{a.ledger_baseline} order by id;")
    consumers: dict[str, int] = {}
    for lid, ts, source, event in db.execute(
        "select id, ts, source, json_extract(json,'$.event') from ledger where id > ? order by id",
        (a.ledger_baseline,),
    ):
        print(f"    ({lid}, {ts!r}, {source!r}, {event!r})")
    print()
    print("$ model_gateway rows in the window -- one per Tier A request, i.e. one per")
    print("  BURST on a paced run (tags.burst), with the prefill that request paid:")
    gw: dict[str, list[dict]] = {}
    for lid, blob in db.execute(
        "select id, json from ledger where id > ? and source='model_gateway' order by id",
        (a.ledger_baseline,),
    ):
        row = loads(blob)
        tags = row.get("tags") or {}
        c = tags.get("consumer", "(none)")
        consumers[c] = consumers.get(c, 0) + 1
        gw.setdefault(tags.get("run_id") or "-", []).append(row)
        print(f"    ({lid}) {row.get('ts')} tier={row.get('tier')} "
              f"consumer={c} run={tags.get('run_id')} burst={tags.get('burst')} "
              f"ttft_ms={row.get('ttft_ms')} total_ms={row.get('total_ms')} "
              f"prompt={row.get('prompt_tokens')} cached={row.get('cached_tokens')} "
              f"completion={row.get('completion_tokens')} finish={row.get('finish_reason')}")
    print()
    print("$ model_gateway consumers in the window (tags.consumer) -- anything that is")
    print("  not 'turn' is traffic this arm did not cause:")
    print(f"    {consumers}")
    print()
    print("$ the paced-engagement check (bench/10/README.md):")
    print("  select json_extract(json,'$.run_id'), json_extract(json,'$.mode'), "
          "json_extract(json,'$.bursts')")
    print("    from ledger where source='gateway' and "
          "json_extract(json,'$.event')='decode_pacing' order by id desc limit 10;")
    pac_rows = list(db.execute(
        "select ts, json from ledger where id > ? and source='gateway' "
        "and json_extract(json,'$.event')='decode_pacing' order by id desc limit 10",
        (a.ledger_baseline,),
    ))
    if not pac_rows:
        print("    NO ROWS")
    for ts, blob in pac_rows:
        print(f"    {ts} {loads(blob)}")
    print()

    print("$ turn_marks rows in the window:")
    marks: dict[str, list[dict]] = {}
    for (blob,) in db.execute(
        "select json from ledger where id > ? and source='gateway' "
        "and json_extract(json,'$.event')='turn_marks' order by id",
        (a.ledger_baseline,),
    ):
        row = loads(blob)
        print(f"    {row.get('anchor_ts')}  run={row.get('run_id')}  "
              f"drive={row.get('drive')} driven={row.get('driven')} "
              f"reason={row.get('reason')} chars={row.get('transcript_chars')} "
              f"pcm_s={row.get('pcm_seconds')}")
        marks.setdefault(row.get("run_id") or "-", []).append(row)
    print()

    print(f"$ every turn in the window ({len(run_ids)} runs were fed by the harness); "
          "anything marked NOT is a turn this run did not cause -- read the user text "
          "against inputs.tsv to tell an endpointer split from a human who spoke:")
    for rid, ts, role, text in db.execute(
        "select run_id, ts, role, text from turns where ts >= ? order by id", (a.since,),
    ):
        tag = "harness" if rid in run_ids else "*** NOT ONE OF THE TEN ***"
        body = (text or "")[:100].replace("\n", " ")
        print(f"    {ts} {rid} {role:<9} {tag if role == 'user' else '':<26} {body!r}")
    print()

    print("$ terminal runs rows for the fed runs "
          "(state, ttft_ms, total_ms, prompt, cached, completion, error):")
    for rid in run_ids:
        term = db.execute(
            "select state, ttft_ms, total_ms, prompt_tokens, cached_tokens, completion_tokens, error "
            "from runs where run_id=? and state in ('FINAL','SILENT','ABORTED','ERROR') "
            "order by id desc limit 1",
            (rid,),
        ).fetchone()
        print(f"    {rid} {term if term else '*** NO TERMINAL ROW -- THE RUN DID NOT FINISH ***'}")
    print()

    print("$ any run in the window with no terminal row (a run that did not finish):")
    stuck = list(db.execute(
        "select distinct run_id from runs where id > ? and run_id not in "
        "(select run_id from runs where state in ('FINAL','SILENT','ABORTED','ERROR'))",
        (a.runs_baseline,),
    ))
    print(f"    {[r[0] for r in stuck] if stuck else 'NONE -- every run in the window reached a terminal'}")
    print()

    if pac_rows:
        print("$ the paced arms' per-burst prefill, and the burst-1 / first-audio order:")
        for _, blob in reversed(pac_rows):
            row = loads(blob)
            rid = row.get("run_id")
            per = row.get("prompt_tokens_per_burst")
            print(f"    {rid}  mode={row.get('mode')}  bursts={row.get('bursts')}  "
                  f"first_burst_tokens={row.get('first_burst_tokens')}  "
                  f"prompt_tokens_per_burst={per}  wait_s={row.get('wait_s')}  "
                  f"completion_tokens={row.get('completion_tokens')}")
            if per and len(per) > 1:
                # burst k+1's prefix is the prefix plus everything emitted so
                # far, so the growth between consecutive bursts is the reply
                # text that burst carried -- burst 1's growth is the size of
                # the opening clause in tokens.
                growth = [per[i + 1] - per[i] for i in range(len(per) - 1)]
                print(f"        prefill growth per burst: {growth}  "
                      f"(burst 1 emitted ~{growth[0]} tokens of reply)")
            first_audio_wall = None
            for m in marks.get(rid or "-", []):
                mm = m.get("marks_ms") or {}
                if "first_clause" in mm or "first_audio" in mm:
                    print(f"        turn_marks {m.get('anchor_ts')} anchor={m.get('anchor')}: "
                          f"first_clause={mm.get('first_clause')} ms, "
                          f"first_audio={mm.get('first_audio')} ms, "
                          f"order={'first_clause before first_audio' if (mm.get('first_clause') is not None and mm.get('first_audio') is not None and mm['first_clause'] <= mm['first_audio']) else 'CHECK'}")
                if mm.get("first_audio") is not None and m.get("anchor_ts"):
                    t0 = dt.datetime.fromisoformat(m["anchor_ts"].replace("Z", "+00:00"))
                    cand = t0 + dt.timedelta(milliseconds=mm["first_audio"])
                    if first_audio_wall is None or cand < first_audio_wall:
                        first_audio_wall = cand
            # The burst-2-waited-for-first-audio check, on wall clock: each
            # `model_gateway` row is one Tier A request and its `ts` is when
            # that request finished, so the request STARTED at ts - total_ms.
            for req in gw.get(rid or "-", []):
                tags = req.get("tags") or {}
                ts_end = dt.datetime.fromisoformat(str(req.get("ts")))
                started = ts_end - dt.timedelta(milliseconds=float(req.get("total_ms") or 0.0))
                rel = ""
                if first_audio_wall is not None:
                    d = (started - first_audio_wall).total_seconds()
                    rel = (f"  started {abs(d):.3f} s "
                           f"{'AFTER' if d >= 0 else 'BEFORE'} first_audio")
                print(f"        burst {tags.get('burst')}: started "
                      f"{started.isoformat(timespec='milliseconds')} "
                      f"ended {ts_end.isoformat(timespec='milliseconds')} "
                      f"completion={req.get('completion_tokens')} "
                      f"finish={req.get('finish_reason')}{rel}")
            if first_audio_wall is not None:
                print(f"        first_audio wall = "
                      f"{first_audio_wall.isoformat(timespec='milliseconds')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
