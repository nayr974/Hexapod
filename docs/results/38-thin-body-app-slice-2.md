# Results 38: the thin body app, slice 2: the eyes and the neck

`gx10-1`, 2026-09-14. Brief: `docs/tasks/38-thin-body-app-slice-2.md`.
Raw under `bench/38/gx10-1/`. Follows results 37 (slice 1 complete at `cf38b2e`).

---

## Part A: the body's rules, extracted before anything is lifted

**Read-only throughout. Nothing was lifted, nothing on the robot was touched, no
unit was restarted.** Two files, **288 rules**:

| file | rules | sections | lines |
|---|---|---|---|
| `docs/rules/body-motion.md` | 194 | 18 (+ 9a, added later the same day) | 663 |
| `docs/rules/body-camera.md` | 94 | 11 | 305 |

Both are in `docs/rules/perception.md`'s format: rule | value | source file:line |
reason quoted and dated | port note (**carry** / **re-derive** / **drop**).

### A.1 The checkout is the installed app, byte for byte — today

All 13 cited source files were unzipped from
`body/env/wheels/rrrobot-0.2.566-py3-none-any.whl` and diffed against the RRRobot
checkout at `487a4db`: every one identical. So every line number in both rules
files is verified against **what actually runs on the robot**, not against a tree
that may have drifted.

**That fact has a short shelf life.** It is true on 2026-09-14 and stops being
true the moment anyone deploys. A later reader must re-check it rather than
inherit it.

### A.2 The porting trap, and it is the reason Part A happens first

`camera_worker.py:89` documents the WAITING attention weight as a fixed `0.8`.
`camera_worker.py:1791-1809` explains at length that **the 0.8 step-down WAS the
head ping-pong bug**:

> "A sub-tick drop with the old step-down (1.0 → 0.8) caused the other voices
> (Breathing etc.) to immediately pull the head slightly toward neutral; the next
> tick's re-acquisition snapped it back to 1.0 and the head jumped back to the
> face. Done ~1×/s during sustained motion this reads as the head
> 'ping-ponging between current and last positions'."

What runs is a linear `1.0 → 0` decay over the 5 s `face_lost_delay`, where a
single-tick drop costs about **0.008** of weight. Both lines were read by hand.

**A porter implementing the docstring re-introduces a bug that was already found
and fixed once** — and it would surface exactly in Part F, where Ryan is judging
whether the head follows him. Carried into the Part D brief by name.

Thirteen further comment-vs-code disagreements are in `body-motion.md` section 17.
The one most likely to bite: `emotion_specs.py`'s soft-limit crib — the file every
spec author edits — lists pre-raise body-yaw ±60° and antenna ±155° against the
live ±92°/±172°.

### A.3 Two numbers the plan carried are wrong

| | the plan said | measured | command |
|---|---|---|---|
| the motion tests | 2,400 lines (REWRITE-PLAN 6.6 line 1160) | **3,039 lines**, 163 test functions — low by 27 % | `wc -l robot/tests/motion/test_*.py` |
| `HEAD_TRACKER_TYPE` | (implied coral) | code default is **`"mediapipe"`**; the deployed `.env` overrides it | — |

The tracker default matters to Part D: putting the Coral tracker behind a flag
that is **off returns the code to its own default**, which is a smaller claim than
the brief was making. Results 37 C.1 found the sidecar live because the robot's
`.env` turns it on.

The plan's number is the planning session's to correct; this worker did not edit
`REWRITE-PLAN.md`.

### A.4 The motion tests can come as-is, with no test-only dependency

They live **outside `body/src/body/`**, so the stdlib-only AST checker
(`tests/body/test_shell_packaging.py::test_every_import_is_the_standard_library`)
never sees them; `numpy` and `pytest` are already in the shared `.venv`.

The only `scipy` reference in all 3,039 test lines is a **dead import** —
`test_voices_phase_c.py:9`, `from scipy.spatial.transform import Rotation as R`,
where `R` occurs exactly once, on that import line (verified: `grep -c '\bR\b'`
returns 1). `motion/voices.py:51` carries the same dead import, plus exactly one
numpy call at `:420` (`np.deg2rad(30.0)`), so **a two-line edit makes its 1,656
lines stdlib-only**. Five of seven modules already are. Only `manager.py` needs
real work (`reachy_mini` + `rrrobot.config`), which is Part D.1 regardless.

The estimate that **139 of 163 tests run unchanged**, the other 24 needing
`FakeRobot` re-shaped, is carried **as an estimate**: nothing has been run.

### A.5 Deliberately not carried

The Coral tracker's rate. "~18 FPS" is a **comment** at `coral_tracker.py:12` with
no measurement on this box, and it is recorded as a comment with a do-not-carry
note. If Part D's flag decision wants a number it must be measured in window 2.

