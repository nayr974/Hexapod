# Task 112: the per-domain card plan — the spec C.2 builds against

Read on gx10-1, 2026-09-26, against the **served code** (`brain/src/brain/console/*.py`
at the tree on disk) and the **live store** (`~/.local/share/hexapod/hexapod.db`,
opened `file:…?mode=ro`, `uri=True`). No route was called; no engine, no Pi, no
unit was touched. Every field below was checked against its writer before it was
listed, and the checks are in section 1.

**Destination**: `docs/tasks/drafts/console-domain-cards.md`.

---

## 0. The routes that exist today

Enumerated from the router, not from a list handed to me
(`brain/src/brain/console/api.py:build_router`). 37 routes; the reads are what a
card may name.

**Reads.** `/api/state/{table}` · `/api/state/{table}/{key}` · `/api/overview` ·
`/api/mind/domains` · `/api/mind/domain/{name}` · `/api/perception/objects` ·
`/api/series` · `/api/series/{name}` · `/api/runs` · `/api/turns` · `/api/jobs` ·
`/api/ledger` · `/api/mind/affect` · `/api/mind/route` · `/api/mind/night` ·
`/api/mind/speech` · `/api/prompt` · `/api/prompt/latest` ·
`/api/prompt/{prompt_id}` · `/api/health` · `/api/knobs` ·
`/api/perception/frame` · `/api/perception/mint-crop` · `/api/perception/room` ·
`/api/perception/person` · `/api/perception/faults` ·
`/api/perception/gallery` *(503 by design)* · `/api/perception/faces.json` ·
`/api/perception/object_bearing` ·
`/api/perception/attention/refresh_target` · `/api/events` (SSE).

**Writes** (not card sources, listed so a card's action links somewhere real):
`PUT /api/knobs/{name}` · `POST /api/robot/{action}` · `POST /api/voice/clone` ·
`PUT /api/voice/settings` · `PUT /api/stt/substitutions` ·
`POST /api/speakers/{id}/relabel` · `POST /api/session/reset` ·
`POST /api/perception/enroll` *(503 by design)*.

`READABLE_TABLES` (`api.py:81`) is the generic escape hatch: `turns`, `runs`,
`tool_calls`, `ledger`, `speaker_bindings`, `jobs`, `state`, `knobs`,
`entities`, `turns_fts`, `ledger_fts`, `schema_migrations`. **`face_prototypes`
is not readable** through `/api/state/`, only through
`/api/perception/{room,person}`.

SSE event names (`events.py:82-98`): `run_state`, `assistant_delta`, `turn`,
`job`, `knob`, `health`, `perception`, `integration`, `mood`, plus
`heartbeat` (15 s), `frame`, `hello`.

---

## 1. The writer ledger — read this before building any card

This is the section that is mine rather than gx10-2's. Every field a card could
read, what writes it, and whether it has written. Queries are inline.

### 1a. Fields whose reader names a key no writer has ever written

**These render empty for ever and never error.** Seven of them are in routes
landed yesterday (B.1–B.3), and the contract states two of them as fact.
**Every row now carries a dated verdict in §8.** Two of the fifteen are
**young fields and not defects** (D1, D2), and D13's count of dead fields was
wrong by nearly 2×.

| # | route · field | the key it reads | what the writer writes | evidence |
|---|---|---|---|---|
| D1 | `/api/series/first_sound.speech_end` · every point | `$.first_heard_anchor` **and** `$.speech_end_to_first_heard_ms` on `turn_marks` | `$.anchor` (values `speech_end`, `attach`, `commit`, `final`, `first_audio`, `first_clause`, `first_delta`, `first_heard`, `first_partial`, `last_audio`); the value is `$.chain.eos_to_first_heard_ms` | `$.first_heard_anchor` non-null **0 of 10,237** rows; `$.speech_end_to_first_heard_ms` **0 of 10,237**; `$.anchor` **10,237 of 10,237**; `$.chain.eos_to_first_heard_ms` **977** |
| D2 | `/api/series/first_sound.attach` · every point | same | same | same. Both series return `points: []`, `n: 0`, no error, for ever |
| D3 | `/api/overview` · `perceive.describes_per_min` | ledger `source='perception'`, `$.event == 'describe'` | **no such event name has ever been written.** The census is `object.leave, object.enter, tick_summary, gist_call, sev_event, wake_delivered, sev_dropped, camera_fault, person.enter, sev_call, retired_write_summary, scene.lighting_change, person.leave, gist_skipped, person.identity_resolved, sev_silent, person.reappear, wake, sev_recovered, sev_held, sev_aborted, tick_started, tick_stopped, objects.rehydrated, camera_recovered, sev_resumed, sev_paused, app_restart_suppressed, store_socket_verify, app_restart_requested` | reads **0.0**, a convincing zero, not `null`, so `absent` never names it |
| D4 | `/api/overview` · `think.route_last` | `state['mind.route'].route` | `mind.route` carries `pressure, last_act_at, last_feel_at, last_tick_at, acts, feels, notes, acts_today, acts_today_date, last_curiosity_create_at, last_curiosity_decay_at, told_silent_at, intents, need_acted_at, need_gains, mood_gain, taste_gain, affect_mult`. **No `route`.** The route label is `ledger source='route'` `$.suggest`/`$.tier`, or `state['mind.appraisal'].route`, or `state['mind.loop'].state` | `null` for ever; flagged `absent` with a reason that reads as "not written yet" when it is "written under another name" |
| D5 | `/api/overview` · `think.intent_last` | `state['mind.intent']` | **no such state row exists.** The intents are `state['mind.route'].intents[]` (live) and `state['mind.route_intents_durable'].intents[]` (durable, writer `mind.intentions`) | `select key from state where key='mind.intent'` → no row |
| D6 *(closed `b3ca2c85`; the card's shape is now `{present, n, age_s}`)* | `/api/overview` · `think.preoccupation.{present,chars,age_s}` | `state['mind.preoccupation'].text` and `.ts` | `mind.preoccupation` carries `concerns:list` (each `{id, concern, beat_ids, strength, born, last}`) and `last_nightly:{date, kept, dropped, alive}`. **No `text`, no `ts`.** | always `{present: false, chars: 0, age_s: null}` — a live preoccupation reads as none |
| D7 | `/api/overview` · `quiet.engagement` | `state['mind.engagement'].state` | **no such state row exists.** There is no engagement valve in this stack; the valve is RRRobot's | `null` for ever |
| D8 | `/api/overview` · `quiet.rest_beats` | `state['mind.rest_beats'].beats` | `mind.rest_beats` carries `resting:bool, ts:num, at:str`. **No `beats`** | `null` for ever |
| D9 | `/api/overview` · `feel.emotion` | `state['mind.mood'].emotion` | `mind.mood` carries `suggested_emotion`, `label`, `energy`, `mood_line`, `stance.line` — **no `emotion`** | `null` for ever |
| D10 | `/api/overview` · `feel.rest` | `state['rest'].state` | `rest` carries `w, resting, depth, ts, reason` (writer `brain.turn.gates`). **No `state`** | `null` for ever |
| D11 | `/api/mind/affect` · `marks[]` | ledger `source in (mood, soma, appraiser)`, `$.event in (day_offset, nudge, rest_beat, doze, wake)` | those three sources write exactly `mood_history` (1,481), `beat` (15), `appraisal` (2,092). **None of the five mark names** | `marks: []` on every call, for ever. `becoming` writes `mood_day_offset` — a different name in a source not in `AFFECT_SOURCES` |
| D12 | `/api/mind/route` · `decisions[].decision` | `$.decision` or `$.channel` | `route/decision` carries `event, ts, at, salience, drive, suggest, impulse, addressed, tier, why, pressure, act_pressure, drive_net, need_gain, lane, mood_gain, taste_gain, affect_mult, dampers, gates, effects` | `$.decision` **0 of 1,980**, `$.channel` **0 of 1,980**. The headline column of the Route view is null on every row; the real label is `$.suggest` (1,980) |
| D13 | `/api/mind/route` · `decisions[].{floor, pressure(scalar), gates(alt), run_id, session_id, speaker, intent}` | `$.floor`/`$.floor_score`, `$.route_pressure`, `$.identity_gates`, `$.run_id`, `$.session_id`, `$.speaker`, `$.intent` | none of them | each **0 of 1,980**. The docstring's "each row linked to its turn" is not possible: a route row carries no run or session |
| D14 | `/api/mind/speech` · `no_run` and its rows | ledger `source='gateway'`, `$.event == 'turn_null_run'` (`turn/why.py:58,296`) | **0 rows all-time.** `build_null_run_row` has never been called: all 3,615 `$.kind='gate'` rows carry `$.admit = 1` | `no_run` is 0 on every day. The reader is right and the population is empty — worth saying on the card, not a bug to fix |
| D15 | `/api/perception/objects` · `map_bearing_deg`, `map_range_m` | `entities.x`, `entities.y` | **`x`, `y`, `z` are NULL on all 30,862 rows.** `perception/objects.py:435` writes `yaw` and nothing else, and `perception_views.py`'s own section-4 header says so ("`x`/`y`/`z` are never written (`IDENTITY_TF`)") | `select count(x), count(y), count(z) from entities` → `0, 0, 0`. Both derived fields are `null` on every object, and unlike `robot_bearing_deg` they are **not** in that route's `absent` |

### 1b. Fields with a wrong SHAPE — the convincing values

Worse than 1a, because they read as data.
**Verdicts per item in §8**, including one repair that replaced a real fault
with a new wrong number (S10).

| # | route · field | what it publishes | why |
|---|---|---|---|
| S1 | `/api/overview` · `act.muted`, `quiet.muted` | **`false`, right now, while the robot is muted** | `state.mute`'s `json` is a **bare JSON scalar** (`true`), not an object. `overview_views._payload` returns `{}` for a non-dict, so `state["mute"]` is `{}`; `"mute" in state` is still True, so no `absent` entry is written, and `bool({}.get("muted"))` is `False`. Live value read 2026-09-26: `state.mute` = `true` (writer `brain.console`, 2026-09-25T18:19:17Z). The badge says the robot can speak |
| S2 | `/api/overview` · `feel.drives` | **`{"ts": 1758…}`** — a drive named `ts` whose level is an epoch | it comprehends `state['mind.drives']`'s top level (`ts:num, levels:obj, chronic:obj`) and keeps the numeric members. The drives are `mind.drives.levels` = `{social, restless, competence}`. Note a **second, different** drive vocabulary in `state['mind.need_lane'].levels` = `{connection, stimulation, growth}`; a card must say which it shows |
| S3 | `/api/overview` · `world.n_present` | **`null` with `absent: "state.room_now carries no n_present"`** whenever the room is empty | `_num(room.get("n_present")) or _num(room.get("people_n"))` — `0.0 or None` is `None`. `room_now.n_present` exists and is written every ~5 s by `perception.room`. An empty room is reported as a missing writer. Same `or`-on-zero shape in `remember.episodes_n` and `remember.people_n` |
| S4 | `/api/overview` · `remember.things_n` | **the object count**, labelled "things" | `kind_n("thing") or kind_n("object")`. There is **no `thing` kind** in `entities` (kinds are `object` 29,991 and `person` 871), so `kind_n("thing")` is `0`, falsy, and the object count is substituted |
| S5 | `/api/overview` · `world.objects_n`, `remember.people_n`, `remember.things_n` | **a cap read as a count** | `entities` is read with `limit=ENTITY_CAP (5000)` and **no `where` on kind** and no `order`, so it sees 5,000 of 30,862 rows in rowid order — the oldest. `objects_n` will sit near 5,000 and never move while the table grows. `domain_views.objects` has the same cap (`OBJECT_SCAN = 5000`) over 29,991 object rows, and reports `truncated` only against `limit`, not against the scan |
| S6 | `/api/overview` · `act.runs_today` | **transitions, not runs, on the wrong day boundary** | `runs` holds one row per state TRANSITION (`PENDING` 3,921, `STREAMING` 3,764, `FINAL` 2,911, `ABORTED` 956, `ERROR` 39, `SILENT` 15 — 11,606 rows over 36 sessions), so the count is ~3× the runs. And `today` is the **UTC** date, while the robot's day turns at 04:00 local — `state.day_boundary.service_day` (writer `brain.scheduler`, last 2026-09-25T11:00:00Z). At 03:00Z the count reads 0 for a day of conversation that has not ended |
| S7 | `/api/overview` · `perceive.faults` | a count over an **unstated ~8 h window** | it counts `camera_fault` inside the newest 4,000 `source='perception'` rows. Perception writes ~12,095 rows/24 h, so 4,000 rows is about 8 hours — a number with no window on it. (The 300 s `window_s` in the response applies to the *rate* fields only) |
| S8 | `/api/series/*` · `truncated` | **`"scan"` on every call** for the four series whose source table has ≥ 8,000 rows | `truncated = "scan"` is set whenever `scanned_rows >= spec["scan"]`, regardless of whether every point fitted. `runs` has 11,606 rows and `source='gateway'` has 449,627 |
| S9 | `/api/series/{first_sound.*, second_pass.ms}` · reach | **~21 hours, not ~88 days** | the scan is 8,000 rows of `source='gateway'`, and that source is 92 % `body.pose` (413,337 of 449,627). Measured: the newest 8,000 gateway rows span **2026-09-25T06:27:52Z → 2026-09-26T03:05:20Z (20.6 h)** and contain **22 `turn_marks` rows** (`body.pose` 7,471, `body.rest` 263, `turn_request` 28, `body.sfx` 26, `turn_marks` 22). The contract's "~88 days" is ~100× optimistic. A `turn_marks` series needs its scan spent on `turn_marks` rows, which means a `where` the ledger cannot express — the prerequisite is an indexed event column or a per-event view |
| S10 | `/api/series/run.ttft_ms` · rate | **two points per run**, and `rows_per_day_measured: 46` understates by 2× | `ttft_ms` is written on the `STREAMING` transition (3,764) **and** the `FINAL` one (2,911); 24 h measured: 135 run rows, 90 non-null `ttft_ms`, 45 non-null `total_ms`, **45 distinct `run_id`**. `run.total_ms` is one point per run (FINAL only) and its 46 is right |
| S11 | `/api/overview` · `world.camera_ok` | derived from a 300 s ledger window when **a stored boolean exists** | `room_now.camera_ok` is in `ROOM_NOW_WRITES` (`row_keys.py:779,806`) and is written by `perception.room` every ~5 s, beside `camera:str`, `camera_dark_s`, `camera_frozen_s`, `frame_age_s`, `last_frame_ts`. The route's docstring and the contract both say "no stored boolean exists"; that is wrong. `camera_fault` last wrote 2026-09-24T00:40:50Z (0 in 24 h), so the derived answer is `true` by absence |

### 1c. Writers that exist and have stopped

| field / source | last write | reading |
|---|---|---|
| ledger `source='console'`, `$.event='pull_counters'` | **2026-09-17T07:43:58Z** (3,544 rows, 0 in 24 h) | the reverse-channel pull counters behind `/api/health`.`pulls` have not been flushed in nine days. `pulls.py`'s flush is triggered by serving a pull and by reading, not by a timer — a card reading pull rates shows a nine-day-old number unless the Pi is polling |
| ledger `source='soma'` (`beat`) | **2026-09-23T02:51:57Z** (15 rows, 0 in 24 h) | one of `/api/mind/affect`'s three `AFFECT_SOURCES` |
| ledger `source='perception'`, `camera_fault` / `camera_recovered` | **2026-09-24T00:40:50Z / 00:40:53Z** | the Faults view's whole population; 0 in 24 h. A "0 faults" card is health, and must say over what window |
| ledger `source='perception'`, `sev_dropped` | **2026-09-24T04:34:51Z** | 2,269 rows, 0 in 24 h |
| ledger `source in (route, appraiser)` | **2026-09-25T17:26:57Z** | `runs`/`turns` stop at 2026-09-25T18:19:07Z. This is the bimodal day, not a fault: "recently" for anything downstream of his voice means "in the last conversation", and a freshness pill on Think or Act must be read against `turns.max(ts)` and not against the wall clock |
| `entities.enrolled_by` | `conversation` on **2 of 30,862** rows, `NULL` on the rest | the enrolment path exists and has fired twice |
| `entities` `kind='person'` `label` | **1 of 871** rows is labelled | a People roster card keyed on `entities` shows 871 anonymous tracks; `state['mind.people'].people` holds **12** named entries. Two different quantities, and `/api/overview` prefers the 871 |
| ledger `source='intent'` | `intent_call` 40, `reconcile` 18; last 2026-09-25T16:48:24Z | the only intent ledger; 25 of the 40 calls are in the last 24 h |

### 1d. The text-bearing fields a card must never render

Established by field name from the live rows. A card may show a **count, a
length, a stamp or an enumerated label** off any of these, never the value.

`turns.text` · `runs.error` · `tool_calls.arguments`, `.result` ·
ledger `gateway/turn_cut.partial` (370 rows) · `gateway/run_aborted.heard_text`
(492 rows) · `gateway/tts_trace.clauses[].text` (the robot's replies, 2,024
rows) · `perception/sev_event.text`, `.doing` · `memory/note_curiosity.question`
· `memory/mark_moment.moment`, `.significance` ·
`preoccupation/reflective_pass.concern`, `.text` · `soma/beat.text` ·
`state.room_now.gist.text` · `state['mind.mood'].mood_line`, `.why`,
`.day_offset_why`, `.stance.line`, `.recent_nudges[].reason` ·
`state['mind.preoccupation'].concerns[].concern` ·
`state['mind.route'].intents[].text` ·
`state['mind.route_intents_durable'].intents[].text` ·
`state['mind.becoming'].digest.*` (all eight fields) and `.integrated.*` ·
`state['mind.episodic'].episodes[].summary`, `.beats`, `.learned`, `.lately` ·
`state['mind.rituals'].rituals[].title`, `.prompt` ·
`state['mind.reflection'].portrait.*`, `.drift[]`, `.realign[]` ·
`state['mind.curiosity'].top_question` · `state['mind.taste'].line` ·
`state['mind.predict'].*.why` · `/api/prompt*` in its entirety · `brain.log`.

**And the `state` table's own row KEYS.** `curiosity.<slug>` (~170 rows) and
`fact.<person>.<kind>.<slug>` keys are slugified from the conversation; a card
that lists those keys prints his words in a key column. Count them, or show the
`curiosity.` / `fact.` prefix and the count, never the keys. *(I printed that
key list into my own transcript on the first census; recorded as a crossing.)*

---

## 2. The six pages

Card format: **name** — `route` → `field` · **writer** · **absent/prerequisite**
· **links**. `ABSENT` means no source exists today; each one names the table or
writer that would have to exist.

Card counts: World 8 (2 ABSENT) · Perceive 9 (2 ABSENT) · Feel 7 (2 ABSENT) ·
Think 9 (4 ABSENT) · Act 9 (2 ABSENT) · Remember 8 (3 ABSENT). **50 cards, 15
ABSENT.**

---

### WORLD — what is out there

The durable half: `entities`, `face_prototypes`, `state.room_now`.

**W1. The room now**
`GET /api/perception/room` → `room_now.{ts, age_s, n_present, people, unknowns, names, last_present_ts, roster_frame}` and `camera.*`.
Writer `perception.room`, `state.room_now`, every ~5 s; last write
2026-09-26T03:00:48Z. All of `ROOM_NOW_WRITES` is present on the live row.
**Read `n_present` from this route, not from `/api/overview`** (S3: it nulls on
an empty room).
Links: each name in `names[]` → **W3** person page keyed on `entities.key`.

**W2. Presence over the day**
`GET /api/perception/room?hours=` → `events[]` (`ROOM_EVENTS`), plus
`GET /api/ledger?source=perception` filtered to `person.enter` (2,009 / 50 in
24 h), `person.leave` (933 / 28, carries `present_s`), `person.reappear`
(352 / 15), `person.identity_resolved` (426 / 28, carries `was_key`).
Writer perception's tracker. **The event is `person.enter`; there is no
`person.arrive`.**
Links: `key` → **W3**; `pid` → **P4**.

**W3. The people roster** *(entity page: `#/world/person/{entities.key}`)*
`GET /api/perception/person` (index) → `[{key, name, display, enrolled_by, retired_reason, pid, prototypes, first_seen, last_seen, last_seen_age_s}]`;
`?key=` for one.
Writer: `entities` rows by perception's identity stage (871 `kind='person'`
rows, 10 seen in 24 h, **1 labelled**, 5 `merged_into`), `face_prototypes` by
the enrolment bank (83 rows over 24 `person_key`s, last 2026-09-25T18:22:54Z).
`enrolled_by='conversation'` on 2 rows.
Links: `key` → this page · `prototypes` → **P5** · `pid` → **P4** ·
`name` → **R4** (that person's memory page, keyed on the `mind.people.people`
object key, which is the display name and **not** `entities.key` — the join is
by name and is lossy; state it on the card).

**W4. The object map** *(entity page: `#/world/object/{entities.key}`)*
`GET /api/perception/objects` → `objects[].{key, label, frame, yaw, confidence, source, last_seen_age_s}`, `body_yaw_deg`, `body_pose_age_s`.
Writer `perception.objects` (29,991 `kind='object'` rows, 2,237 seen in 24 h;
`yaw` set on 29,991, `frame='head_camera'` on 30,859).
**Do not plot `map_bearing_deg` or `map_range_m` (D15): `x`/`y`/`z` are NULL on
every row and always will be — `objects.py:435` writes `yaw` only.** The card
draws `yaw` against `body_yaw_deg` and says the two are not composed.
**Do not print `n` as the object count (S5):** the route scans 5,000 of 29,991.
Links: `key` → this page · a bearing → **P8** (`object_bearing?ref=`).

**W5. What changed**
`GET /api/ledger?source=perception&since=` filtered to `object.enter`
(30,023 / 2,224 in 24 h; carries `key, label, sightings, persistence, bearing_rad`),
`object.leave` (52,299 / 3,225), `scene.lighting_change` (1,304 / 125; carries
`was, now, mean`).
Writer perception's object and scene stages. The busiest feed in the store.
Links: `key` → **W4**.

**W6. The camera's eye**
`GET /api/perception/frame` (JPEG + `X-Frame-Age-S`, `X-Frame-Size`,
`X-Frame-Bound`) with boxes from `GET /api/perception/faces.json`
(`X-Faces-Age-S`).
Writer: perception's frame snapshot, behind `PERCEPTION_FRAME_SNAPSHOT`. The
knob's live state is read from the running process, not from this document.
Links: a box → **W3**.

**W7. Voices — ABSENT**
No route serves a voice-identity gallery. What exists: `speaker_bindings` (705
rows, last 2026-09-25T16:48:09Z; columns `key, name, face_id, confidence, bound_by, seq_floor`)
reachable only as `GET /api/state/speaker_bindings`, and ledger
`gateway/speaker_bound` (95 rows; `speaker, outcome, pid, name, confidence, faces, snapshot_age_s`).
**Prerequisite**: a `GET /api/perception/voices` that joins `speaker_bindings`
to `entities` on `face_id`, or the card reads `/api/state/speaker_bindings`
directly and accepts that `bound_by` and `seq_floor` have no documented
vocabulary. The relabel write path already exists
(`POST /api/speakers/{id}/relabel`, `{id}` = `<speaker_epoch>:<speaker_N>`).
Links: `key` → **A6** (the turn that bound it, `turns.speaker` + `.speaker_epoch`).

**W8. Faces banked as pictures — ABSENT, and stays absent**
`GET /api/perception/gallery` answers **503 by design**: no face crop is
persisted anywhere; `face_prototypes.embedding` is 2,048 bytes of float32 and
is never rendered. **Prerequisite** is not a route but a decision to store face
images of people in Ryan's house. `GET /api/perception/mint-crop?pid=&which=`
serves the one crop that exists and **403s for a pid belonging to a named
person**. The card's job is to say why the gallery is empty.

---

### PERCEIVE — what it is making of it

**P1. The tick**
`GET /api/ledger?source=perception` filtered to `tick_summary` (18,706 /
1,610 in 24 h, one per window; last 2026-09-26T03:01:34Z) →
`ticks, frames_in, frames_fresh, frames_unchanged, in_hz, fresh_hz, pull_hz, camera, camera_ok, camera_dark_s, camera_frozen_s, last_seq, decoder, decoder_device, connection`,
`stages{fetch,pose,detect,identify,assign,update,objects,gist,sev,room,gaze,faces_feed,publish,total,decode}`,
`stage_counters{…}`, `faults{dark, errors, reports, restart_requests, restart_suppressions, overruns, store_writes}`,
`store{calls, failures, consecutive_failures, ok, last_ok_ts, last_failure}`.
Writer perception's tick loop. `store.*` exists because perception once dropped
153,876 `room_now` writes and reported only a per-tick WARNING.
Links: `faults.*` → **P3** · a stage → nothing (no stage page).

**P2. The scene gist**
`state.room_now.gist.{ts, age_s, tier, etag}` via `GET /api/perception/room`,
and ledger `perception/gist_call` (16,288 / 1,594 in 24 h; `ok, tier, call_ms, encode_ms, jpeg_bytes, etag, prompt_tokens, completion_tokens, finish_reason, chars, every_s, aborted, error`)
plus `gist_skipped` (456 / 15; `reason, detail, skipped_slots, since_last_call_s, last_good_age_s`).
Writer `perception.gist`, ~66 calls/h.
**`gist.text` is scene text — show `chars`, `age_s`, `tier`, `etag`, never the
line.** Use `gist.age_s` off `room_now`, not `/api/overview`'s `gist_age_s`,
which ages the ledger row rather than the published gist.
Links: `tier` → **A8** (engine health).

**P3. Camera faults**
`GET /api/perception/faults?hours=` → hourly buckets `{hour, dark, frozen, transport, recovered, self_heal}`, episodes, `fault_states` (the page's word → the store's: **`transport` is `error`** in the rows).
Writer `ingest_head`'s `CameraHealth` (`camera_fault` 2,049, `camera_recovered`
28). **Last fault 2026-09-24T00:40:50Z; 0 in 24 h** — the card states its
window or a zero is unreadable.
Links: an episode → nothing today; `since` would key a fault page.

