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

### B.2 Remote arm

The other two of the brief's four cells, on `gx10-1` with **Tier A local and
Tier B, TTS and STT on `gx10-2` (10.0.0.46)**. Taken 2026-09-07 10:35:54Z to
10:43:05Z, one sitting, brain MainPID **2715214**
(`ActiveEnterTimestamp` Mon 2026-09-07 10:34:01 UTC) with `BRAIN_TTS_TRACE=1`
live, the arm read out of `~/.config/hexapod/brain.env` by the driver on every
run: `arm: remote`, `arm_matches_cell: true`, `tts=http://10.0.0.46:8013`.
The three local speech units were down for the whole sitting. The robot spoke
the six `--via run` replies over the head link, as the mode requires. Nothing
was written to `gx10-2`: the brain's own engine calls, plus one read-only
`GET /health` and the 5 s `GET /metrics` poll on `10.0.0.46:8004`.

Versions unchanged from B.1: driver 580.173.02, kernel 6.17.0-1032-nvidia,
Tier A vLLM 0.28.0 on `127.0.0.1:8000`, `uv` 0.12.9. Remote TTS
`http://10.0.0.46:8013/health` → `{"status":"ok","model_loaded":true}`; remote
Tier B `http://10.0.0.46:8004/health` → 200. `gx10-2`'s own GPU and engine
lines for this window are that box's worker's to report, under
`bench/17/task19-windows/2026-09-07T1020Z/`; none of the numbers below are
read from that box.

The four commands, each `uv run`, in order, with their times:

```
10:35:53Z  uv run python bench/19/partB/speak_trace.py --cell remote-idle --via tts --runs 3
10:37:14Z  uv run python bench/19/partB/speak_trace.py --cell remote-idle --via run --runs 3 --start-run 4
10:39:24Z  uv run python bench/19/partB/pi_backfill.py --since 2026-09-07T10:35:00Z --until 2026-09-07T10:39:24Z remote-idle
10:39:31Z  uv run python bench/19/partB/speak_trace.py --cell remote-busy --via tts --runs 3 --busy
10:40:59Z  uv run python bench/19/partB/speak_trace.py --cell remote-busy --via run --runs 3 --start-run 4 --busy
10:43:05Z  uv run python bench/19/partB/pi_backfill.py --since 2026-09-07T10:39:00Z --until 2026-09-07T10:43:05Z remote-busy   # run 6 not yet drained
10:43:19Z  uv run python bench/19/partB/pi_backfill.py --since 2026-09-07T10:39:00Z --until 2026-09-07T10:43:19Z remote-busy   # run 6 patched
10:43:35Z  uv run python bench/19/partB/cells.py --out bench/19/partB/cells.md
```

Console output in `bench/19/partB/30-…` through `36-…`; the derived tables in
`37-b2-summary.txt`, `38-gpu-vllm-remote.txt` and the rebuilt `cells.md`.

The fixed text is unchanged and produced the same **898,560 bytes = 18.720 s**
of 24 kHz mono PCM in all six `--via tts` runs on this arm as on the local one,
so the two arms' `--via tts` cells are the same bytes either side.

#### The four cells, side by side

Medians of three; the min–max is the three runs. Split by driver mode, as B.1
split them, because `--via tts` holds the text constant with no Pi on the far
end and `--via run` gives up the fixed text to put the Pi there. `RTF` above
1.0 is faster than real time; the reciprocal column is the sense tasks 05, 06
and 17 report (`gx10-2` standalone 0.734). The `local-*` rows are B.1's,
unchanged.

