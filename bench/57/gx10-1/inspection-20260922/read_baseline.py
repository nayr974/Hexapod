"""Read-only task 57 baseline. No HTTP requests, prompts, or conversation text."""
import collections
import datetime
import json
from pathlib import Path
import sqlite3
import statistics

START = "2026-09-21T19:24:20.363257851Z"  # engine SERVE, state.json
END = datetime.datetime.now(datetime.timezone.utc).isoformat()
db = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
query = "SELECT id,ts,json FROM ledger WHERE source='model_gateway' AND ts>=? AND ts<? ORDER BY id"
rows = []
for row_id, ts, raw in db.execute(query, (START, END)):
    d = json.loads(raw)
    if isinstance(d, str):
        d = json.loads(d)
    tags = d.get("tags") or {}
    rows.append(dict(id=row_id, ts=ts, consumer=tags.get("consumer"),
                     session=tags.get("session"), run_id=tags.get("run_id"),
                     **{k: d.get(k) for k in ("ttft_ms", "total_ms", "prompt_tokens",
                         "cached_tokens", "completion_tokens", "error", "tier")}))
first = {}
for row in rows:
    if row["consumer"] == "turn" and row["run_id"]:
        first.setdefault((row["session"], row["run_id"]), row)
groups = collections.defaultdict(list)
for row in first.values():
    groups[row["session"]].append(row)
summaries = {}
for session, group in groups.items():
    vals = [r["ttft_ms"] for r in group if r["error"] is None and r["ttft_ms"] is not None]
    summaries[session] = dict(first_calls=len(group), successes_with_ttft=len(vals),
                             p50_ms=statistics.median(vals) if vals else None,
                             worst_ms=max(vals) if vals else None)
run_query = "SELECT session_id,state,count(*) FROM runs WHERE ts>=? AND ts<? GROUP BY session_id,state"
out = dict(start=START, end=END, ledger_query=query, parameters=[START, END],
           decode="json.loads; repeat if result is a string", selection="consumer=turn; earliest ledger id per (tags.session,tags.run_id)",
           counts_by_consumer=dict(collections.Counter(r['consumer'] for r in rows)),
           first_call_summaries_by_session=summaries, first_calls=list(first.values()),
           run_query=run_query, runs=db.execute(run_query, (START, END)).fetchall(),
           recent_warms=[r for r in rows if r['consumer']=='warm'][-5:])
Path(__file__).with_name("baseline.json").write_text(json.dumps(out, indent=2)+"\n")
print(json.dumps({k:v for k,v in out.items() if k not in ('first_calls',)}, indent=2))
