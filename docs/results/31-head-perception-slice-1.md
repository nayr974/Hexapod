# Task 31 results: head perception, slice 1 — Part A

Brief: `docs/tasks/31-head-perception-slice-1.md`. Specification:
`docs/rules/perception.md` (sections 10 and 13, caveat 8) and
`docs/contracts/store.md`. Box: **gx10-1**.

**Parts B, C, D and E are not done and nothing here claims them.** This file
covers Part A only — ingest, the tick, and the unit — and the open items at the
end are what Part B and Part C inherit.

## Header

| | |
|---|---|
| worked | 2026-09-11 **23:10Z to 23:55Z**, on `gx10-1` |
| repo HEAD at the start | `b4fe00f` "Contracts: proposed gaze and head_pose frames for body protocol v2", working tree clean |
| GX10 | DGX OS / Ubuntu 24.04 aarch64, kernel `6.17.0-1032-nvidia`, NVIDIA GB10, driver `580.173.02`, CUDA `13.0.88` (`nvcc V13.0.88`), `libnvjpeg.so.13.0.1.86` present in `/usr/local/cuda/lib64` |
| python / uv | 3.12.14 under `uv`, workspace `.venv` |
| brain | `brain.service` live throughout on **MainPID 2042735**, `ActiveState=active`, `NRestarts=0`. **Not restarted.** `uv run python -c "import brain.app"` verified before and after |
| robot | camera live; Ryan restarted the Pi app by hand at 2026-09-11T23:02:42Z (results 30). **No restart was issued by this task, by hand or by code.** Every request to the robot in this part was a `GET` of `/camera/latest.jpg` |
| raw output | `bench/31/gx10-1/` — `http-persistence.json`, `decode-probe*.json`, `tick-smoke-8hz-{gpu,cpu}.log`, and the two scripts that produced them |

Files written: `perception/src/perception/ingest_head.py`,
`perception/src/perception/tick.py`, `deploy/perception.service`,
`deploy/perception.env.example`, `tests/rules/test_perception_ingest.py`,
`tests/deploy/test_perception_unit.py`, `bench/31/gx10-1/*`, and two edits
(`perception/pyproject.toml`, `uv.lock`).

## A.1 The connection: **per frame**, measured, not assumed

`bench/31/gx10-1/http_persistence_probe.py`, run 2026-09-11T23:16:57Z. It asks
the endpoint for HTTP/1.1 keep-alive and then reads **the local TCP port of each
request's socket**, because `http.client` silently re-opens a closed connection
and "the second request was served" proves nothing.

```
uv run --no-project python bench/31/gx10-1/http_persistence_probe.py \
    --out bench/31/gx10-1/http-persistence.json
```

| | |
|---|---|
| server | `BaseHTTP/0.6 Python/3.12.12` |
| response version | **HTTP/1.0** |
| `Connection:` header | absent |
| `HTTPResponse.will_close` | **true** |
| request 1 local port | 48602 |
| request 2 local port | **48604** |
| verdict | **per-frame connection** |

Two different local ports for two requests on one `HTTPConnection` object: the
Pi closed after the first. This confirms `docs/results/15-head-link-direct.md`
E.2 ("the Pi's `BaseHTTPServer` is HTTP/1.0 and closes") by measurement rather
than by citation.

`HeadFetcher` therefore opens one connection per frame — **and re-probes on the
first response of every run** rather than hard-coding it, so a future Pi patch
that speaks HTTP/1.1 is picked up without a code change. The live 60 s run below
logged the probe on its first response:

```
head camera: per-frame connection (HTTP/1.0, Server: BaseHTTP/0.6 Python/3.12.12, will_close=True)
```

### The conditional GET, same probe, same minute

| request | `If-None-Match` | status | body | ms |
|---|---|---|---|---|
| 1 | — | 200 | 165,608 B | 13.2 |
| 2 | `"6aa488c3-j6495"` | **304** | **0 B** | **5.3** |

A stale frame costs a 304 with no body, at 40 % of a 200's round trip, and is
never decoded. The ETag is `"<salt>-j<seq>"` exactly as rules 10 says: the salt
is per boot of the Pi app (a salt change means the app restarted underneath the
tick) and `seq` is the hardware encoder's capture counter, which is what makes a
*frozen* camera detectable at all.

## A.2 The decode path: **nvJPEG on the GPU built**, and the CPU fallback's cost

`bench/31/gx10-1/decode_probe.py` drives `perception.ingest_head.probe_decoders`
— the same code the tick uses — over one live 1920×1080 q65 frame
(205,583 B, ETag `"6aa488c3-j6256"`), 5 warm-up decodes then 50 timed.

```
uv run --with nvidia-nvimgcodec-cu13 --with opencv-python-headless \
    python bench/31/gx10-1/decode_probe.py --frame <frame.jpg> \
    --out bench/31/gx10-1/decode-probe.json
```

| binding | device | version | p50 | p95 | built? |
|---|---|---|---|---|---|
| **`nvidia.nvimgcodec`** (nvJPEG) | **GPU** | **0.9.0** (wheel `nvidia-nvimgcodec-cu13` 0.9.0.20) | **2.148 ms** | 2.170 ms | **yes, and it is the path in use** |
| `torchvision.io.decode_jpeg(device="cuda")` | GPU | — | — | — | no: `ModuleNotFoundError: No module named 'torch'` |
| `cv2.imdecode` | CPU | OpenCV **5.0.0** (wheel `opencv-python-headless` 5.0.0.93), 20 threads | **5.654 ms** | 5.841 ms | yes — the recorded fallback |
| `PIL.Image.open+load` | CPU | Pillow **12.3.0** | 3.192 ms | 3.218 ms | yes — last resort, already a brain dependency |

Three configurations were run and all three are kept: with both overlays
(`decode-probe.json`), with only OpenCV (`decode-probe-cpu-only.json`), and with
**no overlay at all** (`decode-probe-no-overlay.json`), which is what the plain
workspace `.venv` can do — only Pillow.

Two things worth having in the record:

* **The GPU output never leaves the device.** `nvimgcodec.Decoder().decode()`
  returns an image whose `buffer_kind` is `STRIDED_DEVICE`, so Part B's detector
  gets a CUDA buffer with no host round trip. That, and not the 3.5 ms saved, is
  the reason to keep this path.
* **`cv2.imdecode`'s number moved and the move is not explained.** The first
  ad-hoc run of it, at 23:15Z on the same frame, read **3.084 ms p50**; every run
  after 23:20Z — three processes, two of them with no CUDA loaded at all — read
  **5.65–5.68 ms p50**, with box load 0.06. Recorded, not attributed. The 5.65
  figure is the reproducible one and is what the table uses.
* `cv2.setNumThreads` is left at OpenCV's default (20 on this box) and
  `PERCEPTION_CV2_THREADS` caps it. A 20-thread decoder beside Tier A and the
  TTS engine is a Part C question, not a Part A one.

**No new dependency was added to the workspace.** `perception/pyproject.toml`
still declares `dependencies = []`, because the workspace `.venv` is the one
`brain.service` runs from and `uv run brain` syncs it on every start — anything
added there lands in a live process's environment at its next restart. The
decoders are probed at runtime and supplied to the deployed unit as a pinned
`uv run --with` overlay. Confirmed after the edit: `cv2` and `nvidia.nvimgcodec`
are both still **absent** from `.venv`, and `import brain.app` still succeeds.

### The decoder is warmed before the loop

The GPU path's first `decode()` creates the CUDA context and cost **543.8 ms**.
`HeadIngest.warmup()` pays that on a 630-byte 16×16 JPEG embedded in the module,
at construction. Before the warm-up existed, the first tick of an 8 s run
carried a 547.6 ms decode and the run recorded one overrun; after it, the 60 s
run below has `decode max 5.171 ms` and **zero** overruns.

## A.3 The tick, live, 60 s at 8 Hz

`bench/31/gx10-1/tick-smoke-8hz-gpu.log`, 2026-09-11T23:40:43Z–23:41:43Z, and
`tick-smoke-8hz-cpu.log`, 23:41:52Z–23:42:52Z. Both with `PERCEPTION_PULL_HZ`
at its default 8. **These are Part A smoke runs, not Part C's measurement** —
no detector, no tracker, no room model, and no arm beside Tier A.

```
uv run --with nvidia-nvimgcodec-cu13==0.9.0.20 \
       --with opencv-python-headless==5.0.0.93 perception-tick --seconds 60
```

| | GPU (nvimgcodec) | CPU (`cv2.imdecode`) |
|---|---|---|
| ticks | 480 | 479 |
| frames in / fresh | 480 / **333** | 479 / 332 |
| in Hz / fresh Hz | **8.000** / **5.550** | 7.983 / 5.533 |
| `fetch` p50 / p95 | 16.53 / 24.02 ms | 16.46 / 24.97 ms |
| `decode` p50 / p95 / max | **3.93 / 4.17 / 5.17 ms** | **6.38 / 8.64 / 14.31 ms** |
| `publish` p50 | 0.003 ms | 0.003 ms |
| **`total` p50 / p95 / max** | **20.45 / 28.14 / 39.42 ms** | 23.12 / 31.72 / 235.91 ms |
| overruns | **0** | 1 |
| faults | none | none |

Read against `docs/rules/perception.md` section 10's "Measured cadence" — the
M2 Mac's SCRFD-1280 CoreML table, p50 total 97 ms with decode 24 ms — the whole
of fetch-plus-decode on this box is **20.4 ms p50**, and the 97 ms gate has
about 76 ms of headroom for Part B's detector and tracker. That is a statement
about Part A only; Part C is what tests it with the detector in the loop.

**The fresh-frame rate is 5.55 fps at an 8 Hz pull**, against results 15 E.2's
6.76 fps at a 15 Hz pull. 147 of 480 responses in the GPU window were 304s.
That is aliasing between a ~8 Hz encoder and an 8 Hz poller, not a fault, and it
is the number Part C should decide the rate against — the brief's ceiling stands
until a measurement says otherwise.

## The fault line, and caveat 8

`docs/rules/perception.md` caveat 8: "A 304 streak looks like presence." The old
service's unchanged branch returned before `assign()` and before
`room_model.tick()`, and `camera_ok` was `dark_s < 15` counting **fetch failures
only** — so a camera frozen on one frame kept everyone present, and on
2026-09-11 the camera was dark about fourteen hours while the app reported
`running, error: null`. The Pi writes no log and `journalctl _PID=<app>` has no
entries, so this fault line is the only thing that will ever date the next
occurrence.

**CORRECTED 2026-09-13T02:52Z — this is WRONG and was inherited three times.**
The Pi app's stdout **is** captured: it lands in the **system** journal under
`reachy-mini-daemon.service` as `daemon_launcher.sh[13629]: …`, because the app is a
**child** whose output is piped to the launcher. `journalctl _PID=<app>` is empty for
exactly that reason, and reading the child's own PID is how the original reading went
wrong. Verified 2026-09-13: 200 matching lines in the system journal, zero in the user
journal. It also prints `rrrobot.camera_pipeline: <sink>: N frames / 10.0s` per sink —
**zero through the 2026-09-12 dead window and 363 in the 24 minutes after recovery**, so
the death signature was recorded all along and unread. Two caveats that make it less
useful than it sounds: the journal is **tmpfs, about 35 hours deep**, and it prints
**BST (+0100)** while our rows are UTC. See results 34, the camera section.


`CameraHealth` has **three** faults and never merges them:

| state | what it is | horizon | ledger row |
|---|---|---|---|
| `dark` | HTTP **503** "no camera frame available" — the app answers, the pipeline has nothing | 15 s continuous | `camera_fault`, `state: "dark"` |
| `frozen` | HTTP **200/304** underneath and the encoder's sequence standing still — a healthy socket serving one dead frame | 15 s without a new ETag | `camera_fault`, `state: "frozen"` |
| `error` | the transport: the link, a timeout, a decode failure | 15 s continuous | `camera_fault`, `state: "error"` |

15 s is re-derived, not carried: it is the horizon RRRobot's `camera_ok` used,
applied here to "no new frame" as well as "no response", so `camera_ok` finally
means what its readers assumed it meant — a new frame within 15 s.
**`camera_ok` is false for a frozen camera**, which it was not before.

`frozen` additionally requires that no dark or error run is in progress. Without
that, a camera going dark is briefly called *frozen* in the one tick between the
two windows elapsing — a fault row naming the wrong fault, which is the exact
confusion this class exists to end. Caught by
`test_the_tick_writes_the_fault_line_and_the_recovery` while it was being
written.

### Caveat 8's consequence: the state, not the log row

Planning's addition — "a frozen frame must age tracks exactly as no frame does"
— is why the fault is a **state on every tick** and not only a row. `FrameSlot`
is what every stage receives on every tick:

```python
FrameSlot(frame, fresh: bool, age_s: float, camera: str,
          camera_ok: bool, dark_s: float, frozen_s: float)
```

There is **no early return anywhere in the loop**. A frozen camera and a dark
camera both reach every stage with `fresh=False` and a real `age_s`, which is
the only shape in which Part B's tracker can age them identically. Pinned by
`test_the_tick_calls_every_stage_on_a_frozen_camera` (161 ticks, 20 s of 304s:
every tick reaches the stage, only the first is `fresh`, the last carries
`camera == "frozen"`, `camera_ok is False`, `age_s >= 15`) and by
`test_the_tick_calls_every_stage_on_a_dark_camera`.

## The ledger rows

`source` is **`perception`**. Verified before anything relied on it, not taken
on trust: the CHECK constraint in `brain/src/brain/store/schema.sql:143-148` has carried
the value since migration 0001 and
`brain/src/brain/store/migrations/0005_ledger_sources.sql:107` re-declares it
when it rebuilds the table. Both assertions, and a real round-trip through a
real `Store`, are in
`test_the_ledger_source_perception_is_a_value_the_live_schema_accepts`.
`writer` is `perception.tick` (`perception.room` stays reserved for Part B's
room writes, per `docs/contracts/store.md`).

Five row shapes, all under `ledger.json`:

| event | when | fields |
|---|---|---|
| `tick_started` | once, at start | `at`, `camera_url`, `pull_hz`, `max_pull_hz`, `connection_mode`, `connection_evidence{http_version, server, will_close, local_ports, ...}`, `decoder{name, device, version, detail}`, `decoder_attempts[]`, `decoder_warmup_ms`, `frozen_after_s`, `dark_after_s`, `restart_after_dark_s`, `restart_armed`, `restart_block_reason` |
| `camera_fault` | every **10 s** while faulted | `state` (`dark`\|`frozen`\|`error`), `since`, `seconds`, `camera_url`, `pull_hz`, `dark_s`, `frozen_s`, `last_fresh_ts`, `last_etag`, `last_seq`, `consecutive`, `http_status`, `error` |
| `camera_recovered` | once, on the transition back | `was`, `since`, `at`, `etag`, `seq` |
| `app_restart_requested` / `app_restart_suppressed` | on the request, and once per distinct suppression **reason** | `requested`, `why`, `at`, `url`, `dark_s`, `status`, `error`, `next_allowed_at` |
| `tick_summary` | every **60 s**, and on stop | `window_s`, `from`, `to`, `ticks`, `frames_in`, `frames_fresh`, `frames_unchanged`, `in_hz`, `fresh_hz`, `pull_hz`, `stages{<stage>: {p50_ms, p95_ms, max_ms, mean_ms, n}}`, `faults{dark, errors, reports, restart_requests, restart_suppressions, overruns}`, `camera`, `camera_ok`, `camera_dark_s`, `camera_frozen_s`, `last_fresh_ts`, `decoder`, `decoder_device`, `connection` |
| `tick_stopped` | once, on stop | `at`, `ticks` |

The per-stage timing fields are the ring's: **`fetch`, `decode`, `publish`,
`total`**, plus one key per Part B stage the moment a stage is attached — the
ring keys by name and a stage that did not run on a tick simply has no key for
it, so adding the detector does not invalidate the window.

A suppressed restart is written **once per distinct reason**, not once per tick,
the same per-transition shape `state.integration.<name>` uses and for the same
reason: `docs/contracts/store.md` rule 2 never prunes `ledger`.

### The store socket is not there, and that is recorded rather than worked around

`GET /health.store_socket` is **null** on this box. `BRAIN_STORE_SOCKET` defaults
to `/run/hexapod/store.sock`, the brain skips the socket when that directory does
not exist, and `deploy/brain.service`'s own closing note says so ("No
/run/hexapod ... perception is a later slice"). So the default sink falls back to
the log, loudly, on the first line:

```
perception: no store socket at /run/hexapod/store.sock ([Errno 2] No such file
or directory); ledger rows go to the log.
```

Nothing is dropped and nothing blocks. **This is the one part of A that is
blocked**: giving the brain a socket is an edit to `deploy/brain.service`
(`RuntimeDirectory=hexapod`, or the socket under `%t`, and both units changed)
plus a brain restart, and the brain is live on PID 2042735 serving Ryan from
this working tree. Not done, not attempted, and `PERCEPTION_STORE_SOCKET` in
`deploy/perception.env.example` is where it gets pointed when it lands.

`StoreSocketLedger` is written and **tested against a real `StoreServer` over a
real unix socket** (`test_the_tick_writes_its_rows_over_the_store_socket`), so
the wire format is proven, not assumed. It speaks the four JSON-line calls
directly rather than importing the brain, so perception keeps no dependency on
`brain` and can run in its own venv on gx10-2 for Part C.4's second arm.
One finding from writing that test, worth keeping: **a client that never closes
hangs `StoreServer.stop()`** — asyncio's `wait_closed()` waits for every live
handler — so `StoreSocketLedger.close()` exists and the tick's `finally` calls it.

## The restart path, and the gate on it

Built as the brief specifies. After **120 s of continuous 503** (not a transport
error) **and** the robot idle **and** the hour's cooldown expired, the tick POSTs
`http://192.168.88.2:8000/api/apps/restart-current-app` once, records it, and
does not ask again for an hour. That is the same command that restored the camera
by hand in 51 s at 2026-09-11T23:02:42Z (results 30).

Conditions are checked in this order, so the **first** thing that stops it is
what gets recorded, and a blocked run still dates the fault the Pi's absent log
cannot:

1. dark ≥ 120 s → 2. robot idle → 3. cooldown expired → 4. **the dev/test gate**.

