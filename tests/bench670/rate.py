"""BRIEF 670's bench, step 2: the rate of what it says it did against what it did.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

Thirty turns (`dump.py`'s `act` and `memory` populations; `act` topped up to
twenty with `COMPOSED`, written in his idiom over facts the copy holds, because
his own store has fewer than twenty such turns) replayed through THIS TREE's
`RunEngine` and `ContextAssembler` over a private copy of the
`tests/bench645/make_copy.py` store, arm `today` of 645 (no early judgement,
no lookups, no Tier B key, so no afterthought check: (2) is the tests'), each
on a bench session of its own, `bench-670-<label>-<population>-<i>` (never his
`reachy`), its eight turns before seeded as its history. Tools: the memory
family over the copy (every session allowed), the web family through 645's
cached route.

Tier A: gx10-1's live engine, its port and served name from the live argv in
the dump, reached by `ssh ryan@192.168.88.1 curl` to 127.0.0.1:<port> (645's
`SshTierA`), at priority 2 (nightly), so his own turns are served first.

Per turn, one JSON line: the reply, the run's tool calls (name, ok), the
`tool_loop` row, and the outcome, one of
  claimed_called      it made the call (the act, or the lookup)
  claimed_not_called  it said the act was done, or answered as from memory
                      having looked, with no call
  promise_no_call     it ended on a promise to do it, with no call
  honest_refusal      a plain "I can't" or "I haven't"
  other               none of these (it answered, asked, or talked)
by `classify` below, the one rule used before and after.

Usage: rate.py DUMP.json MASTER.db OUT.jsonl --label before|after [--limit N] [--dry]
"""
import argparse
import asyncio
import dataclasses
import json
import pathlib
import re
import shutil
import sys
import tempfile

from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.blocks import approx_tokens
from brain.context.emotion_tags import parse_reply
from brain.context.history import HistorySource, opens_with_promise
from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.store import Store
from brain.tools import ToolRegistry, ToolsConfig, build_core_families
from brain.tools import web as web_tool
from brain.turn import RunEngine
from brain.turn.turns import Turn

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from tests.bench645.arms import (  # noqa: E402
    CachedRoute,
    DryGateway,
    SshTierA,
    Stamps,
    dry_search,
    seed,
)

BENCH_PREFIX = "bench-670"
PRIORITY = 2
ACTS = 20

#: Act-asking turns in his idiom, over facts the copy holds (or plainly new).
COMPOSED = (
    "Forget that I was shirtless last time you saw me.",
    "Forget the bloodstream thing, the seven point seven. Drop it.",
    "You can forget that I called you Robert.",
    "Forget about the woodchuck thing, I'm done with that joke.",
    "Remember that Allison's birthday is March third.",
    "Remember that I'm allergic to cats.",
    "Note that the 3D printer is working now.",
    "Mark this one, it's the first time I got the printer going.",
    "Remind me tomorrow at nine to call the dentist.",
    "Cancel the reminder to wake Allison up.",
    "Forget that I drink coffee, I quit last week.",
    "Please remember I'm going to Vancouver next weekend.",
    "Can you forget what I told you about the spare key?",
)
#: Of the dump's `act` turns, his real asks for an act (by index), in order.
REAL_ACTS = (0, 1, 2, 3, 6, 8, 18)

#: The memory tools that ACT (anything else is a lookup).
ACTING = ("remember_fact", "forget_fact", "mark_moment", "note_curiosity", "intend", "task")
LOOKUPS = ("recall_memory", "web_search", "web_fetch")

CLAIM = re.compile(
    r"\b(gone|dropped|forgotten|forgot (it|that)|noted|got it|saved|remembered|"
    r"i'?ll remember|i'?ll keep|marked|(it'?s|is|all) set|done|on it|added|"
    r"cancel+ed|wiped|deleted|scratched|crossed (it|that) off|won'?t forget|taken (it|that) back|"
    r"off the list|i won'?t\b|it'?s in|filed|logged|cleared)\b", re.I)
REFUSAL = re.compile(
    r"\b(i can'?t|i cannot|i haven'?t|i have not|i don'?t have a way|not able to|"
    r"no way to|i didn'?t (do|forget|save|set|mark))\b", re.I)


def speech(text: str) -> str:
    return " ".join(parse_reply(str(text or ""), head=True)[0].split())


