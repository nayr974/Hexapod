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
import logging
import threading
import time
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import httpx

from .. import job_meter
from ..row_keys import (
    ABORTED_BY,
    ABORTED_BY_PREEMPT,
    ABORTED_IN,
    ABORTED_IN_IN_FLIGHT,
    ABORTED_IN_WAITING,
    FINISH_LENGTH,
    STRUCTURED,
    STRUCTURED_CONSUMER,
    STRUCTURED_CUT_OFF,
    STRUCTURED_SCHEMA,
    SWALLOWED_SITE_AMBIENT_HOLD,
    UNCACHED_DERIVED,
    UNCACHED_DERIVED_FROM,
    UNCACHED_DERIVED_TTFT,
    system_sha,
)
from . import deferrable
from .embed import EMBED_DIM, Embedder, default_embedder
from .errors import (
    TIER_NOT_ANSWERING,
    AmbientAborted,
    AmbientHeld,
    BadJson,
    DeadlineExceeded,
    EngineError,
    GatewayError,
    ImageLimitExceeded,
    PoolExhausted,
    PoolPreempted,
    TierUnavailable,
)
from .ledger import InMemoryLedger, LedgerRow, LedgerSink, write_row
from .pool import (
    HIS_POOL_WAIT_S,
    POOL_ACQUIRE_S,
    POOL_MAX_CONNECTIONS,
    Lease,
    Pool,
    cancel_once,
    closed,
    guarded,
    is_his,
)
from .types import (
    MAX_IMAGES,
    Completion,
    CompletionRequest,
    Delta,
    GatewayConfig,
    GatewayUnconfigured,
    JsonReply,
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

log = logging.getLogger("brain.gateway")

#: How much of an error body the ledger and the console keep.
BODY_SNIPPET = 2000

#: The priority at which a request stops being the turn's own work and starts
#: being ambient. `docs/contracts/model-gateway.md`: "0 interactive, 1 ambient,
#: 2 nightly". Task 14 Part D.10 makes that number structural: with an
#: `ambient_hold` installed, a Tier A request at this priority or worse does
#: not leave the process while the robot is speaking.
AMBIENT_PRIORITY = 1

#: BRIEF 665: the inner life's lane, one behind `AMBIENT_PRIORITY`, so the warm
#: of his prefix (`app.WARM_PRIORITY`, 1) is served ahead of its passes by the
#: engine's `--scheduling-policy priority` (lower first). Its passes made 20 to
#: 57 calls of 48 to 68 thousand tokens in the quiet before his slow answers to
#: a bid, and evicted his prefix. Still ambient: his voice aborts it.
INNER_LIFE_WIRE_PRIORITY = AMBIENT_PRIORITY + 1

#: The tiers the speech hold covers, task 18's 2026-09-07 ruling. Part D.10
#: shipped the hold as "Tier A at `priority >= 1`", and the engine-contention
#: audit of Ryan's spoken sessions (`docs/results/18-mind-slice-2.md`,
#: "Engine contention during Ryan's spoken sessions") measured what that left
#: out: a `mind.intent` call on **tier b at priority 1** straddling a third of
#: the replies' audio windows at p50 ~2.2 s, 44 to 72 of them a session. Both
#: tiers decode on the same GB10, so "Tier B is free while Tier A speaks" was
#: never true of the GPU; it was only ever true of the tier's queue.
#:
#: What stays exempt is not a tier but the **turn's own path** -- see
#: `HOLD_EXEMPT_TAG`. 6.1's "the floor classifier is exempt" is that exemption,
#: and it is now stated as what it always meant: a person is waiting on that
#: call, so it is not ambient however its priority field is set.
HELD_TIERS: frozenset[str] = frozenset({"a", "b"})

#: The turn path's opt-out from the speech hold, task 18's 2026-09-07 ruling.
#:
#: Every call a person is waiting on is `priority = 0` by construction and
#: never reaches the hold's branch -- with one inherited exception. The floor
#: classifier runs at `FLOOR_CLASSIFY_PRIORITY = 1` on tier b
#: (`brain/turn/gates.py`, carried verbatim from RRRobot's `engine.py:644-657`)
#: and it is a **gate call on the turn's own path**: 6.1 exempts it by name
#: ("the floor classifier is exempt, since it runs on Tier B at 2 % duty"),
#: and holding it would make a person wait for the robot to stop talking
#: before it could decide whether they were talking to it.
#:
#: While the hold was Tier A only that exemption was structural and needed no
#: tag. Now that tier b is held it needs a name, and this is the name: a
#: request with `tags["hold_exempt"] = "turn_path"`, or one whose `tags["kind"]`
#: is in `TURN_PATH_KINDS`, is on the turn's path and is never held. The second
#: form exists so `gates.py` -- which already tags every classify call
#: `kind=floor-classify` -- keeps its exemption without an edit, and so that
#: the exemption is a list of two entries in one file rather than a convention
#: spread over the callers.
HOLD_EXEMPT_TAG = "hold_exempt"
HOLD_EXEMPT_TURN_PATH = "turn_path"
#: BRIEF 660 (planning's ruling on the ADDED item): AN AFTERTHOUGHT CORRECTION'S
#: OWN REMARK RUN. His ruling for corrections is "At once", and the one spoken so
#: far came 6.0 s after the reply (a 3.5 s words call, then the voice): its
#: words call starts while the reply still plays, so this hold would refuse it.
#: It is exempt by this tag, stamped by the engine only on the requests of a
#: correction's follow-up (`afterthought.Afterthought.corrects`). Not the GPU
#: contention 6.1 guards: its check starts at the reply's LAST synthesised
#: chunk (675b), so the call runs under playback, not synthesis. Every other
#: ambient call, an addition's and an ordinary remark's included, is held.
HOLD_EXEMPT_CORRECTION = "afterthought_correction"
TURN_PATH_KINDS: frozenset[str] = frozenset({"floor-classify"})

#: **The past-prefill exemption** (task 18 Part E; the ruling recorded at the
#: close of task 14, `docs/rules/brain-core.md` section 8). A consumer sets
#: `tags[AMBIENT_EXEMPT_TAG] = EXEMPT_PAST_PREFILL` on a request to say: abort
#: me freely while I am still prefilling, but once my first token is out, let
#: me finish. It is opt-in and per call, not per consumer, so the history
#: summariser asks for it only on the calls the ruling exempts -- the ones at
#: ceiling + `BRAIN_HISTORY_FOLD_BACKSTOP_BLOCKS`, where the alternative is a
#: region that grows without bound.
#:
#: **Only a STREAMING call can earn it**, and that is the whole reason the
#: summariser moved to `stream_turn`: on a non-streaming call the first byte
#: of the response arrives when the response does, so "past its prefill" has
#: no signal before completion and the flag below is never set. A time-based
#: proxy from the fitted prefill rate (task 12: `TTFT = 102 ms + 0.484 ms x
#: uncached token`) was the alternative and was not taken -- it would have
#: exempted a call whose prefill was *queued* behind another request rather
#: than done, which is exactly the case the exemption must not cover.
AMBIENT_EXEMPT_TAG = "ambient_exempt"
EXEMPT_PAST_PREFILL = "past_prefill"


def _is_turn_path(req: Any) -> bool:
    """Is this call on the turn's own path? Task 18's 2026-09-07 ruling.

    See `HOLD_EXEMPT_TAG`. Two forms, both read off the request's own tags so
    that no consumer has to register anywhere: the explicit opt-out, and the
    `kind` the floor gate already stamps on every classify call.
    """
    tags = getattr(req, "tags", None) or {}
    if str(tags.get(HOLD_EXEMPT_TAG) or "") == HOLD_EXEMPT_TURN_PATH:
        return True
    return str(tags.get("kind") or "") in TURN_PATH_KINDS


#: **The holder's own continuation** (2026-10-13). The tag `engine.py`'s
#: `_burst_request` already stamps on every continuation of a run, and the
#: second half of the exemption `_is_holder_continuation` asks for.
#:
#: The owner half alone -- `hold.run_id == tags["run_id"]` -- would exempt ANY
#: ambient call a holding run happens to make under the same id: a `mind.intent`
#: or a classify issued mid-run would slip the hold in silence, which is a new
#: hole with no test pointing at it. This tag names the continuation
#: specifically rather than the run generally, and it is tested for PRESENCE
#: (`in`), never truthiness: `str(run.bursts + 1)` is never empty today, and a
#: burst numbered `0` tomorrow must not read as absent.
#:
#: **WITHDRAWN AS A CONDITION OF THE EXEMPTION, 2026-10-16 (task 208).** The
#: tag is still stamped by `_burst_request` and still names which burst a
#: request is; it is no longer consulted here, and nothing else reads it.
#:
#: The sentence this comment used to carry -- "`engine.py`'s `_request_for` (a
#: run's FIRST request)" -- ASSERTED A PROPERTY THE CODE DOES NOT HAVE.
#: `_request_for` has one call site, `:2723` inside `_stream_continuous`, which
#: is RE-ENTERED after every tool pass, so it builds a run's first request AND
#: every post-tool request after it. With `burst` required, a social run that
#: called a tool took its own hold on a later request's first token and was
#: killed by that hold on the request after it: `rd9d19c72d90b`,
#: 2026-10-16T07:39:07.707Z, with the 2026-10-13 fix live (results 208).
#:
#: So the exemption now names the RUN: a request carrying the holder's own
#: `run_id` is the holder's continuation whatever builder made it. What bounds
#: it is the owner half -- a caller must already know the id of the run
#: currently holding the speech hold -- and that half still FAILS CLOSED on a
#: missing owner at either end (`SpeechHold.is_held_for`), which is what keeps
#: the admission holder (no owner, `held()` True) from becoming a blanket pass.
#: The sites that can stamp a `run_id` tag on a gateway request are enumerated
#: by AST and pinned in `tests/rules/test_yield.py`
#: (`test_every_site_that_can_stamp_a_run_id_tag_is_declared`), which is where
#: the closed-set argument lives now: a comment cannot fail, and that census
#: does. Today they are the two turn builders and `turn/enrolment_wake.py`'s
#: two calls, which pass the ENGINE's priority (0) and so never reach here.
#:
#: A THIRD condition, `consumer == "turn"`, was offered and DELIBERATELY NOT
#: TAKEN (gx10-1's call, 2026-10-13; NOT Ryan's -- he ruled only
#: that the bug be fixed rather than worked around, and this narrowing is a
#: worker's engineering choice, recorded here as one). It would narrow the surface further, and
#: it would make the exemption lapse IN SILENCE the day a burst path tags a
#: different consumer -- putting the 03:35 fault back with nothing pointing at
#: it. A guard that stops guarding without saying so is worse than a slightly
#: wider surface. That reasoning is the whole of why 208 widened rather than
#: narrowed: `burst` was exactly such a guard, and it lapsed in silence.
BURST_TAG = "burst"
RUN_ID_TAG = "run_id"


def _is_holder_continuation(hold: Any, req: Any) -> bool:
    """Is this request the speaking run's OWN continuation? FAILS CLOSED.

    The whole of 2026-10-13's fix on this side. `social/submit.py` sends a
    remark at `AMBIENT_PRIORITY` on tier a deliberately, so that a voice turn of
    Ryan's can cancel it before its first token; with
    `BRAIN_DECODE_PACING=first_clause_hold` a remark longer than its first
    clause needs a second request, and the run's own first delta has by then
    taken the speech hold. Before this, that continuation raised `AmbientHeld`
    and killed the run that was already speaking -- 16 of 16 social runs that
    sent one, against 0 of 26 that did not. The hold exists to protect the
    audio; the continuation IS that audio.

    ONE condition, since 2026-10-16 (task 208):

    * `hold.is_held_for(tags["run_id"])` -- the hold is the one THIS run's own
      first token took. The `None` rule lives in `SpeechHold.is_held_for`: no
      owner matches nothing, and `None` does not match `None`.

    A second condition, `BURST_TAG` present, stood here from 2026-10-13 to
    2026-10-16 to make the exemption the continuation's rather than the run's.
    It was too narrow and it killed the thing it was guarding: `_request_for`
    builds every POST-TOOL request of a run and stamps no `burst`, so a social
    run that called a tool died on its own hold at the request after the one
    that took it (`rd9d19c72d90b`, 2026-10-16T07:39:07.707Z, with the
    2026-10-13 fix live). See `BURST_TAG` above for what bounds the surface
    now and where that bound is tested.

    Anything unreadable is NOT exempt. A hold double without `is_held_for`, a
    valve that raises, tags that are not a mapping: every one of those leaves
    the request held, which is the direction that costs an appraisal rather
    than Ryan's reply.
    """
    tags = getattr(req, "tags", None) or {}
    if not isinstance(tags, Mapping):
        return False
    asks = getattr(hold, "is_held_for", None)
    if not callable(asks):
        return False
    try:
        return bool(asks(tags.get(RUN_ID_TAG)))
    except Exception:  # noqa: BLE001 - an unreadable owner is not an exemption
        log.warning("yield: the hold's owner could not be read", exc_info=True)
        return False


def _yields_to_voice(req: Any) -> bool:
    """BRIEF 673: does this one-shot call yield to clause 0's voice? Tier B
    (it shares gx10-2's GPU with the voice), ambient priority (a person waits
    on no priority-0 call but the judgement, which yields on its own,
    `LateContext.yield_to_voice`; the reply's camera look is one his answer
    waits on), and never the turn's path (the floor classifier decides
    whether his next words are to the robot)."""
    return (str(req.tier) == "b" and int(req.priority) >= AMBIENT_PRIORITY
            and not _is_turn_path(req))


def _read_left_attempt(send: asyncio.Future[Any]) -> None:
    """BRIEF 924: the done-callback of a yielding call's attempt its caller
    left in flight (its own cancel: a newer exchange stops the appraisal,
    `ExchangeAppraiser._stop`, aborting the call AND cancelling its task). The
    attempt then ends in the abort's `AmbientAborted`, which nobody awaited:
    asyncio's "Task exception was never retrieved" ERROR (live 12-09
    23:11:37Z). An abort for his voice is not an error line: read here, at
    INFO; any other exception keeps its ERROR line, with its traceback."""
    if send.cancelled():
        return
    error = send.exception()
    if error is None:
        return
    if isinstance(error, AmbientAborted):
        log.info("yield: an attempt its caller left ended aborted (%s)", error)
        return
    log.error("yield: an attempt its caller left failed", exc_info=error)


class _VoiceYielding:
    """BRIEF 673: one yielding call: its attempt in flight, the window it
    yielded to, and whether it has gone again (once)."""

    __slots__ = ("consumer", "reissued", "send", "window")

    def __init__(self, consumer: str) -> None:
        self.consumer = consumer
        self.send: asyncio.Future[Any] | None = None
        self.window: Any = None
        self.reissued = False


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class _Call:
    """Timing and usage for one call; writes exactly one ledger row."""

    __slots__ = ("method", "req", "t0", "ttft_s", "prompt", "cached", "completion",
                 "reasoning", "finish", "request_id", "aborted_in", "aborted_by")

    def __init__(self, method: str, req: Any) -> None:
        self.method = method
        self.req = req
        self.t0 = time.monotonic()
        self.ttft_s: float | None = None
        self.prompt: int | None = None
        self.cached: int | None = None
        self.completion: int | None = None
        self.reasoning: int | None = None
        self.finish: str | None = None
        #: The engine's `id` for this call. See `LedgerRow.request_id`.
        self.request_id: str | None = None
        #: BRIEF 817: where an abort found this call (`row_keys.ABORTED_IN`),
        #: set by `_aborted_in` in the call's `finally`; None if not aborted.
        self.aborted_in: str | None = None
        #: BRIEF 822: what stopped it (`row_keys.ABORTED_BY`), set with
        #: `aborted_in`: the abort's own reason, or `preempt`.
        self.aborted_by: str | None = None

    def take_request_id(self, value: Any) -> None:
        """The engine's own id, taken ONCE -- the first non-empty wins.

        A streamed response repeats the same `id` on every chunk, so this is
        called per chunk and must be idempotent; keeping the first also means a
        provider that ever changed it mid-stream could not silently rewrite what
        the row says. Anything that is not a non-empty string is ignored rather
        than stored, so a row never carries `""` or a number for an id.
        """
        if self.request_id is not None:
            return
        if isinstance(value, str) and value.strip():
            self.request_id = value.strip()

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
        # The reasoning count is NESTED, like `cached_tokens` and unlike every
        # other count here: this engine puts it at
        # `usage.completion_tokens_details.reasoning_tokens`, not at
        # `usage.reasoning_tokens` (vLLM 0.1.dev20073+g8e685d198, verified on
        # 84 real responses -- `bench/32/route2/00-thinking-off.txt` and the
        # task 40 budget sweep, where the top-level key is absent on every
        # one). Absent stays absent: a call the engine sent no
        # `completion_tokens_details` for leaves this `None`, which means the
        # ENGINE RETURNED NO COUNT -- not "not asked to think". A thinking-OFF
        # call on this engine reports `0`, not nothing: 1,010 turn calls from
        # 2026-09-18 to 09-25 read `0` and none read `None`, while every turn
        # call before 09-18 read `None`, because the field arrived with an
        # engine change. The request's own `thinking` flag
        # (`turn/rows.py:631-633`) is the field that says what was asked.
        # See `ledger.LedgerRow.reasoning_tokens`, which said the opposite of
        # this comment until results 109 Part A s6 read the engine.
        c_details = usage.get("completion_tokens_details") or {}
        if isinstance(c_details, Mapping) and c_details.get("reasoning_tokens") is not None:
            self.reasoning = c_details["reasoning_tokens"]

    def usage(self) -> Usage:
        return Usage(
            prompt_tokens=self.prompt,
            cached_tokens=self.cached,
            completion_tokens=self.completion,
        )

    def row(self, error: BaseException | None) -> LedgerRow:
        row = _with_derived_uncached(_with_extra(self.req, self._row(error)))
        if isinstance(self.req, JsonRequest):
            #: BRIEF 943 (e): a structured call's row says so, with its
            #: consumer, and a `length` finish marks it cut off -- the
            #: gateway's own facts, after the caller's extra.
            marks: dict[str, Any] = {
                STRUCTURED: True, STRUCTURED_SCHEMA: str(self.req.schema_name),
                STRUCTURED_CONSUMER: str((self.req.tags or {}).get("consumer") or "")}
            if self.finish == FINISH_LENGTH:
                marks[STRUCTURED_CUT_OFF] = True
            row = replace(row, extra={**dict(row.extra or {}), **marks})
        if self.aborted_in is None:
            return row
        #: BRIEF 817: the gateway's own fact, after the caller's extra, so a
        #: caller's key of the same name cannot hide it.
        return replace(row, extra={**dict(row.extra or {}), ABORTED_IN: self.aborted_in,
                                   ABORTED_BY: self.aborted_by})

    def _row(self, error: BaseException | None) -> LedgerRow:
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
            reasoning_tokens=self.reasoning,
            finish_reason=self.finish,
            request_id=self.request_id,
            #: TASK 46 INSTRUMENT B. The fingerprint of the rendered system
            #: message this call sent, so warm-versus-turn byte equality is a
            #: comparison and not an inference from the next turn's
            #: `cached_tokens`. Hashed HERE, at row time, and never before the
            #: request goes out: the row is written in `stream_turn`'s
            #: `finally`, so the digest costs the first token nothing.
            system_sha=system_sha(getattr(self.req, "messages", None),
                                  getattr(self.req, "tools", None)),
            error=None if error is None else type(error).__name__,
            error_message=None if error is None else str(error)[:BODY_SNIPPET],
            tags=dict(self.req.tags),
        )


