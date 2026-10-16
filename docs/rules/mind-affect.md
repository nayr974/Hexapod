# Mind, affect half: extracted rules and constants

Source repo: `C:\Repos\RRRobot` (read-only). Paths below are relative to that
repo. State paths are relative to `$PRESENCE_WORKSPACE/state/`, default
`~/.local/share/reachyd/workspace/state/`. Line numbers were taken on
2026-09-06 at the repo head (last commit touching these files: 2026-07-09).

Conventions used here:

- "source" cites the executing line, not the comment above it.
- "reason" quotes the comment or design doc with its date. Where a constant
  arrived in the 2026-06-10 tracked snapshot (commit `ae4c0d9`) with no
  rationale in the repo, it says "reason not recorded". The mood engine's
  design spec `openclaw-a1-mood-engine-spec-2026-06-02.md` is cited by
  `mood.py:7` and the architecture doc but is not in the repo.
- Half-lives are minutes unless the name says otherwise. `decay(cur, target,
  hl, dt) = target + (cur - target) * 0.5^(dt/hl)` is the shared primitive
  (`workspace-engines/scripts/reachy_common.py:357-362`).
- Port note: carry = copy verbatim; re-derive = the rule survives but the
  value or reader must be recomputed for the GX10; drop = do not port.
- Default branch: every knob-selected branch says which side runs by default.

Cadences (from `brain/reachyd/scheduler/jobs.yaml`): `mood.py tick` every
15 min (line 35), `mood.py rebalance` at 08:30, 13:30, 18:30, 22:30 (line
121), `soma.py tick` every 10 min (line 41), `taste_verdicts.py run` every
15 min 06:00 to 23:00 (line 53), `rhythm.py run` at 04:45 (line 180),
`predict.py` every 5 min (line 170). The inner-voice daemon ticks every 10 s
(`workspace-engines/scripts/inner_voice.py:83`, env `IV_TICK_INTERVAL_S`).

---

## 1. Mood (`workspace-engines/scripts/mood.py`)

Owns `mood.json` (locked by `mood.lock`, `mood.py:110-111`), `affect_assoc.json`
(`mood.py:120`), and appends `mood_history.jsonl` (`mood.py:988`). Reads
`presence.json`, `identity_last_seen.json`, `people.json`, `goals.json`,
`curiosities.json`, `music_log.jsonl`, `room_now.json`, `BRIEFING.md`, and the
daily log under `memory/YYYY-MM-DD.md` (`mood.py:112-119, 1010`). Writes taste
through `taste.note(..., "episode")` (`mood.py:739`). Model calls: `rebalance`
only (`mood.py:1043`, model `anthropic/claude-sonnet-4-6`, timeout 60 s,
`mood.py:104-105`).

### 1.1 Core affect and baselines

| # | rule or constant | value | source | reason | port note |
|---|---|---|---|---|---|
| 1 | `BASE_V`, resting valence | 0.28 | mood.py:33 | reason not recorded ("rests at content", `ae4c0d9` 2026-06-10) | carry |
| 2 | valence range `V_FLOOR, V_CEIL` | -0.5, 1.0 | mood.py:34 | reason not recorded | carry |
| 3 | arousal range `A_FLOOR, A_CEIL` | 0.0, 1.0 | mood.py:35 | reason not recorded | carry |
| 4 | circadian arousal `circadian(h) = CIRC_CENTER + CIRC_AMP * cos((h - CIRC_PEAK_HOUR)/24 * 2pi)` | center 0.42, amp 0.27, peak hour 15.0; range 0.15 to 0.69 | mood.py:36-38, 203-204 | reason not recorded | carry |
| 5 | valence half-life `HL_VALENCE_MIN` | 240 | mood.py:39, 438 | reason not recorded | carry |
| 6 | arousal half-life `HL_AROUSAL_MIN` | 90 | mood.py:40, 439 | reason not recorded | carry |
| 7 | rebalance offset self-decay `HL_OFFSET_MIN` | 480 | mood.py:41, 440-441 | reason not recorded | carry |
| 8 | day-offset self-decay `HL_DAY_OFFSET_MIN` (both v and a) | 1080 | mood.py:42, 442-443 | comment: "strongest at waking, faded by night, refreshed each Becoming run" (undated, snapshot 2026-06-10) | carry |
| 9 | `valence_baseline = BASE_V + weather (07..20 only) + ALONE_VALENCE (if empty_since older than ALONE_AFTER_S) + BORED_V_PULL*bored + FRUST_V_PULL*frustration + valence_baseline_offset + day_offset_v` | formula | mood.py:300-311 | comment per term, undated | carry |
| 10 | `arousal_baseline = circadian(hour) + BORED_A_RISE*bored + FRUST_A_RISE*frustration + day_offset_a` | formula | mood.py:343-348 | comment: "restless = keyed UP, not sleepy" | carry |
| 11 | weather offset `W_SUN`, `W_GLOOM`; only when `7 <= local_hour <= 20`; parsed from `BRIEFING.md` line starting `now:`; gloom keywords rain, shower, drizzle, cloud, overcast, fog, gloom, snow, storm; sun keywords sun, clear, fair; gloom checked first | +0.06, -0.04 | mood.py:48, 208-222, 302-303 | reason not recorded | re-derive: reader depends on the briefing text format |
| 12 | alone pull `ALONE_VALENCE` after `ALONE_AFTER_S` of empty room; `empty_since` set from any presence track (unknown tracks count as company) | -0.08 after 3600 s | mood.py:49-50, 304-306, 878 | comment: "an unknown visitor still means you're not alone" (presence_state docstring) | carry |
| 13 | decay of live state each tick: valence toward `valence_baseline`, arousal toward `arousal_baseline`, offsets toward 0, all clamped to ranges; `dt` = minutes since `state.ts` | formula | mood.py:433-443 | design | carry |
| 14 | `why` cleared when `abs(valence - vb) < 0.06` and `abs(arousal - ab) < 0.08` and no offset has `abs >= 0.03` | 0.06, 0.08, 0.03 | mood.py:449-453 | comment: "clearing here would strip the explanation for a mood that's still visibly shifted" | carry |
| 15 | `NUDGE_CAP`: single nudge clamp on dv and da | 0.5 | mood.py:45, 467-468 | comment: "big enough that one strong provocation can cross into the angry zone" | carry |
| 16 | saturating add `_soft_add(cur, d, baseline, lo, hi)`: baseline clamped to [lo,hi]; d>0: f=1 if cur<=baseline else clamp((hi-cur)/(hi-baseline),0,1); d<0: f=1 if cur>=baseline else clamp((cur-lo)/(baseline-lo),0,1); result clamp(cur + d*f, lo, hi); range guard `1e-6` | formula | mood.py:167-181 | docstring: "mood used to pin at the +1.0 ceiling, so negatives could never form and 'restless' (needs v<0.30) was unreachable" (undated; `test_mood_saturation.py` dated 2026-06-10) | carry |
| 17 | nudge applies `_soft_add` per channel against that channel's own baseline; sets `why` if reason given; appends to `recent_nudges` capped at 10 | formula | mood.py:471-480 | design | carry |
| 18 | per-day felt valence `day_felt[YYYY-MM-DD]`: seeded 0 on any nudge; accumulates `dv` clamped to [-1,1] only when `source` not in `REFLECTIVE_SOURCES`; pruned to 14 days | 14 | mood.py:490-498; reachy_common.py:32-33 | comment: "REFLECTIVE-SOURCE FIREWALL ... LIVE since 2026-06-30 ... a confabulated regret stamps every moment admitted today" | carry |
| 19 | `REFLECTIVE_SOURCES` | loom, reverie, replay, preoccupation, belief, contradiction, reflection | reachy_common.py:32-33 | comment: "'reflection' = an IV NOTE minted on a reflective-carrier wake (act-shapes NOTE-source guard, 2026-07-02)" | carry |
| 20 | `day_dv(date)`: `day_felt[day]` clamped if present; else 0.0 for a past day; else for today `clamp((valence - clamp(valence_baseline)) / 0.4, -1, 1)`; rounded 3 | 0.4 | mood.py:314-341 | comment: "NEVER use today's valence for a past date" | carry |
| 21 | rebalance offset clamp `OFFSET_MIN, OFFSET_MAX` from the model's `valence_baseline_offset`; `why` truncated to 80 chars | -0.45, 0.15; 80 | mood.py:47, 1071-1072 | reason not recorded | carry |
| 22 | rebalance prompt asks for bare JSON `{valence_baseline_offset: -0.45..0.15, why: <=12 words}` judging "the day's OVERALL emotional texture so far"; inputs: today's log tail 40 lines, names seen within 16 h, today's last 6 nudges, the weather line | prompt | mood.py:1051-1061, 1010-1040 | comment: "only TODAY's ... the same leak becoming.py filters out" | carry the contract; re-derive the inputs from the store |
| 23 | day offset set (not added) by Becoming: `day_offset_v` clamped to `DAY_OFFSET_V_RANGE`, `day_offset_a` to `DAY_OFFSET_A_RANGE`; reason 80 chars; also sets `why` | (-0.20, 0.12), (-0.22, 0.12) | mood.py:43-44, 1091-1093, 1100-1105; caller becoming.py:340, 364-365 | comment on line 44: "the 'introspective last night -> less energized today' layer (an ENERGY/arousal carry-over the intra-day rebalance never had)" | carry |
| 24 | fresh state: valence `BASE_V`, arousal `circadian(now)`, offsets 0, `empty_since` now if nobody present | init | mood.py:610-630 | design | carry |
| 25 | model health alert after `MODEL_ALERT_THRESHOLD` consecutive failures; 14-day window, 20 stored timestamps | 3, 14, 20 | reachy_common.py:207-209, 221-256 | comment: "shouts ONCE per sustained outage" | re-derive: the rewrite's model calls carry tier and priority instead |

