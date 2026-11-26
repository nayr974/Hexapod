# The console's Organism view: what is there, what is missing, and a refined layout

Draft for Ryan, read from the code at `44999df19` on 2026-11-26 (the page is
`console/index.html`, last changed at `9eb07d18d`; the server side is
`brain/src/brain/console/`). Nothing was run and nothing was changed; this is
a reading and a proposal.

Your direction, as I have taken it: Live and Settings stay. Every robot
function gets a home on the Organism view, and as far as possible on all three
levels of it: a signal on the map, a summary card under its stage, and a full
page behind the card. Nothing should sit on a deep page with no summary above
it. And the console should start showing things the robot does that it does
not show at all today.

The three levels, in the words used below:

- **Map**: the six boxes on every Home page (World, Perceive, Feel, Think,
  Act, Remember), each with a few figures and a coloured dot, and the wires
  between them with dots travelling along.
- **Card**: a summary card in the column under a stage. Each opens its page.
- **Page**: the full page behind a card, plus the pages for one person, one
  object and one kind of thought.

## 1. What is there today (the catalogue)

Counts: 12 things on every page; the map with 6 stages, 22 figures, 7 wires
and 7 kinds of travelling dot; 38 summary cards (plus one loose "Quiet" card);
38 pages behind them, 10 of which carry a large page of their own, and 3
kinds of entity page; Live has 4 tabs and 17 cards; Settings has 9 tabs and 21
cards. That is 108 rows in the tables below.

### 1.1 On every page

