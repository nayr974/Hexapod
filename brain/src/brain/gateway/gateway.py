"""`ModelGateway`: the brain's one way to reach a language model.

`docs/contracts/model-gateway.md` is the specification. One in-process
client, one `httpx` connection pool per tier, three methods, four error
classes, one ledger row per call. No router, no fallback chain, no breaker
matrix, no provider abstraction beyond one OpenAI-compatible HTTP client per
tier: a tier that is down raises `TierUnavailable` and the caller decides
what silence means.

The wire shape is the one task 03's `bench/03/loadgen.py` ran against these
engines: `priority` as a top-level field (both units run
`--scheduling-policy priority`), `chat_template_kwargs.enable_thinking`,
`stream_options.include_usage` on every stream, and `cached_tokens` read
from `usage.prompt_tokens_details` (both units run
`--enable-prompt-tokens-details`).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import time
from collections.abc import AsyncIterator, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

import httpx

from .embed import EMBED_DIM, Embedder, default_embedder
from .errors import (
    AmbientHeld,
    BadJson,
    DeadlineExceeded,
    EngineError,
    GatewayError,
    ImageLimitExceeded,
    TierUnavailable,
)
from .ledger import InMemoryLedger, LedgerRow, LedgerSink, write_row
from .types import (
    MAX_IMAGES,
    Completion,
    CompletionRequest,
    Delta,
    GatewayConfig,
    JsonRequest,
    Message,
    ReasoningDelta,
    TextDelta,
    TierConfig,
    ToolCallDelta,
    TurnRequest,
    Usage,
    UsageDelta,
    count_images,
)

#: How much of an error body the ledger and the console keep.
BODY_SNIPPET = 2000

#: The priority at which a request stops being the turn's own work and starts
#: being ambient. `docs/contracts/model-gateway.md`: "0 interactive, 1 ambient,
#: 2 nightly". Task 14 Part D.10 makes that number structural: with an
#: `ambient_hold` installed, a Tier A request at this priority or worse does
#: not leave the process while the robot is speaking.
AMBIENT_PRIORITY = 1


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class _Call:
    """Timing and usage for one call; writes exactly one ledger row."""

    __slots__ = ("method", "req", "t0", "ttft_s", "prompt", "cached", "completion", "finish")

    def __init__(self, method: str, req: Any) -> None:
        self.method = method
        self.req = req
        self.t0 = time.monotonic()
        self.ttft_s: float | None = None
        self.prompt: int | None = None
        self.cached: int | None = None
        self.completion: int | None = None
        self.finish: str | None = None

    def first_token(self) -> None:
        if self.ttft_s is None:
            self.ttft_s = time.monotonic() - self.t0

    def take_usage(self, usage: Mapping[str, Any] | None) -> None:
        if not usage:
            return
        self.prompt = usage.get("prompt_tokens", self.prompt)
        self.completion = usage.get("completion_tokens", self.completion)
        details = usage.get("prompt_tokens_details") or {}
        if isinstance(details, Mapping) and details.get("cached_tokens") is not None:
            self.cached = details["cached_tokens"]

    def usage(self) -> Usage:
        return Usage(
            prompt_tokens=self.prompt,
            cached_tokens=self.cached,
            completion_tokens=self.completion,
        )

    def row(self, error: BaseException | None) -> LedgerRow:
        return LedgerRow(
            ts=_now_iso(),
            method=self.method,
            tier=self.req.tier,
            priority=self.req.priority,
            prefix_id=self.req.prefix_id,
            deadline_s=self.req.deadline_s,
            ttft_ms=None if self.ttft_s is None else round(self.ttft_s * 1000, 3),
            total_ms=round((time.monotonic() - self.t0) * 1000, 3),
            prompt_tokens=self.prompt,
            cached_tokens=self.cached,
            completion_tokens=self.completion,
            finish_reason=self.finish,
            error=None if error is None else type(error).__name__,
            error_message=None if error is None else str(error)[:BODY_SNIPPET],
            tags=dict(self.req.tags),
        )


class _Budget:
    """The caller's wall-clock deadline, call to last token."""

    __slots__ = ("deadline_s", "t0", "tier")

    def __init__(self, deadline_s: float | None, t0: float, tier: str) -> None:
        self.deadline_s = deadline_s
        self.t0 = t0
        self.tier = tier

    def remaining(self) -> float | None:
        if self.deadline_s is None:
            return None
        left = self.deadline_s - (time.monotonic() - self.t0)
        if left <= 0:
            raise DeadlineExceeded(
                f"tier {self.tier}: deadline of {self.deadline_s} s passed",
                tier=self.tier,
                deadline_s=self.deadline_s,
            )
        return left


