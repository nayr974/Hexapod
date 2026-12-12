# Contract: console API

`REWRITE-PLAN.md` 5.6 fixes the shape: one authenticated HTTP API plus one
server-sent event stream, both served by the brain, replacing the reachyd
`/web/*` routes, the FRS reverse proxy, the perception debug server and the
Cortex settings endpoints. The console SPA is the only intended client, but
the API is the contract, not the SPA.

## Transport and auth

- HTTP/1.1 and SSE on the brain's port. As gx10-1 runs it (read from
  `ss -ltnp` on 2026-09-15 04:29Z) the brain listens on 18792 (and the
  voice gateway on 18800) on loopback, the LAN address 10.0.0.44 and the
  head link 192.168.88.1; nothing listens on 8080 or 8090, so "default
  8080" here and the `--port 8090` comment in `deploy/brain.service`
  were stale against what runs (the unit's comment is corrected at its
  next restart, since the unit file is part of the publish). The SPA is
  mounted at `/console/` (the bare `/` is 404 and `/console` redirects);
  the page itself is served unauthenticated and every `/api/*` route
  under it is bearer-gated, so a page that loads with empty panels is
  the token, not the address. The hostname is plain `gx10-1` with no
  domain, so there is no `.local` name.
- One bearer token, `CONSOLE_TOKEN`, from the env file. Every request and the
  SSE connection carry it. There is one token name; the three the current
  surfaces use are retired.
- JSON bodies and responses; errors are `{ "error": { "code", "message",
  "detail" } }` with the HTTP status matching `code`.
- All timestamps UTC ISO 8601 with milliseconds.

## Read paths (state views)

Every store table (`docs/contracts/store.md`) is readable:

