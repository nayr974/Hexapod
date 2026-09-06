# bench/08 Part E: the measured turn over body protocol v1

Part E of `docs/tasks/08-brain-slice-1.md`. Twenty text turns, sent as the
Reachy CM4 app would send them, against the new brain's `/robot` WebSocket,
while the task 03 r6 ambient load runs on Tier A and Tier B and the 1 Hz
sampler records the box. Every frame in both directions is validated against
`docs/contracts/body-protocol-v1.schema.json`.

The other files in this directory belong to the other Part A–D measurements
(`store_timing.py`, `cached-tokens-probe.py`, `gateway-live.txt`,
`context-align.txt`, `live/`, `logs/`); the four below are Part E's.

| file | what it is |
|---|---|
| `conformance_client.py` | the client. Speaks body protocol v1, validates every frame, drives the twenty turns, the mid-stream abort and the queued send. |
| `loadgen_ambient.py` | `bench/03/loadgen.py` plus one option, `--no-interactive` (`--route interactive=off`), which removes the interactive stream from the run. `loadgen_ambient.diff` is the diff against task 03's file. |
| `mock_robot_server.py` | **not the brain.** A scripted `/robot` server used only to validate the client before the brain existed. |
| `run_part_e.sh` | wires the sampler, the load and the client together and writes `pass-summary.txt`. |
| `mock-validation/` | the recorded output of the client against the mock, including the deliberately non-conformant cases. |

## `live/`: what the `live`-marked tests write

The two tests marked `live` in the pytest tree talk to the running engines on
loopback and record what they measured:

| test | file it writes |
|---|---|
| `tests/contract/test_model_gateway.py::test_live_smoke` | `gateway-live.txt` |
| `tests/rules/test_context.py::test_live_prefix_alignment_against_tier_a_tokenize` | `context-align.txt` |

Each pytest run gets **one directory of its own**, named for the UTC time the
run started, and writes **one file per test** inside it:

```
bench/08/live/20260906T053000Z/gateway-live.txt
bench/08/live/20260906T053000Z/context-align.txt
```

The directory comes from the session-scoped `live_out_dir` fixture in
`tests/conftest.py`, so both tests of one run land in the same directory. Files
are written whole, never appended, and a run never touches anything outside its
own directory — so `make test` on a box whose tiers are up adds a directory
instead of growing a file, and any block of numbers can be traced to the run
that produced it. The directory is created only when a `live` test actually
runs; an offline run that skips them leaves nothing behind.
`HEXAPOD_LIVE_OUT_DIR` overrides the whole path for a one-off run.

`bench/08/gateway-live.txt` and `bench/08/context-align.txt` in this directory
are the **historical** records, frozen at their committed content: the appended
smoke blocks plus the `cached_tokens` probe in the first, the Part D alignment
record in the second. `docs/results/08-brain-slice-1.md` Part B and Part D cite
them, so they stay exactly as they are. No test writes to them any more; new
runs go under `bench/08/live/`.

## Running Part E once the brain is up

The brain must already be serving `/robot`, and both tiers must be up. The
script starts nothing but the sampler and the load; it never restarts an
engine and never touches the tiers' configuration.

```bash
export PATH=$HOME/.local/bin:$PATH

# terminal 1: the brain, on whichever port it is configured for
uv run brain                      # serving /robot on, say, 18800

# terminal 2: the whole of Part E
bash bench/08/run_part_e.sh 18800 bench/08/runs/partE
```

`run_part_e.sh <brain-port> <outdir> [--dry]`. `--dry` echoes every command
and touches nothing; `bash -n bench/08/run_part_e.sh` checks the syntax. In
order it: writes `box-before.txt`; starts `bench/02/gpu_sample.sh` for 900 s;
starts `loadgen_ambient.py` for 780 s with the r6 flags and the interactive
stream off; sleeps 30 s to settle; runs the conformance client for 20 turns at
30 s with the abort at turn 7 and the queued send at turn 13; SIGINTs the load
so it writes its own summary; waits for the sampler; writes `box-after.txt`
and `pass-summary.txt`. It exits with the client's exit code, so `0` means
every assertion passed.

Timing: 30 s settle + 20 × 30 s = 600 s of turns, so the 780 s load and the
900 s sampler both outlast the client with slack. Knobs are environment
variables with these defaults: `TURNS=20 PERIOD=30 ABORT_AT=7
QUEUED_SEND_AT=13 SETTLE=30 LOAD_DURATION=780 SAMPLE_DURATION=900
TIER_A_BASE=http://127.0.0.1:8000/v1 TIER_B_BASE=http://127.0.0.1:8004/v1
TIER_A_MODEL=tier-a TIER_B_MODEL=tier-b`.

