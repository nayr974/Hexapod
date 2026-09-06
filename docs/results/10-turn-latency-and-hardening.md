# Task 10 results: turn latency and hardening

Brief: `docs/tasks/10-turn-latency-and-hardening.md`. Box `gx10-1` (DGX OS,
Ubuntu 24.04 arm64, NVIDIA GB10), 2026-09-06. Raw output, scripts and logs are
under `bench/10/`.

The parts below were written in parallel, each by the agent that did it.
**Append to your own section; do not rewrite someone else's.**

## Part A: defects and records

### A1: `system_context` merged into the leading system message

Written by the A1/A3 agent, 2026-09-06 08:12–08:20 UTC. Code:
`brain/src/brain/context/assembly.py`, `brain/src/brain/turn/engine.py`.
Raw output: `bench/10/partA/01-system-context-live.txt`; the client is
`bench/10/partA/system_context_client.py`, the Tier A probe is
`bench/10/partA/tier-a-shapes.sh`.

**The defect.** Task 09 Part D.5 / finding 10: `engine.py:562-564` appended
`system_context` as a *trailing* `system` message, and Qwen3's chat template
refuses a system message that is not first. Tier A answered
`HTTP 400 {"error":{"message":"System message must be at the beginning."...}}`
in 6–14 ms and the turn died. It cost two of task 09's nine spoken turns, both
barge-ins — which is precisely when the Pi attaches a directive
(`AudioCoordinator._compose_system_context`).

**The merge.** The directive now joins the **first** system message as a
delimited final section, appended *after* the aligned prefix text:

```
<AGENTS/SOUL/TOOLS/IDENTITY/USER + block-alignment filler>   <- the cached prefix
\n\n--- system_context ---\n<directive>                       <- the per-turn section
```

Three properties, and each is why it is shaped this way:

1. **One system message, and it is first.** `apply_system_context` appends to
   the first `system` message it finds, or inserts one at the head when there
   is none (`RunEngine._request_for` with no assembler). It never appends a
   `system` turn, so the template's rule cannot be broken again.
2. **The prefix cache survives.** The section goes after the whole aligned
   prefix, so every byte — and therefore every cached block — below it is
   unchanged. Measured, not assumed: see the live run below.
3. **It costs tail, not prefix.** `system_context` is a slot of the volatile
   tail (`ContextAssembler.build`), counted in `tail_tokens` against the
   500-token budget and trimmed with the rest. It is placed **last** in the
   slot list, so of the protected slots it gives ground first: the user's own
   words outrank a directive about them, and the clock still goes last of all
   (`docs/rules/brain-core.md` section 8, `fit_tail`'s reason). `prefix_tokens`
   is unchanged by a directive of any size.

The wire is untouched: `chat.send.system_context` is carried exactly as
`docs/contracts/body-protocol-v1.md` 3.1 specifies, the Pi needs no edit, and
the contract now records that how it reaches the model is the brain's business
(the note added under 3.1).

**The two shapes at live Tier A** (`bench/10/partA/tier-a-shapes.sh`,
vLLM 0.28.0, 08:14 UTC):

| shape | result |
|---|---|
| `[system(prefix), user, system(directive)]` — the old code | **HTTP 400**, `"System message must be at the beginning."` |
| `[system(prefix + `--- system_context ---` + directive), user]` — now | **HTTP 200**, a reply |

So the failure reproduces on demand and the fix is the thing that clears it.

**The live turn.** A dev brain on `127.0.0.1:8095` with its own store
(`bench/10/partA/dev.sqlite`), voice off, `brain.service` untouched:

```
BRAIN_PORT=8095 BRAIN_HOST=127.0.0.1 BRAIN_STORE_PATH=bench/10/partA/dev.sqlite \
BRAIN_PROMPTS_ROOT=prompts BRAIN_STORE_SOCKET= BRAIN_VOICE_ENABLED=0 uv run brain
uv run python bench/10/partA/system_context_client.py --port 8095 \
    --store bench/10/partA/dev.sqlite
```

The `system_context` is the Pi's own wording — `_render_directive`'s barge-in
paragraph (`~/Repos/RRRobot/robot/src/rrrobot/audio_coordinator.py:1978-1998`)
behind the standing body-context prompt, joined the way
`_compose_system_context` joins them — 406 chars, i.e. the exact shape that
produced the 400 in task 09.

| | |
|---|---|
| frames | `user_message_ack`, `user_message`, 17 × `assistant_delta`, one `run_state` |
| terminal | `{"state": "final", "reason": ""}` — **not `error`** |
| TTFT / total | 0.281 s / 1.792 s |
| Tier A | **200**: the run's `ledger` row has `error: null`, `finish_reason: "stop"` and a usage block (a non-200 writes the `EngineError` text, as task 09's did) |
| `prompt_tokens` | 14,548 |
| **`cached_tokens`** | **14,112** — the same count every task 09 turn reported after the first (finding 11), and the same the warm turn in this very process reported before it. **The prefix cache survived the merge.** |
| persisted? | zero `turns` rows contain the directive (contract 3.1, "never persisted") |
| the reply | "Let me check what I actually said — I don't want to guess at it." — a reply to a barge-in, so the model did read the section |

The 110-token gap between the warm turn's 14,438 prompt tokens and this turn's
14,548 is the directive plus the longer user text, all of it above the cached
blocks.

**Tests.**

* `tests/rules/test_context.py::test_system_context_is_one_system_message_ending_in_the_delimited_section`
  — exactly one system message, it ends with the delimited section, the bytes
  before it are the aligned prefix unchanged, the user message is untouched,
  `prefix_tokens` is unchanged and `tail_tokens` grows by exactly the
  directive's tokens.
* `tests/rules/test_context.py::test_an_oversized_system_context_is_cut_to_the_tail_budget`
  — a 900-word directive: the tail still fits 500 tokens, the user's words and
  the clock survive, the directive is the slot that was cut.
* `tests/rules/test_context.py::test_an_empty_system_context_changes_nothing`
  and `::test_apply_system_context_never_adds_a_second_system_turn`.
* `tests/contract/test_body_protocol_v1.py::test_system_context_rides_the_leading_system_message`
  — end to end over `/robot` with a real `ContextAssembler`: the frames the Pi
  sees are the contract's, the request has one system message, and the
  directive is in it and not in the store.
* `tests/rules/test_run_engine.py::test_the_gateway_request_carries_the_turn`
  updated: the assembler-less path also produces one leading system message.

### A2: the per-turn gateway record, and the TTS-only socket's STT session

Written by the A2/A5 agent, 2026-09-06 08:20-09:05 UTC. Code:
`brain/src/brain/gateway_voice/{marks,session,server,__init__}.py`. Instrument
and queries: `bench/10/turn_chain.py`, `bench/10/README.md` ("Part A.2").

