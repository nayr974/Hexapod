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

Three engine methods and one that calls no engine. All are `async`. The three
engine methods take the same header arguments; `embed` is different in kind and
is specified in its own section.

```python
class ModelGateway:
    async def stream_turn(self, req: TurnRequest) -> AsyncIterator[Delta]
    async def complete(self, req: CompletionRequest) -> Completion
    async def complete_json(self, req: JsonRequest) -> dict
    async def embed(self, texts: Sequence[str], *, query: bool = False,
                    deadline_s: float | None = None, priority: int = 1,
                    tags: Mapping[str, str] | None = None) -> list[list[float]]
```

### Header arguments, common to the three engine methods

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
| `usage` | `prompt_tokens`, `cached_tokens`, `completion_tokens`, `finish_reason` | exactly once, last, from `usage.prompt_tokens_details.cached_tokens`; `finish_reason` (555) is the stream's, `None` when the engine sent none. The server must run with `--enable-prompt-tokens-details` (task 01) or `cached_tokens` is `None`. |

Cancellation: the caller closes the iterator; the gateway aborts the HTTP
stream. That is how `chat.abort` reaches the engine.

### `complete`

Non-streaming text completion for the appraiser, gist, enrichment and the
nightly jobs. Returns `Completion(text, usage, finish_reason)`.

### `complete_json`

`complete` with `response_format` set to a JSON schema the caller supplies
and the parsed object returned. If the engine returns text that does not
parse, the gateway raises `BadJson` with the raw text attached, and (from
467) the engine's `finish_reason`, so `"length"` names a reply `max_tokens`
cut; it does not retry. Retry policy belongs to the caller. The parsed
object (from 555) is a `JsonReply`, a `dict` carrying the engine's
`finish_reason`; `stream_json`, the same call streamed, reads it off the
`usage` delta, so its `BadJson` and its reply carry it too.

### `embed`

**An in-process embedder, not an engine call** (task 11 Part C). Recall needs a
384-float vector for the turn's text and for every row it stores, on the voice
path, inside a 0.4 s budget it shares with two SQLite reads. The model is
`BAAI/bge-small-en-v1.5`: 12 layers, 384 wide, 133 MB of fp32 ONNX, ~6 ms per
spoken-length query on two CPU threads. Sending that to a tier would cost an
HTTP round trip, a queue slot on an engine whose whole job is the spoken turn,
and a third resident model. So it runs in the brain's own process.

It is on the gateway anyway, and that is the point of this section: **every
model call in the brain goes through the gateway and writes one `ledger` row**,
and an embedder that bypassed both would be the first exception. It does not
weaken "one model per tier, on this box, or nothing": the embedder is not a
tier, it answers no `TierUnavailable`, and it cannot be reached with
`tier="a"`.

| field | type | required | meaning |
|---|---|---|---|
| `texts` | sequence of string | yes | one vector comes back per text, in the same order. An empty sequence returns `[]` and calls nothing. |
| `query` | bool | no, default `False` | apply the model's retrieval instruction prefix. True for the *question*, False for text being stored. The asymmetry is bge's, not the gateway's. |
| `deadline_s` | float or `None` | no, default `None` | as elsewhere, wall clock from call to result. Enforced the only way a thread allows: the caller stops waiting and `DeadlineExceeded` is raised; the worker finishes its batch and its result is dropped. |
| `priority` | `0`, `1`, `2` | no, default `1` | ledger only. Nothing is queued and nothing is forwarded — there is no engine to forward to. |
| `tags` | dict of string to string | no | as elsewhere: ledger labels, never sent anywhere. |

Guarantees:

1. **Width.** Every returned vector is exactly 384 floats — the width
   `brain/store/schema.sql`'s `embeddings` table declares. A pluggable embedder
   that returns another width raises `EngineError`; the store never sees it.
2. **Unit length.** Vectors are L2-normalised, so sqlite-vec's cosine distance
   is `1 - cosine similarity` and a caller can compare it to a similarity
   threshold directly.
3. **Determinism.** The same text gives the same bytes, call after call and
   process after process. Recall's ranking, and any test of it, depends on this.
4. **Off the event loop.** The work is CPU-bound and runs on a worker thread,
   so the body's websocket keeps being served while it runs.

The embedder is pluggable: `ModelGateway(embedder=...)` takes anything with
`dim` and `encode(texts, *, query=False)`. That is what makes the deadline, the
ledger row and recall's ranking testable without the weights, and it is how a
box with no snapshot degrades — `brain.gateway.embed.default_embedder()` falls
back to a deterministic non-semantic embedder and logs a warning, so recall
returns a weak block rather than raising on the voice path.

Errors: `DeadlineExceeded` when `deadline_s` passes, `EngineError` for a
wrong-width embedder. Never `TierUnavailable` — there is no tier. A missing
model file raises `FileNotFoundError` from the embedder, which recall catches
and turns into an empty block (`docs/rules/brain-core.md` section 11, "Recall is
garnish").

## Images

`messages` may carry image parts in the OpenAI `image_url` form with a data
URL. Tier A accepts up to four per request (`--limit-mm-per-prompt
'{"image":4}'`, task 01). The gateway rejects a fifth before sending.

## What the gateway records

Every call writes one `ledger` row (`REWRITE-PLAN.md` 5.5) with: tier,
priority, prefix_id, deadline, TTFT, total time, prompt and cached and
completion tokens, the reasoning tokens inside the completion
(`usage.completion_tokens_details.reasoning_tokens`, never the top-level
key, which this engine does not send; 0 when thinking is off, since the
engine still sends the block; null only when the engine sends no
`completion_tokens_details` at all, which is not the same as zero; added
2026-09-17 23:10Z from task 40, 11f1198, established from 84 captured responses),
finish reason, **the engine's own request id** (`request_id`, the
`chatcmpl-...` the response carries; added 2026-09-26 from task 111 D.4, which
found it already arriving and being thrown away -- with it a row here and a line
in the engine's log are the SAME call, and without it they are joined on a
timestamp and a token count, which is a guess whenever two calls land in the
same second, and this box's ambient traffic runs at 7 to 10 requests a minute
under motion), error class if any, and the tags. This is
the data the yield rule and the prefix budget are checked against.

`embed` writes the same row with the same columns. Its `tier` is the literal
string **`"embed"`** — a value neither engine tier can take, so
`select ... from ledger where json ->> 'tier' = 'embed'` is the whole embed
history and every other query is unaffected. `prefix_id`, `cached_tokens`,
`ttft_ms` and `request_id` are null (there is no prefix, no cache, no first
token, and an embed goes through the `Embedder` object and never sees an HTTP
response to take an id from);
`prompt_tokens` is the WordPiece count fed to the model and `completion_tokens`
is the number of vectors returned.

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

`embed` is `tests/contract/test_model_gateway_embed.py`, a separate file
because it needs no stub server:

- 384 floats per text, in the caller's order, unit length, and the width equals
  the store's `EMBEDDING_DIM`.
- The same text twice gives identical vectors.
- One ledger row per call with `tier == "embed"`, `completion_tokens` equal to
  the number of texts, and a row written for a failed call too.
- A `deadline_s` of 0.02 against a slow embedder raises `DeadlineExceeded` and
  records it.
- An embedder returning the wrong width is refused before the store sees it.
- Against the pinned `BAAI/bge-small-en-v1.5` snapshot, when it is on the box:
  384-d, unit, deterministic, the query prefix changes the vector, and one
  obviously-related pair scores above an obviously-unrelated one. These skip
  themselves when the snapshot is absent, the way the `live` tests skip when a
  tier is down.
