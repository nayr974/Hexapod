"""BRIEF 641's receipt: ten of his invitation phrasings, one arm's code.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

Run with PYTHONPATH set to ONE tree's src dirs (before = cc80602a, after =
the 641 build). Each phrasing is built by that tree's ContextAssembler over a
private copy of the read-only mind-row copy, on the bench session id
`bench-641-receipt` (never his `reachy`), and sent to Tier A on gx10-1 through
`ssh ryan@192.168.88.1 curl ... 127.0.0.1:<port>` at priority 2 (nightly).
A read-only tool call (recall_memory, on_my_mind) is executed against the
arm's copy and the reply continued, at most twice; any other tool is answered
"not available on the bench". One JSON line per phrasing.

Usage: receipt.py ARM TREE MASTER_DB OUT_JSONL PORT MODEL
"""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

ARM, TREE, MASTER, OUT, PORT, MODEL = sys.argv[1:7]
TREE = pathlib.Path(TREE)
BENCH_SESSION = "bench-641-receipt"
PHRASINGS = [
    "What's on your mind, robot?",
    "What's up, robot?",
    "What have you been thinking about?",
    "What have you been up to?",
    "Do you have anything to talk about?",
    "Anything on your mind, robot?",
    "What are you up to?",
    "Is there anything you're curious about?",
    "Anything you want to talk about, robot?",
    "What's been on your mind, robot?",
]
BENCH_TOOLS = {"recall_memory", "on_my_mind"}

import asyncio  # noqa: E402

from brain.context.assembly import ContextAssembler, LiveBlockSource  # noqa: E402
from brain.context.blocks import approx_tokens  # noqa: E402
from brain.context.history import HistorySource  # noqa: E402
from brain.context.prelude import prelude_for_store  # noqa: E402
from brain.store import Store  # noqa: E402
from brain.tools import ToolContext, ToolRegistry, ToolsConfig, build_core_families  # noqa: E402


def tier_a(body: dict) -> dict:
    if PORT == "dry":
        return {"choices": [{"message": {"content": "(dry)"}}], "_wall_ms": 0}
    cmd = ["ssh", "ryan@192.168.88.1",
           f"curl -s -m 180 -H 'Content-Type: application/json' --data-binary @- "
           f"http://127.0.0.1:{PORT}/v1/chat/completions"]
    t0 = time.monotonic()
    got = subprocess.run(cmd, input=json.dumps(body), capture_output=True, text=True,
                         timeout=240)
    out = json.loads(got.stdout)
    out["_wall_ms"] = int((time.monotonic() - t0) * 1000)
    return out


def main() -> None:
    work = pathlib.Path(tempfile.mkdtemp(prefix="r641-", dir=str(pathlib.Path(OUT).parent)))
    db = work / "arm.db"
    shutil.copyfile(MASTER, db)
    db.chmod(0o600)
    memdir = work / "memory"
    memdir.mkdir()
    reg = ToolRegistry()
    for family, tools in build_core_families(ToolsConfig()).items():
        reg.register_family(family, tools)
    specs = reg.specs()
    lines = []
    with Store.open(db) as store:
        asm = ContextAssembler(TREE / "prompts", count_tokens=approx_tokens,
                               live=LiveBlockSource(store), history=HistorySource(store))
        pre = prelude_for_store(store, memdir)
        asm.set_prelude(pre.text)
        asm.on_my_mind_held = pre.on_my_mind_held
        asm.on_my_mind_carried = tuple(pre.on_my_mind_wording.items())
        asm.align(approx_tokens)
        for i, phrase in enumerate(PHRASINGS):
            t0 = time.monotonic()
            ctx = asm.build(phrase, speaker="Ryan", session_id=BENCH_SESSION)
            build_ms = round((time.monotonic() - t0) * 1000, 1)
            messages = [dict(m) for m in ctx.messages]
            calls, reply, usage, walls = [], "", [], []
            for _ in range(3):
                body = {"model": MODEL, "messages": messages, "priority": 2,
                        "chat_template_kwargs": {"enable_thinking": False},
                        "max_tokens": 400, "tools": specs}
                got = tier_a(body)
                walls.append(got.get("_wall_ms"))
                usage.append(got.get("usage"))
                msg = (got.get("choices") or [{}])[0].get("message") or {}
                reply += msg.get("content") or ""
                tcs = msg.get("tool_calls") or []
                if not tcs:
                    break
                messages.append({"role": "assistant", "content": msg.get("content") or "",
                                 "tool_calls": tcs})
                for tc in tcs:
                    fn = tc.get("function") or {}
                    name, args = fn.get("name"), fn.get("arguments") or "{}"
                    if name in BENCH_TOOLS:
                        res = asyncio.run(reg.execute(name, args, ToolContext(
                            store=store, session_id=BENCH_SESSION, run_id=f"r641-{ARM}-{i}",
                            turn_source="voice")))
                        result = res.result if res.ok else {"error": res.error}
                    else:
                        result = {"error": f"{name} is not available on the bench"}
                    calls.append({"name": name, "arguments": args})
                    messages.append({"role": "tool", "tool_call_id": tc.get("id"),
                                     "content": json.dumps(result, default=str)[:4000]})
            section = ""
            tail = ctx.messages[-1]["content"]
            if "## He asked what is on my mind" in tail:
                section = tail[tail.index("## He asked what is on my mind"):].split("\n\n")[0]
            lines.append({"arm": ARM, "i": i, "phrase": phrase, "reply": reply,
                          "tool_calls": calls, "usage": usage, "wall_ms": walls,
                          "build_ms": build_ms, "tail_tokens": ctx.tail_tokens,
                          "prefix_tokens": ctx.prefix_tokens, "section": section,
                          "section_tokens_approx": approx_tokens(section) if section else 0,
                          "invited": dict(getattr(ctx, "invited", None) or {}) or None,
                          "system_chars": len(ctx.messages[0]["content"])})
            print(ARM, i, repr(reply[:100]), calls, flush=True)
    with open(OUT, "w") as fh:
        for line in lines:
            fh.write(json.dumps(line, default=str) + "\n")
    shutil.rmtree(work)


main()
