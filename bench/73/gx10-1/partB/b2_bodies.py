"""Task 73 Part B.2 -- THE BODY DIFF, field by field.

WHAT THIS PRODUCES
------------------
    $ python3 b2_bodies.py
    a column per request (the 04:26:05Z turn that KEPT its call, the five
    misses of 2026-09-23T08:07-08:16Z, and the 08:23:35Z recovery), a row per
    field, each row marked (R) or (X), and every row that differs flagged.

THE FINDING IS THE LABEL, NOT THE TABLE
---------------------------------------
THE EXACT REQUEST BODIES WERE NEVER RECORDED.  No ledger event carries
`messages`, the system text, the tools array or the sampling block; `turns` has
no body column; `state` and `jobs` hold no prompt key.  `b1_sql_rederive.py`
measures this with a positive control rather than asserting it.

So every row below is one of two things and says which:

  (R) RECORDED -- a measurement taken OF THE BODY at send time, by the writer
      that saw it: `decode_pacing`, `tool_loop`, `recall`, `turn_admitted`,
      `runs`.
  (X) RECONSTRUCTION -- rebuilt from the assembly path plus the store, and NOT
      a record of what was sent.  `history_reseed` region sizes, the boot's
      commit and engine, and the opening words of the last three assistant
      turns are all (X).

WHICH CALL WROTE WHICH COLUMN -- read before comparing any two
--------------------------------------------------------------
Request 1 is aborted on six of the seven turns, so its usage block never
arrives.  The `runs` row therefore carries `ttft_ms` from request 1 beside
`prompt_tokens`/`cached_tokens` from the CONTINUATION.  `prompt_tokens_per_burst`
prints the split and makes it visible: a leading 0 IS that missing usage block.
`rcd616dccf825` (08:08:55Z) is the one exception -- one request, `abort_used
false` -- so its 24,432 prompt / 24,000 cached genuinely describe the request
that produced the promise and then stopped.

WHAT THE RECONSTRUCTION ESTABLISHES, AND WHAT IT CANNOT
-------------------------------------------------------
Establishes: system prompt bytes, tools list, thinking flag, sampling and
`max_tokens` were IDENTICAL across the kept 04:26:05Z turn and all five misses.
The boot config lines of the 04:15:59Z and 08:05:13Z boots are byte-identical
(`prefix aligned 13019 -> 16000 tokens (+2981 padding, 10 block(s) of 1600, 9
tool(s) counted)`, `thinking off, thinking_token_budget 21`, the same nine
tools), and `git diff --stat e0be9bbd 2f6e0f73 -- brain/src/brain/turn/
brain/src/brain/context/ brain/src/brain/tools/ brain/src/brain/model_gateway/`
is EMPTY.  Sampling is not sent at all: the turn path builds `TurnRequest`
without `temperature` (`engine.py:3446`, `:3473`) and `gateway.py:1089` only
writes it when it is not None.  Read the boot lines with `logwin.py`.

Cannot: the per-turn `system_context` directive (`turn/turns.py:34`,
"model-visible per-turn directive, never persisted") is a real body field that
varies per turn and is PERMANENTLY UNRECOVERABLE for all seven.  No amount of
querying closes that gap.

READ-ONLY.  No request leaves the box.
"""
import sqlite3, json as J, bisect
from collections import defaultdict
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)

RUNS = [("rcb9ffee0f17c", "04:26:05Z  KEPT"),
        ("rfd47502d6758", "08:07:09Z  miss"),
        ("r4b56b5ae2500", "08:07:44Z  miss"),
        ("rcd616dccf825", "08:08:55Z  miss"),
        ("r82ffaff117e7", "08:10:07Z  miss"),
        ("rb4d2968e423a", "08:16:34Z  miss"),
        ("r861ac7c002bf", "08:23:35Z  KEPT (control)")]

ev = defaultdict(dict)
for e in ("tool_loop", "decode_pacing", "recall", "turn_admitted"):
    for js, in c.execute("select json from ledger where json_extract(json,'$.event')=?", (e,)):
        d = J.loads(js)
        if d.get("run_id") in dict(RUNS): ev[d["run_id"]][e] = d

runrows = defaultdict(list)
for r in c.execute("select run_id,ts,state,ttft_ms,total_ms,prompt_tokens,cached_tokens,"
                   "completion_tokens,gate,admission_priority,error from runs order by ts"):
    runrows[r[0]].append(r)

boots = [(ts, J.loads(js)) for ts, js in c.execute(
    "select ts,json from ledger where json_extract(json,'$.event')='brain_started' order by ts")]
def boot_for(ts):
    out=None
    for b in boots:
        if b[0] <= ts: out=b
        else: break
    return out

reseed = defaultdict(list)
for ts, js in c.execute("select ts,json from ledger where json_extract(json,'$.event')='history_reseed' order by ts"):
    d=J.loads(js); reseed[d["session_id"]].append((ts,d))