| cell | mode | runs | text | **first chunk** engine→brain ms, p50 (min–max) | **RTF** audio s / wall s | wall s / audio s | audio s | produce s | send lag p50 / max ms | Pi `behind` ms | Pi `behind` % of wall | Pi `slow` | Pi `max_gap` ms | Pi `first_text` ms | underruns |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `local-idle` | `--via tts` | 3 | fixed, 18.72 s | 570.3 (559.9–571.9) | 1.285 | 0.778 | 18.72 | 14.57 | 2.17 / 2.53 | — | — | — | — | — | — |
| `local-idle` | `--via run` | 3 | model reply | 871.4 (870.8–872.0) | 0.911 | 1.098 | 35.52 | 39.11 | 1.48 / 2.47 | 36,609 | 74.6 | 333 of 1,836 (18.1 %) | 3,554 (3,542–3,557) | 9–17 | 2 per run |
| `local-busy` | `--via tts` | 3 | fixed, 18.72 s | 3,953.4 (3,629.7–4,612.2) | 0.441 | 2.268 | 18.72 | 42.46 | 1.61 / 2.59 | — | — | — | — | — | — |
| `local-busy` | `--via run` | 3 | model reply | 3,571.3 (3,558.8–3,573.9) | 0.755 | 1.324 | 35.84 | 47.45 | 1.47 / 2.42 | 42,324 | 75.5 | 277 of 1,862 (14.9 %) | 3,578 (3,575–3,590) | 8–19 | 2–6 per run |
| **`remote-idle`** | `--via tts` | 3 | fixed, 18.72 s | **575.7** (566.7–653.8) | **1.268** | 0.788 | 18.72 | 14.76 | 1.12 / 1.44 | — | — | — | — | — | — |
| **`remote-idle`** | `--via run` | 3 | model reply | **582.6** (576.2–594.3) | **1.268** | 0.788 | 36.08 | 28.41 | 0.89 / 3.19 | 25,969 (25,950–26,057) | 66.5 | 422 of 1,941 (21.6 %) | **571 (567–577)** | 9–10 | **0–1 per run** |
| **`remote-busy`** | `--via tts` | 3 | fixed, 18.72 s | **576.3** (564.6–591.1) | **1.180** | 0.848 | 18.72 | 15.87 | 1.05 / 1.55 | — | — | — | — | — | — |
| **`remote-busy`** | `--via run` | 3 | model reply | **575.2** (565.3–579.1) | **1.274** | 0.785 | 33.84 | 26.47 | 0.99 / 6.50 | 24,443 (22,054–31,517) | 66.5 | 380 of 1,815 (20.9 %) | **566 (557–571)** | 8–10 | **1 per run** |

What the two new rows say against the two old ones:

* **Contention disappears from the speech path.** On the local arm one
  concurrent decode took the fixed text's first chunk from 570 ms to 3,953 ms
  (×6.9) and production from 1.285 to 0.441. On the remote arm the same busy
  probe moves the first chunk 575.7 → 576.3 ms (**0.6 ms**, inside the run
  spread) and production 1.268 → 1.180 in `--via tts`, 1.268 → 1.274 in
  `--via run`. The engine is on the other box's GPU and Tier A's decode no
  longer touches it.
* **The `--via run` cell is the one that changed character.** Locally it was
  0.911 idle and 0.755 busy — below real time in both, which is task 15
  D.3.3's wall. Remotely it is **1.268 idle and 1.274 busy**: the same reply
  produced faster than it is spoken whether or not Tier A is decoding.
* **The Pi stops starving.** `behind` falls from 74.6/75.5 % of the reply's
  wall to **66.5 % in both remote cells**, `max_gap` from 3,554–3,590 ms to
  **557–577 ms**, and underruns from 2 per run (idle) and 2–6 (busy) to
  **0–1 per run** in both. `slow` as a share of chunks *rises* (18.1/14.9 % →
  21.6/20.9 %) because the reply's wall shrank faster than its late chunks
  did — the same arithmetic B.1 flagged in the other direction.
* **The send to the Pi is still not the problem, and is slightly cheaper.**
  Brain-side send lag is p50 0.89–1.12 ms on this arm against 1.47–2.17 ms on
  the local one, on a box whose GPU is now doing a third of the work. Two
  single-run maxima stand out — 3.19 ms (`remote-idle` 6) and 6.50 ms
  (`remote-busy` 6) — and both are one chunk out of 138 and 170.

#### Brain-side minus Pi-side, and the drain tail

Same table as B.1's, for the remote runs; the local rows repeated for the
comparison:

| run | Pi `wall_s` | brain produce s | **Pi wall − brain produce** (drain tail) |
|---|---|---|---|
| `local-idle` 4 / 5 / 6 | 51.38 / 48.58 / 49.06 | 41.01 / 38.99 / 39.11 | 10.37 / 9.59 / 9.95 |
| `local-busy` 4 / 5 / 6 | 56.03 / 56.05 / 47.68 | 47.45 / 47.49 / 39.67 | 8.58 / 8.57 / 8.01 |
| `remote-idle` 4 / 5 / 6 | 38.79 / 39.16 / 39.76 | 28.11 / 28.45 / 28.41 | **10.69 / 10.72 / 11.35** |
| `remote-busy` 4 / 5 / 6 | 36.78 / 33.18 / 47.14 | 26.47 / 24.25 / 34.36 | **10.31 / 8.93 / 12.78** |