| method and path | returns |
|---|---|
| `GET /api/state/{table}?where=...&order=...&limit=...` | rows, via `Store.query`; `where` is a JSON object in the query string. *(brief 797)* `ledger_fts` is no longer a table (404); on `ledger` the `where` keys are `id`, `source`, and `event` or `ts` beside a `source`, with no `like`/`match`, ordered by `id` only, else 400 |
| `GET /api/state/{table}/{key}` | one keyed row |
| `GET /api/overview` | one composite poll, one key per domain (task 112 B.1) — see below |
| `GET /api/mind/domains` | every mind domain, its count and age — counts only (task 112 B.3) |
| `GET /api/mind/curiosities` | *(task 112 C.6, added)* **the `curiosity.` prefix census: counts and ages by prefix, never a key.** A curiosity is one `state` row keyed `curiosity.<slug>` and the slug is made from his words, so this route returns no key, no question and no payload value. `total` and each `buckets[]` entry carry `n`, `newest_age_s`, `oldest_age_s`, `last_day` and `no_stamp`; the buckets are the plain `curiosity.<slug>` rows, the two glance families (`view.object.`, `view.activity.`, task 284) and the three mind arm prefixes (`loom-`, `reverie-`, `preoccupation-`), plus `belief-` and `replay-`, **which answer `n: null` and a `reason` because nothing writes them** — no writer sets a `kind` of `belief` or `replay` (`residents.CURIOSITY_KINDS` holds neither), `residents.ARM_PREFIXES` holds neither `belief-` nor `replay-`, and `belief.py` and `replay.py` call `arm_curiosity` zero times, so a 0 there would be a reading of a number nobody writes. (It held exactly three until task 289 added `view.`, which is why this sentence names the absent prefixes rather than a count.) **Since task 295 a row is bucketed by the `kind` FIELD ITS WRITER SET** — `loom`, `reverie`, `preoccupation`, `view.object`, `view.activity`, or `question` for a curiosity Ryan asked or the live path noted — and the prefixes above are the DATED FALLBACK for rows written before the field existed. The reason is that `curiosity.<slug>` is slugified on hyphens, so a question whose first word is a faculty name (`loom weaving` → `curiosity.loom-weaving`) had been counted in that faculty's bucket; a question of his is never an arm. `row_writers` is **not** the faculty: every one of these rows goes through `residents._write`, which calls `store.set` with `writer="mind.residents"` so the key keeps the memory tool's grammar, so the writer column reads `mind.residents` for a loom arm, a reverie arm and a live curiosity alike; the faculty is the prefix and each bucket's `faculty`/`writes` name the arm site in source. `render_rows` is the two rows the faculties write themselves — `mind.curiosity` and `mind.reverie`, **which does exist**: `reverie.py:87` hands `REVERIE` to `loom.nightly_for`, whose `write_state` at `loom.py:287` writes it — with their presence, age and **top-level field names only**, because `top_question` is his words and `resolved_refractory` is keyed by slug. One bounded scan (`scan.cap` 5000) and two keyed reads; `scan.capped` says when a count is the scan's and not the population's |
| `GET /api/mind/curiosities/items` | *(262, added)* **the curiosities themselves, newest first, bounded.** The census above counts by prefix and returns no key; this returns the rows, because Ryan asked for them (2026-10-23: *"the console may list my curiosities and the other items. This is a personal hobby project for myself and only I have access to the console"*). Each item carries `key`, `slug`, `text` as the writer stored it, `chars`, `words`, `bucket`, `writer`, `age_s` (the payload's own stamp) and `row_age_s` (the state row's `updated_at`, its last write) — two different questions, so two fields — plus `fields`, every other payload key **by name and type**, dumped rather than whitelisted so a writer that grows a column shows up without this route being edited. Each item also carries `kind` (task 284), which since **295** is the row's own `kind` field and no longer a label computed from the key's prefix: `question` for a plain row where 284 said `free-text`, and the two glance kinds unchanged because those were already the writer's. Ordered by `updated_at` falling back to `ts`, **an undated row sorting last** because an unknown age is not a fresh one. `limit` (default 50, max 500) and `offset` are refused out of range as **422** — `_int_param`'s spelling, the one this API already uses — never clamped; an offset past the end is an empty page and not an error. `n` is the population, `returned` this page, `more` whether another exists. One bounded scan (`scan.cap` 5000) with `scan.capped` when the page came from a capped scan |
| `GET /api/mind/domain/{name}?limit=` | one mind domain: how many, how old, how long, **and what it says** *(262 reversed the count-only rule; this row said “never the words” until 269 step 5 caught it)*. `returned` is the page, `total` the population, `cap` the bound that stopped the page by name and value. *(brief 649 slice 6)* nineteen names, eleven of them new, each of those with a `summary` its card draws — see "More kinds of thought" below. *(brief 973)* `projects`: one item per project on `state.mind.goals` (active or archived) with `state`, `done`, `of`, `last_worked_age_s`, `page_id`, `page_name` and `stages` (each with its `state` and `done_age_s`); `taste`'s summary gains `depth_on` and each taste `joined_in` (the rows whose `joined_into` names it), `last_occasion_age_s`, and per occasion `lines` (the robot's own line, read from `turns` by the occasion's ids) |
| `GET /api/mind/rhythm` | *(task 112 C.5, added)* **the rhythm baseline as a grid, and where the robot is in it.** `cells` is every cell of `state.mind.rhythm_baseline.cells_coarse` with its three probabilities and the count beside each (`presence_p`/`n`, `music_p`/`music_n`, `heard_per_hr`/`heard_n`), `now` is `state.mind.rhythm_now`'s cell, its confidence source and how many deviations are ripe, `days_folded` is how many days the nightly faculty has folded, and `absent` says why anything is missing. **The grid is `2 x 24`, not `7 x 48`**: `mind/rhythm.py:116`'s `cell_key` is `f"{'wknd' if weekday >= 5 else 'wkdy'}:{hour}"`, so weekdays fold together and hours are whole — RRRobot's heatmap was day-of-week by half-hours and the shape did not come across with the idea. **A cell never folded is `null`, never `0.0`**: a probability of zero is a reading ("this hour has been seen and he was not here") and an unfolded hour is not that; `n` is 0 for both, so the value is the only place the difference can live, and a heat row that drew them alike would be lying in a colour. Bounded by construction rather than by a cap — the writer makes exactly 48 cells, so there is no limit to get wrong and no scan to shed — and it is two `state` reads. **Counts and probabilities only**: a deviation carries its `kind` and its cell, which are labels, and the route serves neither those words nor any others |
| `GET /api/perception/objects?limit=` | located objects, map-frame pose; robot-relative bearing is `null` with its reason |
| `GET /api/series` | the series catalogue: names, units, scan caps (task 112 B.2) |
| `GET /api/series/{name}?since=&limit=` | one bounded, whitelisted time series — see below. *(brief 649 slice 6)* eighteen names, seven of them new; a `since` that is not a time is **400** |
| `GET /api/runs?session=&since=&limit=` | the run ledger with gate decisions and timings. *(task 188)* **One session: the conversational one unless asked.** `?session=all` is every session, `?session=conversation` is the gateway's own (`BRAIN_SESSION_ID`) said explicitly, and any other value is that session alone. The answer carries the `session` it read |
| `GET /api/turns?session=&since=&limit=` | the transcript. *(task 188)* **One session's, and the conversational one unless asked.** Absent, empty and `conversation` all mean the gateway's own session (`BRAIN_SESSION_ID`); `all` is every session; anything else is that session alone. The answer carries the `session` it read, so a page can show which transcript it is showing. Until 188 an absent `session` meant NO filter, so every one of the store's 36 sessions -- the inner life among them -- rendered in the conversation view |
| `GET /api/jobs?stamps=` | jobs with schedule, last run, after-guard state. *(task 21 Part D.3, added)* The nightly window's completion stamps (`nightly:<faculty>@<date>`, `weekly:<faculty>@<sunday>`) are **excluded by default**; `?stamps=1` includes them, and `stamps_hidden` counts what was left out |
| `GET /api/ledger?source=&event=&kind=&days=&since=&limit=` | any ledger source; *(brief 649 slice 3, added)* one source's rows **by event** or **by kind**, with a **count per UTC day** of each named event — see "The ledger by event and by kind" below. An unknown `source` is **400** (it answered an empty page until slice 3) |
| `GET /api/mind/agenda?limit=&days=` | *(brief 649 slice 4, added)* what it means to bring up: `state.mind.agenda`'s items in the decider's order, each with what holds it down, the families and topics that are cooling, the `agenda.*` and `mind.say` rows, and a count per UTC day — see "The agenda, speaking up, addressing and the questions" below |
| `GET /api/social/speaking_up?limit=&days=` | *(brief 649 slice 4, added)* what it did unprompted and what it held or declined: the one decider's state and each of its rows as a sentence |
| `GET /api/social/addressing?limit=&days=` | *(brief 649 slice 4, added)* was that for me, in full: the addressing state with the wall time it was entered, each gate decision as a sentence, today's lines taken and left, the dismissals |
| `GET /api/mind/questions?limit=&days=` | *(brief 649 slice 4, added)* the questions it keeps for him, every open curiosity by how it will be settled, what it has worked out for itself, the questions he answered and each judgement of his words |
| `GET /api/body/rest?limit=` | *(brief 649 slice 5, added)* awake, dozing or asleep and since when; the last 24 hours as stretches read off the `body.rest` rows, each change with the cause its rest beat names; the sleep need over the day |
| `GET /api/body/mute?limit=&days=` | *(brief 649 slice 5, added)* the mute: who set it and since when, each mute and release as a sentence, and the countdown to its release when one is running (the mind's own derivation, asked and not copied) |
| `GET /api/perception/scene?limit=&days=` | *(brief 649 slice 5, added)* the scene description and what it is seen doing, off `state.room_now`; the newest scene events; a count per UTC day of events, describes and descriptions |
| `GET /api/perception/identities?limit=&days=` | *(brief 649 slice 5, added)* faces in view, and the face ids created, recognised and re-keyed, each as a sentence, with a count per UTC day |
| `GET /api/perception/comings?limit=&days=` | *(brief 649 slice 5, added)* arrivals, departures and returns as sentences with a count per UTC day, and who was in view when over the last 24 hours, a strip a person |
| `GET /api/perception/vocabulary?limit=&days=` | *(brief 702b, added)* what the object detector looks for: `state.perception.objects.vocabulary`'s three tiers (standing, recent, trial), each name with its evidence and source, the aliases, the list's size and its changes in the last hour, and the nightly's standing rebuild (`state.mind.objects.standing`); `days` is accepted and unused |
| `GET /api/mind/music?limit=&days=` | *(brief 649 slice 5, added)* what it heard playing: now, the robot's day of tracks, the last night's summary, and whether the music service is reachable |
| `GET /api/tools/usage?limit=&days=` | *(brief 649 slice 5, added)* calls and failures per tool and UTC day (one bounded aggregate over `tool_calls`; no argument or result is read) and each outside service's state |
| `GET /api/mind/affect?days=` | *(task 23 Part A, added)* mood, soma and drives over time: the last 24 h at the engines' own cadence and the last `days` (default 30, 1..365) at one point per service day, plus the events that moved them and the current `state` rows. `days` out of range is 422, not a silent clamp |
| `GET /api/mind/route?since=&limit=` | *(task 23 Part A, added)* the route decisions with the fields `docs/rules/mind-inner-voice.md` names — floor score, route pressure, identity gates — carried under their own names, each row linked to its `run_id`/`session_id`, plus the durable intents split open/resolved/expired. *(354)* `made`: the newest `mind.made` rows (`at`, `topic`, `text`, `why`), what the robot wrote when it was restless |
| `GET /api/mind/night?date=` | *(task 23 Part A, added)* one target date: the window table from the `nightly:` stamps (faculty, start, end, ms, calls, tokens, outcome, gaps), any `weekly:` stamp whose week contains that date, the digest's eight fields verbatim, and the `daily_digest` including its spoken-against-attempted line per session. Defaults to today |
| `GET /api/mind/pages` | *(topic pages, landing 1)* the read-only review page's list: every `state.mind.page.<id>` row as `{id, name, kind, state, strength, rows{kind: n}, candidates, unfiled, last_touched, written}`, ordered by id, with `last_pass` (the filing leg's own outcome) and `missing`. No write route exists under `/api/mind/pages` |
| `GET /api/mind/pages/{page_id}` | *(topic pages, landing 1)* one page: `summary`, the `page` row as stored, `members` (each `{ref, kind, standing, held, why, at, filed_at, line, gone}`: `why` says by key, by the writer, or by the matcher and on which words), `unfiled` (`{ref, why}`), and `series` (the page's own `page.*` ledger rows, newest first). *(landing 3)* also `levels` (`gist`, `short`, `summary`, `known`, `missing`, `unsure`, `earlier`, `open`, `doing`, `digests` *(landing 7: each `{id, from, to, stale, merged_into, retired, rows, lines}` with every line's rows; `retired` is when a digest with no row left was retired)*, `asks` *(landing 5: the question each gap armed, its route and nights armed)*, `card`; the gist and summary name the known lines they rest on and each known line its `rows`), `versions` (each `{rev, ts, why, changes, card}`, newest first) and `run` (the page's last nightly run: calls, lines refused, rows unfiled and kept); *(landing 8)* `links` (`kept`: each `{to, name, why, refs, source, strength, at, strength_now}`; `proposed`: each `{to, score, at, n}`, `n` the proposal's own number the writer cites it by (`l<n>`); `refused`: the page ids refused for good; `apart`: the page ids it is held apart from, from the interests row's `apart` pairs); the list rows gain `rev`, `card_at`, `due` and the list `last_cards`; *(landing 6)* and `want`, `bar` (as of the request) and `jumps` (the events that raised the want); *(553)* and `card_try`, the last card attempt (`{at, outcome, tries}`: `outcome` is `written` or `failed`; each of `tries` is one call, `{why, error, finish_reason, reply_chars}`, `why` "" for the call that wrote the card, `finish_reason` and `reply_chars` the failed reply's (`length` is a reply its ceiling cut), null where the call had none; null before a page's first attempt); *(landing 10)* the list rows and `summary` gain `names` (the other names the page goes by: the one matcher's aliases) and `levels` gains `names` (each `{name, rows}`: the rows the name rests on, struck with them); a forgotten page (`state` `forgotten`) shows `versions: []` and each `series` row as `{id, ts, event, page, other, at}` only, never a ref, a reason or a card. *(landing 4)* the list gains `index` (`text`: the prefix section as it would be sealed now, `tokens`, `budget`, `on_turn`: the pages with a short form for a turn). 400 for an id that is not lowercase words joined by hyphens; 404 for no such page |
| `GET /api/mind/speech?date=` | *(task 23 Part A, added; task 30 Part B extended)* a day's turns grouped by session, each assistant turn with `speech_outcome`, `spoken_ms`, `chunks` and becoming's own corpus mark, with per-session and whole-day totals. *(task 188)* **Scoped to the conversational session unless asked**, `?session=` as on `/api/turns`, and the answer carries the `session` it read; the totals are of that scope. The totals are `attempted` (every outcome but `silent`), `heard` (`spoken` plus `cut`), and one count per outcome under its own name, so `heard` and `spoken` are never the same number by accident. **Every row also carries `gate` and `reason`**: null on a turn that produced a run, and the deciding gate's own name and reason string (`GateStack`'s vocabulary -- `addressing:nobody-visible` (643; `presence:empty-room` before it), `rest:stir`, `floor:margin:ambient`, `gateway:no-speech`) on a turn that produced none. Those turns have no `turns` row to read, so they are read from the `turn_null_run` ledger rows, appear with `role` `user`, a null `text` (a dropped turn persists no transcript), `transcript_chars`, `transcript_words`, `n_present`, `n_present_fresh` and `turn_marks_id`, and are counted by the `no_run` total. Defaults to today |
| `GET /api/mind/inner_life?session=&limit=` | *(task 191, added)* **the inner life's passes, collapsed**, for the conversation view (RYAN-DECISIONS 75: "maybe in the chat but a minimized by default that could be expanded"). Newest first, one entry per PASS, each with `run_id`, `ts` (its FIRST turn's, which is where it belongs in a merge by time), `trigger`, `why`, `state`, `ms`, `effects` (the `mind.inner_life` row's integer counts), `drops` (that row's `reason -> n` breakdown, which is **not** a count), `line` (the collapsed form, for example `inner life, conversation ended: 1 note, 1 feeling, 1 question`), `collapsed: true` and the pass's `turns`. **A pass is a row with a `run_id`**: the faculty also writes `capped` bookkeeping rows and refusal rows, and neither renders as a pass. `effects` is **null**, not `{}`, for a turn pair with no row behind it -- `without_row` counts those -- because "no effects" and "not recorded" are different facts. `?session=` is `/api/turns`'s vocabulary with `inner_life` as the default; **`all` is 422 here**, since a widened read would label his own turns as the robot's thinking |
| `GET /api/health` | brain, each engine's `/health`, store, perception socket, integrations' reachability, uptime, versions, and *(task 34, added)* `pulls` — what the robot has fetched from this brain. *(Task 118)* `units` is this box's `--user` units (`perception`, `brain`) read by `systemctl`; `engines` is `[{name, host, url, health}]` for Tier A, Tier B, TTS and STT, probed at the addresses the running config uses (`BRAIN_TIER_*_URL`, `BRAIN_VOICE_*_URL`), never at a constant |
| `GET /api/knobs` | *(task 13 Part A, added)* every declared knob with its `type`, `min`, `max`, `choices`, `restart_required` and whether a write applies live. The knobs editor's list; `GET /api/state/knobs` returns the same rows undecoded |
| `GET /api/debug/heap` | *(brief 885 (3a))* **the heap census**, read-only, run only when called and on a worker thread (`brain/heap_census.py`): `gc` (`get_count`, `get_stats`, `objects_per_generation`, `frozen`, `enabled`), `rss_bytes`, `types` (the top 40 collector-tracked types as `{type, objects}`), `types_seen`, and `growers`: the top 10 types that grew since the PREVIOUS call (`since`, `since_s`; the counts are kept in memory between calls, so the first call's list is empty), each `{type, objects, before, grew, owners}` with up to 5 sampled objects' `owners` as `{referrer, name}` (the holding container's type, and the module-level or attribute name it is kept under where one is found). `gil_ms` is the census's own cost: `walk` (the one C pass over the heap), `referrers` (the `gc.get_referrers` walks naming owners) and `longest` (the longest single hold); `cpu_ms` its thread's CPU. **503** while a census is already running |
| `GET /api/prompt?session=&limit=` | *(task 98, added)* **the picker for the Prompt view**: the assembled contexts the brain still holds, newest first, one row per turn (`id`, `session_id`, `at`, `assemblies`, `prefix_tokens`, `tail_tokens`, `total_tokens`, `history_turns`, `truncated`, `scene_in_prompt`, and `said` — the first 120 characters of that turn's words, so a person can recognise the turn). No prompt text beyond `said`; `sessions[]` and `ring` carry the ring's bounds and counts. *(task 188)* **Scoped to the conversational session unless asked**, `?session=` as on `/api/turns`; `said` is a turn's own words, so the picker was a transcript of every session before that |
| `GET /api/prompt/latest?session=` | *(task 98, added)* **the context the robot was fed most recently**, whole: both messages verbatim, the blocks each message is made of, the seal, the scene, and the tokens. `?session=` picks a session; *(task 188)* **without it, the conversational one** (`conversation` says so explicitly, `all` is the newest of any session). **404** when nothing has been assembled yet |
| `GET /api/prompt/{prompt_id}` | *(task 98, added)* one held context, the same document. `prompt_id` is the ring's own integer id (nothing hands a `run_id` to the assembler). **404** when it has been evicted or the brain has restarted since; **422** for an id that is not an integer. Both of these and the row above answer **503** on a brain with no context assembler |

## The overview poll (task 112 B.1)

`GET /api/overview` — the Organism View's badges in **one** call instead of
seven. Read-only. No parameters: a query string is ignored, and the sessions
the read is scoped to are the two the console was mounted with (see
"Sessions" below), which a caller cannot ask for or widen.

**Shape.** Seven domain keys, plus `ts`, `window_s` and `absent`. The first
line of each row is task 112 B.5's list (with task 228's three under `quiet`);
the second is *(brief 649 slice 2, added)* the map's new figures, each with
its source and its null reason in "The map's figures" below:

| key | fields |
|---|---|
| `world` | `camera_ok`, `camera_ok_from`, `room_age_s`, `n_present`, `objects_n`, `entities_capped`, `gist_age_s`<br>*(added)* `named_n`, `unnamed_n`, `arrived_age_s`, `left_age_s`, `music_playing`, `attentive_n`, `scene_activity`, `interruptible`, `scene_age_s` |
| `perceive` | `faults`, `sev_last_s`, `describes_per_min`<br>*(added)* `heard_age_s`<br>*(slice 3, added)* `taken_today`, `overheard_today`, `heard_today`, `heard_capped` |
| `feel` | `valence`, `arousal`, `emotion`, `drives`, `resting`, `rest_depth`<br>*(added)* `rest_need`, `rest_sleep`, `rest_deep`, `rest_cause`, `trend`, `opinions_n` |
| `think` | `preoccupation`, `rhythm_cell`<br>*(added)* `agenda_n`, `agenda_superseded_n`, `agenda_want`, `thought_age_s`, `thought_trigger`, `noticed_n`, `noticed_day`, `goals_n`, `beliefs_n`, `intentions_n`, `questions_n`, `last_pass_state`, `last_pass_age_s` |
| `act` | `runs_today`, `last_run_state`, `muted`, `robot_app`<br>*(added)* `gaze_who`, `gaze_policy`, `head_gap_deg`, `pose_age_s`, `body_app`, `body_status_age_s`, `head_moving_ticks`, `head_clamped_ticks`, `speaking`, `spoke_age_s`, `last_turn_age_s`, `replies_attempted`, `replies_heard`, `replies_capped`, `tool_calls_today`, `tool_errors_today`, `tool_calls_capped` |
| `remember` | `becoming_date`, `episodes_n`, `people_n`<br>*(added)* `night_date`, `night_steps`, `night_ok`, `night_failed` |
| `quiet` | `engagement`, `resting`, `rest_looked_at` *(649 slice 5: was `resting_at`)*, `muted`, *(task 228)* `addressing`, `addressed_by`, `overheard_since_open` |

The table above is **task 112 B.5's** list, not B.1's. B.5 checked every field
against its writer and the list changed: `think.route_last` and
`think.intent_last`, `remember.things_n` and the `feel.rest` string are **gone**
(no writer, or a reading of a table nobody fills), `feel.rest` became
`resting` and `rest_depth` from `mind.rest_beats`, `quiet.rest_beats` became
`resting` and `resting_at`, and `world.camera_ok_from` and
`world.entities_capped` were added because a derived boolean must say what it
was derived from and a capped count must say it was capped. The removals keep
their `absent` entries (`think.route_last` has one) so a reader who asks for the
old name is told why it is not there. Asserted field by field in
`tests/contract/test_console_overview.py`.

*(brief 649 slice 5, a field renamed.)* `quiet.resting_at` is now
`quiet.rest_looked_at`, and the old name answers in `absent` with why. It is `mind.rest_beats`' own `at`, and
`mind/residents.py:rest_beats` rewrites that row on **every** run of its
ten-second job: it is when the job last looked, never when the robot fell
asleep or woke. The page's rest chip said "since" about it and no longer
does. Since when is `now.since_ts` on `GET /api/body/rest`, below.

**`absent` is part of the contract, not a debug aid.** Every `null` above
appears in `absent` keyed `"<domain>.<field>"` with the reason it is null. A
reader never has to decide whether a field is zero, unwritten or broken.
**A field with no writer is `null`, never a stand-in**: a badge reading 0
because nobody writes the number is worse than a badge reading nothing,
because 0 is a reading.

Fields with **no writer in the store today**, and so always `null`:

* `act.robot_app` — nothing in the store records whether the robot app is
  attached; `/api/health` covers the engines, not the app. *(brief 649 slice
  2)* It stays `null` with that reason, because the reason is still true of
  the store. What the map draws instead is `act.body_app` and
  `act.body_status_age_s`, the body's own status frames as the brain holds
  them in memory.
* `think.questions_n` *(brief 649 slice 2)* — the questions it keeps for him.
  No row holds the count: they are curiosity records, one `state` row each
  under the `curiosity.` key prefix, and this route reads `state` once by
  exact key. Served as `null`; never a zero, which would say he has been
  asked nothing. *(slice 4)* The plan's 7.10 is built as
  `GET /api/mind/questions`, which counts them through the status index of
  brief 648 (a second query on `state`, so not this route's), and the map's
  "questions" figure is fed by that route's card.

Fields **derived rather than stored**, named as such:

* `world.camera_ok` — no stored boolean exists. `CameraHealth` raises and
  clears `camera_fault` rows, so "ok" is the absence of a recent fault. With
  **no** perception rows at all it is `null`, because the absence of a fault is
  then not evidence of health.

**`think.preoccupation` carries `{present, n, age_s}` and never the text, and
never its length either.** A preoccupation is Ryan's words. The badge needs to
know there is one, how many, and how old; the words are not a badge, and
**`chars` was removed in B.5 because the length of one concern is a fingerprint
of it** -- with one open preoccupation, a character count is a measurement of
that sentence. `n` is how many are open, which is a count of rows and not a
measure of what they say. The same rule governs every field here — counts,
stamps, labels, lengths, and no text of his anywhere in the response.

**Ages, not timestamps** (`room_age_s`, `gist_age_s`, `sev_last_s`): the page
wants "how stale is this", and computing it client-side would put the browser's
clock in the answer. The raw stamps stay on each domain's own route.

### The map's figures (brief 649 slice 2)

The plan's gap 7.1: the figures the Organism map draws, served by the one
poll instead of fetched by each card. Additive: no field above was renamed or
removed. Every one reads a table or `state` key that its writer was read for
(the writer is named), and each is `null` with the reason shown here when
that source has nothing to say. A figure that counts the rows of a table that
answered is `0` on an empty store, which is a reading.

| field | source (and its writer) | `null` when |
|---|---|---|
| `world.named_n`, `world.unnamed_n` | `state.room_now` `people` and `unknowns` (`perception/room.py`), the two counts it writes beside `n_present`: how many it can name, and how many it cannot | the row has no such count, or there is no row |
| `world.arrived_age_s`, `world.left_age_s` | `ledger`, source `perception`, events `person.enter` and `person.leave` (`perception/people.py`): seconds since the newest of each | none among the newest 4,000 perception rows this read takes, which is a window of rows and not of time, and is not "nobody ever came" |
| `world.music_playing` | `state.mind.music` through the scrobbler's own reader, `mind.music.playing` (its `last_check.state` is `playing` and `last` names a track). As fresh as the scrobbler's tick. The track is not served | the row does not exist. A row whose newest check is not `playing` is `false` |
| `world.attentive_n`, `world.scene_activity`, `world.interruptible`, `world.scene_age_s` | `state.social.scene` (`brain/social/scene.py:scene_row`): a count of `people[].attentive`; `activity` (perception's closed activity words, or `unknown`) and `interruptible` passed through as the scene carries them (a word, or a number in 0..1); the age of the row's `ts`, which is when the scene last MOVED (it is written on change) | the row does not exist (the social scene has written none, or is switched off), or does not carry that field |
| `perceive.heard_age_s` | `turns` of the conversation's session: seconds since the newest row with `role = user` and `source` `voice` or `overheard`. A typed message (`web`) is not heard | no such turn among the newest 600 `turns` rows of the session |
| `perceive.taken_today`, `perceive.overheard_today`, `perceive.heard_today`, `perceive.heard_capped` | *(slice 3)* the same `turns` read, today's `user` rows (UTC, as `runs_today`): the lines it took as a turn (`source = voice`), the lines it heard and kept without answering (`overheard`, `turn/engine.py:RunEngine.overheard`), and the two together. No query was added. `heard_capped` is true when today runs past the 600 rows read, and the three counts are then floors. A line it **dropped** and did not keep has no `turns` row: it is a `turn_dropped` ledger row, counted by `GET /api/ledger?source=gateway&event=turn_dropped&days=1` | the `turns` table could not be read. On a store with no turn they are `0` and `false`, which is a reading |
| `feel.rest_need`, `feel.rest_sleep`, `feel.rest_cause` | `state.rest` `need`, `sleep`, `cause` (`turn/gates.py:RestScalar.snapshot`, the sole writer): the sleep need, how far under the resting line it is (0 when it is not resting), and what caused the last flip of `resting` (the gate's own words: `decay`, `rested`, a wake's reason, `self-doze:<variant>`) | no row; a row written before brief 637 has no `need` or `sleep`; `rest_cause` is null until the row has seen a flip |
| `feel.rest_deep` | the rest gate's own `deep` on that row: `sleep` at or past `REST_DEEP_AT`. With `resting` it tells a doze from the night's sleep, so a page needs no threshold of its own | no row, or the row has no `sleep` |
| `feel.trend` | `state.mind.mood` through `mind.mood.summary`, the view `/api/mind/affect` serves: the mind's own words for where the fast layer is going. `""` is its reading for "no trend" and is served as such | no mood row |
| `feel.opinions_n`, `think.goals_n`, `think.beliefs_n`, `think.intentions_n` | `state.mind.opinions`, `.goals`, `.belief`, `.intentions`: the population `/api/mind/domain/{name}` serves as `total`, by the same function (`domain_views.domain_population`). `goals` counts the active and the archived | no row, or the row carries no container. A container that is there and empty is `0` |
| `think.agenda_n`, `think.agenda_superseded_n`, `think.agenda_want` | `state.mind.agenda` (`mind/agenda.py`): `agenda.count`, the number `/health.mind.agenda.items` reports; how many of them are raw items marked superseded (never raised); and the top of `agenda.by_want`'s order over the rest, an item's value times its cooling now. Counts and one number: no subject, no words | no row (nothing has collected an agenda item, or the collection is switched off); `agenda_want` is null when nothing on it could be raised |
| `think.thought_age_s`, `think.thought_trigger` | `state.mind.inner_life` `last_thought` (`mind_loop/inner_life.py:note_thought`): seconds since `at`, and `trigger`. Written only by a pass that closed with a line, so this is its last THOUGHT, not its last pass. The thought's text is not served | the row carries no `last_thought` |
| `think.noticed_n`, `think.noticed_day` | `state.mind.subconscious` `today` (`mind_loop/subconscious.py`): the sum of `today.counts` less the passes that noticed nothing, and `today.day`, the mind's own local day the count is for. The day travels with the count because this route does not know the mind's time zone | the row carries no `today` counts |
| `think.questions_n` | none (see "no writer" above) | always |
| `think.last_pass_state`, `think.last_pass_age_s` | `runs`: the newest row on the inner life's session, its `state` and the age of its `ts` | no such row among the newest 2,000 `runs` rows; or the brain has no mind, so no session is the inner life's |
| `act.gaze_who`, `act.gaze_policy` | `state.body_pose` `who` and `policy` (`body/telemetry.py:body_pose_row`): the roster key the head was last sent to and the gaze policy's kind | no row; or nothing is commanding the head (the writer stores both as null) |
| `act.head_gap_deg` | the same row: `measured_yaw_deg - yaw_deg`, where the daemon measured the head against where it was sent, in degrees of yaw, left positive | no row; or the frame carried no measurement (a body older than 0.8.27, or a head it could not read) |
| `act.pose_age_s` | the same row's `received_at`, this box's own clock: seconds since the brain last received a pose | no row |
| `act.body_app`, `act.body_status_age_s` | NOT THE STORE: the body's last `status` frame as the brain holds it in memory (`BodyTelemetry.motion_detail`, the reader behind `/api/health`'s `brain.body.motion_detail`): its `app_version` and the age of the frame. The body sends one every few seconds while it is connected | the brain holds no body telemetry; no status frame has arrived since it started; the frame carried no version |
| `act.head_moving_ticks`, `act.head_clamped_ticks` | the same frame's `head_speed` counters, unprocessed: the denominator and what the head-speed limit held back | as above; or the body reports no head-speed budget |
| `act.speaking` | `state.social.scene` `conversation.speaking`, as of the scene's last change | no scene row, or no such field |
| `act.spoke_age_s`, `act.last_turn_age_s` | `turns` of the conversation's session: seconds since the newest `assistant` row whose `speech_outcome` is `spoken` or `cut`, and since the newest row of any kind | no such turn among the newest 600 |
| `act.replies_attempted`, `act.replies_heard`, `act.replies_capped` | the same read, today's rows (UTC, as `runs_today`): `/api/mind/speech`'s `attempted` and `heard` for the conversation, by the same function (`mind_views.reply_counts`). `replies_capped` is true when today runs past the 600 rows read, and both counts are then floors | the `turns` table could not be read |
| `act.tool_calls_today`, `act.tool_errors_today`, `act.tool_calls_capped` | `tool_calls` rows of today (UTC), every session's (the table has no session column): how many, and how many carry an `error`. Past 200 rows both are floors and `tool_calls_capped` is true | the `tool_calls` table could not be read |
| `world.seen_phrases_n` | *(slice 6)* `state.mind.seen_activity` and `state.mind.seen_activity_day` (`mind/seen_activity.py`: the nightly's ledger and the tick's day row): how many phrases it knows him by, through the faculty's own table over both (`seen_activity.known`), so today's sightings count | neither row exists |
| `feel.tastes_n`, `feel.interests_n`, `think.rituals_n` | *(slice 6)* `state.mind.taste`, `.interests`, `.rituals`: the population `/api/mind/domain/{name}` serves as `total`, by the same function (`domain_views.domain_population`). Interests counts the faded with the held | no row, or the row carries no such container |
| `feel.vitals_n`, `feel.vitals_degraded_n` | *(slice 6)* `state.mind.soma` `vitals` (`mind/soma.py:tick`): how many vitals it keeps and how many are `degraded`, the count `/api/mind/domain/soma`'s summary serves | no row, or the row carries no `vitals` |
| `feel.appraisal_age_s`, `feel.appraisal_stale` | *(brief 705)* `state.mind.appraisal`'s `ts` against the appraiser's period (`freshness.APPRAISAL_PERIOD_S`, `mind_appraise`'s 10 s): the row's age and `true` once it is older than that period. The appraiser is superseded under `BRAIN_SOCIAL_MOMENT=1`, so on such a box the row is stale for ever and says so | no row |
| `feel.need_age_s`, `feel.need_stale` | *(brief 705)* `state.mind.need_lane`'s `ts` against the residents' period (`freshness.NEED_LANE_PERIOD_S`, 10 s), the same rule | no row |
| `feel.connection` | *(brief 705)* `state.mind.need_lane` `levels.connection`, the connection need the lane elects from | no row, or no `levels.connection` |
| `feel.presence_samples_n` | *(brief 705)* `state.mind.drives` `social_sources.samples`: how many presence samples the connection level was walked from. `0` is an EMPTY read (no evidence), not "he was just here" | no row, or a row from before 705 |
| `feel.rhythm_age_s`, `feel.rhythm_stale`, `feel.rhythm_days_n`, `feel.rhythm_samples_n` | *(brief 706)* `state.mind.rhythm_baseline` through `freshness.rhythm_marks`: seconds since the END of the newest day it folded, `true` once older than `freshness.RHYTHM_PERIOD_S` (two days plus the nightly window's end: the fold writes past days only), how many days it has folded, and how many presence samples the newest day was folded from (`samples_by_day`) | no row; age, stale and samples also while it has folded no day (`rhythm_days_n` is then 0); samples also for a day folded before 706 |
| `think.ritual_given_age_s` | *(slice 6)* `state.mind.rituals`: seconds since the newest `last_honored` among its rituals, a ritual GIVEN with a spoken line (`rituals.honor`) | no row; or no ritual has been given yet |
| `think.activity`, `think.activity_age_s` | *(slice 6)* `state.mind.activity` (`mind_loop/activities.py`): the activity in force and seconds since `since_ts`. `activity` is `""` when the row says nothing is in force, which is a reading (the age is then since it ended) | no row: it has begun nothing of its own in this store |
| `think.forecasts_open_n`, `think.surprise_age_s` | *(slice 6)* `state.mind.predict` (`mind/predict.py`): how many forecasts are not yet scored, and seconds since the newest of the surprises it keeps (the last five) | no row; `surprise_age_s` also when none it scored surprised it |
| `remember.note_waiting`, `remember.note_things` | *(slice 6)* `state.mind.correspond` (`mind/correspond.py:compose`): whether the night's note is still on its shelf, by `correspond.shelf_end` from the return the row carries (`returned_ts`, which the agenda's collect writes), and how many things it reports | no row: no night has composed a note |
| `remember.night_date`, `remember.night_steps`, `remember.night_ok`, `remember.night_failed` | `jobs` rows keyed `nightly:<step>@<date>` (`mind.nightly.stamp`): the newest target date among the newest 120 stamps, how many steps it has, how many ended `success` and how many ended `error`, `timeout` or `abandoned`. A `deferred` or `skipped` step is neither | no nightly stamp in `jobs` |

**`act.last_run_state` changed meaning, and that is the fault this slice
fixed.** It was the newest `runs` row of ANY session, so an errored pass of
the robot's own thinking (a run on the inner life's session) turned the Act
stage red, and so did a bench session's. It is the newest run **of the
conversation's session** now, and the newest pass is `think.last_pass_state`.
`act.runs_today` is unchanged: every session's `runs` rows of the day.

**Sessions.** The route hands the read the two names the console was mounted
with: the conversation's (`ConsoleAPI.session_id`) and the inner life's
(`.proposer_session`, the mind's own config; `None` on a brain with no mind).
They scope `act.last_run_state`, `think.last_pass_*`, `perceive.heard_age_s`
and the `act` fields read from `turns`. No parameter selects them and the
page never spells either.

**Bounds.** Seven reads, **one query per table at most** — `state` (all keys in
one `IN`: *(slice 6)* nine more keys ride that one query, and the figures they
feed are computed by the functions the domain pages serve their summaries
with, a row that will not summarise costing its own figure and nothing else),
`entities`, `runs`, `ledger`, and *(brief 649 slice 2)* `turns`,
`jobs` and `tool_calls`. Row caps: ledger 4,000, entities 5,000, runs 2,000,
turns 600, the nightly stamps 120, today's tool calls 200. Rates are over a
300 s window, reported as `window_s`. Measured **under 50 ms on a seeded
store**, asserted by `tests/contract/test_console_overview.py`. The body's
status is three attribute reads on the event loop before the store read is
handed to a worker thread; it makes no store call.

**Concurrency: it sheds, it does not queue.** One composite read at a time
(`OVERVIEW_CONCURRENCY = 1`); a second concurrent caller gets **503** with
`retry_after_s: 1` and the reason, immediately. The API must never block the
turn path, and a queue of polls from several open browser tabs would sit in
front of the robot's own store work. Two concurrent reads of the same four
tables would return the same badges a moment apart, so the second buys nothing
and costs the turn path.

## The ledger by event and by kind (brief 649 slice 3)

The plan's gap 7.2 (`docs/tasks/drafts/console-organism-refinement.md`).
`GET /api/ledger` read the newest rows of a whole **source**, so a card had
to take them and pick through. Gate decisions share `gateway` with all the
body's telemetry, so the console's gate trace (the newest 40 gateway rows)
could come back nearly empty. Three parameters were added. Without any of
them the route answers as it always has, except that an unknown `source` is
now refused.

| parameter | what it does | bound |
|---|---|---|
| `source` | *(as before)* one source, or several separated by commas | *(slice 3)* each must be one of the store's 26 (`brain/console/ledger_views.py:SOURCES`, held equal to `schema.sql`'s CHECK by test) |
| `event` | the rows whose payload `event` is this. Up to **8** names separated by commas: the page is the newest `limit` rows across them | one indexed query a name, each `LIMIT limit`; `limit` is 1..1000 as before |
| `kind` | the rows that carry **no** `event` and whose payload `kind` is this. One name. A gate decision is `{"kind": "gate", ...}` (`turn/gates.py:_record`), so `?source=gateway&kind=gate` is the gate trace | the kind is tested over the source's newest **4,000** no-event rows (`KIND_SCAN`); `scan` in the answer says how many there were and whether that bound was reached |
| `days` | adds `counts`: rows per **UTC day** of each named `event`, over the last `days` days, today last. 1..**31** | walks back from the event's newest row, 500 at a time, until it leaves the window or has read **5,000** rows of that event (`COUNT_SCAN`) |
| `since` | *(as before)* rows at or after this stamp | with `event` or `kind` it is applied to the rows read, newest first, and not in the query, where it would make the read walk every older row of the event |

**Every query is the existing event index and nothing else**:
`ledger_source_event_id (source, json_extract(json, '$.event'), id DESC)`,
migration 0016's, the one `/api/series` has read through since task 112 B.6.
`event` is `source = ? AND <event> = ? ORDER BY id DESC LIMIT ?` through the
store's own `event` key; `kind` is the same index's NULL-event range, newest
first; a count's pages add `id < ?`. No index and no migration were added.
What it cannot do without one, a `kind` inside one EVENT's rows, is refused.

**400, before the store is touched**, with the reason and the bound in
`detail`:

* a `source` that is not one of the 26;
* an `event` or `kind` that is not the shape of a name the writers use (lower
  case letters, digits, `.`, `_`, `:`, `-`), or is longer than **64**
  characters; more than 8 events, or more than one kind;
* `event`, `kind` or `days` without **exactly one** `source` (the index leads
  with it);
* `event` and `kind` together; `days` without `event`;
* `days` that is not a whole number in 1..31;
* with `event` or `kind`, an `order` other than `id desc`.

`limit` is still refused with **422** by the bound every paged route shares.
**An event name is checked by shape, not against a list**: the code has no
registry of event names to check against. A name of the right shape that
nothing writes answers an empty page and a zero count, which is the truth
about the store, and the answer echoes the `filter` it applied.

**Shape.** The route's own envelope (`count`, `returned`, `total: null`,
`limit`, `ledger`), and with `event` or `kind`:

| key | what |
|---|---|
| `filter` | `{source, event: [...], kind, since}`: what was applied. **A page with no `filter` did not filter**: a brain older than slice 3 ignores `event` and answers the source's newest rows, and the console reads the absence as that |
| `scan` | with `kind`: `{name: "KIND_SCAN", value, scanned, capped}`. `capped` true means the source holds more no-event rows than were searched, so an older row of this kind may exist |
| `counts` | with `days`: `{day: "utc", days, from, to, cap, events, unread}` |

`counts.events[<event>]` is `{total, today, by_day, newest_ts, newest_age_s,
scanned, capped, floor_day}`. `by_day` has every day of the window, a day
with no row as `0`. `newest_ts` and `newest_age_s` are the event's newest row
at ANY age, so "when did it last happen" is answered for an event with
nothing in the window; both are `null` for an event with no row at all.
`capped` true means the walk read 5,000 rows without reaching the start of
the window: `floor_day` is the day it stopped in, whose count is then a
floor, and the days before it are **left out** of `by_day` rather than
served as zero. An event whose count could not be read is `null` under
`events` with its reason under `unread`.

**The count sheds; the page does not.** A request with `days` goes through
the gate `/api/overview` and `/api/series` share (`OVERVIEW_CONCURRENCY`)
and answers **503** with `retry_after_s: 1` rather than queue behind them.
Without `days` it is one bounded read, as the route always was. Every read
is off the event loop (brief 490). Read-only: no ledger row is written for a
read.

**What reads it.** The console's cards over `gateway` rows (`body.doa`,
`body.touch`, `body.gesture`, `body.emotion`, `body.sfx`,
`body.sfx_suppressed`, `recall`, `turn_dropped`, `turn_merged`,
`stt_name_fixup`, `echo_suppressed`), `mood` rows (`mood.exchange`) and
`social` rows (`social.openness`), and its gate trace (`kind=gate`).
`GET /api/state/ledger?where={"source": ..., "event": ...}` has reached the
same index since task 112 B.6 and still does; it validates nothing and
counts nothing.

## The agenda, speaking up, addressing and the questions (brief 649 slice 4)

Four read-only views, one per card of the Organism
(`brain/console/social_views.py`), the plan's gaps 7.3, 7.4 and 7.10. Each
reads a few `state` rows by exact key in one query and the `social` ledger
through the bounded reads of "The ledger by event and by kind" above.
**No index and no migration**: the ledger reads are migration 0016's event
index, and the curiosity rows are read through the `curiosity_status`
expression column of brief 648 (migration 0028), never by the bare
`curiosity.` prefix.

**Parameters, validated at the boundary.** `limit` is the rows of each list,
default **40**, 1 to **200**; `days` is the count window in UTC days, default
**7**, 1 to **31**. Anything else is **400** in the error envelope, before the
store is read. Each route counts
or scans, so each goes through the gate `/api/overview`, `/api/series` and the
ledger's count share and answers **503** with `retry_after_s` rather than
queue. Every answer carries `absent`, the reason for each thing it could not
serve; a count of rows that found none is `0`, and a reading whose row was
never written is `null`.

**Every name is its writer's**, and four of the plan's were not what they
said (`tests/contract/test_console_social.py` holds each to the writer):

* `social.addressing`'s `since` and `spoke_at` are stamps on the gate's
  **monotonic** clock. The wall time a state was entered is served as
  `since_ts` under `state`, the `ts` of the newest `social.addressing` transition row
  into that state; the seconds left in the reply window stay with the running
  process (`brain.social.addressing.window_left_s` on `/api/health`), and
  `reply_window_s` is the window's length, the code's constant.
* `social.question_left` is the question the room last **emptied on**, not
  the one holding the floor. Whether a question of the robot's holds the
  floor is computed for each voice turn and stored in no row: **no source**,
  and `absent.question_waiting` says so. A gate decision carries that turn's
  word as `question`.
* a curiosity's `held` is brief 625's hold (at the last decay pass he could
  not be asked: nobody known in view, the mute on, or the robot resting), not
  "kept to ask him". What makes a curiosity a question for him is its route
  (`mind/pursuit.py:route_of`).
* a `curiosity.answered` ledger row (`memory` source,
  `brain/mind_loop/curiosity_answers.py`) is one **judgement** of an
  exchange, not one answer: it names the curiosities his words answered, the
  siblings closed with them and the realizations they settled. An answered
  question is the curiosity row itself, resolved with his turn as its source
  (its `answer` his words). *(brief 725c)* `statements` maps each row closed
  or settled that was NOT asked aloud to the judgement's one statement of his
  answer, and `refused` lists the picks of such rows the rule refused, each
  `{key, why, statement}` (`why`: his words are a question, request or
  command; no statement; not drawn from his words alone; shares no word with
  its question *(725d)*; only touches its topic; not on its subject; spent
  on the question asked aloud). Both are
  absent when empty.

`GET /api/mind/agenda` reads `mind.agenda` and never calls `agenda.load`
(which writes). `items` is every item in `mind.agenda.by_want`'s order, each
with `subject`, `origin`, `target`, `best_moment`, `value`, `cooling`, `want`
(value times cooling now), `raise_pressure`, the shelf it has left, `ref`
(what a `social` row carries as `agenda_ref`), and `standing`: `waiting`,
`held`, `superseded` or `expired`, with `held_by`, the decider's own word for
what holds it (`agenda.due_refusal`, asked at the item's own moment with its
own person present). `families` (the newest **60**) and `cooling` are what is
resting after a raise; `raised` is the newest `agenda.raised`, `declined`,
`taken_up`, `family_cooled`, `answered` and `cooled` rows; `lifecycle` the
`created`, `expired`, `superseded`, `reopened` and `moment_any` rows; `say`
the `mind.say` rows; `counts` six of them per day. `summary` is what a card
draws: counts, the strongest want and its origin, ages.

`GET /api/social/speaking_up` reads `social.moment`, `social.declines`,
`social.last_bid` and `social.own_line`. `decisions` is the newest
`social.act`, `social.outcome`, `social.submit` and `social.initiate` rows,
each with a `standing` (`acted`, `held`, `declined`, `outcome`, or `idle` for
an occasion nothing was offered at) and a `sentence` built from the row's own
closed words and numbers: the reason is the field the row carries (`why`,
`refused`, `held_by`, `shut`), and the gate's draws are the occasion row's
`welcome`. A sentence never carries a `want` or a cause's words, which ride
on the row beside it for the page. `snaps` is the `social.decision` rows;
`openness` the changes; `moment` the decider's state with its durations aged
from the row's own stamp; `declines` the robot-day's declines before the gate
was asked, `current` only while the row's day is the robot's day now. So
that one card says one day, this route's `counts` (and the summary's
`*_today`) are on that same robot day, 04:00 to 04:00 local, and say so
(`counts.day: "robot"`); every other count route is UTC's (`"utc"`).
*(Brief 649 slice 7, added)* `score` is how its acts of the count's window
landed: `{ days, day, from, acts, judged, positive, neutral, negative, capped,
cap }`, the `social.outcome` rows' own `verdict` tallied over the newest
**400** of them (`SCORE_ROWS`) from the window's first day on, on the same
robot day as the counts (`day`). `acts` is
the count's total of `social.act` rows; an act with no outcome row reached no
body or has not been judged yet. `capped` true means the read stopped inside
the window and the tallies are floors.
*(Brief 695, added)* `unmute_damper` is the mute's damper on the gate, off
`state.mute`: `{ weight, half_life_s, muted, since_unmute_s, now }`, the
gate's own `POST_UNMUTE_DAMPER` and `POST_UNMUTE_HL_S` and its arithmetic
(`moment.post_unmute_damper`): `weight` while muted, after an unmute that
halving every `half_life_s` from the row's `updated_at`. No row: `muted` and
`since_unmute_s` null and `now` 0.

