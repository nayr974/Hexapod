# Task 129: social autonomy phase A, the cloud half

Ryan, 2026-09-30, in the cloud session: "let's start on the work packages that
don't require access to the GX10 boxes or the robot directly."

- **Who and where:** a cloud Claude Code session on `main`, with two agents in
  their own git worktrees (A4, A5+A6). No box, unit, robot, engine or store on
  a box was touched. Everything below was built and tested in the cloud
  container: Python 3.12.3, uv 0.8.17, the repo's own `.venv`.
- **What "done" means here:** code, tests, the must-fail audits and the push
  gates, on `main`, every behaviour behind a knob that defaults OFF in code.
  NOTHING HERE IS LIVE. Each package's landing (the gated restart, the step
  line, the first rows, the measure and the acceptance) is gx10-1's, and
  section 8 lists what it needs.
- **Plan:** `docs/architecture/social-autonomy-plan.md`, phase A; design
  revision 4.

## 1. What was built, by package

| package | files | knob (default) | tests | mutants caught |
|---|---|---|---|---|
| A1 gaze policy | `brain/body/gaze_policy.py` (new), `gaze_relay.py`, `app.py` | `BRAIN_GAZE_POLICY` (off) | `tests/rules/test_social_gaze_policy.py`, 17 | 6 of 6 |
| A1 the `social` source | `store/migrations/0018_ledger_social.sql`, `schema.sql`, `social/rows.py` | none (a schema change) | `tests/contract/test_store_social_source.py`, 3 | 1 of 1 |
| A2 sensors and orient | `body/server.py`, `body/telemetry.py`, `body/orient.py` (new), `row_keys.py` | inside `BRAIN_GAZE_POLICY` | `tests/rules/test_social_orient.py`, 10 | 7 of 7 |
| A3 mood on change | `body/mood_push.py` (new), `app.py` | `BRAIN_MOOD_ON_CHANGE` (off) | `tests/rules/test_social_mood_push.py`, 7 | 4 of 4 |
| A4 attentive flip | `perception/people.py`, both `row_keys.py`, `docs/rules/perception.md` | none (see 5) | `tests/rules/test_person_attentive_flip.py`, 6 | 5 (the agent's) |
| A5 env line | `deploy/brain.env.example` | | | |
| A6 night as energy | `turn/gates.py`, `body/rest_watch.py` | `BRAIN_REST_CIRCADIAN` (off) | `tests/rules/test_rest_circadian.py`, 16 functions | 6 of 6 |

The mutation harness is `bench/129/cloud/mutate.py`, run as
`uv run python bench/129/cloud/mutate.py bench/129/cloud/<spec>.json`; the
specs and their output are beside it. Each run starts with the unmutated
file and stops if that baseline is red, drops the `.pyc` and pushes the mtime
on every write, reads anchored `FAILED `/`ERROR ` lines, and restores the file
and compares it byte for byte.

## 2. A1: the gaze policy

The relay stays the one writer of the gaze slot and asks
`GazePolicyDriver` what to do with each perception frame and on each poll:

- `Follow(None)` passes every frame and makes none of its own. It is the
  default, so with the knob off the relay pushes exactly what it pushed
  before (`test_follow_any_relays_every_face_frame_and_makes_none_of_its_own`
  asserts `pushed == frames_new` and zero policy drops);
- `Explore` makes contract-4.10.1 targets of its own over the reachable
  ExploreBuckets (ported from `body/motion/idle.py`), slewed at 35 deg/s,
  pushed at 5.5 Hz with perception's 400 ms TTL, and passes the face through
  for 1.5 s every 30-90 s while a face is present;
- `Glance`, `Away` and `Orient` as the design's 3.1 table.

Synthetic targets carry `label` and `track_id` null, no `image`, and
`frame_ts == ts`. **Reading rule for the body's latency figures:** 4.10.4's
`ts - frame_ts` is zero on these, so a body-side latency distribution must
exclude frames with `track_id` null and no `image`.

Holds pass in every policy. A policy that raises on a frame fails OPEN to
today's relay (tested). Every change writes one `social.gaze_policy` row with
the policy kind, the previous kind and the target key, never a bearing.

**Moved to C1:** the plan's A1 test "a `Follow` switch needs 2 s of speech
from the new bearing" needs the DoA row (A2) and the scene's speech state
(B1); it is C1's.

**Found by the A1 audit:** none of the six mutants survived; the harness's
first version of the check-in test would have passed a relay that never
checked in, and `no check-in ever` was added as a mutant to hold it.

## 3. Migration 0018: the `social` ledger source

`ledger.source` gains `social` by the rebuild 0005-0008 used. The one step a
copy of 0008 would have missed is migration 0016's expression index
`ledger_source_event_id`, which lives on the table the rebuild drops; 0018
recreates it. The test builds a REAL version-17 database (today's
`schema.sql` with `social` taken back out, the real 0001-0017 run over it),
migrates it with the real 0018, and asserts the rows, both indexes, the FTS
index finding an old row by its word, and the query plan still using the
event index. The mutant removing the index line turns two tests red.

**Deviation from the plan:** the plan said "the `social` ledger source and its
FTS exclusion". `ledger_fts` is external content, whose `'rebuild'` and delete
trigger assume every ledger row is indexed; excluding one source corrupts it.
The rows carry no words, and the exclusion that matters, recall's
`LEDGER_SOURCES`, is asserted.

**Cost on the live store:** a full copy of `ledger` and an FTS rebuild in one
transaction at the landing restart. Not measured here (no live store in the
cloud). gx10-1 measures it on a backup-API copy before the landing, as
results 18 Part B did for 0008; after the go-live wipe (RYAN-DECISIONS 25) it
costs nothing.

## 4. A2: the `sensors` frame and the orient reflex

`sensors` joins `BODY_TELEMETRY_FRAMES`; a frame with a bearing becomes one
`body.doa` row (`doa_deg`, `doa_confidence`, `head_yaw_deg`, `ts`); a null
bearing is counted and writes nothing. The orient reflex turns the head for
3 s toward a sound when two samples within 2.5 s agree within 20 deg, at
least 60 deg off the head's forward direction, no face is TRACKED, no
glance or orient is in force, and 10 s have passed since the last orient.

Three deviations from the plan, each in `orient.py`'s header:

1. **Confidence.** The body sends `doa_confidence` null on every frame
   (`body/shell/audio.py`, `maybe_send_sensors` passes `doa_deg` only), so
   the plan's "confidence >= 0.6" could never fire. A confidence that is sent
   is held to 0.6; a null one is replaced by the two-sample agreement.
2. **"No face on the slot" is "no face tracked".** Under `Explore` the policy
   drops the face between check-ins, so the relay's last push would read "no
   face" while perception tracks one, and a sound would turn the head off the
   person. The reflex reads both the pushed face and the face the policy saw,
   within 1 s. The mutant that reads only the pushed face is caught.
3. **A refractory of 10 s**, which the plan did not name, so a television at
   90 degrees does not turn the head every three seconds.

**Found by the A2 test, before any audit:** the counter first written as
`self.sensors = 0` shadowed the `sensors` method on the instance, so the
dispatcher's `getattr(telemetry, "sensors")` returned an int and would have
raised in the receive loop on the robot. The existing dispatcher test checked
the CLASS only; it now checks an instance too.

## 5. A3 and A4

**A3.** `MoodPusher` registers a view hook on `state` writes, filters
`mind.mood`, and posts to the loop with `call_soon_threadsafe`; the frame is
built by `ConvergeState._mood_frame()`, the connect push's own method, so a
reconnect converges to what the last push said. One push per 30 s at most; a
change inside the window is pushed when it closes (the latest one), a
rewrite with the same four values pushes nothing. **Deviation:** the plan's
test read "a second change inside 30 s produces none"; it produces none at
once and the latest at the window's end, because dropping it would leave the
body on a stale mood until the next change. The first audit found the
"broadcast from the writer's thread" mutant SURVIVING; the test now records
the broadcast's thread and the mutant is caught.

**A4** (the agent's commit `3b1612a`, reviewed here before the merge).
`person.attentive_flip`, one row per transition of a person's attention flag,
carrying `key`, `identity`, `pid`, `attentive` and `prior_s`. A person's first
reading emits nothing (the tracker's own flip compares against the dataclass
default `False`, which is not a reading), nor does a track whose flag was not
computed this tick, nor a leave. It joins `PERCEPTION_EVENTS` (so the row-keys
lint covers it) and stays OUT of `ROOM_EVENT_TYPES`. **No knob:** once
perception restarts it writes a row per flip, which the rules record as
several a minute per person; the plan accepted that and gx10-1's landing
measures the rate.

## 6. A5 and A6

**A6, night as energy** (RYAN-DECISIONS 26.2), `brain/turn/gates.py` and
`body/rest_watch.py`, behind `BRAIN_REST_CIRCADIAN` (off). Written by an agent
in its worktree; the container restarted before it committed, so this session
committed its files as found (`1bee5b6`), reviewed the diff, merged it
(`db401b6`) and tested on `main`.

- The quiet-hours one-step halving of tau becomes a curve on local hour
  (`REST_CIRCADIAN_CURVE`): 1x by day, 2x at 23:00, 4x from 01:00 to 05:00, 1x
  by 08:00, linear between, minutes included.
- A wake lifts W to `max(W, ceiling)`: 1.0 by day, 0.6 at the peak, floored at
  `rest_drowsy_at + 0.2`. A wake never lowers W.
- **The zone.** The hour is read in `BRAIN_REST_CIRCADIAN_TZ`, default
  `America/Vancouver`, the scheduler's zone. `RestScalar`'s default
  `time.localtime` reads the process zone, which on gx10-1 is UTC, so without
  this the curve would peak at 18:00-22:00 Vancouver time. A test holds the
  constant equal to `jobs.yaml`'s zone and `context.blocks.DEFAULT_TZ`; an
  unknown zone warns and falls back rather than stopping the boot.
- Knob off, `tau_s` and `wake` are today's arithmetic (tested at five hours,
  and at 03:00 as the old halving).
- The `body.rest` row gains `tau_mult` and `wake_ceiling`, so the night's
  curve leaves evidence.
- Reset sites: `wake()` takes the ceiling; the constructor's `W = 1.0` and the
  disabled scalar's are not wakes and are unchanged.
- 16 test functions in `tests/rules/test_rest_circadian.py` (parametrised);
  the sequence at 03:00 local reaches drowsy in about 16 minutes, a wake to
  0.6, drowsy again in about 8. Mutants 6 of 6 caught
  (`bench/129/cloud/a6_mutants.out`), including "the process zone instead of
  Vancouver".

**A5**, `deploy/brain.env.example` carries `BRAIN_MIND_PRESENCE_WAKES=1`
(`mind_loop/loop.py:183` reads it; the code default stays off). Docs only.

## 7. The gates

Run in the cloud container on a still tree: `make test` at `db401b6` (A1-A6
merged), `make test-orders` at `3fcfb33` (the same code plus the A6 mutant
record under `bench/`, which no collector reads). This results file is the
only change after them, and it is docs.

| gate | command | result |
|---|---|---|
| lint | `make lint` | ruff clean; shadow-lint 503 tracked files clean |
| whole tree | `make test` | 6,994 passed, 30 skipped, 1 xfailed, 0 failed, 489 s |
| orders | `make test-orders` (3 orders, seeds 564410328, 974766017, 72418799) | each exit 0, each 7,024 tests in 243 files, finished 2026-09-30T23:35:39Z |
| clock | `make test-clock` | not run: not a push gate (Makefile), and three whole suites |

**Skipped here and why:** the 30 skips include the golden replays, whose
recordings live only in gx10-1's `~/bench-archive/31`; A4 is a perception
change and is not landed until gx10-1 has run them (section 8).

**Two earlier reds, both accounted for:** a first whole-tree run started
before any edit and overlapped them (it certifies nothing) read two failures.
`test_the_crop_costs_the_tick_less_than_a_millisecond` measured this
container's CPU (p95 2.60 ms against a 2.0 ms ceiling, memcpy 4.3 GB/s) and
failed again once on the pre-A6 tree, then passed in the final run; it times
perception code nothing here touches. `test_every_family_this_process_registers_is_inside_the_startup_seal`
passed solo and in every later run. And one `test-orders` run was stopped
because the A6 merge landed in the tree while it ran; it was rerun from the
start on the final tree.

## 8. What gx10-1 needs to land phase A, and what stays untested

**Landing, in order** (CLAUDE.md; each a step line naming the commit, the
child pid that holds the store, the knobs from the running process, the
WARNING and ERROR counts in the first minute, and the boot's first rows):

1. Pull and receipt on gx10-1: `make lint`, `make test`, `make test-orders`,
   and the golden replays (A4 is a perception change and is not landed until
   the box holding `~/bench-archive/31` has run them).
2. **Migration 0018 is a ledger rebuild at the brain's next boot.** Measure it
   first on a backup-API copy of the live store (results 18 Part B's method);
   the rebuild runs inside the brain's boot, so its time is added to that
   restart's outage. After the go-live wipe it costs nothing.
3. Perception restart (A4). **A4 has no knob:** the first `person.attentive_flip`
   rows arrive with the restart. The step line reads the new child's
   `tick_started` and the first flip row bounded by it.
4. Brain restart (A1-A3, A6 code; 0018). With no env line added, every knob is
   off and the brain behaves as before except for the 0018 rebuild, the
   `body.doa` rows (written whenever the body sends a bearing, knob or not)
   and `/health`'s new `body.orient`/`body.mood_push` (both `null`) and
   `body.gaze_relay.policy` (`follow`).
5. Arming, one knob per announced restart, each with the plan's measure read
   after: `BRAIN_GAZE_POLICY=1` (share of present time in follow vs explore
   from `social.gaze_policy` rows; relay frame rate), `BRAIN_MOOD_ON_CHANGE=1`
   (mood frames per hour against mood-row changes), `BRAIN_REST_CIRCADIAN=1`
   (time from the last turn to `resting` by hour of night, from `body.rest`
   rows, against the week before).

**Untested here, and first exercised by the landing:**

- how the head's motion under `Explore` reads to a person (Ryan's eye), and the
  relay-frame rate on a live robot with synthetic targets;
- that a body-side latency figure excludes synthetic targets (`track_id` null,
  no `image`, `frame_ts == ts`);
- that the Pi's `doa_deg` is ever non-null (contract 3.9: null until measured),
  and that its zero is the head's forward direction (`orient.HEAD_RELATIVE`);
- the body's posture following pushed `mood` frames;
- the attentive-flip rate on a real person (the rules' "several a minute");
- migration 0018 on the live store (time, and the FTS rebuild's size);
- the circadian curve over a real night, read from `body.rest` rows;
- the prefix warm and every other boot row after the landing restart.