Two defects in one place, both from `bench/09/partD/SUMMARY.md`: the gateway's
per-turn marks went nowhere ("`VoiceSession.marks` is written and never read …
The brief's 'first audio sent, last audio sent' line depends on a dict that
goes nowhere"), and every socket opened a NeMo-Speech session whether or not it
was a microphone. Both are fixed in `brain/src/brain/gateway_voice/`; nothing
outside that package changed, and `brain/app.py` was not touched.

#### (a) One `ledger` row per turn

`brain/src/brain/gateway_voice/marks.py` (new) builds the row;
`session.py` writes it; `server.py` finds the sink. The row is `ledger`,
`source='gateway'`, `json.event='turn_marks'`, `writer='brain.gateway_voice'`.
`runs` has a fixed column list and no `json` column (`docs/contracts/store.md`),
so this is the same argument `brain/turn/engine.py:_record_stripped_cues`
already makes for its row — no migration, and `select json from ledger where
source='gateway'` is the whole query surface.

**The payload** (`bench/10/README.md` has a full example):

| field | what |
|---|---|
| `event` | `turn_marks` |
| `run_id`, `session_id`, `client_msg_id` | the run this turn became; null on a socket that never saw one |
| `socket_id` | 8 hex per connection — the Pi opens one socket per reply (contract 2.3), so rows have to be told apart |
| `reason` | `audio_end` \| `final` \| `rejected` \| `aborted` \| `error` \| `tts_cancel` \| `barge_in` \| `closed` |
| `drive` | whether this socket drove the turn (`?drive=1`) |
| `anchor`, `anchor_ts` | which end-of-speech anchor was used, and its UTC wall clock |
| `transcript_chars`, `transcript_words` | the turn's transcript length |
| `pcm_bytes`, `pcm_seconds`, `sample_rate` | PCM actually handed to `send_bytes`, and its seconds at 24 kHz |
| `marks_ms` | every mark, in ms relative to the anchor |
| `chain` | ten derived spans in ms, null-safe at both ends |

**The marks are the eight the session already collected**, by their own names —
`first_partial`, `commit`, `final`, `submit` (the `chat.send`), `first_delta`
(TTFT), `first_clause` (the first TTS request), `first_audio` (the first PCM
frame sent to the Pi), `last_audio` — plus a ninth, `speech_end`, added here
because the brief asks for **both** end-of-speech anchors:

* `anchor='speech_end'` — the VAD's `speech_end` event less the silence it had
  to hear before it would call the speech over. The true end of speech, and it
  exists only when VAD is running. `turn_end.py:355-372` already logged exactly
  this quantity on the audio clock; the session now also marks it on the wall.
* `anchor='commit'` — the endpointer's commit, which is end of speech **plus**
  the hold (0.35 s in service). Task 09 built its EOS column by subtracting
  that hold from the commit line by hand; a `commit`-anchored row is short by
  exactly it, and the row says which anchor it used so the two are never
  averaged together by accident.

**The timebase.** `time.monotonic()` means nothing outside the process that
took it, so the row stores marks as milliseconds relative to the anchor plus
one wall-clock `anchor_ts` derived from the same instant on both clocks. That
stamp is what joins a row to the robot's journal, which is where the playback
side of task 09's table came from.

**When it is written.** On the driven path: when the turn's audio ends — the
run's terminal frame has been handled **and** the clause queue is empty **and**
no clause is in flight, whichever of those happens last. Otherwise on abort
(`aborted`/`error`), on `tts_cancel`, on barge-in, and on close, each with the
marks that exist; a mark the turn never reached is absent from `marks_ms` and
null in `chain`, so an aborted turn writes a row rather than nothing. A socket
that carried neither a turn nor audio writes nothing at all. The write is
wrapped: a missing or wedged store logs and never fails a turn.

**Two sockets, two rows, on the deployed topology.** Contract 2.3 is not
negotiable from this side: the Pi keeps one microphone socket and opens a new
socket per TTS reply, so no single session sees the whole chain unless the
socket is driving. The microphone socket's row carries end of speech, first
partial, commit and final (`reason='final'`, no run id); the reply socket's row
carries first audio sent, last audio sent and `pcm_bytes` (`reason='closed'`,
because closing is how the Pi ends a reply — the same event task 09 used as its
"last audio sent" column). They join on `anchor_ts`. A `?drive=1` socket — what
Part C.3's harness uses — carries all of it in one row.

**The wiring, and why `app.py` is untouched.** `mount_voice(..., ledger=...)`
takes a callable; left unset it is derived from the run engine's store
(`getattr(engine, "store", None)`), which the run engine already exposes and
already writes its own `ledger` rows through. So the gateway needs no second
wiring and no edit to `brain/app.py`. `store_marks_sink` hands the store a
**dict**, never a pre-serialised string, because the store owns the
`ledger.json` encoding in both directions (`store.py`, `_JSON_COLUMNS`) — that
is what keeps `json_extract` working on the column.

**The instrument.** `bench/10/README.md` carries the two queries: the per-turn
chain, and the p50/p95 of end of speech → first TTS request and end of speech →
first audio sent (nearest rank, as a window function, since SQLite has no
percentile). Both were run against a generated store, not just written down.
`bench/10/turn_chain.py` is the same two queries with the formatting done —
stdlib `sqlite3` only, opened `mode=ro` so it is safe against the live brain's
file:

```
python3 bench/10/turn_chain.py                          # ~/.local/share/hexapod/hexapod.db
python3 bench/10/turn_chain.py path/to/hexapod.db --turns-only --limit 10
python3 bench/10/turn_chain.py --since 2026-09-07 --session reachy --csv rows.csv
```

It prints one line per turn (end of speech, anchor, run, reason, chars, and the
chain in seconds) and then n / p50 / p95 / min / max for eos→final, eos→first
TTS request, eos→first audio sent and the audio span, naming which anchors are
in the set it summarised. That is Part C.3's and Part D's instrument; against
the live store it currently prints "no turn_marks rows matched", because the
brain has not been restarted (Part B owns the restart).

#### (b) No STT session for a socket that only carries TTS

Cortex opened the recognizer at `accept()` (`realtime.py:599-608`) and this
module copied it, so **every** socket opened one — including the Pi's per-reply
TTS socket, which never sends a binary frame. That is a real WebSocket to
`stt-nemo-speech.service`, a `session.update`, and a server-side session, once
per reply, that nothing ever read.

**There is no role signal to pre-open on, and the contract is explicit about
why.** Section 1: "There is no session hello, no version negotiation, no
session configuration message, and no message that declares the audio format in
either direction. The first thing either side sends is payload." The Pi builds
both sockets' URLs through the same `_realtime_url()`
(`robot/src/rrrobot/voice/cortex_client.py:67-74`), token in the header and
again as `?token=`, with no other parameter, so the two are byte-identical at
the handshake. The role is knowable only from the first payload. So the open is
deferred to the first binary frame that survives the contract's two guards
(odd byte dropped, empty frame ignored); a socket that only ever sends `tts`
frames never opens one.

**What it costs the microphone: nothing measurable, and the pre-open
alternative was considered and is not needed.** The Pi streams 32 ms PortAudio
blocks continuously from the moment the socket is up, and sends 20 ms of zeros
as a keepalive when it has nothing else (contract 2.1), so the open happens on
a frame of **silence** within ~32 ms of connect — seconds to minutes before
anyone speaks. First-partial latency is measured from speech, by which time the
open finished long ago; the microphone socket's behaviour is otherwise
identical, byte for byte, since the same frame that triggers the open is pushed
to the engine after it (nothing is dropped). The only case that could cost
anything is a socket that connects mid-word, where the loopback
`websockets.connect` plus one `session.update` delays the first frames' `push`
— for a socket that has just reconnected, which already loses the audio
captured while it was down (contract 3, "Audio captured while reconnecting is
lost"). If a future client does declare its role at the handshake, pre-opening
on that signal is a two-line change in `_ensure_stt`'s caller; today there is
no such signal to read.

**What moves with it.** The `engine_unavailable` + close `4502` answer of
contract 3.1 is unchanged in content and arrives one frame later, sent by the
session and closed by the server loop off `session.close_code`; one attempt per
socket, not retried per frame. A socket that only carries TTS never learns the
recognizer is down, which is correct — it does not need it. The deviation from
the contract's letter is recorded in `server.py`'s module docstring and in
`VoiceSession.start`'s, next to the reasoning; `docs/contracts/voice-protocol-v1.md`
is an extraction of the RRRobot code as it stands and was not edited.

#### Tests

`make test`: **341 passed** (up from 303 + the other agents' additions), `make
lint` clean.

| test | file | what it holds |
|---|---|---|
| `test_a_stubbed_turn_writes_one_turn_marks_row` | `tests/test_turn_marks.py` | presence: exactly one row, `source='gateway'`, `writer='brain.gateway_voice'`, `reason='audio_end'` — not one per clause or per delta |
| `test_the_row_carries_the_marks_the_run_and_the_pcm` | " | shape: every mark by name, run id, session id, transcript length, `pcm_bytes` even and `pcm_seconds` = bytes / 48000 |
| `test_the_chain_the_bench_script_reads_is_monotonic` | " | eos → final → first TTS request → first audio, all present and in order |
| `test_the_published_sql_finds_the_row` | " | `bench/10/README.md`'s `json_extract` query, run through raw `sqlite3` |
| `test_a_tts_only_socket_records_its_audio_and_writes_no_transcript` | " | the per-reply socket's row: audio and bytes, no run, no transcript, `reason='closed'` — and `stt.streams == []` |
| `test_a_cancelled_reply_still_writes_the_row_it_has` | " | "on abort/cancel with what exists": `tts_cancel` mid-clause writes the row, missing marks null |
| `test_a_socket_that_carried_nothing_writes_nothing` | " | a connect and a disconnect is not a turn |
| `test_the_vad_anchor_wins_and_the_wall_clock_is_derived_from_it` | " | the builder: `speech_end` beats `commit`, and `anchor_ts` is the monotonic mark carried onto the wall clock |
| `test_the_commit_anchor_is_the_fallback_and_says_so` | " | no VAD → `anchor='commit'`, and the row says so |
| `test_a_tts_only_socket_opens_no_stt_session` | `tests/contract/test_voice_protocol_v1.py` | (b): a socket that speaks and never listens opens no recognizer |
| `test_a_microphone_socket_opens_its_stt_session_on_the_first_frame` | " | (b): one frame opens it, once, and the partial still comes back |
| `test_one_stt_session_is_opened_per_socket` | " | amended: one per microphone socket, still exactly one |
| `test_an_unreachable_stt_engine_is_engine_unavailable_then_4502` | " | amended: same error, same close code, one frame later |
| `test_the_pi_topology_one_stt_socket_and_a_separate_tts_socket` | " | amended: the two-socket topology now costs **one** STT session, not two |

Files: `brain/src/brain/gateway_voice/marks.py` (new), `session.py`,
`server.py`, `__init__.py`; `tests/test_turn_marks.py` (new),
`tests/contract/test_voice_protocol_v1.py`; `bench/10/turn_chain.py`,
`bench/10/README.md`.

### A3: the prefix warm at brain start

Written by the A1/A3 agent, 2026-09-06 08:14–08:20 UTC. Code:
`brain/src/brain/app.py` (`Brain.warm_prefix`, `Brain.health`, the
`prefix_warm` config). Raw output: `bench/10/partA/03-prefix-warm.txt`;
scripts `bench/10/partA/warm_cold_start.sh` and
`bench/10/partA/warm_cold_cache.sh`.

**Why.** Task 09 finding 11: "a cold prefix costs 6.6 s on the first turn
after a brain restart — `cached 0` on turn 1 against `cached 14112` on every
turn after it." The brain now spends that turn on itself instead of on a
person.

**What it does.** After the startup alignment, one synthetic turn built by the
assembler itself — so what Tier A caches is the aligned prefix a real turn
sends — user text `"Say ok."`, `max_tokens` 8, priority 0, thinking off, tier
a, tags `{"consumer": "warm"}`. Straight at the gateway: no run, no session,
no `turns` row, no frame to the robot; the gateway's ledger row is the only
trace, and `consumer=warm` is what tells it from a real turn in SQL. It is
spawned on the ASGI lifespan's *startup*, so the listener is already up while
it runs and the state is observable: `/health` answers **200** with
`status: "warming"` throughout, and `status: "ok"` with a `prefix_warm` block
(`ms`, `prompt_tokens`, `cached_tokens`, `completion_tokens`) once it is done.
The HTTP status never changes, deliberately: both `ExecStartPre` barriers in
`deploy/brain.service` and everything else on this box is a bare
`curl -sf .../health`, so a 503 would turn a warm-up into a start failure.
Readiness is a field. A tier that is down does not hold the brain unready —
the failure is logged, `ready` is set anyway, and the next real turn pays what
task 09 measured.

Knobs: **`BRAIN_PREFIX_WARM`** (default on; `0`/`false`/`off` disables it —
this is the setting for tests) and `BRAIN_PREFIX_WARM_MAX_TOKENS` (default 8).

**What it adds to cold start.** `/health` polled at 20 Hz from a t0 taken the
instant before `uv run brain` execs; a dev brain on `:8095` with its own store
and voice off, three runs each way (`bash bench/10/partA/warm_cold_start.sh 3`):

| `BRAIN_PREFIX_WARM` | first 200 (listener up) | `status: ok` (ready) | the warm turn |
|---|---|---|---|
| 1 | 0.380 / 0.379 / 0.358 s | 0.711 / 0.640 / 0.682 s | 326 / 322 / 327 ms |
| 0 | 0.366 / 0.373 / 0.363 s | 0.367 / 0.374 / 0.364 s | — |
| median delta | +0.007 s | **+0.308 s** | |

**But that is the warm-cache case, and it says so.** `brain.service` runs on
this box with the same `prompts/`, so Tier A's prefix cache already held this
prefix and the dev brain's warm turn hit it: `cached 14112` on the first
request of a fresh process. That is the ordinary case for restarting the brain
on a live box, and **0.31 s** is the honest cost there.

The case the warm exists for is a cold cache — a Tier A restart, an eviction,
an edited `prompts/`. Evicting Tier A's cache would have disturbed the running
brain, so each run below got its own prompts root (`prompts/` copied with a
unique marker appended to `AGENTS.md`), which is the same cache miss without
touching anything else (`bash bench/10/partA/warm_cold_cache.sh 2`):

| | ready | the warm turn |
|---|---|---|
| cold prefix, run 1 | 4.427 s | 4,037 ms (prompt 14,438, cached 6,272) |
| cold prefix, run 2 | 4.370 s | 4,034 ms (prompt 14,438, cached 6,272) |

(`cached 6272` rather than 0 because the marker sits early in `AGENTS.md`, so
the blocks above it still match; the ~8,000 tokens below it are prefilled for
real, and that is what the 4 s buys.)

`/health` through one of those starts, at 2.3 Hz:

```
+0.418 s  {"status": "warming", "prefix_warm": null, "prefix_tokens": 14400}
   ... nine more `warming` probes ...
+4.799 s  {"status": "ok", "prefix_warm": {"ran": true, "ok": true, "max_tokens": 8,
           "prompt_tokens": 14438, "cached_tokens": 6272, "completion_tokens": 8,
           "ms": 4371}, "prefix_tokens": 14400}
```

**So: the warm costs 0.31 s when Tier A already holds the prefix and about
4.0 s when it does not — and in the cold case those seconds are not new work,
they are task 09's 6.6 s first turn moved off the person and onto the
start-up.** The socket starts accepting at the same 0.37 s either way, and
every `ExecStartPre` in `deploy/brain.service` still passes on its first probe
because `/health` is 200 while `warming`.

**Tests.** `tests/test_prefix_warm.py`:
`test_the_knob_defaults_on_and_zero_turns_it_off`,
`test_health_says_warming_until_the_warm_turn_finishes`,
`test_the_warm_turn_is_one_short_priority_zero_turn_on_the_prefix` (one
request, tier a, priority 0, thinking off, `max_tokens` 8,
`tags={"consumer":"warm"}`, the assembler's own messages, and the health flip),
`test_a_tier_that_is_down_still_leaves_the_brain_ready`,
`test_the_knob_off_means_ready_from_the_first_health_probe`.

### A4: the rollback race, fixed in both tools and re-tested for real

Written by the A4 agent, 2026-09-06 08:05–08:20 UTC. Code:
`body/deploy/daemon_api.py` (new), `body/deploy/_common.py`,
`body/deploy/robot_rollback.py`, `body/deploy/robot_deploy.py`,
`body/deploy/README.md`. Tests: `tests/deploy/test_daemon_api.py`.
Raw record: **`bench/10/partA/04-rollback-retest.txt`**.

**The defect.** Task 09 finding 17 / `bench/09/partD/05-rollback.txt` §5c:
`robot_rollback.py`'s start-app POST fired ~1 s after `systemctl restart
reachy-mini-daemon` returned, and the daemon's HTTP server needs ~12 s. The
POST went into a closed port, `curl` reported **HTTP 000**, `check=False`
swallowed it, and `make robot-rollback` exited 0 having left the robot with
**no app running**. `robot_deploy.py` had no start-app step at all, so a
deploy left the app down too — every real POST in the task 09 record was
hand-issued from a wrapper that waited for the daemon first.

**The fix: `body/deploy/daemon_api.py`.** One module, used by both tools, so
they cannot drift. Three bounded phases, each with a knob:

| phase | route | knob | default | on failure |
|---|---|---|---|---|
| 1. wait for the daemon | `GET /api/daemon/status`, every `--poll-interval` | `--daemon-timeout` | 60 s | exit non-zero, **and do not POST** |
| 2. start the app | `POST /api/apps/start-app/rrrobot`, **once** | — | — | non-2xx is fatal |
| 3. wait for the app | `GET /api/apps/current-app-status` until `state == "running"` | `--app-timeout` | 90 s | exit non-zero with the states seen; `state == "error"` fails immediately quoting the daemon's `error` field, masked |

`--poll-interval` (default 1 s) sets both gaps. `--skip-start-app` is retained
and now exists on **both** tools; `--dry-run` prints the three steps and makes
no request. On the deploy, `--skip-daemon-restart` also skips start-app —
nothing took the app down, so nothing needs starting, and the tool now says
that the still-running process holds the *old* code.

`/api/daemon/status` is the liveness probe, not `current-app-status`:
`bench/07/partB/endpoints.md` §4 lists the daemon's read-only routes, and
`current-app-status` answers the JSON literal `null` when no app is loaded,
which is indistinguishable from "server not up yet" except by the transport
error. `/api/daemon/status` answers a body the instant uvicorn is listening;
verified read-only before any change (`HTTP 200`, `{"type":"daemon_status",
…,"version":"1.10.0"}`). `/api/status` and `/health` are both 404 on this
daemon. Neither polled route makes the robot act.

Two supporting changes. `UrllibTransport` replaces the `curl` subprocess —
stdlib only, like the rest of `body/deploy/`, and it can tell a connection
refusal (keep polling) from a 500 (stop), which curl's exit code cannot
without parsing. `_common.mask_text()` masks secret-looking values *inside
free text* by name, the same task 09 Part A.2 rule `mask()` applies to a known
key (`?token=abc` → `?token=<masked:3 chars>`, idempotent), because the
daemon's `error` field is a raw stderr tail and the Pi logs its cortex URL
with the token in the query string.

**Tests — `tests/deploy/test_daemon_api.py`, 17, all offline.** The module
takes its HTTP through a `Transport` and its `sleep`/`monotonic` as arguments,
so a stub answering from a script and a clock that advances only when the code
sleeps turn a 60-second deadline into a microsecond assertion. `make test`
runs them with no robot on the LAN. The four the brief names:

- `test_daemon_up_after_n_polls_issues_one_post` — three refusals then a 200;
  the wait absorbs them, sleeps 1.0 s between each, and issues **exactly one**
  POST.
- `test_daemon_deadline_exceeded_exits_nonzero_and_never_posts` — the
  regression test for finding 17: `SystemExit(1)`, `transport.posts() == []`,
  the clock advanced the full 60 s, stderr carrying *"did not answer within
  60 s"* and *"No start-app POST was issued"*.
- `test_app_reaches_running` — `null → starting → starting → running`, the
  observed sequence; four polls, one POST.
- `test_app_reaches_error_exits_nonzero_with_the_error_text` — the real
  `05-rollback.txt` §5d failure: `SystemExit(1)` with the *"timed out during
  opening handshake"* text, the warning that the field is a stderr **tail**,
  and the `journalctl` command.

And: `test_daemon_up_on_the_first_poll_does_not_sleep`,
`test_daemon_5xx_is_not_up_yet`, `test_daemon_deadline_is_a_knob`,
`test_app_running_deadline_exceeded_exits_nonzero`,
`test_post_failure_exits_nonzero_before_any_app_poll`,
`test_app_error_text_is_masked`,
`test_dry_run_prints_the_three_steps_and_makes_no_request`,
`test_mask_text` (5 cases), `test_mask_text_is_idempotent`.

`uv run pytest tests/deploy -q` → **17 passed**.
`uv run ruff check body/deploy tests/deploy` → **All checks passed**.
Whole-tree `make lint` is *not* clean at the time of writing, on one ruff
I001 in `tests/contract/test_body_protocol_v1.py` (import block un-sorted) —
that is the concurrent A1 work on `brain/`, not this part, and was left alone.

#### The re-test, 2026-09-06 08:13:19–08:15:54 UTC

Ryan's standing rule (*"the app can restart as needed, there are no users to
consider"*) means no coordination; `YES=1` answers the tools' own `confirm()`.
**The evidence the race is fixed: both POSTs returned HTTP 200, issued by the
tools themselves, with no external wait wrapper anywhere.**

| | rollback | roll-forward |
|---|---|---|
| command | `make robot-rollback YES=1` | `make robot-deploy YES=1` |
| start | 08:13:41Z | 08:14:47Z |
| wheel | 0.2.559 → **0.2.558** | fresh build **0.2.560**, sha256 `989dd7e2…` |
| `.env` | `20260906T061641Z-deploy.env` | merged, three overrides re-applied |
| daemon restart issued | 08:13:49Z (+8 s) | 08:15:05Z (+18 s) |
| Pi: `Uvicorn running on :8000` | 08:14:08Z | 08:15:24Z |
| daemon API answered | 08:14:09Z, **14 polls, 13.2 s** | 08:15:25Z, **14 polls, 13.3 s** |
| `POST start-app/rrrobot` | **HTTP 200** `"starting"` | **HTTP 200** `"starting"` |
| `current-app-status` | `running`, 1 poll, 0.0 s | `running`, 1 poll, 0.0 s |
| `make` exit | **0** at 08:14:09Z (28 s) | **0** at 08:15:25Z (38 s) |
| body socket (brain.log) | 08:14:15Z `robot-e7a0611b` (+34 s) | 08:15:31Z `robot-de4ea23d` (+44 s) |
| voice socket + STT | 08:14:37Z, session 13 (+56 s) | 08:15:53Z, session 14 (+66 s) |
| `ss -tn` 10.0.0.43 on 18792 + 18800 | both, 08:14:39Z | both, 08:15:54Z |

The race, in three journal lines from the rollback window (masked, BST):
uvicorn logged `Uvicorn running on http://0.0.0.0:8000` at 09:14:08, the
tool's fourteenth poll was answered at 09:14:09, and the POST was accepted at
09:14:09 — the 13.2 s the tool waited *is* the dead-port window that used to
swallow it. Compare `05-rollback.txt` §5b, the same step before the fix:
`HTTP 000`, then a hand re-POST. Round trip robot-disconnected to
both-sockets-back: **2 min 3 s** (task 09: 6 min 52 s, the difference being
the hand-issued POSTs and the deliberate watching of the failed state).

**The brief's 10.0.0.6/10.0.0.26 prediction did not hold, and cannot by
default any more.** `second_newest` takes the second-newest entry in
`body/env/history/`, and task 09's roll-forward appended a fourth, so the
default rollback now restores `20260906T061641Z-deploy.env` — a *GX10*-pointing
file **byte-identical** to what was already on the robot (both
`24c185aa8df674bf…`). The tool said so itself: *"(no key-level change between
20260906T073302Z-deploy.env and 20260906T061641Z-deploy.env)"*. So the app did
not re-home to another brain and did not die on the dead cortex host; it came
straight back to the GX10. To reproduce task 09's behaviour on purpose,
`make robot-rollback YES=1 ARGS="--env body/env/history/20260906T061546Z-pull.env"`.
That was **not** run: in task 09 the app on the dead cortex host still reached
`running` at +10 s and only went to `error` at +2 min 22 s, so
`wait_for_app_running` would have returned success either way — it would have
exercised nothing the unit tests do not, and cost the robot ~3 minutes of
downtime in the middle of the Part B handover.

**Final robot state, left running for Part B** (verified read-only 08:15:54Z):
`rrrobot` **0.2.560**; `.env` sha256 `24c185aa8df674bf…` with
`REACHYD_URL=ws://10.0.0.42:18792/robot`,
`CORTEX_WS_URL=ws://10.0.0.42:18800/v1/realtime`,
`AMBIENT_AUDIO_ENABLED=false`; `reachy-mini-daemon` active, `NRestarts=0`;
`current-app-status` → `running`, `error` null; both sockets `ESTAB` to
10.0.0.42 on 18792 and 18800. `body/env/wheels/` holds 0.2.559 + 0.2.560
(0.2.558 pruned); `body/env/history/` gained `20260906T081504Z-deploy.env`;
`body/env/merged.env` is `24c185aa…`, correct.

**What this closes, and what it opens.** Closes task 09 finding 17 and its
follow-up 1 (in *both* tools — the deploy no longer leaves the app down), and
`body/deploy/README.md`'s "open follow-up" on the same. Opens three, all in
`bench/10/partA/04-rollback-retest.txt`:

1. `make robot-rollback` with no arguments is now effectively **wheel-only** —
   both candidate `.env` entries are the same bytes. A real `.env` rollback
   needs `--env` naming a pull.
2. `state == "running"` means the daemon **spawned the process**, not that the
   app is healthy: the sockets come up 6 s and 28 s later, and an app on a bad
   `.env` can still die minutes afterwards, as task 09's did. Nothing in the
   tool watches for that; the brain-side socket check does.
3. The wheel store still holds no genuinely earlier *code* — 0.2.559 and
   0.2.560 are both RRRobot commit `eeebaf7a2640`, as were 0.2.556–0.2.558.

### A5: task 04's server-mode claim, corrected

Written by the A2/A5 agent, 2026-09-06.

`docs/results/04-stt-bakeoff.md`, "Findings for other briefs", now carries an
eighth item: **NeMo-Speech.cpp does have a server mode.** Task 04 built its
adapters against the C ABI and listed "No `serve` / websocket path" among the
things it did not do (`bench/04/engines/nemo_speech/BUILD.md` §6); that has
since been read as absence. The note points at
`docs/results/09-voice-gateway-and-robot-deploy.md` B.1 and
`bench/09/partB/STT-GATEWAY-HANDOFF.md`, where the same binary's `serve`, its
HTTP API and its `/v1/realtime` WebSocket are measured and deployed as the unit
the gateway runs on.

That paragraph is the only edit this task made to an earlier results file, and
nothing else in task 04's document, or in `bench/04/`, was touched.

## Part B: tokens

### B1–B2 phase 1: the token generated, referenced, and deployed to the robot

Written by the Part B agent, 2026-09-06. Raw record:
`bench/10/partB/01-deploy-token.txt`. The research this rests on is
`bench/10/partB/00-token-carriers.md` (same day, read-only).

**Part B is deliberately split in two, and this is the first half.** The brain
was *not* restarted: two other agents were mid-edit in
`brain/src/brain/gateway_voice/` and `brain/src/brain/turn/` while this ran.
That was visible, not assumed — a whole-tree `make lint` partway through this
work failed on three `F821 Undefined name \`_add\`` in
`brain/src/brain/turn/engine.py`, a file this agent may not touch, and passed
again once that agent finished. Restarting the brain mid-edit would have loaded
someone else's half-written module, so the running `brain.service` still holds
`BRAIN_TOKEN=""` and still accepts every `/robot` connection. Phase 1 makes the Pi *send* the credential; phase 2 makes
the brain *check* it. The exact remaining steps, with the commands and the
expected output, are written down at **`bench/10/partB/PHASE2.md`**; the
`### Phase 2` subsection below is its landing place.

#### The token

One value, `secrets.token_urlsafe(32)` on gx10-1, written straight to two files
and never echoed. **Lengths only, which is the whole record there can be:**

| file | key | length | mode |
|---|---|---|---|
| `~/.config/hexapod/brain.env` | `BRAIN_TOKEN` | 43 | 0600 |
| `~/.config/hexapod/robot-secrets.env` *(new)* | `REACHYD_TOKEN` | 43 | 0600 |
| `~/.config/hexapod/brain.env` | `BRAIN_VOICE_TOKEN` | 43 | 0600, **unchanged** |
| robot `/venvs/apps_venv/lib/python3.12/.env` | `REACHYD_TOKEN` | 43 | 0600 |
| robot, same file | `CORTEX_AUTH_TOKEN` | 43 | carried through untouched |

`BRAIN_TOKEN == REACHYD_TOKEN` and `BRAIN_VOICE_TOKEN != BRAIN_TOKEN`, both
asserted in Python without printing either. Leaving the voice token alone is
not tidiness: `gateway_voice/config.py:103` resolves
`BRAIN_VOICE_TOKEN or BRAIN_TOKEN or None`, so clearing it would silently hand
the voice socket the new body token and break the Pi's `CORTEX_AUTH_TOKEN`.

#### B1: `@secret:` references, so the tracked file still holds no secret

`body/env/overrides.env` is **tracked**, and its own first line promises it
never holds a secret. The robot now needs a credential in the merged `.env`
anyway, so the tracked file gained a *reference*:

```
REACHYD_TOKEN=@secret:REACHYD_TOKEN
```

Resolved from `~/.config/hexapod/robot-secrets.env` (0600, outside the
repository) in `robot_deploy.py`'s **preflight** — before the wheel is built,
so a broken reference costs nothing but a second. The design, all of it in
`body/deploy/_common.py` and all of it enforced rather than documented:

| rule | behaviour |
|---|---|
| `SECRET_REF_RE = ^@secret:(NAME)$` | anchored, whole-value, identifier-named. `@`-anything-else is data. |
| the name after the colon | is the *secrets-file* key, not the `.env` key, so one value can feed several |
| no reference in the overrides | the secrets file is never opened; a token-free deploy still works |
| file missing | `die()` |
| file group- or world-readable | `die()`, quoting the `chmod 600` to run |
| `NAME` absent, or defined empty | `die()`, listing what the file *does* define |
| any `KEY\|TOKEN\|SECRET\|PASSWORD` key in `overrides.env` holding a literal | `die()` |

The last row is the point: it turns `overrides.env`'s promise into a check.
The empty-value case is the second point — an empty `REACHYD_TOKEN` reaching
the robot is precisely the failure this task exists to close, so it is a hard
exit and never a silent merge.

`merge_overrides` was not touched. Resolution happens on the overrides *dict*
before the merge sees it, so the merge stays value-in / value-out and its
line-placement behaviour is unchanged.

**Masking needed no new code and was verified anyway.** `REACHYD_TOKEN` matches
`SECRET_RE`, so `mask()` and `diff_env()` already hide it. The whole deploy
diff for this change is one line:

```
==> Masked diff: the robot's live .env -> what would be written
  ~ REACHYD_TOKEN: <masked:empty> -> <masked:43 chars>  (changed)
```

and a `--dry-run` was run first for exactly this: a Python assertion over its
captured output reported `token in dry-run OUTPUT: False`,
`token in body/env/merged.env: True`, `merged.env mode: 0600`. The value lives
in three files, all 0600 and none of them in git: `body/env/merged.env`,
`body/env/history/20260906T083344Z-deploy.env`, and the robot's `.env`.

New tests, `tests/deploy/test_secret_refs.py` — 15 functions, **24**
collected cases, all offline and none of them touching `$HOME`:

```
test_a_reference_resolves_to_the_value_in_the_secrets_file
test_a_reference_may_name_a_different_key
test_a_value_that_only_looks_like_a_reference_is_data          [6 params]
test_no_reference_means_the_secrets_file_is_never_opened
test_a_missing_secrets_file_is_a_hard_exit
test_a_missing_name_is_a_hard_exit
test_an_empty_secret_is_a_hard_exit
test_a_group_or_world_readable_secrets_file_is_a_hard_exit
test_a_literal_secret_in_the_overrides_is_refused              [5 params]
test_the_guard_allows_empty_and_reference_values
test_the_repos_own_overrides_file_passes_the_guard
test_load_overrides_guards_before_it_resolves
test_the_secrets_file_path_honours_the_environment
test_the_resolved_value_is_masked_in_the_deploy_diff
test_the_resolved_value_is_masked_by_mask_text_too
```

`test_the_resolved_value_is_masked_in_the_deploy_diff` is the one that matters:
it walks the real parse → resolve → merge → diff path with a known 43-char
token, asserts the token IS in the merged text (it has to be — that file is
`scp`'d) and is NOT in the printed notes or diff, and that the diff still says
`REACHYD_TOKEN` and `<masked:43 chars>` and still shows the non-secret URL in
full. A future rename of the key cannot quietly unmask it.

`body/deploy/README.md` gained **The secrets file**: how to create it, how to
read its lengths without printing values, and a rotation procedure — with the
warning that the two halves live on two machines and that while they disagree
the Pi reconnects at 1 Hz forever (below).

#### B3 hygiene: `brain/src/brain/body/server.py`

Three changes, from `00-token-carriers.md` section 7, none of them to the
contract's refusal shape:

1. **`hmac.compare_digest`, not `==`.** The voice path already used it
   (`gateway_voice/server.py:184-197`); `/robot` did not.
2. **Header first, query second.** The Pi sends the header and *only* the
   header (`brain_bridge.py:107-114`, "token via Authorization header, NOT the
   URL query string"), so the live case is now decided on the first branch, and
   the two sockets read the same way.
3. **The `Bearer ` scheme is required.** The old code stripped it with
   `removeprefix("Bearer ")`, which is a no-op when the header has no scheme —
   so a bare `Authorization: <token>` authorised. The contract names one header
   shape; that is now the only one. The Pi always writes the scheme.

**Recorded explicitly, because it is a semantic and not a default: the
empty-token-means-open behaviour is UNCHANGED.** Contract section 1 says "with
no token configured every connection is accepted", `app.py:137` reads
`get("BRAIN_TOKEN") or None` so unset and empty are the same state, and
`_authorized` still returns `True` on a falsy token before it looks at
anything. Part B changes *which value is deployed*, not what an empty one
means. There is now a test for it rather than an assumption.

**The refusal shape is also unchanged, on purpose.** `/robot` accepts the
socket and then closes it `4401`; the voice path refuses before `accept()` and
so answers HTTP 403. The cost of the contract's shape is real and worth having
in writing: a post-accept close makes the Pi's `_open()` *succeed*, so
`_reconnect_with_backoff` returns, the delay resets to 1.0 s, the reader ends
immediately on the close, and a fresh backoff starts — a Pi with a wrong or
absent token therefore reconnects **once a second, forever**, never backing
off (`00-token-carriers.md` section 4b). That is the symptom of a half-done
rotation. It is not a reason to change the contract inside a hygiene fix, so
4401 stays and the cost is recorded here instead.

Tests in `tests/contract/test_body_protocol_v1.py`, all asserting the close
code now rather than "some exception":

```
refused_close_code(...)                                         [new helper]
test_an_unauthorized_socket_is_closed_with_4401_and_no_frame    [tightened]
test_the_pi_may_authorize_with_a_bearer_header                  [unchanged]
test_the_header_carrier_is_case_insensitive                     [new]
test_a_wrong_credential_is_refused_on_either_carrier            [new, 5 params]
test_an_authorization_header_without_the_bearer_scheme_is_refused [new]
test_no_token_configured_accepts_every_connection               [new, 2 params]
```

Nine new collected cases; the file goes from 32 to **41**.

The helper is written the way it is for a reason: the refusal has to land on
the first *receive*, not on the `with` line. A pre-accept refusal would fail
while connecting. The test shape is therefore itself the contract check.

#### B2 phase 1: the deploy

`make robot-pull-env` first (a deploy must never write an `.env` that did not
come off the robot): no key-level change since the last deploy,
`REACHYD_TOKEN len=0` on the robot. Then `make robot-deploy DRY=1`, then
`make robot-deploy YES=1`, 2026-09-06T08:31–08:34Z.

```
==> Preflight
    RRRobot     /home/ryan/Repos/RRRobot/robot
    commit      eeebaf7a264073e481499570624b155f3f9b9a63  (DIRTY WORKING TREE)
    pulled env  body/env/robot.env (39 keys)
    target      pollen@10.0.0.43:/venvs/apps_venv
    overrides   body/env/overrides.env (4 keys)
    secrets     /home/ryan/.config/hexapod/robot-secrets.env -> REACHYD_TOKEN (values never printed)
...
    already correct: REACHYD_URL (line 14)
    replaced in place: REACHYD_TOKEN (line 16)
    already correct: CORTEX_WS_URL (line 221)
    already correct: AMBIENT_AUDIO_ENABLED (line 229)

==> Masked diff: the robot's live .env -> what would be written
  ~ REACHYD_TOKEN: <masked:empty> -> <masked:43 chars>  (changed)
...
    history: body/env/history/20260906T083344Z-deploy.env
    stored body/env/wheels/rrrobot-0.2.561-py3-none-any.whl
           sha256 f5cc8f3f128e145f3703fdfc2aafd180e3c52844e21edf1c982f5cc0f8b73530
        daemon API answered after 14 polls (13.3 s)
        HTTP 200  {"state":"starting"}
        app 'rrrobot' is running after 0.0 s (1 poll)
Done. rrrobot is running on the new wheel and the merged .env.
```

The merged `.env` carries the four overrides and nothing else changed: three
were "already correct" and only `REACHYD_TOKEN` moved. The daemon wait from
Part A.4 held again at 14 polls / 13.3 s, the same figure the rollback re-test
measured, and the start-app POST answered 200.

**Robot state after the deploy**, all of it from `01-deploy-token.txt` §4:

| check | result |
|---|---|
| `/venvs/apps_venv/lib/python3.12/.env` | `-rw------- pollen`, `REACHYD_TOKEN len=43` |
| same file | `REACHYD_URL=ws://10.0.0.42:18792/robot`, `CORTEX_AUTH_TOKEN len=43` |
| `GET /api/apps/current-app-status` | `"state":"running","error":null` |
| `ss -tn` on the brain | `10.0.0.42:18792 ← 10.0.0.43:36430` **ESTAB** |
| `ss -tn` on the brain | `10.0.0.42:18800 ← 10.0.0.43:58546` **ESTAB** |
| brain log | `08:34:11,266 robot robot-f89c03cf connected to session reachy` |
| brain log | `08:34:33,343 voice: socket open on session reachy` |
| Pi journal (read-only ssh) | `09:34:11+01:00 rrrobot.brain_bridge: BrainTransport connected to ws://10.0.0.42:18792/robot` |

The Pi's clock is BST, so `09:34:11+01:00` is the brain's `08:34:11Z` — the
same instant, from both ends. **The Pi does not log the header it sent**:
`brain_bridge.py:107-114` builds the dict and hands it straight to `connect()`.
Nothing was searched for a value; the connect line is the evidence, and at this
moment it is evidence the app came up, not yet that the credential works —
the brain still accepts everything. That is phase 2's job.

#### Findings

1. **The running brain writes the voice token into `brain.log` in clear text,
   still.** Counted without printing anything: 36 `?token=` lines, 0
   `token=<masked>` lines, from the process that started 06:14:10Z. The regex
   is not the problem — `brain.app.mask_secrets`, called by hand on a synthetic
   copy of one of those lines, returns `?token=<masked>` correctly — so it is
   *installation*. `brain/src/brain/app.py` was modified at 08:28:58Z today by
   another agent, after that process started, so this record cannot say whether
   the running process predates the fix or the fix does not survive uvicorn's
   `dictConfig` on the second (18800) listener. **The phase-2 restart is the
   test**, which is why `PHASE2.md` orders the scrub *before* the restart and
   the by-value grep *after* it. `app.py` is not this agent's file to edit and
   was not edited.
2. **`/robot` cannot leak the same way, and did not.** One carrier, the header;
   uvicorn logs the request line, not headers. Every `/robot` line in the log
   is a bare `"WebSocket /robot" [accepted]`.
3. **The probe works.** `bench/10/partB/bare_connect_probe.py` (stdlib only, so
   it runs on the robot without the app venv) was run once against the still
   open brain: `101 Switching Protocols`, `no close frame`, `VERDICT:
   accepted` — the correct answer for a brain holding `BRAIN_TOKEN=""`, and the
   baseline phase 2's run is compared against. It is stdlib rather than
   `websockets` because only a raw socket distinguishes the two refusal shapes:
   a pre-accept 403 versus a 101 followed by a close frame carrying 4401.
4. **`bench/10/partB/01-deploy-token.txt`, `PHASE2.md`,
   `bare_connect_probe.py` and `body/env/overrides.env` were each searched by
   VALUE** — all three tokens, read from the env files inside a Python process,
   never printed — and all four files came back CLEAN.

#### `make lint` and `make test` at the end of phase 1

`make lint` (`ruff check .` over the whole tree): **clean**.

`make test`: **399 of 408 pass in 16.6 s; the remaining 9 hang.** The hang is
the whole of `tests/test_turn_marks.py` — it never finishes, at any timeout, on
its own or in the suite — and it is not this agent's. That file imports
`brain.gateway_voice`, whose `session.py` was written at 08:34:52Z by the A2
agent, twenty minutes after the test file itself was last touched (08:13:48Z);
`brain/src/brain/body/server.py` is nowhere in its import graph beyond `Hub`
and `frames`. Everything else is green, including every file this agent
touched:

```
uv run pytest --ignore=tests/test_turn_marks.py   ->  399 passed in 16.60s
uv run pytest tests/deploy tests/contract/test_body_protocol_v1.py
                                                  ->   82 passed in  0.64s
uv run ruff check .                               ->  All checks passed!
```

`PHASE2.md` step 0 makes `make lint && make test` a precondition of the brain
restart for exactly this reason: the restart loads whatever is on disk, and a
module that hangs a test would be loaded into the live brain.

#### What phase 2 still owes

Full commands in `bench/10/partB/PHASE2.md`. In brief: scrub `brain.log` with
task 09's `sed` **while the brain is stopped** (a `sed -i` swaps the inode and
a running brain would keep writing to the old one; and no `.bak`, which would
hold the very clear text being removed); restart the brain; confirm the robot
reconnects *with* the token from both ends; run the probe from the robot host
and expect `101` then close `4401`, with the positive control one flag apart;
confirm the voice socket still opens on `BRAIN_VOICE_TOKEN`; and prove by
value that no token remains under `~/.local/state/hexapod/log/` or in the
journal.

### Phase 2: the restart, and the four verifications

Run on gx10-1, 2026-09-06T09:09–09:17Z, to `bench/10/partB/PHASE2.md` steps
0–6. Evidence: `bench/10/partB/02-brain-restart.txt`, `03-robot-reconnect.txt`,
`04-bare-connect.txt`, `05-voice-socket.txt`, `06-log-grep.txt`. No token
value appears in any of them, in this section, or on any command line used to
produce them; every by-value check reads the env files in-process.

**This was the first deliberate restart with the token.** The process that
phase 1 left running (`BRAIN_TOKEN=""`, so `/robot` open to anyone) was
replaced before this step by systemd auto-restarts. What the raw actually
pins is one start timestamp, 09:00:21Z, against a cumulative `NRestarts=4`
(`bench/10/partB/02-brain-restart.txt` §1, corroborated at
`bench/10/partC/01-chunk8-after.txt`) — so the *number* of restarts before this
step is not evidenced, only that the last of them was at 09:00:21Z and that
they followed another agent's pattern kill (SIGTERM by pattern match, not a
decision about the brain). They picked up whatever was on disk at that moment.
Nothing in this section rests on them.

#### Step 0: preconditions

`BRAIN_TOKEN len=43`, `BRAIN_VOICE_TOKEN len=43`, `REACHYD_TOKEN len=43`,
`body pair matches: True`, `voice token is a different secret: True`, both
env files `0600`; the robot's live `.env` reports `REACHYD_TOKEN len=43`
over read-only ssh. `make lint && make test`, run **once and alone**
(concurrent suites deadlock on this box), 09:10:14→09:10:31Z:

```
uv run ruff check .   ->  All checks passed!
uv run pytest         ->  409 passed, 2 warnings in 16.86s
```

Phase 1's hang in `tests/test_turn_marks.py` is gone — that file no longer
has to be `--ignore`d, and the whole suite runs in one pytest invocation.

The brain's `ExecStartPre` barrier on the TTS unit's `:8013` was **not**
healthy at 09:10:38Z: the C1 agent restarted that unit at 09:10:23Z. Rather
than race a 600 s barrier, this step waited; `:8013` answered at 09:11:02Z
and only then was the brain stopped. Worth knowing for anyone reading the
timings: the brain's own start is 1 s, but its unit will sit on a stopped
engine for up to ten minutes before failing.

#### Step 1: the scrub, then the restart

Stopped first, scrubbed while stopped, then started — not `restart` — so the
`sed`-equivalent rewrite could not race a live append fd.

| event | time |
| --- | --- |
| `systemctl --user stop brain` issued | 09:11:24.396Z |
| stop returned; PID 196676 gone, no listeners, `/health` refused | 09:11:24.577Z |
| scrub | 09:11:44.299Z |
| `systemctl --user start brain` issued | 09:12:12.899Z |
| `/health` 200 on :18792, **t+1 s** | 09:12:13.953Z |

The scrub, task 09's command, on the same inode (truncate + rewrite, no
`.bak`): **700 lines, 36 query tokens masked**, 66581 → 65506 bytes. A
by-value scan taken immediately before it found 30 occurrences of the current
`BRAIN_VOICE_TOKEN` in `brain.log`; the other six masked hits carried some
other value on the same carrier (an earlier token, or another client's), and
were masked by shape all the same. Immediately after the scrub, with the
brain still stopped, all three values read `CLEAN`.

The restart came up `NRestarts=0`, six listeners (loopback, `10.0.0.42`,
`10.0.0.44` × ports 18792 and 18800), and this `/health` body:

```json
{"status": "ok",
 "prefix_warm": {"ran": true, "ok": true, "max_tokens": 8,
                 "prompt_tokens": 14438, "cached_tokens": 14112,
                 "completion_tokens": 2, "ms": 326},
 "version": "0.0.0", "session_id": "reachy",
 "store": "/home/ryan/.local/share/hexapod/hexapod.db", "schema_version": 2,
 "prefix_tokens": 14400, "store_socket": null,
 "voice": {"path": "/v1/realtime", "enabled": true, "drive_turns": false,
           "port": 18800, "stt_url": "ws://127.0.0.1:18801/v1/realtime"}}
```

**Prefix warm: 326 ms**, `ran=true ok=true`, prompt 14438 tokens of which
14112 cached — A3's warm, under systemd, with the token set. The prefix
aligned 13137 → 14400 in four `/tokenize` calls before it.

One small defect noticed in passing, not fixed here: `systemctl --user stop
brain` leaves the unit `ActiveState=failed`, because uvicorn exits 143
(128+SIGTERM) and `deploy/brain.service` has no `SuccessExitStatus=143`. It
is a clean stop misreported — the next start was `NRestarts=0` — and
`Restart=on-failure` does not re-trigger after an explicit stop, so nothing
follows from it but a red line in `systemctl status`.

#### Step 2: the robot reconnects, with the token

Both ends, and the clocks agree to 6 ms (the Pi is BST, `+01:00`):

| time (UTC) | side | line |
| --- | --- | --- |
| 09:11:24.433 | brain | `robot robot-db749529 disconnected from session reachy` |
| 09:11:24.440 | Pi | `BrainTransport reader ended: received 1012 (service restart)` |
| 09:11:25→09:11:55 | Pi | `reconnect failed ([Errno 111] ...); retrying in 1s / 2s / 4s / 8s / 16s` |
| 09:12:13.953 | brain | `/health` 200 |
| 09:12:14.681 | brain | `voice: socket open on session reachy` (the cortex client) |
| 09:12:25.503 | brain | `robot robot-311c77d0 connected to session reachy` |
| 09:12:25.509 | Pi | `BrainTransport reconnected to ws://10.0.0.42:18792/robot` |

`ss -tn` shows the pair back: `10.0.0.42:18792 ↔ 10.0.0.43:58308` and
`10.0.0.42:18800 ↔ 10.0.0.43:44390`. Nothing on the robot was restarted.

The body socket returned **11.6 s after `/health` 200**, 61.1 s after the
stop — the gap is the Pi's own backoff, not the brain: the 09:11:55 attempt
failed and scheduled the next at +32 s, and it landed after the brain was
already up. That is `_RECONNECT_MAX_S = 30` behaving exactly as
`brain_bridge.py:52-53` says, and it is the number to expect for a brain
restart: **up to ~30 s of dead body socket after `/health` answers**, on top
of the brain's own second.

That 09:12:25 connect is the first `/robot` accept in this project that had
to present a credential. The Pi's only carrier is `Authorization: Bearer`
(`brain_bridge.py:107-114`), and `_authorized()` now runs before
`hub.register`.

**No 1 Hz churn.** The failure mode this step exists to exclude — the brain
accepts and closes 4401, the Pi's `_open()` therefore *succeeds*, its backoff
resets, and it reconnects once a second forever — did not occur. Counted at
the brain over a 60 s window:

```
09:13:28Z  robot accepts 16   connected 16   disconnected 15
09:14:28Z  robot accepts 16   connected 16   disconnected 15
```

Zero of each. An independent sample at 09:14:20Z read the same, and the
socket opened at 09:12:25.503Z was still live at 09:14:31Z with the same peer
port — 126 s of one stable socket, against ~126 reconnects under a mismatch.

#### Step 3: a bare connect is refused, post-accept, with 4401

`bench/10/partB/bare_connect_probe.py`, stdlib only, unchanged since phase 1.
Four runs inside twenty seconds, from two hosts, differing only in whether a
credential was presented. The token is read from an `.env` on the host the
probe runs on, inside the process — never on a command line, never printed;
the probe reports only its length.

| # | vantage | credential | result | verdict |
| --- | --- | --- | --- | --- |
| a | robot (10.0.0.43) | none | `101 Switching Protocols`, then `close: code 4401` | refused — contract shape |
| b | robot (10.0.0.43) | `Bearer <masked:43 chars>` from the robot's own `.env` | `101`, no close frame; first bytes `811d7b2274797065` | accepted |
| c | gx10-1 | none | `101 Switching Protocols`, then `close: code 4401` | refused — contract shape |
| d | gx10-1 | `Bearer <masked:43 chars>` from `~/.config/hexapod/robot-secrets.env` | `101`, no close frame; first bytes `811d7b2274797065` | accepted |

All four exited 0 against their expectation. `811d…` is `0x81` (FIN|text),
length 29, `{"type` — the first converge frame, so the accepted sockets got
real traffic. (d) closes the loop on the pair by construction: gx10-1's
secrets file authenticates against gx10-1's `brain.env`, and (b) shows the
copy on the robot is the same value.

**`/robot` refuses post-accept with close code 4401 — not with an HTTP 403.**
That is `docs/contracts/body-protocol-v1.md` section 1, pinned by
`tests/contract/test_body_protocol_v1.py::test_an_unauthorized_socket_is_closed_with_4401_and_no_frame`.
A 403 here would have meant someone moved `/robot` to the voice path's
pre-accept shape: a contract change, not a pass.

**The cost of that shape, recorded rather than papered over.** Because the
handshake succeeds, a client with the wrong token sees `_open()` return, its
backoff resets to 1 s, and it reconnects **once a second, forever**, with no
auth special case anywhere in `brain_bridge.py:233-250`. A pre-accept 403
would back off 1-2-4-8-16-30 instead. The contract and its two tests keep
4401 and this task keeps the contract; the cost is the argument to revisit
the shape in a v2, and the 60 s count in step 2 is the standing check that
the trap is not firing.

A refused connect is near-silent in the log — `hub.register` runs after the
auth check, so only uvicorn's request line appears, and uvicorn's word
`[accepted]` refers to the handshake, not to auth. Two `connected` lines
appeared for four probes: the two that presented a credential. Count
refusals at the client. Neither accepted probe displaced the real robot; the
live socket kept its peer port throughout.

#### Step 4: the voice socket still opens, on its own token

The Pi's cortex client came back at **09:12:14.681Z**, 0.7 s after `/health`
200 and eleven seconds *before* the body socket — it has its own reconnect —
with `voice: STT session 1 open` behind it, so the path is live end to end,
not merely handshaken. `ss -tn` confirms `10.0.0.42:18800 ↔ 10.0.0.43:44390`.

Then two direct handshakes from gx10-1 at 09:16:30Z, both values read from
`brain.env` in-process, both on the query carrier:

| token presented on `/v1/realtime` | status | verdict |
| --- | --- | --- |
| `BRAIN_VOICE_TOKEN` | `HTTP/1.1 101 Switching Protocols` | open — PASS |
| `BRAIN_TOKEN` (the `/robot` secret) | `HTTP/1.1 403 Forbidden` | refused — PASS |

Read together they close the trap `gateway_voice/config.py:103` sets:
`token = BRAIN_VOICE_TOKEN or BRAIN_TOKEN or None`. Had the voice token been
cleared while `BRAIN_TOKEN` was being set, the new `/robot` token would have
silently become the voice token and the two rows above would be inverted.
They are not, and it is not a length coincidence — both secrets are 43
characters and only one of them opens the socket. **The two tokens are
distinct and each is checked on its own path.**

The two paths refuse differently, by design: `/v1/realtime` checks *before*
`accept()` and so refuses with HTTP 403 and no socket; `/robot` checks
*after* and so refuses with 101 + close 4401.

#### Step 5: no token value survives in any log

By value, all three secrets, read in-process and never printed:

```
scanned 7 files under /home/ryan/.local/state/hexapod/log
  BRAIN_TOKEN (len 43): CLEAN
  BRAIN_VOICE_TOKEN (len 43): CLEAN
  REACHYD_TOKEN (len 43): CLEAN
VERDICT: clean

journal bytes scanned: 8379
journal: clean
```

All seven files, not just `brain.log` — a hit in `tier-a-vllm.log` or
`tts-qwen3-vc.log` would have been a new finding; there was none. The same
check over every file this task wrote, and over this results file, is also
clean.

**And the masking filter is live, which is the part phase 1 could not
settle.** Phase 1's FINDING 1 measured 36 clear-text `?token=` lines and 0
masked on the 06:14:10Z process, and could not say whether the fix landed
after that process started or does not survive uvicorn's `dictConfig` on the
second (18800) listener. It survives. On the 09:12:12Z process, `brain.log`
now holds **0 unmasked `[?&]token=` matches and 49 masked ones**, and four of
the masked lines were written after the scrub by the restarted process:

```
09:12:13,254 brain.app: voice: serving /v1/realtime (..., token=<masked>
09:12:14  10.0.0.43:44390 - "WebSocket /v1/realtime?token=<masked>" [accepted]   the Pi
09:16:30  10.0.0.42:55348 - "WebSocket /v1/realtime?token=<masked>" [accepted]   probe, voice token
09:16:30  10.0.0.42:55354 - "WebSocket /v1/realtime?token=<masked>" 403          probe, /robot token
```

The last line is the deliberate check: a new `?token=` request line after the
restart, reading `token=<masked>`, on the **refusal** path and on the **18800**
listener — the two places the filter was most likely to be missing. It is not.

| phase | process | clear-text `?token=` | masked |
| --- | --- | --- | --- |
| 1 | 06:14:10Z | 36 | 0 |
| 2 | 09:12:12Z | 0 | 49 |

#### Part B acceptance

All four clauses of the brief's Part B line are met, each with evidence:

- **the token is required on `/robot`** — a bare connect from two hosts is
  closed 4401 (`04-bare-connect.txt` a, c), while the same probe one flag
  apart is accepted (b, d);
- **the robot reconnects with it** — 09:12:25.503Z at the brain,
  09:12:25.509Z at the Pi, one connect, no churn over the following 60 s
  (`03-robot-reconnect.txt`);
- **a bare connect is refused** — post-accept with 4401, the contract shape,
  from the robot host and from gx10-1 (`04-bare-connect.txt`);
- **the log grep is clean** — three values, seven files, plus the journal,
  all `CLEAN`, and no new clear text is being written (`06-log-grep.txt`).

The voice path is unbroken and still on its own secret
(`05-voice-socket.txt`).

**Follow-up for Ryan, unchanged and not blocking:** consider stopping the old
reachyd on the Mac. It still accepts the robot's body socket with no
credential at all, so a `/robot` that now requires a token on this box is
only half the door.

## Part C: the free levers

### C1: chunk 8 was already in service; task 09's finding was an inference

Written by the C1 agent, 2026-09-06. Records:
`bench/10/partC/01-chunk8-before.txt`, `bench/10/partC/01-chunk8-after.txt`,
probe `bench/10/partC/chunk_probe.py`.

**The brief's premise does not survive a read of the served state. The
container was on chunk 8 before this task touched anything**, and it was on
chunk 8 while task 09 Part D ran.

#### How the served value is read at all

The server publishes no endpoint that reports a voice's configuration.
`/v1/models`, `/v1/audio/voices` and `/v1/audio/models` all return
`[{"id": "ref_voice", …}]` — names only — `/speakers` returns `["ref_voice"]`,
and `/openapi.json` is the *request* schema (`SpeechRequest.properties =
['input', 'instruct', 'model', 'response_format', 'speed', 'voice']`, the v6.9
`instruct` confirmed again). So the served `chunk_size` is measured off the
wire, as task 06 measured socket granularity, but at the HTTP framing layer
rather than at `read1()`:

- `POST /v1/audio/speech` on a **raw socket**, `response_format: "pcm"`,
  `speed: 1.0`, and the **chunked transfer-encoding frame sizes** parsed out.
- With `pcm` and `speed == 1.0` the patched server's `_stream_chunks()` puts
  each `generate_voice_clone_streaming` chunk on a queue and yields it whole —
  no ffmpeg re-chunking — and uvicorn/h11 writes one HTTP chunk per yielded
  body piece. **One HTTP frame is exactly one TTS chunk.**
- `bytes / 2 / 24 000 = seconds`; `chunk_size` frames × 80 ms at the 12.5 Hz
  codec. The first frame is the one that reports the setting (a trailing frame
  can be short).

This is a better instrument than task 06's `read1()` granularity (p50 160 ms
against a configured 320 ms), which TCP segmentation blurs.

#### Before the restart

Container up 3 h 12 m, the one task 09 Part D measured against:

```
#         bytes   ms audio   t_recv s   frames
1         30720      640.0      0.573   8.00
2         30720      640.0      1.092   8.00
3         30720      640.0      1.611   8.00
FIRST CHUNK: 30720 bytes = 640.0 ms of 24 kHz PCM16 = 8.00 codec frames
SERVED chunk_size = 8
```

**640 ms, chunk 8.** Neither of the brief's two hypotheses is what happened:

| | |
|---|---|
| `voices.json` written (commit `3db9b5d`, `chunk_size` 4 → 8) | 2026-09-06T00:55:33Z |
| container `StartedAt` | 2026-09-06T05:56:31Z — **18 058 s = 5 h 01 m later** |
| unit log at that boot | `INFO:openai_server:Loaded 1 voice(s) from /config/voices.json` |
| md5 host / `/config` / `/voices` | `6ca7f96718133b0136452e5dd66be1e7`, all three |
| `--voices` on the container's `Cmd` | `/config/voices.json` |
| mounts | `deploy/tts-qwen3-vc` → `/voices` ro **and** → `/config` rw |

So the container did **not** predate the edit — it started five hours after it
and read the edited file at boot — and the server does **not** read a different
file. No `Hot-reloaded` line appears in the log for the same reason: there was
nothing left to reload.

The hot-reload claim itself (`deploy/tts-qwen3-vc.service`,
`bench/06/engines/qwen3_tts_fq2/BUILD.md`) was checked in the served binary and
holds: `resolve_voice()` runs on **every** `/v1/audio/speech`, re-reads
`voices.json` whenever its mtime advances, and `chunk_size` is then read per
request at `openai_server.py:382`,
`chunk_size=voice_cfg.get("chunk_size", 12)`.

#### Why task 09 said 4

Task 09 finding 9 — "Decision 17's `chunk_size: 4` is still the configuration
in service" — was an **inference, not a read**. What task 09 measured was RTF:
109 ms/char with Tier A decoding against 56 ms/char idle, which matched task 06
Part C's 1.62 loaded / 0.93 idle, and task 06 took those at `chunk_size: 4`.
But **`chunk_size` is a first-audio setting, not a throughput setting**. It
fixes how much audio is decoded before the first byte leaves; it does not
change how fast the engine decodes once it is running. That RTF match is what
you would expect at any chunk size, so it is not evidence of one.

The correction matters for what task 09 concluded, not just for the record:
**task 09's underruns and skipped long replies are the loaded RTF, and chunk 8
was never going to fix them** — it was already applied while they happened.
Nothing was misconfigured, nothing was stale, and the free lever this brief
expected to find lying on the floor is not there. Part C's first-audio
improvement has to come from C2's gateway-driven clause cut, and the
underruns from Part D.

#### The restart, and what it did settle

Run anyway, because the brief asks for it and because it puts chunk 8 on the
record from a **cold load** of `voices.json` rather than only from the
hot-reload path. Ryan's ~40 s TTS outage rule applied; the robot was connected
and idle. Nothing on this box has `RequiredBy=tts-qwen3-vc.service` (brain and
stt are `After=` only), so nothing cascaded.

| | |
|---|---|
| `systemctl --user restart` → `ExecStart` forked | **2.078 s** (mkdir, `docker rm -f`, the image pin, the Tier B `:8004` barrier — first poll, Tier B up — the speakers mkdir, the page-cache drop) |
| → `:8013` `/health` 200 | **35.539 s** |
| `ExecStart` forked → `/health` 200 | **33.461 s** |
| `NRestarts` | **0** — no CUDA-context OOM, no retry |
| `MemFree` | 15.41 → 11.62 GiB |
| `Cached` | 5.71 → 10.09 GiB |
| `MemAvailable` | 20.70 → 21.30 GiB (flat, as always on this box) |

35.5 s is the same engine time task 06 measured cold (34 s) and task 07
measured in every chain run (34–36 s).

The page-cache drop moved nothing, and that is the expected result here:

```
fadvise DONTNEED on 25 files, 66.3 GiB of file
MemFree  23.8 -> 23.8 GiB
Cached   5.6 -> 5.6 GiB
```

The drop exists for the **cold chain**, where Tier A and Tier B have just read
~31 GB of checkpoints into `Cached`. Here they had been up three hours, their
checkpoint pages were long gone, and the old container had already returned
~8.4 GiB (23.8 GiB free at the drop against 15.4 GiB before the stop). Nothing
to reclaim, so nothing was reclaimed, and the container got its primary context
on the first try.

**After the restart, the same probe:** first chunk **30 720 B = 640.0 ms =
8.00 frames**, `SERVED chunk_size = 8`, time to first chunk 0.543 s (0.573 s
before) on one short sentence with the engine and Tier A idle. Image still the
pinned `sha256:55acc9be…4a44eb`; mounts and all three md5s unchanged.

**And the seed key is not only present but stable across the restart** — the
case `bench/06/runs/drift/qwen3_tts_fq2/README.md` §6 left untested and
`deploy/tts-qwen3-vc.service` flags as "exactly the one it will hit". Three
renders of `"Seed check, one two three."` before the restart and three after,
all six `md5 ecf9ea04853e687edfc2485b8e81c41f`. Since `SpeechRequest` has no
`seed` field, determinism is the only external evidence there is, and at a
*derived* seed a restart would have had no reason to reproduce byte-identical
audio.

Chain afterwards: `:8000`, `:8004`, `:8013`, `:18800`, `:18801` all `/health`
200; tier-a, tier-b and stt at the same MainPIDs with `NRestarts=0`; brain
`/health` `status: ok` with `voice.enabled: true` and the robot's socket
reconnected from `10.0.0.43`. `brain.service` does show one stop-and-start
inside this window — 09:11:24 → 09:12:12, `status=143`, a deliberate
`systemctl stop` — but that was the **parallel Part B / C2 deploy session**,
whose new brain log line carries `token=<masked>` and `driven_ok=True`, not
this restart, which ran 09:10:21 → 09:10:23 and finished warming at 09:10:57.

**No file was changed for C1.** `deploy/tts-qwen3-vc/voices.json` is already
correct, already mounted, and already served; there was no unit or mount to
fix.

### C2 (gateway side): the gateway speaks, the Pi plays

Ryan's direction of 2026-09-06, carried into the brief at `ab24135`: "the
robot does not orchestrate TTS chunking; the GX10 does". This is the GX10
half — the wire, the gateway, the tests and a live smoke. The robot half is
C2 (Pi patch) below, specified for its agent in
`bench/10/partC/PI-PATCH-SPEC.md`.

#### The design: `drive` and `driven`, one letter apart

Two modes now exist and they are not the same thing, so they are named apart
and kept apart:

| | `drive` (task 09 Part C.5, unchanged) | `driven` (new, contract v1.1) |
|---|---|---|
| Who submits the turn | the gateway, from its own `final` | the **Pi**, as `chat.send` over `/robot` |
| Asked for by | `?drive=1`, `BRAIN_VOICE_DRIVE_TURNS` | a `tts` request with `driven: true` |
| The socket carries | microphone **and** speech | speech only |
| Deltas reached by | the socket's own hub client | the session's `RunObserver` |
| Audio framing | one `audio.start`/`audio.end` per clause | **one pair per reply** |
| Status | on the deployed topology it stays off | what the play-only Pi will use |

The deployed topology is contract 2.3's: one long-lived microphone socket and
one TTS socket per reply. `driven` fits it exactly, and needs no change to the
body protocol — the turn still arrives over `/robot`.

**`brain/src/brain/gateway_voice/driven.py`, and why the driven socket does
not just register with the hub itself.** The Pi opens its per-reply TTS socket
at `CmdSpeakBegin`, which the coordinator fires on the **first reply delta**
(`audio_coordinator.py:831-840` → `audio_subprocess.py:2063-2077, 2172-2225,
602-632`). A hub client registered at that moment sees only what is broadcast
after it, so the reply's opening words — the words this whole task exists to
get out early — would be lost, and a fast reply would lose more. So the
watcher is per **session**, not per socket: `RunObservers.acquire` is
reference-counted by every open voice socket, and the robot's microphone
socket is always open, so the run's text is already accumulating before the
driven socket arrives. On attach the socket is handed `text[consumed:]` — the
**unspoken** text — and every later delta. `consumed` is the observer's, not
the socket's, so a socket that attaches after a barge-in cancelled the
previous one resumes where the speaking stopped instead of repeating it.

That also removes a race the Pi would otherwise have to win, which is the
point: the Pi's patch gets smaller because the GX10 carries the ordering.

#### The `audio.start` / `audio.end` decision, and why

**One `audio.start` and one `audio.end` for the whole reply, not one per
clause.** This is forced by the Pi's own playback accounting, read line by
line before the choice was made (the map is in `PI-PATCH-SPEC.md` §1 with the
anchors):

* `cortex_client.py:311-314` holds `_frames_sent` (+1 per `tts` sent, `:458`)
  and `_ends_seen` (+1 per `audio.end`, `:540`).
* the run ends when `send_end()` has been called and `_ends_seen >=
  _frames_sent` (`:387-411`, `:535-542`), with a 3 s idle backstop
  (`:58-63`, `:413-433`).

A driven Pi sends exactly **one** `tts` request. So:

* **one pair per reply** → `1 >= 1` at exactly the right moment. The Pi's
  accounting is **unchanged** — no edit to the counting, no backstop firing,
  no warning.
* **one pair per clause** → `_ends_seen` reaches 1 at the *first* clause,
  `_end_signaled` is already true (the brain finishes writing long before the
  speaker finishes speaking), the reader `break`s, `audio_chunks()` returns,
  and `_StreamingSpeakSession.end()` closes the socket
  (`audio_subprocess.py:724-734`). Every reply would be truncated to its
  opening phrase.

A second benefit falls out: `cortex_client.py:531-534` rebuilds the resampler
on every `audio.start`, discarding its tail and phase, so one pair means the
reply is resampled phase-continuously instead of being reset at every clause
boundary. The 200 ms sentence pause still goes out — as zero PCM *inside* the
one utterance, where it reads as the pause it is.

The same reasoning fixes the other terminals. `tts_cancel` mid-reply yields one
`audio.cancelled` and **no** `audio.end`; a TTS backend failure yields `error`
then the one `audio.end` that the single request bought; and a reply that
synthesises to nothing still sends a bare `audio.end`, because the client is
owed exactly one end and its reader counts one without a preceding
`audio.start` — without it the Pi waits out its 3 s idle backstop.

Two races fell out of that and are settled deterministically, both found by
the smoke and then pinned by tests: the queue worker and the cancelling caller
both wake on the same cancelled clause task, so `_end_audio` refuses to force
an end once the socket is `_driven_done` (otherwise a cancel could be followed
by an `audio.end`), and `_finish_turn` takes the reason from whoever cancelled
rather than from whoever reached it first (otherwise a cancelled turn's ledger
row could say `audio_end`).

#### The cut

`ClauseCutter` gained the brief's floor (`tts.py`, `FIRST_CUT_MIN_WORDS = 8`,
`BRAIN_VOICE_TTS_FIRST_MIN_WORDS`): the **first** cut takes a sentence mark at
any length, or a clause mark (`, ; :` or a dash) only after eight words, with
the existing forced cut at 70 characters as the backstop. After the first cut
the policy is unchanged — sentence marks, forced at 200.

