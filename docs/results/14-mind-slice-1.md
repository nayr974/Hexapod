# Task 14: mind slice 1, the affect engines and the inner voice

Results for `docs/tasks/14-mind-slice-1-affect-and-inner-voice.md`. Raw output,
scripts and logs under `bench/14/`.

**The state this task leaves the robot in**, as of 2026-09-07 **01:47Z**, the end
of Part F. Repo `27105b9` (the brief for Part F named `6ab9d7a`; the task 15
session committed twice while Part F was reading, neither commit touching
`brain/` or `mind/`). Those two hashes read `c0f1c6f` and `ec45a10` while the
pass ran: the branch was **rebased twice** afterwards to interleave the planning
session's task 15-17 briefs, so every hash in this file has been rewritten to
its reachable equivalent. The rebase touched only `CLAUDE.md`,
`DESIGN-SUMMARY.md`, `docs/HANDOFF-PLANNING-SESSION.md` and three
`docs/tasks/` briefs; `brain/`, `mind/`, `tests/` and `bench/14/` are
byte-identical across it. `brain.service` **MainPID 1481302, started 00:36:18Z,
`NRestarts=0`, `/health` ok** — one restart, made by Part F behind
`uv run python -c "import brain.app"`, and the only unit any of task 14 restarted.
Knobs: **`BRAIN_MIND_LOOP=1`, `BRAIN_MIND_YIELD=1`** (Part D's winning state),
**`BRAIN_HISTORY=1`, `BRAIN_HISTORY_LAYOUT=per_turn`, `BRAIN_HISTORY_MAX_BLOCKS=8`**
(Part E.2's), in a `600 ryan` env file of 106 lines that Part F did not write to.
Store **schema 7** (migration 0007, `ledger.source` at fifteen values). The
history region is the **per-turn layout with a ceiling of eight blocks and a
persisted, self-sizing summary** that has now completed on every attempt since
D.10 (`summary_failures: 0`, `dropped: 0`) and is adopted across a restart. The
console serves at **`http://10.0.0.44:18792/console/`** (200), the robot reaches
the brain over Wi-Fi from `10.0.0.43`, and the four engine units — `tier-a-vllm`,
`tier-b-vllm`, `tts-qwen3-vc`, `stt-nemo-speech` — are on their pre-task starts
and were never touched. `make test` **2,019 passed, 1 xfailed** and `make lint`
**All checks passed** at the end of D.10; Part F changed no code and ran neither.
No presence fixture is left behind: `state.room_now` is `{}` and the loop reads
`absent`.

## Part A

### What, and where

`mind/` is the plan's section 4 package: one module per engine, each with
`tick(store, now)` and, where the rules give it one, `nightly(store, digest)`
as a stub that raises `mind.common.NotYet("… is task 15: …")`.

| file | lines | rules | what |
|---|---|---|---|
| `mind/src/mind/common.py` | 289 | 104, 106, 111 | the one `clamp`, `ramp`, `decay`, `slug`, `quiet_hours`, the `StoreLike` Protocol, the `state`/`ledger` shims, `NotYet` |
| `mind/src/mind/mood.py` | 1279 | 1-71 | core affect, the eleven episodes, boredom and frustration, the standing appraisals, the stance vector, the label grid |
| `mind/src/mind/soma.py` | 630 | 72-96 | the transition machine: hysteresis, anesthesia reset, refractory with owed re-arm, quiet-hours parking, drain, admit, the beat templates |
| `mind/src/mind/vitals.py` | 343 | 72-79, 85 | the five readers, re-derived for the GX10 |
| `mind/src/mind/drives.py` | 295 | 97-106 | social, restless, competence, `chronic`, and the lane-election constants Part C needs |
| `mind/src/mind/taste.py` | 632 | 107-125 | one store, four live sources, the confidence-gated resolve, concepts, the verdict miner |
| `mind/src/mind/route.py` | 833 | 126-148 | the pressure formula, five dampers, three gains, four hard gates, the intent ledgers |
| `mind/src/mind/rhythm.py` | 586 | 149-164 | the coarse baseline, the comparator, the occurrence ledger, and the null defined explicitly |
| `mind/src/mind/__init__.py` | 36 | | the engine list and the state/ledger map |

4,923 lines of library, 2,967 lines of tests in the six engine files
`tests/rules/test_mind_{mood,soma,drives,taste,route,rhythm}.py`. (That glob
also matches Part C's `test_mind_loop*.py` now, another 1,447 lines; the 459
count in "Tests and lint" is the six plus the store contract.)

`mind` has **no dependencies** (`mind/pyproject.toml`) and never imports
`brain`: the store arrives as `common.StoreLike`, the store contract's four
methods as a `Protocol`. `now` is **epoch seconds, a float**, because that is
what the rules' state shapes carry (`mood.json.ts`, `taste.json.targets[].last`,
`inner_voice.json.last_act_at`); the wall-clock rules take a `tz` defaulting to
the brain's `America/Vancouver` (`brain/context/blocks.py:47`, repeated as a
string rather than imported). Nothing is wired into `brain/src/brain/app.py`:
that is Part B and Part C.

Everything the engines read that does not exist yet — perception's room row,
the scrobbler, the briefing's weather line, `people.json`, `goals.json`,
`curiosities.json` — **fails open**. An absent source produces `None` or an
empty tuple, never a fault, which is why the readers can ship before Phase 4.

### The mapping table: old JSON file → state key / ledger source

| RRRobot file | store row or source | writer | notes |
|---|---|---|---|
| `state/mood.json` | `state` key `mind.mood` | `mind.mood` | the payload is the file's keys verbatim (rules' "State shapes") |
| `state/mood_history.jsonl` | `ledger` source `mood`, `event: "mood_history"` | `mind.mood` | one row per tick; `drives.chronic` reads it back |
| `state/affect_assoc.json` | **dropped** | — | discrepancy 1; the dislike-capture `taste.note` (rule 57) is what remains |
| `state/soma.json` | `state` key `mind.soma` | `mind.soma` | version 3 (rule 96) |
| soma beats | `ledger` source `soma`, `event: "beat"` | `mind.soma` | one row per admitted transition, with `admitted` recording the `soma_enabled` knob |
| `state/robot_intent.json` | `state` key `mind.robot_intent` | the console | read by soma, never written by it |
| `state/taste.json` | `state` key `mind.taste` | `mind.taste` | includes the two precomputed self-block lines (rule 120) |
| `state/taste_verdicts.json` | `state` key `mind.taste_verdicts` | `mind.taste` | the miner's forward-only cursor |
| `state/taste_verdict_shadow.jsonl` | `ledger` source **`taste`** | `mind.taste` | new in migration 0007 |
| `state/inner_voice.json` (route keys) | `state` key `mind.route` | `mind.route` | `pressure`, `last_act_at`, `told_silent_at`, `intents`, the gains … |
| `state/iv_intents_durable.json` | `state` key `mind.route_intents_durable` | `mind.route` | cap 30, status `open` (rule 147) |
| route intent binds | `ledger` source **`intent`** | `mind.route` | new in 0007; the *spoken* intent, never soma's robot on/off intent |
| the route's per-tick decision | `ledger` source **`route`** | `mind.route` | declared by 0007, written by Part C |
| `state/rhythm_baseline.json` | `state` key `mind.rhythm_baseline` | `mind.rhythm` | coarse cells and class means only |
| `state/rhythm_now.json` | `state` key `mind.rhythm_now` | `mind.rhythm` | the comparator's row |
| `state/rhythm_deviations.jsonl` | `ledger` source **`rhythm`** | `mind.rhythm` | new in 0007; one row per (kind, cell, date) |
| `state/presence_samples.jsonl` | `ledger` source `perception` (read) | perception | absent until Phase 4; drives and soma read it |
| `state/recent_utterances.jsonl` | the `turns` table (read) | the brain | rule 101's "last exchange", rule 122's miner input |
| `state/music_log.jsonl` | `ledger` source `integration` (read) | an integration | no scrobbler exists yet, so the music nudge does not fire |
| `state/rest.json` | `state` key `rest` (read) | `brain.turn.gates` | its sole writer, per the store contract |
| `state/vision_knobs.json` | the `knobs` table (read) | the console | quiet hours, `soma_enabled`, the pressure multipliers |
| `people.json`, `goals.json`, `curiosities.json` | task 15 | | the standing appraisals take them as inputs and simply do not fire today |

`drives` writes nothing at all: rule 97's engine "owns no state", and the
levels are snapshotted into `mind.mood`'s row for display (`mood.py:1209-1211`, declared `:596-597`, echoed to the ledger row at `:1273`).

### Migration 0007

`brain/src/brain/store/migrations/0007_ledger_mind_sources.sql`, with
`brain/src/brain/store/schema.sql`'s `ledger` CHECK and its comment edited in
the same move. `ledger.source` goes from eleven values to **fifteen**:
`taste`, `rhythm`, `intent` — the three the brief names — and **`route`**, the
fourth the rules turn up (see Differences, 1).

Developed and verified in the scratchpad on a **copy** of the live store,
taken with the SQLite backup API over a read-only connection; the live file was
never opened for writing. The verifier is
`bench/14/partA/verify-migration-0007.py`, in the shape of task 12's
`verify_0005.py` and task 13's `verify-migration-0006.py`.

| | schema-6 copy (`00-…json`) | live store, re-run (`01-…json`) |
|---|---|---|
| snapshot | 6,258,688 B, taken 21:38Z | 9,203,712 B, taken 21:55Z |
| `ledger` rows before → after | 4,203 → 4,203 | 5,429 → 5,429 |
| id range | 1 … 4,203, unchanged | 1 … 5,429, unchanged |
| per-source counts | `gateway` 2,098, `model_gateway` 2,057, `integration` 29, `memory` 9, `scheduler` 8, `console` 2 — unchanged | `gateway` 2,626, `model_gateway` 2,744, `integration` 38, `memory` 11, `scheduler` 8, `console` 2 — unchanged |
| `turns` rows | 1,014, unchanged | 1,352, unchanged |
| `ledger_fts` rows | 4,203 → 4,203 | 5,429 → 5,429 |
| FTS hits, six terms picked from the snapshot's own json (`false`, `event`, `reachy`, `reason`, `sessionid`, `runid`) | 1,920 / 1,677 / 1,984 / 3,558 / 0 / 0 — identical before and after, and identical again when filtered to recall's four sources | 2,444 / 2,038 / 2,006 / 4,600 / 0 / 0 — identical |
| index, triggers | `ledger_source_ts` and the three `ledger_fts_*` triggers, unchanged | unchanged |
| `PRAGMA integrity_check` | ok | ok |
| CHECK values | **11 → 15** | 15 → 15 (idempotent re-run) |
| `taste` / `rhythm` / `intent` / `route` inserts | all four accepted, each found by the recreated FTS trigger (1 hit) | all four accepted, 1 hit each |
| a `bogus` insert | refused (`IntegrityError`) | refused |
| `executescript` | **21.8 ms** | 26.0 ms |
| the same migration on a ledger grown to 50,000+ rows | 67,248 rows, 79.2 MB file, **385.8 ms**, FTS hits identical before and after, integrity ok | 86,864 rows, 99.5 MB, 483.1 ms, identical, ok |
| on a fresh database that already has the shape | 1.2 ms, integrity ok | 1.3 ms, ok |

**Live application.** The file was copied into `brain/` at 21:40Z. The live
store applied it at its next start: `schema_migrations` now reads
`(7, 'ledger_mind_sources', '2026-09-06T21:41:00.965Z')` and
`state.schema_version` is `7`. This was **not** a restart done by this task —
another session is running a live measurement and restarting `brain.service`,
and the migration was copied in complete precisely so that an early restart
would be harmless. `brain.service` is `active/running`, MainPID 1218711,
`NRestarts=0`, started 21:52:01Z, after two restarts since the migration
landed. No engine unit was touched.

`docs/contracts/store.md` is updated: the fifteen values, a row per new source,
the next migration number (`0008`), and the note that none of the four is in
`brain/context/recall.py`'s `LEDGER_SOURCES` — they are the mind reasoning
about itself, which is `console`'s argument, not a memory.
`tests/contract/test_store.py`'s `LEDGER_SOURCES` and its v4 patch are updated
with it.

### The five vital readers, re-derived

Rule 72's set and precedence carry (sight, room-sense, mind, memory-pressure,
disk); every reader is new, per discrepancy 5 and 6.4's "Every reader is
re-derived for the GX10".

| vital | reader | floor / band | why this number |
|---|---|---|---|
| sight | `state.room_now.camera_ok` plus soma's own dark clock | `SIGHT_DARK_S` 1800 s (rule 73, carried) | the contract's `room_now` has no `camera_dark_s`, so `sight_dark_since` is stamped the first tick the camera reads dark and cleared the first tick it reads live. `eff_dark` is still bounded by the intent anchor (rule 85) |
| room-sense | `state.room_now.ts` heartbeat, newest `ledger` row with `source='perception'` as the sampling clock | 360 s / 1800 s (rules 75, 76, carried) | freshness is measured from the observation `ts`, which the store contract requires ("a re-write of an unchanged snapshot cannot make a dead camera look live") |
| mind | `systemctl --user show <unit> -p ActiveState --value`, read-only, cached 60 s | not `active` → bad "unreachable"; probe slower than `MIND_SLOW_S` 5.0 s → bad "slow"; `systemctl` unusable → unknown | 6.4: "the 'mind' vital becomes a self-probe of the brain's own engines". The four units are `tier-a-vllm`, `tier-b-vllm`, `tts-qwen3-vc`, `stt-nemo-speech` (`deploy/*.service`); `brain.service` is not among them, because a dead brain writes no soma row at all |
| memory-pressure | `/proc/meminfo`: `MemFree` **reported**, `MemAvailable` **judged**, floor 8 GB | `MEM_AVAILABLE_MIN_GB` 8.0 | `MemFree` is on the row because CUDA's free figure on GB10 follows it — established three times: `docs/results/04-stt-bakeoff.md` Finding 6, `bench/05` §6, and `docs/results/07-phase2-box-kickoff.md` Finding 2 ("With Tier A and Tier B up, `MemFree` is ~1 GiB and `MemAvailable` ~20-27 GiB, and CUDA's free figure follows `MemFree`"). That same finding is why the *threshold* is not on `MemFree`: ~1 GiB free is this box's healthy steady state and a `MemFree` floor would report a permanent fault. 8 GB is under half the lowest `MemAvailable` ever recorded here under load (17.9 GiB, `docs/results/08-brain-slice-1.md`). Live sample while writing this: `MemFree` 1.74 GB, `MemAvailable` 18.67 GB, status ok |
| disk | `os.statvfs("~/.local/share/hexapod")` — the NVMe the store lives on | `DISK_MIN_GB` 25.0 | the Mac's 10 GB floor was "one runaway-log week (baseline 132-142GB)". Here the number that matters is a model: the largest single file `deploy/models.lock` pins is Tier A's `model.safetensors` at 22,568,192,096 B (21.0 GiB), and the whole manifest is 36.93 GiB. A floor under that only fires once re-pulling a model has already become impossible. Live: 679 GB free of 916 GB (`/dev/nvme0n1p2`), status ok |

All five fail open: an unreadable source is `unknown`, never `bad`, and rule
80's hysteresis says "unknown never advances streak_good", so a blind reader
can neither claim health nor mint a complaint.

### Differences from the brief

The rules documents win; each difference is recorded here.

1. **Migration 0007 adds a fourth value, `route`.** The brief names `taste`,
   `rhythm`, `intent` and says to "check the rules for any other writer the
   engines need and name it". There is one: `mind-inner-voice.md` section 4.1's
   port note for `resolve()` is "carry the shape into the job ledger", and the
   route's per-tick decision (tier, why, pressure, the five dampers, the three
   gains, the four gates) has no honest home among the eleven — `scheduler` is
   the job's own start/end accounting and `appraiser` is "one json output per
   appraisal", and the appraiser proposes where the route disposes. It is
   declared now and written by Part C, on migration 0005's own argument: the
   rebuild costs the whole table and the cost grows with it. No other writer
   kind is needed — moments and curiosity are `memory`, rest and the need lane
   are `state` rows, proposals and utterances are `turns`, and model health is
   `model_gateway`.
2. **`mood_history.jsonl` becomes a `ledger` row, not a table.** Rule 71's
   port note says "re-derive as a store table"; the store contract's `ledger`
   is the table that "Replaces every JSONL ledger", and a sixteenth table would
   be a schema change with no reader but `drives.chronic`, which reads these
   rows through `query` today. Recorded as a deviation from the port note's
   literal wording.
3. **The "three-clock offsets" of the brief and of 6.4 have no counterpart.**
   Discrepancy 2: the baseline stack has **four** half-lives — valence 240,
   arousal 90, rebalance offset 480, day offset 1080 — over a circadian cosine,
   plus five static pulls. All four are implemented and tested; the phrase is
   not used in the code.
4. **`drives` is not quite "pure functions of the ledgers".** Discrepancy 3:
   `restless_level` reads `last_engaged_at`, which is mood state. The port
   makes the dependency visible instead of hiding it in a file read —
   `drives.levels()` takes it as an argument and `drives.tick()` reads it from
   `state.mind.mood`. Giving it a mood-independent writer is a decision for
   whoever wants the drive to survive a wedged mood tick.
5. **Memory is judged on `MemAvailable`, not on `MemFree`.** The brief says
   "memory from `/proc/meminfo` with `MemFree` per the CUDA finding". `MemFree`
   is read and put on the row for exactly that reason; the comparison is on
   `MemAvailable` because the same finding records ~1 GiB `MemFree` as this
   box's *healthy* steady state. See the vitals table for the citations.
6. **The beat templates' text is new.** Rule 93 records the *shape* — per vital,
   per kind, `_coarse` durations, a durationless spanning form — and the spec's
   constraint, "every template must be TRUE under its exact trigger as a claim
   about the SELF", but not the source's strings. The fifteen sentences in
   `soma.BEAT_TEMPLATES` are written to that constraint and are the one piece of
   *wording* in this slice that is not carried.
7. **The rhythm null is fixed, not just carried.** Discrepancy 6: the coarse
   expectation never returned `heard_per_hr`, so `exchange` was the constant
   0.25 by omission. The port folds `heard` in the coarse path and states the
   fallback (`HEARD_PER_HR_NULL = 0.5`), which produces the same 0.25 — now by
   decision, so task 15's Brier comparison is against a null that means
   something. 6.4 as corrected asks for exactly this.
8. **Rule 154's fine expectation and rule 161's rotation are not implemented.**
   Both port notes say so: rule 151 and 154 drop the fine `dow:half-hour` path,
   and rule 161's "re-derive as store retention" meets store contract rule 2,
   "`turns`, `runs`, `tool_calls` and `ledger` are never pruned by the brain".
   The constants are carried so the rules table still matches the code. One
   consequence to re-home: rhythm's nightly used to rotate **mood's** history
   file, and it no longer does.
9. **`slug` collapses a run of separators to one space** rather than emitting
   one space per character. Every consumer compares whole words (rules 57, 114,
   146), so a run of separators is one boundary. Tested.
10. **`soma_enabled` is a parameter, not a knobs read.** The knob gates
    admission only (section 2 preamble, default False); `soma.tick` takes
    `admit_beats` and records it on the `ledger` row as `admitted`, so the
    module stays free of a knobs reader and Part C decides.
11. **Object appraisal fires at most one class per tick**, matching section
    1.5's one-episode-per-tick discipline. Rule 52 describes the per-class test
    but not the fan-out; a five-object arrival minting five episodes would
    swamp the dominant-episode rule.
12. **Objects come from `entities`, not from `room_now`.** The store contract's
    `state.room_now` has no `objects` field (it carries `camera_ok`, `people`,
    `unknowns`, `names`, `gaze`); rule 49's freshness gate is applied to the
    room row and the object list is read from `entities` rows of kind `object`
    behind it.
13. **`soma.nightly` exists and refuses.** Soma has no nightly half (section 2
    gives it one cadence and no becoming integrator). The stub is there so the
    six engines have one shape, and it says so when called.
14. **`mind/vitals.py` is a second module for soma.** "One module per engine"
    is honoured for the machine; the five readers are the part that is
    platform-bound and are separated so they can be re-derived again without
    touching rules 80-92.
15. **The store contract and its conformance test were edited.** Adding a
    `ledger.source` value changes `docs/contracts/store.md` and
    `tests/contract/test_store.py`'s typed-out list; both are updated in this
    task, as task 13 did for `console`.

### Coverage: every numbered rule in `mind-affect.md`

**160 of 164 rules have a test; 4 have a recorded reason.** The table is
generated from the `[rules N, M]` markers in each test's docstring, so it
cannot drift from the suite. Test names are `<engine>::<test>`, meaning
`tests/rules/test_mind_<engine>.py::<test>`.

| rule | test, or the reason there is none |
|---|---|
| 1 | `mood::test_core_constants` |
| 2 | `mood::test_core_constants` |
| 3 | `mood::test_core_constants` |
| 4 | `mood::test_circadian` |
| 5 | `mood::test_core_constants` |
| 6 | `mood::test_core_constants` |
| 7 | `mood::test_core_constants` |
| 8 | `mood::test_core_constants` |
| 9 | `mood::test_valence_baseline_layers` |
| 10 | `mood::test_arousal_baseline_is_keyed_up` |
| 11 | `mood::test_weather` |
| 12 | `mood::test_tick_is_alone_after_an_hour_and_bored_after_seventy_five_minutes`, `mood::test_valence_baseline_layers` |
| 13 | `mood::test_decay_pulls_to_baseline_on_its_own_clock`, `mood::test_tick_writes_the_state_row_and_the_history_ledger` |
| 14 | `mood::test_why_clearing` |
| 15 | `mood::test_core_constants`, `mood::test_nudge_clamps_rings_and_stamps_the_day` |
| 16 | `mood::test_soft_add` |
| 17 | `mood::test_nudge_clamps_rings_and_stamps_the_day` |
| 18 | `mood::test_day_felt_pruned_to_fourteen`, `mood::test_nudge_clamps_rings_and_stamps_the_day`, `mood::test_reflective_source_firewall` |
| 19 | `mood::test_reflective_source_firewall` |
| 20 | `mood::test_day_dv_never_uses_today_for_a_past_day` |
| 21 | `mood::test_core_constants`, `mood::test_rebalance_and_day_offset_clamps` |
| 22 | *(no test)* the rebalance **prompt** contract (inputs, the bare-JSON shape, <=12 words). The clamp half is rule 21 and is tested; the prompt is a model call that carries a tier and a priority (6.4, re-derive) and lands in `prompts/` with task 14 Part C. `mood.apply_rebalance` is the seam it will write through. |
| 23 | `mood::test_core_constants`, `mood::test_nightly_is_task_15`, `mood::test_rebalance_and_day_offset_clamps` |
| 24 | `mood::test_fresh_state` |
| 25 | *(no test)* model-health alerting (3 failures, 14 days, 20 stamps). Port note: "re-derive: the rewrite's model calls carry tier and priority instead". The constants are carried in `mood.MODEL_ALERT_*` for whoever re-derives it; nothing in this slice makes a model call, so there is nothing to alert on. |
| 26 | `mood::test_arrival_presets` |
| 27 | `mood::test_arrival_presets` |
| 28 | `mood::test_departure_nudge_and_presence_prev` |
| 29 | `mood::test_departure_nudge_and_presence_prev` |
| 30 | `mood::test_emotion_tags_are_the_closed_set` |
| 31 | `mood::test_episode_build_saturates` |
| 32 | `mood::test_episode_half_lives` |
| 33 | `mood::test_core_constants`, `mood::test_episode_decay_and_floor` |
| 34 | `mood::test_core_constants`, `mood::test_dominant_and_suggested_emotion` |
| 35 | `mood::test_dominant_and_suggested_emotion`, `mood::test_tick_writes_the_state_row_and_the_history_ledger` |
| 36 | `mood::test_boredom_ramps`, `mood::test_tick_is_alone_after_an_hour_and_bored_after_seventy_five_minutes` |
| 37 | `mood::test_arousal_baseline_is_keyed_up`, `mood::test_valence_baseline_layers` |
| 38 | `mood::test_frustration_episode` |
| 39 | `mood::test_engaged_recently_ignores_the_absence_of_engagement`, `mood::test_tick_is_alone_after_an_hour_and_bored_after_seventy_five_minutes` |
| 40 | `mood::test_engaged_recently_ignores_the_absence_of_engagement` |
| 41 | `mood::test_mark_engaged_has_no_other_effect` |
| 42 | `mood::test_appraisal_order_first_match_wins` |
| 43 | `mood::test_appraisal_order_first_match_wins` |
| 44 | `mood::test_appraisal_order_first_match_wins` |
| 45 | `mood::test_appraisal_order_first_match_wins` |
| 46 | `mood::test_appraisal_order_first_match_wins` |
| 47 | `mood::test_appraisal_order_first_match_wins` |
| 48 | `mood::test_appraisal_order_first_match_wins` |
| 49 | `mood::test_object_appraisal_seeds_then_cools_down` |
| 50 | `mood::test_music_track_change_nudge` |
| 51 | `mood::test_music_track_change_nudge` |
| 52 | `mood::test_object_appraisal_negative_is_confused`, `mood::test_object_appraisal_seeds_then_cools_down` |
| 53 | `mood::test_music_track_change_nudge` |
| 54 | `mood::test_association_ledger_is_gone` |
| 55 | `mood::test_association_ledger_is_gone` |
| 56 | `mood::test_association_ledger_is_gone` |
| 57 | `mood::test_dislike_capture` |
| 58 | `mood::test_stance_readiness_is_boredom_free`, `mood::test_stance_vector_and_documented_error` |
| 59 | `mood::test_stance_vector_and_documented_error` |
| 60 | `mood::test_stance_vector_and_documented_error` |
| 61 | `mood::test_stance_blend_is_partial_below_full_intensity`, `mood::test_stance_targets` |
| 62 | `mood::test_stance_targets` |
| 63 | `mood::test_stance_vector_and_documented_error` |
| 64 | `mood::test_stance_line_is_imperative` |
| 65 | `mood::test_stance_staleness_constant` |
| 66 | `mood::test_label_grid` |
| 67 | `mood::test_label_grid` |
| 68 | `mood::test_label_grid`, `mood::test_restless_needs_all_three_conditions` |
| 69 | `mood::test_label_grid` |
| 70 | `mood::test_mood_line` |
| 71 | `drives::test_chronic_reads_the_mood_history_ledger`, `mood::test_tick_writes_the_state_row_and_the_history_ledger` |
| 72 | `soma::test_body_lines_are_gated_on_freshness`, `soma::test_vitals_set_and_order` |
| 73 | `soma::test_constants` |
| 74 | `soma::test_constants` |
| 75 | `soma::test_constants`, `soma::test_read_inputs_fails_open_on_an_empty_store`, `soma::test_room_sense` |
| 76 | `soma::test_constants`, `soma::test_room_sense` |
| 77 | `soma::test_constants`, `soma::test_mind_probe_is_a_read_only_self_probe` |
| 78 | `soma::test_memory_reader_reports_memfree_and_judges_memavailable` |
| 79 | `soma::test_disk_reader_floor_is_a_model` |
| 80 | `soma::test_constants`, `soma::test_hysteresis_three_in_two_out`, `soma::test_off_clears_everything`, `soma::test_sight_degrades_immediately`, `soma::test_unknown_never_advances_streak_good` |
| 81 | `soma::test_anesthesia_resets_but_keeps_the_last_beat`, `soma::test_constants` |
| 82 | `soma::test_constants`, `soma::test_refractory_owes_a_degrade_and_pays_it_once` |
| 83 | `soma::test_body_lines_are_gated_on_freshness`, `soma::test_constants` |
| 84 | `soma::test_effective_intent` |
| 85 | `soma::test_eff_dark_is_bounded_by_the_anchor`, `soma::test_read_inputs_fails_open_on_an_empty_store`, `soma::test_sight_bands`, `soma::test_sight_degrades_immediately`, `soma::test_sight_is_unknown_without_a_room_row` |
| 86 | `soma::test_degrade_then_recover_is_one_beat_each`, `soma::test_recovery_after_a_gap_is_durationless` |
| 87 | `soma::test_since_ts_advances_only_on_leaving_ok` |
| 88 | `soma::test_off_clears_everything` |
| 89 | `soma::test_quiet_hours_park_and_drain`, `soma::test_quiet_recovery_cancels_a_never_felt_degrade` |
| 90 | `soma::test_degrade_then_recover_is_one_beat_each`, `soma::test_quiet_hours_park_and_drain`, `soma::test_tick_writes_the_state_row_and_the_ledger` |
| 91 | `soma::test_drain_holds_on_unknown_and_cancels_on_mismatch`, `soma::test_quiet_hours_park_and_drain` |
| 92 | `soma::test_a_second_degrade_is_not_a_second_beat`, `soma::test_a_suppressed_degrade_gets_no_recovery`, `soma::test_degrade_then_recover_is_one_beat_each`, `soma::test_refractory_owes_a_degrade_and_pays_it_once` |
| 93 | `soma::test_coarse_durations`, `soma::test_degrade_then_recover_is_one_beat_each`, `soma::test_every_vital_has_all_three_templates` |
| 94 | `soma::test_body_lines_are_gated_on_freshness`, `soma::test_degrade_then_recover_is_one_beat_each` |
| 95 | *(no test)* the tick's outer exception guard ("never traceback-spam stderr (the 6.2GB lesson)"). Port note: "re-derive as the scheduler's crash isolation", and `brain/scheduler` already owns it (`tests/rules/test_scheduler.py`). Duplicating a try/except in every engine would be the second copy the 6.4 re-derive exists to remove. |
| 96 | `soma::test_constants`, `soma::test_tick_writes_the_state_row_and_the_ledger` |
| 97 | `drives::test_the_three_drives_and_no_rest`, `drives::test_tick_reads_the_store_and_writes_nothing` |
| 98 | `drives::test_constants` |
| 99 | `drives::test_constants`, `drives::test_social_deep_focus_is_not_neglect`, `drives::test_social_level_walks_the_samples`, `drives::test_social_present_and_free_is_full_rate`, `drives::test_social_quiet_hours_do_not_accrue` |
| 100 | `drives::test_constants`, `drives::test_last_exchange_ts_bounds_the_window`, `drives::test_presence_samples_are_perception_ledger_rows`, `drives::test_social_interval_is_capped_at_thirty_minutes`, `drives::test_social_level_walks_the_samples`, `drives::test_social_missing_deep_focus_reads_full_rate` |
| 101 | `drives::test_last_exchange_ts_bounds_the_window` |
| 102 | `drives::test_constants`, `drives::test_restless_level`, `drives::test_restless_shares_moods_constants`, `drives::test_restless_without_an_anchor_is_zero` |
| 103 | `drives::test_competence_level`, `drives::test_competence_takes_the_latest_of_several`, `drives::test_competence_with_no_ledger_is_zero_not_half`, `drives::test_constants` |
| 104 | `drives::test_ramp`, `mood::test_boredom_ramps` |
| 105 | `drives::test_chronic_caps_a_gap_at_an_hour`, `drives::test_chronic_is_time_weighted`, `drives::test_chronic_reads_the_mood_history_ledger`, `drives::test_chronic_window_and_empty`, `drives::test_constants` |
| 106 | `drives::test_quiet_hours_both_window_forms`, `drives::test_social_quiet_hours_do_not_accrue` |
| 107 | `taste::test_four_sources_not_six` |
| 108 | `taste::test_confidence_ratchets_for_earned_sources` |
| 109 | `taste::test_charge_steps_by_source`, `taste::test_constants` |
| 110 | `taste::test_charge_decays_before_it_steps`, `taste::test_constants`, `taste::test_evidence_is_the_last_eight_deduped`, `taste::test_src_keeps_the_highest_confidence_class` |
| 111 | `drives::test_slug_is_the_one_normaliser` |
| 112 | `taste::test_constants`, `taste::test_gate_asymmetry` |
| 113 | `taste::test_resolve_never_matches_a_concept`, `taste::test_resolve_takes_the_strongest_gated_match`, `taste::test_store_round_trip` |
| 114 | `taste::test_constants`, `taste::test_matches` |
| 115 | `taste::test_lookup_prefers_gated_then_magnitude` |
| 116 | `taste::test_concept_confidence_counts_nights`, `taste::test_concept_receipts_are_the_last_twelve`, `taste::test_constants`, `taste::test_resolve_never_matches_a_concept` |
| 117 | `taste::test_concept_candidates_floor_and_k`, `taste::test_constants` |
| 118 | `taste::test_concept_decay_and_prune`, `taste::test_constants`, `taste::test_nightly_is_task_15` |
| 119 | `taste::test_standing_and_theme_channels` |
| 120 | `taste::test_concept_line`, `taste::test_constants`, `taste::test_dislikes_fill_the_remaining_budget`, `taste::test_lines_are_empty_when_nothing_is_gated`, `taste::test_self_block_lines` |
| 121 | *(no test)* the one-shot `interests.json` migration into taste. It is a data migration off a machine this repo does not run on: there is no `interests.json` on the GX10 and the RRRobot corpus is Ryan's to deliver (`tests/conftest.py`, `--replay-root`). The rule's own instruction, "drop after a one-time data migration", is what the port does. |
| 122 | `taste::test_constants`, `taste::test_miner_mints_and_advances_the_cursor`, `taste::test_spoken_text` |
| 123 | `taste::test_candidates_are_constrained`, `taste::test_constants` |
| 124 | `taste::test_accept_verdict`, `taste::test_constants`, `taste::test_miner_mints_and_advances_the_cursor` |
| 125 | `taste::test_a_dry_run_never_advances_the_cursor`, `taste::test_a_failed_classify_does_not_advance_the_cursor`, `taste::test_miner_mints_and_advances_the_cursor` |
| 126 | `route::test_constants`, `route::test_pressure_decays_and_drops`, `route::test_tick_without_a_bid_only_decays`, `route::test_zero_is_a_valid_last_tick` |
| 127 | `route::test_add_pressure_caps_damps_and_bonuses`, `route::test_constants` |
| 128 | `route::test_a_bare_act_bid_fires`, `route::test_act_bid_clears_theta_on_its_own`, `route::test_constants` |
| 129 | `route::test_a_bare_act_bid_fires`, `route::test_affect_multiplies_an_existing_drive`, `route::test_no_drive_no_act`, `route::test_tick_resolves_and_saves` |
| 130 | `route::test_a_just_fired_act_is_suppressed`, `route::test_constants`, `route::test_recency_damper_fully_suppresses_a_just_fired_act`, `route::test_recency_damper_ramps_off` |
| 131 | `route::test_constants`, `route::test_quiet_damper_lifts_on_a_plain_address` |
| 132 | `route::test_constants`, `route::test_told_silent_fades`, `route::test_told_silent_is_lifted_only_by_a_strong_address` |
| 133 | `route::test_constants`, `route::test_conversing_damper_is_lane_bound_and_never_lifted` |
| 134 | `route::test_constants`, `route::test_resting_damper_scales_with_depth`, `route::test_resting_depth_reader` |
| 135 | `route::test_dampers_why` |
| 136 | `route::test_constants`, `route::test_feel_is_held_inside_the_refractory`, `route::test_hard_gates` |
| 137 | `route::test_affect_multiplies_an_existing_drive`, `route::test_constants`, `route::test_lane_of_drive`, `route::test_need_gain_above_the_floor`, `route::test_need_gain_ramps_after_an_act` |
| 138 | `route::test_affect_multiplies_an_existing_drive`, `route::test_constants`, `route::test_mood_gain_is_readiness` |
| 139 | `route::test_constants`, `route::test_taste_gain` |
| 140 | `route::test_quiet_clamp_re_attributes_the_trio` |
| 141 | `route::test_a_bare_act_bid_fires`, `route::test_a_gated_act_becomes_a_note_naming_the_gate`, `route::test_a_just_fired_act_is_suppressed`, `route::test_a_note_escalates_when_the_pressure_is_there`, `route::test_feel_is_held_inside_the_refractory`, `route::test_muted_when_the_multiplier_is_zero` |
| 142 | `route::test_apply_decision_discharges_the_drive`, `route::test_tick_resolves_and_saves` |
| 143 | `route::test_feel_affect_map`, `route::test_feel_salience_scale` |
| 144 | `route::test_cold_start_cannot_wake_on_the_first_tick` |
| 145 | `route::test_bind_is_an_intent_ledger_row`, `route::test_expired_intents_do_not_bind`, `route::test_intent_fires_once`, `route::test_intent_ledger_ttl_cap_and_key` |
| 146 | `route::test_bind_is_an_intent_ledger_row`, `route::test_intent_matching` |
| 147 | `route::test_durable_cue`, `route::test_durable_ledger_caps_at_thirty`, `route::test_nightly_is_task_15` |
| 148 | `route::test_legacy_act_refract_is_not_in_resolve` |
| 149 | `rhythm::test_constants`, `rhythm::test_day_cells_count_music_and_heard`, `rhythm::test_day_cells_exclude_dark_samples`, `rhythm::test_empty_cell_has_no_presence_probability`, `rhythm::test_transition_backfill_fills_only_empty_buckets` |
| 150 | `rhythm::test_a_day_folds_once`, `rhythm::test_constants`, `rhythm::test_first_day_folds_at_alpha_one` |
| 151 | `rhythm::test_cell_key_is_weekday_class_and_hour`, `rhythm::test_class_means_fold_in_parallel` |
| 152 | `rhythm::test_a_day_folds_once` |
| 153 | `rhythm::test_constants`, `rhythm::test_expectation_falls_back_and_gives_up`, `rhythm::test_shrink_to_the_class_mean` |
| 154 | `rhythm::test_fine_path_is_dropped` |
| 155 | `rhythm::test_compare_kinds`, `rhythm::test_compare_without_a_baseline_says_nothing`, `rhythm::test_constants`, `rhythm::test_tick_writes_rhythm_now` |
| 156 | `rhythm::test_constants`, `rhythm::test_observe_music_and_heard_windows`, `rhythm::test_observe_presence_is_tri_state`, `rhythm::test_tick_writes_rhythm_now` |
| 157 | `rhythm::test_constants`, `rhythm::test_deviation_ripens_by_kind`, `rhythm::test_tick_writes_a_ripe_deviation_to_the_ledger` |
| 158 | `rhythm::test_constants`, `rhythm::test_occurrence_dedupe`, `rhythm::test_tick_writes_a_ripe_deviation_to_the_ledger` |
| 159 | `rhythm::test_constants`, `rhythm::test_mintable_needs_two_dates_over_two_days`, `rhythm::test_nightly_is_task_15` |
| 160 | `rhythm::test_constants`, `rhythm::test_nightly_is_task_15` |
| 161 | `rhythm::test_constants`, `rhythm::test_rotation_is_store_retention_not_a_job` |
| 162 | `rhythm::test_null_folds_heard_through_the_coarse_path`, `rhythm::test_null_is_explicit_where_the_source_was_accidental`, `rhythm::test_null_probabilities` |
| 163 | `rhythm::test_observe_presence_is_tri_state` |
| 164 | `rhythm::test_constants`, `rhythm::test_consume_gate` |

