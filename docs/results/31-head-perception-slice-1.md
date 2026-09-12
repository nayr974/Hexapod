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