`GET /api/social/addressing` reads `social.addressing`,
`social.question_left` and `social.moment`'s `withdrawn`. `decisions` is the
newest gate rows (`gateway`, kind `gate`), each a `sentence` from the row's
`admit`, `gate`, `reason`, `trace` and `detail.addressing`, with `verdict`,
and `nobody_in_view` true on a refusal of the empty-room rule
(`addressing:nobody-visible`). `today` counts taken, left, left by verdict
and nobody-in-view among the newest 1,000 gate rows; `capped` says when every
row read was today's and the counts are floors. `transitions` and
`dismissals` (`social.dismissal`) are sentences too.

`GET /api/mind/questions` reads the live curiosity rows and the resolved
ones, each under a cap of 2,000 rows that `scan` reports. `by_route` is every
open question by how it will be settled (`asked`, `search`, `look`,
`observe`); `questions` the ones asked of him, loudest first
(`pursuit.asked_rows`' order), each with its text, `held` and `held_s`, and
`asked_n`, `asked_age_s` and `asked_state` from the agenda's family table;
`realizations` the open rows of kind `loom` and `reverie`; `answered` the
rows he answered, with `source` (his turn) and `answer_chars`, the length of
his answer and never its words; `judgements` the newest `curiosity.answered`
rows, each a `sentence` of counts, with `counts`, the judgements per day.

## Rest and sleep, and the mute (brief 649 slice 5)

Two read-only views, one per card of the Organism
(`brain/console/rest_views.py`), the plan's gap 7.5. Each reads one or two
`state` rows by exact key and ledger rows through the bounded reads of "The
ledger by event and by kind" above. **No index and no migration.** `limit`
(default **40**, 1 to **200**) is the rows of each list and `days` (default
**7**, 1 to **31**) the count window, validated as slice 4's are: anything
else is **400** before the store is read. Each walks a day of rows, so each
goes through the gate the overview shares and answers **503** with
`retry_after_s` rather than queue. Every answer carries `absent`.

**Every name is its writer's**
(`tests/contract/test_console_rest.py` holds each to the writer), and the
plan's leads were wrong in four places:

* `mind.rest_beats` does not say since when: its row is rewritten on every
  run of the job. `state.rest` holds no since-when either (the gate's `since`
  is on its monotonic clock). `since_ts` is the stamp of the `body.rest` row
  that first shows the state; `since_at_least` is true where that stretch
  opens on a silence in the rows and not on a change.
* a `body.rest` row does not carry what caused a change. Its `reason` is why
  the row was written (`cadence`, `resting`, `quiet`, `depth`), and a restart
  mid-doze writes a `resting` row with nothing changed, so a change is two
  consecutive rows disagreeing. The cause is the rest beat's: a `memory`
  `mark_moment` row whose `source` is `rest` and whose text is the code's own
  phrase with the cause in brackets. A beat is matched to the change within
  90 s of it; `cause_from` says `rest beat`, `state.rest` (the newest change,
  from the gate's own row) or nothing.
* the mute's history is five kinds of row: `body.mute_released`,
  `body.mute_by_voice` and `body.mute_taken_back` (the plan's three), the
  console's own `robot_action` rows whose `action` is `mute` or `unmute`, and
  a `body.gesture` row that fired (two knocks on the head).
* the countdown is stored nowhere. `release` is
  `due_leave` (`brain/mind_loop/presence.py`) asked with no minimum age: the
  mute on, his last `person.leave` stamped at or after the mute was set, no
  `person.enter` or `person.identity_resolved` of his since. `release_ts` is
  `MUTE_LEAVE_COOLDOWN_S` after that leave, the age the mind's own tick
  (`mind_residents`) asks the same function for. The view holds no copy of
  the rule.

`GET /api/body/rest` reads `state.rest` and `mind.rest_beats`, the newest
2,000 `body.rest` rows and the newest 400 moments. `now` is the state
(`awake`, `dozing`, `asleep`; `resting` for a row from before brief 637,
which cannot tell a doze from sleep), `need`, `depth`, `sleep`, `cause` and
`cause_words`, `since_ts` and `since_at_least`. `ribbon` is the last **24**
hours as `stretches`, each `{state, from_ts, to_ts, s, open, opened, cause,
cause_from}`; a silence between two rows longer than two cadences and a tick
is a stretch of `unread`, because nothing says what the robot was then.
`totals_s` sums each state. `changes` is each change newest first with a
`sentence` built from the states, the duration and the cause's closed word;
`need.points` is the sleep need at each cadence row. Dozing against asleep
is the rest gate's own `REST_DEEP_AT`, read through the overview's reader.
`days` is taken and unused: the ribbon is a day.

`GET /api/body/mute` reads `state.mute` through the writer's own reader
(`muted_from_row`: the json is the bare boolean). `since_ts` is the row's
`updated_at`. `set_by` is the newest history row that set the mute to what
it is now, only when that row stands within 10 s of the state's own last
write; otherwise `null` with its reason. `history` is each row newest first
with `by` (`console`, `gesture`, `voice`, `leave`), `action`, `muted`, `set`
and a `sentence` of the row's closed words; the console's and the gesture's
rows share their event with rows that are not mutes, so each is looked
through under its own scan (400 and 200). `release` is `null`, or `{leave_ts,
leave_row, who, gone_s, after_s, left_s, due, release_ts, released_by}`;
`left_s` is never negative and `due` is true once the wait has passed.
`absent.release` says why none is running: the mute is off, he has not left
since it was set, or he came back. `counts` is the three `body.mute_*` events
per day.

## The scene, faces, comings and goings, music and tools (brief 649 slice 5)

Five read-only views, one per card (`brain/console/world_views.py`), the
plan's gaps 7.6 and 7.8, with slice 4's parameters, **400** and **503**.
**No index and no migration.** The room's keys and the perception events are
read through `brain/row_keys.py`, and `tools/row_keys_lint.py` holds the
module to them (`tests/contract/test_console_world.py` holds the rest).

`GET /api/perception/scene` reads `room_now`'s `gist` (`text`, `age_s`,
`activity`, `interruptible`, `people_in_frame`, `tier`) and `doing`, the
newest `sev_event` rows (`text`, `doing`, `actor`, `trigger`, `emitted`,
`confirmed`, `salience`, `clip_s`) and a count per day of `sev_event`,
`sev_call` and `gist_call`. Perception leaves the description off the room
row once it is older than its own bound: a `null` `gist` is "none fresh
enough" (withheld), which `absent.gist` says, and is not "never described".
`summary` carries ages, the activity word and counts, never the words.

`GET /api/perception/identities` reads the roster for the faces in view and
the newest `person.minted`, `person.identity_resolved` and
`person.key_migrated` rows, each with a `sentence` of keys, names, counts
and scores, and `key`, the person page's. `down_today` counts the
re-keyings read here that stepped down the ladder (`direction: down`).
No event records two ids becoming one: a merge is `merged_into` on the
person's `entities` row, so nothing here counts merges.

`GET /api/perception/comings` reads the newest `person.enter`,
`person.leave` and `person.reappear` rows as sentences, with a count per
day. `strip` is the last **24** hours, a row a person: a closed stretch is
one `person.leave` row (it ends at the row's stamp and began its own
`present_s` before), read from the newest 600 leaves; an open one is a
roster entry of `room_now`, only while that row is inside the brain's own
bound on its age (`gates.room_age`). A key migrates while a person is in
view, so a name gathers the keys it was seen under and an unnamed key is a
row of its own. At most **24** people are listed, the named first.

`GET /api/mind/music` reads `mind.music` through the scrobbler's own reader
(`mind.music.playing`), the day's `scrobble` rows through
`mind.music.played` (the robot's day, 04:00 to 04:00 in the mind's default
zone, which the answer names), the last night's `day` summary, and
`state.integration.roon`. `summary` is playing or not, ages and counts; a
track's title is on `now`, `last` and `today.tracks` only.

`GET /api/tools/usage` counts `tool_calls` per tool and UTC day over the
last `days` days in one GROUP BY over the newest 5,000 rows by id (the
table has no index on its stamp or name, so the bound is a row cap);
`arguments` and `result` are not selected. `by_day` is `{day, tool, n,
failed, ms_mean, ms_max}` and `tools` the same per tool, busiest first, cut
to `limit`. When the window's start is still behind the scan, `scan.capped`
is true, `floor_day` is the day the scan stopped in (a floor) and the days
before it are left out, never drawn as zero. `services` is one entry per
integration (`home_assistant`, `roon`, `briefing`) from its
`state.integration.<name>` row: `reachable` is `null`, not `false`, where
no row has been written.

## The mind domains and the object list (task 112 B.3)

`GET /api/mind/domains` — every domain, its `n`, its `updated_age_s`, whether
it is present. **No items.**

`GET /api/mind/domain/{name}?limit=` — one domain's items as
`{chars, words, age_s}` plus short enumerated labels (`label`, `kind`,
`topic`, `state`, `status`) and an `id`. Whitelist; an unknown name is 404
naming what exists. Domains: `preoccupation`, `curiosity`, `opinions`,
`intentions`, `tasks`, `reverie`, `belief`, `goals`, and the eleven of brief
649 slice 6 ("More kinds of thought" below). **A name is whitelisted only when
a faculty writes its key**: a whitelisted name that can never fill is worse
than a 404, because the 404
names what exists and the empty page implies a writer. **`goals` and
`interests` were both gone for that reason** (task 112 B.5 group 4) **and each
came back the day it had a writer**: `goals` in task 324 (`mind/goals.py`
writes `state.mind.goals`), `interests` in brief 649 slice 6 (`mind/interests.py`,
brief 450, has written `state.mind.interests` since it was built; this
paragraph and the route's own comment said "nothing writes it" until then).
`goals` is the only domain with TWO containers: `goals`
(active and paused) then `archived` (done and let go), active first because
that is what the page asks, and every item carries its own `status` so a
reader tells them apart off the item rather than off its position. Its `total`
counts both. `curiosity` and `reverie` are **scan-served**: their items are not a
container on their own `state` row but the `curiosity.<slug>` and
`curiosity.reverie-<id>` rows, read by prefix, so their `items` come from the
same scan `GET /api/mind/curiosities/items` performs and their `total` is
that prefix's population. The Reverie card reads this route for exactly that
reason (269 step 2): filtering the shared `/items` page client-side drew
whichever reverie arms fell in the first page of the whole family — measured
at **0 of 36, under a denominator of 186**.

**Counts (269 step 4).** `returned` is this page, `total` the population,
`null` only where the route cannot know it. `n` survives here as an **alias
of `total`** because on this route it always meant the population — except
on the row-served branch, where it meant the page and is therefore
**removed** rather than redefined. `cap` names the bound that stopped the
page by name and value: `ITEM_LIMIT` (200) when the caller named no smaller
limit, `limit` when it did. `truncated` says which bound bit, and this route
takes **no `offset`**, so a page that hit its cap says so and points at the
faculty's own card, which pages.

> **262 REVERSED THE RULE THAT STOOD HERE, and the old text is kept so the
> reversal is legible.** It read: "These routes never carry the text, and that
> is the whole design. A preoccupation, a curiosity, an opinion is *his
> words*. They carry lengths, stamps, labels and counts — not truncated text,
> not a preview, not the first forty characters." Ryan, 2026-10-23, asked
> directly: *"the console may list my curiosities and the other items. This is
> a personal hobby project for myself and only I have access to the console"*.
> **So the items carry the text as the writer stored it**, with `chars` and
> `words` beside it because a results file or a log line quotes a length by
> default and not the sentence (decision 107). A label is still only carried
> when it is **≤ 40 characters and has no spaces**, i.e. an enumeration the
> mind chose, because a `label` field holding a sentence is prose wearing a
> field name. The `privacy` field on every response now describes the route
> rather than contradicting its own payload.

`GET /api/perception/objects?limit=` — `kind=object` entities with their
map-frame pose, `last_seen_age_s`, confidence and source; plus
`map_bearing_deg` and `map_range_m` **from the map origin**, and the body's
current `yaw_deg`.

> **`robot_bearing_deg` is always `null`, with its reason, and is not
> computed.** `state.body_pose` carries `yaw_deg` and `pitch_deg` and **no
> position** (`row_keys.BODY_POSE_WRITES`), and nothing else in the store
> records where the robot is — so a bearing from the robot to an object is not
> derivable here. A plausible-looking number would be the worst kind of wrong,
> because it would be plotted. `GET /api/perception/object_bearing` asks the
> Pi, which knows its own pose, and is where a real bearing comes from.

### More kinds of thought (brief 649 slice 6)

The plan's gap 7.9. Eleven more names on the same route, each read from the
one `state` row its faculty writes (`brain/console/faculty_views.py` has the
specs and the writer each field was read at; `loom` is declared beside
`reverie`). Everything above holds for them: the whitelist, `returned`,
`total`, `cap`, `truncated`, `absent`, the item shape. Three things are new,
and only these eleven carry them:

* **`summary`**: what the faculty's card draws. Counts, labels, ages and
  numbers; never a sentence. `null` where the row has never been written (a
  count of 0 is a reading, and a row nobody wrote holds none), and `null`
  with `absent.summary` where it could not be built. The eight older domains
  serve no `summary` key at all. `GET /api/mind/domains` builds none.
* **each item's own fields** beside `text`, typed and aged (the table).
* **`updated_age_s` is the row's last write** (the store's `updated_at`),
  because these payloads carry no stamp of one name. The eight keep their
  payload's `ts`.

A row that is **written and empty** is not a row nobody wrote: the gains row
is an empty mapping until an origin has an answered outcome, and it answers
`total: 0`, a `summary` of zeros and `absent` saying "is written and holds
nothing yet". A row never written answers `total: null`, `summary: null` and
"has no row yet".

| name | `state` key (writer) | items, in this order | what an item adds | `summary` |
|---|---|---|---|---|
| `rituals` | `mind.rituals` (`mind/rituals.py`) | each ritual, as stored; `text` is its title | `trigger`, `person`, `origin`, `live`, `honored_days`, `occasion_days`, `last_honored_age_s` (GIVEN: a spoken line), `last_fired_age_s` (claimed), `skipped`, `pending` | `n`, `live`, `by_status`, `last_honored_age_s`, `last_fired_age_s`, `pending`, `raised`, `refused_condition` |
| `taste` | `mind.taste` (`mind/taste.py`) | each target, strongest FELT first; `text` is its label | `charge`, `conf`, `felt` (the faculty's own gate, `taste.gated`: 0 until the confidence earns it), `seen`, `src`, `concept`, `last_age_s` | `n`, `likes`, `dislikes`, `unfelt`, `concepts`, `newest_age_s` |
| `interests` | `mind.interests` (`mind/interests.py`) | each entry, the held first by strength, then the faded; `text` is its topic | `charge` (as of its last touch), `charge_now` (`interests.decayed_charge`), `core`, `meta`, `source`, `evidence_n`, `last_age_s` | `n`, `active`, `faded`, `core`, `meta`, `last_pass` (`date`, `age_s`, and that pass's `added`, `reinforced`, `revived`, `faded`) |
| `soma` | `mind.soma` (`mind/soma.py`) | the five vitals in the faculty's order; `text` is the vital's name | `status` (`ok`, `degraded`, `unknown`, `off`), `since_age_s`, `reason`, `value`, `line` (what it is told about itself, there only while degraded), `streak_bad`, `streak_good`, `owed`, `parked` | `n`, `ok`, `degraded` (names), `by_status`, `tick_age_s`, `stale` and `stale_after_s` (the consumer's own freshness bound), `intended` |
| `predict` | `mind.predict` (`mind/predict.py`) | each SCORED forecast, newest first; `text` is its id | `scored_age_s`, `cell`, `llm`, `null` (the two Brier scores), `occurred`, `disagree`, `sentence` | `open_n`, `last_forecast_age_s`, `scored_n`, `llm_brier`, `null_brier`, `better`, `disagree`, `surprises_n`, `last_surprise_age_s`, `consume`, `eligible`, `below_skill_gate`, `published_age_s`, `horizon_s`; `open` (at most six: `id`, `made_age_s`, `due_in_s`, `cell`, `p`, `null`) and `surprises` (`event`, `age_s`, `p`, `sentence`) |
| `loom` | `mind.loom` (`mind/loom.py:nightly_for`) | **scan-served**, as `reverie`: the `curiosity.loom-<id>` rows, newest armed first | the curiosity item's own fields | `night`, `live_arms`, `expired_arms`, `arm_ttl_s`: last night's count |
| `motive_gains` | `mind.motive_gains` (`mind/motive_gains.py`) | one an origin (the row IS the mapping), the learned first; `text` is the origin | `gain`, `mean`, `rows`, `held`, `since_age_s` | `n`, `learned`, `held`, `raised`, `lowered`, `rows_to_learn`, `enabled` (`BRAIN_MIND_MOTIVE_GAINS`, through the faculty's own reader in the running brain) |
| `activity` | `mind.activity` (`brain/mind_loop/activities.py`) | each activity it has begun or ended (the row's `last`), newest first; `text` is its word | `last_age_s`, `in_force` | `activity` (null when nothing is in force), `since_age_s`, `reason` (one of the writer's six), `was`, `signature`, `pressure`, `music` (`zone`, `volume`), `music_held_for_s`, `done` |
| `seen_activity` | `mind.seen_activity` (`mind/seen_activity.py:nightly`) | each `phrase@cell` the night has folded in, most recently seen first; `text` is the phrase | `cell`, `count`, `first_seen_age_s`, `last_seen_age_s`, `who_n` | `folded`, and from the faculty's own `health()` over this row AND the tick's day row: `phrases`, `keys`, `sightings`, `pending`, `unfolded_days`, `last_fold`, `today`, `confirm_count`, `returning_gap_days`. Built without this row once the day row exists |
| `correspond` | `mind.correspond` (`mind/correspond.py`) | the one note, when it has words; `text` is the note | `date`, `written_age_s`, `things` | `date`, `written_age_s`, `things`, `empty`, `waiting`, `counts`, `rows_n`, `returned_age_s`, `gap`, `shelf_s` |
| `people` | `mind.people` (`mind/people.py`; the posteriors inside it are `mind/receptivity.py`'s) | each record, him first, then by familiarity; `text` is the one-line summary, or the key | `name`, `familiarity`, `warmth`, `first_met`, `last_seen`, `last_seen_age_s`, `faceless`, `relation`, `aliases_n`, `facts_n`, `facts` (at most twelve, strongest first: `text`, `kind`, `provenance`, `salience`, `learned_at`), `receptivity` (`answered` and `initiated`: `rows`, `wins`, `losses`, `own`, `mean`) | `n`, `by_status`, `faceless`, `facts_n`, `newest_fact_on`, `last_seen_age_s`, `forgotten`, `own_after_rows` |

`mind.eras` is **not served**, though the plan lists it: its one write is
inside `mind/eras.py:weekly`, which does nothing until an era is open, and
nothing in the tree opens the first. A request for `eras` is the 404 that
names what exists.

**A `sentence`** (a scored forecast's, a surprise's) is built on the server
from the row's closed words and its numbers. **`receptivity.mean`** adds the
shared prior to the person's own wins and losses once there are
`receptivity.PER_PERSON_ROWS` of them and is the prior alone before that
(`own` says which), which is `receptivity.posterior`'s arithmetic; the
per-context cells are not served. **`waiting`** is `correspond.agenda_items`'
own three tests and its own shelf; it does not look for his return itself
(the agenda's collect does, and saves it on the row), so between his coming
back and that collect it reads as the agenda holds it.

**Bounds.** One `state` row read by exact key a request; `seen_activity`'s
summary reads one more by exact key through `seen_activity.health`; `loom` is
the bounded prefix scan `reverie` has always been. Nothing here writes: no
`load()` that seeds or saves is called (`rituals.load` would hand back the
two seed rituals for a store that holds none). No parameter is new; `limit`
is refused out of range as it always was (422, this route's `_int_param`).
Off the event loop.

### His asks (brief 859)

`asked` is served on the same route from `mind.asked` (`mind/asked.py`): what
he asked the robot to think over, the newest first, each item keyed by its id
(`t<turn id>`). `text` is its `subject` (one short line naming what he asked,
859b), else his words; the `sentence` is when, the subject, and where it
stands. Each item adds `subject`, `slips` (passes that spoke instead of
thinking), `state` (`open`, `has_something`,
`told`, `dropped`), `passes`, `asked_age_s`, `turns` (his turns that asked
it), `by` (`think_over` or `backstop`), `has` (what it came to) and
`ran_out`. No `summary`.

### `/api/runs` gains two derived fields (task 112 B.3)

`trigger` — the user turn's `source` (`voice`, `web`, `overheard`) joined on
`run_id`, or `null` when no user turn carries one. `null`, not `"unknown"`: a
run with no user turn is a different fact from a run triggered by nothing.

`was_silent` — the run reached `SILENT`, **or** its turn's `speech_outcome`
says `silent`. Either route counts; both already existed and neither had a
column.

Bounded: **one** `turns` query for the whole page (the run ids go in as an
`IN`), never one per run.

`speculation` *(brief 672, console slice 7)* — what became of the run's
speculative start at its first request, read off its `commit_to_submit` row's
`speculation` field: `{"outcome": "adopted", "lead_ms", "saved_ms"}`,
`{"outcome": "aborted", "cause"}` (a `turn/speculation.py:CAUSES` label), or
`null` when there was none to claim or no row. It rides the same single
`ledger` read as `honesty` (`HONESTY_SCAN` 500, newest first). The Speed page's
"Where the time went" card shows it once per run (`specBody`), the cause in
words (`SPEC_CAUSES`).

## The series feed (task 112 B.2)

`GET /api/series` — the catalogue: every name, its unit, what it measures and
its scan cap. Served so a page does not hard-code the list and the numbers below
have exactly one source.

**It publishes NO row rate** (amended 2026-09-26, task 112 B.5). A rate constant
was wrong three times over: per-hour guesses 15 to 65x high; then a measured day
used as the denominator of a reach it is not the denominator of; then a halving
of the run series to 23 when runs a day measured **42 to 163 this week, 19-day
median 128** (gx10-1, 139308dd). The day is bimodal — about twenty minutes of
Ryan speaking in twenty-four hours — so a mean over it is a number that is never
observed. A caller wanting a rate divides a response's `returned` by its
`scanned_span_h`, both of which are measurements of the same read.
(`n` until 269 step 5: it meant the PAGE here, which is the reading the
step 4 ruling removes rather than redefines.)

`GET /api/series/{name}?since=&limit=` — one series, **oldest first** so a
chart can plot it directly.

**The name is a whitelist key, not a query.** An arbitrary `?table=&column=`
would be a query builder pointed at the robot's own store. An unknown name is
**404** naming what does exist.

**Every point carries its own unit**: `{ts, v, unit, …}`, `ts` ISO with `Z`.
The unit is never inferred from the name — a point copied out of its response
still says what it is, which is how a ratio avoids being plotted as a
percentage.

**Counts (269 step 5).** `returned` is the page. `total` is the window's
population and is **`null` whenever `truncated` is set**, with the reason on
`total_unknown`: a read stopped by `limit`, `bytes` or `scan` left rows in
the window unserved and this route cannot say how many, so the page is never
published as the whole. `cap` names the scan's bound by name and value. This
route was **missed by step 4's sweep** — its `{name}` resolved to a knob
name, the request 404'd, and the fixture kept only 200s — which is why
`test_every_contract_route_was_either_reached_or_named` now fails on a route
the sweep cannot reach instead of losing it.

| series | unit | measures | rows/24 h (measured) | scan cap |
|---|---|---|---|---|
| `first_sound.speech_end` | `ms` | end of speech to first sound, **speech_end-anchored** (the true leg, task 95 B.6) | 91 | 8,000 |
| `first_sound.attach` | `ms` | the same span **attach-anchored**, which understates by ~1.4 s | 91 | 8,000 |
| `text_to_voice` | `ms` | first delta (the STREAMING instant) to first audible sample, `chain.first_delta_to_first_audible_ms` (brief 662) | not yet measured | 8,000 |
| `commit_to_submit` | `ms` | the commit (the run's PENDING row) to its first request leaving, one `commit_to_submit` row per run; recall's wait is inside it (brief 667) | not yet measured | 8,000 |
| `second_pass.ms` | `ms` | the second-pass transcriber's latency per turn (task 108) | 21 | 8,000 |
| `mood.valence` | `ratio_-1_1` | mood valence (the row's key is **`v`**) | 91 | 8,000 |
| `mood.arousal` | `ratio_0_1` | mood arousal (the row's key is **`a`**) | 91 | 8,000 |
| `run.ttft_ms` | `ms` | time to first token per run | 46 | 8,000 |
| `run.total_ms` | `ms` | total run time | 46 | 8,000 |
| `mood.valence_slow`, `mood.arousal_slow` | `ratio_-1_1`, `ratio_0_1` | *(627; in the route since then and missing from this table until slice 6)* the slow layer under the felt mood, off the same row (`v_slow`, `a_slow`) | as `mood.valence` | 8,000 |
| `mood.valence_fast`, `mood.arousal_fast` | `offset` | *(627)* the fast layer's offset over the slow one (`v_fast`, `a_fast`) | as `mood.valence` | 8,000 |
| `drive.social`, `drive.restless`, `drive.competence` | `ratio_0_1` | *(649 slice 6)* each need's level at each mood tick: the `drives` the `mood_history` row carries (`mind/mood.py:history_row`), since `state.mind.drives` is overwritten and keeps no history. One series a name of `mind.drives.DRIVES` | not measured | 8,000 |
| `rest.depth`, `rest.need` | `ratio_0_1` | *(649 slice 6)* the rest gate's depth and its sleep need at each `body.rest` row the rest watcher wrote (`body/rest_watch.py`: one every five minutes, one a change, one a step of depth) | not measured | 8,000 |
| `replies.heard`, `replies.attempted` | `count_per_day` | *(649 slice 6)* **one point a UTC day**: the conversation's replies heard and attempted on it, by the Speech page's rule (`mind_views.reply_counts`). Each point also carries `day: "utc"`; the newest is the day so far | not measured | 3,000 turns |

**The seven of slice 6 (the plan's 7.7), and the one it could not add.** The
three ledger-fed kinds filter by SOURCE and EVENT before the cap, as the
`turn_marks` series do. The two over `turns` are **scoped**: the route hands
the read the conversation's session by the name the console was mounted with
(as `/api/overview`'s is), the response says which (`session`), and no
parameter selects it. They are **folded**: the scanned turns become one row
a day after the scan is measured, so `scanned_rows`, `cap` and `truncated`
still describe the read; a day inside the scan with no reply is a `0`, and
the oldest day of a scan that hit its cap is left out, because the scan
stopped inside it and its count would be a floor. **The head's gap (sent
against measured) is not a series**: the measured head is on `state.body_pose`
alone, overwritten by every pose frame, and the `body.pose` ledger row carries
the angle it was sent to and no measurement. `act.head_gap_deg` on the poll is
the one value there is.

**`since` is validated** *(649 slice 6)*. A `since` that is not an ISO time is
**400** before the gate and the store. It used to be dropped, and the whole
window was then served as if it had been asked for.

**The unit is a DAY, not an hour, and that is not a formatting choice.** These
counts are gx10-1's measurement over the 24 h to 2026-09-25 18:39Z on the live
store. The day is **bimodal** — about twenty minutes of Ryan speaking in
twenty-four hours — so an hourly rate for anything downstream of his voice is
either ~0 or ~180 and never the average. A first table here carried per-hour
estimates from each source's cadence and was **15 to 65x high**.

**The counting predicates, so the numbers can be reproduced.** gx10-1 counted
`turn_marks` rows with a non-null `chain` (first_sound) and with a non-null
`stt_source` (second_pass). **This route's predicates are narrower**, and
deliberately: a *series* point needs a value, so `first_sound.*` counts rows
whose `first_heard_anchor` matches **and** whose value is numeric, and
`second_pass.ms` counts rows with a numeric `second_pass_ms`. So a day's points
are **at most** the counts above and may be fewer — the table is the ceiling,
which is the right side to state for a reach estimate.

**The two first-sound series are never pooled.** Results 95: the same field
means different things on different rows and the two differ by ~1.4 s. A
pooled line would be a mixture of two quantities that looks like one. Each
point also carries `anchor`, so they cannot be merged downstream by accident.

**How far back `since` can reach.** Each response SAYS, in `scanned_from` and
`scanned_span_h`, measured from the rows it actually read. Nothing here
estimates it, and that is a correction: this paragraph gave the reach as *S/r*
— the scan cap over the series' own rows/day — and so claimed **~88 days** for
the 91/day series, about **100x too long** (amended 2026-09-26, task 112 B.5).

The two numbers are about different populations. `scan` caps the rows READ,
which is every row on the series' SOURCE; `per_day` counts only the rows this
series gets a point from. `body.pose` shares source `gateway`
(`brain/body/telemetry.py:108`) and outnumbers `turn_marks` by roughly twelve
to one, so 8,000 `gateway` rows is **under a day** of them, not three months.
The same error is available on any series whose source carries a busier event
than its own.

So `truncated: "scan"` is NOT rare, and a reader who expected it to be rare
would have read a capped response as a complete one. `scanned_span_h` is what
tells them otherwise, per response and without a census.

**THE CAP WAS NEVER RAISED; THE SCAN LEARNED TO FILTER** (task 112 B.6,
2026-09-26). gx10-1 measured what raising it buys: 8,000 → 200,000 took the
`turn_marks` points from 2 to 623 by reading a hundred times the rows, and the
answer still depended on the day, because the `gateway` source is 416,077
`body.pose` rows against 10,237 `turn_marks` — 94 percent of every scan was rows
no series uses.

So the series now filter by SOURCE **and EVENT** before the cap, through a
`where` key the store resolves to `json_extract(json, '$.event')` and migration
0016 indexes. On live-shaped data the series' query goes 52.2 → 10.1 ms and the
un-filtered control 184.6 → 21.8, for about 20 MB of index; `truncated: "scan"`
now means what it says, because the cap counts rows the series can use.

`scanned_span_h` remains the reach, and is now a window of the series' OWN rows
rather than of everything its source wrote.

**Caps and truncation.** `limit` defaults to 500, max 2,000; the response body
is capped at 512 KB; the source scan is capped per series above.
**`truncated` is a field, not an absence** — `null` when the whole window fits,
otherwise `"limit"`, `"bytes"` or `"scan"`, because which bound stopped it
determines the fix. `scanned_rows` says how deep the read went. A chart that
silently ended at a cap would read as "nothing happened after this", which is
a fact the response never had.

**Concurrency**: the same gate as `/api/overview` — sheds with **503** and
`retry_after_s: 1`, never queues.

## Write paths

The knobs table is the only tuning write path.

| method and path | body | effect |
|---|---|---|
| `PUT /api/knobs/{name}` | `{ "value": ... }` | validated against `type`, `min`, `max`, `choices`; 422 with the bounds on failure; `restart_required` knobs return 202 and a note. Brief 536: `robot.beep_volume`, `robot.chirp_volume` and `robot.thinking_volume` (0-4) answer **400** on failure, and a write stores `state.sfx_levels` and sends the body v2 `sfx_levels` frame; `GET /api/knobs` shows their `value` as the body reports it (`source: body`, `stored_value`, `applied`) or `applied: false` with a `note` starting `not applied:` |
| `GET /api/soul` | *(task 257)* `SOUL.md` **as the running brain loaded it**: the text, its `source` (`tree` or `override`), its sha256 and byte count, the sha and bytes of the override on disk and of the tree copy, and `restart_required` — true when the override on disk differs from what is RUNNING, which is the state an edit leaves until a gated restart. `?source=tree` returns the tracked copy's text, which is the way back |
| `PUT /api/soul` | *(task 257)* write Ryan's override to `<state>/prompts/SOUL.md`, atomically, keeping the previous copy as `SOUL.<utc stamp>.md`. **Outside the worktree**, because the live tree takes commits by `git pull` alone. Refuses an empty body (422) and one over the size bound (413); a byte-identical body is a no-op (200). 202 and the note "takes effect at 04:00, or at a restart" when written (brief 686: the 04:00 re-seal re-reads the identity files). One `console.soul_write` ledger row with the bytes, sha8 and whether a copy was kept — never the text |
| `GET /api/soul/self` | *(brief 686)* the soul as a view over what the robot has noticed of itself (`mind.selfhood.describe`): the text of record, each sentence with whose it is (`seed`, `ryan`, `self`), its strength and whether it stands, and beneath each its observation, the lived rows it stands on and any observation held beside it; every observation; the open proposals with before and after and what each stands on; every version with its date; `frozen`, `hold` and `ryan_approved` |
| `POST /api/soul/proposals/{n}/approve` | *(brief 686)* his approval of the FIRST held change (409 for any other); the approved change is written and sealed at the next 04:00 re-seal. After three approvals the hold lifts, except that a change removing or replacing a seeded sentence is held for his approval for good. One `console.soul_decide` ledger row |
| `POST /api/soul/proposals/{n}/decline` | *(brief 686)* declines the first held change; the ones built on it go stale and are proposed again against the real text. One `console.soul_decide` ledger row |
| `POST /api/soul/freeze` | *(brief 686)* `{"frozen": true\|false}`: one switch that stops every write the robot makes to the soul (its proposals and the night's re-seal); his own PUT still writes. 400 on any other body |
| `POST /api/soul/restore` | *(brief 686)* `{"version": n}`: a kept version back, written like his PUT (the copy before kept) with the owners that version had; 202, sealed at the next 04:00 re-seal or restart; 404 for no such version |
| `POST /api/robot/{action}` | `action` in `start`, `stop`, `deploy`, `volume`, `mute`, `unmute`, and the additions `restart`, `beep` and *(task 116)* `app_restart`; body per action (`volume`: `{ "level": 0..100 }`; `beep`: `{ "bank": "ack", "stop": false }`, both optional; `app_restart`: `{ "force": false, "app": "body" }`) | sends the matching body-protocol frame or systemd action; returns the resulting state. `app_restart` (RYAN-DECISIONS 23, "Restart the robot app") is the daemon's two-call way back against `CONSOLE_PI_DAEMON_BASE`: stop, poll `current-app-status` until the app is gone (a second stop for an app held in ERROR), start, poll until running; **409** with the run ids when a run's latest state in the last 900 s is not terminal, unless `force`; **502** with the step log and, for a state stuck at "stopping", the daemon-restart line only Ryan can run |
| `POST /api/voice/clone` | multipart: `audio` (wav), `ref_text`, `name`; `?replace=1` | checks the slug, the words, the size and RIFF/WAVE here, then **forwards** the clip (base64 JSON) to `POST <BRAIN_VOICE_TTS_URL>/voices` on the speech box with `BRAIN_VOICE_TTS_KEY`, which validates and stores it; returns the speech box's answer plus `forwarded_to` and `restart_required` (a gx10-2 unit). Writes nothing on the brain's box. A refusal on the far side comes back with its status; an unreachable one is 503 naming the address; nothing is enabled until `PUT /api/knobs/tts.voice`. CORRECTED 2026-09-30 (task 119 D): it wrote into gx10-1's checkout, unread by the engine on gx10-2 |
| `PUT /api/voice/settings` | speed, volume, and the engine's documented per-request options | stored as knobs |
| `GET /api/turn/sampling` | none | the reply's sampling (the turn engine's SPEAKING runs, where `BRAIN_TURN_*` applies; brief 721: NOT the inner voice's passes): `reply.<field>` for `temperature`, `top_p`, `top_k`, `presence_penalty` with `in_use`, `source` (`console`, `env` or `unset`), `console`, `env_default`, `env_knob`, `knob` and the bounds; `in_use` (what the next reply sends); `groups.<thinking|judging|describing>` (brief 721, the sampling table's groups): `fields.<field>` with `in_use`, `source` (`console`, `table` or `unset`), `console`, `default`, `knob` and the bounds, `in_use`, `applies_to`, `callers`; `applies_to` in words; `clear_with`; `others`, the callers no setting moves (the pinned floor classifier, the enrolment extractions' measured 0.7, the calls on the card), read-only; `callers`, every request site with its `work` (`brain/turn/sampling.py:CALLERS`) |
| `PUT /api/turn/sampling` | `{ "<field>": value or null, "<group>": { "<field>": value or null }, ... }` | validated at this boundary and **400** outside the bounds with nothing written: `0.1 <= temperature <= 1.5`, `0 < top_p <= 1`, `top_k` a whole number `>= 1`, `-2 <= presence_penalty <= 2`; an unknown field or group, a group that is not a non-empty object, a non-number or a non-finite value is 400 too. The reply's fields are stored in the `knobs` rows `turn.temperature`, `turn.top_p`, `turn.top_k`, `turn.presence_penalty` and installed on the running engine; a group's in `sampling.<group>.<field>` and installed on the table module (brief 721); rows are declared on first write, NULL is unset; the next call reads them: no restart. **`null` clears a reply field back to its `BRAIN_TURN_*` env default** (or to nothing sent) **and a group field back to the table's default**. One `console` ledger row `turn_sampling` per write: `changes.<field>` or `changes.<group>.<field>` with `old`/`new`, `in_use`, `groups_in_use`, `env_default`, `applied`. `PUT /api/knobs/{name}` on any of those names is handed to this route |
| `GET /api/turn/word_bias` | none | *(brief 722)* the console's word list as stored: `entries[]` (`text`, `strength` one of `light`/`medium`/`strong`/`ban`, `thinking`, `shared` `skip`/`include`, `added_at`, `forms[]` with `kind`, `form`, `ids`, `tokens`, `turned`, `shared_with` (up to five), `shared_count`, `biased`); `in_use.<speaking|thinking>` (`logit_bias`, `bad_words` installed on the running engine); `rates[]` (each entry's uses per 1,000 words of its spoken replies in the 7 days before `added_at` and since); `strengths` (the bias per strength; `ban` is `bad_words`); `limits`; `applies_to`, `expansion_rule`, `common_rule`, `speculative_decoding` in words. Store reads on a worker thread |
| `POST /api/turn/word_bias/preview` | `{ "entries": [...] }` | *(brief 722)* the list validated (400 as the PUT) and expanded through Tier A's own `/tokenize` WITHOUT saving: `entries[]` with their forms, `warnings[]` (an entry whose first token is shared: `tokens`, `would_also_turn_down` (five words, most frequent first), `message`), `compiled` (what each group would send). 503 when Tier A's `/tokenize` does not answer |
| `PUT /api/turn/word_bias` | `{ "entries": [ { "text", "strength", "thinking"?, "shared"?, "acknowledged"? } ] }` | *(brief 722)* replaces the list. **400** with nothing written: not a list, more than 24 entries, a text that is not 1-3 words of letters/apostrophes/hyphens within 40 characters, a duplicate (case-blind), a strength outside the four, a non-boolean `thinking`/`acknowledged`, `shared` not `skip`/`include`, an unknown field. **409** with the `warnings` and nothing written while an entry with a shared first token is not `acknowledged`. Else stored as the `knobs` row `turn.word_bias` (JSON, declared on first write), read back, installed on the running engine (the next reply carries it: no restart) and one `console` ledger row `word_bias`: `old`, `new` (text, strength, thinking, shared, biased_forms), `in_use`, `applied`. `PUT /api/knobs/turn.word_bias` is handed to this route |
| `GET /api/turn/word_bias/helper` | none | *(brief 722)* `top[]`: the thirty words and two- and three-word phrases its spoken replies (session conversation, `speech_outcome='spoken'`, action tags stripped) used most in the last 7 days, each with `its_uses`, `its_per_1000`, `his_uses`, `his_per_1000` (his voice and web turns, same window) and `ratio`; an item made only of function words is left out, as is one used fewer than 5 times; `listed` marks one already on the list. Store reads on a worker thread |
| `GET /api/stt/substitutions` | none | *(task 116)* `builtin` (`brain.turn.fixups.FIXUPS`, edited in code only), `wake_names`, `console` (the table this process applies), `stored` (`state.stt_substitutions`), `max_rules`, `semantics` |
| `PUT /api/stt/substitutions` | `{ "substitutions": [[heard, written], ...] }` | replaces the console's table and **applies it** *(task 116)*: validated by `fixups.compile_console_rules` (whole words, never a pattern; not a built-in's heard word; no replacement containing any heard word, so the set is idempotent; at most 64), stored in `state.stt_substitutions`, installed live, and installed again at the next mount from the stored row. 422 stores and installs nothing. The ledger row carries the count, never the words |
| `POST /api/speakers/{id}/relabel` | `{ "name": ..., "epoch": ... }` | updates `speaker_bindings` and emits `speaker_relabel` on the body protocol. **`{id}` is the binding key `<speaker_epoch>:<speaker_N>`** (task 34 Part C), which is what a turn row gives you (`turns.speaker` beside `turns.speaker_epoch`). A bare tag is accepted only when an epoch can be found -- `"epoch"` in the body, else the newest turn of the session carrying that tag -- and is otherwise **422 with no write**, because the diarizer's ids are positional and renumber on every STT rotation, so a row keyed on the tag alone relabels whoever speaks first on the next socket. The response carries `key` and `speaker_epoch`; the broadcast frame carries the **raw tag**, as `body-protocol-v1` 4.10 says it does |
| `POST /api/session/reset` | none | the 04:00 boundary, on demand |
| `POST /api/danger/wipe` | `{ "dry_run": true }` or `{ "confirm": "wipe N" }` | *(task 116, RYAN-DECISIONS 23)* the dry run returns the plan: every count erased (`turns`, `runs`, `tool_calls`, `embeddings`, `face_prototypes`, `speaker_bindings`, person `entities`, `state` rows under `mind.` `curiosity.` `enrolment.` `history.` `briefing.` `perception.persons` `room_now`, the mint crop directories) and kept (`knobs`, `jobs`, `ledger`, `schema_migrations`, other entities, every other `state` row counted by prefix, never listed), and `confirm_phrase`. A matching confirmation starts `brain.console.danger wipe` as a transient `systemd-run --user` service and answers **202**: that process stops perception and the brain, recounts and refuses on any difference from the confirmed total, writes a full backup, erases, and starts both. A stale phrase is **409** with the current plan. CORRECTED 2026-09-30 (tasks 124 and 127, RYAN-DECISIONS 25): `fact.` is also erased, and the **`ledger` is erased whole** and no longer kept. It is reported as `erase_whole` and kept out of the confirmation total, because perception grows it every second. The erase ends with a `VACUUM` |
| `GET /api/danger/wipe` | none | *(task 116)* the last wipe's verdict (`none`, `running`, `ok`, `failed`) from anchored lines of its own log, never from systemd after `--collect` |
| `POST /api/message` | `{ "text": ..., "client_msg_id": ... }` | *(task 114 Part D; Ryan, 2026-09-29: "the same "chat" side panel")* a typed message into the robot's conversation: one `Turn` with `trigger="web"` and `via="web"`, submitted exactly as the robot's own `chat.send` submits one, so the gates may drop it and the robot answers it aloud. `text` 1..2,000 characters after trimming, `client_msg_id` optional, 1..64 characters, echoed on the engine's `user_message` frame. **422** for an empty, over-long or malformed body, **503** on a brain with no turn engine. Answers `{run_id, admission, session, chars, client_msg_id}`; `run_id` is null when the gates dropped it. The `ledger` row carries `chars`, never the words |

Nothing writes to `turns`, `runs`, `tool_calls` or `ledger` through the API
itself. `POST /api/message` hands a turn to the engine, and the engine writes
its `turns` row as it writes every turn's.

## Perception proxies

Read-only, proxied over the perception socket:

| path | returns |
|---|---|
| `GET /api/perception/frame?source=head` | *(task 33 Part C.3, built)* the head camera's last frame as a JPEG thumbnail. `Content-Type: image/jpeg`, the bytes as perception wrote them, with `X-Frame-Age-S`, `X-Frame-Size` (`WxH`, measured from the JPEG's own SOF segment) and `X-Frame-Bound`. **No larger than the faces feed's frame size**: the served image's pixel dimensions are compared against `frame{w,h}` from `GET /api/perception/faces.json` and an image over that bound answers 503 rather than being served, so the bound is checked by the reader and not only promised by the writer. `?source=body` answers 503 (there is one camera, on the head link). Written by `perception/frame_snapshot.py`, which **ships off** -- `PERCEPTION_FRAME_SNAPSHOT=1` attaches it -- so the ordinary answer on a box that has not enabled it is 503 naming that variable. Refused past 30 s old (`FRAME_STALE_S`), for `faces.json`'s reason one step out: a page captioned "the camera's last frame" showing an hour-old picture while perception is dead is a false claim about the room |
| `GET /api/perception/mint-crop?pid=&which=` | *(task 35 Part D, built)* **what the camera saw at the moment a pid was minted.** `which` is `face` (the padded face crop) or `frame` (the whole frame, longest edge 640 px, so never larger than the faces feed's `frame{w,h}`); `Content-Type: image/jpeg` with `X-Crop-Which`, `X-Crop-Size`, `X-Crop-Age-S` and, from the `mint.json` written beside the images, `X-Crop-Minted-At` and `X-Crop-Bearing-Deg`. Written by `perception/mint_crops.py` on every mint under `PERCEPTION_MINT_CROPS_DIR` (default `~/bench-archive/perception/mints/<pid>/`) and **dropped when an enrolment resolves the pid to a person or the ledger's 14-day sweep drops its row** -- not when a merge retires it, because a merge runs on a cosine that can be wrong about a picture on a wall. The archive is a **ring**: 256 mints or 64 MB, whichever binds first, oldest evicted. **404** when nothing was written, the crops were dropped, or the ring evicted them; **403** when the pid is carried by a labelled `entities` row, because then the file should already have been deleted and the console must not hand out a photograph of somebody it can name; **422** for a pid that is not a pid. Not staleness-checked, unlike the thumbnail: this is a picture of a moment that has passed, and its whole value is being there the next morning |
| `GET /api/yardstick` | *(brief 780)* **the vision yardstick.** Its material is 781's scene collector (`PERCEPTION_SCENES_KEPT_DIR`): a clip is one item, a scene event's frames or one gist frame, with the reading returned on its sidecar line (the first candidate). Before his freeze: `{"frozen": false, "items", "missing_files", "present_s", "span", "strata"}`, the strata table carrying every value of every stratum, an empty one at 0. After it: `{"frozen": true, "sample", "progress", "labels", "answers"}` |
| `POST /api/yardstick/freeze` | *(brief 780)* **his button.** Chooses about 120 items by strata, hard-links their files into `BRAIN_YARDSTICK_DIR` (default `~/bench-archive/perception/yardstick/<day>/`, mode 700; 781's ring spares a linked file) and writes the one `state` row `yardstick.sample` by `set_if`: once, never rebuilt. A second press answers the sample that stands with `made: false`. **409** when nothing is held; **400** for any field in the body |
| `GET /api/yardstick/frame?clip=&n=` | *(brief 780)* frame `n` of a frozen clip, `image/jpeg`, read from the yardstick's own links on this box and sent nowhere else. **400** for a clip not in the frozen sample or a frame number it does not have |
| `POST /api/yardstick/label` | *(brief 780)* his answer for one clip: `{"clip", "people": "0"/"1"/"2+", "who": [gallery names or "someone else"], "doing": the gist's list or "other", "interruptible": "free"/"partly"/"occupied", "note"?}` or `{"clip", "skip": true}`. One `ledger` row, `source: console`, event `yardstick.label`, never deleted; a relabel is a new row. `"description": "right"/"partly"/"wrong"` is asked of a scene-event item only (required there, refused on a gist frame). Every bad field is a **400** whose `detail.field` names it |
| `GET /api/yardstick/gestures` | *(brief 802 Part A)* **the guided gesture session.** The current session (`current`: the control row `state.yardstick.gestures`, `open`, `seconds_left`), the `script` (the 16 gestures and 6 lookalikes labelled `none`, each once NEAR and once FAR), its `marks` (each with `superseded_by`), and the newest 20 `sessions` with what perception wrote under `PERCEPTION_GESTURES_DIR` (default `~/bench-archive/perception/gestures/<UTC day>/<session>/`, mode 700): `frames`, `seconds`, `bytes`, `dropped`; `returned` and `total`. A session past its bound is ended by the bound here (`ended_by: bound`): the bound exists so a forgotten session cannot fill the disk. |
| `POST /api/yardstick/gestures/start` | *(brief 802 Part A)* his button: `{"bound_s"?: 30..900 (default 300), "passes"?: ["near","far"]}`; writes the control row by `set_if` and a `yardstick.gesture_session` row (`action: start`). Perception keeps every frame it receives until the stop or the bound. **400** for a bad body, **409** while a session is open. Answers as the GET. |
| `POST /api/yardstick/gestures/mark` | *(brief 802 Part A)* one prompt: `{"session", "prompt", "distance", "t_start", "t_end", "redo_of"?}` (times epoch seconds on gx10-1's clock); one `yardstick.gesture` ledger row with the label as `gesture`. A redo names the row it redoes and supersedes it; nothing is deleted. **400** naming the field for a bad one. |
| `POST /api/yardstick/gestures/stop` | *(brief 802 Part A)* `{"session"}`: ends it (`ended_by: stop`, a `yardstick.gesture_session` row `action: end`); a session already ended answers as it stands. **400** for a bad body or a session that is not the current one. |
| `GET /api/yardstick/pairs?tally=` | *(brief 833)* **787's blind description pairs.** Read from `<BRAIN_YARDSTICK_DIR>/blind_pairs/` (`pairs.jsonl` and `pairs_key.json`, copied there mode 700 by `bench/787/copy_pairs.sh`). Only the pairs whose two texts differ are served, each `{pair, clip, frames, left, right, answer, note}` with its sides placed per pair by an HMAC of the pair id keyed by the key file (stable, and not derivable without the key); `frames` is the clip's frame count in the frozen sample, its frames served by `GET /api/yardstick/frame`. **No arm name and nothing of the key is in any response**, except `tally` (per challenger arm against the current path: `pairs`, `answered`, `better`, `current_better`, `same`, `both_wrong`), which is null until every pair is answered or `?tally=1` asks for it. `available: false` with `why` while the files are absent; `returned`, `total`, `held`, `progress`. **400** for `tally` other than 0 or 1 or any other parameter |
| `POST /api/yardstick/pairs/answer` | *(brief 833)* `{"pair", "answer": "left"/"right"/"same"/"both_wrong", "note"?}`: one `ledger` row, `source: console`, event `yardstick.pair`, with the pair id, the clip, his answer, and the arms resolved from the key on the brain (`left_arm`, `right_arm`, `better_arm`, null for same and both wrong, and `current`); never deleted, a re-answer is a new row. Answers `{row, pair, answer, note, progress}`, no arm. **400** naming the field for a bad body, a pair id that is malformed, unknown or one whose two texts are the same; **409** while the files are absent |
| `GET /api/perception/room?hours=` | *(task 33 Part C.1, built)* **the room now**, read-only over the store: `room_now` (the live snapshot's counts, names and stamps), `people[]` (each with `display` -- the label, `"probably <name>"` for a live provisional, or `"not yet introduced"` -- plus `attentive`, `last_seen`, `last_seen_age_s`, `bearing_rad`/`bearing_deg`, `in_view`, `on_roster`, `enrolled_by` and `prototypes`), `objects[]` with bearings, `camera` (health with the dark/frozen/transport counts, the fault episodes and the last self-heal), `events[]` and `provisional`. `hours` (default 24, 1..336) is the window the camera counts are taken over. *(task 114 Part D, for the radar)* every person and object also carries `body_yaw_deg`, `yaw_frame`, `head_yaw_deg` and `pose_age_s`, the bearing THROUGH the head pose as ONE source recorded it (the live tick when the entity is in it, else its row; all four from the same one), read off that source and never recomputed; with no body-frame reading `yaw_frame` is `head_camera` and the other three are null. `body_yaw_deg` is LEFT-positive (`perception/room.py`: head yaw minus the camera bearing) where `bearing_deg` is right-positive. And `head` is where the camera points now, from `state.body_pose`: `yaw_deg`, `pitch_deg`, `moving`, `age_s` (by the BRAIN's `received_at`, never the body's `ts`), `hfov_deg` 98 (IMX708 wide, `perception/pixel_scale.py`), `fresh_s` 5, and `absent` naming why no cone should be drawn (no row, no yaw, no receipt time, or older than `fresh_s`) |
| `GET /api/perception/person?key=&hours=` | *(task 33 Part C.1, built)* **one person's page**: `bank` (12 slots, how many are banked, each slot's `prototype_index`, `bucket`, `quality`, `first_seen`, `last_seen` -- **never the `embedding`**, which is a 2048-byte float32 vector and not a picture), `enrolled_by`, `first_seen`, `last_seen`, `wakes` (`raised`, `delivered`, `enrolment`, with `delivered_count` and `spoke_count`) and `also_keyed` (any other entity row carrying the same pid or label, each saying what it matched on and whether it is this person's own `retired` key). **Since task 34 Part C the page follows the merge**: a `?key=` naming a row that migration 0012 retired forwards to the surviving `id:<name>` page and reports `requested_key` and `merged_from`, so one person is one page whichever key you arrive holding, and the bank is found through the pid (`face_prototypes.person_key` stays `anon:<pid>` for ever). A key the store has never seen is **200 with `exists: false`**, not 404. With no `key` the route returns the index (`view: "people"`) the page is reached from |
| `GET /api/perception/faults?hours=` | *(task 33 Part C.1, built)* **the perception fault line** over the last day: one bucket per hour of `dark`, `frozen` and `transport` reports, the `episodes` behind them (a fault is re-reported every 10 s while it stands, so the episode count is the number a human means), the `recoveries` and the `self_heals`. `hours` defaults to 24 and is bounded 1..336; out of range is 422, not a silent clamp. **`transport` is the page's word for the state the store calls `error`** (`ingest_head.CAMERA_ERROR`); every response carries `fault_states`, the map between them |
| `GET /api/perception/gallery` | none | *(task 116, built)* `named[]` (the person index's named rows: key, name, `enrolled_by`, prototypes, stamps; **never a picture**) and `unnamed[]` (anonymous, unretired people, newest 60, each with `crop` true when a mint crop is on disk), `unnamed_total`, `rule`. The picture rule is task 35 Part D's: a crop exists only for a pid nobody can name |
| `POST /api/perception/enroll` | `{ "pid": ..., "name": ..., "insist": false }` | *(task 116, built)* names an anonymous person through the enrolment tool's own `write_enrolment` with `enrolled_by="console"`: the tool's name rules (422), a robot name is **409** unless `insist`, the pid must be an unnamed, unmerged `anon:<pid>` row (404 / 409). Returns `entity_key`, `merged_from`; the ledger row carries pid and key. Perception reads the name on its next gallery pass and drops the pid's crop |
| `GET /api/perception/faces.json` | *(task 31 Part B.5, added)* the faces document the robot's `WideFaceClient` polls at 4 Hz: `ts` (epoch seconds), `camera` (`new`\|`unchanged`\|`error`), `frame{w,h}` of the decoded frame, and `faces[{track_id, status, label, pid, attentive, bbox[x,y,w,h] px, landmarks 5x[x,y] px}]`. Those fields exactly, because the deployed client parses them; written by perception every tick and served verbatim. A document older than 1.5 s (the Pi's own staleness window) answers 503 rather than being served, so the client's snapshot ages and its callers fall back to on-robot detection. **Under the token rule like every other route**: this retires the `faces.json` grace path the old debug server carried "until its next deploy". *(task 114 Part D)* The console's camera strip reads it too, marked `?from=console`, and **a marked read is not counted in `health.pulls`**, whose `faces.json` counter is the robot's own fetches and whose zero means the robot is not pointed at this brain; the Pi never sends the parameter |
| `GET /api/perception/object_bearing?ref=` | *(task 34 Part A, added)* **the reverse channel's `[LOOK:<object>]` half.** `?ref=` is a class token (`shelf`, `water bottle` -> `water_bottle` -> `bottle`) or an entity key (`obj:shelf:156`); the answer is RRRobot's `resolve_object_bearing` shape plus the two fields its debug server added on the way out: `found`, `ambiguous`, `ref`, `class`, `azimuth_rad`, `elevation_rad`, `bearing_conf`, `n_matches`, `description`, `object_id`, `instance_id`, `last_bearing_age_s`, `yaw_deg`, `azimuth_deg`. **No `/attention` prefix**: the robot builds this address as `base + "/object_bearing"` (`rrrobot/tools/core_tools.py:273`) where it builds the next row's as `base + "/attention/refresh_target"`, and `docs/rules/perception.md` section 12 transcribes both with the prefix. Several instances of one class resolve to the most salient by `(bearing_conf, last_seen)` rather than to a refusal; `ambiguous` is informational and the robot still turns. No match is **200 with `found: false`**, not 404; a missing `?ref=` is **400 with `missing ?ref=<object>`**, the old service's words. **Task 35 Part H: `?ref=` also resolves a PERSON**, which is what the model mostly asks for -- 491 `[LOOK:<x>]` tags over the store's life, nearly all `[LOOK:ryan]`, every one of them answered "no located object of that class" before this part. A ref that matches no located object is matched against `state.room_now.roster[]` on the **identity or the pid** (`[LOOK:<pid>]` is what the unknown-dwell wake asks the model to write, rules 7), folded for case and punctuation the same way a class is but **without the object alias table**. The answer is the same shape, so the robot's parser and its 60 deg envelope are unchanged: `class` is the identity (the pid when there is no name), `object_id`/`instance_id` are the roster row's key and pid, `last_bearing_age_s` is the roster's `last_seen_age_s`, `bearing_conf` is the roster's **persistence** (the object path's meaning, not the face-match score), `admitted` is true because a roster row is the live tick's admission, and `azimuth_rad`/`azimuth_deg`/`yaw_deg` come off the roster's `bearing_rad` by the same derivation. **An object wins a collision**: the roster is consulted only when no object of that class is located, which makes Part H strictly additive -- no ref that resolves today changes its answer. A person with no `bearing_rad` this tick is `found: false`, which is deliberate: that is the answer that lets the Pi fall through to its own person-look path. **The person branch ships OFF**, behind `PERCEPTION_OBJECT_BEARING_PERSONS` (default false; the BRAIN reads it, so it goes in `~/.config/hexapod/brain.env`, never `perception.env`). **Off, the document is byte-identical to task 34's**: a person ref is `found: false` and `kind` is absent from every answer. **On**, the roster answers and every answer carries `kind` (`object`\|`person`) saying which branch resolved it. It is off because a `found: true` COSTS the robot the tracker it has today: `core_tools._handle_look` tries this route first and, on `found: false`, falls through to the wide-attention selector (`request_label`/`request_track_id`), which arms a closed-loop lock off `faces.json` -- and that client is live (142262 `faces.json` pulls, 141343 found, 06:00:36.941Z..21:16Z on 2026-09-13, `GET /api/health.pulls`). A person answer stops the fall-through and the whole turn becomes one open-loop `look_yaw_with_hold(yaw_deg, 0.5, 2.5)`: 3 s, no lock, no re-acquire, proved with the Pi's own module in `bench/35/gx10-1/part-h-pi-parser.json`. **What has to be true before anyone flips it**: the Pi arms the selector on a `kind: "person"` answer rather than turning open-loop (Pi-side item 14, Phase 5's motion slice). `found: false` keeps the old service's "no located object of that class" wording. **Task 36 Part C.2: `n_matches` counts INSTANCES the room model still holds, and every object answer carries `located`.** Three things narrow it. A row retired into another by C.3's consolidation (`merged_into`) is not a second instance, here or on the prompt roster. A row whose persistence has decayed below `OBJECT_FORGET_TH` `0.10` -- the stored `confidence` less the row's own age over `OBJECT_TTL_S` `60 s`, which is `perception/persistence.py`'s own decay re-applied by the reader to a row whose writer has stopped updating it -- is not an instance while any live one exists: `n_matches`, `ambiguous` and the ranking are over the located ones alone. And `perception/objects.py` no longer mints a key per re-acquisition (C.1), so a row is an instance rather than a sighting -- which is what made `ref=shelf` answer `ambiguous: true` with `n_matches` 23 in a room with one shelf (results 35). **When NO instance of the class is still located the durable rows answer exactly as they did in task 34** -- "what a `[LOOK:desk]` an hour later has to work from" -- with **`located: false`** saying, in the document, that the bearing is the last one recorded and not a fresh one; `bearing_conf` is still the stored number in that case, so the Pi's 0.25 floor sees what task 34 published rather than a decayed zero. `located` is served on **every** object answer in both states of the persons flag, which is the one field task 36 adds to task 34's set. **Task 111 D.1 adds four more, to every answer of both kinds in both states of the flag** (the same rule: no field comes and goes): `body_yaw_deg`, `yaw_frame`, `head_yaw_deg`, `pose_age_s`. `yaw_deg` above is CAMERA-relative and stays so for ever, because the Pi's 60-degree envelope is read against it and that parser is not this repo's to move. The four are the bearing THROUGH the head pose, **as the row recorded it at the tick the bearing was taken**, and never recomputed here: the brain has today's head yaw at best, and a `located: false` answer is an answer from memory whose bearing may have been taken during another pan, so adding today's yaw to it would swap one silent frame error for another. `yaw_frame` is what a consumer READS to know which angle it has -- `body` when the row carries a pose, `head_camera` when it does not -- and **a consumer that reads `body_yaw_deg` without checking `yaw_frame` is task 111 D.6's defect written a second time**. All four are null on a row written before migration 0017, which is every object row in the store today, and on any row written while the body is not reporting a pose. On a PERSON answer they come off `state.room_now.roster[]`, which has carried them since task 38 E.2, so `look.py` reads one shape for both kinds. Read-only over `entities` (kind `object`) and `state.room_now` |
| `GET /api/perception/attention/refresh_target?long=` | *(task 34 Part A, added)* **the reverse channel's idle-glance half.** The most overdue off-camera entity to re-verify, else the coldest explore sector: `found`, `mode` (`reverify`\|`explore`), `staleness`, `presence_confident`, `kind`, `ref`, `azimuth_rad`, `elevation_rad`, `last_seen_age_s`, `horizon_s`, `yaw_deg`, `azimuth_deg`, plus `object_id`/`instance_id`/`description` on an object, `identity`/`key`/`pid`/`attentive` on a person, and `last_swept_age_s` on a sector. Staleness is `last_seen_age / horizon` with the horizon **30 s for a person and 120 s for an object** (`room_model.py:90-91`), so a person goes overdue four times sooner; an entity inside the 4 s in-view grace is skipped, being on camera already. `long=1` drops the **60 deg** fast-return envelope and widens the `yaw_deg` clamp to the explore fan's **120 deg**; the robot omits the parameter entirely when it is not long, so absent means short. `1`/`true`/`yes` are all accepted, as the old service accepted them. Twelve explore buckets across +-120 deg. Always `found: true` -- there is always a sector to fall back on |

## The Prompt view (task 98)

Ryan, 2026-09-24: *"put the scene jist in the console UI somewhere where I can
review it, actually why not all the context that's fed to the robot each prompt
in its own tab"*. Nothing in this system has ever shown him what his robot is
told; the scene gist in particular has been folded onto `state.room_now.gist`
every 60 s since task 31 Part D — `context/blocks.py:_gist_line` records it as
"a builder with no caller, at 1,407 successful calls a day" — and has been
drawn nowhere.

**The source is one in-memory ring and there is no new persistence.**
`ContextAssembler.build` (`brain/context/assembly.py`) keeps the last
**20 assembled contexts per session**, for the last **8 sessions**
(least-recently-built evicted first). It is written on the turn path, read only
by these three routes, and it dies with the process. Nothing about a prompt is
written to the store, the ledger, a file, a metric or a log line — including on
an error path, where the capture logs the exception's *type* and never the
exception. `PromptBlock` carries no text at all (a block is a span: name, kind,
tokens, offsets) and `CapturedPrompt`'s two message bodies are `repr=False`, so
no `repr()` of a ring entry can put a prompt in a transcript.

That is the whole of the privacy boundary, and it is the reason the text may go
to this console at all: the rule is that Ryan's words live in the brain's own
store and **nothing else records them**. A response read once, on his console,
behind his token, is not a record.

What one entry carries:

* **both messages verbatim**, in the order the gateway sends them;
* **the system message split into the parts that built it** — one block per
  bootstrap file, the daily prelude, the aligner's filler, the session's
  history region, the `system_context` marker and the directive — each with its
  name, its tokens under the assembler's own counter, and `cached`:
  `true` when the block is **below the seal and byte-identical to the previous
  assembly of this session**, `false` when it is above the seal (every tail slot,
  and the directive) or its bytes moved, and **`null` when the ring has no
  earlier assembly to compare against**. `cached` is a statement about what the
  engine's prefix cache *can* hit, since a prefix cache is positional (task 46
  Part P); what it *did* hit is `cached_tokens` on the `runs` row;
* **the seal**: where the cached prefix ends (`tokens`), the engine's block
  size, whether it lands on a boundary, the bootstrap boundary below it, the
  aligner's padding and filler words, the history region's blocks, and
  `residual_tokens`. **That last one is two instruments, not an error**: the
  seal's own `tokens` is the aligner's, which on the robot is the engine's
  `/tokenize` (it is what put the prefix on a block boundary), while each
  block's `tokens` is the assembler's word-budget counter
  (`context/blocks.approx_tokens`, what the tail is budgeted with). The
  residual is the gap between the two counters over the same text, published
  rather than hidden inside a block that would then be wrong;
* **the tail**, slot by slot in assembly order (`now`, `room`, `self`,
  `recall`, `user`), each with the count `fit_tail` summed, so the slots and the
  directive add to `tail_tokens` exactly;
* **the scene**: the `Scene (vlm, ...)` line **lifted out of the rendered room
  block** — what the model read, clamp and trim included — beside **the whole
  gist**, its age at that turn, its tier and etag. 99 % of live gists are longer
  than the 140 characters the line carries (`context/blocks.GIST_MAX_CHARS`),
  and the remainder has never been visible anywhere. When there is no line,
  `withheld` says which of `_gist_line`'s four refusals took it.

Three things the view does not show, said here rather than implied by absence:

1. **the tool messages of a tool-using turn.** `RunEngine._messages_for`
   appends `run.tool_messages` *after* `ContextAssembler.build` returns, so a
   context captured at the assembler holds the system and user messages and not
   the assistant/tool pairs that ride on the end. The `turn_request` ledger row
   already records every message's role, length and hash — never its text — if
   the shape is wanted.
2. **the tool definitions of that turn.** This engine's chat template renders
   them at the head of the system message (`row_keys.system_sha`), so they are
   in every prompt and in none of the assembled text. `tools` on the payload is
   the registry **as it stands at the request**, labelled `as_of: "now"`.
3. **a prefix warm.** A warm ends at the sealed boundary and carries no turn
   (task 46's tail item); warms are counted (`ring.warms_skipped`) and never
   held, or twenty of them would evict every turn worth looking at.

A paced turn is assembled once per burst and once per tool iteration.
Assemblies of the same turn (same words, same history) **replace** each other in
the ring, keeping the first id and counting the repeats in `assemblies`, so the
picker lists turns rather than bursts.

## Event stream

`GET /api/events` is one SSE stream. Every event is `event: <name>` with a
JSON `data`. Names and payloads:

| event | payload | source |
|---|---|---|
| `run_state` | the body-protocol `run_state` frame | turn engine |
| `assistant_delta` | the body-protocol delta | turn engine |
| `turn` | a new `turns` row | store |
| `job` | a `jobs` row change | scheduler |
| `knob` | `{ name, value, writer }` | store |
| `health` | the health object when any component changes state | health monitor |
| `perception` | *(brief 649 slice 7: it has a producer, and this is its payload)* `{ id, kind: "enter" | "leave" | "reappear" | "scene" | "describe", who, named }` | perception's rows, as the brain takes them in |
| `integration` | `{ name, reachable, detail }` | integrations |
| `mood` | *(brief 649 slice 7: it has a producer)* `{ id, kind: "moved" | "exchange", emotion, valence, arousal, landed, strength, feeling }`; a body-protocol `mood` frame that passed the engine's broadcast would arrive under this name too, and none does | the mood row's write; the exchange appraisal's row |

The stream sends a `heartbeat` event every 15 s. Clients reconnect with
`Last-Event-ID`; the brain replays from an in-memory ring of the last 1,000
events, not from the store.

**`GET /api/events?session=` SCOPES THE STREAM, SERVER-SIDE** *(task 191 step
0)*. The vocabulary is `GET /api/turns`'s, in the plural: absent is the
conversational session (`BRAIN_SESSION_ID`), `conversation` says that
explicitly, `inner_life` is the mind's own proposer session
(`BRAIN_MIND_PROPOSER_SESSION`), `all` is every session and has to be asked
for, and `?session=a&session=b` or `?session=a,b` names several. An event that
belongs to NO session -- `job`, `knob`, `health`, `integration`, and
`hello`/`heartbeat`, which are the stream itself -- reaches every subscriber
whatever its scope, because it is about the brain and not about a
conversation. The scope applies to the `Last-Event-ID` REPLAY as well as to
the live half. `hello.sessions` is the scope the server resolved, so a client
can read what it was given rather than assume.

Until 191 this stream was unfiltered: `store_tap` published the newest `turns`
row whole -- its `session_id` and its `text` -- to every authorised client,
and the console dropped what it did not want in JavaScript after it had
crossed the wire. 188 scoped the console's READS and the browser's handlers;
the server is the filter now and the browser's is a belt.

Task 13 Part A, additions to this table, all recorded in
`docs/results/13-console-and-golden-tests.md`:

| event | payload | why |
|---|---|---|
| `hello` | `{ ring, first_id, last_id, last_event_id, replayed_from, gap, heartbeat_s, sessions, dots }` | the first event of every stream. `gap: true` says the client's `Last-Event-ID` had already fallen off the back of the ring, so the replay is partial. Replay past the ring is **not** an error: there is nowhere else to get those events (replay is "not from the store"), so the client is given what the ring still holds and told what it missed |
| `frame` | any body-protocol frame the three named events do not cover, plus `session` | `user_message`, `user_message_ack`, `tool_call`, `rest`, `mute`, `beeps`, `speaker_relabel`, `session_reset`, `wake`. The transcript and tool views need them and the table above has no name for them. A client that only knows this file's names ignores `frame` and sees exactly this file's stream |

`hello` and `heartbeat` carry no `id:` field, so neither advances a client's
`Last-Event-ID` and a heartbeat cannot push a real event out of the replay
window. Event ids are monotonic from 1 for the life of the brain process; they
do not survive a restart, and a client whose `Last-Event-ID` is ahead of
`last_id` is treated as a fresh stream.

The SSE connection accepts the token as `?token=` as well as
`Authorization: Bearer`, because `EventSource` cannot set a request header.
`brain.app.install_token_masking` already scrubs `token=<value>` and
`Bearer <value>` from every log line, so the query carrier leaks nothing.

## The map's dots as events (brief 649 slice 7)

The plan's gap 7.11. A dot travelling a wire of the console's map is a claim
that a message passed between two stages. The stream had no `perception` and
no `mood` producer, so three stages moved from the difference between two
five-second polls, and an emotion played or a recall drew its dot from a
card's read up to two minutes late. Seven events now carry them, two the
table above always declared and five new:

| event | published when | payload |
|---|---|---|
| `perception` | a `perception` ledger row is appended: `person.enter`, `person.leave`, `person.reappear`, a `sev_event` that survived its filters (`emitted`), a `gist_call` that came back `ok` | `id`, `kind` (`enter`, `leave`, `reappear`, `scene`, `describe`), `who` (the name perception gave, or the roster key; null when it is more than a word), `named` |
| `mood` | the `mind.mood` state row is written and has moved; or a `mood.exchange` row lands with `pushed` true | `id`, `kind` (`moved` or `exchange`), `emotion`, `valence`, `arousal` (a `moved`); `landed`, `strength`, `feeling` (an `exchange`) |
| `gate` | a gate decision's row is appended (`gateway`, `kind: "gate"`, no `event`) | `session`, `id`, `admit`, `gate`, `why` (the verdict the "Was that for me?" page reads off the same row, split at its colon) |
| `pass` | a `mind.inner_life` row of a pass that RAN is appended (`route`; a row with no `run_id` is a pass refused or declined, and is not one) | `id`, `trigger` |
| `act` | a `social.act` row is appended; or a `social.initiate` row of an occasion it held, was refused at, or declined | `id`, `did`, `kind` (the act's kind; or `held`, `refused`, `declined`), `rung`, `delivered`, `why` (the leading reason of the occasion's own counts) |
| `recall` | a `recall` row is appended (`gateway`) | `session`, `id`, `run_id`, `hits`, `reason`, `ms` |
| `expression` | a `body.emotion` row with a frame sent, or a `body.sfx` row that is not a stop, is appended (`gateway`) | `session`, `id`, `run_id`, `kind` (`emotion` or `tone`), `tag` (the first emotion tag, or the tone's bank), `n` |

`id` is the ledger row's, so one row is one event. `hello` gains `dots`: the
names of the dot events this brain's taps publish (all seven on a brain with
the console mounted, `[]` on a bus with no tap), so a page stops inferring a
dot from its polls the moment it connects; a brain from before this slice
sends no `dots` key and the page goes on as it did.

**How they are published: `noticed`'s pattern, unchanged.** One `Store`
append hook (`console.dots`, `events.dots_tap`) and one more branch of the
existing `state` view hook (`events.store_tap`). The store calls a hook after
the statement has committed, outside its lock, and logs and swallows what it
raises; each tap catches its own; `publish` is a `deque` append that never
waits. So a publish never raises into the writer and no writer was edited.
The hook runs on the writer's own thread, once the row is in: the gate's
decision and the recall's row are appended inside a voice turn, so those two
appends return some microseconds later than they did, and nothing else of a
turn is touched. A
ledger row of a source no dot is drawn from costs one dict lookup; a row of
`gateway`, `perception`, `route`, `social` or `mood` costs `last_append`, the
thread's own write decoded once, and no `SELECT`. The mood row's write reads
`last_set`, what its upsert returned.

**Perception is another process.** Its rows are published where the brain
takes them in: it writes through the store socket, which is `Store.append` in
the brain, on the socket's own thread. Nothing was added to perception.

**No event carries a word: labels, counts and ids only.** Every payload is
exactly the keys above (`dot_events.DOT_KEYS`), and every value is a closed
word of the code's (no whitespace, 48 characters at most; 64 for a run id), a
number, a flag or null. A scene event's text, an act's want, a cause, a
speaker tag and a drop's reason sentence are on the rows and are never read.
Nothing of a pass streams: `pass` says that a pass ended and what triggered
it, not its closing thought, its effects or how it ended.

**Scope.** `gate`, `recall` and `expression` are about one conversation's
turn and carry the row's session as `session`, so the stream's server-side
scope applies to them as to a frame; one whose row names no session is not
published at all. `perception`, `mood`, `pass` and `act` are about the brain
and reach every stream.

**The mood row is rewritten on every tick**, so a `moved` is sent when the
emotion word changes, or valence or arousal has moved 0.05 from the reading
the LAST `moved` carried (the page's own rule for the same dot from the
poll). The first write a brain sees after it starts is the baseline and is
not sent. A drift therefore adds up to one event, and a rewrite of the same
values is none.

**What is not an event.** A sight that moves the mood (an object, music, an
arrival) writes no row of its own, so Perceive to Feel is drawn for an
exchange only. A line refused before the gates (an empty final) is a
`turn_dropped` row and no gate decision. The body's own readings (7.12) are
not on the brain at all.

## The chat log's quiet lines (brief 691)

His words: "I'd like to see the liveliness score or followup log in the console
chat log". Three events, each one quiet line drawn under the turn or reply it is
about, built by `brain/console/asides.py` from rows the writers already write:

| event | drawn from | the line |
|---|---|---|
| `liveliness` | a `social` `social.engagement` row (632): his turn's move, a spend, a refinement, an absent miss, the mute or rest | the level after it, an eight-cell bar, which way it moved and why in the level's words. A row at baseline that stays there draws nothing |
| `afterthought` | a `gateway` `afterthought` row (646/660); redrawn by its `afterthought.dropped` row and by its follow-up's `social.act` row (origin `afterthought`, cause the reply's run) | its kind, the words it bears on, and what became of it: said, and how long after the reply's speech end; recorded only; dropped and why. `none` is `faint: true`, a mark on the reply's own line |
| `remark` | a `social.act` row at rung 4 or 5, not an afterthought's | a topic turn at a lull (`pause_after_speech`) or an unprompted remark, the item it rested on, and 690's outcome in words when it was decided and not heard |

Every payload is one entry: `event`, `id` (the ledger row that orders it),
`key` (a redraw replaces the line with the same key), `session_id`, `turn_id`
(the `turns` row it is drawn under), `line`, `faint`, `fields` (what the line
was made from) and `rows` (the stored rows): the line, its fields, the row.
**Placed by `turn_id` and `id`, never by arrival**; the page holds one whose
turn is not drawn yet. **Scoped by the session of that turn**, so the stream's
own scope applies; one with no session is not published.
`/api/mind/inner_life` answers the same entries as `asides`, for the
conversation's shown period, so a page opened later draws the same lines.

**How they are published: `noticed`'s pattern.** One `Store` append hook
(`console.asides`, `events.asides_tap`), no writer edited. On the writer's
thread a `social` or `gateway` row costs `last_append` and an event compare;
the line is built on one daemon worker (`console-asides`), because placing it
reads its turn. A setting beside the chat log, on by default, hides them
(`localStorage` `hexapod.console.asides`, per viewer).

## Integration status (task 12 Part D)

`GET /api/health`'s `integrations` field, and the source of the `integration`
SSE event. The store holds the same truth as `state.integration.<name>`
(`docs/contracts/store.md`); this is its shape on the wire.

```json
{
  "credentials": {
    "path": "/home/ryan/.config/hexapod/integrations.env",
    "exists": false,
    "mode": null,
    "keys": {"HA_URL": false, "HA_TOKEN": false,
             "ROON_CORE": false, "BRIEFING_SOURCES": false}
  },
  "integrations": [
    {
      "name": "home_assistant",
      "reachable": false,
      "detail": "HA_URL, HA_TOKEN missing from /home/ryan/.config/hexapod/integrations.env",
      "since": "2026-09-06T15:38:39.879Z",
      "last_error": "credentials absent",
      "family": null,
      "registered": false,
      "probes": 1,
      "failures": 1,
      "next_probe_s": 10.0
    }
  ]
}
```

- `credentials` says which keys the env file supplied, by name, as booleans.
  **No value is ever rendered**, here or in any log line; a `keys` entry is
  `true` or `false` and nothing else.
- `last_error` and `detail` are sanitised before they are stored, so no
  response of this API can carry a token, a URL query or URL userinfo.
- `registered` is `reachable` and the family being non-null: it is the answer
  to "can the model call this right now", which is the question the console
  asks. `GET /api/health`'s `tools.families` is the same fact from the
  registry's side.
- `reachable: false` with `last_error: null` is an **absence**, not a failure:
  nothing is configured to be unreachable (the briefing with no sources).
- `reachable: null` is "not probed yet": the window between the brain starting
  and the first probe landing, a couple of seconds later. There is no
  `state.integration.<name>` row in that window either — an unprobed
  integration makes no claim and prints no Self line.
- The `integration` SSE event carries the first five fields (`name`,
  `reachable`, `detail`, `since`, `last_error`) and is emitted on a
  **transition**, not on every probe.
- `GET /api/jobs` shows one `integration_<name>` job per integration, plus
  `briefing_fetch`. The probe jobs are `quiet`: their `jobs` row is current,
  and they write no scheduler `ledger` history.
- *(task 21 Part D.3)* `GET /api/jobs` hides the nightly window's per-date
  completion stamps unless `?stamps=1` is passed, and the 1,000-row cap counts
  **after** that filter: 22 faculties a night write 154 stamp rows a week
  (`mind.nightly.stamp_name`), which would otherwise fill the listing within
  about six weeks. The response carries `stamps` (what was asked for) and
  `stamps_hidden` (how many the read skipped).

## Bounds the audit found undocumented (task 112 B.4)

Four routes carried a bound in code and none in this file. Stated here, read
off the source rather than recalled:

| route | bound | where |
|---|---|---|
| `POST /api/voice/clone` | **32 MiB** request body; a larger `Content-Length` is refused before the body is read | `console/voice.py:MAX_UPLOAD_BYTES` |
| `PUT /api/voice/settings` | no size bound; bounded instead by an **allow-list of keys** — an unknown key is refused and named | `console/voice.py:SETTINGS_KNOBS` |
| `GET /api/perception/attention/refresh_target` | **200 people, 200 objects** scanned; candidates outside **±60.0°** of yaw are not offered | `console/perception_views.py:PEOPLE_CAP`, `OBJECT_CAP`, `REFRESH_YAW_MAX_DEG` |
| `GET /api/events` | **1,000-event** replay ring, **15 s** heartbeat; a client past the ring is told so rather than silently starting mid-stream | `console/events.py:RING_MAX`, `HEARTBEAT_S` |

**`PUT /api/voice/settings` is the one that is bounded differently, not
unbounded**, and the distinction is worth the row: an allow-list of keys
bounds what a body can *mean*, which is the useful bound for a settings write,
where a byte cap would not stop one wrong key.

## Rules

1. The API never blocks the turn path: every handler reads the store or an
   in-memory snapshot; the only calls into the turn engine are `robot`
   actions, `session/reset` and *(task 114 Part D)* `POST /api/message`'s one
   `submit`, and those enqueue: `submit` decides admission and queues the run,
   it does not wait for the reply.
2. Knob writes are the only way to tune at runtime; env changes need a
   restart and the health object says so.
3. No engine endpoint is exposed through the console; vLLM and the TTS
   container stay on loopback.
4. Every write is a `ledger` row with `source: console` and the client's
   remote address. Migration `0006_ledger_console.sql` (task 13 Part A) is what
   lets that row exist: the CHECK migration 0005 left listed ten sources and
   not this one.
5. *(task 13 Part A)* **A brain with no `CONSOLE_TOKEN` mounts no console at
   all.** `/robot`'s "an empty token means every connection is accepted" is not
   carried here: this API reads the whole store and writes the knobs, and the
   brain binds the LAN addresses. The absent-token case is "no API", not "an
   open API"; `GET /health`'s `console` object says `mounted: false`.
6. *(task 13 Part A)* `/console/` is the static bundle and is served
   **unauthenticated**: it is HTML and JavaScript and carries no data. Every
   `/api/*` request it then makes carries the token.
7. *(task 98)* **The prompt routes persist nothing, and read nothing that was
   persisted.** They serve one in-memory ring; they write no `ledger` row, not
   even on the way out (rule 4 is about writes, and a `source: console` row for
   a prompt read would put that prompt's id and session in the one place this
   view must not write); and no prompt text is ever logged, at any level, on
   any path.

## Conformance tests (`tests/contract/test_console_api.py`)

- Every route in the tables above exists, requires the token, and returns
  the documented shape on a seeded store.
- A knob write outside bounds returns 422 with `min`, `max` or `choices`.
- The SSE stream delivers a `run_state` within 100 ms of the turn engine
  emitting one on a stub body connection, and replays after reconnect with
  `Last-Event-ID`.
- `robot/volume` with a level of 150 is rejected; with 40 it emits the body
  frame the body-protocol schema validates.
- The OpenAPI document generated from the app matches this file's route
  list; the test fails on any route present in one and not the other.
- *(task 30 Part B)* Every `GET /api/mind/speech` row carries `gate` and
  `reason`, null on a turn that ran and the deciding gate's own name and
  reason string on one that did not, with `turn_marks_id` joining it to the
  turn's marks row. The OpenAPI document cannot check this -- the console's
  handlers return a bare `dict[str, Any]` with no `response_model`, so the
  generated schema for every route is an untyped object and the route-list
  test above is the whole of what it can prove -- so the row's fields are
  asserted against a real response, beside the sentence in this file.
- *(task 33 Part C)* Each perception view renders **on an empty store** and on
  a fixture store carrying task 32's enrolment (a labelled person, twelve
  banked prototypes, `enrolled_by: conversation`) and task 31's objects, and
  every one requires the token. The same argument the mind views were given:
  a page that 500s on an empty store is worse than useless, because the first
  thing anyone does is open it on a box that has not run a tick yet.
- *(task 33 Part C)* **No response of `GET /api/perception/person` contains an
  embedding**, by key or by value: the payload is walked and asserted to hold
  no `bytes` and no key named `embedding`. `perception_views.PROTOTYPE_FIELDS`
  is the allow-list that makes it true, so a column added to
  `face_prototypes` by a later migration cannot arrive in a response by
  default.
- *(task 35 Part D)* `GET /api/perception/mint-crop` authorises **before it
  touches the filesystem**, refuses a pid that is not a path segment, answers
  404 for a pid with no crop, and answers 403 for a pid a labelled `entities`
  row carries -- the drop rule checked at the reading end as well as the
  writing one.
- *(task 33 Part C.3)* `GET /api/perception/frame` refuses an image whose SOF
  says it is larger than the faces feed's `frame{w,h}`, refuses one that is
  not a JPEG, and refuses one older than `FRAME_STALE_S` -- each asserted
  against a real file, because a bound only the writer checks is a bound
  nobody checks.
- *(brief 649 slice 3)* `tests/contract/test_console_ledger.py`: a seeded
  ledger with mixed events returns only the asked event of the asked source;
  the gate trace's defect is driven through the route (three gate rows under
  sixty rows of body telemetry, found by `kind` and by nothing else); the
  count per day, its cap and its floor; **the query plans are read**, so each
  query is held to the existing event index; every bad parameter is a 400;
  the row cap holds; the count sheds and the page does not; and a read with
  none of the three parameters is the route as it was.

## Differences recorded by task 13 Part A

Full detail, with the evidence for each, in
`docs/results/13-console-and-golden-tests.md` Part A. In brief:

1. **`POST /api/robot/volume` sends no frame. — CLOSED 2026-09-15 (task 39
   Part D.9).** The difference stood from task 13 until Ryan said, on
   2026-09-15, "the console doesn't change the volume of the robot". It was
   recorded here as: body protocol v1 declares no `volume` frame
   (`docs/contracts/body-protocol-v1.schema.json`, the out-frame enum), so a
   level of 150 is rejected 422 as this file requires and a level of 40 is
   stored as `knobs.robot.volume` and `state.volume` with nothing sent to the
   robot; and "the frame belongs in body protocol v2", which is where it now
   is. Body protocol v2 section 4.14 declares `volume`, the route emits it, and
   the body applies it as a software gain in its output callback — the only
   level control on this robot that is not decorative
   (`docs/rules/body-audio.md`). **v1 is unchanged and still has no such
   frame**, so a v1 connection gets no `volume` in its converge push and the
   way back is byte-identical.
2. **`POST /api/robot/deploy` answers 501.** The robot deploy is an SSH
   build-and-install against the Pi (`body/deploy/robot_deploy.py`), minutes
   long; the route exists and says what to run instead.
3. **`POST /api/robot/{action}` also accepts `restart`.** No new route -- the
   action is a path parameter -- and it is the other half of the voice-clone
   answer. `start`, `stop` and `restart` take `{"unit": ...}` naming one of the
   five units of `deploy/` and run `systemctl --user`; `stop` and `restart` of
   `brain.service` are refused 409, because that is the unit serving the
   request. **CORRECTED 2026-09-30 (task 118):** the units are THIS box's,
   `perception` and `brain`. Tier B, TTS and STT run on gx10-2 and Tier A is
   the `qwen38-flash` container, so none of them is a unit this box's
   `systemctl` can act on, and naming one is a 422.
3b. **`POST /api/robot/{action}` also accepts `beep`. — ADDED 2026-09-15
   (task 39 Part F.2).** Again no new route and no new auth path: `beep` is a
   member of `ROBOT_ACTIONS` and the route calls `api.authorize(request)`
   before it looks at the action, so it carries the same `CONSOLE_TOKEN` as
   every other robot action, on either carrier. It sends one body v2 `sfx`
   frame (4.12) and **stores nothing** -- a beep is an event, not a setting a
   reconnecting body converges to. `bank` defaults to `ack` and must be one of
   the nine the body renders (`brain.body.v2.SFX_BANKS`, asserted equal to
   `body.shell.sfx.SfxBanks.names()`); an unknown bank is 422 with the list
   rather than a frame the robot silently drops. `stop: true` is accepted only
   for the two loop banks. **It exists so the speaker path can be tested with
   no reply at all**: before it, the only way to ask whether the robot could
   make a sound was to speak to it and wait for an LLM reply to come back
   through TTS, with four subsystems between the question and the answer. The
   read that confirms it is `sfx.played` on the body's own `status` frame, with
   `sfx.dropped_beeps_off` and `sfx.dropped_unknown_bank` beside it for the two
   ways it can fail quietly. The brain does not check `beeps`: contract 4.7
   puts that gate on the body on purpose.

3c. **`POST /api/robot/{action}` also accepts `beeps` and `unbeep`. — ADDED
   2026-09-18 (task 44).** No new route and no new auth path, for the reason 3b
   gives. This is the SETTING, where `beep` above is the one-shot: it writes
   `state.beeps`, mirrors `knobs.robot.beeps`, and pushes the body `beeps`
   frame (body protocol 4.8) — the row FIRST and the frame second, which is
   `MuteSwitch.set`'s ordering rule and for its reason (a body reconnecting a
   millisecond later converges to the row, 2.1 step 5). `clients` is counted
   the way `mute` counts it, so "the robot heard it" means the same thing from
   either switch. It exists because the flag was live-changeable and
   unreachable at the same time: the body has gated its thinking-filler on
   `beeps` since it was written, `ConvergeState` re-pushes `state.beeps` on
   every connect, and nothing in `brain/src/brain` ever wrote that row, so the
   converge push read a value with no writer and `robot.beeps` — outside
   `APPLIERS` on purpose — recorded an intent that reached nothing.

4. **`PUT /api/stt/substitutions` stores and does not apply.** The table is
   written to `state.stt_substitutions`; this brain has no STT substitution
   service, and the wake-name aliases the gates use are the seeded constant
   `brain.turn.gates.SEEDED_WAKE_ALIASES` (`BRAIN_WAKE_ALIASES`).
   **RETIRED 2026-09-29 (task 116):** `brain.turn.fixups` has applied the eight
   built-in rules at voice ingest since task 45, and the console's table is
   now applied after them (see the route's row).
5. **`POST /api/voice/clone` writes `deploy/tts-qwen3-vc/` and requires
   `systemctl --user restart tts-qwen3-vc.service`.** The unit binds that one
   host directory as `/voices:ro` and `/config:rw` and starts the server with
   `--voices /config/voices.json`; `run_server.py` reads that file at import and
   precomputes the speaker embeddings on startup, and its only runtime writer
   (`POST /voice-seed`) rewrites the `seed` of an existing voice. There is no
   hot-reload for a new voice. The route writes and returns `restart_required`;
   it never restarts the unit itself. **2026-09-29 (task 116):** the speech
   engine now runs on gx10-2 (`deploy/gx10-2/tts-qwen3-vc.service`) and binds
   gx10-2's own checkout, while this route runs in the brain on gx10-1 and
   writes gx10-1's. As the boxes are split, an uploaded voice lands where the
   engine never reads it. The console does not offer the upload (Settings ›
   Voice says why); the route is unchanged.
   CORRECTED 2026-09-30 (task 119 Part D): the route no longer writes here. It
   forwards the clip to the speech box's own `POST /voices`
   (`deploy/tts-qwen3-vc/run_server.py`, `voice_store.py`), and the store and
   the restart are gx10-2's; `/api/health` carries `voice_clone.forwards_to`.
6. **The perception routes answer 503** with
   `detail: {available: false, phase: 4, ...}`. This file did not fix the
   "unavailable" shape; that is it.
7. **The knob catalogue is declared by the console.** Nothing had ever written
   a `knobs` row: every setting this brain has is read from the environment at
   start. `brain/console/knobs.py` declares the knobs, seeds any that have no
   row (existing rows are never touched), and marks `restart_required` honestly
   -- `false` only for the knobs that reach a live object in the same request
   (the three gate modes and `gate.floor_theta0` via `GateStack.config`,
   `turn.max_tokens`, `turn.tool_max_iterations`, `turn.recall_deadline_s` on
   the engine, and `tts.voice` on the TTS client).

## The mind's history views (task 23)

The four routes above are the Phase 3 gate's second half — `REWRITE-PLAN.md`
section 7, "mood and route behaviour is judged by Ryan from the console's
history views". Task 13 built the console with them marked "Not yet"; task 23
built them.

All four are **read-only** and read only what the store already holds: `state`,
`ledger`, `turns` and `jobs` as they are. No migration, no new writer, no engine
call. Each does its aggregation on the brain rather than in the browser, because
the alternative is shipping thirty days of ledger rows to draw thirty points.

Each response carries a **`missing`** list naming any section that could not be
read. A view that loses one source shows the others and says so: a console page
is not worth a 500, and a blank section must never be mistaken for a quiet day.

## The perception views (task 33 Part C)

The four routes above are Phase 4's own list item -- `REWRITE-PLAN.md` section
7, "the console's perception views" -- and they are the read half of what tasks
31 and 32 built to write.

All four are **read-only over the store** and read only what the store already
holds: `state.room_now`, `state.enrolment.provisional`, `entities`,
`face_prototypes` and the `ledger` as they are. No migration, no new writer, no
call into perception. Each does its aggregation on the brain, for the reason
task 23's views do: the room page is a join over four tables and a browser
should be given the table, not the tables.

**Nothing here calls perception, because nothing can.** The store's unix socket
runs one way -- perception writes into the brain's store server -- and the
brain has no client for the other direction and no camera client of its own.
That is why `GET /api/perception/frame` reads a *file* perception wrote
(`$XDG_RUNTIME_DIR/hexapod/frame.jpg`, `PERCEPTION_FRAME_PATH` in both env
files) rather than proxying anything, exactly as `faces.json` does, and why
`enroll` cannot be "forwarded to perception" as the table's original sentence
imagined.

Each response carries a **`missing`** list, task 23's rule unchanged: a view
that loses one source shows the others and says so.

### Differences recorded by task 34 Part A (the reverse channel)

1. **`/object_bearing` has no `/attention` prefix; `/attention/refresh_target`
   does.** `docs/rules/perception.md` section 12's "Reverse channel" row writes
   `GET /attention/object_bearing?ref=` and `/attention/refresh_target?long=`,
   citing `debug_http.py:447-480`. That file dispatches `elif path ==
   "/object_bearing"` at line 170 and `elif path == "/attention/refresh_target"`
   at line 172, and the deployed Pi builds the two addresses the same asymmetric
   way (`core_tools.py:273`, `audio_coordinator.py:627`, read read-only over
   ssh). The rules file is a transcription and it is wrong here. Both addresses
   are the faces document's own parent plus a literal, which for us makes them
   `/api/perception/object_bearing` and
   `/api/perception/attention/refresh_target`.
2. **`bearing_conf` is persistence, not the detection score.** RRRobot's
   `ObjectEntity.bearing_conf` was the YOLO score at the tick the bearing was
   stored. `brain/store/acl.py`'s `PERCEPTION` grant admits no score column, so
   `perception/objects.py:433` writes `confidence = persistence` (rules 13) and
   the score reaches neither `entities` nor the `object.enter` ledger row. Both
   are 0..1 and both mean "how far do I trust this row", so the robot's 0.25
   floor (`_OBJECT_LOOK_MIN_CONF`) still does its job -- but it is now a floor on
   how recently and steadily the object was seen rather than on how sure the
   detector was.
3. **`elevation_rad` and `description` are always null.** `objects.py:435`
   writes `yaw` and nothing else -- there is no pitch anywhere in the store --
   and the VLM characterisation pass that filled RRRobot's `description` is not
   in this stack. Both fields are served rather than dropped, for `faces.json`'s
   reason: a field the document has always carried is not ours to retire inside
   a compatibility shim.
4. **The explore sweep is stamped by what was seen, not by where the head
   pointed.** RRRobot stamped `_explore_swept[bucket]` from `set_camera_pose`
   (`room_model.py:1248-1251`). Body protocol v1 carries no gaze or head-pose
   frame (rules 12), so the brain never learns where the head is; a bucket
   counts as swept here when perception last *saw* something inside it, and a
   bucket nothing has been seen in is "never swept" -- the state RRRobot's `0.0`
   stamp put an unswept bucket in. Every bearing in this store is measured off
   the optical axis of a 98 deg camera, so nothing is ever seen beyond +-49 deg
   and the buckets past that stay permanently cold. Phase 5's pushed gaze frame
   is what closes this.
5. **`refresh_target` prefers the most overdue, not the freshest, and never
   reads `attentive`.** Task 34's brief says "preferring an attentive person,
   then the freshest object". The service ranks by `last_seen_age / horizon`
   descending -- a *fresh* object is the one that least needs re-looking at --
   and a person outranks an object because the horizons are 30 s against 120 s,
   with `kind_rank` breaking only an exact tie. `attentive` is carried on a
   person candidate because `room_now.roster[]` has it, and nothing orders on
   it.
6. **`object_bearing` accepts an entity key as well as a class.** RRRobot
   matched `class_label` alone. The brief asks for "by label or id"; the key is
   additive and cannot collide, because the robot's `[LOOK:(\w+)]` capture can
   only ever send a single class token.
7. **`object_bearing` answers for a person, and an object wins a collision**
   (task 35 Part H). RRRobot's `resolve_object_bearing` searched the object map
   alone, and so did task 34's port -- but the model's commonest `[LOOK:<x>]` is
   the person it is speaking to (`SELECT COUNT(*) FROM turns WHERE role=
   'assistant' AND text LIKE '%[LOOK:%'` -> 491 over the store's life; 829
   `pull_counters` rows on 2026-09-13 carry `last_ref "ryan"`, all not-found).
   The roster is searched only after the object table, so the rule is additive
   and no `[LOOK:<object>]` the head already follows can change; the cost is a
   person named after a detector class, who resolves to the furniture. `kind`
   on the answer says which branch resolved it. A person is matched on identity
   or pid because `[LOOK:<pid>]` is the token the unknown-dwell wake hands the
   model (`mind_loop/presence.py:DWELL_RE`), and only off `room_now.roster[]`:
   `entities.yaw` is not a fallback, because a stale yaw would turn the head to
   where somebody used to be and a `found: true` stops the Pi falling through to
   its own closed-loop person-look (`core_tools._handle_look`). **The branch is
   off by default** (`PERCEPTION_OBJECT_BEARING_PERSONS`) for that last reason:
   until the Pi arms its selector on a `kind: "person"` answer, answering for a
   person trades a tracker that holds a face for a 3 s open-loop yaw. Off, this
   route serves exactly the task 34 document -- no `kind`, no person -- so the
   restart that lands Part H changes nothing the robot does.
8. **`?long=` is parsed leniently, not by `_flag`.** This API's `_flag` is a
   strict two-value parser that answers 422 to anything but `0`/`1`. The old
   service accepted `1`, `true` and `yes` case-insensitively
   (`debug_http.py:469`), and the consumer is a robot with `except Exception ->
   None` for an error path, so the lenient parse is the compatible one.

### `health.pulls` — the robot's own fetches, counted (task 34, added)

The brain's listener runs `access_log=False`, so **a pull of `object_bearing`
leaves no row anywhere on our side.** On the night of 2026-09-12 the reverse
channel was built, deployed and prompted for, and afterwards there was no way to
answer "did the Pi ever fetch it" — an absent instrument reads exactly like a
dead feature. `GET /api/health` now carries:

```json
"pulls": {
  "since": "2026-09-13T01:10:00.000Z",
  "uptime_s": 612.004,
  "process_lifetime": true,
  "flush_s": 60.0,
  "ledger_event": "pull_counters",
  "ledger_rows": 10,
  "last_ledger_ts": "2026-09-13T01:19:31.118Z",
  "routes": {
    "faces.json":               {"pulls": 2448, "found": 2448, "not_found": 0,
                                 "last_ref": null, "last_pull_ts": "..."},
    "object_bearing":           {"pulls": 3, "found": 2, "not_found": 1,
                                 "last_ref": "poster", "last_pull_ts": "..."},
    "attention/refresh_target": {"pulls": 1224, "found": 1224, "not_found": 0,
                                 "last_ref": "sector9", "last_pull_ts": "...",
                                 "modes": {"reverify": 61, "explore": 1163}}
  }
}
```

Five fields per route — `pulls`, `found`, `not_found`, `last_ref`,
`last_pull_ts` — and one extra on the idle glance, because that route answers
`found: true` by construction (there is always an explore sector) so its
`not_found` can never move; `modes` is the split that says whether anything was
actually overdue. `last_ref` is the `?ref=` the robot asked for on
`object_bearing`, the target the glance chose on `refresh_target`, and null on
`faces.json`, which takes no ref. A `?ref=`-less `object_bearing` (the 400) is
not counted: the robot never sends one.

**Read `faces.json` first.** It is the forward feed, not the reverse channel,
but the robot derives *both* reverse addresses by stripping `/faces.json` from
its `FACE_WIDE_SERVICE_URL`, so a zero there means the robot is not pointed at
this brain at all and the two counters below it cannot be anything else. Without
it, `object_bearing: 0` cannot distinguish "the model never emitted an object
look" from "the robot is still pointed at the old service".

**The counters are process-lifetime and a restart zeroes them.** Nothing is
restored from the store at start, deliberately: a counter resumed from a row
would claim pulls this process never served. What survives is the `ledger`:
`source: console`, `event: pull_counters`, one row carrying the whole object
above, **at most one a minute** and only when a counter has moved since the last
row. Every row carries `since` and `uptime_s`, so a reader watching `pulls` fall
from 14,000 to 12 is reading a restart rather than a lost feature.

Once a minute, and not per pull, because the Pi polls at 4 Hz: a row per request
is ~345,000 rows a day per route, which would bury every other source in the
table `GET /api/ledger` reads. A gap in the rows is itself the reading — no rows
in an hour means no pulls in that hour. The cost is the tail: pulls in the last
under-a-minute before the brain stops reach no row. Counts are cumulative within
a process, so a merely *quiet* robot loses nothing; the next pull's row carries
everything before it.

Two things trigger the flush and neither is a timer: serving a pull, and reading
`GET /api/health`. Both write only when a minute has passed *and* a counter
moved, so a console left open on an idle brain writes nothing.

### Differences recorded by task 33 Part C

1. **`GET /api/perception/frame` does not draw the detections on the frame.**
   The table's original sentence said "the latest JPEG with detections drawn".
   Drawing them means an imaging library in the brain's venv and a second copy
   of where the tracker thinks the boxes are. The boxes are already served, in
   pixels of this same decoded frame, by `GET /api/perception/faces.json`; the
   console overlays them on the thumbnail itself, so the geometry has one
   source and not two.
2. **`?source=body` answers 503.** There is one camera, on the head link, and
   `ingest_head` pulls one URL. A body source is a second ingest, not a second
   route.
3. **The person page is a query parameter, not a path segment.** Entity keys
   are `id:<name>` and `anon:<pid>` (rules 5); `?key=` keeps the colon out of
   the path and lets the same route serve the index it is reached from.
4. **A person key the store has never seen is 200, not 404.** "I have never
   seen this person" is an answer to the page's question. A 404 would put an
   error box where the honest empty page belongs, which is the state an empty
   store is in for every key.
5. **`transport` is the page's word for `error`.** The brief and this file say
   "dark, frozen, transport"; `camera_fault.state` carries
   `ingest_head.CAMERA_ERROR`, which is `"error"`. Every fault response carries
   `fault_states` mapping the one to the other.
6. **`enrolment_wake` is not a perception ledger row.** It is written by
   `brain/turn/engine.py` under `source: gateway` (`acl.py`: "the enrolment row
   belongs to the brain's own accounting"). The person page reads both sources;
   a reader filtering `source=perception` would see three quarters of a
   person's wakes.
7. **The thumbnail's writer ships off.** `PERCEPTION_FRAME_SNAPSHOT` defaults
   to off, unlike `PERCEPTION_OBJECTS` and `PERCEPTION_GIST`, so that the
   deployed tick's stage list -- which task 33 Part A gate (a) is recording as
   *seven* stages -- is not changed by this slice. Turning it on adds an eighth
   stage named `snapshot`.
