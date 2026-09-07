# Mind faculties: extracted rules and constants

Source: `C:\Repos\RRRobot` (read-only), `workspace-engines/scripts/` (cited below as `scripts/`),
`brain/reachyd/scheduler/{jobs.yaml,scheduler.py}`, `brain/reachyd/app.py`, and
`docs/personality-architecture.md` (cited as `arch.md`) for reasons. Extracted 2026-09-06.

Conventions:

- Every rule cites an executing line. Comments and docstrings are cited only as the reason.
- Dates come from `git log -S` on the cited text. The RRRobot git history starts 2026-06-09 and the
  engines were imported 2026-06-10, so "2026-06-10" means "present at import; earlier origin unknown
  unless a comment says so". "reason not recorded" means no comment, commit message or arch.md text
  explains the value.
- "Default branch" notes say which path runs when no knob or env var is set. Live knob values sit
  in `state/vision_knobs.json`, which is not in the repo; the rewrite cannot know them from code.
- Model tier today: every nightly script requests `anthropic/claude-sonnet-4-6`, but reachyd
  overrides every Claude text one-shot to the console-selected one-shot tier (section 2). Scripts that
  call `vision_common.qwen_text` use the LAN Qwen path. Nothing carries a priority.

## 1. Scheduler substrate (`jobs.yaml`, `scheduler.py`)

State it owns: `scheduler.db` (table `job_runs`: name, state, exit_code, started_at, ended_at,
detail) under reachyd's data dir (`scheduler.py:79-87,190-191`). One APScheduler `AsyncIOScheduler`
pinned to `America/Vancouver` (`jobs.yaml:16`, `scheduler.py:333`).

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Per-job hard timeout | 1800 s, then SIGTERM the process group, 5 s grace, SIGKILL, 10 s wait; exit 124 recorded | `scheduler.py:34,255-258,262-281` | "nightly engines can be slow; hard cap so a hung run frees the slot" (2026-06-09); SIGTERM first "lets an engine flush partial state" | Keep both numbers; the process-pool worker gets the same 1800 s and the same two-stage kill |
| `after:` guard | a job runs only if every dep has a `success` row whose `ended_at` is within 26 h; else a `skipped` row is written and the job does not run | `scheduler.py:35,148-154,215-218` | "the fetch→summarize and opinions/rituals/digest→becoming ordering, even if a dep ran late or the daemon restarted" (2026-06-09) | A skipped becoming is silent apart from the ledger row; see Discrepancies D1 |
| Misfire policy | `coalesce`: APScheduler `misfire_grace_time=3600`, plus one boot catch-up; `skip`: grace 60 s, no catch-up. `max_instances=1` per job | `scheduler.py:337-342`, `jobs.yaml:12-13` | "high-frequency jobs, no thundering herd" (2026-06-09) | Same two policies |
| Boot catch-up | on start, mark orphaned `running` rows as `error`; for each coalesce cron job whose last scheduled fire has no later success, run it once; but NOT if the last start is after the last success (killed mid-run) | `scheduler.py:125-131,173-182,314-329` | "killed-mid-run guard (ops-6): fan-out is non-atomic, do not wholesale re-run" (2026-06-09) | Keep the killed-mid-run guard; becoming has its own resume (section 4) |
| Job environment | `MODEL_BACKEND=reachyd`, `REACHYD_URL=http://127.0.0.1:<port>`, `REACHYD_TOKEN`; OAuth token in, API key out | `scheduler.py:199-206` | model calls must route through reachyd (M4) | Replace with in-process calls |
| Auth retry | a `model: true` job whose output contains "not logged in", "authentication" or "oauth" is re-run once after a `claude -p ok` refresh | `scheduler.py:237-240,283-290,360-362` | "re-run ONCE only on a Claude-CLI auth signature, and only for model jobs (no dup spend, L8)" | Drop with the CLI backend |
| Argv, no shell | `shlex.split` of the template, `{py}`/`{ws}` substituted per token; `start_new_session=True`; cwd = workspace | `scheduler.py:208-211,249-251` | "a workspace path with spaces survives (L9)"; own process group for the tree kill | n/a |
| Ledger detail | last 1000 chars of combined stdout+stderr | `scheduler.py:102,242` | reason not recorded | Keep a tail per run |

### 1.1 Every scheduled job

Times are local (`America/Vancouver`). "Requests" is the model id the script sends; the effective
tier is whatever the console one-shot setting is (section 2). Ordering column: `after:` deps and
in-script guards.

| Job | Schedule | Command | Misfire | Model flag | Ordering / dependencies | Source |
|---|---|---|---|---|---|---|
| briefing-fetch | 0 6,9,12,15,18,21 | `update-cache.py` | skip | no | none; exit 1 only if weather failed (`update-cache.py:538`) | `jobs.yaml:20-24` |
| briefing-summarize | 1 6,9,12,15,18,21 | `briefing-summarize.py` | coalesce | yes | after briefing-fetch | `jobs.yaml:26-31` |
| mood-tick | */15 | `mood.py tick` | skip | no | none | `jobs.yaml:34-38` |
| soma-tick | */10 | `soma.py tick` | skip | no | none | `jobs.yaml:40-44` |
| music-scrobble | */10 6-23 | `music-scrobble.py` | skip | no | none | `jobs.yaml:46-50` |
| taste-verdicts | */15 6-23 | `taste_verdicts.py run` | skip | yes | none | `jobs.yaml:52-56` |
| presence-log | */10 (24 h) | `presence-log.py` | skip | no | none; widened from 6-23 on 2026-06-12 ("overnight presence unsampled read as a mysterious gap; the rhythm layer wants full-day truth") | `jobs.yaml:58-64` |
| ambient-log | every minute | `ambient-log.py` | skip | no | none | `jobs.yaml:66-70` |
| proactive-tick | */5 8-22 | `proactive-tick.py` | skip | no | rituals claim before cadence (section 5) | `jobs.yaml:72-76` |
| opinions | 01:45 | `opinions.py run` | coalesce | yes (flag) but no model call in code (`opinions.py:295-331`) | dep of becoming | `jobs.yaml:79-83` |
| daily-digest | 23:30 | `daily-digest.py` | coalesce | yes (flag) but no model call in code (`daily-digest.py:1-5`) | dep of becoming | `jobs.yaml:88-92` |
| things | 03:05 | `things.py run` | skip | yes | none; overlaps becoming if slow | `jobs.yaml:94-98` |
| becoming | 03:15 | `becoming.py run --yesterday` | coalesce | yes | after opinions AND daily-digest | `jobs.yaml:100-105` |
| correspond | 03:40 | `correspond.py run` | coalesce | yes | after becoming; knob `correspond_enabled` in script | `jobs.yaml:107-112` |
| presence-restart | 03:45 | `launchctl kickstart -k gui/501/local.presence-daemon` | skip | no | "30 min after becoming, clear of the 1:45-3:40 nightly engine window" | `jobs.yaml:114-118` |
| mood-rebalance | 08:30, 13:30, 18:30, 22:30 | `mood.py rebalance` | coalesce | yes | none | `jobs.yaml:120-124` |
| reflect | Sun 23:50 | `reflect.py run` | coalesce | yes | none (eras-weekly runs 10 min before by schedule only) | `jobs.yaml:126-130` |
| eras-weekly | Sun 23:40 | `eras.py weekly` | coalesce | yes | knob `eras_enabled` in script; no-op with no open era | `jobs.yaml:132-136` |
| scene-gist | every 20 s | `.venv-iv/bin/python scene_gist.py` | skip | no | self-gated; always exits 0 | `jobs.yaml:149-153` |
| activity-novelty | every 20 s | `.venv-iv/bin/python activity_novelty.py` | skip | no | consumes scene-gist; always exits 0 | `jobs.yaml:159-163` |
| predict | */5 (24 h) | `predict.py` | skip | no (LAN Qwen) | self-gated to occupied room | `jobs.yaml:169-173` |
| rhythm-fold | 04:45 | `rhythm.py run` | coalesce | no | none | `jobs.yaml:179-183` |
| qmd-update | 04:30 | `qmd update` | skip | no | none | `jobs.yaml:185-189` |
| qmd-embed | 04:35 | `qmd embed` | skip | no | none (by schedule after qmd-update) | `jobs.yaml:191-195` |
| session-reset | 04:00 | internal handler `session_reset` | skip | no | none | `jobs.yaml:197-202` |
| log-trim | Sun 04:45 | `log_trim.py` | coalesce | no | none; "the 6.2 GB stderr lesson, 2026-06-10" | `jobs.yaml:204-208` |

Not in `jobs.yaml`: the inner-voice daemon (`inner_voice.py`, a long-running process supervised
separately, `jobs.yaml:9-10`) hosts the five reflective faculties (section 10). Old crontab and
launchd definitions for these engines no longer exist in the repo; `jobs.yaml:3` says it replaced
"the reachy crontab (9 lines) + the reachy launchd agents (5)". The only plists left are
`brain/deploy/local.reachyd.plist`, `brain/deploy/local.reachy.sev-detector.plist`,
`service/face-recognition.plist`, `service/presence-daemon.plist`; none schedules a mind job.

### 1.2 The nightly window as it actually runs

Ordered by clock. Dependencies are the `after:` guards plus in-script sequencing.

| Time | Job | Depends on | Model | Notes |
|---|---|---|---|---|
| 22:30 | mood-rebalance (4th of day) | none | Claude one-shot | last intra-day mood call |
| 23:30 | daily-digest | none | none | writes the grounded block into `memory/<today>.md` |
| Sun 23:40 | eras-weekly | none (knob) | Claude one-shot | may close an era |
| Sun 23:50 | reflect | none | Claude one-shot | rewrites SOUL.md authored block |
| 01:45 | opinions | none | none | dedup, staleness, render, promote to taste |
| 03:05 | things | none | Claude one-shot | object facts; skip on miss |
| 03:15 | becoming | opinions + daily-digest success within 26 h | Claude one-shot, 1 comprehend + up to 8 integration calls + child calls | see section 4 for the internal order |
| 03:40 | correspond | becoming success within 26 h | Claude one-shot (1 call) | knob-gated |
| 03:45 | presence-restart | none | none | restarts the presence daemon |
| 04:00 | session-reset | none | none | store reset + resident respawn |
| 04:30 | qmd-update | none | none | |
| 04:35 | qmd-embed | none | none | |
| 04:45 | rhythm-fold | none | none | EWMA of yesterday's cells |
| Sun 04:45 | log-trim | none | none | |

Concurrency today: there is no cross-job serialization. `max_instances=1` is per job. `predict`
(*/5), `soma-tick`, `presence-log`, `ambient-log`, `scene-gist` and `activity-novelty` keep running
through the window, and `things` at 03:05 can still be in its model call when becoming starts at
03:15. Becoming itself fans out to child scripts by `subprocess.run` with a 900 s cap each
(`becoming.py:307-322`), so its worst case is far above the scheduler's 1800 s and the tree kill is
what ends it.

