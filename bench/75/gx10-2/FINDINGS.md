# Task 75 Part B precondition: does Tier B abort on client disconnect?

**Yes, for both streaming and non-streaming, and it is verifiable from this box.**
gx10-1's Part B fix (gist client closes its connection when a voice turn begins)
will free the GPU slot rather than letting the request run to completion.

Read-only: no request sent to Tier B, no service touched. Tier B runs **vLLM
0.28.0** from a venv, not an image, so these are direct file reads —
`/home/ryan/venvs/vllm/lib/python3.12/site-packages/vllm/...`. Version confirmed
two ways: `vllm.__version__` = `0.28.0`, and the boot banner in
`tier-b-vllm.log`, `api_utils.py:333 ... version 0.28.0`. Unit ExecStart is
`deploy/gx10-2/tier-b-vllm.service:183`,
`/home/ryan/venvs/vllm/bin/vllm serve Qwen/Qwen3.5-4B`.

## The code path

**1. The route is decorated.** `entrypoints/openai/chat_completion/api_router.py:51`

```python
@with_cancellation
@load_aware_call
async def create_chat_completion(request: ChatCompletionRequest, raw_request: Request):
```

`:88` carries the same decorator for the second chat route. The gist call is
`POST /v1/chat/completions`, so it goes through this.

**2. The decorator races the handler against a disconnect.**
`entrypoints/serve/utils/api_utils.py:51-93`

```python
handler_task = asyncio.create_task(handler_func(*args, **kwargs))
cancellation_task = asyncio.create_task(listen_for_disconnect(request))
done, pending = await asyncio.wait(
    [handler_task, cancellation_task], return_when=asyncio.FIRST_COMPLETED
)
for task in pending:
    task.cancel()
```

with `listen_for_disconnect` at `:36-48` waiting on `message["type"] ==
"http.disconnect"`. Its own docstring (`:55-59`) notes this deliberately does
**not** use `request.is_disconnected`, which "does not work with middleware" —
which is why a grep for `is_disconnected` finds nothing in the serving layer.

**This is the part that answers the non-streaming case.** For a non-streaming
request the handler awaits the whole generation inside `handler_task`; a
disconnect completes `cancellation_task` first, and `handler_task.cancel()`
raises `CancelledError` inside the generation. Nothing depends on a streaming
response object.

**3. The cancellation reaches the engine.** `v1/engine/async_llm.py:616-624`

```python
# If the request is disconnected by the client, generate()
# is cancelled or the generator is garbage collected. So,
# we abort the request if we end up here.
except (asyncio.CancelledError, GeneratorExit):
    if q is not None:
        await self.abort(q.request_id, internal=True)
    if self.log_requests:
        logger.info("Request %s aborted.", request_id)
    raise
```

**4. The abort frees the slot.** `v1/engine/async_llm.py:749-761`

```python
async def abort(self, request_id, internal=False) -> None:
    """Abort RequestId in OutputProcessor and EngineCore."""
    ...
    all_request_ids = self.output_processor.abort_requests(request_ids, internal)
    await self.engine_core.abort_requests_async(all_request_ids)
```

It reaches `EngineCore`, not just the output processor, so the scheduler releases
the request rather than draining it.

## How gx10-1's change can be verified from gx10-2

### Use `/metrics`, not the log

**The log will show nothing.** `log_requests` is off on this instance — Tier B's
argv carries no log-requests flag and the log contains **0** occurrences of
`Added request` or `aborted` across 13.7 MB. Both abort log lines
(`async_llm.py:623` and `:761`) are gated on `self.log_requests`, so neither will
appear however many aborts occur.

### The counter that does move

    vllm:request_success_total{engine="0",finished_reason="abort",model_name="tier-b"}  0.0

Currently **0.0** — a clean baseline. It is a counter, so any increase is an
abort that actually reached the engine. This is the verification handle:

1. read it before gx10-1's change,
2. have Ryan speak while a gist call is in flight,
3. read it again — an increment is proof the disconnect aborted a real request.

`vllm:num_requests_running` also decrements, but it is a gauge and a completed
request decrements it identically, so **it cannot distinguish an abort from a
normal finish**. Only `finished_reason="abort"` can.

`vllm:num_preemptions_total` is 0.0 and is a different mechanism (scheduler
preemption under memory pressure), not client disconnect. It should not be read
as an abort signal.

## What this does not establish

That the disconnect is *fast*. The abort happens when
`listen_for_disconnect` observes `http.disconnect`, which depends on the client
actually closing the socket rather than just abandoning the response, and on
TCP/ASGI delivery of that event. A client that drops its reference without
closing may not produce the message at all. gx10-1's implementation has to close
the connection, not merely stop reading — and the counter above is what shows
whether it did.

I have also not measured how much GPU time is reclaimed. The abort frees the
scheduler slot; how much of the 814 ms p50 penalty that recovers is Part B's
measurement, not this one.

---

# CORRECTION, 2026-09-24: the counter I named does not move

**`vllm:request_success_total{finished_reason="abort"}` never increments on a
client disconnect. The verification handle above is wrong and should not be used.**

Results 54:459-476 had already established this before I wrote the section above,
and I did not read it. Confirmed first-hand against the venv this box runs:

    async_llm.py:757   all_request_ids = self.output_processor.abort_requests(...)
    async_llm.py:758   await self.engine_core.abort_requests_async(all_request_ids)

The output processor's state is popped at `:757` **before** the engine core is
told at `:758`. When the core's outputs come back,
`output_processor.py:630-633` finds `req_state is None` and `continue`s —
*"Ignore output for already-aborted request."* — and the `IterationStats` update
sits at `:636`, after the skip. The aborted request is never seen by the
finished-request accounting at all.

Results 54 Part D measured it: an abort the engine demonstrably performed (the
occupancy poll went `running 2.0 → 1.0` 114 ms after `socket.shutdown`) left
`abort` at **0.0 → 0.0** while `stop` moved by 2 in the same window, so the
metric was live and simply blind. Its access log recorded the aborted connection
as `200 OK`, 1.46 s later, indistinguishable from a completed request.

## The instrument that does move

    vllm:time_to_first_token_seconds_count
  − vllm:request_queue_time_seconds_count

A TTFT observation that never became a finished request. On this box now:
3,615 − 3,613 = **2**.

Two conditions, both of which change what it means:

- **Read it with the engine idle at both scrapes** (`num_requests_running` and
  `num_requests_waiting` both 0), or an in-flight request inflates it.
- **It is a LOWER BOUND.** An abort *before* the first token leaves no trace in
  any counter — no TTFT observation to strand. Results 54's own test was
  constructed to abort *after* three content deltas precisely because that is
  the case this counter can see.

## Both are now in the 1 Hz record

`hexapod-1hz` already scrapes `/metrics` once a tick, so this costs nothing
extra. `tierb_abort_total` is replaced by `tierb_ttft_count` and
`tierb_ttft_minus_queue`, with `tierb_running`/`tierb_waiting` on the same row
supplying the idleness condition. 54 B/line, 4.43 MB/day, still inside the 5 MB
cap.

The columns changed mid-file at 23:24Z; today's file carries a note and a second
header at the change, since rows before it have the old 12th column and rows
after have 13.

## Why I got it wrong

I read the code path that *calls* `abort` and stopped there, without following
what the abort does to the stats. The counter exists, is registered, and is
exported with a plausible label — everything except incrementing. And results 54
had the answer already: a claim about this box's instruments should be checked
against the results file that measured them before it is published, which is the
repo's own rule and I did not follow it.