### 1.2 Presence and event nudges

| # | rule or constant | value | source | reason | port note |
|---|---|---|---|---|---|
| 26 | preset nudges (dv, da): arrival, arrival_warm, arrival_cool, unknown, departure | (0.12, 0.18), (0.20, 0.22), (0.0, 0.10), (0.0, 0.15), (0.0, -0.08) | mood.py:56-62 | comment: "C1: a warm/familiar face arriving brightens more"; "the SINGLE source of truth ... presence.py no longer hardcodes them" | carry |
| 27 | preset selection by C1 warmth: `arrival_warm` if warmth >= 0.3, `arrival_cool` if <= -0.1, else `arrival`; paired episodes affectionate 0.4, happy 0.3, focused 0.3, unknown -> surprised 0.4 | 0.3, -0.1 | service/app/presence.py:1883, 1899-1900 (outside scope files) | reason not recorded | carry into the perception-to-mind event |
| 28 | departure detected in tick as a known identity in `presence_prev` missing now; unknown tracks excluded; nudge `N_DEPARTURE`, reason "the room's quiet now" if nobody left, else "someone headed out"; source `tick` | rule | mood.py:872-879 | docstring: unknown track ids "churn ... would otherwise read as a spurious departure" | carry |
| 29 | `presence_prev` stored as the sorted set of known names each tick | rule | mood.py:879 | design | carry |

### 1.3 Emotion episodes

| # | rule or constant | value | source | reason | port note |
|---|---|---|---|---|---|
| 30 | `EMOTION_TAGS` closed set of 11 | happy, sad, surprised, curious, thinking, confused, excited, affectionate, sleepy, focused, angry | mood.py:71-72 | comment: "internal vocabulary == the output's closed set" | carry |
| 31 | episode build: `new = clamp(cur + clamp(i,0,1) * (1 - cur), 0, 1)`; nuance truncated 80 chars, keeps old nuance if none; `source` default "system" | formula | mood.py:688-697 | docstring: "diminishing-returns build (re-firing deepens but saturates)" | carry |
| 32 | per-source half-lives `EPISODE_HL_BY_SOURCE`: presence 10, object 12, ritual 12, curiosity 30, goals 35, manual 30, appraise 40, replay 20; default `EPISODE_HL_MIN` 45; lookup exact source, then prefix before ':' | table | mood.py:73, 85-94, 96-102 | per-key comments (e.g. "arrival spike — bright welcome, dominant ~10 min, gone ~25"); history doc dates per-source decay 2026-06-04 | carry |
| 33 | episode decay toward 0 at its own half-life; deleted below `EPISODE_FLOOR` | 0.08 | mood.py:74, 457-463 | reason not recorded | carry |
| 34 | dominant episode: highest intensity at or above `EPISODE_DOMINANT`, ties by intensity | 0.20 | mood.py:75, 269-277 | reason not recorded | carry |
| 35 | `suggested_emotion` = dominant tag or "" | rule | mood.py:595-596 | design | carry |

### 1.4 Boredom and frustration

| # | rule or constant | value | source | reason | port note |
|---|---|---|---|---|---|
| 36 | `bored = ramp(idle_min, BORED_AFTER_MIN, BORED_FULL_MIN)`; `frustration = ramp(idle_min, BORED_FULL_MIN, FRUST_FULL_MIN)`; both 0 when `local_hour >= 21 or < 6`; ramp is 0 below lo, 1 above hi, linear between | 75, 210, 420 min | mood.py:123-125, 351-355, 919-924 | comment: "UNRELIEVED restlessness ramps into FRUSTRATION over [BORED_FULL_MIN, here] (~3.5h more)" | carry |
| 37 | baseline pulls `BORED_V_PULL`, `BORED_A_RISE`, `FRUST_V_PULL`, `FRUST_A_RISE` | -0.10, +0.06, -0.18, +0.18 | mood.py:129-132, 307-308, 345-346 | comment: "Restlessness is an ACTIVATED state ... nudges valence mildly down but arousal UP ... never decaying into sadness" | carry |
| 38 | frustration episode: when `frust > 0.05`, raise `angry` at `clamp(frust * FRUST_EPISODE_K, 0.12, 0.7)`, nuance "wound up, nothing's landing", source `appraise:frustrated`; else if `bored >= BORED_LABEL_MIN`, `why` = "nothing's pulling at me" | 0.05, 0.55, 0.12, 0.7, 0.30 | mood.py:133-134, 929-933 | comment: "restless -> frustrated, not sad" | carry |
| 39 | `last_engaged_at` reset when arrived, departed, track changed, or `_engaged_recently`; seeded to now on first tick | rule | mood.py:868, 917-918 | comment: "fresh state isn't instantly 'bored'" | carry |
| 40 | `_engaged_recently`: any episode whose source is not `appraise*`, boredom, tick, system and is fresher than `ENGAGE_FRESH_S`; or any of the last 8 nudges with source not in tick, boredom, system, "" and fresher than `ENGAGE_FRESH_S` | 1500 s, last 8 | mood.py:135, 835-851 | docstring: "Appraise/boredom/tick sources DON'T count (they're the absence of engagement)" | carry |
| 41 | `mark-engaged` op resets `last_engaged_at` with no other side effect | rule | mood.py:994-1005 | docstring: "boredom (which only resets on emitting events) would never be relieved by the quiet self-directed work it triggers" | carry as a brain tool |

### 1.5 Standing appraisal (one episode per tick, first match wins)

| # | rule or constant | value | source | reason | port note |
|---|---|---|---|---|---|
| 42 | cool known person present (people.json warmth < 0.0) -> `focused` 0.2, "a little reserved around {display}", `appraise:cool` | 0.0, 0.2 | mood.py:795-798 | design | carry |
| 43 | anyone present and focus goal active with `last_progressed` under 2.0 days -> `focused` 0.2, "deep in {title}", `appraise:goal` | 2.0 d, 0.2 | mood.py:800-801 | design | carry |
| 44 | focus goal `last_progressed` >= `GOAL_STALL_DAYS` -> `confused` 0.2, "stuck on {title}", `appraise:goalstall` | 4.0 d, 0.2 | mood.py:780, 803-804 | reason not recorded | carry |
| 45 | anyone present and minutes since `last_engaged_at` > `IGNORED_AFTER_MIN` -> `sad` 0.16, "here together, but quiet", `appraise:ignored` | 45 min, 0.16 | mood.py:781, 806-807 | design doc A1: "a social signal about connection, distinct from understimulation" | carry |
| 46 | nobody present and `empty_since` older than 2.0 h: for each person with `cadence_days > 0`, warmth > 0.3, last seen older than `1.5 * cadence_days` days, skipping names whose `identity_states` is present or uncertain -> `sad` 0.2, "miss {display}", `appraise:absence` | 2.0 h, 0.3, 1.5x | mood.py:811-824 | comment: "Tri-state guard (Tier-1) ... the 'sad — miss Ryan' -while-he-was-visible pathology" (history doc dates it 2026-06-09) | carry |
| 47 | same alone branch, no missed regular, `hour >= 21 or < 6` -> `sleepy` 0.18, "winding down in the quiet", `appraise:night` | 0.18 | mood.py:825-827 | design | carry |
| 48 | `curiosities.json.top_salience >= 0.6` -> `curious` 0.16, "still wondering: {question[:40]}" or "a question on my mind", `appraise:curiosity` | 0.6, 0.16, 40 | mood.py:829-832 | design | carry |

### 1.6 Perception appraisal: objects and music

| # | rule or constant | value | source | reason | port note |
|---|---|---|---|---|---|
| 49 | `room_now.json` trusted only if `now - ts <= ROOM_NOW_FRESH_S`; otherwise objects = None (novelty not trusted this tick) | 360 s | mood.py:145, 385-396 | docstring: "camera off" | re-derive against the perception socket |
| 50 | music now-playing: last parseable line of `music_log.jsonl` with `at` within `MUSIC_FRESH_S`; undated line treated as current; track key `artist|title` | 1500 s | mood.py:140, 357-383 | design | re-derive from the integration ledger |
| 51 | music nudge on track change: `charge = taste.resolve(label)`; if `abs(charge) >= MUSIC_MIN_CHARGE`, nudge `(charge * MUSIC_V_GAIN, charge * MUSIC_A_GAIN)`, reason "into {label}" or "put off by {label}", source `music`; `last_track` updated regardless | 0.12, 0.40, 0.12 | mood.py:137-139, 884-893 | comment: "ONE gentle valence impulse per liked/disliked track change (The Smile +0.20 -> +0.08; a -0.6 dislike -> -0.24)" | carry |
| 52 | object appraisal on a class newly in `room_now.objects` vs `last_objects`; first observation only seeds; skip if `abs(charge) < OBJECT_MIN_CHARGE` or last reaction to that class within `OBJECT_COOLDOWN_S`; episode tag affectionate if charge >= 0.6 else happy (positive), confused (negative), intensity `clamp(abs(charge) * 0.5, 0.12, 0.5)`, source `object`; nudge `(charge * OBJECT_V_GAIN, 0)`; `object_seen_at` pruned past `2 * OBJECT_COOLDOWN_S` | 0.30, 3600 s, 0.6, 0.5, 0.12, 0.5, 0.18 | mood.py:142-144, 896-914 | comment: "don't re-react to the same class more than ~1x/hour"; "first observation just sets a baseline (no startup burst)" | carry |
| 53 | `interest_charge(text, kinds)` = `(taste.resolve(text), normalized key)`; kinds are ignored; 0.0 if taste unavailable | rule | reachy_common.py:418-426 | comment: "now resolves via the unified TASTE store (taste overhaul 2026-06-22)" | carry as one function; drop the kinds argument |