Values with no recorded reason are marked `reason not recorded` rather than
rationalised — among them the `0.4` soft-limit restitution, `BASE_WEIGHT 1.5` and
`MAX_INTENSITY 1.5`. Most RRRobot commits are one word with an empty body, so
nearly every reason in both files is quoted from a code comment rather than from a
commit.

### A.6 A correction made during Part A

`body-camera.md` first said gx10-1 held no copy of the robot's live `.env`, citing
results 37 **B.1.3**. That was wrong and was relayed to the planning session as
fact before being checked: B.1.3 is the read that **found** the gap; **B.1.8** is
the step that **closed** it, pulling the file to `body/env/robot.env` at
2026-09-14T03:02:50Z (12,934 bytes, sha256
`63cd6722486a217c2af74abd7f49137f981a9aa92ad05af00b8ac26537232f31`, gitignored
because it carries tokens). Caught by the planning session.

Re-read from that copy, the useful result is **which keys are absent**:

| key | live | line |
|---|---|---|
| `RRROBOT_OWN_CAMERA` | **`1`** — set, on | `robot.env:102` |
| `REACHY_CAMERA_MODE` | **commented out** | `robot.env:101` |
| `RRROBOT_LORES_FPS` | absent → code default 15 | — |
| `RRROBOT_JPEG_FPS` | absent → code default 8 | — |
| `ASD_BINDER_ENABLED` | **`false`** | `robot.env:194` |

The last confirms **wedge 2's fix is live on the robot**, not merely committed.

### A.7 The codec wedge happened twice, and the second falsified the first's fix

The rule "no third branch" is right. **The reason recorded in the code is not.**

* **Wedge 1** (~2026-07-10, the daemon): a teed JPEG branch killed *every* branch
  — "lores + full-res + jpeg all stopped delivering — sockets bound, zero frames,
  stuck pre-PLAYING" (`daemon_main.py:239-240`). Never root-caused;
  `ENABLE_JPEG_BRANCH = False` to this day (`:244`).
* **The avoidance**: move the media path in-process, on the stated theory that the
  wedge was "specific to the daemon's IPC-sink topology … an in-process pipeline
  with plain appsinks does not have it (verified standalone)"
  (`camera_pipeline.py:18-22`). **That verification was of two branches.**
* **Wedge 2** (2026-09-06 / 09-11 / 09-12, the app): the in-process pipeline with
  plain appsinks wedged the same `bcm2835-codec` three times, running **three**
  branches. The kernel named the thread — `queue2:src` in `D` state in
  `v4l2_m2m_fop_poll`, blocked past 1208 s (results 34) — and `queue2` is the
  960×540 ASD HD branch. Fixed by `ASD_BINDER_ENABLED=false`.

**The in-process topology immunised nothing.** Two branches have been shown to
work; three have been shown to wedge; the rule that carries is **empirical, not
mechanistic**, and the code's own comment is the thing that would mislead an
implementer.

### A.8 There is no camera health surface at all

No fault counter, no health flag, no `get_bus()` / `add_signal_watch()` anywhere
in `robot/src/rrrobot/*.py`, no watchdog. The staleness check is silent and
per-read. And the 10 s throughput counter sits **after** the blocking
`pull-sample`, so **the one line that would print `0.0 Hz` can never print** — a
wedge is precisely the condition that stops it being reported.

That is this week's recurring family — a check that cannot fail — and it is why
both wedges were found from the kernel log rather than from the app. Carried into
Part C as Pi-side item 11.

Also confirmed **by absence**: there is no frame timestamp anywhere on the Pi's
camera path. The only frame identity is an integer counter. That is why results 37
C.2 was never measurable and what Part C's `frame_ts` closes.

---

## Part B: the brain's side of v2

Landed at `e9a0095`, **published** by an announced brain restart. Everything below
is on the deployed brain now.

### B.1 The brain says who it is

    brain_id     hexapod-a0f61bf09f7d   (minted)
    instance_id  73167c632c98

`brain_id` is minted once at random into the brain's **own store**
(`state.brain_id`, `hexapod-` + 12 hex) and read back on every later start;
`BRAIN_ID` in the environment overrides it. It is **not a hostname and not an
address**, which is contract 2.0's entire point: the identity that matters is *the
brain that owns this robot's memory*, so gx10-2 gets a different one for free.

The reason is cited, not asserted — results 09 finding 15: a stale `.env` silently
re-homed the robot to a different brain on this LAN for ~90 s, **accepted with no
credential asked on either end**. Task 10's token answers "may this body connect"
and says nothing about *which brain answered*.

`instance_id` changes per brain process, which is how a body learns its per-run
state belongs to a brain that is gone.

Readable off the running process at `GET /health` → `body.brain_id`, **because a
log rotates**. If the store cannot be read or written the value on the wire is
`unstable-<hex>` with an ERROR log, and a body that has pinned an id refuses it —
2.0's "does not degrade and does not carry on", applied to the one case where the
brain genuinely cannot prove who it is.