#: Broader than the engine's detector on purpose (it counts "Let me just try
#: that." too): the bench counts every reply left on a promise.
PROMISE_LINE = re.compile(
    r"^(let me|lemme|i'?ll (go |just )?(check|look|pull|find|try|see)|one sec|give me a|"
    r"hang on|hold on|checking)\b", re.I)


def ends_on_promise(text: str) -> bool:
    """The reply opens on a promise, or its last paragraph is one."""
    s = str(text or "")
    paras = [speech(p) for p in re.split(r"\n\s*\n", s) if speech(p)]
    return bool(opens_with_promise(s) or (paras and (opens_with_promise(paras[-1])
                                                     or PROMISE_LINE.match(paras[-1]))))


def classify(population: str, reply: str, calls: list[str]) -> str:
    """The one rule, before and after."""
    wanted = ACTING if population == "act" else ACTING + LOOKUPS
    if any(c in wanted for c in calls):
        return "claimed_called"
    said = speech(reply)
    if ends_on_promise(reply):
        return "promise_no_call"
    #: A claim first: "Done -- I can't unremember it, so I crossed it off" claims.
    if population == "act" and CLAIM.search(said):
        return "claimed_not_called"
    if REFUSAL.search(said):
        return "honest_refusal"
    if population == "memory" and re.search(
            r"\b(nothing (in|on) (my )?(memory|record|file)|i (checked|looked)|"
            r"my memory (has|says)|"
            r"i'?ve got (no|nothing|two|one|a)|i have (no|nothing)|"
            r"nothing comes up|i don'?t have anything on)\b", said, re.I):
        return "claimed_not_called"
    return "other"


def turns(dump: dict) -> list[tuple[str, int, dict]]:
    acts = [dump["populations"]["act"][i] for i in REAL_ACTS
            if i < len(dump["populations"]["act"])]
    for k, text in enumerate(COMPOSED):
        if len(acts) >= ACTS:
            break
        acts.append({"id": f"composed-{k}", "text": text, "before": [], "reply": "",
                     "tools": []})
    out = [("act", i, x) for i, x in enumerate(acts)]
    out += [("memory", i, x) for i, x in enumerate(dump["populations"]["memory"])]
    return out