The two pieces can also be run by hand:

```bash
# the ambient load alone, the r6 command line with the one addition
uv run python bench/08/loadgen_ambient.py \
    --model tier-a --base-url http://127.0.0.1:8000/v1 \
    --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b \
    --route ambient=a --route scene=a --route floor=b \
    --priority-mode send --interactive-tail-tokens 500 --align-prefix 1600 \
    --no-interactive --duration 780 --out bench/08/runs/partE/load

# the client alone
uv run python bench/08/conformance_client.py --port 18800 \
    --turns 20 --period 30 --abort-at 7 --queued-send-at 13 \
    --out bench/08/runs/partE/conformance
```

Ctrl-C on the client is graceful: the schedule stops, in-flight runs get
`--drain-timeout` seconds to terminate, and all four output files are written
with what was collected.

## What the outputs mean

`<outdir>/` after a run:

```
box-before.txt / box-after.txt   what the box reported either side of the run
gpu.csv                          1 Hz sampler, task 02's schema
load/                            loadgen_ambient's requests.jsonl, metrics.prom,
                                 summary.json, summary.txt.  `loadgen_ambient.py`
                                 writes metrics.prom uncompressed; the copy
                                 committed under bench/08/runs/ is
                                 **metrics.prom.gz** (`gzip -9`, ~10x), the same
                                 convention as bench/02 and bench/03.  Read it
                                 with `zcat` / `zgrep`.
conformance/frames.jsonl         every frame, both directions
conformance/turns.jsonl          one record per chat.send
conformance/summary.json/.txt    the numbers and the assertions
pass-summary.txt                 the two summaries plus the r8 reference
```

**`frames.jsonl`** — one line per frame, in arrival order, with `wall`, `t`
(seconds since connect), `dir` (`in` from the brain, `out` from us), `type`,
`valid`, `errors`, `emitter_required_missing`, and the frame itself. A line
with `valid: false` is a schema failure; Part E's acceptance criterion is that
there are none.

**`turns.jsonl`** — one record per `chat.send`, including the two extra sends
the queued-send turn makes. Fields: `role` (`normal`, `abort`, `queued`,
`queued-second`), `client_msg_id`, `sent_wall`, `sent_while_runs_active`,
`ack` (with `dt_s`), `ack_shape`, `run_id`, `ttft_s` (send → first
`assistant_delta`), `total_s` (send → terminal `run_state`), every delta,
`late_deltas` (deltas that arrived after the terminal, each carrying the run
id it was sent with), `terminal`, `terminal_count`, `abort_sent`, `notes`.

**`summary.txt` / `summary.json`** — the converge push exactly as it arrived,
then TTFT p50/p95, total p50/p95, ack latency p50, the terminal count per run
id, the terminal states, the ack shapes seen, the schema-failure list, and the
sixteen assertions. Percentiles use the same interpolated `pct()` as
`bench/03/loadgen.py`, so the numbers are directly comparable to task 03's.

`ack_shape` is the measurement of the queue path. The shapes the contract and
`docs/rules/brain-core.md` allow:

| shape | meaning |
|---|---|
| `acked-with-run-id` | the normal path: admitted, acked before any delta |
| `null-run-ack` | a gate dropped the turn: `run_id: null`, no run, no terminal (contract 4.1) |
| `acked-on-promotion` | the send waited in the depth-1 queue and was acked when the active run terminated |
| `no-ack` | no ack at all: either the send coalesced into a queued turn and lost its correlation id, or the queued turn aged out at 30 s and got a terminal with a run id no ack ever named (contract ambiguity 2) |
| `acked-while-primary-still-running` | **not** allowed: single-flight was violated |

### The assertions

`summary.json → assertions`, and the `RESULT:` line at the foot of
`summary.txt`. A16 and A15 are `SKIP` unless `--overheard-at` / `--bind-at`
are given; A11 is `SKIP` if no abort turn ran.

| id | assertion |
|---|---|
| A1 | every received frame validates against the schema (root + per-type) |
| A2 | no web-only frame type (`inner_voice`, `iv_proposal`) on `/robot` |
| A3 | the converge push arrives before any turn frame, in the contract's order, with `mute` and `beeps` present |
| A4 | every non-null ack `run_id` matches `^r[0-9a-f]{12}$` |
| A5 | the ack precedes every delta and the terminal of its run |
| A6 | exactly one terminal `run_state` per run |
| A7 | `assistant_delta.seq` starts at 0 per run and increments by one |
| A8 | no `assistant_delta` after that run's terminal |
| A9 | every terminal state is `final` / `silent` / `aborted` / `error` |
| A10 | a `silent` terminal implies zero deltas |
| A11 | the aborted turn terminates with state `aborted` |
| A12 | every ack echoes the `client_msg_id` we sent |
| A13 | every acked run reached a terminal |
| A14 | every frame we sent is itself schema-valid |
| A15 | `chat.overheard` produces no ack, no run and no reply frame |
| A16 | `chat.bind` is answered with a `speaker_relabel` |

