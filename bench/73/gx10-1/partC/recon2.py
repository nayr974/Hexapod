"""Task 73 C.1 stage 2: the full RECONSTRUCTED body. Writes arm bodies to disk."""
import json, pathlib, sqlite3, sys, time
REPO="/home/ryan/Repos/Hexapod"; sys.path.insert(0, REPO+"/brain/src")
SCR=pathlib.Path("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/t73")
DB="/home/ryan/.local/share/hexapod/hexapod.db"; BRAIN_PID=1170953
SAFE={"BRAIN_PROMPTS_ROOT","BRAIN_TIER_A_URL","BRAIN_TIER_A_MODEL","BRAIN_PREFIX_BLOCK",
      "BRAIN_HISTORY_LAYOUT","BRAIN_HISTORY_MAX_BLOCKS","BRAIN_HISTORY_ROBOT_LABEL"}
ENV={}
for kv in open(f"/proc/{BRAIN_PID}/environ","rb").read().split(b"\0"):
    if kv:
        k,_,v=kv.decode().partition("=")
        if k in SAFE: ENV[k]=v
TIER_A_URL=ENV["BRAIN_TIER_A_URL"]; TIER_A_MODEL=ENV["BRAIN_TIER_A_MODEL"]
BLOCK=int(ENV["BRAIN_PREFIX_BLOCK"])
STAMP=1790150934.635   # turn_admitted.admitted_ts for rcd616dccf825

class RoStore:
    path=DB
    def __init__(s,mx=None):
        s.c=sqlite3.connect(f"file:{DB}?mode=ro",uri=True); s.c.row_factory=sqlite3.Row; s.mx=mx
    def get(s,t,k):
        r=s.c.execute(f"select * from {t} where key=?",(k,)).fetchone()
        if r is None: return None
        d=dict(r)
        if isinstance(d.get("json"),str):
            j=json.loads(d["json"])
            while isinstance(j,str): j=json.loads(j)
            d["json"]=j
        return d
    def query(s,t,where=None,order=None,limit=None):
        if t=="turns":
            sql="select * from turns where session_id=? and id>?"; a=[where["session_id"],where["id"][">"]]
            if s.mx is not None: sql+=" and id<=?"; a.append(s.mx)
            sql+=" order by id asc"+(f" limit {int(limit)}" if limit else "")
            return [dict(r) for r in s.c.execute(sql,a)]
        rows=[dict(r) for r in s.c.execute(f"select * from {t}")]
        for r in rows:
            if isinstance(r.get("json"),str):
                j=json.loads(r["json"])
                while isinstance(j,str): j=json.loads(j)
                r["json"]=j
        return rows
    def current_session_id(s): return None

from brain.tools.registry import ToolRegistry
from brain.tools.families import register_core_families
from brain.tools.rest import build as build_rest_tools
from brain.app import Config as BrainConfig
from brain.turn.gates import GateStack, GateConfig
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.history import HistorySource, SessionHistory
from brain.context import tier_a_counter
from brain.context.prelude import prelude_for_store
from brain.context.blocks import render_now, render_tail, fit_tail, TailBlock
from brain.context.align import PrefixAligner
from brain.row_keys import system_sha

store=RoStore(mx=7304)
cfg=BrainConfig.from_env()
reg=ToolRegistry(); register_core_families(reg,store=store,gateway=object(),config=cfg)
gates=GateStack(config=GateConfig(),store=store)
reg.register_family("rest",build_rest_tools(gates.rest))
SPECS=reg.specs()

asm=ContextAssembler(pathlib.Path(ENV["BRAIN_PROMPTS_ROOT"]),block=BLOCK,live=LiveBlockSource(store),
    history=HistorySource(store),history_max_blocks=int(ENV["BRAIN_HISTORY_MAX_BLOCKS"]),
    history_robot_label=ENV["BRAIN_HISTORY_ROBOT_LABEL"],history_layout=ENV["BRAIN_HISTORY_LAYOUT"])
asm.set_prelude(prelude_for_store(store).text)
counter=tier_a_counter(TIER_A_URL,TIER_A_MODEL,tools=SPECS,enable_thinking=False)
aligned=asm.align(counter)
assert aligned.tokens_after==16000, aligned.tokens_after
BASE=asm.prefix

# --- the region, rebuilt by hand at the state the 08:05:13 process had -------
reg_h=SessionHistory("reachy",block=BLOCK,max_blocks=int(ENV["BRAIN_HISTORY_MAX_BLOCKS"]),
                     robot_label=ENV["BRAIN_HISTORY_ROBOT_LABEL"],layout=ENV["BRAIN_HISTORY_LAYOUT"])
reg_h.reset(7238)
SUMMARY=(SCR/"summary-known-prefix.txt").read_text()
ok=reg_h.adopt_summary(SUMMARY,7284,at=None,covered=41,verbatim=())
rows=store.query("turns",where={"session_id":"reachy","id":{">":7284}},order="id asc",limit=400)
added=reg_h.append_rows(rows)
print(f"REGION: adopted={ok} rows_read={len(rows)} entries={len(reg_h.entries)} (log said 15)")
aligner=PrefixAligner(counter,block=BLOCK)
reg_h.sealed_blocks=4                      # so seal() wants the 5th, as the 08:08:22 reseal did
res=reg_h.seal(BASE,16000,aligner)
print(f"SEAL: {res.blocks_before}->{res.blocks_after} blocks, prefix -> {res.prefix_tokens_after}, "
      f"filler {res.filler_words} words (log 08:08:22,603 said 4->5, 22400->24000, 1443 filler words)")
SYSTEM=BASE+reg_h.region_text()
print("SYSTEM tokens:",counter(SYSTEM))

# --- the tail ---------------------------------------------------------------
room=asm.live.room(STAMP); self_b=asm.live.self_block(STAMP)
slots=[TailBlock("now",render_now(STAMP,asm.tz),protected=True),
       TailBlock("room",room or ""),TailBlock("self",self_b or ""),
       TailBlock("recall",""),
       TailBlock("user","Ryan: Look up the news about the election in BC.",protected=True),
       TailBlock("system_context","",protected=True)]
fitted,tail_tokens,trunc=fit_tail(slots,budget=asm.tail_budget,count_tokens=asm.count_tokens)
TAIL=render_tail([b for b in fitted if b.name!="system_context"])
print("TAIL (approx tokens):",tail_tokens,"| room chars",len(room or ""),"| self chars",len(self_b or ""))
print("--- ROOM BLOCK (rendered from the store NOW, not from 08:08:55) ---")
print((room or "(empty)")[:600])
print("--- SELF BLOCK ---"); print((self_b or "(empty)")[:400])

MSGS=[{"role":"system","content":SYSTEM},{"role":"user","content":TAIL}]
print("system_sha(recon) =",system_sha(MSGS,SPECS))
print("system_sha(record, ledger 537364) = d4f11f8207918327")
json.dump({"messages":MSGS,"tools":SPECS},open(SCR/"arm0-parts.json","w"))
(SCR/"region.txt").write_text(reg_h.region_text())
print("wrote",SCR/"arm0-parts.json")