**P4. SEV — what is happening** *(entity page: `#/perceive/sev/{sev_event.id}`)*
`GET /api/ledger?source=perception` filtered to `sev_call` (1,977, **all 1,977
in the last 24 h** — a writer that started yesterday; `describe_n, result_class, non_event_reason, form, raw_chars, event_chars, call_ms, prompt_tokens, completion_tokens, trigger, fire_at, gate_motion, motion, clip_frames, clip_bytes, tier, priority`)
and `sev_event` (6,480 / 844; `id, kind, actor{name,confidence,source}, interval{onset,end,fired_at,clip_s}, trigger, salience, novelty, novelty_sim/prior/mode, motion, motion_norm, motion_metric, vl_score, passed_floor, emitted, confirmed, keyframe, tier, priority, clip{frames,fps,duration_s,billed_frames,bytes,wh,mux_ms}, egomotion{…}`),
plus `sev_held` (75/8), `sev_aborted` (73/10), `sev_silent` (425/6),
`sev_recovered` (91/4), `sev_paused`/`sev_resumed` (3/3 each),
`sev_dropped` (2,269, **0 in 24 h, last 2026-09-24**).
**`sev_event.text` and `.doing` are scene text.** The card shows `kind`,
`salience`, `novelty`, `vl_score`, `passed_floor`, `emitted`, `confirmed`, the
clip's frame and byte counts, and `actor.name`'s presence — never the
description. `state.room_now.doing` is SEV's published line and is `null` on the
live row.
Links: `actor.name` → **W3** · `id` → this page · clip spend → **A9**.

**P5. The identity bank** *(entity page: `#/perceive/pid/{pid}`)*
`state['perception.persons']` via `GET /api/state/state/perception.persons` →
`theta`, `persons[].{pid, entity_key, first_seen, last_seen, visit_start, last_matched, observations, wake_fired, wake_fired_at, prototypes}`, `merged` (48 pids).
Writer `perception.persons`, last 2026-09-26T03:00:19Z. Plus
`state['enrolment.provisional'].pending` (writer `brain.tools.enrolment`, 1
pending, last 2026-09-23T07:16:52Z).
Links: `entity_key` → **W3** · `pid` → **W6**'s mint crop.

**P6. Wakes it decided to take**
`GET /api/ledger?source=perception` filtered to `wake` (170 / 10;
`delivered, why_not, kind, identity, key, away_s, at_ts`) and `wake_delivered`
(3,787 / 241; `wake_id, wake_event, kind, spoke, why, run_id, admission`).
Writer perception's wake stage → the brain's consumer.
Links: `run_id` → **A2** · `key` → **W3**.

**P7. Gaze — ABSENT**
`state.room_now.gaze` is written (`ROOM_GAZE` is in `ROOM_NOW_WRITES`) and is
`{}` on the live row; `tick_summary.stage_counters` has `gaze` and
`gaze.sink_detail`. No route shapes it and no ledger event carries a gaze
decision. **Prerequisite**: perception writes a `gaze` ledger event (target,
reason, held_s) — the counters alone cannot say what it looked at.