### How the schema discriminates a frame

Two levels, both on `type`; there is no `discriminator` keyword.

1. The document root is `oneOf: [#/$defs/inbound, #/$defs/outbound]`, and each
   of those carries a `properties.type.enum` of exactly the frame types that
   travel in that direction. A frame therefore matches one branch and fails
   the other, which is what makes the root `oneOf` resolve.
2. Inside a direction, `oneOf` lists one `$ref` per frame and each frame
   definition pins `properties.type` to a `const`. That `const` selects the
   frame schema.

`$defs` is keyed by the frame type name itself, so `#/$defs/<type>` is the
per-type schema; the client compiles one validator per key that carries a
`type` const, and dispatches on the received `type`. `inner_voice` and
`iv_proposal` have `$defs` entries but are deliberately absent from the
outbound enum, which is how A2 falls out of plain schema validation.

Because `additionalProperties` is true everywhere and `required` is `["type"]`
alone on almost every frame, schema validity is a weak statement. The strong
per-frame statement is the schema's own `x-emitter-required` list, which
records the fields the brain always sets. The client checks both and reports
them separately: `schema_failures` (the acceptance criterion) and
`emitter_required_missing` (a warning, counted but not a failure).

## The r8 reference

Task 03's `r8-no-spec` is the comparison point, from
`docs/results/03-layout-and-prefix-levers.md`:

| | r8-no-spec |
|---|---|
| interactive TTFT p50 | **1.013 s** |
| interactive TTFT p95 | 1.570 s |
| uncached prompt tokens p50 | **898** |
| cached p50 | 14,112 |
| decode p50 | 9.24 tok/s |
| floor TTFT p95 | 0.229 s |
| load | A/A/A/B, periods 10/20/30, caps 60/80, tail 500, align 1600, 600 s |
| Tier A engine | no speculator (`NO_SPEC=1 STEP=7`) |

Two differences to keep in mind when comparing Part E's number to it. First,
r8's interactive turn is the load generator's own synthetic prompt, posted
straight to Tier A's `/v1/chat/completions`; Part E's is a real turn through
the brain, so it also pays the store write, the context assembly, the run
engine and the WebSocket hop. Second, r8's Tier A ran with no speculator; if
the tiers are on a different engine when Part E runs, `box-before.txt` records
which, and the comparison must say so.

Part E's uncached-token p50 is **not** produced by these scripts. It comes
from the brain's own `runs` table, where Part D records `prompt_tokens` and
`cached_tokens` from the gateway's `usage` per run:

`runs` holds **one row per state transition** of a run (`PENDING`,
`STREAMING`, then the terminal), and only the terminal row carries the usage
block, so `prompt_tokens IS NOT NULL` is what selects one row per run. The
timestamp column is `ts` (`brain/src/brain/store/schema.sql`); there is no
`started_at`.

```sql
SELECT COUNT(*),
       AVG(prompt_tokens - cached_tokens)               AS uncached_mean,
       MIN(prompt_tokens - cached_tokens)               AS uncached_min,
       MAX(prompt_tokens - cached_tokens)               AS uncached_max
FROM runs
WHERE prompt_tokens IS NOT NULL
  AND ts >= '<the run's start, UTC ISO 8601>';
-- the p50 is the median of (prompt_tokens - cached_tokens) over those rows.
-- An aborted run never reaches a terminal usage row, so it is not counted:
-- Part E scored 18 of its 20 runs this way.
```

The per-run form actually used, and its output, are at the head of
`bench/08/runs/partE/runs-table.txt`.

Join it to `conformance/turns.jsonl` on `run_id` to put the per-turn TTFT and
the per-turn uncached count in the same row.

## The mock server, and why it is not the brain

`mock_robot_server.py` is a scripted FastAPI `/robot` server. It exists only
so the client could be validated before the brain did. It has no store, no
gateway, no model, no gates, no context and no watchdog, and its queue is a
hand-written imitation of the depth-1 queue in `docs/rules/brain-core.md`. **No
number it produces is a measurement, and nothing from it belongs in
`docs/results/`.** Its knobs are listed in its header; the non-conformant ones
(`--late-deltas`, `--extra-terminal-at`, `--emit-web-only`,
`--bad-terminal-at`) exist to prove the client's assertions actually fire.

