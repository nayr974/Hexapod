# Task 128: five adversarial reviews of the social autonomy design, and what they changed

Ryan, 2026-09-30, in the cloud session: "I want you to do a set of adversarial
reviews of that document", then "address the results and then write an
implementation plan for the design".

- **Who and where:** a cloud Claude Code session, directly on `main`. No box,
  unit, robot or engine was touched; every claim below was read in the tree
  at `d85e1ee` or in `/home/user/rrrobot` at `3d074cd`.
- **The reviews:** five read-only agents, each with one adversarial lens and a
  brief that carried the repo's refusals (no `.env`, logs, databases, docker,
  ssh, tests; nothing that could be Ryan's words; every claim CONFIRMED or
  SUSPECTED). Their verbatim output is `bench/128/cloud/review-{1..5}-*.md`.
- **Verification:** an agent's claim is not a fact until read. Every finding
  the revision acts on was re-read at its cited lines by this session (section
  2). Where a citation was wrong, the finding is kept or dropped on what the
  code says, not on the citation.
- **Outputs:** revision 3 of `docs/architecture/social-autonomy-design.md`
  (section 10 there carries the fault-and-fix table);
  `docs/architecture/social-autonomy-plan.md`, the implementation plan;
  RYAN-DECISIONS 26 extended with the decisions the reviewers showed were his.

## 1. The verdict in one paragraph

Revision 2 of the design was not buildable as written, for four reasons that
no single reviewer would have found alone. **Mechanically:** the relay owns
the head, so a `gaze hold` is released within one relay frame and `look_at
kind=person` is a provisional target superseded in one tick; rungs 0 and 1
were no-ops with one person present (systems 1, HRI 3). **Behaviourally:**
the response class was a rising edge that the act's own trigger had already
consumed, so sustained attention scored as "none" and the ladder could not
climb; per-draw sampling made the bid rate a function of the tick, not the
posterior (HRI 1, 2). **By ruling:** touch is half of the mute gesture Ryan
ruled to keep; a mute is how he leaves the room, not a rebuff; a daily act
cap is a thing RRRobot removed on his word; `look_at` at people is off by
his word (rules 1, 2, 3; RRRobot 13). **By the record:** the `activity`
field would make permanent the description of Ryan that the gist row was
built not to store; the arrival opening used the raw events task 35 ruled are
records, not triggers; the refusal matcher and the held queue already exist
(rules 4, 6; code 3; RRRobot 10). And the RRRobot section mischaracterised
what RRRobot did in four of its "replace" and "add" rows.

## 2. Verification of the findings the revision acts on

Read by this session at the cited lines. "Held" means the code says what the
reviewer said; "corrected" means the finding stands on different lines.

