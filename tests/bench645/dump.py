"""BRIEF 645's bench, step 1: the turns and the memory rows, read-only.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

Reads gx10-1's store READ-ONLY (`mode=ro`, `query_only`, `timeout 120`, every
read on an index: `turns_ts`, `tool_calls_run`, `turns_session_seq`,
`ledger_source_ts`, `ledger_source_event_id`) through ONE
`ssh ryan@192.168.88.1 'timeout 120 python3 -'` call, plus the live engine's
argv for Tier A's port and served name (spec section 10, CLAUDE.md "Tier A's
port comes from the live argv"). Nothing on gx10-1 is written.

The three populations of spec section 10, newest first, his turns only
(`session_id='reachy'`, `role='user'`, `source IN ('voice','web')`):
  search    a turn whose run made a `web_search` call       (default 40)
  ordinary  a turn of four words or more whose run made no tool call (40)
  followup  a turn of eight words or fewer leaning on what came before
            (a pronoun or a deictic), whose run made no web search (20)
Each carries the eight turns before it in its session, the reply the robot
gave, and (BRIEF 724) `history`: every row of the session since the day
boundary that held at the turn, with its own id and columns, its runs' tool
calls, the speaker bindings and the gateway rows the history reader reads,
and that boundary -- what `live_shape.seed_turn` seeds, so the bench sends
the history the robot sent.

BRIEF 660: `--turns-of RUN.jsonl` dumps the SAME populations an earlier run
replayed (its rows' `population`, `i` and `turn_id`, in that order), each turn
read by its id (the primary key), so a corrected bench is run on the turns the
earlier one was.

Usage: dump.py OUT.json [--days 30] [--search 40] [--ordinary 40] [--followup 20]
       dump.py OUT.json --turns-of RUN.jsonl
       dump.py OUT.json --dry      (a synthetic dump, no ssh, for the dry run)
"""
import argparse
import json
import subprocess
import sys

REMOTE = r'''
import json, re, sqlite3, sys, os
days, n_search, n_ord, n_follow = (int(x) for x in sys.argv[1:5])
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True,
                    timeout=60)
c.row_factory = sqlite3.Row
try:
    c.execute("pragma query_only=1")
except Exception as exc:
    print("pragma:", exc, file=sys.stderr)
now = c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0]
since = c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now',?)",
                  (f"-{days} days",)).fetchone()[0]
rows = c.execute("select id, ts, session_id, turn_seq, role, text, source, run_id from turns "
                 "where ts > ? order by ts desc", (since,)).fetchall()
his = [r for r in rows if r["session_id"] == "reachy" and r["role"] == "user"
       and r["source"] in ("voice", "web") and (r["text"] or "").strip() and r["run_id"]]
LEAN = re.compile(r"\b(it|that|those|these|this|they|them|he|she|him|her|there|one)\b", re.I)
def tools_of(run_id):
    return [t["name"] for t in c.execute("select name from tool_calls where run_id=?",
                                         (run_id,))]
def before(r):
    out = c.execute("select role, text, ts, source from turns where session_id=? and "
                    "turn_seq < ? order by turn_seq desc limit 8",
                    (r["session_id"], r["turn_seq"])).fetchall()
    return [dict(x) for x in reversed(out) if (x["text"] or "").strip()]
#: BRIEF 724 (a): the day's history as the reader took it -- every row of the
#: session since the boundary that held at the turn, with its own id, and what
#: the reader reads beside them. The boundary is the live row's when the turn
#: is after it, else the row's own instant k days earlier and the highest turn
#: id before it (`turns_ts`), as `Store.day_boundary` computes it.
import datetime as _dt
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
def reply(r):
    got = c.execute("select text from turns where run_id=? and role='assistant' limit 1",
                    (r["run_id"],)).fetchone()
    return got["text"] if got else ""
pops = {"search": [], "ordinary": [], "followup": []}
wanted = json.loads(sys.argv[5]) if len(sys.argv) > 5 else None
if wanted is not None:
    his = []
    for pop, ids in wanted.items():
        for tid in ids:
            got = c.execute("select id, ts, session_id, turn_seq, role, text, source, run_id "
                            "from turns where id=?", (int(tid),)).fetchone()
            if got is None:
                print("no turn", tid, file=sys.stderr)
                continue
            r = got
            item = {"id": r["id"], "ts": r["ts"], "text": r["text"], "run_id": r["run_id"],
                    "tools": tools_of(r["run_id"]) if r["run_id"] else []}
            item["before"] = before(r)
            item["history"] = history(r)
            item["reply"] = reply(r) if r["run_id"] else ""
            pops.setdefault(pop, []).append(item)
for r in his:
    words = len(r["text"].split())
    names = tools_of(r["run_id"])
    item = {"id": r["id"], "ts": r["ts"], "text": r["text"], "run_id": r["run_id"],
            "tools": names}
    if "web_search" in names and len(pops["search"]) < n_search:
        pops["search"].append(item)
    elif not names and words >= 4 and len(pops["ordinary"]) < n_ord:
        pops["ordinary"].append(item)
    elif ("web_search" not in names and words <= 8 and LEAN.search(r["text"])
          and len(pops["followup"]) < n_follow):
        pops["followup"].append(item)
    else:
        continue
    item["before"] = before(r)
    item["history"] = history(r)
    item["reply"] = reply(r)
    if all(len(pops[k]) >= n for k, n in (("search", n_search), ("ordinary", n_ord),
                                           ("followup", n_follow))):
        break
state = [tuple(x) for x in c.execute("select key, ts, updated_at, writer, json from state")]
ledger = [tuple(x) for x in c.execute(
    "select id, ts, writer, source, json from ledger where source='memory'")]
for src in ("becoming", "route"):
    for ev in ("goals.lookup", "curiosity.finding"):
        ledger += [tuple(x) for x in c.execute(
            "select id, ts, writer, source, json from ledger where source=? and "
            "json_extract(json, '$.event')=?", (src, ev))]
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
json.dump({"read_at": now, "since": since, "tier_a": argv, "populations": pops,
           "state": state, "ledger": ledger}, sys.stdout)
'''