### 1.7 Association ledger and dislike capture

| # | rule or constant | value | source | reason | port note |
|---|---|---|---|---|---|
| 54 | co-occurrence imprint each tick: `vb = clamp(valence_baseline)`, `dev = valence - vb`; imprint iff `abs(dev) >= ASSOC_V_BAND` and not (`dev < 0` and `bored >= 0.4`); `imp = clamp(dev / 0.4, -1, 1)` | 0.18, 0.4, 0.4 | mood.py:147, 946-949 | comment: "a deep bored+frust day computes vb past V_FLOOR ... teaching a spurious LIKE"; "boredom shouldn't teach dislikes of the furniture" | drop with the ledger (see 56) |
| 55 | causal attribution: targets are present objects (kind object) and the current track's artist (kind music) whose `taste.resolve` charge is nonzero, same sign as `dev`, and `abs >= OBJECT_MIN_CHARGE`; no cause means no imprint; no `taste.note` here | rule | mood.py:950-973 | comment: "PM1: credit ONLY the causal thing(s). The old diffuse AMBIENT fallback ... was the furniture-noise root — deleted"; "NO taste.note here (2026-06-22, Ryan) — co-occurrence presence is not a feeling" | drop with the ledger |
| 56 | `_imprint_assoc`: decay `ema` toward 0 over `ASSOC_DECAY_DAYS` since `last`, then `ema += ASSOC_STEP * (imp - ema)`, clamp [-1,1]; `n += 1`; `kind`, `last` updated | 30 d, 0.04 | mood.py:148-149, 414-431 | comment: "decay-on-write (P0 truth-fix) ... the furniture forever-climb fix" | drop: `taste.py:433-438` says the ledger is "kept only for the legacy view" since 2026-06-22 |
| 57 | dislike capture on `emotion` op: tag in {sad, angry, confused}, intensity >= `_CAPTURE_MIN_INTENSITY`, nuance names (whole word, underscore to space, label >= 3 chars) a present object or the current track's artist or full label; `imp = -clamp(intensity, 0.25, 0.6)`; imprints the ledger with `src: episode` and calls `taste.note(key, kind, imp, "episode")` for non-person kinds | 0.25, 0.6, 3 | mood.py:705-743, 761 | build note `dislike-capture-design-2026-06-10.md:57-60`; comment: "positive episodes don't capture (the positive path already works through valence)" | carry the taste write; drop the ledger write |

### 1.8 Stance vector

| # | rule or constant | value | source | reason | port note |
|---|---|---|---|---|---|
| 58 | `base_a0 = circadian(hour) + day_offset_a`; `arousal_core = arousal - BORED_A_RISE*bored - FRUST_A_RISE*frust`; `readiness = clamp((arousal_core - base_a0) / READINESS_SCALE, -1, 1)` | 0.35 | mood.py:506, 561-567 | spec `mood-rework-affective-stance-SPEC-2026-06-22.md:83-85`; comment: steady-state readiness "settles slightly NEGATIVE (~-0.14 worst case)" above the arousal ceiling, "accepted" | carry, including the documented error |
| 59 | `approach = clamp((valence - BASE_V) / VAL_SCALE, -1, 1)` (deviation from `BASE_V`, not from the layered baseline) | 0.30 | mood.py:507, 568 | spec line 93: "VAL_SCALE ≈ 0.30" | carry |
| 60 | `warmth = clamp(0.5 + 0.5*approach, 0, 1)`; `talk = clamp(0.5 + 0.5*(0.6*readiness + 0.4*approach), 0, 1)` | 0.6, 0.4 | mood.py:569-570 | reason not recorded | carry |
| 61 | episode override: `blend = min(1, intensity / STANCE_FULL_INTENSITY)`; for each dim the tag sets, `vec[dim] += blend * (target - vec[dim])` | 0.6 | mood.py:508, 572-577 | comment: "own constant; NOT prosody's" | carry |
| 62 | `STANCE_DELTA` targets: excited {r .8, w .9, t .9}; happy {r .3, w .85, t .7}; affectionate {a .7, w .95, t .6}; curious {a .3, t .6}; surprised {r .7, t .6}; thinking {t .3}; focused {t .2}; confused {t .3}; sad {w .1, t .15}; angry {r .6, w 0, t .3}; sleepy {r -.7, t .2} (r readiness, a approach, w warmth, t talk) | table | mood.py:513-525 | comment: "`sad` lowers warmth/talk but NEVER mutes readiness, per the locked Decision 3" (2026-06-22) | carry |
| 63 | bands: readiness and approach low if `<= -0.33`, high if `>= 0.33`; warmth and talk low if `<= 0.40`, high if `>= 0.60` | 0.33, 0.40, 0.60 | mood.py:509-510, 528-533 | spec line 108 | carry |
| 64 | stance line: readiness high "Keyed up — say what you notice; don't sit on it", low "Low energy — be sparse; a line or nothing, and don't perform"; warmth high "Warm — lead with it, openly", low "Guarded — keep your distance; don't volunteer warmth you don't feel"; joined by " · "; empty at rest | text | mood.py:536-550 | comment: "Imperative, NOT permission (Ryan 2026-06-22, 'too soft')" | carry |
| 65 | consumer staleness: inner voice treats stance as neutral (readiness 0, warmth 0.5, talk 0.5) if `mood.json.ts` older than `_MOOD_STALE_S` | 22 min | inner_voice.py:1802-1820 | comment: "a wedged/stopped mood tick can only fall back to behaviour-neutral" | re-derive: in-process store makes this a scheduler health rule |

### 1.9 Label grid and mood line

| # | rule or constant | value | source | reason | port note |
|---|---|---|---|---|---|
| 66 | `NIGHT_AROUSAL`: `a < 0.22` -> label drowsy (v >= -0.10) or weary, energy "winding down", lean sleepy | 0.22, -0.10 | mood.py:46, 248-249 | reason not recorded | carry |
| 67 | energy: quiet `a < 0.34`, lively `a > 0.62`, else moderate; band: warm `v >= 0.15`, neutral `v >= -0.10`, else negative | 0.34, 0.62, 0.15, -0.10 | mood.py:250-251 | reason not recorded ("label grid (spec §8)") | carry |
| 68 | restless label when `bored >= BORED_LABEL_MIN and a <= 0.72 and v < 0.30`, lean thinking | 0.30, 0.72, 0.30 | mood.py:252-253 | docstring: "a core-affect LABEL, not a 12th emotion tag" | carry |
| 69 | grid: lively {warm bright [excited, happy]; neutral alert [curious, surprised]; negative angry [angry]}; moderate {warm content [happy, affectionate]; neutral steady [curious]; negative irritable [angry]}; quiet {warm mellow [affectionate]; neutral subdued [thinking]; negative sullen [sad]} | table | mood.py:254-267 | comment: "activated + unpleasant -> anger"; "deactivated + unpleasant -> sadness" | carry |
| 70 | mood line: with a dominant episode, "Mood: {tag}" + " — {nuance}" + " ({label} underneath)" if label differs and `abs(v - BASE_V) > 0.12`; else "Mood: {label}, energy {energy}" + " — {why}" + " (leaning {lean[0]})" if `abs(v - BASE_V) > 0.3 or a > 0.75 or a < NIGHT_AROUSAL` | 0.12, 0.3, 0.75 | mood.py:279-297 | reason not recorded | carry |
| 71 | `mood_history.jsonl` row per tick: ts, v, a, label, bored, r (readiness), drives | shape | mood.py:981-991 | comment: "console-v2 M3 ... ~96/day; rotated by the nightly rhythm job" | re-derive as a store table |

---

## 2. Soma (`workspace-engines/scripts/soma.py`)

Owns `soma.json` (locked by `soma.lock`, `soma.py:43-44`); sole writer.
Reads `robot_intent.json` (written by the console start/stop route,
`soma.py:45`), `room_now.json`, `presence_samples.jsonl`, `vision_knobs.json`
(`soma.py:46-48`), probes `CORTEX_BASE_URL` health (default
`http://10.0.0.26:18800/v1`, `soma.py:51`), runs `/usr/sbin/sysctl`
(`soma.py:276`) and `os.statvfs(WORKSPACE)` (`soma.py:289`). Writes beats via
`moments.admit(text, mood.day_dv(), cues=[soma, name, kind], source="soma")`
(`soma.py:481`). Knob `soma_enabled` (default False, `soma.py:72-76, 477`)
gates admission only; the default branch runs the state machine and writes
`soma.json` but admits nothing.