| # | review | finding | verified | what the revision does |
|---|---|---|---|---|
| 1 | systems 1, HRI 3 | a relay `target` releases a standing hold; `look_at person` is a provisional target the next relay frame supersedes | held: `body/frames.py:873-875`; `body/motion/gaze.py:393-397, 608-612` | the relay is the ONE writer of the gaze slot; L3 sets its POLICY (follow, glance, away); no `gaze hold` and no `look_at` in the ladder or the stances |
| 2 | systems 2, HRI 4 | `look_at place/raw` is an open-loop `DirectedTurnVoice` that silences gaze, no cancel; emotions decay in seconds, so three stances render identically | held: `manager.py:445-458`; `emotion_specs.py` lifetimes 3 s, half-lives 4 s | stances are relay motion PATTERNS sustained by `mood`, never a directed turn or a re-bumped emotion |
| 3 | HRI 1 | positive response as an `attentive` rising edge cannot fire while the person keeps looking (hysteresis 0.35/0.47 over a 1.5 s median) | held: `track.py:141-162` | responses on LEVEL; one escalation per attentive EPISODE |
| 4 | HRI 2, 8; RRRobot 2 | per-draw sampling on a 1 s tick is a Poisson process; "none" as fractional negative plus no smile detection ratchets the posterior down; RRRobot exempted bids from blame and decayed every reception term | held: arithmetic from the design's own values; `IV:2635, 2647`; `route:49, 94-98` | one draw per episode; "none" is not evidence; rungs ≤ 3 exempt from negative attribution; two posteriors (answered, initiated); nightly discount; an exploration floor |
| 5 | RRRobot 1 | the EV gate lets affect scale benefit without bound; RRRobot puts dampers inside `max(0, ·)` BEFORE the gain and clamps the gain at night | held: `route:449-453, 518-533` | `drive = max(0, value + pressure − dampers)`, gain applied to `drive`; night clamp kept |
| 6 | RRRobot 13 | "24 remarks and 8 openers a day" reverses a ruling: "NO daily act cap, removed 2026-06-13 per Ryan" | held: `route:36-38` | no cap in the design; the question put to him in entry 26 with his earlier ruling quoted as the default |
| 7 | rules 2, systems 9 | a knock is half the mute gesture; a touch "bid" would acknowledge the tap that muted the robot | held: `brain/body/mute.py:1-13`; RYAN-DECISIONS 20 | touch is not a bid, an opening or a response |
| 8 | rules 3 | a mute is how he leaves (entries 6, 21) and was toggled 33 times by a bug (17); it is not a rebuff | held: RYAN-DECISIONS 6, 17, 21 | mute is a STATE: rungs 4-5 and speech-derived openings off, no outcome scored; after unmute a 30-min quiet damper (RRRobot's `IV:2922-2934`) |
| 9 | rules 1 | `look_at` at people is off by his word (entry 16, `LOOK_AT_PERSONS`) | held: RYAN-DECISIONS 16; `look.py:49-63` | the design sends no `look_at kind=person`; the relay's follow is the only person-gaze path; "may it glance at you while you work" is his question |
| 10 | rules 4, systems 6 | the gist row omits the description because it is Ryan minuted in his own house and would become recall's corpus; JSON in `text` collides with the 60-token ceiling and the 140-char clamp | held: `gist.py:1200-1231, 207-213`; `blocks.py` clamp per the reviewer | `activity` is a closed enum in perception, a sibling key, never in `text`; the `social` ledger source is named and kept OUT of recall's `LEDGER_SOURCES`; the token ceiling is raised by the measured cost |
| 11 | rules 6 | `person.enter`/`reappear` are records, not triggers; the wake row is the only trigger, by construction | held: `presence.py:28-52` | the arrival opening is the wake row plus absence duration |
| 12 | rules 5, systems 5, code 4 | filling `room_now.gaze` from `attentive` changes the live floor gate and its classifier; the contract defines `gaze` as the pose worker's ±10°; a test pins it empty; `track.py` already computes `attentive_flip` | held: `store.md:742`; `test_perception_room.py:702-704`; `track.py:1141-1152`; `gates.py:206` | `person.attentive_flip` becomes a ledger event for L1; `room_now.gaze` stays empty; the floor gate is its own brief, benched in shadow first |
| 13 | code 3, rules 8, systems 12 | `TOLD_SILENT_RE` exists with seven phrases, a 20 s capture window and a 600 s half-life; bare "quiet"/"stop" match ordinary speech | held: `route.py:170-173, 78-82`; `route_effects.py:423-433` | one constant, reused; person scope added; the phrase list is his to extend; the outcome row carries a class, never a phrase |
| 14 | code 1 | `TICK_S` paces ROUTE, APPRAISE, RESIDENTS and PRESENCE; retiring it retires the arrival greeting | held: `loop.py:1041-1068` | the APPRAISE and ROUTE jobs retire by name; PRESENCE and RESIDENTS stay |
| 15 | code 2 | `route.py` hosts intents, binds, `TOLD_SILENT_RE` and the state key `intentions.py` imports | held: `route.py:171, 689, 718, 808`; `intentions.py:81-82` | the pressure formula, dampers and hard gates move to `moment.py`; intents, binds, told-silent and `DURABLE_STATE` stay |
| 16 | systems 3 | the `proactive` door runs the presence/rest/floor gates for `voice` only, has no mute gate, is BUSY behind any run, and persists the turn text as a `role=user` row | held: `gates.py:1316-1320`; `engine.py:1118-1122, 4542-4553` | the submitter checks mute, rest, the speech hold and the active run; BUSY is "not delivered"; the user-row text is a fixed marker and the renderer labels it |
| 17 | systems 4 | nothing marks a conversation's end; the audio tail after FINAL is p50 9.3 s, p95 30.4 s | held: `residents.py:655-668`; the tail figures are the gist's own constants (`gist.py:231-239`, per the reviewer) | "ended" defined as a conjunction with numbers, written as a scene field |
| 18 | systems 8 | stance, refractories, cooldowns and caps would not survive a restart; precedents persist | held: `gates.py:824-858`; `route.py:773-804` | one `state.social.moment` row on change, loaded at boot; counts by query over `social.act` |
| 19 | systems 9, 11 | the taps' downstream is the aborting `broadcast`; an act with no body connected would score "none"; `EmotionVoice` is not suppressed in rest | held: `hub.py:137-183`; `voices.py:588-592` | `bid.py` uses `broadcast_robot`; `social.act` carries `delivered`; outcomes only on delivered acts; rest suppression in L3 with a test |
| 20 | systems 10 | L4 calls are bounded on acts, not calls; the interpretation job on `object.enter` is uncapped | held: mechanics; the `object.enter` burst is results 31's | per-job hourly call caps; ambient wire priority and abort registration; a `/metrics` snapshot before landing |
| 21 | code 5, systems 14 | the `sensors` frame never reaches `v2.parse` (not in `BODY_TELEMETRY_FRAMES`) | held: `server.py:99-104, 650` | the orient reflex needs a dispatch arm and a telemetry row; gated on the relay's `last_push_at` |
| 22 | RRRobot 3, 4, 6, 11 | RRRobot answered gestures, arrivals, strangers, touch, speech and sound; its appraiser skipped on an unchanged brief and never ran in an empty room; its non-speech tiers existed and did not render; its "stance" is a mood-derived gain | held: `IV:1911-1943, 3803-3806`; `route:24`; `mood.py` per the reviewer | section 2 rewritten; "answering" is a port plus one row; "stance" renamed to OPENNESS |
| 23 | RRRobot 7, 8, 10, 12 | dedupes and cooldowns are RRRobot's; the activity picker existed with a residue ledger; the held queue at the focus boundary; correspond, the binder, taste-verdicts, self-effects, the feel tier and others have no home | held: `IV:57-62` (held queue); the rest per the reviewer's citations, spot-checked | a "not carried" table with a reason each; the held queue and the picker rule kept; correspond and the binder listed as losses to revisit |
| 24 | rules 10, 11 | section 5.2 misses the test rules the new state most needs; the build order names no box, receipt, replay, restart or step line; the Pi step ignores entries 18 and 20 and the stand-down | held: CLAUDE.md | the plan carries them per work package |
| 25 | rules 9 | posteriors per person are a behavioural record of every guest; storage and wipe scope unnamed | SUSPECTED by the reviewer; held on RYAN-DECISIONS 23/25's wipe scope | posteriors under `mind.people.*`; strangers get the shared prior only; his question |
| 26 | HRI 6, 7 | `face_lock` is a 45 ms UI tick and `greeting` the boot sound; `happy` at 0.6 is a wag-wiggle-bounce | held: `shell/sfx.py:469-482, 126-129`; `emotion_specs.py:305-321` | the ladder re-ordered by motion magnitude; rung 3 is a non-lexical vocalisation once a bank exists, a display plus tick until then, labelled as such |
| 27 | HRI 10, 11, 14, 15 | the boredom bid has nothing behind it; orienting to every unadmitted final is reacting to muttering; audience following ping-pongs on diarization; absence remarks are tracking commentary | HRI reasoning, accepted | boredom drives an activity change, a bid only with an agenda item; habituation in answering; a speaker switch needs 2 s from the new bearing; absence items cap at rung 2 |
| 28 | code 6-13 | stale citations: the contract is v2 (13 kinds, 15 built), `sev.py:276` is the cooldown, `manager.py:309-319` is the wobble, lulls are `residents.py:655-668`, six banks never sent, emitters at `people.py:821-874`, `PERSON_TTL_S` in `persistence.py:179`, `drives.py` has no candidate interface | held | corrected in the repertoire section |

## 3. Checked and rejected, or narrowed

- **rules 7** ("an unadmitted `final` never occurs on the default gate modes"):
  held on the defaults (`gates.py:49-55`, all three `shadow`), but the fix is
  the reviewer's own: L1 reads the verdict from the gate row's `trace`, which
  shadow mode writes. The opening stays, with that reader.
- **code 7's pointer** to a low-motion reader at `gist.py:786-791`: those lines
  are the abort lock's comment. No reader of SEV's motion metric exists on
  `room_now`, so the "room went quiet" opening is written as NEEDING a reader,
  and moved out of the first phases.
- **rules 12** (the arrival greeting's code default is off "and it is meant to
  be"): held (`loop.py:140-152`), and the fix taken is the smaller one, the
  env line added to `deploy/brain.env.example`, not a default flip.
- **HRI 12** ("engaged = gaze hold makes the robot less attentive"): moot once
  the design sends no holds; the point survives as "engaged is tracking ON".
- **RRRobot 5** (the EV gate is "a threshold table with no history term"):
  partly accepted. The drive levels in `mind/drives.py` already integrate
  (`social_level` from presence samples and the last exchange), so `value`
  is not memoryless; the revision says so, keeps RRRobot's pressure
  half-life as the accumulator, and says plainly that the gate is a rule and
  variety comes from the inputs, which is what RRRobot said too.
- **systems 7** (latency "names no read"): held, and the answer is a view hook
  that enqueues to a scene task, never computing in the hook, per the
  reviewer.

## 4. Gates

Docs and bench only: `make lint` clean on each commit; no file under `tests/`
or `tools/` names any path this task wrote (`git grep -l 'bench/128' -- tests
tools` returns nothing; the RYAN-DECISIONS hits in three tests are citations
of entries 20, 23 and 25 in comments and one asserted string, unchanged).