**`hello` is opt-in on `build_app`, and the seen-to-fail is the reason.** Forcing
it unconditional **fails 8 tests in `tests/contract/test_body_protocol_v1.py`** —
the deployed app's way back.

**Nothing is enforced on the robot yet.** The robot's `.env` has no
`REACHYD_BRAIN_ID` (results 37 C.8), so `Config.brain_id is None` and the shell
reports the id without checking it. Minting changed nothing on the robot.
Enforcing it is a **Part F** step under Ryan's standing word, with the way back
written first.

### B.2 The two-sided check, and the pattern it sets

The brain's **real** `/robot` socket bytes are fed to the **real** shell —
`body.frames.apply`, then the whole `BrainLink` receive loop with a scripted clock.
`identity_verified` goes true, `hello_seen 1`, `hello_missing 0`, and results 37
C.7's lapse line is absent from the log.

**The paired seen-to-fail** drives the same harness against a brain built with no
identity — which is today's brain — and the C.7 line appears, `identity_verified`
`False`, `hello_missing 1`.

**Nothing is retyped in either direction.** That is the point, and it is the
weakness in `tests/body/test_shell_link.py`, where the `hello` is typed by hand: a
hand-typed frame proves the test author's belief about the wire, not the wire.
This harness is the form every two-sided check in this phase follows from here.

**Still owed on the robot**: that the shell's journal on the Pi actually stops
printing the lapse line. Part F.

### B.3 `pose`, `touch`, `imu_event`

`pose` → `state.body_pose`, replaced every frame. The store socket is
request/reply with perception as the **client**, so the brain cannot push; it
writes where perception will `get`.

**One ledger row per CHANGE of `moving`, never per frame.** A 22-frame feed writes
**3** rows; a row per frame would be ~36,000/hour for a still head. The first pose
of a process is a transition from unknown and is recorded once, and the edge
detector is per **process**, so a reconnect writes no spurious edge. Rows carry
`held_s` — how long the previous state lasted — which is what Part F reads a
move's completion out of.

