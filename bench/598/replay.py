# BRIEF 598 replay, read-only on gx10-1: ssh ryan@192.168.88.1 'python3 -' < bench/598/replay.py
# The 21 clause-0 TTS first bytes over 1.5 s on reachy since 11-17 (596's read, before 2026-11-22T23:34Z),
# each overlapping Tier B call classed by whether it waits (596's list) and whether it began inside a
# 598 reply window [the reply run's PENDING row, its last audio], not chained to a call begun before it.
import sqlite3, json, datetime as dt
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
def ep(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
def J(x):
    j = json.loads(x)
    return json.loads(j) if isinstance(j, str) else j
print("turns cols", [r[1] for r in c.execute("pragma table_info(turns)")])
SINCE = "2026-11-17"
REPLY_SOURCES = {"voice", "web", "presence", "social", "iv_proposal_deliver"}
# Tier B calls: start = ts - total_ms (ts is written at the call's end)
calls = []
for ts, js in c.execute("select ts, json from ledger where source='model_gateway' and ts>=?", (SINCE,)):
    j = J(js)
    if j.get("tier") != "b":
        continue
    end = ep(ts); start = end - float(j.get("total_ms") or 0) / 1000.0
    calls.append((start, end, j.get("priority"), json.dumps(j.get("tags") or {}, sort_keys=True), j.get("method")))
print("tier b calls", len(calls))
# runs: start (PENDING) and source of the user turn
run_start = {}
for rid, ts in c.execute("select run_id, min(ts) from runs where ts>=? and session_id='reachy' and state='PENDING' group by run_id", (SINCE,)):
    run_start[rid] = ep(ts)
src = {}
for rid, s in c.execute("select run_id, source from turns where ts>=? and session_id='reachy' and role='user'", (SINCE,)):
    src[rid] = s
# replies: tts_trace clause 0
replies = []
for ts, js in c.execute("select ts, json from ledger where ts>=? and json_extract(json,'$.event')='tts_trace' and json_extract(json,'$.session_id')='reachy'", (SINCE,)):
    j = json.loads(js)
    cl = (j.get("clauses") or [{}])[0]
    if cl.get("t_engine_first_byte_ms") is None or cl.get("t_request_ms") is None:
        continue
    t0 = ep(j["t0_ts"])
    req = t0 + cl["t_request_ms"] / 1000; fb = t0 + cl["t_engine_first_byte_ms"] / 1000
    last = t0 + float((j.get("totals") or {}).get("t_last_sent_ms") or cl["t_engine_first_byte_ms"]) / 1000
    replies.append(dict(run=j.get("run_id"), req=req, fb=fb, last=last, ms=(fb - req) * 1000))
print("replies", len(replies))
# reply windows of the new hold: [run start, last audio], for reply-triggered runs
windows = [(run_start[r["run"]], r["last"], r["run"]) for r in replies
           if r["run"] in run_start and (src.get(r["run"]) in REPLY_SOURCES or src.get(r["run"]) is None)]
READ_596 = ep("2026-11-22T23:34:00Z")
slow = [r for r in replies if r["ms"] > 1500 and r["req"] < READ_596]
print("slow before 596's read", len(slow))
# a camera call's own run: tool_calls row ending at about the gateway call's end
cams = [(ep(ts), rid, (ms or 0) / 1000) for ts, rid, ms in c.execute("select ts, run_id, ms from tool_calls where name='camera' and ts>=?", (SINCE,))]
sess = dict(c.execute("select run_id, session_id from runs where ts>=? group by run_id", (SINCE,)).fetchall())
WAITERS = {"mind.goal_step", "mind.goal_propose", "mind.eyes"}
def kind(k):
    tags = json.loads(k[3])
    if tags.get("tool") == "camera":
        #: Tier B looks are the inner life's (his turns look on Tier A, task 88)
        return "eyes/look", True
    return tags.get("consumer"), tags.get("consumer") in WAITERS
def win_of(t):
    got = [w for w in windows if w[0] <= t <= w[1]]
    return min(got, key=lambda w: w[0]) if got else None
def chained_before(k, w0):
    """a deferrable call of the same mull, begun before the window and ending
    within 2 s of this one's start: the mull was already past its wait"""
    for q in calls:
        if q is k or q[0] >= w0:
            continue
        if kind(q)[1] and k[0] - 2.0 <= q[1] <= k[0] + 0.05:
            return True
    return False
covered = 0
for r in sorted(slow, key=lambda r: r["req"]):
    over = [k for k in calls if k[0] < r["fb"] and k[1] > r["req"]]
    rs = run_start.get(r["run"])
    rows = []; cov = bool(over)
    for k in over:
        name, waits = kind(k)
        w = win_of(k[0])
        inwin = w is not None
        chain = inwin and chained_before(k, w[0])
        rows.append((name, round(k[0] - (rs or k[0]), 2), "waits" if waits else "never-waits",
                     ("in" if inwin else "before") + ("/mull-already-running" if chain else "")))
        if not (waits and inwin and not chain):
            cov = False
    covered += cov
    print(r["run"], src.get(r["run"]), round(r["ms"]), rows, "COVERED" if cov else "-")
print("covered", covered, "of", len(slow))

# DECISION 215: every reply clause 0 overlapped by a Tier B call since 11-17
# (596's 38, read before 23:34Z). The hold alone covers a reply when every
# overlapping call waits (596's list) and began inside a reply window, not
# chained to a mull already running; the abort covers it when every
# overlapping call is on 596's list at all: one begun before the window is
# still out when the window opens (it overlaps the TTS request, which is
# after the run start) and is aborted there.
ov = [r for r in replies if r["req"] < READ_596
      and any(k[0] < r["fb"] and k[1] > r["req"] for k in calls)]
hold_only = abort_too = 0
for r in ov:
    over = [k for k in calls if k[0] < r["fb"] and k[1] > r["req"]]
    def held_by_wait(k):
        w = win_of(k[0])
        return kind(k)[1] and w is not None and not chained_before(k, w[0])
    hold_only += all(held_by_wait(k) for k in over)
    abort_too += all(kind(k)[1] for k in over)
print("overlaps", len(ov), "hold alone covers", hold_only, "hold+abort covers", abort_too)