| # | rule or constant | value | source | reason | port note |
|---|---|---|---|---|---|
| 72 | `VITALS` order and precedence | sight, room-sense, mind, memory-pressure, disk | soma.py:68 | spec `soma-interoception-SPEC-2026-07-03.md:28`: "The 5 vitals ... No more in v1" (Ryan, 2026-07-03) | carry the set; re-derive every reader |
| 73 | `SIGHT_DARK_S` | 1800 s | soma.py:54, 222 | spec §6: "30 min continuous; robot reboots + prompt deploy relaunches don't beat" | carry |
| 74 | `INTENT_OFF_MAX_S`: a stale intended-off reads effective on | 86400 s | soma.py:55, 181 | spec §6: "stale-off bound (unanimous pass-1); override persists ONCE" | carry |
| 75 | `ROOM_HEARTBEAT_S`: `room_now.ts` older -> "daemon dead" | 360 s | soma.py:56, 239 | spec §6: "the self_block.py:5 staleness convention" | re-derive against the perception socket |
| 76 | `ROOM_STALE_S`: samples last ts older -> "sampling frozen"; daemon-dead dominates | 1800 s | soma.py:57, 241-247 | spec §6: "3x the samples writer's hard 600s throttle" | re-derive |
| 77 | `MIND_SLOW_S`, `MIND_TIMEOUT_S`: GET health, non-200 or exception -> bad "unreachable"; RTT > slow -> bad "slow" | 5.0 s, 6.0 s | soma.py:58-59, 253-266 | spec §6: "socket-level timeout" | re-derive: cortex is the GX10 itself in the rewrite |
| 78 | `MEM_PRESSURE_LEVEL`: `kern.memorystatus_vm_pressure_level >= 2` -> bad; sysctl failure -> unknown | 2 | soma.py:60, 276-283 | comment: "absolute vm.swapusage is the WRONG signal on Apple Silicon"; "ABSOLUTE path ... lacks /usr/sbin (live 07-03)" | re-derive: macOS only; Linux needs a PSI or free-memory reader |
| 79 | `DISK_MIN_GB`: free GB under workspace < 10 -> bad; statvfs failure -> unknown | 10 | soma.py:61, 289-295 | spec §6: "one runaway-log week (baseline 132-142GB)" | re-derive the floor for the GX10 disk |
| 80 | hysteresis: off reading -> status off immediately, streaks zeroed; an off status re-evaluates as unknown; unknown reading zeroes both streaks and returns unknown; bad: `streak_good = 0`, `streak_bad += 1`, sight degrades immediately, others degrade at `BAD_TICKS`; ok: `streak_bad = 0`, `streak_good += 1`, ok at `GOOD_TICKS` | 3 in, 2 out | soma.py:62-63, 314-341 | spec §6: "≈30 min in / ≈20 min out"; comment: "unknown never advances streak_good" | carry |
| 81 | anesthesia reset: tick gap > `TICK_GAP_MAX_S` sets every vital to unknown, `since_ts = now`, streaks 0, `pending` and `owed_degrade_ts` None; `last_beat` and `intent_seen` survive | 1500 s | soma.py:64, 573-577 | comment: "owed surviving a gap would fabricate the very persistence the gap guard forbids (A-F3)" | carry |
| 82 | `REBOUND_S` refractory: a degrade within this of the last recovery beat sets `owed_degrade_ts` once and admits nothing; expiry measured from `last_beat.ts + REBOUND_S`, fires only while status is confirmed degraded and `last_beat.kind == recovered`; one shot | 14400 s | soma.py:65, 430-441, 455-462 | spec §6: "flap shaping; one-shot owed keeps sustained faults felt exactly once"; comment: "NOT from suppression time (which would silence a fault up to 2×REBOUND)" | carry |
| 83 | `SOMA_STALE_S` consumer freshness: a `Body:` line is rendered only if `soma.json.updated` is within this; the consumer hardcodes 1500 rather than importing the constant | 1500 s | soma.py:66; consumer brain/reachyd/context/self_block.py:215 (soma.py:637 is the debug `show` only) | spec §6: "consumer-side freshness gate" | carry as one constant |
| 84 | effective intent: no file or unparseable -> on; `intended == off` and `now - ts > INTENT_OFF_MAX_S` -> on with override; unparseable off ts -> stale; `anchor_ts` advances only on an observed entry into effective-on (prev != on or no anchor); the override writes `intended: on` so later stale ticks do not re-anchor | rule | soma.py:167-198 | comment: "A-F9: a per-tick re-anchor pins EFF_DARK at ~0 forever = the silent-blindness class this feature exists to kill" | carry |
| 85 | sight reading: off if effective intent off; unknown if `room_now` unreadable; `eff_dark = max(0, min(camera_dark_s, now - anchor_ts))`; ok only if `camera_ok is True`; bad if `eff_dark >= SIGHT_DARK_S`; else unknown | three-band | soma.py:202-224 | docstring: "an EFF_DARK-only read would fabricate a false recovery over a dark camera at the 03:45 kickstart" (plan-review F1) | carry |
| 86 | transition detection against the stored status: entry into degraded -> degraded; degraded->ok -> recovered with duration; unknown->ok with `last_beat.kind == degraded` -> recovered durationless | rule | soma.py:344-354 | design | carry |
| 87 | `since_ts` advances only when leaving ok or off into a non-ok status, and again after a recovery beat renders (ok re-anchor after the beat) | rule | soma.py:593-594, 623-624 | comment: "a recovery beat must render the OUTAGE length, so the ok-episode since_ts is advanced AFTER the beat renders" | carry |
| 88 | off status clears `owed_degrade_ts`, `pending`, streaks, `last_beat`, `line` | rule | soma.py:597-603 | §2c table row "->off (sight power-down): CLEAR" | carry |
| 89 | quiet hours (canonical `is_quiet`): transitions park; a parked degrade is `{degraded, since_ts}`; a recovery clears owed unconditionally, cancels a never-felt parked degrade, parks `{recovered, since_ts}` if the last beat was a degrade; owed expiry not evaluated | rule | soma.py:385-400, 605-612 | §2c tables (spec, "NORMATIVE") | carry |
| 90 | non-quiet admission arbitration: `drain_pending or transition or owed_expiry`, at most one beat per vital per tick | rule | soma.py:617-619 | comment: "plan-review F3 ... mutually exclusive" | carry |
| 91 | drain: status unknown -> hold; any other status consumes pending; off -> clear; degraded pending with degraded status -> degrade event through the refractory; recovered pending with ok status -> recovered durationless; mismatch -> cancel | rule | soma.py:403-427 | comment: "a {dur} render would claim the QUIET-WINDOW length as darkness ... a spoken lie" (code-review 1 F1) | carry |
| 92 | admit pipeline: owed_expire admits degraded, sets `last_beat`, clears owed; degraded with `last_beat.kind == degraded` -> no duplicate; degraded within `REBOUND_S` of a recovered beat -> set owed once; else admit; recovered clears owed and admits only if `last_beat.kind == degraded` (arc symmetry) | rule | soma.py:444-471 | comment: "the suppressed degrade was never felt -> no recovery beat" | carry |
| 93 | beat text templates per vital and kind, with `_coarse` durations ("under a minute" < 90 s; 5-minute rounding < 1 h; half-hour buckets < 1 d; half-day buckets) and durationless spanning recoveries | text | soma.py:496-549 | spec §3: "every template must be TRUE under its exact trigger as a claim about the SELF" | carry |
| 94 | `line` (the current-status Body line) present iff status degraded, rendered from the degraded template | rule | soma.py:626 | comment: "W2 contract" | carry |
| 95 | tick outer guard prints one line on any exception and returns 1 | rule | soma.py:553-561 | comment: "never traceback-spam stderr (the 6.2GB lesson)" | re-derive as the scheduler's crash isolation |
| 96 | `soma.json` version | 3 | soma.py:87, 98 | design | re-derive as a store table |

---

## 3. Drives (`workspace-engines/scripts/drives.py`)

Owns no state. Pure reads of `recent_utterances.jsonl` (last 8 KB),
`presence_samples.jsonl` (last 64 KB), `mood.json.last_engaged_at`,
`curiosities.json`, `goals.json`, and `mood_history.jsonl` (last 1 MB) for
`chronic()` (`drives.py:78, 98, 120, 129, 135, 165`). Env overrides:
`DRIVE_SOCIAL_FULL_MIN`, `DRIVE_COMPETENCE_FULL_DAYS` (`drives.py:35, 39`);
default branch uses the literals below. Snapshotted into `mood.json.drives`
each mood tick for display only (`mood.py:853-861`).