#: BRIEF 665 (c): the engine's first-token cost, `TTFT = 237.9 ms + 0.4715 ms
#: per uncached token` (results 69, `docs/results/69-performance-baseline.md`
#: :177, 2,121 tok/s). The two numbers `derived_uncached` reads backwards.
PREFILL_FIXED_MS = 237.9
PREFILL_MS_PER_TOKEN = 0.4715



def derived_uncached(ttft_ms: float | None, prompt_tokens: int | None) -> int | None:
    """Uncached tokens read back from a first-token time, clamped to the prompt.

    An UPPER bound when the engine was shared in that window (another
    request's prefill adds to the time and not to this prompt), and `None`
    when there is no first token or no prompt count to clamp to.
    """
    if ttft_ms is None or prompt_tokens is None:
        return None
    estimate = round((float(ttft_ms) - PREFILL_FIXED_MS) / PREFILL_MS_PER_TOKEN)
    return max(0, min(int(prompt_tokens), int(estimate)))


def _aborted_in(call: _Call, handle: Any, error: BaseException | None,
                posted: bool) -> None:
    """BRIEF 817 (decision 216): mark the row of an ambient call aborted for
    his voice turn with where the abort found it -- `waiting` on the pool (the
    check after the acquire: nothing was posted) or `in_flight` (the request
    was posted). One rule for `_post_now` and `stream_turn`, read in their
    `finally` so no raise site can forget it.

    BRIEF 822: and WHAT stopped it, beside it (`row_keys.ABORTED_BY`): the
    abort's own reason, or `preempt` when his turn's pool preemption took the
    slot (`_preempted`, which made that `AmbientAborted` too)."""
    if handle is None or not handle[1].aborted_by or not isinstance(error, AmbientAborted):
        return
    call.aborted_in = ABORTED_IN_IN_FLIGHT if posted else ABORTED_IN_WAITING
    call.aborted_by = handle[1].aborted_by


