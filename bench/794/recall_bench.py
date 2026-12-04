# RECALL ROUTES, TIMED ON THE LIVE STORE (mode=ro, this process only; the brain's own functions from the live tree).
# Query texts: his own voice/web turns of the day (>= 24 chars), each leg 5 times, median per text;
# the vector is the stored `embeddings` row of that turn (the vector the live recall used). Nothing but
# timings, counts, normalised SQL and plans leaves the box.
import re, collections, statistics, os
from brain.store.store import Store
from brain.context import recall as R
from brain.tools import memory as M
from brain.context import prelude as P
PATH = "/home/ryan/.local/share/hexapod/hexapod.db"
store = Store.open_read_only(PATH)
g = guard(store._conn)
day = sys.argv[1] if len(sys.argv) > 1 else store._conn.execute("select date('now')").fetchone()[0]
NTEXT = int(sys.argv[2]) if len(sys.argv) > 2 else 12
texts = store._conn.execute("select id, text from turns where session_id='reachy' and role='user' and source in ('voice','web') "
    "and ts>=? and ts<=? and length(text)>=24 order by id", (day + "T00:00:00", day + "T23:59:59.999Z")).fetchall()
step = max(1, len(texts) // NTEXT)
texts = texts[::step][:NTEXT]
vecs = {}
for tid, _t in texts:
    r = store._conn.execute("select embedding from embeddings where source_table='turns' and source_id=?", (tid,)).fetchone()
    if r: vecs[tid] = list(memoryview(r[0]).cast("f"))
seen = collections.OrderedDict()
def norm(sql):
    s = re.sub(r"X'[0-9A-Fa-f]+'", "?vec", sql)
    s = re.sub(r"'(?:[^']|'')*'", "?", s)
    s = re.sub(r"\b\d+(\.\d+)?\b", "N", s)
    return " ".join(s.split())
current = [None]
def trace(sql):
    if current[0] is None or sql.startswith(("EXPLAIN", "PRAGMA")): return
    n = norm(sql)
    d = seen.setdefault(n, {"legs": set(), "count": 0, "example": sql})
    d["legs"].add(current[0]); d["count"] += 1
store._conn.set_trace_callback(trace)
def run(name, fn, reps=5):
    out = []
    for i in range(reps):
        current[0] = name if i == 0 else None
        t0 = time.perf_counter(); res = fn(); out.append((time.perf_counter() - t0) * 1000)
    current[0] = None
    return statistics.median(out), res
legs = collections.defaultdict(list); found = collections.defaultdict(list)
for tid, text in texts:
    guard(store._conn)
    v = vecs.get(tid)
    cases = [
        ("quick.vec", lambda: R._vector_leg(store, v, R.K_VEC, R.MIN_SCORE) if v else []),
        ("quick.turns_fts", lambda: R._turns_fts_leg(store, text, R.K_FTS)),
        ("quick.ledger_fts", lambda: R._ledger_fts_leg(store, text, R.K_FTS)),
        ("quick.whole_recall", lambda: R.recall(store, text, embed=(lambda _t: v) if v else None, deadline_s=None,
                                                session_id="reachy", exclude=(("turns", tid),)).hits),
        ("tool.facts", lambda: M._recall_facts(store, text, None, None, collections.Counter())),
        ("tool.moments", lambda: M._recall_moments(store, "memory", text, None, collections.Counter())),
        ("tool.made", lambda: M._recall_made(store, text, None, collections.Counter())),
        ("tool.findings", lambda: M._recall_findings(store, text, v, None, collections.Counter())),
        ("tool.conversation", lambda: M._recall_turns(store, "memory", text, "reachy", collections.Counter())),
        ("tool.his_words", lambda: M._recall_his_words(store, text, collections.Counter())),
        ("tool.episodes", lambda: M._recall_episodes(store, "any", text, None, None, collections.Counter())),
    ]
    for name, fn in cases:
        try:
            ms, res = run(name, fn)
            legs[name].append(ms); found[name].append(len(res or ()))
        except Exception as e:
            legs[name + ".ERROR"].append(0); found[name + ".ERROR"].append(repr(e)[:120])
guard(store._conn)
pre = []
for i in range(5):
    current[0] = "prelude.build" if i == 0 else None
    t0 = time.perf_counter(); P.prelude_for_store(store); pre.append((time.perf_counter() - t0) * 1000)
current[0] = None
legs["prelude.build"] = [statistics.median(pre)]
store._conn.set_trace_callback(None)
def q(v, p):
    v = sorted(v); return round(v[min(len(v)-1, int(p*len(v)))], 2)
plans = []
for n, d in seen.items():
    try:
        pl = [r[3] for r in store._conn.execute("EXPLAIN QUERY PLAN " + d["example"]).fetchall()]
    except Exception as e:
        pl = ["(plan failed: %s)" % type(e).__name__]
    plans.append({"sql": n[:600], "legs": sorted(d["legs"]), "plan": pl})
counts = {t: store._conn.execute(f"select count(*) from {t}").fetchone()[0] for t in ("turns", "embeddings", "ledger_recall_fts", "finding_fts", "state")}
print(json.dumps({"guard": g, "day": day, "texts": len(texts), "with_vector": len(vecs), "table_rows": counts,
    "legs_ms": {k: {"median": q(v, .5), "p90": q(v, .9), "max": round(max(v), 2), "n": len(v)} for k, v in legs.items()},
    "hits": {k: (sorted(v) if k.endswith("ERROR") else {"median": statistics.median(v), "zero": sum(1 for x in v if not x)}) for k, v in found.items()},
    "sql": plans}))
