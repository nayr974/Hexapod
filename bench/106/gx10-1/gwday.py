import sqlite3, json, collections
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB,uri=True)
T0,T1="2026-09-24T08:25:33","2026-09-25T06:06:00"
n=db.execute("select count(*) from ledger where source='model_gateway' and ts>=? and ts<?",(T0,T1)).fetchone()[0]
enc=collections.Counter(r[0] for r in db.execute("select json_type(json) from ledger where source='model_gateway' and ts>=? and ts<?",(T0,T1)))
print("model_gateway rows in epoch:",n," json_type:",dict(enc))
c=collections.Counter(); tiers=collections.Counter()
for j, in db.execute("select json from ledger where source='model_gateway' and ts>=? and ts<?",(T0,T1)):
    o=json.loads(j)
    if isinstance(o,str): o=json.loads(o)
    c[(o.get("tier"),(o.get("tags") or {}).get("consumer"))]+=1
    tiers[o.get("tier")]+=1
print("by tier:",dict(tiers))
for k,v in sorted(c.items(), key=lambda kv:-kv[1]): print(f"   {k}: {v}")
a=tiers.get("a",0)
sev=5463
print(f"\nTier A on this engine: gateway rows {a} + SEV describes {sev} = {a+sev}")
print(f"  SEV share = {100*sev/(a+sev):.1f}%")
print(f"  ledger under-reports SEV's engine calls by {sev/1320:.2f}x (1320 = 1300 sev_event + 13 sev_aborted + 7 sev_held)")
print(f"  ledger under-reports TOTAL Tier A calls on this engine by {(a+sev)/a:.2f}x" if a else "")
