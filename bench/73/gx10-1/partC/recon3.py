"""Task 73 C.1: build the five arm bodies. RECONSTRUCTION, not a record."""
import json, pathlib, sqlite3, sys
REPO="/home/ryan/Repos/Hexapod"; sys.path.insert(0,REPO+"/brain/src")
SCR=pathlib.Path("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/t73")
DB="/home/ryan/.local/share/hexapod/hexapod.db"; PID=1170953
SAFE={"BRAIN_PROMPTS_ROOT","BRAIN_TIER_A_URL","BRAIN_TIER_A_MODEL","BRAIN_PREFIX_BLOCK",
      "BRAIN_HISTORY_LAYOUT","BRAIN_HISTORY_MAX_BLOCKS","BRAIN_HISTORY_ROBOT_LABEL"}
ENV={}
for kv in open(f"/proc/{PID}/environ","rb").read().split(b"\0"):
    if kv:
        k,_,v=kv.decode().partition("=")
        if k in SAFE: ENV[k]=v
URL=ENV["BRAIN_TIER_A_URL"]; MODEL=ENV["BRAIN_TIER_A_MODEL"]; BLOCK=int(ENV["BRAIN_PREFIX_BLOCK"])
STAMP=1790150934.635
exec(open(SCR/"store_shim.py").read())      # RoStore

from brain.tools.registry import ToolRegistry
from brain.tools.families import register_core_families
from brain.tools.rest import build as build_rest_tools
from brain.app import Config as BrainConfig
from brain.turn.gates import GateStack, GateConfig
from brain.context.assembly import ContextAssembler, LiveBlockSource, SYSTEM_CONTEXT_DELIM
from brain.context.history import HistorySource, SessionHistory
from brain.context import tier_a_counter
from brain.context.prelude import prelude_for_store
from brain.context.blocks import render_now, render_tail, fit_tail, TailBlock
from brain.context.align import PrefixAligner
from brain.row_keys import system_sha

store=RoStore(mx=7304)
reg=ToolRegistry(); register_core_families(reg,store=store,gateway=object(),config=BrainConfig.from_env())
reg.register_family("rest",build_rest_tools(GateStack(config=GateConfig(),store=store).rest))
SPECS=reg.specs()
asm=ContextAssembler(pathlib.Path(ENV["BRAIN_PROMPTS_ROOT"]),block=BLOCK,live=LiveBlockSource(store),
    history=HistorySource(store),history_max_blocks=int(ENV["BRAIN_HISTORY_MAX_BLOCKS"]),
    history_robot_label=ENV["BRAIN_HISTORY_ROBOT_LABEL"],history_layout=ENV["BRAIN_HISTORY_LAYOUT"])
asm.set_prelude(prelude_for_store(store).text)
counter=tier_a_counter(URL,MODEL,tools=SPECS,enable_thinking=False)
aligned=asm.align(counter); assert aligned.tokens_after==16000
BASE=asm.prefix; aligner=PrefixAligner(counter,block=BLOCK)
SUMMARY=(SCR/"summary-known-prefix.txt").read_text()
ALLROWS=store.query("turns",where={"session_id":"reachy","id":{">":7284}},order="id asc",limit=400)

# the five seals the 08:05:13 process took, rebuilt in order (brain.log 08:05:15 .. 08:08:22)
STAGES=[7294,7296,7298,7302,7304]     # region grew to 7, 9, 11, 13, 15 entries
LOG_FILLER=[None,None,1520,1527,1443] # the reseal lines that printed one
def build_region(drop_rows=()):
    h=SessionHistory("reachy",block=BLOCK,max_blocks=int(ENV["BRAIN_HISTORY_MAX_BLOCKS"]),
                     robot_label=ENV["BRAIN_HISTORY_ROBOT_LABEL"],layout=ENV["BRAIN_HISTORY_LAYOUT"])
    h.reset(7238); h.adopt_summary(SUMMARY,7284,at=None,covered=41,verbatim=())
    out=[]
    for i,upto in enumerate(STAGES):
        rows=[r for r in ALLROWS if h.last_row_id<r["id"]<=upto and r["id"] not in drop_rows]
        h.append_rows(rows); h.last_row_id=upto
        h.sealed_blocks=i
        res=h.seal(BASE,16000,aligner)
        out.append((len(h.entries),res.blocks_after,res.prefix_tokens_after,res.filler_words))
    return h,out

h0,steps=build_region()
print("REGION SEAL-SEQUENCE REBUILD (entries, blocks, prefix_tokens, filler_words) vs brain.log:")
for (e,b,t,f),lg in zip(steps,LOG_FILLER): print(f"  {e:3d} {b} {t} {f}   log filler={lg}")
h1,steps1=build_region(drop_rows={7298,7302})
print("ARM1 region: entries",len(h1.entries),"blocks",steps1[-1][1],"prefix",steps1[-1][2])

room=asm.live.room(STAMP); selfb=asm.live.self_block(STAMP)
USER="Ryan: Look up the news about the election in BC."
LINE=("When you say you will look something up, make the tool call in the same "
      "reply; never announce a lookup without calling.")
def tail(directive=""):
    slots=[TailBlock("now",render_now(STAMP,asm.tz),protected=True),
           TailBlock("room",room or ""),TailBlock("self",selfb or ""),TailBlock("recall",""),
           TailBlock("user",USER,protected=True),
           TailBlock("system_context",directive,protected=True)]
    fit,tt,_=fit_tail(slots,budget=asm.tail_budget,count_tokens=asm.count_tokens)
    d=next(b.text for b in fit if b.name=="system_context")
    return render_tail([b for b in fit if b.name!="system_context"]), d

def body(region, directive, thinking):
    sysmsg=BASE+region.region_text()
    t,d=tail(directive)
    if d: sysmsg=sysmsg+SYSTEM_CONTEXT_DELIM+d
    b={"model":MODEL,"messages":[{"role":"system","content":sysmsg},{"role":"user","content":t}],
       "priority":0,"chat_template_kwargs":{"enable_thinking":bool(thinking)},"max_tokens":512,
       "tools":SPECS,"stream":True,
       "stream_options":{"include_usage":True,"continuous_usage_stats":True}}
    if thinking: b["thinking_token_budget"]=21
    return b

ARMS={"arm0":body(h0,"",False),"arm1":body(h1,"",False),"arm2":body(h0,LINE,False),
      "arm3":body(h1,LINE,False),"arm4":body(h0,"",True)}
import httpx
tok_url=URL.rstrip("/").removesuffix("/v1")+"/tokenize"
for name,b in ARMS.items():
    tb={"model":MODEL,"messages":b["messages"],"tools":SPECS,
        "chat_template_kwargs":b["chat_template_kwargs"],"add_generation_prompt":True,
        "add_special_tokens":False}
    r=httpx.post(tok_url,json=tb,timeout=30.0)
    n=r.json().get("count") if r.status_code==200 else f"HTTP {r.status_code}"
    sh=system_sha(b["messages"],SPECS)
    print(f"{name}: prompt_tokens(/tokenize)={n}  system_sha={sh}  sys_chars={len(b['messages'][0]['content'])}")
    json.dump(b,open(SCR/f"{name}.json","w"))
print("RECORDED for rcd616dccf825: prompt_tokens=24432 cached=24000 system_sha=d4f11f8207918327")
