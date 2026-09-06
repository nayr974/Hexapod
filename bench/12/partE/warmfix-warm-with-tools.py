"""Task 12 Part E finding 2: does the prefix warm warm the prompt the turn sends?

Two phases, neither of which goes through the brain (the unit is left alone):

1. `--tokenize`: rebuild the running brain's stable prefix the way
   `brain/app.py` start() does -- `resolve_block_size`, `ContextAssembler`,
   the daily prelude, `align(tier_a_counter(...))` -- render the core tool
   families' `specs()`, and ask Tier A's `/tokenize` for the token ids of the
   warm's body with and without a `tools` field. Prints where the two token
   streams first differ, which is what decides how much of the no-tools warm
   the tools-bearing turn can reuse, and what the aligned totals become once
   the template's tools text is counted.

2. `--live N`: N chat completions straight at Tier A (never the brain), each
   the shape `Brain.warm_prefix` sends, streamed for the TTFT and the usage
   row. `--tools` puts the registry's specs on the request.

    uv run python bench/12/partE/warmfix-warm-with-tools.py --tokenize
    uv run python bench/12/partE/warmfix-warm-with-tools.py --live --tools --label after
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import pathlib
import sqlite3
import time

import httpx

from brain.app import WARM_TEXT
from brain.context import ContextAssembler, resolve_block_size, tier_a_counter
from brain.context.prelude import default_memory_root, render_prelude
from brain.tools import ToolRegistry, ToolsConfig, register_core_families

REPO = pathlib.Path(__file__).resolve().parents[3]
TIER_A, MODEL = "http://127.0.0.1:8000", "tier-a"
STORE = pathlib.Path("~/.local/share/hexapod/hexapod.db").expanduser()
PROMPTS = pathlib.Path("/home/ryan/Repos/Hexapod/prompts")


def boundary_row() -> dict:
    """The store's `state.day_boundary`, read-only: what the live prelude used."""
    con = sqlite3.connect(f"file:{STORE}?mode=ro", uri=True)
    try:
        row = con.execute("select json from state where key='day_boundary'").fetchone()
    finally:
        con.close()
    return json.loads(row[0]) if row else {}


def build_assembler():
    found = resolve_block_size(metrics_url=TIER_A)
    counter = tier_a_counter(TIER_A, MODEL)
    asm = ContextAssembler(PROMPTS, block=found.tokens)
    rec = boundary_row()
    day = _dt.date.fromisoformat(rec.get("service_day") or _dt.date.today().isoformat())
    prelude = render_prelude(default_memory_root(STORE), service_day=day,
                             session_id=rec.get("session_id"),
                             count_tokens=asm.count_tokens)
    asm.set_prelude(prelude.text)
    aligned = asm.align(counter)
    return found, asm, aligned, prelude


def specs():
    registry = ToolRegistry()
    register_core_families(registry, store=object(), gateway=object(),
                           config=ToolsConfig.from_env({}))
    return registry.specs()


def tokenize(messages, tools=None, *, strs=False):
    body = {
        "model": MODEL,
        "messages": messages,
        "add_generation_prompt": False,
        "add_special_tokens": False,
        "chat_template_kwargs": {"enable_thinking": False},
        "return_token_strs": strs,
    }
    if tools:
        body["tools"] = list(tools)
    r = httpx.post(f"{TIER_A}/tokenize", json=body, timeout=120.0)
    r.raise_for_status()
    return r.json()


