# 794: the store's health, and recall (gx10-1, read-only)

A MEASUREMENT for Ryan's questions of 2026-12-04 (decision 352). Nothing was built, written or
restarted. The store was opened only `?mode=ro` (no `.backup`, copy, VACUUM or ANALYZE); every
timed read ran under a 30-100 s statement limit inside `timeout 120`, after a check of his last
voice turn (`bench/794/pre.py: guard`, refuses under 600 s; he was 75-95 min quiet). Scripts
and raw output: `bench/794/`, run as `cat pre.py X.py | ssh ryan@192.168.88.1
.venv/bin/python -I -` in the live tree. Versions: live tree 74358996 until the 22:34:43Z
restart, 7e876709 (793) to 22:44:38Z, then 5b8b20ba; Python sqlite 3.53.1, sqlite-vec 0.1.9, CLI 3.45.1. Clock:
gx10-1, 2026-12-04 22:21Z-22:58Z. Measurements before 22:34Z are on pre-793 code.
JUDGEMENT is marked where it is one.

## 1. Size and growth

File 7,279,587,328 B (1,777,273 pages of 4 KiB, freelist 51); no `sqlite_stat1` (ANALYZE has
never run). Per b-tree from `dbstat` (`size_objects.py`, `size_*.json`): `ledger` 4.23 GB
(8,672,978 rows); `ledger_fts` 1.61 GB (every ledger row's whole json); `ledger_source_event_id`
0.48 GB; `ledger_source_ts` 0.42 GB; `ledger_recall_fts` 0.06 GB (229 k docs); all else 0.55 GB
(turns 52,364, entities 363,276, state 5,083, runs 36,217, three vector tables). The ledger
family is 6.79 GB, 93 % of the file. Per source, all time (`ledger_growth.py`): perception
3.22 M rows / 1.62 GB payload, gateway 4.64 M / 1.42 GB, model_gateway 241 k / 137 MB, social
255 k / 71 MB, all others 0.3 M / 0.1 GB. Per source per day, 30 days:
`ledger_per_day_30d.txt` (80 k-198 k rows/day); per event, 7 days: `ledger_events_7d.json`.

PROJECTION (`projection.txt`), last full week's rate (11-27..12-03): 140,245 rows/day, 62.5
MB/day payload, about 127 MB/day on disk (2.03 disk bytes per payload byte today). +6 months:
34 M rows, file about 30 GB. +12 months: 60 M rows, about 54 GB. gx10-1's root filesystem has
89 GB free (`df`): the disk is the nearer limit. Perception (27.3 MB/day) and gateway (23.9)
are 82 % of the growth.

## 2. Configuration as the processes have it

`store.py:231-266, 354-370` and the file: WAL (persistent), synchronous NORMAL on the writer,
busy_timeout 5000 ms everywhere, foreign_keys ON, cache_size default (2 MB per connection), mmap
0, wal_autocheckpoint 1000 pages, autocommit, readers `mode=ro` + `query_only` (8 kept idle).
LIVE (`lsof`, 22:24Z): ONE process has the file open, the brain: 1 read-write and 10 read-only
fds. Perception holds none (it uses the brain's socket, `store/server.py`). So there is one
writer connection, serialised by a Python `RLock` (`Store._lock`); the nightly faculties
(`scheduler/nightly.py:216`) and `tools/` scripts open their own when they run. The brain: 75
threads, 5.7 GB RSS, 2.0 cores busy with nobody talking (`/proc/<pid>/stat`, 10 s, 22:34Z).

## 3. Contention, from what exists

- "database is locked" / SQLITE_BUSY / OperationalError: **0 lines** in 7 days of brain.log and
  perception.log (`loop_holds_log.py`).
- NOTHING RECORDS A LOCK WAIT'S LENGTH. A WAL reader does not wait for the writer; a writer
  waits on `Store._lock` and on SQLite's busy handler, neither recorded. The loop watch (and
  793's `read_ms`) time the whole call; neither tells SQLite's work from a wait for that lock,
  the GIL or the disk.
- `loop.reply_hold`, 7 days (`reply_holds.py`): 7,458 holds in 972 reply runs; 2,281 name a
  store frame, in 779 runs, rising (12-02 116, 12-03 316, 12-04 779).
- Loop-watch lines (>= 200 ms outside a reply): 12-04 alone 6,344 lines + 11,154 suppressed;
  73 % carry a gen-2 GC note, 40 % of the held time that day was GC; the top named callee is
  `said_meaning.py:45-46` (4,180 lines). Store frames are a minority (646 lines on 12-04).
- THE STALLS THAT NAME A STORE READ ARE NOT THE READ (`store_holds_1s_today.txt`: 61 holds of
  1.0-8.9 s on 12-04): each is a key `get`/`set` or a small indexed read that takes 0.003-1.6 ms
  out of process (section 4). 35 of the 61 fall in minutes x3-x4, the minute after the
  brain's 600 s job batch starts (`jobs`: x3:21Z; mind_agenda runs 36 s in it). JUDGEMENT: the
  cause is inside the brain process (another thread holding the GIL, GC, or the writer lock),
  not SQLite; rec. 1 is the instrument that would say which.
- Writes (`writes_rate.py`): busiest hour 12-02T16Z, 17,662 rows, 4.9/s (brain.body 5,256,
  perception.objects 4,685, model_gateway 2,294); peak second 71 rows. `state` writes keep no
  history and are not counted.
- WAL: size over a day NOT RECORDED anywhere. From the WAL index (`-shm` header read without a
  lock, every 0.25 s, `shm_sampler.py`, `shm_summary.py`, `shm_samples.txt`):
  22:35:16-22:44:37Z (9.4 min, ended by the 22:44:38Z brain restart): 113,881 frames appended,
  203/s = 0.83 MB/s, about 72 GB/day of WAL writes to the NVMe (and the same again checkpointed
  into the file); the WAL restarted 97 times (every 5.8 s), largest 3,933 frames (16.1 MB);
  first backfill to restart (a checkpoint's length) median 0.75 s, max 4.01 s. The WAL FILE
  stays at its high-water mark (53.1 MB until a restart), so its size says nothing.

## 4. The hot reads (`hot_reads.py`, `hot_reads.json`: SQL, plan, 5 timings each)

Out of process, warm cache, median of 5. SORT = the plan sorts every row of the key it seeks;
SCAN = full table scan. No read here filters JSON without an index behind it.

| read (site; cadence) | ms | plan |
|---|---|---|
| reply: `hold_tail` turns after the boundary (history.py); `_late_lines` last 6 (engine.py:7436) | 1.6; 18.0 | turns_session_seq + SORT |
| reply: `left_since` (binder.py:441); `_located_objects` (perception_views.py:2055); cut points, id floor, state gets, tool_calls | 0.01; 1.5; <= 0.003 | indexed |
| top ten by frequency: state gets by key (body_pose ~1200/min via the socket, mind.intentions 180/min, presence, cursors, room_now; attention and look_guard ON THE LOOP every 2 s) | 0.003-0.008 | key index |
| presence: perception rows after its cursor, LIMIT 50 (presence.py:857; 60/min) | **222.9** | (source, event, id) + SORT of 3.2 M rows |
| subconscious: every source / turns after cursor, LIMIT 500 (30/min) | 0.26 / 0.02 | rowid range |
| scene: gateway rows after cursor, LIMIT 100 (scene.py:1032; >= 12/min) | **297.3** | (source, event, id) + SORT of 4.6 M rows |
| moment: social newest 40; session turns LIMIT 400; his newest turn | 22.2; 41.8; 10.2 | SORT |
| `his_turn_ts` with no session (inner_life.py:2799) | 0.003 today | SCAN turns backwards |
| recall_memory facts `state.key LIKE 'fact.%'`; moments / made newest 500 of the source | 3.4; 9.1 / 31.4 | SCAN; SORT. As GLOB / by event: 0.4; 0.4 / 0.004 |

The two SORT reads run on worker threads at least 72 times a minute, about 0.3 core of
sorting all the time (JUDGEMENT: cadence x median). `plan_check.txt`: on an empty copy of the
tables' definitions the planner picks the live plans; with `ledger(source, id)` and
`turns(session_id, id)` all four shapes become range seeks with no sort.

**Every store read still on the event loop** (planning's addition; full list of 176 read and
57 write chains with live-code sites: `loop_reads_table.txt`, from `loop_reads.py`). "His runs"
= of his 911 reply runs in 7 days, how many had a reply hold in that read; ms = reply-hold
median / loop-watch median / worst. Rows fixed by 793 are marked.

| site (7e876709) | read | his runs | ms |
|---|---|---|---|
| engine.py:7436 `_late_lines` (at every commit, `_start_late`) | turns last 6 | 269 | 40 / - / 262 |
| console/events.py:675 `hook` on the job ledger's set (ledger.py:186 start/end/record) | get | 171 | 67 / 320 / 5,296 (793: the tap reads `last_set`; unproven live) |
| binder.py:441 `left_since` via app.py:2616 `_gaze_room_hold` | ledger person.leave | 119 | 117 / 398 / 2,112 |
| mind/agenda.py:1148 `drop_closed_sources` via `load` | state get | 132 | 59 / 251 / 1,758 |
| app.py:2540 `_scene_conversation` via `_aside_defer` | state get | 106 | 52 / 273 / 495 |
| perception_views.py:363 `_rows` via `_located_objects` | entities objects | 102 | 148 / - / 1,063 |
| history.py:3642 `hold_tail`, :3708 `tail`, :3563 `refresh`, :3686 `tool_calls_of` | turns, tool_calls | 90+78+36+13 | 135 / 345 / 3,944 (793 takes them ahead at a commit; 22:35:57Z `read_tail` still held 305 ms in a build that was not his) |
| engine.py:6163 `_store_prompt_text` (each request) | ledger prompt_text newest | 21 | 74 / - / 300 |
| the /health readers (seen_activity, eyes, loop, episodic, rituals, agenda, reach_out, briefing `last_run_state`, `schema_version`, `current_session_id`, objects) | state gets | 9-28 each | 38-223 / 212-3,683 / 7,791 |
| look.py:357 `_guard`, mind/attention.py:195 `load` (every 2 s) | state get | 10, 7 | 316 / 289 / 1,338 |
| gates.py:856 `read_room`, mind/common.py:717 `read_room` | state room_now | 10, 13 | 104-128 / 203-252 / 477 |
| assembly.py:760 `_read_state`, :571 `scan_entities` (a build) | state, entities | 14, 3 | 96-127 / 314 / 491 |
| binder.py:216 `label_for` (speaker label) | state get | 8 | 128 / 258 / 401 |
| app.py:6510 `_on_turn_row`; own_line.py:357 `_after`; subconscious.py:1377 `_state` | turns, state | 10 each | 47-118 / 301 / 301 |
| mind/residents.py:1733 `_raw` via topics.py `follow` <- moment `_taste_of` (inside serving()) | state get | 0 | 19 warnings; 301 ms at the 22:34Z boot |
| late_context.py `_slim` -> react -> moment `decide_reaction` (his partial): app.py:7085 `scene`, moment.py:3896 `_mute_reading`, :8325 `_recent_act_term`, route.py:584, reach_out.py:174, inner_life.py:2746 | outside serving(), read on a thread while the loop waits | per partial | 9 warnings each in 7 d, 6 at 22:36:37Z |
| people.py:1500 `roster_keys_for`, :1546 `record_key_for` | entities | 0-1 | 249 / 3,834 |

## 6. Recall: every route by which something remembered reaches a reply

His turns on 12-04 (`recall_turns.py`; `reachy`, user, voice/web): 175, 93 of 24+ characters
(12-03: 164, 114). Legs out of process: `recall_bench.py` (the brain's own functions on
`Store.open_read_only`, 12 of his 12-04 texts, the turn's own stored vector, 5 runs each).

| route (what it searches, how) | wall time | in the FIRST Tier A request, his 12-04 turns |
|---|---|---|
| A. Sealed prelude + topic page index, people, on-my-mind (`prelude.py:426-560`: state gets, `key LIKE 'curiosity.%'` scan, page rows) | 750 ms per build; at boot, 04:00, an off-turn re-seal; never on a turn | 175 of 175 by construction, as fresh as the last seal |
| B. History region, its folds (summaries in `state`), its tail (`history.py`: the session's turns by id) | 1.4-1.6 ms out of process; in the brain `hold_tail` held the loop median 135, max 1,503 (7 d) | 175 of 175 by construction |
| C. Quick recall (`recall.py:284-450`): vec0 KNN top 3 over ALL 22,070 vectors (brute force), `turns_fts` and `ledger_recall_fts` top 2 by bm25; then scoped to the session, facts in force, hydrated | live `recall` rows: total median 122 ms, p90 202, max 2,592 (store legs 97/180, embed 20/52). Out of process: whole 37/66/126; vec 19; turns_fts 8 (p90 27); ledger fts 5 (p90 35) | **92 in, 1 after** (landed 3,831 ms after commit, past the 0.4 s deadline); 82 under 24 chars not searched; 54 reused the pause's read. 12-03: 113 in, 1 after |
| D. Early judgement's memory lookup (late_context, 645): a Tier B judge names a query, then `recall_memory`'s legs, no deadline | judge median 528 ms (p90 894) after commit, then 643 ms (p90 1,396) after its own start | **0 of 45**: only a WEB result may enter the reply being written (`late_context.py:165 IN_THIS_REPLY`, planning's ruling); a kept one rode a LATER turn's first request on 46 runs |
| E. Lookups from a stable partial (751, 751b): slim Tier B pass, same legs | 1,138 ms after its start (n 4, since 17:41Z) | 0 of 4 (same ruling) |
| F. Late quick recall held (667) | 398 ms after its start | 0 of 1 |
| G. `recall_memory` called by the model: facts 14 ms (SCAN), moments 12, made 36, findings 42, conversation 18 (p90 46), his words 27, episodes 15 | `tool_calls.ms` median 195, max 319 | 0 of 3 by construction (after a tool lap) |
| H. Invited reads ("what's on your mind", 641) | 12 ms | 1 of 1 |

The first request left a median 246 ms after his commit (p90 539, `commit_to_submit`). So the
only remembered material chosen FOR his words that was in the first request was route C, on 92
of 175 turns; D's and E's arrive about 1.2-1.8 s after the commit and by the ruling never in it.
FOUND WHILE MEASURING: the moments leg reads the newest 500 `memory` rows and filters in
Python; recall_memory's own rows fill that window, which began 18:14:47Z: **91 of 4,191 marked
moments are reachable** (`recall_windows.json`); made: window from 20:46:11Z, **0 of 2**. Route
C's vector and FTS legs take their top 3 / top 2 over every session and scope afterwards.
Growth: the vector leg is linear in `embeddings` (19 ms at 22 k); FTS legs with the posting
lists of common words (p90 3-7x median); moments/made with the whole source they sort.

## 5. Recommendations, ranked (none built)

1. THE INSTRUMENT. Split each store call into the wait for `Store._lock`, the SQLite step
   (thread CPU time against wall) and the return; note beside each hold whether a gen-2 GC or
   another thread held the GIL. Buys: section 3's 1-9 s holds get a cause. Cost: two clock reads
   per call, a row per slow one.
2. ONE OFF-THE-LOOP BRIEF from section 4's table: `_late_lines` (269 of 911 of his runs),
   `left_since`, `drop_closed_sources`, `_scene_conversation`, `_located_objects`,
   `_store_prompt_text`, the speaker label, the /health readers (move them to a thread or a
   cached snapshot), the 2 s look/attention gets, the slim pass's react reads, residents `_raw`.
   Buys: the store frames in reply holds (779 runs a week). Cost: code only.
3. TWO INDEXES: `ledger(source, id)` and `turns(session_id, id)`. Buys: the 223/297 ms sorts
   (and the 10-42 ms ones) become seeks, about 0.3 core back. Cost: one more b-tree insert per
   ledger row, about 0.2-0.3 GB (JUDGEMENT, from `ledger_source_ts`); the build reads the whole
   ledger holding the writer, so it is done at a restart.
4. RECALL'S MOMENTS, MADE AND FACTS LEGS by event on the existing index and by key range
   (`GLOB 'fact.*'`). Buys: all 4,191 moments and both made things reachable; 9 to 0.4 ms, 31 to
   0.004, 3.4 to 0.4. Cost: none measurable.
5. RECALL IN HAND BEFORE THE REQUEST (his priority; JUDGEMENT throughout). (a) Start route C at
   the stable partial (751's trigger), not the pause: 37-122 ms of work against 0.6 s of
   stability. (b) Run the memory legs (12-42 ms each) on the partial's content words directly,
   not after the 528 ms Tier B judge, the bulk of D's lateness. (c) Keep warm in memory the
   22 k x 384 float32 matrix (34 MB), the 532 in-force facts and the newest moments, refreshed by
   the append hook; then C and G touch disk only for FTS. (d) Scope inside the query (a session
   column in vec0 metadata and in the FTS join). (e) Whether a memory result landing before the
   first request may enter it is planning's ruling (`IN_THIS_REPLY`); with (a)-(b) it would land
   first on most turns.
6. `ledger_fts` (1.61 GB, 22 % of the file, one FTS insert per ledger row) has no production
   reader: recall uses `ledger_recall_fts`; the old index is only recall's fallback for a store
   without the new one and the console's generic table API (`console/api.py:122`). Dropping it
   removes no rows and part of the 72 GB/day of WAL writes; the console's free-text search over
   the whole ledger goes. HIS DECISION.
7. THE EVENT LOG'S SPLIT (SQLite has no partitions; his guess is right): telemetry rows go to
   monthly attached files (`telemetry-2026-12.db`), conversation and memory sources stay. The
   telemetry: perception `tick_summary`, `object.re_mint`, `sev_call`, `object.enter/leave`,
   `gist_call`, `faces.embed_divergence`, `tick_started`, `presence_sample`, `sev_held`; gateway
   `body.pose`, `body.doa`, `body.sfx`, `turn_marks`, `turn_cut`, `tts_trace`, `decode_pacing`,
   `prompt_text`, `turn_request`; source `model_gateway`: about 80 % of rows. Buys: the main file
   stops growing with the camera; a month is one file to keep or archive. Cost: `Store.append`
   routes by source/event; source readers (subconscious, presence, scene, console) read this
   and last month through ATTACH. AGE-OUT, reader search (`grep -rlw <CONSTANT>`, non-test):
   `body.doa`, `faces.embed_divergence`, `sev_held`, `turn_cut` have no reader but the writer;
   `object.re_mint`, `tick_started` only a bench tool; `body.pose` readers use recent windows.
   Removing any rows after any N days is HIS DECISION; JUDGEMENT: 30 days loses nothing read.
8. PARTITION BY TIME: only as rec. 7's monthly telemetry files; the rest adds ~5 MB/day.
9. DOES SQLITE STAY RIGHT AT 30-54 GB? JUDGEMENT: yes. Every hot read is under 2 ms out of
   process except plan faults an index fixes; 4.9 rows/s mean and 71 in the peak second is light
   for one WAL writer, and there is one writing process by design. It would change with several
   processes writing at once, or ANN search over millions of vectors. The nearer limits are the
   brain's own stalls (section 3) and gx10-1's disk (89 GB free, about +46 GB a year).

No `personality.md` audit row moved: a read-only measurement; its builds are briefs 795 to 799.
