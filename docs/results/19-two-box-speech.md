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

## Part B: the trace that separates transport from production

**[pending]**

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
