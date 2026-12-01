"""BRIEF 718's bench, step 1: eighty of his recent turns as sent, read-only.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

Four populations of twenty, newest first (brief 718: "twenty each: ordinary,
lively, with a tool call, presence wakes"):

  lively    his voice turn, no tool call, the talk lively at its instant by the
            engagement row (709's `talk_at`, the newest `social.engagement`
            row before the turn)
  ordinary  his voice turn, no tool call, the talk ordinary, three words or more
  tool      his voice turn whose run called a tool (its calls kept: the stub
            answers the second leg with what the live run got)
  presence  an arrival wake (`[camera-presence] <name> just arrived.`) on the
            live session, its run calling no tool (the briefing arrivals are
            left out: their directive is not the arrival's and is not stored)

Two reads of gx10-1's store, READ-ONLY (`mode=ro`, `query_only`, `timeout
120`), each one `ssh ryan@192.168.88.1 'timeout 120 python3 -'`; nothing on
gx10-1 is written. The first is 709's (his turns, the engagement rows, the
memory rows `make_copy.build_copy` seeds, the live engine's argv) plus the
presence wakes, the newest live reply request's sampling and word bias, and
the tool list it offered (724's `prompt_text` by `tools_sha`). The second,
for the eighty chosen only, is BRIEF 724's `history`: every row of the
session since the day boundary that held at the turn, with its own id and
columns, its runs' tool calls, the speaker bindings and the gateway rows the
history reader reads (`tests/bench645/dump.py`'s `history`, the same code).

Usage: dump.py OUT.json [--per 20] [--since 2026-11-25] [--presence-ids ID,ID,...]
"""
import argparse
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bench709"))

import dump as d709  # noqa: E402

FIRST = r'''
import json, sqlite3, sys, os
since_presence = sys.argv[1]
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True,
                    timeout=60)
c.row_factory = sqlite3.Row
c.execute("pragma query_only=1")
now = c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0]
eng = [dict(ts=r["ts"], row=json.loads(r["json"])) for r in c.execute(
    "select ts, json from ledger where source='social' and ts > '2026-11-29' "
    "and json_extract(json, '$.event')='social.engagement' order by ts")]
since = eng[0]["ts"] if eng else now
def calls_of(run):
    return [dict(name=t["name"], arguments=t["arguments"], result=t["result"],
                 error=t["error"], ms=t["ms"])
            for t in c.execute("select name, arguments, result, error, ms from tool_calls "
                               "where run_id=? order by id", (run,))]
def said_of(run):
    return [dict(text=x["text"], ts=x["ts"], speech_outcome=x["speech_outcome"])
            for x in c.execute("select text, ts, speech_outcome from turns where run_id=? "
                               "and role='assistant' order by id", (run,))]
rows = c.execute("select id, ts, session_id, turn_seq, role, text, source, run_id from turns "
                 "where ts > ? order by ts desc", (min(since, since_presence),)).fetchall()
turns, presence = [], []
for r in rows:
    if r["session_id"] != "reachy" or r["role"] != "user" or not r["run_id"]:
        continue
    if r["source"] == "voice" and (r["text"] or "").strip() and r["ts"] > since:
        calls = calls_of(r["run_id"])
        said = said_of(r["run_id"])
        turns.append({"id": r["id"], "ts": r["ts"], "text": r["text"], "run_id": r["run_id"],
                      "tools": [x["name"] for x in calls], "calls": calls,
                      "reply": said[0]["text"] if said else "", "said": said})
    elif r["source"] == "presence" and (r["text"] or "").startswith("[camera-presence]") \
            and " just arrived." in (r["text"] or ""):
        calls = calls_of(r["run_id"])
        said = said_of(r["run_id"])
        presence.append({"id": r["id"], "ts": r["ts"], "text": r["text"],
                         "run_id": r["run_id"], "tools": [x["name"] for x in calls],
                         "calls": calls, "reply": said[0]["text"] if said else "",
                         "said": said})
state = [tuple(x) for x in c.execute("select key, ts, updated_at, writer, json from state")]
ledger = [tuple(x) for x in c.execute(
    "select id, ts, writer, source, json from ledger where source='memory'")]
for src in ("becoming", "route"):
    for ev in ("goals.lookup", "curiosity.finding"):
        ledger += [tuple(x) for x in c.execute(
            "select id, ts, writer, source, json from ledger where source=? and "
            "json_extract(json, '$.event')=?", (src, ev))]
#: the newest live reply request (724's row): its sampling and its tools
live = {}
for r in c.execute("select id, ts, json from ledger where source='gateway' and "
                   "json_extract(json, '$.event')='turn_request' order by id desc limit 400"):
    q = json.loads(r["json"])
    if q.get("session_id") == "reachy" and int(q.get("request_index") or 0) == 1:
        live = {"ledger_id": r["id"], "ts": r["ts"], "sampling": q.get("sampling"),
                "temperature": q.get("temperature"), "max_tokens": q.get("max_tokens"),
                "thinking": q.get("thinking"), "priority": q.get("priority"),
                "word_bias": q.get("word_bias"), "tools_sha": q.get("tools_sha"),
                "system_sha": q.get("system_sha")}
        break
for r in c.execute("select json from ledger where source='gateway' and "
                   "json_extract(json, '$.event')='prompt_text' order by id desc limit 400"):
    q = json.loads(r["json"])
    if live and q.get("sha") == live.get("tools_sha"):
        live["tools"] = q.get("text")
        break
argv = {}
for pid in os.listdir("/proc"):
    if not pid.isdigit():
        continue
    try:
        args = open(f"/proc/{pid}/cmdline", "rb").read().split(b"\0")
    except OSError:
        continue
    args = [a.decode(errors="replace") for a in args if a]
    if len(args) > 2 and args[1].endswith("vllm") and args[2] == "serve":
        for flag in ("--port", "--served-model-name"):
            if flag in args:
                argv[flag] = args[args.index(flag) + 1]
        argv["pid"] = int(pid)
        break
json.dump({"read_at": now, "since": since, "tier_a": argv, "turns": turns,
           "presence": presence, "engagement": eng, "state": state, "ledger": ledger,
           "live_request": live}, sys.stdout)
'''