**Idle** is `StoreIdleProbe`: no `runs` row in `PENDING` or `STREAMING`, and no
assistant `turns` row from the last 120 s whose `speech_outcome` is still null
(migration 0009's annotation, which is the closest the store gets to "nothing
speaking"). With no store socket there is no `StoreIdleProbe`, and the default
is `NeverIdle` — **a restart that cannot be proved safe is not issued**. So on
this box today the path is doubly inert: unarmed, and unable to prove idleness.

### How the dev gate is enforced

`restart_block_reason()` is checked twice — in `consider()`, and again one
statement before the socket is opened in `_issue()`, where it raises
`RestartBlocked` rather than returning. It blocks on either of:

* **`under_test()`** — `PYTEST_CURRENT_TEST` in the environment, *or* `pytest`
  in `sys.modules`, *or* `argv[0]` is a pytest entry point. **No environment
  variable lifts this.** A gate a test can arm is not a gate.
* **`PERCEPTION_ALLOW_APP_RESTART` unset** — outside a test the POST is armed
  only by the deployed unit's env file, which ships it as `0`.

The test:
`tests/rules/test_perception_ingest.py::test_a_test_run_can_never_issue_the_restart_post`.
It sets `PERCEPTION_ALLOW_APP_RESTART=1` **on purpose**, drives the health
object through 300 s of continuous 503 with an always-idle probe, calls
`consider()`, and asserts the recording opener was never called; then calls
`_issue()` directly and asserts `RestartBlocked`. Three supporting tests cover
the path itself with the gate patched out at its own seam and a fake opener:
`test_the_restart_path_fires_once_and_then_holds_off_for_an_hour`,
`test_the_restart_never_fires_while_the_robot_is_busy`,
`test_the_restart_is_disarmed_without_the_env_var`.

**No POST was issued at any point in this task**, by hand or by code. The
task's one restart remains Ryan's at 23:02:42Z.

## The pull-rate ceiling is in code, not in prose

`MAX_PULL_HZ = 8.0` and `Config.from_env` **refuses** a higher value with the
citation in the error text rather than clamping it silently — results 15 E.2's
57.8 → 62.8 ms (+8.6 %) face-inference drift at 15 fps, and the fresh-frame rate
saturating near 6.8 fps whatever the pull rate. Pinned by
`test_the_config_refuses_a_pull_rate_above_what_the_pi_was_measured_tolerating`.
Raising it is a code change with a measurement behind it, not an env file.

## The unit

`deploy/perception.service`, and `deploy/perception.env.example` beside it.
`systemd-analyze --user verify deploy/perception.service` is **silent**.

* `After=network.target brain.service`, and **not** `Requires=`/`BindsTo=`/
  `PartOf=`: a brain that is down must not stop the fault line, since the fault
  line exists for exactly the conditions in which other things are unhealthy —
  and perception must never be able to take the brain down.
* `EnvironmentFile=-/home/ryan/.config/hexapod/perception.env`, the brain unit's
  pattern and for its recorded reason (`.gitignore`'s `.env`/`.env.*` do not
  match a file under `deploy/`).
* `ExecStart=/home/ryan/.local/bin/uv run --with nvidia-nvimgcodec-cu13==0.9.0.20 --with opencv-python-headless==5.0.0.93 perception-tick` — `uv`, the workspace venv, no system Python, and the decoders as a pinned overlay that leaves `.venv` and `uv.lock` alone.
* No readiness barrier, for the reason above. `OOMScoreAdjust=0` (below the
  brain's −100): if the box runs out of memory, perception is the right thing to
  lose.
* Logs to `~/.local/state/hexapod/log/perception.log`, the same `append:` shape
  as every other unit, with the `mkdir` that `make units-install` does.

**Not installed, not enabled, not started.** `make units-install` was
deliberately not run — it would `daemon-reload` and re-copy the live units.
Part C installs and starts it by hand; Part E enables it.
`tests/deploy/test_perception_unit.py` (9 tests) pins all of the above, and
`tests/deploy/test_unit_barriers.py`'s glob-driven tests pass with the new unit
in the directory.

## Tests, lint, and the live tree

* `tests/rules/test_perception_ingest.py` — **27 tests**, all offline; the Pi is
  never contacted (a stub `HTTPConnection`, a clock that only moves when a test
  moves it).
* `tests/deploy/test_perception_unit.py` — **9 tests**.
* `make test` — **3132 passed, 5 skipped, 1 xfailed, 0 failed**, 92.5 s
  (23:49:15Z), on the final tree. Run three times in this task, always
  sequentially and never concurrently, with `pgrep -a pytest` confirmed empty
  before each; the third is the one quoted, and it ran against the tree exactly
  as it stands.

  The first run (23:45:42Z) was **1 failed, 3131 passed**, and the failure is
  worth keeping: the decoder warm-up was added to `HeadIngest.__init__` after
  `tests/rules/test_perception_ingest.py` had last been run on its own, so
  `test_a_304_is_never_decoded_and_a_repeated_etag_is_not_either` counted one
  decode more than it expected. Nothing in the ingest was wrong; the test now
  asserts the warm-up happened and counts from after it. The suite caught the
  change to a constructor that the file's own run predated, which is the
  argument for running it whole.
* `make lint` — `All checks passed!`
* `uv run python -c "import brain.app"` — `import ok`, before and after. The
  brain unit was never restarted: `MainPID=2042735`, `NRestarts=0`,
  `ActiveState=active` throughout.

## What Part A did not do, and what B and C inherit

1. **The store socket.** Perception writes to the log today. Wiring it is a
   brain unit change plus a brain restart; recorded above, not attempted.
2. **`state.room_now` is not written.** Rules 13's `camera_ok` /
   `camera_dark_s` fields are computed and exported on `FrameSlot` and on every
   `tick_summary`, but the row itself is Part B.3's and the brief's "nothing else
   in the loop" is why. Part B attaches a writer as a `Stage`; the camera fields
   it needs are already on the slot.
3. **The seam for Part B.** `perception.tick.Stage` — a `name` and a call taking
   the `FrameSlot`. The ring times it by name automatically, a stage that raises
   costs its own stage and not the loop
   (`test_a_broken_stage_costs_its_own_stage_and_not_the_loop`), and the
   contract it must honour is the one caveat 8 broke: **it is called with
   `fresh=False` on a frozen or dark camera and must age on that call.**
4. **`cv2.imdecode`'s unexplained 3.08 → 5.65 ms.** Recorded above. If Part C
   needs the CPU path it should re-measure rather than quote the faster figure.
5. **The fresh-frame rate at 8 Hz is 5.55 fps, not 6.8.** Part C's rate decision
   should start from this number, and the 8 Hz ceiling stands until a
   measurement moves it.

---

# Task 31 results — Part B.1: the face detector and the identity embedder

Brief: `docs/tasks/31-head-perception-slice-1.md` **Part B.1**. Specification:
`docs/rules/perception.md` **sections 2, 3, 4 and 11**, **section 14** (what is
dropped) and **caveat 3** (the two frame sizes). Box: **gx10-1**.

**B.2, B.3, B.4, B.5, C, D and E are not done and nothing here claims them.**
This section covers the detector, the embedder, the gallery check and the two
re-derived constants.

## Header

| | |
|---|---|
| worked | 2026-09-12 **00:00Z to 00:40Z**, on `gx10-1` |
| repo HEAD at the start | `7c41a90` "Merge remote-tracking branch 'origin/main'", working tree clean |
| GX10 | DGX OS / Ubuntu 24.04 aarch64, kernel `6.17.0-1032-nvidia`, NVIDIA GB10, driver `580.173.02`, CUDA `13.0.88` |
| GPU state during the runs | Tier A's `VLLM::EngineCore` (PID 1731331, container `qwen38-flash`) resident with **84,882 MiB** and **0 % util** — idle, not absent. `nvidia-smi` before each run: `0 %, 11.5 W`; after: `67 %, 62.7 W` |
| brain | `brain.service` live throughout on **MainPID 2089334**, `ActiveState=active`, `NRestarts=0`. **Not restarted.** `uv run python -c "import brain.app"` verified before and after |
| robot | one `GET /camera/latest.jpg` at 00:10:18Z (200, 199,372 B, ETag `"6aa488c3-j31980"`, 21 ms). **No restart was issued, by hand or by code.** Nothing else touched the Pi |
| runtime venv | `~/venvs/perception-faces` — a **separate** venv, see "Why not the workspace venv" below |
| weights | `~/models/hexapod/31/` (outside `bench/`, per CLAUDE.md's 5 MB rule) |
| raw output | `bench/31/gx10-1/` — `faces-bench.json`, `resolution-choice.json`, `embedder-agreement.json`, `scrfd-export-attempt.txt`, `tick-smoke-b1-faces.log`, and the five scripts that produced them |

Files written: `perception/src/perception/{pixel_scale,align,onnx_runtimes,detect_faces,embed_faces,gallery,faces_stage}.py`,
`tests/rules/test_perception_faces.py`, `bench/31/gx10-1/{export_scrfd,export_adaface,bench_faces,bench_resolution_choice,bench_embedder_agreement}.py`
and their JSON, and two edits (`perception/pyproject.toml`, `uv.lock`).

## B.1.0 Why not the workspace venv — the thing that would have broken the brain

`brain/pyproject.toml:15` puts **CPU `onnxruntime`** in the shared workspace
`.venv` for Silero VAD and bge-small, and the brain runs live out of that venv.
`onnxruntime-gpu` installs over the identical `onnxruntime` package directory.
Putting it in the workspace would have broken the live brain's VAD at its next
start — `uv run brain` syncs that venv on every start (worker rules, "Box
facts").

So: a separate venv at `~/venvs/perception-faces`, and `perception` still
declares **no runtime dependencies**, exactly as Part A set up. The `faces`
extra added to `perception/pyproject.toml` names the wheels so the overlay has
one place to be read from; it is locked, **not installed**. Verified after
every edit and after `make lint`'s implicit sync:

```
$ ls .venv/lib/python3.12/site-packages/ | grep -iE "onnxruntime|tensorrt|cuda|opencv|nvidia"
onnxruntime
onnxruntime-1.29.0.dist-info
$ uv run --no-project python -c "import onnxruntime as o; print(o.__version__, o.get_available_providers())"
1.29.0 ['AzureExecutionProvider', 'CPUExecutionProvider']
```

The lock diff is `+154 −1` and the one deletion is `provides-extras = ["gpu",
"cpu"]` becoming `["gpu", "cpu", "faces"]`; no existing pin moved.
**`uv sync --all-extras` in this workspace would now install `onnxruntime-gpu`
over the brain's CPU one.** That hazard is real, it is new, and it is named in
a comment at the extra.

## B.1.1 SCRFD-10GF: the export

### What was asked, and what could not be done

The brief requires "source repo, revision, and the exact export command".
**The torch → ONNX export could not be run on this box.** Two independent
blockers, both recorded in full in `bench/31/gx10-1/scrfd-export-attempt.txt`:

1. **The toolchain.** `detection/scrfd/tools/scrfd2onnx.py` needs the vendored
   mmdet 2.x stack. `deepinsight/insightface` at
   `1480e705287bc5d59f923b46c260ec6e3e4150f6`, Python 3.12.14, aarch64:

   ```
   $ uv pip install --python ~/venvs/scrfd-export-attempt/bin/python -r requirements/runtime.txt
   × Failed to build `mmpycocotools@12.0.3`  →  ModuleNotFoundError: No module named 'numpy'
   $ uv pip install numpy cython setuptools            # then --no-build-isolation
   $ uv pip install --no-build-isolation -r requirements/runtime.txt
   × Failed to build `configspace==0.4.11`
     error in ConfigSpace setup command: 'python_requires' must be a string
     containing valid version specifiers; Invalid specifier: '>=3.5.*'
   ```

2. **The weights.** `detection/scrfd/README.md:130` publishes SCRFD_10G_KPS only
   as `https://1drv.ms/u/s!AswpsDO2toNKqycsF19UbaCWaLWx?e=F6i5Vm`, which
   `curl -sI` shows is a 301 to an interactive OneDrive page. There is no direct
   `.pth` URL for any SCRFD variant in the repo, so even a working mmdet would
   have had no checkpoint to convert.

### What runs instead, and its exact provenance

**InsightFace's own export of the same model.**

| | |
|---|---|
| repo | `https://github.com/deepinsight/insightface` |
| revision read | `1480e705287bc5d59f923b46c260ec6e3e4150f6` (the tree the export attempt ran against) |
| asset URL | `https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip` |
| asset | `releases/download/v0.7/buffalo_l.zip`, sha256 `80ffe37d8a5940d59a7384c201a2a38d4741f2f3c51eef46ebb28218a7b0ca2f`, 288,621,354 B |
| member | `det_10g.onnx` — SCRFD-10GF with the 5 keypoints. sha256 `5838f7fe053675b1c7a08b633df49e7af5495cee0493c7dcf6697200b85b5b91`, 16,923,827 B |
| graph | producer `pytorch 1.6`, opset 11, input `input.1` `[1,3,?,?]` (dynamic H,W), 158 nodes, 9 outputs |

**The export command that produced the two benchmarked graphs:**

```
~/venvs/perception-faces/bin/python bench/31/gx10-1/export_scrfd.py \
    --src ~/models/hexapod/31/buffalo_l/det_10g.onnx \
    --out ~/models/hexapod/31
```

It pins the dynamic H,W, clears the stale 640×640 output shapes the shipped
graph carries (TensorRT's parser trusts declared shapes) and re-runs shape
inference. `onnx` 1.22.0.

| file | input HW | sha256 | bytes |
|---|---|---|---|
| `scrfd_10g_1920x1088.onnx` | 1088×1920 | `ec8afc4040a20507465424855d50fef042845e6eb3fb73c6dd5f3d973d73f787` | 16,924,986 |
| `scrfd_10g_960x544.onnx` | 544×960 | `f0d9462fa84592211cc9de88e2ee99d2bb0d6b750318f4254bc3fd8c85c81dfd` | 16,924,910 |

**The 1920 variant is dropped** (rules 14) and so is YuNet (rules 14); there is
one detector and it is named in the env.

**Why 1088 and 544.** SCRFD's largest stride is 32, so the input must be a
multiple of it. 1920×1080 → 1920×**1088** is 8 rows of pad at scale **1.0**;
960×540 → 960×**544** is 4 rows at scale **0.5**. Aspect is exact in both, so
nothing is stretched — which matters because the yaw ratio is a y-over-x ratio.
The `1280x1280` in rules 11 is the SCRFD-1280 variant's own input, not a
threshold; what is carried from that cell is the *letterbox*.

### Decode correctness, proved before anything was timed

`insightface`'s own smoke image `t1.jpg`
(sha256 `47f682e945b659f93a9e490b9c9c4a2a864abe64dace9e1a2893845ddfd69489`),
six faces:

```
1080p  6 faces; scores [0.877, 0.822, 0.807, 0.793, 0.781, 0.716]
540p   6 faces; scores [0.905, 0.905, 0.889, 0.875, 0.868, 0.862]
boxes agree between the two paths within ~2 px on every corner
```

Landmarks land on eyes, nose and mouth corners, and the yaw ratios track the
head poses (the near-profile face reads 0.24, the tilted one −27° roll). The
anchor decode — every value in stride units from its anchor centre, two anchors
per cell on adjacent rows — is pinned offline by
`test_the_anchor_decode_lands_where_the_anchor_is`.

## B.1.2 AdaFace IR-101 MS1MV2: the export — this one is a real torch → ONNX export

| | |
|---|---|
| repo | `https://huggingface.co/minchul/cvlface_adaface_ir101_ms1mv2` (the AdaFace author's own CVLface release) |
| revision | `afdb94f8190f4cd8ea1467258ce65f1d76033b63` |
| checkpoint | `pretrained_model/model.pt`, sha256 `028f6e6f4c0f1f1c5243b0c5c83b1efed7a6ca974c9494351ae87f0e83aff294`, 261,111,273 B |
| architecture | `models/iresnet/model.py::IR_101`, input `[3,112,112]`, output 512 |
| pre-processing | from that revision's own `config.json` (`color_space: RGB`) and README (`Normalize(mean=[0.5]*3, std=[0.5]*3)`): **RGB, `(x/255 − 0.5)/0.5`**. `BaseModel.__init__` sets `input_color_flip` only for `color_space: BGR`, so no channel flip |

```
~/venvs/perception-faces/bin/python bench/31/gx10-1/export_adaface.py \
    --src ~/models/hexapod/31/adaface_src \
    --out ~/models/hexapod/31
```

torch `2.14.0+cpu`, opset 17. **917 of 917 checkpoint tensors loaded; `missing`
and `unexpected` both empty.**

| file | batch | sha256 | bytes |
|---|---|---|---|
| `adaface_ir101_ms1mv2_b2.onnx` | 2 (the hflip TTA pair) | `9089970f260bdb9e5f6e50e33538353d9098a8116ed80eb5d452a1c8c80d4c70` | 260,695,103 |
| `adaface_ir101_ms1mv2_dyn.onnx` | dynamic | `d51f28b2ecfe5ccb20124f666a6c69a49ed945898209b94ddb32f4068b36a029` | 260,696,026 |

`buffalo_l` also carried InsightFace's actual ArcFace, `w600k_r50.onnx`
(sha256 `4c06341c33c2ca1f86781dab0e829f88ad5b64be9fba56e56bc9ebdefc619e43`).
It is on the box **unused** — see the discrepancy below.

## B.1.3 The brief says ArcFace, the rules file says AdaFace — resolved, not silently

* Brief B.1: "**ArcFace** embeddings for identity".
* Rules 11, "Face embedder": "**AdaFace IR-101 MS1MV2** `models/adaface_ir101.onnx`,
  112×112 **ArcFace-aligned** tiles, 512-d L2-normalized, hflip TTA on, fixed
  batch of 2".

**Implemented: AdaFace IR-101 MS1MV2, on ArcFace-aligned tiles.** The two are
not in conflict once "ArcFace" is read as what rules 11 itself uses it for in
that same sentence — the *alignment*, the canonical 112×112 five-point template.
Rules 3 does the same thing, calling the landmarks "the 5 **ArcFace**
landmarks" while the embedder in the very next section is AdaFace. So the
alignment is ArcFace's and the network is AdaFace's, and both halves of the
brief are satisfied at once.

Where the two documents genuinely disagree, the rules file wins, because the
brief's own Part A preamble names `docs/rules/perception.md` as "**the
specification this slice implements against**".

The alternative reading — a literal ArcFace network — is one line away and
untested for want of a gallery: `w600k_r50.onnx` is downloaded and hashed above,
and the day an enrolment set exists the two can be compared on it.

## B.1.4 TensorRT against the CUDA EP — both from zero, both timed

Neither had ever run on this box for these models. `onnxruntime-gpu` 1.30.0
(cp312 aarch64 manylinux_2_34) and `tensorrt` 11.3.0.99 (cu13) both installed
from PyPI into `~/venvs/perception-faces`.

**`onnxruntime-gpu`'s aarch64 wheel has no `TensorrtExecutionProvider`** —
`ort.get_available_providers()` returns `['CUDAExecutionProvider',
'CPUExecutionProvider']` only. So TensorRT is driven natively through
`tensorrt` + `cuda-python` 13.4.1, not through ORT's TRT EP.

**The CUDA EP needed cuDNN and said so:**

```
[E:onnxruntime] Conv_0: cuDNN is unavailable or disabled for CUDA Execution
Provider: dlopen failed for libcudnn.so: cannot open shared object file
```

There is no cuDNN anywhere on this box (`/usr/lib/aarch64-linux-gnu`,
`/usr/local/cuda/lib64`, `dpkg -l` — nothing). Fixed with
`nvidia-cudnn-cu13==9.26.0.51` (which pulls `nvidia-cublas==13.7.0.27`) and
`LD_LIBRARY_PATH=<site-packages>/nvidia/cudnn/lib:<site-packages>/nvidia/cu13/lib`.
TensorRT needed none of this.

### The command

```
LD_LIBRARY_PATH=$SP/nvidia/cudnn/lib:$SP/nvidia/cu13/lib \
PERCEPTION_TRT_BUILD=1 ~/venvs/perception-faces/bin/python bench/31/gx10-1/bench_faces.py \
    --frame ~/bench-archive/31/frame-b1.jpg \
    --faces-frame ~/bench-archive/31/insightface-t1.jpg \
    --models ~/models/hexapod/31 --out bench/31/gx10-1/faces-bench.json \
    --iters 100 --warmup 10 --pipeline
```
2026-09-12T00:29:50Z → 00:30:14Z. 100 iterations after 10 warm-up.

### The numbers — one inference call, milliseconds

**Device-resident** (input already in device memory, outputs left there: the
deployed shape, because Part A's nvJPEG decode never leaves the GPU):

| model | input | **TensorRT** p50 / p95 | CUDA EP p50 / p95 | TRT speed-up |
|---|---|---|---|---|
| SCRFD-10GF | 1920×1088 | **10.03 / 10.73** | 27.18 / 28.01 | **2.71×** |
| SCRFD-10GF | 960×544 | **3.11 / 3.13** | 6.05 / 6.80 | **1.95×** |
| AdaFace IR-101 | 112×112, batch 2 | **5.72 / 6.34** | 6.95 / 7.05 | **1.21×** |

**Host-in / host-out** (what a naive `session.run(numpy)` costs), same runs:

| model | input | TensorRT p50 | CUDA EP p50 |
|---|---|---|---|
| SCRFD-10GF | 1920×1088 | 11.30 | 27.96 |
| SCRFD-10GF | 960×544 | 3.42 | 6.36 |
| AdaFace IR-101 | 112×112 b2 | 5.78 | 7.00 |

Build cost, first time, from nothing:

| | SCRFD 1920×1088 | SCRFD 960×544 | AdaFace b2 |
|---|---|---|---|
| TensorRT engine build | **12.40 s** | **9.03 s** | **7.84 s** |
| ORT CUDA EP session build | 0.28 s | 0.02 s | 0.17 s |
| engine on disk | 17,464,860 B | 19,474,108 B | 261,242,188 B |

### Kept: **TensorRT**. Recorded: the CUDA EP.

TensorRT is faster at every size and for both models, so it is first in
`perception.onnx_runtimes.RUNTIME_ORDER` and the CUDA EP is the fallback — kept
in the code, not deleted, because a `.plan` is tied to this driver, this
TensorRT version and this GPU architecture, and Part C.4's second box will build
its own.

**No engine is ever built inside the tick.** A 12.4 s build on the first tick
would land squarely in Part C's p95 and max columns. `TensorRTRunner` loads a
serialized plan; building is explicit and offline (`build_engine`), and a
missing plan is a recorded miss that falls through to the CUDA EP — the same
shape as `ingest_head.probe_decoders`.

### One build did fail, and it is a result

**TensorRT 11.3.0.99 has no `BuilderFlag.FP16`.**

```
AttributeError: type object 'tensorrt_bindings.tensorrt.BuilderFlag' has no attribute 'FP16'
$ python -c "import tensorrt as trt; print([x for x in dir(trt.BuilderFlag) if not x.startswith('_')])"
['DEBUG', 'DIRECT_IO', 'DISABLE_COMPILATION_CACHE', ..., 'SPARSE_WEIGHTS', 'STRICT_NANS',
 'STRIP_PLAN', 'TF32', 'VERSION_COMPATIBLE', 'WEIGHT_STREAMING']
```

Networks are strongly typed in TensorRT 11 and precision comes from the ONNX
graph's own dtypes, so an FP16 engine needs an FP16 **export**, not a builder
flag. Not benchmarked, not worked around; the FP32 engine already beats the CUDA
EP 2.71× at 1080p. An FP16 export is a separate change with its own accuracy
check and is listed as open.

## B.1.5 The whole path, and why the default input size is 960×544

`bench/31/gx10-1/bench_resolution_choice.py`, 2026-09-12T00:31:43Z, on
`t1-1920x1080.jpg` (InsightFace's six-face image resized into a real 1920×1080
frame and re-encoded at **JPEG quality 65 — the Pi's own quality**, rules 10;
sha256 `213401fece53f8a1e9e1dc3782ff93112dffdb7b9731906f39fb7eeaa0ef7e0c`,
under `~/bench-archive/31/`). The live head camera showed an empty room every
time it was pulled, which is a fine detector benchmark and a useless identity
one.

**The full `detect` stage** — preprocess + infer + decode + NMS + the gates:

| input | detect stage p50 / p95 | of which host preprocess | of which TRT inference |
|---|---|---|---|
| 1920×1088 | 25.70 / 26.48 ms | **12.95 ms** | 10.03 ms |
| 960×544 | **4.88 / 5.07 ms** | 0.63 ms | 3.11 ms |

**Where the host time goes, and it is not where it looks.** Of the 12.95 ms at
1080p, the resize and the pad are **0.26 ms** and `cv2.dnn.blobFromImage` is
**12.02 ms** — the BGR→RGB swap, the scale and the HWC→CHW transpose over 25 MB
of float32, single-threaded and memory-bound on this ARM core. At 1080p the
host pre-processing costs **more than the TensorRT inference it feeds.**

**What the downscale costs identity: essentially nothing.** The same six faces
embedded twice — once from the 1080p path's landmarks, once from the 540p
path's, both aligning out of the *same* full-resolution frame:

```
cosine per face  [0.9940, 0.9919, 0.9989, 0.9943, 0.9930, 0.9966]
min 0.9919   mean 0.9941        landmarks within 1.7 - 3.7 px
```

That holds *because* alignment cuts the 112×112 tile out of the full-resolution
frame either way — the downscale costs detection resolution, never tile quality.
It is the reason everything is un-letterboxed back to frame coordinates before
anything touches it.

**So the default is `540p`**, 5.3× cheaper for a 0.006 cosine difference against
a 0.4 threshold. `PERCEPTION_DETECT_SIZE=1080p` takes the other path with no
code change, and Part C flips it if the tick budget has room.

**The one cost, recorded so nobody re-discovers it as a bug:** the bbox short
side disagrees between the paths by up to **4.2 %**, so a face sitting exactly
on the 116.7 px floor can cross it on one path and not the other. Absorbing a
boundary flicker is what Part B.2's persistence and the enter/leave hysteresis
(rules 5) are for.

**The identify stage**, TensorRT, six faces in frame:

```
identify (6 faces, align + AdaFace with hflip TTA)   36.9 ms p50
per face                                              6.1 ms
```

So the **embedder, not the detector, sets the cost in a room with people** — one
face is 6.1 ms on top of 4.9 ms of detect; six faces is 36.9 ms on top of the
same 4.9 ms. That is the number Part C needs for its cadence decision, and it is
why the detector and the embedder register as **two** ring stages (`detect` and
`identify`) rather than one, following rules 10's own phase table.

## B.1.6 Embedder correctness

`bench/31/gx10-1/bench_embedder_agreement.py` → `embedder-agreement.json`, six distinct people from `t1.jpg`:

* **512-d, unit norm.** All six norms `1.000000`.
* **TensorRT vs CUDA EP, same tiles: cosine ≥ 0.9999998** on every face
  (`[0.9999998, 0.9999998, 0.9999998, 0.9999998, 0.9999999, 0.9999999]`). The
  runtime change does not move the embedding space, which is what lets the 0.40
  floor be carried rather than re-derived.
* **Six distinct people: off-diagonal cosine max 0.1347, mean 0.0257** — against
  the 0.4 match threshold. The threshold has a wide margin on this box.
* **Same face, 1.5 px landmark jitter: 0.9932.** TTA on vs off: 0.9892.

**hflip TTA is a sum, not a concatenation.** Rules 11 asks for "hflip TTA on,
fixed batch of 2" *and* for "512-d L2-normalized". Those two together exclude
concatenating the tile's and the mirror's embeddings (which would give 1024), so
the pair is summed and re-normalised. The fixed batch of 2 is the tile and its
mirror in one call, which is exactly the shape the engine is built for.

## B.1.7 The enrolment set: **there is none**

Checked 2026-09-12 against `~/.local/share/hexapod/hexapod.db` (read-only):

```
entities: 4 rows — person 2, object 1, place 1
  (1, 'person:ryan',       ..., writer 'bench.11.partD.fixture', 'Ryan',    x/y/z/yaw, conf 0.94)
  (2, 'person:unknown-2',  ..., writer 'bench.11.partD.fixture', 'someone', x/y/z/yaw, conf 0.51)
embeddings: CREATE VIRTUAL TABLE embeddings USING vec0 (
    id INTEGER PRIMARY KEY, embedding FLOAT[384] distance_metric=cosine, ... )
```

Both person rows are **task 11's Part D test fixtures**. `entities` has **no
embedding column at all** (`docs/contracts/store.md`), and the `embeddings` table
is `FLOAT[384]` — `store.md:78` says it holds "`text`, `source_table`,
`source_id`, `embedding` (**bge-small**, 384 floats)", written "only by the
brain's recall module" (`store.md:576`). **A 512-d face vector cannot be stored
there — the width is wrong by construction, not merely unused.**

**So identity is anonymous for this slice**, which is exactly the brief's stated
fallback, and **no enrolment path was invented**. `gallery.load_gallery` reads
`entities` of kind person, finds no vectors, and returns an empty gallery with
that reason attached (`gallery.NO_ENROLMENT`) so the minute summary and the
results say it rather than a silent zero. `Gallery.match` implements the rule
and is tested, because Phase 7 fills it and the rule must already be the rule
when it does.

## B.1.8 Every constant: carried, or re-derived

### Carried — implemented exactly, with the row cited in the code

| constant | value | rules-file row | where |
|---|---|---|---|
| detector score threshold | `0.5` | 11, "Face detector (recommended)" | `detect_faces.SCORE_THRESHOLD` |
| NMS IoU | `0.4` | 11, same row | `detect_faces.NMS_IOU` |
| strides | `8/16/32` | 11, same row | `detect_faces.STRIDES` |
| anchors per cell | `2` | 11, same row | `detect_faces.NUM_ANCHORS` |
| letterbox input | aspect kept, padded, never stretched | 11, same row | `detect_faces.preprocess` |
| eye-line roll | `<= 45°` | 4, "Detection gates" | `align.MAX_EYE_ROLL_DEG` |
| yaw ratio | `<= 0.7` | 4, same row | `align.MAX_YAW_RATIO` |
| yaw-ratio formula | `abs(nose_x − eye_centre_x) / (mouth_y − eye_y)` | 3, "Yaw ratio" | `align.head_pose` |
| gallery match | cosine `>= 0.4` | 2, "Gallery match" | `gallery.MATCH_THRESHOLD` |
| gallery score | mean of top-`3` sims per person | 2, same row | `gallery.SCORE_TOPK` |
| embedding | 512-d, L2-normalised | 11, "Face embedder" | `embed_faces.EMBEDDING_DIM`, `l2_normalise` |
| hflip TTA, fixed batch of 2 | on | 11, same row | `embed_faces.TTA_BATCH` |
| tile | 112×112 ArcFace-aligned | 11, same row | `align.ARCFACE_112_TEMPLATE` |
| motion samples | `>= 4` | 2, "`MIN_BBOX_MOTION_PX`" | `pixel_scale.MIN_BBOX_MOTION_SAMPLES` |

**The two angular gates are carries and that is deliberate.** Rules 4's port
note says "re-derive **the pixel floor** per input resolution" — only the pixel
one is marked, because a roll angle and a ratio of two landmark distances in the
same image are invariant to how many pixels the frame has. The pixel floor is
the one that is not.

### Re-derived — the number derived from, the new number, and why

Both live in `perception/src/perception/pixel_scale.py`, which carries the whole
derivation in its docstring and exports it as data
(`pixel_scale.derivation_record()`), so the ledger and this file quote one
source and the arithmetic can be checked without reading prose.

**The conversion is exact and assumes nothing about faces.** The Pi runs ONE
GStreamer graph: `libcamerasrc` at 2304×1296 (IMX708 wide, HFOV 98°) into three
appsinks, of which the 1920×1080 JPEG branch is one. 2304/1296 and 1920/1080 are
both exactly 16:9, so that branch is a **scale of the whole frame, not a crop** —
the same 98° across fewer pixels:

```
SCALE = 1920 / 2304 = 0.833333
```

| | **`MIN_FACE_PIXELS`** | **`MIN_BBOX_MOTION_PX`** |
|---|---|---|
| rules-file row | 4, "Detection gates" (`presence.py:347`) | 2, "`MIN_BBOX_MOTION_PX`" (`presence.py:421`) |
| port note | "re-derive the pixel floor per input resolution" | "re-derive: pixel value is tied to the 2304-wide frame" |
| **derived from** | **`140.0 px` at 2304×1296** | **`5.0 px` at 2304×1296** |
| **new number** | **`116.667 px`** at 1920×1080 decoded | **`4.167 px`** at 1920×1080 decoded |
| **why the original does not hold** | its recorded reason is *physical* — "Lowered 180→140 so two people standing back from the camera (faces ~180-260 px) don't flicker in/out" (`presence.py:348-351`). A physical reason written in pixels is only valid at the resolution it was measured on, and caveat 3 says so outright: "A 140 px floor means a different physical face size on each path." Porting it would have raised the floor **20 %** — the robot would stop seeing people ~20 % nearer than the rule intends | same form: a bar on how far a real head drifts *in the world*, written in pixels of a 2304-wide frame ("picture frames and other static YuNet hallucinations never cross this bar", `presence.py:1146-1150`) |
| **what it means physically** | a **0.16 m face at about 1.14 m**. Pinhole `f_x = (W/2)/tan(HFOV/2)` = 834.5 px at 1920 and 1001.4 px at 2304 — the same intrinsic the body's own `look_at_image` builds K from (rules 12) — so `1001.4·0.16/140.0 = 1.14 m` and `834.5·0.16/116.7 = 1.14 m`, the same face | about **5.7 mm of real lateral head movement** over the 10 s voting window, at that distance — unchanged from what 5.0 px meant at 2304 |

**The one assumption, named:** the 0.16 m face width. It moves the *distance*
proportionally (0.14 m → 1.00 m, 0.18 m → 1.29 m) and does **not** move the
derived pixel value, which is the width ratio alone.

**What did NOT need a time correction.** `MIN_BBOX_MOTION_PX` is a range over
the identity voting window, which rules 2 carries as `WINDOW_SECONDS = 10.0` — a
duration, not a frame count (rules 3 says the same of the attention window,
"carry as seconds"). A range over a fixed wall-clock window is a physical
quantity; our 8 Hz tick against RRRobot's 4 Hz changes only the sample count,
and 8 Hz clears the `>= 4 samples` requirement sooner, not later.

**Where the gates are applied, and why it is load-bearing.** Both numbers are in
**decoded-frame pixels (1920×1080)**, never in network-input pixels. The
detector runs letterboxed at 1920×1088 or 960×544, so a gate applied in network
space would silently halve on the 960 path and the two resolutions would admit
different people — caveat 3's fault one level down.
`test_the_bbox_floor_is_the_same_at_both_input_sizes` pins it.

**A premise `MIN_BBOX_MOTION_PX` inherits, and who owns it.** The bar only
separates a real head from a picture of one *while the camera is still*. RRRobot
handled a moving camera with a sparse-LK estimate (rules 4, "Camera-motion
compensation", port note "re-derive: the plan's head pose comes from the body"),
and **that re-derivation is Part B.2's, not this one's.** The failure mode is
safe meanwhile — an uncompensated pan validates motion that is really the
camera's, which *admits* a track rather than dropping one — but it is a premise
and it is written down rather than left implicit.

### One rules-file instruction could not be carried out

Rules 2, "Strict entry" carries the 0.40 floor with the note "carry;
**re-measure the 0.40 floor on the new embedder**". **There is no new
embedder** — rules 11 names AdaFace IR-101 MS1MV2 and that is exactly what runs,
from the author's own MS1MV2 weights. What changed is the *runtime*, and a
runtime change can only move numerics: measured, TensorRT and the CUDA EP agree
to cosine ≥ 0.9999998 (B.1.6), so the embedding space is the same one the 0.40
was set in. Re-measuring the floor itself needs a gallery of labelled faces and
this box has none (B.1.7). **Open, for Phase 7's enrolment tool.**

## B.1.9 The three gates are not one gate

Rules 4's own reason column gives them different jobs, and the code follows it:

* **the pixel floor drops the detection** — "so two people standing back from
  the camera don't flicker in/out" is about being *seen at all*;
* **roll and yaw set `identifiable`, not admission** — "purpose is purely to
  keep tracks ALIVE through head turns" (`presence.py:386-389`). A face turned
  past them is still a face and keeps its track; what it must not do is
  contribute an embedding, because a 60° profile warped to a frontal template is
  exactly the garbage vote rules 2's "Inline embed failure" row exists to keep
  out ("no None injection that could flip a known track to unknown_stable").

Both flags are on every detection either way, so Part B.2's tracker sees the
same rows.

## B.1.10 Caveat 8 at the stage seam

`tick.py` calls every stage on every tick — a frozen or dark camera reaches them
with `FrameSlot.fresh=False`. Both new stages honour that by being **called and
doing no inference**: re-running SCRFD on a frame it already saw would burn the
time to produce the same boxes and, far worse, would re-assert those faces as if
newly seen — the exact shape of the fourteen-hour fault. `FaceStage.last`
carries `fresh=False`, the camera state and the age, so B.2's tracker ages on it
exactly as it ages on no frame at all.
`test_a_stale_slot_reaches_both_stages_and_produces_nothing` counts the
detector's calls and asserts it stayed at one across a frozen tick and a dark
one.

## B.1.11 The two stages in the real tick — ten seconds against the live camera

The integration the unit tests cannot make: `FaceStage.stages()` handed to Part
A's `PerceptionTick(stages=...)`, timed by the ring **by name, with no change to
`tick.py`**, against the live head camera.
`bench/31/gx10-1/tick-smoke-b1-faces.log`, 2026-09-12T00:42:11.693Z →
00:42:21.693Z. Nothing was written to the robot: `GET /camera/latest.jpg` at
8 Hz and nothing else. The restart path could not fire (it needs 120 s of
continuous 503 *and* the arming env var; this was 10 s of healthy 200s).

```
ticks 80   frames_in 80 (8.00 Hz)   frames_fresh 57 (5.70 Hz)   unchanged 23
overruns 0   dark 0   errors 0   camera ok

stage      p50      p95      max      n
fetch     19.382   28.378   36.880   80
decode     7.092    7.255    7.273   57
detect     4.887    5.178   21.115   80    <- SCRFD-10GF, 960x544, TensorRT
identify   0.001    0.001    0.001   80    <- empty room: no face to embed
publish    0.004    0.005    0.008   80
total     31.485   41.915   48.780   80
```

Three things this settles:

* **`detect` p50 4.887 ms in the loop matches the 4.88 ms the bench measured
  standing alone**, so nothing about the tick's context costs the detector
  anything. Its 21.1 ms `max` is the first tick, before the frame cache warms.
* **Total tick p50 31.5 ms, p95 41.9 ms, zero overruns** — against Part C's
  97 ms gate, with an empty room. This run used the **cv2 CPU decoder** at
  7.09 ms because the smoke venv has no nvJPEG overlay; the deployed unit's
  nvJPEG path is 2.1 ms (Part A), so the real figure is ~5 ms lower again. Part
  C still has to measure this beside Tier A and with people in frame — at 6.1 ms
  per face, six people would add ~37 ms and land near 70 ms.
* **`frames_fresh` 5.70 Hz** against Part A's 5.55 Hz at the same pull rate,
  and 23 of 80 ticks were stale and reached both stages and produced nothing —
  caveat 8's contract, holding on a live camera and not just in a test.

## Tests, lint, and the live tree

* `tests/rules/test_perception_faces.py` — **32 tests**, all offline and
  model-free: no ONNX opened, no GPU touched, the detector driven through a stub
  runner returning tensors of exactly the graph's shapes. 31 run in the
  workspace venv; `test_the_whole_path_runs_end_to_end_when_cv2_is_there`
  `importorskip`s cv2, which the workspace venv deliberately does not have. All
  **32 pass** when run in `~/venvs/perception-faces`, where cv2 and the real
  runtimes exist.
* `make test` — **3163 passed, 6 skipped, 1 xfailed, 0 failed**, 86.5 s
  (00:38:37Z → 00:40:04Z), on the final tree. Run twice in this part, always
  sequentially and never concurrently, with `pgrep -a pytest` confirmed empty
  before each; the second is the one quoted, and it ran against the tree exactly
  as it stands. (The first, at 00:32:40Z, gave the same counts in 90.3 s but
  predated the `DEFAULT_SIZE` change to `540p` and the `--all-extras` warning
  comment, so it is not the one recorded.)
* `make lint` — `All checks passed!`
* `uv run python -c "import brain.app"` — `brain.app imports OK`, before and
  after, and again after the last edit. **The brain unit was never restarted:
  `MainPID=2089334`, `NRestarts=0`, `ActiveState=active` throughout.**
* Nothing touched session `reachy`. No `pkill`. No `git add`/`commit`/`push`.
  No sudo. The diff is left in the working tree.

## What Part B.1 did not do, and what B.2 and C inherit

1. **The SCRFD torch → ONNX export.** Blocked twice over (B.1.1). If it is ever
   wanted, it needs a mmdet-2.x-capable environment *and* a human to fetch the
   OneDrive checkpoint.
2. **TensorRT FP16.** The builder flag is gone in TensorRT 11 (B.1.4); it needs
   an FP16 ONNX export and its own accuracy check.
3. **Re-measuring the 0.40 strict-entry floor.** Needs a labelled gallery; the
   store has none. Phase 7's.
4. **The frame still round-trips to the host.** Part A's nvJPEG decode leaves
   the frame on the device, but `preprocess` is OpenCV on the host, so it comes
   back. At 540p that is 0.63 ms and does not matter; at 1080p it is 12.95 ms
   and dominates. Closing it needs a device-side resize (CV-CUDA or cupy), which
   is a dependency decision and a later slice's — the numbers are in
   `resolution-choice.json` so the decision has something behind it.
5. **The embedder is one face per call.** A batched-over-faces graph is a real
   optimisation and a real re-export; 6.1 ms per face is the number to beat and
   Part C's tick budget is what says whether it is worth it.
6. **The seam for B.2.** `FaceStage.stages()` returns two callables named
   `detect` and `identify`; `FaceStage.last` is a `FrameFaces` carrying `fresh`,
   `camera`, `age_s`, the frame size, and per-face bbox / landmarks / score /
   pose / `admitted` / `identifiable` / embedding / match — in decoded-frame
   pixels, which is also the shape `faces.json` (B.5) needs.
7. **`MIN_BBOX_MOTION_PX` is derived but not yet used.** The motion guard is
   B.2's; `pixel_scale` holds the number and the premise it rests on.

---

# Task 31 results — Part B.2: the tracker, the persons, and a conflict resolved

## Header

| | |
|---|---|
| box | `gx10-1` (DGX OS 24.04 arm64, GB10), the brain live on it throughout |
| when | 2026-09-12, 01:05Z → 01:12Z |
| against | `docs/rules/perception.md` sections 1, 2, 3, 4, 5, 6, 7 and caveats 4, 8, 9, 10, 13 |
| new code | `perception/src/perception/persistence.py`, `track.py`, `persons.py`, `people.py` (2 739 lines) |
| changed | `perception/src/perception/faces_stage.py` (+16: one `frame` property, below) |
| tests | `tests/rules/test_perception_tracker.py`, **47**, offline and model-free |
| raw | `bench/31/gx10-1/tick-smoke-b2-persons.log`, `b2-derivations.json`, `tick_smoke_b2.py` |
| the robot | `GET /camera/latest.jpg` at 8 Hz and nothing else. No write, no restart, no Pi change, nothing near session `reachy` |

## B.2.0 The brief and the rules file say opposite things, and the rules file wins

**This is the first thing in this part because it changes what the code does,
not how it reads.**

* **The brief**, Part B.2: *"the persistence ramp and decay, admit at 0.35 and
  forget below 0.10 **across two viewpoints**"*.
* **The rules file**, caveat 4, in as many words: *"**People do not ramp.** The
  plan's '+0.25 per sighting' and 'forget below 0.10' are **object** rules; a
  person is set to 1.0 on every sighting and forgotten at **0.05** after
  **60 s** (section 1)."*

Section 1 says it twice more. Its "Linear decay, people" row reads
`persistence -= dt / 60 s`, "**people do not ramp**: every sighting sets
persistence to 1.0"; its "Forget threshold, people" row reads `age > 60 s`
**and** `persistence < 0.05`, "**no viewpoint condition**", with the port note
"carry; note the plan's 'forget below 0.10' is the object number". The rules
file's own **Not found** list names, as things absent from the source
entirely: *"A `person` ramp; a viewpoint condition on `person.leave`"*.

**Resolved in favour of the rules file. The person rules are implemented.**
The precedent is B.1.3's, on this same brief: *"Where the two documents
genuinely disagree, the rules file wins, because the brief's own Part A
preamble names `docs/rules/perception.md` as '**the specification this slice
implements against**'."*

It is also the reading that keeps the brief whole rather than contradicting it.
**The brief's three numbers are all implemented** — `+0.25`, `0.35`, `0.10`,
with their rows cited, in `persistence.py` — **as the object rules they are.**
Nothing in that sentence is discarded; each half is attached to the entity kind
it belongs to.

**What the literal reading would have cost.** The ramp and the 0.10 are nearly
harmless on a person (two sightings to admit is 0.25 s at 8 Hz; 0.10 forgets
3 s earlier than 0.05). The damage is the third clause. *"across two
viewpoints"* gates `person.leave` on a viewpoint counter that **cannot
increment at all on this slice** — so a person who walked out would be held in
`n_present` **forever**, `brain/src/brain/turn/gates.py:804`'s
`solo = n_present <= 1` would never come back, and the floor classifier would
run on every one-on-one turn for the rest of the process's life. That is the
fourteen-hour camera fault's shape one level up, which is why this is settled
loudly.

## B.2.1 Two viewpoints cannot be implemented this slice — and that is hardware, not preference

Section 1's "What counts as a new viewpoint": `bump_head_position()` when the
**LK camera-motion estimate** is `>= 1.0 px`, port note *"re-derive: the plan
uses TF pose, not optical flow"*. **Neither input exists.**

* **No head pose.** Rules 12: *"There is no gaze frame in
  `docs/contracts/body-protocol-v1.md`: sections 3 and 4 list `chat.send`,
  `chat.abort`, `chat.overheard`, `chat.bind` up and twelve frames down,
  **none carrying a face or a head target**"*.
  `docs/contracts/proposals/gaze-frame-v2.md` is a proposal, not a frozen
  contract, and the brief puts gaze out of scope.
* **No optical flow.** `ingest_head` decodes once into a single-slot
  `FrameSlot`; nothing retains the previous frame. An LK estimate means a
  retained frame, two grayscale conversions and 50 tracked points inside a
  budget Part C has not yet measured with people in it.

So the head **does** move — the Pi's Coral tracker pans it closed-loop and the
brain can neither steer nor observe it — and this slice cannot tell.
`persistence.Viewpoints` is frozen at index 0, `is_frozen` is True for the
whole run, and `head_positions_since_seen` is always 0.

**What one viewpoint costs, precisely:**

| | cost |
|---|---|
| people | **nothing.** Section 1 gives `person.leave` no viewpoint condition, so the rule that needed the counter is not a person rule |
| objects | **everything.** `object_should_leave` is unsatisfiable: an object can never be forgotten. No object detector is wired to it (Part D's), and Part D must bring a pose or drop the clause. `test_one_viewpoint_so_object_leave_can_never_fire_this_slice` pins both halves |
| tracks | a head pan forks a track (B.2.4). The fork is repaired by the embedding merge and, since the 2026-07-05 anon ledger, **costs no wake** |

**The seam.** `Viewpoints.bump()` is one method nothing calls. Feed it from a
head-pose delta the day a gaze frame is frozen and every object's counter
starts moving with no other change. Its threshold is already re-derived for the
decoded frame: `VIEWPOINT_SHIFT_PX = 0.833 px`, from 1.0 px at 2304 wide, by
the same exact width ratio `pixel_scale` derived in B.1.

## B.2.2 Every constant carried, with its row cited in the code

| constant | value | rules row | where |
|---|---|---|---|
| voting window | `10.0 s` | 2, "Voting window" | `track.WINDOW_SECONDS` |
| strict entry | `age >= 2.0 s`, share `>= 0.70`, mean cos `>= 0.40` | 2, "Strict entry" | `track.KNOWN_MIN_AGE_S`, `LABEL_AGREEMENT`, `LABEL_MIN_MEAN_CONF` |
| hysteresis hold, same label only | `0.50` / `0.30` | 2, "Hysteresis hold" | `track.LABEL_AGREEMENT_HOLD`, `LABEL_MIN_MEAN_CONF_HOLD` |
| unknown-stable | `3.0 s` at none-share `0.70` | 2, "Unknown-stable" | `track.UNKNOWN_STABLE_SECONDS` |
| motion guard | `unknown_stable` demoted without motion; **`known` never demoted** | 2, "Motion-validated guard" | `track.Track.recompute` |
| no `None` vote on an embed failure | — | 2, "Inline embed failure" | `track.TrackManager._apply` |
| attention | median yaw `<= 0.35`, hysteresis `+0.12`, window **1.5 s**, `>= 2` samples | 3, all four rows | `track.ATTENTION_*` |
| velocity prediction | mean of `<= 3` deltas, capped at one bbox short side | 4, "Velocity prediction" | `track.Track.predict` |
| Phase 2 | dead `< 30 s`, IoU `>= 0.2`, known also needs cos `>= 0.40` | 4, "Phase 2" | `track.RESURRECT_*` |
| Phase 3 NMS | `> 0.4` on a matched track drops; on an unmatched one absorbs | 4, "Phase 3" | `track.NEW_TRACK_NMS_IOU` |
| Phase 4 ageing | `4.0 s` of misses | 4, "Phase 4" | `track.TRACK_TTL_S` |
| graveyard purge | `max(30, 300) s` | 4, "Graveyard purge" | `track.GRAVEYARD_PURGE_S` |
| identity merge | newest dead track, same label, `< 300 s`, older `first_seen` wins | 4, "Identity merge" | `track.IDENTITY_MERGE_WINDOW_S` |
| embedding merge | cos `>= 0.5`, orphan or dead `< 120 s`, **concurrent-detection exclusion** | 4, "Embedding merge" | `track.EMBEDDING_MERGE_*` |
| person sighting | **set to 1.0**, no ramp | 1, "Linear decay, people" | `persistence.sight_person` |
| person forget | `< 0.05`, **no viewpoint clause** | 1, "Forget threshold, people" | `persistence.person_should_leave` |
| in-view grace | `4.0 s` | 1, "In-view grace" | `persistence.IN_VIEW_GRACE_S` |
| object ramp / admit / forget / viewpoints | `0.25` / `0.35` / `0.10` / `2` | 1, four object rows | `persistence.OBJECT_*` |
| `ANON_THETA` | `0.48` **untuned seed**, bracket `0.38–0.5` | 5, "`ANON_THETA`" | `persons.ANON_THETA` |
| `ANON_THETA_PRE` | `θ − 0.08 = 0.40` | 5, "`ANON_THETA_PRE`" | `persons.ANON_THETA_PRE_OFFSET` |
| ledger hysteresis | matched within `1.5 s` preferred at `θ − 0.05` | 5, "Hysteresis" | `persons.ANON_HYSTERESIS_*` |
| absorb | learn at cos `>= 0.6`, bank `K = 12`, one per bucket, evict most redundant | 5, "Absorb" | `persons.ABSORB_MIN_COS`, `K_PROTOTYPES` |
| mint | `8` hits in `5.0 s`, provisional dropped after `10 s`, **the id survives** | 5, "Mint" | `persons.MINT_*`, `PROV_TTL_S` |
| consolidate / decay | every `60 s`, `>= 3` pairs at `0.6`, drop unseen `14 d` | 5, "Consolidate and decay" | `persons.CONSOLIDATE_*`, `TTL_DAYS` |
| dwell | gap `> 5.0 s` restarts, `> 3600 s` clears `wake_fired` | 5, "Dwell" | `persons.DWELL_CONTINUOUS_GAP_S`, `ABSENT_RESET_S` |
| one wake per person | `20 s` dwell, live tokens only | 5, "One wake per person" | `persons.ANON_WAKE_DWELL_S` |
| room keying | `id:<name>` → `anon:<pid>` → `tr:<track_id>`, churn migrates the row | 5, "Room-model keying" | `people.entity_key`, `PeopleModel._bind` |
| enter / leave hysteresis | `3.0 s` / `12.0 s`, re-enter cancels, re-enter `< 600 s` is `reappear` | 5, "Enter/leave hysteresis" | `people.PERSON_ENTER_STABLE_S`, `PERSON_LEAVE_HOLD_S`, `PERSON_ENTER_REFRACTORY_S` |
| identity linger, tri-state | `600.0 s`, present / uncertain / absent-omitted | 6, both rows | `people.IDENTITY_LINGER_S`, `identity_states` |
| re-greet | `300 s` | 7, "`arrival:<name>`" | `people.REGREET_AFTER_SECONDS` |
| event queue cap | `500`, drop oldest | 7, "Event queue cap" | `people.EVENT_QUEUE_CAP` |
| the four ROOM.md types | at most 5 in 60 s | 7, "The four event types" | `people.ROOM_EVENT_TYPES` |

`test_every_carried_constant_is_the_carried_value` reads twenty of them back in
one assertion block, so a future edit that "tidies" one fails a rules test.

**`ANON_THETA` is a seed and is labelled as one at runtime**, not only in a
comment: `AnonLedger.describe()["theta_is"]` says *"an UNTUNED SEED … Tuning
needs labelled faces; this box has none"*, and it lands in every bench log.
Caveat 13: *"`ANON_THETA = 0.48` was never tuned"* — the 2026-07-05 session
scheduled "after ~1h" never posted a value. It cannot be tuned here either:
tuning θ means picking an operating point on a same-person/different-person
cosine distribution, which needs **labelled** faces, and B.1.7 established the
store has none. **Open, for the same enrolment tool B.1 left it to.**

## B.2.3 Every constant re-derived — derived from, new number, why the original fails

All five are data as well as prose: `bench/31/gx10-1/b2-derivations.json`, from
`persistence.derivation_record()` and `track.derivation_record()`.

### `PERSON_TTL_S`: **60 s → 30 s**

Port note: *"carry the shape; **re-derive 60 s against the plan's departure
latency**"*. The source's own comment gives the cost and no benefit:

> "Person decay is gentler — the face tracker upstream already debounces …
> Raised 30→60s (2026-06-18). ⚠️ **This delays person.leave / departure-event
> routing … by up to ~30s**"

**The plan's departure latency is not prose, it is a consumer.**
`brain/src/brain/turn/gates.py:481` computes `n_present = people + unknowns`
and `:804` sets `solo = n_present <= 1`. A person who has left but is still
held keeps `n_present >= 2`, which **withholds the solo bypass** and runs the
floor classifier instead — *"about 0.8 s when it does run"*
(`REWRITE-PLAN.md` §7, the Phase 2 gate). Every second of over-hold is a second
in which a genuinely one-on-one turn pays 0.8 s of TTFT it does not owe.

**The floor on the value is the shortest absence that must not be called a
departure, and the rules file already names it** — section 4's Phase 4 reason:
*"Resurrection (**30s bbox** / 300s identity) still covers legitimate brief
absences"*. An absence shorter than the 30 s graveyard window is re-linked to
the same track and needs no departure at all. So a 30 s person TTL declares the
departure at exactly the moment the tracker stops covering the absence itself,
and the carried 12 s leave hold — cancelled by a re-enter — covers the
boundary:

```
last sighting ─4.0s─> track dies ─30s─> leave declared ─12s─> person.leave
                                                                at 42 s
                    (RRRobot: 4.0 + 60 + 12 = 72 s)
```

Thirty seconds of spurious `n_present >= 2` removed per departure. It is also
exactly the value the 2026-06-18 commit raised *from*, and the one thing that
raise bought — "gentler" — is already bought three times over by `TRACK_TTL_S`,
the graveyard and the leave hold.

### `OBJECT_TTL_S`: **300 s → 60 s**

Port note: *"re-derive: the reason is 'stationary robot', which the hexapod is
not"*. The reason in full: *"Raised 60→300s (2026-06-18): **the robot is
stationary in a mostly-static room**, so a remembered object is almost
certainly still where it was — a long memory is honest"*. Every word is a
premise about a robot bolted to a desk; `REWRITE-PLAN.md` Phase 6's gate is
"the robot walks to a named place in the map … and the room model survives a
translation".

**Why the raise does not survive the move.** What decays is not the object's
existence but the usefulness of what is remembered, and what is remembered is
**robot-relative**: rules 13, *"today's bearing is robot-relative and
stationary-only"*; rules 9's off-camera recall prints it as a direction phrase
under the identical premise, *"The robot is stationary, so these directions
stay valid while the object is out of frame"*. Once the base moves, 300 s is
not a long honest memory, it is five minutes of confidently wrong directions.

**So the value reverts to the one the raise replaced.** That is the minimal
defensible act — undo the change whose sole recorded reason is false here — and
not an invented number. **It could not be measured**: no base, no body pose
feed, no object detector, nothing to measure a displacement against. **And it
becomes honest again at 300 s the moment an entity carries a map-frame
position** (`REWRITE-PLAN.md` Phase 4, "Spatial in the map frame from the
start"), which is the spatial slice's to restore, with a measurement behind it.
Nothing reads this constant today; it is derived here because the brief asked
and because it belongs beside the person rules it is so easily confused with.

### `IOU_MATCH`: **0.2 → 0.5** — and `RESURRECT_IOU` deliberately **stays 0.2**

Caveat 9: *"`IOU_MATCH`'s reason cites '500 ms ticks'; the tick is 250 ms."*
Ours is **125 ms**. The gate is on how far a face may move *between ticks*, so
it is a gate on head **speed** wearing a tick's clothing. For equal boxes
`IoU = (s − d)/(s + d)`, so a threshold `t` tolerates `d = s(1−t)/(1+t)`:

| threshold | tolerated offset | at which tick | head speed |
|---|---|---|---|
| `0.2` | `0.667` bbox sides | 250 ms (what ran) | 2.67 sides/s |
| **`0.5`** | **`0.333`** | **125 ms (ours)** | **2.67 sides/s** |
| `0.714` | `0.167` | 125 ms, scaled from the *reason's* 500 ms | 1.33 sides/s |

Caveat 9 leaves two readings. (a) the **reason** is authoritative → 0.714.
(b) the **value** is authoritative — 0.2 ran at 250 ms and was not observed to
fail → 0.5. **Taken: 0.5**, for a reason (a) does not account for: the
tolerated displacement is not all head motion, a share is detector bbox jitter,
and **jitter does not shrink when the tick does**. Scaling the whole budget by
the tick rate implicitly scales the jitter allowance too, which over-tightens.
0.5 preserves exactly the physical head speed the deployed system tolerated,
satisfies the stale reason with room to spare, and still leaves a third of a
bbox side of jitter budget — an order of magnitude more than SCRFD's centre
noise. **And the error is asymmetric in our favour**: too strict forks a track,
which the embedding merge repairs and which now costs no wake (B.2.4); too
lenient hands one person's track to another person's face, the failure section
4 names outright.

**`RESURRECT_IOU` stays 0.2, and that split is the point.** The rules file
shows one number in two rows and records one reason for it — *"lenient enough
to tolerate head motion **between ticks**"* — which describes only Phase 1.
Phase 2 compares a detection against a bbox that may be **thirty seconds old**,
and thirty seconds is thirty seconds at any tick rate. Carrying 0.5 into it
would have been the arithmetic ported past its premise, and strictly harmful:
it would refuse to resurrect a person who stepped out and came back a pace to
the left, forcing a fresh track and a fresh `person.enter`.

### `ASSIGN_COMBINED_THRESHOLD`: **0.3 → 0.3, derived rather than ported**

Port note *"re-derive weights"*; caveat 14 lists the value among those with "no
recorded reason". The threshold's real job is its two edges: cosine alone
matches at `T/β`, IoU alone at `T/α`. The rules file already fixes the cosine
at which two crops *in the same lighting and pose context* are one person —
`EMBEDDING_MERGE_THRESHOLD = 0.5`, chosen *"conservative (above gallery
MATCH_THRESHOLD) because both embeddings come from real face crops in the same
lighting / pose context"*. A pair the **merge** would join afterwards must be
joined by the **live** association first, or the tick pays section 4's
complaint: *"a fresh track gets forked (and absorbed later by embedding-merge
— but the brief fork still costs a wake cycle)"*. So

```
T = β × EMBEDDING_MERGE_THRESHOLD = 0.6 × 0.5 = 0.30
```

— the same number, now tied to two constants that are themselves carries.

### `ASSIGN_ALPHA_IOU` / `ASSIGN_BETA_EMBEDDING`: **0.4 / 0.6 → 0.4 / 0.6**, with the missing reason supplied

The cosine term is a property of two crops and is untouched by how often we
look. The IoU term is not: at 125 ms a real head moves half as far between
ticks, so **same-person IoU rises while different-person IoU is unchanged** —
the IoU term becomes *more* discriminative at 8 Hz, not less. **Our change
therefore gives no argument for moving weight off the cosine**, and there is a
standing argument against it that section 4 states outright: *"a DIFFERENT
person standing where a known track died must NOT inherit its identity
history"*. `β > α` is that rule in arithmetic.

**Open, and named:** a data fit of the pair needs labelled associations with
**two people in frame** — Part C.3's third recorded sequence, which does not
exist yet. The empty room B.1 measured cannot produce one.

### Camera-motion compensation: **sparse 50-point LK → identity**

Port note: *"re-derive: the plan's head pose comes from the body, and the frame
is decoded once"*. **Both halves come back negative** (B.2.1): no pose in the
contract, no retained previous frame.

**What that costs is small and known, and one line of it has expired.**
Section 4 records the failure the LK pass prevents: *"an orphan track at the
user's previous position can't IoU-match … a fresh track gets forked (and
absorbed later by embedding-merge — **but the brief fork still costs a wake
cycle**)"*. Read the parenthesis: the repair already exists here (the embedding
merge, carried), and the cost it complains about — the wake — **was removed by
a later change this slice also carries.** Section 5, 2026-07-05: the ledger is
keyed on embeddings, *"track ids appear nowhere in it"*, and the wake fires
once per **person**. A forked track re-assigns to the same pid on its first
embedded frame and fires nothing.

What is left: through a head pan tracks fork and re-merge; `person.enter` is
protected by the 3.0 s enter hold and the re-enter path, and `n_present` can
read high for a fraction of a second. **That is the price of one viewpoint.**

**And B.1's open premise is settled here.** `pixel_scale.MIN_BBOX_MOTION_PX`'s
docstring left it to this part: with no compensation a head pan moves every
bbox and validates motion that is really the camera's. **Left as-is,
deliberately** — the direction is safe (it only ever promotes `identifying` to
`unknown_stable`, never drops a track) and a picture on a wall validated this
way still votes `None` forever and never becomes a person.

**`MIN_BBOX_MOTION_PX` itself was not re-derived again.** The brief: *"already
re-derived in `pixel_scale.py` (4.167 px @1920×1080) — use that module"*.
`track.py` imports it; `test_the_bbox_motion_bar_comes_from_pixel_scale_and_is_not_re_derived_again`
asserts it is the same object.

## B.2.4 One change to B.1's code, and one bug the live run caught

**`FaceStage.frame` (+16 lines).** `persons.prototype_bucket` buckets a
prototype bank by (brightness, yaw, roll) and brightness is a property of the
crop, not of the detection. `detect_stage` has already paid the device-to-host
copy, so reading a bbox's mean luma costs a slice and a mean. The property
returns **None on a stale tick** — no new crop to measure, and a prototype must
never be re-learned from a frame it was already learned from (caveat 8).

**The bucket edges are cited, not invented.** Section 5 records the mechanism
("one per (brightness, yaw, roll) bucket") and not the edges. Rather than
invent three sets of numbers, each axis is cut at boundaries the rules file
states elsewhere: brightness at rules 1's lighting classes (`0.30` / `0.65`),
yaw at rules 3's stated scale (`0.3` ≈ 30°, `0.5` ≈ 45°), roll at thirds of the
carried 45° eye-line gate.

**The bug, recorded because the tests could not have caught it.** The first
live run (01:07:45Z) produced a healthy track and **zero** anonymous persons.
`PersonsStage` read `self._clock()` in each of its two stages, and matched
`track.last_embedded` — stamped in `assign` — against `now` in `update`. Two
monotonic readings a few hundred microseconds apart are never equal, so the
ledger got an empty observation list on every tick and `n_present` read 0 with
a person in frame. Fixed by taking **one** clock reading per tick in
`assign_stage` and reusing it; the comment at the fix says so. Unit tests
passed either side of it, because a stub clock returning a constant made the
two readings equal. **The twenty-second smoke against the live camera is what
found it**, which is why it is in the loop and not only in the test suite.

## B.2.5 One rule deliberately not carried verbatim, and why

Section 5, "Occupancy": `unknown_count = len(live_tokens)`.
`AnonLedger.unknown_count` carries that **verbatim**. `PeopleModel.unknowns`
does not: it counts unnamed entities **in view**. Two reasons, both ours:

* **The token set is instantaneous and our tick is not.** A live token exists
  only for a face embedded on *that* tick. RRRobot could read it directly
  because its unchanged branch returned early and never ticked the room model
  (caveat 8) — it only ever sampled fresh ticks. We tick on **every** tick by
  design, and **62 of 200** in the live run were stale. A token count would
  flap 1, 0, 1 several times a second under `solo = n_present <= 1`.
* **A face turned past the yaw gate is not embedded**, so a person looking away
  holds no token while their track is perfectly alive.

The smoothing is not invented either: it is rules 1's **in-view grace**, "4.0 s
since last sighting = currently in view", the row that exists for this
question. And the fragment problem the token count solved is already solved
upstream by the entity keying: once a pid exists, every fragment of one person
is one row. `test_occupancy_does_not_flap_across_a_stale_tick` pins it.

**Caveat 10 is fixed in passing.** *"The embedding-merge history 'cap' is a
no-op … keeps the whole concatenation."* Here the vote history is pruned by
`WINDOW_SECONDS` on every `recompute`, so a merged history is bounded by the
10 s window by construction and there is no cap to be a no-op.

## B.2.6 The four stages in the real tick — twenty-five seconds against the live camera, with a person in it

`FaceStage.stages()` + `PersonsStage.stages()` handed to Part A's
`PerceptionTick(stages=...)`, timed by the ring **by name, with no change to
`tick.py`**. `bench/31/gx10-1/tick-smoke-b2-persons.log`,
2026-09-12T01:09:37.386Z → 01:10:02.387Z.

```
ticks 200  frames_in 200 (8.00 Hz)  frames_fresh 138 (5.52 Hz)  unchanged 62
overruns 0   dark 0   errors 0   camera ok

stage       p50      p95      max      n
fetch     17.599   28.844   49.916   200
decode     6.518    6.729    7.031   138
detect     5.107    9.327   23.055   200   SCRFD-10GF 960x544, TensorRT
identify   6.370   12.095   15.416   200   one face, AdaFace IR-101, TensorRT
assign     0.073    0.096    0.232   200   <- B.2, the four phases + merges
update     0.189    0.307    0.498   200   <- B.2, votes, attention, ledger, room
publish    0.003    0.007    0.010   200
total     36.152   49.955   69.495   200
```

**The two new stages cost 0.26 ms p50 and 0.40 ms p95 together** — 0.7 % of the
tick, against a `detect`+`identify` pair that is 11.5 ms. The tracker is not
where this budget goes and will not be. Total **p50 36.2 ms, p95 50.0 ms, zero
overruns**, against Part C's 97 ms gate, **with a person in frame** — which is
the condition B.1's empty-room 31.5 ms could not test. This run used the cv2
CPU decoder at 6.5 ms because the smoke venv has no nvJPEG overlay; the
deployed unit's nvJPEG path is 2.1 ms (Part A).

**And the behaviour, which is the actual result:**

| | |
|---|---|
| tracks | **1 born, 0 died, 0 forks** across 25 s and 138 fresh frames |
| status | `unknown_stable`, `motion_validated: true` — correct: the gallery is empty (B.1.7) so every vote is `None` |
| person | **1 minted**, pid `d67492`, **6 prototypes** across distinct (brightness, yaw, roll) buckets, 129 assignments, 129 absorbs |
| `person.enter` | once, at **+3.078 s** — the carried 3.0 s unknown-enter hold plus one tick |
| wake | **exactly one**, `unknown:d67492:dwell` at dwell **20.106 s**, `wake_fired` set, `take_wakes()` drains it once |
| room | `n_present: 1`, `unknowns: 1`, `names: []`, no flap across 62 stale ticks |

That is section 5's whole chain — mint, dwell, one wake per person — running on
a real face, and the id `d67492` is the provisional id the cluster was born
with, unchanged across the mint boundary, exactly as the rule requires.

## B.2.7 Tests, lint, and the live tree

* `tests/rules/test_perception_tracker.py` — **47 tests**, all offline and
  model-free: no ONNX opened, no GPU touched, no camera polled. Detections are
  built with the real `Detection` / `Pose` / `Face` types so the seam B.1
  published is the seam tested; embeddings are 8-d unit vectors.
* `make test` — **3210 passed, 6 skipped, 1 xfailed, 0 failed**, 92.87 s
  (01:10:13Z → 01:11:46Z). Run **once**, alone, with `pgrep -a pytest`
  confirmed empty first.
* `make lint` — `All checks passed!`
* `uv run python -c "import brain.app"` — OK, and `onnxruntime 1.29.0` with
  `['AzureExecutionProvider', 'CPUExecutionProvider']` — **CPU only**. No
  dependency was added: `persistence`, `track`, `persons` and `people` import
  numpy (already in the venv) and nothing else.
* **The brain unit was never restarted**: `MainPID=2089334`, `NRestarts=0`,
  `ActiveState=active` throughout.
* Nothing touched session `reachy`. No write to the robot — `GET
  /camera/latest.jpg` at 8 Hz and nothing else. No `pkill`. No sudo. No
  `git add`/`commit`/`push`. The diff is left in the working tree.

## What Part B.2 did not do, and what B.3, C and D inherit

1. **The second viewpoint.** Needs a head-pose frame in the body contract
   (`gaze-frame-v2.md` is a proposal) or a retained previous frame and an LK
   pass with a measured cost. `Viewpoints.bump()` is the seam;
   `VIEWPOINT_SHIFT_PX = 0.833 px` is already derived for it.
2. **`object.leave` cannot fire**, for the same reason. Part D must bring a
   pose or drop the two-viewpoint clause; `OBJECT_TTL_S = 60` is waiting and
   goes back to 300 the day an entity carries a map-frame position.
3. **`ANON_THETA` is an untuned seed.** Needs labelled faces. Phase 7's
   enrolment tool, same blocker as B.1's 0.40 strict-entry floor.
4. **`α` / `β` are unfit.** Needs Part C.3's two-person sequence.
5. **No writes.** `state.room_now`, the `entities` rows, the render and the
   wake transport are B.3's and B.4's; `PersonsStage.snapshot()` and
   `take_wakes()` are the two methods they read, and `people.PeopleModel`
   already computes `names`, `unknowns`, `n_present`, `identity_states` and the
   five-in-sixty-seconds ROOM.md event list.
6. **`scene.lighting_change` has no producer.** The constants are carried
   (rules 1) and no lighting classifier runs; it is in `ROOM_EVENT_TYPES` so
   the set is the rules file's.
7. **The unknown-arrival mood refractory (600 s) is recorded, not
   implemented** — rules 5's port note puts it "on the mind side".

---

# Task 31 results — Part B.3: the room model's writes, and one blocked transport

## Header

| | |
|---|---|
| box | `gx10-1` (DGX OS 24.04 arm64, GB10), the brain live on it throughout (`MainPID=2089334`, `NRestarts=0`) |
| when | 2026-09-12, 01:32Z → 01:39Z |
| against | `docs/rules/perception.md` sections 1, 5, 6, 7, 13 and caveats 8 and 15; `docs/contracts/store.md` |
| new code | `perception/src/perception/room.py` (820 lines) |
| changed | `perception/src/perception/tick.py` (+143/−54: the `set`/`get` legs and one refactor), `people.py` (+26: `PersonEntity.bbox`, `PersonsStage.now`), `deploy/perception.env.example` (the socket path) |
| tests | `tests/rules/test_perception_room.py`, **29**, offline and model-free but for one that runs the brain's own `StoreServer` |
| raw | `bench/31/gx10-1/tick-smoke-b3-room.log`, `tick-smoke-b3-roundtrip.log`, `roundtrip-b3.log`, `tick_smoke_b3.py`, `roundtrip_b3.py` |
| the robot | `GET /camera/latest.jpg` at 8 Hz and nothing else. No write to the Pi, no restart, nothing near session `reachy` |
| the live store | **written**: `state.room_now` and two `entities` rows, through `/run/user/1000/hexapod/store.sock`. That is the slice's point and the brief authorises it; what it means is below |

## B.3.1 The exact fields written, and the evidence that the brain reads those names

`state.room_now`, writer **`perception.room`** (`docs/contracts/store.md`, "`state`
rows the gates read and write": "Writer `perception.room`"). The row the live
store now holds, read back over the socket at 01:37:00.639Z:

```json
{"ts": "2026-09-12T01:37:00.639Z", "camera_ok": true, "people": 0, "unknowns": 1,
 "last_present_ts": "2026-09-12T01:37:00.639Z", "gaze": {}, "names": [],
 "camera_dark_s": 0.0, "camera": "ok", "camera_frozen_s": 0.0,
 "frame_age_s": 0.0, "last_frame_ts": "2026-09-12T01:37:00.620Z",
 "n_present": 1, "identity_states": {},
 "roster": [{"key": "anon:15b0c1", "identity": null, "pid": "15b0c1",
             "status": "unknown_stable", "attentive": true,
             "last_seen": "2026-09-12T01:37:00.639Z", "last_seen_age_s": 0.0,
             "present_s": 55.477, "in_view": true, "entered": true,
             "confidence": 0.0, "persistence": 1.0,
             "bearing_rad": -0.0927, "bearing_deg": -5.31, "frame": "head_camera"}],
 "roster_frame": "head_camera",
 "events": [{"type": "person.enter", "at": "2026-09-12T01:36:08.232Z",
             "key": "anon:15b0c1", "identity": null, "pid": "15b0c1"}],
 "lighting": {"class": "normal", "mean": 0.432}, "writer": "perception.room"}
```

**Every name was read out of the brain, not out of the old service.** The rules
file's section 13 lists what RRRobot's `room_now.json` *lacks* against the
contract; this is the other direction — what the brain's code actually reads
today, with the line:

| field | who reads it, and where | what it decides |
|---|---|---|
| `ts` | `brain/src/brain/turn/gates.py:470` (`presence_decision`), `:489` (`n_present_from`), `brain/src/brain/context/blocks.py:227`, `brain/src/brain/mind_loop/residents.py:131`, `mind/src/mind/vitals.py:177` | freshness, and **only** from here: `store.md` "Freshness is measured from this, never from the row's `updated_at`" |
| `camera_ok` | `gates.py:474`, `blocks.py:229`, `residents.py:136`, `mind/vitals.py:153`, `mind/rhythm.py:371`, `mind/predict.py:158`, `mind/soma.py:427` | the blind branch; the gates fail open on it, the Room block withholds the roster |
| `people` | `gates.py:476`, `:493` via `_count`; `blocks.py:236` via its own `_count` | occupancy. **An integer**: `blocks.py:254-255` returns `0` for a list, so a roster under this key would render a full room as empty |
| `unknowns` | `gates.py:436-441` (`_unknowns`, which also accepts RRRobot's `unknown_count`), `blocks.py:237` | occupancy |
| `last_present_ts` | contract field for the presence gate's grace (`store.md`; `engine.py:469-473`) — no reader in this tree yet | written because the contract names it and the grace needs it |
| `gaze` | `gates.py:496-521` (`gaze_on_robot`), 4 s window, floor weight `FLOOR_W_GAZE = 0.6` | **deliberately `{}`** — see B.3.6 |
| `names` | `gates.py:1514-1521` (`_room_names`), the classifier's context | who the floor gate names |
| `camera_dark_s` | rules 13 and the brief name it; `mind/vitals.py:143-146` records that the row "carries `camera_ok` but no `camera_dark_s`, so the dark clock is soma's own" | soma keeps its own `dark_since`, so this is now available and not yet consumed. Written because the brief asks for it and because the console has no other source |
| `camera`, `camera_frozen_s`, `frame_age_s`, `last_frame_ts`, `n_present`, `identity_states`, `roster`, `roster_frame`, `events`, `lighting`, `writer` | this slice's additions | every brain and mind reader takes the keys it knows and ignores the rest (`gates.read_room` returns the payload whole) |

`n_present` is written as well as `people`/`unknowns` because the brief asks for
it; it is always exactly `people + unknowns`, which is what `gates.n_present_from`
computes for itself.

## B.3.2 Which clock stamps `ts`, and why

**The wall clock of the tick that produced the snapshot.** Never the frame's
receive time, never the row's write time. The reasoning is in `room.py`'s module
docstring in full; the three load-bearing points:

1. **The brain reads `ts` as perception's heartbeat, not the camera's.**
   `mind/src/mind/vitals.py:165-179`, `read_room_sense`, takes `room_now["ts"]`
   and past `ROOM_HEARTBEAT_S` reports **"the room daemon is dead"** — the
   daemon. The camera has its own two fields on the same row. A frame-clocked
   `ts` would make a dark camera and a dead perception process the same
   symptom, which is the fourteen-hour hole of 2026-09-11 restated one layer up.
2. **The snapshot is a live inference even when the camera is not.** Part A's
   tick calls every stage on every tick (caveat 8), so on a dark or frozen
   camera the tracker still ages and the room still decays: `n_present` falling
   to zero is a conclusion drawn *now*. Marking it stale would be a lie about
   fresh work.
3. **The two failures point opposite ways and only one of them is safe.** With
   the wall clock, a blind camera gives a fresh row with `camera_ok: false`, and
   `gates.presence_decision` fails open naming `"camera-dark"` while
   `blocks.render_room` withholds the roster and says why. With the frame clock
   the row goes stale instead, and `gates.n_present_from` (`gates.py:489-492`)
   falls back to **`n_present = 1` — the solo bypass, "respond to everything"** —
   while three people stand in a room the camera can no longer see. Freshness
   and blindness are two facts; they get two fields.

Pinned by `test_ts_is_the_wall_clock_and_keeps_ticking_through_a_dead_camera`
and, as the counterfactual, by
`test_a_frozen_ts_would_have_handed_the_floor_gate_the_solo_bypass`: the same
room, stamped the two ways, read by the real `gates.n_present_from` — `0` with
the wall clock, `1` with the frame clock.

The frame clock is not discarded: `camera_dark_s`, `camera_frozen_s`,
`frame_age_s` and `last_frame_ts` carry it explicitly, so a reader that wants it
has it stated rather than inferred.

*(Note also two different `ts` on one row: the `state` table's own `ts` column is
the row's creation time and `Store.set` never changes it — the live row still
says `2026-09-06T13:03:52.999Z` — while `updated_at` is the write and
`json.ts` is the observation. `gates.read_room` returns `row["json"]`, so the
contract's freshness rule reads the third of the three.)*

## B.3.3 `camera_ok` and a frozen camera — caveat 8, one layer up

`camera_ok` is `ingest_head.CameraHealth.camera_ok`
(`perception/src/perception/ingest_head.py:765-775`), which Part A already
re-derived from RRRobot's fetch-failure-only `dark_s < 15`: it is
`state == "ok"`, and the state is `dark`, `frozen` or `error` on the same 15 s
horizon. So **`camera_ok` is false for a frozen camera**, and `room_now.camera`
names which of the four it is, so nobody has to infer a freeze from a
healthy-looking flag. `camera_frozen_s` carries the seconds separately from
`camera_dark_s` because the two faults have different fixes (a dark camera is
what `restart-current-app` repairs; a frozen one is not).

Two tests pin it on the *written row*, not on the model:
`test_camera_ok_is_false_for_every_blind_state_and_the_row_says_which`
(parametrised over frozen/dark/error, and asserting the brain's own
`blocks.render_room` prints "Blind: the camera is not ok"), and
`test_a_frozen_camera_empties_the_room_in_the_row_as_a_dark_one_does`, which
asserts the two blind states produce the identical `(n_present, camera_ok)`.

## B.3.4 `entities`: the rows, and section 6's tri-state in `confidence`

One row per person the model holds, keyed exactly as the room model keys them
(rules 5: `id:<name>` else `anon:<pid>` else `tr:<track_id>` — the 2026-07-11
phantom-flap fix, so one human is one row across track churn). `kind` `person`,
`source` `head`, `label` the identity or NULL, `last_seen` UTC ISO, `confidence`
the tri-state. Live row, read back:

```json
{"key": "anon:15b0c1", "writer": "perception.room", "kind": "person",
 "label": null, "x": null, "y": null, "z": null, "yaw": -0.0927,
 "frame": "head_camera", "last_seen": "2026-09-12T01:37:00.639Z",
 "confidence": 1.0, "source": "head"}
```

**The tri-state mapping** (rules 6, whose port note is literally "carry into
`entities.confidence`"):

| rules 6 | condition | `confidence` | why that number |
|---|---|---|---|
| `present` | a live entity in the model | the entity's own `persistence` — 1.0 at every sighting (rules 1 + caveat 4), decaying over `PERSON_TTL_S = 30 s`, so ≥ 0.867 anywhere inside the 4 s in-view grace | it *is* the confidence: evidence ageing |
| `uncertain` | "confirmed within 600 s **and** some unresolved track in frame" — `PeopleModel.identity_states`, B.2's | **0.5** (`UNCERTAIN_CONFIDENCE`) | below the one threshold anything in this repo applies to the column (`blocks.py:277`: under 0.6 prints "unsure") and well above zero, because section 6's sentence is "Consumers … must treat `uncertain` as not-absent" |
| absent | omitted by rules 6 | **0.0**, written once on `person.leave` | `entities` is keyed and the contract has **no delete**, so "gone" has to be said in the columns that exist: zero confidence on the last real `last_seen`. A reader ordering by `last_seen` (`assembly.py:195`) ages it out by itself |

A lingering `uncertain` identity with no live entity gets its own row, so a
person the robot should not treat as gone has one. With an empty gallery
(B.1.7) no track reaches `known` on this slice, so that branch is exercised by
test rather than by the camera — but the rule is already the rule.

**No `x`, `y` or `z` is ever written.** `blocks.py:282-305` (`_pose_phrase`)
reads those as **metres in the map frame**; we have no map-frame position, and
writing the camera bearing into them would put a fabricated distance in front of
the model. `yaw` carries the bearing and `frame` says which frame it is in, and
the block correctly renders no position (asserted in
`test_the_brains_room_block_renders_our_row_and_our_entities`).

## B.3.5 The bearing is in the frame itself, because there is no head pose

The brief: "bearing in the identity TF — **we have no head pose, so the identity
TF is the frame itself; say so**". It is said three ways: `roster[].frame` and
`entities.frame` are both the literal string `head_camera`, and the row carries
`roster_frame` once for the whole list.

A bearing is only robot-relative if something knows where the head was pointing.
Body protocol v1 carries no gaze or head-pose frame (rules 12: "There is no gaze
frame in `docs/contracts/body-protocol-v1.md`"), the Pi's Coral tracker moves the
head closed-loop and reports nothing back, and `gaze-frame-v2.md` is a proposal.
So the only frame this slice can honestly name is the camera's own optical frame
at the instant of the frame.

The value is the pinhole model `pixel_scale` already derived from the documented
98° HFOV — the same model the robot's own `look_at_image` uses (rules 12, "Head
command": "K from 98° HFOV"): `θ = atan((cx − W/2) / f_x)`, `f_x = (W/2)/tan(HFOV/2)`.
Zero on the optical axis, +right, and ±49° at the frame edges
(`test_the_bearing_is_zero_on_the_optical_axis_and_signed_right_positive`).

## B.3.6 `gaze` is `{}`, and that is caveat 15 rather than an omission

`store.md` gives `gaze` as `identity -> ISO` and `gates.py:496-521` reads it in a
4 s window at floor weight `0.6`. **Caveat 15 says two incompatible definitions
of "attentive" coexist and this is the one we do not have**: the floor gate was
built against `present_set.json.gaze`, which comes from the *pose worker's*
`at_robot` (±10°, exit debounce 1.2 s) — off by default in RRRobot and not on
this slice at all. What we have is rules 3's yaw-ratio flag, which caveat 5
records as flipping "multiple times per minute on a static person" and which
ROOM.md omits on purpose.

Promoting that flag into `gaze` would change what the live floor gate decides,
off a signal the rules file calls too noisy for the prompt — and task 31 puts
"any change to the brain's gates" **out of scope**. So the map is written empty,
the yaw-ratio flag rides in `roster[].attentive` where a consumer can find it and
decide, and `gates.gaze_on_robot` returns exactly what it returns today
(`test_the_gaze_map_is_empty_so_the_live_floor_gate_is_unchanged`).

## B.3.7 The cadence: on change, and at least every 5 s — not at 8 Hz

The brief is "every tick that changes it and at least every 5 s regardless", and
the whole force of that sentence is in what "changes" means. A bearing and an age
move on **every** tick, so a signature over the whole payload would write at the
full pull rate forever: 8 store writes a second into the live brain, each one
firing the markdown view hook (`brain/src/brain/context/views.py:508`, debounced
at 0.5 s) for a room nobody's decision depends on.

So the write signature is over what a consumer **decides** on: `camera_ok`, the
camera state, `people`, `unknowns`, `names`, `identity_states`, each roster
entry's `(key, identity, attentive, entered, in_view, status)`, the event list,
and the lighting class. Continuous quantities ride along on whatever write
happens and are never the reason for one. Measured, live, 60 s at 8 Hz:

```
ticks 480   state_writes 14 (0.23 Hz)   skipped 466   heartbeats 10
entity_writes 14            wakes 1     write_failures 0
```

One subtlety cost a regression test. Room events stay in the row for 60 s and are
part of the signature; their `at` is B.2's monotonic stamp, converted to
wall-clock ISO for the row. Re-deriving that conversion every tick would flip the
last millisecond on clock drift and write `room_now` at 8 Hz for a whole minute,
so an event is **stamped once and remembered** — pinned by
`test_an_event_in_the_window_does_not_make_the_row_flicker_at_eight_hertz`.

## B.3.8 Lighting: it does fall out cheaply, so it is in

rules 1's last row, carried whole: classes dim `< 0.30`, normal `< 0.65`, bright;
a class change needs **2 consecutive ticks**; `scene.lighting_change` at most
every **45 s**. The class moves on the hysteresis even when the event is
throttled — the throttle withholds the event, not the state.

The cost was the brief's condition, and it is paid: mean luma of the frame
`FaceStage.detect_stage` has *already* decoded and already copied to the host, at
stride 8 (97 k elements rather than 6.2 M). The whole `room` stage — luma,
snapshot, payload, signature, and the store writes on the ticks that write — is
**p50 0.150 ms, p95 0.289 ms** over 480 live ticks. Measured at stride 1 the mean
alone is about 2 ms, which would not have been cheap; the stride is why the
answer is "in" and not "left".

A stale tick measures nothing (caveat 8 at this seam too): a frozen camera must
not re-assert its one frame's brightness as new evidence
(`test_a_frozen_camera_does_not_re_assert_its_one_frames_brightness`).

`scene.lighting_change` is appended into **B.2's own event queue**, so the four
ROOM.md types (rules 7) share one cap and one window — at most 5, within 60 s —
rather than having a second list with a second policy.

## B.3.9 The wakes: decided by B.2, recorded here, **delivered nowhere**

`PersonsStage.take_wakes()` is drained every tick and each wake goes to a
`WakeSink`. The live 60 s run produced exactly one, at 20.1 s dwell, and it is in
the store:

```
28054  2026-09-12T01:34:57.863Z  perception.room  wake
       {"kind": "unknown:333925:dwell", "pid": "333925", "dwell_s": 20.115,
        "delivered": false, "why_not": "no wake transport for a second process"}
```

**This is the blocked item.** Rules 7's port note re-derives RRRobot's
`POST {REACHYD_URL}/v1/wake` to "the store or socket". There is no such path in
this brain today, and the three places it could have been are all negative:

* **No HTTP wake route.** The only router the brain mounts is the console's
  (`brain/src/brain/console/api.py:354-356`, `brain/src/brain/console/__init__.py:117`),
  and its routes are listed at `api.py:360-800`: state, runs, turns, jobs,
  ledger, mind, health, knobs, robot actions (`ROBOT_ACTIONS` at `api.py:116` is
  start/stop/restart/deploy/volume/mute/unmute), voice, speakers, session reset,
  four Phase-4 perception stubs that all raise "unavailable"
  (`api.py:756-780`), and the SSE stream. No wake, no turn injection.
* **The store socket carries four calls and no more.**
  `brain/src/brain/store/server.py:43`: `METHODS = ("get", "set", "append", "query")`.
* **Every wake the brain runs today is an in-process `engine.submit`.**
  `brain/src/brain/mind_loop/loop.py:533` and `:591` are the only submit sites
  outside the voice gateway and the body server
  (`brain/src/brain/gateway_voice/session.py:1712`,
  `brain/src/brain/body/server.py:263`, both `trigger="voice"` from the Pi's
  websocket). Perception is a separate process in a separate venv and can call
  none of them. The nearest store-mediated hand-off is `state.mind.pending_wake`
  (`loop.py:99`, `522-525`) — the **mind's** row, written by `brain.mind_loop`
  and read by the mind's own `mind_propose` job, carrying an appraised
  observation for the proposer. Writing another module's row to borrow its job
  would be inventing a transport under a name that means something else.

**Two near-misses were found and both were rejected on purpose.**

* **`/robot`'s `chat.send` would work, and must not be used.** The body
  websocket's inbound dispatch (`brain/src/brain/body/server.py:245-256`) takes
  four frames, and `chat.send` submits a turn at
  `body/server.py:263-277` — but with `trigger="voice"`, `via="voice"`,
  priority 100 (`brain/src/brain/turn/states.py:66`). Nothing distinguishes a
  Pi client from any other, and with `BRAIN_TOKEN` empty
  (`body/server.py:232-233`, and `deploy/brain.env.example:45-55` ships it
  empty) any same-box process is accepted on `127.0.0.1:18792`. That is turn
  *injection as a person speaking*: the text would land in `turns` as a user
  utterance, be broadcast to the body as a `user_message` frame, and be
  gate-checked as speech. A robot that greets a stranger because perception
  pretended to be the stranger is a worse fault than a wake that does not fire.
  **Not used.**
* **A plain store `set` can already make the robot speak, and that is a finding
  for the planning session, not a transport.** `StoreServer._dispatch`
  (`brain/src/brain/store/server.py:123-132`) forwards any of the four methods
  straight to `Store.set` (`store/store.py:219-247`), which has **no writer ACL
  and no key-namespace check** — the `writer` string is whatever the caller
  says. Writing `state.mind.proposal.ritual` therefore reaches
  `residents.idle_push_due`, whose **first** branch is
  `if "ritual" in rows: return True, "ritual pushes at once"`
  (`brain/src/brain/mind_loop/residents.py:528-529`) — ahead of the cooldown and
  the storm guard — which arms `mind_deliver` (`loop.py:346`), and `ritual`'s
  `dedup_lookback_s` is `0.0` (`deliver.py:75`), so the robot speaks the
  supplied text on the main session within about 10 s via
  `engine.submit` at `loop.py:591`. `BRAIN_MIND_LOOP` defaults on
  (`loop.py:113`). **Nothing here does that, and nothing here should**: it is
  the mind's row borrowed for a meaning it does not have. It is recorded
  because the socket perception now writes through is the thing that makes it
  reachable, and a writer ACL on `(table, key-prefix)` is the one-line defence.
  Raised here rather than fixed: the brain is live and its store is not this
  brief's to change.

**What is missing, exactly.** Two things, and neither is perception's to add:

1. a brain-side consumer — a scheduler job, a store view hook, or a method on
   `MindLoop` beside `run_propose` (`loop.py:509`) so the speech hold and the
   loop's lock are reused — that reads a perception-written row (or a fifth
   socket method) and calls `engine.submit(Turn(..., trigger="presence"))`.
   **The admission priority already exists and has no producer**:
   `brain/src/brain/turn/states.py:72`, `"presence": 30`, and the gate stack
   already understands `presence:*` verdicts (`turn/gate.py:66-69`). No `Turn`
   anywhere in this repo is constructed with `trigger="presence"`;
2. the row or call it reads, named in `docs/contracts/store.md` the way
   `state.room_now` is, so the two sides can be built against each other.

Until then the wake is **recorded and not delivered**, and the row says so in its
own fields. The `ledger` row is legitimate on its own terms —
`ledger.source = "perception"` is "what the robot saw or heard about the room"
(store.md), and `mind/src/mind/vitals.py:170-182` reads the newest such row as
perception's sampling clock — but it is a record, not a transport, and
`LedgerWakeSink.deliver` returns `False` on every call so no counter can claim
otherwise. `WakeSink` is the one-line seam the real transport attaches to.

Two tests hold it: `test_one_wake_per_anonymous_person_at_twenty_seconds_reaches_the_sink`
and `test_a_wake_is_recorded_as_undelivered_because_there_is_no_transport`,
which asserts `METHODS` is still the four calls so the day the brain grows a
fifth the test fails and this section gets rewritten.

## B.3.10 The live tick with B.3 attached

`FaceStage.stages()` + `PersonsStage.stages()` + `RoomStage`, handed to Part A's
`PerceptionTick(stages=...)` with the sink pointed at the **live** store socket.
60 s, 8 Hz, one person in frame. `bench/31/gx10-1/tick-smoke-b3-roundtrip.log`,
2026-09-12T01:36:04Z → 01:37:05Z; the summary row is `ledger` id 28060+.

```
ticks 480  frames_in 480 (8.00 Hz)  frames_fresh 338 (5.63 Hz)  unchanged 142
overruns 0   dark 0   errors 0   camera ok   decoder cv2   connection per-frame

stage       p50      p95      max      n
fetch     18.736   27.994   50.781   480
decode     3.462    6.808    6.919   338
detect     4.730    5.334   22.199   480   SCRFD-10GF 960x544, TensorRT
identify   6.133    6.393    8.172   480   one face, AdaFace IR-101, TensorRT
assign     0.054    0.082    0.118   480
update     0.101    0.190    0.217   480
room       0.150    0.289   25.440   480   <- B.3
publish    0.003    0.004    0.009   480
total     34.744   45.778   69.899   480
```

**Total p50 34.7 ms, p95 45.8 ms, zero overruns**, against Part C's 97 ms gate
and the 125 ms tick period — with a person in frame and the writes going into the
live brain. The `room` stage is **0.15 ms p50 / 0.29 ms p95**, under half a
percent of the tick.

**The max is worth naming: 25.4 ms.** That is a `set` round-trip — a synchronous
unix-socket call into the live brain's asyncio loop — and it lands on the small
number of ticks that write. It cost no overrun in 480 ticks here, but it is the
one place where a busy brain can stall the tick, and it is the number to watch in
Part C.2's cells. The earlier 30 s run (`tick-smoke-b3-room.log`) saw the same
shape: room p50 0.273, p95 0.781, max 24.898, total p50 38.6 / p95 58.4, 0
overruns. A run with the sink on `LogLedger` and no store at all
(`--no-store`) puts room at p50 0.267 / p95 0.294 / **max 0.526** — which is the
proof that the millisecond tail is the socket and not the stage.

## B.3.11 The round trip, read back the way the brain reads it

`bench/31/gx10-1/roundtrip_b3.py` runs **in the workspace venv**, imports the
brain's and the mind's own readers, and asks each one what it decides about the
row perception wrote. Not a re-implementation — the modules the live brain runs.
`bench/31/gx10-1/roundtrip-b3.log`, taken 0.18 s after a write while the tick was
still running:

```
row.writer      : perception.room
row.json.ts     : 2026-09-12T01:36:08.506Z (age 0.18s)

gates.presence_decision  : (True, 'present')
gates.n_present_from     : 1
gates.gaze_on_robot      : False
residents.present_now    : Presence(present=True, why='present', people=0, unknowns=1)
vitals.read_room_sense   : Reading(status='ok', reason='room sense live', value=0.2)
vitals.read_sight        : Reading(status='ok', reason='camera live', value=0.0)

## Room model (live)
Seen 0 s ago. 1 person (0 known, 1 unidentified).
- anon:15b0c1 (person), seen 0 s ago
- anon:333925 (person), seen 62 s ago
- Ryan (person), 1.4 m ahead, seen 5 days ago
- someone (person), 3.0 m to the right, seen 5 days ago, unsure (0.51)
- the couch (object), 2.8 m to the left, seen 5 days ago
```

That is the whole chain: a face on the Pi's camera, decoded on gx10-1, tracked,
minted as an anonymous person, written through the socket as `state.room_now`
and one `entities` row, and read back by `brain.turn.gates`,
`brain.mind_loop.residents`, `mind.vitals` and `brain.context.blocks` as a room
with one person in it. **Before this run the live `state.room_now` payload was
`{}`** (writer `bench.14.partD.presence`, `updated_at` 2026-09-07), which is the
state results 30 describes: `ts` absent, so `n_present_from` returns 1, the solo
bypass, and the floor gate answers every utterance.

The three rows below the two `anon:` ones are bench fixtures from tasks 11 and 14
that were already in the live store. They are not deleted (CLAUDE.md: "Do not
delete data … you did not create"); they sort below anything perception writes,
because the roster is ordered `last_seen desc` (`assembly.py:195`).

## B.3.12 What the live write means, and for how long

The brief authorises it ("Writing `state.room_now` changes what the live brain's
gates read. That is the point of the slice"), and the honest account of what is
now different:

* while a perception tick runs, the gates see a true room. In the 60 s run that
  meant `presence_decision` → `(True, "present")` and `n_present = 1`, which is
  what the gates would have decided anyway — the change with teeth is an **empty**
  room, where `presence_decision` becomes `(False, "nobody-visible")` and a voice
  turn is dropped. That is the gate working as designed and is the fault results
  30 names;
* with no tick running the row ages out. Past 60 s (`gates.presence.fresh_s`) the
  presence gate fails open on `"daemon-stale"`; past 90 s
  (`FLOOR_N_PRESENT_FRESH_S`) the floor gate is back on the solo bypass. So by
  01:38:35Z the brain's behaviour was identical to 01:32Z, except that the
  payload is now a real shape instead of `{}`;
* two `entities` rows (`anon:333925`, `anon:15b0c1`) persist with
  `confidence: 1.0` and their true `last_seen`. They were never given their
  departure row at 0.0, because the tick was stopped before the 42 s departure
  chain elapsed. They age out of the roster by `last_seen`, and **writing the
  decayed rows on shutdown is a seam this part did not build** (below).

## B.3.13 Tests, lint, and the live tree

* `tests/rules/test_perception_room.py` — **29 tests**. Offline and model-free
  except one, `test_the_room_writes_land_in_a_real_store_over_the_real_socket`,
  which runs the **brain's own `StoreServer`** over a `tmp_path` database against
  perception's own client and reads the rows back with the brain's own `Store` —
  the only way to prove the two ends of the wire agree about `set`.
  Six of the twenty-nine assert on what `brain.turn.gates`,
  `brain.context.blocks`, `brain.mind_loop.residents` and `mind.vitals` **decide**
  about the payload, rather than on its keys.
* `make test` — **3239 passed, 6 skipped, 1 xfailed, 0 failed**, 95.82 s
  (01:37:28Z → 01:39:05Z). Run **once, alone**, `pgrep -a pytest` empty first.
  B.2 left 3210; the 29 new ones are the difference.
* `make lint` — `All checks passed!`
* `uv run python -c "import brain.app"` — OK, `onnxruntime 1.29.0` with
  `['AzureExecutionProvider', 'CPUExecutionProvider']`, **CPU only**. No
  dependency was added or changed: `room.py` imports numpy and the stdlib.
* **The brain unit was never restarted**: `MainPID=2089334`, `NRestarts=0`,
  `ActiveState=active` before and after.
* No `pkill`, no sudo, no `uv sync`, no `git add`/`commit`/`push`. Nothing
  touched session `reachy`; nothing was written to the Pi; the camera pull stayed
  at 8 Hz.

## What Part B.3 did not do, and what B.4, C and D inherit

1. **The wake transport is blocked.** B.3.9 names the two missing pieces. Until
   they exist a wake is a `ledger` row that nothing reads, and
   `arrival:<name>` cannot fire at all anyway while the gallery is empty (B.1.7).
2. **`gaze` is empty by decision, not by omission** (B.3.6). It fills the day a
   gaze or head-pose frame exists in the body contract — which is the same
   blocker as the second viewpoint (B.2.1) and the map-frame bearing.
3. **No map-frame pose.** `entities.x/y/z` stay NULL and `frame` is
   `head_camera`. Part D's objects inherit the same constraint.
4. **A shutdown leaves its last rows standing.** `state.room_now` ages out on its
   own `ts`, but the `entities` rows keep the confidence they had at the last
   tick. Writing the decayed rows (or a `person.leave` for everyone still held) on
   `tick_stopped` is a small addition to `RoomStage` and is not in this part.
5. **The render is B.4's.** This part writes the store; the text the brain's
   context reads is `render(snapshot) -> str` and is still to come. `room_now`
   already carries everything it needs (`roster`, `events`, `lighting`,
   `identity_states`).
6. **The 25 ms socket tail** (B.3.10) is the one latency risk B.3 adds, and it
   belongs in Part C.2's measurement with the brain under Tier A load.
7. **`camera_dark_s` has no reader yet.** `mind/vitals.py` keeps soma's own
   `dark_since` because the field did not exist when it was written; whether it
   should now read ours is the mind's call, not perception's.

---

# Task 31 results — Part B.4: the render, which the brain already had

## Header

| | |
|---|---|
| box | `gx10-1`, the brain live on it throughout (`MainPID=2089334`, `NRestarts=0`, never restarted) |
| when | 2026-09-12, 01:50Z → 02:15Z |
| against | `docs/rules/perception.md` **section 9** and section 13's `ROOM.md` row; `docs/tasks/31-head-perception-slice-1.md` B.4 |
| new code | **none** |
| changed | `tests/rules/test_perception_room.py` (+111: two tests and one helper) |
| the robot | nothing. This part touched no network at all |

## B.4.1 The answer: `blocks.render_room` already is the render, and there are two of it

**No second renderer was built, and none should be.** The brief allowed this
outcome explicitly and it is the true one. Section 9 describes one renderer
with two consumers — a prompt block and a file — and the rewrite already has
both, fed by the row Part B.3 writes:

| section 9 | RRRobot | the rewrite, today | fed by |
|---|---|---|---|
| `render(snapshot, gist, sev) -> str`, "the text the brain's context reads" | `room_renderer.render` | **`brain.context.blocks.render_room(room, entities, *, now)`** — the `## Room model (live)` block, assembled at `brain/src/brain/context/assembly.py:200` | `state.room_now` + the `entities` rows |
| section 13's `ROOM.md`, "a rendered view, never read back" | `presence.py:3119-3131`, written every tick when changed | **`brain.context.views.render_room_view`**, written by the store's view hook on any `state`/`entities` write (`views.py:508`, debounced 0.5 s), banner: *"Rendered by the brain from the store. Never read back"* | the same two |

So the composition section 9 names is already in place, **split across the
store instead of across two call sites**: perception's snapshot →
`RoomStage.payload` → `state.room_now` + `entities` → the brain's two
renderers → the text. Perception's half of it is B.3, and it is done. Building
a `perception.render()` would have produced a second text that nothing reads,
with a second copy of the staleness and blind rules that
`blocks.render_room` already enforces — including the one dated rule a second
renderer would certainly have got wrong (`brain-core.md` section 8: *"The 06-10
camera outage put a 21-min-old ghost roster in front of the model under a stale
header"*, so blind means the whole body is withheld, not headed with a note).

Proved rather than asserted, on the row this slice writes:
`test_the_brains_two_renderers_are_pure_functions_of_what_we_write`.

## B.4.2 How the pure-function property is kept

Section 9's rule is `render(snapshot, gist, sev) -> str` is pure — *"disk I/O
only in `load_scene_gist` and `load_sev_events`, called by the publisher"* —
and its reason is the one that matters: *"the enrichment worker renders WITHOUT
the fold so Qwen output never feeds back into a Qwen prompt as ground truth"*.

It is kept **by not writing a renderer at all**, and by where the pieces sit:

1. **Both brain renderers are already pure functions.** `render_room(room,
   entities, *, now)` and `render_room_view(room, entities, *, now)` take a
   Mapping, a Sequence and a float, return a string, open nothing and read no
   clock of their own — `now` is the caller's. Pinned behaviourally (called
   twice with the same arguments, same string) and structurally (`now` is in
   both signatures) by `test_the_brains_two_renderers_are_pure_functions_of_what_we_write`.
2. **The publisher is `RoomStage.payload`, and it is the only place a gist can
   enter.** Part D's scene gist would ride onto `state.room_now` as one more
   key there, at publish time, exactly as section 9's `load_scene_gist` is
   called by the publisher and not by the render. Nothing in `room.py` reads a
   gist today and nothing in the render could.
3. **The no-feedback property is structural here rather than conventional.**
   In RRRobot it depended on the enrichment worker remembering to call
   `render()` without the fold. Here the enrichment worker (Part D) runs in
   perception's process and has `PersonsStage.snapshot()` in memory; the folded
   text only exists downstream of the store, in the brain, in a function the
   VLM path never calls. **A Qwen prompt cannot be fed the brain's room block
   without a store read that nothing in perception performs.** That is the same
   guarantee obtained by construction instead of by discipline.

## B.4.3 What section 9 has that the block does not render, exactly

The data is all on the row; the render does not read it. Pinned by
`test_the_section_nine_gaps_are_gaps_in_the_render_and_not_in_our_row`, which
asserts both halves — that the row carries each item, and that the text does
not.

| section 9 | what the block prints today | where the data already is | what closing it would cost |
|---|---|---|---|
| Person line `**name** (conf, present Ns)` | `- <label> (person), seen Ns ago[, unsure (c)]` — the name and the confidence are there, **`present Ns` is not** | `room_now.roster[].present_s` | `entities` has no column for it (`store.md`), so it is a `blocks.py` change reading the `state` row, not a data change |
| `unknown person \`tid\`` | `- anon:15b0c1 (person)` — the anonymous **pid** key, not a track id | `entities.key`, rules 5's keying | **nothing: this is better than section 9.** A track id churns (589 births/day, 77 % die `identifying`, rules 5); the pid survives track churn, which is the whole point of the 2026-07-05 ledger |
| the four ROOM.md event types, at most 5 in 60 s | **nothing** — the block has no events line | `room_now.events`, capped and windowed by B.2 | a `blocks.py` change; the events are meanwhile visible to a person in the `ledger` (`_ledger_event`, source `perception`) and in `ROOM.md` is not — see below |
| "Recently seen (off-camera)" from stored azimuth | **nothing** — `blocks._pose_phrase` needs `x` **and** `y` and returns "" without them | `entities.yaw` (the bearing) and `roster[].bearing_rad`, both in `head_camera` | either a map-frame position (Phase 6) or a `_pose_phrase` that renders a bearing-only entity |
| the gist fold | Part D's | — | — |

**All four are changes to the brain's prompt on every turn, and all four need a
brain restart to take effect. None was made.** Task 31's out-of-scope list
keeps this slice off the brain's decision surfaces, and the block is the
sentence the model reads before it answers. They are recorded here as the
planning session's call, with the exact functions named.

One finding worth keeping from writing the tests: `blocks._entity_line` reads
`e["key"]` as its fallback label, and `RoomStage.entity_rows()` returns rows
**without** `key` (it is the dict's key, and the store's primary key column).
Handed the bare values a renderer prints `- someone (person)`; handed what the
store returns it prints `- anon:15b0c1 (person)`. The live path is the second
(B.3.11's read-back shows it), and the test helper `_stored()` now shapes its
rows the way the store does so the test cannot pass on the wrong shape.

## B.4.4 Off-camera recall: what survives is the bearing, and not the recall

Section 9's last row is marked **re-derive** and its own reason is the thing we
do not have: *"The robot is stationary, so these directions stay valid while
the object is out of frame"* (`room_renderer.py:172-204`). The hexapod is not
stationary and, worse for this specific line, **its head is moved closed-loop
by the Pi's own Coral tracker and reports nothing back** (rules 12; B.2.1 and
B.3.5 established the same absence for the viewpoint counter and the map
frame).

So:

* **What survives:** the bearing itself, as an instantaneous, honestly-framed
  quantity. `roster[].bearing_rad`/`bearing_deg` and `entities.yaw`, with
  `frame` and `roster_frame` the literal string `head_camera`, from the
  pinhole model over the documented 98° HFOV (B.3.5). It is exactly true at the
  instant of the frame.
* **What does not survive:** the recall. A *stored* azimuth is only meaningful
  in a frame that outlives the sighting, and ours is the camera's optical frame
  at one instant. Between the sighting and the render the head may have panned
  any amount and nothing on this box can say how much, so "she is over to your
  left" would be a sentence with a 50/50 chance of pointing the wrong way
  after one pan. The 15°/50°/105°/165° buckets are carried nowhere and the
  "Recently seen (off-camera)" line is **not rendered**.
* **The seam:** the day `head_pose` exists in the body contract
  (`gaze-frame-v2.md`'s second frame), a bearing plus the head pose at the
  sighting is a robot-relative azimuth that stays valid, and this line becomes
  a one-function change in `blocks._pose_phrase`. That is the same single
  blocker as the second viewpoint (B.2.1), the empty `gaze` map (B.3.6) and the
  map-frame position (B.3.4) — **four consequences of one missing frame**,
  which is the argument the Phase 5 brief should carry.

---

# Task 31 results — Part B.5: the faces feed, and the deployed client that reads it

## Header

| | |
|---|---|
| box | `gx10-1`, the brain live on it throughout (`MainPID=2089334`, `NRestarts=0`, **never restarted**) |
| when | 2026-09-12, 01:50Z → 02:20Z |
| against | `docs/rules/perception.md` **section 12**, caveats 8, 11, 12 and 15; `docs/contracts/console-api.md`; and the client on the robot |
| new code | `perception/src/perception/faces_feed.py` (379 lines) |
| changed | `brain/src/brain/console/api.py` (+139: the route, the reader, the default path), `brain/src/brain/console/__init__.py` (+2), `brain/src/brain/app.py` (+10), `docs/contracts/console-api.md` (+1 row), `deploy/perception.env.example` (+13), `deploy/brain.env.example` (+9), `tests/contract/test_console_api.py` (+1) |
| tests | `tests/rules/test_perception_faces_feed.py`, **21**, offline; the console router is real and runs over a `tmp_path` store |
| raw | `bench/31/gx10-1/` — `tick_smoke_b5.py`, `faces_feed_probe.py`, `tick-smoke-b5-feed.log`, `faces-feed-4hz.json(+.samples.json)`, `faces-feed-synthetic.json(+.samples.json)` |
| the robot | `GET /camera/latest.jpg` at 8 Hz, three header probes, and **read-only ssh** (`sed`/`grep` on two installed files). No write, no restart, no Pi change, nothing near session `reachy` |

## B.5.1 The compatibility claim was checked against the deployed client, not against the rules file

The brief's requirement is that *"pointing it at us is meant to be a URL change
and nothing else"*. The rules file's section 12 is a transcription of
RRRobot's `debug_http.py` on a Windows box this session cannot read, so the
document was built against **the client that is actually installed on the
robot**, read read-only over ssh on 2026-09-12:

```
/venvs/apps_venv/lib/python3.12/site-packages/rrrobot/wide_face_client.py
/venvs/apps_venv/lib/python3.12/site-packages/rrrobot/config.py
```

Four things came out of that reading that the rules file does not say, and two
of them change what the code does:

1. **`ts` must be a number.** `parse_faces_json` opens with
   `service_ts = float(payload.get("ts") or 0.0)`, and `_poll_once` wraps the
   parse in `except Exception -> ok=False` with one log line per 40 failures.
   An ISO `ts` — the obvious choice, and the one `state.room_now` uses because
   `store.md` demands it — would not degrade this feed, it would **kill it
   silently**: HTTP 200 on every poll, a parse exception on every poll, and a
   snapshot that never advances. `ts` is epoch seconds, and
   `test_the_ts_is_a_number_because_the_deployed_client_calls_float_on_it`
   asserts the failure mode as well as the value.
2. **`frame.w`/`frame.h` must be > 0** or the client returns an empty reading
   *whatever the `faces` list holds* — the normalisation has no fallback.
3. **The client never reads `attentive` or `camera`.** `parse_faces_json` uses
   `frame`, `ts`, and per face `bbox`, `landmarks`, `pid`, `track_id`, `label`,
   `status`. `grep attentive` over the whole installed package finds one
   unrelated comment. Both fields are served anyway — the brief names them,
   rules 3's "Where it goes" row names `faces.json.attentive`, and a field the
   document has always carried is not ours to retire inside a compatibility
   shim. Caveat 5's standing note ("the attention flag has no prompt consumer")
   now has a second half: **it has no body consumer either.**
4. **Staleness on the robot is measured from the poll, not from `ts`.**
   `WideSnapshot.received_at` is `time.monotonic()` of the last *successful*
   poll and `is_stale` is "purely age-based". `ts` is kept "for
   diagnostics/logging only". That is what makes a **503 the correct answer to
   a stale document** (B.5.4) and what makes clock skew between gx10-1 and the
   Pi harmless.

## B.5.2 The exact document served

Four keys, seven per face, nothing else.

```json
{"ts": 1789178854.848,
 "camera": "new",
 "frame": {"w": 1920, "h": 1080},
 "faces": [{"track_id": "b0221f", "status": "unknown_stable", "label": null,
            "pid": "c6b580", "attentive": true,
            "bbox": [367.54, 400.0, 220.0, 220.0],
            "landmarks": [[432.54, 475.0], [522.54, 475.0], [477.54, 520.0],
                          [445.54, 568.0], [509.54, 568.0]]}]}
```

| field | value | note |
|---|---|---|
| `ts` | **epoch seconds, float**, 3 dp | the wall clock of the last **fresh** frame the faces came from — never the current tick's on a stale one (B.5.3) |
| `camera` | `new` \| `unchanged` \| `error` | `ingest_head`'s four states mapped down: `ok`+fresh → `new`; `ok`/`frozen` without a fresh frame → `unchanged`; `dark`/`error` → `error`. The body's vocabulary, not the room model's |
| `frame` | `{w, h}` of the **decoded** frame — 1920×1080 here | RRRobot declared 2304×1296. The client normalises by this, so the change is invisible: same sensor mode, same 98° HFOV, same field of view, different resolution (caveat 3 is about the pixel floor, which B.1 already re-derived) |
| `faces[].bbox` | `[x, y, w, h]` in decoded-frame **pixels** | `Track.bbox` is `(x1,y1,x2,y2)`; the conversion lives in `faces_feed.face_row` and nowhere else |
| `faces[].landmarks` | 5 × `[x, y]` px, or `null` | the ArcFace five, in the same space |
| `track_id`, `status`, `label`, `pid`, `attentive` | the tracker's and the ledger's | `status` is `identifying`/`unknown_stable`/`known`, B.2's vocabulary and RRRobot's |

**`frame_ts` and the normalised `image` are deliberately absent.** They belong
to `gaze-frame-v2.md`'s **pushed** frame; adding them here would mean the
compatibility claim could no longer be tested against the deployed parser,
which is the one thing that makes it a claim rather than a hope
(`test_the_gaze_proposals_two_fields_are_not_in_this_document`).

## B.5.3 Caveat 8 in the gaze path — the two rules that are not obvious

The feed is a `tick.Stage` named `faces_feed`, attached **after**
`PersonsStage` so `tracker.detected()` is already this tick's `misses == 0` set
(rules 12's own definition of the source; `TrackManager.detected`'s docstring
cites that row). Like every stage it is called on stale ticks too — and the two
obvious things to do there are both wrong:

* **Do not rebuild the list on a stale tick.** A stale tick runs `assign([])`,
  so every track takes a miss and `detected()` is empty on the **first** 304.
  At 8 Hz against a measured 5.63 Hz fresh rate that is 178 of 600 ticks — a
  rebuild-every-tick feed would flap between "one face" and "an empty room" at
  about 3 Hz, and the Pi's `WideAttentionSelector`, which resends
  `CmdAttendFace` every poll and drops the local lock on a changed `track_id`,
  would lose its target over and over. The document describes **the last frame
  actually looked at**, which is what `camera: "unchanged"` has always meant.
* **Do not advance `ts` on a stale tick.** That is the fourteen-hour fault
  transplanted into the path that moves the robot's head: a camera frozen on
  one frame would serve a fresh-looking face forever. With `ts` frozen the
  document ages, and the serving route refuses it — **with no change on the
  robot at all**.

A dark or errored camera clears the face list (the old service's error branch
aged the tracks and published) and still leaves `ts` where it was, so the
document goes stale rather than asserting an empty room as a fresh fact.
Three tests: `test_a_stale_tick_holds_the_faces_and_never_advances_the_timestamp`,
`test_a_dark_or_errored_camera_empties_the_faces_and_still_does_not_advance_ts`,
`test_the_feed_is_built_from_live_tracks_only`.

## B.5.4 Caveat 12, decided: **bearer-gated. The grace path is closed.**

The contradiction: `wide-face-integration.md:33` says `faces.json` is
unauthenticated; `debug_http.py:3-8` says bearer-gated with `faces.json` on a
grace list *"until its next deploy"*. **We are the next deploy, and it is
closed.** Four reasons, in the order that decided it, and the second is the one
that settles it:

1. **The console API has one auth rule and no exceptions.**
   `docs/contracts/console-api.md`: *"Every route in the tables above exists,
   requires the token"*; only the static HTML shell is unauthenticated, and it
   *"carries no data"*. A brain with no `CONSOLE_TOKEN` mounts **no** API at
   all. A face roster — who is in the house, roughly where, and under what name
   — on a process that binds `10.0.0.44` is not the route to make the first
   exception for.
2. **The robot was already built for it, and its own comment says the grace
   window ends here.** `rrrobot/config.py:190-192`, read on the Pi:
   *"Empty → no header; faces.json stays in the service's open-paths grace list
   **until this ships, after which the service closes it** (M5b.4 retirement
   order)."* `FACE_WIDE_SERVICE_TOKEN` exists, and `WideFaceClient` sends
   `Authorization: Bearer <token>` when it is set. The Pi can send a bearer
   today; the retirement order was written for exactly this moment.
3. **The grace list was a property of a server this rewrite drops.** Rules 14
   drops `debug_http.py` and its `DEBUG_HTTP_OPEN_PATHS` with it. Re-creating
   an open path on a new server would be carrying forward a workaround whose
   cause is gone.
4. **Nothing appears to be lost.** `FACE_WIDE_SERVICE_URL` looks unset on the
   robot today: no `FACE_WIDE_*` in `/home/pollen/*.env`, in
   `/home/pollen/.config`, or in `systemctl --user show-environment`, and
   `docs/rules/perception.md`'s "Not found" list names it as absent from the
   source repository too. **This is not proof**: `/proc/<app pid>/environ` is
   `Permission denied` to the `pollen` login, so the live process's own
   environment was not read, and reading it would need a privilege this task
   does not have. If the URL *is* set to the old service, that service is the
   Mac daemon this rewrite replaces and is not running either.

`api.authorize(request)` is the route's first statement, before the file is
opened. `test_the_faces_route_requires_the_token` asserts 401 for no header, 401
for a wrong bearer, and 200 for both carriers.

## B.5.5 The transport: a file on tmpfs, and the two alternatives that were rejected

The brief says "from the console API", the console API is in the **brain's**
process, and perception is a separate process on a separate venv. Three
transports were possible:

| | verdict |
|---|---|
| a `state` row through the store socket | **rejected.** B.3 measured the `set` round trip at up to 25.4 ms and cut `state.room_now` to 0.23 Hz precisely to avoid 8 writes/s into the live brain's asyncio loop, each firing the markdown view hook. A document rebuilt every tick is the worst possible fit for that path |
| perception serving its own HTTP port, as `debug_http.py` did on 18791 | **rejected** by the brief ("from the console API under the token rule") and by rules 14, which drops that server |
| **an atomic tmp-then-rename file the route reads** | **taken.** rules 13's own shape for every published state file; crosses the venv boundary with no shared import (the brain must never grow a `perception` dependency — CLAUDE.md); and the default sits on **tmpfs** at `$XDG_RUNTIME_DIR/hexapod/faces.json`, beside the store socket `deploy/brain.service`'s `RuntimeDirectory=hexapod` already creates, so 8 rewrites a second cost no disk |

`PERCEPTION_FACES_PATH` is read by **both** sides and is in **both** env files,
the same way `PERCEPTION_STORE_SOCKET`/`BRAIN_STORE_SOCKET` are, so the two ends
of the hand-off cannot be pointed at different files by editing one of them.
`brain.console.api.default_faces_path` duplicates perception's six-line default
rather than importing it, and
`test_the_path_default_is_the_runtime_directory_both_sides_agree_on` asserts the
two agree in both branches.

## B.5.6 A stale document is refused, not served

`ConsoleAPI.read_faces_feed` answers **503** — never a 200 — for each of four
distinct conditions, kept apart the way `CameraHealth` keeps its three faults
apart: no file, an unreadable file, a non-JSON or non-numeric-`ts` file, and a
document older than `faces_stale_s`.

**1.5 s is the Pi's own window** (rules 12, "Body poll": *"snapshot stale after
1.5 s"*), so we never serve something the client would itself have thrown away.
And the 503 is not a degradation, it is the designed fallback: `received_at`
advances only on a **successful** poll, so a refused poll lets the robot's
snapshot age past its own window and its callers *"fall back to on-robot
detection"* — the module's own words. A 200 carrying a stale face list would do
the opposite and hold the head on somebody who left, at 4 Hz, forever.

"Perception is not running" and "the room is empty" stay two different answers:
a freshly-observed empty room is a 200 with `faces: []`
(`test_no_feed_at_all_is_a_503_and_not_an_empty_room`).

## B.5.7 The route

`GET /api/perception/faces.json`, added to `docs/contracts/console-api.md`'s
perception table and to `tests/contract/test_console_api.py`'s
`CONTRACT_ROUTES` — which the repo's own contract tests **require**:
`test_the_openapi_document_matches_the_contract_route_list` fails on a route in
the app and not in the contract, in both directions, and
`test_every_route_exists_and_requires_the_token` then parametrises over it. The
contract edit is not decoration; it is how a console route is added here.

The path ends in `faces.json` on purpose: the robot's `audio_coordinator`
derives the base of the two `/attention/*` routes by stripping a trailing
`/faces.json` from `FACE_WIDE_SERVICE_URL`. We do not serve those two (the
reverse channel is out of this slice's scope), so with the Pi pointed at us they
resolve to `/api/perception/attention/...` and 404 cleanly into that caller's
fail-quiet `None` — rather than resolving against something else. **Recorded as
a consequence of pointing the Pi at us, not fixed here.**

Response carries `Cache-Control: no-store` and an `X-Faces-Age-S` header (the
age the route computed), which is how the probe reads the freshness without
trusting its own clock arithmetic.

## B.5.8 Verified by pulling it at 4 Hz, with the robot's own parser

**The route cannot be pulled from the live brain: it does not exist there yet.**
FastAPI registers a router's routes when the app is built, so
`/api/perception/faces.json` appears on port 8080 only after `brain.service`
restarts — and task 31 forbids restarting it. `bench/31/gx10-1/faces_feed_probe.py`
therefore mounts **the brain's own `mount_console`** — the same router, the
same `ConsoleAPI.read_faces_feed`, the same `authorize` — on an ephemeral
loopback port over a throwaway store, and polls that at 4 Hz. Its bearer is
generated with `secrets.token_urlsafe(32)`, never printed, and the report is
asserted not to contain it before it is written.

`--client <path>` imports **the robot's real `parse_faces_json`** out of a
read-only copy of `wide_face_client.py` and parses every response with it, so
the compatibility claim is executed. The copy lives in the session scratchpad
and is **not committed**: it is Ryan's other repository's source, and
`bench/31/gx10-1/faces_feed_probe.py`'s docstring holds the `scp` line that
reproduces it. sha256 of the copy used:
`7d8cdd5bf56d6c794668361e627fdf5882fd192a30243704a5c0af6cbf4a450f`.

### Cell 1 — the live camera, 45 s at 4 Hz (`faces-feed-4hz.json`)

Producer: `bench/31/gx10-1/tick_smoke_b5.py`, 75 s at 8 Hz against the live
camera, 02:04:29Z–02:05:44Z (`tick-smoke-b5-feed.log`).

| | |
|---|---|
| polls / 200s | **180 / 180**, no 503, no error |
| parser | the robot's own `parse_faces_json` |
| `parsed_equals_served` | **true** on every poll |
| `frame` | `{"w": 1920, "h": 1080}` |
| `camera` words seen | `new`, `unchanged` |
| **staleness p50 / p90 / p95 / max** | **0.021 / 0.147 / 0.151 / 0.395 s** |
| route RTT p50 / p95 | 1.44 / 2.14 ms (loopback) |
| faces seen | **0 — the room was empty** (see cell 2) |

### Cell 2 — the face row, 20 s at 4 Hz (`faces-feed-synthetic.json`)

**Nobody was in front of the robot's camera at 02:07Z** and no stored frame on
this box holds a face (checked: the live frame and both archived frames return
zero detections from the real SCRFD). So cell 1 can only prove an empty room
end to end, and the face row is proved by a second cell in which **everything
is real except the pixels**: real `Detection` objects into the real
`TrackManager` and the real `AnonLedger`, the real `FacesFeed`, the real route,
the robot's real parser.

| | |
|---|---|
| polls / 200s | **80 / 80** |
| faces served / parsed | **2 / 2** on every poll |
| one parsed face, as the robot's own dataclass holds it | `WideFace(track_id="b0221f", status="identifying", label=None, pid="c6b580", bbox_norm=(0.18882, 0.37037, 0.11458, 0.2037), landmarks_norm=5 pairs)` |

The pid is the anonymous ledger's (rules 5), minted through the real mint path,
and `[LOOK:<pid>]` on the robot resolves against exactly that string.

**This is the cell that is missing a live person**, and it is the one open item
of B.5: rerun cell 1 with somebody in frame when Part C records its golden
sequences, and the two cells collapse into one.

## B.5.9 Pointing the deployed Pi at it — **not done, and not ours**

Two environment values on the robot, and nothing else:

```
FACE_WIDE_SERVICE_URL=http://<gx10-1>:8080/api/perception/faces.json
FACE_WIDE_SERVICE_TOKEN=<the console bearer>
```

(`FACE_WIDE_POLL_HZ` already defaults to 4.0.) **That is a configuration change
on Ryan's robot and belongs to Ryan or to the deploy path.** It was not made,
not staged and not requested. Both names were read off the deployed
`rrrobot/config.py:187-192` so the hand-off is exact. Note that the second line
is what makes B.5.4's decision usable: with the URL set and the bearer empty,
every poll would 401 and the robot would stay on local detection — a safe
failure, but a silent one, so the two values go together.

Also to be named in that change: the robot's `/attention/*` reverse channel
(B.5.7) and the fact that the URL must be reachable from the robot's side of
the link, which is `192.168.88.1` from the Pi, not the house address.

## B.5.10 The tick with the feed attached — live, 75 s at 8 Hz

`bench/31/gx10-1/tick-smoke-b5-feed.log`, 2026-09-12T02:04:29.232Z →
02:05:44.232Z. `--store` was **not** used: the feed needs no store, so this run
wrote nothing into the live brain.

```
ticks 600  frames_in 600 (8.00 Hz)  frames_fresh 422 (5.627 Hz)  unchanged 178
overruns 0   dark 0   errors 0   camera ok   decoder cv2   connection per-frame

stage        p50      p95      max      n
fetch      18.837   28.023   43.340   600
decode      6.984    7.391    7.691   422
detect      4.947    5.298    9.724   600
identify    0.001    0.001    0.001   600   (no faces: an empty room)
assign      0.020    0.028    0.079   600
update      0.015    0.016    0.068   600
room        0.255    0.276    0.331   600
faces_feed  0.249    0.274    0.390   600   <- B.5
publish     0.004    0.004    0.021   600
total      31.350   40.771   56.004   600
```

**The feed stage costs 0.249 ms p50 / 0.274 ms p95** — build the rows, serialise
about 75 bytes to 1 KB, `mkstemp`, write, `os.replace` — 0.8 % of the tick, 600
writes with **0 failures**. Its whole cost is the tmpfs round trip, and it has
no tail: `max` 0.390 ms against `room`'s 25.4 ms socket tail (B.3.10). Rebuilds
422, holds 178, errors 0 — the hold count is exactly the unchanged-frame count,
which is B.5.3 working.

## B.5.11 Tests, lint, and the live tree

* `tests/rules/test_perception_faces_feed.py` — **21 tests**. Offline and
  model-free; no ONNX, no GPU, no camera, nothing contacts the robot. Four of
  them run the **brain's own console router** over a `tmp_path` store, because
  "served from the console API under the token rule" is a claim about that
  router. The deployed parser is transcribed into `_deployed_parse` with its
  control flow intact and its provenance in the comment; the bench run is what
  executes the real one.
* `tests/rules/test_perception_room.py` — **31** (29 from B.3, +2 from B.4).
* `make lint` — `All checks passed!`
* `uv run python -c "import brain.app"` — `import ok`. No dependency was added
  anywhere: `faces_feed.py` imports the standard library and one sibling
  module, and the console route imports nothing new.
* **The brain unit was never restarted**: `MainPID=2089334`, `NRestarts=0`,
  `ActiveState=active` before and after.
* No `pkill`, no sudo, no `uv sync`, no `git add`/`commit`/`push`. Nothing
  touched session `reachy`; nothing was written to the robot; the camera pull
  stayed at 8 Hz; the only ssh was read-only (`sed`, `grep`, `find`, and one
  `scp` **from** the Pi).
* `make test` — **3301 passed, 6 skipped, 1 xfailed, 0 failed**, 92.24 s,
  02:16:25Z → 02:17:57Z, run **alone** with `pgrep -a pytest` confirmed empty
  first. That is the figure for the final tree.

  **The run history is recorded rather than tidied, because two of its three
  runs are worth keeping.** A first run at 02:08:11Z reported **3 failed**.
  One was this part's and is fixed: `test_the_env_example_holds_no_secret`
  scans the file for the substring "TOKEN" and matched a new comment in
  `deploy/perception.env.example` that used the word; the **comment was
  reworded, not the gate weakened** — a crude gate that is right for a crude
  reason is still the gate. The other two,
  `tests/contract/test_store.py::test_conformance_socket_form_a_second_process_performs_all_four_calls`
  and `::test_socket_form_re_raises_the_store_s_own_error_classes`, were **not
  this part's**: they failed with `WriteRefused: perception may not set rows of
  'knobs'` out of an **uncommitted store writer ACL** that another session is
  writing in this same working tree (`brain/src/brain/store/acl.py`,
  `store/server.py`, `store/errors.py`, `mind_loop/presence.py`,
  `turn/states.py`, `tests/rules/test_store_acl.py` — the defence B.3.9 asked
  for, and the wake transport beside it). Nothing of theirs was read, changed or
  worked around; by 02:16Z that work passed its own tests and the suite is
  green with it in the tree, which is why the final figure is 3301 and not
  B.3's 3239.

  **One rule was broken and is recorded.** A second run was started at 02:14:38Z
  while `pgrep -a pytest` showed PID 2192142 — the other session's suite — still
  running. The check printed and the run started anyway in the same command; it
  should have aborted. It did not corrupt anything (both runs passed) and the
  quoted figure above is from the third run, taken after the tree was confirmed
  quiet. The lesson is in the shape of the command: the guard has to be `&&`,
  not a line above.

## B.5.12 What Part B.5 did not do

1. **A restart is pending.** `GET /api/perception/faces.json` exists in the
   tree and does not exist in the live process. The orchestrator's restart of
   `brain.service` is what makes it real; until then the route is proved by the
   same router on an ephemeral port.
2. **The robot's config change is Ryan's** (B.5.9). Not made, not staged.
3. **No live face in the served feed** (B.5.8, cell 2). Needs a person in front
   of the camera; folds into Part C.3's golden sequences.
4. **The `/attention/*` reverse channel is not served.** Out of scope; its
   caller fails quiet; named in B.5.7 so the deploy change can expect the 404s.
5. **`attentive` is served and read by nobody**, on either side (B.5.1 item 3).
   Caveat 5 now covers the body as well as the prompt.
6. **The feed is not wired into `perception-tick`'s `main()`.** That entry
   point still builds `PerceptionTick` with **no stages at all** (it is Part A's
   ingest-only loop); every Part B stage so far is assembled in the bench
   scripts. Wiring the deployed unit's own stage list is Part C's, and the feed
   goes in beside `RoomStage` when it happens.

---

# Task 31 results — Part C.5: the three latencies, separately, with their sources

`docs/contracts/proposals/gaze-frame-v2.md` takes the Phase 5 fallback
threshold from these — *"if the measured round trip (perception latency plus the
link, read from `frame_ts`) is worse than the Pi's local loop, the body ignores
`gaze` and keeps the ROI hint from `faces.json`"*. **They are recorded as three
numbers and are not merged**, because the comparison the rule makes is between
two of them and the third.

## C.5.1 Perception's latency per frame — **12.5 ms p50** empty, **16.0 ms p50** with a face

Frame in hand → the document published. `total − fetch` on the same run, which
is the only honest way to read it (summing per-stage percentiles is not a
percentile).

| run | condition | total p50 | fetch p50 | **per frame** | total p95 − fetch p95 |
|---|---|---|---|---|---|
| `tick-smoke-b5-feed.log` (600 ticks, 02:04Z) | empty room, `faces_feed` attached | 31.350 | 18.837 | **12.51 ms** | 12.75 ms |
| `tick-smoke-b3-roundtrip.log` (480 ticks, 01:36Z) | **one person in frame**, store writes live | 34.744 | 18.736 | **16.01 ms** | 17.78 ms |
| `tick-smoke-b2-persons.log` (200 ticks, 01:09Z) | one person, no store | 36.152 | 17.599 | 18.55 ms | 21.11 ms |

Source: the tick's own per-stage ring (Part A.2), `tick_summary` rows. The
difference between the first two rows is `identify` — 0.001 ms on an empty
room, 6.13 ms on one face — which is the cost that scales with the number of
people and is the number Part C should re-measure with two.

**All three used the CPU decoder (`cv2`, 3.5–7.0 ms p50).** The deployed unit's
nvJPEG overlay measured 2.148 ms p50 on the same frame (Part A.2), so the
deployed figure is about **4.5 ms lower** than the first row. Not applied to the
table: it was not measured in these runs.

## C.5.2 The link — **18.8 ms p50 / 28.0 ms p95** round trip, and the one-way is **not measurable**

| | |
|---|---|
| what is measured | `fetch`: request written → response body complete, on a **new TCP connection per frame** (the Pi is HTTP/1.0 and closes, Part A.1), for a ~200 KB JPEG |
| **p50 / p95 / max** | **18.837 / 28.023 / 43.340 ms**, n = 600, 02:04:29Z–02:05:44Z |
| against | results 15 §E.2's RTT p50 **~21 ms** on this link. The two agree; ours is the same measurement including the Pi's serve and the body transfer, on a connection it also had to accept |

**What cannot be measured, and why it matters to the proposal.** The Pi puts no
frame timestamp on the wire. The full response header set is
`Server, Date, Content-Type, Content-Length, Cache-Control, ETag` — **no
`Last-Modified`** — and `ETag` is `"<boot salt>-j<encoder sequence>"`, a
counter, not a clock. `Date` is the Pi's clock at *response* time at one-second
resolution; three probes at 02:06:05Z put it within **±0.35 s** of gx10-1's
clock, which bounds gross skew and is three orders of magnitude too coarse for
a 20 ms figure. **So `gaze-frame-v2.md`'s `frame_ts` — "the Pi's frame time as
perception received it" — cannot be filled in from today's camera endpoint.**
Producing it is a Pi patch (a `Last-Modified` or an `X-Frame-Ts` header on
`/camera/latest.jpg`), and the proposal should say so.

What *is* bounded, and is the term the missing header would have measured: how
long a frame sits on the Pi before we ask for it. Fresh-frame rate at an 8 Hz
pull is **5.627 Hz** (422 of 600), so the mean wait is about half a fresh
interval, **~89 ms**; the measured distribution of the published document's own
age at the end of each tick is **p50 0.0003 s, p95 0.223 s, max 0.476 s**
(`producer age_s`, 600 ticks), which is that gap seen from the other side.

## C.5.3 The Pi's local loop — recorded from `docs/rules/perception.md` section 12, unmeasured here

Not re-measured: measuring it means driving the robot's own vision subprocess,
which this task may not do. Verbatim from rules 12, "Body's own loop without a
feed" (source `camera_worker.py:57,113,473`; `vision_subprocess.py:70-135`;
`config.py:151`; `vision/face_tracker.py:99-136`):

| | |
|---|---|
| tick | **25 Hz** |
| inference | **12–15 Hz** on 320-wide frames |
| **locked** (ROI crop 2.4× the face, min side 110, snapped to 32 px) | **~17 ms** |
| **acquiring** (no hint, full frame) | **~53 ms**, throttled to **5 Hz** |
| primary lock | 3 hits at conf ≥ 0.60; local `FaceTracker` IoU 0.15, 1.5 s grace |

**The comparison the fallback rule needs**, with today's numbers: perception
plus the link is **31.3 ms p50 / 40.8 ms p95** end to end (C.5.1 + C.5.2, the
tick's own `total`), against the Pi's locked loop at **~17 ms** and its
acquiring loop at **~53 ms throttled to 5 Hz**. So a pushed gaze frame would be
**slower than the Pi's locked tracker** and **faster than its cold acquisition**
— which is exactly the split rules 12 and plan 6.3 describe: the off-board path
answers *"who is in the room and roughly where"* and the on-robot ROI tracker
owns the fast loop. A Phase 5 threshold set anywhere between about 20 ms and
50 ms reproduces today's division of labour.

## C.5.4 The served feed's staleness — **0.021 s p50 / 0.151 s p95**, against 0.3–1 s

Measured at 4 Hz, 180 polls, 45 s, through the real route with the robot's real
parser (`faces-feed-4hz.json`; `arrival − document.ts`, both on gx10-1's clock,
so no skew term).

| | p50 | p90 | p95 | max |
|---|---|---|---|---|
| **served staleness** | **0.021 s** | 0.147 s | 0.151 s | 0.395 s |

`wide-face-integration.md:52-55` claims *"stale by roughly 0.3–1 s relative to
the live camera … it must never drive the fine tracking servo"*. **The claim
and this number are not the same quantity**, and merging them would be the
mistake this section exists to avoid: the old claim is against the *camera*,
ours is against *the document's own build time*. The whole budget, from the
sensor to the robot parsing a face, with each term's status:

| term | p50 | source | status |
|---|---|---|---|
| the frame waits on the Pi for our poll | ~89 ms | half a 5.627 Hz fresh interval | **bounded, not measured** — no frame clock on the wire (C.5.2) |
| fetch (the link, round trip) | 18.8 ms | `fetch` stage, 600 samples | measured |
| perception, frame → document | 12.5 ms | `total − fetch` | measured |
| document sits until the robot polls | 21 ms | the probe, 180 polls | measured (loopback) |
| the robot's own poll over the link | ~21 ms | results 15 §E.2 RTT p50 | **from results 15, not re-measured here** |
| **total, sensor → the robot's parser** | **~162 ms p50** | | one bounded term of five |

**Comfortably inside the old service's 0.3–1 s**, and the p95 of the two terms
that vary (0.223 s of frame wait, 0.151 s of document age) still lands the tail
under 0.45 s. And the remaining ~89 ms term is the pull rate's, not the code's:
it is the one number that a pushed frame (the proposal) or the Pi's H.264
branch (results 15 §E.3) would remove.

**None of these four numbers is merged with another in `faces-feed-4hz.json`,
which holds the raw 180 samples beside the summary so a later slice can
recompute any of them.**


## Part B.6, the live check: the robot greeted a person it saw (2026-09-12T02:40Z)

Ryan's window, on `reachy`, his own session — not a bench, because the greeting **is**
the robot's behaviour. Two walk-ins. **The second met both acceptance clauses.**

### The chain, second walk-in

    02:36:09Z  brain restarted, PID 2197040 -> 2235061, BRAIN_MIND_PRESENCE_WAKES=1
    02:36:39Z  perception tick started fresh (empty ledger), writing through the socket
    02:36:43Z  ARMED: presence_wakes {"enabled":true,"last_id":28517,"seen":0,"woke":0}
    02:37:26.325Z  person.enter      pid e6aefe
    02:37:43.223Z  wake MINTED       unknown:e6aefe:dwell, dwell_s 20.360, delivered:false
    02:37:50.845Z  wake_delivered    spoke:true, run rcfeb3bbd6abd, admission "run_now"
    02:37:54.185Z  camera tool       etag "6aa488c3-j102793", 239,754 B

The wake reached the model as the user turn
`[camera-presence] Someone you do not recognise has been in the room for about 20
seconds. [LOOK:e6aefe]`, and the reply, verbatim:

> Let me actually look this time.
>
> [EMOTION:curious] The camera's actually on. [EMOTION:happy] And you're real — a long
> gray beard, wire glasses, sitting at the desk with the keyboard in your hands,
> shelves of books behind you and that green light over everything. Which is not what
> I could see for the last twenty hours, so thank you for being the first frame I get.
> [EMOTION:thinking] I don't have a name for you though, and I'd rather ask than guess
> wrong again — who are you? [LOOK:e6aefe]

**One wake, one greeting, no repeat**, and the reply is addressed to a person it can
see: it described him without being told anything about him, and asked his name, which
is what §7's `unknown:<pid>:dwell` directive exists for.

### The first walk-in, and why it was not a failure of the mechanism

Same code, same wake text. The chain completed identically — minted at 02:28:55
(`dwell_s 20.350`), delivered at 02:28:58 (`run r7298174a9f7f`, `run_now`), streamed at
ttft 1,470 ms, **spoken aloud** at 02:29:31. **Nothing was gated, aborted or queued**;
his voice run `r186b7f58c03e` had gone FINAL 28 s earlier, so there was no contention.

What differed is what the model did with it:

> [EMOTION:angry] And it shows an empty room: bare gray wall, the black couch under its
> black sheet, nobody standing in front of me at all. … I'm not going to ask an empty
> room their name, Ryan. I don't know who's here and I've spent all evening being wrong
> about it.

**It looked, saw nobody, and refused to greet a person it could not see.** He had moved
between the dwell and the tool call. **The mechanism was never the failure, and the
refusal was the correct behaviour** — which only became provable once the second
walk-in produced a greeting from the same code.

### What the ETag line found instead

It was added to settle "which frame did the tool look at" by counter rather than
argument. There turned out to be **no disagreement** — the tool saw him. But the line
records the URL:

    camera tool   http://10.0.0.43:8765/camera/latest.jpg      Wi-Fi
    perception    http://192.168.88.2:8765/camera/latest.jpg   the head link

**The brain's camera tool has always been on Wi-Fi.** Results 15 §B measured both:
**RTT p50 51.72 ms on Wi-Fi against 21.06 ms on the link**, max 2,107 ms against 235.
**Every `[LOOK:]` the model has ever performed has taken the slow path**, and task 15
built that link partly for this. Switching it is one env value and is scheduled for the
next restart needed for another reason, with the fetch time logged either side.

### Gaps this check exposed

* **`tick_summary`'s `last_etag` and `last_seq` are null**, so perception's frame
  sequence could not be put beside the tool's from the rows. It did not matter here —
  the greeting proves both saw him — but **C.5's comparison needs them populated.**
* **The check ran on the CPU execution provider**: the `uv run --with` overlay carries
  the decoders, not `onnxruntime-gpu`, so the tick logged
  `CUDAExecutionProvider is not in available provider names`. **Nothing in this section
  is a latency result**, and Part C re-runs everything with the GPU runtime in the
  overlay.
* The camera tool writes **no ledger row** — the ETag is a log line only, added here
  because threading a store handle into it was not a minutes-long change.


## Part C: why the tick's store sink is OFF for every cell (2026-09-12T02:55Z)

**C.1, C.2 and C.3 run with the tick's store sink disabled.** Not for tidiness, and not
because the write is cheap — because leaving it on would have reproduced a fault we had
caused and fixed ninety minutes earlier.

**The fault.** After B.6's live check the robot repeated itself: it greeted Ryan, he
answered *"I'm Ryan"*, and it looked, described him, and asked his name **again**, twice.
The cause was not the wake — the consumer fired **once** (`woke: 1`, cursor unmoved).
**A perception tick I believed I had stopped was still writing `unknowns: 1` into
`room_now` every five seconds**, so the render told the model on *every* voice turn that
there was an unidentified person present, and the model did what the render told it.

**Why that bears on Part C.** C.2's third cell puts a real person in the camera's view.
With the sink on, the tick writes `unknowns: 1` into **the live brain** for the length of
the cell, and any turn Ryan takes during it re-enters the loop. **The wakes being
disarmed does not protect him: the loop never needed a wake.** Running that cell with a
live sink would be deliberately re-creating a known fault, as a measurement, on his
session.

**What is lost, and why nothing is:** the sink's cost is **already measured**, in B.3,
on the live socket, with a person in frame —

    room stage   0.150 ms p50 / 0.289 p95 / 25.440 max   live socket
                 0.526 ms max                            --no-store

— and **C.2's question is the detector's cost beside Tier A**, which the sink does not
change. Re-taking the write cost inside a cell that endangers his session would buy
precision nobody needs.

**The general rule this leaves:** a measurement that writes into a live system's state is
not only a measurement. The room row is global; the bench session is not. **When those
two disagree, the row wins**, and that is the third time in this slice that a true signal,
repeated, behaved as an instruction — after the frozen frame and `person.leave`'s
uncountable viewpoint.


## C.1 — tick latency, through the deployed entry point (2026-09-12T03:19Z)

Both cells run as `perception-tick` itself, the ExecStart verbatim, **not a bench
assembly** — the Part E gate, because a bench assembly is what hid the no-stage tick for
five parts. Both `tick_started` rows name the six stages and
`tensorrt … plan scrfd_10g_960x544.plan (prebuilt)`. Store sink off. 60 s at 8 Hz.

| stage | cv2 p50 / p95 | nvJPEG p50 / p95 |
|---|---|---|
| fetch | 19.339 / 27.517 | 18.389 / 27.774 (max **163.75**) |
| decode | 6.940 / 7.202 | **4.039 / 4.139** |
| detect | **4.861** / 5.128 | 5.278 / 5.727 (max 89.05) |
| identify | 0.001 / 0.001 | 0.001 / 6.401 |
| room | 0.260 / 0.288 | 0.267 / 0.304 |
| faces_feed | 0.246 / 0.266 | 0.257 / 0.286 |
| **total** | **31.179 / 39.919** (max 64.1) | **32.736 / 44.809** (max 174.3) |
| frames | 480 in (8.000 Hz), 352 fresh (5.867 Hz), **0 overruns** | 479 in (7.983 Hz), 340 fresh (5.667 Hz), 1 overrun |

**Against the 97 ms gate: p50 31–33 ms and p95 40–45 ms, so 2.2–2.4x headroom at p95.**

### These two cells are NOT a decoder comparison, and must not be quoted as one

They did not see the same room.

    cv2     room writes: 14 x n_present 0                  -- empty throughout
    nvJPEG  room writes:  3 x 0, 13 x 1, 1 x 2             -- a person present for most

`identify` is the tell: **0.001 ms flat in the cv2 cell and 6.401 ms at p95 in the
nvJPEG cell** — the embedder only runs when a face is found. The nvJPEG cell did strictly
more work, so **its 1.6 ms-worse p50 and much worse tail are not attributable to the
decoder.** Ryan was moving about the room at 03:17; nothing controlled for it and nothing
should have assumed it.

**The decoder question therefore moves to C.3's recorded sequences**, where both decoders
replay **identical frames** — which is what recorded sequences are for, and the only place
the comparison can be made honestly.

### What these cells do establish

**The `cv2.cvtColor` fix is confirmed and is larger than it first looked.** The prep
measured nvJPEG's `detect` at **15.19 ms on an empty room**; here it is **5.278 ms with a
person present**, i.e. doing more work. The ~10 ms the device-to-host colour reversal was
charging to `detect` is gone.

    as_bgr's RGB->BGR, 1920x1080      before 4.40 ms   after 0.073 ms   (60x)
    nvJPEG detect, prep -> C.1        15.19 (empty)  -> 5.278 (person)

**The lesson, recorded because it has now cost two measurements:** *a decoder is measured
with the stage that consumes its buffer.* Part A chose nvJPEG on decode timed **alone**
and it was the right choice on that number and the wrong one for the tick; the fix did not
change which decoder is faster at decoding — **it changed what the frame cost after it.**


### C.3's recordings: what they contain, where they live, and Ryan's word on it (2026-09-12T03:23Z)

C.3's sequences are **JPEG frames of Ryan's face**, captured from the head camera. Asked
before any were taken, he said: **"all good."**

* They live under **`~/bench-archive/31/<name>/`** on gx10-1 and **nowhere else**: never
  under `bench/`, never committed, never sent to gx10-2 or anywhere off the box. **Only
  the sha256 and the path reach the results.**
* They are **durable by design, not by accident** — the brief makes them the golden
  sequences every later slice replays against, which is the whole reason they are worth a
  person's time to capture.
* He was told the alternative — treat them as one-run artefacts and delete them once the
  assertions pass — and chose to keep them.

Recorded here rather than left in a message, because it is a decision about his own face
and the next session should find it beside the data instead of taking the data's presence
as consent.

## C.3 — the recorder and the replayer (2026-09-12T03:40Z)

**The tools only.** The three live sequences (empty room; one person arriving,
dwelling, leaving; two people) are the orchestrator's to cue and capture; this
section records what was built, the two commands, where the files land, and the
proof on one short self-recorded clip. **No live sequence with a person in it
was recorded by this session.**

### Both halves are flags on the deployed entry point

`perception-tick` gained `--record NAME` and `--replay DIR`. Neither is a bench
script, and that is Part E's third gate: a bench assembly is what hid a
deployed tick that ran no detector for five parts, so a recorder that was a
bench script would hide the next one.

* `--record` bolts `replay.RecordingIngest` onto `HeadIngest.poll()` and changes
  nothing else — same fetch, same decode, same six stages, same ring, same fault
  line, same summary row.
* `--replay` swaps **only** `HeadFetcher` for `replay.ReplayFetcher`.
  `HeadIngest` still decodes, still builds the `Frame` and the `FrameSlot`,
  still drives `CameraHealth`; `build_stages` builds the same
  `detect, identify, assign, update, room, faces_feed`.

(a) **Record a named sequence**

```
PERCEPTION_STORE_SOCKET= PERCEPTION_MODEL_DIR=/home/ryan/models/hexapod/31 \
PERCEPTION_DECODER=cv2 PERCEPTION_DETECT_SIZE=540p \
PERCEPTION_FACES_PATH=/run/user/1000/hexapod/faces-c3.json \
/home/ryan/.local/bin/uv run \
    --with nvidia-nvimgcodec-cu13==0.9.0.20 \
    --with opencv-python-headless==5.0.0.93 \
    --with tensorrt==11.3.0.99 --with cuda-python==13.4.1 \
    perception-tick --seconds 90 --record 31-c3-one-person \
    --record-note "one person arrives, dwells 30 s, leaves; 45 s of empty room after"
```

(b) **Replay one, with the assertions**

```
PERCEPTION_MODEL_DIR=/home/ryan/models/hexapod/31 PERCEPTION_DECODER=cv2 \
/home/ryan/.local/bin/uv run \
    --with nvidia-nvimgcodec-cu13==0.9.0.20 \
    --with opencv-python-headless==5.0.0.93 \
    --with tensorrt==11.3.0.99 --with cuda-python==13.4.1 \
    perception-tick --replay ~/bench-archive/31/31-c3-one-person \
    --assert-rules --report bench/31/gx10-1/c3-replay-one-person.json
```

`--assert-rules` makes a failed assertion a non-zero exit. `--expect FILE` (or
an `expect.json` beside the sequence) supplies the labelled `n_present` spans.

### Where the files land, and their hashes

```
~/bench-archive/31/<name>/
    meta.json          what the run was; closed out at the end
    manifest.jsonl     ONE ROW PER TICK, in order
    frames/<i>-j<seq>.jpg
    expect.json        (optional) the labelled n_present spans
    faces-replay.json  written by a replay, never the live faces path
```

Per-frame `sha256` is on every manifest row; `meta.manifest_sha256` covers the
manifest, so one hash pins the whole ordering and the per-frame hashes pin the
pixels. `--replay` re-hashes every frame against the manifest before it runs
and exits 2 on a mismatch (`--no-verify` skips it). The tool refuses a
`--record` path under `bench/` and refuses to overwrite an existing sequence
without `--force`: these are golden sequences and they stay for every later
slice. **They contain Ryan's face; they never leave this box, never go under
`bench/`, and are never committed** — the results carry the path and the sha256
only.

**One row per TICK, not per frame.** A 304 (the same frame again), a 503 (the
dark camera) and a transport error are rows with no file. That is what lets the
replay reproduce caveat 8's two signatures instead of a tidied stream of fresh
frames. The ETag, the encoder sequence (`"<salt>-j<seq>"`, rules 10) and the
receive time are on **every** row — the brief needs the first two for C.5 and
the third is the replay's clock.

### The replay's clock is the file times

`replay.ReplayClock` advances exactly once per tick, inside
`ReplayFetcher.fetch()` — the first thing a tick does — to that row's
`recv_monotonic` (rebased to 0 at the first row) and to the wall time parsed
from its `recv_ts`. It is handed to all four places that age:

| | what it drives |
|---|---|
| `HeadIngest(clock=)` | `CameraHealth` — `dark_s`, `frozen_s`, `age_s`, `camera_ok` |
| `PerceptionTick(clock=)` | the cadence, the overrun count, the summary window |
| `build_stages(clock=)` | `TrackManager`, `AnonLedger`, `PeopleModel` |
| `build_stages(wall=)` | `state.room_now.ts` and the `entities` rows' `last_seen` |

`sleep` is a no-op. **Nothing in a replay reads `time.monotonic()` or
`time.time()` for a decision.** Proved twice: by
`test_the_replay_clock_is_the_file_times_and_nothing_else` (a 20 s gap in the
*files* makes the camera `frozen` in a replay that took microseconds), and by
running the smoke clip twice — the 160-tick timeline, the event list and the
check statuses came back **byte-identical**, `ts` included
(`2026-09-12T03:30:31.971Z` … `2026-09-12T03:30:51.831Z` both times).

### The store sink is OFF for both, in code

`--record` and `--replay` force the log sink whatever `PERCEPTION_STORE_SOCKET`
says, and say so on the first line:

```
WARNING perception.tick: --record/--replay: the store sink is OFF
        (results 31, 'why the tick's store sink is OFF for every cell')
```

The reason is the section above this one: a capture with a person in frame *is*
C.2's third cell, and a tick writing `unknowns: 1` into the live brain for its
length re-creates the 02:38Z loop. A replay of one is the same row with older
pixels. Forced in code rather than left to an env value, because the env file on
this box points at the live socket. A replay also redirects the faces feed to
`<sequence>/faces-replay.json`: rebuilding `faces.json` from frames that are
minutes old and writing it where the robot polls would hand the Pi a stale ROI
hint (rules 12).

### The assertions: what is asserted, and what cannot be

Each check names the `docs/rules/perception.md` row it comes from. Where the
brief's wording is the **object** rule, the check asserts the **person** rule and
says so — caveat 4, and B.2.0's "the rules file wins".

| check | rules row | what it asserts |
|---|---|---|
| **R1** people do not ramp | 1, "Linear decay, people" + caveat 4 | every person entity is at persistence **1.0** on its first sighting; none starts at 0.25 and none needs a second sighting to cross 0.35. **The brief's "admit after the ramp" is the object rule**; the person admission rule is R2. |
| **R2** admission | 5, "Enter/leave hysteresis" | `person.enter` is emitted no sooner than **3.0 s** after `first_seen`, and the observed delay is reported |
| **R3** `n_present` at every step | 1 "In-view grace" 4.0 s; 5 "Occupancy"; 13 | on **every** tick (not only the written ones) the published `people`/`unknowns`/`n_present` equal the roster's named and unnamed entities inside the 4.0 s grace |
| **R3b** `n_present` against the room | the brief | the published count against the **labelled** spans in `expect.json` |
| **R4** the dwell wake, once | 5 "One wake per person"; 7 `unknown:<pid>:dwell` | exactly one wake per pid, each at `dwell_s >= 20.0`, and **every one `delivered: false`** |
| **R5** forget after absence | 1 "Forget threshold, people", TTL re-derived to 30 s (B.2.3); 5's 12 s leave hold | `person.leave` no sooner than **42 s** after the last sighting, and — the other half — **no entity that was absent longer than that is still held**. Emitted on a one-viewpoint sequence, which is caveat 4's point. |

**R3 and R3b are two different claims and are kept apart.** R3 proves the
published number is the model's own; R3b proves the model's own number is the
room's. Only the person who cued the capture can supply the second, so with no
`expect.json` R3b reports `cannot-assert` — it never quietly passes on R3.

**A check with nothing to check reports `not-exercised`, never `pass`.** The
smoke clip below reports R1, R2, R4 and R5 that way, with the condition each
one needs: R4 needs 20 s of dwell, R5 needs the recording to continue **42 s
after the person leaves frame** (30 s TTL + 12 s hold). *A capture for R5 must
keep running for at least 42 s of empty room after the walk-out.*

**What cannot be asserted on any sequence this slice can record**, reported on
every run rather than dropped:

| | needs |
|---|---|
| `arrival:<name>` fires on a known person (rules 7) | **a gallery.** B.1.7: no enrolment set, so no track reaches `known` and the wake cannot be minted at all. Asserting the unknown-dwell wake in its place would be asserting a different rule. |
| identity entry / hysteresis / the 300 s re-greet (rules 2, 7) | **a gallery**, same row |
| `person.leave` across two viewpoints (rules 1) | **a second viewpoint.** B.2.1: no head-pose frame in body protocol v1 and no retained previous frame for an LK estimate, so `head_positions_since_seen` is always 0. This is an *object* clause; R5 asserts the person rule, which is not a weakened version of it. |
| the object rules (+0.25, 0.35, < 0.10) | **an object detector** (Part D). Implemented in `persistence.py` and covered as functions by `tests/rules/`; a person sequence must not be used to exercise them. |
| `ANON_THETA` 0.48 is the right bar (rules 5) | **labelled faces.** Untuned seed, 0.38–0.5 bracket. |

### Proof on a short self-recorded clip, through the deployed entry point

`c3-smoke-empty`, 2026-09-12T03:30:31Z, 20 s at 8 Hz, `PERCEPTION_DECODER=cv2`,
TensorRT for both models, **recorded and replayed by the deployed
`perception-tick`**, store sink off.

| | |
|---|---|
| sequence | `~/bench-archive/31/c3-smoke-empty` (26 MB — why it is not under `bench/`) |
| manifest sha256 | `d39651e15324d9839f9df26c0fecc25b1fbfa1e771fe5a8c3fb3af1f7281e79f` |
| rows | **160 ticks**: 113 fresh, 47 unchanged, 0 dark, 0 error |
| span | 19.86 s recorded |
| `tick_started` | six stages named, `tensorrt … plan scrfd_10g_960x544.plan (prebuilt)`, `connection_mode: replay` with `recorded_connection: per-frame` |
| verify | 113 frames re-hashed against the manifest, all match |
| **replayed in** | **1.0 s — 19.6x real time** |
| checks | R3 **pass**; R1, R2, R4, R5 not-exercised (the clip holds no person); R3b + 5 rules cannot-assert |
| report | `bench/31/gx10-1/c3-replay-smoke-empty.json` (timeline, events, wakes, summary, checks) |

**How long a capture of N seconds takes to replay: about N/20, plus ~15 s of
start-up** (the TensorRT plans load and the decoder warms). A 90 s capture
replays in about 5 s of work and returns in well under half a minute. The
speed-up is the pull rate disappearing: the live tick spends 18–19 ms per tick
waiting on the link and the replay reads a file instead.

**A replay is not a latency measurement, and the report says so on the row.** In
a replay's `tick_summary` the `fetch` column is the **recorded** live fetch time
from the manifest while `total` is the replay's own wall cost, which excludes
it — so `total` (8.6 ms p50 here) is *below* `fetch` (18.7 ms p50) and must not
be quoted as a tick latency; C.1 is the latency result. The other stages —
`decode`, `detect`, `identify`, `assign`, `update`, `room`, `faces_feed` — **are**
this box's real costs on these exact frames, which is what finally makes an
honest decoder A/B possible: C.1's two cells did not see the same room, and its
own note says "the decoder question therefore moves to C.3's recorded
sequences". Replaying one sequence with `PERCEPTION_DECODER=cv2` and again with
`nvimgcodec` is that comparison, on identical pixels.

One stage is in a replay that is not in the deployed tick: `observe`, the
timeline recorder, at **0.003 ms p50**. It decides nothing and is named in the
ring.

**A recording run is not a latency measurement either.** The recorder writes
~240 kB per fresh frame synchronously inside `poll()`, which lands in the
tick's `total` column and nowhere else (`fetch` and `decode` are the ingest's
own instruments and are untouched). The smoke recording held **8.000 Hz in, 5.65 Hz
fresh, 0 overruns, 0 faults**, and its `total` p50 of **30.6 ms** sits beside
C.1's 31.2 ms for the same decoder on the live camera — so the writes cost the
capture nothing measurable. It still must not be quoted as a tick latency.

### Tests, lint

`tests/rules/test_perception_replay.py`, 13 tests, all offline (no Pi, no CUDA,
no detector): the per-tick manifest, the file clock (a 20 s gap in the files
freezes the camera in a replay that took microseconds), the hash check, and one
test per assertion including the two that must **fail** — a person minted at
0.25 (the object ramp) and two dwell wakes for one pid — plus one that pins
`not-exercised` rather than `pass` on a short clip. `make test`: **3320 passed,
6 skipped, 1 xfailed** in 92.55 s. `make lint`: clean.

### What C.3 did not do

The three live sequences. The brief's own division: the orchestrator cues the
person and runs the captures; this session built the tools and stopped. Nothing
here was recorded with a person in frame.


## The decoder A/B, on identical frames (2026-09-12T03:46Z)

C.1's two cells could not answer this — they saw different rooms. The replay can: **the
same recorded sequence, frame for frame, decoded two ways.** `31-c3-one-person`, 502
frames, 240 ticks, everything downstream of the decoder identical.

| | decode p50 | detect p50 | **total p50 / p95** |
|---|---:|---:|---:|
| `cv2` | 3.513 | **4.303** | 8.148 / 9.002 |
| `nvimgcodec` (nvJPEG) | **2.317** | 4.870 | **7.575 / 8.337** |

**nvJPEG wins by 0.573 ms per tick at p50** — it decodes **1.196 ms faster** and costs
**0.567 ms more** in `detect`, and the decode advantage is the larger of the two.

**This reverses the reading C.1 invited.** There, `cv2` looked 1.6 ms better; that cell had
an empty room while the nvJPEG cell had a person in it, so the gap was work, not decoding.
**On identical frames the order flips.** Both readings were of real numbers; only one was
of the same room.

**The 0.567 ms that `detect` still pays is the residual device-to-host round trip** — the
frame comes back to the host because `preprocess` is OpenCV (B.1's open item 4). The
`cvtColor` fix removed ~10 ms of it; **what is left is the copy itself, and closing that
with CV-CUDA or cupy would widen nvJPEG's margin rather than create it.**

**`total` here excludes `fetch`** (a replay's fetch is the recorded live value, not work
done now), so the 0.573 ms is the real per-tick difference in production too.

**Recommended default: `nvimgcodec`.** The margin is small and the direction is settled;
the architecture reason — the buffer is already on the device, where the detector will
eventually want it — points the same way as the measurement for the first time tonight.

**The method is the point.** Three attempts at this question: decode timed **alone** (Part
A, chose nvJPEG for the wrong reason), two live cells that **saw different rooms** (C.1,
unanswerable), and **identical frames replayed twice** (here). Only the third could answer
it, and it only exists because C.3 needed a recorder.


## C.2 — what perception costs the speech path (2026-09-12T05:03Z)

Two cells, `bench19-speak`, three clean runs each, no discards. **The comparison is made
over the SPEAK ARM windows, not the cell boundaries** — the cells also contain a blocked
ten-turn arm of different length on each side, and a control spanning those compares two
different quantities of discarded work.

    cell 1 speak arm   04:24:31.045Z .. 04:25:33.876Z    62.831 s
    cell 2 speak arm   04:54:54.147Z .. 04:55:55.947Z    61.800 s   (1.031 s apart)

| | run 1 | run 2 | run 3 | **p50** |
|---|---:|---:|---:|---:|
| **cell 1 (perception OFF)** first chunk | 580.944 | 584.231 | 570.135 | **580.944 ms** |
| **cell 2 (perception ON)** first chunk | 585.566 | 587.321 | 586.409 | **586.409 ms** |
| cell 1 wall s / audio s | 0.7987 | 0.7918 | 0.7918 | **0.792** |
| cell 2 wall s / audio s | 0.7930 | 0.7967 | 0.7949 | **0.795** |

**First chunk +5.465 ms with perception on; real-time ratio +0.003.**

**And the difference is smaller than one cell's own spread.** Cell 1's three runs span
**14.096 ms** (570.135–584.231); the between-cell difference is **5.465 ms**. **At n=3 runs
per cell the effect is inside the noise of a single cell**, so the honest statement is
*"no cost detectable at this n"*, not *"+5.5 ms"*.

### gx10-1's own GPU, which is where perception actually runs

**CORRECTED 2026-09-12T05:20Z. The first version of this subsection is struck.** It read:

    STRUCK:  cell 1 (perception OFF)   power p50 13.68 W   p95 44.08   max 58.12   466 samples
    STRUCK:  cell 2 (perception ON)    power p50 15.04 W   p95 37.34   max 55.77   458 samples
    STRUCK:  -> +1.36 W at p50 on the box running the detector

**Those two numbers are over the GPU sampler's whole ~7.7-minute window. The speech
measurement they were tabled beside is 62 s long.** The other ~87 % of each window is the
`turns` harness, and it did not run alike in the two cells: **37.1 % of cell 1's samples
are at util >= 50 %, against 10.7 % of cell 2's.** So the pair is dominated by unmatched
work and cannot be differenced. **This is the same window fault gx10-2 corrected three of
its own caveats for, one section below — it corrected its span and I did not correct
mine.**

Recomputed over **the same 62 s speak windows the speech numbers belong to**
(cell 1 04:24:31.237-04:25:33.674, cell 2 04:54:54.359-04:55:55.800):

    perception OFF   power p50 11.56 W   p95 11.72   max 11.86   util p50 0 %   62 samples
    perception ON    power p50 14.22 W   p95 15.21   max 15.50   util p50 9 %   61 samples
                     -> +2.66 W and +9 points of GPU utilisation

**gx10-1's GPU is idle through the speak window in both cells** — util p50 *and* p95 are
0.0 % with perception off. That is expected and worth stating: these are `remote-idle`
arms, **TTS runs on gx10-2**, so nothing of the speech path touches this GPU. **The
+2.66 W is therefore perception's standing cost and nothing else** — not an interaction
with speech.

Confirmed independently against the four quiet minutes before speech in each cell, which
share no samples with the window above:

    minute 0   OFF 11.51 W  0 %    ON 14.13 W  9 %    +2.62 W
    minute 1   OFF 11.69 W  0 %    ON 14.25 W  9 %    +2.56 W
    minute 2   OFF 12.08 W  0 %    ON 14.74 W  9 %    +2.66 W
    minute 3   OFF 12.31 W  0 %    ON 15.03 W  9 %    +2.72 W

**+2.56 to +2.72 W across four independent minutes, spread 0.16 W.** The tick at 8 Hz with
TensorRT, six stages, store sink off, costs gx10-1 about **2.6 W standing and 9 points of
utilisation**, on a box that idles near 11.6 W — **about 23 %**. **This is not a null. It is
a small, clearly resolved cost.**

**Confirmed independently by gx10-2 (2026-09-12T05:25Z), which recomputed it from these
CSVs rather than taking the figure:** p50 difference **+2.65 W** against my +2.66, mean
difference **+2.69 W at a pooled SE of 0.074 W — 36.2 SE**. **Thirty-six standard errors is
not near a detection floor**, which is the whole of why importing gx10-2's ~5 W floor onto
this box was the wrong move. Two instruments, one box's raw rows, agreeing to 0.01 W.

### The control, from gx10-2, over the same two windows

| | clauses | sockets | overlaps | cadence | GPU busy | median | mean power | Tier B |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cell 1 | 12 | 3 | **0** | 4.179 s | 21/30 | 96 % | 28.09 W | **0** |
| cell 2 | 12 | 3 | **0** | 4.161 s | 21/30 | 95 % | 28.08 W | **0** |

**Mean power differs by 0.01 W against a pooled SE of 2.49 W — 0.01 SE.** Identical busy
fraction, cadence 18 ms apart, and **Tier B matched at zero in both** because the per-turn
`recall` transactions fall entirely outside the speak arm. STT matched within 3 %
(2,449 against 2,516 B/s), one socket each.

**Stated with its precision, as gx10-2 insisted:** *no effect detectable at this n, with a
**detection floor of about 5 W***. A smaller difference could not have been seen at 30
samples per cell. **A null without a floor reads stronger than it is.**

**What this licenses:** perception running on gx10-1 did not move gx10-2's GPU, its clause
cadence, its socket behaviour or its STT load, over matched ~62 s windows with three runs
each. **What it does not license:** anything about a longer cell, a busier room, or
perception with its store sink on. **Three runs is three runs, not a sample.**

### Three caveats that dissolved when the window was corrected

Raised in good faith from the whole-cell view and **all three artefacts of the wrong span**:
* **Tier B mismatched by an order of magnitude** — 11 large-rx onsets against 1. Over the
  speak arms: **zero against zero.**
* **STT 1.5x higher in cell 2** — over the speak arms: **within 3 %.**
* **+22.281 s to first clause in cell 2** — it is **2.25 s of tick bring-up plus a
  deliberate 20 s warm-up**, a property of the runner's setup and of neither system. **It
  is not a row in either cell.**

**The lesson, which cost four numbers tonight before it was stated: say which window a
number belongs to before computing it.** A correctly measured number in the wrong row is
worse than a missing one, because it survives review — someone re-deriving it gets the
same value and concludes it is sound.

### Blocked: the ten-turn arm, in both cells

`mic_feed` needs a drive row **and** a driven row to join an utterance to its answer
(`mic_feed.py:659`) and got the pair for **3 of 10** in every attempt. **All 23 runs
reached FINAL** — 7 of them `admission:queued` by Part C's queue and completing anyway —
so **the robot answered every utterance and the harness could not match its own inputs to
the answers.** Two attempts per cell, all discarded whole. **C.2's TTFT and decode-rate
half is blocked in both cells equally**, cited to the harness defect, and **not re-taken
tonight**: a TTFT from three joined turns of ten is not a number.

## C.5 — the three latencies, kept separate

For the Phase 5 fallback rule, which needs a measured threshold rather than a guess.

| | value | source |
|---|---|---|
| **perception, per frame** | 12.51 ms p50 empty / 16.01 with a person | the tick's stage ring, B.3/B.5 |
| **the link** | fetch 18.837 / 28.023 / 43.340 ms p50/p95/max | B.5, agreeing with results 15 §E.2's ~21 ms RTT |
| **the Pi's local loop** | 25 Hz tick, 12–15 Hz inference, locked ROI ~17 ms, cold acquire ~53 ms at 5 Hz | rules §12, quoted, **not re-measured** |
| served feed staleness | p50 0.021 s, p95 0.151, max 0.395 | B.5, against the old service's 0.3–1 s |

**perception + link = 31.3 ms p50 / 40.8 p95** — **slower than the Pi's locked tracker and
faster than its cold acquisition**, which is exactly the division of labour 6.3 describes.
**A Phase 5 threshold between ~20 and ~50 ms reproduces it.**

**And `gaze-frame-v2.md`'s `frame_ts` cannot be filled from today's endpoint**: the Pi
serves no frame timestamp, its ETag is a counter and `Date` is 1 s resolution. **That
needs a Pi-side change**, and the proposal's "Freezing it" section should say so.


### Raw artefacts moved out of `bench/` (2026-09-12T05:03Z)

Four store snapshots exceeded the 5 MB rule and were moved to
`~/bench-archive/31/c2-snapshots/` with a `MANIFEST.txt` carrying **sha256, byte count and
original path** for each. `bench/31` fell from **157 MB to 3.2 MB**.

They are the snapshots `mic_feed` takes per arm. The runner archives them for a
**completed** arm; the ten-turn arms here were **discarded**, and the discard path left
theirs in place — so the rule was broken by the failure mode rather than the happy path.
Worth fixing in the runner rather than by hand next time.


## Part F — where perception lives, and why the second arm is now optional (2026-09-12T05:05Z)

**Perception stays on gx10-1.** The decision rests on C.2's numbers rather than on the
plan's expectation, and the numbers are narrow enough to state in full:

    speech path, matched ~62 s windows, 3 clean runs each
      first chunk p50   580.944 ms (off)  ->  586.409 ms (on)    +5.465 ms
      wall s / audio s      0.792  (off)  ->      0.795  (on)    +0.003
      within-cell spread    14.096 ms  --  LARGER than the between-cell difference

    the box that runs the detector, same 62 s windows
      gx10-1 GPU p50        11.56 W  ->  14.22 W                 +2.66 W
      gx10-1 GPU util p50        0 %  ->       9 %               +9 points
      -> a REAL, clearly resolved standing cost (spread 0.16 W over four checks)

    the other box (gx10-2), same windows
      mean power 28.09 vs 28.08 W (0.01 SE), busy 21/30 both, cadence 18 ms apart,
      Tier B zero in both, STT within 3 %, ZERO socket overlaps in both
      -> no effect detectable, DETECTION FLOOR ~5 W (gx10-2's instrument, gx10-2 only)

**The brief said the table would say where perception lives: "the box where the timely
thing it sits beside moves least".** The timely thing — **the speech path** — moved
nowhere detectable on either box. **The host box's GPU did move**, by 2.6 W and 9 points
of utilisation, and that is the price of the placement rather than an argument against it.
**The earlier form of this paragraph said it "moved measurably nowhere on either box";
that was wrong** — it leaned gx10-2's ~5 W floor across onto gx10-1, where the local
sampler resolves 2.6 W without difficulty. **A detection floor belongs to the instrument
that produced it and does not travel between boxes.**

**There is no measured reason to move perception off the box that terminates the head
link**, and the head link is the reason gx10-1 holds it:
the camera pull is 20.91 ms p50 there against 52.42 over Wi-Fi, and a second box would pay
that difference on every frame plus a fabric hop.

**So the gx10-2 arm (C.2.4) becomes OPTIONAL**, not cancelled: it is worth running **only
if Ryan runs the route scripts and wants the comparison**, because its result cannot move
the decision unless perception turns out to cost something this slice could not see. **The
things that would make it worth running are named rather than implied:**
* a **longer** cell — three runs is three runs, not a sample;
* a **busier room** — both cells had a room being transcribed, and Part D's scene gist
  will add Tier B load that perception does not have today;
* perception **with its store sink on** — measured at 0.150 ms p50 but 25.440 ms max
  (B.3), which is the only perception path that reaches the live brain.

**What would reverse this:** any of the above showing a cost to *the speech path* above
gx10-2's ~5 W floor or above the 14.096 ms within-cell latency spread, or the
detector growing (Part D's objects and gist) past what 8 Hz on one GPU absorbs.

**Unfinished and honest:** C.2's TTFT and decode half is blocked in both cells by a harness
defect; C.3's person sequences cannot be captured while the head pans uncommanded and are
**Ryan's choice**; and the empty-room sequence is captured with an asterisk — *"empty in
whatever direction the head happened to be looking"*.

---

# Task 31 results — Part D: objects and the gist (2026-09-12T12:05Z)

## Header

| | |
|---|---|
| box | gx10-1 |
| entry point | `perception-tick`, `deploy/perception.service:187` **verbatim** (the long overlay) |
| store sink | **OFF** — `PERCEPTION_STORE_SOCKET=` → `log (socket disabled)` |
| faces feed | redirected to the cell directory, never `$XDG_RUNTIME_DIR/faces.json` |
| pull | 8 Hz, head link `http://192.168.88.2:8765/camera/latest.jpg` |
| decoder | `nvimgcodec` / gpu, connection `per-frame` |
| raw | `bench/31/gx10-1/partD/` (2.3 MB; nothing over 5 MB) |
| tests | `tests/rules/test_perception_part_d.py`, 29 |

**Provider, off the run's own `tick_started` row** — all three models on TensorRT
off prebuilt plans, no runtime fell back:

    faces detect    tensorrt gpu 11.3.0.99  plan scrfd_10g_960x544.plan,      19,474,108 B (prebuilt)
    faces identify  tensorrt gpu 11.3.0.99  plan adaface_ir101_ms1mv2_b2.plan, 261,242,188 B (prebuilt)
    objects         tensorrt gpu 11.3.0.99  plan yolo_world_v2s_640.plan,      61,536,588 B (prebuilt)
    runtime_attempts: ["tensorrt: ok (11.3.0.99)"] on all three

## D.0 The two rules rows, quoted, because the brief says not to guess them

**The gist cadence** — `docs/rules/perception.md` **section 9**, "Rendering as a pure
function; gist folded at publish", the **"Gist fold"** row. The cadence is in that row's
own *reason* column and nowhere else in the file:

> "The gist engine runs every 60s when the room is active"

and the staleness rule is in the row itself: the fold is *"withheld when `last_good.ts`
older than `180 s`"* (`room_renderer.py:232-238`, `250-270`, `345-397`, `482-513`,
`597-610`). Caveat 14 names the constant: `SCENE_GIST_MAX_AGE_S 180`. **Both carried:
`gist.GIST_EVERY_S = 60.0`, `gist.GIST_MAX_AGE_S = 180.0`.**

**Conflict, recorded rather than resolved silently:** `DESIGN-SUMMARY.md:173` says "scene
gist every 20 s" and `RRROBOT-ONDEVICE-REVIEW.md:118` says "scene gist every 20 s". The
brief says *the cadence the rules file gives*, and the rules file says 60 s. **60 s is
implemented**; the 20 s in the two prose documents is not from the source tree and is not
carried.

**The object model** — `docs/rules/perception.md` **section 11**, "Models as they exist",
the **"Object detector"** row, verbatim:

> YOLO-World-v2 `models/yolo_world.onnx`, vocabulary baked at build
> (`scripts/build_yolo_world.py`, sidecar `.classes.json`), imgsz from sidecar
> (default 640), score `0.35`, class-aware NMS `0.45`; `person` ignored on ingest;
> aliases `laptop`/`monitor` -> `screen`, `water_bottle` -> `bottle`
> — `config.py:75-88`; `object_detector.py:31-250`; `room_model.py:311-353`

and its **rate** — section 10, "Ingest as it exists", the **"Worker cadences"** row:

> object detector `1.0` fps, gated on a person seen within `300 s`
> — `presence.py:126-136`; `config.py:108-110`, `170`

Every number carried at its constant in `perception/detect_objects.py` and
`perception/objects.py`. The **person gate is implemented and off by default**
(`PERSON_GATE_S = 300.0`, `ObjectsStage(person_gate_s=...)` carries it): RRRobot's gate
exists because its detector is CPU ONNX Runtime on a Mac, and gating on a person means the
room model knows nothing about a room until somebody walks into it — the opposite of what
"the shoe by the door" is for (REWRITE-PLAN 6.4).

## D.1 The model had to be re-exported, because there is none on this box

`~/Repos/RRRobot` carries `service/config/yolo_world_vocab.json` (40 classes, version 1)
and **no `service/models/` directory at all**; `scripts/build_yolo_world.py` is not in the
checkout. So the graph was re-exported here, with **that vocabulary verbatim**:

    script     bench/31/gx10-1/export_yolo_world.py
    venv       ~/venvs/perception-objects (its own; NOT the workspace .venv)
    weights    ultralytics/assets v8.3.0 yolov8s-worldv2.pt
               sha256 9b2c17ab6124a913e9b3a5c170617920d91b0f01111a8479da69f00e2cf27792
    exporter   ultralytics 8.3.253, torch 2.14.0+cu130, onnx 1.22.0, opset 17, imgsz 640
    vocabulary set_classes() over the 40 classes of RRRobot's yolo_world_vocab.json
    graph      [1,3,640,640] -> [1,44,8400]   (4 box rows + 40 class rows)
    onnx       ~/models/hexapod/31/yolo_world_v2s_640.onnx        51,304,124 B
               sha256 82322c1ef151d28326e51303a40072779d8b961bf848bcd50106399d21e06bc8
    sidecar    ~/models/hexapod/31/yolo_world_v2s_640.classes.json    822 B
               sha256 7e7d13c4e48432d0cd1a9f019163f191c423bf687e9eb16ce8385a64eeeb92f7
    plan       ~/models/hexapod/31/yolo_world_v2s_640.plan        61,536,588 B, built in 14.9 s
               sha256 beb76097d2618ca4a2f2ff243c5fc093c740cc87d3cdd525f1310071f95bfaf1

**The vocabulary is IN the graph.** YOLO-World's open vocabulary is a CLIP text embedding
the head multiplies against; `set_classes` runs CLIP once at export and writes the result
into the weights. At inference there is no text encoder — a closed-set head over 40
classes — which is what makes it affordable as a tick stage, and why changing the
vocabulary is a rebuild and not a config line.

## D.2 The cell, and its control — both through the deployed entry point

C.1's two cells "did not see the same room", by its own section. Part D therefore does not
difference itself against C.1: it takes **its own control, back to back, same room**.

    cell 1  PERCEPTION_OBJECTS=0 PERCEPTION_GIST=0   6 stages   11:54:17.393Z .. 11:57:19.255Z (181.863 s)
    cell 2  both on                                  8 stages   11:57:24.260Z .. 12:00:26.202Z (181.941 s)

Cell 2's stage list, off its own `tick_started` row:
`detect, identify, assign, update, **objects**, **gist**, room, faces_feed`.

**WHICH WINDOW EACH NUMBER BELONGS TO.** Every tick figure below is one **60 s summary
window** of the ring, named by its own `from`/`to`; three per cell, none pooled. Every GPU
figure is over its **cell's own 181.9 s window** and over nothing else. The gist worker's
`encode_ms` and `call_ms` are **per call**, three per cell, and are **not** in the ring and
**not** in any tick number — they are a third window and are tabled separately.

### The stage ring, per 60 s window, ms

**cell 1 — Part D off** (`11:54:19.089`–`11:55:19.103`, `11:55:19.104`–`11:56:19.116`, `11:56:19.118`–`11:57:19.090`)

| stage | w1 p50/p95/max | w2 p50/p95/max | w3 p50/p95/max |
|---|---|---|---|
| fetch | 16.885 / 23.575 / 33.987 | 17.254 / 23.877 / 30.768 | 16.899 / 23.731 / 38.722 |
| decode | 3.971 / 4.092 / 4.993 | 4.012 / 4.105 / 4.165 | 3.977 / 4.113 / 4.179 |
| detect | 5.019 / 5.443 / **94.003** | 5.097 / 5.460 / 6.107 | 5.047 / 5.494 / 5.910 |
| identify | 0.001 / 0.001 / 0.001 | 0.001 / 0.001 / 9.622 | 0.001 / 0.001 / 0.016 |
| assign | 0.019 / 0.025 / 0.071 | 0.020 / 0.030 / 0.077 | 0.021 / 0.025 / 0.079 |
| update | 0.014 / 0.016 / 0.039 | 0.015 / 0.032 / 0.183 | 0.016 / 0.020 / 0.048 |
| room | 0.169 / 0.275 / 0.420 | 0.253 / 0.308 / 0.501 | 0.257 / 0.303 / 0.512 |
| faces_feed | 0.360 / 0.409 / 2.277 | 0.373 / 0.408 / 2.286 | 0.366 / 0.405 / 1.511 |
| publish | 0.003 / 0.004 / 0.027 | 0.004 / 0.004 / 1.430 | 0.003 / 0.004 / 1.472 |
| **total** | **26.188 / 32.783 / 118.118** | **27.217 / 34.107 / 40.890** | **26.593 / 33.809 / 48.570** |
| ticks / in_hz / fresh_hz / overruns | 480 / 7.998 / 5.399 / 0 | 480 / 7.998 / 5.399 / 0 | 480 / 8.004 / 5.636 / 0 |

**cell 2 — Part D on** (`11:57:26.008`–`11:58:26.035`, `11:58:26.037`–`11:59:26.165`, `11:59:26.167`–`12:00:26.009`)

| stage | w1 p50/p95/max | w2 p50/p95/max | w3 p50/p95/max |
|---|---|---|---|
| fetch | 17.060 / 23.485 / 36.375 | 17.618 / 23.999 / 35.438 | 17.250 / 24.211 / 34.040 |
| decode | 4.007 / 4.126 / 5.022 | 4.034 / 4.105 / 4.226 | 4.019 / 4.104 / 4.231 |
| detect | 5.091 / 5.484 / 38.387 | 5.061 / 5.487 / 5.753 | 5.092 / 5.479 / 5.944 |
| identify | 0.001 / 0.001 / 0.007 | 0.001 / 0.001 / 9.699 | 0.001 / 0.001 / 0.002 |
| assign | 0.019 / 0.021 / 0.078 | 0.020 / 0.030 / 0.083 | 0.021 / 0.025 / 0.051 |
| update | 0.014 / 0.016 / 0.043 | 0.018 / 0.030 / 0.185 | 0.014 / 0.016 / 0.042 |
| **objects** | **0.140 / 5.895 / 7.675** | **0.185 / 6.008 / 7.474** | **0.230 / 6.037 / 6.819** |
| **gist** | **0.003 / 0.004 / 0.038** | **0.003 / 0.004 / 0.032** | **0.003 / 0.004 / 0.029** |
| room | 0.280 / 0.381 / 1.595 | 0.347 / 0.516 / 0.666 | 0.350 / 0.474 / 0.627 |
| faces_feed | 0.365 / 0.415 / 2.301 | 0.351 / 0.402 / 1.763 | 0.352 / 0.404 / 2.502 |
| publish | 0.004 / 0.004 / 0.019 | 0.003 / 0.004 / 1.785 | 0.004 / 0.004 / 1.988 |
| **total** | **27.445 / 36.930 / 71.073** | **28.088 / 37.386 / 49.541** | **28.000 / 36.432 / 45.034** |
| ticks / in_hz / fresh_hz / overruns | 480 / 7.996 / 5.664 / 0 | 481 / 8.000 / 5.771 / 0 | 479 / 8.004 / 5.682 / 0 |

**`objects` p50 0.14–0.23 ms and p95 5.9–6.0 ms is not a tail — it is the 1 fps
cadence.** The stage runs the detector on **one tick in eight** and on the other seven it
only ages the model and checks whether a row is due. So p50 is the cheap seven and p95 is
the one that infers; the detector's own cost is **about 6 ms** and the arithmetic is
`6 ms / 8 ticks ≈ 0.75 ms` amortised per tick, which is what shows up in the totals.

**`gist` p50 0.003 ms / max 0.038 ms is the whole tick-side cost of the gist**, because the
stage hands the worker a *reference* to the frame `detect` already copied to the host and
returns. The Tier B call is D.4 and is a different window.

### Against the 97 ms gate

| | p50 | p95 | max |
|---|---|---|---|
| cell 1, 6 stages (3 windows) | 26.19 – 27.22 | 32.78 – 34.11 | 40.89 – 118.12 |
| cell 2, 8 stages (3 windows) | 27.45 – 28.09 | 36.43 – 37.39 | 45.03 – 71.07 |
| **Part D's cost** | **+1.26 to +1.41 ms** | **+2.6 to +4.2 ms** | — |

**97 ms holds, at the rules file's cadences, with no cadence reduction.** p95 36.4–37.4 ms
is **2.6x headroom**, against C.1's 2.2–2.4x on six stages. **Zero overruns in all six
windows.** The brief's fallback — "if the tick cannot hold 97 ms with these, they run at a
lower cadence and the results say so" — **is not taken**: objects run at the rules file's
1.0 fps and the gist at its 60 s.

**The two maxima are not Part D's and must not be read as its tail.** Cell 1 window 1's
118.118 ms total is a `detect` max of **94.003 ms** on the first window of a fresh process
— TensorRT's first executions — and cell 1 is the cell *without* Part D. Cell 2's largest
total is 71.073 ms, also in its first window. The steady-state maxima are 40.9–48.6 (cell
1) and 45.0–49.5 (cell 2).

### GPU, over each cell's own 181.9 s window and nothing else

| | power p50 | p95 | max | util p50 | util p95 | samples |
|---|---|---|---|---|---|---|
| cell 1 (Part D off) | 12.38 W | 12.78 | 12.98 | 0 % | 3 % | 181 |
| cell 2 (Part D on) | 12.58 W | 13.02 | 13.26 | 3 % | 7 % | 181 |
| **difference** | **+0.20 W** | +0.24 | +0.28 | **+3 points** | +4 | — |

**This is NOT differenced against C.2's +2.66 W**, which is a different window, a different
cell pair and a different question (perception on against perception off). C.2's own
corrected subsection is the reason that sentence is here.

**+0.20 W at p50 is close to this sampler's resolution and is stated as such**: the two
cells' 1 Hz traces overlap heavily (cell 1 max 12.98, cell 2 p50 12.58), so the honest
statement is *"a small cost, resolved in utilisation more clearly than in watts"* — util
p50 moved 0 % → 3 %, which is the 1-in-8 detector tick.

## D.3 What the in-memory frame actually saves

`bench/31/gx10-1/partD/fetch_vs_memory.py`, 30 iterations, 11:43:58Z, **the brain's own
`camera.fetch_frame` and `camera.downscale` imported and called**, not modelled, against
the same endpoint the tool is configured for.

| path | stage | p50 | p95 | max |
|---|---|---:|---:|---:|
| HTTP (the camera tool today) | fetch (GET) | 23.060 | 29.655 | 37.557 |
| HTTP | downscale (Pillow decode + fit + encode) | 15.100 | 15.232 | 17.178 |
| HTTP | **fetch + downscale** | **38.744** | **44.767** | 52.627 |
| (reference) | `cv2.imdecode` of the same frame | 3.517 | 4.024 | 4.143 |
| in memory (Part D) | `downscale_jpeg` (fit + encode, **no decode**) | **1.956** | **2.171** | 2.178 |

**The saving is 36.79 ms p50 / 42.60 ms p95 per gist call.** Two halves, and the second is
the one easily missed:

* the **GET** — 23.06 ms p50 on the head link, which nobody pays twice now;
* the **second decode** — the tick has already decoded this frame for the face detector,
  so the gist reuses a decode that was going to happen anyway. Pillow's decode-and-encode
  is 15.10 ms p50 against cv2's 1.96 ms encode-only.

Against the brief's two expectations: C.1's `fetch` 19.3 ms p50 and results 31's camera
pull 20.91 ms p50 on the head link. **Tonight's same-endpoint fetch measures 23.06 ms p50**
— higher than both, on the same link, at 11:43Z. Not investigated; recorded so the number
in this table is not quoted as agreeing with numbers it does not agree with.

Also smaller on the wire: the in-memory path sends **34,188 B** against the HTTP path's
**49,710 B** for the same 640x360 frame at quality 85 — different encoders (cv2 against
Pillow with `optimize=True`), not a different picture.

## D.4 The gist calls themselves — a third window, three calls

| call, cell 2 | encode_ms | **call_ms (Tier B)** | jpeg B | prompt tok | completion tok |
|---|---:|---:|---:|---:|---:|
| 11:57:26.078Z | 6.273 | 4567.075 | 34,777 | 306 | 88 |
| 11:58:26.162Z | 1.692 | 3232.266 | 33,534 | 306 | 62 |
| 11:59:26.164Z | 3.217 | 4572.027 | 44,368 | 306 | 88 |

**Three calls in 181.9 s, which is the 60 s cadence, and all three returned prose.** Tier B
is `http://192.168.200.2:8004`, model `tier-b`, keyed, **priority 1**. One call's text, as
returned:

> "A corner of a room is shown with a black bookshelf filled with records on the left. On
> the right, a blue tower speaker stands on the floor next to a black cabinet topped with
> red and silver audio equipment…"

**3.2–4.6 s per call, on a worker thread, is why the gist is not in the tick.** It is
0.003 ms of tick and ~4 s of Tier B, and the two numbers are never added.

## D.5 What went into `entities`, and what the ACL let through

Cell 2 emitted **32 `object.enter` rows** and **1,026 `entities` writes** over 181.9 s;
cell 1, with Part D off, emitted **10** (people only). A row, verbatim off the log:

    entities/obj:headphones:4  writer=perception.objects
      {"kind": "object", "label": "headphones", "confidence": 0.4814,
       "last_seen": "2026-09-12T11:57:28.408Z", "source": "head",
       "frame": "head_camera", "yaw": 0.477}

`brain/src/brain/store/acl.py` `PERCEPTION` admits `entities` with `kind` in
`{person, object}` and the columns `{kind, label, x, y, z, yaw, frame, last_seen,
confidence, source}` — **the row uses seven of those ten and no others**, and
`PERCEPTION.check("set", …)`, the same call `StoreServer` makes, is asserted on a real row
in the tests. What is therefore **not** written, because the ACL has no column for it: the
detection score, the bbox, the sighting count, the grid cell — those stay in memory and on
the `object.enter` ledger row. `x`/`y`/`z` are never written, for `IDENTITY_TF`'s reason
(`blocks.py:282-305` reads them as **metres in the map frame**).

`writer` is **`perception.objects`**, not `perception.room`: rules 1 opens with "Two
writers: the tick loop for people, the object worker for objects", so the row says which.

**Classes seen in this room**, first run: shelf, armchair, desk, poster, bottle, mouse,
keyboard, headphones, lamp_shade, lamp_base, toy_airplane, microphone_stand.

### One bug found by the first cell and fixed, and it is B.3's bug one table over

An object's `confidence` **is** its persistence, which decays on every tick. The first
version keyed the "has it changed" mark on it, so `obj:shelf:1` was written at 0.4748,
0.4728, 0.4712 **on three consecutive ticks** — one row per object per tick, forever,
which with the store sink on is 8 writes a second per object into the live brain, each one
firing the markdown view hook. That is exactly the fault `RoomStage._signature_of` was
written against ("a bearing and an age move on EVERY tick"). **Fixed with B.3's own rule
rather than a new one**: written when a consumer-visible thing changes — the label, the
bearing to within a degree — and otherwise on `RoomStage`'s 5 s heartbeat, which is what
carries the decayed confidence.
`test_a_decaying_confidence_is_never_by_itself_a_reason_to_write` pins it.

**Still worth watching when the sink goes live:** at the ~30 objects this room admits, the
5 s heartbeat alone is about **6 `entities` writes a second**. That is a cadence question
for whoever enables the unit, not a bug, and it is on the record here rather than
discovered later.

## D.6 The bearing — reused, not re-derived, with a worked example

`pixel_scale.focal_px` and `room.bearing_rad`, both from Part B.1 and unchanged:

    f_x   = (W/2) / tan(HFOV/2) = 960 / tan(49 deg) = 834.52 px   at W = 1920
    theta = atan((cx - W/2) / f_x)                                 + right, 0 on the optical axis

**Worked, on a real row.** `obj:headphones:4` sat at bbox centre `cx = 1391.3` px in the
decoded 1920x1080 frame:

    theta = atan((1391.3 - 960) / 834.52) = atan(0.5168) = 0.4770 rad = 27.33 deg to the right

which is the `"yaw": 0.477` on the row above. The frame is **`head_camera`**, not `map` and
not the robot — nothing on this slice knows where the head was pointing (body protocol v1
carries no head-pose frame), which is the same statement B.3 made about people and the
reason `x`/`y`/`z` stay empty.

**A real limit, seen in the data:** a wide class like `shelf` keeps one entity across
sightings whose box centre moves a long way, so its `yaw` swings — `obj:shelf:1` was
written at 0.0152, then −0.0523, then −0.5212 rad within four seconds. That is rules 1's
match rule working as written (same class, cell wins, then IoU ≥ 0.25) on a class whose
instances are large and overlapping. **A bearing to a shelf is a weaker claim than a
bearing to a bottle**, and there is no depth and no map frame this slice to make it
stronger.

## D.7 What is NOT done, and is named rather than implied

1. **The rules 9 structured fold.** Section 9 folds `notable_objects`, a `one_liner`
   (≤140 chars) and up to 3 `scene_words`. The brain's describe call returns **prose**, and
   there is no JSON schema behind it. The prose is carried as one field, `text`, on
   `state.room_now.gist`, withheld past 180 s as the row requires. Turning it into the
   three fields is a gist *engine*, which the brief did not ask for.
2. **`object.leave` cannot fire**, inherited from B.2: `persistence.object_should_leave`
   needs `head_positions_since_seen >= 2` and `Viewpoints` is frozen at one. An admitted
   object decays to confidence 0.0 and stays as a row; a never-admitted flicker drops
   silently, which is the other half of the same rules row and has no viewpoint clause.
3. **No object encoder, no instance gallery, no characterization.** DINOv2-small
   (rules 11), the `instance_id` precedence (rules 8) and the enrichment worker are not in
   this slice.
4. **No speech arm.** C.2's cells carried `bench19-speak`; this one does not. The standing
   rule is no test run and no turn during a measurement arm, and the brief's question —
   whether the tick holds 97 ms with these two stages — is answered by the ring. **What
   Part D therefore does not license: anything about what the gist costs the speech path.**
   The gist puts a 3–5 s Tier B call on gx10-2 every 60 s at priority 1, and *that* is the
   number a later cell owes.

## D.8 Tests, lint, and the live tree

    uv run pytest tests/rules/test_perception_part_d.py          29 passed
    uv run pytest tests/rules/test_perception_room.py \
                 tests/rules/test_perception_ingest.py \
                 tests/rules/test_perception_replay.py \
                 tests/deploy/test_perception_unit.py            85 passed
    uv run ruff check perception/src/perception/                 All checks passed
    uv run python -c "import brain.app"                          ok
    uv run python -c "import perception.tick, perception.objects, perception.gist"  ok

`pgrep -a pytest` was empty before each run; no test ran during either cell. No dependency
was added to any `pyproject.toml` — the object detector rides the unit's existing
`--with tensorrt` overlay, and the gist uses `http.client` and `json` from the standard
library.

## D.9 Four things in the brief that are wrong, and one instrument that was

1. **"the brain's existing gist call" — there is no gist call in this brain.**
   `grep -w gist` over `brain/`, `mind/` and `perception/` finds the word only in prose:
   `REWRITE-PLAN.md:938` (the plan item), `scheduler.py:138`/`171` ("the scene gist when
   perception exists", registered as a name with no job) and `camera.py`'s own docstring.
   What exists is the **`camera` tool**. Part D reproduces that call field for field —
   `DESCRIBE_SYSTEM` verbatim, 640 px, quality 85, `max_tokens` 220 — with **one deliberate
   difference: priority 1, not the tool's 0**. `camera.py`'s 0 is commented "The turn that
   called this is already waiting on it". Nobody waits on a gist, and REWRITE-PLAN 6.1 and
   `scheduler/hold.py` put the gist on the ambient side of the hold.
2. **"Tier B is on gx10-2 at 10.0.0.46 over Wi-Fi, not the 200G fabric" — the reverse.**
   `10.0.0.46:8004` and `:8001` both refuse the connection. The live `BRAIN_TIER_B_URL` is
   **`http://192.168.200.2:8004`**, the fabric, and it answers (`/health` 200; `/v1/models`
   401 without a key, 200 with `BRAIN_TIER_B_KEY` from `~/.config/hexapod/brain.env`).
   All three gists went over the fabric.
3. **The ACL is at `brain/src/brain/store/acl.py`, not `brain/store/acl.py`.** The
   `kinds={person, object}` claim itself is correct, and the column set is tighter than the
   brief implies — see D.5.
4. **`~/.config/hexapod/perception.env` does not exist.** `deploy/perception.service` takes
   it with a leading `-`, so the unit starts without it and every setting is the code
   default. Nothing was broken by this; it means the deployed tick today has **no Tier B
   URL in its environment**, so `build_stages` attaches no `gist` stage and records why
   (`"no tier b url (PERCEPTION_GIST_URL / BRAIN_TIER_B_URL is unset)"`). The cells supplied
   it explicitly. **Enabling the gist on the unit is one line in that file**, and it is not
   written here because writing the unit's env is not this part's to do.

**And the instrument:** the first run of cell 2 logged the gist row as
`json.dumps(...)[:600]`, which cut two of the three rows mid-string — so `encode_ms` and
`call_ms`, the two numbers the cell exists to report, were **not in the record**, and a
lenient parser silently kept the one row that fitted. **Both cells were re-taken** after
the truncation was removed (`run1-truncated-*` keeps the first run). A truncated instrument
reads as a missing measurement, and a parser that swallows a decode error reads as a
smaller sample.

## SUPERSEDED NOTE, 2026-10-25 07:13Z (planning session; the text above is left as written)

The objects row of the Part E table ("`object_should_leave` is unsatisfiable: an object can never be forgotten", pinned by `test_one_viewpoint_so_object_leave_can_never_fire_this_slice`) was true when written and is false since E.2: `object.leave` has a writer (197,762 rows all-time by 2026-10-24, results 277 section 6) and the test was renamed in 274 step 6 because its name asserted a "never" that no longer holds. A grep that lands on the row above lands on history, not the architecture; `docs/architecture/personality.md` section 2 is current.
