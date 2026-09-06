# Task 08: brain slice 1, a text turn over the body protocol

Phase 2 begins in code. The target of this slice: a WebSocket client that
speaks body protocol v1 exactly as the existing Reachy Pi app does can
connect to the new brain on the GX10, send `chat.send`, and receive the ack,
streamed deltas and exactly one terminal `run_state`, with the reply coming
from Tier A through the model gateway and everything recorded in the store.
No voice, no tools, no gates beyond admitting every turn, no mind. Those are
the next slices. What this slice fixes is the skeleton every later one
hangs on: the store, the gateway, the run engine's state machine, the
protocol server, and the prompt shape that keeps the prefix budget.

Contracts and rules are the specification. Where they and this brief differ,
the contract wins and the difference is recorded.

- `docs/contracts/body-protocol-v1.md` and its schema
- `docs/contracts/model-gateway.md`
- `docs/contracts/store.md`
- `docs/rules/brain-core.md`, sections on the run state machine, queue and
  watchdog, context assembly, and the 04:00 boundary
- `REWRITE-PLAN.md` 6.1 as corrected, and decisions 16 and 18

Results go to `docs/results/08-brain-slice-1.md`. Logs and measurement
output under `bench/08/`. Code under `brain/`, `prompts/`, `tests/` and
`deploy/`, in the task 07 skeleton.

## Goal

By the end of this task, from files in this repo:

1. `brain/` runs as one asyncio process, `uv run brain`, serving `/robot`
   on a configurable port, backed by the store and the model gateway, with
   Tier A and Tier B reached over loopback.
2. The contract tests for the store, the gateway and body protocol v1
   pass, and the rules tests for the run state machine, the queue, the age
   cap and the watchdog pass.
3. A conformance client built from the schema holds twenty turns against
   the running brain under the task 03 r6 ambient load, and the measured
   TTFT, terminal-frame count and uncached prompt tokens are recorded.
4. A draft `deploy/brain.service`, ordered after the TTS unit, not started.

## Part A: the store

`brain/store/`: `schema.sql` with every table in `docs/contracts/store.md`,
numbered migrations, the four-method API, the unix-socket server for other
processes, and the rendered-view hook left as a no-op registration point.
sqlite-vec is installed and the `embeddings` virtual table created, but no
embedding model is loaded in this slice; the recall module is a later slice.

Tests, `tests/contract/test_store.py`, every case the contract names except
the 50,000-row recall timing, which is recorded on the box and not asserted.

## Part B: the model gateway

`brain/gateway/`: `ModelGateway` per `docs/contracts/model-gateway.md`, one
`httpx` connection pool per tier, `stream_turn`, `complete`, `complete_json`,
the four error classes, the ledger row per call, `priority` forwarded on
every request, `chat_template_kwargs.enable_thinking` from `thinking`,
images capped at four.

Tests: `tests/contract/test_model_gateway.py` against a stub server for
every case the contract names, plus one live smoke test marked `live` that
hits Tier A and Tier B on loopback with a 20-token completion each and
records TTFT and the `usage` block, skipped when the tiers are down.

## Part C: the run engine and the protocol server

`brain/turn/`: the run state machine and its rules from `brain-core.md`:

- Internal states `PENDING`, `STREAMING`, terminal `final`, `silent`,
  `aborted`, `error`; exactly one terminal `run_state` frame per run,
  emitted through one chokepoint that carries the generation guard.
- Depth-1 queue with coalesce; the 30 s age cap; the three ack shapes the
  contract documents (acked on promotion; dropped-by-age-cap gets a
  terminal and no ack; coalesced loses the earlier correlation id;
  gate-dropped gets a null-run ack and no terminal). This slice admits
  every turn, so the gate-dropped shape is implemented and covered by a
  test with the gate stubbed to drop.
- The watchdog as decided in 6.1: 120 s of inactivity since the last
  provider event, terminal `aborted` with reason `stall-timeout`.
- `chat.abort` is authoritative: cancels the gateway stream, emits the
  terminal, and the Pi's filtering of late deltas by run id still works.
- Persist, ack, stream, finalize ordering, with the `turns` and `runs` rows
  written at the points the rules name.

`brain/body/`: the `/robot` WebSocket server per the contract: connection
lifecycle, the connect-time converge push (`mood` if enabled, `mute`,
`beeps`, `rest`, in that order, from `state`), the shared-session broadcast
semantics including the overflow rule that evicts older frames and aborts
the run with reason `robot-overflow`, `chat.send`, `chat.abort`,
`chat.overheard` (stored, no run), `chat.bind` (stored to
`speaker_bindings`), and the out frames the contract lists. Session id
from the query string as the contract describes; the hard-wired `reachy`
default carried, with the contract's note.

Framework: FastAPI with its WebSocket support, since the console API in a
later slice needs the same server. Record the choice and version.

