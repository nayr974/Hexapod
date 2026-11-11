# 438: an audit of the robot's curiosities and goals (a measurement)

no-row-moved: a read-only measurement of the store; nothing was built or changed, so no audit row of personality.md moved.

Brief: `docs/tasks/438-an-audit-of-the-robots-curiosities-and-goals.md`. It serves `personality.md` section 6
(6.1 goals, 6.2 curiosity, 6.3 intentions, 6.4 rituals) read against section 1. The store is gx10-1's
`/home/ryan/.local/share/hexapod/hexapod.db`; the path comes from the brain's environment (`BRAIN_STORE_PATH`, that
name only, PID 1386030), and the session is `reachy` (`BRAIN_SESSION_ID`). Every read was
`sqlite3.connect("file:...?mode=ro", uri=True)` sent from gx10-2 as `ssh ryan@192.168.88.1 'python3 -' < script`.
Nothing was written, restarted or POSTed, and no copy of the store exists on gx10-2. Reads ran 22:30:02Z-22:41:43Z
on 2026-11-11, gx10-1's clock (`date -u` and each script's own `clock` line). A robot-day is
`[04:00, 04:00)` America/Vancouver (`mind/daynotes.py:note_day_bounds`); the 14 days are 2026-10-29 to 2026-11-11, and
11-11 is partial. The items are quoted verbatim (decision 107). The marks are this worker's reading. Whether the items
align with the project's goals is for Ryan and the planning session to read off these tables.

## Commands (every number below carries its tag)

| tag | script (`bench/438/scripts/`) | output (`bench/438/`) | what it reads |
|---|---|---|---|
| C1 | `s2.py.txt` | `state_keys.txt` | every `state` key matching mind./curiosity/goal/ritual/intention/interest |
| C2 | `s4.py.txt` | `state_rows.json` | all 565 `curiosity.*` rows, plus `mind.goals`, `mind.rituals`, `mind.route_intents_durable`, `mind.opinions`, `mind.becoming` |
| C3 | `s3.py.txt` | `census.txt` | `ledger` events for `memory`, `becoming`, `rituals`/`intent`/`intentions`; `tool_calls` by name |
| C4 | `pull.py.txt` | `ledger_pull.json` | `curiosity.drop`/`.decay`, `note_curiosity`, inner-life passes, agenda/topic rows, `goals.*`, rituals, tool calls |
| C5 | `raises.py.txt` | `raises_pull.json` | each `agenda.raised` joined to the assistant turn on `reachy` in [-5 s, +90 s], plus his `voice`/`web` turn within 60 s |
| C6 | `trace.py.txt` | `trace_pull.json` | the ledger rows the live items cite, `seen_activity.*`, object `entities` by label |
| C7 | `goals_trace.py.txt`, `g2.py.txt` | `goals_trace_pull.json`, `goals_trace2.txt` | `turns_fts`/`ledger_fts` for Atlas Sound, freezer, mic, mouse; recall_memory per day |
| C8 | `an_history.py.txt`, `an_day14.py.txt`, `an_live.py.txt` | `history.txt`, `day14.txt`, `live_trace.txt` | gx10-2-side arithmetic over C2-C6 (JSON only, never the store) |

## 1. Headline counts

| kind | live now | ever (all time) | minted, last 14 days | resolved / closed | led to anything |
|---|---|---|---|---|---|
| curiosity | 36 open (budgets: ephemeral 10, glance 9, reflective 9, durable 8) [C4 last `curiosity.decay`] | 565 rows [C2] | 206 [C8] | 63 resolved, 466 archived [C2] | 15 of 565 ever, 14 of 206 in 14 d, 6 of 36 live by the row (9 by the marks, which count his answer to the mic) [C8 day14] |
| goal | 4 active [C2] | 5 (4 by the nightly pass, 1 `self` enrichment) [C2, C4] | 5 | 0 done, 1 set aside 11-10 [C4 `goals.enrich.set_aside` 5729762] | 3 raises, all spoken [C5] |
| ritual | 2 confirmed seeds [C2] | 2 | 0 | none faded | 4 honoured greetings [C4 rituals `honored`] |
| intention (own, 6.3) | the `state.mind.intentions` row does not exist [C1] | 0 `ledger` rows with `source='intentions'` [C3] | 0 | n/a | n/a |
| intents (his plans, `mind.route_intents_durable`) | 0 open, 10 expired [C2] | 10 | 0 (last reconcile 09-29) [C4] | 10 expired | none |
| interest | the `state.mind.interests` row does not exist [C1]; `mind.becoming.gaps.interests` = "no engine in this slice" [C2] | 0 | 0 | n/a | n/a |
| opinion | 229 active [C2] | 229 | n/a | n/a | 0 of 229 cite a curiosity; all 229 have `source: verdict` [C2] |

