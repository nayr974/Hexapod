"""BRIEF 728's bench, step 1: the week's agenda items and what they rest on, read-only.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

Reads gx10-1's store READ-ONLY (`mode=ro`, `query_only`) through ONE
`ssh ryan@192.168.88.1 'timeout 180 python3 -'` call, plus the live engine's
argv for Tier A's port and served name (`/proc/<pid>/cmdline`, never environ).
Nothing on gx10-1 is written.

What it reads, the last seven days by the box's own clock:
  * `agenda.created` rows by origin, and the rows that name what each item
    was: a topic's key on its own row, a curiosity's on `agenda.source_closed`,
    a notice's `mind.notice` row, a connect's `subconscious.thought` row;
  * every `state` row (the curiosity rows, the goals and their findings, the
    day boundary), the `memory` ledger (facts recall reads) and the goals'
    lookups, as 645's dump does;
  * every turn of the live session `reachy` (his and the robot's), so a
    bench copy holds what recall and 715's check search;
  * the newest reply request on `reachy` (724's `turn_request` row): its
    sampling and its word list, the live sampling the bench sends.

Usage: dump.py OUT.json
"""
import json
import subprocess
import sys

REMOTE = r'''
import json, os, sqlite3, sys
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True,
                    timeout=60)
c.row_factory = sqlite3.Row
c.execute("pragma query_only=1")
now = c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0]
since = c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now','-7 days')").fetchone()[0]
def rows(sql, args=()):
    return [dict(r) for r in c.execute(sql, args)]
created = rows("select id, ts, json from ledger where source='social' and ts > ? and "
               "json_extract(json,'$.event')='agenda.created'", (since,))
closed = rows("select id, ts, json from ledger where source='social' and ts > ? and "
              "json_extract(json,'$.event')='agenda.source_closed'", (since,))
raised = rows("select id, ts, json from ledger where source='social' and ts > ? and "
              "json_extract(json,'$.event')='agenda.raised'", (since,))
notices = rows("select id, ts, json from ledger where ts > ? and "
               "json_extract(json,'$.event')='mind.notice' and "
               "json_extract(json,'$.outcome')='item'", (since,))
thoughts = rows("select id, ts, json from ledger where source='appraiser' and ts > ? and "
                "json_extract(json,'$.event')='subconscious.thought' and "
                "json_extract(json,'$.kind')='connect'", (since,))
state = [tuple(x) for x in c.execute("select key, ts, updated_at, writer, json from state")]
ledger = [tuple(x) for x in c.execute(
    "select id, ts, writer, source, json from ledger where source='memory'")]
for src in ("becoming", "route"):
    for ev in ("goals.lookup", "curiosity.finding"):
        ledger += [tuple(x) for x in c.execute(
            "select id, ts, writer, source, json from ledger where source=? and "
            "json_extract(json, '$.event')=?", (src, ev))]
turns = rows("select * from turns where session_id='reachy' order by id")
live = {}
for r in c.execute("select id, ts, json from ledger where source='gateway' and "
                   "json_extract(json, '$.event')='turn_request' order by id desc limit 600"):
    q = json.loads(r["json"])
    if q.get("session_id") == "reachy" and int(q.get("request_index") or 0) == 1:
        live = {"ledger_id": r["id"], "ts": r["ts"], "sampling": q.get("sampling"),
                "temperature": q.get("temperature"), "max_tokens": q.get("max_tokens"),
                "thinking": q.get("thinking"), "priority": q.get("priority"),
                "word_bias": q.get("word_bias"), "trigger": q.get("trigger"),
                "run_id": q.get("run_id")}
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
json.dump({"read_at": now, "since": since, "tier_a": argv, "created": created,
           "closed": closed, "raised": raised, "notices": notices, "thoughts": thoughts,
           "state": state, "ledger": ledger, "turns": turns, "live_request": live},
          sys.stdout)
'''


def main() -> None:
    out = sys.argv[1]
    got = subprocess.run(["ssh", "ryan@192.168.88.1", "timeout 180 python3 -"], input=REMOTE,
                         capture_output=True, text=True, timeout=240)
    if got.returncode != 0:
        sys.exit(f"dump failed ({got.returncode}): {got.stderr[-2000:]}")
    data = json.loads(got.stdout)
    with open(out, "w") as fh:
        json.dump(data, fh)
    print("read_at", data["read_at"], "tier_a", data["tier_a"],
          {k: len(data[k]) for k in ("created", "closed", "raised", "notices", "thoughts",
                                     "state", "ledger", "turns")},
          "live request", (data.get("live_request") or {}).get("ts"),
          (data.get("live_request") or {}).get("trigger"))


if __name__ == "__main__":
    main()
