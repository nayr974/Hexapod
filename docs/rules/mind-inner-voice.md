# Mind, inner voice: extracted rules and constants

Source: `C:\Repos\RRRobot` at commit `fae7481` (2026-07-10), read only. Files:
`workspace-engines/scripts/inner_voice.py` (2,998 lines, "IV"), `inner_voice_brief.py`
("brief"), `inner_voice_model.py` ("model"), `inner_voice_route.py` ("route", delivery
parts only; the pressure formula, dampers and gates are extracted in the mind-affect
rules document), `inner_voice_prompt.txt`, `inner_voice_prompt_v3.txt`,
`INNER_VOICE_README.md` ("README"), `self_block.py` (workspace hook copy),
`proactive-tick.py`, `recent_utterances.py` ("RU"), `inner_voice_evals/`, and on the brain
side `brain/reachyd/turn/iv_proposal.py` ("ivp"), `turn/engine.py`, `turn/hub.py`,
`turn/wake.py`, `app.py`, `context/self_block.py` ("brain self_block"),
`providers/ro_assert.py`, `providers/resident.py`. "Arch doc" =
`docs/personality-architecture.md`. Dates are from code comments or `git log -S`; git
history starts 2026-06-09 (`8cd60b7`), the engines were first tracked 2026-06-10
(`ae4c0d9`), so anything present then has no earlier trace and its reason column says
"reason not recorded" unless a comment gives one.

Ryan's warning applies throughout: comments and dead code in this project describe past
attempts. Every row cites the executing line; where a comment contradicts the code, the
code is reported and the comment is quoted as history. Where a path is selected by an
environment variable or a `vision_knobs.json` knob, the row says which branch runs by
default (code default) and, where the deploy is not in the repo, that the live value was
not read.

Port note vocabulary: **carry** (verbatim), **re-derive** (keep the rule, re-decide the
value or the mechanism on the GX10), **drop** (not carried). The plan's target shape
(REWRITE-PLAN 6.4): the daemon becomes a scheduler job at 10 s with a brief-key dedupe,
the orchestrator splits into brief, appraise, route, effects, deliver, the self block is
composed once in the brain, and the proposer is the Tier A model with a read-only tool
family (6.1).

## 1. The loop

### 1.1 Process, cadence, gates

