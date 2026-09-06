#!/usr/bin/env python3
"""Is the first-clause ABORT clean against the live Tier A engine?

Task 11 addendum, item 1. `brain.turn.engine._one_request` ends request 1 of
`first_clause_hold` by closing the gateway's streaming iterator the moment
`cut_at_first_clause` finds a boundary in the deltas so far: closing it closes
the `httpx` response, and a disconnected client is how vLLM is told to stop
generating. Everything about that is testable offline except the two things
that matter -- whether the ENGINE minds, and whether the continuation that
follows it goes through -- so this script does exactly what the engine does,
once, against the running `tier-a-vllm`:

    1. one streaming request through the brain's own `ModelGateway`, aborted
       (`aclose`) on the first clause boundary, using the same
       `pacing.cut_at_first_clause` the engine uses;
    2. `/metrics` polled until `vllm:num_requests_running` is back to 0, so a
       request left decoding on the engine after the client vanished would
       show up as a number that does not fall;
    3. immediately, one continuation from the aborted text via
       `continue_final_message`, run to the end -- the request that would
       stall if the abort had left the engine confused about the sequence;
    4. the tail of `~/.local/state/hexapod/log/tier-a-vllm.log` since the
       start of the probe, scanned for errors and for vLLM's own
       aborted-request lines (an "Aborted request" line is the engine doing
       what it was asked; a traceback or an ERROR is not).

It talks to the engine directly on port 8000. It does NOT touch the brain, the
robot, or any systemd unit, it writes nothing to the store, and it never reads
`~/.config/hexapod/brain.env` -- Tier A takes no key on this box.

    uv run python bench/11/addendum/abort_probe.py [--runs 1] [--max-tokens 60]

Everything it prints is the record: run it with `| tee`.
"""
from __future__ import annotations

import argparse
import asyncio
import pathlib
import re
import time

import httpx
from brain.gateway import GatewayConfig, ModelGateway, TextDelta, TurnRequest, UsageDelta
from brain.turn.pacing import cut_at_first_clause

LOG = "~/.local/state/hexapod/log/tier-a-vllm.log"
METRICS = "http://127.0.0.1:8000/metrics"
RUNNING_RE = re.compile(r"^vllm:num_requests_running\{[^}]*\}\s+([0-9.]+)", re.M)
WAITING_RE = re.compile(r"^vllm:num_requests_waiting\{[^}]*\}\s+([0-9.]+)", re.M)
#: A line worth a human's attention. `Aborted request` is counted separately:
#: it is the engine reporting that it did what the disconnect asked for.
BAD_RE = re.compile(r"\b(ERROR|Traceback|Exception|CRITICAL|AssertionError)\b")
ABORT_RE = re.compile(r"(?i)abort")

PROMPT = (
    "You are a robot's voice. Answer in two or three sentences, warmly, "
    "starting with a short opening clause."
)
ASK = "Ryan just walked in and asked whether the kitchen light is still on."


async def metrics(client: httpx.AsyncClient) -> tuple[float, float]:
    body = (await client.get(METRICS, timeout=10.0)).text
    running = RUNNING_RE.search(body)
    waiting = WAITING_RE.search(body)
    return (
        float(running.group(1)) if running else -1.0,
        float(waiting.group(1)) if waiting else -1.0,
    )


async def settle(client: httpx.AsyncClient, *, timeout_s: float = 30.0) -> tuple[float, float]:
    """Poll until the engine reports nothing running, or give up loudly."""
    deadline = time.monotonic() + timeout_s
    while True:
        running, waiting = await metrics(client)
        if running == 0.0 and waiting == 0.0:
            return running, waiting
        if time.monotonic() > deadline:
            return running, waiting
        await asyncio.sleep(0.5)


def messages(text_so_far: str = "") -> list[dict]:
    out = [{"role": "system", "content": PROMPT}, {"role": "user", "content": ASK}]
    if text_so_far:
        out.append({"role": "assistant", "content": text_so_far})
    return out