| # | rule or constant | value | source | reason | port note |
|---|---|---|---|---|---|
| 97 | three drives, none suppressing: social, restless, competence | set | drives.py:150-154 | docstring: "There is NO 'rest' drive (removed 2026-06-14, Ryan: 'restless drives action; I don't want a rest drive that suppresses it')"; "`restless` was named `stimulation` until 2026-06-14" | carry |
| 98 | `SOCIAL_FULL_MIN` | 120 min | drives.py:35, 114 | commit `a81f083` 2026-06-12: "Ryan: 15-min/4-h cycles too slow"; spec 03 line 88: "was 240" | carry |
| 99 | `SOCIAL_ABSENT_RATE`, `SOCIAL_DEEPFOCUS_RATE`; present-and-free 1.0; quiet hours 0 | 0.5, 0.25 | drives.py:36-37, 106-109 | commit `f0d578d` 2026-06-23 "Connection respects deep-focus (Ryan)"; comment: "busy ≠ neglecting ... ≈4h absorbed silence -> ~0.5" | carry |
| 100 | `social_level`: start = max(last exchange ts, now - 12 h); walk presence samples from `start - 660` s sorted by ts, each interval `dt = min(minutes, 30)` weighted by the previous sample's state (rate applies only if `not quiet(prev_ts)` and a state has been seen); rows without `deep_focus` read as full rate; `min(1, acc / SOCIAL_FULL_MIN)` | 12 h, 660 s, 30 min cap | drives.py:93-114 | design | carry |
| 101 | `last_exchange_ts`: last row of `recent_utterances.jsonl` with a numeric ts, else 0 | rule | drives.py:77-82 | design | carry |
| 102 | `restless_level = ramp((now - last_engaged_at)/60, 75, 210)`; 0 only if there is no `last_engaged_at`. **AMENDED 2026-10-16 (task 201): the quiet-hours condition is GONE from the need and NOTHING replaces it** -- the ramp runs whatever the hour, with no damper of any kind, because a need is a quantity and never a switch (`docs/architecture/personality.md` 5.2; RYAN-DECISIONS 83) and the night is held in the gate by `resting`, a refusal taken before the arithmetic. Rule 36's separate 21:00-06:00 zero in `mood.bored_frustration` is untouched, so "mirror mood.py's ramp" now means the two constants and not the night behaviour. The port is `mind/src/mind/drives.py`'s `restless_level` (the source column keeps the legacy repo's line numbers, per this file's conventions). | 75, 210 | drives.py:40-41, 117-123 | comment: "mirror mood.py's ramp"; the night zero removed 2026-10-16 by planning's ruling for task 201 -- a subtraction on a [0, 1] level is a cliff whose location is the subtraction (and a hard door above 0.3125, against the 0.6875 mull crossing `drives.VALUE_PER_RESTLESS` sets), and the slower night ramp is RYAN-DECISIONS 86, unruled | carry; share the constants with mood |
| 103 | `competence_level = min(1, days since latest of (last 5 `pursuit_log` ts per curiosity, goals `last_progressed` date) / COMPETENCE_FULL_DAYS)`; 0 if no timestamp | 1.5 d, last 5 | drives.py:39, 126-147 | comment: "3->1.5 (Ryan: 3d under-eager)" (2026-06-23); "a MISSING growth ledger must not fake a mid need" (spec 03 line 94: fix the 0.5 default) | carry |
| 104 | ramp: 0 at or below lo, 1 at or above hi, linear | formula | drives.py:85-90 | design | carry; same as `mood._ramp` |
| 105 | `chronic(days=7)`: time-weighted mean of each level over `mood_history.jsonl` rows in the window, weight = interval to next row capped 3600 s, last row 900 s | 7 d, 3600, 900 | drives.py:157-179 | docstring: "a daemon that's off overnight doesn't over/under-count" | carry as a store query |
| 106 | quiet hours canonical `is_quiet`: bounds from `vision_knobs.quiet_start/quiet_end` default 23..8; same-day window `qs <= h < qe`; wrap `h >= qs or h < qe`; `qs == qe` never quiet | 23, 8 | reachy_common.py:43-60 | comment: "some used the wrap-only form (TRUE 24/7 for a same-day window like 1-7 -> silently zeroed the social/restless drives)" (commit `1ebc791` 2026-06-22) | carry as the one `quiet_hours` |

Consumer wiring in the orchestrator (needed to reproduce `need_levels` in
route rule 129): lanes `social -> connection, restless -> stimulation,
competence -> growth` (`inner_voice.py:1694`); lane election floor 0.30, hold
until 0.25, steal margin 0.15, dwell 300 s, post-act cooldown discount over
`DRIVE_ACT_COOLDOWN_S` 1800 s, high band on 0.7 off 0.65
(`inner_voice.py:1644, 1695-1700, 1731-1792`). The route receives the raw
levels, not the discounted ones (`inner_voice.py:2793`).

---

## 4. Taste (`workspace-engines/scripts/taste.py`, `taste_verdicts.py`)

Owns `taste.json` (locked by `taste.lock`, `taste.py:29-30`). Writers by
source: `taste_verdicts.py:192` (verdict), `opinions.py:225` (opinion),
`mood.py:739` (episode), `interests-update.py:490` (distill, nightly),
`taste.note_concept` from becoming (concept). No live writer uses source
`tick` or `seed`. The verdict miner owns `taste_verdicts.json` (cursor) and
`taste_verdict_shadow.jsonl` (`taste_verdicts.py:37-38`), reads
`room_now.json` and the reachyd `sessions.db` turns table read-only
(`taste_verdicts.py:39-40, 146-147`), model `qwen` via `call_model_json`
(`taste_verdicts.py:43, 112`).

| # | rule or constant | value | source | reason | port note |
|---|---|---|---|---|---|
| 107 | `SRC_CONF` per source | verdict 0.6, opinion 0.7, episode 0.3, distill 0.4, tick 0.02, seed 0.5 | taste.py:34 | spec `taste-systems-overhaul-SPEC-2026-06-22.md:99` | carry the four earned; drop tick and seed (no writer) |
| 108 | `EARNED` sources ratchet conf: `conf = min(1, conf + rate*(1 - conf))`; tick and seed are set-once floors `max(conf, rate)` | set | taste.py:35, 84-91 | docstring: "furniture can never ratchet past τ_pos no matter how many times it's seen (M1)" | carry |
| 109 | `CHARGE_STEP` per source; unknown source 0.04 | verdict 0.5, opinion 0.5, episode 0.34, distill 0.5, tick 0.04, seed 0.5 | taste.py:37, 110 | comment: "a voiced verdict / opinion moves the feeling decisively; a tick barely nudges it" | carry |
| 110 | `note()`: charge decays toward 0 over `CHARGE_HL_D` since `last`, then `charge = clamp(ch + step*(imp - ch), -1, 1)`; `n += 1`; `last`, `kind`, `label` updated; keywords unioned; `src` kept as the highest-conf-class source; `opinion_ref` for opinion with turn id; `evidence` last 8 turn ids for verdict and opinion, deduped | 21 d, 8 | taste.py:38, 95-130 | comment: "use-it-or-lose-it + EMA"; "a resurfaced id mustn't fill the 8-slot receipt buffer" | carry |
| 111 | key normalization: lowercase, non-alphanumerics to spaces, trimmed | rule | taste.py:80-81; reachy_common.py:414-416 | design | carry as the one `slug` |
| 112 | `TAU_POS`, `TAU_NEG`: `_gated(row)` = charge if (charge >= 0 and conf >= 0.35) or (charge < 0 and conf >= 0.55) else 0 | 0.35, 0.55 | taste.py:41-42, 176-181 | spec line 106: "negatives need more confidence to suppress — Decision 3" (2026-06-22) | carry |
| 113 | `resolve(key, exclude_kinds)`: strongest-magnitude gated charge over all matches; concepts never matched here; 0.0 on any error | rule | taste.py:184-198 | docstring: "a high-charge but low-conf furniture row can't SHADOW a real interest of the same name" | carry |
| 114 | `_matches`: candidates = target key plus normalized keywords; match if either contains the other, or any word of length >= 4 of one appears whole in the other | 4 | taste.py:148-173 | comment: "NB no exact-key early-return" | carry |
| 115 | `lookup(key)`: gated matches preferred, else all; max by abs charge | rule | taste.py:201-211 | design | carry |
| 116 | concept rows namespaced `concept::`; conf = `min(1, K_CONCEPT * distinct nights)`; charge = mean felt of the last 12 receipts; nights monotonic union; receipts deduped by moment id; `src: distill`; `last_receipt` and `last_decay` = last night | 0.15, 12 | taste.py:60-61, 215-251 | comment: "2->0.30 (<τ_pos), 3->0.45 (≥τ_pos, first to clear, D3)" | carry |
| 117 | `CONCEPT_RECOG_FLOOR`: candidates offered to the appraiser are concepts with conf >= this, top k by conf | 0.25, k=3 | taste.py:62, 309-319 | comment: "data before effect" | carry |
| 118 | concept decay and prune (nightly): `charge *= 0.5^(elapsed_days / CONCEPT_HL_D)` since `last_decay`; prune if `abs(charge) < CONCEPT_PRUNE_FLOOR` and days since `last_receipt >= CONCEPT_PRUNE_DAYS`; conf untouched | 21 d, 0.05, 60 d | taste.py:63-66, 264-292 | docstring: "the self stops asserting a feeling it no longer lives" (commit `a3811e1` 2026-06-22) | carry |
| 119 | `resolve_concept(id)` = gated charge of that row; `top_standing()` = max positive gated `class: standing` label; `gated_themes()` = gated `class: theme` rows | rule | taste.py:300-351 | comment: "a negative standing disposition never directs a 'go do' wake" | carry |
| 120 | self-block line: non-concept rows gated and `abs(charge) >= 0.1`, sorted by abs charge; likes first up to `TASTE_BLOCK_MAX`, dislikes fill the remainder; "Taste: you're drawn to A, B · you're cool on C"; concept line "Kinds of moments you've come to feel — drawn to: ...; uneasy in: ..." limit 4; both precomputed on every save | 0.1, 5, 4 | taste.py:43, 73-77, 377-422 | comment: "TRUNCATE before guarding ... so a 0-budget neg slice can't ship a dangling 'uneasy in: '" | carry |
| 121 | migrate (one shot): signed `interests.json` rows land at `src: distill`, conf `max(conf, 0.4)`; `affect_assoc.json` deliberately not imported | rule | taste.py:426-458 | comment: "NB: the affect_assoc CO-OCCURRENCE ledger is deliberately NOT imported (2026-06-22, Ryan) ... every frequent object (bowl, teapot, a PHANTOM wall_clock) drifts to +0.9" | drop after a one-time data migration |
| 122 | verdict miner: only `role = assistant` turns with id > cursor, limit 50; skip `meta.was_silent`; text = `meta.spoken` when the key is present (even ""), else the legacy `text` column; strip all `[EMOTION..]`/`[LOOK..]` tags and `STAY_SILENT`/`SAY:`; skip if fewer than 4 chars | 50, 4 | taste_verdicts.py:44-52, 146-147, 165-175 | docstring M2: "reads VOICED speech ONLY ... the `text` column holds the private inner-voice monologue" | carry against the turn ledger |
| 123 | candidates: `room_now.objects` plus all non-person taste labels, deduped, first 40 | 40 | taste_verdicts.py:55-76 | docstring M3: "a CONSTRAINED target resolver" | carry |
| 124 | classify prompt returns `{target: candidate or null, polarity: 1/-1/0, sincere: bool}`; drop if target null, polarity 0/None, not sincere, or target is in the primed set parsed from the current self-block line; never mint a `person` kind; else `taste.note(target, kind or "topic", polarity * VERDICT_MAG, "verdict", turn_id)` | 0.7 | taste_verdicts.py:42, 98-108, 180-195 | docstring M4: "NEVER mints a `person` target"; S2: "self-prime guard ... no echo loop" | carry the contract; route the call through the model tier |
| 125 | a failed classify stops the scan without advancing the cursor; a dry run never advances it | rule | taste_verdicts.py:178-179, 199-200 | comment: "classify failed (LAN down) — DON'T advance past it" | carry |

