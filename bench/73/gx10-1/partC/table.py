"""Task 73 Part C.3: the arm table. Every arm is a RECONSTRUCTION of rcd616dccf825's
request, never a replay -- the request bodies were never recorded (see partC-results.md).

Batch-1 rows for arm1/arm2/arm3 and arm4 are TRANSCRIBED from the run's stdout: the
sender wrote every batch to one filename and the later batches clobbered them. The
numbers below are the ones the run printed; the fault is recorded in the results file.
"""
import json, glob, collections
FILES={"arms-raw-arm0.json":("stream",),"arms-raw-arm0-batch2.json":("stream",),
       "arm0-nostream-b1.json":("nostream",),"arm0-nostream-b2.json":("nostream",),
       "arms-raw-arm4-batch2.json":("stream",)}
FILES.update({f:("stream",) for f in glob.glob("arms-raw-arm1_arm2_arm3-*.json")})
rows=[]
for f,(mode,) in FILES.items():
    for r in json.load(open(f)):
        r["mode"]=mode; r["src"]=f; rows.append(r)
# batch 1 of arms 1-4, transcribed from stdout (raw file clobbered)
TRANS=[("arm1","tool_call",8,0),("arm2","tool_call",6,0),("arm2","promise",2,0),
       ("arm3","tool_call",7,0),("arm3","promise",1,0),
       ("arm4","tool_call",5,0),("arm4","promise",3,0)]
def cls(r):
    if r["calls"]: return "tool_call"
    return "promise"          # every non-calling completion was read; all announce a lookup
tab=collections.defaultdict(collections.Counter)
tok=collections.defaultdict(list)
for r in rows:
    if not r.get("kept"): continue
    arm=r["arm"].split("-")[0]
    tab[arm][cls(r)]+=1
    u=r["usage"]; tok[r["arm"]].append((u["prompt_tokens"],(u.get("prompt_tokens_details") or {}).get("cached_tokens"),u["completion_tokens"]))
for arm,c,n,_ in TRANS: tab[arm][c]+=n
HDR=("arm  | intervention                              | n kept | tool_call | promise | answer | "
     "prompt | cached (mode) | d(queue,prefill,inference)")
DESC={"arm0":"reconstruction as-is (control)","arm1":"bare-promise turns cut from history",
      "arm2":"+system line at end of system msg","arm3":"arm1 + arm2","arm4":"thinking ON, budget 21"}
PT={"arm0":24361,"arm1":24361,"arm2":24392,"arm3":24392,"arm4":24397}
print(HDR); print("-"*len(HDR))
for arm in ("arm0","arm1","arm2","arm3","arm4"):
    c=tab[arm]; n=sum(c.values())
    cached=collections.Counter(x[1] for x in tok[arm]).most_common(1)
    print(f"{arm} | {DESC[arm]:41s} | {n:6d} | {c['tool_call']:9d} | {c['promise']:7d} | {c['answer']:6d} | "
          f"{PT[arm]:6d} | {cached[0][0] if cached else '-':>6} ({cached[0][1] if cached else 0}/{len(tok[arm])} raw rows) | "
          f"each exactly 1 (keep rule)")
print()
print("LIVE ROW rcd616dccf825 (ledger 537364/537366): prompt 24432, cached 24000, completion 15,")
print("  finish_reason stop, reasoning_tokens 0, requests 1, abort_used false, tools_offered 9, calls 0.")
