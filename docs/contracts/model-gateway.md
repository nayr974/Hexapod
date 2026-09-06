# Contract: model gateway

The brain's one way to reach a language model. `REWRITE-PLAN.md` 5.4 fixes
the shape; tasks 01 to 06 fixed the numbers behind it. This document is the
frozen interface. Anything not here is not part of the contract.

## Scope

One in-process client, `ModelGateway`, owned by the brain. Every model call
in the brain, the mind and perception's gist path goes through it. There is
no router, no fallback chain, no breaker matrix, no provider abstraction
beyond one OpenAI-compatible HTTP client per tier. One model per tier, on
this box, or nothing: a tier that is down raises `TierUnavailable` and the
caller decides what silence means.

## Tiers

| tier | process | port | what it is for | measured shape (tasks 01 to 03) |
|---|---|---|---|---|
| `a` | `tier-a-vllm.service` | 8000 | the interactive turn, the appraiser, the scene gist, enrichment, the nightly window | no speculator (decision 16); aligned prefix, 500-token volatile tail; ~1 ms of TTFT per uncached prompt token; 1.0 s TTFT and 9 tok/s decode on the interactive turn with the ambient load |
| `b` | `tier-b-vllm.service` | 8004 | sub-second verdicts only: the floor classifier and anything else with a deadline under 1 s | 0.4 s p95 at 2 % duty; a multi-second consumer on this tier costs Tier A's TTFT (task 03) |

The gateway does not decide which tier a caller uses; the caller names it.
The rule for callers is in `REWRITE-PLAN.md` 3 and 6.1: multi-second replies
go to `a`, sub-second verdicts to `b`.

## Methods

All three are `async`. All take the same header arguments.

```python
class ModelGateway:
    async def stream_turn(self, req: TurnRequest) -> AsyncIterator[Delta]
    async def complete(self, req: CompletionRequest) -> Completion
    async def complete_json(self, req: JsonRequest) -> dict
```

### Header arguments, common to all three

| field | type | required | meaning |
|---|---|---|---|
| `tier` | `"a"` or `"b"` | yes | which engine |
| `priority` | `0`, `1`, `2` | yes | 0 interactive, 1 ambient, 2 nightly. Forwarded to vLLM as the request's `priority`. Task 01 measured that it changes nothing while the engine never queues; it is carried because it is free and because the nightly window may queue. |
| `deadline_s` | float or `None` | yes | wall-clock budget from call to last token. The gateway cancels the HTTP request when it passes and raises `DeadlineExceeded`. The floor classifier uses 1.0; recall uses 0.4 (`REWRITE-PLAN.md` 6.1). |
| `prefix_id` | string or `None` | no | names a stable prefix the caller promises is byte-identical across calls with the same id. The gateway uses it for accounting only (cache hit rate per prefix) and never rewrites the prompt. Cache residency is vLLM's. |
| `thinking` | bool | no, default `False` | maps to `chat_template_kwargs.enable_thinking`. Spoken turns keep it off (`DESIGN-SUMMARY.md` 8); `deep_think` turns it on. |
| `tags` | dict of string to string | no | free-form labels for the ledger (`consumer`, `job`, `turn_id`). Never sent to the engine. |

### `stream_turn`

Streams an assistant reply for the interactive path, tools included.

Request adds: `messages` (OpenAI chat messages, stable prefix first, volatile
tail last, per `REWRITE-PLAN.md` 6.1), `tools` (OpenAI function definitions,
optional), `max_tokens`, `stop` (optional).

Yields `Delta` records in order:

| kind | fields | notes |
|---|---|---|
| `text` | `text` | a content fragment. The gateway emits on every SSE chunk; it does not buffer to sentences. Sentence and clause cutting is the voice gateway's job. |
| `reasoning` | `text` | only when `thinking` is true; the reasoning parser's channel. |
| `tool_call` | `id`, `name`, `arguments_json` | complete only; the gateway assembles streamed tool-call fragments and yields once per call. |
| `usage` | `prompt_tokens`, `cached_tokens`, `completion_tokens` | exactly once, last, from `usage.prompt_tokens_details.cached_tokens`. The server must run with `--enable-prompt-tokens-details` (task 01) or `cached_tokens` is `None`. |

Cancellation: the caller closes the iterator; the gateway aborts the HTTP
stream. That is how `chat.abort` reaches the engine.

### `complete`

Non-streaming text completion for the appraiser, gist, enrichment and the
nightly jobs. Returns `Completion(text, usage, finish_reason)`.

### `complete_json`

`complete` with `response_format` set to a JSON schema the caller supplies
and the parsed object returned. If the engine returns text that does not
parse, the gateway raises `BadJson` with the raw text attached; it does not
retry. Retry policy belongs to the caller.

## Images

`messages` may carry image parts in the OpenAI `image_url` form with a data
URL. Tier A accepts up to four per request (`--limit-mm-per-prompt
'{"image":4}'`, task 01). The gateway rejects a fifth before sending.

## What the gateway records

Every call writes one `ledger` row (`REWRITE-PLAN.md` 5.5) with: tier,
priority, prefix_id, deadline, TTFT, total time, prompt and cached and
completion tokens, finish reason, error class if any, and the tags. This is
the data the yield rule and the prefix budget are checked against.

## Errors

| class | when | caller's usual response |
|---|---|---|
| `TierUnavailable` | connection refused, health check failing | interactive: a spoken "I can't think right now" from the filler bank; ambient: skip the tick |
| `DeadlineExceeded` | `deadline_s` passed | floor: fall back to the deterministic score; recall: proceed without |
| `BadJson` | `complete_json` could not parse | caller retries or degrades |
| `EngineError` | HTTP 4xx or 5xx with body | logged, surfaced to the console |

No error is ever raised as a bare exception to the turn engine's emit path;
the turn engine maps them to `run_state: ERROR` or `SILENT` per 6.1.

## Invariants

1. The gateway never rewrites, reorders or truncates `messages`. Prefix
   stability is the caller's responsibility and is checked by the
   `cached_tokens` the gateway records.
2. `priority` is forwarded on every request, on both tiers.
3. One HTTP connection pool per tier; no request is ever sent to a tier
   other than the one named.
4. The gateway holds no conversation state. Compaction and reseed are the
   context builder's.
5. Timeouts are the caller's deadline, never a library default.

## Configuration

From the `knobs` table and the env file: per tier, `base_url`,
`served_model_name` (`tier-a`, `tier-b`), `api_key` (loopback, may be
empty), `health_path` (`/health`), `connect_timeout_s`. Nothing else.

## Conformance tests (`tests/contract/test_model_gateway.py`)

- A stub server that records requests: every call carries `priority`;
  `thinking` maps to the template kwarg; images are capped at four.
- `stream_turn` against a recorded SSE transcript yields text deltas in
  order, one assembled `tool_call`, and one final `usage` with
  `cached_tokens`.
- A `deadline_s` of 0.05 against a slow stub raises `DeadlineExceeded` and
  the connection is closed.
- Closing the iterator mid-stream closes the HTTP stream.
- A refused connection raises `TierUnavailable` within `connect_timeout_s`.