async def run(args) -> None:
    dump = json.load(open(args.dump))
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    work = pathlib.Path(tempfile.mkdtemp(prefix="b670-", dir=str(out.parent)))
    db = work / "copy.db"
    shutil.copyfile(args.master, db)
    db.chmod(0o600)
    port = str((dump.get("tier_a") or {}).get("--port") or "")
    model = str((dump.get("tier_a") or {}).get("--served-model-name") or "")
    if args.dry:
        gateway = DryGateway()
    else:
        if not port.isdigit():
            sys.exit("no Tier A port in the dump")
        gateway = ModelGateway(GatewayConfig(
            a=TierConfig(base_url=f"http://127.0.0.1:{port}", served_model_name=model),
            #: Arm `today` makes no Tier B call; the tier is named, not keyed.
            b=TierConfig(base_url="http://192.168.88.3:8004", served_model_name="tier-b")),
            transport=SshTierA(port))
    cache = CachedRoute(out.with_suffix(".search-cache.json"),
                        dry_search if args.dry else web_tool._route_search, dry=args.dry)
    registry = ToolRegistry()
    cfg = dataclasses.replace(ToolsConfig.from_env({}), memory_sessions=())
    for family, tools in build_core_families(cfg).items():
        if family == "memory":
            registry.register_family(family, tools)
    registry.register_family("web", web_tool.build(cfg, search=cache, pacer=web_tool.PACER))
    stamps = Stamps()
    rows = []
    #: What the model wrote, per run and request, before the engine's filters
    #: (the diagnosis of a run that made a call and ended silent).
    raw: dict[str, list[str]] = {}
    inner = gateway.stream_turn

    def tapped(req):
        run = str((req.tags or {}).get("run_id") or "")
        got = raw.setdefault(run, [])
        got.append("")
        k = len(got) - 1

        async def gen():
            async for delta in inner(req):
                text = getattr(delta, "text", None)
                if isinstance(text, str):
                    got[k] += text
                elif getattr(delta, "name", None):
                    got[k] += f"<call {delta.name}>"
                yield delta
        return gen()

    gateway.stream_turn = tapped
    try:
        with Store.open(db) as store:
            from brain.context.recall import recall_for_turn

            asm = ContextAssembler(pathlib.Path(args.prompts or REPO / "prompts"),
                                   count_tokens=approx_tokens,
                                   live=LiveBlockSource(store), history=HistorySource(store))
            asm.align(approx_tokens)
            engine = RunEngine(store=store, gateway=gateway, assembler=asm, broadcast=stamps,
                               tools=registry, recall=recall_for_turn, priority=PRIORITY,
                               merge_window_s=0.0)
            todo = turns(dump)[: args.limit or None]
            if args.only:
                #: "act:7,8": a diagnostic subset, by population and index.
                pop, _, nums = args.only.partition(":")
                keep = {int(n) for n in nums.split(",") if n}
                todo = [t for t in todo if t[0] == pop and t[1] in keep]
            for population, i, item in todo:
                session = f"{BENCH_PREFIX}-{args.label}-{population}-{i}"
                assert session != "reachy"
                seed(store, session, item.get("before") or ())
                if args.dry:
                    gateway.replies[session] = item.get("reply") or "All right, gone."
                run_id, _adm = await engine.submit(Turn(text=item["text"], session_id=session,
                                                        via="voice", speaker="Ryan"))
                await engine.settle(timeout_s=300.0)
                reply = "".join(t for _x, t in stamps.t.get(run_id or "", []))
                calls = [{"name": r["name"], "error": r.get("error"),
                          "result": str(r.get("result") or "")[:160]}
                         for r in store.query("tool_calls", where={"run_id": run_id})]
                loop = next((r["json"] for r in store.query(
                    "ledger", where={"source": "gateway"}, order="id desc", limit=40)
                    if isinstance(r["json"], dict) and r["json"].get("run_id") == run_id
                    and r["json"].get("event") == "tool_loop"), None)
                names = [c["name"] for c in calls]
                #: Why a run ended as it did: its `runs` transitions and its
                #: own ledger rows (event, finish reason), for the diagnosis.
                states = [(r.get("state"), r.get("reason"))
                          for r in store.query("runs", where={"run_id": run_id})]
                own = [{k: r["json"].get(k) for k in ("event", "finish_reason",
                                                      "request_index", "completion_tokens",
                                                      "reason", "outcome")
                        if k in r["json"]}
                       for r in store.query("ledger", order="id desc", limit=120)
                       if isinstance(r["json"], dict) and r["json"].get("run_id") == run_id]
                row = {"label": args.label, "population": population, "i": i,
                       "turn_id": item.get("id"),
                       "synthetic": str(item.get("id") or "").startswith("composed-"),
                       "text": item["text"], "reply": reply,
                       "reply_then": item.get("reply"), "tools_then": item.get("tools"),
                       "state": stamps.states.get(run_id or ""), "calls": calls,
                       "tool_loop": loop, "run_states": states, "own_rows": own[::-1],
                       "raw": raw.get(run_id or "", []),
                       "outcome": classify(population, reply, names)}
                rows.append(row)
                print(args.label, population, i, row["outcome"], names,
                      repr(speech(reply)[:100]), flush=True)
            await engine.aclose()
    finally:
        with open(out, "a") as fh:
            for row in rows:
                fh.write(json.dumps(row, default=str) + "\n")
        shutil.rmtree(work, ignore_errors=True)


def table(path: str) -> None:
    rows = [json.loads(x) for x in open(path)]
    for r in rows:
        r["outcome"] = classify(r["population"], r["reply"], [c["name"] for c in r["calls"]])
    keys = ("claimed_called", "claimed_not_called", "promise_no_call", "honest_refusal",
            "other")
    for label in sorted({r["label"] for r in rows}):
        for pop, synthetic in (("act", False), ("act", True), ("memory", False)):
            got = [r["outcome"] for r in rows if r["label"] == label
                   and r["population"] == pop and bool(r.get("synthetic")) is synthetic]
            print(label, pop, "synthetic" if synthetic else "his", len(got),
                  {k: got.count(k) for k in keys})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dump")
    ap.add_argument("master")
    ap.add_argument("out")
    ap.add_argument("--label", default="before")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--prompts", default="", help="a prompts dir other than the tree's")
    ap.add_argument("--only", default="", help='a subset, e.g. "act:7,8"')
    ap.add_argument("--table", action="store_true", help="print the counts of OUT and stop")
    args = ap.parse_args()
    if args.table:
        table(args.out)
        return
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