## 2. Model call routing (what "tier" means today)

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Single chokepoint | `call_model_json` POSTs `{model, prompt, component, attempts (1..5), timeout_s}` to `/v1/complete_json`, retries `attempts` times client-side, socket timeout `timeout+15` | `reachy_common.py:274-304,348-353` | "the OpenClaw fallback was removed at M7, 2026-06-10; reachyd is the only backend" | Becomes a direct in-process call with `tier` and `priority` |
| One-shot tier override | for a Claude provider text one-shot with no images, reachyd replaces the requested model with `router.oneshot_model` | `app.py:243-244` | "UI model toggle: force the configured tier for claude TEXT one-shots" | This is why every script's `MODEL = sonnet-4-6` is not the model that runs |
| Default one-shot tier | `sonnet` when `state/model_prefs.json` is absent or invalid; ids: haiku `claude-haiku-4-5`, sonnet `claude-sonnet-4-6`, opus `claude-opus-4-8` | `app.py:89-92,110,168` | opus id "4-6 → 4-8 (current flagship; 2026-06-23)"; `becoming.py:46-51` says the tier was set to Opus at the time of writing | The plan's Tier A for becoming and weekly jobs maps to this setting |
| LAN Qwen path | `vision_common.qwen_text(prompt, component, max_tokens, timeout_s, attempts)`; used by predict, canon, activity novelty and the IV faculties | `predict.py:912-914`, `canon.py:86-87` | "Free-Qwen doctrine: ~200 tokens / 5 min ≈ nothing at 150 tok/s" (`predict.py:13`) | The plan's Tier B |
| Model health | each component records success/failure to `state/model_health.json`; alert on the Nth consecutive failure | `reachy_common.py:221-227` | "silence is exactly what hid the system-cron keychain bug" (`briefing-summarize.py:20-21`) | Keep per-component health keys |
| Priority | none exists | — | — | Not found; see section 26 |

## 3. Shared constants used by several faculties (`reachy_common.py`)

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| `REFLECTIVE_SOURCES` | `{loom, reverie, replay, preoccupation, belief, contradiction, reflection}` | `reachy_common.py:32-33` | "reflection = an IV NOTE minted on a reflective-carrier wake (act-shapes NOTE-source guard, 2026-07-02), without it those NOTEs entered moments as inner_voice and passed the concept-taste firewall" | `lived` must never be added (`lived.py:20-22`) |
| Quiet hours | `[quiet_start, quiet_end)` from vision_knobs, default 23 to 8, wrapping; `qs==qe` never quiet | `reachy_common.py:43-59` | "replaces every local copy of the old h>=qs or h<qe form" | One `quiet_hours` |
| `WAKE_TIMEOUT` | 180 s | `reachy_common.py:112` | end-to-end budget of a woken turn | |
| `SOCIAL_BEAT_SPACING_S` | 1800 s | `reachy_common.py:113` | "after a ritual social beat, hold cadence-raises/share-hints ~30 min" | |
| `RECONCILE_AFTER` | 2 × WAKE_TIMEOUT = 360 s | `reachy_common.py:114` | "a pending ritual fire older than this = crashed mid-wake → REVERT" | |
| `decay_toward` | `target + (cur-target) * 0.5^(dt/halflife)`, same unit for halflife and dt | `reachy_common.py:357-362` | "the one decay primitive" | The plan's single `decay` |
| `person_arrival_events(days)` | `{name: [epoch,...]}`, a name present in presence_log snapshot N but not N-1 | `reachy_common.py:439-442` | "the ONE per-person presence model: B3 derives greeting windows, C1/C2 derive cadence" | |
| `cadence_days(events)` | median inter-visit gap in days; None below 2 visits | `reachy_common.py:459-465` | reason not recorded | |

## 4. Becoming (`becoming.py`)

State it owns: `state/becoming.json` = `{date, generated_at, digest, integrated: {faculty: iso}}`
(`becoming.py:291-294,976`), lock `state/becoming.lock` (`becoming.py:44`).
Runs: job `becoming` 03:15 coalesce, `run --yesterday`, after opinions and daily-digest
(`jobs.yaml:100-105`). Model: `call_model_json("anthropic/claude-sonnet-4-6", timeout=90)` for
comprehend and each integration prompt (`becoming.py:51-52,277`), overridden to the one-shot tier.

**Discrepancy, measured on gx10-1 2026-09-07 (task 18 Part F.7, finding F3).** The 90 s carried
verbatim as `mind/becoming.py:MODEL_TIMEOUT_S` is smaller than this box's own corpus costs: the
night of 2026-09-06 spent **~34 s of prefill** and was still decoding at **~10 tokens/s** when the
deadline passed, so 90 s buys about 560 of the digest's 1,600 allowed tokens and the night wrote no
digest (`docs/results/18-mind-slice-2.md` F.3). The number is a call deadline on a hosted Sonnet
with a small corpus, not a rule about this hardware. The port now **sizes the comprehension's
deadline from its own input** -- floor 90 s + 0.6 ms per input token + 0.13 s per output token,
clamped 120 s below the faculty's 900 s wall cap -- and streams the call so the past-prefill
exemption can apply (`comprehend_deadline_s`, ruling of 2026-09-07). The 90 s stands unchanged for
the eight **integration** prompts, and remains the floor the comprehension is sized from.

### 4.1 Target day

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Anchor | `REF_EPOCH` = local noon of the target date; `--yesterday` sets it to `now - 86400`; `--date` to a given day; default now | `becoming.py:62-77,1096-1099` | "a 3am-the-next-morning run summarizes the day that just ENDED, not the empty new one ... Noon-anchored so the whole-day arithmetic can't slip across midnight/DST" (2026-06-10) | The scheduler should pass the target date explicitly; see D2 |
| Every corpus filter uses the anchor | daily log names, mood nudges, seen-today, person events | `becoming.py:84,108-113,124-131,183` | "the off-by-one that recorded an empty new day" | |
| Children do not get the anchor | `people.py run --from-digest`, `rituals.py review`, `integrate_intents`, `lived.py mine`, `intentions.py mint-from-lived` all use wall-clock now | `becoming.py:737,767,936,948,957`; `people.py:531,547` | not recorded | See D3 |

### 4.2 Corpus (`_gather_corpus`, `becoming.py:80-232`)

Sections in order, each fail-soft:

| # | Section | Source lines | Rule |
|---|---|---|---|
| 1 | Today's daily log, whole (cap 200,000 chars); yesterday's log as context only (cap 8,000) | `becoming.py:83-102` | cap raised from 3,500 on 2026-06-14: "the old cap silently dropped ~half a busy day (2026-06-13 ran 6.2k)". `<!-- digest:start/end -->` fences stripped in memory so the model does not skip the grounded block as markup |
| 2 | Mood events today: last 8 `recent_nudges` dated today with a reason; current `mood_line` | `becoming.py:106-116` | "only TODAY's nudges, the last-N window otherwise drags yesterday's events into today" |
| 3a | Who was actually around today: names in `identity_last_seen.json` dated today ∪ `presence_log.jsonl` `present` lists dated today; else an explicit "no one detected" line | `becoming.py:124-143` | "identity_last_seen is the reliable signal (the cron presence-log alone is sparse)" |
| 3b | Roster, background only: 6 most recently seen with last-seen date | `becoming.py:148-151` | "NOT today's attendance" |
| 4 | Music played: last 12 `music_log.jsonl` rows, `title — artist` | `becoming.py:156-168` | |
| 4b | Deterministic perception actions today from the last 800 `person_events.jsonl` rows: counts per action, up to 8 noticed targets | `becoming.py:176-195` | "real grounded events, never invented. Feeds episodic beats" |
| 5 | Episodic `lately` + up to 6 open/developing thread titles, background only | `becoming.py:200-206` | |
| 6 | Active/paused goals list | `becoming.py:213-216` | "to RECOGNISE goal-connected events" |
| 7 | Standing needs: `drives.chronic(7)` levels ≥ 0.45, labelled Connection/Stimulation/Growth | `becoming.py:223-229` | "a chronically-unmet need is a real felt state worth a relational note" |

If the corpus is empty the run prints "thin day" and exits 0 with no digest (`becoming.py:1052-1055`).

### 4.3 Digest schema (`DIGEST_SCHEMA`, `becoming.py:236-245`, present at import 2026-06-10)

The model returns bare JSON with exactly these keys. Consumers listed from the integrators.

| Field | Type | Prompted meaning | Consumed by |
|---|---|---|---|
| `day_summary` | string, 1-2 plain sentences | what happened today | mood, curiosity, goals, interests, intents, people (`Day:` line), episodic `summary` |
| `events` | list of strings | "a real thing that happened" | curiosity, goals, interests, intents, people (`Events:`), episodic `beats` (first 12) |
| `people` | list of `{name, note}` | who and what was noticed or shared | people (per-person `note`), episodic `who` (grounded against presence), rituals (printed only) |
| `emotional_texture` | short phrase | the day's overall feel | mood, episodic `texture` |
| `themes` | list of strings | what was engaged with | mood (first 200 chars), goals, interests |
| `reactions` | list of strings | like/dislike/verdict with target named | curiosity, interests, episodic `learned` (first 5), episodic salience (count) |
| `questions` | list of strings | something unexplained | curiosity |
| `intentions` | list of strings | bearing on what is being worked toward | goals |

Prompt rules that shape the fields (`becoming.py:250-275`): use only today's record; yesterday, the
roster and the story are context; never infer a visitor; prefer empty lists on a quiet day; always
surface identity/self resolutions and news about a person or work named in goals or threads as their
own `events` item.

### 4.4 Run order and guards

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| `RUN_ORDER` | lived, mood, interests, goals, curiosity, relationships, rituals, intents, episodic, concepts, self_intentions | `becoming.py:1013` | "lived FIRST (capture Ryan's stated plans before the reflective passes); interests before goals (goals reads A2); rituals after relationships (reads C1); episodic LAST so concepts can cluster today's freshly-admitted moments; self_intentions LAST (mints from today's fresh lived plans)" (order as of 2026-06-30) | Keep the order as a dependency list |
| `LIVE_SYSTEMS` | all eleven | `becoming.py:1016` | GO-LIVE 2026-06-03; rituals promoted 2026-06-21 ("Ryan: turn that on"); lived and self_intentions added 2026-06-30. "Gate retained so a faculty can be dropped back to shadow-print" | Keep a per-faculty live/shadow flag |
| Shadow rule | a faculty not in `LIVE_SYSTEMS`, or any faculty under `--dry-run`, gets `dry=True`: prints its plan, applies nothing, is not stamped | `becoming.py:985-994` | | |
| Resilience | an integrator that raises is logged and skipped; the others run | `becoming.py:988-992` | "an erroring faculty never takes the others down" | Same in the process pool |
| Stamp | a LIVE integrator returning 0 writes `integrated[name] = iso()` into becoming.json under the lock | `becoming.py:968-979,993-994` | "2026-06-11 a daemon restart at 03:16 killed the pass right after mood, and the date-only guard then skipped the day forever; five faculties never consumed the digest" | |
| Re-run guard (resume-only-missing) | if becoming.json `date == target date`: if all wanted LIVE faculties are stamped, skip (exit 0); else if the saved digest is a non-empty dict, re-run only the missing faculties from the saved digest without re-comprehending; else exit 1. `--force` bypasses. Dry runs never consult it | `becoming.py:1033-1051` | "integrations are NOT idempotent (interest deltas re-apply, mood re-nudges) ... a schedule change (the Toronto→Pacific TZ fix) or a manual backfill otherwise double-integrates" (2026-06-11) | Resume only triggers on a same-target-date run; a next-night run targets a new date and never finishes yesterday's missing faculties. See D4 |
| Comprehension failure | no digest written, exit 1, nothing integrated | `becoming.py:1056-1060` | | |
| Digest write | `{date, generated_at, digest}` written before integration; the in-memory digest is passed to integrators | `becoming.py:1061-1068` | "no round-trip through state/becoming.json" | |
| Child invocation | `subprocess.run(cmd, timeout=900)`; stdout flushed first; non-zero or timeout logged to stderr; returns rc (124 on timeout) | `becoming.py:307-322` | "launchd won't start a second copy while one is still running, so an infinite hang would block EVERY future nightly run" | Replace with in-process calls with the same per-faculty timeout |

