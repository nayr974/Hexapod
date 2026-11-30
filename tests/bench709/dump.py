"""BRIEF 709's bench, step 1: his voice turns, read-only, and the three
populations (twenty lively by the engagement row, twenty ordinary, twenty
with a tool call).

A harness, not a test (no `test_` prefix, so pytest does not collect it).

Reads gx10-1's store READ-ONLY (`mode=ro`, `query_only`, `timeout 120`, every
read on an index: `turns_ts`, `turns_run`, `turns_session_seq`,
`tool_calls_run`, `ledger_source_ts`) through ONE `ssh ryan@192.168.88.1
'timeout 120 python3 -'` call, plus the live engine's argv for Tier A's port
and served name (645's `dump.py` does the same). Nothing on gx10-1 is written.

What it reads, beside 645's memory rows (all `state`, the `memory` ledger and
the findings, which `tests/bench645/make_copy.py` seeds each turn's as-of copy
from):

  * his turns (`session_id='reachy'`, `role='user'`, `source='voice'`) since
    the first `social.engagement` row (632's level did not exist before), each
    with the eight turns before it, every assistant row of its run (the reply
    as he heard it, in order: the first leg and the second), and its run's
    `tool_calls` rows (name, arguments, result, error): the second leg's stub;
  * every `social.engagement` row since then (`ts`, who, move, level, trace,
    momentum), so the state of the talk at each turn's instant is rebuilt
    locally by `mind.engagement.talk_state` (the row before the turn: the
    move his turn itself makes is written after its reply is built).

Selection, newest first, locally: `tool` a turn whose run made a tool call;
`lively` a turn with no tool call whose talk was lively at its instant;
`ordinary` one with no tool call whose talk was ordinary (not brief), of
three words or more (so a "yeah" is not a reply to measure).

Usage: dump.py OUT.json [--per 20]
"""
import argparse
import bisect
import json
import subprocess
import sys

REMOTE = r'''
import json, sqlite3, sys, os
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True,
                    timeout=60)
c.row_factory = sqlite3.Row
c.execute("pragma query_only=1")
now = c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0]
eng = [dict(ts=r["ts"], row=json.loads(r["json"])) for r in c.execute(
    "select ts, json from ledger where source='social' and ts > '2026-11-29' "
    "and json_extract(json, '$.event')='social.engagement' order by ts")]
since = eng[0]["ts"] if eng else now
rows = c.execute("select id, ts, session_id, turn_seq, role, text, source, run_id from turns "
                 "where ts > ? order by ts desc", (since,)).fetchall()
his = [r for r in rows if r["session_id"] == "reachy" and r["role"] == "user"
       and r["source"] == "voice" and (r["text"] or "").strip() and r["run_id"]]
turns = []
for r in his:
    calls = [dict(name=t["name"], arguments=t["arguments"], result=t["result"],
                  error=t["error"], ms=t["ms"])
             for t in c.execute("select name, arguments, result, error, ms from tool_calls "
                                "where run_id=? order by id", (r["run_id"],))]
    before = c.execute("select role, text, ts, source from turns where session_id=? and "
                       "turn_seq < ? order by turn_seq desc limit 8",
                       (r["session_id"], r["turn_seq"])).fetchall()
    said = [dict(text=x["text"], ts=x["ts"]) for x in c.execute(
        "select text, ts from turns where run_id=? and role='assistant' order by id",
        (r["run_id"],))]
    turns.append({"id": r["id"], "ts": r["ts"], "text": r["text"], "run_id": r["run_id"],
                  "tools": [x["name"] for x in calls], "calls": calls,
                  "before": [dict(x) for x in reversed(before) if (x["text"] or "").strip()],
                  "reply": said[0]["text"] if said else "", "said": said})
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
json.dump({"read_at": now, "since": since, "tier_a": argv, "turns": turns,
           "engagement": eng, "state": state, "ledger": ledger}, sys.stdout)
'''


def epoch(ts: str) -> float:
    from mind.common import epoch as _epoch

    return float(_epoch(ts))


def talk_at(eng: list, stamps: list, at: float) -> tuple[str, dict | None]:
    """The state of the talk at `at`, from the newest engagement row before it."""
    from mind import engagement

    k = bisect.bisect_left(stamps, at) - 1
    if k < 0:
        return engagement.TALK_ORDINARY, None
    row = eng[k]["row"]
    who = str(row.get("who") or "")
    entry = {"level": float(row.get("level") or 0.0), "at": stamps[k],
             "trace": float(row.get("trace") or 0.0),
             "momentum": float(row.get("momentum") or 0.0),
             "last_kind": str(row.get("move") or "")}
    state = engagement.fresh()
    state["current"] = who
    state["people"] = {who: entry}
    return engagement.talk_state(state, at), {"who": who, **entry,
                                              "age_s": round(at - stamps[k], 3)}


def select(data: dict, per: int) -> dict:
    eng = sorted(data["engagement"], key=lambda e: epoch(e["row"].get("ts") or e["ts"]))
    stamps = [epoch(e["row"].get("ts") or e["ts"]) for e in eng]
    pops: dict = {"lively": [], "ordinary": [], "tool": []}
    for item in data["turns"]:
        at = epoch(item["ts"])
        talk, row = talk_at(eng, stamps, at)
        item["talk"], item["engagement_row"] = talk, row
        if item["tools"]:
            pop = "tool"
        elif talk == "lively":
            pop = "lively"
        elif talk == "ordinary" and len(item["text"].split()) >= 3:
            pop = "ordinary"
        else:
            continue
        if len(pops[pop]) < per:
            pops[pop].append(item)
    return pops


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--per", type=int, default=20)
    ap.add_argument("--raw", default="", help="a raw dump already read: select only")
    a = ap.parse_args()
    if a.raw:
        data = json.load(open(a.raw))
    else:
        got = subprocess.run(["ssh", "ryan@192.168.88.1", "timeout 120 python3 -"],
                             input=REMOTE, capture_output=True, text=True, timeout=180)
        if got.returncode != 0:
            sys.exit(f"dump failed ({got.returncode}): {got.stderr[-2000:]}")
        data = json.loads(got.stdout)
    data["populations"] = select(data, a.per)
    with open(a.out, "w") as fh:
        json.dump(data, fh)
    print("read_at", data["read_at"], "since", data["since"], "tier_a", data["tier_a"],
          "his turns", len(data["turns"]),
          {k: len(v) for k, v in data["populations"].items()},
          "state", len(data["state"]), "ledger", len(data["ledger"]))


if __name__ == "__main__":
    main()