---

## 5. Route (`workspace-engines/scripts/inner_voice_route.py`)

Pure. State lives in `inner_voice.json` (`inner_voice.py:36`), keys
`pressure`, `last_act_at`, `last_feel_at`, `last_tick_at`, `acts`, `feels`,
`notes`, `acts_today`, `acts_today_date`, `last_curiosity_create_at`,
`last_curiosity_decay_at`, `told_silent_at`, `intents`, `need_acted_at`,
`need_gains`, `mood_gain`, `taste_gain`, `affect_mult`
(`inner_voice_route.py:236-244, 422-425`; `inner_voice.py:2153, 2214`). The
durable intent side ledger is `iv_intents_durable.json`
(`inner_voice_route.py:139-142`). Inputs from the orchestrator: knobs in
`vision_knobs.json` (`pressure_mult_act`, `pressure_mult_need`,
`pressure_mult_mood`, all default 1.0 clamped 0..3; `deep_night_start/end`
default 2/6; `taste_dislike_suppress` default True) and IV knobs
`iv_addressed_recency_factor` 1.0, `iv_conversing_window_s` 10.0
(`inner_voice.py:445, 450, 1794-1827, 2109-2127, 1927`). Quiet hours are
the brief's canonical `is_quiet` (`inner_voice_brief.py:440`).

| # | rule or constant | value | source | reason | port note |
|---|---|---|---|---|---|
| 126 | pressure decay: `p *= 0.5^(dt / PRESSURE_HALFLIFE_S)`, entries below 0.05 dropped; `dt` from `last_tick_at` (0.0 is valid) | 300 s, 0.05 | inner_voice_route.py:32, 248-256 | comment: "NOT `or now` — 0.0 is falsy (the recurring init trap)" | carry |
| 127 | `add_pressure`: `p[drive] = min(PRESSURE_CAP, p + salience)`; salience 0 when `damp_pressure`; `BIND_BONUS` added on a bind, opportunity or directed bid | 20, 12 | inner_voice_route.py:35, 92, 259-262, 360-362; inner_voice.py:2789 | docstring: "a near-dup ... decay instead of ratcheting to an unbidden wake"; "a bind is novel by definition" | carry |
| 128 | `ESCALATE_PRESSURE` theta; `ACT_BID` when suggest is act | 14, 16 | inner_voice_route.py:33, 44, 384, 418 | build note `pressure-substrate-design-2026-06-13.md:54`; comment: "> θ, so a bare bid fires" | carry |
| 129 | act pressure `P = act_mult * (1 + g_affect) * max(0, bid + pressure - dampers.total)`; ready iff `P >= theta` | formula | inner_voice_route.py:416-418 | design doc Compulsions; comment: "never-alone-sufficient is STRUCTURAL — no drive ⇒ drive_net 0 ⇒ act_p 0" (2026-06-22) | carry |
| 130 | recency damper `W_RECENCY * clamp(1 - dt_act / ACT_RECOVER_S, 0, 1)`; multiplied by `addressed_recency_factor` when addressed_strong | 40, 600 s, factor 1.0 | inner_voice_route.py:45-46, 279-282 | comment: "≥ ACT_BID+PRESSURE_CAP, so a just-fired act is fully suppressed" (`af34e05` 2026-06-13) | carry |
| 131 | quiet damper `W_QUIET` when `quiet_hours and not addressed` (plain address lifts it) | 22 | inner_voice_route.py:47, 283, 380 | comment: "strong: only a near-maxed sustained pull overcomes it; addressed lifts it" | carry |
| 132 | told-silent damper `min(W, W * 0.5^(dt / TOLD_SILENT_HL_S))`, zeroed below 0.1, zero when addressed_strong; `told_silent_at` stamped by a regex over recent utterances (be quiet, not now, shut up, ...) | 26, 600 s | inner_voice_route.py:48-49, 284-290; inner_voice.py:2133-2157 | comment: "~10 min to fade, ~30 min to clear" | carry |
| 133 | conversing damper `W_CONVERSING` when a turn of either party is within `conversing_window_s` and the drive's lane is connection; not lifted by address | 20, 10 s | inner_voice_route.py:50, 54, 291, 376-377 | comment: "a lift fired the IV once per turn (the 'butting in' Ryan saw, 2026-06-23)" | carry |
| 134 | resting damper `W_RESTING * clamp(resting_depth, 0, 1)`; depth from `rest.json` when `enabled` and fresher than 90 s, else 0 | 22, 90 s | inner_voice_route.py:55, 292; inner_voice.py:2248-2260 | comment: "matches quiet (22) at full depth, deliberately ... never a veto" (`1127aba` 2026-07-07) | carry |
| 135 | `dampers.why` = the largest damper mapped to refractory, quiet_hours, told_silent, in_conversation, resting | rule | inner_voice_route.py:293-300 | design | carry |
| 136 | hard gates: `deep_night and not addressed_strong`; `live_call`; `private_moment and not addressed_strong`; feel gate `now - last_feel_at < FEEL_REFRACT_S` | 45 s; deep night 02..06 | inner_voice_route.py:34, 303-327; inner_voice.py:2109-2119 | docstring: "the daily act cap was REMOVED per Ryan (2026-06-13: 'I don't want a cap on acting')"; "MPI-3" for private_moment | carry |
| 137 | need gain: `need_drive = max(0, need_levels[lane] - NEED_GATE_FLOOR) * ramp`, ramp = `clamp((now - need_acted_at[lane]) / ACT_RECOVER_S, 0, 1)` or 1; `g_need = pressure_mult_need * G_NEED * need_drive`; lane from `LANE_OF_DRIVE` (social, care -> connection; restless, play, curiosity -> stimulation; calm -> none); growth has no lane | 0.30, 0.45 | inner_voice_route.py:69-70, 75-84, 395-400 | spec `affect-as-gain-no-hard-caps-SPEC-2026-06-22.md:139`: start "G_MOOD = 0.5, G_NEED = 0.4 ... A/B-vs-null"; code ships 0.45 with "A/B'd" | carry |
| 138 | mood gain `g_mood = pressure_mult_mood * G_MOOD * readiness` | 0.50 | inner_voice_route.py:71, 401 | comment: "calibrated for the note-pull regime (the bid case ≥θ already fires); see SPEC §8" | carry |
| 139 | taste gain `g_taste = K_TASTE * taste_signal`; signal = gated stored charge of the concept the appraiser named in `instantiates.id` times recognition conf, only if the id was offered this tick, class is situation, and a live cue corroborates or conf >= 0.8 | 0.40, 0.8 | inner_voice_route.py:73, 406; inner_voice.py:1885-1930 | comment: "< 1 so a +1 like can't reach a 2x ceiling"; "D2: uncorroborated recognition never drives the gate" | carry |
| 140 | quiet clamp: when `quiet_hours and not addressed_strong`, `g_affect = min(0, g_affect)` and each component scaled by `g_clamped / g_affect` | rule | inner_voice_route.py:408-415 | comment: "the displayed/A-B trio always sums to affect_mult" | carry |
| 141 | tier resolution: act suggested -> note if gated ("act->note (gated: ...)"), note if not ready ("muted" when act_mult <= 0 else the dominant damper or below_threshold), else act; note suggested and ready and not gated and not damp_pressure -> act ("escalate"); feel suggested and feel-gated -> hold | rule | inner_voice_route.py:427-441 | comment: "escalation should fire on a NOVEL tick, not a reworded repeat (the flood->wake bug)" | carry |
| 142 | on act: `last_act_at = now`, `acts += 1`, `pressure[drive] = 0`; on feel: `last_feel_at`, `feels`; on note: `notes` | rule | inner_voice_route.py:444-450 | comment: "discharge the drive's pressure on a wake (recency damper takes over)" | carry |
| 143 | feel decision: `_DRIVE_AFFECT` (dv, da, tag): social (0.15, 0.05, affectionate), care (0.05, 0.05, thinking), curiosity (0.05, 0.10, curious), play (0.20, 0.15, excited), restless (-0.05, 0.15, focused), calm (0.0, -0.10, happy); default (0.05, 0, thinking); scaled by `clamp(salience / 5, 0.4, 1.4)`; nuance = impulse | table | inner_voice_route.py:460-474 | reason not recorded | carry |
| 144 | cold start: `last_act_at`, `last_feel_at`, `last_curiosity_*` seeded to now (recency damper full); `-inf` only when `now` omitted | rule | inner_voice_route.py:229-245 | docstring: "a torn/missing state file can't ... let the first present tick wake" | carry |
| 145 | intent ledger: `INTENT_TTL_S`; capped 12; refresh by first 40 chars of the utterance; pruned when fired | 1200 s, 12, 40 | inner_voice_route.py:91, 114-126, 177-184 | comment: "20 min: a stated intent older than this can't bind (the decay guard)" | carry |
| 146 | intent match: whole-word or exact overlap, `_CLASS_SYNONYMS` detector-class edges, or stem match (strip one trailing s, length >= 3); first open intent wins; fired once | table | inner_voice_route.py:99-111, 187-226 | comment: "binds were 0/26 in a week ... Validated live 2026-06-13" | re-derive: the detector class list changes with the perception rewrite |
| 147 | durable intents: utterance with a deferred-time cue (tomorrow, tonight, next week, weekday names, month + day, ...) appended to `iv_intents_durable.json`, cap 30, status open | 30 | inner_voice_route.py:136, 145-174 | comment: "review #16: intent follow-through" | carry |
| 148 | `ACT_REFRACT_S` legacy constant; not used by `resolve` | 600 s | inner_voice_route.py:85 | comment: "still bounds the deep_focus held-act flush" | drop from route |