### 4.5 Integrators

| Faculty | What it does | Model call | Applied via | Source |
|---|---|---|---|---|
| lived | `lived.py mine` (section 15), `--dry` in shadow | inside lived.py | child | `becoming.py:941-949` |
| mood | one call: `{day_offset_v: -0.2..0.12, day_offset_a: -0.22..0.12, why <=12 words}` from texture, summary, themes; skipped if neither texture nor summary | yes | `mood.py set-day-offset --valence --arousal --reason`; mood clamps to `DAY_OFFSET_V_RANGE=(-0.20,0.12)`, `DAY_OFFSET_A_RANGE=(-0.22,0.12)`, half-life 1080 min | `becoming.py:325-366`; `mood.py:42-44,1084-1103` |
| interests | one call: `{adjust:[{topic, delta -0.3..0.3, blurb}], new:[{topic, kind, charge -1..1, keywords, blurb, evidence}]}`; inputs: themes, reactions, events, summary, room objects (12, clipped 40 chars), Reachy's own opinions (10 by |stance|), mood associations (EMA age-decayed at 30-day half-life, kept if |ema|≥0.12 and n≥2, top 12), current interests; skipped if no themes/reactions/events | yes | `interests-update.py apply` on stdin (section 13) | `becoming.py:590-720` |
| goals | one call: `{update:[{id, progress_delta, progress_note, next_step, status active|done}], new:[<=1 {title, horizon, motivation, next_step}], focus}`; unknown ids dropped and printed; skipped if no goals, intentions or events | yes | `goals.py decay` first, then `progress`/`set --origin pass`/`focus` per item | `becoming.py:503-587` |
| curiosity | one call: `{add:[1-3 {question, about, resolve_via, salience}], adjust:[{id, salience_delta -0.3..0.3}], resolve:[{id, answer}]}`; adjusts on resolved ids dropped; ids not in the live queue dropped and printed; skipped if no questions, events, or existing curiosities | yes | order: `resolve` each, `progress --salience-delta` each, `add --origin pass` each, then `decay` LAST | `becoming.py:389-476` (decay-last reason: "running it before the adds let the queue drift over cap") |
| relationships | `people.py run --from-digest` (section 7); shadow is print-only because people.py's own dry-run still mutates its pre-pass | inside people.py | child | `becoming.py:724-738` |
| rituals | `rituals.py review` (`--dry` in shadow) (section 5) | inside rituals.py | child | `becoming.py:928-937` |
| intents | durable intents ledger `iv_intents_durable.json`: open items older than 14 days → `expired` deterministically; if none open, keep the last 10 non-open and return; else one call `{done:[ids], due:[ids]}` from summary+events; done → `resolved`+`resolved_on`, due → `due: true`; write last 10 history + last 20 open | yes, only when something is open | direct file write (no lock; "the IV daemon appends without a lock; at 03:15 a race is vanishingly unlikely") | `becoming.py:742-805` |
| episodic | `episodic.py integrate --from-digest` (section 6) | inside episodic.py | child | `becoming.py:809-818` |
| concepts | firewall: only moments whose `source ∉ REFLECTIVE_SOURCES`; every night (live only): `taste.decay_and_prune_concepts(today)` then `moments.reconcile_refs(live concept keys)`; if fewer than 3 unclustered → return; else one call over the last 60 unclustered `{strengthen:[{id, moment_ids}], new:[{label, class situation|theme|standing, gloss, cues, moment_ids}]}`; a moment counts once per run (strengthen before new); a new concept needs receipts on ≥3 distinct days; cues = model cues ∪ member moments' deterministic cues | yes | `taste.note_concept`, `moments.mark_clustered` | `becoming.py:838-924`; taste: `K_CONCEPT=0.15` (conf = min(1, 0.15 × distinct nights), `TAU_POS=0.35` so 3 nights is the first to clear), `CONCEPT_HL_D=21`, `CONCEPT_PRUNE_FLOOR=0.05`, `CONCEPT_PRUNE_DAYS=60` (`taste.py:41,61-66`) |
| self_intentions | `intentions.py mint-from-lived` (section 8) | inside intentions.py | child | `becoming.py:953-958` |

## 5. Rituals (`rituals.py`)

State: `state/rituals.json` v2 `{version, rituals[], seen{person: {last_present_at, last_present_day,
last_welcomed_at}}, log[]}` (`rituals.py:319,328`), lock `rituals.lock`; `RITUALS.md` render
(`rituals.py:831-843`). v1 is migrated in place with a `.v1.bak` (`rituals.py:329-334`).
Runs: firing on every `proactive-tick` (*/5 8-22) before the cadence gate, skipped in quiet hours and
on `--force` (`proactive-tick.py:427-429`); honor after the wake (`proactive-tick.py:506`, and the
deferred voiced drain `proactive-tick.py:382-384`); recognition nightly inside becoming
(`rituals.py review`). Model: `call_model_json(sonnet-4-6, timeout=60)` for the author gate and the
relational content judge only (`rituals.py:67-68,913,943`).

Ritual record fields (`rituals.py:231-244`): id, title, prompt, trigger `{kind, person,
window_start/window_end | min_absence_hours}`, status, relationship, origin (seed | resident |
nightly | s1-reinforced), created_by, warmth 0.6, priority 40, cooldown (`daily` for
first_presence_in_window, `per_return` otherwise), occasions[], honor_days[], last_occasion_at,
last_honor_at, last_demoted_at, skip_recent, pending, first_seen, last_fired, last_honored,
confirmed_at, relational_confirmed_at, created.

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Seeds | `morning-greeting` (ryan, 07:30-10:30, priority 40) and `welcome-back` (any person, min absence 48 h, priority 60), both born `confirmed` | `rituals.py:256-280` | present at import | Seeds become config |
| Confirm | candidate → confirmed when occasions strictly after `last_demoted_at` number ≥3 on a span ≥3 calendar days | `rituals.py:56-57,419-424` | "anti-burst" (2026-06-21 rebuild) | |
| Candidate retire | never recurred and older than max(21 d, 1.5 × person cadence) → retired; recurred then quiet longer than retire window → retired | `rituals.py:61,223-227,426-431` | "a known-monthly person's welcome-back isn't retired before their first visit" | |
| Fade (occasion quiet) | confirmed with last occasion older than max(21 d, 1.5 × cadence) → faded, `last_demoted_at = today` | `rituals.py:60,71,211-214,433-435` | "a rare (monthly) visitor's beat shouldn't fade on the base 21 days" | |
| Fade (honor starvation) | confirmed, zero honors since confirm/demote, `skip_recent ≥ 7` → faded | `rituals.py:59,436-437` | "no immortal beat" (2026-06-21) | |
| Revive | faded → confirmed on a fresh spread; `confirmed_at` restamped, `skip_recent = 0` | `rituals.py:438-442` | "else a starved beat re-fades instantly" | |
| Retire faded | faded quiet longer than max(45 d, 3 × cadence) → retired | `rituals.py:62,217-220,443-446` | | |
| Evidence caps | distinct-day sets capped at the last 90; log last 40; faded/retired tail pruned to 20 (never a live one); active cap 12 (candidate+confirmed) | `rituals.py:63-64,72-73,158-164,652-657,687-688` | "≥ longest fade/retire window" | |
| Occasion accrual | unconditional, every tick, for candidate/confirmed/faded whose occasion is live: first known presence of the day (first_presence_in_window) or a pre-refresh gap ≥ max(min_absence_hours, 0.7 × cadence) (return_after_absence) | `rituals.py:69-70,204-208,365-396` | "decoupled from the FIRE predicate, so a confirmed beat keeps accruing and never fades while live" | |
| Fire selection | only `confirmed`; first_presence: person present, in window, not fired on this calendar day; return: gap ≥ threshold; sort by priority desc, warmth desc, oldest last_honored | `rituals.py:450-485` | "Candidates never fire" | The "deterministic privileged firing" |
| Social beat spacing | no claim if any ritual fired within 1800 s | `rituals.py:488-494` | | |
| Spool guard | no claim while an `iv_proposals/*.json` with `shape == "ritual-beat"` exists; reconcile also skips | `rituals.py:511-529,542-546,569-573` | "act-shapes §4.4: a second claim would double-greet; the spool TTL is 15 min" (2026-07-03) | |
| Claim transaction | under one lock: heartbeat → reconcile → accrue → lifecycle → select; stamp `pending {at, fire_id, person, kind, prev_last_fired, prev_last_present_at, prev_last_welcomed_at}`, `last_fired = now`, `seen[p].last_welcomed_at = now`, log `claimed` | `rituals.py:558-592` | "a recoverable transaction" | |
| Honor | `res.fired or res.proposed` → append honor day, `skip_recent=0`, log `honored` with `said` = first 240 chars of `iv_spoken` only when `fired`, emote affectionate 0.3; `was_silent` → `skip_recent += 1`, log `silent`; anything else → REVERT (restore `last_fired`, and the presence heartbeat only if the person is still present) and log `reverted`; no-op on fire_id mismatch | `rituals.py:595-632,497-508` | proposed counts as honored since 2026-06-28; `said` voiced-only since 2026-06-30 ("the durable-mint content-judge must not learn from a draft") | The plan should decide whether an unspoken proposal is an honor |
| Reconcile | a `pending` older than 360 s → REVERT and log `reconciled`, unless the spool holds a ritual beat | `rituals.py:532-548` | "proactive-tick crashed mid/post-wake, outcome unknown" | |
| Stay-quiet clause | every prompt ends with `say_contract(_RITUAL_STAY_IF)`, stay only if "genuinely unavailable: mid-conversation with someone else, on a call, or not actually present" | `rituals.py:252-253,265,275,677-678,981-983` | "the morning greeting drew 0 honors in 19 days, claimed daily, always STAY_SILENT; fixed 2026-06-25" | |
| Propose (resident) | dedup by (kind, person, slug of prompt); active cap 12; new rows are `candidate` | `rituals.py:669-700` | | |
| Reinforce | appends today's occasion to an existing live ritual only; never mints | `rituals.py:703-719` | "a mint is structurally impossible" | |
| Nightly author | from `person_arrival_events(30)`: people with ≥4 distinct arrival days whose minute-of-day 10-90 percentile spread ≤150 min and no existing first_presence beat; window = median − max(60, spread) − 15 to median + max(60, spread) + 30; model gate `{author:[names]}` (skipped in dry); id `arrival-<name>`, origin `nightly`, candidate | `rituals.py:846-918,976-986` | "arrival here is really first-DETECTION (the camera is off pre-6am), so a tight window would skew late" | |
| Relational mint | eligible when ≥5 distinct honor days spanning ≥7 days, not yet minted, has a relationship, and has honored log rows with `said`; model judges the last 8 said lines `{confirm:[indexes]}`; confirmed → `relational_confirmed_at`, a `(ritual)` line jotted into today's daily log | `rituals.py:58,65,402-408,921-948,987-992` | "guards against fired≠beat (it greeted the new mug, not the person)" | |
| Nightly retire | faded rows quiet longer than the retire window → retired; then `render` | `rituals.py:961-962,993-999` | | |
| Confirm is daytime only | `review` never confirms | `rituals.py:954-955` | "confirm needs proactive-tick-accrued occasions during the day" | |