class _ToolCalls:
    """Assembles streamed tool-call fragments into complete calls."""

    __slots__ = ("_by_index", "_order")

    def __init__(self) -> None:
        self._by_index: dict[int, dict[str, str]] = {}
        self._order: list[int] = []

    def add(self, fragment: Mapping[str, Any]) -> None:
        index = int(fragment.get("index") or 0)
        if index not in self._by_index:
            self._by_index[index] = {"id": "", "name": "", "arguments_json": ""}
            self._order.append(index)
        acc = self._by_index[index]
        if fragment.get("id"):
            acc["id"] = fragment["id"]
        function = fragment.get("function") or {}
        if function.get("name"):
            acc["name"] += function["name"]
        if function.get("arguments"):
            acc["arguments_json"] += function["arguments"]

    def flush(self) -> list[ToolCallDelta]:
        out = [
            ToolCallDelta(
                id=self._by_index[i]["id"],
                name=self._by_index[i]["name"],
                arguments_json=self._by_index[i]["arguments_json"],
            )
            for i in self._order
        ]
        self._by_index.clear()
        self._order.clear()
        return out


class _EmbedCall:
    """Timing and accounting for one `embed` call; one ledger row, like the rest.

    The three engine methods share `_Call`, which reads its header fields off a
    request dataclass. `embed` has no request object and no tier, so it carries
    its own: `tier` is the literal "embed", `prompt_tokens` is the WordPiece
    count the embedder fed the model, and `completion_tokens` is the number of
    vectors returned -- the only two counts the call has.
    """

    __slots__ = ("priority", "deadline_s", "tags", "n", "t0", "tokens", "finish")

    def __init__(
        self, priority: int, deadline_s: float | None, tags: dict[str, str], n: int
    ) -> None:
        self.priority = priority
        self.deadline_s = deadline_s
        self.tags = tags
        self.n = n
        self.t0 = time.monotonic()
        self.tokens: int | None = None
        self.finish: str | None = None

    def row(self, error: BaseException | None) -> LedgerRow:
        return LedgerRow(
            ts=_now_iso(),
            method="embed",
            tier="embed",
            priority=self.priority,
            prefix_id=None,
            deadline_s=self.deadline_s,
            ttft_ms=None,
            total_ms=round((time.monotonic() - self.t0) * 1000, 3),
            prompt_tokens=self.tokens,
            cached_tokens=None,
            completion_tokens=self.n,
            finish_reason=self.finish,
            error=None if error is None else type(error).__name__,
            error_message=None if error is None else str(error)[:BODY_SNIPPET],
            tags=dict(self.tags),
        )