The floor applies to the clause marks only, and that is deliberate: making a
sentence end wait for eight words would push a short reply's first audio to
its *second* sentence, which is the opposite of the lever. It changes drive
mode too, and one existing test moved with it: a reply of "Sure, I can do
that." now goes to the engine whole rather than as "Sure," and then the rest.
Without the floor the engine got one word, synthesised it in ~150 ms, and left
the speaker dry until the next clause had been decoded.

#### Part D's hook, wired for real

`brain/turn/pacing.py` landed while this was being written, so the hook is not
a comment: `VoiceSession` attaches a `SpeechProgress` to `pacing.PROGRESS` for
its session when it becomes the speaker (driving or driven), `reset()`s it per
turn, calls `note_emitted(speech)` in `_on_delta` after the tag strip, and
`note_spoken(item.text)` in `_speak` once the clause's frames have gone to
`send_bytes` — exactly the four call sites `pacing.py`'s docstring asks for.
`aclose` detaches, and `SpeechProgressRegistry.detach` ignores a stale one, so
two overlapping sockets on a session cannot unhook each other. The import is
inside the call, as `Turn`'s is: `brain.turn` pulls in the run engine, which
is this gateway's peer and not its dependency.

#### The record

The `turn_marks` row (Part A.2) gained `driven: bool` and an `attach` mark,
with `attach_to_first_clause_ms` and `attach_to_first_audio_ms` in the chain.
A driven socket carries no transcript, so `attach` is its anchor — the moment
the Pi handed it the reply.

