"""Task 73 Part C.1 -- RECONSTRUCTION (not a record) of rcd616dccf825's request body.

Everything printed here is derived from: the brain's own assembly code at HEAD,
the store's `turns`/`state` rows, and brain.log's startup + reseal lines for the
process that served the turn (started 2026-09-23 08:05:13, ended 08:18:55).
"""
import json, os, pathlib, sqlite3, sys, hashlib

REPO = "/home/ryan/Repos/Hexapod"
sys.path.insert(0, REPO + "/brain/src")

DB = "/home/ryan/.local/share/hexapod/hexapod.db"
BRAIN_PID = 1170953
SAFE = {"BRAIN_STORE_PATH", "BRAIN_PROMPTS_ROOT", "BRAIN_TIER_A_URL", "BRAIN_TIER_A_MODEL",
        "BRAIN_PREFIX_BLOCK", "BRAIN_HISTORY", "BRAIN_HISTORY_LAYOUT",
        "BRAIN_HISTORY_MAX_BLOCKS", "BRAIN_HISTORY_ROBOT_LABEL", "BRAIN_MAX_TOKENS",
        "BRAIN_THINKING", "BRAIN_ALIGN_PREFIX", "BRAIN_SESSION_ID"}
ENV = {}
for kv in open(f"/proc/{BRAIN_PID}/environ", "rb").read().split(b"\0"):
    if not kv:
        continue
    k, _, v = kv.decode().partition("=")
    if k in SAFE:
        ENV[k] = v

TIER_A_URL = ENV["BRAIN_TIER_A_URL"]          # never printed
TIER_A_MODEL = ENV["BRAIN_TIER_A_MODEL"]
BLOCK = int(ENV["BRAIN_PREFIX_BLOCK"])

# ---------------------------------------------------------------- store shim
class RoStore:
    """Read-only get/query over the live store, the two methods HistorySource uses."""
    path = DB
    def __init__(self, turns_max_id=None):
        self.c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        self.c.row_factory = sqlite3.Row
        self.turns_max_id = turns_max_id
    def get(self, table, key):
        r = self.c.execute(f"select * from {table} where key=?", (key,)).fetchone()
        if r is None:
            return None
        d = dict(r)
        if isinstance(d.get("json"), str):
            j = json.loads(d["json"])
            while isinstance(j, str):
                j = json.loads(j)
            d["json"] = j
        return d
    def query(self, table, where=None, order=None, limit=None):
        assert table == "turns", table
        sid = where["session_id"]
        gt = where["id"][">"]
        sql = "select * from turns where session_id=? and id>?"
        args = [sid, gt]
        if self.turns_max_id is not None:
            sql += " and id<=?"; args.append(self.turns_max_id)
        sql += " order by id asc"
        if limit:
            sql += f" limit {int(limit)}"
        return [dict(r) for r in self.c.execute(sql, args)]
    def current_session_id(self):
        return None

# ---------------------------------------------------------------- the 9 tools
from brain.tools.registry import ToolRegistry
from brain.tools.families import register_core_families
from brain.tools.rest import build as build_rest_tools
from brain.app import Config as BrainConfig

cfg = BrainConfig.from_env()
store = RoStore(turns_max_id=7304)
reg = ToolRegistry()
fams = register_core_families(reg, store=store, gateway=object(), config=cfg)
# the rest family: app.py registers build_rest_tools(self.gates.rest)
from brain.turn.gates import GateStack, GateConfig
gates = GateStack(config=GateConfig(), store=store)
reg.register_family("rest", build_rest_tools(gates.rest))
SPECS = reg.specs()
print("TOOLS:", len(SPECS), [s["function"]["name"] for s in SPECS])

# ---------------------------------------------------------------- assembler
from brain.context.assembly import ContextAssembler
from brain.context.history import HistorySource
from brain.context import tier_a_counter
from brain.context.prelude import prelude_for_store
from brain.context.blocks import render_now, render_tail, fit_tail, TailBlock
from brain.row_keys import system_sha

asm = ContextAssembler(
    pathlib.Path(ENV["BRAIN_PROMPTS_ROOT"]),
    block=BLOCK,
    live=None,
    history=HistorySource(store),
    history_max_blocks=int(ENV["BRAIN_HISTORY_MAX_BLOCKS"]),
    history_robot_label=ENV["BRAIN_HISTORY_ROBOT_LABEL"],
    history_layout=ENV["BRAIN_HISTORY_LAYOUT"],
)
pre = prelude_for_store(store)
print("PRELUDE: service_day", pre.service_day, "tokens", pre.tokens, "sources", len(pre.sources))
asm.set_prelude(pre.text)

counter = tier_a_counter(TIER_A_URL, TIER_A_MODEL, tools=SPECS, enable_thinking=False)
aligned = asm.align(counter)
print(f"ALIGN: {aligned.tokens_before} -> {aligned.tokens_after} "
      f"(+{aligned.padding_tokens}); bootstrap sealed at {asm.bootstrap_aligned.tokens_after}")
print("LOG SAID (08:05:13,770): 5 bootstrap files, prefix 13019 -> 16000 (+2981), "
      "bootstrap sealed at 14400")
json.dump({"prefix_text": asm.prefix}, open("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/t73/prefix.json", "w"))
