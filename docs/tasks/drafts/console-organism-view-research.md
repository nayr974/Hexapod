# Console research: the RRRobot Organism View against the Hexapod console (read, 2026-09-25)

Read-only research by a planning-session agent on 2026-09-25 for the Phase 7
console brief (task 112). Sources: `C:\Repos\RRRobot` (read-only clone;
`docs/build-notes/console-v2-spec-2026-06-12.md` rev 3, `brain/reachyd/web2/app/*.js`,
`brain/reachyd/app.py`) and this repo (`console/index.html`,
`docs/contracts/console-api.md`, `brain/src/brain/console/*.py`,
`docs/contracts/store.md`). Nothing was changed or run.

## 1. The Organism View (RRRobot console v2)

Thesis (spec :18-41): WORLD > PERCEIVE > FEEL > THINK > ACT > REMEMBER; drill-down
L0 map > L1 domain > L2 collection > L3 entity, hash-routed, deep-linkable;
every rendered name cross-links to its L3 page; raw JSON at the foot of every page.

Six domains as the spec table lists them (:60-67), with the later moves
(gist to Perceive M6.10; faces and voices into World/people M6.9; prosody to
Settings M5.5; rituals into Act). The SHIPPED leaves, from the route strings in
`web2/app/*.js`:

- `/world`: objects, people
- `/perceive`: camera, activity(/name), gist, events, ambient, body
- `/feel`: mood, likes, interests, opinions, taste, concepts
- `/think`: voice, innervoice, warmrecall, curiosities(/id), idle, pursuit,
  correspondence, goals, intentions, rhythm, prediction
- `/act`: runs, rituals, compulsions
- `/remember`: becoming, story, reflection, things, people(/name, /archive)

L3 uniform shape (:99-104): header with freshness, KPI row, time panel,
relations, actions, raw JSON. Chrome (:69-76): three modes, Home / Live /
Settings, plus a status strip (mute, pause, connection, quiet hours).
Settings holds jobs, health, the full knob switchboard, backend, danger ops.

Live mode (:78-95): a navigation-free grid of card-mode components sharing
one polling store with pause; stock cards: camera with skeleton and boxes,
ROOM.md mini, inner-voice ticker, live brief, valve and signals, drive bars,
mood line with episodes, person events feed, changes line, runs feed, last
forecast, gist one-liner, activity events, heard log, job ledger tail, health
pills; drag/resize layouts in localStorage with presets; kiosk `?tab=live`;
parked at `#/wall` by M6 (:223).

Server surface (:137-170; `app.py`): StaticFiles at `/v2`, no build step,
`Cache-Control: no-cache`; the shell open, data routes bearer-authed. Reused:
`/web/state/{name}` (40 views), `/web/frs/*`, ops, knobs, prosody, backend,
robot mute, message, log, jobs, reset, `/health`. NEW: `GET /web/overview`
(`app.py:915`), one composite poll every 5 s feeding every map badge, keys
`world{camera_ok, room_age_s, objects_n, gist, gist_age_s}`,
`perceive{people, unknown_count, persons, valve, valve_since_ts, valve_signals,
activity, person_state, sev}`, `feel{mood, why, valence, arousal, emotion,
drives, rest}`, `think{iv_running, iv_tier, iv_age_s, pressure, glance,
rhythm_cell, rhythm_conf, deviations, predict{...}}`, `act{acts_today, muted,
robot}`, `remember{becoming_date, faculties_applied, episodes_n, threads_n,
things_n, people_n, lately}`, `quiet{start, end, now}`, assembled from ~18
state files; NEW `GET /web/series/{name}?since=&limit=` (`app.py:1050`), a
whitelisted jsonl tail reader capped at 256 KB / 2,000 rows (mood_history,
engagement_log, presence_samples, iv_thoughts, predictions, activity_log,
person_events, reception_log, funnel); NEW `GET /web/runs?since=&trigger=&limit=`
(`app.py:1083`) returning run_id, trigger, state, was_silent, started_at, dur_s.
Isolation contract (:157-168): sync routes in the threadpool, bounded reads, a
`Semaphore(4)` shedding with 503, aggregation precomputed by jobs. SSE is the
existing `/web/events` (`app.py:546`): `data:` frames only, no event names or
ids, `?token=`; frame types run_state, assistant_delta, user_message, wake,
tool_call, inner_voice, iv_proposal, mute, session_reset, speaker_relabel.

Build phases (:181-325), all shipped 2026-06-12: M1 shell, map, chat dock,
store, card/full contract; M1.5 wall skeleton; M2 World and Perceive; M3 Feel
and Think (two new appenders); M4 Act, Remember, Settings, `/web/runs`; M6 the
bottom-up tree redesign (Home = map + one summary column per domain; domain
pages = parent card + section columns); M6.3 density for a 1400x876 tablet;
M6.4/6.5 event cascade animations; M6.8 sparks.js micro-visualisations;
M6.9/6.10 World polish; M6.12 model tier toggle; M6.15 review; M5 the parity
audit and swap, v1 removed 2026-06-15 (`app.py:1799`).

