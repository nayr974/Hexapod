"""Task 61 C live runner over Task 63's qualified private-lifecycle adapter."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import os
import re
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

import httpx

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ADAPTER_PATH = ROOT / "bench/63/gx10-2/adapter.py"
ADAPTER_SHA256 = "041d90651a0565921ea5198d114b7022633b1dc079231ab34e4e637927d3a6cc"
BASE_URL = "http://127.0.0.1:18300"
MODEL = "qwen3.8-flash-next"
POST_CAP = 90
TOKENIZE_CAP = 20
ARM_DEADLINE_S = 60.0
RUN_DEADLINE_S = 590.0


def load_adapter():
    assert hashlib.sha256(ADAPTER_PATH.read_bytes()).hexdigest() == ADAPTER_SHA256
    spec = importlib.util.spec_from_file_location("task63_adapter_live", ADAPTER_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


adapter = load_adapter()
Stamp = adapter.Stamp


def sync_write(path: Path, payload: Any) -> None:
    data = (json.dumps(payload, indent=2, default=str) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)


class PostLedger:
    def __init__(self, out: Path, cap: int = POST_CAP) -> None:
        self.path, self.cap, self.rows = out / "post-tickets.jsonl", cap, []

    def ticket(self, row: dict[str, Any]) -> int:
        if len(self.rows) >= self.cap:
            raise RuntimeError(f"generation POST cap {self.cap} reached")
        item = {"number": len(self.rows) + 1, "wall": time.time(), **row}
        line = (json.dumps(item, separators=(",", ":")) + "\n").encode()
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, line)
            os.fsync(fd)
        finally:
            os.close(fd)
        self.rows.append(item)
        return item["number"]


class TokenLedger:
    KEYS = ("model", "messages", "chat_template_kwargs", "tools",
            "continue_final_message", "add_generation_prompt")

    def __init__(self, out: Path, cap: int = TOKENIZE_CAP) -> None:
        self.path, self.cap, self.rows = out / "tokenize-tickets.jsonl", cap, []

    async def count(self, arm: str, body: dict[str, Any]) -> int:
        if len(self.rows) >= self.cap:
            raise RuntimeError(f"tokenizer POST cap {self.cap} reached")
        payload = {key: body[key] for key in self.KEYS if key in body}
        item = {"number": len(self.rows) + 1, "arm": arm, "wall": time.time(),
                "body_sha256": hashlib.sha256(json.dumps(
                    payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()}
        line = (json.dumps(item, separators=(",", ":")) + "\n").encode()
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, line)
            os.fsync(fd)
        finally:
            os.close(fd)
        self.rows.append(item)
        async with httpx.AsyncClient(base_url=BASE_URL, timeout=ARM_DEADLINE_S,
                                     trust_env=False) as client:
            response = await asyncio.wait_for(
                client.post("/tokenize", json=payload), ARM_DEADLINE_S)
            response.raise_for_status()
            count = int(response.json()["count"])
        item["count"] = count
        sync_write(self.path.with_suffix(".json"), self.rows)
        return count


def meaningful(obj: Any) -> bool:
    if not isinstance(obj, dict):
        return False
    for choice in obj.get("choices") or []:
        delta = choice.get("delta") or {}
        if any(delta.get(key) not in (None, "", [], {}) for key in
               ("content", "reasoning", "reasoning_content", "tool_calls", "function_call")):
            return True
        message = choice.get("message") or {}
        if any(message.get(key) not in (None, "", [], {}) for key in
               ("content", "reasoning", "reasoning_content", "tool_calls", "function_call")):
            return True
    return False


class ObservedStream(httpx.AsyncByteStream):
    def __init__(self, owner: RealTransport, request: int,
                 stream: httpx.AsyncByteStream, deadline: float) -> None:
        self.owner, self.request, self.stream, self.deadline = owner, request, stream, deadline
        self.buffer = b""
        self.closed = False
        self.terminal = False

    async def __aiter__(self):
        iterator = self.stream.__aiter__()
        try:
            while True:
                remaining = self.deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("60 second request wall deadline")
                try:
                    chunk = await asyncio.wait_for(iterator.__anext__(), remaining)
                except StopAsyncIteration:
                    break
                self.owner.mark(self.request, "first_bytes")
                self.buffer += chunk
                self.buffer = self.buffer.replace(b"\r\n", b"\n")
                while b"\n\n" in self.buffer:
                    event, self.buffer = self.buffer.split(b"\n\n", 1)
                    for line in event.splitlines():
                        if not line.startswith(b"data:"):
                            continue
                        data = line[5:].strip()
                        if data == b"[DONE]":
                            self.terminal = True
                            self.owner.mark(self.request, "normal_terminal")
                        else:
                            try:
                                obj = json.loads(data)
                                self.owner.observe(self.request, obj)
                                if meaningful(obj):
                                    self.owner.mark(self.request, "first_content")
                            except (ValueError, UnicodeDecodeError):
                                pass
                self.owner.partial("stream_chunk")
                yield chunk
            if self.buffer.strip() and not self.terminal:
                try:
                    obj = json.loads(self.buffer)
                    self.owner.observe(self.request, obj)
                    if meaningful(obj):
                        self.owner.mark(self.request, "first_content")
                    self.terminal = True
                    self.owner.mark(self.request, "normal_terminal")
                except (ValueError, UnicodeDecodeError):
                    self.owner.outcome(self.request, "unparsed_tail_bytes", len(self.buffer))
        except asyncio.CancelledError:
            self.owner.mark(self.request, "cancelled")
            self.owner.partial("stream_cancelled")
            raise
        except BaseException as exc:
            self.owner.outcome(self.request, "stream_error", type(exc).__name__)
            self.owner.partial("stream_error")
            raise
        finally:
            await self.aclose()

    async def aclose(self) -> None:
        if self.closed:
            return
        self.closed = True
        await self.stream.aclose()
        if not self.terminal:
            self.owner.mark(self.request, "early_close")
        self.owner.mark(self.request, "stream_closed")
        self.owner.partial("stream_closed")


class RealTransport(httpx.AsyncBaseTransport):
    """Transparent live transport with durable request and SSE witnesses."""

    def __init__(self, out: Path, ledger: PostLedger,
                 token_ledger: TokenLedger | None = None,
                 expected_tokens: int | None = None,
                 expected_body_sha: str | None = None) -> None:
        self.out, self.ledger, self.token_ledger = out, ledger, token_ledger
        self.expected_tokens = expected_tokens
        self.expected_body_sha = expected_body_sha
        self.inner = httpx.AsyncHTTPTransport(retries=0)
        self.stamps: list[Stamp] = []
        self.requests: list[dict[str, Any]] = []
        self.metrics: list[dict[str, Any]] = []
        self.accepted = asyncio.Event()
        self.warm_release = asyncio.Event()
        self.foreground_release = asyncio.Event()
        self.warm_dispatched = asyncio.Event()
        self.warm_headers = asyncio.Event()
        self.closed = False

    def mark(self, request: int, event: str, kind: str | None = None) -> None:
        if any(s.request == request and s.event == event for s in self.stamps):
            return
        if kind is None:
            kind = next(r["kind"] for r in self.requests if r["request"] == request)
        self.stamps.append(Stamp(request, kind, event, time.monotonic()))

    def partial(self, stage: str) -> None:
        sync_write(self.out / "transport-partial.json", {
            "stage": stage, "stamps": [asdict(s) for s in self.stamps],
            "requests": [{k: v for k, v in r.items() if k != "body"} for r in self.requests],
            "metrics": self.metrics, "global_posts": len(self.ledger.rows),
        })

    def request_row(self, request: int) -> dict[str, Any]:
        return next(r for r in self.requests if r["request"] == request)

    def outcome(self, request: int, key: str, value: Any) -> None:
        self.request_row(request).setdefault("observed", {})[key] = value

    def observe(self, request: int, obj: dict[str, Any]) -> None:
        observed = self.request_row(request).setdefault(
            "observed", {"content": [], "reasoning": [], "tool_calls": [],
                         "finish_reasons": [], "usage": None})
        for choice in obj.get("choices") or []:
            item = choice.get("delta") or choice.get("message") or {}
            for key in ("content", "reasoning", "reasoning_content"):
                if item.get(key):
                    observed["reasoning" if key != "content" else "content"].append(item[key])
            if item.get("tool_calls"):
                observed["tool_calls"].append(item["tool_calls"])
            if choice.get("finish_reason") is not None:
                observed["finish_reasons"].append(choice["finish_reason"])
        if obj.get("usage") is not None:
            observed["usage"] = obj["usage"]

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        messages = body.get("messages") or []
        last = str(messages[-1].get("content") or "") if messages else ""
        kind = ("foreground" if body.get("stream") and "CURRENT locker" in last
                else "warm" if body.get("stream") else "appraiser")
        if kind == "warm" and not any(m["phase"] == "baseline" for m in self.metrics):
            body_sha = hashlib.sha256(json.dumps(
                body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            if self.expected_body_sha is not None and body_sha != self.expected_body_sha:
                raise RuntimeError(
                    f"live initial warm differs from pre-tokenized body: "
                    f"{body_sha} != {self.expected_body_sha}")
            if self.token_ledger is not None:
                self.token_count = await self.token_ledger.count(self.out.name, body)
                if self.expected_tokens is not None and self.token_count != self.expected_tokens:
                    raise RuntimeError(
                        f"cold-prefix token mismatch before generation: "
                        f"{self.token_count} != {self.expected_tokens}")
            async with httpx.AsyncClient(timeout=2.0, trust_env=False) as client:
                running, waiting, status = await scrape_metrics(client)
            self.metrics.append({"phase": "baseline", "t": time.monotonic(),
                                 "running": running, "waiting": waiting, "status": status})
            if status != 200 or running != 0 or waiting != 0:
                raise RuntimeError(
                    f"acceptance baseline not idle: status={status} "
                    f"running={running} waiting={waiting}")
        raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
        number = len(self.requests) + 1
        ticket = self.ledger.ticket({"arm": self.out.name, "request": number,
                                     "kind": kind, "method": request.method,
                                     "url": str(request.url),
                                     "body_sha256": hashlib.sha256(raw).hexdigest()})
        self.requests.append({"request": number, "ticket": ticket, "kind": kind,
                              "method": request.method, "url": str(request.url),
                              "body_sha256": hashlib.sha256(raw).hexdigest(),
                              "body_bytes": len(raw), "body": body})
        self.mark(number, "dispatch", kind)
        if kind == "warm" and not self.warm_dispatched.is_set():
            self.warm_dispatched.set()
        self.partial("pre_send")
        deadline = time.monotonic() + ARM_DEADLINE_S
        response = await asyncio.wait_for(self.inner.handle_async_request(request), ARM_DEADLINE_S)
        self.mark(number, "send_complete", kind)
        self.mark(number, "headers", kind)
        row = self.request_row(number)
        row["status"] = response.status_code
        if kind == "warm" and not self.warm_headers.is_set():
            self.warm_headers.set()
        self.partial("headers")
        return httpx.Response(response.status_code, headers=response.headers,
                              stream=ObservedStream(self, number, response.stream, deadline),
                              extensions=response.extensions, request=request)

    async def aclose(self) -> None:
        if not self.closed:
            self.closed = True
            await self.inner.aclose()
            self.partial("transport_closed")


METRIC = re.compile(r'^vllm:num_requests_(running|waiting)(?:\{[^}]*\})?\s+([^ ]+)$')


def parse_metrics(text: str) -> tuple[float, float]:
    values = {"running": 0.0, "waiting": 0.0}
    seen: set[str] = set()
    for line in text.splitlines():
        match = METRIC.match(line)
        if match:
            values[match.group(1)] += float(match.group(2))
            seen.add(match.group(1))
    if seen != {"running", "waiting"}:
        raise RuntimeError(f"missing exact running/waiting metrics: {sorted(seen)}")
    return values["running"], values["waiting"]


def memory_snapshot() -> dict[str, Any]:
    fields = {line.split(":", 1)[0]: int(line.split()[1])
              for line in Path("/proc/meminfo").read_text().splitlines()}
    return {"wall": time.time(), "free_kib": fields["MemFree"],
            "available_kib": fields["MemAvailable"],
            "psi": Path("/proc/pressure/memory").read_text()}


def public_texts() -> list[str]:
    texts = []
    for block in adapter.frozen_fixture()["history"].split("\n\n"):
        for line in block.splitlines():
            if line.startswith("Coordinator: "):
                texts.append(line.removeprefix("Coordinator: "))
            elif line.startswith("Assistant: "):
                texts.append(line.removeprefix("Assistant: "))
    return texts


def arm_specs(run_namespace: str) -> list[tuple[int, int, bool, str, str]]:
    rows = []
    orders = ((True, False), (False, True)) * 3
    arm_id = 101
    for pair, order in enumerate(orders, 1):
        for position, enabled in enumerate(order, 1):
            label = f"pair-{pair:02d}-pos-{position}-{'on' if enabled else 'off'}"
            nonce = f"TASK61 C PRIVATE CACHE NAMESPACE {run_namespace} ARM {arm_id:03d}"
            rows.append((pair, position, enabled, label, nonce))
            arm_id += 1
    return rows


async def prepare_bodies(out: Path, token_ledger: TokenLedger,
                         specs: list[tuple[int, int, bool, str, str]]) -> dict[str, dict[str, Any]]:
    """Build all exact arm bodies offline, then tokenize before live generation."""
    out.mkdir()
    prepared: dict[str, dict[str, Any]] = {}
    for index, (_pair, _position, enabled, label, nonce) in enumerate(specs):
        arm_out = out / label
        arm_out.mkdir()
        witness = adapter.WitnessTransport()
        await adapter.one_arm(
            arm_out, enabled=enabled, transport=witness, context_prefix=nonce,
            base_url=BASE_URL, model=MODEL,
            onset_to_foreground_s=3.0 if index == 0 else .1,
            lead_tolerance_s=.15)
        body = witness.requests[0]["body"]
        body_sha = hashlib.sha256(json.dumps(
            body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        count = await token_ledger.count(label, body)
        prepared[label] = {"body_sha256": body_sha, "tokens": count,
                           "nonce": nonce, "offline_lead_s": 3.0 if index == 0 else .1}
    for pair in range(1, 7):
        labels = [label for p, _pos, _enabled, label, _nonce in specs if p == pair]
        counts = [prepared[label]["tokens"] for label in labels]
        if counts[0] != counts[1]:
            raise RuntimeError(f"pair {pair} cold-prefix token mismatch: {counts}")
    sync_write(out / "prepared.json", prepared)
    return prepared


async def scrape_metrics(client: httpx.AsyncClient) -> tuple[float, float, int]:
    response = await client.get("http://127.0.0.1:18300/metrics")
    status = response.status_code
    response.raise_for_status()
    running, waiting = parse_metrics(response.text)
    return running, waiting, status


async def acceptance_waiter(transport: RealTransport) -> None:
    await transport.warm_dispatched.wait()
    await transport.warm_headers.wait()
    warm = next(r for r in transport.requests if r["kind"] == "warm")
    request = warm["request"]
    if warm.get("status") != 200:
        raise RuntimeError(f"warm HTTP status was {warm.get('status')!r}, not 200")
    async with httpx.AsyncClient(timeout=2.0, trust_env=False) as client:
        baseline = next((m for m in transport.metrics if m["phase"] == "baseline"), None)
        if baseline is None or baseline["status"] != 200 or baseline["running"] != 0 \
                or baseline["waiting"] != 0:
            raise RuntimeError("missing exact pre-send idle baseline")
        while True:
            running, waiting, status = await scrape_metrics(client)
            row = {"phase": "poll", "t": time.monotonic(), "running": running,
                   "waiting": waiting, "status": status,
                   "first_content_already": any(s.request == request and s.event == "first_content"
                                                for s in transport.stamps)}
            transport.metrics.append(row)
            transport.partial("acceptance_poll")
            if status == 200 and running > 0:
                if row["first_content_already"]:
                    raise RuntimeError("first meaningful content preceded acceptance witness")
                transport.mark(request, "engine_acceptance", "warm")
                transport.accepted.set()
                transport.partial("engine_acceptance")
                return
            await asyncio.sleep(0.02)


async def real_expiry_case(out: Path, ledger: PostLedger,
                           transport_factory: Any = RealTransport) -> dict[str, Any]:
    """Prove one onset-deferred warm is released once after expiry."""
    from brain.app import Brain, Config
    from brain.context import ContextAssembler, HistorySource
    from brain.gateway import ModelGateway
    from brain.gateway.types import GatewayConfig, TierConfig
    from brain.mind_loop.loop import MindConfig, MindLoop
    from brain.speech_onset import OnsetWriter, set_writer
    from brain.store import Store

    now = [time.time()]
    prior_env = {key: os.environ.get(key) for key in ("BRAIN_SPEECH_ONSET_PATH", "XDG_RUNTIME_DIR")}
    os.environ["BRAIN_SPEECH_ONSET_PATH"] = str(out / "onset.json")
    os.environ["XDG_RUNTIME_DIR"] = str(out / "runtime")
    writer = OnsetWriter(str(out / "onset.json"), clock=lambda: now[0])
    old = set_writer(writer)
    writer.start()
    transport = transport_factory(out, ledger)
    tier = TierConfig(base_url=BASE_URL, served_model_name=MODEL)
    gateway = ModelGateway(GatewayConfig(a=tier, b=tier), transport=transport)
    brain = Brain(Config(prompts_root=str(ROOT / "prompts"), session_id="task61-c-expiry",
                         thinking=False, tier_a_url="", prefix_warm_max_tokens=1))
    brain.gateway = gateway
    try:
        with Store.open(out / "private.db") as store:
            brain.store = store
            seeded = adapter.seed_public_history(store, "task61-c-expiry")
            brain.assembler = ContextAssembler(
                ROOT / "prompts", clock=lambda: now[0], block=1600,
                history=HistorySource(store), history_max_blocks=8)
            loop = MindLoop(store=store, gateway=gateway,
                            config=MindConfig(enabled=True, prompts_root=str(ROOT / "prompts")),
                            clock=lambda: now[0])
            loop._hold.admission = brain.voice_admission.busy
            gateway.ambient_hold = loop._hold
            writer.note_onset(first_voiced_wall=now[0], open_wall=now[0],
                              session_id="task61-c-expiry")
            first = await brain.warm_prefix("task61-c-expiry")
            if not first.get("deferred") or transport.requests:
                raise RuntimeError("expiry preflight did not initially defer")
            now[0] += 31
            await adapter.wait_until(lambda: len(transport.requests) == 1, timeout=5)
            await adapter.wait_until(lambda: bool(brain.warm.get("ok")), timeout=ARM_DEADLINE_S)
            await asyncio.sleep(.1)
            if len(transport.requests) != 1:
                raise RuntimeError("expiry preflight released other than one request")
            rendered = "\n".join(str(m.get("content") or "")
                                  for m in transport.requests[0]["body"]["messages"])
            missing = [text for text in seeded if text not in rendered]
            result = {"initial": first, "resumed_requests": 1, "warm": brain.warm,
                      "clock": "simulated post-terminal +31s; live HTTP latency",
                      "public_history_rows": len(seeded), "missing_history_rows": len(missing),
                      "deferrals": brain.warm_deferrals(), "posts": len(transport.requests),
                      "stamps": [asdict(s) for s in transport.stamps]}
            sync_write(out / "expiry.json", result)
            if missing:
                raise RuntimeError("expiry warm omitted public history")
            return result
    finally:
        brain._stopped = True
        for task in (brain._warm_voice_waiter, brain._warm_resume):
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        await gateway.aclose()
        set_writer(old)
        for key, value in prior_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


async def run(args: argparse.Namespace) -> None:
    args.out.mkdir(parents=True, exist_ok=False)
    ledger = PostLedger(args.out)
    token_ledger = TokenLedger(args.out)
    schedule = adapter.schedule()
    assert schedule["generation_posts"] == 73
    assert schedule["within_prospective_c_cap"] and schedule["within_global_after_b"]
    sync_write(args.out / "schedule.json", schedule)
    started = time.monotonic()
    arms: list[dict[str, Any]] = []
    try:
        run_namespace = hashlib.sha256(str(args.out).encode()).hexdigest()[:16]
        specs = arm_specs(run_namespace)
        sync_write(args.out / "namespace.json", {"run_namespace": run_namespace,
                                                  "arms": [row[3:] for row in specs]})
        prepared = await prepare_bodies(args.out / "preflight", token_ledger, specs)
        expiry_out = args.out / "expiry"
        expiry_out.mkdir()
        expiry = await real_expiry_case(expiry_out, ledger)
        for pair, position, enabled, label, nonce in specs:
            arm_out = args.out / label
            arm_out.mkdir()
            transport = RealTransport(
                arm_out, ledger,
                expected_body_sha=prepared[label]["body_sha256"])
            result = await adapter.one_arm(
                arm_out, enabled=enabled, transport=transport,
                acceptance_waiter=acceptance_waiter, base_url=BASE_URL, model=MODEL,
                acceptance_event="engine_acceptance", real_mode=True,
                acceptance_timeout_s=ARM_DEADLINE_S,
                foreground_timeout_s=ARM_DEADLINE_S,
                request_deadline_s=ARM_DEADLINE_S,
                context_prefix=nonce,
                onset_to_foreground_s=3.0, lead_tolerance_s=.15,
            )
            result["pair"], result["position"] = pair, position
            missing_bodies = []
            expected = public_texts()
            for request in transport.requests:
                if request["kind"] not in {"warm", "foreground"}:
                    continue
                rendered = "\n".join(str(m.get("content") or "")
                                      for m in request["body"].get("messages", []))
                if any(text not in rendered for text in expected):
                    missing_bodies.append(request["request"])
            result["context"]["every_warm_foreground_missing"] = missing_bodies
            result["tokenize_count"] = prepared[label]["tokens"]
            if missing_bodies:
                raise RuntimeError(f"full context missing from requests {missing_bodies}")
            arms.append(result)
            sync_write(args.out / "partial-run.json", {"arms": arms,
                       "posts": len(ledger.rows), "elapsed_s": time.monotonic() - started})
        for pair in range(1, 7):
            counts = [a["tokenize_count"] for a in arms if a["pair"] == pair]
            if len(counts) != 2 or counts[0] != counts[1]:
                raise RuntimeError(f"pair {pair} cold-prefix token mismatch: {counts}")
        async with httpx.AsyncClient(timeout=2.0, trust_env=False) as client:
            running, waiting, status = await scrape_metrics(client)
        final_engine = {"status": status, "running": running, "waiting": waiting}
        if status != 200 or running != 0 or waiting != 0:
            raise RuntimeError(f"engine not idle after C: {final_engine}")
        receipt = {"status": "passed", "mode": "live", "adapter_sha256": ADAPTER_SHA256,
                   "elapsed_s": round(time.monotonic() - started, 3), "arms": arms,
                   "generation_posts": len(ledger.rows), "post_cap": POST_CAP,
                   "tokenizer_posts": len(token_ledger.rows),
                   "pair_token_counts": [[a["tokenize_count"] for a in arms
                                          if a["pair"] == pair] for pair in range(1, 7)],
                   "final_engine": final_engine, "final_load": memory_snapshot(),
                   "expiry": expiry, "schedule": schedule}
        sync_write(args.out / "receipt.json", receipt)
        print(json.dumps({"status": "passed", "arms": len(arms),
                          "generation_posts": len(ledger.rows)}))
    except BaseException as exc:
        sync_write(args.out / "failure.json", {"type": type(exc).__name__, "error": str(exc),
                   "arms": arms, "generation_posts": len(ledger.rows),
                   "elapsed_s": time.monotonic() - started})
        raise


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.dry_run:
        print(json.dumps(adapter.schedule(), indent=2))
        return
    asyncio.run(asyncio.wait_for(run(args), RUN_DEADLINE_S))


if __name__ == "__main__":
    main()
