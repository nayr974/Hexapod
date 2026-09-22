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

    def observe(self, request, obj):
        self.observed = obj

    def outcome(self, request, key, value):
        self.outcome_row = (key, value)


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
        def __init__(self, first_content=False, status=200):
            super().__init__()
            self.requests = [{"request": 1, "kind": "warm"}]
            self.metrics = [{"phase": "baseline", "status": 200,
                             "running": 0.0, "waiting": 0.0}]
            self.stamps = ([c.Stamp(1, "warm", "first_content", 1.0)]
                           if first_content else [])
            self.accepted = asyncio.Event()
            self.warm_dispatched = asyncio.Event()
            self.warm_headers = asyncio.Event()
            self.warm_dispatched.set()
            self.warm_headers.set()
            self.requests[0]["status"] = status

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
        non_200 = AcceptanceOwner(status=503)
        try:
            await c.acceptance_waiter(non_200)
        except RuntimeError as exc:
            assert "HTTP status" in str(exc)
        else:
            raise AssertionError("non-200 acceptance was accepted")
    finally:
        c.scrape_metrics = original_scrape

    assert c.BASE_URL == "http://127.0.0.1:18300"
    assert c.MODEL == "qwen3.8-flash-next"

    class MockInner(httpx.AsyncBaseTransport):
        def __init__(self, block_first=True):
            self.warms = 0
            self.block_first = block_first

        @staticmethod
        def sse(text, finish=None, usage=None):
            obj = {"choices": [{"delta": {"content": text}, "finish_reason": finish}]}
            if usage is not None:
                obj["usage"] = usage
            return ("data: " + json.dumps(obj) + "\r\n\r\n").encode()

        async def handle_async_request(self, request):
            body = json.loads(request.content)
            messages = body.get("messages") or []
            last = str(messages[-1].get("content") or "") if messages else ""
            if body.get("stream") and "CURRENT locker" in last:
                chunks = [self.sse('{"locker":', None), self.sse("23}", "stop",
                          {"prompt_tokens": 1617, "completion_tokens": 2,
                           "prompt_tokens_details": {"cached_tokens": 1600}}),
                          b"data: [DONE]\r\n\r\n"]
                return httpx.Response(200, headers={"content-type": "text/event-stream"},
                                      stream=Chunks(chunks))
            if body.get("stream"):
                self.warms += 1
                if self.warms == 1 and self.block_first:
                    return httpx.Response(200, headers={"content-type": "text/event-stream"},
                                          stream=Blocking())
                chunks = [self.sse("ok", "stop", {"prompt_tokens": 1617,
                          "completion_tokens": 1,
                          "prompt_tokens_details": {"cached_tokens": 1600}}),
                          b"data: [DONE]\r\n\r\n"]
                return httpx.Response(200, headers={"content-type": "text/event-stream"},
                                      stream=Chunks(chunks))
            payload = {"salience": 5, "drive": "curiosity", "impulse": "locker changed",
                       "suggest": "note", "addressed": False}
            data = {"choices": [{"message": {"content": json.dumps(payload)},
                                  "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 1617, "completion_tokens": 24,
                              "prompt_tokens_details": {"cached_tokens": 1600}}}
            return httpx.Response(200, headers={"content-type": "application/json"},
                                  content=json.dumps(data).encode())

        async def aclose(self):
            pass

    made = []
    def factory(out, ledger):
        transport = c.RealTransport(out, ledger)
        transport.inner = MockInner()
        made.append(transport)
        return transport

    def expiry_factory(out, ledger):
        transport = c.RealTransport(out, ledger)
        transport.inner = MockInner(block_first=False)
        made.append(transport)
        return transport

    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        ledger = c.PostLedger(root, cap=20)
        class FakeTokens:
            def __init__(self):
                self.rows = []

            async def count(self, arm, body):
                assert body["model"] == c.MODEL
                self.rows.append({"arm": arm})
                return 17000

        specs = c.arm_specs("OFFLINE-FROZEN-RUN")
        prepared = await c.prepare_bodies(root / "preflight", FakeTokens(), specs)
        assert len(prepared) == 12
        values = iter(((0.0, 0.0, 200), (1.0, 0.0, 200)))
        async def arm_metrics(_client):
            return next(values)
        c.scrape_metrics = arm_metrics
        try:
            arm_out = root / "full-arm"
            arm_out.mkdir()
            transport = factory(arm_out, ledger)
            transport.expected_body_sha = prepared[specs[0][3]]["body_sha256"]
            try:
                arm = await c.adapter.one_arm(
                    arm_out, enabled=True, transport=transport,
                    acceptance_waiter=c.acceptance_waiter, base_url=c.BASE_URL, model=c.MODEL,
                    acceptance_event="engine_acceptance", real_mode=True,
                    acceptance_timeout_s=2, foreground_timeout_s=2, request_deadline_s=2,
                    context_prefix=specs[0][4], onset_to_foreground_s=3.0,
                    lead_tolerance_s=.15)
            except AssertionError as exc:
                raise AssertionError((str(exc), (arm_out / "arm.json").read_text())) from exc
            assert not arm["errors"] and arm["foreground_terminal"]["state"] == "FINAL"
            assert arm["context"]["context_prefix_present"]
            assert arm["requests"][0]["url"] == (
                "http://127.0.0.1:18300/v1/chat/completions")
        finally:
            c.scrape_metrics = original_scrape

        expiry_values = iter(((0.0, 0.0, 200),))
        async def expiry_metrics(_client):
            return next(expiry_values)
        c.scrape_metrics = expiry_metrics
        try:
            expiry_out = root / "expiry"
            expiry_out.mkdir()
            expiry = await c.real_expiry_case(expiry_out, ledger, expiry_factory)
            assert expiry["resumed_requests"] == 1 and expiry["missing_history_rows"] == 0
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
            "full_adapter_arm_and_expiry": True,
            "prepared_body_hash_equivalence": True,
            "exact_live_url_and_model": True,
            "durable_pre_send_cap": True}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(controls()), indent=2))
