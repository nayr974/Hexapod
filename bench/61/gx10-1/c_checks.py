"""Offline controls for Task 61 C's live transport; opens no sockets."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("task61_c_run_checks", HERE / "c_run.py")
assert spec and spec.loader
c = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = c
spec.loader.exec_module(c)


class Chunks(httpx.AsyncByteStream):
    def __init__(self, chunks):
        self.chunks = chunks
        self.closed = False

    async def __aiter__(self):
        for chunk in self.chunks:
            yield chunk

    async def aclose(self):
        self.closed = True


class Blocking(httpx.AsyncByteStream):
    def __init__(self):
        self.closed = False

    async def __aiter__(self):
        await asyncio.Event().wait()
        yield b""

    async def aclose(self):
        self.closed = True


class Owner:
    def __init__(self):
        self.events = []

    def mark(self, request, event, kind=None):
        if event not in self.events:
            self.events.append(event)

    def partial(self, stage):
        pass


async def controls() -> dict:
    metrics = """vllm:num_requests_running{engine=\"0\"} 0.0
vllm:num_requests_running{engine=\"1\"} 1.0
vllm:num_requests_waiting{engine=\"0\"} 0.0
"""
    assert c.parse_metrics(metrics) == (1.0, 0.0)
    for bad in ("vllm:num_requests_running 0\n", "vllm:num_requests_waiting 0\n"):
        try:
            c.parse_metrics(bad)
        except RuntimeError:
            pass
        else:
            raise AssertionError("half metrics series accepted")

    owner = Owner()
    role = b'data: {"choices":[{"delta":{"role":"assistant"}}]}\n\n'
    content = b'data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n'
    stream = c.ObservedStream(owner, 1, Chunks([role[:17], role[17:] + content]),
                              asyncio.get_running_loop().time() + 2)
    seen = [chunk async for chunk in stream]
    assert seen and owner.events.index("first_bytes") < owner.events.index("first_content")
    assert "normal_terminal" in owner.events and "cancelled" not in owner.events
    assert not c.meaningful({"choices": [{"delta": {"role": "assistant"}}]})
    assert c.meaningful({"choices": [{"delta": {"reasoning_content": "x"}}]})

    cancelled_owner = Owner()
    blocked = c.ObservedStream(cancelled_owner, 1, Blocking(),
                               asyncio.get_running_loop().time() + 2)
    task = asyncio.create_task(anext(blocked.__aiter__()))
    await asyncio.sleep(0)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    assert "cancelled" in cancelled_owner.events and "stream_closed" in cancelled_owner.events

    class AcceptanceOwner(Owner):
        def __init__(self, first_content=False):
            super().__init__()
            self.requests = [{"request": 1, "kind": "warm"}]
            self.metrics = [{"phase": "baseline", "status": 200,
                             "running": 0.0, "waiting": 0.0}]
            self.stamps = ([c.Stamp(1, "warm", "first_content", 1.0)]
                           if first_content else [])
            self.accepted = asyncio.Event()

        def mark(self, request, event, kind=None):
            super().mark(request, event, kind)
            self.stamps.append(c.Stamp(request, kind or "warm", event,
                                       asyncio.get_running_loop().time()))

    original_scrape = c.scrape_metrics
    async def accepted(_client):
        return 1.0, 0.0, 200
    c.scrape_metrics = accepted
    try:
        positive = AcceptanceOwner()
        await c.acceptance_waiter(positive)
        assert positive.accepted.is_set() and "engine_acceptance" in positive.events
        negative = AcceptanceOwner(first_content=True)
        try:
            await c.acceptance_waiter(negative)
        except RuntimeError as exc:
            assert "first meaningful content" in str(exc)
        else:
            raise AssertionError("late acceptance witness was accepted")
    finally:
        c.scrape_metrics = original_scrape

    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        ledger = c.PostLedger(root, cap=1)
        assert ledger.ticket({"kind": "warm"}) == 1
        try:
            ledger.ticket({"kind": "foreground"})
        except RuntimeError:
            pass
        else:
            raise AssertionError("post cap did not fail closed")
        assert len((root / "post-tickets.jsonl").read_text().splitlines()) == 1
    return {"status": "passed", "metrics_positive_and_negative": True,
            "acceptance_positive_and_late_negative": True,
            "fragmented_sse_role_not_content": True,
            "meaningful_content_detected": True, "normal_close_not_cancel": True,
            "cancel_close_detected": True,
            "durable_pre_send_cap": True}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(controls()), indent=2))