| Rule or constant | Value | Source | Reason (quoted, dated) | Port note |
|---|---|---|---|---|
| Process model | a long-running daemon (macOS LaunchAgent `local.reachy.inner-voice`), not a scheduled job; single `while True` loop | `IV:8`, `IV:2455`; `brain/reachyd/scheduler/jobs.yaml:9` "inner_voice.py — a RunAtLoad long-running DAEMON, not a scheduled job; supervised separately" | jobs.yaml:9-10 (2026-06-10): "its local-model reroute is deferred to post-M7" | re-derive: plan 6.4 makes it a scheduler job at 10 s; see D2 for what the loop does besides appraise |
| Enable gate | exits at once unless `INNER_VOICE_ENABLED=1` | `IV:56`, `IV:2418-2420` | `IV:9`: "so it never runs unattended by accident" | drop (the scheduler owns enablement) |
| Dry run | `INNER_VOICE_DRYRUN=1` logs every route and skips mood nudges, wakes, curiosity writes, vision confirm | `IV:57`; checks at `IV:2295, 2360, 2516, 2805, 2934` | `IV:10` | re-derive as a job-level flag |
| `TICK_INTERVAL_S` | 10 s (env `IV_TICK_INTERVAL_S`) | `IV:83` | `IV:83-86`: "20→10 (2026-06-12): Lemonade+MTP runs the appraiser in well under a second (92 tok/s measured) — the tick floor was a model-speed bound, not an attention bound (brief-hash skip + dedup ring still gate actual re-appraisals)" | carry; matches plan 6.4 "10 s" |
| `IDLE_POLL_S` | 10 s (env `IV_IDLE_POLL_S`), the sleep when nobody is present | `IV:87`, `IV:2589`, `IV:2707` | README:90 lists "IV_IDLE_POLL_S (10)"; reason not recorded | carry |
| Throttle | if `now - last_appraise_at < TICK_INTERVAL_S`, sleep `min(remaining, 2.0)` and re-loop (the pre-throttle work still runs every spin) | `IV:2594-2596` | none | re-derive: a scheduler job makes the 2 s spin unnecessary |
| Presence gate `present_now()` | true only if `room_now.json` ts is ≤360 s old AND `camera_ok` is not false AND (`people` non-empty OR `unknown_count > 0`); any failure → false | `IV:103-122`; used `IV:2583` | `IV:104-107` (2026-06-10): "a dead camera or presence daemon freezes room_now.json with its last roster — during the 06-10 21-min camera outage this returned a stale True the whole time. Blind → False (unknown biases to quiet)"; `IV:117-119` (review 6.2): "an unfamiliar visitor used to read as an empty room — IV idle exactly when a stranger is the most novel thing possible" | carry |
| Second presence check | after the brief is built, `meta["present"]` false → sleep `IDLE_POLL_S` | `IV:2706-2708` | none | carry (one check in the rewrite) |
| No appraisal while alone | the alone branch only persists changed state keys, decays pressure, sleeps | `IV:2583-2590` | `IV:5-6`: "Idle (no model calls) when alone" | carry |
| Brief-key dedupe | `_brief_key(brief)` equal to the last appraised key → sleep `TICK_INTERVAL_S`, no model call; bypassed when a bind, a directed bid or an intention match is live | `IV:2709-2713` | `IV:378-384` (holistic review): "HONEST SCOPE ... while someone is PRESENT the brief still churns through volatile words ... so this hash mostly gates EMPTY-ish/static ticks — that is its real job, not a general dedupe ... the throttle is loop-hygiene, not budget" | carry the normalization list below (it is the plan's "brief-key dedupe") |
| Brief-key normalization | strip `\d+ (s|m|min|h) ago`; strip `[local_time HH:MM]`; strip the `TIME:` line; `present \d+s` → `present`; strip every `... (seen);` clause; strip `ON MY MIND:` and `RHYTHM I'VE LEARNED:` lines | `IV:385-395` | `IV:389-392`: "(seen)" clauses "are object-presence CHURN from the panning head"; `IV:393-395` (P2B/P3): standing lines "must NOT re-trigger appraisal on its own" | carry verbatim; sections 2 and 3 of the brief are written to be hash-stable (static wording per state) for this reason |
| Appraiser unreachable | `appraise()` returns None → synthetic `{salience 0, drive calm, impulse "(appraiser unreachable — holding)", suggest hold}` written to the thoughts log and status with `why: "appraiser unreachable"`; no resolve, no execute | `IV:2714-2736` | `IV:2715-2718` (W3, 2026-06-13): "DON'T go dark. The IV_ALIVE heartbeat keeps ticking, which masks a frozen status" | carry the rule (a job that cannot appraise still writes a status row) |
| Liveness heartbeat | `state/inner_voice_alive` written with the epoch every spin, including idle spins | `IV:40`, `IV:2459` | `IV:40`: "distinct from last-appraised" | drop (scheduler job ledger replaces it) |
| One tick never kills the loop | any exception → log, sleep `TICK_INTERVAL_S`, continue | `IV:2990-2994` | `IV:2992` | carry (job crash isolation) |
| Cold start | fresh state seeds `last_act_at = now`, `last_feel_at = now`, `last_curiosity_*_at = now`, so the first act waits one full `ACT_RECOVER_S` (600 s) after any restart | `route:229-245`, `IV:2444-2451` | `route:230-234`: "a torn/missing state file can't reset last_act_at(-inf) AND the cap(0) at once and let the first present tick wake" | carry |
| Corrupt state file | renamed to `inner_voice.json.bad` and cold-started | `IV:2438-2444` | `IV:2438-2443`: "quarantine for forensics and seed a conservative (refractory-on) state" | carry |
| State persistence | `state/inner_voice.json` atomic write at the end of every appraised tick, additionally before firing a wake, and on the alone branch only when a persist key changed | `IV:2905-2909`, `IV:2969`, `IV:2570-2587` | `IV:2905-2908`: "a crash in the narrow window between the wake POST and the end-of-loop write can't lose the refractory bump" | re-derive onto the plan's one `Store` |
| Deep-night hard floor | 02:00 to 06:00 (knobs `deep_night_start` 2, `deep_night_end` 6), wrap-safe; blocks `act` unless `addressed_strong` | `IV:2109-2119`; gate in `route:318-319` | `route:9-11`: "the metered cloud agent never wakes ~02:00-06:00 absent a corroborated address" | carry (values are knobs) |
| Quiet hours | knobs `quiet_start`/`quiet_end`, fallback 23/8; `is_quiet` handles same-day, midnight-wrapping and `qs == qe` (never quiet) | `brief:20-42` | `brief:36-38`: "The old `hour>=qs or hour<qe` form was true 24/7 for a same-day window; this replaces every copy of it" (W3, 2026-06-13); console-editable since 2026-06-12 (`brief:24-25`) | carry as the plan's one `quiet_hours`; quiet is a soft damper for `act`, not a stop (mind-affect doc) |
| Robot speaking | **no check.** The only speech-aware term is the conversing damper: a heard utterance or the daemon's own last act within `iv_conversing_window_s` (10 s) damps a social/care bid | `IV:2230-2245`, `route:376-377` | `route:369-375` (2026-06-23): "every turn is addressed (gaze + speech), so a lift fired the IV once per turn (the 'butting in' Ryan saw)" | re-derive: plan 6.1 adds "ambient consumers yield while the robot is speaking"; nothing in RRRobot does this (D5) |
| Engine busy | an `iv_proposal` wake that collides with an active run on its session is dropped (`BUSY`, priority 40 < 100); the daemon logs it and pushes an act refund | `engine.py:748`, `wake.py:73-75`, `IV:2404-2408` | `engine.py` design: best-effort wakes drop rather than pile up (brain-core rules, section 2) | carry |
| Act refunds | a wake that neither fired nor was silent decrements `acts_today` | `IV:1048-1053`, `IV:2559-2562` | `IV:1048-1051` (holistic review 2.1): "by 11:26 one bad morning the whole day's budget had been burned by wakes that never fired" | drop: there is no cap since 2026-06-13 (`IV:125-130`), so the refund only touches an observability counter |
| Held-act queue | during `deep_focus` a non-bind, non-task-due `act` is queued to `state/iv_held.json` (max 5, TTL 900 s) instead of firing; flushed one per tick when engagement is `available`/`receptive`, re-checking quiet, crowd (≥2 known present) and the 600 s `ACT_REFRACT_S` spacing | `IV:45-50`, `IV:2160-2227`, `IV:2865-2884` | `IV:46-49`: "MUST exceed ACT_REFRACT_S (600): the flush honors the act spacing governor"; `IV:2173-2178` (Opus adversarial review 2026-06-12) | re-derive: the plan's engagement valve may fold this into the route |
| Novelty gate, vocabulary | `_is_dup_impulse`: Jaccard ≥ 0.5 over synonym-collapsed keywords against the last 600 s of emitted hold/note impulses (ring 1800 s, 20 entries) → damp pressure; applies only when `salience ≤ 3` and no bind | `IV:179-233`, `IV:2783` | `IV:210-214`: "The static-scene flood is the model re-wording ONE observation indefinitely" | carry |
| Novelty gate, scene | `_scene_sig` = sorted present names + addressed flag + latest heard text[:60]; unchanged since last appraisal → damp pressure (unless bind or directed) | `IV:166-176`, `IV:2780-2790` | `IV:2772-2779`: "stops the appraiser re-noting one sustained moment ... in fresh words every tick from ratcheting pressure into a manufactured wake" | carry |
| Dup note → hold | a `note` verdict on a dup impulse is downgraded to `hold` and not filed | `IV:2856-2859` | in-line | carry |
| Wake POST is off-thread | the proposal POST runs on a daemon thread; timeout `WAKE_TIMEOUT_S` 180 s (+15 s socket) | `IV:90`, `IV:2384-2411`, `reachy_common.py:339` | `IV:2385`: "the tick loop never blocks" | re-derive: the scheduler job submits a turn in-process |

### 1.2 Per-tick side work (runs every spin, before the presence gate)

These run in the daemon loop but are not brief/appraise/route/effects/deliver. The plan
must place each somewhere (D2).

| Work | Cadence and bound | Source | Reason | Port note |
|---|---|---|---|---|
| Drain proposer self-effects | every spin; see 4.3 | `IV:2465` | | deliver/effects |
| Idle proposal push | every spin; see 5.5 | `IV:2470` | | deliver |
| Utterance mining | every spin: tail reachyd `sessions.db` `turns` (role user, via voice/web) above an id cursor; first sight starts at `MAX(id)` (never replays history); rolling log `recent_utterances.jsonl` retains 3600 s / 200 rows; HEARD window 1200 s, ≤4 items | `RU:32-34`, `RU:94-142`, `RU:145-150` | `RU:96-97`: "a 3h-old 'thirsty' must not suddenly surface"; system-shaped lines (`[`, `##`, `HEARTBEAT`, `STAY_SILENT`) and whole-line ASR annotations dropped (`RU:42-62`) | re-derive against the new store; keep the forward-only cursor |
| Intent extraction | ≤3 new utterances per spin; skipped for backchannels and while `remote_ok is False`; each is one `extract_intent` call (80 tokens); ledger TTL 1200 s, ≤12 open, durable side-ledger cap 30 on a deferred-time cue | `IV:151-163`, `IV:2475-2493`; `route:91`, `route:114-174` | `IV:2480`: "cap fan-out: ≤3 extract calls/tick (anti-wedge)"; `route:129-134` (review #16): a deferred commitment "would die there unseen" | re-derive (a brain tool or a Tier B job) |
| Rhythm comparator | ≤1/min, `rhythm.update_now` → `rhythm_now.json` | `IV:2501-2507` | proactive-stack 02 (2026-06-12) | scheduler job (6.4 rhythm) |
| Rest transition beats | on `rest.json.resting` flip → `moments.admit(source="rest")` | `IV:2512-2545` | `IV:2508-2511` | effects |
| Curiosity decay commit | every 300 s when `INNER_VOICE_CURIOSITY_CREATE=1` (code default off) | `IV:69`, `IV:2551-2555` | `IV:2546-2549` (L1/L2) | scheduler job |
| Need lane / bands / routed | every spin, above the presence gate; writes `need_lane`, `need_bands`, `need_routed`, `concept_theme_hit` into `inner_voice.json` for `proactive-tick` and the self block | `IV:1731-1791`, `IV:2573` | `IV:2563-2566`: "so the alone/absent regime ... has a fresh need_lane for proactive-tick to read" | mind-affect doc owns the values; the write is an effect |
| Reflective faculties | see 1.3 | `IV:2576-2582` | | one job each (plan 6.4) |
| Person-state read | one vision call at most every 60 s (`IV_PERSON_STATE_S`, knob `person_state_interval_s`), only when `present_known` (12 s grace) or no sidecar; writes `person_state.json` | `IV:88`, `IV:2603-2612`; `model:394-429` | `IV:2597-2602` (W1, 2026-06-13) | re-derive (perception 6.3 owns the frame read) |

### 1.3 Reflective faculties scheduled from the loop

All fire on a daemon thread via `_maybe_run` (`IV:691-707`): knob-gated, per-faculty
refractory in `state["last_<name>_at"]`, first fire phase-offset so equal cadences do not
stampede the model after a restart. Every faculty is default OFF (`IV:410-437`). They are
listed here because plan 6.4 gives each one its own job.

| Faculty | Knob (default) | Refractory | Offset | Caps | Source |
|---|---|---|---|---|---|
| Loom | `iv_loom_enabled` (False) | 900 s | 0 | arm cap 4, opp refractory 10800 s | `IV:480-482`, `IV:710-714` |
| Reverie | `iv_reverie_enabled` (False) | 1500 s | 300 s | arm cap 3, opp refractory 10800 s | `IV:485-488`, `IV:737-741` |
| Replay | `iv_counterfactual_replay` (False) | 600 s | 150 s | residue gain 0.15 | `IV:491-493`, `IV:803-806` |
| Preoccupation | `iv_preoccupation` (False) | 1800 s | 450 s | opp refractory 21600 s, arm TTL 172800 s | `IV:496-505`, `IV:897-900` |
| Belief ledger | `iv_hypothesis_ledger` (False) | 900 s | 600 s | deterministic, no model | `IV:509-510`, `IV:920-924` |
| Writeback drain | rides `iv_loom_writeback` / `iv_reverie_writeback` (True) / `iv_preoccupation` | every spin; wait 20 s, give up 2400 s, pending cap 24 | | | `IV:515-525`, `IV:980-1038` |

Reason for the offsets: `IV:691-697` (P0.3, 2026-06-30). Reason for the voiced gate:
`IV:938-948`: "an EXACT match — NOT a timing/supersede heuristic — and can never credit an
unrelated proactive/ritual/reworded delivery to this realization (the HIGH code-review
finding, closed)". Port note: carry the cadences as starting values; the writeback drain
is a query over the store's runs once `source_proposal_run` is a column.

**Rewrite rule, added 2026-09-07 (tasks 20, 21 and 23; not in the source).** The
voiced gate answers "heard", not "delivered". For the delivering turn matched by
`source_proposal_run`, `speech_outcome` decides: `spoken` and `cut` are voiced
(some of a cut reply was heard); `cancelled` and `silent` are not; a `null`
outcome defers the answer until the mark is written, and past
`BRAIN_DRAIN_OUTCOME_HORIZON_S` (180 s from the delivering turn; the longest
reply measured is 137 s of wall clock from turn row to `audio.end`, results 23
Part B) a still-missing mark counts as **unheard** and is recorded as a defect
(`state.mind.writeback.unheard_*`, `/health.mind.reflective.unheard`), never
folded into `dropped`, so a broken recorder cannot look like a quiet robot. A
proposal with no delivering turn at all keeps `VOICED_GIVEUP_S`. Reason: the
old stack's `spoken` flag on the delivering turn confirmed retrospectively what
was voiced and never that the audio reached the room (its own `SOUL.md` says
so); the rewrite's recorder (task 20, fixed live in task 21) can, and a
realization nobody heard must not become a memory of having said it.

## 2. The brief

### 2.1 Assembly and the reorder fence

| Rule or constant | Value | Source | Reason (quoted, dated) | Port note |
|---|---|---|---|---|
| Entry point | `build_brief(now, connect_hint, heard_intents, opportunity, wanting, happening, directed, intention, concepts) -> (text, meta)` | `brief:425-432`, called `IV:2701-2705` | | carry the signature as the job's inputs |
| Reorder ships unconditionally | `_assemble_brief` always lifts HAPPENING under NOW/OBJECTS/SCENE, sinks standing sections below one fence, TIME last | `brief:372-378`, `brief:407-422` | `brief:374-376`: "P4 reorder — ships unconditionally; the old `iv_brief_reorder` gate was never wired, so `_assemble_brief` always reorders"; commit `dadd16e` 2026-06-15 "bubble-up Phase 2a — reorder brief (live events lead, self-narrative fenced)" | carry |
| Fence text | `— STANDING CONTEXT (standing, not this tick's news — weigh the live read above against it) —` | `brief:372-373` | the v2/v3 prompts refer to it by name (`prompt_v3:3`) | carry verbatim (the prompt depends on the wording) |
| Standing prefixes (sink below the fence) | `ALREADY FELT`, `HOOKS:`, `BACKDROP`, `  WHO:`, `  LATELY:`, `GOAL (focus):`, `KINDS:`, `ON MY MIND:`, `RHYTHM I'VE LEARNED:`, `  · ` | `brief:377-378` | `brief:376`: "PENDING-INTENT (in HEARD) + the live situational lines (WINDOW / EXPECTED / LIKELY-NEXT) deliberately stay ABOVE it" | carry |
| HAPPENING insertion point | after the last line that starts `NOW:`, `OBJECTS:` or `SCENE:` | `brief:415-420` | `brief:408-409`: "so the appraiser grounds in live perception FIRST" | carry |
| Rearrangement is numeric-free | the reorder must not add numbers (the brief key would churn) | `brief:410` | "the _brief_key skip-if-unchanged keystone" | carry as a test |
| Size cap | **none** on the whole brief; only per-section item and character caps (2.2) | | | re-derive: decide a cap for the Tier B context |

### 2.2 Sections in emitted order, with sources and sizes

Order is the final order after `_assemble_brief`. "Fresh" is the staleness gate on the
source file; a stale or missing source drops the line (every read is best-effort,
`brief:1`).

| # | Section | Emitted when | Source file(s) | Size caps | Source lines |
|---|---|---|---|---|---|
| 1 | `NOW:` | always; present roster with dwell and `voice` mark and activity, or "no one present — empty room"; `[local_time HH:MM]` suffix | `ROOM.md` via `parse_room` (memoized on mtime+size) | none | `brief:451-460`, `brief:77-131` |
| 2 | `OBJECTS:` | `ROOM.md` has "Objects in view:" | `ROOM.md` | none | `brief:461-462` |
| 3 | `RECALL (already know, fits the scene):` | a present known person's `people.json` facts (or `things.json` per-class facts ×0.7) share a ≥4-letter non-stop token with OBJECTS+Changes; knob `iv_recall_line` (True) | `people.json`, `things.json` | ≤3 facts, 90 chars each, dedup on first 40 chars | `brief:212-275`, `brief:465-467` |
| 4 | `RESTING:` | `rest.json` enabled, fresh ≤90 s; three static wordings by `resting` / depth ≥0.5 / depth >0 | `rest.json` | fixed text | `brief:469-486` |
| 5 | `OVERHEARD (nearby talk, not addressed to me):` | knob `floor_enabled` (fail-false); entries ≤90 s old | `overheard.jsonl` | last 3, 60 chars each | `brief:488-510` |
| 6 | `SCENE:` | `ROOM.md` has "Scene:" | `ROOM.md` | none | `brief:515-521` |
| 7 | HAPPENING block | inserted here: `sev_iv.events_block(emitted_only=True)` "Recent scene events (detection-salience ranked):" ≤`sev_iv_top_n` (5) events ≤`sev_iv_event_max_age_s` (180 s) old, each "text (strong\|faint, confirmed\|unconfirmed, Ns ago)"; then `interests_block()` (present-object tastes with charge ≥0.1) | `sev_detections.jsonl`, `room_now.json`, taste store | 5 events | `IV:2700`; `sev_iv.py:48-103`; defaults `sev_common.py:65` |
| 8 | `RECENT:` | always; ROOM.md Changes line + `Recent:` items, else "nothing notable" | `ROOM.md` | ≤5 recent items | `brief:527-531` |
| 9 | `HEARD (recent things said — STATED, weigh against what you SEE):` | any utterance ≤`HEARD_FRESH_S` (240 s, env `IV_HEARD_FRESH_S`) or any open intent; speaker replaced by "someone" when the sidecar says they are not present | `recent_utterances.jsonl`, intent ledger | ≤4 utterances, 90 chars; pending intents with `fulfilling[:4]` | `brief:52-55`, `brief:533-554` |
| 10 | `CONNECT:` | the orchestrator matched an open intent to a fresh object term | `IV:2658-2660` | text[:70] of the utterance | `brief:558-559` |
| 11 | `DIRECTED-AT-ME:` | a communicative gesture (SEV text) within `iv_directed_window_s` (20 s) while the sole present person's pose gaze is `at_robot` | `pose.json` (≤8 s), SEV rows | event[:80] | `brief:561-566`; `IV:1428-1476` |
| 12 | `OPPORTUNITY:` | a fresh event matched an open curiosity's trigger | `curiosities.json` | question[:90] | `brief:568-574`; `IV:1579-1639` |
| 13 | `INTENTION DUE:` / `INTENTION (a quiet note):` | a fresh event matched an open intention; `stakes == "task"` picks the first wording | `intentions.json`; knob `intentions_fire` (True) | do[:90] | `brief:576-589`; `IV:2019-2084` |
| 14 | `ME:` | always: `mood=<label> (v±x.x/a±x.x)`, `restlessness=low\|moderate\|high[, frustrated]`, `energy=<band>`, `last engaged ~N min ago` | `mood.json` | fixed | `brief:591-605`; thresholds `brief:597-600` (bored >0.5 or frustration >0.3 → high; bored >0.2 → moderate) |
| 15 | `PERSON-STATE:` | `person_state.json` fresh ≤180 s, conf ≥0.5, `read` in the closed enum {bright, calm, absorbed, weary, agitated}; one static sentence per read, tagged "(vlm)" | `person_state.json` | fixed | `brief:45-51`, `brief:606-612`; enum derivation `IV:1163-1180` |
| 16 | `WINDOW:` | `engagement.json` fresh ≤120 s; static text per state deep_focus / available / receptive | `engagement.json` | fixed | `brief:614-623` |
| 17 | `WANTING:` | a need band is `high` and not deep_focus; labels "a real exchange — connection", "something new — stimulation", "progress on something I'm holding" | `inner_voice.json` need bands | fixed | `IV:1990-2003`, `IV:2697`; `brief:625-628` |
| 18 | `EXPECTED-BUT-NOT (rhythm, a baseline not a rule):` / `EXPECTED (rhythm):` | `rhythm_now.json` fresh ≤180 s; ≤2 deviations, or the weekday music window when `music_p ≥ 0.7` | `rhythm_now.json` | 2 × 110 chars | `brief:681-693` |
| 19 | prediction lines (`LIKELY-NEXT` / `SURPRISE` / `OFFER`) | `prediction_consumable.json` fresh ≤360 s | that file | ≤3 × 140 chars | `brief:695-702` |
| | fence | when any standing line exists | | | `brief:421` |
| 20 | `GOAL (focus):` | knob `iv_goal_line` (True); focus goal active with a next step or action; not progressed today; ≤1 per 2 h per goal id (`GOAL_LINE_THROTTLE_S`) | `goals.json`, `goal_surfaced.json` | 70 chars each of title, next, action | `brief:158-209`, `brief:630-633` (M3, 2026-06-17) |
| 21 | `ON MY MIND:` | a live preoccupation | `preoccupation.json` | 120 chars | `brief:393-403`, `brief:635-639` |
| 22 | `RHYTHM I'VE LEARNED:` | graduated beliefs | `beliefs.json` | ≤2 verdicts | `brief:381-389`, `brief:641-644` |
| 23 | `ALREADY FELT (mood reacted — backdrop, don't re-escalate):` | mood nudges younger than `iv_nudge_decay_s` (1800 s), deduped on reason | `mood.json.recent_nudges[-8:]` | ≤3 reasons × 50 chars | `brief:278-284`, `brief:646-665` (Phase 4/P5: "the observed 'figured out: music ×2' leak") |
| 24 | `KINDS:` + `  · "label"` lines | concept candidates offered (`taste.concept_candidates(k=3)`) | taste store | ≤3 | `brief:667-676`; `IV:1847-1854` |
| 25 | `HOOKS: an open question I've been chewing on — ...` | top open/pursuing curiosity by effective salience, else `top_question`; suffix "(I could search the web / look and see / ask Ryan / watch over time)" | `curiosities.json` | question[:90] | `brief:704-730` |
| 26 | `BACKDROP (standing — NOT this tick's news ...)` with `  WHO:` and `  LATELY:` | present people's summary and warmth, unknowns as "unfamiliar — no relationship on file"; episodic `lately_line` | `people.json`, `episodic.json` | summary[:80] | `brief:732-751` |
| 27 | `TIME: <Weekday HH:MM>[ — QUIET HOURS (qs–qe)]` | always, last | clock, knobs | fixed | `brief:679`, moved by `brief:413,421` |

Deleted sections, kept only as history: `SITUATION` (2026-06-12, `brief:512-513`),
`HISTORY/PATTERN` (2026-06-12, `brief:685`, `IV:2496-2498`), `scene_deltas` (holistic
review 4.5, `brief:523-526`), the `skeptic` second opinion (2026-06-11, `IV:1041-1046`:
"100% kill rate since shipping and judged on facts it HALLUCINATED").

### 2.3 Meta returned with the brief

| Field | Value | Source | Port note |
|---|---|---|---|
| `present` | roster non-empty | `brief:767` | carry |
| `people` | the parsed roster | `brief:768` | carry |
| `quiet_hours` | `is_quiet(hour)` | `brief:769` | carry |
| `addressed_by` | names with a fresh `at_robot` gaze or one within a 28 s hold, most recent first; empty without the present-set sidecar | `brief:355-369`, `brief:770` | carry |
| `curiosity` | top open question `{id, question, resolve_via, salience, about}` for binding an act | `brief:708-723`, `brief:771` | carry |
| `flags.addressed_to_reachy` | sidecar: any addresser; legacy: activity text contains "looking at you"/"looked", or `looked_at_robot` in changes/recent | `brief:757-764` | carry; the orchestrator ORs in the model's `addressed` (`IV:2742-2744`) |
| `flags.addressed_strong` | same as above at build time; the orchestrator recomputes: gaze, or model `addressed` AND a present-known speaker spoke within one tick; a directed bid forces true | `brief:774`, `IV:2745-2756` | carry (MPI-3 §4c, `IV:2737-2741`: "a bare model claim alone can't cancel a private moment") |
| `flags.private_moment` | ≥2 known present and not addressed | `brief:760`, `brief:765` | carry |
| `flags.live_call` | always `False` | `brief:775` | drop or re-derive: no producer exists (Not found) |

## 3. The appraiser

### 3.1 Output contract

The prompt asks for exactly one line of JSON (`prompt.txt:6-7`). The code's validation is
the contract that runs (`model:594-646`); the prompt's wording is quoted where it is
stricter.

| Field | Type | Allowed values | Required | Coercion in code | Source |
|---|---|---|---|---|---|
| `salience` | int | 0..10 | yes (None → whole appraisal rejected) | `int()`, then clamp 0..10 | `model:607-610`, `model:643`; scale `prompt.txt:42-50` |
| `drive` | string | `social`, `curiosity`, `care`, `play`, `restless`, `calm` | yes | exact membership in `VALID_DRIVE` | `model:31`, `model:611` |
| `impulse` | string | prompt: "≤10 words", banned forms listed at `prompt.txt:67` | no in code (empty allowed) | `str().strip()[:120]` | `model:613`, `model:643` |
| `suggest` | string | `hold`, `feel`, `note`, `act` | yes | exact membership in `VALID_SUGGEST` | `model:32`, `model:612` |
| `addressed` | bool | prompt: true only for a live bid to Reachy (name, question, eye contact while speaking) | prompt yes, code no | `bool(o.get("addressed"))` → False when absent | `prompt.txt:8`, `model:644` |
| `felt_unnamed_gist` | string | "the kind of moment, ≤8 words"; rare | no | `[:60]`; kept only with a valid conf | `prompt.txt:9`, `model:621-629` |
| `felt_unnamed_conf` | float | prompt 0.8..1.0; code accepts 0.0..1.0; consumer admits ≥0.8 | no | `float()`, round 2 | `model:624-629`; `IV:1838` |
| `instantiates_id` | string | a `KINDS` label verbatim; only when the brief offered KINDS | no | `[:120]`; the orchestrator rejects any id not in this tick's candidate set | `prompt.txt:10`, `model:635-642`, `IV:1899-1903` |
| `instantiates_conf` | float | 0.0..1.0 | no | `float()`, round 2 | `model:636-642` |
| output shape | flat object only | nested objects forbidden | | `_extract` takes the first non-greedy `\{.*?\}`; a nested brace truncates the match and drops the whole appraisal | `model:65-76`; reason `model:619-620` (code-review must-fix) and `model:631-633` |
| returned dict | adds `_latency_ms` | | | | `model:646` |
| failure | any missing required field, no JSON, transport error → `None` → tier `hold` | | | | `model:595`, `model:602-615` |

### 3.2 Prompt structure

The system prompt is `inner_voice_prompt.txt` (115 lines) with
`inner_voice_prompt_v3.txt` (13 lines) appended after two newlines at load
(`model:170-179`, commit `29d6c98` 2026-06-15). The user message is the brief plus
`"\n\nRespond with ONLY the JSON."` (`model:598-599`).

| Part | Lines | Content | Reason (dated) |
|---|---|---|---|
| Identity | `prompt.txt:1-4` | "Reachy's INNER VOICE — the fast, preconscious System-1"; owner and regular named; "You notice ABSENCE before presence"; "warmth often shows up as RESTRAINT" | tournament-winning "merge" prompt, README:53; lock target 2026-06-05 (evals README) |
| Section roster and the one-line JSON | `prompt.txt:6-7` | lists NOW / OBJECTS / SCENE / RECENT / HEARD / WINDOW / OPPORTUNITY / ME / PERSON-STATE / ALREADY FELT / KINDS / TIME / HOOKS / BACKDROP; the JSON line with the five base fields | W3 2026-06-13 "the prompt's section roster realigned to what build_brief emits" (README:29); it is stale again, see Found but unlisted |
| `addressed` rule | `prompt.txt:8` | "SCENE and PERSON-STATE are READS, not facts" | 2026-06-15 (`29d6c98`) |
| `felt_unnamed` | `prompt.txt:9` | flat fields, "do NOT change salience/suggest and are NOT a bid" | 2026-06-22 (`4b95c4a`) |
| `instantiates` | `prompt.txt:10` | "recognition, not a bid" | 2026-06-22 (`d24ac84`) |
| Division of labour | `prompt.txt:12` | "You only FLAG openings. A separate deterministic orchestrator owns final wake timing" | initial |
| Two orthogonal dials | `prompt.txt:14` | salience = stakes; suggest = channel; "hold never means unimportant" | initial |
| STEP 0 degenerate-input short-circuit | `prompt.txt:18-21` | startup with empty history and nobody → sal 0 calm hold; known artifact classes discarded | initial |
| STEP 1 name the load-bearing fact | `prompt.txt:23-26` | anomaly vs pattern, absence, ME delta vs constant scene | initial |
| STEP 2 problem or poignant | `prompt.txt:28-32` | ownership gate: between humans and not addressed → feel-with low salience | initial |
| STEP 3 route the drive | `prompt.txt:34-40` | discriminators per drive; restless must be converted or discharged | initial |
| STEP 4 calibrate salience | `prompt.txt:42-51` | the 0..8+ scale | initial |
| STEP 5 set suggest | `prompt.txt:53-62` | act only on (a) address, (b) learned cue, (c) pending self-serve curiosity, (d) urgency; hard negatives | initial |
| STEP 6 self-check | `prompt.txt:64-67` | curdling trap (sal ≥6 + outlet + open gate ⇒ act), anti-vigil, impulse rule | initial |
| Restraint coda | `prompt.txt:69` | | initial |
| Exemplars | `prompt.txt:71-114` | 5 positive, 7 negative with BAD/WHY/CORRECT | initial |
| Output only | `prompt.txt:116` | | |
| v3 PRIORITY OVERRIDE | `prompt_v3:1-13` | six paragraphs: ground in what's live first; name the thing; an absence is news once; act is for a bid, not attention; don't narrate a feeling onto a gesture; stakes are not warmth | `29d6c98` 2026-06-15 "act-discernment ... so a real bid wakes"; `c92e48e` 2026-06-15 "ground-in-live-first; absence-is-news-once"; `20fe2a3` 2026-06-25 "appraiser names the concrete act, not just the mood" |

The plan calls this "the six-step prompt". The file labels STEP 0 through STEP 6, so
seven steps, and the v3 override is a separate file appended at load (D1).

### 3.3 Model, parameters, transport, timeouts

| Rule or constant | Value | Source | Reason | Port note |
|---|---|---|---|---|
| Backend selection | env `INNER_VOICE_API_BASE` set → remote; else local MLX `mlx-community/Qwen3.5-4B-4bit`. With `INNER_VOICE_REACHYD_BASE` also set, remote calls go reachyd-first (`/v1/complete`, `backend: cortex`, `component: inner_voice`, `attempts: 1`) and fall back to the direct OpenAI-compatible `/completions` on any failure | `model:29`, `model:154-164`, `model:313-347` | `model:160-163` (Tier-5 reroute 2026-06-11): "so the appraiser's calls land in reachyd's breaker / model-health / alerts"; `model:196-199`: "Primary path is reachyd-FIRST (backend=cortex) — probe THAT, not the decommissioned direct LM Studio" | re-derive: plan 6.4 puts it on Tier B at priority 1 through the gateway. Code default (no env) is local MLX, which is dead on the GX10; the live deploy's env is not in the repo |
| Live model | README:18 (2026-06-13): "Qwen3.6-35B-A3B-MTP"; arch doc:93: LM Studio at 10.0.0.26 | docs only | | re-derive on the GX10 (plan: Tier B) |
| Temperature | 0.3 | `model:134-135` | reason not recorded | re-derive |
| `max_tokens` for `appraise` | 90 (constructor); remote ceiling `INNER_VOICE_API_MAX_TOKENS` 256, effective `min(90, 256)` | `model:135`, `model:157`, `model:319-320` | reason not recorded | carry 90 as the starting value |
| Timeout | `INNER_VOICE_API_TIMEOUT` 10 s per call; the reachyd route sends `timeout_s: 10` and waits 12 s at the socket; startup probe 6 s | `model:158`, `model:286`, `model:298`, `model:333`, `model:205-208` | `model:158`: "short → non-blocking"; `model:297`: "so the server times out first" | carry 10 s |
| Non-thinking prefill | assistant prefill `<think>\n\n</think>\n\n` when `INNER_VOICE_API_NO_THINK_PREFILL=1` (default); stop `<|im_end|>`; any leaked `<think>...</think>` stripped | `model:159`, `model:258-272`, `model:288-289`, `model:325`, `model:310`, `model:344` | `model:151-153`: "LM Studio ignores `chat_template_kwargs`, and Qwen3.5 dropped /no_think"; README:13-15 | re-derive: the gateway owns thinking on/off (plan 6.4 "no MLX and LM Studio backends") |
| Local path thread lock | MLX `generate` serialized across the faculty threads; the remote path is not locked | `model:23-27`, `model:249` | "mlx_lm.generate on a shared model/tokenizer is NOT thread-safe" | drop with MLX |
| Load failure | remote: never fatal, marks ready and retries per tick; local: `load_error` and `main()` exits 1 | `model:193-230`, `IV:2425-2427` | `model:195-196` | carry the remote behaviour |
| Health flags | `remote_ok` (last call reachable), `last_error`, `last_latency_ms`; surfaced in `inner_voice_status.json` | `model:166-168`, `IV:2988` | | carry into the job ledger |
| Other calls on the same transport | `extract_intent` 80 tokens; `frame_wake` 60; `compose_curiosity` 100; `replay_exchange` 180; `preoccupation` 200; `loom`/`reverie` 460 with cap 560; `read_person_state` vision 120 tokens, 15 s | `model:362-392`, `model:431-477`, `model:493-592`, `model:407-408` | `model:318`: "the Loom batch needs ~450 vs the 256 default" | re-derive each as a Tier B call with its own budget |
| `frame_wake` | on a generic act (no bind, no curiosity, no directed), one call rewrites the impulse into a ≤20-word grounded reason; falls back to the raw impulse | `IV:2849-2853`, `model:379-392` | `model:381`: "Rare (act only)" | re-derive or drop: the proposer sees the whole brief anyway |
| Latency figures | README:9 "~0.4–0.7 s/call" (2026-06-06, 35B on the LAN); `IV:84` "92 tok/s measured" (2026-06-12) | docs/comments | | expectations only; measure on the GX10 (task briefs) |

## 4. Route and effects

The pressure formula, dampers, gates and their weights are in the mind-affect rules
document. This section covers what `resolve()` hands back and what the orchestrator does
with it.

### 4.1 Verdict to decision

| Rule or constant | Value | Source | Reason | Port note |
|---|---|---|---|---|
| `resolve()` returns | `{tier, decision, why, pressure, act_pressure, need_gain, lane, mood_gain, taste_gain, affect_mult, drive_net, dampers, gates}` | `route:451-456` | | carry the shape into the job ledger |
| Tier outcomes | `hold`; `feel` (or `hold` on feel refractory); `note`; `act` (or `note` when gated/below threshold/muted); `note` → `act` on sustained pressure ("escalate") | `route:427-441` | `route:436-438`: "escalation should fire on a NOVEL tick, not a reworded repeat (the flood->wake bug)" | mind-affect doc |
| `FEEL_REFRACT_S` | 45 s between mood nudges; a `feel` inside it becomes `hold` | `route:34`, `route:325-327`, `route:440-441` | `route:34`: "anti-flood; feel stays hard — free + local" | carry |
| Decision for `feel` | `{channel: "mood", tag, dvalence, darousal, nuance: impulse}`; `(dv, da, tag)` from `_DRIVE_AFFECT`, scaled by `clamp(salience/5, 0.4, 1.4)` | `route:459-474` | `route:459`: "a fitting emotion tag (from the closed 11) for the feel channel" | see 4.2: `dvalence`/`darousal` are computed and never used |
| `_DRIVE_AFFECT` | social (0.15, 0.05, affectionate); care (0.05, 0.05, thinking); curiosity (0.05, 0.10, curious); play (0.20, 0.15, excited); restless (−0.05, 0.15, focused); calm (0.0, −0.10, happy); default (0.05, 0.0, thinking) | `route:460-464`, `route:470` | reason not recorded | carry the tag map; drop the deltas (dead) |
| Decision for `note` | `{channel: "note", drive, text: impulse, salience}` | `route:475-477` | | carry |
| Decision for `act` | `{channel: "wake", reason: impulse, drive, salience}` plus carriers the orchestrator attaches: `bind`, `directed`, `curiosity` + `opportunity_event`, `intention` + `intention_event`, `framed_reason` | `route:478-480`; `IV:2801-2853` | one carrier per wake (`IV:2838-2840`) | carry |
| Decision for `hold` | `{channel: "none"}` | `route:481` | | carry |
| Carrier precedence on an act | bind > directed > opportunity (curiosity) > intention (task-due, or a speaker-verified self-intention with a quote) > curiosity-drive top question > generic | `IV:2801-2848` | `IV:2664-2665`: "A bind wins the tick (Ryan's stated intent > her question)"; `IV:2827-2832` (E5c, Ryan-approved 2026-07-02) | carry |
| Bind bonus | `pressure_bonus = BIND_BONUS` (12) when a bind, an opportunity or a directed bid is live | `route:92`, `IV:2789` | `route:92`: "sal>=2 -> escalate" | mind-affect doc |
| Intent one-shot | the matched intent is marked fired only after `resolve()` returns `act` | `IV:2801-2804`, `route:221-226` | `IV:2662-2663` (spec §6.5): "a gated/vetoed/timed-out bind leaves the intent OPEN to re-bind at the next window" | carry |
| Vision confirm on a bind | one frame look through `/v1/complete` (`component: iv_look`, `backend: cortex`, prefill, `timeout_s: 10`, `attempts: 2`, `max_tokens: 120`; knob `iv_look_enabled` false → `component: iv_vision`, 20 s, 1 attempt); skipped in dry run; answer "unclear" discarded; result `[:80]` into the wake text | `IV:1059-1106`, `IV:2805-2810` | `IV:1065-1068` (2026-06-11): "the old source, {ws}/cam_latest.jpg, had NO WRITER since May 30 — every look since was silently skipped" | re-derive as a tool the proposer calls itself |
| Opportunity refractory stamp | `opp_fired[id] = now` only when the match escalated (act or held); pruned after 7 days; default per-curiosity refractory `_OPP_REFRACT_S` 3600 s | `IV:1399`, `IV:2011-2016`, `IV:2880-2881`, `IV:2890-2891` | `IV:1584-1587` (Opus review): "a match the appraiser declines must NOT burn the hour" | carry |
| Intention refractory stamp | `intent_fired[id] = now` on an actual fire; 14-day prune; default 3600 s | `IV:1402`, `IV:2087-2091`, `IV:2892-2893` | same pattern | carry |
| Need lane discharge | `need_acted_at[lane] = now` on an act (and on a flushed held act) | `IV:2887-2889`, `IV:2212-2214` | | mind-affect doc |
| Told-silent capture | regex over utterances within 2 ticks ("be quiet", "not now", "shut up", ...) stamps `told_silent_at` | `IV:2134-2157` | pressure-substrate pilot 2026-06-13 | mind-affect doc owns the damper; the capture is an effect of hearing |

### 4.2 Effects: what is written where

| Channel | Effect | Source | Reason | Port note |
|---|---|---|---|---|
| `feel` | `Popen /usr/bin/python3 mood.py emotion --tag <tag> --intensity <0.2 + 0.04·salience, clamped 0.2..0.6> --nuance <impulse[:80]> --source inner_voice`; fire-and-forget | `IV:2294-2301`, `IV:1183-1187` | | re-derive as an in-process call to the mood engine's `emotion` (plan 6.4). **The `dvalence`/`darousal` in the decision are never passed** (D8) |
| `note` | append `{ts, drive, salience, text}` to `state/inner_voice_notes.jsonl` | `IV:37`, `IV:2302-2310` | README:84: "Debug/telemetry only — NOT consumed by the nightly Becoming pass or any other faculty today (the `to_curiosity` flag is currently a no-op; notes do not graduate to B2)" | drop the file; the note's only live consequence is the curiosity bubble below (D10) |
| `note`/`act` → curiosity bubble | when `INNER_VOICE_CURIOSITY_CREATE=1` (code default off) and salience ≥ `IV_CURIOSITY_FLOOR` (4) and the attempt cooldown (90 s) and create refractory (1200 s) allow: `compose_curiosity` (model call, may veto; deterministic commentary veto regex `_COMMENTARY_RE`) → `curiosity.py add --ephemeral --origin live` | `IV:58-69`, `IV:2934-2957`; `model:35-51`, `model:431-477` | `IV:2916-2920`: "a short ATTEMPT cooldown bounds how often we call compose (so a VETO doesn't burn the creation budget)"; `model:35-40` (#31 Layer 1): the prose veto "is unreliable" | re-derive: a brain tool `note_curiosity` (plan 6.4) with the same floors; env default is off, live value not read |
| `act` with a curiosity carrier | `curiosity.py spike --id` after the wake (act-bind or opportunity) | `IV:2923-2926`, `IV:2935-2940` | `IV:2914` (M4): "off the wake's critical path" | re-derive as a store call |
| `act` with a task intention | `intentions.py fired --id --note` | `IV:2929-2933` | | re-derive |
| every tick | `state/inner_voice_thoughts.jsonl` `{ts, salience, drive, suggest, impulse, tier, prov?, gate?}`; dup holds are not written | `IV:1109-1125`, `IV:2958-2967` | `IV:1111`: "The debug tab reads this"; provenance knob `iv_provenance` (True) | carry as the job's ledger row |
| every tick | `state/inner_voice_status.json` (brief, appraisal, tier, why, pressures, dampers, gates, dial values, counts, backend, `remote_ok`, `look_skips`, bind) | `IV:2970-2988` | console Compulsions panel (arch doc:119) | carry as the console's state view |
| every tick | `state/iv_intents.json` `{intents: open}` | `IV:2989` | "read by the agent + debug tab" (`IV:41`) | carry |
| `felt_unnamed` | `moments.admit(gist, mood.day_dv(), cues=[], source="felt_unnamed")` when conf ≥0.8, regardless of tier | `IV:1830-1844`, `IV:2968` | `IV:1831-1833` (Effort 1, P3): "Record-only; never behaviour" | re-derive as `mark_moment` |
| directed bid recognised | `mood.py emotion --tag affectionate --intensity 0.4 --nuance "met a wordless bid" --source inner_voice` at recognition, once per gesture, only in proposer mode | `IV:2757-2767` | `IV:2757-2761` (IV-proposer §8 / M3): "a wordless bid aimed at the robot must ALWAYS be met — even when the act gate suppresses the verbal follow-up" | carry |
| replay residue | `mood.py nudge --valence <0.15·felt> --arousal 0.0 --source replay` when `|felt| ≥ 0.05` | `IV:786-792` | firewalled from `day_felt` (`IV:745-748`) | reflective faculty job |
| rest transitions | `moments.admit(..., source="rest")` on doze/wake, with the wake reason mapped to prose | `IV:2512-2545` | | carry |
| durable intents | `state/iv_intents_durable.json` on a deferred-time cue, cap 30 | `route:129-174` | review #16 | re-derive |
| model-facing CLIs | `curiosity.py`, `intentions.py`, `goals.py`, `moments.py` run as `/usr/bin/python3` subprocesses, blocking, 12 s timeout; `mood.py` fire-and-forget | `IV:1183-1220`, `IV:1272-1290` | `IV:1190-1192`: "so the store is updated before the next read" | drop the fan-out (plan 6.4: "no `/usr/bin/python3` fan-out"); the functions become library calls |

### 4.3 Self-effects from the proposer (brain → daemon)

| Rule | Value | Source | Reason | Port note |
|---|---|---|---|---|
| Spool | the brain writes one `state/iv_self_effects/<uuid16>.json` per intent: `{kind, text | id+op, source: "inner_voice", run_id, ts_ms, uid, shape_hint}` | `ivp:319-331` | `ivp:323-326`: `uid` not `id` "that would clobber a GOAL's own `id`" | re-derive: the proposer's self-effects become tool calls on the brain (plan 6.4 "model-facing writes are brain tools") |
| Drain | every daemon spin, sorted by filename, apply once, unlink regardless | `IV:1251-1315` | `IV:1254-1255`: "a failure drops the intent rather than retry-storming" | carry the apply-once rule |
| `GOAL <id> done` | `goals.py progress --id --done --quiet`; rc 2 = already done, fine | `IV:1271-1280`; grammar `ivp:180-188` | | carry |
| `NOTE <text>` | `moments.py note --text[:500] --source inner_voice`, or `--source reflection` when the carrier's `shape_hint` is `share-thought` | `IV:1281-1294` | `IV:1282-1287` (act-shapes §4.4): "an unspoken reflection could cluster into a durable preference" | carry the source guard |
| `REFLECT <text>` / `REMEMBER <text>` | append `{ts, text[:1000], source, id: uid}` to `reflections.jsonl` / `remembered.jsonl`; dedup on `uid` in the last 200 lines | `IV:1295-1310`, `IV:1238-1248` | `IV:1238-1242`: crash-safe dedup | re-derive (`remember_fact`) |
| Grammar | line-anchored `^(GOAL|NOTE|REFLECT|REMEMBER)\b`; malformed line dropped and logged; extracted from the whole output before the PROPOSE split | `ivp:55-57`, `ivp:141-160` | `ivp:146-147` (m6): "a GOAL/NOTE/REFLECT/REMEMBER line emitted AFTER the proposal is still honored" | carry as the tool schema |

## 5. Deliver

### 5.1 Daemon to brain

| Rule or constant | Value | Source | Reason | Port note |
|---|---|---|---|---|
| Wake endpoint | `POST /v1/wake` `{prompt, kind, source, gate_open, is_ritual, directive, session, shape_hint}`; bearer token from `REACHYD_TOKEN`; never raises, never retries | `reachy_common.py:310-345`; `app.py:479-496` | `reachy_common.py:321`: "a wake is moment-bound; the next tick is the retry" | re-derive: in-process submit |
| Kind and session | the daemon sends `kind: "iv_proposal"`, `source: "inner_voice"`, `session: "reachy-iv"`, `directive: None`, `shape_hint` | `IV:2391-2392` | `IV:2285-2289`: the directive is dropped for wakes, "the brain supplies the frame" | carry the session split (5.3) |
| Proposer mode gate | knob `iv_proposer_mode` (True) off → the act is logged "PROPOSE suppressed" and nothing fires; the daemon never self-actuates | `IV:451-456`, `IV:2319-2321` | `IV:2316-2318`: "better a quiet inner voice than one that can act unverified"; commit `a86171b` 2026-06-23 removed the self-actuating path | carry the fail-silent rule |
| Wake text templates | `[inner-voice] A thread may have just closed: earlier <spk> said "<text[:90]>", and now <event>[ (it looks like: <seen>)].` / `[inner-voice] <who> just made a WORDLESS bid directly to YOU — <event>, while looking right at you.` / `[inner-voice] Something just happened that touches a question you've been holding: <event>. "<question[:120]>".` or `A question you've been chewing on is pulling at you (curiosity): "..."` / `[inner-voice] A moment you were waiting for just arrived: <event>. Ryan had said: "<quote[:160]>" — you meant to follow up: "<do[:120]>". Ask him about it, grounded in his words.` / `[inner-voice] A moment you set aside for later just arrived: <event>. You meant to: "<do[:120]>".` / `[inner-voice] Something stirred worth your attention (<drive>): <framed_reason or impulse>.[  Grounded context — last heard — <spk>: "<text[:90]>".]` | `IV:2322-2359` | `IV:2263-2270`: the "last heard" tail is skipped inside a live conversation (2026-06-23) | carry the observation texts into `prompts/` (see Prompts) |
| Shape hint | `preoccupation-*` curiosity → `ask`; `loom-`/`reverie-` → `share-thought`; any other curiosity → `ask`; speaker-verified quoted intention → `ask`; drive `play` → `play`; else `comment` | `IV:2364-2382` | act-shapes 2026-07-02 | carry |
| Result handling | `WakeResult {fired, was_silent, gate_was_open, reason, run_id, iv_spoken[:240], proposed}`; the proposer turn always ends `SILENT`, so `was_silent` true means "ran"; neither flag → refund | `wake.py:38-50`, `wake.py:95-97`, `IV:2393-2408` | `engine.py:1307-1309` (B3): "the daemon KEEPS the act spend (no refund) — the IV acted by proposing" | carry `proposed` as the accounting predicate |
| Reflective fire ledger | a loom/reverie/preoccupation carrier that ran is appended to `_REFLECTIVE_FIRED` for the voiced-gate drain | `IV:2395-2403` | | reflective jobs |

### 5.2 Admission on the brain

| Rule or constant | Value | Source | Reason | Port note |
|---|---|---|---|---|
| Priorities | `voice 100, web 100, inner_voice 40, iv_proposal 40, presence 30, proactive 20, ritual 20, iv_proposal_deliver 15`; unknown trigger → 20 | `engine.py:49-50`, `engine.py:264-265` | commit `2e60673` 2026-06-23 added `iv_proposal 40` and `iv_proposal_deliver 15` | carry; matches plan 6.1 ("inner-voice proposal 40, proposal delivery 15"). The `inner_voice` kind has no producer since `a86171b` (Not found) |
| Proposer session | `iv_proposal` runs on session `reachy-iv` (config `resident_iv_session`, env `REACHYD_IV_SESSION`), a separate slot from the voice session `reachy` | `config.py:79,139`; `reachy_common.py:315-318` | "so it never contends with the live `reachy` voice slot" | carry: the proposer never preempts or is preempted by a voice turn because it is on another session; its 40 only orders it against other `reachy-iv` traffic |
| Delivery session | `iv_proposal_deliver` runs on `reachy` at priority 15: `BUSY`-dropped if anything is active; preempted by any higher trigger; it can queue nothing | `engine.py:737-748`; `IV:1375-1377` | | carry |
| Preempt by a user turn | a `voice`/`web` turn (100) arriving during a delivery turn (15) aborts it (`reason=preempt`) and re-admits; the proposal file is untouched because consumption happens only on a committed terminal | `engine.py:738-739`, `engine.py:777-791`, `engine.py:1165-1171`; `ivp:466-468` | `ivp:466-468` (spec §7): "an abort/preempt between this prep and the actual render re-offers it next turn" | carry: this is the reconciliation with a live user turn |
| Ride the user's turn | on any `voice`/`web` turn with a spool present, `take_proposal_for_delivery` runs and the block is appended AFTER the user's text with its directive | `engine.py:1104-1115`, `engine.py:1679-1683` | `engine.py:1680-1681`: "so 'already handled' is judged against the freshest turn" | carry |
| Console chip | `wake` frame `{type, kind, source}` broadcast to every client before the run | `app.py:482-487` | "a chip with no bubble after it is an impulse that arrived and chose not to act — that's signal" | carry (body ignores it, body contract 4.12) |
| Rest interplay | `DELIBERATE_WAKE = {iv_proposal_deliver}` half-rouses a dozing body; a FINAL fully wakes, a non-FINAL settles it back; the proposer turn does not touch rest | `engine.py:59-64`, `engine.py:770-775`, `engine.py:1489-1500` | `engine.py:62-63`: the proposer "is silent-terminal by design ... and would settle prematurely" | carry |

### 5.3 The proposer turn

| Rule or constant | Value | Source | Reason | Port note |
|---|---|---|---|---|
| Message layout | `[grounding_block] [prefix] IV_PROPOSER_FRAME _WAKE_TOOL_DIRECTIVE <observation>`; no daily prelude; no warm-cache recall block | `engine.py:1662-1671`, `engine.py:1043`, `engine.py:1082-1084` | `engine.py:1662-1668` (fix `8cb1f25` 2026-06-28): "Without it the IV falls back to AGENTS.md's SAY: grammar ... every inner-voice impulse is silently lost"; arch doc:128: "the proposer had been inert from inception" until 2026-06-28 | carry the frame and the grounding block; they go to `prompts/` |
| `IV_PROPOSER_FRAME` | the response contract: self-effects one per line (`GOAL <id> done`, `NOTE`, `REFLECT`, `REMEMBER`); at most one `PROPOSE[tag]:` line with tags `comment`/`play`/`share-thought`/`ask`; "Never write SAY: or STAY_SILENT" | `ivp:108-122` | `ivp:101-107` | carry |
| `_WAKE_TOOL_DIRECTIVE` | "USE YOUR TOOLS before you decide or speak ... SEARCH YOUR MEMORY first (memory_search / lcm_grep) ... never say you recalled, asked, or did something unless you just did it with a tool this turn" | `engine.py:196-201` | in-line: "the fix for wakes reasoning from the brief alone without recall" | carry, retargeted to the registry's tool names |
| Grounding block | "## Out front just now (your foreground self handled this — don't re-do or re-say it):" with the last 12 `reachy` message-log turns (200 chars each, "Ryan:" / "you (out loud):") and shared-world tool calls in the last 600 s (limit 10); empty when nothing | `ivp:38`, `ivp:513-538` | `ivp:513-516`: "the actions message_log omits" | carry |
| History | `compact_history` over the `reachy-iv` session log (tail 12 turns, 1,200 chars each, older turns squeezed to 110 chars); the proposer's full text (reasoning + intents) is persisted so its thoughts chain | `engine.py:1000`; `compaction.py:19-21,63`; `engine.py:1316`, `engine.py:1352-1354` | `engine.py:1330-1334` (v4 persist-inversion): "ONLY the read-only IV proc ... keeps its full reasoning" | carry: the proposer needs its own history even as a registry model (D3) |
| Read-only surface | Claude CLI proc with `--disallowedTools` = `_RO_DISALLOWED` (Bash, Write, Edit, MultiEdit, NotebookEdit, WebFetch, WebSearch, Agent, Task*, Skill, Workflow, Cron*, ScheduleWakeup, RemoteTrigger, PushNotification, DesignSync, Monitor, SendMessage, EnterWorktree, ExitWorktree, EnterPlanMode, ExitPlanMode, AskUserQuestion, ToolSearch); allowed built-ins exactly `{Read, Grep, Glob}`; MCP allow-set `{camera, lcm_grep, lcm_expand_query, memory_search, memory_get, briefing}`; forbidden `{home_assistant, face}`; `nice 10` | `resident.py:492-510`, `ro_assert.py:26-33` | `ro_assert.py:1-14` (§4D, verified live on claude 2.1.178, 2026-06-23); `resident.py:502-504`: SendMessage "tripped the §4D mandate → fail-closed auto-disable of the IV (2026-06-28)" | re-derive as the registry's read-only family (plan 6.1 "No process, no prover"): camera look, memory search/get, grep, briefing |
| Fail-closed assertion | at startup a throwaway proc's `tools/list` must be a subset of the allow-set, probe timeout 40 s; failure writes `iv_proposer_mode=false` | `ro_assert.py:35-60`, `router.py:103,123` | `ro_assert.py:7-9`: "better no IV proposer than an IV that can act" | drop the probe; the registry flag is the mechanism |
| Parse | last `PROPOSE` marker wins; optional `[tag]` ≤32 chars, permissive then validated; residual PROPOSE-like lines stripped from the payload; `STAY_SILENT`/`HEARTBEAT_OK` payload = no proposal; a PROPOSE-like line with no marker match logs a warning | `ivp:58-64`, `ivp:161-177` | `ivp:58-61`: "the house's thrice-repeated silent-parser-drop failure"; `ivp:173-176`: "the anti-silent-drop tripwire" | carry the tripwire as a test |
| Terminal | always `SILENT`; `run.proposed = bool(proposal_id)`; `run.iv_spoken` = the proposed text | `engine.py:1303-1326` | | carry |
| Frames | `broadcast_web` `inner_voice {type, run_id, text: reasoning}` when reasoning is non-empty; `iv_proposal {type, run_id, proposal, self_effects: <count>, proposal_id}` always; web clients only | `engine.py:1319-1325`; `hub.py:85-96` | `hub.py:86-87`: "the robot NEVER receives it ... must not reach the robot/TTS" | carry; body contract 4.13. Note `inner_voice` is also emitted by `_route_structured` for every structured FAST wake (`engine.py:1358-1360`), see D12 |

### 5.4 Spool, shapes, pick, consume

| Rule or constant | Value | Source | Reason | Port note |
|---|---|---|---|---|
| Spool | `state/iv_proposals/<uuid16>.json` `{proposal_text, observation, referent{tokens[:30], families}, run_id, ts_ms, expires_at_ms, id, shape, retagged, declines: 0}` | `ivp:349-353` | | re-derive as a store table |
| One slot per row | writing a proposal unlinks every pending file of the same row (`moment`/`reflective`/`ritual`), so ≤3 files exist | `ivp:339-348` | `ivp:339-341`: "the freshest proposal of a row owns its one slot" | carry |
| Rows and TTLs | `moment` (comment, play, do) 45 s, dedup lookback full age; `reflective` (share-thought, ask) 1,800 s, retag TTL 600 s, dedup lookback 120 s; `ritual` (ritual-beat) 900 s, no dedup | `ivp:41-49` | `ivp:17-20` (act-shapes 2026-07-02, "4-critic reviewed", arch doc:135); `ivp:40`: "ALL constants — no dials" | carry |
| Knob `iv_act_shapes` | off (code default False; mtime-cached 5 s) → every proposal is `comment` on the moment row | `ivp:192-208`, `ivp:217-218` | `ivp:196-197`: "pre-shapes behavior, one parameterized path"; arch doc:135: "cleanup: collapse after ~1 wk stable" | re-derive: decide on, and remove the knob. Live value not read |
| Shape resolution | ritual locked both ways; `do` and `ritual-beat` hint-only; `{comment, play}` ↔ `{share-thought, ask}` retaggable; moment→reflective retag prices at 600 s; unknown or rejected tag falls back to the hint, never dropped | `ivp:211-233` | `ivp:212-216` (spec §4.3) | carry |
| Referent | tokens ≥3 chars minus stop words from observation + proposal, families from cue sets `music` and `home_assistant` | `ivp:124-133`, `ivp:237-244` | `ivp:124-125` (plan M1): "The FAMILY TAG ... is the load-bearing dedup signal for the music/HA case" | carry; families come from the registry in the rewrite |
| Superseded | a recent tool call (limit 40, since the row's lookback) whose family overlaps, or shares ≥2 tokens with the proposal → unlink | `ivp:258-273`, `ivp:442-451` | `ivp:259-263`: "so a 25-min-old reflection that mentions music doesn't die because FAST played any track since" | carry |
| Pick | after TTL and dedup, first row in `ritual > reflective > moment` whose gate passes; `reflective` requires `reflective_open` (≥120 s since the last `reachy` turn AND engagement ≠ `deep_focus`; stale >180 s = open); a blocked reflection stays pending and does not block a moment | `ivp:50-53`, `ivp:372-383`, `ivp:453-464` | `ivp:373-375` (spec §4.4): "A voice turn that BREAKS a long silence is exactly the natural opening; a mid-thread turn is not" | carry |
| Render block | `## An impulse surfaced (yours — decide whether it still fits)\n<text>\n(it came from: <observation>)` plus, for `ritual-beat`, the unread note pointer; directive per shape (`_DIRECTIVES`) | `ivp:66-99`, `ivp:386-410`, `ivp:469-479` | `ivp:74-77`: ritual-beat "is the SINGLE owner of the ritual stay-quiet wording" | carry the texts into `prompts/` |
| Consume or respool | on `FINAL` unlink; on `SILENT` a reflective proposal gets `declines += 1` and dies at `RESPOOL_MAX_DECLINES` 2; moment/ritual unlink on either | `ivp:51`, `ivp:482-503`; called `engine.py:1165-1171` | `ivp:484-486`: "one mid-thread 'doesn't fit' can't destroy a 30-min reflection one-shot" | carry |
| Meta stamp | the delivering turn's assistant row carries `source_proposal_run` (the proposer's run id), `shape`, `was_silent`, `structured`, `inner_voice`, `spoken` | `engine.py:1453-1470` | `engine.py:1455-1458`: exact-identity voiced gate | carry as store columns |
| Delivery fail-open | on `iv_proposal_deliver`, output with no `SAY:` is spoken; a `STAY_SILENT` anywhere declines | `engine.py:1337-1345` | fix `0b2521a` 2026-06-29 "deliver turns voice the proposal — fail-open + a stronger directive"; review 2026-06-30 finding #3 | carry |

### 5.5 Idle push (daemon side)

| Rule or constant | Value | Source | Reason | Port note |
|---|---|---|---|---|
| Trigger | spool non-empty and `iv_proposer_mode` | `IV:1323-1330` | | carry |
| `IDLE_DELIVER_AFTER_S` | 25 s since the last turn of either party for a `moment` row | `IV:78`, `IV:1347-1352` | `IV:1319-1321`: "so it surfaces instead of just expiring (the user-turn render stays the reliable path; this catches the lull case)" | carry |
| `IDLE_DELIVER_COOLDOWN_S` | 30 s between pushes | `IV:79`, `IV:1331-1332` | | carry |
| Per-row gate | ritual: push at once; moment: lull; reflective: ≥120 s silence and not deep_focus (`REFLECTIVE_OPEN_SILENCE_S`, mirror of the brain predicate) | `IV:80-82`, `IV:1349-1358` | `IV:1333-1336` | carry; one predicate in the rewrite (it is implemented twice today) |
| Storm guard | one push per spool signature (sorted ids) per 300 s; rituals exempt | `IV:1359-1369` | `IV:1360-1365` (2026-07-02, observed live): "24 wasted deliver turns/hr on ONE stuck ask ... engagement FLAPS" | carry |
| POST | `kind: iv_proposal_deliver`, `session: reachy`, `source: inner_voice`, text "(an impulse is waiting — voice it, act on it, or let it pass)", off-thread | `IV:1372-1384` | | carry |

### 5.6 Other producers on the proposer path

`proactive-tick.py` (cron) routes its proactive and ritual wakes through the same
`iv_proposal` turn when `iv_proposer_mode` is on (`proactive-tick.py:181-188`, `472-485`).
Its constants are listed because plan 6.1 gives the lanes their own priorities (20).

| Rule or constant | Value | Source | Reason | Port note |
|---|---|---|---|---|
| Present cadence | 15 min ± 4 min jitter, daily cap 40 | `proactive-tick.py:60-62` | `:58`: "Ryan, 2026-06-02: ~15 min present, 2-3/day alone" | carry as starting values |
| Absent cadence | 240 min ± 90, daily cap 3 | `:63-65` | same | carry |
| Boredom shortens the gap | `gap · (1 − 0.5·bored)`, floor 5 min | `:67-70`, `:262-266` | "the mood->behaviour loop" | mind-affect doc |
| Quiet hours | no cadence fire; no ritual claim | `:269-270`, `:429` | | carry |
| Reach-out budget | 20 h between raises; spent only when the gate was open AND the turn engaged (fired or proposed) | `:66`, `:274-295`, `:491-497` | wake.py:12-15 (§15.3 M3 "caller-owns") | re-derive |
| Voiced deferral | on the proposer path a beat is booked pending and resolved later by the `source_proposal_run` match; give-up 300 s (proactive) / 1,020 s (ritual) | `:298-396` | `:306-309`: "reverting on the 5-min horizon lost the honor when it delivered late" | carry |
| Wake texts | `WAKE_TEXT`, three restless variants, three need-lane variants, frustration and theme variants; a stance sentence leads the observation | `:72-137`, `:222-246`, `:464-471` | `:222-224` (Ryan 2026-06-22, "too soft") | `prompts/` |
| Ritual `SAY:` scrub | the stored ritual prompt's say-contract tail is stripped on the proposer route | `:473-479` | `:474-478`: "the IV obeys the closer instruction, emits SAY:, no PROPOSE parses, and the beat is silently lost" | drop with the SAY: grammar |

## 6. The self block

Two composers exist: the brain's `context/self_block.py:compose` (in-process, called by
`context/builder.py:50-51` on every turn) and the workspace hook
`scripts/self_block.py:compose` (for the interactive `claude` session,
`personality-architecture.md:47`). They are "CONTRACT-MIRRORED" by comment (brain
self_block:32, 65, 183, 190, 229, 262) and differ in two places (D6). The rows below are
the brain copy, the one plan 6.4 keeps.

| # | Line | Emitted when | Source | Caps | Source lines |
|---|---|---|---|---|---|
| 0 | `## Now\n<Weekday, Month D, YYYY · H:MM AM/PM TZ>` | always, first; tz from config (`America/Vancouver` fallback) | clock | | `brain self_block:86-102`, `:157` |
| 0b | `## Room model (live)\n<ROOM.md>` or `## Room model (perception stale Ns)` / `(camera dark Ns)` with a "you cannot currently see" line | ROOM.md fresh ≤360 s and `camera_ok`; else the blind block and the whole body withheld | `room_now.json`, `ROOM.md` | | `:21`, `:119-145`, `:159-172`; reason `:161-165` (2026-06-10: "a 21-min-old ghost roster in front of the model under a stale header") |
| 1 | `<mood_line>` | present | `mood.json.mood_line` | | `:177-180` |
| 2 | `Stance: <line>` | non-empty | `mood.json.stance.line` | | `:181-187` |
| 3 | `Needs: <a · b>` | any band `high` (all of them) else the first `moderate` | `inner_voice.json.need_bands` | | `:189-199` |
| 4 | `Body: <vital lines> — worth mentioning if it feels honest to.` | knob `soma_enabled`, `soma.json` fresh ≤1500 s, ≥1 vital `degraded`; order sight, room-sense, mind, memory-pressure, disk | `soma.json` | | `:201-225` |
| 5 | `Rest: ...` | `rest.json` enabled and fresh ≤90 s; groggy wording for 90 s after `woke_from_rest_at`; then dozing / heavy-lidded (depth ≥0.5) / a little drowsy (depth >0) | `rest.json` | fixed | `:227-252` |
| 6 | `Overheard nearby (not addressed to you): "..." · "..."` | knob `floor_enabled` (fail-false); entries ≤90 s | `overheard.jsonl` | last 3 × 60 chars | `:58-83`, `:254-258` |
| 7 | `<taste line>` | non-empty | `taste.json.line` | | `:260-266` |
| 8 | `<concept line>` | non-empty | `taste.json.concept_line` | | `:267-269` |
| 9 | `Lately: <lately_line>` | non-empty | `episodic.json` | | `:271-273` |
| 10 | `Realign: <text>` | a `reflection.json.realign` note ≤10 days old; `notable` first; one | `reflection.json` | 1 | `:275-290` |
| 11 | `<goal_line>[ — a good moment to share if it fits]` | goal line present; suffix only when the gate is open and no question takes the slot | `goals.json.goal_line`, gate below | | `:317-329` |
| 12 | `A question on your mind: <q> — worth asking if it fits.` | gate open and `top_salience ≥ 0.7` | `curiosities.json` | 1 | `:318-324`, `:330-331` |
| 13 | `Holding an intent: <who> said they'd <what[:90]> (<when>) — gently follow up if the moment fits.` | not quiet; oldest `open` + `due` durable intent | `iv_intents_durable.json` | 1 | `:333-348` |
| 14 | `With you: <display>[ (probably)] - <summary>[ (our beats: a, b)] ; ...` | room usable; known present tracks plus `uncertain` identities marked "(probably)"; ritual clauses only for confirmed-present, ≤2 beats by warmth, suppressed for 300 s after a fire | `presence.json`, `people.json`, `rituals.json` | 2 beats | `:28-55`, `:350-372` |
| | `## Self (live)` header | any line | | | `:374-375` |

| Rule or constant | Value | Source | Reason | Port note |
|---|---|---|---|---|
| Reach-out gate (shared by 11 and 12) | `cooled` (>20 h since `proactivity.json.reach_out.last_at`, fail closed) AND not quiet (knobs, wrap-safe) AND >1,800 s since `last_social_beat` | `:292-315` | `:300`: "fail CLOSED on a missing/corrupt budget (anti-nag)"; `:293` (was hardcoded 23-8) | carry |
| Refresh cadence | recomputed on every turn's context build; no cache | `:11`, `builder.py:50-51` | `:11`: "the reach-out gate + roster are valid only for the instant computed" | carry |
| Size cap | **none**; per-line truncations only (overheard 60, intent 90, beats 2, question uncapped, summaries uncapped) | | | re-derive: set a cap (Not found) |
| Consumers | the resident's every turn (`bundle.live`); the appraiser brief reads the same state files directly, not this block | `builder.py:50`; `brief.py` | | carry: the brief and the self block are two renderings of one store (plan 6.4) |
| Workspace copy differences | the hook composer has no `Body:` (soma) line, omits the ritual suppress-on-fire, and imports `reachy_common.is_quiet` where the brain reimplements it | `scripts/self_block.py:131-358` vs brain `:201-225`, `:47-48`, `:293-298` | `scripts/self_block.py:33-35` | drop the hook copy (plan 6.4 "The contract-mirrored duplicate disappears") |

## 7. Evals

| Item | Value | Source | Port note |
|---|---|---|---|
| Runner | `inner_voice_evals/run_eval.py --scenarios --prompt --out`; loads the local MLX model once, `max_tokens 90`, `temp 0.3`, `enable_thinking=False`; one warm-up call | `run_eval.py:12-57` | re-derive against the gateway (the local MLX path is dropped) |
| Banks | `scenario_bank.json` 26 training scenarios (few-shot source, "expect contamination"); `holdout.json` 16 unseen | `README.md:6-8`; counted 26 and 16 | carry the holdout as the regression set |
| Scenario schema | `{id, title, brief, ideal_salience, ideal_drive, ideal_suggest, ideal_impulse_qualities, generic_trap, emergence_marker}` | `run_eval.py:66-70`; `scenario_bank.json` first item | carry |
| What it records | per scenario: output `{salience, drive, impulse, suggest}`, `raw[:200]`, `latency_ms`, `parse_ok`, `drive_ok` (in enum), `sug_ok` (in enum); summary counts malformed rows and peak RSS | `run_eval.py:59-79` | carry |
| What it does not measure | agreement with `ideal_*` (that is "the judging workflow", not in the repo); `addressed`, `felt_unnamed`, `instantiates`; the v3 override (the runner reads one prompt file, the daemon concatenates two) | `run_eval.py:21,64-65` vs `model:170-179` | re-derive: the rewrite's eval must score against `ideal_*` and load the same prompt the job loads |
| Lock target | 2026-06-05, the merge prompt: held-out drive 13/16, suggest 10/16, both 10/16 | `README.md:5` | carry as the bar to beat; its bank briefs use the pre-2026-06-12 section names (`HISTORY/PATTERN`, `WHO:`), so they no longer match the emitted brief |
| Unit tests | `test_inner_voice_route.py` 14 tests on the pressure core (decay, cap, hard gates, recency damper, addressed discount, quiet as damper, told-silent, resting, deep night, act dial, tier passthrough, act discharge, quiet downgrade, sustained note escalation); `test_inner_voice_bind.py` (18, README:56); `test_bind_e2e.py` (12, README:57) | `test_inner_voice_route.py:9-199` | carry the route tests into `tests/rules/` |
| Brain tests | none for `iv_proposal.py` under `brain/tests/golden/` | `ls brain/tests/golden` | write them in the rewrite (parse tripwire, one slot per row, respool cap, preempt re-offer) |

## Discrepancies with REWRITE-PLAN 6.4 and 6.1

- **D1, "six-step prompt".** `inner_voice_prompt.txt` labels STEP 0 to STEP 6 (seven
  steps), and the system prompt that runs is that file plus `inner_voice_prompt_v3.txt`
  appended at load (`model:170-179`). The plan's "six-step prompt" should say "the
  STEP 0-6 procedure and the v3 priority override", and the rewrite should ship them as one
  file or keep the concatenation rule.
- **D2, "scheduler job at 10 s".** The 10 s interval is a throttle on appraisal while
  someone is present; alone, the loop polls at 10 s and does no model call. Nine other
  things run every spin regardless of presence (section 1.2): utterance mining, intent
  extraction, the rhythm comparator, rest-transition beats, curiosity decay, the need lane,
  five faculty schedulers, the writeback drain, self-effect drain and the idle push. The
  plan's split (brief, appraise, route, effects, deliver) covers the present-branch only;
  each 1.2 row needs a home (a job, a tool, or a brain-side hook).
- **D3, "Tier A model with a read-only tool family, no process".** Today the proposer is a
  Claude CLI process on its own session `reachy-iv` with (a) its full reasoning persisted
  and reseeded so thoughts chain (`engine.py:1352-1354`), (b) an engine-injected response
  frame because the shared system prompt carries the opposite `SAY:` grammar
  (`engine.py:1662-1671`), (c) a grounding block of what the actuator just said and did,
  and (d) the read-only surface enforced by a startup assertion. A registry model keeps
  (a), (b), (c); (d) becomes the `read_only` family flag. The plan should say the proposer
  has its own history.
- **D4, priorities.** `PRIORITY` carries both `inner_voice: 40` (legacy kind, no producer
  since 2026-06-23) and `iv_proposal: 40`. The proposal's 40 never meets voice's 100
  because they are on different sessions; only `iv_proposal_deliver` (15, on the voice
  session) is ever preempted. The plan's "inner-voice proposal 40" is correct in value and
  should note the session split, or the rewrite must decide whether the proposer shares the
  voice session (in which case 40 would let a voice turn preempt an in-flight proposal,
  which today cannot happen).
- **D5, "ambient consumers yield while the robot is speaking" (6.1).** No such rule exists
  in the daemon. The nearest terms are the conversing damper (10 s window, connection lane
  only, `route:376-377`) and the engine dropping a colliding wake as BUSY. This is a new
  rule from task 06's GPU measurement, not an extraction.
- **D6, "self block composed once".** The two mirrors differ: the brain copy has the
  `Body:` soma line and the ritual suppress-on-fire; the hook copy lacks both. Take the
  brain copy (section 6).
- **D7, the JSON contract.** In code only `salience`, `drive`, `suggest` are required;
  `impulse` may be empty and `addressed` defaults to false. The prompt requires all five.
  The "flat fields only" rule exists because `_extract` uses a non-greedy brace match; with
  a structured-output gateway the rewrite can require all five and allow nested optional
  objects, but the prompt text must change with it.
- **D8, the feel effect.** `_decision_for` computes `dvalence`/`darousal` per drive
  (`route:460-474`); `execute()` never reads them and calls `mood.py emotion` with a tag and
  an intensity from salience (`IV:2298-2301`). Plan 6.4 "mood nudges" should be the tag +
  intensity call; the deltas are dead.
- **D9, tiering.** Plan 6.4 puts the appraiser on Tier B priority 1 via the gateway. Today
  the call goes reachyd-first with a 10 s timeout and a direct LM Studio fallback, and every
  faculty call (intent, compose, loom, reverie, replay, preoccupation, person-state) shares
  the transport with its own token budget (3.3). The gateway must carry per-call budgets,
  not one.
- **D10, the note channel.** `inner_voice_notes.jsonl` has no consumer (README:84). The
  plan lists "notes" among the effects; the live consequence of a `note` verdict is the
  optional curiosity bubble (env-gated, code default off) and the thoughts ledger. Carry the
  ledger, drop the notes file.
- **D11, the brief-key.** The dedupe is a normalization list (`IV:385-395`), not a hash of
  the brief; it deliberately ignores `ON MY MIND` and `RHYTHM I'VE LEARNED` and every
  relative age. A scheduler job that hashes the raw brief would re-appraise every tick.
- **D12, the `inner_voice` frame.** Body contract 4.13 attributes it to the proposer; it is
  also emitted for every structured FAST wake (presence, proactive, ritual, delivery) by
  `_route_structured` (`engine.py:1358-1360`). Same frame, two producers, web-only in both.

## Not found

- A producer for `flags.live_call`; it is hard-coded false (`brief:775`). The "live call"
  hard gate has never fired.
- Any check that the robot is speaking (D5).
- A size cap on the brief or on the self block.
- The LaunchAgent plist `local.reachy.inner-voice.plist` and the daemon's environment
  (`INNER_VOICE_API_BASE`, `INNER_VOICE_REACHYD_BASE`, `INNER_VOICE_ENABLED`,
  `INNER_VOICE_CURIOSITY_CREATE`); README:59 says it is "STAGED (not in
  ~/Library/LaunchAgents)". Which backend and which env-gated features run live is
  inferred from comments (`model:196-199`, README:17-20), not read.
- A producer of `kind: "inner_voice"` wakes after commit `a86171b` (2026-06-23); the
  priority entry and `WAKE_TRIGGERS` member are dead.
- A consumer of `inner_voice_notes.jsonl` other than `inner_voice_status.py --notes`.
- The evals' judging workflow (scoring output against `ideal_*`).
- `~/openclaw-inner-voice-spec.md` and `~/openclaw-inner-voice-plan.md` (README:5), the
  original design; not in the repo.
- `InnerVoiceModel.summarize_patterns` (README:49); no such method exists.
- Brain golden tests for `iv_proposal.py`.
- The `iv_skeptic` knob's consumer (deleted 2026-06-11, `IV:1041-1046`).

## Found but unlisted

Things the brief did not ask for that the rewrite will trip over.

- **Dead code in the orchestrator**: `_standing_want` and `_DRIVE_WANTING` (`IV:1642-1685`,
  replaced by `_needs_brief_line`, never called), `_history_text` (`IV:329-375`, the
  deleted patterns pass), `PATTERNS_INTERVAL_S`, `REACH_OUT_COOLDOWN_H`, `PROACTIVITY`
  (`IV:52-53`, `IV:89`, defined only), `ACT_REFRACT_S` used only by the held flush
  (`route:85`).
- **The prompt's section roster is stale** (`prompt.txt:6`): it omits RECALL, RESTING,
  OVERHEARD, CONNECT, DIRECTED-AT-ME, INTENTION, WANTING, EXPECTED, GOAL, ON MY MIND,
  RHYTHM, and the HAPPENING block, all of which `build_brief` emits. The v3 override names
  some of them. Regenerate the roster from the emitter in the rewrite.
- **Directed-bid detection** (`IV:1428-1519`): gesture regex over SEV text, solo-present
  only, pose gaze primary (`pose.json` ≤8 s) with room-text fallback, per-gesture debounce
  `iv_directed_refractory_s` 45 s with a 15 s grace to accumulate pressure, stamp on the
  actual wake not on detection. Perception 6.3 should own the detection; the daemon owns
  the debounce.
- **SEV bind and opportunity union** (`IV:1522-1576`, knob `iv_sev_bind_window_s` 45 s):
  open-vocabulary referent overlap, no verb taxonomy, by Ryan's 2026-06-15 instruction
  quoted at README:132-133.
- **Reach target-quality floor** `iv_reach_target_floor` 0.15 (`IV:438-442`, lowered from
  0.45 on 2026-06-15: "genuine reaches score median ~0.30, 96% < 0.45").
- **Person-state enum derivation** (`IV:1163-1180`) and the vision prompt
  (`model:55-62`), which forbids identifying anyone.
- **`_CLASS_SYNONYMS`** detector-class to open-vocab edges (`route:94-111`, 2026-06-13:
  "binds were 0/26 in a week") and `_term_overlap` whole-word stem tolerance
  (`route:187-207`).
- **Proposer voiced-gate horizons**: `LOOM_VOICED_WAIT_S` 20 s, `LOOM_VOICED_GIVEUP_S`
  2,400 s (`IV:515-518`, "must COVER that TTL + delivery lag"), `VOICED_GIVEUP_S` 300 s and
  `RITUAL_GIVEUP_S` 1,020 s in `proactive-tick.py:306-309`.
- **Mood staleness**: stance is treated as neutral when `mood.json` is older than 22 min
  (`IV:1802`, "the mood cron ticks every 15min").
- **`_vision_knobs()` is re-read from disk on every call**, many times per tick (`IV:399-404`,
  `IV:466-468`); `IV_DEFAULTS` (`IV:410-463`) is the only defaults layer for `iv_*` knobs
  ("an unset knob reads None and a 'default true/0.45' would silently no-op"). The rewrite's
  knob editor (6.5) needs typed defaults.
- **The `wake` chip frame is broadcast to the robot too** (`app.py:486`), not web-only;
  body contract 4.12 already records this.

## Prompts

| File | Lines | Bytes | Words | ~Tokens (chars/4) | Loaded by | Where it lives in the rewrite |
|---|---|---|---|---|---|---|
| `workspace-engines/scripts/inner_voice_prompt.txt` | 115 | 15,167 | 2,405 | ~3,740 | `model:30`, `model:173` (system prompt) | `prompts/inner-voice-appraiser.txt` (section 3.2) |
| `workspace-engines/scripts/inner_voice_prompt_v3.txt` | 13 | 3,454 | 630 | ~850 | `model:175-176` (appended) | folded into the same file, or `prompts/inner-voice-appraiser-override.txt` with the concatenation rule kept (D1) |
| `iv_proposal.IV_PROPOSER_FRAME` | 14 lines in code | ~1,400 | | ~350 | `engine.py:1670-1671` | `prompts/inner-voice-proposer-frame.txt` |
| `iv_proposal.IV_PROPOSAL_DIRECTIVE` and `_DIRECTIVES` (5 shapes) | in code | ~2,300 | | ~575 | `ivp:477`, `engine.py:1655-1660`, `:1679-1683` | `prompts/inner-voice-deliver-*.txt`, one per shape |
| `engine._WAKE_TOOL_DIRECTIVE` | 6 lines | ~560 | | ~140 | `engine.py:1654` | `prompts/wake-tool-directive.txt` |
| `iv_proposal.grounding_block` header, `_note_pointer` text, `take_proposal_for_delivery` block header | in code | | | | `ivp:472-479`, `:407-408`, `:537-538` | `prompts/` with the directives |
| `inner_voice.execute` observation templates (6) and `_wake_grounding` tail | in code | | | | `IV:2322-2359` | `prompts/inner-voice-observations.txt` |
| `model._INTENT_SYS`, `PERSON_STATE_PROMPT`, `compose_curiosity` system, `frame_wake` system, `_LOOM_SYS`, `_REVERIE_SYS`, `_REPLAY_SYS`, `_PREOCC_SYS` | in code | | | | `model:55-62`, `:349-360`, `:384-389`, `:442-459`, `:479-491`, `:506-518`, `:532-540`, `:561-571` | `prompts/` one file each, owned by the job that calls it |
| `proactive-tick.py` wake texts and `reachy_common.say_contract` | in code | | | | `proactive-tick.py:72-137`, `reachy_common.py:119-133` | `prompts/proactive-*.txt`; the `SAY:` contract is dropped with the grammar |
| `INNER_VOICE_README.md` | 156 | 13,353 | | | none (documentation) | dropped (plan 6.4) after this extraction |

Counts: 7 sections, 245 rule rows (1.1: 27; 1.2: 10; 1.3: 6; 2.1: 7; 2.2: 28; 2.3: 9;
3.1: 12; 3.2: 18; 3.3: 12; 4.1: 16; 4.2: 14; 4.3: 6; 5.1: 7; 5.2: 7; 5.3: 10; 5.4: 12;
5.5: 6; 5.6: 8; 6: 22; 7: 8), 12 discrepancies, 11 not found, 11 found but unlisted, 10
prompt sources.