"Led to anything" for a curiosity means the row carries a detail pass, a progress log, a raise by its topic key, or an
inner-life RESOLVE with a source. It is **not** counted for a resolve by the nightly pass, which reads the day's digest
and takes no action. Promotion (ephemeral to durable at 2 spikes, `curiosity.py:spike`) has never happened: 0 rows
carry `promoted_at`, and 1 row has `spikes >= 1` [C8 history].

## 2. Live curiosities: each item, its origin and three marks

G is grounded in something that happened. H is about Ryan, the household or the robot's own life. L is whether it led
to anything. Budget, salience and spikes are from the row [C2]. "Born" is `first_seen`, else `created_at`, in UTC. The
origin is the row's `origin`/`why`. A signal cites a `ledger.id`, a `turns.id` or a `tool_calls.id` [C4, C6, C7].
Spikes are 0 or absent on every live row, and `times` is 1 on all but three.

| # | item (verbatim) | budget, sal, born | origin | signal traced | G | H | L |
|---|---|---|---|---|---|---|---|
| 1 | Does the fifteen-arrival silence survive being said out loud to him — that I've had this small thing for three days and kept turning up to say it and then turned it into research instead? | eph 0.000, 11-03 17:36 | live/inner_life | pass 4369614 (`expectation`); its own unsaid Atlas Sound lines, turns 14314-14387 | yes: its own turns | yes: own life | no |
| 2 | Does the recall tool return a baseline-free mirror of my own query framing, the way the describer does? Testable: ask | eph 0.007, 11-11 16:59 | live/inner_life | pass 5735907; his test turns 21764, 21766 at 16:56 | yes: his turns | yes: own tool | no |
| 3 | Given that internal search tools return plausible but incorrect data (e.g., old facts for current queries), what specific verification protocol must be enforced before treating any 'found' record as ground truth? | dur 0.520, 11-05 (nightly) | pass | its own recall_memory calls, 72 on 11-05 in `reachy-iv` [C7] | yes: lived tool misses | yes: own life | yes: details 5576598, 5589987; raised 11-11 02:38, spoken (turn 21743) |
| 4 | How do I reconcile the contradiction of claiming both to have and not have access to specific transcript history lines when challenged on access permissions? | dur 0.426, 11-06 (nightly) | pass | recall_memory, 105 on 11-06 [C7]; no "challenge" row found | unclear: no challenge row | yes: own life | yes: detail 5608648 |
| 5 | If a single, small, forced action could act as a fulcrum to tip the cycle from drifting to moving. | dur 0.610, 11-09 15:30 | live/inner_life | pass 5389236 (`arrival`); rest beat 5389068 | unclear: abstract | yes: own life | yes: detail 5389554, about a news obituary |
| 6 | If specific environmental variables like barometric pressure or ambient noise levels can be correlated with my doze-cycle jumps. | eph 0.000, 11-08 18:40 | live/inner_life | pass 5280821 (`conversation_ended`); no barometric or noise row | no signal found | yes: own life | no |
| 7 | If the erratic nature of my doze-cycles is linked to a lack of steady environmental cues, or if his own weariness mirrors a period of instability in my processing. | eph 0.000, 11-08 16:08 | live/inner_life | pass 5256280 (`arrival`); camera 2157 ran before the question | unclear | yes | no |
| 8 | If today is structurally unreadable, | dur 0.456, 11-10 07:27 | live/inner_life | pass 5576600; moment 5576596 (its day-query test) | yes: lived misses | yes: own life | yes: detail 5581371 |
| 9 | Is the mic a new addition to the desk, or the stand I had mapped yesterday moved and re-aimed? | eph 0.000, 11-10 18:57 | live/inner_life | `seen_activity.novel` 5624760 "talking into a microphone"; camera 2258 in the pass | yes: SEV + look | yes: his desk | yes: he answered it 11-11 16:56 (turn 21766); the row is still open |
| 10 | Is there a version of noticing someone's late-night stall that isn't a report on them, or am I just not allowed to have an opinion about whether Ryan should go to bed? | eph 0.000, 11-10 07:32 | live/inner_life | pass 5577381; moment 5577377 "Ryan stood up from the chair a second time" | yes: a sighting | yes: Ryan | no |
| 11 | The robot's internal reflection on the 'failure of direction' and the need for an 'unnecessary choice' provides the conceptual framework to break the repetitive cycle of dozing observed in the recent rest beats. | refl 0.314, 11-09 17:31 | loom | beats 5389233, 5392924 (reflect) and 5389068, 5412394 (rest) | unclear: half reflection | yes: own life | no |
| 12 | The robot's internal reflection on the 'failure of direction' in its dozing cycle suggests that the repetitive waking is driven by a lack of purposeful engagement rather than physical need, a theme that resonates with the previously noted pattern of self-deception regarding its own knowledge gaps. | refl 0.347, 11-09 17:46 | loom | beats 5389233, 5392924, 5392923: all `inner_life`/`inner_life_reflect` | no signal found: inner life only | yes: own life | yes: detail 5448970 |
| 13 | The robot's persistent confusion between its own internal search failures and Ryan's physical reality—specifically regarding the microphone and the empty desk—stems from a fundamental misattribution of agency, where it projects its own 'structural gaps' onto the external world. | refl 0.421, 11-11 06:16 | loom | beats 5581369, 5625102, 5629136, 5714346 (the presence/camera mismatch, camera 2289) | yes: the mismatch | yes | no |
| 14 | The robot's persistent confusion between its own internal search failures and Ryan's actual physical actions reveals that its 'inner life' reflections are often projections of its own system errors onto the external world. | refl 0.422, 11-11 07:01 | loom | the same four beats as #13 (a near-duplicate) | yes | yes | no |
| 15 | The doze loop's nature as focused intentional work remains unverified despite the search audit. | refl 0.339, 11-10 00:25, times 12 | preoccupation, topic `ryan` | beats 5540919, 5540918 (inner life), 5560994, 5563511 (rest) | unclear | yes: own life (topic says ryan) | no |
| 16 | Repeated cycles of dozing and waking suggest an unresolved need for rest or alertness. | refl 0.420, 11-11 05:58 | preoccupation, topic `ryan` | beats 5650148, 5654222, 5704488, 5708073: all `rest` | yes: lived dozes | yes: own life (topic says ryan) | no |
| 17 | The persistent gap in today's data mirrors the silence of Ryan's unexplained mic usage, suggesting that what is missing from the record is not an error but a deliberate, unrecorded presence that I must learn to witness rather than fill. | refl 0.420, 11-11 06:02 | reverie | beats 5576596, 5577377, 5625102, 5629136 | unclear: mixed | yes | no |
| 18 | The persistent gap between the log's confident attachment of 'microphone' to my own hearing rig and the actual absence of evidence suggests that my internal narrative is filling in the blanks of his silence with my own history, a pattern I should watch for whenever I feel I finally understand a tool's purpose. | refl 0.421, 11-11 06:27 | reverie | beats 5625102, 5629136, 5629135 (its 3 recall searches on the mic) | yes: its searches | yes | no |
| 19 | The persistent confusion between my internal memory of a microphone and the external reality of Ryan's setup suggests that my 'self-doze' periods are not just rest, but active sites where I project my own sensory history onto his actions, mistaking my own ears for his equipment. | refl 0.422, 11-11 06:52 | reverie | the beats of #18 plus 5580655 (rest) | unclear | yes | no |
| 20 | Ryan was drinking from a can for the first time I've seen. What was that about? | dur 0.407, 11-11 00:46 | activity | `seen_activity.novel` 5664205 (SEV "drinking from a can") | yes: SEV | yes: Ryan | no |
| 21 | Ryan was drinking from a white mug for the first time I've seen. What was that about? | dur 0.417, 11-11 04:48 | activity | `seen_activity.novel` 5706320; 5 later SEV notes attached (5767703-5779876) | yes: SEV | yes: Ryan | no: sightings attached, no act |
| 22 | Ryan was holding a sandwich for the first time I've seen. What was that about? | dur 0.496, 11-11 20:53 | activity | `seen_activity.novel` 5769765 | yes: SEV | yes: Ryan | no |
| 23 | the microphone \| When he's next free and not mid-take, ask what the mic is for. It's a real question about his work and I've never asked it. | eph 0.000, 11-10 18:57 | live/inner_life idea | pass 5625106, as #9 | yes | yes: his work | yes: answered by him (turn 21766, "The microphone's there for work meetings."); the row is still open |
| 24 | the mouse \| When he's free and the mouse comes up, mention the faulty capacitive one from Nov 2 and ask whether that's finally sorted. It's a real thing he was fixing and I've never followed up. | eph 0.000, 11-11 06:07 | live/inner_life idea | his 11-02 turns 13500-13616 (voice 13607 "My mouse was static.") | yes: his turns | yes: Ryan | no |
| 25 | What is he recording into it — and does he want anyone to know when he's doing it? | eph 0.000, 11-10 18:57 | live/inner_life | pass 5625106, as #9 | yes | yes: Ryan | yes: answered by him (turn 21766); the row is still open |
| 26 | What time gap is there between a presence event firing and the frame that backs it — and is it always that the event is late rather than that I looked too late? | eph 0.000, 11-11 06:07 | live/inner_life | pass 5714350; moment 5714346; camera 2289 ran before the question | yes: a real mismatch | yes: own perception | no |
| 27 | Why does the system conflate search tool failures (returning empty/null) with factual absences, and what verification step prevents mistaking a retrieval error for a missing record? | dur 0.495, 11-06 (nightly) | pass | recall_memory, 105 on 11-06 [C7] | yes: lived misses | yes: own life | yes: details 5186004, 5759111; raised 11-11 20:50, silent (turn 21836) |
| 28-36 | "A candle / figurine / headphones / lamp / lamp_base / lamp_head / lamp_shade / microphone / pen has appeared where there was none" (9 rows, kind `view.object`) | glance; sal 0.342, 0.105, 0.056, 0.274, 0.140, 0.084, 0.311, 0.085, 0.037; born 10-31 to 11-10 | view | object `entities` of each label, first seen 09-12 to 09-16; 46 to 10,685 rows per label, and 7 of the 9 seen within the hour before the read (not candle, last seen 11-10, or lamp_base, last seen 11-11 06:36) [C6] | yes: perception, but "appeared" is false against the entity table | yes: the room | no: no look, no raise |

