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
