# HOT READS, reconstructed from the code's call sites (file:line in the results), timed out of process on the live
# store (mode=ro): EXPLAIN QUERY PLAN, then median of 5 (cold cache not forced). Params resolved from live rows here.
c = connect()
g = guard(c)
one = lambda sql, p=(): c.execute(sql, p).fetchone()[0]
db = json.loads(one("select json from state where key='day_boundary'") or "{}")
bseq = int(db.get("boundary_seq") or 0)
maxl = one("select max(id) from ledger"); maxt = one("select max(id) from turns")
pcur = one("select max(id) from ledger where source='perception'") - 50
gcur = one("select max(id) from ledger where source='gateway'") - 100
scur = one("select max(id) from ledger where source='social'") - 100
lastrun = one("select run_id from turns where session_id='reachy' and role='assistant' and run_id is not null order by id desc limit 1")
now15 = one("select strftime('%Y-%m-%dT%H:%M:%f','now','-900 seconds')")
since60 = one("select strftime('%Y-%m-%dT%H:%M:%f','now','-60 seconds')")
day_ago = one("select strftime('%Y-%m-%dT%H:%M:%f','now','-1 day')")
T = '"id","ts","writer","session_id","turn_seq","role","text","speaker","speaker_epoch","source","run_id","speech_outcome","spoken_ms","chunks","source_proposal_run","superseded_by"'
L = '"id","ts","writer","source","json"'
S = '"id","key","ts","updated_at","writer","json"'
Q = [
 # ---- reply path: commit -> first Tier A request
 ("reply", "history.hold_tail (history.py:3599)", f"SELECT {T} FROM turns WHERE session_id=? AND id>? ORDER BY id DESC LIMIT 200", ("reachy", bseq)),
 ("reply", "history.refresh (history.py:3558)", f"SELECT {T} FROM turns WHERE session_id=? AND id>? ORDER BY id ASC LIMIT 400", ("reachy", maxt - 3)),
 ("reply", "history.tool_calls_of (history.py:3631)", "SELECT * FROM tool_calls WHERE run_id=? ORDER BY id ASC LIMIT 20", (lastrun,)),
 ("reply", "history._gateway_id_floor (history.py:3681)", f"SELECT {L} FROM ledger WHERE source='gateway' AND ts>=? ORDER BY ts ASC LIMIT 1", (since60,)),
 ("reply", "history.cut_points (history.py:3698)", f"SELECT {L} FROM ledger WHERE source='gateway' AND json_extract(json,'$.event')='speech_outcome_set' AND id>=? ORDER BY id ASC LIMIT 200", (gcur,)),
 ("reply", "state get day_boundary / summary (history.py:3469,3494)", f"SELECT {S} FROM state WHERE key=?", ("day_boundary",)),
 ("reply", "engine._late_lines (engine.py:7443)", f"SELECT {T} FROM turns WHERE session_id=? AND id<? ORDER BY id DESC LIMIT 6", ("reachy", maxt)),
 ("reply", "binder.left_since (binder.py:457)", f"SELECT {L} FROM ledger WHERE source='perception' AND json_extract(json,'$.event')='person.leave' ORDER BY id DESC LIMIT 16", ()),
 ("reply", "perception_views._located_objects (perception_views.py:2089)", "SELECT * FROM entities WHERE kind='object' AND last_seen>=? ORDER BY last_seen DESC LIMIT 1001", (day_ago,)),
 ("reply", "speaker_bindings get (recall/_hydrate_turns, labelled)", "SELECT * FROM speaker_bindings WHERE key=?", ("reachy",)),
 # ---- the ten most frequent (steady state)
 ("top10", "1 state get body_pose via socket (body_pose.py:575), ~1200/min", f"SELECT {S} FROM state WHERE key=?", ("body_pose",)),
 ("top10", "2 state get mind.intentions (intentions.py:193), ~180/min", f"SELECT {S} FROM state WHERE key=?", ("mind.intentions",)),
 ("top10", "3 state get mind.presence_wakes (presence.py:1162), ~60/min", f"SELECT {S} FROM state WHERE key=?", ("mind.presence_wakes",)),
 ("top10", "4 ledger perception after cursor (presence.py:857), ~60/min", f"SELECT {L} FROM ledger WHERE source='perception' AND id>? ORDER BY id ASC LIMIT 50", (pcur,)),
 ("top10", "5 state get subconscious.cursor (subconscious.py:1483), ~30/min", f"SELECT {S} FROM state WHERE key=?", ("mind.subconscious.cursor",)),
 ("top10", "6 ledger every source after cursor (subconscious.py:1488), ~30/min", f"SELECT {L} FROM ledger WHERE id>? ORDER BY id ASC LIMIT 500", (maxl - 500,)),
 ("top10", "7 turns after cursor (subconscious.py:1490), ~30/min", f"SELECT {T} FROM turns WHERE id>? ORDER BY id ASC LIMIT 500", (maxt - 20,)),
 ("top10", "8 state get attention ON THE LOOP (attention.py:197), ~30/min", f"SELECT {S} FROM state WHERE key=?", ("mind.subconscious.attention",)),
 ("top10", "9 state get look_guard ON THE LOOP (look.py:359), ~30/min", f"SELECT {S} FROM state WHERE key=?", ("mind.subconscious.look_guard",)),
 ("top10", "10 state get room_now (scene.py:716), >=24/min", f"SELECT {S} FROM state WHERE key=?", ("room_now",)),
 # ---- the scene/moment tick's heavier held reads
 ("tick", "scene: his newest turn (scene.py:866)", f"SELECT {T} FROM turns WHERE session_id=? AND role=? AND source IN (?,?) ORDER BY id DESC LIMIT 1", ("reachy", "user", "voice", "web")),
 ("tick", "scene: runs in flight (api.py:3300)", "SELECT run_id, state FROM runs r WHERE ts>=? AND id=(SELECT MAX(id) FROM runs WHERE run_id=r.run_id) AND r.session_id=?", (now15, "reachy")),
 ("tick", "scene: gateway rows after cursor (scene.py:1032)", f"SELECT {L} FROM ledger WHERE source=? AND id>? ORDER BY id ASC LIMIT 100", ("gateway", gcur)),
 ("tick", "moment: social newest 40 (_recent_act_term)", f"SELECT {L} FROM ledger WHERE source='social' ORDER BY id DESC LIMIT 40", ()),
 ("tick", "moment: entities objects LIMIT 1001", "SELECT * FROM entities WHERE kind='object' ORDER BY last_seen DESC LIMIT 1001", ()),
 ("tick", "moment: session_turns LIMIT 400", f"SELECT {T} FROM turns WHERE session_id=? ORDER BY id DESC LIMIT 400", ("reachy",)),
 ("tick", "inner_life._arrival_wake (inner_life.py:2668), JSON LIKE", "SELECT ts, json_extract(json,'$.kind') FROM ledger WHERE source='perception' AND json_extract(json,'$.event')='wake' AND json_extract(json,'$.kind') LIKE 'arrival:%' ORDER BY id DESC LIMIT 1", ()),
 ("tick", "inner_life.his_turn_ts, no session (inner_life.py:2799)", "SELECT ts FROM turns WHERE role='user' AND source IN ('voice','web') ORDER BY id DESC LIMIT 1", ()),
 # ---- recall_memory legs that scan
 ("recall", "tool facts: state key LIKE 'fact.%' (memory.py:573)", f"SELECT {S} FROM state WHERE key LIKE ?", ("fact.%",)),
 ("recall", "tool facts, as a GLOB range (the index form)", f"SELECT {S} FROM state WHERE key GLOB ?", ("fact.*",)),
 ("recall", "tool moments: memory newest 500 (memory.py:614)", f"SELECT {L} FROM ledger WHERE source='memory' ORDER BY id DESC LIMIT 500", ()),
 ("recall", "tool moments, by event on the existing index", f"SELECT {L} FROM ledger WHERE source='memory' AND json_extract(json,'$.event')='mark_moment' ORDER BY id DESC LIMIT 500", ()),
 ("recall", "tool made: social newest 500 (memory.py:647)", f"SELECT {L} FROM ledger WHERE source='social' ORDER BY id DESC LIMIT 500", ()),
 ("recall", "tool made, by event on the existing index", f"SELECT {L} FROM ledger WHERE source='social' AND json_extract(json,'$.event')='mind.made' ORDER BY id DESC LIMIT 500", ()),
]
out = []
for grp, name, sql, p in Q:
    guard(c)
    pl = plan(c, sql, p)
    ts = []; n = 0
    for i in range(5):
        rows, ms = limited(c, sql, p, limit=30); ts.append(ms); n = len(rows)
    flags = []
    if any(x.startswith("SCAN") and "VIRTUAL" not in x for x in pl): flags.append("SCAN")
    if any("TEMP B-TREE" in x for x in pl): flags.append("SORT")
    if "json_extract" in sql and not any("<expr>" in x for x in pl): flags.append("JSON-no-index")
    elif "json_extract(json,'$.kind')" in sql: flags.append("JSON-filter-rowwise")
    out.append({"group": grp, "name": name, "sql": sql, "plan": pl, "rows": n, "ms": [round(x, 3) for x in ts],
                "median_ms": round(statistics.median(ts), 3), "flags": flags})
print(json.dumps({"guard": g, "boundary_seq": bseq, "reads": out}))
