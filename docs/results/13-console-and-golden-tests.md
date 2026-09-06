# Task 13 results: the minimal console, and the golden tests

Brief: `docs/tasks/13-console-and-golden-tests.md`.
Raw output, scripts and logs: `bench/13/`.

## Part A: the console API

### What, and where

`brain/console/` (`brain/src/brain/console/`), seven modules, mounted onto the
app `brain.body.server.build_app` already builds, so `/robot`,
`/v1/realtime`, `/health`, `/api/*` and `/console/` are one process on one
listener — which is what `docs/contracts/console-api.md` means by "both
served by the brain".

| file | lines | what it holds |
|---|---|---|
| `brain/src/brain/console/__init__.py` | 180 | `mount_console(app, ...)`, the one entry point `brain.app` calls; the `CONSOLE_TOKEN` rule; the static mount |
| `brain/src/brain/console/api.py` | 829 | the router: every contract route, the bearer token, the `ledger` row behind every write, the robot actions |
| `brain/src/brain/console/events.py` | 470 | the 1,000-event ring, `Last-Event-ID` replay, the SSE stream, the two taps |
| `brain/src/brain/console/knobs.py` | 407 | the knob catalogue, the validation table, the live-apply registry |
| `brain/src/brain/console/health.py` | 379 | the health object: five units by `systemctl --user show` + each engine's own `/health`, cached |
| `brain/src/brain/console/voice.py` | 320 | the voice-clone write, the multipart parser, the restart the TTS unit needs |
| `brain/src/brain/console/errors.py` | 56 | the contract's `{ "error": { "code", "message", "detail" } }` envelope |

Additive changes elsewhere:

* `brain/src/brain/app.py` — four `Config` fields (`console`, `console_token`,
  `console_dir`, `console_static`), `Brain.events` (the bus) and
  `Brain.console`, one `_mount_console()` method, one `console` block on
  `Brain.health()`, and **one line changed**: the engine is built with
  `broadcast=console_frame_tap(self.events, self.hub.broadcast)` instead of
  `broadcast=self.hub.broadcast`. The tap has to be applied there because the
  engine binds the callable it is given at construction; wrapping the hub
  afterwards would not have reached it.
* `brain/src/brain/store/schema.sql` — `'console'` added to `ledger.source`'s
  CHECK (the head of the schema).
* `brain/src/brain/store/migrations/0006_ledger_console.sql` — new.
* `console/index.html` — the placeholder bundle, so `/console/` is a mount
  that can be tested. Part B replaces it.
* `deploy/brain.env.example` — a "THE CONSOLE" section: `CONSOLE_TOKEN`,
  `BRAIN_CONSOLE`, `CONSOLE_DIR`, `CONSOLE_STATIC`, `CONSOLE_TTS_VOICES_DIR`.
* `docs/contracts/console-api.md` — additive only: one route row, the two
  extra event names, two rules, and a "Differences recorded by task 13 Part A"
  section.
* `docs/contracts/store.md` — the `ledger.source` list gains `console`, with
  the reason and the note that recall does not read it.
* `tests/contract/test_store.py` — `LEDGER_SOURCES` gains `console`, and the
  v4-database patch string is re-synchronised with `schema.sql`. **This file
  is outside the ownership the brief gave me**; the brief's own instruction
  ("keep schema.sql's head in sync") forces it, because that test asserts the
  head's exact CHECK text and the ten-value list. Nothing else in it changed;
  51 tests still pass.

### The route table: contract against built

Every row is `docs/contracts/console-api.md`'s. "Built" is what
`app.openapi()` reports, and the two lists are compared **both ways,
method-exact**, in
`tests/contract/test_console_api.py::test_the_openapi_document_matches_the_contract_route_list`.
21 routes over 20 paths.

| contract | built | notes |
|---|---|---|
| `GET /api/state/{table}` | yes | `?where=` (JSON object), `?order=`, `?limit=` (1..1000, default 100). 12 tables readable; `embeddings` is not — a 384-float blob is not a state view and `query` on it needs a neighbour vector |
| `GET /api/state/{table}/{key}` | yes | keyed tables; `knobs` rows come back with `choices` decoded |
| `GET /api/runs` | yes | `?since=&limit=&session=&run_id=`, newest first, with `gate`, `ttft_ms`, `total_ms`, the token counts |
| `GET /api/turns` | yes | `?session=&since=&limit=` |
| `GET /api/jobs` | yes | the `jobs` rows merged with the live scheduler's `after`, `next_fire`, `triggers`, `quiet`; jobs armed but never run appear with no row |
| `GET /api/ledger` | yes | `?source=` takes a comma list |
| `GET /api/health` | yes | see "The health object" below |
| `GET /api/knobs` | yes | **added** by this task and written into the contract's table: the knobs editor's list, bounds decoded, `restart_required` and `live` as booleans |
| `PUT /api/knobs/{name}` | yes | 200 + the applied note, or 202 + a note for `restart_required`; 422 with the bounds |
| `POST /api/robot/{action}` | yes | `start`, `stop`, `restart`, `deploy`, `volume`, `mute`, `unmute` — `restart` **added**, no new route (the action is a path parameter). Differences 1, 2, 3 below |
| `POST /api/voice/clone` | yes | multipart `audio`/`ref_text`/`name`; see "The voice clone" |
| `PUT /api/voice/settings` | yes | `voice`, `speed`, `volume`, `instruct` → the `tts.*` knobs, same validation |
| `PUT /api/stt/substitutions` | yes | replaces `state.stt_substitutions`; difference 4 |
| `POST /api/speakers/{id}/relabel` | yes | writes `speaker_bindings` and broadcasts the `speaker_relabel` frame, `seq_floor` = the session's newest `turn_seq` |
| `POST /api/session/reset` | yes | `Store.day_boundary` + the `session_reset` frame |
| `GET /api/perception/frame` | yes | 503, the "unavailable" shape |
| `GET /api/perception/room` | yes | 503 |
| `GET /api/perception/gallery` | yes | 503 |
| `POST /api/perception/enroll` | yes | 503 |
| `GET /api/events` | yes | see "The event bus" |

One path-parameter **name** differs: the contract writes
`/api/speakers/{id}/relabel` and the app generates
`/api/speakers/{speaker_id}/relabel`, because `id` shadows the builtin in the
handler signature. A parameter's name is not part of the wire shape, so the
comparison normalises every `{...}` to `{}` and the test records the one alias
explicitly (`PARAM_ALIASES`).

**Differences** (all also written into the contract, additively):

1. **`POST /api/robot/volume` sends no frame.** Body protocol v1 has no
   `volume` frame: its out-frame enum is `user_message_ack`, `user_message`,
   `assistant_delta`, `tool_call`, `run_state`, `mood`, `mute`, `beeps`,
   `rest`, `speaker_relabel`, `session_reset`, `wake`
   (`docs/contracts/body-protocol-v1.schema.json:130`, asserted in
   `test_body_protocol_v1_really_has_no_volume_frame`). The contract's own
   conformance line — "with 40 it emits the body frame the body-protocol
   schema validates" — cannot be honoured as written. 150 is rejected 422 with
   the bounds; 40 is stored as `knobs.robot.volume` and `state.volume` and the
   response says plainly that nothing was sent. The frame is body protocol v2's.
2. **`POST /api/robot/deploy` answers 501.** The robot deploy is an SSH
   build-and-install against the Pi (`body/deploy/robot_deploy.py`,
   `make robot-deploy`), minutes long and confirmation-gated. The route exists,
   requires the token, and says what to run instead.
3. **`restart` was added to the robot actions**, and `start`/`stop`/`restart`
   take `{"unit": ...}` naming one of the five units of `deploy/` by short
   name (`tier_a`, `tier_b`, `tts`, `stt`, `brain`). `stop` and `restart` of
   `brain.service` are refused **409**: that is the unit serving the request,
   and a restart would drop the SSE stream meant to report the result.