## 6. Episodic memory (`episodic.py`)

State: `state/episodic.json` `{version 1, episodes[] (L1), threads{} (L2), marks[], lately, lately_line
(L0), last_thread_merge, last_heat_date}` (`episodic.py:72-89`); `state/episodic_archive.json`
`{chapters[], vivid_days[]}` (L3) (`episodic.py:353-365`); `STORY.md` (`episodic.py:478-508`); lock
`episodic.lock`. Runs: nightly from becoming (`integrate --from-digest`); `mark` any time; model
`sonnet-4-6`, timeout 90 (`episodic.py:45-46`).

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Episode source | reads `becoming.json`; returns 0 without writing if the digest has no `day_summary` | `episodic.py:541-549` | | |
| Who grounding | names from `digest.people` kept only if detected on the digest's date (identity_last_seen ∪ presence_log); if no presence data at all, trust the digest; beats naming a dropped person are removed | `episodic.py:117-142,148-164` | "drops a roster/story bleed before it becomes permanent autobiographical memory + a fabricated first_met" | |
| Beats | first 12 `events` (was 8, raised 2026-06-14 "a rich day's digest now runs ~10 events") plus today's marks as `✦` beats | `episodic.py:161-166` | | |
| Firsts | who not seen in any earlier episode | `episodic.py:156-159` | | |
| Salience | 0.3 + 0.06·min(5, events) + 0.08·min(3, reactions) + 0.4·min(1, mood peak) + 0.2 if a first; peak = max over recent nudges of |dv|+|da| and over emotion episodes' intensity; clamp 0..1 | `episodic.py:93-114` | "what MOVED it is the headline driver" | |
| Marks | `mark` appends `{at, text[:200], significance normal|high}`, ring 50; a high mark sets salience ≥ 0.85, any mark ≥ 0.6; today's marks consumed after integrate | `episodic.py:52-53,168-171,585,605-618` | | Becomes the `mark_moment` brain tool |
| Curate call | `{threads:[{id, title, status, summary, kind storyline|setting (new only)}], today_threads[], revise:[{date, salience}], lately, lately_line <=22 words}` given today + up to 12 recent episodes + live threads | `episodic.py:47,190-226` | | |
| Apply curation | thread `kind` set once at creation (fallback storyline), never overwritten; only threads in `today_threads` or brand-new refresh `last_touched` and gain +0.1 salience; `revise` only raises | `episodic.py:229-272` | "a stale storyline perpetuates itself every run ... That loop is what kept a days-gone visitor reading as current" | |
| Thread dormancy | open/developing threads untouched >21 days → dormant (pinned exempt) | `episodic.py:50,275-280` | | |
| Thread merge | monthly (28 d stamp regardless of outcome), only if ≥4 non-closed threads; one call `{merge:[{into, from[], summary}]}`; ≤4 merges per run; fold salience/heat by max, earliest started, latest touched; a live source revives a dormant target; episode refs rewritten | `episodic.py:284-349` | "slug-keyed threads never merge; the autobiography fragments" (review #17) | |
| Heat step | `eras.heat_step(threads, advanced)` once per date (`last_heat_date` guard), unconditionally, even when curation failed | `episodic.py:571-583` | "heat must decay every night; a same-day re-integrate must not double-decay" (2026-07-03) | |
| L3 consolidation | episodes older than 21 days → the oldest such ISO week becomes one chapter via one call `{title, summary}`; days with salience ≥0.7 or pinned also kept verbatim in `vivid_days` (cap 300); idempotent per week; consolidated raw daily logs moved to `memory/archived/` | `episodic.py:49,54,393-445` | | |
| Month rollup | week chapters whose span ended >75 days ago, ≥2 of them, oldest month folds into one month chapter (one call) | `episodic.py:55,448-474` | | |
| STORY.md | lately, open/developing threads by salience, last 14 days (⭐ at ≥0.7 or pinned), last 8 chapters | `episodic.py:48,478-508` | | |
| Moment admission | after the lock: each first-met person → `moments.admit("met X for the first time", felt=mood.day_dv(date), cues [first_met, unknown_face], source salient)`; each mark → a salient moment; then `moments.prune()`, `replay.prune()`, `preoccupation.prune()`, `beliefs.prune()` | `episodic.py:512-538` | "S1 second-loop store retention (2026-06-30)" | These prunes are the nightly retention for the reflective stores |
| Eras tick | `eras.tick(threads, date)` outside the lock, only if knob `eras_enabled` | `episodic.py:591-598` | | |
| Recall | deterministic keyword or date-prefix search across L1, vivid days, chapters, threads; score = term overlap + salience; top 12 | `episodic.py:647-685` | "the PRIMARY autobiographical recall path" | |
| Forget | removes a day or thread from L1/L2/L3 | `episodic.py:621-644` | "rare manual override" | |
| Setting threads | `{emergent-self, music-as-atmosphere, greeting-ritual, evening-company}` pinned as `setting` by `backfill-kinds`, model answer not trusted | `episodic.py:732,757-764` | "mislabelling emergent-self as a storyline silently resurrects the beige meta-thread-forever era" | |

## 7. People (`people.py`)

State: `state/people.json` v2 `{people{name: record}, forgotten[]}`, `state/people_archive.json`
`{archive{name: [facts]}}`, locks `people.lock`, `people_archive.lock` (`people.py:38-41,170-181`).
Record (`people.py:137-144`): name, display, status, familiarity, warmth, first_met, last_seen,
last_noted, cadence_days, summary (L0), last_exchange, facts[] (L2), notes[] (ring 20), _seq.
Fact (`people.py:122-133`): id, text, kind ∈ {life, trait, pref, relation, state, event}, provenance
∈ {stated, observed, speculated}, salience, learned_at, last_confirmed, valid_until, source, pinned.
Runs: curator from becoming (`run --from-digest`); `note`/`fact` live. Model `sonnet-4-6`, timeout
60 (`people.py:46-47`).

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Tiers | L0 `summary`; L1 `show` card; L2 `facts`; L3 archive, never auto-surfaced | `people.py:2-9,376-397` | | |
| Enrollment gate | records only for keys of `identity_last_seen.json`, and not tombstoned in `forgotten`; explicit `enroll`, `note`, `fact` lift the tombstone | `people.py:76-85,188-205,639-653` | "privacy: relationships, not dossiers" | `remember_fact` tool goes through `op_fact` |
| Primary | `ryan` starts `primary`, familiarity 0.3 | `people.py:60,140-141` | | |
| Status | primary; dormant if absent >30 d; regular if familiarity ≥0.5; occasional ≥0.2; else new | `people.py:56-58,270-276` | | |
| Familiarity | +0.04·(1−f) on a day seen; else decay to 0 at 60-day half-life; +0.02·(1−f) per note/fact | `people.py:53-55,417-418,447-448,548-551` | | |
| Warmth | baseline 0.1; per-note delta clamped ±0.2; decays toward baseline at 45-day half-life; then `warmth = 0.8·warmth + 0.2·mean(active A3 opinion stances with subject == person, source ≠ c1)` | `people.py:50-52,279-290,419-421,552-554` | "never fold a C1-seeded opinion back into warmth (loop guard)" | |
| Provenance salience | stated 0.9, observed 0.6, speculated 0.3 | `people.py:65` | | |
| Fact decay | kind half-lives (days): life 3650, trait 365, pref 180, relation 180, state 21, event 90; stated or pinned exempt; `valid_until` past → archived as `expired` (beats exemption); below 0.15 → archived as `decayed` unless a word overlaps a taste target's key/label/keywords | `people.py:66-67,456-469,556-566` | "shared-interest facts resist culling (M5)" | |
| Facts cap | 50 per person; weakest non-stated, non-pinned archived as `capped` | `people.py:68,567-574` | | |
| Archive | per-person cap 2000; curator sees a keyword-relevance slice of 12 | `people.py:69,224-250` | | |
| Cadence | `cadence_days` from `person_arrival_events(90)` every run | `people.py:535,546` | (#4) | |
| Model pass | per person, only if they have notes, were seen in the last 2 days, or have no summary; prompt `{add:[{text, kind, provenance}], drop:[ids], summary <=24 words}`; with `--from-digest` the day context is `Day:`+`Events:` from becoming.json plus that person's digest note, else the last 2 daily logs (1200 chars) | `people.py:312-353,584-603` | "the SHARED day is general context, NOT necessarily about this person" | |
| Apply | adds deduped by text; dropped facts archived as `curated`; summary[:200]; notes trimmed to the last 3 | `people.py:356-372` | | |
| Seams | C1→B2: a non-primary person seen in the last 3 days with <3 facts and no `person:<name>` curiosity seeds one (salience 0.5, observe); C1→A3: warmth ≥0.4 with no opinion seeds a reachy-subject `source=c1` opinion | `people.py:70,472-527,605-606` | | |
| Forget | per-fact (archive kept unless `--purge`) or whole person (record + archive purged, tombstoned) | `people.py:656-681` | | |
| Health | `people_run` false if any person's model call failed; run continues mechanically | `people.py:599-604` | "degrades to decay-only" | |

## 8. Intentions and durable intents

Two ledgers. `iv_intents_durable.json` = what someone else said they would do (captured by the
inner-voice router, reconciled by becoming `integrate_intents`, section 4.5). `intentions.json` =
the robot's own "when X, do Y" (`intentions.py`).

State: `state/intentions.json {intentions[]}`, `INTENTIONS.md`, lock `intentions.lock`
(`intentions.py:35-39`). Record (`intentions.py:124-129`): id (slug of `do`, ≤48), do[:300],
trigger `{kind event, verbs[], classes[], refractory_s, person?, expires_ts?}`, fire_mode once |
recurring, origin resident | self, stakes task | relational, created_by, status, created_at,
created_ts, last_fired_ts, fired_count, optional quote[:200] + speaker_verified.
Runs: firing in the inner-voice scanner (`inner_voice.py:2022-2088`, not read in detail here);
`mint-from-lived` nightly from becoming; `sweep` on demand.

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Max age | an open intention older than 14 days is swept to `expired`; also past `expires_ts` | `intentions.py:41,183-198` | "no immortal triggers" (2026-06-16) | |
| Cap | file keeps every open row plus the most recent non-open rows up to 2×24 total | `intentions.py:42,61-70` | "a blunt tail-slice could drop an OPEN intention" | |
| Add | idempotent by id (replace, keep fired_count); default refractory 3600 s | `intentions.py:104-147` | | |
| Fired | stamps ts, count, note[:200]; `once` → status `fired` | `intentions.py:150-165` | | |
| Mint from lived | ≤1 per run from the newest 8 un-minted live lived plans; one call `{intention: {turn_id, classes, verbs, action <=110 chars} | null}`; dropped unless it cites a listed plan and has terms; id `self-lived-<turn>`, person ryan, once, refractory 86400 s, expires 14 d, origin self, stakes relational, created_by `lived:<turn>` | `intentions.py:216-230,265-314` | "(#5) passive, fired only as a NOTE hint" (2026-06-30) | |
| Speaker gate (E5c) | the quote rides only if the source turn resolves to `ryan` via `speaker_bindings` in `sessions.db` (direct `speaker == ryan` or the latest binding with `seq_floor ≤ seq`); DB error → not verified | `intentions.py:233-262,305-306` | "Ryan-approved 2026-07-02: the fired ask renders HIS words, never the model's paraphrase"; fail closed (2026-07-03) | |

## 9. Predict (`predict.py`)

State: `state/predictions.jsonl` (ring 4000), `state/prediction_skill.json`,
`state/prediction_consumable.json`, `state/prediction_consume_log.jsonl` (ring 4000)
(`predict.py:33-37,46,68`). Runs: job `predict` */5 all day, skip on miss; LAN Qwen
`qwen_text(max_tokens=120, timeout_s=8, attempts=1)` (`predict.py:912-914`). No lock.

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Vocabulary | `music_start, leaves_room, arrives, exchange, desk_activity, quiet, drinks`; anything else dropped at parse | `predict.py:86-89,511-527` | music_stop removed 2026-06-12 ("scrobbler logs track CHANGES, not stops"); verb:ACTION:OBJECT collapsed to desk_activity 2026-06-13 ("reached_for:mug alone was 70% of windows"); drinks un-collapsed 2026-07-02 ("the belief tally needed a mid-rate embodied event") | |
| Horizon | 900 s | `predict.py:39` | 15-min forecasts (2026-06-12) | |
| Probability clamp | [0.05, 0.95] | `predict.py:40,520` | "hedging is punished by Brier anyway" | |
| Gate | no forecast unless someone is present (room_now fresh ≤60 s with camera_ok and any identity `present`) or a person event with identity in the last 1800 s | `predict.py:42,223-234,438-445` | "no predictions of an empty room" | |
| Digest | local time, present, music (scrobble within 45 min), last 12 events, rhythm baseline for the half-hour, engagement state (≤120 s), up to 2 open curiosities | `predict.py:43,446-476` | "inputs are deterministic digests only, NEVER its own prior predictions (loop-safety)" | |
| Prompt | baseline odds from the null model given as the prior; "START from them and move UP or DOWN ONLY when a specific fact gives a concrete reason" | `predict.py:479-506` | | |
| Null model | with rhythm `music_p` (default 0.2), `presence_p` (0.5), `heard_per_hr` (0.5): music_start = 0.05 if music on else music_p; leaves_room = max(0.05, 1−presence_p) × (1 if present else 0.1); arrives = presence_p if not present else 0.05; exchange = min(0.9, heard/2); desk_activity = 0.85 if present else 0.05; quiet = 0.1 if present else 0.4; drinks = 0.35 if present else 0.05; each clamped and rounded to 2 dp | `predict.py:198-220` | "the bar the LLM must beat" | |
| Ground truth | events in [t0,t1): music_log row → music_start; recent_utterances row → exchange; person_events with identity and action in {reached_for, drank, ate, touched, picked_up, placed_down} → desk_activity (+ drinks if drank); presence_samples with camera_ok: a flip of `present` inside the window → arrives/leaves_room; nothing → quiet | `predict.py:142-174` | | |
| Brier | over the union of predicted and occurred events: mean of (p − 1[occurred])², where an occurred but unpredicted event counts as p = 0.05; rounded 4 dp | `predict.py:240-249` | "you said ~nothing would happen; it did" | The scoring formula |
| Scoring | every unscored row whose horizon passed: llm Brier vs null Brier (the stored null dict), history window 400; `n_scored`, `llm_brier` = mean, `null_brier` = mean, `consume_eligible = n ≥ 100 and Σllm < Σnull`; `disagree` = rows where llm ≠ null: n, share, edge = mean(null−llm), win_rate = share with llm < null; last 5 surprises kept | `predict.py:44-45,268-322` | disagree subset added 2026-06-17 ("the aggregate Brier HIDES where the forecaster has signal") | |
| Surprise | an occurred event with predicted p ≤ 0.05, or unforecast while quiet ≥ 0.8; never `quiet`, `desk_activity`, `arrives`, `drinks` | `predict.py:58-66,252-265` | exclude set 2026-06-25: "desk_activity + arrives were 78% of surfaced surprises (~17/day over 12d) but aren't experientially surprising in a continuously-present household" | |
| Consumption (D3) | knob `predict_consume` (default False) is authoritative; when on: LIKELY-NEXT (top non-quiet, non-desk event with p ≥ 0.6) only if knob `predict_likely_next` (default False); SURPRISE if fresh within 360 s; OFFER (`music_start` ≥ 0.7 → `music_pick`) only if knob `predict_offers` and engagement `receptive` within 120 s; `below_skill_gate` advisory recorded when not eligible; consumable + a log row written every run, idle or not | `predict.py:56-57,67,69,346-432` | knob authoritative 2026-06-13 ("Ryan: no need for a shadow gate, turn it on"); likely-next off by default 2026-06-17 ("the forecaster ties the rhythm null ~78% of the time ... the null PARAPHRASED") | The plan's Brier-vs-null gate is advisory in code today |
| Cell | `rhythm.cell_key(now)` stored per row | `predict.py:549-553` | | |

## 10. Reflective faculties (inner-voice idle passes)

Host: the inner-voice daemon main loop, tick 10 s (`inner_voice.py:83`, "20→10 (2026-06-12)").
Each pass is fired through `_maybe_run(name, knob, refract_s, runner, state, now, offset_s)`
(`inner_voice.py:694-707`): knob-gated (`_ivknob`, defaults in `IV_DEFAULTS`,
`inner_voice.py:408-460`), per-faculty refractory in `state["last_<name>_at"]`, a first-fire phase
offset, runner on a daemon thread. Call site `inner_voice.py:2576-2582` runs every tick before the
presence gate ("alone-idle and present-but-quiet slack", `inner_voice.py:712`); the pass state keys
are persisted across restarts (`inner_voice.py:2570-2573`). Nightly retention for the three stores
rides `episodic._admit_moments` (section 6). Model for loom, reverie, replay and preoccupation:
the IV appraiser model object (`model.reverie`, `model.replay_exchange`, `model.preoccupation`), the
LAN Qwen "thinking-off 35B" (`inner_voice.py:472-473`); beliefs use no model.

| Faculty | Knob (default) | Refractory | First-fire offset | Arm cap / per-arm refractory | Source |
|---|---|---|---|---|---|
| Loom | `iv_loom_enabled` (False), writeback `iv_loom_writeback` (True) | 900 s | 0 | 4 live `loom-*` arms; opportunity refractory 10800 s | `inner_voice.py:412-416,480-482,710-714` |
| Reverie | `iv_reverie_enabled` (False), writeback `iv_reverie_writeback` (True) | 1500 s | 300 s | 3 live `reverie-*`; 10800 s | `inner_voice.py:420-425,485-488,737-741` |
| Replay | `iv_counterfactual_replay` (False) | 600 s | 150 s | n/a | `inner_voice.py:426-429,491-493,803-806` |
| Preoccupation | `iv_preoccupation` (False) | 1800 s | 450 s | `PO_MAX_ALIVE=2`; opportunity refractory 21600 s; arm TTL 172800 s | `inner_voice.py:430-433,497-506,897-900` |
| Belief (hypothesis ledger) | `iv_hypothesis_ledger` (False) | 900 s (= one tally window) | 600 s | n/a | `inner_voice.py:434-438,509-510,920-924` |

All five default OFF in code (2026-06-30); arch.md §3.9 says Loom, Reverie and Preoccupation "have
since earned arm-and-fire voice paths", which implies they were switched on in the live knob file.
The offsets exist so "equal cadences don't align and stampede the 35B after a restart"
(`inner_voice.py:695-697`).

### 10.1 Loom and Reverie (arm-and-fire)

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Substrate | recent moments plus lived beats (`_reflective_substrate`) | `inner_voice.py:582-611` | "so a realization can ground on a real thing Ryan SAID" (arch.md §3.10) | |
| Grounding | cited anchor ids must resolve via `moments.get`/`lived.get`; ≥1 watch term must trace to a real beat's text | `inner_voice.py:616-667`, `moments.py:98-107` | "a glib analogy armed on a fabricated id can never reach behavior" | |
| Arm | the best candidate becomes a durable `loom-*`/`reverie-*` curiosity at salience 0.5 with a trigger `{verbs:[], classes: watch_terms, refractory_s: opp_refract}`; `REFLECTIVE_CAP=10` keeps them off the real-curiosity queue | `inner_voice.py:655`, `curiosity.py:50-59,583-588` | REFLECTIVE_CAP added 2026-07-03: "26 arms went straight to archived, the second loop rendered none yet" | |
| Writeback | only a realization FAST actually voiced (verified against the `iv_proposal_deliver` run, wait ≥20 s, give up after 2400 s, pending ledger cap 24) folds back as a moment with the faculty's source | `inner_voice.py:515-519,522-526` | "no confab-laundering of glib thoughts" | |

### 10.2 Counterfactual replay (`replay.py`)

State: `state/replay.json {priors[], cursor}`, lock `replay.lock` (`replay.py:28-29`). Prior:
`{id, sig, better_way[:200], felt, seen, first_seen, last_seen, armed}` (`replay.py:115-117`).

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Cursor | highest replayed FAST turn id in `sessions.db` session `reachy`; pass reads turns `> cursor`, picks the latest assistant turn with text and the user turn before it; leaves the cursor if the batch ends on an unreplied user turn or the model fails; advances after a judgment | `replay.py:79-89`; `inner_voice.py:752-785` | | |
| Residue | if |felt| ≥ 0.05: `mood.py nudge --valence felt×0.15 --arousal 0 --source replay` | `inner_voice.py:493,786-791` | "firewalled out of day_felt; ~20 min half-life" (mood side) | |
| Signature | lightly stemmed, ≥4-char non-stopword words, sorted, first 12; match by Jaccard ≥ 0.40 (ties to the most-seen prior) | `replay.py:33,58-76,101-107` | "recurrence is detectable without embeddings" (2026-06-30) | |
| Record | a match increments `seen`, refreshes better_way/felt/last_seen; else a new prior with seen 1 | `replay.py:91-120` | | |
| Arm | a prior with `seen ≥ 2` and not armed is marked armed (banked, logged, never actuates) | `replay.py:32,123-141`; `inner_voice.py:794-796` | "anti one-off-glib" | |
| Prune | drop priors older than 30 days unless armed or seen ≥ 2 | `replay.py:31,149-160` | | |

### 10.3 Preoccupation (`preoccupation.py`)

State: `state/preoccupation.json {concerns[]}`, lock; concern `{id po-<ts>, concern[:160],
beat_ids[≤8], strength, born, last}` (`preoccupation.py:22-23,80-81`).

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Window | last 3 days of moments and 5 days of lived beats, sliced: 7 lived + 4 felt (non inner_voice, non soma) + 3 inner_voice + 2 soma, sorted by ts; need ≥3 rows | `inner_voice.py:851-869` | "else a plain recent-N slice is all inner_voice and the concern navel-gazes" | |
| Grounding | model must return `beat_ids`; ≥2 distinct resolving beats and ≥1 whose source ∉ REFLECTIVE_SOURCES | `inner_voice.py:876-882` | anti-echo | |
| Add or reinforce | shares ≥1 beat id with an existing concern → reinforce (strength 1.0, merge beats, refresh text); else new; store bounded to the 2 strongest by decayed strength at write time | `preoccupation.py:25,61-87` | "CAP BY CONSTRUCTION" (2026-06-30) | |
| Decay | strength × 0.5 per elapsed day; alive if ≥ 0.25; `alive()` returns the top 2 | `preoccupation.py:26-27,49-58` | "a preoccupation fades" | |
| Prune | decayed below 0.25 or `last` older than 7 days; run at pass start and nightly | `preoccupation.py:28,111-122`; `inner_voice.py:841` | | |
| Arm | watch terms that appear in the cited beats' text → a durable `preoccupation-<id>` curiosity (salience 0.5, about ryan, ask-ryan, person-locked ryan, refractory 21600 s, expires in 172800 s); arms whose concern is no longer alive are deleted at pass start | `inner_voice.py:809-834,842-850` | option 2, Ryan-approved 2026-07-02; TTL "dies BY CONSTRUCTION in step with the store's own decay (1.0 → 0.25 at 0.5/day = 2 days)" | |
| Cool | a verified voiced ask halves the decayed strength and re-baselines `last` | `preoccupation.py:95-108` | "said out loud, it weighs less" (2026-07-03) | |
| Brief | alive concerns ride the appraiser brief as `ON MY MIND:` below the reorder fence, stripped from the brief key | arch.md §3.9 | never re-triggers appraisal | |

### 10.4 Hypothesis ledger (`beliefs.py`)

State: `state/beliefs.json {conjectures{"<bucket>:<event>": {alpha, beta, status, verdict, last,
graduated_at}}, marginals{event: {occ, tot}}, last_tally_at, last_decay_date}`, lock
(`beliefs.py:28-29,45-54`).

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Buckets | morning 5-11, afternoon 12-16, evening 17-21, night 22-4 | `predict.py:92-105` | "the ONE new closed-grammar predicate axis" | |
| Tally | one 900 s window per pass; skip if <450 s since the last tally; window = [max(now−900, last), now] so windows tile; bucket taken at window start; for every fixed event: marginal tot+1 (occ+1 if hit), conjecture alpha+1 on hit else beta+1 | `beliefs.py:31,79-111` | "anti double-count on a post-restart re-fire" | |
| Graduate | earning cell with samples ≥48, |cond − base| ≥ 0.25, and base ∈ [0.02, 0.30] → graduated with verdict "In the <bucket>, <phrase> usually|rarely (seen a/n; base b%)" | `beliefs.py:32-39,114-151` | base band 2026-07-03: "excludes the tautologies (desk_activity ~0.40 / quiet ~0.60, the only cells that ever cleared MARGIN)"; arch.md: "under these constants nothing graduates on realistic behavior (best in-gate edge ≈ 0.068 vs the 0.25 bar)" | Honest but inert; the rewrite can keep it as a ledger only |
| Demote | graduated cell with |edge| < 0.15 → earning, verdict cleared, records pre-demotion tilt and edge; not gated by the base band | `beliefs.py:35,134-140` | "a graduate can still die" | |
| Nightly decay | multiply every alpha, beta, occ, tot by 0.98 once per calendar date, under the lock | `beliefs.py:36,159-189` | "mean-preserving; edges hold, n shrinks, so the store stops freezing" (2026-07-03) | |
| Consumers | note-only; `correspond` lists today's graduations as candidates | `correspond.py:100-105` | | |

## 11. Curiosity (`curiosity.py`)

State: `state/curiosities.json {curiosities[], archived[], resolved_refractory{}, top_question,
top_salience}`, `CURIOSITIES.md`, lock (`curiosity.py:74-76,99-115`). Runs: `decay` from the IV
daemon tick and from becoming; `add`/`spike`/`progress`/`resolve` live; the standalone model `run`
is not scheduled (becoming's `integrate_curiosity` replaced it). Model `sonnet-4-6`, timeout 90.

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Budgets | durable `ACTIVE_CAP=8`; reflective (`loom-`, `reverie-`, `preoccupation-` ids) `REFLECTIVE_CAP=10`; ephemeral `EPHEMERAL_CAP=10`; each sorted by salience, overflow abandoned | `curiosity.py:34,47-59,576-591` | ephemeral 6→10 on 2026-06-14; reflective cap 2026-07-03 | Three separate budgets |
| Durable decay | salience half-life 10 days toward 0, computed in seconds from `last_decay_ts` which advances on each commit | `curiosity.py:35,41,538-567` | "repeated commits compose EXACTLY, no double-counting" | |
| Ephemeral | spike to 0.95, half-life 2700 s, abandoned after 10800 s untouched; promoted to durable at 2 spikes | `curiosity.py:42-46,569-573` | promote 3→2 on 2026-06-13 "so a genuinely RECURRING wondering sticks sooner" | |
| Abandon | durable untouched 30 days | `curiosity.py:36,572-574` | | |
| Near-dup reinforce | an ephemeral add sharing ≥2 content keywords at containment ≥0.6 with an open question reinforces it instead of adding | `curiosity.py:207-245,344-345` | "4 slots = 1 question" (review 3.5) | |
| Resolved-frivolous refractory (#31) | a resolve with an empty pursuit log stamps a slug+tokens entry (cap 40); an ephemeral re-add matching by slug or the same overlap rule within `iv_curiosity_refractory_s` is dropped; the same window cools a re-spike of a recently touched entry; knob default 0 = off | `curiosity.py:62,248-287,346-348,369-381,502-503` | 2026-06-15; "0 = OFF, default → fully inert" | Default branch: off |
| Resolve | archives the entry, jots `- Learned: ...` (or the interest form) into today's daily log under `daily_digest.lock`, nudges mood (0.15, 0.05), emotes happy 0.2; a person-about curiosity notes into `people.py` with warm 0.05 | `curiosity.py:63,152-165,475-523` | happy 0.45→0.2: "a resolved curiosity is a SMALL satisfaction, not a lasting joy" | Graduation path |
| Progress | note → status pursuing, log ring 4; raise/defer stamps the shared reach-out budget; a real step emotes curious 0.15 | `curiosity.py:60,447-473` | | |
| Triggers | open-vocab `verbs`/`classes`/`person`/`refractory_s` (default 3600) | `curiosity.py:290-313` | SEV-bind realignment 2026-06-15: "no fixed taxonomy" | |
| Render | `top_question`/`top_salience` = highest effective salience among open/pursuing | `curiosity.py:168-204` | | |

## 12. Goals (`goals.py`)

State: `state/goals.json {goals[], archived[], focus_id, last_proactive_at, goal_line}`, `GOALS.md`,
lock (`goals.py:54-56,79-95`). Runs: `decay` and CLI writes from becoming; `set`/`progress` live;
standalone model `run` not scheduled.

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Caps and staleness | 5 active (stalest paused beyond); active untouched >14 d → paused; >45 d → abandoned; `ongoing` horizon multiplies both by 3 | `goals.py:38-41,374-392` | | |
| Active next step | every `next_step` write passes `_activate_next_step`: strip inert idioms, keep if an action verb or a when-cue matches, else replace with "Name one concrete thing I can do or check next, and a cue for when." | `goals.py:205-240,260,274,303,489,521` | "Ryan's call (2026-06-17): force a revisit rather than let a goal decay into an inert dwelling ... a blocklist leaks on every paraphrase, so we INVERT" | |
| Progress | delta clamped ±0.3 in the model path; only a positive delta refreshes `last_progressed`; done → archived, mood nudge (0.2, 0.1), emote excited 0.6 unless `--quiet`; a positive live delta emotes focused 0.15 | `goals.py:45,287-329,470-504` | | |
| Focus | explicit id, else the most recently progressed active goal; `goal_line` = "Working toward: title (next: ...) · I can act: ..." | `goals.py:134-153` | | |
| Raise/defer | stamps `proactivity.json reach_out` and `last_proactive_at`; does not refresh staleness | `goals.py:114-128,294-297,309-311` | "raising is proactive timing, not progress" | |

## 13. Interests (`interests-update.py`)

State: `state/interests.json {interests[], dormant[]}`, `SELF.md`, lock (`interests-update.py:57-59`).
Runs: `apply` from becoming (stdin JSON); standalone `run`/`bootstrap` not scheduled.

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Charge model | one signed charge per topic; |charge| ≥ 0.5 = core (half-life 56 d), else 4 d; sign preserved | `interests-update.py:38-40,89-98` | "LOCKED tunables" (spec 2026-06-02) | |
| Crowding pressure | half-life divided by `1 + 0.3 × max(0, positive cores − 9)`; hard core cap 16 | `interests-update.py:45-47,141-150,376-378` | "the weakest core fade first, no hard cut"; dislikes never count | |
| Apply | adjust delta clamped ±0.2; a "new" that already exists reinforces toward its charge (step ±0.2); genuinely new seeds at ±0.25 max (bootstrap 0.7); dormant entries revive on touch | `interests-update.py:41-43,300-341` | | |
| Dormancy | |charge| < 0.1 → dormant (archive 60) | `interests-update.py:44,48,369-373` | | |
| Meta cap | at most 2 self-referential interests active (kind meta or matching `_META_TERMS` in topic/keywords, or 2 terms in blurb/evidence); the rest demoted | `interests-update.py:348-385` | "the list drifts self-referential because the Becoming digest over-weights its own system events" (review #13) | |
| Tiers | dislike ≤ −0.1; music ≥ 0.1 = taste; ≥ 0.5 core; ≥ 0.1 lately; else neutral | `interests-update.py:100-109` | | |
| Taste write-through | after apply, every interest is `taste.note(topic, kind, charge, "distill", keywords)` | `interests-update.py:484-493,514` | 2026-06-22 taste overhaul | |
| Distinctness warning | stderr warning if >50% of Reachy's interest words overlap `INTERESTS.md` (Ryan's) | `interests-update.py:430-436` | | |

## 14. Opinions (`opinions.py`)

State: `state/opinions.json {opinions[], archived[]}`, `OPINIONS.md`, `USER.md` managed prefs
block, lock (`opinions.py:58-64`). Runs: job `opinions` 01:45, deterministic, no model.

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Entry | target, kind opinion|preference|how-to, subject reachy|ryan, stance [−1, 1], summary, evidence (last 3), source, formed_at, last_seen, status | `opinions.py:17-24,50,252-256` | | |
| Add | same sign → |stance| grows by ≥0.15 (or to the stated value), never more than +0.3 per event; opposite sign → revise to the new stance, summary cleared unless given | `opinions.py:46-47,258-285` | "a deliberate mind-change, keep the receipt trail" | |
| Nightly run | dedup by normalized target (keep strongest, merge evidence); untouched >180 d → archived unless a word overlaps a strong (|charge| ≥ 0.5) A2 interest; archive cap 200; render; promote | `opinions.py:49,51,87-98,295-331` | "A2→A3 retention" | |
| USER.md promotion | ryan-subject how-to/preference with |stance| ≥ 0.5 into the `<!-- opinions:prefs -->` block | `opinions.py:48,178-205` | | |
| Taste promotion | reachy-subject |stance| ≥ 0.5 → `taste.note(target, kind, stance, "opinion", turn_id=ref)`, skipped when the same ref and stance within 0.05 is already there | `opinions.py:207-228` | "must NOT re-note nightly, that would ratchet conf toward 1.0" (2026-06-22) | |

## 15. Lived capture (`lived.py`)

State: `state/lived.jsonl`, `state/lived_capture.json {source, last_id}`, lock (`lived.py:43-45`).
Row (`lived.py:116-127`): id `lived-<turn>-<n>`, turn_id, ts, type plan|mention|preference|fact,
statement[:160], quote[:200], trigger_hint[:40], fulfilled, speaker ("" when unknown), source lived,
born, last, strength. Runs: first in becoming; model `sonnet-4-6`, timeout 90 (`lived.py:48-49`).

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Source turns | `sessions.db` `turns` with role user and via voice|web; forward-only from the cursor, first sight backfills 7 days; ≤600 turns per run, batches of 40; parsed through `recent_utterances.parse_message` | `lived.py:50-52,149-173` | | |
| Extract | one call per batch `{statements:[{turn_id, type, statement <=140, quote, trigger_hint}]}` | `lived.py:177-204` | | |
| Trace guard | keep only if the turn id was in the batch, the statement is non-empty, and the normalized quote (≥5 chars) is a substring of the normalized turn text | `lived.py:207-223` | "a statement that can't trace to a real span never enters the ledger" (2026-06-30) | |
| Speaker | never defaulted to ryan | `lived.py:122-125` | E5c hardening 2026-07-02 | |
| Caps | live unfulfilled plans capped at 12 (oldest dropped); retention 120 d, fulfilled plans 60 d | `lived.py:53-54,131-145,226-231` | "anti-fixation, by construction" | |
| Cursor | advances to the max seen id, never rewinds under `--days` | `lived.py:270-273` | | |

## 16. Moments (`moments.py`)

State: `state/moments.jsonl`, lock (`moments.py:28-29`). Row (`moments.py:83-86`): id
`<date>#<seq>`, date, ts, beat[:160], felt (mood.day_dv at admission), sign_src, cues[], sig,
source, concept_ref.

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Admit | dedup on same date + same normalized beat; `felt` stamped once, never re-derived | `moments.py:67-89` | "the sole sign source for any consumer" | |
| Retention | 180 days unless `concept_ref` set; `reconcile_refs` releases rows whose concept no longer exists | `moments.py:31,150-177` | "inert but revivable" | |
| `note` CLI | IV self-effect NOTE stamps `felt = mood.day_dv()`, not the live valence | `moments.py:185-210` | plan M2 | |

## 17. Eras (`eras.py`)

State: `state/eras.json {last_tick_date, dominant, ineligible_nights, eras[], pending_transitions[]}`,
lock; the only writer; closed eras are immutable (`eras.py:44-45,77-112`). Runs: `heat_step` and
`tick` from episodic nightly (tick knob-gated `eras_enabled`, default False); `weekly` Sun 23:40.

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Heat | `heat = heat × 0.85 + (1 if advanced tonight)` over all threads | `eras.py:49,122-133` | "salience is an up-only ratchet ... heat rewards what is MOVING and forgets (~4-night half-life)" (2026-07-03) | |
| Dominant | highest heat among storyline threads with status open|developing and heat ≥ 0.6; ties by most recent `started`, then id; None does not overwrite | `eras.py:50,136-163,204` | | |
| Transition mint | on dominance change; dedup by (from, to); id `tr-<date>-<n>`; backlog cap 8 evicting the oldest unpinned | `eras.py:53,178-195` | | |
| Close debounce | exactly on the 3rd consecutive night the open era's thread is ineligible, mint one pinned close-signal; revival resets and prunes it | `eras.py:51,206-220` | "a single quiet night must NOT mint a boundary" | |
| Weekly close | model `{action, cite, closing_note <=25 words, new_title, new_theme}`; a close is dropped unless the cite is pending, departs the open era's thread, has a successor, and the era is ≥5 days old; theme rejected if content-word Jaccard with the prior theme > 0.5 (one retry, then the thread title) | `eras.py:54-55,265-369` | "code-review hardening (2026-07-03): a model mis-cite must not close this era onto an unrelated boundary" | |
| Bootstrap | replay-derived, refuses to run twice; one model call for titles/themes | `eras.py:516-537` | "LOCKED (Ryan 2026-07-03)" | |

## 18. Weekly reflection (`reflect.py`)

State: `state/reflection.json {portrait, authored, changed, drift[], realign[], last_review}`,
`SOUL.md` dual-marker, `SOUL.md.bak`, `state/soul_edits.jsonl`, lock (`reflect.py:30-32,63,114-127`).
Runs: job `reflect` Sun 23:50; model `sonnet-4-6`, timeout 120 (`reflect.py:42-43`).

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Window | mood nudges since `last_review`; everything else is labelled standing state | `reflect.py:178-225` | "the source of spurious drift" | |
| One call | `{who_ive_become, voice, cares_about, learned, changed, value_drift:[{value, observed, nudge <=14 words, severity low|notable}]}` | `reflect.py:236-264` | | |
| Safety floor invariant | the authored write aborts and logs if the bytes between the floor markers would change; a floor edit aborts if the authored block would change | `reflect.py:130-151,154-174` | "the robot can never edit its own guardrails" (Ryan, 2026-06-30) | Keep as a hard invariant |
| Realign | up to 3 nudges, re-derived each run; TTL 10 days on the self-block side | `reflect.py:44-45,299-301` | | |
| Default floor | privacy and honesty; ask before reaching outside; "I'm a small robot" | `reflect.py:310-319` | | |

## 19. Correspondence (`correspond.py`)

State: `state/notes_to_ryan.jsonl`, lock (`correspond.py:38-39`). Runs: job `correspond` 03:40 after
becoming; knob `correspond_enabled` (absent → off, exit 0) (`correspond.py:49-53,147-149`).

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| One note per day | skip if a row with today's date exists | `correspond.py:124-128,151-153` | | |
| Candidates (≤24) | live concerns; today's or yesterday's `loom-`/`reverie-` arms; open curiosities with salience ≥ 0.6; today's belief graduations; last 8 of today's moments; last 5 of today's lived rows | `correspond.py:69-121` | "the note may only speak from, and must cite, these ids" | |
| Grounding | ≥2 candidates or no call; the note must cite ≥2 ids all from the offered set, else dropped; empty text is honest silence; text truncated at 160 words | `correspond.py:41-42,154-175` | (2026-07-03) | |
| Never rendered to markdown | ledger only; `read_at` set only by the console mark-read | `correspond.py:13-19,187-209` | "workspace *.md is qmd-indexed → the self-launder path" | |

## 20. Daily digest (`daily-digest.py`)

Runs: job `daily-digest` 23:30, no model. Writes only between `<!-- digest:start -->` and
`<!-- digest:end -->` in `memory/<today>.md` under `daily_digest.lock` (`daily-digest.py:21,117-135`).

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Rows | Around today (presence_log spans), Music played, Mood events (last 5 reasons today), News (first 3 lines of `briefing/today.md`, last 800 chars), Objects in view (12 room characterizations); "quiet day" line if none | `daily-digest.py:32-114` | "the personality passes distill from actual life instead of the dream prose" (G2) | |
| Music key mismatch | filters `music_log.jsonl` rows on `ts`, but the scrobbler writes `at`; the Music row is always empty | `daily-digest.py:64`; `music-scrobble.py:68` | not recorded (present at import) | Bug; becoming reads the log directly so it still sees music |

## 21. Briefing fetch and summarize

`update-cache.py` (job `briefing-fetch`): weather (Environment Canada) + RSS feeds from
`scripts/feeds.txt` + calendars, HTTP timeout 20 s, per-source errors collected, writes `cache/*.json`,
`BRIEFING.md`, `cache/last_updated.txt`; exit 1 only if weather failed (`update-cache.py:36,482-538`).
No reachability probe; a fully offline run still writes an empty `all_items.json`.

`briefing-summarize.py` (job `briefing-summarize`, after briefing-fetch):

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Input | `cache/all_items.json`, items with score > 0, top 30; exit 1 with no write if the file is missing | `briefing-summarize.py:36,275-280` | | |
| Clustering | greedy single-pass token Jaccard ≥ 0.18; singletons need score ≥ 1.2; one markdown file per cluster in `briefing/` | `briefing-summarize.py:37-38,124-195` | | |
| Digest | POST text to `/v1/complete` with model `claude-sonnet-4-6` (overridden to the one-shot tier), timeout 60; prompt asks for 5-7 stories, opener + `## Highlights`; writes `briefing/today.md`; on failure writes a sentinel "digest model unavailable" and records health `briefing_digest` false | `briefing-summarize.py:40-41,198-259` | "silence is exactly what hid the system-cron keychain bug" | The plan's "no news today" does not exist; see section 26 |
| Prune | cluster files older than 7 days deleted, `today.md` kept | `briefing-summarize.py:39,262-271` | | |

## 22. Music scrobble (`music-scrobble.py`)

Runs: job `music-scrobble` */10 6-23, no model. State: `state/music_log.jsonl` (ring 500).

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Source | `skills/roon/scripts/roon.sh now <zone> --json`, zone `MUSIC_ZONE` default Office (`any` = first playing zone), subprocess timeout 30 s; any error → None → nothing logged, exit 0 | `music-scrobble.py:23-45,84-88` | swapped from Home Assistant WiiM to Roon 2026-06-14 | No reachability check and no "skipped" record; see section 26 |
| Log on change only | skip if state ≠ playing, no title, or same title+artist as the last row | `music-scrobble.py:56-69` | | |
| Row | `{at: local ISO, artist, title, album}` | `music-scrobble.py:68-69` | | |

## 23. Activity novelty (`activity_novelty.py`, `canon.py`, `event_ledger.py`)

Runs: job `activity-novelty` every 20 s (venv-iv), always exits 0. State:
`state/activity_ledger.json {born_at, last_consumed_gist_ts, activities{}, alias{}, pending{}, day{},
status{}}`, `state/activity_events.json` (ring 10), `state/activity_novelty_log.jsonl` (tail 400)
(`activity_novelty.py:158-162,292-300,145-155`).

| Rule or constant | Value | Source | Reason (date) | Port note |
|---|---|---|---|---|
| Gates | gist `last_good` age in [0, 120] s with ≥1 doing; gist ts must exceed `last_consumed_gist_ts` | `activity_novelty.py:72,377-391` | "blind ≠ novel; one stale observation re-read ≠ consecutive" | |
| Attribution | a name only when room_now (≤60 s) has exactly one known person, no unknowns, the gist has one person with one doing, and the pending entry stored the same name; else "someone" | `activity_novelty.py:73,397-403,453` | "fail-closed" | |
| Canonicalize | `canon.canon(raw, known, alias, kind=activity)`: normalize; alias LRU (cap 128) hit; exact match; else one Qwen call over ≤120 candidates (token overlap then recency); `NEW` against a truncated page gets one retry on the remainder; off-script answer = unknown; NEW must pass the charset gate and the injection deny-list; per-run budget 16 calls / 6 s | `canon.py:28-32,60-144`; `activity_novelty.py:89,354,406-427` | "precision >> recall: unknown is never novel" (spec 2026-06-11) | |
| Pending | entries older than 630 s dropped before counting; one increment per distinct gist; confirm at count ≥2 then consumed | `activity_novelty.py:74-77,430-445` | 300→630 (review 3.1): "confirmation starved in steady state" | |
| Novel | unknown canonical must pass `confirm_new` (2 extra votes with rotated candidates, all NEW); then ledger row, event `activity.novel` if warmup allows and events today < cap, curiosity mint `activity-<slug>` (durable 0.6, ask-ryan, origin activity) if mints today < cap and none open; mint subprocess timeout 12 s | `activity_novelty.py:459-484,314-343`; `canon.py:147-165` | mint salience durable 0.6 (Tier-C C5): "the 3h ephemeral tier was structurally void (the 03:15 curator can never see one)" | |
| Returning | count ≥3 and gap >14 d → `activity.returning` event (no mint); a gap ≥6 h with an open `activity-*` curiosity spikes it | `activity_novelty.py:78-79,486-521` | re-observation spike 2026-06-12 | |
| Warmup | standard: events after ≥10 canonicals and 48 h, mints after ≥25 and 7 d; fast: 5/24 h, 3 d; minimal: none; knob `actnov_warmup` | `activity_novelty.py:97,205-213` | | |
| Daily caps | events 8, mints 4 (knobs `actnov_events_per_day`, `actnov_mints_per_day`), local date | `activity_novelty.py:81-85,457-458` | live knobs since 2026-06-12 ("Ryan: dynamic robot; these were hardcoded 4/2") | |
| Ledger bound | 200 activities, evict count==1 oldest first | `activity_novelty.py:87,256-269` | | |
| `event_ledger.referents` | content nouns of an event phrase minus stopwords and actor words, len >2 | `event_ledger.py:19-29` | the fusion ledger was removed 2026-06-24 ("anchored the rich SEV stream to the weak pose stream") | Only the referent key survives |

## 24. Other nightly-window jobs touched by the plan

| Job | Rule | Source |
|---|---|---|
| things | model `sonnet-4-6` timeout 120; facts kind ∈ {trait, place, habit, event}, cap 6 per thing, TTL 45 d unpinned, class archived after 30 d unseen; a class needs ≥8 sightings and a sighting within 36 h to be shown to or kept from the model | `things.py:42-49` |
| rhythm-fold | EWMA α 0.3 per (weekday, half-hour) cell; cell confidence floor 3, hour-fallback floor 5; deviations must persist 600 s; music-on window 45 min; mint after ≥2 occurrences on ≥2 days, ≤2 per day, knob `rhythm_mint` | `rhythm.py:53-65` |
| proactive-tick cadence | present gap 15 ± 4 min, daily cap 40; absent gap 240 ± 90 min, cap 3; reach-out cooldown 20 h; boredom shortens the gap by up to 50% with a 5 min floor; quiet hours from the live knob | `proactive-tick.py:58-70,269,279` (Ryan, 2026-06-02) |

## 25. Discrepancies with REWRITE-PLAN 6.4

- D1. **"Nightly jobs run in a process pool with timeouts."** Today: one asyncio subprocess per job with
  a 1800 s cap (`scheduler.py:34,255`), and becoming fans out to eleven child processes with 900 s
  each (`becoming.py:307-322`). An `after:` dependency that failed (daily-digest or opinions) makes
  becoming write `skipped` and not run at all (`scheduler.py:215-218`); the boot catch-up will not
  retry it until the next reachyd restart. The pool design needs an explicit "dep failed" policy.
- D2. **The target day is wall-clock relative.** `--yesterday` is `now − 86400` at run time
  (`becoming.py:1096-1097`). A coalesce catch-up that fires after noon of the following day, or two
  days later, summarizes the wrong day. The plan's `nightly(store, digest)` should receive the target
  date from the scheduler.
- D3. **Child faculties ignore the digest date.** `people.py run --from-digest` computes `seen_today`
  against `iso(now)` (`people.py:547`), so at 03:15 every visitor from the digested day is "not seen
  today" and their familiarity decays instead of growing; `rituals.py review`, `integrate_intents`
  (`becoming.py:767`), `lived.py mine` and `intentions.py mint-from-lived` also use now. Only episodic
  grounds on the digest's date (`episodic.py:147,153`).
- D4. **Resume-only-missing only works on a same-date rerun** (`becoming.py:1038`). The next night
  targets a new date and comprehends fresh; yesterday's unstamped faculties are never resumed unless
  someone runs `--date`. The plan describes the guard as if it completes the day; it does not.
- D5. **Model tier and priority.** Every script hardcodes `anthropic/claude-sonnet-4-6`; reachyd
  replaces it with the single console one-shot tier (`app.py:243-244`), default sonnet, comments say
  Opus was selected. There is no per-call tier and no priority field anywhere. The plan's Tier A /
  Tier B / priority 1-2 mapping is new design, not a port.
- D6. **"Weekly jobs in the 01:45 to 04:45 window."** reflect (Sun 23:50) and eras-weekly (Sun 23:40)
  run before midnight today, and daily-digest at 23:30 must precede becoming. Moving the weekly jobs
  into the window is fine, but daily-digest and mood-rebalance (22:30) stay outside it by design.
- D7. **"Predict on Tier B at priority 1."** Predict runs on the LAN Qwen path with an 8 s timeout and
  one attempt (`predict.py:913-914`), every 5 minutes all day, and its consumption is knob-gated dark
  by default with the skill gate advisory only (`predict.py:381-386`). "Brier scoring against the
  rhythm null" is correct; "gated by it" is not what the code does.
- D8. **Reflective faculties are default-OFF knobs** (`inner_voice.py:412-438`). The plan lists them as
  kept behaviour; the rewrite has to choose defaults, and belief graduation is measured inert
  (arch.md §3.9). Loom and Reverie have no store script of their own; they live entirely inside
  `inner_voice.py` and arm curiosities.
- D9. **Rituals honor on `proposed`.** An unspoken IV proposal counts as an honored day with
  `said=""` (`rituals.py:611-621`). The plan's "deterministic privileged firing" should state whether
  a proposal-only outcome is an honor.
- D10. **"Briefing summarize writes 'no news today' when there is no fresh cache."** Today a missing
  cache exits 1 with no write, a stale cache is used as-is, and only a model failure writes a sentinel
  (`briefing-summarize.py:246-253,275-277`).
- D11. **"Music scrobbling and the briefing fetch consult reachability first and record skipped."**
  Neither does. The scrobbler swallows every error and exits 0 silently (`music-scrobble.py:30-45`);
  the fetch records per-source errors in `last_updated.txt` and exits 0 unless weather failed
  (`update-cache.py:530-538`).
- D12. **The plan's "rituals lifecycle" omits the spool guard and the voiced-only `said`**, both
  2026-07 additions (`rituals.py:511-529,616-621`).
- D13. **"Episodic L1 to L3" also includes the monthly thread merge, the L3 month rollup, and the
  raw daily-log archive move** (`episodic.py:284-349,434-474`), none named in the plan.
- D14. **The digest is consumed by people.py outside becoming's argument passing**: people.py re-reads
  `state/becoming.json` itself (`people.py:312-325`), as does episodic (`episodic.py:543`). The
  "in-memory digest passed to integrators" (`becoming.py:1027`) is only true for the five prompt
  integrators.

## 26. Not found

- Any `priority` or `tier` on a model call. The only routing knob is `router.oneshot_model`.
- A process pool. Jobs are subprocesses; the IV faculties are daemon threads.
- Reachability checks or a "skipped, unreachable" ledger entry for music-scrobble or briefing-fetch.
- A "no news today" output in briefing-summarize.
- Crontab or launchd definitions for any mind job in the repo (only the four unrelated plists).
- The `attention` faculty as code in the listed scripts. `sev_common.py:5` records that `attn_*` was
  retired 2026-06-24; what remains is SEV perceptual attention traces (`sev_traces.py`) and prose.
- A standalone Loom or Reverie store script.
- A seed or default for `vision_knobs.json`; live knob values (reflective faculties, `predict_consume`,
  `correspond_enabled`, `eras_enabled`, `iv_curiosity_refractory_s`, `quiet_start/end`) are unknown.
- A reason for: `LOG_KEEP=500` (scrobble), `PRUNE_DAYS=7` (briefing), `KEEP_ROWS=4000` (predict),
  `WARMTH_HALFLIFE_D=45` and the fact kind half-lives (people), `HL_CORE_D=56` (interests, spec says
  locked 2026-06-02), `SALIENCE_HL_D=10` (curiosity), `MOMENT_RETAIN_DAYS=180`, `ARCHIVE_KEEP_DAYS=21`
  (episodic), `REALIGN_CAP=3` (reflect). All present at import.

## 27. Found but unlisted in the plan

- **things** (03:05, model, grounding-gated object facts), **correspond** (03:40, the nightly note),
  **eras** (nightly tick + weekly close), **rhythm-fold** (04:45), **session-reset** (04:00, internal),
  **qmd-update/qmd-embed**, **log-trim**, **presence-restart**, **taste-verdicts** (*/15), **soma-tick**,
  **ambient-log**, **scene-gist** are all in the nightly or daytime schedule and not in 6.4's keep list.
- **Lived capture** and **self-minted intentions** (first and last in becoming's run order).
- **Durable intents** (the other ledger) reconciled by becoming.
- **Concept minting** (becoming `integrate_concepts` with the reflective-source firewall).
- **The three curiosity budgets** (durable 8, reflective 10, ephemeral 10) and the resolved-frivolous
  refractory.
- **`_activate_next_step`** (goals): every next-step write is rewritten if it has no verb or cue.
- **The safety-floor byte invariant** in reflect.
- **Daily-digest music key bug** (`ts` vs `at`).
- **People "seen today" bug** at 03:15 (D3).
- **The `proposed` honor** and **spool guard** in rituals.
- **Thread `kind` pinning** for the four setting threads (episodic + eras).
- **Model health** per component (`record_model_health`).

## 28. Dropped (confirmation of what each did)

- `mood_sim.py`: the A1 mood-engine tuning harness, a reference simulator of the locked tunables
  (`mood_sim.py:2-14`); never scheduled; arch.md §5 lists it as "tuning harness".
- `maintenance_scrub.py`: a one-shot label scrub that re-normalizes `scene_gist.json` and
  `activity_ledger.json` after the shared `normalize_label` change, with per-file backups; run by hand
  with the two jobs paused (`maintenance_scrub.py:2-16`).
- `vl_ab_eval.py`: a manual A/B of `qwen3-vl-30b-a3b` against `Qwen3-Omni-30B-A3B` through the cortex
  gateway, rendering a side-by-side markdown report (`vl_ab_eval.py:2-24`); never scheduled.
- `funnel.py`: a read-only one-shot that prints per-day funnel stats (minted / fired / acts / proposed
  / voiced) from `sessions.db` and state (`funnel.py:2-14`); never scheduled.
- `.bak-*` files: `interests-update.py.bak-fixes-20260602`, `mood.py.bak-fixes-20260602`,
  `opinions.py.bak-fixes-20260602`, `update-cache.py.bak-a2-20260602`,
  `update-cache.py.bak-fixes-20260602`; dead copies from the 2026-06-02 fix round, not imported by
  anything.
- The `attention` faculty: already retired in source on 2026-06-24 (`sev_common.py:5`); the
  pose-SEV fusion ledger in `event_ledger.py` was removed the same day (`event_ledger.py:8-11`),
  leaving only `referents()`. Nothing to delete in the listed scripts beyond prose references.
- `INNER_VOICE_README.md`: a stale status document describing the 2026-06-06 dry-run, LM Studio
  remote backend and MLX fallback, with a 2026-06-13 "now LIVE" addendum (`INNER_VOICE_README.md:1-20`).