def phase_tokenize() -> None:
    found, asm, aligned, prelude = build_assembler()
    tools = specs()
    block = found.tokens
    print(f"block            {block} tokens ({found.source}: {found.detail})")
    print(f"prelude          {prelude.tokens} tokens, {len(prelude.sources)} file(s), "
          f"day {prelude.service_day}, session {prelude.session_id!r}")
    print(f"bootstrap        {asm.bootstrap_aligned.tokens_before} -> "
          f"{asm.bootstrap_aligned.tokens_after} "
          f"({asm.bootstrap_aligned.tokens_after // block} blocks)")
    print(f"+ prelude        {aligned.tokens_before} -> {aligned.tokens_after} "
          f"({aligned.tokens_after // block} blocks)   <- /health prefix_tokens")
    print(f"tools            {len(tools)} spec(s): {[t['function']['name'] for t in tools]}")

    messages = list(asm.build(WARM_TEXT).messages)
    a = tokenize(messages)
    b = tokenize(messages, tools)
    ta, tb = a["tokens"], b["tokens"]
    print()
    print(f"warm body, no tools   {a['count']} tokens")
    print(f"warm body, tools      {b['count']} tokens  (+{b['count'] - a['count']})")
    n = min(len(ta), len(tb))
    first = next((i for i in range(n) if ta[i] != tb[i]), n)
    print(f"first differing token index  {first}  -> the tools-bearing prompt can "
          f"reuse {(first // block) * block} token(s) ({first // block} block(s)) "
          f"of the no-tools warm")
    strs = tokenize(messages[:1], tools, strs=True)["token_strs"][:24]
    print(f"tools-bearing prompt starts  {''.join(strs)!r}")

    # what the two seals become once the template's tools text is counted
    sys_only = [{"role": "system", "content": asm.prefix}]
    boot_only = [{"role": "system", "content": asm.bootstrap_aligned.text}]
    boot_t = tokenize(boot_only, tools)["count"]
    full_t = tokenize(sys_only, tools)["count"]
    boot_n = tokenize(boot_only)["count"]
    full_n = tokenize(sys_only)["count"]
    print()
    print(f"system message alone, no tools   bootstrap {boot_n} ({boot_n % block} over "
          f"{boot_n // block} block(s)), +prelude {full_n} ({full_n % block} over "
          f"{full_n // block})")
    print(f"system message alone, tools      bootstrap {boot_t} ({boot_t % block} over "
          f"{boot_t // block} block(s)), +prelude {full_t} ({full_t % block} over "
          f"{full_t // block})")
    print(f"tools text costs                 {full_t - full_n} tokens, prepended")
    print(f"stable region uncached per turn  {full_t % block} token(s) "
          f"(what a tools-aware align would recover)")


def phase_live(with_tools: bool, label: str, text: str, max_tokens: int) -> None:
    found, asm, aligned, prelude = build_assembler()
    tools = specs() if with_tools else None
    messages = list(asm.build(text).messages)
    body = {
        "model": MODEL,
        "messages": messages,
        "priority": 0,
        "chat_template_kwargs": {"enable_thinking": False},
        "max_tokens": max_tokens,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if tools:
        body["tools"] = list(tools)
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    t0 = time.monotonic()
    ttft = None
    usage = {}
    out = []
    with httpx.Client(timeout=httpx.Timeout(180.0, connect=5.0)) as client:
        with client.stream("POST", f"{TIER_A}/v1/chat/completions", json=body) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if not payload or payload == "[DONE]":
                    continue
                chunk = json.loads(payload)
                for choice in chunk.get("choices") or ():
                    piece = (choice.get("delta") or {}).get("content")
                    if piece:
                        if ttft is None:
                            ttft = time.monotonic() - t0
                        out.append(piece)
                if chunk.get("usage"):
                    usage = chunk["usage"]
    total = time.monotonic() - t0
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
    print(f"{stamp}  {label:<22} tools={'yes' if tools else 'no ':<3} "
          f"prompt {usage.get('prompt_tokens')}  cached {cached}  "
          f"completion {usage.get('completion_tokens')}  "
          f"TTFT {int((ttft or total) * 1000)} ms  total {int(total * 1000)} ms  "
          f"text {''.join(out)[:40]!r}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tokenize", action="store_true")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--tools", action="store_true")
    ap.add_argument("--label", default="request")
    ap.add_argument("--text", default=WARM_TEXT)
    ap.add_argument("--max-tokens", type=int, default=8)
    a = ap.parse_args()
    if a.tokenize:
        phase_tokenize()
    if a.live:
        phase_live(a.tools, a.label, a.text, a.max_tokens)


if __name__ == "__main__":
    main()
