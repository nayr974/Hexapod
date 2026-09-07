# Task 22 Part A: what each engine can do on its own

Scoped without starting anything. gx10-2 is the robot's speech path since task
19, so nothing here launched a server, touched the GPU, or went near the three
running units. Every finding is from the installed source, the shipped docs, or
the binary's own strings.

## Tier B — vLLM 0.28.0

**Flag:** `--api-key KEY` (repeatable), or the `VLLM_API_KEY` environment
variable. The CLI wins: `api_server.py:285`,
`[key for key in (args.api_key or [envs.VLLM_API_KEY]) if key]`.

**Where it is enforced:** `AuthenticationMiddleware`, pure ASGI
(`entrypoints/serve/utils/server_utils.py:30`). It hashes the configured keys
at construction and compares with `secrets.compare_digest` over sha256 digests —
constant time, and the key is never held in plaintext for comparison.

**What is guarded:** `GUARDED_PREFIX = ("/v1", "/v2", "/inference", "/cohere")`.
Everything else is open, **including `/health`**, which is what task 19's
readiness barriers and the units' `ExecStartPre` poll. `OPTIONS` is always
skipped, for CORS preflight. The middleware runs for `websocket` scopes too, not
only `http`.

**Refusal:** `401` with body `{"error": "Unauthorized"}`.

## STT — NeMo-Speech.cpp 0.1.0

**Flag:** `--api-key KEY`, whose own help text reads
`Require Authorization: Bearer KEY`.

**What is guarded:** the `/v1` routes. The shipped `docs/api.md` is explicit
that "the playground, health, readiness, and version routes are intentionally
unauthenticated", so `/health` stays open here too.

**How the WebSocket presents it — and this is the one that matters.**
`docs/api.md`: "send `Authorization: Bearer <key>` to `/v1` routes (WebSocket
clients may use `?api_key=<key>`)". The engine's **own browser playground**,
found in the binary's strings, settles what it actually does:

```js
// HTTP: a header
apiFetch = (url, options={}) => { if (apiKey) options.headers = {...,
    Authorization: `Bearer ${apiKey}`}; ... }
// WebSocket: a query parameter
url = `${scheme}://${location.host}/v1/realtime${key ? '?api_key=' + encodeURIComponent(key) : ''}`
```

A browser cannot set a header on a WebSocket, so the query parameter is the form
the vendor's own client uses and the one the server certainly accepts on the
upgrade. Whether the upgrade ALSO honours the header is not stated and cannot be
tested without restarting the engine with a key, which Part A does not do.

**So the brain's STT client sends both** — the header and the query parameter —
and the results record why. Sending one and guessing wrong would fail the
cutover on a live speech path; sending both cannot. One caution, recorded in
`deploy/gx10-2/README.md`: the query parameter would appear in an access log if
anyone ever adds `--access-log` to the STT unit, which is not set today.

**Refusal:** `401 Unauthorized`, message `missing or invalid bearer token`, in
the engine's error envelope
`{"error": {"message": "...", "type": "invalid_request_error"}}`.

## TTS — our own wrapper

`deploy/tts-qwen3-vc/run_server.py` **is ours**: it imports the upstream
`openai_server`, decorates its `app` with extra routes, and calls
`openai_server.main()`, which is what runs `uvicorn.run(app, ...)`. The wrapper
therefore holds the FastAPI app before it is served, and a check goes in it.

**No proxy is needed, which matters.** A proxy would add a hop to a path task 19
measured at 20 ms, on the robot's live speech path. The fallback the brief
allowed is not being taken.

Added: `_require_bearer`, an HTTP middleware in the wrapper, deliberately the
same shape as vLLM's — `Authorization: Bearer`, `401` with
`{"error": "Unauthorized"}`, `OPTIONS` skipped, and `/health` open so the
readiness barriers keep working.

**It is inert until the key is set.** `TTS_API_KEY` empty or unset means no
check at all, so this lands safely while the engine is serving the robot;
nothing changes until the unit is restarted with the key, and that restart is
Part D's, on a window.

Upstream route list, read from the image without running it:
`app = FastAPI(...)` at `openai_server.py:67`, `GET /health` at 425,
`POST /v1/audio/speech` at 430, `uvicorn.run(app, ...)` at 618.

## Summary: what an unauthenticated caller gets

| Engine | Guarded | Open | Refusal |
|---|---|---|---|
| Tier B | `/v1`, `/v2`, `/inference`, `/cohere` | `/health`, `/metrics`, `OPTIONS` | `401` `{"error": "Unauthorized"}` |
| STT | `/v1/*` incl. `/v1/realtime` | `/health`, readiness, version, playground | `401` `missing or invalid bearer token` |
| TTS | everything | `/health`, `OPTIONS` | `401` `{"error": "Unauthorized"}` |

`/health` is open on all three, so task 19's readiness barriers and the units'
own `ExecStartPre` gates keep working without a key. That was the requirement,
and all three engines satisfy it without configuration.
