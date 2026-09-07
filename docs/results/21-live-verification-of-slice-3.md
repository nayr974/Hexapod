# Task 21 results: slice 3 live, and task 19's loose ends on the units

Brief: `docs/tasks/21-live-verification-of-slice-3.md`
Host: **`gx10-1`** (the brain, Tier A and the robot's head link). Where a
`gx10-2` number appears it is quoted and labelled with its box.
Raw output: `bench/21/`.

Two sessions wrote this file: Parts A–C (the live pass, the brain, the units'
actions and tonight's window) and Part D (the three unit-level items task 19
and task 20 left for the owner of the shared units). Part D was written against
HEAD `b4b4f39` ("Task 21 Part A: the merged tree on the box; migrations 0009
and 0010 on the live store"), with Part A's work in the tree.

## Part A

*(the tree on the box: the archived store, migration 0009 on the live store,
the warm brain, the weekly jobs, the eight sized deadlines, the log rate —
written by the session that owns the brain and the unit actions.)*

## Part B

*(a reply, marked: the ten harness turns joined to the Pi's `ws-speak summary`
lines, the four outcomes, the writeback drain's two ledger rows.)*

## Part C

*(tonight's window with the sizing on: the 22-faculty table with each sized
deadline beside the time the call used, the digest, the corpus marks.)*

## Part D: the units

Three items, all code and decisions; **no unit was started, stopped, restarted
or installed by this part**, and `make units-install` was not run. The one
number Part D.1 wants — what a stop costs before and after — is a measurement
of a live unit, and the session that owns unit actions on this box runs it with
the script written here. Everything else is settled.

### D.1 The STT engine's stop: no route, no better signal, so a bounded kill

**The problem, from task 19 B.2 and E.2**: `systemctl --user stop
stt-nemo-speech` took **60 s** and left the unit `failed (Result: timeout)`,
`ExecMainCode/Status 2 / 9` — SIGKILL. The journal:

```
10:32:54 Stopping stt-nemo-speech.service...
10:33:54 stt-nemo-speech.service: State 'stop-sigterm' timed out. Killing.
10:33:54 Killing process 43533 (nemo-speech) with signal SIGKILL.
10:33:54 Main process exited, code=killed, status=9/KILL
10:33:54 Failed with result 'timeout'.
```

That minute is paid by every `make speech-remote` / `make speech-local` and
every restart of the engine; it was 60 of the 70 s task 19 B.2 measured for a
whole arm switch.

**The brief's three routes, checked in order, against this release**
(`nemo-speech-0.1.0-linux-aarch64-cuda13`, the tarball under
`~/build/nemo-speech/`; read-only — the docs, `serve --help`, and the shipped
binary's disassembly):

| route | what is there | verdict |
|---|---|---|
| (a) an HTTP shutdown route | the whole surface is `GET /`, `GET /health`, `GET /ready`, `GET /version`, `GET /v1/models` and six `POST /v1/...` inference routes (`share/doc/nemo-speech/docs/api.md`, "Service"). `serve --help` has no shutdown or drain flag; `http.*` — the complete listener key list in `server.md` — is host, port, api-key, tls-cert, tls-key, cors-origin, playground, threads, max-upload-mb, read-timeout, write-timeout, access-log, log-format | **none exists** |
| (b) SIGINT instead of SIGTERM | the usual cpp-server story is not this engine's. `bin/nemo-speech` is stripped, so this is read off `objdump -d`: the serve path installs **both** signals with the **same handler** — `mov w0,#0x2` (SIGINT) then `mov w0,#0xf` (SIGTERM), same `x1`, two `bl signal@plt` at `0xe7e54`/`0xe7e68`, restored in pairs at `0xe81a4`/`0xe81b0` and `0xeb0b4`/`0xeb0c0`. The only other `signal()` calls in the binary are SIGSEGV/SIGFPE crash handlers and a SIGINT-only CLI path. `server.md` says the same thing in prose: *"SIGINT/SIGTERM stops HTTP admission and releases loaded models"* — one sentence, both signals | **the same ask, not a better one** |
| (c) a shorter `TimeoutStopSec` with the reason in the unit | the signal is caught and the shutdown does not finish | **this is the fix** |

**What the change is** (`deploy/stt-nemo-speech.service`, with the whole
argument above written into the unit under `THE STOP: 60 s, AND WHAT IT IS`):

```
ExecStop=-/bin/kill -INT $MAINPID
TimeoutStopSec=10          # was 60
```

`-` so a race with an already-exited process is not a failed stop (the same `-`
`tts-qwen3-vc.service`'s `ExecStop` carries); `$MAINPID` because the house rule
is to stop a process by PID and never by pattern. `KillSignal=SIGTERM`,
`KillMode=control-group` and `Restart=on-failure` are unchanged, so after the
`ExecStop` returns systemd sends SIGTERM as it always did and escalates to
SIGKILL — now at 10 s.

**The measurement basis for the 10** — the number is not a guess and not a
measurement of the hang: *every stop of this engine that has ever COMPLETED
did so in under 4 s.* The hand-run smoke logged `serve session finished`, freed
`:18801` and returned the 1,134 MiB **within 4 s**
(`bench/09/partB/10-smoke-serve.txt`), and `systemctl --user stop` returned in
under a second in task 09 Part B. 10 s is 2.5x the slowest completed stop.

**The hypothesis the measurement can settle, stated so it can be wrong.** The
stops that returned instantly had *no client attached* (task 09's smoke, and
the 04:52 stop in the journal, engine 59 s old, no model resident). The stop
that hung had one: the voice gateway holds **one WebSocket per session** for as
long as the Pi is bound, and PID 43533 had been up 1 d 4 h 36 m. An HTTP server
that waits for its in-flight handlers cannot finish while a realtime socket is
open, and this binary has no drain deadline of its own — the tarball's
`riva_server` documents one ("drains active RPCs for up to 10 seconds"), and it
is a different binary. So `bench/21/partD/measure_stt_stop.sh` takes
`--hold-client`.

**What was deliberately NOT added: `SuccessExitStatus=SIGKILL`.** It cannot
make a killed stop clean — `Result=timeout` is set *by* the escalation, not by
the exit status — and it would make an OOM kill a success, so `Restart=on-failure`
would stop bringing the microphone back. Pinned by a test.

**The measurement, to be run by the session that owns unit actions.**
`bench/21/partD/measure_stt_stop.sh <label> [--hold-client] --yes`: it prints
the *installed* unit's `ExecStop`/`TimeoutStopUSec`/`KillSignal` first (so the
record cannot be wrong about which text was measured), starts the unit, waits
for `/health`, times `systemctl --user stop`, then reads
`ActiveState`/`SubState`/`Result`/`ExecMainCode`/`ExecMainStatus`/`NRestarts`
and the journal back, checks the port is free, and resets the failed state so
the box is left as it was found. It refuses to run if the unit is already
active, if nothing answers on `127.0.0.1:8013/health` (the unit's third
`ExecStartPre` is a 600 s barrier on the local TTS engine, so a start on the
remote arm would hang for ten minutes), or without `--yes`.

**Run it once before `make units-install` and once after** — the installed copy
in `~/.config/systemd/user` is still task 19's text (checked while writing
this: `TimeoutStopUSec=1min`, no `ExecStop`, `ActiveState=failed`,
`Result=timeout`), so no unit file has to be swapped by hand for the "before"
pass and none is restored after; the only thing that changes the installed text
is `make units-install` between the two:

```
bench/21/partD/measure_stt_stop.sh before --yes
bench/21/partD/measure_stt_stop.sh before --hold-client --yes
make units-install
bench/21/partD/measure_stt_stop.sh after --yes
bench/21/partD/measure_stt_stop.sh after --hold-client --yes
```

| pass | client | stop time | `Result` | `ExecMainCode / Status` |
|---|---|---|---|---|
| before (`TimeoutStopSec=60`, no `ExecStop`) | none | *(pending)* | *(pending)* | *(pending)* |
| before | held open | *(pending)* | *(pending)* | *(pending)* |
| after (`TimeoutStopSec=10`, `ExecStop`) | none | *(pending)* | *(pending)* | *(pending)* |
| after | held open | *(pending)* | *(pending)* | *(pending)* |

Expected, and worth checking against: **before/no client ≈ 1 s, success**;
**before/client held 60 s, `timeout`, 2 / 9**; **after/client held ≈ 10 s,
`timeout`, 2 / 9** — a 50 s saving per arm switch — and, if (b) is wrong about
the shared handler mattering, **after/no client ≈ 1 s**. Task 19's own numbers
say the first and second rows; only the third is new.

### D.2 The repo path in the units: task 19's decision stands, and its scope

**The decision, re-read and kept.** The committed units go on spelling one
absolute path (`/home/ryan/Repos/Hexapod`) and `make units-install` rewrites it
to `$(CURDIR)` on the `WorkingDirectory` and `Exec*` lines of the copy it
installs. The three alternatives the brief names lose on facts, not taste:
`%h` reaches the home directory and not a checkout inside it; a `REPO=` line in
an env file cannot be used by `WorkingDirectory=` or by an `Exec*` **binary**
path, which systemd resolves before any `EnvironmentFile=` is read; and a
per-box overlay of the whole unit is a fork to maintain — which is exactly what
`gx10-2` already carries for its bind address, and why its units diverged.

**The unit tests pass on both checkouts, by construction.** They compare the
committed unit text against `UNIT_REPO_PATH` read out of the `Makefile` — the
same string the install-time `sed` replaces — and never against the running
checkout's own path. `test_units_install_rewrites_the_repo_path_into_the_installed_units`
runs the real recipe into a temp `UNIT_DIR` from a temp checkout at
`<tmp>/repos/Hexapod` (lower case, gx10-2's spelling) with a fake `systemctl`
on `$PATH`, and reads the installed copies back. `tests/deploy` is **72 passed**
here; nothing in it reads `$HOME` or this box's unit directory.

**What this changes for `gx10-2`'s worker — three things, none of them urgent,
all of them in that box's own files** (`deploy/gx10-2/` was read here and not
edited):

1. **The overlays must go on spelling their own absolute paths.**
   `units-install` globs `deploy/*.service` **only**; `deploy/gx10-2/*.service`
   is not copied, not rewritten and not installed by it. Those three files keep
   `/home/ryan/repos/Hexapod` in `EnvironmentFile=`, `ExecStartPre=` and
   `Documentation=` as they do today. Nothing to change.
2. **Do not run `make units-install` on `gx10-2` while the overlays are
   linked.** `deploy/gx10-2/README.md` installs them with
   `systemctl --user link /home/ryan/repos/Hexapod/deploy/gx10-2/<unit>`, which
   puts a **symlink into the checkout** at each of those three unit names in
   `~/.config/systemd/user`. The recipe's `cp -v deploy/*.service $(UNIT_DIR)/`
   follows a symlink and writes **through** it: it would overwrite the overlay
   file *in the git checkout* with gx10-1's shared unit (LAN bind address gone,
   Tier A health gate back), and the `sed -i` that follows would then replace
   the link with a regular file, leaving the damage in the checkout and the
   installed unit detached. Demonstrated on two throwaway files rather than
   asserted: `bench/21/partD/symlink_clobber_demo.sh`, output in
   `bench/21/partD/symlink-clobber.txt`. If that box ever wants the target, the
   safe form is `cp --remove-destination` (or `install -m 644`) — a Makefile
   change, and this task did not make it.
3. **`HEXAPOD_REPO` in `deploy/gx10-2/box.env` is not read by any unit.** It is
   defined ("the repo path", with the case difference explained) and referenced
   by none of the three overlays — they spell the path literally. Harmless, but
   it is documentation rather than a knob, and a reader who changes it will
   change nothing.

**And one carry-over from D.1 for that box**, since the overlay is a fork of
this unit and gets none of its edits: `deploy/gx10-2/stt-nemo-speech.service`
still has `TimeoutStopSec=60` and no `ExecStop`, so `gx10-2` — which is the box
actually serving the robot's STT on the remote arm — still pays the full minute
on every stop and still ends `failed (Result: timeout)`. The two lines above
apply unchanged (the engine, the release and the binary are identical); that
box's worker owns the file and the measurement on that box.

**The header text was sharpened**, in all five units in `deploy/`, with the
scope of the rewrite and the symlink hazard — the part of the decision a reader
on the other box needs and task 19's text did not say. Nothing functional
changed in the other four units; `systemd-analyze --user verify` is silent on
all five.

### D.3 The console's jobs listing hides the stamps

**The arithmetic (task 20 D.4).** The nightly window writes one `jobs` row per
(faculty, target date) as its completion stamp — `nightly:<faculty>@<date>`,
and since task 20 `weekly:<faculty>@<sunday>` too
(`mind/src/mind/nightly.py:stamp_name`). 22 faculties a night is **154 rows a
week** against `/api/jobs`'s 1,000-row read; within about six weeks the real
jobs are gone from the listing entirely.

**The change** (`brain/src/brain/console/api.py`):

* `GET /api/jobs` **excludes** keys with the `nightly:` and `weekly:` prefixes
  by default (`STAMP_PREFIXES`).
* `GET /api/jobs?stamps=1` includes them. `stamps=0|false|no|off` is the
  default spelled out; anything else is a 422 with the offending value, the way
  `?limit=` already behaves.
* The response gains `stamps` (what was asked for), `stamps_hidden` (how many
  the read skipped) and `limit` (`MAX_LIMIT`, which the route always applied
  and never reported). The `jobs` array and `scheduler` object are unchanged.
* **The row cap counts after the filter.** A filter applied to the first 1,000
  rows would still show nothing but stamps once there are 1,000 of them, so the
  read pages the table in key order (`WHERE key > <last>`, `key asc`,
  `JOBS_SCAN_PAGE = 1000`) and keeps only what survives, stopping at
  `MAX_LIMIT` kept rows, the first short page, or `JOBS_SCAN_MAX = 50,000` rows
  read. One extra store read per 1,000 stamps; the store's `where` grammar has
  no `NOT LIKE` and this route does not add one to it.

**The console** (`console/index.html`, the Ledgers view's jobs card): a
`stamps` select beside the existing `name` and `show` filters — `hidden`
(default) / `shown` — which is the only thing that puts `?stamps=1` on the
request, and the card's note line now reads `N of M job(s) · K stamp(s)
hidden`, so the rows that are not shown are still counted where they were
dropped.

**The contract**: `docs/contracts/console-api.md`'s route row is now
`GET /api/jobs?stamps=`, with an additive bullet in the integrations notes that
states the default, the flag, the two response fields and that the cap counts
after the filter.

**Tests** (`tests/contract/test_console_api.py`, additive — 70 → **73 passed**):

* `test_the_jobs_listing_hides_the_nightly_and_weekly_stamps_by_default` — four
  nights of stamps plus a weekly one seeded beside the fixture's real `digest`
  job; the default listing is `["digest"]` and `stamps_hidden` equals what was
  written.
* `test_the_stamps_flag_puts_them_back` — `?stamps=1` returns all of them,
  `?stamps=0` returns one, `?stamps=maybe` is a 422.
* `test_the_jobs_row_cap_counts_after_the_stamp_filter` — 1,078 stamp rows and
  a real job keyed `zz_real_job`, which sorts *after* every `nightly:`/`weekly:`
  key and so is exactly the row a cap-before-filter read would lose; it is in
  the default listing, and `?stamps=1` is still capped at `MAX_LIMIT` rows.

`tests/contract/test_console_spa.py` (17 passed) is unchanged and still holds:
the SPA calls no route outside the contract and the bundle stays under its size
caps.

### Part D files

| file | change |
|---|---|
| `deploy/stt-nemo-speech.service` | D.1: `ExecStop=-/bin/kill -INT $MAINPID`, `TimeoutStopSec=60`→`10`, the `THE STOP` header block with the three routes and the measurement basis; D.2 header text |
| `deploy/brain.service`, `deploy/tier-a-vllm.service`, `deploy/tier-b-vllm.service`, `deploy/tts-qwen3-vc.service` | D.2 header text only (the rewrite's scope and the symlink hazard); no directive changed |
| `bench/21/partD/measure_stt_stop.sh` | D.1's measurement, to be run by the session that owns unit actions |
| `bench/21/partD/symlink_clobber_demo.sh`, `bench/21/partD/symlink-clobber.txt` | D.2's evidence for the `cp`-through-a-link hazard |
| `brain/src/brain/console/api.py` | D.3: `STAMP_PREFIXES`, `_flag`, `_is_stamp`, `_job_rows`, the `/jobs` route |
| `console/index.html` | D.3: the `stamps` toggle and the hidden count |
| `docs/contracts/console-api.md` | D.3: the route row and one additive bullet |
| `tests/deploy/test_unit_barriers.py` | D.1: four additive tests (68 → 72 passed) |
| `tests/contract/test_console_api.py` | D.3: three additive tests (70 → 73 passed) |

`uv run pytest tests/deploy tests/contract/test_console_api.py` → **145
passed** (4.1 s), `tests/contract/test_console_spa.py` → **17 passed**,
`make lint` → `All checks passed!`. `make test` was not run by this part (the
session that owns the brain runs it) and is not claimed here. Nothing under
`bench/21/` is over 5 MB (the two files are a script and 7 lines of output).

## Acceptance

*(Part A: the migration on the live store recorded; the brain warm with the
weekly jobs armed; the eight deadlines as computed. Part B: the marked rows
beside the Pi's lines, all four outcomes seen live, the drain's two ledger
rows. Part C: the window table with sized deadlines, the corpus marks, the
digest.)*

- **Part D: the three items measured or decided and recorded.** D.1 decided and
  written into the unit, with the before/after measurement handed over as
  `bench/21/partD/measure_stt_stop.sh` and its four rows still pending; D.2
  decided, kept, scoped, and written up for `gx10-2`'s worker; D.3 shipped with
  tests and the contract line.