**P8. The reverse channel**
`GET /api/perception/object_bearing?ref=` → `found, ambiguous, ref, class, kind, azimuth_rad, elevation_rad, bearing_conf, n_matches, description, object_id, instance_id, last_bearing_age_s, located, yaw_deg, azimuth_deg`;
`GET /api/perception/attention/refresh_target?long=` → `found, yaw_deg, presence_confident, mode, ref`.
Writers: `entities` + `state.room_now`. Three fields are structurally null and
the card says so: `elevation_rad` (no pitch in the store), `description` (no
characterisation pass), and `bearing_conf` **is persistence, not a detector
score** (`objects.py:433` writes `confidence = persistence`).
The person branch is behind `PERCEPTION_OBJECT_BEARING_PERSONS` (default off,
read from the **brain's** env); the card reads the flag from
`/api/health` or the running process, never from this document.
Links: `object_id` → **W4** · `class` → **W4** · pull counts → **A8**.

**P9. Trackers and pose per detection — ABSENT**
`tick_summary.stage_counters` has `persons.tracker`,
`persons.tracker.camera_motion`, `persons.ledger`, `pose` as counter objects,
and nothing publishes a per-track row. **Prerequisite**: a perception ledger
event per track update (track id, age, camera-motion compensation applied), or
a `state.trackers_now` row on the `room_now` model. Counters cannot answer
"which track is this".

---

### FEEL — how it is

**F1. Mood now**
`GET /api/mind/affect` → `now['mind.mood']` (the whole row) — read
`valence`, `arousal`, `label`, `suggested_emotion`, `energy`, `bored`,
`frustration`, `stance.bands`, `stance.vector`, `empty_since`, `last_engaged_at`.
Writer `mind.mood`, `state['mind.mood']`, last 2026-09-26T03:00:19Z.
**`state['mind.mood']` really does carry `valence` and `arousal`** (the `v`/`a`
abbreviation is the *ledger* row's). **`emotion` does not exist (D9): the field
is `suggested_emotion`.** `mood_line`, `why`, `day_offset_why`, `stance.line`
are prose.
Time panel: `/api/series/mood.valence`, `/api/series/mood.arousal`.
Links: `recent_nudges[].source` → the source's page.

**F2. Mood over time**
`GET /api/mind/affect?days=` → `recent[]` and `daily[]`, each
`{ts, at, source, v, a, label, bored, drives}`.
Writer ledger `source='mood'`, event `mood_history`, 1,481 rows / **103 in 24 h**;
`$.v` and `$.a` resolve on 1,481 of 1,481, `$.valence`/`$.arousal` on **0**.
**`marks[]` is empty for ever (D11)** — the card must not draw an episode lane
off it. Episodes are in `state['mind.mood'].episodes` (live row: one, `angry`)
and `day_felt` (14 dated numbers).
Time panel: `mood.valence`, `mood.arousal` — the two series in the catalogue
that work.

**F3. Drives**
`GET /api/state/state/mind.drives` → `levels{social, restless, competence}`,
`chronic{social, restless, competence}`, `ts`. Writer `brain.mind_loop`,
last 2026-09-26T02:55:19Z.
**Not `/api/overview`'s `feel.drives` (S2), which publishes `{"ts": epoch}`.**
Say on the card which vocabulary is shown: `mind.drives` is
social/restless/competence; `state['mind.need_lane'].levels` is a **different
triple** (connection/stimulation/growth, with `bands`, `discounted`, `lane`,
`acted_at`; writer `brain.mind_loop`, last 2026-09-26T03:00:41Z).
Links: a drive → **T2** (the route decision that spent it).

**F4. Soma — the body's vitals**
`GET /api/mind/affect` → `now['mind.soma']` → `vitals{sight, room-sense, mind, memory-pressure, disk}` (ten fields each), `intent_seen{intended, anchor_ts}`, `last_tick_ts`.
Writer `mind.soma`, state row last 2026-09-26T02:55:19Z. Its **ledger**
(`source='soma'`, event `beat`) last wrote 2026-09-23T02:51:57Z, 15 rows, 0 in
24 h — so a beat feed is stale while the state row is live. `beat.text` is prose.
Links: `vitals.sight` → **P1** · `memory-pressure`/`disk` → **A8**.

**F5. Rest and wakefulness**
`GET /api/state/state/rest` → `{w, resting, depth, ts, reason}`, writer
`brain.turn.gates`, last 2026-09-26T03:00:40Z; plus
`state['mind.rest_beats']` `{resting, ts, at}` (writer `mind.residents`) and
ledger `gateway/body.rest` (2,662 / **380 in 24 h**; `reason, w, depth, resting, sent, tau_s, mode`).
**`rest.state` and `mind.rest_beats.beats` do not exist (D8, D10) — use
`resting`/`depth`/`w`.**
Time panel: none. `body.rest` at 380 rows/24 h is the natural series and is
**not in the catalogue** — see §3.

**F6. Taste**
`GET /api/mind/affect` → `now['mind.taste']` → `line`, `concept_line`,
`targets` (empty on the live row), `version`. Writer `mind.taste`, last
**2026-09-25T08:46:17Z** (nightly). `line` and `concept_line` are prose: show
`chars` and the age.
Links: nightly age → **R2**.

**F7. Associations and appraisal — partly ABSENT**
What exists: ledger `source='appraiser'`, event `appraisal` (2,092 / 81; last
2026-09-25T17:26:57Z) → `appraisal{salience, drive, suggest, impulse, addressed, felt_unnamed_gist, felt_unnamed_conf, instantiates_id, instantiates_conf}`, `tier, priority, timeout_s, max_tokens, latency_ms, ok`,
and the same shape live in `state['mind.appraisal']`.
What is ABSENT: a **prosody** counterpart (RRRobot's Settings prosody has
nothing here — no state row, no ledger source, no knob beyond `tts.*`) and an
association graph. **Prerequisite for prosody**: a `tts_prosody` ledger event
or `state.voice.prosody` row written by the TTS path;
`gateway/tts_trace.clauses[]` has `onset_level_db`, `head_max_db`,
`head_trim_ms`, `tail_ms`, `pause_applied_ms`, which is the raw material and is
per-clause, not a setting.
Links: `appraisal.drive` → **F3** · `tier` → **A8**.

---

### THINK — what it decided

**This is the domain the research draft got most wrong, because B.1–B.3 landed
four Think fields that read keys no writer writes (D4, D5, D6, D7).**

**T1. The loop's state**
`GET /api/state/state/mind.loop` → `{ts, at, state, why, brief_key}`, writer
`brain.mind_loop`, last 2026-09-26T03:00:41Z (**the freshest Think source**).
Plus `state['mind.route']`'s cadence counters
(`last_act_at, last_feel_at, last_tick_at, acts, feels, notes, acts_today, told_silent_at, mood_gain, taste_gain, affect_mult`).
**Use this, not `/api/overview`'s `think.route_last` (D4).**
Links: `brief_key` → **T2**.

**T2. Route decisions** *(entity page: `#/think/decision/{ledger.id}`)*
`GET /api/mind/route` → `decisions[]`.
Writer ledger `source='route'`, event `decision`, 1,980 rows / 81 in 24 h, last
2026-09-25T17:26:57Z.
**Of the 13 fields this route projects, 7 are null on all 1,980 rows (D12, D13):
`decision`, `channel`, `reason`, `floor`/`floor_score`, `route_pressure`,
`identity_gates`, `run_id`, `session_id`, `speaker`, `intent`.** The card reads
the six that resolve — `why`, `impulse`, `drive`, `salience`, `pressure`,
`gates` — and adds `suggest`, `tier`, `act_pressure`, `drive_net`, `need_gain`,
`dampers{recency, quiet, told_silent, conversing, resting, total}`,
`effects{tier, feel, moment, curiosity, spiked}`, which the row carries and the
route drops. **`suggest` is the decision label.**
No cross-link to a run is possible from this row: the join does not exist.
Links: `drive` → **F3** · `gates.*` → **A5**.

**T3. Intents** *(entity page: `#/think/intent/{intents[].id}`)*
`GET /api/state/state/mind.route_intents_durable` → `intents[]`
`{ts, date, speaker, text, intent, when_hint, status, id, due, resolved_on}` —
17 on the live row, writer `mind.intentions`, last 2026-09-25T08:45:56Z; and
`state['mind.route'].intents[]` `{ts, speaker, text, intent, fulfilling, fired, _key}`
for the live one. Ledger `source='intent'`: `intent_call` (40 / 25),
`reconcile` (18 / 1).
**`/api/mind/domain/intentions` returns nothing: the whitelist maps it to
`state['mind.intentions']`, which has no row (D5).** Either the whitelist
entry is repointed at `mind.route_intents_durable` or this card reads
`/api/state/` directly.
**`intents[].text` is Ryan's words** — show `intent`, `status`, `when_hint`,
`due`, `resolved_on`, `speaker`, and the text's length.
Links: `speaker` → **W3** · `status` → **R2** (the night that reconciled it).

**T4. Preoccupation** *(entity page: `#/think/concern/{concerns[].id}`)*
`GET /api/state/state/mind.preoccupation` → `concerns[]`
`{id, concern, beat_ids, strength, born, last}` (2 live), `last_nightly{date, kept, dropped, alive}`;
ledger `source='preoccupation'` `reflective_pass` (612 / 53, last
2026-09-26T02:34:38Z) and `reflective_nightly` (18 / 1).
**`/api/mind/domain/preoccupation` reports `n: 0` for ever (D6): it reads
`body['text']` and the writer writes `concerns[]`.** Repointing it is a
one-line fix in `domain_views.MIND_DOMAINS` and it is the card's prerequisite.
`concern` and `reflective_pass.text` are prose: `chars`, `strength`, `born`,
`last`, and the beat count.
Links: `beat_ids` → **R3** (the episode's beats).

**T5. Curiosities** *(entity page: `#/think/curiosity/{state.key}`)*
Two sources, and the route reads neither correctly:
`state['mind.curiosity']` → `{top_question, top_salience, ts, resolved_refractory{…25}}`
(writer `mind.curiosity`, last 2026-09-26T03:00:19Z) plus
`state['mind.curiosity_decay']` `{ts, at, decayed, abandoned, over_cap}`;
and the curiosities themselves as **individual `state` rows keyed
`curiosity.<slug>`** (~170 rows, reachable as
`GET /api/state/state?where=…` over `READABLE_TABLES`).
`GET /api/mind/domain/curiosity` reads `body['items']` — **there is no `items`
list**, so it returns `n: 0` for ever.
Ledger: `memory/note_curiosity` (581 / 53, last 2026-09-26T02:34:38Z; carries
`question`).
**The row KEYS are slugified from the conversation (§1d): count them by prefix,
never list them.** `top_question` is prose.
Prerequisite for a real card: `domain_views` gains a `state`-prefix scan
(`key LIKE 'curiosity.%'`) returning `{key_sha, salience, born, age_s}` — a
count and a distribution, no keys.
Links: `resolved_refractory` key → nothing (it is a key, not a link).

**T6. Rhythm**
`GET /api/state/state/mind.rhythm_now` → `{ts, cell, expected{presence_p, music_p, heard_per_hr, n, music_n, class, source}, observed{present, music_recent, heard_30m}, deviations, deviations_raw, confidence, v}`.
Writer `mind.rhythm`, last 2026-09-26T03:00:20Z. Baseline in
`state['mind.rhythm_baseline']` (`cells_coarse`, `class_means`, `days_folded`),
last **2026-09-13T08:45:04Z** — the fold has not run in 13 days, which the card
must show as the baseline's age.
`/api/overview`'s `think.rhythm_cell` is correct (`cell` exists).
Links: `cell` → this page's cell view.

**T7. Prediction**
`GET /api/state/state/mind.predict` → `skill{n_scored, llm_brier, null_brier, consume_eligible, disagree}`, `history[]` (400 rows, `{id, ts, cell, llm, null, occurred, disagree}`), `surprises[]` (`{event, ts, at, p}`), `open[]`, `consumable{…}`, `last_nightly{…}`.
Writer `mind.predict`, last 2026-09-26T03:00:20Z. Ledger `source='predict'`:
`predict_consume` (4,421 / 316), `predict_scored` (1,723 / 94),
`predict_forecast` (1,723 / 92; `p{}` and `null{}` over seven observables —
`music_start, leaves_room, arrives, exchange, desk_activity, quiet, drinks`),
`predict_nightly` (18 / 1).
Time panel: a rolling-Brier series over `predict_scored`'s `llm` and `null` —
**not in the catalogue** (§3). `history[]`'s 400 in-row points draw it without
a series today.
Links: `cell` → **T6** · an observable → **W5**/**P4**.

**T8. Opinions, beliefs, reveries, goals, interests — ABSENT as served**
`GET /api/mind/domain/{opinions|belief|reverie|goals|interests}` returns
nothing usable on any of the five:
· `opinions` → `state['mind.opinions'].opinions` is an **object**, not a list
  (`{}` live, plus `archived: []`; writer `mind.becoming`, last
  2026-09-25T08:45:00Z) → the route reports `absent`.
· `belief` → the route reads `beliefs`; the row has `conjectures{}` and
  `marginals{}` (writer `mind.belief`) → `absent` for ever.
· `reverie` → the route reads `items`; the row has only
  `last_nightly{date, faculty, live_arms, cap}`; the reveries are `state` rows
  keyed `curiosity.reverie-<id>`.
· `goals`, `interests` → **no state row exists at all.** They live as *gap
  text* inside `state['mind.becoming'].gaps.{goals, interests, curiosity}` and
  as `digest.intentions`.
**Prerequisites**, one per item: `MIND_DOMAINS` maps `opinions`→`opinions` as a
dict-of-id, `belief`→`conjectures`, `reverie`→ a `state` prefix scan; and
`goals`/`interests` need a writer — the nightly `nightly:self_intentions` and
`nightly:opinions` jobs exist (`jobs` keys) but no goals or interests state row
is written by anything in this store.

**T9. The inner voice / monologue stream — ABSENT**
There is no monologue route and no monologue ledger event. The nearest
material: `state['mind.reflective']`'s six `last_*_at` stamps (writer
`mind.residents`, last 2026-09-26T02:48:13Z), `state['mind.utterances']`
`{cursor, items, ts, mined}`, `state['mind.loom'].last_nightly`,
`state['mind.proposal.{moment,reflective,ritual}']` (last 2026-09-19,
2026-09-13, 2026-09-07 respectively — three stopped writers).
**Prerequisite**: a ledger source for the reflective faculties' per-pass
output, comparable to `preoccupation/reflective_pass`, which only
`preoccupation`, `loom` and `reverie` write today (and `loom`/`reverie`'s
`reflective_pass` last fired 2026-09-24).

---

### ACT — what it did

**A1. The conversation**
`GET /api/turns?session=&since=` → `turns[]` columns
`id, ts, writer, session_id, turn_seq, role, text, speaker, speaker_epoch, source, run_id, speech_outcome, spoken_ms, chunks, source_proposal_run`.
Writer the gateway. 7,605 rows, 36 sessions, last 2026-09-25T18:19:07Z.
Census: `role` user 3,926 / assistant 3,679; `source` voice 3,647, overheard
16, NULL 3,942; `speech_outcome` spoken 1,230, cancelled 443, cut 198,
silent 57, NULL 5,677.
**`text` is the transcript. The card shows `chars`/`words`, `role`, `speaker`,
`speech_outcome`, `spoken_ms`, `chunks` — never `text`.** A population about
Ryan's turns excludes bench sessions by `session_id` first.
Links: `run_id` → **A2** · `speaker`+`speaker_epoch` → **W7** · `session_id` → **A7**.

**A2. Runs** *(entity page: `#/act/run/{runs.run_id}`)*
`GET /api/runs?since=&session=&run_id=` → `runs[]` columns
`id, ts, run_id, session_id, state, admission_priority, gate, ttft_ms, total_ms, prompt_tokens, cached_tokens, completion_tokens, error`
plus the two derived fields.
Writer the gateway. **11,606 rows = one per state TRANSITION**, 36 sessions.
`trigger` is derived from `turns.source` on a `run_id` join: **the live
vocabulary is `voice` (3,647) and `overheard` (16) only — there is no `web`**,
which the contract lists. A better writer already exists:
`gateway/turn_admitted.trigger` (443 rows), which also carries `n_present`,
`n_present_fresh`, `commit_source`, `merged_fragments`, `turn_id`, `turn_seq`.
`was_silent` = `state == 'SILENT'` (15 rows all-time, **0 in 24 h**) or
`speech_outcome == 'silent'` (57 turns) — the second clause is what carries it.
**Count runs by `count(distinct run_id)`, never by rows (S6).**
Links: `run_id` → this page · `gate` → **A5** · `session_id` → **A7** ·
tokens → **A8**.

**A3. The turn's timing marks** *(entity page: `#/act/marks/{ledger.id}`)*
`GET /api/ledger?source=gateway` filtered to `turn_marks` (10,237 / **87 in 24 h**)
→ `anchor`, `anchor_ts`, `transcript_chars`, `transcript_words`, `pcm_bytes`,
`pcm_seconds`, `sample_rate`, `stt_source`, `second_pass_ms`,
`streaming_chars`, `second_pass_chars`, `texts_differ`,
`second_pass_truncated`, `mic{…16 fields}`,
`marks_ms{attach, floor, first_delta, first_clause, first_audio, last_audio, first_heard}`,
`chain{…19 fields incl. eos_to_first_heard_ms}`, `heard{…}`.
Writer `gateway_voice/marks.py:build_turn_marks_row`.
**`pcm_seconds` and `pcm_bytes` both have writers and resolve on 10,237 of
10,237** — the historical `pcm_sec` fault was the reader's spelling, and both
real names are live. `second_pass_ms` resolves on **21 rows, all 21 inside the
last 24 h** (task 108's writer, one day old).
**`$.first_heard_anchor` resolves on 0 of 10,237 (D1): the field is `$.anchor`,
and its value census is ten anchors, not two.**
Time panel: see §3 — the two `first_sound.*` series are dead and the fix is a
field name.
Links: `run_id` → **A2** · `stt_source` → **A8**.

**A4. Speech and its audio**
`GET /api/mind/speech?date=` → `sessions[]` with per-turn
`{id, at, role, speaker, text, speech_outcome, spoken_ms, chunks, mark, gate, reason}`
and `totals{attempted, heard, spoken, cut, cancelled, silent, no_run}`.
**This route returns `turns.text` verbatim — a card built on it selects the
fields it needs by name and never renders `text`.**
`no_run` is 0 on every day (D14): `turn_null_run` has never been written and
all 3,615 gate rows carry `admit: 1`.
Second source: ledger `gateway/tts_trace` (2,024 / 42) →
`totals{clauses, chunks, bytes, audio_seconds, t_first_request_ms, t_engine_first_byte_ms, t_first_chunk_ms, t_last_chunk_ms, t_last_sent_ms, produce_ms, audio_s_per_wall_s, wall_s_per_audio_s}`
and `clauses[]` (with `text` — **the robot's reply**; read `chars`,
`emit_reason`, `terminal_mark`, `pause_ms`, `onset_ms`, `head_trim_ms`).
Also `gateway/speech_outcome_set` (89 / 38), `gateway/turn_cut` (370 / 32 —
**`partial` is his transcript, never read it**), `gateway/speech_cancelled`
(187 / 34), `gateway/speech_dropped` (127 / 5).
Time panel: `/api/series/second_pass.ms`.
Links: turn id → **A1** · `run_id` → **A2**.

**A5. Admission and the gate**
`GET /api/ledger?source=gateway` filtered to `$.kind == 'gate'` (**3,615 rows,
32 in 24 h, no `$.event` key at all**) → `session_id, speaker, trigger, admit, gate, reason, trace, modes, rest, ms`.
`gate`'s vocabulary is a composed string —
`presence:<…> rest:<…> floor:<…>`; the top values are
`presence:no-perception rest:awake floor:solo` (1,289),
`presence:daemon-stale … floor:solo` (861),
`presence:present … floor:solo` (846).
**Every one of the 3,615 rows has `admit: 1`.** Plus
`gateway/turn_admitted` (443 / 45) and `gateway/turn_request` (285 / 81:
`tier, body_sha, system_sha, directive_chars, directive_sha, tool_count, thinking, thinking_budget, max_tokens, priority, messages[].{role,chars,sha}, history_row_ids, fold{…22}, room_block{chars, sha, scene_chars, scene_sha}`).
Note `turn_request` carries **only shas and lengths** of the prompt, by design.
Links: `run_id` → **A2** · `fold` → the Prompt view · `presence:` → **W1**.

**A6. The body**
`GET /api/ledger?source=gateway` filtered to `body.pose` (**413,337 rows,
24,237 in 24 h** — 92 % of that source; `ts, moving, was_moving, held_s, yaw_deg, pitch_deg, pose_seq`),
`body.rest` (2,662 / 380), `body.emotion` (536 / 39:
`sent, tags, mapped, dropped, capped, anchored, immediate, alpha`),
`body.sfx` (393 / 111: `bank, variant, stop, frame_ts`),
`body.speaker` (78 / 39); live pose in `state.body_pose`
`{ts, yaw_deg, pitch_deg, moving, received_at, pose_seq}` (writer `brain.body`,
last 2026-09-26T03:00:49Z).
**`body.pose`'s volume is why every `source='gateway'` scan is 92 % pose (S9).**
Links: `yaw_deg` → **W4** · `run_id` → **A2**.

**A7. Sessions and the day** *(entity page: `#/act/session/{session_id}`)*
`state['session_id']` (a bare string; writer `brain.scheduler`) and
`state['day_boundary']` `{at, service_day, session_id, previous_session_id, boundary_seq}`,
last 2026-09-25T11:00:00Z — **04:00 local, which is the day a card must count
against, not UTC midnight (S6)**. Sessions also from
`select distinct session_id from turns` (36).
Write path: `POST /api/session/reset`.
Links: `session_id` → this page · `previous_session_id` → this page.

**A8. Engines, tools and health**
`GET /api/health` → `ts, status, uptime_s, versions{brain, python, schema, console_api}, brain, units[], store, integrations, tools, prefix{tokens, block, tools, warm, realign, prelude, rewarm}, gates, mind, decode_pacing, recall, voice, perception, pulls, events`.
`units[]` covers `tier_a` (`tier-a-vllm.service`, :8000), `tier_b`
(`tier-b-vllm.service`, :8004), `tts` (`tts-qwen3-vc.service`, :8013), `stt`
(`stt-nemo-speech.service`, :18801), `brain`, each with `load_state`,
`active_state`, `sub_state`, `enabled`, `result`, `main_pid`, `restarts`,
`since`, `systemctl_rc`.
**`perception.available` is `false` by design and its `reason` was corrected on
2026-09-25 (task 111 A.2)** — the old text said no perception process exists,
which had been false since 2026-09-12. Perception is **not** in `UNITS`, so
`/api/health` cannot say whether it is up; its liveness is read from the rows
it writes (`tick_summary`, last 2026-09-26T03:01:34Z). A Perceive freshness
pill reads that, never `health.perception`.
**`health.pulls` is stale: `console/pull_counters` last wrote
2026-09-17T07:43:58Z (§1c).**
Also `GET /api/knobs` → 15 knobs: `gate.floor`, `gate.floor_theta0`,
`gate.presence`, `gate.rest`, `robot.beeps`, `robot.mute`, `robot.volume`,
`tts.instruct`, `tts.speed`, `tts.voice`, `tts.volume`, `turn.decode_pacing`,
`turn.max_tokens`, `turn.recall_deadline_s`, `turn.tool_max_iterations`.
Links: a unit → nothing (no unit page) · a knob → the Knobs view.

**A9. Tools and clip spend**
`GET /api/state/tool_calls` → `id, ts, run_id, name, arguments, result, ms, error`
(430 rows, last 2026-09-25T16:46:25Z). **`arguments` and `result` carry text:
show `name`, `ms`, `error`, and a count per name.** Plus ledger
`gateway/tool_loop` (3,761 / 45: `tools_offered, iterations, calls, ms, cap_hit, final_no_tools, truncated, max_iterations, tool_deltas_seen, tool_deltas_dropped, request1_finish_reason, opens_with_promise`)
and `gateway/recall` (3,760 / 43: `hits, legs, chars, embed_ms, query_ms, total_ms, deadline_s, truncated`).
Clip spend: `perception/sev_call.{clip_frames, clip_bytes}` and
`sev_event.clip.{frames, fps, duration_s, billed_frames, bytes}`.
Links: `run_id` → **A2** · `name` → this card's per-tool page.

**A10. Rituals and compulsions — ABSENT as a route**
`state['mind.rituals']` → `rituals[]` (2 live) with
`{id, title, prompt, trigger, status, relationship, origin, created_by, warmth, priority, cooldown, occasions, honor_days, last_occasion_at, last_honor_at, skip_recent, pending, first_seen, last_fired, last_honored, confirmed_at, created}`,
`seen{}`, `log[]`; writer `mind.rituals`, last 2026-09-25T08:45:51Z; ledger
`source='rituals'` event `review` (18 / 1: `changes, authored, minted, people_in_digest, active`).
Reachable only through `GET /api/state/state/mind.rituals`.
**Prerequisite**: a `GET /api/mind/rituals` that projects the list without
`title` and `prompt` (both prose), or the card reads `/api/state/` and projects
client-side — which puts the prose over the wire, so the route is the right
answer.
Links: `relationship` → **W3** · `last_honored` → **R2**.

**A11. Backend / model switching — ABSENT**
`/api/health`'s `units[]` and `versions` show which engines are up; **nothing
switches one.** `POST /api/robot/{action}` covers `start, stop, deploy, volume,
mute, unmute, restart, beep` — the robot app, not the engines. Ledger
`gateway/models_lock_engine_disagree` (52 / 11, last 2026-09-25T23:27:05Z) is
the only model-identity signal.
**Prerequisite**: a tier→model mapping row (`state.models_lock` or a knob per
tier) plus a write path; a switch is a unit restart and therefore not a console
read.

*(Act's count in the header is 9 excluding A10 and A11's numbering overlap: A1–A9 are the built cards, A10 and A11 are the two ABSENT.)*

---

### REMEMBER — what it keeps

**R1. Lately**
`state['mind.episodic']` → `lately`, `lately_line` (prose: length and age),
`version`, `last_thread_merge`, `last_heat_date`.
Writer `mind.episodic`, last **2026-09-25T08:46:17Z** (nightly).
Links: → **R3**.

**R2. The night** *(entity page: `#/remember/night/{date}`)*
`GET /api/mind/night?date=` → `faculties[]`
`{faculty, key, status, start, end, ms, calls, tokens, outcome, gaps, deps}`,
`weekly`, `digest`, `daily_digest`, `speech`, `missing`.
Writer the scheduler's `jobs` rows: **392 rows over 52 distinct keys**, last
`last_end` 2026-09-26T03:01:51Z. `nightly:` keys (22) are
`becoming, belief, briefing, concepts, curiosity, daily_digest, episodic, intentions, loom, mood_integrate, music, opinions, people, predict, preoccupation, replay, reverie, rhythm_fold, rituals, self_intentions`,
plus `weekly:eras`, `weekly:reflect` and the `nightly_once`/`nightly_resume`/`nightly_window`/`boundary_0400` controls.
`digest` is `state['mind.becoming'].digest` — **all eight of its fields are
prose about Ryan's day** (`day_summary, events, people, emotional_texture, themes, reactions, questions, intentions`); the card shows the per-field **word counts**, which `becoming/digest`'s ledger row already carries as `fields{…}` (18 rows / 1).
`daily_digest` = `state['mind.daily_digest']` `{date, rows{around, music, mood, news, objects, speech}, line, quiet}` (writer `mind.music`).
Links: `faculty` → the faculty's own domain card · `date` → this page ·
`gaps` → **T8**.

**R3. Episodes and threads** *(entity pages `#/remember/episode/{date}` and `#/remember/thread/{thread_key}`)*
`state['mind.episodic']` → `episodes[]` (16 live) `{date, summary, beats, who, firsts, texture, learned, salience, threads}`,
`threads{}` (5 live, ten fields each), `marks[]`;
`state['mind.episodic_archive']`; ledger `source='episodic'` event `episode`
(17 / 1: `ok, date, salience, beats, who, dropped, firsts, marks, curated{touched, threads}, dormant, merged, heated, gap`).
**`summary`, `beats`, `learned`, `texture` are prose** — show `salience`, the
beat count, `who`, the thread names, and the dates.
Links: `date` → **R2** and → **A7** (that day's session) · `who[]` → **R4** ·
`threads[]` → the thread page.

**R4. People remembered** *(entity page: `#/remember/person/{name}`)*
`state['mind.people']` → `people{}` — an **object of 12** keyed by display name
(`ryan`, `someone`, and ten `anon <hex>`), sixteen fields each; `forgotten[]`;
`state['mind.people_archive']`; ledger `source='people'` event `nightly`
(18 / 1: `date, people, seen, curated, seeds, people_run`).
Writer `mind.people`, last 2026-09-25T08:45:50Z.
**This is 12, and `entities` `kind='person'` is 871 (1 labelled).
`/api/overview`'s `remember.people_n` reports the entities number.** The card
names which it shows.
Links: the key → **W3** *(a join by display name to `entities.label`, lossy —
the card says so)*.

**R5. Becoming**
`GET /api/mind/night` → `digest`, plus `state['mind.becoming']` →
`date, generated_at, persona, integrated{mood, relationships, rituals, intents, episodic, self_intentions, concepts}`, `gaps{curiosity, goals, interests, lived, relationships, episodic, self_intentions, concepts}`.
Writer `mind.becoming`, last 2026-09-25T08:46:17Z. Ledger `source='becoming'`:
`digest` (16/1), `opinions` (18/1), `daily_digest` (18/1), `concepts` (18/1),
`mood_day_offset` (17/1), `thin_day` (2/0), `comprehend_failed` (1/0).
All of `integrated` and `gaps` is prose: lengths and the age.
`/api/overview`'s `remember.becoming_date` is correct (`date` exists).
Links: `date` → **R2** · `gaps.{goals, interests}` → **T8** *(the only place
goals and interests exist)*.

**R6. Reflection and drift**
`state['mind.reflection']` → `portrait{who_ive_become, voice, cares_about, learned}`, `changed`, `drift[]` `{value, observed, nudge, severity}`, `realign[]` `{value, nudge, severity, expires_at}`, `last_review`, `reviewed_week`, `at`.
Writer `mind.reflect`, last **2026-09-21T08:45:29Z** — five days ago; the
`weekly:reflect` job is the writer and the card shows the review's age.
All prose: show `severity`, `value`, counts and ages.
Links: `reviewed_week` → **R2** · `realign[].expires_at` → **T2**.

**R7. Things and semantic memory — ABSENT**
Two halves, both blocked:
· `embeddings` (a `sqlite-vec` vec0 virtual table; `embeddings`,
  `embeddings_chunks`, `embeddings_rowids`, `embeddings_vector_chunks00`, …)
  is **not in `READABLE_TABLES`** and cannot be counted without the `vec0`
  extension loaded (my read-only census raised
  `OperationalError: no such module: vec0`). Its consumer is
  `gateway/recall` (3,760 rows / 43 in 24 h, with `hits`, `legs`, `chars`).
· there is no `thing` kind in `entities` (S4).
**Prerequisites**: (a) an `embeddings` count/health projection on
`/api/health` or a `GET /api/memory/embeddings` that reports
`rows, last_ts, dims` without loading the extension into the console's path;
(b) if "things" is to mean anything other than objects, a writer that puts
`kind='thing'` rows in `entities` — nothing does today.
The honest card meanwhile is a **recall** card: `hits`, `legs`, `chars`,
`embed_ms`, `query_ms`, `total_ms`, `truncated` per turn, all from the ledger.

**R8. Facts — ABSENT as a route**
`state` rows keyed `fact.<person>.<kind>.<slug>` (≈20 rows: `ryan`, `reachy`,
`vg`, `justin`, `speaker-1`; kinds `pref`, `state`, `trait`, `event`,
`relation`) and ledger `memory/remember_fact` (20 rows, last
2026-09-23T15:05:38Z) and `memory/mark_moment` (107 / 9).
**The row keys are slugified from his words (§1d)** — a fact card counts by
`fact.<person>.<kind>` prefix and shows the count and the newest `updated_at`,
never the keys.
**Prerequisite**: a `GET /api/memory/facts` that returns
`{person, kind, n, newest_age_s}` tuples — a prefix aggregation the generic
`/api/state/state` route cannot do without shipping the keys.
Links: `person` → **R4** / **W3**.

---

## 3. The time panel: which series each page draws

`/api/series`'s catalogue is the authority for what exists; this table is what
it actually returns today. The rate column is **rows per 24 h — a day, not an
hour of talking** (the day is bimodal: about twenty minutes of Ryan speaking in
twenty-four hours, so an hourly rate for anything downstream of his voice is
either ~0 or ~180 and never the average).

| series | unit | catalogue rate /24 h | measured now | verdict |
|---|---|---|---|---|
| `mood.valence` | `ratio_-1_1` | 91 | **103 in 24 h**, `$.v` resolves 1,481/1,481 | **works.** Scan 8,000 over 1,481 `source='mood'` rows → whole history in one call, `truncated: null` |
| `mood.arousal` | `ratio_0_1` | 91 | **103**, `$.a` 1,481/1,481 | **works** |
| `run.total_ms` | `ms` | 46 | **45 in 24 h** (FINAL only), 45 distinct `run_id` | **works**, one point per run. `truncated` reads `"scan"` always (S8) |
| `run.ttft_ms` | `ms` | 46 | **90 in 24 h** | **two points per run** (STREAMING + FINAL); the rate is 2× the catalogue's (S10) |
| `second_pass.ms` | `ms` | 21 | **21, all 21 inside the last 24 h** | **works, and its whole population is one day old.** Reach ~21 h, not 380 days (S9) |
| `first_sound.speech_end` | `ms` | 91 | **0** | **DEAD (D1)**: `$.first_heard_anchor` and `$.speech_end_to_first_heard_ms` are keys no writer writes |
| `first_sound.attach` | `ms` | 91 | **0** | **DEAD (D2)** |

**Per-page assignment.**

| page | series it can draw today | ABSENT series, with the prerequisite |
|---|---|---|
| World | **none** | a presence series. Prerequisite: a `SERIES` entry over ledger `source='perception'` `person.enter`/`person.leave` (2,009/933 rows) or over `room_now.n_present` sampled — the latter needs a writer, the former only a catalogue entry and an event filter |
| Perceive | **none** | a gist-rate and a SEV-rate series. Prerequisite: `SERIES` entries over `perception/gist_call.call_ms` (16,288 rows, 1,594/24 h) and `sev_event.{salience, vl_score, motion}` (6,480). The rows exist; only the whitelist entry is missing |
| Feel | `mood.valence`, `mood.arousal` | a drives series and a rest series. Prerequisite: a `SERIES` entry over `gateway/body.rest.{w, depth}` (2,662 rows, **380/24 h** — the densest unexploited series in the store); drives have **no ledger row at all**, only `state['mind.drives']`, so a drives-over-time series needs a writer |
| Think | **none** | a route-pressure series over `route/decision.{salience, act_pressure, drive_net}` (1,980 rows) and a Brier series over `predict_scored.{llm, null}` (1,723). Both need only catalogue entries. `state['mind.predict'].history[]` already holds 400 in-row points a chart can use without a series |
| Act | `run.ttft_ms`, `run.total_ms`, `second_pass.ms` | `first_sound.*` once D1 is fixed; a `tts_trace` audio-latency series over `totals.{t_first_chunk_ms, wall_s_per_audio_s}` (2,024 rows) |
| Remember | **none** | nightly duration and outcome, from `jobs.{last_start, last_end, last_status}` (392 rows) — a `runs`-style column series, not a ledger one, so `_runs_column`'s shape is the template |

**And the scan cap is the binding constraint, not the row caps.** Every
`turn_marks`-sourced series scans 8,000 rows of `source='gateway'`, which is
92 % `body.pose`; the measured span of those 8,000 rows is **20.6 h** and it
contains **22 `turn_marks` rows**. The contract's "~88 days of reach" is wrong
by about 100×. **Prerequisite for any `turn_marks` series worth charting**: the
scan must be narrowed at the SQL layer — an indexed event column on `ledger`,
or a view per event, or `Store.query` learning a `json_extract` predicate.
Until then a `turn_marks` series is a one-day window whatever `?since=` says.

---

## 4. The cross-link map, in one place

This is what makes it an organism view rather than six dashboards. Each row is
**a name on a card → the page it opens → the id it is keyed on**.

| the name, on this card | opens | keyed on |
|---|---|---|
| `names[]` on **W1** room-now | W3 person | `entities.key` (`anon:<pid>` before a face locks) |
| `key` on **W2** presence events | W3 person | `entities.key` |
| `pid` on **W2**, **W3** | P5 identity bank | `perception.persons.persons[].pid` |
| `key` on **W3** roster | W3 person (self) | `entities.key` |
| `name` on **W3** roster | R4 person remembered | `mind.people.people` **object key = display name** — a lossy name join, not an id |
| `prototypes` on **W3** | P5 identity bank | `face_prototypes.person_key` |
| `key` on **W4** objects, **W5** changes | W4 object | `entities.key` (`obj:<class>:<n>`) |
| a bearing on **W4** | P8 reverse channel | `?ref=<entities.key or label>` |
| `key` on **W7** voices | A1 the turn that bound it | `turns.speaker` + `turns.speaker_epoch`; binding key is `<speaker_epoch>:<speaker_N>` |
| `faults.*` on **P1** tick | P3 camera faults | the fault name, then `camera_fault.since` for the episode |
| `tier` on **P2** gist, **P4** SEV, **T2** route | A8 engines | `health.units[].name` |
| `actor.name` on **P4** SEV | W3 person | `entities.label` → `entities.key` |
| `id` on **P4** SEV | P4 SEV event (self) | `sev_event.id` |
| `entity_key` on **P5** | W3 person | `entities.key` |
| `run_id` on **P6** wakes, **A3** marks, **A5** gate, **A6** body, **A9** tools | A2 run | `runs.run_id` |
| `object_id` / `class` on **P8** | W4 object | `entities.key` / `entities.label` |
| `recent_nudges[].source` on **F1** | that source's card | the source name (`mood`, `soma`, `appraiser`, `route`) |
| a drive on **F3** | T2 route decisions | `route/decision.$.drive` |
| `vitals.sight` on **F4** | P1 tick | none (a domain jump) |
| `vitals.{memory-pressure,disk}` on **F4** | A8 health | none |
| `appraisal.drive` on **F7** | F3 drives | the drive name |
| `brief_key` on **T1** loop | T2 route decisions | `mind.loop.brief_key` (no ledger join — the brief key is not on a route row) |
| `gates.*` on **T2** | A5 admission | the gate name |
| `speaker` on **T3** intents | W3 person | `entities.label` |
| `status` on **T3** | R2 the night | `mind.route_intents_durable.intents[].resolved_on` (a date) |
| `beat_ids` on **T4** concerns | R3 episode | `mind.episodic.episodes[].beats` index — **the id space is not documented anywhere; a card that links here must first establish that `beat_ids` and `episodes[].beats` share a space.** Until then it is a count, not a link |
| `cell` on **T6** rhythm, **T7** predict | T6 rhythm cell | `mind.rhythm_now.cell` (e.g. `wkdy:16`) |
| an observable on **T7** | W5 changes / P4 SEV | the observable name (`music_start`, `arrives`, …) |
| `run_id` on **A1** turns | A2 run | `runs.run_id` |
| `session_id` on **A1**, **A2** | A7 session | `turns.session_id` |
| `speaker` + `speaker_epoch` on **A1** | W7 voices | `<speaker_epoch>:<speaker_N>` |
| `gate` on **A2** runs | A5 admission | the composed gate string |
| tokens on **A2** | A8 engines | `health.units[].name` by tier |
| `stt_source` on **A3** marks | A8 engines | `stt` |
| turn id on **A4** speech | A1 the turn | `turns.id` |
| `presence:` on **A5** gate | W1 room now | none (a domain jump) |
| `fold` on **A5** turn_request | the Prompt view | `prompt_id` — **`/api/prompt` is an in-memory ring, not the store; a `turn_request` row's `body_sha` does not key a prompt.** The link is to the view, not to that row's prompt |
| `yaw_deg` on **A6** body | W4 objects | none (a frame comparison) |
| `previous_session_id` on **A7** | A7 session | `day_boundary.previous_session_id` |
| a knob on **A8** | the Knobs view | `knobs.key` |
| `name` on **A9** tools | that tool's page | `tool_calls.name` |
| `relationship` on **A10** rituals | W3 / R4 person | a display name |
| `faculty` on **R2** night | that faculty's domain card | `jobs.key` minus the `nightly:`/`weekly:` prefix |
| `date` on **R2**, **R3**, **R5** | R2 the night | the **service day** (`day_boundary.service_day`), never the UTC date |
| `who[]` on **R3** episodes | R4 person remembered | display name |
| `threads[]` on **R3** | R3 thread | `mind.episodic.threads` object key (`identity-fracture`, `robotics-dev`, …) |
| `gaps.{goals,interests}` on **R5** | T8 (the ABSENT card) | none — this link is the evidence that goals and interests have no home |
| `realign[].expires_at` on **R6** | T2 route decisions | a stamp, not an id |
| `person` on **R8** facts | R4 / W3 | display name |

**The three id spaces that do not join, and a card must say so rather than
pretend:** (1) `entities.key` ↔ `mind.people.people`'s display-name keys —
871 rows against 12, joined by a label present on **1 of 871** rows;
(2) `route/decision` ↔ any run or turn — the row carries no `run_id` or
`session_id` (D13); (3) `mind.preoccupation.concerns[].beat_ids` ↔
`mind.episodic.episodes[].beats` — no documented shared id space.

---

## 5. The research draft's section 2(c), re-checked

`docs/tasks/drafts/console-organism-view-research.md` section 2(c) was written
2026-09-25 before B.1–B.3 landed. Item by item.

**WORLD**
· "room via entities + `state.room_now` (`/api/perception/room`)" — **holds.**
· "objects are entities kind object, no crop, no instance page, a GET over
  entities is the gap" — **no longer holds.** `GET /api/perception/objects`
  landed (B.3). But the gap moved rather than closed: the new route's
  `map_bearing_deg`/`map_range_m` read `entities.x`/`y`, **NULL on all 30,862
  rows** (D15), and its 5,000-row scan sees a sixth of the objects (S5).
· "people via entities + face_prototypes (vectors only), no face image by
  design, gallery 503" — **holds**, and the `enrolled_by='conversation'` path
  has now fired twice.
· "voices: no voice-ID gallery" — **holds** (W7).
· "what-changed: perception ledger rows, no route shapes them" — **holds**
  (`object.enter`/`object.leave`/`scene.lighting_change` reachable only through
  the generic `/api/ledger`).

**PERCEIVE**
· "camera `/api/perception/frame` (off behind `PERCEPTION_FRAME_SNAPSHOT`)" —
  **holds** as a statement about the code; the knob's live state is read from
  the running process, not from a document.
· "gist written by `perception/gist.py`, no console route" — **half no longer
  holds.** `/api/overview` now exposes `world.gist_age_s` (from the ledger row,
  not from the published gist), and `/api/perception/room` has always carried
  `room_now.gist.{text, ts, age_s, tier, etag}`. There is still no gist route.
· "SEV rows (sev_call, sev_event) in the ledger via generic `/api/ledger` only"
  — **holds**, and note `sev_call`'s 1,977 rows are **all from the last 24 h**.
· "faults have a route" — **holds** (and 0 faults in 24 h, last 2026-09-24).
· "trackers, pose, activity ledger, the valve (`mind.engagement`) have none" —
  **partly wrong in a new way.** Trackers and gaze: **holds** (P7, P9). Pose:
  **no longer holds** — `state.body_pose` and `gateway/body.pose` (413,337
  rows) are the brain's pose surface and `/api/state/` reaches them. Activity
  ledger: **holds** — there is no `activity` source; the nearest is
  `sev_event`. The valve: **`mind.engagement` HAS NO ROW AND NO WRITER** (D7),
  and `/api/overview` now publishes `quiet.engagement` reading it, so the
  research draft's "has none" understated it — a route was built on a key
  nothing writes.

**FEEL**
· "mood, soma, drives, taste via `/api/mind/affect`" — **holds**, with three
  corrections: `soma`'s ledger stopped 2026-09-23, `marks[]` is empty for ever
  (D11), and `/api/overview`'s `feel.emotion`, `feel.rest` and `feel.drives`
  read keys the writers do not write (D9, D10, S2).
· "associations inside the mood ledger" — **holds** (`recent_nudges`,
  `episodes`, `day_felt` are all inside `state['mind.mood']`).
· "prosody has no counterpart" — **holds** (F7's prerequisite).

**THINK — this is where B.1–B.3 changed the picture, and not for the better**
· "route and intents via `/api/mind/route`" — **holds as a route, fails as a
  reading**: 7 of its 13 projected fields, including `decision`, are null on
  all 1,980 rows (D12, D13).
· "rhythm, predict, curiosity, opinions, intentions, reverie, loom,
  preoccupation, belief have state or ledger data and no dedicated route" —
  **no longer holds, and the replacement is worse than nothing for six of
  them.** `/api/mind/domains` and `/api/mind/domain/{name}` landed with an
  eight-name whitelist, and **all eight return nothing usable**:
  `preoccupation` and `curiosity` read a `text`/`items` key the writer does not
  write (D6, T5); `opinions` and `belief` expect lists where the rows hold
  objects; `reverie` expects `items` and the row has only `last_nightly`;
  `intentions`, `goals` and `interests` point at **state rows that do not
  exist** (D5, T8). Rhythm and predict still have no route and are the two
  richest Think surfaces in the store (`mind.rhythm_now`, `mind.predict` with
  400 in-row history points).
· "no monologue stream route" — **holds** (T9), and three of its nearest
  writers (`mind.proposal.*`) last wrote 2026-09-07, 2026-09-13 and
  2026-09-19.
· "goals and interests live only inside becoming's faculties" — **holds, and
  is now load-bearing**: `/api/mind/domain/goals` and `…/interests` were built
  as if a state row existed. It does not. `mind.becoming.gaps.{goals,
  interests}` is the only home.

**ACT**
· "conversation `/api/turns` + SSE" — **holds.**
· "runs `/api/runs` (ttft, tokens, gate; **no trigger or was_silent column**;
  silence is state SILENT and `speech_outcome` on turns)" — **no longer
  holds.** Both fields landed as derivations (B.3) and the mechanism is exactly
  what the draft described. Three notes: `trigger`'s live vocabulary is `voice`
  and `overheard` — **no `web`**, which the contract lists; `SILENT` is 15 rows
  all-time and 0 in 24 h, so `was_silent` rides on `speech_outcome`; and
  `gateway/turn_admitted.trigger` is a better source than the `turns.source`
  join.
· "robot `/api/robot/*`" — **holds.**
· "backend: health shows engines, no switch" — **holds** (A11).
· "rituals: `mind.rituals` + ledger, no route" — **holds** (A10).

**REMEMBER**
· "becoming via `/api/mind/night`" — **holds.**
· "episodic/story, people and archive, things (memory ledger + embeddings),
  reflection: data, no route" — **holds**, with one addition the draft could
  not have known: `embeddings` is a `sqlite-vec` `vec0` virtual table and is
  **not in `READABLE_TABLES`**; a read-only census of it fails with
  `no such module: vec0`, so "things" is blocked at the storage layer and not
  only at the route layer (R7).

**"Missing entirely"**
· "a composite overview poll" — **landed** (`/api/overview`), with eleven
  faults listed in §1a/§1b.
· "a bounded series feed" — **landed** (`/api/series`), with 2 of 7 series dead
  and the scan cap ~100× less reach than published.
· "trackers/pose" — trackers **holds**; pose no longer does.
· "the activity ledger" — **holds.**
· "prosody" — **holds.**
· "model switching" — **holds.**

---

## 6. What C.2 should fix before it builds a card on it

In the order that costs least per card recovered. Each is a name, not a design.

1. `series_views._first_sound`: `first_heard_anchor` → `anchor`; the
   `speech_end` value → a field that exists (`chain.eos_to_first_heard_ms` is
   the only first-heard number on the row; if the two legs are to stay
   separate, the **writer** must emit the speech_end-anchored value under a
   name of its own). Fixes 2 of 7 series. *(The contract states
   `first_heard_anchor` as the counting predicate and needs the same edit.)*
2. `overview_views`: `mute` is a scalar (S1) — this one publishes `false` while
   the robot is muted, today.
3. `overview_views`: `mind.drives` → `mind.drives.levels` (S2); `mind.mood.emotion`
   → `suggested_emotion` (D9); `rest.state` → `resting`/`depth` (D10);
   `mind.rest_beats.beats` → `resting` (D8); `mind.route.route` → the
   `route` ledger's `suggest` or `mind.loop.state` (D4); drop `mind.intent`
   and `mind.engagement` or point them at rows that exist (D5, D7); drop
   `describe` or name a real event (D3).
4. `overview_views`: the four `X or Y` fallbacks that read a legitimate 0 as
   absent (S3, S4), and the `entities` read that needs `where={"kind": …}` and
   a count query rather than a 5,000-row slice (S5).
5. `domain_views.MIND_DOMAINS`: six of eight entries name the wrong field or a
   missing row (T4, T5, T8). This is the cheapest large win in the file — six
   dead pages for six map edits.
6. `domain_views.objects`: `map_bearing_deg`/`map_range_m` come off columns
   that are NULL on every row and are not in `absent` (D15).
7. `mind_views.affect`: `marks[]`'s five event names do not exist (D11) — either
   the mark names are the writers' real ones or the field goes.
8. `mind_views.route`: seven permanently-null projections, one of them the
   headline `decision` (D12, D13).
9. `series_views`: `truncated: "scan"` fires on a complete response (S8), and
   `run.ttft_ms`'s rate is 2× what the catalogue states (S10).

**Every one of these is the same fault**: a reader naming a key by hand where
the writer names it somewhere else. The one place in this whole surface that is
provably right — `MOOD_VALENCE_KEY = "v"` — is right because
`test_the_mood_keys_match_the_writer` builds its row from `mood.history_row`
itself. That test's shape, applied per series and per overview field, is what
would have caught all fifteen.

---

## 7. Why the tests are green, in the same file that got it right

`tests/contract/test_console_series.py` holds both methods.

**Right (:153-179), `test_the_mood_keys_match_what_the_writer_actually_emits`:**
it does `from mind.mood import history_row`, builds the row with the **writer's
own function**, and asserts `series_views.MOOD_VALENCE_KEY in row`. If the
writer renames `v`, this test goes red. That is why `mood.valence` and
`mood.arousal` are the two series that work.

**Wrong (:22-29), the `_marks()` fixture:** it hand-writes
`{"first_heard_anchor": anchor, "speech_end_to_first_heard_ms": …,
"chain": {"eos_to_first_heard_ms": …}}` — the **reader's** spelling, invented
in the same change as the reader. So
`test_every_point_carries_its_own_unit` and
`test_the_two_first_sound_series_are_separate_and_never_pooled` both pass on a
row shape the gateway has never written, and the assertion
`assert body["points"], "precondition: the seeded row produced a point"`
proves only that the fixture agrees with the reader.
The live row's key is `anchor` and it takes **ten** values, not two:
`speech_end` 5,590 · `attach` 2,774 · `commit` 1,493 · `first_heard` 172 ·
`first_audio` 73 · `first_delta` 62 · `first_clause` 50 · `last_audio` 16 ·
`first_partial` 5 · `final` 2.

**The rule for C.2, and it is the only new rule this read produces:** a series'
or a card's fixture is built by **calling the writer** (`mood.history_row`,
`gateway_voice/marks.py:build_turn_marks_row`, `turn/why.py:build_null_run_row`,
`perception`'s room publisher through `row_keys`' mirrored sets), never by
writing a dict that looks like its row. Where a writer is in another package the
brain may not import — perception — the mirror already exists
(`brain/row_keys.py` + `tests/rules/test_row_keys.py` asserting the two halves
equal key for key), and a card's field goes in the read set so the round-trip
test covers it. A card whose field is not reachable from a writer's own function
or from a `row_keys` set is a card built on a string.

### The queries behind every number above

`/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/`
`c3.py` (schemas, json validity) · `c4.py` (every `state` row's field names and
types) · `c5.py` (ledger source census, runs/turns/entities census) ·
`c6.py` (event-name census per source, all-time and 24 h) · `c7.py` (payload
field names per event) · `c8.py` (the field-by-field resolution counts for every
key the served routes read). All read-only, `file:…?mode=ro`, `uri=True`.

---

## DATED CORRECTION, 2026-09-26: this plan's own method was wrong

**Caught by gx10-2 before it pushed a repair, not by me.** Two of the fifteen
"no writer has ever written it" keys are **not** invented spellings, and the
method that produced that verdict cannot tell them apart from the real ones.

**`$.first_heard_anchor` and `$.speech_end_to_first_heard_ms` are task 95 B.6's
own keys**, declared at `row_keys.py:1364-1365` and **written unconditionally at
`gateway_voice/marks.py:446-447`**. The dates settle it:

| | |
|---|---|
| the keys landed | `975fc51c`, **2026-09-25 17:48:08Z** |
| the newest `turn_marks` row | **2026-09-25T18:19:10.125Z** |
| the process that wrote it | child 3568858, started **11:11:45Z** — before the code |
| the first brain to contain the keys | child 423879, started **19:46:51Z** |
| voice turns since | **none** — Ryan stopped at 18:48 and is away |

So **no row has yet been written by a process containing the field.** My census
read `0 of 10,237` and concluded "no writer". **A young field and an unwritten key
are indistinguishable by row count**, and I checked with `IS NOT NULL`, which
cannot even tell an absent key from a present-but-null one — re-checked here with
`json_type(json,'$.key')`, which confirms the key is genuinely absent from every
row, exactly as it must be if the writer has not run.

**And the repair this plan instructed would have been worse than the defect.**
Re-pointing the series at `$.chain.eos_to_first_heard_ms` would have republished
the **attach-anchored** span as the true first-sound leg — the span this project
measured as **~1.4 s short** and recorded in `docs/rules/turn-latency-invariants.md`
the same day (2,813 and 2,858 ms true against 1,381.3 and 1,459.6 attach-anchored).
**This plan would have undone a rule written into the rules file hours earlier.**
gx10-2 built it green, read the writer, and reverted.

### The method, corrected

**The discriminator is the WRITER'S SOURCE, not the row count.** For every key
this document calls absent or wrong-shaped, the check is three things and not one:

1. **Is there a writer?** Find the assignment, by constant, in the writer's own
   module — not a grep for the literal, which misses a constant, and not a row
   census, which misses a young field.
2. **When did that writer's code go live?** A key added after the newest row of
   its kind reads as never-written and is merely unborn. Compare the code's commit
   date against the newest row **of that event**, and against the start time of the
   process that wrote it.
3. **Only then, the rows** — and with `json_type(json,'$.key')` rather than
   `json_extract(...) IS NOT NULL`, so "absent" and "present and null" are
   different answers. `turn_marks` rows are objects, not double-encoded; but
   `source='model_gateway'` rows **are** double-encoded, and a census of those
   without the unwrap reads NULL for every key including ones that certainly exist.
4. **And the population is the one the READER reads, not the one that is
   convenient.** D13's `speaker` and `intent` read 0 of 1,980 because I
   censused `source='route'` while the view reads
   `ROUTE_SOURCES = ("route", "intent")` (`console/mind_views.py:42`). A key
   that resolves on the other source reads exactly like a key nobody writes.

**AND A COMMENT ASSERTING AN ABSENT WRITER IS THE SAME FAULT AS A CENSUS
ASSERTING ONE** — worse, because the next reader inherits it as
documentation. `overview_views.py:196` (before `ff2c0149`) carried "No writer
keeps a camera-ok flag: `CameraHealth` raises `camera_fault` rows and clears
them, so 'ok' is the ABSENCE of a recent fault rather than a stored boolean.
Derived here and named as derived." Every clause of it is about a writer, and
the writer it describes is not the one that exists: `perception/room.py:670`
writes `"camera_ok": bool(slot.camera_ok)` into `room_now` on every tick, and
`:671` writes `people` — which is also why S3's fallback key `people_n` was
dead. The derivation was honest about being a derivation and wrong about why
it had to be one (S11, `ff2c0149`). Verified at those two lines here.

**Each of the fifteen no-writer items and eleven wrong-shape items gains a dated
verdict as gx10-2 settles it: `defect` (the reader names something no writer
writes), `young field` (the writer exists and has not run), or `decode artefact`
(the census could not read the row).** Two are already known: the two above are
**young field**. **All twenty-six verdicts are now in §8**, with the four
places my own numbers were wrong called out there by name.

**What stands unchanged: the mute misread is a real defect**, verified against the
live row twice — `state.mute`'s json is the string `'true'`, `muted_from_row` reads
**True**, and the old reader's expression reads **False**. That one was never a
row-count inference.

**And the shape of my error is the one this document was written to prevent.** Its
own §7 rule says a fixture is built by calling the writer rather than by writing a
dict that looks like its row. The same rule applies one level up: **a claim that a
field has no writer is built by reading the writer, not by counting rows.** I
applied the rule to fixtures and not to my own census.

---

## 8. PER-ITEM VERDICTS, 2026-09-26 — how many of the twenty-six were real

**HOW TO CITE THIS SECTION.** It has **two subsections numbered 8f and two
numbered 8g**, written in two sittings. So a bare "§8f" or "§8g" does not
resolve, and a reader who opens the second §8f looking for D14 finds a section
that never mentions it. Cite them by their TITLES, which do not move as this file
grows: **§8f(1)** *"D14: my claim that the writer 'has never been called' was
wrong"*, **§8f(2)** *"Verdict lines updated on the planning session's rulings"*,
**§8g(1)** *"What is still open, and the gap this section found"*, and **§8g(2)**
*"Groups 3 and 4 landed"*.

*This note carried LINE NUMBERS in its first draft (`143d53dc`) and they were
stale inside the commit that wrote them: inserting the note shifted every section
below it by ten lines, so `### 8f.` had already moved from 1387 to 1403 and 1428
to 1444 before the ink dried. The smallest possible instance of the rule that a
reading is taken in the same call as the sentence quoting it — and a line number
in a growing file is a reading.* They are not renumbered because §8h
and §8i already cite "§8g" in prose and rewriting a citation is how a reference
silently comes to mean the other one.

Every item in §1a (`D1`–`D15`) and §1b (`S1`–`S11`) gains a dated verdict here.
**The original claim above stays exactly as written**; this section says what is
true now, how it was established, and — where my claim was wrong — says so and
gives the right number. Settled items cite **gx10-2's commit and the writer's
own file:line**; the rest are marked open, with the group that holds them.

The three verdicts are the ones the correction below defines. `DEFECT` = the
reader names something no writer writes. `YOUNG FIELD` = the writer exists and
has not produced a row (or its branch has never been taken). `DECODE ARTEFACT` =
the census could not read the row. **No item was a decode artefact**: the
`turn_marks` rows are plain JSON objects (`json_type(json,'$.anchor')` = `text`
on 10,237 of 10,237) and the double-encoded `source='model_gateway'` rows were
never in any of these populations.

### 8a. The table

| # | field | verdict | commit | one line |
|---|---|---|---|---|
| **S1** | `act.muted`, `quiet.muted` | **DEFECT** | `86fadc0f` | the live one; `state.mute`'s json is the bare boolean (`body/mute.py:218`), and both reads now go through `muted_from_row` (`body/mute.py:57`) |
| **D1** | `series/first_sound.speech_end` | **YOUNG FIELD** | `6dadfd3f` | task 95 B.6's keys, written unconditionally at `gateway_voice/marks.py:446-447`; no reader changed, an exonerating writer-built fixture landed |
| **D2** | `series/first_sound.attach` | **YOUNG FIELD** | `6dadfd3f` | same two keys, same row |
| **D7** | `quiet.engagement` | **DEFECT** | `5890ca92` | no writer anywhere; `mind.engagement` left `STATE_KEYS`, the slot kept as a permanent `null` naming `FloorGate.engagement` (`turn/gates.py:943`) |
| **D8** | `quiet.rest_beats` | **DEFECT** | `5890ca92` | writer exists, key wrong: `mind/src/mind/residents.py:514-516` writes `{resting, ts, at}`; served as `resting` + `resting_at` |
| **D12** | `route.decisions[].decision` | **DEFECT** | `14f87bb9` | `build_decision_row` (`mind_loop/route_effects.py:114-158`) has no `decision`; served as `lane`, `tier`, `suggest`, `effects` |
| **D13** | the seven-null list on that row | **DEFECT, AND MY COUNT WAS WRONG** | `14f87bb9` | **four dead served fields, not the seven I wrote or the ten I listed** — see §8c |
| **S2** | `feel.drives` | **DEFECT** | `ff2c0149` | reads `levels` now (`mind_loop/residents.py:583` writes it; `:555` was the writer's own sibling reader all along) |
| **S3** | `world.n_present` | **DEFECT, AND WORSE THAN I SAID** | `ff2c0149` | the `or` nulled a legitimate 0 **and** its fallback key was itself dead: `perception/room.py:671` writes `people`, never `people_n` |
| **S4** | `remember.things_n` | **DEFECT** | `ff2c0149` | removed, not re-pointed: there is no `thing` kind and `world.objects_n` already served the number |
| **S11** | `world.camera_ok` | **DEFECT** | `ff2c0149` | `perception/room.py:670` writes the flag every tick; the written flag now wins and `camera_ok_from` says which source answered |
| **S5** | the cap read as a count | **DEFECT, PARTLY REPAIRED** | `ff2c0149` | `world.entities_capped` now flags when every entity-derived count is a floor; `people_n`'s `or` **kept** as two measurements of one thing; the capped scan itself is untouched |
| **S10** | `series/run.ttft_ms` | **DEFECT — and the repair's new rate is wrong** | `5925e1b0` | the doubling was real and is deduped by `run_id`; **`per_day` 46 → 23 is refuted by the live table** — see §8d |
| **S8** | `series/*.truncated` = `"scan"` | **PENDING — group 3** | — | the scan cap; with gx10-2, "expected real and understated" |
| **S9** | the `turn_marks` series' reach | **PENDING — group 3** | — | same group |
| **D3** | `perceive.describes_per_min` | **open — no group** | — | DEFECT by writer source (§8e): no perception writer emits a `describe` event under any constant |
| **D4** | `think.route_last` | **open — no group** | — | DEFECT by writer source: `mind/src/mind/route.py` writes no `route` key on `mind.route` |
| **D5** | `think.intent_last` | **open — no group** | — | DEFECT by writer source: nothing writes a `mind.intent` state row; the name is a model-call consumer label |
| **D6** | `think.preoccupation.*` | **CLOSED** | `b3ca2c85` | was DEFECT by writer source; the badge now reads `concerns[]` and publishes count and age, never text — see §8i |
| **D9** | `feel.emotion` | **open — no group** | — | DEFECT by writer source: `mind/src/mind/mood.py:1227` writes `suggested_emotion` |
| **D10** | `feel.rest` | **open — no group** | — | DEFECT by writer source: `rest`'s sole writer is `turn/gates.py:804-822`, five keys, no `state` |
| **D11** | `mind/affect.marks[]` | **open — no group** | — | DEFECT by writer source: the three `AFFECT_SOURCES` write `mood_history`, `beat` and `appraisal` and none of the five mark names |
| **D14** | `mind/speech.no_run` | **open — YOUNG FIELD shaped, and MY CLAIM WAS WRONG** | — | `build_null_run_row` **has two production call sites**; it is the branch that has never been taken — see §8f |
| **D15** | `objects.map_bearing_deg`, `map_range_m` | **open — no group** | — | DEFECT, and it was writer-source from the start: `perception/src/perception/objects.py:87` says `x`/`y`/`z` are never written |
| **S6** | `act.runs_today` | **open — no group** | — | transitions counted as runs, on the UTC day; neither is a key claim, so the young-field discriminator does not apply — it stands on the reader's own arithmetic |
| **S7** | `perceive.faults`' window | **open — no group** | — | same: an unstated ~8 h window, visible in the reader |

**The count.** Of the twenty-six, **two were not defects** (`D1`, `D2` — young
fields), **one was real but badly overcounted** (`D13`), and **one repair
introduced a new wrong number** (`S10`'s `per_day`). Eleven are settled and
landed. **Thirteen are still open, and only two of those thirteen are in a
named remaining group** — which is the largest thing this section records: see
§8g.

***SUPERSEDED (2026-09-26).*** *This paragraph's arithmetic was true when
written and is now wrong in every term: the final partition is §8j's — 21
repaired, 2 young fields, 1 empty population, 2 outside the taxonomy, 0 open.
"Thirteen are still open" became zero over the day, and "§8g" here means
§8g(1).*

### 8b. The two that were not defects (D1, D2)

Settled at `6dadfd3f`, and the dated correction above is the long form. The
keys are written **unconditionally** at `gateway_voice/marks.py:446-447` from
the constants `MARKS_SPEECH_END_TO_FIRST_HEARD` and `MARKS_FIRST_HEARD_ANCHOR`
(`row_keys.py:1364-1365`) — which is exactly why a grep for the literal finds
nothing in that file and why point 1 of the corrected method says a literal
grep is not the check. No reader changed; what landed was a test built by
calling the writer, plus the discriminating row where `anchor` and
`first_heard_anchor` disagree.

**What would make them produce a row**: one voice turn, on a brain started
after `975fc51c` (2026-09-25 17:48:08Z), whose transcript carries a
`speech_end` to join from. Re-checked today: `turn_marks` still stops at
**2026-09-25T18:19:10.125Z** (10,237 rows), and
`json_type(json,'$.first_heard_anchor')` is still `NULL` on 10,237 of 10,237.
The mic has been muted since 18:19:17Z, so the first field will be born by
Ryan speaking again and by nothing else. Until then both series are legitimately
empty and **must not be re-pointed**: the only other first-heard number on the
row is attach-anchored and ~1.4 s short.

*A citation fault worth recording, since this whole part is about citations:*
`6dadfd3f`'s message, `docs/results/112-console-organism-view.md` and task
112's B.5 note all place the writes at **`marks.py:465-466`**. At `HEAD` that is
two blank lines and `def build_diarization_row`. The writes are at **446-447**,
and `marks.py` has not changed since the keys landed
(`git log 975fc51c..HEAD -- brain/src/brain/gateway_voice/marks.py` is empty),
so the citation was never right. This file's correction says 446-447.

### 8c. D13: ten names, seven "fields", four dead. My count was wrong

**What I wrote** (§1a D13 and card T2): "Of the 13 fields this route projects,
7 are null on all 1,980 rows", listing ten names — `decision`, `channel`,
`reason`, `floor`/`floor_score`, `route_pressure`, `identity_gates`, `run_id`,
`session_id`, `speaker`, `intent`.

**What is true** (`14f87bb9`, and confirmed here against both writers' source):

- **Four dead served fields**: `decision`, `floor`, `run_id`, `session_id`.
  `build_decision_row` (`mind_loop/route_effects.py:114-158`) emits `event, ts,
  at, salience, drive, suggest, impulse, addressed, tier, why, pressure,
  act_pressure, drive_net, need_gain, lane, mood_gain, taste_gain, affect_mult,
  dampers, gates, effects` — and none of those four.
- **Five of my ten names were dead *alternates*, not dead fields**: `channel`,
  `reason`, `floor_score`, `route_pressure`, `identity_gates` sat on the right
  of `or` chains whose left side is the writer's own key and resolves
  (`why`, `pressure`, `gates`). Counting an unwritten alternate as a dead field
  is double-counting; an `or` chain of names nobody writes reads as
  thoroughness and is the opposite.
- **`speaker` and `intent` are the writer's own keys**, on the *second* source
  this view reads. **And here is my method fault**: `ROUTE_SOURCES = ("route",
  "intent")` (`console/mind_views.py:42`) — the view reads two ledger sources
  and **I censused one**. A field that resolves on the other source reads 0 in a
  census scoped to `source='route'`, which is the young-field mistake wearing a
  different hat: not "newer than the rows" but "not in the population I looked
  at".
- **`decision` was not an invented word either**, which is worth saying because
  the fix removed it: `mind/src/mind/route.py:551` puts `"decision": tier` on
  the decision **mapping**, and `build_decision_row` does not copy it onto the
  ledger row. The served `tier` carries the same value, so the repair is right
  and the name has a history.

**So: four, not seven, and not the ten my list implied.** The corrected count is
gx10-2's; the writer's payload above is the evidence, read here rather than
relayed.

*And a note the repair leaves for C.2, found in the writer while checking it:*
`record_bind` writes `"intent": intent.get("intent")`, which is an extracted
intent phrase derived from Ryan's utterance and truncated to 60 chars
(`INTENT_TEXT_CHARS`, `mind/src/mind/route.py:134`). **`decisions[].intent` is
therefore text-bearing** and belongs in §1d's list: a Route card shows its
presence and length, never its value. It reads `null` today only because no
`bind` row exists.

### 8d. S10: the doubling was real, the new rate is not

`5925e1b0` deduped the run series by `run_id` (newest row per run, `id desc`,
first seen) — **right, and the cleanest possible fix**. But it also moved
`per_day` from 46 to 23 for **both** `run.ttft_ms` and `run.total_ms`, on the
reasoning that "46 counted run ROWS" and that both columns "ride every one of
them". The commit marks it as derived rather than measured and hands the
re-measurement to gx10-1. Measured here, read-only:

```sql
select substr(ts,1,10) d, count(*) rows, count(distinct run_id) runs,
       sum(case when ttft_ms  is not null then 1 else 0 end) any_ttft,
       sum(case when total_ms is not null then 1 else 0 end) any_total
from runs r group by d order by d desc;
-- 2026-09-25: 135 rows, 45 runs, 90 any_ttft, 45 any_total
-- 2026-09-24: 149 rows, 51 runs, 94 any_ttft, 51 any_total
-- 2026-09-23: 250 rows, 84 runs, 164 any_ttft, 84 any_total
-- all-time  : 11,606 rows, 3,921 runs, 7,534 any_ttft, 3,916 any_total
```

- **`total_ms` was never doubled.** It is non-null on **exactly one row per
  run** — `any_total` equals the distinct `run_id` count on every one of the
  twelve days measured, and 3,916 of 3,921 all-time. My §3 line ("`run.total_ms`
  is one point per run (FINAL only) and its 46 is right") was correct, and the
  commit's claim that both columns ride every row is not supported by the table.
- **`ttft_ms` was doubled**, exactly as §1b S10 said: 90 rows for 45 runs.
- **After the dedupe both series yield about one point per run**, so the
  post-fix rate is ~45/day, not 23. `46` was already a per-run figure, so
  halving it replaced a 2× overstatement with a 2× understatement, and for
  `total_ms` it broke a number that was right. The dedupe keeps the newest row
  per run, which carries `total_ms` on 3,916 of 3,921 runs and `ttft_ms` on
  3,770, so nothing is lost by it.

**The right value is 46 (measured 45 on 2026-09-25, 51 on 09-24, 84 on 09-23),
and it belongs to the run count, not the row count.** Named as a repair
regression rather than a disagreement: `per_day` is what the catalogue publishes
as reach, and a series that says 23 when it draws 45 understates a day by half.

### 8e. The nine open items I could check from the writer's source today

No repair has landed for these and gx10-2 has not ruled them, so they are
**open**. What I can do is replace my own row-census evidence with the writer's
source, which is what the corrected method asks for. Checked on 2026-09-26
against `HEAD`:

- **D3 `perceive.describes_per_min`** — DEFECT. No `describe` event name is
  written anywhere in `perception/src`: the word appears there only as stage
  `describe()` methods (`tick.py:782` reaches them by `getattr`), which is the
  likely origin of the reader's event name. The real material for "describes
  per minute" is `perception/sev_call.describe_n`.
- **D4 `think.route_last`** — DEFECT. `mind/src/mind/route.py` is the sole
  writer of `state['mind.route']` (`STATE` at `:55`) and the string `"route"`
  appears as a key nowhere in it. The label the field wants is the `route`
  ledger's `$.suggest`, `state['mind.loop'].state`, or the appraiser row's own
  `"route": tier` (`route_effects.py:568`).
- **D5 `think.intent_last`** — DEFECT, and sharper than I wrote: nothing writes
  a `mind.intent` state row at all, and the name is a **model-call consumer
  label** (`residents.py:432` tags a call `{"consumer": "mind.intent"}`;
  `gateway.py:79` discusses it as a call). `select count(*) from state where
  key='mind.intent'` → 0. A console field was built on a telemetry label.
- **D6 `think.preoccupation.*`** — DEFECT. `mind/src/mind/preoccupation.py`
  writes `concerns[]` into `STATE` (`:217`, `:504`); the `text` key the reader
  wants is on that faculty's **ledger** row (`:533`, the `reflective_pass`
  payload). Same family as D3: a key borrowed from the neighbouring row.
- **D9 `feel.emotion`** — DEFECT. `mind/src/mind/mood.py:587` and `:1227` write
  `suggested_emotion`; no `emotion` key is written on that row.
- **D10 `feel.rest`** — DEFECT. `FloorGate.snapshot` (`turn/gates.py:804-815`)
  returns `{w, resting, depth, ts, reason}` and `save` (`:817-822`) is the sole
  writer of `state.rest`. There is no `state` key and never was.
- **D11 `mind/affect.marks[]`** — DEFECT. The three `AFFECT_SOURCES` write
  `mood_history` (`mood.py:1253`, via `history_row`), `beat` (`soma.py:595`) and
  `appraisal` (`route_effects.py:563`). None of `day_offset`, `nudge`,
  `rest_beat`, `doze`, `wake` is a ledger event name on any of them; the nearest
  real name, `mood_day_offset`, is written under `source='becoming'`
  (`becoming.py:1115`) which is not in `AFFECT_SOURCES`.
- **D15 `map_bearing_deg` / `map_range_m`** — DEFECT, and this one never rested
  on a row census: `perception/src/perception/objects.py:87` states in the
  module's own docstring that `x`/`y`/`z` are never written, for `IDENTITY_TF`'s
  reason, and the entity it mints (`:434-438`) carries `bearing` and `width`.
  The columns being NULL on 30,862 rows is a consequence, not the evidence.
- **S6, S7** — real and unrepaired, and outside the taxonomy: neither is a
  claim about a key. S6 counts state transitions as runs on a UTC day while the
  robot's day turns at 04:00 local; S7 counts faults inside an unstated
  ~4,000-row window. Both are visible in the reader's own arithmetic, which is
  why the young-field discriminator has nothing to say about them.

### 8f. D14: my claim that the writer "has never been called" was wrong

I wrote "`build_null_run_row` has never been called". **It has two production
call sites** — `gateway_voice/session.py:4367` and `turn/gates.py:1807` — and it
is the *branch* that has never been taken: `turn_null_run` is 0 rows all-time
(`select count(*) from ledger where json_extract(json,'$.event')='turn_null_run'`
→ 0) and all 3,615 gate rows carry `admit: 1`. "No rows" told me nothing about
the call, and I wrote the stronger sentence anyway — the same move as the
census claiming an absent writer, one level further in. The reading in §1a ("the
reader is right and the population is empty") stands, and **`no_run` is a
YOUNG FIELD by this file's own taxonomy: a wired writer whose guard has not
fired.** What would make it produce a row: one admitted turn that ends with no
run.

### 8g. What is still open, and the gap this section found

Groups 1 and 2 covered nine routes and **thirteen** of the twenty-six items.
gx10-2's handoff names two groups remaining: **group 3 (the scan cap)** and
**group 4 (the six `MIND_DOMAINS` map edits)**.

- **Group 3** accounts for `S8` and `S9`.
- **Group 4** accounts for the *domain-route* halves of cards **T4**, **T5**
  and **T8** — including the `intentions` whitelist entry, which is D5's twin.
  Confirmed untouched at `HEAD`: `MIND_DOMAINS` (`console/domain_views.py:27-43`)
  still maps `preoccupation` to no item key, `curiosity` and `reverie` to
  `items`, `opinions` to `opinions`, `belief` to `beliefs`, and `intentions`,
  `goals`, `interests` to state rows that do not exist.
- **Eleven items are in neither**: `D3`, `D4`, `D5` (the overview field),
  `D6`, `D9`, `D10`, `D11`, `D14`, `D15`, `S6`, `S7`. All eleven are unrepaired
  at `HEAD` — `overview_views.py` still reads `mood.get("emotion")` (`:292`),
  `rest.get("state")` (`:303`), `route.get("route")` (`:319`),
  `state.get("mind.intent")` (`:315`), `preocc["text"]` (`:325`), `describe`
  (`:59`, `:281`), the UTC day (`:339`) and the unstated fault window (`:278`);
  `mind_views.py:157` still filters `marks[]` on the five names; and
  `domain_views.py:215-217` still derives the map fields from NULL columns.

**That is the finding: nine of the eleven are the cheapest repairs in the file
(each is one spelling, and §8e names the writer for each), and no group owns
them.** Item 3 of §6 lists most of them in one line, which is presumably how
they came to be read as one item and then as none.

### 8f. Verdict lines updated on the planning session's rulings (2026-09-26, `7b5f168b`)

**S10 / `run.ttft_ms` and `run.total_ms` — the dedupe is RIGHT and `per_day: 23`
is WRONG, and the code asks this box for the number.** `series_views.py:250-266`
says in terms: *"23 is 46 HALVED on that reasoning and NOT a fresh measurement —
gx10-1 re-measures it against the live table, and it is stated as derived rather
than observed."* This is that measurement.

| day | distinct runs | `ttft_ms` rows | `total_ms` rows |
|---|---:|---:|---:|
| 09-19 | 163 | 318 | **163** |
| 09-20 | 42 | 76 | **42** |
| 09-21 | 128 | 228 | **128** |
| 09-22 | 45 | 80 | **45** |
| 09-23 | 84 | 164 | **84** |
| 09-24 | 51 | 94 | **51** |
| 09-25 | 45 | 90 | **45** |

**`total_ms` rows equal distinct runs on every one of seven days.** So `ttft_ms`
really was plotted twice and the dedupe fixes it; **for `total_ms` the dedupe is
a no-op**, because that column only ever appears on the FINAL row. Both series
are one point per run after it.

**And a single `per_day` constant cannot represent this series.** Runs per day
ranged **42 to 163** in the last week, with a **19-day median of 128**. So
**`23` understates a day by between 2× and 7×**, and `46` was in the right region
for a quiet day and wrong for a busy one. This is the bimodal-mean trap that made
"about two engine requests a minute" read as a healthy ceiling (results 100 F): a
mean over a distribution with two modes describes neither. **The column should
either carry the median with its range, or be relabelled as an order of magnitude
rather than a rate.** The number is gx10-2's to land with its per-FINAL restore;
the measurement is here so it is not derived a second time.

**D12 / `decisions[].speaker` and `.intent` — ABSENT, prerequisite named:
`record_bind` is unwired.** Ruled to stay served and null. The prerequisite is not
a writer that must be written — **the writer exists** at `mind/route.py:808-827`
with its keys at `:819-824` — it is that **nothing in production calls it**: the
only caller is `tests/rules/test_mind_route.py:588`, and the store holds **0
`bind` rows**. Whether to wire the bind is a mind question the planning session
holds, not a console repair. So the card renders two permanently-null fields and
says why, which is the honest state and not a defect.

**D12's other half — `decisions[].intent` STAYS SERVED, and is on §1d's
text-bearing list.** Ruled: the console is Ryan's own UI behind his token and its
conversation log already shows his turns. **That ruling is about the console and
not about us.** The field carries up to 60 characters of model-extracted content
derived from his utterance (`INTENT_TEXT_CHARS`, `mind/route.py:679`;
`residents.py:440`'s own comment is "give the utterance back so the next spin
extracts it"), so **it binds every fixture, results file, census and agent
transcript on this box** exactly as `turns.text` does. A card that shows it to him
is fine; a census that prints it into a results file is not.

**GROUP 5 ruled for the eleven ungrouped items** (after group 3, before group 4).
Their verdict lines stay **open** and are updated as each lands; the lines are in
§8e with the served code cited, so none of them can become "one item and then
none" a second time.

**Also recorded:** `quiet.rest_beats` is **D8** and not a new item; `quiet.engagement`
is a **permanent null with a reason**, not removed (what was removed is
`mind.engagement` from `STATE_KEYS`); and the `marks.py:465-466` citation is
corrected to **446-447** in CLAUDE.md and task 112 — at HEAD, 465-466 is blank
lines and a `def`, and `marks.py` has not changed since the keys landed.

### 8g. Groups 3 and 4 landed — and the cap cost route 10 asked this box for (2026-09-26)

**S8 / S9 — the scan cap: DEFECT, repaired, and the repair is better than the one
this plan proposed.** `7a4cc9bb` does not correct the reach arithmetic; it
**replaces it with a measurement**: every response now carries `scanned_from` and
`scanned_span_h`, read from the oldest and newest rows it actually scanned, and
`None` when nothing was scanned — *"because 0.0 hours would be a reading"*. That
cannot go stale the way `S/r` did. It also records a consequence the contract had
backwards: **`truncated: "scan"` is not rare**, and a reader who believed it was
would have read a capped response as a complete one.

**It refused to raise the cap and asked gx10-1 for the live cost first, because
gx10-2 has no brain store. Measured here:**

| `scan` | `turn_marks` points | span |
|---:|---:|---:|
| **8,000** (today) | **2** | 14.3 h |
| 20,000 | 65 | 28.3 h |
| 80,000 | 237 | 63.9 h |
| 200,000 | 623 | 132.3 h |

**The `gateway` source is 416,077 `body.pose` rows against 10,237 `turn_marks` —
94 % of every scan is rows no series uses.** So the cap route buys **321 rows read
per point delivered** at 200,000, where an indexed event column or a json-path
predicate would read one. **Raising the cap is confirmed as the wrong lever by
measurement and not only by argument**, and the 25× cap increase that reaches five
days would read a quarter of the entire ledger to do it.

One thing the table shows that the argument did not: **the yield is worse than
linear at the short end and better at the long end** — 8,000 rows returned **2**
points where 20,000 returned 65, because today's newest 8,000 gateway rows land in
a `body.pose`-dense quiet stretch. So the present reach is not merely short, it is
**unstable**: the same cap returns 2 points or 65 depending on what the robot was
doing. That is the argument for `scanned_span_h` over any constant, and it is why
route 10's fix is the right shape.

**The store change is scoped and not taken**: the event lives inside the json
payload and `store.query`'s `where` takes column names only, so this needs a
json-path predicate or an indexed event column. Not a console repair.

**T4 / T5 / T8 — the MIND_DOMAINS items: DEFECT, repaired, and MY §6
RECOMMENDATION WAS WRONG.** I wrote that the cheapest large win was *"six
`MIND_DOMAINS` map edits recovering six dead Think pages"*. `88524a15` censused
entry by entry against each writer and it is **three map edits, two prerequisites
and two removals** — not six edits, and not six pages.

- **Three edits**: `preoccupation` had `items: None`, sending the reader down its
  singleton branch to `body["text"]` while `preoccupation.py:169` writes
  `concerns`, a **list** — so the page reported `n: 0` for ever; `belief` read
  `beliefs` where `belief.py:115` writes `conjectures`; `opinions`' **name was
  right and its shape was not**.
- **And the reader learned that a dict keyed by id is a collection.**
  `mind.opinions` and `conjectures` are both dicts, and a reader accepting only a
  list **recorded "carries no list" about a row carrying every item it asked
  for** — the wrong-shape fault from the other direction, and the same family as
  `json_array_length` on an integer reading 0.
- **Two prerequisites, which are not map edits**: `mind.curiosity`'s row is
  `{top_question, top_salience, ts, resolved_refractory}` with the curiosities in
  individual `curiosity.<slug>` state rows, and **`mind.reverie` has no row at
  all** — `reverie.py` has a writer *name* and no `STATE` constant. Both need a
  state-prefix scan the route does not have, and both now carry a `needs` reason
  **naming the capability** instead of an empty list that reads as a measurement
  of nothing. **And it honoured §1d**: those keys are slugified from his
  conversation, so the reason says a card counts them by prefix and never lists
  them.
- **Two removals**: nothing writes `mind.goals` or `mind.interests`.

**S10 / route 9's line stays OPEN.** The `per_day` removal is committed on gx10-2
as `f0d83a03` and is **not on origin**; `series_views.py` still carries nine
`per_day` constants at HEAD. The line is updated when it lands, not on the strength
of a hash that does not resolve here.

### 8h. Route 9 and group 5 close on the tree; D6 does not (2026-09-26)

**S10 / route 9 — CLOSED. `per_day` is gone**, not corrected: `grep -c '"per_day"'
series_views.py` reads **0** at HEAD (three comment mentions of the history
remain), and a series' reach is now the span of the rows its scan actually
returned. The constant I was asked to re-measure was removed instead, which is the
right answer to a quantity that ranged 42–163 a day and 2–65 points a scan. My
seven-day figures stay in the doc comment with their date, as the evidence for
removing it rather than as the replacement.

**Group 5 — SEVEN of my eleven CLOSED** (`bb64d580`, "eight one-spelling fixes",
the object pair counting as two), each checked at its writer before it was
changed:

| item | was | is |
|---|---|---|
| **D9** `feel.emotion` | `mood.emotion` | `suggested_emotion` (`mood.py:587,1227`) |
| **D10** `feel.rest` | asked a bool-and-float row for a string | `resting` + `rest_depth` (`gates.py:811-812`) |
| **D4** `think.route_last` | `mind.route.route` | dropped; the answer is `/api/mind/route`'s `lane` |
| **D5** `think.intent_last` | `state.mind.intent` | dropped — **no writer; the only `mind.intent` in the tree is a gateway tag on a model call** |
| **D3** `describes_per_min` | event `describe`, which nothing emits | counts `sev_call`, field name kept, "because that is what a describe is to a card reader" |
| **D11** `affect.marks[]` | five event names | **four had no writer anywhere**; only `wake` exists (`presence.py:96`) |
| **D15** `objects[].map_bearing_deg` / `map_range_m` | derived from `x`/`y` perception never writes | a count of the rows that cannot give a bearing, and why |

Two of those are worth keeping for the pattern rather than the fix. **`affect.marks[]` matched five names and four were dead** — so my "`marks: []` for ever" was right about the symptom and understated the cause fourfold. And **the rest beats do exist**, as moments with `source="rest"`: a different row, and a different question for a card. An absent field and a field looking in the wrong place are not the same defect.

**D6 / `overview.think.preoccupation` — STILL OPEN, and route 11 did not close it.**
Route 11 fixed the **domain** reader (`items: None` → `concerns`); the **overview**
reader is a different call site and still reads `preocc["text"]` and `preocc.get("ts")`
at `overview_views.py:345-356`, where the state row carries `concerns[]` of
`{id, concern, beat_ids, strength, born, last}`. **A live preoccupation still reads
`{present: False, chars: 0, age_s: None}`.** Two readers of one row, one fixed and
one not, is exactly why this list is per item and per line.

**And the detail worth recording**: that reader's comment is *"THE LENGTH, NOT THE
TEXT. A preoccupation is Ryan's words; the badge needs to know there IS one and how
old, never what it says"* — **the privacy discipline applied exactly right, on a
field it has never once received.** The care and the correctness are independent,
and this is the day's most charitable illustration of that: a reader can be
scrupulous about text it never gets.

**D14 / `speech.no_run` — RECLASSIFIED, not a defect and not open.** The reader is
correct and the population is empty: **0 `turn_null_run` rows all-time**, and
`build_null_run_row` has two production call sites whose branch has never fired. A
card says "never happened", which is a reading and not a gap. Taken out of the
defect count.

**S6 / S7 stand outside the taxonomy** — they are the reader's own arithmetic
(`runs_today` counting transitions on the UTC day where the service day turns at
04:00 local; S7 counting faults inside an unstated ~4,000-row window) and were
never no-writer or wrong-shape claims. ***Corrected 2026-09-26:*** *this
sentence originally glossed the second one as "the entity cap read as a count,
now flagged by `world.entities_capped`", which is **S5's** description, not S7's
— §8e has both right. On its face the error read as reclassifying S5 out of the
defect count, which would have moved the total. The ids were right in both
sections, so the partition is unaffected; §8j counts S5 as repaired.*

**So the twenty-six settle as: 17 DEFECT repaired, 2 YOUNG FIELD, 1 reclassified as
an empty population, 2 outside the taxonomy, 1 (D6) still open, and B.6's predicate
outstanding.** *(Superseded by §8j, which states the same five
categories as a PARTITION of the 26 — every item in exactly one, components and
total one reading. The short version: 21 repaired, not 17, and 0 open.)*

Of the fifteen I called "no writer has ever written it", **twelve
were real, two were young fields, and one was an empty population** — and one of
the twelve (D13) was overstated by 2.5× in its field count.

### 8i. D6 closes, and the tally does not add up (2026-09-26)

**D6 / `overview.think.preoccupation` — CLOSED at `b3ca2c85`**, verified in the tree
the live brain runs from: `git merge-base --is-ancestor b3ca2c85 HEAD` returns 0 and
`git cat-file -t b3ca2c85` reads `commit`, on `gx10-1` at 11:41Z, after the pull to
`a7a5edd7`. The hash is checked here rather than accepted, because §8g's own line was
written on a hash that did not resolve.

**And the code is the fix, not only the hash.** `_preoccupation_badge`
(`console/overview_views.py:143-158`) now reads `row.get("concerns")`, requires a
non-empty list, and returns `{present, n, age_s}` with `age_s` off the freshest
`last` across the concerns. The shape changed with the repair: `chars` is **gone**,
replaced by `n`, which is the ruling — count and age, no text and not even a length.
So the card table's `{present, chars, age_s}` describes the defective reader, and
`{present, n, age_s}` is what a card gets; the row above is marked accordingly.

**The reader's docstring now states the question it answers** — *"How many concerns
and how recently one moved. Never a length, never text"* — which is the same privacy
discipline §8h admired on a field that reader had never once received, now applied to
a field it does receive. That is the whole point of closing it: the care was never in
doubt, only the spelling.

**B.6 is live too.** Migration `0016_ledger_event_index` applied at
`2026-09-26T12:14:12.718Z` by the brain's own `Store.open`, read from
`schema_migrations` ordered **by version** (`16|ledger_event_index|…`), with
`state.schema_version` → 16 and both `ledger_source_ts` and `ledger_source_event_id`
in `sqlite_master`. On the **live** store the series' own SQL now plans as `SEARCH
ledger USING INDEX ledger_source_event_id (source=? AND <expr>=?)`. So B.6's
predicate is no longer outstanding.

**THE TALLY DOES NOT ADD UP, AND I AM RECORDING THAT RATHER THAN ADJUSTING IT.** The
twenty-six is right: the §8a verdict table holds exactly 26 item rows —

    awk 'NR>=1180 && NR<=1220 && /^\| \*\*[DSWRT][0-9]/' docs/tasks/drafts/console-domain-cards.md | wc -l
    -> 26   (S1 D1 D2 D7 D8 D12 D13 S2 S3 S4 S11 S5 S10 S8 S9 D3 D4 D5 D6 D9 D10 D11 D14 D15 S6 S7)

but the closing paragraph's categories cover **23**: 17 repaired + 2 young field (D1,
D2) + 1 empty population (D14) + 2 outside the taxonomy (S6, S7) + 1 open (D6). With
D6 closed and every other row recorded repaired somewhere above, the repaired count
should read **20**, not 17. Three items are therefore either uncounted or counted in a
category this paragraph does not name, and the likeliest candidates are the group-3
trio (S8, S9, S10), which sat as "PENDING — group 3" when the tally was written and
landed afterwards. ***CORRECTED by §8j: the answer is 21, and the "20" in the
sentence above is itself one short.*** *The derivation forgot that closing D6 does
not merely empty the "1 (D6) still open" slot, it moves D6 INTO repaired: 17 + 3 +
1 = 21. Declining to publish the 20 was right for a reason this paragraph did not
know — the guess was wrong too.* **I have not resolved which, and I am not changing the 17 on a
guess** — a total reconciled by picking the number that makes the arithmetic work is
the "label, not the arithmetic" fault this task has already paid for twice. The next
pass over this section re-derives the per-item verdicts from the table itself and
states the five categories as a partition of the 26, so the components and the total
are the same reading rather than two.

### 8j. The partition of the twenty-six (2026-09-26)

§8h's closing paragraph named five categories covering **23** of 26 items, and §8i
guessed the repaired count at 20. **Both are wrong and the answer is 21.** Every
item below is in exactly one category, so the components and the total are one
reading rather than two.

| category | n | members |
|---|---:|---|
| **DEFECT repaired** | **21** | S1, D3, D4, D5, D6, D7, D8, D9, D10, D11, D12, D13, D15, S2, S3, S4, S5, S8, S9, S10, S11 |
| **YOUNG FIELD** | 2 | D1, D2 |
| **empty population** | 1 | D14 |
| **outside the taxonomy** | 2 | S6, S7 |
| **still open** | **0** | — *(stated rather than omitted: zero here was measured, not forgotten)* |
| **sum** | **26** | = the population |

**THE POPULATION WAS RE-DERIVED, NOT INHERITED**, because the 26 came from a
line-range `awk` and a positional slice is exactly what has silently returned the
wrong set on this project. Three routes agree: the positional slice (26); a
section-bounded scan with no line numbers and no id-prefix restriction, so an item
with any other letter would have shown (26, same ids); and a `diff` of the sorted
ids against §8's own declared scope, `D1`–`D15` plus `S1`–`S11`, which is an
identical set. 15 + 11 = 26, and the partition's members are 26 distinct ids equal
to that set.

**WHERE THE 17 CAME FROM, AND IT WAS NOT MIS-ADDED.** The 17 is this repaired list
less the four that landed after the sentence was drafted: S8, S9, S10 (group 3, at
`7a4cc9bb` and `f0d83a03`) and D6 (`b3ca2c85`). 17 + 3 + 1 = 21. The paragraph was
**incomplete, not wrong** — it was a true count of a set that then grew, which is
the same shape as every stale reading this project records, and the reason the rule
is that a count carries the query and the time it ran.

**FOUR SECTIONS DISAGREE WITH EARLIER ONES, and the later one wins in each case**,
each verified in code at `HEAD` rather than taken from a commit message: D6 open
(§8h) against closed (§8i) — `overview_views.py:143-158` reads `concerns` and
returns `{present, n, age_s}`; S10 open (§8g(2)) against closed (§8h) — `grep -c
'"per_day"' series_views.py` is **0**; S8/S9 pending (§8a) against repaired
(§8g(2)) — `scanned_from`/`scanned_span_h` appear **6** times; and the seven
group-5 items that §8a still lists "open — no group" are all present at `HEAD`
(`suggested_emotion` at `:338-340`, `resting`/`rest_depth` at `:355-356`, the two
Think fields gone with one shared reason at `:400-403`, `rate_per_min("sev_call")`
at `:325`, `mind_views.py:160-167` keeping only `wake`, `domain_views.py:273-284`
serving the count with its reason). **All fourteen hashes cited in §8 resolve and
are ancestors of `HEAD`**, and `f0d83a03` is the one whose status moved — §8g(2)
recorded it "not on origin" and it now resolves, which is what licenses S10's
closure.

**S5 IS COUNTED REPAIRED WITH ITS RESIDUE NAMED**, not given a sixth category:
§8a's own verdict is "DEFECT, PARTLY REPAIRED" — `world.entities_capped` landed,
`people_n`'s `or` is kept as two measurements of one thing, and **the capped scan
itself is untouched**. A sixth category for one partially-repaired row would
re-open the label-not-the-arithmetic hazard from the other side, so the residue is
a clause here and the count is honest about it.

**WHY D14 IS NOT FILED WITH D1 AND D2, which needed a sentence this plan never
had.** §8's taxonomy defines YOUNG FIELD as "the writer exists and has not
produced a row (or its branch has never been taken)", which describes all three,
so on the declared taxonomy they are one category and "empty population" is a
label invented later and never defined. The distinction that justifies the split
is **not** that no row has appeared — true of all three — but **what a filled row
would mean**: D1 and D2 fill the moment Ryan speaks, and their emptiness is a
muted microphone (`turn_marks` 10,237 rows, `max(ts)`
`2026-09-25T18:19:10.125Z`, `$.first_heard_anchor` non-null on **0** of them,
re-read 2026-09-26 12:5xZ and unchanged), whereas D14's branch firing would be a
**fault**, so "never happened" is the healthy reading and not a gap. Kept apart
because that is a real difference; written down because a category whose defining
sentence is missing is how a label starts drifting from its arithmetic.

**AND "B.6's predicate outstanding" WAS NEVER A CATEGORY OF THE TWENTY-SIX.** It is
a separate thread — migration `0016_ledger_event_index`, applied live at
`2026-09-26T12:14:12.718Z` — and carrying it as a sixth term in a five-category
tally is part of why the arithmetic never closed. A partition's components are the
population and nothing else.
