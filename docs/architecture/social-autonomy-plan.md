# Social autonomy: the implementation plan

**Status:** plan, 2026-09-30, for design revision 4
(`docs/architecture/social-autonomy-design.md`). Written in the cloud session
on Ryan's word ("address the results and then write an implementation
plan"). Each work package below is written to become one brief under
`docs/tasks/`; the planning session assigns the numbers.

## Handoff, 2026-10-01 (read this first)

**Where it stands.** Phase A's CODE is on `main` (`fb3e368`, results 129),
written and gated in the cloud; NOTHING is live. Every behaviour is behind a
knob that is off in code, except A4's ledger event and migration 0018, which
arrive with the next perception and brain restarts.

| package | state | record |
|---|---|---|
| A1 gaze policy (`BRAIN_GAZE_POLICY`), migration 0018 (`social` source) | code on main, not live | results 129 s2-3 |
| A2 `sensors` dispatch, orient reflex (inside `BRAIN_GAZE_POLICY`) | code on main, not live | results 129 s4 |
| A3 mood on change (`BRAIN_MOOD_ON_CHANGE`) | code on main, not live | results 129 s5 |
| A4 `person.attentive_flip` (no knob) | code on main, not live; golden replays owed on gx10-1 | results 129 s5 |
| A5 env line | done (docs) | |
| A6 night as energy (`BRAIN_REST_CIRCADIAN`) | code on main, not live | results 129 s6 |
| B1 to G2, the Pi step | not started | below |

**What gx10-1 owes before phase A is live** (results 129 section 8, in
order): the receipt and the golden replays; migration 0018's time measured on
a backup-API copy of the live store (it rebuilds `ledger` at the brain's next
boot); a perception restart (A4); a brain restart; then each knob armed in
its own announced restart with the measure the package names. The stand-down
of 2026-09-28 (RYAN-DECISIONS) is his to lift before any of it.

**Deviations already taken in phase A** (each argued in results 129 and in
the module's header): no FTS exclusion for `social` (it would corrupt an
external-content index; recall's `LEDGER_SOURCES` excludes it instead); the
orient reflex's 0.6 confidence floor applies only when the body sends one
(it never does today), two agreeing samples stand in; "no face on the slot"
is "no face TRACKED", seen or pushed; a 10 s orient refractory; A3 pushes the
latest mood when the 30 s window closes rather than dropping it; A1's
"switch `Follow` after 2 s of speech from a new bearing" moved to C1.

**What can be done next without a box, and what cannot.** Code and tests
for B1, C1, C2, D1, D2 (less its simulated-hour bench, which is CPU-only and
CAN run in the cloud), D3, E1, E2, F1, F3's Roon transport against a stub
core, G1 and G2. NOT without a box: B2 (a prompt landing with a bench on the
engine), E3's and F2's engine reads, every landing and measure, the Pi step.

**B1, read before starting: the inputs as the code has them** (surveyed
2026-10-01 by a read-only agent; items 3, 4 and 5 were re-read by the cloud
session, the rest are the agent's citations and are checked before use):

1. `state.room_now` is written by perception (`perception/room.py:974`) on a
   signature change or every 5 s; a write over the store socket runs
   `Store.set` on the brain's asyncio loop (`store/server.py:352-363`), so a
   view hook fires in the brain. Roster keys are `ROSTER_*` in
   `perception/row_keys.py` (`key`, `identity`, `pid`, `attentive`,
   `present_s`, `bearing_deg`, ...).
2. **The deployed microphone path emits no end-of-turn event the brain can
   subscribe to.** The mic socket runs `drive=0` and the Pi re-submits the
   text as `chat.send`; the first brain-side trace is the `turns` row with
   `role="user"` (`turn/engine.py:4542`) and a `turn_admitted` ledger row.
   The scene's `ended` conjunction (design 3.2: "25 s since the last
   `turn_end`") must be re-stated on the `turns` row or the `turn_marks`
   ledger row, by a view hook on `turns`/`ledger`. This changes B1 and C1.
3. *The gate row is `"kind": "gate"`, not `event`* (`turn/gates.py:1873`,
   `source='gateway'`), voice turns only, in `brain/turn/gates.py` (not
   `gateway_voice/gates.py`). Addressed against ambient is the `gate` field:
   `floor:classifier:ambient` and `floor:margin:ambient` (admit false) against
   `floor:name`, `floor:solo`, `floor:*:respond`.
4. *Absence:* the wake row's `away_s` (named people, gone >= 300 s,
   `people.py:1057`) and `person.reappear`'s `away_s` (re-entries within
   600 s, `people.py:921, 957`). An anonymous person away longer has no
   absence figure the brain reads; the scene says `unknown`, never 0.
