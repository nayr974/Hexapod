# Results 131: B1, the social scene and its feed

**Box:** gx10-2 (built and gated here; gx10-1 lands it).
**Brief:** `docs/tasks/131-social-scene.md`. **Plan:** B1,
`docs/architecture/social-autonomy-plan.md`; design 3.2.
**Written:** 2026-10-02, this box's `date -u`.
**Raw:** `bench/131/`.

Nothing in this task makes the robot speak or move, and nothing here is live:
the knob is off in code, no unit on either box has been restarted for it, and
`BRAIN_SOCIAL_SCENE` appears in `deploy/brain.env.example` commented out. The
landing, the restart and the measurements are gx10-1's (brief, Landing).

## 1. What is in the tree

| File | What |
| --- | --- |
| `brain/src/brain/social/rows.py` | the constants and key sets, shared by writer and reader |
| `brain/src/brain/social/scene.py` | the feed, the clauses, the row builders, the task |
| `brain/src/brain/app.py` | `Config.social_scene`, the build in `start()`, the attach in `_lifespan`, the step in `_teardown` |
| `deploy/brain.env.example` | the commented knob |
| `tests/rules/test_social_scene_feed.py` | 9 tests: the hook |
| `tests/rules/test_social_scene_clauses.py` | 18 tests: every clause, both sides of every boundary |
| `tests/rules/test_social_scene_rows.py` | 14 tests: the row shapes, round-tripped against the writers |
| `tests/rules/test_social_scene_task.py` | 18 tests: compute, write-on-change, the drain, the openings, the restart |
| `tests/rules/test_social_scene_wiring.py` | 23 tests: the flag and its polarity, the teardown (driven), the build and attach (source) |

82 tests, all green; the whole-tree figures are in section 6.

## 2. Four corrections to the brief's feed line, verified in the code

The brief says `Store.register_view_hook("room_now", enqueue)`. Each of these
was read at the cited line before the feed was written, and the module header
carries them where the next reader will be.

1. The signature is `register_view_hook(name, hook, *, tables=None)`
   (`store.py:388`): the first argument is the hook's NAME. Registered as the
   brief writes it, the hook would be named `room_now` with `tables=None`,
   which is EVERY write in the process -- every ledger append included.
   The registration is `tables=("state",)`.
2. There is no `room_now` table. It is `state` with key `room_now`
   (`row_keys.ROOM_STATE_KEY`), so the key is compared inside the hook, and the
   fires that do not match are COUNTED (`skipped`) rather than dropped in
   silence, so a census of `notified` against `skipped` says whether the table
   filter is doing its job.
3. The hook is called `hook(table, key)` (`store.py:410-417`) and never
   receives the row, so it cannot "put the row on the queue". It enqueues a
   notification and the task reads `state.room_now` when it drains -- the
   better shape anyway, since reading in the hook is computing in the hook.
4. **The hook can fire off the event loop.** Perception's socket writes
   dispatch into the same `Store` from inside the asyncio client handler
   (`server.py:363`), which is on the loop, but `tools/memory.py:407` writes
   `state` through `asyncio.to_thread`, so a hook filtered to `state` fires in
   a worker thread the first time the robot remembers a fact while the scene
   runs. `asyncio.Queue.put_nowait` is not threadsafe, so the loop is captured
   at attach and the enqueue goes through `loop.call_soon_threadsafe`.

And the property under all four: `_fire_view_hooks` runs inside `Store.set`
before it returns, so for perception's writes the hook runs on the loop between
the commit and the socket reply. The hook does three things -- compare the key,
schedule, return -- and the queue is unbounded, because a bounded queue would
turn a slow consumer into a dropped notification inside a write path whose
exceptions are logged and swallowed, which is the quietest failure available.

## 3. The threadsafe test took three attempts, and the first two passed on the bug

This is the finding of the task, because two of the three versions were green
against a deliberately broken feed.

