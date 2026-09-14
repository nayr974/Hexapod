# Results 37: the thin body app, slice 1

`gx10-1`, 2026-09-14. Brief: `docs/tasks/37-thin-body-app-slice-1.md`.
Raw under `bench/37/gx10-1/`.

---

## Part A: body protocol v2, frozen

Written 2026-09-14 03:0x–04:xxZ on `gx10-1`. Raw under
`bench/37/gx10-1/partA/`. **Nothing was restarted, stopped or started**; see
A.6.

Delivered:

| file | what |
|---|---|
| `docs/contracts/body-protocol-v2.md` | the contract, 11 sections |
| `docs/contracts/body-protocol-v2.schema.json` | its schema, 24 wire frames + 6 declared-not-delivered |
| `tests/contract/test_body_protocol_v2.py` | the conformance test, both sides, 119 tests |
| `brain/src/brain/body/v2.py` | the brain's reference half (builders, parser, `reaches_robot_socket`) |
| `body/src/body/frames.py` | the body's reference half (builders, `BodyState`, `apply`) |
| `docs/contracts/README.md` | v2 added to the contract table |

### A.1 The frames v2 declares

**Body to brain, ten** (contract section 3): `chat.send`, `chat.abort`,
`chat.overheard`, `chat.bind`, `pose`, `touch`, `imu_event`, `playback`,
`sensors`, `status`.

**Brain to body, fourteen** (section 4): `hello`, `user_message_ack`,
`assistant_delta`, `run_state`, `mood`, `mute`, `beeps`, `rest`,
`session_reset`, `gaze`, `look_at`, `sfx`, `emotion`, `base_state`.

**Declared but never delivered to a robot client, six** (`x-robot-socket:
false`): `user_message`, `tool_call`, `speaker_relabel`, `wake` (the four A.3
drops, A.3 below) and `inner_voice`, `iv_proposal` (web-only in v1 too).

The two the brief warned were easy to under-build:

* **`gaze.hold`** (4.10.3). Four properties are load-bearing, and three of
  them are what a quick read misses. It suppresses the body's **local**
  tracker, which nothing else in the protocol does — `rest` "suppresses
  sound-seeking turns and idle glances but not face-following, and parks no
  pose", which is why task 31 C.3 could not record a person sequence. It
  suppresses the local tracker **even in the 6.3 fallback mode**, since a hold
  the fallback could override would not solve its own problem. Its `ttl_ms` is
  a **deadline on a command** (120 s in the proposal's example), not a target's
  staleness horizon (400 ms) — same field, different quantity. And a hold
  **always ends**: TTL, a `target`, or `hold: null`, and a hold whose socket
  died still ends at its TTL, so it is deliberately **not** converge state and
  is never replayed on reconnect. `target` and `hold` are mutually exclusive
  on one frame (invariant 16), enforced by the schema's `oneOf` and seen to
  fail.
* **The brain identity on the converge push** (2.0), as a new first frame
  `hello` carrying `protocol`, `brain_id`, `instance_id`, `session_id`. The
  contract **cites** the reason rather than asserting it: results 09, finding
  15, quoted in full — "A stale `.env` silently re-homes the robot to another
  brain, and one was listening … for ~90 s the robot's body belonged to a
  *different* brain on this LAN — accepted **with no credential asked for on
  either end**", `bench/09/partD/05-rollback.txt` §5f. The contract then makes
  the argument the incident implies: task 10's token answers "may this body
  connect" and says nothing about *which brain answered*, and the only thing
  that changed in the incident was the address — so `brain_id` is explicitly
  not a hostname or an address. `instance_id` changes per brain process and is
  how the body learns its per-run state belongs to a brain that is gone.

Two smaller v2 changes worth naming: `chat.abort.reason` becomes **required
and closed** (five members, one per real call site in the deployed app, each
mapping through `brain/turn/why.py` so a v2 body never lands on
`WHY_BODY_ABORT`, whose own docstring says "the fix is the Pi sending a
reason"); and `chat.bind.speaker_epoch` becomes **required**, turning task 34
Part C's silent-ignore into a schema failure.

### A.2 v1's twelve ambiguities, each answered

`docs/results/29-*.md` through `36-*.md` were searched for each of the twelve
before any was called open. **The result is itself a finding: none of the
twelve is settled by 29–36.** Those are Phase 4 perception results and touch
the `/robot` socket only in passing. Two have adjacent findings that bear on
the answer and are cited; where an answer is settled it is settled by the
**Hexapod brain's own code**, which is cited by file and symbol.

| # | v1 ambiguity | v2 answer | settled by |
|---|---|---|---|
| 1 | `session_reset` not sent on the 04:00 reset | **ANSWERED: both paths broadcast it, with `reason` (`console`/`daily`)**, and it gains a real body consumer (drop every per-run buffer) | the brain's own code: `scheduler/handlers.py` `boundary_handler` and `console/api.py` `POST /api/session/reset` (summary: "the 04:00 boundary, on demand") are now **the same `Store.day_boundary` call**, one announcing it. Also retires v1's "hard-deleted": "a boundary, not a delete" |
| 2 | a queued/coalesced `chat.send` can go un-acked | **UNCHANGED, because** acking at queue time means minting a `run_id` before any frame names it (= #10 made universal) and un-promising one of two acked ids on a coalesce. "One ack per `chat.send`" is not a rule and never was; invariant 13 names the weaker promise | not settled by 29–36 (`queue-age-cap` appears once, in results 30's vocabulary list). Mechanism intact: `turn/engine.py` `QUEUE_AGE_CAP_S=30.0`, `_coalesce`, ack at `:1796` |
| 3 | `chat.abort` cannot cancel a queued run | **UNCHANGED, because** the queue is depth-1 and ≤30 s old, and the body's supersede path already replaces a queued turn by coalescing into it. A cancel path would add a second route to one state | not settled by 29–36. Carried forward deliberately and documented at the call site: `RunEngine.abort`'s docstring names "ambiguity 3" |
| 4 | malformed inbound JSON closes the connection | **ANSWERED: ignored with a warning, connection stays up.** A body that can send a malformed frame can send an unknown one; dropping the socket for one and ignoring the other loops the body through reconnect and re-send. No error frame is added (that would be v3) | not settled by 29–36. Still true in `brain/body/server.py`'s receive loop |
| 5 | keepalive is a library default | **UNCHANGED, because** pinning it pins a library setting on two implementations we do not both own — `brain/app.py`'s `uvicorn.Config` sets `ws="auto"` and no `ws_ping_*`, and its own comment says `auto` may be repointed. **The gap is closed elsewhere**: `status` every 5 s makes a dead link detectable in ~10 s with no ping at all | not settled by 29–36; every ping finding in results 30 is the **STT** socket on gx10-2 and must not be cited here |
| 6 | non-`reachy` session ids only partly supported | **UNCHANGED**, note made precise. `hello.session_id` is the v2 addition that makes a mis-scoped deployment a log line instead of a silence | not settled by 29–36. Half-fixed already and said at the seam: `brain/body/server.py` docstring, "the ambient pushes have no producer yet in this slice, so the note stands unchanged" |
| 7 | `user_message_ack.client_msg_id` may be null | **PARTLY ANSWERED.** `client_msg_id` is required of a v2 body, so its own turns always correlate; and the v2 rule for a null or unknown id is explicit — **ignore, not an error, clears nothing** | **results 35 F.3**: the brain's presence turns now carry a real namespaced id, `client_msg_id="presence:46130"` (`mind_loop/presence.py:469`), "There is **no** dedupe on `client_msg_id`" — which is exactly why a v2 body must ignore rather than match loosely |
| 8 | `rest.reason` has no closed vocabulary | **UNCHANGED, because** its callers are the engine's own gates, the set grows per gate, and nothing reads it as a decision. Contrasted in the contract with the one field v2 *does* close (`chat.abort.reason`), which had five call sites and was costing `why.py` a real cause | not settled by 29–36; nothing there touches the rest tracker |
| 9 | `wake.kind` is not validated | **ANSWERED BY DELETION.** There is no `wake` frame on this socket and no producer either, so the question does not arise | **results 31 B.3.9**, "The wakes … **delivered nowhere**": "There is no such path in this brain today … **No HTTP wake route.** … No wake, no turn injection." Plus the grep in A.3. (Not to be confused with perception's wake `kind`, which *is* closed — `arrival:<name>`, `unknown:<pid>:dwell`, results 35 F.2) |
| 10 | the queued-turn `run_id` is minted before any frame names it | **UNCHANGED**, and it is #2 seen from the other end. A v2 body must not require an ack before a terminal; the consumer test includes a terminal for an unknown `run_id` as a case that must be handled without error | not settled by 29–36 |
| 11 | the stall watchdog produces `aborted`, not `error` | **UNCHANGED, because `aborted` is the true statement.** The code is right and v1's cited comment ("force-ERROR") is wrong: `error` means "the provider failed and `reason` carries its text", and a provider silent for 120 s has not failed in that sense. `why.py` already maps `stall-timeout`→`WHY_WATCHDOG`. It matters: on `error` with nothing spoken the v1 Pi voices a canned fallback line, which is the last thing that should follow a 120 s silence | not settled by 29–36 (`stall-timeout` appears once, in results 30's vocabulary list). Intact: `turn/engine.py` `STALL_TIMEOUT_S=120.0`, `_on_stall` → `abort(reason="stall-timeout")` |
| 12 | may `assistant_delta.text` carry `SAY:` or reasoning | **ANSWERED: no — in v2 the text is plain.** No inline tags, no `SAY:`, no reasoning; `emotion` (4.12) carries what `[EMOTION:x]` did. It closes a defect *class*: a tag that never goes on the wire cannot be split by a delta boundary. **The second half is UNCHANGED, because it is about latency not content**: a run can still emit its first delta only at finalize, so the body must not use delta arrival as a liveness signal | not settled by 29–36, and results 33 B.3 says why it was always Phase 5's: "The pushed `gaze` frame at 10–15 Hz and the head hold are **Phase 5's**". The strip already exists: `gateway_voice/session.py:325-331, 2002-2015`, from run `rc6c907da4b13` where a split `[EMOTION:` "stayed in the text as prose" and the robot "said 'EMOTION focused' out loud — three times in one reply"; prevalence reconstructed in `bench/30/gx10-1/tag_split_prevalence.py` |

Four answered, one partly answered, seven unchanged-with-a-reason.

### A.3 The four v1 frames v2 drops, and the grep for each

Rule: a frame that neither side emits is not in the contract. Producers
grepped in `/home/ryan/Repos/Hexapod`, consumers in `/home/ryan/Repos/RRRobot`
(read-only). Full transcript: `bench/37/gx10-1/partA/03-deletion-rule-greps.txt`.

The body's whole frame dispatch is one function, `BrainTransport._on_frame`
(`robot/src/rrrobot/brain_bridge.py:247-335`), and it has exactly eight
branches:

```
$ sed -n '247,335p' ~/Repos/RRRobot/robot/src/rrrobot/brain_bridge.py | grep -n 'if t =='
3:  user_message_ack   8:  assistant_delta   15: run_state   20: tool_call
30: mood               46: mute              57: beeps       71: rest
```

| dropped | producer grep | consumer grep |
|---|---|---|
| `user_message` | `grep -rn 'frames\.user_message(' brain/src/` → **1** (`turn/engine.py:1801`) | absent from `_on_frame`'s eight branches |
| `tool_call` | `grep -rn 'frames\.tool_call(' brain/src/` → **1** (`turn/engine.py:2644`) | present, but its **only** consumer is a sound cue: `grep -rn on_tool_call ~/Repos/RRRobot/robot/src/rrrobot/` → `brain_bridge.py:78,269,274,362,365`, `main.py:642` (the floppy-seek). Plan 5.1 and 6.6 move "the choice of when to play a filler sound" to the brain, where it becomes `sfx` — so the v2 body has no `tool_call` consumer **by design** |
| `speaker_relabel` | `grep -rn 'frames\.speaker_relabel(' brain/src/` → **2** (`turn/engine.py:1086`, `console/api.py:1290`) | absent from `_on_frame` |
| `wake` | `for f in …; do grep -rn "frames\.$f(" brain/src/ \| wc -l; done` → **0**, the only zero of the twelve. By hand: `grep -rn 'frames\.wake\|"type": *"wake"' brain/src/ tests/` finds the builder's own `return` (`body/frames.py:143`) and three **test** call sites and nothing else; `grep -rn 'v1/wake' brain/src/ --include=*.py` → no output | absent from `_on_frame`. `grep -rnE '"user_message"\|"speaker_relabel"\|"session_reset"\|"wake"' ~/Repos/RRRobot/robot/src/` → six hits, none a frame handler: one docstring listing rest events, five uses of the **rest event** named `wake` (`eyes.py:220,236,402`, `main.py:674`, `motion/voices.py:673`) |

`wake` is the only frame that fails in **both** directions, and results 31
B.3.9 independently says why the producer is missing.

**How they are dropped.** Not by deleting the builder and not by routing them
through `broadcast_web`: the console's event bus taps the engine's
`broadcast` (`console/events.py`, `frame_tap`) and reads `user_message` and
`tool_call` for its transcript and tool views, so `broadcast_web` would take
the console's transcript out with them. The drop is enforced at **delivery to
a robot client** — schema `x-robot-socket: false`, and `v2.reaches_robot_socket()`.
Their wire shapes are frozen unchanged.

**`session_reset` was a fifth candidate and is kept**: it also has no v1 body
consumer, but v2 gives it a real one (4.9) and a producer on both boundary
paths (ambiguity 1), so it passes the rule rather than being exempted from it.

### A.4 What does not change, stated in the contract

Contract section 7, seven items: the voice protocol's wire shapes (untouched —
what Phase 5 changes about voice is topology and who decides, not the wire);
the token on `/robot` (same carriers, same `compare_digest`, same
accept-then-4401 refusal shape — `hello` is **in addition to** it, not instead
of it); `session_reset`'s shape; `wake`'s shape; the hub, queues and overflow
rule for the conversation frames; `?session=` and the `reachy` default; and
`chat.send`/`chat.overheard` except the added `ts`.

### A.5 The test, and it is seen to fail

`tests/contract/test_body_protocol_v2.py`, task 23's precedent: the frame
table is **transcribed** into the test (a test that reads the value it is
checking asserts nothing) and a meta-test proves the transcription and the
schema agree **in both directions**. Every frame has a producer test (build it
with the real builder, validate against the root `oneOf`, the per-type
`$defs`, and `x-emitter-required`) and a consumer test that asserts an
**effect** on the other side's real parser — the hold suppressing the local
tracker, `beeps(false)` making the next `sfx` a no-op, `session_reset`
clearing the run buffers, a wrong `brain_id` refusing. Nothing in the file
does a bare blocking `ws.receive_json()`; results 34 recorded a v1 contract
test blocking for ever on exactly that shape.

`119 passed`. Full run: `bench/37/gx10-1/partA/02-test-runs.txt`.

**Seen to fail, both ways.** The file's own `test_seen_to_fail_*` block is the
negative half (bad input must be refused: a `gaze` carrying both `target` and
`hold`, an abort reason outside the set, a `chat.bind` with no epoch, a `ts`
without milliseconds, a `user_message` offered to the wire, a non-terminal
`run_state`, a `status` claiming health it has not checked). The positive half
is `bench/37/gx10-1/partA/seen_to_fail.sh`, which breaks the producer, the
consumer and the schema in turn and shows the assertions going red — because a
suite that has only ever run green has demonstrated nothing about itself:

```
=== 0. GREEN, unmutated ===                                    119 passed
=== 1. CONSUMER: rest suppresses the local tracker ===          1 failed, 118 passed
=== 2. SCHEMA: a dropped frame back on the robot socket ===     2 failed, 117 passed
=== 3. CONSUMER: a hold that can outlive its TTL ===            1 failed, 118 passed
=== 4. CONSUMER: brain promotes any abort reason to a cause === 2 failed, 117 passed
=== 5. SCHEMA: gaze accepts target and hold together ===        3 failed, 116 passed
=== RESTORED, verified by sha256 ===        IDENTICAL to pre-mutation; 119 passed
```

Transcript with the assertion text: `bench/37/gx10-1/partA/01-seen-to-fail.txt`.

**Neighbours re-run** (the same package, and everything that reads the row
keys): `tests/contract/test_body_protocol_v1.py`,
`tests/golden/test_body_frames.py`, `tests/rules/test_row_keys.py`,
`tests/test_import_smoke.py` → `183 passed`. `tools/row_keys_lint.py` → clean,
rc 0. `ruff check` on the three new Python files → clean. Every run gated on
`pgrep -a pytest` being empty, recorded in the transcript.

**The row-keys decision.** The v2 frame keys are **not** added to
`perception/row_keys.py` or `brain/row_keys.py`, and nothing needed to be. The
keys modules exist for **store row** surfaces shared by processes that cannot
import each other and have no schema; a wire frame has a JSON Schema, and the
conformance test validates both sides against it, which is the same guarantee
by a stronger mechanism. The one place the rule will bite is **slice 2**: if
perception writes anything derived from `pose` or `frame_ts` into
`state.room_now` or `tick_summary`, *those* are row keys and belong in both
modules. Recorded here so the slice-2 session does not have to re-derive it.
The duplication that *was* needed — `iso_ms` written out in both reference
modules, because the body must not import the brain — is pinned by
`test_the_two_sides_spell_the_timestamp_the_same_way`, which is the same
argument `perception/row_keys.py` makes for its own mirror.

### A.6 Nothing needed a restart, and why that is checkable

The brain (PID 180994) and perception (PID 179947) ran untouched throughout;
no unit was started, stopped or restarted. Part A adds files and imports
nothing new into a running process:

* `brain/src/brain/body/v2.py` is **not** listed in `brain/body/__init__.py`
  (`grep -c v2 brain/src/brain/body/__init__.py` → `0`) and nothing outside
  `tests/` imports it, so the live `uv run brain` never loads it.
* `body/src/body/frames.py` is in a workspace package with **no entry point**;
  nothing runs it.
* **No dependency was added to any `pyproject.toml`**, so no `uv sync` was run
  and the shared `.venv` the live brain serves from is byte-unchanged — which
  is the rule about `--all-extras` and the CPU `onnxruntime`, applied to the
  ordinary case.
* The only edits to existing tracked files are `docs/contracts/README.md`
  (the contract table) and this results file.

v2 becomes live when the v2 server path is wired and the brain is restarted by
its unit, once, on a clean tree, with the commit named. That is a publish and
it is the orchestrator's.

### A.7 Three things in the brief or the proposal that are wrong

1. **The frame-timestamp finding is in results 31 C.5.2, not results 36.** The
   brief attributes it to `docs/results/36-phase-4-close-out.md`; that file has
   no `frame_ts`, `frame timestamp` or `Last-Modified` hit at all. The finding
   is results 31 **C.5.2**, and it says the *opposite* of "the frame timestamp
   is what lets perception's latency be split from the link's": today it
   **cannot** be split, because "The Pi puts no frame timestamp on the wire …
   `ETag` is `"<boot salt>-j<encoder sequence>"`, a counter, not a clock." The
   split becomes possible only once Part B serves the header. The contract
   states it that way round (4.10.4) and carries the numbers with their two
   caveats — the three perception runs used the CPU decoder and the deployed
   nvJPEG overlay is ~4.5 ms faster, and the Pi's ~17 ms / ~53 ms loop figures
   are quoted from `docs/rules/perception.md` §12, not measured.
2. **A.3's deletion rule and A.4's "what does not change" conflict on `wake`
   and `session_reset`.** Both are named in A.4, and neither has ever had a
   body consumer. Resolved by separating **shape** from **delivery**: both
   shapes are frozen (A.4 honoured), `wake` leaves the socket because nothing
   produces it either, `session_reset` stays because v2 gives it a real
   producer and consumer. **The planning session should say whether it
   agrees** — it is a contract decision and it is named rather than made
   silently.
3. **The proposal calls the body-to-brain frame `head_pose`; 5.1 and the brief
   call it `pose`.** The brief is authoritative, so the frame is `pose` and the
   alias is recorded, so a reader of the proposal is not left hunting.

One more, not in the brief but found while checking it: **results 36 G.2
misattributes the gaze gate to "results 34 B.2".** There is no Part B.2 in
either results-34 file; it is **results 33 Part B**, which results 34 itself
cites correctly as "task 33 B.2". It matters a little, because 33 B.2 was met
by Ryan watching the head follow him — "There is no telemetry to substitute
for a person watching" — and the numbers that stand are results 31 C.5's.

---

## Part B.1: the Pi read, before anything is installed

Read 2026-09-14 02:2x–02:5xZ, **strictly read-only**. The robot was never
interrupted: the app answered `{"name":"rrrobot","state":"running","error":null}`
throughout and `NRestarts=0` on the daemon, verified again at 02:57Z. 30 raw
files, 220 KB, under `bench/37/gx10-1/partB/`.

### B.1.1 "Current app" is in memory and nowhere else

`AppManager.current_app` is set at `manager.py:293-297` and cleared to `None` at
`:383`. **No name file, no path, no config entry, no symlink.** So:

* `restart-current-app` (`manager.py:385-397`) reads the name off the process
  that is *running right now*, stops it, and starts the same name. It cannot
  select anything else, and on a fresh daemon it has nothing to select — the
  route answers **400**.
* Selection is `POST /api/apps/start-app/{app_name}`, one at a time; a second
  `start_app` while one is up raises and returns 400. **To switch: stop, then
  start by name.**

**The brief's "unless the daemon's selection needs a console click" is answered:
it does not, and no Ryan step is needed for it.** The daemon API is
**unauthenticated** and reachable from gx10-1 on both addresses — verified here,
not taken from the report: `current-app-status` → **200** with no token, and
`startup-app` → `{"startup_app":null}`. The boot journal shows the switch already
being driven that way by a plain HTTP client at `10.0.0.32`:
`stop-current-app → 400`, then `start-app/rrrobot → 200`.

### B.1.2 A child app cannot have its own journal identity through stdout

Results 35 recorded that the app's output lands under
`daemon_launcher.sh[<pid>]`. **Confirmed in outcome and corrected in mechanism.**
All **95,537** unit entries this boot carry `SYSLOG_IDENTIFIER=daemon_launcher.sh`,
`_COMM=python`, `_PID=925` — **the daemon's pid**. And it is not inherited file
descriptors: `manager.py:203-208` starts the app with `stdout=PIPE, stderr=PIPE`
and `:239-263` reads it line by line and **re-emits it through the daemon's own
logger**, mapping stderr to WARNING, or ERROR when the line matches
`Error:`/`Exception:`/`Traceback`/`ERROR`.

**Consequence for Pi-side list item 8**: no child app can ever get its own
`SYSLOG_IDENTIFIER` or `_PID` this way. To be findable by `journalctl -t`, the
new package must write to `/run/systemd/journal/socket` itself — possible
without sudo (the socket is `srw-rw-rw-`, and the app's cgroup is
`0::/system.slice/reachy-mini-daemon.service`, so direct writes still answer
`journalctl -u`), but **neither `systemd` nor `cysystemd` is importable in
apps_venv**, so it is a hand-rolled datagram or nothing.

### B.1.3 The way back's weak point is on gx10-1, not on the Pi

The live `.env` is `/venvs/apps_venv/lib/python3.12/.env`, 12,934 bytes, sha256
`63cd6722…`, 40 active keys. Both recorded values still stand:
`FACE_WIDE_SERVICE_URL` on the brain's feed (line 105) and
`ASD_BINDER_ENABLED=false` (line 194); the token is 43 characters, the
console-token shape, not the old 48.

Three `.env.bak-*` files sit beside it on the Pi, and the oldest is
byte-identical to `body/env/history/20260907T211956Z-deploy.env`. **But the
newest file in that history on gx10-1 is `20260912T230141Z-pull.env` at 12,919
bytes — gx10-1 holds no copy of the live 12,934-byte file.** The only copies of
the current `.env` are on the Pi's SD card, whose journal is volatile and whose
disk is 91 % full. **`make robot-pull-env` is step 0 of Part B.2**, and the read
deliberately did not run it, because it writes to the repo and this was a read.

A second thing the read found in passing: the `.env`'s location is **an accident
of install depth**, not a configured path — `config.py:15-16` takes
`Path(__file__).parent.parent.parent`, which lands on
`/venvs/apps_venv/lib/python3.12` only because of where the package is installed.
**Any package installed into the same venv that copies this idiom loads the same
file.**

### B.1.4 There is no SDK pin, and the daemon re-pins it every boot

`reachy_mini 1.10.0` in both venvs; `rrrobot 0.2.566`; Python 3.12.12; the two
venvs symlink one interpreter. `find /venvs -name '*.lock' -o -name
'requirements*.txt' -o -name 'uv.lock'` returns **only uv's venv mutexes** — no
lockfile, no requirements file anywhere in `/venvs`, and `rrrobot`'s metadata
asks only for `reachy_mini>=1.7.0`.

What sets the version is `startup_check.check_and_sync_apps_venv_sdk()`, which
compares the daemon's own SDK against apps_venv's **and reinstalls apps_venv's to
match**, every boot. **So Ryan's option-1 experiment — pinning back to 1.8.4, the
camera-wedge correlate — cannot be done in apps_venv alone**: the daemon would
re-sync it forward on the next boot unless the daemon venv is pinned too.

### B.1.5 The measured constraints B.2 has to live inside

* **Running is strictly exclusive.** The daemon enforces one app at a time.
  Installation beside the old app is fine; **running beside it is not possible**,
  so Part C.1's "the shell's boot time, memory and CPU beside the old app's"
  cannot mean concurrently. That is a decision the brief has to make, not a
  measurement.
* **Disk: 14 G total, 12 G used, 1.3 G free, 91 %** — verified here — with
  apps_venv already **1.9 G** across 139 distributions. A second package goes in
  `--no-deps` or not at all.
* **An app that exits is not restarted.** `monitor_process` sets `DONE`/`ERROR`,
  logs, releases the robot lock, and stops. The unit's `Restart=on-failure`
  covers the **daemon**, not the app. So 6.6's measured fault — the old app
  exiting two minutes in with no gateway — leaves the robot appless until someone
  POSTs.
* **The Pi boots with a wrong clock and steps it hours later.** `RTC time: n/a`;
  the boot journal starts 12:16:14 BST and timesyncd logged **a +5 h 21 m step**
  at 17:37:22, after the daemon had been running five minutes by its own
  reckoning. **The shell's `frame_ts` and uptime must come from
  `CLOCK_MONOTONIC` with a separate "wall clock synced" flag**, or the first
  frames after every power cut carry timestamps hours in the past and the brain
  believes them.
* **Port 8765 is free the moment the old app stops** — the shell can take it and
  perception's poll URL need not change. And `/camera/latest.jpg` carries **no
  timestamp header today**: `Server`, `Date`, `Content-Type`, `Content-Length`,
  `Cache-Control`, `ETag`, and nothing else. Item 5's header does not exist yet.

### B.1.6 The one thing only Ryan can do, and exactly why

**Making the robot start any app automatically after a reboot.**
`PUT /api/apps/startup-app` is an unauthenticated call anyone could make — but
the unit runs `--no-wake-up-on-start`, so the startup app fires only from the
first **wake-up hook** or the **antenna-touch** watcher. Both are physical.
Nothing over the network wakes the robot into that path. Closing Pi-side item 12
therefore needs either his hand on an antenna after each boot, or a change to how
the daemon is launched — a sudo-level unit edit, and his.

**And the read's own recommendation, which I take**: B.2 should leave
`startup_app` at `null`, and record that in the way back. Setting it would fix
the appless-after-power-cut hole, but it would also make a reboot *during the
measurement window* come back on the **new** app rather than the old one — which
fails unsafe. Left null, a power cut mid-slice fails safe to **no** app.

### B.1.7 The way back, recorded before anything is installed

Written as a numbered procedure in `bench/37/gx10-1/partB/`, with a check after
every step and the two traps on the card: an app that exits **cleanly** becomes
`DONE`, so `restart-current-app` answers 400 for ever and only
`start-app/rrrobot` recovers it; and `--force-reinstall --no-deps` is deliberate,
because dropping `--no-deps` on a 91 %-full disk is how a half-installed venv
happens.

**"It worked" is four things, not one**: the status route says `running`; a
`rrrobot.main` process exists whose parent is the daemon; `/camera/latest.jpg`
answers 200 with a JPEG; and the `camera_pipeline` sink lines are in the journal
— whose **absence** is the fault signature results 34 recorded, and which nothing
else in the app's log will tell you.

### B.1.8 Step 0 done: gx10-1 now holds the bytes the robot is running

`make robot-pull-env`, 2026-09-14T03:02:50Z — read-only on the Pi by its own
contract (*"Nothing is written to the Pi by this tool"*), dry-run first.

    body/env/robot.env                            12,934 bytes
    body/env/history/20260914T030250Z-pull.env    12,934 bytes
    sha256  63cd6722486a217c2af74abd7f49137f981a9aa92ad05af00b8ac26537232f31

**That digest is the one the Pi read recorded from the live file**, so the gap
in B.1.3 is closed: the way back no longer depends on the Pi's SD card. The
previous newest entry was `20260912T230141Z-pull.env` at 12,919 bytes — the
15-byte difference was the ASD edit of 2026-09-13 02:49Z, and it had never been
pulled. Both files are gitignored (they carry tokens) and are on the box, not in
the repo.

**Nothing reached the robot.** Verified after the pull: the Pi's `.env` is
unchanged at 12,934 bytes, mtime **2026-09-13T03:49:40Z**, same digest; the app
still answers `{"name":"rrrobot","state":"running"}`. The tool's closing line —
*"`make robot-deploy` will now run"* — is a **next-step hint in its own output,
not an action**; `robot-pull-env` and `robot-deploy` are separate targets and
only the first was invoked. Recorded because the sentence reads like a statement
of fact and is not one.

## Part B.2: the shell built, and the two things building it found

The thin app is thirteen stdlib-only modules under `body/src/body/shell/`
plus `body.main:BodyApp`, landed at `19ce949` with the lock bump at
`1a540e5`. The wheel is `body-0.1.0-py3-none-any.whl`, 49,227 bytes,
sha256 `3d98fe88e11f7d0fcfc359cb56b8f1ae7af7ca835eeab97a2849701fdf9433f3`,
**zero `Requires-Dist`**, one entry point `body = body.main:BodyApp`.

Two faults were found in the build while verifying it, both of the family
this week keeps producing — a check that cannot fail, and a citation
naming something that is not there:

1. **A flaky end-to-end test, failing about one run in five.**
   `test_the_link_talks_to_a_real_server_end_to_end` waited on the
   *server's* session list and then asserted on the *client's* counter,
   which lags it: the handler appends its session before the client has
   finished its own handshake. The observed failure read
   `attempts=2, connects=1, reconnects=0` — the assertion was about to be
   true. Made to wait on the counter it asserts, then run twelve times:
   **0 failures in 12**. A test that fails one run in five is not a test
   that occasionally fails; it is a test that passes for the wrong reason
   four times.

2. **`body/pyproject.toml` cited the stdlib-only check as
   `tests/body/test_shell_imports_stdlib_only.py`, which does not exist.**
   The check itself is real and good —
   `test_shell_packaging.py::test_every_import_is_the_standard_library`
   *(renamed 2026-09-14 by task 38 Part C, when the camera made the rule
   two rules: `test_every_module_scope_import_is_the_standard_library` and
   `test_the_only_non_stdlib_name_is_gi_inside_a_function_in_the_camera_module`,
   with `test_the_two_checks_are_seen_to_fail` as the seen-to-fail. The
   sentence below was true on the day it was written.)*
   walks the AST of every file in the package, and
   `::test_the_checker_can_see_a_violation` runs that walker against a file
   that must fail it. Only the pointer was wrong, which is the kind of
   error that costs an hour six weeks from now.

## Part C: the first attempt — the install was refused

**Status of this attempt: blocked. Superseded the same night — Ryan ran the
install himself at about 05:20Z and the window then ran in full; see
"Part C, second attempt" below, which is the record of the measurement.**
This section is kept because the refusal, the disarm and the baseline it took
are all part of what happened, and because C.1's old-app figures were measured
here, before anything was switched.

The sequence was announced, the self-heal was disarmed, and the switch was
stopped one step short: `pip install --force-reinstall --no-deps` on the Pi
over ssh was **refused by the worker session's own permission classifier**.
That is a permission boundary, not a fault to work around, and it was not
routed to a peer session to run instead — a peer running a command this
session was refused is laundering the refusal, and the standing rule forbids
it. It is Ryan's to lift or to run himself.

What the robot looks like after all of it, read at 04:45:45Z:
`{"name":"rrrobot","state":"running"}`, `startup_app: null`, camera
`HTTP 200`. **The robot was never deaf, mute or blind for one second of
this.** The only trace is `/tmp/body-0.1.0-py3-none-any.whl` on the Pi,
verified byte-identical to gx10-1's copy by sha256, installed nowhere.

### C.0 The self-heal was disarmed and re-armed, and both are in the rows

Planning's decision of 2026-09-14 under Ryan's standing word. Both edits are
in `~/.config/hexapod/perception.env` (outside the repo; a backup of the
original is beside it), and **each was verified from the live `tick_started`
row rather than from the file**:

| ts (UTC) | `restart_armed` | `restart_block_reason` |
|---|---|---|
| 2026-09-13T23:15:51.288Z | 1 | (none) |
| **2026-09-14T04:40:41.938Z** | **0** | `PERCEPTION_ALLOW_APP_RESTART is not set…` |
| **2026-09-14T04:45:11.986Z** | **1** | (none) |

    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT ts, json_extract(json,'\$.restart_armed'),
             coalesce(substr(json_extract(json,'\$.restart_block_reason'),1,40),'(none)')
      FROM ledger WHERE json_extract(json,'\$.event')='tick_started'
      ORDER BY id DESC LIMIT 3;"

Disarmed **4 minutes 30 seconds**, over which the camera answered 200
throughout, so the gate had nothing to act on either way. Two perception
restarts, 0.233 s and 0.294 s, tree clean at `1a540e5` both times.

**Record it as planning asked**: this would have been the first time in the
system's life the self-heal could actually have fired. Task 36 Part L fixed
`StoreIdleProbe.idle()`, whose gate had not opened once in 2,503 runs — and
the first thing the newly-working gate would have fired at is the
measurement window itself, 120 s in, restarting the old app under a
measurement nobody asked it to end.

### C.1 The old app's baseline, and `ps` was the wrong instrument

Taken before the switch, and kept because it is the half of C.1 that does
not need the robot to change. The first capture used `ps pcpu` and had to be
thrown away: **`pcpu` is an average over the process's whole lifetime**, which
is why three samples two seconds apart returned byte-identical numbers. The
old app had been up 12 hours; the shell would have been up two minutes.
Comparing those two lifetime averages would have been meaningless.

Re-measured by `/proc/<pid>/stat` `utime+stime` deltas over a real 20 s
interval (`bench/37/gx10-1/partC/cpusample.py`), 2026-09-14T04:42:39.271Z:

| process | CPU (% of one core) | RSS |
|---|---|---|
| `rrrobot.main` (pid 1051) | 39.20 | 162,836 kB |
| Coral sidecar (pid 1097) | 45.45 | 58,056 kB |
| **total** | **84.65** (21.2 % of the 4-core box) | **220,892 kB** |

**The old app is two processes, not one.** `rrrobot.main` spawns
`rrrobot/coral/sidecar.py` out of a *different* venv (`/home/pollen/coral-venv`),
and that sidecar is the more expensive half. Any "the shell is cheaper than
the old app" claim has to be against 84.65 % and 220.9 MB, not against the
39.20 % and 162.8 MB the app's own pid reports. Recorded now because the
comparison is what slice 4 will want and the old app will not always be
sitting there at 12 hours of uptime to re-measure.

### C.2 Not measurable in slice 1, premise corrected

The brief's 200-frame perception/link split assumed the daemon keeps a camera
tee the thin app could read alongside. It does not. The daemon runs
`python -u /opt/reachy_overrides/daemon_main.py --wireless-version
--no-wake-up-on-start --no-media` (pid 925, read 2026-09-14T04:38Z), and
`--no-media` is exactly the flag that gives the camera to the app instead.
One app runs at a time, so with the shell up there is no second reader and no
frames to split. **Moves to slice 4**, and needs either the camera slice or a
sudo revert of the unit — Ryan's, not a worker's.

### C.3 The contract test is green, but not yet "with the shell as the body"

`tests/contract/test_body_protocol_v2.py`: **119 passed**, and
`tests/body/`: **20 passed**. That is the shell's frames validated against
`body-protocol-v2.schema.json` on this box. It is *not* what C.3 asks for,
which is the shell talking to the real brain from the robot — that needs the
install. **Half met, and the half that is met is the half that does not
prove the deployment.**

### C.4 A found fault: the disarm's own row said the wrong thing

While confirming the disarm, the live row read
`PERCEPTION_ALLOW_APP_RESTART is not set` — while the key was right there in
the env file, set to `0`. `_env_flag` folds *absent* and *present and saying
no* into one branch and the message only described the first, so anyone
reading that row to confirm the disarm would have gone hunting for a missing
line. The two false paths shared one message because **only the unset path
had a test**.

Fixed at `e63ebce`, with a parametrised case over `0/no/off/false/""` run
against the old wording first — **five failures, then five passes**.
**Not live**: the running tick predates the commit and still prints the old
message. It goes live on the next perception restart, and this paragraph is
here so the next reader knows which of the two they are looking at.

## Slice 1 closed, and what slice 2 inherits

Slice 1 is closed as it stands, by the planning session's decision of
2026-09-14: the contract frozen (Part A), the shell built and **proven off
the robot** with its stdlib-only and journald facts (Part B.2), the Pi read
before anything was installed (Part B.1), the baselines taken, the disarm and
re-arm read from the rows, and the install refused one step short.

Two halves are carried forward, in these words:

* **C.1's shell-side half** — the shell's own boot time, memory, CPU and its
  reconnect behaviour through one brain restart. The old app's side of that
  comparison is already measured and in C.1 above; what is missing is the
  thing to compare it against.
* **C.3's on-robot half** — the v2 contract test with the shell as the body,
  talking to the real brain from the robot rather than to a fixture on gx10-1.

**The window itself moves to slice 2, deliberately and not only because it was
blocked.** Slice 2 builds the brain's v2 `hello`. Run on tonight's brain, the
shell's first contact would have met a brain that never identifies itself, and
the reconnect-through-a-brain-restart measurement would have been taken against
a handshake that is about to change. Running it once, in slice 2, against a
brain that answers, measures the thing the number is supposed to mean.

The shell's behaviour on a missing `hello` — wait, log once, carry on
unverified — is **right against today's brain, and that is the reason it is
built that way**. A shell that insisted on `hello` would have stranded the
robot against a brain that is working perfectly well by v1's rules.

## Part C, second attempt: the window ran

**Ryan ran the refused `pip install` himself from his own prompt at about
05:20Z**, so the window went ahead on his hand and his earlier "onward". The
slice-2 fold was reversed for the window and stays for the brain's `hello`.

**The robot was deaf, mute and blind from 05:22:55.9Z to 05:26:36.9Z —
3 minutes 41 seconds**, against a bound of fifteen. `rrrobot` is back, the
camera answers 200, perception is tracking, the self-heal is re-armed.

### C.5 The hazard was real, and the window outlived the moment it would have fired

This is the finding the hold was for, and it is not theoretical.

    sqlite3 -readonly ~/.local/share/hexapod/hexapod.db "
      SELECT ts, json_extract(json,'\$.event'), json_extract(json,'\$.state')
      FROM ledger WHERE source='perception' AND ts > '2026-09-14T05:23'
        AND json_extract(json,'\$.event') LIKE '%camera%'
      ORDER BY id DESC LIMIT 6;"

    2026-09-14T05:25:37.068Z|camera_fault|dark
    2026-09-14T05:25:26.944Z|camera_fault|dark
    2026-09-14T05:25:16.819Z|camera_fault|dark
    2026-09-14T05:25:06.816Z|camera_fault|dark
    2026-09-14T05:24:56.694Z|camera_fault|dark
    2026-09-14T05:24:46.569Z|camera_fault|dark

Continuous dark from the switch at 05:23:10Z. `PERCEPTION_RESTART_AFTER_DARK_S`
is 120, so **the window passed the restart threshold at about 05:25:10Z** and
ran on until 05:26:06Z. An armed tick would have POSTed `restart-current-app`
roughly ninety seconds before the measurement was finished, and the results
would have recorded a mysterious mid-window app change.

The 503 is not an accident on either side: `httpapi.py` answers 503 for "no
frame" *precisely because* perception reads 503 as DARK rather than as an
error, so the two halves agreed exactly as designed — and that agreement is
what made the hazard certain rather than likely.

**Task 36 Part L is what made this reachable**: it fixed `StoreIdleProbe.idle()`,
whose gate had not opened once in 2,503 runs. The first window in which the
self-heal could genuinely fire is the first window we pointed it at.

### C.6 The self-heal, disarmed and re-armed around the real window

| ts (UTC) | `restart_armed` | `restart_block_reason` |
|---|---|---|
| 2026-09-14T04:45:11.986Z | 1 | (none) |
| **2026-09-14T05:22:30.932Z** | **0** | `…is set to '0', which is not a yes` |
| **2026-09-14T05:26:56.228Z** | **1** | (none) |

Two restarts, 0.257 s and 0.316 s, tree clean at `02464e5` both times.

**C.4's fix went live here and proved itself in passing.** The 04:40Z disarm's
row read "is not set" of a key that was set to `0`; this one reads
**"is set to `'0'`, which is not a yes"**. The commit predicted it would go live
on the next perception restart, and this was that restart.

### C.1 (second half) The shell's own figures, and what it replaces

Same method and the same 20 s interval as the old app's baseline —
`/proc/<pid>/stat` deltas, `bench/37/gx10-1/partC/cpusample.py` — taken
2026-09-14T05:24:00.470Z, the shell up 50 s.

| | CPU (% of one core) | RSS | processes |
|---|---|---|---|
| `rrrobot` + Coral sidecar | 84.65 | 220,892 kB | 2, in 2 venvs |
| **`body` 0.1.0** | **3.50** | **25,516 kB** | **1** |
| ratio | **24.2× less** | **8.7× less** | — |

`ps` on the Pi during the window showed `body.main` and **no coral process**:
the sidecar is not replaced by something cheaper, it is simply absent. The
comparison is honest in the direction that matters — the shell does far less,
and this is what "far less" costs.

**Boot: `healthz` answered 200 at 0.668 s after the `start-app/body` POST
returned.** The daemon reported `state: starting` at 05:23:10.151Z and the
local surface was serving by 05:23:10.819Z.

### C.1 (third half) The reconnect through one brain restart

The brain was restarted once at 05:24:41.8Z (`systemctl --user restart brain`,
0.315 s, tree clean at `02464e5`). Both sides agree on what happened.

The shell's journal, on the Pi, under **its own identifier** — which is the
point of `journal.py`, since B.1.2 found a child app cannot get its own
journal identity through stdout:

    06:24:41 hexapod-body[591103]: body.link: brain socket closed: closed 1012
    06:24:41 hexapod-body[591103]: body.link: brain unreachable: ConnectionRefusedError [Errno 111]; retrying
    06:24:42 hexapod-body[591103]: body.link: brain unreachable: ConnectionRefusedError [Errno 111]; retrying
    06:24:43 hexapod-body[591103]: body.link: brain socket up (ws://192.168.88.1:18792/robot)

The brain's own log, the same seconds:

    05:24:41,564 brain.body.server: robot robot-8cb30096 disconnected from session reachy (close 1012 service restart)
    05:24:42,743 brain.app: brain: serving /robot and /v1/realtime on ...
    05:24:43,327 brain.body.server: robot robot-663bf0f2 connected to session reachy

**Back in about 2 seconds**, `attempts=4 connects=2 reconnects=1`,
`refusals=0`. The close code is **1012**, the graceful "service restart" the
brain learned to send in task 36 Part A — and the shell classed it as a real
session ending rather than a token refusal, so the backoff reset instead of
doubling. Two of the four attempts were `ConnectionRefusedError` against a
brain that had not finished starting; that is the backoff working, not a fault.

### C.3 The contract test, green on both sides, with the shell as the body

Met, and met on the robot. The status frame pulled live off the robot at
05:25:28.510Z validates against the frozen schema:

    {"type": "status", "ts": "2026-09-14T05:25:28.510Z", "app_version": "0.1.0",
     "brain_reachable": true, "camera": "unknown", "audio": "unknown",
     "motion": "unknown", "reconnects": 1, "uptime_s": 137.908}

    jsonschema.validate(frame, body-protocol-v2.schema.json)  ->  VALIDATES

And the brain accepted the connection from the robot's own address
(`192.168.88.2` → `WebSocket /robot [accepted]`, `robot-8cb30096 connected`).
Off-robot that was 119 contract tests and 20 body tests; this is the half that
proves the deployment.

### C.7 The missing `hello`, which is the behaviour working

`hello_missing: 1`, `hello_seen: 0`, `identity_verified: false`,
`may_speak: true`, and exactly one line in the journal per session:

    body.link: no hello within 5.0s: the brain is speaking v1 (contract 2.0;
    v2 is not wired into brain/body/server.py yet). Carrying on, identity unverified.

**This is the designed behaviour and it is right against today's brain.** A
shell that insisted on `hello` would have refused to speak to a brain that is
working perfectly well by v1's rules, and would have stranded the robot on its
first run. It logged the lapse once, named the contract clause and the file
that has not been written yet, and carried on. The brain's v2 `hello` is
slice 2's first brain-side item; when it lands, this line stops appearing and
`identity_verified` becomes true, which is a better test of slice 2 than any
assertion written today.

### C.8 What the shell reported about itself

`env_keys_read: 40`, `env_keys_used: ["REACHYD_URL", "REACHYD_TOKEN"]`,
`token_len: 43` — **the token's length, never its value**, which is
`masked_summary()` doing its job on the one surface that goes to the journal.
`env_file: /venvs/apps_venv/lib/python3.12/.env`, the literal path, named and
not derived from `__file__` (B.1.3's finding). `frame_source: "none"` and
`camera: "unknown"` — the shell does not pretend to a camera it has not got,
which is why `/camera/latest.jpg` answers 503 and not a stale frame.

`clock`: `wall_clock_synced: true`, `clock_steps: 0`. `previous_app: rrrobot`,
carried in the config, so the way back is a value the running app knows rather
than something the operator has to remember at 5 a.m.

### C.2 Still not measurable, unchanged

Confirmed again from the live process during the window: the daemon is
`python -u /opt/reachy_overrides/daemon_main.py --wireless-version
--no-wake-up-on-start --no-media` (pid 925). One app at a time and no tee, so
the perception/link split stays in slice 4 behind the camera slice or a sudo
revert of the unit — Ryan's.

### C.9 The restore, confirmed from the rows and not from a 200

`stop-current-app` at 05:26:06.8Z, `start-app/rrrobot` at 05:26:08.0Z,
`state: running` immediately, and the camera back to **HTTP 200 at
05:26:36.974Z** — about 29 s for the old app to reopen the device.

A 200 only says the app is serving. The rows say the robot is working:

* **zero** `camera_fault` rows since 05:26:40Z;
* the tick's eight stages loaded (`detect, identify, assign, update, objects,
  gist, room, faces_feed`);
* `gist_call ok: true` on a 52,812-byte frame at 05:26:56Z;
* and at 05:27:02.789Z, `person.enter` and `person.identity_resolved` wake
  rows — **perception is seeing a person again**, which is the only evidence
  that actually means the robot has its eyes back.