#### The smoke: it works against the real engines

`bench/10/partC/00-driven-smoke.txt`, three turns, dev brain on
127.0.0.1:8095 with its own store, `brain.service` untouched, live Tier A
(vLLM 0.28.0, `tier-a`) and the real `tts-qwen3-vc` container on :8013.
`bench/10/partC/driven_smoke.py` plays both halves of the Pi: one `chat.send`
on `/robot` and one `{"type":"tts","driven":true}` on `/v1/realtime`.

From the ledger rows, ms from `attach`:

| turn | reply chars | first_delta | first_clause | first_audio | last_audio | reason |
|---|---|---|---|---|---|---|
| 1 | 47 | 608 | 1446 | 2202 | 3714 | `audio_end` |
| 2 | 549 | 631 | 2140 | 5691 | 42140 | `audio_end` |
| 3 | 463 | 628 | 2126 | 5681 | 6226 | `tts_cancel` |

From the socket, ms from the end of `chat.send`:

| turn | ack | first delta | **audio.start sent** | run terminal | audio.end |
|---|---|---|---|---|---|
| 1 | 2 | 249 | 1843 | 1197 | 3354 |
| 2 | 3 | 250 | 5310 | 19712 | 41759 |
| 3 | 2 | 247 | 5300 | 17617 | *cancelled* |

Exactly one `audio.start` and one `audio.end` on every turn. Turn 2 is the
proof that the gateway owns the reply after the brain has finished it: the
terminal `run_state` landed at 19.7 s and the audio ran to 41.8 s — 22 s of
speech the Pi never had to orchestrate, on a 38.1 s reply. Turn 3 is the
barge-in: `tts_cancel` 0.5 s into playback was answered with
`audio.cancelled`, nothing after it, and `reason: tts_cancel` on the row.

**Where the wait goes, and it is not the gateway.** Turn 1 is the mode working
as designed: a 47-character reply reached its cut at 1.45 s and its first
audio 756 ms later. Turns 2 and 3 show
`first_clause_to_first_audio_ms` of 3551 and 3555 for clauses of different
lengths — and an earlier run of the same smoke gave 3556, 3560 and 3560 for
three more. A constant that does not scale with the text is not synthesis.
Measured against an idle box, the same container answers the same text in
**561 ms** direct and **592-615 ms** through the gateway's own adapter (the
first request of a socket pays 1973 ms for the lazy httpx client). So the
first chunk costs 0.6 s idle and 3.55 s while Tier A decodes the same reply, a
factor of 5.9 — task 09 Part D saw the same effect from the other side ("the
TTS engine ran at 1.4 to 2.4 times real time while Tier A decoded ... and 0.6
to 0.9 once decode stopped"). Two consequences: **C.1's chunk-8 setting *is*
the size of that first chunk**, so C.3 must measure with it in service; and
**Part D's experiment has a second reason to exist**, because most of the wait
after the cut is decode contention rather than speech.

**The honest limit on the cut.** The gateway cannot cut earlier than the reply
gives it a place to cut. Turn 1's whole first sentence — "I'll check the
latest briefing for the weather." — carries no clause mark, so the first cut
*was* its sentence end, and at 47 characters the 70-character forced cut would
not have fired either. Turn 3's reply opens "Mine's the kind that starts slow
— a cup of something hot, ...": the dash falls at seven words, below the
floor, and the cut lands on the comma at twelve. `REWRITE-PLAN.md` 6.1 already
says the reply template must open with a short clause; these turns are the
measurement that says it must.

#### What changed

| File | What |
|---|---|
| `brain/src/brain/gateway_voice/driven.py` | new: `RunObserver`, `RunObservers` — the per-session run watcher and the attach |
| `brain/src/brain/gateway_voice/session.py` | `attach_driven`, the `SpeechSink` pair, `_begin_audio`/`_end_audio` (the one-pair rule), driven cancel, the pacing hook |
| `brain/src/brain/gateway_voice/tts.py` | `FIRST_CUT_MIN_WORDS`, `FIRST_CLAUSE_MARKS`, `ClauseCutter._first_boundary` |
| `brain/src/brain/gateway_voice/server.py` | builds the observer registry, hands it to every session |
| `brain/src/brain/gateway_voice/config.py` | `driven_speech` (`BRAIN_VOICE_DRIVEN_SPEECH`), `tts_first_min_words` |
| `brain/src/brain/gateway_voice/protocol.py` | `tts_driven()` builder |
| `brain/src/brain/gateway_voice/marks.py` | `driven` on the row, `attach` mark and its two chain spans |
| `docs/contracts/voice-protocol-v1.md` | section 10, "v1.1 additions": the field, play-only mode, the frame sequence, the terminals, compatibility |
| `docs/contracts/voice-protocol-v1.schema.json` | `tts.driven`, optional boolean |
| `deploy/brain.env.example` | the two new keys with their reasons |
| `bench/10/partC/` | `driven_smoke.py`, `00-driven-smoke.txt`, `PI-PATCH-SPEC.md` |

#### The tests

`tests/contract/test_voice_protocol_v1.py` section 7, twelve new cases, all
against the real route over a real WebSocket with the engines stubbed:

`test_a_driven_socket_speaks_a_run_it_did_not_submit`,
`test_the_driven_first_cut_honours_the_eight_word_minimum`,
`test_a_short_driven_reply_cuts_at_the_sentence_end`,
`test_first_audio_is_sent_before_the_run_is_over` (a `SteppedRunEngine` that
holds the terminal until the test lets go, so "first audio before the run
ended" is an assertion and not an artefact of the stub, and the second clause
is shown joining the *same* utterance),
`test_tts_cancel_mid_driven_stream_is_audio_cancelled_and_no_audio_end`,
`test_a_driven_socket_attaches_mid_run_and_speaks_the_unspoken_text`,
`test_a_driven_reply_with_nothing_to_say_still_ends`,
`test_a_v1_tts_with_text_still_works_and_is_still_one_pair_per_clause`,
`test_a_driven_request_with_no_run_watcher_is_tts_unavailable`,
`test_driven_speech_off_refuses_the_attachment`,
`test_the_driven_turn_writes_its_own_ledger_row`,
`test_the_speech_progress_hook_counts_what_was_emitted_and_spoken`.
`test_every_builder_produces_a_valid_frame` now covers `tts_driven()`, and
every frame in every one of these is validated against the schema twice — in
the server (`debug_frames=True`) and in the test.

Two existing harnesses moved with the eight-word floor, because their scripted
reply ("Sure, ", "I can do that. ") is now one clause and they read two
`audio.end`s: `tests/test_turn_marks.py`'s `ScriptedRunEngine` gained a third
part so it still speaks the two clauses its assertions describe, and
`test_emotion_tags_are_stripped_and_become_instruct` now reads the one
`audio.end` there is and asserts the single clause by name.

`uv run pytest`: **409 passed** in 16.5 s. `uv run ruff check .`: clean.

#### Not done here, and why

The Pi patch itself: another agent owns `~/Repos/RRRobot` and the deploy
tooling this task, so the robot half is a written specification rather than a
diff (`bench/10/partC/PI-PATCH-SPEC.md`: the flag, the five edits with their
file:line anchors, the frames to expect, what must not change and how to prove
it, and the 150-line budget — the estimate from reading the source is 45 to
75 lines, almost all in `voice/cortex_client.py`). Two risks are recorded
there rather than pre-fixed: the Pi's echo gate measures `ECHO_FRESHNESS_S`
from the last *text* delta, and driven audio outlives the text by more than v1
did; and the 3 s idle backstop would cut a reply if the gateway ever went
quiet for 3 s after `send_end()`.

### C2 (Pi patch): play-only behind `TTS_DRIVEN_BY_GATEWAY`

The robot half of C2, built 2026-09-06 to `bench/10/partC/PI-PATCH-SPEC.md`
and the contract's §10 (v1.1). **Written and committed, not deployed**: Part B
phase 2 restarts the brain and owns that window, so the deploy is a plan
(`bench/10/partC/DEPLOY-PLAN.md`) rather than a result. The flag is not in
`body/env/overrides.env` yet, deliberately — a deploy run before that plan is
followed cannot turn the mode on by accident.

#### The branch and the commit

| | |
|---|---|
| Repository | `~/Repos/RRRobot` — **Ryan's; branched, committed, never pushed** |
| Base | `main` @ `eeebaf7` ("Update hardware descriptions in README.md"). The brief calls it `master`; the branch there is `main` |
| Branch | `hexapod/tts-driven`. The brief and the spec both say `hexapod/play-only`; the C.2 instruction as amended named `hexapod/tts-driven`, and that is what exists |
| Commit | `487a4db` — "voice: play-only TTS behind TTS_DRIVEN_BY_GATEWAY (contract v1.1 §10)" |
| Diff | `bench/10/partC/pi-patch.diff` (`git diff main..hexapod/tts-driven`); the record is `bench/10/partC/pi-patch.txt` |

`robot/pyproject.toml` was dirty on arrival — `version = "0.2.556"` → `"0.2.561"`,
the patch bump RRRobot's deploy script makes on every build, left by this
task's own deploys. It was **left exactly as found**: not stashed, not
reverted, not committed. The commit names only the four files below, so a
`git checkout main` returns the tree to the state the deploy tooling left it in.

#### The diff: 57 lines across 4 files, against a 150-line cap

```
robot/.env.sample                        |  3 +++
robot/src/rrrobot/audio_subprocess.py    |  6 +++++
robot/src/rrrobot/config.py              |  7 ++++++
robot/src/rrrobot/voice/cortex_client.py | 41 +++++++++++++++++++++++++++-----
4 files changed, 51 insertions(+), 6 deletions(-)
```

**51 added + 6 removed = 57 changed lines** (182 lines in the diff file
including context and headers). The cap **held**, at 38 % of it and inside the
spec's own 45–75 estimate. Roughly half of the 41 lines in `cortex_client.py`
are comment: the four one-line behaviour changes each carry the reason they are
safe, because the reason is the counter arithmetic and it is not obvious from
the line.

The five edits, as specified:

| # | Where | What |
|---|---|---|
| 1 | `config.py` after `TTS_INSTRUCTIONS_ENABLED` | `TTS_DRIVEN_BY_GATEWAY`, the same `os.getenv(...).lower() == "true"` idiom, **default false**; documented in `robot/.env.sample` next to the cortex block |
| 2 | `audio_subprocess.py:1536` | `driven=config.TTS_DRIVEN_BY_GATEWAY` on the `CortexWebSocketTTSClient(...)` call — the one place the flag is read, since `cortex_client.py` imports no config and still does not |
| 3 | `cortex_client.py` | the flag threaded factory → `open_session` → `CortexTtsSession(driven=...)`, stored as `self._driven` with a `driven` property; and in `_ensure_open`, right after the reader task, **one** `{"type":"tts","driven":true}` sent as the first frame on the socket with `self._frames_sent += 1`, guarded by `_driven_sent` so a reconnect cannot send a second |
| 4 | `cortex_client.py` | `send_text` and `flush_sentence` return immediately when driven; `send_end` skips only the `_pending_text` flush and keeps `_end_signaled`, the `_ends_seen >= _frames_sent` check and the watchdog arming |
| 5 | `audio_subprocess.py:628` | `_StreamingSpeakSession.start()` awaits `_ensure_open()` when the session is driven — nothing else would ever open the socket now that `send_text` is a no-op, and the gateway wants the request near the head of the reply |

Nothing in the reader was touched: `audio.start`, the PCM path, `audio.end`,
`audio.cancelled`, `error` and `_end_watchdog_loop` are correct as written for
one sent frame and one pair, which is the whole reason the shape is one pair
per *reply*. `_send_frame`, `add_segments`, the filler cadence, the barge-in
clobber and the echo gate's `_current_tts_text` (fed from the command stream,
not the socket) are all untouched. With the flag off the process takes the same
branches it takes today.

#### Static checks: `bench/10/partC/static-checks.txt`

* `python3 -m py_compile` on the three edited `.py` files: **OK**.
* **ruff**: RRRobot pins no version and has no lint target, and a current ruff
  reports **125 pre-existing findings** on these three files (mostly UP045,
  `Optional[X]` against `target-version = py311`). The meaningful check is
  branch vs `main` on the same ruff and the same files: **identical, finding
  for finding — the patch adds none.**
* **The test suite was not run.** `robot/pyproject.toml` pulls
  `reachy_mini>=1.7.0`, `fastrtc[vad]`, `opencv-python-headless` and `gradio`;
  a `uv sync` of that workspace is a large network install of a robot SDK for a
  box with no robot, and the brief asked for static checks only. Instead a
  throwaway venv (`uv venv`, python 3.11, numpy + websockets + python-dotenv,
  never the system python) ran the driven session against a **stub websocket**
  — `bench/10/partC/check-driven-session.py`, no robot, no gateway, no app, no
  network. It asserts the four things the accounting depends on and passes:

  | | |
  |---|---|
  | flag off | the wire is unchanged — per-clause `{tts,text,flush}` frames, `_frames_sent` == their count |
  | flag on | the wire is **exactly** `[{"type":"tts","driven":true}]`, `_frames_sent == 1`, `chars_sent == 0`, and `send_end()` still sets `_end_signaled` and arms the watchdog |
  | reconnect | a second `_ensure_open` leaves `_frames_sent` at 1 |
  | threading | `CortexWebSocketTTSClient(driven=True).open_session().driven` is `True`, and the default is `False` |

#### The two risks: one pre-empted, one left

The spec recorded both as things to watch in the journal rather than pre-fix.
The budget had room for one of them and only one was safe to take.

1. **The 3 s idle backstop — pre-empted, +4 lines.** `_END_IDLE_GRACE_S` was
   sized for a *dropped per-clause* `audio.end`. Driven, it has to outlast a
   gap in **reception** mid-reply, which is a different quantity, so a
   driven-only `_END_IDLE_GRACE_DRIVEN_S = 10.0` is selected in
   `_end_watchdog_loop`. The v1 path keeps its 3 s exactly. This is the
   spec's own remedy ("raise the grace rather than change the counting"),
   taken one deploy earlier because the fix is smaller than the diagnosis.
2. **`ECHO_FRESHNESS_S` is measured from the last text delta — left.**
   (`audio_subprocess.py:2489-2491`, `config.py:290`, 5.0 s.) Driven audio can
   outlive the last delta by more than v1's did, so on a long reply the echo
   suppression can lapse while the robot is still audibly speaking; the symptom
   is a self-barge-in at the tail of a long reply. The fix stamps
   `_current_tts_text_last_add_t` from playback rather than from text — it
   changes the echo gate for **both** modes unless it is flag-gated too, and
   the echo gate is on the list of things this patch must not move. It stays a
   journal watch, and the flag flip is its rollback.

#### The deploy, when Part B phase 2 is done

`bench/10/partC/DEPLOY-PLAN.md` is the whole procedure. In short: check
`hexapod/tts-driven` out in `~/Repos/RRRobot` (the tool builds from the working
tree at the current checkout and records the commit in its preflight), append
`TTS_DRIVEN_BY_GATEWAY=true` to `body/env/overrides.env`, then
`make robot-pull-env` → `make robot-deploy DRY=1` → `make robot-deploy YES=1`,
which ships `rrrobot-0.2.562`. Verify `voice: socket <id> attached as driven
speech` in `brain.log` once per reply, and in the Pi journal one
`cortex tts: driven request` per reply, **no** `cortex tts send_text frame`,
the usual `ws-speak summary` per utterance, and no `forcing end after ... idle`
— the failure to look for is a reply truncated after its opening phrase.
Rollback is the flag to `false` in the robot's `.env` plus an app restart, with
**no redeploy** and the wheel left in place; the full rollback is
`make robot-rollback`, which takes the second-newest wheel — `rrrobot-0.2.561`,
the current `main` build — together with the second-newest deployed `.env`,
which is the one without the flag.


### C2 (deployed): the robot speaks a reply it never chunked

Written by the deploy agent, 2026-09-06 09:21–09:35 UTC, following
`bench/10/partC/DEPLOY-PLAN.md` end to end. Record:
`bench/10/partC/02-deploy-driven.txt`; the one-turn client is
`bench/10/partC/drive_one_turn.py`. **The check passed and the robot is left on
the driven build.**

#### The deploy

| | |
|---|---|
| Branch | `hexapod/tts-driven` in `~/Repos/RRRobot`. It was **already checked out** — the C.2 patch agent left the clone on the branch it committed — so the plan's `git checkout` was a no-op, run anyway to put the choice on the record |
| `git status --short`, before and after | ` M robot/pyproject.toml`, and nothing else, both times |
| HEAD, before and after | `487a4db095fc59bbed1740e41c67e4a2e27c3bf1` |
| Preflight | `commit 487a4db… (DIRTY WORKING TREE)` — the expected version bump, `0.2.556` → `0.2.561` on arrival |
| The override | one new key appended to `body/env/overrides.env` with a comment block naming the branch, the commit, the wheel and contract §10 (v1.1), and saying in as many words that `false` or the key's absence is v1 byte for byte |
| `make robot-pull-env` | no key-level change since the last deploy; `TTS_DRIVEN_BY_GATEWAY` shows in the "documented in `.env.sample` but not set on the robot" list, so it really is a new key |
| `make robot-deploy DRY=1` | masked diff is **one line**, an addition: `+ TTS_DRIVEN_BY_GATEWAY = true`. Four keys "already correct", one appended |
| `make robot-deploy YES=1` | exit 0, **38 s** wall |
| Wheel | **`rrrobot-0.2.562`**, sha256 `2e4c407ffde0c02c491ee91b1459926d5733ac2f236cc171f07ab4344b68e47e` |
| Secrets | `REACHYD_TOKEN` resolved from `~/.config/hexapod/robot-secrets.env` in the preflight, "values never printed"; absent from the diff because it did not change |
| Restart chain | daemon answered after **14 polls / 13.4 s**, `POST /api/apps/start-app/rrrobot` → **HTTP 200**, app `running` on the first poll |
| Sockets back | body **27 s** after the disconnect (09:22:49 → 09:23:16), voice **49 s** (→ 09:23:38), inside `body/deploy/README.md`'s 35–45 s / 56–66 s band |
| Wheel store | `0.2.561` (the rollback target, the current `main` build) and `0.2.562`; `0.2.560` pruned |