def reseed_for(sess, ts):
    out=None
    for r in reseed.get(sess,[]):
        if r[0] <= ts: out=r
        else: break
    return out

turns = c.execute("select id,ts,session_id,turn_seq,role,text,run_id from turns order by ts").fetchall()
byrun = {t[6]: t for t in turns if t[4]=='assistant'}
bysess = defaultdict(list)
for t in turns: bysess[t[2]].append(t)

def last3_assistant(sess, ts):
    out=[]
    for t in bysess[sess]:
        if t[1] >= ts: break
        if t[4]=='assistant': out.append(t)
    return out[-3:]

FIELDS = []
for run, label in RUNS:
    a = byrun.get(run)
    ts = a[1] if a else None
    tl = ev[run].get("tool_loop", {}); dp = ev[run].get("decode_pacing", {})
    rc = ev[run].get("recall", {});    ta = ev[run].get("turn_admitted", {})
    bt = boot_for(ts); rs = reseed_for("reachy", ts)
    rr = runrows.get(run, [])
    final = [x for x in rr if x[2] in ("FINAL","ABORTED","ERROR","SILENT")]
    FIELDS.append(dict(
        run=run, label=label, ts=ts,
        boot_ts=bt[0] if bt else None,
        commit=(bt[1]["commit"][:8] if bt else None),
        engine_root=(bt[1]["engine"]["root"] if bt else None),
        engine_maxlen=(bt[1]["engine"]["max_model_len"] if bt else None),
        tools_offered=tl.get("tools_offered"), max_iterations=tl.get("max_iterations"),
        iterations=tl.get("iterations"), calls=tl.get("calls"),
        prompt_tokens=dp.get("prompt_tokens"), cached_tokens=dp.get("cached_tokens"),
        completion_tokens=dp.get("completion_tokens"),
        requests=dp.get("requests"), abort_used=dp.get("abort_used"),
        r1_max_tokens=dp.get("request1_max_tokens"),
        cont_prompt_tokens=dp.get("continuation_prompt_tokens"),
        first_clause_tokens=dp.get("first_clause_tokens"),
        prompt_tokens_per_burst=dp.get("prompt_tokens_per_burst"),
        recall_hits=rc.get("hits"), recall_chars=rc.get("chars"),
        trigger=ta.get("trigger"), n_present=ta.get("n_present"),
        region_turns=(rs[1]["turns"] if rs else None),
        region_blocks_after=(rs[1]["blocks_after"] if rs else None),
        region_prefix_tokens=(rs[1]["prefix_tokens_after"] if rs else None),
        region_reseed_ts=(rs[0] if rs else None),
        region_reason=(rs[1]["reason"] if rs else None),
        runs_states=[(x[2], x[3], x[5], x[6], x[7]) for x in rr],
        last3=[(t[1][11:19], repr(t[5][:46])) for t in last3_assistant("reachy", ts)],
    ))

keys = ["ts","boot_ts","commit","engine_root","engine_maxlen","tools_offered","max_iterations",
        "iterations","calls","requests","abort_used","r1_max_tokens","first_clause_tokens",
        "prompt_tokens","cached_tokens","completion_tokens","cont_prompt_tokens",
        "prompt_tokens_per_burst","recall_hits","recall_chars","trigger","n_present",
        "region_reseed_ts","region_reason","region_turns","region_blocks_after","region_prefix_tokens"]
LAB = {"tools_offered":"R","max_iterations":"R","prompt_tokens":"R","cached_tokens":"R",
       "completion_tokens":"R","cont_prompt_tokens":"R","r1_max_tokens":"R",
       "prompt_tokens_per_burst":"R","recall_hits":"R","recall_chars":"R",
       "region_turns":"X","region_blocks_after":"X","region_prefix_tokens":"X",
       "region_reseed_ts":"X","region_reason":"X","commit":"X","engine_root":"X",
       "engine_maxlen":"X","boot_ts":"X","trigger":"R","n_present":"R","ts":"R",
       "iterations":"R","calls":"R","requests":"R","abort_used":"R","first_clause_tokens":"R"}
w = 26
print(f"{'field':<26}{'':2}" + "".join(f"{f['label'][:13]:<15}" for f in FIELDS))
for k in keys:
    vals = [str(f[k])[:14] for f in FIELDS]
    same = len(set(vals)) == 1
    print(f"{k:<26}{LAB.get(k,'?'):<2}" + "".join(f"{v:<15}" for v in vals) + ("" if same else "   <-- DIFFERS"))
print()
for f in FIELDS:
    print(f"-- {f['label']}  {f['run']}  runs states/ttft/prompt/cached/completion: {f['runs_states']}")
print()
print("opening words of the LAST THREE ASSISTANT TURNS of session 'reachy' before each request (X: reconstruction from `turns`, which is what the history region is built from):")
for f in FIELDS:
    print(f"\n{f['label']}")
    for t, o in f["last3"]: print("   ", t, o)
