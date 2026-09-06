# Task 13 results: the minimal console, and the golden tests

Brief: `docs/tasks/13-console-and-golden-tests.md`.
Raw output, scripts and logs: `bench/13/`.

## Final state (after E.14's fix pass, 2026-09-06T20:05Z)

| | |
|---|---|
| HEAD | `34f5a8b` "Task 13: fixes after the closing pass (D-E1..E5), rerun of the history turns" — Parts A, B, C, the five rulings, Part E and E.14's five fixes all committed, working tree clean. The Part E commit E.13 names as `2a08a7c` was re-created by a rebase as **`723afa2`** (E.14's opening note); no file under `brain/` moved with it |
| `brain.service` | **MainPID 1078906, started 2026-09-06T19:55:29Z**, `NRestarts=0`, active/running. E.14's one restart, and the last of the task's; no tier, TTS or STT unit was restarted in this task at all (`tier-a-vllm`, `tier-b-vllm`, `tts-qwen3-vc`, `stt-nemo-speech` all still on their pre-task starts) |
| store | `~/.local/share/hexapod/hexapod.db`, **schema version 6**, no migration at this start (0006 landed at Part B's restart) |
| knobs | `BRAIN_DECODE_PACING=first_clause_hold` (request 1 40 tokens, abort on, hold 4.0 s max, release `event`), gates `presence/rest/floor = shadow`, silence hold on, `BRAIN_HISTORY*` all unset so the Part E defaults are live: history on, `max_blocks` 8, reseal floor 30 s |
| prefix | base **15,680** tokens (13,981 + 1,699 padding, 10 blocks of 1,568, block size read from the engine's metrics, 7 tool specs counted). **With history**: `reachy` sealed at **26,656** (7 of its 8 region blocks, 298 turns) at 19:55:30Z; `history-probe` at **21,952** (4 blocks) after the twenty-turn rerun's reseal at 20:01:06Z |
| console | `http://10.0.0.42:18792/console/` (also `http://127.0.0.1:18792/console/`); the bearer token is `CONSOLE_TOKEN` in `~/.config/hexapod/brain.env`, mode 600, never printed in this file or in `bench/13/` |
| tests | **1,385 passed / 1 xfail** at HEAD, `ruff check .` clean, after E.14's sixteen new tests (Acceptance item 5, re-run). The last full run written to a file is `bench/13/00-lint-test-full.txt`, 18:54:48Z, **1,369 passed / 1 xfail**; the 1,385 count is recorded in `34f5a8b`'s commit message and in Acceptance item 5, not in a `bench/13/` file |

Each part names the process it was measured on. Parts A, B and C ran against
earlier processes of this service day; the closing live pass (E.13, and Part D
with it) ran against MainPID 1029455 from 18:57:11Z; E.14's fixes, the reruns
of the ten- and twenty-turn measurements and D.7 ran against the process in the
table above.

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
disk, and nothing in the document's URL. The gate is an in-page panel with a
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
| on the wire from `/console/` | **50,583** at the 18:43:53Z timing run — 72 bytes before the committed bundle above; see below |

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
| 29 other files | 199 | 0 | 0 | 0 | 199 | — |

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

`REWRITE-PLAN.md` section 7, Phase 2, states the gate in one sentence:

> Gate: golden tests pass; the rules tests in `docs/rules/` pass; the contract
> tests pass on both sides against the existing Pi app; TTFT at the desk is at
> or under today's 1.5 s; Roon and Home Assistant tools work when the GX10 is
> on the home LAN and vanish cleanly when it is not.

Five items. **Three hold. One — TTFT — is not called**: the bar is 1.5 s, the
number measured today on live turns is 1,439 ms, and it is not the same
measurement as task 12's 1,204 ms because Part E has since put a conversation
in the prompt; it needs one re-run of task 12's release arm on this HEAD.
**One holds in half**: integrations vanish cleanly when unreachable, live, but
"present when reachable" has only ever been shown against a stub, because no
credentials exist on this box.

### D.1 Golden tests pass — **holds**

**156 passed, 1 xfail(strict), 157 tests in 11 files**, `uv run pytest
tests/golden`, recorded in Part C fixes above (`bench/13/golden/pytest-golden.txt`
is the pre-ruling run, 152 passed / 5 xfailed at 18:24:59Z, kept as the
before); the inventory, the
disposition per RRRobot file and the counts are `bench/13/golden/inventory.tsv`,
`dispositions.tsv`, `counts.tsv` and Part C above. The single xfail is
`tests/golden/test_structural_silence.py:286`
(`test_a_trailing_sentinel_wake_decline_is_not_spoken`), and it is xfail **by
ruling**: the planning session's ruling 5 ("inert until a wake trigger exists;
record it as a rule the wake split must bring with it, xfail stays"), with the
rule written into `docs/rules/brain-core.md` section 4 so the successor has to
bring it. The other four carried-failing tests were fixed rather than
documented away (rulings 1–4) and their assertions pass unchanged.

Where it is short of the plan's words: Phase 0 also asked for the **motion
tests**, and those are the Pi's; nothing in this repo runs them. Part C records
that as a coverage gap, not as a failing carry.

### D.2 The rules tests pass — **holds**

`tests/rules/`, 18 files, **552 test functions** (pytest collects more:
`test_gates.py` alone is 158 collected cases after parametrisation). They are
part of the full-suite record below and no test in them is skipped or xfail.
Rules coverage per document is Part C's table; task 12 Part D's 71 integration
tests and this task's 27 history tests (E.10) and 12 ruling tests (Part C fixes)
are inside that count.

### D.3 Contract tests pass on both sides against the existing Pi app — **holds**

**This side, in the repo**: `tests/contract/`, 7 files, **260 test functions** —
`test_voice_protocol_v1.py` 54, `test_store.py` 51, `test_console_api.py` 47,
`test_model_gateway.py` 43, `test_body_protocol_v1.py` 36, `test_console_spa.py`
17, `test_model_gateway_embed.py` 12 — plus `tests/golden/test_body_frames.py`'s
**12** frame-shape tests, including
`test_every_out_frame_validates_against_the_frozen_schema` and
`test_the_connect_time_converge_push_is_the_contract_order`. This task added
`test_console_api.py`'s OpenAPI-versus-contract test, which compares the built
app's routes against `docs/contracts/console-api.md`'s list **both ways,
method-exact** (Part A).

**The other side, live, against the deployed Pi app**: the deployed package is
**`rrrobot 0.2.562`**, sha256 `2e4c407f…`, built from branch
`hexapod/tts-driven` commit `487a4db095fc59bbed1740e41c67e4a2e27c3bf1`, with
`TTS_DRIVEN_BY_GATEWAY=true` in the apps venv `.env` — the play-only build of
voice-protocol v1.1 §10 (`docs/results/10-turn-latency-and-hardening.md`, lines
1549, 1673–1684, 1896). The connect records:

* task 09 D.2 — `robot robot-952a2aa1 connected to session reachy`, both
  sockets ESTAB, nine turns, `bench/09/partD/{04-start-app,05-turn-table,
  07-brain-log-window}.txt`;
* task 10 — three connects including the token deploy and the driven build,
  `bench/10/partB/{01-deploy-token,02-brain-restart,03-robot-reconnect}.txt`
  and `bench/10/partC/02-deploy-driven.txt`, with the play-only proof on the
  wire (19 TTS POSTs, 18 of them the driven socket's clauses inside one
  utterance) rather than in a test;
* **this pass** — the same unmodified Pi app reconnected to the new brain 1.4 s
  after the restart (`18:57:12,659 robot robot-48d356f0 connected to session
  reachy`, `18:57:13,667 voice: socket open … driven_ok=True`) and then served
  **fourteen complete live turns** — microphone, STT, gates, engine, TTS,
  speaker — with **two warnings and zero errors in the brain log** for the whole
  35-minute window (E.13.4, `bench/13/live/22-reachy-runs.txt`). The frames the
  Pi sent and received are body protocol v1 and voice protocol v1.1 exactly as
  frozen; nothing on the Pi was touched in this task.

Both sides therefore agree in the only sense Phase 2 can test it: the frozen
schemas are asserted in the repo, and the app that speaks them is unchanged and
working against this HEAD.

### D.4 TTFT at the desk at or under 1.5 s — **does not hold as stated; the number that is now measured is 1,439 ms p50 on live turns, and the arm that would be spoken is untested**

The most recent harness-fed tables are task 12's release arms
(`docs/results/12-brain-slice-3.md` section 5, raw in `bench/12/release/`, arms
in `runs/poll/` and `runs/event/`, ten turns each fed from `bench/10/inputs.tsv`
through the real microphone socket with `--drive-speak 0`, **Ryan absent, so no
turn was spoken by a person**):

| | arm A `poll` (n=7 clean) | **arm B `event` (n=8 clean, the arm that shipped)** |
|---|---|---|
| TTFT p50 / p90 | 2.673 s / 29.051 s | **1.204 s** / 5.381 s |
| eos → first audio | 4.670 / 32.325 | 3.378 / 6.441 |
| cached tokens/turn | 15,680 | 15,680 |

and the first turn after a restart, `bench/12/restart/06-warm-proof-turn1.txt`:
prompt 15,941, **cached 15,680, TTFT 240.6 ms** (against 7,366 ms before the
warm carried the tools).

**Of arm B's 1.204 s, 812–840 ms is the Tier B floor classifier** — one call
with 232–298 prompt tokens at `cached=0` that finishes 25–35 ms before Tier A
is asked anything; the four turns of the two arms that read `floor:solo` make no
Tier B call and their TTFT is **0.314–0.335 s**
(`docs/results/12-brain-slice-3.md` lines 2182–2187, working in
`bench/12/ttft/ANALYSIS.md`). That decomposition is what makes this item
unsafe to call today, because **every one of those numbers was measured with no
conversation history in the prompt**, and Part E has since put one there.

What this pass measured, with the history live:

| | n | TTFT p50 | range | prompt / cached | classifier |
|---|---|---|---|---|---|
| live robot turns, 6- then 7-block region | 14 | **1,439 ms** | 434–2,473 | 25,328–27,346 / 23,520–26,656 | ran (voice path) |
| harness turns, 2-block region | 10 | **1,189 ms** | 1,095–1,296 | 19,077–19,471 / 17,248 | **`floor:solo`, no Tier B call** |
| harness turns, no region yet | 2 | 340 ms | 335–345 | 16,126–16,142 / 15,680 | `floor:solo` |

The fourteen live turns are the ones that count for "at the desk", and their
p50 is **1,439 ms — inside 1.5 s, but by 61 ms**, with four of the fourteen over
1.8 s and two over 2.4 s. The harness column says why: a probe turn that skips
the classifier still costs ~1.19 s with a two-block region against ~0.34 s with
none, so the region is worth roughly **+0.85 s of TTFT** on this box, and the
classifier's ~0.82 s is additive on the voice path. The 1.204 s of arm B and
the 1.439 s here are not the same measurement made twice; they are the same
brain before and after a slice that added most of a second.

**So: not called.** What would close it, in order: (1) re-run task 12's release
arm — ten turns from `bench/10/inputs.tsv` through the microphone socket, `--drive-speak 0`,
arm `event`, on this HEAD with a warm region — and report TTFT p50 against 1.5 s;
(2) ten spoken turns with Ryan at the robot and the console open, which the
brief asks for and which could not be done today because he is not at the desk;
(3) if it lands over, the two levers are already identified and neither is new
code in the turn path — the floor classifier's 0.82 s (task 12 named it) and
D-E3's warm.

### D.5 Roon and Home Assistant present when reachable, gone when not — **does not hold live; the mechanism holds against a stub**

`docs/results/12-brain-slice-3.md` Part D. What is proven, and how:

* **Present → gone → present, against a stub**: `bench/12/partD/probe_stub_ha.py`
  → `01-stub-ha.txt`. Probe 1 registers the family and four tools, all four
  answer through the registry; probe 2 with the server 502-ing **withdraws the
  family, `specs(): None`**, and a call the model had already decided on is
  answered `{"error": "unknown tool: ha_call_service"}`; probe 3 brings it back.
  The Self block picks up the sentence each way.
* **Live, on this box, in this pass**: all three integrations are
  `reachable: false`, `registered: false`, `probes 8 / failures 8`, backoff at
  the 600 s ceiling, `home_assistant` detail "HA_URL, HA_TOKEN missing from
  /home/ryan/.config/hexapod/integrations.env", `roon` "core address absent"
  (`bench/13/live/10-before-restart.txt`, and the same after the restart in
  `12-after-restart-health.json`). `/health.tools` is **7 tools in 4 core
  families** — camera, deep_think, memory, web — with no integration family in
  it, which is the "gone when not reachable" half, live, and the only half this
  box can show.
* `roon`'s family is a **stub by design** (`roon_status`, read-only, no
  `roonapi`, port 9330 from documentation); the briefing family is empty.

**No integration has ever been reached from this box** (task 12's own words).
What would close it: `~/.config/hexapod/integrations.env` with `HA_URL` and
`HA_TOKEN` (and `ROON_CORE`), which is one of Ryan's open items in the brief,
then one probe cycle showing the family registered on `/health.tools` and one
live `ha_call_service` toggle recorded in the ledger. Until then the item is
"the state machine is right and has never met a server".

### D.6 The gate, in one table

| gate item | verdict | evidence |
|---|---|---|
| golden tests pass | **holds** | 156 passed / 1 xfail by ruling 5, `bench/13/golden/`, Part C |
| rules tests pass | **holds** | `tests/rules/`, 18 files / 552 tests, inside the 1,369 |
| contract tests on both sides against the existing Pi app | **holds** | 260 contract + 12 body-frame tests in-repo; `rrrobot 0.2.562` (commit `487a4db`) connected and served 14 live turns against this HEAD today; task 09 D.2 and task 10's three connect records |
| TTFT at the desk ≤ 1.5 s | **not called** | 1,439 ms p50 over 14 live turns *with* the new history region (was 1,204 ms p50 in task 12 arm B *without* it); the region costs ~+0.85 s, the classifier ~0.82 s. Needs one release-arm re-run on this HEAD, and Ryan's ten spoken turns |
| Roon and HA present when reachable, gone when not | **half** | gone-when-unreachable is live (7 tools, 4 families, no integration family); present-when-reachable is stubbed only. Needs credentials |
| *(the whole suite, as the brief's acceptance adds)* | **holds** | 1,369 passed / 1 xfail, `ruff check .` clean, `bench/13/00-lint-test-full.txt` |

Phase 2's deliverable — store, model client, turn engine, context, tools,
scheduler skeleton, body protocol v1, voice gateway, integrations with
reachability probes, the console API and its transcript/runs/jobs/knobs views —
**is built and running**, and the two open gate items are a measurement (TTFT
re-run) and a credential (Home Assistant), not missing code.

### D.7 Appended 2026-09-06 after E.14's fixes and one restart

Append-only: nothing above is rewritten. Two of the five items move, and
neither moves its verdict.

**D.4, TTFT — the number to quote for this HEAD is now 1,133 ms p50 on the
rerun's ten harness turns**, and 1,255 ms p50 over the twenty
(`bench/13/history/03-ten-turns-after-fixes.txt`,
`04-twenty-turns-after-fixes.txt`, both on `history-probe` against
MainPID 1078906, region 2 → 4 blocks, prompts 19,067–22,458). Compare
E.13's harness column: 1,189 ms p50 over ten turns at a 2-block region on the
pre-fix build, and 340 ms with no region at all. So the region still costs most
of a second on this box and the fixes did not buy it back — they were not about
the turn path.

**The item is still not called, for the same reason it was not called before:**
these are harness turns with `floor:solo` and no Tier B classifier call, and
the fourteen live robot turns that gave the 1,439 ms p50 have no counterpart in
this pass (Ryan absent, no spoken turn). What would close it is unchanged and
still first on the list: one re-run of task 12's release arm through the
microphone socket on this HEAD.

**One of D.4's two named levers is now spent.** D.4 listed "D-E3's warm" as a
lever; E.14 fixed it, and the startup warm went from **13.7 s over two calls**
(6.9 s at `cached 14112`, then 6,708 ms at `cached 23520`) to **2,003 ms over
one** (`prompt 26863, cached 25088`, so 1,775 uncached = one block + the tail).
That is `/health` saying `warming` for under 5 s instead of ~8 s, and it is a
readiness cost, not a per-turn one: it does not move TTFT. The other lever, the
floor classifier's ~0.82 s, is untouched.

**D.3, contract tests against the Pi app — the connect record has one more
entry.** The same unmodified `rrrobot 0.2.562` reconnected to this restart:
`19:55:30,083 robot robot-aa536165 connected to session reachy` — 1.0 s after
the restart command — and `19:55:31,106 voice: socket open on session reachy
(drive=False, speak=True, driven_ok=True, vad=True)`
(`bench/13/history/03-restart-and-warm.txt`). Nothing on the Pi was touched and
no turn of this pass reached it.

The other three items (D.1, D.2, D.5) are unchanged; D.6's table stands as
written, with D.4's evidence cell now also citing this rerun.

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
| one line per turn, oldest dropped first, no model call | carried | rules section 11, "one line per older turn, oldest dropped first ... deterministic, no model call" |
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

**Not run when this section was written; run in the closing live pass — see
E.13, and read this section as the design it was measured against.**
`bench/13/history/measure.py`:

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

### E.12 Not verified (as written before the live pass; see E.13.10 for what has since been measured)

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

### E.13 The live measurement (2026-09-06, after the one restart)

E.11 and E.12 said "not run" and listed seven things nobody had seen on this
box. This section is the pass that ran them. Everything here is against
`brain.service` **MainPID 1029455**, the build at HEAD `2a08a7c` (re-created by
a later rebase as `723afa2`; E.14), which is the
first process to carry the history region, the five Part C fixes and Part B's
console at once.

#### E.13.1 The restart

```
$ bash bench/11/partF/set_knob_and_restart.sh first_clause_hold \
    > bench/13/live/11-restart-record.txt 2>&1
```

The script was used for its record, not for a change: `BRAIN_DECODE_PACING`
was already `first_clause_hold`, the one line it rewrites came back identical,
and the env file is still 101 lines, mode 600, owner `ryan`. Nothing else in
the file was read or written, and no value from it appears in any file under
`bench/13/`.

| | before | after |
|---|---|---|
| MainPID | 973944 (18:37:20Z, Part B's build) | **1029455** |
| `ActiveEnterTimestamp` | 18:37:20 UTC | **18:57:11 UTC** |
| `NRestarts` | 0 | 0 |
| `/health` 200 | — | **1 s** after the command (`status: warming`), `status: ok` after the warm at ~8 s |
| `/health` keys | no `history`, no `history_reseed` | **`history` and `history_reseed` present** |
| `schema_version` | 6 | 6 (no migration this start) |
| the four engine units | active, untouched | active, untouched |

`bench/13/live/10-before-restart.txt` is the before record (units, the old
build's whole `/health`), `11-restart-record.txt` the restart and this start's
own log lines, `12-after-restart-health.json` the `/health` that came back.

This start's lines, the ones the brief asks for:

```
brain.app: store: /home/ryan/.local/share/hexapod/hexapod.db (schema version 6)
brain.app: tools: 4 core families registered (camera, deep_think, memory, web), 7 tool(s): camera, deep_think, mark_moment, note_curiosity, remember_fact, web_fetch, web_search
brain.app: prefix block: 1568 tokens (source metrics: http://127.0.0.1:8000/metrics, vllm:cache_config_info block_size label)
brain.app: context: prefix aligned 13981 -> 15680 tokens (+1699 padding, 10 block(s) of 1568, block size from metrics, 7 tool(s) counted)
brain.app: turn: decode_pacing=first_clause_hold (request 1 40 tokens, abort on, hold 4.0 s max, release event)
brain.console: console: 15 knob(s) declared, 0 seeded now (-)      # Part B seeded them; the catalogue is unchanged
brain.console: console: serving /console/ from /home/ryan/Repos/Hexapod/console
brain.console: console: API mounted on /api (token set, 1000-event ring)
brain.body.server: robot robot-48d356f0 connected to session reachy          # 18:57:12,659
brain.gateway_voice.server: voice: socket open on session reachy (drive=False, speak=True, driven_ok=True, vad=True)
```

And the history lines, which have never appeared in a log on this box before:

```
18:57:12,905 brain.context.assembly: prefix alignment: 24411 -> 25088 tokens, 643 filler words, 5 token counts
18:57:12,905 brain.context.assembly: history: session reachy re-sealed (first) -- 220 turn(s), 0 block(s) -> 6, prefix 15680 -> 25088 tokens, 643 filler words
18:57:19,528 brain.app: context: prefix warm 6947 ms (prompt 24618, cached 14112, 3 completion token(s), 7 tool spec(s) on the request)
18:57:19,615 brain.app: context: prefix warm 6708 ms (prompt 25295, cached 23520, 2 completion token(s), 7 tool spec(s) on the request)
```

`/health.history` and `/health.history_reseed`, from
`bench/13/live/12-after-restart-health.json`:

```json
"history": {"enabled": true, "max_blocks": 8, "sessions": 1, "reseeds": 1,
            "session": "reachy", "turns": 220, "tokens": 8487, "blocks": 6,
            "sealed_at": 1788721032.59, "dropped": 0, "filler_words": 643,
            "boundary_seq": 154, "scale": 1.0325, "pending": 0}
"history_reseed": {"ran": true, "ok": true, "session": "reachy", "align_ms": 313,
                   "reseed": {"reason": "first", "turns": 220, "blocks_before": 0,
                              "blocks_after": 6, "prefix_tokens_before": 15680,
                              "prefix_tokens_after": 25088, "filler_words": 643,
                              "scale": 1.0325}, "warm": {...}}
```

**The prefix warm now costs 13.7 s across two model calls, where it cost 402 ms
before.** This is a real regression and it is Part E's, not the restart's. The
warm turn is built with the session's history (`app.py:942`); on a service day
whose `reachy` region already holds 220 turns, `ContextAssembler.build` seals
that region *during the warm's own build*, so warm 1 goes out with the region
unsealed and un-padded — prompt 24,618, **cached 14,112** (only the bootstrap
boundary matched), 6,947 ms — and the reseal's re-warm then pays for the sealed
shape at prompt 25,295, cached 23,520, 6,708 ms. `/health` answered `warming`
for the first ~8 s. Nothing was lost: the second warm is the one the next real
turn matches, and the Pi's own first turn 23 s later cached 23,520 of 25,517
and reached first token in 1,300 ms. But "the warm is ~400 ms" is no longer
true on a day with a transcript, and a restart during a conversation costs the
first speaker nothing only because the re-warm is inside the reseal.

#### E.13.2 The ten turns

```
$ uv run python bench/13/history/measure.py | tee bench/13/history/00-ten-turns.txt
# 2026-09-06T18:58:28Z .. 19:03:5xZ, session history-probe, exit 0
# rows also in bench/13/history/00-ten-turns.json
```

The script was run exactly as E.11 wrote it, on `history-probe`, never
`reachy`. The Pi stayed on `reachy` throughout and no frame of this
conversation reached it.

| n | prompt | cached | uncached | Δcached | probe region at build (turns / tokens / blocks / reseeds) | requests | ttft_ms |
|---|---|---|---|---|---|---|---|
| 1 | 16126 | 15680 | 446 | | 0 / 0 / 0 / 0 | 1 | 345 |
| 2 | 16142 | 15680 | 462 | 0 | 0 / 0 / 0 / 0 | 1 | 335 |
| 3 | 17822 | 17248 | 574 | **+1568** | 4 / 161 / 1 / 1 | 2 | 1090 |
| 4 | 17660 | 15680 | 1980 | −1568 | 4 / 161 / 1 / 1 | 1 | 1136 |
| 5 | 17977 | 17248 | 729 | +1568 | 8 / 338 / 1 / 1 | 2 | 1161 |
| 6 | 17584 | 15680 | 1904 | −1568 | 8 / 338 / 1 / 1 | 1 | 1836 |
| 7 | 17598 | 15680 | 1918 | 0 | 10 / 471 / 1 / 1 | 1 | 2307 |
| 8 | 17795 | 15680 | 2115 | 0 | 12 / 507 / 1 / 1 | 1 | 1772 |
| 9 | 17850 | 15680 | 2170 | 0 | 14 / 515 / 1 / 1 | 1 | 1220 |
| 10 | 17914 | 15680 | 2234 | 0 | 16 / 633 / 1 / 1 | 1 | 1812 |

`prompt`, `cached`, `uncached` and `ttft_ms` are the `runs` row, which carries
the turn's **last** Tier A request. `requests` is how many the turn actually
made, from the `model_gateway` ledger; the region column is the 1 Hz `/health`
poll sample immediately before the request started (±1 s), so it lags the true
build by at most one exchange. Per-request detail, all 33 requests of both
runs: `bench/13/live/16-cached-vs-region.txt`.

The script's own verdict: `steps in cached_tokens: [1568, -1568, 1568, -1568]`,
`every step a whole block of 1568: YES`, exit 0.

**The region columns in `00-ten-turns.txt` are the ROBOT's, not the probe's, and
that is a defect in `measure.py`.** `/health.history` reports
`BRAIN_SESSION_ID`'s region as the top-level body and every other session under
`others` (`assembly.history_health:432`); `measure.py` reads the top-level body
only, so the file's `hist turns / tokens / blocks / reseeds` columns are
`reachy`'s 220-turn region, not the probe's. The probe's own numbers — the ones
in the table above — were recovered without editing that script from a
one-GET-per-second poll of `/health` running alongside it
(`bench/13/live/health_poll.py`, output `13-health-history-poll.jsonl`). The
fix is one line in the bench script and it is not this pass's to make.

**The transcript, which is the other half of the deliverable.** Six of the ten
turns cannot be answered without an earlier one. Verbatim, from
`bench/13/history/00-ten-turns.txt`:

> **3. "What did I just ask you?"**
> "You asked me the difference between a hexapod's tripod gait and its wave
> gait — which I answered, and before that, you asked if I could tell which way
> you were facing.
>
> You asked me the difference between a hexapod's tripod gait and its wave gait
> — which I answered, and before that, you asked if I could tell which way you
> were facing."

> **6. "And the second one?"**
> "[EMOTION:thinking] The second one was the ripple gait — you asked me to tell
> you about it and how it differs from the wave gait I had just described."

> **7. "What is my name?"**
> "[EMOTION:happy] Ryan."

> **9. "Summarise everything I have asked you so far, one short line each."**
> "[EMOTION:curious] Here's everything you've asked so far, one line each:
> 1. You introduced yourself and told me you'd ask ten things in a row, each
> answered in two or three sentences. 2. You asked the difference between a
> hexapod's tripod gait and its wave gait. 3. You asked what you had just asked
> me. 4. You asked me to describe the ripple gait and how it differs from the
> wave gait. 5. You asked three kitchen questions: is the light on, is the
> kettle hot, is the window open. 6. You asked, "And the second one?"
> (referring back to the sequence of questions). 7. You asked my name."

> **10. "Which of my questions have you not actually been able to answer, and
> why?"**
> "[EMOTION:thinking] The kitchen one, really — the light, the kettle, the
> window. I have no line of sight into the kitchen and no sensors in there, so
> I'd have been guessing at all three. […]"

**The history reaches the model, and this is the proof.** Turn 7 recovers a
name given eleven transcript lines earlier and never repeated. Turn 9
reconstructs all seven earlier turns in order, including turn 3's own
self-reference. Before this slice every one of those would have been answered
blind — `tests/golden/test_compaction.py:12-18`.

Three things in that transcript are **not** clean, and they are results too:

1. **Turn 3's reply is emitted twice, verbatim.** The same doubling shows up
   again in the preempt probe (E.13.5) and is visible in the console's Live
   view screenshot. It is not the pacing path: the `model_gateway` ledger shows
   turn 3 made two Tier A requests (prompt 17,571 / completion 177, then prompt
   17,822 / completion 41), which is the tool-loop or continuation shape, and
   the second request re-emitted the whole of the first's text as deltas rather
   than only its continuation. Under `first_clause_hold` that is a user-visible
   stutter; a defect, filed below.
2. **Turn 3 also attributes a question to Ryan that he never asked in this
   session** — "before that, you asked if I could tell which way you were
   facing". That line is turn id 327, `session_id='restart-probe'`, task 12's
   probe, and it reached the prompt through **recall**, not the history: the
   run's `recall` ledger row reports 5 hits over legs `vec, turns_fts,
   ledger_fts`, and `brain/src/brain/context/recall.py:246-247` says in as many
   words that scoping to one session "is not the default", against the rule it
   quotes ("Recall scope: this session only"). The history region itself is
   per-session and did not leak: `history-probe`'s region held only its own 2..58
   turns throughout.
3. **Turn 6 resolves the wrong referent.** "And the second one?" was meant as
   the second of turn 5's three kitchen questions; the robot answered with the
   second *topic* of the conversation. It used the history to do it — the answer
   is about turn 4 — so the block is in the prompt and being read; the referent
   choice is a model behaviour, not a missing region.

#### E.13.3 Twenty turns, and the crossing

Ten turns grew the probe's region from 0 to 633 tokens — a fifth of one block —
so they never crossed a boundary of their own; the one step they show is the
region's *first* seal appearing (0 → 1 block). E.11 allows for exactly that, so
the run was extended as the script says:

```
$ uv run python bench/13/history/measure.py --turns 20 \
    --json bench/13/history/02-twenty-turns.json > bench/13/history/02-twenty-turns.txt
# 2026-09-06T19:04:02Z .. 19:12:0xZ, same session, so it continues the same region, exit 0
```

| n | prompt | cached | uncached | Δcached | probe region blocks | reseeds | ttft_ms |
|---|---|---|---|---|---|---|---|
| 1 | 17908 | 15680 | 2228 | | 1 | 1 | 1860 |
| 2 | 17958 | 15680 | 2278 | 0 | 1 | 1 | 2871 |
| 3 | 17977 | 15680 | 2297 | 0 | 1 | 1 | 2644 |
| 4 | 17890 | 15680 | 2210 | 0 | 1 | 1 | 1873 |
| 5 | 18143 | 17248 | 895 | +1568 | 1 | 1 | 1267 |
| 6 | 17861 | 15680 | 2181 | −1568 | 1 | 1 | 1210 |
| 7 | 17875 | 17248 | 627 | +1568 | 1 | 1 | 400 |
| 8 | 17978 | 17248 | 730 | 0 | 1 | 1 | 447 |
| 9 | 17997 | 17248 | 749 | 0 | 1 | 1 | 464 |
| 10 | 18128 | 17248 | 880 | 0 | 1 | 1 | 522 |
| — | | | | | **the reseal, 19:05:46Z: 1 → 2 blocks, prefix 17,248 → 18,816** | | |
| 11 | 19187 | 17248 | 1939 | 0 | 2 | 2 | 1126 |
| 12 | 19077 | 17248 | 1829 | 0 | 2 | 2 | 1095 |
| 13 | 19250 | 17248 | 2002 | 0 | 2 | 2 | 1175 |
| 14 | 19246 | 17248 | 1998 | 0 | 2 | 2 | 1179 |
| 15 | 19365 | 17248 | 2117 | 0 | 2 | 2 | 1251 |
| 16 | 19202 | 17248 | 1954 | 0 | 2 | 2 | 1160 |
| 17 | 19384 | 17248 | 2136 | 0 | 2 | 2 | 1252 |
| 18 | 19407 | 17248 | 2159 | 0 | 2 | 2 | 1261 |
| 19 | 19471 | 17248 | 2223 | 0 | 2 | 2 | 1296 |
| 20 | 19323 | 17248 | 2075 | 0 | 2 | 2 | 1199 |

`steps in cached_tokens: [1568, -1568, 1568]`, `every step a whole block of
1568: YES`, exit 0. **The crossing is real and it is a whole block**: the
transcript outgrew its padding at turn 10, the reseal fired at 19:05:46.63Z
between turns 10 and 11 and took the region from one block to two, prompt stepped +1,059 tokens at turn 11
and stayed there, and `cached_tokens` then held flat at 17,248 for ten
consecutive turns while the prompt grew by another 300.

#### E.13.4 What the cache actually did, on the robot's own session

The probe is not the interesting session. While the twenty turns ran, the room
the Reachy is in was in use: the Pi's endpointer committed **fourteen ambient
utterances** between 18:57 and 19:18 and the robot answered each through the
driven TTS path. Nobody solicited them (Ryan is not at the desk; these are
overheard-and-committed turns), and they are recorded here because they are the
only turns of this pass that went the whole live way — Pi microphone, STT,
gateway, engine, TTS, speaker — and because the robot's session is the one
whose region is `BRAIN_SESSION_ID`'s. `bench/13/live/22-reachy-runs.txt`:

| ts (utc) | run | prompt | cached | uncached | ttft_ms |
|---|---|---|---|---|---|
| 18:57:35 | reb55dd5f8a2c | 25517 | **23520** | 1997 | 1300 |
| 18:59:31 | r364ab09f516b | 25328 | **25088** | 240 | 434 |
| 19:00:00 | r03be6fa2cbb1 | 25408 | 25088 | 320 | 1857 |
| 19:00:51 | rb9f64d701de6 | 25365 | 25088 | 277 | 1432 |
| 19:01:23 | reb2c163d0b7f | 25486 | 25088 | 398 | 1290 |
| 19:01:37 | r304b2f40d1f0 | 25799 | 25088 | 711 | 1446 |
| 19:03:26 | rca34eb4128b2 | 25596 | 25088 | 508 | 1376 |
| 19:04:09 | rb2627eaa63d3 | 25552 | 25088 | 464 | 1285 |
| 19:13:40 | r09c7c27c1c9e | 25963 | 25088 | 875 | 828 |
| 19:14:26 | r32f9a1359609 | 25946 | 25088 | 858 | 1512 |
| — | *the reseal, 19:14:54Z: 6 → 7 blocks, prefix 25,088 → 26,656* | | | | |
| 19:15:32 | r933c2dafb204 | 27058 | **26656** | 402 | 1845 |
| 19:16:02 | reee10da52d9d | 27182 | 26656 | 526 | 1624 |
| 19:17:20 | r5e8b5c3d3c5c | 27346 | 26656 | 690 | 2428 |
| 19:17:29 | rda2608552de9 | 27208 | 26656 | 552 | 2473 |

**This is E.3's rule, measured.** `cached_tokens` is exactly the sealed prefix,
it holds while the transcript grows inside the seal, and it steps by exactly
one block — 23,520 → 25,088 → 26,656, two steps of **+1,568** — at the two
reseals. `uncached` is the tail plus the lines appended since the seal: it
starts at 240–402 tokens right after a reseal and walks up to 875 before the
next one, which is the 500-token tail budget plus what the transcript has added
since. Nothing is re-prefilled on a turn that did not add one.

The same step is on the warm turns, which is a second and independent
instrument (`bench/13/live/21-reachy-region.txt`, from the 1 Hz `/health` poll):
warm `cached_tokens` 23,520 for the whole 6-block era, then 25,088 from the
19:14:58 re-warm on.

**Where the probe differs, and it is not explained.** On `reachy`,
`cached = the whole seal`. On `history-probe` and `preempt-probe3`,
`cached` settles exactly one block *below* their seal (17,248 against a
18,816 seal). The one asymmetry this pass can name is defect **D-E1** below:
every reseal's re-warm warms `BRAIN_SESSION_ID`'s region, so the block a probe
session's reseal just added is the only block in the design that no warm turn
ever covers. Whether that is the cause, or whether the probe's unique blocks are
simply evicted between its turns while the robot's are kept alive by continuous
use, is not decidable from what was instrumented here, and no code was changed
to find out. It does not affect the robot: the session the rule is for behaves
as designed.

#### E.13.5 The reseals: the ledger, and what a reseal costs

Five reseals happened in this pass, all recorded. The `ledger` rows
(`bench/13/live/17-reseed-ledger.txt`, `source='gateway'`,
`writer='brain.context.history'`, one row per reseal exactly as E.4 says):

| id | ts (utc) | session | reason | blocks | prefix | filler words | scale | turns |
|---|---|---|---|---|---|---|---|---|
| 1596 | 18:57:12.906Z | reachy | first | 0 → 6 | 15,680 → 25,088 | 643 | 1.0325 | 220 |
| 1622 | 18:58:32.692Z | history-probe | first | 0 → 1 | 15,680 → 17,248 | 1,436 | 0.7681 | 2 |
| 1891 | 19:05:46.631Z | history-probe | **grew** | 1 → 2 | 17,248 → 18,816 | 1,091 | 0.9116 | 38 |
| 2050 | 19:14:53.985Z | reachy | **grew** | 6 → 7 | 25,088 → 26,656 | 1,199 | 1.0309 | 266 |
| 2234 | 19:21:46.476Z | preempt-probe3 | first | 0 → 1 | 15,680 → 17,248 | 1,212 | 0.7804 | 2 |

The alignment cost — the `/tokenize` round trips E.12 item 2 called unmeasured
(`bench/13/live/23-reseal-timings.txt`):

| session | reason | blocks | **align_ms** (the `/tokenize` alignment, off the loop) | the re-warm |
|---|---|---|---|---|
| reachy | first | 0 → 6 | **313** | 6,708 ms |
| history-probe | first | 0 → 1 | **211** | 1,520 ms |
| history-probe | grew | 1 → 2 | **233** | 1,721 ms |
| reachy | grew | 6 → 7 | **383** | 3,234 ms |
| preempt-probe3 | first | 0 → 1 | **199** | 1,817 ms |

**199–383 ms for the alignment over a prefix of 17k–27k tokens**, four to five
`/tokenize` POSTs each, run in `asyncio.to_thread` so no turn waits on it. The
re-warm is the expensive half (1.5–6.7 s), and it is one model call at
`max_tokens` 8 that the next speaker would otherwise pay for. The throttle
(`BRAIN_HISTORY_RESEAL_MIN_S`, 30 s) was never the binding constraint: the
closest two reseals of one session were seven minutes apart.

**Defect D-E1: a reseal re-warms the wrong session.** `Brain.reseal_history`
(`app.py:1346`) takes a `session_id`, seals *that* region, and then calls
`self.warm_prefix()` — which builds with `self.config.session_id`
unconditionally (`app.py:942`, `built = self.assembler.build(WARM_TEXT,
session_id=self.config.session_id)`). The warm column above is the proof: every
one of the five reseals, including the three of probe sessions, warmed a prompt
carrying **`reachy`'s** region (`history_turns` 220, 222, 250, 266, 298
respectively). For the robot's own session it is right by accident of naming;
for any other session it warms a prefix that session will never send, and
leaves the block the reseal just added cold. It is a one-word fix
(`warm_prefix(session_id=...)`) and it is not made here: this pass changes no
code.

#### E.13.6 The 04:00 boundary, without waiting for 04:00

The rule is not "delete at 04:00", it is "scope above the boundary key", so it
can be shown with a read query at any hour
(`bench/13/live/14-boundary-scope.txt`, 19:04:59Z):

```
$ select key, json from state where key='day_boundary'
  ('day_boundary', '{"at": "2026-09-06T12:59:22.924Z", "service_day": "2026-09-06",
                     "session_id": "2026-09-06", "previous_session_id": "reachy",
                     "boundary_seq": 154}')
```

| session | `turns` rows | id > 154 (in the region) | id ≤ 154 (excluded) | max(id) |
|---|---|---|---|---|
| reachy | 404 | **250** | **154** | 465 |
| history-probe | 29 | 29 | 0 | 471 |
| addendum-probe | 16 | 16 | 0 | 296 |
| parte-probe | 8 | 8 | 0 | 326 |
| partf-probe | 6 | 6 | 0 | 160 |
| restart-probe | 4 | 4 | 0 | 336 |
| console-probe | 2 | 2 | 0 | 412 |
| deepthink-probe | 2 | 2 | 0 | 330 |

`/health.history` at the same second reported `reachy` with **248** turns and
`boundary_seq: 154` — the 250 rows above the boundary less the pair of the run
that was in flight, which is the "held pending until the run is terminal" rule
of E.8 showing through. **154 of the robot's 404 rows are below the boundary and
none of them is in the prompt**, and not one has been deleted. The mechanism is
`HistorySource.refresh` (`history.py:587`) reading `state.day_boundary` on every
turn and `SessionHistory.reset(boundary)` (`history.py:314`) clearing the
entries and raising `last_row_id` to the boundary when it moves.

The roll itself is covered by tests, three of them, and they are the reason
04:00 was not waited for:
`tests/rules/test_history.py:293::test_the_0400_boundary_empties_the_region_without_deleting_a_turn`
(the region empties, every `turns` row survives),
`tests/rules/test_scheduler.py:193::test_boundary_fires_at_0400_local_and_triggers_the_rewarm`
(the 04:00 job fires in local time and re-warms), and
`tests/golden/test_store_session.py:235::test_the_boundary_key_is_the_max_turn_id_not_a_timestamp`
(the key is the max turn id). The live 04:00 roll with a region in place is
still unobserved and is listed as such below.

#### E.13.7 Ruling 1's live check: **the preempt branch cannot be reached from the wire**

Ruling 1's check, as written, is "submit a proactive / lower-priority turn,
then a voice turn 0.3 s later, and read back that the first ends ABORTED with
reason `preempt`". It cannot be run on this brain, and the reason is not the
engine:

> A turn's priority is `priority_of(turn.trigger)`
> (`brain/src/brain/turn/states.py:81`, the table at `:67-77`: voice/web 100,
> inner_voice 40, presence 30, proactive/ritual 20, iv_proposal_deliver 15).
> **Every live inbound path sets `trigger="voice"` in code, and the wire has no
> field for it**: `brain/src/brain/body/server.py:262-272` (`chat.send` on
> `/robot`, hard-coded `trigger="voice", via="voice"`; contract 3.1's field
> table has no trigger), `brain/src/brain/gateway_voice/session.py:905-915`
> (the voice gateway, the same), and the console API has no turn-submitting
> route at all. The autonomous triggers that carry 15–40 are the mind's, and
> the mind is Phase 3.

So nothing outside this process can submit below priority 100 today, the two
turns of the check are always equal-priority, and what they exercise is the
*other* branch of the same `submit` rewrite. That is what was run, on a probe
session (`bench/13/preempt/two_turns.py`, output `00-two-turns.txt`,
19:21:16Z), and it is worth having: the queue-and-coalesce path is the one the
preempt rewrite moved out of `submit` into `_queue_locked`, and this is the
first time it has been seen live.

```
turn 1 (t=0.0s): "Describe, in about eight sentences and without using any tool, how a
                  hexapod chooses where to put its feet on broken ground."
turn 2 (t=0.3s): "Never mind that -- in one sentence, what colour is the sky at noon?"

  t= 0.049  user_message_ack   run=re039fa8de841        <- turn 1 is admitted
  t= 0.049  user_message       run=re039fa8de841
  t=30.125  run_state final    run=re039fa8de841        <- turn 1 ends
  t=30.125  user_message_ack   run=r0c2862ed4711        <- turn 2's ack, 30 s late
  t=30.125  user_message       run=r0c2862ed4711
  t=47.312  run_state final    run=r0c2862ed4711
```

```
$ select id, ts, run_id, state, admission_priority, gate, ttft_ms, total_ms from runs
    (824, 19:21:16.107Z, re039fa8de841, PENDING,   100, presence:daemon-stale rest:awake floor:solo, -, -)
    (825, 19:21:16.383Z, re039fa8de841, STREAMING, 100, ...,                                       276, -)
    (826, 19:21:46.220Z, re039fa8de841, FINAL,     100, ...,                                       276, 30111)
    (827, 19:21:46.222Z, r0c2862ed4711, PENDING,   100, ... admission:queued,                        -, -)
    (828, 19:21:46.741Z, r0c2862ed4711, STREAMING, 100, ... admission:queued,                      519, -)
    (829, 19:22:03.406Z, r0c2862ed4711, FINAL,     100, ... admission:queued,                      519, 17184)
```

What it establishes: the second turn **queued** rather than preempting (equal
priority, ruling 1's `test_equal_priority_still_queues_and_coalesces` in the
live), the queue slot carries `admission:queued` onto the `runs` row's gate
string, nothing was aborted, the depth-1 slot promoted the turn 2 ms after the
first run finalised, and the ack of a queued turn arrives with the promotion —
contract 5's invariant "a queued or coalesced `chat.send` can go un-acked" in
its milder form. Two earlier attempts (`preempt-probe`, `preempt-probe2`) hit
the *other* branch and are also on the record: their first turns ran 316 s and
246 s (a `deep_think` call each), so the queued turn passed the 30 s age cap
and was dropped — `runs` rows `PENDING` then `ABORTED` with gate
**`queue-age-cap`**, visible in the console's runs view screenshot. That is the
age-cap rule firing live, unprompted.

**What is still unverified is the preempt branch itself.** It is covered by the
carried RRRobot test and seven new ones
(`tests/golden/test_run_state_machine.py:448`, `tests/rules/test_run_engine.py`
section 4b) and it has never executed on this box. What would close it: a
caller that can set a trigger — the mind's musings in Phase 3, or a
console/debug route that takes `trigger` on submit, which is a Phase 2 gap
worth naming since the rule it protects ("a voice turn waiting behind a musing
is user-visible") has no live path to protect until then.

#### E.13.8 Ruling 2's live check: the `chat.bind` guard

`bench/13/preempt/bind_guard.py`, output `01-bind-guard.txt`, 19:22:43Z. One
`chat.bind` with an empty label on a probe session:

```
frame sent: {"type": "chat.bind", "speaker": "speaker_9", "label": "", "confidence": 1.0}

speaker_bindings before: []          ledger tail before: [(2241, ...), (2240, ...), (2239, ...)]
frames received in 3.0s: ['mute', 'beeps', 'rest']      speaker_relabel frames: 0
speaker_bindings after:  []          ledger tail after:  [(2241, ...), (2240, ...), (2239, ...)]

speaker_bindings unchanged: True     ledger unchanged: True
```

No state change, no `speaker_relabel` broadcast, no ledger row; the three
frames received are the connect-time push (`mute`, `beeps`, `rest`), which is
contract 4's converge order and not a reply to the bind. **This exercises the
outer guard, `body/server.py:296-300`, not the engine's.** Ruling 2's change is
`engine.bind_speaker`'s own guard (`engine.py:745-752`), and the wire guard
stands in front of it, so no live path can reach it; it stays covered by
`tests/golden/test_run_state_machine.py:179` alone. The store's
`speaker_bindings` table is empty on this box, so the erasure case the ruling is
really about — an empty vote wiping a *standing* binding — was not reproduced
either; doing that would have meant writing a binding first, which this
read-only pass did not do.

#### E.13.9 The console, after all of it

`bench/13/live/console_check.py` → `20-console-after-history.txt`, 19:23:15Z.
`CONSOLE_TOKEN` is read from the env file inside that process, put in an
`Authorization: Bearer` header, and appears in no file, no URL and no command
line.

```
GET /api/health with no header -> 401 (the auth rule holds)
GET /api/health              -> 200
GET /api/runs?limit=12       -> 200, 12 rows  (both preempt probes and the age-cap aborts)
GET /api/runs?session=history-probe&limit=4  -> 200  (prompt 19323 / cached 17248 / ttft 1199 ms)
GET /api/runs?session=preempt-probe3&limit=4 -> 200  (the queued run, gate "... admission:queued")
GET /api/ledger?source=gateway&limit=5       -> 200
```

`/api/health.brain.history` carries the whole picture the SPA needs: the
primary region (`reachy`, 7 blocks) and four `others` (`history-probe` 2 blocks
/ 58 turns / 2 reseeds, `preempt-probe3` 1 block, and the two empty probe
sessions). The event ring had wrapped once — `first_id 3783, last_id 4782`,
1,000 buffered, counts `assistant_delta 4344, turn 146, run_state 75, frame
154, job 60, integration 3` — which is the ring doing its job across 4,782
events.

**The Live view, after the history and the preempt runs**:
`bench/13/spa/screenshots/7-live-after-history.png` (252 KB, 1400×900, fresh
run of `bench/13/spa/shots.py --out …`, the token injected through WebDriver
into `sessionStorage` as a script argument and proven absent from DOM, URL,
title, cookies and localStorage — `bench/13/live/19-shots-report-after-history.json`).
The shot shows the stream open on the 1,000-event ring, the transcript of the
preempt probe, the runs table with both `FINAL` runs, both `queue-age-cap`
`ABORTED` runs and a live `reachy` run at `27208/26656` tokens, and the gate
trace. Part B's five screenshots are untouched; this is a sixth file.

#### E.13.10 E.12's seven, re-stated

| E.12 said "not verified" | now |
|---|---|
| 1. `cached_tokens` stepping by 1,568 as the history grows | **verified**, twice on the robot's own session (23,520 → 25,088 → 26,656 at the two reseals, E.13.4) and once on the probe (15,680 → 17,248 at its first seal). Every observed step in both measurement runs is a whole multiple of 1,568; the script's own check passes and exits 0. The shape is not the "flat, one step, flat" of E.11's prediction on the probe, where it oscillates by one block; on `reachy` it is exactly that |
| 2. A live reseal | **verified**, five of them. The `/tokenize` alignment costs **199–383 ms** off the event loop over prefixes of 17k–27k tokens; the re-warm costs 1.5–6.7 s. Ledger row per reseal as designed. Defect D-E1 found (E.13.5) |
| 3. The ceiling firing | **still unverified.** The robot's region reached 7 of its 8 blocks in one service day of ambient conversation — closer than E.12 expected, and `drop_to_ceiling` may well fire before 04:00 — but it had not fired when this pass ended |
| 4. The 04:00 reset with a real boundary job | **still unverified live**; the scoping is shown by query (E.13.6) and the roll by three tests |
| 5. TTFT with a full history | **measured**: 14 live robot turns at 25k–27k prompt tokens, TTFT p50 **1,439 ms** (min 434, max 2,473), and twenty harness turns on the probe at p50 1,189 ms for the ten with a 2-block region. See Part D's TTFT item, where this is the number that matters |
| 6. The counter's accuracy on real replies | **measured indirectly**: the `scale` each seal stored against real transcripts is 1.0325, 0.7681, 0.9116, 1.0309, 0.7804 — the word-budget estimate is within 3 % of `/tokenize` on the two big regions and over-estimates by up to 30 % on a two-line region, which is the right direction (reseal early). No reseal overflowed its seal |
| 7. Whether the model uses the block well | **verified for recall, mixed for reference resolution**: the name from eleven lines back, the seven-item summary and "what did I just ask you" are all answered from the region; "and the second one?" resolved to the wrong antecedent (E.13.2) |

#### E.13.11 Defects and observations from this pass

None of these was fixed here; the tree is unchanged.

| # | what | where | severity |
|---|---|---|---|
| **D-E1** | A reseal re-warms `BRAIN_SESSION_ID`'s region, not the region it just sealed. Five reseals, five warms, all carrying `reachy`'s transcript | `brain/src/brain/app.py:1386` (`self.warm_prefix()`) and `:942` (`session_id=self.config.session_id`) | low today (only the robot's session matters), a correctness bug the moment a second session is real |
| **D-E2** | A turn that makes two Tier A requests re-emits the first request's whole text as deltas: the reply is spoken twice. Seen on `history-probe` turn 3 and `preempt-probe3` turn 2, both two-request turns | the continuation / tool-loop path in `brain/src/brain/turn/engine.py`; visible in `bench/13/spa/screenshots/7-live-after-history.png` and in `turns` row 558 | **user-visible**: the robot says the same sentences twice |
| **D-E3** | The first prefix warm after a restart now costs 6.9 s at `cached 14112`, because the region is sealed *during* the warm's own build; the reseal's re-warm then pays a second 6.7 s | `app.py:942` + `_on_history_reseed`; E.13.1 | cost, not correctness: `/health` says `warming` for ~8 s instead of ~1 s |
| **D-E4** | Recall is cross-session by default, against the rule it quotes, and the model quoted another session's user turn back as if Ryan had said it | `brain/src/brain/context/recall.py:246-247` ("`session_id` … is not the default") vs `docs/rules/brain-core.md` "Recall scope: this session only"; E.13.2 item 2 | correctness of what the robot believes was said |
| **D-E5** | `bench/13/history/measure.py` reads `/health.history`'s top-level body, which is `BRAIN_SESSION_ID`'s region, so its history columns describe the robot's session and not the probe's | `bench/13/history/measure.py:197` | bench only; worked around by `bench/13/live/health_poll.py` |
| O-1 | `deep_think`'s fallback timed out once (19:16:26Z) while both the room conversation and a probe turn were in flight; the turn still ended `FINAL` | `brain.tools.deep_think`, one WARNING in the log | observation |
| O-2 | Two queued turns were dropped by the 30 s age cap because the running turn took 316 s and 246 s (both `deep_think`). `runs` gate reads `queue-age-cap` | E.13.7 | expected behaviour, recorded because it is the first live sighting |

#### E.13.12 What this pass wrote, and the closing state

| file | what |
|---|---|
| `bench/13/live/10-before-restart.txt` | units and the old build's whole `/health`, 18:56:48Z |
| `bench/13/live/11-restart-record.txt` | the one restart and this start's own log lines |
| `bench/13/live/12-after-restart-health.json` | `/health` after the warm |
| `bench/13/live/health_poll.py`, `13-health-history-poll.jsonl` | the 1 Hz `/health` poll (319 samples) that recovers each session's own region, since `measure.py` reports only `BRAIN_SESSION_ID`'s |
| `bench/13/live/14-boundary-scope.txt` | the 04:00 boundary shown by query |
| `bench/13/live/15-bursts-vs-cached.txt`, `16-cached-vs-region.txt` | every Tier A request of the probe session against the region's state |
| `bench/13/live/17-reseed-ledger.txt` | the five `history_reseed` ledger rows |
| `bench/13/live/18-probe-ttft.txt`, `22-reachy-runs.txt` | the `runs` rows, probe and robot |
| `bench/13/live/19-shots-report-after-history.json` | the screenshot run's report, with the in-page token proof |
| `bench/13/live/20-console-after-history.txt`, `console_check.py` | the console API read with the bearer token |
| `bench/13/live/21-reachy-region.txt`, `23-reseal-timings.txt` | the robot's region over time; every reseal's `align_ms` and re-warm |
| `bench/13/live/24-final.txt` | the closing units and `/health` |
| `bench/13/history/00-ten-turns.{txt,json}`, `02-twenty-turns.{txt,json}` | E.11's measurement, both runs |
| `bench/13/preempt/two_turns.py`, `00-two-turns.txt` | ruling 1's live check |
| `bench/13/preempt/bind_guard.py`, `01-bind-guard.txt` | ruling 2's live check |
| `bench/13/spa/screenshots/7-live-after-history.png` | the Live view at the end of the pass |

No file under `brain/`, `console/`, `tests/`, `deploy/` or `docs/contracts/`
was touched, and nothing was committed or pushed by this pass. `uv run ruff
check .` still passes with the new bench scripts in the tree. Closing state,
19:36:39Z (`bench/13/live/24-final.txt`): `brain.service` MainPID 1029455 since
18:57:11Z, `NRestarts=0`; `tier-a-vllm` (05:51:50Z), `tier-b-vllm` (05:54:53Z),
`tts-qwen3-vc` (09:10:23Z) and `stt-nemo-speech` (05:57:07Z) all on their
pre-pass starts, none restarted; `/health.history` `reachy` 298 turns / 9,589
tokens / **7 of 8 blocks** / 2 reseeds / 0 dropped, with `history-probe`
(2 blocks), `preempt-probe3` (1 block) and two empty probe sessions beside it.

### E.14 Fixes after the closing pass

E.13.11 filed five defects and fixed none of them: "None of these was fixed
here; the tree is unchanged." This section is the pass that fixed them, proved
each with a test, restarted `brain.service` **once** — MainPID 1029455 →
**1078906**, 2026-09-06T19:55:29Z, `NRestarts=0`, the four engine units
untouched — and re-ran E.11's measurement against the result.

Everything below is against that process. The Pi stayed on `reachy` throughout
and every turn this pass drove went to `history-probe`; nothing was spoken.

*A note on commits, because E.13 names a hash.* While this pass ran, the
closing pass's files were committed on this box as `4be2c6f` ("Task 13:
closing live pass, Part D gate statement, Part E measurement (checkpoint)")
and the Part E commit E.13 calls `2a08a7c` was re-created at 19:40:28Z as
**`723afa2`** (same message, a few `bench/08/live/` files more). The *build*
the 18:57:11Z process ran is unchanged — no file under `brain/` moved — but
the hash E.13 names no longer resolves. This pass committed and pushed
nothing: its own changes are in the working tree, on top of `4be2c6f`.

#### E.14.1 The five, and what each one was

| # | the cause, as found | the fix | the test |
|---|---|---|---|
| **D-E1** | `Brain.reseal_history` sealed the session it was given and then called `self.warm_prefix()`, which built with `self.config.session_id` unconditionally. The warm carried the ROBOT's transcript for every reseal, including a probe's, so the block a probe's reseal had just added was the one block in the design no warm ever covered | `warm_prefix` takes the session (`app.py:899`, `:958`, `:975`); the reseal passes the one it sealed (`app.py:1469`) | `tests/rules/test_history.py::test_a_reseal_rewarms_the_session_it_sealed_and_not_the_robots`, `::test_a_rewarm_after_a_reseal_reprefills_only_the_new_block` |
| **D-E2** | A turn that makes two Tier A requests could re-emit the whole of the first request's text. **Not the pacing path**, which E.13.2 already suspected and this pass confirmed from the ledger: run `r0e8387b6a4c6`'s two rows are `prompt 17571 / completion 177 / finish_reason "tool_calls"` and `prompt 17822 / completion 41 / "stop"`, with a `brain.tools.memory` `remember_fact` row between them. It is the **tool loop**: request 1 answered and called a tool, the tool ran, and request 2 wrote the same answer again. The assistant message the loop appends already carries the pre-tool text to prevent exactly this (`_assistant_tool_message`, carried verbatim from `cortex_resident.py:168-172`, "preserved, or the model re-says it and the user hears it twice") — a prompt-side mitigation the model is free to ignore, and did | `_EchoGuard` (`engine.py:228`), armed on every CONTINUATION request — the post-tool pass (`engine.py:1134`) and the hold path's request 2 (`engine.py:1469`) — and applied in `_consume` (`engine.py:1641`). It suppresses **only** a literal re-say of text this run has already emitted; the first delta that diverges releases everything held, unchanged | `tests/rules/test_run_engine.py::test_a_post_tool_request_that_re_says_the_reply_says_it_once` (the live shape), `::test_a_post_tool_request_that_re_says_it_and_goes_on_keeps_the_rest`, `::test_an_ordinary_post_tool_continuation_is_untouched`, `::test_the_first_request_of_a_turn_is_never_guarded`; `tests/rules/test_decode_pacing.py::test_a_continuation_that_re_says_the_clause_is_spoken_once`, `::test_an_ordinary_hold_continuation_is_byte_identical` |
| **D-E3** | The startup warm built the robot session's region for the first time in the process **from inside the warm**. A region that has never been sealed `needs_reseal` by definition, so the warm ran on an unsealed region, `build` signalled the reseed from within it, and the reseal that followed re-warmed the same prefix again | `warm_prefix(seal_first=True)` — seal, then warm, once (`app.py:856`, `:965`, `_seal_before_warm` at `:1019`) | `tests/rules/test_history.py::test_the_startup_warm_seals_first_and_warms_once`, `::test_the_startup_warm_without_the_seal_is_what_D_E3_measured` (the before-picture, kept), `::test_the_pre_warm_seal_never_costs_the_start` |
| **D-E4** | `RunEngine._prepare_recall` never passed `session_id`, and `recall()` only used it to narrow `turns_fts` — the **vector** leg, which scores highest, took no session at all. The docstring said scoping "is not the default" against the rule it quotes | the scope is applied once over the merged hit set and covers every leg (`recall.py:320`, `_scope_to_session` at `:514`), and the turn path always passes the run's session (`engine.py:2242`) | `tests/rules/test_recall.py::test_the_vector_leg_is_scoped_to_the_session_too`, `::test_another_sessions_turn_never_reaches_the_block`, `::test_a_ledger_row_stamped_with_another_session_is_dropped`, `::test_a_ledger_row_that_belongs_to_no_session_survives_the_scope`; `tests/rules/test_turn_integration.py::test_recall_is_scoped_to_the_turns_own_session` |
| **D-E5** | `measure.py` read `/health.history`'s top-level body, which is `BRAIN_SESSION_ID`'s region; every history column of `00-` and `02-` therefore describes `reachy` | `region_of()` (`bench/13/history/measure.py:134`) finds the probe's own region in `others`, and every row uses it (`:283`) | the run itself: `03-ten-turns-after-fixes.txt` opens `history at start (history-probe): {}` beside `history at start (primary): ... "session": "reachy" ... 298 turns` |

Each of the four code fixes was checked the other way round as well: with the
fix reverted in place, the new tests fail with the defect's own signature
(`assert 'You asked me...' == 'You asked me...You asked me...'` for D-E2,
another session's row in the block for D-E4, two gateway requests for D-E3),
and they pass with it restored.

**What D-E2's guard does not do.** It is an emit-side backstop, not a cure: it
stops the robot saying the same words twice, and it does not stop the model
generating them, which still costs the continuation's tokens. It fires only on
a literal repeat of what has already been emitted, so a model that
*paraphrases* its pre-tool answer is untouched — and should be, because the
engine cannot tell a paraphrase from a new sentence. When it fires it writes
one additive `ledger` row, `{"event": "echo_suppressed", "run_id", "chars",
"tool_iterations", "requests"}`, `source='gateway'`; no existing row's shape
changed, which is why every exact-shape assertion on `tool_loop` and
`decode_pacing` still reads what it read.

**What D-E4's scope does not drop.** A `ledger` hit whose json carries no
`session_id` — a `perception` observation, a `scheduler` job — is kept: it is
something that happened in the room, not something a session said, and
dropping those would empty the leg on every turn. One stamped with a
*different* session goes.

#### E.14.2 The restart, and the warm

```
$ systemctl --user restart brain.service      # the only unit restarted, once
# 19:55:29.027Z; MainPID 1029455 -> 1078906, ActiveEnterTimestamp 19:55:29 UTC,
# NRestarts=0. tier-a-vllm, tier-b-vllm, tts-qwen3-vc, stt-nemo-speech: all on
# their pre-pass starts, none restarted.  bench/13/history/03-restart-and-warm.txt
```

The start's own line, which is the whole of D-E3 and D-E1 in one place:

```
19:55:30,238 brain.context.assembly: history: session reachy re-sealed (first)
    -- 298 turn(s), 0 block(s) -> 7, prefix 15680 -> 26656 tokens, 761 filler words
19:55:32,058 brain.app: context: prefix warm 2003 ms for session reachy
    (prompt 26863, cached 25088, 8 completion token(s), 7 tool spec(s) on the
     request, history 298 turn(s) / 7 block(s))
```

| the startup warm | 18:57:11Z (HEAD `2a08a7c`, now `723afa2`) | **19:55:29Z (E.14)** |
|---|---|---|
| calls | 2 | **1** |
| the seal | *during* the warm's own build, signalled from inside it | **before it**, `align_ms` **182** |
| warm 1 | 6.9 s, `cached 14112`, region UNSEALED | — |
| the reseal's re-warm | 6,708 ms, prompt 25,295, `cached 23520` | — |
| the one warm | — | **2,003 ms, prompt 26,863, `cached 25088`, uncached 1,775** |
| **total** | **13.7 s** | **2.0 s** |
| `/health` `warming` | ~8 s | **3.0 s** from the restart command (19:55:29.027Z → warm done 19:55:32,058), ExecStartPre barriers included |

**`uncached 1775` is the answer to "only the newly sealed block".** 1,568 of it
is the one block the seal added — the block no process has ever prefilled — and
207 is the warm's own tail. Everything below the previous seal, **25,088
tokens / 16 blocks**, was still in Tier A's prefix cache *across a brain
restart* (the tier was not restarted, and its cache does not know the brain
went away), so the warm re-prefilled one block and paid for one block. Against
the 402 ms of a fully-cached pre-Part-E warm, the cost of the history region on
a restart is now **one block, once**.

D-E1 measured live, on the reseal that happened during the ten turns:

```
/health.history_reseed, 19:56:51Z
  reseed: session_id "history-probe", reason "grew", 2 -> 3 blocks,
          prefix 18816 -> 20384, align_ms 178, throttled_s 25.8
  warm:   session "history-probe", history_turns 68, history_blocks 3,
          prompt 20622, cached 18816, ms 1910
```

`session "history-probe"` on the warm row is the fix. `cached 18816` is the
*old* seal (base + 2 blocks), so `uncached` is 1,806 = one 1,568-token block
plus 238 of tail: the re-warm re-prefilled the block the reseal had just added
and nothing else. Every one of the five reseals of the closing pass warmed
`reachy`'s 25k-token prompt instead (E.13.5).

#### E.14.3 The ten turns, re-run

```
$ uv run python bench/13/history/measure.py \
    --json bench/13/history/03-ten-turns-after-fixes.json \
    > bench/13/history/03-ten-turns-after-fixes.txt
# 2026-09-06T19:56:18Z .. 19:58:1xZ, session history-probe, exit 0
```

Same session as the closing pass, so the region continues where E.13 left it
rather than starting empty; that is what makes ten turns enough to cross a
boundary this time. The probe's first build in this process found **58 turns
and no seal** (`/health` had no `history-probe` entry until then), and the
reseal that followed sealed 60 turns into **2 blocks**, prefix 15,680 →
18,816, `align_ms` 279, re-warm 2,257 ms carrying `history-probe`. The history columns are now the
**probe's** (D-E5): the file opens `history at start (history-probe): {}` (no
region yet in this process) beside `history at start (primary): "session":
"reachy" ... 298 turns`, which is the two things E.13.2 could not tell apart.

| n | prompt | cached | uncached | Δcached | requests | ttft_ms | probe region (turns / tokens / blocks / reseeds) |
|---|---|---|---|---|---|---|---|
| 1 | 19067 | 17248 | 1819 | | 1 | 2371 | 60 / 2981 / 2 / 1 |
| 2 | 19173 | 17248 | 1925 | 0 | 1 | 1140 | 62 / 3045 / 2 / 1 |
| 3 | 19158 | 17248 | 1910 | 0 | 1 | 1119 | 64 / 3136 / 2 / 1 |
| 4 | 19250 | 18816 | 434 | **+1568** | 1 | 349 | 66 / 3180 / 2 / 1 |
| — | | | | | | | *the reseal, 19:56:51Z: 2 → 3 blocks, prefix 18,816 → 20,384, align 178 ms, re-warm 1,910 ms on `history-probe`* |
| 5 | 20765 | 20384 | 381 | **+1568** | 1 | 550 | 68 / 3002 / 3 / 2 |
| 6 | 20650 | 18816 | 1834 | −1568 | 1 | 1115 | 70 / 3104 / 3 / 2 |
| 7 | 20659 | 18816 | 1843 | 0 | 1 | 1126 | 72 / 3140 / 3 / 2 |
| 8 | 20850 | 18816 | 2034 | 0 | 1 | 1219 | 74 / 3150 / 3 / 2 |
| 9 | 20889 | 18816 | 2073 | 0 | 1 | 1221 | 76 / 3270 / 3 / 2 |
| 10 | 21026 | 18816 | 2210 | 0 | 1 | 1318 | 78 / 3477 / 3 / 2 |

`steps in cached_tokens: [1568, 1568, -1568]`, `every step a whole block of
1568: YES`, exit 0. **TTFT p50 1,133 ms** over the ten (min 349, max 2,371).

Every turn made **one** Tier A request. The `requests` column and the
per-request table printed blank in the run itself — the revision of the script
this run used matched the ledger with `json like '%"run_id": "r..."%'` and
`model_gateway` rows store their json double-encoded, so nothing matched; the
script now matches on the bare run id and the same query re-run against the
same rows is appended to the file as an addendum, and written into the JSON.
That is a bench-script bug found and fixed inside this pass, recorded here
rather than hidden by re-running the turns.

#### E.14.4 Twenty turns: `cached_tokens` never drops

```
$ uv run python bench/13/history/measure.py --turns 20 \
    --json bench/13/history/04-twenty-turns-after-fixes.json \
    > bench/13/history/04-twenty-turns-after-fixes.txt
# 2026-09-06T19:58:5xZ .. 20:03:2xZ, same session, exit 0
```

| n | prompt | cached | uncached | Δcached | requests | ttft_ms | blocks / reseeds |
|---|---|---|---|---|---|---|---|
| 1 | 21012 | 18816 | 2196 | | 1 | 1295 | 3 / 2 |
| 2 | 21039 | 18816 | 2223 | 0 | 1 | 1313 | 3 / 2 |
| 3 | 21020 | 18816 | 2204 | 0 | 1 | 1288 | 3 / 2 |
| 4 | 21094 | 18816 | 2278 | 0 | 1 | 1343 | 3 / 2 |
| 5 | 21136 | 18816 | 2320 | 0 | 1 | 1349 | 3 / 2 |
| 6 | 20977 | 18816 | 2161 | 0 | 1 | 1260 | 3 / 2 |
| 7 | 20986 | 18816 | 2170 | 0 | 1 | 1259 | 3 / 2 |
| 8 | 21177 | 18816 | 2361 | 0 | 1 | 1388 | 3 / 2 |
| 9 | 21221 | 18816 | 2405 | 0 | 1 | 1401 | 3 / 2 |
| 10 | 21291 | 18816 | 2475 | 0 | 1 | 1454 | 3 / 2 |
| 11 | 21292 | 20384 | 908 | **+1568** | 1 | 606 | 3 / 2 |
| 12 | 21144 | 20384 | 760 | 0 | 1 | 471 | 3 / 2 |
| 13 | 21356 | 20384 | 972 | 0 | 1 | 605 | 3 / 2 |
| 14 | 21370 | 20384 | 986 | 0 | 1 | 623 | 3 / 2 |
| — | | | | | | | *the reseal, 20:01:06Z: 3 → 4 blocks, prefix 20,384 → 21,952, align 231 ms, re-warm 2,136 ms on `history-probe`* |
| 15 | 21383 | 20384 | 999 | 0 | 1 | 1056 | 4 / 3 |
| 16 | 22191 | 20384 | 1807 | 0 | 1 | 1114 | 4 / 3 |
| 17 | 22403 | 20384 | 2019 | 0 | 1 | 1230 | 4 / 3 |
| 18 | 22417 | 20384 | 2033 | 0 | 1 | 1238 | 4 / 3 |
| 19 | 22458 | 20384 | 2074 | 0 | 1 | 1251 | 4 / 3 |
| 20 | 22310 | 20384 | 1926 | 0 | 1 | 1167 | 4 / 3 |

`steps in cached_tokens: [1568]`, `every step a whole block of 1568: YES`,
exit 0. TTFT p50 1,255 ms over the twenty. **Twenty turns, one step up of one
whole block, and not one drop.** That is the shape E.11 predicted and E.13
could not produce on a probe session.

#### E.14.5 The −1,568 drops, explained and answered

E.13.4 could not decide whether D-E1 caused the probe's oscillation. It did
not, and the two runs above say why.

**What E.13.2's turns 4 and 6 actually were.** `measure.py` prices a turn from
its `runs` row, which carries the turn's **last** Tier A request. Turns 3 and 5
of that run made two requests each, and the evidence is already in
`bench/13/live/16-cached-vs-region.txt`: request 3 (turn 3's first)
`prompt 17571 / cached 15680`, request 4 (turn 3's second)
`prompt 17822 / cached 17248`. The second request re-sends a prompt whose
region block its **own first request has just prefilled**, so it reports
`base + 1 block`; the next single-request turn has a region block that has
changed underneath it again and reports `base`. The "step" and the "drop" were
one two-request turn and the turn after it, not the cache misbehaving. This
pass's runs contain 30 turns and 30 requests, and the twenty-turn run has no
drop at all.

**What the ten-turn run's one drop is.** Turn 5 follows a reseal, and a
reseal's re-warm prefills the sealed region *including its filler* — so turn 5,
whose region has not changed since that warm, matches it exactly and reports
the whole seal, 20,384. Turn 6 has two more transcript lines in the region, the
last block's bytes therefore differ, and `cached` falls to the last boundary
the two prompts still share, 18,816. Both numbers are correct and the
difference is one whole block.

**So the rule, stated as this pass can now state it.** `cached_tokens` is the
largest whole number of blocks the turn's prompt shares with bytes already in
Tier A's prefix cache. Two things put bytes there, and they give the two values
seen:

* **the last block boundary below the end of the transcript**, which is the
  floor and the ordinary case: appending a line changes the block the
  transcript ends in and no block below it, so the turn before this one
  cached everything under that point and nothing above it;
* **the whole sealed prefix**, one block higher, when a reseal's re-warm has
  just sent *exactly* the bytes this turn is about to send — which needs the
  re-warm to land between two turns with no line appended in between. It did
  at ten-turn turn 5 (`cached 20384`, the seal); it did not at twenty-turn
  turn 15, where turn 15 was already in flight when the reseal fired, and
  that turn and every one after it read the floor instead.

Both values are multiples of 1,568 and the movement between them is one whole
block, which is what the script checks and what both runs report. On
`reachy`, whose transcript is thousands of tokens into a 7-block region, the
end-of-lines sits in the last block and `cached` holds at `seal − 1 block` for
the whole era (E.13.4's 23,520 against a 25,088 seal — the same arithmetic
seen from the other side). On a probe with a short transcript and a large
filler the same rule puts it at the base until the lines grow a block.

**D-E1 is not in that mechanism at all**, and the fix does not remove the
drop — it removes the *wrong warm*. What the fix bought is on the reseal rows:
all four reseals of this pass warmed the session they sealed and each
re-prefilled exactly one block.

#### E.14.6 The transcript: every follow-up, and every reply said once

The check is now in the script and is machine-checked per turn: the emitted
text (the `assistant_delta` frames, joined) against the persisted assistant
`turns` row, plus a doubling test over the reply itself. For all thirty turns
of both runs:

```
turns whose reply is doubled: none
turns whose emitted text differs from the persisted one: none
turns where the engine suppressed a re-say (D-E2's guard): none
```

The last line is the honest one: **no turn of this pass made a second Tier A
request**, so D-E2's guard never fired live. It is proved by test, and by the
retro-check that the same script's doubling detector returns `False` for the
closing pass's own `turns` row 420. A live sighting needs a turn that calls a
tool, which none of these thirty did.

The follow-ups, verbatim from `03-ten-turns-after-fixes.json`:

> **3. "What did I just ask you?"**
> "[EMOTION:curious] You just asked me the difference between a hexapod's
> tripod gait and its wave gait — the one I answered right before this."

Once. And **without** the sentence E.13.2 caught: no "before that, you asked if
I could tell which way you were facing", which was `turns` row 327 of task 12's
`restart-probe` session arriving through unscoped recall. That is D-E4 fixed,
on the exact turn that found it.

> **4. "Now tell me about the ripple gait, and say how it differs from the one
> you just described."**
> "[EMOTION:curious] The ripple gait moves the legs in a loose, rolling
> sequence — each leg lifts and places in turn, like a wave rolling around the
> body, rather than a strict fixed pattern. It differs from the wave gait I
> just described mainly in timing and rigidity: wave gait is a crisp,
> phase-locked pattern with predictable foot placement, while ripple gait is
> more fluid and adaptive, letting each leg respond to the others, which works
> better on uneven ground but is less precise."

> **6. "And the second one?"**
> "The second one was the ripple gait — you asked me to describe it and say how
> it differs from the wave gait."

Still the wrong antecedent — it was meant as the second of turn 5's three
kitchen questions — and still a model behaviour on a block that is
demonstrably present, exactly as E.13.2 recorded. Nothing in this pass touches
reference resolution.

> **7. "What is my name?"**
> "[EMOTION:happy] Ryan."

> **9. "Summarise everything I have asked you so far, one short line each."**
> "[EMOTION:curious] Here's the running tally, one line each: 1. What you'd
> just asked me (first round). 2. The ripple gait and how it differs from the
> wave gait. 3. Three kitchen questions: light on, kettle hot, window open.
> 4. "And the second one?" 5. What your name is. 6. What I'd do if my camera
> went blind mid-conversation. 7. Which of your questions I couldn't actually
> answer, and why. 8. Summarise everything you'd asked so far. 9. The
> blind-camera question again. 10. Your name again. […] 22. The blind-camera
> question again."

Twenty-two items, and they reach back **past the restart** into the same
session's pre-restart transcript: the region is rebuilt from the store's
`turns` rows scoped to the day boundary, so a brain restart does not cost the
conversation. That is the strongest single reading of the region in either
pass.

> **10. "Which of my questions have you not actually been able to answer, and
> why?"**
> "[EMOTION:thinking] The kitchen one, again — light, kettle, window. I can't
> see into the kitchen and have no sensors there, so all three would just be
> guesses. Everything else — the gaits, the recall questions, the blind-camera
> hypothetical — I could answer honestly from what I know or by naming the
> limit plainly."

#### E.14.7 D-E4, live, on a copy of the store

The unit tests are `tests/rules/test_recall.py` and
`tests/rules/test_turn_integration.py`. The live shape is
`bench/13/history/03-recall-scope-probe.txt`: a `sqlite3` backup of the running
store, read with the real `BAAI/bge-small-en-v1.5` embedder so the leaking leg
is the live one, queried both ways.

```
query='can you tell which way I am facing'  session_id=None
   turns#420 session='history-probe'  0.708
   turns#196 session='reachy'         0.675      <- another conversation
   turns#568 session='history-probe'  0.672
   ledger#1575 (session-stamped)      0.339      <- another conversation
   turns#441 session='reachy'         0.339      <- another conversation

query='can you tell which way I am facing'  session_id='history-probe'
   turns#420 session='history-probe'  0.708
   turns#568 session='history-probe'  0.672
```

The recall `ledger` rows of the ten-turn run all carry
`session_id: history-probe` and legs `vec, turns_fts, ledger_fts` with 2–5
hits, so the leg still answers: the scope narrowed recall, it did not switch
it off.

#### E.14.8 What this pass changed, and what it did not verify

| file | change |
|---|---|
| `brain/src/brain/app.py` | `warm_prefix(session_id=None, *, seal_first=False)`; `_seal_before_warm`; the startup warm seals first; the reseal warms the session it sealed |
| `brain/src/brain/turn/engine.py` | `_EchoGuard`, `_arm_echo` / `_disarm_echo`, the guard in `_consume`, the `echo_suppressed` ledger row; `_prepare_recall` passes `session_id` |
| `brain/src/brain/turn/turns.py` | `Run.echo`, `Run.echo_suppressed_chars` |
| `brain/src/brain/context/recall.py` | the session scope covers every leg (`_scope_to_session`, `_ledger_session`); the docstring now states the rule instead of declining it |
| `tests/rules/test_history.py` | five tests: D-E1 (two), D-E3 (three) |
| `tests/rules/test_run_engine.py` | four tests: D-E2's tool-loop shape, plus `Sink.reply()` |
| `tests/rules/test_decode_pacing.py` | two tests: D-E2 on the hold path |
| `tests/rules/test_recall.py` | four tests: D-E4 |
| `tests/rules/test_turn_integration.py` | one test: the engine passes the session |
| `bench/13/history/measure.py` | D-E5 (`region_of`); a `requests` column and a per-request table; the said-once check; a TTFT p50 line; the closing `/health.history` |
| `bench/13/history/03-*`, `04-*` | this pass's outputs. `00-` and `02-` are untouched |

`brain/src/brain/context/history.py`, `context/assembly.py` and `turn/pacing.py`
were read and not changed: none of the five defects is in them.

**Not verified.**

* **D-E2 has no live sighting after the fix.** Thirty turns, thirty single
  requests, so the guard never fired on this box. What would close it: one
  probe turn that provokes a tool call (the closing pass's did it by accident,
  through `remember_fact`) and an `echo_suppressed` ledger row behind it.
* **The ceiling still has not fired**, and `reachy` is now at **7 of 8 blocks**
  after one reseal at start, so `drop_to_ceiling` is one reseal away. Nothing
  in this pass exercised it live.
* **No spoken turn.** Ryan is not at the desk; the fourteen live robot turns of
  E.13.4 have no counterpart here, and the TTFT numbers below are harness
  numbers.
* **The 04:00 roll** is still shown only by query and by tests.
* The `warm` object on `/health.prefix_warm` is now whichever warm ran last,
  and after a probe's reseal that is a probe's — legible, because the row
  carries `session`, but it is no longer always the robot's.

## Acceptance

The brief's five, plus the ruling's Part E, item by item.

**1. "Part A's routes all exist and the OpenAPI-versus-contract test passes."
— met.** 21 routes over 20 paths, every row of
`docs/contracts/console-api.md`'s table built and answering, compared **both
ways, method-exact** against the app's own `openapi()` in
`tests/contract/test_console_api.py::test_the_openapi_document_matches_the_contract_route_list`.
47 tests in that file pass. Two routes were added to the contract additively
(`GET /api/knobs`, the `restart` robot action) and are recorded as differences
in Part A. Live on the running listener since Part B's restart, and again on
this pass's: `GET /api/health` with no header → **401**, with the bearer token →
**200** (`bench/13/live/20-console-after-history.txt`, 19:23:15Z).

**2. "Part B's five views work from a browser on the LAN with the token, with
screenshots in `bench/13/`." — met on the LAN address from this box; the
Windows-box half is Ryan's and is still open.** All six views (the five the
plan lists, plus the "Not yet" tab) rendered with content over both
`http://127.0.0.1:18792/console/` and `http://10.0.0.42:18792/console/`
(`bench/13/spa/25-lan-views.txt`, `26-loopback-views.txt`), screenshots
`bench/13/spa/screenshots/0-token-gate.png` … `6-notyet.png`, and a seventh
taken at the end of this pass with the history and preempt runs in it,
`7-live-after-history.png`. The token is never in the DOM, the document's URL,
the title, a cookie or `localStorage` — asserted in-page on every shot
(`bench/13/live/19-shots-report-after-history.json`); the one URL carrier is
the contract's own `GET /api/events?token=`, which `EventSource` forces and
`brain.app.install_token_masking` scrubs from every log line (Part B, "The
token"). What is still open: Ryan
opening it from the Windows box, the load time from there, and his answer to
"what is missing that you would use daily".

**3. "Part C's counts and the carried-failing list are in the results file." —
met.** Part C: the port inventory (RRRobot file → carried / re-derived /
dropped, with the deciding document named for every re-derivation), the counts
(157 tests in 11 files), and the carried-failing list — five
`xfail(strict=True)` tests, each with its RRRobot source, the assertion it
carries and why it failed here. Four were then ruled on and fixed (Part C
fixes, rulings 1–4), leaving **156 passed / 1 xfail**, and the fifth's rule is
written into `docs/rules/brain-core.md` section 4 for the wake split to bring.

**4. "Part D's gate statement is written, item by item." — met.** Part D above:
five items, three hold, TTFT is **not called** (1,439 ms p50 live with the new
history region, against a 1.5 s bar and a 1,204 ms task-12 number measured
without one), and the integrations item holds only in its "gone when
unreachable" half. Each not-holding item says what would close it.

**5. "`make test` and `make lint` clean." — met at HEAD, and not re-run in this
pass.** `bench/13/00-lint-test-full.txt`, 2026-09-06T18:54:48Z: `ruff check .`
→ "All checks passed!", `pytest` → **1,369 passed, 1 xfailed** in 31.94 s. The
xfail is ruling 5's. Nothing in the tree changed after that record except files
under `bench/13/` (this pass's scripts and outputs) and this results file;
`uv run ruff check bench/13/live bench/13/preempt` passes.

**6. Part E, as the ruling put it: "ten harness turns showing `cached_tokens`
stepping up by 1,568 as the history grows, and the transcript proving the robot
answers a follow-up that depends on the previous turn." — met, with one
qualification.**

* *The step*: every change in `cached_tokens` in both measurement runs is a
  whole multiple of 1,568 (the script's own check, exit 0, `[1568, -1568, 1568,
  -1568]` and `[1568, -1568, 1568]`). On the robot's own session, which is the
  one the rule is for, it is exactly the predicted shape: **23,520 → 25,088 →
  26,656**, two steps of one block, at the two reseals, flat in between while
  the transcript grew (E.13.4). The qualification: on a *probe* session
  `cached_tokens` oscillates between two adjacent block counts rather than
  holding, and that is not explained (E.13.4, defect D-E1).
* *The crossing*: ten turns grew the probe's region to a fifth of a block, so
  the run was extended to twenty as E.11 allows; the transcript crossed at turn
  10 and the reseal took the region 1 → 2 blocks with a ledger row and a
  `+1,059`-token step in the prompt (E.13.3).
* *The transcript*: turns 3, 6, 7, 9 and 10 are all answered from the region —
  the name from eleven lines back, the seven-item summary of the whole
  conversation, "what did I just ask you" — verbatim in E.13.2. One of the six,
  "and the second one?", resolves to the wrong antecedent, which is a model
  behaviour on a block that is demonstrably present.
* Three defects were found doing it (D-E1 the reseal's warm session, D-E2 a
  two-request turn saying its reply twice, D-E3 the 13.7 s warm after a restart)
  and are recorded in E.13.11 rather than fixed: this pass changed no code.

**What this task did not do, in one place.** No spoken turns (Ryan absent). No
live preempt (no wire path below priority 100 — E.13.7). No live ceiling drop
and no live 04:00 roll (E.13.10). No integration ever reached (no credentials).
No robot action through the console API, and no `mic_feed` on `reachy`: the
robot's fourteen turns in this window are the room's own, not this pass's.

### Appended 2026-09-06 after E.14 (the fix pass, one restart, MainPID 1078906)

Append-only. Item 6's qualification is now answered and item 5 is re-measured;
nothing above is withdrawn.

**7. The five defects E.13.11 filed are fixed, each with a test — new.** D-E1
(a reseal warmed `BRAIN_SESSION_ID`'s region, not the one it sealed), D-E2 (a
two-request turn re-emitted its whole reply — the tool loop, diagnosed from run
`r0e8387b6a4c6`'s two ledger rows, not the pacing path), D-E3 (the startup warm
cost 13.7 s over two calls), D-E4 (recall was cross-session against the rule it
quotes) and D-E5 (`measure.py` read the wrong session's `/health.history`).
Sixteen new tests across five files, each checked to FAIL with its fix reverted
and pass with it restored (E.14.1).

**Item 6's qualification is answered.** E.13's "on a *probe* session
`cached_tokens` oscillates between two adjacent block counts rather than
holding, and that is not explained" — it is explained (E.14.5) and it is gone
from the measurement. The oscillation was `measure.py` pricing a turn from its
**last** Tier A request: a two-request turn's second request hits the region
block its own first request has just prefilled. **Twenty turns on this HEAD,
twenty single requests, one step up of exactly 1,568 and not one drop**
(`bench/13/history/04-twenty-turns-after-fixes.txt`). The ten-turn rerun steps
+1,568 twice and drops once, on the turn after a reseal's re-warm, for the
structural reason E.14.5 states; every movement in both runs is a whole block,
and both scripts exit 0. D-E1 was **not** the cause of the drops — the fix does
not remove them, it removes the wrong warm.

**5, re-run.** `make test` → **1,385 passed, 1 xfailed** in 31.99 s (was 1,369
passed / 1 xfailed; +16 tests, all this pass's). `make lint` → `ruff check .`,
**All checks passed!**. The single xfail is still ruling 5's
`tests/golden/test_structural_silence.py:286`.

**The one restart, and what it cost.** `systemctl --user restart brain.service`
at 19:55:29.027Z, MainPID 1029455 → **1078906**, `NRestarts=0`; the four engine
units untouched; the unmodified `rrrobot 0.2.562` reconnected 1.0 s later. The
startup warm went from **13.7 s over two calls** to **2,003 ms over one**, with
`cached 25088` of `prompt 26863` — one block re-prefilled, which is the whole
of the history region's cost on a restart.

**What is still open, unchanged or newly named.** Ryan's ten spoken turns and
the release-arm TTFT re-run (D.4, D.7); Home Assistant credentials (D.5); the
ceiling drop and the live 04:00 roll (E.13.10 items 3 and 4); and one new one —
**D-E2's guard has no live sighting**, because no turn of this pass made a
second Tier A request (E.14.6, E.14.8).