Confirmed on the robot, read-only over ssh: `rrrobot 0.2.562` in the apps venv,
and line 235 of `/venvs/apps_venv/lib/python3.12/.env` is
`TTS_DRIVEN_BY_GATEWAY=true` (mode 600).

The gateway prerequisite held throughout. `/health`'s voice block carries no
driven field — `path`, `enabled`, `drive_turns`, `port`, `stt_url` only — so the
check is the brain log's per-socket line, which says `driven_ok=True` on every
socket opened since the 09:12Z restart, including the robot's reconnect at
09:23:37. `BRAIN_VOICE_DRIVEN_SPEECH` is not set in `~/.config/hexapod/brain.env`,
so it is its default, `true`.

#### The turn: one LibriSpeech utterance, no Ryan

`bench/10/partC/drive_one_turn.py` opens a **microphone** socket on
`ws://127.0.0.1:18800/v1/realtime?session=reachy&drive=1` (token read in-process
from `brain.env`, sent as `Authorization: Bearer`, never in the URL and never
printed — the script renders it `<masked:43 chars>`) and streams
`~/corpora/librispeech/wav/4077-13751-0019.wav` — 2.920 s, 16 kHz mono PCM16, in
80 ms chunks at real time, then 1.0 s of silence. The reference transcript is
*"WHO BEGAN THE QUARREL WAS IT THE MORMONS"*, chosen because a question gets a
long enough reply to expose the failure mode the spec names.

The gateway heard it exactly: `final` = `"Who began the quarrel? Was it the
Mormons?"`, 42 characters, at 365 ms past end of speech. The reply was 1836
characters.

**The one caveat, and it is the client's, not the mode's.** A `?drive=1` socket
is *both* halves of contract 4.2 — its `final` becomes the `chat.send` **and**
it speaks the reply itself. Left open it would have synthesised the same reply a
second time, concurrently with the robot, on the one TTS container that C2
(gateway side) already identified as the contended resource. So the client
closes 1.0 s after `turn_end`, which unregisters its hub client and cancels its
own TTS while leaving the run untouched (the `Turn` is already with the run
engine, and the per-session `RunObserver` is reference-counted by the robot's own
long-lived microphone socket). The grace was meant to land before the first
clause and **missed by 438 ms**: `brain.log` shows two POSTs to `:8013` three
milliseconds apart, one from each socket, and the drive socket's was cancelled
432 ms later at the close. Its ledger row has **no audio marks at all** and it
received **zero PCM frames**, so nothing it did reached a speaker; the cost is
0.4 s of doubled load on the TTS engine at the reply's first clause. C3 should
use `--close-after 0.2`.

#### The verification

**The brain** (`~/.local/state/hexapod/log/brain.log`, token masked at source):

```
09:27:22,493 voice: turn ended (silence:0.35): 'Who began the quarrel? Was it the Mormons?'
             INFO: 10.0.0.43:35702 - "WebSocket /v1/realtime?token=<masked>" [accepted]
09:27:22,804 voice: socket open on session reachy (drive=False, driven_ok=True, vad=True)
09:27:22,829 voice: socket 4fa332a9 attached as driven speech
```

`attached as driven speech` **once**, for the one reply. Neither failure line
appears anywhere in the log: no `a driven 'tts' arrived but this brain has no run
watcher`, no `tts_unavailable`.

Nineteen POSTs to `:8013` between 09:27:22 and 09:30:10 — one the drive socket's
cancelled duplicate, **eighteen the driven socket's clauses, all inside one
utterance**. Under v1 those eighteen clauses would have been eighteen `tts`
frames from the Pi and eighteen `audio.start`/`audio.end` pairs.

**The Pi journal** (read-only ssh; the Pi's clock is +01:00, so 10:26–10:35 local
is the same window):

```
10:27:22.774 rrrobot.voice.cortex_client: cortex tts: driven request (gateway drives the whole reply)
10:30:10.891 rrrobot.audio_subprocess: ws-speak summary seq=r12a329224f7a-stream: wall=168.13s
             first_text_at=16ms spoken=2202 chars underrun_chunks=10 buffered_at_end=0
             ws_arrival[chunks=6440 slow=1493 max_gap=12273ms behind=128880ms]
```

| line | want | got |
|---|---|---|
| `cortex tts: driven request` | exactly one | **1** |
| `cortex tts send_text frame (N chars)` | **none at all** | **0** |
| `ws-speak summary seq=…` | one per utterance | **1** |
| `cortex tts: forcing end after %.1fs idle` | none | **0** |

`send_text frame` = 0 is the line that proves the flag reached the *process* and
not only the file.

**One `audio.start`, one `audio.end`.** The Pi does not log the pair, so it is
read three ways and they agree — and all three would fail loudly if the count
were wrong, because a second `audio.end` satisfies `_ends_seen >= _frames_sent`
(1 ≥ 1), the reader breaks, and the reply is cut at its opening phrase:

1. **The reply was spoken whole.** 1836 stored characters against 128.80 s of
   PCM (6 182 400 B at 24 kHz) is 14.3 chars/s — the ~15 chars/s
   `brain/turn/pacing.py` is written against. A truncated reply would have been
   a second or two of audio. The ledger row's `reason` is `audio_end`.
2. **One continuous run on the wire.** The single `ws-speak summary` reports
   `chunks=6440`; 6440 × 20 ms = 128.80 s, exactly the PCM the gateway sent, in
   one `seq`, `buffered_at_end=0`.
3. **The gateway's own marks.** One `first_audio` and one `last_audio` on the
   driven row. `session.py` sets `_driven_done` in `_end_audio` and
   `_speak_clause` returns early once it is set, so a second `audio.start` would
   have left seventeen of the eighteen clauses unspoken.

**The ledger** (`bench/10/turn_chain.py` against a `sqlite3` `.backup` copy of
the live store, so nothing touched the database the brain is writing). Two rows,
one run `r12a329224f7a` — which is itself the mode working:

```
           end of speech      anchor             run     role      reason   chars   eos>final   eos>tts req   eos>audio     audio    pcm s
2026-09-06T09:27:22.128Z  speech_end   r12a329224f7a    drive      closed      42       0.365         1.795           -         -     0.00
2026-09-06T09:27:22.828Z      attach   r12a329224f7a   driven   audio_end       0           -         1.094       4.652   135.589   128.80
```

The driven row carries `driven: true`, anchor `attach` (a driven socket has no
transcript, so the attach is its anchor — the moment the Pi handed it the reply),
`transcript_chars: 0`, `pcm_bytes: 6182400`, `reason: audio_end`.

#### The timings, on the end-of-speech clock

The two rows are anchored differently by design, and the attach is 700.0 ms after
end of speech (09:27:22.828Z − 09:27:22.128Z), so the driven marks move onto the
same clock by adding 700 ms.

| mark | from end of speech | source |
|---|---|---|
| **end of speech** (VAD `speech_end`) | 0.0 ms | drive row anchor |
| endpointer commit | 352.0 ms | drive row |
| `final` / `turn_end` | 365.2 ms | drive row |
| turn submitted (`chat.send`) | 365.4 ms | drive row |
| first `assistant_delta` | 618.7 ms | drive row |
| Pi opens its TTS socket, sends the driven request | 646 ms | Pi journal 10:27:22.774 |
| **driven attach** accepted | 700.0 ms | driven row anchor |
| **first clause** to the TTS engine | **1793.7 ms** | driven row, attach + 1093.7 |
| **first audio sent** to the robot | **5352.4 ms** | driven row, attach + 4652.4 |
| **`audio.end`** (last PCM sent) | **140 941.7 ms** | driven row, attach + 140 241.7 |
| robot finished playing | 168 763 ms | Pi `ws-speak summary`, 09:30:10.891Z |

and within the reply: first clause → first audio **3558.6 ms**, first audio →
last audio **135 589.4 ms**, **128.80 s** of PCM for **1836** characters.

Three things worth saying, and one that is not:

* **This is one turn.** It is a shape check, not a distribution. The ten-turn
  comparison against task 09's 2.07 s and 5.03 s is C3's, and C3 must run it with
  the drive socket closed early — or with a harness that does not
  double-synthesise at all.
* **First clause → first audio is 3558.6 ms.** C2 (gateway side) measured 3551
  and 3555 ms on its smoke and 3556 / 3560 / 3560 on the run before it, against
  561 ms direct to an idle container. This is a sixth reading of the same
  constant: the wait after the cut is TTS decode contention with Tier A, not
  synthesis of the clause. It does not scale with the text and the driven mode
  does not touch it.
* **The gateway fed the robot at 0.95× real time** — 135.6 s of streaming for
  128.8 s of audio — and the speaker paid for it: `underrun_chunks=10`, and
  168.8 s of wall to speak 128.8 s of audio. That is task 09 Part D's loaded RTF
  seen from the robot's end. The driven mode neither caused it nor fixed it; it
  is what Part D exists to attack.

#### The idle backstop earned its four lines on the first real turn

The Pi reports `max_gap=12273ms` — a 12.27 s gap in **reception** inside one
utterance. No `forcing end` fired, because the patch selects
`_END_IDLE_GRACE_DRIVEN_S = 10.0` when driven.

That particular gap sits *before* `send_end()` (the speaker-buffer log has a
matching 12.0 s hole at 10:27:33.078 → 10:27:45.111, and the run's terminal was
not until 09:28:26.9), and the watchdog is only armed by `send_end()`, so 10 s is
not what saved it. But the reception gaps *after* `send_end()` were not small
either: the clause POSTs in that stretch are up to **8.3 s** apart
(09:29:16.760 → 09:29:25.017, and 7.6 s at 09:28:54.785 → 09:29:02.370), and the
watchdog is refreshed by received frames rather than by POSTs. Under v1's 3 s
grace this reply would have been cut. The spec left this as a journal watch and
the patch pre-empted it; on the evidence of turn one, correctly.

#### The three behaviours that must not have moved

One turn cannot exercise all three. What it does and does not say:

* **Self-barge-in at the tail of a long reply** — the `ECHO_FRESHNESS_S` risk the
  spec left unfixed — **did not happen**, on a 168 s reply, which is far past the
  5.0 s freshness window measured from the last text delta: the run's terminal
  was 09:28:26.9 and the robot went on speaking until 09:30:10.9, **104 s of
  audio after the last delta**. `grep` for barge / interrupt / clobber / cancel /
  echo across the whole journal window returns nothing. One negative on one reply
  is not a clearance, but it is the first real measurement of the risk and it is
  the worst case the mode can produce.
* **Mid-reply barge-in and the clobber beep**: not exercised. Nothing barged in.
* **Filler / thinking cadence**: not exercised. The first delta was 618.7 ms
  after end of speech, inside the coordinator's 1 s timer, so the thinking loop
  had no reason to fire.

#### Two unplanned human turns, and the backstop again

Between 09:32 and 09:36Z somebody in the room spoke to the robot — not this
agent, and no script of ours was running. Both turns took the deployed driven
path, and they are the only turns on this build that came from a real voice at a
real microphone rather than a WAV pushed down a socket.

| turn | reply | one utterance | wall | underruns | max reception gap |
|---|---|---|---|---|---|
| `'Hello Reggie.'` | 525 spoken chars | 1512 chunks = 30.24 s | 42.05 s | 3 | 3555 ms |
| `'Oh my god.'` | 59 spoken chars | 244 chunks = 4.88 s | 7.18 s | 1 | 542 ms |

Two driven attaches, two `cortex tts: driven request`, two `ws-speak summary`
lines, **zero** `send_text frame`, **zero** `forcing end`. Neither reply was
truncated. The two `clobber-gate` lines in the window are the gate *allowing* the
human's speech while the robot was not speaking
(`clobber=False tts_speech=False allow=True reason=ok`), not barge-ins — a
mid-reply barge-in still has not been exercised on this build.

The first of those replies shows a 3555 ms reception gap, over v1's 3 s grace
again on a 30 s reply. **Two of the three replies spoken on this build have shown
a gap that v1's backstop would not have survived.**

#### What is left running, and how to undo it

The robot is on **`rrrobot-0.2.562` with `TTS_DRIVEN_BY_GATEWAY=true`**, both
sockets up, app state `running`, brain `/health` `ok`. Nothing was rolled back.
`~/Repos/RRRobot` is left on `hexapod/tts-driven` at `487a4db` with
`robot/pyproject.toml` dirty at `0.2.562` — the deploy script's own bump, as
before. Nothing was committed and nothing was pushed.

Rollback, cheapest first. `make robot-rollback ARGS=--env-only` restores the
second-newest file in `body/env/history/` — the tool globs `*.env`
(`robot_rollback.py:121-122`), so that is `20260906T092208Z-pull.env`, the
robot's own live file as pulled minutes before this deploy, which does not carry
the key — and restarts the app itself; **the 0.2.562 wheel stays**. Editing the
key to `false` on the Pi's `.env` and restarting the app is the same thing
without the tooling. Either way, set the line in `body/env/overrides.env` back to
`false` or the next merge puts `true` straight back. The full rollback,
`make robot-rollback YES=1`, takes `rrrobot-0.2.561` — the current `main` build —
with that same `.env`.


### C3: ten turns through the deployed driven path

Written by the C.3/D measurement agent, 2026-09-06 09:52–09:59 UTC. Raw output:
**`bench/10/runs/c3-continuous/`** (`NOTES.md` first; then `measure.md`,
`chain.txt`, `arm-table.txt`, `ledger-audit.txt`, `feed.jsonl`,
`store-snapshot.sqlite`, `pi-journal.txt`, `box-before.txt`, `box-after.txt`).

Ryan was not at the robot, so the brief's fallback ran: ten recorded LibriSpeech
utterances from task 04's manifest fed into the gateway with `mic_feed.py` as the
microphone, the Pi's real TTS socket left in place, timings from the new ledger
rows.

```
uv run python bench/10/mic_feed.py --drive-speak 0 \
    --out bench/10/runs/c3-continuous --label c3-continuous \
    --turn-timeout 420 --driven-grace 240
uv run python bench/10/pi_summary.py --chain bench/10/runs/c3-continuous/chain.json \
    --ssh pollen@10.0.0.43 --journal-out bench/10/runs/c3-continuous/pi-journal.txt \
    --out bench/10/runs/c3-continuous/measure.md --label c3-continuous
python3 bench/10/runs/arm_table.py bench/10/runs/c3-continuous/store-snapshot.sqlite \
    bench/10/runs/c3-continuous/run_ids.txt
```

The brain is the one restarted at 09:47:59Z with the pre-measurement fixes
(`bench/10/logs/brain-restart-premeasure.txt`), `MainPID=216503`, `NRestarts=0`,
unmoved across the run. `BRAIN_DECODE_PACING` is absent from
`~/.config/hexapod/brain.env`, which `pacing.py` reads as `off`; the
`decode_pacing` ledger query returns **no rows** over the whole snapshot, so
continuous is confirmed from the store and not only from the env file.

**The two harness defaults that were raised.** `--turn-timeout 420` (from 180)
and `--driven-grace 240` (from 10), identically on both Part D arms. Both bound
only how long the harness waits before moving on; neither touches the brain, the
gateway or the Pi. The reason is the shape of the deployed path: `mic_feed.py`
treats the *drive* row as "the turn is over" — it is written when the run
terminates, i.e. when decode ends — and then waits `--driven-grace` for the Pi's
row, which is written at `audio_end`, when the last PCM has gone out. C.2's one
turn had the run terminal at ~64 s from end of speech and the last audio at
~141 s, a 77 s gap. At the default 10 s grace every reply longer than about ten
seconds would have lost its driven row, and the driven row is where `first_audio`
lives. The same 10 s plus an 8 s gap would also have started utterance *n+1*
while the robot was still speaking reply *n*, putting two decodes and two
syntheses on the box at once and making Part D's underrun counts a measurement of
overlap. Both arms therefore run one turn at a time, end to end.
`bench/10/README.md`'s C.3 command should carry these two values.

**`speak=0` did what it says.** Every `drive` row carries `pcm_bytes = 0`,
`measure.md` reports "10 spoken by the Pi's driven socket, 0 by the gateway's own
drive socket", and its "gateway socket's own duplicate speech" section — which
renders only when a drive row has audio marks — is absent. The reply was
synthesised once, on the deployed single-speaker path, which is the first time
these numbers have been taken without the doubled TTS load.

**Nothing else was on the box.** Five units active before and after, both robot
sockets ESTAB throughout, `free -h` unmoved, no `loadgen` / `gpu_sample` /
`stream_feed` / `tts_feed` process, and `nvidia-smi --query-compute-apps` during
the run showing only Tier A (55,853 MiB), Tier B (20,356 MiB), NeMo-Speech
(1,114 MiB), the TTS container (5,949 MiB) and the desktop. The ledger over the
window holds **11** `model_gateway` rows, every one `tags.consumer='turn'`.

#### The turns

| # | input | s | transcript (STT) | run | eos→final | →submit | TTFT | →first TTS req | →first audio sent | →audio.end | audio | PCM s | Pi wall | underruns | behind | tok | tok/s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 5639-40744-0009 | 2.375 | Mother dear father, do you hear me? | `rcdf3da591530` | 0.393 | 0.000 | 0.265 | 1.768 | 5.463 | 34.57 | 29.108 | 28.36 | 39.98 | 2 | 27.1 s | 102 | 6.46 |
| 2 | 4970-29095-0034 | 5.810 | Why should I rust and be stupid and sit in an action because I am a girl? | `r337c32bf6bb7` | 0.393 | 0.000 | 0.260 | 0.978 | 1.765 | 2.51 | 0.749 | 1.64 | 2.93 | 1 | 0.7 s | 5 | 11.44 |
| 3 | 6829-68769-0028 | 3.290 | He is supposed to sign all the checks of the concern. | `r68261f2174bf` | 0.393 | 0.000 | 0.260 | 1.858 | 5.536 | 42.89 | 37.358 | 34.56 | 48.69 | 6 | 35.2 s | 135 | 6.25 |
| 4 | 8455-210777-0029 | 3.085 | Thinking of all this, I went to sleep. | `r3db36b5cebb7` | 0.393 | 0.000 | 0.269 | 1.964 | 5.648 | 14.52 | 8.871 | 11.20 | 15.67 | 0 | 8.3 s | 43 | 8.23 |
| 5 | 1580-141083-0008 | 4.305 | The proof was in three long slips. I had left them all together. | `rd3f8a2da003b` | 0.364 | 0.000 | 0.264 | 2.921 | 6.619 | 22.88 | 16.266 | 18.32 | 25.82 | 1 | 15.4 s | 74 | 6.92 |
| 6 | 121-127105-0032 | 3.170 | Yes, but that's just the beauty of her passion. | `r1185b7a6d0b1` | 0.393 | 0.000 | 0.268 | 2.561 | 4.228 | 9.47 | 5.240 | 7.20 | 10.79 | 0 | 4.9 s | 29 | 10.01 |
| 7 | 8455-210777-0054 | 2.520 | The letter ran as follows. | `rddae7f9d0202` | 0.398 | 0.000 | 0.260 | 1.166 | 1.960 | 3.42 | 1.460 | 2.52 | 3.87 | 1 | 1.4 s | 7 | 11.18 |
| 8 | 7021-85628-0005 | 5.015 | *split* → I may as well go and visit the king. | `r4f5cf208b192` | — | — | — | *−1.274* | *1.799* | *57.37* | 55.566 | 32.00 | 87.13 | 0 | 16.4 s | 97 | 6.05 |
| 9 | 4446-2273-0001 | 4.660 | They asked him to come to see them in Chelsea, and they spoke very tenderly of Hilda. | `r2b377db23849` | 0.372 | 0.000 | 0.259 | 1.843 | 5.441 | 14.46 | 9.024 | 12.16 | 36.69 | 0 | 6.2 s | 39 | 8.67 |
| 10 | 1089-134686-0037 | 5.210 | In the silence their dark fire kindled the dusk into a tawny glow. | `r9e94a53f10f5` | 0.396 | 0.000 | 0.265 | 2.459 | 6.160 | 31.74 | 25.579 | 26.48 | 35.85 | 1 | 20.3 s | 92 | 6.80 |

Seconds unless the column says otherwise. `→audio.end` is total turn time, end of
speech to the last PCM the gateway sent. `Pi wall`, `underruns` and `behind` are
the robot's own `ws-speak summary` line for that run. `tok/s` is
`completion_tokens` over `total_ms − ttft_ms` — first delta to last delta, which
on the driven topology is the whole stretch the TTS engine spends synthesising
the same reply, so it is the brief's "Tier A tokens per second while TTS runs".