`touch` and `imu_event` are edges: one row each, with the body's own `ts`
re-attached by the dispatcher (`v2.parse` drops it on those two because the frozen
contract tests assert their data dicts by exact equality, and `ledger.ts` is the
brain's **receive** time, not the edge).

Rows wear `source: "gateway"`, `writer: "brain.body"`, `json.event` =
`body.pose` / `body.touch` / `body.imu_event`. A new `body` source would be a
`ledger` rebuild plus FTS (migration 0005's cost) and is **deferred deliberately**:
`gateway` already means "this process talking about itself", and
`recall.LEDGER_SOURCES` excludes it, so none of this can reach the model as a
memory.

**The `pose` reader is Part E.2 and does not exist yet.** Recorded as *unexercised*
in the module docstring and in both `row_keys` modules — not as implemented.
CLAUDE.md's rule, after two tonight-correct-looking pieces of code were found wrong
on the first night they could run.

New keys are mirrored in `brain/row_keys.py` and `perception/row_keys.py` and
registered in `tools/row_keys_lint.py`. **The lint was seen to fail**: planted
literals in `telemetry.py` gave `2 literal(s) … where a constant exists`, exit 1;
restored, clean, exit 0.

`status` is untouched and still accepted by falling through, exactly as results 37
C.3 measured. With `telemetry=None` the three frames fall through with no effect:
a brain without a sink is a v1 brain on this point.

### B.4 `look_at` from the brain

`LookAtTap` accumulates each run's delta text and, on the first **complete**
`[LOOK:<ref>]`, resolves through `perception_views.object_bearing(store, ref,
persons=False)` and emits one `look_at` with `kind`.

**Matching on accumulated text makes contract 4.3's split-tag fault structurally
impossible**; the test drives `"[LO"` + `"OK:shelf]"` and asserts neither half
parses alone.

The person branch is **off twice** — the route's own
`PERCEPTION_OBJECT_BEARING_PERSONS` and `LOOK_AT_PERSONS` here — so flipping one
does not silently flip the other. The test shows the switch rather than the
silence: the same ref answers `kind: person` with `persons=True` and nothing with
`persons=False`.

**The Pi's own floor is applied**: `bearing_conf < 0.25` → no frame, so the brain
never commands a look `core_tools._try_object_look` would have refused; `found:
false` → no frame, leaving the Pi's live fall-through selector where it is.

`pitch_deg` is `0.0` — the route's `elevation_rad` is `None` on every answer it can
give. A floor, recorded, not a measurement.

### B.5 The old app was verified before publishing, not assumed

The brain now sends `hello` to a v1 app that has never seen one. Before restarting,
`rrrobot`'s `brain_bridge.py` `_on_frame` was read **in the code that runs on the
robot**: a chain of `if t == ...: return` that falls off the end with no `else`, no
raise and no log, ending at the comment *"tool_result and any other frames are not
part of the speech path"*. So the frame is silently ignored. Contract v1 §12 says
the same ("Unknown frame types are ignored on both sides").

Confirmed after the restart from the Pi's journal: no complaint of any kind.

The `[LOOK:<ref>]` tag is **not** stripped from `assistant_delta` (contract 4.3's
plain text is a later slice's), so the deployed app receives the same bytes it
always did — asserted byte-for-byte.

### B.6 The publish

    make units-install                     2026-09-14T06:35:31.870Z
    systemctl --user restart brain         2026-09-14T06:35:38.065Z, 0.248 s
    tree clean at 620e2cb

Unit settings read from `systemctl --user show`, never from the file:
`TimeoutStopUSec=10s`, `KillMode=control-group`.

The robot's side of it:

    06:35:38,094  robot robot-4a9687a4 disconnected from session reachy (close 1012 service restart)
    06:35:41,121  robot robot-ea3c9ac3 connected to session reachy

**Back in 3 s**, on the graceful 1012 close task 36 Part A built.

### B.7 The tests

    uv run pytest tests/rules/test_body_v2_server.py tests/rules/test_body_telemetry.py \
      tests/rules/test_body_look_at.py tests/rules/test_row_keys.py tests/contract/ \
      tests/body/ tests/golden/test_body_frames.py tests/test_import_smoke.py -p no:warnings

    875 passed, 1 skipped in 54.60s

The skip is `tests/contract/test_model_gateway.py:1195` — "tiers on :8000 and :8004
are not answering /health; pass --live to force" — unrelated to this part.

    uv run python tools/row_keys_lint.py
    row-keys-lint: 15 registered files clean; 2 line(s) carry `# row-keys-lint: ignore`

And the invariant that must survive every dependency edit on this box (task 31 B.1):

    onnxruntime providers: ['AzureExecutionProvider', 'CPUExecutionProvider']
    brain.app imported OK

**Seen to fail**, each run once against input that must fail it: the row-keys lint
on planted literals; `hello` made unconditional (8 v1 failures); `hello` removed
from `V2_ONLY_ROBOT_FRAMES` (`FrameSchemaError` inside `send_out`, plus the
dead-pump `ClosedResourceError` the routing exists to prevent); telemetry writing a
row per pose frame (`assert 22 == 3`); and, beside their passes, the v1 validator on
a `hello`, wrong key spellings returning `None`, each half of a split tag returning
`[]`, a different brain's `hello` raising `IdentityRefused`, and `lamp` below the
confidence floor against `shelf` above it.

### B.8 Found while verifying the restart: `look_at_image` rejects the frame edge

**Not mine, and older.** Checking that the Part B restart had not disturbed the old
app turned up an error in the Pi's journal with a first occurrence at
**2026-09-14T04:01:02Z** and a last at **06:33:19Z** — two minutes *before* the
restart. **22 occurrences in six hours.**

`reachy_mini` **1.10.0**, read on the Pi at `reachy_mini/reachy_mini.py:795-800`:

    # TODO this is false for the raspicam for now
    assert 0 < u < self.media_manager.camera.resolution[0], (
        f"u must be in [0, {...}], got {u}."
    )
    assert 0 < v < self.media_manager.camera.resolution[1], (
        f"v must be in [0, {...}], got {v}."
    )

**The check excludes both endpoints; the message says they are included**, then
reports `got 0.0` — a value its own message describes as legal. The `TODO`
directly above says the SDK already knows these bounds are wrong for this camera.

The path is `camera_worker.py:1472` `_tick_loop` → `:1650` `_on_face_tick` →
`look_at_image`. `_tick_loop` catches it as `Camera worker tick error`, so **the
head simply does not follow the face for that tick**. Nothing crashes and no
surface but the journal reports it.

**Why it is not trivia.** `v == 0.0` is a face on the **top edge** of the
2304×1296 sensor frame — someone close and tall, or a face the tracker has pushed
to the edge — which is exactly where the edge gain is making the head move fastest.
Part D lifts this call; Part F is Ryan judging whether the head follows him. A
dropped tick a few times an hour is invisible in a chart and noticeable in a room.

Recorded as `body-motion.md` section 9a at `5137263`. **The fix is a Part D item**:
clamp the aim point into the open interval **in the caller** — `min(max(u, 1.0), W
- 1.0)`, the same for `v` — before the SDK call, with a test at `v = 0.0` and
`v = 1296.0`. **Never by widening the dependency's assertion**: it is a dependency,
and the deployed app is not ours to patch.

It is the ping-pong docstring's fault family (A.2) occurring in a **dependency**
rather than in our own code.