#: 724's `history`, the code of `tests/bench645/dump.py`, for named turn ids.
SECOND = r'''
import json, sqlite3, sys
import datetime as _dt
ids = [int(x) for x in sys.argv[1].split(",") if x]
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True,
                    timeout=60)
c.row_factory = sqlite3.Row
c.execute("pragma query_only=1")
_b = c.execute("select json from state where key='day_boundary'").fetchone()
_b = json.loads(_b[0]) if _b else {"at": "1970-01-01T00:00:00.000Z", "boundary_seq": 0}
def _iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"
def boundary_for(ts):
    at = _dt.datetime.fromisoformat(str(_b["at"]).replace("Z", "+00:00"))
    t = _dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    if t >= at:
        return int(_b.get("boundary_seq") or 0), str(_b["at"])
    k = -((t - at) // _dt.timedelta(days=1))
    inst = _iso(at - _dt.timedelta(days=k))
    seq = c.execute("select max(id) from turns where ts < ?", (inst,)).fetchone()[0]
    return int(seq or 0), inst
def history(r):
    seq, at = boundary_for(r["ts"])
    rows = [dict(x) for x in c.execute("select * from turns where id > ? and id < ?",
                                       (seq, r["id"])) if x["session_id"] == r["session_id"]]
    runs = sorted({x["run_id"] for x in rows if x["run_id"] and x["role"] == "assistant"})
    calls = []
    for run in runs:
        calls += [dict(x) for x in c.execute("select * from tool_calls where run_id=?", (run,))]
    binds = []
    for x in rows:
        if x["role"] == "user" and x["speaker"] and x["speaker_epoch"] and \
                x["turn_seq"] is not None:
            key = f'{x["speaker_epoch"]}:{x["turn_seq"]}:{x["speaker"]}'
            binds += [dict(y) for y in c.execute(
                "select * from speaker_bindings where key=?", (key,))]
    floor = c.execute("select id from ledger where source='gateway' and ts >= ? "
                      "order by ts asc limit 1", (at,)).fetchone()
    gw = []
    for ev in ("speech_outcome_set", "overheard.during_track"):
        gw += [dict(x) for x in c.execute(
            "select id, ts, writer, source, json from ledger where source='gateway' and "
            "json_extract(json, '$.event')=? and id >= ? and ts < ?",
            (ev, int(floor[0]) if floor else 0, r["ts"]))]
    return {"boundary_seq": seq, "boundary_at": at, "turns": rows, "tool_calls": calls,
            "speaker_bindings": binds, "ledger": gw}
out = {}
for i in ids:
    r = c.execute("select * from turns where id=?", (i,)).fetchone()
    if r is not None:
        out[str(i)] = history(r)
json.dump(out, sys.stdout, default=str)
'''


