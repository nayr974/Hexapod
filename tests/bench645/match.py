"""BRIEF 724, the proof: does this harness build the prompt the robot sent?

A harness, not a test. Reads gx10-1's store READ-ONLY (`mode=ro`,
`query_only`, under `timeout 120`, every read on an index: `ledger_source_event_id`,
`turns` by primary key and `turns_run`, `tool_calls_run`, `speaker_bindings`
by key, `ledger_source_ts`) through ONE `ssh ryan@192.168.88.1 'timeout 120
python3 -'`; nothing on gx10-1 is written and no model is called.

For his last N voice/web turns on the live session since the day boundary,
the FIRST request's `turn_request` row, and every row the history reader
reads for it. Each turn is rebuilt on its own seeded copy
(`live_shape.seed_history`: the rows' own ids, the day's boundary) by the
brain's own assembler (`live_shape.live_assembler`), at the turn's instant,
and compared with the row, sha by sha:

  tail     the messages between the system message and the last user
           message (the conversation's end as real messages): rebuilt from
           the store alone, so they can match today
  system   the system message + tools (`system_sha`): needs the sealed
           prefix's text, which only 724's `prompt_text` row keeps
  body     the whole request (`body_sha`): needs the system text and the
           last user message (the live blocks), which only 724's row keeps

With 724's rows present (`prompt_text` by the system sha, `tail` on the row),
the request is REPLAYED from them (`brain.turn.rows.replay_messages`) and the
system and body shas are checked on the replay; without them those two are
REBUILT and cannot match, and every figure says so.

Usage: match.py OUT.json [--turns 20] [--from DUMP.json]
"""
import argparse
import json
import pathlib
import subprocess
import sys
import tempfile

try:  #: run as a script (`tests/bench645` on sys.path) or imported as a module
    import live_shape
except ImportError:  # pragma: no cover
    from tests.bench645 import live_shape

SESSION = "reachy"

REMOTE = r'''
import json, sqlite3, sys
want = int(sys.argv[1]) if len(sys.argv) > 1 else 20
session = "reachy"
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True, timeout=60)
c.row_factory = sqlite3.Row
c.execute("pragma query_only=1")
b = json.loads(c.execute("select json from state where key='day_boundary'").fetchone()[0])
boundary, since = int(b["boundary_seq"]), str(b["at"])
reqs = []
for r in c.execute("select id, ts, json from ledger where source='gateway' and "
                   "json_extract(json, '$.event')='turn_request' order by id desc limit 3000"):
    if r["ts"] < since:
        break
    d = json.loads(r["json"])
    if d.get("session_id") != session or int(d.get("request_index") or 0) != 1:
        continue
    users = [dict(x) for x in c.execute(
        "select id, source from turns where run_id=? and role='user'", (d["run_id"],))]
    if not users or not any(u["source"] in ("voice", "web") for u in users):
        continue
    reqs.append({"ledger_id": r["id"], "ts": r["ts"], "row": d,
                 "user_ids": [u["id"] for u in users]})
    if len(reqs) >= want:
        break
top = max(max(q["user_ids"]) for q in reqs) if reqs else boundary
turns = [dict(x) for x in c.execute("select * from turns where id > ? and id <= ?", (boundary, top))
         if x["session_id"] == session]
runs = sorted({t["run_id"] for t in turns if t["run_id"] and t["role"] == "assistant"})
calls = []
for run in runs:
    calls += [dict(x) for x in c.execute("select * from tool_calls where run_id=?", (run,))]
binds = []
for t in turns:
    if t["role"] == "user" and t["speaker"] and t["speaker_epoch"] and t["turn_seq"] is not None:
        key = f'{t["speaker_epoch"]}:{t["turn_seq"]}:{t["speaker"]}'
        binds += [dict(x) for x in c.execute("select * from speaker_bindings where key=?", (key,))]
floor = c.execute("select id from ledger where source='gateway' and ts >= ? "
                  "order by ts asc limit 1", (since,)).fetchone()
floor = int(floor[0]) if floor else 0
ledger = []
for ev in ("speech_outcome_set", "overheard.during_track"):
    ledger += [dict(x) for x in c.execute(
        "select id, ts, writer, source, json from ledger where source='gateway' and "
        "json_extract(json, '$.event')=? and id >= ?", (ev, floor))]
#: BRIEF 724 (2): the stored prefix and tool texts these requests name.
wanted = set()
for q in reqs:
    msgs = q["row"].get("messages") or []
    if msgs:
        wanted.add(msgs[0].get("sha"))
    wanted.add(q["row"].get("tools_sha"))
texts = {}
for r in c.execute("select json from ledger where source='gateway' and "
                   "json_extract(json, '$.event')='prompt_text' order by id desc limit 2000"):
    d = json.loads(r["json"])
    if d.get("sha") in wanted and d.get("text") is not None:
        texts.setdefault(d["sha"], d["text"])
json.dump({"boundary": b, "requests": reqs, "prompt_text": texts, "turns": turns,
           "tool_calls": calls, "speaker_bindings": binds, "ledger": ledger},
          sys.stdout, default=str)
'''


