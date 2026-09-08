# Task 19 results: the speech engines on the second box

Brief: `docs/tasks/19-two-box-speech.md`
Host: **`gx10-1`** (the brain, Tier A and the robot's head link). Where a
`gx10-2` number appears it is quoted from `docs/results/17-gx10-2-baseline-and-speech-box.md`
or reported by that box's worker and labelled with its box.
Raw output: `bench/19/`.

Repo state Part A was written against: `49dd3d09e87543fa28221f8d02c1ad640c8b48ea`
("Task 18 review fixes").

**The final state, 2026-09-07 14:14:00Z.** The task is complete except Part D
(Ryan was not at the robot; not blocking). Written against HEAD
`2ab7ac122f1a` ("Task 19 Part C: arm B2 (remote), the end-state switch, the
ABAB table"), with this write-up, the A.3 close item's Makefile/unit/test
change on top of it, uncommitted. **The brain ended on the REMOTE arm**,
because Part C's remote arm won both of the brief's two columns on both passes
(underruns 0.25 and 0.02 per 100 chunks against 0.39 and 0.27; eos → first
audio 1.994 s and 2.456 s against 2.959 s and 4.031 s): `brain.service` active,
`MainPID` **3288998**, `ActiveEnterTimestamp` Mon 2026-09-07 **14:13:58 UTC**,
`NRestarts=0`, serving `/robot` with two robot sockets on the head link. Tier A
is local and untouched at `http://127.0.0.1:8000`; **Tier B, TTS and STT are on
`gx10-2`** at `http://10.0.0.46:8004`, `http://10.0.0.46:8013` and
`ws://10.0.0.46:18801/v1/realtime`. This box's three speech units are down:
`tier-b-vllm` and `tts-qwen3-vc` `inactive (dead, success)`, `stt-nemo-speech`
`failed (Result: timeout)` — the engine does not answer SIGTERM and systemd
escalates at 60 s, which is the engine's doing and not the switch's (E.2; task
21 adds the `ExecStop`). `tier-a-vllm` and `brain` active. `MemFree` 47.83 GB.
`uv run pytest tests/deploy` → **68 passed**, `make lint` clean; `make test` was
not run in this session and is not claimed. The flip back is `make speech-local`
and a restart, about two and a half minutes.

Engine addresses: `bench/17/speech-box.env`, committed by `gx10-2`'s worker in
task 17 Part C.3 — `ws://10.0.0.46:18801/v1/realtime`, `http://10.0.0.46:8013`,
`http://10.0.0.46:8004`. `BRAIN_TIER_A_URL` stays on this box in both arms.

> **What Part A was when it was written (the 09:00Z sitting).** Part A below
> is the CODE, written and tested on 2026-09-07 without switching arms: a task 18 re-run window was
> about to occupy the brain, and the brief forbids switching inside one. Every
> place a number from an actual switch belongs says **[verification pending]**.
> Nothing in Part A was run against the live units: no unit was started,
> stopped or restarted, `make units-install` was not run, and the live
> `~/.config/hexapod/brain.env` was read for four URL keys and otherwise
> untouched (both switch directions were exercised with `--dry-run`, which
> executes nothing — `bench/19/partA/03-` and `04-`).
>
> **Everything that paragraph calls pending has since been run**, later the same
> day: `make units-install` at 09:48:47Z and both switch directions from
> 10:32:54Z. See **Part A (verification)** below; the A.1–A.4 text is left as it
> was written.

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

Memory with the three units down, measured
(`bench/19/partA/20-speech-remote.txt`, both readings printed by
`deploy/speech-arm.sh` itself): **`MemFree` 10,469,232 kB = 10.47 GB with all
four engines local, 49,743,084 kB = 49.74 GB with the three stopped — 39.3 GB
returned.** `free -g` went from 9 free / 19 available to 47 free / 57 available.
`MemFree` is the figure that matters here and not `MemAvailable`: task 07
Part A found CUDA's free figure on GB10 follows `MemFree`, and the ~11 GB of
page cache between the two is not memory an engine gets. The later switches
read 47.83–47.98 GB free rather than 49.74 (`abab/B1-switch.txt`,
`abab/B2-switch.txt`, `partE/00-end-state-remote.txt`) — the brain and the page
cache grew across the afternoon; the 37+ GB the three engines were holding
stayed returned.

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

### A.3 (the close item) `units-install` also rewrites the repo path

**The question.** The units in `deploy/` spell out one absolute path,
`/home/ryan/Repos/Hexapod`, on the lines systemd actually executes:
`brain.service`'s `WorkingDirectory=` and its two `wait-engine.sh` barriers,
`stt-nemo-speech`'s `check-models.sh` and `drop-pagecache.py` pre-starts,
`tts-qwen3-vc`'s speakers `mkdir`, its `drop-pagecache.py` and the two docker
`-v` mounts inside its `ExecStart`. That is this box's checkout. **`gx10-2`'s
is `/home/ryan/repos/Hexapod`, lower-case**, so the same repo's units cannot be
installed there as they stand — and task 17 already installed units on that box
from this repo.

**The decision: the file in git stays literal; `make units-install` substitutes
the repo's own path into the copy it installs.** One line in the target, after
the `cp`:

```make
UNIT_REPO_PATH ?= /home/ryan/Repos/Hexapod
INSTALLED_UNITS := $(patsubst deploy/%,$(UNIT_DIR)/%,$(wildcard deploy/*.service))

units-install:
	mkdir -p $(HOME)/.local/state/hexapod/log
	mkdir -p $(UNIT_DIR)
	cp -v deploy/*.service $(UNIT_DIR)/
	sed -i -E '/^(WorkingDirectory=|Exec[A-Za-z]*=|[[:space:]])/s|$(UNIT_REPO_PATH)|$(CURDIR)|g' $(INSTALLED_UNITS)
	systemctl --user daemon-reload
```

`$(CURDIR)` is the directory `make` was run from, i.e. the checkout being
installed. Four things about the shape of it:

* **Only the functional lines.** The `sed` address is `WorkingDirectory=`, any
  `Exec*=`, and continuation lines (a unit directive continues onto lines that
  begin with whitespace — that is how the docker `-v` mounts inside
  `tts-qwen3-vc`'s `ExecStart` are reached). `Documentation=` lines and the
  units' comments keep the committed path: they are prose about *this* repo,
  systemd never opens them, and rewriting them would make a diff of an
  installed unit against `deploy/` noisier than it needs to be.
* **Only the copy.** The `sed` runs on `$(INSTALLED_UNITS)`, which is exactly
  the five files just copied, not `$(UNIT_DIR)/*.service` — the unit directory
  may hold units this repo did not write, and this target has no business
  editing them.
* **On this box it is a no-op.** `$(CURDIR)` equals `$(UNIT_REPO_PATH)` here, so
  the installed bytes are what they have always been; `10-units-install.txt`
  from 09:48Z records `brain.service identical`, and that stays true.
* **`UNIT_REPO_PATH` is a variable so the tests can read it**, and one test
  asserts the units really do spell the repo that one way — if a unit ever named
  it differently the substitution would silently miss that line.

**Recorded in each unit's header**, since a reader of the file has to know
which of its absolute paths is a fact and which is a default. All five carry:

```
# THE ABSOLUTE PATHS IN THIS FILE ARE THIS BOX'S CHECKOUT (gx10-1's
# /home/ryan/Repos/Hexapod). systemd expands no `~`, resolves no relative path
# and offers no specifier for "where the repo is", so a unit has to spell one
# out. `make units-install` REWRITES THAT PREFIX to the repo it is run from
# ($(CURDIR)) on the WorkingDirectory and Exec* lines of the COPY it installs,
# so a checkout at another path -- gx10-2's is lower-case
# /home/ryan/repos/Hexapod -- gets a unit that points at itself. Edit the path
# here only to move gx10-1's checkout; never edit the installed copy. Task 19
# Part A close; pinned by tests/deploy/test_unit_barriers.py.
```

**The alternative, and why it loses.** A `%h`-relative path —
`%h/Repos/Hexapod/deploy/wait-engine.sh` — was the obvious other move: systemd
expands `%h` to the user's home in unit files, this box verified that in task 07
(`bench/07/logs/partA/40-enable-and-logging.md`), and it needs no install-time
step at all. It is rejected because **it fixes the wrong half of the path**. The
part that differs between the two boxes is not the home directory — both are
`/home/ryan` — it is everything after it: `Repos` against `repos`. `%h` would
leave a unit that is still wrong on `gx10-2`, still wrong for a checkout not
under `$HOME`, and now *also* unreadable as a literal path when someone is
debugging a failed start. It would also be a lie in the one place it looks most
convincing: `tts-qwen3-vc`'s docker mounts are inside a `sg docker -c "..."`
string, so a `%h` there is expanded by systemd before the shell ever sees it and
happens to work — which is exactly the kind of thing that stops working quietly.
The substitution is done once, at install, by the thing that already knows where
the repo is.

**Not run here.** `make units-install` copies live units, so it is the
operator's to run at the close of the task; the version installed on this box
at 09:48:47Z is the pre-close one, which differs from `deploy/` now only in the
header comment above (the path substitution is a no-op on this box, so the
executable lines are byte-identical either way).

**The test** (`tests/deploy/test_unit_barriers.py`, three added, 65 → **68**):
`units-install` is run **for real** from a temp checkout at a path that is not
the committed one — `<tmp>/repos/Hexapod`, lower-case, the shape `gx10-2` has —
into a temp `UNIT_DIR`, with a fake `systemctl` first on `$PATH` so the
`daemon-reload` touches nothing and with `HOME` under `tmp_path`. It then asserts
the installed `brain.service` carries `WorkingDirectory=<tmp repo>` and both
`ExecStartPre=<tmp repo>/deploy/wait-engine.sh` barriers, that **no**
`WorkingDirectory`/`Exec*`/continuation line in any of the five installed units
still names the committed checkout, that the source units are unchanged, and
that `~/.local/state/hexapod/log` was created for real rather than read off the
recipe. Two more pin the shape: the rewrite happens *after* the `cp` (before it,
the `cp` would undo it), and the committed units name the repo exactly the one
way `UNIT_REPO_PATH` says.

**One thing this does not fix, and it is the honest limit.** The units' paths to
things *outside* the repo are still this box's: `/home/ryan/venvs/vllm/bin/vllm`,
`/home/ryan/build/nemo-speech/...`, `/home/ryan/.local/bin/uv`,
`/home/ryan/.cache/huggingface`, and `EnvironmentFile=-/home/ryan/.config/hexapod/brain.env`.
Those are not the repo and `$(CURDIR)` says nothing about them; a second box
running these units still needs its own answer for each. This change closes the
one that is mechanical — the repo knows where the repo is.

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

Both directions have since been run for real, seven times across the task; the
records and what they say are in **Part A (verification)** below.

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

`uv run pytest tests/deploy` → **65 passed** (41 before this task, 24 added);
**68** after the three the A.3 close item adds below.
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

Run by hand on 2026-09-07, outside the nightly window (01:45–04:45 local) and
after task 18's re-run window closed. Each direction once here, and five more
times in Parts C and E — **seven switches in the task, all exit 0**.

**`make units-install`, 09:48:47Z** (`bench/19/partA/10-units-install.txt`).
Five units copied to `~/.config/systemd/user`, `daemon-reload`, nothing enabled
or started; the installed `brain.service` diffs identical to `deploy/`'s;
`~/.local/state/hexapod/log` present; all five units still active; and
`deploy/wait-engine.sh --print-url tts` / `stt` resolving to
`http://127.0.0.1:8013/health` and `http://127.0.0.1:18801/health` off the live
env file, which is what the barriers would then use. This is the run that put
the env-driven barriers on the box.

**`make speech-remote`, 10:32:54Z → exit 0 at 10:34:04Z, 70 s**
(`bench/19/partA/20-speech-remote.txt`). The three URL keys rewritten,
`BRAIN_TIER_A_URL` untouched; `stt-nemo-speech`, `tts-qwen3-vc`, `tier-b-vllm`
stopped in reverse chain order; the brain restarted and `/health` `ok` after
**4 probes**. The proof it prints: `tier-a http://127.0.0.1:8000/health` 200 in
0.85 ms, `tier-b http://10.0.0.46:8004/health` 200 in 13.2 ms,
`tts http://10.0.0.46:8013/health` 200 in 12.8 ms,
`stt http://10.0.0.46:18801/health` 200 in 14.9 ms. **The barriers followed the
env file**, which is A.1's whole point, and `brain.log` says which box the start
came up on:

```
wait-engine: tts healthy at http://10.0.0.46:8013/health (probe 1)
wait-engine: stt healthy at http://10.0.0.46:18801/health (probe 1)
```

Two robot sockets reopened, and the voice log line names the remote engine:
`voice: STT session 1 open on ws://10.0.0.46:18801/v1/realtime`. **Sixty of
those 70 s were one unit's stop**: `stt-nemo-speech` does not answer SIGTERM
and systemd escalates at `TimeoutStopSec=60` (B.2's journal, and Part E.2).

**`make speech-local`, 10:49:11Z → exit 0 at 10:51:27Z, 136 s**
(`bench/19/partA/21-speech-local.txt`). Tier A checked first, then the three
started **one at a time, each gated on its own `/health`** — the sequential
start this box requires: `tier-b` cleared at probe 96, `tts` at probe 36, `stt`
at probe 3, and the brain's own `/health` at probe 3. All four engines then 200
on loopback in under 1.1 ms each. The `~5 min` the runner's README budgets for
this direction was 2 min 16 s in practice; it is the direction that costs
anything, because `speech-remote` only stops things.

Nothing in either direction had to be done by hand, and no drop-in was needed:
the brain stayed up with the three units stopped, exactly as A.2 read off the
unit files.

## Part B (tooling)

> **Nothing in this section is a measurement (it was written at the 10:00Z
> sitting; B.1, B.2 and B.3 below are the runs).** This section is the
> instrument: the
> trace inside the brain, the driver that takes one, the summary that builds
> the cells table, and the fixed text. **No run was taken**: the trace was not
> run, the brain was not restarted, no unit was started or stopped, the switch
> was not run, and nothing was sent to `gx10-2`. The brief's B.2 (four cells,
> three runs each) and B.3 (the LAN hop's share) are **[pending — no run]** at
> the end of this section. What *was* exercised offline is recorded under
> `bench/19/partB/`. The headings below are the pieces of the instrument, not
> the brief's numbered steps. **The cells were taken later the same day** and
> are B.1 (local), B.2 (remote) and B.3 (the hop's share).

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

**Taken.** They are B.1 (the two local cells), B.2 (the two remote cells) and
B.3 (the LAN hop's share against 556.2 ms), below — four cells, three runs in
each of two driver modes, `BRAIN_TTS_TRACE=1` live for both sittings. The
instrument above is what took them.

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

The ten harness turns of `bench/15/partD/run_turns.sh`, **unchanged**, on each
arm, twice each, in ABAB order. Four slots, 2026-09-07, each about 15 minutes
plus the switch before it; the runner is
`bench/19/partC/abab/run_arm.sh <arm> <slot>` and everything one slot produced
is under `bench/19/partC/abab/runs/<slot>-<arm>/`. `README.md` beside it has the
sequence as it was run and the one thing worth knowing about the output
directory (task 15's script hard-codes its own, so the runner symlinks it aside
and restores it through a trap; `99-after.txt` records the restore).

| slot | arm | switch | the ten turns | HEAD at the run |
|---|---|---|---|---|
| `A1-local` | local | `make speech-local` 10:49:11Z → 10:51:27Z (`bench/19/partA/21-speech-local.txt`) | 10:54:16Z .. 11:00:00Z | `6635575c11a3` |
| `B1-remote` | remote | `make speech-remote` 11:58:34Z → 11:59:40Z (`abab/B1-switch.txt`) | 12:00:00Z .. 12:03:22Z | `a1ca843ff9b6` |
| `A2-local` | local | `make speech-local` 12:42:08Z → 12:44:35Z (`abab/A2-switch.txt`) | 12:44:53Z .. 12:52:50Z | `56da367a7c57` |
| `B2-remote` | remote | `make speech-remote` 13:27:02Z → 13:28:07Z (`abab/B2-switch.txt`) | 13:28:27Z .. 13:36:03Z | `3a708daffb2b` |

Each slot's preflight reads the three URL keys out of
`~/.config/hexapod/brain.env` one key at a time and refuses to run if they do
not name the arm asked for (`runs/<slot>/00-preflight.txt`); the runner never
switches an arm and never touches a unit. Ten turns joined to the Pi's
playback in all four slots, 10 of 10. The inputs are `bench/10/inputs.tsv`,
identical across the four; **the replies are the model's**, so their length is
not fixed and the chunk counts differ by a factor of four between slots — which
is why the underrun column is a rate per 100 chunks and `behind` is a share of
the reply's own wall.

### C.1 The four arms, in run order

Every number is read out of that arm's own artefacts: `arm-summary.md`
(`bench/12/partE/arm_summary.py`), `arm-extras.md` (`bench/14/partD/arm_extras.py`)
and `extras.md` / `extras.json` (`bench/19/partC/abab/extras.py`). p50 is
nearest rank over the arm's own ten turns. The tool's own rendering of this
table, with the drift and the pooled medians, is
`bench/19/partC/abab/abab.md`.

| span (p50 over the arm's turns) | `A1-local` | `B1-remote` | `A2-local` | `B2-remote` |
|---|---|---|---|---|
| eos → final s | 0.393 | 0.402 | 0.392 | 0.397 |
| TTFT (send → first delta) s | 0.373 | 0.364 | 1.028 | 0.956 |
| **eos → first audio s** | 2.959 | **1.994** | 4.031 | **2.456** |
| first clause → first audio s | 0.927 | 0.603 | 0.926 | 0.595 |
| total (eos → `audio.end`) s | 18.77 | 9.94 | 31.04 | 26.78 |
| **underruns per 100 chunks** (whole arm) | 0.39 | **0.25** | 0.27 | **0.02** |
| underruns / chunks, totals | 24 / 6,166 | 11 / 4,356 | 34 / 12,768 | 4 / 18,305 |
| `behind` as % of the reply's wall | 65.7 | 57.7 | 73.2 | 67.3 |
| prompt tokens | 20,811 | 22,355 | 23,954 | 23,940 |
| cached tokens | 20,384 | 21,952 | 23,520 | 23,520 |
| hold s | 0.810 | 0.505 | 0.806 | 0.496 |
| **Tier A decode tok/s** (ledger, per turn) | 6.53 | 11.50 | 6.02 | 11.06 |
| **GPU power W p50** (1 Hz, this box, whole arm) | 34.50 | 11.19 | 35.03 | 11.84 |
| **GPU power W p90** (same) | 44.41 | 43.17 | 42.86 | 36.38 |
| GPU power W max / samples | 79.19 / 357 | 82.71 / 214 | 80.97 / 490 | 82.80 / 468 |
| **STT first partial s** (harness) | 0.847 | 0.777 | 0.846 | 0.777 |
| **STT final s** (harness, eos → final) | 0.095 | 0.104 | 0.094 | 0.053 |
| STT commit → final ms (gateway) | 41.2 | 49.7 | 40.5 | 45.2 |
| Tier B `/metrics` round trip s p50 | 0.0050 | 0.0288 | 0.0049 | 0.0280 |

Decode tok/s is `completion_tokens / ((total_ms − ttft_ms)/1000)` summed over
the turn's Tier A `consumer: turn` calls; it is **not** `arm_summary.py`'s
`tok/s`, which is tokens over the whole turn wall. `B2-remote`'s is over **9**
turns, not 10: one turn's only token-reporting burst was the aborted
first-clause burst, which reports none by construction (`runs/B2-remote/extras.md`).
GPU power is `bench/05/gpu_sample.sh` at 1 Hz over the whole slot, wider than
the `gpu.csv` `run_turns.sh` starts for itself; `clocks_throttle_reasons.active`
was `0x0000000000000000` in **all 1,529 samples across the four arms**, so the
power column is the same measurement in every one.

**The STT columns: which exist, and which do not.** `extras.md` in each arm
says it and the tables carry it:

* **There is no per-request STT row anywhere.** `brain/src/brain/gateway_voice/stt.py`
  writes nothing to the ledger, so both STT columns come from somewhere else.
* **`STT first partial s` is the harness's**, not the gateway's:
  `partials[0].wall − feed_start_wall` out of `feed.jsonl`
  (`bench/10/mic_feed.py`, which holds both ends of the socket) — first
  microphone frame out to first partial back, harness → brain → STT engine →
  back, and **on the remote arm that round trip crosses the Wi-Fi hop**.
* **`STT final s` is the harness's too** (`final_wall − eos_wall`), and it goes
  **negative** on the turns whose final landed before the harness finished
  sending: 1 turn in `A1`, 2 in `B1`, 2 in `A2`, 1 in `B2`, each named in that
  arm's `extras.md`. Those are the turns whose `turn_marks` row is not anchored
  on `speech_end`; read the gateway column for them.
* **The gateway cannot produce an audio → first-partial latency at all.** Its
  `chain.eos_to_first_partial_ms` is *negative* — partials arrive while the
  speaker is still talking — and nothing records when the audio behind a partial
  was sent. `extras.md` prints it sign-flipped as `eos − first partial`
  (2.3–2.5 s p50, all four arms) and labels it not a latency.
* **`commit → final` is the one clean engine number**: `eos_to_final_ms −
  eos_to_commit_ms`, the STT engine's own round trip after the endpointer
  decided, and on the remote arm it is **the leg that crosses the LAN and
  nothing else**. It exists for 9 of 10 turns per arm (the tenth is not anchored
  on `speech_end`). `eos → commit` is the endpointer's own hold and is
  **351.9–352.0 ms in all 36 rows**, so it is not the engine.

### C.2 Part B's four cells, beneath the same table

The same two arms, measured the other way in Part B: a fixed 278-character text
(18.720 s of PCM, byte-identical in all twelve `--via tts` runs), three runs per
cell, with and without a second Tier A decode running. `--via tts` holds the
text constant and has the driver on the far end; `--via run` gives up the fixed
text to put the Pi there. Full tables in B.1 and B.2; the four cells in one
view:

| cell | mode | first chunk (engine → brain) ms p50 | RTF audio s / wall s | Pi `behind` % of wall | Pi `max_gap` ms | underruns per run |
|---|---|---|---|---|---|---|
| `local-idle` | `--via tts` | 570.3 | 1.285 | — | — | — |
| `local-idle` | `--via run` | 871.4 | 0.911 | 74.6 | 3,554 | 2 |
| `local-busy` | `--via tts` | **3,953.4** | **0.441** | — | — | — |
| `local-busy` | `--via run` | 3,571.3 | 0.755 | 75.5 | 3,578 | 2–6 |
| `remote-idle` | `--via tts` | 575.7 | 1.268 | — | — | — |
| `remote-idle` | `--via run` | 582.6 | 1.268 | 66.5 | 571 | 0–1 |
| `remote-busy` | `--via tts` | **576.3** | **1.180** | — | — | — |
| `remote-busy` | `--via run` | 575.2 | 1.274 | 66.5 | 566 | 1 |

The two views agree and they are not the same measurement. Part B holds the
text constant and isolates one variable — a concurrent decode costs the local
arm ×6.9 on the first chunk (570 → 3,953 ms) and takes production from 1.285 to
0.441 audio seconds per wall second, and costs the remote arm **0.6 ms**
(575.7 → 576.3), inside the run spread. Part C runs the real turn loop, where
Tier A is *always* the concurrent decode because it is producing the very reply
being spoken, and the same effect lands as **first clause → first audio 0.927 s
local against 0.600 s remote** and **`behind` 68.1 % against 64.9 %** (C.3). The
Part B `--via run` cells and the Part C arms bracket the same thing: the local
arm's speech path is behind real time whenever Tier A is working, and the remote
arm's is not.

### C.3 Drift: the same arm, an hour and one switch apart

A1 against A2, B1 against B2: the same ten inputs on the same arm with a switch,
a cold start and about an hour in between. Whatever moves here is the error bar
on the local-vs-remote comparison.

| span | A1 → A2 (local) | Δ | B1 → B2 (remote) | Δ |
|---|---|---|---|---|
| eos → final s | 0.393 → 0.392 | −0.3 % | 0.402 → 0.397 | −1.2 % |
| TTFT s | 0.373 → 1.028 | **+175.6 %** | 0.364 → 0.956 | **+162.6 %** |
| eos → first audio s | 2.959 → 4.031 | +36.2 % | 1.994 → 2.456 | +23.2 % |
| first clause → first audio s | 0.927 → 0.926 | −0.1 % | 0.603 → 0.595 | −1.3 % |
| total s | 18.77 → 31.04 | +65.4 % | 9.94 → 26.78 | +169.4 % |
| `behind` % of wall | 65.7 → 73.2 | +11.4 % | 57.7 → 67.3 | +16.6 % |
| prompt / cached tokens | 20,811 → 23,954 | +15.1 % | 22,355 → 23,940 | +7.1 % |
| hold s | 0.810 → 0.806 | −0.5 % | 0.505 → 0.496 | −1.8 % |
| Tier A decode tok/s | 6.53 → 6.02 | −7.8 % | 11.50 → 11.06 | −3.9 % |
| STT first partial s | 0.847 → 0.846 | −0.1 % | 0.777 → 0.777 | 0.0 % |
| STT final s | 0.095 → 0.094 | −0.6 % | 0.104 → 0.053 | −48.6 % |
| underruns per 100 chunks | 0.39 → 0.27 | −30.8 % | 0.25 → 0.02 | −92.0 % |
| GPU power W p50 | 34.50 → 35.03 | +1.5 % | 11.19 → 11.84 | +5.8 % |

**The one big drift moves the same way on both arms, and it is not the arm.**
TTFT roughly triples in the second pass on the local arm (+0.655 s) and on the
remote arm (+0.592 s) alike — Tier A is on this box in both, so an arm effect
could not do that. Two things in the record account for it. The session grew:
prompt tokens rose 3,143 and 1,585 and cached tokens 3,136 and 1,568, i.e. the
same conversation carrying more history by the afternoon. And every one of the arms'
TTFT outliers overlaps another Tier A call in the ledger, on both arms:

| turn | eos | TTFT | the Tier A call it overlaps (`runs/<slot>/yield-rows.md`) |
|---|---|---|---|
| `A1` 5 `ra2da3f9904fc` | 10:55:54.757Z | 20.504 s | a **19.9 s** `turn` call ending 10:56:15.070Z, tagged to no run |
| `A2` 10 `r146b140dc972` | 12:52:08.604Z | 19.167 s | **12.5 s** and **22.4 s** `history_summary` calls ending 12:52:09.039Z and 12:52:36.436Z, the second tagged to this run |
| `B2` 6 `r7c2f4624c8ec` | 13:31:50.725Z | 15.629 s | a **14.5 s** `turn` call ending 13:32:05.643Z, tagged to no run |
| `B2` 10 `r771554c05b1f` | 13:35:13.572Z | 14.155 s | a **15.96 s** `history_summary` ending 13:35:34.949Z, tagged to this run |

Those are Tier A on the local GPU in every case, not the link — two of them
untagged calls of the same length as the TTFT they sit under, two of them the
history summariser — and the first-clause → first-audio column, which is the
speech path alone, does not move at all (−0.1 % and −1.3 %). The remote arm
gets these too, which is the point: moving the speech engines off this box does
nothing about Tier A queueing behind its own background work.

**The cold-start note (recorded, not re-run).** Both local slots began within
three minutes of their three engines being cold-started by `make speech-local`:
`A1` 2 min 49 s after (`speech-local` finished 10:51:27Z, turns from 10:54:16Z)
and `A2` 18 s after (12:44:35Z → 12:44:53Z). Both remote slots began about a
minute after `make speech-remote`, which starts nothing — `gx10-2`'s three
engines had been resident on that box since task 17. So the A1/A2 pair is not a
warm-versus-cold comparison, but it is not a matched one either: `A2`'s engines
had 18 s of life behind them against `A1`'s 169 s. The planning session's ask
was to **record that and not re-run the slot**, so it is recorded here. The two
columns the decision turns on both moved in `A2`'s favour anyway (underruns
0.39 → 0.27) or against it (first audio 2.959 → 4.031 s), and the remote arm
beats both passes of the local one on both.

### C.4 The arm medians: the two passes of each arm pooled

| span | local (A1+A2) | remote (B1+B2) | remote − local | % of local |
|---|---|---|---|---|
| eos → final s | 0.393 | 0.401 | +0.008 | +2.0 |
| TTFT s | 0.403 | 0.866 | +0.463 | +114.9 |
| **eos → first audio s** | 3.256 | **2.210** | −1.046 | **−32.1** |
| first clause → first audio s | 0.927 | 0.600 | −0.327 | −35.3 |
| total s | 26.81 | 14.10 | −12.71 | −47.4 |
| `behind` % of wall | 68.1 | 64.9 | −3.2 | −4.7 |
| prompt / cached tokens | 22,383 / 21,952 | 23,940 / 23,520 | +1,557 / +1,568 | +7.0 |
| hold s | 0.810 | 0.500 | −0.310 | −38.3 |
| **Tier A decode tok/s** | 6.10 | 11.32 | +5.22 | **+85.6** |
| STT first partial s | 0.847 | 0.777 | −0.070 | −8.3 |
| STT final s | 0.095 | 0.104 | +0.009 | +9.7 |
| STT commit → final ms | 40.7 | 49.3 | +8.5 | +20.9 |
| **underruns per 100 chunks** (pooled as sums) | 0.31 | 0.07 | −0.24 | **−78.4** |
| GPU power W p50 (mean of the two arms) | 34.77 | 11.52 | −23.25 | −66.9 |
| Tier B `/metrics` round trip s p50 | 0.0049 | 0.0284 | +0.0235 | +476.4 |

Positive is slower or larger on the remote arm. `n` is 20 turns a side except
`eos → final`/TTFT (18: the two turns per arm not anchored on `speech_end`) and
decode tok/s (19 remote, above).

Three readings this table supports and the others do not:

* **Tier A gets its GPU back.** Decode 6.10 → 11.32 tok/s, **+86 %**, on the
  same model, the same fraction and the same box — the only change is that the
  TTS and STT engines are no longer on it. That is the second GPU's first
  purchase and it is bought for Tier A, not for the speech path.
* **The speech path stops queueing behind it.** First clause → first audio
  0.927 → 0.600 s and hold 0.810 → 0.500 s: the gateway's first-clause hold
  releases on `audio_sent`, so the hold column *is* the engine's first-chunk
  latency seen from the turn loop, and it falls by exactly what Part B measured
  standing still (a 570 ms engine that is not sharing a GPU).
* **The upstream leg costs what the hop costs, and no more.** STT first partial
  is 70 ms *better* on the remote arm (0.847 → 0.777 s) because the engine is
  not contending; `commit → final`, the leg that is purely the engine plus the
  LAN, is 8.5 ms *worse* (40.7 → 49.3 ms). Those are the two halves of the same
  trade and the net is in the first-audio row.

### C.5 `gx10-2`'s own numbers for the remote windows

Asked for before each remote slot and logged on that box by its own worker;
pushed to `origin/main` and read here read-only with `git show`. **These are
`gx10-2`'s numbers, measured on `gx10-2`, and no number above comes from that
box.**

| window | path (on `origin/main`) | covers |
|---|---|---|
| window 1 | `bench/17/task19-windows/2026-09-07T1020Z/SUMMARY.md` | 10:15:00Z .. 11:55:00Z — Part B's `remote-idle` / `remote-busy` cells (10:35–10:43Z) |
| window 2 | `bench/17/task19-windows/2026-09-07T1200Z/SUMMARY.md` (+ `extension-1320Z/`, `extension-1340Z/`, folded into the `merged-*` files) | 11:55:00Z .. 13:55:00Z — **`B1-remote` (12:00–12:03Z) and `B2-remote` (13:28–13:36Z)** |

**`gx10-2`, window 2, its GPU at 1 Hz, 6,841 samples:** `util.gpu` mean 6.9 %,
peak 96 %; **power mean 11.9 W, peak 28.1 W**; temp peak 54 °C; `MemFree` min
40.63 GiB, mean 41.29 GiB, max 41.87 GiB. Window 1: mean 4.6 % / peak 96 %,
**power mean 11.6 W, peak 28.2 W**, temp peak 54 °C, `MemFree` min 41.01 GiB.
Set beside this box's own p50 of 11.19 W and 11.84 W on the same two slots
(C.1): **the whole two-box speech path, both GPUs, idles at about 11–12 W and
peaks under 30 W on the box doing the speech** — the work moved, it did not
grow.

**`gx10-2`'s engine lines for window 2**, its worker's counts: `tier-b-vllm`
3,822 log lines, 3,780 naming `gx10-1` (10.0.0.44); `tts-qwen3-vc` 145 lines,
144 naming `gx10-1`; `stt-nemo-speech` **0 lines**. That last zero is a property
of the engine's logging, not of the traffic, and that box's worker proved it
with a socket sampler rather than leaving it ambiguous: 1 Hz samples of
established TCP connections show **STT holding `10.0.0.44` for 4,913 samples**,
the busiest of the three, against 277 for Tier B
(`bench/17/task19-windows/2026-09-07T1200Z/SOCKETS.md`, and the merged files).
Judged by its log alone the STT engine looks idle; judged by the socket it
carried this box's microphone stream for the whole window. The four `10.0.0.46`
socket rows in that file are that box's own health polls and one deliberate
verification session it documents in `NOTE-verification-traffic.md`.

One thing that box recorded and this one should carry: NeMo-Speech.cpp logs, at
start, *"HTTP is listening beyond loopback; configure --api-key and TLS before
exposing it to an untrusted network"*
(`…/2026-09-07T1020Z/SUMMARY.md`). The engines on `10.0.0.46` are
unauthenticated on the LAN. See Part E's standing risks.

### C.6 The reverse-direction transfer, and task 17 A.2 closes

`bash bench/19/partC/pull_from_gx10_2.sh`, 2026-09-07 12:45:43Z, after that
box's worker served the file the script had asked for:
**three sequential pulls of 10,485,760 bytes from `http://10.0.0.46:8099/xfer-10mb.bin`,
HTTP 200 each, 0.213 / 0.192 / 0.218 s — mean 0.208 s per pull, 404.24 Mbit/s,
0 failures** (`bench/19/partC/02-reverse-transfer.txt`; the earlier
`01-reverse-transfer.txt` is the same script exiting 2 at 10:43:39Z when nothing
was being served, kept as the record of why the window was asked for). GET only,
read-only, body to `/dev/null`, its own connection each time; nothing on
`gx10-2` was touched.

**This closes task 17 A.2**, which measured the forward direction from that box
and could not measure this one. Against the forward numbers — 33.42 Mbit/s over
207 serialised GETs and 175.95 Mbit/s over 8 parallel streams — the reverse
direction on **one** stream is 404 Mbit/s, i.e. the 33 Mbit/s figure was
per-request overhead (11.95 ms a request), not the link. The link carries
10 MiB in 0.2 s. The same run's ICMP context from this box, ten packets:
min 4.398 / avg 47.282 / **max 191.389** ms — the Wi-Fi tail task 17 measured
from the other side, still there, in the same sample as the 404 Mbit/s.
Bandwidth was never the constraint (24 kHz PCM is 0.4 Mbps); the tail is, and
Part E prices it.

## Part D: Ryan's turns

**Not done.** Ryan was not at the robot during any of the four slots (the four
`runs/<slot>/measure.md` files record ten driven turns each and no spoken one:
"10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket").
The brief marks this part not blocking, and it does not block: Part C's ten
harness turns per arm carry the same table, and Part E's decision rests on the
two columns C.1 measures. It stays open as the brief's own "Ryan's parts, none
blocking" item — ten spoken turns on the remote arm when convenient, the table
of task 15's `20-d3-ryan-turns.md`, and his one-line verdict on the cut-outs.
The arm he would speak on is the one the box is on now, so nothing has to be
switched to take it.

## Part E: end state and the answer

### E.1 The rule, applied

The brief: *"End on the local arm unless the remote arm is better on both
underruns and first audio in Part C, in which case end on the remote arm and
say so."* Both, on both passes:

| the rule's two columns | `A1-local` | `A2-local` | `B1-remote` | `B2-remote` | verdict |
|---|---|---|---|---|---|
| underruns per 100 chunks | 0.39 | 0.27 | **0.25** | **0.02** | remote better than either local pass |
| eos → first audio s (p50) | 2.959 | 4.031 | **1.994** | **2.456** | remote better than either local pass |

Pooled, that is 0.31 → 0.07 underruns per 100 chunks (−78 %) and 3.256 →
2.210 s to first audio (−32 %). No ambiguity and no tie-break needed: **the box
ends on the remote arm.**

`make speech-remote`, 2026-09-07, exit 0 at **14:14:00Z**
(`bench/19/partE/00-end-state-remote.txt`; the deciding table is restated in
`bench/19/partE/10-the-rule.md`). The state it left, read back from the box:

| | |
|---|---|
| `brain.service` | active, `MainPID` **3288998**, `ActiveEnterTimestamp` Mon 2026-09-07 **14:13:58 UTC**, `NRestarts=0` |
| Tier A | `tier-a-vllm` active on this box, `http://127.0.0.1:8000` — untouched all task |
| Tier B / TTS / STT | **`gx10-2`, 10.0.0.46**: `http://10.0.0.46:8004`, `http://10.0.0.46:8013`, `ws://10.0.0.46:18801/v1/realtime` |
| the three local engine units | `tier-b-vllm` inactive/dead, `tts-qwen3-vc` inactive/dead, `stt-nemo-speech` **failed (Result: timeout)** — see E.2 |
| the robot | 2 sockets on the head link, open |
| this box's memory | `MemFree` **47.83 GB** (47,830,260 kB) at the switch, 47.87 GB after; `free -g` says 45 free and 57 available (that command's GiB) |
| the flip back | `make speech-local` — one command; measured at 2 min 16 s and 2 min 27 s (three cold engine starts, each gated on the previous one's `/health`; the runner's README budgets five minutes) |

`MemFree` is the figure to read on GB10: task 07 Part A found CUDA's free
figure follows it and not `MemAvailable`. Three engines off this box returns
**37.4 GB** of it (10.47 GB on the local arm at 10:32:54Z → 47.83 GB now).

### E.2 What this end state depends on, and the standing risks

Ending here is a decision to depend on a second box for the robot's voice, and
the dependence is worth stating plainly rather than discovering it.

* **`gx10-2` is now in the robot's speech path.** Its worker owns that box and
  may load it; anything it runs there lands on the robot's TTS and STT. That
  worker has been told the box is in the speech path and **loads nothing
  without the planning session's word**. Nothing in this task was started,
  stopped or configured on that box from here.
* **A Wi-Fi drop on either box now costs speech.** Both ends are on Wi-Fi
  (`gx10-1`'s wired port is the robot's head link, `gx10-2`'s has no carrier
  since the 23:30 boot on 2026-09-06). On the local arm a link drop cost the
  brain nothing; on this one it takes the STT socket and the TTS engine with it.
  **What the brain does when a remote STT/TTS connection drops is not measured
  anywhere** — no arm in this task lost the link — and it is what task 21's
  Part B will see if it happens.
* **The three engines on `10.0.0.46` are unauthenticated on the LAN.** The STT
  engine says so itself at start ("configure `--api-key` and TLS before exposing
  it to an untrusted network", C.5). The LAN is Ryan's home network and this is
  an experiment; a following brief on `gx10-2` addresses it, and it is not this
  box's to fix.
* **`stt-nemo-speech` on this box is left `failed (Result: timeout)`, and that
  is the engine's doing, not the switch's.** The unit has no `ExecStop`, and the
  defaults are `KillMode=control-group`, `KillSignal=SIGTERM`,
  `TimeoutStopSec=60`. `nemo-speech` did not exit on SIGTERM inside the 60 s, so
  systemd escalated to SIGKILL (`code=killed, status=9/KILL`), and a stop that
  ends in the escalation is `Result=timeout`, which leaves the unit `failed`
  rather than `inactive` (journal in B.2). It is **not** task 10's brain case,
  where the process exited *on* SIGTERM with 143 and the fix was
  `SuccessExitStatus=143`; here the signal was never answered, so that would
  paper over a 60 s stop. **Task 21 adds the `ExecStop`** (asking the server to
  shut down) — recorded here, not fixed here, because the honest fix is a unit
  change and this task's job was the measurement. Practical consequence: every
  `make speech-remote` costs 60 s of stop, and `systemctl --user is-active`
  reports `failed` for a unit that is deliberately down.
* Not a risk, but part of the state: the brain is **not** coupled to those three
  units (`After=` only, no `Requires=`/`BindsTo=`/`PartOf=`/`Requisite=`, A.2 and
  its test), so it stays up with them stopped and a later `restart brain` does
  not start them again. The barriers follow `brain.env` to `10.0.0.46` (A.1), so
  a restart on this arm clears in one probe each
  (`bench/19/partA/20-speech-remote.txt`).

### E.3 The answer: the second GPU, the Wi-Fi tail, and the next measurement

**What the second GPU buys on this path.** It buys Tier A its own GPU and the
speech path a real-time engine at the same time: Tier A's decode rate goes
6.10 → 11.32 tok/s, **+86 %** (C.4, decode tok/s row), while first audio falls
3.256 → 2.210 s and underruns 0.31 → 0.07 per 100 chunks (C.4, and the E.1
table). Part B says the same thing with the text held constant and one variable
moved: a single concurrent decode costs the local arm's first chunk ×6.9
(570 → 3,953 ms) and its production 1.285 → 0.441 audio seconds per wall second,
and costs the remote arm 0.6 ms and 1.268 → 1.180 (C.2, the `--via tts` rows) —
so the gain is not "a faster engine", it is the removal of contention, and the
number it removes is 3.4 s of first audio. The one thing it does **not** buy is
the endpointer or the transcript: `eos → final` is 0.393 s local and 0.401 s
remote, +2 % (C.4), because that is the endpointer's 352 ms hold plus an engine
round trip either way.

**What the Wi-Fi tail costs.** The hop itself is about **20 ms** of first audio:
B.3 measured brain-seen first chunk 575.7 ms against `gx10-2`'s standalone
556.2 ms, p50 19.5 ms idle and 20.1 ms busy, and Part C's own free reading
agrees — the Tier B `/metrics` round trip is 0.0049 s local against 0.0284 s
remote, **+23.5 ms** (C.1, last row), and the STT engine's `commit → final` leg
is 40.7 ms local against 49.3 ms remote, **+8.5 ms** (C.4). Task 17 A.2's tail
is real and still there: the ping taken in the same run as the reverse transfer
was min 4.4 / avg 47.3 / **max 191 ms** (C.6), and the worst `/metrics` round trip
recorded in either remote slot was 58.8 ms and 63.1 ms
(`runs/B1-remote/extras.md`, `runs/B2-remote/extras.md`, the max over both
polls; Tier A's is loopback at 5.6 ms p50, so those are the remote one) —
task 17's p95 of 75 ms showing up where it was predicted. **Did any turn show it? No
turn's audio did.** The two biggest first-audio numbers in the two remote slots
are Tier A stalls on *this* box, not the link — `B2` turn 6 at 17.935 s and turn
10 at 16.588 s both sit under a TTFT of 15.6 s and 14.2 s with a first-clause →
first-audio of 0.619 s and 0.596 s, i.e. entirely upstream of TTS, and turn 10
lands on a 15.96 s Tier A `history_summary` in `runs/B2-remote/yield-rows.md`
(C.3). The one place the tail is visible in an audio number at all is Part B.3's
`remote-idle` run 1, a 97.6 ms hop on the first request to an engine idle five
minutes: **one run in twelve, and not a floor**. Against the 3,383 ms of
contention the hop removes, 20 ms is 0.6 % of the number it buys.

**What the measurement would be on the wired or 200G path.** Only the ~20 ms
line moves, and the rows say by how much. On the wired path the hop's p50 should
fall from 19.5 ms toward the sub-millisecond range and, more importantly, the
tail should stop existing: the prediction is `commit → final` back to the local
arm's 40.7 ms (C.4) and the Tier B `/metrics` round trip back toward 0.005 s
(C.1), with first audio moving from 2.210 s to about **2.19 s** — a 20 ms
improvement on a 1,046 ms gain, which is why the two-box case does not wait for
the cable. What the wired path really buys is variance, not median: it removes
the 191 ms ping max and the 63 ms `/metrics` worst case, i.e. the thing that
would eventually be heard as a single late clause rather than as a slower
average. 200G buys nothing this path can spend — the whole stream is 0.4 Mbps of
PCM and the reverse transfer already reads 404 Mbit/s on one Wi-Fi stream (C.6)
— it is for the model-parallel case, not for speech. **The measurement to
re-run when either exists is Part C exactly as it is**, four slots ABAB, and the
two rows to compare are `commit → final` and `eos → first audio`; the brief
already says so, and `run_arm.sh` takes the same four commands.

## The cable (2026-09-07)

Ryan plugged the 0.5 m 200G QSFP56 passive DAC between the two GX10s at
**2026-09-07T23:20 UTC**, after everything above was measured. This section is
the probe of `gx10-1`'s side and the netplan file written for it. **Nothing was
configured, no service restarted, no sudo used, and nothing was sent to
`gx10-2`.** Raw: `bench/19/pair/00-connectx7-probe-gx10-1.txt`, collected
2026-09-07T23:24Z. It changes none of the numbers above, which were all taken on
the Wi-Fi path before the cable existed.

### What the probe found

**The link is up at 200 Gb/s, and both virtual NICs came up.** The kernel's
account, timestamped:

```
2026-09-07T23:20:08+00:00 gx10-1 kernel: mlx5_core 0000:01:00.0: Port module event: module 0, Cable plugged
2026-09-07T23:20:08+00:00 gx10-1 kernel: mlx5_core 0002:01:00.0: Port module event: module 0, Cable plugged
2026-09-07T23:20:15+00:00 gx10-1 kernel: mlx5_core 0002:01:00.0 enP2p1s0f0np0: Link up
2026-09-07T23:20:15+00:00 gx10-1 kernel: mlx5_core 0000:01:00.0 enp1s0f0np0: Link up
2026-09-07T23:20:15+00:00 gx10-1 kernel: mlx5_core 0002:01:00.0 roceP2p1s0f0: Port: 1 Link ACTIVE
2026-09-07T23:20:15+00:00 gx10-1 kernel: mlx5_core 0000:01:00.0 rocep1s0f0: Port: 1 Link ACTIVE
```

`journalctl -b` answered without sudo — this user is in group `adm`. The brief's
fallback `dmesg -T` was **refused**, verbatim:

```
dmesg: read kernel buffer failed: Operation not permitted
```

(`/proc/sys/kernel/dmesg_restrict` is `1`.) The journal is the record used.

| iface | PCI | ethtool speed | port | link detected | carrier | operstate | mtu | RDMA device |
|---|---|---|---|---|---|---|---|---|
| `enp1s0f0np0` | `0000:01:00.0` | **200000Mb/s**, 4 lanes, Full | Direct Attach Copper | **yes** | 1 | up | 1500 | `rocep1s0f0` ACTIVE |
| `enP2p1s0f0np0` | `0002:01:00.0` | **200000Mb/s**, 4 lanes, Full | Direct Attach Copper | **yes** | 1 | up | 1500 | `roceP2p1s0f0` ACTIVE |
| `enp1s0f1np1` | `0000:01:00.1` | Unknown! | Other | no (No cable) | 0 | down | 1500 | `rocep1s0f1` DOWN |
| `enP2p1s0f1np1` | `0002:01:00.1` | Unknown! | Other | no (No cable) | 0 | down | 1500 | `roceP2p1s0f1` DOWN |

**Both virtual NICs appear, exactly as the launch plan's section 6 said they
would.** `enp1s0f0np0` and `enP2p1s0f0np0` are the one physical QSFP cage
presenting as two NICs on two PCIe domains, `32.0 GT/s PCIe x4` each. The two
`…f1np1` functions are the second, **empty** cage — "No cable" there is not a
fault, and they are deliberately left out of the netplan file. `maxmtu` is 9978
on all four, so MTU 9000 fits.

**The before/after, against the two pre-cable baselines.** `lspci -nn -d 15b3:`
returned nothing on `gx10-1` on 2026-09-04 (`bench/01/sysinfo-net.txt`) and on
`gx10-2` on 2026-09-06 (results 17 Part D.1). It now returns four functions.
`/sys/class/infiniband` was empty and now holds four `roce*` devices. And the
two root ports have flipped:

```
$ cat /sys/bus/pci/devices/<root>/power/runtime_status
0000:00:00.0 runtime_status=active control=auto
0002:00:00.0 runtime_status=active control=auto
```

Both read `suspended` in both earlier probes. Runtime PM resumed them when the
module was seated; nothing on this box was asked to do it. The parents were
found with `readlink /sys/bus/pci/devices/<bdf>` — `0000:01:00.{0,1}` hang off
`0000:00:00.0`, `0002:01:00.{0,1}` off `0002:00:00.0`.

**The insufficient-power line is still there, and it is not a fault.** It fired
again for all four functions at 23:20:08, *after* "Cable plugged" and *seven
seconds before* "Link up" at 200 Gb/s, still word for word what task 01 and
task 17 Part D.1 recorded:

```
2026-09-07T23:20:08+00:00 gx10-1 kernel: mlx5_core 0000:01:00.0: mlx5_pcie_event:326:(pid 3757727): Detected insufficient power on the PCIe slot (27W).
```

A companion line appeared this time that neither earlier probe had:

```
2026-09-07T23:20:08+00:00 gx10-1 kernel: mlx5_core 0002:01:00.0: mlx5_pcie_event:322:(pid 3757782): PCIe slot power capability was not advertised.
```

Read together: the GB10's root complex does not advertise a slot power budget,
so the firmware falls back to assuming 27 W and warns. It did not stop the link.
Recorded here so nobody later reads it as a new fault brought on by the cable.

**Refusals, verbatim.** `lspci -vv` ran unprivileged but elides the extended
capability blocks — `Capabilities: <access denied>` on every function, so the
negotiated PCIe link speed and width are not readable that way; the kernel's own
`126.028 Gb/s available PCIe bandwidth (32.0 GT/s PCIe x4 link)` line is used
instead. `ethtool -m <if>` was **refused on all four** with
`netlink error: Operation not permitted`, so the DAC's vendor, part number and
length are not recorded — what is known without root is `Port: Direct Attach
Copper` on both live interfaces. The same `netlink error: Operation not
permitted` also appears interleaved mid-output inside plain `ethtool <if>`, after
which the settings lines still returned. `cat /etc/netplan/*` and
`netplan get renderer` were refused with `Permission denied` (the files are mode
600 root). None of these was retried with sudo.

**NetworkManager's state, which decides the renderer.** `nmcli dev status`:

```
enP2p1s0f0np0   ethernet  disconnected            --
enp1s0f0np0     ethernet  disconnected            --
enP2p1s0f1np1   ethernet  unavailable             --
enp1s0f1np1     ethernet  unavailable             --
```

NM is managing both live fabric ports with no profile and no address, and
`systemctl is-active systemd-networkd NetworkManager` returns `active` for both.
The plan requires netplan rather than `nmcli` because NM profiles on DGX OS live
in `/run` and evaporate on reboot; **the plan's renderer for these two ports is
`networkd`**, which is also what `gx10-2` used, because netplan marks a
networkd-rendered device unmanaged by NM and the two daemons therefore cannot
contend for the port. The box's Wi-Fi and wired profiles stay
NetworkManager-rendered (`90-NM-*.yaml`) and are untouched.

### The file

The convention was fixed by `gx10-2`'s `bench/17/pair/netplan-gx10-2.yaml`: two
`/30`s, `192.168.200.0/30` and `192.168.201.0/30`, MTU 9000, `renderer:
networkd`, `optional: true`, DHCP and RA off, no gateway key, no nameservers.
`gx10-2` takes `.2` on each and is already up at 200 Gb/s on both of its virtual
NICs; **this box takes `.1`**. Its interface names were confirmed here, not
assumed from `gx10-2` — they happen to match.

The planning session then added one thing on 2026-09-07: Ryan has wired internet
on `gx10-2`, which will masquerade, and wants this box's outbound traffic to go
over the fabric. So the first fabric NIC also carries a default route via
`192.168.200.2` at **metric 100**, against the Wi-Fi default's measured **600**
(`default via 10.0.0.1 dev wlP9s9 proto dhcp src 10.0.0.44 metric 600`; the
`Trogdor6G` profile's own `ipv4.route-metric` is `-1`, i.e. unset, so 600 is
NetworkManager's Wi-Fi default). The nameserver is `10.0.0.1`, which is what
`resolvectl status` shows the Wi-Fi link already using.

`bench/19/pair/netplan-gx10-1.yaml`, verbatim:

````
# The pair fabric on gx10-1, per docs/tasks/drafts/pair-launch-plan.md section 6,
# plus the outbound-over-the-fabric routing the planning session asked for on
# 2026-09-07. Companion note: bench/19/pair/routing-gx10-1.md.
#
# This is gx10-1's half of the convention gx10-2 fixed in
# bench/17/pair/netplan-gx10-2.yaml. Same two subnets, same MTU, same renderer;
# this box takes .1 on each, gx10-2 takes .2.
#
# NOT APPLIED BY THE WORKER. This is Ryan's sudo step. To apply:
#
#   sudo install -m 600 -o root -g root \
#     /home/ryan/Repos/Hexapod/bench/19/pair/netplan-gx10-1.yaml \
#     /etc/netplan/95-hexapod-pair.yaml
#   sudo netplan try          # 120 s auto-revert if anything goes wrong
#   sudo netplan apply        # once `try` is accepted
#
# WHY TWO INTERFACES FOR ONE CABLE. The GB10's single QSFP cage presents as two
# virtual NICs on two PCIe domains (2 x PCIe x4), not one. Both saw the cable go
# in at 2026-09-07T23:20:15+00:00 and both came up at 200000 Mb/s. Named as
# found on THIS box by bench/19/pair/00-connectx7-probe-gx10-1.txt -- the names
# happen to match gx10-2's, but they were confirmed here, not assumed:
#
#   enp1s0f0np0    0000:01:00.0  30:c5:99:3f:6a:d6  Link up, 200000Mb/s, DAC
#   enP2p1s0f0np0  0002:01:00.0  30:c5:99:3f:6a:da  Link up, 200000Mb/s, DAC
#
# The plan's reason for configuring both: ~98 Gb/s with one, 161 Gb/s (+64%
# busbw) with both listed and NCCL_IB_MERGE_NICS=1. They must be on SEPARATE
# subnets, which is what the two /30s below are.
#
# Their RDMA devices, for the launcher's NCCL_IB_HCA (ibdev2netdev, this box):
#   rocep1s0f0    port 1 ==> enp1s0f0np0    (Up, ACTIVE)
#   roceP2p1s0f0  port 1 ==> enP2p1s0f0np0  (Up, ACTIVE)
# The plan's section 6 says not to assume the launcher's placeholder; the second
# device is roceP2p1s0f0, which that placeholder does not name at all.
#
# The other two functions (enp1s0f1np1, enP2p1s0f1np1 -- module 1) report
# "Link detected: no (No cable)": that is the second, empty QSFP cage. They are
# deliberately not configured here.
#
# WHY renderer: networkd. The plan's requirement is that this survive a reboot,
# which is why it is a netplan drop-in and not `nmcli` (whose profiles live in
# /run). networkd is chosen over NetworkManager for these two because the fabric
# is static point-to-point with no roaming or carrier-based reordering, and
# because netplan tells NM not to manage a device it renders with networkd, so
# the two daemons do not contend. That matters on this box today: `nmcli dev
# status` currently lists BOTH fabric ports as "disconnected", i.e. NM is
# managing them with no profile, and both NetworkManager and systemd-networkd
# are active. Rendering with networkd is what takes them off NM's hands. The
# box's Wi-Fi and wired profiles are NetworkManager-rendered (90-NM-*.yaml) and
# are untouched by this file, which sorts after them at 95-.
#
# WHY /30. Two usable addresses is exactly what a point-to-point link needs, and
# 192.168.200/201 cannot collide with the house LAN on 10.0.0.0/24, nor with the
# robot's head link on 192.168.88.0/24 (enP7s7, this box is 192.168.88.1).
#
# MTU 9000 on BOTH ends, per the plan: a firmware capsule reboot has been seen
# resetting one side to 1500, which surfaces as IBV_WC_RETRY_EXC_ERR(12) on
# large transfers rather than as an MTU error. Re-check after every reboot.
# Both interfaces are at mtu 1500 today and report maxmtu 9978, so 9000 fits.
#
# `optional: true` so a missing cable never delays boot. This box holds the
# brain, Tier A and the robot's head link and must not wait on the fabric.
#
# ---------------------------------------------------------------------------
# THE DEFAULT ROUTE, added 2026-09-07 at the planning session's request.
#
# Ryan has wired internet on gx10-2, which will masquerade for this box, and
# wants this box's outbound traffic to go over the fabric. So the FIRST fabric
# NIC carries a default route via gx10-2's fabric address, at metric 100.
#
# WHY metric 100. Measured on this box before the change:
#   $ ip route show default
#   default via 10.0.0.1 dev wlP9s9 proto dhcp src 10.0.0.44 metric 600
# The Wi-Fi default sits at 600 (NetworkManager's default for Wi-Fi; the profile
# itself has ipv4.route-metric -1, i.e. unset). 100 is lower, so the fabric wins
# while it is present, and the Wi-Fi default STAYS IN THE TABLE at 600 as the
# route that remains if this file's route ever goes away. The Wi-Fi profile is
# not edited by this file at all.
#
# WHAT THIS DOES NOT MOVE, because a more specific route always beats a default:
#   * the robot's head link  -- 192.168.88.0/24 dev enP7s7 metric 100 (two live
#     sockets to the Pi at 192.168.88.2 right now, ports 18792 and 18800)
#   * the house LAN          -- 10.0.0.0/24 dev wlP9s9 metric 600, which is how
#     the speech engines on gx10-2 (10.0.0.46) are reached, and how the LAN
#     reaches this box inbound at 10.0.0.44 for console and SSH
# Only traffic with no more specific route -- i.e. the internet -- moves.
#
# NAMESERVERS. The Wi-Fi link's DHCP hands out 10.0.0.1 (the house router, which
# is also its resolver) plus two IPv6 servers:
#   $ resolvectl status  ->  Link 7 (wlP9s9)
#     DNS Servers: 10.0.0.1 2001:568:ff09:10c::68 2001:568:ff09:10b::124
# 10.0.0.1 is set below because it is the resolver this box already uses and it
# stays reachable either way: it is on 10.0.0.0/24, which has its own link route
# via Wi-Fi, so DNS does not actually traverse the fabric and does not break if
# gx10-2's masquerade is down. If gx10-2's wired uplink turns out NOT to be on
# the same house LAN -- so that 10.0.0.1 is not the right resolver for the path
# the traffic now takes -- swap the line below for a public resolver:
#
#     nameservers: {addresses: [1.1.1.1, 9.9.9.9]}
#
# ---------------------------------------------------------------------------

network:
  version: 2
  renderer: networkd
  ethernets:
    enp1s0f0np0:
      addresses: [192.168.200.1/30]
      mtu: 9000
      dhcp4: false
      dhcp6: false
      accept-ra: false
      optional: true
      routes:
        - to: default
          via: 192.168.200.2
          metric: 100
      nameservers:
        addresses: [10.0.0.1]
    enP2p1s0f0np0:
      addresses: [192.168.201.1/30]
      mtu: 9000
      dhcp4: false
      dhcp6: false
      accept-ra: false
      optional: true

# The second fabric NIC gets NO route and NO nameservers on purpose. It exists
# so NCCL can merge two HCAs (NCCL_IB_MERGE_NICS=1); it is not a second path to
# the internet, and a second default route would only split traffic.
#
# gx10-2 holds .2 on the same two subnets (bench/17/pair/netplan-gx10-2.yaml,
# already up at 200 Gb/s on both of its virtual NICs):
#   enp1s0f0np0    192.168.200.2/30
#   enP2p1s0f0np0  192.168.201.2/30
#
# After `sudo netplan apply` on BOTH boxes, from this box:
#
#   ping -c 5 192.168.200.2
#
# There is no gateway4/gateway6 key: the `routes:` block above is the modern
# spelling and is the only default route this file adds. No nameservers on the
# second NIC. The robot's head link on enP7s7 and the Wi-Fi profile are not
# touched by this file.
````

And the companion note `bench/19/pair/routing-gx10-1.md`, verbatim:

````
# Outbound over the fabric: what `95-hexapod-pair.yaml` changes on gx10-1

Written 2026-09-07 by the `gx10-1` worker session. **Nothing here has been
applied.** The file this note describes is `bench/19/pair/netplan-gx10-1.yaml`,
a file in the repo only; it has not been copied under `/etc`, and `netplan` has
not been run. Every "before" number below was read from this box read-only, no
sudo. Probe: `bench/19/pair/00-connectx7-probe-gx10-1.txt`.

## The state before

```
$ ip route show
default via 10.0.0.1 dev wlP9s9 proto dhcp src 10.0.0.44 metric 600
10.0.0.0/24 dev wlP9s9 proto kernel scope link src 10.0.0.44 metric 600
172.17.0.0/16 dev docker0 proto kernel scope link src 172.17.0.1 linkdown
192.168.88.0/24 dev enP7s7 proto kernel scope link src 192.168.88.1 metric 100
```

```
$ nmcli -f ipv4.route-metric,ipv4.dns,IP4.DNS connection show Trogdor6G
ipv4.route-metric:                      -1
ipv4.dns:                               --
IP4.DNS[1]:                             10.0.0.1
```

`ipv4.route-metric: -1` means the profile does not set one, so NetworkManager
uses its Wi-Fi default and the route lands at **600**. `resolvectl status` shows
the same link also holds two IPv6 resolvers from DHCP
(`2001:568:ff09:10c::68`, `2001:568:ff09:10b::124`).

The two fabric NICs are up at 200 Gb/s with no address and no route.

## What changes

One thing: **a default route on the first fabric NIC**, plus a nameserver on the
same NIC.

```
default via 192.168.200.2 dev enp1s0f0np0 proto static metric 100
```

Outbound traffic that has no more specific route — the internet — leaves over
the 200G DAC to `gx10-2`, which masquerades it onto its wired uplink. Metric
**100** beats the Wi-Fi default's 600, so the fabric wins while it is there.

### What does **not** change

| | why |
|---|---|
| **The robot's head link** `192.168.88.0/24 dev enP7s7` | a /24 link route beats a default route regardless of metric. Both live sockets to the Pi (`192.168.88.1:18792` and `:18800` to `192.168.88.2`) keep the same path. `enP7s7`'s NetworkManager profile is not edited. |
| **The house LAN** `10.0.0.0/24 dev wlP9s9` | same reason. This is how the speech engines on `gx10-2` at `10.0.0.46` are reached, and how the LAN reaches this box inbound at `10.0.0.44` for console and SSH. Unchanged in both directions. |
| **The Wi-Fi profile** `Trogdor6G` | not touched. Its default route stays in the table at metric 600, below the fabric's 100. |
| **The second fabric NIC** `enP2p1s0f0np0` | address and MTU only. No route, no nameservers. It exists so NCCL can merge two HCAs, not as a second path out. |
| **DNS in practice** | `10.0.0.1` is on `10.0.0.0/24`, which has its own link route via Wi-Fi. So resolver traffic does **not** traverse the fabric and does not break if `gx10-2`'s masquerade is off. |

### Why `10.0.0.1` as the nameserver

It is the resolver this box already uses (`resolvectl status`, Link 7 `wlP9s9`,
`DNS Servers: 10.0.0.1 …`), it is the house router, and — per the row above — it
stays reachable directly over Wi-Fi rather than through `gx10-2`. **If `gx10-2`'s
wired uplink turns out not to be on the same house LAN**, so that `10.0.0.1` is
not the right resolver for the path the traffic now takes, swap the line in the
yaml for a public resolver:

```yaml
      nameservers:
        addresses: [1.1.1.1, 9.9.9.9]
```

That is the fallback line, and it is the one to use if name resolution is the
thing that breaks after apply.

## The check after apply

Ryan runs these on this box once `sudo netplan apply` has run on **both** boxes.

```
ping -c 5 192.168.200.2
ip route get 1.1.1.1
curl -sI https://example.com
ss -tn | grep 192.168.88.1
ip route show default
```

Expected:

1. `ping -c 5 192.168.200.2` — 5 replies from `gx10-2` over the fabric.
2. `ip route get 1.1.1.1` — names `dev enp1s0f0np0` and `via 192.168.200.2`,
   with `src 192.168.200.1`. If it still names `wlP9s9`, the route did not take.
3. `curl -sI https://example.com` — an HTTP status line. This is the one that
   tests `gx10-2`'s masquerade, not just the route. A route with no masquerade
   behind it gives a hang or a timeout here while step 2 still looks right.
4. `ss -tn | grep 192.168.88.1` — still **two** established sockets to
   `192.168.88.2` (ports 18792 and 18800). The robot's head link is untouched.
5. `ip route show default` — **two** default routes: the fabric at metric 100 and
   Wi-Fi `via 10.0.0.1 dev wlP9s9 … metric 600` still present.

Also worth one look, since the plan makes a point of it:
`cat /sys/class/net/enp1s0f0np0/mtu` and the same for `enP2p1s0f0np0` should
both read **9000**, on both boxes, and should be re-checked after every reboot —
a firmware capsule reboot has been seen resetting one side to 1500, and that
surfaces as `IBV_WC_RETRY_EXC_ERR(12)` on large transfers, not as an MTU error.

## The honest caveat about the fallback

The Wi-Fi default staying at metric 600 protects against the fabric route
**going away** — cable out, link down, or the file removed. It does **not**
protect against `gx10-2` being powered off, hung, or simply not masquerading
while the DAC still shows carrier: in that case the metric-100 route is still in
the table, still preferred, and outbound traffic blackholes. The symptom is
step 3 failing while steps 1 and 2 look fine, or step 1 failing too. The revert
below is the fix, and it needs a hand on this box.

Inbound is not affected by any of that: the LAN still reaches `10.0.0.44` and
the Pi still reaches `192.168.88.1`, so a console or SSH session from the LAN
survives a dead fabric and can be used to run the revert.

## The revert

Any one of these, all Ryan's sudo:

```
sudo rm /etc/netplan/95-hexapod-pair.yaml && sudo netplan apply
```

removes the addresses and the route together — back to exactly the "before"
table above.

To keep the fabric addresses but stop using it for outbound, delete the
`routes:` and `nameservers:` blocks from `/etc/netplan/95-hexapod-pair.yaml` and
`sudo netplan apply`. To keep the route but demote it below Wi-Fi, change its
`metric: 100` to a number above 600 (e.g. `metric: 700`) and apply.

`sudo netplan try` gives a 120 s auto-revert and is worth using for the first
apply, precisely because a wrong default route is the kind of change that can
cut the session making it.

## Applying is Ryan's sudo step

```
sudo install -m 600 -o root -g root \
  /home/ryan/Repos/Hexapod/bench/19/pair/netplan-gx10-1.yaml \
  /etc/netplan/95-hexapod-pair.yaml
sudo netplan try
sudo netplan apply
```

Nothing on this box was configured by the session that wrote this.
````

### The commands Ryan runs

Installing and applying it is **Ryan's sudo step**; nothing was configured by
this session.

```
sudo install -m 600 -o root -g root /home/ryan/Repos/Hexapod/bench/19/pair/netplan-gx10-1.yaml /etc/netplan/95-hexapod-pair.yaml
sudo netplan try
sudo netplan apply
```

Then, after `sudo netplan apply` has run on **both** boxes, the one-line check
from this box:

```
ping -c 5 192.168.200.2
```

`192.168.200.2` is `gx10-2`'s address on the first subnet. `sudo netplan try` is
worth using for the first apply because it auto-reverts after 120 s, and a wrong
default route is exactly the kind of change that can cut the session making it.

### What this does not change

None of Part A through Part E moves. Those runs were all on the Wi-Fi path and
stay as measured; the section above already predicts what a better path would
buy (only the ~20 ms hop, and variance rather than median). Re-running Part C on
the fabric is the brief's own follow-up, not this section. The pair launch
itself is still blocked on the other preconditions in
`docs/tasks/drafts/pair-launch-plan.md` section 4 — chiefly that `gx10-2` cannot
hold a pair rank and the speech engines at the same time, which is a scheduling
decision for the planning session. **Applying the netplan file is Ryan's sudo
step; nothing was configured.**

### The apply (2026-09-08)

Ryan applied the file at **01:11–01:23 UTC on 2026-09-08**. It did not go
straight in: the first `netplan try` crashed, and the ten minutes to the
successful apply went on finding out that the crash had nothing to do with this
file. Raw record — sudo timeline, every after-state command, the journal
evidence: `bench/19/pair/01-apply-gx10-1.txt`; the diagnostic script that broke
the crash open: `bench/19/pair/netplan_err.py`. Every privileged step was
Ryan's; the worker's part was read-only throughout.

**The crash, and what it hid.** At 01:11:37Z:

```
  File "/usr/lib/python3/dist-packages/netplan/_utils.py", line 219, in _string_realloc_call_no_error
    return ffi.string(buf).decode('utf-8')
UnicodeDecodeError: 'utf-8' codec can't decode byte 0xf4 in position 112: invalid continuation byte
```

The chain above it — `command_try` → `is_revertable` → `configmanager.parse` →
`load_yaml_hierarchy` → `_checked_lib_call` — is `netplan try` reading **every**
file in `/etc/netplan` before it looks at the one you changed. A parse error
came back from the C library and netplan's own error *printer* then died
decoding it. The traceback is the reporter falling over; the real error never
reached the screen, and `95-hexapod-pair.yaml` is not implicated anywhere in it.

**The diagnosis.** `bench/19/pair/netplan_err.py` re-runs the same
`load_yaml_hierarchy()` with the error string decoded `backslashreplace` rather
than strict. Run as root at 01:16:39Z it printed `NetplanParserException ->
Invalid YAML: control characters are not allowed:`, then a **blank** context
line, a lone `^`, and `[raw len 119]` — the library quotes the offending line
back at you, and the offending line is bytes that print as nothing. `sudo od -An
-c -N 48` on the file the journal had been naming returned one row of sixteen
`\0` and `*`: `/etc/netplan/90-NM-2edf06d6-a4d8-4336-95d9-d76c293f806f.yaml` is
**715 bytes of zeros**, dated **29 Sep 2025** — this box's install day — with a
UUID matching no NetworkManager connection loaded here. And NM has been logging
it at every start for the whole of this journal: `journalctl | grep -F
'90-NM-2edf06d6' | grep -i 'Invalid YAML'` returns **79 lines**, first
`2025-09-29T12:51:34`, last `2026-09-07T00:34:55`, under all four hostnames this
box has had. **NM parses the hierarchy, hits the file, prints, and carries on —
which is exactly why nobody had ever noticed.** `netplan try` does not carry on,
and it had never been run on this box before. A year-old zeroed file, tolerated
by one daemon and fatal to the other.

**The fix.** At 01:20:40Z the file was **moved, not deleted**, to
`/root/90-NM-2edf06d6-…yaml.corrupt` — there is no `sudo rm` anywhere in the
timeline. The whole run, nine minutes fifty-six seconds from crash to apply:

| time (UTC) | step | result |
|---|---|---|
| 01:11:28 | `sudo install -m 600 … 95-hexapod-pair.yaml` | in place, 7153 B, mode 600 root |
| 01:11:37 | `sudo netplan try && sudo netplan apply` | **crash**, `UnicodeDecodeError` |
| 01:16:39 | `sudo python3 netplan_err.py` | the real error, and the file it is in |
| 01:20:15 | `sudo od -An -c -N 48 …90-NM-2edf06d6…` | 715 bytes of `\0` |
| 01:20:40 | `sudo mv …` → `/root/…yaml.corrupt` | kept |
| 01:20:50 | `sudo netplan try` | **accepted** |
| 01:21:33 | `sudo netplan apply` | applied |

**The checks after** — the five `bench/19/pair/routing-gx10-1.md` listed, plus
the MTU line it added. Ryan's at 01:21–01:22Z, the worker's fresh read-only
collection at 01:24:31Z:

| # | check | result |
|---|---|---|
| 1 | `ping -c 5 192.168.200.2` | **5/5**, rtt min/avg/max/mdev `0.197/0.598/0.912/0.285` ms |
| 2 | `ip route get 1.1.1.1` | `1.1.1.1 via 192.168.200.2 dev enp1s0f0np0 src 192.168.200.1` |
| 3 | `curl -sI https://example.com` | `HTTP/2 200` — **gx10-2's masquerade works** |
| 4 | `ss -tn \| grep 192.168.88.1` | still **two** ESTAB to `192.168.88.2`, ports 18792 and 18800 |
| 5 | `ip route show default` | **two**: fabric `via 192.168.200.2 … metric 100`, Wi-Fi `via 10.0.0.1 dev wlP9s9 … metric 600` |
| + | `cat /sys/class/net/{enp1s0f0np0,enP2p1s0f0np0}/mtu` | **9000** on both (1500 on both the night before) |
| + | `ping -c 5 192.168.201.2` | 5/5, `0.204/0.479/0.748/0.183` ms — the second subnet answers too |
| + | `ip route get 10.0.0.46` | still `dev wlP9s9` — the LAN, and the speech engines, did not move |
| + | `resolvectl status enp1s0f0np0` | Link 29, Current DNS Server `10.0.0.1`; TTS health on `10.0.0.46:8013` **200** |

**The cost was two NetworkManager restarts** — both `netplan try` and `netplan
apply` deactivate every managed device and bounce the daemon. From its journal
for 01:20:45–01:22:00:

| bounce | trigger | NM PID | `wlP9s9` down | `enP7s7` down |
|---|---|---|---|---|
| 1 | `netplan try` 01:20:50 | 1702 → 3866753 | **7.8 s** (01:20:50.82 → 01:20:58.59) | **2.8 s** |
| 2 | `netplan apply` 01:21:33 | 3866753 → 3868105 | **6.3 s** (01:21:33.82 → 01:21:40.09) | **1.3 s** |

Wi-Fi re-associated to `Trogdor6G` and took `10.0.0.44` back from DHCP both
times; `enP7s7` auto-activated `Wired connection 3` in about a second, same
profile, not edited. **Everything that matters rode through.** The two head-link
sockets to the Pi were still established three minutes later; `brain.service`
was never restarted (`MainPID` 3639241, active since 2026-09-07 20:45:49 UTC);
and `brain.log` carries 161 lines across 01:19–01:24 with no gap — the 10-second
scheduler beat in all thirty buckets, zero `ERROR`, zero `WARNING`. Exactly one
line is not a beat: `POST http://10.0.0.46:8004/v1/chat/completions "HTTP/1.1
200 OK"` at 01:23:25, Tier-B on `gx10-2`, after the apply, fine.

**The NM-management question, verified before the apply.** Would `renderer:
networkd` really take the fabric ports off NetworkManager's hands, given this
box has an NM-rendered ethernet (`enP7s7`) in the same hierarchy? The worker ran
`/usr/libexec/netplan/generate --root-dir` (netplan 1.1.2) into a **private**
root in the session scratchpad, twice — `renderer: networkd` global, then
per-device — and got byte-identical output both ways: the empty
`/run/NetworkManager/conf.d/10-globally-managed-devices.conf` override (which
cancels the packaged `unmanaged-devices=*,except:type:wifi,…`), an
`NM_UNMANAGED="0"` **allow** rule for `enP7s7`, and `NM_UNMANAGED="1"` **deny**
rules for both fabric NICs. The global line was kept. The live box agrees:
`nmcli` now reports both fabric NICs **`unmanaged`** where the probe the night
before had them `disconnected` — NM managing them with no profile and a
45-second DHCP transaction on each — and the restarted daemon sees both appear
and then does nothing with them, while `enP7s7` and `wlP9s9` get their usual
`unmanaged -> unavailable (reason 'managed')`. The flap is gone.

**What is now true.** Outbound traffic leaves over the 200G DAC and is
masqueraded by `gx10-2`; the house LAN, the head link and DNS still go the way
they went, because a more specific route beats a default; the fabric NICs are
unmanaged by NM and carry MTU 9000; the Wi-Fi default stays at metric 600.
**The caveat in `routing-gx10-1.md` still stands and nothing here tests it**: if
`gx10-2` is powered off or stops masquerading while the DAC still shows carrier,
the metric-100 route stays preferred and outbound blackholes — inbound is
unaffected, so a session from the LAN can always run the revert. And none of
Part A through Part E moves: those runs were on the Wi-Fi path.

### The planning session's post-apply checks (2026-09-08 01:33Z)

Asked after both boxes had applied and `gx10-2` had enabled its forwarding
and ufw. All read-only, no sudo; raw in
`bench/19/pair/02-peer-checks-gx10-1.txt`.

| check | result |
|---|---|
| `ip route show default` | two: fabric via 192.168.200.2 metric 100, Wi-Fi via 10.0.0.1 metric 600 |
| `ip route get 1.1.1.1` | `via 192.168.200.2 dev enp1s0f0np0 src 192.168.200.1` |
| `ping -M do -s 8972 -c 3 192.168.200.2` | 3/3 unfragmented 9000-byte frames, 0.317/2.875/5.278 ms |
| `ping -M do -s 8972 -c 3 192.168.201.2` | 3/3 unfragmented, 0.216/0.241/0.268 ms |
| `curl -sI https://example.com` | `HTTP/2 200` (cloudflare, cf-ray YVR) |
| `ss -tn \| grep 192.168.88.1` | both Pi sockets ESTAB (18792 from :51704, 18800 from :52596) |
| MTU enp1s0f0np0 / enP2p1s0f0np0 | 9000 / 9000 |
| `ip route get 10.0.0.46` | still `dev wlP9s9`, the engines' path is unchanged |

The jumbo pings are the check the routing note could not make before the
apply: a 9000-byte frame crosses both /30s without fragmentation, so the
MTU is 9000 at both ends of both links, not just on this box's side.

**Throughput: skipped.** `gx10-2` serves nothing but the three engines,
none of which returns a large body, and the one other path over the
fabric, ssh to 192.168.200.2, stops at host-key verification, which this
session does not override (standing rule: no SSH key or config changes).
For a later pair test this box has `iperf` (v2) and `nc`; not `iperf3`,
`socat` or `pv`. A server-side counterpart on `gx10-2` is that box's
worker's to start.

## Acceptance

| criterion | state | evidence |
|---|---|---|
| Part A's switch works in both directions with the barriers following the env file | **done** | `make speech-remote` 10:32:54Z → exit 0 10:34:04Z, `bench/19/partA/20-speech-remote.txt` (barriers `wait-engine: tts healthy at http://10.0.0.46:8013/health (probe 1)`, `stt … 10.0.0.46:18801 (probe 1)`; all four engines 200; `MemFree` 49.74 GB). `make speech-local` 10:49:11Z → exit 0 10:51:27Z, `bench/19/partA/21-speech-local.txt` (sequential start, tier-b at probe 96, tts at 36, stt at 3; four engines 200 on loopback). Six more switches in Part C and Part E: `abab/{B1,A2,B2}-switch.txt`, `abab/end-switch-local.txt`, `partE/00-end-state-remote.txt` — **seven switches, all exit 0** |
| the Makefile creates the log directory | **done, and run** | `bench/19/partA/10-units-install.txt` (2026-09-07T09:48:47Z): five units copied, `daemon-reload`, `brain.service identical`, `~/.local/state/hexapod/log` present. Pinned by `test_units_install_creates_the_log_directory_before_copying` |
| Part B's four cells, three runs each, with the three-point traces | **done** | B.1 (`local-idle`, `local-busy`) and B.2 (`remote-idle`, `remote-busy`), 3 runs × 2 modes per cell = 24 runs; `bench/19/partB/runs/<cell>/<n>/{run.json,chunks.csv}`, `cells.md`, `26-b1-summary.txt`, `37-b2-summary.txt`. B.3's LAN hop share against 556.2 ms |
| Part C's ABAB tables | **done** | C.1, C.3, C.4; `bench/19/partC/abab/abab.md` and the four `runs/<slot>/{arm-summary.md,extras.md,measure.md,yield-rows.md,pacing-rows.md}` |
| both boxes' power and engine lines for the remote runs | **done** | this box: C.1's GPU rows, `runs/B{1,2}-remote/gpu-arm.csv` (214 and 468 samples at 1 Hz) and `tiers.csv`. `gx10-2`: C.5, `git show origin/main:bench/17/task19-windows/2026-09-07T1200Z/SUMMARY.md` and `SOCKETS.md`, window 1 at `…/2026-09-07T1020Z/SUMMARY.md` — that box's worker's numbers, named as its |
| the reverse transfer | **done, and task 17 A.2 closes** | C.6, `bench/19/partC/02-reverse-transfer.txt`: 3 × 10,485,760 B, 0.208 s each, **404.24 Mbit/s** |
| Part D | **not done, not blocking** | Ryan was not at the robot; the four `measure.md` files record 10 driven turns and 0 spoken. Stays open as the brief's own non-blocking item |
| Part E written; the brain left in the state it names | **done** | E.1–E.3. Brain active, `MainPID` 3288998 since 14:13:58 UTC, on the remote arm, `bench/19/partE/00-end-state-remote.txt` and `bench/19/partE/10-the-rule.md` |
| `make lint` clean | **clean** | `uv run ruff check .` → `All checks passed!` |
| `make test` clean | **not run** | The brief asks for it; this session was told to run `tests/deploy` only and not `make test`, so it is not run here and is not claimed. `uv run pytest tests/deploy` → **68 passed** (65 after Part A, 3 added by the A.3 close item). The suites Part B ran are recorded there: 228 passed across `tests/rules/test_tts_trace.py`, `tests/contract/test_voice_protocol_v1.py`, `tests/rules/test_turn_end.py` and the rest |
| nothing over 5 MB under `bench/` | **held** | `find bench/19 -type f -size +5M` is empty; `bench/19` is 11 MB in total. The four store snapshots (23.3 MB each) are in `~/bench-archive/19/partC/` with their sha256 in `runs/<slot>/90-archived.txt` |