class ModelGateway:
    """One client, two tiers. See the module docstring for the contract."""

    def __init__(
        self,
        config: GatewayConfig | None = None,
        *,
        ledger: LedgerSink | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        embedder: Embedder | None = None,
        ambient_hold: Any = None,
    ) -> None:
        self.config = config or GatewayConfig.default()
        self.ledger: LedgerSink = ledger if ledger is not None else InMemoryLedger()
        self._transport = transport
        self._clients: dict[str, httpx.AsyncClient] = {}
        self._embedder = embedder
        #: Task 14 Part D.10: the scheduler's `SpeechHold`, installed by
        #: `Brain._lifespan` the moment the scheduler exists. Duck-typed on
        #: `held()`, `note_held(name)` and `reason` so this module imports
        #: nothing from the scheduler and a test can pass a stub. `None` --
        #: every gateway built outside the brain process -- is the behaviour
        #: this class had before the hold existed.
        self.ambient_hold: Any = ambient_hold

    # ---- lifecycle -----------------------------------------------------

    def client(self, tier: str) -> httpx.AsyncClient:
        """The pool for one tier. Invariant 3: one per tier, never shared."""
        cfg = self.config.for_tier(tier)
        client = self._clients.get(tier)
        if client is None or client.is_closed:
            client = httpx.AsyncClient(
                # Invariant 5: the read budget is the caller's deadline, set
                # per request. Only the connect timeout is configuration.
                timeout=httpx.Timeout(None, connect=cfg.connect_timeout_s),
                limits=httpx.Limits(max_connections=8, max_keepalive_connections=8),
                transport=self._transport,
            )
            self._clients[tier] = client
        return client

    async def aclose(self) -> None:
        for client in list(self._clients.values()):
            with contextlib.suppress(Exception):
                await client.aclose()
        self._clients.clear()

    async def __aenter__(self) -> ModelGateway:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def health(self, tier: str) -> bool:
        """True when the tier's `health_path` answers 200 within connect_timeout_s."""
        cfg = self.config.for_tier(tier)
        try:
            resp = await self.client(tier).get(
                cfg.health_url, timeout=httpx.Timeout(cfg.connect_timeout_s)
            )
        except httpx.HTTPError:
            return False
        return resp.status_code == 200

    # ---- the yield valve, task 14 Part D.10 -----------------------------

    def _check_ambient_hold(self, req: Any) -> None:
        """`REWRITE-PLAN.md` 6.1: ambient consumers yield while it speaks.

        The rule's final form, and the one place it is enforced. Part D shipped
        it as a gate on `Scheduler.run_job`, which holds the jobs the scheduler
        fires and nothing else: Part D.9 then measured a second Tier A ambient
        consumer -- the history summariser, fired by a store view hook rather
        than by a job -- running 34 times *under* the robot's own audio, with
        the hold up, because it is not a job (`docs/results/14-mind-slice-1.md`
        D.9.6, defect D-D1). A registry the summariser could join would have
        fixed that one consumer; keying on `tier` and `priority` fixes every
        consumer, including the ones 6.1 names that do not exist yet (the scene
        gist, enrichment, the nightly jobs).

        Three properties this shape has and a registry does not:

        * **The turn path cannot be held.** A turn is `priority=0` by
          construction (`RunEngine.priority`, `deep_think`, the camera tool,
          recall and the prefix warm are all 0), so the branch is not taken
          for anything a person is waiting on.
        * **Tier B is exempt without an exception.** The floor classifier is
          `priority=1` on tier `b`; there is no list it could be left off.
        * **Nothing is cancelled mid-call.** The check is at the call, so a
          request already streaming when the first token lands finishes -- the
          same decision `SpeechHold` documents ("a hold that is never cleared
          is worse than a hold that is never taken").
        """
        hold = self.ambient_hold
        if hold is None or req.tier != "a" or int(req.priority) < AMBIENT_PRIORITY:
            return
        try:
            if not hold.held():
                return
        except Exception:  # noqa: BLE001 - a broken valve never stops a call
            return
        consumer = str((req.tags or {}).get("consumer") or "ambient")
        reason = str(getattr(hold, "reason", "") or "the robot is speaking")
        with contextlib.suppress(Exception):
            hold.note_held(f"gateway:{consumer}")
        raise AmbientHeld(
            f"tier {req.tier}: {consumer} is ambient (priority {req.priority}) and "
            f"the robot is speaking ({reason})",
            tier=req.tier, priority=int(req.priority), consumer=consumer, reason=reason,
        )

    # ---- the three methods ---------------------------------------------

    async def stream_turn(self, req: TurnRequest) -> AsyncIterator[Delta]:
        """Stream an assistant reply: text, reasoning, tool calls, usage last.

        Cancellation: close the iterator (`aclose`, or leave the `async for`)
        and the HTTP stream is aborted. That is how `chat.abort` reaches the
        engine.
        """
        cfg = self.config.for_tier(req.tier)
        _check_images(req.messages)
        self._check_ambient_hold(req)
        call = _Call("stream_turn", req)
        budget = _Budget(req.deadline_s, call.t0, req.tier)
        body = _body(cfg, req, stream=True)
        error: BaseException | None = None
        written = False

        def record(failure: BaseException | None) -> None:
            # At most one row, written as soon as the last token is in hand:
            # a consumer that stops pulling after the usage delta (it knows
            # the delta is last) must not leave the row unwritten until the
            # generator is collected.
            nonlocal written
            if not written:
                written = True
                write_row(self.ledger, call.row(failure))

        try:
            async with self.client(req.tier).stream(
                "POST",
                cfg.chat_url,
                json=body,
                headers=_headers(cfg),
                timeout=_timeout(cfg, req.deadline_s),
            ) as resp:
                if resp.status_code >= 400:
                    raise _engine_error(req.tier, resp.status_code, (await resp.aread()))
                tools = _ToolCalls()
                lines = resp.aiter_lines()
                while True:
                    remaining = budget.remaining()
                    try:
                        if remaining is None:
                            line = await lines.__anext__()
                        else:
                            line = await asyncio.wait_for(lines.__anext__(), remaining)
                    except StopAsyncIteration:
                        break
                    chunk = _sse_json(line)
                    if chunk is None:
                        if line.strip() == "data: [DONE]":
                            break
                        continue
                    for delta in _deltas(chunk, call, tools):
                        yield delta
                for tool_call in tools.flush():
                    yield tool_call
            record(None)
            # Exactly once, last, whether or not the engine sent a usage block.
            yield UsageDelta(
                prompt_tokens=call.prompt,
                cached_tokens=call.cached,
                completion_tokens=call.completion,
            )
        except GatewayError as exc:
            error = exc
            raise
        except BaseException as exc:
            mapped = _map_transport(exc, tier=req.tier, deadline_s=req.deadline_s)
            error = mapped or exc
            if mapped is None:
                # Cancellation, including the GeneratorExit that `chat.abort`
                # produces when it closes the iterator: re-raised untouched,
                # and still recorded in the ledger by the `finally` below.
                raise
            raise mapped from exc
        finally:
            record(error)

    async def complete(self, req: CompletionRequest) -> Completion:
        """Non-streaming completion: the appraiser, gist, enrichment, nightly."""
        cfg = self.config.for_tier(req.tier)
        call, data = await self._post("complete", req, _body(cfg, req, stream=False))
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        return Completion(
            text=message.get("content") or "",
            usage=call.usage(),
            finish_reason=choice.get("finish_reason"),
        )

    async def complete_json(self, req: JsonRequest) -> dict[str, Any]:
        """`complete` with the caller's JSON schema; the parsed object back.

        Text that does not parse raises `BadJson` with the raw text attached.
        The gateway does not retry; retry policy belongs to the caller.
        """
        cfg = self.config.for_tier(req.tier)
        body = _body(cfg, req, stream=False)
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": req.schema_name, "schema": dict(req.schema), "strict": True},
        }
        _call, data = await self._post("complete_json", req, body)
        choice = (data.get("choices") or [{}])[0]
        raw = (choice.get("message") or {}).get("content") or ""
        try:
            parsed = json.loads(raw)
        except ValueError as exc:
            raise BadJson(f"tier {req.tier}: reply is not JSON ({exc})", raw=raw) from exc
        if not isinstance(parsed, dict):
            raise BadJson(f"tier {req.tier}: reply is JSON but not an object", raw=raw)
        return parsed

    # ---- the embed path (in process, not an engine call) ----------------

    @property
    def embedder(self) -> Embedder:
        """The in-process embedder. Built on first use; see `embed`."""
        if self._embedder is None:
            self._embedder = default_embedder()
        return self._embedder

    async def embed(
        self,
        texts: Sequence[str],
        *,
        query: bool = False,
        deadline_s: float | None = None,
        priority: int = 1,
        tags: Mapping[str, str] | None = None,
    ) -> list[list[float]]:
        """One 384-float unit vector per text, in order. No engine is called.

        `docs/contracts/model-gateway.md`, "The embed path": bge-small is 133 MB
        of ONNX on the CPU provider and a query costs about 3 ms, so it runs in
        this process rather than on a tier whose whole job is the spoken turn.
        It is here, behind the same object, because everything that reaches a
        model in this brain goes through the gateway and writes one `ledger`
        row -- the row's `tier` is the literal `"embed"`, a value no engine tier
        can take.

        The work is CPU-bound and blocking, so it runs on a worker thread: the
        turn engine calls this from the event loop and the loop keeps serving
        the body's websocket while it runs. `deadline_s` is enforced the only
        way a thread allows -- the *caller* stops waiting and `DeadlineExceeded`
        is raised; the thread finishes its batch and its result is dropped.
        Recall's answer to that is the contract's: "proceed without".
        """
        items = list(texts)
        embedder = self.embedder
        call = _EmbedCall(priority, deadline_s, dict(tags or {}), len(items))
        error: BaseException | None = None
        try:
            if not items:
                return []
            vectors = await asyncio.wait_for(
                asyncio.to_thread(embedder.encode, items, query=query), deadline_s
            )
            call.tokens = getattr(embedder, "count_tokens", lambda: None)()
            for vector in vectors:
                if len(vector) != EMBED_DIM:
                    raise EngineError(
                        f"embedder returned {len(vector)} floats, not {EMBED_DIM}",
                        tier="embed",
                        status_code=0,
                        body="",
                    )
            call.finish = "stop"
            return vectors
        except TimeoutError as exc:
            error = DeadlineExceeded(
                f"embed: deadline of {deadline_s} s passed", tier="embed", deadline_s=deadline_s
            )
            raise error from exc
        except GatewayError as exc:
            error = exc
            raise
        except BaseException as exc:
            error = exc
            raise
        finally:
            write_row(self.ledger, call.row(error))

    # ---- the one non-streaming round trip -------------------------------

    async def _post(
        self, method: str, req: Any, body: dict[str, Any]
    ) -> tuple[_Call, dict[str, Any]]:
        cfg = self.config.for_tier(req.tier)
        _check_images(req.messages)
        self._check_ambient_hold(req)
        call = _Call(method, req)
        error: BaseException | None = None
        try:
            async with asyncio.timeout(req.deadline_s):
                resp = await self.client(req.tier).post(
                    cfg.chat_url,
                    json=body,
                    headers=_headers(cfg),
                    timeout=_timeout(cfg, req.deadline_s),
                )
            if resp.status_code >= 400:
                raise _engine_error(req.tier, resp.status_code, resp.content)
            data = resp.json()
            call.first_token()
            choice = (data.get("choices") or [{}])[0]
            call.finish = choice.get("finish_reason")
            call.take_usage(data.get("usage"))
            return call, data
        except GatewayError as exc:
            error = exc
            raise
        except BaseException as exc:
            mapped = _map_transport(exc, tier=req.tier, deadline_s=req.deadline_s)
            error = mapped or exc
            if mapped is None:
                raise
            raise mapped from exc
        finally:
            write_row(self.ledger, call.row(error))


