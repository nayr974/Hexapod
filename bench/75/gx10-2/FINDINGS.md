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