4. **`PUT /api/stt/substitutions` stores and does not apply.** The table lands
   in `state.stt_substitutions`, validated as a list of
   `[pattern, replacement]`. There is no STT substitution service in this
   brain — `docs/results/11-brain-slice-2.md` recorded that already ("No STT
   substitution service") — and the wake-name aliases the gates use are the
   seeded constant `brain.turn.gates.SEEDED_WAKE_ALIASES`
   (`BRAIN_WAKE_ALIASES`). The response says so.
5. **No `CONSOLE_TOKEN`, no console.** `/robot`'s "an empty token means every
   connection is accepted" is deliberately not carried: this API reads the
   whole store and writes the knobs, and `BRAIN_HOST` on this box is
   `127.0.0.1,10.0.0.44,10.0.0.42`. `mount_console` returns `None`, logs one
   line, and the brain serves `/robot`, `/v1/realtime` and `/health` unchanged.
   `/health`'s new `console` object reports `mounted: false, token: false`.
6. **`/console/` is served unauthenticated.** It is HTML and JavaScript and
   carries no data; every `/api/*` request it makes carries the token.
7. **No `python-multipart` dependency.** FastAPI's `File`/`Form` and
   Starlette's `request.form()` both need it, and it is not in this workspace.
   Adding it would have changed `brain/pyproject.toml` and `uv.lock`, and
   `deploy/brain.service` starts the live brain with `uv run brain`, which
   re-syncs the environment. `brain/console/voice.py` carries a ~40-line
   stdlib multipart parser instead, splitting on `CRLF--<boundary>` so binary
   audio containing the token is not cut at it. Cost: the OpenAPI document
   does not describe the clone route's body fields. That is the whole cost.

### Auth

One bearer token, `CONSOLE_TOKEN`, from the env file, compared with
`hmac.compare_digest` — the same comparison `/robot`
(`brain/body/server.py::_authorized`) and the voice socket use. Two carriers:
`Authorization: Bearer <token>`, and `?token=<token>`. The query carrier is
not optional: `EventSource`, which is what a browser opens `GET /api/events`
with, cannot set a request header. `brain.app.install_token_masking` already
scrubs both `token=<value>` and `Bearer <value>` out of every log line
(`_TOKEN_IN_TEXT`, `_BEARER_IN_TEXT`), so the query carrier costs nothing in
the log and no new masking rule was needed.

A refusal is `401` with the contract's envelope and
`WWW-Authenticate: Bearer realm="hexapod-console"`. No response, error or
detail ever echoes the token; asserted for the 401 path and for four other
routes.

**The token is not in the repo and was not generated into it.**
`deploy/brain.env.example` ships `CONSOLE_TOKEN=` empty with the command to
mint one (`python3 -c "import secrets; print(secrets.token_urlsafe(32))"`) and
says it belongs in `~/.config/hexapod/brain.env` (mode 600). That file was
checked for the key name only (`grep -n '^CONSOLE\|^BRAIN_CONSOLE'`, no
match — the key is not there yet); no value from it was read or printed.
**Ryan's step before Part B: add `CONSOLE_TOKEN=<a fresh value>` to
`~/.config/hexapod/brain.env`.** Without it the restarted brain serves
`/robot` as now and mounts nothing under `/api`.

### The event bus

There was no event bus in this brain. What existed was the **hub**
(`brain/body/hub.py`): one bounded queue per connected socket, a pump per
queue, fan-out to `/robot`. It is not a bus — it drops frames on a full robot
queue (and aborts the run for it), and it keeps no history, so a console that
reconnects has missed everything. `brain/console/events.py` is the small
in-process bus the contract needs, deliberately **beside** the hub:

* `EventBus.publish` is a lock, a `deque` append and one `Event.set` per
  subscriber, and it catches everything. It is called from inside a turn, so
  contract rule 1 ("The API never blocks the turn path") is a property of this
  method. `test_publish_never_raises_however_broken_the_subscriber_is`.
* The ring is 1,000 events (`RING_MAX`), ids monotonic from 1 for the life of
  the process. Replay is from the ring, never from the store.
* Each subscriber has its own bounded `deque` (same 1,000) plus an
  `asyncio.Event`. A console on a slow link loses its oldest events and counts
  them in `dropped`; it can never make `publish` wait. That is the same trade
  the hub makes for a web client.
* Waking is loop-aware: same loop → `Event.set`, another thread (the store
  socket server's, say) → `loop.call_soon_threadsafe`.
  `test_a_publish_from_another_thread_wakes_the_reader`.
* `subscribe(last_event_id)` seeds the replay **under the same lock that
  appends**, so an event is either in the seed or delivered live, never both
  and never neither. `test_subscribing_seeds_the_replay_under_the_same_lock_as_the_append`.

**How the engine feeds it.** `frame_tap(bus, downstream)` wraps the engine's
`broadcast`, which is `Hub.broadcast`; `brain.app` passes the wrapper to
`RunEngine(broadcast=...)`. The hub is called **first** and the bus second, in
a `try/finally`, so nothing the bus does can delay, drop or reorder the frame
the robot needs, and a hub that raises still leaves the event published. Every
body-protocol frame the engine emits therefore passes through the bus:

| frame | event |
|---|---|
| `run_state` | `run_state` (the contract's) |
| `assistant_delta` | `assistant_delta` |
| `mood` | `mood` |
| `user_message`, `user_message_ack`, `tool_call`, `rest`, `mute`, `beeps`, `speaker_relabel`, `session_reset`, `wake` | `frame` (**added**) |

The `frame` bin is the addition. The contract's table has no name for the nine
other frames, and Part B's transcript and tool views need `user_message` and
`tool_call`; inventing a contract name for each would have been the larger
change. A client that knows only the contract's names ignores `frame` and sees
exactly the contract's stream. **What the engine already emitted, and where it
now lands:** the run states (`PENDING`/`STREAMING` are engine-internal; the
four terminals are broadcast), the deltas, the `tool_call` frames, the
`user_message_ack`. The gate trace and the timings are *not* frames — the
engine writes them to the store (`runs.gate`, `runs.ttft_ms`,
`runs.total_ms`, and the gates' own `ledger` rows), so the console reads them
through `GET /api/runs` and `GET /api/ledger`, and the `turn` event tells it
when to re-read. That is the contract's own division: `run_state` and
`assistant_delta` come from the turn engine, `turn` from the store.

`store_tap(bus, store)` is a `Store.register_view_hook` over four tables —
the hook the store already fires after a write, outside its lock, whose
exceptions it logs and swallows:

| table | event | note |
|---|---|---|
| `turns` | `turn` | the new row |
| `jobs` | `job` | the changed row |
| `knobs` | `knob` | `{name, value, writer}` |
| `state.integration.<name>` | `integration` | `{name, reachable, detail, since, last_error}` — the contract's five fields |

The `integration` event is "emitted on a **transition**, not on every probe"
for free: `IntegrationRunner.apply` calls `_write_state()` only inside its
`if changed:` branch, so the store hook already has transition semantics and
no de-duplication was needed. `ledger` is deliberately **not** tapped: it
takes tens of rows per turn and a hook on it would be a `SELECT` per row on
the hot path.

`health` is published by `HealthMonitor` when a component's one-word state
changes. `perception` has no producer in this phase; the name is reserved.

**The stream.** `GET /api/events` opens with a `hello` event carrying
`{ring, first_id, last_id, last_event_id, replayed_from, gap, heartbeat_s}`,
then the replay, then live events, with a `heartbeat` every 15 s.
`hello` and `heartbeat` carry no `id:` field, so neither advances a client's
`Last-Event-ID` and a heartbeat cannot push a real event out of the replay
window. **Replay past the ring is not an error**: the client gets everything
the ring still holds and `gap: true` says it missed some. A 409 would only
have meant "reconnect and lose them anyway" — replay is explicitly "not from
the store", so there is nowhere else to get them. A junk `Last-Event-ID` is a
fresh stream, never a 400: that header comes from the browser's own reconnect
machinery and refusing it would leave a console unable to reconnect.

Measured: `run_state` from `broadcast(...)` to the byte on the socket, over a
real uvicorn server on loopback, **< 100 ms** (the contract's bound; the
assertion is `elapsed < 0.1`, the observed value is sub-millisecond).

*Why the stream tests need a real server.* Starlette's `TestClient` buffers
the whole response before returning it
(`_TestClientTransport.handle_request` runs the app to completion and wraps
the bytes in an `httpx.ByteStream`), and httpx's `ASGITransport` collects
`body_parts` the same way. Neither can read from a stream that has not
ended, and this one never ends — a first attempt with `TestClient.stream`
hung indefinitely. The SSE tests bring up uvicorn on `127.0.0.1:0` in a
thread and read the socket; `tests/rules/test_console_events.py` drives
`sse_stream` as a plain async generator so the same semantics are also
covered with no server at all.

### The knob mechanism, and whether the engine reads live changes

**It did not, and nothing declared a knob.** The `knobs` table has existed
since task 08 and no code had ever written a row to it: every setting this
brain has is read from the environment once, at start (`Config.from_env`,
`GateConfig.from_env`, `PacingConfig.from_env`, `ToolsConfig.from_env`,
`VoiceConfig.from_env`). `GateConfig`'s own docstring says so — "Read once at
construction ... on this box that is the `knobs` table plus a restart". A
`PUT` against an empty table would have had no `type`, `min`, `max` or
`choices` to validate against, which is the whole of what the contract asks
for.

So `brain/console/knobs.py` does two things. `CATALOGUE` **declares** fifteen
knobs and `seed()` writes any that have no row (existing rows are never
touched — not their value, not their bounds). And `APPLIERS` makes the
declaration honest: `restart_required` is `false` only for a knob that reaches
a running object in the same request.

| knob | type | bounds | live? | what it reaches |
|---|---|---|---|---|
| `gate.presence` | enum | `off`/`shadow`/`enforce` | live | `GateStack.config` (replaced with `dataclasses.replace`; `GateConfig` is frozen+slots, and `decide` re-reads `self.config` every turn) |
| `gate.rest` | enum | same | live | same |
| `gate.floor` | enum | same | live | same |
| `gate.floor_theta0` | float | 0.0–1.0 | live | same |
| `turn.max_tokens` | int | 16–4096 | live | `RunEngine.max_tokens` (read per run) |
| `turn.tool_max_iterations` | int | 0–8 | live | `RunEngine.max_tool_iterations` |
| `turn.recall_deadline_s` | float | 0.0–5.0 | live | `RunEngine.recall_deadline_s` |
| `tts.voice` | str | — | live | `Qwen3TtsEngine.voice` (read on the next clause) |
| `turn.decode_pacing` | enum | `off`/`paced`/`paced_first_clause`/`first_clause_hold` | **restart** | `PacingConfig` is frozen and its sizes are derived at construction |
| `tts.speed` | float | 0.5–2.0 | **restart** | stored only: this TTS server takes no speed on a request (`Qwen3TtsEngine.body` sends `model`, `input`, `voice`, `response_format`, optional `instruct`) |
| `tts.volume` | int | 0–100 | **restart** | stored only, same reason |
| `tts.instruct` | str | — | stored | the default per-request direction; empty sends none |
| `robot.volume` | int | 0–100 | stored | difference 1 |
| `robot.mute` | bool | — | stored | the frame is pushed by `POST /api/robot/mute`, which is where a body frame belongs |
| `robot.beeps` | bool | — | stored | same |

Validation order, and what a 422 carries: **type** (coerced the way
`Store._coerce_knob` does, but strictly — `"maybe"` is not a bool and `3.5` is
not an int), then **choices**, then **min**, then **max**. Every 422's
`detail` is `{name, value, type, min, max, choices}` — the bounds, as the
contract requires. Bounds come from the **row**, never from the catalogue, so
a bound Ryan edits in the store stays edited. An unknown knob is 404 with the
list of declared names. `restart_required` knobs return **202** with a note
saying the value is stored and takes effect on the next restart; live ones
return 200 with the note of what was changed
(`"gates.floor_mode = 'enforce'; the next turn's decision reads it"`).

The store's own `Store._check_knob_bounds` still runs underneath, so a knob
written by any other path is bounded too; the console's copy exists so the
failure is a 422 with the bounds rather than a `KnobBoundsError` becoming a
500.

Verified live in `bench/13/03-brain-console-smoke.txt`: a real `Brain`, a real
`PUT /api/knobs/gate.floor` → 200, and `brain.gates.config.floor_mode` reads
`enforce` immediately after.

### The health object: sources and cache

`GET /api/health` (`brain/console/health.py`). Five sources:

| field | source | cost |
|---|---|---|
| `brain`, and `status`, `gates`, `decode_pacing`, `recall`, `voice`, `tools`, `prefix`, `integrations` derived from it | `Brain.health()`, in-process | a dict read; fresh every request |
| `units[]` | `systemctl --user show <unit> --property=Id,LoadState,ActiveState,SubState,UnitFileState,Result,MainPID,NRestarts,ExecMainStartTimestamp,ActiveEnterTimestamp` per unit, resolved with `shutil.which`, argv list, **no shell**, 2 s timeout | one fork per unit |
| `units[].health` | one `httpx` GET on loopback, 1.5 s timeout, never raises | one loopback request per engine |
| `store` | `Store` properties + `os.path.getsize` | cheap; fresh every request |
| `perception` | the store socket the brain published, plus the Phase-4 statement | cheap |
| `events` | `EventBus.health()` | cheap |

The five units, in start order:
`tier-a-vllm.service` (`http://127.0.0.1:8000/health`),
`tier-b-vllm.service` (`:8004`),
`tts-qwen3-vc.service` (`:8013`),
`stt-nemo-speech.service` (`:18801`),
`brain.service` (no URL — this process; its health body is `Brain.health()`
in-process, not an HTTP call to itself).

**Cache: 3 s (`TTL_S`), on the two expensive sources only.** The cheap three
are read fresh on every request, so a console polling once a second sees a
live brain and a three-second-old view of the units. One in-flight refresh is
shared by every concurrent caller (`asyncio.Lock` plus a monotonic stamp), so
ten simultaneous polls are one `systemctl` fork per unit and not ten.
`?force=1` bypasses it, and a unit action forces one refresh so the response
carries the resulting state.

Contract rule 3 holds: there is **no proxy route** to any engine. The probe is
made by the brain from loopback and what the console receives is the status
line and the (small) body. vLLM's `/health` answers 200 with no body at all,
which the prober reports as health and not a fault.

Measured against the running box (read-only GETs only,
`bench/13/03-brain-console-smoke.txt`): all four engine units `active` with
`/health` 200, `brain.service` `active`.

### The voice clone: the path, and the restart

Both answers are read off the unit and the server, not chosen.

**The path.** `deploy/tts-qwen3-vc.service`'s run line binds one host
directory into the container twice —
`-v /home/ryan/Repos/Hexapod/deploy/tts-qwen3-vc:/voices:ro` and
`-v /home/ryan/Repos/Hexapod/deploy/tts-qwen3-vc:/config:rw` — and starts the
server with `--voices /config/voices.json`. So:

* the clip is written to **`deploy/tts-qwen3-vc/<id>.wav`** on the host, which
  is `/voices/<id>.wav` in the container — the same form the existing
  `ref_voice` entry uses;
* the entry is added to **`deploy/tts-qwen3-vc/voices.json`**, rewritten
  atomically (temp file in the same directory, `fsync`, `os.replace`) with
  `json.dump(..., indent=2, ensure_ascii=False)`, which is `run_server.py`'s
  own `POST /voice-seed` formatting, so a console write and a seed write leave
  the file looking the same;
* the entry is
  `{"ref_audio": "/voices/<id>.wav", "ref_text": ..., "language": "English",
  "chunk_size": 8, "speaker_embeddings": "/config/speakers/<id>.pt"}`;
* `deploy/tts-qwen3-vc/speakers/` is created if absent (the unit's fifth
  `ExecStartPre` creates it too).

`CONSOLE_TTS_VOICES_DIR` overrides the directory; the default is resolved from
the package location, not a hard-coded home path.

**The restart: `systemctl --user restart tts-qwen3-vc.service`.**
`deploy/tts-qwen3-vc/run_server.py` reads `/config/voices.json` **once, at
import** (`voices_data`, and the packaging module's `openai_server.voices`)
and precomputes every voice's speaker embedding on the ASGI lifespan
(`_precompute_all_embeddings`). Its only runtime writer, `POST /voice-seed`,
rewrites the `seed` key of a voice that **already exists**. There is no
hot-reload path for a new voice. And the restart is not free: the unit
declares `Requires=tier-b-vllm.service` and barriers on Tier B's `/health`, so
with the chain already up it is ~35 s of engine time (task 06/07's measured
cold engine time; not re-measured here).

The route therefore **writes and returns**, never restarts:

```json
{"voice": "ryan_evening", "audio_path": ".../deploy/tts-qwen3-vc/ryan_evening.wav",
 "container_path": "/voices/ryan_evening.wav", "voices_json": ".../voices.json",
 "enabled": false, "enable_with": "PUT /api/knobs/tts.voice",
 "restart_required": {"unit": "tts-qwen3-vc.service",
   "command": "systemctl --user restart tts-qwen3-vc.service",
   "route": "POST /api/robot/restart {\"unit\": \"tts\"}", "why": "..."}}
```

`enabled: false` is the contract's own sentence — "nothing is enabled until
`PUT /api/knobs/tts.voice`" — repeated in the response, because a person who
has just uploaded a voice and still hears the old one is otherwise looking at
a bug that is not one. Guards: RIFF/WAVE checked on the bytes not the
filename, 32 MB cap (the reference clip every task 05/06 measurement cloned
from is 464,684 bytes), `ref_text` required (`run_server.py` skips the
embedding precompute without one), a name that survives `[a-z0-9_]` slugging,
and 409 on an existing id unless `?replace=1`. The same facts are now in
`docs/contracts/console-api.md` (difference 5).

**Not done, on purpose: the TTS unit was not restarted, and no clone was
uploaded to the live box.** The route was exercised against a `tmp_path`
voices directory only.

### Migration 0006

`brain/src/brain/store/migrations/0006_ledger_console.sql`. `ledger.source`'s
CHECK widens from ten values to eleven, adding `console`, because
`docs/contracts/console-api.md` rule 4 is "Every write is a `ledger` row with
`source: console`" and SQLite refused the row. Method is 0005's, byte for
byte and for 0005's reasons: SQLite cannot ALTER a CHECK, so the table is
rebuilt; `ledger_fts` is FTS5 external content over it, so the index and its
three triggers are dropped up front, recreated character-for-character against
the new table, and refilled with FTS5's `'rebuild'`. Idempotent on a fresh
database (`schema.sql` carries the eleven values, so 0001 creates the new
shape and 0006 then runs as a content no-op). `console` is **not** added to
`brain/context/recall.py`'s `LEDGER_SOURCES`: a console write is Ryan changing
a setting, which is configuration, not a memory.

Verified on a **copy** of the live store, never the live file
(`bench/13/verify-migration-0006.py`, output
`bench/13/01-migration-0006-live-snapshot.json`) — the snapshot is taken with
the SQLite backup API over a `mode=ro` connection, exactly as 0005's verifier
did:

| | |
|---|---|
| source | `~/.local/share/hexapod/hexapod.db`, snapshot 3,690,496 B, schema 5 |
| `ledger` rows before / after | 1,582 / 1,582 |
| ids, per-source counts, `SUM(id)`, `SUM(LENGTH(json))` | unchanged |
| sources present | `model_gateway` 801, `gateway` 760, `integration` 10, `scheduler` 6, `memory` 5 |
| `ledger_fts` rows before / after | 1,582 / 1,582 |
| index / triggers | `ledger_source_ts` and the three `ledger_fts_*`, unchanged |
| `PRAGMA integrity_check` | `ok` before and after |
| CHECK | ten values → eleven, `'console'` appended |
| a `console` row | accepted (id 1583), found by `ledger_fts MATCH 'knob_write'`, index at 1,583 rows |
| a `bogus` row | still refused with `IntegrityError` |
| elapsed | **10.1 ms** (`executescript`) |

The live store is still at schema 5 and will migrate itself on the next brain
start; nothing was applied to it here.

### Tests

| file | tests | what |
|---|---|---|
| `tests/contract/test_console_api.py` | **70** | the contract, route by route: the transcribed route list checked against the contract file, the OpenAPI comparison both ways, every route's 401, the read paths, the knob bounds table, the robot actions, the voice clone, the substitutions, the relabel, the reset, the perception 503s, the SSE stream over a real socket, and the four Rules |
| `tests/rules/test_console_events.py` | **15** | the bus off the HTTP path: ids, the ring, the replay seam, per-subscriber isolation, drop-and-count, cross-thread wake, `sse_stream` as a generator, the tap's ordering |
| `tests/contract/test_store.py` | **51** (unchanged count) | updated for the eleventh ledger source |

```
$ uv run pytest tests/contract/test_console_api.py tests/rules/test_console_events.py \
      tests/contract/test_store.py -q
136 passed, 2 warnings in 3.79s
```

Run with `pgrep -a pytest` empty before each run, per the brief. Individually:
70 passed in 2.76 s, 15 passed in 0.18 s, 51 passed in 0.83 s.

The eight suites the `app.py` change could plausibly have touched were run as
a regression check and are clean —
`tests/test_prefix_warm.py tests/test_import_smoke.py tests/test_log_masking.py
tests/rules/test_run_engine.py tests/rules/test_turn_integration.py
tests/rules/test_integrations.py tests/rules/test_scheduler.py
tests/contract/test_body_protocol_v1.py`: **234 passed**. (Slightly wider than
the brief's "your files only"; the one changed line in `app.py` is on the turn
path and running them was cheaper than guessing.)

The contract's five named conformance tests, by name:

| contract sentence | test |
|---|---|
| every route exists, requires the token, documented shape | `test_every_route_exists_and_requires_the_token` (parametrised over all 21) + the per-route shape tests |
| a knob write outside bounds is 422 with `min`, `max` or `choices` | `test_a_knob_write_outside_bounds_returns_422_with_the_bounds` |
| SSE delivers a `run_state` within 100 ms, and replays after reconnect | `test_the_stream_delivers_a_run_state_within_100ms_of_the_engine_emitting_one`, `test_the_stream_replays_after_a_reconnect_with_last_event_id`, `test_replay_past_the_ring_gives_what_is_left_and_says_there_is_a_gap` |
| `robot/volume` 150 rejected, 40 emits the frame | `test_robot_volume_150_is_rejected_and_40_is_stored` — the second half is difference 1; `test_robot_mute_emits_a_frame_the_body_protocol_schema_validates` is the frame case that does exist, validated against the real schema |
| OpenAPI matches the route list, both ways | `test_the_openapi_document_matches_the_contract_route_list` |

### Lint

```
$ uv run ruff check brain/ tests/contract/test_console_api.py \
      tests/rules/test_console_events.py tests/contract/test_store.py deploy/
All checks passed!
```

`uv run ruff check .` — the whole `make lint` target — also reports
`All checks passed!` at the time of writing. Mid-task it reported 7 errors,
all in `tests/golden/` (Part C's files, in flight in a parallel session: one
`I001` and six `E501` across `test_gates_floor.py`, `test_gates_presence.py`
and `test_structural_silence.py`); none were in a file this part owns and they
were gone by the end. Re-check `make lint` after Part C's final commit.

### Not verified

* **The brain was not restarted**, so nothing here has run in the deployed
  process. `deploy/brain.service` was not touched and no unit was restarted.
  The live brain still reports schema 5 and no `console` object
  (`bench/13/00-live-brain-health-before.txt`), which is the pre-task build.
* **The live route smoke test is Part B's**, after the restart: it needs
  `CONSOLE_TOKEN` in `~/.config/hexapod/brain.env` first (Ryan's step, above).
  What has been exercised end to end is a **freshly built `Brain` in this
  session** with the engines untouched (`bench/13/03-brain-console-smoke.txt`):
  the console mounted, `/api/health` 200 with all four engine units `active`,
  `/console/` 200, a live knob write applied to the real `GateStack`, the
  `console` ledger row written, and 401 without the token.
* **No unit was started, stopped or restarted.** `POST /api/robot/start|stop|
  restart` is implemented against `systemctl --user` (`shutil.which`, argv
  list, no shell, 2 s timeout) and is driven in tests by `StubSystemctl`,
  which records its argv and runs nothing. The only `systemctl` this session
  actually ran was the read-only `show` inside the health probe.
* **Nothing reached the robot.** The `mute`, `speaker_relabel` and
  `session_reset` frames were broadcast to in-test `Hub` clients only.
* **No TTS voice was cloned on the box** and `deploy/tts-qwen3-vc/voices.json`
  is unchanged; the clone route was exercised against a `tmp_path`.
* **`tts.speed` / `tts.volume` are stored and not applied** — this TTS server
  takes neither on a request. If they matter they need either a server change
  or post-processing in `brain/gateway_voice/tts.py`; neither is in this task.
* **`state.stt_substitutions` has no reader.** Nothing consumes the table yet.
* **The 3 s health cache and the 100 ms SSE bound were measured on this box
  under no load.** Neither was measured with a turn in flight.
* **`GET /api/perception/*` returns 503 by construction**, not because a
  perception socket was probed and failed: `perception/` is one empty
  `__init__.py`.
* **No load test.** The bus was not driven at production frame rates with
  multiple subscribers attached; the drop-and-count path is unit-tested, not
  measured.

## Part B: the minimal SPA

`console/index.html`, 50,655 bytes, served by the restarted brain at
`http://10.0.0.42:18792/console/`. Everything below was measured against the
live brain on 2026-09-06 between 18:37Z and 18:49Z; the raw output is under
`bench/13/spa/`.

### The toolchain decision: there isn't one

**One file, no build step, no bundler, no node, no `make` target, no
lockfile.** `REWRITE-PLAN.md` 6.5 names "no build step" as a property worth
keeping and the brief allows "a single-file app with no build step"; node is
not installed on this box and installing it to produce a 50 KB page would be
the largest change in the task. So `console/index.html` is the whole
application: one inline `<style>`, one inline script, vanilla ES2017 with
`fetch` and `EventSource`.

Two consequences worth stating.

* **Editing the file is deploying it.** `StaticFiles` reads it from disk per
  request, so every change after the one restart below was live on the next
  reload. Only Part A's Python needed the restart.
* **Nothing is fetched from outside this box.** No CDN, no web font, no image
  host, no `<script src>`, no `<link rel=stylesheet>`. The page declares its
  own `Content-Security-Policy` — `default-src 'self'; connect-src 'self';
  base-uri 'none'; frame-ancestors 'none'`, with `'unsafe-inline'` on
  `script-src`/`style-src` only because the app *is* the inline style and
  script of this file — and
  `tests/contract/test_console_spa.py::test_the_content_security_policy_is_self_only`
  asserts no host source can appear in it.

Theme: one palette, defined light on `:root` with a
`@media (prefers-color-scheme: dark)` block. Both were exercised — the
geckodriver profile renders light (screenshots 1–6), the box's own Firefox
profile renders dark (`x-brief-command-firefox-screenshot.png`).

### The views, and the routes each uses

`REWRITE-PLAN.md` 6.5's order. The nav is `Overview · Live · Ledgers · Knobs ·
Health · Not yet`.

| # | view | routes it calls | what it shows |
|---|---|---|---|
| 1 | Overview | `GET /api/health`, `GET /api/runs?limit=12`, `GET /api/state/knobs/robot.volume`; on a click `POST /api/robot/{start,stop,restart}` and `POST /api/robot/{volume,mute,unmute}` | the brain tiles (status, uptime, versions, schema, prefix tokens, prefix warm, tools, ring, db size, the three gate modes), the five units with state/sub/PID/restarts/since and each engine's loopback probe, the integrations table with the credentials key booleans, the current session (session id, service day, store path, prelude, decode pacing, recall, voice, perception, wake names), the last run's state/gate/TTFT/total/tokens plus the last eight runs, and the robot strip |
| 2 | Live | `GET /api/events` (SSE), `GET /api/turns?limit=30`, `GET /api/runs?limit=15`, `GET /api/runs?run_id=`, `GET /api/ledger?source=gateway&limit=40` | the stream panel (state, last id, ring, window, replayed-from, gap, heartbeat from the `hello` frame), the transcript (backfilled from `turns`, then live from `turn` / `assistant_delta` / the `user_message` `frame`), the run table with gate and timings, the gate trace, and a raw event log |
| 3 | Ledgers | `GET /api/runs?session=&run_id=&since=&limit=`, `GET /api/jobs`, `GET /api/ledger?source=&since=&limit=` | runs filtered four ways; jobs with the scheduler's live `after` guard list, `next_fire`, `triggers`, `quiet`, `running` and a name/status filter; the generic ledger with a source picker (a `console` row is badged) |
| 4 | Knobs | `GET /api/knobs`, `PUT /api/knobs/{name}` | every declared knob with its type, its bounds *from the row*, a typed editor (select for enum and bool, `min`/`max`/`step` number for int and float, text for str), the `live` / `restart` / `stored` badge, and the response verbatim: 200 with the applied note, **202 with the restart note**, 422 with the bounds |
| 5 | Health | `GET /api/health`, `GET /api/health?force=1` | the header tiles, one card per unit with its systemd properties and the **engine's own `/health` body** pretty-printed (vLLM's empty 200 is labelled, not shown as a fault), then `gates`, `decode_pacing`, `recall`, `voice`, `tools`, `prefix`, `store`, `perception`, `events`, `integrations` as raw JSON, and the whole object at the bottom |
| — | Not yet | none — it *names* routes, it does not call them | galleries and perception frames, enrollment, voice clone management, STT substitutions, robot control beyond start/stop/volume/mute, and the 6.5 history views, each with the route(s) it will use and why it is Phase 7 |

`test_every_api_path_the_spa_calls_is_a_route_in_the_contract` checks every
`/api/…` literal in the bundle against the contract's route list, so the SPA
cannot invent a route; `test_the_phase_7_views_say_not_yet_and_name_their_routes`
checks the same for the routes the "Not yet" view names.

**Robot actions.** The unit rows carry `start` / `stop` / `restart` buttons;
each asks `confirm()` first, and `stop`/`restart` of `brain.service` are
rendered disabled because the API refuses them 409 (Part A, difference 3).
**None of them was clicked against the live box** — the brief forbids it, and
the systemd path is covered by `test_console_api.py`'s stub runner. The
`volume` / `mute` / `unmute` strip is the Phase-2 robot control the brief
allows; `volume` was exercised once through the knob it writes (below).

### The token

`sessionStorage`, this tab only. There is no `localStorage`, no cookie, no
disk, and nothing in the URL. The gate is an in-page panel with a
`type=password` input rather than `window.prompt()`, so the page still renders
behind it; the input is cleared the moment it is read. A `401` from any call
drops the token and puts the gate back, and a `lock` button in the header does
the same on demand.

**The one carrier that is a URL is the contract's own.** `EventSource` cannot
set a request header, so `GET /api/events` takes `?token=` — the carrier
`docs/contracts/console-api.md` defines for exactly this reason, scrubbed from
every log line by `brain.app.install_token_masking`. It is a subresource
request, never the document's address, and
`test_the_only_url_carrier_is_the_sse_stream_the_contract_defines` asserts it
is the *only* place in the bundle where `tok()` reaches a URL.

Proved two ways, because a screenshot cannot prove a negative and a test may
not hold the token's value:

* **By source** (`tests/contract/test_console_spa.py`): no `localStorage`, no
  `document.cookie`, no `indexedDB`; no line that mentions `tok()` also
  mentions `innerHTML`, `textContent`, `.value =`, `.setAttribute`, `alert` or
  `console.log`; no `location`/`history`/`.href =` line mentions it; the only
  `location` write in the file is `location.replace("#/overview")`.
* **In the browser, with the real value** (`bench/13/spa/shots.py`): after each
  view rendered, the page was asked whether the token string occurs in
  `document.documentElement.outerHTML`, `location.href`, `document.title`,
  `localStorage` or `document.cookie`. Only booleans left the browser.
  All six views, on both `127.0.0.1` and `10.0.0.42`:

  | | in_dom | in_url | in_title | in_localStorage | in_cookie | in_sessionStorage |
  |---|---|---|---|---|---|---|
  | every view, both hosts | false | false | false | false | false | **true** |

  `bench/13/spa/26-loopback-views.txt`, `25-lan-views.txt`, and the two
  `*-shots-report-*.json` files.

### Sizes

```
$ wc -c console/index.html ; gzip -9 -c console/index.html | wc -c
50655
15067
$ sha256sum console/index.html
737fdfee5406ee1404cab0eee8713f9f582f3360cd8bf2858faf7ef0edcc853f
```

| | bytes |
|---|---|
| `console/index.html` | **50,655** |
| gzip -9 | **15,067** |
| on the wire from `/console/` | **50,655** — see below |

**The bundle is served uncompressed.** Starlette's `StaticFiles` has no
compression and the brain installs no `GZipMiddleware`, so a browser that
offers `Accept-Encoding: gzip` still gets 50,655 bytes with an `ETag` and a
`Last-Modified` (so the second load is a 304). Recorded, not changed: this is
Part A's mount and a 50 KB one-time transfer on a home LAN is not worth a
middleware, but it is the one line to add if the console is ever served over
anything slower. `bench/13/spa/21-timings.txt`.

### Timings, from the box

`curl` for the unauthenticated bundle; `bench/13/spa/probe.py`, which reads
the token in-process and sends it as a header, for everything else — the token
never reaches a command line, a URL or a log. Five runs each, loopback and the
LAN address; the first run of each set pays the connection and is quoted
separately. Full output: `bench/13/spa/21-timings.txt`.

| request | bytes | first run total | warm runs total |
|---|---|---|---|
| `GET /console/` (127.0.0.1) | 50,583 | 2.5 ms | 0.85–1.3 ms |
| `GET /console/` (10.0.0.42) | 50,583 | 0.68 ms | 1.0–1.6 ms |
| `GET /api/health` | 7,509 | 44.4 ms | **0.3 ms** |
| `GET /api/runs?limit=100` | 33,618 | 4.8 ms | 0.6–0.8 ms |
| `GET /api/state/knobs/robot.volume` | 360 | 2.0 ms | 0.2 ms |
| `GET /api/turns?limit=30` | 12,048 | 2.4 ms | 0.7 ms |
| `GET /api/ledger?source=gateway&limit=40` | 23,941 | 3.2 ms | 1.3 ms |
| `GET /api/jobs` | 3,869 | 2.6 ms | 1.0 ms |
| `GET /api/knobs` | 4,688 | 2.3 ms | 0.7 ms |

The 44 ms first `/api/health` is Part A's cache being cold: five
`systemctl --user show` forks plus four loopback engine probes. Every call
inside the 3 s TTL after it is **0.3 ms**, which is the whole point of the
cache. `?force=1` pays the 44 ms again by design.

### What a cold load costs

`bench/13/spa/coldload.py`, headless Firefox, token already in
`sessionStorage`, measured 1.5 s after navigation — before the Overview's 5 s
poll fires a second round, which is what inflates a naive count.

| | 127.0.0.1 | 10.0.0.42 |
|---|---|---|
| requests | **4** | **4** |
| the document | `/console/`, 50,583 B decoded, 19 ms | 17 ms |
| `GET /api/runs` | 4,393 B, 16 ms | 9 ms |
| `GET /api/health` | 7,808 B, 59 ms | 59 ms |
| `GET /api/state/knobs/robot.volume` | 660 B, 42 ms | 42 ms |
| DOMContentLoaded / load | 19 ms | 17 ms |

Four requests: the document and the three the Overview makes. The SSE stream
is a fifth connection and does not appear as a resource entry — it is opened
at boot and stays open. Every other view adds one to four requests when it is
first shown; nothing is prefetched. `bench/13/spa/20-cold-load.json`.

### The restart, and migration 0006

**One restart of `brain.service`, and nothing else.** No tier, TTS or STT unit
was touched. `bench/13/spa/10-before-restart.txt` and `11-restart-record.txt`.

| | |
|---|---|
| issued | `systemctl --user restart brain.service`, **2026-09-06T18:37:20.134Z** |
| `systemctl` returned | 0.27 s |
| `/health` 200 again | **1.29 s** after the command (18:37:21.430Z) — the same ~1 s task 09 Part B measured |
| MainPID before → after | 861290 → **973944** |
| `NRestarts` | 0 → 0 (a restart is not a failure) |
| `ActiveEnterTimestamp` | 17:08:42 UTC → **18:37:20 UTC** |

**Migration 0006.** The migration runner logs nothing of its own (a small
finding: `brain/src/brain/store/migrate.py` has no `log.` call at all), so the
line in the brain log is the store's, and the record of the migration is the
`schema_migrations` row:

```
2026-09-06 18:37:20,653 INFO brain.app: store: /home/ryan/.local/share/hexapod/hexapod.db (schema version 6)
```
```
schema_migrations = [(1,'initial','2026-09-06T04:53:18.668Z'),
                     (2,'speaker_epoch_text','2026-09-06T04:53:18.668Z'),
                     (4,'recall','2026-09-06T12:59:22.424Z'),
                     (5,'ledger_sources','2026-09-06T16:02:33.329Z'),
                     (6,'ledger_console','2026-09-06T18:37:20.634Z')]
```

| | before | after |
|---|---|---|
| `schema_version` (store, and `/health`) | **5** | **6** |
| `ledger` rows | **1,582** | **1,586** |
| `ledger_fts` rows | 1,582 | 1,586 |
| `knobs` rows | **0** | **15** |
| `ledger.source` CHECK | ten values | eleven, `'console'` appended |
| `PRAGMA integrity_check` | ok | **ok** |
| file size | 3,690,496 B | 3,690,496 B |

The migration itself moved no rows — Part A's dry run on a copy had already
shown 1,582 → 1,582. The four new `ledger` rows are the three integration
probes and the boundary the restarted brain wrote in the seconds after; the
fifteen `knobs` rows are `brain.console.knobs.seed()` declaring the catalogue
into a table that had never held a row (Part A said so, and this is the first
time it ran against the live store). Read-only `sqlite3` over a `mode=ro`
connection throughout; nothing here opened the live file for writing.

Other lines from the same start:

```
brain.app:     context: prefix aligned 13981 -> 15680 tokens (+1699 padding, 10 block(s) of 1568, block size from metrics, 7 tool(s) counted)
brain.app:     context: prefix warm 402 ms (prompt 15888, cached 15680, 3 completion token(s), 7 tool spec(s) on the request)
brain.console: console: 15 knob(s) declared, 15 seeded now (gate.presence, gate.rest, gate.floor, gate.floor_theta0, turn.max_tokens, turn.tool_max_iterations, turn.recall_deadline_s, turn.decode_pacing, robot.volume, robot.mute, robot.beeps, tts.voice, tts.speed, tts.volume, tts.instruct)
brain.console: console: serving /console/ from /home/ryan/Repos/Hexapod/console
brain.console: console: API mounted on /api (token set, 1000-event ring)
```

**Prefix warm: ok, 402 ms, 15,680 of 15,888 prompt tokens cached** — the warm
turn hit the cache the alignment built, so the first person's turn does not pay
task 09's 6.6 s.

`GET /health`'s new `console` block, from the live brain:

```json
{"mounted": true, "token": true, "enabled": true,
 "events": {"ring": 1000, "buffered": 25, "first_id": 1, "last_id": 25,
            "subscribers": 0, "counts": {"job": 22, "integration": 3}}}
```

And the two probes that say the auth rule holds on the live listener:
`GET /console/` with no header → **200** (rule 6, the bundle carries no data);
`GET /api/health` with no header → **401**. Both before the restart were 404.

### The live smoke

**Every view, both addresses.** `bench/13/spa/26-loopback-views.txt` and
`25-lan-views.txt`: all six views rendered on `http://127.0.0.1:18792/console/`
and on `http://10.0.0.42:18792/console/`, the gate down, the nav item
highlighted, and content in `#view`:

| view | chars rendered (loopback / LAN) | screenshot |
|---|---|---|
| Overview | 1,876 / 1,877 | 177,963 B |
| Live | 9,066 / 9,066 | 213,464 B |
| Ledgers | 37,767 / 37,767 | 204,875 B |
| Knobs | 1,884 / 1,884 | 163,406 B |
| Health | 14,307 / 14,306 | 119,647 B |
| Not yet | 1,453 / 1,453 | 142,431 B |

**The SSE stream, with a real event.** `bench/13/spa/sse_smoke.py` opened
`GET /api/events` with the bearer header, then drove one text turn on session
`console-probe` through `bench/11/partF/one_turn.py` — a session the Pi is not
registered on, so the hub broadcast to that socket and to nobody else and the
robot stayed silent. `bench/13/spa/22-sse-smoke.txt`:

```
hello   {"ring":1000,"first_id":1,"last_id":50,"last_event_id":null,
         "replayed_from":null,"gap":false,"heartbeat_s":15.0}          t=0.004 s
id 51  frame            rest/wake                                      t=1.547 s
id 52  turn             turns row 411, role user
id 53  frame            user_message_ack
id 54  frame            user_message
id 55  assistant_delta  "ok"                                           t=1.864 s
id 56  turn             turns row 412, role assistant
id 57  run_state        final                                          t=1.960 s
```

The turn itself: `ttft_ms=316`, `total_ms=411`, prompt 16,081, cached 15,680,
completion 2, `runs.gate = "presence:daemon-stale rest:awake floor:solo"`. The
`hello` frame carries no `id:` and did not advance the client's
`Last-Event-ID`, exactly as Part A's contract addition says; the first real
event is 51 and the ids are contiguous to 57. Seven of the nine event names the
Live view listens for appeared in one turn.

**The knob round-trip.** `bench/13/spa/23-knob-roundtrip.txt`. The current
value written back, once each, through the route the Knobs view uses:

| write | status | response |
|---|---|---|
| `PUT /api/knobs/gate.floor {"value":"shadow"}` (live knob, current value) | **200** | `applied: "gates.floor_mode = 'shadow'; the next turn's decision reads it"` |
| `PUT /api/knobs/tts.speed {"value":1.0}` (restart-required, current value) | **202** | `note: "stored; tts.speed is read from the environment at start, so this takes effect on the next brain restart"` |
| `PUT /api/knobs/gate.floor_theta0 {"value":9.5}` | 422 | `detail: {name, value, type:"float", min:0.0, max:1.0, choices:null}` |
| `PUT /api/knobs/gate.floor {"value":"maybe"}` | 422 | `detail.choices: ["off","shadow","enforce"]` |
| `PUT /api/knobs/nope.nope` | 404 | "there is no knob 'nope.nope'; the console declares its knobs at start" |

Both values are unchanged afterwards (`gate.floor` = `shadow`, `tts.speed` =
1.0), and both writes left a `ledger` row with `source: "console"`,
`writer: "brain.console"` and `remote: "127.0.0.1"` — contract rule 4, on the
live store, for the first time:

```json
{"id":1594,"source":"console","writer":"brain.console",
 "json":{"event":"knob_write","remote":"127.0.0.1","path":"/api/knobs/gate.floor",
         "name":"gate.floor","value":"shadow","previous":"shadow",
         "applied":"gates.floor_mode = 'shadow'; the next turn's decision reads it",
         "restart_required":false,"error":null}}
```

**The filters.** `bench/13/spa/24-filters.txt`. `GET /api/runs` unfiltered → 5
of 100; `?session=console-probe` → 3 (the probe turn's PENDING/STREAMING/FINAL
rows); `?run_id=r13dd4bfd4a68` → the same 3; `?since=2026-09-06T18:44:00Z` →
3; `?session=nope` → 0; `?limit=99999` → 422 "limit must be 1..1000".
`GET /api/jobs` → 6 jobs, each merged with the scheduler's live view: the three
`integration_*` probes are `quiet: true` with `after: []` and a `next_fire`,
`prefix_rewarm` carries **`after: ["boundary_0400"]`** with `next_fire: null`
(the after-guard state the brief asks the view to show), and none is running.
`GET /api/turns?session=console-probe` → 2.

### The screenshots

`bench/13/spa/screenshots/`, 1400×900, headless Firefox 155.0.

| file | bytes | what it shows |
|---|---|---|
| `1-overview.png` | 177,963 | the brain tiles, all five units `active` with their loopback probes 200, integrations, the session, the last run FINAL with its gate and timings, the robot strip |
| `2-live.png` | 213,464 | the stream panel (open, ring 1000, window 1..44, gap false), a real transcript, five runs with their gate strings, four gate-trace rows with `admit`, the trace arrows, the modes and the rest weight |
| `3-ledgers.png` | 204,875 | 100 runs with the four filters, TTFT/total/prompt/cached per row, and the jobs card below |
| `4-knobs.png` | 163,406 | all fifteen knobs with bounds, typed editors and the `live` / `restart` / `stored` badges |
| `5-health.png` | 119,647 | the five unit cards with their systemd properties and each engine's own `/health` body (Tier A and Tier B labelled "no body — vLLM's /health answers 200 empty", TTS `{"status":"ok","model_loaded":true}`, STT `{"status":"ok","version":"0.1.0"}`) |
| `6-notyet.png` | 142,431 | the six Phase 7 subjects with the routes each will use |
| `0-token-gate.png` | 33,908 | the gate as a first visitor sees it, and as it comes back after `lock` |
| `x-brief-command-firefox-screenshot.png` | 34,499 | the brief's literal command, and the **dark** theme |

Each PNG was verified non-blank two ways: the byte size above, and the
`#view` character count in the table further up (a failed render is 0–74
chars; the smallest real view is 1,453).

**How the token was injected, and why not the brief's command.** The brief's
`firefox --headless --screenshot <out> --window-size=1400,900 <url>` *does*
work on this box — `x-brief-command-firefox-screenshot.png` is that exact
command — with one wrinkle worth recording: **Firefox here is a snap
(155.0-1, rev 8815) and cannot write a screenshot outside `$HOME`**, so a path
under `/tmp` silently produces no file. But that mode cannot do the two things
the shots need: it cannot seed same-origin `sessionStorage` before the app
boots (a bootstrap page in the scratchpad is a *different origin* and shares no
storage with `http://10.0.0.42:18792`, so the brief's suggested trick cannot
work), and it cannot wait for a view's fetches to land. So the same headless
Firefox binary is driven through **geckodriver** (`/snap/bin/geckodriver`, on
the box already) by `bench/13/spa/shots.py`:

1. navigate to `/console/` — the gate appears, which is itself asserted;
2. `sessionStorage.setItem(key, token)` through WebDriver `execute/sync`, with
   the token passed as a **script argument** — it is never in a URL, never on a
   command line, never in a file;
3. `location.reload()` so the app boots with the token already in storage;
4. one screenshot per view by hash, after a 3 s settle;
5. the in-page token proof above;
6. `sessionStorage.removeItem(...)` and back to `/console/` for the gate shot.

The token is read from `~/.config/hexapod/brain.env` inside the process and is
never printed. The same script produced the LAN run against `10.0.0.42`.

One thing this found and fixed: a hash change is a *same-document* navigation,
so seeding storage and then changing the hash left the gate overlay up with the
app running behind it. The bundle now self-heals — a hashchange with a token
present and the gate still up boots the app — and the harness reloads
explicitly.

### For Ryan, from the Windows box

* **URL:** `http://10.0.0.42:18792/console/`
  (`http://gx10-1:18792/console/` if the name resolves; `BRAIN_HOST` is
  `127.0.0.1,10.0.0.44,10.0.0.42` and `BRAIN_PORT` is 18792, so 10.0.0.44
  serves it too.)
* **Token:** on the GX10, in `~/.config/hexapod/brain.env` (mode 600), key
  **`CONSOLE_TOKEN`**. Read it with
  `ssh gx10-1 "grep '^CONSOLE_TOKEN=' ~/.config/hexapod/brain.env | cut -d= -f2-"`.
* **What to paste:** the value only — no `CONSOLE_TOKEN=`, no quotes — into the
  one box the page shows on first load, then `Unlock`. It is held in that
  tab's `sessionStorage`: closing the tab forgets it, and so does the `lock`
  button in the header.
* No HTTPS and no certificate: this is plain HTTP on the home LAN, which is
  what `docs/contracts/console-api.md` specifies ("never the Wi-Fi AP side
  without the token").
* The question the brief asks him: **what is missing that you would use
  daily.**

### Files changed by Part B

| file | what |
|---|---|
| `console/index.html` | the SPA. Replaces Part A's placeholder |
| `console/README.md` | the toolchain decision, the serving, the token rule, the view/route table |
| `tests/contract/test_console_spa.py` | **new**, 17 tests |
| `bench/13/spa/` | `probe.py`, `sse_smoke.py`, `shots.py`, `coldload.py`, eight records, eight screenshots |

**Nothing under `brain/src/` was touched.** Part A's API needed no fix: every
route the SPA calls answered as its results section says it would, including
the two 422 shapes, the 202, the 404 and the 401. The two defects found were
both in the SPA and both fixed before the final screenshots — a
one-level-deep `Array.prototype.flat` that dropped the "Not yet" route lists,
and `health.store.size_bytes` where the API's key is `health.store.bytes`.

### Tests and lint

```
$ uv run pytest tests/contract/test_console_spa.py
17 passed, 2 warnings in 0.20s
$ uv run pytest tests/contract/test_console_spa.py tests/contract/test_console_api.py
87 passed, 2 warnings in 3.32s
$ make lint
uv run ruff check .
All checks passed!
```

`pgrep -a pytest` was empty before each run. `make test` was not run (the
brief's instruction; Part C is in flight in a parallel session).

The seventeen SPA tests, by what they hold: the bundle serves at `/console/`
and is the SPA and not the placeholder; it is served unauthenticated while
`/api/*` is not; `console/` is one HTML file and a README with no
`package.json`, `node_modules` or `dist`; the size bounds (128 KiB raw,
32 KiB gzipped); no external `src`/`href`, no `@import`, no non-`data:` CSS
`url()`, no `<script src>`, no stylesheet link; the CSP is self-only with no
host source anywhere in it; the token is in `sessionStorage` and not in
`localStorage`, a cookie or IndexedDB; no line that touches the token touches a
DOM sink; no `location`/`history` line touches it and the only `location` write
is the router's; the `?token=` carrier appears exactly once and on
`/api/events`; the gate input is a cleared password field; a 401 drops the
token and re-shows the gate; the six views are in 6.5's order; every `/api/…`
literal is a contract route; the Phase 7 view names only contract routes; a
unit action is `confirm()`ed; and the bundle carries the two Part A
differences it displays.

### Differences from the brief

1. **Six nav items, not five.** The Phase 7 "not yet" list is its own tab
   rather than being scattered through the five views, so a person looking for
   the gallery finds one place that says where it will be. The five the brief
   names are the first five, in 6.5's order.
2. **The screenshots are driven through geckodriver, not
   `firefox --screenshot` alone.** Reason and evidence above; the brief's
   literal command is also recorded, as the gate shot it necessarily produces.
3. **A generic ledger view was added to view 3.** The brief asks for "runs and
   jobs ledgers"; `GET /api/ledger` is the route that makes a console write
   auditable from the console, and it is three filters and a table.
4. **The token gate is an in-page panel, not `window.prompt()`.** A modal
   `prompt` blocks rendering, cannot be styled, and is what makes a headless
   screenshot impossible; the brief's "a prompt on first load" is honoured as a
   focused password field on an otherwise-blank page.
5. **`bench/13/spa/`, not `bench/13/`.** The brief's own file ownership put
   Part B's measurements there, next to Part C's `bench/13/golden/`.

### Not verified

* **The load time from Ryan's Windows box.** That is his step. Everything above
  is measured from the GX10 itself, where the whole page is 50,655 bytes and
  four requests and the server side of a cold load is under 100 ms.
* **The robot actions against the live robot.** `start` / `stop` / `restart` of
  a unit were never clicked and `POST /api/robot/{start,stop,restart}` was
  never sent to the live brain; the buttons are covered by
  `test_console_api.py`'s stub `systemctl`. `POST /api/robot/volume`,
  `/mute`, `/unmute` were not sent either — the volume path was exercised
  through the knob it writes, which is the same store write with no frame
  (Part A, difference 1).
* **A second browser.** Firefox 155 only. Nothing in the bundle is
  Firefox-specific (`fetch`, `EventSource`, `sessionStorage`, CSS grid), but
  Chrome and Edge are untested.
* **Compression on the wire.** Measured as absent, not fixed.
* **The voice-clone and perception views.** Phase 7; the routes answer and the
  "Not yet" view names them, but nothing calls them.

## Part C: the golden tests

Every RRRobot test that exercises a rule or contract this brain carries is
ported into `tests/golden/`, with a per-file header naming the RRRobot file
and commit `fae7481` and a per-test disposition line. The inventory, the
dispositions and the counts are `bench/13/golden/inventory.tsv`,
`dispositions.tsv` and `counts.tsv`; the run and the lint are
`bench/13/golden/pytest-golden.txt`.

### What the plan counts, and where it actually is

`REWRITE-PLAN.md:840` (Phase 0): "Port the model-free golden tests and the
motion tests." `REWRITE-PLAN.md:910` (section 8): "**Golden tests.** The
existing model-free suites, ported." `REWRITE-PLAN.md:858` (the Phase 2
gate): "Gate: golden tests pass; the rules tests in `docs/rules/` pass; the
contract tests pass on both sides against the existing Pi app; ..."

The brief says those suites live in RRRobot's `brain/tests/`. Two of the nine
areas it lists do not: at `fae7481`, `brain/tests/` is `golden/` (41 files)
plus one live integration file, and

* the **turn-end paths** are `cortex/tests/test_turn_detector.py`, and
* the **substitution table** is `cortex/tests/test_substitutions.py`.

Both are inventoried and ported anyway, because `REWRITE-PLAN.md` 6.2 folds
the cortex gateway into this brain (`brain/gateway_voice/`) and Phase 0 names
no directory. `robot/tests/motion/` (7 files) is the plan's *motion* tests,
a separate Phase-0 item and a separate package (`base/`, Phase 5); it is
**not** inventoried here.

### Counts

Inventoried: **43 files, 402 tests** — 41 files / 383 tests under
`brain/tests/`, 2 files / 19 tests under `cortex/tests/`.

| Disposition | brain/tests | cortex/tests | total |
|---|---|---|---|
| carried (assertion intact) | 112 | 6 | **118** |
| carried-failing (xfail, strict) | 6 | 0 | **6** |
| re-derived (a decision changed the rule) | 18 | 8 | **26** |
| dropped (the code it tests is gone or not yet built) | 247 | 5 | **252** |
| **total** | **383** | **19** | **402** |

Ported suite: **11 files, 157 tests — 152 passing, 5 xfail(strict=True)**.
The port is not 1:1 in test count: six RRRobot tests split in two (a passing
half and a carried-failing half), and several RRRobot tests that asserted the
same rule through different fixtures collapse into one.

Per RRRobot file (full table in `bench/13/golden/counts.tsv`); every file with
a non-zero carry:

| RRRobot file | tests | carried | carried-failing | re-derived | dropped | ported to |
|---|---|---|---|---|---|---|
| `golden/test_engine.py` | 29 | 13 | 2 | 3 | 11 | `test_run_state_machine.py` |
| `golden/test_floor_gate.py` | 32 | 27 | 0 | 1 | 4 | `test_gates_floor.py` |
| `golden/test_rest_gate.py` | 28 | 24 | 0 | 2 | 2 | `test_gates_rest.py` |
| `golden/test_wake_parse.py` | 21 | 9 | 3 | 2 | 7 | `test_structural_silence.py` |
| `golden/test_session_store.py` | 16 | 4 | 0 | 2 | 10 | `test_store_session.py` |
| `golden/test_voice_presence_gate.py` | 15 | 14 | 0 | 1 | 0 | `test_gates_presence.py` |
| `golden/test_scheduler.py` | 15 | 10 | 1 | 3 | 1 | `test_scheduler.py` |
| `golden/test_ws.py` | 8 | 3 | 0 | 0 | 5 | `test_body_frames.py` |
| `golden/test_backpressure.py` | 5 | 5 | 0 | 0 | 0 | `test_body_frames.py`, `test_run_state_machine.py` |
| `golden/test_speech_grounding.py` | 5 | 0 | 0 | 4 | 1 | `test_compaction.py` |
| `golden/test_review_fixes2.py` | 8 | 1 | 0 | 0 | 7 | `test_run_state_machine.py` |
| `golden/test_reset.py` | 2 | 2 | 0 | 0 | 0 | `test_store_session.py` |
| `cortex/tests/test_turn_detector.py` | 8 | 6 | 0 | 2 | 0 | `test_turn_end.py` |
| `cortex/tests/test_substitutions.py` | 11 | 0 | 0 | 6 | 5 | `test_substitutions.py` |
| 29 other files | 209 | 0 | 0 | 0 | 209 | — |

The 252 dropped fall into four groups, each with its reason on every row of
`dispositions.tsv`:

1. **The provider stack (≈110 tests).** `test_resident.py`,
   `test_dual_resident.py`, `test_resident_routing.py`, `test_breaker.py`,
   `test_parse.py`, `test_prefill_oneshot.py`, `test_providers_helpers.py`,
   `test_review_fixes.py`, `test_tool_fallback.py`, `test_model_config.py`,
   `test_mcp_server.py`, `test_qmd_daemon.py`, `test_warm_cache.py`,
   `integration/test_qwen_live.py`. The claude-CLI resident, the LM Studio
   one-shots, the backend selector, the MCP stdio bridge, the qmd daemon and
   the Tier-2 warm cache have no successor: `REWRITE-PLAN.md` 6.1 replaces
   all of it with one model gateway over two vLLM tiers.
2. **The console (≈40 tests).** `test_web*.py`, `test_app.py`. Part A of this
   task owns the console API and `tests/contract/test_console_api.py`.
3. **Already covered by the rules suite (≈35 tests).** `test_context.py`,
   `test_tools.py`, `test_supersede_merge.py` and parts of others. Re-porting
   would duplicate `tests/rules/` (17.7k lines) against the same code rather
   than add evidence; each row says which rules file covers it.
4. **Not yet built (≈20 tests)** — the honest sub-group, listed below.

### Carried-failing: the five xfail(strict=True)

Each is a test whose RRRobot assertion is intact and which fails against this
brain. None weakened, none of the brain's code touched.

**1. Preempt is not implemented.**
`tests/golden/test_run_state_machine.py::test_real_user_turn_preempts_lower_priority_run`
(from `brain/tests/golden/test_engine.py:407-421`).

* RRRobot: `assert h2.admission is Admission.PREEMPT` and
  `run1.state is RunState.ABORTED` — `brain/reachyd/turn/engine.py:739`
  ("`return Admission.PREEMPT, active`") and `:783-789` (the bounded
  re-admit).
* This brain: `brain/src/brain/turn/engine.py:402-465` (`submit`) has no
  preempt branch; a priority-100 turn arriving during an active run takes the
  queue slot. `Admission.PREEMPT` exists at
  `brain/src/brain/turn/states.py:59` and is returned by nothing.
* **Judgment: defect.** `docs/rules/brain-core.md` section 1, "Preempt", port
  note is **verbatim**, and the plan's 6.1 list names "depth-1 queue with
  coalesce" without saying preempt was dropped. The user-visible effect is
  the one the rule exists to prevent: a real question asked while a proactive
  musing is streaming waits for the musing to finish instead of cutting it
  off. Closing it is a branch in `submit` plus the 8-attempt re-admit bound.

**2. A junk `chat.bind` vote overwrites a good binding.**
`tests/golden/test_run_state_machine.py::test_accept_binding_vote_persists_and_junk_votes_are_ignored`
(from `brain/tests/golden/test_engine.py:114-117`).

* RRRobot: `accept_binding_vote` opens with
  `if not (session_id and speaker and label): return`
  (`brain/reachyd/turn/engine.py:1543`), so
  `accept_binding_vote("reachy", "speaker_0", "")` is a no-op and the
  standing `Ryan` survives.
* This brain: `brain/src/brain/turn/engine.py:640-664` (`bind_speaker`)
  writes `speaker_bindings[speaker] = {"name": label, ...}` unconditionally
  and broadcasts a `speaker_relabel`, so an empty label **erases** the bound
  name.
* **Judgment: defect.** Contract 3.4 does not permit an empty `label`
  (`docs/contracts/body-protocol-v1.md`), so the schema stops a well-behaved
  Pi, but the engine is the authority and does not. One guard line.

**3. A sync scheduler handler that raises escapes `run_job` and wedges the
job.**
`tests/golden/test_scheduler.py::test_run_job_failure_of_a_sync_handler_records_error`
(from `brain/tests/golden/test_scheduler.py:129-132`).

* RRRobot: a failing job is recorded `error`; `run_job` returns a state and
  never raises (`brain/reachyd/scheduler/scheduler.py:210-243`).
* This brain: the rule is carried into the docstring at
  `brain/src/brain/scheduler/scheduler.py:239-240` — "It never raises for a
  job that failed: the failure is the row" — but `_run_capped` calls
  `result = handler()` at `:309`, outside any `try`. `Handler` is declared to
  allow a sync callable (`:62-64`), and `ledger.start` has already written
  `last_status='running'`, which `should_catch_up` (`:212-234`) then reads as
  killed-mid-run and refuses that job's catch-up from then on. An async
  handler is unaffected, and both shipped handlers are async, so nothing in
  the running brain hits it today.
* **Judgment: defect**, latent. Found by the port, not by RRRobot: RRRobot's
  jobs were subprocesses and had no sync-callable shape.

**4. The `SAY:` cue is stripped case-sensitively.**
`tests/golden/test_structural_silence.py::test_strip_say_prefix_is_case_insensitive`
(from `brain/tests/golden/test_wake_parse.py:104`).

* RRRobot: `_LEADING_SAY_RE = re.compile(r"(?i)^say[ \t]*:[ \t]*")`
  (`brain/reachyd/turn/engine.py:119`), so `_strip_say_prefix("say:  Hi")`
  is `"Hi"`.
* This brain: `brain/src/brain/context/emotion_tags.py:181`,
  `SAY_PREFIX_RE = re.compile(r"^[ \t\r\n]*(SAY[ \t]*:)[ \t]*")` — no
  `IGNORECASE`, so a lowercase `say:` reaches the speaker verbatim. The
  head-hold classifier *does* fold case
  (`brain/src/brain/turn/gates.py:936-948`), so the two disagree by design.
* **Judgment: behaviour change to document, with a real risk.** The
  asymmetry is deliberate and reasoned in the code — "the classifier folds
  case, the stripper does not, because a false positive eats a word" — but
  `docs/rules/brain-core.md` section 4's "Leading `SAY:` stripped on direct
  turns" row does not record it, and task 11 Part F is the recorded case of
  this cue being spoken aloud. Either add `IGNORECASE` (the model's own
  grammar is uppercase, so a false positive needs a sentence starting
  literally "say:") or add the row to the rules doc.

**5. A decline whose sentinel trails the reasoning is spoken.**
`tests/golden/test_structural_silence.py::test_a_trailing_sentinel_wake_decline_is_not_spoken`
(from `brain/tests/golden/test_wake_parse.py:52-64` and `:333-343`).

* RRRobot: `_parse_wake_output` (`brain/reachyd/turn/engine.py:350-406`)
  returns `spoken == ""` whenever `_contains_sentinel(full)` — "the sentinel
  TOKEN anywhere in the output is an explicit DECLINE and wins over the
  fail-open rescue ... so a presence/greeting wake never vocalizes the
  thought chain + token" (2026-06-18, Ryan's catch; 2026-06-29, the
  prose-wrapped shape).
* This brain: there is no wake split (`grep -rn _parse_wake_output brain/src`
  is empty), and the head-hold cannot cover it —
  `classify_head` (`brain/src/brain/turn/gates.py:998-1021`) reads the leading
  prose, returns `"no"`, and `SilenceHold.feed` releases on the first delta.
  The whole chain plus the token is spoken and persisted.
* **Judgment: behaviour change that needs a decision, and today a
  regression.** `docs/rules/brain-core.md` section 4, "Structured wakes hold
  everything", port note is "re-derive: plan 6.1 re-derives the inner voice;
  **keep the 'reasoning never reaches TTS' rule**". The wake split was
  dropped as the port note allows; the rule it was carrying has no successor.
  It costs nothing today because no wake trigger fires in Phase 2, and it is
  live the moment one does (Phase 3/4).

### Coverage gaps the port found (not carried-failing: nothing to run)

These are rules `docs/rules/brain-core.md` carries as **verbatim** whose
implementation is absent, so their RRRobot tests are dropped as *not yet
built* rather than as gone. Each is a Phase 2 gate item this task cannot
close.

1. **History compaction, and history itself.** `grep -rniE 'compact|condens'
   brain/src/brain/` is empty. `RunEngine._messages_for`
   (`brain/src/brain/turn/engine.py:1703-1726`) builds a turn's messages from
   `assembler.build(user_text, recall=...)` plus the tool loop's own
   messages: **no conversation history rides the prompt at all**. Rules
   section 11 carries "condensed head + verbatim tail", "tail 12 turns",
   "budget 6,000 chars" as verbatim, and `REWRITE-PLAN.md:496` names the
   reseed. Seven RRRobot tests (`test_compaction_labels.py` ×2,
   `test_health_ops.py` ×4, `test_speech_grounding.py` ×1) have no function
   to call. The brief lists compaction as one of the nine golden areas; it is
   the one area with no code behind it.
2. **The speaker-binding render join.** `speaker_bindings` exists
   (`docs/contracts/store.md`) and `bind_speaker`/`label_for` use it, but
   nothing joins it onto `turns` at read time and there is no `seq_floor` or
   `diar_epoch` scoping in `brain/src`. Eight RRRobot tests dropped, including
   the two that pin the hard cases (a post-boundary rebind of the same
   `speaker_N`, and a new diarizer epoch not inheriting the old name).
3. **The silent-misfire alert.** Rules section 4: "voice/web SILENT →
   warning + `alerts.notify('silent-misfire')`", port note "verbatim rule;
   alert transport changes". There is no alerts module in `brain/src`, so
   `test_ws.py::test_silent_voice_turn_fires_misfire_alert` is dropped. The
   2026-06-10 failure it guards (Ryan's direct questions being swallowed) is
   unobservable today except in the ledger.
4. **The overheard ring is captured but never surfaced.** Rules section 7:
   the ring is mirrored and surfaced in the Self block, ≤ 90 s, last 3.
   `brain/src/brain/turn/gates.py:822-824` keeps the deque and nothing renders
   it, so `test_floor_gate.py::test_self_block_overheard_line_gated_and_fresh_only`
   is dropped.

### Files written

```
tests/golden/test_run_state_machine.py    21 tests   golden/test_engine.py (+backpressure, +review_fixes2)
tests/golden/test_gates_presence.py       15 tests   golden/test_voice_presence_gate.py
tests/golden/test_gates_rest.py           27 tests   golden/test_rest_gate.py
tests/golden/test_gates_floor.py          29 tests   golden/test_floor_gate.py
tests/golden/test_structural_silence.py   15 tests   golden/test_wake_parse.py
tests/golden/test_scheduler.py            15 tests   golden/test_scheduler.py
tests/golden/test_body_frames.py          12 tests   golden/test_ws.py + golden/test_backpressure.py
tests/golden/test_store_session.py         8 tests   golden/test_session_store.py + golden/test_reset.py
tests/golden/test_turn_end.py              9 tests   cortex/tests/test_turn_detector.py
tests/golden/test_substitutions.py         4 tests   cortex/tests/test_substitutions.py
tests/golden/test_compaction.py            2 tests   golden/test_speech_grounding.py (+ the gap note)
bench/13/golden/inventory.tsv                        43 files, 402 tests, one row each
bench/13/golden/dispositions.tsv                     the same rows, with disposition and reason
bench/13/golden/counts.tsv                           per-file and total counts
bench/13/golden/pytest-golden.txt                    the run and the lint, verbatim
```

The port is fixture-and-API only. Every suite reuses the harness the existing
suites established — a real `Store` in `tmp_path`, a scripted gateway in the
model-gateway's delta vocabulary, a list sink for frames, `ManualClock` and
`FakeTime` — rather than inventing new doubles. Nothing in `brain/` was
edited, and no existing test file was touched.

### Commands and time

```
$ pgrep -a pytest                                      # empty before each run
$ uv run pytest tests/golden -rx
152 passed, 5 xfailed in 1.34s
$ make lint
All checks passed!
```

Recorded 2026-09-06T18:26Z on `gx10-1`, Python 3.12.14, pytest 9.1.1, ruff
via `make lint`. Full output: `bench/13/golden/pytest-golden.txt`. `make
test` was not run (out of scope for this part; Parts A and B share the tree).

### Not traced

* `robot/tests/motion/` (7 files, ~2,250 lines) is Phase 0's *motion* tests,
  not its golden tests, and belongs to `base/` in Phase 5. Not inventoried.
* `cortex/tests/` beyond the two files above (`test_realtime.py`,
  `test_vad.py`, `test_batch.py`, `test_streaming_tts.py`, `test_tts_text.py`,
  `test_health.py`, `test_registry.py`, `test_video.py`) is the voice
  gateway's own suite. `tests/rules/test_turn_end.py`,
  `tests/contract/test_voice_protocol_v1.py` and `tests/test_turn_marks.py`
  already cover the rules those hold, and the brief's Part C list names only
  the turn-end paths and the substitution table out of that tree, so the rest
  is out of scope for this pass. It is the obvious next port if the Phase 2
  gate wants the gateway's goldens counted too.
* RRRobot's `brain/tests/eval/` and `brain/tests/fixtures/` are empty
  (`.gitkeep` only) at `fae7481`.

## Part C fixes (rulings 1-5)

The five carried-failing tests above were taken to the planning session. Its
rulings, verbatim:

> (1) Preempt is fixed in this task; it is a 6.1 rule and a voice turn waiting
> behind a musing is user-visible. Admission at a higher priority aborts the
> lower-priority running run with reason preempted (terminal aborted, the Pi's
> late-delta filter handles the tail) and starts the new one; carry the
> RRRobot test intact. (2) and (3) fixed now, one guard each, tests carried.
> (4) Document in brain-core section 4 as a deliberate change: SAY: is matched
> case-insensitively for the head-hold and the tag strip both; make
> emotion_tags fold case too so there is one behaviour. (5) Inert until a wake
> trigger exists; record it as a rule the wake split must bring with it, xfail
> stays.

Four are fixed and their carried assertions now pass, unchanged. The fifth
keeps its `xfail(strict=True)` and its rule is now written down.

**Counts.** The golden suite goes from **152 passing / 5 xfail** to
**156 passing / 1 xfail**, over the same 157 tests in the same 11 files: no
test was added, removed or weakened there, only four dispositions changed.
`tests/rules/` gains 12 tests (7 engine, 3 scheduler, 2 emotion-tags).

### Ruling 1: preempt

**The change.** `brain/src/brain/turn/engine.py`. `submit` (`:420-496`) is now
RRRobot's shape: decide under the admission lock, abort outside it, re-admit,
bounded.

* `PREEMPT_READMIT_ATTEMPTS = 8` (`:133`), `PREEMPT_REASON = "preempt"`
  (`:139`), `USER_PRIORITY = 100` (`:143`).
* `:466-470`: a `finalized` active run is treated as a free slot, which is
  RRRobot's `engine.py:731-733` and is also what stops the preempt branch
  picking a victim `abort` would refuse eight times over.
* `:481-483`: `turn.priority > active.priority` takes the victim's run id and
  does **not** claim the slot; `:485-489` aborts it outside the lock with
  reason `preempt` and `promote=False`, then loops and re-admits.
* `:479-480`: equal or lower priority goes to `_queue_locked` (`:498-541`),
  which is the old queue-and-coalesce body moved out of `submit` verbatim --
  BUSY under 100, the depth-1 slot, the coalesce, the age-cap drop.
* `:474-477`: the winner is reported `PREEMPT` rather than `RUN_NOW` when a
  preempt got it the slot (`engine.py:788-789`).
* `:491-496`: eight lost races is `BUSY`, with a warning on the operator's log.
* `abort` (`:630-663`) and `_finalize` (`:2179-2236`) take a keyword-only
  `promote: bool = True`. Only the preempt caller passes `False`, and it must:
  `_finalize` ends in `_promote`, which takes the same non-reentrant lock, so
  aborting from inside the lock would deadlock and promoting the queue slot
  would put a turn in front of the one `submit` is still holding.

Nothing else changed. The abort is the existing one: generation bump, task
cancel, stream close, `_finalize` -- so the terminal is `aborted` through the
single chokepoint, exactly one `run_state` frame, the `runs` PENDING/ABORTED
pair, and the late deltas the Pi filters by run id are dropped by the
generation guard before they are ever broadcast. The observers need nothing:
`gateway_voice/session.py:982` branches on `state in ("aborted", "error")` and
never on the reason, `gateway_voice/driven.py:231-234` passes the state to
`on_run_end`, and `marks.py` writes the row it has. `body/server.py` and
`gateway_voice/session.py` ignore `submit`'s admission value entirely.

**One deviation from the ruling, deliberate: the reason string is `preempt`,
not `preempted`.** The ruling's prose said "reason preempted"; the brief said
to check whether the abort reasons are enumerated in the contract. They are,
as `preempt`: `docs/contracts/body-protocol-v1.md:157` ("a lower-priority
autonomous run is aborted with reason `"preempt"` first"), `:331` (the
`run_state.reason` observed-values list) and `:518` (invariant 8, "aborts it
with reason `preempt`"). `docs/rules/brain-core.md:30` carries `reason=preempt`
as **verbatim**, and RRRobot's own call is `abort(..., reason="preempt")`
(`brain/reachyd/turn/engine.py:783`). Spelling it `preempted` would have put
the engine at odds with a frozen contract and a verbatim rule for one letter,
so the contract is unchanged and **`docs/contracts/body-protocol-v1.md` was
not edited**.

**Tests.** The RRRobot carry is intact and its `xfail` is gone:
`tests/golden/test_run_state_machine.py:448`
(`test_real_user_turn_preempts_lower_priority_run`). Seven new engine tests,
`tests/rules/test_run_engine.py` section 4b:

| Test | Line | Holds |
|---|---|---|
| `test_a_voice_turn_preempts_a_running_musing_and_starts_at_once` | `:550` | the musing gets one `aborted`/`preempt` terminal; the question runs, and the queue slot is never used |
| `test_a_preempted_run_is_persisted_ABORTED` | `:573` | `runs` rows `PENDING, ABORTED`, `admission_priority` 20 against the new run's 100 |
| `test_equal_priority_still_queues_and_coalesces` | `:590` | two voice turns are both 100: QUEUED then COALESCED, nothing aborted |
| `test_a_lower_priority_turn_never_preempts_a_voice_run` | `:606` | the other direction is BUSY, and the running answer is untouched |
| `test_a_terminal_active_run_is_free_and_is_not_preempted` | `:619` | a finalized active run is a free slot: RUN_NOW, not PREEMPT and not BUSY, and no second terminal |
| `test_the_readmit_bound_gives_up_with_BUSY` | `:645` | the bound: a slot refilled after every abort gives up at 8 |
| `test_a_run_held_for_first_audio_can_be_preempted` | `:680` | `first_clause_hold`: a run parked between request 1 and its continuation is preempted, request 2 is never opened, and the hold's `decode_pacing` row is written with its release reason -- the hold releases on abort rather than wedging |

**Not verified live.** The engine loads at the next `brain.service` restart
(Part B owns this task's one restart; this code was not restarted). The
one-command check for the orchestrator, on a probe session so nothing reaches
the robot: submit two turns back to back where the second out-ranks the first
and read the frames back --

```
curl -sN -X POST localhost:8080/web/chat -H 'content-type: application/json' \
  -d '{"session_id":"probe","text":"think out loud for a while","trigger":"proactive"}' &
sleep 0.3
curl -s -X POST localhost:8080/web/chat -H 'content-type: application/json' \
  -d '{"session_id":"probe","text":"hey reachy a real question","trigger":"voice"}'
sqlite3 /var/lib/hexapod/hexapod.db \
  "select run_id, state, admission_priority from runs where session_id='probe' order by id"
```

Expected: the priority-20 run's last row is `ABORTED` and the priority-100
run's rows follow it, rather than the 100 waiting for the 20 to finish. (The
exact console/web endpoint is Part A's; the check is "two turns, second one
higher priority, first one ends ABORTED".)

### Ruling 2: the `chat.bind` guard

**The change.** `brain/src/brain/turn/engine.py:745-752`. `bind_speaker` opens
with `if not (session_id and speaker and label):` -- a debug line, no store
write, no `speaker_relabel` broadcast, return `None` (the return type is now
`dict | None`). It is RRRobot's own guard, `engine.py:1543`. Contract 3.4
already forbids an empty `label` and `body/server.py:298-300` already drops
such a frame, but the engine is the authority and an empty label there
**erased** a standing binding and broadcast the erasure. Debug rather than
warning: a diarizer voting for nothing is noise, not an incident.

**Tests.** `tests/golden/test_run_state_machine.py:179`
(`test_accept_binding_vote_persists_and_junk_votes_are_ignored`), carried
intact, `xfail` removed.

### Ruling 3: the sync scheduler handler

**The change.** `brain/src/brain/scheduler/scheduler.py:320-325`. `_run_capped`
wraps the `handler()` call in `try/except Exception`, returning
`(ERROR, f"{type(error).__name__}: {error}", None)` -- byte for byte the shape
the async branch already returned from `work.exception()`. `Exception`, not
`BaseException`: an outside cancel stays `run_job`'s to handle.

Before, a sync handler raised during the call, before there was a future to
collect from, so it escaped `run_job` (against its own docstring, `:239-240`,
"It never raises for a job that failed: the failure is the row"),
`ledger.end` never ran, and the row `ledger.start` had written stayed
`running` -- which `should_catch_up` (`:212-234`) reads as killed-mid-run and
refuses that job's catch-up from then on. Latent: both shipped handlers are
async.

**Tests.** `tests/golden/test_scheduler.py:289`
(`test_run_job_failure_of_a_sync_handler_records_error`), carried intact,
`xfail` removed. Two new, `tests/rules/test_scheduler.py`:
`test_a_handler_that_raises_is_the_row_whichever_shape_it_is` (`:467`,
parametrised sync/async: same status, same detail, same ledger event, the
one-instance latch released) and
`test_a_sync_handler_that_raises_does_not_wedge_the_catch_up` (`:492`: the row
reads `error` and not `running`, `should_catch_up` says
`killed mid-run (error)` rather than misreading an orphan, and the next day's
successful fire is read normally on top of it).

### Ruling 4: `SAY:` folds case

**The change.** `brain/src/brain/context/emotion_tags.py:199`. `SAY_PREFIX_RE`
gains `re.IGNORECASE`; it stays anchored at the head, which is what keeps
"I'll say: nothing" intact. RRRobot had one behaviour and it was
case-insensitive (`(?i)^say[ \t]*:[ \t]*`,
`brain/reachyd/turn/engine.py:119`); this brain had two, and the head-hold
classifier's comment at `brain/src/brain/turn/gates.py:936-948` argued for the
asymmetry. That comment is now the record of the change instead (`:937-944`).

**The sibling cues, asked for explicitly.** `SAY:` is the only head-anchored
cue this file strips. The file's other case rule is `_STRIP_RE`'s and it is
unchanged: the bare-cue branch (`[thinking]`, `BARE_CUE_WORDS`) already folded
case with a scoped `(?i:...)`, and the `[LOOK:x]`/`[EMOTION:x]`/`[DANCE:x]`/
`[FACE_TRACKING:x]`/`[STOP]` **action** grammar stays case-sensitive as
carried, because those are executed by the body rather than spoken and
`[stop]` was never an action.

**The rule.** `docs/rules/brain-core.md` section 4 gains
"Hexapod decisions on this section (task 13 Part C, 2026-09-06)" (`:101`),
whose first entry records this as a deliberate change, dated, with the ruling
quoted and the reason the asymmetry was a bug: a lowercase `say:` was held by
the classifier as a possible decline and then handed to TTS verbatim, which is
the task 11 Part F failure in a second form.

**Tests.** `tests/golden/test_structural_silence.py:180`
(`test_strip_say_prefix_is_case_insensitive`), carried intact, `xfail`
removed. Two new in `tests/rules/test_emotion_tags.py`:
`test_the_say_prefix_is_stripped_whatever_its_case` (`:115`) and
`test_the_say_prefix_and_the_head_hold_agree_on_case` (`:131`), which asserts
the pair together so they cannot drift apart again.

### Ruling 5: the rule the wake split must bring

**No code change; the `xfail(strict=True)` stays.** The second entry of
`docs/rules/brain-core.md` section 4's "Hexapod decisions on this section"
(`:101`) records the rule the dropped wake split was carrying, in the form the
successor has to bring with it:

> a sentinel token anywhere in a wake's output is a decline, and it wins over
> the fail-open rescue

with RRRobot's source (`_parse_wake_output`,
`brain/reachyd/turn/engine.py:350-406`), its two dates (2026-06-18, Ryan's
catch; 2026-06-29, the prose-wrapped shape), why the head-hold cannot cover it
(`classify_head` reads the leading prose, answers `"no"`, and the hold releases
on the first delta), and the ruling quoted. The assertion is kept executable
rather than deleted:
`tests/golden/test_structural_silence.py:286`
(`test_a_trailing_sentinel_wake_decline_is_not_spoken`), whose `reason` string
now names that rule and that ruling, so the day a wake trigger exists the
strict xfail turns into a failure that points at the paragraph it has to
satisfy.

### Files changed, and the runs

```
brain/src/brain/turn/engine.py          preempt in submit; abort/_finalize promote flag;
                                        _queue_locked extracted; bind_speaker guard
brain/src/brain/scheduler/scheduler.py  _run_capped catches a sync handler's raise
brain/src/brain/context/emotion_tags.py SAY_PREFIX_RE folds case
brain/src/brain/turn/gates.py           comment only: the asymmetry it recorded is gone
docs/rules/brain-core.md                s1 Preempt port note; s4 "Hexapod decisions"
tests/golden/test_run_state_machine.py  two xfail marks removed, header note
tests/golden/test_scheduler.py          one xfail mark removed, header note
tests/golden/test_structural_silence.py one xfail mark removed, header note; (5)'s
                                        reason string points at the rule
tests/rules/test_run_engine.py          +7 (section 4b, preempt)
tests/rules/test_scheduler.py           +3 (a handler that raises, either shape)
tests/rules/test_emotion_tags.py        +2 (the SAY: case pair)
```

`docs/contracts/body-protocol-v1.md` was **not** changed: `preempt` is already
its enumerated reason (`:157`, `:331`, `:518`).

```
$ pgrep -a pytest                                      # empty before each run
$ uv run pytest tests/golden
156 passed, 1 xfailed in 1.27s                         # was 152 passed, 5 xfailed
$ uv run pytest tests/golden tests/rules/test_run_engine.py \
      tests/rules/test_scheduler.py tests/rules/test_gates.py \
      tests/rules/test_emotion_tags.py tests/rules/test_decode_pacing.py \
      tests/rules/test_tool_loop.py
535 passed, 1 xfailed in 3.31s
$ uv run ruff check brain/src/brain/turn brain/src/brain/scheduler \
      brain/src/brain/context tests/golden tests/rules docs
All checks passed!
```

Per file after the fixes: `tests/golden` 157 tests in 11 files (156 pass, 1
xfail); `tests/rules/test_run_engine.py` 45, `test_scheduler.py` 42,
`test_emotion_tags.py` 15, `test_gates.py` 158, `test_decode_pacing.py` 67,
`test_tool_loop.py` 52.

Recorded 2026-09-06 on `gx10-1`, Python 3.12.14, pytest 9.1.1. `make test` was
not run (out of scope; Parts B and C share the tree). `brain.service` was not
restarted by this part: the preempt branch is live at the next restart, and
the live check is the two-turn one under ruling 1 above.

## Part D: the Phase 2 gate

*Not started.*

## Part E: the session history in the stable prefix

Not in the brief as written. The planning session ruled it in on 2026-09-06:
"history compaction is not a gap to record, it is Phase 2 scope the brain
cannot pass the gate without, since the prompt carries no conversation history
at all." Part C found it first — `tests/golden/test_compaction.py:12-18`:
"**There is no history compaction in this brain.** `grep -rniE
'compact|condens' brain/src/brain/` returns nothing, and
`RunEngine._messages_for` builds a turn's messages from
`assembler.build(user_text, recall=...)` plus the tool loop's own messages —
there is no conversation history in the request at all." Confirmed by reading
it: `brain/src/brain/turn/engine.py`, `_messages_for`, one `system` message from the
assembler, one `user` message, then `run.tool_messages`. Nothing else. A robot
that cannot answer "what did I just ask you" does not pass a Phase 2 gate.

### E.1 What was built

| file | what |
|---|---|
| `brain/src/brain/context/history.py` (new, 613 lines) | the region: `SessionHistory` (`:266`), `HistorySource` (`:550`), `HistoryTurn` (`:230`), `HistoryReseed` (`:245`), and the rule in the module docstring |
| `brain/src/brain/context/assembly.py` | `ContextAssembler` gains `history=`, `history_max_blocks=`, `history_robot_label=`, `history_turn_chars=`, `on_history_reseed=` (`:231`); `session_history` (`:378`), `refresh_history` (`:388`), `seal_history` (`:400`), `history_health` (`:432`), `_signal_reseed` (`:535`); `build(..., session_id=)` (`:453`); `AssembledContext` gains `history_tokens` / `history_turns` / `history_blocks` (`:208`) |
| `brain/src/brain/context/align.py` | one additive parameter: `PrefixAligner.align(prefix, *, minimum=0)` (`:271`). Default 0 is the behaviour every earlier caller had, asserted in `tests/rules/test_history.py` |
| `brain/src/brain/app.py` | `HISTORY_RESEAL_MIN_S` (`:122`); four `Config` fields (`:302-313`) and their `from_env` reads (`:400-407`); the assembler is built with a `HistorySource` (`:635-638`); `_on_history_reseed` (`:1308`), `reseal_history` (`:1346`), `_record_history_reseed` (`:1400`); the warm turn carries the session (`:942`); `/health.history` and `/health.history_reseed` (`:1532`) |
| `deploy/brain.env.example` | a "THE HISTORY" section: `BRAIN_HISTORY`, `BRAIN_HISTORY_MAX_BLOCKS`, `BRAIN_HISTORY_RESEAL_MIN_S`, `BRAIN_HISTORY_ROBOT_LABEL` |
| `tests/rules/test_history.py` (new) | 27 tests |
| `tests/rules/test_context.py` | one test added: the third boundary does not move the first two |
| `bench/13/history/measure.py`, `count_check.py` | the ten-turn measurement (not run) and the counter-accuracy check (run; E.6) |

`docs/contracts/store.md` is **unchanged**, deliberately. The region is
derived from `turns` and `state.day_boundary` on every turn and holds no state
of its own, so a restart rebuilds the identical text from the same rows and
there is no history checkpoint for the contract to describe. The `ledger` row
per reseed uses `source='gateway'`, which is the source
`RunEngine._record_stripped_cues` already uses for "this side of the process"
(`engine.py`, "WHERE THIS GOES, and why not on the `runs` row"); adding a
`context` value to `ledger.source`'s CHECK would have cost a migration for one
event kind.

### E.2 Where it sits, and the block arithmetic

Today, measured (`docs/results/12-brain-slice-3.md`, "Closing additions",
`bench/12/realign/00-aligned-totals.txt`), with the four core families' 1,573
tokens of tool definitions prepended by the chat template:

```
[ tools text | AGENTS SOUL TOOLS IDENTITY USER | filler ]   9 blocks   14,112
[ daily prelude                                | filler ]   1 block    15,680
```

Part E adds a third boundary on top of the second:

```
[ ## Conversation so far
  <intro>
  ryan: what did I just ask you
  reachy: you asked about the kitchen light
  ...                                          | filler ]   k blocks   15,680 + k×1,568
--- system_context ---                                       (charged to the tail)
---- system message ends; everything below is volatile ----
## Now / ## Room model (live) / ## Self (live) / recall / user   ≤ 500 tokens
```

The prelude's boundary at 15,680 does not move when the history grows, and the
bootstrap boundary at 14,112 does not move when the prelude is rebuilt at
04:00 — three boundaries, each protecting everything below it.
`tests/rules/test_context.py::test_a_third_boundary_carries_the_history_and_the_first_two_do_not_move`
asserts exactly that.

**The tail budget is untouched.** The history is prefix, not tail: `fit_tail`
still cuts `Now`, `Room model`, `Self`, recall, `system_context` and the user's
words to `TAIL_BUDGET_TOKENS` = 500, and
`test_history.py::test_the_tail_stays_under_its_budget_with_a_full_history`
asserts it with a full region and an oversized user turn. The prompt at the
default ceiling is 15,680 + 12,544 + 500 = **28,724 tokens**, against Tier A's
`max_model_len` of 65,536 (`docs/results/11-addendum.md:46`).

### E.3 Why `cached_tokens` steps by exactly one block

A prefix cache is a *prefix* cache: the engine hashes the prompt in whole
blocks from token 0 and reuses the leading run of blocks whose token content
is identical to something it has already served. Task 01 measured that
granularity on this box and it is what REWRITE-PLAN 6.1's "reseed when the
appended history crosses one 1,600-token attention block (task 01's cache
granularity)" refers to:

> **The attention block size is 1,600 tokens, which changes what can cache.**
> … Prefix caching therefore works at ~1,600-token granularity, not the usual
> 16. … With MTP on, the rule is `cached = (floor(prompt/1600) - 1) * 1600` —
> the last complete block is never reused because the drafter needs it live.
> Without MTP (step 2) the 16,048-token prompt cached the full `10 x 1568 =
> 15,680`.
> — `docs/results/01-gx10-baseline-and-tier-a.md`, Part D, step 2/4

The constant in that sentence is 1,600; the running engine's is **1,568**
(`docs/results/11-brain-slice-2.md` D.2, `vllm:cache_config_info`'s
`block_size` label), and the brain asks the engine rather than compiling it in
(`align.resolve_block_size`). The deployed configuration is the no-MTP one, so
the last complete block *is* reused: task 11 Part F measured `prompt_tokens
15852 cached_tokens 15680`, the whole stable prefix.

The history text only ever grows at its end, so turn N+1's prompt agrees with
turn N's up to the point turn N's transcript stopped:

```
cached_tokens = 1,568 × floor( (15,680 + header + history as of turn N) / 1,568 )
```

It **holds** while the appended text stays inside one block and **steps up by
exactly 1,568** on the turn after it crosses one. That is what
`bench/13/history/measure.py` records and it is the whole of the proof. It is
also the reason the filler goes *after* the transcript and never in front of
it, and the reason nothing in the region is ever re-condensed (E.5).

**Being honest about what the reseed does and does not do.** The step-up above
falls out of append-only growth alone; the reseed is not what causes it. What
the reseed is for, in order of weight:

1. it re-measures the region against Tier A's `/tokenize` — the same counter
   the startup alignment and the 04:00 rebuild use — and re-bases the cheap
   word count this module runs on between reseeds (`scale`, E.6);
2. it enforces the ceiling, which is the only place the oldest turns are
   dropped and the only event that invalidates history blocks already cached —
   which is why it is also the event that re-warms;
3. it keeps the stable prefix ending on a block boundary, so the tail starts on
   one;
4. it pays for the block the transcript has just completed with a synthetic
   turn, so the first person to speak after a crossing does not.

### E.4 The reseed rule

The region is padded to a whole number of blocks the way the prelude is, and
the padding is then **spent down** rather than recomputed: an appended turn
takes its words out of the filler, so the region's size does not move, the
prefix keeps ending on a boundary on every turn, and every byte below the
growth point is untouched (`SessionHistory.filler_words`, `history.py:402`;
`test_appending_spends_the_padding_and_does_not_move_the_seal`).

When the filler falls to `RESEAL_HEADROOM_TOKENS` = 96 tokens' worth of words
(`history.py:201`, `needs_reseal` at `:416`) the region is **re-sealed one
block higher**:

* `ContextAssembler.build` calls the `on_history_reseed` hook and **serves the
  turn in hand with the seal it already had** (`assembly.py:535`). Re-padding
  underneath a paced turn's bursts would hand `continue_final_message` a prompt
  the engine never saw, and re-padding between a tool call and its result would
  do the same to the tool loop.
* `Brain._on_history_reseed` (`app.py:1308`) schedules `reseal_history` on the
  loop, with the three guards `_on_tools_changed` has: off/unaligned/stopped,
  one pending reseal at a time, and `BRAIN_HISTORY_RESEAL_MIN_S` (default 30 s)
  as the floor between two. A tenth of the tools realign's 300 s, because this
  one is driven by the conversation and not by a probe.
* `Brain.reseal_history` (`app.py:1346`) builds the counter with
  `prefix_token_counter()` (tools on the count), runs the alignment **off the
  event loop** with `asyncio.to_thread` (up to ten synchronous POSTs), writes
  the `ledger` row, and re-warms with `warm_prefix()`.
* The warm turn now carries the session's history (`app.py:942`), or it would
  warm a prefix one region short of the one every real turn sends — the exact
  mistake task 12 Part E found with the `tools` field (`cached 0`, TTFT
  7,366 ms).
* `PrefixAligner.align(minimum=)` is why the reseal goes a whole block up
  rather than to "the next multiple": the region reseals when it is a few dozen
  tokens short of a boundary, so the next multiple would be a seal with no
  padding that re-sealed again on the following turn.

A failed reseal is not a failed brain: the region keeps the seal it has, which
costs a stable prefix that ends mid-block, and the error rides
`/health.history_reseed`.

### E.5 The ceiling rule, and why nothing is summarised

`BRAIN_HISTORY_MAX_BLOCKS`, default **8** (12,544 tokens ≈ eighty exchanges).
When a reseal would pass it, `SessionHistory.drop_to_ceiling`
(`history.py:459`) drops the **oldest whole block** of turns — leading entries
until the transcript fits in `(max_blocks - 1)` blocks — and the region is
re-sealed at the ceiling and re-warmed. That is the only event in the design
that changes bytes already cached, so the whole region is re-prefilled once;
the re-warm is what pays for it, not the next person's turn. At the default it
happens once every ~eighty exchanges, and the 04:00 boundary empties the region
anyway.

**Summarisation is not in scope, and the rules do not ask for it.**
`docs/rules/brain-core.md` section 11: "condensed head (one line per older
turn, oldest dropped first) + verbatim tail; **deterministic, no model call**",
with the reason carried verbatim — "compaction shapes what RIDES A PROMPT,
never what is remembered". Every turn stays in `turns` whatever this block
drops.

What of RRRobot's compaction (`brain/reachyd/turn/compaction.py` at `fae7481`,
read-only) is carried, and what is not:

| RRRobot | here | why |
|---|---|---|
| one line per turn, oldest dropped first, no model call | carried | rules section 11, "deterministic squeeze only (clip + drop-oldest)" |
| `_who`: bound label / speaker / `user`, and `reachy` for the reply | carried (`history.py:364`); `BRAIN_HISTORY_ROBOT_LABEL` because this repo's persona files are placeholders | rules section 8, "Speaker labels" |
| no timestamps on replay lines | carried | RRRobot's replay lines carried none, and a clock in the stable prefix is a per-turn token cost for nothing |
| `[stayed silent]`, never the draft (`compaction.py:43-52`) | carried (`history.py:179`, `:364`) | "replaying that draft lets the resident misread its own unspoken prose as something it said — the confabulation seed". RRRobot persisted the whole draft and filtered it on four read paths; this brain persists `""` (`engine._terminal_for`), so an empty assistant row *is* the silence |
| `TAIL_TURN_CHARS` 1,200 (`compaction.py:20`, port note "re-derive") | carried as `HISTORY_TURN_CHARS` (`history.py:175`) | the bound on one enormous turn, and the bound on how fast the region can grow |
| `_HEAD_MARK` + `_digest_lines`: a **condensed head**, recomputed every turn | **dropped** | a head that is re-condensed as the tail moves rewrites the *first* bytes of the region on every turn, invalidating every history block below it. It is the exact opposite of append-only. The decision that supersedes it is REWRITE-PLAN 6.1's own re-derivation: "append-only with periodic reseed … The cadence is designed here, not carried" |
| `compact_history` tail 12 turns / 6,000 chars; `compact_transcript` 14 / 4,000 | **dropped** | rules doc discrepancy D1 already records that those numbers are not a reseed trigger anywhere. The trigger here is the block boundary REWRITE-PLAN 6.1 names |
| verbatim multi-line tail turns | **re-derived**: one whitespace-collapsed line per turn (`history.py:212`) | the text is replayed inside a *system* message, so recall's anti-injection rule ("collapse newlines") applies with more force; and a one-line-per-turn region is one whose size can be kept in words instead of re-counted |

### E.6 The counter, and what it costs in accuracy

One `/tokenize` call per turn is one HTTP round trip on the voice path, which
is not affordable. **The choice: word bookkeeping between reseals, an exact
`/tokenize` seal at each reseal.** `align_filler` is sized under
`blocks.approx_tokens` (words / 0.75, bench/03's convention), so a line that
adds *k* words takes exactly *k* words out of the padding and the region's
approximate size does not move — the bookkeeping is a single integer
(`SessionHistory.lines_words`) and no tokenizer is asked anything on the turn
path. `test_the_running_count_is_word_bookkeeping_rebased_at_every_seal`
asserts that a turn makes zero counter calls.

Measured against Tier A's own `/tokenize`, ten sample turns of the shape
`measure.py` sends (`bench/13/history/count_check.py`, output in
`bench/13/history/01-counter-accuracy.txt`, 2026-09-06T18:47:56Z, model
`tier-a` = `unsloth/Qwen3.8-27B-NVFP4`, messages form, no tools):

| n | words added | approx Δ | `/tokenize` Δ | error | cum approx | cum real | cum error |
|---|---|---|---|---|---|---|---|
| 1 | 45 | 60 | 58 | +2 | 99 | 99 | +0 |
| 2 | 66 | 88 | 85 | +3 | 187 | 184 | +3 |
| 3 | 23 | 30 | 35 | −5 | 217 | 219 | −2 |
| 4 | 58 | 78 | 73 | +5 | 295 | 292 | +3 |
| 5 | 64 | 85 | 79 | +6 | 380 | 371 | +9 |
| 6 | 20 | 27 | 28 | −1 | 407 | 399 | +8 |
| 7 | 19 | 25 | 27 | −2 | 432 | 426 | +6 |
| 8 | 68 | 91 | 80 | +11 | 523 | 506 | +17 |
| 9 | 69 | 92 | 88 | +4 | 615 | 594 | +21 |
| 10 | 33 | 44 | 42 | +2 | 659 | 636 | +23 |

**Ten turns: 659 approximated against 636 real, +23 tokens, +3.6 %. Worst
single turn: 11 tokens. Ratio (`/tokenize` over approx): 0.9651.** That ratio
is what `SessionHistory.seal` stores as `scale` and what `/health.history.tokens`
is reported through. The bias is the right sign: the counter *over*-estimates,
so the region reseals slightly early rather than overflowing its seal.

What the error costs: over one whole 1,568-token block the drift is about
57 tokens, so the reseal fires a fraction of a turn earlier than it strictly
needs to — well inside the 96-token headroom. The seal itself is exact, so the
error is re-based at every reseed and never accumulates. Only the header, the
intro and the turn lines are counted this way; the filler is exact by
construction.

### E.7 The session boundary

The region is per `turns.session_id` and scoped to
`state.day_boundary.boundary_seq` — `Store.day_boundary`: "The boundary key is
the highest turn id at the moment of the boundary, not a timestamp … so history
queries scope with `id > boundary_seq`", which is rules section 9's "Boundary,
not delete" carried without a second mechanism. `HistorySource.refresh`
(`history.py:587`) reads the boundary on every turn and empties the region when
it moves; the new day's first exchange seals a fresh one, and every turn stays
in `turns` (`test_the_0400_boundary_empties_the_region_without_deleting_a_turn`).

Note that the engine's session id is the *connection's* (`reachy` for the Pi,
`history-probe` for the measurement), not the store's rolling `state.session_id`
— which is exactly why the boundary, not the id, is what resets the region.
Regions are per session, so a probe session's transcript is never in the
robot's prompt and vice versa.

### E.8 The integration point: one line in `engine.py`

`ContextAssembler.build` had no session id and `RunEngine._messages_for`
passed none. `engine.py` is owned by another change in this task, so the code
here is written to work with a keyword the engine will pass, and the edit it
needs is **one line**, at `brain/src/brain/turn/engine.py`, `_messages_for` (line 1813 at the time of writing; the file is being edited in parallel, so match on the call, not the number):

```python
             built = self.assembler.build(
                 run.turn.text,
                 recall=run.recall_block,
                 speaker=run.turn.speaker,
+                session_id=run.session_id,
                 system_context=directive,
             )
```

Nothing else. No store handle, no run id, no ordering change: the assembler
opens the store it already has (`LiveBlockSource` was the precedent) and works
out the rest.

Two properties make that sufficient:

* **the current turn is excluded without being named.** The user row is
  persisted before the stream ("persist the user turn BEFORE acking", rules
  section 5), so it is already in `turns` when `build` runs. A run's rows are
  held pending until its assistant row lands, so a turn joins the region only
  once the run is terminal — rules section 5's "History snapshot precedes
  persist … so it is appended exactly once", reached from the other side. A run
  that never writes an assistant row (the superseded-merge abort, D10) is
  flushed as it stands when a later run appears, so one missing reply cannot
  wedge the region.
* **the turn is assembled the same way every time inside itself.**
  `_messages_for` is called once per streaming path and again for every tool
  iteration; between those calls no row for this session changes, so the region
  is identical and `continue_final_message`'s requirement — burst k+1 is burst
  k's prompt plus its tokens — holds.
  `test_the_tool_loop_and_the_continuation_see_the_same_history` asserts four
  rebuilds inside one turn produce one prompt.

Until that line lands the assembler is inert on the turn path: `build` with no
`session_id` returns the prefix task 12 sealed, byte for byte
(`test_no_session_id_is_the_prompt_this_brain_sent_before`). The path is
exercised end to end through a stand-in for the engine's call in
`test_the_engine_reaches_the_history_with_the_session_id_it_already_has`.

### E.9 `/health.history`

```json
"history": {"enabled": true, "session": "reachy", "turns": 12, "tokens": 1043,
            "blocks": 1, "sealed_at": 1788632611.4, "reseeds": 1, "dropped": 0,
            "filler_words": 402, "max_blocks": 8, "boundary_seq": 118,
            "scale": 0.9651, "pending": 1, "sessions": 2,
            "others": [{"session": "history-probe", ...}]},
"history_reseed": {"ran": true, "ok": true, "session": "reachy",
                   "align_ms": 1180, "reseed": {...}, "warm": {...}}
```

`enabled: false` is `BRAIN_HISTORY=0` and means the prompt carries no history
at all. The six the ruling asks for — session, turns, tokens, blocks,
sealed_at, reseeds — are asserted in
`test_history_health_is_the_six_fields_the_brief_asks_for`.

### E.10 Tests

```
$ uv run pytest tests/rules/test_context.py tests/rules/test_history.py \
      tests/test_prefix_warm.py tests/rules/test_turn_integration.py -q
103 passed
```

`tests/rules/test_history.py`, **27 tests**, against the same deterministic
word-budget stub `test_context.py` uses and against `BLOCK_TOKENS`, never a
literal:

* what goes in the block (7): a turn joins only once its run is terminal and
  the live turn is in the tail exactly once; the block sits between the prelude
  and the tail; role labels; `[stayed silent]`; a run with no reply does not
  wedge the region; one collapsed, clipped line per turn; no `session_id` is the
  old prompt; per-session regions.
* the arithmetic (5): the region seals on a whole block and the prefix still
  does; appending spends the padding and does not move the seal, and the two
  prompts agree up to the growth point; a region that outgrows its padding
  reseals a block higher; the hook fires once and only once; a hook that raises
  costs no turn.
* the ceiling (2): the oldest whole block goes, newest kept, nothing condensed;
  the knob and its default of 8.
* the boundary (1): 04:00 empties the region and deletes no turn.
* the counter (1): zero tokenizer calls on the turn path, one at the seal.
* `/health` (1): the six fields.
* the aligner's `minimum=` (1).
* through the engine (3): the stand-in call, four rebuilds inside one turn,
  the tail budget with a full region.
* the store never costs a turn (1), and `SessionHistory` sealed by hand (1).
* the process's half (3): `Brain.reseal_history` reseals, re-warms with the
  region on the warm turn, and writes exactly one `ledger` row; a reseal with
  nothing to do costs no warm; `BRAIN_HISTORY=0`.

`tests/rules/test_context.py` gains one:
`test_a_third_boundary_carries_the_history_and_the_first_two_do_not_move`
(50 tests in that file now).

`make lint` fails on one pre-existing finding **outside this change** —
`tests/contract/test_console_spa.py:91`, `B905 zip() without an explicit
strict=`, which belongs to Part B. `uv run ruff check brain/src/brain/context/
brain/src/brain/app.py tests/rules/test_history.py tests/rules/test_context.py
bench/13/history/` passes.

### E.11 The measurement, and how to run it

**Not run.** `bench/13/history/measure.py`:

```
uv run python bench/13/history/measure.py | tee bench/13/history/00-ten-turns.txt
```

Ten turns over one websocket to `/robot?session=history-probe` — **not** the
robot's session, exactly as `bench/11/partF/one_turn.py` does it, so the Pi
(registered on `reachy`) sees no frame and nothing is spoken. The store is
opened read-only for the `runs` rows; `/health` is a GET; nothing is written.

Six of the ten turns cannot be answered without an earlier one:

| n | turn | needs |
|---|---|---|
| 1 | "My name is Ryan, and I am going to ask you ten things in a row…" | — (introduces the name) |
| 2 | "What is the difference between a hexapod's tripod gait and its wave gait?" | — |
| 3 | **"What did I just ask you?"** | turn 2 |
| 4 | **"Now tell me about the ripple gait, and say how it differs from the one you just described."** | turn 2 |
| 5 | "I have three questions about the kitchen: is the light on, is the kettle hot, and is the window open?" | — |
| 6 | **"And the second one?"** | turn 5 |
| 7 | **"What is my name?"** | turn 1, eleven history lines earlier |
| 8 | "Describe, in three sentences, what you would do if your camera went blind…" | — |
| 9 | **"Summarise everything I have asked you so far, one short line each."** | all |
| 10 | **"Which of my questions have you not actually been able to answer, and why?"** | all |

Per turn it records `prompt_tokens`, `cached_tokens`, `uncached`, `ttft_ms`
from the `runs` row and `turns` / `tokens` / `blocks` / `reseeds` / `dropped`
from `/health.history`, prints the reply, and finishes with the table and the
step-up check: **every non-zero Δ in `cached_tokens` must be a whole multiple
of the engine's block** (read from `/health.prefix_block`, 1,568 here). It
exits 1 if any is not.

Expected, and **unverified**: the region grows about 150–250 tokens an
exchange, so ten turns is 1,500–2,500 tokens — one crossing of 1,568, therefore
**one step of 1,568 in `cached_tokens`**, most likely between turns 7 and 10,
with `blocks` going 1 → 2 and `reseeds` 1 → 2 around it and `cached_tokens`
flat either side. If ten turns do not cross, the script says so in as many
words and `--turns 20` extends the run with the same follow-ups; that is a
short conversation, not a failed rule.

The transcript is the other half of the deliverable: turns 3, 6 and 7 answered
correctly is the proof the history reaches the model, and before this slice
every one of them would have been answered blind.

### E.12 Not verified

Everything in E.2's *new* row and E.3's formula is arithmetic and design, not
measurement. Specifically, none of the following has been observed on this box:

1. **`cached_tokens` stepping by 1,568 as the history grows.** E.11's
   measurement. The 14,112 / 15,680 numbers it builds on are measured
   (results 11 Part F, results 12's closing additions); the third boundary is
   not.
2. **A live reseal.** `Brain.reseal_history` has never run against Tier A. The
   alignment it performs is the same `PrefixAligner` the startup alignment
   uses, with the same counter, and the `minimum=` parameter is covered by
   tests, but the wall-clock cost of a `/tokenize` alignment over a
   28,000-token prefix (ten POSTs at that size) is unmeasured. If it proves
   slow, it is off the event loop already and the throttle is a knob.
3. **The ceiling firing.** `drop_to_ceiling` is tested with `max_blocks=2`; at
   the default of 8 it needs eighty exchanges in one service day, which this
   box has never had.
4. **The 04:00 reset with a real boundary job.** Tested against
   `Store.day_boundary` directly, not against the scheduler's 04:00 job.
5. **TTFT with a full history.** The prompt grows by up to 12,544 cached tokens
   at the ceiling. Cached tokens are cheap (task 03: ~1 ms per *uncached*
   token), but the per-turn uncached count is unchanged by this slice and the
   desk TTFT of Part D should be re-measured with a non-empty history before
   the gate is called.
6. **The counter's accuracy on real replies.** E.6's ten turns use stand-in
   replies of the right shape, not recorded ones; the real ten land in
   `00-ten-turns.txt` when E.11 runs.
7. **Whether the model uses the block well.** That it is in the prompt is
   testable here; that the robot answers "and the second one?" correctly is
   E.11's transcript and nothing in this section proves it.

## Acceptance

*To be filled in when Parts B, C and D land.*