* **Version 1** polled `queue.qsize()` from the loop after a worker thread
  called the hook. A bare `put_nowait` from a thread APPENDS under the GIL, so
  the item is there and `qsize()` sees it; what a plain `put_nowait` loses is
  the WAKEUP of a consumer already parked in `get()`. The bug is a missed
  wakeup, not a lost item, and a test that reads the queue instead of waiting
  on it cannot see the difference.
* **Version 2** called the hook through `asyncio.to_thread`, which is the
  production shape (the memory tool's own write). It passed on the mutant too:
  `to_thread` leaves the loop awaiting an executor future, so the loop wakes
  when the thread ENDS and the parked `get()` is retried anyway. In one line,
  because it is the sentence this result exists to carry:
  **the masking depends on the loop having other work pending, a property of the caller.**
  So the production call site hides the defect, and a test written in the
  production shape cannot be the one that catches it.
* **Version 3**, which does catch it: a plain `threading.Thread` and an
  otherwise idle loop, so the only thing that can wake the consumer is the
  enqueue itself. 201 ms against the correct feed, never inside 3 s against the
  mutant.

Both shapes are kept in the file, the second labelled as the production shape
that MASKS the bug, so the next reader does not "simplify" the third into the
second. My own first explanation of why version 2 passed was also wrong (I said
the item was lost); the mechanism above is what the runs show.

## 4. The restart, and why the reload drops one thing on purpose

A restart is a publish, and this task is restarted by one. A fresh process with
an empty memory reads a person who has been attentive for minutes as a NEW
episode, so it writes an opening the room did not cause -- one per restart,
under a unit with `Restart=on-failure`.

So `SceneTask._load()` takes up, from `state.social.scene`:

* `_last_row`, so a restart over a room nobody moved in writes nothing;
* each person's attentive episode, with the gap between the row and now taken
  from the row's own WALL stamp. `_clock` is monotonic and a monotonic reading
  from a dead process means nothing here, so without the wall term the
  episode's age freezes at whatever it was when the row was last written.

and deliberately does NOT take up the arming stamp (`_not_attentive_since`), so
an episode already running cannot fire its opening again in the new process.
The cost is a real opening lost when the restart lands inside the 5 s hold: a
lost opening is silence, and a duplicate is the robot opening its mouth twice
for one look.

A row it cannot read (anything but the full `SCENE_KEYS` set) leaves the task
exactly as a cold start, because the reload is a convenience and never a
dependency -- the refusal is the whole key set rather than a subset, the
`.get("muted")` lesson from 112 B.5.

Each of these four was written as a test that FAILED FIRST. The age test's
failure is the useful one: it read 40.0 s where 45.0 was due, which is the
frozen-clock defect exactly.

## 5. The teardown, and a hook with no inverse

`Store` has `register_view_hook` and no unregister, so the registration
outlives the task it feeds. A teardown that cancelled the drainer first would
leave every later `state` write pushing onto an unbounded queue nobody reads,
for the whole of "Waiting for application shutdown" -- which is where the
brain's store closes.

So `_teardown` gains a `social_scene` step, before `stop`, that DETACHES the
feed and then cancels the drainer; fires after the detach are counted
(`after_detach`) rather than dropped, so a teardown that detaches too early is
visible in `describe()`. That step is driven by a test, not read from the
source: `Brain.__init__` only assigns attributes, so `_bare_brain(Config())`
runs the real `shutdown()` and the real `_teardown` over a real feed, a real
`SceneTask.run()` task and a real store, and the test asserts the ORDER (the
drainer is not done when the detach runs) and then that a `state.room_now`
write afterwards is counted and not queued.

The build in `start()` and the attach in `_lifespan` are asserted on the
source and NAMED AS THE WEAKER CHECK, for `tests/test_prefix_warm.py:841`'s
reason: `start()` opens the store, builds the gateway and spends `/tokenize`
POSTs on the live engine. What those assertions hold is the one property
neither file shows alone -- the hook is registered where the loop that drains
it exists, and `register` does not appear in `start()`, because a hook armed
before the loop is bound counts and drops every write in between.

## 5a. The knob's polarity, changed to match a rule that landed mid-build

`BRAIN_SOCIAL_SCENE` was first read with `app._flag`, like every other
`BRAIN_*` flag. While this task's gates were running, gx10-1 pushed the rule
that `_flag` is a DENYLIST -- a typo turns its knob ON -- and that **a new knob
uses the allowlist form** (CLAUDE.md, 2026-10-02, after one box carried three
knobs with two polarities and opposite failure modes). The knob is new and not
yet landed anywhere, so it was changed rather than grandfathered:

* `app._on(value)`, an allowlist of `1`, `true`, `yes`, `on`, beside `_flag`
  and not replacing it -- every existing knob's live behaviour is the
  denylist's, and merging them would turn knobs on and off on both boxes.
* No `default` parameter: unset is off, which is what a new feature is.
* `tests/rules/test_social_scene_wiring.py` drives both parsers on the SAME
  typo in one test, because a reader of either alone cannot see the contrast:
  `_flag("flase")` is True and `_on("flase")` is False.
* `deploy/brain.env.example` says so beside the line, and warns that the flags
  above it fail the other way.

The gates were stopped (by the unit, `systemctl --user stop gates131`) and
re-run from the start on the changed tree, because a receipt taken over an edit
is a claim about no tree at all.

## 6. The gates

All four on a still tree, run as one transient `--user` unit
(`systemd-run --user --unit=gates131b --collect`, started 06:24:15Z, finished
07:09:07Z, this box's `date -u`), so the chain lives in its own cgroup rather
than the shell's -- the harness has killed work in the terminal's scope on both
boxes. The exit codes come from the unit's journal and the per-gate logs are
kept whole, not tailed.

| Gate | Started | Exit | What it read |
| --- | --- | --- | --- |
| `make lint` | 06:24:15Z | 0 | `ruff check .` clean; shadow-lint **509 files clean** from `git ls-files` |
| `make test` | 06:24:17Z | 0 | **7106 passed, 23 skipped, 2 deselected, 1 xfailed** in 379.96 s; then the replay gate alone: **3 skipped, 7129 deselected** |
| `make test-orders` | 06:30:40Z | 0 | three orders, seeds 1883990964 / 2147070103 / 824513428, each **7106 passed** and **7131 collected in 248 files**; replay gate after: 3 skipped |
| `make test-clock` | 06:49:53Z | 0 | +30, +180 and +400 days, each **"the 5 known artefacts and nothing else"** |

**The counts reconcile.** The last whole-tree run before this task's second half
read 7065 passed, with the feed, clause and row files already in it;
`test_social_scene_task.py` adds 18 and `test_social_scene_wiring.py` 23, and
7065 + 41 = 7106. This task's own total is **82**: 9 feed + 18 clauses +
14 rows + 18 task + 23 wiring, each read from that file's own
`--collect-only`.

**The verdict is read per gate and not with one rule.** For `lint`, `test` and
`test-orders` it is the exit code with 0 anchored `FAILED `/`ERROR ` lines
counted over the WHOLE log. For `test-clock` the anchored count is 3 and that is
the EXPECTED state, not a failure: the Makefile tails one artefact line per
offset, and the gate's own instrument is
`tools/pytest_clock_shift.py --check`, which passes only when the failures are
exactly the five artefacts and FAILS if an artefact stops failing. Reading
`^FAILED ` on a clock log would have read 3 here and 0 on exactly the run that
needs attention (CLAUDE.md, gx10-2's own earlier finding).

**The lint population had to be staged first.** `tools/shadow_lint.py` reads
`git ls-files`, so an untracked file is never linted: the first run of this
chain read **503 files** with every new file of this task untracked, and 509
once they were staged -- the six new `.py` files under `brain/` and `tests/`
(`bench/131/mutate_131b.py` is outside its population). A lint gate on new work
is taken with the work in the index, or its population is the tree without it.

**The gates that SKIPPED on this box, and why.** The three golden replay cases
(`-m replay`) skip here: their recordings live only in gx10-1's
`~/bench-archive/31` (the 5 MB rule keeps them out of `bench/`). Nothing in this
task touches `perception/`, so the skip costs nothing, but it is named because
22 skipped against 24 is not a difference anybody reads -- and because a
perception change is not landed until the box holding the recordings has run
them.

**Two reruns, both deliberate.** The first chain was stopped (`systemctl --user
stop gates131`) because I had written a comment in `app.py` claiming `health()`
reads the scene, which it does not. The second was stopped because gx10-1
pushed the allowlist rule while it ran (section 5a). Each time the tree changed,
so the receipt was retaken from the start: a receipt taken over an edit is a
claim about no tree at all.

## 6a. B1.1: the scene reads the gist's fold (2026-10-02, after task 132)

Ruled by planning at 08:50Z once task 132 put `activity` and `interruptible` on
the gist's fold and the brain carried the constants without reading them. The two
slots that B1 published as `unknown` are now filled from the CONFIRMED fold.

**The scene passes the value through and does not type it.** `scene_row` takes
both as `Any`, defaulting to `unknown`. Brief 132's open question may turn
`interruptible` from a float into a three-level word, and if it does, this row
carries the word and nothing here changes -- the scene is not the place that
decides what either value means. That is also why **the frames do not gate
B1.1**: what they gate is 132's second prompt patch and the key's name, both of
which are perception's. The row-keys test asserts the enum's VOCABULARY
(perception's `ACTIVITIES` plus `unknown`), never a Python type, so a change this
row is designed to absorb cannot turn it red.

**`unknown` covers four silences and one null, deliberately as one word:** no
fold at all (perception withheld it, or the stage is not attached), a fold with
no such key (every row in the store today, since the prompt is held), a fold
whose `ts` cannot be read, a fold older than `GIST_MAX_AGE_S`, and an explicit
null. A consumer's decision is the same for all five -- do not act on the
activity -- and the five are told apart on `state.room_now` beside the scene, not
restated here.

**The age is re-derived from the fold's own `ts` against this clock**, at
`blocks.GIST_MAX_AGE_S` (180 s), which is the same bound and the same
fail-closed direction the Scene line uses. Not from the fold's `age_s`, which is
perception's age at PUBLISH: the row it sits on can be minutes older by the time
this reads it. The two readers must not be able to disagree about whether the
gist is current -- one rendering a sentence to the model while the other
publishes an activity from the same row is the worst available split.

**The activity-change opening** (`social.opening`, kind `activity_change`, the
fifth and last of the closed vocabulary) is design 3.2's "a finished activity".
It fires on a confirmed change of the enum and refuses three things: `unknown` on
either side, the first reading of a session, and a change to the same word. **No
hold is added here** -- `gist.ActivityConfirm` already required two consecutive
gists to agree, so the change is 60 to 120 s old by construction and design 3.2
states that lag is fine for a state; a second hold would delay the opening past
the activity that caused it. The row carries `window_s =
ACTIVITY_CADENCE_S` (60 s) so a reader knows how stale the evidence behind it can
be, and `who` is **null**: the enum is a property of the room as the gist sees
it, and attributing it to a roster key would invent a join perception never made.

**The restart takes the activity up too**, for the attentive episode's reason in
the field task 132 added: a fresh process reading `unknown` -> `desk` would write
an opening the room did not cause, once per restart under `Restart=on-failure`.

21 tests in `tests/rules/test_social_scene_activity.py`, **every fold fixture
built by driving perception's own `GistStage._do` and `fold()`** with a scripted
Tier B reply, so the keys, the two-gist confirm and the withheld states are the
ones production produces. A hand-written fold would have shared this reader's
spelling across a package boundary, which is task 112's eleven invented keys with
one more module between them.

### Two faults of mine the work found

**A fixture whose two stamps were a year apart.** The staleness test went green
against a stale fold on its first run: the fixture's wall clock was an epoch
float and the frame's `ts` was a 2026 literal, so `now - seen` was NEGATIVE and
every fold read fresh at any offset. It did not fail on the calendar -- it
stopped measuring. Every stamp in the file now derives from one `BASE_WALL`.

**Two guards for one property, which made the property unmeasurable.** The fold
read was `.get(key, UNKNOWN)` AND a `None` coalesce. `.get(key)` already returns
`None` for an absent key, so the coalesce alone covers both "no such key" and an
explicit null -- and with both in place the audit scored the default's removal as
a **HOLE**, because the other guard was quietly doing its work. The redundant
guard is removed rather than documented: redundant guards do not make a property
safer, they make it unmeasurable. (The same shape appeared in task 132's `^`
plus `re.match` pair, where the two are genuinely defence in depth and the audit
names the equivalence instead. The difference is whether removing one changes
anything a test can see.)

### B1.1's gates

All four on a still tree as one transient `--user` unit (`gatesb11`, 09:12:24Z to
09:57:29Z):

| Gate | Exit | What it read |
| --- | --- | --- |
| `make lint` | 0 | `ruff` clean; shadow-lint **511 files** from `git ls-files` |
| `make test` | 0 | **7183 passed**, 23 skipped, 2 deselected, 1 xfailed; 0 anchored `FAILED `/`ERROR `; replay gate alone 3 skipped |
| `make test-orders` | 0 | seeds 1345380092 / 966963708 / 1475800966, each **7208 collected in 250 files** |
| `make test-clock` | 0 | +30, +180, +400 days, each **"the 5 known artefacts and nothing else"** |

7183 = 7162 + 21, this section's own tests; 7208 collected in 250 files against
132's 7187 in 249, which is the same 21 plus one file. The clock log's anchored
`FAILED ` count is 3, one line tailed per offset, which is its expected state --
and that gate is still blind to the golden replays here, as section 6 says.

**The 133 harness scripts were staged before the lint gate** although they belong
to a different task, because `shadow_lint` reads `git ls-files` and an untracked
file is never linted. They turned out to be outside its population anyway
(`bench/` is excluded; the count moved 510 -> 511 for the one file under
`tests/`), but `ruff check .` walks the directory and did cover them.

### B1.1's mutation audit

`bench/131/mutate_131b1.py`, output `bench/131/mutants-131b1.txt`: **10 mutants,
0 holes, 0 broken**, every baseline green, after the first run's 11 mutants read
1 hole that was the redundancy above.

## 7. Untested rules, named as untested

* **Nothing has run this against a live `room_now`.** Every input here is
  built by calling perception's own room writer, which is the fixture rule, but
  the writer in a test is this box's and the roster in the robot's store is
  gx10-1's. The first box to see a real scene row is gx10-1.
* **The ambient-gate opening is written but never exercised against a real
  gate row.** `AmbientGateWindow` is driven on both sides of its boundary by
  the clause tests; what no test here does is read a `"kind": "gate"` row that
  `brain/turn/gates.py` actually wrote, because the gate population lives on
  the box with the robot.
* **NOTHING HAS READ A REAL GIST FOLD WITH THE TWO KEYS ON IT.** The prompt that
  makes perception write them is held under `bench/132/`, so every fold in the
  live store is the key-less shape and the scene publishes `unknown` on both
  boxes today. B1.1's path from a filled fold to a published activity has been
  driven only by perception's writer in a test; the first real one will be on
  gx10-1 after it applies the prompt and arms the knob.
* **The activity-change opening has never fired outside a test**, and when it
  does its rate is bounded by the gist's own cadence (one change per 60 s at the
  very most), which is the number to read against the openings-per-hour measure
  rather than the attentive opening's.
* **The arrival and pause-after-speech openings are not in this push.** The
  brief lists four kinds; `OPENING_KINDS` carries all four as the closed
  vocabulary and only `attentive` has a detector. The other three are named in
  the module and will go red in no test until they are built, which is this
  sentence's job.
* **The golden replays skip on this box** (section 7's receipt names them):
  their recordings live only in gx10-1's `~/bench-archive/31`. Nothing in this
  task touches perception, so the skip costs nothing here -- recorded because a
  receipt that does not name its skips is a receipt a reader cannot reconcile.

## 8. The mutation audit

`bench/131/mutate_131b.py`, output in `bench/131/mutants-131b.txt`. The shape
is `bench/112/gx10-2/c6_mutate.py`'s: the baseline runs first and a RED baseline
stops the run, every write drops the module's `.pyc` and pushes the source mtime
forward (CPython validates bytecode on mtime-in-whole-seconds and size, and most
of these mutants keep the length), and both files are diffed against a snapshot
taken at the harness's own start.

12 mutants, 0 holes, 0 broken, every baseline green:

| # | The guard broken | Caught by |
| --- | --- | --- |
| 1 | the reload accepts any dict | `test_an_unreadable_scene_row_leaves_a_task_that_still_works` |
| 2 | the reload ignores how stale the row is | `test_the_reloaded_episode_keeps_its_AGE_rather_than_restarting_it` |
| 3 | the reload drops the attentive episodes | `test_a_RESTART_mid_episode_reloads_the_scene_and_fires_no_second_opening` |
| 4 | the reload drops the last row | `test_a_RESTART_over_an_unchanged_room_writes_no_second_scene` |
| 5 | a held look is never disarmed | `test_a_held_look_after_an_absence_writes_ONE_opening_not_one_per_tick` |
| 6 | the scene is written whether or not it changed | `test_the_scene_is_written_on_CHANGE_and_not_on_every_room_write` |
| 7 | the comparison is exact, so drift is a change | `test_a_sub_second_drift_in_since_is_not_a_change` |
| 8 | the drainer does not coalesce | `test_the_loop_coalesces_a_backlog_into_one_computation` |
| 9 | detach does not detach | `test_the_teardown_DETACHES_the_feed_before_it_cancels_the_drainer` |
| 10 | the attentive hold is shorter than the dwell it refuses | `test_a_brief_look_writes_no_opening` |
| 11 | an unseen room renders an empty scene | `test_an_unseen_room_computes_NOTHING_and_an_empty_room_computes_a_SCENE` |
| 12 | the ended clause drops its quiet threshold | `test_the_sequence_the_brief_names_run_ends_then_audio_tail_then_quiet` |

Mutant 7's first form named an anchor that did not exist in the file and the
harness printed `BROKEN`, which is the output that distinguishes a missing
anchor from a hole -- the reason the harness counts them separately.

**The audit's artefact predates the final tree by two edits**, and neither
touches a file it mutates: the `health()` comment and the allowlist knob are in
`app.py`, while the harness mutates `brain/src/brain/social/scene.py` and
`rows.py` only. The audit is not re-run for an edit outside its own two files;
what covers those two is `make test` on the final tree, and the knob's polarity
has its own test driving both parsers on the same typo.

## 9. One defect of my own, found by the tests

The first version of `SceneTask`'s loop half was appended to the module at the
wrong indentation and landed INSIDE `_age_s`'s body, after its `return`:
`_emit`, `openings_for`, `run` and `tick` were nested functions that were never
called. `ruff` was clean on it and `from brain.social.scene import SceneTask`
imported fine; what found it was the first test to call `t.tick()`, with
`AttributeError: 'SceneTask' object has no attribute 'tick'`. A lint pass and
an import are not a check that a method is reachable.