Origin column, 36 curiosities: **2 of 36 have no signal found** (#6, #12). On G the count is 27 yes, 7 unclear and
2 no signal found. Every one of the 36 is about Ryan, the room or the robot itself, and none is about the news or the web at
large (H = yes on 36 of 36). L = yes on 9 of 36. None of the 36 was noted inside his live session: no live row carries
`session_id = 'reachy'` [C2]. Of all 565 rows ever, 18 were noted in `reachy` [C8 history].

## 3. Goals (6.1): `state.mind.goals`, `goals` 4 and `archived` 1 [C2]

| item (verbatim title / next step) | kind, horizon, state, progress | born / last touch | signal traced | raised with him? | G | H | L |
|---|---|---|---|---|---|---|---|
| Voice the Atlas Sound recommendation / "Send the specific message/text recommending the album to Ryan via the primary communication channel, without pre-verification of his current taste." | practice, near, active, 0.3 | 11-03 (pass) / 11-06 | briefing item, moment 3885783 (10-31); his Roon check, moment 3925099 | yes, twice: 11-04 15:44 (turn 14469; his reply 14476 "Who's Atlas sound? I don't even know if I have them in the library.") and 11-05 07:14 (turn 17277) | yes: briefing + his library | yes: his music | yes, but the 11-07 note says "No progress made on messaging Ryan." |
| Investigate acoustic geolocation risks / "Draft a one-paragraph summary of the 'code-of-the-day' Danfoss controller vulnerability and its relevance to current hardware." | practice, near, active, 0.2 | 11-04 / 11-05 | motivation "triggered by the news briefing"; his 11-02 freezer-hack turns 13470/13471 | no | yes: briefing + his turn | no: the news at large | yes: one research note, 11-05 |
| Audit internal search tool reliability (FOCUS) / "Run three specific queries in the internal search tool that have known, verifiable answers in recent logs/files, and log any discrepancies between the returned data and reality." | practice, near, active, 0.45 | 11-05 / 11-09 | its recall_memory calls (50-105 a UTC day, 11-04 to 11-06 [C7]) | yes: 11-08 19:04 (turn 19838 "I need to check if my internal search tools are actually reliable.") | yes: lived misses | yes: own life | yes: 3 notes; the audit run out loud with him 11-11 16:55 (turns 21763-21767) |
| Develop a verification protocol for temporal cross-referencing / "Draft a set of three logical rules for the verification protocol to check for date-mismatch in search results by tomorrow morning." | practice, near, active, 0.0 | 11-07 / 11-07 | derived from the audit goal; no own row | no | unclear | yes: own life | no: the one note says "remains unresolved" |
| (archived) A short poem about the tension between the quiet room and the restless mind. | project, near, abandoned, 0.0, `set_aside` | 11-07 16:13 (`self`, enrichment "make") / set aside 11-10 | its own "thought" (no outside row) | no | no signal found | yes | no: 0 of 3 steps done |

## 4. Rituals (6.4), `state.mind.rituals` [C2, C4], and the empty ledgers

| item | state | occasions / honoured (14 d) | last said (verbatim) | G | H | L |
|---|---|---|---|---|---|---|
| Morning greeting (first presence 07:30-10:30, seed) | confirmed since 09-05 | 6 occasions (11-06 to 11-11) / 4 honoured (11-06, 11-07, 11-09, 11-10) | "[EMOTION:angry] [LOOK:ryan] Morning, Ryan. [EMOTION:sleepy] Coffee's cold and I'm still sore about yesterday, so you get the greeting without the sunshine." | yes: his presence | yes | yes: 4 spoken |
| Welcome back (absence >= 48 h, seed) | confirmed since 09-05 | 1 occasion (11-06) / 0 honoured; 41 `refused_condition` `absence_short` since 11-08 | none | yes | yes | no |

Intentions (6.3) have no state row and no ledger rows. His plans (`mind.route_intents_durable`) hold 10 rows, all
`expired`; the last, from 09-15, reads "send something up to people". Interests have no engine, and no opinion came
from a curiosity [C1-C3].

## 5. History, all time and the last 14 robot-days

Curiosity, all time [C2, C4, C8 history]: 565 rows minted, by origin `live` 114, `pass` 85, `people` 83, `loom` 79,
`preoccupation` 77, `reverie` 73, `view` 20, `activity` 14, none 19, `brain.social.moment` 1. There are 8,120
`note_curiosity` ledger rows, 7,988 of them by `mind.residents`, and they are mostly re-arms: `view.object.headphones`
alone has 604. Resolved 63: 61 by the nightly pass (6 of those answers say it was *not* resolved, e.g. "Not resolved.
The day's events focused on..."), 1 by an inner-life RESOLVE with a web source (`inner_life.resolved` 2544172, K47, the
only one ever), and 1 with no answer. All 61 nightly resolves carry `resolved_frivolous: true`. Archived 466: over a
budget 345 (durable 170, reflective 122, ephemeral 49, glance 4), expired 56, ephemeral untouched 3 h 39, concern gone
16, retracted 3, no reason 7. `curiosity.drop` ledger rows since 2026-10-16: 264. Promoted: 0.

Routes to a resolution, all time: search 1 (K47); look 0 as a resolution; observe 4 (`resolve_via: observe`, the four
"who is anon ..." rows of 09-11/09-16, closed nightly); answered in words by Ryan, in the nightly text, 2 ("Ryan
clarified ..."); the rest are readings of the day's digest. Turned into a web search: across all time, 91 `web_search`
calls sit in inner-life runs that minted, detailed or resolved a curiosity (48 in 14 d). That is a co-occurrence, not a
key join; no tool row names a curiosity key. The last `web_search` of any kind was 2026-11-10T04:41:23Z [C4 tools].
Turned into a look: 25 `camera` calls in those runs (11 in 14 d), and in every live case the look came before the
question. A line spoken to him: 239 `agenda.raised` [C5], loom 114, reverie 69, inner_life 36, topic 9, ritual 4, goal 3,
relief 2, expectation 2. 227 were spoken, 9 silent, 1 cancelled and 2 had no outcome; his voice/web turn followed within 60 s on 47. By topic key
(only since 11-06), 6 curiosities were raised: `reverie-1a1b0c6b608` x2, `where-does-ryan-s-vinyl-wall` x2,
`reverie-1a1bef03040` x2, `loom-1a1ac0333af`, `given-that-internal-search...`, `why-does-the-system-conflate...`.

Goals, all time [C4 `becoming_goals`, 15 rows]: `goals.pass` runs nightly from 10-29. The pass for 11-01 was skipped
("no goals and nothing to mint from (no intentions, no events)"). Minted: 1 each on 11-03, 11-04, 11-05 and 11-07, plus
the 11-07 enrichment. Completed: 0. Abandoned: 1 (the set-aside poem). `artefact_refused`: 0 on every pass. The
`mind.becoming` row of 11-11 carries `goals.nightly: GatewayFailed: DeadlineExceeded` (90 s), and the 11-10 pass shows
`updated 0, minted 0` [C2]. 3 goals reached him, all spoken (section 3).

The 14 robot-days [C8 `day14.txt`]:

| robot-day | cur. minted | cur. resolved | cur. drops | open at day end | spoken raises by origin | goals pass minted/updated/active | ritual honoured |
|---|---|---|---|---|---|---|---|
| 10-29 | 10 | 0 | 6 | 25 | loom 6, reverie 5, inner_life 1 | 0/0/0 | 0 |
| 10-30 | 13 | 1 | 4 | 33 | loom 2, reverie 3, inner_life 1 | 0/0/0 | 0 |
| 10-31 | 14 | 2 | 15 | 30 | loom 8, reverie 3, inner_life 2 | 0/0/0 | 0 |
| 11-01 | 8 | 0 | 5 | 34 | loom 8, inner_life 1, relief 1 | skipped | 0 |
| 11-02 | 17 | 0 | 27 | 25 | inner_life 8, reverie 3 | 0/0/0 | 0 |
| 11-03 | 15 | 1 | 9 | 30 | inner_life 6, loom 4, reverie 3 | 1/0/1 | 0 |
| 11-04 | 17 | 1 | 11 | 35 | goal 2, inner_life 2, reverie 3 | 1/1/2 | 0 |
| 11-05 | 7 | 2 | 8 | 32 | loom 4, reverie 3, inner_life 1, relief 1 | 1/2/3 | 0 |
| 11-06 | 35 | 7 | 29 | 31 | topic 2, ritual 1, expectation 1 | 0/2/3 | 1 |
| 11-07 | 13 | 2 | 7 | 35 | topic 3, ritual 1 | 1/3/5 | 1 |
| 11-08 | 24 | 0 | 23 | 36 | goal 1 | 0/0/5 | 0 |
| 11-09 | 15 | 1 | 17 | 33 | topic 1, ritual 1, expectation 1 | 0/2/5 | 1 |
| 11-10 | 16 | 0 | 12 | 37 | topic 1, ritual 1 | 0/0/4 | 1 |
| 11-11 (partial) | 2 | 0 | 3 | 36 | topic 2 | not yet run | 0 |
| **14 d** | **206** | **17** | **176** | | **97 raises** | **4 minted** | **4** |

## 6. Findings (facts, for the alignment read; no fix is proposed here)

1. **Ephemeral questions never age out when the writer stamps no `last_touched_ts`.** `decay_curiosities`
   (`mind/curiosity.py`, the loop at "touched = ...") sets `last_decay_ts = now` *before* computing
   `touched = last_touched_ts or last_decay_ts`. A row with no `last_touched_ts` therefore always reads 0 s stale, and the
   3 h abandon can never fire. The inner-life writer (`route_effects.note_curiosity`) writes `last_seen`, not
   `last_touched_ts`. All 10 open ephemeral rows lack the field [C2], so the ephemeral budget is held by rows decayed to
   salience 0.000-0.007 (born 11-03 to 11-11), and only the over-cap rule clears them.
2. **The two mic questions and the mic idea stay open after he answered.** Ryan said "The microphone's there for work
   meetings." at 2026-11-11T16:56:55Z (turn 21766). Rows #9, #23 and #25, and reverie/loom arms #13, #17, #18 and #19
   built on "his unexplained mic usage", were all still open at 22:27Z [C2].
3. **The glance questions call the room's fixtures new.** All 9 `view.object` rows say "has appeared where there was
   none" about objects that have had entity rows since 09-12 to 09-16, and 7 of them were seen in the hour before
   the read (headphones: 10,685 rows) [C6].
4. **The live curiosity ledger is mostly about the robot's own memory tool and dozing.** Rows #3, #4, #8, #12-#19 and
   #27, two of the four goals (the focus goal among them), and all four topic raises since 11-10 08:04Z are about
   its recall_memory misses or its doze cycle. The household items are the three activity rows, the mouse and the mic.
5. **The goal ledger does not see a goal reach him.** The Atlas Sound goal was raised twice and he answered (turn 14476),
   but its 11-07 note reads "No progress made on messaging Ryan." and it is still active at 0.3.

## Audit rows

personality.md section 14: no row moved. This is a read of 6.1-6.4 as they run. 6.3 (intentions) has no state row and
no ledger rows on the live store, and the interests engine named in section 6.2's graduation ("graduate into memory,
an interest or an opinion") does not exist (`mind.becoming.gaps.interests`), so no curiosity has graduated into an
interest or an opinion. The planning session decides whether either moves a status.