Tests: `tests/contract/test_body_protocol_v1.py` validates every emitted
frame against `body-protocol-v1.schema.json` and exercises each frame type
both directions with the gateway stubbed; `tests/rules/test_run_engine.py`
is table-driven over the state machine, queue, age cap, watchdog and ack
shapes, with a fake clock.

## Part D: context assembly, version zero

`brain/context/`: the interactive prompt in the shape task 03 measured and
6.1 now requires.

1. `prompts/`: copy `AGENTS.md` and `TOOLS.md` from
   `~/Repos/RRRobot/workspace-engines/` at commit fae7481 with a
   `PROVENANCE.md` giving the source paths and hashes. `SOUL.md`,
   `IDENTITY.md` and `USER.md` live in Ryan's workspace on the Mac, not in
   the repository; write clearly marked placeholders of realistic length
   (about 2k, 1k and 1k tokens) so the prefix has the right shape, and
   record that Ryan's real files replace them when he supplies them.
2. Assembly order per the rules: static bootstrap files in the RRRobot
   order that exist (`AGENTS`, `SOUL`, `TOOLS`, `IDENTITY`, `USER`), then
   the daily prelude slot (empty this slice), then the live blocks (`Now`
   only, this slice), then recall (empty), then the user message.
3. The stable prefix is padded with a fixed filler section to a multiple of
   1,600 tokens as counted by Tier A's `/tokenize`, once at startup, and
   the count is logged. The volatile tail (`Now` plus user text) is capped
   at 500 tokens and truncated from the oldest content if exceeded.
4. Every `runs` row records `prompt_tokens` and `cached_tokens` from the
   gateway's `usage`, so the uncached count per turn is a queryable number.

Test: with the gateway stubbed to report `cached_tokens` for a block-aligned
prefix, the assembled prompt's prefix token count is a multiple of 1,600 and
the tail is at most 500 tokens over 100 random `Now` blocks.

## Part E: the measured turn

`bench/08/conformance_client.py`: a `websockets` client that speaks the
schema, connects as the Pi would (`?session=reachy`), records the converge
push, then sends a `chat.send` every 30 s with a 20 to 40 word user text,
records ack, deltas, the terminal frame, TTFT to first `assistant_delta`,
total time, and asserts exactly one terminal per run. Also one `chat.abort`
mid-stream and one queued send during a run, to exercise the queue path.

Run it for 20 turns with the task 03 r6 ambient load on the tiers
(`bench/03/loadgen.py` routed ambient and scene to Tier A, floor to Tier B,
`--priority-mode send`, `--interactive-tail-tokens 500 --align-prefix
1600`, but with the loadgen's own interactive stream disabled or ignored,
since this client is the interactive stream now). The 1 Hz sampler alongside.

Record: TTFT p50 and p95, total p50, terminal-frame count per run, uncached
tokens p50 from the `runs` table, and any frame that failed schema
validation. The reference is task 03's r8: interactive TTFT p50 1.0 s with
the ambient load at 898 uncached tokens. State in one sentence how this
brain's text turn compares and why any difference exists.

## Part F: the unit

`deploy/brain.service`, a user unit in the style of the three engine units,
`After=` and a readiness barrier on `tts-qwen3-vc.service`, `uv run brain`
as the command, the env file path, logging to the state directory, marked
DRAFT and not started or enabled. Its header states that the brain owns
the store file and no other process opens it for writing.

## Acceptance

- `make test` passes: store, gateway and body-protocol contract tests, the
  run-engine rules tests, the context test. `make lint` passes.
- The live gateway smoke test passes against the running tiers and its
  numbers are in the results file.
- Part E ran for 20 turns with zero schema failures and exactly one
  terminal frame per run, and its table is in the results file with the
  one-sentence comparison to r8.
- `prompts/` exists with provenance and marked placeholders.
- `deploy/brain.service` exists as a draft.
- The results file names every module with its line count, and the total
  Python under `brain/` excluding tests. The slice is meant to land under
  about 2,500 lines; if it does not, say where the weight is.

## Ryan's parts, not blocking

- `SOUL.md`, `IDENTITY.md` and `USER.md` from the reachyd workspace on the
  Mac (`~/.local/share/reachyd/workspace/`), into `prompts/`, when
  convenient. They are small text files and the placeholders stand until
  then. They carry the robot's persona, so they are not something the
  worker should invent.
- Pointing the Pi app at the GX10 is task 09, not this one.
- Leave `/ws/sdk` on the Reachy alone; the new brain never speaks it. The
  Pi app is the WebSocket client that connects to the brain's `/robot`.

## Out of scope

The voice gateway, STT and TTS adapters, tools and the tool loop, the
three gates beyond the stub, the mind, recall and embeddings, the console
API, body protocol v2, perception, and any change to the engines or their
units. If something blocks a step, record it and continue.