B.1's reading holds and is confirmed by the other arm: this difference is the
Pi **playing out** what the brain has already finished sending, not the head
link's carry. It is now *larger* on the arm where everything is faster
(10.3–12.8 s remote against 8.0–10.4 s local), which is exactly what a drain
tail does when production outruns playback: the brain finishes sooner, so the
Pi has more left in hand. `cells.py`'s `brain − Pi` column is this quantity
with the sign reversed (−10.7 s `remote-idle`, −10.3 s `remote-busy`) and is
left as the tool's own output.

#### The head link's share: the column that is actually constant

The brief expected one column to be the same in all four cells. **It is not
`max_gap`.** `max_gap` is 3,554–3,590 ms on the local arm and 557–577 ms on
the remote one — a sixfold difference across the same head link, the same Pi
and the same 20 ms frames. It cannot be the link: `max_gap` is the worst
*inter-arrival* gap, and it tracks whatever stalls upstream of the socket. On
the local arm that is a clause boundary waiting on a TTS engine sharing a GPU
with Tier A (and 3.55 s is of the order of that arm's own first-chunk
latency); on the remote arm the engine answers in 0.57 s and the worst gap is
0.57 s. B.1 read it as the head link's own worst-case carry because it had one
arm's numbers; with the second arm it reads as an upstream-production number,
like the drain tail.

**The column that is constant across all four cells is the Pi's
`first_text_ms`: 8–19 ms in all twelve `--via run` runs, p50 ≈ 10 ms**, and it
does not move with the arm (9–17 local, 8–10 remote) or with the GPU load. That
is the brain's first frame leaving `send_bytes` to the Pi's daemon acting on
it — the head link's share, and it is one hundredth of the differences the
cells are measuring. Beside it, the brain-side send lag (p50 0.89–2.17 ms, max
6.5 ms in twenty-four runs) bounds the brain's own contribution.

The per-chunk `brain send → arrival` from the `--via tts` runs' `chunks.csv`
is not the head link at all in either arm — the driver is the far end and it
runs on this box — and it reads p50 −0.1 to −0.6 ms (the two clocks are the
same clock; the sign is a read/write ordering artefact) with a max of ~42 ms
in every cell. It is recorded, and it is a loopback number.

#### What the busy probe did, and the GPU with three engines gone

1 Hz GPU sampling by `bash bench/05/gpu_sample.sh 1500 bench/19/partB/gpu-remote.csv`,
started 10:35:44Z (PID 2720275) and stopped by PID at 10:43:19Z, 455 rows; the
5 s poller (PID 2720276), which polls **Tier A on `127.0.0.1:8000` and Tier B
on `10.0.0.46:8004`, both read-only GETs**, stopped the same way, 89 rows. No
throttling in any sample (`clocks_throttle_reasons.active` `0x0…0` in all 455).

| cell / mode | GPU power W p50 / max | GPU util % p50 | SM MHz p50 | temp max °C | Tier A running p50 (max) | Tier A waiting p50 (max) | Tier B running p50 (max) | Tier B waiting p50 (max) |
|---|---|---|---|---|---|---|---|---|
| `remote-idle` `--via tts` | **10.2 / 10.5** | **0** | 2405 | 42 | 0.0 (0.0) | 0.0 (0.0) | 0.0 (0.0) | 0.0 (0.0) |
| `remote-idle` `--via run` | **11.0 / 81.3** | **0** | 2411 | 55 | 0.0 (1.0) | 0.0 (0.0) | 0.0 (0.0) | 0.0 (0.0) |
| `remote-busy` `--via tts` | 33.5 / 82.5 | 96 | 2522 | 63 | 1.0 (1.0) | 0.0 (0.0) | 0.0 (1.0) | 0.0 (0.0) |
| `remote-busy` `--via run` | 34.7 / 84.6 | 96 | 2502 | 64 | 1.0 (2.0) | 0.0 (0.0) | 0.0 (1.0) | 0.0 (0.0) |