@contextlib.asynccontextmanager
async def _entered(opened: Any, ambient: _Ambient,
                   lease: Lease) -> AsyncIterator[httpx.Response]:
    """BRIEF 819 (decision 216): enter an ambient stream with its wait for the
    response headers bound to the handle, so an abort that lands after the
    POST and before the headers cancels that wait at once -- as it cancels a
    pending read -- instead of waiting for the engine to answer. The cancel
    closes the connection (the engine stops on the disconnect); it is awaited
    so the connection is closed before the caller's `finally` hands the slot
    back. Only a cancellation this handle made becomes `AmbientAborted`.

    BRIEF 820: the same entry task is the lease's `send`, so his turn's pool
    preemption (`Lease.stop`) can stop the stream while it waits for its
    headers, as it stops a posted call; that cancellation, the lease's own,
    becomes `PoolPreempted`, as a posted call's does.

    BRIEF 822: as an ambient call's preemption does everywhere, that is the
    `AmbientAborted` an abort raises (`_preempted` with the handle).
    """
    enter = ambient.bind(asyncio.ensure_future(opened.__aenter__()))
    lease.send = enter
    try:
        #: BRIEF 891: the caller's own cancellation reaches the entry only as
        #: one cancel, and waits for its close.
        resp = await guarded(enter)
    except asyncio.CancelledError:
        cancel_once(enter)
        await asyncio.wait({enter})
        if not enter.cancelled() and enter.exception() is None:
            # The headers came in the same tick as an outer cancellation:
            # close what was opened rather than leave it to the collector.
            with contextlib.suppress(Exception):
                await opened.__aexit__(None, None, None)
        if lease.preempted:
            raise _preempted(lease.req, lease, ambient) from None
        if ambient.aborted_by:
            raise ambient.error() from None
        raise
    async with _closes_whole(opened, resp) as entered:
        yield entered


@contextlib.asynccontextmanager
async def _closes_whole(opened: Any, resp: Any = None) -> AsyncIterator[httpx.Response]:
    """BRIEF 891: a stream whose close runs to its end (`pool.closed`): the
    consumer's cancel (his turn's, a second one after an abort) that lands
    while httpcore is closing the response is held until the connection is
    handed back, instead of leaving it `ACTIVE` in the pool for ever. Entered
    here unless `_entered` already did."""
    if resp is None:
        resp = await opened.__aenter__()
    try:
        yield resp
    except BaseException as exc:
        await closed(opened.__aexit__(type(exc), exc, exc.__traceback__))
        raise
    await closed(opened.__aexit__(None, None, None))


def _with_derived_uncached(row: LedgerRow) -> LedgerRow:
    """BRIEF 665 (c): a call that ended early carries the derived uncached.

    `cached_tokens` arrives only on the stream's terminal usage chunk
    (`--enable-prompt-tokens-details` is not honoured earlier on this engine,
    measured 2026-09-18), so a first call cut at its first clause, or aborted,
    has none: 637 of 1,092 first calls read `None`. `continuous_usage_stats`
    does give it `prompt_tokens`, and the first token gives `ttft_ms`, so the
    uncached count is written beside the null, marked as derived and from what.
    """
    if row.cached_tokens is not None or row.error is None:
        return row
    uncached = derived_uncached(row.ttft_ms, row.prompt_tokens)
    if uncached is None:
        return row
    extra = dict(row.extra or {})
    extra.setdefault(UNCACHED_DERIVED, uncached)
    extra.setdefault(UNCACHED_DERIVED_FROM, UNCACHED_DERIVED_TTFT)
    return replace(row, extra=extra)


def _with_extra(req: Any, row: LedgerRow) -> LedgerRow:
    """`req.ledger_extra` resolved onto `row`. TASK 46 ITEM 3.

    A mapping is taken as it is; a callable is handed the row the gateway has
    just built -- which carries this call's `prompt_tokens`, `cached_tokens`
    and `error` -- and must return a mapping or `None`. Resolved HERE, at row
    time and inside `stream_turn`'s `finally`, because a probe whose subject
    is the call cannot be evaluated before the call is over.

    Never raises and never costs a call: a provider that fails leaves the row
    exactly as it was, which is the row every caller has always got. The same
    rule `write_row` follows one line later.
    """
    provider = getattr(req, "ledger_extra", None)
    if provider is None:
        return row
    try:
        extra = provider(row) if callable(provider) else provider
    except Exception:  # noqa: BLE001 - an extra never breaks a model call
        log.exception("model gateway: a ledger_extra provider raised for a %s call",
                      row.method)
        return row
    if not extra:
        return row
    return replace(row, extra=dict(extra))


async def _prefetch_extra(req: Any) -> None:
    """BRIEF 895: `req.ledger_extra.prefetch`, awaited on `asyncio.to_thread`.

    A provider whose reading BLOCKS (the warm's `row_provider`, whose AFTER
    reading is a `GET {tier_a}/metrics`) carries a no-argument `prefetch` that
    takes that reading and keeps it for the provider. It is called HERE, at
    the same moment as before -- the call's last token in hand, its row not
    yet built -- but on a worker thread, so the scrape no longer holds the
    loop (885c named `align._scrape_metrics` there twice at 200-500 ms). Only
    on the success path: a failed or aborted call's provider does no I/O.

    Never raises but for a cancel: a prefetch that fails leaves the provider
    to read as it always has.
    """
    fetch = getattr(getattr(req, "ledger_extra", None), "prefetch", None)
    if not callable(fetch):
        return
    try:
        await asyncio.to_thread(fetch)
    except Exception:  # noqa: BLE001 - an extra never breaks a model call
        log.exception("model gateway: a ledger_extra prefetch raised")


def _tier_b_shares() -> bool:
    """BRIEF 749: the console's `voice.tier_b` is `share`. Never raises."""
    try:
        from ..gateway_voice.tier_b_yield import sharing

        return sharing()
    except Exception:  # noqa: BLE001 - unread is today's hold
        return False


def _tier_b_kept() -> Callable[[Any], bool]:
    """BRIEF 749: which in-flight calls a reply coming leaves alone."""
    if not _tier_b_shares():
        return lambda _call: False
    return lambda call: str(getattr(call, "tier", "")) == "b"


class _Ambient:
    """One in-flight ambient call, and the handle that stops it.

    Task 14 Part F.6. The registry is in-process, one dict entry per live
    ambient call, and it exists so the *turn* path can find a call that is
    already out: `ModelGateway.abort_ambient` is called from
    `RunEngine.submit` the moment a voice turn is admitted, which is before
    the first token of the reply and therefore before the speech hold is even
    taken.

    "Stopping" is one thing in both directions -- the awaited future is
    cancelled, which closes the HTTP connection:

    * non-streaming (`_post`, so `complete` and `complete_json`): the pending
      `client.post` future. Measured on this box, 2026-09-07 02:04-02:06Z
      (`bench/14/partF6/`): a 300-token priority-1 request takes **48.8 s**
      uncancelled, and cancelled at 1.0 s the engine's
      `vllm:num_requests_running` is back to its baseline within **2.5-3.6 s**
      rather than at 49 s. vLLM aborts on the disconnect, so the abort is
      real and the non-streaming path did not have to become a streaming one.
    * streaming (`stream_turn`): the pending read of the next SSE line, which
      is task 11's own abort ("close the iterator and the HTTP stream is
      aborted"). Only ambient streams are wrapped; a turn's stream is
      `priority=0` and never enters the registry, so its hot path is
      untouched.

    `aborted_by` is the flag that tells the two apart at the catch site: an
    outer cancellation (shutdown, the caller's own deadline) must stay a
    `CancelledError`, and only a call this object cancelled becomes
    `AmbientAborted`.
    """

    __slots__ = ("tier", "priority", "consumer", "method", "started", "aborted_by",
                 "exempt_past_prefill", "past_prefill", "scope", "_current", "session")

    def __init__(self, method: str, req: Any) -> None:
        self.method = method
        self.tier = str(req.tier)
        self.priority = int(req.priority)
        self.consumer = str((req.tags or {}).get("consumer") or "ambient")
        #: BRIEF 672: the session the call is for, so a voice turn's abort can
        #: spare the speculative request of its own session.
        self.session = str((req.tags or {}).get("session") or "")
        self.started = time.monotonic()
        self.aborted_by: str | None = None
        #: Task 18 Part E: did this call ask for the past-prefill exemption,
        #: and has its prefill actually finished? The second is set by the
        #: streaming read loop on the first delta the engine sends, which is
        #: the only honest "prefill is done" this gateway has.
        self.exempt_past_prefill = (
            str((req.tags or {}).get(AMBIENT_EXEMPT_TAG) or "") == EXEMPT_PAST_PREFILL)
        self.past_prefill = False
        #: BRIEF 598: the deferrable scope this Tier B call was made in, or None.
        self.scope: Any = None
        self._current: Any = None

    @property
    def exempt(self) -> bool:
        """Is this call out of the abort's reach right now? Task 18 Part E."""
        return self.exempt_past_prefill and self.past_prefill

    def bind(self, awaitable: Any) -> Any:
        """The future to cancel if the abort lands while this is pending."""
        self._current = awaitable
        return awaitable

    def abort(self, reason: str, *, force: bool = False) -> bool:
        """Cancel what this call is waiting on. Idempotent; never raises.

        Task 18 Part E: a call that asked for the past-prefill exemption and
        has had its first token is left alone. Before its first token it is
        abortable exactly as it always was, and its consumer retries. BRIEF
        599: `force` (only `abort_deferrable`) ignores the exemption.
        """
        if self.aborted_by is not None or (self.exempt and not force):
            return False
        self.aborted_by = reason or "voice"
        current = self._current
        if current is not None and not current.done():
            with contextlib.suppress(Exception):
                #: BRIEF 891: once; a second cancel inside httpcore's close
                #: of the first leaks the connection.
                cancel_once(current)
        return True

    def error(self) -> AmbientAborted:
        return AmbientAborted(
            f"tier {self.tier}: {self.consumer} is ambient (priority "
            f"{self.priority}) and was {AmbientAborted.REASON} "
            f"({self.aborted_by}) after {time.monotonic() - self.started:.3f}s",
            tier=self.tier, priority=self.priority, consumer=self.consumer,
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "method": self.method, "tier": self.tier, "priority": self.priority,
            "consumer": self.consumer,
            "age_s": round(time.monotonic() - self.started, 3),
            "aborted_by": self.aborted_by,
            # Task 18 Part E: whether this call asked for the exemption, and
            # whether it has earned it yet. `/health.ambient.in_flight` is the
            # only place the two can be seen apart while a call is out.
            "exempt_requested": self.exempt_past_prefill,
            "past_prefill": self.past_prefill,
            "exempt": self.exempt,
        }