Parity checklist (Appendix A, :340-406): 38 boxes across global chrome,
dashboard, chat, room, objects, faces, voice, prosody, things, gist, activity,
self, inner voice, people, goals, curiosities, opinions, rituals, becoming,
story, reflection, jobs, health, backend, knobs, FRS proxy.

Visualisation (:106-122, M6.8 :254-263): vendored uPlot via `viz.js`, and
hand-rolled SVG via `sparks.js` (ribbon, sparkline, microbars, heatrow):
mood v/a timeline with episode lanes, drives 4-band, rhythm 7x48 heatmap with
today overlay, prediction rolling-Brier, per-person presence day-strip, IV
pressure/tier history, valve timeline, activity hours histogram, fired-to-silent
outcome chart, camera canvas; M6.8 added 24 h presence and valve ribbons,
hourly outcome microbars, Brier sparkline, rhythm heat-row, v/a sparkline on
Home, activity events-by-hour.

Sizes (5,485 lines): main 195, store 76, ui 92, tree 178, map 220, home 454,
domaincols 615, cards 261, wall 101, livestrip 67, radar 146, sparks 58, viz
41, chat 186, world 134, perceive 484, feel 197, think 606, act 198, remember
234, settings 536.

## 2. The Hexapod console today

Views (`console/index.html`, 1,652 lines, one file; the list asserted by
`tests/contract/test_console_spa.py:89`): overview (:351), live (:526),
prompt (:711), ledgers (:855), knobs (:976), health (:1063), affect (:1161),
route (:1189), nights (:1217), speech (:1253), room (:1330), faults (:1544),
notyet (:1606). One inline `spark()` (:1124) is the only visualisation.

Contract (`docs/contracts/console-api.md`): reads `/api/state/{table}[/{key}]`,
`/api/runs`, `/api/turns`, `/api/jobs`, `/api/ledger?source=&since=&limit=`,
`/api/mind/{affect,route,night,speech}`, `/api/health`, `/api/knobs`,
`/api/prompt*`; writes `PUT /api/knobs/{name}`, `POST /api/robot/{...}`,
voice clone and settings, STT substitutions, speaker relabel, session reset;
perception frame, mint-crop, room, person, faults, faces.json, object_bearing,
attention/refresh_target (gallery and enroll answer 503, Phase 7). SSE
`/api/events` (:165-203) with NAMED events and ids, a 1,000-event replay ring
and Last-Event-ID: run_state, assistant_delta, turn, job, knob, health,
perception{presence|wake|gaze}, integration, mood, hello, heartbeat 15 s, and
frame (user_message, tool_call, rest, mute, beeps, speaker_relabel,
session_reset, wake). Served at `api.py:895-1761`; nothing extra. No composite
overview route, no generic series route, no concurrency guard.

Six domains against our store (`store.md:97-107`: turns, runs, tool_calls,
speaker_bindings, jobs, state, ledger with 25 sources, embeddings, knobs,
entities, face_prototypes; the mind writes `mind.*` state rows):

- WORLD: room via entities + `state.room_now` (`/api/perception/room`);
  objects are entities kind object, no crop, no instance page, a GET over
  entities is the gap; people via entities + face_prototypes (vectors only),
  no face image by design, gallery 503; voices: no voice-ID gallery
  (`voices.json` is TTS clones; speaker_bindings is the diarizer's naming);
  what-changed: perception ledger rows, no route shapes them.
- PERCEIVE: camera `/api/perception/frame` (off behind
  `PERCEPTION_FRAME_SNAPSHOT`); gist written by `perception/gist.py`, no
  console route (the Prompt view shows the scene line); SEV rows (sev_call,
  sev_event) in the ledger via generic `/api/ledger` only; faults have a route;
  trackers, pose, activity ledger, the valve (`mind.engagement`) have none.
- FEEL: mood, soma, drives, taste via `/api/mind/affect`; associations inside
  the mood ledger; prosody has no counterpart.
- THINK: route and intents via `/api/mind/route`; rhythm, predict, curiosity,
  opinions, intentions, reverie, loom, preoccupation, belief have state or
  ledger data and no dedicated route; no monologue stream route; goals and
  interests live only inside becoming's faculties.
- ACT: conversation `/api/turns` + SSE; runs `/api/runs` (ttft, tokens, gate;
  no trigger or was_silent column; silence is state SILENT and
  `speech_outcome` on turns); robot `/api/robot/*`; backend: health shows
  engines, no switch; rituals: `mind.rituals` + ledger, no route.
- REMEMBER: becoming via `/api/mind/night`; episodic/story, people and
  archive, things (memory ledger + embeddings), reflection: data, no route.
- Missing entirely: a composite overview poll, a bounded series feed,
  trackers/pose, the activity ledger, prosody, model switching.

Serving (`console/__init__.py:153-160`): StaticFiles(html=True) at `/console/`
on 18792, `CONSOLE_DIR` override, `CONSOLE_STATIC=0` disables; the bundle
unauthenticated, `/api/*` behind `CONSOLE_TOKEN` (Bearer or `?token=`,
`hmac.compare_digest`, `api.py:26-34, 461-472`); no token, no console; token in
sessionStorage only (`index.html:184-189`); CSP `default-src 'self'` (:12), so
a chart library must be served from self; no build step, no node; StaticFiles
reads from disk per request, so an edit is live without a restart.