**Utterance 8 was split into two turns by the endpointer**, and it is the one row
that cannot be read straight. Input 8's reference is `SEEING THAT I AM SO FINE I
MAY AS WELL GO AND VISIT THE KING`; the gateway produced `r523c769fb362`
('Seeing that I am so fine.') at 09:56:10.481Z and `r4f5cf208b192` ('I may as
well go and visit the king.') at 09:56:13.652Z. The harness recorded the second,
whose mic row therefore carries `chars=0` and no `speech_end` — `turn_chain.py`
anchors it on `first_delta` and the cross-row arithmetic yields a negative
`eos→first TTS request`. Two driven rows in the window also carry that run id,
because the Pi's per-reply socket for the first half was still attached when the
second run started and a driven row's run id is filled in from the session's
current run. **Not a human turn**: both transcripts are halves of the WAV the
harness streamed, 3.2 s apart, and no other run in the window is unaccounted for.
Turn 8 is excluded from the percentiles below and italicised above; the finding
about the driven row's run id under overlap is carried to "Findings for other
briefs".

#### Against task 09

Nine clean turns; all ten give the same two p50s and the same two p95s, because
turn 8's values fall outside those ranks either way.

| span | n | p50 | p95 | min | max | task 09 |
|---|---|---|---|---|---|---|
| end of speech → **first TTS request** | 9 | **1.858 s** | 2.921 s | 0.978 | 2.921 | 2.071 s |
| end of speech → **first audio sent** | 9 | **5.463 s** | 6.619 s | 1.765 | 6.619 | 5.030 s |
| end of speech → `final` | 9 | 0.393 s | 0.398 s | 0.364 | 0.398 | 0.395 s |
| `final` → chat.send | 9 | 0.000 s | 0.000 s | — | — | 0.011 s |
| chat.send → first delta (TTFT) | 9 | 0.264 s | 0.269 s | 0.259 | 0.269 | 0.245 s |

**First TTS request improved by 0.21 s; first audio did not improve.** Two things
have to be said about that comparison before it is read as a regression.

* **The two numbers are not the same event.** Task 09's 5.03 s is "first audio
  *played* on the robot", an upper bound with 500 ms of slack from the Pi's
  speaker-buffer sampler, because first audio *sent* was not recorded anywhere
  (task 09 D.3: `VoiceSession.marks` was "written and never read"). This 5.46 s
  is first audio **sent**, taken from the ledger row Part A.2 added — the thing
  task 09 could not measure. Sent is strictly earlier than played, so like for
  like the driven path is better than the gap suggests, by an amount nobody has
  measured yet.
* **The inputs are harder.** Task 09's warm-cache p50 is over six short spoken
  turns of 3 to 8 words; these ten are LibriSpeech sentences of 5 to 15 words
  that the assistant answers at length (5 to 135 completion tokens, p50 74),
  and `first clause → first audio` is the constant ~3.55 s of TTS-under-decode
  contention C.2 measured four times. The stage that moved is the one the lever
  was aimed at: the gateway's own first-clause cut now fires (task 09 D.2
  recorded it as "inert on this path"), and `TTFT → first clause` fell from
  1.413 s to 1.201 s at the p50, on much longer replies, with
  `final → chat.send` collapsing from 11 ms to 0 because the Pi is no longer in
  the submit path.

The stage-by-stage chain at the p50, against task 09's:

| stage | task 09 | here |
|---|---|---|
| end of speech → `final` | 0.395 s | 0.393 s |
| `final` → chat.send | 0.011 s | 0.000 s |
| chat.send → TTFT | 0.245 s | 0.264 s |
| TTFT → first clause complete | 1.413 s | 1.201 s |
| first clause → first audio | ≤3.653 s (played) | 3.605 s (sent) |
| **total** | **5.030 s (played)** | **5.463 s (sent)** |

`first clause → first audio` is 3.605 s here against C.2's 3551, 3555, 3556, 3558
and 3560 ms — a seventh reading of the same constant (the count in the findings
list is the corrected one; this section and C.2 deployed each undercounted the
earlier smoke run's two separate 3560 ms turns). It is not synthesis of the
clause (561 ms direct to an idle container); it is the TTS engine contending with
Tier A's decode, and it is now 66 % of the whole first-audio budget. **That
single number is where the next second of latency is**, and Part D exists because
of it.

#### The Pi's playback

| run | wall | spoken | underruns | behind | chunks | slow | max gap | buffered at end |
|---|---|---|---|---|---|---|---|---|
| `rcdf3da591530` | 39.98 s | 449 | 2 | 27.1 s (68 %) | 1418 | 212 | 3679 ms | 0 |
| `r337c32bf6bb7` | 2.93 s | 13 | 1 | 0.7 s (23 %) | 82 | 2 | 513 ms | 0 |
| `r68261f2174bf` | 48.69 s | 679 | **6** | 35.2 s (72 %) | 1728 | 245 | 3661 ms | 0 |
| `r3db36b5cebb7` | 15.67 s | 137 | 0 | 8.3 s (53 %) | 560 | 17 | 766 ms | 0 |
| `rd3f8a2da003b` | 25.82 s | 299 | 1 | 15.4 s (60 %) | 916 | 75 | 1198 ms | 0 |
| `r1185b7a6d0b1` | 10.79 s | 127 | 0 | 4.9 s (45 %) | 360 | 11 | 607 ms | 0 |
| `rddae7f9d0202` | 3.87 s | 31 | 1 | 1.4 s (35 %) | 126 | 3 | 537 ms | 0 |
| `r523c769fb362` *(the split's first half)* | 64.95 s | 77 | 6 | 53.8 s (83 %) | 1600 | 52 | 12866 ms | 48288 |
| `r4f5cf208b192` | 87.13 s | 375 | 0 | 16.4 s (19 %) | 1336 | 375 | 68 ms | 160 |
| `r2b377db23849` | 36.69 s | 213 | 0 | 6.2 s (17 %) | 608 | 143 | 65 ms | 160 |
| `r9e94a53f10f5` | 35.85 s | 355 | 1 | 20.3 s (57 %) | 1324 | 176 | 2402 ms | 0 |

**12 underruns over the ten turns**, `behind` 135.8 s in total — both over all
ten replies, the split's first half excluded — and a `behind` p50 of 52.9 %
of the reply's own wall **over the nine clean turns** (over all ten it is
45.3 %; the p50 follows this section's turn-8 exclusion, the two totals do
not). Task 09's nine turns had 7 underruns and a `behind`
p50 of 62 %; the driven mode neither caused nor fixed the skipping, which is what
C.2 predicted from one turn and what Part D was written to attack. **Two** of
the ten replies show a `max_gap` over 3 s (3679 and 3661 ms) and a third is just
under it (2402 ms) — the reception gap v1's 3 s idle backstop would have cut — so
C.2's judgement that the driven patch's 10 s grace earned its four lines holds
over ten more replies, on two clear cases and one near miss.

### Pre-measurement fixes

Two defects found while reading `bench/10/README.md`'s "Part C.3 / D
measurement" against the code, both of which would have made the C.3 and D
numbers measure something other than the deployed path. Fixed on 2026-09-06,
before any measurement was taken. **The brain must be restarted to load them**
(`brain.service`; Ryan restarts it, as Part D's arms already require).

#### 1. A `drive=1` socket spoke the reply as well as submitting it

`?drive=1` was one flag for two things: this socket's `final` becomes the turn
(`session.py:_emit_final` → `submit_turn`) **and** this socket speaks the reply
(`start()` registers a hub client → `_pump_brain` → `_on_delta` → `ClauseCutter`
→ TTS down the same socket). With the Pi attached as a driven speaker — the
deployed topology — every reply was therefore synthesised **twice** on the one
`tts-qwen3-vc` engine, and every C.3/D number taken with the harness attached
carried the contention of that second synthesis.

The fix is a query flag on the voice socket, `?speak=0`, defaulting to `1` so
today's behaviour is byte-identical unless it is asked for
(`gateway_voice/server.py:_query_flag`, `VoiceSession.speak`). A `speak=0`
socket:

* still submits its `final` as the turn and still forwards `partial`, `final`,
  `turn_end` and `error` — the transcript half of the socket is untouched;
* synthesises nothing from the reply: `_on_delta` strips the tags, then returns
  before the cutter, so no clause is enqueued, no `audio.start` / `audio.end`
  goes out and not one PCM frame is sent;
* still writes its `turn_marks` row with the whole submit chain — `speech_end`,
  `first_partial`, `commit`, `final`, `submit`, `first_delta` — and no
  `first_clause` / `first_audio`, because it produced no audio. `pcm_bytes` is
  0. The audio half of the turn is the Pi's own row, joined as Part A.2 says;
* does not own the session's `SpeechProgress`. The socket that actually speaks
  does (below).

`bench/10/mic_feed.py` gained `--drive-speak 0`, which appends `&speak=0`, and
`bench/10/README.md`'s C.3 and D commands now use it. It supersedes
`--close-at-final`, which bought the same single-speaker path at the cost of a
microphone row with no run id.

#### 2. Paced decode never engaged on the deployed topology

`BRAIN_DECODE_PACING=paced` would have measured nothing. Three things had to
line up and none of them did:

* `engine.py:_stream` resolved the session's `SpeechProgress` **once**, at the
  run's start, and held that object for the whole reply;
* the Pi opens one socket per reply (contract 2.3) and sends its driven `tts`
  when the reply *begins*, so the hook it attached did not exist when the run
  started — the run had already taken the continuous path;
* a `drive=1` socket that had attached one first blocked nothing but held the
  registry entry, and on close the driven socket detached, leaving the registry
  empty for the next turn. So turn *n+1* was no better off than turn *n*.

The fix has two halves.

**(a) The engine re-resolves the hook at every burst boundary** — and inside
the wait, so a wait whose hook has been replaced or removed ends rather than
holding the reply against speech nobody is going to produce
(`engine.py:_stream_paced`, `_await_buffer`). A boundary that resolves to
nothing is simply not gated. The run-start decision is unchanged and still
decides *whether* to burst at all: a session with no hook takes the continuous
path, which is what a text-only `/robot` turn, the conformance client and the
prefix warm want.

**(b) The hook is the session's, not the socket's.** `driven.RunObserver` —
which is already per session and reference-counted by the open voice sockets —
now holds it: it attaches a `SpeechProgress` to `pacing.PROGRESS` when the
first voice socket on the session opens, resets it on every
`user_message_ack` (one turn, one buffer, so a reply that is never spoken
cannot leave a full buffer for the next turn to wait on), and detaches it when
the last socket closes. `VoiceSession` attaches the session hook when it opens
if a run watcher is present (a driven attach is expected) or if it will speak
itself; only a build with no run watcher at all — no hub, or
`BRAIN_VOICE_DRIVEN_SPEECH=0` — falls back to the old socket-owned hook.

Who *feeds* it is tracked separately, and it is last speaker wins: a driven
attach `claim`s the accounting, so the Pi's per-reply socket takes
`note_emitted` / `note_spoken` from a `drive=1` socket that was also speaking,
and releases it on close. A socket that is not the claimed speaker feeds
nothing, which is what keeps one reply from being counted twice with the
harness attached, and what makes `speak=0` correct rather than merely quiet.

The result on the deployed topology: the hook is up from the robot's microphone
socket, so a run is paced from its start; the driven socket that attaches
mid-run is honoured from the next burst boundary; and turns 2 to 10 are paced
with no harness socket in the speech path at all. With no voice socket on the
session, `paced` still degrades to continuous.

#### Tests

`tests/contract/test_voice_protocol_v1.py`, section 7b:

* `test_a_speak_zero_drive_socket_submits_the_turn_and_speaks_none_of_it` — a
  `?drive=1&speak=0` socket and the Pi's driven socket on one session: the mic
  socket's frames end at `final` / `turn_end` with no `audio.*` and no binary,
  its row carries `commit`/`final`/`submit`/`first_delta` and no
  `first_clause`/`first_audio` with `pcm_bytes == 0`, the driven socket speaks
  the reply, every clause is synthesised exactly once, and the session's
  unspoken buffer counts the reply once.
* `test_a_drive_socket_still_speaks_the_reply_by_default` — the default is
  unchanged: the drive socket's row has `first_clause`/`first_audio` and
  `pcm_bytes > 0`, and with the Pi attached each clause reaches the engine
  twice, which is the defect the flag exists to avoid.
* `test_the_session_hook_outlives_the_socket_that_speaks_with_it` — the hook is
  up on the microphone socket alone before any reply, is the same object across
  two replies on two per-reply sockets, is reset per turn, and is gone when the
  last voice socket closes.

`tests/rules/test_decode_pacing.py` (fake clock, scripted bursts):

* `test_a_hook_attached_mid_run_is_honoured_from_the_next_burst` — a run
  holding on the hook it started with is released when the speaker's hook
  replaces it, and the next boundary is gated on the new one; the
  `decode_pacing` ledger row records `bursts == 3`.
* `test_a_second_turn_paces_on_the_hook_the_first_one_left` — socket churn
  between turns costs the next turn nothing: both turns are paced, `bursts`
  is `[2, 2]`.

`make test` 414 passed (409 before these two fixes), `make lint` clean.

## Part D: decode paced to speech

### Implementation

Written by the Part D agent, 2026-09-06 08:20–08:55 UTC. Code:
`brain/src/brain/turn/pacing.py` (new), `brain/src/brain/turn/engine.py`
(`_stream` and the burst loop), `brain/src/brain/turn/turns.py`
(`Run.bursts`), `brain/src/brain/gateway/types.py` and
`gateway/gateway.py` (`continue_final_message`), `brain/src/brain/app.py`
(the knobs and the wiring), `deploy/brain.env.example`. Tests:
`tests/rules/test_decode_pacing.py`. Live probe:
`bench/10/partD/continuation_probe.py`, output
`bench/10/partD/00-continuation-probe.txt` and
`bench/10/partD/01-cache-block-check.txt`.

**The two arms.** `turn.decode_pacing` is `BRAIN_DECODE_PACING`, **default
`off`**.

- `off` — one `stream_turn` with `max_tokens` at the reply cap
  (`BRAIN_MAX_TOKENS`, 512), consumed to the end. Unchanged from task 08.
- `paced` — the same reply in bursts. Each burst is one streaming request
  with `max_tokens` = `BRAIN_PACING_BURST_TOKENS` (40, about a sentence),
  and burst *k+1* is issued only once the Pi's unspoken text buffer has
  fallen under `BRAIN_PACING_BUFFER_S` (6.0 s) of speech at
  `BRAIN_PACING_CHARS_PER_S` (15, task 09 Part D's measured rate).

**The frames are identical.** `docs/rules/brain-core.md` section 1 is a
per-run contract — one `user_message_ack`, N `assistant_delta` with `seq`
from 0, one terminal `run_state` — and *a burst is not a run*. Bursts are
invisible to `_emit`, to the run id, to the delta sequence, and to the
`runs` rows (still `PENDING`, `STREAMING`, terminal). Deltas are emitted the
instant they arrive, exactly as in the continuous path, so the Pi's clause
cutter and its first-audio path see the same bytes in the same order — later.
`tests/rules/test_decode_pacing.py::test_off_and_paced_without_a_speaker_are_frame_identical`
compares the two arms frame for frame.

**The continuation mechanism: `continue_final_message`, verified live.**
Burst *k+1* sends the same prefix messages plus the reply so far as a final
`assistant` message, with vLLM's `continue_final_message: true` (which the
gateway always sends together with `add_generation_prompt: false`; vLLM
rejects the pair otherwise). The engine resumes that message in place rather
than starting a new one. `TurnRequest` gained one field,
`continue_final_message: bool = False`, omitted from the body when False, so
no other caller's request shape changed. `stop` was already on `TurnRequest`
and is **not** used: a `stop` string is removed from the output, so cutting
on a sentence mark that way would eat the mark. The burst is truncated
post-hoc instead.

The probe drives it through `ModelGateway` itself so the shape under test is
the one the run engine sends
(`uv run python bench/10/partD/continuation_probe.py`, Tier A =
`unsloth/Qwen3.8-27B-NVFP4` on vLLM 0.28.0, driver 580.173.02, kernel
6.17.0-1032-nvidia, 2026-09-06 08:35 UTC). Six chained bursts of 40 tokens on
a 1.9k-token prefix produced one continuous reply, each burst picking the
sentence up mid-flow:

```
'A hexapod robot is a machine with six legs. It looks like a large insect.
 ... The gait is the walking pattern. A common gait is the tripod gait.
 ... Six legs offer a big advantage. With six legs, the robot always has
 three points of contact. ... It is robust.'
```

and `prefix + carry == the join of every burst so far` held at every
boundary (asserted inside the probe).

**The cache holds, but in blocks — and this is the number Part D's
measurement has to price.** The brief expected `cached_tokens` on burst 2 to
be at least burst 1's `prompt_tokens`. **It is not**, and the reason is
task 01's cache granularity showing up here:

| burst | prompt | cached | uncached | completion |
|---|---|---|---|---|
| 1 | 1974 | 1568 | 406 | 40 |
| 2 | 2014 | 1568 | 446 | 40 |
| 3 | 2054 | 1568 | 486 | 40 |
| 4 | 2094 | 1568 | 526 | 40 |
| 5 | 2134 | 1568 | 566 | 40 |
| 6 | 2174 | 1568 | 606 | 40 |

`cached_tokens` never falls and never rises: the engine reuses the prefix in
whole blocks of **1,568 tokens** and everything past the last block boundary
is re-prefilled. Re-run with the prefix doubled
(`PROBE_RULES=120`, 08:50 UTC, `bench/10/partD/01-cache-block-check.txt`) it pins to
`3136 = 2 x 1568`, which is what makes it a block size rather than a cap.

So a paced burst costs `(volatile tail + reply so far) mod 1568` tokens of
prefill, growing by the burst size each time until the next boundary is
crossed. At task 03's ~1 ms of TTFT per uncached token on this box, a 40-token
burst on top of task 08's ~355-token tail starts at ~0.4 s and rises. That is
the price paced decode pays for the underruns it may remove, and it is
exactly what the ten-turn comparison below has to weigh. It is *not* a reason
the mechanism is wrong: the alternative (a fresh request per sentence with no
continuation) re-prefills the whole 14.4k prefix.

**The unspoken text buffer.** `SpeechProgress` in `pacing.py` is two
counters and a rate: `emitted_chars` (reply text that has left the brain,
tags and cues already stripped, because `[EMOTION:curious]` is never spoken)
minus `spoken_chars` (text whose audio has been handed to the Pi's socket),
divided by `chars_per_s`. That is deliberately *what has been sent to the Pi
versus what the TTS has consumed*, not the TTS adapter's own queue depth: the
queue is empty while a clause is being synthesised and that is the moment the
speaker is most at risk of running dry.

The voice session owns both sides of it — it sees every `assistant_delta` on
the hub and it is the thing that writes PCM frames — so **the voice session
updates the hook and the engine only reads it**. The engine reaches it
through `SpeechProgressRegistry` (`turn.pacing.PROGRESS`, one process-wide
instance, keyed by `session_id`), which is why no constructor between
`app.py` and `gateway_voice/session.py` had to change.

**Degrade to continuous.** A session with no `SpeechProgress` attached has no
speaker to pace against, so `paced` takes the continuous path for that turn:
a text-only `/robot` turn, the task 08 conformance client, the prefix warm.
Stated as a rule because the alternative is a hang — a turn waiting on a
buffer that never drains.

**Stopping, aborting, the watchdog.** A burst that returns fewer tokens than
it was allowed is the model finishing (`finish_reason: stop` read off the
token count; the gateway's delta types carry no finish reason and this does
not need one). A burst that returns nothing, or the reply cap being spent,
also ends the loop; `max_tokens` still bounds the whole reply, and the last
burst is shortened to fit it. **A burst boundary and every nap of a paced
wait re-arm the 120 s inactivity watchdog**, because waiting on the speaker
is not the provider stalling. `chat.abort` is unchanged and authoritative: it
cancels the drive task inside whichever burst is open, closes that burst's
stream, and finalizes `ABORTED` — one terminal, as ever.

**The sentence cut.** `pacing.cut_at_sentence_end` splits a burst into
`(whole sentences, the partial tail)` and the engine carries the tail into
the next burst's prefix text, so `prefix + carry` is always exactly the text
emitted so far and nothing is lost or sent twice. The boundary rule is the
TTS adapter's own — `ClauseCutter._first_mark` and `SENTENCE_MARKS` from
`gateway_voice/tts.py`, **imported, not restated**, so "3.14" and "e.g." are
not sentence ends in one place and are in the other. A mark at the very end
of a burst is not taken as a boundary, because the burst may have stopped
inside "..." or "3."; it is carried and the next burst finishes it.

**Where the burst count is recorded.** `docs/contracts/store.md` gives `runs`
a fixed column list and no `json` column, and this is an experiment that may
be switched off again, so the count goes to `ledger` with `source='gateway'`
— the same place and the same reasoning as `stripped_cues` — one row per
paced run:

```json
{"event": "decode_pacing", "run_id": "r...", "session_id": "reachy",
 "mode": "paced", "bursts": 7, "burst_tokens": 40, "buffer_s": 6.0,
 "chars_per_s": 15.0, "wait_s": 4.31,
 "prompt_tokens": 13895, "cached_tokens": 10976, "completion_tokens": 271}
```

The **sums** over the bursts also land on the terminal `runs` row through its
existing `prompt_tokens` / `cached_tokens` / `completion_tokens` columns, so
`select ... from runs` still prices the turn and the ledger says how many
requests it took. A continuous run writes no such row, which makes its
absence the query for "this turn was not paced".

**What the voice session must call — and does.** The hook shipped here so the
wiring would be four lines and no constructor changes; the Part C.2 agent
wired it in the same pass (see "Part D's hook, wired for real" above), so
these are the live call sites, not a proposal:

```python
from ..turn.pacing import PROGRESS, SpeechProgress

# where the socket starts driving turns (start(), drive mode on):
self._progress = SpeechProgress()
PROGRESS.attach(self.session_id, self._progress)     # PROGRESS.detach(...) in aclose()

