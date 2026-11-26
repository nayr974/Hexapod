import sqlite3, json, statistics as st, sys
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True, timeout=60)
try: c.execute("pragma query_only=1")
except Exception as e: print("pragma", e)
days = sys.argv[1] if len(sys.argv)>1 else "7"
print("now", c.execute("select strftime('%Y-%m-%dT%H:%M:%SZ','now')").fetchone()[0], "window days", days)
tc = {}
for run_id, ts, name in c.execute("select run_id, ts, name from tool_calls where id > (select max(id) from tool_calls) - 5000"):
    tc.setdefault(run_id, []).append((ts, name))
print("tool runs (last 5000 tool_calls rows):", len(tc))
reqs = {}
for ts, j in c.execute("select ts, json from ledger where source='model_gateway' and ts > strftime('%Y-%m-%dT%H:%M:%fZ','now',?)", (f"-{days} days",)):
    d = json.loads(j)
    if isinstance(d, str): d = json.loads(d)
    t = d.get("tags") or {}
    if d.get("tier") != "a" or d.get("method") != "stream_turn" or t.get("consumer") != "turn": continue
    rid = t.get("run_id")
    if rid in tc and (len(sys.argv)<3 or t.get("session")==sys.argv[2]): reqs.setdefault(rid, []).append((ts, d))
rates=[]; uncached=[]; ttfts=[]; hit=[]; rows=[]
for rid, rs in reqs.items():
    rs.sort(key=lambda x: x[0])
    first_tool = min(t for t,_ in tc[rid])
    for ts, d in rs:
        if ts <= first_tool: continue
        p, ca, tt = d.get("prompt_tokens"), d.get("cached_tokens"), d.get("ttft_ms")
        if not p or ca is None or not tt or d.get("error"): continue
        u = p - ca
        rows.append((rid, ts, p, ca, u, tt, d.get("system_sha")))
        uncached.append(u); ttfts.append(tt); hit.append(ca/p)
        if u >= 100: rates.append(u/(tt/1000))
        break  # the first post-tool request of the run
print("post-tool requests:", len(rows))
def q(xs, p): xs=sorted(xs); return xs[min(len(xs)-1, int(p*len(xs)))] if xs else None
for name, xs in (("uncached_tokens", uncached), ("ttft_ms", ttfts), ("cached_share", hit), ("uncached_per_s(u>=100)", rates)):
    if xs: print(f"{name}: n={len(xs)} p10={q(xs,.1):.3f} median={st.median(xs):.3f} p90={q(xs,.9):.3f}")
for r in rows[-8:]: print(r)
