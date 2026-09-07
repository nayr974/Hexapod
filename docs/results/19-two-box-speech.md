# Task 19 results: the speech engines on the second box

Brief: `docs/tasks/19-two-box-speech.md`
Host: **`gx10-1`** (the brain, Tier A and the robot's head link). Where a
`gx10-2` number appears it is quoted from `docs/results/17-gx10-2-baseline-and-speech-box.md`
or reported by that box's worker and labelled with its box.
Raw output: `bench/19/`.

Repo state Part A was written against: `49dd3d09e87543fa28221f8d02c1ad640c8b48ea`
("Task 18 review fixes").

Engine addresses: `bench/17/speech-box.env`, committed by `gx10-2`'s worker in
task 17 Part C.3 — `ws://10.0.0.46:18801/v1/realtime`, `http://10.0.0.46:8013`,
`http://10.0.0.46:8004`. `BRAIN_TIER_A_URL` stays on this box in both arms.

> **What is written here and what is not.** Part A below is the CODE, written
> and tested on 2026-09-07 without switching arms: a task 18 re-run window was
> about to occupy the brain, and the brief forbids switching inside one. Every
> place a number from an actual switch belongs says **[verification pending]**.
> Nothing in Part A was run against the live units: no unit was started,
> stopped or restarted, `make units-install` was not run, and the live
> `~/.config/hexapod/brain.env` was read for four URL keys and otherwise
> untouched (both switch directions were exercised with `--dry-run`, which
> executes nothing — `bench/19/partA/03-` and `04-`).

## Part A (code)

### A.1 The barriers follow the env file

`deploy/brain.service`'s two readiness barriers were literal:

```
ExecStartPre=/bin/sh -c 'for i in $(seq 1 600); do curl -sf -m 2 http://127.0.0.1:8013/health ...
ExecStartPre=/bin/sh -c 'for i in $(seq 1 600); do curl -sf -m 2 http://127.0.0.1:18801/health ...
```

They are now:

```
ExecStartPre=/home/ryan/Repos/Hexapod/deploy/wait-engine.sh tts
ExecStartPre=/home/ryan/Repos/Hexapod/deploy/wait-engine.sh stt
```

**The mechanism chosen: a helper script, `deploy/wait-engine.sh`, that resolves
the health URL from the same keys the brain reads.** Precedence, first hit
wins: the explicit knob (`BRAIN_VOICE_TTS_HEALTH_URL`,
`BRAIN_VOICE_STT_HEALTH_URL`, and `BRAIN_TIER_A_HEALTH_URL` /
`BRAIN_TIER_B_HEALTH_URL` for symmetry); else the service URL the brain dials
(`BRAIN_VOICE_TTS_URL`, `BRAIN_VOICE_STT_URL`, `BRAIN_TIER_A_URL`,
`BRAIN_TIER_B_URL`) with the health path derived from it; else the code's own
default, which is loopback. Values come from the process environment if set
there — under systemd `EnvironmentFile=-/home/ryan/.config/hexapod/brain.env`
has already put them there — and otherwise from that file read directly, one
key at a time, so a hand run and `deploy/speech-arm.sh` resolve the same URL
the unit does. Deriving is scheme + authority + `/health`, with `ws`→`http`
and `wss`→`https` and any path, query or fragment dropped:

| key | value on the remote arm | barrier waits on |
|---|---|---|
| `BRAIN_VOICE_TTS_URL` | `http://10.0.0.46:8013` | `http://10.0.0.46:8013/health` |
| `BRAIN_VOICE_STT_URL` | `ws://10.0.0.46:18801/v1/realtime` | `http://10.0.0.46:18801/health` |
| `BRAIN_TIER_B_URL` | `http://10.0.0.46:8004` | `http://10.0.0.46:8004/health` |
| `BRAIN_TIER_A_URL` | *(unchanged)* `http://127.0.0.1:8000` | `http://127.0.0.1:8000/health` |

Resolved for all four engines, from no env file, from the three remote lines,
and from this box's live file: `bench/19/partA/02-wait-engine-print-url.txt`.

**Why a script and not `${VAR}` in the unit line.** systemd *does* expand
`${VAR}` in an `ExecStartPre` command line from `EnvironmentFile=` —
`systemd.service(5)` on this box (systemd 255, `255.4-1ubuntu8.17`): *"Basic
environment variable substitution is supported"* — so an env-driven barrier
written inline was possible. It fails on the two things this actually needs
(`bench/19/partA/01-systemd-expansion.txt` has the man text and the version):

1. **No default.** The whole grammar is `$VAR` and `${VAR}`; there is no
   `${VAR:-default}`, and *"variables whose value is not known at expansion
   time are treated as empty strings"*. A `brain.env` without the key would
   hand `curl` an empty URL instead of loopback — a barrier that fails on a box
   that is fine. (Runner-up: a `:`-prefixed Exec line suppresses systemd's
   expansion, so `/bin/sh` would do `${VAR:-default}` itself. It loses on 2.)
2. **No derivation.** The keys the switch edits are *service* URLs, not health
   URLs: `ws://10.0.0.46:18801/v1/realtime` has to become
   `http://10.0.0.46:18801/health`. Neither systemd's expansion nor a legible
   one-line `sh` does that. The alternative — a fourth knob per engine, edited
   in lockstep — would mean a copy of `bench/17/speech-box.env`'s three lines
   points the brain at `gx10-2` while the barrier still waits on a loopback
   engine that the remote arm deliberately stops: 600 s, then a refusal to
   start. It also breaks the rule `brain.service`'s own `ExecStart` comment
   states, "exactly one place to change one".

Cost: one more file the unit depends on, next to it in the repo.
`systemd-analyze --user verify deploy/brain.service` is silent and exits 0 (as
it was for this unit in task 09 Part B) but does **not** check that an
`ExecStartPre` binary exists, so a rename would break a start, not a verify —
`tests/deploy/test_unit_barriers.py` asserts the file is there and executable.

Everything the barrier was tested with is unchanged and moved into the script:
`-m 2` per probe, one probe a second, 600 tries, a timeout is a refusal to
start. One thing is added: on success it logs the URL it cleared against, so
`brain.log` records **which box** that start came up on rather than leaving it
to be inferred.

Documented in `deploy/brain.env.example` beside the three URLs (the two voice
`*_HEALTH_URL` knobs and the two tier ones, all commented out, all unnecessary
while an engine serves `/health` at its service address).

### A.2 What stopping the three engines does to `brain.service`

Read off the unit files as they stand (`deploy/*.service`, `[Unit]` sections),
not from a live stop — that is the verification step:

| unit | `After=` | coupling |
|---|---|---|
| `brain.service` | `network.target tier-a-vllm tier-b-vllm tts-qwen3-vc stt-nemo-speech` | **none** — `Wants=network.target` only; no `Requires=`, `BindsTo=`, `PartOf=`, `Requisite=` |
| `stt-nemo-speech.service` | `network.target tier-a-vllm tier-b-vllm tts-qwen3-vc` | none |
| `tts-qwen3-vc.service` | `network.target docker.service tier-a-vllm tier-b-vllm` | **`Requires=tier-b-vllm.service`** |
| `tier-b-vllm.service` | `network.target tier-a-vllm` | `#Requires=tier-a-vllm.service`, commented out |
| `tier-a-vllm.service` | `network.target` | none |

**The brain stays up, and no drop-in is needed for the remote arm.** `After=`
orders and does not pull: stopping `tts-qwen3-vc`, `stt-nemo-speech` and
`tier-b-vllm` propagates nothing to `brain.service`, and a later
`restart brain` does not start them again. That is deliberate and old — the
unit header says so in as many words: *"a `Requires=` here would tear the brain
down every time the TTS engine restarts, and the brain holds the store and
every live run. Ordering yes, coupling no."* The one propagation in the chain
runs the other way: `tts-qwen3-vc.service` has `Requires=tier-b-vllm.service`,
so stopping Tier B stops the TTS container with it. `deploy/speech-arm.sh`
therefore stops in reverse chain order — `stt-nemo-speech`, `tts-qwen3-vc`,
`tier-b-vllm` — so Tier B's stop is not surprised by an already-inactive TTS
unit. `tests/deploy/test_unit_barriers.py::test_the_brain_is_not_torn_down_by_a_stopped_engine`
pins the absence of the four coupling directives so a later edit cannot lose
this quietly.

What A.1 changes is the *restart* on that arm: before it, a brain restarted
with the three units down would sit on a loopback barrier for 600 s and refuse
to start; after it, the barrier follows `brain.env` to `10.0.0.46`. Without
A.1 the measurement would have needed a drop-in dropping both barriers; with
it, nothing.

Memory with the three units down: **[verification pending — `free -g` and
`MemFree` from `/proc/meminfo` before and after the stop, per task 07 Part A's
finding that CUDA's free figure on GB10 follows `MemFree` and not
`MemAvailable`. `deploy/speech-arm.sh` prints both at the end of a switch.]**

### A.3 `make units-install` creates the log directory

One line, before the copy:

```make
units-install:
	mkdir -p $(HOME)/.local/state/hexapod/log
	mkdir -p $(UNIT_DIR)
	cp -v deploy/*.service $(UNIT_DIR)/
```

systemd opens `StandardOutput=append:` **before** the first `ExecStartPre`, so
no unit can create its own log directory: on a box where it has never existed
the first start dies with `status=209/STDOUT` (measured in task 07 on the TTS
unit here, hit again bringing `gx10-2` up in task 17). The units and their
comments are unchanged. The target still enables and starts nothing.

### A.4 `make speech-local` / `make speech-remote`

`deploy/speech-arm.sh local|remote [--dry-run] [--host H] [--env-file F]`, with
`make speech-local` / `make speech-remote` as the wrappers (`DRY=1` passes
`--dry-run`, `ARGS=...` the rest, the same shape as the `robot-*` targets).

Steps, in order:

1. **The three URLs**, by anchor `sed -i` in `~/.config/hexapod/brain.env`
   (`$BRAIN_ENV_FILE` overrides the path), appended if the key is absent:
   `BRAIN_VOICE_STT_URL=ws://HOST:18801/v1/realtime`,
   `BRAIN_VOICE_TTS_URL=http://HOST:8013`, `BRAIN_TIER_B_URL=http://HOST:8004`,
   with `HOST` `127.0.0.1` for `local` and `10.0.0.46` for `remote`.
   `BRAIN_TIER_A_URL` is never touched. `chmod 600` after. No other line of
   that file is read, written or printed — it holds `BRAIN_TOKEN`, and a test
   greps a dry run's whole output for a token-shaped line planted in a stand-in
   file.
2. **The units.** `remote`: stop `stt-nemo-speech`, `tts-qwen3-vc`,
   `tier-b-vllm`, reverse chain order (`deploy/models.md`: "stop order is the
   reverse"). `local`: check Tier A answers, then start `tier-b-vllm`,
   `tts-qwen3-vc`, `stt-nemo-speech` **one at a time, each gated on its own
   `/health` before the next `start` is issued** — sequential engine start is a
   requirement on this box (`docs/results/05-tts-bakeoff.md`; the units' own
   `ExecStartPre` barriers say the same, and waiting here means a failure is
   reported against the engine that did not come up rather than 600 s later).
   Tier A is never started or stopped.
3. **`systemctl --user restart brain.service`**, then poll
   `http://127.0.0.1:18792/health` until `"status":"ok"` (200 with
   `status: warming` is the prefix-warm turn, task 10 Part A.3, not a failure).
4. **The proof**: the brain's `/health` body and a summary line, then each of
   the four engines' `/health` at the address the brain is now using — resolved
   by `deploy/wait-engine.sh --print-url`, so the report cannot disagree with
   the barrier — with HTTP status and total time, then `free -g` and the
   `MemTotal`/`MemFree`/`MemAvailable`/`Cached` lines of `/proc/meminfo`.

`--dry-run` prints every step as `would: …` and executes nothing: it is one
`run()` wrapper around the side effects, not a second code path.
`bench/19/partA/03-speech-arm-dry-run-remote.txt` and `04-…-local.txt` are both
directions run against the live `brain.env`, which was byte-identical
afterwards.

Neither direction has been run for real: **[verification pending — each
direction once, with the printed `/health` of the brain and the four engines,
and `free -g` on the remote arm.]**

`gx10-2`'s three engines answered a single read-only GET each from this box
while Part A was written (`bench/19/partA/05-gx10-2-health.txt`, 2026-09-07):
TTS `{"status":"ok","model_loaded":true}` 71 ms, STT
`{"status":"ok","version":"0.1.0"}` 12 ms, Tier B 200 with an empty body 11 ms.
Nothing on that box was started, stopped or configured from here.

### The knobs Part A adds

| knob | default | what it is for |
|---|---|---|
| `BRAIN_VOICE_TTS_HEALTH_URL` | derived from `BRAIN_VOICE_TTS_URL`, else `http://127.0.0.1:8013/health` | an engine that serves `/health` off its service address |
| `BRAIN_VOICE_STT_HEALTH_URL` | derived from `BRAIN_VOICE_STT_URL`, else `http://127.0.0.1:18801/health` | same |
| `BRAIN_TIER_A_HEALTH_URL`, `BRAIN_TIER_B_HEALTH_URL` | derived, else `:8000` / `:8004` | same, for symmetry |
| `BRAIN_ENV_FILE` | `~/.config/hexapod/brain.env` | which env file the two scripts read and edit (the tests use it) |
| `SPEECH_REMOTE_HOST` / `--host` | `10.0.0.46` | when `gx10-2`'s address moves (its wired port, or the 200G DAC) |
| `SPEECH_ARM_ENGINE_TRIES`, `SPEECH_ARM_BRAIN_TRIES` | 600, 120 | the switch's own waits |

None of them is set on this box; all four `*_HEALTH_URL` are unnecessary while
both boxes serve `/health` at the service address.

### The tests

`tests/deploy/test_unit_barriers.py`, 24 tests, offline (no systemd, no
engines, no `$HOME`: every subprocess gets a `BRAIN_ENV_FILE` and a `HOME`
under `tmp_path`, and the dry runs get a fake `systemctl` and `curl` first on
`$PATH` that record being called, so a dry run that executed anything fails the
test instead of stopping an engine on the box the suite runs on):

- both barriers are `wait-engine.sh tts` / `wait-engine.sh stt`, in that order,
  and no `ExecStartPre` names `127.0.0.1:8013`, `127.0.0.1:18801` or
  `10.0.0.46`;
- the unit still loads the env file the barriers resolve from, and has no
  `Requires=`/`BindsTo=`/`PartOf=`/`Requisite=` (A.2);
- `units-install` creates `~/.local/state/hexapod/log` **before** the `cp`, and
  both `speech-*` targets exist and accept `DRY=1`;
- the resolver, run for real with `--print-url`: loopback defaults, the three
  remote lines, environment over env file, explicit knob over service URL,
  `ws`/`wss`/path/query derivation, and the two usage errors;
- the switch's dry run: changes nothing and calls nothing, edits exactly three
  keys and never `BRAIN_TIER_A_URL`, stops the three in reverse chain order,
  starts them in chain order with a wait between each, never prints the env
  file, and refuses a missing env file rather than creating one.

`uv run pytest tests/deploy` → **65 passed** (41 before this task, 24 added).
`make lint` → clean. `make test` is not run here; it is the brief's acceptance
at the end. Output: `bench/19/partA/06-tests-and-lint.txt`.

### Files

| path | what |
|---|---|
| `deploy/brain.service` | both barriers, and the header sections explaining the mechanism and the dependency reading (diff: `bench/19/partA/unit-diffs/brain.service.task19-a1-env-driven-barriers.diff`) |
| `deploy/wait-engine.sh` | new; the env-driven barrier and the URL resolver |
| `deploy/speech-arm.sh` | new; the switch, both directions, with `--dry-run` |
| `deploy/brain.env.example` | the health knobs, documented beside the URLs they derive from |
| `Makefile` | the log-directory line in `units-install`; `speech-local`, `speech-remote` |
| `tests/deploy/test_unit_barriers.py` | new; the 24 tests above |
| `bench/19/partA/` | the six records and the unit diff |

## Part A (verification)

**[pending — run by hand outside a nightly window and outside a task 18 re-run
window: `make speech-remote`, then `make speech-local`, each printing the
brain's `/health`, the four engines' `/health` and `free -g`; the memory with
the three units down; and the wall time each direction took.]**

## Part B (tooling)

> **Nothing in Part B is a measurement.** This section is the instrument: the
> trace inside the brain, the driver that takes one, the summary that builds
> the cells table, and the fixed text. **No run was taken**: the trace was not
> run, the brain was not restarted, no unit was started or stopped, the switch
> was not run, and nothing was sent to `gx10-2`. The brief's B.2 (four cells,
> three runs each) and B.3 (the LAN hop's share) are **[pending — no run]** at
> the end of this section. What *was* exercised offline is recorded under
> `bench/19/partB/`. The headings below are the pieces of the instrument, not
> the brief's numbered steps.

### What task 15 left, and what this instrument adds

D.3.3 of `docs/results/15-head-link-direct.md`: "`behind_ms` is the gateway
failing to *produce* chunks at real time, not the network failing to carry
them, and it moves with Tier A's decode rate... The measurement that *would*
separate them is a per-chunk arrival trace under a fixed synthetic reply, and
this task did not take one." Two of the three points that trace needs were not
recorded anywhere in this process: the brain knew when a reply *started* and
*ended* (`turn_marks`, task 10 Part A.2) and nothing in between. So the three
points are:

| # | point | where it is taken | in the row |
|---|---|---|---|
| 1 | the engine's first PCM byte, **as the brain's TTS adapter sees it** | `brain/src/brain/gateway_voice/tts.py:728` — inside `Qwen3TtsEngine.stream`'s `aiter_bytes` loop, on the first non-empty raw chunk, **before** the odd-byte carry holds anything back | `clauses[i].t_engine_first_byte_ms` |
| 1b | the request that asked for it | `tts.py:706`, `note_engine_request()` immediately before the `POST` | `clauses[i].t_request_ms` |
| 2 | **every chunk the adapter yields**, at the instant the session has it | `brain/src/brain/gateway_voice/session.py:728`, in `_speak`'s `async for pcm in stream` | `chunks[j][2]`, `t_chunk_received_ms` |
| 3 | **the brain's send of that chunk to the Pi**: after its 20 ms frames have gone to `send_bytes` | `session.py:737`, after `await self._send_frames(pcm)` | `chunks[j][3]`, `t_sent_to_pi_ms` |
| 4 | the Pi's arrival and playback deficit | its own `ws-speak summary ... ws_arrival[chunks= slow= max_gap= behind=]` line, read read-only over SSH and masked at capture by `bench/10/pi_summary.py` | not in the row; joined by `run_id` |

Point 4 is unchanged from task 15; points 1 to 3 are new and are what this part
built. **3 minus 4 is the head link's share** and must be the same in every
cell; **1 minus `gx10-2`'s standalone 556.2 ms** (task 17 Part C.2) is the LAN
hop's share on the remote arm.

### The trace in the brain: `BRAIN_TTS_TRACE`, default off

One knob, read once per socket at construction
(`tts.py:214,228`; `session.py:239`), so it takes effect on the next
`systemctl --user restart brain.service` and never mid-socket. **Off, the
deployed path is unchanged**: `_trace` stays `None`, nothing is allocated, no
row is written, and the whole cost is one `ContextVar.get()` per clause and per
first byte. Documented in `deploy/brain.env.example` beside the cut knobs, with
`BRAIN_TTS_TRACE_MAX_CHUNKS` (default 4,000) capping the chunk list on one row.

**Why a `ContextVar` and not an attribute on the engine** (`tts.py:482`). One
`Qwen3TtsEngine` is shared by every socket in the process, so an attribute on
it would interleave two sessions' clauses into one row. `_speak` sets
`current_trace` inside its own task before it iterates the stream
(`session.py:721`); an async generator runs in the context of whoever resumes
it, so the adapter's hook writes to the trace of the clause it is generating
for and nothing else. A test drives two sessions concurrently and asserts each
row holds only its own audio.

**The row.** `source='gateway'`, `event: "tts_trace"` — the same ledger stream
and the same one-query surface as `turn_marks` (`docs/contracts/store.md`), no
migration, written in `_finish_turn` (`session.py:1130`) **after** the marks
row so a failure in it cannot cost the turn its chain, and, like the marks row,
it never raises. It carries:

```
event, run_id, session_id, socket_id, client_msg_id, reason, drive, driven,
sample_rate, t0_ts                     the reply's first request, on the WALL
                                       clock, so the row joins to the Pi journal
totals { clauses, chunks, chunks_recorded, truncated, bytes, audio_seconds,
         t_first_request_ms, t_engine_first_byte_ms, t_first_chunk_ms,
         t_last_chunk_ms, t_last_sent_ms, produce_ms,
         audio_s_per_wall_s, wall_s_per_audio_s }
clauses [ { index, chars, t_request_ms, t_engine_first_byte_ms,
            t_first_chunk_ms, t_last_chunk_ms, t_end_ms, chunks, bytes,
            pause_ms, audio_seconds, produce_ms, error } ]
chunk_fields ["index","bytes","t_chunk_received_ms","t_sent_to_pi_ms"]
chunks  [ [0, 4800, 500.0, 502.0], ... ]        one list per chunk, not a dict
```

Every timestamp is milliseconds since the reply's first request, at
`time.monotonic()` resolution; `t0_ts` is that same instant on the wall clock,
converted exactly as `marks.build_turn_marks_row` converts its anchor.

Three decisions worth stating because a reader will otherwise ask:

* **Both senses of the real-time factor are written.** The brief asks for
  "audio seconds produced per wall second", where **above 1.0 is faster than
  real time**; tasks 05, 06 and 17 C.2 report the reciprocal (0.734 standalone
  on `gx10-2`). `audio_s_per_wall_s` and `wall_s_per_audio_s` are both in
  `totals`, so no reader has to invert the other's.
* **The trailing pause is not a chunk.** A clause ending in `. ! ? …` gets the
  contract's 200 ms of zero frames; those are the gateway's own silence, not
  engine output, so they are counted on the clause as `pause_ms` and left out
  of the chunk list. That is why `totals.bytes` and the marks row's `pcm_bytes`
  differ by exactly the pause, which a test pins.
* **The cap keeps the counts.** Past `BRAIN_TTS_TRACE_MAX_CHUNKS` the counts,
  the totals and the reply's last send stay exact and only the per-chunk list
  stops growing, with `totals.truncated: true`.

### The fixed text (the brief's B.1)

`bench/19/partB/fixed-text.txt`, **278 characters, 54 words, four sentences**,
neutral prose, the same bytes every run
(sha256 in every `run.json`). Its length was sized off the only measured
characters-to-audio figure this project has: task 17 C.2 synthesised a
78-character sentence into **6.000 s** of 24 kHz audio on `gx10-2`, i.e. 13.0
characters per second, so 278 characters is **≈21.4 s of speech** — "about
20 s", as the brief asks. The estimate is written into each run as
`estimated_audio_seconds` beside the measured `audio_seconds`, so the first
real run either confirms it or corrects it in the record.

The gateway's own `ClauseCutter` cuts it into **four clauses** (82 / 74 / 86 /
33 characters, `bench/19/partB/00-dry-run.txt`), which is the point: the driver
sends one `tts` request per clause, so the engine sees the same *sequence* of
requests a real reply gives it rather than one 21-second synthesis. The cutter
is imported from the brain, not reimplemented, and its three knobs are read
from the same env file the brain reads.

### The driver: `bench/19/partB/speak_trace.py`

```
uv run python bench/19/partB/speak_trace.py --cell local-idle --runs 3
uv run python bench/19/partB/speak_trace.py --cell remote-busy --runs 3
uv run python bench/19/partB/speak_trace.py --cell local-idle --via run
uv run python bench/19/partB/speak_trace.py --cell local-idle --dry-run
uv run python bench/19/partB/speak_trace.py --self-check
```

It opens a voice socket the way `bench/10/mic_feed.py --drive-speak` opens one:
the token is read **in process** from `~/.config/hexapod/brain.env`
(`BRAIN_VOICE_TOKEN`, else `BRAIN_TOKEN`, `VoiceConfig.from_env`'s order), sent
as an `Authorization: Bearer` header, never put in the URL — the query carrier
is what uvicorn logs — never printed and never written to any output file. The
only other keys it reads out of that file are the four engine URLs and the
trace knob, which carry no secret and are what say **which arm a run was taken
on**; a run whose `--cell` says `remote` while `BRAIN_VOICE_TTS_URL` still
points at loopback prints a warning and records `arm_matches_cell: false`.

Per run it: reads `/health`, notes the store's last ledger id, (optionally)
starts the busy probe, sends the text, waits for the reply's `audio.end`, waits
for the `tts_trace` and `turn_marks` rows to land in the store (read-only,
`mode=ro`, the same way task 10 polls it), reads the Pi's journal for the
window, and writes `runs/<cell>/<n>/run.json` and `runs/<cell>/<n>/chunks.csv`.

**The one thing this could not be, and why.** The brief says "driven through
the brain's own speak path to the Pi". Everything from the engine to
`send_bytes` is the deployed path byte for byte — the same session, the same
sequential clause queue, the same adapter, the same 20 ms framing. What could
not be arranged is the *far end of the socket*: **there is no frame in either
contract that makes the robot speak a given string.** The Pi opens its
per-reply TTS socket and sends `{"type":"tts","driven":true}` only when a run's
reply starts (voice contract 10.2, and `docs/contracts/body-protocol-v1.md`
section 4 has no speak frame; the console's robot actions are `start`, `stop`,
`restart`, `deploy`, `volume`, `mute`, `unmute` and nothing else). So the
driver has two modes and the difference is recorded on every run rather than
papered over:

| mode | who speaks it | the text | what the run yields |
|---|---|---|---|
| `--via tts` (default) | **this driver's own socket**, on `gx10-1` | **the fixed text**, `fixed_text: true` | points 1–3 exactly, and the driver's own arrival per chunk (same box, so the wall clocks are comparable and `brain send → driver receive` is a real number). **No Pi row**: the audio never crosses the head link |
| `--via run` | **the Pi**, over the head link, from its driven socket | the model's reply to one `/robot` turn, `fixed_text: false` | points 1–3 **and** point 4: the `tts_trace` row is the Pi's socket's row and joins its `ws-speak summary` by `run_id`, so `behind`, `slow`, `max_gap` and the head link's share are real |

Read together they do what D.3.3 asked: the fixed-text cells make production
and the brain's send comparable across the four cells with the text held
constant, and the run-borne cells put the Pi on the far end so the link's share
can be subtracted. A `--via tts` run's Pi columns are left **empty**, with the
reason in the row, rather than borrowed from another reply — and any `ws-speak`
rows that *do* fall in its window are kept and labelled, because they are the
robot's own turns, i.e. exactly the contention task 15 D.3.0 found had polluted
its arms.

**`--busy`** (implied by a `-busy` cell): one `chat.send` on `/robot?session=busy-probe`
asking for a long answer in plain prose, started first, waited on until its
first `assistant_delta` proves Tier A is actually decoding, plus
`--busy-warmup` seconds, then the trace runs while it decodes, and it is
`chat.abort`ed at the end (`reason: bench19-partB`) with its state recorded.
`busy-probe` is not the robot's session, so the Pi neither hears it nor speaks
it; the contention is at Tier A, which is the point.

**The per-chunk CSV** joins the driver's arrivals to the brain's chunks by
**cumulative bytes**, not by frame count — the gateway re-frames every chunk
into 20 ms frames, so the instant the driver holds as many bytes as the brain
had sent by the end of chunk *i* is the instant chunk *i* had fully arrived:
`index, bytes, t_chunk_received_ms, t_sent_to_pi_ms, send_lag_ms, cum_bytes,
cum_audio_s, t_sent_wall, driver_recv_wall, brain_to_driver_ms`.

### The cells table (the brief's B.2 and B.3): `bench/19/partB/cells.py`

Reads every `runs/<cell>/<n>/run.json` and prints the brief's table — per cell:
**first chunk** (engine → brain, p50 and range), **RTF of production** in both
senses, the **Pi's arrival deficit** (`behind` as a percentage of the reply's
own wall, `slow` as a percentage of chunks, `max_gap`), and **brain-side minus
Pi-side** — then the **LAN hop's share** on the remote arm (brain-seen first
chunk minus `gx10-2`'s standalone **556.2 ms**, task 17 Part C.2), then every
run behind those medians, then a *what is missing* section that names the cells
with no runs, the runs with no `tts_trace` row and the runs with no Pi row. It
computes nothing that is not in the run files and dials nothing.

### What was exercised, with no brain and no engine

| file | what |
|---|---|
| `bench/19/partB/00-dry-run.txt` | `--dry-run` on both arms: the fixed text's length, the four clauses, the arm it read from the env file, the mode and the busy setting. Run against **stand-in** env files in a scratch directory, not the live one |
| `bench/19/partB/01-self-check.txt` | `--self-check`: a synthetic run whose numbers are known by hand (9.000 s of audio produced over 10.300 s of wall, first byte at 500 ms, 2 ms send lag, 3 ms to the driver, a real `ws-speak summary` row's fields) pushed through the same summariser and the same CSV join the real runs use. **18 of 18 checks passed** |
| `bench/19/partB/02-self-check-cells.md` | `cells.py` over that synthetic run: the cells table, the hop table, the per-run table and the missing-cells list, all four rendering |
| `bench/19/partB/self-check/1/` | the `run.json` and 90-row `chunks.csv` those two produced |
| `bench/19/partB/03-tests-and-lint.txt` | the tests and `make lint` |

### Also prepared: Part C's reverse transfer

`bench/19/partC/pull_from_gx10_2.sh` — this box pulling a 10 MB file **served
by** `gx10-2`, three times, which is the direction task 17 A.2 could not
measure (the console's static mount is GET-only and stops reading a body at
64 KiB). It probes the conventional addresses, and **if nothing is served it
prints exactly what that box's worker must serve — 10,485,760 random bytes as
`~/xfer/xfer-10mb.bin`, `python3 -m http.server 8099 --bind 10.0.0.46`, its
sha256 recorded there — and exits 2 without measuring anything**, because a
worker on this box does not configure that one. It issues GETs and one optional
ping and nothing else: no ssh, no POST, no write. Its "not served" path was
rehearsed against a dead loopback address
(`bench/19/partC/00-dry-rehearsal.txt`); **it has not been pointed at
`gx10-2`.**

### The tests

`tests/rules/test_tts_trace.py`, **27 tests**, offline (no engine, no GPU, no
robot: both engines are the contract suite's stubs and the socket tests drive
the real route through Starlette's `TestClient`):

- the knob's parsing, its default-off, the cap's knob and floor, and that a
  session with no environment set has no trace;
- **with the knob off**: one `turn_marks` row, no trace object, nothing in the
  context — the deployed path unchanged;
- the three points in one row, in physical order per chunk (`t_request` ≤
  `t_engine_first_byte` ≤ `t_first_chunk`, and `received` ≤ `sent` for every
  chunk), with the chunk indices dense and the byte total matching;
- the trace's bytes against the marks row's `pcm_bytes`, with and without the
  contract's 200 ms trailing pause;
- three clauses of one reply as three engine requests with three first bytes
  and one chunk index space;
- a backend failure recorded on the clause with the row still written;
- **two sessions speaking at once** keeping separate rows, and the engine hooks
  as no-ops with nothing in the context;
- the totals arithmetic (both senses of the RTF), the cap, an empty trace, and
  `t0_ts` against a known (monotonic, wall) pair;
- over the real socket: the trace row landing beside the marks row with the
  knob on, and only the marks row with it off.

```
uv run pytest tests/rules/test_tts_trace.py                    27 passed
uv run pytest tests/contract/test_voice_protocol_v1.py         55 passed
uv run pytest tests/rules/test_turn_end.py                     48 passed
... plus tests/test_turn_marks.py, tests/deploy and
    tests/rules/test_tools_families.py (the env-example knob check)
                                                              228 passed
make lint                                                      clean
```

`pgrep -a pytest` was empty before each run (`bench/19/partB/03-tests-and-lint.txt`).

`make test` is not run here; it is the brief's acceptance at the end.

### Files

| path | what |
|---|---|
| `brain/src/brain/gateway_voice/tts.py` | the trace: the knob, `TtsTrace`, `ChunkMark`/`ClauseMark`, the `current_trace` ContextVar and the two adapter hooks; `Qwen3TtsEngine.stream` and `StubTtsEngine.stream` call them |
| `brain/src/brain/gateway_voice/session.py` | `_speak` scopes the trace to the clause and records points 2 and 3; `_finish_turn` writes the second ledger row; one new keyword, `trace=`, for the tests |
| `deploy/brain.env.example` | `BRAIN_TTS_TRACE` and `BRAIN_TTS_TRACE_MAX_CHUNKS`, both commented out |
| `tests/rules/test_tts_trace.py` | new; the 27 tests above |
| `bench/19/partB/fixed-text.txt` | the fixed reply |
| `bench/19/partB/speak_trace.py` | the driver, both modes, `--busy`, `--cell`, `--runs`, `--dry-run`, `--self-check` |
| `bench/19/partB/cells.py` | the per-cell table, the hop's share, the per-run detail, what is missing |
| `bench/19/partC/pull_from_gx10_2.sh` | Part C's reverse transfer, or the request for what `gx10-2` must serve |
| `bench/19/partB/00-…, 01-…, 02-…, 03-…, self-check/` | the offline exercise above |

### Part B measurements

**[pending — no run. To take them: set `BRAIN_TTS_TRACE=1` in
`~/.config/hexapod/brain.env` and restart the brain once, outside a nightly
window (01:45–04:45) and outside a task 18 window; then, per arm,
`speak_trace.py --cell <cell> --runs 3` for the two `--via tts` cells and
`--via run` for the Pi's side; then `cells.py --out bench/19/partB/cells.md`.
Four cells × 3 runs, the first chunk, the RTF of production, the Pi's
`behind`/`slow`/`max_gap`, brain-side minus Pi-side, and the LAN hop's share
against 556.2 ms all belong here.]**

### B.1 Local arm

The first two of the brief's four cells, on `gx10-1` with all four engines
local. Taken 2026-09-07 10:18:12Z to 10:27:46Z, one sitting, brain MainPID
2669539 (`ActiveEnterTimestamp` Mon 2026-09-07 10:17:01 UTC) with
`BRAIN_TTS_TRACE=1` live (`bench/19/partB/10-local-arm-restart.txt`). Driver
1.5 h outside the nightly window. The robot spoke the six `--via run` replies
over the head link, as the mode requires.

Versions: driver 580.173.02, kernel 6.17.0-1032-nvidia, Tier A vLLM 0.28.0 on
`127.0.0.1:8000`, TTS `127.0.0.1:8013` (`{"status":"ok","model_loaded":true}`),
`uv` 0.12.9. Arm read from `~/.config/hexapod/brain.env` by the driver and
recorded on every run: `arm: local`, `arm_matches_cell: true`.

The four commands, each `uv run`, in order, with their times:

```
10:18:12Z  uv run python bench/19/partB/speak_trace.py --cell local-idle --via tts --runs 3
10:19:25Z  uv run python bench/19/partB/speak_trace.py --cell local-idle --via run --runs 3 --start-run 4
10:21:59Z  uv run python bench/19/partB/speak_trace.py --cell local-busy --via tts --runs 3 --busy
10:24:50Z  uv run python bench/19/partB/speak_trace.py --cell local-busy --via run --runs 3 --start-run 4 --busy
10:27:53Z  uv run python bench/19/partB/cells.py --out bench/19/partB/cells.md
10:29:27Z  uv run python bench/19/partB/pi_backfill.py --since 2026-09-07T10:18:00Z \
             --until 2026-09-07T10:29:00Z local-idle local-busy      # see "not clean" below
10:29:33Z  uv run python bench/19/partB/cells.py --out bench/19/partB/cells.md   # rebuilt
```

`--start-run 4` numbers the `--via run` runs 4–6 inside the same cell so the
two modes sit side by side without overwriting each other; `via` is on every
row, so `cells.py` and the tables below split them. Console output is in
`bench/19/partB/20-…` through `25-…`; the derived tables in
`26-b1-summary.txt`, `27-gpu-vllm.txt` and `cells.md`.

#### The fixed text's measured audio length

The estimate in the tooling section was 21.4 s at 13.0 characters per second,
carried over from `gx10-2`'s one 78-character sentence. **Measured here: 18.72 s.**
All six `--via tts` runs produced exactly **898,560 bytes** of 24 kHz 16-bit
mono PCM, byte-identical across runs and across both cells:
898,560 / 2 / 24,000 = **18.720 s**, matching the trace's own `audio_seconds`.
So the fixed text is 278 characters in 18.72 s = **14.85 characters per second**,
not 13.0; the four clauses are 5.28 / 5.12 / 6.00 / 2.32 s. That is 13 % under
the estimate and still "about 20 s", so the text stands unchanged for the
remote cells — and it must, since the cells are only comparable with the same
bytes. The trailing pauses are excluded from these bytes by design.

#### The cells

Split by driver mode, because they are two different measurements: `--via tts`
holds the text constant and has no Pi on the far end; `--via run` gives up the
fixed text to put the Pi there. Three runs each, all six clean.

| cell | mode | runs | text | **first chunk** engine→brain ms, p50 (min–max) | **RTF** audio s / wall s | wall s / audio s | audio s | produce s | send lag p50 / max ms | Pi `behind` ms | Pi `slow` | Pi `max_gap` ms | underruns |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `local-idle` | `--via tts` | 3 | fixed, 18.72 s | **570.3** (559.9–571.9) | **1.285** | 0.778 | 18.72 | 14.57 | 2.17 / 2.53 | — | — | — | — |
| `local-idle` | `--via run` | 3 | model reply | **871.4** (870.8–872.0) | **0.911** | 1.098 | 35.52 | 39.11 | 1.48 / 2.47 | 36,609 (36,540–38,231) | 332 of 1,836 (18.1 %) | 3,554 (3,542–3,557) | 2 per run |
| `local-busy` | `--via tts` | 3 | fixed, 18.72 s | **3,953.4** (3,629.7–4,612.2) | **0.441** | 2.268 | 18.72 | 42.46 | 1.61 / 2.59 | — | — | — | — |
| `local-busy` | `--via run` | 3 | model reply | **3,571.3** (3,558.8–3,573.9) | **0.755** | 1.324 | 35.84 | 47.45 | 1.47 / 2.42 | 42,391 (34,490–42,391) | 277 of 1,862 (14.9 %) | 3,578 (3,575–3,590) | 2–6 per run |

Medians of three; the min–max is the three runs. `RTF` above 1.0 is faster
than real time; the reciprocal column is the sense tasks 05, 06 and 17 report
(`gx10-2` standalone 0.734). Every run behind these medians is in
`bench/19/partB/cells.md` and in each `runs/<cell>/<n>/run.json`.

Three things this says on its own:

* **Only the idle fixed-text cell produces faster than real time**, 1.285
  audio seconds per wall second, and its first chunk at 570 ms is within 3 % of
  `gx10-2`'s standalone 556.2 ms (task 17 C.2) — this box's TTS engine, with
  Tier A quiet, is that box's engine. The `--via run` cell on the same idle GPU
  is already **0.911**, i.e. below real time, because Tier A is decoding the
  reply that is being spoken: that is task 15 D.3.3's finding reproduced with
  the chunk trace under it rather than inferred from `behind_ms`.
* **The send to the Pi is not the problem in any cell.** Brain-side send lag —
  chunk received from the adapter to its last 20 ms frame handed to
  `send_bytes` — is p50 1.4–2.2 ms and max 2.6 ms in all four cells, and it does
  not move with contention. Production moves by a factor of three; the send
  moves by 0.7 ms.
* **The deficit at the Pi is production, not transport.** `behind` is 36.6 s of
  a 49 s reply idle and 42.4 s of a 56 s reply busy, i.e. **74.6 % and 75.5 %
  of the reply's own wall** — but `max_gap` is 3.55 s in both cells, within
  36 ms of itself across all six runs on two different GPU loads. A network
  that were the cause would move its own worst gap; this one does not.

#### Brain-side minus Pi-side

Per `--via run` run, the brain's last frame to `send_bytes` against the Pi's
`ws-speak summary` end, and the Pi's socket wall against the brain's produce
window:

| run | brain last send (wall) | Pi socket start | Pi socket end | **Pi end − brain last send** | Pi `wall_s` | brain produce s | **Pi wall − brain produce** |
|---|---|---|---|---|---|---|---|
| `local-idle` 4 | 10:20:08.351Z | 10:19:26.473Z | 10:20:17.853Z | **9.50 s** | 51.38 | 41.01 | 10.37 |
| `local-idle` 5 | 10:20:59.967Z | 10:20:20.023Z | 10:21:08.603Z | **8.64 s** | 48.58 | 38.99 | 9.59 |
| `local-idle` 6 | 10:21:51.901Z | 10:21:11.830Z | 10:22:00.890Z | **8.99 s** | 49.06 | 39.11 | 9.95 |
| `local-busy` 4 | 10:25:43.237Z | 10:24:54.869Z | 10:25:50.899Z | **7.66 s** | 56.03 | 47.45 | 8.58 |
| `local-busy` 5 | 10:26:47.636Z | 10:25:59.232Z | 10:26:55.282Z | **7.65 s** | 56.05 | 47.49 | 8.56 |
| `local-busy` 6 | 10:27:44.753Z | 10:27:04.048Z | 10:27:51.728Z | **6.97 s** | 47.68 | 39.67 | 8.01 |

**Read this difference for what it is: it is not the head link's carry time.**
It is the Pi still *playing out* audio the brain has already finished sending —
the buffered tail. The brain sends its last frame 7–9.5 s before the Pi's
socket closes, because production ran behind real time all reply and the Pi is
draining what it has. The brief expected "brain-side minus Pi-side" to be the
same in every cell; the number that is stable across all six runs is not this
one but **`max_gap`, 3,554–3,590 ms, a 36 ms spread across two GPU loads** —
the head link's own worst-case carry, and the column that should be compared
against the remote arm. The drain tail moves with contention (9.0 s idle → 7.4 s
busy, and it shrinks under load only because production is so slow the Pi has
less left to drain), so it is a production number wearing a transport number's
clothes. `cells.py`'s `brain − Pi` column computes this same quantity with the
sign the other way (−9.95 s idle, −8.57 s busy) and is left as it is; this
table is the one to read.

The per-chunk `brain send → arrival` on the same box, from the `--via tts`
runs' `chunks.csv` (the driver is the far end there, one process on one box),
is the closest thing to a pure carry number this cell can produce and is in
those files; the head link's real share needs the remote arm's `max_gap` beside
this one, in B.2.

#### What the busy probe did

The busy cells put one `chat.send` on `/robot?session=busy-probe` decoding a
long plain-prose reply through the trace, aborted at the end
(`reason: bench19-partB`). Tier A's own `/metrics`, polled every 5 s
(`bench/19/partB/vllm_metrics.txt`, `27-gpu-vllm.txt`):

| cell / mode | `num_requests_running` p50 (max) | `num_requests_waiting` p50 (max) | GPU power W p50 / max | GPU util % p50 | SM MHz p50 | temp max °C |
|---|---|---|---|---|---|---|
| `local-idle` `--via tts` | 0.0 (0.0) | 0.0 (0.0) | 32.9 / 34.9 | 95 | 2515 | 51 |
| `local-idle` `--via run` | 0.0 (1.0) | 0.0 (0.0) | 34.4 / 81.6 | 96 | 2502 | 62 |
| `local-busy` `--via tts` | 1.0 (1.0) | 0.0 (0.0) | 34.6 / 82.1 | 96 | 2502 | 68 |
| `local-busy` `--via run` | 1.0 (2.0) | 0.0 (0.0) | 36.8 / 83.5 | 96 | 2502 | 71 |

1 Hz GPU sampling by `bash bench/05/gpu_sample.sh 1500 bench/19/partB/gpu.csv`,
started 10:18:04Z (PID 2669716) and stopped by PID at 10:27:53Z, 589 rows;
the 5 s `/metrics` poller (PID 2669718) stopped the same way, 116 rows. No
throttling in any sample: `clocks_throttle_reasons.active` was
`0x0000000000000000` in all 589.

**The effect of contention, with the text held constant.** The `--via tts`
pair is the clean comparison, same 278 characters and same 18.72 s of audio
either side:

* **first chunk 570 ms → 3,953 ms, ×6.9.** The engine's first PCM byte, as the
  brain's adapter sees it, with nothing on the wire between them — one process
  sharing one GPU with a decode.
* **production 1.285 → 0.441 audio s per wall s, ×2.9 slower.** The same
  18.72 s of speech takes 14.57 s of wall idle and 42.46 s busy: **2.27 s of
  wall per second of speech**. Below real time is not marginal here, it is by a
  factor of two.
* At the Pi, the busy `--via run` cell's `behind` rises from 36.6 s to 42.4 s
  and its underruns from 2 per run to 2–6 per run, while `slow` as a share of
  chunks *falls* (18.1 % → 14.9 %) because the reply's wall grew faster than
  its late chunks did.
* One decode is enough. `num_requests_running` never exceeded 2, waiting stayed
  at 0 throughout, and GPU power p50 moved only 32.9 W → 36.8 W: the GB10 is not
  power- or queue-limited, the two workloads are simply interleaving on the same
  SMs. Utilisation reads 95–96 % in *every* cell including the idle one, so it
  is not the signal here; the first-chunk and RTF columns are.

That is the two-box case stated in one line: on this box, a single concurrent
decode costs the speech path 3.4 s of first audio and takes production from
1.29× real time to 0.44×.

#### Not clean

* **A driver bug, found and fixed here, in the driver only.**
  `speak_trace.py` read the Pi's journal as soon as the reply's `audio.end` and
  the ledger rows had landed. The Pi writes its `ws-speak summary` line when
  *playback* drains, which on these replies is 7–9.5 s later (the table above),
  so all six `--via run` runs were first written with `pi.rows: []` and no
  arrival deficit — the window it asked for was right, the moment it asked was
  too early. Recorded, then back-filled read-only rather than re-run:
  `bench/19/partB/pi_backfill.py` re-reads the same journal through the same
  `bench/10/pi_summary.py` call for a window covering all twelve runs and
  patches `pi`, `pi_row` and `summary` in each `run.json` by the same `run_id`
  match the driver uses. **6 of 6 matched and patched**
  (`bench/19/partB/25-pi-backfill.txt`); `cells.py` was then re-run. The
  brain, the units and the engines were not touched. `speak_trace.py` itself is
  left as it is — the fix belongs in its post-run wait and the remote cells
  should either raise `--run-drain` past the drain tail or call `pi_backfill.py`
  after the cell, which is what B.2 will do.
* The `--via tts` runs have **no Pi row**, by design and not by failure: that
  mode's audio never crosses the head link. `cells.py`'s "what is missing"
  names runs 1–3 of both cells for this reason, correctly.
* `cells.py`'s per-cell row merges the two modes into one median (`local-idle`
  first chunk "721 (560–872)"), which is the median of two populations. The
  tables above split them; `cells.md` is kept unedited as the tool's own output.
* The `--via run` replies are the model's, so their length is not fixed:
  35.52 s, 35.52 s, 37.60 s idle and 35.84 s, 35.84 s, 31.36 s busy. Their
  RTF and `behind` are therefore comparable within a cell and across cells only
  as ratios, which is what the table reports.
* `cells.py`'s `brain − Pi` column is a drain tail, not the head link's share;
  see the caveat above the per-run table.
* `remote-idle` and `remote-busy` are still **[pending]**, and with them B.3's
  LAN hop share against 556.2 ms. Nothing was sent to `gx10-2` in this sitting.
* The Pi journal was read read-only over SSH by `bench/10/pi_summary.py`, whose
  `fetch_journal` masks `?token=`-style query secrets before anything reaches
  disk. **Confirmed**: the two journal pulls reported no unmasked hit, and
  `grep -ri 'token=' bench/19/partB` is empty.

## Part C: the turns

**[pending]**

## Part D: Ryan's turns

**[pending — not blocking]**

## Part E: end state and the answer

**[pending]**

## Acceptance

| criterion | state |
|---|---|
| Part A's switch works in both directions with the barriers following the env file | code done and tested offline; **both directions unverified live** |
| the Makefile creates the log directory | done (`units-install`, before the copy); not run — `make units-install` copies units live and is deliberately left to the operator |
| Part B's four cells, three runs each, traces under `bench/19/` | pending |
| Part C's ABAB tables, both boxes' power and engine lines, the reverse transfer | pending |
| Part E written; the brain left in the state it names | pending |
| `make test` and `make lint` clean | `make lint` clean; `make test` not run in Part A |