# --------------------------------------------------------------------------
# request and response plumbing
# --------------------------------------------------------------------------


def _check_images(messages: Sequence[Message]) -> None:
    """Tier A takes four images per request; the fifth never leaves here."""
    count = count_images(messages)
    if count > MAX_IMAGES:
        raise ImageLimitExceeded(
            f"{count} image parts in one request; the engines take {MAX_IMAGES}",
            count=count,
            limit=MAX_IMAGES,
        )


def _headers(cfg: TierConfig) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"
    return headers


def _timeout(cfg: TierConfig, deadline_s: float | None) -> httpx.Timeout:
    """Invariant 5: the caller's deadline, never a library default."""
    return httpx.Timeout(deadline_s, connect=cfg.connect_timeout_s)


def _body(cfg: TierConfig, req: Any, *, stream: bool) -> dict[str, Any]:
    """The request body. Invariant 1: `messages` is passed through as given.

    `prefix_id` and `tags` are gateway accounting and are never sent.
    """
    body: dict[str, Any] = {
        "model": cfg.served_model_name,
        "messages": list(req.messages),
        # Invariant 2: forwarded on every request, on both tiers.
        "priority": req.priority,
        "chat_template_kwargs": {"enable_thinking": bool(req.thinking)},
    }
    if req.max_tokens is not None:
        body["max_tokens"] = req.max_tokens
    if getattr(req, "thinking_budget", None):
        # vLLM's own thinking cap. It only means anything with thinking on,
        # so it rides `enable_thinking` and is omitted otherwise: with
        # thinking off there is no reasoning to bound. See `_Header`.
        body["thinking_token_budget"] = int(req.thinking_budget)
    if req.temperature is not None:
        body["temperature"] = req.temperature
    if req.stop:
        body["stop"] = list(req.stop)
    if getattr(req, "continue_final_message", False):
        # Task 10 Part D: the last message is an assistant turn to be
        # continued, not answered. vLLM refuses the pair unless the generation
        # prompt is off, so the two travel together.
        body["continue_final_message"] = True
        body["add_generation_prompt"] = False
    if getattr(req, "tools", None):
        body["tools"] = list(req.tools)
    if stream:
        body["stream"] = True
        body["stream_options"] = {"include_usage": True}
    return body