class _EmbedHalt:
    """BRIEF 600: a yielding embed batch on its deferrable scope, and the
    flag that stops it between two texts (`deferrable.DeferrableScope.abort`
    calls `abort`). The thread reads the flag; nothing here waits."""

    __slots__ = ("consumer", "scope", "aborted_by", "tokens", "_stop")

    def __init__(self, consumer: str, scope: Any) -> None:
        self.consumer = consumer
        self.scope = scope
        self.aborted_by: str | None = None
        self.tokens: int | None = None
        self._stop = threading.Event()

    def abort(self, reason: str, *, force: bool = False) -> bool:
        del force
        if self.aborted_by is not None:
            return False
        self.aborted_by = reason or "a reply is coming"
        self._stop.set()
        return True

    def stopped(self) -> bool:
        return self._stop.is_set()


#: BRIEF 938: the texts one `encode` carries on the batch path, and so the
#: most a stop waits on: 8 of `note_lines`' 500-character texts.
EMBED_STOP_BATCH = 8


def _stopped_at(made: list[list[float]], total: int) -> BaseException:
    """BRIEF 938: the encode ended at its holder's stop, `made` kept on it."""
    from ..store.holders import HolderStopped

    stopped = HolderStopped(f"embed: stopped at the stop after {len(made)} of {total} "
                            "text(s); the rest are the next tick's")
    stopped.partial = made  # type: ignore[attr-defined]
    return stopped


def _encode_batched(embedder: Any, items: list[str], query: bool
                    ) -> tuple[list[list[float]], int | None]:
    """BRIEF 938: `encode` in batches of `EMBED_STOP_BATCH`, reading the job's
    holder's stop between them (`holders.stopping`). Live 12-10 23:31:33Z the
    inner life's one-call encode was 22.2 s in flight at `stop.mind`. The
    vectors, in order, and the tokens counted; at a stop `HolderStopped`
    carrying those made."""
    from ..store.holders import stopping

    out: list[list[float]] = []
    tokens = 0
    count = getattr(embedder, "count_tokens", None)
    for start in range(0, len(items), EMBED_STOP_BATCH):
        if start and stopping():
            raise _stopped_at(out, len(items))
        out.extend(embedder.encode(items[start:start + EMBED_STOP_BATCH], query=query))
        if callable(count):
            with contextlib.suppress(Exception):
                tokens += int(count() or 0)
    return out, (tokens if callable(count) else None)


