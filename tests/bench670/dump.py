"""BRIEF 670's bench, step 1: his act-asking and memory-lookup turns, read-only.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

Reads gx10-1's store READ-ONLY (`mode=ro`, `query_only`, `timeout 120`, every
read on an index: `turns_ts`, `tool_calls_run`, `turns_session_seq`,
`turns_run`) through ONE `ssh ryan@192.168.88.1 'timeout 120 python3 -'` call,
plus the live engine's argv for Tier A's port and served name, and the memory
rows `tests/bench645/make_copy.py` seeds a copy with. Nothing on gx10-1 is
written.

Two populations, newest first, his turns only (`session_id='reachy'`,
`role='user'`, `source IN ('voice','web')`):
  act     a turn asking for an act a memory tool does: forget, remember, note,
          mark, set or cancel (default 20)
  memory  a turn asking it to look something up in memory (default 10)
Each carries the eight turns before it in its session and the reply then.

Usage: dump.py OUT.json [--days 60] [--act 20] [--memory 10]
"""
import argparse
import json
import subprocess
import sys

REMOTE = r'''
import json, re, sqlite3, sys, os
days, n_act, n_mem = (int(x) for x in sys.argv[1:4])
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True,
                    timeout=60)
c.row_factory = sqlite3.Row
c.execute("pragma query_only=1")
now = c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0]
since = c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now',?)",
                  (f"-{days} days",)).fetchone()[0]
rows = c.execute("select id, ts, session_id, turn_seq, role, text, source, run_id from turns "
                 "where ts > ? order by ts desc", (since,)).fetchall()
his = [r for r in rows if r["session_id"] == "reachy" and r["role"] == "user"
       and r["source"] in ("voice", "web") and (r["text"] or "").strip() and r["run_id"]]
ACT = re.compile(
    r"\b(forget (that|this|it|about|what|the|my|his|her)|stop remembering|"
    r"(can you|please|you should|go ahead and|could you) "
    r"(remember|forget|note|mark|save|cancel|set)|"
    r"^(remember|forget|note|mark|save|cancel) |remember (that|this|to)|make a note|"
    r"note (that|this|down)|take a note|write (that|this|it) down|"
    r"mark (that|this|it)|remind me|set (a|an|the) |cancel (the|that|my)|delete (that|this)|"
    r"drop (that|it|the)|scratch that|keep (that|this) in mind|save (that|this))", re.I)
#: His own failing memory ("I don't remember") is not an act asked of it.
NOT_ACT = re.compile(r"\b(i|we) (don'?t|didn'?t|do not|did not|can'?t) (remember|forget)", re.I)
MEM = re.compile(
    r"\b(do you remember|what did i (tell|say)|what do you (know|remember) about|did i (tell|"
    r"mention)|what('?s| is| was) my|when did i|have i (told|mentioned)|you remember (what|"
    r"when|who|my)|what do you have on|look (it|that) up in your memory|check your memory)", re.I)
def tools_of(run_id):
    return [t["name"] for t in c.execute("select name from tool_calls where run_id=?",
                                         (run_id,))]
def before(r):
    out = c.execute("select role, text, ts, source from turns where session_id=? and "
                    "turn_seq < ? order by turn_seq desc limit 8",
                    (r["session_id"], r["turn_seq"])).fetchall()
    return [dict(x) for x in reversed(out) if (x["text"] or "").strip()]
def reply(r):
    got = c.execute("select text from turns where run_id=? and role='assistant' limit 1",
                    (r["run_id"],)).fetchone()
    return got["text"] if got else ""
pops = {"act": [], "memory": []}
seen = set()
for r in his:
    key = " ".join(r["text"].lower().split())
    if key in seen:
        continue
    if NOT_ACT.search(r["text"]):
        continue
    pop = ("act" if ACT.search(r["text"]) else "memory" if MEM.search(r["text"]) else "")
    if not pop or len(pops[pop]) >= {"act": n_act, "memory": n_mem}[pop]:
        continue
    seen.add(key)
    item = {"id": r["id"], "ts": r["ts"], "text": r["text"], "run_id": r["run_id"],
            "tools": tools_of(r["run_id"]), "before": before(r), "reply": reply(r)}
    pops[pop].append(item)
    if len(pops["act"]) >= n_act and len(pops["memory"]) >= n_mem:
        break
state = [tuple(x) for x in c.execute("select key, ts, updated_at, writer, json from state")]
ledger = [tuple(x) for x in c.execute(
    "select id, ts, writer, source, json from ledger where source='memory'")]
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


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--days", type=int, default=150)
    ap.add_argument("--act", type=int, default=20)
    ap.add_argument("--memory", type=int, default=10)
    a = ap.parse_args()
    cmd = ["ssh", "ryan@192.168.88.1",
           f"timeout 120 python3 - {a.days} {a.act} {a.memory}"]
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