5. *Speaking:* `state.voice.speaking` (`row_keys.SPEAKING_STATE_KEY`), written
   on change by `SpeakingWriter.note` (`speaking_state.py:131`); in process,
   `speaking_state.writer().describe()["busy"]`. The onset singleton is
   `speech_onset.writer().snapshot()["busy_effective"]`, a file, no hook.
6. Non-terminal runs: `console/api.py:_runs_in_flight` (latest row per
   `run_id`, no session filter) or `tools/quiet_gate.py`'s `CLAUSE1_SQL`;
   in memory, `RunEngine._session_busy(session_id)`.
7. `state.mute` is a bare boolean (`body/mute.py:217-219`); decode it with
   `muted_from_row`, never `.get("muted")`.
8. The lifespan pattern: build in `start()`, `start()`/`attach()` the task or
   hook in `_lifespan`, stop in `_teardown` under a `_shutdown_step` label
   (A1-A3 follow it; `app.py`).

**Tools left for the next session.** `bench/129/cloud/mutate.py` is the
must-fail harness (spec JSON: file, tests, mutants); every phase A package
was audited with it. Agents in worktrees import the MAIN tree's code through
the shared venv, so test an agent's work after merging it, never in its
worktree; and never merge into a tree a gate is running on.

**Ground rules the plan carries into every package** (CLAUDE.md):
- **Box:** every package is gx10-1's unless it says otherwise; gx10-2 has no
  unit that imports `brain/` or `perception/`. The Pi step is its own package.
- **Worktree:** `brain/`, `mind/` and `perception/` edits on gx10-1 happen in
  a sparse worktree on tmpfs with `UV_PROJECT_ENVIRONMENT` and `UV_NO_SYNC=1`,
  `PYTHONPATH` on the worktree's src dirs and `<package>.__file__` asserted
  inside it; the `.pth` sha256 read before and after.
- **Gates before a push:** `make lint`, whole-tree `make test`,
  `make test-orders`, `make test-clock`, on a still tree, with the receipt on
  the union after any rebase; a perception change is not landed until gx10-1
  has run the golden replays (`~/bench-archive/31`).
- **Landing:** a restart is a publish: `python3 tools/quiet_gate.py
  --window-seconds 900 && systemctl --user restart <unit>` in ONE chained
  call, 600 s since his last turn while he is awake; the step line names the
  commit (`merge-base --is-ancestor`), the child pid that holds the store,
  the knobs from the running process, the WARNING and ERROR counts in the
  first minute, and the boot's expected first rows.
- **Records:** a results file per package under `docs/results/`, raw under
  `bench/NN/`; every count with its query; a `/metrics` snapshot before any
  change whose effect is read from the engine.
- **Privacy:** rows carry kinds, times and lengths, never words; the
  `social` ledger source is excluded from recall's `LEDGER_SOURCES`; no
  `SELECT json` on a text-bearing source in any results file.
- **Tests:** fixtures built by calling the writer; sequences, not
  predicates; a new check is seen to fail first; no literal stamps a window
  reads; every `query` passes `order`; singletons swapped per file; a guard
  that must be seen raises `BaseException`; the mutation audit on an
  unmutated green baseline with `.pyc` dropped and mtime pushed.
- **Knobs:** every package lands behind an env knob defaulting OFF in code,
  armed by an env line and an announced restart, with the way back being the
  line removed. The pipeline-selecting knob (`BRAIN_SOCIAL_MOMENT`) is set in
  every test helper from the live value.

## Phase A: the gaze policy and the scene's inputs

### A1. `GazeRelay` policy interface (brain)