```bash
# terminal 1
uv run python bench/08/mock_robot_server.py --port 18899 \
    --schema docs/contracts/body-protocol-v1.schema.json
# terminal 2
uv run python bench/08/conformance_client.py --port 18899 --turns 3 --period 8 \
    --abort-at 2 --queued-send-at 3 --overheard-at 1 --bind-at 1 \
    --out bench/08/mock-validation
```

`mock-validation/` holds that run: 44 frames in, 7 out, zero schema failures,
all sixteen assertions PASS. `mock-validation/negative-cases.txt` holds the
eight knob runs — four that must fail (and which assertion each one trips) and
four contract-legal edge shapes (gate drop, silent run, queue age cap,
coalesce) that must pass.

## The one addition to the load generator

`loadgen_ambient.py` is `bench/03/loadgen.py` with `--no-interactive`
(equivalently `--route interactive=off`) and nothing else: the interactive
stream is not scheduled and never fires, `summary.json` gains
`config.interactive_stream` and `config.active_streams`, and its
`per_stream.interactive` row reads 0 requests with target `off`. Every prompt,
seed and schedule is otherwise byte-identical, `--align-prefix` still pads and
reports the stable interactive prefix so the run stays comparable to r6 and
r8, and the flag is off by default so the file behaves exactly as task 03's
without it. `loadgen_ambient.diff` is the diff: 235 lines, 101 added, 13
removed, 15 hunks.

Task 05 recorded the gap this closes: `docs/results/05-tts-bakeoff.md` lines
1778-1782, "it has no option to turn its own interactive stream off (`--route`
takes `ambient|scene|floor` only; the interactive period is a constant, not a
flag)", which is why every loaded arm of that bake-off carried r6's own 30 s
interactive fire on top of the turn being measured.

Confirm the stream is off without contacting a server:

```bash
uv run python bench/08/loadgen_ambient.py \
    --route ambient=a --route scene=a --route floor=b --priority-mode send \
    --interactive-tail-tokens 500 --align-prefix 1600 \
    --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b \
    --model tier-a --no-interactive --dry-run
```

The routing table then prints `interactive  OFF  (not scheduled, not fired)`
and `requests per hour: {'ambient': 360, 'scene': 180, 'floor': 120}`. Without
the flag the same command prints the interactive row on `tier-a` at 30 s and a
total of 780 requests per hour, which is task 03's behaviour unchanged.

## What the client cannot exercise

Parts of body protocol v1 that no client-side action can reach, listed so the
results file does not claim more coverage than the run has:

- **`tool_call`.** Emitted only when the model calls a tool; this slice has no
  tools. The client validates the frame if one arrives and records it against
  the run, but cannot cause one.
- **`mood` / `mute` / `beeps` / `rest` after connect.** Those are pushed by
  `POST /web/robot/mute`, `POST /web/knobs`, the mood-file watcher and the
  rest tracker. The client records any that arrive (`summary.json →
  ambient_frames_after_converge`) but has no way to trigger them from the
  socket; the console API is a later slice.
- **`wake` and `session_reset`.** Both come from HTTP routes (`POST /v1/wake`,
  `POST /web/reset`), which this slice does not have.
- **A `silent` terminal, and `error`.** Both depend on what the model emits;
  the client asserts the rules that must hold if one occurs (A9, A10) but
  cannot force one.
- **The overflow rule.** `hub` backpressure (queue 256, evict-for-terminal,
  abort with reason `robot-overflow`) needs a client that stops reading while
  the brain streams. This client always reads.
- **Reconnect and converge-on-reconnect.** One connection per run; the
  contract's reconnect behaviour (2.4) is not exercised.
- **Auth.** `--token` sends the header the Pi sends, but with no token
  configured on the brain the 4401 close path is untested.
- **`supersedes_run_id` and `system_context`** on `chat.send`, and a
  non-default `?session=`. The client sends neither field and only ever uses
  `session=reachy`; contract ambiguity 6 says other session ids are only
  partly supported anyway.
- **The 120 s stall watchdog.** Reaching it means the gateway hanging; the
  client's `--run-timeout` (180 s) is set above it so that a watchdog abort
  would be recorded as a normal terminal rather than a client timeout, but
  nothing here provokes one.
- **`chat.abort` naming a queued run** (contract ambiguity 3, a silent no-op).
  The client only aborts the active run.