def _sse_json(line: str) -> dict[str, Any] | None:
    if not line.startswith("data:"):
        return None
    payload = line[len("data:") :].strip()
    if not payload or payload == "[DONE]":
        return None
    try:
        obj = json.loads(payload)
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def _deltas(chunk: Mapping[str, Any], call: _Call, tools: _ToolCalls) -> list[Delta]:
    """One SSE chunk to zero or more deltas. Emitted, never buffered.

    **The thinking field is `reasoning` on this box, not `reasoning_content`**
    -- measured on the wire, 2026-09-06 16:27:32Z, one streaming request to
    Tier A with `chat_template_kwargs: {"enable_thinking": true}`
    (`bench/12/deep-think-6.1/00-reasoning-stream-probe.txt`): 80 chunks, all
    of them `choices[0].delta.reasoning`, zero `reasoning_content`. Both names
    are read because vLLM has used both and the non-streaming reply calls it
    `reasoning` too (task 12 Part C.3).

    A reasoning chunk is a `ReasoningDelta`, which is a **provider event** like
    any other: the run engine re-arms its 120 s inactivity watchdog on every
    delta this yields, so a model that thinks for three minutes and says
    nothing is not a stalled provider. On this box the cadence is one chunk per
    token, 92 ms apart (p50; 86.6-96.5 ms over 80 chunks) -- 11.0 chunks/s,
    which is the same 10.5-10.8 tok/s decode Part C measured.
    """
    out: list[Delta] = []
    for choice in chunk.get("choices") or ():
        delta = choice.get("delta") or {}
        reasoning = delta.get("reasoning_content") or delta.get("reasoning")
        if reasoning:
            call.first_token()
            out.append(ReasoningDelta(text=reasoning))
        content = delta.get("content")
        if content:
            call.first_token()
            out.append(TextDelta(text=content))
        for fragment in delta.get("tool_calls") or ():
            tools.add(fragment)
        if choice.get("finish_reason"):
            call.finish = choice["finish_reason"]
    call.take_usage(chunk.get("usage"))
    return out


def _engine_error(tier: str, status_code: int, body: bytes) -> EngineError:
    text = body.decode("utf-8", "replace")[:BODY_SNIPPET]
    return EngineError(
        f"tier {tier}: HTTP {status_code}: {text}", tier=tier, status_code=status_code, body=text
    )


def _map_transport(
    exc: BaseException, *, tier: str, deadline_s: float | None
) -> GatewayError | None:
    """httpx and asyncio failures onto the contract's four classes."""
    if isinstance(exc, httpx.ConnectError | httpx.ConnectTimeout | ConnectionError):
        return TierUnavailable(f"tier {tier} is not answering: {exc!r}", tier=tier)
    if isinstance(exc, httpx.TimeoutException | TimeoutError):
        return DeadlineExceeded(
            f"tier {tier}: deadline of {deadline_s} s passed ({type(exc).__name__})",
            tier=tier,
            deadline_s=deadline_s,
        )
    if isinstance(exc, httpx.TransportError):
        return TierUnavailable(f"tier {tier} dropped the connection: {exc!r}", tier=tier)
    return None