- **Files:** `brain/src/brain/body/gaze_relay.py`; a new
  `brain/src/brain/body/gaze_policy.py`; `idle.py`'s `ExploreBuckets` logic
  ported brain-side (the body's copy stays off until the Pi step).
- **Interface:** `GazeRelay.set_policy(Policy)` where `Policy` is one of
  `Follow(key)`, `Glance(key, dwell_s, then=Policy)`, `Explore(period_s,
  checkin_s)`, `Away(key)`, `Orient(bearing_deg, ttl_s)`. The relay keeps
  pushing at its own cadence; the policy decides which target. Default at
  boot: `Follow(any)`, i.e. today's behaviour, until `BRAIN_GAZE_POLICY=1`.
- **Rows:** `social.gaze_policy` ledger event on change (policy kind,
  target key, no bearing of a person beyond what `room_now` already carries).
- **Tests:** a fixture that builds relay frames by calling perception's gaze
  writer; sequences: `Explore` with a person present produces a check-in
  glance inside `checkin_s`; `Glance` returns to the previous policy after
  `dwell_s`; `Away(key)` never pushes that key's bearing; a `Follow` switch
  needs 2 s of speech from the new bearing; a policy set while the relay is
  paused (`BRAIN_GAZE_RELAY=0`) pushes nothing. A must-fail run: a mutant
  that ignores `dwell_s`.
- **Landing:** brain restart, gated. Step line reads `BRAIN_GAZE_POLICY`
  from the child's environ (one name, matched, never printed) and the first
  `social.gaze_policy` row.
- **Measure:** share of present time in `Follow` vs `Explore` per hour,
  from `social.gaze_policy` rows; head-motion rate from the body's `pose`
  frames (results 111's instrument).
- **Acceptance:** with `Explore` on and Ryan at his desk and silent, `Follow`
  under 50 % of present time and at least one check-in glance per 90 s (the
  focus rule of C1 then governs conversation); no
  relay-frame rate change (5.5 Hz ± 0.5).
- **Depends on:** nothing. **Pi:** none.

### A2. The `sensors` frame and the orient reflex (brain)

- **Files:** `brain/src/brain/body/server.py` (`BODY_TELEMETRY_FRAMES` gains
  `sensors`; the dispatch arm at `:650`), `brain/src/brain/body/telemetry.py`
  (a `doa` row: bearing, confidence, ts, at most 1 Hz, and only when
  confidence ≥ floor), `gaze_policy.py` (`Orient`).
- **Rule:** orient only when the relay's `last_push_at` is older than the
  target TTL (no face on the slot), two consecutive samples ≥ 60° off the
  current yaw, confidence ≥ 0.6; one glance, `Orient` TTL 3 s.
- **Tests:** a `sensors` frame built by the body's own builder
  (`body/frames.py`) reaches the telemetry method (seen to fail first with the
  arm absent); the two-sample rule as a sequence; no orient while a face is
  on the slot.
- **Landing:** with A1's restart. **Measure:** orient acts per hour; the
  share followed by a face appearing within 5 s (the reflex's own hit rate).
- **Acceptance:** the arm dispatches; zero orients while a face is tracked;
  hit rate reported, no target.
- **Depends on:** A1. **Pi:** none (the frame is already sent).

### A3. Mood pushed on change (brain)

- **Files:** `brain/src/brain/body/server.py:294` (`_mood_frame`), the mood
  writer in `mind/mood.py`'s consumer; a rate limit of one push per 30 s.
- **Rule:** the push writes the same row the converge path reads, so a
  reconnect converges to the pushed posture (systems 15).
- **Tests:** a mood change produces one frame within the limit and a second
  change inside 30 s produces none; a reconnect after a push replays the
  pushed values (fixture from the writer).
- **Landing:** with A1. **Measure:** `mood` frames per hour vs mood-row
  changes per hour.
- **Depends on:** nothing.

### A4. `person.attentive_flip` as a ledger event (perception)

- **Files:** `perception/src/perception/people.py` (the emitter, beside
  `person.reappear` at `:838, 874`), `row_keys.py` (the new key in
  `ROOM_EVENT_TYPES` and the census), `docs/rules/perception.md` (the name it
  already uses at `:71`).
- **Rule:** one event per transition with `attentive`, `key`, and the
  transition's `was`; `room_now.gaze` stays `{}`;
  `tests/rules/test_perception_room.py:702-704` unchanged.
- **Tests:** the emitter driven by the track fixture the existing attentive
  tests use; the census test gains the key; the golden replays run on gx10-1
  and the event count per recording recorded.
- **Landing:** perception restart, gated; the step line reads the new
  child's first `tick_started` and the first `attentive_flip` row bounded by
  it.
- **Measure:** flips per present hour on a static person (the noise figure
  the rules quote as "multiple times per minute", now measured).
- **Acceptance:** the event exists, the replays are green, the flip rate is
  in results.
- **Depends on:** nothing. **Not a gate change.**

### A5. The greeting's env line

- **Files:** `deploy/brain.env.example` gains `BRAIN_MIND_PRESENCE_WAKES=1`
  with its comment; the code default stays off (`loop.py:152`).
- **Landing:** docs only; the live env already has it on (results 35).

### A6. Night as energy (brain; RYAN-DECISIONS 26.2)

- **Files:** `brain/src/brain/turn/gates.py` (`RestScalar.tau_s` at
  `:661-666`, `RestScalar.wake` at `:681-690`, `GateConfig` for the knob and
  two curve constants); `brain/src/brain/body/rest_watch.py` (the `body.rest`
  row gains `tau_mult` and `wake_ceiling`, so the curve leaves evidence).
- **Rule:** behind `BRAIN_REST_CIRCADIAN` (default off, so the dataclass
  default is the way back): the night step becomes a curve on local hour,
  1x by day, 2x at 23:00, 4x from 01:00 to 05:00, 1x by 08:00, linear between;
  `wake()` sets W to a ceiling of 1.0 by day falling to 0.6 at 03:00, never
  below `rest_drowsy_at + 0.2`. Everything else in the scalar is unchanged:
  the hysteresis, the depth formula, the frame gate, and the turn path's
  "resting answers only its name".
- **Tests:** the curve at each anchor hour and between, across DST (the
  scheduler's zone, not UTC, CLAUDE.md's clock rule); the ceiling never under
  the drowsy threshold; a sequence at 03:00 local: quiet from awake to drowsy
  in about 16 minutes, a wake to 0.6, drowsy again in about 8; the same
  sequence at 12:00 unchanged from today's (a must-fail run with a mutant
  that applies the ceiling by day). The helpers set the knob from the live
  env value (CLAUDE.md's pipeline-default rule).
- **Landing:** brain restart, gated; the step line reads the knob from the
  child's environ and the first `body.rest` row's `tau_mult`.
- **Measure:** `body.rest` rows per night (W, depth, `tau_mult`); time from
  the last turn to `resting` by hour of night, from the rows, before and after.
- **Acceptance:** the night's time-to-rest falls against the week before at
  the same hours; no change by day.
- **Depends on:** nothing. **Pi:** none.

## Phase B: the scene

### B1. `brain/social/scene.py` and the feed (brain)

- **Files:** new package `brain/src/brain/social/` (`__init__.py`,
  `scene.py`, `rows.py` with the row constants shared by every writer and
  reader); `brain/src/brain/store/schema.sql` (the `social` ledger source
  and its FTS exclusion; a migration); `brain/src/brain/context/recall.py`
  (`LEDGER_SOURCES` unchanged, with a test that asserts `social` is absent
  from it).
- **Feed:** `Store.register_view_hook("room_now", enqueue)` where `enqueue`
  puts the row on an `asyncio.Queue` and returns; the scene task drains it.
  *Corrected 2026-10-02 (task 131): the first argument is the hook's NAME and
  `tables=None` means every write; the filter is `tables=("state",)` with the
  hook comparing `key == "room_now"`; the hook receives `(table, key)`, not
  the row, so it enqueues a notification; and it can fire off the loop
  (`tools/memory.py` writes `state` via `to_thread`), so the enqueue is
  `loop.call_soon_threadsafe`. Brief 131 carries the citations.*
  The gateway's speech events and the gate rows are read by subscription
  where one exists and by an ordered query otherwise.
- **State:** `social.scene` (people with `attentive`, episode start, absence;
  activity enum and `interruptible` when B2 lands; conversation state
  including `ended`).
- **The `ended` conjunction:** no non-terminal run on `reachy` (the latest
  state per `run_id`, never a row count), `state.voice.speaking` false, no
  speech onset busy, 25 s since the last `turn_end`. Each clause driven to
  true and false in a sequence test; the whole tested as the sequence "run
  ends, audio tail 12 s, then 25 s".
- **Openings:** `social.opening` rows for: the attentive episode start (after
  ≥ 10 s not attentive), the `wake` row plus absence, `turn_end`, an ambient
  gate row (first after ≥ 5 min quiet; the next two in 5 min suppressed),
  and later the activity change.
- **Tests:** every opening built by calling its writer (the wake sink, the
  gate row writer, the gateway's `turn_end`); the hook never computes (a
  test that times the hook under a slow consumer); the empty store renders an
  empty scene; a restart mid-episode reloads it.
- **Landing:** brain restart, gated, behind `BRAIN_SOCIAL_SCENE=1`; a
  `/metrics` snapshot is not needed (no engine calls).
- **Measure:** openings per hour by kind; hook latency p50/p95 (the store's
  own write timing, results 31 B.3's instrument).
- **Acceptance:** the scene row is fresh within 2 s of a `room_now` change;
  the opening census matches the design's kinds; no `social` row carries a
  text field.
- **Depends on:** A4.

### B2. The structured gist (perception, a prompt landing)

- **Files:** `perception/src/perception/gist.py` (`GIST_SYSTEM` at
  `:327-370`; the fold at `:1510-1524`; `GIST_MAX_TOKENS` at `:212`).
- **Rule:** the model returns the sentence AND two lines `activity: <enum>`
  and `interruptible: <0-1>`; the fold parses them into sibling keys of
  `text` and never leaves them in `text`; the enum is closed (idle, desk,
  eating, talking, moving, resting, unknown); an unparseable answer keeps the
  sentence and sets `activity: unknown`. The ceiling is raised by the
  measured cost of the two lines (bench: 40 calls on the stand-in path with
  the old and new prompt, `completion_tokens` and `finish_reason` per call).
  A change of `activity` is believed only when two consecutive gists agree
  (activity-novelty's rule).
- **Prompt landing:** repair, green, commit; apply, green, commit; gated
  restart, with the patch held under `bench/NN/` between (CLAUDE.md's prompt
  rule). The prompt is the one Ryan ruled on 2026-09-24; the results file
  says what changed in it, and the scene's `_clamp` line is checked to still
  render prose (`blocks.py:367-429`).
- **Tests:** the parser on the writer's own output shapes (a sentence with
  and without the lines, the lines in either order, a cut-off answer); the
  two-gist confirm as a sequence; `_gist_line` renders no `activity:` text.
- **Measure:** `finish_reason='length'` count per day before and after
  (task 88's instrument); the enum's census after a day.
- **Acceptance:** `length` finishes not above the baseline; the enum
  populated on ≥ 90 % of rows; the console's Scene line unchanged in shape.
- **Depends on:** nothing further; RYAN-DECISIONS 26.9 ruled yes.

## Phase C: answering and openness

### C1. Openness, focus and `state.social.moment` (brain)

- **Files:** `brain/src/brain/social/moment.py` (the variables and their
  persistence only, in this package), `gaze_policy.py` (the rendering table
  of design 3.3 and the focus table of 3.1), the `mood` push (A3).
- **Focus (RYAN-DECISIONS 26.6):** `F(p)` per present person, set to 1 by an
  addressed utterance or a reply, +0.3 on an answered bid, decaying with a
  20 s half-life from the later of the last `turn_end` and the end of the
  robot's speech. `F ≥ 0.6`: `Follow` with a 0.6-1.5 s glance aside every
  15-40 s (more often while the robot speaks); `0.25-0.6`: `Follow` with a
  look aside every 6-12 s; under 0.25: `Explore` with check-ins every 30-90 s
  rising to 60-120 s. A look in silence is answered with a `Glance` and does
  not raise `F`.
- **Rows:** `state.social.moment` (openness, focus per person, current
  episode, held queue, boredom clock, per-person cooldowns) written on
  change, loaded at boot; `social.openness` on change; `social.focus` when a
  person's `F` crosses a threshold (not per tick).
- **Tests:** a restart mid-withdrawal reloads withdrawn and its expiry; each
  openness renders the policy the table says; focus as a SEQUENCE built from
  the gateway's own `turn_end` and speaking writers: a conversation holds
  `Follow` with glances away inside the stated band, then silence leaves
  `Follow` in about 15 s and reaches `Explore` by about 40 s; a look in
  silence yields one `Glance` and no rise in `F` (a must-fail run with a
  mutant that lets a glance raise `F`); resting suppresses L3's own
  emotion frames (a sequence with `rest` depth rising); the moment row's
  clock fields derive from `now` and pass `make test-clock`.
- **Landing:** with C2. **Depends on:** A1, B1.

### C2. Answering (brain)

- **Files:** `moment.py` (the mirror table as the first pass), `bid.py`
  (rungs 0 and 1 only), `rows.py` (`social.act`, `social.outcome`).
- **Rules:** an attentive episode start → `Glance` if the policy is not
  `Follow`; rung 1 (`emotion curious 0.2`) if the episode lasts ≥ 2 s; an
  ambient gate row → `Glance` with the 5-minute habituation; no act while
  `speaking` or `resting`; every frame through `broadcast_robot`; `delivered`
  from the queued count; outcomes scored only on delivered acts, on LEVEL,
  into the ANSWERED posterior's rows.
- **Tests:** the habituation as a sequence (three ambient rows in five
  minutes → one glance); an act with no robot client → `delivered: false` and
  no outcome row; an outcome on a held gaze (level, not edge) reads positive;
  a mutant that scores on the edge is caught.
- **Landing:** brain restart, gated, behind `BRAIN_SOCIAL_ANSWER=1`.
- **Measure:** episodes answered inside the window; acts per hour; the
  first `social.outcome` census.
- **Acceptance:** ≥ 80 % of attentive episodes ≥ 2 s answered; zero acts
  while speaking (query); zero outcome rows on undelivered acts.
- **Depends on:** C1.

## Phase D: initiating on rungs 0 to 3

### D1. Candidates, pressure and the held queue (mind, brain)

- **Files:** `mind/src/mind/candidates.py` (the wrapper: target, value,
  lowest rung, shelf life, obligation; pressure with a 300 s half-life);
  `drives.py` unchanged (levels in); `curiosity.py` and `rhythm.py` gain a
  `candidates(now, scene)` function each; `moment.py` (the held queue, cap
  5, TTL 900 s, flushed at the next opening with gates re-checked).
- **Tests:** pressure integrates below threshold and decays (clock-shifted);
  the held queue's TTL and its flush order; obligations bypass the queue;
  fixtures built from the drives' own tick.
- **Depends on:** B1.

### D2. The moment's gate, one draw per episode, refractories (brain)

- **Files:** `moment.py`; `mind/route.py` (the formula, the dampers and the
  hard gates MOVE here with their tests; `match_intent`, `fire_intent`,
  `record_bind`, `TOLD_SILENT_RE`, `DURABLE_STATE` stay);
  `brain/mind_loop/loop.py` (`APPRAISE_JOB` and `ROUTE_JOB` unregistered
  when `BRAIN_SOCIAL_MOMENT=1`; PRESENCE and RESIDENTS untouched;
  `tests/rules/test_mind_loop.py:779-781` updated for the knob).
- **Rules:** `drive = max(0, value + pressure − dampers)`; gain after; the
  depth clamp; one `welcome` draw per (person, rung, episode); ε = 0.05 per
  person per day; refractories by query over `social.act`; no daily cap;
  `TOLD_SILENT_RE` reused with person scope through
  `capture_told_silent`'s heard window; mute as a state with the 1800 s
  post-unmute damper; no deep-night gate (RYAN-DECISIONS 26.2: the gain clamps to ≤ 0
  while rest depth > 0, and night reaches the gate through A6's energy and
  the rest damper); strangers on the shared prior at every rung; rung 3's
  `sfx` gated on `beeps`.
- **Tests:** the damper invariant (a dominating damper zeroes drive at every
  gain, seen to fail on a mutant that applies gain first); one draw per
  episode (a mutant that redraws per tick is caught by a rate test over a
  simulated hour); ε fires for a person whose posterior is at the floor;
  the refusal fixture of sentences that must NOT match; mute blocks rungs
  4-5 and scores nothing; a restart reloads cooldowns; the whole as the
  sequence "opening, rung 0, positive, rung 1, none, cool down".
- **Bench before landing:** an hour of simulated scene rows at the prior,
  reporting bids per hour by rung, idle and focused (the pre-registered
  reading the HRI review asked for), recorded in results.
- **Landing:** brain restart, gated, behind `BRAIN_SOCIAL_MOMENT=1` (the
  pipeline knob; every helper reads it).
- **Measure:** bids per hour by rung; response rate by rung; refractory
  hits (should be ~0); `welcome` draws per episode (exactly 1).
- **Acceptance:** the bench's figures within the pre-registered bands; on
  the robot, refractory hits 0 in the first day; no act while speaking.
- **Depends on:** C2, D1.

### D3. `bid.py` rungs 2 and 3 (brain)

- **Files:** `brain/src/brain/body/bid.py`.
- **Rules:** rung 2 = `Glance` + `emotion curious 0.4` + `sfx face_lock`,
  the tick labelled as a stand-in in the row (`render: standin_tick`) until
  the Pi bank exists; rung 3 = an emotion ≤ 0.4 by valence, never
  `surprised`, never stacked on a reply's tags, never while speaking.
- **Tests:** composition per rung by frame type and field; `beeps` off
  suppresses the tick; a rung 3 while `speaking` is refused.
- **Depends on:** D2.

## Phase E: the agenda and speech

### E1. The agenda table and its writers (mind)

- **Files:** `mind/src/mind/agenda.py` (schema, TTLs, best-moment
  matching, the same-day decline rule); `rituals.py`, `intentions.py`,
  `becoming.py`, `loom.py`, `reverie.py` gain `agenda_items()`; the proposal
  spool's rows migrate.
- **Tests:** each writer's items built by calling it; expiry under
  `test-clock`; "once per day per person" with the zone named
  (`America/Vancouver`) and the day from the row's stamp; a raised item not
  re-raised the same day.
- **Depends on:** D1.

### E2. The proactive submitter and the history label (brain)

- **Files:** `brain/src/brain/social/submit.py`; `brain/turn/engine.py`
  (`4542-4553`: the user row for `trigger == "proactive"` carries the fixed
  marker and `source="social"`); `brain/context/history.py:1293-1297` (rows
  with `source == "social"` rendered as the robot's own prompt, never as the
  user's); `deliver.py:537-543` (the inner voice's grounding block, the
  same); `mind_loop/loop.py:576-578`'s `SpeechHold.admission()` reused.
- **Rules:** before submitting: `state.mute` false, rest depth under the
  damper, the speech hold open, no active run on `reachy`, TTS answering
  (one request); BUSY or preemption → `delivered: false`; the call at
  `AMBIENT_PRIORITY`, registered abortable; the directive's prefix cost read
  from `prompt_tokens_cached` before and after.
- **Tests:** each pre-check as a SHUT/OPEN pair through the entry point; the
  history renderer with a social row (fixture from the engine's own writer);
  a BUSY collision as a sequence with a live run.
- **`/metrics` snapshot** stored before the landing.
- **Landing:** brain restart, gated, behind `BRAIN_SOCIAL_SPEECH=1`.
- **Measure:** remarks per day; replies per remark; TTFT of Ryan's turns
  that collide with a remark (the collision instrument from results 106).
- **Acceptance:** zero history lines rendering a social row as his; every
  undelivered remark carries a reason; the collision TTFT reported.
- **Depends on:** D2, E1.

### E3. L4 words with caps (brain)

- **Files:** `mind_loop/propose.py` and `deliver.py` reused for rungs 4-5;
  `social/l4.py` with per-job hourly caps (words: the rung-4 refractory's
  rate; interpretation: 6/h; thought: unchanged) and `STAY_SILENT` or a
  lower-rung answer honoured.
- **Tests:** caps as sequences; a lower-rung answer routes to `bid.py`.
- **Depends on:** E2.

## Phase F: own activities and the Glance

- **F1.** `mind/src/mind/activities.py`: RRRobot's picker rule (weight ×
  recency damping × availability), the residue as agenda items, the
  discharge of restlessness; `gaze_policy.py` gains the per-activity
  `Explore` parameters. Tests: variety without a rotation (a sequence over a
  simulated day); the discharge on the drives' own tick.
- **F3.** Music (RYAN-DECISIONS 26.4, RRRobot's rule: the office zone,
  volume 8, 17:00-22:00 local, someone present, no live conversation,
  stopped by a `TOLD_SILENT_RE` match). Needs a Roon play transport first:
  `integrations/roon.py` has the status reader and `NOT_BUILT` for play,
  pause and volume, so F3 starts with that transport and a stub-core test,
  then the activity. The hours are read in the scheduler's zone.
- **F2.** An event-gated frame for L4 job 2 (RRRobot's Glance), under the
  6/h cap, with the frame never stored (the gist row's rule). A `/metrics`
  snapshot before; the describe-collision TTFT after.

## Phase G: learning

- **G1.** `mind/src/mind/receptivity.py`: two Beta posteriors per person
  (answered, initiated) under `mind.people.<key>.receptivity.*`, a nightly
  discount of 0.9, hierarchical (shared, per-person after 30 rows,
  per-context after 30 in the cell); positive and negative update, "none"
  does not; strangers hold the shared prior only and no cell is kept for
  an unknown face (design 3.10). One more nightly faculty in
  `mind/nightly.py`. Tests: the fold on `social.act`/`outcome` rows built by
  `bid.py` and the outcome writer; "none" leaves the posterior unchanged;
  the wipe (`danger.py`) takes `mind.people.*` (a test that runs the wipe on
  a seeded store).
- **G2.** Motive gains as becoming's numeric output, read by `candidates.py`;
  moved only on rows whose outcome is positive or negative.
- **Measure:** posteriors per person per night; ε-bids per day (never 0).

## Phase H: the decision engine (design 3.11; added 2026-10-13 on Ryan's word)

- **H1. The service (gx10-2; brief 158).** `llama-server` from the pinned
  build of results 157 as a `--user` unit `deploy/gx10-2/decision-d3-flash.
  service`, Q8_0 (`ggml-org/vllm-d3-flash-GGUF`), bound to
  `${HEXAPOD_BIND_ADDR}:8020`, keyed (401 without the key, the Tier B
  comparison rule), `Restart=always`, an ExecStartPost readiness barrier that
  drives one real question, a watchdog unit in the task 99/102 shape for its
  first live load, `models.lock` and the manifest updated. Measure: 1 Hz
  record across the load; the four speech endpoints unchanged (401/200/404/
  404) after it serves.
- **H2. The client and the row (brain; brief 158).** `brain/decision/
  client.py`: one call shape (state text, questions with options), a 250 ms
  budget, no code default for the address (read from the env or fail loudly,
  the dead-host rule), fail-open to the caller's live path WITH a
  `social.decision` row carrying `fallback: true` and the reason. The row:
  question kind, options, probabilities, chosen, the live path's answer,
  `consumed: false`, run or turn id; never the state text. `row_keys` in both
  modules; the ledger source `social`.
- **H3. D3, D2, D1 consumed behind per-question knobs and thresholds (brain;
  brief 158; REVISED 2026-10-13 on Ryan's word, no shadow week).**
  `BRAIN_DECIDE_WORTH`, `BRAIN_DECIDE_RESPONSE`, `BRAIN_DECIDE_ADDRESSED`
  (allowlist form, off in code), each with `BRAIN_DECIDE_<Q>_MIN_P` (0.8, 0.8,
  0.9). D3 gates L4 job 1 (`hold` and `drop` act; `raise` lets the call run);
  D2 feeds the outcome writer (the regex kept as a sibling flag on the row);
  D1 ASYMMETRIC: `robot` changes nothing, the other three suppress the answer
  only above the threshold and the console marks the turn. Below threshold or
  on any failure: today's path, the row counting it. Measure: rows per day per
  question; consumed share; fallbacks by reason (expected 0 after the first
  hour); the gate rows, outcome rows and L4 call counts against the previous
  day's.
- **H4. The labelled session and the daily reading (planning session).** One
  twenty-minute scripted session with Ryan (talk to the robot; talk to someone
  else present; mutter; interrupt with "stop" and with "mm-hm"), the order
  named by him afterwards and matched to the rows by time, no words copied.
  Then daily per question: agreement with the live path, consumed share,
  the store's outcome column (D1: a FINAL run he continued; D2: the
  posterior's own window; D3: words or `STAY_SILENT`) against the consumed
  answers, the disagreements by kind and count; a threshold or a knob moves
  the same day, recorded in the handoff.
- **H5. The next questions** (D4, D5, D8, then D9 and D7) each enter the same
  way: knob, threshold, the live path as the counted fallback, its own
  announced restart; **D6** needs the partial-transcript stream and is its own
  package.
- **Vision arm:** the mmproj bench is a separate brief after H5, not a
  dependency of anything above.

## The Pi step (body; when a deploy is taken for any reason)

- **Precondition:** the stand-down of 2026-09-28 lifted; Ryan reachable
  (RYAN-DECISIONS 18); the body at task 118's accelerometer-only touch.
- **Changes:** `IDLE_REFRESH_ENABLED = True` (`idle.py:130`); the motion
  reaction given a `get_motion_reaction` on its worker or the voice removed
  from `_always_on` (`manager.py:300-301`); a `vocal` sfx bank of 3-5
  non-lexical clips with a rising contour (added to `SFX_BANKS` on both
  sides, the emitter refusing unknown names as today); `BODY_TOUCH=1` in the
  env; the stale "sfx plays nothing" docstrings in `consumer.py` corrected
  with a date.
- **Route:** `uv build body --wheel -o body/env/wheels`, the wheel to the
  Pi, `pip install --force-reinstall --no-deps`, the daemon's two-call way
  back, `pip show body`, the app status and the camera's 200; never `make
  robot-deploy`.
- **After:** D3's rung 2 switches from the tick to the bank
  (`render: vocal`); A1's `Explore` may hand idle glances back to the body
  or keep them brain-side (measured: which produces fewer relay frames).

## Order and dependencies

```
A1 --> A2 --> C1 --> C2 --> D2 --> D3 --> E2 --> E3
A3 --'        ^      ^      ^             ^        A6: independent
A4 --> B1 ----'      |      |             |
B2 (prompt) ---------'      |             |
D1 -------------------------'   E1 -------'
F1, F2 after E3;  G1, G2 after D2 (rows exist) and E2 (speech rows exist)
H1 --> H2 --> H3 (consumed with thresholds, brief 158) --> H4 (his session, the daily reading) --> H5 per question
Pi step: independent, chained on the stand-down and task 118
```

## What Ryan ruled, and what is not held

RYAN-DECISIONS 26, answered 2026-09-30: warm; night as energy (A6); strangers
may start conversations; all activities, music on RRRobot's rule (F3); no cap;
gaze by focus (C1); the refusal words unchanged; a knock is mute only; the
activity enum allowed (B2). Nothing in the plan now waits on him. Nothing
operational is held for his word: restarts, the prompt landing and the Pi
deploy are taken by the worker at the step line under the gates above.