def read_live(turns: int) -> dict:
    cmd = ["ssh", "ryan@192.168.88.1", f"timeout 120 python3 - {int(turns)}"]
    got = subprocess.run(cmd, input=REMOTE, capture_output=True, text=True, timeout=180)
    if got.returncode != 0:
        sys.exit(f"read failed ({got.returncode}): {got.stderr[-2000:]}")
    return json.loads(got.stdout)


def rebuild_one(dump: dict, req: dict, work: pathlib.Path) -> dict:
    """One turn's first request, rebuilt on its own seeded copy."""
    from brain.turn import rows as turn_rows

    row = req["row"]
    top = max(req["user_ids"])
    boundary = int(dump["boundary"]["boundary_seq"])
    turns = [t for t in dump["turns"] if int(t["id"]) <= top
             and t.get("session_id") == SESSION]
    runs = {t["run_id"] for t in turns if t.get("run_id")}
    db = work / f"turn-{req['ledger_id']}.db"
    live_shape.seed_history(
        db, boundary_seq=boundary, boundary_at=str(dump["boundary"].get("at") or ""),
        turns=(),
        tool_calls=[c for c in dump["tool_calls"] if c.get("run_id") in runs],
        speaker_bindings=dump["speaker_bindings"],
        ledger=[x for x in dump["ledger"] if int(x["id"]) < int(req["ledger_id"])])
    from brain.store import Store

    mine = [t for t in turns if int(t["id"]) in req["user_ids"]]
    text = "\n".join(str(t.get("text") or "") for t in mine)
    with Store.open(db) as store:
        asm = live_shape.live_assembler(store)
        #: The day as the brain lived it, row by row, then this request.
        live_shape.walk_day(db, asm, session=SESSION, turns=turns)
        built = asm.build(text, session_id=SESSION, speaker="Ryan",
                          now=live_shape.epoch(req["ts"]))
    for leftover in work.glob(f"turn-{req['ledger_id']}.db*"):
        leftover.unlink()
    live = [m.get("sha") for m in row.get("messages") or ()]
    mine_shas = live_shape.message_shas(built.messages)
    tail_live, tail_mine = live[1:-1], mine_shas[1:-1]
    out = {"ledger_id": req["ledger_id"], "ts": req["ts"], "run_id": row.get("run_id"),
           "live_messages": len(live), "rebuilt_messages": len(mine_shas),
           "tail_messages": len(tail_live),
           "tail_match": tail_live == tail_mine,
           "system_match": False, "body_match": False, "source": live_shape.REBUILT}
    #: 724's rows: the request replayed from its stored text.
    stored = dump.get("prompt_text") or {}
    replayed = turn_rows.replay_request(row, stored, chain=req.get("chain") or ())
    if replayed is not None:
        got = live_shape.body_matches(row, messages=replayed["messages"],
                                      tools=replayed["tools"])
        out.update(system_match=got["system"], body_match=got["body"],
                   source=live_shape.label(got["system"] and got["body"]))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--turns", type=int, default=20)
    ap.add_argument("--from", dest="src", default="", help="a dump this script wrote")
    a = ap.parse_args()
    dump = json.load(open(a.src)) if a.src else read_live(a.turns)
    with tempfile.TemporaryDirectory(prefix="m724-") as tmp:
        rows = [rebuild_one(dump, req, pathlib.Path(tmp)) for req in dump["requests"]]
    n = len(rows)
    tails = sum(r["tail_match"] for r in rows)
    system = sum(r["system_match"] for r in rows)
    body = sum(r["body_match"] for r in rows)
    exact = n > 0 and system == n and body == n
    for r in rows:
        print(live_shape.figure(
            f"{r['ts']} {r['run_id']} messages {r['live_messages']}/{r['rebuilt_messages']} "
            f"tail {'=' if r['tail_match'] else 'x'} system {'=' if r['system_match'] else 'x'} "
            f"body {'=' if r['body_match'] else 'x'}", r["system_match"] and r["body_match"]))
    print(live_shape.figure(f"tail messages (recent lines as messages): {tails} of {n}", exact))
    print(live_shape.figure(f"system sha: {system} of {n}", exact))
    print(live_shape.figure(f"whole-body sha: {body} of {n}", exact))
    pathlib.Path(a.out).write_text(json.dumps({"rows": rows, "n": n, "tail": tails,
                                               "system": system, "body": body}, indent=1))


if __name__ == "__main__":
    main()