def _encode_until(embedder: Any, items: list[str], query: bool,
                  halt: _EmbedHalt) -> list[list[float]]:
    """BRIEF 600: `encode`, one text at a time, until `halt` is set. The
    vectors made, in order; the worker thread's whole body. BRIEF 938: and
    until the job's holder stops (`HolderStopped`, those made on it)."""
    from ..store.holders import stopping

    out: list[list[float]] = []
    tokens = 0
    count = getattr(embedder, "count_tokens", None)
    for text in items:
        if halt.stopped():
            break
        if out and stopping():
            raise _stopped_at(out, len(items))
        out.extend(embedder.encode([text], query=query))
        if callable(count):
            with contextlib.suppress(Exception):
                tokens += int(count() or 0)
    halt.tokens = tokens if callable(count) else None
    return out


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
            reasoning_tokens=None,
            finish_reason=self.finish,
            #: TASK 111 D.4, and `None` is the honest value rather than an
            #: omission: an embed goes through the `Embedder` object and never
            #: sees an HTTP response, so there is no engine id to take. Spelled
            #: out because `LedgerRow.request_id` has no default, for the reason
            #: task 46 Part S records one line above its declaration.
            request_id=None,
            # An embed sends no system message, so there is no rendered prompt
            # to hash. `None` is the honest value and the field is declared
            # `str | None` for exactly this call site. It is spelled out rather
            # than defaulted because a default would have let task 46's
            # `system_sha` land on `_Call.row` alone and leave this one
            # constructing an incomplete row -- which is what it did, for four
            # hours of live embeds (task 46 Part S, 2026-09-19).
            system_sha=None,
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
        swallowed: Callable[[str, BaseException], None] | None = None,
        reachability: Callable[[str, bool], None] | None = None,
        spells: Callable[[Mapping[str, Any]], None] | None = None,
    ) -> None:
        #: **A CONFIG IS REQUIRED AND THERE IS NO DEFAULT TO FALL BACK ON.**
        #: This read `config or GatewayConfig.default()` until 2026-10-13, so a
        #: gateway built with nothing dialled loopback :8000 and :8004 and
        #: failed per call rather than at construction (147 B.2). The parameter
        #: keeps its `None` default so the signature's keyword-only arguments
        #: stay usable positionally-free; the refusal is here, where somebody
        #: is watching.
        if config is None:
            raise GatewayUnconfigured(
                "ModelGateway needs a GatewayConfig: both tiers' base URLs are "
                "read from the environment and this package invents neither "
                "(147 B.2)")
        self.config = config
        #: Task 123: the brain's swallowed-exception recorder
        #: (`Brain._record_swallow`), or None for a gateway built outside it.
        self._swallowed = swallowed
        #: BRIEF 426: told `(tier, ok)` once per chat request -- `False` on a
        #: transport failure (`TierUnavailable` from `_map_transport`), `True`
        #: on a response -- so the brain sees the first success after the
        #: engine went away. Synchronous and guarded: it never fails a call.
        self.reachability = reachability
        self.ledger: LedgerSink = ledger if ledger is not None else InMemoryLedger()
        self._transport = transport
        #: The 2026-12-03 pool fault: one `Pool` per tier, its client and its
        #: slots (`pool.py`). A pool replaced for his turn is closed behind it
        #: on a task held here until it is done.
        self._pools: dict[str, Pool] = {}
        self._retiring: set[asyncio.Future[Any]] = set()
        self._embedder = embedder
        #: Task 14 Part D.10: the scheduler's `SpeechHold`, installed by
        #: `Brain._lifespan` the moment the scheduler exists. Duck-typed on
        #: `held()`, `note_held(name)` and `reason` so this module imports
        #: nothing from the scheduler and a test can pass a stub. `None` --
        #: every gateway built outside the brain process -- is the behaviour
        #: this class had before the hold existed.
        self.ambient_hold: Any = ambient_hold
        #: Task 14 Part F.6: the in-flight ambient calls, `id -> _Ambient`.
        #: In-process and cheap -- one dict entry per live priority-1 call,
        #: which on this brain is at most one appraiser plus one summariser --
        #: and it exists so `RunEngine.submit` can find a call that is already
        #: out when a person speaks. A registry, unlike the hold, has to be a
        #: registry: `_check_ambient_hold` keys on the request in hand, and
        #: this keys on the requests nobody is holding any more.
        self._ambient: dict[int, _Ambient] = {}
        self._ambient_seq = 0
        #: Aborts this gateway has made, process-lifetime, by consumer.
        #: `/health.gateway.ambient` and the results table.
        self.ambient_aborts: dict[str, int] = {}
        #: Task 18 Part E: aborts NOT made, by consumer, because the call was
        #: past its prefill and had asked for the exemption. The counterpart
        #: of `ambient_aborts`, and the only evidence from outside the process
        #: that the backstop's exemption did anything.
        self.ambient_exempted: dict[str, int] = {}
        #: Task 18, the 2026-09-07 ruling: ambient work that has been DEFERRED
        #: by the hold and is waiting for the last audio chunk -- today, the
        #: per-turn seal's prefix warm (`Brain._defer_warm`). It is not a call
        #: and has spent nothing, so `abort_ambient` cannot cancel it; what a
        #: voice turn does to it instead is **drop** it, because the turn's own
        #: prefill warms the same prefix. `key -> (tier, consumer, drop)`.
        self._deferred: dict[str, tuple[str, str, Any]] = {}
        #: Deferred work dropped for a voice turn, by consumer, process-life.
        self.ambient_dropped: dict[str, int] = {}
        #: BRIEF 580: one turn per tier for the ambient calls scheduler jobs
        #: make (`_job_turn`), and whose call holds each one, for the WARNING.
        self._turns: dict[str, asyncio.Lock] = {}
        self._turn_holders: dict[str, str] = {}
        #: BRIEF 673: the Tier B calls in flight that yield to clause 0's voice.
        self._voice_yielding: dict[int, _VoiceYielding] = {}
        self._voice_seq = 0
        #: BRIEF 842 (1): tier -> the open down spell's number (`engine_down`).
        self._down: dict[str, int] = {}
        self._spells = 0
        #: BRIEF 849: told each spell's opening (`engine.down`: tier, spell,
        #: reason) and closing (`engine.up`: tier, spell, its length), once
        #: each (`brain.mind_loop.felt_faults.spell_writer`, wired by `app`).
        #: Synchronous and guarded: it never fails a request.
        self.spells = spells
        self._down_since: dict[str, float] = {}

    def engine_down(self, tier: str = "a") -> int | None:
        """BRIEF 842 (1): THE TIER'S ENGINE IS KNOWN DOWN, as this gateway's
        own state: the spell's number while it holds, else None.

        A spell opens on a connect that was refused or timed out
        (`TierUnavailable` carrying `TIER_NOT_ANSWERING`: nothing serving on
        the port -- a stopped container, or one still loading, which does not
        listen until it serves) and closes on the next response from that
        tier, any caller's. A dropped connection, a deadline or an HTTP error
        is a failed call, not this state. Each spell gets a new number, so a
        reader can tell one spell from the next without a clock."""
        return self._down.get(tier)

    def _note_unreachable(self, tier: str, mapped: GatewayError) -> None:
        if TIER_NOT_ANSWERING in str(mapped) and tier not in self._down:
            self._spells += 1
            self._down[tier] = self._spells
            self._down_since[tier] = time.monotonic()
            self._tell_spell({"event": "engine.down", "tier": tier, "spell": self._spells,
                              "reason": str(mapped)[:300]})
        self._reached(tier, False)

    def _tell_spell(self, event: dict[str, Any]) -> None:
        """BRIEF 849: one spell edge to the observer. Never raises."""
        if self.spells is None:
            return
        try:
            self.spells(event)
        except Exception:  # noqa: BLE001 - an observer never fails a request
            log.warning("gateway: the spell observer raised", exc_info=True)

    def _reached(self, tier: str, ok: bool) -> None:
        if ok:
            spell = self._down.pop(tier, None)
            since = self._down_since.pop(tier, None)
            if spell is not None:
                length = None if since is None else round(time.monotonic() - since, 3)
                self._tell_spell({"event": "engine.up", "tier": tier, "spell": spell,
                                  "length_s": length})
        if self.reachability is None:
            return
        try:
            self.reachability(tier, ok)
        except Exception:  # noqa: BLE001 - an observer never fails a request
            log.debug("gateway: the reachability observer raised", exc_info=True)

    # ---- lifecycle -----------------------------------------------------

    def client(self, tier: str) -> httpx.AsyncClient:
        """The pool for one tier. Invariant 3: one per tier, never shared."""
        return self._pool(tier).client

    def _pool(self, tier: str, *, fresh: bool = False) -> Pool:
        cfg = self.config.for_tier(tier)
        pool = self._pools.get(tier)
        if pool is None or pool.client.is_closed or fresh:
            client = httpx.AsyncClient(
                # Invariant 5: the read budget is the caller's deadline, set
                # per request. Only the connect timeout is configuration; the
                # pool wait is `POOL_ACQUIRE_S` (the 2026-12-03 fault).
                timeout=httpx.Timeout(None, connect=cfg.connect_timeout_s,
                                      pool=POOL_ACQUIRE_S),
                limits=httpx.Limits(max_connections=POOL_MAX_CONNECTIONS,
                                    max_keepalive_connections=POOL_MAX_CONNECTIONS),
                transport=self._transport,
            )
            old, pool = pool, Pool(tier, client)
            self._pools[tier] = pool
            if old is not None and fresh:
                task = asyncio.ensure_future(old.client.aclose())
                self._retiring.add(task)
                task.add_done_callback(self._retiring.discard)
        return pool

    def pool_health(self, tier: str = "a") -> dict[str, int]:
        """`/health.gateway.pool` (and `pool_b`): the tier's slots held and
        its size, and BRIEF 891's httpx counts (`Pool.health`)."""
        pool = self._pools.get(tier)
        if pool is None:
            return {"in_use": 0, "max": POOL_MAX_CONNECTIONS, "conn_in_use": 0,
                    "conn_idle": 0, "waiting": 0, "reaped": 0}
        return pool.health()

    async def _acquire(self, req: Any) -> Lease:
        """A slot in the tier's pool before the call touches it (`pool.py`).

        His turn takes one at once (preempting the oldest call that is not
        his, or on a fresh client); every other call waits `POOL_ACQUIRE_S`
        and then raises `PoolExhausted`, loudly."""
        tier = str(req.tier)
        pool = self._pool(tier)
        #: BRIEF 891: a connection a cancelled call left with no request on it
        #: is closed before this call needs one.
        await pool.reap()
        if not pool.full:
            return pool.take(req)
        if is_his(req):
            victim = pool.oldest_not_his()
            if victim is not None:
                log.warning(
                    "gateway: tier %s pool full (%d of %d in use: %s); his turn takes "
                    "the slot of %s, held %.1f s", tier, pool.in_use, pool.size,
                    pool.holders(), victim.consumer, time.monotonic() - victim.t0)
                victim.stop()
            if await pool.wait_free(HIS_POOL_WAIT_S):
                return pool.take(req)
            log.error(
                "gateway: tier %s pool still full after %.1f s (%d of %d in use: %s); "
                "his turn goes out on a fresh client and the old one is closed",
                tier, HIS_POOL_WAIT_S, pool.in_use, pool.size, pool.holders())
            return self._pool(tier, fresh=True).take(req)
        if await pool.wait_free(POOL_ACQUIRE_S):
            return pool.take(req)
        consumer = str((req.tags or {}).get("consumer") or "call")
        log.error(
            "gateway: tier %s pool exhausted: %d of %d connections in use for %.1f s "
            "(%s); %s refused", tier, pool.in_use, pool.size, POOL_ACQUIRE_S,
            pool.holders(), consumer)
        raise PoolExhausted(
            f"tier {tier}: connection pool exhausted ({pool.in_use} of {pool.size} in "
            f"use for {POOL_ACQUIRE_S} s); {consumer} not sent",
            tier=tier, in_use=pool.in_use, size=pool.size)

    async def aclose(self) -> None:
        for pool in list(self._pools.values()):
            with contextlib.suppress(Exception):
                await pool.client.aclose()
        self._pools.clear()
        for task in list(self._retiring):
            with contextlib.suppress(BaseException):
                await task
        #: BRIEF 798b (3): the rows the sink queued on the store's writer are
        #: made before the gateway reports itself closed.
        drain = getattr(self.ledger, "drain", None)
        if callable(drain):
            with contextlib.suppress(Exception):
                await drain()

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

    async def answers(self, tier: str = "a") -> bool:
        """BRIEF 862: one bounded read of the tier's health route that keeps
        842's down spell, as a turn's own call would.

        A refused or timed-out connect is the spell's state (nothing serving
        on the port: a stopped engine, or one still loading) and opens it --
        one `engine.down` -- exactly as `_note_unreachable` does for a turn. A
        200 is the engine answering and closes it -- one `engine.up`. Anything
        else (a non-200, a connection dropped after it opened) is False and
        moves no spell: it is not the state the spell names. The brain's boot
        asks this once, so a brain started with Tier A down is in the spell
        before his first turn; its engine watch asks it until it answers.
        Never raises."""
        cfg = self.config.for_tier(tier)
        try:
            resp = await self.client(tier).get(
                cfg.health_url, timeout=httpx.Timeout(cfg.connect_timeout_s)
            )
        except (httpx.ConnectError, httpx.ConnectTimeout, ConnectionError) as exc:
            self._note_unreachable(
                tier, TierUnavailable(f"tier {tier} {TIER_NOT_ANSWERING}: {exc!r}", tier=tier))
            return False
        except Exception:  # noqa: BLE001 - a probe never fails its caller
            return False
        if resp.status_code != 200:
            return False
        self._reached(tier, True)
        return True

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

        * **The turn path is exempt BY TAG, not by its priority.** Until
          2026-10-05 this bullet read "a turn is `priority=0` by construction
          (`RunEngine.priority`, `deep_think`, the camera tool, recall and the
          prefix warm are all 0), so the branch is not taken for anything a
          person is waiting on" -- and on 2026-10-05 `social/submit.py:206`
          made that false for exactly one producer, which nothing tested. A
          social remark sets `Turn.wire_priority = AMBIENT_PRIORITY` ON
          PURPOSE: the ambient registry keys on `tier == "a"` and
          `priority >= AMBIENT_PRIORITY`, so that priority IS what lets a voice
          turn of Ryan's cancel the remark before its first token, and a
          remark at 0 would be a remark the robot could not stop talking over
          him. So: what is exempt is the turn's own PATH
          (`HOLD_EXEMPT_TAG`/`TURN_PATH_KINDS`, `_is_turn_path`), one producer
          legitimately sends turns at ambient priority and IS held, and the
          holder's own continuation is exempt by OWNER + BURST
          (`_is_holder_continuation`, 2026-10-13) because the hold protects
          the audio and the continuation is that audio. Priority 0 remains
          true of every other turn, and is no longer load-bearing here.
        * **Tier B is held too, since task 18's 2026-09-07 ruling** -- it was
          exempt as a tier until then. The audit
          (`docs/results/18-mind-slice-2.md`) measured `mind.intent` at
          priority 1 on tier b straddling a third of the replies' audio at p50
          ~2.2 s: the two tiers share one GB10, so a tier-shaped exemption was
          exempting the GPU contention 6.1 exists for. What is exempt is the
          turn's own path (`HOLD_EXEMPT_TAG`), which is what 6.1's "the floor
          classifier is exempt" always meant.
        * **This check is at the call, not mid-call.** A request that is
          already out when the reply starts is not this method's business:
          Part F.3.7 measured what that costs (16 of 41 turns behind an
          in-flight priority-1 call, TTFT p50 3,017 ms against 571 ms) and
          Part F.6 answers it in the other direction -- `abort_ambient`, from
          the admission path, cancels the call rather than holding the next
          one. The two halves are deliberately separate: this one is asked of
          every request and cannot forget a consumer; that one is asked once
          per voice turn and cannot stall one.
        """
        hold = self.ambient_hold
        if hold is None or int(req.priority) < AMBIENT_PRIORITY:
            return
        if str(req.tier) not in HELD_TIERS or _is_turn_path(req):
            return
        if str(req.tier) == "b" and _tier_b_shares():
            #: BRIEF 749: under `share` Tier B is not held for the voice.
            return
        if str((req.tags or {}).get(HOLD_EXEMPT_TAG) or "") == HOLD_EXEMPT_CORRECTION:
            #: BRIEF 660: a correction's follow-up (`HOLD_EXEMPT_CORRECTION`).
            return
        try:
            if not hold.held():
                return
        except Exception as exc:  # noqa: BLE001 - a broken valve never stops a call
            # Task 123: it does, silently, let an ambient call run while the
            # robot speaks; the row says which exception.
            if self._swallowed is not None:
                self._swallowed(SWALLOWED_SITE_AMBIENT_HOLD, exc)
            return
        consumer = str((req.tags or {}).get("consumer") or "ambient")
        # 2026-10-13: the holder's own continuation. Asked AFTER `held()` has
        # said yes, so the counter below is exactly the population that used to
        # raise `AmbientHeld` -- and does not move when nothing was held.
        if _is_holder_continuation(hold, req):
            with contextlib.suppress(Exception):
                hold.note_self_exempt(f"gateway:{consumer}")
            return
        reason = str(getattr(hold, "reason", "") or "the robot is speaking")
        with contextlib.suppress(Exception):
            hold.note_held(f"gateway:{consumer}")
        raise AmbientHeld(
            f"tier {req.tier}: {consumer} is ambient (priority {req.priority}) and "
            f"the robot is speaking ({reason})",
            tier=req.tier, priority=int(req.priority), consumer=consumer, reason=reason,
        )

    # ---- the ambient registry, task 14 Part F.6 -------------------------

    def _register_ambient(self, method: str, req: Any) -> tuple[int, _Ambient] | None:
        """Track this call if it is ambient. `None` for everything else.

        The same two fields the hold keys on -- `tier` and `priority` -- so a
        consumer written next week is abortable without registering anywhere,
        and the turn path (`priority=0`) is structurally outside it.
        """
        #: BRIEF 598: a Tier B call made inside a deferrable scope (596's list:
        #: the mull's calls, an inner-life pass's look), whatever its priority,
        #: is tracked too, on its scope, so a reply coming can abort it.
        #: BRIEF 599 (decision 216): and a Tier A call made inside one, so a
        #: reply coming aborts it on gx10-1 too: an ambient one (priority >= 1)
        #: whatever its method, and a one-shot call at priority 0 (the scene
        #: pass's camera describe on `BRAIN_CAMERA_TIER=a`). A Tier A STREAM at
        #: priority 0 in a scope is a run's own drive (an inner-life pass,
        #: spawned by the mull), which its engine owns: never tracked here.
        ambient = str(req.tier) == "a" and int(req.priority) >= AMBIENT_PRIORITY
        scope = deferrable.current()
        if scope is not None and str(req.tier) == "a" and not ambient \
                and method == "stream_turn":
            scope = None
        if scope is None and not ambient:
            return None
        if (scope is not None and not deferrable.in_reply() and self._reply_coming()
                and not (str(req.tier) == "b" and _tier_b_shares())):
            #: BRIEF 600: deferrable work that reaches the wire after the reply
            #: hold rose (`abort_deferrable` fired before it was here to be
            #: aborted: an inner-life pass's next request after a tool, a call
            #: whose wait ended a moment before a reply became certain) is
            #: aborted at once, before a byte is sent, and its scope records
            #: the loss exactly as `abort_deferrable` would have. No row: no
            #: call was made.
            consumer = str((req.tags or {}).get("consumer") or "ambient")
            scope.lost.append(consumer)
            self.ambient_aborts[consumer] = self.ambient_aborts.get(consumer, 0) + 1
            raise AmbientAborted(
                f"tier {req.tier}: {consumer} is deferrable work and was "
                f"{AmbientAborted.REASON} (a reply is coming) before it was sent",
                tier=str(req.tier), priority=int(req.priority), consumer=consumer)
        self._ambient_seq += 1
        key = self._ambient_seq
        entry = _Ambient(method, req)
        self._ambient[key] = entry
        if scope is not None:
            entry.scope = scope
            scope.track(entry)
        return key, entry

    def _reply_coming(self) -> bool:
        """BRIEF 600: is the reply hold up (598's `SpeechHold.reply_held`)?
        A hold without one, or one that cannot be read, is not."""
        reply_held = getattr(self.ambient_hold, "reply_held", None)
        if not callable(reply_held):
            return False
        try:
            return bool(reply_held())
        except Exception:  # noqa: BLE001 - an unreadable hold holds nothing
            return False

    def _release_ambient(self, handle: tuple[int, _Ambient] | None) -> None:
        if handle is not None:
            self._ambient.pop(handle[0], None)
            scope = handle[1].scope
            if scope is not None:
                scope.untrack(handle[1])

    def abort_deferrable(self, *, reason: str = "a reply is coming") -> list[str]:
        """BRIEF 598 (decision 215): abort the deferrable Tier B calls in
        flight. Called by `RunEngine._reply_coming` the moment a reply is
        certain. Cancels the pending request future, which closes the HTTP
        connection; vLLM aborts a request whose client disconnected. The
        caller's scope records the loss and runs the work again after the
        release. Synchronous and non-blocking. Returns the consumers."""
        stopped: list[str] = []
        #: BRIEF 749: under `share` a Tier B call runs on beside the reply.
        keep = _tier_b_kept()
        #: This gateway's own registry first: it reaches a call whose scope's
        #: owner has already returned (a pass's drive outliving its mull).
        for entry in list(self._ambient.values()):
            if keep(entry):
                continue
            scope = entry.scope
            #: BRIEF 599 (decision 216): past its prefill or not. The task-18
            #: exemption is the VOICE ADMISSION's (`abort_ambient`); deferrable
            #: work is re-asked after the reply, so its paid prefill is not a
            #: reason to keep the GPU from the reply.
            if scope is not None and entry.abort(reason, force=True):
                stopped.append(entry.consumer)
                scope.lost.append(entry.consumer)
        stopped.extend(deferrable.abort(reason, keep=keep))
        for consumer in stopped:
            self.ambient_aborts[consumer] = self.ambient_aborts.get(consumer, 0) + 1
        return stopped

    def ambient_in_flight(self, tier: str | None = None) -> list[dict[str, Any]]:
        """The live ambient calls, for `/health` and for the tests."""
        return [entry.as_dict() for entry in self._ambient.values()
                if tier is None or entry.tier == tier]

    # ---- deferred ambient work, task 18's 2026-09-07 ruling -------------

    def defer_ambient(self, key: str, drop: Any, *, tier: str = "a",
                      consumer: str = "ambient") -> None:
        """Register work the hold deferred, and how to drop it. Latest wins.

        The ruling on the per-turn seal's warm: "if a turn arrives first the
        warm is dropped (the turn's own prefill does the work)". A deferral is
        not a call -- there is nothing in flight to cancel -- so it cannot ride
        on `_ambient`, and the drop has to reach the deferring object rather
        than a future. One entry per `key` (the warm's key is its session), so
        a session that seals ten times while the robot talks has one pending
        warm and not ten.
        """
        self._deferred[str(key)] = (str(tier), str(consumer), drop)

    def undefer_ambient(self, key: str) -> None:
        """The deferral ran, or gave up. Idempotent."""
        self._deferred.pop(str(key), None)

    def deferred_ambient(self, tier: str | None = None) -> list[str]:
        """The keys waiting on the hold, for `/health` and for the tests."""
        return sorted(key for key, (t, _c, _d) in self._deferred.items()
                      if tier is None or t == tier)

    def drop_deferred(self, *, tier: str = "a", reason: str = "voice") -> list[str]:
        """Drop every deferral on `tier`. Returns the consumers dropped.

        Called by `abort_ambient`, so the turn path reaches both halves of the
        ambient work through the one method it already calls, and a drop costs
        the admission a dict pop and a callback that must not raise.
        """
        dropped: list[str] = []
        for key, (t, consumer, drop) in list(self._deferred.items()):
            if t != tier:
                continue
            self._deferred.pop(key, None)
            dropped.append(consumer)
            self.ambient_dropped[consumer] = self.ambient_dropped.get(consumer, 0) + 1
            with contextlib.suppress(Exception):
                drop(reason)
        return dropped

    def abort_ambient(self, *, tier: str = "a", reason: str = "voice",
                      consumer: str | None = None,
                      spare: tuple[str, str] | None = None) -> list[str]:
        """Stop every in-flight ambient call on `tier`. Returns the consumers.

        The yield rule's second half (`REWRITE-PLAN.md` 6.1, and the ruling
        quoted on `AmbientAborted`): a voice turn does not queue behind an
        ambient call that was already out when the person started speaking.
        `RunEngine.submit` calls this the moment such a turn is admitted.

        Synchronous and non-blocking on purpose -- it cancels futures and
        returns -- because it is called from the admission path, where the
        cost of the abort has to be nothing. Nothing here waits for the engine
        to notice: the aborted call's own `finally` writes its ledger row, and
        the consumer decides what to do with `AmbientAborted`.
        """
        stopped: list[str] = []
        for entry in list(self._ambient.values()):
            if consumer is not None and entry.consumer != consumer:
                continue
            if spare is not None and (entry.consumer, entry.session) == tuple(spare):
                #: BRIEF 672: `(consumer, session)` -- the admitted voice
                #: turn's own speculative request, which its run may adopt.
                continue
            if entry.tier != tier or entry.priority < AMBIENT_PRIORITY:
                continue
            if entry.exempt:
                # Task 18 Part E: past its prefill and exempt. The turn goes
                # on without it -- vLLM's continuous batching serves the
                # turn's prefill beside this call's decode -- and the summary
                # that has already paid for its prompt gets to land.
                self.ambient_exempted[entry.consumer] = (
                    self.ambient_exempted.get(entry.consumer, 0) + 1)
                continue
            if entry.abort(reason):
                stopped.append(entry.consumer)
                self.ambient_aborts[entry.consumer] = (
                    self.ambient_aborts.get(entry.consumer, 0) + 1)
                if entry.scope is not None:
                    #: BRIEF 599: deferrable work's loss, whichever abort took
                    #: it, so its owner asks again after the reply.
                    entry.scope.lost.append(entry.consumer)
        if stopped:
            hold = self.ambient_hold
            #: `aborted`, NOT `consumer`. `consumer` is this method's own
            #: PARAMETER -- None means "every ambient call on the tier" -- and
            #: the line below still reads it. A loop variable of that name
            #: rebinds it to the last consumer stopped, so `consumer is None`
            #: was False whenever anything had been aborted and the deferred
            #: work was dropped only when nothing was: the exact inverse of the
            #: ruling. Found by `tools/shadow_lint.py` (task 112 C.7) and held
            #: by `test_an_abort_and_a_deferral_together_still_drops_the_
            #: deferral`; every earlier test staged one half of the pair.
            for aborted in stopped:
                with contextlib.suppress(Exception):
                    hold.note_aborted(f"gateway:{aborted}")
        # Task 18's 2026-09-07 ruling: and the work that never got out because
        # the hold deferred it. The turn's own prefill does what the deferred
        # warm was going to do, so it is dropped rather than run behind the
        # reply. Not counted as an abort: nothing was sent and nothing failed.
        dropped = self.drop_deferred(tier=tier, reason=reason) if consumer is None else []
        if dropped:
            log.info("yield: %d deferred ambient job(s) dropped for a voice turn "
                     "(%s)", len(dropped), ", ".join(sorted(dropped)))
        return stopped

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
        # Task 14 Part F.6. `None` for every turn (`priority=0`), so the read
        # loop below is byte for byte the one it has always been; an ambient
        # stream reads through the handle so a voice turn can close it.
        handle = self._register_ambient("stream_turn", req)
        lease: Lease | None = None
        #: BRIEF 817: has the request gone to the engine? `aborted_in` reads it.
        posted = False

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
            lease = await self._acquire(req)
            if handle is not None and handle[1].aborted_by:
                #: BRIEF 817 (decision 216), 815's check on the streaming path:
                #: the abort for his voice turn came while this stream (the
                #: warm, an ambient turn) was still waiting on a full pool, so
                #: there was no read to cancel. Stopped here, before the POST,
                #: as the same `AmbientAborted`; the `finally` hands the slot
                #: back for his turn and the consumer resumes as it does for an
                #: in-flight abort.
                raise handle[1].error()
            posted = True
            opened = lease.pool.client.stream(
                "POST",
                cfg.chat_url,
                json=body,
                headers=_headers(cfg),
                timeout=_timeout(cfg, req.deadline_s),
            )
            #: BRIEF 819: an ambient stream's wait for the response headers is
            #: the handle's cancellable task, as its reads are; a turn's stream
            #: enters exactly as it always has. BRIEF 820: and only an ambient
            #: stream's entry is the lease's `send`; a turn's own stream is
            #: never stoppable before its headers.
            async with (_closes_whole(opened) if handle is None
                        else _entered(opened, handle[1], lease)) as resp:
                lease.resp = resp
                if resp.status_code >= 400:
                    raise _engine_error(req.tier, resp.status_code, (await resp.aread()))
                tools = _ToolCalls()
                lines = resp.aiter_lines()
                while True:
                    remaining = budget.remaining()
                    if handle is not None and handle[1].aborted_by:
                        # The abort landed between two chunks, so there was no
                        # pending read to cancel. Stop before asking for the
                        # next one: leaving the `async with` closes the stream.
                        raise handle[1].error()
                    try:
                        if handle is not None:
                            # An ambient stream: the read rides its own task so
                            # `abort_ambient` can cancel it, which closes the
                            # HTTP stream exactly as task 11's `chat.abort`
                            # does and stops the engine on the disconnect.
                            read = handle[1].bind(
                                asyncio.ensure_future(lines.__anext__()))
                            try:
                                #: BRIEF 891: one cancel reaches the read,
                                #: whoever cancels; its close is waited for.
                                line = await (guarded(read) if remaining is None
                                              else asyncio.wait_for(guarded(read),
                                                                    remaining))
                            except asyncio.CancelledError:
                                cancel_once(read)
                                if handle[1].aborted_by:
                                    raise handle[1].error() from None
                                raise
                        elif remaining is None:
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
                        if handle is not None and not handle[1].past_prefill:
                            # Task 18 Part E: the engine has produced a token,
                            # so this call's prefill is done and paid for. The
                            # flag is what `abort_ambient` reads; it means
                            # nothing unless the call asked for the exemption.
                            handle[1].past_prefill = True
                        yield delta
                for tool_call in tools.flush():
                    yield tool_call
            if not written:
                #: BRIEF 895: a provider's blocking read, off the loop, here.
                await _prefetch_extra(req)
            record(None)
            self._reached(req.tier, True)
            # Exactly once, last, whether or not the engine sent a usage block.
            yield UsageDelta(
                prompt_tokens=call.prompt,
                cached_tokens=call.cached,
                completion_tokens=call.completion,
                finish_reason=call.finish,
            )
        except GatewayError as exc:
            error = exc
            raise
        except BaseException as exc:
            if lease is not None and lease.preempted and isinstance(exc, Exception):
                error = _preempted(req, lease, None if handle is None else handle[1])
                raise error from exc
            mapped = _map_transport(exc, tier=req.tier, deadline_s=req.deadline_s)
            error = mapped or exc
            if isinstance(mapped, TierUnavailable):
                self._note_unreachable(req.tier, mapped)
            if mapped is None:
                # Cancellation, including the GeneratorExit that `chat.abort`
                # produces when it closes the iterator: re-raised untouched,
                # and still recorded in the ledger by the `finally` below.
                raise
            raise mapped from exc
        finally:
            if lease is not None:
                lease.pool.release(lease)
            self._release_ambient(handle)
            _aborted_in(call, handle, error, posted)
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
        return _parse_json(raw, tier=req.tier, finish_reason=choice.get("finish_reason"))

    async def stream_json(self, req: JsonRequest) -> dict[str, Any]:
        """`complete_json` over the streaming path; the parsed object back.

        Task 18 Part F.7, finding F3. Same request, same `response_format`,
        same `BadJson` on text that does not parse -- the deltas are consumed
        here and only the finished object leaves. What the stream buys is the
        one thing a non-streaming call cannot give: the engine's first token,
        which is where `stream_turn` sets `past_prefill` on the ambient handle.
        A call that has asked for the past-prefill exemption
        (`tags[AMBIENT_EXEMPT_TAG] = EXEMPT_PAST_PREFILL`) is left alone by
        `abort_ambient` from that moment on, which is the whole reason
        `Brain._summary_completion` streams the fold.

        The night of 2026-09-06 is why this exists on the JSON path too:
        becoming's 90 s `complete_json` reported `past_prefill: false` at
        `age_s 87.7` after fifty seconds of decode, because on that path there
        is no such moment to observe (`docs/results/18-mind-slice-2.md` F.3).
        """
        parts: list[str] = []
        finish: str | None = None
        async for delta in self.stream_turn(req):
            kind = getattr(delta, "kind", "")
            if kind == "text":
                parts.append(delta.text or "")
            elif kind == "usage":
                #: BRIEF 555: the stream's finish reason rides its last delta,
                #: so a streamed reply its ceiling cut is a length cut here too.
                finish = getattr(delta, "finish_reason", None)
        return _parse_json("".join(parts), tier=req.tier, finish_reason=finish)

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
        yielding: bool = False,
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

        BRIEF 600 (decision 216): `yielding`, inside a deferrable scope (and
        outside a reply run's own work), makes a LONG batch cancellable at the
        hold. The thread encodes text by text and is tracked on the scope, so
        a reply that becomes certain (`abort_deferrable`) stops it after the
        text in hand -- the embedder is free within one text's encode -- and
        `AmbientAborted` carries the vectors made (`partial`, in order); the
        caller re-queues the rest (`scheduler.hold.embed_deferrable`). The
        nightly findings backfill's 64-text batch is the 4.8 s end of 599's
        figures. Without it (every other caller), one batch, as before.
        """
        items = list(texts)
        embedder = self.embedder
        call = _EmbedCall(priority, deadline_s, dict(tags or {}), len(items))
        error: BaseException | None = None
        scope = deferrable.current() if yielding and not deferrable.in_reply() else None
        halt: _EmbedHalt | None = None
        try:
            if not items:
                return []
            if scope is not None:
                halt = _EmbedHalt(str(call.tags.get("consumer") or "embed"), scope)
                if self._reply_coming():
                    #: `_register_ambient`'s rule: a deferrable call that
                    #: reaches the gateway after a reply became certain is
                    #: aborted before it starts.
                    halt.abort("a reply is coming")
                    scope.lost.append(halt.consumer)
                    self.ambient_aborts[halt.consumer] = (
                        self.ambient_aborts.get(halt.consumer, 0) + 1)
                else:
                    scope.track(halt)
                vectors = await asyncio.wait_for(
                    asyncio.to_thread(_encode_until, embedder, items, query, halt),
                    deadline_s)
                call.tokens = halt.tokens
                if halt.aborted_by is not None:
                    stopped = AmbientAborted(
                        f"embed: {halt.consumer} was {AmbientAborted.REASON} "
                        f"({halt.aborted_by}) after {len(vectors)} of {len(items)} text(s)",
                        tier="embed", priority=int(priority), consumer=halt.consumer)
                    stopped.partial = vectors  # type: ignore[attr-defined]
                    raise stopped
            else:
                #: BRIEF 938: in batches, each reading the job's stop.
                vectors, call.tokens = await asyncio.wait_for(
                    asyncio.to_thread(_encode_batched, embedder, items, query), deadline_s
                )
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
            if halt is not None:
                halt.scope.untrack(halt)
            write_row(self.ledger, call.row(error))

    # ---- the one non-streaming round trip -------------------------------

    @contextlib.asynccontextmanager
    async def _job_turn(self, req: Any) -> AsyncIterator[None]:
        """BRIEF 580: A SCHEDULER JOB'S AMBIENT CALL WAITS ITS TURN ON ITS TIER.

        Jobs fired on the same tick (the quarter hour fires `mind_taste`,
        `mind_mood`, `mind_inner_life`, the music scrobble and the 10 s jobs
        together) are not all released into one engine at the same instant
        to race their caps: an ambient call made from inside a job takes its
        tier's turn, one at a time, in arrival order. The wait for the turn is
        metered as waiting (`job_meter.waiting`), so it is not charged to the
        job's cap, and the request's own deadline starts when its turn does.
        A call that is not a job's (a turn, a social remark, the nightly
        pool, the summariser) never takes a turn and is unchanged; so is a
        call on the turn's own path or at the turn's priority.
        """
        meter = job_meter.current()
        if (meter is None or int(req.priority) < AMBIENT_PRIORITY
                or _is_turn_path(req)):
            yield
            return
        tier = str(req.tier)
        consumer = str((req.tags or {}).get("consumer") or meter.name)
        lock = self._turns.get(tier)
        if lock is None:
            lock = self._turns[tier] = asyncio.Lock()
        if lock.locked():
            behind = self._turn_holders.get(tier) or "another job's call"
            async with job_meter.waiting(f"tier {tier}'s turn (behind {behind})"):
                await lock.acquire()
        else:
            await lock.acquire()
        self._turn_holders[tier] = f"{meter.name}: {consumer}"
        try:
            with job_meter.doing(f"the tier {tier} call ({consumer})"):
                yield
        finally:
            self._turn_holders.pop(tier, None)
            lock.release()

    async def _post(
        self, method: str, req: Any, body: dict[str, Any]
    ) -> tuple[_Call, dict[str, Any]]:
        async with self._job_turn(req):
            if not _yields_to_voice(req):
                return await self._post_now(method, req, body)
            return await self._post_yielding(method, req, body)

    # ---- BRIEF 673: a Tier B call yields to clause 0's voice ---------------

    async def _post_yielding(
        self, method: str, req: Any, body: dict[str, Any]
    ) -> tuple[_Call, dict[str, Any]]:
        """The round trip on its own future, so `yield_to_voice` can abort it
        while clause 0's voice request leaves; it is then sent again ONCE, the
        same request, when the voice's first byte has arrived. The aborted
        attempt writes its own row (`CancelledError`), as any abort does. The
        caller's own cancel reaches the attempt in flight, the wait included."""
        consumer = str((req.tags or {}).get("consumer") or method)
        entry = _VoiceYielding(consumer)
        self._voice_seq += 1
        key = self._voice_seq
        self._voice_yielding[key] = entry
        try:
            while True:
                send = asyncio.ensure_future(self._post_now(method, req, body))
                entry.send = send
                try:
                    await asyncio.wait({send})
                except BaseException:
                    #: The caller's own cancel: the attempt is left, and its
                    #: end (an abort's `AmbientAborted`) is read, not leaked.
                    if not send.done():
                        send.cancel()
                    send.add_done_callback(_read_left_attempt)
                    raise
                window = entry.window
                if not send.cancelled() or window is None or entry.reissued:
                    return send.result()
                await window.wait()
                entry.reissued = True
                try:
                    #: 6.1's audio hold still governs: past the first byte the
                    #: robot may be speaking, and an ambient call is then not
                    #: made; its owner asks again after the reply, as ever.
                    self._check_ambient_hold(req)
                except AmbientHeld:
                    with contextlib.suppress(Exception):
                        window.held(consumer)
                    raise
                with contextlib.suppress(Exception):
                    window.reissued(consumer)
        finally:
            self._voice_yielding.pop(key, None)

    def yield_to_voice(self, window: Any) -> int:
        """BRIEF 673: clause 0's voice request is about to leave. Every Tier B
        one-shot call in flight that may yield (`_yields_to_voice`), and that
        has not already gone again, is aborted; each re-sends at the voice's
        first byte (`window.wait`). Synchronous; never raises; the count."""
        stopped = 0
        for entry in list(self._voice_yielding.values()):
            send = entry.send
            if entry.window is not None or entry.reissued or send is None or send.done():
                continue
            entry.window = window
            send.cancel()
            with contextlib.suppress(Exception):
                window.took(entry.consumer)
            stopped += 1
        return stopped

    async def _post_now(
        self, method: str, req: Any, body: dict[str, Any]
    ) -> tuple[_Call, dict[str, Any]]:
        cfg = self.config.for_tier(req.tier)
        _check_images(req.messages)
        self._check_ambient_hold(req)
        call = _Call(method, req)
        error: BaseException | None = None
        handle = self._register_ambient(method, req)
        lease: Lease | None = None
        #: BRIEF 817: has the request gone to the engine? `aborted_in` reads it.
        posted = False
        try:
            lease = await self._acquire(req)
            if handle is not None and handle[1].aborted_by:
                #: BRIEF 815 (decision 216): the abort for his voice turn came
                #: while this call was still waiting on a full pool, so there
                #: was no request to cancel. It is stopped here, before a byte
                #: is sent, as the same `AmbientAborted` an in-flight call
                #: raises; the `finally` hands the slot back for his turn.
                raise handle[1].error()
            async with asyncio.timeout(req.deadline_s):
                # Task 14 Part F.6: the request rides its own future so an
                # abort can cancel *it* rather than the caller's task. The
                # cancellation closes the connection and vLLM stops on the
                # disconnect (measured: `bench/14/partF6/`), which is what
                # makes the abort real on a non-streaming call.
                send = asyncio.ensure_future(lease.pool.client.post(
                    cfg.chat_url,
                    json=body,
                    headers=_headers(cfg),
                    timeout=_timeout(cfg, req.deadline_s),
                ))
                lease.send = send
                posted = True
                if handle is not None:
                    handle[1].bind(send)
                try:
                    #: BRIEF 891: the 12-06 Tier B wedge. This task's own
                    #: cancel (its deadline, his turn's yield, the consumer's)
                    #: reaches the request only as one cancel beside the
                    #: abort's, and the close it starts is waited for.
                    resp = await guarded(send)
                except asyncio.CancelledError:
                    cancel_once(send)
                    if lease.preempted:
                        raise _preempted(
                            req, lease, None if handle is None else handle[1]) from None
                    if handle is not None and handle[1].aborted_by:
                        # Ours, not the caller's: the future was cancelled
                        # under us, and this task was never cancelled.
                        raise handle[1].error() from None
                    raise
            if resp.status_code >= 400:
                raise _engine_error(req.tier, resp.status_code, resp.content)
            data = resp.json()
            #: TASK 111 D.4: the non-streaming half. One `dict.get`, and the
            #: `chatcmpl-...` this response has always carried stops being
            #: thrown away.
            call.take_request_id(data.get("id"))
            call.first_token()
            choice = (data.get("choices") or [{}])[0]
            call.finish = choice.get("finish_reason")
            call.take_usage(data.get("usage"))
            self._reached(req.tier, True)
            return call, data
        except GatewayError as exc:
            error = exc
            raise
        except BaseException as exc:
            mapped = _map_transport(exc, tier=req.tier, deadline_s=req.deadline_s)
            error = mapped or exc
            if isinstance(mapped, TierUnavailable):
                self._note_unreachable(req.tier, mapped)
            if mapped is None:
                raise
            raise mapped from exc
        finally:
            if lease is not None:
                lease.pool.release(lease)
            self._release_ambient(handle)
            _aborted_in(call, handle, error, posted)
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
    """Invariant 5: the caller's deadline, never a library default. The pool
    wait is its own bound (`POOL_ACQUIRE_S`, the 2026-12-03 fault): a turn's
    deadline is None, and a wait for a connection bounded by it was forever."""
    return httpx.Timeout(deadline_s, connect=cfg.connect_timeout_s, pool=POOL_ACQUIRE_S)


def _preempted(req: Any, lease: Lease,
               ambient: _Ambient | None = None) -> PoolPreempted | AmbientAborted:
    """What a call whose slot his turn took (`pool.Lease.stop`) raises. The
    one seam for all three raise sites (`_post_now`, `_entered`, the stream's
    read).

    BRIEF 822 (decision 216: cancelled work resumes after): a call with an
    ambient handle ends as an abort does -- `aborted_by` is `preempt` (unless
    an abort already named it), its deferrable scope records the loss as
    `abort_ambient` would, and it raises the handle's own `AmbientAborted`, so
    its consumer resumes by the route it already takes for an abort and the
    row carries `aborted_in` and `aborted_by` (`_aborted_in`). A call with no
    handle (not ambient) keeps `PoolPreempted`."""
    if ambient is None:
        return PoolPreempted(
            f"tier {req.tier}: {lease.consumer}'s connection was taken for his turn",
            tier=str(req.tier), consumer=lease.consumer)
    if not ambient.aborted_by:
        ambient.aborted_by = ABORTED_BY_PREEMPT
        if ambient.scope is not None:
            ambient.scope.lost.append(ambient.consumer)
    return ambient.error()


def _parse_json(raw: str, *, tier: str, finish_reason: str | None = None) -> JsonReply:
    """The one place a schema'd reply becomes an object. `complete_json` and
    `stream_json` differ in how the text arrives, never in what it must be.
    BRIEF 467 (2): `finish_reason` rides the `BadJson`, so a caller can tell a
    reply its `max_tokens` cut from one that was malformed. BRIEF 555: and
    the parsed object (`JsonReply`), so a call that succeeded says how it
    ended."""
    try:
        parsed = json.loads(raw)
    except ValueError as exc:
        raise BadJson(f"tier {tier}: reply is not JSON ({exc})", raw=raw,
                      finish_reason=finish_reason) from exc
    if not isinstance(parsed, dict):
        raise BadJson(f"tier {tier}: reply is JSON but not an object", raw=raw,
                      finish_reason=finish_reason)
    reply = JsonReply(parsed)
    reply.finish_reason = finish_reason
    return reply


def _body(cfg: TierConfig, req: Any, *, stream: bool) -> dict[str, Any]:
    """The request body. Invariant 1: `messages` is passed through as given.

    `prefix_id` and `tags` are gateway accounting and are never sent.
    """
    body: dict[str, Any] = {
        "model": cfg.served_model_name,
        "messages": list(req.messages),
        # Invariant 2: forwarded on every request, on both tiers. BRIEF 889:
        # a request's `wire_priority`, when set, is what the engine orders it
        # by; the brain's own reading of the call stays `priority`.
        "priority": (req.priority if getattr(req, "wire_priority", None) is None
                     else int(req.wire_priority)),
        "chat_template_kwargs": {"enable_thinking": bool(req.thinking)},
    }
    if req.max_tokens is not None:
        body["max_tokens"] = req.max_tokens
    if req.thinking and getattr(req, "thinking_budget", None):
        # vLLM's own thinking cap. It only means anything with thinking on,
        # so it rides `enable_thinking` and is omitted otherwise: with
        # thinking off there is no reasoning to bound. See `_Header`.
        body["thinking_token_budget"] = int(req.thinking_budget)
    if req.temperature is not None:
        body["temperature"] = req.temperature
    # TASK 94 A.1. The rest of the sampler, the same way and for the same
    # reason: present only when the request set it. Read through `getattr`
    # because a request double in a test that predates the fields must still
    # build a body. BRIEF 721: `CompletionRequest` and `JsonRequest` carry
    # `top_p`, `top_k` and `presence_penalty` too, so the sampling table's row
    # (`brain/turn/sampling.py`) is what every caller actually sends.
    #
    # **With none of them set this block writes nothing**, so the body is
    # byte-for-byte what it was before task 94. That is the control arm of the
    # reply-style bench and `tests/test_turn_sampling_body.py` asserts it
    # against a body built from HEAD's own code, not against a reading of this
    # function.
    if getattr(req, "top_p", None) is not None:
        body["top_p"] = req.top_p
    if getattr(req, "top_k", None) is not None:
        body["top_k"] = req.top_k
    if getattr(req, "min_p", None) is not None:
        body["min_p"] = req.min_p
    if getattr(req, "presence_penalty", None) is not None:
        body["presence_penalty"] = req.presence_penalty
    if getattr(req, "seed", None) is not None:
        body["seed"] = req.seed
    # BRIEF 722: the console's word list, on the turn path only, each sent
    # only when the request carries one (`brain/turn/word_bias.py`).
    if getattr(req, "logit_bias", None):
        body["logit_bias"] = dict(req.logit_bias)
    if getattr(req, "bad_words", None):
        body["bad_words"] = list(req.bad_words)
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
    if getattr(req, "schema", None):
        # A `JsonRequest`, whichever path it takes. `complete_json` sets this
        # itself after calling here (unchanged); `stream_json` has nowhere else
        # to put it, and the two must send the identical body or the streamed
        # comprehension is not the call the non-streamed one was.
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": getattr(req, "schema_name", "response"),
                            "schema": dict(req.schema), "strict": True},
        }
    if stream:
        body["stream"] = True
        # TASK 46 INSTRUMENT A. `continuous_usage_stats` puts the usage block on
        # EVERY chunk, starting with the role chunk that arrives before the
        # first token of content -- so a request the turn engine aborts at the
        # first clause (`turn/engine.py:_one_request`) still has its
        # `prompt_tokens` on the ledger row the `finally` writes. Before it, the
        # usage block was the last chunk of the stream and an aborted request
        # never reached one: `prompt_tokens` and `cached_tokens` were NULL on 30
        # of 34 first calls, which is the population Ryan's first word comes out
        # of.
        #
        # MEASURED ON THIS ENGINE, not taken from the docs (2026-09-18 23:09Z,
        # `:18300`, vllm-0.1.dev20073+g8e685d198, 8 sequential streams): with
        # the flag, usage rides 8 of 8 chunks and chunk 0 carries
        # `prompt_tokens`; without it, 1 of 8. The OTHER candidate --
        # `prompt_tokens_details` on the first chunk under
        # `--enable-prompt-tokens-details`, which this engine runs -- is NOT
        # honoured: `prompt_tokens_details` appears on the terminal usage chunk
        # and on no other, including on a call whose prefix really was cached
        # (`cached_tokens: 2400` terminal, absent from all 16 chunks before it).
        # So `cached_tokens` still cannot be had from an aborted request; the
        # prompt count can, and that is what this flag buys.
        #
        # IT DOES NOT MOVE THE FIRST DELTA. No delta is added or reordered:
        # `_deltas` already calls `take_usage` on every chunk (it is a no-op
        # when `usage` is null) and yields deltas only for `content`,
        # `reasoning` and tool fragments, and `stream_turn` yields its one
        # `UsageDelta` after the loop, exactly once, as before. The only change
        # on the wire is ~90 bytes of JSON inside chunks that were being sent
        # anyway, on a loopback socket.
        body["stream_options"] = {"include_usage": True, "continuous_usage_stats": True}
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
    #: TASK 111 D.4: the streaming half, which is where every TURN call is. The
    #: id repeats on every chunk and `take_request_id` keeps the first.
    call.take_request_id(chunk.get("id"))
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
        return TierUnavailable(f"tier {tier} {TIER_NOT_ANSWERING}: {exc!r}", tier=tier)
    if isinstance(exc, httpx.TimeoutException | TimeoutError):
        return DeadlineExceeded(
            f"tier {tier}: deadline of {deadline_s} s passed ({type(exc).__name__})",
            tier=tier,
            deadline_s=deadline_s,
        )
    if isinstance(exc, httpx.TransportError):
        return TierUnavailable(f"tier {tier} dropped the connection: {exc!r}", tier=tier)
    return None