async def one_probe(gw: ModelGateway, client: httpx.AsyncClient, n: int, max_tokens: int) -> int:
    print(f"\n===== probe {n} =====")
    before = await metrics(client)
    print(f"before:            running={before[0]:.0f} waiting={before[1]:.0f}")

    # ---- 1. the aborted request, exactly as `_one_request` does it --------
    req = TurnRequest(
        tier="a",
        priority=0,
        deadline_s=None,
        messages=messages(),
        max_tokens=max_tokens,
        tags={"consumer": "bench", "probe": "abort"},
    )
    t0 = time.monotonic()
    stream = gw.stream_turn(req)
    text = ""
    ttft = None
    aborted = False
    usage_seen = False
    async for delta in stream:
        if isinstance(delta, TextDelta):
            if ttft is None:
                ttft = time.monotonic() - t0
            text += delta.text
            if cut_at_first_clause(text)[0]:
                aborted = True
                break
        elif isinstance(delta, UsageDelta):
            usage_seen = True
    if aborted:
        await stream.aclose()
    t_abort = time.monotonic() - t0
    clause = cut_at_first_clause(text)[0]
    print(f"request 1:         max_tokens={max_tokens} aborted={aborted} "
          f"ttft={0.0 if ttft is None else ttft:.3f}s stopped_at={t_abort:.3f}s")
    print(f"  decoded ({len(text)} chars): {text!r}")
    print(f"  the clause ({len(clause)} chars): {clause!r}")
    print(f"  usage block seen before the abort: {usage_seen}")

    # ---- 2. did the engine actually stop? --------------------------------
    running, waiting = await settle(client)
    print(f"after the abort:   running={running:.0f} waiting={waiting:.0f} "
          f"(+{time.monotonic() - t0:.3f}s)")

    # ---- 3. the continuation, immediately ---------------------------------
    t1 = time.monotonic()
    cont = TurnRequest(
        tier="a",
        priority=0,
        deadline_s=None,
        messages=messages(text),
        max_tokens=max_tokens,
        continue_final_message=True,
        tags={"consumer": "bench", "probe": "continuation"},
    )
    rest = ""
    usage = None
    cont_ttft = None
    async for delta in gw.stream_turn(cont):
        if isinstance(delta, TextDelta):
            if cont_ttft is None:
                cont_ttft = time.monotonic() - t1
            rest += delta.text
        elif isinstance(delta, UsageDelta):
            usage = delta
    print(f"request 2:         ttft={0.0 if cont_ttft is None else cont_ttft:.3f}s "
          f"total={time.monotonic() - t1:.3f}s chars={len(rest)}")
    print(f"  usage: prompt={None if usage is None else usage.prompt_tokens} "
          f"cached={None if usage is None else usage.cached_tokens} "
          f"completion={None if usage is None else usage.completion_tokens}")
    print(f"  continued: {rest!r}")
    print(f"  the whole reply: {(text + rest)!r}")

    running, waiting = await settle(client)
    print(f"after the whole:   running={running:.0f} waiting={waiting:.0f}")
    return 0 if (aborted and rest and running == 0.0) else 1


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--max-tokens", type=int, default=60)
    ap.add_argument("--log", default=LOG)
    a = ap.parse_args()

    log = pathlib.Path(a.log).expanduser()
    log_at_start = log.stat().st_size if log.is_file() else 0
    print(f"# abort_probe.py  {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    print(f"# engine: {METRICS.rsplit('/', 1)[0]}   log: {log} ({log_at_start} bytes)")

    rc = 0
    async with httpx.AsyncClient() as client, ModelGateway(GatewayConfig.default()) as gw:
        version = (await client.get("http://127.0.0.1:8000/version", timeout=10.0)).text
        print(f"# {version.strip()}")
        for n in range(1, a.runs + 1):
            rc |= await one_probe(gw, client, n, a.max_tokens)

    # ---- 4. what the engine wrote about it --------------------------------
    print("\n===== tier-a-vllm.log, everything written during this probe =====")
    new = ""
    if log.is_file():
        with log.open("r", errors="replace") as fh:
            fh.seek(log_at_start)
            new = fh.read()
    lines = new.splitlines()
    print(f"new lines: {len(lines)}")
    for line in lines:
        print(f"  | {line}")
    bad = [line for line in lines if BAD_RE.search(line)]
    aborts = [line for line in lines if ABORT_RE.search(line)]
    print(f"\nlines matching {BAD_RE.pattern}: {len(bad)}")
    for line in bad:
        print(f"  ! {line}")
    print(f"lines mentioning 'abort': {len(aborts)}")
    for line in aborts:
        print(f"  * {line}")
    verdict = "CLEAN" if (rc == 0 and not bad) else "NOT CLEAN"
    print(f"\nverdict: {verdict}")
    return 0 if verdict == "CLEAN" else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