| Item | What it shows or does | Fed by |
|---|---|---|
| Token box | asks for the console token once per browser tab; "lock" forgets it | none (kept in the tab) |
| Home / Live / Settings buttons, and the tab row | switch mode and page | none |
| Mic button | shows muted or live; a click mutes or unmutes | `/api/overview` (read), `POST /api/robot/mute`, `/unmute` |
| Volume slider | the speaker level, sent when released | `/api/state/knobs/robot.volume`, `POST /api/robot/volume` |
| Rest chip | "resting" or "awake", with since-when on hover | `/api/overview` |
| Pause button | stops every refresh on the page (the live stream stays open) | none |
| Session chip | the conversation's session name. It is only filled in after Live › Overview has been opened; on every other page it reads "session -" | `/api/health` (by Overview only) |
| Stream chip | whether the live event stream is connected, and the last event number | `/api/events` |
| Health dot | worst of every health reading (brain, store, this box's units, the engines); click for the list | `/api/health` every 10 s |
| Chat panel | the conversation: his turns, the robot's replies as they stream, a box that sends a typed message the robot answers aloud; can be pinned as a side panel | `/api/turns`, `/api/events`, `POST /api/message` |
| In the chat: the robot's own thinking | each inner-life pass as one dim line among the turns, expandable to what it was given and what it thought | `/api/mind/inner_life` |
| In the chat: chips | tool calls, wake-ups, "stayed silent", failed replies, and "noticed" lines from the subconscious (repeats folded with a count) | `/api/events` |

### 1.2 The map

| Stage | Figures on the map | Dot turns red when | Fed by |
|---|---|---|---|
| World | camera ok or fault, people present, objects known, age of the room reading, age of the scene description ("gist") | the camera is faulted | `/api/overview` |
| Perceive | camera fault reports, time since the last scene description, descriptions per minute | any fault report in the last 5 minutes | `/api/overview` |
| Feel | emotion word, valence, arousal, the drives, resting or awake with depth | never | `/api/overview` |
| Think | how many things are on its mind and how old, which hour-of-week cell it is in | never | `/api/overview` |
| Act | runs today, how the last run ended, mic, robot app (always a dash: nothing tells the brain) | the last run failed | `/api/overview` |
| Remember | the date of the last nightly "becoming", episodes kept, people known | never | `/api/overview` |

A figure with no reading is a dash with the reason on hover; a stage with no
readings at all lists the reasons. On pages below Home the map shows only the
first three figures of each stage.

| Dot or flash | What real event it stands for | Source |
|---|---|---|
| World → Perceive → Think (blue) | he spoke and it was taken as a turn; or someone arrived and it woke | live stream |
| World → Perceive | who is present changed, or a new scene description landed | change between two 5 s polls |
| Feel → Think | the emotion word changed, or valence or arousal moved by 0.05 | change between polls |
| Think → Act | a reply started, or a tool was called | live stream |
| Act → World (green) | the robot is speaking (at most one dot a second) | live stream |
| Act → Remember | a turn was written to the store | live stream |
| Think flashes or rings | a typed message or the mind waking itself; a wake-up | live stream |
| Act flashes; red flash | a run changed state or the mic was switched; a run errored | live stream |
| World, Perceive, Feel, Think, Remember flash | object count, fault count, resting, preoccupation or rhythm cell, becoming date or episode or people count changed | change between polls |
| A card flashes and a dot climbs to its stage | the card's text changed between refreshes (ages and decimals ignored) | 5 s poll or 2 min re-read |

The page itself says the stream carries no perception or mood event, which is
why World, Perceive and Feel only move from the poll.

### 1.3 The summary cards and the pages behind them

"Levels" says where each thing shows: M = a figure on the map, C = a summary
card, P = a full page. "P (same)" means the page is only the card redrawn
larger or the stored record listed field by field.

| Stage | Card | The card shows | The page adds | Fed by | Levels |
|---|---|---|---|---|---|
| World | Room | present, age of the reading, camera | the Room page: camera figures and outage line, last self-repair, the camera picture with face boxes, who is here (attention, last seen, bearing, face bank), objects with bearings, recent arrivals and departures | `/api/overview`, `/api/perception/room` | M C P |
| World | Objects | three newest rows | table of placed objects; each opens an object page | `/api/perception/objects` | M C P |
| World | People | three newest rows | table of every known person; each opens a person page | `/api/state/entities` | C P |
| Perceive | Camera | camera ok, what it was judged from, fault reports; the live picture with face boxes; a small radar of the room | a large live picture and radar, and the camera record | `/api/overview`, `/api/perception/frame`, `/faces.json`, `/room` | M C P |
| Perceive | Describes | time since the last description, rate | table of description calls with their duration (raw rows) | `/api/overview`, `/api/ledger?source=perception` | M C P |
| Perceive | Hearing | latest duration of the second listening pass, a small chart | the same chart, larger | `/api/series/second_pass.ms` | C P (same) |
| Perceive | Faults | fault episodes in 24 h by kind, recoveries, self-repairs | the Faults page: window picker, charts by hour, episodes, self-repairs, recoveries | `/api/perception/faults` | M C P |
| Feel | Mood now | emotion, valence, arousal | the mood record, then the Affect page: slow, fast and felt layers, trend, live causes, 24 h charts, 30 days, what moved it | `/api/overview`, `/api/state/state/mind.mood`, `/api/mind/affect` | M C P |
| Feel | Valence | latest value, chart | the same chart | `/api/series/mood.valence` | M C P (same) |
| Feel | Arousal | latest value, chart | the same chart | `/api/series/mood.arousal` | M C P (same) |
| Feel | Drives | a bar per drive | the bars and the record | `/api/overview`, `/api/state/state/mind.drives` | M C P (same) |
| Feel | Rest | resting or awake, depth | the rest-beats record, field by field | `/api/overview`, `/api/state/state/mind.rest_beats` | M C P (same) |
| Feel | Opinions | count, last updated, labels | each opinion in full with its age | `/api/mind/domain/opinions` | C P |
| Think | Decisions | newest decision, open intents, what was suggested | the Route page: every decision with lane, tier, why, drive, pressure; intents open, resolved, expired; things it made | `/api/mind/route` | C P |
| Think | Soul | which copy is running, size, whether an edit is waiting | the Soul page: status and the editor (Save, Load the tracked copy) | `/api/soul`, `PUT /api/soul` | C P |
| Think | What it was told | last prompt's age, token counts, history turns, whether the scene was in it | the Prompt page (the same one as Live › Prompt) | `/api/prompt` | C P |
| Think | Domains | how many kinds of thought have rows | a table of the eight kinds; each opens its own page | `/api/mind/domains` | C P |
| Think | Rhythm | cell now, confidence, days learned, deviations, a strip of the day | weekday and weekend presence by hour, deviations | `/api/mind/rhythm` | M C P |
| Think | Rhythm row | cell now | the stored record, field by field | `/api/overview`, `/api/state/state/mind.rhythm_now` | M C P (same) |
| Think | Curiosities | count, newest, touched today | counts by kind, then every curiosity in full, paged | `/api/mind/curiosities`, `/items` | C P |
| Think | Reverie | open reverie threads, age of the nightly record | figures, then every thread in full | `/api/mind/curiosities`, `/api/mind/domain/reverie` | C P |
| Think | Preoccupation | how many concerns, newest | the stored record, and a link to the list | `/api/overview`, `/api/state/state/mind.preoccupation` | M C P (same) |
| Think | Intentions | count, last updated, labels | each intention in full | `/api/mind/domain/intentions` | C P |
| Think | Tasks | count, last updated, labels | each task with schedule, next due, overdue, origin, status | `/api/mind/domain/tasks` | C P |
| Act | Conversation | last turn's age and who, stream state | the Transcript page (the same one as Live › Transcript) | `/api/turns` | C P |
| Act | Speech today | replies heard out of attempted; cut, silent, no run | the Speech page: a day picker and every reply with what became of its audio | `/api/mind/speech` | C P |
| Act | Runs | spoke, silent, failed; three newest | table of runs with state, gate, time to first word, total | `/api/runs` | M C P |
| Act | First sound | latest, chart | the same chart | `/api/series/first_sound.speech_end` | C P (same) |
| Act | Time to first token | latest, chart | the same chart | `/api/series/run.ttft_ms` | C P (same) |
| Act | Total run time | latest, chart | the same chart | `/api/series/run.total_ms` | C P (same) |
| Act | Where the time went | a bar of recent runs by share of time | the same bar | `/api/runs` | C P (same) |
| Act | Mute | mic, robot app (a dash) | the mute record, field by field | `/api/overview`, `/api/state/state/mute` | M C P (same) |
| Act | Body pose | when written and up to four short fields | the pose record, field by field | `/api/state/state/body_pose` | C P (same) |
| Remember | Topic pages | pages, how many active | the Topic pages page: the list, the index as the robot is given it, and per page its card, what is known, links, versions, rows | `/api/mind/pages`, `/pages/{id}` | C P |
| Remember | Becoming | the date | the record, then the Nights page: a date picker, every nightly step with status and cost, the digest, the day's speech | `/api/overview`, `/api/state/state/mind.becoming`, `/api/mind/night` | M C P |
| Remember | Episodes | count | each day's summary | `/api/overview`, `/api/state/state/mind.episodic` | M C P |
| Remember | Chapters | when written, field count | weekly chapters and the vivid days kept | `/api/state/state/mind.episodic_archive` | C P |
| Remember | People | count | the stored record, field by field | `/api/overview`, `/api/state/state/mind.people` | M C P (same) |
| (Home only) | Quiet | engagement (always a dash: nothing writes it), resting, since when, muted. Opens nothing | none | `/api/overview` | C |

Pages reached only from a row on another page:

| Page | What it shows | Fed by | Reached from |
|---|---|---|---|
| One object | confidence, bearings in camera and body frame, pose age; what a "look at it" would be told; raw | `/api/state/entities/{key}`, `/api/perception/object_bearing` | World › Objects |
| One person | who (name, how enrolled, in view, attentive), where, face bank, other records of the same person, why this id was created (with the pictures, for an unnamed one), wake-ups they caused, their history; raw | `/api/perception/person`, `/api/perception/mint-crop` | World › People, Room, Settings › People |
| One kind of thought (preoccupation, curiosity, opinions, intentions, tasks, reverie, belief, goals) | count, age, every item in full | `/api/mind/domain/{name}` | Think › Domains; cards exist for five of the eight |

### 1.4 Live

| Tab | Card | What it shows or does | Fed by |
|---|---|---|---|
| Overview | Brain | status, uptime, versions, prompt prefix size and warm-up, tool count, event buffer, database size, the two gate modes | `/api/health` |
| Overview | Session | session, service day, store path, prelude, decode pacing, recall model, voice path, perception, camera line, the names it answers to | `/api/health` |
| Overview | Units | this box's services (state, restarts, health) and the four engines | `/api/health` |
| Overview | Last run | state, gate, timings, token counts; the last eight runs | `/api/runs` |
| Overview | Integrations | each outside service: reachable, registered, detail; which credentials are present (names only) | `/api/health` |
| Transcript | Stream | connection state, replay window, gaps, which sessions it carries | `/api/events` |
| Transcript | Transcript | the conversation with run ids, inner-life passes and noticed lines | `/api/turns`, `/api/mind/inner_life`, `/api/events` |
| Transcript | Runs | live table of runs with gate, timings and tokens | `/api/events`, `/api/runs` |
| Transcript | Gate trace | the last twelve "was that for me?" decisions: admit or drop, which gate, why, the path taken | `/api/ledger?source=gateway` |
| Transcript | Events | the last sixty raw events | `/api/events` |
| Prompt | Turns | pick one of the prompts held in memory, by session | `/api/prompt` |
| Prompt | This prompt | token counts, history in it, tools offered | `/api/prompt/{id}`, `/latest` |
| Prompt | Scene | the scene line the model read, and the whole description | same |
| Prompt | System message | every block, with what is cached | same |
| Prompt | The turn | the part rebuilt every turn | same |
| Ledgers | Runs | any run rows, filtered by session, run, time | `/api/runs` |
| Ledgers | Ledger | any ledger rows, filtered by one of eleven sources and time | `/api/ledger` |

### 1.5 Settings

| Tab | Card | What it shows or does | Fed by |
|---|---|---|---|
| Robot | Units | services with start, stop, restart | `/api/health`, `POST /api/robot/{start,stop,restart}` |
| Robot | Mute and volume | a note on what the top-bar controls do | none |
| Robot | Not built here | backend choice, voice clone, deploy, danger: what is and is not built | none |
| People | Known by name | name, who named them, face samples, last seen | `/api/perception/gallery` |
| People | Seen, not named | each unnamed person with the first picture and a box to name them | `/api/perception/gallery`, `/mint-crop`, `POST /api/perception/enroll` |
| Speakers | Voices heard | recent voice turns with their voice tag and a box to name that voice | `/api/turns`, `POST /api/speakers/{key}/relabel` |
| Speakers | Names given | voice names stored so far, with confidence | `/api/state/speaker_bindings` |
| Voice | How the robot speaks | voice, speed, volume, style instruction; save | `/api/knobs`, `PUT /api/voice/settings` |
| Voice | A new voice | upload a clip and its words to clone a voice | `/api/health`, `POST /api/voice/clone` |
| Hearing | Built-in fixes | mishearings corrected in code, and the names it answers to | `/api/stt/substitutions` |
| Hearing | Your fixes | your own heard-as / write-as pairs; add, remove, save | `PUT /api/stt/substitutions` |
| Danger | Start a new conversation | ends the session now | `POST /api/session/reset` |
| Danger | Restart the robot app | stop and start the body app | `POST /api/robot/app_restart` |
| Danger | Wipe the robot's memory | dry run, typed phrase, backup, wipe; last wipe's result | `/api/danger/wipe` |
| Jobs | Jobs | every scheduled job: schedule, next run, last run, status; filters | `/api/jobs` |
| Knobs | Knobs | all 18 declared settings with bounds and a write button each | `/api/knobs`, `PUT /api/knobs/{name}` |
| Health | Health | status, force refresh, the brain figures | `/api/health` |
| Health | Units and engines | services, and each engine's own health answer | `/api/health` |
| Health | Brain | eleven blocks of raw readings (gates, pacing, recall, mind, voice, tools, prefix, store, perception, events, integrations) | `/api/health` |
| Health | Body | the head-speed limit per channel (moving, clamped, exempted), and the speaker's own figures for the last reply | `/api/health` |
| Health | Raw | the whole health reading | `/api/health` |

Four small faults met while reading:

| Fault | Detail |
|---|---|
| The Act stage's dot can never turn red | the page tests the last run's state against the word "failed"; run states are FINAL, ERROR, ABORTED and so on |
| The robot's own thinking draws the wrong dot | a turn written by a thinking pass draws "Act → Remember", as if a reply had been kept |
| Addressing is served and not drawn | the server already sends who is addressing it, whether the conversation is open and the lines overheard; the Quiet card ignores them |
| Four kinds of event move nothing | "noticed", job, setting-change and outside-service events all arrive on the stream and the map ignores them |

## 2. What is orphaned

### 2a. On a full page only: no card of its own and nothing on the map

| Stage | What | Where it is today |
|---|---|---|
| World | arrivals and departures (the room's event list) | bottom of the Room page |
| World | who is attentive, who is lingering after leaving view | a column on the Room page |
| World | one person's face bank, why their id was created, the wake-ups they caused, their history | the person page |
| World | what a "look at it" would be told for an object | the object page |
| Perceive | the scene description itself (the words) | Live › Prompt's Scene card only; the map shows its age, and no card or page shows it |
| Perceive | the camera outage line, last self-repair and recovery | the Room page (Faults counts them) |
| Feel | the slow and fast mood layers, the felt mood, the trend, the live causes | the Affect page |
| Feel | what moved the mood (the list of causes) | the Affect page |
| Feel | boredom; thirty days of mood | the Affect page |
| Think | goals | its own page, reached only from a row in the Domains table |
| Think | beliefs | the same |
| Think | intents resolved and expired; things it made | the Route page |
| Remember | each night's steps and whether they succeeded; the weekly steps | the Nights page (the card shows only a date) |
| Remember | the night's digest and the day block built from it | the Nights page |
| Remember | links between topic pages; the index the robot is given; questions a page's gaps raised | the Topic pages page (the card shows two counts) |

### 2b. In Live or Settings only: nothing on the Organism

| Stage it belongs to | What | Where it is today |
|---|---|---|
| World | the gallery: named people, unnamed people with their first picture, naming them | Settings › People |
| World / Perceive | voices heard and the names given to them | Settings › Speakers |
| Perceive | "was that for me?": each heard line admitted or dropped, and why | Live › Transcript, Gate trace |
| Perceive | hearing fixes and the names it answers to | Settings › Hearing, Live › Overview |
| Perceive / Think | the four gate settings | Settings › Knobs |
| Think | reply length, tool rounds, decode pacing settings | Settings › Knobs |
| Think | the robot's own thinking passes and what it noticed | the chat panel and Live › Transcript only |
| Act | the voice: which voice, speed, volume, style; cloning | Settings › Voice |
| Act | beep, chirp and thinking-sound levels | Settings › Knobs |
| Act | the head-speed limit per channel; the speaker's figures for the last reply | Settings › Health, Body |
| Act | tools: how many are offered, which were offered this turn | Live › Overview (a count), Live › Prompt (names) |
| Act | outside services (music, home, calendar): reachable or not | Live › Overview, Integrations |
| Act | token use and timings of the last run | Live › Overview, Last run |
| Remember | the scheduled jobs: what runs when, what failed | Settings › Jobs |
| Remember | recall: which model, its time limit | Live › Overview (Session), Settings › Knobs |
| Remember | the size of the store | Live › Overview (a figure) |
| all | the brain's own counters for the mind, the social layer, the subconscious, the nightly work | Settings › Health, as raw text only |

Units, engines, the event log, raw ledgers, Danger, the token and the Robot
tab are also Live- or Settings-only, and should stay so (section 6).

### 2c. Cards with no real page behind them

- **Only the card redrawn**: Valence, Arousal, Hearing, First sound, Time to
  first token, Total run time, Where the time went. Seven cards whose page is
  the same chart a little larger.
- **Only the stored record, field by field**: Rest, Rhythm row, Preoccupation,
  Mute, Body pose, Remember › People. Six cards whose page is a raw listing.
  Drives is close to this: its page is the same bars plus the record.
- **No page at all**: the Quiet card on Home.
- **On the map with no card**: the scene description's age (World), and "robot
  app" (Act), which has no reading behind it at all.

## 3. What the robot does that the console does not show

Each row was checked against the code for where its data is kept. "Not shown"
means no card and no page; "barely" means it appears only as raw text, a chat
chip or one line on a deep page. Several of these (the agenda's collection, the moment's gate, the
subconscious, the gaze policy, head touch) are off in the code unless the
box's settings turn them on. I did not read the box's settings, so each card
must be able to say "switched off" where that is the case.

| Stage | Function | Where its data is | Shown? |
|---|---|---|---|
| Perceive | who it thinks is addressing it, whether the conversation is open, the reply window, lines overheard | state `social.addressing`; ledger `social` / `social.addressing`; three fields already in `/api/overview` | not shown (served, not drawn) |
| Perceive | the nobody-in-view rule (an empty room: it answers only to its name) | the gate rows: ledger `gateway`, kind `gate`, reason `addressing:nobody-visible` | barely (Live gate trace) |
| Perceive | "be quiet": the dismissal and how long it holds | ledger `social` / `social.dismissal`; `withdrawn` in state `social.moment` | not shown |
| Perceive | lines heard but not taken: overheard, dropped, merged; name fix-ups; echo of its own voice suppressed | turns with source `overheard`; ledger `gateway` / `turn_dropped`, `turn_merged`, `stt_name_fixup`, `echo_suppressed` | not shown |
| Perceive | head touch, direction of a sound, bumps | ledger `gateway` / `body.touch`, `body.doa`, `body.imu_event`. In the body's code touch is off unless switched on, and nothing produces a bump | not shown |
| Perceive | face ids: created, resolved to a name, merged, samples banked | ledger `perception` / `person.minted`, `person.identity_resolved`, `person.key_migrated`, `person.bank_append` | barely (one person's page; no totals) |
| Perceive | the scene description and the scene events drawn from it | state `room_now` (`gist.text`, `doing`); ledger `perception` / `sev_event`, `sev_call`, `gist_call` (timings, no words) | barely (age on the map; words only in Live › Prompt) |
| World | the social scene: who is attentive, whether he can be interrupted, openings to speak | state `social.scene`; ledger `social` / `social.opening` | not shown |
| World | music: what it has heard playing | state `mind.music` (title, artist, album, zone); where "playing now" is kept: unverified | not shown |
| Feel | sleep need, sleep depth, why it last fell asleep or woke | state `rest` (need, depth, sleep, cause); ledger `body.rest`; overview serves only resting and depth | barely |
| Feel | how each exchange landed (the per-exchange appraisal) | ledger `mood` / `mood.exchange`; the causes kept on state `mind.mood` | barely (may appear among "what moved it") |
| Feel | body feel (five vitals: sight, room sense, mind, memory pressure, disk); tastes; interests | state `mind.soma`, `mind.taste`, `mind.interests`; ledger `soma`, `taste`, `becoming` | not shown |
| Think | the agenda: everything it means to bring up, with how much it wants to | state `mind.agenda`; ledger `social` / `agenda.created`, `raised`, `taken_up`, `declined`, `expired`, `superseded`, `reopened`, `family_cooled` | not shown |
| Think | deciding what it wants to say to the person in front of it | ledger `social` / `mind.say`; state `proactivity.reach_out` | not shown |
| Think | the one decider of unprompted acts: what it did, what it held, what it declined and why | state `social.moment`, `social.declines`, `social.last_bid`, `social.own_line`; ledger `social` / `social.act`, `social.initiate`, `social.submit`, `social.outcome` | barely (raw text in Settings › Health) |
| Think | snap judgements by the small decision model | ledger `social` / `social.decision` | not shown |
| Think | questions it keeps for him, and the one question holding the floor | curiosity records whose way of being settled is to ask him (`resolve_via`, `held`); state `social.question_left`; answers in ledger `memory` / `curiosity.answered` | barely (mixed into the curiosity list) |
| Think | realizations: conclusions it worked out for itself | curiosity records of kind loom or reverie; state `mind.loom` | barely (reverie has a card; loom is one count row) |
| Think | its own thinking passes (what triggered each, what it left behind); what it noticed | `/api/mind/inner_life` (both); state `mind.inner_life`, `mind.subconscious`; ledger `route` / `mind.inner_life`, `mind.inner_life.mull` | barely (chat panel only) |
| Think | rituals; forecasts and surprise; how receptive he is to each kind of act; which of its motives he answers | state `mind.rituals`, `mind.predict`, `mind.motive_gains`; receptivity inside `mind.people` | not shown |
| Think | its own activities (watching, reading, dozing, music) and what it chose to relieve restlessness | state `mind.activity`; ledger `social` / `activity.start`, `activity.stop`, `mind.relief` | not shown |
| World | what it has seen him doing, and what is new or returning | state `mind.seen_activity`; ledger `rhythm` / `seen_activity.novel`, `seen_activity.returning` | not shown |
| Think | timers and reminders: the next one due | state `mind.intentions`; a fired timer is a turn with source `timer` | barely (the Tasks page lists them; nothing says "next") |
| Act | where the head is against where it was sent; who it is looking at and under which policy | state `body_pose` (`measured_yaw_deg`, `yaw_deg`, `who`, `policy`); ledger `gateway` / `body.pose`, `social` / `social.gaze_policy`. A frozen head is flagged only on the Pi's own status page | barely (a raw field list) |
| Act | the body turning to follow the head | no data source yet: the body counts its turns on the Pi's own status page and sends none of it to the brain | not shown |
| Act | openness: available, engaged, absorbed, withdrawn, resting | ledger `social` / `social.openness`, `social.focus`; in state `social.moment` | not shown |
| Act | expression: emotions and gestures played, mood posture; beeps and thinking sounds | ledger `gateway` / `body.emotion`, `body.gesture`, `body.sfx`, `body.sfx_suppressed` | not shown |
| Act | the mute: who set it (console, head tap, voice) and the ten-minute release after he leaves | state `mute` is a bare yes or no; ledger `gateway` / `body.mute_released`, `body.mute_by_voice`, `body.mute_taken_back`; the countdown is computed from his last departure and stored nowhere | barely (yes or no) |
| Act | tools: every call, how long, what failed; web lookups; music requests; home automation | table `tool_calls` (readable through `/api/state/tool_calls`); ledger `gateway` / `tool_call`. The web tool writes nothing of its own | barely (chat chips) |
| Act | outside services and the briefing | state `integration.<name>`, `briefing.summary`, `briefing.last_run` | barely (Live › Overview) |
| Act | the robot's body app: connected or not, its version | held in memory from the body's status frames (`motion_detail.app_version` in `/api/health`); never stored | not shown (the map's "robot app" is always a dash) |
| Remember | recall: what was pulled into a turn, how long it took | ledger `gateway` / `recall` (hits, timings, time limit) | not shown |
| Remember | the night's note to him; eras; the weekly reflection; day notes | state `mind.correspond`, `mind.eras`, `mind.reflection`; day notes are files with no record in the store | not shown |
| Remember | what it remembers about each person (warmth, familiarity, facts) | state `mind.people`; ledger `people` / `named`, `told_fact` | barely (a raw field list) |

## 4. The proposal

Rules the layout follows: every page hangs under a card, every card feeds a
figure or a flash on the map, and a setting is drawn beside the thing it tunes.
KEEP = as today. ALSO = it exists in Live or Settings and gains a home here
(the original stays where it is). NEW = not shown today. "Ready" in the last
column means a route already serves the data; "needs" names a gap from
section 7.

One choice is yours before any setting is drawn on the Organism: today's rule
(and one test) says a control lives in one place only, with the mic and volume
as the one exception. Either each setting is editable beside its faculty with
the same component Settings uses, or the Organism shows the value and links to
Settings. The tables below assume the first.

### World: what is out there

Map: people present (named and unnamed), time since the last arrival or
departure, objects, whether music is playing, camera.

| Card | Status | The card shows | Flashes when | The page holds | Map figure | Data |
|---|---|---|---|---|---|---|
| Room | KEEP | present, names, age of the reading | someone enters or leaves | the Room page as now | people present | ready |
| Comings and goings | NEW | last arrival, last departure, arrivals today | an arrival or a departure | the list of arrivals and departures; a strip of the day for each person | last arrival | list ready (`/api/perception/room` events); the strip needs 7.6 |
| People | KEEP + ALSO (Settings › People) | known, unnamed, new ids today | someone is named or a new id appears | the table, the gallery with the naming box, and each person's page (bank, why this id, wake-ups, history) | people present | ready; "new today" needs 7.6 |
| Objects | KEEP | count, newest | an object appears or goes | table and object pages | objects | ready |
| Music | NEW | playing or not, tracks heard today | the track changes | what it heard, by day; whether the music service is reachable | music | needs 7.8 |
| The social scene | NEW | who is attentive, what he is seen doing, whether he can be interrupted | attention flips; a new activity | the scene record, openings to speak, activities seen (new and returning) | people present | state readable today; a card needs 7.1 |

### Perceive: what it makes of it

Map: camera faults, time since the last scene description (moved here from
World), time since it last heard something, conversation open or closed and
with whom.

| Card | Status | The card shows | Flashes when | The page holds | Map figure | Data |
|---|---|---|---|---|---|---|
| Camera | KEEP | picture, radar, camera ok, outage line | a fault starts or clears | large picture and radar | faults | ready |
| Faces | NEW | faces in view, ids created today, merges today | an id is created or resolved | the list of created, resolved and merged ids, each linking to its person | faults (a red dot on a burst of new ids) | needs 7.6 |
| Scene | NEW, replaces Describes; ALSO (Live › Prompt's Scene card) | age of the description, the activity word, scene events today | a new description | the description in words, the scene events, the timing table Describes has now | last description | words readable today (`/api/state/state/room_now`); events and counts need 7.6 |
| Hearing | KEEP + ALSO (Settings › Hearing, Speakers) | last heard, lines today (taken, overheard, dropped), second-pass time | a line is heard | the chart; lines not taken and why; voices and the names given; the fixes; the names it answers to | last heard | chart and voices ready; counts need 7.2 |
| Was that for me? | NEW + ALSO (Live gate trace) | open or closed, with whom, lines overheard since it opened, taken and dropped today | each decision | each decision in a sentence (including "nobody in view, no name" and "told to be quiet"), time left in the reply window, the question it is waiting on, the four gate settings | conversation | three fields ready in `/api/overview`; the rest needs 7.2, 7.4 |
| Body senses | NEW | last sound direction, last head touch (says "switched off" when it is) | a touch or a turn toward a voice | the list | a flash on Perceive | needs 7.2 |
| Faults | KEEP | as now | as now | the Faults page, with the self-repair steps | faults | ready |

### Feel: how it is

Map: emotion word, felt valence with the trend word, arousal, the strongest
need, awake / dozing / asleep with the sleep need.

| Card | Status | The card shows | Flashes when | The page holds | Map figure | Data |
|---|---|---|---|---|---|---|
| Mood | KEEP; takes in the Valence and Arousal cards | emotion, felt valence and arousal, trend, a small chart | the mood moves | the Affect page as now, with the slow and fast charts | emotion, valence, arousal | ready (`/api/mind/affect`, the six `mood.*` series) |
| What moved it | NEW card over existing data | the newest cause and its age, causes today, how the last exchange landed | a cause lands | the list of causes and the per-exchange readings | valence trend | causes ready; exchange readings need 7.2 |
| Needs | KEEP (was Drives) | a bar each | a need moves 0.05 | bars, the record, a history chart | strongest need | card ready; chart needs 7.7 |
| Rest and sleep | KEEP, extended | awake / dozing / asleep, sleep need bar, depth, why it last changed | it falls asleep or wakes | the rest record, each rest and wake with its cause, a ribbon of the day | rest | needs 7.1, 7.5 |
| Body feel | NEW | vitals | a vital crosses a line | the record | a flash on Feel | needs 7.9 |
| Tastes, interests and opinions | KEEP + NEW (tastes, interests) | counts, last updated | the nightly update | each in full | a flash on Feel | opinions ready; the rest need 7.9 |

### Think: what it is working on

Map: things on its mind, agenda items waiting and the strongest want, time
since its last own thought, questions waiting for him.

| Card | Status | The card shows | Flashes when | The page holds | Map figure | Data |
|---|---|---|---|---|---|---|
| Agenda | NEW | items waiting, strongest want, oldest | an item is added, raised or taken up | every item by want: where it came from, who for, how long it keeps; what was raised, taken up, declined, expired | agenda | needs 7.3 |
| Speaking up | NEW | last unprompted act and whether he took it up, wants held, declines today by reason | an act, or a decline | acts with their outcome, declines by reason, the pressure holding it back, snap judgements, openness | agenda | needs 7.3 |
| Decisions | KEEP | as now | a decision | the Route page; "things it made" moves to Realizations | a flash on Think | ready |
| Its own thinking | NEW card + ALSO (chat) | passes today, the last one's age and trigger, what it wrote down (counts) | a pass ends | every pass, expandable as in the chat | last own thought | ready (`/api/mind/inner_life`) |
| Noticed | NEW card + ALSO (chat) | noticed today by kind, the last one's age | something is noticed | the list | a ring on Think | ready (same route) |
| Curiosities | KEEP | as now, split by how each will be settled (look, search, watch, ask him) | one opens or is answered | as now | questions for him | ready; the split needs 7.10 |
| Questions for him | NEW | how many wait, the oldest, whether one holds the floor | one is asked or answered | the questions, and which were answered | questions for him | needs 7.10 |
| Realizations | KEEP (Reverie) + NEW (loom, things it made) | open threads, newest | a thread opens | each in full | a flash on Think | reverie ready; loom needs 7.9 |
| Goals; Beliefs | ALSO (pages exist, cards are new) | count, last updated | a goal moves | the existing pages | on its mind | ready (`/api/mind/domain/goals`, `/belief`) |
| Intentions; Tasks, timers and reminders | KEEP | count; the next one due and when | one comes due or fires | as now | a flash on Think | ready (next-due is on the page's rows) |
| Rituals; Own activities | NEW | rituals and the last one fired; what it is doing for itself now and since when | a ritual fires; an activity starts or stops | the lists | a flash on Think | needs 7.9 |
| Preoccupation | KEEP; card and list page become one | concerns, newest | a concern changes | the list in full, the record | on its mind | ready |
| Rhythm and expectation | KEEP; takes in Rhythm row; NEW (expectation) | cell now, confidence, deviations, a day strip | the hour changes; a surprise | the grids; what it expected against what happened | a flash on Think | rhythm ready; expectation needs 7.9 |
| Soul | KEEP | as now | an edit is saved | as now | none (a flash on save) | ready |
| What it was told | KEEP | as now | a prompt is built | the Prompt page, with the reply settings (length, tool rounds, pacing) | a flash on Think | ready |
| Kinds of thought | KEEP (was Domains) | as now | never | the index table | none: it is an index | ready |

### Act: what it does

Map: speaking now or time since it last spoke, replies heard today out of
attempted, mic (with the release countdown when one is running), who the head
is looking at, body connected.

| Card | Status | The card shows | Flashes when | The page holds | Map figure | Data |
|---|---|---|---|---|---|---|
| Conversation | KEEP | as now | a turn | the Transcript page | last spoke | ready |
| Speech today | KEEP | as now | a reply ends | the Speech page | replies heard | ready |
| Runs | KEEP | as now | a run ends | as now | a red dot on a failed run (fix the test) | ready |
| Speed | KEEP; one card for First sound, Time to first token, Total run time, Where the time went | time to first sound, with a small chart | never | the four charts, the last run's token counts | a flash on Act | ready |
| Voice and sounds | ALSO (Settings › Voice, four Knobs, Health's speaker figures) | voice, speed, the mood in the voice, sound levels | a setting changes | the voice settings, beep and thinking-sound levels, the speaker's figures for the last reply, sounds played | a flash on Act | settings and figures ready; sounds played needs 7.2 |
| Mute | KEEP, extended | muted or live, who set it, the countdown to release | it is set or released | each mute and release with its cause | mic | needs 7.5 |
| Head and gaze | NEW, replaces Body pose | where the head is, where it was sent, the gap; who it looks at and why | the target changes; the gap opens | the pose record, a chart of the gap, the radar | looking at | card ready (`/api/state/state/body_pose`); the chart needs 7.7 |
| Movement limits | ALSO (Settings › Health, Body) | share of movement that was held back, per channel | a limit bites | the per-channel table; body-follows-head turns and frozen-head episodes once the body sends them | a flash on Act | ready (`/api/health`); body turns and frozen head: no data source yet (7.12) |
| Expression | NEW | last emotion and gesture, openness | one plays | the list of emotions, gestures and sounds | a dot Act → World | needs 7.2 |
| Tools and services | NEW + ALSO (Live › Overview, Integrations) | calls today by tool, failures, services reachable | a call | every call with duration and error; web lookups, music requests, home automation; each service | a dot Think → Act | calls ready (`/api/state/tool_calls`); per-day counts need 7.8 |
| Body link | NEW | connected or not, app version, last reconnect | it connects or drops | the status record | body connected | needs 7.1 |

### Remember: what it keeps

Map: last night's work (done, or how many steps failed), episodes, people
known, topic pages.

| Card | Status | The card shows | Flashes when | The page holds | Map figure | Data |
|---|---|---|---|---|---|---|
| Last night and schedule | NEW card over the Nights page; ALSO (Settings › Jobs) | steps done, failed, waiting; when it ran; what runs next | a step finishes or fails | the Nights page; the schedule, read-only | last night | page ready (`/api/mind/night`, `/api/jobs`); the map figure needs 7.1 |
| Becoming | KEEP | the date | a new night | the record | last night | ready |
| Episodes and chapters | KEEP; one card for both | days kept, chapters, newest | a new day | days, chapters, vivid days | episodes | ready |
| People it knows | KEEP, with a real page | people, facts kept, newest | a fact is learned | per person: warmth, familiarity, facts, how receptive he is to each kind of act | people | needs 7.9 (`mind.people` is readable; no shaped route) |
| Topic pages | KEEP | as now | a page is revised | as now | topic pages | ready |
| Links between memories | NEW card over existing data | links kept, proposed, refused | a link is kept | the links, by page | topic pages | ready (`/api/mind/pages` carries the totals) |
| Recall | NEW | recalls today, share that found something, slowest | a recall | each recall with what it found and how long; the time-limit setting | a dot Remember → Think | needs 7.2 |
| Notes it left | NEW | whether a note waits for him, day notes | a note is written | the notes | a flash on Remember | needs 7.9 |
| Store | ALSO (Live › Overview) | size, turns kept | never | none | none: a figure only | ready (`/api/health`) |

The loose Quiet card goes: its mute line is the Mute card, its rest line is
Rest and sleep, and its addressing fields are "Was that for me?".

### The wires and the dots

| Dot | Stands for | Today |
|---|---|---|
| World → Perceive | a new scene description; an arrival or departure; a line heard | only from the 5 s poll. Needs a `perception` event (7.11) |
| a dot that stops at Perceive, dim | a line heard and not taken (overheard, dropped, nobody in view) | NEW; needs a gate event (7.11) |
| Perceive → Think | a line taken as a turn; an arrival that wakes it | exists |
| Perceive → Feel | an exchange or a sight moved the mood | NEW; needs a `mood` event (7.11) |
| Feel → Think | the mood moved | exists, from the poll |
| a ring on Think | its own thinking pass; something noticed | the pass draws the wrong dot today; `noticed` draws nothing. Both arrive on the stream already |
| Think → Act | a reply starts; a tool call; an unprompted act decided | first two exist; the third needs an event (7.11) |
| Act → World | speaking; a gesture or emotion; a tool that changes the room (music, lights) | speaking exists |
| Act → Remember | a turn kept | exists |
| Remember → Think (a new wire) | recall brought something into the turn | NEW; needs an event (7.11) |
| a flash on Remember | a nightly step finished | `job` events arrive already and are ignored |
| a flash on the stage that owns it | a setting was changed | `knob` events arrive already and are ignored |

## 5. Desirable additions

Things that exist nowhere yet and would be worth having:

| Addition | What it is | The question of yours it answers |
|---|---|---|
| "Just now" strip under the map | the last ten things in plain words: heard, not taken (and why), noticed, thought, spoke, looked at | what is it doing right now? |
| "Why not?" on every refusal | one sentence beside each line it did not take and each time it wanted to speak and held back; the reasons are recorded, nothing turns them into words | why did it not answer me? why did it stay quiet? |
| A ribbon of the day | one bar: awake, dozing, asleep; over it, when he was present and when it spoke | what did its day look like? |
| The mute countdown | "releases in 6 min" on the mic button once he has left | will it un-mute by itself? |
| A score for speaking up | of the times it spoke unprompted this week, how many he took up | is it pestering or welcome? |
| The head gap as a gauge | sent against measured, with a mark when the head is frozen | is the head stuck? |
| Search | a box over what it remembers; the store's two search tables are already readable through the general table route | what does it know about X? |
| What changed overnight | one card each morning: what the night wrote, which steps failed, the note it left | what do I need to look at today? |
| Stale readings dim | a card whose reading is older than its usual rhythm greys | is this number current? |
| A history for each setting | who changed it and when, beside the setting; the change is already recorded with its writer | did I change this, or did something else? |
| Cost of thinking | tokens and seconds its own thinking used today, beside the nightly table's figures | what is the inner life costing? |
| "Switched off" said plainly | a card for a faculty whose switch is off says so, with the switch's name, instead of sitting empty | is it broken, or just not on? |

## 6. What stays in Live and Settings, and why

Nothing below leaves. Where the right-hand column names an Organism card, the
same component is drawn in both places, as the Prompt and Transcript pages
already are.

| Stays in | What | Why it does not fit the Organism | Its Organism summary |
|---|---|---|---|
| Live › Overview | services, engines, versions, prompt warm-up, event buffer | it is about the machinery the robot runs on, not about the robot | the health dot on every page |
| Live › Overview | session, service day, store path | plumbing | none needed; the session chip should fill on every page |
| Live › Overview | outside services and credentials present | the detail is plumbing | Act › Tools and services |
| Live › Overview | last run's token counts | debugging | Act › Speed, Act › Runs |
| Live › Transcript | stream state, replay window, the raw event log | it debugs the console's own connection | the stream chip |
| Live › Transcript | the transcript with run ids, the live runs table | debugging detail | Act › Conversation, Act › Runs |
| Live › Transcript | the gate trace, with the path through each gate | the raw path is for debugging | Perceive › Was that for me? says the same in plain words |
| Live › Prompt | the whole prompt, block by block | far too large for a card | Think › What it was told (already there) |
| Live › Ledgers | any raw row by source and time | the tool of last resort; no shape | none. Its source list offers eleven of the twenty-six source names the store's schema allows; the social layer, route, intent and most of the mind's faculties cannot be picked |
| Settings › Robot | start, stop, restart services | controls over the box | none |
| Settings › Danger | new conversation, restart the app, wipe memory | destructive, and deliberately never one click from a page you browse | none |
| Settings › Knobs | the full list of settings | the one complete switchboard | every setting also appears beside its faculty (section 4) |
| Settings › Jobs | the full schedule with filters | a table for finding one job | Remember › Last night and schedule |
| Settings › Health | each engine's own answer, the raw reading | raw | the health dot; Act › Movement limits takes the body block |
| Settings › People, Speakers, Voice, Hearing | naming faces and voices, choosing the voice, hearing fixes | they stay as the places you go to change something | World › People, Perceive › Hearing (voices and fixes), Act › Voice and sounds |
| every page | token box, lock, pause, mode buttons, stream chip | chrome | none |
| every page | mic button, volume, rest chip, chat panel | they are meant to be at hand everywhere, and stay so | Act › Mute, Act › Voice and sounds, Feel › Rest and sleep, Act › Conversation |

## 7. Server gaps

What the proposal needs that the server does not serve today. The numbers are
the ones section 4's last column points at.

| # | Gap | What it would read |
|---|---|---|
| 7.1 | More figures in the one poll that feeds the map (`/api/overview`) | sleep need, cause and sleep from state `rest` (already read, not served); who, policy and the sent-against-measured gap from state `body_pose` (already read, not served); count and strongest want from state `mind.agenda`; last pass from state `mind.inner_life`; state `social.scene`; last night's steps from the `jobs` rows named `nightly:<step>@<date>`; the body app's version and last status age from the body's status frames in memory; time of the last heard turn from `turns` |
| 7.2 | Ledger rows by event, with a count per day | `/api/ledger` filters by source and time only, so a card must take the newest rows and pick through them. Gate decisions share the `gateway` source with all the body's telemetry, so Live's gate trace (newest 40) can come back nearly empty. Add `event` and `kind` filters over the store's event index, and a bounded count. The general table route may already accept an event filter (unverified) |
| 7.3 | The agenda and speaking up | state `mind.agenda` (items, raised, families, cooling); ledger `social` / `agenda.*`, `mind.say`; state `social.moment`, `social.declines`, `social.last_bid`, `social.own_line`; ledger `social` / `social.act`, `social.outcome`, `social.submit`, `social.decision`, `social.openness` |
| 7.4 | Addressing in full | state `social.addressing` (since, opened by, reply window), `social.question_left`; gate rows (ledger `gateway`, kind `gate`); ledger `social` / `social.dismissal`; counts taken and dropped today |
| 7.5 | Rest history; mute history and countdown | state `rest`, `mind.rest_beats`; ledger `gateway` / `body.rest`, `body.mute_released`, `body.mute_by_voice`, `body.mute_taken_back`; the countdown from his last `person.leave` plus the 600 s the mute code uses |
| 7.6 | Scene, faces, comings and goings | state `room_now` (`gist`, `doing`, `roster`); ledger `perception` / `sev_event`, `person.minted`, `person.identity_resolved`, `person.key_migrated`, `person.enter`, `person.leave`, with per-day counts and a per-person strip |
| 7.7 | More chart series (`/api/series`) | need levels from `mind.drives`; rest depth and need; the head gap; replies heard per day. Five series exist and have no card: `first_sound.attach` and the slow and fast mood four (the Affect page draws the mood ones from its own route) |
| 7.8 | Tools and music | table `tool_calls` grouped by tool and day; state `integration.<name>`, `mind.music` (last track, the day's tracks and artists) |
| 7.9 | More kinds of thought on the existing route (`/api/mind/domain/{name}` knows eight) | state `mind.rituals`, `mind.taste`, `mind.interests`, `mind.soma`, `mind.predict`, `mind.loom`, `mind.motive_gains`, `mind.activity`, `mind.seen_activity`, `mind.correspond`, `mind.eras`, `mind.people`. The route's own comment says interests has no writer; the code now has one |
| 7.10 | Curiosities split by how they will be settled, and realizations | the curiosity records' `resolve_via` and `held` (kept to ask him), and kind (loom, reverie) |
| 7.11 | Events for real dots | a `mood` event (the mood is pushed to the body by a path the stream does not see); a `perception` event (none exists); one for each gate decision, thinking pass ended, unprompted act and recall. The "noticed" event shows the pattern: published when its ledger row is written |
| 7.12 | The body must send what it only shows on the Pi | body-follows-head counters and frozen-head episodes live on the Pi's own status page; this is a body change, not a console one |
| 7.13 | Room in the file | the page is 333,580 bytes against a test's cap of 393,216, and 101,663 zipped against a cap set with no slack, so every addition needs the cap raised. About 78,000 bytes of the file are comments |

## 8. A suggested build order

Each slice leaves the console whole.

| Slice | What | Server work |
|---|---|---|
| 1 | The four faults in section 1; the session chip filled on every page; a ruling on the size cap and on where settings may be edited | none |
| 2 | Draw what is already served: Was that for me? (first version), Its own thinking, Noticed, Goals and Beliefs cards, What moved it, Head and gaze, Movement limits, Last night, Links, Store, Tools (the plain table); merge the chart cards into Mood and Speed; Rhythm row, Chapters and the Quiet card fold away; People, Voices, Voice and Hearing also shown under their stages; the map reacts to noticed, job and setting events | none |
| 3 | The new map figures | 7.1 |
| 4 | Body senses, Expression, Recall, hearing counts, exchange readings | 7.2 |
| 5 | Agenda, Speaking up, the full addressing page, Questions for him | 7.3, 7.4, 7.10 |
| 6 | Rest and sleep with its day ribbon; mute history and countdown | 7.5 |
| 7 | Scene, Faces, Comings and goings; Music; tool counts | 7.6, 7.8 |
| 8 | Rituals, own activities, tastes, interests, body feel, expectation, notes, People it knows; the new charts | 7.9, 7.7 |
| 9 | Real dots on the wires; then section 5's additions, the "Just now" strip first | 7.11 |
| with the next body release | body-follows-head and frozen-head readings | 7.12 |