---

## 6. Rhythm (`workspace-engines/scripts/rhythm.py`, null in `predict.py`)

Owns `rhythm_baseline.json`, `rhythm_now.json`, `rhythm_deviations.jsonl`
(`rhythm.py:42-43, 48`). Reads `presence_samples.jsonl`, `presence_log.jsonl`,
`music_log.jsonl`, `recent_utterances.jsonl`, `room_now.json`, `presence.json`,
`vision_knobs.json`, `curiosities.json` (`rhythm.py:44-50, 364-367`). Mints
curiosities by subprocess to `curiosity.py` (`rhythm.py:494-498`). Rotates
`presence_samples.jsonl`, `rhythm_deviations.jsonl`, `mood_history.jsonl`,
`engagement_log.jsonl` nightly (`rhythm.py:565-568`). `update_now` runs from
the inner-voice tick at most once per 60 s (`inner_voice.py:2502-2505`).
Knobs: `rhythm_coarse_cells` default True (coarse path runs),
`rhythm_shrink_k` default 2.0, `rhythm_fold_heard` default False (heard not
folded), `rhythm_mint` default False (no minting) (`rhythm.py:238, 277, 291,
564`).

| # | rule or constant | value | source | reason | port note |
|---|---|---|---|---|---|
| 149 | day cells: a sample counts only if `camera_ok` is not False; `presence_p` = present samples / observation samples; transition backfill every 600 s up to 7200 s past a transition, only where no sample bucket (1800 s) exists; music marks a cell 1 if any scrobble; heard counts utterances | 600, 7200, 1800 | rhythm.py:144-193 | docstring: "a window with no observation rows is EXCLUDED — the robot being off is not evidence Ryan was absent (the 2026-06-11 lesson)" | carry |
| 150 | EWMA fold `ALPHA`: `p = (1-a)*p + a*x`, `a = 1` for the first day; presence folds only for observed cells (`n += 1`); music folds where music or presence observed (`music_n += 1`); heard folds only with the knob | 0.3 | rhythm.py:53, 222-245 | spec 02 line 37: "EWMA fold per run (α=0.3) so habits drift gracefully"; line 89: "α=0.3 limits single-day damage" | carry |
| 151 | coarse cells `wkdy|wknd:hour` and class means folded in parallel, one value per bucket per day; fine cells `dow:half-hour` and `hour_fallback` kept | rule | rhythm.py:196-219, 246-261 | comment: "so n counts DAYS, not sub-cells" (M1, 2026-06-17) | carry the coarse path; drop the fine path |
| 152 | `days_folded` complete, never trimmed | rule | rhythm.py:262-267 | comment: "Opus review BUG 1: trimming ... re-folded them forever" | carry |
| 153 | coarse expectation: `p_hat = (n*p_cell + k*p_class) / (n + k)`, `k = rhythm_shrink_k`; cell absent -> class mean; class absent -> cell; both absent -> None; returns `presence_p, music_p, n, music_n, class, source: class-hour` | k 2.0 | rhythm.py:77-78, 281-302 | think-systems-revision 2026-06-17 lines 127-128: "shrink-to-fallback ... pseudo-count k≈2"; "F2: never the cross-class hour average" | carry |
| 154 | fine expectation (knob off): cell if `n >= 3` or `music_n >= 3`; else blend cell and hour fallback if fallback `n >= 5`; else fallback; else None | 3, 5 | rhythm.py:54-55, 305-321 | reason not recorded | drop |
| 155 | compare: `min_n` = `COARSE_MIN_N` 2 (coarse) or 3 (fine); presence confident if `n >= min_n` and `presence_p` set; music confident if `music_n >= min_n`; kinds: presence_unexpected (present and `ep < 0.15`), absence_unexpected (absent and `ep > 0.85`), music_absent (present, no music, `em >= 0.6`), music_unusual (present, music, `em <= 0.1`); `present is None` yields nothing | 2, 0.15, 0.85, 0.6, 0.1 | rhythm.py:57-58, 77, 324-352 | spec 02 lines 60-61 | carry |
| 156 | observe: present True only if `room_now.camera_ok` and `ts` within 60 s and any identity present; None if any uncertain or camera not live; music_recent if a scrobble within `MUSIC_RECENT_S`; heard_30m from the last 60 utterances | 60 s, 2700 s, 1800 s | rhythm.py:59, 355-389 | comment: "Opus review BUG 2: a stale/dark camera means presence is UNKNOWN ... never False" | re-derive readers |
| 157 | deviation persistence: `first_seen` carried by kind across ticks and cells; ripe when `now - first_seen >= DEV_PERSIST_S` | 600 s | rhythm.py:56, 404-412 | comment: "persistence is about observed reality persisting, not which comparison cell" | carry |
| 158 | occurrence ledger: one row per (kind, cell, date) for ripe deviations, deduped against the last 400 rows | 400 | rhythm.py:431-452 | design | carry |
| 159 | mint (knob off by default): a (kind, cell) with >= 2 distinct dates spanning >= 2 days mints `rhythm-{kind}-{cell}` once, budget 2 per day, subprocess timeout 12 s, salience 0.5, question text per kind | 2, 2, 2, 12 s, 0.5 | rhythm.py:62-66, 472-533 | comment: "M1: coarse cells recur ~weekly-class not once-a-week, so a repeat is reachable" (2026-06-17) | carry as a nightly function |
| 160 | nightly run: fold every unfolded past day, catch-up capped at the last 3 unless backfilling | 3 | rhythm.py:536-559 | design | carry |
| 161 | rotation: keep the newest 20000 lines, archive the head to `state/archive/{stem}-{YYYYMMDD}.jsonl` | 20000 | rhythm.py:575-592 | comment: "Opus review RISK 3"; "~140 days of 10-min heartbeats" | re-derive as store retention |
| 162 | rhythm null (predict): `exp = expected_for(baseline, now)`; `mp = music_p or 0.2`, `pp = presence_p or 0.5`, `hh = heard_per_hr or 0.5`; music_start = 0.05 if music on else mp; leaves_room = `max(0.05, 1 - pp) * (1 if present else 0.1)`; arrives = pp if absent else 0.05; exchange = `min(0.9, hh / 2)`; desk_activity 0.85/0.05; quiet 0.1/0.4; drinks 0.35/0.05; all clamped to `[P_FLOOR, P_CEIL]` | 0.2, 0.5, 0.5, 0.05, 0.95 | predict.py:40, 198-219 | comment on drinks: "E5a"; otherwise reason not recorded | carry the shape; re-derive `exchange` (see discrepancy 6) |
| 163 | predict's present read differs from rhythm's: False (not None) when camera live and nobody present, False when camera not live | rule | predict.py:222-233 | reason not recorded | re-derive to one `observe` |
| 164 | consumption gate `n_scored >= SKILL_MIN_N and llm_brier < null_brier`, knob `predict_consume` default False | 100 | predict.py:12-13, 45, 306-308, 352 | comment: "the predict_consume knob is AUTHORITATIVE (Ryan 2026-06-13 'no need for a shadow gate')" | carry |

---

## Discrepancies with REWRITE-PLAN 6.4

1. **"the like/dislike association ledger"** is listed to keep verbatim, but the
   source declared `affect_assoc.json` legacy on 2026-06-22: the tick imprint
   no longer writes taste (`mood.py:970-972`), `taste.migrate` refuses to
   import it (`taste.py:433-438`), and the design doc's A2 section says taste
   forms "ONLY from EARNED signals". Only the console's "Forming
   likes/dislikes" view reads it. Recommend drop; keep the episode-tier
   `taste.note` from dislike capture (rule 57).
2. **"three-clock offsets"** has no counterpart name in the code. The baseline
   stack has four half-lives (valence 240, arousal 90, rebalance offset 480,
   day offset 1080) over a circadian cosine, plus five static pulls (weather,
   alone, bored, frustration). The plan should name which three it means.
3. **"drives as pure functions of the ledgers"**: `restless_level` reads
   `mood.json.last_engaged_at`, which is mood state, not a ledger
   (`drives.py:120`); the port needs `last_engaged_at` in the store with a
   mood-independent writer or the drive becomes a mood function.
4. **Route dampers**: the design doc's Compulsions section lists four dampers;
   the code has five (`resting`, added 2026-07-07, `inner_voice_route.py:55`).
   Also `quiet_hours` reaches the dampers as `quiet and not addressed` but
   the gain clamp uses `quiet_hours and not addressed_strong`
   (`inner_voice_route.py:380, 408`): two different address flags gate the
   same night.
