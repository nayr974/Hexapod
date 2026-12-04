# RECALL ON HIS TURNS (argv[1] = UTC day, default today): for each of his turns (session 'reachy', role 'user',
# source voice/web) the run's `recall`, `late_context` and `commit_to_submit` gateway rows and its recall_memory
# tool calls. Aggregates only: no text leaves the box.
import collections
c = connect()
g = guard(c)
day = sys.argv[1] if len(sys.argv) > 1 else c.execute("select date('now')").fetchone()[0]
lo, hi = day + "T00:00:00", day + "T23:59:59.999Z"
his = c.execute("select id, ts, run_id, length(text) from turns where session_id='reachy' and role='user' "
                "and source in ('voice','web') and ts>=? and ts<=? order by id", (lo, hi)).fetchall()
runs = {r[2]: r for r in his if r[2]}
floor = c.execute("select min(id) from ledger where source='gateway' and ts>=?", (lo,)).fetchone()[0] or 0
ceil = c.execute("select max(id) from ledger where source='gateway' and ts<=?", (hi,)).fetchone()[0] or 0
rows = {}
for ev in ("recall", "late_context", "commit_to_submit"):
    sql = ("select json from ledger where source='gateway' and json_extract(json,'$.event')=? and id between ? and ?")
    got = c.execute(sql, (ev, floor, ceil + 5000)).fetchall()
    rows[ev] = {}
    for (j,) in got:
        r = json.loads(j)
        if r.get("run_id") in runs: rows[ev][r["run_id"]] = r
tc = collections.defaultdict(list)
for run_id, ms, ts in c.execute("select run_id, ms, ts from tool_calls where name='recall_memory' and ts>=? and ts<=?", (lo, hi)):
    if run_id in runs: tc[run_id].append(ms)
def q(v, p):
    v = sorted(x for x in v if x is not None)
    return None if not v else v[min(len(v)-1, int(p*len(v)))]
out = {"guard": g, "day": day, "his_turns": len(his), "his_turns_with_run": len(runs),
       "his_turns_ge24": sum(1 for r in his if (r[3] or 0) >= 24)}
# route 1: the quick recall (recall_for_turn)
R = rows["recall"]; C = rows["commit_to_submit"]
reasons = collections.Counter((r.get("reason") or "found") for r in R.values())
given = [r for r in R.values() if r.get("chars", 0) > 0 and not r.get("late")]
late = [r for r in R.values() if r.get("late")]
reused = [r for r in R.values() if (r.get("marks") or {}).get("reused")]
tot = [r.get("total_ms") for r in R.values() if not (r.get("marks") or {}).get("reused")]
qms = [r.get("query_ms") for r in R.values() if not (r.get("marks") or {}).get("reused")]
ems = [r.get("embed_ms") for r in R.values() if not (r.get("marks") or {}).get("reused")]
wait = [((r.get("marks") or {}).get("return_ms") or 0) - ((r.get("marks") or {}).get("start_ms") or 0) for r in R.values() if (r.get("marks") or {}).get("return_ms") is not None]
start = [(r.get("marks") or {}).get("start_ms") for r in R.values()]
late_ms = [r.get("late_ms") for r in late]
out["quick_recall"] = {"runs_with_row": len(R), "reasons": dict(reasons), "block_in_first_request": len(given),
    "hits_in_first_request": sum(1 for r in given if r.get("hits")), "late_missed_deadline": len(late), "late_landed_ms_from_commit": [q(late_ms,.5), q(late_ms,.9), max([x for x in late_ms if x is not None], default=None)],
    "reused_from_pause": len(reused), "total_ms_med_p90_max": [q(tot,.5), q(tot,.9), max([x for x in tot if x is not None], default=None)],
    "query_ms_med_p90": [q(qms,.5), q(qms,.9)], "embed_ms_med_p90": [q(ems,.5), q(ems,.9)],
    "turn_wait_ms_med_p90": [q(wait,.5), q(wait,.9)], "start_ms_from_commit_med": q(start,.5)}
sub = [r.get("ms") for r in C.values()]
legs = collections.defaultdict(list)
for r in C.values():
    for k, v in (r.get("legs") or {}).items(): legs[k].append(v)
spec = collections.Counter(((r.get("speculation") or {}).get("outcome") or (r.get("speculation") or {}).get("state") or ("none" if not r.get("speculation") else "other")) for r in C.values())
searched = [r for r in R.values() if (r.get("reason") or "") != "short"]
def dist(rs, k):
    v = [r.get(k) for r in rs]; return [q(v,.5), q(v,.9), max([x for x in v if x is not None], default=None), len(rs)]
out["quick_recall"]["searched_total_ms_med_p90_max_n"] = {"all": dist(searched, "total_ms"),
    "reused": dist([r for r in searched if (r.get("marks") or {}).get("reused")], "total_ms"),
    "read_at_commit": dist([r for r in searched if not (r.get("marks") or {}).get("reused")], "total_ms")}
out["quick_recall"]["searched_query_ms"] = dist(searched, "query_ms")
out["quick_recall"]["searched_embed_ms"] = dist(searched, "embed_ms")
out["commit_to_submit"] = {"rows": len(C), "ms_med_p90": [q(sub,.5), q(sub,.9)],
    "legs_med_p90": {k: [q(v,.5), q(v,.9), sum(1 for x in v if x is not None)] for k, v in legs.items()}, "speculation": dict(spec)}
# routes 3/4: late_context lookups
L = rows["late_context"]
lk = collections.Counter(); landed = collections.defaultdict(list); judged = []
wanted = collections.Counter()
for rid, r in L.items():
    wanted["judged"] += 1; wanted["wanted_memory"] += bool(r.get("wanted_memory")); wanted["wanted_web"] += bool(r.get("wanted_web"))
    if r.get("judged_ms") is not None: judged.append(r["judged_ms"])
    for x in r.get("lookups") or []:
        key = (x.get("origin"), x.get("source"), x.get("state"), x.get("used_by") or "-")
        lk[key] += 1
        landed[(x.get("origin"), x.get("source"))].append(x.get("landed_ms"))
out["late_context"] = {"runs_with_row": len(L), "runs_with_riding": sum(1 for r in L.values() if r.get("riding")), "riding_total": sum(int(r.get("riding") or 0) for r in L.values()), "runs_tail_tokens_gt0": sum(1 for r in L.values() if r.get("tail_tokens")), "runs_in_flight_line": sum(1 for r in L.values() if r.get("in_flight_line")), "folds": sum(int(r.get("folds") or 0) for r in L.values()), "wanted": dict(wanted), "judged_ms_med_p90": [q(judged,.5), q(judged,.9)],
    "lookups_by_origin_source_state_usedby": [[*k, n] for k, n in sorted(lk.items(), key=lambda kv: -kv[1])],
    "landed_ms_from_own_start_med_p90_n": {f"{k[0]}/{k[1]}": [q(v,.5), q(v,.9), len(v), sum(1 for x in v if x is None)] for k, v in landed.items()}}
# route 5: recall_memory called by the model
allms = [m for v in tc.values() for m in v]
out["recall_memory_tool"] = {"his_runs_calling": len(tc), "calls": len(allms), "ms_med_p90_max": [q(allms,.5), q(allms,.9), max(allms, default=None)]}
print(json.dumps(out))