### Tests and lint

| | command | result | time |
|---|---|---|---|
| Part A suite | `uv run pytest tests/rules/test_mind_*.py tests/contract/test_store.py` | **459 passed** | 1.41 s |
| mood | `uv run pytest tests/rules/test_mind_mood.py` | 116 passed | 0.14 s |
| soma | `uv run pytest tests/rules/test_mind_soma.py` | 53 passed | 0.29 s |
| drives | `uv run pytest tests/rules/test_mind_drives.py` | 48 passed | 0.18 s |
| taste | `uv run pytest tests/rules/test_mind_taste.py` | 52 passed | 0.14 s |
| route | `uv run pytest tests/rules/test_mind_route.py` | 91 passed | 0.14 s |
| rhythm | `uv run pytest tests/rules/test_mind_rhythm.py` | 48 passed | 0.14 s |
| store contract | `uv run pytest tests/contract/test_store.py` | 51 passed | 1.08 s |
| the three suites the schema change touches | `uv run pytest tests/contract/test_console_api.py tests/rules/test_tools_families.py tests/rules/test_tools_memory.py` | 136 passed | 3.17 s |
| lint | `make lint` (`uv run ruff check .`) | **All checks passed!** | 0.02 s |

Run at 2026-09-06T21:55Z, after `pgrep -a pytest` came back empty. Recorded in
`bench/14/partA/02-tests-partA.txt` and `bench/14/partA/03-lint.txt`. `make
test` (the whole tree) was **not** run: the brief for this session scopes the
run to the mind rules and the store contract while another session is
measuring on the live brain.

Note for whoever repeats the command: `-q` is already in `addopts`
(`pyproject.toml`), so the brief's `-q` makes it `-qq` and suppresses the
summary line. The counts above come from the same selection without the extra
flag; both runs are in the bench file.

### Not verified

- **The engines have never ticked on the live store.** Everything here is
  tested against a real SQLite file in `tmp_path` with the real schema, and
  nothing in this slice is wired into `brain/src/brain/app.py` — that is Part B
  and Part C. The only thing this task put in front of the running brain is
  migration 0007, which it applied cleanly at 21:41:00.965Z.
- **The music and weather readers have no source.** No scrobbler writes a
  `ledger` row and `brain/integrations/briefing.py` has no weather field, so
  `mood.read_weather` returns `None` and the music track-change nudge never
  fires today. Both classifications are tested as pure functions.
- **The standing appraisals that need `people`, `goals` and `curiosities`
  cannot fire**: those faculties are task 15. The rules are implemented and
  table-tested against hand-built inputs.
- **Sight and room-sense read a fixture's row.** Perception is Phase 4; both
  vitals read `unknown` on this box today, which is the fail-open the rules
  require and not a fault.
- **The `route` ledger source is declared and unwritten**, by design (see
  Differences, 1).


## Part B: the self block

**The brief, verbatim.** "`brain/context/self_block.py` composed once per turn
from `state` rows (mood label and stance, soma state, drives, the need lane,
integration status lines, rest), in the order and size `mind-inner-voice.md`
section 6 gives, replacing the placeholder. It is part of the volatile tail and
counts against the 500 tokens; record its size."

**The answer in one paragraph.** The composition moved out of
`brain/context/blocks.py` into `brain/context/self_block.py`, which is §6's
table turned into thirteen renderers in §6's order; `blocks.render_self` kept
only the sizing half, so nothing new was wired into the assembler and the block
is still composed once per turn from the rows `LiveBlockSource` already reads.
Five of §6's lines now have a real writer for the first time (mood, stance,
needs, body, taste/concept), read from Part A's `mind.*` rows with the task 11
`self.*` placeholder as the fallback, so a store with no mind rows in it renders
exactly what it rendered yesterday. **The whole block, every row populated with
realistic values, is 336 Tier A tokens — 67.2% of the 500-token volatile tail.
Empty it is 0.** It never ships at 336: `SELF_BUDGET_TOKENS` (130) cuts it to
**125 tokens and six lines** before the tail ever sees it, and with that block
the whole tail is 324 of 500. Uncapped it would put the tail at 535, and the
truncation order drops the **room** block first, which is the answer to the
brief's conditional.

### B.1 The lines, in §6's order

Every line is conditional; "source row" is read first-to-last and the first
non-empty one wins. Tokens are Tier A `/tokenize` counts of that line alone
(B.2), from the fixture in `bench/14/partB/fixture.py`.

| # | line | §6 | source row, in order | tokens |
|---|---|---|---|---|
| 1 | the mood line, bare | line 1 | `mind.mood.mood_line` (rule 70) → `self.mood` | 16 |
| 2 | `Stance: …` | line 2 | `mind.mood.stance.line` (rule 64) → `self.stance` | 27 |
| 3 | `Needs: <a · b>` | line 3 | `mind.need_lane.bands` → `mind.route.need_bands` → `self.needs` | 6 |
| 4 | `Body: … — worth mentioning if it feels honest to.` | line 4 | `mind.soma.vitals[*].line` (rule 94) → `self.soma` | 64 |
| 5 | `Rest: dozing.` / `heavy-lidded.` / `a little drowsy.` / groggy | line 5 | `state.rest` (`brain.turn.gates`, sole writer) | 6 |
| 6 | `Overheard nearby (not addressed to you): "…" · "…"` | line 6 | `self.overheard` | 46 |
| 7 | the taste line, bare | line 7 | `mind.taste.line` (rule 120) → `self.taste` | 25 |
| 8 | the concept line, bare | line 8 | `mind.taste.concept_line` (rule 120) → `self.concept` | 29 |
| 9 | `Lately: …` | line 9 | `self.lately` (episodic, task 15) | 16 |
| 10 | `Realign: …` | line 10 | `self.realign`, ≤ 10 days (task 15) | 12 |
| 11 | the goal line, bare | line 11 | `self.goal` (goals, task 15) | 14 |
| — | *(the question on your mind)* | line 12 | `curiosities.json` — **no source in this slice**, task 15 | — |
| 12 | `Holding an intent: <who> said they'd <what[:90]> (<when>) — gently follow up if the moment fits.` | line 13 | `mind.route_intents_durable.intents` (rule 147) → `self.intent` | 33 |
| 13 | `With you: …` | line 14 | `self.with_you` (presence, Phase 4) | 20 |
| 14+ | one line per **unreachable** integration | task 12 Part D | `state.integration.*` | 8 each |

Per-line rules carried, with their reasons:

* **line 4** is knob-gated (`soma_enabled`) and withheld unless `mind.soma` was
  written within 1,500 s — "never speak a stale `degraded` through a dead
  soma-tick", the 06-23 scar. `mind.soma` stamps `updated`, not `ts`, and the
  five vitals are walked in rule 72's order (sight, room-sense, mind,
  memory-pressure, disk). Rule 94 means a healthy body prints nothing at all.
* **line 5** is withheld unless `state.rest` is fresh ≤ 90 s, and an awake robot
  says nothing: §6 gives rest three bands and no fourth. The groggy variant
  needs `woke_from_rest_at`, which the gate keeps in memory
  (`brain/turn/gates.py:602`, set again at `:644`) but does not put on the row; it is read if present
  and its absence is simply no groggy window (B.4.5).
* **line 6** keeps entries ≤ 90 s, the last three, 60 chars each.
* **line 10** keeps a realign note ≤ 10 days old.
* **line 13** is withheld inside quiet hours (rule 106's canonical wrap-aware
  23..08) and carries the oldest `open` durable intent, `<what[:90]>`.
* **the integration lines** are appended after §6's order, never woven into it,
  so the budget drops them first; a reachable or never-probed integration says
  nothing.

The order is a priority order: `blocks.render_self` cuts whole lines from its
end. Nothing in the assembler changed — `LiveBlockSource.self_block` still
calls `render_self` with the same signature, and the read set it fetches is
still exactly `blocks.SELF_LINES`, which now names the `mind.*` rows as well.
A test asserts that every key a renderer reads is in that tuple, because a key
that is not there is a line that renders in tests and never on the robot.

### B.2 Size

`bench/14/partB/measure.py`, Tier A's read-only `/tokenize` (vLLM 0.28.0,
`unsloth/Qwen3.8-27B-NVFP4`, `bench/14/partB/00-versions.txt`). The chat
template adds a constant 4 tokens to any non-empty message; it is calibrated
two-point (`raw(A) + raw(B) − raw(A+B)`, two independent pairs agreeing) and
subtracted, so every number below is the text's own cost. `approx` is
`blocks.approx_tokens`, the offline word-budget stand-in.

```
$ uv run python bench/14/partB/measure.py          # 0.413 s, 2026-09-06T22:17Z
```