def remote(script: str, *args: str) -> dict:
    cmd = ["ssh", "ryan@192.168.88.1", "timeout 120 python3 - " + " ".join(args)]
    got = subprocess.run(cmd, input=script, capture_output=True, text=True, timeout=180)
    if got.returncode != 0:
        sys.exit(f"read failed ({got.returncode}): {got.stderr[-2000:]}")
    return json.loads(got.stdout)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--per", type=int, default=20)
    ap.add_argument("--since", default="2026-11-25", help="the presence wakes' window")
    ap.add_argument("--presence-ids", default="",
                    help="comma list: these arrival wakes, in this order, and no other population")
    ap.add_argument("--turn-ids", default="",
                    help="POP:ID,...: these voice turns of his, each under its population, "
                         "its talk read at its instant; no other population")
    a = ap.parse_args()
    data = remote(FIRST, a.since)
    pops = d709.select(data, a.per)
    presence = []
    if a.presence_ids:
        #: Planning's 718 re-run: the arrival wakes the first bench replayed.
        by_id = {int(x["id"]): x for x in data["presence"]}
        pops = {"presence": [by_id[int(i)] for i in a.presence_ids.split(",")]}
    if a.turn_ids:
        #: Planning's 718 ruling (3): the five turns of the remember_fact read.
        eng = sorted(data["engagement"], key=lambda e: d709.epoch(e["row"].get("ts") or e["ts"]))
        stamps = [d709.epoch(e["row"].get("ts") or e["ts"]) for e in eng]
        by_id = {int(x["id"]): x for x in data["turns"]}
        pops = {}
        for spec in a.turn_ids.split(","):
            pop, _, ident = spec.partition(":")
            item = by_id[int(ident)]
            item["talk"], item["engagement_row"] = d709.talk_at(eng, stamps,
                                                                d709.epoch(item["ts"]))
            pops.setdefault(pop, []).append(item)
    for item in (() if a.presence_ids or a.turn_ids else data["presence"]):
        words = len((item.get("reply") or "").split())
        if item["tools"] or words > 40 or not item.get("reply"):
            continue
        presence.append(item)
        if len(presence) >= a.per:
            break
    if not a.presence_ids and not a.turn_ids:
        pops["presence"] = presence
    ids = [str(item["id"]) for items in pops.values() for item in items]
    hist = remote(SECOND, ",".join(ids))
    for items in pops.values():
        for item in items:
            item["history"] = hist.get(str(item["id"]))
    data["populations"] = pops
    with open(a.out, "w") as fh:
        json.dump(data, fh)
    print("read_at", data["read_at"], "tier_a", data["tier_a"],
          {k: len(v) for k, v in pops.items()},
          "live request", (data.get("live_request") or {}).get("ts"),
          "tools", len(json.loads(data["live_request"]["tools"])
                       if isinstance((data.get("live_request") or {}).get("tools"), str)
                       else (data.get("live_request") or {}).get("tools") or []))


if __name__ == "__main__":
    main()