Two things here that the local cells could not show. **Idle now reads idle.**
B.1 measured 95–96 % utilisation and 32.9 W in *every* cell including the idle
one and concluded utilisation was not the signal; with the three speech units
stopped, `remote-idle` reads **0 % and 10.2 W**. The 95 % floor on the local
arm was the resident speech engines, not Tier A. This box's GPU on the remote
arm is genuinely quiet between decodes. And **Tier B answered from the other
box** — `num_requests_running` on `10.0.0.46:8004` touched 1 during the busy
cells, i.e. the mind loop's Tier B traffic left this box, as the arm intends.
Neither number is `gx10-2`'s GPU; that box's worker reports its own.

#### The STT path: not exercised by these cells, and why

The brief asks for the `--via run` turns' STT first-partial and final latency,
since the microphone stream crosses Wi-Fi upstream on this arm. **The rows do
not carry them, on either arm, and not because of the arm.** Every `--via run`
run's `turn_marks` in the ledger has `anchor: "attach"`, `transcript_chars: 0`,
`driven: true`, and its `chain` reads:

```
eos_to_first_partial_ms: null   eos_to_commit_ms: null   eos_to_final_ms: null
final_to_send_ms: null          send_to_first_delta_ms: null
```

in all twelve runs, six local and six remote. `speak_trace.py --via run` drives
a `chat.send` on `/robot` — text in, no audio in — so the voice gateway's STT
leg never runs and its marks are correctly null; the chain is anchored at
`attach` instead of at end-of-speech. What the same rows *do* give, and it is
the downstream half of the same chain, is `eos`(=attach)`→first clause` and
`→first audio`:

| cell | attach→first clause ms (3 runs) | **attach→first audio ms** (3 runs) |
|---|---|---|
| `local-idle` | 779 / 859 / 894 | 1,651 / 1,732 / 1,766 |
| `local-busy` | 847 / 842 / 954 | **4,407 / 4,414 / 4,529** |
| `remote-idle` | 732 / 813 / 824 | **1,315 / 1,390 / 1,419** |
| `remote-busy` | 889 / 775 / 1,177 | **1,464 / 1,354 / 1,743** |

Read across the busy row: first audio after the turn starts is **4.4 s local,
1.5 s remote**, a 2.9–3.1 s saving, and the remote arm's busy figure is within
0.2 s of its own idle figure. The first-clause column barely moves (0.73–1.18 s
everywhere) because that is Tier A, which is local on both arms.

A real STT number needs a turn with audio going in: Part C's harness turns and
Part D's spoken turns are where it comes from, and on this arm that path adds
the Wi-Fi hop upstream of the brain. **Recorded as not-measured here rather
than substituted.**

#### Not clean

* **`remote-busy` run 6 needed the backfill twice.** Its reply was the longest
  of the sitting (43.76 s of audio) and its Pi `ws-speak summary` had not been
  written when `pi_backfill.py` first ran 3 s after the driver exited; the run
  reported `no row`. Recorded, then re-run 14 s later with the window extended
  — `matched, patched`, and runs 4 and 5 reported `matched` (already patched,
  not re-written). **12 of 12 `--via run` runs across the four cells now carry
  their Pi row.** This is B.1's drain-tail race, unchanged: the backfill has to
  be later than the drain, which on this arm is 10–13 s, not 7–9 s.
* The `--via tts` runs have **no Pi row** on this arm either, by design;
  `cells.py`'s "what is missing" names runs 1–3 of both remote cells for that
  reason, correctly.
* `cells.py`'s per-cell row still merges the two modes into one median; the
  table above splits them, and `cells.md` is kept unedited as the tool's output.
* The `--via run` replies are the model's, so their length is not fixed:
  35.60 / 36.08 / 36.08 s idle and 33.84 / 30.16 / 43.76 s busy. Their RTF,
  `behind` and `slow` are comparable as ratios, which is what the table reports.
* `remote-idle` run 1 is the sitting's one outlier first chunk, 653.8 ms
  against 566.7 and 575.7 — a first-request effect on the remote engine after
  five minutes idle; it is left in the median (575.7) and shown in the min–max.
* Nothing on `gx10-2` was started, stopped or configured. The only traffic to
  it was the brain's own engine calls, one `/health` GET and the 5 s
  `/metrics` GET.
* The Pi journal was read read-only over SSH by `bench/10/pi_summary.py`,
  whose `fetch_journal` masks `?token=`-style query secrets before anything
  reaches disk. **Confirmed for this sitting**: the three journal pulls
  reported no unmasked hit, and `grep -ril 'token=' bench/19/partB bench/19/partC`
  is empty. The driver's own auth line prints `(token found)` and never a value.