self._progress.reset()                # in submit_turn(), with the other per-turn resets
self._progress.note_emitted(speech)   # in _on_delta(), AFTER parse_tags
self._progress.note_spoken(item.text) # in _speak(), once the clause's audio has gone out
```

`VoiceSession` attaches when it becomes the speaker (driving or driven) and
detaches in `aclose`. Any turn on a session with nothing attached still
degrades to continuous, which is the safe direction and is why this half
could be built without touching `session.py` while it was being edited.

**Knobs.** `BRAIN_DECODE_PACING` (`off` | `paced` | `paced_first_clause`,
default `off`; the third value was added by "Addendum fixes" §3 below and any
other value still reads as `off`, so a typo in the env file cannot turn an
experiment on in front of a person), `BRAIN_PACING_BURST_TOKENS` (40),
`BRAIN_PACING_BUFFER_S` (6.0), `BRAIN_PACING_CHARS_PER_S` (15),
`BRAIN_PACING_FIRST_BURST_TOKENS` (24, `paced_first_clause` only). All five are
in `deploy/brain.env.example`. **The deployed value is `off`**, set by the
restart at 11:39:18Z after the three-arm rerun measured all three
(`bench/10/runs/addendum/restart-final-off.txt`, and "The knob's final
position" under the rerun below).

**Tests** (`tests/rules/test_decode_pacing.py`, 23 cases, all offline with a
`ManualClock` and a scripted per-burst gateway):

- `test_cut_at_sentence_end_is_the_tts_boundary_rule` (7 cases, including the
  decimal and the mark-at-the-end),
- `test_three_bursts_lose_and_duplicate_nothing` — the continuation prefix of
  each request is exactly the text emitted so far, `max_tokens` is the burst
  size, `continue_final_message` is off on burst 1 and on after,
- `test_the_run_frames_are_one_ack_deltas_and_one_terminal` — one ack, one
  `seq` sequence, one terminal, three `runs` rows,
- `test_the_next_burst_waits_for_the_unspoken_buffer` — 10 s unspoken holds
  burst 2, 30 s of clock alone does not release it, 90 characters of audio
  sent does,
- `test_the_watchdog_counts_burst_boundaries` — 300 s of held decode, no
  `stall-timeout`,
- `test_paced_degrades_to_continuous_without_a_progress_hook` and
  `test_a_lookup_that_raises_degrades_to_continuous`,
- `test_the_knob_off_is_the_continuous_path_unchanged` (default and explicit
  `off`) and `test_off_and_paced_without_a_speaker_are_frame_identical`,
- `test_abort_mid_burst_ends_the_run_once`,
- `test_a_gateway_error_mid_reply_ends_the_run_as_error`,
- `test_tokens_are_summed_over_bursts_and_the_count_is_in_the_ledger`,
- `test_the_reply_cap_bounds_the_bursts` (8 + 8 + 4 under a 20-token cap),
- `test_speech_progress_is_emitted_minus_spoken_at_the_rate`,
- `test_the_registry_is_per_session_and_a_stale_detach_is_a_no_op`,
- `test_the_mode_knob_reads_off_unless_it_says_paced`.

`uv run pytest`: **409 passed** in 16.5 s. `uv run ruff check .`: clean.
(Review note: this section is bylined 08:20–08:55 UTC, but a whole-suite 409 was
not reachable until 09:10Z — `tests/test_turn_marks.py` hung until Part B phase 2
cleared it, and Part B phase 1 measured 399 of 408 at 08:34Z. The 409 here was
captured later than the byline and has no raw file under `bench/10/partD/`; the
evidenced counts are Part B phase 2's 409 at 09:10:31Z
(`bench/10/partB/02-brain-restart.txt`) and the final 414
(`bench/10/runs/make-test-after-measurement.txt`).)
(The suite must be run one at a time on this box: two concurrent `make test`
runs deadlocked each other for 14 minutes at the same point, which is what the
830 s KeyboardInterrupt in this session's scrollback was.)

### Measurement (addendum rerun, three arms)

#### First run (superseded)

Kept verbatim, because it is the record of the deadlock the addendum fixes
were written for and of the arm that could not be run to ten. Its numbers are
superseded by the three-arm rerun below, which was measured on the fixed
build; where the two disagree — and on underruns they disagree flatly — the
rerun is the measurement, and "The finding this rerun changes" below says why.
Its sub-headings are one level deeper than they were, so they stay inside this
block; nothing else in it was touched.


Written by the C.3/D measurement agent, 2026-09-06 10:01–10:17 UTC. Raw output:
**`bench/10/runs/d-paced/`** — `BLOCK.md` first, then `NOTES.md`, `measure.md`,
`chain.txt`, `arm-table.txt`, `ledger-audit.txt`, `restart.txt`,
`restart-restore.txt`, `pi-journal.txt`, `box-before.txt`, `box-after.txt`. The
side-by-side is **`bench/10/runs/COMPARISON.md`**.

**The sentence.** *Continuous wins, because paced does not finish turns: paced
removed every underrun — 0 across all three of its replies against 12 across the
continuous arm's ten — and reached first audio slightly earlier on the one turn
where both modes are comparable (4.559 s against a 5.463 s p50 on the same
input), but on turn 3 of ten it deadlocked the run for good, silenced the robot
mid-sentence and blocked every turn behind it, so `paced` does not become the
`REWRITE-PLAN.md` 6.1 rule and the knob is left `off`.*

##### How the arm was run, and how it ended

`BRAIN_DECODE_PACING=paced` was appended to `~/.config/hexapod/brain.env` (600
`ryan`; no other key read, written or printed; the other three knobs left at
their defaults — `BRAIN_PACING_BURST_TOKENS=40`, `BRAIN_PACING_BUFFER_S=6.0`,
`BRAIN_PACING_CHARS_PER_S=15`) and the brain restarted at 10:01:38Z: `/health`
200 at +1 s, both robot sockets ESTAB at +8 s (`restart.txt`). The same command
as C.3, the same ten inputs, the same two raised harness bounds.

**The paced fix engaged.** The `decode_pacing` check the README specifies returns
rows, with `bursts` > 1 on the replies worth pacing:

```
run=r53ddf690b874  mode=paced  bursts=1  wait_s=0.00    (a 30-token reply: one burst is correct)
run=r7494ed22b522  mode=paced  bursts=2  wait_s=6.73
run=r6e7fe784f159  mode=paced  bursts=4  wait_s=44.42
```

against **no rows at all** on the continuous arm. The session-level hook from
"Pre-measurement fixes" is doing what it was built to do: turns 2 and 3 paced
with the harness socket on `speak=0` and the Pi's per-reply socket as the only
speaker.

**Then run `rdd727ec05094` — input 3 — hung.** `PENDING` 10:04:12.122Z,
`STREAMING` 10:04:12.381Z, and **no terminal row ever**. Four bursts and seven
clause syntheses went out normally; after the burst that returned at 10:05:07.572
there is nothing in the brain log until 10:11:24 — no burst, no clause, no error,
no `stall-timeout` (a paced wait re-arms the 120 s inactivity watchdog on every
nap, by design). The robot's speaker buffer sat pinned at its 3000 ms high-water
mark until 11:05:21 local, drained to empty in 2.5 s, and then stopped: **no
`ws-speak summary` for that run and no `forcing end after … idle`**, because the
driven mode's 10 s backstop is armed only by `send_end()`, which never came. The
robot went silent mid-sentence and stayed that way. Turn 4's transcript was
produced at 10:11:24Z, after the harness's 420 s client timeout, and **was never
submitted** — the hung run holds the session and every turn behind it. The arm
was stopped at 10:13:37Z with a `SIGINT` to the harness's own pid.

##### The mechanism, from the code

A circular wait between the paced release threshold and the clause cutter's
forced-cut ceiling. `brain/` was not edited; this is read only.

* `engine.py:_await_buffer` releases the next burst when
  `SpeechProgress.unspoken_seconds()` falls under `BRAIN_PACING_BUFFER_S` — at
  the defaults, `6.0 s × 15 chars/s` = **90 characters** of emitted-minus-spoken.
* `pacing.py:SpeechProgress` counts `note_emitted` on every delta's speech text
  and `note_spoken` only when a **clause's** audio has gone out. Text sitting
  inside `ClauseCutter` is emitted and not spoken.
* `gateway_voice/tts.py`: `FIRST_CUT_MAX_CHARS = 70`, **`LATER_CUT_MAX_CHARS = 200`**.
  The cutter releases on a sentence mark or, failing one, at 200 characters.

So whenever a burst ends with the cutter holding **91 to 200 characters** that
carry no sentence mark, the engine sees 6.07–13.3 s unspoken and waits; the
cutter will not release those characters until more text arrives; more text
arrives only when the wait ends. `_await_buffer`'s own escape hatch — "the wait
ends the moment the session's hook stops being the one it started on" — cannot
fire, because the hook is now the **session's** and the Pi's microphone socket
keeps it alive indefinitely. **The release threshold is below the ceiling at
which text is guaranteed to reach the TTS**, and that inequality is the defect.
It is a property of the shipped defaults, not of the harness: utterances 1 and 2
completed through the same socket with the same flags, the hung run stopped
*between* bursts rather than at the start, and the harness only ever polls the
store read-only.

##### The brief's metrics, both modes

| metric | continuous (10 turns) | paced (3 replies) |
|---|---|---|
| **turns delivered of ten** | **10** | **2**, then the arm was stopped |
| replies measured | 10 | **3** — inputs 1 and 2 plus the first half of the utterance the endpointer split; three `decode_pacing` rows, three `FINAL` runs |
| eos → first TTS request, p50 | **1.858 s** (p95 2.921) | 0.981 s (n=1) |
| eos → first audio sent, p50 | **5.463 s** (p95 6.619) | 4.559 s (n=1) |
| **underruns, total** | **12** | **0** |
| underruns, per reply | 2, 1, 6, 0, 1, 0, 1, 0, 0, 1 | 0, 0, 0 |
| `behind` as % of the reply's own wall | p50 **52.9 %** (17–72) | 46.3 %, 87.8 %, 24.7 % |
| total turn time (eos → audio.end), p50 | **14.52 s** (max 42.89) | 10.59 s (n=1) |
| Tier A tok/s while TTS runs | p50 **6.92** (6.05–11.44), n=10 | 1.89–8.34 wall; **5.22–7.70** with `pacing_wait_s` subtracted |
| bursts per turn | n/a (no row) | **1, 2, 4** |
| `pacing_wait_s` per turn | n/a | **0.00, 6.73, 44.42 s** |
| prompt tokens per reply | 14,441–14,456 | 14,444 / 28,928 / **58,020** |

Per-turn tables for both arms, including the split-utterance caveats, are in
`bench/10/runs/COMPARISON.md`; the continuous arm's is also in C3 above.

##### What the numbers say beyond the sentence

**Paced does fix the underruns, and the mechanism is visible from both ends.**
Zero underruns on all three replies against twelve on ten, and the Pi's
`buffered_at_end` says the same thing from the other side: 48,128 and 48,256
samples still queued when the paced replies ended — the speaker riding its
3000 ms high-water mark for the whole reply — against 0 on eight of the ten
continuous replies. Task 09's "some skipping while the robot speaks" is decode
contention and pacing the decode is the right *shape* of answer.

**It costs prefill, heavily.** Wall decode falls from a 6.92 tok/s p50 to
1.89–8.34 tok/s, but most of that is the deliberate wait: with `pacing_wait_s`
subtracted the decode itself runs at 5.22–7.70 tok/s, i.e. no slower, and
arguably faster for having the TTS engine idle beside it. The real recurring cost
is the re-prefill this section already priced from the probe: **58,020 prompt
tokens for a four-burst 132-token reply** against 14,452 for a 92-token
continuous one. Four whole prefixes, because `cached_tokens` moves in
1,568-token blocks and everything past the last block boundary is re-prefilled
every burst — the measured confirmation of the probe's table.

**It costs `behind`, not first audio.** `behind` is *worse* under pacing on the
long replies (112.8 s over a 128 s reply, 87.8 % of its wall; the worst
continuous reply was 72 %), which is what pacing is: the audio is deliberately
made to arrive later. It buys the underruns by keeping the Pi's buffer full, not
by making the pipeline faster. First audio, the cost the brief expected, went the
other way — 4.559 s against 5.463 s on the same input, because a 40-token first
burst reaches a sentence boundary sooner than a 512-token stream does. One turn
is not a distribution, but it is enough to say the first-audio cost is not what
loses it.

**What loses it is that it does not finish.** One unrecoverable deadlock in ten
turns, with no timeout, no error, a robot silent mid-sentence and every later
turn blocked, is disqualifying whatever the underrun win.

##### The knob's final position

`BRAIN_DECODE_PACING=off` in `~/.config/hexapod/brain.env`, loaded by the second
and last restart at 10:16:45Z — `/health` 200 at +2 s, both robot sockets back at
+2 s, `MainPID=260027`, `NRestarts=0` (`restart-restore.txt`). That restart also
cleared the hung run, which is left in the store as a `STREAMING` row with no
terminal: the honest record. `off` is both the shipped default and the value the
C.3 arm was measured on, so the deployed brain is now exactly the configuration
C.3 measured.

##### The follow-up this leaves

The bug is an inequality, not a design fault, and the underrun result is good
enough to be worth returning to. Three candidate fixes, cheapest last:

1. treat text held inside `ClauseCutter` as spoken for the purposes of
   `unspoken_seconds` — the accounting is then "what the Pi still owes" in the
   sense the docstring already claims;
2. bound the wait, so a burst is issued anyway after some multiple of
   `buffer_s`, which makes the deadlock a hiccup instead of a hang;
3. require `BRAIN_PACING_BUFFER_S × BRAIN_PACING_CHARS_PER_S > LATER_CUT_MAX_CHARS`
   at startup — correct, but at 15 chars/s that is a 13.4 s buffer, which barely
   paces at all.

Then re-run these same ten inputs in both arms. Not done here: this task's rule
is no edits under `brain/`.

#### The rerun: three arms, ten turns each, one box state

Written by the addendum rerun agent, 2026-09-06 11:05–11:40 UTC, on the brain
restarted at 11:03:25Z with all three addendum fixes in it
(`bench/10/logs/brain-restart-addendum.txt`). Raw output:
**`bench/10/runs/addendum/`** — `COMPARISON.md` first, then per arm
`continuous/`, `paced/`, `paced_first_clause/`, each with `NOTES.md`,
`measure.md`, `arm-summary.md`, `arm-table.txt`, `ledger-audit.txt`,
`chain.json` / `chain.txt`, `pi-journal.txt`, `box-before.txt`,
`box-after.txt`, `mic_feed.stdout.txt`, `store-snapshot.sqlite`, and — for the
two arms that needed one — `restart.txt`. The knob restore is
`addendum/restart-final-off.txt`. The instruments are
`bench/10/runs/arm_table.py` (extended with first clause → first audio, prompt
tokens per turn and `prompt_tokens_per_burst`) plus three small scripts beside
the runs: `addendum/box_state.sh`, `addendum/ledger_audit.py`,
`addendum/arm_summary.py`.

**The sentence, one per arm.**

*`continuous` (`off`) leaves the underruns where they are lowest — 7 over ten
replies, 0.061 per 100 chunks — reaches first audio in a 5.648 s p50, finishes
in a 19.84 s p50, and pays one ~14.4 k prefix per turn (144,481 over the arm).*

*`paced` no longer deadlocks — all ten turns finished, input 3's run included,
the one that hung for good in the first run — but it no longer removes the
underruns either: **33** over ten replies, 0.208 per 100 chunks, 3.4× the
continuous rate, buying a slightly earlier first audio (5.048 s p50) and a
slightly later finish (20.91 s p50) for **3.3× the prompt tokens** (480,537,
up to 190,970 on one 13-burst reply).*

*`paced_first_clause` cuts first audio hard and consistently — **3.656 s p50**
against 5.648 s, in a 3.536–3.722 s band, because the opening burst is a fixed
24 tokens and the decoder then stands still while the first clause is
synthesised (first clause → first audio 2.119 s against 3.688 s) — finishes
every turn at a 19.32 s p50, and pays with **12 underruns over nine replies**
(0.209 per 100 chunks, the same rate as `paced`) and **2.0× the prompt tokens**
(289,228).*

**Every arm finished every turn.** Ten of ten in each, thirty runs, no run in
any window left without a terminal row. One turn in the `paced_first_clause`
arm (`r6083c58d4cf4`) ended `SILENT` — a terminal state, a reply that was empty
once tags and cues were stripped — so it contributed no audio; the other
twenty-nine are `FINAL`. That is the addendum's main result: the deadlock is
gone, on the same input that produced it.

#### The three-arm table

p50 over each arm's *clean* turns (a turn the endpointer split leaves its
second half with no `speech_end` anchor, so its eos-anchored numbers are
artefacts of the anchor; each `arm-summary.md` carries the all-turns p50
beside it and they agree closely).

| metric | `continuous` | `paced` | `paced_first_clause` |
|---|---|---|---|
| **turns that finished, of ten** | **10** | **10** | **10** (9 `FINAL` + 1 `SILENT`) |
| clean turns behind the p50 | 9 | 8 | 6 |
| eos → first TTS request, p50 | 2.231 s | **1.856 s** | 1.949 s |
| eos → first audio sent, p50 | 5.648 s | 5.048 s | **3.656 s** |
| first clause → first audio, p50 | 3.688 s | 3.114 s | **2.119 s** |
| total (eos → audio.end), p50 | 19.84 s | 20.91 s | **19.32 s** |
| **underruns, total** | **7** / 10 replies | 33 / 10 replies | 12 / 9 replies |
| underruns, per reply | 0,1,1,1,0,1,0,0,1,2 | 0,5,1,2,15,1,3,2,2,2 | 2,0,3,2,0,1,3,0,1 |
| underruns per 100 chunks | **0.061** | 0.208 | 0.209 |
| `behind` as % of the Pi's reply wall, p50 | **49.1 %** | 63.9 % | 68.4 % |
| Tier A tok/s while TTS runs, p50 | **7.25** | 3.51 wall (7.02–9.19 ex-wait) | 6.16 wall (6.09–8.53 ex-wait) |
| bursts per turn | n/a (no row) | 1,3,2,2,**13**,2,4,1,3,2 | 2,2,3,2,2,2,1,2,2,2 |
| `pacing_wait_s` per turn, p50 | n/a | 11.46 s | 0.75 s |
| **prompt tokens per turn, p50** | **14,448** | 28,936 | 28,918 |
| prompt tokens per turn, max | 14,455 | **190,970** | 43,432 |
| prompt tokens over the arm | **144,481** | 480,537 | 289,228 |
| prompt tokens per burst | n/a | one ~14.4 k prefix per burst, +40 each | one ~14.4 k prefix per burst, +24 then +40 |
| eos → final, p50 | 0.393 s | 0.393 s | 0.392 s |
| send → first delta (TTFT), p50 | 0.254 s | 0.254 s | 0.249 s |

#### `paced_first_clause` verified per turn, not only in the aggregate

Both halves of the mode's contract were checked on every turn from the
`decode_pacing` ledger row's new fields and the wall clock of each Tier A
request (`model_gateway` writes one ledger row per burst, so a burst started at
its row's `ts` minus its `total_ms`) —
`bench/10/runs/addendum/paced_first_clause/ledger-audit.txt`:

* **Burst 1 ended at the first clause boundary.** Burst 1 is exactly 24
  completion tokens (`first_burst_tokens`) on every turn, and burst 2's prefix
  is the base prefix plus 24 — `prompt_tokens_per_burst` `[14444, 14468]`,
  `[14450, 14474]`, `[14453, 14477]` … — so everything burst 1 produced was
  carried, nothing lost or sent twice. That the cut happened is visible in what
  follows: on eight of ten turns the engine then entered the first-audio wait
  (`wait_s` 0.752–0.754), which is reachable only once a clause has been
  emitted.
* **Burst 2 waited for first audio.** On those eight turns burst 2 started
  **0.169–0.192 s after** the `first_audio` mark — one poll interval, the
  shortest the wait can be — while burst 1 had started 3.1–5.9 s *before* it.
  From burst 3 on it is `paced`'s buffer rule again.
* **The two exceptions are the two the mode documents.** `r7f5994dd4183` found
  no clause boundary in 24 tokens and took the **one-shot extension**: a second
  request of 15 tokens issued back to back, `wait_s` 0.00, capped under
  `BRAIN_PACING_BURST_TOKENS`. `r6083c58d4cf4` produced one burst and a
  `SILENT` terminal: no clause to speak, so no second burst.
* **The mark order holds.** Every `turn_marks` row in the arm has `first_clause`
  before `first_audio`, by 0.9–3.9 s.

#### The planning session's 2.2 s prediction: not met, and the miss is instructive

Predicted **~2.2 s** to first audio for the first-clause arm = 0.4 s VAD +
0.25 s TTFT + ~1 s for a ten-token clause + 0.56 s of idle synthesis. Measured
**3.656 s p50**, **1.46 s over**.

| component | predicted | measured (p50) |
|---|---|---|
| eos → first TTS request (VAD + STT + TTFT + the opening clause) | ~1.65 s | **1.949 s** |
| first clause → first audio (synthesis, decoder idle) | 0.56 s | **2.119 s** |
| **eos → first audio** | **~2.2 s** | **3.656 s** |

The front half held: `eos → final` 0.392 s and TTFT 0.249 s are exactly where
the prediction put them. The whole error is the last term — **synthesising the
first clause costs 2.1 s on `tts-qwen3-vc` even with the decoder verifiably
standing still**, not the 0.56 s an idle engine was assumed to take. Pausing
the decoder does help (continuous pays 3.688 s for the same span), but the
remaining ~1.5 s is the TTS engine's own first-clause latency. **A sub-2.5 s
first audio on this box is a TTS problem, not a decode-schedule problem** — and
first clause → first audio is now the largest single term in the turn's latency
budget.

The prediction was right about direction and about which arm wins on first
audio: `paced_first_clause` is 1.99 s p50 earlier than continuous with a
four-times tighter spread.

#### The finding this rerun changes

The first run concluded "paced removes every underrun but does not finish".
With the deadlock fixed and ten turns measured instead of three, **the underrun
win does not survive**: three paced replies that happened to ride the Pi's
3000 ms high-water mark were not a distribution. The flush hook is part of the
reason — text that used to sit undelivered inside `ClauseCutter` (which is what
deadlocked the engine, and incidentally kept the speaker busy) is now released
promptly, so the Pi drains it and then waits on the next burst. Pacing at a 6 s
buffer and a 40-token burst hands the speaker less than it can drink, and the
Pi's `max gap` column shows the waits arriving as 3–11 s of silence. Both paced
modes lose on the same number at the same rate, which makes it a
buffer-sizing question rather than a mode question.

#### The knob's final position

**`BRAIN_DECODE_PACING=off`**, by the brief's rule: the winner is the mode that
removes the underruns without costing first audio *and* finishes every turn,
and **neither paced mode removes the underruns**. All three now finish every
turn, but both paced modes roughly triple the underrun rate, make `behind`
worse, and cost 2–3.3× the prompt tokens. `off` is the only arm that clears the
first clause of the rule, so it wins despite `paced_first_clause` beating it
decisively on first audio.

Set and loaded by the restart at 11:39:18Z — `/health` 200 at +1 s, both robot
sockets ESTAB at +2 s, `MainPID=323227`, `NRestarts=0`, and **no
`decode_pacing=` line in the brain's log**, which is how the process says `off`
(`bench/10/runs/addendum/restart-final-off.txt`). The deployed brain is
therefore the configuration arm 1 measured.

#### Hygiene, all three arms

* **No human turn landed in any window.** Every `turns` row in all three
  windows is a phrase of a WAV the harness streamed. There were five endpointer
  splits across the three arms — input 8 in arm 1; inputs 4 and 8 in arm 2;
  inputs 2, 7 and 8 in arm 3 — and each split half is excluded from that arm's
  percentiles (`clean = n` in `arm-summary.md`) and named in the arm's
  `NOTES.md`. The `model_gateway` ledger rows are **11 / 37 / 26**, every one
  `tags.consumer='turn'` — no ambient, no scene, no floor; the paced arms have
  more rows than runs because a paced run makes one request per burst.
* **Nothing else was on the box.** `box-before.txt` / `box-after.txt` per arm:
  the same five units active, both robot sockets ESTAB on the same ports and
  peer, `free -h` unmoved at 101 Gi used, no `loadgen` / `gpu_sample` /
  `stream_feed` / `tts_feed` process, and `nvidia-smi --query-compute-apps`
  showing only Tier A (55,853 MiB), Tier B (20,356 MiB), NeMo-Speech
  (1,114 MiB), the TTS container (5,949 MiB) and the desktop's remote-desktop
  daemon.
* **The knob was moved twice and restored once**, each time by rewriting only
  the `BRAIN_DECODE_PACING=` line of `~/.config/hexapod/brain.env` (600 `ryan`,
  97 lines before and after; no other key read, written or printed), followed
  by `systemctl --user restart brain` and a wait for `/health` and both robot
  sockets. All three restarts are recorded, and each names the mode the brain's
  own log says it loaded.
* **The Pi's token leak was masked again.** Each brain restart makes the robot
  reconnect and the Pi writes the voice token in clear on its own reconnect
  line; the value was replaced with `<masked>` in the two saved journal
  excerpts and a grep for an unmasked token over the whole of
  `bench/10/runs/addendum/` returns nothing. Arm 1's journal has no token at
  all, because that arm needed no restart. The Pi-side fix is still owed (see
  "Pi-side follow-up for the next Pi patch").

#### What is worth returning to

1. **The first-clause win is real and is the cheapest effect to keep**: two
   seconds off first audio, a four-times tighter spread, one extra prefill on a
   typical turn. If the underrun cost can be paid another way — a larger
   `BRAIN_PACING_BUFFER_S` from burst 2 on, or reverting to continuous after
   the first clause instead of staying paced — the mode becomes a candidate on
   its own merits.
2. **The TTS engine's first-clause latency (2.1 s with an idle decoder) is the
   next measurement**, and it is a `tts-qwen3-vc` measurement, not a brain one.
3. **A burst-count cap** would bound the 13-burst, 190,970-prompt-token reply
   the `paced` arm produced at the 512-token reply cap.

### Addendum fixes

Written 2026-09-06 by the addendum agent, on the box, under `brain/` this time.
`make test`: **429 passed** (414 before), `make lint` clean, both run once and
alone. **The brain must be restarted for any of this to reach the running
service** — nothing below is live until it is.

#### 1. The paced deadlock: option (a), a flush the cutter honours

The release condition now accounts for text held in the cutter, by asking the
speaker to release it rather than by moving the threshold.

* `SpeechProgress` gains `set_flush(callable)` / `request_flush()`
  (`brain/src/brain/turn/pacing.py`). The speaker registers "cut what you are
  holding and speak it"; the call returns whether there was anything to release.
* `VoiceSession._flush_cutter` is that callable
  (`brain/src/brain/gateway_voice/session.py`). It is synchronous and
  non-blocking — the caller is the run engine's drive loop — and spawns
  `_cutter.flush()` plus the same `_speak_clause` the run's terminal frame
  would have used. It is registered in `_progress_if_speaker()`, the one place
  that knows the cutter and the hook belong to the same reply, and cleared when
  the socket gives the accounting up.
* `RunEngine._await_buffer` calls it **only after a whole poll interval in
  which the buffer did not move at all** — read as "the speaker is idle with
  text pending only in its cutter". A reply whose clauses are draining normally
  never reaches it, so nothing is cut mid-sentence to buy the fix; after a
  flush the wait re-checks at `PACING_POLL_S` instead of sleeping out the
  backlog.

Option (b) — clamping the release threshold to
`LATER_CUT_MAX_CHARS / chars_per_s` = 13.3 s — was **not** taken. It is one
line, but it removes the deadlock by removing the pacing (it releases every
burst the shipped 6 s buffer was meant to hold), and it would have rewritten
three existing cases that encode the 6 s rule. The reasoning is in
`pacing.py`'s docstring and in `_await_buffer`'s, so the rejected option stays
on the record beside the taken one.

**The reproducing test** is
`tests/rules/test_decode_pacing.py::test_a_reply_without_sentence_marks_does_not_deadlock`:
a scripted three-burst reply with **no sentence punctuation anywhere**, and a
real `ClauseCutter` between `note_emitted` and `note_spoken` (the missing
coverage the review named — the original 23 cases moved both counters by hand,
so text was never *held*). Burst 1 is over the 70-character first-cut ceiling,
so the cutter makes its first cut and switches to the 200-character later rule;
burst 2 then leaves it holding 124 characters, which is over the 90-character
release threshold and under the forced cut. Against the pre-fix engine it fails,
after 40 s of fake clock and with no timeout of any kind:

```
>       assert gateway.opened == 3, "every burst went out"
E       AssertionError: every burst went out
E       assert 2 == 3
```

— the run still `STREAMING`, no `run_state` frame, and the last 124 characters
never spoken: the block of `bench/10/runs/d-paced/BLOCK.md` in fourteen lines
of test. After the fix the burst loop completes, the reply is emitted whole,
the run ends `FINAL` and the cutter is empty. Two more guard it:
`test_a_draining_speaker_is_never_cut_mid_sentence` (a normal reply reaches
`request_flush` zero times and keeps its sentence boundaries) and
`tests/contract/test_voice_protocol_v1.py::test_the_flush_hook_speaks_the_clause_the_cutter_is_holding`
(the hook is really registered on the deployed socket, and the tail really is
synthesised).

#### 2. The driven row's run id, when two runs overlap

Finding 8/11 above: "the Pi's per-reply socket for reply *n* is still attached
when run *n+1* starts, and its `turn_marks` row is stamped with the session's
current run". The id was re-read from `RunObserver.run_id` on **every** delta
(`session.py:on_run_text`), and the observer's id is the session's current run.

The row now carries the run whose deltas the socket actually spoke, taken once
from the first text it is handed and never again; text and terminals belonging
to any other run are ignored, because a driven socket speaks exactly one reply
(contract 2.3). `RunObserver._begin` also drops the sinks that were bound to the
run that just ended — without that, reply *n*'s socket was still handed run
*n+1*'s deltas, which marked them `consumed` and cost the socket that was opened
*for* reply *n+1* its opening words.

`tests/test_turn_marks.py::test_a_driven_row_keeps_the_run_it_spoke_when_the_next_run_overlaps`
stages the overlap directly — two `VoiceSession`s on one `RunObserver` and a TTS
engine that holds reply A's clause open while run B is acked, because it is a
race no websocket test can stage. A's row keeps A, B's row gets B, and run B's
words go to run B's socket only. Pre-fix:

```
>       assert by_socket[a.socket_id]["run_id"] == RUN_A
E       AssertionError: assert 'rbbbbbbbbbbbb' == 'raaaaaaaaaaaa'
```

#### 3. A third knob value: `BRAIN_DECODE_PACING=paced_first_clause`

`off` and `paced` are unchanged. The third value pays the first-audio cost
where it actually is: burst 1 ends at the **first clause boundary** — the
gateway cutter's own rule, `ClauseCutter._first_boundary` imported as
`pacing.cut_at_first_clause`, so the eight-word floor and "a sentence end
anywhere" hold in one place — and burst 2 waits not for the buffer but for the
speaker to report that the **first audio chunk has been sent**
(`SpeechProgress.note_first_audio_sent()`, called from `_begin_audio` where the
`first_audio` mark is taken). From burst 2 on it is `paced` exactly, deadlock
fix included.

The opening burst is issued at `BRAIN_PACING_FIRST_BURST_TOKENS` (**24**) and
truncated post-hoc at the boundary with the remainder carried, exactly as
`cut_at_sentence_end` does for `paced`; if no boundary has arrived it is
extended **once**, capped in total at `BRAIN_PACING_BURST_TOKENS` — at the
shipped 24 and 40 that is one request of 24 and one of 16, back to back with no
wait between them, because there is no clause to speak yet. A reply shorter than
a clause ends normally in one burst. With no speaker the mode degrades to
`paced`'s rule, and `_await_first_audio` has two more exits than "the audio
went" — the speaker consumed everything emitted and produced none (a refused
clause, an all-emoji opening), and the session's hook stopped being the one the
wait started on — because a wait with one exit is the bug this addendum fixes.

The `decode_pacing` ledger row gains `first_burst_tokens` and
**`prompt_tokens_per_burst`**, so the re-prefill a paced turn pays is queryable
per burst instead of only as the sum on the `runs` row — which is the number
this section's own table ("the cache holds, but in blocks") had to reconstruct
by hand.

Tests, all in `tests/rules/test_decode_pacing.py`:
`test_cut_at_first_clause_is_the_gateway_cutters_first_boundary` (six cases,
the eight-word floor and the mark-at-the-end included),
`test_burst_one_stops_at_the_first_clause_then_waits_for_first_audio` (30 s of
clock does not release burst 2; `note_first_audio_sent()` does; burst 3 is then
gated on the buffer as in `paced`),
`test_a_reply_shorter_than_a_clause_ends_normally`,
`test_the_opening_burst_is_extended_once_and_capped` (`max_tokens` 24 then 16,
no wait between),
`test_first_clause_mode_does_not_deadlock_without_punctuation` (the same
no-punctuation reply, through the real cutter), and
`test_the_ledger_row_carries_the_mode_and_the_prompt_tokens_per_burst`. The
knob test now covers the third value and `BRAIN_PACING_FIRST_BURST_TOKENS`.
All three values are documented in `deploy/brain.env.example` and in
`pacing.py`'s module docstring.

#### Pi-side follow-up for the next Pi patch

**The Pi logs the voice token in clear on its reconnect line.** Every brain
restart makes the robot reconnect and write the bearer token into its own
journal, so the token is readable to anything that can read the Pi's journal
and it leaks into any journal excerpt taken from it. It was caught while
saving `bench/10/runs/d-paced/pi-journal.txt` and masked by hand there
(`bench/10/runs/d-paced/NOTES.md`, "What is and is not in this directory":
"the Pi logs the voice token in clear on its own reconnect line, which the
brain restart caused; the value was replaced with `<masked>` in the saved
excerpt and appears nowhere else under `bench/10/runs/`"). Masking by hand is
not a fix — the next Pi patch should log the URL with the token elided, and the
value should be rotated once that ships. Nothing under `brain/` can prevent it;
this is `robot/` and out of this task's scope.

## Acceptance

The brief's five bullets. Verdicts by the agent that closed the task, 2026-09-06
10:25 UTC; every one names the file that proves it.

**1. Part A's five items done, with the live Tier A test for the system message
and the rollback re-test recorded — PASS.**
A1 `system_context` merged into the leading system message, tested against live
Tier A with the `chat.send` shape the stub never saw
(`bench/10/partA/01-system-context-live.txt`, contract note in
`docs/contracts/body-protocol-v1.md`). A2 one `ledger` row per turn,
`source='gateway'`, `event='turn_marks'`, with the eight marks, the PCM byte
count and the run id, and the STT session no longer opened for the Pi's per-reply
TTS socket (`brain/src/brain/gateway_voice/marks.py`; the rows are the whole of
C3's and Part D's evidence, so they are proven in use, not only in test). A3 the
prefix warm before `/health` reports ready, **326 / 340 / 338 / 339 ms on the
four `brain.service` restarts this session made** — 09:12:12Z
(`bench/10/partB/02-brain-restart.txt`), 09:47:59Z
(`bench/10/logs/brain-restart-premeasure.txt`, quoted again in
`bench/10/runs/c3-continuous/box-before.txt`), 10:01:38Z
(`bench/10/runs/d-paced/restart.txt`) and 10:16:45Z
(`bench/10/runs/d-paced/restart-restore.txt`). The separate dev-brain
measurement of what the warm *costs* — +0.308 s median warm-cache, ~4.0 s cold
— is `bench/10/partA/03-prefix-warm.txt`, a different process on `:8095` and not
one of these four. (Corrected at review: this bullet previously read "338–340 ms
on every one of the three restarts" and cited only the dev-brain file, which
carries none of the four values.) A4
`robot_rollback.py` polls the daemon with a bounded deadline before its start-app
POST, re-tested for real (`bench/10/partA/04-rollback-retest.txt`). A5 task 04's
server-mode claim corrected in `docs/results/04-stt-bakeoff.md`'s findings,
pointing at task 09 B.1 — the one edit to an earlier results file this task made.

**2. Part B: the token is required on `/robot`, the robot reconnects with it, a
bare connect is refused, and the log grep is clean — PASS.**
`bench/10/partB/01-deploy-token.txt` (generation, the `~/.config/hexapod` store at
600, the `overrides.env` reference rather than a value),
`03-robot-reconnect.txt`, `04-bare-connect.txt` (a bare `websockets.connect` from
a third host refused), `06-log-grep.txt` (clean). Corroborated four more times
since: every `/v1/realtime` line in the brain log across this session's three
restarts reads `token=<masked>`, and a fresh grep of everything written under
`bench/10/runs/` finds no token, key, secret or password value — the one place a
value did appear, the Pi's own `cortex STT WS connected` line in the journal
excerpt this task pulled, was masked in the saved file (`d-paced/NOTES.md`).

**3. Part C: chunk 8 confirmed in service; the Pi patch recorded and deployed;
the ten-turn measurement table with the comparison to task 09 — PASS.**
C1 `bench/10/partC/01-chunk8-before.txt` / `01-chunk8-after.txt`: chunk 8 was
already in service and task 09's finding was an inference, recorded as a
correction rather than a change. C2 the Pi patch in
`bench/10/partC/pi-patch.diff` and `pi-patch.txt`, deployed as
`rrrobot-0.2.562` behind `TTS_DRIVEN_BY_GATEWAY=true`, verified on a real turn
(`bench/10/partC/02-deploy-driven.txt`), with `driven` and the play-only mode
added to `docs/contracts/voice-protocol-v1.md` as v1.1. C3 the ten-turn table is
in "C3: ten turns through the deployed driven path" above, raw output in
`bench/10/runs/c3-continuous/`: **end of speech → first TTS request p50 1.858 s
against task 09's 2.071 s**, **end of speech → first audio sent p50 5.463 s
against task 09's 5.030 s** — with the caveat the section states, that task 09's
number is first audio *played* (an upper bound with 500 ms of slack) and this one
is first audio *sent*, so they are not the same event.

**4. Part D: both modes measured on the same inputs, the sentence written, the
knob left in the winning position — PASS**, on the addendum rerun; it was
PARTIAL on the first run and the first run's verdict is kept above as
"First run (superseded)".
The first run measured continuous to ten and could not run paced past turn 3:
input 3's run deadlocked permanently and blocked every turn behind it
(`bench/10/runs/d-paced/BLOCK.md`; the mechanism is the paced release threshold
of 90 characters sitting below `ClauseCutter`'s 200-character forced-cut
ceiling). Per the task's rule the defect was recorded verbatim, the arm was
stopped, and nothing under `brain/` was edited in that pass.
The rerun closes it. On the fixed build, **three arms of ten turns each on the
same ten inputs, and every turn in every arm finished** — `continuous` (`off`),
`paced`, and the third value `paced_first_clause`, thirty runs with no run left
without a terminal (`bench/10/runs/addendum/`, `COMPARISON.md` first). The mode
engaged in both paced arms, with `bursts`, `first_burst_tokens` and
`prompt_tokens_per_burst` on every `decode_pacing` row, and
`paced_first_clause` was verified per turn: burst 1 stopped at the first clause
boundary and burst 2 started 0.169–0.192 s after the `first_audio` mark. One
sentence per arm is at the top of "The rerun" above. The knob is left in the
winning position, **`BRAIN_DECODE_PACING=off`**, loaded by the restart at
11:39:18Z (`bench/10/runs/addendum/restart-final-off.txt`) — the winner by the
brief's rule because neither paced mode removes the underruns: they roughly
triple the rate (0.208 and 0.209 per 100 chunks against `off`'s 0.061) while
costing 2–3.3× the prompt tokens. What the rerun leaves open is not an arm but
a component: `paced_first_clause` reaches first audio 1.99 s earlier
(3.656 s p50 against 5.648 s) and misses the planning session's 2.2 s
prediction only on the TTS engine's own first-clause latency, 2.1 s with the
decoder verifiably idle.

**5. `make test` and `make lint` clean; new tests for the system-context merge,
the ledger marks, and the paced-decode burst boundary — PASS.**
Re-run after every part landed, 2026-09-06 10:22–10:24 UTC, one at a time on this
box: `make test` **414 passed** in 17.00 s, `make lint` **All checks passed!**
(`bench/10/runs/make-test-after-measurement.txt`,
`bench/10/runs/make-lint-after-measurement.txt`). The three named test groups
exist: the system-context merge in `tests/rules/test_context.py`,
`tests/rules/test_run_engine.py` and `tests/contract/test_body_protocol_v1.py`
alongside A1's live probe; the ledger marks in `tests/test_turn_marks.py`; the
paced-decode burst boundary in
`tests/rules/test_decode_pacing.py` (23 cases, including
`test_cut_at_sentence_end_is_the_tts_boundary_rule` and
`test_three_bursts_lose_and_duplicate_nothing`), plus the three
`tests/contract/test_voice_protocol_v1.py` section 7b cases the pre-measurement
fixes added. **The suite does not cover the deadlock Part D found**, because
every pacing test drives a scripted gateway through a `ManualClock` and none of
them puts a real `ClauseCutter` between `note_emitted` and `note_spoken`; that
gap is the first thing the follow-up should close.

**Amended at the review pass, 2026-09-06.** The 414 was green but not *stable*:
`tests/contract/test_voice_protocol_v1.py` raced its own STT-open at seventeen
sites and failed three times in five consecutive runs of that file alone
(finding 7). Those sites are now `wait_for_stream()`; the file is clean over
eight consecutive runs, `make test` is **414 passed in 16.57 s** and `make lint`
**All checks passed!** after the sweep, and `systemd-analyze --user verify` is
silent on all five units including the `SuccessExitStatus=143` added to
`deploy/brain.service` (finding 8). The bullet stands as **PASS**; it did not
before the sweep, because a suite that fails one run in two is not clean.

### Ryan's parts

- **Be at the robot for spoken turns.** Not needed and not done: Ryan was not at
  the robot for either arm and the harness stood in, as the brief allows. **No
  human turn landed in either measurement window** — every transcript in both is
  a phrase from a WAV the harness streamed, and the ledger holds exactly one
  `model_gateway` row per turn, all `tags.consumer='turn'`. Two turns that look
  like extras are the endpointer splitting one utterance in two, once per arm
  (C3 above, and `d-paced/NOTES.md`); the corroborating human turns on this build
  are still only the two C.2 recorded at 09:32–09:36Z.
- **The persona files, still open from task 08.** Still open; nothing in this
  task touched them.
- **Consider stopping the old reachyd on the Mac after Part B.** Still open. Part
  B closed the gap from this side — `/robot` now requires the token — but the Mac
  daemon still accepts the robot's body socket without a credential, so the
  robot's `.env` is the only thing pointing it here.

### Findings for other briefs

1. **Chunk 8 was already in service.** Task 09's "the container is still on chunk
   4" was an inference from a config file, not a reading of the served config.
   The committed `deploy/tts-qwen3-vc/voices.json` was live; C1 changed nothing
   and recorded a correction. Any plan that budgets a speed-up from "apply chunk
   8" has already spent it.
2. **A `drive=1` socket speaks as well as submits, and that doubled every task 09
   number taken with a harness attached.** `?speak=0` is the fix (Pre-measurement
   fixes 1). Any future harness on `/v1/realtime` must pass it, or it measures
   two syntheses of one reply on one engine.
3. **Paced bursts re-prefill in 1,568-token blocks.** `cached_tokens` never rises
   inside a reply: a burst costs `(volatile tail + reply so far) mod 1568` tokens
   of prefill, and a four-burst 132-token reply was charged **58,020** prompt
   tokens against 14,452 for a comparable continuous one. Any design that
   re-issues a request per sentence pays this, not just Part D's.
4. **`first clause → first audio` is a constant ~3.55 s under decode.** **Seven**
   independent readings now — 3551 and 3555 ms on C.2's smoke, 3556, 3560 and
   3560 ms on the run before it (two separate turns, not one), 3558.6 ms on C.2's
   one deployed turn, and 3.605 s at the C.3 p50 — against 561 ms straight to an
   idle container. (C.2 deployed calls itself "a fourth reading" and C.3 "a
   sixth"; both undercount the earlier run's two 3560 ms turns. The constant is
   unaffected — every reading is inside 3551–3605 ms.) It is
   TTS/Tier A contention, not synthesis, and at the current p50 it is **66 % of
   the whole end-of-speech-to-first-audio budget**. It is the next second of
   latency, and Part D's failure means nothing has taken it yet.
5. **The driven idle backstop earned its four lines again.** Three of the ten
   continuous replies showed a reception `max_gap` at or near the 3 s line
   (3679 and 3661 ms over it, 2402 ms just under — **two** clear cases, not the
   three an earlier draft of this line claimed) and one paced reply showed
   36,970 ms; v1's 3 s grace would have cut the first three of those. The driven mode's 10 s grace held. But the backstop is armed only by
   `send_end()`, which is why the hung paced run left the robot silent with no
   `forcing end` and no summary line — a gap worth closing on the Pi side.
6. **An unauthorised voice socket is refused *post-accept* with close code
   4401, not with an HTTP 401.** `bench/10/partB/bare_connect_probe.py` and
   `04-bare-connect.txt`: the handshake completes (HTTP 101), then the server
   closes with 4401 and **no frame is sent first** — the contract shape
   (`test_an_unauthorized_socket_is_closed_with_4401_and_no_frame`), and the
   same shape `bench/10/stub_gateway.py` reproduces. Any client or probe that
   tests authentication by expecting a rejected *handshake* will report the
   socket as open. Unchanged by the measurement; no line this task wrote
   carries a token value.
7. **Flaky STT-open tests — real, reproduced, and fixed in the review pass.**
   `tests/contract/test_voice_protocol_v1.py` indexed `stt.streams[0]`
   immediately after `ws.send_bytes(PCM_FRAME)` at seventeen sites. The STT
   session is opened by the first binary frame **on the server's loop** (task 10
   A.2), so the read races the open. They did **not** merely "pass today": five
   consecutive runs of that file alone at review time failed three times, each
   with `IndexError: list index out of range` at a different one of those sites
   (329 `test_partials_are_forwarded_as_they_arrive_and_are_cumulative`, 378
   `test_final_carries_no_diarization_fields`, and others), so the whole-suite
   green in this document is luck, not evidence. Every racing site — 329, 345,
   357, 378, 394, 405, 421, 440, 495, 567, 595, 614, 626, 645, 668, 683, 707 and
   the one `streams[1]` at 713 — is now `wait_for_stream()`, the helper the file
   already carried at line 171. Line 317 (`assert stt.streams[0].closed`) is left
   raw: it runs after the `with` block and after `assert len(stt.streams) == 1`,
   so it cannot race. Eight consecutive runs of the file clean afterwards, and
   `make test` 414 passed. Follow-up 6 is closed by this.
8. **`deploy/brain.service` had no `SuccessExitStatus=143`, so a clean stop
   reported as a failure.** Noticed in passing in Part B phase 2 and not fixed
   there. uvicorn does not re-raise SIGTERM after its handler, so it exits
   128+15 = 143 and `systemctl --user stop brain` leaves the unit
   `ActiveState=failed` (`bench/10/partB/02-brain-restart.txt` §2) for a stop
   that ran the full lifespan shutdown. Nothing followed from it —
   `Restart=on-failure` does not re-trigger after an explicit stop and the next
   start was `NRestarts=0` — but the red line in `systemctl status` is a false
   alarm anyone reading the box will hit. The directive is now in
   `deploy/brain.service` next to `KillSignal=`, with its reason;
   `systemd-analyze --user verify` is still silent on all five units. **Not
   installed and nothing restarted**: the running unit still lacks it, so it
   takes effect on the next `make units-install` + `systemctl --user
   daemon-reload`.
9. **The Pi logs the voice token in clear text on its own reconnect line.** Not a
   brain defect and not closed by Part B's masking, which only covers what the
   *brain* writes: the robot's `cortex STT WS connected` journal line carries the
   `?token=` query in full, so every brain restart writes a fresh clear-text copy
   into the Pi's journal. The one journal excerpt this task saved was masked by
   hand before it was written to disk (`bench/10/runs/d-paced/NOTES.md`, and a
   by-value scan of the whole commit candidate set confirms no token value
   anywhere), but the Pi's own journal on 10.0.0.43 is unscrubbed and nothing in
   this repo scrubs it. Any future task that pulls a Pi journal must mask before
   saving; the durable fix is on the RRRobot side, in `cortex_client`'s connect
   log.
10. **The paced-decode deadlock is an inequality between two shipped defaults,
   and the fix is one line.** `BRAIN_PACING_BUFFER_S` (6.0) ×
   `BRAIN_PACING_CHARS_PER_S` (15) = **90 characters** is the release threshold
   in `engine.py:_await_buffer`, and `ClauseCutter`'s `LATER_CUT_MAX_CHARS` is
   **200** (`gateway_voice/tts.py`). Whenever a burst ends with 91–200 characters
   held in the cutter and no sentence mark in them, the engine waits for the
   cutter and the cutter waits for the engine, forever — measured once in ten
   turns, with the robot silent mid-sentence and every later turn blocked
   (`bench/10/runs/d-paced/BLOCK.md`). **The one-line fix is to make the release
   threshold at least the forced-cut ceiling** — require
   `BRAIN_PACING_BUFFER_S × BRAIN_PACING_CHARS_PER_S >= LATER_CUT_MAX_CHARS` (a
   13.4 s buffer at 15 chars/s, which barely paces) **or, better, flush the
   cutter when the engine is about to wait**, so the held text becomes spoken
   text and the inequality cannot bite. Either is smaller than the diagnosis was.
   Carried as follow-up 1 with the third candidate (count cutter-held text as
   spoken) and the missing test.
11. **A driven row's run id is mis-attributed when two runs overlap.** The Pi's
8. **A driven row's run id is mis-attributed when two runs overlap.** The Pi's
   per-reply socket for reply *n* is still attached when run *n+1* starts, and
   its `turn_marks` row is stamped with the session's current run — so one run id
   can carry two driven rows and a split utterance loses its join. Seen once per
   arm (`r4f5cf208b192`, `r6e7fe784f159`). Stamping the row with the run the
   socket was attached *for* would fix it.
12. **The endpointer splits mid-sentence on paced LibriSpeech input.** One of ten
   in each arm, and differently in each arm (input 8 in one, input 2 in the
   other), which is enough to keep a fixed-input A/B from lining up turn for
   turn. Any future comparison on these ten should join on the input, not the
   ordinal, and expect to drop one.

### Follow-ups

1. **Fix the paced deadlock and re-run the arm.** The three candidate fixes are
   at the end of `bench/10/runs/COMPARISON.md`; the underrun result (0 against
   12) is worth the return trip. Add a test that puts a real `ClauseCutter`
   between `note_emitted` and `note_spoken` — the existing 23 cannot see this
   class of bug.
2. **Attack `first clause → first audio`.** 3.6 s of the 5.5 s budget, all of it
   TTS contending with Tier A. Nothing in task 10 moved it.
3. **Measure first audio *played*, not only sent**, so the comparison with task
   09's 5.03 s is like for like. The Pi has the number; nothing carries it back.
4. **Give the Pi's driven backstop a second arm** that does not depend on
   `send_end()`, so a brain that stops mid-reply does not leave the robot silent
   with an open socket.
5. **Stamp driven `turn_marks` rows with the run the socket attached for** (finding 11).
6. ~~Sweep `stt.streams[0]` to `wait_for_stream()`~~ — **done in the review pass**
   (finding 7): eighteen sites swept, file clean over eight consecutive runs.
7. **Raise `--turn-timeout` and `--driven-grace` in `bench/10/README.md`'s C.3
   and D commands** to the 420 / 240 this measurement used, and say why (C3
   above); the documented defaults lose the driven row on any reply over about
   ten seconds.
8. **Install the corrected `brain.service`** (finding 8): `make units-install`
   then `systemctl --user daemon-reload`, at the next moment a brain restart is
   already being paid for. No restart is needed for the directive itself.
9. **Mask the Pi's journal at the source** (finding 9), or at minimum keep the
   mask-before-save rule in `bench/*/`'s tooling; the robot's own journal on
   10.0.0.43 still holds the voice token in clear on every reconnect line.
