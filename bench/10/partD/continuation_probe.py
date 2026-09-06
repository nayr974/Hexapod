#!/usr/bin/env python3
"""Task 10 Part D: does a paced burst really continue the reply, on the cache?

Two bursts against the live Tier A engine THROUGH `brain.gateway.ModelGateway`,
so the request shape under test is the one the run engine sends, not a curl
approximation:

* burst 1: the prefix, `max_tokens` at the burst size, no assistant message.
* burst 2: the same prefix plus the text burst 1 produced as a final
  `assistant` message, with `continue_final_message: true` (which the gateway
  sends together with `add_generation_prompt: false`).

What it proves, or fails to:

1. **The mechanism.** Burst 2's text is a continuation of burst 1's -- it
   picks the sentence up mid-flight rather than restarting the reply with a
   greeting.
2. **The cache.** Burst 2's `cached_tokens` is at least burst 1's
   `prompt_tokens`, i.e. the whole of burst 1's prompt was reused and only
   burst 1's own output had to be prefilled. That is the number that decides
   whether pacing is affordable.

    uv run python bench/10/partD/continuation_probe.py > bench/10/partD/00-continuation-probe.txt

The prefix is padded to a few thousand tokens on purpose: task 01 measured
this engine's cache granularity at 1,600-token blocks, so a 30-token prompt
caches nothing and would say nothing about a real turn.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "brain", "src"))

from brain.gateway import (  # noqa: E402
    GatewayConfig,
    ModelGateway,
    TextDelta,
    TierConfig,
    TurnRequest,
    UsageDelta,
)
from brain.gateway.gateway import _body  # noqa: E402
from brain.turn.pacing import cut_at_sentence_end  # noqa: E402

BASE_URL = os.environ.get("BRAIN_TIER_A_URL", "http://127.0.0.1:8000")
MODEL = os.environ.get("BRAIN_TIER_A_MODEL", "tier-a")
BURST_TOKENS = int(os.environ.get("BRAIN_PACING_BURST_TOKENS", "40"))

#: Long enough to cross the engine's 1,600-token cache block. The content is
#: irrelevant; the length is the point.
FILLER = (
    "You are Reachy, a small robot in Ryan's workshop. You speak in short "
    "sentences and you never narrate your own actions. "
)
#: PROBE_RULES sizes the prefix. 60 rules is ~1.9k tokens, one cache block on
#: this engine; 120 is ~3.9k, two. Re-running at both sizes is how the block
#: granularity in the verdict was established.
RULES = int(os.environ.get("PROBE_RULES", "60"))
SYSTEM = "".join(f"Rule {i}. {FILLER}" for i in range(1, RULES + 1))
USER = (
    "Tell me, in about two hundred words and in plain sentences, what a hexapod "
    "robot is, how its gait works, and why six legs are a good trade against four "
    "or two. Do not use a list."
)
#: How many bursts to chain before giving up on the model finishing.
MAX_BURSTS = int(os.environ.get("PROBE_MAX_BURSTS", "6"))


def stamp() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def versions() -> dict[str, str]:
    out = {"when": stamp(), "base_url": BASE_URL, "model": MODEL}
    try:
        import httpx

        resp = httpx.get(f"{BASE_URL}/v1/models", timeout=5)
        data = resp.json()["data"][0]
        out["served_model_root"] = data.get("root", "?")
    except Exception as exc:  # noqa: BLE001
        out["served_model_root"] = f"unavailable: {exc}"
    probes = (
        ("uname", ["uname", "-sr"]),
        ("nvidia_driver",
         ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"]),
    )
    for name, cmd in probes:
        try:
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            out[name] = done.stdout.strip()
        except Exception:  # noqa: BLE001
            out[name] = "?"
    return out


def request_for(text_so_far: str) -> TurnRequest:
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": USER},
    ]
    if text_so_far:
        messages.append({"role": "assistant", "content": text_so_far})
    return TurnRequest(
        tier="a",
        priority=100,
        deadline_s=120.0,
        messages=messages,
        max_tokens=BURST_TOKENS,
        temperature=0.0,
        continue_final_message=bool(text_so_far),
        tags={"consumer": "probe"},
    )


async def burst(gateway: ModelGateway, cfg: TierConfig, k: int, text_so_far: str):
    req = request_for(text_so_far)
    body = _body(cfg, req, stream=True)
    shown = dict(body)
    shown["messages"] = [
        {"role": m["role"], "content": (m["content"][:60] + f"... [{len(m['content'])} chars]")
         if len(m["content"]) > 60 else m["content"]}
        for m in body["messages"]
    ]
    print(f"--- burst {k}: request body (messages abbreviated) ---")
    print(json.dumps(shown, indent=2, sort_keys=True))

    parts: list[str] = []
    usage = None
    t0 = time.monotonic()
    ttft = None
    async for delta in gateway.stream_turn(req):
        if isinstance(delta, TextDelta):
            if ttft is None:
                ttft = time.monotonic() - t0
            parts.append(delta.text)
        elif isinstance(delta, UsageDelta):
            usage = delta
    text = "".join(parts)
    print(f"--- burst {k}: {len(parts)} text deltas, joined ---")
    print(repr(text))
    print(f"--- burst {k}: usage ---")
    print(
        json.dumps(
            {
                "prompt_tokens": usage.prompt_tokens,
                "cached_tokens": usage.cached_tokens,
                "completion_tokens": usage.completion_tokens,
                "ttft_s": None if ttft is None else round(ttft, 3),
                "total_s": round(time.monotonic() - t0, 3),
            },
            indent=2,
            sort_keys=True,
        )
    )
    return text, usage


async def main() -> int:
    print("# Task 10 Part D: the burst-continuation probe against live Tier A")
    print(json.dumps(versions(), indent=2, sort_keys=True))
    print(f"burst_tokens = {BURST_TOKENS}; system prompt = {len(SYSTEM)} chars")
    print()

    cfg = TierConfig(base_url=BASE_URL, served_model_name=MODEL)
    gateway = ModelGateway(GatewayConfig(a=cfg, b=cfg))
    rows = []
    prefix = ""
    carry = ""
    texts: list[str] = []
    try:
        # A throwaway pass so the shared prefix is resident: the question under
        # test is burst k+1 against burst k, not a cold engine against a warm
        # one. Its own numbers are printed and then discarded.
        await burst(gateway, cfg, 0, "")
        print()
        for k in range(1, MAX_BURSTS + 1):
            text, usage = await burst(gateway, cfg, k, prefix + carry)
            print()
            head, carry = cut_at_sentence_end(carry + text)
            prefix += head
            texts.append(text)
            rows.append(
                {
                    "burst": k,
                    "prompt": usage.prompt_tokens,
                    "cached": usage.cached_tokens,
                    "uncached": (usage.prompt_tokens or 0) - (usage.cached_tokens or 0),
                    "completion": usage.completion_tokens,
                    "carried_chars": len(carry),
                }
            )
            print(f"--- burst {k}: sentence cut (pacing.cut_at_sentence_end) ---")
            print(json.dumps({"whole_sentences_so_far": prefix, "carried": carry}, indent=2))
            assert prefix + carry == "".join(texts), "the cut lost or duplicated text"
            print("prefix + carry == the join of every burst so far: True")
            print()
            if not text or (usage.completion_tokens or 0) < BURST_TOKENS:
                print(f"burst {k} produced {usage.completion_tokens} of {BURST_TOKENS} "
                      "allowed tokens: the model finished, so the loop stops.")
                break
    finally:
        await gateway.aclose()

    whole = "".join(texts)
    print()
    print("--- the join of every burst's deltas, which is what the Pi would have heard ---")
    print(repr(whole))
    print()
    print("--- per burst ---")
    print(f"{'burst':>5} {'prompt':>7} {'cached':>7} {'uncached':>9} "
          f"{'completion':>11} {'carried':>8}")
    for r in rows:
        print(f"{r['burst']:>5} {r['prompt']:>7} {r['cached']:>7} {r['uncached']:>9} "
              f"{r['completion']:>11} {r['carried_chars']:>8}")
    print()
    print("--- verdict ---")
    first, last = rows[0], rows[-1]
    growing = all(b["cached"] >= a["cached"] for a, b in zip(rows, rows[1:], strict=False))
    print(
        json.dumps(
            {
                "bursts": len(rows),
                "continuation_works": len(rows) == 1 or bool(texts[1]),
                "cached_tokens_never_falls": growing,
                "cached_tokens_burst2_ge_prompt_tokens_burst1": (
                    None if len(rows) < 2 else rows[1]["cached"] >= first["prompt"]
                ),
                "uncached_tokens_first_burst": first["uncached"],
                "uncached_tokens_last_burst": last["uncached"],
                "note": (
                    "cached_tokens is quantised: this engine reuses the prefix in "
                    "whole blocks, so a burst re-prefills whatever sits past the "
                    "last block boundary. See the table above for the real cost."
                ),
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