* **B.1's 1 Hz sampler outlived its `kill`.** `bench/19/partB/gpu.csv` kept
  growing to 10:43:04Z, i.e. the full 1,500 s B.1 asked for from 10:18:04Z; one
  of the two PIDs B.1 recorded as "stopped by PID at 10:27:53" was not. It was
  found already exited at the end of this sitting, so nothing was killed here.
  The effect is that `gpu.csv` also covers this window from a second 1 Hz
  `nvidia-smi` reader; **`gpu-remote.csv` is the file the B.2 table is built
  from**, and two `nvidia-smi` polls a second is not a load this box notices
  (`remote-idle` still reads 0 % and 10.2 W). Worth a check next sitting that a
  `kill` took.

#### The three local units, as found

Read (not changed) at 10:35Z, after Part A's `speech-remote` had stopped them:

| unit | `ActiveState` / `SubState` | `Result` | `ExecMainCode` / `ExecMainStatus` |
|---|---|---|---|
| `tts-qwen3-vc` | `inactive` / `dead` | `success` | 2 / 15 (exited on SIGTERM) |
| `tier-b-vllm` | `inactive` / `dead` | `success` | 1 / 0 (exited 0) |
| **`stt-nemo-speech`** | **`failed` / `failed`** | **`timeout`** | **2 / 9 (SIGKILL)** |

`systemctl --user status stt-nemo-speech --no-pager | head -5`:

```
× stt-nemo-speech.service - STT: NeMo-Speech.cpp streaming EN ASR on :18801 (Hexapod)
     Loaded: loaded (/home/ryan/.config/systemd/user/stt-nemo-speech.service; enabled; preset: enabled)
     Active: failed (Result: timeout) since Mon 2026-09-07 10:33:54 UTC; 1min 16s ago
   Duration: 1d 4h 35min 46.733s
```

**Why it is `failed` and not `inactive`, and whose doing it is.** The journal
is unambiguous:

```
10:32:54 Stopping stt-nemo-speech.service...
10:33:54 stt-nemo-speech.service: State 'stop-sigterm' timed out. Killing.
10:33:54 Killing process 43533 (nemo-speech) with signal SIGKILL.
10:33:54 Main process exited, code=killed, status=9/KILL
10:33:54 Failed with result 'timeout'.
```

**It is the engine's doing, not the unit's.** The unit has no `ExecStop`, the
defaults `KillMode=control-group` / `KillSignal=SIGTERM`, `TimeoutStopSec=60`
and no `SuccessExitStatus` — a stop that a well-behaved process would answer in
milliseconds. `nemo-speech` (PID 43533, up 1 d 4 h 36 m, 908.9 MiB peak) did not
exit on SIGTERM within the 60 s, so systemd escalated to SIGKILL; a stop that
ends in the escalation is `Result=timeout`, and a unit whose result is not
`success` is left `failed` rather than `inactive`. This is **not** task 10's
brain case, where the unit exited *on* SIGTERM with 143 and the fix was to tell
systemd that 143 is a success — here the process never exited on the signal at
all, and `SuccessExitStatus=SIGKILL` would only paper over a 60 s stop. The
honest fixes are in the unit (a `TimeoutStopSec` that matches what the engine
needs, or an `ExecStop` that asks the server to shut down) or in the engine
(handle SIGTERM), and both are Part A's to make, not this measurement's.
The stop took **60 s** as a result, which is worth knowing before any arm
switch is timed. Note also that the 2026-09-06 04:52 stop in the journal was
instantaneous — the engine had been up 59 s and had no model resident; the
hang appears after a long run.

### B.3 The LAN hop's share