def dry(out: str) -> None:
    """A synthetic dump for the dry run: no store read, no ssh."""
    def item(i, text, reply, before=()):
        return {"id": i, "ts": f"t{i}", "text": text, "run_id": f"rdry{i}", "tools": [],
                "reply": reply, "before": [{"role": r, "text": t, "ts": f"t{i}b{k}",
                                            "source": "voice"}
                                           for k, (r, t) in enumerate(before)]}
    pops = {
        "search": [item(1, "What's the weather for the ridge hike tomorrow?",
                        "Let me check. Rain from noon, so start early."),
                   item(2, "When is high tide at Brighton today?",
                        "High tide is about four this afternoon.")],
        "ordinary": [item(3, "I had a good day at work today, honestly.",
                          "That's lovely to hear. What made it good?")],
        "followup": [item(4, "How long did that take?", "About six hours, I think.",
                          before=[("user", "We played Twilight Imperium on Saturday."),
                                  ("assistant", "That sounds like a marathon.")])],
    }
    state = [("fact.ryan.event.twilight-imperium", "t0", "t0", "dry",
              json.dumps({"who": "ryan", "kind": "event", "text":
                          "Ryan played Twilight Imperium on Saturday for six hours"}))]
    with open(out, "w") as fh:
        json.dump({"read_at": "dry", "since": "dry", "tier_a": {"--port": "dry",
                   "--served-model-name": "dry"}, "populations": pops, "state": state,
                   "ledger": []}, fh)
    print("dry dump:", {k: len(v) for k, v in pops.items()})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--search", type=int, default=40)
    ap.add_argument("--ordinary", type=int, default=40)
    ap.add_argument("--followup", type=int, default=20)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--turns-of", default="", help="an earlier run's JSONL: its turns")
    a = ap.parse_args()
    if a.dry:
        dry(a.out)
        return
    remote = f"timeout 120 python3 - {a.days} {a.search} {a.ordinary} {a.followup}"
    if a.turns_of:
        wanted: dict = {}
        rows = [json.loads(line) for line in open(a.turns_of) if line.strip()]
        for row in sorted(rows, key=lambda r: (r["population"], int(r["i"]))):
            ids = wanted.setdefault(row["population"], [])
            if int(row["turn_id"]) not in ids:
                ids.append(int(row["turn_id"]))
        #: Digits, commas and brackets only, single-quoted for the remote shell.
        arg = json.dumps(wanted, separators=(",", ":"))
        remote += f" '{arg}'"
    cmd = ["ssh", "ryan@192.168.88.1", remote]
    got = subprocess.run(cmd, input=REMOTE, capture_output=True, text=True, timeout=180)
    if got.returncode != 0:
        sys.exit(f"dump failed ({got.returncode}): {got.stderr[-2000:]}")
    data = json.loads(got.stdout)
    with open(a.out, "w") as fh:
        json.dump(data, fh)
    print("read_at", data["read_at"], "tier_a", data["tier_a"],
          {k: len(v) for k, v in data["populations"].items()},
          "state", len(data["state"]), "ledger", len(data["ledger"]))


if __name__ == "__main__":
    main()