5. **Soma "five vitals"** are all platform-bound: memory-pressure is a macOS
   sysctl (`soma.py:276`), mind probes a cortex on another host
   (`soma.py:51`), disk floor assumes a 132-142 GB baseline, sight and
   room-sense read the Mac daemon's `room_now.json` and `presence_samples`
   heartbeat. The transition machine (rules 80-92) carries; every reader is a
   re-derive.
6. **The rhythm null** in the default coarse branch never receives
   `heard_per_hr` (`_expected_coarse` omits it, `rhythm.py:300-302`), so
   `exchange` is the constant 0.25; in the fine branch heard is not folded
   unless `rhythm_fold_heard` is on, so `exchange` is 0.05. The Brier
   comparison the consume gate relies on is against a partly constant null.
7. **Taste "one store"** has six declared sources but only four have a live
   writer (`tick` and `seed` never called outside tests and migrate). The
   plan's "confidence-gated resolve" carries; `SRC_CONF` should ship with
   four keys.
8. **Music track change nudge** depends on `taste.resolve` of the string
   "artist — title" (`mood.py:888`), so a liked artist matches through
   `_matches` word containment, not a music-kind lookup. Carry as is, but
   the plan's "music" wording implies a typed lookup that does not exist.
9. **Mood constants have no recorded reason.** Every core tunable (rules 1-8,
   15, 21, 33-34, 36-38, 44, 51-52, 54, 56, 66-70) arrived in the 2026-06-10
   snapshot; the cited spec `openclaw-a1-mood-engine-spec-2026-06-02.md` is
   not in the repo. "Verbatim constants" is achievable; "with reasons" is not.

## Not found

- `openclaw-a1-mood-engine-spec-2026-06-02.md` (referenced at `mood.py:7`,
  history doc lines 138, 272): absent from the repo and from
  `docs/archive`.
- A writer for taste sources `seed` and `tick` (grep over
  `workspace-engines/scripts/*.py` excluding tests).
- `rhythm_enabled` kill switch: named in `jobs.yaml:177-178` as "honored by
  the IV comparator" but not present in `inner_voice.py` or `rhythm.py`.
- `heard_per_hr` in the coarse expectation (see discrepancy 6).
- `activity_spike` deviation kind (spec 02 line 61) is not in `compare`.
- The design doc's "two-rate decay ~4 d for a mild dislike" (A1 loop L1) is
  not in any scope file; `affect_assoc` uses one 30-day decay and taste one
  21-day decay. It lives in `interests-update.py` if anywhere.
- A `rest` drive: removed 2026-06-14 (`drives.py:20-22`); `rest.json` is a
  brain-owned wakefulness state, not a drive.
- Mood-to-prosody and MoodVoice consumers: out of scope files; the design doc
  marks the prosody frame "currently INERT on Fish" (2026-07-06).

## Found but unlisted

Present in the scope files but not named in 6.4's keep list:

- Weather valence offset from the briefing text (rule 11); alone pull (12);
  `why` clearing (14); departure nudge in tick (28); arrival presets chosen
  by C1 warmth in the presence daemon (27).
- The rebalance model job, its prompt contract and offset clamp (21-22); the
  Becoming day-offset contract and ranges (23).
- `day_felt` / `day_dv` per-day felt valence and the reflective-source
  firewall (18-20); `REFLECTIVE_SOURCES` (19).
- Object appraisal with cooldown (52); the six standing appraisals with
  priority order (42-48); `mark-engaged` (41).
- Dislike capture into taste (57); the label grid and mood line rules
  (66-70); the stance directive text (64); the 22-minute stance staleness
  rule (65); `mood_history.jsonl` (71).
- Soma templates and coarse durations (93), the `line` contract (94), the
  `soma_enabled` shadow default (section 2 preamble).
- `drives.chronic` (105); the orchestrator's lane election constants
  (section 3 tail).
- Concept-tastes: minting, recognition floor, decay and prune, standing and
  theme channels, the concept self-line (116-120); the verdict miner and its
  guards (122-125).
- Route: per-drive pressure accumulator and cap (126-127), the intent binder
  with `_CLASS_SYNONYMS` (145-146), durable intents (147), the feel-channel
  affect map (143), cold-start seeding (144), the quiet clamp
  re-attribution (140), pressure discharge on act (142).
- Rhythm: curiosity minting (159), ledger rotation (161), the coarse/fine and
  heard knobs, the 60 s comparator throttle; predict's consume gate (164).
- Shared: canonical `is_quiet` with the 23..8 default (106); model health
  alerting (25).

## State shapes

Each file the engines persist, with keys as written by the code cited.

**`mood.json`** (`mood.py:610-628, 587-598, 868-989`): `version` 1, `ts`
(epoch), `valence`, `arousal`, `valence_baseline_offset`, `day_offset_v`,
`day_offset_a`, `day_offset_why`, `day_offset_at`, `offset_updated_at`, `why`,
`empty_since` (epoch or null), `presence_prev` [names], `recent_nudges`
[{at, dv, da, reason, source}] max 10, `episodes` {tag: {intensity, nuance,
source, at}}, `suggested_emotion`, `day_felt` {YYYY-MM-DD: float} max 14,
`last_engaged_at`, `last_track`, `last_objects` [class], `object_seen_at`
{class: epoch}, `bored`, `frustration`, `drives` {social, restless,
competence}, `drives_updated_at`, `stance` {vector {readiness, approach,
warmth, talk}, bands {same keys: low|neutral|high}, line}, `label`, `energy`,
`lean` [tags], `mood_line`, `updated_at`.

**`mood_history.jsonl`** (`mood.py:982-987`): one row per tick {ts, v, a,
label, bored, r, drives{}}.

**`affect_assoc.json`** (`mood.py:399-431, 736`): {targets: {key: {ema, n,
kind, last, src?}}}. Legacy; see discrepancy 1.

**`soma.json`** (`soma.py:80-109, 195-197, 452, 595, 626`): `version` 3,
`updated`, `last_tick_ts`, `intent_seen` {intended: on|off, anchor_ts},
`vitals` {name: {status: ok|degraded|unknown|off, reason, value, since_ts,
streak_bad, streak_good, last_beat {ts, kind: degraded|recovered} or null,
owed_degrade_ts or null, pending {kind, since_ts} or null, line or null}}.

**`robot_intent.json`** (read at `soma.py:159-186`; written by the console):
{intended: on|off, ts}.

**`taste.json`** (`taste.py:47-54, 73-77, 105-129, 240-249`): `version` 1,
`updated_at`, `line`, `concept_line`, `targets` {key: object row {charge,
conf, n, kind, keywords [], src, evidence [turn ids] max 8, opinion_ref,
label, last} | concept row `concept::key` {kind: concept, class:
situation|theme|standing, label, gloss (120), cues [], charge, conf, receipts
[{date, felt, moment_id}] max 12, nights [dates], src: distill,
last_receipt, last_decay}}.

**`taste_verdicts.json`** (`taste_verdicts.py:129`): {cursor: turn id,
updated_at}. **`taste_verdict_shadow.jsonl`** (`taste_verdicts.py:181-197`):
{id, spoken (160), target, polarity, sincere, minted, ts, dropped?}.

**`inner_voice.json`** (route-relevant keys; `inner_voice_route.py:236-244,
119-125, 422-425`; `inner_voice.py:2153, 2214, 2503`): `pressure` {drive:
float}, `last_act_at`, `last_feel_at`, `last_tick_at`, `acts`, `feels`,
`notes`, `acts_today`, `acts_today_date`, `last_curiosity_create_at`,
`last_curiosity_decay_at`, `told_silent_at`, `intents` [{ts, speaker, text,
intent (60), fulfilling [], fired, fired_at?, _key}] max 12, `need_acted_at`
{lane: epoch}, `need_gains` {lane: float}, `mood_gain`, `taste_gain`,
`affect_mult`, `last_rhythm_at`, `need_lane` {lane, since}, `need_bands`
{lane: none|moderate|high}, `need_routed` {growth, stimulation, connection}.

**`iv_intents_durable.json`** (`inner_voice_route.py:164-169`): {intents:
[{ts, date, speaker, text (200), intent (80), when_hint, status: open}]} max
30.

**`rhythm_baseline.json`** (`rhythm.py:229-269`): `v` 1, `updated`,
`days_folded` [dates], `cells` {"dow:hh.h": {presence_p, music_p,
heard_per_hr, n, music_n}}, `hour_fallback` {"hh.h": same}, `cells_coarse`
{"wkdy|wknd:h": {presence_p, music_p, n, music_n}}, `class_means`
{"wkdy|wknd": same}.

**`rhythm_now.json`** (`rhythm.py:416-418`): {ts, cell, expected (the
expectation dict or null), observed {present: bool|null, music_recent,
heard_30m}, deviations_raw [{kind, text, first_seen}], deviations [ripe
subset], confidence: source string or none, v 1}.

**`rhythm_deviations.jsonl`** (`rhythm.py:446`): {ts, date, kind, cell}.

**Ledgers read but not owned** (reader-side keys): `presence_samples.jsonl`
{ts, present, deep_focus?, camera_ok?} (`drives.py:99-113`,
`rhythm.py:163-169`); `recent_utterances.jsonl` {ts, speaker, text}
(`recent_utterances.py:131`); `music_log.jsonl` {at, artist, title}
(`mood.py:372-380`); `room_now.json` {ts, objects [], people [], camera_ok,
camera_dark_s} (`mood.py:389-394`, `soma.py:214-216`); `presence.json`
{tracks [{identity?}], identity_states {name: present|uncertain|...}}
(`mood.py:234-238, 817`); `rest.json` {enabled, ts, depth}
(`inner_voice.py:2253-2258`); `vision_knobs.json` keys named in each section.