The brief's B.3: on the remote arm, the gap between the engine's standalone
first chunk on `gx10-2` (**556.2 ms**, task 17 Part C.2, that box's number) and
what this box's brain sees is the LAN hop's share. Per cell, `--via tts` mode,
which is the mode that holds the text constant:

| cell | mode | brain-seen first chunk ms, p50 (min–max) | `gx10-2` standalone ms | **LAN hop's share** ms, p50 (min–max) |
|---|---|---|---|---|
| `remote-idle` | `--via tts` | 575.7 (566.7–653.8) | 556.2 | **19.5 (10.5–97.6)** |
| `remote-busy` | `--via tts` | 576.3 (564.6–591.1) | 556.2 | **20.1 (8.4–34.9)** |
| `remote-idle` | `--via run` | 582.6 (576.2–594.3) | 556.2 | 26.4 (20.0–38.1) |
| `remote-busy` | `--via run` | 575.2 (565.3–579.1) | 556.2 | 19.0 (9.1–22.9) |

**The LAN hop costs about 20 ms of first audio, p50, and it does not care
whether this box's GPU is busy.** 19.5 ms idle against 20.1 ms busy in the
constant-text mode is a 0.6 ms difference, which is noise at this scale; the
whole twelve-run spread is 8.4–97.6 ms and every value above 40 ms is one run,
`remote-idle` 1, the first request to an engine that had been idle five
minutes. The p50 sits exactly where task 17 A.2's ping p50 of 6.7 ms and its
p95 of 75 ms said a request/response round trip plus a first PCM frame would
sit; the tail is the same Wi-Fi tail that task 17 measured, and it shows up
here as one run in twelve, not as a floor.

Set that beside what the hop buys. **20 ms of transport against 3,383 ms of
contention**: the same fixed text's first chunk is 3,953 ms on the local arm
with one concurrent decode and 576 ms on the remote arm with the same decode
running. On this path, today, over Wi-Fi, the hop is 0.6 % of the number it
removes.

The per-chunk send timing says the same thing for the steady state and not
just the first byte. Brain-side send lag — chunk out of the adapter to its last
20 ms frame handed to `send_bytes` — is p50 **0.89–1.12 ms** on the remote arm
against **1.47–2.17 ms** on the local one, i.e. the hop does not add measurable
per-chunk cost on this box's side at all; what changes is that the chunks are
bigger and more numerous (65–170 per run remote against 31–62 local, `chunk_bytes_p50`
14,474 B) because the remote engine streams them as fast as it makes them.

And the Pi's own worst gap, the column B.1 nominated as the head link's stable
one: **3,554–3,590 ms local against 557–577 ms remote**, over the same head
link, the same Pi and the same frames in every cell. Since the head link is
identical in all four cells, that sixfold difference is *by construction*
upstream of the brain — it is the TTS engine's first-chunk latency at a clause
boundary, which is 3.5 s when the engine shares a GPU with Tier A and 0.57 s
when it does not. The head link's actual share is the constant column named in
B.2: the Pi's `first_text_ms`, **8–19 ms across all twelve runs and both arms**.
So of a `--via run` turn's ~1.3 s to first audio on the remote arm, roughly
20 ms is the LAN hop to `gx10-2`, roughly 10 ms is the head link to the Pi, and
the rest is Tier A's first clause plus the engine's own 556 ms.

## Part C: the turns

The ten-turn ABAB tables are **[pending]**.

### The reverse-direction transfer (closes task 17 A.2): not measured

`bash bench/19/partC/pull_from_gx10_2.sh --out bench/19/partC/01-reverse-transfer.txt`,
2026-09-07 10:43:39Z, **exit 2, nothing pulled and nothing timed**: `gx10-2` is
not serving a 10 MB file at any address the script knows. It probed, GET only,
read-only, four candidates and got no content-length from any:
`http://10.0.0.46:8099/xfer-10mb.bin`, `…:8099/xfer/xfer-10mb.bin`,
`…:8000/xfer-10mb.bin`, `…:8080/xfer-10mb.bin`. Nothing else was sent to that
box and nothing on it was touched; the script refuses to derive a link number
from the three engine ports because that would put its GPU in the measurement.

**What `gx10-2`'s worker must serve for this one line to exist** (its box, its
call — passed through the planning session, per CLAUDE.md):

```
mkdir -p ~/xfer && cd ~/xfer
head -c 10485760 /dev/urandom > xfer-10mb.bin
sha256sum xfer-10mb.bin          # recorded in gx10-2's results
python3 -m http.server 8099 --bind 10.0.0.46
```

Exactly 10,485,760 bytes of random (incompressible) data, the size task 17 A.2
used in the other direction so the two numbers compare; bound to `10.0.0.46`,
because task 17 A.1 found that box answers there and not on loopback; up for
the length of the window and then stopped. When it is up, the one line here is
the same command re-run. Until then **task 17 A.2 stays open**, and the only
gx10-2→gx10-1 throughput figure on record remains task 17's own from that box's
side (33 Mbit/s one stream, 176 on eight).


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
