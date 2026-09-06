# Task 14 results: mind slice 1, the affect engines and the inner voice

Brief: `docs/tasks/14-mind-slice-1-affect-and-inner-voice.md`.
Specification: `docs/rules/mind-affect.md` (rules 1-164),
`docs/rules/mind-inner-voice.md`, `docs/rules/mind-faculties.md`,
`REWRITE-PLAN.md` 6.4 as corrected and section 4, `docs/contracts/store.md`.
Raw output, scripts and logs: `bench/14/`.

The brief's own precedence rule is followed throughout: "Where a rules
document and this brief differ, the rules document wins and the difference is
recorded." Every such difference is in Part A's "Differences" section.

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

4,923 lines of library, 2,967 lines of tests in `tests/rules/test_mind_*.py`.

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
levels are snapshotted into `mind.mood`'s row for display (`mood.py:853-861`).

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

## Part B

*(not started: the self block, `brain/context/self_block.py`)*

## Part C

*(not started: the inner-voice loop as scheduler jobs)*

## Part D

*(not started: the yield rule and preempt)*

## Part E

*(not started: the history ceiling)*

## Part F

*(not started: on the robot)*

## Acceptance

| item | state |
|---|---|
| Part A's six engines with their rules tests; every affect rule has a test or a reason | **done** — six engines plus `common` and `vitals`; 160/164 rules tested, 4 with reasons in the coverage table |
| Part B's self block replacing the placeholder, size recorded | not started |
| Part C's loop running as scheduler jobs, one proposal delivered end to end | not started |
| Part D's three-arm table and the yield sentence; preempt on the wire | not started |
| Part E's curve and the ceiling set | not started |
| Part F's hour recorded | not started |
| `make test` and `make lint` clean | `make lint` clean; `make test` not run in this session (see Tests and lint) |