| case | lines | Tier A tokens | approx | share of the 500-token tail |
|---|---|---|---|---|
| every row populated, uncapped | 16 | **336** | 327 | **67.2%** |
| `mind.*` + `rest` rows only | 9 | 212 | 207 | 42.4% |
| the `self.*` placeholders only (today's block) | 9 | 136 | 127 | 27.2% |
| two unreachable integrations only | 3 | 22 | 20 | 4.4% |
| **no rows at all** | 0 | **0** | 0 | **0%** |
| **as it ships**, capped at `SELF_BUDGET_TOKENS` = 130 | 6 | **125** | 119 | **25.0%** |

The approximation runs under the engine's count on this text by 2.4-2.7% on
the two fully-populated cases and by 4.8-9.1% on the three sparse ones (the
constant-4 overhead is a larger share of a short block), which is close enough
that the offline tests and the robot are budgeting the same block.

**What the 130-token ceiling drops.** At full population the ceiling keeps
lines 1-5 (mood, stance, needs, body, rest) and drops the ten below them —
overheard, taste, concept, lately, realign, goal, intent, with-you and both
integration lines. That is the rules' own priority order doing its job, but it
is worth recording plainly: **a fully-populated self does not fit its ceiling,
and the body line alone (64 tokens, three degraded vitals) is half the ceiling.**
The everyday case is much cheaper — the body line exists only while a vital is
degraded and the rest line only while the robot is dozing.

**The tail.** With the shipped block, one fresh room model with three entities,
a three-sentence recall and a short user turn:

| slot | tokens |
|---|---|
| `now` | 23 |
| `room` | 93 |
| `self` | 125 |
| `recall` | 70 |
| `user` | 13 |
| **total** | **324** of 500 |

**If the block plus room and recall exceeds the tail** — which is what happens
if the Self block is handed no per-block ceiling — the same tail is 535 tokens
and `fit_tail` truncates in the assembly order, so **`room` is what goes
first**: it is cut from 93 to 57 tokens and the Self block survives whole (499
after). Recall is next, then the protected three in reverse (system context,
user, clock). Recorded because it is a real trade: without the ceiling the
robot keeps all of what it feels and loses part of what it can see, which is
the opposite of what the room block's own rule is for.

### B.3 Files, and the tests

| file | what |
|---|---|
| `brain/src/brain/context/self_block.py` | **new**: §6's thirteen renderers, the row keys, the per-line windows and caps, the quiet-hours gate |
| `brain/src/brain/context/blocks.py` | `SELF_LINES` is now the read set (the `mind.*` rows plus the `self.*` fallbacks); `render_self` keeps the budget and delegates the composition |
| `brain/src/brain/context/views.py` | `SELF.md`'s header comment: it lists whatever `SELF_LINES` names, so the mind rows appear in it with no further change |
| `tests/rules/test_self_block.py` | **new**, 20 tests: one per §6 line plus the order, the read set, the degradation and the crash isolation |
| `tests/rules/test_context.py` | the three Self-block tests updated to §6's wording; the block's budget and truncation tests unchanged |
| `bench/14/partB/` | the fixture, the measurement, the numbers, the versions, the test log |

```
$ uv run pytest tests/rules/test_self_block.py tests/rules/test_context.py \
      tests/rules/test_turn_integration.py -q
75 passed          # 20 new + 50 + 5, bench/14/partB/04-tests.txt
$ uv run pytest tests/rules/test_integrations.py -q
71 passed          # task 12 Part D's lines, unchanged by this pass
$ uv run ruff check brain/src/brain/context/ tests/rules/test_self_block.py \
      tests/rules/test_context.py
All checks passed!
```

`make lint` was **not** clean at the time of this pass, and not because of these
files: the 16 findings are in `brain/src/brain/mind_loop/` and
`brain/src/brain/context/history.py`, which belong to the passes running
alongside this one. Every file this part owns lints clean, as above.

### B.4 Differences from the brief

The rules document wins where it and the brief differ; each difference is
recorded.

1. **"Drives" reach the block only through the need lane.** The brief lists
   drives among Part B's sources, but §6 has no drive line: line 3 is
   `Needs: <a · b>` from `need_bands`, which is the lane election's output, and
   the raw levels are on `mind.mood.drives` and are not printed. Printing three
   numbers the model cannot act on would be the "database, not a room" failure
   the roster rule already names.
2. **The need lane's row is `state.mind.need_lane`, and its field is `bands`.**
   The brief says to "read its rules key from `mind-inner-voice.md`", which is
   `inner_voice.json.need_bands`; Part A's mapping table sends
   `inner_voice.json` to `state.mind.route`; and Part C, running alongside,
   gave the election a row of its own (`brain/mind_loop/residents.py:410`) whose
   band field is `bands` with values `high` / `moderate` / `low`. The composer
   reads `mind.need_lane.bands` first and `mind.route.need_bands` second, so it
   is right under either, and the line is absent until one of them exists.
3. **§6 line 12, the question on your mind, is not composed.** Its source is
   `curiosities.json` (task 15) and it shares line 11's reach-out gate, which
   needs `proactivity.reach_out.last_at` and `last_social_beat` — no writer in
   this slice. Line 11's optional suffix (" — a good moment to share if it
   fits") is the same gate and is likewise not emitted. Both are Part C's and
   task 15's; the slot is theirs when they arrive. Section 8 of `brain-core.md`
   already collapses the two into one "goal / question" slot, so nothing in the
   order moves when they do.
4. **Three wordings changed from what task 11 shipped**, all toward §6:
   `Overheard:` became `Overheard nearby (not addressed to you):` (the prefix is
   the line's whole point — the floor gate let those through *without* a
   reply); the goal line lost the `Wondering:` label task 11 invented, because
   §6 emits `<goal_line>` bare; and `Rest: awake (wakefulness 0.82)` became
   §6's three bands, which means **an awake robot no longer spends a line
   saying so**. The brief's "degrade to today's content" is met in the sense
   that matters and is tested: with no `mind.*` rows, every `self.*` row still
   produces its line in the same order and nothing is invented.
5. **The groggy variant of line 5 cannot fire yet.** `RestScalar` keeps
   `woke_from_rest_at` in memory but its `snapshot()` does not put it on
   `state.rest`, and `brain/turn/gates.py` is not this part's file to change.
   The composer reads the key if it appears and the test covers both sides;
   adding it to the snapshot is a one-line change for whoever owns that file
   next. Likewise §6's "`rest.json` enabled": the row has no `enabled` field, so
   an absent one is read as enabled — a row that exists is a rest gate that ran,
   and a disabled gate has depth 0 and prints nothing anyway.
6. **§6 line 13's "due" is not evaluated.** The durable row's `when_hint` is a
   phrase ("this weekend"), not a timestamp, and deciding that a deferred
   commitment has come due is the route's job (rule 147's reconciliation, task
   15's `integrate_intents`). The oldest `open` intent is carried, the quiet
   gate is applied, and this is recorded rather than guessed at.
7. **No import edge from `brain` onto `mind`.** `brain/pyproject.toml` does not
   depend on `mind`, and adding one to read five dictionaries would be a
   dependency for nothing: the composer reads the decoded `json` of `state` rows
   as plain mappings. The two constants it shares with the engines
   (`SOMA_FRESH_S` 1,500 s = `mind.soma.SOMA_STALE_S`, and the vitals order) are
   carried with the citation, as `blocks.py` already carried the first.
8. **The composition moved; the sizing did not.** §6 names
   `context/self_block.py:compose` as the module this replaces, so that is the
   file name and `compose` is the function. The budget stayed in `blocks.py`
   with `fit_tail` and the room block, because the ceiling is a property of the
   tail rather than of the self, and because `assembly.py` imports
   `render_self` from there and the brief says to wire nothing new into the
   assembler. `blocks.render_self` imports `compose` inside the function: the
   two modules would otherwise be a cycle, and the cost is one `sys.modules`
   lookup per turn.

### B.5 Not verified here

1. **Nothing has been seen on the robot.** The block was not measured in a live
   turn: no `mind.*` row exists in the live store yet (Part A's engines are a
   library until Part C's jobs run them), so every number above is the fixture's.
   What the robot renders today is the placeholder case, 136 tokens uncapped.
2. **The 130-token ceiling was not re-derived.** It is task 11's number and the
   measurement shows a fully-populated self does not fit it. Whether the right
   answer is a bigger ceiling, a shorter body line, or the ceiling as it stands
   is a question for the first turns that carry real mind rows, and it belongs
   with Part F's hour rather than here.
3. **`/tokenize` is not the generation path.** The counts are the tokenizer's,
   taken read-only while Tier A was serving another pass's measurement; they say
   what the text costs, not what the turn costs.

## Part C: the inner-voice loop

**The question, verbatim.** "Scheduler jobs, per `mind-inner-voice.md` section
1.2's owner assignments: brief, appraise, route and effects, deliver, and the
other loop residents ... Tests: the loop's cadence, dedupe, presence gating and
delivery reconciliation with a fake clock and a stub gateway; the JSON contract
against recorded appraiser outputs from the evals directory if any are usable."

**The answer in one paragraph.** The 3,000-line daemon is **ten scheduler jobs
over six modules** in `brain/src/brain/mind_loop/`, all gated behind one knob
(`BRAIN_MIND_LOOP`, code default now **1**), and it is running on the live
brain: three 10 s jobs ticking, presence-gated to `absent` because the room row
is stale, so no model call has been made in production yet
(`bench/14/partC/09-health-mind-live.txt`, `10-live-jobs.txt`). The appraiser
is on **Tier A at priority 1** with the rules' 10 s deadline and 90 max tokens,
and it answers in **4.0-5.2 s (p50 4.34 s)** on the 4,745-token prompt carried
from RRRobot; against RRRobot's 16 held-out eval briefs **16/16 satisfied the
JSON contract**, drive 11/16, suggest 11/16, both 8/16 against a lock target of
13/16, 10/16, 10/16. One measured decision changed the shape of the contract:
requiring all nine fields of the schema (rather than the prompt's five) doubled
the latency to 8.1 s **and** made the model invent a `felt_unnamed` at
confidence 0.85 for an empty Sunday afternoon, which the `>= 0.8` consumer
would have admitted as a moment every tick. Delivery needed exactly **one
additive engine hook** -- `Turn.read_only`, three lines in
`RunEngine._tool_specs` -- because the frame, the grounding block and the
proposer's own persisted history all fall out of `system_context` and the
per-session history region that already exist. 147 rules tests, `make lint`
clean.

### C.1 What, and where

Every path is `brain/src/brain/` unless it says otherwise.

| what | where | section |
|---|---|---|
| the brief: 27 sections in emitted order, the reorder fence, the meta | `mind_loop/brief.py:402` (`SECTIONS`), `:444` (`assemble`), `:468` (`build`) | 2.1-2.3 |
| the brief-key dedupe as the normalisation list | `mind_loop/brief.py:545` (`brief_key`), the seven substitutions at `:522` | 1.1, D11 |
| the appraiser prompt | `prompts/appraiser.md`, loaded by `mind_loop/appraise.py:147` | 3.2, D1 |
| the JSON output contract | `mind_loop/appraise.py:87` (`SCHEMA`), `:157` (`validate`) | 3.1, D7 |
| the one call, Tier A priority 1, 10 s, 90 tokens, temp 0.3 | `mind_loop/appraise.py:230` (`appraise`) | 3.3 |
| the synthetic verdict a failed call still writes | `mind_loop/appraise.py:214` (`unreachable`) | 1.1 |
| the bid handed to `mind.route`, and the tier | `mind_loop/route_effects.py:205` (`resolve`) | 4.1 |
| every effect a verdict earns | `mind_loop/route_effects.py:408` (`apply`) | 4.2 |
| the thoughts and status rows | `mind_loop/route_effects.py:509` (`record_appraisal`) | 4.2 |
| the proposer turn (frame, grounding block, read-only tools) | `mind_loop/deliver.py:620` (`proposer_turn`) | 5.3 |
| the three-row spool, one slot per row | `mind_loop/deliver.py:391` (`spool`), `:463` (`pick`) | 5.4 |
| consume only on a committed terminal; two declines | `mind_loop/deliver.py:504` (`respool_or_consume`), `:584` (`await_terminal`) | 5.4 |
| the delivery turn at priority 15 | `mind_loop/deliver.py:647` (`deliver_turn`) | 5.2 |
| the PROPOSE parser and its tripwire | `mind_loop/deliver.py:269` (`parse_output`) | 5.4 |
| utterance mining, forward-only cursor | `mind_loop/residents.py:158` (`mine_utterances`) | 1.2 |
| intent extraction, <=3 a spin, Tier B | `mind_loop/residents.py:265` (`extract_intents`) | 1.2 |
| the need lane, its floor, dwell, steal and bands | `mind_loop/residents.py:364` (`elect_lane`) | 1.2 |
| the idle proposal push, its cooldown and storm guard | `mind_loop/residents.py:503` (`idle_push_due`) | 5.5 |
| the presence gate | `mind_loop/residents.py:118` (`present_now`) | 1.1 |
| the ten jobs, the lock, the counters | `mind_loop/loop.py:625` (`JOB_SPECS`), `:304` (`tick_appraise`) | 1.1, 1.2 |
| `/health.mind` | `mind_loop/loop.py:546` (`health`), wired at `app.py:2027` | -- |
| the knob, and building the loop | `app.py:1229` (`_build_mind`), built `:805`, attached `:948` | -- |
| the one engine hook | `turn/turns.py:46` (`Turn.read_only`), `turn/engine.py:1971` (`_tool_specs`) | D3d |
| the store rows | `docs/contracts/store.md`, "`state` rows the mind writes" | -- |
| the env section | `deploy/brain.env.example`, "THE MIND" | -- |

Sizes: `brief.py` 568 lines, `deliver.py` 695, `loop.py` 733, `residents.py`
577, `route_effects.py` 621, `appraise.py` 307, `__init__.py` 41 -- 3,542
lines for a 2,998-line orchestrator plus its four helpers, with the comments
carrying the rule and its source line.

**The line numbers and sizes in this section are as of Part C's own commit,
`b03336f`.** Part D's `SpeechHold` wiring and D.10's gateway check moved them:
at HEAD `loop.py` is 802 lines and `route_effects.py` 635 (3,625 in total), and
the landmarks above resolve to `loop.py:694` (`JOB_SPECS`), `:342`
(`tick_appraise`), `:597` (`health`), `:659` (`attach`), `app.py:1312`
(`_build_mind`), built `:843`, `/health.mind` at `:2257`, `appraise.py:151`
(`load_prompt`) and `:215` (`unreachable`). Every other reference in the table
is unchanged.

### C.2 The job table

Registered at runtime through `Scheduler.add_job`, not declared in
`jobs.yaml`, for the reason task 12 Part D's integration probes are: a job in
the file whose handler is missing records an error row on every fire, and
whether these exist depends on a knob. `MindLoop.attach` (`loop.py:602`).

| job | cadence | owner (s1.2 / the rules) | quiet | wall cap | what it does |
|---|---|---|---|---|---|
| `mind_mood` | every 900 s | mind-affect preamble, `jobs.yaml:35` | no | 60 s | `mind.mood.tick` |
| `mind_soma` | every 600 s | mind-affect preamble, `jobs.yaml:41` | no | 60 s | `mind.soma.tick` |
| `mind_drives` | every 600 s | rule 97 + s1.2 "need lane" | no | 60 s | levels + 7-day chronic -> `mind.drives` |
| `mind_taste` | `*/15 6-22 * * *` | mind-affect preamble, `jobs.yaml:53` | no | 120 s | `mind.taste.tick`, **dry run** (C.7) |
| `mind_rhythm` | every 60 s | s1.2 "Rhythm comparator, <=1/min" | **yes** | 30 s | `mind.rhythm.tick` (`update_now`) |
| `mind_route` | every 10 s | s1.1 alone branch, "decays pressure" | **yes** | 5 s | `route.tick` with no bid |
| `mind_appraise` | every 10 s | s1.1 `TICK_INTERVAL_S` (`IV:83`) | **yes** | 25 s | presence -> brief -> dedupe -> the call -> route -> effects |
| `mind_residents` | every 10 s | s1.2 "every spin" x4 | **yes** | 45 s | mining, told-silent, intent, need lane, idle push |
| `mind_propose` | armed | s5.3, by an `act` verdict | **yes** | 200 s | the `iv_proposal` turn |
| `mind_deliver` | armed | s5.5, by the idle push | **yes** | 140 s | the `iv_proposal_deliver` turn |

**Why six are quiet.** `JobSpec.quiet` keeps the `jobs` row and writes no
`ledger` history (task 12 Part D). The four short-cadence jobs would write
about **27,000 scheduler rows a day** into a table `docs/contracts/store.md`
rule 2 never prunes (three at 10 s and one at 60 s: 3 x 8,640 + 1,440 =
27,360), saying nothing the `jobs` row does not. What the *mind*
records per tick is a different thing and is written regardless: one
`source = "appraiser"` row per appraisal and one `source = "route"` row per
decision. Verified live: `bench/14/partC/10-live-jobs.txt`, "scheduler ledger
rows naming a mind job (quiet => 0): **0**".

**Why the two armed jobs exist at all.** Each is a whole turn through the
`RunEngine`, up to `WAKE_TIMEOUT_S` (180 s). A 10 s job that awaited one would
hold its own one-instance slot for three minutes and stop appraising, so the
`act` verdict and the idle push arm them with `Scheduler.schedule_in` instead
-- task 12 Part D's variable-interval mechanism, used unchanged.

**One lock.** The scheduler runs each job as its own task and `Store` writes
are single statements with no transaction across an `await`, so a
read-modify-write of `mind.route` in the appraise job could interleave with the
route job's decay. `MindLoop._lock` is held across each handler's store phases
and released across every model call and awaited turn, so the 10 s jobs are
never queued behind a 10 s model call.

### C.3 The appraiser prompt: provenance and size

`prompts/appraiser.md`, **130 lines, 18,495 bytes, 4,745 tokens** on `tier-a`
(`bench/14/partC/05-prompt-tokens.txt`; the same `/tokenize` method
`prompts/PROVENANCE.md` uses for the bootstrap files).

It is `inner_voice_prompt.txt` and `inner_voice_prompt_v3.txt` at `fae7481`,
joined by two newlines -- the join `inner_voice_model.py:170-179` performs at
every load, so the "prompt" that runs on that box is the concatenation and not
either file. D1 offers "ship them as one file, or keep the concatenation rule";
this is the first, done once, with both source hashes recorded.

| file | lines | bytes | sha256 |
|---|---|---|---|
| `inner_voice_prompt.txt` | 115 | 15,052 | `b4fab35d…f430ff` |
| `inner_voice_prompt_v3.txt` | 13 | 3,441 | `4efde927…f266f2f` |
| `prompts/appraiser.md` | 130 | 18,495 | `c1dbd9c5…cd864b45` |

It is **not** a bootstrap file: `brain/context/bootstrap.py:ORDER` names the
eight that make the stable prefix and the loader takes only those, so adding
it moves neither the prefix nor its alignment. It is sent as the appraiser
call's `system` message and Tier A's prefix cache holds it after the first
call -- measured `cached_tokens` **4,704** of a 4,820-token prompt
(`bench/14/partC/02-schema-shape.txt`). Full provenance, including why the
prompt's stale section roster is carried unedited, is in
`prompts/PROVENANCE.md`.

### C.4 The live JSON-contract check

Tier A `unsloth/Qwen3.8-27B-NVFP4` on vLLM, `127.0.0.1:8000`, 2026-09-06
22:20-22:25 UTC, unit **not restarted by this pass**. Versions in
`bench/14/partC/00-versions.txt`.

**Three commands, all recorded.**

```
uv run python bench/14/partC/schema_shape.py            # -> 02-schema-shape.txt
uv run python bench/14/partC/appraiser_probe.py --n 16  # -> 03-holdout-16.txt, appraiser-probe.json
uv run python bench/14/partC/loop_smoke.py              # -> 06-loop-smoke.txt
```

**The schema shape, and why `required` is five and not nine.** One brief, the
same prompt, 2026-09-06 22:23:10-22:23:34Z:

| request | latency | what came back |
|---|---|---|
| no schema (1) | 3,321 ms | the five fields, 35 completion tokens |
| no schema (2) | 3,493 ms | the five fields, 36 tokens |
| **nine required** | **8,390 ms** | the five **plus** `felt_unnamed_gist: "contented companionable quiet"` at conf 0.85 and `instantiates_id: "companionable-quiet-work"` at 0.9 |
| **five required** | **3,957 ms** | the five |
| five required (2) | 3,860 ms | the five |

The prompt calls `felt_unnamed` "RARE, OPTIONAL -- omit it almost always"
(`prompt.txt:9`) and its consumer admits at 0.8 (`IV:1838`), so the nine-field
form would have admitted a moment on **every tick** on an empty afternoon, and
paid double the latency for it. D7 says the rewrite "can require all five ...
but the prompt text must change with it"; the prompt is carried verbatim, so
the schema requires the prompt's five and leaves the other four optional, and
`validate` still enforces the *code's* three-field contract on top
(`appraise.py:87`, the comment carries this measurement).

**The 16 held-out briefs, end to end** (2026-09-06 22:23:38-22:24:48Z, 70.4 s
wall, `bench/14/partC/03-holdout-16.txt`, `04-holdout-scores.txt`):

| | value |
|---|---|
| contract satisfied | **16/16** |
| drive matches `ideal_drive` | 11/16 |
| suggest matches `ideal_suggest` | 11/16 |
| both | 8/16 |
| mean \|salience - ideal\| | 0.69 (median 1) |
| latency p50 / p90 / max | **4,343 / 4,598 / 5,150 ms** |
| the bar (README:5, the 2026-06-05 merge prompt, on RRRobot's own model) | drive 13/16, suggest 10/16, both 10/16 |

The bar is **not** met on drive or on both, and this is a different model
(Qwen3.8-27B-NVFP4 here, Qwen3.6-35B-A3B-MTP there) with a structured-output
decoder the original never had, so it is a first reading and not a regression.
It is recorded as the number to move; the eval runner that scores against
`ideal_*` is `bench/14/partC/appraiser_probe.py` and is the harness for it.

**Are there recorded appraiser outputs to check the contract against?** No.
`inner_voice_evals/` at `fae7481` holds `README.md`, `run_eval.py`,
`scenario_bank.json` (26) and `holdout.json` (16), and `run_eval.py --out`
writes to a path outside the repository -- so no model **output** was ever
committed. What the bank does carry is `ideal_drive` / `ideal_suggest` /
`ideal_salience` per scenario, which is an appraisal in the contract's own
vocabulary. Two things were done with it, and both are said plainly:
`tests/rules/test_mind_loop.py::test_the_recorded_eval_bank_validates_under_the_contract`
asserts `validate` accepts all sixteen ideal triples, and the probe above
re-runs the sixteen briefs live. The 16 briefs are copied to
`bench/14/partC/holdout.json` so the test does not need the RRRobot checkout.

**One whole tick, live** (`bench/14/partC/06-loop-smoke.txt`, a scratch store
in `/tmp`, nothing submitted to the run engine): the six engine ticks in
0-27 ms each, a 443-character brief, appraisal #1 in **4,105 ms** returning
salience 3 / curiosity / hold, appraisal #2 **skipped in 3 ms** on the
brief-key dedupe, and three ledger rows (`mood`, `route`, `appraiser`).

### C.5 The delivery lifecycle as built

**The proposal run.** `Turn(trigger="iv_proposal", session_id="reachy-iv")`,
priority **40** from `states.PRIORITY`, submitted through the ordinary
`RunEngine.submit`. It never meets a voice turn because it is on another
session (D4), and a collision with another `reachy-iv` run is `BUSY`-dropped,
never queued -- `engine.py:748`, and `IV:2404-2408`'s "the next tick is the
retry". The three things the proposer needs beyond a voice turn:

1. **its own history, persisted and reseeded** (D3a). Free. `ContextAssembler`
   keys the history region by `session_id`, and `_persist_assistant_turn`
   writes the proposer's *whole* text -- reasoning, self-effects and the
   PROPOSE line -- on every terminal including `SILENT`. Asserted end to end:
   the `reachy-iv` assistant row contains both "The sill is bare" and
   "PROPOSE[ask]".
2. **the engine-injected grammar frame** (D3b). `Turn.system_context` --
   contract 3.1's per-turn directive, which the assembler renders into the
   *system* message as a delimited final section after the aligned prefix --
   carries `IV_PROPOSER_FRAME` and `_WAKE_TOOL_DIRECTIVE` verbatim. No engine
   change: RRRobot needed one only because its `directive` field was dropped
   for wakes.
3. **the grounding block** (D3c). Same channel, ahead of the frame: the last
   12 `reachy` turns at 200 characters and the shared-world tool calls of the
   last 600 s, under `ivp:537-538`'s header verbatim.

**The one engine hook.** `ToolRegistry.specs(read_only=True)` already existed;
`RunEngine._tool_specs` rendered `specs()` with no argument. `Turn.read_only`
(`turns.py:46`) and three lines at `engine.py:1971` make the proposer's turn
carry only the tools whose `Tool.read_only` is true -- on this box `look`
(camera) and the two web tools -- and every other turn's rendered list is
byte-identical. `run` defaults to `None` so `Brain.warm_tool_specs` and
`tests/test_prefix_warm.py`, which compare against this same renderer, are
untouched. That is the whole of D3d: "the read-only tool family is a flag on
the registry, not a separate registry", and the startup `tools/list` assertion
is dropped with the subprocess it guarded.

**The spool is three `state` rows**, not three files: `mind.proposal.moment`,
`.reflective`, `.ritual`. `ivp:339-341`'s "the freshest proposal of a row owns
its one slot" *is* a keyed upsert, with no unlink-the-others pass to get wrong.
Every constant of `ivp:41-53` is carried: moment 45 s, reflective 1,800 s with
a 600 s retag price and a 120 s dedup lookback, ritual 900 s with no dedup;
pick order ritual > reflective > moment; `RESPOOL_MAX_DECLINES` 2.

**The delivery run.** `Turn(trigger="iv_proposal_deliver", session_id="reachy")`
at priority **15**: `BUSY`-dropped against anything active, preempted by any
higher trigger, and it can queue nothing. The render block and the per-shape
directive ride `system_context`.

**Consumed only on a committed terminal.** `await_terminal` polls the `runs`
table -- the durable record of the same event the terminal frame is, and no
engine hook -- and `respool_or_consume` runs **only** for `FINAL` or `SILENT`.
`ABORTED` (preempt, stall) and `ERROR` leave the row untouched, which is
`ivp:466-468`'s "an abort/preempt between this prep and the actual render
re-offers it next turn". Tested against the real engine: a delivery aborted
with `reason=preempt` mid-stream leaves the moment row with its original id.

**Reflective proposals survive two silent declines**; moment and ritual rows
are consumed on either terminal; a respool keeps the original `expires_at`, so
the TTL still bounds it.

**The idle push** (5.5) is the delivery path this slice built: ritual pushes at
once, a moment waits for a 25 s lull, a reflection waits for 120 s of silence,
with a 30 s cooldown between pushes and the 300 s per-spool-signature storm
guard that `IV:1360-1365` earned live ("24 wasted deliver turns/hr on ONE stuck
ask").

**End to end, in a test** (`test_end_to_end_a_proposal_is_made_delivered_and_consumed`):
a pending wake -> the proposer run through the real `RunEngine` with a scripted
gateway -> the `NOTE` self-effect applied and the `PROPOSE[ask]` line spooled
on the reflective row, `retagged: true` because the hint was `comment` -> the
delivery run -> `FINAL` -> consumed, spool empty, counters 1/1/1. Nothing
reached a robot: `Hub.broadcast` is session-scoped and there is no hub in the
test at all.

### C.6 What runs live now

The brain restarted at **22:35:27Z** (another session's restart, for its own
measurement; this pass restarted nothing) and picked the working tree up with
the knob at its new default. `bench/14/partC/09-health-mind-live.txt`,
`10-live-jobs.txt`:

* all ten jobs registered, `mind_appraise`, `mind_route` and `mind_residents`
  ticking at 10 s and `mind_rhythm` at 60 s -- `mind_appraise`, `mind_route` and
  `mind_rhythm` ending `success`, `mind_residents` caught `last_status:
  running` in both snapshots (`10-live-jobs.txt:8`, `:29`);
* **zero** scheduler `ledger` rows naming a mind job (the quiet flag);
* `mind.loop` says `state: "absent"`, `why: "room row 6753s old"` -- the
  presence gate is closed because perception (6.3) does not exist and the one
  `state.room_now` row on this store is nearly two hours old, so **no appraisal
  has run in production and no Tier A call has been made by the loop**;
* `/health.mind` reports the appraiser's header, the last appraisal, the last
  tick, the proposal counts, the need lane, the counters and the Part D hold
  placeholder.

That is the intended state: the loop is on, and it costs nothing until
something writes a fresh presence row -- which is exactly what Part D's arms
and Part F do.

### C.7 Differences from the brief, and from the rules

Recorded in the order the brief lists the work. The rules win everywhere.

1. **Presence fails open to "present", inverting `IV:103-122`.** The rule is
   "any failure -> false" because on that box a missing `room_now.json` meant a
   dead camera. Here it means perception has not been built. A **missing** row
   reads as present; a row that **exists** is judged by the rule verbatim
   (stale > 360 s, `camera_ok: false`, or empty -> not present). The brief asks
   for exactly this, and it is the only inversion.
2. **Eleven of the brief's 27 sections have no producer** and emit nothing:
   `OBJECTS`, `SCENE`, the HAPPENING block, `RECALL`, `OVERHEARD`,
   `PERSON-STATE`, `DIRECTED-AT-ME`, `CONNECT`, `WINDOW`, `OPPORTUNITY` and
   `INTENTION`, plus `GOAL`, `ON MY MIND`, `RHYTHM I'VE LEARNED` and the
   prediction lines (perception 6.3, and task 15's faculties). Each keeps its
   slot in `brief.SECTIONS` with an emitter that returns nothing, which is what
   a stale source does today ("every read is best-effort", `brief:1`), so
   nothing moves when the producer lands.
3. **The prompt's section roster is stale and is carried anyway.**
   `prompt.txt:6` omits eleven sections `build_brief` emits ("Found but
   unlisted"). Regenerating it from `brief.SECTIONS` is the obvious fix and is
   **not done**: constants carry verbatim, and a prompt whose eval scores are
   the bar to beat is not edited in the slice that first measures it.
4. **The appraiser is on Tier A, not 6.4's Tier B.** Task 14's brief says Tier
   A at priority 1 and Tier A is the warmed, measured engine on this box.
   `BRAIN_MIND_APPRAISER_TIER` is the knob.
5. **The JSON schema requires the prompt's five, not the code's three or all
   nine** -- D7's resolution, measured (C.4). `validate` still enforces the
   code's three-field contract on top of whatever comes back.
6. **`compose_curiosity` is not ported.** The curiosity bubble writes the
   appraiser's own `impulse` as the question instead of making a second
   100-token model call with a prose veto the extraction itself records as
   unreliable (`model:35-40`). The three floors (`IV_CURIOSITY_FLOOR` 4, the
   90 s attempt cooldown, the 1,200 s create refractory) and the env default
   (off, `IV:69`) are carried verbatim.
7. **`frame_wake` is dropped** (`model:379-392`), on the extraction's own port
   note: "the proposer sees the whole brief anyway".
8. **The vision confirm on a bind is not built** (`IV:1059-1106`): it needs a
   camera frame, which is perception's (6.3). Neither is directed-bid
   detection; `route_effects.directed_bid_met` is the effect
   (`IV:2757-2767`'s affectionate 0.4) waiting for its producer.
9. **The `note` channel's file is dropped** (D10, "no consumer"). The `route`
   ledger row is the note.
10. **The feel deltas stay ignored** (D8) and are **recorded** so: every
    `route` ledger row carries `effects.feel_deltas_ignored: {dv, da}`, so
    "computed and never used" is a queryable fact rather than a sentence in a
    document. `apply_emotion` passes the tag and the salience-derived intensity
    only, which is what `IV:2298-2301` does.
11. **`mind_drives` is a job RRRobot does not have.** Rule 97's engine owns no
    state and RRRobot snapshots the levels inside each mood tick, so a
    `drives.tick` job of its own would compute and discard. It exists here
    because the need lane is what the levels are *for*: the 600 s job does the
    expensive half (a 12-hour presence walk and a 7-day chronic scan) into
    `mind.drives`, and `mind_residents` re-elects the lane from that row every
    10 s, which is s1.2's "every spin".
12. **`mind_taste` runs its dry-run path** (`classify=None`). The verdict
    classifier is a Tier B model call the rules put at priority 1, it is not
    one of Part C's five components, and `taste.tick`'s own rule is that a dry
    run "never advances the cursor" -- so turning it on later loses no turn.
    `BRAIN_MIND_TASTE_VERDICTS=0` is the knob and the code default.
13. **Ride-the-user's-turn is not built** (5.2, `engine.py:1104-1115`: on a
    voice turn with a spool present the block is appended after the user's
    text). It needs a second engine hook inside the voice session's message
    assembly plus a reconciliation lane for terminals this module did not
    await. The idle push (5.5) is the other delivery path, is built, and is
    also what puts a delivery run in flight for Part D's preempt arm.
14. **`iv_act_shapes` is decided ON and the knob removed**, which is the
    extraction's own port note ("re-derive: decide on, and remove the knob").
    Off, every proposal collapses to `comment` on the moment row and the rows
    table means nothing.
15. **`action_families` matches tool names, not shell fragments.**
    `ivp:246-255` matched `ha.sh` and `music-scrobble` because RRRobot's
    actions were subprocesses; here a tool carries its family on the registry.
    The `home_assistant` -> `music` implication is kept for its recorded reason.
16. **The frame, the directives and the observation templates stay in code.**
    The rules' "Prompts" table wants them under `prompts/`; this part's
    ownership of that directory is `appraiser*.md`, and RRRobot keeps them in
    the module that injects them. Moving them is a later slice's.
17. **Owned by task 15, and recorded as such** (s1.2, s1.3): rest transition
    beats (`route_effects.rest_beat` is the effect and exists; its producer is
    the rest gate's flip and `moments` is task 15's faculty), the curiosity
    decay commit, the five reflective faculty schedulers, the writeback drain,
    and the person-state read (perception 6.3). The proposer self-effect drain
    is **gone rather than deferred**: 4.3's port note makes the proposer's
    writes tool calls, so there is no spool to drain, and the grammar lines it
    still emits are applied in-process at parse time
    (`loop.apply_self_effects`), keeping `IV:1282-1287`'s NOTE source guard.

### C.8 Tests and lint

`bench/14/partC/08-tests-and-lint.txt`. `pgrep -a pytest` was empty before each
run.

```
uv run pytest tests/rules/test_mind_loop*.py tests/rules/test_scheduler.py \
              tests/rules/test_run_engine.py tests/rules/test_tool_loop.py
```
**290 passed in 2.90 s** (3.09 s wall), 2026-09-06 22:35:08Z. Of those,
**147 are this part's**: `tests/rules/test_mind_loop.py` **84** (presence 6,
brief order and the fence 5, the brief key 8, the JSON contract 15, route and
effects 14, the residents 21, the loop and the job table 15) and
`tests/rules/test_mind_loop_deliver.py` **63** (the parser 12, shapes and rows
17, referents 4, the pick 5, respool 8, the idle push 5, the two turns through
the real engine 12). The other 143 are the carried scheduler, run-engine and
tool-loop suites, unchanged and still green after the `_tool_specs` edit.

```
make lint     # uv run ruff check .
```
**All checks passed**, 2026-09-06 22:35:19Z. The artifact records the run
before it too: the first `make lint` exited 1 on one fixable finding, which was
fixed and re-run (`08-tests-and-lint.txt:10-16`). `make test` was not run (the
brief forbids it).

`uv run python -c "import brain.app"` was checked after every edit, as the
brief requires, because another session restarts `brain.service` off this
working tree.

### C.9 Not verified

* **No proposal has been made or delivered live.** The end-to-end path is
  exercised through the real `RunEngine` in a test with a scripted gateway; the
  live one is Part F's, and it needs a fresh presence row before the loop will
  appraise at all.
* **The eval bar is a first reading, not a comparison.** Drive 11/16 against a
  13/16 target was measured on a different model with a different decoder; no
  claim is made that the prompt got worse or better.
* **The intent extractor has not run against a real utterance.** Its Tier B
  call is wired, unit-tested with a stub, and gated by
  `BRAIN_MIND_INTENT`; on the live store the mining cursor started at
  `MAX(id)` (as the rule requires), so nothing has been extracted yet.
* **`mind_mood`, `mind_soma` and `mind_drives` have not fired live** at the
  time of writing -- their first fire is 600-900 s after the 22:35:27Z restart.
  Their handlers are the Part A engines' own `tick`, exercised in
  `bench/14/partC/06-loop-smoke.txt` and in Part A's tests.
* **`mind_taste` has never fired** (the cron's next fire is 06:00 local) and
  would be a dry run if it did.
* **The hold state is a placeholder.** `MindLoop.hold()` exists, the appraise
  job honours it, and `/health.mind.hold` reports it; nothing sets it. Wiring
  it to the first streamed token and the last audio chunk is Part D's.
* **No reflective, ritual or `do` shaped proposal has been produced by a real
  model.** The shape matrix is tested exhaustively against
  `resolve_shape`; which shapes the Tier A proposer actually tags is unknown.

## Part D: the yield rule and preempt, made real

**The question, verbatim.** "1. **Yield**: ambient jobs (appraise, and the scene
gist when it exists) are held from the first streamed token of a spoken reply
until the last audio chunk is sent, then resume; the floor classifier is exempt.
The scheduler exposes the hold as a state the console shows. 2. **Preempt**: a
voice turn arriving during a delivery run aborts it with reason `preempt` and
the proposal stays unconsumed, per the reconciliation rule; the carried golden
test passes on the wire now, not only in the unit test." Then three arms of ten
harness turns each.

**The answer in one paragraph.** The valve is `brain/scheduler/hold.py`'s
`SpeechHold`, owned by the `Scheduler`, because 6.1 says *the scheduler holds*;
`Scheduler.run_job` refuses an **ambient** job's fire while it is on and records
`held` on the job's row, which makes the floor classifier's exemption
structural — a gate call is not a job and cannot reach the valve at all. The two
instants come from the voice gateway's per-session `RunObserver`, the one object
that spans them: the first non-empty `assistant_delta` of a run takes the hold,
and `audio.end` after the last PCM frame releases it, with four other release
paths for the replies that never get one. Ambient is `mind_appraise` and, inside
`mind_residents`, the intent extractor's Tier B calls — and nothing else.
`BRAIN_MIND_YIELD` is the knob, code default **1**. Preempt needed no engine
change: task 14 Part C's delivery run at priority 15 on `reachy` is the first
lower-priority run a voice turn can meet, which is exactly what
`bench/13/preempt/two_turns.py` could not produce, and the reconciliation
(ABORTED is not a committed terminal, so the proposal is re-offered) is tested
end to end against the real `RunEngine`. **32 new tests** in
`tests/rules/test_yield.py` (36 in the file at HEAD, D.10's section 5b adding the
last four), `make lint` clean.
**The three arms are not run by this pass**: the code, the arm scripts and the
procedure are here, and D.7 is the procedure the measuring agent runs verbatim.

### D.1 The hold: where it lives, and why there

`REWRITE-PLAN.md` 6.1, the sentence the design is read off:

> The **scheduler holds** the appraiser, gist and enrichment from the first
> streamed token until the last audio chunk is out, then resumes them. The floor
> classifier is exempt, since it runs on Tier B at 2 % duty.

The brief offers two shapes — `Scheduler.hold(reason)`/`release()`, or a
predicate each ambient job checks — and asks which the rules' wording supports.
**Both, with the scheduler as the authority**, for three reasons:

1. **6.1 names the holder.** "The scheduler holds" is not a description of an
   effect; it is an assignment of ownership, and `Scheduler.run_job` is the one
   chokepoint every job fires through.
2. **"the appraiser, gist and enrichment" is a registry, not a list of code
   sites.** The scene gist and the enrichment jobs do not exist (perception is
   6.3, Phase 4). A scheduler-side set means the day one of them is written it
   is held by calling `mark_ambient` at its own attach, with no edit to this
   slice's code. `MindLoop.attach` already does exactly that for
   `mind_appraise` (`brain/src/brain/mind_loop/loop.py:655`).
3. **The exemption becomes structural.** The floor classifier is a gate call on
   the turn's own path (`GateStack.decide` → `_classify`), not a scheduler job.
   With the valve on the job chokepoint there is no `AMBIENT` entry to leave out
   and no branch to get wrong: the hold *cannot* reach it.
   `test_a_held_scheduler_still_lets_a_turns_gate_call_run` asserts it rather
   than trusting the reading.

The per-job predicate survives as the brief's "mid-job before each Tier call",
one level in: building the brief reads a dozen store rows, and if the reply
starts while it does, the Tier A call must not go out anyway.

| what | where |
|---|---|
| the valve: `hold`, `release`, `held`, `note_held`, `health` | `brain/src/brain/scheduler/hold.py:73` (`SpeechHold`), `:122`, `:139`, `:153`, `:174`, `:181` |
| `HOLD_MAX_S = 300.0`, the leak backstop | `hold.py:62` |
| the ambient registry's seed | `hold.py:70` (`AMBIENT_JOBS`) |
| the scheduler owns one | `scheduler/scheduler.py:140` (`self.speech_hold`) |
| `hold` / `release` / `held` / `mark_ambient` | `scheduler.py:177`, `:181`, `:185`, `:168` |
| **the gate**: a held ambient fire does not run | `scheduler.py:309`, in `run_job`, before the one-instance check |
| the `held` job status | `scheduler/ledger.py:53` (`HELD`) |
| `/health.scheduler.hold` and per-job `ambient` | `scheduler.py:578` |
| the knob `BRAIN_MIND_YIELD` | `mind_loop/loop.py:135`, read at `:165` |
| the loop's valve, and adopting the scheduler's | `loop.py:218`, `loop.py:655` (`attach`) |
| `mind_appraise`'s two checks | `loop.py:351` (at the fire), `loop.py:382` (before the Tier A call) |
| `mind_residents`' one ambient call | `loop.py:308` |
| `/health.mind.hold` | `loop.py:597` |
| the first streamed token | `gateway_voice/driven.py:294` |
| the last audio chunk | `gateway_voice/session.py:806` → `driven.py:260` |
| the four other releases | `driven.py:311`, `:334`, `:156`, `session.py:848` |
| the app's one wire | `app.py:862` (`_on_speech`), passed at `app.py:925` |
| `mount_voice(on_speech=)` | `gateway_voice/server.py:117` |
| `/api/health.mind` | `console/health.py:291` |
| the SPA's Health view | `console/index.html`, the Brain panel's `sub("mind", h.mind)` |

**Nothing here starts a task.** `held()` is only ever asked at a job's fire, so
the leak backstop is a comparison rather than a timer. That matters because a
hold that leaked — a socket that died between `audio.start` and `audio.end`, a
run whose terminal never reached the observer — would stop the appraiser for the
life of the process. `HOLD_MAX_S` is **300 s**: the longest reply measured on
this box is 92.6 s of Pi playback wall (`bench/13/addendum/check1/measure.md`,
run `r2e076d487720`) and the run engine's inactivity watchdog ends a run at
120 s, so 300 s is over three times the longest reply seen and still bounds a
leak at five minutes of lost appraisals rather than a day of them. It has never
fired in a test other than its own.

**The line numbers in the table above are as of Part D's own commit,
`8f95751`.** D.10 edited `app.py`, `loop.py` and `scheduler/ledger.py`, so four
have moved: `scheduler/ledger.py:53` (`HELD`) is now `:60`, `app.py:862`
(`_on_speech`) is `:900` and its wiring `:925` is `:963`, `loop.py:655`
(`attach`) is `:659` with `mark_ambient` at `:679`, and `server.py:117` should
be `:118` (the parameter is declared at `:95`). The rest resolve unchanged.

### D.2 The two signals, and every way a reply can end

The rule needs two instants and they are visible together in exactly one place:
`RunObserver`, the per-session object task 10 Part C.2 built for driven speech.
It is registered for the *session* for as long as any voice socket is open, so
it is already watching when the Pi's per-reply socket arrives and still watching
after that socket closes — which is what lets one object span "first token" and
"last chunk" when those belong to different sockets.

| instant | signal | file:line |
|---|---|---|
| **first streamed token** | the first non-empty `assistant_delta` of a run | `driven.py:294` |
| **last audio chunk** | `session._end_audio`, after the last `_send_frames` and before the `audio.end` frame | `session.py:806` → `driven.py:260` |

Four more releases, because a hold that is never cleared is worse than a hold
that is never taken:

| case | what releases it | where |
|---|---|---|
| the reply is silent, aborted or errored and no audio ever opened | the run's terminal frame | `driven.py:311` |
| a barge-in or an aborted run ends with `audio.cancelled` and no `audio.end` | `session._cancel_tts` | `session.py:848` |
| the reply's socket vanished mid-audio | the next turn's `user_message_ack`, once no audio is open | `driven.py:334` |
| the last voice socket on the session closed | `RunObserver.aclose` | `driven.py:156` |
| everything else | `HOLD_MAX_S` | `hold.py:153` |

Two orderings the tests pin down. **`run_state: final` is not the end of the
reply**: it lands seconds before the last PCM frame (2.4–11.2 s to first audio,
4.5–72.9 s of audio, `bench/13/addendum/check1/measure.md`), so a terminal with
audio open does *not* release — the audio owns the hold. And **audio going out
takes the hold even with no first token seen**, because a driven socket that
attaches after the terminal speaks a reply the observer has already released.

**No protocol change.** `on_speech` is a plain `(active: bool, reason: str)`
callback the app hands to `mount_voice`; with none, `driven.py` and `session.py`
behave exactly as they did, which is the state of every test that does not want
the rule. Its exceptions are caught and logged: a yield valve never breaks a
reply (`driven.py:230`, and `test_the_callback_never_breaks_a_reply`).

**One caveat, recorded.** The observer exists only when there is a hub *and*
`BRAIN_VOICE_DRIVEN_SPEECH=1` (`server.py:117`, unchanged). That is the deployed
topology and both are on; a brain with driven speech off has no observer and
therefore no yield, and would need the signals moved onto the `drive=1` socket.
Nothing in this slice needs that.

### D.3 What is ambient, and what is not

| consumer | ambient? | why |
|---|---|---|
| `mind_appraise` | **yes**, as a job | 6.1 names the appraiser. One Tier A call a tick at priority 1. Held at the scheduler (`scheduler.py:309`) and again before the call (`loop.py:382`). |
| the intent extractor inside `mind_residents` | **yes**, as a call | `mind_residents` is not an ambient *job*: four of its five phases are store work — utterance mining, the told-silent capture, the need lane, the idle push — and holding the whole job would stop the mining cursor for the length of a reply for nothing. What is ambient inside it is its one model consumer, up to three Tier B completions a spin (`residents.INTENT_PER_SPIN`), and that is what yields (`loop.py:308`). Off by default (`BRAIN_MIND_INTENT`). |
| the scene gist | **later** | Perception is 6.3, Phase 4. It joins by calling `Scheduler.mark_ambient` at its own attach; `AMBIENT_JOBS` (`hold.py:70`) is the seed. |
| enrichment | **later** | Same. 6.1 names it; nothing in this brain is it yet. |
| the floor classifier | **never** | A gate call on the turn's own path, not a job. 6.1: "exempt, since it runs on Tier B at 2 % duty". Structurally unreachable from the valve; asserted. |
| `mind_route`, `mind_rhythm`, `mind_mood`, `mind_soma`, `mind_drives`, `mind_taste` | **no** | Store arithmetic, no model call. Holding them would buy no GPU and lose the pressure decay. |
| `mind_propose`, `mind_deliver` | **no** | They are whole turns through the run engine, and the engine's own admission rules already govern them: a proposal is `BUSY`-dropped against an active run and a delivery is preempted by any voice turn (D.5). Holding them as well would be a second, weaker copy of a rule that already works. |
| `boundary_0400`, `prefix_rewarm`, the integration probes | **no** | Nothing in 6.1 names them, and the nightly boundary must not stop because the robot said something. Asserted: `test_a_job_that_is_not_ambient_runs_while_the_hold_is_on`. |

### D.4 What a held fire looks like, and where the hold is visible

A held ambient fire writes `last_status = "held"` on its `jobs` row through
`JobLedger.record` — `last_end` and `last_status` move, `last_start` does not —
so `should_catch_up`'s killed-mid-run rule (s10 line 203) reads a held job
exactly as it reads a skipped one. Every ambient job is `quiet`
(`JobSpec.quiet`, task 12 Part D), so it writes **no** `ledger` history at all,
which is why the counters matter: `SpeechHold.held_count` and `held_by` are the
only record of a fire the valve stopped.

Three surfaces, all additive, none of them a new route:

* **`/health.mind.hold`** (`loop.py:597`) — `{enabled, active, held, since,
  since_ts, held_s, reason, held_count, held_by, holds, releases, expiries,
  last_release, last_hold_s, total_hold_s, max_s}`. `held` and `active` are the
  same boolean under two names: `held` is the key Part C already served and
  `tests/rules/test_mind_loop.py` asserts; `active` is the name this brief
  gives. A live key was kept rather than renamed.
* **`/health.scheduler.hold`** — the same object plus `ambient: [names]`, and
  each job in `/health.scheduler.jobs` gains `ambient: true|false`. Reached
  through `GET /api/jobs`, which already serves `scheduler.health()`
  (`console/api.py:361`).
* **the console.** `GET /api/health` gains a top-level `mind` key
  (`console/health.py:291`) beside `gates`, `decode_pacing`, `recall` and
  `voice` — the same object as `brain.mind`, lifted one level so the hold is one
  key deep. The SPA's Health view rendered new keys generically only in its
  **Raw** card; the Brain panel lists named sub-blocks, and `mind` was not among
  them, so **one line was added** (`console/index.html`, `sub("mind", h.mind)`).
  That is the smallest thing the console already shows.

No console route was added and `docs/contracts/console-api.md` is unchanged:
both additions are additive JSON keys on routes that already exist.

### D.5 Preempt on the wire, and the reconciliation

**Why it was unreachable before.** `bench/13/preempt/two_turns.py`'s own
docstring records it: every live inbound path hard-coded `trigger="voice"`
(priority 100), so the branch could not be reached from outside the process and
that script measured the equal-priority queue-and-coalesce path instead. Part C
changed the world: `deliver.deliver_turn` submits
`trigger="iv_proposal_deliver"` at priority **15** on session `reachy`
(`mind_loop/deliver.py:647`, `turn/states.py:67`), which is the first
lower-priority run a voice turn can meet.

**The branch is unchanged.** `RunEngine.submit`'s preempt loop
(`turn/engine.py:537-572`) aborts the active run with `reason=PREEMPT_REASON`
outside the admission lock and re-admits the new turn into the freed slot,
returning `Admission.PREEMPT`. Nothing in it was touched by this part.

**The reconciliation, confirmed by reading and by test.**
`MindLoop.run_deliver` awaits the run's terminal from the `runs` table and calls
`respool_or_consume` **only** for `FINAL` or `SILENT` (`deliver.COMMITTED`):

```
if outcome.state not in deliver.COMMITTED:
    # ABORTED (preempt, stall) or ERROR: not a committed terminal.
    return {"proposal": picked["id"], "state": outcome.state, "kept": True}
```

So `ABORTED` leaves the spool `state` row exactly as it was, id and all. It is
**not lost**: the spool is read again by `mind_residents` on its next 10 s tick
and the idle push re-arms `mind_deliver`. It is **not duplicated**: the spool is
a keyed row, one slot per row (`ivp:339-341`), so the re-delivery carries the
*same* id and the first committed terminal consumes it once. The TTL still
bounds it — a preempted moment proposal that has since passed 45 s dies rather
than being re-offered. Three tests:
`test_a_voice_turn_preempts_a_delivery_run_and_the_proposal_survives`,
`test_the_preempted_proposal_is_re_delivered_later_exactly_once` (which asserts
the third delivery has nothing left to deliver), and
`test_reflective_open_is_asked_before_a_re_delivery`. The carried golden test
`test_real_user_turn_preempts_lower_priority_run` is unchanged and green.

**The debug entry point: none was added, and why.** The script needs a delivery
run in flight, which needs a proposal in the spool. The spool is three ordinary
`state` rows (`mind.proposal.ritual`, `.reflective`, `.moment`) that the running
brain re-reads every ten seconds, so `bench/14/partD/preempt_on_wire.py` writes
**one** row using `brain.mind_loop.deliver.spool` — the same function the
proposer job calls, so the row is well-formed by construction — and then waits
for the loop's own idle push to submit the delivery. `ritual-beat` is the shape
used because `residents.idle_push_due` pushes a ritual "at once", with no lull,
cooldown or storm guard in the way (`IV:1323-1369`). Writing a `state` row into
the live store from a bench script is the established pattern here
(`bench/11/partD/fixture_rows.py`, run under a live brain in tasks 11, 12 and
13). A console route would have needed a contract change, an auth surface and a
docs entry for something that is one row; a test-only hook would have needed a
second code path that the production path does not use. **Neither exists**, and
`docs/contracts/console-api.md` is unchanged.

### D.6 Tests, lint, and what the arm scripts are

```
uv run pytest tests/rules/test_mind_loop*.py tests/rules/test_scheduler.py \
              tests/rules/test_run_engine.py tests/rules/test_turn_end.py \
              tests/contract/test_voice_protocol_v1.py \
              tests/golden/test_run_state_machine.py \
              tests/contract/test_console_api.py tests/rules/test_yield.py
```
**466 passed**, `pgrep -a pytest` empty before the run. **34** of those are
`tests/rules/test_yield.py`, in the six sections the rule has: the valve (6),
the scheduler that holds (5), the two signals from the gateway (8), the mind
that yields (8), the floor classifier that does not (1), preempt and the
reconciliation (4), plus two that pin the knob's env reading and the delivery
trigger's priority. `make lint` — **All checks passed**. `make test` was not run
(the brief forbids it). `uv run python -c "import brain.app"` was checked after
every edit, because another session restarts `brain.service` off this tree.

Two carried assertions changed, both of them Part C's placeholder:
`test_health_reports_the_loop_state_and_the_hold_placeholder` (renamed, now
asserts the four keys rather than the three-key placeholder dict) and
`test_health_lists_the_pending_proposals`'s one hold line.

`bench/14/partD/`:

| file | what |
|---|---|
| `run_arm.sh` | one arm end to end: knobs and restart, box snapshot, the presence row and its keepalive, `/health.mind` before, the samplers, the ten turns, `/health.mind` after, everything stopped **by pid**, then the four tables |
| `set_mind_knobs_and_restart.sh` | `BRAIN_MIND_LOOP` and `BRAIN_MIND_YIELD` by anchor `sed` on the two lines of the 600-mode env file, then `systemctl --user restart brain` and the wait for `status: ok`. `bench/14/partE/set_history_and_restart.sh`'s mechanism, two keys instead of two |
| `presence_row.py` | one `state.room_now` row: fresh ts, `camera_ok`, `people: 1`, `unknowns: 0`. The freshness arithmetic is in its docstring |
| `presence_keepalive.sh` | that row every **30 s**, pid recorded, stopped by pid |
| `preempt_on_wire.py` | D.5's script: spool one ritual proposal, wait for a delivery run at priority 15 to be in flight, cut in with a voice turn, and read back the four checks and the re-delivery |
| `yield_rows.py` | per arm: appraisals ran vs held from `/health.mind` before/after **and** from the `appraiser` ledger rows; Tier A decode tok/s split by whether the call's decode span overlapped a `turn_marks` audio window |

**Why the presence keepalive is 30 s and not task 11's 120 s.** Three freshness
windows have to hold for the whole arm, and the tightest is not the loop's:

| window | seconds | source |
|---|---|---|
| the loop's presence gate | 360 | `residents.ROOM_FRESH_S` |
| the floor gate's `n_present` | 90 | `gates.FLOOR_N_PRESENT_FRESH_S` |
| the voice-presence gate | 60 | `gates.VOICE_PRESENCE_FRESH_S` |

30 s is under half of the tightest, so no arm crosses a boundary partway through
and no turn is decided by a different room than the turn before it.
`people: 1, unknowns: 0` is deliberate twice over: it opens the loop's presence
gate, and it keeps `n_present = 1`, which is the floor gate's **solo bypass** —
so the Tier B classifier is not called and the arms stay comparable to task 13's
addendum check 1, "the brain as it will actually run". `--people 2` puts the
classifier back in if an arm wants it; say so in the results if it is used.

### D.7 The measurement, for the next agent to run verbatim

Not run by this pass. Preconditions, then the procedure.

**Before anything.**

1. `pgrep -a pytest` is empty, and no other session is restarting
   `brain.service` — task 14 Part E is a history measurement that restarts the
   same unit and edits the same env file on its own two anchors. Record
   `systemctl --user show brain -p NRestarts -p ActiveEnterTimestamp` first.
2. The tree is this one: `git log -1`, `uv run python -c "import brain.app"`.
3. The Pi at `10.0.0.43` is up and the robot may speak: every arm plays ten
   replies out loud, and `preempt_on_wire.py` cuts one off mid-sentence.
4. `bench/14/partD/00-versions.txt` — HEAD, kernel, driver, CUDA, `uv`, both
   engines' `/v1/models`, and anchor greps of the two knob names, never a value.

**The three arms.** Each is one command and takes roughly 25 minutes.

```
bash bench/14/partD/run_arm.sh appraiser-off     # the control, first
bash bench/14/partD/run_arm.sh appraiser-on      # the loop, no yield
bash bench/14/partD/run_arm.sh appraiser-yield   # the loop, yield on
```

`appraiser-off` first so the control is measured before the box has been asked
to do anything unusual, and `appraiser-yield` last so the state the brain is
left in is the one Part F wants. Between arms, check `NRestarts` moved by
exactly one and nothing else restarted.

Each arm writes, in `bench/14/partD/<arm>/`: `00-restart.txt`,
`box-before.txt` / `box-after.txt`, `01-presence-first-write.txt`,
`presence-keepalive.log`, `02-health-before.json` / `.txt`,
`03-health-after.json`, `samplers.txt` with every pid, `gpu.csv` (1 Hz),
`vllm-metrics.csv` (1 Hz), `feed.jsonl`, `run_ids.txt`, `inputs.tsv`,
`store-snapshot.sqlite`, `chain.json` / `chain.txt`, `summary.json`,
`measure.md`, `pi-journal.txt`, `arm-summary.md`, `pacing-rows.md` and
`yield-rows.md`.

**What each number in the brief's table comes from.**

| the brief asks for | read it from |
|---|---|
| first audio | `measure.md`, "eos → first audio sent", p50/p95 (`pi_summary.py` over `chain.json`) |
| first clause → first audio | `measure.md`'s chain, `first_clause` → `first_audio`; `pacing-rows.md` for the hold's own accounting |
| underruns | `measure.md`'s Pi playback table, `underruns` and `behind_ms`, from the journal `pi_summary.py --ssh` pulled |
| Tier A decode while TTS runs | `yield-rows.md`, "Tier A, under TTS" vs "not under TTS", and **"the appraiser under TTS"** — the row that answers the rule: in `appraiser-yield` it should be empty |
| appraisals ran vs held | `yield-rows.md`'s `/health.mind` before/after table: `appraised` and `deduped` are ran, `held` (handler) plus `held_count` (scheduler) are held, `absent` should be 0 with the presence row up. Cross-checked against the `source='appraiser'` ledger rows in the same file |
| GPU at 1 Hz | `gpu.csv` |

**Preempt, once, after the three arms** (it needs the loop on, so run it while
`appraiser-yield`'s knobs are still in place):

```
mkdir -p bench/14/partD/preempt
uv run python bench/14/partD/preempt_on_wire.py \
    | tee bench/14/partD/preempt/00-preempt-on-wire.txt
```

It prints four PASS/FAIL checks — a delivery run at priority 15 was in flight,
it ended `ABORTED` with `reason: "preempt"`, the voice turn got its own run, and
the proposal is still spooled with its original id — and then watches for the
re-delivery. If no delivery run appears within 90 s it says so and exits 2
rather than guessing; the usual cause is `BRAIN_MIND_LOOP=0` or a
`mind_residents` job that is not ticking (`/health.mind.last_tick`).

**The sentence the brief wants.** Task 06's prediction is that the yield arm
matches the control. Say whether it does, in these terms: `appraiser-yield`'s
first-audio p50/p95 and underrun total against `appraiser-off`'s, and both
against `appraiser-on`'s. If yield matches the control and `appraiser-on` is
worse, the rule is doing what 6.1 says it does. If all three match, say that
too — it would mean this box's appraiser is not the contention task 06 measured,
and the honest reading is that the rule costs nothing and buys nothing *here*,
not that it is wrong.

**Housekeeping when the arms are done.** Leave `BRAIN_MIND_LOOP=1` and
`BRAIN_MIND_YIELD` in the winning state (Part F), and clear the presence fixture
if Part F does not want it: `uv run python bench/14/partD/presence_row.py
--clear`. Every background process is stopped by the pid in `samplers.txt`;
nothing is killed by pattern.

### D.8 Not verified

* **The three arms have not been run**, so there is no yield sentence yet and no
  claim about first audio, underruns or decode under TTS. D.7 is the procedure.
* **`preempt_on_wire.py` has not been run.** Its pieces are exercised in tests
  against the real `RunEngine`, but nothing has preempted a delivery run on the
  live brain, and the script has never seen a real idle push.
* **The hold has never been set on the running brain.** The live process is
  still Part C's build: `/health.mind.hold` there reports the three-key
  placeholder, because this pass restarted nothing. The first time the valve
  runs in service is the first arm's restart.
* **`presence_row.py` has not been written to the live store.** It has been
  exercised with `--show` only. The first arm writes it.
* **The SPA's one added line is not rendered anywhere yet** — the console serves
  the file from the tree, so it lands with the next brain start.
* **The `mind_residents` intent hold is untested live** for the same reason it
  was in Part C: `BRAIN_MIND_INTENT` is on, but the mining cursor started at
  `MAX(id)` and no utterance has been extracted, so the Tier B call it holds has
  never been made in production.
* **`HOLD_MAX_S` has never expired outside its own test**, and the four
  belt-and-braces release paths have been exercised only against hand-fed
  frames. The one that matters most in service — `audio.end` — is the one the
  arms will exercise ten times each.

### D.9 Measurement

D.7's procedure, run verbatim on 2026-09-06 **23:08–23:36 UTC** by the measuring
pass. Three arms of ten harness turns, then preempt on the wire. Raw:
`bench/14/partD/00-versions.txt`, `bench/14/partD/runs/<arm>/`,
`bench/14/partD/preempt/`, `bench/14/partD/99-final-state.txt`,
`bench/14/partD/SUMMARY.md`.

**The answer in one paragraph.** The yield rule does what 6.1 says: with
`BRAIN_MIND_YIELD=1` **not one appraiser call ran while PCM was going out**
(0 of 8, against 12 of 15 with the rule off), the scheduler refused **66**
ambient fires — 33 `mind_appraise` and 33 `mind_residents:intents` — and the
valve took and released the hold **11 times with 0 expiries**. The cost side is
the surprise: the yield arm is not merely level with the control, it is
**faster** than it — first audio p50 **6.412 s** against the control's
**8.023 s** and the no-yield arm's **9.753 s** — while underruns do **not**
separate the three arms at all (0.79, 0.87 and 0.62 per 100 chunks). Preempt
passed on the wire on the first attempt: delivery run `r615745a42ef8` at
priority 15 ended `ABORTED` with `reason: "preempt"`, the voice turn
`rf6a7eef9c08c` took the freed slot, the proposal `p1a07912c939` survived with
its id, and 18 s later `r5a0a2b955112` delivered it and consumed it **once**.
Two defects fell out of the arms that are nothing to do with the yield rule and
are recorded below: the **history summariser on `reachy` has never once
completed** (34 Tier A calls across the three arms, 34 `DeadlineExceeded` at
30 s), and `/health.mind.last_appraisal.tier` carries the appraisal's `suggest`
value instead of the tier.

#### D.9.1 Where, when, and on what

| | |
|---|---|
| box | `gx10-1`, 2026-09-06 **23:08–23:36 UTC** |
| HEAD | `8f95751` (was `be0bf14` before the rebase) "Task 14 Part D code: the yield hold and preempt on the wire", tree clean at the start except this pass's own `bench/14/partD/` edits (D.9.7) |
| kernel / OS | `Linux 6.17.0-1032-nvidia aarch64`, Ubuntu 24.04.4 LTS |
| GPU / driver / CUDA | NVIDIA GB10, `580.173.02`, CUDA 13.0 V13.0.88 |
| uv / python | `uv 0.12.9`, Python 3.12.14 — never the system python |
| Tier A | `tier-a` = `unsloth/Qwen3.8-27B-NVFP4`, `max_model_len` 65,536, unit `tier-a-vllm` **MainPID 2306 since 05:51:50Z, not restarted** |
| Tier B / TTS / STT | `tier-b-vllm` 42210 (`Qwen/Qwen3.5-4B`), `tts-qwen3-vc` 202095, `stt-nemo-speech` 43533 — **none restarted, none touched** |
| the Pi | `10.0.0.43`, registered on session `reachy`; it spoke every reply of all three arms out loud and was cut off mid-sentence once by the preempt check |
| versions file | `bench/14/partD/00-versions.txt` |

Preconditions, all checked before the first arm: `pgrep -a pytest` **empty**,
`brain` **MainPID 1261260, NRestarts=0, ActiveEnterTimestamp 22:35:27Z** (Part
C's build — it predates the hold code, so the first arm's restart is the first
time the valve ever ran in service), `git status --porcelain` two lines (this
pass's own `bench/14/partD/` script edits, per the HEAD row above), and
`uv run python -c "import brain.app"` **OK**. The import guard was re-run and
recorded **before every one of the three restarts**.

**Arm order: off, on, yield** — exactly D.7's order, and for D.7's two reasons
(the control before the box has been asked to do anything unusual, and the
yield arm last so the state the brain is left in is Part F's).

#### D.9.2 The three restarts

`brain.service` only, three restarts, one per arm, by
`set_mind_knobs_and_restart.sh`'s two anchor `sed`s. Both knobs were **absent**
from the env file before this pass (code defaults), so the first arm appended
them: 104 lines before, **106 lines** ever since, mode `600`, owner `ryan`,
nothing else in it read, written or printed.

| # | arm | knobs | issued (UTC) | MainPID | `schema_version` | `/health` ok after | `/health.mind.hold` at the start |
|---|---|---|---|---|---|---|---|
| 1 | `appraiser-off` | `LOOP=0 YIELD=1` | 23:09:38Z | 1306708 | 7 | 2 s | `null` — with the loop off `mind` reports `enabled: false` and no hold block at all |
| 2 | `appraiser-on` | `LOOP=1 YIELD=0` | 23:18:19Z | 1333990 | 7 | 2 s | the full 16-key block, `enabled: false`, `active: false`, all counters 0 |
| 3 | `appraiser-yield` | `LOOP=1 YIELD=1` | 23:26:08Z | 1361515 | 7 | 4 s | the same block with **`enabled: true`** |

`NRestarts=0` throughout (systemd counts only unclean restarts) and no other
unit was restarted by anything in this pass. Restart 2 is the moment
`SpeechHold` first existed in a running brain; restart 3 the moment it was
first armed.

**The history block at each restart**, from `02-health-before.json` /
`03-health-after.json` — it matters because it is where D.9.6's defect lives:

| arm | before | after |
|---|---|---|
| `appraiser-off` | blocks 9 / ceiling 8, 14,478 tok, `summary_failures` 0 | blocks 9, 15,168 tok, **`summary_failures` 12**, `summary_in_flight` true |
| `appraiser-on` | blocks 9, 15,168 tok, `summary_failures` 0 | blocks 11, 15,737 tok, **11**, true |
| `appraiser-yield` | blocks 11, 15,953 tok, `summary_failures` 0 | blocks 11, 16,603 tok, **11**, true |

`layout: per_turn`, `max_blocks: 8`, `summaries: 0` and `summarised: 0` in every
row: the counter resets at each restart and the region is **above** its ceiling
in every arm because the summary that would collapse it never lands.

#### D.9.3 What each arm did

Each arm: knobs and restart, box snapshot, one `state.room_now` row (`people: 1,
unknowns: 0`, the floor gate's solo bypass) refreshed every 30 s by
`presence_keepalive.sh`, `/health.mind` before, the two 1 Hz samplers, ten turns
of `bench/10/mic_feed.py` on `bench/10/inputs.tsv` with `--drive-speak 0`,
`/health.mind` after, every background process stopped **by the pid in
`samplers.txt`**, then `pi_summary.py --ssh`, `arm_summary.py`, `pacing_rows.py`
and `yield_rows.py`. `mic_feed` exited **0** on all three and `pi_summary`
exited **0** on all three. All thirty turns reached `FINAL`; the gate trace was
`presence:present rest:awake floor:solo` on every one, so the Tier B floor
classifier was never called and the arms sit against task 13 addendum check 1's
baseline, as `presence_row.py`'s header intends.

**Three things ran during the arms that are part of the measurement and were
not suppressed**, per the brief:

1. **The Tier A appraisals themselves** (priority 1) in the two loop arms —
   counted in D.9.5.
2. **The mind's Tier B intent extractor** (`consumer = mind.intent`) — **26
   calls in `appraiser-on`, 10 in `appraiser-yield`, 0 in the control**. This
   retires D.8's "the `mind_residents` intent hold is untested live": the
   mining cursor has moved and the call is now made in production.
3. **The history summariser** (D.9.6), identically in all three arms.

**No delivery run fired in any of the three arms** (`runs` rows with
`admission_priority = 15`: none), and **no run in any arm was `ABORTED`**, so
nothing preempted anything until the wire check in D.9.8. `proposals_made` was
0 in every arm — the appraiser's verdicts were `hold`, `note` and `feel`, never
an act, so the proposer never spooled anything.

**One harness shape worth naming, because it is in all three arms and it is not
the mind's doing.** Some utterances produce **two** runs: the STT's partial
commits an early turn, then the final transcript submits a second, which the
engine admits with `admission:queued` behind the first. Thirteen runs for ten
utterances in the control, thirteen in `appraiser-on`, eleven in
`appraiser-yield`. `pi_summary.py` marks the extra ones "in chain: no". They are
excluded from D.9.4's underrun and chunk totals, which `pi_summary.py` reports
"over the 10 joined turns", and from the per-turn chain percentiles (they have no
end-of-speech anchor). They are real audio the robot played: counting all
thirteen Pi rows takes the control's underruns from 33 to 43.

#### D.9.4 The three-arm table

p50 / p90 nearest rank. First audio, first clause and the token columns are
`arm_summary.py`'s (`arm-summary.md`); the underrun and chunk totals are
`pi_summary.py`'s joined Pi rows; the rest is `arm-extras.md` and
`yield-rows.md`.

| | **`appraiser-off`** (control) | **`appraiser-on`** (loop, no yield) | **`appraiser-yield`** (loop + yield) |
|---|---|---|---|
| knobs | `LOOP=0 YIELD=1` | `LOOP=1 YIELD=0` | `LOOP=1 YIELD=1` |
| turns / reached FINAL | 10 / 10 | 10 / 10 | 10 / 10 |
| **eos → first audio p50** | **8.023 s** | **9.753 s** | **6.412 s** |
| eos → first audio p90 | 11.942 s | 13.563 s | 10.964 s |
| eos → first audio min / max | 3.993 / 11.942 s | 5.120 / 13.563 s | 4.118 / 10.964 s |
| **first clause → first audio p50** | **3.701 s** | **4.739 s** | **3.704 s** |
| first clause → first audio p90 (clean turns) | 3.718 s | 7.805 s | 5.006 s |
| eos → first TTS request p50 | 3.521 s | 4.623 s | 3.167 s |
| send → first delta (TTFT) p50 | 3.095 s | 2.809 s | 2.207 s |
| eos → final p50 | 0.397 s | 0.408 s | 0.407 s |
| **underruns, total** | **33** | **33** | **42** |
| chunks the Pi played, total | 3,794 | 5,314 | 5,296 |
| **underruns per 100 chunks** | **0.87** | **0.62** | **0.79** |
| `behind_ms` total / as % of reply wall (p50) | 154,530 / 76.6 % | 214,735 / 77.0 % | 216,365 / 79.0 % |
| **Tier A tok/s while TTS runs** (per model call, `yield-rows.md`) | 5.7 (n=28) | 5.3 (n=39) | **6.2** (n=21) |
| Tier A tok/s **not** under TTS (per call) | — (n=7, none with a decode span) | 8.7 (n=14) | 9.7 (n=18) |
| Tier A tok/s while TTS runs (per turn, `arm-summary.md`) | 2.67 | 1.93 | 3.30 |
| **appraisals: ticks** | — (loop stopped) | 43 | 11 |
| **appraised (ran)** | 0 | **13** | **8** |
| deduped / absent / unreachable | — | 28 / 0 / 2 | 3 / 0 / 0 |
| `counters.held` (handler) | — | 0 | 0 |
| **`hold.held_count` (scheduler fires refused)** | — | **0** | **66** |
| `hold.held_by` | — | `{}` | `{"mind_appraise": 33, "mind_residents:intents": 33}` |
| `hold.holds` / `releases` / `expiries` | — | 0 / 0 / 0 | **11 / 11 / 0** |
| `hold.total_hold_s` / `last_release` | — | 0.0 / — | **313.2 s** / `audio.end` |
| `source='appraiser'` ledger rows | 0 | 15 | 8 |
| **Tier A appraiser calls under TTS** | **0 of 0** | **12 of 15** | **0 of 8** |
| appraiser call wall ms p50 / max | — | 8,471 / 10,002 | 6,408 / 7,655 |
| appraiser calls that timed out (10 s) | — | **2** | 0 |
| Tier B `mind.intent` calls / of those under TTS | 0 / 0 | 26 / 12 | 10 / **2** |
| delivery runs (priority 15) | none | none | none |
| ABORTED runs | none | none | none |
| **GPU power p50 / p90 / max** | 35.83 / 47.04 / 79.99 W | 36.50 / 44.94 / 80.10 W | 36.54 / 46.56 / 78.16 W |
| GPU util p50 / p90 | 96 / 96 % | 96 / 96 % | 96 / 96 % |
| **`/metrics` running / waiting max** | 2 / 1 | 3 / 0 | 3 / 0 |
| **`tier-a` journal ERROR / Traceback lines** | **0** | **0** | **0** |
| prompt / cached tokens per turn (p50) | 31,729 / 31,360 | 33,445 / 32,928 | 33,742 / 32,928 |
| recall total ms p50 / over deadline | 31.3 / none | 30.4 / none | 33.7 / none |

Two numbers in that table need their arithmetic said out loud.

**"Tier A decode while TTS runs" is reported twice because the two available
definitions disagree by design.** `yield_rows.py` computes it *per model call*
as `completion_tokens / ((total_ms - ttft_ms) / 1000)` and calls a call "under
TTS" when its decode span overlaps a `turn_marks` `first_audio..last_audio`
window; `arm_summary.py` computes it *per turn* over the reply's own audio.
Both are in the table. The per-call figure is the one that answers 6.1 (it can
see the appraiser's calls at all), and on it the yield arm is the fastest of the
three under TTS and the fastest of the three off it.

**The appraiser's own tok/s cannot be computed, and this is a property of the
call and not a gap in the measurement.** `mind_appraise` uses the gateway's
non-streaming `complete_json`, whose ledger row has `ttft_ms == total_ms` to
within tens of microseconds, so the decode-rate denominator is ~0 and
`yield-rows.md` prints `-` in every appraiser cell. The number that exists is
the call's **wall time**, which is in the table and in `arm-extras.md`
(`bench/14/partD/arm_extras.py`, D.9.7). It is a large number: with the rule
off, an appraiser call took **8.47 s at p50 and hit its own 10 s timeout twice**
while a reply was being spoken.

#### D.9.5 Appraisals ran and appraisals held, and why the tick counts differ

`appraiser-on` ticked **43** times in 7½ minutes and `appraiser-yield` **11**
times in the same span, which looks wrong until the valve is read: a held
ambient fire is refused at `Scheduler.run_job` (`scheduler.py:309`) **before the
handler runs**, so it never becomes a tick. The two counters therefore measure
different halves of the same total, and the sum is the one to compare:
`appraiser-on` 43 fires that all ran; `appraiser-yield` 11 that ran plus 33 that
the scheduler refused = 44. The cadence is the same; the rule moved 33 of them
out of the way of speech.

`counters.held` — the handler-side counter — is **0 in both loop arms**, and
that is correct rather than a bug: the scheduler stops the fire first, so the
handler's own check never gets a chance to. `held_by` is the only record of a
refused fire, exactly as D.4 said it would be, because every ambient job is
`quiet` and writes no ledger row.

The two sources agree on what ran. `appraiser-on`: 13 `appraised` + 2
`unreachable` = 15, and there are **15** `source='appraiser'` ledger rows and 15
`consumer='appraiser'` gateway rows. `appraiser-yield`: 8 `appraised` + 0
`unreachable` = 8, and **8** of each. `absent` was **0** in both arms, so the
presence row held for the whole of both — the keepalive did its job and no arm
crossed a freshness boundary.

The gap between appraisals, from the ledger rows: `appraiser-on` p50 **30.3 s**
(max 51.4), `appraiser-yield` p50 **49.8 s** (max 109.8), against a job cadence
of 10 s. The first is the dedupe; the second is the dedupe **plus** the hold,
and 109.8 s is one 58 s reply with a hold either side of it.

**And the row the rule is actually about**: `yield-rows.md`'s "Tier A, the
appraiser under TTS" is **11 calls in `appraiser-on`** (12 by `arm_extras.py`'s
wall-span overlap, which counts a call that started before audio and ended
during it) and **0 calls, empty, in `appraiser-yield`**. D.7 predicted that row
would be empty in the yield arm. It is.

The intent extractor is the imperfect case and is recorded as such: **2 of its
10 Tier B calls in `appraiser-yield` overlapped audio**. Both are straddles — a
call that was already in flight when the first token of a reply took the hold.
The valve is checked at the fire and before the call, never mid-call, so an
in-flight ambient call is not aborted by the hold. That is the design (D.1: "a
hold that is never cleared is worse than a hold that is never taken" — nothing
in it cancels work already started), and it is now measured: the leak is two
Tier B calls of ~5 s each per arm, and zero Tier A calls.

#### D.9.6 Two defects the arms surfaced, neither of them the yield rule's

**D-D1. The history summariser on `reachy` never completed inside an arm.** (It
completed twice in the gaps *between* arms, 23:17:36Z and 23:36:01Z, each taking
29.7-29.8 s of its 30 s deadline; D.10.2 reads the second one. Neither was known
to this pass, which is why it wrote "never".) In every arm,
a Tier A `complete_json` at **priority 1** with `consumer = history_summary` was
issued roughly every 30 s and **every single one died `DeadlineExceeded` at its
30 s deadline**: 12 calls in `appraiser-off`, 11 in `appraiser-on`, 11 in
`appraiser-yield`, **34 of 34 failed**, and all 34 overlapped audio going out.
`/health.history` corroborates it from the other side: `summaries: 0`,
`summarised: 0`, `summary_failures` climbing to 11–12 within each seven-minute
arm, `summary_in_flight: true` at the end of all three, and `blocks` sitting at
**9 then 11 against a `max_blocks` of 8** because the collapse that would bring
it under the ceiling never happens. Consequences, in order of how much they
matter here: (a) the robot's transcript region is permanently over its ceiling
and grew from 14,478 to 16,603 tokens across the three arms, which is why the
arms' cached prompt grew 31,360 → 32,928 between arm 1 and arm 3; (b) there is a
**permanent second ambient Tier A consumer** on this box, identical in all three
arms, which is a confound the yield comparison carries equally and cannot
remove — `history_summary` is not in `AMBIENT_JOBS` and the hold does not touch
it; (c) 34 requests × 30 s of a queue slot were spent for nothing.
**Not diagnosed here** — this pass may not change code, and the brief's arms are
the measurement. It wants its own investigation: the obvious hypotheses are that
a priority-1 request is starved indefinitely by the turn traffic at priority
100, or that the summary prompt at 16 k tokens simply does not finish in 30 s.
Evidence: `bench/14/partD/runs/*/arm-extras.md` (the `history_summary` table)
and the `03-health-after.json` history blocks.

**D-D2. `/health.mind.last_appraisal.tier` reports the appraisal's `suggest`,
not the tier.** The live value at the end of this pass is
`{"tier": "hold", "drive": "curiosity", "salience": 2, ...}`, and `hold` is not
a tier — it is one of the three `suggest` verdicts (`hold`, `note`, `feel`) the
appraiser returns. The `state` row it is read from,
`mind.appraisal`, carries a top-level `"tier": "hold"` beside
`"appraisal": {"suggest": "hold", ...}`, so the wrong value is written at the
source and `loop.py:616` faithfully surfaces it. The `ledger` rows are
**correct** (`tier: a` on all 23 rows across the two loop arms), so nothing that
reads the ledger is affected; it is the health key alone. Cosmetic, one line,
**not fixed here** — this pass changes no code.

#### D.9.7 The scripts, and the two changes made to them

D.7's procedure was run as written. Two changes were made under
`bench/14/partD/`, both recorded here and neither touching the brain:

1. **`run_arm.sh`** (line 48 then, line 55 at HEAD after D.10 inserted the
   `-recheck` names above it), `OUT="$REPO/bench/14/partD/$ARM"` →
   `OUT="$REPO/bench/14/partD/runs/$ARM"`, so the three arms sit under
   `runs/` and `preempt/` is its sibling. Nothing else in the script moved; every
   downstream script takes the directory as an argument.
2. **`bench/14/partD/arm_extras.py` is new**, written by this pass. `run_arm.sh`'s
   four tables give first audio at p50/**p95**, underruns per turn and the
   per-call decode split; the brief's table also asks for **p90**, **underruns
   per 100 chunks**, **GPU power p50**, **`/metrics` running/waiting max** and a
   **`tier-a` log ERROR check**, and none of those had a printer. It reads only
   files the arm already wrote plus a read-only `journalctl`; it starts nothing,
   restarts nothing and never opens the live store. It also prints the
   per-consumer wall-time tables that the appraiser's non-streaming call makes
   necessary (D.9.4).

`yield_rows.py`, `presence_row.py`, `presence_keepalive.sh`,
`set_mind_knobs_and_restart.sh` and `preempt_on_wire.py` ran unmodified and none
of them failed. Two small facts about `yield_rows.py` found in use and **left
alone** because they are readings rather than faults: its appraiser tok/s cells
are empty by construction (D.9.4), and its `--counters-only` output is all
`null` on the control arm because a brain with the loop off serves no `mind`
counters at all.

Every background process this pass started was stopped by the pid recorded for
it: the three arms' `samplers.txt` (gpu, metrics, presence keepalive) and
`bench/14/partD/preempt/presence.pid.txt` (pid 1388309). **No `pkill`, no
pattern, at any point.**

#### D.9.8 Preempt, on the wire

Run once, with `appraiser-yield`'s knobs still in place, at **23:34:29Z**, with
the presence keepalive restarted for it (pid 1388309, stopped by pid at
between the last keepalive write at 23:35:10Z and `99-final-state.txt` at
23:35:53Z; `02-presence-cleared.txt` records the clear but not its time).
`bench/14/partD/preempt/00-preempt-on-wire.txt` and `01-runs.txt`.

`preempt_on_wire.py` spooled one `ritual-beat` proposal, `p1a07912c939`, through
`deliver.spool`, and the loop's own idle push picked it up **within a second** —
no waiting, no retry, first attempt.

```
2234  23:34:29.669Z  r615745a42ef8  PENDING    15  gates:not-voice
2235  23:34:30.578Z  r615745a42ef8  STREAMING  15  gates:not-voice   ttft 909 ms
2236  23:34:31.952Z  r615745a42ef8  ABORTED    15  gates:not-voice   total 2282 ms
2237  23:34:31.953Z  rf6a7eef9c08c  PENDING   100  presence:present rest:awake floor:solo
2238  23:34:33.450Z  rf6a7eef9c08c  STREAMING 100  ...               ttft 1497 ms
2239  23:34:41.923Z  rf6a7eef9c08c  FINAL     100  ...               total 9969 ms
2240  23:34:49.672Z  r5a0a2b955112  PENDING    15  gates:not-voice
2241  23:34:51.911Z  r5a0a2b955112  STREAMING  15  gates:not-voice   ttft 2239 ms
2242  23:35:04.220Z  r5a0a2b955112  FINAL      15  gates:not-voice   total 14545 ms
```

The frames the `/robot` socket saw, in the millisecond the voice turn landed —
the abort and the new run's ack are the same instant:

```
t= 0.051  run_state         run=r615745a42ef8  state=aborted  reason='preempt'
t= 0.051  user_message_ack  run=rf6a7eef9c08c
t= 9.989  run_state         run=rf6a7eef9c08c  state=final    reason=''
```

The script's four checks, verbatim:

| # | check | result |
|---|---|---|
| 1 | a delivery run at priority 15 was in flight | **PASS** (`r615745a42ef8`) |
| 2 | it ended `ABORTED` with `reason: "preempt"` | **PASS** |
| 3 | the voice turn got a run of its own at priority 100 | **PASS** (`rf6a7eef9c08c`) |
| 4 | the proposal is unconsumed, same id | **PASS** (`p1a07912c939`) |

and then the half the unit tests could only assert: **17.7 s later
`r5a0a2b955112` re-delivered the same proposal and the spool row disappeared** —
"the spool row is gone: `p1a07912c939` was delivered and consumed. PASS".
`/health.mind` after: `proposals_delivered: 2, proposals_consumed: 1`. Delivered
twice, consumed once, which is precisely 5.4's "not lost, not duplicated".

**The robot spoke both halves**, as the brief expected: the Pi began the
proposal, was cut off mid-sentence, answered the voice turn, and eighteen
seconds later said the proposal again from the top. Nothing else reached it.

One thing worth recording that no test could have shown: **a delivery run's own
first token takes the speech hold.** During the re-delivery `/health.mind.hold`
read `active: true, reason: "first token of r5a0a2b955112"`, and it released on
`audio.end` when the Pi finished. The valve does not distinguish a spoken
proposal from a spoken reply, and it should not.

**The carried golden test now passes on the wire**, which is what Part D's
question asked for. `test_real_user_turn_preempts_lower_priority_run` was green
in D.6 against the fake engine; run ids `r615745a42ef8` and `rf6a7eef9c08c` are
the same rule in the running brain against the real one.

#### D.9.9 The sentence task 06's prediction asks for

**The prediction is that `appraiser-yield` matches the control. On first audio
it does better than match — it beats it — and on underruns the prediction does
not reproduce at all, because underruns on this box are not made of Tier A
contention.**

On first audio, `appraiser-yield` is **6.412 s** at p50 and **10.964 s** at p90,
against the control's **8.023 s / 11.942 s** and `appraiser-on`'s **9.753 s /
13.563 s**. The rule's arm is 1.61 s faster than the control at p50 and 3.34 s
faster than the arm without it; the ordering is yield < off < on at both
percentiles and on every one of eos → first TTS request, send → first delta and
first clause → first audio. On that measure the rule is doing what 6.1 says it
does, and rather more.

On underruns it is not. Per 100 chunks the three arms are **0.87 (off), 0.62
(on) and 0.79 (yield)** — a quarter of an underrun per hundred chunks apart,
with the *no-yield* arm nominally the best, which is not a ranking any story
about Tier A contention produces. Task 06's underruns came from the TTS engine's
`rtf_gen` exceeding 1 under load (113 engine-charged events, 52.9 s of gap), and
that is still where these come from: `behind_ms` is 77–79 % of the Pi's reply
wall in **all three** arms, including the control with no appraiser at all. The
appraiser is not what makes this robot stutter.

**The honest reading, with its caveats stated.** The first-audio ordering is
consistent across p50, p90 and three other spans, and it points the right way,
but it is **one run of ten turns per arm** and three things were not held
constant: the replies differ in length between arms (3,794 / 5,314 / 5,296
chunks), the cached prefix grew monotonically across the arms (31,360 → 32,928)
because D-D1's summariser never collapses the region, and D-D1 itself put an
identical uncontrolled Tier A load under all three. The direction of the two
biases is worth noting: the yield arm ran **last**, with the **largest** prefix
and the **most** history, and still had the fastest first audio, so the
confounds work against the result rather than for it. What this pass will claim
is the ordering and the mechanism behind it — 12 appraiser calls under TTS
became 0, and an 8.5 s priority-1 Tier A call stopped landing in the middle of
the reply — not the exact 1.6 s.

**Read D.10.6 item 3 before quoting the ordering.** The re-check arms, run
against a control that is no longer carrying twelve failing 30 s summary calls,
reverse it: control 2.254 s against yield 6.484 s at p50. The mechanism above
stands; "the yield arm is faster than the control" was an artifact of the
inflated control, and D.10.6 is the number to use.

#### D.9.10 The state the brain is left in

`bench/14/partD/99-final-state.txt`, 23:35:53Z.

* **`BRAIN_MIND_LOOP=1`, `BRAIN_MIND_YIELD=1`** — Part F's "the yield rule in
  the winning state", and here it is winning outright rather than by default:
  yield is better than `appraiser-on` on first audio *and* no worse than it on
  underruns in any way that separates the arms, so D.7's "set it off" condition
  (worse than `on` on first audio **and** underruns) does not arise.
* env file: **106 lines**, mode `600`, owner `ryan`; the two anchor greps are in
  the final-state file, and no other line was touched.
* `brain` **MainPID 1361515 since 23:26:08Z** (arm 3's restart), `NRestarts=0`,
  `/health` **ok**, `schema_version` **7**. The four engine units are on their
  pre-task starts and none was restarted.
* `/health.mind.hold` at the end: `enabled: true, active: false, holds 14,
  releases 14, expiries 0, total_hold_s 360.9, last_release "audio.end"`.
  **Fourteen holds, fourteen releases, no leak, `HOLD_MAX_S` never fired.**
* **The presence fixture was cleared** (`presence_row.py --clear`; the file
  records no time, so it is between 23:35:10Z and 23:35:53Z) and
  the keepalive stopped by pid. Ryan is absent and the row said he was not, so it
  is not left behind for an hour of Part F to act on. The closing `/health.mind`
  records `last_tick.state: "absent"` and carries no `why` key, so the string
  `"room row has no ts"` is the code's (`residents.py:121`, quoted in F.3.0) and
  not a reading from this artifact. The loop is idle; Part F writes its own row.
* `pgrep -a pytest` empty, `uv run python -c "import brain.app"` **OK**.

#### D.9.11 What D.8 said was unverified, and what it is now

| D.8 said | now |
|---|---|
| the three arms have not been run | **run**, D.9.4 |
| `preempt_on_wire.py` has not been run | **run and passed**, first attempt, D.9.8 |
| the hold has never been set on the running brain | **set 14 times, released 14, 0 expiries** |
| `presence_row.py` has not been written to the live store | **written**, 4 arms' worth, `absent: 0` throughout, then cleared |
| the SPA's added line is not rendered | still unverified — no browser was opened; `/api/health` serves the `mind` key |
| the `mind_residents` intent hold is untested live | **retired**: 26 Tier B `mind.intent` calls in `appraiser-on`, 10 in `appraiser-yield`, 33 fires held |
| `HOLD_MAX_S` has never expired outside its own test | still true, and now for a good reason: `expiries: 0` over 14 real holds |

#### D.9.12 Not verified by this pass

* **One run per arm.** No arm was repeated, so there is no drift bound of the
  kind Part E's two baselines give, and the first-audio ordering rests on ten
  turns a side.
* **D-D1 is recorded, not diagnosed.** Why a priority-1 30 s Tier A call never
  completes on this box is open, and it was an uncontrolled load under all three
  arms.
* **`make test` was not run** (the brief forbids it) and **no code was changed**,
  so D-D1 and D-D2 are results, not fixes.
* **No console/SPA rendering was checked** — the hold's three surfaces were read
  as JSON only.
* **The scene gist and enrichment** still do not exist, so `AMBIENT_JOBS` was
  exercised on its two real members only.
* **Nothing was measured with `--people 2`**, so the floor classifier's Tier B
  call is absent from all three arms by design; the arms speak to the solo-bypass
  topology and no other.

### D.10 Fixes D-D1 and D-D2, and the two re-check arms

D.9's two defects, fixed and re-measured on 2026-09-07 **00:05–00:22 UTC** by
this pass. Raw: `bench/14/fixes/`, `bench/14/partD/runs/appraiser-off-recheck/`,
`bench/14/partD/runs/appraiser-yield-recheck/`.

**The answer in one paragraph.** D-D1 was never a starvation problem: the
summary call's wall time is **decode**, and 384 output tokens at the
**8.5–10.5 tok/s** every completed summary on this box has measured is 37–45 s,
which no 30 s deadline can cover — and the region it summarised had grown to
**16,590 prompt tokens**, another ~8 s of cold prefill on top. The call now
sizes its own deadline from its own input and output (a floor plus two measured
per-token allowances), caps the output at 256 tokens with thinking off, folds
in **the oldest half** of the region rather than all of it, runs one at a time
per process, backs a failure off 60 s → 10 min instead of retrying at the next
turn, is **persisted** so a restart adopts it, and **yields to speech** — which
is now a property of every Tier A call at priority 1 or worse, enforced at the
gateway rather than at the job, because the summariser is not a job. On the
robot it went from 34 failures in 34 attempts to **five completions in five
attempts** (D.10.5), the three taken during the arms costing 23.8 s / 19.6 s /
20.2 s of 65.6 / 64.1 / 63.7 s deadlines, and the
region collapsed 8 blocks → 3 with `dropped: 0`. D-D2 is one line: the `state`
row now carries `tier` (the tier the call ran on) and `route` (the verdict), and
`/health.mind.last_appraisal.tier` reads **`a`** where it read `hold`.

#### D.10.1 Where, when, and on what

| | |
|---|---|
| box | `gx10-1`, 2026-09-07 **00:05–00:22 UTC** |
| HEAD | `69c6cbf` (was `9715968` before the rebase) "Task 15 Part D step 0: brain rebound to loopback and Wi-Fi, robot on 10.0.0.44", with this pass's working tree on top (`bench/14/fixes/00-versions.txt` has `git status`) |
| kernel / OS | `Linux 6.17.0-1032-nvidia aarch64`, Ubuntu 24.04.4 LTS |
| GPU / driver | NVIDIA GB10, `580.173.02` |
| uv / python | `uv 0.12.9`, Python 3.12.14 — never the system python |
| Tier A / B / TTS / STT | `tier-a-vllm`, `tier-b-vllm`, `tts-qwen3-vc`, `stt-nemo-speech` — **none restarted, none touched** |
| the Pi | `10.0.0.43`, session `reachy`, spoke every reply of both re-check arms |
| **the network** | **`10.0.0.42` was removed between D.9 and this pass.** The brain is bound `127.0.0.1,10.0.0.44` and the robot reaches it over **Wi-Fi** (`REACHYD_URL` / `CORTEX_WS_URL` on `ws://10.0.0.44`, sockets up 23:57:35Z and 23:57:57Z, `bench/15/step0/`). Tasks 07 and 09 measured 88 ms from the robot on the Wi-Fi path against 3 ms wired, so **every number in D.10.6 carries a link change D.9's numbers do not**, in the same direction for both arms. |

**Three restarts, `brain.service` only**, each behind
`uv run python -c "import brain.app"` (`bench/14/fixes/01-import-check.txt`):

| # | at (UTC) | MainPID | knobs | schema | `/health` ok | why |
|---|---|---|---|---|---|---|
| 1 | 00:05:21Z | 1433264 | `LOOP=0 YIELD=1` | 7 | 2 s | the fix, on the control arm's knobs |
| 2 | 00:09:59Z | 1435702 | `LOOP=0 YIELD=1` | 7 | 4 s | the summary self-retry (D.10.4, item 7) |
| 3 | 00:18:17Z | 1449528 | `LOOP=1 YIELD=1` | 7 | 2 s | the yield re-check arm, and the state Part F inherits |

`NRestarts=0` throughout. The env file was touched on its two anchor lines only
(`BRAIN_MIND_LOOP`, `BRAIN_MIND_YIELD`), by `set_mind_knobs_and_restart.sh`, and
is `600 ryan` after as before.

**One restart in this window was not this pass's**: another session restarted
the brain at **23:56:07Z** (MainPID 1429060) while re-binding it to the new
address, and the tree it loaded was this pass's, mid-edit. That start therefore
ran an intermediate form of the fix and produced the first live completion of
the summary call **under the fix** (D.10.5). It is not the first completion on
`reachy`: two calls squeaked in under the old code at 23:17:36Z and 23:36:01Z,
each spending 29.7-29.8 s of a 30 s deadline (D.10.2). It is recorded as what it
is — an uncontrolled load of a half-finished tree — and every number this pass
claims for the fix is from restart 1 or later.

#### D.10.2 D-D1 diagnosed: it is the decode, and the deadline never covered it

The evidence is one row. Of the **40** `history_summary` calls between 23:10:26Z
and 23:36:01Z (D.9's 34 are the ones inside the three arm windows), **thirty-eight
died `DeadlineExceeded` and two came back** — 23:17:36.141Z (29,803 ms, 15,677
prompt / 14,112 cached / 307 completion) and 23:36:01.654Z, both in the gaps
between arms, neither inside one. The second is the row read below:

```
{"consumer": "history_summary", "tier": "a", "priority": 1, "deadline_s": 30.0,
 "ttft_ms": 29691.972, "total_ms": 29692.019, "prompt_tokens": 16590,
 "cached_tokens": 15680, "completion_tokens": 306, "finish_reason": "stop"}
```

Read it term by term, against the two rates this box has measured:

| term | number | where the rate comes from |
|---|---|---|
| prefill, **cold** | 16,590 uncached tokens × 0.48 ms = **8.0 s** | task 12's prefill rate |
| prefill, on that row | 16,590 − 15,680 cached = 910 × 0.48 ms = **0.44 s** | the failing attempts had warmed their own prompt |
| decode | 306 tokens / 29.25 s = **10.5 tok/s** | this row; E.2's three firings give 9.5, 9.4 and 8.5 tok/s |
| **the output bound** | 384 tokens ÷ 10.5 tok/s = **36.6 s** | `BRAIN_HISTORY_SUMMARY_MAX_TOKENS` before this pass |
| the deadline | **30.0 s** | `BRAIN_HISTORY_SUMMARY_DEADLINE_S` before this pass |

So the call could not have finished inside its deadline **whenever the model
used its budget**, and on the 544-turn, 11-block region its `gateway` row names
it did: the one that returned wrote
306 tokens and needed 29.7 s of the 30 available, with a *warm* prefill. Cold,
it needed 8 s more. E.2's probe fit only because a 16-turn region is summarised
in 208–273 tokens (24.6–28.8 s) — E.2.7 wrote "twenty-six to twenty-nine
seconds is a long call ... close enough to the 30 s default deadline to be worth
naming", and on the robot the same call is 30 % bigger than the probe's and the
margin was already gone.

**It is not thinking, and it is not starvation.** The call has always sent
`thinking=False`, which `_body` renders as
`chat_template_kwargs: {"enable_thinking": false}` (`brain/gateway/gateway.py`);
the completed row's 306 completion tokens with `finish_reason: "stop"` and no
reasoning confirms it on the wire. And a starved request does not return 306
tokens at the same 10 tok/s the appraiser and the turns get: what the priority-1
queue position costs is visible in D.10.6's arms as a slower decode under load
(4.9 tok/s under TTS against 6.9 off it), not as a request that never runs.

**What the retry made of it.** The failing call was re-made at the next terminal
turn, so the gap between attempts was the deadline plus a turn: p50 **33.3 s**,
min 29.7 s, max 98.1 s across those 40 calls. That is **20.0 minutes of Tier A
queue slot inside 25.6 minutes of wall** (1,199.6 s of `total_ms` over a
1,535.6 s span), spent on a call that could not
succeed, at priority 1 alongside every spoken reply — and `summary_failures`
climbing 0 → 12 per arm was the only thing on `/health` that said so.

#### D.10.3 The yield rule's final form: it is about the call, not the caller

The planning session's instruction, verbatim: "the yield hold is not the
appraiser's alone; it applies to every priority-1 model call the scheduler
issues to Tier A ... as one scheduler-level hold from the first streamed token
to the last audio chunk, with the floor classifier on Tier B exempt."

**Built as a check at the gateway, not as a bigger registry, and the reason is
D-D1 itself.** `Scheduler.run_job` holds the jobs the scheduler fires; the
history summariser is fired by a `turns` **store view hook**
(`Brain._on_turn_row`), so it is not a job, has no name in `AMBIENT_JOBS`, and
was never going to be held by anything that gates job fires — which is exactly
what D.9 measured, 34 times. Adding it to a registry would have fixed this one
consumer. Keying on the two fields the contract already defines — `tier` and
`priority` — fixes every consumer, including the ones 6.1 names that do not
exist yet:

* `ModelGateway._check_ambient_hold` (`brain/src/brain/gateway/gateway.py:299`,
  called at `:355` for `stream_turn` and `:536` for `_post`) refuses a request
  with `tier == "a"` and `priority >= AMBIENT_PRIORITY` (=1, `gateway.py:67`)
  while the hold is up, raising `AmbientHeld`
  (`brain/src/brain/gateway/errors.py:75`) **before anything is sent** — no
  engine slot, no `model_gateway` row, and `hold.held_by["gateway:<consumer>"]`
  counts the refusal.
* `Brain._lifespan` installs the scheduler's own `SpeechHold` on the gateway the
  moment the scheduler exists (`brain/src/brain/app.py:1012`), so it is one
  object and `/health.mind.hold`, `/health.scheduler.hold` and the gateway's
  gate are the same counters.
* **The turn path cannot be held**: every turn-path call is `priority=0`
  (`RunEngine`, `deep_think`, the camera tool, recall, the prefix warm).
* **Tier B is exempt structurally**: the floor classifier is `priority=1` on
  tier `b` (`brain/turn/gates.py:208`), so it is not on the branch. There is no
  list it could be left off, which is the property D.1 wanted and did not have.
* The summariser also asks the valve itself before it claims the region
  (`Brain._speech_held`, `app.py:1974`), so a deferred summary costs nothing at
  all; the gateway check is the backstop that catches the race.

Recorded as the rule's final form in `docs/rules/brain-core.md` section 10 ("The
yield rule in its final form") and in `REWRITE-PLAN.md` 6.1's yield bullet.
Tests: `tests/rules/test_yield.py` section 5b — a priority-1 Tier A call is held
whoever issues it (`history_summary` and `appraiser` both), the floor
classifier's Tier B call is not, the turn path is not, and a gateway with no
valve installed is the class this project has always had.

#### D.10.4 The nine changes, with lines

| # | what | where |
|---|---|---|
| 1 | the deadline is **sized from the call**: floor + 0.6 ms per input token + 0.13 s per output token, all three knobs | `brain/src/brain/context/history.py:436` (`summary_deadline_s`), constants at `:321`; used at `brain/src/brain/app.py:1762` (`summarise_history`) |
| 2 | the output is capped at **256** tokens and the summary asks for **10** lines; `thinking=False` asserted in the test, not only in the code | `history.py:298-299`, `app.py` in the `CompletionRequest` |
| 3 | one summary folds in **the oldest half**, cut on a run boundary, with any existing summary carried at the front of the text | `history.py:941` (`summary_split`), `:961` (`begin_summary`) |
| 4 | **one call in flight per process**, not per region | `Brain._summary_session`, checked at the top of `summarise_history` |
| 5 | a failure **backs off** 60 s → 10 min (×2, the integrations' shape); a deferral does not | `history.py:1042` (`fail_summary`), `:1066` (`defer_summary`), `:833` (`may_summarise`) |
| 6 | the summary is **persisted** to `state.history.summary.<session>` and adopted at the next start, moving `last_row_id` past the turns it covers | `app.py:2029` (`_persist_summary`), `history.py:1287` (`summary_row`), `:1304` / `:1080` (`adopt_summary`); shape in `docs/contracts/store.md` |
| 7 | a summary that was **deferred or failed comes back on its own**, and a region that is already over its ceiling at a **restart** arms one after the startup seal | `app.py:1991` (`_arm_summary_retry`), armed at `app.py:1218` (startup) and from `per_turn_seal` |
| 8 | the call **yields to speech** — D.10.3 | `gateway.py:299`, `app.py:1974` |
| 9 | the ledger row and `/health.history` carry `input_tokens`, `deadline_s`, `kept`, `summary_upto`, `summary_backoff_s`, `summary_retry_at`, `summary_deferred` | `history.py` (`HistorySummary`, `health`) |

Item 7 was added **after** restart 1 measured the gap: at 00:07 the region hit
its ceiling on the last turn of the trigger run, the summariser deferred twice
because the robot was still speaking, and then nothing re-asked — `needs_summary`
is only ever consulted after a seal, so a region that reaches its ceiling on the
last turn of a conversation would wait for the next person to speak. That is
`bench/14/fixes/04-health-after-trigger.txt` (`blocks: 8`, `summary_deferred: 2`,
`summary_in_flight: false`), and restart 2 is the fix for it.

#### D.10.5 The summary on the robot, live

**Five attempts, five completions**, and four of them are on the final code.
`bench/14/fixes/06-summary-live.txt` carries the 00:12:56 call only — the
brain-side ledger query in it raised a `TypeError` after the first row — so the
other four are read from the two `-recheck` arms' `store-snapshot.sqlite` and
`03-health-after.json`. All five are in the `model_gateway` ledger
(the call) and the `gateway` ledger (the brain's own row).

| | intermediate tree | after restart 2 | in the control arm | between the arms | in the yield arm |
|---|---|---|---|---|---|
| at (UTC) | 23:56:37 | **00:12:56** | **00:15:58** | 00:17:12 | **00:20:41** |
| deadline sent | 69.2 s | **65.6 s** | 64.1 s | 63.9 s | 63.7 s |
| wall | 25.9 s | **23.8 s** | **19.6 s** | 15.1 s | **20.2 s** |
| prompt tokens | 9,886 | **4,624** | 1,991 | 1,669 | 1,133 |
| completion tokens | 247 | **237** | 173 | 156 | 156 |
| finish / error | stop / none | stop / none | stop / none | stop / none | stop / none |
| turns folded / kept | 272 / 12 | **142 / 142** | 76 / 76 | 44 / 44 | 30 / 28 |
| blocks before | 12 | **8** | 8 | 8 | 8 |
| chars out | 1,066 | 1,004 | 705 | 623 | 623 |
| `dropped` | 0 | **0** | 0 | 0 | 0 |

Against D.9's 34 of 34 at `DeadlineExceeded`, that is **five attempts, five
completions**, and the wall time is now 24–36 % of the deadline it was given
rather than 100 % of it. The 00:12:56 call is the one to read: it was **deferred
once** first (`summary_deferred: 1`) because the reply to the turn that filled
the region was still being spoken, then fired between turns and took 23.8 s of
a 65.6 s deadline. Its log line, verbatim:

```
history: session reachy summarised -- the oldest 142 of 284 turn(s) in 8
block(s) -> one block of 1004 char(s), 4624 prompt / 237 completion token(s),
23791 ms of a 66 s deadline; it wrote: Ryan recites literary fragments
repeatedly, including "Mother dear father," "Why should I rust," and "He is
supposed to sign all the cheques." | Reachy identifies the line "In the
silence, their dark fire kindled the dusk into a tawny glow" as from Sylvia
Plath's "The Beekeeper's Daughter." | Ryan asks...
```

**The persistence, measured twice.** At restart 1 and again at restart 2 the log
says `history: session reachy adopted the persisted summary (272 turn(s) up to
row 525, 1066 char(s))`, and `/health.history` came up with `summarised: 272`,
`summary_upto: 525`, `summaries: 0` — the region was rebuilt with the summary in
place and the 272 turns it covers were never replayed. Under E.2's code the same
restart would have rebuilt a nine-block region and started the failing-call
cycle again, which is what every restart in D.9 did.

**The fold converges, which is the whole point of (b).** Each summary folds the
oldest half, so the next one is cheaper rather than more expensive: the four
calls carried **4,624 → 1,991 → 1,669 → 1,133** prompt tokens and folded
**142 → 76 → 44 → 30** entries, against the one number D-D1 died on, 16,590.
The region ends at 38 turns in 6 blocks with a 623-char summary block in front
of them.

#### D.10.6 The two re-check arms

Both arms are ten harness turns of `bench/10/mic_feed.py` on `bench/10/inputs.tsv`
with `--drive-speak 0` and the 30 s presence keepalive, exactly as D.9's, run by
`bench/14/partD/run_arm.sh` (D.10 added the three `-recheck` arm names and
`SKIP_RESTART=1`, which is how the control ran on restart 1's knobs without
spending a restart of its own). **D.9's three arms stay as they are: they are the
record of the defect.**

| | **D.9 `appraiser-off`** | **D.10 `appraiser-off-recheck`** | **D.9 `appraiser-yield`** | **D.10 `appraiser-yield-recheck`** |
|---|---|---|---|---|
| knobs | `LOOP=0 YIELD=1` | `LOOP=0 YIELD=1` | `LOOP=1 YIELD=1` | `LOOP=1 YIELD=1` |
| link to the robot | wired, 3 ms | **Wi-Fi, 88 ms** | wired | **Wi-Fi** |
| turns / reached FINAL | 10 / 10 | 10 / 10 | 10 / 10 | 10 / 10 |
| **eos → first audio p50** | 8.023 s | **2.254 s** | 6.412 s | **6.484 s** |
| eos → first audio p90 | 11.942 s | 14.997 s | 10.964 s | 10.283 s |
| eos → first audio min / max | 3.993 / 11.942 s | 1.287 / 14.997 s | 4.118 / 10.964 s | 3.625 / 10.283 s |
| first clause → first audio p50 | 3.701 s | **1.145 s** | 3.704 s | 3.751 s |
| eos → first TTS request p50 | 3.521 s | 1.135 s | 3.167 s | 2.935 s |
| send → first delta (TTFT) p50 | 3.095 s | 0.424 s | 2.207 s | 1.882 s |
| underruns / chunks | 33 / 3,794 | **8 / 1,144** | 42 / 5,296 | **12 / 742** |
| **underruns per 100 chunks** | 0.87 | **0.70** | 0.79 | **1.62** |
| **`history_summary` calls / failed** | **12 / 12** | **1 / 0** | **11 / 11** | **1 / 0** |
| `history_summary` wall p50 | 30,001 ms | 19,630 ms | 30,002 ms | 20,167 ms |
| appraiser calls / of those failed | — | — | 8 / 0 | 11 / 4 (10 s timeout) |
| appraiser under TTS (decode span) | — | — | 0 | 2 (both straddles) |
| `hold.holds` / `releases` / `expiries` | — | — | 11 / 11 / 0 | 24 / 24 / 0 |
| `hold.held_count` (fires refused) | — | — | 66 | 8 |
| `hold.held_by` | — | — | 33 + 33 | `{"mind_appraise": 4, "mind_residents:intents": 4}` |
| `mind.intent` Tier B calls | 0 | 0 | 10 | 28 |
| GPU power p50 / max | 35.83 / 79.99 W | 32.85 / 79.50 W | 36.54 / 78.16 W | 35.90 / 75.56 W |
| `/metrics` running / waiting max | 2 / 1 | 2 / 0 | 3 / 0 | 3 / 1 |
| `tier-a` journal ERROR / Traceback | 0 | 0 | 0 | 0 |

**The one thing that must be said before any of those numbers is used.** In both
re-check arms the robot answered **"I hear you."** to eight of ten turns (the
count was written as nine; joining each arm's ten run ids to its `pi-journal.txt`
gives 8 and 8 — `appraiser-off-recheck`'s tenth is `'...'` and
`appraiser-yield-recheck`'s other two are "Dust this time…" and "And what did
they say she was like?"), where in
D.9 it answered in full sentences (2.1–17.3 s of PCM a turn in the control and
up to 24.2 s in `appraiser-yield`, against 1.2–1.5 s here;
1,144 and 742 chunks against 3,794 and 5,296). The reply collapsed to a stock
line partway through the trigger run and stayed there for both arms — the region
now opens with a summary that says *"Ryan repeatedly recites literary fragments"*
and continues with a hundred-odd verbatim turns of the same LibriSpeech
non-sequiturs, several of which are already "I hear you", and the model settled
into it. **So the two re-check arms are comparable with each other and are not
like-for-like with D.9 or with task 13's addendum**: a three-word reply is one
clause, and first audio on it is TTFT plus a very short TTS render. The control's
**2.254 s** against task 13 addendum check 1's **3.338 s** and D.9's **8.023 s**
should be read as "the failing summariser is gone and the reply was short", not
as a 3.6× speed-up of the turn path. The reply collapse is D.10.8's first item;
it is a prompt-content finding, not a latency one, and it is new here.

What the arms do say, cleanly:

1. **The uncontrolled priority-1 consumer is gone.** One summary call per arm
   instead of twelve and eleven, and it **completed** in both (19.6 s and 20.2 s)
   instead of holding a queue slot for 30 s and dying. The confound D.9.6 called
   "a permanent second ambient Tier A consumer ... which the yield comparison
   carries equally and cannot remove" is removed.
2. **The yield rule still holds what it is supposed to hold**, and now holds more
   of it: 24 holds / 24 releases / **0 expiries**, 8 ambient fires refused
   (4 `mind_appraise`, 4 `mind_residents:intents`). `held_by` has **no
   `gateway:` entries**, which is the interesting part: no ambient Tier A call
   was ever *attempted* while the hold was up, so the scheduler's gate caught
   every one of them first and the gateway's gate never had to fire. The two
   appraiser calls that overlap audio by decode span are both **straddles** —
   in flight when the first token of a reply took the hold — which is the
   documented behaviour (nothing is cancelled mid-call), and with the gateway
   gate installed a straddle is now the *only* way that row can be non-empty.
3. **The loop still costs first audio.** Control 2.254 s against yield 6.484 s
   at p50, on the same reply shape, same link, ten turns apiece: the inner voice
   is not free, and D.9's finding that the yield arm was *faster* than the
   control was an artifact of a control that was carrying twelve failing 30 s
   calls. That is exactly why the planning session asked for "a control that is
   not inflated".
4. **Underruns per 100 chunks are not a clean comparison here** (1.62 in the
   yield arm against 0.70) because the denominators are 742 and 1,144 chunks —
   a fifth of D.9's. Twelve underruns on 742 chunks is four more events than the
   control's eight on 1,144; on this reply length the metric is too coarse to
   separate the arms, and no conclusion is drawn from it.

Four of the eleven appraiser calls in the yield arm hit their own 10 s timeout
(`DeadlineExceeded`, `wall p50 9,031 ms`), which is the appraiser's own knob and
not this pass's: it is the same shape D.9 measured with the rule off (2 of 15),
and it is worth its own look now that the summariser is not competing.

#### D.10.7 D-D2: the tier is the tier

`route_effects.record_appraisal` wrote the routing verdict into a key called
`tier` on both rows. On the `ledger` row the mistake was invisible — the
telemetry splat that follows it carries `tier: "a"` and overwrote it, which is
why D.9 found the ledger correct — and on the `state` row telemetry is nested,
so nothing overwrote it and `/health.mind.last_appraisal.tier` reported `hold`.

Both rows now carry both names from their own sources
(`brain/src/brain/mind_loop/route_effects.py:536,547,550,563-564`), and
`/health.mind.last_appraisal` gained `route`
(`brain/src/brain/mind_loop/loop.py:620`). The live value after the yield arm,
`bench/14/fixes/07-final-health.json`:

```
"last_appraisal": {"at": "2026-09-07T00:21:48.166Z", "age_s": 46.7,
                   "tier": "a", "route": "hold", "why": "",
                   "salience": 2, "drive": "curiosity", "latency_ms": 5080}
```

The `route` ledger row's own `tier` (the `source='route'` rows written by
`apply`) is **not** touched: there `tier` is the route engine's own vocabulary
for the verdict and nothing reads it as a model tier. Test:
`tests/rules/test_mind_loop.py`, the whole-tick test and the unreachable-appraiser
test, which now assert `tier == "a"` and `route == "feel"` / `"hold"` on both the
health object and the `state` row.

#### D.10.8 The state the brain is left in, and the files

`bench/14/fixes/07-final-health.json`, 00:22Z, **MainPID 1449528**, knobs
`BRAIN_MIND_LOOP=1 BRAIN_MIND_YIELD=1` — Part F's, unchanged from D.9's closing
state — schema 7, status ok:

```
history (reachy): {"blocks": 6, "max_blocks": 8, "layout": "per_turn",
                   "turns": 38, "tokens": 510, "dropped": 0, "reseeds": 14,
                   "summaries": 1, "summarised": 564, "summary_upto": 1524,
                   "summary_chars": 623, "summary_failures": 0,
                   "summary_deferred": 0, "summary_backoff_s": 0.0}
mind.hold: 24 holds / 24 releases / 0 expiries, held_count 8, total 30.3 s
```

Files this pass wrote or changed:

```
brain/src/brain/context/history.py      the deadline, the oldest half, the backoff,
                                        the persisted summary, the new health keys
brain/src/brain/app.py                  the history hooks: the sized call, the hold check,
                                        one in flight, the state row, the self-retry
brain/src/brain/gateway/gateway.py      AMBIENT_PRIORITY and _check_ambient_hold
brain/src/brain/gateway/errors.py       AmbientHeld
brain/src/brain/gateway/__init__.py     the new name exported
brain/src/brain/context/__init__.py     the new names exported
brain/src/brain/mind_loop/route_effects.py  D-D2, both rows
brain/src/brain/mind_loop/loop.py       D-D2, /health.mind.last_appraisal.route
tests/rules/test_history.py             +8 tests (53 in the file)
tests/rules/test_yield.py               +4 tests, section 5b
tests/rules/test_mind_loop.py           D-D2's two assertions
deploy/brain.env.example                the five summary knobs and why each number is what it is
docs/contracts/store.md                 state.history.summary.<session>
docs/rules/brain-core.md                section 10's yield rule in its final form; section 8's six summary rules
REWRITE-PLAN.md                         6.1's yield bullet and history bullet
bench/14/partD/run_arm.sh               the `-recheck` arm names and SKIP_RESTART
bench/14/fixes/                         00-versions, 01-import-check, 02/05-restarts,
                                        03/04-health, 06-summary-live, 07-final-health,
                                        summary-trigger/ (the six turns that filled the region)
bench/14/partD/runs/appraiser-off-recheck/    the control re-check, D.9's file set
bench/14/partD/runs/appraiser-yield-recheck/  the yield re-check
```

**Tests.** `uv run pytest tests/rules/test_history.py tests/rules/test_mind_loop.py
tests/rules/test_context.py tests/test_prefix_warm.py tests/rules/test_yield.py -q`
→ **247 passed** (`pgrep -a pytest` empty before it; this selection's output was
not kept — `bench/14/fixes/` has the `make test` and `make lint` runs only).
Then one `make test` alone
at the end: **2,019 passed, 1 xfailed** in 37.6 s
(`bench/14/fixes/08-make-test.txt`). `make lint` → **All checks passed**
(`bench/14/fixes/09-make-lint.txt`).

#### D.10.9 Not verified by this pass

1. **The reply collapse to "I hear you."** It is recorded above and it is not
   explained: whether it is the summary's framing, the hundred-odd verbatim
   non-sequiturs under it, or the LibriSpeech corpus itself, no arm here
   separates them. It makes both re-check arms internally consistent and
   externally incomparable to D.9, and it is the first thing to reproduce with
   real speech.
2. **The Wi-Fi link.** Both arms ran on it and D.9's did not; nothing here
   isolates its share of the first-audio numbers. No transfer-shaped
   disturbance was seen (`/metrics waiting` max 1, `tier-a` journal clean), but
   the other session's 10 MB transfers were not running during either arm as
   far as this pass can tell, which is not the same as having checked.
3. **One run per arm**, as in D.9. No drift bound.
4. **A summary at the ceiling with a full-length reply population.** Every
   summary this pass measured folded a region of short turns; the 16,590-token
   case that failed 34 times is gone and cannot be re-run.
5. **The gateway gate has never fired in production.** `held_by` has no
   `gateway:` entry in either arm, because the scheduler's gate caught every
   ambient job first and the summariser's own pre-check caught the rest. It is
   proven by test, not by a live refusal.
6. **The four appraiser calls that hit their own 10 s timeout** in the yield
   re-check are unexplained here.
7. **`state.history.summary.<session>` across a day boundary** is asserted in a
   test (a row from another `boundary_seq` is not adopted) and has not happened
   live: this session has been inside boundary 154 throughout.
8. **The 04:00 rebuild** with the new adoption path has not run.

## Part E: the history ceiling

**The question, verbatim.** "The task 13 addendum found first-token time grows
with cached prefix size. Ten harness turns each at history ceilings of two,
four, six and eight blocks, same inputs, after enough turns to fill the region:
post-gate first-token time and cached tokens per arm. Set the default ceiling
to the largest value whose first-token cost is under 0.5 s over the no-history
baseline, and record the curve in the results and in 6.1's history bullet."

**The answer in one paragraph.** The ceiling is a much weaker latency lever
than the addendum's numbers implied, and the thing it was suspected of is not
what costs the time. A *cached* block of history costs **15-50 ms** of
first-token time (six paired contrasts, below). What costs the second is the
**one block of region the append-only design re-reads on every turn** — the
block the transcript is growing into, plus the filler behind it — and that is
paid at **every** ceiling, two included. So no history-on ceiling is within
0.5 s of the no-history baseline: the cheapest region that remembers anything
is already **+914 ms**. The bar was therefore applied to what the knob actually
controls — cost over that cheapest region — and **the default ceiling is now
four blocks** (`BRAIN_HISTORY_MAX_BLOCKS=4`), the largest value inside +0.5 s
of the two-block arm (+492 ms measured, +92 ms like for like). Four is also the
value `39b4bc3` set in the plan pending this measurement, so the plan text does
not move; the reason under it does.

### E.1 Where, when, and on what

| | |
|---|---|
| box | `gx10-1`, 2026-09-06 **21:18-22:01 UTC** (first bench stamp 21:21:15Z, last 22:00:56Z) |
| HEAD | `4c01dc9` "Mind rules extracted; 6.4 corrected; task 14 brief" |
| working tree | this pass edits three files (E.9); another session's task 14 Part A work (`mind/`, migration 0007, `schema.sql`, `docs/contracts/store.md`) appeared in the tree while this ran and is not this pass's |
| kernel / OS | `Linux 6.17.0-1032-nvidia aarch64`, Ubuntu 24.04.4 LTS |
| GPU / driver / CUDA | NVIDIA GB10, `580.173.02`, CUDA 13.0 V13.0.88 |
| uv / python | `uv 0.12.9`, Python 3.12.14 (never the system python) |
| Tier A | `tier-a` = `unsloth/Qwen3.8-27B-NVFP4`, `max_model_len` 65,536, block 1,568 (`/health.prefix_block`, source `metrics`), unit `tier-a-vllm` **MainPID 2306 since 05:51:50Z, not restarted in this pass** |
| the other three engine units | `tier-b-vllm` 42210, `tts-qwen3-vc` 202095, `stt-nemo-speech` 43533, all on their pre-task starts, **none restarted** |
| versions file | `bench/14/partE/00-versions.txt` |

Everything below is `brain.service` only. Seven restarts, one per arm plus the
closing one, each recorded in E.3.

### E.2 The design of the arms, and why it is the design

**The harness is `bench/13/history/measure.py`'s ten turns**, unchanged, and
identical for all six arms. `bench/10/inputs.tsv` is task 10's ten *WAV files*
for the spoken path, not text, so it cannot be the input to a text harness;
the ten in `measure.py` are the ones task 13 Part E and its addendum measured
the history on, and six of them cannot be answered without an earlier turn.

**Post-gate first-token time is read twice, and the difference matters.**

* `request1_ttft_ms` — the **first** Tier A request's own first token, from the
  `model_gateway` ledger. This is the prefill the question is about, and it is
  what the curve is read on.
* `runs.ttft_ms` — the run's first token, which starts after `GateStack.decide`
  has returned (`docs/results/13-addendum.md`: "`runs.ttft_ms` never contains
  the floor classifier") but belongs to whichever request first emitted text.
  On a turn that called a tool it therefore carries the *second* request's
  first token plus the tool's wall time. Both columns are reported; they agree
  to within 20 ms on 44 of the 51 single-request turns, and within 34 ms on all
  of them (the worst is ceiling 6 turn 1, 2,181.3 against 2,215).

**Single-request turns, confirmed.** `RunEngine._stream_once` takes the paced
or hold path only when `self._progress_for(run.session_id)` returns a
`SpeechProgress` — "a session with no `SpeechProgress` attached has no speaker
to pace against ... a text-only `/robot` turn". These are text turns on a probe
session, so `first_clause_hold` never engages and a turn is one request unless
the model calls a tool. Measured: **51 of the 60 measured turns made exactly
one request**, and every arm's steady rows are single-request.

**Nothing reached the robot.** Every turn of this pass went to
`ws://127.0.0.1:18792/robot?session=<arm>` on a session that is not `reachy`;
the Pi is registered on `reachy`, saw no frame of any of it, and nothing was
spoken. No `mic_feed`, no robot action, no tier/TTS/STT unit touched.

**One session per arm, primed to the ceiling.** A ceiling costs nothing until
the region is at it, so each arm has its own session (`ceiling-2` …
`ceiling-8`) built fresh inside that arm's process by
`bench/14/partE/prime.py`, which sends ~1,000-character user lines asking for a
one-word answer (≈250 tokens of transcript an exchange, a fraction of a second
of decode) until `/health.history` for **that** session reports
`blocks == ceiling` **and** `dropped > 0` — the region full at its ceiling with
at least one drop-oldest behind it, which is the state the ceiling rule
describes. `/health.history` reports `BRAIN_SESSION_ID`'s region at the top
level and every other session under `others`; both scripts read the probe's own
entry through `measure.region_of` (task 13's defect D-E5, already fixed there).

**The baseline is `BRAIN_HISTORY=0`.** A ceiling of 0 is not expressible:
`SessionHistory.__init__` and `Config.from_env` both clamp with `max(1, ...)`,
and a ceiling of **1** is degenerate rather than small — `drop_to_ceiling`'s
budget is `(max_blocks - 1) * block * 0.75 - head_words`, which at
`max_blocks=1` is negative, so the first ceiling reseal would drop the entire
transcript and seal a block of pure filler. So the smallest ceiling that
remembers anything is two, and the no-history baseline is the knob's `0`,
measured on the same ten inputs on its own session. It was run **first and
again last** to bound drift.

**Everything else held identical between arms**: `BRAIN_DECODE_PACING=first_clause_hold`
(request 1 40 tokens, abort on, hold 4.0 s, release `event`), gates
`presence/rest/floor = shadow`, silence hold on, 7 tools in 4 core families,
base prefix 15,680 tokens on a 1,568-token block, `BRAIN_HISTORY_RESEAL_MIN_S`
unset (30 s). The only two lines that moved between arms are `BRAIN_HISTORY`
and `BRAIN_HISTORY_MAX_BLOCKS`.

### E.3 The restarts, and the schema version at each

`bench/14/partE/set_history_and_restart.sh` is `bench/11/partF/set_knob_and_restart.sh`'s
mechanism extended to the two history knobs: `sed -i` on the `^BRAIN_HISTORY=`
and `^BRAIN_HISTORY_MAX_BLOCKS=` lines alone, appended if absent, and **no other
line of the 600-mode env file is read, written or printed**. Both keys were
absent before this task (`bench/14/partE/01-env-before.txt`, 101 lines, mode
600, owner `ryan`), so the first arm appended them and the file has been **103
lines** ever since; nothing else in it changed.

| # | arm | issued (UTC) | MainPID | `schema_version` | `/health` ok after | the startup warm |
|---|---|---|---|---|---|---|
| 1 | baseline, history off | 21:23:55Z | 1203333 | 6 | 1 s | 295 ms, prompt 15,887, cached 15,680 |
| 2 | ceiling 2 | 21:28:31Z | 1204381 | 6 | 4 s | 2,116 ms, prompt 30,190, cached 28,224 |
| 3 | ceiling 4 | 21:36:16Z | 1205961 | 6 | 3 s | 1,574 ms, prompt 30,620, cached 29,792 |
| 4 | ceiling 6 | 21:41:00Z | 1207309 | **7** | 2 s | 1,089 ms, prompt 30,620, cached 29,792 |
| 5 | ceiling 8 | 21:45:31Z | 1208412 | 7 | 2 s | 1,076 ms, prompt 30,665, cached 29,792 |
| 6 | baseline repeat | 21:52:01Z | 1218711 | 7 | 2 s | 387 ms, prompt 15,887, cached 15,680 |
| 7 | **the closing restart, ceiling 4** | 21:57:26Z | **1248548** | 7 | 2 s | 936 ms, prompt 30,665, cached 29,792 |

Each restart loads the working tree, which two other sessions were editing
(`brain/src/brain/context/`, `app.py`, `scheduler/`, `prompts/`, `mind/`)
while this ran. All seven starts came up `ok` in 1-4 s with the same seven
tools and the same aligned prefix, so no half-written file was ever loaded;
`uv run python -c "import brain.app"` was added as the pre-restart guard on the
coordinator's instruction after the closing restart and is recorded passing at
22:00:56Z in `bench/14/partE/21-final-state.txt`. No file of theirs was
touched by this pass.

**`schema_version` went 6 → 7 at restart 4, 21:41:00Z.** Another session put
`brain/src/brain/store/migrations/0007_ledger_mind_sources.sql` in the tree
while this pass was running and this restart applied it, exactly as the brief
anticipated. Nothing in this measurement depends on the store schema; the arms
either side of it are the baseline pair, whose p50s differ by 2 ms (E.5), so
the migration did not move the instrument. `NRestarts=0` throughout (systemd
counts only unclean restarts). Records: `bench/14/partE/<arm>/00-restart.txt`
and `bench/14/partE/20-final-restart.txt`.

### E.4 What the priming cost

`bench/14/partE/<arm>/01-priming.{txt,json}`. "Own reseals" counts only the
arm session's; the ceiling reseal that fills the region is the last of them.

| arm | priming turns | wall | own reseals | `/tokenize` align | re-warm | region at the end |
|---|---|---|---|---|---|---|
| baseline | 3 (warm-up only; no region to fill) | 4.5 s | 0 | — | — | none, `enabled: false` |
| ceiling 2 | 44 | 95.1 s | 2 | 491 ms | 3,915 ms | 2 blocks, 71 lines dropped, 15 lines held |
| ceiling 4 | 45 | 96.4 s | 1 recorded (a second landed between polls) | 194 ms | 2,083 ms | 4 blocks, 51 dropped, 37 held |
| ceiling 6 | 56 | 135.7 s | 3 | 790 ms | 9,481 ms | 6 blocks, 47 dropped, 63 held |
| ceiling 8 | 72 | 163.5 s | 3 recorded + the ceiling reseal in flight at the last poll | 656 ms | 5,152 ms | 9 blocks, 55 dropped, 87 held |
| baseline repeat | 3 | 4.5 s | 0 | — | — | none |

Per reseal that is **171-314 ms** of `/tokenize` alignment off the event loop
and **1.5-6.4 s** of re-warm on the arms' own reseals (the 8.4 s outlier is
`reachy`'s own reseal during ceiling-8 priming, which is in the all-reseals set
and not in the arms') — the same range task 13 E.13.5 measured, and the
re-warm is still the expensive half. Two shapes are worth naming because they
are properties of the code and not of this measurement:

1. **The first seal of a process ignores the ceiling.** `SessionHistory.seal`
   computes `want = sealed_blocks + 1` and only calls `drop_to_ceiling` when
   `want > max_blocks`; on a first seal `want` is 1, and the number of blocks
   that comes back is whatever the aligned text needed. Every arm's first seal
   therefore landed at **five blocks** (the transcript accumulated during the
   30 s reseal throttle), above the ceiling for the two- and four-block arms,
   and the *next* reseal is what dropped to it. Same shape on the robot's own
   session at every restart (E.8).
2. **A "grew" reseal can also overshoot.** `blocks` is read back from the
   alignment rather than clamped to `want`, so ceiling 8's third reseal went
   7 → **9** blocks in one step; the reseal after it dropped 55 lines and
   sealed at 8. The ten measured turns of that arm ran at 8 blocks, sealed,
   as intended.

### E.5 The curve

`bench/14/partE/curve.csv`, `per-turn.csv`, `10-curve.txt`; per-arm raw in
`bench/14/partE/<arm>/03-ten-turns.{txt,json}`. Ten turns per arm, the same ten
inputs, region full at the ceiling for every history-on arm.

| arm | ceiling | cached (p50) | uncached (p50) | prompt (p50) | **request-1 TTFT p50** | p90 | `runs.ttft_ms` p50 | cost over baseline |
|---|---|---|---|---|---|---|---|---|
| baseline, history off | — | 15,680 | 222 | 15,902 | **213 ms** | 220 ms | 238 ms | — |
| ceiling 2 | 2 | 17,248 | 1,949 | 19,197 | **1,127 ms** | 1,160 ms | 1,146 ms | **+914 ms** |
| ceiling 4 | 4 | 19,600 | 2,732 | 22,330 | **1,619 ms** | 2,320 ms | 1,632 ms | **+1,406 ms** |
| ceiling 6 | 6 | 21,952 | 3,652 | 25,691 | **2,202 ms** | 2,369 ms | 2,232 ms | **+1,989 ms** |
| ceiling 8 | 8 | 25,088 | 3,674 | 28,762 | **2,331 ms** | 2,941 ms | 2,342 ms | **+2,118 ms** |
| baseline repeat, 34 min later | — | 15,680 | 222 | 15,902 | **215 ms** | 221 ms | 231 ms | +3 ms |

**Drift is 2.6 ms over the 34 minutes and six restarts that separate the two
baselines** (213 → 215 ms p50, 220 → 221 ms p90), so the arms are comparable
and the migration between them changed nothing measurable.

The Tier A prefix-cache hit rate over each arm's ten turns, from `/metrics`
(`vllm:prefix_cache_hits_total` / `vllm:prefix_cache_queries_total`, in
tokens, differenced across the arm): baseline **97.0 %**, ceiling 2 **91.2 %**,
ceiling 4 **89.4 %**, ceiling 6 **89.2 %**, ceiling 8 **85.1 %**, baseline
repeat **98.0 %**. The fall with the ceiling is the same fact the `uncached`
column is: a bigger region means more tokens re-read per turn, not a worse
cache.

### E.6 What the curve is actually made of

The p50 column above is **not** a clean function of cached tokens, and reading
it as one would put the whole of the history's cost on the ceiling. Two
regimes appear *inside* every history-on arm, because the region's growth point
moves: the block the transcript is growing into — and every byte after it,
filler included, since appending a line spends the padding down — differs from
anything the engine has cached, so it is re-read. When the growth point is one
block from the end of the region `cached` is high and `uncached` is ~1 block;
one reseal later it is two blocks from the end and `uncached` is ~2 blocks.
An arm's ten turns can straddle both, and its p50 depends on the mix.

Grouped by the value of `cached` each turn actually got:

| arm | cached | n | uncached (mean) | request-1 TTFT (median) |
|---|---|---|---|---|
| baseline | 15,680 | 9 | 220 | 213 ms |
| baseline repeat | 15,680 | 9 | 222 | 215 ms |
| ceiling 8, the turn right after a drop-oldest | 15,680 | 1 | **13,829** | **8,240 ms** |
| ceiling 2 | 17,248 | 9 | 1,950 | 1,127 ms |
| ceiling 4 | 18,816 | 5 | 3,447 | 2,019 ms |
| ceiling 4 | 20,384 | 5 | 2,000 | 1,219 ms |
| ceiling 6 | 21,952 | 6 | 3,693 | 2,238 ms |
| ceiling 6 | 23,520 | 4 | 2,234 | 1,391 ms |
| ceiling 8 | 25,088 | 9 | 3,680 | 2,330 ms |

A least-squares fit over all 57 request-1 points,
`ttft ≈ a + b·uncached + c·cached`, gives **a = 18.7 ms, b = 0.609 ms per
uncached token, c = 0.0037 ms per cached token, R² = 0.911**. `b` is task 03's
uncached-token cost measured again from the other end; `c` is not well
identified by that fit, because with the 13.8k-token point removed `cached` and
`uncached` move in opposite directions by exactly one block within each arm and
the regression turns collinear (it then reports a *negative* `c`, which is an
artefact and is printed in `10-curve.txt` with that warning).

**So the cached coefficient is estimated from pairs of arms measured at the
same uncached load**, where only the region's sealed size differs
(`b·Δuncached` removes the small residual):

| pair | Δcached | Δuncached | Δ TTFT | ms per cached block |
|---|---|---|---|---|
| ceiling 2 @17,248 → ceiling 4 @20,384 | +3,136 | +50 | +92 ms | **31 ms** |
| ceiling 2 @17,248 → ceiling 6 @23,520 | +6,272 | +283 | +265 ms | **23 ms** |
| ceiling 4 @18,816 → ceiling 6 @21,952 | +3,136 | +245 | +220 ms | **35 ms** |
| ceiling 4 @18,816 → ceiling 8 @25,088 | +6,272 | +232 | +312 ms | **43 ms** |
| ceiling 4 @20,384 → ceiling 6 @23,520 | +3,136 | +233 | +173 ms | **15 ms** |
| ceiling 6 @21,952 → ceiling 8 @25,088 | +3,136 | −13 | +92 ms | **50 ms** |

**15-50 ms per cached block, 0.010-0.032 ms per cached token.** The top of that
range is exactly the addendum's own number (0.032 ms/token: 15,680 → 28,224
cached for 370 → 770 ms), so the two measurements agree; what this one adds is
that the *rest* of the addendum's second was never the cached tokens. Eight
blocks of cached history is **120-400 ms**, not two seconds.

**Where the two seconds go.** From the baseline to ceiling 2: cached +1,568
(≈+50 ms) and uncached +1,727 (≈+1,050 ms at b). That +1,727 is the region's
own changing block plus the filler behind it, and it is paid at **any**
ceiling ≥ 2 — ceiling 8's uncached (3,674) is not meaningfully larger than
ceiling 4's (2,732), and both oscillate between one and two blocks. The
history's price is the append-only design, not the ceiling.

**And one event the ceiling makes worse rather than better.** The first
measured turn of the ceiling-8 arm landed straight after a drop-oldest reseal:
`cached 15,680` — the whole region invalidated, because dropping the oldest
block shifts every byte above it — `uncached 13,829`, **TTFT 8,240 ms**. That
is the cost of a drop paid by a turn instead of by the re-warm, and it scales
with the region, so it is *larger* at a high ceiling. Once the region is full,
a drop happens once per block of new conversation at any ceiling (a reseal
frees exactly one block), so the frequency is the same and only the size
differs. This is a second, independent argument for the smaller ceiling and it
is not in the brief's metric.

### E.7 The ceiling that was set, and how the rule was applied

The brief: "the largest value whose first-token cost is under 0.5 s over the
no-history baseline". **On the literal reading no value qualifies** — the
smallest region that remembers anything is +914 ms over the baseline, and the
smallest expressible ceiling below two is degenerate (E.2). Recording that and
stopping would leave the default at eight, which the measurement plainly does
not support.

The rule was therefore applied to the quantity the knob controls: **cost over
the cheapest region that still remembers anything, the two-block arm.**

| ceiling | request-1 TTFT p50 | over ceiling 2, as measured | over ceiling 2, like for like (E.6) | under +0.5 s? |
|---|---|---|---|---|
| 2 | 1,127 ms | — | — | — |
| **4** | **1,619 ms** | **+492 ms** | **+92 ms** | **yes** |
| 6 | 2,202 ms | +1,075 ms | +268 ms | no (as measured) |
| 8 | 2,331 ms | +1,204 ms | +404 ms | no (as measured) |

**How the like-for-like column was derived, since the table did not say.** It
chains E.6's paired contrasts rather than reading one pair per row: +92 for
2→4, then +220 and +92 again, so 6 is +312 and 8 is +404. The +268 printed for
ceiling 6 does not come out of that chain, and the one direct pair that spans
2→6 (`c2@17,248 → c6@23,520`) gives **+265**. Ceiling 8 has no direct pair at
all — no group sits within 400 uncached tokens of the two-block arm — so +404 is
only obtainable as the chain. **The decision does not turn on which is right**:
265, 268, 312 and 404 are all inside +0.5 s, so the sentence below holds under
every derivation. Recorded because the column was quoted without its working.

**Four is the largest ceiling inside +0.5 s on the measured p50s**, and it is
inside it by a wide margin on the like-for-like numbers, which is the
conservative direction: if the planning session prefers the like-for-like
column, six and eight also come inside +0.5 s and the memory argument would
favour a higher ceiling. The two readings are both in the table above so that
choice can be re-taken from the plan without re-running the box. What four
buys: three blocks of transcript kept after each drop, ≈4,700 tokens, about
eighteen exchanges — the arm ended holding **37 turn rows** — against the
two-block ceiling's **15 rows**, seven exchanges.

**Where it is now set** (this is the one permitted code edit, plus the two
non-code records):

| file | line | from | to |
|---|---|---|---|
| `brain/src/brain/context/history.py` | `DEFAULT_MAX_BLOCKS` | 8 | **4**, with the measurement and its date in the comment above it |
| `deploy/brain.env.example` | `BRAIN_HISTORY_MAX_BLOCKS` | 8 | **4**, same reason recorded |
| `tests/rules/test_history.py` | `test_the_ceiling_is_a_knob_and_the_default_is_eight_blocks` | `== 8` | **`..._four_blocks`, `== 4`** |
| `~/.config/hexapod/brain.env` (live, not in git) | `BRAIN_HISTORY_MAX_BLOCKS` | absent | **`BRAIN_HISTORY_MAX_BLOCKS=4`**, and `BRAIN_HISTORY=1`, by anchor `sed` |
| `REWRITE-PLAN.md` 6.1 | the history bullet | "the default drops from eight blocks to four until task 14 measures…" | the curve in one sentence, dated |

```
$ grep "^BRAIN_HISTORY" ~/.config/hexapod/brain.env      # 2026-09-06T22:00:56Z
                                                         # bench/14/partE/21-final-state.txt
BRAIN_HISTORY=1
BRAIN_HISTORY_MAX_BLOCKS=4
$ stat -c '%a %U' ~/.config/hexapod/brain.env  ->  600 ryan      # 103 lines
```

Tests after the edit:

```
$ uv run pytest tests/rules/test_history.py tests/rules/test_context.py \
      tests/test_prefix_warm.py tests/rules/test_turn_integration.py -q
109 passed
$ uv run ruff check brain/src/brain/context/history.py tests/rules/test_history.py bench/14/partE/
All checks passed!
```

`make test` was not run (the brief forbids it in this pass); the four files
that cover the constant and the region are the ones above.

### E.8 The robot's own region after the closing restart

The brain ends on the ceiling that was set: **MainPID 1248548, 21:57:26Z,
`BRAIN_HISTORY=1`, `BRAIN_HISTORY_MAX_BLOCKS=4`, schema_version 7, `/health`
ok 2 s after the command, startup warm 936 ms** (`bench/14/partE/20-final-restart.txt`).

The brief asked what `/health.history` shows for `reachy`, whose region held
seven blocks when the brief was written and nine by the time this ran. **The
drop-oldest fired on the robot's own region 31 s after the restart, with no
turn needed to trigger it**, and both halves are on the record.

*One second after the restart*, the first seal of the new process sealed the
region at **nine blocks against a `max_blocks` of 4**, because a first seal
computes `want = 1` and the ceiling is only considered when a reseal would pass
it (E.4.1):

```
21:57:27,590  history: session reachy re-sealed (first) -- 400 turn(s),
              0 block(s) -> 9, prefix 15680 -> 29792 tokens, 261 filler words
21:57:28,264  context: prefix warm 936 ms for session reachy (prompt 30665,
              cached 29792, history 460 turn(s) / 9 block(s))
```

That seal left `filler_words` at 0, so `needs_reseal` was already true and the
reseal the startup build had signalled ran the moment the 30 s throttle
expired (`throttled_s: 29.99`) — this time with `want = 10 > 4`, which is the
ceiling branch:

```
21:57:57,791  history: session reachy re-sealed (ceiling) -- 219 turn(s),
              9 block(s) -> 4, prefix 29792 -> 21952 tokens, 496 filler words,
              241 oldest turn(s) dropped
21:58:01,584  context: prefix warm 3792 ms for session reachy (prompt 22159,
              cached 15680, history 219 turn(s) / 4 block(s))
```

`/health.history_reseed`: `reason "ceiling"`, `blocks_before 9`,
`blocks_after 4`, `dropped 241`, `prefix_tokens 29,792 -> 21,952`,
**`align_ms` 198**, `throttled_s` 29.99, re-warm **3,792 ms** at
`cached 15680` — the whole region re-prefilled, which is what a drop costs
because dropping the oldest block shifts every byte above it. And
`/health.history` now:

```json
"history": {"enabled": true, "session": "reachy", "turns": 219, "tokens": 5463,
            "blocks": 4, "max_blocks": 4, "dropped": 241, "filler_words": 496,
            "reseeds": 2, "boundary_seq": 154, "scale": 1.1618}
```

**241 of the robot's oldest replayed lines are out of the prompt and every one
of them is still in `turns`** — the ceiling rule doing exactly what
`docs/rules/brain-core.md` section 11 says, on the live session, at the new
default. The same event was also measured at restart 3 (21:36Z, ceiling 4,
9 → 4 blocks, 238 dropped, align 306 ms, re-warm 5,092 ms), so it has now
happened twice with the same shape.

The gap that remains is the ~31 s window: between the first seal and the
ceiling reseal the robot serves a region **more than twice its ceiling**
(29,792 against 21,952 tokens of prefix), and a turn arriving in that window
pays for it. It is bounded by `BRAIN_HISTORY_RESEAL_MIN_S` and is E.4.1's
first-seal shape, not a knob problem.

### E.9 Files this pass wrote or changed

```
bench/14/partE/00-versions.txt           versions, units, model
bench/14/partE/01-env-before.txt         anchor greps of the env before anything moved
bench/14/partE/set_history_and_restart.sh  the two-knob anchor sed + restart record
bench/14/partE/prime.py                  fill one session's region to its ceiling
bench/14/partE/run_arm.sh                one arm end to end
bench/14/partE/metrics.py                Tier A prefix-cache counters
bench/14/partE/curve.py                  the arms -> curve.csv, per-turn.csv, the tables
bench/14/partE/10-curve.txt              the tables above, as produced
bench/14/partE/curve.csv, per-turn.csv   the curve, machine-readable
bench/14/partE/20-final-restart.txt      the closing restart on the ceiling that was set
bench/14/partE/21-final-state.txt        the import check, the unit, the env anchor grep, /health
bench/14/partE/<arm>/00-restart.txt      per-arm restart record (7 arms incl. the closer)
bench/14/partE/<arm>/01-priming.{txt,json}
bench/14/partE/<arm>/02-metrics-before.json, 04-metrics-after.json
bench/14/partE/<arm>/03-ten-turns.{txt,json}
bench/14/partE/<arm>/05-health-after.json, 06-arm-log.txt

brain/src/brain/context/history.py       DEFAULT_MAX_BLOCKS 8 -> 4 (+ the reason)
deploy/brain.env.example                 BRAIN_HISTORY_MAX_BLOCKS 8 -> 4 (+ the reason)
tests/rules/test_history.py              the default test, renamed and re-asserted
REWRITE-PLAN.md                          6.1's history bullet, the curve appended
docs/results/14-mind-slice-1.md          this section (the file was created here)
```

Nothing was committed or pushed by this pass.

### E.10 Incidental, and not this pass's to fix

**A live sighting of D-E2's shape, unsuppressed.** Baseline arm, turn 4
(`bench/14/partE/partE-baseline/03-ten-turns.json`, n=4, three Tier A
requests): the post-tool continuation re-said its pre-tool text verbatim for
~230 characters and then went on to a different answer, so the reply the client
received contains the same two sentences twice. `echo_suppressed` is **0** —
E.14's `_EchoGuard` did not fire on it. The guard holds only a *literal* re-say
and releases everything on the first delta that diverges; this one diverges at
the end of the repeated block, which is precisely the case it was built for, so
either the arming or the release deserves a look. It appeared on the arm with
**no history in the prompt** (the model has nothing to tell it that it already
answered) and on none of the 40 history-on turns. `measure.py` exits 1 on it,
which is how it was found; the ceiling arms all exit 0.

**Not verified here.**

1. The ceiling's effect on a *spoken* turn. Everything above is text turns on
   `/robot`, so `first_clause_hold` never engaged and the numbers are the
   model's own first token, not first audio.
2. The drop-oldest on `reachy` itself (E.8): it is armed and its cost is
   measured on the same session under the same ceiling, but the event on the
   robot's live region has not happened yet.
3. Whether the ~1-block re-read that dominates the cost can be avoided. It is
   inherent to spending the padding down; a design that appended into fresh
   padding instead would move the cost, and that is a plan question, not a
   knob.
4. Ceiling 1 as an arm (degenerate, E.2) and ceiling 3, 5, 7 (not asked for).
5. Any measurement with the mind's own jobs running: this pass ran before
   Parts A-D of task 14 existed in the process.

### E.2 Per-turn sealing

*"E.2" names the **second Part E pass**, the one the planning session asked for
after reading the curve above; it is not a subsection between E.1 and E.3, and
its own subsections are numbered E.2.n. It was written and measured on
2026-09-06, 22:23-22:38Z, after E.1-E.10 above.*

**The question, verbatim.** "one more arm on the same probe, ten turns,
alongside Parts B to D: per-turn sealing. After every turn the region is padded
to the next block boundary, so the open block is always empty and each turn
adds one cached block; the ceiling is then a count of turns, not lines.
Predicted: uncached back near the baseline's 222 tokens, TTFT near 213 ms plus
15 to 50 ms per block held, against the +914 ms floor now. Report request-1
TTFT and cached tokens per turn as the region grows to the ceiling. Two rules to
build into that arm rather than the current one: no drop-oldest mid-session (the
8.2 s re-read is worse than a shorter memory), so at the ceiling the sealed
blocks are replaced by one summary block written by Tier A at priority 1 in the
background and the count restarts; and the first seal of a process honours the
ceiling. If the arm's numbers hold, make per-turn sealing the layout and set the
ceiling to eight blocks; record the trade in the results and in 6.1."

**The answer in one paragraph.** The prediction on the tokens is exactly right
and the prediction on the clock is optimistic by a fixed ~350 ms. A per-turn
sealed region's **uncached tokens are 201-227 at every block count** — the
no-history baseline is 222 — where `spend_down` paid 1,949 at two blocks and
3,674 at eight; the +914 ms floor E.6 identified is gone, because it *was* the
open block. Request-1 TTFT is **216 ms with no region, 831 ms at four blocks and
972 ms at eight**, measured on two fresh probe sessions and agreeing within
15 ms at every point (a third run after the closing restart agrees too). The **marginal** cost of a held block is **45 ms**
over blocks two to eight, inside E.6's 15-50 ms; what the prediction misses is a
~350 ms step that appears over the *first two* blocks and then stops, so eight
blocks costs 972 ms rather than the 213 + 8x(15..50) = 333-613 ms predicted.
Against the layout it replaces that is not close: **972 ms at eight blocks
against `spend_down`'s 1,127 ms at two and 2,331 ms at eight**, and 831 ms at
four against 1,619 ms. `per_turn` is now the code default with
`DEFAULT_MAX_BLOCKS = 8`, the live env is on it, and the trade is in E.2.9.

### E.2.1 Where, when, and on what

| | |
|---|---|
| box | `gx10-1`, 2026-09-06 **22:23-22:38Z** (E.1's pass ended 22:00Z) |
| HEAD | `a1534d5` (was `6b09f37` before the rebase) "Task 14 Part B: the self block from state rows; restore Part A's results section" |
| working tree | this pass edits `brain/context/history.py`, `brain/context/assembly.py`, `brain/context/__init__.py`, the history hooks in `brain/app.py`, `tests/rules/test_history.py`, `deploy/brain.env.example`; two other sessions' task 14 Part B and Part C work (`brain/turn/`, `brain/mind_loop/`, `prompts/appraiser.md`) was in the tree while this ran and is not this pass's |
| kernel / OS | `Linux 6.17.0-1032-nvidia aarch64`, Ubuntu 24.04.4 LTS |
| GPU / driver / CUDA | NVIDIA GB10, `580.173.02`, CUDA 13.0 V13.0.88 |
| uv / python | `uv 0.12.9`, Python 3.12.14 (never the system python) |
| Tier A | `tier-a` = `unsloth/Qwen3.8-27B-NVFP4`, block 1,568, unit `tier-a-vllm` **MainPID 2306 since 05:51:50Z, not restarted in this pass** |
| the other three engine units | `tier-b-vllm` 42210, `tts-qwen3-vc` 202095, `stt-nemo-speech` 43533, **none restarted** |
| versions / env-before | `bench/14/partE2/00-versions.txt`, `01-env-before.txt` |

Everything below is `brain.service` only: three restarts, all recorded in
E.2.3, each behind `uv run python -c "import brain.app"`. Nothing reached the
robot — every turn went to `ws://127.0.0.1:18792/robot` on a session called
`per-turn-8`, `per-turn-8b` or `per-turn-final`, the Pi is registered on
`reachy`, and nothing was spoken. **Three measured runs**: two twelve-turn runs
on the arm (E.2.4) and one ten-turn run after the closing restart, on the
shipped default, which is E.2.8.1.

### E.2.2 What "padded to the next block boundary" had to mean

The brief's sentence has two readings and only one of them works, so this is
the design note rather than a restatement.

**The reading that does not work: pad the whole region to one block higher.**
That is what `spend_down`'s `seal` already does — `align(base + lines,
minimum = base + (blocks+1) x block)` — and it puts the transcript at the
*front* of the region with all the padding behind it. Appending the next turn's
line then moves every byte after the transcript's end, which under that shape is
the whole region: the seal would invalidate `k` blocks, not one, so the
background re-warm would grow to seconds by block eight and could never finish
between two turns.

**The reading that works: interleave the padding.** Each turn's lines are
followed by the filler that closes *their own* block:

```
[ ## Conversation so far .. turn 1 | filler ]   block 1
[ turn 2                           | filler ]   block 2
[ turn 3                           | filler ]   block 3
```

Now the seal is append-only in the strict sense — it adds the newest lines and
their padding and rewrites nothing — and two things follow, which are the whole
result. A request built between two seals is **byte-for-byte** the text the last
seal produced, so the region is a complete cache hit and a turn's uncached
tokens are the tail's alone. And the re-warm behind a seal re-prefills **one**
block, so it can run in the background between two turns.

It falls out of the existing aligner without touching it: `PrefixAligner.align`
returns `prefix + align_filler(words)`, so sealing
`base + <the region as the last seal left it> + <the new lines>` and keeping
`aligned.text` with the base cut off the front *is* the interleaved region
(`SessionHistory._sealed_text`).

**The trigger is the store, not `build`.** A seal driven from
`ContextAssembler.build`'s reseed signal — which is how `spend_down` works — is
always one turn late: `build` runs while the prompt is being assembled, so the
request has already been built on the region with the open block in it. The
honest event is the write itself. `RunEngine._finalize` appends the assistant
`turns` row and `Store.register_view_hook` (store contract rule 4) fires after
that write has committed, with hook exceptions logged and swallowed so a hook
can never cost a turn. `Brain._on_turn_row` is one indexed read plus a
`call_soon_threadsafe`; nothing else in the process registers a view hook. The
build-time signal stays as the race's fallback.

**Three rules the brief asked to build into this arm, and one bug it named.**

1. **The throttle does not apply.** `reseal_history` takes `throttle=True` and
   the per-turn path passes `False`. `BRAIN_HISTORY_RESEAL_MIN_S` is 30 s; a
   per-turn seal that waited it out would leave the open block in every prompt
   inside the window, which is the entire cost being removed.
2. **No drop-oldest, ever, under this layout.** At the ceiling the sealed
   blocks are replaced by ONE summary block (E.2.7). `drop_to_ceiling` is
   unreachable from `per_turn`.
3. **The first seal of a process honours the ceiling.** E.4.1's bug: `seal`
   computed `want = sealed_blocks + 1`, which is 1 on a first seal however long
   the rebuilt transcript is. The seal now estimates the region's own size from
   the word count rebased at the last seal and takes the ceiling branch when it
   is over — and, because that estimate is a block light when `scale` is still
   1.0 (measured: `reachy`'s 400-turn region estimated 8 and measured 9), a
   `spend_down` seal that still lands over the ceiling drops and aligns a second
   time. Fixed for both layouts, as asked.
4. **A failed summary never blocks a turn.** `begin_summary` only claims the
   call; the region is served in full, verbatim, until the summary lands. A
   failure puts it back exactly as it was and the next terminal turn retries.

`BRAIN_HISTORY_LAYOUT=spend_down|per_turn` is the knob; a typo falls back to the
default with a warning rather than silently changing the shape of every prompt.

### E.2.3 The restarts

`bench/14/partE2/set_history_and_restart.sh` is E.3's script plus the layout
key and an `import brain.app` guard that **refuses the restart** if the tree
does not import — two other sessions were editing it throughout. It touches
exactly three lines of the 600-mode env file (`^BRAIN_HISTORY`,
`^BRAIN_HISTORY_MAX_BLOCKS`, `^BRAIN_HISTORY_LAYOUT`) and prints only those
three keys' own values. The file was 103 lines before and is 104 after (the
layout key was appended); nothing else in it moved.

| # | state | issued (UTC) | MainPID | `schema_version` | ok after | the startup warm |
|---|---|---|---|---|---|---|
| 1 | per_turn, ceiling 8 | 22:25:24Z | 1257012 | 7 | 10 s | 9,339 ms, prompt 30,963, cached 15,680 |
| 2 | per_turn, ceiling 8, **the arm** | 22:26:34Z | 1257446 | 7 | 3 s | 1,585 ms, prompt 30,963, cached 29,792 |
| 3 | **the closing restart**, per_turn ceiling 8 as the code default | 22:35:27Z | **1261260** | 7 | 3 s | 1,798 ms, prompt 30,963, cached 29,792 |

Restart 1 was superseded rather than measured: it exposed the first-seal
estimate landing a block light on `reachy`'s rebuilt region (E.2.2.3), the
second align was added, and restart 2 loaded it. `NRestarts=0` throughout.

### E.2.4 Twelve turns, twice

`bench/14/partE2/per-turn-8/03-twelve-turns.{txt,json}` and `per-turn-8b/`.
`bench/13/history/measure.py`'s ten inputs, imported rather than copied, plus
its own tail-repeat rule for turns 11 and 12 — so the run contains the ceiling
event the brief asked to see. Both sessions started with **no region at all**,
which makes turn 1 of each run an in-process no-history control. `--settle 1.5`,
Part E's own value. `blocks at send` is what the region held when the request
was built; `blocks after` is what the seal behind the turn left.

| n | blocks at send | prompt | cached | uncached | **request-1 TTFT** | total ms | reqs | blocks after |
|---|---|---|---|---|---|---|---|---|
| 1 | 0 | 15,907 | 15,680 | **227** | **217 / 214 ms** | 3,352 / 4,297 | 1 | 1 |
| 2 | 1 | 17,463 | 17,248 | **215** | **387 / 390 ms** | 26,457 / 10,170 | 2 / 1 | 2 |
| 3 | 2 | 19,019 | 18,816 | **203** | **697 / 703 ms** | 6,052 / 5,950 | 1 | 3 |
| 4 | 3 | 20,601 | 20,384 | **217** | **743 / 758 ms** | 13,630 / 11,458 | 1 | 4 |
| 5 | 4 | 22,172 | 21,952 | **220** | **825 / 836 ms** | 10,121 / 34,651 | 1 / 2 | 5 |
| 6 | 5 | 23,721 | 23,520 | **201** | **890 / 895 ms** | 5,216 / 3,963 | 1 | 6 |
| 7 | 6 | 25,289 | 25,088 | **201** | **960 / 959 ms** | 2,021 / 1,438 | 1 | 7 |
| 8 | 7 | 26,874 | 26,656 | **218** | **954 / 936 ms** | 9,205 / 10,503 | 1 | 8 |
| 9 | 8 | 28,436 | 28,224 | **212** | **971 / 972 ms** | 15,762 / 8,353 | 1 | 8 (ceiling) |
| 10 | 8 | 28,602 / 28,529 | 26,656 | **1,946 / 1,873** | **1,485 / 1,493 ms** | 12,690 / 21,637 | 1 | 3 / 4 (the summary) |
| 11 | 3 / 4 | 20,735 / 22,170 | 20,384 / 21,952 | **351 / 218** | **2,074 / 830 ms** | 11,799 / 9,703 | 1 | 5 |
| 12 | 5 | 23,721 | 23,520 | **201** | **872 / 914 ms** | 2,118 / 1,875 | 1 | 6 |

Two numbers a `x / y` pair, run `per-turn-8` first and `per-turn-8b` second;
one number where the two runs agreed exactly. `prompt` and `cached` were
*identical* between the runs on every turn of the growth phase, which is what a
deterministic prefix looks like.

**`cached` is `15,680 + blocks x 1,568` on every growth-phase row, exactly**
(turn 10, the summary turn, is the exception: 8 blocks at send but 26,656
cached, the seven-block value, because the summary re-seals the region under
it). The whole
region is a hit, every turn, including the block the seal added a second and a
half earlier. Tier A's own prefix-cache counters over each run
(`vllm:prefix_cache_hits_total / queries`, differenced): **92.1 %** and
**92.0 %**, against E.5's 85.1 % for `spend_down` at eight blocks.

### E.2.5 The curve, and it against Part E's arms

`bench/14/partE2/10-curve.txt`, both runs pooled, the growth phase only (the
turns after the ceiling are a different regime and are in E.2.7).

| blocks held | n | request-1 TTFT (median) | uncached (median) | over 0 blocks |
|---|---|---|---|---|
| 0 | 2 | **216 ms** | 227 | — |
| 1 | 2 | 389 ms | 215 | +173 |
| 2 | 2 | 700 ms | 203 | +485 |
| 3 | 2 | 751 ms | 217 | +535 |
| 4 | 2 | **831 ms** | 220 | +615 |
| 5 | 2 | 893 ms | 201 | +677 |
| 6 | 2 | 959 ms | 201 | +744 |
| 7 | 2 | 945 ms | 218 | +730 |
| 8 | 2 | **972 ms** | 212 | +756 |

**Marginal cost of a held block over blocks two to eight: 45 ms** — E.6's
paired contrasts said 15-50 ms and this is a seventh independent measurement of
the same quantity. The curve is not a straight line through the origin, and the
brief's prediction assumes it is: 0 -> 2 blocks costs 485 ms, which is 242 ms a
block, and 2 -> 8 costs 272 ms, which is 45. Something worth ~350 ms happens
once, over the first two blocks, and then stops. This pass did not isolate it;
it is reproducible to within 18 ms across two runs half an hour apart, so it is
a property of the engine or of this prompt shape and not noise. It is E.2.12's
first unverified item.

| arm | blocks of region | request-1 TTFT p50 | uncached p50 |
|---|---|---|---|
| baseline, history off (E.5) | — | 213 ms | 222 |
| **per_turn, no region yet** (turn 1, this pass) | 0 | **216 ms** | **227** |
| `spend_down` ceiling 2 (E.5) | 2 | 1,127 ms | 1,949 |
| **per_turn at 2 blocks** | 2 | **700 ms** | **203** |
| `spend_down` ceiling 4 (E.5) | 4 | 1,619 ms | 2,732 |
| **per_turn at 4 blocks** | 4 | **831 ms** | **220** |
| `spend_down` ceiling 6 (E.5) | 6 | 2,202 ms | 3,652 |
| **per_turn at 6 blocks** | 6 | **959 ms** | **201** |
| `spend_down` ceiling 8 (E.5) | 8 | 2,331 ms | 3,674 |
| **per_turn at 8 blocks** | 8 | **972 ms** | **212** |

The no-history control is the same instrument twice: E.5's separate baseline arm
measured 213 ms / 222 uncached at 21:23Z and 215 ms / 222 at 21:52Z; turn 1 of
each of this pass's runs measured 217 ms / 227 and 214 ms / 227 at 22:26Z and
22:30Z. **4 ms of drift across an hour and eight brain restarts** (Part E's
restarts 2-7 and E.2's two; the first baseline's own restart is the ninth if it
is counted), so the two
passes' arms are directly comparable.

### E.2.6 The background warm, and the race the brief asked about

Per turn, from the gap poll (`bench/14/partE2/*/03-twelve-turns.json`, `gap`):

* the **seal** is visible on `/health` **0.21-0.52 s** after the turn ends
  (median 0.31 s) — one `/tokenize` alignment off the event loop;
* the **warm** it schedules records a wall time of **1.4-3.1 s** (median
  ~2.4 s), which is longer than the 1.5 s gap, so on **every one of the 24
  measured turns the warm was still in flight when the next turn was sent**;
* and on every one of those turns `cached` was nonetheless the *whole* sealed
  region (E.2.4). The block the seal added had already been prefilled by the
  in-flight warm by the time the turn's own request was scheduled; what the
  warm's extra second or two is spent on is its own decode and round trip, not
  the prefill the turn depends on.

So the case the brief asked to record — "if a user turn arrives before the warm
finishes, the turn simply pays the block" — **did not occur here, although the
warm never once completed inside the gap**. The turn pays the block only if the
warm's *prefill* has not run, and at a 1.5 s gap it always had. A shorter gap
would eventually catch it; that is E.2.12's second unverified item.

There is a second, cheaper protection that made no difference here but is in the
design: because the seal only appends, a turn that arrives before the seal has
run is served the sealed text with its own new lines appended *after* the last
filler. It pays for those lines (a couple of hundred tokens) and invalidates
nothing already cached — where the same race under `spend_down` costs a block.

### E.2.7 The ceiling: one summary block, in the background

Both runs reached eight blocks at turn 8 and fired the summary between turns 9
and 10. `/health.history_summary` and one `ledger` row (`source='gateway'`,
`event='history_summary'`) per call:

| | `per-turn-8` | `per-turn-8b` | `per-turn-final` |
|---|---|---|---|
| fired at | 22:28:47Z | 22:32:35Z | 22:37:56Z |
| turns folded in | 16 (8 exchanges) | 16 | 16 |
| blocks before | 8 | 8 | 8 |
| prompt tokens in | **934** | **1,017** | **947** |
| completion tokens out | **273** | **241** | **208** |
| summary length | **1,242 chars** | **1,103 chars** | **999 chars** |
| wall | **28,804 ms** | **25,650 ms** | **24,560 ms** |
| the re-seal after it | `(summary) -- 2 turn(s), 0 -> 3 blocks` | `0 -> 4 blocks` | `0 -> 4 blocks` |

**The first firing whose text is on the record** (the log line and
`/health.history.summary_head` were added between the arm and the closing
restart, so this is `per-turn-final`'s, 22:37:56Z, 999 chars, of which the
first 300):

```
Ryan introduced himself and requested ten consecutive questions, each answered
in two or three sentences. | He asked about the difference between a hexapod's
tripod and wave gaits. | The robot explained that tripod is faster while wave
is slower and more stable. | Ryan asked the robot to recall his previo...
```

That is sixteen replayed lines — about 5,000 characters of transcript — as ten
lines of ~1,000, oldest first, with the name from turn 1 kept. Whether it keeps
the *right* things over a long day is not scored here (E.2.12.7).

**The turn that straddles it pays 1,485 / 1,493 ms and 1,946 / 1,873 uncached
tokens.** That is the whole cost of the ceiling event, and it is the number to
put beside E.6's drop-oldest: **8,240 ms and 13,829 uncached tokens**. A summary
is **5.5x cheaper on the turn that pays it**, and it happens once per eight
turns rather than once per block of conversation.

Twenty-five to twenty-nine seconds — 24.6, 25.7 and 28.8 s on the three
firings above — is a long call for ~1,000 prompt tokens. It is
at priority 1, behind every spoken turn, on an engine that was serving a
twelve-turn harness at the time, and it is not on the turn path — no turn waited
for it, and the region stayed verbatim and intact for the whole 29 s. But it is
close enough to the 30 s default deadline to be worth naming:
`BRAIN_HISTORY_SUMMARY_DEADLINE_S` should probably be raised, or the summary
should be triggered a block early. Recorded, not changed.

The summary is written as the region's **first** block, under a marker line and
one sentence of framing, above the turns that are still verbatim; every line of
it is put through the same anti-injection collapse a replayed turn gets, because
it is model output landing in the *system* message. The summarised turns stay in
`turns` — `dropped` is **0** on both runs, `summarised` is 16 — so the rule
"compaction shapes what rides a prompt, never what is remembered" is intact.

### E.2.8 The decision, and what was set

The peer's rule: "if uncached is near the baseline and TTFT is near 213 ms +
15-50 ms per block, set per_turn as the code default and DEFAULT_MAX_BLOCKS=8".

* **Uncached near the baseline: yes, exactly.** 212-220 at every block count
  against 222. There is nothing left to remove.
* **TTFT near 213 + 15-50 a block: on the slope yes, on the level no.** The
  marginal block is 45 ms, inside the band; the level at eight blocks is 972 ms
  against a predicted 333-613. The prediction is missed by ~360 ms, and the miss
  is a fixed step over the first two blocks rather than a slope error.

**The decision is to set it**, and the reason is that the second bullet is a
miss against a prediction rather than against the alternative. At every ceiling
`per_turn` is between 1.6x and 2.4x faster to first token than the `spend_down`
arm at the same size, and at its *maximum* it is faster than `spend_down`'s
*minimum* (972 ms at eight blocks against 1,127 ms at two). Leaving the default
at `spend_down`/4 on the strength of a level that is 360 ms above a prediction
would keep the slower design at every point of the curve. The ~350 ms step is
recorded above so the planning session can re-take this from the plan.

What was set, all of it in this pass's own files:

* `brain/context/history.py`: `DEFAULT_LAYOUT = LAYOUT_PER_TURN`,
  `DEFAULT_MAX_BLOCKS = 8` (was 4), each with the numbers above under it.
* `deploy/brain.env.example`: `BRAIN_HISTORY_LAYOUT=per_turn`,
  `BRAIN_HISTORY_MAX_BLOCKS=8`, plus the two new summary knobs
  (`BRAIN_HISTORY_SUMMARY_MAX_TOKENS=384`, `_DEADLINE_S=30`).
* the live env, on the three anchor lines only: `BRAIN_HISTORY=1`,
  `BRAIN_HISTORY_MAX_BLOCKS=8`, `BRAIN_HISTORY_LAYOUT=per_turn`.
* `docs/rules/brain-core.md` section 8 and `REWRITE-PLAN.md` 6.1's history
  bullet, with the trade.
* the closing restart, **MainPID 1261260 at 22:35:27Z**, `/health` ok in 3 s.

**E.2.8.1 The shipped default, measured.** Ten turns on a fresh session
(`per-turn-final`) after that restart, on the code default rather than on an
env override — `bench/14/partE2/per-turn-final/03-ten-turns.{txt,json}`:

| n | blocks at send | cached | uncached | request-1 TTFT |
|---|---|---|---|---|
| 1 | 0 | 15,680 | 223 | 221 ms |
| 2 | 1 | 17,248 | 211 | 379 ms |
| 3 | 2 | 18,816 | 199 | 711 ms |
| 4 | 3 | 20,384 | 213 | **1,828 ms** |
| 5 | 4 | 21,952 | 216 | (two requests) |
| 6 | 5 | 23,520 | 197 | 920 ms |
| 7 | 6 | 25,088 | 197 | **1,762 ms** |
| 8 | 7 | 26,656 | 214 | 915 ms |
| 9 | 8 | 28,224 | 208 | 966 ms |
| 10 | 8 (the summary) | 26,656 | 1,887 | 1,477 ms |

`cached` reproduces the arm exactly; `uncached` (and `prompt`) sit 4 tokens
below it on every row, the one-message template overhead the arm's own probe
subtracted. Two of the nine first-token
times do not (turns 4 and 7), and that is E.2.12.8.

### E.2.9 The trade, said plainly

`per_turn` buys its first-token time with **verbatim memory** and with **two
background costs**, and both are real.

1. **The ceiling is now a count of turns.** Eight blocks under `spend_down` was
   ~12,500 tokens of transcript, roughly fifty exchanges; eight blocks under
   `per_turn` is **eight exchanges** verbatim, and everything older is one
   summary block. Most of the region is padding, by design — that padding is
   what makes the seal append-only. A design that padded to the *smallest*
   boundary that fits the transcript would keep the same first-token behaviour
   with many times the verbatim memory, at the cost of the brief's "one turn is
   one block" and of a re-warm that grows with the tail block; it was not
   measured here and is E.2.12's third item.
2. **One background warm per turn.** About one block of prefill plus a round
   trip, 1.4-3.1 s of wall time on Tier A at priority 0, after every terminal
   turn. On a robot that is talked to continuously this is a steady background
   load the `spend_down` design did not have.
3. **One Tier A completion per eight turns**, 26-29 s at priority 1, plus the
   1.5 s turn that straddles it.

And one consequence on the live robot that is worth stating before it surprises
anyone: **a restart now summarises the day.** `reachy`'s region rebuilds from
`turns` at every start; 462 rows is nine blocks, over the ceiling of eight, so
the first terminal turn after a restart fires a summary and the count restarts
at one. Under `spend_down`/4 a restart kept four blocks of transcript verbatim.
This is the ceiling rule doing what it is now defined to do, not a defect, but
it is a behaviour change on the live session.

### E.2.10 Files, tests and lint

```
bench/14/partE2/00-versions.txt            versions, units, model, HEAD
bench/14/partE2/01-env-before.txt          the env's history anchor lines before anything moved
bench/14/partE2/set_history_and_restart.sh the three-knob anchor sed, the import guard, the restart record
bench/14/partE2/run_turns.py               measure.py's ten inputs + the seal / warm / summary columns
bench/14/partE2/curve.py                   the rows -> 10-curve.txt and the tables above
bench/14/partE2/10-curve.txt               the curve, as produced
bench/14/partE2/20-final-restart.txt       the closing restart on the default that was set
bench/14/partE2/21-final-state.txt         the import check, the unit, the env anchor grep, /health
bench/14/partE2/per-turn-8/                the arm: 00-restart{,-2}.txt, 02/04-metrics, 03-twelve-turns.{txt,json}, 05-health-after.json, 06-arm-log.txt
bench/14/partE2/per-turn-8b/               the second run of the arm
bench/14/partE2/per-turn-final/            ten turns on the shipped default, after the closing restart

brain/src/brain/context/history.py         the layout, the interleaved seal, the summary, the first-seal fix, the new defaults
brain/src/brain/context/assembly.py        `history_layout` reaches the region; `layout` on /health
brain/src/brain/context/__init__.py        the new names exported
brain/src/brain/app.py                     the history hooks only: the three knobs, the store view hook,
                                           `per_turn_seal`, `summarise_history`, `reseal_history(throttle=)`,
                                           `/health.history_summary`
tests/rules/test_history.py                +16 tests for the layout (additive; the task 13 tests are pinned to `spend_down`)
deploy/brain.env.example                   the history section
docs/rules/brain-core.md                   section 8's history rule, rewritten for the two layouts
REWRITE-PLAN.md                            6.1's history bullet
docs/results/14-mind-slice-1.md            this section, appended
```

`docs/contracts/store.md` was **not** touched: the summary needs no `state` row
(E.2.12.4) and its `ledger` row is `source='gateway'`, a value the contract
already lists, so there is no migration.

**Tests.** `uv run pytest tests/rules/test_history.py tests/rules/test_context.py
tests/test_prefix_warm.py tests/rules/test_turn_integration.py -q` -> **123
passed** (46 in `test_history.py`, of which 16 are new: seal after every turn,
the open block empty as a byte identity, the ceiling as a turn count, the first
seal honouring the ceiling on both layouts, the summary replacement with a
scripted gateway, a failed summary keeping the region, a summary that is only
markup, the warm-in-flight race, the unthrottled per-turn seal, the store hook
firing on a reply and not on a user row, the two knob defaults, and
`spend_down`'s own behaviour kept as the contrast). `uv run ruff check` is clean
on every file this pass touched; `make lint` over the whole tree is **not**
clean, on `brain/mind_loop/` and `brain/turn/`, which are the other two
sessions' in-flight files and not this pass's.

### E.2.11 The robot's own region after the closing restart

`bench/14/partE2/21-final-state.txt`, 22:35:41Z, MainPID 1261260:

```
history (reachy): {"blocks": 9, "max_blocks": 8, "layout": "per_turn",
                   "turns": 462, "tokens": 14472, "dropped": 0, "reseeds": 1,
                   "summaries": 0, "sealed_entries": 400, "scale": 1.101,
                   "boundary_seq": 154}
prefix_warm: 1798 ms, prompt 30963, cached 29792, history 462 turn(s) / 9 block(s)
```

The first seal took the ceiling branch's estimate (8) and the alignment came
back at 9, which is the block the estimate is light by when `scale` is still 1.0
— under `per_turn` there is no second align, because the region over its ceiling
is exactly the state `needs_summary` describes. So the robot sits at nine blocks
with the summary **armed**, and the first thing anyone says to it will fire the
call in the background and restart the count. **`dropped` is 0**: nothing has
left the robot's prompt by the old rule, and nothing ever will under this
layout.

### E.2.12 Not verified

1. **What the ~350 ms over the first two blocks is.** Reproducible to 15 ms
   across two runs; not isolated. It is the difference between the brief's
   predicted 333-613 ms at eight blocks and the measured 972.
2. **A gap shorter than 1.5 s.** The warm never finished inside the gap and it
   never mattered (E.2.6); at some shorter gap the turn will pay the block, and
   that threshold was not found.
3. **Padding to the smallest boundary instead of one block per turn** (E.2.9.1),
   which on the argument in E.2.2 should give the same first-token numbers with
   many times the verbatim memory. Not measured; it is a plan question.
4. **The summary is not persisted.** It lives in the region, so a restart loses
   it and rebuilds from `turns`; the rebuilt region is over the ceiling and the
   first terminal turn writes a fresh one. That self-heals and needs no
   `state` row, so `docs/contracts/store.md` was not touched — but it means the
   robot can pay two summaries either side of a restart.
   **Superseded by D.10**, which ran after this pass though it stands earlier in
   this file: the summary **is** persisted to `state.history.summary.<session>`
   and adopted at the next start (D.10.4 change 6; D.10.5 measures the adoption
   twice), and `docs/contracts/store.md` carries the row. At the close of Part F
   `summary_failures` is 0 and `dropped` is 0.
5. **A spoken turn.** Text turns on `/robot` throughout, so `first_clause_hold`
   never engaged; these are the model's own first tokens, not first audio.
6. **A day boundary, and two sessions sealing at once.** The seal task is one at
   a time across sessions, with the owed session remembered; two live sessions
   talking simultaneously were not measured.
7. **The summary's quality.** Its size, cost and text are on the record (E.2.7,
   and `/health.history.summary_head` plus the `history: ... it wrote:` log
   line make it auditable from outside the process), but whether it keeps the
   right things over a long day was not scored.
8. **Two first-token outliers in the third run** (turn 4 at 1,828 ms and turn 7
   at 1,762 ms, on a region of three and six blocks whose `uncached` was 213 and
   197). Both runs of the arm are clean at those points; the third run was taken
   while the other two sessions' task 14 work was live in the same tree and
   process. Not explained here.

## Part F: on the robot

**The question, verbatim.** "Restart the brain with the slice, warm, and leave
the appraiser running with the yield rule in the winning state. Ten harness
turns as task 13's addendum ran them, plus one hour of the robot idle with the
loop running: appraisals per hour, proposals made and delivered, the mood
trajectory from the ledger, GPU power at 1 Hz, and any turn the loop delayed. If
Ryan is at the robot, ten spoken turns and one unprompted proposal heard."

**Ryan was absent**, so the two spoken items are not done and are recorded so.
Everything else was measured on 2026-09-07 **00:33-01:47 UTC**, one restart of
`brain.service` and no other unit touched. Raw: `bench/14/partF/`.

**The answer in one paragraph.** D.10.9's unexplained reply collapse is
diagnosed in F.0 and it is the **history region**, not the microphone: the STT'd
user text of the collapsed turns matches D.9's word for word, and the collapse
begins on the second turn after the first persisted summary was folded into
`reachy`'s region — row **1520**, "…", two completion tokens — and then feeds
itself, because `per_turn` seals each collapsed reply into the region as the
next turn's example. It is **transient**: it broke on its own at row 1560, before
this pass restarted anything, and Part F's ten turns answered in full sentences
on eight of ten. Those ten turns are task 13 addendum check 1 verbatim (no
fixture rows) and put first audio at **p50 4.631 s / p90 19.717 s** against check
1's 3.338 / 11.235 s, with both tails owned by things that are not the mind: one
turn spent 15.4 s of Tier A writing a `note_curiosity` tool call, one was
`admission:queued` behind a turn the robot's own microphone raised. **The hour
was not idle.** A fresh presence row is required for the loop to appraise at all
(F.3.0), and while it was up the Pi's microphone heard a live conversation in
the room: **67 `turns` rows, 33 terminal runs, none of them fed by this pass.**
The hour therefore measures the loop under ambient speech rather than under
silence, and it answers the brief's last question sharply: **the loop delayed 16
of 41 turns**, whose first-token time was **3,017 ms at p50 against 571 ms** for
the 25 that met no in-flight priority-1 Tier A call. The loop itself ran
**26 appraisals and 300 dedupes in 333 ticks**, timed out **6** times at its own
10 s deadline, made **no proposal at all** (no verdict was an `act`), moved mood
by **+0.0013 of valence and -0.018 of arousal** over four ledger rows, and cost
**16.28 W·h** of GPU with p50 power **11.98 W**.

### F.0 The "I hear you." collapse, diagnosed before anything was restarted

Full working, with every row id and every query, in
`bench/14/partF/05-collapse-diagnosis.md`. It was taken read-only
(`file:…hexapod.db?mode=ro`) between 00:33 and 00:36Z, while D.10's MainPID
1449528 was still the running brain, and before this pass's restart.

**The four turns the brief asks for**, matched by input WAV:

| | D.9 `appraiser-yield` | D.10 `appraiser-yield-recheck` |
|---|---|---|
| run | `raf0ba79c4d03` | `r9af67bdaad9e` |
| user row / STT text | **1481** "He is supposed to sign all the cheques of the concern." | **1545** "He is supposed to sign all the checks of the concern." |
| assistant row / text | **1482** "I've said it enough times to know: I'm not going to keep turning this over. … Otherwise, it's done. [EMOTION:confused] [LOOK:ryan]" | **1546** "[EMOTION:sad] [LOOK:ryan] I hear you." |
| prompt / cached / completion | 33,567 / 32,928 / **69** | 22,379 / 21,952 / **16** |
| ttft / total ms, requests, hold_s | 834 / 18,383, 2, 3.195 s | 620 / 2,145, 1, 0.0 s |
| run | `r9b331f51848f` | `r4f5d492947e6` |
| user row / STT text | **1483** "Thinking of all this, I went to sleep." | **1547** "Thinking of all this, I went to sleep." |
| assistant row / text | **1484** "[EMOTION:affectionate] [LOOK:ryan] Okay. Rest well, Ryan — I'll be right here when you're back." | **1548** "[EMOTION:affectionate] [LOOK:ryan] I hear you." |
| prompt / cached / completion | 33,653 / 32,928 / **15** | 24,002 / 23,520 / **18** |
| ttft / total ms, requests, hold_s | 1,496 / 8,646, 2, 2.463 s | 1,217 / 4,972, 1, 0.0 s |

**Ruled out, each with its evidence.**

1. **Not the input.** The user text of the collapsed turns is a full, well-formed
   sentence and matches D.9's word for word (1481/1545, 1483/1547, and
   1477/1539). The only difference across ten turns is `cheques` → `checks`, a
   homophone. So it is not STT under CPU or network load, not the VAD, and not
   the Wi-Fi path: the transcript that reached the model was the same
   transcript.
2. **Not the Self block's new lines.** `state.mind.mood` was last written
   22:50:27Z and `state.mind.soma` 22:45:27Z — both *before* D.9's arms
   (23:08-23:36Z), which answered in full sentences with exactly those rows in
   front of them. `mind.need_lane` and `mind.route` are 22:35:37Z.
3. **Not the appraiser's grounding or directive leaking into the voice
   session.** `system_context` reaches a run only from `Turn.system_context`
   (`turn/engine.py:1953`); the voice gateway sets none; the proposer runs on
   session `reachy-iv`; and the only turns that ever carried a directive on
   `reachy` are D.9's two delivery turns, rows 1499/1500 and 1503/1504 at
   23:34Z — before the collapse and absent from both re-check arms (no run in
   the 00:18-00:22 window has `admission_priority = 15`).
4. **The engine does not persist the assembled prompt.** `runs` carries token
   counts; `model_gateway` rows carry counts plus tier, priority, deadline and
   consumer; `gateway` rows carry `turn_marks`, `recall`, `decode_pacing`,
   `tool_loop`, `history_reseed` and `history_summary`. No prompt text and no
   per-block text is written anywhere. What **is** persisted, and is the answer,
   is `state.history.summary.<session>` — new in D.10 — plus the `turns` rows
   the region is rebuilt from.

**What did change, and when.** The collapse has a first row and it is **1520**.

| row | at (UTC) | what | completion tokens |
|---|---|---|---|
| 1513-1516 | 00:11:53-00:12:24 | full replies ("That's the nineteenth. I'm holding it…") | 9, 21 |
| — | **00:12:56.9** | **the first persisted summary lands**: the oldest 142 of 284 turns → one block of 1,004 chars, 4,624 prompt / 237 completion, 23.8 s of a 65.6 s deadline; region re-sealed 8 blocks → 3 | — |
| 1517/1518 | 00:14:12 | "[EMOTION:sad] [LOOK:ryan] I hear you, Ryan. I'm right here — what's on your mind?" | 11 |
| 1519/**1520** | 00:14:33 | **"…"** — `ra586255727db`, 496 ms total | **2** |
| 1521/1522 | 00:14:46 | **"I hear you."** | 5 |
| 1525-1538 | 00:15:34-00:16:53 | **seven consecutive exchanges, every reply exactly "I hear you."** | 5 each |
| 1560 | 00:21:12 | "And what did they say she was like?" — **the collapse ends on its own** | 22 |

**The mechanism, as far as the store supports it.** `state.history.summary.reachy`
is ten lines and **every one is a line about what Ryan said** — "Ryan recites
literary fragments…", "Ryan states…", "Ryan mentions…", "Ryan repeats…". Three
properties follow, all of them consequences of D.10's fix and none of them a
defect in it:

1. **It replaces the transcript that carried the robot's own voice.** Before the
   summary the region was 9-11 blocks (14,478 → 16,603 tokens, D.9.2) of
   verbatim exchanges — several hundred examples of how this robot answers.
   The summary prompt (`context/history.py:265-282`) asks to "Keep names,
   numbers, preferences, commitments and anything the person asked to have
   remembered": a prompt about *facts*, and on this corpus the facts are all
   Ryan's. Nothing in it asks for the robot's own register to be preserved.
2. **It says, ten different ways, that the input is a stream of non-sequiturs.**
   The strongest completion for the next such fragment is a minimal
   acknowledgement.
3. **The verbatim tail then confirms it.** The fold takes the oldest half and
   `per_turn` seals one turn per block, so the region behind the summary is
   short and gets shorter at every fold: by row 1539 — the yield re-check arm's
   first turn — every verbatim exchange left in the region (rows 1525-1538) is
   `fragment` → `"I hear you."`. That is a fourteen-line few-shot demonstration
   of the collapsed reply, sealed there by the collapse itself.

Two facts consistent with that and with nothing else: the prompt token count
**falls** across the collapse (33.5k → 17.7-28.7k), so the model had *less*
context rather than more; and `decode_pacing.requests` falls 2 → 1 with
`hold_s` 0.0, which is not a cause but the arithmetic of a reply that ends
inside the first burst.

**What F.0 does not settle.** The summary is one variable with two halves — that
it *replaces* the verbatim region, and *what it says* — and no live row separates
them; the clean experiment is an arm with the summary block suppressed and the
same short verbatim tail, which is a code change this pass may not make. And the
LibriSpeech corpus is a third variable: ten unrelated literary sentences repeated
five times is a conversation no real speaker would hold, and it is what taught
the summariser the word "recites".

### F.1 The restart, and the state it came up in

One restart, `brain.service` only, behind the import guard, at **00:36:17.751Z**;
`/health` `status: ok` **4 s** later. `bench/14/partF/00-preconditions.txt`,
`00-versions.txt`, `02-restart.txt`, `03-health-after-restart.{json,txt}`,
`04-startup-log.txt`.

| | |
|---|---|
| box | `gx10-1`, Linux 6.17.0-1032-nvidia aarch64, Ubuntu 24.04.4 LTS |
| HEAD at the start | **`27105b9`** (`c0f1c6f` before the rebase) "Task 15 Part D: GX10 link address 192.168.88.1/24 set on Wired connection 3, robot at .2 answers" — the brief named `6ab9d7a` (`ec45a10`); the task 15 session committed twice more while this pass was reading. Working tree dirty in `bench/16/` (task 16), `bench/14/partF/` (this pass) and an untracked `base/ros2_ws/src/` |
| GPU / driver / CUDA | NVIDIA GB10, `580.173.02`, CUDA 13.0 V13.0.88 |
| uv / python | `uv 0.12.9`, Python 3.12.14 — never the system python |
| Tier A / B / TTS / STT | `tier-a` = `unsloth/Qwen3.8-27B-NVFP4` (MainPID 2306 since 05:51:50Z), `tier-b` = `Qwen/Qwen3.5-4B` (42210), `tts-qwen3-vc` (202095), `stt-nemo-speech` (43533) — **none restarted, none touched**, before or after |
| the robot | Pi at **10.0.0.43**, reaching the brain over **Wi-Fi** on `10.0.0.44:18792` and `:18800` (`ss` shows both sockets established); `ping` 1.708 / 3.303 / 4.746 ms min/avg/max, which is task 15's Wi-Fi figure and not the 88 ms D.10.1 carried from tasks 07/09 |
| brain, after | **MainPID 1481302**, `NRestarts=0`, active since **00:36:18Z** |
| knobs (anchor grep, the five named lines only) | `BRAIN_MIND_LOOP=1`, `BRAIN_MIND_YIELD=1`, `BRAIN_HISTORY=1`, `BRAIN_HISTORY_MAX_BLOCKS=8`, `BRAIN_HISTORY_LAYOUT=per_turn`; env file **106 lines, `600 ryan`, not written by this pass** |
| another agent | task 16 is building ROS 2 containers on the CPU throughout (three `ros` containers up, load average 2.8-3.4). It does not touch the GPU: `nvidia-smi --query-compute-apps` shows only the two vLLM engines, the STT and the TTS. `bench/14/partF/06-concurrent-load.txt` |

**The startup lines the brief asks for** (`04-startup-log.txt`):

* `store: … (schema version 7)`; `schema_version` **7** on `/health`.
* `tools: 4 core families registered (camera, deep_think, memory, web), 7 tool(s)`.
* `context: prefix aligned 13981 -> 15680 tokens (+1699 padding, 10 block(s) of 1568, block size from metrics, 7 tool(s) counted)`.
* `turn: decode_pacing=first_clause_hold (request 1 40 tokens, abort on, hold 4.0 s max, release event)`.
* `mind: loop built, appraiser on tier a at priority 1 (deadline 10 s, 90 max tokens, prompt 18353 chars)`, then **all ten jobs registered** — `mind_mood, mind_soma, mind_drives, mind_taste, mind_rhythm, mind_route, mind_appraise, mind_residents, mind_propose, mind_deliver` — into a scheduler of **16 jobs**.
* `history: per-turn sealing armed (layout=per_turn, ceiling 8 turn(s))` and
  **`history: session reachy adopted the persisted summary (564 turn(s) up to row 1524, 623 char(s))`** — D.10's persistence doing its job across a restart this pass did not plan for it.
* **warm**: `prefix_warm` `ran: true, ok: true`, **1,860 ms**, prompt 17,452 / cached 15,680 / 8 completion, `history_turns` 40 / `history_blocks` 1.
* `integrations`: three built, all **unreachable** (`integrations.env` does not exist) — the status lines the Self block renders.
* console: `serving /console/`, API on `/api` with a token; `http://10.0.0.44:18792/console/` answers **200**.
* voice: `serving /v1/realtime`, and the Pi's socket reattached **1.0 s** after startup completed (`voice: socket open on session reachy`).
* `/health.mind` at the start: `enabled: true`, hold block present with `enabled: true` and every counter 0, `last_tick.state: "absent"`.

### F.2 Ten harness turns, as task 13's addendum ran them

`bash bench/14/partF/run_turns.sh partF-ten-turns`, **00:37:35-00:42:43Z**, into
`bench/14/partF/turns/`. It is `bench/14/partD/run_arm.sh` with the restart and
**the presence fixture removed**, which is what check 1's "the brain as it will
actually run" means: no `fixture_rows.py`, no keepalive, ten recorded
LibriSpeech utterances fed to the brain's own microphone socket by
`bench/10/mic_feed.py --drive-speak 0` on `bench/10/inputs.tsv`, the Pi's driven
socket the only speaker, then `pi_summary.py --ssh` (read-only journal, 0
unmasked secrets) and the four arm tables. `mic_feed` exited **0**, 10 of 10
utterances produced a run, **10 of 10 reached FINAL**, and the gate trace was
`presence:daemon-stale rest:awake floor:solo` on every one — the solo bypass, so
**zero** Tier B floor-classifier calls, exactly as check 1.

**The room row was left exactly as D.10 left it** and is recorded before the
first turn (`turns/01-room-row-as-found.txt`): the payload's `ts` was
2026-09-07T00:21:18.535Z, **977 s old** at 00:37:35 against `ROOM_FRESH_S` 360,
`FLOOR_N_PRESENT_FRESH_S` 90 and `VOICE_PRESENCE_FRESH_S` 60. So the mind loop
was **presence-gated `absent` for the whole of the ten turns** and made no
appraisal — which is what this box does today with no perception, and is the
honest reading of "the appraiser running": the jobs tick, the valve works, and
the model call is skipped.

#### F.2.1 Per turn

`reply` is the persisted assistant text. `TTFT` is the chain's
`send → first delta` off the mic socket's own `turn_marks` row (the number task
12 D.4 and task 13 quoted); `total` is `eos → audio.end`.

| # | run | STT text | reply (chars) | reply, first words | TTFT s | eos→audio s | first clause→audio s | total s | underruns | prompt / cached / uncached | requests | hold s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r5010d2cabc75` | Mother dear father, do you hear me? | 45 | "[EMOTION:surprised] [LOOK:ryan] **I hear you.**" | 1.765 | 3.422 | 0.953 | 5.14 | 0 | 17,668 / 17,248 / 420 | 2 | 0.837 |
| 2 | `r9f86d8125fc5` | Why should I rust and be stupid and sit in an action because I am a girl? | 195 | "Why? You shouldn't, that's the whole point — rust and stupidity aren't a requirement attached to being a girl…" | 1.676 | 3.172 | 0.997 | 20.05 | 3 | 19,248 / 18,816 / 432 | 2 | 0.887 |
| 3 | `r50e14fd536a9` | He is supposed to sign all the cheques of the concern. | 37 | "[EMOTION:sad] [LOOK:ryan] **I hear you.**" | **17.256** | **19.717** | 1.708 | 21.20 | 2 | 21,007 / 20,384 / 623 | 1 | 0.000 |
| 4 | `r6be43d0e75d9` | Thinking of all this, I went to sleep. | 127 | "Sleep — that's the part where the whole letter finally happens. Are you reading this through now?" | 1.630 | 4.175 | 0.931 | 14.14 | 3 | 22,394 / 21,952 / 442 | 2 | 0.817 |
| 5 | `r0a40b143242d` | The proof was in three long slips. I had left them all together. | 126 | "The proof in three long slips — that's the part I keep waiting for. What did they actually show?" | 1.638 | 3.624 | 0.597 | 8.40 | 0 | 23,941 / 23,520 / 421 | 2 | 0.848 |
| 6 | `r52635bad7f4e` | Yes, but that's just the beauty of her passion. | 97 | "\"Her\" — that's the word doing all the work. Who's she, in this one?" | 12.887 | 18.250 | 2.594 | 26.94 | 2 | 27,167 / 26,656 / 511 | 2 | 2.375 |
| 7 | `rb0dca298c6b3` | The letter ran as follows. | 172 | "\"The letter ran as follows\" — and then? It's been four rounds of me asking…" | 6.093 | 11.330 | 3.726 | 27.69 | 2 | 28,689 / 28,224 / 465 | 2 | 3.611 |
| 8 | `rb4eb2bc99f4d` | Seeing that I am so fine. | 82 | "Well, fine is a good thing to be. What's the occasion?" | — | — | 0.916 | — | 0 | 17,653 / 17,248 / 405 | 2 | 0.809 |
| 9 | `r1173eb94f302` | They asked him to come to see them in Chelsea, and they spoke very tenderly of Hilda | 193 | "So they wanted to meet him, and Hilda came up — tenderly. That's the kind of line that means something's off…" | 4.506 | 10.593 | 4.629 | 29.13 | 4 | 20,832 / 20,384 / 448 | 2 | 4.001 (`cap`) |
| 10 | `rf406e79e09ee` | In the silence, their dark fire kindled the dusk into a tawny glow. | 159 | "The \"dusk\" version, then — I'll take that one…" | 1.603 | 4.631 | 0.913 | 19.43 | — | 22,399 / 21,952 / 447 | 2 | 0.801 |

Turn 8 is the one turn whose mic row is not anchored on `speech_end`
(`clean = n`) — task 10's rule, kept — so it is out of the percentiles. Turn 10's
Pi row landed after the journal pull, so it has no underrun count.

**Appraisals during: 0. Held fires during: 40** (`mind_appraise` 20,
`mind_residents:intents` 20). **Holds 12, releases 12, expiries 0**, 170.5 s of
hold over the arm, `last_release: audio.end`. **No delivery run** (no `runs` row
below priority 100) and **no proposal**. One run was `ABORTED` and it is not the
mind's: `r22c28518cc4e` at 00:39:47, an ambient turn the robot's own microphone
raised ("Lettuce, tomato salad."), superseded 4.2 s later by the next ambient
turn at the same priority. That the hold still fired 40 times with the loop
presence-gated is the design working as D.4 describes: the scheduler refuses the
ambient fire before the handler ever asks about presence.

**The two long turns are both explained and neither is the loop.**

* **Turn 3, 17.256 s**: the model wrote a **`note_curiosity` tool call**
  (`tool_calls` row at 00:38:50.342Z, "Which book is Ryan reciting these lines
  from…"). The first Tier A request spent **15.4 s on 118 completion tokens**
  producing the call, the tool ran in 4 ms, and the second request wrote the
  16-token reply. `/metrics` read `running 1, waiting 0` for the whole of it, so
  nothing was queued behind anything.
* **Turn 6, 12.887 s**: `admission:queued` — it arrived while the ambient turn
  `rda635f693c95` held the slot, and the engine queued it at equal priority.

Only **one** Tier A priority-1 call was made in the whole five-minute window: the
history summariser at 00:40:24-00:40:50 (711 prompt / 156 completion, **26.2 s
of a 63.5 s deadline, no error**). It overlaps audio by wall span because it was
already in flight when the reply started — the documented straddle — and the
turn it straddles, turn 7, has the arm's third-longest TTFT at 6.093 s.

#### F.2.2 The percentiles, against D.10's re-check arms and task 13's check 1

| | **task 13 addendum check 1** | **D.10 `appraiser-off-recheck`** | **D.10 `appraiser-yield-recheck`** | **Part F** |
|---|---|---|---|---|
| when | 2026-09-06 20:49Z | 2026-09-07 00:15Z | 2026-09-07 00:18Z | 2026-09-07 00:37Z |
| knobs | no loop in the tree | `LOOP=0 YIELD=1` | `LOOP=1 YIELD=1` | `LOOP=1 YIELD=1` |
| presence fixture | **none** | fresh, 30 s | fresh, 30 s | **none** |
| the loop, during | — | off | present, appraising | **`absent`, gated** |
| link to the robot | wired, 3 ms | Wi-Fi | Wi-Fi | Wi-Fi, 3.3 ms measured |
| turns / reached FINAL | 10 / 10 | 10 / 10 | 10 / 10 | **10 / 10** |
| replies that were "I hear you." | 0 / 10 | 9 / 10 | 9 / 10 | **2 / 10** |
| **eos → first audio p50** | **3.338 s** | 2.254 s | 6.484 s | **4.631 s** |
| eos → first audio p90 | 11.235 s | 14.997 s | 10.283 s | **19.717 s** |
| eos → first audio min / max | 2.385 / 11.235 | 1.287 / 14.997 | 3.625 / 10.283 | **3.172 / 19.717** |
| first clause → first audio p50 | 0.918 s | 1.145 s | 3.751 s | **0.997 s** |
| send → first delta (TTFT) p50 | 1.424 s | 0.424 s | 1.882 s | **1.765 s** |
| eos → final p50 | 0.393 s | — | — | **0.393 s** |
| underruns / chunks | 21 / 10,242 | 8 / 1,144 | 12 / 742 | **16 / 3,234** |
| **underruns per 100 chunks** | **0.205** | 0.70 | 1.62 | **0.49** |
| prompt / cached tokens p50 | 29,130 / 28,224 | — | — | **22,394 / 21,952** |
| uncached per request p50 / over the 500 budget | — | — | — | **223.5 / 1 request of 19** |
| requests per turn p50 | 2 | — | — | **2** |
| recall total ms p50 / over deadline | 22.9 / none | — | — | **27.8 / none** |
| Tier B floor-classify calls | 0 / 10 | — | — | **0 / 10** |
| appraisals ran / timed out | — | 0 | 7 / 4 | **0 / 0** (gated absent) |
| held ambient fires | — | — | 8 | **40** |
| holds / releases / expiries | — | — | 24 / 24 / 0 | **12 / 12 / 0** |
| `history_summary` calls / failed | — | 1 / 0 | 1 / 0 | **1 / 0** |
| delivery runs (priority 15) | none | none | none | **none** |
| GPU power p50 / p90 / max | 34.97 / — / 79.95 W | 32.85 / — / 79.50 W | 35.90 / — / 75.56 W | **35.98 / 56.42 / 75.25 W** |
| `/metrics` running / waiting max | 2 / 1 | 2 / 0 | 3 / 1 | **2 / 1** |
| `tier-a` journal ERROR / Traceback | 0 | 0 | 0 | **0** |

**How to read that row of first-audio numbers, honestly.** Part F's 4.631 s sits
between check 1's 3.338 s and D.10's yield arm's 6.484 s, and the three are not
like for like in three ways that are all on the record: check 1 ran on the wired
link with a 462-turn verbatim region and **no** summariser; D.10's arms ran on
nine-of-ten three-word replies; Part F's replies are full sentences again (median
reply **127 characters** against D.10's 12) on a region that is summarised every
eight turns. The **p90 of 19.717 s is one turn**, and that turn wrote a tool call.
Take the tool-call turn and the queued turn out and the seven that carry a
number are
3.172-11.330 s with a p50 of 4.175 s. What can be said cleanly: **the reply
collapse did not reproduce** (2 of 10 against 9 of 10), **underruns are 0.49 per
100 chunks**, between check 1's 0.205 and D.10's two arms, **nothing was over the
recall deadline, nothing over the token budget but one continuation request, and
Tier A logged no error.**

### F.3 One hour idle, with the loop running

`bash bench/14/partF/idle_hour.sh 3600`, **00:44:39-01:44:39Z**, into
`bench/14/partF/hour/`. Four background processes, four pid files, four
`kill <pid>`; **no `pkill`, no pattern, at any point** (`hour/samplers.txt`, and
`99-final-state.txt` confirms all eight pids this pass started are gone).

#### F.3.0 The presence question, answered from the code and then from the box

The brief asks what the loop does with **no** room row.
`residents.present_now` (`brain/src/brain/mind_loop/residents.py:118`) fails open
to *present* only when the row is **missing or unreadable**:

```
if row is None:  return Presence(True,  "no room row (fail open until Phase 4)")
ts = epoch(row.get("ts"))
if ts is None:   return Presence(False, "room row has no ts")
```

**This store has had a `state.room_now` row since task 11**, so the fail-open
branch is unreachable on this box: a row that exists is judged by `IV:103-122`
verbatim, and D.9.10's `--clear` left `{}` behind, which has no `ts` and reads
**absent**. `/health.mind.last_tick.state` was `"absent"` at the restart and
`mind.loop.why` reads `"room row has no ts"`. **So the idle hour needs a presence
row**, and it used `bench/14/partD/presence_row.py` — one `state` row,
`people: 1, unknowns: 0`, the floor gate's solo bypass — refreshed every 30 s by
`presence_keepalive.sh` and **cleared at the end**
(`hour/02-presence-first-write.txt`, `hour/04-presence-cleared.txt`). Without it
the hour would have measured 0 appraisals, 0 proposals and a flat mood, which is
the cost of the loop doing nothing, not the loop.

#### F.3.1 The hour was not idle

Nothing was fed to the robot after 00:42:43Z. The Pi's own microphone was open
the whole hour with VAD on, and it heard **a live conversation in the room**:
**67 `turns` rows, 94 `runs` rows, 33 terminal runs**, in four bursts (00:53,
01:06, 01:31-01:33, 01:37-01:44). The transcripts are people talking about a
game, a Steam friend code and a Discord call — nothing this pass sent, and
nothing addressed to the robot by name, but every one of them passed
`presence:present rest:awake floor:solo` and got a reply out loud. Fourteen of
the 33 runs ended `FINAL` and **19 ended `ABORTED`**, which is the equal-priority
coalescing of overlapping speech, not the mind: no run in the hour was below
priority 100.

That makes the hour **an ambient hour, not a silent one**, and every number below
should be read as "the loop under a room that is talking". It also makes the
brief's last question answerable, which a silent hour would not have.

#### F.3.2 Appraisals per hour

| counter | delta over the hour | per hour |
|---|---|---|
| `ticks` | **333** | 333 |
| `deduped` | **300** | 300 |
| `appraised` (ran) | **26** | 26 |
| `unreachable` (the 10 s deadline) | **5** in the counters, **6** ledger rows | ~6 |
| `absent` | 1 | 1 |
| `held` (handler-side) | 0 | 0 |
| `acts` | **0** | 0 |
| `contract_failures` | **0** | 0 |

`source='appraiser'` ledger rows in the window: **32** calls, of which **26 ok**
and
**6 `DeadlineExceeded: tier a: deadline of 10.0 s passed`**. Latency of the 26
that answered: **p50 4,347 ms, p90 6,279 ms, max 9,901 ms** — the p50 is Part
C's 4.34 s to the millisecond, on a live box a day later. The six failures are
the same shape D.10.6 saw (4 of 11) and D.9 saw with the rule off (2 of 15); at
p50 4.3 s and max 9.9 s the 10 s deadline is being clipped by a distribution
whose tail reaches it, and **that is the appraiser's own knob, still unexplained,
and still the first thing to look at now that the summariser is not competing**.

333 ticks in 3,600 s against a 10 s cadence is 92.5 % of the fires the job could
have had; the missing 7.5 % is the **24** `mind_appraise` fires the scheduler
refused (below) plus three the hour's edges cost -- 333 + 24 = 357 of 360, or
99.2 %. The 48 in F.3.3 is both ambient jobs, half of them the intent
extractor's.
**26 appraisals an hour is one every 138 s**, and the ratio that produces it is
the brief-key dedupe: **300 of 333 ticks were deduped**, because in a room where
nothing the brief can see changes for minutes at a time the normalised brief is
byte-identical and the rule is not to pay Tier A for it.

Every model call the hour made, by consumer:

| consumer | calls | tier | prio | errors | wall ms p50 | max |
|---|---|---|---|---|---|---|
| `recall.write` | 60 | embed | 1 | 0 | 19 | 84 |
| `turn` | 49 | a | 0 | 34 (cancelled streams, F.3.7) | 3,336 | 20,348 |
| **`appraiser`** | **32** | **a** | **1** | **6** | **4,501** | 10,005 |
| `warm` | 29 | a | 0 | 0 | 3,738 | 10,999 |
| `mind.intent` | 26 | b | 1 | 0 | 2,296 | 7,304 |
| `recall` | 14 | embed | 0 | 0 | 27 | 44 |
| `history_summary` | 4 | a | 1 | 0 | 25,082 | 30,874 |

#### F.3.3 The hold, and the fires it refused

| | before | after | over the hour |
|---|---|---|---|
| `held_count` | 40 | 88 | **48 ambient fires refused** |
| `held_by` | 20 + 20 | 44 + 44 | **24 `mind_appraise`, 24 `mind_residents:intents`** |
| `holds` / `releases` | 12 / 12 | 46 / 46 | **34 / 34** |
| `expiries` | 0 | 0 | **0** — `HOLD_MAX_S` never fired |
| `total_hold_s` | 170.5 | 423.1 | **252.6 s**, 7.0 % of the hour |

`held_by` has **no `gateway:` entry**, as in D.10.6: the scheduler's gate caught
every ambient job fire and the gateway's own gate never had to. Thirty-four
holds for 33 terminal runs plus one delivery-shaped release is one hold per
reply, and every one released.

#### F.3.4 Proposals made and delivered: none

`proposals` is `made 0, delivered 0, consumed 0, declined 0, pending {}` at both
ends, `counters.acts` **0**, and there is **no run in the hour below priority
100**. The reason is upstream of delivery and is on the record row by row: of the
26 appraisals that answered, the route's verdicts were **`hold` 16, `note` 7,
`feel` 3, `act` 0** (`source='route'`, 26 decisions). With no `act` the proposer
job is never armed, nothing is spooled, the idle push has nothing to push, and
`mind_deliver` never fires. Act pressure over the hour: first 3.263, p50 3.860,
max 9.205, last 5.330 — against a room whose need lane never left `below floor`.

**So no unprompted proposal was made and none was heard.** The one thing in the
spool is D.9's emptied `mind.proposal.ritual` row (`{}`, 23:34:29Z). The
end-to-end delivery path is proven live in D.9.8 (`p1a07912c939` delivered,
preempted, re-delivered and consumed once) and in Part C's tests; what Part F
adds is that **on an ordinary hour of ambient conversation this appraiser
produces no act at all**, which is the loop's own thresholds behaving, not a
fault, and is the number to move if the robot is ever to speak first.

#### F.3.5 The mood trajectory, from the ledger

Four `source='mood'` rows (`event: "mood_history"`, one per `mind_mood` fire at
900 s):

| at (UTC) | label | valence | arousal | boredom | frustration | v | a |
|---|---|---|---|---|---|---|---|
| 00:51:18 | bright | +0.2694 | 0.6732 | 0.000 | 0.0553 | ▁ | █ |
| 01:06:18 | bright | +0.2698 | 0.6664 | 0.000 | 0.1585 | ▃ | ▅ |
| 01:21:18 | bright | +0.2703 | 0.6603 | 0.000 | 0.1412 | ▆ | ▃ |
| 01:36:18 | bright | +0.2707 | 0.6549 | 0.000 | 0.1258 | █ | ▁ |

Valence `▁▃▆█` **+0.2694 → +0.2707** (+0.0013 over the hour); arousal `█▅▃▁`
**0.6732 → 0.6549** (-0.0183); the label is **`bright` at every tick**; boredom
stays at exactly 0.0 because the room was never empty; frustration rises to
0.1585 at 01:06 — the burst of five interrupted ambient turns — and then decays
0.1585 → 0.1412 → 0.1258, which is the ramp's own half-life doing what rule
30's constants say it should. Arousal falling and valence flat is the circadian
baseline pulling down through a Sunday evening, and it is the only trajectory a
mood tick every 900 s can draw: **four points is what an hour buys**, and the
resolution of this measurement is 15 minutes, not the 10 s the appraiser runs at.

`state.mind.mood`'s row carries the drives snapshot and it is all zeros
(`social`, `restless`, `competence` = 0.0, chronic likewise); `mind.need_lane` is
`lane: null, why: "below floor"`, bands `low/low/low`; **`source='soma'` rows in
the hour: 0** — no vital changed status, so no beat was minted, which is rule
94's "a healthy body prints nothing at all". `source='taste'`, `'rhythm'` and
`'intent'`: **0 rows each** (taste runs its dry-run path, rhythm writes only on a
deviation, the intent extractor writes `turns`-derived state and not a ledger
row).

#### F.3.6 History over the hour

**4 summaries, 4 completions, 0 failures**: 30.9 s, 29.9 s, 25.1 s and 17.7 s of
wall on deadlines sized from their own input (the deadlines themselves are not in
the hour's data), against D.9's 34 failures in 34 attempts.
**30 reseals** in the pattern `grew×7 → summary → grew×7 → summary → …`, which is
`per_turn` at a ceiling of eight doing exactly what E.2.9 says it does: **one
Tier A completion per eight turns**. `/health.history` over the hour: blocks
5 → 3, turns 38 → 22, tokens 783 → 356, `summaries` 1 → 5, `summarised`
592 → 674, `summary_upto` 1552 → 1634, `summary_failures` **0 → 0**,
`summary_deferred` 3 → 6, `reseeds` 13 → 43. The **three** deferrals in the hour
— nine over the whole session, counted from `99-final-state.txt` at 01:47Z and
not from the hour's own window — are the summariser asking the valve and standing
down while the robot spoke,
which is the cheap half of D.10.3.

**And a cost that is now visible on a busy hour**: 4 summary calls of 17.7-30.9 s
plus **29 background prefix warms of 2.1-11.0 s** (`consumer='warm'`, p50 3,738
ms), all on Tier A, is E.2.9's "two background costs" measured in service for the
first time. Neither is held by the yield rule — the warm is priority 0 by
construction and the summary asks the valve but is not cancelled once in flight.

#### F.3.7 Any turn the loop delayed: sixteen

`bench/14/partF/hour/08-delayed-turns.md`. For each `consumer='turn'` model call,
its span is `[ts − total_ms, ts]` and its first token lands at
`start + ttft_ms`; the question is whether an `appraiser` or `history_summary`
call (Tier A, priority 1) was in flight anywhere in between.

| turn calls | n | TTFT ms p50 | p90 | min | max |
|---|---|---|---|---|---|
| **with** a priority-1 Tier A call in flight before first token | **16** | **3,017** | 4,811 | 628 | 6,842 |
| **without** | 25 | **571** | 2,065 | 264 | 3,557 |

**Sixteen of forty-one turns met an in-flight priority-1 Tier A call, and their
first-token time is 2.4 s worse at the median.** **Ten** met an appraiser call,
**seven** met the summariser, and one (`01:06:37.474`) met both — nine
appraiser-only, six summariser-only. This is not the yield rule failing —
it is the case the yield rule was written not to cover, stated in D.9.5 and
D.10.6 and now measured in the direction that costs something: **the valve is
asked at the fire and before the call, never mid-call**, so an ambient call that
started while the room was quiet is still running when the next person speaks,
and the turn waits behind it. The hold stops the *next* one; it cannot recall the
one already out. Worked examples, verbatim from the table: `01:06:27.442` waited
4,105 ms with 2.4 s of appraiser overlap; `01:32:41.977` waited 6,842 ms with
6.8 s of appraiser overlap; `01:43:04.783` and `01:43:05.031` never got a first
token at all before being superseded.

The remedy is a design question this pass may not answer and does not: either the
ambient call is made cancellable at the hold (which D.1 rejected on the grounds
that a hold that is never cleared is worse than a hold never taken), or the
appraiser's 10 s deadline is cut so a straddle costs less than it does at
p50 4.3 s, or the room's first *partial* transcript takes the hold rather than
the first streamed token of the reply. Recorded as the finding, with the number.

Two other things worth naming, since the hour was busy:

* **The 6 appraiser timeouts land in the busy stretches** — the `unreachable`
  ticks are at 01:07:10, 01:07:40, 01:32:11, 01:33:11, 01:43:12, 01:43:42 and
  01:44:12, so 01:31-01:33 is a third stretch alongside 01:06-01:07 and
  01:43-01:44 — which is the other side of the same contention: a priority-1 call
  behind three priority-0 turns does not finish in 10 s.
* **Nothing was preempted by the mind and nothing of the mind's was preempted.**
  Every abort in the hour is a voice turn superseding a voice turn.

#### F.3.8 GPU, the box, and the ledger's growth

**GPU at 1 Hz, 3,600 samples over 3,600 s** (`hour/gpu.csv`):

| | value |
|---|---|
| power p50 / p90 / p99 / max / min | **11.98 / 34.19 / 63.23 / 81.62 / 11.02 W** |
| **energy over the hour** | **16.28 W·h** (mean 16.28 W) |
| temperature p50 / max | 45 / 70 °C |
| utilisation p50 / p90 / max | 4 / 96 / 96 % |
| `/metrics` running / waiting max (3,525 samples) | **3 / 2** |
| `tier-a` journal ERROR / Traceback / CRITICAL lines in the window | **0** (of 1 line total) |

The p50 of **11.98 W** is the number to keep: with two vLLM engines resident, the
STT and the TTS up, and an inner-voice loop ticking three jobs every ten seconds,
**the median second of this hour drew twelve watts**, and the p90 of 34 W is the
conversation, not the loop. 16.28 W·h is 0.39 kWh/day if every hour looked like
this one.

**Ledger row growth, the quiet-job rule's proof** (`hour/00-store-before.txt`,
`05-store-after.txt`):

| source | rows in the hour | rows/hour |
|---|---|---|
| `gateway` | 228 | 228 |
| `model_gateway` | 212 | 212 |
| `scheduler` | 42 | 42 |
| `appraiser` | **31** | 31 |
| `route` | **26** | 26 |
| `mood` | **4** | 4 |
| `integration` | 1 | 1 |
| `memory` | 1 | 1 |
| **all** | **545** | **545** |

The `appraiser` row is the store census's **31** (`05-store-after.txt`, 72 − 41),
which is what sums to 545. F.3.2's **32** is the *call* count from
`06-hour-tables.md` (26 ok + 6 `DeadlineExceeded`); the one call whose row falls
outside the census window is the difference, and it is why "58 rows an hour of
the mind reasoning about itself" below is 57 on the census's own arithmetic.

plus 67 `turns`, 94 `runs` and 1 `tool_calls` row. Of the 42 `scheduler` rows,
**40 name a mind job and all forty are the four long-cadence ones** —
`mind_soma` 12, `mind_drives` 12, `mind_mood` 8, `mind_taste` 8, two rows a fire.
**Zero** come from `mind_appraise`, `mind_route`, `mind_residents` or
`mind_rhythm`, which between them fired about **1,100 times** in the hour. That
is C.2's quiet flag, measured: without it those four alone would have added
~2,200 rows an hour, ~53,000 a day, to a table `docs/contracts/store.md` rule 2
never prunes. What the mind actually records per tick is the 32 `appraiser` and
26 `route` rows — **58 rows an hour of the mind reasoning about itself**, which
is the rate the design intends.

### F.4 The state the brain is left in

`bench/14/partF/99-final-state.txt`, `99-final-health.json`, 01:47Z.

* **`brain.service` MainPID 1481302 since 00:36:18Z**, `NRestarts=0`,
  `ActiveState=active`, `/health` **ok**, `schema_version` **7**, prefix 15,680
  tokens. **One restart this pass, recorded, behind `import brain.app`.**
* **`BRAIN_MIND_LOOP=1`, `BRAIN_MIND_YIELD=1`** — the winning state D.9.10 and
  D.10.8 left, unchanged; `BRAIN_HISTORY=1`, `BRAIN_HISTORY_MAX_BLOCKS=8`,
  `BRAIN_HISTORY_LAYOUT=per_turn`. The env file is **106 lines, `600 ryan`, and
  this pass did not write to it at all**.
* The four engine units are on their pre-task starts: `tier-a-vllm` 2306,
  `tier-b-vllm` 42210, `tts-qwen3-vc` 202095, `stt-nemo-speech` 43533. **None
  restarted, none touched.**
* **The presence fixture is cleared**: `state.room_now` is `{}` again, writer
  `bench.14.partD.presence`, and `/health.mind.last_tick.state` is back to
  `"absent"`. Ryan is not in the room and the store does not say he is.
* `/health.mind.hold`: **73 holds, 72 releases, 0 expiries**, `held_count` 98,
  470.9 s of hold since the restart. (It reads `active: true` at 01:47 because
  the room was still talking to the robot as this was written.)
* `/health.history`: blocks 2, turns 28, `summaries` **7**, `summarised` 714,
  `summary_upto` 1674, `summary_failures` **0**, `dropped` 0.
* Console: `http://10.0.0.44:18792/console/` → **200**.
* `pgrep -a pytest` empty; `uv run python -c "import brain.app"` **OK**;
  `make test` was **not** run and **no code was changed** by this pass.

### F.5 Not verified by this pass

1. **The two spoken items are not done.** Ryan was absent, so there are no ten
   spoken turns and no unprompted proposal heard. The hour produced no proposal
   to hear (F.3.4), so "one unprompted proposal heard" would have needed a
   different hour as well as a person.
2. **The hour was not silent.** It is an hour of the loop under ambient
   conversation, which is more informative than the brief's "idle" and is not
   what the brief asked for. A genuinely quiet hour would give a different
   appraisal rate (the dedupe would be near-total), a different hold count (near
   zero) and a lower GPU p50; none of those is measured here.
3. **F.0 does not separate the summary's two halves** — that it replaces the
   verbatim region, and what it says. That needs an arm with the summary
   suppressed, which is a code change.
4. **The straddle cost (F.3.7) is one hour of one room.** Sixteen turns is
   enough to see the effect and not enough to bound it; nothing here says what
   share of a normal day's turns would meet an in-flight ambient call.
5. **The six appraiser timeouts are still unexplained**, as D.10.9 item 6 left
   them.
6. **The mood trajectory is four points.** Anything finer needs `mind_mood` at a
   shorter cadence or the appraiser's own `route` rows read as a proxy, and both
   are changes.
7. **No console or SPA rendering was checked** — `/console/` was fetched for its
   status code only, and the hold's surfaces were read as JSON.
8. **HEAD moved under this pass.** The brief named `6ab9d7a` (`ec45a10` before
   the rebase); the tree was `27105b9` (`c0f1c6f`) when the brain was restarted,
   because the task 15 session committed
   twice in between. Nothing in either commit touches `brain/` or `mind/`
   (`bench/15/`, `docs/results/15-*.md`, `deploy/` link notes), but the restart
   loaded whatever the tree held and that is recorded rather than assumed away.
9. **Task 16's container build ran throughout** on the CPU. It never touched the
   GPU (verified by `nvidia-smi --query-compute-apps` at the start), but it is a
   CPU load of load-average 2.8-3.4 under every number here, and the STT runs on
   the CPU.

### F.6 Rulings after Part F

*Written 2026-09-07 02:00-03:00Z on `gx10-1`, after the planning session read
Part F. Two rulings, both **6.1 additions**, both quoted verbatim below: the
code, the tests, one cancellation probe against Tier A, and — after task 15
Part D released the robot — **one restart and ten harness turns over the head
link** (F.6.2.3).*

**The state this was written against.** HEAD `ebe3a11` ("Task 14 review
fixes"); the brief named `f287ace`, and the planning session committed the
review of Part F in between — docs only (`docs/results/14-mind-slice-1.md`,
`REWRITE-PLAN.md`), no code. F.3.7's corrected split (ten appraiser, seven
summariser, one both) is the one quoted below. `brain.service` was **not
restarted** for the first two thirds of this pass: MainPID **1802041, started
01:55:49Z** by the task 15 session, which is *before* this pass's first edit
(02:00Z), so every number in F.6.1 and F.6.2.1-2 is a test on this box or a
probe request, taken while the running brain held none of this code. **One
restart then followed**, at 02:38:08Z on this pass's tree, and F.6.2.3 is what
ran on the robot after it. The four engine units were never restarted or
touched beyond the probe's four requests to Tier A and the turns' own.

#### F.6.1 Ruling 1: the summary carries the robot's register

> The history summary carries the robot's register: it is written in the first
> person as the robot's own recap of both sides, it keeps the robot's last two
> replies verbatim inside the summary block, and the newest sealed block is
> never folded, so the model always sees recent examples of its own voice. Add
> a test that a fold leaves at least one verbatim assistant line and the
> register line in the prompt. The placeholder persona made this worse; note
> that Ryan's SOUL file is the durable anchor.

F.0's mechanism, in one line: the summary replaced the only examples in the
prompt of how this robot answers, and what it replaced them with was ten lines
about the other person. Four changes, all in `brain/src/brain/context/history.py`.

| # | what | where |
|---|---|---|
| 1 | **The prompt asks for a first-person recap of both sides.** `SUMMARY_SYSTEM` is now "You are `{robot}`, a robot, writing a private note to yourself about a conversation you are in the middle of. Write in the first person, about what you said as well as what they said."; `SUMMARY_INSTRUCTION` is "Recap the conversation below in at most `{sentences}` short lines, oldest first, in the first person as `{robot}`: what they said and what I said, both sides, in my own voice". `{robot}` is the region's own `robot_label` (`BRAIN_HISTORY_ROBOT_LABEL`, default `reachy`), passed at the call site. | `history.py:317` (`SUMMARY_SYSTEM`), `:325` (`SUMMARY_INSTRUCTION`), `summary_messages` at `:486`; the call site is `brain/src/brain/app.py:1844` |
| 2 | **A register line**, rendered by the brain rather than asked of the model, at the top of the block: "This is my own recap, in my own words: I am `{robot}`, I was in this conversation, and both sides of it below are mine to remember." It is there whatever the model wrote, which is what makes it testable. | `SUMMARY_REGISTER` at `history.py:295`, `SessionHistory.register_line` and `summary_block_lines` at `:976`/`:980` |
| 3 | **The robot's last two replies, verbatim, inside the block**, quoted under `SUMMARY_VERBATIM_NOTE` ("My own last words before this point, quoted exactly as I said them:") and rendered `reachy: "…"` from the entries the fold takes away. They are carried across a re-summary (the newest win) and across a restart (the persisted row's `verbatim`). | `SUMMARY_VERBATIM_REPLIES` at `history.py:310`, `HistoryTurn.quoted` at `:580`, `install_summary` at `:1164`, `adopt_summary` at `:1268` |
| 4 | **The newest sealed block is never folded.** `_seal_marks` records `sealed_entries` after every `per_turn` seal — one seal is one turn is one block — `foldable_blocks()` drops the newest mark, and `summary_split` takes `ceil(half)` of what is left and cuts on that mark (still on a run boundary). At a ceiling of eight: four of the seven foldable blocks. Two blocks sealed folds one, as the ruling says. A region with no marks (`spend_down`, or one rebuilt and not yet sealed) falls back to the old fraction-of-entries rule. | `_seal_marks` at `history.py:755`, `foldable_blocks` at `:1081`, `summary_split` at `:1092`, the seal's mark at `:1389` |

Two smaller things came with it. `SUMMARY_MIN_INTERVAL_S` (60 s,
`history.py:401`) is a floor between two folds of one region: the fold is a
fraction of the *blocks* now, so a ceiling low enough that one fold cannot get
under it would otherwise summarise on every seal. And the persisted row gains
**`verbatim`** — `docs/contracts/store.md`'s
`state.history.summary.<session>` table is updated with it, marked optional: a
row written before this pass adopts with no quoted replies until the next fold
writes some, which is the only migration there is.

**Ryan's `SOUL.md` is the durable anchor, and the placeholder made this worse.**
`prompts/SOUL.md` in this repo is filler whose first line says so
(`<!-- PLACEHOLDER: Ryan's real file from ~/.local/share/reachyd/workspace/
replaces this -->`), as are `IDENTITY.md` and `USER.md`
(`prompts/PROVENANCE.md`, "Placeholders"). Its "Voice" section is four
paragraphs that say, in four different ways, that they are padding. So the
robot's register was not in the stable prefix at all: it was in the transcript,
several hundred exchanges of it, and the summary took the whole of it away in
one call. The register line and the two quoted replies keep a fold from
*drifting*; they do not supply a voice. When the real `SOUL.md` is copied in,
the prefix carries the register and this becomes a smaller safeguard than it is
today.

**Tests** (`tests/rules/test_history.py`, seven new, all through the assembler
so they assert on the messages the model is shown):

* `test_a_fold_leaves_the_register_line_and_a_verbatim_reply_in_the_prompt` —
  the ruling's own test: nine turns at a ceiling of eight, one fold, and the
  assembled system message carries the register line, `SUMMARY_VERBATIM_NOTE`,
  and both quoted `reachy: "…"` lines from the turns that were folded away;
* `test_the_fold_never_touches_the_newest_sealed_block` — eight blocks sealed,
  seven foldable, the cut lands on the fourth mark, and every line of the
  newest sealed block is still in the prompt afterwards;
* `test_two_sealed_blocks_fold_one`;
* `test_a_re_summary_carries_the_prior_summary_and_the_two_newest_replies` —
  the second call's text carries the first summary, its register line and its
  quoted replies; the installed block condenses rather than stacks, and the
  quotes move on to the newer replies;
* `test_the_summary_prompt_asks_for_a_first_person_recap_of_both_sides`;
* `test_the_persisted_row_carries_the_quoted_replies` — the row shape, adoption
  after a restart, and a pre-F.6 row without `verbatim` adopting cleanly;
* `test_two_folds_of_one_region_are_a_minute_apart_at_least`.

Two existing tests changed with the rule, and only in the line that asserts the
size of the cut: `test_the_summary_replaces_the_sealed_blocks_and_the_count_restarts`
and `test_the_oldest_half_is_cut_on_a_run_boundary` now assert the cut lands on
a block mark rather than on half the entries.

#### F.6.2 Ruling 2: the yield rule's second half

> The yield rule's second half: a voice turn arriving while a priority-1 Tier A
> call is in flight aborts that call (stream close, vLLM stops on disconnect)
> instead of waiting behind it, and the job retries after the reply; measure
> once with ten turns that the 3.0 s straddle TTFT returns to the 0.57 s
> non-straddle figure.

F.3.7 is the finding this answers: **16 of 41 turns met an in-flight priority-1
Tier A call and paid 3,017 ms to first token at the median, against 571 ms for
the 25 that met none** (ten met an appraiser, seven the summariser, one both).

**F.6.2.1 The cancellation probe, and the path it chose.** The ruling's
parenthesis — "stream close, vLLM stops on disconnect" — is task 11's measured
behaviour for a *streaming* call. The appraiser and the summariser are
**non**-streaming (`complete_json`, `complete`), and the brief asked whether
cancelling a pending non-streaming request closes the connection and whether
vLLM aborts it, or whether the appraiser and summariser have to move to the
streaming path for the abort to be real.

Measured, four small priority-1 requests to Tier A between **02:02 and 02:06Z**
(`bench/14/partF6/`, script `cancel_probe.py`, notes `00-probe-notes.md`).
Each request: 65 prompt tokens, `max_tokens` 300, temperature 0, thinking off.

| | run 01 | run 02 | run 03 | control |
|---|---|---|---|---|
| baseline `vllm:num_requests_running` | 1 | 0 | 0 | 0 |
| cancelled at | 1.011 s | 1.011 s | 1.011 s | — |
| `running` back to baseline | 3.568 s | 6.104 s | 4.593 s | — |
| **after the cancel** | **2.56 s** | **5.09 s** | **3.58 s** | — |
| wall, uncancelled | — | — | — | **48.79 s** (300 completion tokens, `finish_reason: length`) |

**vLLM aborts a cancelled non-streaming request.** The same request runs
**48.8 s** when nobody cancels it and is off the engine within **2.6–5.1 s** of
the cancel when somebody does. So the connection closes, the engine stops, and
**the appraiser and the summariser stay on the non-streaming path** — no
consumer was moved to streaming. The few seconds between the cancel and the
gauge falling are vLLM's own disconnect detection. The box was serving task
15's robot run throughout, which is why there are three cancel runs and why the
claim is made against the 48.8 s control rather than against a clean zero.

**F.6.2.2 What was built.**

| # | what | where |
|---|---|---|
| 1 | **The ambient registry**: one dict entry per in-flight call with `tier == "a"` and `priority >= AMBIENT_PRIORITY`, in-process, keyed on the same two fields the hold keys on. A turn's call (`priority=0`) and every Tier B call are outside it by construction, so a turn's stream reads through the loop it always has. | `_Ambient` at `brain/src/brain/gateway/gateway.py:130`, `_register_ambient`/`_release_ambient`/`ambient_in_flight` at `:441`-`:463` |
| 2 | **`abort_ambient(tier, reason)`**: cancels what each registered call is awaiting, counts it on `ambient_aborts` and on the hold, returns the consumers. Synchronous — it cancels futures and returns — because it is called from the admission path. | `gateway.py:465` |
| 3 | **The non-streaming abort**: `_post` puts the `client.post` on its own future so an abort cancels *it* rather than the caller's task; a cancellation this gateway caused becomes `AmbientAborted`, and one it did not (shutdown, the caller's deadline) stays a `CancelledError`. | `gateway.py:706` |
| 4 | **The streaming abort**: an ambient stream's per-line read rides the handle too, and an abort that lands between two chunks is noticed before the next read is asked for; leaving the `async with` closes the stream, which is task 11's own abort. | `gateway.py:540` and `:558` |
| 5 | **The engine calls it**: `RunEngine.submit`, straight after the gate admits and before the admission lock, for a turn at `USER_PRIORITY` only. A gateway with no `abort_ambient`, or one that raises, costs the turn nothing. | `_abort_ambient_for` at `brain/src/brain/turn/engine.py:580`, called at `:537` |
| 6 | **`AmbientAborted`**, whose reason word is `aborted_for_voice`, beside `AmbientHeld`. One `model_gateway` ledger row per aborted call, `error = "AmbientAborted"`, as for any other call. | `brain/src/brain/gateway/errors.py:104` |
| 7 | **The appraiser's retry is its next fire.** An aborted call is not an unreachable appraiser: no synthetic `hold` verdict, no `route` row, no `unreachable` counter — the tick did not happen. `counters.aborted_for_voice` and `hold.note_aborted` record it, and the job fires again ten seconds later. | `appraise` at `brain/src/brain/mind_loop/appraise.py:269`, `tick_appraise` at `brain/src/brain/mind_loop/loop.py:400` |
| 8 | **The summariser's retry is its armed one.** An abort is a *deferral*: the region is untouched, the backoff is untouched, `defer_summary` sets the retry 5 s out and `_arm_summary_retry` comes back to it — re-asking every condition, and deferring again if the robot is still speaking. One retry each time, never a loop. | `summarise_history` at `brain/src/brain/app.py:1864` |
| 9 | **Where it is visible**: `/health.ambient.in_flight` and `.aborts`, `/health.mind.hold.aborted` and `.aborted_by`, `/health.mind.counters.aborted_for_voice`. | `app.py:2282`, `brain/src/brain/scheduler/hold.py:105`/`:186`/`:218`, `loop.py:183` |

**The two halves, said plainly.** `_check_ambient_hold` is asked of every
request and cannot forget a consumer; `abort_ambient` is asked once per voice
turn and cannot stall one. The first stops the call that has not been made; the
second stops the one that is already out. Neither can reach the turn path or
Tier B, and neither has a list to be left off.

**Tests**, 17 new:

* `tests/contract/test_model_gateway.py`, seven, against the file's real HTTP
  stub engine: an in-flight `complete` aborted for a voice turn (the error, the
  ledger row, the emptied registry, the valve's counter); a priority-0 call not
  registered and not aborted; a Tier B priority-1 call not registered at all;
  an abort with nothing in flight; an outer cancellation staying a
  cancellation; an ambient **stream** aborted, with the stub counting the
  stream as aborted rather than completed; a turn's stream never entering the
  registry.
* `tests/rules/test_ambient_abort.py`, ten, new file: the engine aborts for a
  voice turn and asks only for its own tier; every trigger 6.1 gives a lower
  priority (delivery 15, proactive and ritual 20, presence 30, inner voice and
  its proposal 40) aborts nothing; a dropped turn aborts nothing; a gateway
  with no registry and one that raises cost the turn nothing; an aborted
  appraisal is not an unreachable appraiser and re-arms at its cadence; an
  aborted summary defers, keeps the region whole, and lands on the retry after
  the reply; and the abort is recorded where a reader looks.

**F.6.2.3 The measurement: ten turns on the robot, over the head link.**

**The straddle is gone.** That is the whole result, and it is the only claim
this arm is strong enough to make.

| | |
|---|---|
| when | 2026-09-07 **02:39:28Z .. 02:44:18Z** (290 s), ten harness turns |
| the restart | **MainPID 1863517 at 02:38:08.162Z**, `NRestarts=0`, `/health` ok at 02:38:12Z, behind `import brain.app`. Issued by the orchestrating session because this session's command classifier refused `systemctl --user restart brain` (recorded in `bench/14/partF6/10-restart.txt`, both the refusal and the restart). One restart. |
| the reconnect | `/robot` accepted from **192.168.88.2** at 02:38:11.2Z (3.0 s after the restart), `robot-eaf4d339 connected to session reachy`; the voice socket open at 02:38:10.2Z (2.0 s). The brain serves `ws://127.0.0.1`, `ws://10.0.0.44` and **`ws://192.168.88.1`**. |
| **the link** | **the head link, `ws://192.168.88.1` (task 15 Part D), not the Wi-Fi path.** Part F's own ten turns and D.10's re-check arms ran over Wi-Fi at 88 ms; tasks 07 and 09 measured 3 ms wired. Every wall-clock number here carries that change and Part F's do not. |
| what ran | `bench/14/partF6/run_turns.sh` -- Part F's script with its own output directory **and the presence row put back** (`bench/14/partD/presence_row.py` + the 30 s keepalive), so the appraiser fires at cadence and there is something in flight to collide with. Ten turns of `bench/10/mic_feed.py` over `bench/10/inputs.tsv`, `--drive-speak 0`. |
| the fixture after | **cleared**: `state.room_now` is `{}` again, writer `bench.14.partD.presence` (`17-presence-cleared.txt`), and the keepalive was stopped by its PID. |

**The split, by F.3.7's own method** (`bench/14/partF6/delayed_turns.py`, the
same rule: a turn call's span is `[ts - total_ms, ts]`, its first token lands at
`start + ttft_ms`, and the question is whether an `appraiser` or
`history_summary` call was in flight in between). Full table:
`bench/14/partF6/turns/05-delayed-turns.md`.

| turn calls | n | TTFT ms p50 | p90 | min | max |
|---|---|---|---|---|---|
| **with** a priority-1 Tier A call in flight before first token | **6** | **1,424** | 1,993 | 635 | 2,112 |
| **without** | **25** | **1,539** | 2,068 | 189 | 2,961 |

Against F.3.7's **3,017 / 571**: the straddle penalty was **+2,446 ms** and is
now **-115 ms**. A turn that meets an in-flight ambient call is no longer
slower than one that does not -- it is, at this n, marginally faster, because
the call it met was cancelled before its own first token.

**What this table does NOT say.** The *level* is not F.3.7's. The non-straddle
p50 is 1,539 ms here against 571 ms in the hour, and the difference is not the
abort: this arm ran with the presence row on (the hour's turns mostly did not
have appraisals in flight at all), with a history region **at and then over its
ceiling** (blocks 8 -> 10, and no summary landed -- see below), and over a
different link. The comparison the ruling asked for is the *gap between the two
rows*, and that is the comparison this arm makes.

**The aborts, and the retries.** Nine in the window, every one of them a
priority-1 Tier A call that a voice turn caught mid-flight:

| consumer | aborted in the window | how long each had been running |
|---|---|---|
| `history_summary` | **7** | 0.3, 1.6, 5.3, 7.2, 7.4, 7.6, 7.9 s |
| `appraiser` | **2** | 6.6, 7.8 s |

Each carries one `model_gateway` ledger row with `error = "AmbientAborted"` and
a message naming `aborted_for_voice`, and each is followed by the consumer's
own line -- `history: the summary of session reachy was aborted_for_voice
(...after 7.561s)`, `appraiser: the call was aborted_for_voice (...after
7.811s)` -- and by the engine's `yield: N in-flight ambient call(s) aborted for
a voice turn on session reachy (...)`. The counters, before -> after the arm:

| key | before | after |
|---|---|---|
| `/health.ambient.aborts` | `{}` | `{"history_summary": 7, "appraiser": 2}` |
| `/health.mind.hold.aborted` | 0 | **11** |
| `/health.mind.hold.aborted_by` | `{}` | `{"gateway:history_summary": 7, "gateway:appraiser": 2, "mind_appraise:in-flight": 2}` |
| `/health.mind.counters.aborted_for_voice` | 0 | **2** |
| `/health.mind.counters.unreachable` | 0 | **0** |
| `/health.history.summary_failures` | 0 | **0** |
| `/health.history.summary_deferred` | 0 | **52** |
| `/health.ambient.in_flight` | `[]` | `[]` (and non-empty when sampled mid-call: one `history_summary`, `age_s` 0.746) |

**Every aborted job retried, and none of them counted a failure.** The nine
aborts are nine *attempts*, each one made after the previous one was cancelled:
the summariser's 5 s deferral re-armed it every time (`summary_deferred` 52,
`summary_failures` **0**, the backoff never advanced), and the appraiser's two
aborted ticks wrote no `hold` verdict, no `route` row and no `unreachable`
counter -- the job simply fired again at its ten-second cadence. That is the
ruling's "the job retries after the reply", and it is the difference between an
abort and a failure on every surface that records one.

**The cost, and it is the finding to take forward: under continuous speech the
summariser never finishes.** `history.summaries` is **0** over the window and
`blocks` went **8 -> 10**, past the ceiling, because every attempt was
cancelled by the next turn. The contrast is on the same log, two hours apart on
the same session: **the process before this restart landed seven summaries
between 02:22 and 02:37Z** under a comparable conversation
(`bench/14/partF6/15-summariser-before-after.txt`); the process after it landed
**none** in the eleven minutes it was watched, aborted twelve times. The
arithmetic is simple and was not thought about when the rule was written: the
summary call takes ~20 s, the deferral retries after 5 s, and turns were
arriving every 15-30 s, so the retry always lands inside the next turn. Nothing
is broken -- no failure, no backoff, no stall, and the region is served
verbatim throughout -- but a region that can never be summarised while the room
is talking is a memory that only compacts when the room goes quiet. Three
possible answers, none of them taken here: exempt `history_summary` from the
abort (it is the one ambient consumer whose call is long and whose result is
not time-sensitive), make the post-abort retry wait for a quiet window rather
than 5 s, or let the abort apply only when the ambient call would actually
delay the turn. **Recorded as a finding for the planning session, not changed.**

**First audio**, `bench/14/partF6/turns/measure.md`, the five turns with an eos
anchor and audio: **p50 9.125 s, p90 24.684 s** (min 2.635, max 24.684),
against Part F's **p50 4.631 / p90 19.717**. eos -> first TTS request p50
3.081 s. This is worse than Part F's and the abort is not the reason: the
replies here are two to four times longer (`pcm_s` 1.3-14.6 s against Part F's
shorter ones), the region is over its ceiling with an open block in every
prompt, and two of the ten turns queued behind the turn before them. It is
recorded because the ruling asked for it, not because this arm can attribute
it.

**Tier A**: **0** ERROR, Traceback or CRITICAL lines in the 2,525 log lines
since the restart, and **no** `abort`/`cancel`/`disconnect` line at all
(`bench/14/partF6/13-tier-a-log.txt`). vLLM takes nine cancelled requests
without a word.

**And the replies did not collapse.** Ten turns, ten runs, all ten spoken by
the Pi's driven socket, and **0 of 10** replies collapsed to a bare
acknowledgement -- against F.2's 2 of 10 and D.10's 8 of 10
(`bench/14/partF6/18-replies.txt`). Two caveats before that is read as ruling
1 working: this arm carried the **register line** but **no quoted replies**
(the region adopted the pre-F.6 persisted row, which has no `verbatim` field
and whose prose is the old third-person summary), and no new fold happened
during the ten turns, so the first-person prompt was never exercised on the
robot. The robot did pick up a "Roger -- copy" register from the conversation
in that adopted summary, which is the same mechanism as F.0's collapse
pointing the other way: the summary block sets the voice.

**F.6.2.4 The first fold on this code, live — and the one defect it showed.**

The ten turns left the region two blocks over its ceiling with every summary
aborted. The room then went quiet for long enough, and at **02:49:26.671Z** the
retry landed: **the oldest 40 of 142 turns in 10 blocks -> one block of 748
chars, 1,094 prompt / 178 completion tokens, 24.6 s of a 64 s deadline**,
`dropped: 0`, blocks **10 -> 5** (`bench/14/partF6/20-first-fold.txt`).

**Ruling 1 works, and the contrast is on the same session's log.** What the
old code wrote at 02:36:33Z, and what this one wrote thirteen minutes later:

| | |
|---|---|
| before (old prompt) | "Ryan describes a game where a closing door triggers a changing blinking pattern. \| Ryan acts as the conductor, using a laser pointer to direct others... \| Ryan confirms he will be the carrier..." |
| after (first person, both sides) | "Ryan mentioned a second flashlight up high, **which I noted changes the game** to identifying the light source. \| **I explained my camera has been black** for forty minutes, so **I can't see** the new light. \| Ryan switched to radio protocol, saying "Hello, come in, station one," and **I stayed silent**." |

Three of the first three lines carry the robot's own side. The old summary's
ten lines carried none, which is F.0's whole mechanism. The register line was
in the block as rendered, and `summary_blocks` (the seal marks) read
`[102, 104, 106]`.

**The defect: the two quoted replies were `reachy: "[stayed silent]"` and
`reachy: "Roger — copy: we"`.** A silence marker is by definition not the
robot's voice, and the second is sixteen characters of a reply a later turn
superseded mid-sentence. The fold picked "the two newest folded assistant
lines" and those were what the newest two happened to be. Fixed in this pass,
after the measurement and **not live on the running brain** (it would need a
restart, which this pass does not have): `_quotable` excludes `SILENT_MARKER`
and anything under `SUMMARY_VERBATIM_MIN_CHARS` (24) of body, `_pick_verbatim`
takes the newest quotable ones and does **not** pad a short list with
unquotable ones, and falls back to them only when there is nothing else at all
(none is the worse failure, which is what F.0 measured). Test:
`test_a_silence_marker_is_not_an_example_of_the_robots_voice`.

#### F.6.3 What this subsection did not do

1. **One restart, and what ran on the robot is F.6.2.3 only.** F.6.1's four
   changes are tested on this box and were **not** exercised live: no fold
   happened during the ten turns (every summary attempt was aborted), so the
   first-person prompt, the quoted replies and the block-wise fold have no
   robot measurement behind them yet. The register line is the one part of
   ruling 1 that was in the prompt live, because it is rendered around an
   adopted summary too.
2. **`make test` was not run** (the brief said not yet). What was run:
   `tests/rules/test_history.py`, `test_mind_loop.py`, `test_run_engine.py`,
   `test_yield.py`, `test_ambient_abort.py` and
   `tests/contract/test_model_gateway.py` — **316 passed**; plus
   `tests/contract/`, `tests/golden/test_gates_floor.py`, `test_gates.py`,
   `test_scheduler.py`, `test_context.py`, `test_turn_integration.py`,
   `test_turn_end.py`, `test_decode_pacing.py`, `test_mind_loop_deliver.py`,
   `test_tool_loop.py` and `test_console_events.py` as the neighbours of the
   changed files — **852 passed** in total across the two extra runs.
   `make lint`: **All checks passed**. `uv run python -c "import brain.app"`
   after every edit. (After F.6.2.4's fix the six files are **317 passed**.)
3. **The contract file's `test_live_smoke` ran** as part of the required test
   command, which is two 20-token priority-0 streamed completions to the live
   engines per run (`bench/08/live/<ts>/gateway-live.txt`, ten new
   directories). It is the file's own long-standing behaviour when both tiers
   answer `/health`, not something this pass added.
4. **The `SUMMARY_MIN_INTERVAL_S` floor is a guard, not a measurement.** It has
   never fired on a real region; the fold at a ceiling of eight halves the
   region and lands well under it.
5. **The ten turns are one arm of ten, on a live room.** The Pi's microphone
   was hearing more than the harness — 34 `turns` rows and 51 `runs` in a
   290 s window against ten fed utterances — so the arm is "ten turns inside a
   busy room", which is what makes it a straddle test at all and is not a
   controlled one. Six straddles is enough to see the penalty gone and not
   enough to bound the new figure.
6. **The summariser starvation (F.6.2.3) was watched for eleven minutes**, not
   through a quiet period. That the summary lands again once the room goes
   quiet is the design's expectation and is **not** measured here.
7. **F.0's two halves are still not separated.** This pass changes both what
   the summary *says* and how much it *replaces*, which is the right change for
   the collapse and the wrong experiment for telling the two apart. F.5 item 3
   stands.

#### F.6.4 The state the brain is left in

* **`brain.service` MainPID 1863517 since 02:38:08Z**, `NRestarts=0`, `/health`
  ok, `schema_version` 7. **One restart in this pass**, behind
  `import brain.app`; the four engine units are on their pre-task starts and
  none was restarted.
* The env file was **not written to at all**: `BRAIN_MIND_LOOP=1`,
  `BRAIN_MIND_YIELD=1`, `BRAIN_HISTORY=1`, `BRAIN_HISTORY_MAX_BLOCKS=8`,
  `BRAIN_HISTORY_LAYOUT=per_turn` are what D.10 and E.2 set, unchanged, and it
  is `600 ryan` as before.
* **The presence fixture is cleared**: `state.room_now` is `{}` again, writer
  `bench.14.partD.presence`; the keepalive was stopped by its PID.
* The robot is on the **head link**, `/robot` from 192.168.88.2 and the voice
  socket both up since 02:38:1xZ.
* **The history region is over its ceiling and stays there while the room
  talks**: blocks 10 of a ceiling of 8, `summaries` 0 since the restart,
  `summary_deferred` 74 and climbing, `summary_failures` **0**, `dropped` 0.
  That is F.6.2.3's finding, live, and the region is served verbatim
  throughout. It resolves itself the moment the room is quiet for ~25 s.
* **The running brain is one commit behind this pass's tree**: the
  `_pick_verbatim` fix of F.6.2.4 was written *after* the restart and is not in
  MainPID 1863517. Everything measured above is; the next restart picks the fix
  up.
* `pgrep -a pytest` empty; `uv run python -c "import brain.app"` **OK**;
  `make lint` clean; `make test` **not** run; nothing committed or pushed.
* Tests at the end: **317 passed** over the six files
  (`test_history.py`, `test_mind_loop.py`, `test_run_engine.py`,
  `test_yield.py`, `test_ambient_abort.py`, `test_model_gateway.py`).

## Acceptance

| item | state |
|---|---|
| Part A's six engines with their rules tests; every affect rule has a test or a reason | **done** — six engines plus `common` and `vitals`; 160/164 rules tested, 4 with reasons in the coverage table |
| Part B's self block replacing the placeholder, size recorded | **done** — `brain/context/self_block.py` is §6's thirteen renderers and `blocks.render_self` keeps only the sizing (B.1, B.3); size measured on Tier A's `/tokenize`: **336 tokens fully populated, 125 as it ships** under `SELF_BUDGET_TOKENS` 130, tail 324 of 500 (B.2, `bench/14/partB/`). First seen live in Part F, where the `mind.*` rows are the ones the block reads |
| Part C's loop running as scheduler jobs, one proposal delivered end to end | **done** — ten jobs registered at every start with the appraiser on **tier a at priority 1**, 10 s deadline, 90 max tokens (C.1, C.2, and Part F's startup log); one proposal delivered end to end **in a test** (`test_end_to_end_a_proposal_is_made_delivered_and_consumed`) and **once live** in D.9.8 (`p1a07912c939` spooled, delivered, preempted, re-delivered, consumed once, spoken out loud by the Pi). Part F's hour adds the negative case: over 26 appraisals the route returned `hold` 16 / `note` 7 / `feel` 3 and **no `act`**, so no proposal was made unprompted (F.3.4) |
| Part D's three-arm table and the yield sentence; preempt on the wire | **done** — the three-arm table and the yield sentence in D.9.4 and D.9.9, preempt on the wire in D.9.8 (`r615745a42ef8` ABORTED `preempt`, the proposal consumed once); the two defects D.9.6 raised are fixed and re-measured in **D.10**, with a control that is not inflated (`bench/14/partD/runs/appraiser-{off,yield}-recheck/`, `bench/14/fixes/`) |
| Part E's curve and the ceiling set | **done** — the ceiling curve in Part E (four arms plus two baselines, ceiling 4 set); Part E.2's per-turn layout measured three times and set as the default with a ceiling of eight; E.2's ceiling summary then failed 34 times of 34 on the robot (D.9.6, D-D1) and is fixed, re-sized and re-measured in **D.10** — five completions in five attempts, `dropped: 0`, the summary persisted across a restart |
| Part F's hour recorded | **done** — one restart (F.1), ten harness turns as task 13's addendum ran them, first audio **p50 4.631 s / p90 19.717 s**, 2 of 10 replies collapsed against D.10's 9 of 10 (F.2), and **one hour** 00:44:39-01:44:39Z: **26 appraisals + 300 dedupes in 333 ticks, 6 timeouts, 0 proposals, mood `bright` throughout (valence +0.2694→+0.2707, arousal 0.6732→0.6549 over four ledger rows), GPU p50 11.98 W / 16.28 W·h, 545 ledger rows/hour with 0 from the four quiet mind jobs**, and **16 of 41 turns delayed** by an in-flight priority-1 Tier A call (TTFT p50 3,017 ms against 571 ms) (F.3). Two caveats on the record: the hour was **not idle** — the Pi's microphone heard a live conversation, 67 `turns` rows — and **Ryan was absent**, so the brief's ten spoken turns and one proposal heard are **not done** (F.5). D.10.9's reply collapse is diagnosed in **F.0**: the history region, not the microphone |
| `make test` and `make lint` clean | **done** — `make test` **2,019 passed, 1 xfailed** and `make lint` **All checks passed** at the end of Part D.10 (`bench/14/fixes/08-make-test.txt`, `09-make-lint.txt`, 2026-09-07 00:24Z) |
